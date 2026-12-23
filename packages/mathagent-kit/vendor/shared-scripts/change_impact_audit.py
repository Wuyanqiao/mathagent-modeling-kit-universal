#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Full-Chain Change Impact & Cross-Artifact Consistency Audit.

Prevents the classic "edited one section / formula / code file and left Abstract, Tables,
Figures, Conclusion, or downstream scripts out of sync" failure mode.

Two capabilities:
  1. `snapshot` / `impact`:
     Fingerprints every layer of the competition dependency DAG into
     `.mh/artifact_fingerprints.json`, detects changed files (or analyzes a caller-provided
     `--changed` path), and outputs the exact downstream impact checklist (files + paper
     sections that MUST be reviewed/synchronized).
  2. `consistency` (used by `writing` and `compile` HARD gates):
     - Verifies every figure referenced in `paper/` (`\\includegraphics` or Markdown `![](...)`)
       actually exists under `figures/` (hard FAIL on broken links).
     - Verifies every core rendered figure in `figures/fig_*.{pdf,png}` (excluding `_variants/`
       and internal/candidate/rejected subdirectories) is referenced in `paper/` (hard FAIL on
       unreferenced orphan core figures).
     - Verifies high-precision key numbers (percentages and multi-decimal metrics) quoted in
       the Abstract / Summary also appear consistently in the paper body or `*_results.json`,
       catching "updated body/results but forgot to update Abstract".

Exit codes:
  0 = All checks passed / clean impact report
  1 = Hard consistency violation found
  2 = Skipped (no paper source found yet)
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
sys.path.insert(0, str(Path(__file__).resolve().parent))

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace", newline="\n")
except Exception:
    pass

FINGERPRINT_REL = Path(".mh") / "artifact_fingerprints.json"

# Ordered dependency DAG layers (modifying layer k impacts layers > k)
LAYER_RULES: list[tuple[str, str, list[str]]] = [
    ("facts", "赛题参数与分析合同 (PROBLEM_FACTS.json / PROBLEM_ANALYSIS.md)", [
        "核对 MODELING_REPORT.md 中所有参数取值与约束公式",
        "重跑受影响的 code/problem*.py 并刷新 figures/*_results.json",
        "重新绘制相关 figures/fig_* 并同步 paper/ 符号表、正文、表格、摘要与结论",
    ]),
    ("modeling", "数学模型与跨问账本 (MODELING_REPORT.md / CROSS_PROBLEM_LEDGER.json)", [
        "核对 code/*.py 算法实现与 MODELING_REPORT.md 公式完全一致",
        "重跑 code/ 并刷新结果 JSON 与图表",
        "同步 paper/ 模型假设、符号说明、模型建立章节、摘要、优缺点与结论",
    ]),
    ("code", "求解代码 (code/*.py)", [
        "重新运行受影响脚本以更新 figures/*_results.json 与 RESULTS.md",
        "重新生成依赖该结果的 figures/fig_* 数据图",
        "同步更新 paper/ 中的结果数值、三线表、摘要关键指标、灵敏度分析与结论",
    ]),
    ("results", "计算结果数据 (*_results.json / RESULTS.md)", [
        "重新运行对应画图脚本刷新 figures/fig_*",
        "逐一核对 paper/ 摘要、各问求解章节、结果三线表与结论中的每个数值",
    ]),
    ("figures", "核心图表 (figures/fig_*)", [
        "核对 paper/ 中的图片路径、图号、图注文字以及正文对图表的分析描述",
        "若修改了架构图/机制图，同步重新导出 .pdf/.png 及可选 .pptx",
    ]),
    ("paper", "论文源稿 (paper/main.tex / paper/main.md / paper/sections/*.tex)", [
        "同步复核：摘要（核心数字与方法名）↔ 符号表 ↔ 正文各问公式/表格 ↔ 图表编号与引用 ↔ 灵敏度分析 ↔ 优缺点与结论",
        "重新编译 paper/main.pdf 或导出 paper/main.docx 并重跑 mma gate writing & compile",
    ]),
]


_EXCLUDED_FIG_SUBDIRS = frozenset({"__pycache__", "candidates", "rejected"})


def _is_excluded_figure_rel(rel_parts: tuple[str, ...]) -> bool:
    """Return True for non-formal figure paths (variant candidates, rejected/internal _* dirs, helper grids)."""
    if not rel_parts:
        return True
    for part in rel_parts[:-1]:
        if part.startswith((".", "_")) or part.lower() in _EXCLUDED_FIG_SUBDIRS:
            return True
    fname = rel_parts[-1]
    if fname.startswith((".", "_")):
        return True
    if Path(fname).stem.endswith(("_grid", "_raw")):
        return True
    return False


def _classify_layer(rel_posix: str) -> str:
    low = rel_posix.lower()
    if low in ("problem_facts.json", "problem_analysis.md", "topic_plan.md", "capability_checklist.json"):
        return "facts"
    if low in ("modeling_report.md", "cross_problem_ledger.json"):
        return "modeling"
    if low.startswith("code/") and low.endswith(".py"):
        return "code"
    if low.endswith("_results.json") or low in ("results.md", "figures/all_results.json") or low.startswith("results/"):
        return "results"
    if low.startswith("figures/"):
        parts = Path(low).parts[1:]
        if not _is_excluded_figure_rel(parts):
            return "figures"
        return "other"
    if low.startswith("paper/"):
        return "paper"
    return "other"


def _sha256_file(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def _collect_tracked_files(ws: Path) -> dict[str, dict[str, Any]]:
    tracked: dict[str, dict[str, Any]] = {}
    candidates: list[Path] = []
    for name in (
        "PROBLEM_FACTS.json", "PROBLEM_ANALYSIS.md", "TOPIC_PLAN.md",
        "CAPABILITY_CHECKLIST.json", "MODELING_REPORT.md",
        "CROSS_PROBLEM_LEDGER.json", "RESULTS.md", "FIGURE_REPORT.md",
    ):
        p = ws / name
        if p.is_file():
            candidates.append(p)
    for sub, exts in (
        ("code", {".py", ".json", ".csv"}),
        ("results", {".json", ".csv", ".md"}),
        ("figures", {".pdf", ".png", ".html", ".json"}),
        ("paper", {".tex", ".md", ".bib"}),
    ):
        d = ws / sub
        if not d.is_dir():
            continue
        for p in sorted(d.rglob("*")):
            if not p.is_file() or p.suffix.lower() not in exts:
                continue
            rel_parts = p.relative_to(d).parts
            if sub == "figures":
                if _is_excluded_figure_rel(rel_parts):
                    continue
            elif any(part.startswith(".") or part == "__pycache__" for part in rel_parts):
                continue
            candidates.append(p)

    for p in candidates:
        rel = p.relative_to(ws).as_posix()
        st = p.stat()
        tracked[rel] = {
            "layer": _classify_layer(rel),
            "sha256": _sha256_file(p),
            "size": st.st_size,
            "mtime": round(st.st_mtime, 2),
        }
    return tracked


def take_snapshot(ws: Path) -> dict[str, Any]:
    ws = ws.resolve()
    files = _collect_tracked_files(ws)
    snap = {
        "updated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "count": len(files),
        "files": files,
    }
    fp = ws / FINGERPRINT_REL
    fp.parent.mkdir(parents=True, exist_ok=True)
    fp.write_text(json.dumps(snap, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return {"ok": True, "snapshot_file": str(fp), "tracked_files": len(files)}


def analyze_impact(ws: Path, changed_paths: list[str] | None = None) -> dict[str, Any]:
    ws = ws.resolve()
    current = _collect_tracked_files(ws)
    fp = ws / FINGERPRINT_REL
    prev_files: dict[str, Any] = {}
    if fp.is_file():
        try:
            prev_files = (json.loads(fp.read_text(encoding="utf-8")) or {}).get("files") or {}
        except Exception:
            prev_files = {}

    changed: list[str] = []
    if changed_paths:
        for raw in changed_paths:
            p = Path(raw)
            try:
                rel = p.resolve().relative_to(ws).as_posix() if p.is_absolute() else raw.replace("\\", "/").lstrip("./")
            except ValueError:
                rel = raw.replace("\\", "/").lstrip("./")
            if rel not in changed:
                changed.append(rel)
    else:
        for rel, info in current.items():
            old = prev_files.get(rel)
            if old is None or old.get("sha256") != info["sha256"]:
                changed.append(rel)
        for rel in prev_files:
            if rel not in current and rel not in changed:
                changed.append(rel)

    layer_order = [r[0] for r in LAYER_RULES]
    rule_map = {r[0]: (r[1], r[2]) for r in LAYER_RULES}

    changed_layers = []
    for rel in changed:
        ly = _classify_layer(rel)
        if ly in rule_map and ly not in changed_layers:
            changed_layers.append(ly)

    checklist: list[dict[str, Any]] = []
    impacted_files: list[str] = []
    if changed_layers:
        earliest = min(layer_order.index(ly) for ly in changed_layers)
        for ly in layer_order[earliest:]:
            title, actions = rule_map[ly]
            ly_files = [rel for rel, info in current.items() if info["layer"] == ly and rel not in changed]
            impacted_files.extend(ly_files)
            checklist.append({
                "layer": ly,
                "title": title,
                "must_verify": actions,
                "workspace_files_in_layer": ly_files[:20],
            })

    # Always include consistency check summary alongside impact analysis
    cons = check_consistency(ws)
    return {
        "ok": True,
        "workspace": str(ws),
        "has_previous_snapshot": bool(prev_files),
        "changed_files": changed,
        "changed_layers": changed_layers,
        "impact_checklist": checklist,
        "impacted_file_count": len(impacted_files),
        "consistency": cons,
    }


def _read_all_paper_text(ws: Path) -> tuple[str, str]:
    """Return (source_format, combined_paper_text)."""
    paper = ws / "paper"
    if not paper.is_dir():
        return "", ""
    main_tex = paper / "main.tex"
    main_md = paper / "main.md"
    if main_tex.is_file():
        from paper_source_scope import expanded_documents
        from tex_graphics import expand_graphics
        active = "\n".join(doc.text for doc in expanded_documents(paper))
        return "latex", expand_graphics(active)
    if main_md.is_file():
        return "markdown", main_md.read_text(encoding="utf-8-sig", errors="replace")
    return "", ""


def _extract_abstract_and_body(fmt: str, text: str) -> tuple[str, str]:
    if fmt == "latex":
        m = re.search(r"\\begin\{abstract\}([\s\S]*?)\\end\{abstract\}", text, re.I)
        if m:
            return m.group(1), text[:m.start()] + "\n" + text[m.end():]
        m2 = re.search(r"\\section\*?\{(?:摘\s*要|Abstract|Summary)\}([\s\S]*?)(?=\\section|\Z)", text, re.I)
        if m2:
            return m2.group(1), text[:m2.start()] + "\n" + text[m2.end():]
        return "", text
    m = re.search(r"(?m)^#{1,3}\s*(?:摘\s*要|Abstract|Summary)\s*$([\s\S]*?)(?=^#{1,3}\s+|\Z)", text, re.I)
    if m:
        return m.group(1), text[:m.start()] + "\n" + text[m.end():]
    return "", text


def _collect_results_json_text(ws: Path) -> str:
    blobs: list[str] = []
    for folder in (ws / "figures", ws / "code", ws / "results"):
        if not folder.is_dir():
            continue
        for jf in sorted(folder.glob("*.json")):
            if jf.name in ("FIGURE_SOURCES.json", "manifest.json"):
                continue
            try:
                blobs.append(jf.read_text(encoding="utf-8", errors="ignore"))
            except OSError:
                continue
    return "\n".join(blobs)


_RESULT = re.compile(
    r"(?<![A-Za-z0-9_.+-])([+-]?(?:\d+\.\d+|\.\d+)(?:[eE][+-]?\d+)?)(%?)(?![A-Za-z0-9_]|\.\d)"
)


def _rounded_missing(abstract, corpus):
    from decimal import Decimal, InvalidOperation, localcontext
    def tokens(text):
        for match in _RESULT.finditer(text.replace("−", "-").replace(r"\%", "%").replace("％", "%")):
            n, pct = match.groups()
            if len(n) > 100:
                continue
            try:
                value = Decimal(n)
                if abs(value.as_tuple().exponent) > 300:
                    continue
                yield n + pct, value, bool(pct)
            except InvalidOperation:
                continue
    with localcontext() as ctx:
        ctx.prec = 128
        candidates = list(tokens(corpus))
        for token, value, percent in tokens(abstract):
            exp = value.as_tuple().exponent
            if exp > -2 and not percent:
                continue
            unit = Decimal(1).scaleb(exp)
            for _, other, is_percent in candidates:
                # Compare like units or a fraction expressed as a percentage.
                if percent and not is_percent:
                    other *= 100
                elif is_percent and not percent:
                    other /= 100
                if value == other or (other.as_tuple().exponent <= exp and abs(value-other) <= unit/2):
                    break
            else:
                yield token


def check_consistency(ws: Path) -> dict[str, Any]:
    """Hard cross-artifact check: figure references (broken & orphan) + Abstract-vs-Body numeric sync."""
    ws = ws.resolve()
    fmt, paper_text = _read_all_paper_text(ws)
    if not fmt or not paper_text.strip():
        return {"status": "skipped", "returncode": 2, "reason": "No paper/main.tex or paper/main.md found."}

    issues: list[str] = []
    warnings: list[str] = []
    fig_dir = ws / "figures"

    # 1. Extract all figure references in paper
    referenced_stems: set[str] = set()
    broken_refs: list[str] = []

    if fmt == "latex":
        graphics = [ws/"paper"/d for group in re.findall(r"\\graphicspath\s*\{((?:\s*\{[^{}]*\})+)\s*\}",paper_text)
                    for d in re.findall(r"\{([^{}]*)\}",group)]
        for m in re.finditer(r"\\includegraphics\*?\s*(?:\[[^\]]*\])?\s*\{([^}]+)\}", paper_text):
            raw_ref = m.group(1).strip()
            if not raw_ref or raw_ref.startswith(("http://", "https://")):
                continue
            p_cand = Path(raw_ref)
            stem = p_cand.stem
            referenced_stems.add(stem)
            # Check file exists either at paper/<ref>, ws/<ref>, or figures/<stem>.{pdf,png,jpg,jpeg,eps}
            found = False
            for base in (ws / "paper", ws, fig_dir, *graphics):
                c1 = base / raw_ref
                if not c1.resolve().is_relative_to(ws):
                    continue
                if c1.is_file():
                    found = True
                    break
                if not p_cand.suffix:
                    for ext in (".pdf", ".png", ".jpg", ".jpeg", ".eps"):
                        if (base / (raw_ref + ext)).is_file():
                            found = True
                            break
                if found:
                    break
            if not found:
                broken_refs.append(raw_ref)
    else:
        for m in re.finditer(r"!\[[^\]]*\]\(([^)\s]+)", paper_text):
            raw_ref = m.group(1).strip()
            if not raw_ref or raw_ref.startswith(("http://", "https://", "data:")):
                continue
            p_cand = Path(raw_ref)
            referenced_stems.add(p_cand.stem)
            found = (ws / "paper" / raw_ref).is_file() or (ws / raw_ref).is_file() or (fig_dir / p_cand.name).is_file()
            if not found:
                broken_refs.append(raw_ref)

    if broken_refs:
        issues.append(f"论文引用了不存在的图表文件（断引）：{', '.join(broken_refs[:8])}")

    # 2. Check for orphan core rendered figures under figures/ (excluding _variants, internal _*, candidates, rejected, _grid/_raw)
    orphan_figs: list[str] = []
    core_stems: set[str] = set()
    if fig_dir.is_dir():
        for f in fig_dir.iterdir():
            if not f.is_file() or f.name.startswith((".", "_")):
                continue
            if f.suffix.lower() not in (".pdf", ".png"):
                continue
            if not f.stem.startswith(("fig_", "tikz_")):
                continue
            if f.stem.endswith(("_grid", "_raw")):
                continue
            core_stems.add(f.stem)
        # Only flag orphans if the paper already references at least one figure OR has substantive body (> 600 chars)
        if core_stems and (referenced_stems or len(paper_text) > 600):
            for st in sorted(core_stems):
                if st not in referenced_stems:
                    orphan_figs.append(st)
    if orphan_figs:
        issues.append(
            f"核心图表目录 figures/ 存在未被论文正文引用的孤儿图：{', '.join(orphan_figs[:8])} "
            "（请补齐论文正文引用，或清理未使用的正式图表文件）"
        )

    # 3. Abstract vs Body / Results numeric consistency check (high-precision percentages & 2+ decimal numbers)
    abstract_txt, body_txt = _extract_abstract_and_body(fmt, paper_text)
    if abstract_txt.strip() and len(body_txt) > 200:
        results_blob = _collect_results_json_text(ws)
        corpus = body_txt + "\n" + results_blob
        mismatched_nums = list(dict.fromkeys(_rounded_missing(abstract_txt, corpus)))
        if mismatched_nums:
            issues.append(
                f"摘要与正文/结果数据数值脱节（摘要出现但正文及 results.json 均未找到）：{', '.join(mismatched_nums[:8])}。"
                "修改正文或重算结果后请务必同步更新摘要与结论！"
            )

    passed = len(issues) == 0
    return {
        "status": "pass" if passed else "fail",
        "returncode": 0 if passed else 1,
        "source_format": fmt,
        "core_figures": sorted(core_stems),
        "core_figure_count": len(core_stems),
        "referenced_figures": sorted(referenced_stems),
        "broken_refs": broken_refs,
        "orphan_figures": orphan_figs,
        "issues": issues,
        "warnings": warnings,
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Full-chain change impact analysis & cross-artifact consistency check.")
    ap.add_argument("mode", nargs="?", default="consistency", choices=("snapshot", "impact", "consistency"))
    ap.add_argument("--root", default=".", help="Workspace directory")
    ap.add_argument("--changed", action="append", default=[], help="Explicitly changed relative path(s) for impact analysis")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)

    ws = Path(args.root).resolve()
    if args.mode == "snapshot":
        res = take_snapshot(ws)
        if args.json:
            print(json.dumps(res, ensure_ascii=False, indent=2))
        else:
            print(f"Snapshot saved: {res['snapshot_file']} ({res['tracked_files']} tracked files)")
        return 0

    if args.mode == "impact":
        res = analyze_impact(ws, changed_paths=args.changed or None)
        if args.json:
            print(json.dumps(res, ensure_ascii=False, indent=2))
        else:
            print(f"Change Impact Analysis ({len(res['changed_files'])} changed file(s)):")
            for f in res["changed_files"][:15]:
                print(f"  * {f}")
            for step in res["impact_checklist"]:
                print(f"\n  [{step['layer']}] {step['title']}")
                for act in step["must_verify"]:
                    print(f"    - {act}")
            cons = res["consistency"]
            print(f"\nCross-Artifact Consistency: {cons.get('status', 'skipped').upper()}")
            for iss in cons.get("issues") or []:
                print(f"  [FAIL] {iss}")
        return 0 if res["consistency"].get("returncode", 0) in (0, 2) else 1

    res = check_consistency(ws)
    if args.json:
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return int(res["returncode"])
    if res["returncode"] == 2:
        print(f"[SKIP] {res.get('reason')}")
        return 2
    print(f"Cross-Artifact Consistency ({res['source_format']}): {res['status'].upper()}")
    for iss in res["issues"]:
        print(f"  [FAIL] {iss}")
    for w in res["warnings"]:
        print(f"  [WARN] {w}")
    return int(res["returncode"])


if __name__ == "__main__":
    raise SystemExit(main())

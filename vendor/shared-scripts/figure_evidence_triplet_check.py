#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Deterministic Evidence-Chain Triplet Gate: [RESULT] + [COMPARE] + [VALIDATE].

Checks that every non-exempt core modeling subproblem declared in `FIGURE_MANIFEST`
(in PROBLEM_ANALYSIS.md / PAPER_PLAN.md / MODELING_REPORT.md / TOPIC_PLAN.md) covers
all three visual evidence roles:
  - RESULT   : core model solution / forecast / Pareto / spatial field
  - COMPARE  : multi-model benchmark / baseline / ablation comparison
  - VALIDATE : sensitivity / residual diagnostic / robustness / uncertainty / SHAP

Backwards-compatible with legacy manifests:
  - Recognizes explicit bracket tags (`[RESULT]`, `[COMPARE]`, `[VALIDATE]`,
    `[RESULT+COMPARE+VALIDATE]`, `[EXEMPT_TRIPLET]`, `[EDA]`)
  - Falls back to bilingual keyword inference on figure names & descriptions
  - In `--stage figures`, also verifies that at least one rendered file (`*.pdf|*.png`)
    exists under `figures/` for each required role.

Exit codes:
  0 = All non-exempt core modeling subproblems satisfy RESULT + COMPARE + VALIDATE
  1 = Missing required evidence role(s) or missing rendered figure(s) in figures stage
  2 = No FIGURE_MANIFEST or no non-exempt modeling data figures found (skipped)
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace", newline="\n")
except Exception:
    pass

PLAN_FILES = ("PROBLEM_ANALYSIS.md", "PAPER_PLAN.md", "MODELING_REPORT.md", "TOPIC_PLAN.md")
DRAWIO_FIG_PREFIXES = (
    "fig_arch", "fig_flow", "fig_roadmap", "fig_pipeline", "fig_framework", "fig_er",
    "fig_overview", "fig_system", "fig_module", "fig_index", "fig_hierarchy",
    "fig_multiagent", "fig_topology", "fig_dataflow", "fig_pkg", "fig_class", "fig_seq",
    "fig_gantt_flow", "fig_model_decision", "fig_decision", "fig_state",
    "fig_uml", "fig_scene", "tikz_",
)
ITEM_RE = re.compile(r"^[ \t]*-[ \t]+(fig_[A-Za-z0-9_]+|tikz_[A-Za-z0-9_]+)(.*)$")

_CN_NUM = {"一": "1", "二": "2", "三": "3", "四": "4", "五": "5", "六": "6", "七": "7", "八": "8", "九": "9", "十": "10"}

_COMPARE_KWS = (
    "cmp", "compare", "comparison", "baseline", "ablation", "benchmark", "vs",
    "multi_model", "multimodel", "multimetric", "contrast", "algo_comp",
    "对比", "对照", "消融", "基线", "多模型", "多算法", "横向比较", "性能对比",
)
_VALIDATE_KWS = (
    "sens", "sensitivity", "tornado", "resid", "residual", "robust", "valid", "verify",
    "bootstrap", "monte", "mc_", "cv_", "cross_val", "placebo", "parallel_trend",
    "stability", "calibration", "decay", "horizon", "shap", "pdp", "uncertainty", "error",
    "diagnostic", "qq_", "acf", "test",
    "灵敏度", "敏感性", "龙卷风", "残差", "稳健", "鲁棒", "检验", "验证",
    "安慰剂", "平行趋势", "不确定性", "校准", "可解释", "衰减", "诊断", "蒙特卡洛",
)
_EDA_KWS = (
    "fig_eda", "fig_data_overview", "fig_desc", "fig_raw_", "fig_sample_dist",
    "探索性分析", "数据概览", "描述性统计",
)
_RESULT_KWS = (
    "result", "forecast", "predict", "pareto", "opt", "schedule", "route", "gantt",
    "map", "spatial", "cluster", "surface", "contour", "trend", "score", "rank",
    "trajectory", "sim", "solution", "field", "regime", "profile",
    "结果", "预测", "最优", "前沿", "调度", "路径", "空间", "聚类", "仿真", "演化", "得分", "方案", "拟合",
)


def _norm_subproblem_num(raw: str) -> str:
    raw = raw.strip()
    if raw in _CN_NUM:
        return _CN_NUM[raw]
    return raw


def _extract_subproblem(fig_name: str, line_rest: str, current_heading_sub: str | None) -> str | None:
    m = re.match(r"^fig_(?:q|p|prob|sub|task|rq|s)(\d+)(?:_|$)", fig_name, re.I)
    if m:
        return f"q{m.group(1)}"
    m2 = re.search(r"(?:问题|子问题|任务|研究问题|Problem|Task|RQ|Q)\s*([一二三四五六七八九十\d]+)", line_rest, re.I)
    if m2:
        return f"q{_norm_subproblem_num(m2.group(1))}"
    return current_heading_sub


def _parse_roles(fig_name: str, line_rest: str) -> tuple[set[str], bool, bool]:
    """Return (roles, is_exempt, is_eda)."""
    full = f"{fig_name} {line_rest}"
    low = full.lower()
    bracket_chunks = re.findall(r"\[([^\]]+)\]", full)
    roles: set[str] = set()
    is_exempt = False
    is_eda = False

    for chunk in bracket_chunks:
        parts = [p.strip().upper() for p in re.split(r"[+,/|&\s]+", chunk) if p.strip()]
        for tok in parts:
            if tok in ("RESULT", "主结果", "结果"):
                roles.add("RESULT")
            elif tok in ("COMPARE", "COMPARISON", "对照", "对比", "消融"):
                roles.add("COMPARE")
            elif tok in ("VALIDATE", "VALIDATION", "验证", "检验", "灵敏度", "稳健性"):
                roles.add("VALIDATE")
            elif tok in ("EXEMPT_TRIPLET", "EXEMPT", "免检三件套"):
                is_exempt = True
            elif tok in ("EDA", "DESC", "DESCRIPTIVE", "描述性"):
                is_eda = True

    if is_exempt:
        return roles, True, is_eda

    if not roles:
        if any(k in low for k in _EDA_KWS):
            is_eda = True
        if any(k in low for k in _COMPARE_KWS):
            roles.add("COMPARE")
        if any(k in low for k in _VALIDATE_KWS):
            roles.add("VALIDATE")
        if any(k in low for k in _RESULT_KWS):
            roles.add("RESULT")
        # Composite triplet naming heuristic (e.g. fig_q1_triplet or 3-panel)
        if "triplet" in low or "三件套" in full or "三联" in full:
            roles.update({"RESULT", "COMPARE", "VALIDATE"})
        if not roles and not is_eda:
            roles.add("RESULT")

    return roles, is_exempt, is_eda


def _locate_manifest(root: Path) -> tuple[Path | None, str]:
    for plan_name in PLAN_FILES:
        path = root / plan_name
        if not path.is_file():
            continue
        try:
            text = path.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        # A named Markdown section is an alternative to HTML markers.
        # End at the next heading of equal/higher rank, excluding examples below it.
        if not re.search(r"<!--\s*BEGIN FIGURE_MANIFEST", text, re.I):
            heading = re.search(r"(?im)^(#{1,6})[ \t]+(?:FIGURE_MANIFEST|图表清单)[ \t]*$", text)
            if heading:
                rest = text[heading.end():]
                body = re.split(r"(?m)^#{1,"+str(len(heading[1]))+r"}[ \t]+",rest,maxsplit=1)[0]
                text = "<!-- BEGIN FIGURE_MANIFEST -->\n"+body+"\n<!-- END FIGURE_MANIFEST -->"
        begin = re.search(r"<!--\s*BEGIN FIGURE_MANIFEST\s*-->", text, re.I)
        end = re.search(r"<!--\s*END FIGURE_MANIFEST\s*-->", text, re.I)
        if begin and end and end.start() > begin.end():
            return path, text[begin.end():end.start()]
    return None, ""


def _parse_manifest_data_items(block: str) -> tuple[list[dict[str, Any]], set[str]]:
    """Extract data figure entries with subproblem + roles, plus any exempt subproblems from headings."""
    entries: list[dict[str, Any]] = []
    exempt_subs: set[str] = set()
    current_section: str | None = None
    saw_section = False
    current_heading_sub: str | None = None

    raw_items: list[tuple[str, str, str | None, str | None]] = []

    for line in block.splitlines():
        stripped = line.strip()
        if not stripped:
            continue
        # Subproblem headings inside manifest (e.g. ### 问题一 [EXEMPT_TRIPLET] or **问题 2**)
        if stripped.startswith("#") or stripped.startswith("**"):
            low = stripped.lower()
            m_sub = re.search(r"(?:问题|子问题|任务|研究问题|Problem|Task|RQ|Q)\s*([一二三四五六七八九十\d]+)", stripped, re.I)
            if m_sub:
                current_heading_sub = f"q{_norm_subproblem_num(m_sub.group(1))}"
                if "EXEMPT_TRIPLET" in stripped.upper() or "免检三件套" in stripped:
                    exempt_subs.add(current_heading_sub)
            if stripped.startswith("**"):
                if "总数" in stripped or "total" in low or "all=" in low.replace(" ", ""):
                    current_section = "ignore"
                    saw_section = True
                    continue
                elif "drawio" in low or "html" in low or "tikz" in low:
                    current_section = "drawio"
                    saw_section = True
                    continue
                elif "数据图" in stripped or "matplotlib" in low or "gen_fig" in low:
                    current_section = "data"
                    saw_section = True
                    continue
                elif not m_sub:
                    current_section = "ignore"
                    saw_section = True
                    continue
            continue

        m = ITEM_RE.match(stripped)
        if not m:
            continue
        fig_name, rest = m.group(1), m.group(2).strip()
        raw_items.append((fig_name, rest, current_section, current_heading_sub))

    # Mirror figure_manifest.py: use section classification if structured, else prefix fallback
    use_sections = saw_section and all(sec is not None for _, _, sec, _ in raw_items)
    seen: set[str] = set()
    for fig_name, rest, sec, heading_sub in raw_items:
        if fig_name in seen:
            continue
        seen.add(fig_name)
        if use_sections:
            if sec != "data":
                continue
        else:
            if any(fig_name.lower().startswith(p) for p in DRAWIO_FIG_PREFIXES):
                continue

        roles, is_exempt, is_eda = _parse_roles(fig_name, rest)
        sub = _extract_subproblem(fig_name, rest, heading_sub)
        if is_exempt and sub:
            exempt_subs.add(sub)
        entries.append({
            "name": fig_name,
            "subproblem": sub,
            "roles": sorted(roles),
            "exempt": is_exempt,
            "eda": is_eda,
            "raw_desc": rest,
        })

    return entries, exempt_subs


def _find_rendered_figure(root: Path, fig_name: str) -> str | None:
    fig_dir = root / "figures"
    if not fig_dir.is_dir():
        return None
    for ext in (".pdf", ".png", ".jpg", ".jpeg", ".webp"):
        cand = fig_dir / f"{fig_name}{ext}"
        if cand.is_file() and cand.stat().st_size > 200:
            return cand.relative_to(root).as_posix()
    return None


def evaluate_triplet(root: Path, stage: str = "modeling") -> dict[str, Any]:
    plan_path, block = _locate_manifest(root)
    if not plan_path or not block.strip():
        return {
            "status": "skipped",
            "returncode": 2,
            "reason": "No FIGURE_MANIFEST found in workspace planning documents.",
            "stage": stage,
            "subproblems": {},
        }

    entries, exempt_subs = _parse_manifest_data_items(block)
    if not entries:
        return {
            "status": "skipped",
            "returncode": 2,
            "manifest_file": plan_path.name,
            "reason": "FIGURE_MANIFEST contains no quantitative data figures.",
            "stage": stage,
            "subproblems": {},
        }

    # If at least one entry carries an explicit subproblem key (q1/q2/...),
    # ignore standalone EDA items without a subproblem key; otherwise group all non-EDA items under "overall".
    has_explicit_sub = any(e["subproblem"] not in (None,"q0") and not e["eda"] for e in entries)
    groups: dict[str, list[dict[str, Any]]] = {}
    for e in entries:
        if e["eda"] and e["subproblem"] in (None,"q0"):
            continue
        if (has_explicit_sub and e["subproblem"] is None and
                re.search(r"\[SYNTHESIS\]|跨问|跨题汇总|^fig_(?:sensitivity|sobol|summary|global)_",
                          e["name"]+" "+e["raw_desc"],re.I)):
            continue
        key = e["subproblem"] or "overall"
        groups.setdefault(key, []).append(e)

    if not groups:
        return {
            "status": "skipped",
            "returncode": 2,
            "manifest_file": plan_path.name,
            "reason": "Only exploratory/EDA figures found in FIGURE_MANIFEST.",
            "stage": stage,
            "subproblems": {},
        }

    required = ("RESULT", "COMPARE", "VALIDATE")
    sub_reports: dict[str, Any] = {}
    violations: list[dict[str, Any]] = []
    non_exempt_count = 0

    for sub_key in sorted(groups.keys()):
        items = groups[sub_key]
        is_exempt = sub_key in exempt_subs or any(it["exempt"] for it in items)
        planned_roles: set[str] = set()
        rendered_roles: set[str] = set()
        fig_statuses = []

        for it in items:
            rendered = _find_rendered_figure(root, it["name"])
            for r in it["roles"]:
                planned_roles.add(r)
                if rendered:
                    rendered_roles.add(r)
            fig_statuses.append({
                "name": it["name"],
                "roles": it["roles"],
                "rendered_file": rendered,
            })

        if is_exempt:
            sub_reports[sub_key] = {
                "exempt": True,
                "status": "exempt",
                "planned_roles": sorted(planned_roles),
                "figures": fig_statuses,
            }
            continue

        non_exempt_count += 1
        active_roles = rendered_roles if stage == "figures" else planned_roles
        missing_planned = [r for r in required if r not in planned_roles]
        missing_effective = [r for r in required if r not in active_roles]
        missing_rendered_only = [r for r in missing_effective if r not in missing_planned]

        ok = len(missing_effective) == 0
        sub_reports[sub_key] = {
            "exempt": False,
            "status": "pass" if ok else "fail",
            "planned_roles": sorted(planned_roles),
            "rendered_roles": sorted(rendered_roles),
            "missing_roles": missing_effective,
            "missing_rendered_roles": missing_rendered_only,
            "figures": fig_statuses,
        }
        if not ok:
            violations.append({
                "subproblem": sub_key,
                "missing_roles": missing_effective,
                "missing_rendered_roles": missing_rendered_only,
            })

    if non_exempt_count == 0:
        return {
            "status": "skipped",
            "returncode": 2,
            "manifest_file": plan_path.name,
            "reason": "All subproblems in FIGURE_MANIFEST are marked [EXEMPT_TRIPLET].",
            "stage": stage,
            "subproblems": sub_reports,
        }

    passed = len(violations) == 0
    return {
        "status": "pass" if passed else "fail",
        "returncode": 0 if passed else 1,
        "manifest_file": plan_path.name,
        "stage": stage,
        "passed": passed,
        "violations": violations,
        "subproblems": sub_reports,
        "hint": (
            "" if passed else
            "Each core modeling subproblem needs [RESULT] + [COMPARE] + [VALIDATE] "
            "(either separate figures or one 3-panel composite using advanced #41-#44). "
            "Run `mma figure recommend \"<topic>\"` for triplet recipes, or tag purely descriptive "
            "subproblems with `[EXEMPT_TRIPLET]`."
        ),
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Check [RESULT]+[COMPARE]+[VALIDATE] evidence-chain triplet coverage.")
    ap.add_argument("--root", default=".", help="Workspace root directory")
    ap.add_argument("--stage", default="modeling", choices=("modeling", "figures"))
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)

    res = evaluate_triplet(Path(args.root).resolve(), stage=args.stage)
    if args.json:
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return int(res["returncode"])

    if res["returncode"] == 2:
        print(f"[SKIP] {res.get('reason', 'Skipped')}")
        return 2

    print(f"Evidence-Chain Triplet Check ({res['manifest_file']}, stage={res['stage']}): {res['status'].upper()}")
    for sub_key, info in res["subproblems"].items():
        if info.get("exempt"):
            print(f"  [{sub_key}] EXEMPT ([EXEMPT_TRIPLET])")
            continue
        tag = "OK" if info["status"] == "pass" else "FAIL"
        have = "+".join(info["rendered_roles"] if args.stage == "figures" else info["planned_roles"]) or "NONE"
        miss = ", ".join(info["missing_roles"])
        extra = f" | missing: {miss}" if miss else ""
        print(f"  [{sub_key}] {tag:4s} | roles={have}{extra}")
    if res.get("hint"):
        print(f"Hint: {res['hint']}")
    return int(res["returncode"])


if __name__ == "__main__":
    raise SystemExit(main())

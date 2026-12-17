"""Live 6-stage progress ledger, automatic workspace artifact scanner, and PROGRESS.md renderer."""

from __future__ import annotations

import json
import os
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from . import paths

STAGES: list[dict[str, str]] = [
    {"id": "analysis", "order": "1", "name": "赛题分析", "en": "Problem Analysis", "key_output": "PROBLEM_ANALYSIS.md"},
    {"id": "modeling", "order": "2", "name": "数学建模", "en": "Mathematical Modeling", "key_output": "MODELING_REPORT.md"},
    {"id": "code", "order": "3", "name": "编程求解", "en": "Code & Computation", "key_output": "code/"},
    {"id": "figures", "order": "4", "name": "科研制图", "en": "Publication Figures", "key_output": "figures/"},
    {"id": "writing", "order": "5", "name": "论文撰写", "en": "Paper Drafting", "key_output": "paper/main.{tex,md}"},
    {"id": "compile", "order": "6", "name": "编译与终审", "en": "Compile & Delivery", "key_output": "paper/main.{pdf,docx}"},
]
STAGE_IDS = [s["id"] for s in STAGES]

_EXCLUDED_FIG_SUBDIRS = frozenset({"__pycache__", "candidates", "rejected"})
_RENDERED_FIG_EXTS: tuple[str, ...] = (".png", ".pdf", ".svg", ".webp", ".jpg", ".jpeg")


def _is_excluded_figure_rel(rel_parts: tuple[str, ...]) -> bool:
    """Exclude non-formal figure files (variant candidates, rejected/internal _* dirs, dotfiles, helper grids)."""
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


def _now_iso() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def _atomic_write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + f".{os.getpid()}.tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, path)


def _read_json(path: Path, default: Any = None) -> Any:
    if not path.is_file():
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return default


def _load_progress_doc(ws: Path) -> dict[str, Any]:
    pfile = ws / ".mh" / "progress.json"
    doc = _read_json(pfile)
    if isinstance(doc, dict) and isinstance(doc.get("stages"), dict):
        return doc
    return {
        "schema_version": 1,
        "updated_at": _now_iso(),
        "current_stage": "analysis",
        "mode": "auto",
        "stages": {
            s["id"]: {
                "status": "pending",
                "percent": 0,
                "note": "",
                "started_at": None,
                "finished_at": None,
                "updated_at": None,
            }
            for s in STAGES
        },
    }


def append_event(
    ws: Path,
    event_type: str,
    message: str,
    *,
    stage: str = "",
    detail: dict[str, Any] | None = None,
) -> None:
    """Append a structured timeline event to .mh/events.jsonl."""
    ws = ws.resolve()
    efile = ws / ".mh" / "events.jsonl"
    efile.parent.mkdir(parents=True, exist_ok=True)
    rec: dict[str, Any] = {
        "ts": _now_iso(),
        "epoch": round(time.time(), 2),
        "type": event_type,
        "stage": stage,
        "message": message,
    }
    if detail:
        rec["detail"] = detail
    try:
        with open(efile, "a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    except OSError:
        pass


def read_recent_events(ws: Path, limit: int = 60) -> list[dict[str, Any]]:
    efile = ws / ".mh" / "events.jsonl"
    if not efile.is_file():
        return []
    lines = efile.read_text(encoding="utf-8", errors="replace").splitlines()
    out: list[dict[str, Any]] = []
    for ln in lines[-limit:]:
        try:
            item = json.loads(ln)
            if isinstance(item, dict):
                out.append(item)
        except ValueError:
            continue
    return out


def has_substantive_artifact(ws: Path) -> bool:
    """Return True once the workspace has at least one real competition deliverable or figure."""
    ws = ws.resolve()
    for rel in ("PROBLEM_ANALYSIS.md", "TOPIC_PLAN.md", "MODELING_REPORT.md", "FIGURE_REPORT.md", "paper/main.pdf", "paper/main.docx"):
        p = ws / rel
        if p.is_file() and p.stat().st_size > 20:
            return True
    fig_dir = ws / "figures"
    if fig_dir.is_dir():
        for ext in ("*.png", "*.pdf", "*.svg", "*.webp", "*.jpg", "*.jpeg", "*.drawio"):
            for p in fig_dir.glob(ext):
                if p.is_file() and not _is_excluded_figure_rel((p.name,)):
                    return True
    code_dir = ws / "code"
    if code_dir.is_dir() and any(code_dir.glob("*.py")):
        return True
    return False


def update_progress(
    ws: Path,
    stage: str,
    status: str,
    *,
    note: str = "",
    percent: int | None = None,
    write_markdown: bool = True,
) -> dict[str, Any]:
    """Explicitly update stage progress (pending | running | passed | failed | skipped)."""
    ws = ws.resolve()
    st = stage.strip().lower()
    if st not in STAGE_IDS:
        raise ValueError(f"Unknown stage '{stage}'. Valid: {STAGE_IDS}")
    status_norm = status.strip().lower()
    if status_norm == "done":
        status_norm = "passed"
    if status_norm not in ("pending", "running", "passed", "failed", "skipped"):
        raise ValueError(f"Invalid status '{status}'. Valid: pending, running, passed/done, failed, skipped")

    doc = _load_progress_doc(ws)
    entry = doc["stages"].setdefault(st, {"status": "pending", "percent": 0, "note": ""})
    now = _now_iso()
    entry["status"] = status_norm
    if note:
        entry["note"] = note
    if percent is not None:
        entry["percent"] = max(0, min(100, int(percent)))
    elif status_norm == "passed":
        entry["percent"] = 100
    elif status_norm == "running" and int(entry.get("percent") or 0) == 0:
        entry["percent"] = 25
    elif status_norm == "pending":
        entry["percent"] = 0

    if status_norm == "running" and not entry.get("started_at"):
        entry["started_at"] = now
    if status_norm in ("passed", "failed", "skipped"):
        if not entry.get("started_at"):
            entry["started_at"] = now
        entry["finished_at"] = now
    entry["updated_at"] = now
    doc["updated_at"] = now
    if status_norm == "running":
        doc["current_stage"] = st
    elif status_norm == "passed":
        idx = STAGE_IDS.index(st)
        if idx + 1 < len(STAGE_IDS):
            doc["current_stage"] = STAGE_IDS[idx + 1]
        else:
            doc["current_stage"] = st

    _atomic_write_json(ws / ".mh" / "progress.json", doc)
    append_event(ws, "progress", f"[{st}] -> {status_norm}" + (f": {note}" if note else ""), stage=st)
    snap = scan_workspace_snapshot(ws)
    if write_markdown:
        write_progress_markdown(ws, snap)
    return snap


def record_gate_result(ws: Path, gate_res: dict[str, Any]) -> None:
    """Persist latest gate result and reflect it into stage progress automatically."""
    ws = ws.resolve()
    gfile = ws / ".mh" / "gate_results.json"
    all_gates = _read_json(gfile, default={})
    if not isinstance(all_gates, dict):
        all_gates = {}
    stage = str(gate_res.get("stage", ""))
    all_gates[stage] = {
        "updated_at": _now_iso(),
        "passed": bool(gate_res.get("passed")),
        "summary": gate_res.get("summary", {}),
        "checks": gate_res.get("checks", []),
    }
    _atomic_write_json(gfile, all_gates)
    append_event(
        ws,
        "gate",
        f"Gate [{stage}] {'PASS' if gate_res.get('passed') else 'FAIL'} "
        f"(pass={gate_res.get('summary', {}).get('pass', 0)}, "
        f"warn={gate_res.get('summary', {}).get('warn', 0)}, "
        f"fail={gate_res.get('summary', {}).get('fail', 0)})",
        stage=stage if stage in STAGE_IDS else "",
    )
    if stage in STAGE_IDS:
        try:
            update_progress(
                ws,
                stage,
                "passed" if gate_res.get("passed") else "failed",
                note=f"门禁验收{'通过' if gate_res.get('passed') else '未通过'}",
            )
        except Exception:
            pass
    else:
        write_progress_markdown(ws)


def _safe_body_count(ws: Path) -> dict[str, Any]:
    md = ws / "paper" / "main.md"
    tex = ws / "paper" / "main.tex"
    if md.is_file():
        try:
            import sys
            if str(paths.VENDOR_TOOLS_DIR) not in sys.path:
                sys.path.insert(0, str(paths.VENDOR_TOOLS_DIR))
            from docx_precheck import body_count
            cnt, unit = body_count(md.read_text(encoding="utf-8-sig", errors="replace"))
            return {"source": "paper/main.md", "count": cnt, "unit": unit}
        except Exception:
            return {"source": "paper/main.md", "count": len(md.read_text(encoding="utf-8", errors="replace")), "unit": "字符"}
    if tex.is_file():
        from . import evidence, manuscript
        try:
            txt = "\n".join(manuscript._sources(evidence._Files(ws), "paper/main.tex").values())
        except (ValueError, OSError, RecursionError):
            txt = tex.read_text(encoding="utf-8", errors="replace")
        import re
        cjk = len(re.findall(r"[\u4e00-\u9fff]", txt))
        en = len(re.findall(r"[A-Za-z]+", txt))
        return {"source": "paper/main.tex", "count": cjk if cjk > 50 else en, "unit": "字" if cjk > 50 else "words"}
    return {"source": None, "count": 0, "unit": "字"}


def scan_workspace_snapshot(ws: Path) -> dict[str, Any]:
    """Combine explicit progress ledger with live filesystem auto-detection."""
    ws = ws.resolve()
    spec = _read_json(ws / ".mh" / "writing_spec.json", default={}) or {}
    pdoc = _load_progress_doc(ws)
    gate_results = _read_json(ws / ".mh" / "gate_results.json", default={}) or {}
    vision_ledger = _read_json(ws / ".mh" / "vision_ledger.json", default={}) or {}
    fig_sources = _read_json(ws / "figures" / "FIGURE_SOURCES.json", default={}) or {}

    # Scan files by category
    def list_rel(folder: Path, exts: tuple[str, ...], *, formal_figures: bool = False) -> list[dict[str, Any]]:
        if not folder.is_dir():
            return []
        items = []
        for p in sorted(folder.rglob("*")):
            if not p.is_file():
                continue
            rel_parts = p.relative_to(folder).parts
            if formal_figures:
                if _is_excluded_figure_rel(rel_parts):
                    continue
            elif any(part.startswith(".") or part == "__pycache__" for part in rel_parts):
                continue
            if exts and p.suffix.lower() not in exts:
                continue
            st = p.stat()
            items.append({
                "name": p.name,
                "rel_path": p.relative_to(ws).as_posix(),
                "ext": p.suffix.lower(),
                "size": st.st_size,
                "mtime": round(st.st_mtime, 1),
            })
        return items

    code_files = list_rel(ws / "code", (".py", ".m", ".r", ".jl", ".sh"))
    data_results = list_rel(ws / "code", (".json", ".csv", ".xlsx", ".tsv")) + list_rel(ws / "results", (".json", ".csv", ".xlsx", ".md"))
    figure_files = list_rel(
        ws / "figures",
        (".png", ".pdf", ".svg", ".webp", ".jpg", ".jpeg", ".drawio", ".html", ".tex"),
        formal_figures=True,
    )

    # Attach vision QC status and source provenance to figures
    ledger_records = vision_ledger.get("records", {}) if isinstance(vision_ledger, dict) else {}
    for fg in figure_files:
        stem = Path(fg["name"]).stem
        fg["provenance"] = fig_sources.get(stem) if isinstance(fig_sources, dict) else None
        # Match vision ledger by rel_path or filename
        vrec = ledger_records.get(fg["rel_path"]) or ledger_records.get(fg["name"])
        if isinstance(vrec, dict):
            fg["vision_status"] = vrec.get("verdict") or vrec.get("status")
        else:
            fg["vision_status"] = None

    key_docs = []
    for rel in (
        "PROGRESS.md",
        "PROBLEM_ANALYSIS.md",
        "TOPIC_PLAN.md",
        "MODELING_REPORT.md",
        "FIGURE_REPORT.md",
        "SUBMISSION_CHECK.md",
        "AUTO_REVIEW.md",
        "paper/main.md",
        "paper/main.tex",
        "paper/main.pdf",
        "paper/main.docx",
    ):
        p = ws / rel
        if p.is_file():
            st = p.stat()
            key_docs.append({
                "name": p.name,
                "rel_path": rel,
                "ext": p.suffix.lower(),
                "size": st.st_size,
                "mtime": round(st.st_mtime, 1),
            })

    # Auto-inferred completion signals per stage (count PDF+PNG of the same logical stem once)
    rendered_figs = [f for f in figure_files if f["ext"] in _RENDERED_FIG_EXTS]
    rendered_stems = sorted({Path(f["rel_path"]).with_suffix("").as_posix() for f in rendered_figs})
    drawio_stems = sorted({Path(f["rel_path"]).with_suffix("").as_posix() for f in figure_files if f["ext"] == ".drawio"})
    main_tex = ws / "paper" / "main.tex"
    main_md = ws / "paper" / "main.md"
    main_pdf = ws / "paper" / "main.pdf"
    main_docx = ws / "paper" / "main.docx"
    word_info = _safe_body_count(ws)

    inferred = {
        "analysis": (ws / "PROBLEM_ANALYSIS.md").is_file() or (ws / "TOPIC_PLAN.md").is_file(),
        "modeling": (ws / "MODELING_REPORT.md").is_file(),
        "code": len(code_files) > 0,
        "figures": len(rendered_stems) > 0,
        "writing": (main_md.is_file() and word_info["count"] > 30) or (main_tex.is_file() and main_tex.stat().st_size > 1500),
        "compile": main_pdf.is_file() or main_docx.is_file(),
    }

    stages_out: list[dict[str, Any]] = []
    total_pct = 0
    for s in STAGES:
        sid = s["id"]
        rec = dict(pdoc["stages"].get(sid, {}))
        status = rec.get("status", "pending")
        pct = int(rec.get("percent") or 0)
        # Upgrade pending -> auto-detected running/done if files clearly exist
        if status == "pending" and inferred[sid]:
            g = gate_results.get(sid)
            if isinstance(g, dict) and g.get("passed"):
                status = "passed"
                pct = 100
            else:
                status = "running"
                pct = max(pct, 75)
        elif status == "passed":
            pct = 100
        total_pct += pct
        stages_out.append({
            **s,
            "status": status,
            "percent": pct,
            "note": rec.get("note", ""),
            "inferred_present": inferred[sid],
            "started_at": rec.get("started_at"),
            "finished_at": rec.get("finished_at"),
            "updated_at": rec.get("updated_at"),
            "gate": gate_results.get(sid),
        })

    overall_percent = round(total_pct / len(STAGES))
    events = read_recent_events(ws, limit=80)

    return {
        "workspace": str(ws),
        "workspace_name": ws.name,
        "updated_at": _now_iso(),
        "spec": spec,
        "overall_percent": overall_percent,
        "current_stage": pdoc.get("current_stage", "analysis"),
        "stages": stages_out,
        "metrics": {
            "word_count": word_info["count"],
            "word_unit": word_info["unit"],
            "word_source": word_info["source"],
            "figure_count": len(rendered_stems),
            "figure_file_count": len(rendered_figs),
            "drawio_count": len(drawio_stems),
            "code_count": len(code_files),
            "result_count": len(data_results),
            "gates_passed": sum(1 for g in gate_results.values() if isinstance(g, dict) and g.get("passed")),
            "gates_total": len(gate_results),
        },
        "deliverables": key_docs,
        "figures": figure_files,
        "code_files": code_files,
        "result_files": data_results,
        "gate_results": gate_results,
        "events": events,
    }


def write_progress_markdown(ws: Path, snap: dict[str, Any] | None = None) -> Path:
    """Write a clickable Markdown progress & artifact board to workspace/PROGRESS.md."""
    ws = ws.resolve()
    snap = snap or scan_workspace_snapshot(ws)
    spec = snap.get("spec") or {}
    m = snap["metrics"]
    icons = {"passed": "✅", "running": "🔄", "failed": "❌", "skipped": "⏭️", "pending": "⬜"}

    lines = [
        f"# 数学建模进度与成果看板 — {spec.get('title') or snap['workspace_name']}",
        "",
        f"- **竞赛预设**：`{spec.get('preset', 'unknown')}`（{spec.get('name', '未指定')}）",
        f"- **总体进度**：**{snap['overall_percent']}%** | **更新时间**：`{snap['updated_at']}`",
        f"- **关键统计**：正文 `{m['word_count']} {m['word_unit']}` · 图表 `{m['figure_count']}` 张 · 代码 `{m['code_count']}` 个 · 数据结果 `{m['result_count']}` 份",
    ]

    lines += [
        "",
        "## 六阶段流水线进度",
        "",
        "| 阶段 | 状态 | 进度 | 关键产出 | 备注 |",
        "|---|---|---:|---|---|",
    ]
    for s in snap["stages"]:
        ic = icons.get(s["status"], "⬜")
        lines.append(f"| {s['order']}. {s['name']} (`{s['id']}`) | {ic} `{s['status']}` | {s['percent']}% | `{s['key_output']}` | {s['note'] or '-'} |")

    if snap["deliverables"]:
        lines += ["", "## 已生成核心文档与成稿", ""]
        for d in snap["deliverables"]:
            if d["rel_path"] == "PROGRESS.md":
                continue
            kb = round(d["size"] / 1024, 1)
            lines.append(f"- [{d['rel_path']}](./{d['rel_path']}) （{kb} KB）")

    rendered_figs = [f for f in snap["figures"] if f["ext"] in _RENDERED_FIG_EXTS]
    if rendered_figs:
        grouped_figs: dict[str, list[dict[str, Any]]] = {}
        for fg in rendered_figs:
            stem_key = Path(fg["rel_path"]).with_suffix("").as_posix()
            grouped_figs.setdefault(stem_key, []).append(fg)
        lines += ["", "## 已产出正式图表", ""]
        raster_exts = (".png", ".jpg", ".jpeg", ".webp", ".svg")
        for stem_key in sorted(grouped_figs.keys())[:24]:
            entries = grouped_figs[stem_key]
            primary = next((e for e in entries if e["ext"] in raster_exts), entries[0])
            fmts = "/".join(sorted(e["ext"].lstrip(".") for e in entries))
            vision_st = next((e["vision_status"] for e in entries if e.get("vision_status")), None)
            badge = f" · 质检:`{vision_st}`" if vision_st else ""
            lines.append(f"- [{primary['rel_path']}](./{primary['rel_path']}) ({fmts}){badge}")
            if primary["ext"] in raster_exts:
                lines.append(f"\n  ![{primary['name']}](./{primary['rel_path']})\n")

    if snap["events"]:
        lines += ["", "## 最近活动时间线", ""]
        for ev in reversed(snap["events"][-15:]):
            lines.append(f"- `{ev.get('ts', '')}` **[{ev.get('type', '')}]** {ev.get('message', '')}")

    out = ws / "PROGRESS.md"
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return out


def render_terminal_status(ws: Path) -> str:
    snap = scan_workspace_snapshot(ws)
    pct = snap["overall_percent"]
    filled = int(pct / 5)
    bar = "#" * filled + "-" * (20 - filled)
    spec = snap.get("spec") or {}
    m = snap["metrics"]
    lines = [
        f"MathAgent Progress [{bar}] {pct}%  |  {spec.get('title') or snap['workspace_name']} ({spec.get('preset', '?')})",
        f"Metrics: {m['word_count']} {m['word_unit']} | {m['figure_count']} figs | {m['code_count']} scripts | {m['result_count']} results | gates {m['gates_passed']}/{m['gates_total']}",
        "",
    ]
    badge = {"passed": "PASS", "running": "RUN ", "failed": "FAIL", "skipped": "SKIP", "pending": "WAIT"}
    for s in snap["stages"]:
        lines.append(f"  [{badge.get(s['status'], 'WAIT')}] {s['order']}. {s['name']:8s} ({s['percent']:3d}%)  {s['note']}")
    if snap["events"]:
        lines.append("\nRecent Events:")
        for ev in snap["events"][-5:]:
            lines.append(f"  {ev.get('ts', '')} [{ev.get('type', '')}] {ev.get('message', '')}")
    return "\n".join(lines)

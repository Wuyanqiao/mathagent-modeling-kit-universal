"""Human Gate Decision Manager & Shared Decision Log (`DECISION_LOG.md` + `.mh/decisions.json`).

Provides structured multi-candidate model comparison, local approval workflows, and auditable decision logging.
"""

from __future__ import annotations

import json
import os
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from . import progress

_SAFE_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")


def _now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _decisions_file(ws: Path) -> Path:
    return ws.resolve() / ".mh" / "decisions.json"


def _load_store(ws: Path) -> dict[str, Any]:
    fp = _decisions_file(ws)
    if fp.is_file():
        try:
            data = json.loads(fp.read_text(encoding="utf-8"))
            if isinstance(data, dict) and isinstance(data.get("decisions"), list):
                return data
        except Exception:
            pass
    return {"schema_version": 1, "decisions": []}


def _save_store(ws: Path, store: dict[str, Any]) -> None:
    fp = _decisions_file(ws)
    fp.parent.mkdir(parents=True, exist_ok=True)
    tmp = fp.with_suffix(".json.part")
    tmp.write_text(json.dumps(store, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, fp)
    render_decision_log_md(ws, store)


def render_decision_log_md(ws: Path, store: dict[str, Any] | None = None) -> Path:
    """Render human-readable `DECISION_LOG.md` in workspace root for cross-stage memory & paper justification."""
    ws = ws.resolve()
    data = store if store is not None else _load_store(ws)
    items = data.get("decisions", [])
    lines = [
        "# 数学建模关键决策日志（DECISION_LOG）",
        "",
        "> 自动同步自 `.mh/decisions.json`；记录审题歧义消解、候选模型权衡选型与基线/改进定稿依据，写作阶段可直接引用作模型选择论证。",
        "",
    ]
    if not items:
        lines.append("_暂无已登记的建模决策。_")
    for d in items:
        st = "已定稿" if d.get("status") == "decided" else "待确认 (Human Gate)"
        lines.append(f"## [{d.get('id')}] {d.get('title') or d.get('id')} — {st}")
        lines.append(f"- **阶段**：`{d.get('stage', 'modeling')}` | **更新时间**：`{d.get('updated_at', '')}`")
        if d.get("question"):
            lines.append(f"- **决策问题**：{d['question']}")
        if d.get("context"):
            lines.append(f"- **背景与风险摘要**：{d['context']}")
        opts = d.get("options") or []
        if opts:
            lines.append("")
            lines.append("| 选项 ID | 方案名称 | 优势 | 风险/局限 | 风险等级 |")
            lines.append("| :--- | :--- | :--- | :--- | :--- |")
            for o in opts:
                mark = " ★推荐" if o.get("id") == d.get("recommended") else ""
                chosen_tag = " ✅已选" if o.get("id") == d.get("chosen") else ""
                lines.append(
                    f"| `{o.get('id', '')}` | {o.get('label', '')}{mark}{chosen_tag} | "
                    f"{o.get('pros', '-')} | {o.get('cons', '-')} | {o.get('risk_level', 'low')} |"
                )
        lines.append("")
        if d.get("status") == "decided":
            lines.append(f"- **最终选定**：`{d.get('chosen')}`（决策者：`{d.get('actor', 'user')}`）")
            if d.get("rationale"):
                lines.append(f"- **选型依据**：{d['rationale']}")
            if d.get("rejected_reasons"):
                rej = "; ".join(f"`{k}`: {v}" for k, v in d["rejected_reasons"].items())
                lines.append(f"- **淘汰备选原因**：{rej}")
        lines.append("")
    out = ws / "DECISION_LOG.md"
    out.write_text("\n".join(lines).rstrip() + "\n", encoding="utf-8")
    return out


def _normalize_options(did: str, options: list[Any] | None) -> tuple[list[dict[str, str]], str | None]:
    if options is None:
        return [], None
    if not isinstance(options, list):
        return [], "options must be a list"
    norm_opts: list[dict[str, str]] = []
    seen_ids: set[str] = set()
    for idx, raw in enumerate(options):
        if isinstance(raw, str):
            oid = f"opt_{idx + 1}"
            opt = {
                "id": oid,
                "label": raw.strip() or f"Option {idx + 1}",
                "pros": "",
                "cons": "",
                "risk_level": "low",
            }
        elif isinstance(raw, dict):
            oid = str(raw.get("id") or "").strip() or f"opt_{idx + 1}"
            opt = {
                "id": oid,
                "label": str(raw.get("label") or raw.get("name") or oid or f"Option {idx + 1}").strip(),
                "pros": str(raw.get("pros") or "").strip(),
                "cons": str(raw.get("cons") or "").strip(),
                "risk_level": str(raw.get("risk_level") or "low").strip().lower(),
            }
        else:
            return [], f"Invalid option at index {idx}: expected dict or str"
        if oid in seen_ids:
            return [], f"Duplicate option id '{oid}' in decision '{did}'"
        seen_ids.add(oid)
        norm_opts.append(opt)
    return norm_opts, None


def propose_decision(
    ws: Path,
    decision_id: str,
    *,
    stage: str = "modeling",
    title: str = "",
    question: str = "",
    options: list[dict[str, Any]] | None = None,
    recommended: str = "",
    context: str = "",
) -> dict[str, Any]:
    """Create or update a pending Human Gate decision with structured candidate options."""
    ws = ws.resolve()
    did = (decision_id or "").strip()
    if not _SAFE_ID_RE.fullmatch(did):
        return {"ok": False, "error": f"Invalid decision_id: {decision_id!r}"}

    norm_opts, opt_err = _normalize_options(did, options)
    if opt_err:
        return {"ok": False, "error": opt_err}

    opt_ids = [o["id"] for o in norm_opts]
    rec_opt = (recommended or "").strip()
    if rec_opt:
        if not opt_ids:
            return {"ok": False, "error": f"Recommended option '{rec_opt}' cannot be set when no options are provided"}
        if rec_opt not in opt_ids:
            return {"ok": False, "error": f"Recommended option '{rec_opt}' not in options {opt_ids}"}
    else:
        rec_opt = opt_ids[0] if opt_ids else ""

    store = _load_store(ws)
    existing = next((d for d in store["decisions"] if d.get("id") == did), None)
    now = _now_iso()
    proposed_core = {
        "stage": (stage or "").strip().lower() or "modeling",
        "title": (title or "").strip() or did,
        "question": (question or "").strip(),
        "context": (context or "").strip(),
        "options": norm_opts,
        "recommended": rec_opt,
    }
    keep_approval = False
    if existing is not None and existing.get("status") == "decided":
        existing_choice = existing.get("chosen")
        choice_still_valid = bool(existing_choice) and (not opt_ids or existing_choice in opt_ids)
        keep_approval = choice_still_valid and all(existing.get(k) == v for k, v in proposed_core.items())

    record = {
        "id": did,
        **proposed_core,
        "status": "decided" if keep_approval else "pending",
        "chosen": existing.get("chosen") if keep_approval else None,
        "rationale": existing.get("rationale", "") if keep_approval else "",
        "actor": existing.get("actor", "") if keep_approval else "",
        "rejected_reasons": existing.get("rejected_reasons", {}) if keep_approval else {},
        "created_at": existing.get("created_at", now) if existing else now,
        "updated_at": now,
    }
    if existing is not None:
        existing.update(record)
    else:
        store["decisions"].append(record)
    _save_store(ws, store)
    try:
        progress.append_event(ws, "decision_proposed", f"Proposed decision [{did}]: {record['title']}", stage=record["stage"])
    except Exception:
        pass
    return {"ok": True, "decision": record, "decision_log": str(ws / "DECISION_LOG.md")}


def record_decision(
    ws: Path,
    decision_id: str,
    chosen_option: str,
    *,
    rationale: str = "",
    actor: str = "user",
    rejected_reasons: dict[str, str] | None = None,
    stage: str = "modeling",
    title: str = "",
    question: str = "",
    options: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Atomically finalize a decision choice and regenerate `DECISION_LOG.md`."""
    ws = ws.resolve()
    did = (decision_id or "").strip()
    choice = (chosen_option or "").strip()
    if not _SAFE_ID_RE.fullmatch(did):
        return {"ok": False, "error": f"Invalid decision_id: {decision_id!r}"}
    if not choice:
        return {"ok": False, "error": "chosen_option is required"}
    supplied, opt_err = _normalize_options(did, options)
    if opt_err:
        return {"ok": False, "error": opt_err}

    store = _load_store(ws)
    existing = next((d for d in store["decisions"] if d.get("id") == did), None)
    now = _now_iso()
    previous = (existing or {}).get("options") or []
    if supplied and previous and supplied != previous:
        return {"ok": False, "error": "Options changed. Propose the revised decision before recording a choice."}
    norm_opts = previous or supplied
    opt_ids = [o["id"] for o in norm_opts]
    if opt_ids and choice not in opt_ids:
        return {"ok": False, "error": f"Choice '{choice}' not in options {opt_ids}"}
    if existing is None:
        existing = {
            "id": did,
            "stage": (stage or "").strip().lower() or "modeling",
            "title": (title or "").strip() or did,
            "question": (question or "").strip(),
            "context": "",
            "created_at": now,
        }
        store["decisions"].append(existing)

    if existing.get("chosen") != choice:
        existing.update(rationale="", rejected_reasons={})
    existing.update(
        status="decided", chosen=choice, actor=(actor or "").strip() or "user", updated_at=now,
        rationale=(rationale or "").strip() or existing.get("rationale", ""),
        options=norm_opts or [{"id": choice, "label": choice, "pros": "", "cons": "", "risk_level": "low"}],
        recommended=existing.get("recommended") or choice,
    )
    if isinstance(rejected_reasons, dict):
        existing["rejected_reasons"] = {str(k): str(v) for k, v in rejected_reasons.items()}

    _save_store(ws, store)
    try:
        progress.append_event(
            ws,
            "decision_approved",
            f"Decision [{did}] finalized -> {choice} ({existing['actor']})",
            stage=existing.get("stage", "modeling"),
        )
    except Exception:
        pass
    return {"ok": True, "decision": existing, "decision_log": str(ws / "DECISION_LOG.md")}


def list_decisions(ws: Path) -> dict[str, Any]:
    """List all proposed and finalized decisions for a workspace."""
    ws = ws.resolve()
    store = _load_store(ws)
    items = store.get("decisions", [])
    pending = [d for d in items if d.get("status") != "decided"]
    decided = [d for d in items if d.get("status") == "decided"]
    return {
        "ok": True,
        "count": len(items),
        "pending_count": len(pending),
        "decided_count": len(decided),
        "decision_log": str(ws / "DECISION_LOG.md") if (ws / "DECISION_LOG.md").is_file() else None,
        "items": items,
    }

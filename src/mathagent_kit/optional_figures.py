"""Optional Figure Pool Manager (n <= m <= n+5 elastic plotting workflow).

Allows the agent to generate 1-5 high-value bonus/alternative figures under `figures/_optional/`
in addition to the `n` required core manifest figures (`figures/fig_*.{pdf,png}`), so users can
preview, download, compare, and explicitly choose which optional figures to adopt into the paper.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import quote

from . import progress

MAX_OPTIONAL_FIGURES = 5
_SAFE_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,79}$")
_FIG_EXTS = (".pdf", ".png", ".jpg", ".jpeg", ".webp", ".html", ".pptx", ".svg")


def _opt_dir(ws: Path) -> Path:
    return ws.resolve() / "figures" / "_optional"


def _manifest_path(ws: Path) -> Path:
    return _opt_dir(ws) / "manifest.json"


def _load_manifest(ws: Path) -> dict[str, Any]:
    mp = _manifest_path(ws)
    if mp.is_file():
        try:
            data = json.loads(mp.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                return data
        except Exception:
            pass
    return {"schema_version": 1, "max_optional": MAX_OPTIONAL_FIGURES, "items": {}}


def _save_manifest(ws: Path, data: dict[str, Any]) -> None:
    mp = _manifest_path(ws)
    mp.parent.mkdir(parents=True, exist_ok=True)
    tmp = mp.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, mp)


def list_optional_figures(ws: Path) -> dict[str, Any]:
    """Return all optional figures under figures/_optional/ merged with manifest metadata."""
    ws = ws.resolve()
    odir = _opt_dir(ws)
    man = _load_manifest(ws)
    meta_map = man.get("items") if isinstance(man.get("items"), dict) else {}

    grouped: dict[str, dict[str, str]] = {}
    if odir.is_dir():
        for p in sorted(odir.iterdir()):
            if not p.is_file() or p.name == "manifest.json" or p.name.startswith("."):
                continue
            if p.suffix.lower() not in _FIG_EXTS:
                continue
            stem = p.stem
            if not _SAFE_NAME_RE.fullmatch(stem):
                continue
            grouped.setdefault(stem, {})[p.suffix.lower().lstrip(".")] = p.relative_to(ws).as_posix()

    items: list[dict[str, Any]] = []
    all_names = sorted(set(grouped.keys()) | set(meta_map.keys()))
    for name in all_names:
        files = grouped.get(name, {})
        if not files:
            continue
        meta = meta_map.get(name) if isinstance(meta_map.get(name), dict) else {}
        if "png" in files:
            preview_url = f"/api/raw?path={quote(files['png'])}"
        elif "webp" in files:
            preview_url = f"/api/raw?path={quote(files['webp'])}"
        elif "jpg" in files:
            preview_url = f"/api/raw?path={quote(files['jpg'])}"
        elif "pdf" in files:
            preview_url = f"/api/pdf-page?path={quote(files['pdf'])}&page=1&dpi=160"
        else:
            preview_url = ""
        # Determine adoption status (also check if already promoted to figures/<name>.*)
        adopted = bool(meta.get("adopted")) or any(
            (ws / "figures" / f"{name}.{ext}").is_file() for ext in ("pdf", "png")
        )
        items.append({
            "name": name,
            "title": meta.get("title") or name,
            "reason": meta.get("reason") or "AI 补充的高价值备选视角图，可供选择是否纳入正文。",
            "suggested_section": meta.get("suggested_section") or "按需插入对应模型分析章节",
            "category": meta.get("category") or "bonus",
            "status": "adopted" if adopted else ("rejected" if meta.get("rejected") else "pending"),
            "adopted": adopted,
            "rejected": bool(meta.get("rejected")) and not adopted,
            "adopted_at": meta.get("adopted_at"),
            "files": files,
            "preview_url": preview_url,
            "download_urls": {ext: f"/api/download?path={quote(rel)}" for ext, rel in files.items()},
        })

    return {
        "ok": True,
        "count": len(items),
        "max_optional": MAX_OPTIONAL_FIGURES,
        "remaining_slots": max(0, MAX_OPTIONAL_FIGURES - len(items)),
        "pending_count": sum(1 for it in items if it["status"] == "pending"),
        "adopted_count": sum(1 for it in items if it["adopted"]),
        "items": items,
    }


def register_optional_figure(
    ws: Path,
    name: str,
    *,
    title: str = "",
    reason: str = "",
    suggested_section: str = "",
    category: str = "bonus",
) -> dict[str, Any]:
    """Register metadata for a bonus figure placed under figures/_optional/ (capped at 5)."""
    ws = ws.resolve()
    fig = (name or "").strip()
    if not _SAFE_NAME_RE.fullmatch(fig):
        return {"ok": False, "error": f"Invalid optional figure name: {name!r}"}
    man = _load_manifest(ws)
    items = man.setdefault("items", {})
    if fig not in items and len(items) >= MAX_OPTIONAL_FIGURES:
        return {
            "ok": False,
            "error": f"Optional figure pool is full ({len(items)}/{MAX_OPTIONAL_FIGURES}). Allowed range is n <= m <= n+5.",
        }
    existing = items.get(fig) if isinstance(items.get(fig), dict) else {}
    items[fig] = {
        **existing,
        "title": title or existing.get("title") or fig,
        "reason": reason or existing.get("reason") or "",
        "suggested_section": suggested_section or existing.get("suggested_section") or "",
        "category": category or existing.get("category") or "bonus",
        "registered_at": existing.get("registered_at") or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }
    _save_manifest(ws, man)
    return {"ok": True, "name": fig, "total_optional": len(items), "max_optional": MAX_OPTIONAL_FIGURES}


def adopt_optional_figure(ws: Path, name: str) -> dict[str, Any]:
    """Promote figures/_optional/<name>.* into core figures/<name>.* and emit paper include snippets."""
    ws = ws.resolve()
    fig = (name or "").strip()
    if not _SAFE_NAME_RE.fullmatch(fig):
        return {"ok": False, "error": f"Invalid figure name: {name!r}"}
    odir = _opt_dir(ws)
    if not odir.is_dir():
        return {"ok": False, "error": "figures/_optional directory not found"}

    fig_dir = ws / "figures"
    fig_dir.mkdir(parents=True, exist_ok=True)
    copied: list[str] = []
    hashes: dict[str, str] = {}
    for ext in _FIG_EXTS:
        src = odir / f"{fig}{ext}"
        if not src.is_file():
            continue
        dst = fig_dir / f"{fig}{ext}"
        tmp = fig_dir / f".{fig}{ext}.part"
        shutil.copy2(src, tmp)
        os.replace(tmp, dst)
        copied.append(dst.relative_to(ws).as_posix())
        hashes[ext.lstrip(".")] = hashlib.sha256(dst.read_bytes()).hexdigest()

    if not copied:
        return {"ok": False, "error": f"No files found for optional figure '{fig}' under figures/_optional/"}

    man = _load_manifest(ws)
    items = man.setdefault("items", {})
    rec = items.setdefault(fig, {"title": fig})
    rec["adopted"] = True
    rec["rejected"] = False
    rec["adopted_at"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    rec["copied"] = copied
    rec["sha256"] = hashes
    _save_manifest(ws, man)

    primary_latex = f"figures/{fig}.pdf" if f"figures/{fig}.pdf" in copied else copied[0]
    primary_md = f"../figures/{fig}.png" if f"figures/{fig}.png" in copied else f"../{copied[0]}"
    title_str = rec.get("title") or fig
    try:
        progress.append_event(ws, "optional_adopt", f"采纳备选图进入正文: {fig} ({title_str})", stage="figures")
    except Exception:
        pass

    return {
        "ok": True,
        "name": fig,
        "copied": copied,
        "latex_snippet": f"\\includegraphics[width=0.88\\textwidth]{{{primary_latex}}}",
        "markdown_snippet": f"![{title_str}]({primary_md})",
        "next_step": "请将该图编入论文对应章节，并运行 `mma impact check --workspace .` 复核图号与上下文牵连。",
    }


def reject_optional_figure(ws: Path, name: str) -> dict[str, Any]:
    """Mark an optional figure as not selected for paper (and remove promoted copy if previously adopted)."""
    ws = ws.resolve()
    fig = (name or "").strip()
    if not _SAFE_NAME_RE.fullmatch(fig):
        return {"ok": False, "error": f"Invalid figure name: {name!r}"}
    man = _load_manifest(ws)
    items = man.setdefault("items", {})
    rec = items.setdefault(fig, {"title": fig})
    # If previously promoted via adopt, cleanly withdraw promoted files from figures/
    removed: list[str] = []
    if rec.get("adopted") and isinstance(rec.get("copied"), list):
        for rel in rec["copied"]:
            p = ws / rel
            if p.is_file() and p.parent.resolve() == (ws / "figures").resolve():
                try:
                    p.unlink()
                    removed.append(rel)
                except OSError:
                    pass
    rec["adopted"] = False
    rec["rejected"] = True
    _save_manifest(ws, man)
    return {"ok": True, "name": fig, "status": "rejected", "removed_promoted": removed}

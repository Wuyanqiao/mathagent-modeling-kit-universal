"""Zero-dependency local real-time Web Dashboard for previewing modeling progress and artifacts.

Works alongside ANY coding agent (Antigravity, DSH, Codex, Claude Code, Cursor) in interactive or
fully autonomous mode. Uses only Python stdlib HTTP server + bundled offline Temml for real LaTeX
math rendering + optional PyMuPDF/python-docx for rich PDF page and Word (images/tables) previews.
"""

from __future__ import annotations

import csv
import hashlib
import html
import io
import json
import mimetypes
import os
import re
import shutil
import signal
import socket
import subprocess
import sys
import threading
import urllib.request
import webbrowser
import xml.etree.ElementTree as ET
import zipfile
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, quote, unquote, urlparse

from . import decisions, gates, optional_figures, paths, progress

_TEMML_DIST_DIR = paths.DOCX_ENGINE_DIR / "node_modules" / "temml" / "dist"
_SAFE_FIG_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,79}$")


def list_ab_candidates(ws: Path) -> dict[str, Any]:
    """Scan workspace/figures/_ab/<fig_name>/ for A/B architecture diagram candidates."""
    ws = ws.resolve()
    ab_root = ws / "figures" / "_ab"
    sel_file = ws / ".mh" / "ab_selections.json"
    selections: dict[str, Any] = {}
    if sel_file.is_file():
        try:
            selections = json.loads(sel_file.read_text(encoding="utf-8"))
        except Exception:
            selections = {}

    groups: list[dict[str, Any]] = []
    if ab_root.is_dir():
        for gdir in sorted(p for p in ab_root.iterdir() if p.is_dir() and _SAFE_FIG_NAME_RE.fullmatch(p.name)):
            meta: dict[str, Any] = {}
            meta_p = gdir / "meta.json"
            if meta_p.is_file():
                try:
                    meta = json.loads(meta_p.read_text(encoding="utf-8"))
                except Exception:
                    meta = {}
            cands: dict[str, Any] = {}
            for side in ("A", "B"):
                files = {}
                for ext in (".html", ".pdf", ".png", ".pptx"):
                    fp = gdir / f"{side}{ext}"
                    if fp.is_file():
                        files[ext.lstrip(".")] = fp.relative_to(ws).as_posix()
                if not files:
                    continue
                if "png" in files:
                    preview_url = f"/api/raw?path={quote(files['png'])}"
                elif "pdf" in files:
                    preview_url = f"/api/pdf-page?path={quote(files['pdf'])}&page=1&dpi=160"
                else:
                    preview_url = ""
                cands[side] = {
                    "label": (meta.get(side) or {}).get("label") or (f"方案 {side}"),
                    "note": (meta.get(side) or {}).get("note") or "",
                    "files": files,
                    "preview_url": preview_url,
                }
            if cands:
                groups.append({
                    "figure": gdir.name,
                    "selected": (selections.get(gdir.name) or {}).get("choice"),
                    "selected_at": (selections.get(gdir.name) or {}).get("selected_at"),
                    "candidates": cands,
                })
    return {"ok": True, "count": len(groups), "groups": groups, "selections": selections}


def select_ab_candidate(ws: Path, figure_name: str, choice: str) -> dict[str, Any]:
    """Atomically promote figures/_ab/<figure_name>/<choice>.* to figures/<figure_name>.*."""
    ws = ws.resolve()
    fig = (figure_name or "").strip()
    side = (choice or "").strip().upper()
    if not _SAFE_FIG_NAME_RE.fullmatch(fig):
        return {"ok": False, "error": f"Invalid figure name: {figure_name!r}"}
    if side not in ("A", "B"):
        return {"ok": False, "error": f"Choice must be 'A' or 'B', got {choice!r}"}

    gdir = ws / "figures" / "_ab" / fig
    if not gdir.is_dir():
        return {"ok": False, "error": f"A/B candidate directory not found: figures/_ab/{fig}"}

    copied: list[str] = []
    hashes: dict[str, str] = {}
    fig_dir = ws / "figures"
    fig_dir.mkdir(parents=True, exist_ok=True)
    for ext in (".html", ".pdf", ".png", ".pptx"):
        src = gdir / f"{side}{ext}"
        if not src.is_file():
            continue
        dst = fig_dir / f"{fig}{ext}"
        tmp = fig_dir / f".{fig}{ext}.part"
        shutil.copy2(src, tmp)
        os.replace(tmp, dst)
        rel = dst.relative_to(ws).as_posix()
        copied.append(rel)
        hashes[ext.lstrip(".")] = hashlib.sha256(dst.read_bytes()).hexdigest()

    if not copied:
        return {"ok": False, "error": f"No candidate files found for {fig}/{side}.*"}

    sel_file = ws / ".mh" / "ab_selections.json"
    sel_file.parent.mkdir(parents=True, exist_ok=True)
    selections: dict[str, Any] = {}
    if sel_file.is_file():
        try:
            selections = json.loads(sel_file.read_text(encoding="utf-8"))
        except Exception:
            selections = {}
    record = {
        "figure": fig,
        "choice": side,
        "copied": copied,
        "sha256": hashes,
        "selected_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }
    selections[fig] = record
    sel_file.write_text(json.dumps(selections, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    try:
        progress.append_event(ws, "ab_select", f"Adopted A/B candidate {side} for {fig}", stage="figures")
    except Exception:
        pass
    return {"ok": True, **record}


def _find_free_port(preferred: int = 18765) -> int:
    for port in range(preferred, preferred + 80):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            try:
                s.bind(("127.0.0.1", port))
                return port
            except OSError:
                continue
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def _safe_resolve(ws: Path, rel: str) -> Path | None:
    if not rel:
        return None
    cleaned = unquote(rel).lstrip("/\\")
    target = (ws / cleaned).resolve()
    try:
        target.relative_to(ws.resolve())
    except ValueError:
        return None
    return target if target.is_file() else None


def _workspace_fingerprint(ws: Path) -> tuple[Any, ...]:
    """Cheap mtime+size fingerprint across key workspace dirs to avoid redundant full scans."""
    parts: list[tuple[str, int, int]] = []
    for rel in (
        "PROBLEM_ANALYSIS.md", "TOPIC_PLAN.md", "MODELING_REPORT.md", "RESULTS.md",
        "FIGURE_REPORT.md", "SUBMISSION_CHECK.md", "AUTO_REVIEW.md", "PROGRESS.md",
        ".mh/progress.json", ".mh/events.jsonl", ".mh/gate_results.json",
        ".mh/vision_ledger.json", ".mh/writing_spec.json",
    ):
        p = ws / rel
        try:
            st = p.stat()
            parts.append((rel, int(st.st_mtime_ns), st.st_size))
        except OSError:
            pass
    for sub in ("code", "figures", "figures/_optional", "figures/_ab", "paper", "results"):
        d = ws / sub
        if not d.is_dir():
            continue
        try:
            cnt = 0
            max_mt = 0
            total_sz = 0
            for entry in os.scandir(d):
                if entry.name.startswith(".") or entry.name == "__pycache__":
                    continue
                try:
                    st = entry.stat()
                    cnt += 1
                    total_sz += st.st_size
                    if st.st_mtime_ns > max_mt:
                        max_mt = st.st_mtime_ns
                except OSError:
                    continue
            parts.append((f"dir:{sub}", max_mt, cnt * 1000003 + total_sz))
        except OSError:
            pass
    return tuple(parts)


def _render_markdown_basic(md_text: str, rel_dir: str) -> str:
    """Clean Markdown -> HTML renderer with offline Temml math hooks (data-tex)."""
    lines = md_text.replace("\r\n", "\n").splitlines()
    out: list[str] = []
    in_code = False
    code_lang = ""
    code_buf: list[str] = []
    in_math = False
    math_buf: list[str] = []
    in_table = False
    table_rows: list[list[str]] = []

    def flush_table() -> None:
        nonlocal in_table, table_rows
        if not in_table or not table_rows:
            in_table = False
            table_rows = []
            return
        html_rows = ["<div class='tbl-wrap'><table>"]
        for idx, cells in enumerate(table_rows):
            if idx == 1 and all(re.fullmatch(r"[:\-\s]+", c) for c in cells):
                continue
            tag = "th" if idx == 0 else "td"
            row_h = "".join(f"<{tag}>{_inline_md(c, rel_dir)}</{tag}>" for c in cells)
            html_rows.append(f"<tr>{row_h}</tr>")
        html_rows.append("</table></div>")
        out.append("".join(html_rows))
        in_table = False
        table_rows = []

    for ln in lines:
        s = ln.strip()
        if s.startswith("```"):
            flush_table()
            if not in_code:
                in_code = True
                code_lang = html.escape(s[3:].strip())
                code_buf = []
            else:
                out.append(f"<pre class='code-block'><code class='lang-{code_lang}'>{html.escape(chr(10).join(code_buf))}</code></pre>")
                in_code = False
            continue
        if in_code:
            code_buf.append(ln)
            continue
        if s == "$$":
            flush_table()
            if not in_math:
                in_math = True
                math_buf = []
            else:
                tex = "\n".join(math_buf).strip()
                esc = html.escape(tex, quote=True)
                out.append(f"<div class='math-block' data-tex=\"{esc}\">{esc}</div>")
                in_math = False
            continue
        if in_math:
            math_buf.append(ln)
            continue
        if s.startswith("$$") and s.endswith("$$") and len(s) > 4:
            flush_table()
            tex = s[2:-2].strip()
            esc = html.escape(tex, quote=True)
            out.append(f"<div class='math-block' data-tex=\"{esc}\">{esc}</div>")
            continue
        if s.startswith("|") and s.endswith("|") and s.count("|") >= 2:
            in_table = True
            cells = [c.strip() for c in s.strip("|").split("|")]
            table_rows.append(cells)
            continue
        flush_table()
        if not s:
            continue
        m_h = re.match(r"^(#{1,6})\s+(.+)$", ln)
        if m_h:
            lvl = len(m_h.group(1))
            out.append(f"<h{lvl}>{_inline_md(m_h.group(2), rel_dir)}</h{lvl}>")
        elif s.startswith("> "):
            out.append(f"<blockquote>{_inline_md(s[2:], rel_dir)}</blockquote>")
        elif re.match(r"^[-*]\s+", s):
            li_text = re.sub(r"^[-*]\s+", "", s)
            out.append(f"<li class='md-li'>{_inline_md(li_text, rel_dir)}</li>")
        else:
            out.append(f"<p>{_inline_md(ln, rel_dir)}</p>")
    flush_table()
    return "\n".join(out)


def _inline_md(text: str, rel_dir: str) -> str:
    def repl_img(m: re.Match[str]) -> str:
        alt = html.escape(m.group(1))
        src = m.group(2).strip().split()[0]
        if not src.startswith(("http://", "https://", "/")):
            joined = Path(rel_dir, src).as_posix()
            norm = os.path.normpath(joined).replace("\\", "/")
            if norm.lower().endswith(".pdf"):
                url = f"/api/pdf-page?path={quote(norm)}&page=1&dpi=150"
            else:
                url = f"/api/raw?path={quote(norm)}"
        else:
            url = html.escape(src)
        return f"<figure class='md-fig'><img src='{url}' alt='{alt}' loading='lazy'/><figcaption>{alt}</figcaption></figure>"

    imgs: list[str] = []
    def hold_img(m: re.Match[str]) -> str:
        imgs.append(repl_img(m))
        return f"@@IMG{len(imgs)-1}@@"

    maths: list[str] = []
    def hold_math(m: re.Match[str]) -> str:
        tex = html.escape(m.group(1).strip(), quote=True)
        maths.append(f"<span class='inline-math' data-tex=\"{tex}\">{tex}</span>")
        return f"@@MATH{len(maths)-1}@@"

    s = re.sub(r"!\[([^\]]*)\]\(([^)]+)\)", hold_img, text)
    s = re.sub(r"(?<!\\)\$([^$\n]+?)\$", hold_math, s)
    s = html.escape(s)
    s = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", s)
    s = re.sub(r"`([^`]+)`", r"<code class='inline-code'>\1</code>", s)
    for idx, tag in enumerate(maths):
        s = s.replace(f"@@MATH{idx}@@", tag)
    for idx, tag in enumerate(imgs):
        s = s.replace(f"@@IMG{idx}@@", tag)
    return s


def _preview_docx(docx_path: Path, rel_path: str = "") -> dict[str, Any]:
    """Rich .docx preview preserving document order for headings, paragraphs, tables, OMML equations, and embedded images."""
    try:
        with zipfile.ZipFile(docx_path, "r") as zf:
            doc_xml = ET.fromstring(zf.read("word/document.xml"))
            rels_map: dict[str, str] = {}
            if "word/_rels/document.xml.rels" in zf.namelist():
                rels_xml = ET.fromstring(zf.read("word/_rels/document.xml.rels"))
                for rel in rels_xml:
                    rid = rel.attrib.get("Id")
                    target = rel.attrib.get("Target", "")
                    if rid and target:
                        rels_map[rid] = target
            media_names = [n for n in zf.namelist() if n.startswith("word/media/")]

        w_ns = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
        m_ns = "{http://schemas.openxmlformats.org/officeDocument/2006/math}"
        a_ns = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
        r_ns = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"

        body = doc_xml.find(f"{w_ns}body")
        if body is None:
            return {"ok": False, "error": "word/document.xml missing body"}

        items: list[dict[str, Any]] = []
        para_count = 0
        table_count = 0
        math_count = 0
        img_count = 0

        for child in body:
            if child.tag == f"{w_ns}p":
                para_count += 1
                pstyle = "Normal"
                ppr = child.find(f"{w_ns}pPr")
                if ppr is not None:
                    ps = ppr.find(f"{w_ns}pStyle")
                    if ps is not None:
                        pstyle = ps.attrib.get(f"{w_ns}val", "Normal")

                # Collect embedded images in this paragraph
                for blip in child.findall(f".//{a_ns}blip"):
                    rid = blip.attrib.get(f"{r_ns}embed")
                    if rid and rid in rels_map:
                        media_rel = rels_map[rid].lstrip("/")
                        if not media_rel.startswith("word/"):
                            media_rel = "word/" + media_rel
                        img_count += 1
                        items.append({
                            "type": "image",
                            "media": media_rel,
                            "url": f"/api/docx-media?path={quote(rel_path)}&name={quote(media_rel)}",
                        })

                omaths = child.findall(f".//{m_ns}oMath")
                math_count += len(omaths)
                txt = "".join(t.text or "" for t in child.iter() if t.tag in (f"{w_ns}t", f"{m_ns}t")).strip()
                if txt:
                    items.append({
                        "type": "paragraph",
                        "style": pstyle,
                        "text": txt,
                        "has_math": len(omaths) > 0,
                    })

            elif child.tag == f"{w_ns}tbl":
                table_count += 1
                rows = []
                for tr in child.findall(f"{w_ns}tr")[:30]:
                    row_cells = []
                    for tc in tr.findall(f"{w_ns}tc"):
                        cell_txt = "".join(
                            t.text or "" for t in tc.iter() if t.tag in (f"{w_ns}t", f"{m_ns}t")
                        ).strip()
                        row_cells.append(cell_txt)
                    rows.append(row_cells)
                if rows:
                    items.append({"type": "table", "rows": rows})

        return {
            "ok": True,
            "paragraphs": para_count,
            "tables_count": table_count,
            "media_count": len(media_names),
            "images_embedded": img_count,
            "equations_count": math_count,
            "blocks": items[:360],
        }
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def _read_docx_media(docx_path: Path, member: str) -> tuple[bytes, str] | None:
    if not member.startswith("word/media/") or ".." in member:
        return None
    try:
        with zipfile.ZipFile(docx_path, "r") as zf:
            raw = zf.read(member)
        mime, _ = mimetypes.guess_type(member)
        return raw, mime or "application/octet-stream"
    except Exception:
        return None


def _pdf_page_count(pdf_path: Path) -> int:
    try:
        import fitz
        with fitz.open(str(pdf_path)) as doc:
            return len(doc)
    except Exception:
        return 0


def _render_pdf_page_png(pdf_path: Path, page_num: int = 1, dpi: int = 150) -> bytes | None:
    try:
        import fitz
        with fitz.open(str(pdf_path)) as doc:
            idx = max(0, min(len(doc) - 1, page_num - 1))
            pix = doc[idx].get_pixmap(matrix=fitz.Matrix(dpi / 72.0, dpi / 72.0), alpha=False)
            return pix.tobytes("png")
    except Exception:
        return None


def _build_deliverables_bundle(ws: Path) -> tuple[bytes, str]:
    """Build an in-memory ZIP bundle of all final modeling deliverables for one-click download."""
    ws = ws.resolve()
    buf = io.BytesIO()
    seen: set[str] = set()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        def _add(p: Path) -> None:
            if not p.is_file():
                return
            rel = p.relative_to(ws).as_posix()
            if rel in seen:
                return
            seen.add(rel)
            try:
                zf.write(p, arcname=rel)
            except OSError:
                pass

        for root_doc in (
            "PROBLEM_ANALYSIS.md", "TOPIC_PLAN.md", "MODELING_REPORT.md",
            "RESULTS.md", "FIGURE_REPORT.md", "SUBMISSION_CHECK.md",
            "AUTO_REVIEW.md", "PROGRESS.md",
        ):
            _add(ws / root_doc)

        for folder, exts in (
            ("paper", {".pdf", ".docx", ".tex", ".md", ".bib", ".cls", ".sty"}),
            ("figures", {".pdf", ".png", ".jpg", ".jpeg", ".webp", ".svg", ".pptx", ".html", ".json"}),
            ("code", {".py", ".json", ".csv", ".txt", ".md"}),
            ("results", {".json", ".csv", ".md", ".xlsx"}),
        ):
            d = ws / folder
            if not d.is_dir():
                continue
            for p in sorted(d.rglob("*")):
                if not p.is_file() or p.suffix.lower() not in exts:
                    continue
                if any(part.startswith(".") or part in ("__pycache__", "_tmp") for part in p.relative_to(d).parts):
                    continue
                if p.stat().st_size > 50 * 1024 * 1024:
                    continue
                _add(p)

    safe_stem = re.sub(r"[^A-Za-z0-9_\u4e00-\u9fff-]+", "_", ws.name).strip("_") or "mathagent"
    return buf.getvalue(), f"{safe_stem}_deliverables.zip"


def _content_disposition_attachment(filename: str) -> str:
    ascii_fallback = re.sub(r"[^A-Za-z0-9._-]+", "_", filename).strip("_") or "download"
    utf8_encoded = quote(filename, safe="")
    return f'attachment; filename="{ascii_fallback}"; filename*=UTF-8\'\'{utf8_encoded}'


DASHBOARD_HTML = r"""<!DOCTYPE html>
<html lang="zh-CN" data-theme="light">
<head>
<meta charset="utf-8"/>
<meta name="viewport" content="width=device-width,initial-scale=1"/>
<title>MathAgent · 成果展示台</title>
<link rel="stylesheet" href="/api/temml/Temml-Local.css"/>
<script src="/api/temml/temml.min.js"></script>
<script>
(function(){
  try {
    var saved = localStorage.getItem('mma_preview_theme');
    if (saved === 'dark' || saved === 'light') {
      document.documentElement.dataset.theme = saved;
    } else if (window.matchMedia && window.matchMedia('(prefers-color-scheme: dark)').matches) {
      document.documentElement.dataset.theme = 'dark';
    }
  } catch (e) {}
})();
</script>
<style>
:root, [data-theme="light"] {
  --bg: #f7f6f2;
  --surface: #ffffff;
  --surface-2: #f1efe9;
  --surface-hover: #eae7df;
  --border: #e5e2d9;
  --border-strong: #d3cec2;
  --text: #1b2230;
  --text-soft: #4e596c;
  --muted: #7c8698;
  --accent: #2563eb;
  --accent-soft: rgba(37, 99, 235, 0.09);
  --ok: #15803d;
  --ok-soft: rgba(21, 128, 61, 0.10);
  --warn: #b45309;
  --warn-soft: rgba(180, 83, 9, 0.11);
  --fail: #b91c1c;
  --fail-soft: rgba(185, 28, 28, 0.10);
  --shadow-sm: 0 1px 2px rgba(20, 26, 38, 0.04);
  --shadow-md: 0 8px 24px rgba(20, 26, 38, 0.06);
  --header-bg: rgba(247, 246, 242, 0.86);
  --font: "Inter", "PingFang SC", "Hiragino Sans GB", "Microsoft YaHei", -apple-system, BlinkMacSystemFont, sans-serif;
  --serif: "Noto Serif SC", "Songti SC", Georgia, serif;
  --mono: "JetBrains Mono", "Cascadia Code", Consolas, monospace;
}
[data-theme="dark"] {
  --bg: #0d1117;
  --surface: #141a22;
  --surface-2: #1b232e;
  --surface-hover: #222c3a;
  --border: #242e3c;
  --border-strong: #324052;
  --text: #edf2f7;
  --text-soft: #b8c4d4;
  --muted: #7f90a6;
  --accent: #60a5fa;
  --accent-soft: rgba(96, 165, 250, 0.14);
  --ok: #4ade80;
  --ok-soft: rgba(74, 222, 128, 0.13);
  --warn: #fbbf24;
  --warn-soft: rgba(251, 191, 36, 0.13);
  --fail: #f87171;
  --fail-soft: rgba(248, 113, 113, 0.14);
  --shadow-sm: 0 1px 3px rgba(0, 0, 0, 0.28);
  --shadow-md: 0 12px 28px rgba(0, 0, 0, 0.36);
  --header-bg: rgba(13, 17, 23, 0.84);
}
* { box-sizing: border-box; }
html, body { margin: 0; padding: 0; background: var(--bg); color: var(--text); font-family: var(--font); font-size: 14px; line-height: 1.6; -webkit-font-smoothing: antialiased; transition: background .25s ease, color .25s ease; }
a { color: inherit; text-decoration: none; }

/* Minimalist Translucent Header */
header {
  position: sticky; top: 0; z-index: 30;
  background: var(--header-bg); backdrop-filter: blur(14px); -webkit-backdrop-filter: blur(14px);
  border-bottom: 1px solid var(--border);
}
.header-inner {
  max-width: 1320px; margin: 0 auto; padding: 14px 28px;
  display: flex; align-items: center; justify-content: space-between; gap: 16px; flex-wrap: wrap;
}
.brand { display: flex; align-items: center; gap: 12px; min-width: 0; }
.brand-mark {
  width: 30px; height: 30px; border-radius: 9px;
  background: linear-gradient(135deg, var(--accent), #6366f1);
  color: #fff; display: grid; place-items: center; font-weight: 700; font-size: 13px; letter-spacing: -.03em; flex-shrink: 0;
  box-shadow: 0 4px 12px rgba(37, 99, 235, 0.22);
}
.brand-text { min-width: 0; }
.brand-title { font-weight: 650; font-size: 15px; letter-spacing: -.01em; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; max-width: 480px; }
.brand-sub { display: flex; align-items: center; gap: 8px; font-size: 12px; color: var(--muted); }
.live-dot { width: 7px; height: 7px; border-radius: 50%; background: var(--ok); display: inline-block; box-shadow: 0 0 0 3px var(--ok-soft); }

.actions { display: flex; align-items: center; gap: 8px; }
.btn {
  display: inline-flex; align-items: center; gap: 6px;
  background: var(--surface); color: var(--text); border: 1px solid var(--border);
  border-radius: 9px; padding: 7px 13px; font-size: 13px; font-weight: 500; cursor: pointer;
  transition: all .18s ease; box-shadow: var(--shadow-sm);
}
.btn:hover { background: var(--surface-hover); border-color: var(--border-strong); transform: translateY(-1px); }
.btn-primary { background: var(--accent); color: #fff; border-color: var(--accent); }
.btn-primary:hover { filter: brightness(1.06); background: var(--accent); border-color: var(--accent); color: #fff; }
.btn-ghost { background: transparent; border-color: transparent; box-shadow: none; color: var(--text-soft); }
.btn-ghost:hover { background: var(--surface-2); color: var(--text); transform: none; }
.btn-sm { padding: 5px 10px; font-size: 12px; border-radius: 7px; }
.btn-ok { background: var(--ok-soft); color: var(--ok); border-color: transparent; }
.btn-ok:hover { background: var(--ok); color: #fff; border-color: var(--ok); }

/* Layout Container */
.wrap { max-width: 1320px; margin: 0 auto; padding: 26px 28px 64px; }

/* Navigation Pills */
.nav-row {
  display: flex; align-items: center; justify-content: space-between; gap: 16px; flex-wrap: wrap;
  margin-bottom: 24px;
}
.tabs {
  display: inline-flex; gap: 4px; padding: 4px;
  background: var(--surface-2); border: 1px solid var(--border); border-radius: 12px;
}
.tab {
  background: transparent; color: var(--text-soft); border: none; border-radius: 9px;
  padding: 7px 16px; font-size: 13px; font-weight: 500; cursor: pointer; transition: all .18s ease;
  display: inline-flex; align-items: center; gap: 6px;
}
.tab:hover { color: var(--text); }
.tab.active { background: var(--surface); color: var(--text); box-shadow: var(--shadow-sm); font-weight: 600; }
.tab-badge {
  padding: 1px 6px; border-radius: 999px; font-size: 11px; font-weight: 600;
  background: var(--accent-soft); color: var(--accent);
}

/* Cards & Surfaces */
.card {
  background: var(--surface); border: 1px solid var(--border); border-radius: 16px;
  padding: 22px 24px; box-shadow: var(--shadow-sm);
}
.section-head {
  display: flex; align-items: baseline; justify-content: space-between; gap: 12px;
  margin: 0 0 16px;
}
.section-head h2 { margin: 0; font-size: 16px; font-weight: 650; letter-spacing: -.01em; }
.section-head .hint { font-size: 12.5px; color: var(--muted); }
.hidden { display: none !important; }

/* Overview Hero & Stage Strip */
.hero-grid { display: grid; grid-template-columns: 1.55fr 1fr; gap: 20px; margin-bottom: 20px; }
@media (max-width: 960px) { .hero-grid { grid-template-columns: 1fr; } }
.hero-title { font-size: 22px; font-weight: 700; letter-spacing: -.02em; margin: 0 0 6px; }
.hero-meta { display: flex; flex-wrap: wrap; gap: 8px; margin-bottom: 18px; color: var(--text-soft); font-size: 13px; }
.chip {
  display: inline-flex; align-items: center; gap: 5px;
  padding: 3px 10px; border-radius: 999px; font-size: 12px; font-weight: 500;
  background: var(--surface-2); color: var(--text-soft); border: 1px solid var(--border);
}
.chip.ok { background: var(--ok-soft); color: var(--ok); border-color: transparent; }
.chip.warn { background: var(--warn-soft); color: var(--warn); border-color: transparent; }
.chip.fail { background: var(--fail-soft); color: var(--fail); border-color: transparent; }
.chip.accent { background: var(--accent-soft); color: var(--accent); border-color: transparent; }

.kpi-strip { display: grid; grid-template-columns: repeat(4, 1fr); gap: 12px; margin-top: 18px; }
@media (max-width: 720px) { .kpi-strip { grid-template-columns: repeat(2, 1fr); } }
.kpi {
  padding: 12px 14px; border-radius: 12px; background: var(--surface-2); border: 1px solid var(--border);
}
.kpi-lbl { font-size: 11.5px; color: var(--muted); }
.kpi-val { font-size: 19px; font-weight: 700; margin-top: 2px; letter-spacing: -.02em; }

.stage-strip { display: grid; grid-template-columns: repeat(6, 1fr); gap: 10px; margin-bottom: 22px; }
@media (max-width: 960px) { .stage-strip { grid-template-columns: repeat(2, 1fr); } }
.stage-node {
  background: var(--surface); border: 1px solid var(--border); border-radius: 12px;
  padding: 12px 14px; transition: border-color .2s;
}
.stage-node.passed { border-color: rgba(21,128,61,0.38); }
.stage-node.running { border-color: var(--accent); }
.stage-node.failed { border-color: var(--fail); }
.stage-top { display: flex; justify-content: space-between; align-items: center; font-size: 12.5px; font-weight: 600; margin-bottom: 8px; }
.stage-bar { height: 4px; border-radius: 99px; background: var(--surface-2); overflow: hidden; }
.stage-bar > span { display: block; height: 100%; background: var(--accent); border-radius: 99px; transition: width .35s ease; }
.stage-node.passed .stage-bar > span { background: var(--ok); }
.stage-node.failed .stage-bar > span { background: var(--fail); }
.stage-note { font-size: 11.5px; color: var(--muted); margin-top: 6px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }

/* Deliverable Rows */
.deliv-list { display: flex; flex-direction: column; gap: 8px; }
.deliv-row {
  display: flex; align-items: center; justify-content: space-between; gap: 12px;
  padding: 11px 14px; border-radius: 12px; background: var(--surface-2); border: 1px solid transparent;
  transition: all .15s ease;
}
.deliv-row:hover { border-color: var(--border-strong); background: var(--surface-hover); }
.deliv-info { min-width: 0; cursor: pointer; flex: 1; }
.deliv-name { font-weight: 600; font-size: 13.5px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.deliv-meta { font-size: 12px; color: var(--muted); }
.deliv-btns { display: flex; align-items: center; gap: 6px; flex-shrink: 0; }

/* Split Reader */
.split { display: grid; grid-template-columns: 270px 1fr; gap: 20px; align-items: start; }
@media (max-width: 900px) { .split { grid-template-columns: 1fr; } }
.side-list { display: flex; flex-direction: column; gap: 4px; max-height: 76vh; overflow-y: auto; padding-right: 4px; }
.file-row {
  display: flex; align-items: center; justify-content: space-between; gap: 8px;
  padding: 9px 11px; border-radius: 10px; cursor: pointer; font-size: 13px; color: var(--text-soft);
  transition: background .15s;
}
.file-row:hover { background: var(--surface-2); color: var(--text); }
.file-row.active { background: var(--accent-soft); color: var(--accent); font-weight: 600; }
.viewer-bar {
  display: flex; align-items: center; justify-content: space-between; gap: 12px; flex-wrap: wrap;
  padding-bottom: 14px; margin-bottom: 16px; border-bottom: 1px solid var(--border);
}

/* Gallery Grid */
.fig-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(300px, 1fr)); gap: 18px; }
.fig-card {
  background: var(--surface); border: 1px solid var(--border); border-radius: 14px; overflow: hidden;
  display: flex; flex-direction: column; transition: transform .18s ease, box-shadow .18s ease, border-color .18s ease;
}
.fig-card:hover { transform: translateY(-2px); box-shadow: var(--shadow-md); border-color: var(--border-strong); }
.fig-card.adopted { border-color: rgba(21,128,61,0.45); }
.fig-thumb-wrap {
  background: #ffffff; border-bottom: 1px solid var(--border);
  height: 215px; display: flex; align-items: center; justify-content: center; padding: 10px; cursor: zoom-in;
}
.fig-thumb-wrap img { max-width: 100%; max-height: 100%; object-fit: contain; display: block; }
.fig-body { padding: 14px 16px; display: flex; flex-direction: column; gap: 8px; flex: 1; }
.fig-title { font-weight: 650; font-size: 13.5px; display: flex; justify-content: space-between; align-items: center; gap: 8px; }
.fig-desc { font-size: 12.5px; color: var(--text-soft); line-height: 1.5; }
.fig-foot { display: flex; align-items: center; justify-content: space-between; gap: 8px; flex-wrap: wrap; margin-top: auto; padding-top: 6px; }
.fmt-links { display: flex; gap: 5px; flex-wrap: wrap; }

/* Optional & AB Showcase Banners */
.showcase-box {
  background: var(--surface-2); border: 1px solid var(--border); border-radius: 16px;
  padding: 18px 20px; margin-bottom: 24px;
}
.ab-pair { display: grid; grid-template-columns: 1fr 1fr; gap: 16px; margin-top: 10px; }
@media (max-width: 860px) { .ab-pair { grid-template-columns: 1fr; } }

/* Typography & Reader Content */
.md-body { line-height: 1.78; max-height: 76vh; overflow-y: auto; padding-right: 10px; font-size: 14.5px; }
.md-body h1, .md-body h2, .md-body h3 { letter-spacing: -.015em; margin-top: 1.4em; margin-bottom: .5em; }
.md-body table { border-collapse: collapse; width: 100%; margin: 14px 0; font-size: 13px; }
.md-body th, .md-body td { border-top: 1px solid var(--border); border-bottom: 1px solid var(--border); padding: 8px 11px; text-align: left; }
.md-body th { background: var(--surface-2); font-weight: 600; }
.code-block {
  background: var(--surface-2); border: 1px solid var(--border); border-radius: 10px;
  padding: 14px 16px; overflow-x: auto; font-family: var(--mono); font-size: 12.5px; line-height: 1.55;
}
.inline-code { background: var(--surface-2); padding: 1px 6px; border-radius: 5px; font-family: var(--mono); font-size: 12.5px; }
.math-block { margin: 14px 0; padding: 12px 16px; background: var(--surface-2); border-radius: 10px; overflow-x: auto; text-align: center; }
.md-fig img, .docx-img { max-width: 100%; max-height: 480px; background: #fff; border-radius: 8px; padding: 6px; display: block; margin: 12px auto; border: 1px solid var(--border); }
.pdf-frame { width: 100%; height: 76vh; border: 1px solid var(--border); border-radius: 10px; background: #fff; }

/* Gates & Timeline */
.gate-card { background: var(--surface-2); border: 1px solid var(--border); border-radius: 12px; padding: 14px 16px; margin-bottom: 14px; }
.gate-row { display: flex; justify-content: space-between; align-items: center; padding: 7px 0; border-top: 1px solid var(--border); font-size: 13px; gap: 12px; }
.timeline { list-style: none; margin: 0; padding: 0; max-height: 300px; overflow-y: auto; }
.timeline li { display: flex; gap: 10px; align-items: baseline; padding: 7px 0; border-bottom: 1px dashed var(--border); font-size: 13px; }
.ts { font-family: var(--mono); font-size: 11.5px; color: var(--muted); flex-shrink: 0; }

/* Lightbox */
#lightbox {
  position: fixed; inset: 0; background: rgba(10, 14, 22, 0.84); backdrop-filter: blur(6px);
  display: none; flex-direction: column; align-items: center; justify-content: center; z-index: 60; padding: 28px; gap: 14px;
}
#lightbox.open { display: flex; }
#lightbox img { max-width: 92vw; max-height: 82vh; background: #fff; border-radius: 10px; box-shadow: 0 24px 64px rgba(0,0,0,0.45); }
.lb-bar { display: flex; align-items: center; gap: 12px; color: #f1f5f9; font-size: 13px; }
.toast {
  position: fixed; bottom: 24px; right: 24px; z-index: 70;
  background: var(--text); color: var(--bg); padding: 10px 16px; border-radius: 10px;
  font-size: 13px; font-weight: 500; box-shadow: var(--shadow-md); opacity: 0; transform: translateY(8px);
  transition: all .22s ease; pointer-events: none;
}
.toast.show { opacity: 1; transform: translateY(0); }
</style>
</head>
<body>
<header>
  <div class="header-inner">
    <div class="brand">
      <div class="brand-mark">M</div>
      <div class="brand-text">
        <div class="brand-title" id="ws-title">MathAgent 成果展示台</div>
        <div class="brand-sub">
          <span class="live-dot"></span>
          <span id="preset-txt">加载工作区中…</span>
          <span>·</span>
          <span id="overall-txt">0%</span>
        </div>
      </div>
    </div>
    <div class="actions">
      <a class="btn btn-primary" href="/api/download-bundle" download>↓ 打包下载全部成果 (ZIP)</a>
      <button class="btn" onclick="refreshState(true)" title="刷新最新文件">↻ 刷新</button>
      <button class="btn" id="btn-theme" onclick="toggleTheme()" title="切换深浅主题">🌙 深色</button>
    </div>
  </div>
</header>

<div class="wrap">
  <div class="stage-strip" id="pipeline"></div>

  <div class="nav-row">
    <div class="tabs">
      <button class="tab active" data-tab="overview" onclick="switchTab('overview')">总览与交付</button>
      <button class="tab" data-tab="docs" onclick="switchTab('docs')">论文与文档</button>
      <button class="tab" data-tab="figures" onclick="switchTab('figures')">图表画廊 <span class="tab-badge hidden" id="badge-opt"></span></button>
      <button class="tab" data-tab="code" onclick="switchTab('code')">代码与结果</button>
      <button class="tab" data-tab="gates" onclick="switchTab('gates')">安检报告</button>
    </div>
    <button class="btn btn-ghost btn-sm" onclick="toggleAuto()" id="btn-auto">自动同步：开</button>
  </div>

  <!-- Tab 1: Overview & One-Click Downloads -->
  <section id="sec-overview">
    <div id="decisions-panel" class="showcase-box hidden"></div>
    <div class="hero-grid">
      <div class="card">
        <div class="section-head">
          <h2>核心成果一键预览与下载</h2>
          <span class="hint" id="official-rule-hint">所有成果均实时同步自本机工作区</span>
        </div>
        <div class="deliv-list" id="deliverables-quick"></div>
        <div class="kpi-strip" id="metrics"></div>
      </div>
      <div class="card">
        <div class="section-head">
          <h2>最近产出动态</h2>
          <span class="hint" id="port-hint">静默常驻展示台</span>
        </div>
        <ul class="timeline" id="timeline"></ul>
      </div>
    </div>
  </section>

  <!-- Tab 2: Paper & Reports Reader -->
  <section id="sec-docs" class="card hidden">
    <div class="split">
      <div>
        <div class="section-head"><h2>文档目录</h2></div>
        <div class="side-list" id="docs-list"></div>
      </div>
      <div id="doc-viewer"><p style="color:var(--muted)">点击左侧论文 PDF / Word / Markdown 报告即可在线阅读或一键下载（支持离线 LaTeX 公式与高清插图）。</p></div>
    </div>
  </section>

  <!-- Tab 3: Figures Gallery + A/B Picker + Optional Pool -->
  <section id="sec-figures" class="hidden">
    <div id="opt-panel" class="showcase-box hidden"></div>
    <div id="ab-panel" class="showcase-box hidden"></div>
    <div class="card">
      <div class="section-head">
        <h2>论文核心图表（figures/）</h2>
        <span class="hint">点击任意图放大鉴赏，支持 PNG / PDF / PPTX 原生格式直接下载</span>
      </div>
      <div class="fig-grid" id="fig-grid"></div>
    </div>
  </section>

  <!-- Tab 4: Code & Numeric Results -->
  <section id="sec-code" class="card hidden">
    <div class="split">
      <div>
        <div class="section-head"><h2>代码与数据</h2></div>
        <div class="side-list" id="code-list"></div>
      </div>
      <div id="code-viewer"><p style="color:var(--muted)">选择左侧 Python 求解脚本或 JSON / CSV 结果数据预览或下载。</p></div>
    </div>
  </section>

  <!-- Tab 5: Quality Gates -->
  <section id="sec-gates" class="card hidden">
    <div class="section-head">
      <h2>铁血质量门禁报告</h2>
      <div style="display:flex;gap:6px;flex-wrap:wrap;align-items:center">
        <button class="btn btn-sm" onclick="runGate('modeling')">建模</button>
        <button class="btn btn-sm" onclick="runGate('code')">代码</button>
        <button class="btn btn-sm" onclick="runGate('figures')">图表</button>
        <button class="btn btn-sm" onclick="runGate('writing')">写作</button>
        <button class="btn btn-sm" onclick="runGate('compile')">编译合规</button>
        <button class="btn btn-primary btn-sm" onclick="runGate('all')">全量安检</button>
      </div>
    </div>
    <div id="gate-busy" style="color:var(--accent);font-size:13px;margin-bottom:10px"></div>
    <div id="gates-panel"></div>
  </section>
</div>

<div id="lightbox" onclick="if(event.target===this)closeLightbox()">
  <img id="lb-img" src="" alt=""/>
  <div class="lb-bar">
    <span id="lb-title"></span>
    <a id="lb-dl" class="btn btn-primary btn-sm" href="#" download>↓ 下载原图</a>
    <button class="btn btn-sm" onclick="closeLightbox()">关闭</button>
  </div>
</div>
<div class="toast" id="toast"></div>

<script>
let STATE = null, AUTO = true, CUR_TAB = 'overview', ACTIVE_DOC = '', ACTIVE_CODE = '';

function esc(s) { return String(s||'').replace(/[&<>"']/g, m => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[m])); }
function dlUrl(rel) { return '/api/download?path=' + encodeURIComponent(rel); }
function toast(msg) {
  const el = document.getElementById('toast');
  el.textContent = msg;
  el.classList.add('show');
  setTimeout(() => el.classList.remove('show'), 2600);
}
function syncThemeBtn() {
  const dark = document.documentElement.dataset.theme === 'dark';
  const btn = document.getElementById('btn-theme');
  if (btn) btn.textContent = dark ? '☀️ 浅色' : '🌙 深色';
}
function toggleTheme() {
  const next = document.documentElement.dataset.theme === 'dark' ? 'light' : 'dark';
  document.documentElement.dataset.theme = next;
  try { localStorage.setItem('mma_preview_theme', next); } catch (e) {}
  syncThemeBtn();
}
function toggleAuto() {
  AUTO = !AUTO;
  document.getElementById('btn-auto').textContent = '自动同步：' + (AUTO ? '开' : '关');
}
function openLightbox(src, title, dlPath) {
  document.getElementById('lb-img').src = src;
  document.getElementById('lb-img').alt = title || '';
  document.getElementById('lb-title').textContent = title || '';
  const dl = document.getElementById('lb-dl');
  if (dlPath) { dl.href = dlUrl(dlPath); dl.style.display = 'inline-flex'; }
  else { dl.style.display = 'none'; }
  document.getElementById('lightbox').classList.add('open');
}
function closeLightbox() { document.getElementById('lightbox').classList.remove('open'); }
document.addEventListener('keydown', e => { if (e.key === 'Escape') closeLightbox(); });

function renderMathIn(root) {
  if (!window.temml || !root) return;
  root.querySelectorAll('.math-block[data-tex], .inline-math[data-tex]').forEach(el => {
    const tex = el.getAttribute('data-tex') || '';
    const displayMode = el.classList.contains('math-block');
    try { window.temml.render(tex, el, { displayMode, throwOnError: false }); } catch (e) {}
  });
}

function switchTab(t) {
  CUR_TAB = t;
  document.querySelectorAll('.tab').forEach(b => b.classList.toggle('active', b.dataset.tab === t));
  ['overview','docs','figures','code','gates'].forEach(k => document.getElementById('sec-'+k).classList.toggle('hidden', k !== t));
  if (t === 'docs' && !ACTIVE_DOC && STATE && STATE.deliverables && STATE.deliverables.length) {
    loadDoc(STATE.deliverables[0].rel_path);
  }
}

async function refreshState(force=false) {
  try {
    const res = await fetch('/api/state' + (force ? '?force=1' : ''));
    STATE = await res.json();
    renderAll();
  } catch (e) {}
}

function renderAll() {
  if (!STATE) return;
  const spec = STATE.spec || {};
  document.getElementById('ws-title').textContent = spec.title || STATE.workspace_name || 'MathAgent 成果展示台';
  document.getElementById('preset-txt').textContent = `${spec.name || spec.preset || '竞赛工作区'} · ${(spec.output_mode || 'latex').toUpperCase()}`;
  document.getElementById('overall-txt').textContent = `总进度 ${STATE.overall_percent}%`;

  const rules = spec.official_rules || {};
  const ruleBits = [];
  if (rules.total_page_limit) ruleBits.push(`总页数 ≤ ${rules.total_page_limit} 页`);
  else if (rules.body_page_limit) ruleBits.push(`正文 ≤ ${rules.body_page_limit} 页`);
  if (rules.char_limit) ruleBits.push(`字符数 ≤ ${rules.char_limit}`);
  if (rules.ai_disclosure === 'required' || rules.ai_disclosure === 'required_exempt_from_page_limit') ruleBits.push('含 AI 声明');
  if (ruleBits.length) {
    document.getElementById('official-rule-hint').textContent = `官方红线：${ruleBits.join(' · ')}`;
  }

  document.getElementById('pipeline').innerHTML = (STATE.stages || []).map(s => `
    <div class="stage-node ${esc(s.status)}">
      <div class="stage-top"><span>${s.order}. ${esc(s.name)}</span><span>${s.percent}%</span></div>
      <div class="stage-bar"><span style="width:${s.percent}%"></span></div>
      <div class="stage-note" title="${esc(s.note || s.key_output)}">${esc(s.note || s.key_output)}</div>
    </div>
  `).join('');

  const m = STATE.metrics || {};
  const opt = STATE.optional_figures || {count: 0, pending_count: 0, items: []};
  document.getElementById('metrics').innerHTML = [
    ['正文字数', `${m.word_count || 0} ${m.word_unit || '字'}`],
    ['核心 / 备选图', `${m.figure_count || 0} / ${opt.count || 0} 张`],
    ['代码 / 结果文件', `${m.code_count || 0} / ${m.result_count || 0}`],
    ['安检通过', `${m.gates_passed || 0} / ${m.gates_total || 0}`],
  ].map(([k,v]) => `<div class="kpi"><div class="kpi-lbl">${k}</div><div class="kpi-val">${v}</div></div>`).join('');

  const optBadge = document.getElementById('badge-opt');
  const abCount = ((STATE.ab_candidates || {}).groups || []).filter(g => !g.selected).length;
  const pendingPick = (opt.pending_count || 0) + abCount;
  if (pendingPick > 0) {
    optBadge.textContent = `${pendingPick} 待选`;
    optBadge.classList.remove('hidden');
  } else {
    optBadge.classList.add('hidden');
  }

  const delivs = STATE.deliverables || [];
  document.getElementById('deliverables-quick').innerHTML = delivs.length ? delivs.map(d => `
    <div class="deliv-row">
      <div class="deliv-info" onclick="switchTab('docs');loadDoc('${esc(d.rel_path)}')">
        <div class="deliv-name">${esc(d.rel_path)}</div>
        <div class="deliv-meta">${(d.size/1024).toFixed(1)} KB</div>
      </div>
      <div class="deliv-btns">
        <button class="btn btn-sm" onclick="switchTab('docs');loadDoc('${esc(d.rel_path)}')">预览</button>
        <a class="btn btn-sm" href="${dlUrl(d.rel_path)}" download>↓ 下载</a>
      </div>
    </div>
  `).join('') : '<p style="color:var(--muted);margin:8px 0">等待产出论文与分析报告，文件落盘后将自动呈现在此。</p>';

  const evs = (STATE.events || []).slice().reverse().slice(0, 18);
  document.getElementById('timeline').innerHTML = evs.length
    ? evs.map(e => `<li><span class="ts">${esc((e.ts||'').slice(11,19))}</span><span class="chip accent">${esc(e.type)}</span><span>${esc(e.message)}</span></li>`).join('')
    : '<li style="color:var(--muted)">静候建模成果产出……</li>';

  document.getElementById('docs-list').innerHTML = delivs.map(d => `
    <div class="file-row ${ACTIVE_DOC===d.rel_path?'active':''}" onclick="loadDoc('${esc(d.rel_path)}')">
      <span style="overflow:hidden;text-overflow:ellipsis;white-space:nowrap">${esc(d.rel_path)}</span>
      <span style="font-size:11.5px;color:var(--muted)">${(d.size/1024).toFixed(0)}K</span>
    </div>
  `).join('') || '<p style="color:var(--muted)">暂无文档</p>';

  renderFiguresGallery();
  renderOptionalPanel(opt);
  renderAbPanel(STATE.ab_candidates || {groups: []});
  renderDecisionsPanel(STATE.decisions || {items: []});

  const codeAll = [...(STATE.code_files||[]), ...(STATE.result_files||[])];
  document.getElementById('code-list').innerHTML = codeAll.map(f => `
    <div class="file-row ${ACTIVE_CODE===f.rel_path?'active':''}" onclick="loadCode('${esc(f.rel_path)}')">
      <span style="overflow:hidden;text-overflow:ellipsis;white-space:nowrap">${esc(f.rel_path)}</span>
      <span style="font-size:11.5px;color:var(--muted)">${(f.size/1024).toFixed(0)}K</span>
    </div>
  `).join('') || '<p style="color:var(--muted)">code/ 目录下尚无代码或结果。</p>';

  renderGatesPanel();
}

function renderFiguresGallery() {
  const rawFigs = (STATE.figures || []).filter(f => !f.rel_path.includes('/_optional/') && !f.rel_path.includes('/_ab/'));
  const byStem = {};
  rawFigs.forEach(f => {
    const ext = (f.ext || '').toLowerCase();
    if (!['.png','.pdf','.svg','.webp','.jpg','.jpeg','.pptx','.html'].includes(ext)) return;
    const stem = f.name.replace(/\.[^.]+$/, '');
    if (!byStem[stem]) byStem[stem] = { stem, files: {}, size: f.size, mtime: f.mtime, vision_status: f.vision_status };
    byStem[stem].files[ext.slice(1)] = f;
    if (f.vision_status) byStem[stem].vision_status = f.vision_status;
  });
  const groups = Object.values(byStem).filter(g => g.files.png || g.files.pdf || g.files.webp || g.files.jpg || g.files.svg);
  const grid = document.getElementById('fig-grid');
  if (!groups.length) {
    grid.innerHTML = '<p style="color:var(--muted)">figures/ 目录下尚无已渲染的核心图表。</p>';
    return;
  }
  grid.innerHTML = groups.map(g => {
    const primary = g.files.png || g.files.webp || g.files.jpg || g.files.pdf || g.files.svg;
    const imgSrc = primary.ext === '.pdf'
      ? `/api/pdf-page?path=${encodeURIComponent(primary.rel_path)}&page=1&dpi=160&t=${primary.mtime}`
      : `/api/raw?path=${encodeURIComponent(primary.rel_path)}&t=${primary.mtime}`;
    const vchip = g.vision_status ? `<span class="chip ${g.vision_status==='pass'?'ok':'warn'}">${esc(g.vision_status)}</span>` : '';
    const dlLinks = ['pdf','png','pptx','html','svg'].filter(k => g.files[k]).map(k =>
      `<a class="btn btn-sm" href="${dlUrl(g.files[k].rel_path)}" download>↓ ${k.toUpperCase()}</a>`
    ).join('');
    return `<div class="fig-card">
      <div class="fig-thumb-wrap" onclick="openLightbox('${imgSrc}','${esc(g.stem)}','${esc(primary.rel_path)}')">
        <img src="${imgSrc}" loading="lazy" alt="${esc(g.stem)}"/>
      </div>
      <div class="fig-body">
        <div class="fig-title"><span>${esc(g.stem)}</span>${vchip}</div>
        <div class="fig-foot"><div class="fmt-links">${dlLinks}</div></div>
      </div>
    </div>`;
  }).join('');
}

function renderOptionalPanel(opt) {
  const host = document.getElementById('opt-panel');
  const items = (opt && opt.items) || [];
  if (!items.length) { host.classList.add('hidden'); host.innerHTML = ''; return; }
  host.classList.remove('hidden');
  const cards = items.map(it => {
    const stChip = it.adopted
      ? '<span class="chip ok">已采纳进论文</span>'
      : (it.rejected ? '<span class="chip">暂不选用</span>' : '<span class="chip accent">待您挑选</span>');
    const firstFile = it.files.pdf || it.files.png || Object.values(it.files)[0] || '';
    const dlBtns = Object.entries(it.download_urls || {}).map(([ext, url]) =>
      `<a class="btn btn-sm" href="${url}" download>↓ ${ext.toUpperCase()}</a>`
    ).join('');
    return `<div class="fig-card ${it.adopted ? 'adopted' : ''}">
      <div class="fig-thumb-wrap" onclick="openLightbox('${it.preview_url}','${esc(it.title)}','${esc(firstFile)}')">
        ${it.preview_url ? `<img src="${it.preview_url}" loading="lazy" alt="${esc(it.title)}"/>` : '<span style="color:var(--muted)">无预览</span>'}
      </div>
      <div class="fig-body">
        <div class="fig-title"><span>${esc(it.title)}</span>${stChip}</div>
        <div class="fig-desc">${esc(it.reason)}<br/><span style="color:var(--muted)">建议位置：${esc(it.suggested_section)}</span></div>
        <div class="fig-foot">
          <div class="fmt-links">${dlBtns}</div>
          <div style="display:flex;gap:6px">
            <button class="btn btn-sm btn-ok" onclick="pickOptional('${esc(it.name)}','adopt')">${it.adopted ? '已采纳' : '采纳进论文'}</button>
            <button class="btn btn-sm" onclick="pickOptional('${esc(it.name)}','reject')">暂不选用</button>
          </div>
        </div>
      </div>
    </div>`;
  }).join('');
  host.innerHTML = `
    <div class="section-head">
      <h2>备选加分图池（${items.length}/${opt.max_optional || 5}）— 供您挑选是否编入论文</h2>
      <span class="hint">点击「采纳进论文」后同步告知 AI 即可自动编入对应章节并校验全文引用</span>
    </div>
    <div class="fig-grid">${cards}</div>`;
}

async function pickOptional(name, action) {
  const res = await (await fetch('/api/optional-select', {
    method: 'POST',
    headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({name, action})
  })).json();
  if (res.ok) {
    toast(action === 'adopt' ? `已采纳「${name}」进入 figures/，可告知 AI 编入正文` : `已标记「${name}」为暂不选用`);
    await refreshState(true);
  } else {
    toast('操作失败：' + (res.error || '未知错误'));
  }
}

function renderAbPanel(d) {
  const host = document.getElementById('ab-panel');
  const groups = (d && d.groups) || [];
  if (!groups.length) { host.classList.add('hidden'); host.innerHTML = ''; return; }
  host.classList.remove('hidden');
  host.innerHTML = `<div class="section-head"><h2>核心架构图 A/B 构图选优</h2><span class="hint">等宽对照两个构图方案，一键定稿</span></div>` + groups.map(g => {
    const cols = ['A','B'].filter(s => g.candidates[s]).map(s => {
      const c = g.candidates[s];
      const active = g.selected === s;
      const firstFile = (c.files && (c.files.pdf || c.files.png)) || '';
      return `<div class="fig-card ${active ? 'adopted' : ''}">
        <div class="fig-thumb-wrap" onclick="openLightbox('${c.preview_url}','${esc(g.figure)}_${s}','${esc(firstFile)}')">
          ${c.preview_url ? `<img src="${c.preview_url}" alt="${esc(c.label)}"/>` : '<span style="color:var(--muted)">无预览图</span>'}
        </div>
        <div class="fig-body">
          <div class="fig-title"><span>${esc(c.label)}</span>${active ? '<span class="chip ok">已定稿</span>' : ''}</div>
          ${c.note ? `<div class="fig-desc">${esc(c.note)}</div>` : ''}
          <div class="fig-foot">
            ${firstFile ? `<a class="btn btn-sm" href="${dlUrl(firstFile)}" download>↓ 下载</a>` : '<span></span>'}
            <button class="btn btn-sm btn-primary" onclick="selectAb('${esc(g.figure)}','${s}')">采用方案 ${s}</button>
          </div>
        </div>
      </div>`;
    }).join('');
    return `<div style="margin-bottom:16px"><div style="font-weight:600;margin-bottom:6px">${esc(g.figure)}</div><div class="ab-pair">${cols}</div></div>`;
  }).join('');
}

async function selectAb(fig, choice) {
  const res = await (await fetch('/api/ab-select', {
    method: 'POST',
    headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({figure: fig, choice})
  })).json();
  if (res.ok) {
    toast(`已为 ${fig} 定稿方案 ${choice}`);
    await refreshState(true);
  }
}

async function loadDoc(rel, silent=false) {
  ACTIVE_DOC = rel;
  const v = document.getElementById('doc-viewer');
  if (!silent) v.innerHTML = '<p style="color:var(--muted)">加载文档中…</p>';
  const bar = (metaTxt) => `<div class="viewer-bar">
    <div><strong>${esc(rel)}</strong>${metaTxt ? ` <span style="color:var(--muted);font-size:12.5px;margin-left:8px">${esc(metaTxt)}</span>` : ''}</div>
    <div style="display:flex;gap:8px">
      ${rel.endsWith('.pdf') ? `<a class="btn btn-sm" href="/api/raw?path=${encodeURIComponent(rel)}" target="_blank">新窗口阅读</a>` : ''}
      <a class="btn btn-primary btn-sm" href="${dlUrl(rel)}" download>↓ 下载此文件</a>
    </div>
  </div>`;

  if (rel.endsWith('.pdf')) {
    const meta = await (await fetch('/api/pdf-pages?path=' + encodeURIComponent(rel))).json();
    v.innerHTML = `${bar(`共 ${meta.pages} 页`)}<iframe class="pdf-frame" src="/api/raw?path=${encodeURIComponent(rel)}"></iframe>`;
    return;
  }
  if (rel.endsWith('.docx')) {
    const d = await (await fetch('/api/docx-preview?path=' + encodeURIComponent(rel))).json();
    if (!d.ok) { v.innerHTML = `${bar('')}<p style="color:var(--fail)">Word 预览失败：${esc(d.error)}</p>`; return; }
    const body = (d.blocks||[]).map(b => {
      if (b.type === 'image') return `<img class="docx-img" src="${b.url}" loading="lazy" onclick="openLightbox('${b.url}','${esc(b.media)}','')"/>`;
      if (b.type === 'table') {
        const rows = (b.rows||[]).map((r,i) => '<tr>' + r.map(c => `<${i===0?'th':'td'}>${esc(c)}</${i===0?'th':'td'}>`).join('') + '</tr>').join('');
        return `<table>${rows}</table>`;
      }
      const st = (b.style||'').toLowerCase();
      if (st.includes('head') || st === 'title') return `<h3>${esc(b.text)}</h3>`;
      return `<p>${esc(b.text)}</p>`;
    }).join('');
    v.innerHTML = `${bar(`段落 ${d.paragraphs} · 表格 ${d.tables_count} · 图片 ${d.images_embedded||0} · 公式 ${d.equations_count||0}`)}<div class="md-body">${body}</div>`;
    return;
  }
  const res = await (await fetch('/api/file?path=' + encodeURIComponent(rel))).json();
  if (res.html) {
    v.innerHTML = `${bar('')}<div class="md-body">${res.html}</div>`;
    renderMathIn(v);
  } else {
    v.innerHTML = `${bar('')}<pre class="code-block" style="white-space:pre-wrap">${esc(res.text || '')}</pre>`;
  }
}

async function loadCode(rel) {
  ACTIVE_CODE = rel;
  const v = document.getElementById('code-viewer');
  const res = await (await fetch('/api/file?path=' + encodeURIComponent(rel))).json();
  const hdr = `<div class="viewer-bar"><strong>${esc(rel)}</strong><a class="btn btn-primary btn-sm" href="${dlUrl(rel)}" download>↓ 下载文件</a></div>`;
  if (res.csv_rows) {
    const tbl = '<table>' + res.csv_rows.map((r,i)=>'<tr>'+r.map(c=>`<${i===0?'th':'td'}>${esc(c)}</${i===0?'th':'td'}>`).join('')+'</tr>').join('') + '</table>';
    v.innerHTML = `${hdr}<div class="md-body">${tbl}</div>`;
  } else {
    v.innerHTML = `${hdr}<div class="md-body"><pre class="code-block">${esc(res.text || '')}</pre></div>`;
  }
}

function renderGatesPanel() {
  const gr = (STATE && STATE.gate_results) || {};
  const keys = Object.keys(gr);
  if (!keys.length) {
    document.getElementById('gates-panel').innerHTML = '<p style="color:var(--muted)">尚未运行质量安检。可点击上方按钮立即运行，或由 Agent 自动触发 <code>mma gate</code>。</p>';
    return;
  }
  document.getElementById('gates-panel').innerHTML = keys.map(st => {
    const g = gr[st];
    const rows = (g.checks||[]).map(c => {
      const cls = c.status==='pass' ? 'ok' : (c.status==='fail' ? 'fail' : (c.status==='warn' ? 'warn' : ''));
      const det = c.reason ? `<span style="color:var(--muted);font-size:12px;margin-left:8px">${esc(c.reason)}</span>` : '';
      return `<div class="gate-row"><span>${esc(c.name)}${det}</span><span class="chip ${cls}">${esc(c.status)}</span></div>`;
    }).join('');
    return `<div class="gate-card">
      <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px">
        <strong>阶段 [${esc(st)}]</strong>
        <div><span class="chip ${g.passed?'ok':'fail'}">${g.passed?'PASS':'FAIL'}</span> <span style="color:var(--muted);font-size:12px;margin-left:6px">${esc((g.updated_at||'').slice(0,19))}</span></div>
      </div>
      ${rows}
    </div>`;
  }).join('');
}

async function chooseDecision(did, optId) {
  try {
    const res = await fetch('/api/decision-select', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ decision_id: did, choice: optId, actor: 'dashboard-user' }),
    });
    const data = await res.json();
    if (data.ok) { toast(`已锁定建模决策 ${did} → ${optId} (已写入 DECISION_LOG.md)`); await refreshState(true); }
    else { toast(data.error || '决策记录失败'); }
  } catch (e) { toast('网络错误'); }
}

function renderDecisionsPanel(dec) {
  const box = document.getElementById('decisions-panel');
  const items = (dec && dec.items) || [];
  if (!items.length) { box.classList.add('hidden'); return; }
  box.classList.remove('hidden');
  box.innerHTML = `<div class="section-head">
    <h2>关键建模决策审批（Human Gate · DECISION_LOG.md）</h2>
    <span class="hint">待审批 ${dec.pending_count || 0} 项 · 已定稿 ${dec.decided_count || 0} 项</span>
  </div>` + items.map(d => {
    const optsHtml = (d.options || []).map(o => {
      const isChosen = d.chosen === o.id;
      const isRec = d.recommended === o.id;
      return `<div class="deliv-row" style="${isChosen?'border-color:rgba(21,128,61,0.55);background:rgba(21,128,61,0.06)':''}">
        <div class="deliv-info">
          <div class="deliv-name">${esc(o.label)} ${isRec?'<span class="chip accent">推荐</span>':''} ${isChosen?'<span class="chip ok">已选</span>':''}</div>
          <div class="deliv-meta">优势：${esc(o.pros || '-')} · 风险：${esc(o.cons || '-')} (${esc(o.risk_level || 'low')})</div>
        </div>
        <div class="deliv-btns">
          <button class="btn btn-sm ${isChosen?'btn-primary':''}" onclick="chooseDecision('${esc(d.id)}','${esc(o.id)}')">${isChosen?'已采用':'采用此方案'}</button>
        </div>
      </div>`;
    }).join('');
    return `<div style="margin-top:12px">
      <div style="font-weight:650;font-size:13.5px;margin-bottom:6px">[${esc(d.stage)}] ${esc(d.title)} <span class="chip ${d.status==='decided'?'ok':'warn'}">${d.status==='decided'?'已定稿':'待确认'}</span></div>
      ${d.question ? `<div style="font-size:12.5px;color:var(--text-soft);margin-bottom:6px">${esc(d.question)}</div>` : ''}
      <div class="deliv-list">${optsHtml}</div>
    </div>`;
  }).join('');
}

async function runGate(stage) {
  document.getElementById('gate-busy').textContent = `正在执行 ${stage} 阶段铁血安检…`;
  try {
    await fetch('/api/gate?stage=' + encodeURIComponent(stage), { method: 'POST' });
    await refreshState(true);
    toast(`${stage} 阶段安检已完成`);
  } finally {
    document.getElementById('gate-busy').textContent = '';
  }
}

syncThemeBtn();
refreshState(true);
setInterval(() => { if (AUTO) refreshState(false); }, 2500);
</script>
</body>
</html>
"""


def _make_handler(ws: Path, server_ref: dict[str, Any]) -> type[BaseHTTPRequestHandler]:
    cache: dict[str, Any] = {"fp": None, "snap": None}

    def get_snapshot(force: bool = False) -> dict[str, Any]:
        fp = _workspace_fingerprint(ws)
        if not force and cache["snap"] is not None and cache["fp"] == fp:
            return cache["snap"]
        snap = progress.scan_workspace_snapshot(ws)
        snap["optional_figures"] = optional_figures.list_optional_figures(ws)
        snap["ab_candidates"] = list_ab_candidates(ws)
        snap["decisions"] = decisions.list_decisions(ws)
        cache["fp"] = fp
        cache["snap"] = snap
        return snap

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, fmt: str, *args: Any) -> None:
            return

        def _send_json(self, obj: Any, status: int = 200) -> None:
            raw = json.dumps(obj, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(raw)

        def _send_bytes(
            self,
            raw: bytes,
            content_type: str,
            status: int = 200,
            cache_hdr: str = "no-store",
            extra_headers: dict[str, str] | None = None,
        ) -> None:
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(raw)))
            self.send_header("Cache-Control", cache_hdr)
            for hk, hv in (extra_headers or {}).items():
                self.send_header(hk, hv)
            self.end_headers()
            self.wfile.write(raw)

        def do_GET(self) -> None:
            parsed = urlparse(self.path)
            qs = parse_qs(parsed.query)

            if parsed.path == "/":
                self._send_bytes(DASHBOARD_HTML.encode("utf-8"), "text/html; charset=utf-8")
                return

            if parsed.path == "/api/health":
                self._send_json({"ok": True, "workspace": str(ws), "pid": os.getpid()})
                return

            if parsed.path.startswith("/api/temml/"):
                fname = parsed.path[len("/api/temml/"):]
                if "/" in fname or "\\" in fname or ".." in fname:
                    self._send_json({"error": "invalid asset"}, 400)
                    return
                asset_p = _TEMML_DIST_DIR / fname
                if not asset_p.is_file():
                    self._send_json({"error": "temml asset not found"}, 404)
                    return
                mime, _ = mimetypes.guess_type(fname)
                if fname.endswith(".woff2"):
                    mime = "font/woff2"
                self._send_bytes(asset_p.read_bytes(), mime or "application/octet-stream", cache_hdr="public, max-age=86400")
                return

            if parsed.path == "/api/state":
                force = (qs.get("force") or ["0"])[0] == "1"
                self._send_json(get_snapshot(force=force))
                return

            if parsed.path == "/api/raw":
                rel = (qs.get("path") or [""])[0]
                target = _safe_resolve(ws, rel)
                if not target:
                    self._send_json({"error": "file not found"}, 404)
                    return
                mime, _ = mimetypes.guess_type(str(target))
                self._send_bytes(target.read_bytes(), mime or "application/octet-stream")
                return

            if parsed.path == "/api/download":
                rel = (qs.get("path") or [""])[0]
                target = _safe_resolve(ws, rel)
                if not target:
                    self._send_json({"error": "file not found"}, 404)
                    return
                mime, _ = mimetypes.guess_type(str(target))
                self._send_bytes(
                    target.read_bytes(),
                    mime or "application/octet-stream",
                    extra_headers={"Content-Disposition": _content_disposition_attachment(target.name)},
                )
                return

            if parsed.path == "/api/download-bundle":
                zip_bytes, fname = _build_deliverables_bundle(ws)
                self._send_bytes(
                    zip_bytes,
                    "application/zip",
                    extra_headers={"Content-Disposition": _content_disposition_attachment(fname)},
                )
                return

            if parsed.path == "/api/optional-figures":
                self._send_json(optional_figures.list_optional_figures(ws))
                return

            if parsed.path == "/api/file":
                rel = (qs.get("path") or [""])[0]
                target = _safe_resolve(ws, rel)
                if not target:
                    self._send_json({"error": "file not found"}, 404)
                    return
                txt = target.read_text(encoding="utf-8-sig", errors="replace")
                if len(txt) > 300_000:
                    txt = txt[:300_000] + "\n... [truncated]"
                if target.suffix.lower() == ".md":
                    rel_dir = Path(rel).parent.as_posix()
                    self._send_json({"path": rel, "html": _render_markdown_basic(txt, rel_dir), "text": txt})
                    return
                if target.suffix.lower() == ".csv":
                    rows = list(csv.reader(io.StringIO(txt)))[:120]
                    self._send_json({"path": rel, "csv_rows": rows, "text": txt})
                    return
                self._send_json({"path": rel, "text": txt})
                return

            if parsed.path == "/api/pdf-pages":
                rel = (qs.get("path") or [""])[0]
                target = _safe_resolve(ws, rel)
                if not target:
                    self._send_json({"error": "file not found"}, 404)
                    return
                self._send_json({"path": rel, "pages": _pdf_page_count(target)})
                return

            if parsed.path == "/api/pdf-page":
                rel = (qs.get("path") or [""])[0]
                page = int((qs.get("page") or ["1"])[0])
                dpi = min(250, max(72, int((qs.get("dpi") or ["150"])[0])))
                target = _safe_resolve(ws, rel)
                if not target:
                    self._send_json({"error": "file not found"}, 404)
                    return
                png = _render_pdf_page_png(target, page_num=page, dpi=dpi)
                if not png:
                    self._send_json({"error": "PDF rendering unavailable"}, 500)
                    return
                self._send_bytes(png, "image/png")
                return

            if parsed.path == "/api/docx-preview":
                rel = (qs.get("path") or [""])[0]
                target = _safe_resolve(ws, rel)
                if not target:
                    self._send_json({"error": "file not found"}, 404)
                    return
                self._send_json(_preview_docx(target, rel_path=rel))
                return

            if parsed.path == "/api/ab-candidates":
                self._send_json(list_ab_candidates(ws))
                return

            if parsed.path == "/api/decisions":
                self._send_json(decisions.list_decisions(ws))
                return

            if parsed.path == "/api/docx-media":
                rel = (qs.get("path") or [""])[0]
                member = (qs.get("name") or [""])[0]
                target = _safe_resolve(ws, rel)
                if not target:
                    self._send_json({"error": "file not found"}, 404)
                    return
                res = _read_docx_media(target, member)
                if not res:
                    self._send_json({"error": "media not found"}, 404)
                    return
                self._send_bytes(res[0], res[1])
                return

            self._send_json({"error": "not found"}, 404)

        def do_POST(self) -> None:
            parsed = urlparse(self.path)
            qs = parse_qs(parsed.query)
            if parsed.path == "/api/gate":
                st = (qs.get("stage") or ["all"])[0]
                res = gates.run_gate(st, ws)
                cache["fp"] = None
                self._send_json(res)
                return
            if parsed.path == "/api/ab-select":
                length = int(self.headers.get("Content-Length") or 0)
                body: dict[str, Any] = {}
                if length > 0 and length < 65536:
                    try:
                        body = json.loads(self.rfile.read(length).decode("utf-8", errors="replace"))
                    except Exception:
                        body = {}
                fig = str(body.get("figure") or (qs.get("figure") or [""])[0])
                choice = str(body.get("choice") or (qs.get("choice") or [""])[0])
                res = select_ab_candidate(ws, fig, choice)
                cache["fp"] = None
                self._send_json(res, 200 if res.get("ok") else 400)
                return
            if parsed.path == "/api/optional-select":
                length = int(self.headers.get("Content-Length") or 0)
                body = {}
                if length > 0 and length < 65536:
                    try:
                        body = json.loads(self.rfile.read(length).decode("utf-8", errors="replace"))
                    except Exception:
                        body = {}
                name = str(body.get("name") or (qs.get("name") or [""])[0])
                action = str(body.get("action") or (qs.get("action") or ["adopt"])[0]).strip().lower()
                if action == "reject":
                    res = optional_figures.reject_optional_figure(ws, name)
                else:
                    res = optional_figures.adopt_optional_figure(ws, name)
                cache["fp"] = None
                self._send_json(res, 200 if res.get("ok") else 400)
                return
            if parsed.path == "/api/decision-select":
                length = int(self.headers.get("Content-Length") or 0)
                body = {}
                if length > 0 and length < 65536:
                    try:
                        body = json.loads(self.rfile.read(length).decode("utf-8", errors="replace"))
                    except Exception:
                        body = {}
                did = str(body.get("decision_id") or (qs.get("decision_id") or [""])[0])
                choice = str(body.get("choice") or body.get("option") or (qs.get("choice") or qs.get("option") or [""])[0])
                rationale = str(body.get("rationale") or "")
                actor = str(body.get("actor") or "dashboard-user")
                res = decisions.record_decision(ws, did, choice, rationale=rationale, actor=actor)
                cache["fp"] = None
                self._send_json(res, 200 if res.get("ok") else 400)
                return
            if parsed.path == "/api/shutdown":
                self._send_json({"ok": True, "shutting_down": True})
                srv = server_ref.get("server")
                if srv is not None:
                    threading.Thread(target=srv.shutdown, daemon=True).start()
                return
            self._send_json({"error": "not found"}, 404)

    return Handler


def _probe_existing_server(ws: Path) -> dict[str, Any] | None:
    """Return running preview server info if the recorded instance is still alive for this workspace."""
    pfile = ws / ".mh" / "preview_server.json"
    if not pfile.is_file():
        return None
    try:
        info = json.loads(pfile.read_text(encoding="utf-8"))
        port = int(info.get("port") or 0)
        if port <= 0:
            return None
        req = urllib.request.Request(f"http://127.0.0.1:{port}/api/health", method="GET")
        with urllib.request.urlopen(req, timeout=0.6) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            if data.get("ok") and Path(str(data.get("workspace", ""))).resolve() == ws.resolve():
                return info
    except Exception:
        return None
    return None


def stop_dashboard(ws: Path) -> dict[str, Any]:
    """Stop any running background preview dashboard registered for this workspace."""
    ws = ws.resolve()
    pfile = ws / ".mh" / "preview_server.json"
    if not pfile.is_file():
        return {"ok": True, "stopped": False, "reason": "no preview server registered"}
    try:
        info = json.loads(pfile.read_text(encoding="utf-8"))
    except Exception:
        info = {}
    port = int(info.get("port") or 0)
    pid = int(info.get("pid") or 0)
    stopped = False

    if port > 0:
        try:
            req = urllib.request.Request(f"http://127.0.0.1:{port}/api/shutdown", data=b"", method="POST")
            with urllib.request.urlopen(req, timeout=1.0):
                stopped = True
        except Exception:
            pass

    if not stopped and pid > 0 and pid != os.getpid():
        try:
            os.kill(pid, signal.SIGTERM)
            stopped = True
        except OSError:
            pass

    try:
        pfile.unlink(missing_ok=True)
    except OSError:
        pass
    progress.write_progress_markdown(ws)
    return {"ok": True, "stopped": stopped, "port": port, "pid": pid}


def serve_dashboard(
    ws: Path,
    *,
    port: int = 18765,
    open_browser: bool = False,
) -> None:
    """Start foreground HTTP preview server bound to 127.0.0.1."""
    ws = ws.resolve()
    actual_port = _find_free_port(port)
    url = f"http://127.0.0.1:{actual_port}/"

    srv_info = {"url": url, "port": actual_port, "pid": os.getpid(), "workspace": str(ws)}
    (ws / ".mh").mkdir(parents=True, exist_ok=True)
    (ws / ".mh" / "preview_server.json").write_text(json.dumps(srv_info, ensure_ascii=False, indent=2), encoding="utf-8")
    progress.write_progress_markdown(ws)

    server_ref: dict[str, Any] = {}
    server = ThreadingHTTPServer(("127.0.0.1", actual_port), _make_handler(ws, server_ref))
    server_ref["server"] = server
    print(f"LIVE PREVIEW DASHBOARD: {url}", flush=True)
    if open_browser:
        try:
            webbrowser.open(url)
        except Exception:
            pass
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


def launch_dashboard_background(
    ws: Path,
    *,
    port: int = 18765,
    open_browser: bool = False,
) -> dict[str, Any]:
    """Reuse an already-running preview server for this workspace, or spawn a detached one."""
    ws = ws.resolve()
    existing = _probe_existing_server(ws)
    if existing:
        if open_browser and existing.get("url"):
            try:
                webbrowser.open(existing["url"])
            except Exception:
                pass
        return {**existing, "ok": True, "reused": True}

    actual_port = _find_free_port(port)
    url = f"http://127.0.0.1:{actual_port}/"
    env = dict(os.environ)
    env["PYTHONPATH"] = os.pathsep.join([str(paths.SRC_DIR), env.get("PYTHONPATH", "")])
    env["PYTHONUTF8"] = "1"
    mma_entry = paths.KIT_ROOT / "bin" / "mma_entry.py"
    args = [sys.executable, "-X", "utf8", str(mma_entry), "preview", str(ws), "--port", str(actual_port)]
    if open_browser:
        args.append("--open")

    creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0) | getattr(subprocess, "DETACHED_PROCESS", 0)
    proc = subprocess.Popen(
        args,
        cwd=str(ws),
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        creationflags=creationflags,
    )
    info = {"ok": True, "reused": False, "url": url, "port": actual_port, "pid": proc.pid, "workspace": str(ws)}
    (ws / ".mh").mkdir(parents=True, exist_ok=True)
    (ws / ".mh" / "preview_server.json").write_text(json.dumps(info, ensure_ascii=False, indent=2), encoding="utf-8")
    progress.write_progress_markdown(ws)
    return info

"""Original HTML-DOM -> Native Editable PowerPoint (.pptx) exporter.

Uses MathAgent Modeling Kit's existing Playwright headless Chromium probe
(`screenshot_capture.py --dump-pptx-scene`) to extract exact rendered DOM boxes,
text blocks, SVG vector arrows/shapes, and Temml/MathML equations, then constructs
a native editable PowerPoint presentation via open-source `python-pptx` (MIT).

Design guarantees:
  - Cards, panels, and lines are native PowerPoint shapes & freeform paths.
  - Prose labels and simple inline formulas (subscripts/superscripts/Greek) are
    native editable PowerPoint textboxes (zero full-slide bitmap wrapping).
  - Complex stacked/matrix/integral formulas default to 3x DPR transparent PNG
    insets (`math_fallback='png'`) placed at exact coordinates while all surrounding
    cards, connectors, and text stay 100% natively editable.
  - Emits `<stem>.pptx-report.json` with deterministic re-open verification metrics.
"""

from __future__ import annotations

import base64
import hashlib
import io
import json
import math
import re
import tempfile
from pathlib import Path
from typing import Any

from . import paths, runtime

_FONT_FALLBACK_MAP = {
    "pingfang": "Microsoft YaHei",
    "hiragino": "Microsoft YaHei",
    "noto sans sc": "Microsoft YaHei",
    "source han sans": "Microsoft YaHei",
    "microsoft yahei": "Microsoft YaHei",
    "simhei": "SimHei",
    "simsun": "SimSun",
    "songti": "SimSun",
    "kaiti": "KaiTi",
    "times new roman": "Times New Roman",
    "georgia": "Georgia",
    "cambria": "Cambria",
    "arial": "Arial",
    "helvetica": "Arial",
    "inter": "Arial",
    "segoe ui": "Segoe UI",
    "consolas": "Consolas",
    "menlo": "Consolas",
    "courier": "Courier New",
}

_CJK_RE = re.compile(r"[\u4e00-\u9fff\u3000-\u303f\uff00-\uffef]")


def _blend_rgb(fg: dict[str, Any] | None, bg: tuple[int, int, int]) -> tuple[int, int, int] | None:
    if not fg:
        return None
    a = float(fg.get("a", 1.0))
    if a <= 0.01:
        return None
    r = int(round(fg["r"] * a + bg[0] * (1.0 - a)))
    g = int(round(fg["g"] * a + bg[1] * (1.0 - a)))
    b = int(round(fg["b"] * a + bg[2] * (1.0 - a)))
    return (max(0, min(255, r)), max(0, min(255, g)), max(0, min(255, b)))


def _resolve_font_name(css_family: str, text: str) -> str:
    has_cjk = bool(_CJK_RE.search(text or ""))
    tokens = [t.strip().strip("'\" ").lower() for t in (css_family or "").split(",") if t.strip()]
    for tok in tokens:
        for k, mapped in _FONT_FALLBACK_MAP.items():
            if k in tok:
                if has_cjk and mapped in ("Arial", "Segoe UI", "Times New Roman", "Georgia"):
                    return "Microsoft YaHei"
                return mapped
    return "Microsoft YaHei" if has_cjk else "Arial"


def _set_ooxml_dash(line_obj: Any, style: str) -> None:
    from pptx.oxml.xmlchemy import OxmlElement

    ln = line_obj._get_or_add_ln()
    dash_val = "dash" if "dash" in style else ("sysDot" if "dot" in style else None)
    if dash_val:
        prst = OxmlElement("a:prstDash")
        prst.set("val", dash_val)
        ln.append(prst)


def _set_ooxml_arrow(line_obj: Any, *, start: bool = False, end: bool = False) -> None:
    from pptx.oxml.xmlchemy import OxmlElement

    ln = line_obj._get_or_add_ln()
    if start:
        el = OxmlElement("a:headEnd")
        el.set("type", "triangle")
        el.set("w", "med")
        el.set("len", "med")
        ln.append(el)
    if end:
        el = OxmlElement("a:tailEnd")
        el.set("type", "triangle")
        el.set("w", "med")
        el.set("len", "med")
        ln.append(el)


def _set_run_script(run: Any, script: str) -> None:
    if script == "sup":
        run._r.get_or_add_rPr().set("baseline", "30000")
    elif script == "sub":
        run._r.get_or_add_rPr().set("baseline", "-25000")


def _add_textbox(
    container_shapes: Any,
    *,
    x_pt: float,
    y_pt: float,
    w_pt: float,
    h_pt: float,
    text: str,
    font_name: str,
    font_size_pt: float,
    rgb: tuple[int, int, int],
    bold: bool = False,
    italic: bool = False,
    align: str = "left",
    runs: list[dict[str, Any]] | None = None,
    name: str = "",
) -> Any:
    from pptx.dml.color import RGBColor
    from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
    from pptx.util import Pt

    tb = container_shapes.add_textbox(Pt(x_pt), Pt(y_pt), Pt(max(w_pt, 10.0)), Pt(max(h_pt, 8.0)))
    if name:
        tb.name = name
    tf = tb.text_frame
    tf.word_wrap = True
    tf.margin_left = Pt(0)
    tf.margin_right = Pt(0)
    tf.margin_top = Pt(0)
    tf.margin_bottom = Pt(0)
    tf.vertical_anchor = MSO_ANCHOR.MIDDLE

    p = tf.paragraphs[0]
    p.alignment = {
        "center": PP_ALIGN.CENTER,
        "right": PP_ALIGN.RIGHT,
        "justify": PP_ALIGN.JUSTIFY,
    }.get((align or "left").lower(), PP_ALIGN.LEFT)

    eff_pt = max(5.5, min(72.0, font_size_pt))
    if runs:
        for seg in runs:
            r = p.add_run()
            r.text = str(seg.get("text") or "")
            r.font.name = font_name
            r.font.size = Pt(eff_pt)
            r.font.bold = bold
            r.font.italic = italic
            r.font.color.rgb = RGBColor(*rgb)
            sc = str(seg.get("script") or "normal")
            if sc in ("sub", "sup"):
                _set_run_script(r, sc)
    else:
        r = p.add_run()
        r.text = text
        r.font.name = font_name
        r.font.size = Pt(eff_pt)
        r.font.bold = bold
        r.font.italic = italic
        r.font.color.rgb = RGBColor(*rgb)
    return tb


def build_pptx_from_scene(
    scene: dict[str, Any],
    out_pptx: Path,
    *,
    width_in: float = 10.0,
    math_fallback: str = "png",
    source_html: Path | None = None,
) -> dict[str, Any]:
    """Build a native editable .pptx from an extracted Playwright DOM scene dict."""
    try:
        from pptx import Presentation
        from pptx.dml.color import RGBColor
        from pptx.enum.shapes import MSO_SHAPE
        from pptx.util import Inches, Pt
    except ImportError as exc:
        return {
            "ok": False,
            "error": (
                "python-pptx is not installed in the active Python runtime. "
                "Install it with `pip install python-pptx>=1.0.2`."
            ),
            "detail": str(exc),
        }

    canvas = scene.get("canvas") or {}
    cw = float(canvas.get("width") or 0)
    ch = float(canvas.get("height") or 0)
    if cw < 10 or ch < 10:
        return {"ok": False, "error": "Invalid canvas dimensions in extracted DOM scene"}

    slide_w_in = max(4.0, min(20.0, float(width_in)))
    slide_h_in = max(2.5, min(18.0, slide_w_in * (ch / cw)))
    scale = (slide_w_in * 72.0) / cw  # CSS px -> PowerPoint pt

    prs = Presentation()
    prs.slide_width = Inches(slide_w_in)
    prs.slide_height = Inches(slide_h_in)
    slide = prs.slides.add_slide(prs.slide_layouts[6])  # blank layout

    bg_dict = canvas.get("bg") or {"r": 255, "g": 255, "b": 255, "a": 1.0}
    bg_rgb = (int(bg_dict.get("r", 255)), int(bg_dict.get("g", 255)), int(bg_dict.get("b", 255)))
    bg_fill = slide.background.fill
    bg_fill.solid()
    bg_fill.fore_color.rgb = RGBColor(*bg_rgb)

    fonts_used: set[str] = set()
    bg_image_count = 0
    shape_count = 0
    textbox_count = 0
    formula_png_count = 0
    formula_text_count = 0
    svg_vector_count = 0

    # Organize leaf card groups: only group small self-contained cards (avoid huge outer wrapper groups
    # that would disturb z-order across layers).
    group_info = {g["id"]: g for g in (scene.get("groups") or [])}
    leaf_group_ids: set[str] = set()
    for gid, g in group_info.items():
        gr = g.get("rect") or {}
        area_ratio = (float(gr.get("w", 0)) * float(gr.get("h", 0))) / max(1.0, cw * ch)
        if 0.004 <= area_ratio <= 0.35:
            # Ensure this group does not contain another candidate group
            contains_other = False
            for oid, og in group_info.items():
                if oid == gid:
                    continue
                or_ = og.get("rect") or {}
                if (
                    or_.get("x", 0) >= gr.get("x", 0) - 2
                    and or_.get("y", 0) >= gr.get("y", 0) - 2
                    and or_.get("x", 0) + or_.get("w", 0) <= gr.get("x", 0) + gr.get("w", 0) + 2
                    and or_.get("y", 0) + or_.get("h", 0) <= gr.get("y", 0) + gr.get("h", 0) + 2
                ):
                    contains_other = True
                    break
            if not contains_other:
                leaf_group_ids.add(gid)

    group_containers: dict[str, Any] = {}

    def _target_shapes(gid: str | None) -> Any:
        if gid and gid in leaf_group_ids:
            if gid not in group_containers:
                grp = slide.shapes.add_group_shape()
                grp.name = f"group:{gid}"
                group_containers[gid] = grp
            return group_containers[gid].shapes
        return slide.shapes

    # 0. Raster background / embedded <img> layers (always placed underneath vectors and text!)
    for idx, img in enumerate(scene.get("images") or []):
        b64_data = img.get("img_b64")
        if not b64_data:
            continue
        r = img.get("rect") or {}
        w_pt = float(r.get("w", 0)) * scale
        h_pt = float(r.get("h", 0)) * scale
        if w_pt < 4.0 or h_pt < 4.0:
            continue
        x_pt = float(r.get("x", 0)) * scale
        y_pt = float(r.get("y", 0)) * scale
        raw_bytes = base64.b64decode(b64_data)
        target_c = slide.shapes if img.get("isBackground") else _target_shapes(img.get("groupId"))
        pic = target_c.add_picture(io.BytesIO(raw_bytes), Pt(x_pt), Pt(y_pt), width=Pt(w_pt), height=Pt(h_pt))
        pic.name = f"bg_image_{idx}" if img.get("isBackground") else f"image_{idx}"
        bg_image_count += 1

    # 1. Native DOM boxes (cards, panels, pills, accent borders)
    for idx, bx in enumerate(scene.get("boxes") or []):
        if bx.get("isRoot"):
            continue
        r = bx.get("rect") or {}
        w_pt = float(r.get("w", 0)) * scale
        h_pt = float(r.get("h", 0)) * scale
        if w_pt < 2.0 or h_pt < 2.0:
            continue
        x_pt = float(r.get("x", 0)) * scale
        y_pt = float(r.get("y", 0)) * scale
        fill_rgb = _blend_rgb(bx.get("bg"), bg_rgb)
        border_rgb = _blend_rgb(bx.get("borderColor"), bg_rgb)
        radius_px = float(bx.get("borderRadius") or 0)
        container = _target_shapes(bx.get("groupId"))

        shape_type = MSO_SHAPE.ROUNDED_RECTANGLE if radius_px >= 2.0 else MSO_SHAPE.RECTANGLE
        sh = container.add_shape(shape_type, Pt(x_pt), Pt(y_pt), Pt(w_pt), Pt(h_pt))
        sh.name = f"box_{idx}_{bx.get('tag', 'div')}"
        if shape_type == MSO_SHAPE.ROUNDED_RECTANGLE and sh.adjustments:
            min_dim = max(1.0, min(float(r.get("w", 1)), float(r.get("h", 1))))
            sh.adjustments[0] = min(0.45, max(0.02, radius_px / min_dim))

        if fill_rgb:
            sh.fill.solid()
            sh.fill.fore_color.rgb = RGBColor(*fill_rgb)
        else:
            sh.fill.background()

        bw_pt = float(bx.get("borderWidth") or 0) * scale
        accent = bx.get("accentSide")
        if border_rgb and bw_pt >= 0.25 and not isinstance(accent, str):
            sh.line.color.rgb = RGBColor(*border_rgb)
            sh.line.width = Pt(max(0.5, bw_pt))
            bstyle = str(bx.get("borderStyle") or "solid").lower()
            if bstyle in ("dashed", "dotted"):
                _set_ooxml_dash(sh.line, bstyle)
        else:
            sh.line.fill.background()
        shape_count += 1

        # Render colored single-side accent stripe (e.g., border-left: 4px solid ...) as a thin native bar
        if isinstance(accent, str) and border_rgb and bw_pt >= 0.4:
            stripe = {"side": accent, "width": float(bx.get("borderWidth") or 1), "color": bx.get("borderColor")}
        elif isinstance(accent, dict):
            stripe = accent
        else:
            stripe = None
        if stripe:
            s_rgb = _blend_rgb(stripe.get("color"), bg_rgb)
            s_w = max(1.0, float(stripe.get("width") or 2) * scale)
            side = stripe.get("side")
            if s_rgb and side in ("left", "right", "top", "bottom"):
                sx = x_pt if side != "right" else (x_pt + w_pt - s_w)
                sy = y_pt if side != "bottom" else (y_pt + h_pt - s_w)
                sw = s_w if side in ("left", "right") else w_pt
                sh_h = h_pt if side in ("left", "right") else s_w
                bar = container.add_shape(MSO_SHAPE.RECTANGLE, Pt(sx), Pt(sy), Pt(sw), Pt(sh_h))
                bar.name = f"accent_{idx}_{side}"
                bar.fill.solid()
                bar.fill.fore_color.rgb = RGBColor(*s_rgb)
                bar.line.fill.background()
                shape_count += 1

    # 2. Native SVG vector lines, arrows, polygons, ovals & SVG text
    for idx, sv in enumerate(scene.get("svgItems") or []):
        kind = sv.get("kind")
        container = _target_shapes(sv.get("groupId"))
        if kind == "text":
            r = sv.get("rect") or {}
            txt = str(sv.get("text") or "").strip()
            if not txt:
                continue
            fname = _resolve_font_name(sv.get("fontFamily", ""), txt)
            fonts_used.add(fname)
            rgb = _blend_rgb(sv.get("color"), bg_rgb) or (30, 34, 42)
            _add_textbox(
                container,
                x_pt=float(r.get("x", 0)) * scale - 2.0,
                y_pt=float(r.get("y", 0)) * scale - 1.0,
                w_pt=float(r.get("w", 10)) * scale + 6.0,
                h_pt=float(r.get("h", 10)) * scale + 3.0,
                text=txt,
                font_name=fname,
                font_size_pt=float(sv.get("fontSize") or 11) * scale,
                rgb=rgb,
                bold=bool(sv.get("bold")),
                align=str(sv.get("align") or "center"),
                name=f"svg_text_{idx}",
            )
            textbox_count += 1
            continue

        fill_rgb = _blend_rgb(sv.get("fill"), bg_rgb)
        stroke_rgb = _blend_rgb(sv.get("stroke"), bg_rgb)
        sw_pt = max(0.5, float(sv.get("strokeWidth") or 1.0) * scale)
        dash = str(sv.get("dash") or "")

        if kind in ("rect", "oval"):
            r = sv.get("rect") or {}
            w_pt = float(r.get("w", 0)) * scale
            h_pt = float(r.get("h", 0)) * scale
            if w_pt < 1.5 or h_pt < 1.5:
                continue
            stype = MSO_SHAPE.OVAL if kind == "oval" else (
                MSO_SHAPE.ROUNDED_RECTANGLE if float(sv.get("rx") or 0) >= 2.0 else MSO_SHAPE.RECTANGLE
            )
            sh = container.add_shape(stype, Pt(float(r.get("x", 0)) * scale), Pt(float(r.get("y", 0)) * scale), Pt(w_pt), Pt(h_pt))
            sh.name = f"svg_{kind}_{idx}"
            if fill_rgb:
                sh.fill.solid()
                sh.fill.fore_color.rgb = RGBColor(*fill_rgb)
            else:
                sh.fill.background()
            if stroke_rgb:
                sh.line.color.rgb = RGBColor(*stroke_rgb)
                sh.line.width = Pt(sw_pt)
                if dash:
                    _set_ooxml_dash(sh.line, "dashed")
            else:
                sh.line.fill.background()
            svg_vector_count += 1
            shape_count += 1
            continue

        if kind == "polyline":
            pts = sv.get("points") or []
            if len(pts) < 2:
                continue
            closed = bool(sv.get("closed"))
            x0, y0 = float(pts[0][0]) * scale, float(pts[0][1]) * scale
            fb = container.build_freeform(Pt(x0), Pt(y0))
            segs = [(Pt(float(p[0]) * scale), Pt(float(p[1]) * scale)) for p in pts[1:]]
            fb.add_line_segments(segs, close=closed)
            sh = fb.convert_to_shape()
            sh.name = f"svg_path_{idx}"
            if closed and fill_rgb:
                sh.fill.solid()
                sh.fill.fore_color.rgb = RGBColor(*fill_rgb)
            else:
                sh.fill.background()
            if stroke_rgb:
                sh.line.color.rgb = RGBColor(*stroke_rgb)
                sh.line.width = Pt(sw_pt)
                if dash:
                    _set_ooxml_dash(sh.line, "dashed")
                if sv.get("markerStart") or sv.get("markerEnd"):
                    _set_ooxml_arrow(sh.line, start=bool(sv.get("markerStart")), end=bool(sv.get("markerEnd")))
            else:
                sh.line.fill.background()
            svg_vector_count += 1
            shape_count += 1

    # 3. Native editable prose textboxes (supports HTML <sub>/<sup> chemical & math runs)
    for idx, tx in enumerate(scene.get("texts") or []):
        r = tx.get("rect") or {}
        txt = str(tx.get("text") or "").strip()
        if not txt:
            continue
        fname = _resolve_font_name(tx.get("fontFamily", ""), txt)
        fonts_used.add(fname)
        rgb = _blend_rgb(tx.get("color"), bg_rgb) or (30, 34, 42)
        container = _target_shapes(tx.get("groupId"))
        _add_textbox(
            container,
            x_pt=float(r.get("x", 0)) * scale - 1.5,
            y_pt=float(r.get("y", 0)) * scale - 1.0,
            w_pt=float(r.get("w", 12)) * scale + 5.0,
            h_pt=float(r.get("h", 10)) * scale + 3.0,
            text=txt,
            font_name=fname,
            font_size_pt=float(tx.get("fontSize") or 12) * scale,
            rgb=rgb,
            bold=bool(tx.get("bold")),
            italic=bool(tx.get("italic")),
            align=str(tx.get("align") or "left"),
            runs=tx.get("runs") if tx.get("runs") else None,
            name=f"text_{idx}",
        )
        textbox_count += 1

    # 4. MathML / Temml formulas: simple -> native editable sub/sup runs; complex -> 3x DPR transparent PNG inset (default)
    for mn in scene.get("mathNodes") or []:
        r = mn.get("rect") or {}
        x_pt = float(r.get("x", 0)) * scale
        y_pt = float(r.get("y", 0)) * scale
        w_pt = max(6.0, float(r.get("w", 10)) * scale)
        h_pt = max(6.0, float(r.get("h", 10)) * scale)
        container = _target_shapes(mn.get("groupId"))

        if mn.get("isComplex") and math_fallback == "png" and mn.get("png_b64"):
            png_bytes = base64.b64decode(mn["png_b64"])
            pic = container.add_picture(io.BytesIO(png_bytes), Pt(x_pt), Pt(y_pt), width=Pt(w_pt), height=Pt(h_pt))
            pic.name = f"formula_png_{mn.get('idx', 0)}"
            formula_png_count += 1
        else:
            txt = str(mn.get("text") or "").strip()
            if not txt:
                continue
            fname = "Cambria Math" if not _CJK_RE.search(txt) else "Microsoft YaHei"
            fonts_used.add(fname)
            rgb = _blend_rgb(mn.get("color"), bg_rgb) or (30, 34, 42)
            _add_textbox(
                container,
                x_pt=x_pt - 1.0,
                y_pt=y_pt - 1.0,
                w_pt=w_pt + 6.0,
                h_pt=h_pt + 3.0,
                text=txt,
                font_name=fname,
                font_size_pt=float(mn.get("fontSize") or 12) * scale,
                rgb=rgb,
                runs=mn.get("runs") if mn.get("runs") else None,
                name=f"formula_text_{mn.get('idx', 0)}",
            )
            textbox_count += 1
            formula_text_count += 1

    # Remove empty placeholder groups if any
    out_pptx.parent.mkdir(parents=True, exist_ok=True)
    prs.save(str(out_pptx))

    # Deterministic re-open verification
    reopened = Presentation(str(out_pptx))
    v_slide = reopened.slides[0]
    reopen_texts: list[str] = []
    reopen_shapes = 0
    reopen_groups = 0
    reopen_pics = 0

    def _walk_shapes(shapes_coll: Any) -> None:
        nonlocal reopen_shapes, reopen_groups, reopen_pics
        for s in shapes_coll:
            reopen_shapes += 1
            if s.shape_type == 6:  # GROUP
                reopen_groups += 1
                _walk_shapes(s.shapes)
            elif s.shape_type == 13:  # PICTURE
                reopen_pics += 1
            if getattr(s, "has_text_frame", False):
                t = (s.text_frame.text or "").strip()
                if t:
                    reopen_texts.append(t)

    _walk_shapes(v_slide.shapes)

    src_texts = [str(t.get("text") or "").strip() for t in (scene.get("texts") or []) if str(t.get("text") or "").strip()]
    joined_reopen = " ".join(reopen_texts)
    matched_src = sum(1 for t in src_texts if t in joined_reopen)
    coverage = round(matched_src / len(src_texts), 4) if src_texts else 1.0

    report = {
        "ok": True,
        "output_pptx": str(out_pptx),
        "source_html": str(source_html) if source_html else None,
        "source_sha256": hashlib.sha256(source_html.read_bytes()).hexdigest() if source_html and source_html.is_file() else None,
        "slide_size_in": [round(slide_w_in, 3), round(slide_h_in, 3)],
        "canvas_px": [cw, ch],
        "math_fallback": math_fallback,
        "counts": {
            "bg_images": bg_image_count,
            "native_shapes": shape_count,
            "native_textboxes": textbox_count,
            "svg_vectors": svg_vector_count,
            "groups": reopen_groups,
            "complex_formula_pngs": formula_png_count,
            "editable_formulas": formula_text_count,
            "reopen_total_shapes": reopen_shapes,
            "reopen_pictures": reopen_pics,
            "reopen_nonempty_textboxes": len(reopen_texts),
        },
        "text_coverage_ratio": coverage,
        "fonts_used": sorted(fonts_used),
        "notes": [
            "All diagram cards, borders, SVG arrows, and prose labels are native editable PowerPoint shapes/textboxes.",
            "Complex multi-line/fraction MathML equations are embedded as 3x DPR transparent PNG insets by default (`--math-fallback png`).",
            "Manual module drag in PowerPoint does not auto-reroute connectors; arrows are independently selectable native paths.",
        ],
    }
    report_path = out_pptx.with_suffix(".pptx-report.json")
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    report["report_json"] = str(report_path)
    return report


def export_html_to_pptx(
    html_file: Path,
    output: Path | None = None,
    *,
    render_math: bool = True,
    math_fallback: str = "png",
    width_in: float = 10.0,
) -> dict[str, Any]:
    """End-to-end export of an HTML architecture/flowchart figure to native editable .pptx."""
    src = Path(html_file).expanduser().resolve()
    if not src.is_file():
        return {"ok": False, "error": f"HTML file not found: {src}"}
    out_p = Path(output).expanduser().resolve() if output else src.with_suffix(".pptx")

    with tempfile.TemporaryDirectory(prefix="ma_pptx_scene_") as td:
        scene_json = Path(td) / "scene.json"
        cmd_args = [
            "--file", str(src),
            "--dump-pptx-scene", str(scene_json),
            "--math-fallback", math_fallback,
        ]
        if render_math:
            cmd_args.append("--render-math")
        proc = runtime.run_python_script(
            paths.VENDOR_TOOLS_DIR / "screenshot_capture.py",
            cmd_args,
            cwd=src.parent,
            capture=True,
            timeout=90,
        )
        if proc.returncode != 0 or not scene_json.is_file():
            return {
                "ok": False,
                "error": "Playwright DOM scene extraction failed",
                "returncode": proc.returncode,
                "stdout": proc.stdout[-1200:],
                "stderr": proc.stderr[-1200:],
            }
        scene = json.loads(scene_json.read_text(encoding="utf-8"))

    return build_pptx_from_scene(
        scene,
        out_p,
        width_in=width_in,
        math_fallback=math_fallback,
        source_html=src,
    )

"""Layered Editable 3D Scientific Mechanism Diagram Engine.

Implements the clean two-layer paradigm for publication-grade 2.5D/3D scientific mechanism figures:
  1. Layer 0 (Base): Clean zero-text 3D isometric cutaway illustration (PNG/JPG/WEBP),
     inspected via a 10% coordinate ruler grid (`render_coordinate_grid`).
  2. Layer 1 (Editable Vector & Typography Overlay): Declarative JSON spec compiled into a
     self-contained HTML + SVG overlay (`build_3d_mechanism_html`) supporting solid, double-shaft,
     dashed, dotted, and curved Bezier arrows, leader lines, boxed/haloed labels with chemical
     subscripts/superscripts (`CH<sub>4</sub>`, `NO<sub>3</sub><sup>-</sup>`), and structured legends.

Outputs:
  - Self-contained `.html` overlay
  - Optional cropped vector-annotated `.pdf` (via Playwright `screenshot_capture.py`)
  - Optional native editable `.pptx` (via `pptx_export.py`, with 3D base as bottom picture layer,
    arrows as native vector shapes, and chemical formulas as native OOXML sub/sup textboxes).
"""

from __future__ import annotations

import base64
import html as _html
import math
import re
from pathlib import Path
from typing import Any

from . import paths, pptx_export, runtime

_SAFE_INLINE_TAGS = ("sub", "sup", "b", "strong", "i", "em", "br")
_SAFE_TAG_RE = re.compile(r"<(/?)(sub|sup|b|strong|i|em|br)\s*/?>", re.I)

_PCT = {"type":"number", "minimum":0, "maximum":100}
_POINT = {"type":"array", "minItems":2, "maxItems":2, "items":_PCT,
          "description":"[x, y] as percentages from the top left of the source image."}
_STRING = {"type":"string", "minLength":1}
_SIZE = {"type":"number", "exclusiveMinimum":0}
_CORNERS = ["top-left", "top-right", "bottom-left", "bottom-right"]
_LEGEND_ITEMS = {"type":"array", "minItems":1, "items":{
    "type":"object", "anyOf":[{"required":["label"]},{"required":["text"]}],
    "properties":{"label":_STRING, "text":_STRING, "style":_STRING, "color":_STRING},
}}
OVERLAY_SCHEMA = {
    "type":"object", "required":["base_image"],
    "description":"Editable vector overlay. Locations are percentages. Font sizes and offsets are CSS pixels.",
    "properties":{
        "base_image":_STRING, "title":{"type":"string"},
        "canvas_width_px":{"type":"number","minimum":480,"maximum":1800,"default":1080},
        "print_width_in":dict(_SIZE, minimum=0.1, description="Optional final width for printed label sizing, in inches."),
        "labels":{"type":"array","items":{
            "type":"object","required":["text"],"oneOf":[{"required":["pos"]},{"required":["x","y"]}],
            "properties":{"pos":_POINT,"x":_PCT,"y":_PCT,"text":_STRING,"leader_to":_POINT,
                          "font_size":_SIZE,"size":_SIZE,"anchor":{"enum":["left","center","right"]},
                          **{k:{"type":"boolean"} for k in ("bold","box","halo")},
                          **{k:_STRING for k in ("bg","border","color","leader_color","align")}},
        }},
        "arrows":{"type":"array","items":{
            "type":"object","required":["from","to"],
            "properties":{"from":_POINT,"to":_POINT,"via":_POINT,"width":_SIZE,
                          "style":{"enum":["solid","dashed","dotted","double","curved"]},
                          "color":_STRING,"label":{"type":"string"},"label_color":_STRING,
                          "label_font_size":_SIZE,"label_size":_SIZE,"halo":{"type":"boolean"},
                          "bidirectional":{"type":"boolean"},
                          "label_pos":{"oneOf":[_POINT,{"enum":["start","mid","end"]}]},
                          "label_offset":{"type":"array","minItems":2,"maxItems":2,"items":{"type":"number"}}},
        }},
        "legend":{"oneOf":[_LEGEND_ITEMS,{
            "type":"object","oneOf":[{"required":["items"]},{"required":["sections"]}],
            "properties":{"pos":{"oneOf":[_POINT,{"enum":_CORNERS}]},"title":{"type":"string"},
                          "width_pct":dict(_SIZE,maximum=100),"font_size":_SIZE,"items":_LEGEND_ITEMS,
                          "sections":{"type":"array","minItems":1,"items":{
                              "type":"object","required":["items"],
                              "properties":{"heading":{"type":"string"},"items":_LEGEND_ITEMS}}}},
        }]},
    },
}


def _validate_overlay(spec):
    """Validate both inline and file inputs before writing or counting an annotation."""
    def validate(value, field, schema):
        if "oneOf" in schema and "type" not in schema:
            for choice in schema["oneOf"]:
                if value in choice.get("enum", []):
                    return
                if choice.get("type") == "array" and isinstance(value, (list,tuple)):
                    return validate(value, field, choice)
                if choice.get("type") == "object" and isinstance(value, dict):
                    return validate(value, field, choice)
            raise ValueError(f"{field} 需要有效的位置或图例配置。")
        kind = schema.get("type")
        if kind == "object" and isinstance(value, dict):
            for key in schema.get("required", []):
                if key not in value:
                    raise ValueError(f"{field}.{key} 是必填项。")
            for op in ("anyOf","oneOf"):
                if op in schema:
                    options = [entry["required"] for entry in schema[op]]
                    count = sum(all(k in value for k in group) for group in options)
                    if not count or op == "oneOf" and count != 1:
                        raise ValueError(f"{field} 请指定一组有效参数 {options}。")
            for k, entry in schema["properties"].items():
                if k in value:
                    validate(value[k], f"{field}.{k}", entry)
            return
        if kind == "array" and isinstance(value, (list,tuple)):
            if not schema.get("minItems",0) <= len(value) <= schema.get("maxItems",math.inf):
                raise ValueError(f"{field} 数组长度有误。")
            for i, item in enumerate(value):
                validate(item, f"{field}[{i}]", schema["items"])
            return
        if "enum" in schema and value in schema["enum"]:
            return
        if kind == "number" and type(value) in (int,float) and math.isfinite(value):
            if (schema.get("minimum",-math.inf) <= value <= schema.get("maximum",math.inf)
                    and value > schema.get("exclusiveMinimum",-math.inf)):
                return
        if kind == "string" and isinstance(value,str) and len(value.strip()) >= schema.get("minLength",0):
            return
        if kind == "boolean" and type(value) is bool:
            return
        raise ValueError(f"{field} 类型、范围或选项无效。")

    validate(spec, "spec", OVERLAY_SCHEMA)
    for index, arrow in enumerate(spec.get("arrows", ())):
        if tuple(arrow["from"]) == tuple(arrow["to"]):
            raise ValueError(f"spec.arrows[{index}] 起点与终点不能相同。")


def _sanitize_rich_html(raw: str) -> str:
    """Escape arbitrary HTML while preserving safe inline formatting & chemical sub/sup tags."""
    if not raw:
        return ""
    tokens: list[str] = []

    def _stash(m: re.Match[str]) -> str:
        slash = m.group(1)
        tag = m.group(2).lower()
        idx = len(tokens)
        if tag == "br":
            tokens.append("<br/>")
        else:
            tokens.append(f"<{slash}{tag}>")
        return f"\x00TAG{idx}\x00"

    masked = _SAFE_TAG_RE.sub(_stash, str(raw))
    escaped = _html.escape(masked, quote=False)
    for idx, tok in enumerate(tokens):
        escaped = escaped.replace(f"\x00TAG{idx}\x00", tok)
    return escaped


def render_coordinate_grid(
    image_path: Path,
    out_grid_path: Path | None = None,
    *,
    step: int = 10,
    minor_step: int = 5,
) -> dict[str, Any]:
    """Overlay a temporary 0-100% precision coordinate ruler grid on a 3D base image for anchor picking."""
    from PIL import Image, ImageDraw

    src = Path(image_path).expanduser().resolve()
    if not src.is_file():
        return {"ok": False, "error": f"Base image not found: {src}"}

    out_p = Path(out_grid_path).expanduser().resolve() if out_grid_path else src.with_name(f"{src.stem}_grid.png")
    out_p.parent.mkdir(parents=True, exist_ok=True)

    step = max(5, min(25, int(step)))
    minor_step = max(2, min(step, int(minor_step)))

    with Image.open(src) as raw_im:
        base = raw_im.convert("RGBA")
    w, h = base.size
    overlay = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)

    # Minor dashed grid lines
    if minor_step < step:
        for pct in range(minor_step, 100, minor_step):
            if pct % step == 0:
                continue
            x = int(round(w * pct / 100.0))
            for y0 in range(0, h, 14):
                draw.line([(x, y0), (x, min(h, y0 + 6))], fill=(14, 165, 233, 75), width=1)
            y = int(round(h * pct / 100.0))
            for x0 in range(0, w, 14):
                draw.line([(x0, y), (min(w, x0 + 6), y)], fill=(14, 165, 233, 75), width=1)

    # Major grid lines + edge coordinate pills
    for pct in range(0, 101, step):
        x = min(w - 1, int(round(w * pct / 100.0)))
        y = min(h - 1, int(round(h * pct / 100.0)))
        if 0 < pct < 100:
            draw.line([(x, 0), (x, h)], fill=(2, 132, 199, 170), width=1)
            draw.line([(0, y), (w, y)], fill=(2, 132, 199, 170), width=1)
        # Top & bottom X ticks
        lbl = f"{pct}"
        bx = max(2, min(w - 28, x - 11))
        draw.rectangle([bx, 2, bx + 26, 17], fill=(15, 23, 42, 210))
        draw.text((bx + 4, 4), lbl, fill=(240, 249, 255, 255))
        draw.rectangle([bx, h - 18, bx + 26, h - 3], fill=(15, 23, 42, 210))
        draw.text((bx + 4, h - 16), lbl, fill=(240, 249, 255, 255))
        # Left & right Y ticks
        if 0 < pct < 100:
            by = max(20, min(h - 34, y - 7))
            draw.rectangle([2, by, 28, by + 15], fill=(15, 23, 42, 210))
            draw.text((6, by + 2), lbl, fill=(240, 249, 255, 255))
            draw.rectangle([w - 29, by, w - 3, by + 15], fill=(15, 23, 42, 210))
            draw.text((w - 25, by + 2), lbl, fill=(240, 249, 255, 255))

    # Faint intersection coordinate callouts every 2*step (e.g. 20, 40, 60, 80)
    cross_step = step * 2
    for xp in range(cross_step, 100, cross_step):
        for yp in range(cross_step, 100, cross_step):
            cx = int(round(w * xp / 100.0))
            cy = int(round(h * yp / 100.0))
            draw.ellipse([cx - 3, cy - 3, cx + 3, cy + 3], fill=(2, 132, 199, 215))
            tag = f"({xp},{yp})"
            draw.rectangle([cx + 4, cy + 2, cx + 48, cy + 16], fill=(255, 255, 255, 190))
            draw.text((cx + 6, cy + 4), tag, fill=(12, 74, 110, 240))

    merged = Image.alpha_composite(base, overlay).convert("RGB")
    merged.save(out_p, "PNG", optimize=True)
    return {
        "ok": True,
        "source_image": str(src),
        "grid_image": str(out_p),
        "width_px": w,
        "height_px": h,
        "step_pct": step,
        "usage_note": (
            "Inspect `grid_image` visually to pick [x%, y%] coordinates (0..100), then feed the "
            "ORIGINAL clean `source_image` (never the grid preview) into `build_3d_mechanism_overlay`."
        ),
    }


def _pct_xy(pt: list[float] | tuple[float, float], cw: float, ch: float) -> tuple[float, float]:
    return (float(pt[0]) * cw / 100.0, float(pt[1]) * ch / 100.0)


def _arrowhead_polygon(
    tip_x: float,
    tip_y: float,
    from_x: float,
    from_y: float,
    *,
    length: float = 11.0,
    half_w: float = 4.6,
) -> tuple[str, tuple[float, float]]:
    """Return SVG polygon points for a sharp triangular arrowhead + shortened shaft endpoint."""
    dx = tip_x - from_x
    dy = tip_y - from_y
    dist = math.hypot(dx, dy)
    if dist < 1e-4:
        return "", (tip_x, tip_y)
    ux, uy = dx / dist, dy / dist
    px, py = -uy, ux
    base_x = tip_x - ux * length
    base_y = tip_y - uy * length
    p1 = (tip_x, tip_y)
    p2 = (base_x + px * half_w, base_y + py * half_w)
    p3 = (base_x - px * half_w, base_y - py * half_w)
    pts = f"{p1[0]:.1f},{p1[1]:.1f} {p2[0]:.1f},{p2[1]:.1f} {p3[0]:.1f},{p3[1]:.1f}"
    # Shaft ends slightly inside triangle base so zero gap appears
    shaft_end = (tip_x - ux * (length * 0.78), tip_y - uy * (length * 0.78))
    return pts, shaft_end


def _render_arrow_svg(arr: dict[str, Any], cw: float, ch: float) -> tuple[list[str], tuple[float, float]]:
    """Compile one declarative arrow into explicit SVG lines/paths/polygons (no <marker> dependency!).

    Using explicit arrowheads guarantees identical rendering in Chromium PDF AND native PowerPoint shapes.
    """
    p0 = _pct_xy(arr["from"], cw, ch)
    p1 = _pct_xy(arr["to"], cw, ch)
    style = str(arr.get("style") or "solid").strip().lower()
    color = str(arr.get("color") or "#1F2937")
    width = max(1.0, float(arr.get("width") or 2.2))
    bidir = bool(arr.get("bidirectional", False))
    via_raw = arr.get("via")
    via = _pct_xy(via_raw, cw, ch) if via_raw else None
    if style == "curved" and via is None:
        # Auto gentle curve offset perpendicular to chord
        mx, my = (p0[0] + p1[0]) / 2.0, (p0[1] + p1[1]) / 2.0
        dx, dy = p1[0] - p0[0], p1[1] - p0[1]
        via = (mx - dy * 0.16, my + dx * 0.16)

    head_len = max(9.0, width * 4.4)
    head_hw = max(3.8, width * 1.9)
    elems: list[str] = []

    ref_end = via if via is not None else p0
    end_poly, shaft_end = _arrowhead_polygon(p1[0], p1[1], ref_end[0], ref_end[1], length=head_len, half_w=head_hw)

    shaft_start = p0
    start_poly = ""
    if bidir:
        ref_start = via if via is not None else p1
        start_poly, shaft_start = _arrowhead_polygon(p0[0], p0[1], ref_start[0], ref_start[1], length=head_len, half_w=head_hw)

    dash_attr = ""
    if style == "dashed":
        dash_attr = ' stroke-dasharray="5,4"'
    elif style == "dotted":
        dash_attr = ' stroke-dasharray="2.2,3.2"'

    if style == "double" and via is None:
        # Two crisp parallel rails + unified sharp arrowhead (classic CH4 double-arrow style)
        dx, dy = shaft_end[0] - shaft_start[0], shaft_end[1] - shaft_start[1]
        dist = max(1e-4, math.hypot(dx, dy))
        nx, ny = (-dy / dist), (dx / dist)
        sep = max(1.8, width * 0.85)
        rail_w = max(1.1, width * 0.62)
        for sgn in (-1.0, 1.0):
            ax1, ay1 = shaft_start[0] + nx * sep * sgn, shaft_start[1] + ny * sep * sgn
            ax2, ay2 = shaft_end[0] + nx * sep * sgn, shaft_end[1] + ny * sep * sgn
            elems.append(
                f'<line x1="{ax1:.1f}" y1="{ay1:.1f}" x2="{ax2:.1f}" y2="{ay2:.1f}" '
                f'stroke="{_html.escape(color)}" stroke-width="{rail_w:.2f}" stroke-linecap="round"/>'
            )
    elif via is not None:
        elems.append(
            f'<path d="M {shaft_start[0]:.1f} {shaft_start[1]:.1f} '
            f'Q {via[0]:.1f} {via[1]:.1f} {shaft_end[0]:.1f} {shaft_end[1]:.1f}" '
            f'fill="none" stroke="{_html.escape(color)}" stroke-width="{width:.2f}"'
            f'{dash_attr} stroke-linecap="round"/>'
        )
    else:
        elems.append(
            f'<line x1="{shaft_start[0]:.1f}" y1="{shaft_start[1]:.1f}" '
            f'x2="{shaft_end[0]:.1f}" y2="{shaft_end[1]:.1f}" '
            f'stroke="{_html.escape(color)}" stroke-width="{width:.2f}"'
            f'{dash_attr} stroke-linecap="round"/>'
        )

    if end_poly:
        elems.append(f'<polygon points="{end_poly}" fill="{_html.escape(color)}" stroke="none"/>')
    if start_poly:
        elems.append(f'<polygon points="{start_poly}" fill="{_html.escape(color)}" stroke="none"/>')

    # Compute default label anchor point
    lpos = arr.get("label_pos", "end")
    if isinstance(lpos, (list, tuple)) and len(lpos) == 2:
        lx, ly = _pct_xy(lpos, cw, ch)
    elif str(lpos).lower() == "start":
        lx, ly = p0
    elif str(lpos).lower() == "mid":
        if via is not None:
            # Quadratic Bezier midpoint at t=0.5: 0.25*P0 + 0.5*Via + 0.25*P1
            lx = 0.25 * p0[0] + 0.5 * via[0] + 0.25 * p1[0]
            ly = 0.25 * p0[1] + 0.5 * via[1] + 0.25 * p1[1]
        else:
            lx, ly = (p0[0] + p1[0]) / 2.0, (p0[1] + p1[1]) / 2.0
    else:
        # "end": push slightly beyond arrow tip along direction vector
        dx, dy = p1[0] - ref_end[0], p1[1] - ref_end[1]
        dist = max(1e-4, math.hypot(dx, dy))
        lx, ly = p1[0] + (dx / dist) * 16.0, p1[1] + (dy / dist) * 14.0

    off = arr.get("label_offset") or [0, 0]
    lx += float(off[0])
    ly += float(off[1])
    return elems, (lx, ly)


def _legend_swatch_svg(style: str, color: str) -> str:
    st = (style or "solid").strip().lower()
    col = _html.escape(color or "#1F2937")
    if st == "double":
        body = (
            f'<line x1="2" y1="6.3" x2="27" y2="6.3" stroke="{col}" stroke-width="1.35"/>'
            f'<line x1="2" y1="9.7" x2="27" y2="9.7" stroke="{col}" stroke-width="1.35"/>'
            f'<polygon points="34,8 25,4.2 25,11.8" fill="{col}"/>'
        )
    elif st == "dashed":
        body = (
            f'<line x1="2" y1="8" x2="26" y2="8" stroke="{col}" stroke-width="1.8" stroke-dasharray="3.5,2.5"/>'
            f'<polygon points="34,8 25,4.5 25,11.5" fill="{col}"/>'
        )
    elif st == "dotted":
        body = (
            f'<line x1="2" y1="8" x2="26" y2="8" stroke="{col}" stroke-width="1.8" stroke-dasharray="1.8,2.4"/>'
            f'<polygon points="34,8 25,4.5 25,11.5" fill="{col}"/>'
        )
    else:
        body = (
            f'<line x1="2" y1="8" x2="26" y2="8" stroke="{col}" stroke-width="2.0"/>'
            f'<polygon points="34,8 25,4.5 25,11.5" fill="{col}"/>'
        )
    return f'<svg class="leg-swatch" width="36" height="16" viewBox="0 0 36 16">{body}</svg>'


def build_3d_mechanism_html(
    spec: dict[str, Any],
    out_html: Path,
    *,
    base_dir: Path | None = None,
    embed_base: bool = True,
    export_pdf: bool = False,
    export_pptx: bool = False,
    math_fallback: str = "png",
) -> dict[str, Any]:
    """Compile a declarative 3D mechanism overlay spec into HTML + optional vector PDF + native PPTX."""
    from PIL import Image

    try:
        _validate_overlay(spec)
    except (ValueError, OverflowError) as exc:
        return {"ok":False, "error":str(exc)}
    out_html = Path(out_html).expanduser().resolve()

    base_raw = str(spec.get("base_image") or "").strip()
    if not base_raw:
        return {"ok": False, "error": "spec.base_image is required"}

    base_p = Path(base_raw).expanduser()
    if not base_p.is_absolute():
        search_root = base_dir.resolve() if base_dir else out_html.parent
        cand = (search_root / base_p).resolve()
        base_p = cand if cand.is_file() else (out_html.parent / base_p).resolve()
    if not base_p.is_file():
        return {"ok": False, "error": f"Base 3D image not found: {base_p}"}

    with Image.open(base_p) as im:
        img_w, img_h = im.size

    cw = float(spec.get("canvas_width_px", 1080))
    ch = round(cw * (img_h / max(1, img_w)), 2)
    # Mirror the figure PDF check's aspect buckets, 80% height cap and
    # conservative 5.5 in Word limit unless actual placement is supplied.
    aspect = img_h / img_w
    fraction = 0.90 if aspect <= 0.80 else 0.80 if aspect <= 1.20 else 0.60 if aspect <= 1.60 else 0.46
    printed = spec.get("print_width_in", min(5.5, 6.299 * fraction, 0.8 * 9.7 / aspect))
    default_size = max(12, math.ceil(8.5 * cw / (72 * printed)))
    warnings = []

    def font_size(entry, field, *keys):
        px = next((entry[k] for k in keys if k in entry), default_size)
        pt = px * printed * 72 / cw
        if pt < 8:
            warnings.append(f"{field} 印刷字号估计为 {pt:.1f} pt，建议至少使用 {default_size}px。")
        return px

    if embed_base:
        ext = base_p.suffix.lower()
        mime = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp"}.get(ext, "image/png")
        img_src = f"data:{mime};base64,{base64.b64encode(base_p.read_bytes()).decode('ascii')}"
    else:
        img_src = base_p.as_uri()

    svg_elems: list[str] = []
    label_divs: list[str] = []

    # Optional top-left figure title (kept editable as native textbox)
    title_txt = str(spec.get("title") or "").strip()
    if title_txt:
        label_divs.append(
            f'<div class="mech-title" data-mh-group="mech_title">{_sanitize_rich_html(title_txt)}</div>'
        )

    # Arrows + arrow labels
    arrows = spec.get("arrows") or []
    for idx, arr in enumerate(arrows):
        elems, (lx, ly) = _render_arrow_svg(arr, cw, ch)
        svg_elems.extend(elems)
        lbl = str(arr.get("label") or "").strip()
        if lbl:
            lcol = str(arr.get("label_color") or arr.get("color") or "#111827")
            lfs = font_size(arr, f"arrows[{idx}]", "label_font_size", "label_size")
            halo = " halo" if arr.get("halo", True) else ""
            label_divs.append(
                f'<div class="mech-label arrow-lbl{halo}" data-mh-group="arr_lbl_{idx}" '
                f'style="left:{lx:.1f}px; top:{ly:.1f}px; color:{_html.escape(lcol)}; '
                f'font-size:{lfs:.1f}px; transform:translate(-50%,-50%);">'
                f'{_sanitize_rich_html(lbl)}</div>'
            )

    # Free labels & leader lines
    labels = spec.get("labels") or []
    for idx, lb in enumerate(labels):
        pos = lb["pos"] if "pos" in lb else [lb["x"], lb["y"]]
        txt = lb["text"].strip()
        px, py = _pct_xy(pos, cw, ch)
        if lb.get("leader_to"):
            tx, ty = _pct_xy(lb["leader_to"], cw, ch)
            lcol = str(lb.get("leader_color") or "#475569")
            svg_elems.append(
                f'<line x1="{px:.1f}" y1="{py:.1f}" x2="{tx:.1f}" y2="{ty:.1f}" '
                f'stroke="{_html.escape(lcol)}" stroke-width="1.2" stroke-linecap="round"/>'
            )
            svg_elems.append(
                f'<circle cx="{tx:.1f}" cy="{ty:.1f}" r="2.6" fill="{_html.escape(lcol)}"/>'
            )

        is_box = bool(lb.get("box", False))
        use_halo = bool(lb.get("halo", not is_box))
        cls = "mech-label" + (" boxed" if is_box else "") + (" halo" if use_halo else "")
        color = str(lb.get("color") or "#111827")
        fs = font_size(lb, f"labels[{idx}]", "font_size", "size")
        fw = "700" if lb.get("bold", True) else "500"
        align = str(lb.get("align") or "center")
        anchor = str(lb.get("anchor") or "center").lower()
        tx_shift = {"left": "0%", "right": "-100%"}.get(anchor, "-50%")
        extra_css = ""
        if is_box:
            bg = str(lb.get("bg") or "#FFFFFF")
            border = str(lb.get("border") or "#475569")
            extra_css = f"background:{_html.escape(bg)}; border:1.2px solid {_html.escape(border)};"
        label_divs.append(
            f'<div class="{cls}" data-mh-group="lbl_{idx}" '
            f'style="left:{px:.1f}px; top:{py:.1f}px; color:{_html.escape(color)}; '
            f'font-size:{fs:.1f}px; font-weight:{fw}; text-align:{_html.escape(align)}; '
            f'transform:translate({tx_shift},-50%); {extra_css}">'
            f'{_sanitize_rich_html(txt)}</div>'
        )

    # Structured legend box
    legend = spec.get("legend")
    legend_html = ""
    if isinstance(legend, (list,tuple)):
        legend = {"items":legend}
    legend_size = font_size(legend or {}, "legend", "font_size")
    if isinstance(legend, dict):
        sections = legend.get("sections") or []
        if not sections and legend.get("items"):
            sections = [{"heading": str(legend.get("title") or "图例"), "items": legend["items"]}]
        if sections:
            pos = legend.get("pos", "top-right")
            if isinstance(pos, (list, tuple)) and len(pos) == 2:
                lx, ly = _pct_xy(pos, cw, ch)
                pos_style = f"left:{lx:.1f}px; top:{ly:.1f}px;"
            else:
                pos_map = {
                    "top-right": "right:14px; top:12px;",
                    "top-left": "left:14px; top:12px;",
                    "bottom-right": "right:14px; bottom:12px;",
                    "bottom-left": "left:14px; bottom:12px;",
                }
                pos_style = pos_map.get(str(pos).lower(), "right:14px; top:12px;")
            if legend.get("width_pct"):
                w_px = max(120.0, float(legend["width_pct"]) * cw / 100.0)
                pos_style += f" width:{w_px:.1f}px;"
            sec_blocks = []
            for sec in sections:
                hd = str(sec.get("heading") or "").strip()
                if hd:
                    sec_blocks.append(f'<div class="leg-heading">{_sanitize_rich_html(hd)}</div>')
                for it in sec.get("items") or []:
                    sw = _legend_swatch_svg(str(it.get("style") or "solid"), str(it.get("color") or "#1F2937"))
                    item_txt = str(it.get("label") or it.get("text") or "")
                    sec_blocks.append(
                        f'<div class="leg-row">{sw}<span class="leg-text">{_sanitize_rich_html(item_txt)}</span></div>'
                    )
            legend_html = f'<div class="mech-legend" data-mh-group="mech_legend" style="{pos_style}">{"".join(sec_blocks)}</div>'

    html_doc = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8"/>
<title>{_html.escape(title_txt or out_html.stem)}</title>
<style>
  * {{ box-sizing: border-box; }}
  html, body {{
    margin: 0;
    padding: 0;
    width: {cw:.0f}px;
    height: {ch:.0f}px;
    overflow: hidden;
    background: #FFFFFF;
    font-family: "Microsoft YaHei", "PingFang SC", "Noto Sans SC", Arial, sans-serif;
  }}
  .fig {{
    display: block;
    position: relative;
    width: {cw:.0f}px;
    height: {ch:.0f}px;
    background: #FFFFFF;
    overflow: hidden;
  }}
  .base-3d-img {{
    position: absolute;
    left: 0;
    top: 0;
    width: {cw:.0f}px;
    height: {ch:.0f}px;
    display: block;
    object-fit: contain;
    z-index: 1;
  }}
  .overlay-svg {{
    position: absolute;
    left: 0;
    top: 0;
    width: {cw:.0f}px;
    height: {ch:.0f}px;
    z-index: 2;
    pointer-events: none;
  }}
  .mech-title {{
    position: absolute;
    left: 18px;
    top: 12px;
    z-index: 4;
    font-size: {default_size * 1.3:.1f}px;
    font-weight: 700;
    color: #111827;
    line-height: 1.25;
  }}
  .mech-label {{
    position: absolute;
    z-index: 4;
    line-height: 1.25;
    white-space: nowrap;
  }}
  .mech-label.arrow-lbl {{
    font-weight: 700;
  }}
  .mech-label.halo {{
    background: rgba(255, 255, 255, 0.93);
    border-radius: 0.18em;
    padding: 0 0.12em;
  }}
  .mech-label.boxed {{
    padding: 4px 9px;
    border-radius: 5px;
    box-shadow: 0 1px 2px rgba(15, 23, 42, 0.08);
    white-space: normal;
  }}
  .mech-label sub, .mech-label sup, .leg-text sub, .leg-text sup {{
    font-size: 72%;
    line-height: 0;
  }}
  .mech-legend {{
    position: absolute;
    z-index: 5;
    background: rgba(255, 255, 255, 0.94);
    border: 1px solid #CBD5E1;
    border-radius: 6px;
    padding: 7px 10px;
    min-width: 150px;
  }}
  .leg-heading {{
    font-size: {legend_size * 1.05:.1f}px;
    font-weight: 700;
    color: #1E293B;
    margin: 3px 0 4px 0;
  }}
  .leg-heading:first-child {{
    margin-top: 0;
  }}
  .leg-row {{
    display: flex;
    align-items: center;
    gap: 6px;
    margin: 2px 0;
  }}
  .leg-swatch {{
    flex: 0 0 auto;
    display: block;
  }}
  .leg-text {{
    font-size: {legend_size:.1f}px;
    font-weight: 600;
    color: #1E293B;
    line-height: 1.2;
  }}
</style>
</head>
<body>
<div class="fig" data-mh-palette="user">
  <img class="base-3d-img" src="{img_src}" alt="3D scientific mechanism base"/>
  <svg class="overlay-svg" viewBox="0 0 {cw:.0f} {ch:.0f}" xmlns="http://www.w3.org/2000/svg">
    {"".join(svg_elems)}
  </svg>
  {"".join(label_divs)}
  {legend_html}
</div>
</body>
</html>
"""
    out_html.parent.mkdir(parents=True, exist_ok=True)
    out_html.write_text(html_doc, encoding="utf-8")

    result: dict[str, Any] = {
        "ok": True,
        "output_html": str(out_html),
        "base_image": str(base_p),
        "canvas_px": [int(round(cw)), int(round(ch))],
        "print_width_in": printed,
        "default_font_px": default_size,
        "warnings": warnings,
        "arrow_count": len(arrows),
        "label_count": len(labels),
        "has_legend": bool(legend_html),
    }

    if export_pdf:
        pdf_out = out_html.with_suffix(".pdf")
        proc = runtime.run_python_script(
            paths.VENDOR_TOOLS_DIR / "screenshot_capture.py",
            ["--file", str(out_html), "--out", str(pdf_out), "--format", "pdf", "--render-math"],
            cwd=out_html.parent,
            capture=True,
            timeout=90,
        )
        result["output_pdf"] = str(pdf_out) if proc.returncode == 0 and pdf_out.is_file() else None
        result["pdf_ok"] = bool(proc.returncode == 0 and pdf_out.is_file())
        if not result["pdf_ok"]:
            result["pdf_error"] = (proc.stderr or proc.stdout)[-800:]

    if export_pptx:
        pptx_res = pptx_export.export_html_to_pptx(
            out_html,
            output=out_html.with_suffix(".pptx"),
            render_math=True,
            math_fallback=math_fallback,
        )
        result["pptx_ok"] = bool(pptx_res.get("ok"))
        result["output_pptx"] = pptx_res.get("output_pptx")
        result["pptx_counts"] = pptx_res.get("counts")
        result["pptx_text_coverage"] = pptx_res.get("text_coverage_ratio")
        if not result["pptx_ok"]:
            result["pptx_error"] = pptx_res.get("error")

    return result

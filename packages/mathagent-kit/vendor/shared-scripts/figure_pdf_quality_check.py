#!/usr/bin/env python3
"""Inspect final vector figures for print size, fonts, clashes and text contrast."""
from __future__ import annotations

import argparse
import math
import re
import shutil
import subprocess
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from physical_layout import oblique_overlap
from paper_source_scope import active_sources, strip_comments
from tex_graphics import expand_graphics
try:
    import tex_layout  # 单栏/双栏、栏宽：与 compile_utils.sh、plot_utils.py 共用一份判断
except Exception:  # 旧包里没有 tex_layout.py：按单栏处理，与改前一致
    tex_layout = None


MIN_FINAL_FONT_PT = 8.0
# 上下标（数学公式里紧贴主体字母、小一号的字）单独设下限，不计入正文字号的 10% 分位。
# ⛔ 取 0.7 × 8pt：matplotlib mathtext 与 LaTeX \scriptstyle 的上下标都是主字号的 0.7 倍，主字号达标
#   上下标就达标。曾定 6pt，真实工作区回归里按规范画的图（主字号 8.25~8.5pt）上下标 5.8~5.95pt 全被判不过。
SCRIPT_SIZE_RATIO = 0.7
MIN_SCRIPT_FONT_PT = round(SCRIPT_SIZE_RATIO * MIN_FINAL_FONT_PT, 2)
# 论文还没编译、也认不出模板时的默认版心宽：A4、左右页边 2.5cm 的 6.30in。
# 与 plot_utils.py 的 _LATEX_TEXTWIDTH_IN 保持一致。
TEXTWIDTH_IN = 6.30
TEXTHEIGHT_IN = 9.7
# 各比赛模板的实测版心（宽, 高，英寸）：2026-10-08 把 skills/comp-paper-*/templates 下每个 .cls
# 配最小文档用 xelatex 逐个编译量出。旧代码一律按 6.5in：国赛（6.30）图步通过、编译后复检掉到 7.8pt；
# 只改成 6.30 又会让研赛（6.50）的图多放大 3%、无谓撞上遮挡检查（真实工作区回归实测）。
# 取值顺序：main.log 实测 → paper/main.tex 的文档类 / 工作区 CLAUDE.md 里引擎写的“LaTeX 模板: xxx” 查表 → 默认。
# ⛔ 与 plot_utils.py 的 _TEMPLATE_TEXT_AREA_IN 必须一致；新增模板要先实测再加进两张表（有测试核对）。
TEMPLATE_TEXT_AREA_IN = {
    "cumcmthesis": (6.299, 9.724),        # 国赛、华中杯、五一杯
    "gmcmthesis": (6.496, 9.528),         # 华为杯（研赛）
    "mcmthesis": (6.268, 9.693),          # 美赛及英文赛道
    "apmcmthesis": (5.764, 9.693),        # 亚太杯
    "MathorCupmodeling": (6.299, 9.724),  # MathorCup、亚太杯中文
    "yrdmcm": (6.299, 9.693),             # 长三角
    "neepumcm": (6.299, 9.724),           # 电工杯
    "nemcmthesis": (6.299, 9.724),        # 东三省
    "JXUSTmodeling": (6.167, 9.724),      # 华数杯
    "nmmcm": (6.299, 9.693),              # 数维杯
    # 投稿格式（skills/paper-write/templates/<格式>/，2026-10-10 用 pdflatex 逐个实测）
    "IEEEtran": (7.140, 9.298),           # IEEE 会议、期刊（双栏，栏宽 3.487in；期刊版心高 9.631）
    "llncs": (4.803, 7.598),              # Springer LNCS 等会议录
    "elsarticle": (5.396, 7.590),         # Elsevier 投稿版 preprint,12pt
}
# 用通用 ctexart 类、靠 geometry 页边距定版面的内置模板，类名分不出来，按工作流类型
# （CLAUDE.md 参数区的“- template: comp_xxx”）查；没列的 ctexart 模板（templates/default）就是默认值。
WORKFLOW_TEXT_AREA_IN = {
    "comp_stats": (5.772, 9.693),         # 统计建模大赛：A4、左右页边 3.17cm、上下 2.54cm
}
DOCUMENTCLASS_RE = re.compile(r"\\documentclass\s*(?:\[[^\]]*\])?\s*\{\s*([A-Za-z][\w-]*)\s*\}")
CLAUDE_TEMPLATE_RE = re.compile(r"LaTeX\s*模板\s*[:：]\s*`?([A-Za-z][\w-]*)")
CLAUDE_WORKFLOW_RE = re.compile(r"(?m)^-\s*template:\s*([\w-]+)\s*$")
# 出图脚本声明的插图宽度上限，与 plot_utils.py / fig_include_size.py 一致。
MAX_DECLARED_WIDTH = 0.98
DECLARED_WIDTH_RE = re.compile(r"mh-width-fraction\s*=\s*([0-9]*\.?[0-9]+)")
AUTOFIX_PREFIX = "mh-autofix:"
HEIGHT_CAP = 0.80
MIN_TEXT_CONTRAST = 4.5
MIN_LARGE_TEXT_CONTRAST = 3.0
PAGE_BOUNDS_TOLERANCE_PT = 1.5
MAX_INTERNAL_BLANK_BAND_RATIO = 0.25
INCLUDE_RE = re.compile(r"\\includegraphics\*?\s*(?:\[([^]]*)\])?\s*\{([^{}]+)\}", re.I)
# 流程、架构、路线类逻辑图：双栏论文里放通栏 figure*（与 fig_include_size.py 的 _LOGIC_PREFIXES 一致）
LOGIC_FIGURE_PREFIXES = ("fig_arch", "fig_roadmap", "fig_flow", "fig_pipeline", "fig_framework")
_FLOAT_ENV_RE = re.compile(r"\\(begin|end)\s*\{(figure\*?|table\*?|wrapfigure|minipage|subfigure|subfloat)\}")
_NESTED_ENVS = ("minipage", "subfigure", "subfloat")
TEX_DIM_RE = re.compile(r"\*\s*\\(textwidth|textheight)=([0-9.]+)pt", re.I)

for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass


def _weighted_percentile(items: list[tuple[float, int]], q: float) -> float | None:
    values = sorted((value, max(1, weight)) for value, weight in items if value > 0 and weight > 0)
    if not values:
        return None
    target = max(1, math.ceil(sum(weight for _, weight in values) * q))
    seen = 0
    for value, weight in values:
        seen += weight
        if seen >= target:
            return value
    return values[-1][0]


def _span_box(span: dict, direction=(1.0, 0.0)) -> tuple:
    """Correct inflated Type3 font metrics without changing PDF/global state.

    Some CJK Type3 fonts report a 2.856-em height for a 1-em glyph. Those
    boxes overlap separate lines and even extend outside an intact page.
    Normalize only these anomalous metrics, retaining the advance extent.
    """
    box = tuple(span.get('bbox', (0, 0, 0, 0)))
    try:
        size = float(span['size'])
        a, d = float(span['ascender']), float(span['descender'])
        ox, oy = span['origin']
        ux, uy = direction
        if not (size > 0 and a > 0 > d and a - d > 1.65):
            return box
        vx, vy = -uy, ux
        advance = [(x - ox) * ux + (y - oy) * uy
                   for x in (box[0], box[2]) for y in (box[1], box[3])]
        top, bottom = -size * a / (a - d), -size * d / (a - d)
        points = [(ox + u * ux + v * vx, oy + u * uy + v * vy)
                  for u in (min(advance), max(advance)) for v in (top, bottom)]
        return (min(p[0] for p in points), min(p[1] for p in points),
                max(p[0] for p in points), max(p[1] for p in points))
    except (KeyError, TypeError, ValueError, ZeroDivisionError):
        return box


def _line_box(line: dict) -> tuple:
    boxes = [_span_box(s, line.get('dir', (1, 0))) for s in line.get('spans', [])
             if str(s.get('text', '')).strip()]
    if not boxes:
        return tuple(line.get('bbox', (0, 0, 0, 0)))
    return (min(b[0] for b in boxes), min(b[1] for b in boxes),
            max(b[2] for b in boxes), max(b[3] for b in boxes))


def _pdf_dependency(name: str):
    # Missing modules/DLLs are an environment problem, not a defective figure.
    import importlib
    try:
        return importlib.import_module(name)
    except (ImportError, OSError) as exc:
        raise RuntimeError(f"[CHECK_UNAVAILABLE] 图表检查依赖 {name} 无法加载：{type(exc).__name__}") from exc


def _read_error(message: str, exc: Exception) -> RuntimeError:
    prefix = "[CHECK_UNAVAILABLE] " if isinstance(exc, PermissionError) else ""
    return RuntimeError(f"{prefix}{message}：{exc}")


def _mark_scripts(spans: list[dict]) -> None:
    """Tag math sub/superscripts with the index of the glyph they belong to.

    A script is a span set at least 1.25x smaller than a neighbouring "base"
    span, starting right where the base ends (or right after another script of
    the same base) and shifted up or down from the base line — e.g. ``y`` +
    ``t+3`` + ``ij`` in ``$y_{ij}^{t+3}$``.  Standalone small labels (tick
    labels, notes) have no such base and are never treated as scripts.
    """
    for span in spans:
        span["base"] = None
    for index, span in enumerate(spans):
        best = None
        for other_index, other in enumerate(spans):
            if other_index == index or other["size"] < 1.25 * span["size"]:
                continue
            gap = span["bbox"][0] - other["bbox"][2]
            shift = abs(span["origin"][1] - other["origin"][1])
            if -1.0 <= gap <= 2.0 and shift >= 0.1 * other["size"]:
                if best is None or abs(gap) < best[0]:
                    best = (abs(gap), other_index)
        if best is not None:
            span["base"] = best[1]
    # "+3" after "t": same base line, contiguous with an already tagged script.
    changed = True
    while changed:
        changed = False
        for span in spans:
            if span["base"] is not None:
                continue
            for other in spans:
                if (other["base"] is not None and abs(other["size"] - span["size"]) < 0.3
                        and abs(other["origin"][1] - span["origin"][1]) < 0.5
                        and -0.8 <= span["bbox"][0] - other["bbox"][2] <= 0.8):
                    span["base"] = other["base"]
                    changed = True
                    break


_SOURCE_ANALYSIS_CACHE: dict[tuple[str, int, int], tuple] = {}


def _source_metrics(path: Path) -> tuple[float, float, float | None, list[str]]:
    """(画布宽 pt, 画布高 pt, 正文字号 10% 分位, 高重叠文字)；上下标不计入字号分位。"""
    return _source_analysis(path)[:4]


def _source_script_min_font(path: Path) -> float | None:
    """上下标（如 y_{ij}^{t+3} 的 ij、t+3）的最小字号；没有上下标时为 None。"""
    return _source_analysis(path)[4]


def _source_analysis(path: Path) -> tuple[float, float, float | None, list[str], float | None]:
    try:
        stat = path.stat()
        cache_key = (str(path.resolve()), stat.st_mtime_ns, stat.st_size)
    except OSError:
        cache_key = None
    if cache_key is not None and cache_key in _SOURCE_ANALYSIS_CACHE:
        return _SOURCE_ANALYSIS_CACHE[cache_key]
    result = _source_analysis_uncached(path)
    if cache_key is not None:
        if len(_SOURCE_ANALYSIS_CACHE) > 256:
            _SOURCE_ANALYSIS_CACHE.clear()
        _SOURCE_ANALYSIS_CACHE[cache_key] = result
    return result


def _axis_conflicts(page, spans):
    """Only infer a secondary scale with positive vector evidence. Never classify a bar by shape alone."""
    drawings = page.get_drawings()
    if len(drawings) > 200000:
        return []
    rects, edges = [], {}
    for d in drawings:
        r = d["rect"]
        items = d.get("items", ())
        if len(items) != 1:
            continue
        if (items[0][0] == "re" and d.get("fill") and r.height >= 38 and
                r.width >= 3 and r.width < page.rect.width*.98):
            rects.append(r)
        if items[0][0] == "l" and r.width < .2 and r.height > 37:
            key = tuple(round(t, 1) for t in (r.x0, r.y0, r.y1))
            edges[key] = edges.get(key, 0) + 1
    def spine(r):
        return edges.get(tuple(round(t, 1) for t in (r.x1, r.y0, r.y1)), 0)
    panels = [r for r in rects if r.width > 30 and spine(r)]
    if not panels:
        return []
    findings = []
    for r in rects:
        is_bar = (r.width < min(25, r.height*.21) and any(
            abs(r.y0-a.y0) < 3 and abs(r.y1-a.y1) < 3 and 0 <= r.x0-a.x1 < 55 for a in panels))
        if not is_bar and spine(r) < 2:
            continue
        for right in panels:
            if right.x0 <= r.x1 or right.x0-r.x1 > 95 or min(r.y1, right.y1)-max(r.y0, right.y0) < 25:
                continue
            for s in spans:
                x, y, end, bot = s["bbox"]
                if (abs(s["strip"][2][1]) > .999 and bot-y > 1.5*s["size"]
                        and r.y0-1 < (bot+y)/2 < r.y1+1 and right.y0 < (bot+y)/2 < right.y1
                        and x > r.x1 and end > right.x0+1 and x < right.x0+min(25, right.width*.25)):
                    kind = "色条" if is_bar else "双轴"
                    findings.append(f"第 {page.number+1} 页：{kind}标签「{s['text'][:35]}」侵入右侧面板")
                    if len(findings) >= 3:
                        return findings
    return list(dict.fromkeys(findings))


def _strip(span, direction, fitz):
    x, y = span.get("origin", (0, 0))
    size = float(span["size"])
    # Recover advance in the string's own frame, not along the page x axis.
    quad = fitz.recover_quad(direction, span)
    return x, y, direction, abs(quad.ur - quad.ul), -.77 * size, .18 * size


def _source_analysis_uncached(path: Path) -> tuple[float, float, float | None, list[str], float | None]:
    try:
        fitz = _pdf_dependency('fitz')

        doc = fitz.open(str(path))
        if doc.page_count < 1:
            raise RuntimeError("PDF 没有页面")
        widths: list[float] = []
        heights: list[float] = []
        weighted: list[tuple[float, int]] = []
        script_sizes: list[float] = []
        page_lines: list[tuple[int, list[dict]]] = []
        axis_issues = []
        try:
            for page_index, page in enumerate(doc):
                widths.append(float(page.rect.width))
                heights.append(float(page.rect.height))
                spans: list[dict] = []
                for block_index, block in enumerate(page.get_text("dict").get("blocks", [])):
                    if block.get("type") != 0:
                        continue
                    for line_index, line in enumerate(block.get("lines", [])):
                        for span in line.get("spans", []):
                            payload = str(span.get("text", "")).strip()
                            size = float(span.get("size", 0) or 0)
                            if not payload or size <= 0:
                                continue
                            spans.append({
                                "text": payload, "size": size, "line": (block_index, line_index),
                                "bbox": _span_box(span, line.get("dir", (1, 0))),
                                "strip": _strip(span, line.get("dir", (1, 0)), fitz),
                                "origin": tuple(span.get("origin", (0.0, 0.0))),
                            })
                _mark_scripts(spans)
                axis_issues.extend(_axis_conflicts(page, spans))
                lines: dict[tuple[int, int], dict] = {}
                for span_index, span in enumerate(spans):
                    if span["base"] is None:
                        weighted.append((span["size"], len(span["text"])))
                    else:
                        script_sizes.append(span["size"])
                    entry = lines.setdefault(span["line"], {"boxes": [], "text": "", "ids": set(), "bases": set(), "all_script": True})
                    entry["boxes"].append(span["bbox"])
                    entry.setdefault("strips", []).append(span["strip"])
                    entry["text"] += span["text"]
                    entry["ids"].add(span_index)
                    if span["base"] is None:
                        entry["all_script"] = False
                    else:
                        entry["bases"].add(span["base"])
                kept = []
                for entry in lines.values():
                    boxes = entry["boxes"]
                    bbox = (min(b[0] for b in boxes), min(b[1] for b in boxes),
                            max(b[2] for b in boxes), max(b[3] for b in boxes))
                    if len(re.sub(r"\s", "", entry["text"])) >= 2 and bbox[2] > bbox[0] and bbox[3] > bbox[1]:
                        kept.append({**entry, "bbox": bbox, "text": entry["text"][:40]})
                page_lines.append((page_index + 1, kept))
        finally:
            doc.close()
    except Exception as exc:
        raise _read_error("无法解析图 PDF", exc) from exc

    def same_formula(a: dict, b: dict) -> bool:
        # A subscript line overlapping its own base/superscript line is how
        # TeX stacks y_{ij}^{t+3}; it is not two labels colliding.
        if a["all_script"] and a["bases"] and a["bases"] <= (b["ids"] | b["bases"]):
            return True
        if b["all_script"] and b["bases"] and b["bases"] <= (a["ids"] | a["bases"]):
            return True
        return False

    clashes: list[str] = axis_issues[:5]
    for page_number, lines in page_lines:
        for index, line_a in enumerate(lines):
            a, ta = line_a["bbox"], line_a["text"]
            for line_b in lines[index + 1:]:
                b, tb = line_b["bbox"], line_b["text"]
                iw = min(a[2], b[2]) - max(a[0], b[0])
                ih = min(a[3], b[3]) - max(a[1], b[1])
                if iw <= 0.5 or ih <= 0.5:
                    continue
                strips = line_a["strips"] + line_b["strips"]
                oblique = any(.001 < abs(s[2][1]) < .999 for s in strips)
                if oblique and not any(oblique_overlap(sa, sb, .5) for sa in line_a["strips"]
                                       for sb in line_b["strips"]):
                    continue
                area = iw * ih
                smaller = min((a[2] - a[0]) * (a[3] - a[1]), (b[2] - b[0]) * (b[3] - b[1]))
                if smaller > 0 and (oblique or area / smaller >= 0.35) and not same_formula(line_a, line_b):
                    clashes.append(f"第 {page_number} 页：“{ta}” × “{tb}”")
                    if len(clashes) >= 5:
                        break
            if len(clashes) >= 5:
                break
        if len(clashes) >= 5:
            break
    # A multi-page source is unusual for one figure, but inspecting only page 1
    # lets later pages bypass font/overlap checks.  Use the largest page as a
    # conservative placement canvas and aggregate text from every page.
    return (max(widths), max(heights), _weighted_percentile(weighted, 0.10), clashes,
            min(script_sizes) if script_sizes else None)


def _figure_metadata(path: Path) -> tuple[float | None, list[str]]:
    """Read plot_utils' placement declaration and save-time autofix notes.

    ``set_paper_placement(fig, 0.95)`` writes ``mh-width-fraction=0.950`` into
    the PDF Keywords; automatic truncation/wrapping and "drawn nothing" notes go
    to Subject as ``mh-autofix: …``.  Missing/unreadable metadata is not an error.
    """
    try:
        import fitz
        with fitz.open(str(path)) as document:
            meta = document.metadata or {}
    except Exception:
        return None, []
    declared = None
    match = DECLARED_WIDTH_RE.search(str(meta.get("keywords") or ""))
    if match:
        try:
            value = float(match.group(1))
            if 0.2 <= value <= 1.0:
                declared = min(value, MAX_DECLARED_WIDTH)
        except ValueError:
            pass
    notes: list[str] = []
    subject = str(meta.get("subject") or "")
    if AUTOFIX_PREFIX in subject:
        tail = subject.split(AUTOFIX_PREFIX, 1)[1]
        notes = [item.strip() for item in tail.split(" | ") if item.strip()][:6]
    return declared, notes


def _srgb_luminance(rgb: tuple[float, float, float]) -> float:
    def convert(value: float) -> float:
        value = max(0.0, min(1.0, value))
        return value / 12.92 if value <= 0.03928 else ((value + 0.055) / 1.055) ** 2.4

    red, green, blue = (convert(value) for value in rgb)
    return 0.2126 * red + 0.7152 * green + 0.0722 * blue


def _contrast_ratio(foreground: tuple[float, float, float], background: tuple[float, float, float]) -> float:
    a, b = sorted((_srgb_luminance(foreground), _srgb_luminance(background)), reverse=True)
    return (a + 0.05) / (b + 0.05)


def _int_rgb(value: int) -> tuple[float, float, float]:
    return (((value >> 16) & 255) / 255.0, ((value >> 8) & 255) / 255.0, (value & 255) / 255.0)


def _rect_overlap_ratio(inner, outer) -> float:
    iw = min(inner.x1, outer.x1) - max(inner.x0, outer.x0)
    ih = min(inner.y1, outer.y1) - max(inner.y0, outer.y0)
    if iw <= 0 or ih <= 0:
        return 0.0
    area = max((inner.x1 - inner.x0) * (inner.y1 - inner.y0), 1e-6)
    return (iw * ih) / area


def _source_contrast_issues(path: Path, diagnostics: list[str] | None = None) -> list[str]:
    """Return obvious text/background contrast failures from the rendered PDF.

    Read the composited pixels, not path bounding rectangles: an irregular
    polygon's bounding box is not its fill, and opacity, paint order and raster
    heatmaps all change the real background. Only a dominant local background
    yields a hard verdict; complex backgrounds need visual review.
    """
    try:
        fitz = _pdf_dependency('fitz')
        np = _pdf_dependency('numpy')

        document = fitz.open(str(path))
    except Exception as exc:
        raise _read_error("无法读取图中文字颜色", exc) from exc

    issues: list[str] = []
    try:
        for page_number, page in enumerate(document, 1):
            # Bounded memory, once per page, including alpha-composited images.
            scale = min(2.5, math.sqrt(4_000_000 / max(1, page.rect.get_area())))
            pix = page.get_pixmap(matrix=fitz.Matrix(scale, scale), colorspace=fitz.csRGB, alpha=False)
            pixels = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width, 3)
            spans: list[dict] = []
            for block in page.get_text("dict").get("blocks", []):
                if block.get("type") != 0:
                    continue
                for line in block.get("lines", []):
                    spans.extend(dict(s, bbox=_span_box(s, line.get('dir', (1, 0))))
                                 for s in line.get("spans", []))

            for span in spans:
                text = str(span.get("text", "")).strip()
                size = float(span.get("size", 0) or 0)
                bbox_values = span.get("bbox")
                if not text or size <= 0 or not bbox_values:
                    continue
                box = fitz.Rect(bbox_values)
                x0, y0 = max(0, math.floor(box.x0 * scale - pix.x)), max(0, math.floor(box.y0 * scale - pix.y))
                x1, y1 = min(pix.width, math.ceil(box.x1 * scale - pix.x)), min(pix.height, math.ceil(box.y1 * scale - pix.y))
                if x1 <= x0 or y1 <= y0:
                    continue  # outside-page text is handled by the boundary check
                sample = pixels[y0:y1, x0:x1].reshape(-1, 3)
                if not len(sample):
                    continue
                quantized = sample.astype(np.int32) // 16
                keys = quantized[:, 0] * 256 + quantized[:, 1] * 16 + quantized[:, 2]
                counts = np.bincount(keys, minlength=4096)
                dominant = int(counts.argmax())
                if counts[dominant] / len(sample) < 0.55:
                    if diagnostics is not None and len(diagnostics) < 8:
                        diagnostics.append(f'第 {page_number} 页“{text[:24]}”背景复杂，对比度需视觉复核')
                    continue
                background = tuple(np.median(sample[keys == dominant], axis=0) / 255.0)
                foreground = _int_rgb(int(span.get("color", 0) or 0))
                ratio = _contrast_ratio(foreground, background)
                # Source-space 14pt may be shrunk to 6pt in the paper; do not
                # relax contrast merely because the source canvas is large.
                required = MIN_TEXT_CONTRAST
                if ratio + 1e-6 < required:
                    clean = re.sub(r"\s+", " ", text)[:32]
                    issues.append(
                        f"第 {page_number} 页“{clean}”文字对比度仅 {ratio:.2f}:1（要求 ≥{required:.1f}:1）"
                    )
                    if len(issues) >= 8:
                        return issues
    finally:
        document.close()
    return issues


def _source_boundary_issues(path: Path, tolerance: float = PAGE_BOUNDS_TOLERANCE_PT) -> list[str]:
    """Return text that is materially clipped by the PDF page boundary.

    A small tolerance is intentional: font bounding boxes can extend roughly
    one point beyond a tight Matplotlib media box even when every glyph remains
    visible.  Larger excursions usually mean a ylabel, panel title or callout
    was exported outside the canvas and will be clipped in the paper.
    """
    try:
        fitz = _pdf_dependency('fitz')

        document = fitz.open(str(path))
    except Exception as exc:
        raise _read_error("无法读取图中文字边界", exc) from exc

    issues: list[str] = []
    try:
        for page_number, page in enumerate(document, 1):
            bounds = page.rect
            for block in page.get_text("dict").get("blocks", []):
                if block.get("type") != 0:
                    continue
                for line in block.get("lines", []):
                    text = "".join(str(span.get("text", "")) for span in line.get("spans", [])).strip()
                    bbox = _line_box(line)
                    if not text or not bbox or len(bbox) != 4:
                        continue
                    box = fitz.Rect(bbox)
                    overflow = max(
                        float(bounds.x0 - box.x0), float(bounds.y0 - box.y0),
                        float(box.x1 - bounds.x1), float(box.y1 - bounds.y1),
                    )
                    if overflow > tolerance:
                        clean = re.sub(r"\s+", " ", text)[:36]
                        issues.append(
                            f"第 {page_number} 页“{clean}”超出页面边界 {overflow:.1f} pt"
                        )
                        if len(issues) >= 8:
                            return issues
    finally:
        document.close()
    return issues


def _source_layout_issues(path: Path) -> list[str]:
    """Detect a large blank band *inside* the occupied figure region.

    This is aimed at a specific export failure: one annotation remains near the
    top while the actual chart is squeezed into the bottom half, yielding a
    mostly blank page.  Ordinary outer margins are ignored, as are small gaps
    between a title, legend and axes.  The check is raster based so it evaluates
    the PDF users actually see rather than the pre-layout Matplotlib objects.
    """
    try:
        fitz = _pdf_dependency('fitz')
        np = _pdf_dependency('numpy')

        document = fitz.open(str(path))
    except Exception as exc:
        raise _read_error("无法读取图页面布局", exc) from exc

    issues: list[str] = []
    try:
        for page_number, page in enumerate(document, 1):
            pix = page.get_pixmap(matrix=fitz.Matrix(1.25, 1.25), colorspace=fitz.csGRAY, alpha=False)
            pixels = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width)
            # Ignore near-white anti-aliasing.  A row counts as occupied only
            # when more than a couple of isolated pixels carry visible ink.
            occupied = (pixels < 245).mean(axis=1) >= 0.0025
            indices = np.flatnonzero(occupied)
            if indices.size < 12:
                continue
            first, last = int(indices[0]), int(indices[-1])
            if last - first < max(30, int(pix.height * 0.25)):
                continue

            # Close tiny inter-line holes so a line-height gap is never mistaken
            # for a structural blank band.
            segment = occupied[first:last + 1].copy()
            start = None
            for index, value in enumerate(segment):
                if not value and start is None:
                    start = index
                if value and start is not None:
                    if index - start <= 3:
                        segment[start:index] = True
                    start = None

            best_start = best_end = 0
            run_start = None
            for index, value in enumerate(segment):
                if not value and run_start is None:
                    run_start = index
                if value and run_start is not None:
                    if index - run_start > best_end - best_start:
                        best_start, best_end = run_start, index
                    run_start = None
            if run_start is not None and len(segment) - run_start > best_end - best_start:
                best_start, best_end = run_start, len(segment)

            gap = best_end - best_start
            if gap / max(pix.height, 1) <= MAX_INTERNAL_BLANK_BAND_RATIO:
                continue
            # There must be real content on both sides.  This excludes an outer
            # margin that survived because of one anti-aliased speck.
            above = int(segment[:best_start].sum())
            below = int(segment[best_end:].sum())
            if above < 5 or below < 5:
                continue
            issues.append(
                f"第 {page_number} 页内容区内部存在约 {gap / pix.height:.0%} 页高的连续空白带，"
                "疑似游离标注把主体图形挤开"
            )
            if len(issues) >= 4:
                return issues
    finally:
        document.close()
    return issues


def _native_unembedded(path: Path) -> list[str] | None:
    """Inspect font programs with the bundled PDF library, without a CLI.

    Type3 fonts embed glyph streams in CharProcs, not FontFile; treating the
    empty extract_font result as an unembedded font would reject valid plots.
    None means inspection was unavailable, never that the file passed.
    """
    try:
        import fitz
        with fitz.open(path) as document:
            if document.needs_pass or not document.is_pdf or len(document) == 0:
                return None
            bad: set[str] = set()
            seen: set[int] = set()
            for page_index in range(len(document)):
                # full=True includes fonts referenced by nested Form XObjects.
                for font in document.get_page_fonts(page_index, full=True):
                    xref, _ext, kind, name = font[:4]
                    if not xref:
                        return None
                    if xref in seen:
                        continue
                    seen.add(xref)
                    if kind == "Type3":
                        value_type, value = document.xref_get_key(xref, "CharProcs")
                        if value_type == "xref":
                            value = document.xref_object(int(value.split()[0]))
                        elif value_type != "dict":
                            bad.add(name or f"font-{xref}")
                            continue
                        glyphs = re.findall(r"(\d+)\s+\d+\s+R\b", value)
                        embedded = bool(glyphs) and all(document.xref_is_stream(int(ref)) for ref in glyphs)
                    else:
                        embedded = bool(document.extract_font(xref)[3])
                    if not embedded:
                        bad.add(name or f"font-{xref}")
            return sorted(bad)
    except Exception:
        # Bad/encrypted PDFs are also rejected by the page/geometry checks.
        # Do not convert an unsupported parser object into a quality verdict.
        return None


def _pdffonts_unembedded(path: Path) -> list[str] | None:
    # Prefer the shipped in-process library. A broken external installation
    # must not cost 30 seconds PER figure before the fallback is attempted.
    native = _native_unembedded(path)
    if native is not None:
        return native
    executable = shutil.which("pdffonts")
    if not executable:
        return None
    try:
        result = subprocess.run(
            [executable, str(path)], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            text=True, encoding="utf-8", errors="replace", timeout=30, check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    if result.returncode != 0:
        return None
    lines = result.stdout.splitlines()
    if len(lines) < 2 or not all(token in lines[0].lower().split() for token in ("name", "emb", "sub", "uni")):
        return None
    bad: list[str] = []
    for line in lines[2:]:
        if not line.strip():
            continue
        match = re.search(r"^(.+?)\s{2,}.+?\s{2,}.+?\s{2,}(yes|no)\s+(yes|no)\s+(yes|no)\s+\d+\s+\d+\s*$", line, re.I)
        if not match:
            return None
        if match.group(2).lower() != "yes":
            bad.append(match.group(1).strip())
    return bad


def _default_width(aspect: float) -> float:
    if aspect <= 0.80:
        return 0.90
    if aspect <= 1.20:
        return 0.80
    if aspect <= 1.60:
        return 0.60
    return 0.46


def _include_key(raw_path: str) -> str:
    parts = [part for part in raw_path.replace("\\", "/").split("/") if part not in ("", ".")]
    lowered = [part.casefold() for part in parts]
    if "figures" in lowered:
        index = len(lowered) - 1 - lowered[::-1].index("figures")
        parts = parts[index + 1:]
    while parts and parts[0] == "..":
        parts.pop(0)
    return "/".join(parts).casefold()


def _include_width_entries(paper_dir: Path | None, fig_dir: Path | None = None) -> dict[str, list[tuple[float, float, str]]]:
    """Map figure key -> [(width coef, height coef, where the width came from)].

    With a compiled paper (paper/main.tex) the paper's own \\includegraphics are
    authoritative.  Before the paper exists, use figures/latex_includes.tex — the
    widths the writing step must copy verbatim — instead of guessing from the
    aspect ratio, so the figure step checks the same width the paper will use.
    """
    result: dict[str, list[tuple[float, float, str]]] = {}
    has_paper = paper_dir is not None and paper_dir.is_dir()
    has_main = has_paper and (paper_dir / "main.tex").is_file()
    sources: list[tuple[Path, str]] = [(s, "论文源码") for s in active_sources(paper_dir)] if has_paper else []
    area_width, area_height = _paper_text_area_inches(paper_dir)
    layout = _paper_layout(paper_dir)
    colfrac = _column_fraction(layout, area_width)

    def dimension(options: str, key: str, multiplier=lambda unit: 1.0) -> float:
        match = re.search(r"(?:^|,)\s*" + key + r"\s*=\s*([^,]+)", options)
        if not match:
            return math.inf  # no cap; TeX keeps the source's native dimension
        value = match.group(1).strip()
        target = area_width if key == "width" else area_height
        relative = re.fullmatch(r"([0-9]*\.?[0-9]+)?\s*\\(textwidth|textheight|linewidth|columnwidth)", value)
        if relative:
            coefficient = float(relative.group(1) or 1)
            if relative.group(2) == "textheight":
                return coefficient if target == area_height else coefficient * area_height / target
            scale = multiplier(relative.group(2))
            if math.isnan(scale):
                return math.nan
            return coefficient * area_width * scale / target
        absolute = re.fullmatch(r"([0-9]*\.?[0-9]+)\s*(in|cm|mm|pt|bp)", value)
        if absolute:
            inches = float(absolute.group(1)) * {"in": 1, "cm": 1/2.54, "mm": 1/25.4, "pt": 1/72.27, "bp": 1/72}[absolute.group(2)]
            return inches / target
        # linewidth in a nested minipage, custom macros, etc. need rendered
        # evidence; guessing the full page width can both hide and invent errors.
        return math.nan
    if not has_main:
        candidates = []
        if has_paper:
            candidates.append(paper_dir.parent / "figures" / "latex_includes.tex")
        if fig_dir is not None:
            candidates.append(fig_dir / "latex_includes.tex")
        seen = {str(s.resolve()).casefold() for s, _ in sources if s.exists()}
        for candidate in candidates:
            if candidate.is_file() and str(candidate.resolve()).casefold() not in seen:
                sources.append((candidate, "latex_includes.tex 登记"))
                break
    definitions = "\n".join(strip_comments(f.read_text(encoding="utf-8", errors="ignore"))
                         for f,_ in sources if f.is_file())
    for source, origin in sources:
        if not source.is_file():
            continue
        text = strip_comments(source.read_text(encoding="utf-8", errors="ignore"))
        text = expand_graphics(text, definitions)
        registered = origin.startswith("latex_includes")
        for include in INCLUDE_RE.finditer(text):
            options, raw_path = include.group(1), include.group(2)
            if any(character in raw_path for character in ("\\", "#", "$")):
                result.setdefault("__dynamic__", []).append((math.nan, math.nan, origin))
                continue
            if Path(raw_path).suffix.casefold() not in ("", ".pdf"):
                continue
            if not Path(raw_path).suffix:
                raw_path += ".pdf"
            context = _float_context(text, include.start())
            logic = _is_logic_figure(raw_path)
            scales: list[float] = []

            def multiplier(unit: str) -> float:
                scale = _width_multiplier(unit, context, layout, colfrac, registered, logic)
                scales.append(scale)
                return scale

            width = dimension(options or "", "width", multiplier)
            height = dimension(options or "", "height", multiplier)
            where = origin
            if any(math.isfinite(s) and abs(s - 1.0) > 1e-9 for s in scales):
                where = f"{origin}；双栏栏内图，按栏宽≈{colfrac:.2f}×版心"
            if re.search(r"\b(?:scale|angle|trim|viewport)\s*=", options or ""):
                width = math.nan  # transformations require final-placement evidence
            key = _include_key(raw_path)
            if key:
                result.setdefault(key, []).append((width, height, where))
    return result


def _include_widths(paper_dir: Path | None, fig_dir: Path | None = None) -> dict[str, list[tuple[float, float]]]:
    """Map figure key -> [(width coef, height coef)]; see _include_width_entries."""
    return {key: [(width, height) for width, height, _origin in entries]
            for key, entries in _include_width_entries(paper_dir, fig_dir).items()}


def _paper_layout(paper_dir: Path | None) -> dict:
    """单栏/双栏与栏宽（tex_layout.paper_layout）；取不到按单栏。"""
    if tex_layout is None or paper_dir is None:
        return {"twocolumn": False, "protected": False, "columnwidth_in": None}
    try:
        return tex_layout.paper_layout(paper_dir)
    except Exception:
        return {"twocolumn": False, "protected": False, "columnwidth_in": None}


def _column_fraction(layout: dict, textwidth_in: float) -> float:
    if tex_layout is None or not layout.get("twocolumn"):
        return 1.0
    try:
        return tex_layout.column_fraction(layout, textwidth_in)
    except Exception:
        return 1.0


def _float_context(text: str, position: int) -> str | None:
    """position 处最里层还没关上的 figure / figure* / table / table* / wrapfigure / minipage / subfigure / subfloat。"""
    stack: list[str] = []
    for match in _FLOAT_ENV_RE.finditer(text, 0, position):
        kind, env = match.group(1), match.group(2)
        if kind == "begin":
            stack.append(env)
        elif env in stack:
            while stack and stack.pop() != env:
                pass
    return stack[-1] if stack else None


def _is_logic_figure(name: str) -> bool:
    return Path(name).name.casefold().startswith(LOGIC_FIGURE_PREFIXES)


def _width_multiplier(unit: str, context: str | None, layout: dict, colfrac: float,
                      registered: bool, logic: bool) -> float:
    """``X\\unit`` 的 X 再乘多少才是"版心宽的几倍"。

    单栏：都按版心宽（minipage/subfigure 里的 \\linewidth 是小框宽，静态算不出，返回 nan）。
    双栏：栏内浮动体按栏宽，通栏 figure*/table* 按版心宽；latex_includes.tex 里还没放进论文的登记图，
    逻辑图按通栏、其余按栏内。\\textwidth 写在栏内浮动体里：内置模板的保护段会按栏宽排；
    用户自带模板不会（那就是冲进另一栏，出栏另有检查），按它真实印出来的版心宽算。
    """
    nested = context in _NESTED_ENVS
    if not layout.get("twocolumn"):
        return math.nan if (nested and unit in ("linewidth", "columnwidth")) else 1.0
    if registered and not nested:
        context = "figure*" if logic else "figure"
    if context in ("figure*", "table*"):
        return colfrac if unit == "columnwidth" else 1.0
    if nested:
        return math.nan if unit in ("linewidth", "columnwidth") else 1.0
    if unit in ("linewidth", "columnwidth"):
        return colfrac
    if context in ("figure", "table", "wrapfigure") and layout.get("protected"):
        return colfrac
    return 1.0


def _short_of(value: float, limit: float) -> str:
    """不到下限的数值：一位小数会四舍五入到下限（5.96→“6.0”）时改为向下保留两位，免得报“仅 6.0 pt（下限 6 pt）”。"""
    text = f"{value:.1f}"
    return text if float(text) < limit else f"{math.floor(value * 100) / 100:.2f}"


def _template_text_area(paper_dir: Path | None) -> tuple[float, float, str] | None:
    """按模板查版心：(宽, 高, 依据)；查不到返回 None。

    paper/main.tex 的文档类在 TEMPLATE_TEXT_AREA_IN 里就以它为准；还没有 main.tex（图步在写作步之前）
    或类名分不出版面（通用 ctexart、用户自带类）时，读工作区 CLAUDE.md：先按“- template: comp_xxx”
    查 WORKFLOW_TEXT_AREA_IN，再按引擎写的“LaTeX 模板: xxx”查类名表。
    """
    if paper_dir is None:
        return None
    try:
        source = re.sub(r"(?m)(?<!\\)%.*$", "", (paper_dir / "main.tex").read_text(encoding="utf-8", errors="ignore"))
        match = DOCUMENTCLASS_RE.search(source)
        if match and match.group(1) in TEMPLATE_TEXT_AREA_IN:
            return (*TEMPLATE_TEXT_AREA_IN[match.group(1)], f"{match.group(1)} 模板实测版心")
    except OSError:
        pass
    try:
        notes = (paper_dir.parent / "CLAUDE.md").read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return None
    workflow = CLAUDE_WORKFLOW_RE.search(notes)
    if workflow and workflow.group(1) in WORKFLOW_TEXT_AREA_IN:
        return (*WORKFLOW_TEXT_AREA_IN[workflow.group(1)], f"{workflow.group(1)} 模板实测版心")
    match = CLAUDE_TEMPLATE_RE.search(notes)
    if match and match.group(1) in TEMPLATE_TEXT_AREA_IN:
        return (*TEMPLATE_TEXT_AREA_IN[match.group(1)], f"{match.group(1)} 模板实测版心")
    return None


def _paper_text_area(paper_dir: Path | None) -> tuple[float, float, str]:
    """(版心宽, 版心高, 来源说明)：main.log 实测 → 按模板查表（_template_text_area）→ 默认 A4、页边 2.5cm。

    Geometry writes authoritative ``* \\textwidth=...pt`` and
    ``* \\textheight=...pt`` lines to ``main.log``.  Using the historical
    6.5-inch constant overestimated the final figure size for CUMCM's 25 mm
    margins (about 6.30 inches), allowing sub-8 pt labels to pass.
    """
    width, height = TEXTWIDTH_IN, TEXTHEIGHT_IN
    source = "默认版心：A4、页边 2.5cm；编译后按 main.log 实测复检"
    template = _template_text_area(paper_dir)
    if template is not None:
        width, height, basis = template
        source = f"{basis}；编译后按 main.log 实测复检"
    # 用户上传的 LaTeX 模板：试编译量到的版心（.mh/user_template.json）比查表、默认值都准
    measured_template = tex_layout.user_template_text_area(paper_dir) if tex_layout is not None else None
    if measured_template is not None:
        width, height = measured_template
        source = "用户上传模板的试编译实测版心；编译后按 main.log 实测复检"
    log_path = paper_dir / "main.log" if paper_dir is not None else None
    if log_path is None or not log_path.is_file():
        return width, height, source
    try:
        values = {
            name.casefold(): float(raw) / 72.27
            for name, raw in TEX_DIM_RE.findall(log_path.read_text(encoding="utf-8", errors="ignore"))
        }
    except (OSError, ValueError):
        return width, height, source
    parsed_width = values.get("textwidth")
    parsed_height = values.get("textheight")
    if parsed_width and 2.0 <= parsed_width <= 20.0:
        width, source = parsed_width, "main.log 实测版心"
    if parsed_height and 2.0 <= parsed_height <= 30.0:
        height = parsed_height
    return width, height, source


def _paper_text_area_inches(paper_dir: Path | None) -> tuple[float, float]:
    """(版心宽, 版心高)；取值顺序见 _paper_text_area。"""
    width, height, _source = _paper_text_area(paper_dir)
    return width, height


def _selection_key(value: str | Path) -> str:
    raw = str(value).replace("\\", "/").strip().casefold()
    if raw.startswith("figures/"):
        raw = raw[len("figures/"):]
    return raw


def _preview_color_notes(pdf: Path) -> list[str]:
    """Spot obvious PDF/PNG color loss, not an aesthetic or color-count gate.

    A neutral-only figure is legitimate. Different per-format print profiles
    may also be intentional, so this is diagnostic only and never starts a
    model repair loop. Inspect only a same-stem preview and a tiny RGB render.
    """
    png = pdf.with_suffix('.png')
    if not png.is_file():
        return []
    try:
        import fitz
        from PIL import Image

        def fraction(image):
            image = image.convert('RGB')
            image.thumbnail((256, 256))
            get_pixels = getattr(image, 'get_flattened_data', None)
            pixels = list(get_pixels() if get_pixels else image.getdata())
            return sum(max(p) - min(p) >= 20 for p in pixels) / max(1, len(pixels))

        with fitz.open(pdf) as doc:
            if len(doc) != 1:
                return []
            page = doc[0]
            scale = min(1.0, 256 / max(page.rect.width, page.rect.height))
            pix = page.get_pixmap(matrix=fitz.Matrix(scale, scale), colorspace=fitz.csRGB, alpha=False)
            pdf_fraction = fraction(Image.frombytes('RGB', (pix.width, pix.height), pix.samples))
        with Image.open(png) as preview:
            preview.load()
            if preview.mode in ('RGBA', 'LA') or 'transparency' in preview.info:
                rgba = preview.convert('RGBA')
                background = Image.new('RGBA', rgba.size, 'white')
                preview = Image.alpha_composite(background, rgba)
            png_fraction = fraction(preview)
        if max(pdf_fraction, png_fraction) >= .005 and min(pdf_fraction, png_fraction) <= .0001:
            return ['同名 PDF 与 PNG 存在明显彩色/灰度差异；核对导出色彩空间及预览版本，不要把流程图黑白设置应用到数据图']
    except Exception as exc:
        return [f'无法核对同名 PNG 的颜色一致性（{type(exc).__name__}），需检查预览文件']
    return []


def check_directory(
    fig_dir: Path,
    paper_dir: Path | None = None,
    only: list[str] | None = None,
    referenced_only: bool = False,
) -> tuple[list[str], list[str]]:
    failures: list[str] = []
    warnings: list[str] = []
    font_checks_unavailable: list[str] = []
    includes = _include_width_entries(paper_dir, fig_dir)
    textwidth_in, textheight_in, textwidth_source = _paper_text_area(paper_dir)
    layout = _paper_layout(paper_dir)
    colfrac = _column_fraction(layout, textwidth_in)
    # Keep draft comparisons out of final-paper checks. They can be inspected
    # separately by pointing the checker at a candidate folder.
    paths = sorted(p for p in fig_dir.rglob("*.pdf")
                   if "_variants" not in p.relative_to(fig_dir).parts[:-1])
    if referenced_only and paper_dir is not None and (paper_dir / "main.tex").is_file():
        if "__dynamic__" in includes:
            warnings.append("存在动态图片路径，无法精确选择引用图，保留全图检查范围")
        else:
            paths = [p for p in paths if _include_key(p.relative_to(fig_dir).as_posix()) in includes]
    requested = {_selection_key(item) for item in (only or []) if str(item).strip()}
    if requested:
        selected: list[Path] = []
        matched: set[str] = set()
        for path in paths:
            relative = _selection_key(path.relative_to(fig_dir).as_posix())
            candidates = {relative, _selection_key(path.name), _selection_key(path.stem)}
            hits = requested & candidates
            if hits:
                selected.append(path)
                matched.update(hits)
        missing = sorted(requested - matched)
        failures.extend(f"指定图 PDF 未找到：{item}" for item in missing)
        paths = selected
    for path in paths:
        label = path.relative_to(fig_dir).as_posix()
        warnings.extend(f'{label}：{note}' for note in _preview_color_notes(path))
        try:
            width_pt, height_pt, p10, clashes = _source_metrics(path)
        except RuntimeError as exc:
            failures.append(f"{label}：{exc}")
            continue
        try:
            script_min = _source_script_min_font(path)
        except RuntimeError:
            script_min = None
        declared_width, autofix_notes = _figure_metadata(path)
        warnings.extend(f"{label}：保存时自动修改或图上缺失（请确认没丢信息）：{note}" for note in autofix_notes)
        fonts = _pdffonts_unembedded(path)
        if fonts is None:
            font_checks_unavailable.append(label)
        elif fonts:
            failures.append(f"{label}：存在未嵌入字体 {', '.join(fonts[:4])}")
        if clashes:
            failures.append(f"{label}：检测到高重叠文字块 {clashes[0]}")
        try:
            contrast_notes: list[str] = []
            contrast_issues = _source_contrast_issues(path, diagnostics=contrast_notes)
            warnings.extend(f'{label}：{note}' for note in contrast_notes)
        except RuntimeError as exc:
            failures.append(f"{label}：{exc}")
            contrast_issues = []
        if contrast_issues:
            failures.append(f"{label}：检测到低对比度文字；{contrast_issues[0]}")
        try:
            boundary_issues = _source_boundary_issues(path)
        except RuntimeError as exc:
            failures.append(f"{label}：{exc}")
            boundary_issues = []
        if boundary_issues:
            failures.append(f"{label}：检测到文字出界；{boundary_issues[0]}")
        try:
            layout_issues = _source_layout_issues(path)
        except RuntimeError as exc:
            failures.append(f"{label}：{exc}")
            layout_issues = []
        if layout_issues:
            warnings.append(f"{label}：留白优化建议（不阻断）；{layout_issues[0]}")
        aspect = height_pt / width_pt
        relative_key = path.relative_to(fig_dir).as_posix().casefold()
        placements = includes.get(relative_key)
        if placements is None and "/" not in relative_key:
            placements = includes.get(path.name.casefold())
        # 还没放进论文的图：双栏论文里逻辑图按通栏、其余按栏内（与 latex_includes 登记图同一口径）
        column_scale = 1.0 if _is_logic_figure(path.name) else colfrac
        column_note = f"；双栏栏内图，按栏宽≈{colfrac:.2f}×版心" if column_scale != 1.0 else ""
        if placements is None and declared_width is not None:
            placements = [(declared_width * column_scale, HEIGHT_CAP, "出图脚本 set_paper_placement 声明" + column_note)]
        placements = placements or [(_default_width(aspect) * column_scale, HEIGHT_CAP,
                                     "论文未写、按长宽比分档估算" + column_note)]
        display_widths = []
        for width_coef, height_coef, origin in placements:
            if math.isnan(width_coef) or math.isnan(height_coef):
                warnings.append(f"{label}：动态尺寸或变换无法静态确定，印刷字号需在最终 PDF 核实，不能按默认系数判失败或宣称通过")
                continue
            by_width = width_coef * textwidth_in
            by_height = height_coef * textheight_in / aspect
            displayed = min(by_width, by_height)
            if not math.isfinite(displayed):
                displayed = width_pt / 72.0
            if by_height < by_width:
                basis = f"受限高 {height_coef:.2f}×版心高 {textheight_in:.2f}in 约束（宽度来源：{origin}）"
            else:
                basis = f"插入宽度 {width_coef:.2f}×版心（{origin}）"
            display_widths.append((displayed, basis))
        if p10 is None:
            warnings.append(f"{label}：未提取到矢量文字，字号需由源脚本或视觉检查确认")
            continue
        if not display_widths:
            continue
        shown_in, basis = min(display_widths)
        canvas_in = width_pt / 72.0
        final_p10 = p10 * shown_in / canvas_in
        if final_p10 + 1e-6 < MIN_FINAL_FONT_PT:
            # 把估算口径和“改到多少才过线”直接写出来：模型不必再去读本脚本源码猜规则。
            # 建议值往安全方向取整：源字号向上、画布宽向下，照着改一次就能过。
            need_source = math.ceil(MIN_FINAL_FONT_PT * canvas_in / shown_in * 10 - 1e-9) / 10
            max_canvas = math.floor(p10 * shown_in / MIN_FINAL_FONT_PT * 100 + 1e-9) / 100
            failures.append(
                f"{label}：按论文插入尺寸估算，10% 分位文字仅 {_short_of(final_p10, MIN_FINAL_FONT_PT)} pt"
                f"（最低 {MIN_FINAL_FONT_PT:.0f} pt）。"
                f"估算口径：{basis}，版心宽 {textwidth_in:.2f}in（{textwidth_source}）→ 显示宽 {shown_in:.2f}in；"
                f"画布宽 {canvas_in:.2f}in，源字号 10% 分位 {p10:.2f} pt → {p10:.2f}×{shown_in:.2f}÷{canvas_in:.2f}"
                f"＝{_short_of(final_p10, MIN_FINAL_FONT_PT)} pt。"
                f"要过线：源字号 ≥{need_source:.1f} pt，或画布宽 ≤{max_canvas:.2f}in，"
                "或（数据图）用 set_paper_placement 声明更大的插入宽度（≤0.98，并让 latex_includes.tex 用同一宽度）；"
                "不要靠缩小字号或删掉必要信息过线"
            )
        if script_min is not None:
            final_script = script_min * shown_in / canvas_in
            if final_script + 1e-6 < MIN_SCRIPT_FONT_PT:
                need_script = math.ceil(MIN_SCRIPT_FONT_PT * canvas_in / shown_in * 10 - 1e-9) / 10
                failures.append(
                    f"{label}：公式上下标印刷后仅 {_short_of(final_script, MIN_SCRIPT_FONT_PT)} pt"
                    f"（上下标下限 {MIN_SCRIPT_FONT_PT:g} pt＝{SCRIPT_SIZE_RATIO:g}×正文下限 {MIN_FINAL_FONT_PT:g} pt）。"
                    f"估算口径同上：显示宽 {shown_in:.2f}in、画布宽 {canvas_in:.2f}in，源图上下标最小 {script_min:.2f} pt，"
                    f"要过线须 ≥{need_script:.1f} pt（上下标是主字号的 {SCRIPT_SIZE_RATIO:g} 倍，matplotlib 与 LaTeX 相同）；"
                    "请整体增大公式字号或收窄画布"
                )
    if font_checks_unavailable:
        failures.append(
            "[CHECK_UNAVAILABLE] 字体嵌入检查未完成：pdffonts 与内置 PDF 检查均未能取得结果；"
            f"涉及 {len(font_checks_unavailable)} 个 PDF（{', '.join(font_checks_unavailable[:4])}）。"
            "这是核验条件问题，不代表这些图的字体未嵌入。"
        )
    return failures, warnings


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("fig_dir", nargs="?", default="figures", type=Path)
    parser.add_argument("--paper", type=Path, default=Path("paper"))
    parser.add_argument("--referenced-only", action="store_true", help="最终编译仅检查活跃源码实际引用的图")
    parser.add_argument(
        "--only", action="append", default=[],
        help="只检查指定 PDF（可重复；接受文件名、相对 figures 路径或不带 .pdf 的 stem）",
    )
    args = parser.parse_args(argv)
    if not args.fig_dir.is_dir():
        print("  (未找到 figures 目录，跳过图 PDF 终检)")
        return 0
    failures, warnings = check_directory(args.fig_dir, args.paper, only=args.only, referenced_only=args.referenced_only)
    if failures:
        unavailable = [item for item in failures if "[CHECK_UNAVAILABLE]" in item]
        defects = [item for item in failures if "[CHECK_UNAVAILABLE]" not in item]
        for item in unavailable:
            print("  " + item)
        if defects:
            print(f"  FAIL: 图 PDF 终检发现 {len(defects)} 项确定问题")
        for item in defects[:16]:
            print("    - " + item)
        for item in warnings[:12]:
            print("  WARN: " + item)
        return 2 if unavailable else 1
    for item in warnings[:12]:
        print("  WARN: " + item)
    if warnings:
        print(f"  OK: 可确定的图 PDF 检查通过；另有 {len(warnings)} 项需复核，不能视为全部视觉合格")
    else:
        print("  OK: 图 PDF 字体嵌入、最终印刷字号、文字边界、留白和对比度检查通过")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

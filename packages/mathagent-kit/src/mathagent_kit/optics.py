"""Print-size optical proof for trusted live Matplotlib figures.

The probe records *drawn* glyphs and compares ink masks rather than artists'
bounding boxes. A second, transparent pass isolates marks under legends. A
successful proof still requires visual and scientific review by the author.
Matplotlib and its global drawing state must be used in one thread per process.
"""

from __future__ import annotations

import contextlib
import hashlib
import json
import logging
import math
from pathlib import Path
import re
import tempfile
import warnings


_PROOF_DPI = 180
_MIN_PT = 6.0
_MAX_PIXELS = 80_000_000


def _add(issues, code, detail, severity="error", **facts):
    issues.append(dict(code=code, severity=severity, detail=detail, **facts))


def _passed(issues):
    return not any(item["severity"] == "error" for item in issues)


@contextlib.contextmanager
def _notice(issues):
    """Capture actual missing glyphs, including messages from the PDF backend."""
    messages = set()

    class Sink(logging.Handler):
        def emit(self, record):
            messages.add(record.getMessage())

    logger = logging.getLogger("matplotlib")
    handler = Sink(logging.WARNING)
    logger.addHandler(handler)
    try:
        with warnings.catch_warnings(record=True) as records:
            warnings.simplefilter("always")
            yield
            messages.update(str(r.message) for r in records)
    finally:
        logger.removeHandler(handler)
    for message in sorted(messages):
        if re.search(r"glyph.*missing|does not have a glyph|missing glyph", message, re.I):
            _add(issues, "missing_glyph", message[:240])
        elif "findfont:" in message:
            _add(issues, "font_fallback", message[:180], "warning")
        elif "layout not applied" in message or "axes sizes collapsed" in message:
            _add(issues, "layout_failed", message[:200])
        else:
            _add(issues, "drawing_notice", message[:200], "warning")


def _dimensions(fig, width_mm):
    w, h = map(float, fig.get_size_inches())
    target = w if width_mm is None else float(width_mm) / 25.4
    if not all(math.isfinite(val) and val > 0 for val in (w, h, target)):
        raise ValueError("画幅宽、高必须为有限正数。")
    return target, target * (h / w)


def _size_guard(width, height, dpi):
    px = [math.ceil(dim * dpi) for dim in (width, height)]
    if min(px) < 2 or max(px) >= 65536 or math.prod(px) > _MAX_PIXELS:
        raise ValueError("画幅或分辨率异常。检查毫米与英寸换算，必要时拆图。")


def _luma(rgb):
    import numpy as np

    rgb = np.asarray(rgb, dtype=float)
    linear = np.where(rgb <= 0.04045, rgb / 12.92, ((rgb + 0.055) / 1.055) ** 2.4)
    return linear @ [0.2126, 0.7152, 0.0722]


def _text_probe(renderer, issues):
    """Trace actual text calls, including rotations, multiline strings and mathtext.

    Replay each line on a small unbounded patch *before* drawing onto its real
    local background. Text.draw passes x/y in Agg pixels measured from the top.
    """
    from matplotlib.backends.backend_agg import RendererAgg
    import numpy as np

    before = renderer.draw_text
    surface = np.asarray(renderer.buffer_rgba())
    height, width = surface.shape[:2]
    occupied = np.zeros((height, width), dtype=np.int32)
    lines = []

    def trace(gc, x, y, s, prop, angle, ismath=False, mtext=None):
        if not s.strip():
            return
        size = float(prop.get_size_in_points())
        w, h, descent = renderer.get_text_width_height_descent(s, prop, ismath)
        # Pad for ascenders, swashes, negative bearings and rotated descenders.
        pad = math.ceil(renderer.points_to_pixels(size) * 1.7 + abs(descent))
        dx, dy = math.cos(math.radians(angle)) * w, -math.sin(math.radians(angle)) * w
        left, top = math.floor(x + min(0, dx)) - pad, math.floor(y + min(0, dy)) - pad
        sw, sh = math.ceil(abs(dx) + h) + 2 * pad, math.ceil(abs(dy) + h) + 2 * pad
        if sw * sh > 10_000_000 or max(sw, sh) >= 65536:
            _add(issues, "oversize_text", s[:50])
            return before(gc, x, y, s, prop, angle, ismath, mtext)
        local = RendererAgg(sw, sh, renderer.dpi)
        copy = local.new_gc()
        copy.copy_properties(gc)
        copy.set_clip_rectangle(None)
        copy.set_clip_path(None)
        copy.set_alpha(1.0)
        local.draw_text(copy, x - left, y - top, s, prop, angle, ismath, mtext)
        row, col = np.nonzero(np.asarray(local.buffer_rgba())[:, :, 3] >= 110)
        row += top
        col += left
        visible = (row >= 0) & (col >= 0) & (row < height) & (col < width)
        clip = gc.get_clip_rectangle()
        if clip is not None:
            visible &= (
                (col >= clip.x0 - 1)
                & (col <= clip.x1 + 1)
                & (row >= height - clip.y1 - 1)
                & (row <= height - clip.y0 + 1)
            )
        name = s.strip()[:50]
        if len(row) and not visible.all():
            overflow = [
                max(0, int(n))
                for n in (-col.min(), row.max() - height + 1, col.max() - width + 1, -row.min())
            ]
            _add(
                issues, "text_clipped", name, clipped_px=int((~visible).sum()), overflow_lbrt_px=overflow
            )
        row, col = row[visible], col[visible]
        if size < _MIN_PT:
            _add(issues, "small_type", name, pt=round(size, 2))
        if len(row):
            previous = occupied[row, col]
            for other, count in zip(*np.unique(previous[previous > 0], return_counts=True)):
                if count >= 2:
                    lines[other - 1]["collides"].append(len(lines))
            occupied[row, col] = len(lines) + 1
            here = surface[row, col].astype(float) / 255
            bg = here[:, :3] * here[:, 3:] + 1 - here[:, 3:]
            rgb = gc.get_rgb()
            opacity = gc.get_alpha() if gc.get_forced_alpha() else rgb[3] if len(rgb) == 4 else 1
            fg = np.asarray(rgb[:3]) * opacity + bg * (1 - opacity)
            a, b = _luma(bg) + 0.05, _luma(fg) + 0.05
            ratio = float(np.median(np.maximum(a / b, b / a)))
            if ratio < 3:
                _add(
                    issues,
                    "weak_text",
                    name,
                    "error" if ratio < 1.6 else "warning",
                    median_contrast=round(ratio, 2),
                )
        lines.append(dict(artist=mtext, name=name, pt=size, collides=[], row=row, col=col))
        before(gc, x, y, s, prop, angle, ismath, mtext)
        if len(row):
            lines[-1]["painted"] = surface[row, col]

    renderer.draw_text = trace
    return lines


def _ink_boxes(lines, renderer):
    from matplotlib.transforms import Bbox
    boxes = {}
    for li in lines:
        t, row, col = li["artist"], li["row"], li["col"]
        if t is None or not len(row):
            continue
        box = Bbox.from_extents(col.min(), renderer.height - row.max() - 1,
                               col.max() + 1, renderer.height - row.min())
        boxes[t] = Bbox.union([boxes[t], box]) if t in boxes else box
    return boxes


def _check_text(axes, renderer, issues, lines, profile):
    import numpy as np

    tick_map = {}
    for i, ax in enumerate(axes):
        for direction, axis in (("x", ax.xaxis), ("y", ax.yaxis)):
            for label in axis.get_ticklabels(which="both"):
                tick_map[label] = (i, direction)
    pixels = np.asarray(renderer.buffer_rgba())
    ticks = {}
    tick_groups = {}
    for line in lines:
        if line["artist"] in tick_map and len(line["row"]):
            axis, direction = tick_map[line["artist"]]
            key = axis, direction, line["name"]
            if key in ticks:
                # Labels repeated across opposite sides are intentional.
                vector = "col" if direction == "x" else "row"
                if abs(np.mean(ticks[key][vector]) - np.mean(line[vector])) > 2:
                    _add(issues, "tick_alias", line["name"], "warning", axis=axis, direction=direction)
            ticks[key] = line
            tick_groups.setdefault((axis, direction), []).append(line)
        tick = tick_map.get(line["artist"])
        for index in line["collides"]:
            other = lines[index]
            pair = f"{line['name']} / {other['name']}"
            if tick and tick == tick_map.get(other["artist"]):
                _add(issues, "ticks_overlap", pair, axis=tick[0], direction=tick[1])
            else:
                _add(issues, "text_overlap", pair)
        if "painted" in line:
            visible = pixels[line["row"], line["col"]]
            delta = np.abs(line["painted"].astype(int) - visible)
            if float(np.mean(delta.max(axis=1) > 40)) > 0.35:
                _add(issues, "text_obscured", line["name"])
    # Leave nearly half an em between unrotated neighboring tick labels.
    # Otherwise digits or words merge even when no glyphs touch.
    for (i, direction), labels in tick_groups.items():
        along, across = ("col", "row") if direction == "x" else ("row", "col")
        labels.sort(key=lambda t: int(t[along].min()))
        for left, right in zip(labels, labels[1:]):
            if left[across].max() < right[across].min() or left[across].min() > right[across].max():
                continue
            pair = f"{left['name']} / {right['name']}"
            gap = int(right[along].min() - left[along].max())
            if left["artist"] is right["artist"]:
                continue
            rotated = bool(left["artist"].get_rotation() or right["artist"].get_rotation())
            minimum = renderer.points_to_pixels(profile["minimum_gap_pt"])
            if rotated:
                # Two ink silhouettes can be far apart despite overlapping axis-aligned boxes.
                if gap > minimum + 1:
                    continue
                from scipy.spatial import cKDTree
                d = cKDTree(np.column_stack((left["row"], left["col"]))).query(
                    np.column_stack((right["row"], right["col"])), distance_upper_bound=minimum + 1.5
                )[0].min()
                gap = d - 1
            else:
                minimum = max(minimum, .45 * renderer.points_to_pixels(min(left["pt"], right["pt"])))
            if gap < minimum:
                if not any(r["code"] == "ticks_overlap" and r["detail"] == pair for r in issues):
                    _add(issues, "ticks_overlap", pair, axis=i, direction=direction)
    for i, ax in enumerate(axes):
        for direction, axis in (("x", ax.xaxis), ("y", ax.yaxis)):
            ticks = [
                tick.get_loc()
                for tick in axis.get_major_ticks()
                if tick.label1 in tick_map and tick.label1.get_visible() and tick.label1.get_text()
            ]
            if len(ticks) < 3:
                continue
            coords = axis.get_transform().transform(np.asarray(ticks))
            low, high = sorted(axis.get_transform().transform(np.asarray(axis.get_view_interval())))
            valid = coords[(coords >= low) & (coords <= high)]
            if len(valid) >= 3 and np.ptp(valid) < (high - low) * 0.4:
                _add(
                    issues,
                    "tick_span",
                    "主刻度集中在局部，检查刻度索引与轴范围是否一致。",
                    "warning",
                    axis=i,
                    direction=direction,
                )
    return dict(text_lines=len(lines), min_pt=min((t["pt"] for t in lines), default=None))


def _measure_data(ax, issues, index):
    """Look for clipped coordinates, including errorbar endpoints, on ordinary axes."""
    from matplotlib.collections import LineCollection, PathCollection
    from matplotlib.container import BarContainer
    import numpy as np

    if ax.name != "rectilinear":
        return
    rect = ax.bbox
    out = finite = log_loss = 0
    log_axis = np.array([ax.get_xscale() == "log", ax.get_yscale() == "log"])

    def count(points, transform):
        nonlocal out, finite, log_loss
        if transform != ax.transData or not len(points):
            return
        values = np.ma.asarray(points, dtype=float).filled(np.nan)
        if log_axis.any():
            log_loss += int(
                ((values[:, log_axis] <= 0).any(axis=1) & np.isfinite(values).all(axis=1)).sum()
            )
        pix = transform.transform(values)
        pix = pix[np.isfinite(pix).all(axis=1)]
        finite += len(pix)
        out += int(
            (
                (pix[:, 0] < rect.x0 - 0.5)
                | (pix[:, 0] > rect.x1 + 0.5)
                | (pix[:, 1] < rect.y0 - 0.5)
                | (pix[:, 1] > rect.y1 + 0.5)
            ).sum()
        )

    for line in ax.lines:
        if line.get_visible() and line.get_clip_on():
            count(line.get_xydata(), line.get_transform())
    coordinates = set()
    coincident = set()
    scatter_layers = sum(
        isinstance(c, PathCollection) and c.get_visible() and len(c.get_offsets()) > 1
        for c in ax.collections
    )
    for item in ax.collections:
        if not item.get_visible() or not item.get_clip_on():
            continue
        if isinstance(item, PathCollection):
            offsets = item.get_offsets()
            transform = item.get_offset_transform()
            count(offsets, transform)
            if (
                scatter_layers > 1
                and transform == ax.transData
                and len(offsets) > 1
                and len(item.get_facecolors())
            ):
                # Different scatter layers may hide one another at exact ties.
                pts = np.ma.asarray(offsets, dtype=float).filled(np.nan)
                points = set(map(tuple, pts[np.isfinite(pts).all(axis=1)]))
                coincident.update(coordinates.intersection(points))
                coordinates.update(points)
        elif isinstance(item, LineCollection):
            paths = [path.vertices for path in item.get_paths() if len(path.vertices)]
            if paths:
                count(np.concatenate(paths), item.get_transform())
    for container in ax.containers:
        if isinstance(container, BarContainer):
            for bar in container:
                if bar.get_visible() and bar.get_clip_on():
                    count(bar.get_bbox().get_points(), bar.get_data_transform())
    if log_loss:
        _add(
            issues,
            "log_domain",
            "对数轴无法表示非正数据或误差端点，核实原始值后更换尺度，勿平移或静默过滤。",
            axis=index,
            invalid_vertices=log_loss,
        )
    if coincident:
        _add(
            issues,
            "coincident_layers",
            "多层散点完全同位，检查组间遮挡、重复次数或分割标记。",
            "warning",
            axis=index,
            positions=len(coincident),
        )
    if out:
        _add(
            issues,
            "marks_outside",
            "核对裁切、局部放大和误差端点，并说明显示范围。",
            "warning",
            axis=index,
            outside=out,
            vertices=finite,
        )


def _gray(ax, issues, index):
    from matplotlib.colors import to_rgba
    import numpy as np

    tones = {}
    for line in ax.lines:
        if not line.get_visible() or line.get_transform() != ax.transData:
            continue
        # A marker-only Line2D still has a colour from the axes cycler even
        # when neither the face nor the edge uses it. Compare visible ink.
        style, marker = line.get_linestyle(), str(line.get_marker())
        stroke = style not in ("None", "", " ") and line.get_linewidth() > 0 and len(line.get_xdata()) > 1
        dots = marker not in ("None", "", " ") and line.get_markersize() > 0
        ink = []
        if stroke:
            ink.append(line.get_color())
        if dots:
            ink.append(line.get_markerfacecolor())
            if line.get_markeredgewidth() > 0:
                ink.append(line.get_markeredgecolor())
        colors = tuple(to_rgba(c, line.get_alpha()) for c in ink)
        if not any(c[3] for c in colors):
            continue
        background = np.asarray(ax.get_facecolor()[:3])
        levels = tuple(round(float((np.asarray(c[:3]) * c[3] + background * (1 - c[3]))
                                   @ [0.299, 0.587, 0.114]) * 255) for c in colors)
        shape = (style if stroke else "", marker if dots else "", tuple(bool(c[3]) for c in colors))
        if any(colors != previous and all(abs(a-b) < 16 for a,b in zip(levels, old))
               for old, previous in tones.get(shape, ())):
            _add(
                issues,
                "gray_confusion",
                "同形标记或线条的可见颜色转灰阶后接近，增加线型、点形或直接标签。",
                "warning",
                axis=index,
            )
            break
        tones.setdefault(shape, set()).add((levels, colors))


def _slice(box, width, height):
    left = max(0, math.floor(box.x0))
    right = min(width, math.ceil(box.x1))
    top = max(0, height - math.ceil(box.y1))
    bottom = min(height, height - math.floor(box.y0))
    return slice(top, max(top, bottom)), slice(left, max(left, right))


def _legend_corner(key, rect, renderer, alpha):
    from matplotlib.transforms import Bbox
    import numpy as np

    ax = key.axes.bbox
    pad = key.borderaxespad * renderer.points_to_pixels(key.prop.get_size_in_points())
    if rect.width + 2 * pad >= ax.width or rect.height + 2 * pad >= ax.height:
        return None
    for x, h in ((ax.x1 - pad - rect.width, "right"), (ax.x0 + pad, "left")):
        for y, v in ((ax.y1 - pad - rect.height, "upper"), (ax.y0 + pad, "lower")):
            box = Bbox.from_bounds(x, y, rect.width, rect.height)
            pixels = alpha[_slice(box, alpha.shape[1], alpha.shape[0])]
            if pixels.size and not np.any(pixels > 30):
                return v + " " + h
    return None


def _mark_probe(fig, axes, renderer, issues):
    """Render just the marks. A blank plot with visible axes still fails."""
    from matplotlib.backends.backend_agg import RendererAgg
    from matplotlib.legend import Legend
    import numpy as np

    width, height = int(fig.bbox.width), int(fig.bbox.height)
    marks = RendererAgg(width, height, fig.dpi)
    density = []
    inset = {c for parent in axes for c in parent.child_axes}
    alpha = np.zeros((height, width), dtype=np.uint8)
    contrast_peak = 0
    for i, ax in enumerate(axes):
        if hasattr(ax, "_colorbar"):
            continue
        area = _slice(ax.bbox, width, height)
        if ax in inset:
            underneath = alpha[area]
            if underneath.size and float(np.mean(underneath > 40)) > 0.002:
                _add(issues, "inset_over_marks", "局部图遮挡底图数据，移动到留白处。", "warning", axis=i)
        _measure_data(ax, issues, i)
        marks.clear()
        _gray(ax, issues, i)
        for artist in (*ax.lines, *ax.collections, *ax.patches, *ax.images, *ax.tables):
            if artist.get_visible():
                artist.draw(marks)
        layer = np.asarray(marks.buffer_rgba())
        np.maximum(alpha, layer[:, :, 3], out=alpha)
        if ax.has_data():
            region = layer[area]
            if region.size:
                bg = np.asarray(ax.get_facecolor()[:3]) * 255
                for channel in range(3):
                    diff = np.abs(region[:, :, channel].astype(np.float32) - float(bg[channel]))
                    contrast_peak = max(contrast_peak, float((diff * region[:, :, 3]).max()) / 255)
                fill = float(np.mean(region[:, :, 3] >= 15))
                density.append(dict(axis=i, fraction=round(fill, 5)))
                if fill < 0.0001:
                    _add(issues, "sparse_panel", "有效墨迹过少，核对坐标范围与数据。", "warning", axis=i)
                if (
                    fill > 0.65
                    and not (ax.images or ax.patches)
                    and any(len(item.get_offsets()) > 100 for item in ax.collections)
                ):
                    _add(
                        issues,
                        "dense_points",
                        "检查点重叠，考虑计数、密度或分面并保留极值。",
                        "warning",
                        axis=i,
                    )

    occupancy = float(np.mean(alpha > 8))
    if not occupancy:
        _add(issues, "empty_plot", "未检测到可见数据图层。检查数据、透明度、坐标范围或自定义图元。")
    elif density and contrast_peak < 20:
        _add(
            issues,
            "faint_plot",
            "全部数据图元接近背景，复核纸面可辨性。",
            "error" if contrast_peak < 5 else "warning",
        )

    legends = []
    for key in fig.findobj(Legend):
        if not key.get_visible():
            continue
        rect = key.get_window_extent(renderer)
        pixels = alpha[_slice(rect, width, height)]
        if min(rect.x0, rect.y0, width - rect.x1, height - rect.y1) < -2:
            _add(issues, "legend_clipped", "图例边界超出纸面。")
        if pixels.size:
            coverage = float(np.mean(pixels > 50))
            if coverage > 0.003:
                _add(
                    issues,
                    "legend_over_marks",
                    "图例下方存在数据墨迹，检查遮挡。",
                    "warning",
                    covered=round(coverage, 4),
                )
                if key.axes is not None:
                    legends.append((key, _legend_corner(key, rect, renderer, alpha)))
    rect = np.asarray(renderer.buffer_rgba())
    rgb = np.asarray(fig.get_facecolor()[:3]) * 255
    strokes = np.zeros_like(alpha, dtype=bool)
    for i in range(3):
        strokes |= np.abs(rect[:, :, i].astype(np.float32) - float(rgb[i])) > 24
    occupied_x = np.flatnonzero(strokes.any(axis=0))
    occupied_y = np.flatnonzero(strokes.any(axis=1))
    if len(occupied_x) and len(occupied_y):
        w, h = int(np.ptp(occupied_x)) + 1, int(np.ptp(occupied_y)) + 1
        if w < 0.65 * width or h < 0.65 * height:
            _add(
                issues,
                "unused_span",
                "成图仅使用部分纸面，检查无意留白与对齐。",
                "warning",
                width=round(w / width, 3),
                height=round(h / height, 3),
            )
    return dict(ink_fraction=round(occupancy, 6), panels=density), legends


def _axes(fig):
    def descend(ax):
        if ax.get_visible():
            yield ax
            for child in ax.child_axes:
                yield from descend(child)

    return list(dict.fromkeys(child for ax in fig.axes for child in descend(ax)))


def _proof(fig):
    from matplotlib.backends.backend_agg import RendererAgg

    issues = []
    with _notice(issues):
        renderer = RendererAgg(fig.bbox.width, fig.bbox.height, fig.dpi)
        lines = _text_probe(renderer, issues)
        try:
            fig.draw(renderer)
        finally:
            # Text artists cache their last renderer. Drop the tracing closure
            # and its pixel buffers after this draw, also for failed proofs.
            del renderer.draw_text
        from matplotlib.text import Text

        if any(
            t.get_visible() and t.get_text() and (t.get_usetex() or t.get_path_effects())
            for t in fig.findobj(Text)
        ):
            _add(
                issues, "special_text", "文字特效与外部排版可能绕过字形探针，需按原尺寸核对。", "warning"
            )
        axes = _axes(fig)
        from . import visual_profile
        profile = visual_profile.normalize(None, getattr(fig, "_mh_visual_profile", {}))
        words = _check_text(axes, renderer, issues, lines, profile)
        issues.extend(visual_profile.layout.check(fig, profile, renderer, _ink_boxes(lines, renderer)))
        marks, legends = _mark_probe(fig, axes, renderer, issues)
    width, height = map(float, fig.get_size_inches())
    metrics = dict(
        width_mm=round(width * 25.4, 3),
        height_mm=round(height * 25.4, 3),
        proof_dpi=_PROOF_DPI,
        **words,
        **marks,
        visual_profile=profile,
    )
    result = dict(ok=_passed(issues), issues=issues, metrics=metrics, review_required=True)
    return result, legends


@contextlib.contextmanager
def _paper(fig, width_mm, dpi, *, restore):
    width, height = _dimensions(fig, width_mm)
    _size_guard(width, height, max(_PROOF_DPI, dpi))
    original, screen_dpi = fig.get_size_inches(), fig.dpi
    try:
        fig.set_dpi(_PROOF_DPI)
        fig.set_size_inches(width, height, forward=False)
        yield
    finally:
        fig.set_dpi(screen_dpi)
        if restore:
            fig.set_size_inches(original, forward=False)


def inspect_figure(fig, width_mm=None) -> dict:
    """Render a print-scale proof in memory. Return diagnostics without writing."""
    with _paper(fig, width_mm, _PROOF_DPI, restore=True):
        return _proof(fig)[0]


def _font_rescue(fig, issues):
    from matplotlib import font_manager as fm
    from matplotlib.text import Text

    missing = {
        int(m[1])
        for issue in issues
        if issue["code"] == "missing_glyph"
        if (m := re.search(r"Glyph (\d+)", issue["detail"]))
    }
    if not missing:
        return None
    families = (
        "Noto Sans CJK SC",
        "Source Han Sans SC",
        "Microsoft YaHei",
        "SimHei",
        "PingFang SC",
        "SimSun",
        "DejaVu Sans",
    )
    for family in families:
        path = next((entry.fname for entry in fm.fontManager.ttflist if entry.name == family), None)
        if path and missing <= fm.get_font(path).get_charmap().keys():
            affected = [
                (t, t.get_fontfamily())
                for t in fig.findobj(Text)
                if any(ord(s) in missing for s in t.get_text())
            ]
            if affected:
                for text, old in affected:
                    text.set_fontfamily([*old, family])
                return (
                    f"仅给缺字文本追加可覆盖字体 {family}",
                    lambda: [t.set_fontfamily(old) for t, old in affected],
                )
    return None


def _repair(fig, report, legends, attempted):
    """Offer one reversible layout edit. Never change observations, scales or colors."""
    from matplotlib.text import Text

    issues = report["issues"]
    codes = {item["code"] for item in issues}

    def available(name):
        if name in attempted:
            return False
        attempted.add(name)
        return True

    if "missing_glyph" in codes and available("glyph"):
        fix = _font_rescue(fig, issues)
        if fix:
            return fix

    if "small_type" in codes and available("size"):
        tiny = [
            (t, t.get_fontsize())
            for t in fig.findobj(Text)
            if t.get_visible() and t.get_text() and t.get_fontsize() < _MIN_PT
        ]
        for t, _ in tiny:
            t.set_fontsize(_MIN_PT)
        return "将过小文字提高到 6 pt", lambda: [t.set_fontsize(old) for t, old in tiny]

    grid = bool(fig.axes) and all(a.get_subplotspec() is not None for a in fig.axes)
    if (
        grid
        and fig.get_layout_engine() is None
        and available("layout")
        and codes.intersection(
            {"text_clipped", "legend_clipped", "text_overlap", "ticks_overlap", "legend_over_marks",
             "twin_axis_intrusion", "colorbar_intrusion"}
        )
    ):
        positions = [(a, a.get_position(original=True).frozen(), a.get_in_layout()) for a in fig.axes]

        def undo():
            fig.set_layout_engine("none")
            for a, box, in_layout in positions:
                a.set_position(box)
                a.set_in_layout(in_layout)

        try:
            fig.set_layout_engine("constrained")
        except RuntimeError:
            pass  # A colorbar created under another layout engine cannot switch.
        else:
            return "按纸面尺寸重新分配面板间距与边距", undo

    if not grid and fig.axes and "text_clipped" in codes and available("padding"):
        gaps = [
            max(col)
            for col in zip(
                *(item["overflow_lbrt_px"] for item in issues if item["code"] == "text_clipped")
            )
        ]
        w, h = fig.bbox.width, fig.bbox.height
        l, b, r, t = [(v + 5) / dim if v else 0 for v, dim in zip(gaps, (w, h, w, h))]
        if 0 < max(l + r, b + t) < 0.2:
            old = [(a, a.get_position(original=True).frozen(), a.get_in_layout()) for a in fig.axes]
            for a, box, in_layout in old:
                a.set_position(
                    (
                        l + box.x0 * (1 - l - r),
                        b + box.y0 * (1 - b - t),
                        box.width * (1 - l - r),
                        box.height * (1 - b - t),
                    )
                )
                a.set_in_layout(in_layout)

            def undo():
                for a, box, in_layout in old:
                    a.set_position(box)
                    a.set_in_layout(in_layout)

            return "根据实际缺失像素留边，所有手排面板同步调整", undo

    labels = {i["axis"] for i in issues if i["code"] == "ticks_overlap" and i["direction"] == "x"}
    if labels:
        axes = _axes(fig)
        old = [
            (t, t.get_rotation(), t.get_ha(), t.get_rotation_mode())
            for i in labels
            for t in axes[i].xaxis.get_ticklabels(which="both")
        ]
        for angle in (40, 65, 90):
            if available(angle) and any(t[1] != angle for t in old):
                for t, *_ in old:
                    t.set(rotation=angle, ha="right", rotation_mode="anchor")

                def undo():
                    for t, rot, ha, mode in old:
                        t.set(rotation=rot, ha=ha, rotation_mode=mode)

                return f"保留全部横轴刻度并转至 {angle}°", undo

    if legends and available("legend"):
        # Preserve custom handles and font properties and look for an ink-free
        # corner before allocating a new column outside the panel.
        old = []
        for leg, corner in legends:
            if not hasattr(leg, "set_loc"):
                continue
            if corner is None and (not grid or fig.get_layout_engine() is None):
                continue
            old.append((leg, leg._loc, leg._bbox_to_anchor))
            leg.set_loc(corner or "upper left")
            leg.set_bbox_to_anchor(None if corner else (1.01, 1.0))
        if old:

            def undo():
                for leg, loc, anchor in old:
                    leg.set_loc(loc)
                    leg._bbox_to_anchor = anchor

            return "根据数据墨迹移动图例至空角或坐标区外", undo
    return None


def _score(report):
    # Never replace a blocked proof with a more seriously damaged one.
    issues = report["issues"]
    return (sum(i["severity"] == "error" for i in issues), len(issues))


def _export(fig, files, dpi, issues):
    """Build both proofs from the actual, fixed-size PDF and reopen the files."""
    import fitz
    import matplotlib as mpl
    from PIL import Image

    width, height = map(float, fig.get_size_inches())
    layout = fig.get_layout_engine()
    try:
        # Do not let a backend-dependent second layout invalidate the proof.
        fig.set_layout_engine("none")
        with _notice(issues), mpl.rc_context(
            {"savefig.bbox": None, "pdf.fonttype": 42, "pdf.use14corefonts": False}
        ):
            # Export the measured canvas directly. A host may have installed
            # a Figure.savefig hook that relayouts labels after verification.
            fig.canvas.print_figure(
                files["pdf"],
                format="pdf",
                dpi=dpi,
                facecolor=fig.get_facecolor(),
                metadata={"CreationDate": None},
            )
    finally:
        if layout is not None:
            fig.set_layout_engine(layout)

    with fitz.open(files["pdf"]) as doc:
        page = doc[0]
        if (
            len(doc) != 1
            or abs(page.rect.width - width * 72) > 0.02
            or abs(page.rect.height - height * 72) > 0.02
        ):
            _add(issues, "paper_size", "PDF 页框与指定纸面尺寸不符。")
        fonts = []
        for xref, _, kind, name, *_ in page.get_fonts(full=True):
            embedded = bool(xref and doc.extract_font(xref)[3])
            fonts.append(dict(name=name, kind=kind, embedded=embedded))
            if kind == "Type3" or not embedded:
                _add(issues, "pdf_font", f"{name} ({kind}) 未嵌入或为 Type 3。")
        pix = page.get_pixmap(dpi=dpi, colorspace=fitz.csRGB, alpha=False)
        pix.save(files["png"])
    with Image.open(files["png"]) as image:
        image.load()
        pixels = list(image.size)
        if any(abs(x - dpi) > 0.1 for x in image.info.get("dpi", [0, 0])) or any(
            abs(v - dim * dpi) > 1.1 for v, dim in zip(pixels, (width, height))
        ):
            _add(issues, "raster_size", "PNG 的像素或内嵌分辨率与目标不符。")
        if dpi < 300:
            _add(issues, "low_dpi", "纸面校样低于 300 dpi。")
        if all(hi - lo < 10 for lo, hi in image.getextrema()):
            _add(issues, "blank_pdf", "最终 PDF 栅格化后接近空白。")
        image.convert("L").save(files["gray"], dpi=(dpi, dpi))
    with Image.open(files["gray"]) as gray:
        gray.verify()
    return dict(dpi=dpi, pixels=pixels, fonts=fonts)


def finish(fig, stem, width_mm=None, dpi=320, max_passes=4) -> dict:
    """Render, diagnose and retry bounded repairs in place. Never closes fig.

    stem is an output prefix without extension. Even blocked proofs are
    saved for diagnosis. Consumers must inspect ok and review the proofs
    in color and grayscale with the accompanying caption before publication.
    """
    if not isinstance(max_passes, int) or max_passes < 1:
        raise ValueError("max_passes must be a positive integer")
    if not isinstance(dpi, int) or dpi <= 0:
        raise ValueError("dpi must be a positive integer")
    stem = Path(stem)
    files = {
        key: str(stem) + ext
        for key, ext in (
            ("pdf", ".pdf"),
            ("png", ".png"),
            ("gray", ".gray.png"),
            ("report", ".optics.json"),
        )
    }
    history = []
    attempted = set()
    with _paper(fig, width_mm, dpi, restore=False):
        current, legends = _proof(fig)
        history.append(dict(changes=[], issues=current["issues"], accepted=True))
        for _ in range(1, max_passes):
            edit = _repair(fig, current, legends, attempted)
            if edit is None:
                break
            note, undo = edit
            trial, found = _proof(fig)
            accepted = _score(trial) <= _score(current)
            history.append(dict(changes=[note], issues=trial["issues"], accepted=accepted))
            if accepted:
                current, legends = trial, found
            else:
                undo()
                current, legends = _proof(fig)
                history[-1]["rollback_issues"] = current["issues"]

        issues = list(current["issues"])
        stem.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=stem.parent) as tmp:
            staged = {key: str(Path(tmp) / Path(path).name) for key, path in files.items()}
            page = _export(fig, staged, dpi, issues)
            hashes = {
                key: hashlib.sha256(Path(path).read_bytes()).hexdigest()
                for key, path in staged.items()
                if key != "report"
            }
            result = dict(
                current,
                ok=_passed(issues),
                issues=issues,
                files=files,
                passes=history,
                page=page,
                sha256=hashes,
            )
            Path(staged["report"]).write_text(
                json.dumps(result, allow_nan=False, ensure_ascii=False, indent=2), encoding="utf-8"
            )
            for key, path in staged.items():
                Path(path).replace(files[key])
    return result

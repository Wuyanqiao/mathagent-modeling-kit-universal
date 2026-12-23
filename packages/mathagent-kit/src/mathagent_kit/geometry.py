"""Composable geometry for bespoke research figures drawn with plates.Sheet.

Compute boundaries from stated mathematics or use independently verified cuts.
No interpolation of discrete decisions or observations. Drawing functions return
caption facts for the author to review, including any labels that did not fit.
"""

from __future__ import annotations

from collections.abc import Mapping
from fractions import Fraction
from math import isfinite

from matplotlib.font_manager import FontProperties
from matplotlib.patches import Rectangle
import numpy as np

from . import plates


def _name(value):
    if not isinstance(value, str) or not value.strip():
        raise ValueError("请给出非空的名称、坐标含义和适用单位。")
    return value


def _real(value):
    # Decimal inputs describe the user's model, not the binary expansion
    # of a floating-point approximation. Ratios may also be given explicitly.
    try:
        number = Fraction(str(value))
        if isfinite(float(number)):
            return number
    except (ValueError, ZeroDivisionError, OverflowError):
        pass
    raise ValueError("需要有限且可作图的实数。")


def _bounds(domain):
    lo, hi = map(_real, domain)
    if float(lo) >= float(hi) or not isfinite(float(hi) - float(lo)):
        raise ValueError("请用严格递增的有限区间，必要时变换单位。")
    return lo, hi


def envelope(options, domain, *, sense):
    """Minimize or maximize intercept + slope*x over fully feasible choices.

    options maps unique names to (intercept, slope) in common units. 'min'
    and 'max' are explicit. The monotone hull uses rational arithmetic on the
    supplied decimals. Open intervals are distinct from knots, including ties
    that exist at just one point. Exact x/y are retained alongside plot values.
    This is conditional on the coefficients, not a statement of uncertainty.
    """
    lo, hi = _bounds(domain)
    if sense not in ("min", "max") or not isinstance(options, Mapping) or not options:
        raise ValueError("请指定 min 或 max，并提供至少一组仿射系数。")
    sign = 1 if sense == "min" else -1
    coeffs = {}
    parallel = {}
    for key, pair in options.items():
        if isinstance(pair, (str, bytes, Mapping)) or not hasattr(pair, "__iter__"):
            raise ValueError("每个选项应提供 (截距, 斜率)。")
        a, b = map(_real, pair)
        coeffs[_name(key)] = [float(_real(a + b * x)) for x in (lo, hi)]
        parallel.setdefault(sign * b, {}).setdefault(sign * a, []).append(key)

    # For increasing x the slope of a lower envelope can only decrease.
    # Keep equality in the stack: a zero-width optimum is a valid tie.
    hull = []
    for b in sorted(parallel, reverse=True):
        a = min(parallel[b])
        while hull:
            prev, intercept, slope, _ = hull[-1]
            start = (a - intercept) / (slope - b)
            if prev is None or start >= prev:
                break
            hull.pop()
        hull.append((start if hull else None, a, b, parallel[b][a]))

    segments = []
    knots = {}
    for i, (start, a, b, names) in enumerate(hull):
        left = max(lo, start) if start is not None else lo
        right = min(hi, hull[i + 1][0]) if i + 1 < len(hull) else hi
        if left > right:
            continue
        for x in {left, right}:
            y = sign * (a + b * x)
            knot = knots.setdefault(
                x, dict(x=float(x), y=float(y), exact=[str(x), str(y)], winners=[])
            )
            knot["winners"].extend(names)
        if left != right:
            if float(left) == float(right):
                raise ValueError("切换点在浮点绘图精度下重合，请重设参考原点或单位。")
            segments.append(dict(lo=float(left), hi=float(right), winners=names))
    return dict(
        sense=sense,
        domain=[float(lo), float(hi)],
        endpoints=coeffs,
        knots=[knots[x] for x in sorted(knots)],
        intervals=segments,
    )


def regions(intervals, domain):
    """Declare certified open (left, right, action) spans for nonlinear cases.

    Gaps are unknown, never extrapolated. Exact boundary membership must be
    stated separately, e.g. which action satisfies a non-strict constraint.
    """
    lo, hi = _bounds(domain)
    start = lo
    spans, gaps = [], []
    for left, right, action in intervals:
        a, b = _bounds((left, right))
        if a < start or b > hi:
            raise ValueError("请按顺序给出域内不重叠区间。")
        if a > start:
            _bounds((start, a))
            gaps.append([float(start), float(a)])
        spans.append(dict(lo=float(a), hi=float(b), winners=[_name(action)]))
        start = b
    if start < hi:
        _bounds((start, hi))
        gaps.append([float(start), float(hi)])
    return dict(domain=[float(lo), float(hi)], intervals=spans, gaps=gaps)


def _styles(sheet, plans):
    # Align colours across all scenarios. A partial override may not cause
    # two actions to silently share the same slot.
    names = {}
    for plan in plans:
        names.update(dict.fromkeys(plan.get("endpoints", {})))
        for interval in plan["intervals"]:
            names.update(dict.fromkeys(interval["winners"]))
    fixed = sheet.b.get("color_order", {})
    free = iter(i for i in range(len(sheet.c)) if i not in fixed.values())
    slots = {k: fixed[k] if k in fixed else next(free, -1) for k in names}
    styles = {k: (i, sheet.swatch(k, i)) for k, i in slots.items()}
    if len({color.lower() for _, color in styles.values()}) != len(styles):
        raise ValueError("请为各决策选项指定不同色位。")
    return styles


def _axes(sheet, ax, xlabel, ylabel=None):
    if ax.figure is not sheet.fig or ax.get_xscale() != "linear" or ax.get_yscale() != "linear":
        raise ValueError("请提供同一张图上的线性坐标轴。")
    ax.set_xlabel(_name(xlabel))
    if ylabel is not None:
        ax.set_ylabel(_name(ylabel))


def plot_envelope(sheet, ax, env, *, xlabel, ylabel):
    """Draw the affine alternatives, optimal spans, and exact switch points.

    Use the same action order in all panels or specify sheet.b['color_order'].
    A legend is available via ax.legend() when the layout has room for one.
    Mid-segment glyphs identify choices, not observed or measured values.
    """
    _axes(sheet, ax, xlabel, ylabel)
    styles = _styles(sheet, [env])
    width = sheet.lw
    for name, ends in env["endpoints"].items():
        slot, color = styles[name]
        ax.plot(
            env["domain"], ends, color=color, lw=width * 0.75,
            ls=plates.STROKE[slot % len(plates.STROKE)], label=name,
            marker=plates.MARK[slot % len(plates.MARK)], markevery=[], markersize=4.5,
        )
    knots = env["knots"]
    ax.set_xlim(env["domain"])
    for span, left, right in zip(env["intervals"], knots[:-1], knots[1:], strict=True):
        winners = span["winners"]
        slot, color = styles[winners[0]] if len(winners) == 1 else (-1, plates.INK)
        x1, x2 = left["x"], right["x"]
        y1, y2 = left["y"], right["y"]
        span_pt = (x2 - x1) / np.ptp(ax.get_xlim()) * ax.bbox.width * 72 / sheet.fig.dpi
        ax.plot(
            [x1, x1 / 2 + x2 / 2, x2], [y1, y1 / 2 + y2 / 2, y2],
            lw=width * 2.1, color=color, solid_capstyle="butt", zorder=3,
            marker=plates.MARK[slot % len(plates.MARK)] if slot >= 0 else "X",
            markevery=[1] if span_pt > 14 else [], markersize=5,
            markeredgecolor="white", markeredgewidth=0.55,
        )
    for point in knots[1:-1]:
        bottom, top = ax.get_ylim()
        ax.axvline(
            point["x"], ymax=(point["y"] - bottom) / (top - bottom),
            color=plates.MUTE, lw=0.65, ls=(0, (3, 3)), zorder=1,
        )
        ax.scatter(
            point["x"], point["y"], marker="D", s=21, c="white",
            edgecolors=plates.INK, linewidth=0.9, zorder=4,
        )
    return dict(**env, xlabel=xlabel, ylabel=ylabel)


def _fits(ax, text, left, right, y_fraction, sheet):
    """Check physical label footprint before placing text inside a region."""
    renderer = sheet.fig.canvas.get_renderer()
    font = FontProperties(weight="bold", size=sheet.fs)
    width, height, _ = renderer.get_text_width_height_descent(text, font, False)
    x = ax.get_xaxis_transform().transform([(left, 0), (right, 0)])[:, 0]
    pad = renderer.points_to_pixels(3)
    return width + pad < abs(x[1] - x[0]) and height + pad < ax.bbox.height * y_fraction


def decision_strip(sheet, ax, scenarios, *, xlabel):
    """Align scenario rows with a physical x axis, retaining gaps and ties.

    scenarios maps row names to envelopes or verified regions on one domain.
    Annotate any returned unlabelled spans in the caption or an external key.
    """
    _axes(sheet, ax, xlabel)
    if not scenarios or len({tuple(v["domain"]) for v in scenarios.values()}) != 1:
        raise ValueError("至少需要一行，且各情景必须使用同一横轴范围和单位。")
    if len({v["sense"] for v in scenarios.values() if "sense" in v}) > 1:
        raise ValueError("同组目标需采用一致的优化方向。")
    styles = _styles(sheet, scenarios.values())
    n = len(scenarios)
    names = [_name(s) for s in scenarios]
    ax.set(xlim=next(iter(scenarios.values()))["domain"], ylim=(n - 0.5, -0.5))
    ax.set_yticks(range(n), labels=names)
    ax.tick_params(axis="y", length=0)
    ax.spines["left"].set_visible(False)
    ax.grid(False)
    unlabelled = []
    for row, (name, plan) in enumerate(scenarios.items()):
        for span in plan["intervals"]:
            left, right, winners = span["lo"], span["hi"], span["winners"]
            color = styles[winners[0]][1] if len(winners) == 1 else plates.INK
            ax.add_patch(Rectangle(
                (left, row - 0.44), right - left, 0.88, facecolor=color, lw=0,
            ))
            if left != plan["domain"][0]:
                ax.vlines(left, row - 0.44, row + 0.44, color="white", lw=0.6)
            text = " / ".join(winners)
            if _fits(ax, text, left, right, 0.88 / n, sheet):
                ax.text(
                    (left + right) / 2, row, text, weight="bold", ha="center", va="center",
                    color="black" if plates._contrast(color) > 0.18 else "white",
                )
            else:
                unlabelled.append(dict(scenario=name, **span))
    return dict(scenarios=scenarios, xlabel=xlabel, unlabelled=unlabelled)


def profile(sheet, ax, x, y, edges, *, xlabel, ylabel, min_n=3):
    """Unweighted slice through actual rows, no smoothing or interpolation.

    Use aligned arrays, not independently filtered columns. Bins are [a,b)
    except the last [a,b]. Raw observations remain visible below min_n. Each
    summary shows median y and the empirical interquartile range at median x,
    not a fitted response at that x or a confidence interval.
    """
    if type(min_n) is not int or min_n < 2:
        raise ValueError("最小支持行数至少为二。")
    if hasattr(getattr(x, "index", None), "equals") and hasattr(getattr(y, "index", None), "equals"):
        if not x.index.equals(y.index):
            raise ValueError("先按对象核对并对齐两列索引。")
    x, y, edges = [np.ma.asarray(a, dtype=float).filled(np.nan) for a in (x, y, edges)]
    if x.ndim != 1 or y.shape != x.shape:
        raise ValueError("横纵变量必须是逐行对齐的一维数据。")
    if (
        edges.ndim != 1 or len(edges) < 2 or not np.isfinite(edges).all()
        or not (np.diff(edges) > 0).all()
    ):
        raise ValueError("请指定严格递增的有限分箱边界。")
    valid = np.isfinite(x) & np.isfinite(y)
    outside = valid & ((x < edges[0]) | (x > edges[-1]))
    keep = valid & ~outside
    x, y = x[keep], y[keep]
    if not len(x):
        raise ValueError("分箱范围内没有共同有效行。")
    _axes(sheet, ax, xlabel, ylabel)
    # One stable sort avoids repeated scans of the entire table per cell.
    order = np.argsort(x, kind="stable")
    x, y = x[order], y[order]
    bounds = np.r_[0, x.searchsorted(edges[1:-1]), len(x)]
    ax.set_xlim(edges[0], edges[-1])
    ax.margins(y=0.11)
    ax.grid(False, axis="x")
    color = sheet.c[0]
    ax.scatter(
        x, y, s=10, color=plates.MUTE, alpha=0.47, linewidths=0,
        rasterized=len(x) > 3500, clip_on=True, zorder=2,
    )
    for cut in edges[1:-1]:
        ax.axvline(cut, color=plates.GUIDE, lw=0.48, ls=(0, (2, 3)), zorder=1)
    bins, unlabelled = [], []
    for i, (lo, hi) in enumerate(zip(bounds[:-1], bounds[1:])):
        count = int(hi - lo)
        left, right = map(float, edges[i:i + 2])
        item = dict(lo=left, hi=right, n=count)
        bins.append(item)
        if count >= min_n:
            mx = float(np.median(x[lo:hi]))
            q1, med, q3 = map(float, np.quantile(y[lo:hi], [0.25, 0.5, 0.75]))
            item.update(x_median=mx, y_median=med, q1=q1, q3=q3)
            ax.vlines(mx, q1, q3, color=color, lw=sheet.lw * 2.3, zorder=3)
            ax.scatter(
                mx, med, s=27, marker="D", facecolors=color, edgecolors="white",
                linewidths=0.7, zorder=4,
            )
        text = f"n={count}"
        if _fits(ax, text, left, right, 0.17, sheet):
            ax.text(
                (left + right) / 2, 0.93, text, transform=ax.get_xaxis_transform(),
                ha="center", va="center", weight="bold",
                color=plates.INK if count >= min_n else plates.MUTE,
            )
        else:
            unlabelled.append(i)
    low, high = ax.get_ylim()
    ax.set_ylim(low, high + 0.17 * (high - low))
    return dict(
        xlabel=xlabel, ylabel=ylabel, min_n=min_n, bins=bins,
        n=len(x), nonfinite=int((~valid).sum()), outside=int(outside.sum()),
        unlabelled=unlabelled,
    )


def witness(sheet, points, *, tag):
    """Identify the same case in multiple panels after limits have been set.

    Each tuple (ax,x,y) gives that case's coordinates in *that* panel.
    Confirm identity from source records before calling. Label placement uses
    the current rendered image; verify again after any change to the layout.
    """
    _name(tag)
    locations = []
    for ax, x, y in points:
        xy = tuple(map(float, (_real(x), _real(y))))
        if ax.figure is not sheet.fig or not ax.viewLim.contains(*xy):
            raise ValueError("标注点必须落在同一图纸各自的显示范围内。")
        locations.append((ax, xy))
    if len(locations) < 2:
        raise ValueError("至少需要两处有相同来源的坐标。")
    canvas = sheet.fig.canvas
    canvas.draw()
    renderer = canvas.get_renderer()
    raster = np.asarray(canvas.buffer_rgba())[:, :, :3]
    scale = renderer.points_to_pixels(1)
    w, h, _ = renderer.get_text_width_height_descent(tag, FontProperties(weight="bold"), False)
    dx, dy = w / 2 + 3 * scale, h / 2 + 3 * scale
    labels = []
    for ax, xy in locations:
        x, y = ax.transData.transform(xy)
        options = []
        for sx, sy in ((1, 1), (-1, 1), (1, -1), (-1, -1), (1, 0), (-1, 0), (0, 1), (0, -1)):
            px, py = sx * (dx + 5 * scale), sy * (dy + 5 * scale)
            left, right = x + px - dx, x + px + dx
            bottom, top = y + py - dy, y + py + dy
            if not (ax.bbox.contains(left, bottom) and ax.bbox.contains(right, top)):
                continue
            region = raster[int(len(raster) - top):int(len(raster) - bottom), int(left):int(right)]
            background = np.asarray(ax.get_facecolor()[:3]) * 255
            ink = float((np.abs(region - background).max(axis=2) > 45).mean())
            options.append((ink, (px / scale, py / scale)))
        if not options:
            raise ValueError("标注无可放置空间，请缩短标注或调整版面。")
        ink, offset = min(options, key=lambda item: item[0])
        labels.append(dict(x=xy[0], y=xy[1], label_ink_fraction=ink))
        ax.scatter(
            *xy, marker="o", s=94, facecolors="none", edgecolors=plates.INK, lw=1.1, zorder=6,
        )
        ax.annotate(
            tag, xy, xytext=offset, textcoords="offset points", weight="bold",
            ha="center", va="center", zorder=7,
            arrowprops=dict(arrowstyle="-", color=plates.INK, lw=0.7, shrinkB=5),
            bbox=dict(facecolor="white", edgecolor="none", pad=0.6),
        )
    return dict(tag=tag, positions=labels)

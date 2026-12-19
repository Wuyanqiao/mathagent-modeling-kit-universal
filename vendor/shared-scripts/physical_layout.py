"""Physical paper constraints shared with exported, standalone plotting scripts."""
from __future__ import annotations

import math
import re


SCHEMA = {
    "type": "object", "additionalProperties": False,
    "properties": {
        "no_in_figure_suptitle": {"type": "boolean"},
        "grid_2x2": {"enum": ["warn", "avoid", "allow"]},
        "minimum_gap_pt": {"type": "number", "minimum": .4, "maximum": 3},
        "column_mm": {"type": ["number", "null"], "minimum": 30, "maximum": 250},
    },
}


def normalize(preset, settings):
    if not isinstance(settings, dict) or settings.keys() - SCHEMA["properties"].keys():
        raise ValueError("visual_profile 仅接受 " + "、".join(SCHEMA["properties"]))
    values = dict(no_in_figure_suptitle=preset in ("cumcm", "cumcm-docx"),
                  grid_2x2="warn", minimum_gap_pt=.8, column_mm=None)
    values.update(settings)
    if type(values["no_in_figure_suptitle"]) is not bool:
        raise ValueError("no_in_figure_suptitle 必须为布尔值。")
    if values["grid_2x2"] not in ("avoid", "warn", "allow"):
        raise ValueError("grid_2x2 只能是 avoid、warn 或 allow。")
    for field in ("minimum_gap_pt", "column_mm"):
        s, x = SCHEMA["properties"][field], values[field]
        if x is None and field == "column_mm":
            continue
        if type(x) not in (int, float) or not s["minimum"] <= x <= s["maximum"]:
            raise ValueError(f"{field} 应介于 {s['minimum']} 与 {s['maximum']}。")
    return values


def _colorbar(ax):
    return getattr(ax, "_colorbar", None) is not None or ax.get_label() == "<colorbar>"


def _matches(a, b, tolerance=1.5):
    return max(abs(i-j) for i, j in zip(a.extents, b.extents)) < tolerance


def panels(fig):
    """Count a twinned axis as one panel. Child axes and insets do not make a single plot a grid."""
    axes = [a for a in fig.axes if a.get_visible() and not _colorbar(a) and (a.axison or a.has_data())]
    result = []
    for ax in axes:
        if any(_matches(ax.bbox, other.bbox) for other in result):
            continue
        if any(other.bbox.contains(*ax.bbox.p0) and other.bbox.contains(*ax.bbox.p1)
               and other.bbox.width * other.bbox.height > 1.2 * ax.bbox.width * ax.bbox.height
               for other in axes):
            continue
        result.append(ax)
    return result


def titles(ax):
    return [t for t in (ax._left_title, ax.title, ax._right_title)
            if t.get_visible() and t.get_text().strip()]


def move_caption(fig, profile, notes):
    """For the kit's renderers only. Preserve long names and counts verbatim in caption notes."""
    fig._mh_visual_profile = profile
    if not profile["no_in_figure_suptitle"]:
        return
    axes = panels(fig)
    for index, ax in enumerate(axes):
        tag = f"({chr(97+index)})" if len(axes) > 1 else ""
        items = titles(ax)
        for i, title in enumerate(items):
            s = re.sub(r"^[a-z]\s{2,}", "", title.get_text().strip())
            if i or not tag or len(s) > 8 or "\n" in s:
                notes.append((tag + " " + s).strip())
                title.set_text(tag if not i else "")
            else:
                title.set_text(f"{tag} {s}")


def _grid(axes, pt):
    if len(axes) != 4:
        return False
    # A ragged 2 by 2 layout can still halve every label.
    boxes = [a.bbox for a in axes]
    for side in ("x0", "y0"):
        x = sorted(getattr(b, side) for b in boxes)
        if x[1]-x[0] > 8*pt or x[3]-x[2] > 8*pt or x[2]-x[1] < 12*pt:
            return False
    return True


def check(fig, profile, renderer, ink=None):
    """Return findings in print points. Does not alter user artists or silently crop labels."""
    findings = []
    panels_all = panels(fig)
    pt = float(renderer.points_to_pixels(1))
    gap = profile["minimum_gap_pt"] * pt

    def add(code, detail, severity="error", **props):
        findings.append(dict(code=code, detail=detail, severity=severity, **props))

    if profile["column_mm"] and fig.get_figwidth() * 25.4 > profile["column_mm"] + .05:
        add("column_width", "画布宽于确认的印刷栏宽，需在目标宽度重排。")
    if profile["grid_2x2"] != "allow" and _grid(panels_all, pt):
        add("grid_2x2", "四格等权缩印风险。先尝试一主两辅或去掉不改变判断的面板。",
            "warning" if profile["grid_2x2"] == "warn" else "error")
    if profile["no_in_figure_suptitle"]:
        title = getattr(fig, "_suptitle", None)
        if title and title.get_visible() and title.get_text().strip():
            add("figure_title", "总标题请移到图外题注。")
        seen = set()
        for ax in fig.axes:
            if not ax.get_visible():
                continue
            for item in titles(ax):
                title = item.get_text().strip()
                m = re.fullmatch(r"(?:\([a-zA-Z]\)|（[a-zA-Z]）)[ \t]*([^\n]{0,8})", title)
                if (len(panels_all) < 2 or not m or ax not in panels_all
                        or title[1].lower() in seen):
                    add("panel_title", "单图用图外题注，多图保留唯一 (a) 角标和至多八字短名。", title=title[:50])
                else:
                    seen.add(title[1].lower())

    def labels(axis):
        # Locators commonly return an extra tick beyond both ends. Matplotlib
        # leaves these Text objects visible but never draws them. A twinned
        # axis can also have a hidden parent with individually visible children.
        if not axis.get_visible():
            return []
        lo, hi = sorted(axis.get_view_interval())
        tol = (hi - lo) * 1e-12
        ticks = [tick for tick in (*axis.get_major_ticks(), *axis.get_minor_ticks())
                 if tick.get_visible() and lo - tol <= tick.get_loc() <= hi + tol]
        items = [axis.label, axis.offsetText]
        items.extend(label for tick in ticks for label in (tick.label1, tick.label2))
        return [t for t in items if t.get_visible() and t.get_text().strip()]

    def ink_bounds(label):
        if ink and label in ink:
            return ink[label]
        return label.get_window_extent(renderer)

    active = [a for a in fig.axes if a.get_visible() and a.axison and a.name == "rectilinear"]
    groups = {a: labels(a.xaxis) + labels(a.yaxis) for a in active}
    for a in active:
        bar = _colorbar(a)
        if not bar and not any(b != a and _matches(a.bbox, b.bbox) for b in active):
            continue
        code = "colorbar_intrusion" if bar else "twin_axis_intrusion"
        for b in active:
            if b == a or _matches(a.bbox, b.bbox) or a.bbox.overlaps(b.bbox):
                continue
            inner = b.bbox.padded(-.25 * pt)
            for label in groups[a]:
                box = ink_bounds(label)
                name = label.get_text()[:35]
                if box.overlaps(inner):
                    add(code, f"轴标签「{name}」侵入相邻绘图区，需扩大面板间距。")
                elif any(box.padded(gap).overlaps(ink_bounds(t)) for t in groups[b]):
                    add(code, f"「{name}」与相邻坐标轴文字间距不足。")
    return findings


def oblique_overlap(a, b, tolerance=0.0):
    """Separating axes for two oriented text strips (x, y, direction, length, top, bottom)."""
    def corners(t):
        x, y, (u, v), length, top, bottom = t
        return [(x + s*u - h*v, y + s*v + h*u) for h in (top, bottom) for s in (0, length)]
    aa, bb = corners(a), corners(b)
    for u, v in (a[2], b[2]):
        for dx, dy in ((u, v), (-v, u)):
            proj_a = [dx*x + dy*y for x, y in aa]
            proj_b = [dx*x + dy*y for x, y in bb]
            if min(max(proj_a), max(proj_b)) - max(min(proj_a), min(proj_b)) <= tolerance:
                return False
    return True

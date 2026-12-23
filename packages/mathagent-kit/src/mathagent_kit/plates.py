"""Draw at the paper's physical scale. Every comparison has a stated estimand.

The design decision belongs to lens/studio. This module is also a Python API
for bespoke plates. It never executes a supplied script, fits a predictive
model, imputes a gap, or infers a confidence level.
"""

from __future__ import annotations

from contextlib import contextmanager
from itertools import combinations
import math

import matplotlib as mpl
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure
from matplotlib.lines import Line2D
from matplotlib.ticker import MaxNLocator, FuncFormatter
import numpy as np
import pandas as pd

from . import gallery

INK = "#172935"
MUTE = "#495D6B"
GUIDE = "#97A8B3"
MARK = ("o", "^", "s", "D", "P", "v", "X", "<")
STROKE = ("-", (0, (4, 2)), (0, (1.5, 1.5)), "-.")
DESIGNS = gallery.DESIGNS


def _mix(c, other, weight):
    return mpl.colors.to_hex(
        (1 - weight) * np.array(mpl.colors.to_rgb(c)) + weight * np.array(mpl.colors.to_rgb(other))
    )


def _contrast(c):
    rgb = np.array(mpl.colors.to_rgb(c))
    return float(
        np.dot(
            np.where(rgb <= 0.04045, rgb / 12.92, ((rgb + 0.055) / 1.055) ** 2.4),
            [0.2126, 0.7152, 0.0722],
        )
    )


def _font(zh):
    import matplotlib.font_manager as fm

    available = {f.name for f in fm.fontManager.ttflist}
    latin = next(f for f in ("Arial", "Liberation Sans", "DejaVu Sans") if f in available)
    east = next(
        (
            f
            for f in (
                "Noto Sans CJK SC",
                "Source Han Sans SC",
                "Microsoft YaHei",
                "SimHei",
                "PingFang SC",
                "WenQuanYi Zen Hei",
            )
            if f in available
        ),
        None,
    )
    if zh and not east:
        raise ValueError("当前无可用中文字体，请指定已安装的中文字体环境后重新绘制。")
    return [latin] + ([east] if east else [])


@contextmanager
def drawing(theme):
    """Confine typography to this rendering, including savefig."""
    size = theme["font_pt"]
    family = theme["family"]
    grid = theme["grid"]
    frame = theme["frame"]
    with mpl.rc_context(
        {
            # Hosts can have a journal theme already loaded (including
            # use_mathtext=True which prints literal markup in plain labels).
            **{
                k: v
                for k, v in mpl.rcParamsDefault.items()
                if not k.startswith(("backend", "interactive", "toolbar", "webagg", "tk."))
            },
            "font.family": _font(theme["lang"] == "zh"),
            "font.size": size,
            "text.color": INK,
            "text.usetex": False,
            "text.parse_math": False,
            "axes.unicode_minus": True,
            "pdf.fonttype": 42,
            "svg.fonttype": "none",
            "savefig.bbox": None,
            "figure.autolayout": False,
            "figure.constrained_layout.use": False,
            "axes.linewidth": 0.85 if family in ("bold_edge", "crisp_dark") else 0.55,
            "axes.labelcolor": INK,
            "axes.labelsize": size + 0.55,
            "axes.labelpad": 4,
            "axes.edgecolor": (
                INK if family == "crisp_dark" else GUIDE if family == "minimal_bare" else MUTE
            ),
            "axes.spines.top": frame,
            "axes.spines.right": frame,
            "axes.axisbelow": True,
            "axes.facecolor": theme["background"],
            "figure.facecolor": "white",
            "savefig.facecolor": "white",
            "axes.grid": bool(grid),
            "axes.grid.axis": grid or "y",
            "grid.linestyle": (0, (2.5, 2.5)),
            "grid.linewidth": 0.45,
            "grid.color": "#CFD9DE",
            "legend.frameon": theme["legend"],
            "legend.fancybox": False,
            "legend.fontsize": size,
            "legend.edgecolor": "#C9D3DB",
            "legend.framealpha": 1,
            "lines.solid_capstyle": "round",
            "lines.linewidth": theme["line_pt"],
            "xtick.top": frame,
            "ytick.right": frame,
            **{
                f"{d}tick.{k}": v
                for d in "xy"
                for k, v in (
                    ("color", MUTE),
                    ("labelsize", size),
                    ("major.size", 2.5),
                    ("major.width", 0.55),
                    ("direction", "in" if frame else "out"),
                )
            },
        }
    ):
        yield


def theme_for(answers, width_mm, *, workspace=None):
    from . import visual_profile
    r = gallery.renderer()
    profile = visual_profile.from_spec(answers)
    family = answers.get("figure_style_family") or "auto"
    choice = answers.get("figure_style", "academic")
    if choice in (*r.STYLE_FAMILIES, "nature"):
        family = choice
    if family == "auto":
        family = "soft_grid"
    custom = answers.get("figure_style_custom") or {}
    if family == "nature" and set(custom) - {"grid", "lw"}:
        raise ValueError("Nature 版式只开放网格和线宽。")
    for dim, value in custom.items():
        if value not in gallery.style_dimensions().get(dim, []):
            raise ValueError(f"未知版式参数 {dim}={value}")
    style = r._knobs_from_custom(
        custom, base=r.STYLE_FAMILIES["clean_open" if family == "nature" else family]
    )
    palette = answers.get("figure_palette", "auto_cns")
    pid, colors = r._resolve_named_palette(palette, answers, workspace=workspace)
    if not colors or len(set(map(str.lower, colors))) < 2:
        raise ValueError("需要至少两种可区分的颜色。")
    width = float(width_mm)
    if profile["column_mm"] and width > profile["column_mm"] + .05:
        raise ValueError("超过指定栏宽上限。")
    if not 55 <= width <= 250:
        raise ValueError("请核实图宽，自动排版支持 55–250 mm。")
    lang = answers.get("figure_language")
    if lang not in ("en", "zh"):
        lang = answers.get("language") or answers.get("lang") or "en"
    size = 7.3 if family == "nature" else 8.3
    return dict(
        width_mm=width,
        visual_profile=profile,
        family=family,
        palette=pid,
        colors=list(colors),
        frame=style["tick_tr"],
        grid=(style["grid"] or {}).get("axis"),
        legend=style["legend_frame"],
        background=mpl.colors.to_hex(style.get("facecolor", "white")),
        font_pt={"small": 7.2, "medium": 8.3, "large": 9.5}.get(custom.get("font"), size),
        line_pt=round(style["lw"] * (0.5 if family == "nature" else 0.72), 2),
        single=answers.get("figure_layout") == "single_panel_only",
        lang="zh" if str(lang).startswith("zh") else "en",
    )


def _limits(a, pad=0.07):
    lo, hi = float(np.nanmin(a)), float(np.nanmax(a))
    margin = (hi - lo or abs(lo) or 1) * pad
    return lo - margin, hi + margin


def _num(a):
    return f"{float(a):.3g}"


def _classes(df, g, b):
    if not g:
        return [("", df)]
    obs = list(df[g].dropna().unique())
    order = b.get("order") or sorted(obs, key=str)
    if len(set(map(str, order))) != len(order) or set(map(str, order)) != set(map(str, obs)):
        raise ValueError("分组顺序必须与有效组相同。")
    return [(str(k), df[df[g].astype(str) == str(k)]) for k in order]


class Sheet:
    """Shared physical grid, axis labels, swatches and a machine-readable caption."""

    def __init__(self, b, theme):
        self.b, self.t = b, theme
        self.full = not theme["single"]
        self.w = theme["width_mm"]
        self.narrow = self.w < 135
        self.fs = theme["font_pt"]
        self.lw = theme["line_pt"]
        self.c = theme["colors"]
        self.facts = {}
        self.notes = []

    def tr(self, en, zh):
        return zh if self.t["lang"] == "zh" else en

    def label(self, key):
        label = self.b.get("labels", {}).get(key, str(key).replace("_", " ").capitalize())
        unit = self.b.get("units", {}).get(key)
        return f"{label} ({unit})" if unit else label

    def canvas(self, height):
        self.h = height
        self.fig = Figure(figsize=(self.w / 25.4, self.h / 25.4), dpi=150)
        FigureCanvasAgg(self.fig)
        return self.fig

    def axis(self, left, top, width, height):
        return self.fig.add_axes(
            [left / self.w, 1 - (top + height) / self.h, width / self.w, height / self.h]
        )

    def title(self, ax, number, text):
        prefix = "abcd"[number] + "   " if self.full else ""
        ax.set_title(prefix + text, loc="left", weight="bold", size=self.fs + 1.0, pad=7.5, color=INK)

    def sections(self, left_title, right_title, *, ratio=0.6, legend=False, tall=0):
        top = 11 + 6 * legend
        height = min(72, max(49, self.w * 0.37)) + tall
        if self.full and self.narrow:
            self.canvas(top + 2 * height + 44)
            a = self.axis(18, top, self.w - 23, height)
            b = self.axis(18, top + height + 28, self.w - 23, height)
        else:
            self.canvas(top + height + 16)
            width = self.w - 23
            a = self.axis(18, top, (width - 22) * ratio if self.full else width, height)
            b = (
                self.axis(40 + (width - 22) * ratio, top, (width - 22) * (1 - ratio), height)
                if self.full
                else None
            )
        for i, (ax, name) in enumerate(((a, left_title), (b, right_title))):
            if ax is not None:
                self.title(ax, i, name)
                ax.xaxis.set_major_locator(MaxNLocator(nbins=5 if i == 0 else 4))
                ax.yaxis.set_major_locator(MaxNLocator(nbins=6))
        return a, b

    def key(self, names, colors, markers, *, lines=False):
        handles = [
            Line2D(
                [],
                [],
                marker=m,
                markersize=4.8,
                linestyle=STROKE[i % 4] if lines else "none",
                color=c,
                markeredgecolor=INK,
                markeredgewidth=0.35,
                label=str(n),
            )
            for i, (n, c, m) in enumerate(zip(names, colors, markers))
        ]
        self.fig.legend(
            handles=handles,
            ncol=len(handles),
            loc="upper center",
            handlelength=1.65 if lines else 1.0,
            columnspacing=1.65,
            handletextpad=0.5,
            bbox_to_anchor=(0.5, 1 - 0.8 / self.h),
            borderaxespad=0,
            borderpad=0.35,
        )

    def swatch(self, name, i):
        fixed = self.b.get("color_order", {})
        i = fixed.get(name, i)
        if type(i) is not int or not 0 <= i < len(self.c):
            raise ValueError("分组色不足或 color_order 越界，请核对色卡与类别。")
        return self.c[i]

    def rows(self, frame, *columns):
        sub = (
            frame[list(dict.fromkeys(k for k in columns if k))]
            .replace([np.inf, -np.inf], np.nan)
            .dropna()
        )
        if sub.empty:
            raise ValueError("所选字段没有共同有效行。")
        self.facts.update(n=len(sub), omitted=len(frame) - len(sub))
        return sub

    def dots(self, ax, x, y, color, marker="o", *, area=17, alpha=0.8, z=3):
        # Collapse exact ties, preserving the count through area.
        points, counts = np.unique(np.column_stack((x, y)), axis=0, return_counts=True)
        if counts.max() > 1:
            self.facts["max_coincident"] = max(self.facts.get("max_coincident", 1), int(counts.max()))
        ax.scatter(
            *points.T,
            s=area * counts,
            marker=marker,
            color=color,
            edgecolors=INK if _contrast(color) > 0.38 else "white",
            linewidths=0.4,
            alpha=alpha,
            zorder=z,
            rasterized=len(points) > 3500,
        )


def _bands(x, y, bins):
    groups = pd.qcut(np.asarray(x), bins, duplicates="drop")
    for level in groups.categories:
        keep = groups == level
        if keep.any():
            yield np.asarray(x)[keep], np.asarray(y)[keep]


def _xscale(s, a, x):
    if s.b.get("x_scale") == "log":
        if min(x) <= 0:
            raise ValueError("对数坐标需要全部为正，不能删掉非正样本。")
        a.set_xscale("log")
        a.set_xlim(np.exp(_limits(np.log(x))))
        steps = np.geomspace(min(x), max(x), 5)
        ticks = sorted(set(float(f"{v:.2g}") for v in steps))
        a.set_xticks(ticks, [f"{v:g}" for v in ticks])
        a.xaxis.set_minor_formatter(mpl.ticker.NullFormatter())
        a.set_xlabel(a.get_xlabel() + s.tr(", log scale", "，对数轴"))


def _conditional(s, a, side, x, y, xlabel, ylabel, *, residual=False):
    a.set(xlabel=xlabel, ylabel=ylabel, xlim=_limits(x), ylim=_limits(np.r_[y, 0] if residual else y))
    if residual:
        a.axhline(0, lw=0.85, ls="--", color=MUTE, zorder=1)
    s.dots(a, x, y, s.c[0], area=17 if len(x) < 180 else 13, alpha=0.68 if len(x) < 500 else 0.36)
    _xscale(s, a, x)
    groups = list(_bands(x, y, min(5, len(x) // 10)))
    triples, ns = [], []
    disclosure = []
    for i, (xs, ys) in enumerate(groups):
        ns.append(len(xs))
        q1, md, q3 = np.quantile(ys, [0.25, 0.5, 0.75])
        mid = np.median(xs)
        triples.append([float(mid), float(q1), float(md), float(q3)])
        if len(xs) >= 10:
            a.plot([mid, mid], [q1, q3], color=INK, lw=1.1, zorder=4)
            a.scatter([mid], [md], marker="D", s=34, edgecolor=INK, lw=0.6, color=s.c[1], zorder=5)
        if side is None:
            continue
        v = np.abs(ys) if residual else ys
        low, q, median, p, hi = np.quantile(v, [0.1, 0.25, 0.5, 0.75, 0.9])
        disclosure.append([float(k) for k in (low, q, median, p, hi)])
        if residual or len(xs) < 10:
            yy = i + ((np.arange(len(v)) * 0.618 + 0.5) % 1 - 0.5) * 0.48
            side.scatter(np.sort(v), yy, c=s.c[0], alpha=0.72, s=13, lw=0.4, ec="white", zorder=3)
        if len(xs) >= 10:
            if not residual:
                side.plot([low, hi], [i, i], lw=1.0, color=INK, zorder=2, marker="|", markersize=5)
            side.plot(
                [q, p],
                [i, i],
                lw=4 if not residual else 1.1,
                color=s.c[0] if not residual else INK,
                zorder=4,
            )
            side.scatter(median, i, marker="D", s=31, color=s.c[1], ec=INK, lw=0.6, zorder=5)
    bounds = [[float(np.min(xs)), float(np.max(xs))] for xs, _ in groups]
    s.facts.update(x_rank_n=ns, x_rank_support=bounds, x_median_and_y_quartiles=triples)
    if residual:
        for previous, following in zip(bounds, bounds[1:]):
            a.axvline((previous[1] + following[0]) / 2, color=GUIDE, ls=(0, (3, 3)), lw=0.6, zorder=0)
        s.notes.append(
            s.tr(
                "Vertical rules separate observed bins. Diamond x positions are within-bin medians.",
                "竖虚线分隔样本组，菱形横坐标为组内中位数。",
            )
        )
    if side is not None:
        s.facts["right_decile_quartile_summary"] = disclosure
        side.grid(False)

        # Keep the entire scale in one notation. Never mix group ordinals
        # with ranges because a single bound has one extra digit.
        label_pt = max(6.5, s.fs - 0.9)
        capacity = math.floor((14 if s.narrow else 17.5) * 72 / 25.4 / (label_pt * 0.54))
        spans = [f"Q{i+1}" for i in range(len(bounds))]
        for digits in range(int(np.max(np.abs(bounds)) < 100), 4):
            rounded = np.round(bounds, digits)
            if (rounded[:, 0] >= rounded[:, 1]).any() or (rounded[1:, 0] <= rounded[:-1, 1]).any():
                continue
            labels = [f"{low:.{digits}f}–{high:.{digits}f}" for low, high in bounds]
            if max(map(len, labels)) <= capacity:
                spans = labels
            break
        s.facts["x_rank_labels"] = spans

        side.tick_params(axis="y", labelsize=label_pt, length=0, pad=4)
        side.set(
            yticks=range(len(groups)),
            yticklabels=[f"{label}\nn={n}" for label, n in zip(spans, ns)],
            ylim=(len(groups) - 0.38, -0.62),
            xlabel=s.tr("Absolute error", "绝对误差") if residual else ylabel,
        )
        if residual:
            unit = s.b.get("units", {}).get(s.b["actual"])
            if unit:
                side.set_xlabel(side.get_xlabel() + " (" + unit + ")")
            side.set_xlim(0, max(abs(y)) * 1.08 or 1)
        else:
            side.margins(x=0.12)
            if s.t["grid"] == "both":
                side.grid(True, axis="x", color="#D2DCE2", lw=0.45, ls="--")
        s.notes.append(
            s.tr(
                "Rows show ascending x groups, labelled by rounded observed ranges or rank. "
                + (
                    "Dots in b are absolute errors."
                    if residual
                    else "Outer ticks span the 10th–90th percentiles in b."
                ),
                "按横轴升序，标实际取值范围的近似值或组序。"
                + ("b 中散点为绝对误差。" if residual else "b 中外侧短线表示 10% 与 90% 分位数。"),
            )
        )
    s.notes.append(
        s.tr(
            "Equal-frequency x bins, ties kept together. Diamonds show medians and bars show the middle 50% for n ≥ 10.",
            "按横轴分位分组，同值不拆。各组满 10 个样本才叠加中位数菱形与四分位距。",
        )
    )


def _association(s, frame, calibration=False):
    b = s.b
    x, y, g = (b["predicted"], b["actual"], None) if calibration else (b["x"], b["y"], b.get("group"))
    df = s.rows(frame, x, y, g)
    xx, yy = df[x].to_numpy(float), df[y].to_numpy(float)
    xlabel, ylabel = s.label(x), s.label(y)
    if calibration:
        yy = yy - xx
        ylabel = s.tr("Observed − predicted", "观测值 − 预测值")
        if b.get("units", {}).get(y):
            ylabel += " (" + b["units"][y] + ")"
        s.facts.update(mae=float(np.mean(abs(yy))), bias=float(yy.mean()))
    if (
        not g
        and len(xx) >= 20
        and len(np.unique(xx)) >= 3
        and len(list(_bands(xx, yy, min(5, len(xx) // 10)))) >= 2
    ):
        a, c = s.sections(
            (
                s.tr("Residuals by prediction", "残差与预测水平")
                if calibration
                else s.tr("Observed relationship", "观测关系")
            ),
            (
                s.tr("Error by prediction bin", "各预测分组绝对误差")
                if calibration
                else s.tr("Within-bin quantiles", "各组分位范围")
            ),
            ratio=0.58,
        )
        _conditional(s, a, c, xx, yy, xlabel, ylabel, residual=calibration)
        return
    groups = _classes(df, g, b)
    zoom = None
    # Choose two group envelopes with the largest count of observations in
    # their intersection. Never describe an envelope as classification error.
    for (na, da), (nb, db) in combinations(groups, 2):
        bounds = [(max(da[k].min(), db[k].min()), min(da[k].max(), db[k].max())) for k in [x, y]]
        if any(l >= h for l, h in bounds):
            continue
        mask = df[x].between(*bounds[0]) & df[y].between(*bounds[1])
        counts = {name: int(mask.loc[part.index].sum()) for name, part in groups}
        score = counts[na] + counts[nb]
        if min(counts[na], counts[nb]) and (zoom is None or score > zoom[0]):
            zoom = (score, bounds, counts, na, nb)
    if not g:
        s.full = False
    a, c = s.sections(
        s.tr("Joint observations", "联合观测") if not calibration else s.tr("Residuals", "预测残差"),
        s.tr("Shared range", "共同取值区间") if zoom else s.tr("Empirical distribution", "经验分布"),
        ratio=0.565,
        legend=bool(g),
    )
    if calibration:
        a.axhline(0, lw=0.8, color=MUTE, ls="--")
    a.set(
        xlabel=xlabel, ylabel=ylabel, xlim=_limits(xx), ylim=_limits(np.r_[yy, 0] if calibration else yy)
    )
    _xscale(s, a, xx)
    names, colors = [], []
    for i, (name, part) in enumerate(groups):
        color = s.swatch(name, i)
        names.append(f"{name}  (n={len(part)})")
        colors.append(color)
        xv = part[x].to_numpy(float)
        yv = part[y].to_numpy(float) - (xv if calibration else 0)
        s.dots(a, xv, yv, color, MARK[i], area=17, alpha=0.83)
        if c is not None:
            if zoom:
                xb, yb = zoom[1]
                mask = (xv >= xb[0]) & (xv <= xb[1]) & (yv >= yb[0]) & (yv <= yb[1])
                if mask.any():
                    s.dots(c, xv[mask], yv[mask], color, MARK[i], area=28)
            else:
                _ecdf(c, yv, color, i, _limits(yy))
    if g:
        s.key(names, colors, MARK)
    if c is not None and zoom:
        _, (xb, yb), counts, na, nb = zoom
        from matplotlib.patches import Rectangle

        a.add_patch(
            Rectangle(
                (xb[0], yb[0]),
                xb[1] - xb[0],
                yb[1] - yb[0],
                ls="--",
                lw=0.9,
                fill=False,
                ec=INK,
                zorder=6,
            )
        )
        c.set(xlabel=xlabel, ylabel=ylabel, xlim=_limits(xb, 0.16), ylim=_limits(yb, 0.17))
        _xscale(s, c, np.asarray(xb))
        # Shared coordinates need an explicit mark: paint order must not hide the other class.
        sets = [set(zip(part[x], part[y])) for name, part in groups if name in (na, nb)]
        shared = sorted(sets[0] & sets[1])
        if shared:
            # An opaque white keyline keeps the front symbol visible in gray.
            for idx, (name, part) in enumerate(groups):
                if name in (na, nb):
                    size = [28 * ((part[x] == a0) & (part[y] == a1)).sum() for a0, a1 in shared]
                    rank = 1 if name == na else 0
                    c.scatter(
                        *zip(*shared),
                        s=size,
                        marker=MARK[idx],
                        c=colors[idx],
                        lw=0.7,
                        edgecolors="white",
                        zorder=4 + rank,
                    )
            c.scatter(*zip(*shared), s=125, facecolor="none", edgecolor=INK, lw=0.9, zorder=6)
            if len(shared) == 1:
                x0, y0 = shared[0]
                # Put the coordinate in the header rail, away from all symbols.
                counts_here = {
                    n: int(((v[x] == x0) & (v[y] == y0)).sum()) for n, v in groups if n in (na, nb)
                }
                s.facts["at_shared_point"] = counts_here
                c.set_title(
                    f"({_num(x0)}, {_num(y0)})", loc="right", pad=7.5, color=MUTE, size=s.fs - 0.25
                )
                s.notes.append(
                    s.tr("Counts at ring in legend order", "圈内各类别数按图例顺序为")
                    + "  "
                    + ", ".join(f"{n} {v}" for n, v in counts_here.items())
                )
                if not s.narrow:
                    for j, nm in enumerate(counts_here):
                        idx = next(i for i, (n, _) in enumerate(groups) if n == nm)
                        c.plot(
                            [0.55 + 0.22 * j],
                            [1.13],
                            transform=c.transAxes,
                            clip_on=False,
                            marker=MARK[idx],
                            color=colors[idx],
                            ms=4,
                            ls="none",
                            mec=INK,
                            mew=0.3,
                        )
                        c.text(
                            0.59 + 0.22 * j,
                            1.13,
                            "×" + str(counts_here[nm]),
                            transform=c.transAxes,
                            va="center",
                            size=s.fs - 0.6,
                        )
            s.facts["shared_coordinates"] = _as_list(shared)
            s.notes.append(
                s.tr("Rings indicate exact cross-group coincidences.", "空心圆圈标出两组完全重合的位置。")
            )
        s.facts.update(
            window={x: list(map(float, xb)), y: list(map(float, yb))}, counts=counts, groups=[na, nb]
        )
        s.notes.append(
            s.tr(
                "Detail shows observations inside intersecting group ranges on both axes, not classification errors.",
                "局部窗口为两组沿双轴取值范围的交集，窗口内样本不能当作错分个数。",
            )
        )
    elif c is not None:
        c.set(xlabel=ylabel, ylabel=s.tr("Cumulative fraction", "累计比例"), ylim=(0, 1.02))


def _frontier(s, frame):
    b = s.b
    x, y = b["x"], b["y"]
    df = s.rows(frame, x, y)
    xa, ya = df[x].to_numpy(float), df[y].to_numpy(float)
    dx, dy = b["directions"]
    if {dx, dy} - {"min", "max"}:
        raise ValueError("前沿需要两个显式目标方向。")
    sx = xa * (1 if dx == "max" else -1)
    sy = ya * (1 if dy == "max" else -1)
    best = -np.inf
    good = np.zeros(len(xa), bool)
    for j in np.lexsort((-sy, -sx)):
        if sy[j] > best:
            good[j] = True
            best = sy[j]
            last_x = sx[j]
        elif sy[j] == best and sx[j] == last_x:
            good[j] = True
    values = sorted(set(xa))
    repeat = [k for k in values if (xa == k).sum() > 1]
    tied = len(repeat) > 0 and len(repeat) <= 12
    Pareto = np.unique(np.column_stack((xa[good], ya[good])), axis=0)
    if not tied and len(Pareto) < 2:
        s.full = False
    a, c = s.sections(
        s.tr("Observed frontier", "观测非支配前沿"),
        s.tr("Repeated x levels", "同一横坐标的波动") if tied else s.tr("Trade-offs", "相邻方案权衡"),
        ratio=0.545,
        legend=True,
    )
    arrow = lambda goal: " ↑" if goal == "max" else " ↓"
    a.set(
        xlabel=s.label(x) + arrow(dx),
        ylabel=s.label(y) + arrow(dy),
        xlim=_limits(xa, 0.09),
        ylim=_limits(ya, 0.1),
    )
    faint = _mix(s.c[0], "white", 0.15)
    if (~good).any():
        s.dots(a, xa[~good], ya[~good], faint, area=24)
    s.dots(a, xa[good], ya[good], s.c[1], "D", area=39, alpha=1, z=5)
    # Step goes along the dominated orthant. No continuous feasible frontier is assumed.
    a.step(*Pareto.T, where="pre" if dx == "max" else "post", ls="--", c=MUTE, lw=0.75, zorder=2)
    if len(xa) <= 50 and not s.narrow:
        coords, counts = np.unique(np.column_stack([xa, ya]), axis=0, return_counts=True)
        if 1 <= sum(counts > 1) <= 4:
            for (xv, yv), n in zip(coords, counts):
                if n > 1:
                    to_left = (xv - xa.min()) > 0.8 * np.ptp(xa)
                    a.annotate(
                        f"×{n}",
                        (xv, yv),
                        xytext=(-6 if to_left else 6, 0),
                        textcoords="offset points",
                        ha="right" if to_left else "left",
                        va="center",
                        size=s.fs - 0.6,
                        color=INK,
                    )
    s.key(
        [
            s.tr("Dominated", "被支配") + f"  (n={(~good).sum()})",
            s.tr("Non-dominated", "非支配") + f"  (n={good.sum()})",
        ],
        [faint, s.c[1]],
        ["o", "D"],
    )
    if len(Pareto) <= 5 and len(Pareto) > 1 and np.min(np.diff(Pareto[:, 0])) > np.ptp(xa) * 0.11:
        a.set_xticks(Pareto[:, 0])
        lo, hi = a.get_ylim()
        a.set_ylim(lo - 0.07 * (hi - lo), hi + 0.07 * (hi - lo))
        for xv, yv in Pareto:
            a.annotate(
                _num(yv),
                (xv, yv),
                xytext=(0, 8 if dy == "max" else -8),
                textcoords="offset points",
                ha="center",
                va="bottom" if dy == "max" else "top",
                size=s.fs - 0.3,
                color=INK,
                weight="bold",
            )
    s.facts.update(frontier=_as_list(Pareto), efficient_n=int(good.sum()), directions=[dx, dy])
    s.notes.append(
        s.tr(
            "Arrows denote preferred directions. Dashed steps delimit dominance among observations only.",
            "箭头指向更优方向。虚阶梯线只界定已观测点的支配范围。",
        )
    )
    if c is None:
        return
    if tied:
        scale = sorted(set(Pareto[:, 0]).union(repeat))
        use_numeric = len(scale) <= 7 and len(scale) > 1 and np.min(np.diff(scale)) >= 0.082 * np.ptp(xa)
        c.set(
            xlabel=s.label(x),
            ylabel=(
                s.tr("Range", "极差") + " (" + s.tr("percentage points", "百分点") + ")"
                if b.get("units", {}).get(y) == "%"
                else s.tr("Range of ", "极差 · ") + s.label(y)
            ),
            xticks=range(len(repeat)),
            xticklabels=list(map(_num, repeat)),
        )
        c.set_xlim(-0.6, len(repeat) - 0.4)
        if use_numeric:
            a.set_xticks(scale)
            c.set(xticks=scale, xticklabels=list(map(_num, scale)), xlim=a.get_xlim())
        spans = []
        for i, k in enumerate(repeat):
            if use_numeric:
                i = k
            yy = ya[xa == k]
            span = float(np.ptp(yy))
            spans.append([float(k), len(yy), span])
            c.plot([i, i], [0, span], c=s.c[0], lw=2.5)
            c.scatter([i], [span], s=32, color=s.c[0], zorder=3, edgecolor=INK, lw=0.4)
            c.annotate(
                f"n={len(yy)}",
                (i, span),
                xytext=(0, 6),
                textcoords="offset points",
                ha="center",
                color=MUTE,
                size=s.fs - 0.4,
            )
        c.set_ylim(-0.025 * max(1e-6, max(k[2] for k in spans)), 1.23 * (max(k[2] for k in spans) or 1))
        s.facts["repeated_x_n_range"] = spans
        s.notes.append(
            s.tr(
                "Right panel uses repeated settings only. Ranges depend on sample size.",
                "第二面板仅含重复设置，极差受样本数影响。",
            )
        )
    else:
        diffs = np.abs(np.diff(Pareto, axis=0))
        s.dots(c, *diffs.T, s.c[0], area=24)
        c.set(xlabel="|Δ| " + s.label(x), ylabel="|Δ| " + s.label(y))
        s.facts["absolute_steps"] = _as_list(diffs)


def _as_list(array):
    return np.asarray(array, dtype=float).tolist()


def _diverging(s):
    return mpl.colors.LinearSegmentedColormap.from_list(
        "signed", [s.c[0], "#FCFBF6", s.c[1]]
    ).with_extremes(bad="#C2C9D1")


def _season(s, frame):
    b = s.b
    year, slot, y = b["time"], b["x"], b["y"]
    data = s.rows(frame, year, slot, y)
    vals = data.pivot(index=slot, columns=year, values=y)

    def full(seq):
        if max(seq) - min(seq) > 400 or not all(float(v).is_integer() for v in seq):
            raise ValueError("请按连续整数周期分段绘制。")
        return range(int(min(seq)), int(max(seq)) + 1)

    if b.get("monthly") and not frame[slot].dropna().isin(range(1, 13)).all():
        raise ValueError("月份必须为 1 到 12 的整数。")
    vals = vals.reindex(
        index=range(1, 13) if b.get("monthly") else full(vals.index), columns=full(vals.columns)
    )
    vals = vals.sub(vals.mean(axis=1), axis=0)
    z = vals.to_numpy(dtype=float)
    seq = z.T.ravel()
    n, m = z.shape
    peak = int(np.nanargmax(seq))
    # Longest strictly positive contiguous run. Missing observations split runs.
    edges = np.diff(np.r_[0, (seq > 0).astype(int), 0])
    spans = list(zip(np.where(edges == 1)[0], np.where(edges == -1)[0]))
    if not spans:
        raise ValueError("没有正距平，无法构造峰值窗口。")
    top = max(spans, key=lambda t: t[1] - t[0])
    segment = next(t for t in spans if t[0] <= peak < t[1])

    def date(k):
        return f"{vals.columns[k//n]}/{vals.index[k%n]:02d}"

    months = list(vals.index) == list(range(1, 13)) and b.get("monthly") is True
    s.facts.update(
        peak_at=date(peak),
        peak=float(seq[peak]),
        positive_run=int(segment[1] - segment[0]),
        longest=int(top[1] - top[0]),
        longest_start=date(top[0]),
        missing=int(np.isnan(seq).sum()),
    )
    if s.full and s.narrow:
        height = 160
    else:
        height = 106 if s.full else 66
    s.canvas(height)
    left = 16
    a = s.axis(left, 12, s.w - 42, 39)
    s.title(a, 0, s.tr("Seasonal departures", "分期距平"))
    limit = float(np.nanmax(abs(seq)))
    im = a.pcolormesh(
        np.arange(m + 1) - 0.5,
        np.arange(n + 1) - 0.5,
        z,
        cmap=_diverging(s),
        vmin=-limit,
        vmax=limit,
        edgecolor="none",
        antialiased=False,
    )
    a.grid(False)
    a.invert_yaxis()
    a.spines[:].set_visible(False)
    a.tick_params(length=0)
    step = max(1, int(np.ceil(m / ((s.w - 42) / 13))))
    if step in (6, 7, 8, 9):
        step = 10
    year_ticks = [i for i, v in enumerate(vals.columns) if v % step == 0]
    ticks = year_ticks
    a.set_xticks(ticks, [str(vals.columns[i]) for i in ticks])
    ticks = np.arange(0, n, max(1, int(np.ceil(n / 6))))
    import calendar

    a.set_yticks(
        ticks,
        [
            (
                calendar.month_abbr[i + 1]
                if months and s.t["lang"] == "en"
                else f"{vals.index[i]}月" if months else str(vals.index[i])
            )
            for i in ticks
        ],
    )
    if not months:
        a.set_ylabel(s.label(slot))
    # A thin outline identifies the peak even in a monochrome print.
    a.scatter(peak // n, peak % n, s=42, marker="s", edgecolors=INK, facecolors="none", lw=1.15)
    if (s.w - 42) / m > 1.75 and 39 / n > 1.8:
        # Signs carry tail direction in a photocopy even for equal-luminance hues.
        for r, j in np.argwhere(np.abs(z) >= limit * 0.45):
            fg = "white" if _contrast(im.cmap(im.norm(z[r, j]))) < 0.18 else INK
            a.text(j, r, "+" if z[r, j] > 0 else "−", ha="center", va="center", color=fg, fontsize=6.5)
        s.notes.append(
            s.tr(
                "Signs flag magnitudes ≥ 45% of the largest absolute departure.",
                "正负号标出幅度达到最大绝对距平 45% 的格子。",
            )
        )
    bar = s.fig.colorbar(im, cax=s.axis(s.w - 22, 13, 2.6, 37))
    bar.outline.set_visible(False)
    bar.set_label("Δ " + s.label(y), labelpad=2)
    bar.ax.tick_params(length=2, pad=2)
    s.notes.append(
        s.tr(
            "Departures from each slot's available-period mean. White is zero, grey missing. Square marks the first maximum.",
            "按各期有效观测均值计算距平，白色为零，灰色为缺失，方框标记首个最大值。",
        )
    )
    if not s.full:
        return
    if s.narrow:
        a = s.axis(left, 74, s.w - left - 6, 29)
        c = s.axis(left, 123, s.w - left - 6, 25)
    else:
        span = s.w - left - 22
        a = s.axis(left, 68, span * 0.61, 25)
        c = s.axis(left + span * 0.61 + 15, 68, span * 0.39, 25)
    s.title(a, 1, s.tr("Full record", "完整记录"))
    s.title(c, 2, s.tr("Peak", "峰值") + "  " + date(peak) + f"   +{seq[peak]:.2f}")
    caption = (
        s.tr("Longest positive run", "最长正距平")
        + f"   {top[1]-top[0]} "
        + (s.tr("months", "个月") if months else s.tr("slots", "期"))
    )
    if not s.narrow:
        a.set_title(caption, loc="right", color=MUTE, size=s.fs - 0.3, pad=7.5)
    u = np.arange(len(seq))
    for ax in (a, c):
        ax.grid(False)
        ax.axhline(0, c=MUTE, lw=0.5)
        ax.set_ylim(_limits(seq, 0.10))
        ax.yaxis.set_major_locator(MaxNLocator(4))
    for sign, col in [(1, s.c[1]), (-1, s.c[0])]:
        a.fill_between(
            u, 0, seq, where=seq * sign >= 0, color=col, lw=0.4, edgecolor=col, interpolate=True
        )
    a.plot(u, seq, color=INK, lw=0.33)
    if top != segment:
        low, high = a.get_ylim()
        extra = (high - low) * 0.24
        a.set_ylim(low, high + extra)
        c.set_ylim(low, high + extra)
        mid = (top[0] + top[1] - 1) / 2
        a.plot(
            [top[0], top[0], top[1] - 1, top[1] - 1],
            np.array([0.14, 0.37, 0.37, 0.14]) * extra + high,
            color=INK,
            lw=0.85,
        )
        a.annotate(
            date(top[0]),
            (mid, high + 0.37 * extra),
            xytext=(0, 2),
            textcoords="offset points",
            ha="left" if mid < 0.18 * len(seq) else "right" if mid > 0.82 * len(seq) else "center",
            va="bottom",
            size=s.fs - 0.6,
            color=INK,
        )
        s.notes.append(
            s.tr(
                "Bracket marks the first longest positive run and its start.",
                "括线标首段最长连续正距平及其起点。",
            )
        )
    a.set_xlim(-0.5, len(seq) - 0.5)
    a.set_xticks([v * n for v in year_ticks[::2]], [str(vals.columns[v]) for v in year_ticks[::2]])
    a.set_ylabel("Δ" + (" (" + b["units"][y] + ")" if b.get("units", {}).get(y) else ""))
    lo, hi = max(0, min(peak - n, segment[0] - 2)), min(len(seq), max(peak + n + 1, segment[1] + 2))
    a.axvspan(lo - 0.5, hi - 0.5, color=INK, alpha=0.11, lw=0)
    a.scatter(peak, seq[peak], c=INK, marker="s", s=9, zorder=4)
    c.axvspan(segment[0] - peak - 0.5, segment[1] - peak - 0.5, color=s.c[1], alpha=0.115, lw=0)
    c.plot(u[lo:hi] - peak, seq[lo:hi], lw=s.lw, c=INK)
    c.scatter(
        u[lo:hi] - peak,
        seq[lo:hi],
        color=[s.c[1] if v > 0 else s.c[0] for v in seq[lo:hi]],
        s=14,
        edgecolors="white",
        lw=0.45,
        zorder=3,
    )
    c.set_xlim(lo - peak - 0.5, hi - peak - 0.5)
    if months and np.nanmin(seq) < -limit * 0.26 and segment[1] - segment[0] >= 4:
        c.text(
            (segment[0] + segment[1] - 1) / 2 - peak,
            np.nanmin(seq) * 0.79,
            str(segment[1] - segment[0]) + s.tr(" months", " 个月"),
            color=INK,
            size=s.fs - 0.25,
            ha="center",
            va="center",
            weight="bold",
        )
    c.xaxis.set_major_locator(MaxNLocator(nbins=5, integer=True))
    c.set_xlabel(
        (
            s.tr("Months from peak", "相对峰值的月数")
            if months
            else s.tr("Slots from peak", "相对峰值的期数")
        ),
        labelpad=1,
    )
    s.notes.append(
        s.tr(
            "Shading marks the detail window in b and the unbroken positive run in c.",
            "底色在 b 标明放大范围，在 c 标明峰值所在的连续正距平段。",
        )
    )


def _distribution(s, frame):
    g, y = s.b.get("group"), s.b["y"]
    df = s.rows(frame, g, y)
    groups = _classes(df, g, s.b)
    if min(len(part) for _, part in groups) < 5 or len(groups) > 4:
        s.full = False
    a, c = s.sections(
        s.tr("Observed distribution", "原始分布"),
        s.tr("Cumulative fraction", "累计比例"),
        ratio=0.50,
        tall=max(0, len(groups) - 5) * 5,
    )
    s.facts["counts"] = {}
    for i, (name, part) in enumerate(groups):
        v = part[y].to_numpy(float)
        color = s.swatch(name, i) if len(s.c) >= len(groups) else s.c[0]
        s.facts["counts"][name] = len(v)
        # Raincloud with a bounded empirical histogram, not an inferred smooth density.
        if len(v) >= 30 and np.ptp(v) > 0:
            counts, edges = np.histogram(v, bins=min(45, math.ceil(math.sqrt(len(v)))))
            a.stairs(
                i - 0.10 - 0.24 * counts / counts.max(),
                edges,
                baseline=i - 0.10,
                fill=True,
                facecolor=color,
                alpha=0.48,
                lw=0.5,
                ec=INK,
            )
        levels = i + 0.13 + ((np.arange(len(v)) * 0.618) % 1) * 0.19
        a.scatter(
            np.sort(v), levels, color=color, marker=MARK[i], s=14, edgecolors=INK, lw=0.3, alpha=0.72
        )
        if len(v) >= 10:
            q, m, p = np.quantile(v, [0.25, 0.5, 0.75])
            a.plot([q, p], [i, i], lw=3, color=INK)
            a.scatter([m], [i], s=16, color="white", edgecolors=INK, zorder=4)
        if c is not None:
            _ecdf(c, v, color, i, _limits(df[y]))
    a.set(
        yticks=range(len(groups)),
        yticklabels=[(v + "\n" if v else "") + f"n={len(p)}" for v, p in groups],
        ylim=(len(groups) - 0.5, -0.5),
        xlabel=s.label(y),
        xlim=_limits(df[y]),
    )
    a.grid(False, axis="y")
    if c is not None:
        c.set(xlabel=s.label(y), xlim=a.get_xlim(), ylim=(0, 1.02))
    s.notes.append(
        s.tr(
            "Raw points. At n ≥ 10 the line spans quartiles and centre shows the median. Histograms at n ≥ 30 are scaled to their own peak.",
            "保留原始点。满 10 个样本画中位数与四分位距，满 30 时直方图按各组峰高归一。",
        )
    )


def _ecdf(ax, v, color, i, limits):
    v = np.sort(v)
    ax.step(
        np.r_[limits[0], v, limits[1]],
        np.r_[0, np.arange(1, len(v) + 1) / len(v), 1],
        where="post",
        c=color,
        lw=1.3,
        ls=STROKE[i % 4],
        marker=MARK[i],
        markersize=3.2,
        markeredgecolor=INK,
        markeredgewidth=0.3,
        markevery=max(1, len(v) // 6),
    )


def _paired(s, frame):
    b = s.b
    g, y, key = b["group"], b["y"], b["pair"]
    df = s.rows(frame, g, y, key)
    order = b.get("order") or list(df[g].unique())
    pairs = df.pivot(index=key, columns=g, values=y).reindex(columns=order).dropna()
    if len(order) != 2 or pairs.empty:
        raise ValueError("需要两个条件的完整配对观测。")
    v = pairs.to_numpy(float)
    delta = v[:, 1] - v[:, 0]
    a, c = s.sections(s.tr("Matched observations", "配对样本"), s.tr("Within-pair change", "配对差值"))
    a.plot([0, 1], v.T, lw=0.7, alpha=max(0.1, min(0.57, 22 / len(v))), color=GUIDE)
    for j in range(2):
        s.dots(a, np.full(len(v), j), v[:, j], s.swatch(str(order[j]), j), MARK[j], area=12)
    a.set(xticks=[0, 1], xticklabels=order, xlim=(-0.26, 1.26), ylabel=s.label(y))
    if c is not None:
        idx = np.argsort(delta)
        c.axhline(0, color=MUTE, lw=0.7, ls="--")
        c.vlines(
            range(1, len(v) + 1),
            0,
            delta[idx],
            lw=min(2, 90 / len(v)),
            color=np.where(delta[idx] >= 0, s.c[1], s.c[0]),
        )
        c.set(xlabel=s.tr("Pair rank", "按差值排序"), ylabel="Δ  " + s.label(y))
        c.xaxis.set_major_locator(MaxNLocator(4, integer=True))
    s.facts.update(
        complete_pairs=len(v), unpaired_rows=len(df) - 2 * len(v), median_change=float(np.median(delta))
    )
    s.notes.append(
        s.tr("Complete pairs only. Change is second minus first.", "仅完整配对。差值按后者减前者计算。")
    )


def _trajectory(s, frame):
    b = s.b
    time, y, g = b["time"], b["y"], b.get("group")
    df = (
        frame[list(dict.fromkeys(k for k in (time, y, g) if k))]
        .dropna(subset=[time] + ([g] if g else []))
        .copy()
    )
    df = df.replace([np.inf, -np.inf], np.nan).dropna(subset=[time])
    if not pd.api.types.is_numeric_dtype(df[time]):
        df[time] = pd.to_datetime(df[time], errors="raise")
    if df.duplicated(([g] if g else []) + [time]).any():
        raise ValueError("请明确重复观测如何汇总，不能按行号连接。")
    groups = _classes(df, g, b)
    a, c = s.sections(
        s.tr("Observed paths", "观测轨迹"),
        s.tr("Successive changes", "相邻观测增量"),
        ratio=0.55,
        legend=bool(g),
    )
    s.facts.update(n=int(df[y].notna().sum()), omitted=len(frame) - int(df[y].notna().sum()))
    names, colors = [], []
    for i, (name, part) in enumerate(groups):
        part = part.sort_values(time)
        t = part[time]
        v = part[y].to_numpy(float)
        u = t.astype("int64").to_numpy() if pd.api.types.is_datetime64_any_dtype(t) else t.to_numpy(float)
        cuts = np.diff(u) > 1.6 * np.median(np.diff(u)) if len(t) > 1 else []
        color = s.swatch(name, i)
        colors.append(color)
        names.append(name)
        for indices in np.split(np.arange(len(t)), np.where(cuts)[0] + 1):
            a.plot(
                t.iloc[indices],
                v[indices],
                color=color,
                ls=STROKE[i],
                marker=MARK[i],
                markersize=3.5,
                markevery=max(1, len(indices) // 18),
            )
        if c is not None:
            keep = ~np.asarray(cuts, dtype=bool)
            c.scatter(t.iloc[1:][keep], np.diff(v)[keep], color=color, marker=MARK[i], s=14, alpha=0.8)
    if g:
        s.key(names, colors, MARK, lines=True)
    a.set(xlabel=s.label(time), ylabel=s.label(y))
    if c is not None:
        c.axhline(0, lw=0.75, c=MUTE, ls="--")
        c.set(xlabel=s.label(time), ylabel="Δ  " + s.label(y))
    if pd.api.types.is_datetime64_any_dtype(df[time]):
        from matplotlib import dates

        for ax in s.fig.axes:
            loc = dates.AutoDateLocator(minticks=3, maxticks=4)
            ax.xaxis.set_major_locator(loc)
            ax.xaxis.set_major_formatter(dates.ConciseDateFormatter(loc))
    s.notes.append(
        s.tr(
            "Missing values and gaps over 1.6 times the median spacing break the line. Changes use adjacent observations, not rates.",
            "缺失与超过组内中位间隔 1.6 倍处断线，增量为相邻差值，未按时间归一化。",
        )
    )


def _interval(s, frame):
    b = s.b
    x, y, l, h = (b[k] for k in ("x", "y", "lower", "upper"))
    df = s.rows(frame, x, y, l, h)
    kind = b.get("interval_kind")
    if not kind or (df[l] > df[h]).any() or df[x].duplicated().any():
        raise ValueError("区间需要说明 interval_kind、有效上下界与唯一标签。")
    idx = np.arange(len(df))
    a, c = s.sections(
        s.tr("Estimates", "估计值"), s.tr("Interval width", "区间宽度"), tall=max(0, 6 * len(df) - 50)
    )
    a.hlines(idx, df[l], df[h], color=s.c[0], lw=2)
    a.scatter(df[y], idx, c=s.c[1], s=26, ec=INK, lw=0.45, zorder=3)
    a.set(yticks=idx, yticklabels=list(map(str, df[x])), ylim=(len(idx) - 0.6, -0.4), xlabel=s.label(y))
    a.grid(False, axis="y")
    if c is not None:
        d = df[h] - df[l]
        c.hlines(idx, 0, d, colors=s.c[0], lw=1)
        c.scatter(d, idx, color=s.c[0], s=15)
        c.set(
            yticks=idx,
            yticklabels=list(map(str, df[x])) if s.narrow else [],
            ylim=a.get_ylim(),
            xlabel="Δ  " + s.label(y),
        )
    s.notes.append(str(kind))
    s.facts["widths"] = _as_list(df[h] - df[l])


def _matrix(s, frame):
    keys = s.b["columns"]
    df = frame[keys].replace([np.inf, -np.inf], np.nan).astype(float)
    present = df.notna().astype(int)
    n = (present.T @ present).to_numpy()
    vals = df.corr(min_periods=3).to_numpy()
    m = len(keys)
    size = min(s.w - 52, max(60, 11 * m))
    if size < max(7.3 * m, 32):
        raise ValueError("矩阵格宽不足，缩小变量集合或改用跨栏图。")
    s.full = False
    s.canvas(size + 43)
    a = s.axis((s.w - size) / 2, 12, size, size)
    s.title(a, 0, s.tr("Pearson correlation", "皮尔逊相关"))
    a.set_title(s.tr("Upper  n", "上三角  n"), loc="right", color=MUTE, size=s.fs - 0.5, pad=7.5)
    im = a.imshow(
        np.where(np.tri(m), vals, np.nan),
        cmap=_diverging(s).with_extremes(bad="#F4F6F8"),
        vmin=-1,
        vmax=1,
    )
    labels = [s.b.get("labels", {}).get(k, k) for k in keys]
    a.set(yticks=range(m), yticklabels=labels, xticks=range(m))
    a.set_xticklabels(labels, rotation=45, ha="right")
    a.grid(False)
    a.tick_params(length=0)
    for i, j in np.ndindex(m, m):
        valid = np.isfinite(vals[i, j])
        col = "white" if i >= j and valid and _contrast(im.cmap(im.norm(vals[i, j]))) < 0.20 else INK
        txt = str(int(n[i, j])) if i < j else f"{vals[i,j]:.2f}" if valid else "—"
        a.text(j, i, txt, size=7, ha="center", va="center", color=col if i >= j else MUTE)
    bar = s.fig.colorbar(im, cax=s.axis((s.w + size) / 2 + 2, 12, 2.5, size))
    bar.set_label("r")
    s.notes.append(
        s.tr(
            "Upper triangle gives paired n. Lower triangle gives Pearson r for n ≥ 3. Dashes are undefined.",
            "上三角为成对有效数，下三角为至少三对观测的皮尔逊相关系数，横线表示无法计算。",
        )
    )
    s.facts.update(n=len(df), pairwise_n=n.tolist())


def draw(frame, design, brief, theme):
    """Return a live matplotlib figure and derived evidence, without writing files."""
    renderers = {
        "joint": _association,
        "calibration": lambda s, f: _association(s, f, True),
        "frontier": _frontier,
        "seasonality": _season,
        "paired": _paired,
        "distribution": _distribution,
        "matrix": _matrix,
        "interval": _interval,
        "trajectory": _trajectory,
    }
    from .lens import POOLED, frontier_blocker

    brief = dict(brief)
    if design == "frontier":
        blocked = frontier_blocker(frame)
        if blocked:
            raise ValueError(blocked)
    if (
        brief.get("group")
        and design in POOLED
        and f"pooled/{brief['group']}" not in brief.get("acknowledge_risks", [])
    ):
        raise ValueError("该设计会合并组别。请分层定制或在 consult 中明确核实只需总体。")
    if brief.get("weight") or brief.get("facet"):
        raise ValueError("请按分面或权重语义定制。")
    if brief.get("x_scale") == "log" and design not in ("joint", "calibration"):
        raise ValueError("此设计不使用连续自变量横轴。请单独定制对数表达。")
    if design in ("trajectory", "joint", "paired", "distribution") and brief.get("group"):
        fixed = dict(brief.get("color_order", {}))
        names = list(
            map(str, brief.get("order") or sorted(frame[brief["group"]].dropna().unique(), key=str))
        )
        available = iter(i for i in range(len(theme["colors"])) if i not in fixed.values())
        if fixed and (
            len(set(fixed.values())) != len(fixed)
            or any(type(i) != int or not 0 <= i < len(theme["colors"]) for i in fixed.values())
        ):
            raise ValueError("类别色卡下标越界或重复。")
        for name in names:
            if name not in fixed:
                slot = next(available, None)
                if slot is None:
                    if design == "distribution" and not brief.get("color_order"):
                        break
                    raise ValueError("组别多于可用颜色。请换色板或拆分。")
                fixed[name] = slot
        brief["color_order"] = fixed
    sheet = Sheet(brief, theme)
    with drawing(theme):
        renderers[design](sheet, frame.reset_index(drop=True))
        if sheet.facts.get("max_coincident", 1) > 1:
            sheet.notes.append(
                sheet.tr(
                    "Marker area scales with multiplicity at identical coordinates.",
                    "同一组内相同坐标的点按重复次数放大面积。",
                )
            )
        if brief.get("color_order"):
            sheet.facts["color_order"] = brief["color_order"]
        from . import visual_profile
        visual_profile.layout.move_caption(sheet.fig, theme.get("visual_profile", visual_profile.normalize(None, {})), sheet.notes)
        return sheet.fig, dict(facts=sheet.facts, caption_notes=sheet.notes)

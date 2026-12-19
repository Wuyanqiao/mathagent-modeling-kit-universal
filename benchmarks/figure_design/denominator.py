"""Visualize all comparable pairs when a rate shares its denominator with x.

    python benchmarks/figure_design/denominator.py budgets.csv new-output
    python benchmarks/figure_design/denominator.py costs.csv out --x revenue --y cost \
        --xlabel 营收 --ylabel 成本 --unit 元

Requires strictly positive, commensurate quantities. Labels refer to amounts
on the same time basis. No model is fitted and pairs are not independent.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
from pathlib import Path
import sys

from matplotlib.patches import Rectangle
from matplotlib.ticker import FixedLocator, NullLocator
import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
from mathagent_kit import optics, plates  # noqa: E402

WIDTH = 155
RTOL = 1e-10
CUTS = np.array([1, 1.25, 1.5, 2, 3, np.inf])
STYLE = {
    "figure_style": "soft_grid",
    "figure_language": "zh",
    "figure_palette": "custom",
    "figure_colors": ["#146783", "#D96033", "#23866D", "#7559A1"],
}


def read(csv_path, x, y, share=None):
    if x == y:
        raise ValueError("The numerator and denominator must be distinct columns.")
    df = pd.read_csv(csv_path, float_precision="round_trip")
    if len(df) < 2 or len(df) > 2000:
        raise ValueError("This exact, quadratic pair display is for 2–2,000 rows.")
    a, b = df[x].to_numpy(dtype=float), df[y].to_numpy(dtype=float)
    if not all(np.all(np.isfinite(t) & (t > 0)) for t in (a, b)):
        raise ValueError("Every observation must be present, finite and positive on log scales.")
    if np.ptp(a) == 0 or np.ptp(b) == 0:
        raise ValueError("Both quantities must vary.")
    if share:
        np.testing.assert_allclose(df[share].to_numpy(dtype=float), 100 * b / a, rtol=RTOL, atol=0)
    return a, b


def compare(a, b):
    """Each unordered pair appears at most once. Resolve rounding ties explicitly."""
    order = np.argsort(a, kind="stable")
    i, j = np.triu_indices(len(order), k=1)
    lo, hi = order[i], order[j]
    use = ~np.isclose(a[hi], a[lo], rtol=RTOL, atol=0)
    lo, hi = lo[use], hi[use]
    r, s = a[hi] / a[lo], b[hi] / b[lo]
    if not (len(r) and np.isfinite(r).all() and np.isfinite(s).all()):
        raise ValueError("Require distinct denominators and finite multiples.")
    # Order is important if both comparisons lie within the tie tolerance.
    group = np.where(s <= 1 + RTOL, 0, np.where(s < r * (1 - RTOL), 1, 2))
    bands = np.searchsorted(CUTS[1:], r, side="left")
    counts = np.zeros((len(CUTS) - 1, 3), dtype=int)
    np.add.at(counts, (bands, group), 1)
    return (
        pd.DataFrame(
            dict(
                low_row=lo + 1,
                high_row=hi + 1,
                x_multiple=r,
                y_multiple=s,
                share_multiple=s / r,
                category=group,
                band=bands,
            )
        ),
        counts,
    )


def log_axis(ax, xlim, ylim):
    ax.set(xscale="log", yscale="log", xlim=xlim, ylim=ylim)
    for axis, limits in ((ax.xaxis, xlim), (ax.yaxis, ylim)):
        lo, hi = np.log10(limits)
        ticks = np.array(
            [
                m * 10.0**k
                for k in range(int(np.floor(lo)), int(np.ceil(hi)))
                for m in (1, 1.5, 2, 3, 4, 5, 8)
            ]
        )
        ticks = ticks[(ticks >= limits[0]) & (ticks <= limits[1])]
        if len(ticks) < 4:
            ticks = np.geomspace(*limits, 5)
        elif len(ticks) > 6:
            # Keep the geometric reference at one and the familiar 2x step.
            keep = np.isin(np.round(ticks / 10.0 ** np.floor(np.log10(ticks)), 2), [1, 2, 3, 5])
            if ticks[-1] / ticks[keep][-1] > 1.4:
                keep[-1] = True
            ticks = ticks[keep]
            if len(ticks) > 6:
                ticks = ticks[np.rint(np.linspace(0, len(ticks) - 1, 6)).astype(int)]
        axis.set_major_locator(FixedLocator(ticks))
        axis.set_ticklabels([f"{t:.3g}" if t < 10 else f"{t:g}" for t in ticks])
        axis.set_minor_locator(NullLocator())


def raw(sheet, ax, x, y, labels, unit):
    xl, yl = labels
    xlim = (x.min() / 1.12, x.max() * 1.10)
    ylim = (y.min() / 1.12, y.max() * 1.39)
    log_axis(ax, xlim, ylim)
    ax.set(xlabel=f"{xl}（{unit}）", ylabel=f"{yl}（{unit}）")
    # Rays are algebraic identities, not fitted or extrapolated trends.
    # Pick three readable proportions close to this sample's scale.
    typical = np.median(y / x)
    scale = 10.0 ** np.floor(np.log10(typical))
    step = scale if typical < 4 * scale else 2 * scale
    centre = max(round(typical / step) * step, step * 2)
    for p in [centre - step, centre, centre + step]:
        lo = max(xlim[0], ylim[0] / p)
        hi = min(xlim[1] / 1.055, y.max() * 1.058 / p)
        if lo >= hi:
            continue
        ax.plot([lo, hi], [p * lo, p * hi], lw=0.8, ls=(0, (3, 2)), c=plates.MUTE, zorder=1)
        ax.annotate(
            f"{100*p:.3g}%",
            (hi, hi * p),
            xytext=(-5 if p > centre else 0, 4),
            ha="center",
            textcoords="offset points",
            size=7.7,
        )
    ax.scatter(x, y, s=12, alpha=0.75, c=sheet.c[0], edgecolors="white", linewidths=0.3, zorder=2)
    sheet.title(ax, 0, f"原始量与等占比线（n = {len(x)}）")


def pair_geometry(sheet, ax, pairs, labels):
    xl, yl = labels
    r, s = pairs.x_multiple.to_numpy(), pairs.y_multiple.to_numpy()
    xlim = (0.95, r.max() * 1.08)
    ylim = (min(1, s.min()) * 0.88, max(1, s.max()) * 1.11)
    log_axis(ax, xlim, ylim)
    ax.set(xlabel=f"{xl}倍数 R", ylabel=f"{yl}倍数 S")
    ax.grid(False)
    ax.fill_between([1, xlim[1]], [1, 1], [1, xlim[1]], fc="#D9EEF3", ec="none")
    ax.scatter(
        r,
        s,
        s=1.4,
        c=plates.INK,
        alpha=min(0.75, max(0.05, 19 / len(r) ** 0.5)),
        ec="none",
        rasterized=True,
    )
    ax.axhline(1, lw=1.65, c="white")
    ax.axhline(1, lw=0.92, ls="--", c=plates.INK)
    diagonal = min(xlim[1], ylim[1])
    ax.plot([1, diagonal], [1, diagonal], lw=1.35, c=sheet.c[1])

    # Do not put labels on top of a different region for a new dataset.
    def at(limits, fraction):
        return limits[0] * (limits[1] / limits[0]) ** fraction

    if at(ylim, 0.8) > at(xlim, 0.33):
        ax.text(0.08, 0.85, "占比不低", ha="left", va="center", transform=ax.transAxes, size=8.1)
    if at(ylim, 0.15) < 1:
        ax.text(0.95, 0.10, f"{yl}不高", ha="right", va="center", transform=ax.transAxes, size=8.1)
    if 1 < at(ylim, 0.29) < at(ylim, 0.39) < at(xlim, 0.68):
        ax.text(
            0.96,
            0.34,
            "1 < S < R",
            ha="right",
            va="center",
            transform=ax.transAxes,
            weight="bold",
            color=sheet.c[0],
            size=9.3,
        )
    pct = (pairs.category == 1).mean()
    sheet.title(ax, 1, f"{yl}更高、占比更低（{pct:.1%}）")


def band_summary(sheet, ax, counts, labels):
    """Fixed-length, zero-based tracks permit between-row and between-column comparisons."""
    xl, yl = labels
    bounds = [
        f"({lo:g}, {hi:g}]" if np.isfinite(hi) else f"> {lo:g}" for lo, hi in zip(CUTS[:-1], CUTS[1:])
    ]
    ax.set(xlim=(0, 139), ylim=(5.5, -1.55))
    ax.set_axis_off()
    colors = [plates.MUTE, sheet.c[0], "#C56537"]
    start = [37, 70, 107]
    headers = [f"{yl}不高", f"{yl}更高且占比更低", "占比不低"]
    for left, head in zip(start, headers):
        ax.text(left + 15, -0.95, head, ha="center", va="center", weight="bold", size=8)
    ax.text(0, -0.95, f"{xl}倍数", va="center", weight="bold", size=8)
    ax.text(32, -0.95, "配对数", ha="right", va="center", weight="bold", size=8)
    ax.axhline(-0.45, lw=0.55, c=plates.GUIDE)
    for row, (bound, cnt) in enumerate(zip(bounds, counts)):
        n = cnt.sum()
        ax.text(0, row, bound, va="center", size=8.3)
        ax.text(32, row, f"{n:,}", va="center", ha="right", size=8.3)
        for col, (left, num, color) in enumerate(zip(start, cnt, colors)):
            if n:
                ax.add_patch(Rectangle((left, row - 0.145), 19, 0.29, fc="#E6EBEE", lw=0))
                ax.add_patch(Rectangle((left, row - 0.145), 19 * num / n, 0.29, fc=color, lw=0))
            text = f"{num/n:.1%}" if n else "—"
            ax.text(
                left + 30,
                row,
                text,
                ha="right",
                va="center",
                size=8.3,
                weight="bold" if col == 1 else "normal",
                color=sheet.c[0] if col == 1 else plates.INK,
            )
    ax.axhline(4.5, lw=0.55, c=plates.GUIDE)
    sheet.title(ax, 2, f"按{xl}倍数分组的配对构成（行内百分比）")


def generate(args):
    x, y = read(args.csv, args.x, args.y, args.share)
    pairs, counts = compare(x, y)
    out = args.destination
    out.mkdir(parents=True, exist_ok=False)
    pairs.to_csv(out / "pairs.csv", index=False, float_format="%.15g")
    with (out / "counts.csv").open("w", encoding="utf8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["x_open", "x_closed", "y_not_higher", "y_up_share_down", "share_not_lower"])
        for lo, hi, row in zip(CUTS[:-1], CUTS[1:], counts):
            w.writerow([lo, hi, *row])
    evidence = dict(
        sha256=hashlib.sha256(args.csv.read_bytes()).hexdigest(),
        x=args.x,
        y=args.y,
        observations=len(x),
        comparable=len(pairs),
        excluded=len(x) * (len(x) - 1) // 2 - len(pairs),
        counts=counts.sum(axis=0).tolist(),
        r_tol=RTOL,
    )
    (out / "facts.json").write_text(
        json.dumps(evidence, indent=2, ensure_ascii=False), encoding="utf8"
    )
    caption = (
        f"图　{args.ylabel}与{args.xlabel}之比的配对分解。a、b 均采用双对数坐标。"
        f"a 中每点对应一条观测，虚线表示相同占比。b 对 {len(x)} 条观测两两比较，"
        f"排除 {evidence['excluded']:,} 对{args.xlabel}相同的观测，按{args.xlabel}从高到低取比。"
        f"当且仅当 1 < S < R 时，{args.xlabel}较高者的{args.ylabel}更高、占比更低。"
        f"共有 {evidence['counts'][1]:,}/{len(pairs):,} 对满足此条件。"
        "c 中各行按区间内配对数计算百分比，区间左开右闭。"
        "配对共享原始观测，结果只描述样本内差异，不能据此推断因果关系。"
    )
    (out / "caption.md").write_text(caption + "\n", encoding="utf8")
    labels = args.xlabel, args.ylabel
    theme = plates.theme_for(STYLE, WIDTH)
    with plates.drawing(theme):
        sheet = plates.Sheet({}, theme)
        fig = sheet.canvas(121)
        raw(sheet, sheet.axis(17, 12, 57, 49), x, y, labels, args.unit)
        pair_geometry(sheet, sheet.axis(95, 12, 57, 49), pairs, labels)
        band_summary(sheet, sheet.axis(12, 85, 139, 36), counts, labels)
        result = optics.finish(fig, out / "denominator", width_mm=WIDTH, dpi=400)
    print(
        json.dumps(
            dict(evidence=evidence, ok=result["ok"], issues=result["issues"]), ensure_ascii=False
        )
    )
    if not result["ok"]:
        raise ValueError("Review the proof at print size before use.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv", type=Path)
    parser.add_argument("destination", type=Path)
    parser.add_argument("--x", default="income")
    parser.add_argument("--y", default="food")
    parser.add_argument("--share", help="Optional percentage column, verified against 100*y/x.")
    parser.add_argument("--xlabel", default="收入")
    parser.add_argument("--ylabel", default="食品支出")
    parser.add_argument("--unit", default="比利时法郎")
    generate(parser.parse_args())

"""Mechanism-led layout for a simulated M/M/c waiting-time decision.

Run from a kit checkout with a CJK font installed:
    python benchmarks/figure_design/response.py path/to/new-directory

All constants describe an illustrative queue. No observed data are used.
One shared horizontal coordinate connects the response, cut and action.
Only the continuous colour field is rasterized in the PDF.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
from pathlib import Path
import sys

import matplotlib as mpl
from matplotlib.patches import Rectangle
import numpy as np
from scipy.optimize import brentq
from scipy.special import gammaincc

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
from mathagent_kit import optics, plates  # noqa: E402

WAIT = 5.0  # minutes, excluding service
TARGET = 0.10
BASE = 6
FLOW = 42
RATES = (48, FLOW, 36)
TIME = (5.2, 7.2)
ARRIVALS = (20, 76)
WIDTH = 155
STYLE = {
    "figure_style": "soft_grid",
    "figure_language": "zh",
    "figure_palette": "custom",
    "figure_colors": ["#146783", "#D96033", "#23866D", "#7559A1"],
}


def exceed(rate, duration, desks):
    """Erlang C times the conditional exponential survivor at WAIT.

    With offered load a and c desks, the unnormalised weight of all waiting
    states is (a**c / c!) / (1 - a/c). Cells at or above capacity have no
    stationary distribution, so leave the corresponding surface blank.
    """
    a = np.asarray(rate) * np.asarray(duration) / 60
    load = a / desks
    no_wait_mass = sum(a**i / math.factorial(i) for i in range(desks))
    top = a**desks / math.factorial(desks)
    delay = top / (top + (1 - np.minimum(load, 1)) * no_wait_mass)
    tail = delay * np.exp(-(desks / np.asarray(duration) - np.asarray(rate) / 60) * WAIT)
    return np.where(load < 1, tail, np.nan)


def stationary_sum(rate, duration, desks):
    """Cross-check independently via states seen by a Poisson arrival.

    Given n >= c in system, the arrival needs n-c+1 departures before service.
    Truncate only when the *unnormalized* remaining geometric mass is < 1e-13.
    This also bounds the error in the normalized tail, since weight[0] = 1.
    """
    ratio = rate * duration / (60 * desks)
    if not 0 <= ratio < 1:
        raise ValueError("No stationary probabilities outside stability.")
    mass = [1.0]
    while len(mass) <= desks or mass[-1] * ratio / (1 - ratio) >= 1e-13:
        departure_rate = min(len(mass), desks) * 60 / duration
        mass.append(mass[-1] * rate / departure_rate)
    orders = np.arange(1, len(mass) - desks + 1)
    conditional = gammaincc(orders, desks * WAIT / duration)
    return float(np.dot(mass[desks:], conditional) / math.fsum(mass))


def duration_cap(rate, desks):
    """Monotone SLA limit at a fixed hourly arrival intensity."""
    return brentq(lambda d: exceed(rate, d, desks) - TARGET, 0.01, 60 * desks / rate * (1 - 1e-9))


def rate_cap(duration, desks=BASE):
    return brentq(lambda r: exceed(r, duration, desks) - TARGET, 0, 60 * desks / duration * (1 - 1e-9))


def operating_bands(rate):
    """Exact changes of minimum staffing, without contour interpolation."""
    start = TIME[0]
    for desks in range(1, 20):
        end = min(duration_cap(rate, desks), TIME[1])
        if end > start:
            yield start, end, desks
            start = end
        if end == TIME[1]:
            return
    raise ArithmeticError("Expand staffing search.")


def validate():
    checks = []
    for rate in RATES:
        for desks in range(4, 10):
            for d in (*TIME, 5.5, 6, 6.5, 7, duration_cap(rate, desks)):
                if rate * d >= 60 * desks:
                    continue
                calc = float(exceed(rate, d, desks))
                ref = stationary_sum(rate, d, desks)
                checks.append((rate, d, desks, calc, ref, abs(calc - ref)))
    worst = max(r[-1] for r in checks)
    if worst > 1e-11:
        raise ArithmeticError(f"Stationary check failed: {worst:g}")
    for rate in RATES:
        for lo, hi, best in operating_bands(rate):
            mid = (lo + hi) / 2
            good = [
                c
                for c in range(1, 20)
                if rate * mid < 60 * c and stationary_sum(rate, mid, c) <= TARGET
            ]
            if not good or best != min(good):
                raise ArithmeticError("Decision band does not match independent enumeration.")
    return checks


def surface(sheet, ax, d, risk):
    blue, orange = sheet.c[:2]
    low = "#F1F7F9"
    ramp = mpl.colors.LinearSegmentedColormap.from_list(
        "risk", [(0, low), (0.15, "#B9DFE7"), (0.55, blue), (1, "#0B263E")], N=512
    )
    # Coordinates are grid nodes. Place image pixel centres on these nodes.
    dx = (TIME[1] - TIME[0]) / (2 * (risk.shape[1] - 1))
    dy = (ARRIVALS[1] - ARRIVALS[0]) / (2 * (risk.shape[0] - 1))
    extent = (TIME[0] - dx, TIME[1] + dx, ARRIVALS[0] - dy, ARRIVALS[1] + dy)
    field = ax.imshow(
        risk * 100,
        cmap=ramp,
        origin="lower",
        extent=extent,
        interpolation="none",
        aspect="auto",
        vmin=0,
        vmax=100,
    )
    ax.grid(False)
    ax.fill_between(
        d, 60 * BASE / d, ARRIVALS[1], fc="#F3F4F4", ec="#BBC5CC", hatch="///", linewidth=0
    )
    ax.plot(d, 60 * BASE / d, color=plates.INK, lw=0.85)
    ax.text(
        6.78,
        69,
        "无稳态",
        ha="center",
        va="center",
        size=8.5,
        weight="bold",
        bbox={"fc": "#F3F4F4", "ec": "none", "pad": 2},
    )
    cap = np.array([rate_cap(t) for t in d])
    ax.plot(d, cap, color=orange, lw=1.6)
    ax.text(5.27, 53.6, "10% 界线", ha="left", va="center", size=8, weight="bold")
    ax.axhline(FLOW, c=plates.INK, ls=(0, (4, 2)), lw=0.8)
    ax.scatter(
        [duration_cap(FLOW, BASE)],
        [FLOW],
        marker="D",
        s=29,
        color=orange,
        ec=plates.INK,
        lw=0.65,
        zorder=4,
    )
    ax.text(5.26, FLOW - 2.8, "42 人/时", size=8)
    ax.text(5.38, 27, "达标区", color=blue, size=10, weight="bold")
    ax.set(
        xlim=TIME,
        ylim=ARRIVALS,
        ylabel="到达率（人/时）",
        xlabel="平均服务时间（分钟）",
        yticks=[20, 30, 40, 50, 60, 70],
    )
    sheet.title(ax, 0, "6 个窗口的超时风险仿真")
    cb = sheet.fig.colorbar(
        field, cax=sheet.axis(15, 86, 63, 3), orientation="horizontal", ticks=[0, 10, 25, 50, 75, 100]
    )
    cb.outline.set_visible(False)
    cb.ax.plot(
        100 * TARGET,
        1.38,
        marker="v",
        color=orange,
        markersize=5,
        transform=cb.ax.get_xaxis_transform(),
        clip_on=False,
        ls="none",
        mec=plates.INK,
        mew=0.35,
    )
    cb.ax.tick_params(length=2, pad=2)
    cb.set_label("排队超过 5 分钟的概率（%）", labelpad=2)


def section(sheet, ax, d):
    blue, orange, green = sheet.c[:3]
    cap = duration_cap(FLOW, BASE)
    ax.axhspan(0, 100 * TARGET, fc="#F1F7F9", lw=0)
    ax.axhline(100 * TARGET, c=orange, lw=1)
    ax.text(5.25, 11.8, "10% 上限", size=7.8)
    ax.plot(d, 100 * exceed(FLOW, d, BASE), c=blue, lw=1.65)
    ax.plot(d, 100 * exceed(FLOW, d, BASE + 1), c=green, ls="--", lw=1.45)
    ax.text(6.98, 29.3, "6 窗口", color=blue, size=8.5, ha="right", weight="bold")
    ax.text(7.15, 2.3, "7 窗口", color="#176956", size=8.5, ha="right", weight="bold")
    ax.plot(
        [6, 6.5],
        100 * exceed(FLOW, np.array([6, 6.5]), BASE),
        ls="none",
        marker="o",
        mew=1.1,
        markersize=4,
        mec=blue,
        mfc="white",
        zorder=3,
    )
    for t, offset in [(6, (-3, -11.5)), (6.5, (-6, 7))]:
        risk = float(100 * exceed(FLOW, t, BASE))
        ax.annotate(
            f"{risk:.1f}%",
            (t, risk),
            xytext=offset,
            textcoords="offset points",
            color=blue,
            ha="center",
            fontsize=7.5,
            weight="bold",
        )
    ax.scatter(cap, 100 * TARGET, s=29, marker="D", color=orange, ec=plates.INK, lw=0.65, zorder=4)
    ax.annotate(
        f"{cap:.2f} 分钟",
        (cap, 100 * TARGET),
        xytext=(5.88, 22.5),
        size=8.2,
        weight="bold",
        ha="center",
        arrowprops={"arrowstyle": "-", "color": plates.INK, "lw": 0.65, "shrinkB": 5},
    )
    ax.set(xlim=TIME, ylim=(0, 36), ylabel="超时概率（%）", yticks=[0, 10, 20, 30])
    sheet.title(ax, 1, "到达率 42 人/时的剖面")


def switches(sheet, ax):
    ax.grid(False)
    fill = {5: "#EEF4F7", 6: "#BDDFE8", 7: sheet.c[0], 8: "#0B263E"}
    for i, rate in enumerate(RATES):
        for lo, hi, count in operating_bands(rate):
            ax.add_patch(Rectangle((lo, i - 0.43), hi - lo, 0.86, facecolor=fill[count], lw=0))
            ax.text(
                (lo + hi) / 2,
                i,
                str(count),
                color="white" if count >= 7 else plates.INK,
                ha="center",
                va="center",
                weight="bold",
                size=8.6,
            )
    ax.set(
        xlim=TIME,
        ylim=(len(RATES) - 0.45, -0.55),
        yticks=range(len(RATES)),
        yticklabels=RATES,
        ylabel="到达率（人/时）",
        xlabel="平均服务时间（分钟）",
    )
    ax.spines["left"].set_visible(False)
    ax.tick_params(axis="y", length=0)
    sheet.title(ax, 2, "满足 10% 上限的最少窗口数")


def generate(out):
    out.mkdir(parents=True, exist_ok=False)
    checks = validate()
    d = np.linspace(*TIME, 401)
    intensity = np.linspace(*ARRIVALS, 561)
    risk = exceed(intensity[:, None], d, BASE)
    with (out / "response.csv").open("w", newline="", encoding="utf8") as f:
        w = csv.writer(f)
        w.writerow(["duration_min", "arrivals_per_hour", "desks", "wait_gt_5min", "steady"])
        for j, r in enumerate(intensity):
            for k, t in enumerate(d):
                p = risk[j, k]
                w.writerow(
                    [round(t, 4), round(r, 2), BASE, p if np.isfinite(p) else "", int(np.isfinite(p))]
                )
    with (out / "profiles.csv").open("w", newline="", encoding="utf8") as f:
        w = csv.writer(f)
        w.writerow(["duration_min", "capacity_at_10pct", "flow", "wait6_gt_5min", "wait7_gt_5min"])
        for t in d:
            w.writerow(
                [
                    round(t, 4),
                    rate_cap(t),
                    FLOW,
                    float(exceed(FLOW, t, BASE)),
                    float(exceed(FLOW, t, BASE + 1)),
                ]
            )
    with (out / "independent.csv").open("w", newline="", encoding="utf8") as f:
        w = csv.writer(f)
        w.writerow(["rate", "duration", "desks", "erlang", "state_sum", "difference"])
        w.writerows(checks)
    evidence = dict(
        simulated=True,
        target=TARGET,
        wait=WAIT,
        root_duration=duration_cap(FLOW, BASE),
        service_levels={
            str(t): {str(c): float(exceed(FLOW, t, c)) for c in (BASE, BASE + 1)} for t in (6, 6.5)
        },
        bands={r: list(operating_bands(r)) for r in RATES},
        checks=len(checks),
        max_error=max(x[-1] for x in checks),
    )
    (out / "facts.json").write_text(json.dumps(evidence, indent=2), encoding="utf8")
    theme = plates.theme_for(STYLE, WIDTH)
    with plates.drawing(theme), mpl.rc_context({"hatch.linewidth": 0.50}):
        sheet = plates.Sheet({}, theme)
        fig = sheet.canvas(104)
        a = sheet.axis(15, 11, 63, 57)
        b = sheet.axis(97, 11, 54, 38)
        c = sheet.axis(97, 69, 54, 20)
        surface(sheet, a, d, risk)
        section(sheet, b, d)
        switches(sheet, c)
        for ax in (a, b, c):
            ax.set_xticks([5.2, 5.6, 6, 6.4, 6.8, 7.2])
        result = optics.finish(fig, out / "queue", width_mm=WIDTH, dpi=400)
    print(
        json.dumps(
            {"ok": result["ok"], "issues": result["issues"], "facts": evidence}, ensure_ascii=False
        )
    )
    if not result["ok"]:
        raise ValueError("Check the optical review before using this plate.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path)
    generate(parser.parse_args().destination)

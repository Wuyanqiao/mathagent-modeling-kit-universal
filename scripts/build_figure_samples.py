"""Rebuild the offline visual choices from deterministic synthetic measurements.

Run with the kit Python and a Chinese font. No user data or prior results are
read. The local font renderer can change the raster on other machines.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from mathagent_kit import lens, optics, plates  # noqa: E402

from mathagent_kit.samples import examples  # noqa: E402

DEST = ROOT / "assets/gallery_guides/designs"
WIDTH_MM = {"matrix": 118}
THEME = dict(
    figure_style_family="soft_grid",
    figure_language="zh",
    figure_palette="custom",
    figure_colors=["#146783", "#D96033", "#23866D", "#7559A1"],
)


NOTES = {
    "joint": "虚线框取两组在两条轴上共同覆盖的范围。放大后可检查边界处的交叠。",
    "calibration": "按预测值由低到高分五组。菱形为中位数，线段连接上下四分位数。",
    "seasonality": "以同月均值为基准。正负号标出幅度达到最大绝对距平 45% 的格子。",
    "trajectory": "比较两站洪峰到达时间。下游第 16 小时缺测，相邻两次增量也留空。",
    "paired": "每条细线连接同一乘客。右图用新线路耗时减去原线路耗时，负值表示更快。",
    "distribution": "直方图分别按峰高缩放。横线为四分位距，右图比较时长不超过给定值的比例。",
    "frontier": "箭头指示优选方向。虚线仅表示观测点间的支配边界，不能据此插值。",
    "interval": "每个片区模拟 500 次。点为中位数，横线连接第 10 与第 90 百分位数。",
    "matrix": "下三角为相关系数，上三角为两列共同有效的样本数。",
}


def annotate(fig, design, width):
    """A separate reading key on demo sheets only. Preserve the axes' physical size."""
    from matplotlib.lines import Line2D

    w, h = fig.get_size_inches()
    extra = 11 / 25.4
    fig.canvas.draw()
    unused = max(0, fig.get_tightbbox(fig.canvas.get_renderer()).y0 - 4 / 25.4)
    final_height = h + extra - unused
    ratio = h / final_height
    top_of_note = extra / final_height
    bounds = [a.get_position().bounds for a in fig.axes]
    fig.set_size_inches(w, final_height)
    for ax, (x, y, dx, dy) in zip(fig.axes, bounds):
        ax.set_position((x, 1 - ratio + y * ratio, dx, dy * ratio))
    fig.add_artist(
        Line2D([0.036, 0.964], [top_of_note] * 2, color="#CBD7DE", lw=0.55, transform=fig.transFigure)
    )
    y = top_of_note * 0.5
    fig.text(0.036, y, "模拟示例", color="#146783", weight="bold", fontsize=8, va="center")
    fig.text(0.036 + 14 / width, y, NOTES[design], color="#3F5666", fontsize=7.7, va="center")


def build(destination=DEST):
    destination.mkdir(parents=True, exist_ok=True)
    names = set()
    for design, frame, brief in examples():
        width = WIDTH_MM.get(design, 170)
        theme = plates.theme_for(THEME, width)
        plan = lens.propose(frame, dict(brief, chart=design))
        if plan["review_required"] or design not in {
            c["id"] for c in plan["candidates"] if c["eligible"]
        }:
            raise ValueError(f"{design}: {plan['excluded']}")
        with plates.drawing(theme):
            fig, evidence = plates.draw(frame, design, plan["resolved"], theme)
            annotate(fig, design, width)
            report = optics.inspect_figure(fig, width)
            print(design, report["ok"], report["issues"])
            if not report["ok"]:
                raise ValueError(f"{design} needs layout review")
            description = dict(synthetic=True, design=design, goal=brief["goal"], **evidence)
            fig.canvas.print_figure(
                destination / f"{design}.png",
                dpi=round(1000 * 25.4 / width),
                pil_kwargs={"optimize": True},
                metadata={
                    "Title": "合成示例 · " + plates.DESIGNS[design],
                    "Description": json.dumps(description, ensure_ascii=False, allow_nan=False),
                },
            )
            fig.clear()
        names.add(design)
    if names != set(plates.DESIGNS):
        raise ValueError("Sample coverage differs from available designs.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=DEST)
    build(parser.parse_args().out)

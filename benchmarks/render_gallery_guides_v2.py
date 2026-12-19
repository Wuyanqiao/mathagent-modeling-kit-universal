"""Rebuild the public style and palette cards from the live figure registry.

The cards are product documentation, so this script deliberately reads the same
``plot_utils`` registry used by a workspace.  It never invents a second list of
styles or colours.  Run it with the bundled runtime from the kit root.
"""
from __future__ import annotations

import sys
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "vendor" / "shared-scripts"))

import matplotlib

matplotlib.use("Agg")
import matplotlib.colors as mcolors
from matplotlib import font_manager
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, Rectangle
import numpy as np

import plot_utils


INK = "#172A3A"
MUTED = "#526579"
TEAL = "#087F73"
PAPER = "#F4F7F8"
CARD = "#FFFFFF"
RULE = "#D8E1E6"
GOLD = "#D88A18"

STYLE_COPY = {
    "clean_open": ("开放简洁", "左、下轴线，留白充分", "比较趋势与等级"),
    "soft_grid": ("柔和网格", "横向辅助线，读数轻松", "需要快速比较量级"),
    "framed_journal": ("传统期刊", "四边框，内向刻度", "偏正式的统计与实验图"),
    "minimal_bare": ("极简留白", "弱化轴线，突出数据", "强调单一主结论"),
    "bold_edge": ("强化轮廓", "粗线与大标记", "小版面仍需清晰识别"),
    "crisp_dark": ("深色轴框", "深色四边框，白底", "需要明确边界与刻度"),
    "nature": ("Nature 极简", "印刷字号与层级优先", "顶刊式结果和机制图"),
}

NATURE_CARD_FAMILY = {
    "spines": ("left", "bottom"),
    "tick_dir": "out",
    "tick_tr": False,
    "grid": {"axis": "y", "ls": "-", "alpha": 0.14, "color": "#AEB8C2"},
    "legend_frame": False,
    "lw": 1.25,
    "ms": 4,
    "axis_color": "#263746",
}


def _setup_text():
    font_path = ROOT / "vendor" / "tools" / "fonts" / "NotoSansSC-VF-GB2312.ttf"
    if font_path.is_file():
        font_manager.fontManager.addfont(str(font_path))
    plt.rcParams.update(
        {
            "font.family": "Noto Sans SC",
            "font.size": 10,
            "axes.unicode_minus": False,
            "pdf.fonttype": 42,
            "ps.fonttype": 42,
        }
    )


def _lum(hex_color: str) -> float:
    rgb = np.asarray(mcolors.to_rgb(hex_color))
    rgb = np.where(rgb <= 0.03928, rgb / 12.92, ((rgb + 0.055) / 1.055) ** 2.4)
    return float(np.dot(rgb, [0.2126, 0.7152, 0.0722]))


def _gray(hex_color: str) -> str:
    value = int(round(_lum(hex_color) * 255))
    return f"#{value:02X}{value:02X}{value:02X}"


def _contrast(hex_color: str) -> float:
    light = _lum(hex_color)
    return round((1.0 + 0.05) / (light + 0.05), 1)


def _style_axes(ax, style_id: str, *, scale: float = 1.0) -> None:
    family = NATURE_CARD_FAMILY if style_id == "nature" else plot_utils.STYLE_FAMILIES[style_id]
    ax.set_facecolor("white")
    for side in ("top", "right", "bottom", "left"):
        spine = ax.spines[side]
        spine.set_visible(side in family["spines"])
        spine.set_color(family["axis_color"])
        spine.set_linewidth(1.4 if style_id == "bold_edge" else 0.9)
    ax.tick_params(
        direction=family["tick_dir"],
        top=family["tick_tr"],
        right=family["tick_tr"],
        colors=family["axis_color"],
        labelsize=8.5 * scale,
        length=3.5 * scale,
        width=0.8,
    )
    grid = family.get("grid")
    if grid:
        ax.grid(
            True,
            axis=grid["axis"],
            linestyle=grid["ls"],
            color=grid["color"],
            alpha=grid["alpha"],
            linewidth=0.8 * scale,
        )
    else:
        ax.grid(False)


def _draw_style_content(ax, style_id: str, *, scale: float = 1.0) -> None:
    """Draw a deliberately different research scene for each style family."""
    _style_axes(ax, style_id, scale=scale)
    colors = plot_utils.PALETTES["okabe_ito"]
    t = np.arange(1, 9)
    if style_id == "clean_open":
        ax.plot(t, [1.0, 1.4, 2.2, 1.9, 2.8, 2.6, 3.4, 3.8], color=colors[0], lw=2.2, marker="o", label="观测")
        ax.plot(t, [0.8, 1.2, 1.9, 2.2, 2.5, 2.8, 3.1, 3.5], color=colors[1], lw=1.8, ls=(0, (5, 2)), label="模型")
        ax.set(xlabel="时间 / 条件", ylabel="响应", xticks=[1, 4, 8], yticks=[1, 2, 3, 4])
    elif style_id == "soft_grid":
        x = np.arange(4)
        ax.bar(x - 0.18, [2.3, 3.1, 2.5, 3.8], width=0.34, color=colors[0], label="方案 A")
        ax.bar(x + 0.18, [1.8, 2.6, 2.9, 3.2], width=0.34, color=colors[1], label="方案 B")
        ax.set(xlabel="情景", ylabel="得分", xticks=x, xticklabels=["基准", "低负荷", "常态", "峰值"], yticks=[0, 1, 2, 3, 4])
    elif style_id == "framed_journal":
        rng = np.random.default_rng(17)
        x = np.linspace(0.2, 4.8, 28)
        y = 0.55 * x + 0.8 + rng.normal(0, 0.28, len(x))
        ax.scatter(x, y, s=20, color=colors[0], alpha=0.86, label="样本")
        ax.plot(x, 0.55 * x + 0.8, color=colors[1], lw=2, label="拟合")
        ax.set(xlabel="解释变量", ylabel="响应变量", xticks=[0, 2, 4], yticks=[1, 2, 3, 4])
    elif style_id == "minimal_bare":
        groups = [np.array([1.0, 1.3, 1.5, 1.8, 2.1]), np.array([1.8, 2.2, 2.4, 2.7, 3.0])]
        parts = ax.violinplot(groups, positions=[1, 2], widths=0.55, showmeans=True, showextrema=False)
        for body, color in zip(parts["bodies"], colors[:2]):
            body.set_facecolor(color)
            body.set_alpha(0.7)
            body.set_edgecolor("none")
        ax.scatter([1, 2], [1.5, 2.4], color=colors[2], s=32, zorder=4)
        ax.annotate("中位趋势", (2, 2.4), xytext=(2.15, 2.65), arrowprops={"arrowstyle": "-", "color": MUTED}, color=INK, fontsize=8.5 * scale)
        ax.set(xlabel="组别", ylabel="分布", xticks=[1, 2], xticklabels=["基准", "改进"])
    elif style_id == "bold_edge":
        labels = ["A", "B", "C", "D", "E"]
        vals = [2.4, 3.1, 2.6, 4.2, 3.5]
        bars = ax.bar(labels, vals, color=[colors[0], colors[0], colors[0], colors[1], colors[0]], width=0.68, edgecolor=INK, linewidth=1.4)
        ax.bar_label(bars, fmt="%.1f", padding=4, fontsize=8.5 * scale, color=INK)
        ax.set(xlabel="方案", ylabel="目标值", ylim=(0, 5), yticks=[0, 1, 2, 3, 4, 5])
    elif style_id == "crisp_dark":
        z = np.array([[0.2, 0.4, 0.7, 0.5], [0.6, 0.8, 0.9, 0.7], [0.4, 0.7, 0.6, 0.3], [0.1, 0.3, 0.5, 0.8]])
        image = ax.imshow(z, cmap="Blues", vmin=0, vmax=1, interpolation="nearest", aspect="auto")
        for (row, col), value in np.ndenumerate(z):
            ax.text(col, row, f"{value:.1f}", ha="center", va="center", color="white" if value > 0.55 else INK, fontsize=8.5 * scale)
        ax.set(xlabel="变量", ylabel="情景", xticks=range(4), yticks=range(4), xticklabels=["温度", "湿度", "流量", "压力"], yticklabels=["I", "II", "III", "IV"])
        ax.figure.colorbar(image, ax=ax, fraction=0.046, pad=0.04, label="标准化值")
    elif style_id == "nature":
        mean = 1.2 + 0.35 * np.log1p(t) + 0.12 * np.sin(t)
        lo, hi = mean - 0.18, mean + 0.18
        ax.fill_between(t, lo, hi, color=colors[0], alpha=0.14, linewidth=0)
        ax.plot(t, mean, color="#0F4D92", lw=1.7, marker="o", ms=3.4)
        ax.scatter([3, 7], [mean[2] + 0.24, mean[6] - 0.12], color="#B64342", s=18, zorder=4)
        ax.text(8.05, mean[-1], "结果", va="center", color="#0F4D92", fontsize=8.5 * scale)
        ax.set(xlabel="时间", ylabel="效应", xticks=[1, 4, 8], yticks=[1, 1.5, 2])
    ax.set_title("")
    ax.legend(loc="upper left", frameon=(style_id == "framed_journal"), fontsize=8 * scale, ncol=2, handlelength=1.6)


def _draw_style_card(fig, x: float, y: float, w: float, h: float, index: int, style_id: str) -> None:
    title, desc, use = STYLE_COPY[style_id]
    family = NATURE_CARD_FAMILY if style_id == "nature" else plot_utils.STYLE_FAMILIES[style_id]
    card = fig.add_axes([x, y, w, h])
    card.set_axis_off()
    card.add_patch(
        FancyBboxPatch(
            (0, 0),
            1,
            1,
            boxstyle="round,pad=0.012,rounding_size=0.018",
            facecolor=CARD,
            edgecolor=RULE,
            linewidth=1.0,
            transform=card.transAxes,
        )
    )
    card.text(0.04, 0.90, f"{index:02d}", color=TEAL, fontsize=18, weight="bold", va="center")
    card.text(0.13, 0.90, title, color=INK, fontsize=15, weight="bold", va="center")
    card.text(0.96, 0.90, style_id, color=TEAL, fontsize=9, family="DejaVu Sans Mono", ha="right", va="center")
    card.text(0.04, 0.80, desc, color=MUTED, fontsize=9.3, va="center")
    card.text(0.04, 0.72, f"适合：{use}", color=MUTED, fontsize=8.6, va="center")
    chart = fig.add_axes([x + 0.045 * w, y + 0.095 * h, 0.91 * w, 0.52 * h])
    _draw_style_content(chart, style_id, scale=0.86)


def render_styles(path: Path) -> None:
    _setup_text()
    fig = plt.figure(figsize=(18, 14), dpi=180, facecolor=PAPER)
    fig.text(0.045, 0.957, "MATHAGENT  /  FIGURE SYSTEM", color=TEAL, fontsize=10, weight="bold")
    fig.text(0.045, 0.925, "数据图版式卡", color=INK, fontsize=30, weight="bold")
    fig.text(0.045, 0.902, "Chart style cards", color=MUTED, fontsize=15)
    fig.text(0.955, 0.925, "STYLE  ·  07", color=TEAL, fontsize=10, family="DejaVu Sans Mono", ha="right")
    fig.text(0.045, 0.872, "不同版式使用不同科研表达场景。请先判断读者任务，再选择版式 ID，最后选择色板。", color=MUTED, fontsize=11)
    fig.add_artist(plt.Line2D([0.045, 0.955], [0.848, 0.848], color=RULE, linewidth=1.0, transform=fig.transFigure))
    xs = [0.045, 0.515]
    ys = [0.62, 0.405, 0.19, -0.025]
    style_ids = [*plot_utils.STYLE_FAMILIES, "nature"]
    for i, style_id in enumerate(style_ids, 1):
        _draw_style_card(fig, xs[(i - 1) % 2], ys[(i - 1) // 2], 0.44, 0.19, i, style_id)
    x, y, w, h = 0.515, -0.025, 0.44, 0.19
    callout = fig.add_axes([x, y, w, h])
    callout.set_axis_off()
    callout.add_patch(FancyBboxPatch((0, 0), 1, 1, boxstyle="round,pad=0.012,rounding_size=0.018", facecolor="#EAF4F2", edgecolor="#B7D9D3", linewidth=1.0, transform=callout.transAxes))
    callout.text(0.07, 0.77, "选择顺序", color=TEAL, fontsize=17, weight="bold")
    callout.text(0.07, 0.56, "① 研究任务  ② 版式骨架", color=INK, fontsize=12)
    callout.text(0.07, 0.39, "③ 色板  ④ 栏宽与灰度复核", color=INK, fontsize=12)
    callout.text(0.07, 0.19, '示例：`crisp_dark + nature`', color=TEAL, fontsize=11, family="DejaVu Sans Mono")
    catalogue = [[i, style_id] for i, style_id in enumerate([*plot_utils.STYLE_FAMILIES, "nature"], 1)]
    fig.savefig(path, dpi=180, facecolor=PAPER, bbox_inches="tight", metadata={"MathAgentCatalogue": json.dumps(catalogue, ensure_ascii=False)})
    plt.close(fig)


def render_individual_style_cards(out: Path) -> None:
    """Create seven large cards so a user never has to inspect a tiny contact sheet."""
    out.mkdir(parents=True, exist_ok=True)
    for index, style_id in enumerate([*plot_utils.STYLE_FAMILIES, "nature"], 1):
        title, desc, use = STYLE_COPY[style_id]
        fig = plt.figure(figsize=(10.5, 7.2), dpi=220, facecolor=PAPER)
        fig.text(0.075, 0.925, f"{index:02d}", color=TEAL, fontsize=25, weight="bold")
        fig.text(0.17, 0.925, title, color=INK, fontsize=25, weight="bold")
        fig.text(0.925, 0.928, style_id, color=TEAL, fontsize=12, family="DejaVu Sans Mono", ha="right")
        fig.text(0.075, 0.875, desc, color=MUTED, fontsize=13)
        fig.text(0.075, 0.835, f"适合：{use}", color=MUTED, fontsize=11)
        ax = fig.add_axes([0.10, 0.16, 0.82, 0.58])
        _draw_style_content(ax, style_id, scale=1.2)
        fig.text(0.075, 0.075, "示例数据仅用于比较视觉语言。实际任务仍需依据研究目的、数据结构和论文栏宽重新绘制。", color=MUTED, fontsize=9.5)
        fig.savefig(out / f"{index:02d}_{style_id}.png", dpi=220, facecolor=PAPER, bbox_inches="tight")
        plt.close(fig)


def _draw_palette_card(ax, index: int, pid: str, colors: list[str], category: str) -> None:
    ax.set_axis_off()
    ax.add_patch(FancyBboxPatch((0, 0), 1, 1, boxstyle="round,pad=0.008,rounding_size=0.015", facecolor=CARD, edgecolor=RULE, linewidth=0.8, transform=ax.transAxes))
    ax.text(0.035, 0.78, f"{index:02d}", color=TEAL if category == "常规" else "#A75B1D", fontsize=10.5, weight="bold", va="center")
    ax.text(0.135, 0.78, pid, color=INK, fontsize=8.1, family="DejaVu Sans Mono", va="center")
    ax.text(0.96, 0.78, category, color=TEAL if category == "常规" else "#A75B1D", fontsize=7.0, weight="bold", ha="right", va="center")
    n = len(colors)
    left, bottom, width, height = 0.035, 0.30, 0.93, 0.30
    for i, color in enumerate(colors):
        ax.add_patch(Rectangle((left + width * i / n, bottom), width / n + 0.001, height, facecolor=color, edgecolor="white", linewidth=0.6, transform=ax.transAxes))
    # A gray strip gives a quick print-safety cue without claiming formal WCAG compliance.
    for i, color in enumerate(colors):
        ax.add_patch(Rectangle((left + width * i / n, 0.13), width / n + 0.001, 0.08, facecolor=_gray(color), edgecolor="white", linewidth=0.5, transform=ax.transAxes))
    ax.text(0.035, 0.06, "灰度校样", color=MUTED, fontsize=6.2, va="center")
    ax.text(0.96, 0.06, f"{len(colors)} 色", color=MUTED, fontsize=6.2, ha="right", va="center")


def render_palettes(path: Path) -> None:
    _setup_text()
    ids = list(plot_utils.PALETTES)
    assert len(ids) == 54, f"expected 54 live palettes, got {len(ids)}"
    fig = plt.figure(figsize=(15, 25), dpi=180, facecolor=PAPER)
    fig.text(0.045, 0.974, "MATHAGENT  /  FIGURE SYSTEM", color=TEAL, fontsize=9, weight="bold")
    fig.text(0.045, 0.953, "数据图色卡", color=INK, fontsize=26, weight="bold")
    fig.text(0.045, 0.939, "Palette cards", color=MUTED, fontsize=13)
    fig.text(0.955, 0.95, "PALETTE  ·  54", color=TEAL, fontsize=9, family="DejaVu Sans Mono", ha="right")
    fig.text(0.045, 0.921, "每一行从左到右取色。常规色板与 CNS 参考色板分区展示，底部灰条用于快速判断打印层次。", color=MUTED, fontsize=9.2)
    fig.add_artist(plt.Line2D([0.045, 0.955], [0.905, 0.905], color=RULE, linewidth=1.0, transform=fig.transFigure))
    cols = 3
    rows = (len(ids) + cols - 1) // cols
    x0, gap, w = 0.045, 0.018, 0.29
    top, row_h, row_gap = 0.882, 0.038, 0.006
    for i, pid in enumerate(ids):
        col, row = i % cols, i // cols
        x = x0 + col * (w + gap)
        y = top - row * (row_h + row_gap) - row_h
        category = "CNS" if pid.startswith("cns_") else "常规"
        ax = fig.add_axes([x, y, w, row_h])
        _draw_palette_card(ax, i + 1, pid, list(plot_utils.PALETTES[pid]), category)
    footer_y = top - rows * (row_h + row_gap) - 0.015
    fig.text(0.045, footer_y, "选择示例：第 16 行 `ocean`，或直接告诉 Agent “常规色板 16”。CNS 色板可以使用完整 ID 或学科别名。", color=INK, fontsize=9)
    fig.text(0.045, footer_y - 0.018, "色卡只帮助选择。最终图表仍需按数据密度、灰度可读性、色觉友好性和论文栏宽进行审查。", color=MUTED, fontsize=8)
    catalogue = [[i, pid] for i, pid in enumerate(ids, 1)]
    fig.savefig(path, dpi=180, facecolor=PAPER, metadata={"MathAgentCatalogue": json.dumps(catalogue, ensure_ascii=False)})
    plt.close(fig)


def main() -> None:
    out = ROOT / "assets" / "gallery_guides"
    out.mkdir(parents=True, exist_ok=True)
    render_styles(out / "styles_v2.png")
    render_individual_style_cards(out / "style_cards_v2")
    render_palettes(out / "palettes_v2.png")
    print({"styles": 7, "palettes": len(plot_utils.PALETTES), "output": str(out)})


if __name__ == "__main__":
    main()

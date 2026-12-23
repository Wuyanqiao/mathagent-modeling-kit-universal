"""Draw the numbered offline gallery guides from the same selectors exposed to agents.

Run with the kit Python. No sample project, image service, or external assets are needed.
"""

from __future__ import annotations

import json
import sys
from contextlib import chdir
from pathlib import Path
from tempfile import TemporaryDirectory

import matplotlib as mpl
from matplotlib import font_manager
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure
from matplotlib.patches import Rectangle

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from mathagent_kit import gallery  # noqa: E402


DPI = 160
INK, MUTED, TEAL = "#172F42", "#506678", "#027568"
BROWN, RULE = "#965122", "#CFDCE1"


def chinese_font() -> str:
    installed = set(font_manager.get_font_names())
    for family in ("Microsoft YaHei", "Noto Sans CJK SC", "Source Han Sans SC", "PingFang SC", "SimHei"):
        if family in installed:
            return family
    raise RuntimeError("Install a Chinese sans-serif font before rebuilding the gallery guides.")


class Guide:
    """Lay out one sheet in pixels, using the catalogue's native row-major order."""

    def __init__(self, section, width, height, title, subtitle, caption):
        self.section = section
        result = gallery.browse(section, limit=100)
        self.items = result["items"]
        if result["total"] != len(self.items):
            raise ValueError("The guide must include all records, including subsequent pages.")
        self.width = width
        self.height = height
        self.font = chinese_font()
        self.fig = Figure(figsize=(width/DPI, height/DPI), dpi=DPI, facecolor="white")
        self.canvas = FigureCanvasAgg(self.fig)
        self.rect(58, 39, 16, 16, TEAL)
        self.text(86, 47, "MATHAGENT    /    FIGURE LIBRARY", 21, TEAL, bold=True)
        self.text(width-58, 47, caption, 21, MUTED, right=True)
        self.text(56, 107, title, 44, INK, bold=True)
        self.text(58, 164, subtitle, 24, MUTED)
        self.rect(58, 200, width-116, 2, RULE)

    def rect(self, left, top, w, h, color):
        self.fig.add_artist(Rectangle(
            (left/self.width, 1-(top+h)/self.height), w/self.width, h/self.height,
            transform=self.fig.transFigure, facecolor=color, linewidth=0, edgecolor="none",
        ))

    def text(self, x, y, label, size, color, *, bold=False, code=False, right=False):
        self.fig.text(
            x/self.width, 1-y/self.height, label, fontsize=size*72/DPI, color=color,
            fontfamily="DejaVu Sans Mono" if code else self.font, fontweight="bold" if bold else "normal",
            ha="right" if right else "left", va="center",
        )

    def save(self):
        path = gallery.SHEETS / f"{self.section}.png"
        path.parent.mkdir(parents=True, exist_ok=True)
        # Embedding the exact order lets tests catch stale assets after a catalogue update.
        order = [(r["number"], r["id"]) for r in self.items]
        self.canvas.print_png(path, metadata={"MathAgentCatalogue": json.dumps(order)})
        print(f"{path.name}: {len(order)} entries, {self.canvas.get_width_height()}")


def palettes():
    guide = Guide(
        "palettes", 1800, 1980, "数据图配色    /    Color palettes",
        "从左到右逐行编号。可直接告诉 Agent 编号，或说“第 2 排第 3 套”。同一组色块从左到右依次取色。",
        "常规   BUILT-IN      /      期刊与学科   CNS",
    )
    if len(guide.items) > 54:
        raise ValueError("More than 18 rows of palettes. Extend the sheet before rebuilding.")
    for index, item in enumerate(guide.items):
        row, col = divmod(index, 3)
        x, y = 58+col*572, 240+row*96
        cns = item["category"] == "cns"
        tint = BROWN if cns else TEAL
        guide.text(x, y, f"{item['number']:02d}", 26, tint, code=True, bold=True)
        guide.text(x+53, y, item["id"], 23, INK, code=True)
        guide.text(x+540, y, "CNS" if cns else "常规", 19, tint, right=True, bold=True)
        swatches = item["colors"]
        stops = [round(i * 541 / len(swatches)) for i in range(len(swatches)+1)]
        for color, start, end in zip(swatches, stops, stops[1:]):
            guide.rect(x+start, y+22, end-start-2, 36, color)
    guide.rect(58, 1940, 1684, 2, RULE)
    guide.save()


def styles():
    guide = Guide(
        "styles", 1540, 1770, "数据图版式    /    Chart styles",
        "各图使用同一组演示数据和 Okabe-Ito 色板。观察轴框、刻度、网格、图例和线条的变化。",
        "版式对照    /    STYLES",
    )
    if len(guide.items) != 7:
        raise ValueError("Update the two-column layout to match the new set of styles.")
    plot = gallery.renderer()
    with TemporaryDirectory(prefix="gallery-guide-") as folder, chdir(folder):
        Path(".mh").mkdir()
        Path("CLAUDE.md").write_text("<!-- MH_FIGURE_SEED_NAME=gallery-guide -->\n", encoding="utf-8")
        for index, item in enumerate(guide.items):
            row, col = divmod(index, 2)
            x, y = 58+col*734, 248+row*379
            name, _, detail = item["name"].partition(" · ")
            guide.text(x, y, f"{item['number']:02d}", 31, TEAL, code=True, bold=True)
            guide.text(x+60, y, name, 31, INK, bold=True)
            guide.text(x+690, y, item["id"], 24, TEAL, right=True, code=True)
            guide.text(x, y+44, detail, 23, MUTED)
            guide.rect(x, y+332, 690, 2, RULE)
            answers = {
                "confirmed": True, "figure_style": item["figure_style"],
                "figure_style_family": item["figure_style_family"],
                "figure_palette": "okabe_ito", "figure_language": "en",
            }
            Path(".mh/writing_spec.json").write_text(json.dumps({"intake": answers}), encoding="utf-8")
            with mpl.rc_context():
                plot.setup_style()
                ax = guide.fig.add_axes([
                    (x+60)/guide.width, 1-(y+253)/guide.height,
                    610/guide.width, 172/guide.height,
                ])
                times = range(1, 7)
                ax.bar(times, [1.5, 2.6, 2.1, 4.2, 2.8, 4.1],
                       width=0.60, label="A", color=plot.PALETTE[0])
                ax.plot(times, [1.2, 2.2, 3.6, 3.1, 2.7, 5.3],
                        marker="o", label="B", color=plot.PALETTE[1])
                ax.set_xticks(list(times))
                ax.set_yticks([0, 2, 4, 6])
                ax.set_ylim(0, 6.3)
                ax.set_axisbelow(True)
                ax.legend(loc="upper left", ncols=2, fontsize=9, handlelength=1.3, columnspacing=1.3)
    guide.rect(792, 1354, 690, 365, "#ECF6F4")
    guide.text(825, 1415, "如何选择    /    Quick selection", 29, TEAL, bold=True)
    guide.text(825, 1484, "先报版式编号，再从配色页选择色板。", 26, INK)
    guide.text(825, 1534, "例如“版式 02，配色 08”。", 26, INK)
    guide.text(825, 1606, "标准学术版式可调整六个细节。", 23, MUTED)
    guide.text(825, 1651, "Nature 版式仅开放网格与线宽调整。", 23, MUTED)
    guide.save()


if __name__ == "__main__":
    palettes()
    styles()

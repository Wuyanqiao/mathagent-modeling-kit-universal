"""Regenerate the two open design examples. Only simulated values are used."""
from pathlib import Path
import sys
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_figure_samples import ROOT, DEST, NOTES, annotate, optics, plates

sys.path.insert(0, str(ROOT / "benchmarks/figure_design"))
import response as risk
import denominator as share


def examples():
    risk.validate()
    d = np.linspace(*risk.TIME, 401)
    intensity = np.linspace(*risk.ARRIVALS, 561)
    field = risk.exceed(intensity[:, None], d, risk.BASE)
    theme = plates.theme_for(risk.STYLE, risk.WIDTH)
    with plates.drawing(theme):
        s = plates.Sheet({}, theme)
        s.canvas(104)
        a, b, c = s.axis(15, 11, 63, 57), s.axis(97, 11, 54, 38), s.axis(97, 69, 54, 20)
        risk.surface(s, a, d, field)
        risk.section(s, b, d)
        risk.switches(s, c)
        for ax in (a, b, c):
            ax.set_xticks([5.2, 5.6, 6, 6.4, 6.8, 7.2])
        yield "boundary", s, "追踪同一临界点。在哪种情景、哪个位置，需要改变行动？"

    rng = np.random.default_rng(1628)
    x = np.exp(rng.uniform(np.log(450), np.log(5200), 180))
    y = 180 + 0.28 * x * np.exp(rng.normal(0, 0.21, len(x)))
    labels = ("产出", "损耗量")
    pairs, counts = share.compare(x, y)
    with plates.drawing(theme):
        s = plates.Sheet({}, theme)
        s.canvas(121)
        share.raw(s, s.axis(17, 12, 57, 49), x, y, labels, "千克")
        share.pair_geometry(s, s.axis(95, 12, 57, 49), pairs, labels)
        share.band_summary(s, s.axis(12, 85, 139, 36), counts, labels)
        yield "identity", s, "看两条界线之间。损耗量与损耗比例何时给出相反判断？配对之间有依赖。"


def build(destination=DEST.parent / "arguments"):
    destination.mkdir(exist_ok=True, parents=True)
    for key, sheet, note in examples():
        NOTES[key] = note
        annotate(sheet.fig, key, sheet.w)
        report = optics.inspect_figure(sheet.fig, sheet.w)
        print(key, report["ok"], report["issues"])
        if not report["ok"]:
            raise ValueError(f"Review {key}")
        sheet.fig.canvas.print_figure(destination / (key + ".png"), dpi=170,
                                      metadata={"Title": "合成示例 · " + note})
        sheet.fig.clear()


if __name__ == "__main__":
    build()

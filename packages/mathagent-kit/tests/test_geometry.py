"""Independent arithmetic, support and printed marks for authored figures."""

from fractions import Fraction
from itertools import combinations
import json

import numpy as np
import pandas as pd
import pytest

from kit_test_support import KIT_ROOT
from mathagent_kit import geometry as g, optics, plates


@pytest.mark.parametrize("sense", ["min", "max"])
def test_hull_against_all_intersections(sense):
    """Exhaust all cells of the arrangement, not a grid over x."""
    rng = np.random.default_rng(217)
    choose = min if sense == "min" else max
    for _ in range(15):
        options = {str(i): tuple(map(int, row)) for i, row in enumerate(rng.integers(-7, 8, (9, 2)))}
        env = g.envelope(options, (-4, 6), sense=sense)
        cuts = {-4, 6}
        for (a, b), (c, d) in combinations(options.values(), 2):
            if b != d and -4 < (c - a) / (b - d) < 6:
                cuts.add(Fraction(c - a, b - d))
        ordered = sorted(cuts)
        midpoints = [Fraction(a + b) / 2 for a, b in zip(ordered, ordered[1:])]
        knots = {Fraction(k["exact"][0]): k for k in env["knots"]}
        assert knots.keys() <= cuts
        for x in [*cuts, *midpoints]:
            scores = {k: a + b * x for k, (a, b) in options.items()}
            best = choose(scores.values())
            if x in knots:
                winners = knots[x]["winners"]
                assert Fraction(knots[x]["exact"][1]) == best
            else:
                span, = (s for s in env["intervals"] if s["lo"] < x < s["hi"])
                winners = span["winners"]
            assert sorted(winners) == sorted(k for k, value in scores.items() if value == best)
        json.dumps(env, allow_nan=False)


def test_point_only_winners_and_coincident_lines():
    env = g.envelope(
        {"u": (0, 0.3), "v": (0, "3/10"), "w": (0.1, 0.2), "z": (0.2, 0.1)},
        (0, 2), sense="min",
    )
    assert env["knots"][1]["exact"] == ["1", "3/10"]
    assert env["knots"][1]["winners"] == ["u", "v", "w", "z"]
    assert [s["winners"] for s in env["intervals"]] == [["u", "v"], ["z"]]
    tiny = g.envelope({"a": (0, 1), "b": (1, 0), "c": (2.0000001, -1)}, (0, 2), sense="min")
    assert tiny["intervals"][1] == {"lo": 1, "hi": 1.0000001, "winners": ["b"]}


def test_no_overlapping_or_extrapolated_regions():
    for intervals in ([(0, 2, "a"), (1, 3, "b")], [(2, 1, "a")], [(0, 4, "b")]):
        with pytest.raises(ValueError):
            g.regions(intervals, (0, 3))
    assert g.regions([(1, 2, "a")], (0, 3))["gaps"] == [[0, 1], [2, 3]]
    with pytest.raises(ValueError):
        g.envelope({"A": (1, np.inf)}, (0, 1), sense="max")
    with pytest.raises(ValueError):
        g.envelope({"A": (1, 3)}, (0, 1), sense="cheapest")


@pytest.fixture
def sheet():
    theme = plates.theme_for({"figure_palette": "ocean", "figure_style_family": "soft_grid"}, 165)
    with plates.drawing(theme):
        s = plates.Sheet({}, theme)
        s.canvas(120)
        yield s


def test_exact_support_and_gaps(sheet):
    ax = sheet.axis(17, 13, 125, 55)
    x = [3, 0, 4, 4, 3, 0.5, 2, 7, -1, np.nan]
    y = [3, 0, 5, 4, 2, 0, 10, 8, 7, 4]
    out = g.profile(sheet, ax, x, y, [0, 1, 2, 3, 4], xlabel="x", ylabel="y")
    assert (out["n"], out["outside"], out["nonfinite"]) == (7, 2, 1)
    assert [b["n"] for b in out["bins"]] == [2, 0, 1, 4]
    assert all("y_median" not in b for b in out["bins"][:-1])
    assert out["bins"][-1]["y_median"] == 3.5
    assert out["bins"][-1]["q3"] == 4.25
    assert all(line.get_xdata()[0] == line.get_xdata()[1] for line in ax.lines)
    with pytest.raises(ValueError):
        g.profile(sheet, ax, x, y, [0, 2, 2], xlabel="x", ylabel="y")
    with pytest.raises(ValueError):
        g.profile(sheet, ax, pd.Series(x), pd.Series(y)[::-1], [0, 4], xlabel="x", ylabel="y")


def test_authored_figure_at_print_width(sheet, tmp_path):
    a = sheet.axis(17, 13, 59, 56)
    b = sheet.axis(99, 13, 60, 56)
    d = sheet.axis(17, 95, 142, 10)
    env = g.envelope({"A": (0, 1), "B": (6, 0)}, (0, 10), sense="min")
    facts = dict(
        model=g.plot_envelope(sheet, a, env, xlabel="Hours", ylabel="Cost (USD)"),
        observed=g.profile(
            sheet, b, np.arange(11), [0, 2, 2, 3, 3, 6, 6, 7, 5, 5, 8],
            [0, 3, 6, 10], xlabel="Hours", ylabel="Cost (USD)",
        ),
        actions=g.decision_strip(
            sheet, d, {
                "Base": env,
                "Limits": g.regions([(0, 4, "A"), (7, 10, "B")], (0, 10)),
            }, xlabel="Hours",
        ),
    )
    assert not facts["actions"]["unlabelled"]
    assert [(p.get_x(), p.get_width()) for p in d.patches] == [(0, 6), (6, 4), (0, 4), (7, 3)]
    facts["case"] = g.witness(sheet, [(a, 4, 4), (b, 4, 3)], tag="P")
    assert [k["y"] for k in facts["case"]["positions"]] == [4, 3]
    json.dumps(facts, allow_nan=False)
    with pytest.raises(ValueError):
        g.witness(sheet, [(a, -3, -2), (b, 4, 3)], tag="Q")
    out = optics.finish(sheet.fig, tmp_path / "linked", dpi=300)
    assert out["ok"], out["issues"]


def test_label_budget_never_expands_tiny_region(sheet):
    a = sheet.axis(17, 13, 65, 18)
    spans = g.regions([(0.1, 0.101, "X")], (0, 1))
    facts = g.decision_strip(sheet, a, {"narrow": spans}, xlabel="Weight")
    assert facts["unlabelled"][0]["winners"] == ["X"]
    assert a.patches[0].get_width() == pytest.approx(0.001)
    with pytest.raises(ValueError):
        g.decision_strip(sheet, a, {"x": spans, "y": g.regions([], (0, 2))}, xlabel="Weight")

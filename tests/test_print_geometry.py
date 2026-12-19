"""Analytic figure pairs. Real PDF export and real raster proofs exercise separate paths."""
import json

import numpy as np
import pytest
from matplotlib import rc_context
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure

from kit_test_support import make_confirmed_intake
from mathagent_kit import gallery, intake, optics, studio, visual_profile


def figure(w=6.2, h=2.6):
    f = Figure(figsize=(w, h), dpi=160)
    FigureCanvasAgg(f)
    return f


@pytest.mark.parametrize("preset,strict", [("cumcm", True), ("cumcm-docx", True), ("mcm", False)])
def test_profiles(preset, strict):
    result = intake.describe_intake(make_confirmed_intake(preset=preset, data_source="none"))
    profile = result["answers"]["visual_profile"]
    assert profile["no_in_figure_suptitle"] is strict
    f = figure()
    f._mh_visual_profile = profile
    ax = f.subplots()
    ax.set_title("Heading")
    assert any(v["code"] == "panel_title" for v in optics.inspect_figure(f)["issues"]) is strict
    extra = {"visual_profile": {"no_in_figure_suptitle": not strict}}
    doc = intake.describe_intake(make_confirmed_intake(preset=preset, data_source="none", extra=extra))
    assert doc["answers"]["visual_profile"]["no_in_figure_suptitle"] is not strict


@pytest.mark.parametrize("setting", [{"grid_2x2":"skip"}, {"no_in_figure_suptitle":"no"}, {"x":1},
                                      {"column_mm":175}, {"minimum_gap_pt":float("nan")}])
def test_bad_settings(setting):
    result = intake.describe_intake(make_confirmed_intake(data_source="none", extra={"visual_profile":setting}))
    assert not result["ready"]


def test_panels_and_exported_caption():
    f = figure(h=5)
    f._mh_visual_profile = visual_profile.normalize("cumcm", {"grid_2x2":"avoid"})
    axes = f.subplots(2,2).flat
    for i, ax in enumerate(axes):
        ax.set_title(f"({chr(97+i)}) panel")
    f.suptitle("Key finding")
    codes = {v["code"] for v in optics.inspect_figure(f)["issues"]}
    assert {"grid_2x2", "figure_title"} <= codes and "panel_title" not in codes
    f.axes[0].set_title("A misleadingly long title")
    assert "panel_title" in {v["code"] for v in optics.inspect_figure(f)["issues"]}
    notes = []
    visual_profile.layout.move_caption(f, f._mh_visual_profile, notes)
    assert "long title" in notes[0] and f.axes[0].get_title() == "(a)"


def test_column_bound_and_refresh(tmp_path, monkeypatch):
    w = tmp_path
    monkeypatch.chdir(w)
    opts = intake.describe_intake(make_confirmed_intake(data_source="none", extra={"journal_profile":"ieee_full"}))
    assert opts["ready"] and "182" in str(opts["confirmation"]["visual_warnings"])
    (w/".mh").mkdir()
    (w/".mh/writing_spec.json").write_text(json.dumps({"intake":opts["answers"]}))
    (w/"paper").mkdir()
    (w/"paper/main.tex").write_text(r"\documentclass{cumcmthesis}")
    r = gallery.renderer()
    assert r.project_publisher_width_in("ieee_full", w) <= 6.30
    with pytest.raises(ValueError):
        studio._width(w, opts["answers"], 182)
    (w/"paper/main.log").write_text("* \\textwidth=361.35pt\n")
    assert r.project_publisher_width_in("ieee_full", w) == pytest.approx(5)
    f = figure()
    r.set_paper_placement(f, textwidth_in=7.65)
    assert f._mh_paper_placement["textwidth_in"] == pytest.approx(5)


@pytest.mark.parametrize("kind,code", [("right", "twin_axis_intrusion"), ("bar", "colorbar_intrusion"),
                                         ("rotation", "ticks_overlap")])
@pytest.mark.parametrize("fail", [True, False])
def test_axis_spacing(tmp_path, kind, code, fail):
    with rc_context({"font.size":8, "pdf.fonttype":42}):
        f = figure()
        x = np.linspace(-2, 2, 50)
        y = np.exp(-x*x)
        ax = f.add_axes([.1,.25,.3,.69])
        neighbor = f.add_axes([.51 if fail else .66,.25,.3,.69])
        neighbor.plot(x, y)
        neighbor.set_ylabel("Density")
        if kind == "right":
            ax.plot(x, np.cumsum(y))
            right = ax.twinx()
            right.plot(x,y)
            right.set_ylabel("Rate per cycle", labelpad=35 if fail else 2)
        elif kind == "bar":
            side = f.add_axes([.43,.25,.016,.69])
            f.colorbar(ax.imshow(np.outer(y,y), aspect="auto"), cax=side, label="Error (K)")
        else:
            ax.plot(x, y)
            ax.set_xticks([-1, -.95 if fail else -.4, 1], ["Spring","Autumn","Winter"], rotation=40, ha="right")
        issues = optics.inspect_figure(f)["issues"]
        assert (code in {issue["code"] for issue in issues}) is fail
        path = tmp_path/"pair.pdf"
        f.canvas.print_figure(path)
        clashes = visual_profile.pdf_issues(path)
        assert bool(clashes) is fail, clashes


@pytest.mark.parametrize("reverse", [False, True])
def test_outside_locator_ticks_do_not_count_as_printed_labels(reverse):
    f = figure()
    ax = f.add_axes([.1,.25,.3,.69])
    ax.twinx().set_ylabel("Time")
    other = f.add_axes([.66,.25,.3,.69])
    other.set_xticks([0,1])
    ax.set_xticks([0,1,1.87 if not reverse else -.87], ["0","1","Off-screen tick"])
    ax.set_xlim(*(1,0) if reverse else (0,1))
    assert not [v for v in optics.inspect_figure(f)["issues"] if v["code"] == "twin_axis_intrusion"]

"""Exercise actual Matplotlib artists created from confirmed project preferences."""

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "vendor" / "shared-scripts"))
import plot_utils as plot


def _write(root, **choices):
    path = root / ".mh" / "writing_spec.json"
    path.parent.mkdir(exist_ok=True)
    answers = {
        "confirmed": True, "figure_style": "academic", "figure_style_family": "auto",
        "figure_style_custom": {}, "figure_palette": "ocean", **choices,
    }
    spec = {"language": "en", "intake": answers}
    path.write_text(json.dumps(spec), encoding="utf-8")
    return spec


@pytest.fixture
def canvas(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    plt = plot._get_plt()
    with plt.rc_context():
        yield plt
        plt.close("all")


@pytest.mark.parametrize("name", list(plot.STYLE_FAMILIES))
def test_select_each_family_and_preserve_helper_style(tmp_path, canvas, name):
    _write(tmp_path, figure_style_family=name)
    plot.setup_style("nature")
    style = plot.STYLE_FAMILIES[name]
    assert not plot._NATURE_ACTIVE
    assert plot.PALETTE == [c.upper() for c in plot.PALETTES["ocean"]]
    fig, ax = canvas.subplots()
    line, = ax.plot([1, 2], [4, 2], label="results")
    bars = ax.bar([1, 2], [2, 3])
    plot.declutter_axes(ax, grid=True)
    assert plot.auto_legend(ax, outside=False).get_frame_on() == style["legend_frame"]
    assert line.get_linewidth() == style["lw"]
    assert bars[0].get_linewidth() == {"white": 1.0, "none": 0.0, "white_bold": 1.5}[style["patch_edge"]]
    assert {k for k, v in ax.spines.items() if v.get_visible()} == set(style["spines"])
    axis = (style["grid"] or {}).get("axis")
    assert any(line.get_visible() for line in ax.get_xgridlines()) == (axis == "both")
    assert any(line.get_visible() for line in ax.get_ygridlines()) == (axis in ("y", "both"))


def test_custom_overrides_only_selected_dimensions_and_resets(tmp_path, canvas):
    from matplotlib.colors import to_hex

    (tmp_path / "CLAUDE.md").write_text(
        "MH_DATA_FIG_STYLE=clean_open\nMH_DATA_FIG_STYLE_CUSTOM=grid:both;bg:graytint\n",
        encoding="utf-8",
    )
    _write(tmp_path, figure_style_family="crisp_dark", figure_style_custom={"lw": "thick"})
    plot.setup_style()
    _, ax = canvas.subplots()
    assert ax.spines["top"].get_visible()
    assert to_hex(ax.get_facecolor()) == "#ffffff"
    assert not any(g.get_visible() for g in ax.get_ygridlines())
    assert ax.plot([1, 2])[0].get_linewidth() == 2.1
    assert canvas.rcParams["legend.frameon"]

    _write(tmp_path, figure_style_family="crisp_dark", figure_style_custom={
        "frame": "open", "legend": "noframe", "lw": "thin",
        "bg": "graytint", "grid": "y", "font": "large",
    })
    plot.setup_style()
    _, ax = canvas.subplots()
    assert not ax.spines["right"].get_visible()
    assert to_hex(ax.get_facecolor()) == "#f7f8fa"
    assert not any(g.get_visible() for g in ax.get_xgridlines())
    assert all(g.get_visible() for g in ax.get_ygridlines())
    assert ax.plot([1, 2])[0].get_linewidth() == 1.7
    assert not canvas.rcParams["legend.frameon"]
    assert ax.set_xlabel("x").get_fontsize() == 14

    _write(tmp_path, figure_style_family="framed_journal")
    plot.setup_style()
    assert plot._read_style_custom_marker() is None
    assert canvas.rcParams["axes.grid.axis"] == "both"
    assert canvas.rcParams["font.size"] == 11
    assert to_hex(canvas.rcParams["axes.facecolor"]) == "#ffffff"


@pytest.mark.parametrize("engine", ["academic", "nature"])
def test_all_fixed_palettes_reach_plot_artists(tmp_path, canvas, engine):
    from matplotlib.colors import to_hex

    assert len(plot.PALETTES) == 54
    for name, colors in plot.PALETTES.items():
        _write(tmp_path, figure_style=engine, figure_palette=name)
        plot.setup_style()
        expected = [color.upper() for color in colors]
        assert plot.PALETTE == expected, name
        fig, ax = canvas.subplots()
        actual = [to_hex(ax.plot([0, i + 1])[0].get_color()).upper() for i in range(len(colors))]
        assert actual == expected, name
        canvas.close(fig)


@pytest.mark.parametrize("engine", ["academic", "nature"])
def test_confirmed_custom_hex_from_target_workspace(tmp_path, canvas, monkeypatch, engine):
    colors = ["#804020", "#132649"]
    (tmp_path / "CLAUDE.md").write_text("MH_DATA_FIG_COLORS=#555555,#333333", encoding="utf-8")
    spec = _write(tmp_path, figure_style=engine, figure_palette="custom", figure_colors=colors)
    plot.setup_style()
    assert plot.PALETTE == colors
    monkeypatch.chdir(tmp_path.parent)
    assert plot._resolve_named_palette("custom", spec, workspace=tmp_path) == ("custom", colors)
    assert plot._resolve_named_palette("custom", workspace=tmp_path) == ("custom", colors)


def test_legacy_marker_only_and_explicit_auto(tmp_path, canvas):
    (tmp_path / "CLAUDE.md").write_text(
        "MH_DATA_FIG_STYLE=crisp_dark\nMH_DATA_FIG_PALETTE=custom\n"
        "MH_DATA_FIG_COLORS=#804020,#132649\n", encoding="utf-8",
    )
    plot.setup_style()
    assert plot.PALETTE == ["#804020", "#132649"]
    assert canvas.rcParams["axes.spines.top"]
    _write(tmp_path)
    plot.setup_style()
    assert plot._read_style_marker() is None
    assert plot.PALETTE == [c.upper() for c in plot.PALETTES["ocean"]]


def test_nature_grid_and_width_survive_canvas_resizing(tmp_path, canvas):
    for lw, factor in (("thin", 0.85), ("thick", 1.15)):
        _write(tmp_path, figure_style="nature", figure_style_custom={
            "grid": "y", "lw": lw, "frame": "journal", "legend": "framed", "bg": "graytint",
        })
        plot.setup_style()
        for size in [(4, 3), (7, 4)]:
            _, ax = canvas.subplots(figsize=size)
            line, = ax.plot([1, 2])
            assert line.get_linewidth() == pytest.approx(plot.nature_rcparams(*size)["lines.linewidth"] * factor)
            assert not ax.spines["top"].get_visible()
            assert all(g.get_visible() for g in ax.get_ygridlines())
            assert not any(g.get_visible() for g in ax.get_xgridlines())
            assert not canvas.rcParams["legend.frameon"]
            assert ax.get_facecolor() == (1, 1, 1, 1)
    _write(tmp_path, figure_style_family="clean_open")
    plot.setup_style()
    _, ax = canvas.subplots(figsize=(7, 4))
    assert ax.plot([1, 2])[0].get_linewidth() == 1.8
    assert not any(g.get_visible() for g in ax.get_ygridlines())


def test_all_journal_widths_and_project_default(tmp_path, canvas):
    profiles = plot.load_publisher_profiles()
    assert len(profiles) == 8
    fig = canvas.figure()
    for publisher, profile in profiles.items():
        for slot, mm in profile["widths_mm"].items():
            name = publisher + "_" + slot.replace("-", "_")
            _write(tmp_path, journal_profile=name)
            plot.set_paper_placement(fig)
            info = fig._mh_paper_placement
            assert info["journal_profile"] == name
            assert info["textwidth_in"] == pytest.approx(mm / 25.4, abs=0.001)
            assert info["width_fraction"] == 0.98
    _write(tmp_path, journal_profile="preset_auto")
    plot.set_paper_placement(fig)
    assert fig._mh_paper_placement["journal_profile"] is None
    assert fig._mh_paper_placement["width_fraction"] is None


def test_project_profile_applies_to_direct_savefig(tmp_path, canvas):
    _write(tmp_path, journal_profile="nature_single")
    plot.setup_style()
    fig, ax = canvas.subplots(figsize=(3.4, 2.4))
    ax.plot([1, 3, 2])
    fig.savefig(tmp_path / "line.pdf")
    assert (tmp_path / "line.pdf").read_bytes().startswith(b"%PDF")
    assert fig._mh_paper_placement["textwidth_in"] == pytest.approx(89 / 25.4, abs=0.001)
    assert fig._mh_paper_placement["journal_profile"] == "nature_single"

"""Fault injection on rendered figures, including deceptively clean failures."""

import hashlib
import json
from pathlib import Path

import fitz
import matplotlib as mpl
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure
import numpy as np
from PIL import Image
import pytest

from kit_test_support import KIT_ROOT  # also installs the checkout on sys.path
from mathagent_kit import optics


@pytest.fixture(autouse=True)
def print_defaults():
    with mpl.rc_context():
        mpl.rcdefaults()
        yield


def sheet(*, grid=True, layout=None):
    fig = Figure(figsize=(3.5, 2.5), layout=layout)
    FigureCanvasAgg(fig)
    ax = fig.subplots() if grid else fig.add_axes([0.2, 0.25, 0.72, 0.65])
    return fig, ax


def codes(result):
    return {issue["code"] for issue in result["issues"]}


def test_empty_axes_grid_and_white_line_are_not_evidence():
    f, ax = sheet()
    ax.grid(True)
    assert "empty_plot" in codes(optics.inspect_figure(f))
    ax.plot([0, 1], [1, 0], color="white")
    result = optics.inspect_figure(f)
    assert not result["ok"]
    assert "faint_plot" in codes(result)


def test_local_contrast_and_physical_text_collision():
    f, ax = sheet()
    ax.imshow([[0, 1], [1, 0]], cmap="gray")
    ax.text(0, 0, "White on black", color="white", ha="center", fontsize=7)
    ax.text(1, 0, "Lost", color="white", ha="center")
    ax.text(0, 1, "Overlap", color="black", ha="center")
    ax.text(0, 1, "Same cell", color="black", ha="center")
    report = optics.inspect_figure(f)
    assert {"weak_text", "text_overlap"} <= codes(report)
    warnings = [x["detail"] for x in report["issues"] if x["code"] == "weak_text"]
    assert "Lost" in warnings and "White on black" not in warnings


def test_rendered_layers_and_error_extent():
    f, ax = sheet()
    ax.scatter([1, 2, 3], [1, 1, 1], color="#478C96")
    ax.scatter([2, 3], [1, 2], color="#9E3439")
    ax.errorbar([1, 2, 3], [1, 2, 3], yerr=0.3, capsize=5)
    ax.set_ylim(0, 3)
    report = optics.inspect_figure(f)
    assert {"marks_outside", "coincident_layers"} <= codes(report)
    assert next(i for i in report["issues"] if i["code"] == "coincident_layers")["positions"] == 1


def test_only_ticks_that_actually_draw_and_rotated_masks():
    f, ax = sheet(layout="constrained")
    labels = [f"sample_{i:02d}" for i in range(6)]
    ax.scatter(np.arange(6), np.arange(6))
    ax.set_xticks(np.arange(6), labels, rotation=60, rotation_mode="anchor", ha="right")
    # Rotated bounding boxes overlap, but the glyphs do not.
    assert "ticks_overlap" not in codes(optics.inspect_figure(f))
    ax.set_xticks([0, 0.3, 0.6, 10], ["A", "B", "C", "outside"])
    ax.set_xlim(-0.5, 6)
    result = optics.inspect_figure(f)
    assert "tick_span" in codes(result)
    assert not any(i.get("detail") == "outside" for i in result["issues"])


def test_label_collision_and_legend_repair_preserve_observations(tmp_path):
    f, ax = sheet()
    x = np.arange(5)
    labels = ["First light", "Early morning", "High noon", "Late evening", "Midnight"]
    (line,) = ax.plot(x, [3, 6, 9, 7, 4], marker="o", label="Observed", color="#2C728D")
    xy = line.get_xydata().copy()
    ax.set_ylabel("Speed (m/s)", fontsize=8)
    ax.set_xticks(x, labels, fontsize=8)
    ax.legend(frameon=False, loc="upper center", fontsize=7)
    ax.tick_params(axis="y", labelsize=8)
    result = optics.finish(f, tmp_path / "retry")
    assert 1 < len(result["passes"]) <= 4
    assert {"ticks_overlap", "legend_over_marks"} <= codes(result["passes"][0])
    assert result["ok"], result["issues"]
    assert "legend_over_marks" not in codes(result)
    assert np.array_equal(xy, line.get_xydata())
    assert line.get_color() == "#2C728D"
    assert labels == [t.get_text() for t in ax.get_xticklabels()]


def test_pdf_is_the_single_source_of_both_proofs(tmp_path):
    f, ax = sheet(layout="constrained")
    ax.plot(np.arange(5), np.arange(5) ** 2)
    ax.set_xlabel("Time (s)")
    ax.set_ylabel(r"Energy ($\mu$J)")
    original = f.get_size_inches().copy()
    screen_dpi = f.dpi
    assert optics.inspect_figure(f, 95)["metrics"]["width_mm"] == 95
    assert np.array_equal(f.get_size_inches(), original)
    mpl.rcParams["savefig.bbox"] = "tight"
    report = optics.finish(f, tmp_path / "a.b", width_mm=95, dpi=300)
    assert report["ok"] and report["review_required"]
    assert mpl.rcParams["savefig.bbox"] == "tight"
    assert f.dpi == screen_dpi
    paths = {k: Path(v) for k, v in report["files"].items()}
    assert paths["pdf"].name == "a.b.pdf"
    assert json.loads(paths["report"].read_text(encoding="utf8")) == report
    for key, digest in report["sha256"].items():
        assert hashlib.sha256(paths[key].read_bytes()).hexdigest() == digest
    with fitz.open(paths["pdf"]) as doc, Image.open(paths["png"]) as color, Image.open(
        paths["gray"]
    ) as gray:
        assert abs(doc[0].rect.width * 25.4 / 72 - 95) < 0.01
        assert all(font["embedded"] and font["kind"] != "Type3" for font in report["page"]["fonts"])
        assert doc[0].get_pixmap(dpi=300).samples == color.tobytes()
        assert gray.mode == "L"
        assert gray.tobytes() == color.convert("L").tobytes()


def test_gray_warning_redundancy():
    f, ax = sheet()
    ax.plot([0, 1], [0, 1], color="#FF0000")
    (line,) = ax.plot([0, 1], [1, 0], color="#008000")
    assert "gray_confusion" in codes(optics.inspect_figure(f))
    line.set_linestyle("--")
    assert "gray_confusion" not in codes(optics.inspect_figure(f))


def test_marker_only_gray_uses_visible_face_and_edge():
    f, ax = sheet()
    for i, hidden in enumerate(("#FF0000", "#008000")):
        ax.plot(i, i, "o", color=hidden, mfc="white", mec="black")
    assert "gray_confusion" not in codes(optics.inspect_figure(f))
    ax.clear()
    for i, face in enumerate(("#FF0000", "#008000")):
        ax.plot(i, i, "s", color="black", mfc=face, mec="black")
    assert "gray_confusion" in codes(optics.inspect_figure(f))


def test_fail_closed_for_unresolved_clipping_missing_glyph_and_low_dpi(tmp_path):
    f, ax = sheet()
    ax.plot([0, 1], [0, 1])
    f.text(0.99, 0.9, "Lost in margin")
    ax.set_title("Unknown \U0010fffd")
    report = optics.finish(f, tmp_path / "blocked", dpi=120, max_passes=1)
    assert not report["ok"]
    assert len(report["passes"]) == 1
    assert {"text_clipped", "missing_glyph", "low_dpi"} <= codes(report)


def test_inset_colorbar_and_data_interaction():
    f, ax = sheet(layout="constrained")
    im = ax.imshow(np.arange(16).reshape(4, 4))
    f.colorbar(im, ax=ax)
    child = ax.inset_axes([0.62, 0.54, 0.35, 0.35])
    child.plot([1, 2], [2, 1])
    child.set_axis_off()
    report = optics.inspect_figure(f)
    assert report["ok"], report["issues"]
    assert "inset_over_marks" in codes(report)
    assert len(report["metrics"]["panels"]) == 2


def test_extreme_density_and_underused_page():
    f, ax = sheet(grid=False)
    ax.set_position([0.1, 0.2, 0.45, 0.5])
    ax.scatter(*np.random.default_rng(51).random((2, 2000)), s=80)
    assert {"dense_points", "unused_span"} <= codes(optics.inspect_figure(f))


def test_small_type_repair_and_manual_axes_alignment(tmp_path):
    f, ax = sheet(grid=False)
    ax.set_position([0.05, 0.25, 0.85, 0.65])
    ax.plot([1, 2, 3], [1, 3, 2])
    ax.set_ylabel("Loss", fontsize=4)
    report = optics.finish(f, tmp_path / "manual")
    assert report["ok"], report["issues"]
    assert report["metrics"]["min_pt"] >= 6
    assert {"small_type", "text_clipped"} <= codes(report["passes"][0])


def test_reject_bad_parameters(tmp_path):
    f, _ = sheet()
    for params in (dict(dpi=0), dict(max_passes=0), dict(width_mm=float("nan")), dict(width_mm=1e4)):
        with pytest.raises(ValueError):
            optics.finish(f, tmp_path / "bad", **params)
    assert not list(tmp_path.iterdir())


def test_no_silent_nonpositive_observations_on_log_axis(tmp_path):
    f, ax = sheet(layout="constrained")
    before = np.array([0.0, 0.1, 1.0, 10.0])
    dots = ax.scatter(before, [2, 3, 3, 5])
    ax.set_xscale("log")
    report = optics.finish(f, tmp_path / "zero")
    assert not report["ok"] and "log_domain" in codes(report)
    assert np.array_equal(dots.get_offsets()[:, 0], before)
    ax.set_xscale("symlog", linthresh=0.1)
    assert "log_domain" not in codes(optics.inspect_figure(f))

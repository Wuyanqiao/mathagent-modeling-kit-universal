"""Exercise per-chart consent, routing and non-mutating, offline visual inspection."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest
from PIL import Image, ImageDraw

from kit_test_support import KIT_ROOT
from mathagent_kit import assets, figure_variants, gallery, gates, visual


FIGURES = {
    "fig_q1_result": {"variants": 3, "types": ["折线图", "分组柱状图", "点图"],
                      "data_source": "results/q1.csv", "purpose": "情景对比", "paper_location": "4.2"},
    "fig_q2_correlation": {"variants": 2, "types": ["相关矩阵热图", "气泡热图"]},
    "fig_q3_prediction": {"variants": 1, "types": ["预测区间折线图"]},
}


def write_plan(ws, **updates):
    spec = ws / ".mh" / "writing_spec.json"
    spec.parent.mkdir(exist_ok=True)
    answers = {"confirmed": True, "figures": FIGURES, "figure_reference": "none",
               "figure_palette": "ocean", "default_variants": 1, **updates}
    spec.write_text(json.dumps({"intake": answers, "figure_variants": 99,
                                "variant_targets": ["wrong"]}), encoding="utf-8")


def make_variants(ws, key, labels):
    group = ws / "figures" / "_variants" / key
    group.mkdir(parents=True, exist_ok=True)
    meta = {}
    for i, label in enumerate(labels, 1):
        Image.new("RGB", (10, 12), (50 * i, 0, 88)).save(group / f"{i}.png")
        meta[str(i)] = {"label": label}
    (group / "meta.json").write_text(json.dumps(meta))
    return group


@pytest.mark.parametrize("invalid", [
    None, [], {"fig.pdf": {}}, {"../fig": {}}, {"F": {}, "f": {}}, {" fig": {}}, {"COM2": {}},
    {"f": {"variants": True}}, {"f": {"types": ["a", "b"]}}, {"f": {"types": ["auto", "b"], "variants": 2}},
    {"f": {"variants": 2, "types": ["Scatter", "  scatter    "]}},
    {"f": {"purpose": "a\nb"}}, {"f": {"count": 2}}, {"f": {"data_profile": {"kind": "unknown"}}},
    {"f": {"variants": 0}}, {"f": {"types": ["a"], "variants": 2}}, {"f": {"series_count": -1}},
])
def test_reject_invalid_per_target_plans(invalid):
    with pytest.raises(ValueError):
        visual.normalize_figures(invalid)


@pytest.mark.parametrize("conflict", [
    {"default_variants": 2}, {"default_variants": True}, {"figure_variants": 2, "variant_targets": ["q1"]},
    {"figure_types": ["bar"]}, {"variant_targets": ["q1"]}, {"figure_groups": ["box"]},
])
def test_unauthorized_or_conflicting_plans_cannot_grant_rendering_rights(tmp_path, conflict):
    write_plan(tmp_path, **conflict)
    assert not assets.plan_figure_pack("x", workspace=tmp_path)["ok"]
    report = figure_variants.list_variants(tmp_path)
    assert not report["opt_in"] and report["config_errors"]
    assert gates._check_figure_variants(tmp_path)["status"] == "fail"
    assert not figure_variants.select_variant(tmp_path, "fig_q1_result", 2)["ok"]


def test_independent_promotions_and_separate_gate_status(tmp_path):
    write_plan(tmp_path)
    first, second, single = FIGURES
    for key, entry in FIGURES.items():
        response = assets.plan_figure_pack("结果", figure_name=key, workspace=tmp_path)
        assert response["ok"] and response["visual_check"]["ok"]
        assert [row["requested_type"] for row in response["recipes"]] == entry["types"]
        assert response["rendering_plan"]["figure_plan"] == entry
        assert response["rendering_plan"]["figure_variants"] == entry["variants"]
        assert f"- {key} " in response["triplet_blueprint"]["manifest_hint"]
    assert response["recipes"][0]["recipe"] == "empirical #13"
    response = assets.plan_figure_pack("结果", figure_name="fig_other", workspace=tmp_path)
    assert response["rendering_plan"]["figure_variants"] == 1
    assert not (tmp_path / "figures").exists()
    before = figure_variants.list_variants(tmp_path)
    assert before["variants_by_target"] == {first: 3, second: 2}
    assert before["missing_targets"] == [first, second]
    first_dir = make_variants(tmp_path, first, FIGURES[first]["types"])
    make_variants(tmp_path, second, FIGURES[second]["types"])
    assert not figure_variants.select_variant(tmp_path, single, 1)["ok"]
    assert not figure_variants.select_variant(tmp_path, second, 3)["ok"]
    assert figure_variants.select_variant(tmp_path, second, 2)["ok"]
    assert gates._check_figure_variants(tmp_path)["pending_figures"] == [first]
    assert figure_variants.select_variant(tmp_path, first, 3)["ok"]
    assert gates._check_figure_variants(tmp_path)["status"] == "pass"
    saved = json.loads((tmp_path / ".mh/figure_variants.json").read_text(encoding="utf-8"))
    assert saved["selections"][first]["figure_plan"]["data_source"] == "results/q1.csv"
    assert saved["selections"][second]["label"] == "气泡热图"
    # Both the promoted image and candidate have changed, so direct equality would hide stale consent.
    for path in [first_dir / "3.png", tmp_path / "figures" / f"{first}.png"]:
        path.write_bytes(b"edited")
    assert figure_variants.list_variants(tmp_path)["stale_figures"] == [first]
    assert gates._check_figure_variants(tmp_path)["status"] == "fail"


def test_reject_unconfirmed_extra_or_wrongly_labelled_groups(tmp_path):
    first, second, single = FIGURES
    write_plan(tmp_path, confirmed=False)
    make_variants(tmp_path, first, FIGURES[first]["types"])
    assert not figure_variants.select_variant(tmp_path, first, 2)["ok"]
    write_plan(tmp_path)
    make_variants(tmp_path, second, ["ROC", "气泡热图"])
    make_variants(tmp_path, single, ["折线图", "柱图"])
    assert not figure_variants.select_variant(tmp_path, second, 2)["ok"]
    report = figure_variants.list_variants(tmp_path)
    assert report["unauthorized_groups"] == [single]
    assert report["groups"][1]["expected_types"] == FIGURES[second]["types"]
    assert not report["groups"][1]["valid"]


def test_standalone_plotter_rejects_wrong_counts_before_creating_directories(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(KIT_ROOT / "vendor" / "shared-scripts"))
    import plot_utils as plot

    write_plan(tmp_path)
    monkeypatch.chdir(tmp_path)
    first, second, single = FIGURES
    root = tmp_path / "figures/_variants"
    plot.setup_style()
    fig, ax = plot._get_plt().subplots()
    try:
        ax.plot([1, 2], [4, 7])
        for key, n in [(first, 4), (second, 3), (single, 1), ("other", 1)]:
            with pytest.raises(ValueError, match="候选图"):
                plot.save_fig(fig, root / key / f"{n}.png")
        assert not root.exists()
        for key, n in [(first, 3), (second, 2)]:
            plot.save_fig(fig, root / key / f"{n}.png")
            assert (root / key / f"{n}.png").stat().st_size > 128
        write_plan(tmp_path, figure_variants=5, variant_targets=[first])
        with pytest.raises(ValueError, match="候选图"):
            plot.save_fig(fig, root / first / "1.png")
    finally:
        plot._get_plt().close(fig)


def test_reference_suggestions_are_local_reusable_and_read_only(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    path = Path("参考图.png")
    image = Image.new("RGB", (200, 100), "white")
    draw = ImageDraw.Draw(image)
    for y in [10, 20, 30]:
        draw.line((0, y, 199, y), fill="#BBBBBB")
    draw.rectangle((20, 44, 60, 83), fill="#054389")
    draw.rectangle((120, 50, 180, 90), fill="#D33942")
    image.save(path)
    before = path.read_bytes()
    result = visual.inspect_visual(reference_image=path)
    assert result["ok"]
    assert result["selection"]["figure_style_family"] == "soft_grid"
    assert set(result["selection"]["figure_colors"]) == {"#054389", "#D33942"}
    assert path.read_bytes() == before and list(tmp_path.iterdir()) == [tmp_path / path]
    assert not visual.inspect_visual(reference_image="https://example.invalid/figure.png")["ok"]
    assert not visual.inspect_visual(reference_image=r"\\network\share\figure.png")["ok"]


def test_palette_checks_and_all_preference_filters():
    for name in gallery.renderer().PALETTES:
        result = visual.inspect_visual(palette=name)
        assert result["ok"] and result["selection"]["figure_palette"] == name
        assert result["palette_audit"]["checked_colors"] == len(gallery.renderer().PALETTES[name])
    for category in visual.PALETTE_TAGS:
        result = visual.inspect_visual(category=category)
        assert result["ok"]
        if category == "monochrome":
            assert result["selection"]["figure_palette"] == "custom"
        else:
            assert result["palette_options"] and set(result["palette_options"]) <= gallery.renderer().PALETTES.keys()
    audit = visual.inspect_visual(colors=["#EEEEEE", "#EFEFEF"], series_count=3)["palette_audit"]
    assert audit["contrast"]["review"] and audit["grayscale"]["review"]
    assert audit["color_vision"]["review"] and audit["alternatives"]
    assert not visual.inspect_visual(colors=["invalid"])["ok"]


@pytest.mark.parametrize("kind, args, expected", [
    ("time_series", {"irregular_time": True}, "line"),
    ("distribution", {"min_group_n": 3}, "beeswarm"),
    ("optimization", {"objectives": 1}, "convergence"),
    ("spatial", {"uses_rates": False}, "spatial_dot"),
    ("explanation", {"causal_design": False}, "importance"),
    ("sensitivity", {"ranges_justified": False}, "sensitivity"),
    ("classification", {"minority_fraction": .02, "has_probabilities": False}, "confusion"),
])
def test_profile_checks_and_automatic_group_match(tmp_path, kind, args, expected):
    write_plan(tmp_path, figures={"key": {"data_profile": {"kind": kind, **args}}})
    result = assets.plan_figure_pack("模型", workspace=tmp_path, figure_name="key")
    assert result["ok"] and result["visual_check"]["warnings"]
    assert len(result["recipes"]) == 1 and result["recipes"][0]["group"] == expected


def test_mathtext_chinese_label_survives_pdf_export(tmp_path, monkeypatch):
    """Exercise the real save hook with Latin-first mathtext fallback."""
    import matplotlib as mpl
    from matplotlib import font_manager as fm
    import pymupdf
    monkeypatch.syspath_prepend(str(KIT_ROOT / "vendor" / "shared-scripts"))
    import plot_utils as plot

    monkeypatch.chdir(tmp_path)
    with mpl.rc_context():
        plot.setup_style()
        supported = [family for family in mpl.rcParams["font.family"]
                     if fm.get_font(fm.findfont(fm.FontProperties(family=[family]))).get_char_index(ord("率"))]
        if not supported:
            pytest.skip("No installed CJK font")
        fig, ax = plot._get_plt().subplots(figsize=(6, 4))
        try:
            ax.plot([0, 1], [1, 0])
            mixed = ax.set_xlabel(r"性能比率 $\tau$", fontfamily=["DejaVu Sans",supported[0]])
            english = ax.set_ylabel("Score", fontfamily=["DejaVu Sans"])
            fig.savefig("mixed.pdf")
            assert mixed.get_fontfamily()[0] == supported[0]
            assert english.get_fontfamily() == ["DejaVu Sans"]
            with pymupdf.open("mixed.pdf") as doc:
                assert "性能比率" in "".join(doc[0].get_text().split())
        finally:
            plot._get_plt().close(fig)

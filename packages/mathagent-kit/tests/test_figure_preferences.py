"""Regression coverage for questionnaire-driven figure planning and rendering."""

import json
import sys
from pathlib import Path
from unittest.mock import Mock

import pytest

ROOT = Path(__file__).resolve().parents[1]
for folder in (ROOT / "src", ROOT / "vendor" / "shared-scripts"):
    if str(folder) not in sys.path:
        sys.path.insert(0, str(folder))

import plot_utils as plot  # noqa: E402
from mathagent_kit import assets  # noqa: E402


def _write_spec(root, *, language="zh", output_mode="latex", confirmed=True, **answers):
    target = root / ".mh" / "writing_spec.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    spec = {
        "language": language, "output_mode": output_mode,
        "intake": {"confirmed": confirmed, **answers},
    }
    target.write_text(json.dumps(spec), encoding="utf-8")
    return target


def test_plan_respects_types_targets_and_no_reference(tmp_path, monkeypatch):
    types = ["折线图", "散点图", "热力图", "帕累托前沿图", "箱线图", "柱状图"]
    targets = ["fig_q1_result", "fig_q2_compare"]
    _write_spec(
        tmp_path, language="en", figure_language="follow_preset", figure_style="academic",
        figure_palette="okabe_ito", figure_reference="none", figure_roles="triplet_plus_eda",
        figure_types=types, figure_variants=6, variant_targets=targets, figure_format="pdf_and_png",
        diagram_engine="drawio", diagram_style="indigo", figure_layout="single_panel_only",
        figure_3d_mode="off",
    )
    monkeypatch.setattr(assets, "_load_cns_index", Mock(side_effect=AssertionError("lookup disabled")))
    result = assets.plan_figure_pack("气候机理仿真", workspace=tmp_path / "code", include_contact_sheet=True)
    plan = result["rendering_plan"]
    assert plan["figure_variants"] == 6
    assert plan["figure_types"] == types
    assert plan["variant_targets"] == targets
    assert plan["variants_by_target"] == {stem: 6 for stem in targets}
    assert plan["default_variants"] == 1
    assert plan["figure_language"] == "en"
    assert plan["diagram_style"] == "indigo"
    assert plan["output_formats"] == ["pdf", "png"]
    assert [item["requested_type"] for item in result["recipes"]] == types
    assert all("三联" not in item["name"] for item in result["recipes"])
    assert result["triplet_blueprint"]["recommended_composite_recipe"] is None
    assert "EDA" in result["triplet_blueprint"]["roles"]
    assert result["recommended_palette"]["id"] == "okabe_ito"
    assert result["diagram_templates"][0]["drawio_path"].endswith("blue.drawio")
    assert not result["cns_playbooks"] and not result["cns_contact_sheet"]
    assert not result["editable_3d_hint"]


@pytest.mark.parametrize("policy", ["none", "offline_gallery", "cns_contact_sheet"])
def test_download_consent_applies_to_nested_cwd(tmp_path, monkeypatch, policy):
    _write_spec(tmp_path, figure_reference=policy, figure_layout="single_panel_only")
    nested = tmp_path / "models" / "figures"
    nested.mkdir(parents=True)
    monkeypatch.chdir(nested)
    record = {"id": "example", "img": "https://example.invalid/ref", "cc_by": True}
    monkeypatch.setattr(assets, "_load_cns_index", lambda: {
        "items": [record, dict(record, id="multi", panels=["a", "b"])],
    })
    download = Mock(return_value=False)
    monkeypatch.setattr(assets, "_download_cns_image", download)
    assets.search_cns_references()
    download.assert_not_called()
    result = assets.search_cns_references(include_contact_sheet=True, workspace=nested)
    assert result["returned"] == (0 if policy == "none" else 1)
    assert download.call_count == (1 if policy == "cns_contact_sheet" else 0)
    assert not assets.use_reference_figure(nested, "fig1", "example")["ok"]
    assert download.call_count == (2 if policy == "cns_contact_sheet" else 0)
    if policy == "none":
        assert not assets.pick_reference_candidates(nested, "fig1")["ok"]


def test_unconfirmed_or_invalid_spec_cannot_enable_downloads_or_variants(tmp_path, monkeypatch):
    _write_spec(tmp_path, figure_reference="cns_contact_sheet", figure_variants=2, variant_targets=["fig1"])
    child = tmp_path / "nested"
    path = _write_spec(child, confirmed=False, figure_reference="cns_contact_sheet",
                       figure_variants=7, variant_targets=["fig1"])
    monkeypatch.chdir(child)
    monkeypatch.setattr(assets, "_download_cns_image", Mock(side_effect=AssertionError("no downloads")))
    for text in [path.read_text(encoding="utf-8"), "{invalid"]:
        path.write_text(text, encoding="utf-8")
        result = assets.plan_figure_pack("预测", include_contact_sheet=True)
        plan = result["rendering_plan"]
        assert plan["figure_variants"] == 1 and plan["variant_targets"] == []
        assert plan["figure_reference"] == "none"
        assert not result["cns_playbooks"]
        assert plot._read_confirmed_writing_spec() is None


@pytest.mark.parametrize("style,palette", [
    ("nature", "auto_cns"), ("academic", "cns:energy-env"),
    ("nature", "cns_nature_2025_pmc11711098"), ("academic", "okabe_ito"),
    ("nature", "random"), ("academic", "random"),
])
def test_plan_and_renderer_use_same_project_colors(tmp_path, monkeypatch, style, palette):
    from matplotlib.colors import to_hex

    _write_spec(tmp_path, figure_style=style, figure_palette=palette, title="碳排放与能源",
                figure_language="en", figure_reference="none", diagram_style="mono")
    (tmp_path / "CLAUDE.md").write_text("MH_DATA_FIG_PALETTE=journal\nMH_DIAGRAM_STYLE=2\n", encoding="utf-8")
    nested = tmp_path / "code" / "subdir"
    nested.mkdir(parents=True)
    monkeypatch.chdir(nested)
    monkeypatch.setenv("MH_FIGURE_LANG", "zh")
    plan = assets.plan_figure_pack("机器学习预测", workspace=tmp_path)
    expected = plan["recommended_palette"]
    if palette == "auto_cns":
        assert expected["id"] == "cns_energy_env"
    assert plot._resolve_figure_language() == "en"
    plot.setup_style(palette=["#555555", "#888888"])
    assert plot._NATURE_ACTIVE == (style == "nature")
    assert plot.PALETTE == [color.upper() for color in expected["colors"]]
    cycle = plot._get_plt().rcParams["axes.prop_cycle"].by_key()["color"]
    assert [to_hex(color).upper() for color in cycle] == plot.PALETTE
    assert plot._get_plt().rcParams["font.family"][0] in ("Arial", "Liberation Sans", "Helvetica", "DejaVu Sans")


@pytest.mark.parametrize("mode,preset,extensions", [
    ("preset_auto", "latex", ["pdf", "png"]),
    ("preset_auto", "docx", ["png"]),
    ("png_only", "latex", ["png"]),
    ("svg_and_pdf", "latex", ["svg", "pdf"]),
    ("svg_and_pdf", "docx", ["svg", "pdf", "png"]),
])
def test_save_fig_honors_paper_format(tmp_path, monkeypatch, mode, preset, extensions):
    from PIL import Image

    _write_spec(tmp_path, figure_format=mode, output_mode=preset, figure_language="zh")
    monkeypatch.chdir(tmp_path)
    plot.setup_style("elegant")
    fig, ax = plot._get_plt().subplots(figsize=(4, 3))
    ax.plot([0, 1], [1, 3])
    plot.save_fig(fig, tmp_path / "chart.pdf")
    assert sorted(file.suffix[1:] for file in tmp_path.glob("chart.*")) == sorted(extensions)
    if "png" in extensions:
        with Image.open(tmp_path / "chart.png") as img:
            assert min(img.info["dpi"]) >= 349.9


def test_revised_layout_and_legacy_explicit_palette(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    plot.setup_style(["#123456", "#ABCDEF"])
    assert plot.PALETTE == ["#123456", "#ABCDEF"]
    assert plot._paper_column_scale() == 1
    _write_spec(tmp_path, figure_layout="twocolumn_aware", figure_language="zh", figure_palette="soft")
    plot.setup_style()
    assert 0.3 <= plot._paper_column_scale() <= 0.5
    assert plot._axis_label("Density", "概率密度") == "概率密度"
    _write_spec(tmp_path, figure_layout="single_and_multipanel", figure_language="en")
    plot.setup_style()
    assert plot._paper_column_scale() == 1
    assert plot._axis_label("Density", "概率密度") == "Density"


def test_3d_hints_require_consent(tmp_path):
    for external in (False, True):
        _write_spec(tmp_path, figure_reference="none", figure_3d_mode="layered_overlay",
                    editable_pptx=external,
                    ai_diagram_opt_in="external_if_configured" if external else "offline_vector")
        hint = assets.plan_figure_pack("机理仿真", workspace=tmp_path)["editable_3d_hint"]
        assert "grid-overlay" in hint
        assert ("gen-image" in hint) is external
        assert ("--export-pptx" in hint) is external


def test_reject_unrequested_variant_before_writing(tmp_path, monkeypatch):
    _write_spec(tmp_path, figure_variants=2, variant_targets=["fig1"], figure_format="pdf_and_png")
    monkeypatch.chdir(tmp_path)
    plot.setup_style()
    fig, ax = plot._get_plt().subplots(figsize=(4, 3))
    ax.plot([0, 1], [1, 3])
    root = tmp_path / "figures" / "_variants"
    for destination in ("fig2/1.png", "fig1/3.pdf", "fig1/0.png", "fig1/other.png"):
        with pytest.raises(ValueError, match="候选图"):
            plot.save_fig(fig, root / destination)
    with pytest.raises(ValueError, match="候选图"):
        fig.savefig(root / "fig1" / "7.png")
    assert not root.exists()
    plot.save_fig(fig, root / "fig1" / "2")
    assert {p.name for p in (root / "fig1").iterdir()} == {"2.pdf", "2.png"}

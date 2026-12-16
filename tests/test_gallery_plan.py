"""Ensure confirmed gallery choices reach the planner and retrieval paths."""

import json
from pathlib import Path
from unittest.mock import Mock

import pytest

from kit_test_support import KIT_ROOT
from mathagent_kit import assets


def _confirm(ws: Path, **options):
    spec = ws / ".mh" / "writing_spec.json"
    spec.parent.mkdir(exist_ok=True)
    answers = {"confirmed": True, "figure_reference": "none", **options}
    spec.write_text(json.dumps({"intake": answers}), encoding="utf-8")


def test_recipe_search_and_planning_reach_every_catalog_entry(tmp_path):
    catalog = json.loads((KIT_ROOT / "assets/recipe_gallery/index.json").read_text(encoding="utf-8"))
    keys = [item["recipe"] for item in catalog["items"]]
    assert len(keys) == 274
    _confirm(tmp_path, figure_recipes=keys)
    plan = assets.plan_figure_pack("forecast", workspace=tmp_path)
    assert plan["ok"]
    assert [rec["recipe"] for rec in plan["recipes"]] == keys
    assert all(rec["code_available"] for rec in plan["recipes"])
    assert plan["triplet_blueprint"]["recommended_composite_recipe"] is None
    assert plan["rendering_plan"]["default_variants"] == 1
    assert not plan["rendering_plan"]["variant_targets"]


def test_selected_recipe_overrides_search_and_has_real_metadata(tmp_path):
    _confirm(tmp_path, figure_recipes=["basic #1", "advanced #41"],
             figure_groups=["bar", "multi_panel"], figure_purposes=["比大小", "看模型效果"])
    plan = assets.plan_figure_pack("环境工程回归", workspace=tmp_path)
    assert plan["ok"]
    assert [rec["recipe"] for rec in plan["recipes"]] == ["basic #1", "advanced #41"]
    assert [rec["group"] for rec in plan["recipes"]] == ["bar", "multi_panel"]
    assert all(Path(rec["thumb_path"]).is_file() for rec in plan["recipes"])
    assert plan["recipes"][0]["name"] == "分组柱状图"
    assert [it["recipe"] for it in assets.search_recipes("basic #1", workspace=tmp_path)["items"]] == ["basic #1"]
    assert not assets.search_recipes("basic #2", workspace=tmp_path)["items"]
    assert assets.search_recipes(group="bar", workspace=tmp_path)["total_matched"] == 1


def test_group_and_purpose_filters_never_add_unrequested_triplets(tmp_path):
    _confirm(tmp_path, figure_groups=["violin", "raincloud"], figure_purposes=["看分布"])
    pack = assets.plan_figure_pack("没有命中题名xyz", workspace=tmp_path)
    assert [item["group"] for item in pack["recipes"]] == ["violin", "raincloud"]
    assert pack["triplet_blueprint"]["recommended_composite_recipe"] is None
    _confirm(tmp_path, figure_purposes=["看分布", "看趋势"])
    pack = assets.plan_figure_pack("ARIMA", workspace=tmp_path)
    assert [item["fit"] for item in pack["recipes"]] == ["看分布", "看趋势"]
    _confirm(tmp_path, figure_layout="single_panel_only", figure_recipes=["advanced #41"])
    pack = assets.plan_figure_pack("预测", workspace=tmp_path)
    assert not pack["ok"] and not pack["recipes"]
    assert pack["unresolved_selections"]["figure_recipes"] == ["advanced #41"]


@pytest.mark.parametrize("types", [["auto"], ["雷达图"]])
def test_one_group_can_cover_two_selected_purposes(tmp_path, types):
    _confirm(tmp_path, figure_types=types, figure_groups=["radar"], figure_purposes=["比大小", "看分布"])
    pack = assets.plan_figure_pack("对比", workspace=tmp_path)
    assert pack["ok"]
    assert len(pack["recipes"]) == 2
    assert {r["fit"] for r in pack["recipes"]} == {"比大小", "看分布"}
    assert {r["group"] for r in pack["recipes"]} == {"radar"}
    assert pack["rendering_plan"]["default_variants"] == 1


@pytest.mark.parametrize("options, field, missing", [
    ({"figure_groups": ["violin"], "figure_purposes": ["看分布", "看趋势"]}, "figure_purposes", "看趋势"),
    ({"figure_groups": ["violin", "line"], "figure_purposes": ["看分布"]}, "figure_groups", "line"),
    ({"figure_groups": ["violin", "line"], "figure_types": ["折线图"]}, "figure_groups", "violin"),
    ({"figure_groups": ["violin", "line"], "figure_recipes": ["journal #15"]}, "figure_groups", "line"),
    ({"figure_types": ["小提琴图", "箱线图"], "figure_recipes": ["journal #15"]}, "figure_types", "箱线图"),
    ({"figure_types": ["小提琴图"], "figure_recipes": ["basic #1", "journal #15"]}, "figure_recipes", "basic #1"),
    ({"figure_types": ["折线图", "未收录的图型xyz"]}, "figure_types", "未收录的图型xyz"),
])
def test_partial_match_reports_each_unavailable_selection(tmp_path, options, field, missing):
    _confirm(tmp_path, **options)
    pack = assets.plan_figure_pack("折线图", workspace=tmp_path)
    assert not pack["ok"] and pack["recipes"]
    assert pack["unresolved_selections"][field] == [missing]
    assert missing in pack["error"]


def test_exact_recipe_and_named_type_must_agree(tmp_path):
    _confirm(tmp_path, figure_types=["箱线图"], figure_recipes=["journal #15"])
    pack = assets.plan_figure_pack("箱线图", workspace=tmp_path)
    assert not pack["ok"] and not pack["recipes"]
    assert pack["unresolved_selections"] == {"figure_recipes": ["journal #15"], "figure_types": ["箱线图"]}


@pytest.mark.parametrize("illustration", ["rich", "clean", "journal", "inkline", "flatshape", "technical"])
def test_style_palette_template_and_width_are_passed_through(tmp_path, illustration):
    colors = ["#1B4050", "#4077B4", "#FFCC55"]
    ids = ["overview-competition", "roadmap-trunk", "model-framework", "experiment-design"]
    _confirm(tmp_path, diagram_templates=ids, diagram_palette="mist", diagram_style="mono",
             figure_style_family="soft_grid", figure_style_custom={"font": "large"},
             figure_palette="custom", figure_colors=colors, illustration_style=illustration,
             journal_profile="nature_single")
    packed = assets.plan_figure_pack("能源预测", workspace=tmp_path / "nested")
    plan = packed["rendering_plan"]
    assert packed["ok"]
    assert plan["figure_style_family"] == "soft_grid"
    assert plan["figure_style_custom"] == {"font": "large"}
    assert plan["journal_width_in"] == pytest.approx(89 / 25.4, abs=0.001)
    assert plan["resolved_diagram_palette"] == "mist"
    assert packed["recommended_palette"]["colors"] == colors
    assert [item["id"] for item in packed["diagram_templates"]] == ids
    for template in packed["diagram_templates"]:
        assert Path(template["preview_png"]).name == "mist.png"
        assert Path(template["html_path"]).is_file()
        assert template["illustration_style"] == illustration
        assert all(it["style"] == illustration for it in template["illustration_examples"])
    template = assets.get_figure_template(ids[0], workspace=tmp_path)
    assert template["palette"] == "mist"
    assert Path(template["drawio_path"]).name == "mist.drawio"
    if illustration == "rich":
        assert template["illustration_examples"]
        assert all(Path(item["thumb_path"]).is_file() for item in template["illustration_examples"])
    else:
        assert not template["illustration_examples"]
        assert not template["spec_files"]


def test_offline_exact_references_are_never_replaced_or_downloaded(tmp_path, monkeypatch):
    ai_id = "neurips2024-2534"
    cns = next(row for row in assets._load_cns_index()["items"] if row.get("cc_by"))
    ids = [cns["id"], ai_id]
    _confirm(tmp_path, figure_reference="offline_gallery", reference_domain="auto", reference_ids=ids)
    monkeypatch.setattr(assets, "_download_cns_image", Mock(side_effect=AssertionError("unexpected download")))
    monkeypatch.setattr(assets.runtime, "run_python_script", Mock(side_effect=AssertionError("unrelated refs")))
    packed = assets.plan_figure_pack("能源预测", workspace=tmp_path, include_contact_sheet=True)
    assert packed["ok"]
    selected = packed["selected_references"]
    assert [it["id"] for it in selected] == ids
    assert [it["domain"] for it in selected] == ["cns", "ai"]
    assert Path(selected[1]["thumb_path"]).is_file() and Path(selected[1]["view_path"]).is_file()
    assert [it["id"] for it in packed["cns_playbooks"]] == [cns["id"]]
    assert packed["cns_contact_sheet"] is None
    refs = assets.pick_reference_candidates(tmp_path, "fig_one")
    assert [it["ref_id"] for it in refs["candidates"]] == ids
    assert not assets.use_reference_figure(tmp_path, "fig_one", "unselected")["ok"]
    assert not (tmp_path / "_mcm_ai").exists()
    _confirm(tmp_path, figure_reference="offline_gallery", reference_domain="cns")
    refs = assets.pick_reference_candidates(tmp_path, "fig_one")
    assert refs["ok"] and refs["source"] == "cns" and refs["sheet_path"] is None
    assert not assets.pick_reference_candidates(tmp_path, "fig_one", domain="ai")["ok"]
    assert not assets.use_reference_figure(tmp_path, "fig_one", ai_id)["ok"]
    _confirm(tmp_path, figure_reference="cns_contact_sheet", reference_domain="ai", reference_ids=[ai_id])
    monkeypatch.setattr(assets, "_load_cns_index", Mock(side_effect=AssertionError("unexpected CNS lookup")))
    packed = assets.plan_figure_pack("x", workspace=tmp_path, include_contact_sheet=True)
    assert packed["ok"] and not packed["cns_playbooks"]
    assert not assets.search_cns_references(workspace=tmp_path, include_contact_sheet=True)["items"]
    assert not assets.use_reference_figure(tmp_path, "fig_one", cns["id"])["ok"]


@pytest.mark.parametrize("cc_by, layout, reason", [
    (False, "single_and_multipanel", "license_policy"),
    (True, "single_panel_only", "single_panel_only"),
])
def test_caption_only_reference_survives_planning_and_cannot_silently_disappear(
    tmp_path, monkeypatch, cc_by, layout, reason,
):
    cns = next(row for row in assets._load_cns_index()["items"]
               if bool(row.get("cc_by")) == cc_by and row.get("cap") and row.get("img")
               and len(row.get("panels") or []) > 1)
    ai = "neurips2024-2534"
    ids = [cns["id"], ai]
    _confirm(tmp_path, figure_reference="cns_contact_sheet", reference_domain="auto",
             reference_ids=ids, figure_layout=layout)
    monkeypatch.setattr(assets, "_download_cns_image", Mock(side_effect=AssertionError("unexpected download")))
    pack = assets.plan_figure_pack("无关的题名", workspace=tmp_path, include_contact_sheet=True)
    assert pack["ok"] and pack["cns_contact_sheet"] is None
    assert [r["id"] for r in pack["selected_references"]] == ids
    playbook, = pack["cns_playbooks"]
    assert playbook["caption_playbook"] == cns["cap"]
    assert playbook["license"] == cns["lic"]
    assert playbook["caption_only_reason"] == reason
    assert "image_url" not in playbook and "highres_url" not in playbook
    picked = assets.pick_reference_candidates(tmp_path, "fig_one", query="无关的题名")
    assert not picked["ok"] and picked["returncode"] == 2
    assert picked["unresolved_selections"]["reference_ids"] == [cns["id"]]
    assert picked["caption_only"] == [playbook]
    assert [r["ref_id"] for r in picked["candidates"]] == [ai]
    assert cns["id"] in picked["error"]
    assert not assets.use_reference_figure(tmp_path, "fig_one", cns["id"])["ok"]
    assert not (tmp_path / "_mcm_ai").exists()
    assert not (tmp_path / "_tmp").exists()

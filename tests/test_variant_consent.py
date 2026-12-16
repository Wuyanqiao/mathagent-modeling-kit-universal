"""Check that only the confirmed targets, counts and chart types can be promoted."""

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from mathagent_kit import figure_variants, intake, workspace


TARGET = "fig_q1_result"
PLAN = {"confirmed": True, "figure_variants": 2, "variant_targets": [TARGET], "figure_types": ["Line chart", "热力图"]}


def write_spec(ws, spec):
    path = ws / ".mh" / "writing_spec.json"
    path.parent.mkdir(exist_ok=True)
    path.write_text(json.dumps(spec), encoding="utf-8")


def candidates(ws, labels):
    directory = ws / "figures" / "_variants" / TARGET
    directory.mkdir(parents=True, exist_ok=True)
    meta = {}
    for index, label in enumerate(labels, 1):
        (directory / f"{index}.png").write_bytes(f"chart {index}".encode())
        meta[str(index)] = {"label": label}
    (directory / "meta.json").write_text(json.dumps(meta), encoding="utf-8")


def test_legacy_project_needs_confirmation_only_for_variants(tmp_path):
    write_spec(tmp_path, {"preset": "cumcm"})
    report = figure_variants.list_variants(tmp_path)
    assert not report["opt_in"] and not report["issues"]
    candidates(tmp_path, ["热力图", "Line chart"])
    for incomplete in ({}, {"confirmed": True}, {"confirmed": "true", **{"figure_variants": 2, "variant_targets": [TARGET]}}):
        write_spec(tmp_path, {**PLAN, "intake": incomplete})
        assert not figure_variants.select_variant(tmp_path, TARGET, 1)["ok"]
    write_spec(tmp_path, {k: v for k, v in PLAN.items() if k != "confirmed"})
    assert not figure_variants.load_variant_config(tmp_path)["confirmed"]
    assert not figure_variants.select_variant(tmp_path, TARGET, 1)["ok"]
    assert not (tmp_path / "figures" / f"{TARGET}.png").exists()


def test_confirmed_plan_outweighs_mirrors_and_requires_the_requested_types(tmp_path):
    write_spec(tmp_path, {"intake": PLAN, "figure_types": ["auto"], "figure_variants": 3, "variant_targets": ["fig_other"]})
    candidates(tmp_path, ["热力图", "饼图"])
    report = figure_variants.list_variants(tmp_path)
    assert report["variant_targets"] == [TARGET] and report["figure_variants"] == 2
    assert not report["groups"][0]["valid"]
    assert not figure_variants.select_variant(tmp_path, TARGET, 2)["ok"]
    candidates(tmp_path, ["热力图", "  LINE   Chart "])
    assert figure_variants.select_variant(tmp_path, TARGET, 2)["ok"]
    assert (tmp_path / "figures" / f"{TARGET}.png").read_bytes() == b"chart 2"


def test_large_variant_count_only_scans_existing_files(tmp_path):
    write_spec(tmp_path, {"intake": {**PLAN, "figure_types": ["auto"], "figure_variants": 10**24}})
    candidates(tmp_path, ["任意图型", "其他图型"])
    group = figure_variants.list_variants(tmp_path)["groups"][0]
    assert group["expected_count"] == 10**24
    assert not group["valid"] and "Wrong variant count" in group["errors"][0]


@pytest.mark.parametrize("types", [["折线图"], ["地图", "柱图", "散点图"], ["Line Chart", "line  chart"]])
def test_conflicting_type_choices_block_initialization(tmp_path, types):
    answers = {**PLAN, "preset": "cumcm", "title": "图型测试", "data_source": "none", "problem_scope": "all",
               "use_defaults": True, "figure_types": types}
    result = workspace.init_workspace(tmp_path / "project", intake=answers)
    assert not result["ok"] and any(e["field"] == "figure_types" for e in result["intake"]["errors"])
    assert not (tmp_path / "project").exists()
    assert intake.describe_intake({**answers, "figure_types": ["auto"]})["ready"]


def test_questionnaire_lists_all_choices_and_separate_diagram_style():
    checklist = intake.describe_intake()
    assert "diagram_style" in checklist["missing"]
    questions = {q["key"]: q for q in checklist["questions"]}
    assert questions["diagram_style"]["choices"] == ["warm_brown", "indigo", "mono"]
    assert questions["diagram_style"]["default"] == "mono"
    for key in ("preset", "figure_palette", "diagram_style"):
        for value in questions[key]["choices"]:
            assert f"`{value}`" in checklist["qa_prompt_markdown"]

"""Startup interactions with generated inputs and local, synthetic history only."""
import json

import pytest

from mathagent_kit import intake, registry, visual


CORE = {"title": "合成验证", "preset": "cumcm", "problem_scope": "all", "data_source": "none"}


def check(**choices):
    return intake.describe_intake({**CORE, "control_mode": "recommended", **choices})


def test_recommended_review_is_scoped_and_replayable():
    first = check(figure_style="nature", figure_reference="none", subagent_mode="off")
    receipt = first["confirmation"]
    assert receipt["ask_next"] == ["accepted_groups"]
    hidden = {"figure_types", "figure_variants", "variant_targets", "default_variants",
              "reference_ids", "reference_domain", "figure_style_family", "max_parallel",
              "data_copy_policy", "cleaning_policy", "missing_policy", "submission_files"}
    assert hidden.isdisjoint(first["missing"])
    suggestions = {k for item in receipt["review"] for k in item["suggestions"]}
    assert suggestions == set(first["missing"]) - {"confirmed"}
    assert hidden.isdisjoint(suggestions)
    assert hidden <= {q["key"] for q in first["questions"] if not q["applicable"]}
    draft = intake.describe_intake({**first["answers"], "accepted_groups":[r["group"] for r in receipt["review"]]})
    assert draft["confirmation"]["ask_next"] == ["confirmed"] and not draft["ready"]
    done = intake.describe_intake({**draft["answers"], "confirmed": True})
    assert done["ready"], done["errors"]
    assert done["confirmation"]["origins"] == draft["confirmation"]["origins"]
    assert done["confirmation"]["origins"]["variant_targets"] == "derived"
    assert done["confirmation"]["origins"]["figure_reference"] == "explicit"
    assert not set(done["defaulted"]) & hidden


@pytest.mark.parametrize("mode", ["expert","recommended","grouped"])
def test_progressive_focus_before_review(mode):
    doc = intake.describe_intake({"control_mode":mode})
    assert set(doc["confirmation"]["ask_next"]) <= set(CORE)
    assert 1 <= len(doc["confirmation"]["ask_next"]) <= 4
    first = check(control_mode=mode)
    if mode != "recommended":
        group = next(g for g in first["groups"] if g["id"] == first["confirmation"]["active_group"])
        assert first["confirmation"]["ask_next"] == group["missing_keys"]


@pytest.mark.parametrize(("selection", "field"), [
    ({"figure_palette":"custom"}, "figure_colors"),
    ({"figure_variants":3, "variant_targets":[]}, "variant_targets"),
    ({"diagram_engine":"ai-schematic", "ai_diagram_opt_in":"offline_vector"}, "ai_diagram_opt_in"),
    ({"diagram_engine":"tikz", "diagram_templates":["overview-competition"]}, "diagram_templates"),
    ({"deliverables":["code"],"submission_files":["data.csv"]}, "deliverables"),
    ({"submission_files":["sub/results.xlsx"]}, "submission_files"),
    ({"submission_files":["data.csv", "DATA.csv"]}, "submission_files"),
    ({"submission_files":["con.xlsx"]}, "submission_files"),
    ({"subproblem_plans":{"q1":{"baseline":"exempt"}}}, "subproblem_plans"),
    ({"subproblem_plans":{"q1":{"reason":" "}}}, "subproblem_plans"),
    ({"problem_scope":"1","subproblem_plans":{"q2":{"solver":"r"}}}, "subproblem_plans"),
])
def test_conflicts_are_actionable(selection, field):
    result = check(**selection)
    assert not result["ok"] and field in [e["field"] for e in result["errors"]]
    assert field in result["confirmation"]["ask_next"]
    assert all(field not in row["suggestions"] for row in result["confirmation"]["review"])
    assert not check(**selection, confirmed=True, use_defaults=True)["ready"]


def test_conditional_permissions_and_no_legacy_target_defaults():
    for choices, field in [
        ({"figure_variants":2}, "variant_targets"),
        ({"diagram_engine":"ai-schematic", "deliverables":["code"]}, "ai_diagram_opt_in"),
        ({"template_mode":"custom_latex"}, "template_path"),
    ]:
        doc = check(**choices, use_defaults=True)
        assert field not in doc["answers"]
        assert doc["confirmation"]["ask_next"] == [field]
        assert not check(**choices, use_defaults=True, confirmed=True)["ready"]
    assert check(diagram_engine="ai-schematic", ai_diagram_opt_in="external_if_configured",
                 use_defaults=True, confirmed=True)["ready"]


def test_preflight_scope_recommendations_are_not_authorization(tmp_path):
    (tmp_path/"problem.md").write_text("仿真器需保留支撑材料。请提交 result2-3.xlsx、result3.csv。",encoding="utf8")
    (tmp_path/"result1.xlsx").write_bytes(b"not-a-workbook")
    (tmp_path/"format.doc").write_bytes(b"not-a-template")
    original = {p:p.read_bytes() for p in tmp_path.iterdir()}
    request = dict(data_source=str(tmp_path), problem_scope="q1,q2", rules_documents=[str(tmp_path/"format.doc")])
    draft = check(**request)
    assert not draft["ready"] and "deliverables" not in draft["answers"]
    assert draft["confirmation"]["ask_next"] == ["simulation_mode"]
    report = check(**request, use_defaults=True, confirmed=True)
    assert not report["ready"] and "simulation_mode" in report["missing"]
    answers = report["answers"]
    assert answers["submission_files"] == ["result1.xlsx", "result2-3.xlsx"]
    assert {"submission_data", "support_zip"} <= set(answers["deliverables"])
    assert answers["submission_check"] == "official_plus_support_zip"
    assert check(**request, simulation_mode="archived", use_defaults=True, confirmed=True)["ready"]
    override = check(**request, simulation_mode="local", deliverables=["code"], use_defaults=True)
    assert override["answers"]["deliverables"] == ["code"]
    assert not override["answers"]["submission_files"]
    assert override["confirmation"]["preflight"]["notices"]
    doc = check(preset="cumcm-docx", template_mode="custom_docx", template_path=str(tmp_path/"format.doc"))
    assert any("rules_documents" in e["message"] for e in doc["errors"])
    assert {p:p.read_bytes() for p in tmp_path.iterdir()} == original


def test_history_discloses_reuse_without_inheriting_consent_or_targets(tmp_path):
    old = dict(CORE, confirmed=True, writing_style="zh_contest", diagram_engine="tikz",
               solver_stack="scipy_highs", max_parallel=7, figure_reference="cns_contact_sheet",
               ai_diagram_opt_in="external_if_configured", figure_palette="ocean", submission_files=["old.xlsx"],
               simulation_mode="official", subproblem_plans={"q2":{"solver":"matlab"}})
    (tmp_path/".mh").mkdir()
    (tmp_path/".mh/confirmed_plan.json").write_text(json.dumps({"answers":old}), encoding="utf8")
    options = dict(control_mode="history", preset="mcm", history_from=str(tmp_path),figure_palette="nature")
    response = check(**options)
    history = response["confirmation"]["history_reuse"]
    assert {"solver_stack","diagram_engine"} <= set(history["inherited"])
    assert {"writing_style","max_parallel","figure_reference","ai_diagram_opt_in","simulation_mode"} <= set(history["reconfirm"])
    assert "figure_palette" in history["overridden"]
    ready = check(**options, max_parallel=4, use_defaults=True, confirmed=True)
    assert ready["ready"] and ready["answers"]["max_parallel"] == 4
    assert ready["answers"]["writing_style"] == "preset"
    assert ready["answers"]["ai_diagram_opt_in"] == "offline_vector"
    assert ready["answers"]["simulation_mode"] == "none"
    assert ready["answers"]["submission_files"] == [] and ready["answers"]["subproblem_plans"] == {}
    assert "figure_reference" in ready["confirmation"]["history_reuse"]["recommended"]


@pytest.mark.parametrize("kind", ["pde","field","matrix"])
def test_physical_fields_and_per_question_methods(kind):
    plan = {"1":{"validation":"proof", "baseline":"exempt", "reason":"纯证明"},
            "Q2":{"validation":"evaluation", "solver":"r"}}
    doc = check(figures={"fig_value":{"data_profile":{"kind":kind}}}, subproblem_plans=plan,
                solver_stack="python", use_defaults=True, confirmed=True)
    assert doc["ready"] and doc["answers"]["subproblem_plans"] == {"q1":plan["1"], "q2":plan["Q2"]}
    assert all("分母" not in w and "空间图层" not in w for w in doc["confirmation"]["visual_warnings"])
    assert "heatmap" in visual.inspect_visual(data_profile={"kind":kind})["suitability"]["recommended_groups"]
    assert kind in next(q for q in registry.questions() if q["key"]=="figures")["parameters"]["data_profile.kind"]

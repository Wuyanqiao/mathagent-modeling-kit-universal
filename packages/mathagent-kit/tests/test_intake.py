"""Comprehensive tests for startup intake contract and guarded workspace initialization."""

from __future__ import annotations

import copy
import json
from pathlib import Path

import pytest

from mathagent_kit import intake, workspace


def _confirmed_defaults_intake(**overrides) -> dict:
    base = {
        "preset": "cumcm",
        "title": "2025国赛A题：光伏储能优化调度",
        "problem_scope": "all",
        "data_source": "pasted",
        "use_defaults": True,
        "confirmed": True,
    }
    base.update(overrides)
    return base


def _manual_complete_intake(**overrides) -> dict:
    """Build a complete intake answering every question explicitly without `use_defaults`."""
    desc = intake.describe_intake(None)
    answers: dict = {
        "preset": "mcm",
        "title": "MCM 2026 Problem C: Coastal Grid Resilience",
        "problem_scope": "1,2",
        "data_source": "none",
        "confirmed": True,
        "use_defaults": False,
    }
    for q in desc["questions"]:
        key = q["key"]
        if key in answers or key not in desc["missing"]:
            continue
        assert q["default"] is not None, f"Unexpected non-core field without default: {key}"
        answers[key] = copy.deepcopy(q["default"])
    answers.update(overrides)
    return answers


# ---------------------------------------------------------------------------
# 1. Central intake catalogue & progressive Q&A contract
# ---------------------------------------------------------------------------


def test_describe_intake_empty_is_json_ready_and_side_effect_free(tmp_path: Path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    res = intake.describe_intake(None)

    # Strict JSON round-trip with zero side effects
    dumped = json.dumps(res, ensure_ascii=False)
    assert isinstance(dumped, str) and len(dumped) > 500
    assert list(tmp_path.iterdir()) == []

    assert res["ok"] is True
    assert res["ready"] is False
    assert res["confirmed"] is False
    assert res["use_defaults"] is False
    assert res["errors"] == []
    assert res["supplied"] == []
    assert res["defaulted"] == []
    assert "confirmed" in res["missing"]
    for core_key in ("preset", "title", "problem_scope", "data_source"):
        assert core_key in res["missing"]

    # Every required domain group is exposed before work
    group_ids = [g["id"] for g in res["groups"]]
    assert group_ids == [
        "task_and_deliverables",
        "data_and_ingest",
        "modeling_and_validation",
        "execution_and_compute",
        "figures_and_visualization",
        "diagrams",
        "writing",
        "qa_and_compilation",
    ]

    q_by_key = {q["key"]: q for q in res["questions"]}
    # Shared API keys + supplementary preference coverage
    expected_keys = {
        "preset", "title", "problem_scope", "deliverables", "template_mode", "submission_check",
        "data_source", "data_copy_policy",
        "model_preference", "baseline_strategy", "risk_and_sanity", "validation_plan",
        "sensitivity_mode", "decision_checkpoints",
        "run_mode", "subagent_mode", "fast_mode", "bigdata",
        "figure_style", "diagram_engine", "figure_roles", "figure_types", "figure_variants",
        "variant_targets", "figure_palette", "figure_language", "figure_layout",
        "figure_reference", "figure_format", "editable_pptx", "figure_3d_mode",
        "literature_mode", "ai_diagram_opt_in", "vision_qc_mode", "reviewer_mode",
        "qa_gate_mode", "impact_audit", "claim_trace", "compile_mode",
    }
    assert expected_keys.issubset(set(q_by_key.keys()))
    assert q_by_key["preset"]["choices"] == list(workspace.PRESETS.keys())
    assert q_by_key["figure_style"]["choices"] == [
        "academic", "clean_open", "soft_grid", "framed_journal", "minimal_bare",
        "bold_edge", "crisp_dark", "nature",
    ]
    assert q_by_key["diagram_engine"]["choices"] == ["html", "drawio", "tikz", "ai-schematic"]
    assert "qa_prompt_markdown" in res and "use_defaults=true" in res["qa_prompt_markdown"]


def test_describe_intake_does_not_mutate_input_and_distinguishes_supplied_vs_missing():
    raw = {"preset": "CUMCM", "title": "  测试赛题  ", "figure_style": "nature"}
    snapshot = copy.deepcopy(raw)
    res = intake.describe_intake(raw)

    assert raw == snapshot  # Never mutates caller dict
    assert res["ok"] is True
    assert res["ready"] is False
    assert res["supplied"] == ["preset", "title", "figure_style"]
    assert res["defaulted"] == []
    assert res["answers"]["preset"] == "cumcm"
    assert res["answers"]["title"] == "测试赛题"
    assert res["answers"]["figure_style"] == "nature"
    # No silent defaults injected on partial reply
    assert "diagram_engine" not in res["answers"]
    assert "run_mode" not in res["answers"]
    assert "figure_variants" not in res["answers"]
    assert "diagram_engine" in res["missing"]
    assert "data_source" in res["missing"]
    assert "problem_scope" in res["missing"]
    assert res["official_rules"] is not None
    assert res["official_rules"]["body_page_limit"] == 30


def test_partial_reply_cannot_bypass_missing_fields_even_when_confirmed():
    partial = {
        "preset": "cumcm",
        "title": "部分回答测试",
        "problem_scope": "all",
        "data_source": "pasted",
        "confirmed": True,
    }
    res = intake.describe_intake(partial)
    assert res["ok"] is False
    assert res["ready"] is False
    assert res["defaulted"] == []
    assert "figure_style" in res["missing"]
    assert "diagram_engine" in res["missing"]
    assert any(e["code"] == "missing_required" and e["field"] == "figure_style" for e in res["errors"])


def test_use_defaults_still_requires_core_fields_and_explicit_confirmation():
    # Missing all 4 core user-supplied fields even with use_defaults=True & confirmed=True
    res_missing_core = intake.describe_intake({"use_defaults": True, "confirmed": True})
    assert res_missing_core["ok"] is False
    assert res_missing_core["ready"] is False
    for core_key in ("preset", "title", "problem_scope", "data_source"):
        assert core_key in res_missing_core["missing"]
        assert any(e["field"] == core_key and e["code"] == "missing_required" for e in res_missing_core["errors"])

    # Has all 4 core fields + use_defaults=True, but NOT confirmed yet
    res_unconfirmed = intake.describe_intake({
        "preset": "cumcm",
        "title": "等待确认测试",
        "problem_scope": "1, 2",
        "data_source": "pasted",
        "use_defaults": True,
    })
    assert res_unconfirmed["ok"] is True
    assert res_unconfirmed["ready"] is False
    assert res_unconfirmed["confirmed"] is False
    assert res_unconfirmed["missing"] == ["confirmed"]
    assert res_unconfirmed["answers"]["problem_scope"] == "1,2"
    assert res_unconfirmed["answers"]["figure_variants"] == 1
    assert res_unconfirmed["answers"]["variant_targets"] == []
    assert res_unconfirmed["answers"]["figure_types"] == ["auto"]
    assert "figure_style" in res_unconfirmed["defaulted"]

    # Confirmed + use_defaults=True + all 4 core fields -> ready!
    res_ready = intake.describe_intake(_confirmed_defaults_intake())
    assert res_ready["ok"] is True
    assert res_ready["ready"] is True
    assert res_ready["missing"] == []
    assert res_ready["errors"] == []


def test_manual_complete_intake_without_use_defaults_and_dynamic_defaults():
    manual = _manual_complete_intake(figure_palette="cns:energy-env", editable_pptx=True)
    res = intake.describe_intake(manual)
    assert res["ok"] is True
    assert res["ready"] is True
    assert res["defaulted"] == []
    assert res["answers"]["figure_palette"] == "cns:energy-env"
    assert res["answers"]["editable_pptx"] is True

    # Engine preference cannot grant permission to contact an external service.
    request = _confirmed_defaults_intake(preset="mathorcup-bigdata", diagram_engine="ai-schematic")
    waiting = intake.describe_intake(request)
    assert not waiting["ready"] and "ai_diagram_opt_in" in waiting["missing"]
    res_bd = intake.describe_intake({**request, "ai_diagram_opt_in":"external_if_configured"})
    assert res_bd["ready"] is True
    assert res_bd["answers"]["bigdata"] is True
    assert res_bd["answers"]["ai_diagram_opt_in"] == "external_if_configured"


# ---------------------------------------------------------------------------
# 2. Security, non-bypass, and strict validation
# ---------------------------------------------------------------------------


def test_rejects_secrets_passthrough_deprecated_and_bypass_fields():
    res_secret = intake.describe_intake(_confirmed_defaults_intake(openai_api_key="sk-test-12345678901234567890"))
    assert res_secret["ok"] is False
    assert res_secret["ready"] is False
    assert any(e["code"] == "secret_forbidden" and e["field"] == "openai_api_key" for e in res_secret["errors"])

    res_secret_val = intake.describe_intake(_confirmed_defaults_intake(title="Use sk-abcdefghijklmnopqrstuvwxyz123"))
    assert res_secret_val["ok"] is False
    assert any(e["code"] == "secret_forbidden" and e["field"] == "title" for e in res_secret_val["errors"])

    res_passthrough = intake.describe_intake(_confirmed_defaults_intake(random_extra_knob="anything"))
    assert res_passthrough["ok"] is False
    assert any(e["code"] == "unknown_field" and e["field"] == "random_extra_knob" for e in res_passthrough["errors"])

    res_deprecated = intake.describe_intake(
        _confirmed_defaults_intake(preview_port=18765, optional_figure_budget=5, ab_diagram_mode="key_only")
    )
    assert res_deprecated["ok"] is False
    dep_fields = {e["field"] for e in res_deprecated["errors"] if e["code"] == "deprecated_field"}
    assert dep_fields == {"preview_port", "optional_figure_budget", "ab_diagram_mode"}

    res_bypass = intake.describe_intake(_confirmed_defaults_intake(skip_gates=True, ignore_official_rules=True))
    assert res_bypass["ok"] is False
    byp_fields = {e["field"] for e in res_bypass["errors"] if e["code"] == "bypass_forbidden"}
    assert byp_fields == {"skip_gates", "ignore_official_rules"}

    res_conflict = intake.describe_intake(
        _confirmed_defaults_intake(diagram_engine="ai-schematic", ai_diagram_opt_in="offline_vector")
    )
    assert res_conflict["ok"] is False
    assert any(e["field"] == "ai_diagram_opt_in" and e["code"] == "invalid_combination" for e in res_conflict["errors"])

    res_bad_types = intake.describe_intake({"confirmed": "true", "fast_mode": "false", "preset": "nonexistent"})
    assert res_bad_types["ok"] is False
    err_fields = {e["field"] for e in res_bad_types["errors"]}
    assert {"confirmed", "fast_mode", "preset"}.issubset(err_fields)

    res_non_dict = intake.describe_intake(["not", "a", "dict"])  # type: ignore[arg-type]
    assert res_non_dict["ok"] is False
    assert res_non_dict["ready"] is False
    assert res_non_dict["errors"][0]["code"] == "invalid_type"


# ---------------------------------------------------------------------------
# 3. Figure types, variants (no fixed cap), and suffix-free variant targets
# ---------------------------------------------------------------------------


def test_figure_types_and_variants_validation():
    # Valid multi-variant configuration with >2 (no fixed cap, e.g., 6) and distinct chart types
    ok_res = intake.describe_intake(
        _confirmed_defaults_intake(
            figure_types=["折线图", "热力图", "小提琴图", "雷达图", "箱线图", "帕累托前沿图"],
            figure_variants=6,
            variant_targets=["fig_q1_result", "fig_q2_compare"],
        )
    )
    assert ok_res["ok"] is True
    assert ok_res["ready"] is True
    assert ok_res["answers"]["figure_variants"] == 6
    assert ok_res["answers"]["variant_targets"] == ["fig_q1_result", "fig_q2_compare"]

    # figure_variants > 1 without variant_targets MUST fail even with use_defaults=True
    miss_targets = intake.describe_intake(_confirmed_defaults_intake(figure_variants=2))
    assert miss_targets["ok"] is False
    assert miss_targets["ready"] is False
    assert "variant_targets" in miss_targets["missing"]

    # figure_variants > 1 with explicit empty variant_targets MUST fail
    empty_targets = intake.describe_intake(_confirmed_defaults_intake(figure_variants=3, variant_targets=[]))
    assert empty_targets["ok"] is False
    assert any(e["field"] == "variant_targets" for e in empty_targets["errors"])

    # figure_variants == 1 with non-empty variant_targets MUST fail
    extra_targets = intake.describe_intake(
        _confirmed_defaults_intake(figure_variants=1, variant_targets=["fig_q1_result"])
    )
    assert extra_targets["ok"] is False
    assert any(e["field"] == "variant_targets" and e["code"] == "invalid_combination" for e in extra_targets["errors"])

    # Suffixes or paths in variant_targets MUST fail
    for bad_target in (["fig_q1_result.png"], ["fig_q1_result.pdf"], ["figures/fig_q1"], ["../escape"], ["fig_a", "fig_a"]):
        bad = intake.describe_intake(_confirmed_defaults_intake(figure_variants=2, variant_targets=bad_target))
        assert bad["ok"] is False, f"Expected error for variant_targets={bad_target}"
        assert any(e["field"] == "variant_targets" for e in bad["errors"])

    # Invalid figure_variants values (0, negative, bool, string)
    for bad_v in (0, -2, True, "2", 2.5):
        bad = intake.describe_intake(_confirmed_defaults_intake(figure_variants=bad_v, variant_targets=["fig_q1"]))
        assert bad["ok"] is False, f"Expected error for figure_variants={bad_v!r}"
        assert any(e["field"] == "figure_variants" for e in bad["errors"])

    # Invalid figure_types (empty, duplicates, mixing auto with concrete)
    for bad_ft in ([], ["auto", "热力图"], ["热力图", "热力图"], ["Line", "line"], "heatmap"):
        bad = intake.describe_intake(_confirmed_defaults_intake(figure_types=bad_ft))
        assert bad["ok"] is False, f"Expected error for figure_types={bad_ft!r}"
        assert any(e["field"] == "figure_types" for e in bad["errors"])


# ---------------------------------------------------------------------------
# 4. init_workspace pre-write guards (no silent init, no partial/unconfirmed writes)
# ---------------------------------------------------------------------------


def test_init_workspace_blocks_before_any_writes_on_missing_incomplete_unconfirmed_or_invalid(tmp_path: Path):
    # Raw Python call with no intake (intake=None)
    ws_raw = tmp_path / "ws_raw"
    res_raw = workspace.init_workspace(ws_raw)
    assert res_raw["ok"] is False
    assert "intake" in res_raw
    assert res_raw["intake"]["ready"] is False
    assert not ws_raw.exists()

    # Raw Python legacy kwargs without confirmed JSON intake
    ws_legacy = tmp_path / "ws_legacy"
    res_legacy = workspace.init_workspace(
        ws_legacy,
        preset="cumcm",
        title="Legacy Attempt",
        data_source="pasted",
        problem_scope="all",
    )
    assert res_legacy["ok"] is False
    assert not ws_legacy.exists()

    # Incomplete intake (missing fields, no use_defaults)
    ws_inc = tmp_path / "ws_inc"
    res_inc = workspace.init_workspace(
        ws_inc,
        intake={"preset": "cumcm", "title": "T", "problem_scope": "all", "data_source": "pasted", "confirmed": True},
    )
    assert res_inc["ok"] is False
    assert not ws_inc.exists()

    # Unconfirmed intake (complete via use_defaults=True but confirmed=False)
    ws_unconf = tmp_path / "ws_unconf"
    res_unconf = workspace.init_workspace(ws_unconf, intake=_confirmed_defaults_intake(confirmed=False))
    assert res_unconf["ok"] is False
    assert res_unconf["intake"]["missing"] == ["confirmed"]
    assert not ws_unconf.exists()

    # Invalid intake (suffix in variant_targets)
    ws_bad = tmp_path / "ws_bad"
    res_bad = workspace.init_workspace(
        ws_bad,
        intake=_confirmed_defaults_intake(figure_variants=2, variant_targets=["fig_q1.png"]),
    )
    assert res_bad["ok"] is False
    assert not ws_bad.exists()


# ---------------------------------------------------------------------------
# 5. Data ingest guards BEFORE any writes
# ---------------------------------------------------------------------------


def test_ingest_guards_missing_path_ancestor_and_noop_in_data(tmp_path: Path):
    # 1. Missing path -> fail BEFORE creating workspace directory
    ws_missing = tmp_path / "ws_missing_data"
    res_missing = workspace.init_workspace(
        ws_missing,
        intake=_confirmed_defaults_intake(data_source=str(tmp_path / "does_not_exist")),
        copy_utils=False,
    )
    assert res_missing["ok"] is False
    assert "does not exist" in res_missing["error"]
    assert not ws_missing.exists()

    # 2. Ancestor directory (tmp_path is parent of ws_ancestor) -> fail BEFORE creating workspace directory
    (tmp_path / "sentinel.txt").write_text("hello", encoding="utf-8")
    ws_ancestor = tmp_path / "ws_ancestor"
    res_ancestor = workspace.init_workspace(
        ws_ancestor,
        intake=_confirmed_defaults_intake(data_source=str(tmp_path)),
        copy_utils=False,
    )
    assert res_ancestor["ok"] is False
    assert "ancestor" in res_ancestor["error"].lower() or "recursive" in res_ancestor["error"].lower()
    assert not ws_ancestor.exists()

    # 3. Workspace itself as data_source -> fail BEFORE creating any subdirectories inside existing empty ws
    ws_self = tmp_path / "ws_self"
    ws_self.mkdir()
    res_self = workspace.init_workspace(
        ws_self,
        intake=_confirmed_defaults_intake(data_source=str(ws_self)),
        copy_utils=False,
    )
    assert res_self["ok"] is False
    assert list(ws_self.iterdir()) == []

    # 4. Already inside workspace/data -> safe no-op, preserves existing data file
    ws_indata = tmp_path / "ws_indata"
    (ws_indata / "data").mkdir(parents=True)
    existing_csv = ws_indata / "data" / "attach1.csv"
    existing_csv.write_text("x,y\n1,2\n", encoding="utf-8")

    res_indata = workspace.init_workspace(
        ws_indata,
        intake=_confirmed_defaults_intake(data_source=str(ws_indata / "data")),
        copy_utils=False,
    )
    assert res_indata["ok"] is True
    assert res_indata["data_files_copied"] == 0
    assert existing_csv.read_text(encoding="utf-8") == "x,y\n1,2\n"

    # Also safe no-op when data_source points to a file already inside workspace/data/
    ws_infile = tmp_path / "ws_infile"
    (ws_infile / "data").mkdir(parents=True)
    nested_csv = ws_infile / "data" / "nested.csv"
    nested_csv.write_text("k,v\n9,8\n", encoding="utf-8")
    res_infile = workspace.init_workspace(
        ws_infile,
        intake=_confirmed_defaults_intake(data_source=str(nested_csv)),
        copy_utils=False,
    )
    assert res_infile["ok"] is True
    assert res_infile["data_files_copied"] == 0
    assert nested_csv.read_text(encoding="utf-8") == "k,v\n9,8\n"

    # 5. External directory with copy_to_data vs reference_only
    ext_src = tmp_path / "external_data"
    ext_src.mkdir()
    (ext_src / "input.csv").write_text("a,b\n3,4\n", encoding="utf-8")

    ws_copy = tmp_path / "ws_copy"
    res_copy = workspace.init_workspace(
        ws_copy,
        intake=_confirmed_defaults_intake(data_source=str(ext_src), data_copy_policy="copy_to_data"),
        copy_utils=False,
    )
    assert res_copy["ok"] is True
    assert res_copy["data_files_copied"] == 1
    assert (ws_copy / "data" / "input.csv").is_file()

    ws_ref = tmp_path / "ws_ref"
    res_ref = workspace.init_workspace(
        ws_ref,
        intake=_confirmed_defaults_intake(data_source=str(ext_src), data_copy_policy="reference_only"),
        copy_utils=False,
    )
    assert res_ref["ok"] is True
    assert res_ref["data_files_copied"] == 0
    assert not (ws_ref / "data" / "input.csv").exists()

    # Direct helper defense-in-depth guard
    with pytest.raises(ValueError, match="does not exist"):
        workspace._ingest_data_source(str(tmp_path / "nope"), ws_copy / "data", workspace_dir=ws_copy)
    with pytest.raises(ValueError, match="ancestor|recursively"):
        workspace._ingest_data_source(str(tmp_path), ws_copy / "data", workspace_dir=ws_copy)


# ---------------------------------------------------------------------------
# 6. Authoritative intake, writing_spec.json top-level fields, and clean guides
# ---------------------------------------------------------------------------


def test_confirmed_init_persists_spec_and_clean_guides_authoritatively(tmp_path: Path):
    ws = tmp_path / "ws_confirmed"
    confirmed_intake = _confirmed_defaults_intake(
        preset="mcm",
        title="MCM 2026 Problem A: Marine Thermal Network",
        problem_scope="1,3",
        data_source="none",
        figure_style="nature",
        diagram_engine="drawio",
        figure_types=["折线图", "热力图", "帕累托前沿图"],
        figure_variants=3,
        variant_targets=["fig_q1_result", "fig_q3_pareto"],
        figure_palette="okabe_ito",
        figure_language="en",
        figure_layout="twocolumn_aware",
        editable_pptx=True,
        figure_3d_mode="layered_overlay",
        run_mode="checkpoint",
        subagent_mode="parallel",
        fast_mode=False,
        bigdata=True,
        literature_mode="aminer_if_configured",
        vision_qc_mode="host_and_deterministic",
        reviewer_mode="host_self_review",
    )

    # Pass conflicting legacy kwargs to verify JSON intake is strictly authoritative
    res = workspace.init_workspace(
        ws,
        preset="cumcm",
        title="WRONG LEGACY TITLE",
        figure_style="academic",
        diagram_engine="html",
        intake=confirmed_intake,
        copy_utils=True,
    )
    assert res["ok"] is True
    assert res["preset"] == "mcm"
    assert "preview_url" not in res
    assert "preview" not in res
    assert not (ws / "figures" / "_optional").exists()

    spec_file = ws / ".mh" / "writing_spec.json"
    assert spec_file.is_file()
    spec = json.loads(spec_file.read_text(encoding="utf-8"))

    # Top-level figure fields + embedded spec["intake"]
    assert spec["preset"] == "mcm"
    assert spec["title"] == "MCM 2026 Problem A: Marine Thermal Network"
    assert spec["figure_style"] == "nature"
    assert spec["diagram_engine"] == "drawio"
    assert spec["figure_types"] == ["折线图", "热力图", "帕累托前沿图"]
    assert spec["figure_variants"] == 3
    assert spec["variant_targets"] == ["fig_q1_result", "fig_q3_pareto"]
    assert spec["problem_scope"] == "1,3"
    assert spec["bigdata"] is True
    assert spec["intake"]["confirmed"] is True
    assert spec["intake"]["figure_types"] == ["折线图", "热力图", "帕累托前沿图"]
    assert spec["intake"]["figure_variants"] == 3
    assert spec["intake"]["variant_targets"] == ["fig_q1_result", "fig_q3_pareto"]
    assert spec["intake"]["editable_pptx"] is True
    assert spec["intake"]["figure_3d_mode"] == "layered_overlay"

    # Retired fields must not exist in writing_spec.json
    for retired in ("preview_port", "preview_url", "preview_mode", "optional_figure_budget", "ab_diagram_mode"):
        assert retired not in spec

    # Verify AGENTS.md and CLAUDE.md reflect normalized choices and zero legacy dashboard/optional/AB instructions
    for guide_name in ("AGENTS.md", "CLAUDE.md"):
        text = (ws / guide_name).read_text(encoding="utf-8")
        assert workspace.GUIDE_BEGIN_MARKER in text
        assert workspace.GUIDE_END_MARKER in text
        assert "MH_DATA_FIG_ENGINE=nature" in text
        assert "MH_DATA_FIG_PALETTE=okabe_ito" in text
        assert "- 语言: English" in text
        assert "MH_TWOCOLUMN=1" in text
        assert "MH_PROBLEM_SCOPE=1,3" in text
        assert "figure_variants=3" in text
        assert "fig_q1_result" in text and "fig_q3_pareto" in text
        assert "figures/_variants/<figure_name>/" in text
        assert "meta.json" in text
        assert "mma figure list-variants" in text
        assert "mma figure pick-variant" in text
        assert "select_figure_variant" in text
        assert "mma impact check" in text
        assert "mma cns search" in text
        assert "mma decide list" in text
        assert "mma progress set" in text
        assert "editable_pptx=on" in text
        assert "figure_3d_mode=layered_overlay" in text

        # Forbidden legacy instructions must be completely absent
        for forbidden in (
            "mma preview",
            "18765",
            "preview_port",
            "Web 预览台",
            "展示台",
            "figures/_optional",
            "list-optional",
            "adopt-optional",
            "pick-ab",
            "list-ab",
            "select_ab_figure",
            "备选图额度",
        ):
            assert forbidden not in text, f"Found retired instruction {forbidden!r} in {guide_name}"


# ---------------------------------------------------------------------------
# 7. Safe re-init: update generated guides without clobbering user content
#    or silently changing an existing project
# ---------------------------------------------------------------------------


def test_reinit_prevents_silent_project_change_and_preserves_user_guide_content(tmp_path: Path):
    ws = tmp_path / "ws_reinit"
    intake_v1 = _confirmed_defaults_intake(
        preset="cumcm",
        title="项目初版",
        figure_style="academic",
        figure_variants=1,
    )
    res1 = workspace.init_workspace(ws, intake=intake_v1, copy_utils=False)
    assert res1["ok"] is True
    orig_created_at = res1["spec"]["created_at"]

    # User adds custom header BEFORE managed block and custom notes AFTER managed block
    user_header = "# My Team Custom Header\nDo not delete this header.\n\n"
    user_footer = "\n## Team Notes\nCustom parameter note: alpha = 0.42.\n"
    for guide_name in ("AGENTS.md", "CLAUDE.md"):
        gp = ws / guide_name
        gp.write_text(user_header + gp.read_text(encoding="utf-8") + user_footer, encoding="utf-8")

    # 1. Re-init with DIFFERENT settings WITHOUT allow_reinit -> BLOCKED, nothing modified!
    intake_v2_blocked = _confirmed_defaults_intake(
        preset="cumcm",
        title="项目二版（改了风格和变体）",
        figure_style="nature",
        figure_variants=2,
        variant_targets=["fig_q1_result"],
    )
    spec_before = (ws / ".mh" / "writing_spec.json").read_text(encoding="utf-8")
    agents_before = (ws / "AGENTS.md").read_text(encoding="utf-8")

    res_blocked = workspace.init_workspace(ws, intake=intake_v2_blocked, copy_utils=False)
    assert res_blocked["ok"] is False
    assert "changed_fields" in res_blocked
    assert "figure_style" in res_blocked["changed_fields"]
    assert "figure_variants" in res_blocked["changed_fields"]
    assert (ws / ".mh" / "writing_spec.json").read_text(encoding="utf-8") == spec_before
    assert (ws / "AGENTS.md").read_text(encoding="utf-8") == agents_before

    # 2. Re-init with IDENTICAL confirmed intake -> idempotent success, preserves user content & created_at
    res_same = workspace.init_workspace(ws, intake=intake_v1, copy_utils=False)
    assert res_same["ok"] is True
    assert res_same["reinitialized"] is True
    assert res_same["changed_fields"] == []
    assert res_same["spec"]["created_at"] == orig_created_at
    assert user_header.strip() in (ws / "AGENTS.md").read_text(encoding="utf-8")
    assert user_footer.strip() in (ws / "AGENTS.md").read_text(encoding="utf-8")

    # 3. Re-init with DIFFERENT settings + explicit intake["allow_reinit"]=True ->
    #    updates generated content (no stale academic/variants=1) AND preserves user header & footer!
    intake_v2_allowed = dict(intake_v2_blocked, allow_reinit=True)
    res_updated = workspace.init_workspace(ws, intake=intake_v2_allowed, copy_utils=False)
    assert res_updated["ok"] is True
    assert res_updated["reinitialized"] is True
    assert res_updated["spec"]["created_at"] == orig_created_at
    assert res_updated["spec"]["figure_style"] == "nature"
    assert res_updated["spec"]["figure_variants"] == 2
    assert res_updated["spec"]["variant_targets"] == ["fig_q1_result"]

    for guide_name in ("AGENTS.md", "CLAUDE.md"):
        updated_txt = (ws / guide_name).read_text(encoding="utf-8")
        assert user_header.strip() in updated_txt
        assert user_footer.strip() in updated_txt
        assert "MH_DATA_FIG_ENGINE=nature" in updated_txt
        assert "MH_DATA_FIG_ENGINE=default" not in updated_txt
        assert "项目二版（改了风格和变体）" in updated_txt
        assert "项目初版" not in updated_txt
        assert updated_txt.count(workspace.GUIDE_BEGIN_MARKER) == 1
        assert updated_txt.count(workspace.GUIDE_END_MARKER) == 1


def test_init_preserves_preexisting_user_guide_and_upgrades_legacy_unmarked_guide(tmp_path: Path):
    # Case A: Pre-existing user-authored AGENTS.md without markers
    ws_user = tmp_path / "ws_user_guide"
    ws_user.mkdir()
    (ws_user / "AGENTS.md").write_text("# Existing Repo Guidelines\nKeep every rule here.\n", encoding="utf-8")

    res_a = workspace.init_workspace(ws_user, intake=_confirmed_defaults_intake(), copy_utils=False)
    assert res_a["ok"] is True
    agents_txt = (ws_user / "AGENTS.md").read_text(encoding="utf-8")
    assert "# Existing Repo Guidelines\nKeep every rule here." in agents_txt
    assert workspace.GUIDE_BEGIN_MARKER in agents_txt
    assert workspace.GUIDE_END_MARKER in agents_txt

    # Case B: Legacy unmarked MathAgent workspace with old dashboard/optional/AB guide + trailing user notes
    ws_leg = tmp_path / "ws_legacy_upgrade"
    (ws_leg / ".mh").mkdir(parents=True)
    (ws_leg / ".mh" / "writing_spec.json").write_text(
        json.dumps({"schema_version": 3, "preset": "cumcm", "title": "旧项目", "preview_port": 18765}),
        encoding="utf-8",
    )
    legacy_guide = (
        "# 数学建模竞赛工作区指南（MathAgent Modeling Kit）\n\n"
        "## 常用统一命令\n"
        "```bash\nmma preview . --background\nmma figure pick-ab fig_roadmap B --workspace .\n```\n\n"
        "## 关键产物约定\n"
        "- `figures/_optional/`\n\n"
        "## 本项目用户表单配置\n"
        "- **数据与赛题位置**：`./data/`\n"
        "- **成果展示预览台地址**：`http://127.0.0.1:18765/`\n\n"
        "## 用户手写补充\n不要删掉这一段用户手写说明！\n"
    )
    (ws_leg / "AGENTS.md").write_text(legacy_guide, encoding="utf-8")

    # Blocked without allow_reinit
    res_block = workspace.init_workspace(ws_leg, intake=_confirmed_defaults_intake(title="升级后项目"), copy_utils=False)
    assert res_block["ok"] is False

    # Allowed with allow_reinit=True -> removes stale legacy commands AND preserves user notes
    res_up = workspace.init_workspace(
        ws_leg,
        intake=_confirmed_defaults_intake(title="升级后项目"),
        allow_reinit=True,
        copy_utils=False,
    )
    assert res_up["ok"] is True
    upgraded = (ws_leg / "AGENTS.md").read_text(encoding="utf-8")
    assert "mma preview" not in upgraded
    assert "pick-ab" not in upgraded
    assert "18765" not in upgraded
    assert "figures/_optional" not in upgraded
    assert "## 用户手写补充" in upgraded
    assert "不要删掉这一段用户手写说明！" in upgraded
    assert "升级后项目" in upgraded

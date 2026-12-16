"""Tests for MCP JSON-RPC 2.0 server, confirmed intake CLI/MCP flows, local variants, schema hygiene, installer safety, reviewer timeout, and doctor."""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path
from typing import Any

import pytest

TESTS_DIR = Path(__file__).resolve().parent
KIT_ROOT = TESTS_DIR.parent
for _p in (str(KIT_ROOT / "src"), str(TESTS_DIR)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from kit_test_support import make_confirmed_intake, make_input_dir, rpc_call as _rpc, write_json  # noqa: E402
from mathagent_kit import cli, installer, paths, reviewer, runtime, setup_all  # noqa: E402


def _iter_schema_enums(node: Any, trail: str = "") -> list[tuple[str, Any]]:
    """Recursively collect every (json_path, enum_value) inside a JSON Schema object."""
    found: list[tuple[str, Any]] = []
    if isinstance(node, dict):
        if "enum" in node:
            found.append((f"{trail}.enum" if trail else "enum", node["enum"]))
        for key, val in node.items():
            sub_trail = f"{trail}.{key}" if trail else str(key)
            found.extend(_iter_schema_enums(val, sub_trail))
    elif isinstance(node, list):
        for idx, item in enumerate(node):
            found.extend(_iter_schema_enums(item, f"{trail}[{idx}]"))
    return found


def _parse_cli_json(capsys) -> dict[str, Any]:
    cap = capsys.readouterr()
    raw = (cap.out or cap.err).strip()
    assert raw, "Expected JSON output from CLI command"
    return json.loads(raw)


def _group_variant_map(group: dict[str, Any]) -> dict[str, Any]:
    raw = group.get("variants")
    if isinstance(raw, list):
        return {str(v["index"]): v for v in raw if isinstance(v, dict) and "index" in v}
    if isinstance(raw, dict):
        return {str(k): v for k, v in raw.items()}
    raise AssertionError(f"Expected variants list/mapping in group: {group}")


def test_mcp_tool_schemas_have_no_empty_enum_values():
    """Regression: Gemini rejects MCP tool schemas containing empty strings in any enum."""
    tools = _rpc("tools/list")["tools"]
    assert len(tools) > 0
    seen_names: set[str] = set()
    for tool in tools:
        tname = tool["name"]
        assert tname and tname not in seen_names, f"Invalid or duplicate tool name: {tname!r}"
        seen_names.add(tname)
        assert tool.get("description")
        schema = tool.get("inputSchema")
        assert isinstance(schema, dict)
        for path_str, enum_vals in _iter_schema_enums(schema):
            assert isinstance(enum_vals, list) and len(enum_vals) > 0, (
                f"Empty enum list in MCP tool '{tname}' at {path_str}"
            )
            for item in enum_vals:
                assert not (isinstance(item, str) and item.strip() == ""), (
                    f"Empty string in MCP enum for tool '{tname}' at {path_str}: {enum_vals!r}"
                )


def test_mcp_protocol_intake_variants_and_no_server_or_bonus_pool(tmp_path: Path):
    init = _rpc("initialize", {"protocolVersion": "2024-11-05"})
    assert init["serverInfo"]["name"] == "mathagent-modeling"
    assert _rpc("ping") == {}

    tools = _rpc("tools/list")["tools"]
    names = {t["name"] for t in tools}

    # Core + new confirmed-intake & local-variant tools must be present (no literal count check)
    for expected in (
        "get_startup_checklist", "init_workspace", "select_figure_variant",
        "run_python_script", "compile_paper", "export_docx",
        "search_figure_recipes", "get_figure_recipe", "vision_check_figure",
        "run_quality_gate", "report_progress",
        "search_cns_references", "get_cns_palette", "export_figure_pptx",
        "plan_figure_pack", "prepare_3d_grid_overlay", "build_3d_mechanism_overlay",
        "get_credential_guide", "check_change_impact",
        "recommend_modeling_methods", "probe_modeling_risks", "record_modeling_decision",
        "manage_experiments", "verify_claim_trace",
    ):
        assert expected in names, f"Missing expected MCP tool: {expected}"

    # Obsolete HTTP preview server, unsolicited bonus pool, and mandatory A/B tools must be gone
    for obsolete in ("start_live_preview", "manage_optional_figures", "select_ab_figure"):
        assert obsolete not in names, f"Obsolete MCP tool still exposed: {obsolete}"

    # init_workspace schema must not expose preview server/port parameters
    init_props = next(t["inputSchema"]["properties"] for t in tools if t["name"] == "init_workspace")
    for obsolete_prop in ("preview_port", "start_preview", "preview_mode"):
        assert obsolete_prop not in init_props, f"Obsolete init_workspace param: {obsolete_prop}"

    # vision_check_figure must NOT require `files`
    vis_schema = next(t["inputSchema"] for t in tools if t["name"] == "vision_check_figure")
    assert vis_schema["required"] == ["workspace"]

    # Resources listing & read
    resources = _rpc("resources/list")["resources"]
    assert len(resources) > 0
    r0 = _rpc("resources/read", {"uri": resources[0]["uri"]})
    assert len(r0["contents"][0]["text"]) > 20

    # 1. MCP get_startup_checklist: empty and partial answers report missing fields with no side effects
    r_chk_empty = _rpc("tools/call", {"name": "get_startup_checklist", "arguments": {}})
    assert r_chk_empty["isError"] is False
    chk_empty = json.loads(r_chk_empty["content"][0]["text"])
    assert chk_empty["ok"] is True
    assert chk_empty["ready"] is False
    assert chk_empty["missing"]
    assert chk_empty["questions"]

    r_chk_part = _rpc(
        "tools/call",
        {"name": "get_startup_checklist", "arguments": {"answers": {"preset": "cumcm", "title": "部分填写测试"}}},
    )
    assert r_chk_part["isError"] is False
    chk_part = json.loads(r_chk_part["content"][0]["text"])
    assert chk_part["ready"] is False
    assert chk_part["missing"]
    assert chk_part["answers"]["preset"] == "cumcm"
    assert chk_part["answers"]["title"] == "部分填写测试"

    # 2. MCP init_workspace rejects missing or unconfirmed intake BEFORE creating anything
    ws_blocked = tmp_path / "mcp_blocked_ws"
    r_no_intake = _rpc("tools/call", {"name": "init_workspace", "arguments": {"workspace": str(ws_blocked)}})
    assert r_no_intake["isError"] is True
    p_no_intake = json.loads(r_no_intake["content"][0]["text"])
    assert p_no_intake["ok"] is False
    assert isinstance(p_no_intake.get("intake"), dict)
    assert not ws_blocked.exists()

    unconf_intake = make_confirmed_intake(tmp_path, preset="cumcm", title="未确认MCP测试", confirmed=False)
    r_unconf = _rpc(
        "tools/call",
        {"name": "init_workspace", "arguments": {"workspace": str(ws_blocked), "intake": unconf_intake}},
    )
    assert r_unconf["isError"] is True
    p_unconf = json.loads(r_unconf["content"][0]["text"])
    assert p_unconf["ok"] is False
    assert isinstance(p_unconf.get("intake"), dict)
    assert not ws_blocked.exists()

    # Retired server/bonus-pool/A-B keys must be rejected by get_startup_checklist
    r_dep = _rpc(
        "tools/call",
        {"name": "get_startup_checklist", "arguments": {"answers": {"preset": "cumcm", "preview_port": 18765}}},
    )
    dep_payload = json.loads(r_dep["content"][0]["text"])
    assert dep_payload["ok"] is False
    assert any(e.get("code") == "deprecated_field" for e in dep_payload.get("errors", []))

    # 3. Default workspace (figure_variants=1) has zero unsolicited variant candidates
    input_dir = make_input_dir(tmp_path, "mcp_input")
    ws_default = tmp_path / "mcp_default_ws"
    default_intake = make_confirmed_intake(preset="cumcm", title="默认单图MCP测试", data_source=input_dir)
    r_init_def = _rpc(
        "tools/call",
        {"name": "init_workspace", "arguments": {"workspace": str(ws_default), "intake": default_intake, "copy_utils": False}},
    )
    assert r_init_def["isError"] is False, r_init_def
    r_var_def = _rpc("tools/call", {"name": "select_figure_variant", "arguments": {"workspace": str(ws_default)}})
    assert r_var_def["isError"] is False
    var_def = json.loads(r_var_def["content"][0]["text"])
    assert var_def["ok"] is True
    assert var_def["opt_in"] is False
    assert var_def["count"] == 0
    assert var_def["groups"] == []

    # 4. Confirmed opt-in intake passes get_startup_checklist and propagates choices through init_workspace
    confirmed_intake = make_confirmed_intake(
        preset="cumcm",
        title="MCP测试",
        data_source=input_dir,
        problem_scope="all",
        figure_style="nature",
        diagram_engine="html",
        run_mode="checkpoint",
        subagent_mode="off",
        fast_mode=False,
        figure_types=["折线图", "热力图"],
        figure_variants=2,
        variant_targets=["fig_q1_result"],
        confirmed=True,
    )
    r_chk_ok = _rpc("tools/call", {"name": "get_startup_checklist", "arguments": {"answers": confirmed_intake}})
    assert r_chk_ok["isError"] is False
    chk_ok = json.loads(r_chk_ok["content"][0]["text"])
    assert chk_ok["ok"] is True
    assert chk_ok["ready"] is True
    assert chk_ok["missing"] == []
    assert chk_ok["errors"] == []

    ws = tmp_path / "mcp_ws"
    r_init = _rpc("tools/call", {"name": "init_workspace", "arguments": {"workspace": str(ws), "intake": confirmed_intake}})
    assert r_init["isError"] is False, r_init
    init_payload = json.loads(r_init["content"][0]["text"])
    assert init_payload["ok"] is True
    assert (ws / ".mh" / "writing_spec.json").is_file()
    assert not (ws / "figures" / "_optional").exists()
    assert not (ws / "figures" / "_ab").exists()

    spec = json.loads((ws / ".mh" / "writing_spec.json").read_text(encoding="utf-8"))
    assert spec["figure_style"] == "nature"
    assert spec["run_mode"] == "checkpoint"
    assert spec["subagent_mode"] == "off"
    assert spec["figure_types"] == ["折线图", "热力图"]
    assert spec["figure_variants"] == 2
    assert spec["variant_targets"] == ["fig_q1_result"]
    assert spec["intake"]["confirmed"] is True

    # Before generating variant files, list reports the authorized target as missing (never creates unsolicited files)
    r_var_missing = _rpc("tools/call", {"name": "select_figure_variant", "arguments": {"workspace": str(ws)}})
    assert r_var_missing["isError"] is False
    var_missing = json.loads(r_var_missing["content"][0]["text"])
    assert var_missing["ok"] is True
    assert var_missing["opt_in"] is True
    assert var_missing["missing_targets"] == ["fig_q1_result"]
    assert var_missing["groups"][0]["exists"] is False

    # Create explicit on-request multi-format chart variants and select via MCP
    vdir = ws / "figures" / "_variants" / "fig_q1_result"
    vdir.mkdir(parents=True, exist_ok=True)
    write_json(vdir / "meta.json", {"1": {"label": "折线图"}, "2": {"label": "热力图"}})
    v1_png = b"\x89PNG\r\n\x1a\nvariant-1-line"
    v2_png = b"\x89PNG\r\n\x1a\nvariant-2-heatmap"
    v2_pdf = b"%PDF-1.4\n% variant 2 heatmap\n"
    (vdir / "1.png").write_bytes(v1_png)
    (vdir / "2.png").write_bytes(v2_png)
    (vdir / "2.pdf").write_bytes(v2_pdf)

    r_var_list = _rpc("tools/call", {"name": "select_figure_variant", "arguments": {"workspace": str(ws)}})
    assert r_var_list["isError"] is False
    var_list = json.loads(r_var_list["content"][0]["text"])
    assert var_list["ok"] is True and var_list["count"] == 1 and var_list["valid_count"] == 1
    vmap = _group_variant_map(var_list["groups"][0])
    assert set(vmap.keys()) == {"1", "2"}
    assert vmap["1"]["label"] == "折线图"
    assert vmap["2"]["label"] == "热力图"

    r_var_pick = _rpc(
        "tools/call",
        {
            "name": "select_figure_variant",
            "arguments": {"workspace": str(ws), "figure_name": "fig_q1_result", "choice": "2"},
        },
    )
    assert r_var_pick["isError"] is False, r_var_pick
    pick_payload = json.loads(r_var_pick["content"][0]["text"])
    assert pick_payload["ok"] is True and pick_payload["choice"] == 2
    assert (ws / "figures" / "fig_q1_result.png").read_bytes() == v2_png
    assert (ws / "figures" / "fig_q1_result.pdf").read_bytes() == v2_pdf

    # 5. Core tool calls: run_python_script -> path escape block -> vision status -> recipe -> progress
    (ws / "code" / "hello.py").write_text("import numpy as np; print('SUM=', int(np.sum([1,2,3])))\n", encoding="utf-8")
    r_py = _rpc("tools/call", {"name": "run_python_script", "arguments": {"workspace": str(ws), "script": "code/hello.py"}})
    assert r_py["isError"] is False
    py_payload = json.loads(r_py["content"][0]["text"])
    assert "SUM= 6" in py_payload["stdout"]

    # Path traversal must be rejected
    r_esc = _rpc("tools/call", {"name": "run_python_script", "arguments": {"workspace": str(ws), "script": "../escape.py"}})
    assert r_esc["isError"] is True

    # vision_check_figure status works without files arg
    r_vis = _rpc("tools/call", {"name": "vision_check_figure", "arguments": {"workspace": str(ws), "mode": "status"}})
    assert r_vis["isError"] is False

    # get_figure_recipe works for journal category and returns image block too
    r_rec = _rpc("tools/call", {"name": "get_figure_recipe", "arguments": {"category": "journal", "number": 1}})
    assert r_rec["isError"] is False
    assert any(b["type"] == "image" for b in r_rec["content"])

    # report_progress with custom event_type (must NOT create or start any preview server)
    r_prog = _rpc("tools/call", {
        "name": "report_progress",
        "arguments": {"workspace": str(ws), "stage": "analysis", "status": "running", "note": "开始拆题", "event_type": "milestone"},
    })
    assert r_prog["isError"] is False
    assert not (ws / ".mh" / "preview_server.json").exists()


def test_cli_intake_init_variants_and_no_server_or_bonus_pool(tmp_path: Path, capsys):
    # Obsolete CLI commands (preview server, mandatory A/B, optional figure pool) must be absent
    parser = cli.build_parser()
    for obsolete_argv in (
        ["preview", "."],
        ["figure", "list-ab"],
        ["figure", "pick-ab", "fig_roadmap", "A"],
        ["figure", "list-optional"],
        ["figure", "register-optional", "fig_opt_1"],
        ["figure", "adopt-optional", "fig_opt_1"],
        ["figure", "reject-optional", "fig_opt_1"],
    ):
        with pytest.raises(SystemExit):
            parser.parse_args(obsolete_argv)
    capsys.readouterr()

    # 1. `mma intake --json` with no answers reports incomplete checklist
    assert cli.main(["intake", "--json"]) == 0
    empty_res = _parse_cli_json(capsys)
    assert empty_res["ok"] is True
    assert empty_res["ready"] is False
    assert empty_res["missing"]
    assert empty_res["questions"]

    # 2. `mma intake --answers <partial.json> --json` preserves partial choices and lists remaining gaps
    partial_path = write_json(tmp_path / "partial_intake.json", {"preset": "mcm", "title": "Partial Topic"})
    assert cli.main(["intake", "--answers", str(partial_path), "--json"]) == 0
    part_res = _parse_cli_json(capsys)
    assert part_res["ready"] is False
    assert part_res["missing"]
    assert part_res["answers"]["preset"] == "mcm"
    assert part_res["answers"]["title"] == "Partial Topic"

    # 3. `mma init WS --intake <unconfirmed.json> --json` refuses creation with non-zero exit
    unconf_path = write_json(
        tmp_path / "unconfirmed_intake.json",
        make_confirmed_intake(tmp_path, preset="cumcm", title="未确认CLI", confirmed=False),
    )
    ws_blocked = tmp_path / "cli_blocked_ws"
    rc_bad = cli.main(["init", str(ws_blocked), "--intake", str(unconf_path), "--json"])
    assert rc_bad != 0
    bad_out = _parse_cli_json(capsys)
    assert bad_out["ok"] is False
    assert isinstance(bad_out.get("intake"), dict)
    assert not ws_blocked.exists()

    # 4. `mma init WS --intake <confirmed.json> --json` succeeds and propagates choices
    input_dir = make_input_dir(tmp_path, "cli_input")
    conf_data = make_confirmed_intake(
        preset="cumcm",
        title="CLI全链路测试",
        data_source=input_dir,
        problem_scope="1,2",
        figure_style="academic",
        diagram_engine="html",
        run_mode="auto",
        subagent_mode="parallel",
        fast_mode=False,
        figure_types=["分组柱状图", "箱线图"],
        figure_variants=2,
        variant_targets=["fig_q2_compare"],
        confirmed=True,
    )
    conf_path = write_json(tmp_path / "confirmed_intake.json", conf_data)
    ws = tmp_path / "cli_ws"
    assert cli.main(["init", str(ws), "--intake", str(conf_path), "--json"]) == 0
    init_out = _parse_cli_json(capsys)
    assert init_out["ok"] is True
    spec = json.loads((ws / ".mh" / "writing_spec.json").read_text(encoding="utf-8"))
    assert spec["problem_scope"] == "1,2"
    assert spec["subagent_mode"] == "parallel"
    assert spec["figure_types"] == ["分组柱状图", "箱线图"]
    assert spec["figure_variants"] == 2
    assert spec["variant_targets"] == ["fig_q2_compare"]
    assert spec["intake"]["confirmed"] is True

    # 5. `mma figure list-variants` & `mma figure pick-variant` end-to-end
    assert cli.main(["figure", "list-variants", "--workspace", str(ws), "--json"]) == 0
    lv_before = _parse_cli_json(capsys)
    assert lv_before["ok"] is True
    assert lv_before["missing_targets"] == ["fig_q2_compare"]
    assert lv_before["groups"][0]["exists"] is False

    vdir = ws / "figures" / "_variants" / "fig_q2_compare"
    vdir.mkdir(parents=True, exist_ok=True)
    write_json(vdir / "meta.json", {"1": {"label": "分组柱状图"}, "2": {"label": "箱线图"}})
    v1_png = b"\x89PNG\r\n\x1a\ncli-variant-1"
    v2_png = b"\x89PNG\r\n\x1a\ncli-variant-2"
    v2_pdf = b"%PDF-1.4\n% cli variant 2 boxplot\n"
    (vdir / "1.png").write_bytes(v1_png)
    (vdir / "2.png").write_bytes(v2_png)
    (vdir / "2.pdf").write_bytes(v2_pdf)

    assert cli.main(["figure", "list-variants", "--workspace", str(ws), "--json"]) == 0
    lv_out = _parse_cli_json(capsys)
    assert lv_out["ok"] is True and lv_out["count"] == 1 and lv_out["valid_count"] == 1
    assert lv_out["groups"][0]["figure"] == "fig_q2_compare"

    assert cli.main(["figure", "pick-variant", "fig_q2_compare", "2", "--workspace", str(ws), "--json"]) == 0
    pv_out = _parse_cli_json(capsys)
    assert pv_out["ok"] is True and pv_out["choice"] == 2
    assert hashlib.sha256((ws / "figures" / "fig_q2_compare.png").read_bytes()).hexdigest() == hashlib.sha256(v2_png).hexdigest()
    assert hashlib.sha256((ws / "figures" / "fig_q2_compare.pdf").read_bytes()).hexdigest() == hashlib.sha256(v2_pdf).hexdigest()


def test_installer_supports_all_targets_preserves_unrelated_files_and_merges_idempotently(tmp_path: Path):
    for target in ("claude", "codex", "dsh", "antigravity", "cursor", "generic"):
        cfg = installer.generate_mcp_config(target)
        assert cfg["target"] == target
        serialized = json.dumps(cfg)
        assert "mcp_entry.py" in serialized

    # Regression: installing and uninstalling skills must strictly preserve unrelated user files/skills
    # and non-destructively back up any pre-existing unowned same-named skill directory
    skills_dest = tmp_path / "agent_skills"
    unrelated_skill = skills_dest / "my-custom-skill"
    unrelated_skill.mkdir(parents=True)
    (unrelated_skill / "SKILL.md").write_text("# Custom User Skill\nDo not delete.\n", encoding="utf-8")
    (unrelated_skill / "helper.txt").write_text("custom-helper-payload", encoding="utf-8")
    unrelated_file = skills_dest / "README_LOCAL.md"
    unrelated_file.write_text("keep-my-notes", encoding="utf-8")
    preexisting_unowned = skills_dest / "math-modeling-orchestrator"
    preexisting_unowned.mkdir(parents=True)
    (preexisting_unowned / "SKILL.md").write_text("# User Custom Modeling Skill\n", encoding="utf-8")

    inst1 = installer.install_skills("agents", packs=["core"], dest=skills_dest)
    assert inst1["ok"] is True and inst1["skill_count"] > 0
    assert (skills_dest / "math-modeling-orchestrator" / "SKILL.md").is_file()
    assert installer.is_owned_skill_dir(skills_dest / "math-modeling-orchestrator", expected_skill="math-modeling-orchestrator")
    assert any(b["skill"] == "math-modeling-orchestrator" for b in inst1["backups"])
    bak_entry = next(b for b in inst1["backups"] if b["skill"] == "math-modeling-orchestrator")
    assert (Path(bak_entry["backup"]) / "SKILL.md").read_text(encoding="utf-8") == "# User Custom Modeling Skill\n"
    assert (unrelated_skill / "SKILL.md").read_text(encoding="utf-8") == "# Custom User Skill\nDo not delete.\n"
    assert (unrelated_skill / "helper.txt").read_text(encoding="utf-8") == "custom-helper-payload"
    assert unrelated_file.read_text(encoding="utf-8") == "keep-my-notes"

    # Re-install (idempotent for owned dirs) + unowned same-named skill in another pack must be skipped on uninstall
    inst2 = installer.install_skills("agents", packs=["core"], dest=skills_dest)
    assert inst2["ok"] is True and inst2["backups"] == []
    assert "math-modeling-orchestrator" in inst2["replaced_owned"]
    unowned_fig = skills_dest / "paper-figure"
    unowned_fig.mkdir(parents=True)
    (unowned_fig / "SKILL.md").write_text("# Unowned Paper Figure Skill\n", encoding="utf-8")

    uninst = installer.uninstall_skills(dest=skills_dest, packs=["core", "figures"])
    assert uninst["ok"] is True and uninst["removed_count"] == inst1["skill_count"]
    assert "paper-figure" in uninst["skipped_unowned"]
    assert not (skills_dest / "math-modeling-orchestrator").exists()
    assert (unowned_fig / "SKILL.md").read_text(encoding="utf-8") == "# Unowned Paper Figure Skill\n"
    assert (Path(bak_entry["backup"]) / "SKILL.md").read_text(encoding="utf-8") == "# User Custom Modeling Skill\n"
    assert (unrelated_skill / "SKILL.md").read_text(encoding="utf-8") == "# Custom User Skill\nDo not delete.\n"
    assert (unrelated_skill / "helper.txt").read_text(encoding="utf-8") == "custom-helper-payload"
    assert unrelated_file.read_text(encoding="utf-8") == "keep-my-notes"

    # setup_all._remove_installed_skills wrapper also respects ownership markers
    inst3 = installer.install_skills("agents", packs=["core"], dest=skills_dest)
    assert inst3["ok"] is True
    removed = setup_all._remove_installed_skills(skills_dest)
    assert removed == inst3["skill_count"]
    assert (unowned_fig / "SKILL.md").read_text(encoding="utf-8") == "# Unowned Paper Figure Skill\n"
    assert (unrelated_skill / "SKILL.md").read_text(encoding="utf-8") == "# Custom User Skill\nDo not delete.\n"
    assert unrelated_file.read_text(encoding="utf-8") == "keep-my-notes"

    # Test JSON merge & remove (preserving unrelated top-level keys and other MCP servers)
    mcp_json = tmp_path / "mcp.json"
    mcp_json.write_text(
        '{"theme": "paper", "mcpServers": {"other": {"command": "echo"}}}\n',
        encoding="utf-8",
    )
    entry = installer.build_std_mcp_entry()
    setup_all._merge_json_mcp(mcp_json, entry, remove=False)
    data = json.loads(mcp_json.read_text(encoding="utf-8"))
    assert data["theme"] == "paper"
    assert "other" in data["mcpServers"] and setup_all.MCP_SERVER_NAME in data["mcpServers"]

    setup_all._merge_json_mcp(mcp_json, entry, remove=True)
    data2 = json.loads(mcp_json.read_text(encoding="utf-8"))
    assert data2["theme"] == "paper"
    assert "other" in data2["mcpServers"] and setup_all.MCP_SERVER_NAME not in data2["mcpServers"]

    # Test TOML marked block merge & remove
    codex_toml = tmp_path / "config.toml"
    codex_toml.write_text('model = "o3"\n', encoding="utf-8")
    blk = setup_all._codex_toml_block(installer.best_mcp_python(), installer.build_mcp_env())
    setup_all._replace_marked_block(codex_toml, blk, remove=False)
    setup_all._replace_marked_block(codex_toml, blk, remove=False)  # idempotent
    txt = codex_toml.read_text(encoding="utf-8")
    assert txt.count(setup_all.BEGIN_MARKER) == 1
    setup_all._replace_marked_block(codex_toml, "", remove=True)
    assert setup_all.BEGIN_MARKER not in codex_toml.read_text(encoding="utf-8")
    assert 'model = "o3"' in codex_toml.read_text(encoding="utf-8")


def test_reviewer_timeout_reads_config_and_doctor_reports_capabilities(tmp_path: Path, monkeypatch):
    cfg_file = tmp_path / "config.toml"
    cfg_file.write_text("[reviewer]\ntimeout_seconds = 915\n", encoding="utf-8")
    monkeypatch.setattr(paths, "USER_CONFIG_FILE", cfg_file)
    assert reviewer.resolve_reviewer_timeout(None) == 915
    assert reviewer.resolve_reviewer_timeout(120) == 120

    rep = runtime.doctor_report()
    assert "capabilities" in rep
    assert rep["capabilities"]["word_math_engine"]["ready"] is True
    assert rep["capabilities"]["html_pdf_renderer"]["ready"] is True

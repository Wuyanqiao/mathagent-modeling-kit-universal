"""Tests for 33-tool MCP JSON-RPC 2.0 server, installer/setup config merging, reviewer timeout, and doctor."""

from __future__ import annotations

import json
import sys
from pathlib import Path

KIT_ROOT = Path(__file__).resolve().parents[1]
if str(KIT_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(KIT_ROOT / "src"))

from mathagent_kit import installer, mcp_server, paths, reviewer, runtime, setup_all  # noqa: E402


def _rpc(method: str, params: dict | None = None, req_id: int = 1) -> dict:
    resp = mcp_server.handle_message({"jsonrpc": "2.0", "id": req_id, "method": method, "params": params or {}})
    assert resp is not None
    assert "error" not in resp, resp
    return resp["result"]


def test_mcp_protocol_and_33_tools(tmp_path: Path):
    init = _rpc("initialize", {"protocolVersion": "2024-11-05"})
    assert init["serverInfo"]["name"] == "mathagent-modeling"
    assert _rpc("ping") == {}

    tools = _rpc("tools/list")["tools"]
    names = [t["name"] for t in tools]
    assert len(tools) == 33
    for expected in (
        "init_workspace", "run_python_script", "compile_paper", "export_docx",
        "search_figure_recipes", "get_figure_recipe", "vision_check_figure",
        "run_quality_gate", "report_progress", "start_live_preview",
        "search_cns_references", "get_cns_palette", "export_figure_pptx", "select_ab_figure",
        "plan_figure_pack", "prepare_3d_grid_overlay", "build_3d_mechanism_overlay",
        "get_credential_guide", "check_change_impact", "manage_optional_figures",
        "recommend_modeling_methods", "probe_modeling_risks", "record_modeling_decision",
        "manage_experiments", "verify_claim_trace",
    ):
        assert expected in names

    # vision_check_figure must NOT require `files`
    vis_schema = next(t["inputSchema"] for t in tools if t["name"] == "vision_check_figure")
    assert vis_schema["required"] == ["workspace"]

    # Resources listing & read
    resources = _rpc("resources/list")["resources"]
    assert len(resources) > 0
    r0 = _rpc("resources/read", {"uri": resources[0]["uri"]})
    assert len(r0["contents"][0]["text"]) > 20

    # Tool call: init_workspace -> run_python_script -> path escape block -> vision status without files
    ws = tmp_path / "mcp_ws"
    r_init = _rpc("tools/call", {"name": "init_workspace", "arguments": {"workspace": str(ws), "preset": "cumcm", "title": "MCP测试"}})
    assert r_init["isError"] is False
    assert (ws / ".mh" / "writing_spec.json").is_file()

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

    # report_progress with custom event_type
    r_prog = _rpc("tools/call", {
        "name": "report_progress",
        "arguments": {"workspace": str(ws), "stage": "analysis", "status": "running", "note": "开始拆题", "event_type": "milestone"},
    })
    assert r_prog["isError"] is False


def test_installer_supports_all_targets_and_setup_merges_idempotently(tmp_path: Path):
    for target in ("claude", "codex", "dsh", "antigravity", "cursor", "generic"):
        cfg = installer.generate_mcp_config(target)
        assert cfg["target"] == target
        serialized = json.dumps(cfg)
        assert "mcp_entry.py" in serialized

    # Test JSON merge & remove
    mcp_json = tmp_path / "mcp.json"
    mcp_json.write_text('{"mcpServers": {"other": {"command": "echo"}}}\n', encoding="utf-8")
    entry = installer.build_std_mcp_entry()
    setup_all._merge_json_mcp(mcp_json, entry, remove=False)
    data = json.loads(mcp_json.read_text(encoding="utf-8"))
    assert "other" in data["mcpServers"] and setup_all.MCP_SERVER_NAME in data["mcpServers"]

    setup_all._merge_json_mcp(mcp_json, entry, remove=True)
    data2 = json.loads(mcp_json.read_text(encoding="utf-8"))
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

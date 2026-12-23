"""Check that skills, CLI, MCP, and generated project guides honour the same choices."""

import json
import re
import subprocess

import pytest

from kit_test_support import KIT_ROOT, init_confirmed_workspace, make_confirmed_intake
from mathagent_kit import cli, config, intake, mcp_server, runtime, workspace


def test_all_skill_entries_require_confirmation():
    paths = list((KIT_ROOT / "skills").rglob("SKILL.md"))
    assert len(paths) == 1
    assert paths[0].parent.name == "math-modeling-orchestrator"
    assert len(list(paths[0].parent.glob("modules/*/GUIDE.md"))) == 22
    for path in paths:
        text = path.read_text(encoding="utf-8")
        assert "get_startup_checklist" in text and "confirmed" in text, path
        assert not re.search(r"mma init [^\n`]*--preset|mma preview|start_live_preview|pick-ab|list-optional", text), path


def test_cli_mcp_offer_complete_checklist_without_writes(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    hello = mcp_server.handle_message({"id": 1, "method": "initialize"})
    assert "get_startup_checklist" in hello["result"]["instructions"]
    assert cli.main(["intake"]) == 0
    text = capsys.readouterr().out
    schema = {tool["name"]: tool["inputSchema"]["properties"] for tool in mcp_server.TOOLS}
    keys = set(schema["get_startup_checklist"]["answers"]["properties"])
    assert keys == set(schema["init_workspace"]["intake"]["properties"])
    assert {"use_defaults", "confirmed", "diagram_style", "figure_variants", "template_path"} <= keys
    for full in (True, False):
        blocks, error = mcp_server._call_tool("get_startup_checklist", {"full": full})
        doc = json.loads(blocks[0]["text"])
        assert not error and not doc["ready"]
        questions = {q["key"]: q for q in doc["questions"]}
        assert set(questions) == keys.difference(intake.CONTROL_FIELDS)
        assert all(p in text for p in questions["preset"]["choices"])
        assert all(p in text for p in questions["figure_palette"]["choices"])
        assert all(p in text for p in intake.CNS_PALETTE_SHORTHANDS)
        assert ("qa_prompt_markdown" in doc) == full
    assert not list(tmp_path.iterdir())


def test_requested_pptx_and_export_flag_agree():
    answers = make_confirmed_intake(data_source="none", extra={"deliverables": ["paper", "slides_pptx"]})
    doc = intake.describe_intake(answers)
    assert doc["ready"] and doc["answers"]["editable_pptx"] is True
    assert not intake.describe_intake({**answers, "editable_pptx": False})["ready"]


def test_final_pdf_check_ignores_drafts(tmp_path):
    script = KIT_ROOT / "vendor/shared-scripts/figure_pdf_quality_check.py"
    folder = tmp_path / "figures" / "_variants" / "fig_q1"
    folder.mkdir(parents=True)
    (folder / "1.pdf").write_bytes(b"unused draft")
    result = runtime.run_python_script(script, ["figures"], cwd=tmp_path, capture=True)
    assert result.returncode == 0, result.stdout


def test_offline_services_stay_off_with_credentials(tmp_path, monkeypatch):
    ws = tmp_path / "project"
    init_confirmed_workspace(ws, copy_utils=False, extra_intake={
        "diagram_style": "indigo", "literature_mode": "offline_provided",
        "vision_qc_mode": "deterministic_only", "flow_per_problem": True,
    })
    for name in ("AGENTS.md", "CLAUDE.md"):
        text = (ws / name).read_text(encoding="utf-8")
        assert "MH_DIAGRAM_STYLE=1" in text and "MH_FLOW_PER_PROBLEM=1" in text
        assert "MH_SKIP_DIAGRAM_VISION=1" in text and "MH_DATA_FIG_VISION=1" not in text
    secrets = {k: "local-test-only" for k in (
        "AMINER_API_KEY", "GPT_IMAGE_API_KEY", "EDITOR_AI_API_KEY", "OPENAI_API_KEY",
    )}
    for key, value in secrets.items():
        monkeypatch.setenv(key, value)
    monkeypatch.setattr(config, "load_config", lambda: {})
    assert not secrets.keys() & config.build_tool_env(workspace=ws / "code", extra=secrets).keys()
    before = set(ws.rglob("*"))

    def unexpected(*args, **kwargs):
        pytest.fail("Blocked external service launched a subprocess")

    monkeypatch.setattr(subprocess, "Popen", unexpected)
    monkeypatch.setattr(subprocess, "run", unexpected)
    for args in (
        ["review", "start", "--prompt", "test"], ["review", "run", "--prompt", "test"],
        ["scholar", "bibtex", "topic"], ["arxiv", "search", "topic"],
        ["vision", "check", "data", "a.png"],
        ["figure", "gen-image", "--prompt", "test", "--output", "a.png"],
        ["figure", "gen-image", "--auto-refine", "--prompt", "test", "--output", "a.png"],
    ):
        assert cli.main([*args, "--workspace", str(ws)]) != 0
    for tool, args in (
        ("search_literature", {"query": "topic"}),
        ("vision_check_figure", {"mode": "data", "files": ["a.png"]}),
        ("review_start", {"prompt": "test"}),
    ):
        blocks, error = mcp_server._call_tool(tool, {"workspace": str(ws), **args})
        assert error and not json.loads(blocks[0]["text"])["ok"]
    assert runtime.run_python_args(["_utils/scholar_fetch.py", "search", "topic"], cwd=ws) != 0
    assert set(ws.rglob("*")) == before


def test_external_vision_does_not_enable_other_services(tmp_path, monkeypatch):
    ws = tmp_path / "project"
    init_confirmed_workspace(ws, copy_utils=False, extra_intake={"vision_qc_mode": "external_if_configured"})
    monkeypatch.setenv("EDITOR_AI_API_KEY", "test-only")
    monkeypatch.setenv("OPENAI_API_KEY", "unrelated")
    monkeypatch.setenv("AMINER_API_KEY", "unrelated")
    env = config.build_tool_env(workspace=ws, cfg={})
    assert env["EDITOR_AI_API_KEY"] == "test-only"
    assert "OPENAI_API_KEY" not in env and "AMINER_API_KEY" not in env
    text = (ws / "AGENTS.md").read_text(encoding="utf-8")
    assert "MH_DATA_FIG_VISION=1" in text and "MH_SKIP_DIAGRAM_VISION=1" not in text


def test_conditional_templates_and_stats_questions(tmp_path):
    answers = make_confirmed_intake(data_source="none", extra={"template_mode": "custom_latex"})
    ws = tmp_path / "project"
    assert "template_path" in intake.describe_intake(answers)["missing"]
    assert not workspace.init_workspace(ws, intake=answers)["ok"]
    assert not ws.exists()
    source = tmp_path / "竞赛模板.tex"
    source.write_text(r"\documentclass{article}", encoding="utf-8")
    answers["template_path"] = str(source)
    assert not intake.describe_intake(dict(answers, preset="cumcm-docx"))["ok"]
    assert not intake.describe_intake(dict(answers, template_mode="custom_docx", preset="cumcm-docx"))["ok"]
    assert not intake.describe_intake(dict(answers, template_mode="preset"))["ok"]
    assert workspace.init_workspace(ws, intake=answers, copy_utils=False)["ok"]
    assert not (ws / "paper/main.tex").exists()
    assert str(source) in (ws / "CLAUDE.md").read_text(encoding="utf-8")
    assert not workspace.init_workspace(ws, intake=dict(answers, title="change"), allow_reinit="false")["ok"]
    stats = {"stats_en_abstract", "stats_data_fallback"}
    assert stats <= set(intake.describe_intake({"preset": "stats"})["missing"])
    assert stats.isdisjoint(intake.describe_intake({"preset": "cumcm"})["missing"])
    assert not intake.describe_intake(dict(answers, stats_en_abstract=True))["ok"]
    stats_ws = tmp_path / "stats"
    init_confirmed_workspace(stats_ws, preset="stats-docx", copy_utils=False,
                             extra_intake={"stats_en_abstract": True})
    guide = (stats_ws / "CLAUDE.md").read_text(encoding="utf-8")
    assert "MH_STATS_EN_ABSTRACT=1" in guide and "stats_data_fallback=provided_only" in guide

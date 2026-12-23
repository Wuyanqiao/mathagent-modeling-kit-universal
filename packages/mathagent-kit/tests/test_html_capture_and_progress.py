"""Offline HTML to vector PDF capture, local progress reports, and workspace guides."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

TESTS_DIR = Path(__file__).resolve().parent
KIT_ROOT = TESTS_DIR.parent
for _p in (str(KIT_ROOT / "src"), str(TESTS_DIR)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from kit_test_support import init_confirmed_workspace, rpc_call  # noqa: E402
from mathagent_kit import cli, paths, progress, runtime  # noqa: E402


def test_screenshot_capture_playwright_pdf_with_math_and_geom(tmp_path: Path):
    sc = paths.VENDOR_TOOLS_DIR / "screenshot_capture.py"
    hchk = paths.SKILLS_DIR / "pack-modeling-core" / "math-modeling-orchestrator" / "modules" / "paper-figure-html" / "tools" / "html_pdf_check.py"

    # --check must pass via Playwright/Chromium
    p_chk = runtime.run_python_script(sc, ["--check"], capture=True, timeout=30)
    assert p_chk.returncode == 0, p_chk.stdout + p_chk.stderr

    # Render custom HTML diagram containing LaTeX math into 1-page vector PDF
    html_file = tmp_path / "fig_math_flow.html"
    pdf_file = tmp_path / "fig_math_flow.pdf"
    html_file.write_text(
        """<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8"/><style>
body { margin: 0; font-family: "Microsoft YaHei", sans-serif; background: #fff; }
.fig { width: 640px; padding: 20px; display: flex; gap: 18px; align-items: center; background: #fff; }
.box { flex: 1; border: 1.5px solid #1e3a5f; border-radius: 8px; padding: 14px; background: #f8fafc; color: #111; font-size: 14px; }
</style></head><body>
<div class="fig">
  <div class="box" data-mh-node="1">步骤一：建立约束 \\(A x \\le b\\)</div>
  <div class="box" data-mh-node="2">步骤二：目标函数 \\(\\min c^T x\\)</div>
</div></body></html>""",
        encoding="utf-8",
    )

    p_geom = runtime.run_python_script(sc, ["--geom-check", str(html_file), "--render-math"], capture=True, timeout=60)
    assert p_geom.returncode == 0, p_geom.stdout + p_geom.stderr

    p_pdf = runtime.run_python_script(
        sc,
        ["--file", str(html_file), "--out", str(pdf_file), "--format", "pdf", "--render-math"],
        capture=True,
        timeout=60,
    )
    assert p_pdf.returncode == 0, p_pdf.stdout + p_pdf.stderr
    assert pdf_file.is_file() and pdf_file.stat().st_size > 1000

    p_verify = runtime.run_python_script(hchk, [str(pdf_file)], capture=True, timeout=30)
    assert p_verify.returncode == 0, p_verify.stdout + p_verify.stderr


def test_offline_temml_local_progress_report_guide_and_no_server(tmp_path: Path, capsys):
    # Offline Temml asset remains bundled for local HTML/DOCX math rendering
    temml_js = paths.DOCX_ENGINE_DIR / "node_modules" / "temml" / "dist" / "temml.min.js"
    assert temml_js.is_file() and temml_js.stat().st_size > 50_000

    ws = tmp_path / "local_prog_ws"
    init_confirmed_workspace(ws, preset="cumcm-docx", title="本地进度与无服务端测试", copy_utils=False)
    (ws / "MODELING_REPORT.md").write_text(
        "# 建模报告\n\n行内公式 $x^2 + y^2 = 1$。\n\n$$\n\\min f(x) = \\sum_{i=1}^n x_i^2\n$$\n",
        encoding="utf-8",
    )

    # Local guides and progress report must be written cleanly with no HTTP server/port instructions
    for guide_name in ("AGENTS.md", "CLAUDE.md", "PROGRESS.md"):
        assert (ws / guide_name).is_file(), f"Missing generated guide: {guide_name}"
    agents_txt = (ws / "AGENTS.md").read_text(encoding="utf-8")
    assert "mma preview" not in agents_txt
    assert "start_live_preview" not in agents_txt
    assert "127.0.0.1:" not in agents_txt

    # Progress updates and CLI status work fully offline without spawning any server
    snap = progress.update_progress(ws, "modeling", "passed", note="完成主模型推导")
    assert snap["spec"]["preset"] == "cumcm-docx"
    assert snap["overall_percent"] > 0
    assert not (ws / ".mh" / "preview_server.json").exists()

    assert cli.main(["status", str(ws), "--json"]) == 0
    status_json = json.loads(capsys.readouterr().out)
    assert status_json["spec"]["preset"] == "cumcm-docx"
    assert any(d["rel_path"] == "MODELING_REPORT.md" for d in status_json["deliverables"])

    progress_md = (ws / "PROGRESS.md").read_text(encoding="utf-8")
    assert "完成主模型推导" in progress_md
    assert "MODELING_REPORT.md" in progress_md
    assert "127.0.0.1:" not in progress_md

    # Verify no HTTP server/port MCP tool or CLI subcommand remains
    tools = rpc_call("tools/list")["tools"]
    tool_names = {t["name"] for t in tools}
    assert "start_live_preview" not in tool_names
    init_props = next(t["inputSchema"]["properties"] for t in tools if t["name"] == "init_workspace")
    for obsolete_prop in ("preview_port", "start_preview", "preview_mode"):
        assert obsolete_prop not in init_props

    with pytest.raises(SystemExit):
        cli.build_parser().parse_args(["preview", "."])
    capsys.readouterr()

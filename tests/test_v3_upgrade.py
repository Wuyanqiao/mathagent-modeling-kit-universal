"""Comprehensive end-to-end V3 upgrade regression tests covering all 9 user requirements:

1. Full-chain change-impact ripple audit & cross-artifact consistency (broken refs, orphan core figs, Abstract-vs-Body sync)
2. Unified optional credential book (~/.mathagent/config.toml) with strict role isolation & zero-block graceful skip
3. Complete 100% `ma` -> `mma` migration (old launchers removed, zero stale `ma` CLI leftovers)
4. Enriched 23 competition presets with 2025-2026 official rules & hard compliance gate
5. Minimalist dual-theme deliverables gallery (light/dark themes, /api/download, /api/download-bundle ZIP, silent fixed port)
6. 3-protocol image generation engine (`openai-images`, `gemini`, `openai-chat`, `auto`) + guardrails & offline QC
7. Elastic optional figure pool (`n <= m <= n+5`) under `figures/_optional/` + adoption/rejection API & budget gate
8. Hardened Tier-A quality gates (honesty_code_check, claim_code_check --strict, change_impact_audit, contest compliance)
9. User-selectable cross-host subagent mode (`off | auto | parallel`) & silent preview port propagation
"""

from __future__ import annotations

import io
import json
import os
import re
import subprocess
import sys
import threading
import urllib.request
import zipfile
from http.server import ThreadingHTTPServer
from pathlib import Path

import pytest

KIT_ROOT = Path(__file__).resolve().parents[1]
if str(KIT_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(KIT_ROOT / "src"))
if str(KIT_ROOT / "vendor" / "shared-scripts") not in sys.path:
    sys.path.insert(0, str(KIT_ROOT / "vendor" / "shared-scripts"))
if str(KIT_ROOT / "vendor" / "tools") not in sys.path:
    sys.path.insert(0, str(KIT_ROOT / "vendor" / "tools"))

import change_impact_audit  # noqa: E402
import contest_preset_compliance_check  # noqa: E402
import figure_optional_pool_check  # noqa: E402
import gpt_image  # noqa: E402
from mathagent_kit import config, dashboard, gates, mcp_server, optional_figures, paths, workspace  # noqa: E402


def _make_png(dest: Path, width: int = 800, height: int = 500, *, blank: bool = False) -> None:
    from PIL import Image, ImageDraw
    dest.parent.mkdir(parents=True, exist_ok=True)
    im = Image.new("RGB", (width, height), (255, 255, 255))
    if not blank:
        draw = ImageDraw.Draw(im)
        draw.rectangle([40, 40, width - 40, height - 40], fill=(240, 246, 252), outline=(37, 99, 235), width=6)
        draw.line([80, height - 80, width - 80, 90], fill=(220, 38, 38), width=5)
    im.save(dest)


def _make_pdf(dest: Path, page_texts: list[str]) -> None:
    import fitz
    dest.parent.mkdir(parents=True, exist_ok=True)
    doc = fitz.open()
    for txt in page_texts:
        page = doc.new_page(width=595, height=842)
        rect = fitz.Rect(36, 36, 559, 806)
        if len(txt) > 500:
            page.insert_textbox(rect, txt, fontsize=6.5)
        else:
            try:
                page.insert_text((50, 72), txt, fontname="china-s", fontsize=11)
            except Exception:
                page.insert_text((50, 72), txt, fontsize=11)
    doc.save(str(dest))
    doc.close()


def _rpc(method: str, params: dict | None = None) -> dict:
    resp = mcp_server.handle_message({"jsonrpc": "2.0", "id": 1, "method": method, "params": params or {}})
    assert resp is not None and "error" not in resp, resp
    return resp["result"]


# ---------------------------------------------------------------------------
# 1. Complete `ma` -> `mma` rename verification
# ---------------------------------------------------------------------------


def test_complete_mma_migration_and_zero_old_ma_launchers():
    assert not (KIT_ROOT / "ma.cmd").exists()
    assert not (KIT_ROOT / "ma.sh").exists()
    assert not (KIT_ROOT / "bin" / "ma_entry.py").exists()
    assert (KIT_ROOT / "mma.cmd").is_file()
    assert (KIT_ROOT / "mma.sh").is_file()
    assert (KIT_ROOT / "bin" / "mma_entry.py").is_file()

    # Check pyproject entry points
    pyproj = (KIT_ROOT / "pyproject.toml").read_text(encoding="utf-8")
    assert 'mma = "mathagent_kit.cli:main"' in pyproj
    assert re.search(r"(?m)^\s*ma\s*=", pyproj) is None

    # Static sweep across kit source/skills/docs/tests (pruning runtime/assets)
    skip_dirs = {"runtime", ".git", "__pycache__", ".pytest_cache", "assets", "docx-cn-engine", "node_modules"}
    stale_re = re.compile(
        r"(?:`ma (?:init|doctor|gate|python|preview|progress|status|recipe|figure|cns|ref|scholar|arxiv|docx|compile|vision|review|script|setup|install-skills|mcp-config|presets|runtime)\b"
        r"|\bma\.cmd\b|\bma\.sh\b|\bma_entry\.py\b)"
    )
    hits: list[str] = []
    for root, dirs, files in os.walk(KIT_ROOT):
        dirs[:] = [d for d in dirs if d not in skip_dirs]
        for fn in files:
            p = Path(root) / fn
            if p.name == "test_v3_upgrade.py":
                continue
            if p.suffix.lower() not in {".py", ".md", ".cmd", ".sh", ".toml", ".json", ".txt"}:
                continue
            txt = p.read_text(encoding="utf-8", errors="ignore")
            if stale_re.search(txt):
                hits.append(p.relative_to(KIT_ROOT).as_posix())
    assert hits == [], f"Stale `ma` references found in: {hits}"

    # Real invocation of mma entry
    proc = subprocess.run(
        [sys.executable, str(KIT_ROOT / "bin" / "mma_entry.py"), "--version"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=30,
    )
    assert proc.returncode == 0
    assert "mathagent-modeling-kit" in proc.stdout


# ---------------------------------------------------------------------------
# 2. Optional Credential Book: strict isolation + zero-block graceful skip
# ---------------------------------------------------------------------------


def test_credential_book_isolation_and_zero_block_skip(tmp_path: Path, monkeypatch):
    cfg_p = tmp_path / "config.toml"
    monkeypatch.setattr(paths, "USER_CONFIG_FILE", cfg_p)
    for k in (
        "OPENAI_API_KEY", "OPENAI_BASE_URL", "REVIEWER_MODEL_ID",
        "EDITOR_AI_API_KEY", "EDITOR_AI_BASE_URL", "EDITOR_AI_MODEL_ID",
        "GPT_IMAGE_API_KEY", "GPT_IMAGE_BASE_URL", "GPT_IMAGE_MODEL_ID", "GPT_IMAGE_PROTOCOL",
        "AMINER_API_KEY",
    ):
        monkeypatch.delenv(k, raising=False)

    # Configure ONLY [reviewer] -> must NOT leak into [image] or [vision]
    cfg_p.write_text(
        '[reviewer]\nenabled = true\nbase_url = "https://rev.example/v1"\napi_key = "sk-rev-secret-9999"\nmodel = "rev-model"\n',
        encoding="utf-8",
    )
    env = config.build_tool_env()
    assert env.get("OPENAI_API_KEY") == "sk-rev-secret-9999"
    assert "GPT_IMAGE_API_KEY" not in env
    assert "EDITOR_AI_API_KEY" not in env

    # Save [image] via save_credential_section & verify protocol propagation
    r_set = config.save_credential_section(
        "image",
        {
            "enabled": True,
            "protocol": "gemini",
            "base_url": "https://generativelanguage.googleapis.com/v1beta",
            "api_key": "AIza-test-image-key-1234",
            "model": "gemini-2.5-flash-image",
            "max_attempts_per_figure": 2,
            "max_figures_per_project": 4,
        },
    )
    assert r_set["ok"] is True
    env2 = config.build_tool_env()
    assert env2["GPT_IMAGE_API_KEY"] == "AIza-test-image-key-1234"
    assert env2["GPT_IMAGE_PROTOCOL"] == "gemini"
    assert env2["GPT_IMAGE_MAX_ATTEMPTS"] == "2"

    # Disable [image] -> completely skipped with zero leak
    r_dis = config.save_credential_section("image", {"enabled": False})
    assert r_dis["ok"] is True
    env3 = config.build_tool_env()
    assert "GPT_IMAGE_API_KEY" not in env3

    # MCP get_credential_guide returns all 4 sections with offline fallback notes
    res = _rpc("tools/call", {"name": "get_credential_guide", "arguments": {}})
    assert res["isError"] is False
    cat = json.loads(res["content"][0]["text"])
    secs = [c["section"] for c in cat["credentials"]]
    assert secs == ["image", "vision", "reviewer", "scholar"]
    assert all(c["fallback_when_skipped"] for c in cat["credentials"])


# ---------------------------------------------------------------------------
# 3. 3-Protocol Image Engine: protocol routing, guardrails, offline QC
# ---------------------------------------------------------------------------


def test_three_protocol_image_engine_and_guardrails(tmp_path: Path):
    # Protocol auto-detection (signature: protocol, model, api_base)
    assert gpt_image.resolve_image_protocol("auto", "gemini-2.5-flash-image", "https://generativelanguage.googleapis.com/v1beta") == "gemini"
    assert gpt_image.resolve_image_protocol("auto", "gemini-3-pro-image-preview", "https://proxy.example/v1") == "openai-chat"
    assert gpt_image.resolve_image_protocol("auto", "gpt-image-1", "https://api.openai.com/v1") == "openai-images"
    assert gpt_image.resolve_image_protocol("gemini", "custom-model", "https://custom.relay/v1") == "gemini"

    # Preflight guardrail blocks AI quantitative data charts (returns list[str] of violation reasons)
    out_p = tmp_path / "fig_bar.png"
    errs = gpt_image.preflight_guardrails("Draw a bar chart and scatter plot with error bars", out_p)
    assert errs and any("定量数据图" in e for e in errs)

    # Clean mechanism schematic passes preflight
    ok_errs = gpt_image.preflight_guardrails("Isometric 3D cross-section cutaway of farmland soil layers, zero text", tmp_path / "base_3d.png")
    assert ok_errs == []

    # Offline image quality validation
    good_png = tmp_path / "good.png"
    _make_png(good_png, 1024, 640, blank=False)
    qc_good = gpt_image.validate_generated_image_quality(good_png)
    assert qc_good["ok"] is True

    blank_png = tmp_path / "blank.png"
    _make_png(blank_png, 1024, 640, blank=True)
    qc_blank = gpt_image.validate_generated_image_quality(blank_png)
    assert qc_blank["ok"] is False

    tiny_png = tmp_path / "tiny.png"
    _make_png(tiny_png, 200, 120, blank=False)
    qc_tiny = gpt_image.validate_generated_image_quality(tiny_png)
    assert qc_tiny["ok"] is False

    # End-to-end local HTTP mock test of all 3 protocols (openai-images, gemini, openai-chat)
    import base64
    from http.server import BaseHTTPRequestHandler

    sample_b64 = base64.b64encode(good_png.read_bytes()).decode("ascii")
    seen_paths: list[str] = []

    class _MockImgHandler(BaseHTTPRequestHandler):
        def log_message(self, fmt, *a):
            return

        def do_POST(self):
            seen_paths.append(self.path)
            n = int(self.headers.get("Content-Length") or 0)
            _ = self.rfile.read(n)
            if "generateContent" in self.path:
                payload = {"candidates": [{"content": {"parts": [{"inlineData": {"mimeType": "image/png", "data": sample_b64}}]}}]}
            elif "chat/completions" in self.path:
                payload = {"choices": [{"message": {"images": [{"image_url": {"url": f"data:image/png;base64,{sample_b64}"}}]}}]}
            else:
                payload = {"data": [{"b64_json": sample_b64}]}
            raw = json.dumps(payload).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

    msrv = ThreadingHTTPServer(("127.0.0.1", 0), _MockImgHandler)
    mport = msrv.server_address[1]
    mt = threading.Thread(target=msrv.serve_forever, daemon=True)
    mt.start()
    try:
        base_v1 = f"http://127.0.0.1:{mport}/v1"
        base_gem = f"http://127.0.0.1:{mport}/v1beta"
        b1 = gpt_image._call_gpt_image_api(base_v1, "sk-test", "clean diagram", model="gpt-image-1")
        b2 = gpt_image._call_gemini_image_api(base_gem, "AIza-test", "clean diagram", model="gemini-2.5-flash-image")
        b3 = gpt_image._call_openai_chat_image_api(base_v1, "sk-test", "clean diagram", model="gemini-3-pro-image-preview")
        assert b1[:8] == b"\x89PNG\r\n\x1a\n"
        assert b2[:8] == b"\x89PNG\r\n\x1a\n"
        assert b3[:8] == b"\x89PNG\r\n\x1a\n"
        assert any("/images/generations" in p for p in seen_paths)
        assert any(":generateContent" in p for p in seen_paths)
        assert any("/chat/completions" in p for p in seen_paths)
    finally:
        msrv.shutdown()
        msrv.server_close()
        mt.join(timeout=2)


# ---------------------------------------------------------------------------
# 4. 23 Official Presets & 2025-2026 Contest Compliance Gate
# ---------------------------------------------------------------------------


def test_23_official_presets_and_compliance_gate(tmp_path: Path):
    all_p = workspace.get_all_presets_with_rules()
    assert len(all_p) == 23
    for pid, spec in all_p.items():
        rules = spec.get("official_rules")
        assert isinstance(rules, dict) and rules.get("checked_year"), f"Missing official rules for {pid}"

    # MCM: 25 body pages + 2 trailing 'Report on Use of AI' pages = 27 total -> PASS (exempt!)
    ws_mcm = tmp_path / "mcm_ok"
    workspace.init_workspace(ws_mcm, preset="mcm", copy_utils=False)
    mcm_pages = [f"Summary Sheet Page {i}" if i == 1 else f"Section body page {i}" for i in range(1, 26)]
    mcm_pages += ["Report on Use of AI\nTool 1: Python", "Report on Use of AI continued"]
    _make_pdf(ws_mcm / "paper" / "main.pdf", mcm_pages)
    res_mcm_ok = contest_preset_compliance_check.check_compliance(ws_mcm)
    assert res_mcm_ok["status"] == "pass", res_mcm_ok
    assert res_mcm_ok["metrics"]["counted_total_pages"] == 25

    # MCM: 26 body pages + AI report -> FAIL (> 25 pages)
    _make_pdf(ws_mcm / "paper" / "main.pdf", [f"Page {i}" for i in range(1, 27)] + ["Report on Use of AI"])
    res_mcm_fail = contest_preset_compliance_check.check_compliance(ws_mcm)
    assert res_mcm_fail["status"] == "fail"

    # CUMCM: electronic PDF page 1 contains Commitment Sheet -> FAIL
    ws_cumcm = tmp_path / "cumcm_cover"
    workspace.init_workspace(ws_cumcm, preset="cumcm", copy_utils=False)
    _make_pdf(ws_cumcm / "paper" / "main.pdf", ["承诺书\n赛区评阅编号", "正文内容"])
    res_cumcm = contest_preset_compliance_check.check_compliance(ws_cumcm)
    assert res_cumcm["status"] == "fail"
    assert any("承诺书" in x for x in res_cumcm["issues"])

    # Huawei Cup: missing mandatory AI usage disclosure -> FAIL
    ws_hw = tmp_path / "huawei_ai"
    workspace.init_workspace(ws_hw, preset="huawei", copy_utils=False)
    _make_pdf(ws_hw / "paper" / "main.pdf", ["摘要内容", "一、问题分析与模型求解"])
    res_hw = contest_preset_compliance_check.check_compliance(ws_hw)
    assert res_hw["status"] == "fail"
    assert any("AI" in x for x in res_hw["issues"])

    # Stats Modeling: > 16,000 characters -> FAIL
    ws_st = tmp_path / "stats_len"
    workspace.init_workspace(ws_st, preset="stats", copy_utils=False)
    block = ("Statistical modeling empirical analysis word count test. " * 60)
    _make_pdf(ws_st / "paper" / "main.pdf", [block for _ in range(6)])
    res_st = contest_preset_compliance_check.check_compliance(ws_st)
    assert res_st["status"] == "fail", res_st
    assert any("16000" in x for x in res_st["issues"])

    # Anonymity leak detection -> FAIL
    ws_anon = tmp_path / "anon_leak"
    workspace.init_workspace(ws_anon, preset="cumcm", copy_utils=False)
    _make_pdf(ws_anon / "paper" / "main.pdf", ["摘要：本模型来自清华大学建模队", "一、问题重述"])
    res_anon = contest_preset_compliance_check.check_compliance(ws_anon)
    assert res_anon["status"] == "fail"
    assert any("匿名" in x for x in res_anon["issues"])


# ---------------------------------------------------------------------------
# 5. Full-Chain Change-Impact Audit & Consistency Hard Gate
# ---------------------------------------------------------------------------


def test_change_impact_ripple_and_hard_consistency(tmp_path: Path):
    ws = tmp_path / "impact_ws"
    workspace.init_workspace(ws, preset="cumcm-docx", copy_utils=False)
    _make_png(ws / "figures" / "fig_main.png")
    (ws / "code" / "problem1.py").write_text("x = 94.25\n", encoding="utf-8")
    (ws / "paper" / "main.md").write_text(
        "# 测试标题\n\n## 摘要\n\n本模型预测准确率达到 94.25%，显著优于基线。\n\n"
        "## 一、结果分析\n\n" + ("详细建模推导与算例分析说明。" * 18) + "\n\n"
        "实验结果显示最终准确率为 94.25%，如图 1 所示。\n\n![图 1](../figures/fig_main.png)\n",
        encoding="utf-8",
    )

    # Clean snapshot + consistency PASS
    snap = change_impact_audit.take_snapshot(ws)
    assert snap["ok"] is True
    c_ok = change_impact_audit.check_consistency(ws)
    assert c_ok["status"] == "pass", c_ok

    # Edit code/problem1.py -> impact analysis detects code change & lists results/figures/paper ripple
    (ws / "code" / "problem1.py").write_text("x = 97.80\n", encoding="utf-8")
    imp = change_impact_audit.analyze_impact(ws)
    assert "code/problem1.py" in imp["changed_files"]
    layers = [s["layer"] for s in imp["impact_checklist"]]
    assert "code" in layers and "paper" in layers

    # Edit body number from 94.25% -> 97.80% WITHOUT updating Abstract + add orphan core figure + broken ref
    _make_png(ws / "figures" / "fig_orphan.png")
    (ws / "paper" / "main.md").write_text(
        "# 测试标题\n\n## 摘要\n\n本模型预测准确率达到 94.25%，显著优于基线。\n\n"
        "## 一、结果分析\n\n" + ("详细建模推导与算例分析说明。" * 18) + "\n\n"
        "最新算例准确率为 97.80%。\n\n![图 1](../figures/fig_main.png)\n![图 2](../figures/fig_missing.png)\n",
        encoding="utf-8",
    )
    c_bad = change_impact_audit.check_consistency(ws)
    assert c_bad["status"] == "fail"
    assert "fig_orphan" in c_bad["orphan_figures"]
    assert any("fig_missing.png" in r for r in c_bad["broken_refs"])
    assert any("94.25%" in iss for iss in c_bad["issues"])

    # Writing gate must HARD FAIL on change_impact_audit
    wg = gates.run_gate("writing", ws)
    assert wg["passed"] is False
    ia_chk = next(c for c in wg["checks"] if c["name"] == "change_impact_audit")
    assert ia_chk["status"] == "fail"


# ---------------------------------------------------------------------------
# 6. Elastic Optional Figure Pool (n <= m <= n+5)
# ---------------------------------------------------------------------------


def test_elastic_optional_figure_pool_and_budget_gate(tmp_path: Path):
    ws = tmp_path / "opt_ws"
    workspace.init_workspace(ws, preset="cumcm", copy_utils=False)
    (ws / "PROBLEM_ANALYSIS.md").write_text(
        "# 赛题分析\n<!-- BEGIN FIGURE_MANIFEST -->\n**数据图**\n- fig_q1_result\n<!-- END FIGURE_MANIFEST -->\n",
        encoding="utf-8",
    )
    _make_png(ws / "figures" / "fig_q1_result.png")

    # Register & add 5 optional figures (max allowed)
    for i in range(1, 6):
        name = f"fig_opt_{i}"
        _make_png(ws / "figures" / "_optional" / f"{name}.png")
        r = optional_figures.register_optional_figure(ws, name, title=f"备选图 {i}", reason="补充视角", suggested_section="第 4 节")
        assert r["ok"] is True

    # 6th optional registration must fail
    r6 = optional_figures.register_optional_figure(ws, "fig_opt_6", title="越界备选图")
    assert r6["ok"] is False

    # Budget gate passes for n=1, m=6 (n <= m <= n+5)
    ev_ok = figure_optional_pool_check.evaluate(ws)
    assert ev_ok["status"] == "pass"
    assert ev_ok["planned_core_n"] == 1 and ev_ok["total_m"] == 6

    # Adding an unregistered 6th file on disk causes budget gate HARD FAIL (m > n+5)
    _make_png(ws / "figures" / "_optional" / "fig_opt_overflow.png")
    ev_over = figure_optional_pool_check.evaluate(ws)
    assert ev_over["status"] == "fail"
    (ws / "figures" / "_optional" / "fig_opt_overflow.png").unlink()

    # Adopt fig_opt_1 -> promoted to figures/fig_opt_1.png with LaTeX & Markdown snippets
    ad = optional_figures.adopt_optional_figure(ws, "fig_opt_1")
    assert ad["ok"] is True
    assert (ws / "figures" / "fig_opt_1.png").is_file()
    assert "fig_opt_1.png" in ad["markdown_snippet"]

    # Reject withdraws promoted copy cleanly
    rj = optional_figures.reject_optional_figure(ws, "fig_opt_1")
    assert rj["ok"] is True
    assert not (ws / "figures" / "fig_opt_1.png").exists()


# ---------------------------------------------------------------------------
# 7. Minimalist Dual-Theme Preview Gallery, Downloads, Bundle & Silent Port
# ---------------------------------------------------------------------------


def test_minimalist_dashboard_themes_downloads_optional_and_silent_port(tmp_path: Path):
    ws = tmp_path / "dash_v3"
    init_res = workspace.init_workspace(
        ws,
        preset="cumcm-docx",
        title="双主题展示台测试",
        preview_port=19876,
        subagent_mode="parallel",
        copy_utils=False,
    )
    assert init_res["spec"]["preview_port"] == 19876
    assert init_res["spec"]["subagent_mode"] == "parallel"
    assert init_res["spec"]["auto_open_preview_on_artifact"] is False
    assert init_res["preview_url"] == "http://127.0.0.1:19876/"

    _make_png(ws / "figures" / "fig_core.png")
    _make_png(ws / "figures" / "_optional" / "fig_bonus_1.png")
    optional_figures.register_optional_figure(ws, "fig_bonus_1", title="补充敏感性曲面", reason="展示全局鲁棒性")
    (ws / "paper" / "main.md").write_text("# 演示论文\n\n内容测试 $x^2+y^2=1$。\n", encoding="utf-8")

    server_ref: dict = {}
    srv = ThreadingHTTPServer(("127.0.0.1", 0), dashboard._make_handler(ws, server_ref))
    server_ref["server"] = srv
    port = srv.server_address[1]
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    try:
        base = f"http://127.0.0.1:{port}"
        # 1. HTML has dual theme support, theme toggle, bundle download, and optional pool UI
        html_txt = urllib.request.urlopen(f"{base}/", timeout=3).read().decode("utf-8")
        assert '[data-theme="dark"]' in html_txt
        assert '[data-theme="light"]' in html_txt
        assert "mma_preview_theme" in html_txt
        assert "/api/download-bundle" in html_txt
        assert "/api/optional-select" in html_txt

        # 2. /api/download serves Content-Disposition: attachment with exact bytes
        with urllib.request.urlopen(f"{base}/api/download?path=paper/main.md", timeout=3) as resp:
            cd = resp.headers.get("Content-Disposition", "")
            assert "attachment" in cd.lower()
            assert "main.md" in cd
            assert "演示论文" in resp.read().decode("utf-8")

        # 3. /api/download-bundle returns valid ZIP containing paper, core figure & optional figure
        with urllib.request.urlopen(f"{base}/api/download-bundle", timeout=5) as resp:
            assert resp.headers.get("Content-Type") == "application/zip"
            zbytes = resp.read()
        with zipfile.ZipFile(io.BytesIO(zbytes), "r") as zf:
            names = set(zf.namelist())
            assert "paper/main.md" in names
            assert "figures/fig_core.png" in names
            assert "figures/_optional/fig_bonus_1.png" in names

        # 4. /api/optional-figures & POST /api/optional-select adopt cleanly
        opt_data = json.loads(urllib.request.urlopen(f"{base}/api/optional-figures", timeout=3).read().decode("utf-8"))
        assert opt_data["count"] == 1
        req = urllib.request.Request(
            f"{base}/api/optional-select",
            data=json.dumps({"name": "fig_bonus_1", "action": "adopt"}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        sel = json.loads(urllib.request.urlopen(req, timeout=3).read().decode("utf-8"))
        assert sel["ok"] is True
        assert (ws / "figures" / "fig_bonus_1.png").is_file()
    finally:
        srv.shutdown()
        srv.server_close()
        t.join(timeout=2)


# ---------------------------------------------------------------------------
# 8. Hardened Tier-A Quality Gates Verification
# ---------------------------------------------------------------------------


def test_tier_a_hardened_gates_block_dishonesty_and_claim_mismatch(tmp_path: Path):
    ws = tmp_path / "hard_gates_ws"
    workspace.init_workspace(ws, preset="cumcm", copy_utils=False)
    _make_png(ws / "figures" / "fig_bar.png")
    (ws / "code" / "gen_fig_bar.py").write_text(
        "import matplotlib.pyplot as plt\nfig, ax = plt.subplots()\nax.bar([1, 2], [90, 95])\nax.set_ylim(85, 100)\n",
        encoding="utf-8",
    )
    fg = gates.run_gate("figures", ws)
    assert fg["passed"] is False
    hchk = next(c for c in fg["checks"] if c["name"] == "honesty_code_check")
    assert hchk["status"] == "fail"

    # Claim MILP in MODELING_REPORT.md while code only runs continuous linprog -> code gate HARD FAILS
    (ws / "MODELING_REPORT.md").write_text("# 建模报告\n本文建立混合整数规划（MILP）模型求解调度问题。\n", encoding="utf-8")
    (ws / "code" / "solve_q1.py").write_text(
        "from scipy.optimize import linprog\nres = linprog([1, 2], A_ub=[[-1, -1]], b_ub=[-1])\n",
        encoding="utf-8",
    )
    cg = gates.run_gate("code", ws)
    assert cg["passed"] is False
    cchk = next(c for c in cg["checks"] if c["name"] == "claim_code_check")
    assert cchk["status"] == "fail"

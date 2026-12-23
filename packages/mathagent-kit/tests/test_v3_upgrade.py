"""Comprehensive end-to-end V3 upgrade regression tests covering core kit contracts:

1. Full-chain change-impact ripple audit & cross-artifact consistency (broken refs, orphan core figs, Abstract-vs-Body sync)
2. Unified optional credential book (~/.mathagent/config.toml) with strict role isolation & zero-block graceful skip
3. Complete 100% `ma` -> `mma` migration (old launchers removed, zero stale `ma` CLI leftovers)
4. Enriched 23 competition presets with 2025-2026 official rules & hard compliance gate
5. Confirmed startup intake & cross-host subagent mode (`off | auto | parallel`) with no HTTP server/port or popups
6. 3-protocol image generation engine (`openai-images`, `gemini`, `openai-chat`, `auto`) + guardrails & offline QC
7. Local on-request multi-type figure variants under `figures/_variants/` (no default unsolicited bonus pool)
8. Hardened Tier-A quality gates (honesty_code_check, claim_code_check --strict, change_impact_audit, contest compliance)
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import sys
import threading
from http.server import ThreadingHTTPServer
from pathlib import Path

import pytest

TESTS_DIR = Path(__file__).resolve().parent
KIT_ROOT = TESTS_DIR.parent
for _p in (
    str(KIT_ROOT / "src"),
    str(KIT_ROOT / "vendor" / "shared-scripts"),
    str(KIT_ROOT / "vendor" / "tools"),
    str(TESTS_DIR),
):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import change_impact_audit  # noqa: E402
import contest_preset_compliance_check  # noqa: E402
import gpt_image  # noqa: E402
from kit_test_support import (  # noqa: E402
    init_confirmed_workspace,
    make_confirmed_intake,
    make_input_dir,
    rpc_call as _rpc,
    write_json,
)
from mathagent_kit import cli, config, figure_variants, gates, intake, paths, workspace  # noqa: E402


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
        r"(?:`ma (?:intake|init|doctor|gate|python|preview|progress|status|recipe|figure|cns|ref|scholar|arxiv|docx|compile|vision|review|script|setup|install-skills|mcp-config|presets|runtime)\b"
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
    init_confirmed_workspace(ws_mcm, preset="mcm", copy_utils=False)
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
    init_confirmed_workspace(ws_cumcm, preset="cumcm", copy_utils=False)
    _make_pdf(ws_cumcm / "paper" / "main.pdf", ["承诺书\n赛区评阅编号", "正文内容"])
    res_cumcm = contest_preset_compliance_check.check_compliance(ws_cumcm)
    assert res_cumcm["status"] == "fail"
    assert any("承诺书" in x for x in res_cumcm["issues"])

    # Huawei Cup: missing mandatory AI usage disclosure -> FAIL
    ws_hw = tmp_path / "huawei_ai"
    init_confirmed_workspace(ws_hw, preset="huawei", copy_utils=False)
    _make_pdf(ws_hw / "paper" / "main.pdf", ["摘要内容", "一、问题分析与模型求解"])
    res_hw = contest_preset_compliance_check.check_compliance(ws_hw)
    assert res_hw["status"] == "fail"
    assert any("AI" in x for x in res_hw["issues"])

    # Stats Modeling: > 16,000 characters -> FAIL
    ws_st = tmp_path / "stats_len"
    init_confirmed_workspace(ws_st, preset="stats", copy_utils=False)
    block = ("Statistical modeling empirical analysis word count test. " * 60)
    _make_pdf(ws_st / "paper" / "main.pdf", [block for _ in range(6)])
    res_st = contest_preset_compliance_check.check_compliance(ws_st)
    assert res_st["status"] == "fail", res_st
    assert any("16000" in x for x in res_st["issues"])

    # Anonymity leak detection -> FAIL
    ws_anon = tmp_path / "anon_leak"
    init_confirmed_workspace(ws_anon, preset="cumcm", copy_utils=False)
    _make_pdf(ws_anon / "paper" / "main.pdf", ["摘要：本模型来自清华大学建模队", "一、问题重述"])
    res_anon = contest_preset_compliance_check.check_compliance(ws_anon)
    assert res_anon["status"] == "fail"
    assert any("匿名" in x for x in res_anon["issues"])


# ---------------------------------------------------------------------------
# 5. Full-Chain Change-Impact Audit & Consistency Hard Gate
# ---------------------------------------------------------------------------


def test_change_impact_ripple_and_hard_consistency(tmp_path: Path):
    ws = tmp_path / "impact_ws"
    init_confirmed_workspace(ws, preset="cumcm-docx", copy_utils=False)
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
# 6. No Unsolicited Bonus Pool & Local On-Request Multi-Type Variants
# ---------------------------------------------------------------------------


def test_no_bonus_pool_and_on_request_multi_type_variants_workflow(tmp_path: Path, capsys):
    # Default confirmed workspace (figure_variants=1) must NOT create _optional/_ab or unsolicited candidates
    ws_default = tmp_path / "default_ws"
    init_confirmed_workspace(ws_default, preset="cumcm", copy_utils=False)
    assert not (ws_default / "figures" / "_optional").exists()
    assert not (ws_default / "figures" / "_ab").exists()
    spec_def = json.loads((ws_default / ".mh" / "writing_spec.json").read_text(encoding="utf-8"))
    assert spec_def["figure_variants"] == 1
    assert spec_def["figure_types"] == ["auto"]
    assert spec_def["variant_targets"] == []
    assert "optional_figure_budget" not in spec_def
    assert figure_variants.list_variants(ws_default)["count"] == 0

    _make_png(ws_default / "figures" / "fig_q1_result.png")
    fg_def = gates.run_gate("figures", ws_default)
    assert "figure_optional_pool" not in {c["name"] for c in fg_def["checks"]}
    assert "ask_user_optional_figures" not in {a["id"] for a in fg_def.get("next_actions", [])}

    # No fixed upper cap on figure_variants when explicitly confirmed with variant_targets
    high_var_intake = make_confirmed_intake(
        tmp_path,
        preset="cumcm",
        title="多图型无上限校验",
        figure_types=["折线图", "热力图", "箱线图", "小提琴图", "雷达图", "桑基图"],
        figure_variants=6,
        variant_targets=["fig_q1_result"],
        confirmed=True,
    )
    desc_high = intake.describe_intake(high_var_intake)
    assert desc_high["ok"] is True and desc_high["ready"] is True
    assert desc_high["answers"]["figure_variants"] == 6

    # Deliberately requested 3 distinct chart types for fig_q1_result
    ws = tmp_path / "variants_3_ws"
    init_confirmed_workspace(
        ws,
        preset="cumcm",
        title="三图型按需对比测试",
        figure_types=["折线图", "热力图", "小提琴图"],
        figure_variants=3,
        variant_targets=["fig_q1_result"],
        copy_utils=False,
    )
    (ws / "PROBLEM_ANALYSIS.md").write_text(
        "# 赛题分析\n<!-- BEGIN FIGURE_MANIFEST -->\n**数据图**\n- fig_q1_result [EXEMPT_TRIPLET] — 主结果\n<!-- END FIGURE_MANIFEST -->\n",
        encoding="utf-8",
    )

    vdir = ws / "figures" / "_variants" / "fig_q1_result"
    _make_png(vdir / "1.png", 640, 400)
    _make_png(vdir / "2.png", 680, 420)
    (vdir / "2.pdf").write_bytes(b"%PDF-1.4\n% variant 2 pdf\n")
    _make_png(vdir / "3.png", 720, 440)
    v3_bytes = (vdir / "3.png").read_bytes()
    write_json(vdir / "meta.json", {"1": {"label": "折线图"}, "2": {"label": "热力图"}, "3": {"label": "小提琴图"}})

    # Before selection, figures gate blocks pending variant selection and surfaces select_figure_variant
    fg_pending = gates.run_gate("figures", ws)
    fv_chk = next(c for c in fg_pending["checks"] if c["name"] == "figure_variants")
    assert fv_chk["status"] == "fail"
    assert "select_figure_variant" in {a["id"] for a in fg_pending["next_actions"]}

    # Pick variant 3 via CLI -> promotes to figures/fig_q1_result.png and satisfies figure_variants gate
    assert cli.main(["figure", "pick-variant", "fig_q1_result", "3", "--workspace", str(ws), "--json"]) == 0
    pick_res = json.loads(capsys.readouterr().out)
    assert pick_res["ok"] is True and pick_res["choice"] == 3 and pick_res["label"] == "小提琴图"
    assert hashlib.sha256((ws / "figures" / "fig_q1_result.png").read_bytes()).hexdigest() == hashlib.sha256(v3_bytes).hexdigest()

    lv_after = figure_variants.list_variants(ws)
    assert lv_after["selected_count"] == 1 and lv_after["pending_count"] == 0
    assert lv_after["groups"][0]["selected"] == 3
    fg_done = gates.run_gate("figures", ws)
    fv_done = next(c for c in fg_done["checks"] if c["name"] == "figure_variants")
    assert fv_done["status"] == "pass"


# ---------------------------------------------------------------------------
# 7. Confirmed Intake, Subagent Mode & Zero Server/Port Propagation
# ---------------------------------------------------------------------------


def test_confirmed_intake_subagent_and_no_server_or_port_propagation(tmp_path: Path, capsys):
    input_dir = make_input_dir(tmp_path, "v3_input")
    payload = make_confirmed_intake(
        preset="cumcm-docx",
        title="确认表单与并行模式传播测试",
        data_source=input_dir,
        problem_scope="1,2",
        figure_style="nature",
        diagram_engine="html",
        run_mode="checkpoint",
        subagent_mode="parallel",
        fast_mode=False,
        figure_types=["帕累托前沿图", "灵敏度龙卷风图"],
        figure_variants=2,
        variant_targets=["fig_q1_pareto"],
        confirmed=True,
    )

    # CLI end-to-end init from confirmed intake JSON
    ws_cli = tmp_path / "v3_cli_ws"
    intake_file = write_json(tmp_path / "v3_confirmed.json", payload)
    assert cli.main(["init", str(ws_cli), "--intake", str(intake_file), "--no-utils", "--json"]) == 0
    cli_res = json.loads(capsys.readouterr().out)
    assert cli_res["ok"] is True

    # MCP end-to-end init from the same confirmed intake object
    ws_mcp = tmp_path / "v3_mcp_ws"
    r_mcp = _rpc("tools/call", {"name": "init_workspace", "arguments": {"workspace": str(ws_mcp), "intake": payload, "copy_utils": False}})
    assert r_mcp["isError"] is False, r_mcp
    mcp_res = json.loads(r_mcp["content"][0]["text"])
    assert mcp_res["ok"] is True

    for ws_dir, init_res in ((ws_cli, cli_res), (ws_mcp, mcp_res)):
        spec = init_res["spec"]
        assert spec["subagent_mode"] == "parallel"
        assert spec["figure_style"] == "nature"
        assert spec["diagram_engine"] == "html"
        assert spec["run_mode"] == "checkpoint"
        assert spec["problem_scope"] == "1,2"
        assert spec["figure_types"] == ["帕累托前沿图", "灵敏度龙卷风图"]
        assert spec["figure_variants"] == 2
        assert spec["variant_targets"] == ["fig_q1_pareto"]
        assert spec["intake"]["confirmed"] is True
        assert (ws_dir / "paper" / "main.md").is_file()
        assert (ws_dir / "PROGRESS.md").is_file()
        assert not (ws_dir / ".mh" / "preview_server.json").exists()
        for removed in ("preview_port", "preview_url", "preview_mode", "auto_open_preview_on_artifact", "optional_figure_budget", "ab_diagram_mode"):
            assert removed not in spec
        assert "preview_url" not in init_res and "preview" not in init_res

    # Verify MCP server exposes zero HTTP preview / bonus-pool / A-B tools, and CLI drops `preview`
    tool_names = {t["name"] for t in _rpc("tools/list")["tools"]}
    assert "start_live_preview" not in tool_names
    assert "manage_optional_figures" not in tool_names
    assert "select_ab_figure" not in tool_names
    with pytest.raises(SystemExit):
        cli.build_parser().parse_args(["preview", "."])
    capsys.readouterr()


# ---------------------------------------------------------------------------
# 8. Hardened Tier-A Quality Gates Verification
# ---------------------------------------------------------------------------


def test_tier_a_hardened_gates_block_dishonesty_and_claim_mismatch(tmp_path: Path):
    ws = tmp_path / "hard_gates_ws"
    init_confirmed_workspace(ws, preset="cumcm", copy_utils=False)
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

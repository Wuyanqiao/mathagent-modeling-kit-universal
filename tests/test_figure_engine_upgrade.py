"""Comprehensive regression tests for Phase 1-3 figure engine upgrades.

Covers:
  - Phase 1: palette_audit (WCAG + CIE L*), publisher_profiles.json, offline CNS gallery
    (3 usages: offline palettes, multi-panel layout playbooks, CC-BY license enforcement + offline fallback)
  - Phase 2: plot_utils advanced ornaments (zoom inset, direct line labels, outlined text,
    contour dropshadow, dedicated legend axis), SCI journal widths, honesty_code_check & figures gate
  - Phase 3: Playwright HTML-DOM -> native editable PPTX (with 3x transparent complex formula PNG default),
    local on-request multi-type figure variants (Python + CLI + MCP), and bounded AI schematic scored-retry loop.
"""

from __future__ import annotations

import hashlib
import json
import sys
import time
from pathlib import Path
from unittest import mock

import pytest

TESTS_DIR = Path(__file__).resolve().parent
KIT_ROOT = TESTS_DIR.parent
for _p in (str(KIT_ROOT / "src"), str(KIT_ROOT / "vendor" / "shared-scripts"), str(TESTS_DIR)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import honesty_code_check  # noqa: E402
import palette_audit  # noqa: E402
from kit_test_support import init_confirmed_workspace, rpc_call, write_json  # noqa: E402
from mathagent_kit import ai_refine, assets, cli, figure_variants, gates, paths, pptx_export  # noqa: E402


# ---------------------------------------------------------------------------
# Phase 1: Palette audit, publisher profiles & CNS gallery (3 usages)
# ---------------------------------------------------------------------------


def test_palette_audit_wcag_and_grayscale():
    assert palette_audit.contrast_ratio((0, 0, 0), (255, 255, 255)) == pytest.approx(21.0, rel=1e-3)

    bad = palette_audit.audit_palette(["#EAEAEA", "#E5E5E5"], role="graphical", grayscale_min_delta=10.0)
    assert bad["contrast_screen"]["review_count"] == 2
    assert bad["grayscale_screen"]["review_count"] == 1

    cleaned = palette_audit.clean_palette_colors(
        ["#F4F4F4", "#CCCCCC", "#0F4D92", "#C84B31", "#2E8B57", "#888888"],
        min_contrast=3.0,
    )
    assert len(cleaned["primary"]) >= 3
    assert cleaned["all_contrast_ok"] is True


def test_cns_offline_palettes_and_playbooks_latency():
    pal_res = assets.list_cns_palettes()
    assert pal_res["ok"] is True
    assert pal_res["count"] >= 15
    for p in pal_res["palettes"]:
        assert p["audit"]["contrast_review_count"] == 0

    # Shorthand resolution
    p_env = assets.get_cns_palette("cns:energy-env")
    assert p_env["ok"] is True
    assert len(p_env["palette"]["colors"]) >= 4

    # Warm offline search across 13,048 items must be fast and accurate
    _ = assets.search_cns_references("climate", limit=3)
    t0 = time.perf_counter()
    res = assets.search_cns_references(
        "能源 空间演化",
        section="results",
        panels=3,
        cc_by_only=True,
        limit=5,
    )
    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    assert res["ok"] is True
    assert res["returned"] > 0
    assert elapsed_ms < 250.0, f"Offline CNS search too slow: {elapsed_ms:.1f}ms"
    for it in res["items"]:
        assert it["section"] == "results"
        assert it["panel_count"] >= 3
        assert it["cc_by_safe"] is True
        assert it["recommended_palette"]

    # Curated layout notes lookup
    cur = assets.search_cns_references("", curated_only=True, limit=10)
    assert cur["returned"] >= 8
    assert all(it["layout_notes"] for it in cur["items"])


def test_cns_license_enforcement_and_offline_fallback(tmp_path: Path):
    ws = tmp_path / "cns_ws"
    ws.mkdir()

    # Find a non-CC-BY entry in cns_index.json and verify use_reference_figure blocks it under cc-by policy
    idx = json.loads((paths.CNS_GALLERY_DIR / "cns_index.json").read_text(encoding="utf-8"))
    non_cc = next(it for it in idx["items"] if not it.get("cc_by"))
    blocked = assets.use_reference_figure(ws, "fig_arch_overview", non_cc["id"], license_policy="cc-by")
    assert blocked["ok"] is False
    assert "cc-by" in blocked["error"].lower()

    # preview-only policy must block CNS download even for CC-BY entries
    cc_entry = next(it for it in idx["items"] if it.get("cc_by"))
    prev_only = assets.use_reference_figure(ws, "fig_arch_overview", cc_entry["id"], license_policy="preview-only")
    assert prev_only["ok"] is False
    assert "preview-only" in prev_only["error"].lower()

    # Simulate offline network failure during CNS candidate picking -> graceful fallback to local ref_gallery
    with mock.patch.object(assets, "_download_cns_image", return_value=False):
        fb = assets.pick_reference_candidates(
            ws, "fig_arch_overview", kind="architecture", shape="wide", domain="cns", discipline="energy-env"
        )
    assert fb["ok"] is True
    assert fb["source"] == "ai"
    assert "fallback_note" in fb
    assert len(fb["candidates"]) == 6


# ---------------------------------------------------------------------------
# Phase 2: plot_utils ornaments, SCI widths, CNS palettes & honesty checks
# ---------------------------------------------------------------------------


def test_plot_utils_cns_ornaments_and_sci_widths(tmp_path: Path, capsys):
    import matplotlib.pyplot as plt
    import numpy as np
    from matplotlib.gridspec import GridSpec
    import plot_utils

    # CNS palette + CSS vars (incl. --mh-surface & --mh-border)
    pid = plot_utils.use_cns_palette("cns:energy-env")
    assert pid.startswith("cns_")
    css = plot_utils.cns_css_vars("cns:energy-env")
    for k in ("--mh-primary", "--mh-accent", "--mh-surface", "--mh-border", "--mh-neutral"):
        assert css[k].startswith("#")
    aud = plot_utils.audit_active_palette()
    assert aud["contrast_screen"]["review_count"] == 0

    # Custom low-contrast/low-grayscale palette emits advisory warning during setup_style
    plot_utils.setup_style(palette=["#EAEAEA", "#E5E5E5"])
    err_txt = capsys.readouterr().err
    assert "palette_audit WARN" in err_txt
    plot_utils.use_cns_palette("cns:energy-env")

    # SCI publisher profile width resolution (Nature single = 89mm -> 3.504in)
    assert plot_utils.publisher_width_in("nature_single") == pytest.approx(3.504, abs=0.01)
    assert plot_utils.publisher_width_in("nature_full") == pytest.approx(7.205, abs=0.01)

    # Render figure exercising add_zoom_inset + direct_line_labels + outlined_text + journal_profile
    fig, ax = plt.subplots(figsize=(7.0, 4.0))
    plot_utils.set_paper_placement(fig, journal_profile="nature_full")
    assert fig._mh_paper_placement["textwidth_in"] == pytest.approx(7.205, abs=0.02)
    x = np.linspace(0, 10, 80)
    ax.plot(x, np.exp(-x / 3.0) + 0.10, color=plot_utils.PALETTE[0], label="Method A")
    ax.plot(x, np.exp(-x / 4.0) + 0.12, color=plot_utils.PALETTE[1], linestyle="--", label="Baseline")
    plot_utils.direct_line_labels(ax)
    plot_utils.add_zoom_inset(ax, xlim=(6.5, 9.8), ylim=(0.08, 0.25))
    plot_utils.outlined_text(ax, 2.0, 0.7, "Peak", color=plot_utils.PALETTE[0])
    out1 = tmp_path / "ornaments.pdf"
    plot_utils.save_fig(fig, str(out1))
    assert out1.is_file() and out1.stat().st_size > 2000

    # Contour dropshadow + dedicated legend axis
    fig2 = plt.figure(figsize=(7.2, 4.2))
    gs = GridSpec(2, 2, height_ratios=[1.0, 0.18], figure=fig2)
    a1 = fig2.add_subplot(gs[0, 0])
    a2 = fig2.add_subplot(gs[0, 1])
    gx, gy = np.meshgrid(np.linspace(-2, 2, 30), np.linspace(-2, 2, 30))
    gz = np.exp(-(gx**2 + gy**2))
    plot_utils.contour_dropshadow(a1, gx, gy, gz, levels=5)
    a2.plot(x, np.sin(x), color=plot_utils.PALETTE[0], label="Wave 1")
    a2.plot(x, np.cos(x), color=plot_utils.PALETTE[1], label="Wave 2")
    plot_utils.dedicated_legend_axis(fig2, gs[1, :], [a2], ncol=2)
    out2 = tmp_path / "contour_leg.pdf"
    plot_utils.save_fig(fig2, str(out2))
    assert out2.is_file() and out2.stat().st_size > 2000


def test_honesty_code_check_and_figures_gate(tmp_path: Path):
    ws = tmp_path / "honesty_ws"
    init_confirmed_workspace(ws, preset="cumcm", title="诚实性测试", copy_utils=True)
    assert (ws / "_utils" / "cns_palettes.json").is_file()
    assert (ws / "_utils" / "palette_audit.py").is_file()
    assert (ws / "_utils" / "publisher_profiles.json").is_file()

    bad_script = ws / "code" / "gen_fig_bad.py"
    bad_script.write_text(
        "import matplotlib.pyplot as plt\n"
        "fig, ax = plt.subplots()\n"
        "ax.bar([1, 2], [91, 95])\n"
        "ax.set_ylim(85, 100)\n"
        "df = obj.fillna(0)\n",
        encoding="utf-8",
    )
    findings = honesty_code_check.inspect_script(bad_script)
    rules = {f["rule"] for f in findings}
    assert "bar_nonzero_baseline" in rules
    assert "silent_missing_as_zero" in rules

    # Explicit annotation silences documented override
    ok_script = ws / "code" / "gen_fig_ok.py"
    ok_script.write_text(
        "# allow_nonzero_bar_baseline\n"
        "import matplotlib.pyplot as plt\n"
        "fig, ax = plt.subplots()\n"
        "ax.bar([1, 2], [91, 95])\n"
        "ax.set_ylim(85, 100)\n",
        encoding="utf-8",
    )
    assert honesty_code_check.inspect_script(ok_script) == []

    # Run figures gate and confirm palette_audit + honesty_code_check appear
    (ws / "figures" / "fig_dummy.png").write_bytes(b"\x89PNG\r\n\x1a\n" + b"\x00" * 120)
    gate_res = gates.run_gate("figures", ws)
    check_names = {c["name"] for c in gate_res["checks"]}
    assert "palette_audit" in check_names
    assert "honesty_code_check" in check_names


# ---------------------------------------------------------------------------
# Phase 3: HTML -> Native Editable PPTX, Local Figure Variants, AI Scored Retry
# ---------------------------------------------------------------------------


def test_html_to_native_editable_pptx_with_math_and_svg(tmp_path: Path):
    from pptx import Presentation

    html_src = tmp_path / "fig_roadmap.html"
    html_src.write_text(
        """<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><style>
        body { margin:0; padding:0; background:#fff; font-family:"Microsoft YaHei", Arial, sans-serif; }
        .fig { display:inline-flex; align-items:center; gap:18px; padding:18px; background:#fff; }
        .card { width:220px; padding:12px; border:1.5px solid #285888; border-left:4px solid #285888; border-radius:8px; background:#F4F8FC; }
        .t { font-size:14px; font-weight:700; color:#1E293B; margin-bottom:6px; }
        .b { font-size:12px; color:#334155; }
        </style></head><body><div class="fig">
          <div class="card" data-mh-group="stage_a">
            <div class="t">阶段一：数据特征构造</div>
            <div class="b">标准化变量 \\(x_i^2\\) 与筛选</div>
          </div>
          <svg width="48" height="24" viewBox="0 0 48 24">
            <defs><marker id="ar" markerWidth="8" markerHeight="8" refX="7" refY="4" orient="auto"><polygon points="0 0, 8 4, 0 8" fill="#285888"/></marker></defs>
            <line x1="2" y1="12" x2="40" y2="12" stroke="#285888" stroke-width="2" marker-end="url(#ar)" />
          </svg>
          <div class="card" data-mh-group="stage_b">
            <div class="t">阶段二：梯度耦合优化</div>
            <div class="b">损失梯度 \\[\\frac{\\partial L}{\\partial \\theta} = \\sum_{i=1}^n \\alpha_i\\]</div>
          </div>
        </div></body></html>""",
        encoding="utf-8",
    )

    out_pptx = tmp_path / "fig_roadmap.pptx"
    rep = pptx_export.export_html_to_pptx(html_src, output=out_pptx, render_math=True, math_fallback="png")
    assert rep["ok"] is True, rep
    assert out_pptx.is_file()
    assert Path(rep["report_json"]).is_file()
    c = rep["counts"]
    assert c["native_shapes"] >= 5
    assert c["svg_vectors"] >= 1
    assert c["groups"] >= 2
    assert c["native_textboxes"] >= 5
    assert c["complex_formula_pngs"] == 1
    assert c["editable_formulas"] == 1
    assert rep["text_coverage_ratio"] >= 0.95

    # Verify native editable text is genuinely inside the reopened PPTX
    prs = Presentation(str(out_pptx))
    all_text = []
    def _gather(col):
        for sh in col:
            if sh.shape_type == 6:
                _gather(sh.shapes)
            elif getattr(sh, "has_text_frame", False):
                all_text.append(sh.text_frame.text)
    _gather(prs.slides[0].shapes)
    joined = " ".join(all_text)
    assert "阶段一：数据特征构造" in joined
    assert "阶段二：梯度耦合优化" in joined

    # Also test text-only fallback mode
    out_txt_pptx = tmp_path / "fig_roadmap_text.pptx"
    rep2 = pptx_export.export_html_to_pptx(html_src, output=out_txt_pptx, render_math=True, math_fallback="text")
    assert rep2["ok"] is True
    assert rep2["counts"]["complex_formula_pngs"] == 0

    # Also test multi-column matrix framework architecture HTML -> PPTX
    matrix_html = tmp_path / "fig_matrix.html"
    matrix_html.write_text(
        """<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><style>
        body { margin:0; padding:0; background:#fff; font-family:"Microsoft YaHei", Arial, sans-serif; }
        .fig { display:grid; grid-template-columns:repeat(3, 180px); gap:12px; padding:16px; background:#fff; }
        .cell { padding:10px; border:1px solid #3775BA; border-radius:6px; background:#F8FAFC; }
        .hd { font-size:13px; font-weight:700; color:#0F4D92; margin-bottom:4px; }
        .desc { font-size:11px; color:#334155; }
        </style></head><body><div class="fig">
          <div class="cell" data-mh-group="c1"><div class="hd">输入层</div><div class="desc">原始观测与约束</div></div>
          <div class="cell" data-mh-group="c2"><div class="hd">求解层</div><div class="desc">多目标启发式优化</div></div>
          <div class="cell" data-mh-group="c3"><div class="hd">验证层</div><div class="desc">灵敏度与稳健性检验</div></div>
        </div></body></html>""",
        encoding="utf-8",
    )
    rep_m = pptx_export.export_html_to_pptx(matrix_html, output=tmp_path / "fig_matrix.pptx", render_math=False)
    assert rep_m["ok"] is True
    assert rep_m["counts"]["groups"] >= 3
    assert rep_m["text_coverage_ratio"] >= 0.95


def test_local_figure_variants_cli_and_mcp_selection_end_to_end(tmp_path: Path, capsys):
    # Default confirmed workspace (figure_variants=1) has no unsolicited variants, no _ab, no _optional
    ws_default = tmp_path / "default_fig_ws"
    init_confirmed_workspace(ws_default, preset="cumcm", title="默认单图测试", copy_utils=False)
    default_spec = json.loads((ws_default / ".mh" / "writing_spec.json").read_text(encoding="utf-8"))
    assert "ab_diagram_mode" not in default_spec
    assert "optional_figure_budget" not in default_spec
    assert default_spec["figure_variants"] == 1
    assert default_spec["variant_targets"] == []
    assert not (ws_default / "figures" / "_ab").exists()
    assert not (ws_default / "figures" / "_optional").exists()
    def_list = figure_variants.list_variants(ws_default)
    assert def_list["ok"] is True and def_list["opt_in"] is False and def_list["count"] == 0

    # Opt-in workspace explicitly requesting 2 distinct chart types for fig_q1_result
    ws = tmp_path / "variants_ws"
    init_confirmed_workspace(
        ws,
        preset="cumcm",
        title="多图型选优测试",
        figure_types=["折线图", "热力图"],
        figure_variants=2,
        variant_targets=["fig_q1_result"],
        copy_utils=False,
    )
    spec = json.loads((ws / ".mh" / "writing_spec.json").read_text(encoding="utf-8"))
    assert spec["figure_types"] == ["折线图", "热力图"]
    assert spec["figure_variants"] == 2
    assert spec["variant_targets"] == ["fig_q1_result"]
    assert spec["intake"]["figure_variants"] == 2

    vdir = ws / "figures" / "_variants" / "fig_q1_result"
    vdir.mkdir(parents=True, exist_ok=True)
    write_json(vdir / "meta.json", {"1": {"label": "折线图"}, "2": {"label": "热力图"}})
    v1_html = "<html><body>Line chart variant</body></html>"
    v1_pdf_bytes = b"%PDF-1.4\n% variant 1 line\n"
    v2_html = "<html><body>Heatmap variant</body></html>"
    v2_pdf_bytes = b"%PDF-1.4\n% variant 2 heatmap selected\n"
    v2_png_bytes = b"\x89PNG\r\n\x1a\nvariant-2-heatmap-png"
    (vdir / "1.html").write_text(v1_html, encoding="utf-8")
    (vdir / "1.pdf").write_bytes(v1_pdf_bytes)
    (vdir / "2.html").write_text(v2_html, encoding="utf-8")
    (vdir / "2.pdf").write_bytes(v2_pdf_bytes)
    (vdir / "2.png").write_bytes(v2_png_bytes)

    # 1. Direct Python module API: list_variants
    listed = figure_variants.list_variants(ws)
    assert listed["ok"] is True
    assert listed["count"] == 1 and listed["valid_count"] == 1
    grp = listed["groups"][0]
    assert grp["figure"] == "fig_q1_result"
    by_idx = {v["index"]: v for v in grp["variants"]}
    assert set(by_idx.keys()) == {1, 2}
    assert by_idx[1]["label"] == "折线图"
    assert by_idx[2]["label"] == "热力图"

    # 2. CLI end-to-end: list-variants & pick-variant 2
    assert cli.main(["figure", "list-variants", "--workspace", str(ws), "--json"]) == 0
    cli_list = json.loads(capsys.readouterr().out)
    assert cli_list["count"] == 1

    assert cli.main(["figure", "pick-variant", "fig_q1_result", "2", "--workspace", str(ws), "--json"]) == 0
    cli_pick = json.loads(capsys.readouterr().out)
    assert cli_pick["ok"] is True and cli_pick["choice"] == 2

    adopted_pdf = ws / "figures" / "fig_q1_result.pdf"
    adopted_png = ws / "figures" / "fig_q1_result.png"
    assert adopted_pdf.is_file() and adopted_png.is_file()
    assert hashlib.sha256(adopted_pdf.read_bytes()).hexdigest() == hashlib.sha256(v2_pdf_bytes).hexdigest()
    assert hashlib.sha256(adopted_png.read_bytes()).hexdigest() == hashlib.sha256(v2_png_bytes).hexdigest()
    assert (ws / ".mh" / "figure_variants.json").is_file()

    # 3. MCP select_figure_variant switches cleanly to choice 1 and cleans stale variant-2 PNG
    r_mcp_list = rpc_call("tools/call", {"name": "select_figure_variant", "arguments": {"workspace": str(ws)}})
    assert r_mcp_list["isError"] is False
    mcp_list = json.loads(r_mcp_list["content"][0]["text"])
    assert mcp_list["groups"][0]["selected"] == 2

    r_mcp_pick = rpc_call(
        "tools/call",
        {
            "name": "select_figure_variant",
            "arguments": {"workspace": str(ws), "figure_name": "fig_q1_result", "choice": "1"},
        },
    )
    assert r_mcp_pick["isError"] is False, r_mcp_pick
    assert (ws / "figures" / "fig_q1_result.html").read_text(encoding="utf-8") == v1_html
    assert hashlib.sha256((ws / "figures" / "fig_q1_result.pdf").read_bytes()).hexdigest() == hashlib.sha256(v1_pdf_bytes).hexdigest()
    assert not adopted_png.exists()


def test_ai_scored_refine_loop_bounds_and_graceful_stop(tmp_path: Path):
    from PIL import Image

    def _make_fake_gen(tag_log: list[str]):
        def _gen(prompt: str, dst: Path):
            tag_log.append(prompt)
            im = Image.new("RGB", (120, 80), (240, 245, 250))
            im.save(dst, "PNG")
            return {"ok": True, "returncode": 0}
        return _gen

    # Case 1: Round 0 scores 7.0 -> refines -> Round 1 passes at 8.9
    prompts_seen: list[str] = []
    scores = [
        {"status": "issue", "score": 7.0, "issues": ["Arrow label overlaps box"], "prompt_patch": "- Fix arrow label spacing"},
        {"status": "pass", "score": 8.9, "issues": [], "prompt_patch": ""},
    ]
    rep1 = ai_refine.run_scored_refine(
        "System framework diagram",
        tmp_path / "fig_ai_1.png",
        doc_type="competition",
        max_retries=2,
        workspace=tmp_path,
        generator_fn=_make_fake_gen(prompts_seen),
        reviewer_fn=lambda _p: scores.pop(0),
    )
    assert rep1["ok"] is True
    assert rep1["status"] == "passed"
    assert rep1["rounds_executed"] == 2
    assert rep1["best_score"] == 8.9
    assert "Fix arrow label spacing" in prompts_seen[1]
    assert Path(rep1["output_pdf"]).is_file()

    # Case 2: Never meets threshold -> hard cap max_retries=2 (max 3 total runs) & keeps best score (7.6)
    prompts2: list[str] = []
    scores2 = [
        {"status": "issue", "score": 6.2, "issues": ["Small font"], "prompt_patch": ""},
        {"status": "issue", "score": 7.6, "issues": ["Minor alignment"], "prompt_patch": ""},
        {"status": "issue", "score": 7.1, "issues": ["Contrast"], "prompt_patch": ""},
        {"status": "pass", "score": 9.9, "issues": [], "prompt_patch": ""},  # must never be reached!
    ]
    rep2 = ai_refine.run_scored_refine(
        "Mechanism diagram",
        tmp_path / "fig_ai_2.png",
        doc_type="journal",
        max_retries=5,  # must be clamped to MAX_REFINEMENT_ROUNDS = 2
        workspace=tmp_path,
        generator_fn=_make_fake_gen(prompts2),
        reviewer_fn=lambda _p: scores2.pop(0),
    )
    assert rep2["rounds_executed"] == 3
    assert rep2["max_retries"] == 2
    assert rep2["best_score"] == 7.6
    assert rep2["status"] == "threshold_not_met_best_kept"

    # Case 3: Vision reviewer unavailable -> stops immediately after Round 0 (no wasted image calls)
    prompts3: list[str] = []
    rep3 = ai_refine.run_scored_refine(
        "Flow diagram",
        tmp_path / "fig_ai_3.png",
        doc_type="competition",
        max_retries=2,
        workspace=tmp_path,
        generator_fn=_make_fake_gen(prompts3),
        reviewer_fn=lambda _p: {"status": "unreviewed", "score": None, "issues": [], "prompt_patch": ""},
    )
    assert rep3["ok"] is True
    assert rep3["rounds_executed"] == 1
    assert rep3["status"] == "unreviewed_kept_draft"

    # Case 4: Tiered thresholds & structured JSON vision parser + data_fig_vision_check graceful no-key fallback
    assert ai_refine.threshold_for_doc_type("competition") == 8.5
    assert ai_refine.threshold_for_doc_type("journal") == 8.5
    assert ai_refine.threshold_for_doc_type("thesis") == 8.0
    assert ai_refine.threshold_for_doc_type("report") == 8.0
    assert ai_refine.threshold_for_doc_type("slides") == 6.5
    parsed_j = ai_refine.parse_vision_review(
        1,
        json.dumps({"score": 7.2, "verdict": "ISSUE", "issues": ["Label clipped"], "prompt_patch": "- Expand right margin"}),
    )
    assert parsed_j["score"] == 7.2
    assert parsed_j["verdict"] == "ISSUE"
    assert parsed_j["prompt_patch"] == "- Expand right margin"

    from mathagent_kit import runtime as _rt
    dummy_png = tmp_path / "dummy_vis.png"
    Image.new("RGB", (60, 40), (255, 255, 255)).save(dummy_png, "PNG")
    proc_vis = _rt.run_python_script(
        paths.VENDOR_TOOLS_DIR / "data_fig_vision_check.py",
        [str(dummy_png), "--doc-type", "competition", "--scored-json"],
        cwd=tmp_path,
        extra_env={"EDITOR_AI_API_KEY": "", "OPENAI_API_KEY": ""},
        capture=True,
        timeout=30,
    )
    assert proc_vis.returncode == 2
    assert '"verdict": "UNREVIEWED"' in proc_vis.stdout

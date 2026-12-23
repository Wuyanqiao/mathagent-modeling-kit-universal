"""End-to-end tests for V2 Figure Engine upgrades (Phase 4-7):

- Pillar A: ref_pick semantic + layout Top-30 pool, CNS optional 3x2 contact sheet, plan_figure_pack router
- Pillar B: Evidence-chain triplet gate (modeling WARN, figures FAIL, [EXEMPT_TRIPLET], rendered file check)
- Pillar C: Full discoverability across skills/AGENTS.md/README, gate next_actions, doctor cns/pptx checks
- Pillar D: Layered editable 3D scientific mechanism diagrams (zero-text style, grid ruler, HTML/SVG overlay,
  Playwright vector PDF + html_pdf_check, and native editable PPTX with bottom <img> + real OOXML sub/sup).
"""

from __future__ import annotations

import importlib.util
import json
import shutil
import sys
from pathlib import Path

TESTS_DIR = Path(__file__).resolve().parent
KIT_ROOT = TESTS_DIR.parent
for _p in (str(KIT_ROOT / "src"), str(TESTS_DIR)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from kit_test_support import init_confirmed_workspace, rpc_call as _rpc, write_json  # noqa: E402
from mathagent_kit import assets, cli, gates, mechanism_overlay, paths, runtime  # noqa: E402


def _make_sample_png(path: Path, size: tuple[int, int] = (960, 540), color: tuple[int, int, int] = (232, 244, 236)) -> Path:
    from PIL import Image, ImageDraw

    im = Image.new("RGB", size, (255, 255, 255))
    draw = ImageDraw.Draw(im)
    w, h = size
    # Stylized isometric cutaway slab
    draw.polygon([(w * 0.12, h * 0.50), (w * 0.50, h * 0.28), (w * 0.88, h * 0.50), (w * 0.50, h * 0.72)], fill=color, outline=(45, 55, 72))
    draw.polygon([(w * 0.12, h * 0.50), (w * 0.50, h * 0.72), (w * 0.50, h * 0.84), (w * 0.12, h * 0.62)], fill=(173, 210, 224), outline=(45, 55, 72))
    draw.polygon([(w * 0.50, h * 0.72), (w * 0.88, h * 0.50), (w * 0.88, h * 0.62), (w * 0.50, h * 0.84)], fill=(196, 154, 108), outline=(45, 55, 72))
    path.parent.mkdir(parents=True, exist_ok=True)
    im.save(path, "PNG")
    return path


def test_ref_pick_semantic_and_layout_top30(tmp_path: Path):
    ws = tmp_path / "ws_ref"
    ws.mkdir()
    res = assets.pick_reference_candidates(
        ws,
        "fig_arch_dual",
        kind="architecture",
        shape="wide",
        domain="ai",
        query="双流 多模态 架构",
        layout="twin_streams",
    )
    assert res["ok"] is True, res
    assert res["sheet_path"] and Path(res["sheet_path"]).is_file()
    assert len(res["candidates"]) == 6
    assert any("layout=twin_streams" in c["summary"] for c in res["candidates"])


def test_cns_contact_sheet_and_offline_fallback(tmp_path: Path, monkeypatch):
    ws = tmp_path / "ws_cns_sheet"
    ws.mkdir()
    sample = _make_sample_png(tmp_path / "stub_cns.png", size=(320, 220))

    def _fake_dl(url: str, dest: Path, timeout: int = 6) -> bool:
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(sample, dest)
        return True

    monkeypatch.setattr(assets, "_download_cns_image", _fake_dl)
    res_online = _rpc("tools/call", {
        "name": "search_cns_references",
        "arguments": {
            "query": "energy climate",
            "discipline": "energy-env",
            "limit": 4,
            "include_contact_sheet": True,
            "workspace": str(ws),
        },
    })
    assert res_online["isError"] is False
    payload = json.loads(res_online["content"][0]["text"])
    assert payload["ok"] is True and payload["returned"] > 0
    assert payload.get("contact_sheet_path") and Path(payload["contact_sheet_path"]).is_file()
    assert any(b.get("type") == "image" for b in res_online["content"])

    # Offline fallback must still succeed with text playbooks
    monkeypatch.setattr(assets, "_download_cns_image", lambda url, dest, timeout=6: False)
    res_off = assets.search_cns_references(
        "energy climate",
        discipline="energy-env",
        limit=3,
        include_contact_sheet=True,
        workspace=tmp_path / "ws_cns_off",
    )
    assert res_off["ok"] is True
    assert res_off["returned"] > 0
    assert res_off["contact_sheet_path"] is None
    assert res_off["contact_sheet_note"] == "offline_text_playbook_only"


def test_plan_figure_pack_router_and_cli(capsys):
    for query, exp_task, exp_recipe in (
        ("电力负荷时序预测 ARIMA LSTM 残差检验", "forecast", "advanced #41"),
        ("多目标路径优化 帕累托前沿 碳排放 灵敏度", "optimize", "advanced #42"),
        ("农田温室气体排放机理仿真 生态气候", "mechanism", "advanced #44"),
    ):
        pack = assets.plan_figure_pack(query, scene="国赛")
        assert pack["ok"] is True
        assert pack["detected_task_type"] == exp_task
        assert pack["triplet_blueprint"]["recommended_composite_recipe"] == exp_recipe
        assert len(pack["recipes"]) >= 2
        assert pack["recipes"][0]["recipe"] == exp_recipe
        assert len(pack["cns_playbooks"]) >= 1
        assert len(pack["diagram_templates"]) >= 1
        assert pack["recommended_palette"] and pack["recommended_palette"]["id"].startswith("cns_")
        assert pack["recommended_palette"].get("css_vars", {}).get("--mh-primary", "").startswith("#")
        if exp_task == "mechanism":
            assert "paper-3d-clean-base" in pack["editable_3d_hint"]

    # MCP call
    r_mcp = _rpc("tools/call", {"name": "plan_figure_pack", "arguments": {"query": "风险分类评价 SHAP 消融", "scene": "CUMCM"}})
    assert r_mcp["isError"] is False
    mp = json.loads(r_mcp["content"][0]["text"])
    assert mp["detected_task_type"] == "evaluate"
    assert mp["triplet_blueprint"]["recommended_composite_recipe"] == "advanced #43"

    # CLI call
    rc = cli.main(["figure", "recommend", "多目标路径优化", "--json"])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["detected_task_type"] == "optimize"


def test_triplet_gate_modeling_warn_and_figures_hard_fail(tmp_path: Path):
    ws = tmp_path / "ws_triplet"
    init_confirmed_workspace(ws, preset="cumcm", title="三件套门禁测试", extra_intake={"figure_roles":"triplet_required"})

    # 1. Incomplete manifest: Q1 only has [RESULT] (missing COMPARE and VALIDATE)
    (ws / "PROBLEM_ANALYSIS.md").write_text(
        "# Analysis\n\n<!-- BEGIN FIGURE_MANIFEST -->\n"
        "**数据图：**\n"
        "- fig_q1_forecast [RESULT] — 负荷预测主结果 (advanced #27)\n"
        "<!-- END FIGURE_MANIFEST -->\n",
        encoding="utf-8",
    )
    (ws / "MODELING_REPORT.md").write_text("# Model\n", encoding="utf-8")
    _make_sample_png(ws / "figures" / "fig_q1_forecast.png")

    g_mod = gates.run_gate("modeling", ws)
    chk_mod = next(c for c in g_mod["checks"] if c["name"] == "figure_evidence_triplet")
    assert chk_mod["status"] == "warn"
    assert any(a["id"] == "complete_evidence_triplet" for a in g_mod["next_actions"])

    g_fig = gates.run_gate("figures", ws)
    chk_fig = next(c for c in g_fig["checks"] if c["name"] == "figure_evidence_triplet")
    assert chk_fig["status"] == "fail"
    assert g_fig["passed"] is False
    assert any(a["id"] == "complete_evidence_triplet" for a in g_fig["next_actions"])

    # 2. Complete manifest with 3-panel composite + EXEMPT_TRIPLET descriptive subproblem,
    #    but NOT YET rendered -> figures stage must still FAIL!
    (ws / "PROBLEM_ANALYSIS.md").write_text(
        "# Analysis\n\n<!-- BEGIN FIGURE_MANIFEST -->\n"
        "**数据图：**\n"
        "- fig_q1_triplet [3-panel] [RESULT+COMPARE+VALIDATE] — 三联证据板 (advanced #41)\n"
        "- fig_q2_desc [EXEMPT_TRIPLET] — 描述性背景分布\n"
        "<!-- END FIGURE_MANIFEST -->\n",
        encoding="utf-8",
    )
    g_fig_unrendered = gates.run_gate("figures", ws)
    chk_unr = next(c for c in g_fig_unrendered["checks"] if c["name"] == "figure_evidence_triplet")
    assert chk_unr["status"] == "fail"

    # 3. Render fig_q1_triplet.png -> now triplet check PASSES!
    _make_sample_png(ws / "figures" / "fig_q1_triplet.png")
    g_fig_ok = gates.run_gate("figures", ws)
    chk_ok = next(c for c in g_fig_ok["checks"] if c["name"] == "figure_evidence_triplet")
    assert chk_ok["status"] == "pass"


def test_discoverability_skills_agents_next_actions_and_doctor(tmp_path: Path):
    # 1. Doctor checks cns_gallery & pptx_exporter
    rep = runtime.doctor_report()
    assert rep["assets"]["cns_gallery"]["exists"] is True
    assert rep["capabilities"]["pptx_exporter"]["ready"] is True
    assert rep["active_packages"]["pptx"] is True

    # 2. Gate next_actions surfaces pending on-request variants & HTML without PPTX (and NO obsolete server/A-B/bonus-pool actions)
    ws = tmp_path / "ws_disc"
    init_confirmed_workspace(
        ws,
        preset="cumcm",
        title="发现性测试",
        figure_types=["折线图", "热力图"],
        figure_variants=2,
        variant_targets=["fig_q1_result"],
    )
    vdir = ws / "figures" / "_variants" / "fig_q1_result"
    _make_sample_png(vdir / "1.png")
    _make_sample_png(vdir / "2.png")
    write_json(vdir / "meta.json", {"1": {"label": "折线图"}, "2": {"label": "热力图"}})
    (ws / "figures" / "fig_roadmap.html").write_text("<div class='fig'>roadmap</div>", encoding="utf-8")
    _make_sample_png(ws / "figures" / "fig_demo.png")
    g = gates.run_gate("figures", ws)
    act_ids = {a["id"] for a in g.get("next_actions", [])}
    assert "select_figure_variant" in act_ids
    assert "export_editable_pptx" in act_ids
    assert "select_ab_figure" not in act_ids
    assert "start_live_preview" not in act_ids
    assert "ask_user_optional_figures" not in act_ids
    for act in g.get("next_actions", []):
        assert {"priority", "tool", "command", "reason", "cli", "mcp_tool"}.issubset(act.keys())

    # 3. Ensure skills, generated AGENTS.md, and README expose current capabilities without obsolete server/pool/A-B commands
    orch = (paths.SKILLS_DIR / "pack-modeling-core" / "math-modeling-orchestrator" / "SKILL.md").read_text(encoding="utf-8")
    orch += (paths.SKILLS_DIR / "pack-modeling-core" / "math-modeling-orchestrator" / "references/full-workflow.md").read_text(encoding="utf-8")
    prob = (paths.SKILLS_DIR / "pack-modeling-core" / "math-modeling-orchestrator" / "modules" / "comp-prob-analysis" / "GUIDE.md").read_text(encoding="utf-8")
    pfig = (paths.SKILLS_DIR / "pack-modeling-core" / "math-modeling-orchestrator" / "modules" / "paper-figure" / "GUIDE.md").read_text(encoding="utf-8")
    nfig = (paths.SKILLS_DIR / "pack-modeling-core" / "math-modeling-orchestrator" / "modules" / "nature-figure" / "GUIDE.md").read_text(encoding="utf-8")
    phtml = (paths.SKILLS_DIR / "pack-modeling-core" / "math-modeling-orchestrator" / "modules" / "paper-figure-html" / "GUIDE.md").read_text(encoding="utf-8")
    agents_md = (ws / "AGENTS.md").read_text(encoding="utf-8")
    readme = (KIT_ROOT / "README.md").read_text(encoding="utf-8")

    for kw in (
        "get_startup_checklist", "plan_figure_pack", "mma figure recommend", "search_cns_references",
        "export_figure_pptx", "select_figure_variant", "build_3d_mechanism_overlay",
        "figure_evidence_triplet_check", "RESULT", "COMPARE", "VALIDATE",
    ):
        assert kw in orch, f"Missing '{kw}' in math-modeling-orchestrator/SKILL.md"
    for obsolete_kw in ("start_live_preview", "manage_optional_figures", "select_ab_figure"):
        assert obsolete_kw not in orch, f"Obsolete '{obsolete_kw}' still in math-modeling-orchestrator/SKILL.md"
        assert obsolete_kw not in readme, f"Obsolete '{obsolete_kw}' still in README.md"
    for kw in ("plan_figure_pack", "RESULT", "COMPARE", "VALIDATE", "EXEMPT_TRIPLET"):
        assert kw in prob, f"Missing '{kw}' in comp-prob-analysis/SKILL.md"
    for kw in ("allow_nonzero_bar_baseline", "palette_audit", "plan_figure_pack", "RESULT", "COMPARE", "VALIDATE"):
        assert kw in pfig, f"Missing '{kw}' in paper-figure/SKILL.md"
    for kw in ("allow_nonzero_bar_baseline", "palette_audit", "journal_profile", "publisher_profiles.json", "plan_figure_pack", "add_zoom_inset"):
        assert kw in nfig, f"Missing '{kw}' in nature-figure/SKILL.md"
    for kw in ("paper-3d-clean-base", "prepare_3d_grid_overlay", "build_3d_mechanism_overlay", "export_figure_pptx", "--mh-primary"):
        assert kw in phtml, f"Missing '{kw}' in paper-figure-html/SKILL.md"
    for kw in ("mma intake", "mma figure recommend", "mma cns search", "export-pptx", "list-variants", "pick-variant", "grid-overlay", "build-3d-overlay"):
        assert kw in agents_md, f"Missing '{kw}' in generated AGENTS.md"
    for obsolete_cli in ("mma preview", "pick-ab", "list-optional"):
        assert obsolete_cli not in agents_md, f"Obsolete '{obsolete_cli}' still in generated AGENTS.md"
    for kw in ("274", "plan_figure_pack", "build_3d_mechanism_overlay", "get_startup_checklist", "select_figure_variant"):
        assert kw in readme, f"Missing '{kw}' in README.md"


def test_layered_3d_mechanism_end_to_end_pdf_and_pptx(tmp_path: Path):
    # 1. Verify zero-text 3D prompt style does NOT ban 3D and strictly bans embedded text/arrows
    spec_mod = importlib.util.spec_from_file_location("gpt_image_mod", paths.VENDOR_TOOLS_DIR / "gpt_image.py")
    assert spec_mod and spec_mod.loader
    gpt_mod = importlib.util.module_from_spec(spec_mod)
    spec_mod.loader.exec_module(gpt_mod)
    prompt_3d = gpt_mod.build_paper_prompt("Agricultural farmland GHG cutaway scene", "paper-3d-clean-base")
    assert "ZERO TEXT" in prompt_3d and "3D isometric" in prompt_3d
    assert "photorealism, 3D, perspective" not in prompt_3d

    # 2. Generate clean synthetic 3D base PNG + 10% coordinate ruler grid via MCP
    ws = tmp_path / "ws_3d"
    (ws / "figures").mkdir(parents=True)
    base_png = _make_sample_png(ws / "figures" / "base_farmland_3d.png", size=(1080, 600))

    r_grid = _rpc("tools/call", {
        "name": "prepare_3d_grid_overlay",
        "arguments": {"workspace": str(ws), "image_path": "figures/base_farmland_3d.png", "step": 10},
    })
    assert r_grid["isError"] is False
    g_payload = json.loads(r_grid["content"][0]["text"])
    assert g_payload["ok"] is True and Path(g_payload["grid_image"]).is_file()
    assert any(b.get("type") == "image" for b in r_grid["content"])

    # 3. Compile full 3D mechanism overlay (solid/double/dashed/curved arrows + CH4/CO2/N2O/NO3- + legend)
    spec = {
        "base_image": "figures/base_farmland_3d.png",
        "canvas_width_px": 1080,
        "title": "农田温室气体排放机制与监测",
        "arrows": [
            {"from": [24, 48], "to": [24, 24], "style": "double", "color": "#1E6091", "width": 2.4, "label": "CH<sub>4</sub>", "label_pos": "end"},
            {"from": [49, 54], "to": [49, 34], "style": "solid", "color": "#9A5B25", "width": 2.2, "label": "CO<sub>2</sub>", "label_pos": "end"},
            {"from": [60, 48], "to": [60, 18], "style": "dashed", "color": "#5B4B8A", "width": 2.0, "label": "N<sub>2</sub>O", "label_pos": "end"},
            {"from": [65, 76], "to": [78, 69], "via": [72, 78], "style": "curved", "color": "#2E7D32", "width": 1.8, "label": "NO<sub>3</sub><sup>-</sup>", "label_pos": "mid", "label_offset": [0, -14]},
        ],
        "labels": [
            {"pos": [50, 22], "text": "数据采集单元", "box": True, "bg": "#FFFFFF", "border": "#475569", "size": 13, "bold": True},
            {"pos": [22, 66], "text": "厌氧土壤层", "halo": True, "font_size": 12.5, "bold": True},
            {"pos": [44, 72], "text": "通气表土层", "halo": True, "font_size": 12.5, "bold": True, "leader_to": [46, 62]},
        ],
        "legend": {
            "pos": "top-right",
            "width_pct": 18,
            "sections": [
                {
                    "heading": "气体通量箭头图例：",
                    "items": [
                        {"style": "solid", "color": "#9A5B25", "text": "CO<sub>2</sub>（实线）"},
                        {"style": "double", "color": "#1E6091", "label": "CH<sub>4</sub>（双线）"},
                        {"style": "dashed", "color": "#5B4B8A", "label": "N<sub>2</sub>O（细虚线）"},
                    ],
                },
            ],
        },
    }

    r_build = _rpc("tools/call", {
        "name": "build_3d_mechanism_overlay",
        "arguments": {
            "workspace": str(ws),
            "output_html": "figures/fig_farmland_3d.html",
            "spec": spec,
            "export_pdf": True,
            "export_pptx": True,
        },
    })
    assert r_build["isError"] is False, r_build
    bp = json.loads(r_build["content"][0]["text"])
    assert bp["ok"] is True
    assert bp["pdf_ok"] is True and Path(bp["output_pdf"]).is_file()
    assert bp["pptx_ok"] is True and Path(bp["output_pptx"]).is_file()
    assert bp["pptx_counts"]["bg_images"] == 1
    assert bp["pptx_counts"]["svg_vectors"] >= 6
    assert bp["pptx_text_coverage"] >= 0.95

    # 4. Run html_pdf_check.py on the generated vector-annotated PDF
    html_check = paths.SKILLS_DIR / "pack-modeling-core" / "math-modeling-orchestrator" / "modules" / "paper-figure-html" / "tools" / "html_pdf_check.py"
    chk_proc = runtime.run_python_script(html_check, [bp["output_pdf"]], cwd=ws, capture=True, timeout=60)
    assert chk_proc.returncode == 0, chk_proc.stdout + chk_proc.stderr

    # 5. Re-open PPTX directly with python-pptx and verify native editable layers + real OOXML sub/sup!
    from pptx import Presentation

    prs = Presentation(bp["output_pptx"])
    slide = prs.slides[0]
    pic_names = []
    all_texts = []
    baselines: set[str] = set()

    def _inspect(shapes):
        for sh in shapes:
            if sh.shape_type == 6:
                _inspect(sh.shapes)
            elif sh.shape_type == 13:
                pic_names.append(sh.name)
            if getattr(sh, "has_text_frame", False):
                t = (sh.text_frame.text or "").strip()
                if t:
                    all_texts.append(t)
                for para in sh.text_frame.paragraphs:
                    for run in para.runs:
                        rpr = run._r.find("{http://schemas.openxmlformats.org/drawingml/2006/main}rPr")
                        if rpr is not None and rpr.get("baseline"):
                            baselines.add(rpr.get("baseline"))

    _inspect(slide.shapes)
    joined = " | ".join(all_texts)
    assert "bg_image_0" in pic_names
    for expected_txt in ("农田温室气体排放机制与监测", "数据采集单元", "厌氧土壤层", "CH4", "CO2", "N2O", "NO3-"):
        assert expected_txt in joined, f"Missing '{expected_txt}' in PPTX textboxes: {joined}"
    assert "-25000" in baselines, f"Expected OOXML subscript baseline='-25000', got {baselines}"
    assert "30000" in baselines, f"Expected OOXML superscript baseline='30000', got {baselines}"

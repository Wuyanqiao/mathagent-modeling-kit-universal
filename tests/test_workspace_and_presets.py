"""Tests for 23 presets, confirmed intake workspace scaffolding, dual data/user_data paths, and vendor archive cleanup."""

from __future__ import annotations

import json
import sys
from pathlib import Path

TESTS_DIR = Path(__file__).resolve().parent
KIT_ROOT = TESTS_DIR.parent
for _p in (str(KIT_ROOT / "src"), str(TESTS_DIR)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from kit_test_support import make_confirmed_intake  # noqa: E402
from mathagent_kit import paths, runtime, workspace  # noqa: E402


def test_all_presets_map_to_valid_templates():
    assert len(workspace.PRESETS) >= 23
    for required in ("cumcm", "mcm", "huawei", "dongsansheng", "huashubei", "huazhong", "default-zh", "default-en", "mathorcup-docx", "apmcm-docx"):
        assert required in workspace.PRESETS

    for pid, spec in workspace.PRESETS.items():
        if spec["mode"] == "latex":
            tpl_dir = paths.LATEX_TEMPLATES_DIR / spec["latex_template"]
            assert tpl_dir.is_dir(), f"Preset {pid} missing template dir {tpl_dir}"
        else:
            prof = paths.DOCX_PROFILES_DIR / spec["docx_profile"]
            assert prof.is_file(), f"Preset {pid} missing docx profile {prof}"


def test_init_workspace_rejects_unconfirmed_or_incomplete_without_side_effects(tmp_path: Path):
    # Raw Python call with no intake must fail cleanly before creating anything
    ws_none = tmp_path / "ws_no_intake"
    res_none = workspace.init_workspace(ws_none)
    assert res_none["ok"] is False
    assert res_none.get("error")
    assert isinstance(res_none.get("intake"), dict)
    assert res_none["intake"].get("ready") is False
    assert not ws_none.exists()

    # Complete fields but confirmed=False must still be rejected with zero filesystem side effects
    ws_unconf = tmp_path / "ws_unconfirmed"
    unconf = make_confirmed_intake(tmp_path, preset="cumcm", title="未确认项目", confirmed=False)
    res_unconf = workspace.init_workspace(ws_unconf, intake=unconf)
    assert res_unconf["ok"] is False
    assert res_unconf.get("error")
    assert isinstance(res_unconf.get("intake"), dict)
    assert res_unconf["intake"].get("ready") is False
    assert not ws_unconf.exists()

    # figure_variants > 1 without explicit variant_targets must be rejected before creating anything
    ws_bad_var = tmp_path / "ws_bad_variants"
    bad_var = make_confirmed_intake(
        tmp_path,
        preset="cumcm",
        title="缺少目标图名",
        figure_types=["折线图", "热力图"],
        figure_variants=2,
        variant_targets=[],
        confirmed=True,
    )
    res_bad_var = workspace.init_workspace(ws_bad_var, intake=bad_var)
    assert res_bad_var["ok"] is False
    assert isinstance(res_bad_var.get("intake"), dict)
    assert not ws_bad_var.exists()


def test_init_workspace_copies_utils_templates_data_and_flags(tmp_path: Path):
    src_data = tmp_path / "external_data"
    src_data.mkdir()
    (src_data / "sample.csv").write_text("x,y\n1,2\n3,4\n", encoding="utf-8")

    ws = tmp_path / "contest_ws"
    intake_payload = make_confirmed_intake(
        preset="mathorcup-bigdata",
        title="测试大数据建模",
        data_source=src_data,
        fast_mode=True,
        problem_scope="1,2",
        figure_style="nature",
        diagram_engine="html",
        subagent_mode="parallel",
        figure_types=["折线图", "热力图"],
        figure_variants=2,
        variant_targets=["fig_q1_result"],
    )
    res = workspace.init_workspace(ws, intake=intake_payload)
    assert res["ok"] is True, res
    assert res["data_files_copied"] == 1
    assert (ws / "data" / "sample.csv").is_file()
    assert (ws / "_utils" / "screenshot_capture.py").is_file()
    assert (ws / "_utils" / "html_pdf_check.py").is_file()
    assert (ws / "_templates" / "tpl_roadmap.html").is_file()
    assert (ws / "_templates" / "themes.css").is_file()

    # Non-modeling legacy scripts must NOT leak into _utils
    assert not (ws / "_utils" / "patent_kit.py").exists()
    assert not (ws / "_utils" / "survey_clean.py").exists()
    assert not (ws / "_utils" / "humanities_review.py").exists()

    # No unsolicited optional pool or mandatory A/B directory created on init
    assert not (ws / "figures" / "_optional").exists()
    assert not (ws / "figures" / "_ab").exists()

    # Confirmed intake and top-level figure variant fields persisted in writing_spec.json
    spec = json.loads((ws / ".mh" / "writing_spec.json").read_text(encoding="utf-8"))
    assert spec["schema_version"] >= 3
    assert spec["fast_mode"] is True
    assert spec["bigdata"] is True
    assert spec["problem_scope"] == "1,2"
    assert spec["figure_style"] == "nature"
    assert spec["diagram_engine"] == "html"
    assert spec["subagent_mode"] == "parallel"
    assert spec["figure_types"] == ["折线图", "热力图"]
    assert spec["figure_variants"] == 2
    assert spec["variant_targets"] == ["fig_q1_result"]
    assert isinstance(spec.get("intake"), dict)
    assert spec["intake"]["confirmed"] is True
    assert spec["intake"]["preset"] == "mathorcup-bigdata"
    assert spec["intake"]["figure_types"] == ["折线图", "热力图"]
    assert spec["intake"]["figure_variants"] == 2
    assert spec["intake"]["variant_targets"] == ["fig_q1_result"]

    # Obsolete server/port, bonus pool, and mandatory A/B fields must be absent
    for removed_key in (
        "preview_port",
        "preview_url",
        "preview_mode",
        "auto_open_preview_on_artifact",
        "optional_figure_budget",
        "ab_diagram_mode",
    ):
        assert removed_key not in spec, f"Obsolete key '{removed_key}' still present in writing_spec.json"
    assert "preview_url" not in res
    assert "preview" not in res

    claude_txt = (ws / "CLAUDE.md").read_text(encoding="utf-8")
    assert "MH_FAST_MODE=1" in claude_txt
    assert "MH_BIGDATA=1" in claude_txt
    assert "MH_PROBLEM_SCOPE=1,2" in claude_txt
    assert "mma preview" not in claude_txt
    assert "pick-ab" not in claude_txt
    assert "list-optional" not in claude_txt


def test_data_profile_auto_detects_data_dir(tmp_path: Path):
    ws = tmp_path / "dp_ws"
    (ws / "data").mkdir(parents=True)
    (ws / "data" / "metrics.csv").write_text("id,val\n1,10.5\n2,20.3\n", encoding="utf-8")

    proc = runtime.run_python_script(
        paths.VENDOR_SCRIPTS_DIR / "data_profile.py",
        ["--out", "DATA_PROFILE.json"],
        cwd=ws,
        capture=True,
        timeout=30,
    )
    assert proc.returncode == 0, proc.stderr
    prof = json.loads((ws / "DATA_PROFILE.json").read_text(encoding="utf-8"))
    assert prof["_meta"]["n_files"] == 1
    assert prof["files"]["metrics.csv"]["total_rows"] == 2


def test_non_modeling_legacy_files_archived():
    assert not (paths.VENDOR_TOOLS_DIR / "humanities_review.py").exists()
    assert not (paths.VENDOR_TOOLS_DIR / "skill_instruction_guard.py").exists()
    assert not (paths.VENDOR_SCRIPTS_DIR / "patent_kit.py").exists()
    archive_dir = paths.VENDOR_DIR / "archive"
    if archive_dir.is_dir():
        assert (archive_dir / "README.md").is_file()
        assert (archive_dir / "tools" / "humanities_review.py").is_file()

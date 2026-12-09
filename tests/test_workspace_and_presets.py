"""Tests for 23 presets, workspace scaffolding, dual data/user_data paths, and vendor archive cleanup."""

from __future__ import annotations

import json
import sys
from pathlib import Path

KIT_ROOT = Path(__file__).resolve().parents[1]
if str(KIT_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(KIT_ROOT / "src"))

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


def test_init_workspace_copies_utils_templates_data_and_flags(tmp_path: Path):
    src_data = tmp_path / "external_data"
    src_data.mkdir()
    (src_data / "sample.csv").write_text("x,y\n1,2\n3,4\n", encoding="utf-8")

    ws = tmp_path / "contest_ws"
    res = workspace.init_workspace(
        ws,
        preset="mathorcup-bigdata",
        title="测试大数据建模",
        data_source=str(src_data),
        fast_mode=True,
        problem_scope="1,2",
        preview_mode="on_artifact",
    )
    assert res["ok"] is True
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

    # Spec v3 flags persisted and mirrored in CLAUDE.md
    spec = json.loads((ws / ".mh" / "writing_spec.json").read_text(encoding="utf-8"))
    assert spec["schema_version"] == 3
    assert spec["fast_mode"] is True
    assert spec["bigdata"] is True
    assert spec["problem_scope"] == "1,2"
    claude_txt = (ws / "CLAUDE.md").read_text(encoding="utf-8")
    assert "MH_FAST_MODE=1" in claude_txt
    assert "MH_BIGDATA=1" in claude_txt
    assert "MH_PROBLEM_SCOPE=1,2" in claude_txt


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

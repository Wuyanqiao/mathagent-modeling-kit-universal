"""Modus integration tests for the embedded kit's virtual LaTeX fonts."""

import hashlib
import json
from pathlib import Path
import sys

import pytest

KIT = Path(__file__).resolve().parents[2] / "packages" / "mathagent-kit"
sys.path[:0] = [str(KIT / "src"), str(KIT / "tests")]
from kit_test_support import init_confirmed_workspace
from mathagent_kit import paths, template_fonts, workspace

LATEX = KIT / "templates" / "latex"
POOL = LATEX / "_shared_fonts"
MANIFEST = json.loads((POOL / "font_manifest.json").read_text(encoding="utf-8"))


@pytest.fixture(autouse=True)
def embedded_templates(monkeypatch):
    monkeypatch.setattr(paths, "LATEX_TEMPLATES_DIR", LATEX)


@pytest.mark.parametrize("preset", [
    "cumcm", "huazhong", "wuyi", "shuweibei", "changsanjiao", "diangongbei",
])
def test_workspace_materializes_exact_fonts(tmp_path, preset):
    prefix = workspace.PRESETS[preset]["latex_template"] + "/"
    expected = {k: v for k, v in MANIFEST.items() if k.startswith(prefix)}
    assert expected
    ws = tmp_path / preset
    init_confirmed_workspace(ws, preset=preset, copy_utils=False)
    paper = ws / "paper"
    for name, entry in expected.items():
        target = paper / name.removeprefix(prefix)
        assert not (LATEX / name).exists()
        assert not target.samefile(POOL / entry["filename"])
        assert hashlib.sha256(target.read_bytes()).hexdigest() == entry["sha256"]
    assert not (paper / "_shared_fonts").exists()
    assert not (paper / "font_manifest.json").exists()


def test_reinit_repairs_missing_font_and_preserves_user_copy(tmp_path):
    ws = tmp_path / "contest"
    init_confirmed_workspace(ws, copy_utils=False)
    kai, sun = ws / "paper/simkai.ttf", ws / "paper/simsun.ttc"
    kai.write_bytes(b"custom")
    sun.unlink()
    init_confirmed_workspace(ws, copy_utils=False)
    assert kai.read_bytes() == b"custom"
    assert hashlib.sha256(sun.read_bytes()).hexdigest() == MANIFEST["zh/cumcm/simsun.ttc"]["sha256"]


def test_nonshared_template_keeps_its_own_fonts(tmp_path):
    init_confirmed_workspace(tmp_path / "project", preset="huawei", copy_utils=False)
    paper = tmp_path / "project" / "paper"
    assert (paper / "simsun.ttf").read_bytes() == (LATEX / "zh/huawei/simsun.ttf").read_bytes()
    assert not (paper / "simsun.ttc").exists()


@pytest.mark.parametrize("name", ["zh/test/x.ttf", "zh/test/../x.ttf"])
def test_invalid_pool_cannot_supply_files(tmp_path, name):
    pool = tmp_path / "_shared_fonts"
    pool.mkdir()
    digest = "0" * 64
    entry = {"sha256": digest, "filename": digest + ".ttf"}
    (pool / entry["filename"]).write_bytes(b"corrupted")
    (pool / "font_manifest.json").write_text(json.dumps({name: entry}), encoding="utf8")
    with pytest.raises(ValueError, match="Invalid shared font|integrity check"):
        list(template_fonts.shared_fonts(tmp_path, tmp_path / "zh/test"))

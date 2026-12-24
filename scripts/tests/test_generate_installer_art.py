"""Check both the distributed images and the standalone Pillow generator."""

import json
from pathlib import Path
import runpy
from struct import unpack_from
import subprocess
import sys

from PIL import Image, ImageFont
import pytest

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts/generate-installer-art.py"
DESKTOP = ROOT / "apps/desktop"
BUILD = DESKTOP / "build"
SIZES = {
    "installer-sidebar.bmp": (164, 314),
    "installer-header.bmp": (150, 57),
    "dmg-background.png": (660, 420),
    "dmg-background@2x.png": (1320, 840),
}


@pytest.fixture(scope="module")
def generated(tmp_path_factory):
    output = tmp_path_factory.mktemp("installer") / "build"
    subprocess.run([sys.executable, str(SCRIPT), "--output-dir", str(output)], check=True)
    assert {p.name for p in output.iterdir()} == SIZES.keys()
    return output


@pytest.mark.parametrize("name,size", SIZES.items())
def test_artwork(generated, name, size):
    for directory in (generated, BUILD):
        path = directory / name
        with Image.open(path) as image:
            assert image.size == size
            if path.suffix == ".bmp":
                assert image.format == "BMP" and image.mode == "RGB"
                # BITMAPINFOHEADER: biBitCount and biCompression (BI_RGB).
                assert unpack_from("<HI", path.read_bytes(), 28) == (24, 0)
            else:
                assert image.format == "PNG" and image.mode in ("RGB", "RGBA")
            image.load()
            assert image.getcolors(maxcolors=128) is None


def test_retina_downsample_and_labels(generated):
    with Image.open(generated / "dmg-background@2x.png") as retina, \
            Image.open(generated / "dmg-background.png") as standard:
        assert standard.tobytes() == retina.resize(standard.size, Image.Resampling.LANCZOS).tobytes()
        for x in (180, 480):
            # No baked-in icons or text where Finder supplies the file and label.
            assert standard.crop((x - 50, 170, x + 50, 315)).getextrema()[0][0] > 190
        for y in (358, 383):
            assert standard.crop((200, y - 9, 460, y + 9)).getextrema()[0][0] < 120


def test_rejects_font_with_visible_missing_glyphs(monkeypatch):
    art = runpy.run_path(str(SCRIPT))
    replacement = ImageFont.load_default().getmask("X")

    class MissingGlyphFont:
        def getmask(self, character):
            return replacement

    monkeypatch.setattr(ImageFont, "truetype", lambda *args, **kwargs: MissingGlyphFont())
    with pytest.raises(RuntimeError, match="No installed font"):
        art["hint_font"](art["ZH"], 30)


@pytest.fixture(scope="module")
def config():
    source = "import config from './electron-builder.config.mjs'; console.log(JSON.stringify(config))"
    return json.loads(subprocess.check_output(["node", "--input-type=module", "-e", source], cwd=DESKTOP))


def test_assisted_installer_config(config):
    nsis = config["nsis"]
    expected = {
        "artifactName": "Modus-Setup-${version}-win-${arch}.${ext}",
        "include": "build/installer.nsh",
        "installerSidebar": "build/installer-sidebar.bmp",
        "uninstallerSidebar": "build/installer-sidebar.bmp",
        "installerHeader": "build/installer-header.bmp",
        "installerLanguages": ["zh_CN", "en_US"],
        "displayLanguageSelector": False,
        "oneClick": False,
        "perMachine": False,
        "allowToChangeInstallationDirectory": True,
        "createDesktopShortcut": True,
        "createStartMenuShortcut": True,
        "shortcutName": "Modus",
        "uninstallDisplayName": "Modus",
        "deleteAppDataOnUninstall": False,
        "runAfterFinish": True,
    }
    assert {k: nsis[k] for k in expected} == expected
    for key in ("include", "installerSidebar", "uninstallerSidebar", "installerHeader"):
        assert (DESKTOP / nsis[key]).is_file()
    include = (DESKTOP / nsis["include"]).read_text(encoding="utf-8-sig")
    assert "立即启动 MODUS" in include and "Launch MODUS now" in include
    assert "!macro customFinishPage" not in include
    assert "StrCpy $INSTDIR" not in include


def test_finder_layout(config):
    dmg = config["dmg"]
    assert dmg["artifactName"] == "Modus-${version}-mac-${arch}.${ext}"
    assert dmg["background"] == "build/dmg-background.png"
    background = DESKTOP / dmg["background"]
    assert background.is_file() and background.with_name("dmg-background@2x.png").is_file()
    assert dmg["window"] == {"width": 660, "height": 420}
    assert dmg["iconSize"] == 108
    assert dmg["contents"] == [
        {"x": 180, "y": 220, "type": "file"},
        {"x": 480, "y": 220, "type": "link", "path": "/Applications"},
    ]

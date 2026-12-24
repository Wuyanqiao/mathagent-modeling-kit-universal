"""Decode every platform frame, including ICNS sizes Pillow may group as retina variants."""

from io import BytesIO
from pathlib import Path
from struct import unpack_from

from PIL import Image

DESKTOP = Path(__file__).resolve().parents[2] / "apps" / "desktop"
BUILD = DESKTOP / "build"
BRANDING = DESKTOP / "resources" / "branding"


def test_windows_icon():
    icon = BUILD / "icon.ico"
    assert icon.read_bytes()[:6] == b"\x00\x00\x01\x00\x07\x00"
    with Image.open(icon) as ico:
        sizes = {(n, n) for n in (16, 24, 32, 48, 64, 128, 256)}
        assert ico.info["sizes"] == sizes
        for size in sizes:
            assert ico.ico.getimage(size).size == size


def test_macos_icon():
    data = (BUILD / "icon.icns").read_bytes()
    assert unpack_from(">4sI", data) == (b"icns", len(data))
    offset = 8
    for power, tag in enumerate((b"icp4", b"icp5", b"icp6", b"ic07", b"ic08", b"ic09", b"ic10"), 4):
        name, length = unpack_from(">4sI", data, offset)
        assert name == tag
        with Image.open(BytesIO(data[offset + 8:offset + length])) as png:
            assert png.format == "PNG"
            assert png.size == (2**power, 2**power)
            png.verify()
        offset += length
    assert offset == len(data)


def test_macos_tray_templates():
    with Image.open(BRANDING / "chameleon-blue.png") as mascot:
        silhouette = mascot.getchannel("A")
    for size, suffix in ((16, ""), (32, "@2x")):
        with Image.open(BRANDING / f"tray-icon-macTemplate{suffix}.png") as image:
            assert image.format == "PNG" and image.mode == "RGBA"
            assert image.size == (size, size)
            assert image.getextrema() == ((0, 0), (0, 0), (0, 0), (0, 255))
            alpha = silhouette.resize(image.size, Image.Resampling.LANCZOS)
            assert image.getchannel("A").tobytes() == alpha.tobytes()


def test_desktop_pngs():
    for path, size in {
        BUILD / "icon.png": (512, 512),
        BRANDING / "app-icon.png": (512, 512),
        BRANDING / "tray-icon.png": (32, 32),
        BRANDING / "chameleon-blue.png": (512, 512),
        BRANDING / "modus-wordmark.png": (1024, 291),
    }.items():
        with Image.open(path) as image:
            assert image.format == "PNG"
            assert image.size == size
            image.verify()

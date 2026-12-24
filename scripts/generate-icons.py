#!/usr/bin/env python3
# /// script
# dependencies = ["Pillow>=9.1"]
# ///
"""Rebuild Modus desktop assets with Python and Pillow, or uv run scripts/generate-icons.py."""

from io import BytesIO
from pathlib import Path
from struct import pack

from PIL import Image, ImageOps

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "logo"
BUILD = ROOT / "apps" / "desktop" / "build"
BRANDING = ROOT / "apps" / "desktop" / "resources" / "branding"
ICO_SIZES = (16, 24, 32, 48, 64, 128, 256)
ICNS_SIZES = {
    b"icp4": 16,
    b"icp5": 32,
    b"icp6": 64,
    b"ic07": 128,
    b"ic08": 256,
    b"ic09": 512,
    b"ic10": 1024,
}


def read_source(name: str) -> Image.Image:
    with Image.open(SOURCE / name) as source:
        image = source.convert("RGBA")
    image.info.clear()
    return image


def png(image: Image.Image) -> bytes:
    buffer = BytesIO()
    image.save(buffer, format="PNG", optimize=True)
    return buffer.getvalue()


def icns_chunk(tag: bytes, data: bytes) -> bytes:
    # Both the outer container and each image count their own 8-byte header.
    return pack(">4sI", tag, 8 + len(data)) + data


def main() -> None:
    icon = read_source("icon.png")
    if icon.width != icon.height or icon.width < max(ICNS_SIZES.values()):
        raise ValueError("logo/icon.png must be square and at least 1024 pixels wide")

    # Trim the transparent margins for UI layout, retaining the OS icon's canvas.
    mascot = read_source("logo.png")
    mascot = ImageOps.pad(mascot.crop(mascot.getbbox()), (512, 512), Image.Resampling.LANCZOS)
    wordmark = read_source("Modus 标识.png")
    wordmark = wordmark.crop(wordmark.getbbox())
    wordmark.thumbnail((1024, 1024), Image.Resampling.LANCZOS)

    BUILD.mkdir(parents=True, exist_ok=True)
    BRANDING.mkdir(parents=True, exist_ok=True)
    icon.save(BUILD / "icon.ico", sizes=[(n, n) for n in ICO_SIZES])

    frames = {
        size: png(icon.resize((size, size), Image.Resampling.LANCZOS))
        for size in ICNS_SIZES.values()
    }
    chunks = b"".join(icns_chunk(tag, frames[size]) for tag, size in ICNS_SIZES.items())
    (BUILD / "icon.icns").write_bytes(icns_chunk(b"icns", chunks))
    (BUILD / "icon.png").write_bytes(frames[512])
    (BRANDING / "tray-icon.png").write_bytes(frames[32])
    # AppKit tints the silhouette from its alpha channel, including the Retina frame.
    for size, suffix in ((16, ""), (32, "@2x")):
        template = Image.new("RGBA", (size, size))
        template.putalpha(mascot.getchannel("A").resize(template.size, Image.Resampling.LANCZOS))
        (BRANDING / f"tray-icon-macTemplate{suffix}.png").write_bytes(png(template))
    (BRANDING / "app-icon.png").write_bytes(frames[512])
    (BRANDING / "chameleon-blue.png").write_bytes(png(mascot))
    (BRANDING / "modus-wordmark.png").write_bytes(png(wordmark))


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
# /// script
# dependencies = ["Pillow>=9.1"]
# ///
"""Render the NSIS bitmaps and Finder backgrounds from the original Modus marks."""

import argparse
from pathlib import Path

from PIL import Image, ImageChops, ImageColor, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "logo"
BUILD = ROOT / "apps" / "desktop" / "build"
BLUE = "#1F64FF"
ICE = "#97B9FF"
ZH = "将 MODUS 拖到「应用程序」完成安装"
EN = "Drag MODUS into Applications to install"
LANCZOS = Image.Resampling.LANCZOS


def hint_font(text: str, size: int) -> ImageFont.FreeTypeFont:
    # Pillow searches the platform font directories for bare filenames. Noto's
    # Simplified Chinese face is index 2 in the standard pan-CJK collection.
    candidates = [
        ("msyh.ttc", 0), ("msyhbd.ttc", 0), ("simhei.ttf", 0),
        ("PingFang.ttc", 0), ("Hiragino Sans GB.ttc", 0),
        ("NotoSansCJK-Regular.ttc", 2), ("NotoSansCJK-Regular.ttc", 0),
        ("NotoSansCJKsc-Regular.otf", 0), ("DejaVuSans.ttf", 0),
        # The repository's embedded template covers minimal CI images without CJK fonts.
        (ROOT / "packages/mathagent-kit/templates/latex/zh/huawei/simsun.ttf", 0),
    ]
    for path, index in candidates:
        try:
            font = ImageFont.truetype(str(path), size, index=index)
        except OSError:
            continue
        # A missing glyph can have both ink and a positive advance. Compare the
        # actual bitmap with FreeType's .notdef for an unassigned code point.
        missing = bytes(font.getmask("\u0378"))
        glyphs = (font.getmask(c) for c in set(text) if not c.isspace())
        if all(glyph.getbbox() and bytes(glyph) != missing for glyph in glyphs):
            return font
    raise RuntimeError(f"No installed font covers {text!r}. Try Microsoft YaHei or Noto Sans CJK.")


def gradient(size: tuple[int, int], *colors: str) -> Image.Image:
    """Interpolate evenly spaced color stops vertically."""
    strip = Image.new("RGB", (1, size[1]))
    stops = [ImageColor.getrgb(color) for color in colors]
    for y in range(size[1]):
        position = y * (len(stops) - 1) / (size[1] - 1)
        i = min(int(position), len(stops) - 2)
        strip.putpixel((0, y), tuple(round(a + (b - a) * (position - i))
                                     for a, b in zip(stops[i], stops[i + 1])))
    return strip.resize(size)


def ribbon(image, scale, top, bottom, color, opacity):
    """A translucent band bounded by two cubic Bézier curves in layout coordinates."""
    def curve(points):
        for step in range(129):
            t = step / 128
            u = 1 - t
            yield tuple(round(scale * (u**3*a + 3*u*u*t*b + 3*u*t*t*c + t**3*d))
                        for a, b, c, d in zip(*points))

    outline = [*curve(top), *curve(bottom[::-1])]
    mask = Image.new("L", image.size)
    ImageDraw.Draw(mask).polygon(outline, opacity)
    # Keep a defined crest and let the body of each wave dissolve into the ice.
    _, start, _, end = mask.getbbox()
    fade = Image.linear_gradient("L").resize((image.width, end - start))
    fade = fade.point(lambda value: 255 - value * 0.84)
    mask.paste(ImageChops.multiply(mask.crop((0, start, image.width, end)), fade), (0, start))
    mask = mask.filter(ImageFilter.GaussianBlur(0.55 * scale))
    image.paste(ImageColor.getrgb(color), (0, 0, *image.size), mask)


def mark(image, alpha, x, y, width):
    height = round(width * alpha.height / alpha.width)
    mask = alpha.resize((width, height), LANCZOS)
    left, top = x - width // 2, y - height // 2
    image.paste(ImageColor.getrgb(BLUE), (left, top, left + width, top + height), mask)


def sidebar(mascot, lettering):
    s = 3
    image = gradient((164*s, 314*s), "#F7FAFF", "#E6F0FF", "#D2E4FF")
    ribbon(image, s, [(-5, 219), (56, 218), (102, 306), (170, 258)],
           [(-5, 271), (54, 299), (125, 308), (170, 258)], ICE, 61)
    ribbon(image, s, [(-5, 270), (54, 284), (99, 209), (170, 226)],
           [(-5, 270), (45, 310), (123, 264), (170, 241)], BLUE, 48)
    ribbon(image, s, [(-5, 277), (66, 294), (110, 237), (170, 237)],
           [(-5, 304), (75, 319), (128, 250), (170, 237)], "#FFFFFF", 115)
    ribbon(image, s, [(-5, 244), (52, 250), (77, 300), (170, 265)],
           [(-5, 264), (37, 257), (105, 336), (170, 265)], BLUE, 27)
    mark(image, mascot, 82*s, 103*s, 96*s)
    mark(image, lettering, 82*s, 176*s, 112*s)
    ImageDraw.Draw(image).rounded_rectangle((61*s, 299*s, 103*s, 301*s-1), s, fill=BLUE)
    return image.resize((164, 314), LANCZOS)


def header(lettering):
    s = 3
    image = gradient((57*s, 150*s), "#FFFFFF", "#F2F7FF").transpose(Image.Transpose.TRANSPOSE)
    mark(image, lettering, image.width // 2, image.height // 2, 110*s)
    return image.resize((150, 57), LANCZOS)


def dmg_background(lockup):
    s = 2
    image = gradient((660*s, 420*s), "#F7FAFF", "#EAF1FF", "#DCE8FF")
    ribbon(image, s, [(310, 112), (455, 154), (548, -20), (670, 21)],
           [(310, 112), (470, 171), (568, 33), (670, 54)], ICE, 69)
    ribbon(image, s, [(383, 120), (537, 126), (544, 23), (670, 40)],
           [(383, 120), (534, 143), (593, 68), (670, 90)], BLUE, 27)
    ribbon(image, s, [(349, 75), (469, 101), (556, 111), (670, 37)],
           [(349, 75), (462, 113), (556, 165), (670, 86)], "#FFFFFF", 97)
    ribbon(image, s, [(-5, 295), (106, 293), (131, 424), (308, 424)],
           [(-5, 365), (98, 334), (130, 429), (308, 424)], ICE, 67)
    ribbon(image, s, [(-5, 324), (94, 310), (152, 423), (260, 424)],
           [(-5, 375), (96, 332), (132, 432), (260, 424)], BLUE, 23)
    ribbon(image, s, [(-5, 383), (65, 305), (155, 326), (223, 346)],
           [(-5, 427), (59, 343), (138, 325), (223, 346)], "#FFFFFF", 109)
    mark(image, lockup, 330*s, 64*s, 226*s)

    # The cards end above Finder's filename labels. Keep the icons themselves live.
    cards = [((x-63)*s, 157*s, (x+63)*s, 283*s) for x in (180, 480)]
    shadow = Image.new("L", image.size)
    for box in cards:
        ImageDraw.Draw(shadow).rounded_rectangle(box, 30*s, fill=23)
    shadow = ImageChops.offset(shadow.filter(ImageFilter.GaussianBlur(9*s)), 0, 5*s)
    image.paste((55, 111, 209), (0, 0, *image.size), shadow)
    # Supersample just the hard vector edges for the native Retina image.
    shapes = Image.new("RGBA", (image.width * 2, image.height * 2))
    draw = ImageDraw.Draw(shapes)
    for box in cards:
        draw.rounded_rectangle(tuple(v*2 for v in box), 60*s, fill=(255, 255, 255, 165),
                               outline="white", width=2*s)
    k = 2*s
    draw.rounded_rectangle((293*k, 202*k, 367*k, 238*k), 18*k, fill=BLUE)
    draw.line((314*k, 220*k, 345*k, 220*k), fill="white", width=3*k)
    draw.line([(336*k, 211*k), (345*k, 220*k), (336*k, 229*k)], "white", 3*k, joint="curve")
    shapes = shapes.resize(image.size, LANCZOS)
    image.paste(shapes, mask=shapes)

    draw = ImageDraw.Draw(image)
    for text, size, y, color in [(ZH, 15, 358, "#203E77"), (EN, 13, 383, "#47628F")]:
        font = hint_font(text, size*s)
        left, top, right, bottom = draw.textbbox((0, 0), text, font=font)
        draw.text((330*s - (right+left)//2, y*s - (top+bottom)//2), text, color, font=font)
    return image


def generate(output: Path) -> None:
    with Image.open(SOURCE / "logo.png") as source:
        mascot = source.getchannel("A")
        mascot = mascot.crop(mascot.getbbox())
    with Image.open(SOURCE / "Modus 标识.png") as source:
        lockup = source.getchannel("A")
        # Isolate MODUS between the mascot and the tagline on the original canvas.
        lettering = lockup.crop((1280, 0, lockup.width, 650))
        lettering = lettering.crop(lettering.getbbox())
        lockup = lockup.crop(lockup.getbbox())

    retina = dmg_background(lockup)
    output.mkdir(parents=True, exist_ok=True)
    # Saving RGB directly produces uncompressed 24-bit BI_RGB for MUI2.
    sidebar(mascot, lettering).save(output / "installer-sidebar.bmp")
    header(lettering).save(output / "installer-header.bmp")
    retina.save(output / "dmg-background@2x.png", optimize=True)
    retina.resize((660, 420), LANCZOS).save(output / "dmg-background.png", optimize=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=BUILD)
    generate(parser.parse_args().output_dir)

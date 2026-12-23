"""Read a figure back from a typeset paper at its physical placement.

The caller supplies the complete approved PDF box, including white margins.
The comparison allows a one-pixel antialiasing fringe. It deliberately does
not search for a nearby match, stretch the crop or trim away overlaid text.
"""

from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path

from .optics import _add, _passed, _MIN_PT

_MM = 72 / 25.4
_DPI = 216
_PX = _DPI / 25.4


def _sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def _bounds(box_mm, sheet):
    import fitz

    if (
        not isinstance(box_mm, (tuple, list))
        or len(box_mm) != 4
        or not all(type(n) in (float, int) and math.isfinite(n) for n in box_mm)
    ):
        raise ValueError("按印刷页左上角起算，提供完整图框 [x0,y0,x1,y1]，单位毫米。")
    box = fitz.Rect(*(v * _MM for v in box_mm))
    if box.is_empty or box.is_infinite or not (sheet.rect + (-0.01, -0.01, 0.01, 0.01)).contains(box):
        raise ValueError("落版框无效或超出论文页面。")
    box &= sheet.rect
    w, h = box.width / _MM, box.height / _MM
    if min(w, h) < 1 or max(w, h) > 1000 or w * h * _PX**2 > 10_000_000:
        raise ValueError("落版框尺寸异常，检查毫米与点的换算。")
    return box


def _min_pt(page, box):
    # Text extraction uses unrotated coordinates, pixmap clipping uses display coordinates.
    blocks = page.get_text("dict", flags=0, clip=box * page.derotation_matrix)["blocks"]
    return min(
        (
            s["size"]
            for b in blocks
            for line in b.get("lines", [])
            for s in line["spans"]
            if s["text"].strip()
        ),
        default=None,
    )


def _typography(sheet, box, approved, sx, sy, issues):
    import fitz

    size = _min_pt(approved, approved.rect)
    projected = size * min(sx, sy) if size is not None else None
    observed = _min_pt(sheet, box)
    if observed is None or projected is None:
        _add(issues, "unmeasured_type", "转曲或位图无法直接量取字号，请按 100% 纸面宽度核对。", "warning")
    if any(pt is not None and pt < _MIN_PT - 0.02 for pt in (projected, observed)):
        _add(issues, "small_type", "缩放后存在小于 6 pt 的文字，请按实际栏宽重新排图。")
    # A large raster covering the figure often signals flattening during typesetting.
    dpi = []
    for image in sheet.get_image_info():
        rect = fitz.Rect(image["bbox"]) * sheet.rotation_matrix
        if (box & rect).get_area() > box.get_area() * 0.8:
            width, height = image["width"], image["height"]
            if sheet.rotation in (90, 270):
                width, height = height, width
            dpi.append(min(width / rect.width, height / rect.height) * 72)
    if dpi and min(dpi) < 299:
        _add(issues, "low_dpi", "覆盖图框的位图低于 300 dpi，检查论文编译或导出时的压缩。")
    return dict(projected_min_pt=projected, observed_min_pt=observed, raster_dpi=min(dpi, default=None))


def _missing(a, b):
    """Dark marks in a absent from b, including channel changes and small local losses."""
    import numpy as np
    from PIL import ImageChops, ImageFilter

    delta = ImageChops.subtract(b.filter(ImageFilter.MinFilter(3)), a)
    mask = np.asarray(delta).max(axis=2) > 40
    ink = int(np.count_nonzero(np.asarray(a).min(axis=2) < 215))
    count = int(mask.sum())
    # Count overlapping ~3 mm tiles so a missing tick label remains visible
    # in the statistics even on a dense map. Include partial edge tiles.
    step = round(1.5 * _PX)
    strips = np.add.reduceat(mask, np.arange(0, mask.shape[0], step), axis=0)
    blocks = np.add.reduceat(strips, np.arange(0, mask.shape[1], step), axis=1)
    blocks = np.pad(blocks, ((0, 1), (0, 1)))
    sums = blocks[:-1, :-1] + blocks[:-1, 1:] + blocks[1:, :-1] + blocks[1:, 1:]
    row, col = np.unravel_index(sums.argmax(), sums.shape)
    return dict(
        pixels=count,
        fraction=count / max(1, ink),
        peak_px=int(sums.max()),
        tile_xy_mm=[round(float(v * step / _PX), 2) for v in (col, row)] if count else None,
    )


def _compare(sheet, box, approved, sx, sy, issues):
    import fitz
    from PIL import Image

    clip = sheet.get_pixmap(dpi=_DPI, clip=box, colorspace=fitz.csRGB, alpha=False)
    actual = Image.frombytes("RGB", (clip.width, clip.height), clip.samples)
    # Match the fractional origin of the paper's pixel grid, including its
    # rounding at the clip boundaries. Keep the paper pixels unmodified.
    d = _DPI / 72
    transform = fitz.Matrix(sx * d, 0, 0, sy * d, box.x0 * d, box.y0 * d)
    pix = approved.get_pixmap(matrix=transform, colorspace=fitz.csRGB, alpha=False)
    expected = Image.new("RGB", actual.size, "white")
    expected.paste(
        Image.frombytes("RGB", (pix.width, pix.height), pix.samples), (pix.x - clip.x, pix.y - clip.y)
    )
    if all(hi - lo < 15 for lo, hi in expected.getextrema()):
        _add(issues, "blank_reference", "获批原图接近空白，无法验证。")
    if all(hi - lo < 15 for lo, hi in actual.getextrema()):
        _add(issues, "blank_crop", "实际图框接近空白，核查页码、坐标和插图。")
    missing, extra = _missing(expected, actual), _missing(actual, expected)
    for code, values, message in (
        ("ink_missing", missing, "纸面缺少原图墨迹，检查裁切、覆盖或图框位置。"),
        ("ink_extra", extra, "纸面出现额外墨迹，检查图文叠压、换图或颜色改变。"),
    ):
        if values["peak_px"] >= 24 or (values["pixels"] >= 24 and values["fraction"] > 0.01):
            _add(issues, code, message, tile_xy_mm=values["tile_xy_mm"])
    return actual, dict(missing=missing, extra=extra)


def check(paper, reference, stem, *, page, box_mm) -> dict:
    """Compare a 1-based PDF page to an approved one-page PDF.

    box_mm = [left, top, right, bottom] on the displayed page. Use a fresh
    local output prefix stem for the color, grayscale and machine proofs.
    """
    import fitz

    paper, reference = Path(paper), Path(reference)
    inputs = dict(paper=_sha(paper), reference=_sha(reference))
    if inputs["paper"] == inputs["reference"]:
        raise ValueError("论文 PDF 与获批图内容相同，请使用排版后的论文。")
    issues = []
    with fitz.open(paper) as book, fitz.open(reference) as ref:
        if not all(d.is_pdf and not d.needs_pass for d in (book, ref)) or len(ref) != 1:
            raise ValueError("请提供可读的论文 PDF 和单页获批 PDF。")
        if type(page) is not int or not 1 <= page <= len(book):
            raise ValueError("页码从 1 起，且不能超过论文页数。")
        sheet, approved = book[page - 1], ref[0]
        box = _bounds(box_mm, sheet)
        sx, sy = box.width / approved.rect.width, box.height / approved.rect.height
        if abs(sx / sy - 1) > 0.01:
            _add(issues, "distortion", "横纵缩放比例相差超过 1%，核对图框并锁定纵横比。")
        typography = _typography(sheet, box, approved, sx, sy, issues)
        image, ink = _compare(sheet, box, approved, sx, sy, issues)
    if inputs != dict(paper=_sha(paper), reference=_sha(reference)):
        raise ValueError("落版回读期间文件变化，请重新核对。")
    metrics = dict(
        page=page,
        box_mm=list(box_mm),
        width_mm=box.width / _MM,
        height_mm=box.height / _MM,
        scale_x=sx,
        scale_y=sy,
        proof_dpi=_DPI,
        **typography,
        **ink,
    )
    files = {
        k: str(stem) + ext
        for k, ext in (("png", ".png"), ("gray", ".gray.png"), ("report", ".printed.json"))
    }
    Path(stem).parent.mkdir(parents=True, exist_ok=True)
    for key, proof in (("png", image), ("gray", image.convert("L"))):
        with Path(files[key]).open("xb") as f:
            proof.save(f, format="PNG", dpi=(_DPI, _DPI))
    result = dict(
        ok=_passed(issues),
        issues=issues,
        metrics=metrics,
        files=files,
        inputs=inputs,
        sha256={k: _sha(Path(files[k])) for k in ("png", "gray")},
        review_required=True,
        next="按实际尺寸核对彩色与灰度图、图注和相邻正文。墨迹比较容许一像素差异，不能排除小符号丢失或语义错误。异常位置从图框左上角按毫米量取。",
    )
    with Path(files["report"]).open("x", encoding="utf-8") as f:
        json.dump(result, f, allow_nan=False, ensure_ascii=False, indent=2)
    return result

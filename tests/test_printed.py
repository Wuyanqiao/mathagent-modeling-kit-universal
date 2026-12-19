"""Compare rendered paper crops, not just the source figure or extracted text."""

import hashlib
import json
from pathlib import Path

import fitz
from PIL import Image
import pytest

from kit_test_support import init_confirmed_workspace
from mathagent_kit import printed

MM = 72 / 25.4


def sheet(tmp_path, *, width=100, height=50, fault=None):
    source, paper = tmp_path / "source.pdf", tmp_path / "paper.pdf"
    with fitz.open() as doc:
        f = doc.new_page(width=100 * MM, height=50 * MM)
        f.insert_text((13, 16), "x 20", fontsize=8)
        f.draw_rect((20, 56, 258, 118), fill=(0.12, 0.58, 0.44), color=None)
        doc.save(source)

    bounds = [22.65, 70.39, 22.65 + width, 70.39 + height]
    box = fitz.Rect(*(v * MM for v in bounds))
    with fitz.open(source) as ref, fitz.open() as pdf:
        pdf.new_page()
        p = pdf.new_page()
        p.insert_text((72, 78), "Results", fontsize=12)
        if fault == "rotated":
            p.set_rotation(180)
            box = box * p.derotation_matrix
        if fault == "raster":
            p.insert_image(box, pixmap=ref[0].get_pixmap(dpi=100))
        else:
            p.show_pdf_page(box, ref, 0, keep_proportion=False, rotate=p.rotation)
        x, y = box.x0, box.y0
        if fault == "missing":
            # The PDF still contains the label; a small opaque patch hides only its digits.
            p.draw_rect((x + 19, y + 9, x + 29, y + 18), color=None, fill=(1, 1, 1))
        elif fault == "extra":
            p.insert_text((x + 30, y + 30), "Overlap", fontsize=10)
        elif fault == "recolor":
            p.draw_rect((x + 35, y + 60, x + 55, y + 80), color=None, fill=(0.64, 0.26, 0.79))
        pdf.save(paper)
    return paper, source, bounds


def codes(result):
    return {issue["code"] for issue in result["issues"]}


@pytest.mark.parametrize("rotation", [None, "rotated"])
def test_source_matched_and_paper_pixels_preserved(tmp_path, rotation):
    paper, source, box = sheet(tmp_path, fault=rotation)
    r = printed.check(paper, source, tmp_path / "good", page=2, box_mm=box)
    assert r["ok"] and r["review_required"]
    m = r["metrics"]
    assert m["width_mm"] == pytest.approx(100)
    assert m["height_mm"] == pytest.approx(50)
    assert m["projected_min_pt"] == pytest.approx(8)
    assert m["observed_min_pt"] == pytest.approx(8)
    assert m["missing"]["pixels"] == m["extra"]["pixels"] == 0
    assert json.loads(Path(r["files"]["report"]).read_text(encoding="utf8")) == r
    assert r["inputs"]["paper"] == hashlib.sha256(paper.read_bytes()).hexdigest()
    with fitz.open(paper) as pdf, Image.open(r["files"]["png"]) as img, Image.open(
        r["files"]["gray"]
    ) as gray:
        pix = pdf[1].get_pixmap(dpi=m["proof_dpi"], clip=fitz.Rect(*(v * MM for v in box)))
        assert pix.samples == img.tobytes()
        assert gray.mode == "L" and gray.tobytes() == img.convert("L").tobytes()


@pytest.mark.parametrize(
    "fault,code",
    [
        ("missing", "ink_missing"),
        ("extra", "ink_extra"),
        ("recolor", "ink_extra"),
        ("raster", "low_dpi"),
    ],
)
def test_overlay_hidden_label_and_flattened_image(tmp_path, fault, code):
    paper, source, box = sheet(tmp_path, fault=fault)
    r = printed.check(paper, source, tmp_path / "bad", page=2, box_mm=box)
    assert not r["ok"] and code in codes(r)
    assert Path(r["files"]["gray"]).exists()
    if fault == "missing":
        assert r["metrics"]["missing"]["fraction"] < 0.01
        assert r["metrics"]["missing"]["peak_px"] > 24
    if fault == "raster":
        assert r["metrics"]["observed_min_pt"] is None
        assert "unmeasured_type" in codes(r)


def test_scale_and_stretch_use_physical_units(tmp_path):
    paper, source, box = sheet(tmp_path, width=60, height=31)
    r = printed.check(paper, source, tmp_path / "small", page=2, box_mm=box)
    assert not r["ok"] and {"distortion", "small_type"} <= codes(r)
    assert r["metrics"]["projected_min_pt"] == pytest.approx(4.8)
    assert r["metrics"]["scale_y"] == pytest.approx(0.62)


def test_wrong_placement_and_input_bounds(tmp_path):
    paper, source, box = sheet(tmp_path)
    stem = tmp_path / "proof"
    assert "blank_crop" in codes(printed.check(paper, source, stem, page=1, box_mm=box))
    with pytest.raises(FileExistsError):
        printed.check(paper, source, stem, page=2, box_mm=box)
    with pytest.raises(ValueError):
        printed.check(source, paper, stem, page=1, box_mm=box)
    clone = tmp_path / "clone.pdf"
    clone.write_bytes(source.read_bytes())
    with pytest.raises(ValueError, match="内容相同"):
        printed.check(clone, source, stem, page=1, box_mm=box)
    for page in (0, 3, -1, 1.5, True):
        with pytest.raises(ValueError):
            printed.check(paper, source, stem, page=page, box_mm=box)
    for bad in (None, [0, 0], [1, 0, 1, 2], [-5, 3, 20, 10], [0, 0, 500, 10], [0, float("nan"), 1, 2]):
        with pytest.raises(ValueError):
            printed.check(paper, source, stem, page=2, box_mm=bad)


def test_studio_page_requires_accepted_unchanged_source_and_returns_both_images(tmp_path):
    from mathagent_kit import mcp_server, studio

    ws = tmp_path / "paper"
    init_confirmed_workspace(ws, copy_utils=False)
    fig = ws / "figures/fig_paths.pdf"
    with fitz.open() as doc:
        page = doc.new_page(width=120 * MM, height=60 * MM)
        for y in (60, 110):
            page.draw_line((15, 80), (315, y), width=2, color=(0.2, 0.3, 0.4))
        doc.save(fig)
    payload = dict(figure="fig_paths", paper="paper.pdf", page=1, box_mm=[30, 50, 150, 110])
    with fitz.open(fig) as ref, fitz.open() as doc:
        page = doc.new_page()
        page.show_pdf_page(fitz.Rect(*(v * MM for v in payload["box_mm"])), ref, 0)
        page.insert_text((85, 340), "Figure 1. Paths diverge after a shared origin.")
        doc.save(ws / "paper.pdf")
    proof = studio.run("proof", ws, dict(figure="fig_paths", width_mm=120))
    assert proof["ok"], proof
    assert not studio.run("page", ws, payload)["ok"]
    observation = dict(
        readout="Two paths diverge from the same left endpoint.",
        grayscale="Distinct slopes remain visible without hue.",
        value="Their shared origin would be lost in a list of endpoints.",
        limits="This schematic carries no absolute scale.",
    )
    approval = dict(
        figure="fig_paths",
        receipt=proof["receipt"],
        proof_id=proof["proof_id"],
        observations=[observation],
    )
    assert studio.run("accept", ws, approval)["ok"]
    blocks, error = mcp_server._call_tool(
        "figure_studio", dict(action="page", workspace=str(ws), payload=payload)
    )
    assert not error and [b["type"] for b in blocks] == ["text", "image", "image"]
    result = json.loads(blocks[0]["text"])
    assert result["proof_id"] == proof["proof_id"]
    assert result["metrics"]["width_mm"] == pytest.approx(120)
    assert not studio.run("page", ws, {**payload, "paper": "../outside.pdf"})["ok"]
    fig.write_bytes(fig.read_bytes() + b"% changed\n")
    assert not studio.run("page", ws, payload)["ok"]

"""Adversarial rendered documents, including invisible annotations in appendices."""
from io import BytesIO
import json
from zipfile import ZipFile

import pytest

from mathagent_kit import paper_audit, hygiene, gates

fitz = pytest.importorskip("fitz")


def make(ws, meta=None, links=(), action=None, layout=None, xmp=None):
    paper = ws / "paper"
    paper.mkdir()
    (paper / "main.tex").write_text("Body")
    with fitz.open() as pdf:
        first = pdf.new_page()
        first.insert_text((55, 80), "Abstract")
        first.insert_text((55, 100), "This paper examines the performance of a test process.")
        if layout:
            layout(first)
        pdf.new_page().insert_text((55, 80), "Appendix A")
        last = pdf.new_page()
        last.insert_text((55, 80), "Numerical results")
        for i, url in enumerate(links):
            last.insert_link({"kind": fitz.LINK_URI, "uri": url, "from": fitz.Rect(55, 90+i*35, 280, 108+i*35)})
        if action:
            last.insert_link({"kind": fitz.LINK_LAUNCH, "file": action, "from": fitz.Rect(55, 140, 170, 150)})
        if meta:
            pdf.set_metadata(meta)
        if xmp:
            pdf.set_xml_metadata(xmp)
        pdf.save(paper / "main.pdf")
    return paper_audit.audit(ws)


def ids(report):
    return {r["code"] for r in report["findings"] if r["severity"] == "error"}


@pytest.mark.parametrize("uri", [
    "mailto:private@example.org", "file:///C:/Users/example/data.xlsx", "https://wpa.qq.com/msgrd?v=3&uin=555555",
    "https://example.invalid/%257Eperson", "https://example.invalid/profile/person", "https://person.github.io/",
    "https://doi.org@another.domain/10.1000/abc", "https://example.org/?qq=432156",
])
def test_embedded_links_in_back_matter(tmp_path, uri):
    report = make(tmp_path, links=[uri])
    assert not report["ok"] and "unsafe_hyperlink" in ids(report)
    assert uri not in json.dumps(report)
    assert any(r.get("page") == 3 for r in report["findings"] if r["code"] == "unsafe_hyperlink")


def test_launch_action_and_gate_without_intake(tmp_path):
    report = make(tmp_path, action="other.exe")
    assert "unsafe_hyperlink" in ids(report)
    result = gates.run_gate("compile", tmp_path)
    assert not result["passed"]
    assert any(c["name"] == "compiled_manuscript" and c["status"] == "fail" for c in result["checks"])


@pytest.mark.parametrize(("key", "value"), [("author","Alex Example"), ("subject","学号 12345678"),
    ("keywords","模拟,测试大学"), ("creator","someone"), ("subject",r"C:\Users\reader")])
def test_metadata_is_redacted(tmp_path, key, value):
    report = make(tmp_path, meta={key:value})
    assert "pdf_identity_metadata" in ids(report)
    assert value not in str(report)


def test_xmp_is_checked_even_when_info_has_been_cleared(tmp_path):
    xml = '<x:xmpmeta xmlns:x="adobe:ns:meta/" xmlns:dc="http://purl.org/dc/elements/1.1/"><dc:creator>Personal Account</dc:creator></x:xmpmeta>'
    assert "pdf_identity_metadata" in ids(make(tmp_path,xmp=xml))


def test_public_sources_and_tex_metadata(tmp_path):
    report = make(tmp_path,meta={"creator":"XeTeX output 2026.01.09:1520","keywords":"rank stability, dispersion"},
                  links=["https://doi.org/10.1016/example.055", "https://data.stats.gov.cn/easyquery.htm",
                         "https://www.census.gov/data/"])
    assert report["ok"] and not any("link" in f["code"] for f in report["findings"])


@pytest.mark.parametrize("problem", ["ins","del","commentReference","comments","creator","lastModifiedBy","external","header"])
def test_word_invisible_parts(tmp_path, problem):
    d = tmp_path / "paper"
    d.mkdir()
    (d / "main.md").write_text("Body")
    ns = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
    part = f"<w:{problem}/>" if problem in ("ins","del","commentReference") else ""
    buffer = BytesIO()
    with ZipFile(buffer, "w") as z:
        z.writestr("word/document.xml", f'<w:document xmlns:w="{ns}"><w:body><w:p>{part}</w:p></w:body></w:document>')
        if problem == "comments":
            z.writestr("word/comments.xml", f'<w:comments xmlns:w="{ns}"><w:comment/></w:comments>')
        elif problem == "header":
            z.writestr("word/header1.xml", f'<w:hdr xmlns:w="{ns}"><w:del/></w:hdr>')
        elif problem == "external":
            z.writestr("word/_rels/document.xml.rels", '<Relationships><Relationship TargetMode="External" Target="mailto:example@example.org"/></Relationships>')
        elif problem in ("creator","lastModifiedBy"):
            z.writestr("docProps/core.xml", f"<root><{problem}>Example Person</{problem}></root>")
    (d / "main.docx").write_bytes(buffer.getvalue())
    report = paper_audit.audit(tmp_path)
    assert ids(report) & {"docx_revisions","docx_comments","docx_identity_metadata","unsafe_hyperlink"}
    assert "Example Person" not in str(report)
    (d / "main.docx").unlink()
    with ZipFile(tmp_path/"submission.zip", "w") as z:
        z.writestr("answer.docx", buffer.getvalue())
    assert ids(paper_audit.audit(tmp_path)) == ids(report)


@pytest.mark.parametrize("table", [True,False])
def test_screen_actual_summary_geometry(tmp_path, table):
    (tmp_path/".mh").mkdir()
    (tmp_path/".mh/writing_spec.json").write_text(json.dumps({"preset":"cumcm"}))
    def draw(pg):
        if table:
            for y in [140,175,210]:
                pg.draw_line((60, y), (440, y))
            for i,y in enumerate([159,194]):
                for x in (80, 260):
                    pg.insert_text((x,y),str(x+i))
        else:
            pg.insert_text((90,220),"x = 12",fontsize=65)
    report = make(tmp_path,layout=draw)
    assert ("summary_table" if table else "summary_tall_equation") in ids(report)

"""Only the structure of a local reference may enter the writing plan."""
import hashlib
import json

import pytest

from kit_test_support import init_confirmed_workspace
from mathagent_kit import registry, writing_reference


def test_writing_styles_have_distinct_guidance():
    question = next(q for q in registry.questions() if q["key"] == "writing_style")
    entries = [writing_reference.writing_guidance(style, None) for style in question["choices"]]
    assert len({row["style_guidance"] for row in entries}) == len(entries)
    assert all("reference_structure" not in row for row in entries)


@pytest.mark.parametrize(("kind", "source"), [
    ("md", "# 数据处理 私有标题\n正文\n~~~\n# 代码示例\n~~~\n## 灵敏度分析"),
    ("md", "数据处理 私有标题\n===\n正文\n\n灵敏度分析\n---"),
    ("tex", "% \\section{ignored}\n\\section*{数据处理 私有标题}\n\\input{secret}\n正文\n\\subsection{灵敏度分析}"),
    ("tex", "\\chapter{数据处理 私有标题}\n正文\n\\section{灵敏度分析}"),
    ("txt", "一、数据处理 私有标题\n正文\n1.1 灵敏度分析"),
])
def test_use_reference_outline_without_copying_to_workspace(tmp_path, kind, source):
    local = tmp_path / ("sample." + kind)
    local.write_text(source, encoding="utf-8")
    ws = tmp_path / "workspace"
    init_confirmed_workspace(ws, copy_utils=False, data_source="none", extra_intake={
        "writing_style": "reference", "writing_reference": str(local), "paper_sections": ["验证", "结论"]})
    plan = json.loads((ws / ".mh/writing_plan.json").read_text("utf-8"))
    assert plan["reference_sha256"] == hashlib.sha256(local.read_bytes()).hexdigest()
    assert "私有标题" not in str(plan)
    assert plan["paper_sections"] == ["验证", "结论"]
    assert plan["reference_structure"] == {
        "format": kind, "status": "extracted", "section_count": 2, "max_level": 2,
        "sections": [{"level": 1, "role": "data"}, {"level": 2, "role": "validation"}],
    }
    assert not list(ws.rglob(local.name))


def test_word_styles(tmp_path):
    docx = pytest.importorskip("docx")
    file = tmp_path / "sample.docx"
    doc = docx.Document()
    doc.add_heading("Introduction PRIVATE", level=1)
    doc.add_paragraph("Conclusion PRIVATE")
    doc.add_heading("模型假设", level=2)
    doc.save(file)
    result = writing_reference.writing_guidance("reference", str(file))
    assert "PRIVATE" not in str(result)
    assert result["reference_structure"]["sections"] == [
        {"level": 1, "role": "problem"}, {"level": 2, "role": "assumptions"}]


def test_pdf_bookmarks_only(tmp_path):
    pdf = pytest.importorskip("pymupdf")
    file = tmp_path / "sample.pdf"
    with pdf.open() as doc:
        page = doc.new_page()
        page.insert_text((50, 50), "1. Introduction PRIVATE")
        doc.set_toc([[1, "Model PRIVATE", 1], [2, "Results", 1]])
        doc.save(file)
    result = writing_reference.writing_guidance("reference", str(file))
    assert "PRIVATE" not in str(result)
    assert result["reference_structure"]["sections"] == [
        {"level": 1, "role": "model"}, {"level": 2, "role": "results"}]


@pytest.mark.parametrize("kind", ["docx", "txt", "pdf"])
def test_no_usable_outline_requires_review(tmp_path, kind):
    file = tmp_path / ("sample." + kind)
    file.write_bytes(b"PRIVATE")
    result = writing_reference.writing_guidance("reference", str(file))
    summary = result["reference_structure"]
    assert summary["status"] == "manual_review" and summary["reason"]
    assert "PRIVATE" not in str(result)

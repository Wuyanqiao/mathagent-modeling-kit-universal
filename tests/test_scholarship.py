"""Synthetic papers, archived retrievals and local sources only."""
import hashlib
import json

import pytest

from mathagent_kit import evidence, manuscript, paper_audit, research, scholarship


def write(ws, name, value):
    path = ws/name
    path.parent.mkdir(exist_ok=True, parents=True)
    path.write_text(value if isinstance(value, str) else json.dumps(value), encoding="utf8")
    return path


def review(ws, mode="docx", **params):
    return manuscript.review(evidence._Files(ws), {"output_mode":mode, "intake":{}}, params, {})


def codes(rows):
    return {r["code"] for r in rows}


@pytest.fixture()
def article(tmp_path):
    claim = "该研究报告 RMSE 为 0.823 [1]。"
    write(tmp_path, "paper/main.md", f"## 摘要\n实测结果\n## 依据\n{claim}\n"
          "## 参考文献\n[1] Lee. Example (2024). https://doi.org/10.1234/id。\n")
    quote = "RMSE = 0.823."
    src = write(tmp_path, "data/source.txt", "Methods\n" + quote)
    row = dict(key="1", title="Example", author="Lee", year=2024, doi="10.1234/ID",
               metadata_path="data/archive.json", supports=[dict(path="paper/main.md", line=4,
               claim=claim, source="data/source.txt", source_line=2, quote=quote,
               sha256=hashlib.sha256(src.read_bytes()).hexdigest())])
    write(tmp_path, "data/archive.json", {"message":{"DOI":"10.1234/id", "title":["Example"],
          "issued":{"date-parts":[[2024, 3]]}, "author":[{"family":"Lee"}]}})
    write(tmp_path, scholarship.PATH, [row])
    return row


def test_manual_sources_and_local_metadata_are_compared_separately(tmp_path, article, monkeypatch):
    import socket
    monkeypatch.setattr(socket, "create_connection", lambda *a, **kw: pytest.fail("offline only"))
    result = review(tmp_path)
    assert result["ok"] and result["citations"] == result["matched_local_records"] == ["1"], result
    assert result["scholarship"]["matched_metadata"] == ["1"]
    assert result["scholarship"]["located"][0]["line"] == 4
    assert not result["scholarship"]["unlocated"]
    assert set(result["files"]) == {"data/archive.json","data/source.txt","paper/main.md",scholarship.PATH}
    write(tmp_path, "data/archive.json", [{"title":"Other", "year":2025, "authors":["Doe"]},
          {"doi":"https://doi.org/10.1234/id", "title":"Example","year":2024,"authors":["Lee"]}])
    report = paper_audit.audit(tmp_path, compiled=False)
    assert report["ok"] and report["scholarship"]["matched_metadata"] == ["1"], report
    write(tmp_path, "data/archive.json", {"message":{"DOI":"10.1234/different"}})
    report = research.audit(tmp_path, "writing", only={"manuscript"}, spec={"intake":{}})
    assert not report["ok"] and "reference_mismatch" in codes(report["findings"]), report


@pytest.mark.parametrize("change", [
    dict(path="paper/archive.md"), dict(line=5), dict(claim="[1]"),
    dict(source_line=True), dict(source_line=1), dict(quote="invented text"),
    dict(source="../source.txt"), dict(source="https://doi.org/10.1234/id"),
    dict(source="paper/main.md"), dict(sha256="000"),
])
def test_declared_evidence_cannot_be_stale_or_circular(tmp_path, article, change):
    write(tmp_path, "paper/archive.md", (tmp_path/"paper/main.md").read_text("utf8"))
    article["supports"][0].update(change)
    write(tmp_path, scholarship.PATH, [article])
    report = paper_audit.audit(tmp_path, compiled=False)
    assert not report["ok"] and "invalid_citation_support" in codes(report["findings"]), report
    assert not review(tmp_path)["ok"]


def test_conflicting_inline_doi_and_non_doi_book(tmp_path, article):
    article.pop("metadata_path")
    article["doi"] = "10.1234/other"
    write(tmp_path, scholarship.PATH, [article])
    assert "reference_mismatch" in codes(review(tmp_path)["findings"])
    article.pop("doi")
    write(tmp_path, scholarship.PATH, [article])
    result = review(tmp_path)
    assert result["ok"] and "reference_fields_missing" in codes(result["warnings"])
    path = tmp_path/"paper/main.md"
    write(tmp_path, "paper/main.md", path.read_text("utf8").replace("https://doi.org/10.1234/id", ""))
    assert review(tmp_path)["matched_local_records"] == ["1"]


def test_exact_quote_is_insufficient_for_semantic_support(tmp_path, article):
    rec = article["supports"][0]
    rec.pop("sha256")
    rec["quote"] = "RMSE = 0.127，不能证明因果。"
    write(tmp_path, rec["source"], "Results\n" + rec["quote"])
    rec["claim"] = "该研究报告 RMSE 为 0.823，证明因果 [1]。"
    path = tmp_path/"paper/main.md"
    write(tmp_path, "paper/main.md", path.read_text("utf8").replace("0.823 [", "0.823，证明因果 ["))
    write(tmp_path, scholarship.PATH, [article])
    result = review(tmp_path)
    warnings = [r for r in result["warnings"] if r["code"] == "citation_scope_review"]
    assert result["ok"] and len(warnings) == 2, result
    assert warnings[0]["line"] == 4 and warnings[0]["source_line"] == 2


def test_link_tex_included_chapter_to_numbered_pdf_page(tmp_path):
    fitz = pytest.importorskip("fitz")
    write(tmp_path, "paper/main.tex", r"""\begin{document}
\begin{abstract}Calibration\end{abstract}
\input{method}
\begin{thebibliography}{9}
\bibitem{lee} Lee, Example, 2024.
\end{thebibliography}
\end{document}""")
    claim = r"Calibrated on 20 samples \cite[p. 2]{lee}."
    write(tmp_path, "paper/method.tex", "% " + claim + "\n" + claim + "\n")
    pdf = tmp_path/"source.pdf"
    with fitz.open() as doc:
        doc.new_page()
        doc.new_page().insert_text((36, 60), "Calibrated on 20\nsamples.")
        doc.save(pdf)
    rec = dict(path="paper/method.tex", line=2, claim=claim, source="source.pdf",
               page=2, quote="Calibrated on 20 samples.")
    row = dict(key="lee", title="Example", year=2024, author="Lee", supports=[rec])
    write(tmp_path, scholarship.PATH, [row])
    result = review(tmp_path, "latex")
    assert result["ok"] and result["scholarship"]["located"][0]["page"] == 2, result
    rec["page"] = 1
    write(tmp_path, scholarship.PATH, [row])
    report = paper_audit.audit(tmp_path)
    assert report["ok"] and "citation_needs_original" in codes(report["findings"])
    assert report["scholarship"]["unlocated"] == ["lee"]
    for change in [dict(page=3), dict(page=2, line=1)]:
        rec.update(change)
        write(tmp_path, scholarship.PATH, [row])
        assert "invalid_citation_support" in codes(review(tmp_path, "latex")["findings"])


def test_rendering_includes_hidden_text_blank_and_appendix_edge(tmp_path):
    fitz = pytest.importorskip("fitz")
    path = write(tmp_path, "paper/main.tex", "A paper").with_suffix(".pdf")
    with fitz.open() as doc:
        doc.new_page().insert_text((30, 40), "Example")
        doc.new_page().insert_text((30, 40), "Appendix A")
        doc.new_page().insert_text((30, 40), "Not visible", color=(1, 1, 1))
        a = doc.new_page(width=220, height=160)
        a.draw_rect(fitz.Rect(200, 60, 260, 80), fill=(0, 0, 0))
        b = doc.new_page(width=220, height=160)
        b.draw_rect(fitz.Rect(10, 60, 150, 80), fill=(0, 0, 0))
        doc.save(path)
    assert not paper_audit.audit(tmp_path, compiled=False)["findings"]
    report = paper_audit.audit(tmp_path)
    assert report["ok"]
    import importlib.util
    reader = ("pdfium_blank", 3) if importlib.util.find_spec("pypdfium2") else ("pdf_second_reader_unavailable", None)
    assert [(r["code"], r.get("page")) for r in report["findings"]] == [
        ("pdf_blank_page",3), ("pdf_edge_content",4), reader, ("font_not_embedded", None)]
    assert report["findings"][1]["edges"] == ["right"]
    assert report["findings"][3]["fonts"] == ["Helvetica"]


def test_one_passage_cannot_cover_a_second_citation_on_the_same_line(tmp_path, article):
    p = tmp_path / "paper/main.md"
    write(tmp_path, "paper/main.md", p.read_text("utf8").replace("[1]。", "[1]。另有更强结论 [1]。"))
    warnings = [r for r in review(tmp_path)["warnings"] if r["code"] == "citation_without_passage"]
    assert len(warnings) == 1 and warnings[0]["line"] == 4


def test_archive_initials_and_online_year_can_differ(tmp_path, article):
    write(tmp_path, "data/archive.json", {"title":"Example","year":2023, "doi":"10.1234/id", "authors":["P. Lee"]})
    result = review(tmp_path)
    assert result["ok"] and "reference_mismatch" in codes(result["warnings"])
    assert not result["scholarship"]["matched_metadata"]


def test_quoted_source_can_have_a_different_identifier(tmp_path, article):
    rec = article["supports"][0]
    rec.pop("sha256")
    write(tmp_path, scholarship.PATH, [article])
    write(tmp_path, rec["source"], "DOI: 10.1234/different\n" + rec["quote"])
    write(tmp_path, "paper/inactive.bib", "@article{1, title={Earlier draft}}")
    result = review(tmp_path)
    assert result["ok"] and "source_identifier_review" in codes(result["warnings"])
    assert "paper/inactive.bib" not in result["files"]


def test_unresolved_tex_key_surfaced_without_optional_manifest(tmp_path):
    write(tmp_path, "paper/main.tex", r"\begin{document}A \cite{unknown}\end{document}")
    result = paper_audit.audit(tmp_path, compiled=False)
    assert result["ok"] and "unresolved_citation" in codes(result["findings"])
    assert result["scholarship"]["unlocated"] == ["unknown"]


def test_compare_tex_caption_across_active_chapters(tmp_path):
    write(tmp_path, "paper/main.tex", r"""\begin{document}
As Figure \ref{fig:x} indicates, RMSE = 0.72.
\input{results}
Table \autoref{tab:y} reports RMSE = 0.55.
\end{document}""")
    write(tmp_path, "paper/results.tex", r"""\begin{figure}
\caption{RMSE = 0.55.}
\label{fig:x}
\end{figure}
\begin{table*}\caption{RMSE = 0.551.}\label{tab:y}\end{table*}
\begin{figure}\caption{RMSE = 0.39.}\label{fig:z}\end{figure}
% \ref{fig:z}
""")
    report = paper_audit.audit(tmp_path, compiled=False)
    assert report["ok"], report
    assert [(r["target"], r["code"]) for r in report["findings"]] == [
        ("fig:x", "caption_measurement_conflict"), ("fig:z", "caption_needs_interpretation")]
    assert report["findings"][0]["line"] == 2
    assert report["findings"][0]["counterpart"]["path"] == "paper/results.tex"


def test_nearest_prior_work_matches_export_and_actual_passage(tmp_path, article):
    record = dict(question="q1",database="Local test index",query="forecast RMSE",
                  search_date="2024-12-01",results="data/archive.json",
                  closest=[dict(key="1", shared="error measure", difference="rolling split",
                                test="compare high demand days")])
    write(tmp_path, scholarship.PRIOR, [record])
    report = review(tmp_path)
    assert report["ok"] and report["scholarship"]["prior_art"][0]["title"]=="Example",report
    write(tmp_path, scholarship.PRIOR, [dict(record,results=scholarship.PATH)])
    assert "invalid_prior_art" in codes(review(tmp_path)["findings"])
    write(tmp_path, scholarship.PRIOR, [record])
    article.pop("supports")
    write(tmp_path, scholarship.PATH,[article])
    assert "prior_art_unlocated" in codes(review(tmp_path)["findings"])


def test_world_priority_is_not_a_consequence_of_a_benchmark(tmp_path):
    write(tmp_path,"paper/main.md","本文全球首次提出这种模型。")
    def problems():
        return codes(research.audit(tmp_path,"writing",only={"experiment_scope"})["findings"])
    assert "unbounded_priority" in problems()
    write(tmp_path,"paper/main.md","本研究不能证明全球首创。")
    assert "unbounded_priority" not in problems()

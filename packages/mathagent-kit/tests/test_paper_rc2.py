"""Isolated manuscript and export regressions using synthetic fixtures."""
import json
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path
from zipfile import ZipFile

import pytest

ROOT = Path(__file__).resolve().parents[1]
SHARED = ROOT / "vendor/shared-scripts"
for folder in (ROOT / "src", SHARED, ROOT / "vendor/tools"):
    if str(folder) not in sys.path:
        sys.path.insert(0, str(folder))

import abstract_emphasis_check as abstract
import claim_trace_check as claims
import contest_preset_compliance_check as compliance
import docx_export
from mathagent_kit import evidence, paper_audit


def write(ws, name, value):
    path = ws / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(value if isinstance(value, str) else json.dumps(value), encoding="utf-8")
    return path


def codes(report):
    return {row["code"] for row in report["findings"]}


def trace(ws, key, value="2.75e-8", run="trial"):
    write(ws, "CLAIM_TRACE.md", "| claim_id | claimed_value | run_id | result_key |\n"
          f"| C1 | {value} | {run} | {key} |\n")
    return claims.verify_workspace_claims(ws)


@pytest.mark.parametrize("notation", [r"2.75 \times 10^{-8}", r"2.75\,\cdot\,10^{−8}", "2.75 × 10^-8"])
def test_active_tex_claims_and_precision(tmp_path, notation):
    write(tmp_path, "EXPERIMENT_LEDGER.jsonl", {"run_id": "trial", "metrics": {"loss": 2.751e-8}})
    write(tmp_path, "paper/main.tex", r"""\includeonly{sections/current}
\begin{document}\include{sections/current}\include{sections/old}\end{document}""")
    write(tmp_path, "paper/sections/current.tex", r"\input{result.tex}")
    write(tmp_path, "paper/sections/old.tex", "2.75e-8")
    write(tmp_path, "paper/sections/result.tex", "损失为 $" + notation + "$。")
    assert trace(tmp_path, "loss")["ok"]
    write(tmp_path, "paper/sections/result.tex", r"""损失为 $2.75\times 10^{-9}$。 % 2.75e-8
\begin{lstlisting}2.75e-8\end{lstlisting}""")
    assert [e["code"] for e in trace(tmp_path, "loss")["errors"]] == ["missing_in_manuscript"]
    assert {e["code"] for e in trace(tmp_path, "loss", "2.75")["errors"]} == {
        "missing_in_manuscript", "value_mismatch"}


def test_ledger_bound_results_and_independent_sensitivity(tmp_path):
    ledger = write(tmp_path, "EXPERIMENT_LEDGER.jsonl", {
        "run_id": "trial", "artifacts": ["results/fitted.json"], "metrics": {"cost": 7}})
    before = ledger.read_bytes()
    write(tmp_path, "figures/summary.json", {"series": [2.75e-8]})
    write(tmp_path, "results/fitted.json", {"loss": 2.75e-8, "cost": 2.75e-8})
    write(tmp_path, "PARAMETER_SOURCES.json", {"parameters": [{"name": "theta", "level": "L4"}]})
    write(tmp_path, "results/sensitivity.json", {"oat": {"ranked_parameters": [
        {"parameter": "theta", "base_value": 10, "y_low": 11, "y_high": 12}]}})
    for key in ("summary.series.0", "figures/summary.json::series.0", "loss"):
        assert trace(tmp_path, key, r"$2.75\times 10^{-8}$")["ok"], key
    assert trace(tmp_path, "cost")["errors"][0]["code"] == "value_mismatch"
    assert trace(tmp_path, "summary.series.0", run="unknown")["errors"][0]["code"] == "unknown_run_id"
    write(tmp_path, "figures/summary.json", {"run_id": "other", "series": [2.75e-8]})
    assert trace(tmp_path, "summary.series.0")["errors"][0]["code"] == "unresolvable_result_key"
    write(tmp_path, "results/sensitivity.json", {"oat": {"ranked_parameters": [
        {"parameter": "theta", "tested": False}]}})
    assert trace(tmp_path, "loss")["parameter_errors"][0]["code"] == "l4_untested_sensitivity"
    assert ledger.read_bytes() == before


def test_active_markdown_excludes_archived_tex_and_code(tmp_path):
    write(tmp_path, ".mh/writing_spec.json", {"output_mode": "docx"})
    write(tmp_path, "paper/main.tex", "8.51")
    write(tmp_path, "paper/main.md", "~~~python\nx = 8.51\n~~~\n")
    write(tmp_path, "results/all_results.json", {"cost": 8.513})
    result = trace(tmp_path, "cost", "8.51")
    assert result["errors"][0]["code"] == "missing_in_manuscript"
    write(tmp_path, "paper/main.md", "成本为 8.51。")
    assert claims.verify_workspace_claims(tmp_path)["ok"]


def test_claim_expands_only_referenced_numeric_bindings(tmp_path):
    write(tmp_path, ".mh/writing_spec.json", {"intake": {"confirmed": True}})
    write(tmp_path, "results/fitted.json", {"cost": 8.513, "other": 4.276})
    write(tmp_path, "paper/main.tex", r"\input{_generated/vars.tex}" + "\n" +
          r"\begin{document}\input{sections/values}\end{document}")
    write(tmp_path, "paper/sections/values.tex", r"成本为 \maVar{cost}。")
    for name in ("cost", "other"):
        assert evidence.run(tmp_path, "bind", {"id": name, "source": "results/fitted.json",
                                               "pointer": "/" + name, "decimals": 2})["ok"]
    assert evidence.run(tmp_path, "render")["ok"]
    assert trace(tmp_path, "fitted.cost", "8.51")["ok"]
    assert trace(tmp_path, "fitted.other", "4.28")["errors"][0]["code"] == "missing_in_manuscript"
    # No preamble here. A similarly named input must not act as the generator.
    write(tmp_path, "paper/vars.tex", (tmp_path / "paper/_generated/vars.tex").read_text("utf8"))
    write(tmp_path, "paper/main.tex", r"\input{vars.tex}\input{sections/values}")
    assert trace(tmp_path, "fitted.cost", "8.51")["errors"][0]["code"] == "missing_in_manuscript"


def check_prose(ws, *args):
    return subprocess.run([sys.executable, "-B", str(SHARED / "ai_tell_check.py"), *args],
                          cwd=ws, encoding="utf-8", capture_output=True, timeout=20)


def test_ai_check_accepts_paper_argument_and_workspace_default(tmp_path):
    write(tmp_path, "paper/main.tex", r"\input{sections/current}")
    write(tmp_path, "paper/sections/current.tex", "% 全部通过\n审计状态已更新。")
    write(tmp_path, "paper/sections/unused.tex", "质量门")
    for args in [("paper", "--source-format", "latex"), ("--source-format", "latex"), ()]:
        result = check_prose(tmp_path, *args)
        assert result.returncode == 1, result
        assert "扫描 2" in result.stdout and "第2行" in result.stdout and "质量门" not in result.stdout


def test_ai_check_skips_fences_preserving_line_numbers(tmp_path):
    ticks = chr(96) * 3
    code = f'{ticks}python\nprint("{ticks}")\n# P1-C1 口径 兜底\n{ticks}\n'
    text = "## 附录 B\n" + code + "~" * 8 + "\n质量门\n" + "~" * 8 + "\n"
    write(tmp_path, "paper/main.md", text)
    write(tmp_path, "paper/main.tex", "质量门")
    result = check_prose(tmp_path, "paper/main.md", "--source-format", "markdown", "--strict")
    assert result.returncode == 0 and "P1-C1" not in result.stdout, result
    write(tmp_path, "paper/main.md", text + "成功率达到 50%，审计状态已更新。")
    result = check_prose(tmp_path, "--source-format", "markdown")
    assert result.returncode == 1 and "第9行" in result.stdout, result


def test_abstract_groups_subparts_by_parent():
    assert not abstract.validate_problem_openers("针对问题四，分别分析问题 4-2 和问题 4-3。")
    assert not abstract.validate_problem_openers("For Problem 4-1, we compare Problem 4-2.")
    assert any("2 个子问题" in e for e in abstract.validate_problem_openers("针对问题四，同时讨论问题五。"))


def test_writing_audit_reads_only_active_body_without_exports(tmp_path):
    write(tmp_path, "paper/main.tex", r"\includeonly{sections/one}" + "\n" +
          r"\begin{document}\include{sections/one}\include{sections/two}\end{document}")
    write(tmp_path, "paper/sections/one.tex", r"\input{inner}")
    write(tmp_path, "paper/sections/inner.tex", "% 完全可靠\nL4 参数\n\\appendix\n完全可靠")
    write(tmp_path, "paper/sections/two.tex", "完全可靠")
    write(tmp_path, "paper/main.pdf", "unreadable old export")
    report = paper_audit.audit(tmp_path, compiled=False)
    assert report["ok"] and codes(report) == {"production_language"}
    assert report["findings"][0]["line"] == 2
    assert set(report["checked"]) == {"paper/main.tex", "paper/sections/one.tex", "paper/sections/inner.tex"}


def test_markdown_reference_and_language_review(tmp_path):
    write(tmp_path, ".mh/writing_spec.json", {"official_rules": {"ai_disclosure": "recommended"}})
    write(tmp_path, "paper/main.md", "结果完全可靠，详见文献[2]。\n\n## 参考文献\n[1] 示例\n")
    report = paper_audit.audit(tmp_path, compiled=False)
    assert report["ok"]
    assert codes(report) == {"claim_scope_review", "inline_reference_missing", "disclosure_review"}


def pdf(path, *pages):
    fitz = pytest.importorskip("fitz")
    with fitz.open() as doc:
        for text in pages:
            doc.new_page().insert_text((40, 50), text, fontname="china-s", fontsize=11)
        doc.save(path)


@pytest.mark.parametrize("spill", [True, False])
def test_abstract_keyword_spill_matches_actual_continuation(tmp_path, spill):
    write(tmp_path, ".mh/writing_spec.json", {"official_rules": {"summary_max_pages": 1}})
    body = "本研究通过合成样本比较估计误差并在独立样本上计算偏差。"
    text = body + "\n\n**关键词**：合成样本；独立验证"
    main = write(tmp_path, "paper/main.md", "## 摘要\n" + text)
    pdf(main.with_suffix(".pdf"), body + "\n关键词：合成样本；独立" + ("" if spill else "验证"),
        ("验证" if spill else "独立验证") + "\n正文")
    findings = abstract.validate_compiled_page(text, "markdown", main.parent)
    assert any("关键词" in f for f in findings) == spill, findings
    report = paper_audit.audit(tmp_path)
    assert ("summary_keyword_spill" in codes(report)) == spill, report
    assert report["ok"] != spill


def test_preset_body_labels_and_joined_appendix_heading(tmp_path):
    paper = write(tmp_path, "paper/main.tex", "fixture").parent
    write(tmp_path, "paper/main.aux", "\\newlabel{mh:body-start}{{}{2}}\n\\newlabel{mh:body-end}{{2}{3}}")
    pages = ["摘要", "模型", "结论", "附录A 数据", "源代码"]
    metrics, warnings = {}, []
    assert compliance._body_pages(paper, pages, metrics, warnings) == 2
    assert not warnings and metrics["body_page_source"] == "main.aux"
    write(tmp_path, "paper/main.aux", "\\newlabel{mh:body-end}{{2}{99}}")
    assert compliance._body_pages(paper, pages, metrics, warnings) == 3
    assert warnings and metrics["body_page_source"] == "pdf_heading"
    pages[3] = "附录A 中的检验显示了误差来源。"
    assert compliance._body_pages(paper, pages, {}, []) == len(pages)


def test_repaired_code_fence_is_private_and_unclosed_listing_preserves_output(tmp_path):
    tick = chr(96)
    text = f"模型示例\n\n{tick}python\n    v = (x ** 2) * 7\n{tick}\n"
    main = write(tmp_path, "paper/main.md", text)
    output = main.with_suffix(".docx")
    docx_export.markdown_to_docx(main, output, workspace=tmp_path, engine="python")
    assert main.read_text(encoding="utf-8") == text
    with ZipFile(output) as doc:
        assert "    v = (x ** 2) * 7" in doc.read("word/document.xml").decode()
    assert codes(paper_audit.audit(tmp_path)) == {"malformed_code_fence", "pagination_unknown"}
    previous = output.read_bytes()
    write(tmp_path, "paper/main.md", text.rstrip(tick + "\n"))
    with pytest.raises(ValueError, match="程序块"):
        docx_export.markdown_to_docx(main, output, workspace=tmp_path)
    assert output.read_bytes() == previous


def test_node_export_bold_spanning_math_and_split_wide_formula_table(tmp_path):
    if not docx_export._is_node_engine_available():
        pytest.skip("Bundled DOCX engine unavailable")
    values = ["$" + str(i) + r".12345(+12.34\%)$" for i in range(10, 17)]
    text = ("# 仿真\n\n## 计算\n\n检验**估计值 $x$ 的误差**。\n\n"
            "|因子|甲|乙|丙|丁|戊|己|庚|\n|" + "---|" * 8 + "\n|样本|" + "|".join(values) + "|\n")
    main = write(tmp_path, "paper/main.md", text)
    output = main.with_suffix(".docx")
    docx_export.markdown_to_docx(main, output, workspace=tmp_path, engine="node")
    with ZipFile(output) as doc:
        root = ET.fromstring(doc.read("word/document.xml"))
    w, m = paper_audit._W, paper_audit._M
    bold = "".join(t.text or "" for run in root.iter(w+"r") if run.find(w+"rPr/"+w+"b") is not None
                   for t in run.iter(w+"t"))
    assert "估计值" in bold and "的误差" in bold and "**" not in "".join(root.itertext())
    assert len(list(root.iter(m+"oMath"))) == len(values) + 1
    tables = list(root.iter(w+"tbl"))
    assert len(tables) > 1 and all("样本" in "".join(t.itertext()) for t in tables)
    assert codes(paper_audit.audit(tmp_path)) == {"pagination_unknown"}
    before = output.read_bytes()
    write(tmp_path, "paper/main.md", "|列|值|\n|---|---|\n|样本|$" + "7" * 160 + "$|")
    with pytest.raises(ValueError, match="表格"):
        docx_export.markdown_to_docx(main, output, workspace=tmp_path, engine="node")
    assert output.read_bytes() == before


def test_compiled_docx_defects_and_incomplete_table_formula(tmp_path):
    main = write(tmp_path, "paper/main.md", "正文")
    with ZipFile(main.with_suffix(".docx"), "w") as doc:
        doc.writestr("word/document.xml", r"""<w:document
          xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"
          xmlns:m="http://schemas.openxmlformats.org/officeDocument/2006/math"><w:body>
          <w:p><w:r><w:t>**未渲染** \frac{x}{y}</w:t></w:r></w:p>
          <w:tbl><w:tblGrid><w:gridCol w:w="9800"/></w:tblGrid>
          <w:tr><w:tc><w:p><m:oMath><m:r><m:t>17.56(+1.23%)</m:t></m:r></m:oMath></w:p></w:tc></w:tr></w:tbl>
          <w:sectPr><w:pgSz w:w="10000"/><w:pgMar w:left="1000" w:right="1000"/></w:sectPr>
          </w:body></w:document>""")
    pdf(main.with_suffix(".pdf"), "摘要", "结果 17.56(+1")
    result = paper_audit.audit(tmp_path)
    assert not result["ok"]
    assert codes(result) == {"docx_markdown_emphasis", "unrendered_equation",
                             "table_formula_truncated", "table_outside_margin"}

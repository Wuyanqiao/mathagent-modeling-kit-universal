"""Offline review of active chapters, rendered outputs and publication claims."""
from __future__ import annotations

import json
import subprocess

import pytest

from kit_test_support import KIT_ROOT
from mathagent_kit import bindings, evidence, gates, manuscript, paper_audit, runtime


def write(ws, name, value):
    f = ws/name
    f.parent.mkdir(exist_ok=True, parents=True)
    f.write_text(value if isinstance(value, str) else json.dumps(value), encoding="utf8")
    return f


def codes(report):
    return {row["code"] for row in report["findings"]}


def review(ws, mode, records=None, **payload):
    spec = {"output_mode": mode, "intake": {"confirmed": True}}
    return manuscript.review(evidence._Files(ws), spec, payload, records or {})


def test_active_tex_only_for_citations_and_result_keys(tmp_path):
    paper = r"""\includeonly{parts/current}
\addbibresource{refs/local.bib}
\begin{document}
\begin{abstract}
A calibration on measured data.
\end{abstract}
\include{parts/current}
\include{parts/archived}
\end{document}
"""
    write(tmp_path, "paper/main.tex", paper)
    write(tmp_path, "paper/parts/current.tex", r"""\input{details}
\begin{lstlisting}
\cite{irrelevant}\input{missing}
\maVar{not_a_binding}
\end{lstlisting}
""")
    write(tmp_path, "paper/parts/archived.tex", r"\cite{old} \maVar{discarded}")
    write(tmp_path, "paper/parts/details.tex", r"\section{Results}\upcite{example}")
    write(tmp_path, "paper/unused.bib", "@article{example,author={Old}}")
    write(tmp_path, "paper/refs/local.bib", "@article{other,author={Other}}")
    assert not runtime._binding_error(tmp_path)
    result = review(tmp_path, "latex")
    assert result["citations"] == ["example"] and codes(result) == {"unresolved_citation"}
    assert "paper/unused.bib" not in result["files"]
    write(tmp_path, "paper/refs/local.bib",
          "@article{example,author={Author},year=2026,title={Calibration},doi={https://doi.org/10.1234/abcd}}")
    write(tmp_path, "paper/metadata.json",
          [dict(key="example", author="Author", year=2026, title="Calibration", doi="10.1234/abcd")])
    assert review(tmp_path, "latex", references="paper/metadata.json")["matched_local_records"] == ["example"]


@pytest.mark.parametrize("mode,source,good,wrong", [
    ("latex", "\\begin{abstract}\nCurrent results\n\\end{abstract}\n",
     r"\includegraphics[width=2in]{../figures/fig_trend}", r"\includegraphics{../figures/fig_trend_old.pdf}"),
    ("docx", "## 摘要\n实测结果\n## 核对\n", "![图1](../figures/fig_trend.pdf)", "![图1](../figures/_variants/fig_trend.pdf)")
])
def test_paper_needs_real_figure_link(tmp_path, mode, source, good, wrong):
    ext = "tex" if mode == "latex" else "md"
    record = dict(kind="figure", payload=dict(path="figures/fig_trend.pdf", paper_location="第 1 问结果部分"))
    for include in ["fig_trend", wrong]:
        write(tmp_path, "paper/main."+ext, source+include)
        assert "figure_not_linked" in codes(review(tmp_path, mode, dict(plot=record)))
    write(tmp_path, "paper/main."+ext, source+good)
    assert review(tmp_path, mode, dict(plot=record))["ok"]


def test_unknown_binding_outside_sections_is_caught_without_evidence_store(tmp_path):
    write(tmp_path, "paper/main.tex", r"\begin{document}\input{chapters/x}\end{document}")
    write(tmp_path, "paper/chapters/x.tex", r"\maVar{unknown}")
    assert "unknown_variable" in codes(runtime._binding_error(tmp_path))
    write(tmp_path, ".mh/writing_spec.json", {"output_mode":"docx"})
    write(tmp_path, "paper/main.md", "Value {{missing}}")
    assert codes(runtime._binding_error(tmp_path)) == {"unrendered_markdown"}
    marks = chr(96)
    text = marks + "{{example}}" + marks + "\n~~~\n{{code}}\n~~~"
    write(tmp_path, "paper/main.md", text)
    assert runtime._binding_error(tmp_path) is None
    write(tmp_path, "paper/main.md.in", text)
    assert bindings.render(tmp_path)["ok"]


def test_registering_one_number_does_not_cover_a_whole_paragraph(tmp_path):
    write(tmp_path, "paper/main.tex", "\\begin{abstract}\n" + r"提高 12.68\%，相比之下降低 7.5\%。" + "\n\\end{abstract}")
    loc = dict(path="paper/main.tex", line=2, quote=r"提高 12.68\%")
    record = dict(kind="claim", details=dict(displayed="12.68%", locations=[loc]))
    result = review(tmp_path, "latex", dict(gain=record))
    assert [w["value"] for w in result["warnings"]] == ["7.5%"]


def test_chart_neighbour_intrusion_and_explicit_legend_location(monkeypatch):
    monkeypatch.syspath_prepend(str(KIT_ROOT / "vendor" / "shared-scripts"))
    import plot_utils as plot
    import matplotlib.pyplot as plt
    fig, axes = plt.subplots(1, 2, figsize=(7, 3))
    try:
        axes[0].plot([1, 2], [1, 2], label="trial")
        assert plot.auto_legend(axes[0], where="upper left", outside=False).get_texts()
        axes[1].set_ylabel("axis B")
        axes[1].yaxis.set_label_coords(-0.4, .5)
        fig.canvas.draw()
        errors = plot._panel_layout_issues(fig, fig.canvas.get_renderer())
        assert any("axis B" in msg and "进入子图1" in msg for msg in errors)
    finally:
        plt.close(fig)


def test_visible_process_logs_and_statistical_limits(tmp_path):
    write(tmp_path, "paper/main.tex", r"""\begin{document}
本研究不能保证零盲区。
100 次独立试验中零失效。
备选图型经视觉评审后定稿。
\texttt{PROBLEM\_FACTS.json} 记录模型设定。
\appendix
PROBLEM_FACTS
\end{document}""")
    report = paper_audit.audit(tmp_path, compiled=False)
    assert report["ok"] and codes(report)=={"production_language","zero_failure_uncertainty"}
    assert [r["line"] for r in report["findings"] if r["code"]=="production_language"] == [4,5]
    row = next(r for r in report["findings"] if "upper95" in r)
    assert (1-row["upper95"])**100 == pytest.approx(.05)


def test_writing_gate_checks_inline_references_and_ignores_archived_sources(tmp_path, monkeypatch):
    monkeypatch.setenv("MATHAGENT_OFFLINE", "1")
    write(tmp_path, "paper/main.tex", r"""\begin{document}
\begin{thebibliography}{99}
\bibitem{abc} Manual item, doi:10.1234/abc
\end{thebibliography}
\end{document}""")
    write(tmp_path, "paper/main.md", """## 数据
参考文献 [1–3]。范围为 [2,5]，另取 $x=[8,9]$。
## 参考文献
[1] 条目，https://doi.org/10.1234/xyz。
[3] 某书（待核实）
## 附录 A
[4] 忽略。
""")
    write(tmp_path, "paper/references.bib", "@article{old,title={Archived title}}")
    tex = gates._check_bibliography(tmp_path, "latex")
    assert tex["status"] == "pass" and "行内条目 1 条" in tex["stdout"], tex
    md = gates._check_bibliography(tmp_path, "markdown")
    assert md["status"] == "warn" and "行内条目 2 条" in md["stdout"], md
    assert "未进行 DOI 在线核验" in md["stdout"] and "[3]" in md["stdout"]
    write(tmp_path, ".mh/writing_spec.json", dict(output_mode="docx"))
    notices = paper_audit.audit(tmp_path, compiled=False)["findings"]
    assert len(notices) == 1 and "[2]" in notices[0]["message"]


def test_network_requires_consent_and_respects_offline(monkeypatch):
    monkeypatch.syspath_prepend(str(KIT_ROOT / "vendor" / "shared-scripts"))
    from bib_authenticity_check import _online_allowed
    monkeypatch.delenv("MATHAGENT_OFFLINE", raising=False)
    assert not _online_allowed("auto", None)
    assert not _online_allowed("1", {"literature_mode": "local"})
    assert _online_allowed("auto", {"literature_mode": "free_public"})
    assert _online_allowed("1", None)
    monkeypatch.setenv("MATHAGENT_OFFLINE", "1")
    assert not _online_allowed("1", {"literature_mode": "aminer_if_configured"})


def test_pdf_review_includes_rendered_text(tmp_path):
    fitz = pytest.importorskip("fitz")
    write(tmp_path, "paper/main.tex", "A draft")
    with fitz.open() as pdf:
        pdf.new_page().insert_text((55, 60), "Unresolved Figure ?? and **0.00**")
        pdf.save(tmp_path/"paper/main.pdf")
    result = paper_audit.audit(tmp_path)
    assert result["ok"]
    assert {"pdf_markdown_emphasis","pdf_unresolved_reference"} <= codes(result)


def test_docx_failure_cannot_return_old_export(tmp_path, monkeypatch):
    write(tmp_path, "paper/main.md", "Text")
    write(tmp_path, "paper/main.docx", "old")
    monkeypatch.setattr(runtime, "run_python_script",
                        lambda *a, **kw: subprocess.CompletedProcess([],1,"","failed"))
    result = runtime.export_docx_paper(tmp_path, run_precheck=False)
    assert not result["ok"] and result["docx"] is None


@pytest.mark.parametrize("permit", [None, "1", "false", "typo"])
def test_missing_tex_packages_require_explicit_consent(tmp_path, monkeypatch, permit):
    write(tmp_path, "paper/main.tex", "example")
    env = {} if permit is None else {"MATHAGENT_TEX_AUTO_INSTALL":permit}
    monkeypatch.setattr(runtime.config, "build_tool_env", lambda **kw: env)
    monkeypatch.setattr(runtime,"find_binary",lambda name: "/miktex/bin/"+name)
    calls = []
    def fake(cmd, **kw):
        calls.append(cmd)
        return subprocess.CompletedProcess(cmd,1,"File 'report.sty' not found","")
    monkeypatch.setattr(runtime.subprocess, "run", fake)
    result = runtime.compile_latex_paper(tmp_path)
    assert not result["ok"]
    assert "report.sty" in result["error"]
    assert len(calls)==(2 if permit=="1" else 1)
    assert ("--enable-installer" in calls[-1]) == (permit=="1")


@pytest.mark.parametrize("unresolved", [True,False])
def test_final_pass_diagnostics_only(tmp_path, monkeypatch, unresolved):
    write(tmp_path, "paper/main.tex", "fixture")
    monkeypatch.setattr(runtime, "find_binary", lambda k:"/tex/bin/"+k)
    count = 0
    def fake(cmd, **kw):
        nonlocal count
        count += 1
        write(tmp_path,"paper/main.pdf","fresh output")
        warning = "LaTeX Warning: There were undefined references."
        return subprocess.CompletedProcess(cmd,0,warning if unresolved or count==1 else "", "")
    monkeypatch.setattr(runtime.subprocess, "run", fake)
    result = runtime.compile_latex_paper(tmp_path)
    assert result["ok"] != unresolved and bool(result["diagnostics"]) == unresolved


def test_missing_and_empty_bibliography_prevent_delivery(tmp_path, monkeypatch):
    write(tmp_path, "paper/main.tex", "fixture")
    write(tmp_path,"paper/main.aux",r"\bibdata{refs}")
    def fake(cmd, **kw):
        write(tmp_path,"paper/main.pdf","fresh output")
        write(tmp_path,"paper/main.bbl","")
        return subprocess.CompletedProcess(cmd,0,"","")
    monkeypatch.setattr(runtime.subprocess,"run",fake)
    for bib_available in [True,False]:
        monkeypatch.setattr(runtime, "find_binary", lambda k: "/tex/bin/"+k if bib_available or k!="bibtex" else None)
        result = runtime.compile_latex_paper(tmp_path)
        assert not result["ok"] and "BibTeX" in result["tail_log"]


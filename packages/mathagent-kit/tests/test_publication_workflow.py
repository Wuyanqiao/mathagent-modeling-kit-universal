"""Offline, synthetic questions. No installed skills or historical projects needed."""
from pathlib import Path
import json
import sys
import zipfile

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT/"src"), str(ROOT/"vendor/shared-scripts")]

from mathagent_kit import academic_review, blind_review, contest_rules, paper_audit, submission
import change_impact_audit as impact
import contest_preset_compliance_check as compliance
import compile_source_check
import figure_pdf_quality_check
import modeling_tex_policy
from tex_graphics import expand_graphics


def write(ws, path, value):
    file = ws/path
    file.parent.mkdir(parents=True,exist_ok=True)
    file.write_text(value if isinstance(value, str) else json.dumps(value),encoding="utf-8")
    return file


def pdf(ws, path, pages):
    fitz = pytest.importorskip("fitz")
    dest = ws/path
    dest.parent.mkdir(parents=True, exist_ok=True)
    with fitz.open() as doc:
        for text in pages:
            page = doc.new_page()
            if text:
                page.insert_text((80,80),text)
        doc.save(dest)
    return dest


def test_scoped_rule_precedence_and_conflicts():
    rule = dict(year=2032, kind="rules", source="rules.pdf", locator="§4", division="senior",
                clauses={"total_page_limit":20, "ai_disclosure":"required"})
    rules = [
        rule, dict(rule,year=2031,kind="notice",clauses={"total_page_limit":5}),
        dict(rule,kind="template",clauses={"total_page_limit":30}),
        dict(rule,kind="erratum",problem="D",clauses={"total_page_limit":25}),
        dict(rule,kind="notice",source="change.pdf",clauses={"total_page_limit":18}),
    ]
    ctx = {"year":"2032", "division":"senior","problem":"B","rules":rules}
    result=contest_rules.resolve("default-en", ctx)
    assert result["total_page_limit"]==18 and result["sources"]["total_page_limit"]["source"] == "change.pdf"
    assert result["rule_status"] == "scoped" and len(result["ignored_sources"])==2
    assert any(x["old"]==20 for x in result["conflicts"])
    rules.append(dict(rule,kind="notice",source="conflict.pdf",clauses={"total_page_limit":16}))
    conflict = contest_rules.resolve("default-en",ctx)
    assert conflict["unresolved"] and "total_page_limit" not in conflict
    rules.append(dict(rule,kind="erratum",source="resolve.pdf",clauses={"total_page_limit":23}))
    resolved = contest_rules.resolve("default-en",ctx)
    assert not resolved["unresolved"] and resolved["total_page_limit"] == 23
    assert "body_page_limit" not in contest_rules.resolve("apmcm-zh",{"year":2026})
    assert "body_page_limit" not in contest_rules.resolve("apmcm",{"year":2024})


def test_different_edition_policies_and_missing_eligibility():
    ctx = dict(year=2026,mode="official",ai_used=True)
    cn = contest_rules.resolve("cumcm",ctx)
    en = contest_rules.resolve("apmcm-docx",ctx)
    assert cn["ai_in_support"] and cn["body_start"]==2 and cn["forbid_toc"]
    assert en["body_page_limit"]==25 and en["header"]=="problem_team_page"
    assert en["unresolved"] and cn["unresolved"]
    assert not contest_rules.resolve("cumcm",dict(ctx,independent_work=True,human_verified=True))["unresolved"]
    assert contest_rules.resolve("mcm",{"year":2025})["rule_status"]=="partial"
    with pytest.raises(ValueError):
        contest_rules.validate_context(dict(ctx,rules=[{"year":2026,"clauses":{"total_page_limit":"25"}}]))


def test_headings_skip_toc_and_header(tmp_path):
    pages = ["Summary","Contents\nAppendix A ....... 6","Introduction","Results","Team 15\nPage 5 of 6\nIX. Appendix B","Source"]
    assert compliance._body_pages(tmp_path,pages,{},[]) == 4
    pages[4]="Team 15\nPage 5 of 6\nConclusion\nAppendix B"
    assert compliance._body_pages(tmp_path,pages,{},[]) == 5
    pages[1]="Contents\nReport on Use of AI ... 6"
    pages[-1]="Team # 123\nPage 6 of 6\nReport on Use of AI Tools\nDetails"
    assert compliance._ai_start(pages) == 5
    pages[-1]="We prepared a Report on Use of AI."
    assert compliance._ai_start(pages) is None
    write(tmp_path,".mh/writing_spec.json",{"official_rules":{"require_toc":True}})
    assert modeling_tex_policy.requires_toc(tmp_path/"paper")


def test_macro_refs_and_inactive_source(tmp_path):
    main = r"""
\documentclass{article}
\newcommand{\w}{.54\linewidth}
\newcommand{\panel}[2][\w]{\includegraphics[width=#1]{../figures/#2.pdf}}
\newcommand{\unused}{\includegraphics{absent.pdf}}
\begin{document}
\input{section}
\end{document}
"""
    section=r"\begin{figure}\panel{fig_temperature}\end{figure}"
    assert "width=.54" in expand_graphics(section,main)
    paper=write(tmp_path,"paper/main.tex",main).parent
    write(tmp_path,"paper/section.tex",section)
    write(tmp_path,"paper/archive.tex",r"\includegraphics{absent.pdf}")
    pdf(tmp_path,"figures/fig_temperature.pdf",["reference"])
    audit = impact.check_consistency(tmp_path)
    assert audit["status"]=="pass",audit
    errors,_ = compile_source_check.check_sources(paper,compiled=False)
    assert not any("不存在" in s for s in errors)
    assert figure_pdf_quality_check._include_widths(paper)["fig_temperature.pdf"][0][0] == .54
    write(tmp_path,"paper/section.tex",section.replace("temperature","pressure"))
    assert impact.check_consistency(tmp_path)["broken_refs"]


@pytest.mark.parametrize("abstract,body,missing",[
    ("0.731",".731",False),("0.731","0.73088",False),("0.731","0.7302",True),
    ("0.731","-0.731",True),("0.731","10.731",True),("73.1%","0.731",False),
    ("1.50e-7","1.50e-8",True),("0.123%","0.123",True)])
def test_numeric_precision(abstract,body,missing):
    assert bool(list(impact._rounded_missing(abstract,body))) == missing


def test_argument_scope_and_evidence_plan(tmp_path):
    write(tmp_path,"paper/main.md","# Methods\nIn these simulation draws the real-world probability was 64%.\n"
          "See accompanying manifest. Without the concession we lose money.\n")
    write(tmp_path,".mh/writing_spec.json",{"intake":{"subproblem_plans":{"q1":{"paradigm":"policy"}}}})
    result = paper_audit.audit(tmp_path,compiled=False)
    codes = {r["code"] for r in result["findings"]}
    assert {"internal_evidence_reference","relative_absolute_loss","scenario_as_probability"}<=codes
    assert "识别目标" in result["outline"]["questions"]["q1"]["evidence"]
    assert "证明" in academic_review.plan({"intake":{"subproblem_plans":{"q2":{"paradigm":"theory"}}}})["questions"]["q2"]["evidence"]


def test_companion_dual_renderer(tmp_path):
    pytest.importorskip("pypdfium2")
    pdf(tmp_path,"paper/main.pdf", ["Summary","Test"])
    pdf(tmp_path,"submission/appendix.pdf", [""])
    audit=paper_audit.audit(tmp_path)
    assert audit["publication"]["submission/appendix.pdf"]["pdfium_pages"] == 1
    assert {"attachment_blank_page","font_not_embedded"} <= {x["code"] for x in audit["findings"]}


def test_formal_rename_and_disclosure(tmp_path):
    rules = contest_rules.resolve("apmcm",dict(year=2026, mode="official", team="apmcm26335723",problem="D",
                                               ai_used=True, independent_work=True))
    spec = dict(official_rules=rules,intake={})
    codes = lambda: {i["code"] for i in submission.audit_outputs(tmp_path,spec)}
    assert {"official_file_missing","control_missing"} <= codes()
    src = pdf(tmp_path,"paper/main.pdf",["Summary"])
    pdf(tmp_path,"submission/Dapmcm26335723cns.pdf",["control"])
    pdf(tmp_path,"submission/AI工具使用详情.pdf",["disclosure"])
    dest=pdf(tmp_path,"submission/Dapmcm26335723.pdf",["earlier"])
    assert "stale_official_paper" in codes()
    dest.write_bytes(src.read_bytes())
    assert not codes()


def test_replay_uses_new_outputs_and_scope(tmp_path):
    write(tmp_path,"scenario.json",{"price":7})
    write(tmp_path,"code/model.py","def run(x):return x/3")
    script=write(tmp_path,"code/solve.py","""import json
from model import run
from pathlib import Path
x=json.loads(Path('scenario.json').read_text())['price']
Path('results/a.json').write_text(json.dumps({'a':run(x)}))
""")
    write(tmp_path,"code/audit_log.py","import subprocess\nsubprocess.run(['mma',*commands])")
    write(tmp_path,"README.md","python code/solve.py")
    write(tmp_path,"results/a.json",{"a":2.33333})
    req={"files":["README.md","results/a.json"]}
    package=submission.build(tmp_path,req)
    assert "scenario.json" in package["files"] and "code/audit_log.py" in package["omitted_internal"]
    task={"mode":"full","scripts":["code/solve.py"],"inputs":["scenario.json"],"expected":{"results/a.json":{"atol":1e-5}}}
    with pytest.raises(ValueError):
        submission.replay(tmp_path,task)
    assert submission.replay(tmp_path,{})["executed"]==[]
    assert submission.replay(tmp_path,task,trusted=True)["ok"]
    exact = dict(task,mode="cached",expected={"results/a.json":{}})
    assert submission.replay(tmp_path,exact,trusted=True)["comparison"]["results/a.json"]=="different_values"
    script.write_text("pass", encoding="utf-8")
    assert submission.build(tmp_path,dict(req,replace=True))["ok"]
    failed = submission.replay(tmp_path,task,trusted=True)
    assert not failed["ok"] and "scenario.json" in failed["error"]
    req["files"].append("scenario.json")
    assert submission.build(tmp_path,dict(req,replace=True))["ok"]
    assert submission.replay(tmp_path,task,trusted=True)["comparison"]["results/a.json"]=="missing"


def test_archive_rejects_ambiguous_members(tmp_path):
    with zipfile.ZipFile(tmp_path/"support_materials.zip","w") as z:
        z.writestr("../unrelated.txt","outside")
    assert not submission.replay(tmp_path,{})["ok"]


def test_review_lock_disagreement_and_rerun(tmp_path):
    pdf(tmp_path,"paper/main.pdf",["Evidence"])
    write(tmp_path,"data/problem.txt","Estimate treatment duration.")
    prepare=dict(op="prepare",id="first",questions=["q1"],files=["paper/main.pdf","data/problem.txt"],
                 reviewers=["A","B"],author_session="writer",models={"A":"alpha","B":"beta"})
    def submit(payload):
        return blind_review.run(tmp_path,{"id":"first",**payload})
    receipt=submit(prepare)
    finding={"cause":"gain", "evidence":"p.1 units incompatible", "points":3,"dimension":"data"}
    response=dict(op="receipt",status="reviewed",session="judge",reviewer="A",model="alpha",fresh=True,
                  digest=receipt["digest"],questions={"q1":"p.1 Conditions missing."},
                  recalculation="Sample edge cannot be verified from available data.",
                  counterexample="Exchanging assignments changes sign.",alternatives="Paired baseline.",
                  validity="Only in sample.",limitations="No grouping labels.",eligibility="Separate issue.",
                  report="Independent receipt",deductions=[finding])
    for bad in ({"session":"writer"},{"fresh":False},{"model":"silent replacement"},{"deductions":[finding,finding]}):
        with pytest.raises(ValueError):
            submit(dict(response,**bad))
    submit(response)
    assert submit({"op":"status"})["reviews"]=={}
    with pytest.raises(ValueError):
        submit({"op":"freeze"})
    with pytest.raises(ValueError):
        submit({"op":"debrief","analysis":"early"})
    submit(dict(response,reviewer="B",model="beta",session="judge2",deductions=[]))
    result=submit({"op":"freeze"})
    assert result["complete"] and result["reviews"]["A"]["total"]==97 and result["reviews"]["B"]["total"]==100
    assert submit({"op":"debrief","analysis":"investigate data"})["reviews"]==result["reviews"]
    with pytest.raises(ValueError):
        submit(dict(prepare,id="repeat"))
    write(tmp_path,"paper/main.pdf","revision")
    assert not submit({"op":"status"})["complete"]
    write(tmp_path,".mh/blind/first/r-A.json",{"status":"reviewed"})
    with pytest.raises(ValueError):
        submit({"op":"status"})


def test_missing_reviewer_preserved_and_not_complete(tmp_path):
    pdf(tmp_path,"paper/main.pdf",["Study"])
    write(tmp_path,"data/problem.txt","Design an experiment.")
    request = dict(op="prepare",id="one",questions=["q1"],files=["paper/main.pdf","data/problem.txt"],
                   reviewers=["A"],author_session="writer")
    with pytest.raises(ValueError):
        blind_review.run(tmp_path,dict(request,reviewers=["a","A"]))
    prepared = blind_review.run(tmp_path,request)
    blind_review.run(tmp_path,dict(op="receipt",id="one",reviewer="A",status="unavailable",
                                    reason="No approved model available.",digest=prepared["digest"]))
    result = blind_review.run(tmp_path,dict(op="freeze",id="one"))
    assert result["unavailable"] == ["A"] and result["frozen"] and not result["complete"]


@pytest.mark.parametrize("preset",["mcm","apmcm"])
def test_team_number_in_new_template_needs_official_mode(tmp_path,preset):
    source = (ROOT/"templates"/"latex"/"en"/preset/"main.tex").read_text(encoding="utf-8")
    ctx = {"year":2033,"problem":"B","team":"4382957"}
    for mode in ["research","practice","official"]:
        output=write(tmp_path,"paper/main.tex",source)
        contest_rules.configure_template(output,preset,contest_rules.resolve(preset,dict(ctx,mode=mode)))
        assert ("4382957" in output.read_text(encoding="utf-8")) == (mode=="official")


def test_apmcm_word_export_has_fields_and_header(tmp_path):
    from mathagent_kit import runtime
    import re
    write(tmp_path,"paper/main.md","""<!-- summary-sheet problem=C year=2031 control=PRACTICE -->
# A regression audit
## Summary
The absolute error was six.

<!-- pagebreak -->
<!-- toc -->
<!-- pagebreak -->
## Design
The outcome was measured after random assignment.
""")
    result = runtime.export_docx_paper(tmp_path,profile="competition_apmcm.json")
    assert result["ok"],result
    with zipfile.ZipFile(tmp_path/"paper"/"main.docx") as z:
        headers = "".join(z.read(k).decode() for k in z.namelist() if k.startswith("word/header") and k.endswith(".xml"))
        text = z.read("word/document.xml").decode()
    assert all(token in re.sub("<.+?>","",headers) for token in ("CPRACTICE","PAGE","NUMPAGES"))
    assert "TOC" in text and "APMCM" in text and "summary-sheet" not in text

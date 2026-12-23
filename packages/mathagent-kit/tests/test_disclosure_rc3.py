"""Local-only synthetic handbook fixtures. No team or event is impersonated."""
from __future__ import annotations
from pathlib import Path
import json

import fitz
import pytest

from mathagent_kit import ai_usage, evidence, contest_rules, submission, cli, mcp_server
import contest_preset_compliance_check as compliance


def write(f,x):
    f.parent.mkdir(exist_ok=True, parents=True)
    f.write_text(x if isinstance(x,str) else json.dumps(x),encoding="utf-8")


def init(w,preset="cumcm",*,used=True,year=2026,mode="official"):
    rules=contest_rules.resolve(preset,dict(year=year,mode=mode,ai_used=used,independent_work=True,
                                           human_verified=True,problem="C",team="abcd"))
    spec=dict(preset=preset,official_rules=rules,
              intake=dict(confirmed=True,ai_disclosure="record",preset=preset,deliverables=["paper"]))
    write(w/".mh/writing_spec.json",spec)
    return spec


def pdf(w,lines):
    f=w/"paper/main.pdf"
    f.parent.mkdir(parents=True,exist_ok=True)
    with fitz.open() as doc:
        for line in lines:
            page=doc.new_page()
            page.insert_text((55,81),line,fontsize=11,
                             fontname="china-s" if any(ord(c)>127 for c in line) else "helv")
        doc.save(f)


def event(**kw):
    return dict(dict(id="first",tool="Open example",model="Example v1",stage="data",use="Check missing counts",
                     interaction="Compare the denominator before filtering",adoption="Corrected the sample definition",
                     where="Table one",verification="Manually enumerated rows in the source",
                     reviewed_for_privacy=True),**kw)


def run(w,op,**kw):
    return evidence.run(w,"ai_usage",dict(op=op,**kw))


def check(w,res):
    assert run(w,"confirm",event=res["event"],human_reviewed=True,method="Independent manual fixture count")["ok"]


def approve(w,**kw):
    status=run(w,"status")
    box=dict(basis=status["basis"],paper=status["paper"],human_reviewed=True,all_tools_reported=True,
             requirements_reviewed=True,manual_review="Comparison with synthetic rules and final typeset file")
    return run(w,"approve",**dict(box,**kw))


def test_log_distinguishes_assistance_from_execution(tmp_path):
    w=tmp_path
    init(w)
    write(w/"DATA_SOURCES.json",dict(sources=[],scope="theory",no_data_reason="Symbolic assumption exercise",
                                  scope_limit="No empirical interpretation"))
    assert cli.main(["evidence","sources","--workspace",str(w)])==0
    blocks,err=mcp_server._call_tool("manage_evidence",dict(action="sources",workspace=str(w)))
    assert not err,blocks
    res=run(w,"status")
    assert res["observed"]["evidence"]==2 and not res["events"]
    assert not run(w,"draft")["drafts"]
    assert not res["team_attested"]
    body=(w/ai_usage.LOG).read_text()
    assert str(w) not in body
    assert all(json.loads(line)["kind"]=="observed" for line in body.splitlines())
    write(w/ai_usage.LOG,body.replace("mcp","other"))
    assert not run(w,"status")["ok"]


@pytest.mark.parametrize("bad",["D:\\user\\paper","/Users/local/private","https://personal.invalid/x",
                                "sk-abcd123456", "a@example.org","token=work","电话 123456789","a\nb",
                                "人工智能助手 <script>","[external](file:///tmp)","\\\\computer\\share"])
def test_sensitive_summaries_rejected(tmp_path,bad):
    init(tmp_path)
    assert not run(tmp_path,"record",**event(use=bad))["ok"]
    assert not (tmp_path/ai_usage.LOG).exists()


def test_national_statement_render_and_final_signoff(tmp_path):
    w=tmp_path
    spec=init(w)
    text="AI工具使用声明\n本参赛队在竞赛过程中使用了AI工具，主要用于数据清洗，详细使用情况见支撑材料。"
    pdf(w,["摘要","目录\nAI工具使用声明....2","参考文献"])
    record=run(w,"record",**event(use="核对清洗前的有效计数"))
    assert "statement_before_references" in run(w,"status")["pending"]
    assert not approve(w)["ok"]
    draft=run(w,"draft")
    assert draft["ok"],draft
    assert not draft["team_attested"]
    rendered=next(w/a for a in draft["drafts"] if a.endswith(".pdf"))
    with fitz.open(rendered) as doc:
        assert "核对清洗前" in doc[0].get_text()
    pdf(w,["摘要","研究方法",text,"参考文献"])
    assert not approve(w)["ok"]
    check(w,record)
    assert approve(w)["team_attested"]
    codes=lambda:{x["code"] for x in submission.audit_outputs(w,spec)}
    assert "ai_team_check_required" not in codes()
    assert "ai_detail_missing" in codes()
    pdf(w,["摘要","研究方法","参考文献",text])
    assert not run(w,"status")["team_attested"]
    assert "ai_team_check_required" in codes()
    assert not approve(w)["ok"]


def test_all_tools_listed_and_paginated(tmp_path):
    init(tmp_path)
    for n in range(29):
        assert run(tmp_path,"record",**event(id=f"step{n}",tool=f"Example number {n}",
                    use="数值求解与误差分析",adoption="检查不同步长的收敛阶，和解析解逐点比较，保留极端输入下的失败现象。"))["ok"]
    result=run(tmp_path,"draft")
    assert result["ok"],result
    rendered=next(tmp_path/a for a in result["drafts"] if a.endswith(".pdf"))
    assert len(result["events"])==29
    with fitz.open(rendered) as doc:
        assert len(doc)>1 and "number 28" in doc[-1].get_text()


def test_report_separate_from_count_and_dialogue_private(tmp_path):
    w=tmp_path
    init(w,"mcm")
    pages=["Summary Sheet","Table of Contents\nReport on Use of AI Tools     26"]+["Results"]*22+["References"]
    assert len(pages)==25
    pdf(w,pages+["Report on Use of AI Tools\nOpen example (Example v1)","Query 1\nWhich denominator?"])
    path="disclosure/interactions.json"
    write(w/path,[dict(query="Which denominator?",output="All observations")])
    result=run(w,"record",**event(dialogue=path))
    check(w,result)
    draft=run(w,"draft")
    assert draft["pending"]==[] and not draft["missing"]
    assert "Which denominator?" in (w/next(iter(draft["drafts"]))).read_text(encoding="utf-8")
    assert "Which denominator?" not in (w/ai_usage.LOG).read_text(encoding="utf-8")
    assert approve(w)["ok"]
    assert compliance.check_compliance(w)["metrics"]["counted_total_pages"]==25
    write(w/path,[dict(query="Edited",output="Replacement")])
    assert not run(w,"status")["team_attested"]
    pdf(w,pages+["Results"])
    assert "trailing_report_missing" in run(w,"status")["pending"]
    assert compliance.check_compliance(w)["metrics"]["counted_total_pages"]==26


def test_program_header_and_authorship_by_release(tmp_path):
    w=tmp_path
    init(w,"huawei")
    f=w/"code/example.py"
    write(f,"print(1)")
    p=event(stage="code",files=["code/example.py"],provider="Provider",release="2026-01-01")
    rec=run(w,"record",**p)
    assert "first.source_header" in run(w,"status")["pending"]
    check(w,rec)
    header=(w/next(iter(run(w,"draft")["drafts"]))).read_text(encoding="utf8")
    write(f,"# "+header+"\nprint(1)")
    assert "first.artifact_changed" in run(w,"status")["pending"]
    check(w,run(w,"record",**dict(p,id="update",supersedes="first")))
    pdf(w,["摘要","分析结果"])
    assert approve(w)["ok"]
    assert list(run(w,"status")["events"])==["update"]
    write(f,"print('changed')")
    assert not run(w,"status")["team_attested"]


def test_no_cross_year_nonuse_or_implicit_team_authority(tmp_path):
    init(tmp_path,"huawei",year=2032)
    record=run(tmp_path,"record",**event())
    assert "edition_or_requirements_unverified" in run(tmp_path,"draft")["pending"]
    assert not run(tmp_path,"confirm",event=record["event"],method="Never reviewed")["ok"]
    init(tmp_path,"cumcm",used=False)
    res=run(tmp_path,"draft")
    assert not res["drafts"] and "reported_assistance_conflicts_with_nonuse" in res["pending"]
    assert "ai_disclosure" not in contest_rules.resolve("huawei",dict(year=2032))
    assert contest_rules.resolve("mcm",dict(year=2026,problem="B"))["documents"]==["one-page letter"]
    assert contest_rules.resolve("mcm-docx",dict(year=2026,problem="A"))["documents"]==[]

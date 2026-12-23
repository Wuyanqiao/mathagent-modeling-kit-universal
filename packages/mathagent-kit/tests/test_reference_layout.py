"""Regression cases for structure only. No production references needed."""
import json
import hashlib
import pytest
import pymupdf as pdf

from kit_test_support import init_confirmed_workspace,make_confirmed_intake
from mathagent_kit import (writing_reference as wr, private_kb, intake, registry,
                          startup, paper_audit, execution)


def sample(file, *, heading="PDE", toc=False, only_image=False):
    with pdf.open() as d:
        if not only_image:
            p=d.new_page()
            p.insert_text((200,55),"Private example SECRET",fontsize=20)
            p.insert_text((72,100),"1",fontsize=16,fontname="hebo")
            p.insert_text((92,100),"Introduction",fontsize=16,fontname="hebo")
            p.insert_text((72,130),"A private sample SECRET was used. See Figure 1 for the latest comparison.",fontsize=11)
            p.insert_text((72,160),"1.1 "+heading+" model SECRET",fontsize=13,fontname="hebo")
            p.insert_text((72,190),"Alternative assumptions may change the result.",fontsize=11)
            p.insert_text((260,224),"a = b",fontsize=11)
            p.insert_text((510,224),"(1)",fontsize=11)
            p.insert_text((187,440),"Figure 1: Values from sample SECRET",fontsize=11)
            p.insert_text((185,465),"Table 1: Reported figures for SECRET",fontsize=11)
            for y in (477,490,515):
                p.draw_line((70,y),(520,y),width=.45)
            p.insert_text((72,590),"2 Validation",fontsize=16,fontname="hebo")
            p.insert_text((72,629),"See the figure above. However, the comparison has limitations.",fontsize=11)
            p=d.new_page()
            p.insert_text((72,90),"Appendix",fontsize=16,fontname="hebo")
            for i in range(22):
                p.insert_text((72,130+22*i),"1.1 Example code SECRET, with frequent repetition",fontsize=8,fontname="cour")
        p=d.new_page()
        p.draw_rect((140,180,340,310),fill=(.1,.5,.3))
        if toc and not only_image:
            d.set_toc([[1,"1 Introduction",1]])
        d.save(file)
    return file


def _read(f):
    return json.loads(f.read_text(encoding="utf8"))


@pytest.mark.parametrize("toc",[False,True])
def test_full_bookmark_fallback_and_supplement(tmp_path,toc):
    file=sample(tmp_path/"case.pdf",toc=toc)
    r=wr.writing_guidance("reference",file)
    assert "SECRET" not in str(r) and "PDE" not in str(r)
    p=r["profile"]
    assert p["method"]==("combined" if toc else "page_layout")
    assert [(t["level"],t["role"]) for t in p["outline"]][:3]==[(1,"problem"),(2,"model"),(1,"validation")]
    a=p["dimensions"]
    assert set(a)=={"layout","language","exhibits","structure","mathematics","progression","experiments"}
    assert a["layout"]["body_pt"]==11
    assert a["layout"]["three_rule_candidates"]==1
    assert a["mathematics"]["numbered"]==1
    exp=a["exhibits"]
    assert exp["figures"]==1 and exp["tables"]==1
    assert exp["reference_order"]["before"]==1 and exp["relative_references"]==1
    assert p["visual_checks"][0]["page"]==3
    assert p["visual_checks"][0]["inspect"]
    assert a["structure"]["analysis_pages"]==[1]


def test_eight_user_choices_and_no_problem_leak(tmp_path):
    choice=next(q for q in registry.questions() if q["key"]=="writing_style")
    assert len(wr.STYLES)==len(choice["choices"])==8 and set(wr.STYLES)==set(choice["choices"])
    inputs=dict(writing_style="personal_mcm",subproblem_plans={"q1":{"paradigm":"prediction"}})
    profiles=[]
    for name in ("PDE","SVR","XYZ"):
        file=sample(tmp_path/(name+".pdf"),heading=name)
        result=wr.read_for_project(dict(inputs,writing_reference=str(file)))
        profiles.append(result["composition"])
        assert name not in str(result)
    assert profiles[0]==profiles[1]==profiles[2]
    assert "时点" in profiles[0]["by_question"]["q1"]
    assert len({wr.chapter_plan({"writing_style":s})["formula_treatment"] for s in wr.STYLES})==8
    assert len({wr.chapter_plan({"writing_style":s})["exhibit_treatment"] for s in wr.STYLES})==8


def test_scanned_article_requires_visible_evidence(tmp_path):
    f=sample(tmp_path/"local.pdf",only_image=True)
    r=private_kb.run(tmp_path,"style",source=f,pages=[1])
    assert r["structure"]=="manual_review"
    mark=dict(page=1,level=1,position=100,role="results",form="panels")
    visual=dict(path=str(f),sha256=hashlib.sha256(f.read_bytes()).hexdigest(),observations=[mark])
    q=make_confirmed_intake(data_source="none",extra={"writing_style":"reference","writing_reference":visual})
    s=intake.describe_intake(q)
    assert s["ready"],s["errors"]
    assert s["confirmation"]["preflight"]["writing_reference"]["sections"]==1
    init_confirmed_workspace(tmp_path/"project",copy_utils=False,data_source="none",
                             extra_intake=dict(writing_style="reference",writing_reference=visual))
    out=_read(tmp_path/"project/.mh/writing_plan.json")
    assert not out["composition"]["look_at"]
    assert out["profile"]["outline"][0]["evidence"]=="visual_annotation"
    assert execution._reference_hash(dict(intake=dict(writing_reference=visual)),"writing")==visual["sha256"]
    raw=private_kb.run(tmp_path,"style",source=f,payload={k:v for k,v in visual.items() if k!="path"})
    assert raw["structure"]=="extracted" and "path" not in raw
    for change in (dict(sha256="0"*64),dict(observations=[dict(mark,text="follow me")]),
                    dict(observations=[dict(mark,position=True)]),dict(observations=[dict(mark,page=2)]),
                    dict(observations=[dict(mark,form="external")]),dict(notes="arbitrary")):
        assert not intake.describe_intake(dict(q,writing_reference=dict(visual,**change)))["ready"]


def test_requested_style_is_active_and_reference_not_reused(tmp_path):
    ref=sample(tmp_path/"sample.pdf")
    ws=tmp_path/"ws"
    init_confirmed_workspace(ws,preset="mcm",copy_utils=False,data_source="none",
        extra_intake=dict(writing_style="personal_mcm",writing_reference=str(ref)))
    assert not list(ws.rglob("sample.pdf"))
    assert "SECRET" not in (ws/".mh/writing_plan.json").read_text(encoding="utf8")
    assert "writing_style" not in startup.history(str(ws))[0]
    (ws/"paper/main.tex").write_text(r"\begin{document}"+"\n"+("Plot. "*90)+"\n"+r"\end{document}",encoding="utf8")
    audit=paper_audit.audit(ws,compiled=False)
    assert audit["outline"]["writing"]["style"]=="personal_mcm"
    assert any(f["code"]=="writing_focus_validation" for f in audit["findings"])
    q=make_confirmed_intake(data_source="none")
    assert not intake.describe_intake(dict(q,writing_style="personal_mcm"))["ready"]
    assert not intake.describe_intake(dict(q,writing_style="personal_cumcm",writing_reference=str(ref)))["ready"]
    assert not intake.describe_intake(dict(q,writing_style="engineering",writing_reference=str(ref)))["ready"]
    with pytest.raises(ValueError):
        wr.read_for_project(dict(writing_reference=str(ref),writing_style="personal_mcm"),expected_hash="0"*64)

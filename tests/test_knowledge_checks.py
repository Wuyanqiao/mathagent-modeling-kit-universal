import copy
import json
from pathlib import Path

import pytest

from mathagent_kit import private_kb as kb


def source(tmp_path):
    p=tmp_path/"note.md"
    p.write_text("detector response\nexpected readings\n",encoding="utf8")
    sid=kb.run(tmp_path,"mount",source=p)["added"][0]
    return p,dict(intent="identification",type="identity",family="gain_calibration",
                  anchors=[dict(source=sid,page=i,role=role,inspected=True)
                           for i,role in [(1,"law"),(2,"answer")]],
                  spec=dict(variables=["x"],lhs="(x+1)**2-x**2",rhs="2*x+1",
                            probes=[dict(values={"x":1},expected=3),dict(values={"x":-1},expected=-1)]))


def trial(ws,p,act):
    return kb.run(ws,act,entry="k_check",payload=p)


def test_dual_checks_are_local_and_revocable(tmp_path):
    f,p=source(tmp_path)
    d=trial(tmp_path,p,"draft")
    assert d["state"]=="draft_unverified" and not d["verified"]
    with pytest.raises(ValueError):
        trial(tmp_path,p,"publish")
    matched=trial(tmp_path,p,"verify")
    assert matched["independent"] and matched["symbolic"] and matched["verified"]
    search=lambda **kw:kb.run(tmp_path,"search",topic="identification",**kw)["project_index"]
    assert not search()
    trial(tmp_path,p,"publish")
    assert search()[0]["applicability"]=="unassessed"
    assert not search(excluded_families=["gain_calibration"])
    kb.run(tmp_path,"disable")
    assert not search()
    kb.run(tmp_path,"enable")
    assert "(x+1)" not in (tmp_path/kb.INDEX).read_text(encoding="utf8")
    f.write_text("modified",encoding="utf8")
    assert not search()
    assert kb.run(tmp_path,"status")["derived"]["k_check"]=="stale"
    with pytest.raises(ValueError):
        trial(tmp_path,p,"verify")
    assert kb.run(tmp_path,"unmount",everything=True)["revoked"]["derived"]==["k_check"]
    assert f.exists()


@pytest.mark.parametrize("kind",["ocr","role","visual","probes","lhs","symbolic","altered"])
def test_no_one_sided_promotion(tmp_path,kind):
    _,p=source(tmp_path)
    if kind=="ocr":
        p.update(issues=["ocr"],alternatives=["text that should stay private"])
    if kind=="role":
        p["anchors"].pop()
    if kind=="visual":
        p["anchors"][0]["inspected"]=False
    if kind=="probes":
        p["spec"]["probes"][0]["expected"]=5
    if kind=="lhs":
        p["spec"]["lhs"]="print(1)"
    if kind=="symbolic":
        p["spec"]["rhs"]="2*x+x**2"  # agrees at x=±1 only
    trial(tmp_path,p,"draft")
    if kind=="altered":
        p["spec"]["lhs"]="x+1"
        with pytest.raises(ValueError):
            trial(tmp_path,p,"verify")
        return
    r=trial(tmp_path,p,"verify")
    assert not r["verified"] and r["state"]=="draft_unverified"
    assert "stay private" not in (tmp_path/kb.INDEX).read_text(encoding="utf8")
    with pytest.raises(ValueError):
        trial(tmp_path,p,"publish")
    assert trial(tmp_path,p,"withdraw")["withdrawn"]=="k_check"


def test_visual_binding_and_cross_document_dependency(tmp_path):
    import pymupdf
    _,p=source(tmp_path)
    f=tmp_path/"source.pdf"
    with pymupdf.open() as doc:
        doc.new_page().insert_text((35,35),"readings")
        doc.save(f)
    sid=kb.run(tmp_path,"mount",source=f)["added"][0]
    p["anchors"][0].update(source=sid,clip=[0,0,.50,.5])
    wrong=copy.deepcopy(p)
    wrong["anchors"][0]["clip"]=[.6,.6,.7,.7]
    with pytest.raises(ValueError,match="Empty region"):
        trial(tmp_path,wrong,"draft")
    trial(tmp_path,p,"draft")
    assert trial(tmp_path,p,"verify")["verified"]
    assert kb.run(tmp_path,"unmount",source_id=sid)["revoked"]["derived"]==["k_check"]


@pytest.mark.parametrize("kind",["vector_closeness","secant_support"])
def test_other_numeric_paths(tmp_path,kind):
    _,p=source(tmp_path)
    p["type"]=kind
    if kind=="vector_closeness":
        p["spec"]=dict(matrix=[[3,4],[2,1]],reported=[1,0],directions=["benefit"]*2,digits=5)
    else:
        p["spec"]=dict(time=[0,1,2,3,4],values=[2,1,None,3,5],reported_count=2,valid_indices=[0,4])
    trial(tmp_path,p,"draft")
    assert trial(tmp_path,p,"verify")["verified"]

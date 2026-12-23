import json
from pathlib import Path

import pytest

from mathagent_kit import co_research as co, execution, execution_policy, execution_checks, coordination


def put(w,name,doc):
    f=w/name
    f.parent.mkdir(parents=True,exist_ok=True)
    f.write_text(doc if isinstance(doc,str) else json.dumps(doc),encoding="utf8")
    return f


def command(w,action,**payload):
    r=execution.run(w,action,payload)
    assert r.get("ok"),r
    return r


def claim(w,key,owner="author",**extra):
    return command(w,"claim",task=key,owner=owner,**extra)["complete_with"]


def ready(w):
    put(w,".mh/writing_spec.json",{"intake":dict(execution_rhythm="subproblem_co_research",data_source="workspace_data",
        confirmed=True,decision_checkpoints="milestone_summary",subagent_mode="auto",deliverables=["paper","code"])})
    command(w,"initialize")
    for name,outputs in [
        ("analysis",{"PROBLEM_ANALYSIS.md":"Determine the average distance, then convert its units.",
                     "SUBPROBLEM_DAG.json":{"subproblems":[dict(id="q1"),dict(id="q2",depends_on=["q1"]),dict(id="q3")]}}),
        ("data",{"data/source.csv":"length,part,split\n3,a,train\n5,b,train\n50,a,test\n","DATA_AUDIT.md":"One observation reserved."}),
        ("modeling",{"MODELING_REPORT.md":"Mean distance on a line segment. Verify by a separate sum."}),
    ]:
        lease=claim(w,name)
        for f,data in outputs.items():
            put(w,f,data)
        result=command(w,"complete",**lease)
    assert set(result["ready"])=={"micro_eda.q1","micro_eda.q3"}


def approve(w):
    token=claim(w,"micro_eda.q1")
    cfg=dict(path="data/source.csv",columns=["length"],split={"column":"split","development":["train"]})
    report=command(w,"probe",input=cfg,**token)
    assert report["summary"]["rows"]==2 and report["summary"]["columns"]["length"]["median"]==4
    put(w,"research/q1/micro_eda.json",dict(question="What is the average distance?",risk="Missing samples may dominate.",
        implication="Keep the denominator fixed.",input=cfg,summary=report["summary"],upstream=report["upstream"]))
    command(w,"complete",**token)
    token=claim(w,"proposal_card.q1")
    put(w,"research/q1/proposal.json",dict(objective="Average distance",derivation="Divide the sum by the count.",
        assumptions="All distances use metres.",baseline="Pairwise arithmetic mean",falsifier="Mismatched length units.",
        validation="Separate calculation using a stable sum.",solution="Average observed values only.",
        figures=[],no_figure_reason="A single number with no distributional claim."))
    receipt=command(w,"complete",**token)
    assert receipt["status"]=="awaiting_approval"
    assert not execution.run(w,"claim",dict(task="solve_and_plot.q1",owner="author"))["ok"]
    assert not execution.run(w,"approve",dict(task="proposal_card.q1",confirmed=False,rationale="test"))["ok"]
    command(w,"approve",task="proposal_card.q1",confirmed=True,rationale="test fixture accepts scope")


def solve(w):
    ticket=claim(w,"solve_and_plot.q1",outputs=["code/length.py"])
    p=put(w,"results/q1.json",{"mean":4})
    script=put(w,"code/length.py","from statistics import mean\nprint(mean([3,5]))")
    meta={"files":{"results/q1.json":execution_checks.fingerprint(p)},"figures":{},
          "scripts":{"code/length.py":execution_checks.fingerprint(script)},
          "domain":"Complete pairs", "limits":"Development rows only.",
          "parameters":{"mean":{"field":"mean","value":4,"unit":"m"}}}
    put(w,"handoff_q1.json",meta)
    command(w,"complete",**ticket)
    return meta


@pytest.mark.parametrize("config",[
    {"development_only":True},
    {"split":{"column":"split","development":["test"]}},
    {"split":{"column":"part","development":["a"]}},
    {"split":{"column":"split","development":["absent"]}},
    {},
])
def test_reject_unsafe_micro_probe(tmp_path,config):
    put(tmp_path,"data/source.csv","value,split,part\n1,train,a\n8,test,a")
    with pytest.raises(ValueError):
        co.probe(tmp_path,{"parents":[]},dict(config,path="data/source.csv",columns=["value"]))


def test_approval_revision_and_transitive_invalidation(tmp_path):
    w=tmp_path.resolve()
    ready(w)
    approve(w)
    solve(w)
    key="result_critique.q1"
    assert not execution.run(w,"claim",dict(task=key,owner="author"))["ok"]
    token=claim(w,key,"inspector")
    r=command(w,"revise",**token,target="proposal_card",reason="Clarify the recorded units.")
    assert r["revision_count"]==1 and r["returned_to"] in r["ready"]
    assert not execution.run(w,"complete",token)["ok"]
    token=claim(w,"proposal_card.q1")
    path=w/"research/q1/proposal.json"
    proposal=json.loads(path.read_text())
    proposal["solution"]+=" Distances in metres."
    put(w,"research/q1/proposal.json",proposal)
    assert command(w,"complete",**token)["status"]=="awaiting_approval"
    command(w,"approve",task="proposal_card.q1",confirmed=True,rationale="test second receipt")
    meta=solve(w)
    token=claim(w,key,"inspector")
    critique=dict(transfer=execution_policy.digest(meta),decision="accept",finding="mean of four metres",
        counterevidence="The test value is higher.",limitations="Two rows only.",
        downstream="Retain metres in the next question.",metrics=meta["parameters"],reviewed_figures={})
    put(w,"research/q1/critique.json",critique)
    r=command(w,"complete",**token)
    assert {"micro_eda.q2","micro_eda.q3","write_question.q1"}==set(r["ready"])
    q2=claim(w,"micro_eda.q2")
    upstream=command(w,"probe",**q2)["upstream"]
    assert upstream["q1"]["parameters"]["mean"]["unit"]=="m"
    put(w,"results/q1.json",{"mean":6})
    state=command(w,"status")["tasks"]
    assert state["solve_and_plot.q1"]["status"]=="stale" and state["result_critique.q1"]["status"]=="stale"
    assert state["micro_eda.q2"]["blocked_reason"] and state["micro_eda.q3"]["status"]=="pending"


def test_minimal_return_and_blind_context(tmp_path):
    w=tmp_path.resolve()
    ready(w)
    d=command(w,"context",task="review")
    assert not {"parents","returns","model_design","facts"}.intersection(d)
    t=command(w,"claim",task="micro_eda.q1",owner="explorer",delegated=True)
    assert t["packet"]["task"]=="micro_eda.q1"
    assert "q2" not in str(t["packet"])
    doc=dict(equations=[],parameters={},metrics={},failures=[],downstream="Retain two train samples.",
             omitted={k:"Only the input scope is being checked." for k in ("parameters","equations","metrics","failures")})
    file="results/new.json"
    put(w,file,{"x":0})
    with pytest.raises(ValueError):
        coordination.summarize(w,{"role":"data"},dict(doc,metrics={"sample":{"value":1,"unit":"m","path":file,"field":"x"}}),[file])
    with pytest.raises(ValueError):
        coordination.summarize(w,{"role":"data"},dict(doc,downstream="robot_id=hidden"),[])
    assert coordination.summarize(w,{"role":"data"},doc,[])["downstream"]==doc["downstream"]
    assert not execution.run(w,"complete",dict(t["complete_with"]))["ok"]

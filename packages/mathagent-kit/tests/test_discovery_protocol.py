"""Executable adversarial cases, using no competition materials."""
from __future__ import annotations

import json

import numpy as np
import pytest

from mathagent_kit import baselines, design, discovery, evidence, execution_checks, proofs, startup


def save(ws, name, data):
    path = ws / name
    path.parent.mkdir(exist_ok=True, parents=True)
    path.write_text(json.dumps(data), encoding="utf-8")


def workspace(ws, kind="model_discovery", **extra):
    answers = dict(confirmed=True, deliverables=["paper"], problem_scope="1",
                   subproblem_plans={"q1": dict(validation=kind, **extra)})
    save(ws, ".mh/writing_spec.json", {"intake": answers})
    return answers


def case(fn):
    g = discovery.guide()
    data, test = g["development.json"], g["holdout.json"]
    for r in data["fit"] + data["calibration"] + test["test"]:
        r["y"] = fn(r["x"][0])
    return data, test


def run(ws, key, sample, **kwargs):
    save(ws, key+".json", sample)
    return evidence.run(ws, "verify", dict(id=key, path=key+".json", subproblem="q1", **kwargs))


def test_frozen_equation_replays_and_propagates_stale(tmp_path):
    answers = workspace(tmp_path)
    g = discovery.guide()
    data, test = case(lambda x: 100*x/(x+.72))
    save(tmp_path, "development.json", data)
    assert not evidence.run(tmp_path, "propose", dict(g["propose"],subproblem="q2"))["ok"]
    proposal = evidence.run(tmp_path, "propose", g["propose"])
    assert proposal["ok"], proposal
    plan = proposal["record"]["details"]
    assert plan["candidate"]["family"] == "refined"
    assert plan["candidate"]["terms"][0][0] == "saturate"
    assert not run(tmp_path,"wrong",test)["ok"]
    rec = run(tmp_path,"held",test,depends_on=["shape"])
    assert rec["ok"],rec
    score = rec["record"]["details"]
    assert score["meets_threshold"] and score["rmse"] < 1.e-5
    assert not list(execution_checks._validation_findings(tmp_path, answers, evidence._store(tmp_path)))
    assert not run(tmp_path,"again",test,depends_on=["shape"])["ok"]
    assert evidence.run(tmp_path, "propose", dict(g["propose"],id="new"))["ok"]
    assert not run(tmp_path,"retry",test,depends_on=["new"])["ok"]
    data["minimum_gain"] = 20
    save(tmp_path,"development.json",data)
    assert not evidence.run(tmp_path,"propose",dict(g["propose"],replace=True))["ok"]
    audit = evidence.run(tmp_path,"trace",dict(id="held"))
    assert audit["stale"] == ["shape","held"]


def test_fit_never_sees_test_and_keeps_negative_results():
    g = discovery.guide()
    data, test = g["development.json"], g["holdout.json"]
    with pytest.raises(ValueError):
        discovery.propose(dict(data, test=test["test"]))
    plan = discovery.propose(data)
    trial = discovery.evaluate(plan,data,test)
    assert not trial["meets_threshold"] and trial["rmse"] < 1e-10
    assert len(plan["candidate"]["terms"]) == 2
    data, test = case(lambda x: 100*x/(1+x))
    plan = discovery.propose(data)
    first = discovery.evaluate(plan,data,test)
    for r,v in zip(test["test"],first["reference_predictions"]):
        r["y"] = v
    last = discovery.evaluate(plan,data,test)
    assert first["predictions"] == last["predictions"] and first["meets_threshold"]
    assert last["ok"] and last["gain"] < 0 and not last["meets_threshold"] and last["case_losses"]
    test["test"][0]["id"] = data["fit"][0]["id"]
    with pytest.raises(ValueError,match="重叠"):
        discovery.evaluate(plan,data,test)
    test["test"] = [dict(row,id="new"+row["id"]) for row in data["calibration"]]
    report = discovery.evaluate(plan,data,test)
    assert report["test_overlap"] == 4 and not report["meets_threshold"] and report["warnings"]


def test_nonmonotonic_slopes_and_collinearity():
    data, _ = case(lambda x: 1 - x*1e-6)
    with pytest.raises(ValueError,match="约束"):
        discovery.propose(data)
    for row in data["fit"]:
        row["x"] = [1]
    with pytest.raises(ValueError,match="不可辨识"):
        discovery.propose(data)


@pytest.mark.parametrize("op", ["gate", "couple"])
def test_learned_interactions_and_derivatives(op):
    rng = np.random.default_rng(583)
    data = []
    for i,(x,z) in enumerate(rng.uniform(.02,1,size=(62,2)).tolist()):
        y = z * (max(0.,x-.43) if op=="gate" else x/(.28+x))
        data.append(dict(id=str(i),x=[x,z],y=y))
    p = dict(features=["x","z"],fit=data[:40],calibration=data[40:50],minimum_gain=1e-4,
             max_terms=1,through_origin=True)
    plan = discovery.propose(p)
    r = discovery.evaluate(plan,p,dict(kind="model_discovery",test=data[50:]))
    assert plan["candidate"]["terms"][0][0] == op and r["rmse"] < 1e-6 and r["meets_threshold"]
    term = [op,0,.5,1]
    for axis in [0,1]:
        a = np.array([[.5,.8],[.2,.3],[.7,.9]])
        for sign in [1,-1]:
            b = a.copy()
            b[:,axis] += sign * 1e-7
            approx = (discovery._value(b,term)-discovery._value(a,term))/(sign*1e-7)
            assert discovery._derivative(a,term,axis,sign>0) == pytest.approx(approx,abs=1e-6)


@pytest.mark.parametrize("task",["inventory","forecast"])
def test_arena_requires_selection_and_candidate(tmp_path,task):
    answers = workspace(tmp_path, "baseline_arena")
    sample = baselines.guide()[task]
    early = dict(sample, stage="select",series=sample["series"][:sample["test_start"]])
    early.pop("candidate")
    early.pop("scenario_ids",None)
    s = run(tmp_path,"prior",early)
    assert s["ok"] and s["record"]["kind"]=="reference_selection"
    assert run(tmp_path,"single",sample)["ok"]
    def missing():
        return list(execution_checks._validation_findings(tmp_path,answers,evidence._store(tmp_path)))
    assert missing()
    assert not run(tmp_path,"bad",sample,depends_on=["prior"])["ok"]
    sample["selection_id"] = s["record"]["details"]["selection_id"]
    assert run(tmp_path,"paired",sample,depends_on=["prior"])["ok"]
    assert not missing()


def test_explicit_certificate_links_statement_and_review(tmp_path):
    a = workspace(tmp_path, "proof_certificate",baseline="exempt",reason="theorem")
    assert startup.proof_only(a) and design.required(a)
    formal = proofs.example()
    row = dict(question="证明差分恒等式",assumption="实变量",falsifier="构造差值非零的点",
               reason="理论问题",formal_statement=formal)
    save(tmp_path,design.PATH,{"q1":row})
    assert not run(tmp_path,"irrelevant",dict(formal,lhs="x",rhs="x"))["ok"]
    result = run(tmp_path,"identity",formal)
    assert result["ok"],result
    def final(**kwargs):
        save(tmp_path,"results/validation.json",{"subproblems":{"q1":dict(
            certificate="identity",formal_statement=formal,**kwargs)}})
        return design.assess(tmp_path,{"intake":a},{"final":True})["ok"]
    assert not final(proof="略",bridge="略",boundary_cases="略")
    check = dict(proof="左右分别展开后合并项",bridge="d 是增量，x 是原状态",boundary_cases="d=0 时差分消失")
    assert final(**check)
    row["formal_statement"]=dict(formal,lhs="x",rhs="x")
    save(tmp_path,design.PATH,{"q1":row})
    assert not final(**check)


def test_precommitted_lp_solution_is_part_of_theorem(tmp_path):
    workspace(tmp_path,"proof_certificate",baseline="exempt",reason="LP")
    sample = proofs.guide()["examples"]["lp_optimality"]
    statement = {k:v for k,v in sample.items() if k!="y"}
    save(tmp_path,design.PATH,{"q1":{"formal_statement":dict(statement,x=[True,2])}})
    assert not run(tmp_path,"lp",sample)["ok"]
    save(tmp_path,design.PATH,{"q1":{"formal_statement":statement}})
    assert run(tmp_path,"lp",sample)["ok"]


def test_higher_scoring_unreported_rival_limits_conclusion():
    def trial(v):
        return dict(value=v,role="alternative",constraints_ok=True)
    d = dict(subproblem="q1",metric="MAE",lower_is_better=True,winner="other",
             runs=dict(weak=trial(3),candidate=trial(2),other=trial(1)))
    plan = dict(metric="MAE",lower_is_better=True,candidate="candidate",reference_run="weak",minimum_gain=.5)
    result = design._compare(d,plan,"q1",False)
    assert result["meets_threshold"] and result["gain_vs_best_observed"] == -1 and not result["supports_change"]


def test_official_origin_requires_review_of_exact_bytes(tmp_path):
    a = workspace(tmp_path,"simulation",baseline="exempt",reason="校验日志")
    sample = dict(kind="simulation",source="official",episodes=[dict(case_id="a",success=True)],reported_rate=1.)
    save(tmp_path,"native.json",[dict(case_id="a",success=True,receipt_id="a1")])
    r = run(tmp_path,"official",sample,inputs=["native.json"])
    assert r["ok"]
    def audit(mode):
        return execution_checks._simulation_audit(tmp_path,dict(a,simulation_mode=mode),evidence._store(tmp_path))
    assert audit("archived")["verified"] == ["q1"]
    review = audit("official")
    assert not review["verified"]
    item = review["findings"][0]
    save(tmp_path,".mh/decisions.json",dict(decisions=[dict(id=item["decision_id"],status="decided",
         chosen="verified",actor="user",rationale="checked the original export")]))
    assert audit("official")["origin_review"] == ["official"]


@pytest.mark.parametrize("query",["improve demand forecasting","do not prove coverage","严格证明并计算下界"])
def test_mixed_questions_not_routed_as_theory_only(query):
    assert design.route(query)!="proof"


@pytest.mark.parametrize("kind",["model_discovery","forecast","inventory","knapsack"])
def test_match_independent_calculation_to_actual_comparison_vectors(tmp_path,kind):
    validator = "model_discovery" if kind=="model_discovery" else "baseline_arena"
    workspace(tmp_path,validator)
    row = dict(reference_run="ref",candidate="model",lower_is_better=True,minimum_gain=.01)
    if kind=="model_discovery":
        g = discovery.guide()
        save(tmp_path,"development.json",g["development.json"])
        assert evidence.run(tmp_path,"propose",g["propose"])["ok"]
        r=run(tmp_path,"ver",g["holdout.json"],depends_on=["shape"])
        calc=r["record"]["details"]
        row["metric"]="rmse"
        table=dict(test_ids=calc["test_ids"],actual=[x["y"] for x in g["holdout.json"]["test"]],
                   predictions=dict(ref=calc["reference_predictions"],model=calc["predictions"]))
    else:
        p=baselines.guide()[kind]
        deps = []
        if kind!="knapsack":
            early=dict(p,stage="select", series=p["series"][:p["test_start"]])
            early.pop("candidate")
            early.pop("scenario_ids",None)
            p["selection_id"]=run(tmp_path,"choice",early)["record"]["details"]["selection_id"]
            deps=["choice"]
        r=run(tmp_path,"ver",p,depends_on=deps)
        calc=r["record"]["details"]
        row["metric"]=calc["metric"]
        report=calc["evaluation"]
        if kind=="knapsack":
            row["lower_is_better"]=False
            table=dict(mode="aggregate",test_ids=["one"],reduction="sum",
                       values=dict(ref=[report["selected_score"]],model=[report["candidate"]["value"]]))
        else:
            y=p["series"][p["test_start"]:]
            pred=dict(ref=report["selected_predictions"],model=p["candidate"]["predictions"])
            ids=list(range(len(y)))
            if kind=="forecast":
                table=dict(test_ids=ids,actual=y,predictions=pred,chronological=True)
            else:
                costs={k:[max((v-u)*5,u-v) for v,u in zip(y,z)] for k,z in pred.items()}
                table=dict(mode="aggregate",test_ids=ids,values=costs,reduction="mean")
    def check():
        save(tmp_path,"values.json",table)
        return design._link_evaluation(evidence._Files(tmp_path),row,"q1",validator,
            {"parents":{"ver":r["record"]["digest"]},"payload":{"validation":"values.json"}},
            evidence._store(tmp_path))
    assert isinstance(check(),bool)
    series=table.get("values",table.get("predictions"))["ref"]
    series[0] += .05
    with pytest.raises(ValueError,match="逐例不符"):
        check()


def test_lead_depends_on_one_extrapolation():
    p, test = case(lambda x: 100*x/(1+x))
    plan = discovery.propose(p)
    test["test"][-1]["x"] = [3.]
    test["test"][-1]["y"] = 75.
    report = discovery.evaluate(plan,p,test)
    for observation, value in zip(test["test"][:-1], report["reference_predictions"]):
        observation["y"] = value
    result = discovery.evaluate(plan,p,test)
    assert result["meets_threshold"]
    assert not result["drop_largest_contributor"]["still_meets_threshold"]
    assert result["by_range"]["outside_fit_range"]["n"] == 1
    assert result["regions_worse_than_reference"] == ["in_range"]
    assert not result["passes_stability_checks"]


def test_refine_simple_equation_before_accepting_two_nearly_equal_scales():
    def row(i):
        x = i/24
        return dict(id=str(i), x=[x], y=100*x/(x+.72))
    p = dict(discovery.guide()["development.json"],fit=[row(i) for i in range(0,49,2)],
             calibration=[row(i) for i in range(1,49,4)])
    plan = discovery.propose(p)
    terms = plan["candidate"]["terms"]
    assert len(terms) == 1 and terms[0][0] == "saturate"
    assert terms[0][2] * plan["scales"][0] == pytest.approx(.72, abs=1e-6)
    assert plan["candidate"]["coefficients"] == pytest.approx([100], abs=1e-5)

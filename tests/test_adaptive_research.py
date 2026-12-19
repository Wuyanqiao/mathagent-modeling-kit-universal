"""Prospective study design and independent claim-level validation on new domains."""
import json
import pytest
from mathagent_kit import (research_checks, domain_checks, evidence, experiments,
                           inquiry, research, modeling_kb, science_audit, design)


def put(ws,name,obj):
    path=ws/name
    path.parent.mkdir(exist_ok=True,parents=True)
    path.write_text(obj if isinstance(obj,str) else json.dumps(obj),encoding="utf8")


def setup_study(ws):
    example=inquiry.example()
    put(ws,".mh/writing_spec.json",dict(intake=dict(confirmed=True,research_protocol="adaptive",problem_scope="1")))
    for path,data in example["inputs"].items():
        put(ws,path,data)
    put(ws,inquiry.PLAN,example["design"])
    return example


def finish(ws,example):
    put(ws,"results/validation.json",example["validation"])
    for payload in example["verify"]:
        reply=evidence.run(ws,"verify",payload)
        assert reply["ok"],reply
    return evidence.run(ws,"design",dict(final=True))


@pytest.mark.parametrize("kind",sorted(research_checks.CHECKS))
def test_examples_and_help(kind,tmp_path):
    request=evidence.run(tmp_path,"help")["verification_inputs"][kind]
    reply=domain_checks.check(request)
    assert reply["ok"] and reply["limitation"]


def test_no_arena_for_descriptive_research(tmp_path):
    example=setup_study(tmp_path)
    draft=evidence.run(tmp_path,"design")
    assert draft["ok"] and not draft["frozen"]
    assert not research.audit(tmp_path,"modeling")["ok"]
    assert not evidence.run(tmp_path,"verify",example["verify"][0])["ok"]
    assert not experiments.log_experiment(tmp_path,"q1","observation","m",{"count":4})["ok"]
    frozen=evidence.run(tmp_path,"design",{"register":True})
    assert frozen["ok"] and frozen["frozen"]
    assert research.audit(tmp_path,"modeling")["ok"]
    assert not evidence.run(tmp_path,"design",{"final":True})["ok"]
    report=finish(tmp_path,example)
    assert report["ok"] and report["research_complete"],report
    assert report["decisions"]["q1"]["layers"]["conclusion"]==["wait_mean"]
    assert report["decisions"]["q1"]["layers"]["decision"]==[]
    assert not (tmp_path/"EXPERIMENT_LEDGER.jsonl").is_file()
    history=(tmp_path/inquiry.HISTORY).read_text()
    put(tmp_path,inquiry.PLAN,json.dumps(example["design"],indent=4,sort_keys=True))
    assert evidence.run(tmp_path,"design",{"register":True})["frozen"]
    assert (tmp_path/inquiry.HISTORY).read_text()==history
    put(tmp_path,"data/wait.json",[2,3,8])
    assert not evidence.run(tmp_path,"design",{"final":True})["ok"]


def test_revision_preserves_past_and_rechecks_active(tmp_path):
    example=setup_study(tmp_path)
    assert evidence.run(tmp_path,"design",{"register":True})["ok"]
    assert finish(tmp_path,example)["ok"]
    row=example["design"]["q1"]
    row["method"]="按工单标识重排并逐项复核。"
    put(tmp_path,inquiry.PLAN,example["design"])
    assert not evidence.run(tmp_path,"design",{"register":True})["ok"]
    options=dict(register=True,revision_reason="增加工单核验")
    assert not evidence.run(tmp_path,"design",options)["ok"]
    row["checks"]["repeat"]=row["checks"].pop("wait_mean")
    put(tmp_path,inquiry.PLAN,example["design"])
    assert evidence.run(tmp_path,"design",options)["ok"]
    assert len((tmp_path/inquiry.HISTORY).read_text().splitlines())==2
    assert not evidence.run(tmp_path,"trace",{"id":"wait_mean"})["ok"]
    example["verify"][0]["id"]="repeat"
    example["validation"]["subproblems"]["q1"]["research"]["evidence"]=["repeat"]
    assert finish(tmp_path,example)["ok"]
    result=evidence.run(tmp_path,"audit",{"require":["verification"]})
    assert result["ok"] and result["superseded"]==["wait_mean"]


def test_contextual_checks_no_boolean_or_wrong_outcome(tmp_path):
    example=setup_study(tmp_path)
    row=example["design"]["q1"]
    row.update(paradigm="dynamics",no_parameters_reason="验证状态序列")
    put(tmp_path,inquiry.PLAN,example["design"])
    assert not evidence.run(tmp_path,"design")["ok"]
    row.update(paradigm="description")
    put(tmp_path,inquiry.PLAN,example["design"])
    assert evidence.run(tmp_path,"design",{"register":True})["ok"]
    put(tmp_path,"results/validation.json",{"subproblems":{"q1":{"passed":True}}})
    assert not evidence.run(tmp_path,"design",{"final":True})["ok"]
    put(tmp_path,"results/wait.json",dict(example["inputs"]["results/wait.json"],unit="hour"))
    assert not evidence.run(tmp_path,"verify",example["verify"][0])["ok"]


def test_proxy_limit_and_negation(tmp_path):
    example=setup_study(tmp_path)
    row=example["design"]["q1"]
    row.update(observed="ticket_count")
    put(tmp_path,inquiry.PLAN,example["design"])
    assert not evidence.run(tmp_path,"design",{"register":True})["ok"]
    row.update(proxy_rationale="工单可近似反映排队压力。",counterexample="重复提交不等于新增客户。")
    put(tmp_path,inquiry.PLAN,example["design"])
    assert evidence.run(tmp_path,"design",{"register":True})["ok"]
    assert not finish(tmp_path,example)["ok"]
    item=example["validation"]["subproblems"]["q1"]["research"]
    item.update(status="inconclusive",missing="缺少独立计时数据。",claim="仅能核对工单数量。")
    put(tmp_path,"RESULTS.md",item["claim"])
    result=finish(tmp_path,example)
    assert result["ok"] and not result["research_complete"],result
    assert "unidentified_proxy" in result["decisions"]["q1"]["limits"]
    put(tmp_path,"paper/main.md","This establishes causality and generalizes to all regions.")
    answers=dict(research_protocol="adaptive")
    findings=science_audit.audit(tmp_path,require_proof=True,answers=answers)["findings"]
    assert {"scope_extrapolation","unsupported_causal"}<={x["code"] for x in findings}
    put(tmp_path,"paper/main.md","This does not establish causality.")
    assert science_audit.audit(tmp_path,require_proof=True,answers=answers)["ok"]


def test_transfer_contract_and_optional_scope(tmp_path):
    example=setup_study(tmp_path)
    put(tmp_path,".mh/writing_spec.json",dict(intake=dict(confirmed=True,research_protocol="adaptive",problem_scope="1,2")))
    put(tmp_path,"SUBPROBLEM_DAG.json",dict(subproblems=[dict(id="q1",depends_on=[]),dict(id="q2",depends_on=["q1"])]))
    row=example["design"]["q1"]
    row["score_scale"]="minutes"
    q2=example["design"]["q2"]=dict(row,model="queue_simulation",checks={"second":row["checks"]["wait_mean"]})
    def preview():
        put(tmp_path,inquiry.PLAN,example["design"])
        return evidence.run(tmp_path,"design")["ok"]
    assert not preview()
    link=dict(relation="reuse",model="simulator",input="wait",score_scale="rank",inherits_threshold=True)
    q2["upstream"]={"q1":link}
    assert not preview()
    link.update(relation="replacement",reason="改用模拟器。")
    assert not preview()
    link.update(inherits_threshold=False)
    assert preview()


def test_decision_regret_and_confounders():
    p=research_checks.examples()["decision_stress"]
    p["scenarios"][0]["values"]["y"]=4
    r=domain_checks.check(p)
    assert {"decision_reversal","baseline_reversal","dominated_choice"}<=set(r["limits"])
    assert r["cases"][0]["regret"]==1
    assert r["cases"][0]["runner_up_gap"]==1
    p["scenarios"][1]["conditions"]["x"]["budget"]="higher"
    with pytest.raises(ValueError):
        domain_checks.check(p)
    p=research_checks.examples()["decision_stress"]
    del p["scenarios"][0]["values"]["z"]
    with pytest.raises(ValueError):
        domain_checks.check(p)
    p=research_checks.examples()["decision_stress"]
    p["scenarios"][0]["factors"]["supply"]=20
    p["scenarios"][1]["factors"]["supply"]=21
    with pytest.raises(ValueError):
        domain_checks.check(p)
    p["scenarios"][1].update(vary=["rate","supply"],joint=True)
    assert domain_checks.check(p)["ok"]


def test_alert_coverage_identical_observations_and_control():
    p=research_checks.examples()["zero_change"]
    p["change"][1]=1
    assert domain_checks.check(p)["violations"]==["B"]
    p=research_checks.examples()["alert_coverage"]
    p["predicted"][1]=.81
    r=domain_checks.check(p)
    assert r["covered"]==3 and r["wrong"]==1 and r["missed"]==["B"]
    p["calibration_ids"].append("B")
    with pytest.raises(ValueError):
        domain_checks.check(p)
    p=research_checks.examples()["common_support"]
    p["covariate"]=[1,7,1,8]
    r=domain_checks.check(p)
    assert r["overlap_difference"] is None and "no_overlap" in r["limits"]


def test_effective_weights_rounding_and_tie_envelope():
    p=research_checks.examples()["allocation_rounding"]
    p.update(demand=[.15,.15,.12,.10],supply=2,floor_rate=.1)
    r=domain_checks.check(p)
    assert r["ceiling_of_sum"]==1 and r["sum_of_ceilings"]==4
    assert set(r["limits"])=={"inactive_minima","rounding_changes_total","tie_break_affects_gain"}
    assert r["shortfall_bounds"]==[4.,8.]
    p=research_checks.examples()["indicator_stability"]
    p["columns"]["speed"]=[0]*4
    assert domain_checks.check(p)["inactive"]==["speed"]


def test_parameter_audit_and_structural_confounds(tmp_path):
    put(tmp_path,"excerpt.txt","Specified cost of 60 per unit")
    row=dict(source_type="literature",value=60,unit="CNY",range=[40,80],critical=True,rationale="成本明细",
             uncertainty="市场报价浮动",source="excerpt.txt",locator="page 3")
    check=lambda:inquiry.audit_parameters(evidence._Files(tmp_path),{"cost":row})
    assert check()
    row.update(quote="cost of 60",support="quantitative")
    assert not check()
    row.update(value=120)
    assert check()
    p=research_checks.examples()["structural_sensitivity"]
    p["reference"]["factors"]["budget"]=10
    p["tests"][0]["factors"]["budget"]=12
    with pytest.raises(ValueError):
        domain_checks.check(p)
    p["tests"][0]["factors"]["budget"]=10
    r=domain_checks.check(p)
    assert r["reversals"]==[0] and list(r["isolated"])==["elasticity"]


def test_ablation_stops_at_modeling_before_trial(tmp_path):
    options={"confirmed":True,"subproblem_plans":{"q1":{"contribution":"ablation"}}}
    put(tmp_path,".mh/writing_spec.json",{"intake":options})
    put(tmp_path,"MODEL_DESIGN.json",design.guide()["example"])
    result=research.audit(tmp_path,"modeling")
    assert not result["ok"] and result["findings"][0]["code"]=="ablation_prerequisites"
    assert not experiments.log_experiment(tmp_path,"q1","baseline","b",{"cost":1})["ok"]
    assert not (tmp_path/"EXPERIMENT_LEDGER.jsonl").exists()


def test_reuse_run_name_for_another_question_without_rewriting_plan(tmp_path):
    put(tmp_path,".mh/writing_spec.json",{"intake":{"confirmed":True}})
    put(tmp_path,"code/run.py","print(2)")
    put(tmp_path,"data/raw.json",[1,2])
    for q,role,rid,val in (("q1","baseline","y",2),("q2","baseline","x",4),("q2","candidate","y",2)):
        result=experiments.log_experiment(tmp_path,q,role,rid,{"cost":val},run_id=rid,
                                          code_file="code/run.py",data_file="data/raw.json")
        assert result["ok"],result
    assert result["entry"]["run_id"]=="q2__y" and result["entry"]["run_alias"]=="y"
    put(tmp_path,"results/validation.json",dict(mode="aggregate",reduction="sum",test_ids=["unit"],values={"y":[2],"x":[4]}))
    compare=dict(id="trial2",subproblem="q2",baseline="x",candidates=["y"],metric="cost",
                 lower_is_better=True,validation="results/validation.json")
    result=evidence.run(tmp_path,"compare",compare)
    assert result["ok"] and result["record"]["details"]["winner"]=="y",result


def test_routes_are_problem_dependent():
    for query,check in [("Assess policy effects with causal inference","common_support"),
                        ("Plant dynamics and recovery time","structural_sensitivity"),
                        ("Detect change before-after","zero_change")]:
        r=modeling_kb.recommend_modeling_methods(query,include_figure_pack=False)
        assert check in str(r["research_strategy"]["check_groups"])


def test_declared_independent_code_cannot_be_a_renamed_copy(tmp_path):
    example=setup_study(tmp_path)
    rule=example["design"]["q1"]["checks"]["wait_mean"]
    rule.update(independent="code/check.py",solver="code/compute.py")
    put(tmp_path,inquiry.PLAN,example["design"])
    put(tmp_path,rule["solver"],"def average(v): return sum(v)/len(v)")
    put(tmp_path,rule["independent"],"# independent\ndef other(a): return sum(a) / len(a)")
    assert evidence.run(tmp_path,"design",{"register":True})["ok"]
    result=evidence.run(tmp_path,"verify",example["verify"][0])
    assert not result["ok"] and "语法结构相同" in result["error"]
    put(tmp_path,rule["independent"],"from statistics import mean\ndef check(x): return mean(x)")
    assert finish(tmp_path,example)["ok"]


def test_counterfactual_reversal_requires_limited_claim_and_isolated_factors(tmp_path):
    example=setup_study(tmp_path)
    row=example["design"]["q1"]
    test=row["checks"]["wait_mean"]
    row.update(paradigm="scenario",scope="scenario",target="cost",observed="cost",inference="decision",
               structural_factors=["rate","price"],alternatives=["x","y","z"],strong_reference_reason="等预算可实施策略。",
               no_parameters_reason="使用题定离散情景。")
    test.update(kind="decision_stress",target="cost",unit="CNY")
    put(tmp_path,inquiry.PLAN,example["design"])
    put(tmp_path,"results/wait.json",research_checks.examples()["decision_stress"])
    assert evidence.run(tmp_path,"design",{"register":True})["ok"]
    assert not finish(tmp_path,example)["ok"]
    state=example["validation"]["subproblems"]["q1"]["research"]
    state.update(status="partial",claim="当费率变化时最优策略反转。",missing="未单独检验价格。")
    put(tmp_path,"RESULTS.md",state["claim"])
    result=finish(tmp_path,example)
    assert result["ok"] and not result["research_complete"]
    assert result["decisions"]["q1"]["missing_factors"]==["price"]
    put(tmp_path,"code/p.py","print(5)")
    assert experiments.log_experiment(tmp_path,"q1","scenario","new_policy",{"cost":2},run_id="run4",
                                      data_file="data/wait.json",code_file="code/p.py")["ok"]
    assert not evidence.run(tmp_path,"design",{"final":True})["ok"]


def test_adaptive_comparison_covers_all_current_feasible_runs(tmp_path):
    example=setup_study(tmp_path)
    plan=example["design"]["q1"]
    plan.update(comparison="arena",candidate="new",reference_run="old",metric="loss",
                lower_is_better=True,minimum_gain=.1,change="分时派工",reference="先到先服务",
                strong_reference_reason="当前可行制度",metric_definition="平均等待损失",metric_unit="min",objective="cost")
    put(tmp_path,inquiry.PLAN,example["design"])
    assert evidence.run(tmp_path,"design",{"register":True})["ok"]
    put(tmp_path,"code/p.py","print(5)")
    scores={"old":6,"new":4,"strong":3}
    for key,value in scores.items():
        reply=experiments.log_experiment(tmp_path,"q1","baseline" if key=="old" else "candidate",key,
                                         {"loss":value},run_id=key,data_file="data/wait.json",code_file="code/p.py")
        assert reply["ok"],reply
    ask=dict(id="arena",subproblem="q1",baseline="old",candidates=["new"],metric="loss",
             lower_is_better=True,validation="results/arena.json")
    write=lambda:put(tmp_path,"results/arena.json",raw)
    raw=dict(mode="aggregate",test_ids=["d"],reduction="mean",values={k:[v] for k,v in scores.items()})
    write()
    assert not evidence.run(tmp_path,"compare",ask)["ok"]
    ask["candidates"].append("strong")
    assert not evidence.run(tmp_path,"compare",ask)["ok"]
    c=dict(target="wait",unit="min",definition="平均等待损失",budget="1",information="orders",
           window="day",initial="empty",constraints="fixed")
    raw["contracts"]={k:c.copy() for k in scores}
    raw["contracts"]["strong"]["unit"]="second"
    write()
    assert not evidence.run(tmp_path,"compare",ask)["ok"]
    raw["contracts"]["strong"]["unit"]="min"
    write()
    cmp=evidence.run(tmp_path,"compare",ask)
    assert cmp["ok"] and cmp["record"]["details"]["winner"]=="strong",cmp
    result=finish(tmp_path,example)
    assert not result["decisions"]["q1"]["supports_change"]
    assert not result["ok"] and not result["research_complete"]
    q=result["decisions"]["q1"]
    assert q["gain"]==2 and q["gain_vs_best_observed"]==-1 and q["best_observed_rival"]=="strong"
    item=example["validation"]["subproblems"]["q1"]["research"]
    item.update(status="negative",claim="新方法优于所有对照。")
    put(tmp_path,"RESULTS.md",item["claim"])
    assert not finish(tmp_path,example)["ok"]
    item["claim"]="新方法优于旧规则，但未优于最强对照。"
    put(tmp_path,"RESULTS.md",item["claim"])
    negative=finish(tmp_path,example)
    assert negative["ok"] and not negative["research_complete"],negative
    assert negative["decisions"]["q1"]["limits"]==["gain_not_supported"]
    item.update(status="supported",claim="新方法优于所有对照。")
    put(tmp_path,"RESULTS.md",item["claim"])
    assert not finish(tmp_path,example)["ok"]


def test_design_rejects_fake_retroactive_registration(tmp_path):
    example=setup_study(tmp_path)
    put(tmp_path,"EXPERIMENT_LEDGER.jsonl",dict(run_id="historic",subproblem="q1",metrics={"value":3}))
    result=evidence.run(tmp_path,"design",{"register":True})
    assert not result["ok"]
    assert not (tmp_path/inquiry.HISTORY).exists()


def cascade(ws,accept=False):
    from copy import deepcopy
    ex=setup_study(ws)
    put(ws,".mh/writing_spec.json",dict(intake=dict(confirmed=True,problem_scope="1,2,3",research_protocol="adaptive")))
    for i in (2,3):
        name=f"q{i}"
        row=ex["design"][name]=deepcopy(ex["design"]["q1"])
        rule=row["checks"].pop("wait_mean")
        key=f"mean{i}"
        row["checks"][key]=rule
        link=dict(input="wait",model="batch_mean",relation="result",score_scale="min")
        if accept and i==2:
            link["accepts_negative"]="仅传递否定结果以排除失效的操作。"
        row["upstream"]={f"q{i-1}":link}
        row["data"]=[f"data/{name}.json"]
        put(ws,row["data"][0],[2,3,7])
        ex["verify"].append(dict(ex["verify"][0],subproblem=name,id=key,inputs=row["data"]))
        items=ex["validation"]["subproblems"]
        items[name]=deepcopy(items["q1"])
        items[name]["research"]["evidence"]=[key]
    put(ws,inquiry.PLAN,ex["design"])
    return ex


@pytest.mark.parametrize("accept",[False,True])
def test_multihop_declared_negative_result(tmp_path,accept):
    ex=cascade(tmp_path,accept)
    ex["validation"]["subproblems"]["q1"]["research"]["status"]="negative"
    assert evidence.run(tmp_path,"design",{"register":True})["ok"]
    result=finish(tmp_path,ex)
    assert result["ok"]==accept,result
    if not accept:
        assert {r["subproblem"] for r in result["findings"] if "upstream_limited" in r["message"]}=={"q2","q3"}
    else:
        put(tmp_path,"data/wait.json",[3,5,7])
        stale=evidence.run(tmp_path,"trace",{"id":"mean3"})
        assert not stale["ok"] and stale["stale"]==["wait_mean","mean2","mean3"]


def test_circular_dependencies_and_reuse_contract(tmp_path):
    ex=cascade(tmp_path)
    ex["design"]["q1"]["upstream"]={"q3":dict(input="wait",model="batch_mean",relation="result",score_scale="min")}
    put(tmp_path,inquiry.PLAN,ex["design"])
    res=evidence.run(tmp_path,"design",{"register":True})
    assert not res["ok"] and "循环" in str(res)
    del ex["design"]["q1"]["upstream"]
    ex["design"]["q2"]["model"]="substitute"
    ex["design"]["q2"]["upstream"]["q1"].update(relation="reuse",inherits_threshold=False)
    put(tmp_path,inquiry.PLAN,ex["design"])
    assert not evidence.run(tmp_path,"design",{"register":True})["ok"]


def test_incomplete_parent_evidence_is_not_a_verified_result(tmp_path):
    ex=cascade(tmp_path)
    assert evidence.run(tmp_path,"design",{"register":True})["ok"]
    ex["verify"].pop(0)
    put(tmp_path,"results/validation.json",ex["validation"])
    blocked=set()
    for request in ex["verify"]:
        reply=evidence.run(tmp_path,"verify",request)
        if not reply["ok"] and "upstream_limited" in reply["error"]:
            blocked.add(request["subproblem"])
    assert blocked=={"q2","q3"}
    assert not evidence._store(tmp_path)
    result=evidence.run(tmp_path,"design",dict(final=True))
    assert not result["ok"] and not result["research_complete"]
    assert {r["subproblem"] for r in result["findings"]}=={"q1","q2","q3"}


def test_replacing_parent_invalidates_exact_descendants_and_preserves_history(tmp_path):
    ex=cascade(tmp_path)
    ex["verify"][0]["path"]="results/parent.json"
    put(tmp_path,"results/parent.json",ex["inputs"]["results/wait.json"])
    ex["design"]["q1"]["checks"]["independent"]=dict(ex["design"]["q1"]["checks"]["wait_mean"])
    ex["verify"].insert(1,dict(ex["verify"][0],id="independent",path="results/wait.json"))
    ex["validation"]["subproblems"]["q1"]["research"]["evidence"].append("independent")
    put(tmp_path,inquiry.PLAN,ex["design"])
    assert evidence.run(tmp_path,"design",{"register":True})["ok"]
    assert finish(tmp_path,ex)["research_complete"]
    original=evidence._store(tmp_path)
    assert original["independent"]["parents"]==original["wait_mean"]["parents"]=={}
    assert set(original["mean2"]["parents"])=={"wait_mean","independent"}
    assert original["mean3"]["parents"]=={"mean2":original["mean2"]["digest"]}
    put(tmp_path,"results/parent.json",dict(ex["inputs"]["results/wait.json"],statistic="max",reported=7))
    assert evidence.run(tmp_path,"verify",dict(ex["verify"][0],replace=True))["ok"]
    trace=evidence.run(tmp_path,"trace",dict(id="mean3"))
    assert not trace["ok"] and trace["stale"]==["mean2","mean3"]
    assert evidence.run(tmp_path,"trace",dict(id="independent"))["ok"]
    assert not evidence.run(tmp_path,"design",dict(final=True))["ok"]
    assert not evidence.run(tmp_path,"verify",dict(ex["verify"][-1],replace=True))["ok"]
    for request in ex["verify"][2:]:
        assert evidence.run(tmp_path,"verify",dict(request,replace=True))["ok"]
    assert evidence.run(tmp_path,"design",dict(final=True))["research_complete"]
    old=json.loads((tmp_path/".mh/evidence.json").read_text(encoding="utf8"))["replaced"]
    assert old==[original[k] for k in ("wait_mean","mean2","mean3")]


def test_raw_summary_and_transformation_boundary(tmp_path):
    ex=setup_study(tmp_path)
    put(tmp_path,"data/wait.json",[100,100,100])
    assert evidence.run(tmp_path,"design",{"register":True})["ok"]
    p=ex["verify"][0]
    assert not evidence.run(tmp_path,"verify",p)["ok"]
    assert not evidence._store(tmp_path)
    ck=ex["design"]["q1"]["checks"]["wait_mean"]
    ck.update(transformation="分工位换算",script="code/convert.py")
    put(tmp_path,inquiry.PLAN,ex["design"])
    put(tmp_path,ck["script"],"def f(x): return [v/div for v,div in zip(x,(50,100/3,100/7))]")
    assert evidence.run(tmp_path,"design",dict(register=True,revision_reason="说明转换与单位"))["ok"]
    assert not evidence.run(tmp_path,"verify",p)["ok"]
    p["inputs"].append(ck["script"])
    result=finish(tmp_path,ex)
    assert not result["ok"] and "transformation_requires_review" in str(result)


def test_confirmed_validator_cannot_be_bypassed(tmp_path):
    ex=setup_study(tmp_path)
    opts=dict(confirmed=True,problem_scope="1",research_protocol="adaptive",
              subproblem_plans={"q1":dict(paradigm="description",validation="optimization")})
    put(tmp_path,".mh/writing_spec.json",dict(intake=opts))
    assert not evidence.run(tmp_path,"design",dict(register=True))["ok"]
    opts["subproblem_plans"]["q1"]["validation"]="proof"
    put(tmp_path,".mh/writing_spec.json",dict(intake=opts))
    assert evidence.run(tmp_path,"design",dict(register=True))["ok"]
    assert not finish(tmp_path,ex)["ok"]
    ex["validation"]["subproblems"]["q1"]["proof"]="按样本定义逐项求和并除以三。"
    assert finish(tmp_path,ex)["research_complete"]


def test_optional_only_is_not_a_completed_study(tmp_path):
    ex=setup_study(tmp_path)
    ex["design"]["q1"].update(requirement="optional",omit_reason="预算不足",checks={})
    put(tmp_path,inquiry.PLAN,ex["design"])
    assert evidence.run(tmp_path,"design",dict(register=True))["ok"]
    result=evidence.run(tmp_path,"design",dict(final=True))
    assert not result["ok"] and not result["research_complete"]
    assert result["decisions"]["q1"]["status"]=="optional_omitted"


def test_transfer_requires_same_declared_scale_at_both_ends(tmp_path):
    ex=cascade(tmp_path)
    q1,q2=ex["design"]["q1"],ex["design"]["q2"]
    q1["score_scale"]="minutes"
    q2["score_scale"]="rank"
    q2["upstream"]["q1"].update(relation="reuse",score_scale="minutes",inherits_threshold=True)
    put(tmp_path,inquiry.PLAN,ex["design"])
    assert not evidence.run(tmp_path,"design",dict(register=True))["ok"]
    q2["score_scale"]="minutes"
    put(tmp_path,inquiry.PLAN,ex["design"])
    assert evidence.run(tmp_path,"design",dict(register=True))["ok"]
    assert finish(tmp_path,ex)["research_complete"]


def test_holdout_precommit_and_disjoint_revisions(tmp_path):
    ex=setup_study(tmp_path)
    row=ex["design"]["q1"]
    row.update(paradigm="prediction")
    ck=row["checks"]["wait_mean"]
    ck.update(kind="heldout",test_ids=[3,4])
    sample=research_checks.examples()["heldout"]
    sample.update(target=ck["target"],unit=ck["unit"])
    p=ex["verify"][0]
    put(tmp_path,inquiry.PLAN,ex["design"])
    assert evidence.run(tmp_path,"design",dict(register=True))["ok"]
    sample["validation"]["test_ids"]=[4,5]
    put(tmp_path,p["path"],sample)
    assert not evidence.run(tmp_path,"verify",p)["ok"]
    sample["validation"]["test_ids"]=[3,4]
    put(tmp_path,p["path"],sample)
    first=evidence.run(tmp_path,"verify",p)
    assert first["ok"] and not evidence.run(tmp_path,"verify",p)["changed"]
    sample["validation"]["predictions"]["candidate"]=sample["validation"]["actual"]
    put(tmp_path,p["path"],sample)
    assert not evidence.run(tmp_path,"verify",dict(p,replace=True))["ok"]
    assert evidence._store(tmp_path)["wait_mean"]==first["record"]
    assert not evidence.run(tmp_path,"trace",dict(id="wait_mean"))["ok"]
    row["checks"]={"later":dict(ck)}
    row["checks"]["later"].pop("test_ids")
    put(tmp_path,inquiry.PLAN,ex["design"])
    assert evidence.run(tmp_path,"design",dict(register=True,revision_reason="对新批次追加评估"))["ok"]
    p.update(id="later",path="results/later.json")
    sample["validation"]["test_ids"]=[4,5]
    put(tmp_path,p["path"],sample)
    assert not evidence.run(tmp_path,"verify",p)["ok"]
    sample["validation"]["test_ids"]=[5,6]
    put(tmp_path,p["path"],sample)
    assert evidence.run(tmp_path,"verify",p)["ok"]
    assert set(evidence._store(tmp_path))=={"wait_mean","later"}


@pytest.mark.parametrize("accept",[False,True])
def test_losing_holdout_propagates_only_as_declared_negative_result(tmp_path,accept):
    ex=cascade(tmp_path,accept)
    row=ex["design"]["q1"]
    row.update(paradigm="prediction",comparison="match",candidate="new",reference_run="old",metric="mae",
               lower_is_better=True,minimum_gain=.1,change="分时预测",reference="前值预测",
               strong_reference_reason="可实施的前值预测",metric_definition="平均绝对误差",metric_unit="min",
               objective="error")
    row["checks"]["wait_mean"]["kind"]="heldout"
    put(tmp_path,inquiry.PLAN,ex["design"])
    assert evidence.run(tmp_path,"design",dict(register=True))["ok"]
    put(tmp_path,"code/p.py","print(4)")
    for k,value in {"old":1,"new":2}.items():
        assert experiments.log_experiment(tmp_path,"q1","baseline" if k=="old" else "candidate",k,
                                          dict(mae=value),run_id=k,data_file="data/wait.json",code_file="code/p.py")["ok"]
    request=dict(id="match",subproblem="q1",baseline="old",candidates=["new"],metric="mae",
                 lower_is_better=True,validation="results/pair.json")
    c=dict(target="wait",unit="min",definition="平均绝对误差",budget="1",information="tickets",
           window="day",initial="empty",constraints="fixed")
    val=dict(train_ids=[1,2],test_ids=[3],actual=[7],predictions=dict(old=[6],new=[5]))
    put(tmp_path,request["validation"],dict(val,contracts=dict(old=c,new=c)))
    first=evidence.run(tmp_path,"compare",request)
    assert first["ok"],first
    put(tmp_path,request["validation"],dict(val,test_ids=[4],contracts=dict(old=c,new=c)))
    assert not evidence.run(tmp_path,"compare",dict(request,replace=True))["ok"]
    put(tmp_path,request["validation"],dict(val,contracts=dict(old=c,new=c)))
    ex["verify"][0]["path"]="results/check.json"
    put(tmp_path,"results/check.json",dict(kind="heldout",validation=val,unit="min",target="wait",metric="mae"))
    item=ex["validation"]["subproblems"]["q1"]["research"]
    item.update(result="parent.md",claim="新方法误差更小。")
    put(tmp_path,item["result"],item["claim"])
    rejected=finish(tmp_path,ex)
    assert not rejected["ok"] and not rejected["research_complete"]
    assert {r["subproblem"] for r in rejected["findings"] if "upstream_limited" in r["message"]}=={"q2","q3"}
    item.update(status="negative",claim="新方法的绝对误差更大。")
    put(tmp_path,item["result"],item["claim"])
    result=finish(tmp_path,ex)
    assert result["ok"]==accept and not result["research_complete"],result
    assert result["decisions"]["q1"]["supports_change"] is False
    assert set(evidence._store(tmp_path)["mean2"]["parents"])=={"wait_mean","match"}

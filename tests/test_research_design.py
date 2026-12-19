"""Unseen task prompts, registered decision rules, cross-over effects and paper claims."""
import json
import pytest
from mathagent_kit import design, evidence, execution_policy, factorial, modeling_kb, research, gates
from test_innovation_depth import record, save


@pytest.mark.parametrize("text,route,kind",[
    ("考虑移动边界下的热质传递，预测材料到达阈值时间","mechanism","moving_balance"),
    ("电池日前计划与滚动充放调度，电网成本最小","optimization","storage_dispatch"),
    ("未知方向传感器主动定位与在线搜索时间","optimization","mission_replay"),
    ("给出几何命题的严格证明，讨论取等条件","proof","proof"),
    ("Moving boundary and heat transfer with unknown flux","mechanism","inverse_fit"),
    ("Optimal battery dispatch with a rolling horizon","optimization","optimization"),
])
def test_method_follows_decision_not_one_ambiguous_token(text,route,kind):
    result=modeling_kb.recommend_modeling_methods(text,include_figure_pack=False)
    assert result["detected_domain"]==route and kind in result["research_strategy"]["checks"]
    if route=="proof":
        assert not result["primary_candidates"] and result["baseline_method"] is None
    else:
        assert result["comparison_plan"]["baseline"] not in result["comparison_plan"]["candidates"]


def test_specific_facets_are_not_overridden():
    assert not design.shortlist("请严格证明","forecasting",[])
    assert not design.shortlist("请严格证明","",["opt_lp"])
    assert not design.shortlist("无需严格证明，给出实测","","")
    assert not design.shortlist("微网电池电压预测","",[])


def test_planner_and_modeling_gate_require_only_declared_depth(tmp_path):
    spec={"intake":{"confirmed":True, "problem_scope":"1,2", "model_depth":"advanced"}}
    plan=execution_policy.plan(spec,{})
    assert design.PATH in plan["tasks"]["modeling"]["outputs"]
    save(tmp_path,".mh/writing_spec.json",spec)
    report=gates.run_gate("modeling",tmp_path)
    scope=next(r for r in report["checks"] if r["name"]=="research_integrity")
    assert scope["status"]=="fail" and scope["findings"][0]["code"]=="missing_design"
    options=spec["intake"]
    options["model_depth"]="balanced"
    assert design.PATH not in execution_policy.plan(spec,{})["tasks"]["modeling"]["outputs"]
    options.update(model_preference="innovation",subproblem_plans={"q2":{"validation":"proof","baseline":"exempt","reason":"纯推导"}})
    save(tmp_path,".mh/writing_spec.json",spec)
    data=design.guide()["example"]
    save(tmp_path,design.PATH,data)
    assert not evidence.run(tmp_path,"design")["ok"]
    data.update(design.guide()["proof"])
    save(tmp_path,design.PATH,data)
    assert evidence.run(tmp_path,"design")["ok"]
    assert not evidence.run(tmp_path,"design",{"final":True})["ok"]


def run_design(ws):
    params=record(ws)
    save(ws,".mh/writing_spec.json",{"output_mode":"docx","intake":{"confirmed":True,
          "model_preference":"innovation","problem_scope":"1","deliverables":["paper"]}})
    data=design.guide()["example"]
    data["q1"].update(metric="mae",comparison="cmp",change="节假日偏差修正",minimum_gain=.1,
                      candidate="x",reference_run="strong")
    save(ws,design.PATH,data)
    assert evidence.run(ws,"design")["ok"]
    result=evidence.run(ws,"compare",params)
    assert result["ok"], result
    return data


def test_confirmed_hypothesis_cannot_relabel_a_weak_comparison(tmp_path):
    design_data=run_design(tmp_path)
    ok=evidence.run(tmp_path,"design",{"final":True})
    assert ok["ok"] and ok["decisions"]["q1"]["supports_change"],ok
    for k,v in [("reference_run","b"),("minimum_gain",0),("metric","rmse"),("lower_is_better",False),("change","另一种机制")]:
        save(tmp_path,design.PATH,{"q1":{**design_data["q1"],k:v}})
        check=evidence.run(tmp_path,"design",{"final":True})
        assert not check["ok"],(k,check)
    save(tmp_path,design.PATH,design_data)
    save(tmp_path,"results/x.json",{})
    assert not evidence.run(tmp_path,"design",{"final":True})["ok"]


def test_unrelated_or_stale_evidence_cannot_prove_mechanism(tmp_path):
    run_design(tmp_path)
    def codes(text):
        save(tmp_path,"paper/main.md",text)
        audit=research.audit(tmp_path,"writing",only={"experiment_scope"})
        assert not any(x["code"]=="check_unavailable" for x in audit["findings"]),audit
        return {x["code"] for x in audit["findings"]}
    assert "unsupported_ablation" not in codes("第一问消融实验表明引入该改动能降低误差。")
    assert "unsupported_ablation" in codes("第二问消融实验表明新增模块有效。")
    save(tmp_path,"results/x.json",{})
    assert "unsupported_ablation" in codes("第一问消融实验表明引入该改动能降低误差。")
    assert "unsupported_ablation" not in codes("第一问消融实验显示未取得改善。")


def test_crossed_replay_decomposes_mixed_effects_and_direction_reversal():
    d=factorial.example()
    result=factorial.check(d)
    assert result["reversed_factors"]==["update_rate"]
    assert result["contributions"]["update_rate"]["independently"]==15
    assert result["contributions"]["update_rate"]["attributed_gain"]==6
    assert result["interactions"][0]["average"]==-18
    assert result["total_gain"]==sum(v["attributed_gain"] for v in result["contributions"].values())
    with pytest.raises(ValueError):
        factorial.check(dict(d,runs=d["runs"][:-1]))
    d["runs"][0]["case_ids"].reverse()
    with pytest.raises(ValueError):
        factorial.check(d)

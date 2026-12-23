"""End-to-end contracts for a nested interaction and its adverse controls."""
import json
import numpy as np
import pytest
from mathagent_kit import competition, evidence, experiments, inquiry, laboratory, registry, startup


def put(ws,k,item):
    p=ws/k
    p.parent.mkdir(parents=True,exist_ok=True)
    p.write_text(item if isinstance(item,str) else json.dumps(item,ensure_ascii=False),encoding="utf8")


def get(ws,k):
    return json.loads((ws/k).read_text(encoding="utf8"))


def prepare(ws, *, blocks=None, simple=False):
    put(ws,".mh/writing_spec.json",dict(intake=dict(confirmed=True,problem_scope="1",
        research_protocol="adaptive",model_depth="balanced",model_preference="innovation" if not simple else "classic")))
    put(ws,"problem.md","估计生产线能耗，检验流量与压差的耦合项。")
    row=dict(paradigm="prediction",requirement="mandatory",source="problem.md",quote="估计生产线能耗",
        question="在相同工况下能否减少能耗预测误差？", assumption="效率在给定区间恒定。",
        method="与加性模型配对比较。",falsifier="独立批次的误差下降不到0.1即拒绝支持。",
        target="power",observed="power",scope="sample",model="load",data=["data/input.json"],
        reasoning=dict(object="给定工段限定负荷内",states="流量与压差随工况变化。",unknowns="比例常数由开发样本拟合。",
            laws="功率包含流量与压差之积。",constraints="读数按批次隔离，不用目标传感器输入。",
            omissions="仅在稳态测量，忽略启动时间。",adequacy="独立样本误差下降至少0.1 kW。"),
        comparison="trial",candidate="revised",reference_run="parent",baseline_run="simple",
        metric="mae",metric_unit="kW",metric_definition="平均绝对误差",lower_is_better=True,minimum_gain=.1,
        change="流量与压差交互",reference="加性模型",strong_reference_reason="独立估计的线性项能吸收单变量趋势。",
        objective="error",protocol="protocol.json",ablation="off",
        checks=dict(external=dict(target="power",unit="kW",kind="heldout",detects="检验外推误差。",cannot_establish="其他设备表现。")))
    guide=competition.guide()
    row["arena"]=guide["arena"]
    dev=list(range(2,38))
    train=[0,1]+dev
    test=list(range(38,50))
    n=len(test)
    clock=dict(train_ids=train,test_ids=test,available_at={"u":[0]*n,"v":[0]*n},decision=[2]*n,
               train_released=[1]*len(train),blocks=blocks or ["line"]*n,chronological=False)
    put(ws,"design/clock.json",clock)
    rng=np.random.default_rng(15)
    u,v=rng.uniform(1,3,(2,len(dev)))
    dev_signal=dict(u=u.tolist(),v=v.tolist())
    d=dict(train_ids=[0,1],test_ids=dev,actual=(u+v+u*v).tolist(),
           predictions=dict(simple=[1]*len(dev),parent=(u+v).tolist()))
    put(ws,"design/development.json",dict(test_ids=dev,signals=dev_signal))
    put(ws,"design/probes.json",dict(test_ids=dev,items=[dict(kind="coupling",minimum=.01,**{
        "left":dev_signal["u"],"right":dev_signal["v"]})]))
    put(ws,"design/calibration.json",d)
    put(ws,"data/input.json",dev_signal)
    receipts={k:f"results/{k}.json" for k in ("simple","parent","revised","off")}
    protocol=dict(scope="slices",component="add_term",challenger="parent",minimum_gain=.1,
                  rationale="比较与线性项相同的输入机会。",diagnosis="线性残差随联合负荷上升。",
                  receipts=receipts,slices=["low","high"]*(n//2),calibration="design/calibration.json",
                  challenge=guide["challenge"])
    put(ws,"protocol.json",protocol)
    if simple:
        row.pop("protocol")
        row.pop("ablation")
        row["arena"]["receipts"]={k:p for k,p in receipts.items() if k!="off"}
    put(ws,inquiry.PLAN,{"q1":row})
    return row


def run(ws, *, truth=1, runtime=1, tamper=False, nochange=False, simple=False, external=False):
    row=get(ws,inquiry.PLAN)["q1"]
    protocol=get(ws,"protocol.json")
    spec=get(ws,"design/clock.json")
    evidence_id="trial"
    n=len(spec["test_ids"])
    u,v=np.random.default_rng(11).uniform(1,3,(2,n))
    if nochange:
        u[:]=2
    signal={"u":u.tolist()}
    if not external:
        signal["v"]=v.tolist()
    protocol["challenge"]["signal_id"]=laboratory._load("mechanism_trial").signal_id(spec["test_ids"],signal)
    put(ws,"protocol.json",protocol)
    freeze=evidence.run(ws,"design",dict(register=True))
    assert freeze["ok"] and freeze["frozen"],freeze
    extra=u*v
    arrays=dict(parent=u+v,revised=u+v+extra,off=u+v,simple=np.ones(n))
    if simple:
        del arrays["off"]
    y=u+v+truth*extra
    if tamper:
        arrays["revised"]+=.01
    contract=dict(target="power",unit="kW",definition="平均绝对误差",budget="common",information="meters",
                  window="next shift",initial="fixed",constraints="steady")
    raw=dict(train_ids=spec["train_ids"],test_ids=spec["test_ids"],actual=y.tolist(),
             predictions={k:a.tolist() for k,a in arrays.items()})
    put(ws,"results/eval.json",dict(raw,contracts={k:contract for k in arrays}))
    controls=dict(test_ids=spec["test_ids"],signals=dict(u=u.tolist(),v=v.tolist()))
    if external:
        mod=laboratory._load("mechanism_trial")
        challenge=protocol["challenge"]
        controls["signals"].pop("v")
        controls["path"]=[dict(strength=t,outputs=(u+v+t*extra).tolist()) for t in [1,.5,.25,0]]
        controls["shuffles"]=[dict(order=o,outputs=(u+v+u[o]*v).tolist())
                              for o in mod.assignments(spec["blocks"],challenge["seed"],challenge["replicates"])]
    put(ws,"results/component.json",controls)
    put(ws,"code/run.py","def evaluate(u,v,add_term):\n    return u+v+u*v if add_term else u+v\n")
    put(ws,"code/base.py","def baseline(u,v): return u+v\n")
    for key,yhat in arrays.items():
        cfg=dict(add_term=key=="revised",family="constant" if key=="simple" else "load")
        seconds=runtime if key=="revised" else 1
        trial=dict(config=cfg,status="ok",exit="converged",seconds=seconds,workers=1)
        work=dict(available=["u","v"],used=["u","v"] if key!="simple" else [],train_ids=spec["train_ids"],
                  parameters=1 if cfg["add_term"] else 0,attempts=[trial],selected=0)
        rec=dict(conditions=dict(budget="common",information="meters",constraints="steady",precision="float64"),
                 outputs=yhat.tolist(),run_id=key,test_ids=spec["test_ids"],config=cfg,work=work)
        path=protocol["receipts"][key]
        put(ws,path,rec)
        role=dict(simple="baseline",parent="candidate",revised="improved",off="ablation")[key]
        artifacts=[path]
        if key=="simple":
            artifacts.append("design/calibration.json")
        if key=="revised":
            artifacts.append("results/component.json")
        result=experiments.log_experiment(ws,"q1",role,key,{"mae":float(np.mean(abs(y-yhat)))},run_id=key,
            data_file="data/input.json",code_file="code/run.py" if key in ("off","revised") else "code/base.py",
            artifacts=artifacts,runtime_sec=seconds,seed=3)
        assert result["ok"],result
    assert not experiments.promote_experiment(ws,"revised")["ok"]
    req=dict(id=evidence_id,subproblem="q1",baseline="simple",candidates=["parent","revised"],
             metric="mae",lower_is_better=True,validation="results/eval.json")
    if not simple:
        req.update(innovation=dict(run_id="revised",change=row["change"],ablation="off",protocol="protocol.json"))
    r=evidence.run(ws,"compare",req)
    if tamper:
        return r
    assert r["ok"],r
    put(ws,"results/check.json",dict(kind="heldout",validation=raw,unit="kW",target="power",metric="mae"))
    reply=evidence.run(ws,"verify",dict(id="external",subproblem="q1",path="results/check.json",
                                         inputs=["data/input.json"]))
    assert reply["ok"],reply
    return evidence._store(ws)[evidence_id]["details"]


@pytest.mark.parametrize("params,expected",[
    ({}, "revised"), (dict(truth=0),"parent"), (dict(runtime=80),"parent"),
    (dict(nochange=True),"parent"),(dict(simple=True),"revised")])
def test_real_comparison_to_decision_and_promotion(tmp_path,params,expected):
    ws=tmp_path
    prepare(ws,simple=params.get("simple",False))
    r=run(ws,**params)
    outcome=r["competition"]
    assert outcome["selected"]==expected
    win=expected=="revised"
    assert outcome["granted"] is win
    if "runtime" in params:
        assert outcome["leader"]=="revised" and not outcome["within_budget"]
    if not params.get("simple"):
        assert r["innovation"]["supported"] is win
        assert outcome["controls"]["recovers_parent"]
        assert len(outcome["contribution"])==7
    claim="新项达到预设阈值。" if win else "试验未支持独立增益。"
    conclusion=dict(status="supported" if win else "negative",claim=claim,boundary="仅限该批次",
                    evidence=["external"],result="RESULTS.md")
    put(ws,"RESULTS.md",claim)
    put(ws,"results/validation.json",dict(subproblems=dict(q1=dict(research=conclusion))))
    final=evidence.run(ws,"design",dict(final=True))
    assert final["ok"] and final["decisions"]["q1"]["selected"]==expected,final
    assert not experiments.promote_experiment(ws,"parent" if win else "revised")["ok"]
    chosen=experiments.promote_experiment(ws,expected)
    assert chosen["ok"] and chosen["final_entry"]["selected_from"]==expected,chosen
    assert chosen["arena"]["recommended_winner"]==expected
    assert not experiments.log_experiment(ws,"q1","final","revised",{"mae":0},run_id="manual",
        data_file="data/input.json",code_file="code/run.py")["ok"]


def test_controlled_replay_rejects_undocumented_term(tmp_path):
    prepare(tmp_path)
    r=run(tmp_path,tamper=True)
    assert not r["ok"] and "重现" in r["error"]


def test_external_solver_requires_independent_check(tmp_path):
    prepare(tmp_path)
    p=get(tmp_path,"protocol.json")
    p["challenge"].update(link="external")
    for key in ["terms","dev_inputs"]:
        p["challenge"].pop(key)
    put(tmp_path,"protocol.json",p)
    comp=run(tmp_path,external=True)["competition"]
    assert not comp["granted"] and not comp["controls"]["independent_replay"]

@pytest.mark.parametrize("fault",["clock","shuffle_clock","labels","data_snoop","weak","terms","missing","ten","slots"])
def test_no_freeze_for_invalid_choice(tmp_path,fault):
    row=prepare(tmp_path)
    clock=get(tmp_path,row["arena"]["manifest"])
    dev=get(tmp_path,"design/calibration.json")
    policy=get(tmp_path,"protocol.json")
    if fault=="clock":
        clock["available_at"]["u"][0]=5
    elif fault=="shuffle_clock":
        clock["decision"][0]=10
        clock["available_at"]["u"][0]=9
    elif fault=="labels":
        clock["train_released"][2]=4
    elif fault=="data_snoop":
        clock["test_ids"][2]=dev["test_ids"][7]
    elif fault=="weak":
        dev["predictions"]["simple"]=dev["actual"]
    elif fault=="terms":
        policy["challenge"]["terms"]*=2
    elif fault=="missing":
        policy.pop("challenge")
    elif fault=="ten":
        row["reasoning"].pop("omissions")
    else:
        row["arena"]["budget"]["workers"]=True
    put(tmp_path,"design/calibration.json",dev)
    put(tmp_path,"design/clock.json",clock)
    put(tmp_path,"protocol.json",policy)
    put(tmp_path,inquiry.PLAN,{"q1":row})
    r=evidence.run(tmp_path,"design",dict(register=True))
    assert not r["ok"] and not (tmp_path/inquiry.HISTORY).exists()


def test_registration_seals_actual_clock_and_calibration(tmp_path):
    row=prepare(tmp_path)
    assert evidence.run(tmp_path,"design",dict(register=True))["ok"]
    d=get(tmp_path,"design/calibration.json")
    d["actual"][0]+=.0001
    put(tmp_path,"design/calibration.json",d)
    assert not evidence.run(tmp_path,"design",dict(final=True))["ok"]
    assert not experiments.log_experiment(tmp_path,"q1","baseline","simple",dict(mae=1),run_id="simple",
                                          code_file="p.py",data_file=row["data"][0])["ok"]


def test_duplicate_and_no_signal_control_indices():
    mod=laboratory._load("mechanism_trial")
    assert list(mod.assignments(["a","b","c"],4,10))==[]
    assert sorted(mod.assignments(["a","b","a","b"],4,100))==[[0,3,2,1],[2,1,0,3],[2,3,0,1]]
    terms=[dict(kind="hinge_product",threshold=1.,feature="x",other="y")]
    s={"x":[1,2,3],"y":[1,2,3]}
    plan=mod.calibrate(terms,"relative",s,[1,2,3],[1,6,21])
    assert plan["coefficients"]==pytest.approx([1])
    assert mod.predict(plan,s,[1,2,3],strength=0.)==[1,2,3]
    assert mod.predict(plan,s,[1,2,3])==pytest.approx([1,6,21])


def test_registry_exposes_all_json_checks_and_precise_functions():
    import re
    from mathagent_kit import domain_checks
    q=next(q for q in registry.questions() if q["key"]=="algorithm_ids")
    functions=set(registry.ids("laboratory"))
    assert functions==set(laboratory.FUNCTIONS)
    assert set(domain_checks.KINDS)<=set(registry.SUBPROBLEM_OPTIONS["validation"])
    chosen=["policy_panel.group_time","mechanism_trial.calibrate","allocation.vrptw"]
    assert set(startup.extra_value(q,chosen,re.compile("not-a-secret")))==set(chosen)
    p=laboratory.catalog("policy_panel.group_time")
    assert set(p["operators"])=={"cohort_controls"}
    assert "inputs" in p["examples"]["cohort_controls"]

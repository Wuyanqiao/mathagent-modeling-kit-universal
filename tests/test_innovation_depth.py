"""Paired evidence from a deliberately small forecast, never from a contest workspace."""
import inspect
import json
from statistics import mean

import pytest

from mathagent_kit import evidence, experiments, innovation


def predict(row, config):
    level = config["level"]
    if config["holiday_adjust"]:
        level += (1 if row["holiday"] else -1)
    return level


def save(ws, name, value):
    file = ws/name
    file.parent.mkdir(exist_ok=True, parents=True)
    file.write_text(value if isinstance(value,str) else json.dumps(value),encoding="utf8")


def record(ws, *, costs=False, outputs=None, alter=None, skip_branch=False, reuse_test=False):
    guide = innovation.guide()
    protocol = guide["results/protocol.json"]
    test_ids = [11,12,13,14]
    inputs = [{"holiday":bool(i%2)} for i in test_ids]
    truth = [11,9,11,9]
    save(ws,".mh/writing_spec.json",{"intake":{"confirmed":True}})
    save(ws,"data/raw.json",dict(features=inputs,actual=truth))
    source = inspect.getsource(predict)
    if skip_branch:
        source = "# if config['holiday_adjust']:\nprint(42)"
    save(ws,"code/model.py",source)
    config = {
        "b":{"level":5,"holiday_adjust":False},
        "strong":{"level":9.75,"holiday_adjust":False},
        "a":{"level":10,"holiday_adjust":False},
        "x":{"level":10,"holiday_adjust":True},
    }
    vals = {rid:[predict(row,c) for row in inputs] for rid,c in config.items()}
    vals.update(outputs or {})
    compare = guide["compare"]
    if costs:
        test_ids = [11]
        vals = {"b":[2],"strong":[5],"x":[8],"a":[7]}
        compare.update(metric="reward",lower_is_better=False)
        validation = {"mode":"aggregate","test_ids":test_ids,"values":vals,"reduction":"sum"}
        protocol.update(scope="single_instance")
        protocol.pop("slices")
        protocol.pop("calibration")
    else:
        validation = {"train_ids":[1,2],"test_ids":test_ids,"actual":truth,
                      "predictions":vals,"chronological":True}
        calibration_ids = test_ids if reuse_test else [3,4,5,6]
        save(ws,protocol["calibration"],dict(train_ids=[1,2],test_ids=calibration_ids,actual=truth,
                                            predictions={"b":vals["b"]},chronological=True))
    save(ws,compare["validation"],validation)
    roles = {"b":"baseline","strong":"candidate","a":"ablation","x":"improved"}
    for rid,role in roles.items():
        log = dict(guide["results/x.json"],run_id=rid,test_ids=test_ids,config=config[rid],outputs=vals[rid])
        log["conditions"] = log["conditions"].copy()
        if alter:
            alter(log)
        file = protocol["receipts"][rid]
        save(ws,file,log)
        score = vals[rid][0] if costs else mean(abs(x-y) for x,y in zip(vals[rid],truth))
        artifacts = [file]
        if not costs and role=="baseline":
            artifacts.append(protocol["calibration"])
        res = experiments.log_experiment(ws,"q1",role,rid,{compare["metric"]:score},run_id=rid,
                                          data_file="data/raw.json",code_file="code/model.py",
                                          artifacts=artifacts,seed=12)
        assert res["ok"],res
    save(ws,compare["innovation"]["protocol"],protocol)
    return compare


def details(ws, params):
    result = evidence.run(ws,"compare",params)
    assert result["ok"], result
    return result["record"]["details"]


def test_diagnose_then_test_separate_samples_and_audit_receipts(tmp_path):
    args = record(tmp_path)
    data = evidence.run(tmp_path,"diagnose",innovation.guide()["diagnose"])
    assert data["ok"],data
    assert data["diagnosis"]["bias"]==-5 and data["diagnosis"]["worst_case"]==3
    assert data["diagnosis"]["lag1_residual_acf"]==pytest.approx(-.75)
    assert not (tmp_path/".mh/evidence.json").exists()
    result = details(tmp_path,args)
    assert result["paired"]["x"]["wins"]==4
    report = result["innovation"]
    assert report["supported"] and report["gain_vs_ablation"]==1
    assert report["gains"]["strong"]==1
    assert report["slices"][0]["gains"]["a"]==1
    assert evidence.run(tmp_path,"trace",{"id":"cmp"})["ok"]
    save(tmp_path,"results/a.json",{})
    audit = evidence.run(tmp_path,"trace",{"id":"cmp"})
    assert not audit["ok"] and audit["stale"]==["cmp"]


def test_known_deterministic_instance_only_reports_local_gain(tmp_path):
    result = details(tmp_path,record(tmp_path,costs=True))
    report = result["innovation"]
    assert report["supported"] and report["scope"]=="single_instance"
    assert report["gains"]["strong"]==3 and result["paired"]["x"]["wins"]==1
    assert "gain_survives_one_deletion" not in result["paired"]["x"]


@pytest.mark.parametrize("problem",["config","conditions","outputs","test_ids","renamed"])
def test_cannot_substitute_an_incomparable_trial(tmp_path,problem):
    def alter(log):
        if log["run_id"]=="a":
            if problem=="config":
                log["config"]["level"]=20
            elif problem=="conditions":
                log["conditions"]["information"]="预知下一期真实值"
            elif problem=="outputs":
                log["outputs"]=[10,10,9,8]
            elif problem=="test_ids":
                log["test_ids"]=[14,13,12,11]
        if log["run_id"]=="strong" and problem=="renamed":
            log["config"]={"level":10,"holiday_adjust":True}
    args = record(tmp_path,alter=alter)
    assert not evidence.run(tmp_path,"compare",args)["ok"]
    assert not (tmp_path/".mh/evidence.json").exists()


def test_average_improvement_disguises_failed_condition(tmp_path):
    # Positive 0.25 average gain but forecast is worse in the holiday slice.
    result = details(tmp_path,record(tmp_path,outputs={"x":[9.5,9,9.5,9]}))
    report = result["innovation"]
    assert not report["supported"] and report["status"]=="limited"
    assert report["paired"]["a"]["losses"]==2
    assert report["paired"]["a"]["worst_case"]==11
    assert report["slices"][0]["gains"]["a"]<0<report["gain_vs_ablation"]


def test_one_favourable_case_and_a_better_competitor(tmp_path):
    vals = {"x":[11,10,10.5,9.5],"strong":[11,9,11,9]}
    result = details(tmp_path,record(tmp_path,outputs=vals))
    assert result["winner"]=="strong"
    assert result["innovation"]["status"]=="contradicted"
    assert result["innovation"]["gains"]["strong"]<0
    assert not result["innovation"]["supported"]


def test_diagnosis_must_not_tune_on_final_test_cases(tmp_path):
    args = record(tmp_path,reuse_test=True)
    result = evidence.run(tmp_path,"compare",args)
    assert not result["ok"] and "校准样本" in result["error"]


def test_unlogged_posthoc_calibration_is_rejected(tmp_path):
    args = record(tmp_path)
    protocol = innovation.guide()["results/protocol.json"]
    protocol["calibration"] = "results/after_the_fact.json"
    save(tmp_path,"results/protocol.json",protocol)
    save(tmp_path,protocol["calibration"],(tmp_path/"results/calibration.json").read_text())
    result = evidence.run(tmp_path,"compare",args)
    assert not result["ok"] and "artifacts" in result["error"]


def test_comments_cannot_implement_a_switch(tmp_path):
    result = details(tmp_path,record(tmp_path,skip_branch=True))
    assert not result["innovation"]["supported"]


def test_legacy_declaration_preserves_measurement_not_originality(tmp_path):
    args = record(tmp_path)
    del args["innovation"]["protocol"]
    report = details(tmp_path,args)["innovation"]
    assert report["gain_vs_ablation"]==1 and not report["supported"]
    assert report["status"]=="unverified"


def test_ablation_can_be_listed_but_never_selected(tmp_path):
    args = record(tmp_path,outputs={"a":[11,9,11,9],"x":[11,10,11,9]})
    args["candidates"].append("a")
    result = details(tmp_path,args)
    assert result["winner"]!="a"
    assert result["innovation"]["status"]=="contradicted"


def test_only_renaming_the_branch_is_not_an_intervention(tmp_path):
    assert not innovation._uses_switch("if edit: print('variant')","edit")
    assert not innovation._uses_switch("if edit and False: output+=1","edit")
    assert not innovation._uses_switch("output = 1 if edit else 1","edit")
    assert innovation._uses_switch("output = 1 if edit else 2","edit")


def test_added_diagnostics_do_not_stale_old_comparisons(tmp_path):
    args = record(tmp_path)
    del args["innovation"]["protocol"]
    details(tmp_path,args)
    store = json.loads((tmp_path/".mh/evidence.json").read_text(encoding="utf8"))
    rec = store["records"]["cmp"]
    del rec["digest"],rec["details"]["paired"],rec["details"]["baseline_diagnosis"]
    er = rec["details"]["innovation"]
    rec["details"]["innovation"] = {k:er[k] for k in ("run_id","ablation","change","gain_vs_ablation")}
    rec["digest"] = evidence._digest(rec)
    save(tmp_path,".mh/evidence.json",store)
    audit = evidence.run(tmp_path,"trace",{"id":"cmp"})
    assert audit["ok"] and "supported" not in audit["chain"]["cmp"]["details"]["innovation"]
    save(tmp_path,"code/model.py","print(42)")
    assert not evidence.run(tmp_path,"trace",{"id":"cmp"})["ok"]


def test_gains_are_oriented_and_a_single_outlier_is_detected():
    data = {"mode":"aggregate","test_ids":[1,2,3],"reduction":"mean",
            "values":{"b":[2,1,3],"x":[8,0,1]}}
    out = innovation.paired(data,"x","b","profit",False)
    assert out["wins"]==1 and out["losses"]==2 and out["worst_gain"]==-2
    assert out["largest_gain_case"]==1 and not out["gain_survives_one_deletion"]
    data = {"actual":[1,2,3],"test_ids":[1,2,3],"predictions":{"b":[1,1,1],"x":[1,2,1]}}
    for metric,lower in (("accuracy",False),("rmse",True),("r2",False)):
        out = innovation.paired(data,"x","b",metric,lower)
        assert out["wins"]==1 and out["ties"]==2 and out["worst_gain"]==0

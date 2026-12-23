from copy import deepcopy
import json

import numpy as np
import pytest

from mathagent_kit import laboratory, domain_checks

stat = laboratory._load("statistics_lab")


def data(n, start, groups=False):
    rng = np.random.default_rng(92+start)
    x = rng.normal(size=(n,3))
    out = (x[:,0]-x[:,1] + rng.normal(size=n) > .8).astype(int)
    x[0,0] = np.nan
    d = dict(x=x, y=out, ids=[f"r{start}/{i}" for i in range(n)],
             decision_time=[start]*n, available_at=np.full_like(x,start-1), label_available_at=[start+1]*n)
    if groups:
        d["groups"] = [f"g{start}/{i//2}" for i in range(n)]
    return d


def test_influence_exact_small_perturbations():
    import statsmodels.api as sm
    rng = np.random.default_rng(41)
    x = rng.uniform(-3,4,size=(30,2))
    x[:,1] += 40*x[:,0]
    y = x[:,0] + rng.normal(0,.3,len(x))
    y[-1] += 5
    development = dict(ids=[f"a{i}" for i in range(30)],x=x,y=y)
    audit = stat.regression_review(development,["p","q"],ordered=True)
    d = audit["diagnostics"]
    fit = sm.OLS(y,sm.add_constant(x)).fit()
    influence = fit.get_influence()
    assert d["hc3_standard_errors"] == pytest.approx(fit.HC3_se)
    assert d["vif"]["p"] == pytest.approx(1/(1-np.corrcoef(x.T)[0,1]**2))
    assert d["durbin_watson"] is not None and d["breusch_pagan_koenker"]
    for i, row in enumerate(d["rows"]):
        keep = np.arange(len(y)) != i
        f = sm.OLS(y[keep],sm.add_constant(x[keep])).fit()
        assert row["loo_prediction"] == pytest.approx(f.predict(np.r_[1,x[i]])[0])
        assert row["r2_without"] == pytest.approx(f.rsquared)
        assert row["cook"] == pytest.approx(influence.cooks_distance[0][i])
        assert row["studentized_deleted"] == pytest.approx(influence.resid_studentized_external[i])
        assert row["dffits"] == pytest.approx(influence.dffits[0][i])
    assert audit["models"]["huber"]["weights"][-1] < .2
    json.dumps(audit,allow_nan=False)


def test_rank_loss_is_reported_and_perfect_fit_has_no_test():
    opt = laboratory.examples()["case_sensitivity"]
    opt["development"]["x"] = [[0]]*7+[[1]]
    a = stat.regression_review(**opt)
    assert a["models"]["omission"]["status"] == "rank_loss"
    assert a["diagnostics"]["hc3_standard_errors"] is None
    opt["development"]["x"] = [[i] for i in range(8)]
    opt["development"]["y"] = list(range(8))
    b = stat.regression_review(**opt)
    assert not b["diagnostics"]["variance_resolved"]
    assert b["diagnostics"]["rows"][2]["cook"] is None
    assert not b["diagnostics"]["durbin_watson"]
    json.dumps(b,allow_nan=False)
    opt["development"]["x"] = [[1]]*8
    with pytest.raises(ValueError, match="Constant"):
        stat.regression_review(**opt)


def test_case_correction_keeps_original_and_all_branches():
    opt = laboratory.examples()["case_sensitivity"]
    opt["case"].update(kind="measurement_error",source="duplicate telemetry",record="7:00",
                       correction={"column":"response","before":2,"after":15})
    before = deepcopy(opt)
    a = stat.regression_review(**opt)
    assert before==opt
    assert a["models"]["omission"]["fit"]["n"]==7
    assert a["models"]["original"]["fit"]["n"]==8
    assert not a["review"]["source_verified"]
    assert "correction" in a["models"]
    for model in a["models"].values():
        assert model["external"]["ids"]==opt["holdout"]["ids"]
    values = {k:v["external"]["mae"] for k,v in a["models"].items()}
    claim = {"case_id":"h","external_mae":values}
    payload = dict(kind="case_sensitivity",inputs=opt,claim=claim)
    assert domain_checks.check(payload)["ok"]
    del values["original"]
    assert not domain_checks.check(payload)["ok"]
    opt["case"].pop("source")
    with pytest.raises(ValueError, match="source"):
        stat.regression_review(**opt)
    opt["case"]["kind"]="real_tail"
    with pytest.raises(ValueError, match="tail"):
        stat.regression_review(**opt)


@pytest.mark.parametrize("cost",[.3,1,8])
def test_threshold_and_calibration_against_enumeration(cost):
    y = np.array([0,1,0,1,0,0,1,0])
    p = np.array([.1,.2,.12,.55,.6,.9,.1,.33])
    t = stat._threshold(y,p,1.,cost)
    a = stat.binary_score(y,p,threshold=t,fn_cost=cost)
    brute = min(np.where(p>=v,1-y,cost*y).mean() for v in set(p)|{0.,1.})
    assert a["average_cost"] == pytest.approx(brute)
    assert sum(row["n"] for row in a["reliability"])==len(y)
    pairs = [(i>j)+.5*(i==j) for i in p[y==1] for j in p[y==0]]
    assert a["auc"] == pytest.approx(np.mean(pairs))
    assert stat.binary_score([0,1],[1,0])["auc"]==0
    assert stat.binary_score([1,1],[0,0])["auc"] is None
    with pytest.raises(ValueError):
        stat.binary_score([0,1],[0,1.001])


def test_entity_isolation_and_holdout_falsification():
    dev, test = data(240,0,True), data(40,5,True)
    opts = dict(names=list("abc"),label="event",candidates=["logit","knn","gaussian_nb","lda","qda","forest"],
                folds=3,inner_folds=2,fn_cost=3,exchangeable_units=True)
    a = stat.binary_challenge(dev,test,**opts)
    assert a["status"]=="scored" and set(a["development"])==set(opts["candidates"])
    mapping = dict(zip(dev["ids"],dev["groups"]))
    for fold in a["splits"]:
        seen = set()
        for subset in [fold["outer_valid"],*fold["calibration"]]:
            g = {mapping[id_] for id_ in subset}
            assert not g.intersection(seen)
            seen |= g
        assert seen==set(mapping.values())
    test["y"] = 1-test["y"]
    b = stat.binary_challenge(dev,test,**opts)
    assert a["frozen_sha256"]==b["frozen_sha256"]
    assert a["external"]["predictions"]==b["external"]["predictions"]
    assert a["external"]["score"]["brier"]!=b["external"]["score"]["brier"]
    assert a["external"]["cost_minus_prior"]["resampling_units"]==20
    assert "causal" in a["external"]["local_explanation"]["scope"]
    json.dumps(a, allow_nan=False)


@pytest.mark.parametrize("bad,reason",[
    ("group","disjoint"),("row","disjoint"),("future","unavailable"),
    ("target","leakage"),("label_time","labels"),("matching","Identical"),("no_clock","available_at")])
def test_block_temporal_and_entity_leakage(bad, reason):
    d, t = data(80,2,True),data(30,5,True)
    if bad=="group": t["groups"][0]=d["groups"][-1]
    if bad=="row": t["ids"][0]=d["ids"][-1]
    if bad=="future": t["available_at"][1,0]=6
    if bad=="target": d["x"][:,0]=3+4*d["y"]
    if bad=="label_time": d["label_available_at"][0]=20
    if bad=="no_clock": d.pop("available_at")
    if bad=="matching":
        t["y"][0],t["x"][0]=d["y"][0],d["x"][0]
    with pytest.raises(ValueError, match=reason):
        stat.binary_challenge(d,t,list("abc"),label="event",exchangeable_units=True)


def test_replay_and_no_silent_dropping():
    payload = dict(kind="classification_trials",inputs=laboratory.examples()["classification_trials"])
    payload["inputs"]["candidates"].append("unknown")
    result = laboratory.run(payload)["computed"]
    assert sum(x["status"]=="failed" for x in result["trials"])==3
    assert "unknown" not in result["development"]
    claim = {k:result["external"]["score"][k] for k in ("matrix","average_cost","brier")}
    claim.update(frozen_sha256=result["frozen_sha256"])
    assert domain_checks.check(dict(payload,claim=claim))["ok"]
    claim["matrix"][0][0] += 1
    assert not domain_checks.check(dict(payload,claim=claim))["ok"]
    payload["inputs"]["candidates"]=["unknown"]
    assert not domain_checks.check(dict(payload,claim=claim))["ok"]

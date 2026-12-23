import copy
import json

import numpy as np
import pytest

from mathagent_kit import domain_checks, laboratory

lab=laboratory._load("forecast_lab")
base=laboratory._load("forecast_suite")


def sample():
    return np.random.default_rng(123).normal(size=96).tolist()


def test_known_first_order_change_and_decomposition():
    t=np.arange(120)
    y=t*.02+np.cos(t*np.pi/3) + (t>=64)*(8 + (t-64)*.4)
    r=lab.diagnostics(y,origin=108,period=6,trend="ct")
    assert r["change"]["first_post_index"]==64
    assert r["change"]["level_shift"]==pytest.approx(8)
    assert r["change"]["slope_change_per_tick"]==pytest.approx(.4)
    assert r["change"]["improves_penalized_fit"]
    d=r["decomposition"]
    assert np.array(d["trend"])+d["season"]+d["remainder"]==pytest.approx(y[:108])
    assert set(r["tests"])=={"Ljung_Box","ARCH_LM","KPSS","ADF"}
    assert lab.diagnostics([4]*25,origin=25,period=6)["status"]=="constant"
    json.dumps(r,allow_nan=False)


def test_wold_and_one_step_levinson():
    x=sample()
    z=x-np.mean(x)
    r=lab.diagnostics(x,origin=len(x),period=1)
    assert r["acf"][1]==pytest.approx(z[1:]@z[:-1]/(z@z))
    assert r["pacf"][1]==pytest.approx(r["acf"][1])
    assert r["pacf"][2]==pytest.approx((r["acf"][2]-r["acf"][1]**2)/(1-r["acf"][1]**2))


def test_fit_all_engines():
    s=[{"model":k} for k in ("ets","state_space","garch")]+lab.order_grid(
        p=[1],d=[0],q=[0],seasonal=[[0,0,0],[0,0,1]])
    r=lab.rolling_search(sample(),origins=[72],horizon=6,period=6,candidates=s)
    assert len(r["trials"])==7
    for trial in r["trials"]:
        assert trial["status"]=="success",trial
        if trial["likelihood"]:
            v=trial["likelihood"]
            assert v["bic"]==pytest.approx(-2*v["log_likelihood"]+v["parameter_count"]*np.log(trial["effective_n"]))
        if trial["name"]=="garch":
            p=trial["parameters"]
            var=trial["conditional_variance"]
            assert var[1]==pytest.approx(p["omega"]+(p["alpha[1]"]+p["beta[1]"])*var[0])
        assert len(trial["forecast"])==6
        assert np.all(np.array(trial["lower"])<=np.array(trial["upper"]))
    assert lab.score_trials(json.loads(json.dumps(r,allow_nan=False)))==r["scores"]


def test_offsets_and_no_future_information():
    y=[4,7,2,5]*12
    released=[i+2 for i in range(len(y))]
    opts=dict(released=released,period=4,candidates=[],origins=[24],horizon=7)
    r=lab.rolling_search(y,**opts)
    a,b=r["trials"]
    assert a["forecast"]==[7]*7
    assert b["forecast"]==y[24:31] and b["stop"]==22 and b["unavailable_ticks"]==[22,23]
    y[22:]=[999]*26
    new=lab.rolling_search(y,**opts)
    assert all(u["forecast"]==v["forecast"] for u,v in zip(r["trials"],new["trials"]))
    with pytest.raises(ValueError,match="later"):
        lab.diagnostics(y,period=4,released=released,origin=24)
    with pytest.raises(ValueError,match="Irregular"):
        lab.rolling_search(y,ticks=np.arange(len(y))**2,**{**opts,"released":None})


def test_missing_not_attempted_nonconvergence_and_partial_scores():
    y=sample()
    opts=dict(period=6,horizon=6,origins=[48,60],window=24,candidates=[
        {"model":"garch","skip_reason":"Not a variance question"},
        {"model":"arima","order":[2,0,1],"iterations":1},
        {"model":"sarima","order":[6,0,0],"seasonal":[1,0,0]}])
    y[30]=None
    r=lab.rolling_search(y,**opts)
    assert len(r["trials"])==10 and not r["scores"]["common_origins"]
    assert {u["status"] for u in r["trials"]}=={
        "missing_input","success","not_converged","fit_failed","unattempted"}
    assert not r["scores"]["models"]["naive"]["full"]
    y[30]=3
    r=lab.rolling_search(y,**opts)
    assert not r["scores"]["models"]["garch"]["available"]
    assert r["scores"]["models"]["garch"]["fallback_to_naive"]==r["scores"]["models"]["naive"]["full"]
    y[61]=None
    r=lab.rolling_search(y,**opts)
    assert r["scores"]["models"]["naive"]["unscored_count"]==1
    assert r["scores"]["models"]["naive"]["available"]["n"]==11
    assert r["scores"]["models"]["naive"]["full"] is None


def test_grid_and_frozen_selection():
    y=[2,5,8]*24
    grid=lab.order_grid(p=range(4),d=[1],q=range(4))
    assert len(grid)==16
    cfg=dict(period=3,horizon=4,candidates=grid[:1],development=[30,38],holdout=[48,56])
    r=lab.challenge(y,**cfg)
    assert r["selected"]=="seasonal_naive"
    assert r["holdout"]["scores"]["models"]["seasonal_naive"]["full"]["mae"]==0
    with pytest.raises(ValueError,match="precede"):
        lab.challenge(y,**dict(cfg,holdout=[41]))
    rel=list(range(len(y)))
    rel[39]=54
    with pytest.raises(ValueError,match="released"):
        lab.challenge(y,released=rel,**cfg)
    with pytest.raises(ValueError,match="preselected"):
        lab.rolling_search(y,period=3,horizon=4,origins=[48],candidates=grid,phase="holdout")


def test_claim_and_drift():
    p=dict(kind="forecast_trials",inputs=laboratory.examples()["forecast_trials"])
    r=laboratory.examine(p)["computed"]
    models=r["scores"]["models"]
    p["claim"]=dict(counts={k:v["counts"] for k,v in models.items()},
                    full_mae={k:v["full"]["mae"] for k,v in models.items()})
    assert domain_checks.check(p)["ok"]
    p["claim"]["full_mae"]["naive"]+=.01
    assert not domain_checks.check(p)["ok"]
    m=copy.deepcopy(r)
    m["trials"][0]["elapsed_s"]+=1
    assert lab.replay_signature(r)==lab.replay_signature(m)
    m["trials"][-1]["likelihood"]["bic"]+=1
    with pytest.raises(ValueError,match="criterion"):
        lab.score_trials(m)
    r["trials"].pop()
    with pytest.raises(ValueError,match="candidate"):
        lab.score_trials(r)


def test_predeclared_support():
    report=lab.rolling_search([9,0,9,0,9,0,9],period=1,horizon=1,origins=[6],candidates=[])
    audit=lab.support_audit(report,lower=1)
    assert audit["models"]["naive"]["point_outside"]==[[6,1]]
    assert audit["models"]["naive"]["interval_outside"]==[[6,1]]
    assert report["trials"][0]["forecast"]==[0]
    assert report["trials"][0]["lower"]==[-9]


def test_legacy_fold_isolation_and_conformal_rank():
    y=np.arange(9.0)
    def mutate(x,h):
        x[:]=77
        return np.full(h,3)
    base.rolling_cv_evaluate(y,mutate,initial_train=3,horizon=2)
    assert y.tolist()==list(range(9))
    with pytest.raises(ValueError):
        base.rolling_cv_evaluate(y,lambda t,h:[3],initial_train=3,horizon=2)
    with pytest.raises(ValueError):
        base.residual_diagnostics([3,1,2,np.nan,1])
    assert base.conformal_prediction_interval([3,2,1],[0,0,0],[1])["half_width"] is None
    assert base.conformal_prediction_interval([3,2,1],[0,0,0],[1],alpha=.5)["half_width"]==2

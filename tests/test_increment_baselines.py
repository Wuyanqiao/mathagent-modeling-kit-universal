import pytest
import numpy as np
from mathagent_kit import laboratory

lab=laboratory._load("forecast_lab")


def test_training_only_displacement_intervals():
    y=[0,1,5,3,6,10,9,10,1030,210]
    releases=list(range(len(y)))
    releases[7]=9
    r=lab.rolling_search(y,period=1,horizon=2,origins=[8],released=releases,
                         candidates=lab.trend_baselines([2,4]))
    for row in r["trials"][1:]:
        n=r["candidates"][row["name"]].get("span",1)
        def rate(z):
            if row["name"]=="drift":
                return (z[-1]-z[0])/(len(z)-1)
            return np.median(np.diff(z[-1-n:]))
        for lead in (2,3):
            z=y[:7]
            expect=z[-1]+rate(z)*lead
            assert row["forecast"][lead-2]==pytest.approx(expect)
            errors=[abs(z[i+lead]-z[i]-rate(z[:i+1])*lead) for i in range(n,7-lead)]
            if errors:
                assert row["upper"][lead-2]==pytest.approx(expect+max(errors))
            else:
                assert row["upper"][lead-2] is row["lower"][lead-2] is None
            assert row["calibration_counts"][lead-1]==len(errors)


def test_median_trend_does_not_update_spec_on_holdout():
    y=[1,2,3,5,6,7,9,10,11,0,0,0,0]
    r=lab.challenge(y,period=1,horizon=1,development=[4,7],holdout=[9,10],
                    candidates=lab.trend_baselines())
    assert r["selected"]=="median_increment_3"
    assert r["holdout"]["scores"]["models"][r["selected"]]["full"]["mae"]>0
    r=lab.rolling_search(y,origins=[3],horizon=1,period=1,candidates=lab.trend_baselines())
    assert r["trials"][-1]["status"]=="insufficient_history"
    with pytest.raises(ValueError):
        lab.trend_baselines([3,3])
    with pytest.raises(ValueError):
        lab.trend_baselines([True])


def test_replay_does_not_invent_wall_clock_or_likelihood():
    p=dict(kind="forecast_trials",inputs=laboratory.examples()["forecast_trials"])
    r=laboratory.examine(p)["computed"]
    models=r["scores"]["models"]
    p["claim"]=dict(counts={k:v["counts"] for k,v in models.items()},
                    full_mae={k:v["full"]["mae"] for k,v in models.items()})
    out=laboratory.examine(p)
    assert out["ok"] and lab.score_trials(out["computed"])==r["scores"]
    r["trials"][-1]["likelihood"]["family"]="mixed"
    with pytest.raises(ValueError,match="comparison group"):
        lab.score_trials(r)
    p["claim"]["counts"]["naive"]["success"]=True
    assert not laboratory.examine(p)["ok"]

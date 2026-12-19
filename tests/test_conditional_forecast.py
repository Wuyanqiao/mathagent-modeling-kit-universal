import copy

import numpy as np
import pytest

from mathagent_kit import laboratory as lab

fit=lab.function("statistics_lab.rolling_regression")


def study():
    n=22
    tags=[f"r{i}" for i in range(n)]
    return dict(data=dict(ids=tags,x=[[(i%4)**2, i] for i in range(n)],
                         y=[5+2*i-3*(i%4)**2 for i in range(n)],
                         decision_time=list(range(n)),available_at=[[i,i] for i in range(n)],
                         label_available_at=[i+2 for i in range(n)]),
                names=["head","power"],target="yield",unit="kg",
                candidates=[dict(name="trend",model="ols"),dict(name="kernel",model="rbf",gamma=.2,alpha=.5)],
                period=4,development=tags[10:16],holdout=tags[17:])


def test_outcomes_cannot_change_their_own_forecast():
    spec=study()
    r=fit(**spec)
    assert r["protocol"]["name"]=="trend"
    for row in r["holdout"]:
        i=int(row["id"][1:])
        assert row["pending_ids"]==[f"r{i-1}"]
        assert "kernel" not in row["runs"]
        assert row["runs"]["trend"]["prediction"]==pytest.approx(row["actual"])
        assert row["runs"]["seasonal"]["prediction"]==spec["data"]["y"][i-4]
    spec["data"]["y"][16:]=[-100000]*6
    q=fit(**spec)
    assert q["protocol_sha256"]==r["protocol_sha256"]
    assert q["holdout"][0]["runs"]["trend"]["prediction"]==r["holdout"][0]["actual"]
    assert q["holdout"][1]["runs"]["trend"]["prediction"]!=pytest.approx(r["holdout"][1]["actual"])


def test_analytical_rbf_scaling_and_full_failure_audit():
    spec=study()
    spec["candidates"].append(dict(name="three",model="knn",neighbors=12))
    r=fit(**spec)
    x=np.array(spec["data"]["x"][:9])
    y=np.array(spec["data"]["y"][:9])
    M=((x[:,None,:]-x[None,:,:])/x.std(0))**2
    weights=np.linalg.solve(np.exp(-.2*M.sum(2))+.5*np.eye(len(y)),y-y.mean())
    distances=np.sum(((x-spec["data"]["x"][10])/x.std(0))**2,axis=1)
    expected=y.mean()+weights@np.exp(-.2*distances)
    assert r["development"][0]["runs"]["kernel"]["prediction"]==pytest.approx(expected)
    count=r["scores"]["development"]
    assert count["three"]["full"] is None
    assert count["three"]["failed"]==["r10","r11","r12"]
    assert count["trend"]["common"]["n"]==3 and count["trend"]["full"]["n"]==6


def test_multiple_seeds_cannot_be_cherry_picked():
    q=study()
    q["candidates"]=[
        dict(name="pool",model="forest",trees=5,leaf=1,seeds=[1,5]),
        dict(name="unfitted",model="mlp",width=2,iterations=1,seeds=[9,8],alpha=.01),
        dict(name="support",model="svr",C=1.,gamma=.3,epsilon=.2)]
    r=fit(**q)
    for row in r["development"]:
        pool=row["runs"]["pool"]
        assert pool["prediction"]==np.mean([p["prediction"] for p in pool["repeats"]])
        assert row["runs"]["unfitted"]["prediction"] is None
        assert row["runs"]["support"]["prediction"] is not None
    assert r["scores"]["development"]["pool"]["common"] is None


def test_reject_when_prior_vintage_or_selection_clock_is_missing():
    for key,idx,val in [("label_available_at",15,18),("label_available_at",17,17),
                        ("decision_time",9,8.5),("available_at",10,[9,11])]:
        spec=study()
        spec["data"][key][idx]=val
        with pytest.raises(ValueError):
            fit(**spec)
    data=lab.examples()["conditional_forecast"]
    report=lab.examine(dict(kind="conditional_forecast",inputs=data))
    assert "One test" in report["computed"]["cautions"][0]

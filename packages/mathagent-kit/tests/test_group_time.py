import math

import numpy as np
import pytest
from mathagent_kit import laboratory as lab

calc=lab.function("policy_panel.group_time")


def panel(first=(2,2,3,3,5,5), n=5):
    i,t=np.indices((len(first),n))
    start=np.asarray(first)[:,None]
    e=t-start
    y=2*i+3*t+(1+start+e*.25)*(e>=0)
    return dict(outcomes=y,exposed=(e>=0),units=[str(j) for j in range(len(first))],
                periods=[2**k for k in range(n)],events=[-2,-1,0,1,2],controls="not_yet",
                anticipation=0, independent_units=True,outcome_unit="index points")


def cell(r,g,e):
    return next(row for row in r["cells"] if row["cohort"]==g and row["event"]==e)


def test_calendar_labels_and_different_composition():
    r=calc(**panel())
    assert cell(r,4,-1)["status"]=="reference"
    assert cell(r,4,-2)["estimate"]==0
    assert cell(r,4,0)["control_n"]==4 and cell(r,4,1)["control_n"]==2
    assert cell(r,8,0)["control_n"]==2
    assert cell(r,8,2)["status"]=="outside_panel"
    assert [v["estimate"] for v in r["available"]]==pytest.approx([0,3.5,3.75,3.5])
    assert [v["estimate"] for v in r["balanced"]]==pytest.approx([0,3.,3.25,3.5])
    assert all(v["se"]==pytest.approx(0,abs=1e-14) for v in r["balanced"])
    assert r["common_cohorts"]==[4]


def test_no_extra_support_after_last_cohort_and_no_lookahead():
    r=calc(**panel((1,2,3,4),5))
    assert cell(r,2,2)["control_n"]==1 and cell(r,2,2)["se"] is None
    assert cell(r,4,2)["status"]=="no_eligible_controls"
    assert cell(r,4,2)["estimate"] is None and cell(r,8,1)["estimate"] is None
    assert not r["common_cohorts"] and not any(m["represented"] for m in r["balanced"])
    cfg=panel((0,2,3,4))
    z=calc(**dict(cfg,controls="never"))
    assert z["supported_post_cells"]==0
    assert cell(z,1,0)["status"]=="no_clean_base"
    r=calc(**dict(cfg,anticipation=1))
    assert cell(r,4,0)["control_n"]==1
    assert cell(r,4,-1)["status"]=="anticipation_window"


@pytest.mark.parametrize("strategy",["never","not_yet"])
def test_changes_equal_separate_ols_in_each_risk_set(strategy):
    rng=np.random.default_rng(18)
    start=np.repeat([3,4,6,10],[4,7,9,11])
    p=panel(start,n=8)
    p["outcomes"]+=rng.normal(size=(31,8))
    ans=calc(**dict(p,controls=strategy))
    for c in ans["cells"]:
        if c["estimate"] is None:
            continue
        g=int(math.log2(c["cohort"]))
        t=g+c["event"]
        a=start==g
        ok=a | (start>=(8 if strategy=="never" else max(g-1,t)+1))
        X=np.column_stack((np.ones(ok.sum()),a[ok]))
        changes=p["outcomes"][ok,t]-p["outcomes"][ok,g-1]
        assert c["estimate"]==pytest.approx(np.linalg.lstsq(X,changes,rcond=None)[0][1])


def test_reused_control_covariance_by_stratified_exact_sign_flips():
    # Two sampled units per stratum. The variance contribution for a mean
    # is the squared half-difference. Reuse the same sign wherever that unit
    # appears. This independently catches diagonal-only aggregate variances.
    from itertools import product
    p=panel()
    p["outcomes"]+=np.random.default_rng(34).normal(size=(6,5))
    ans=calc(**p)
    simulated=[]
    for signs in product((0,1),repeat=3):
        x,y,z=(p["outcomes"][2*i+c] for i,c in enumerate(signs))
        early=x[2]-x[1]-(y[2]-y[1]+z[2]-z[1])/2
        late=y[3]-y[2]-(z[3]-z[2])
        simulated.append((early+late)/2)
    agg=next(a for a in ans["available"] if a["event"]==0)
    assert agg["estimate"]==pytest.approx(np.mean(simulated))
    assert agg["se"]==pytest.approx(np.std(simulated))
    assert all(x["se"] is None for x in calc(**dict(p,independent_units=False))["available"])


@pytest.mark.parametrize("bad",["reverse","unit","shape","incomplete","order","zero","period","outcome"])
def test_illegal_comparisons(bad):
    p=panel()
    if bad=="reverse":
        p["exposed"][0,-1]=False
    elif bad=="unit":
        p["units"][1]=p["units"][0]
    elif bad=="shape":
        p["exposed"]=p["exposed"][:2]
    elif bad=="incomplete":
        p["outcomes"][4,2]=np.nan
    elif bad=="order":
        p["periods"].reverse()
    elif bad=="zero":
        p["exposed"][:]=False
    elif bad=="period":
        p["events"]=[-1]
    elif bad=="outcome":
        p["outcome_unit"]=" "
    with pytest.raises(ValueError):
        calc(**p)

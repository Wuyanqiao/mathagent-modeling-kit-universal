from copy import deepcopy
from fractions import Fraction

import numpy as np
import pytest
from scipy.optimize import minimize

from mathagent_kit import proofs, laboratory as lab

m = lab.function("margin.bracket")


def test_mixed_penalty_is_not_the_box_dual():
    p = dict(x=[[-1],[1]], y=[-1,1], linear="1/4")
    a = m(**p,squared=0)
    b = m(**p,squared="1/2")
    assert a["weights"] == [.25] and a["at_linear_cap"] == 2
    assert a["bias_interval"] == [-.75,.75]
    assert b["weights"] == [.625] and b["alpha"]==[.625,.625]
    assert b["bias_interval"] == [0.,0.]
    assert a["upper"]=="7/16" and b["upper"]=="23/32"
    for r in [a,b]:
        assert proofs.check(r["certificate"])["attained"]
    assert not proofs.check(dict(b["certificate"],squared=0))["ok"]


def test_certificate_cannot_use_rounded_gap_as_zero():
    p = proofs.guide()["examples"]["margin_bound"]
    assert proofs.check(p)["attained"]
    for kw in [dict(upper="5/6"),dict(bias=1),dict(lower=1),
               dict(alpha=[1,2]),dict(alpha=[1,1]),dict(x=[[0],[0]]),
               dict(y=[-1,-1]),dict(x=[[]]),dict(y=[True,False]),dict(linear=-1)]:
        assert not proofs.check(dict(p,**kw))["ok"]
    approx = dict(p,lower=0,alpha=[0,0])
    assert proofs.check(approx)["ok"] and not proofs.check(approx)["attained"]
    body = dict(kind="margin_bracket",inputs=lab.examples()["margin_bracket"])
    out = lab.run(body)["computed"]
    claim = {k:out[k] for k in ("upper","lower","gap")}
    assert lab.run(dict(body,claim=claim),verify=True)["ok"]
    assert not lab.run(dict(body,claim=dict(claim,gap=0)),verify=True)["ok"]


@pytest.mark.parametrize("c,d",[(0,1),(.9,0),(.7,.17)])
def test_random_duals_vs_independent_primal_slack_program(c,d):
    for seed in range(5):
        rng = np.random.default_rng(seed+11)
        X = rng.integers(-4,5,(10,3))
        y = np.array([-1]*6+[1]*4)
        trial = m(X.tolist(),y.tolist(),linear=c,squared=d)
        checked = proofs.check(trial["certificate"])
        assert checked["ok"] and trial["gap_float"] < 2.e-5
        def primal(t):
            return t[:3]@t[:3]+np.sum(t[4:]*(c+d*t[4:]))
        r = minimize(primal,np.r_[np.zeros(4),np.ones(10)],method="SLSQP",
                     constraints=[dict(type="ineq",fun=lambda t:y*(X@t[:3]+t[3])-1+t[4:])],
                     bounds=[(None,None)]*4+[(0,None)]*10,options=dict(ftol=1.e-11))
        assert r.success and abs(r.fun-float(Fraction(checked["primal"]))) < 2e-5


def test_degenerate_rows_and_invalid_coefficients():
    r = m([[0],[0]],[1,-1],linear=1,squared=0)
    assert r["bias_interval"]==[-1,1] and r["ties"]==2 and r["training_correct"]==0
    for c,d in [(0,0),("0/0",1),(.1,-1),(True,1),("1e9999999999",1)]:
        with pytest.raises(ValueError):
            m([[1],[2]],[-1,1],linear=c,squared=d)


@pytest.mark.parametrize("name",["svc_linear","svc_rbf"])
def test_margin_is_not_probability(name):
    p = deepcopy(lab.examples()["classification_trials"])
    p.update(candidates=[name])
    challenge = lab.function("statistics_lab.binary_challenge")
    r = challenge(**p)
    assert r["status"]=="scored" and r["external"]["brier_minus_uncalibrated"] is None
    assert r["external"]["uncalibrated"]["brier"] is None
    assert len(r["external"]["uncalibrated"]["margin"])==len(p["holdout"]["y"])
    p["holdout"]["y"] = [1-t for t in p["holdout"]["y"]]
    rr = challenge(**p)
    assert rr["frozen_sha256"]==r["frozen_sha256"] and rr["external"]["predictions"]==r["external"]["predictions"]


def test_rounding_std_on_half_boundary_and_degrees():
    from mathagent_kit import material_validators as mv
    p = dict(matrix=[[0,0],[1,3]],mean=["0","2"],std=[0,2],ddof=0,digits=0)
    assert mv.column_moments(p)==(True,True,4)
    assert not mv.column_moments(dict(p,std=[1,2]))[1]
    assert not mv.column_moments(dict(p,ddof=1))[1]
    with pytest.raises(ValueError):
        mv.column_moments(dict(p,ddof=True))

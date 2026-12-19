import pytest
import numpy as np
from mathagent_kit import laboratory as lab, material_validators as mv, proofs

d=lab._load("recurrence")
f=lab._load("forecast_lab")


@pytest.mark.parametrize("expr,point,truth",[
    ("x-x**3",0,"attracting"), ("x+x**3",0,"unstable"), ("x-x**2",0,"unstable"),
    ("2-x",1,"neutral"), ("-x+x**3",0,"attracting"), ("-x-x**3",0,"unstable"),
    ("x",3,"neutral"), ("(x-2)**4 +2",2,"attracting"), ("3*x*(1-x)","2/3","attracting"),
    ("x/2+1",2,"attracting"), ("4*x*(1-x)","3/4","unstable")])
def test_rational_map(expr,point,truth):
    spec=dict(kind="proof_certificate",method="scalar_map",variable="x",update=expr,fixed=point,claim=truth)
    r=proofs.check(spec)
    assert r["ok"] and r["classification"]==truth
    for other in {"neutral","unstable","attracting"}-{truth}:
        assert proofs.check(dict(spec,claim=other))["status"]=="counterexample"
    assert proofs.check(dict(spec,update="x+1"))["status"]=="counterexample"


def test_sustained_and_transient_modes():
    r=d.affine([[.4,10],[0,.5]],[1,0],steps=12)
    assert r["transition"]["maximum_two_norm"]>10
    assert r["transition"]["linearized_test"]=="inside"
    r=d.affine([[1,1],[0,1]],[0,1],steps=15)
    assert r["fixed_point_type"]=="family" and r["values"][-1]==[15,1]
    assert r["transition"]["linearized_test"]=="boundary_unresolved"
    assert d.affine([[1]],[0],bias=[1],steps=3)["fixed_point_type"]=="inconsistent"
    p=dict(initial=[1,0],matrix=[[0,1],["-1/2",0]],digits=None,
           outputs=[dict(step=2,variable=0,value="-1/2")])
    assert mv.matrix_steps(p)==(True,True,1)
    p["outputs"][0]["step"]=3
    assert mv.matrix_steps(p)==(False,False,1)


def test_feedback_saturated_equilibrium_and_actual_local_derivative():
    r=d.saturating_feedback([[0,0],[.25,0]],[1,0],[0,8],12)
    zero,positive=r["states"]
    assert zero["perturbation"]["radius"]>1
    assert positive["state"]==pytest.approx([6,1.5])
    assert positive["propagator_radius"]==pytest.approx(1.)
    assert positive["perturbation"]["radius"]==pytest.approx(.5**.5)
    for gain in [.5,1,3]:
        v=d.saturating_feedback([[0]],[1],[gain],7)
        assert len(v["states"])==1+(gain>1)
        assert v["near_threshold"]==(gain==1)
    for a in [1,2,-.5]:
        with pytest.raises(ValueError):
            d.saturating_feedback([[a]],[1],[1],10)


def test_recursive_polynomial_no_read_ahead():
    y=[.18]
    for _ in range(23):
        y.append(3.45*y[-1]*(1-y[-1]))
    candidates=[dict(model="lag_equation",terms=[[1],[1,1]],intercept=False)]
    opts=dict(period=1,horizon=6,origins=[14],candidates=candidates)
    row=f.rolling_search(y,**opts)["trials"][-1]
    assert row["forecast"]==pytest.approx(y[14:20])
    assert row["coefficients"]==pytest.approx([3.45,-3.45])
    assert row["lower"]==[None]*6
    assert f.rolling_search(y[:14]+[30]*10,**opts)["trials"][-1]["forecast"]==row["forecast"]
    assert f.rolling_search([1]*24,**opts)["trials"][-1]["status"]=="fit_failed"
    assert f.rolling_search(y,**dict(opts,origins=[3]))["trials"][-1]["status"]=="insufficient_history"
    for invalid in [[[0]],[[1,2],[2,1]],[[True]],[],[[1]*4]]:
        with pytest.raises(ValueError):
            f.rolling_search(y,**dict(opts,candidates=[dict(candidates[0],terms=invalid)]))


def test_saturating_interval_sandwich():
    import itertools
    from fractions import Fraction
    p=proofs.guide()["examples"]["feedback_band"]
    out=proofs.check(p)
    assert out["status"]=="proved"
    lo,hi=np.array([[float(Fraction(v)) for v in r] for r in out["enclosure"]])
    for retention,weight,supply in itertools.product([.5,.55,2/3],[3,3.5,4],[10,11,12]):
        r=d.saturating_feedback([[0,0],[retention,0]],[1,0],[0,weight],supply)
        fixed=np.array(r["states"][1]["state"])
        assert (fixed>=lo-1e-12).all() and (fixed<=hi+1e-12).all()
    assert proofs.check(dict(p,branch="zero"))["status"]=="counterexample"
    lower=upper=dict(matrix=[["1/4"]],injection=[1],weights=["3/4"],capacity=1)
    q=dict(p,branch="zero",lower=lower,upper=upper)
    assert proofs.check(q)["status"]=="inconclusive"
    lower=upper=dict(lower,weights=["1/2"])
    assert proofs.check(dict(q,lower=lower,upper=upper))["ok"]
    assert proofs.check(dict(q,upper=dict(upper,matrix=[[1]])))["status"]=="invalid"
    assert proofs.check(dict(q,upper=dict(q["upper"],matrix=[[1]])))["status"]=="inconclusive"
    assert proofs.check(dict(q,branch="nonzero"))["status"]=="counterexample"
    for bad in [None,[],{},dict(q["upper"],capacity=-1),dict(q["upper"],injection=["-1/2"])]:
        assert proofs.check(dict(p,upper=bad))["status"]=="invalid"

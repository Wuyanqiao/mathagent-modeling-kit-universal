from fractions import Fraction
import pytest
from mathagent_kit import proofs


def cert(**kw):
    x=proofs.guide()["examples"]["polynomial_optimum"]
    return proofs.check(dict(x,**kw))


def test_global_despite_nonconvex_domain_and_nonlinear_equality():
    # The cost is unbounded below off the constraint. The Lagrangian
    # remainder still has a global nonnegative quadratic form.
    assert cert(objective="x**2+y*x",nonnegative=[],weights=[],zero=["y"],multiples=["x"],x=[0,0],value=0)["ok"]
    assert cert(objective="x**2+y**2",nonnegative=["x**2-1"],weights=[1],x=[-1,0],value=1)["ok"]
    assert cert()["ok"]
    assert not cert(weights=[3])["ok"]
    assert cert(value=7)["status"]=="counterexample"
    assert cert(x=[0,0],value=0)["status"]=="counterexample"


@pytest.mark.parametrize("bad",[dict(weights=[-1]),dict(terms=[dict(square="x",factors=[2])]),
    dict(multiples=["x"]),dict(terms=[dict(square="x",weight=-2)]),dict(directions=[["x"]]),dict(gap="0")])
def test_invalid_global_inputs(bad):
    assert cert(**bad)["status"]=="invalid"


def test_bound_factors_and_strict_improvement_segment():
    p=dict(variables=["x"],sense="max",objective="x**2",value=9,x=[3],
           nonnegative=["x+3","3-x"],weights=[0,0],terms=[dict(square="1",factors=[0,1])])
    assert cert(**p)["ok"]
    assert cert(**dict(p,terms=[dict(square="1",factors=[0,0])]))["status"]=="inconclusive"
    p.update(x=[0],value=0,nonnegative=["x","1-4*x"],objective="x**3-100*x**4")
    r=cert(**p)
    assert r["status"]=="counterexample"
    assert r["witness"]["improvement"]=={"3":"1","4":"-100"}
    assert Fraction(r["witness"]["step"])==Fraction(1,200)


def test_nonconvex_stationarity_and_tangent_feasibility():
    p=dict(nonnegative=[],weights=[],zero=["x-y"],x=[0,0],value=0,objective="-x**2-y**2")
    assert cert(**p)["status"]=="inconclusive"
    assert cert(**p,directions=[[1,1]])["status"]=="counterexample"
    assert cert(**dict(p,zero=["x-y","x**2+y**2"]),directions=[[1,1]])["status"]=="inconclusive"


def test_infeasible_perturbation_cannot_refute_the_minimum():
    assert cert(x=[0,0],objective="x+y",value=0,nonnegative=["x","y"],weights=[0,0])["status"]=="inconclusive"
    assert cert(x=[0,0],objective="x+y",value=0,nonnegative=["x","y"],weights=[1,1])["ok"]


def test_dual_source_validators_are_conservative():
    from mathagent_kit import material_validators as mv
    q=dict(certificate=proofs.guide()["examples"]["polynomial_optimum"],start=[1,1],objective=8,digits=None)
    assert mv.polynomial_bound(q)==(True,True,1)
    assert mv.polynomial_bound(dict(q,objective=9))==(True,False,1)
    with pytest.raises(ValueError):
        mv.polynomial_bound(dict(q,start=[2,2]))
    r=dict(matrix=[[2,1,0],[1,2,0],[0,0,1]],sense="min",value=1,digits=3)
    assert mv.rayleigh(r)==(True,True,1)
    assert mv.rayleigh(dict(r,sense="max",value=3))==(True,True,1)
    assert mv.rayleigh(dict(r,value=2))==(False,False,1)
    with pytest.raises(ValueError):
        mv.rayleigh(dict(r,matrix=[[0,1],[0,0]]))

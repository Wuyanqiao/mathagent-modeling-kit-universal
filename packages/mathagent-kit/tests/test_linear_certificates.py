import itertools
from fractions import Fraction as Q
import random
import pytest

from mathagent_kit import domain_checks, laboratory as lab, proofs, material_validators as mv


@pytest.mark.parametrize("ab,verdict",[
    (([[1,-1]],[1],[0,1]),"unbounded"),
    (([[1,-1],[-1,1]],[0,-1],[1,-2]),"infeasible"),
    (([[1,1]],[1],[1,1]),"optimal"),
])
def test_conditions_and_bad_rays(ab,verdict):
    run=lab.function("linear_proofs.recover")
    r=run(*ab)
    assert r["status"]==verdict and proofs.check(r["certificate"])["ok"]
    if verdict=="unbounded":
        for bad in (dict(x=[3,0]),dict(direction=[0,0]),dict(direction=[1,0]),dict(direction=[-1,1])):
            assert not proofs.check(dict(r["certificate"],**bad))["ok"]
    if verdict=="optimal":
        assert not r["unique_proved"]


def test_independent_rational_recovery_and_finite_rounding():
    p=dict(A=[["17/3",1],[1,4]],b=[11,9],c=[1,1],max_denominator=2)
    r=lab.run(dict(kind="lp_certificate",inputs=p))["computed"]
    # 17 x + 3 y = 33 and x + 4 y = 9. Elimination gives 65 y = 120.
    assert r["certificate"]["x"]==["21/13","24/13"]
    assert r["certificate"]["y"]==["9/65","14/65"]
    assert r["unique_proved"] and r["value"]=="45/13"
    assert proofs.check(r["certificate"])["status"]=="proved"
    claim=dict(value="45/13",status="optimal")
    assert domain_checks.check(dict(kind="lp_certificate",inputs=p,claim=claim))["verified"]
    claim["value"]=3.46
    assert not domain_checks.check(dict(kind="lp_certificate",inputs=p,claim=claim))["verified"]


def test_no_false_exact_for_small_violations():
    p=dict(A=[[1],[-1]],b=[1,"-1000000000001/1000000000000"],c=[1])
    r=lab.function("linear_proofs.recover")(**p)
    assert r["status"] in {"inconclusive","infeasible"}
    assert not proofs.check(dict(kind="proof_certificate",method="lp_optimality",**p,x=[1],y=[1,0]))["ok"]
    with pytest.raises(ValueError):
        lab.function("linear_proofs.recover")([[.1]],[1],[1])


def test_against_exact_2d_vertices():
    rng=random.Random(13)
    for _ in range(35):
        rows=[(1,0,7),(0,1,8),(-1,0,0),(0,-1,0)]
        rows.extend((rng.randint(-3,5),rng.randint(-4,6),rng.randint(0,18)) for i in range(6))
        c,d=rng.randint(-4,7),rng.randint(-3,6)
        vals=[]
        for (a,b,l),(u,v,h) in itertools.combinations(rows,2):
            det=a*v-u*b
            if not det:
                continue
            x,y=Q(l*v-h*b,det),Q(a*h-l*u,det)
            if all(r*x+s*y<=w for r,s,w in rows):
                vals.append(c*x+d*y)
        r=lab.function("linear_proofs.recover")([[i,j] for i,j,w in rows],[w for i,j,w in rows],[c,d])
        assert Q(r["value"])==max(vals) and proofs.check(r["certificate"])["ok"]


def test_conflicting_numeric_statement_stays_unverified():
    spec=dict(A=[[7,0],[0,2]],b=[1,5],c=[1,1],sense="max",digits=2,objective="2.64")
    assert mv.linear_optimum(spec)==(True,True,1)
    assert mv.linear_optimum(dict(spec,objective="2.65"))==(True,False,1)
    assert mv.linear_optimum(dict(spec,objective="2.64",digits=None))==(True,False,1)

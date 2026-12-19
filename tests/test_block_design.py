import itertools
import random

import pytest
from mathagent_kit import laboratory as lab, proofs, material_validators as mv

design = lab.function("block_design.design")
audit = lab.function("block_design.audit")


def one(n,t):
    return {"A":dict(members=[f"r{i}" for i in range(n)],take=t)}


def test_same_load_and_same_totals_different_concentration():
    g=one(6,3)
    first=["012","034","135","245"]
    second=["012","013","245","345"]
    def check(pattern):
        return audit(g,[[f"r{x}" for x in panel] for panel in pattern])
    a,b=check(first),check(second)
    assert a["load_only_shared_sum"]==b["load_only_shared_sum"]==6
    assert a["constant_pair_assignments"]==b["constant_pair_assignments"]==12
    assert a["pair_collisions"]==0 and b["pair_collisions"]==2
    assert a["pair_bound_attained"] and not b["pair_bound_attained"]
    with pytest.raises(ValueError):
        check(["012","201"])


@pytest.mark.parametrize("method",["cyclic","direct"])
def test_small_steiner(method):
    g=one(7,3)
    design7=design(g,7,strategy=method)
    assert design7["audit"]==audit(g,design7["blocks"])
    assert design7["audit"]["pair_strata"][0]["histogram"]=={"1":21}
    assert not design7["audit"]["blocks_sharing_two_or_more"]


def test_matching_and_no_witness():
    g=one(6,2)
    g["B"]=dict(members=list("abcdef"),take=2)
    r=design(g,45,strategy="matching")
    a=audit(g,r["blocks"])
    assert a["repeated_triples"]==0 and a["pair_bound_attained"]
    assert a["pair_strata"][1]["histogram"]=={"5":36}
    assert design(g,60,strategy="matching")["status"]=="no_witness"
    assert design(g,300)["status"]=="too_few_distinct_blocks"


def test_orbit_trimming_and_count_images():
    g=one(16,4)
    d=design(g,29,strategy="cyclic",seconds=3)
    assert d["audit"]["balanced_loads"]
    assert not d["audit"]["repeated_triples"]


def test_lattice_separate_from_relaxation():
    p=proofs.guide()["examples"]["lattice_optimum"]
    assert proofs.check(p)["integer_products"]
    assert proofs.check(dict(p,method="polynomial_optimum"))["status"]=="counterexample"
    assert not proofs.check(dict(p,x=["1/2",0],value="-3/4"))["ok"]
    assert proofs.check(dict(p,x=[2,0],value=6))["status"]=="counterexample"
    assert proofs.check(dict(p,directions=[["-1/2",0]]))["status"]=="invalid"
    r=dict(quadratic=[3,2],linear=[-3,-2],A=[[1,1]],b=[1],x=[1,0],box=[[0,3],[0,3]],objective=0,ties=3)
    assert mv.lattice_box(r)==(True,True,3)
    assert not mv.lattice_box(dict(r,ties=4))[1]


def test_lattice_random_never_certifies_a_false_lower_bound():
    rng=random.Random(317)
    points=list(itertools.product(range(-4,5),repeat=2))
    proved=0
    for _ in range(500):
        a,b,c,d,e=[rng.randint(-4,8) for _ in range(5)]
        def f(q):
            s,t=q
            return a*s*s+b*s*t+c*t*t+d*s+e*t
        x=min(points,key=f)
        for z in [x,(1,1)]:
            p=dict(kind="proof_certificate",method="lattice_optimum",variables=["s","t"],sense="min",
                   objective=f"{a}*s**2+{b}*s*t+{c}*t**2+{d}*s+{e}*t",x=list(z),value=f(z))
            verdict=proofs.check(p)
            assert verdict["status"]!="invalid"
            if verdict["ok"]:
                proved+=1
                assert f(z)==f(x)
    assert proved>20

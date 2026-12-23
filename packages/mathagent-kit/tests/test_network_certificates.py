"""Small exhaustive oracles for integer convex networks and critical path risk."""
import itertools
import random

import pytest

from mathagent_kit import laboratory as lab, material_validators as mv

cf=lab._load("convex_flow")
pm=lab._load("project_network")


def brute(supply,arcs):
    best=None
    options=[]
    for e in arcs:
        lo=e["minimum"]
        options.append([i for i in range(e["capacity"]+1)
                        if i>=lo or (not e["required"] and i==0)])
    for act in itertools.product(*options):
        cost=0
        b=supply.copy()
        for x,e in zip(act,arcs):
            b[e["tail"]]-=x
            b[e["head"]]+=x
            if x:
                cost+=e["setup"]+sum(e["first"]+j*e["step"] for j in range(x))
        if not any(b.values()) and (best is None or cost<best):
            best=cost
    return best


@pytest.mark.parametrize("seed",range(12))
def test_optional_arcs_cycles_negative_setup_and_lower_bounds(seed):
    rng=random.Random(seed+6325)
    for _ in range(6):
        arcs=[]
        for i,(u,v) in enumerate(("ab","ab","ac","ba","bc","ca")):
            n=rng.randint(0,3)
            lo=rng.randint(0,n)
            arcs.append(dict(id=str(i),tail=u,head=v,capacity=n,minimum=lo,
                             required=bool(lo and rng.random()<.25),step=rng.randint(0,3),
                             first=rng.randint(-5,6),setup=rng.choice([0,0,-2,4])))
        q=rng.randint(0,5)
        b={"a":q,"b":0,"c":-q}
        r=cf.minimize(b,arcs)
        assert r["optimum"]==brute(b,arcs)
        assert cf.check(b,arcs[::-1],r["choices"],r["certificates"])["certified"]


def test_reject_partial_and_wrong_proofs():
    p=lab.examples()["convex_flow"]
    r=cf.minimize(**p)
    assert r["optimum"]==13
    spec=dict(**p,plan=r["flow"],scale=10,optimum="1.3",digits=1)
    assert mv.marginal_flow(spec)==(True,True,1)
    assert mv.marginal_flow(dict(spec,optimum=1))==(True,False,1)
    cert=r["certificates"]
    with pytest.raises(ValueError):
        cf.check(**p,choices=r["choices"],certificates={"b1":cert["b1"]})
    with pytest.raises(ValueError):
        cf.check(**p,choices=r["choices"],certificates=dict(cert,b0=dict(cut=["b"])))
    cert["b1"]["price"]=dict(a=99,b=0)
    with pytest.raises(ValueError):
        cf.check(**p,choices=r["choices"],certificates=cert)
    p["arcs"][0]["step"]=-1
    with pytest.raises(ValueError):
        cf.minimize(**p)


def test_exact_float_zero_milestones_and_deadline():
    t={"p":{"duration":"3/10"},"q":{"duration":.1},"r":{"duration":.2,"after":["q"]},
       "m":{"duration":0,"after":["p","r"]}}
    r=pm.schedule(t,"hour",deadline="1/4")
    assert r["duration"]=="3/10" and r["critical_path_count"]==2
    assert r["mandatory"]==["m"] and r["deadline_slack"]=="-1/20"
    t["p"]["after"]=["m"]
    with pytest.raises(ValueError):
        pm.schedule(t,"hour")


def test_path_counts_do_not_require_enumeration():
    n=62
    t={}
    prev=[]
    for i in range(n):
        cur=[str(2*i),str(2*i+1)]
        for k in cur:
            t[k]=dict(after=prev,duration=1)
        prev=cur
    r=pm.schedule(t,"second")
    assert r["critical_path_count"]==2**n and r["duration"]==n
    assert r["activities"]["3"]["critical_paths"]==2**(n-1)
    p=lab.examples()["activity_schedule"]
    p.pop("deadline")
    assert mv.precedence(dict(p,duration=3))==(True,True,1)
    assert mv.precedence(dict(p,duration=4))==(False,False,1)


def test_path_switch_under_same_shocks():
    p=lab.examples()["path_switch"]
    for c,x in zip(p["cases"],["1/4","3/4"]):
        c["probability"]=x
    r=pm.scenarios(**p)
    assert r["false_assurance"]==.25 and r["expected_delay_vs_fixed"]==.5
    assert r["criticality_including_ties"]=={"a":.75,"b":.25}
    p["cases"][0]["probability"]=0
    with pytest.raises(ValueError):
        pm.scenarios(**p)


@pytest.mark.parametrize("seed",range(15))
def test_crash_oracle_every_legal_compression(seed):
    rng=random.Random(8+seed)
    t={}
    c={}
    choices=[]
    for k in "abcde":
        d=rng.randint(0,4)
        m=rng.randint(0,d)
        t[k]=dict(after=[v for v in t if rng.random()<.45],duration=d)
        c[k]=dict(unit_cost=rng.randint(0,7),minimum=m)
        choices.append(range(m,d+1))
    deadline=rng.randrange(12)
    costs=[]
    for option in itertools.product(*choices):
        end={}
        for v,d in zip(t,option):
            end[v]=d+max([end[u] for u in t[v]["after"]]+[0])
        if max(end.values())<=deadline:
            costs.append(sum((t[k]["duration"]-x)*c[k]["unit_cost"] for k,x in zip(t,option)))
    r=pm.crash(t,"s",deadline,c,"points")
    assert r["feasible"]==bool(costs)
    if costs:
        assert r["optimal"] and r["lower_bound"]==r["cost"]==min(costs)
        assert pm.check_crash(t,"s",deadline,c,"points",**r["certificate"])==r
    else:
        assert r["fastest"]["duration"]>deadline


def test_reject_broken_flow_on_branch():
    p=lab.examples()["crash_cost"]
    r=pm.crash(**p)
    r["certificate"]["path_flow"]["b"][""]+=1
    with pytest.raises(ValueError,match="conserve"):
        pm.check_crash(**p,**r["certificate"])

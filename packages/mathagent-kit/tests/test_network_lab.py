import itertools
import json
import math
import random

import pytest

from mathagent_kit import laboratory as lab, domain_checks

net = lab._load("network_lab")


def test_undirected_pairs_directed_costs_and_isolates():
    edges = [("a","b",1),("a","c",3),("c","b",2)]
    r = net.paths(list("abcd"),edges,origin="c",target="d")
    assert r["route"] is None and r["denominator"] == 6
    assert r["reachable"] == 3 and r["total"] == 6 and r["mean_local_clustering"] == .75
    r = net.paths(list("abcd"),edges,directed=True,origin="b",target="a")
    assert r["route"] is None and r["denominator"] == 12
    r = net.paths(list("abc"),edges[:-1]+[("b","c",-2)],directed=True,origin="a",target="c")
    assert r["route"]["distance"] == -1
    with pytest.raises(ValueError,match="Negative cycle"):
        net.paths(list("abc"),[("a","b",-1),("b","a",0)],directed=True)
    for e in [[("a","a",1)],[("b","a",0)],[("a","z",4)],[("a","d",float("nan"))]]:
        with pytest.raises(ValueError):
            net.paths(list("abcd"),edges+e)


def enumerate_forest(nodes, edges):
    costs=[]
    for sel in itertools.combinations(edges,len(nodes)-1):
        have={nodes[0]}
        for _ in nodes:
            for a,b,_ in sel:
                if a in have or b in have:
                    have.update((a,b))
        if have==set(nodes):
            costs.append(sum(w for a,b,w in sel))
    return sorted(costs)


def test_forest_ties_and_against_enumeration():
    nodes=list("abcde")
    assert not net.forest(nodes,[("b","c",1)])["connected"]
    rng=random.Random(4)
    for _ in range(35):
        edges=[(a,b,rng.randint(-3,4)) for a,b in itertools.combinations(nodes,2)]
        costs=enumerate_forest(nodes,edges)
        r=net.forest(nodes,edges)
        assert r["connected"] and r["total"]==costs[0]
        assert r["unique_to_tolerance"]==(costs[0]<costs[1])
        assert r["min_exchange_gap"]==costs[1]-costs[0]


def brute_flow(edges):
    result={}
    for x in itertools.product(*(range(c+1) for a,b,c,w in edges)):
        net_flow=dict.fromkeys("abcd",0)
        price=0
        for v,(a,b,_,w) in zip(x,edges):
            net_flow[a]+=v
            net_flow[b]-=v
            price+=v*w
        value=net_flow["a"]
        if net_flow["b"]==net_flow["c"]==0 and value>=0:
            result[value]=min(result.get(value,math.inf),price)
    return result


def test_min_cost_max_and_requested_against_integer_enumeration():
    rng=random.Random(3)
    nodes=list("abcd")
    for _ in range(45):
        pairs=rng.sample(list(itertools.permutations(nodes,2)),7)
        edges=[(a,b,rng.randint(0,2),rng.randint(-2,6)) for a,b in pairs]
        oracle=brute_flow(edges)
        for amount in [None,0,1,max(oracle)+1]:
            r=net.flow(nodes,edges,source="a",sink="d",amount=amount)
            assert r["maximum"]==max(oracle)==r["cut_capacity"]
            assert r["cost"]==oracle.get(r["amount"])
            if r["feasible"]:
                assert r["optimality"]["min_cost_at_value"]


def test_residual_negative_cycle_away_from_endpoints():
    nodes=list("abcd")
    edges=[("a","d",2,1),("b","c",2,-3),("c","b",1,1)]
    r=net.check_flow(nodes,edges,"a","d",[2,0,0])
    assert r["maximum"] and not r["min_cost_at_value"]
    for v in ([3,1,1],[1,1,0],[.0,1,1],[True,0,0]):
        with pytest.raises(ValueError):
            net.check_flow(nodes,edges,"a","d",v)


def test_modularity_must_use_strengths():
    nodes=list("abcdefg")
    edges=[(a,b,2) for triad in ("abc","def") for a,b in itertools.combinations(triad,2)]
    r=net.communities(nodes,edges)
    assert r["best"]["modularity"]==.5
    assert r["best"]["partition"]==[list("abc"),list("def"),["g"]]
    with pytest.raises(ValueError):
        net.communities(nodes,[("a","c",0)])


def test_random_shocks_reach_and_cascade_denominators():
    nodes=list("abcdef")
    edges=[("a",b,1) for b in nodes[1:]]
    p=dict(counts=[0,1,2,6],trials=500,seed=537)
    r=net.resilience(nodes,edges,**p)
    assert net.resilience(nodes[::-1],edges[::-1],**p)==r
    row=r["curves"][1]
    assert row["targeted"]["reachable"]==0
    assert row["targeted"]["mean_reachable"] is None
    expected=5/6*(4+6*.5)/15
    assert row["random"]["efficiency"]["mean"]==pytest.approx(expected,abs=.025)
    assert r["curves"][-1]["targeted"]["giant"]==0
    # A cycle of 4 has load .5 on each vertex. Removing a creates a path
    # and doubles c's load, breaking both remaining pairs at modest reserve.
    cycle=[(a,b,1) for a,b in zip("abcd","bcda")]
    p.update(counts=[1],trials=6,margin=.1)
    s=net.resilience(list("abcd"),cycle,**p)
    shock=s["curves"][0]["targeted"]
    assert shock["secondary"]==1 and shock["waves"][0][0]["node"]=="c"
    assert shock["survivors"]==2 and not shock["reachable"]
    s=net.resilience(list("abcd"),cycle,reserve=.5,**p)
    assert not s["curves"][0]["targeted"]["secondary"]
    with pytest.raises(ValueError):
        net.resilience(nodes,[("a","b",0)],**p)


@pytest.mark.parametrize("kind",sorted(lab.DISCRETE_CLAIMS))
def test_replayed_discrete_claim(kind):
    p=dict(kind=kind,inputs=lab.examples()[kind])
    r=lab.run(p)["computed"]
    p["claim"]={k:r[k] for k in lab.DISCRETE_CLAIMS[kind]}
    frozen=json.loads(json.dumps(p,allow_nan=False))
    assert domain_checks.check(frozen)["verified"]
    frozen["claim"][next(iter(p["claim"]))]="not reported"
    assert not domain_checks.check(frozen)["verified"]

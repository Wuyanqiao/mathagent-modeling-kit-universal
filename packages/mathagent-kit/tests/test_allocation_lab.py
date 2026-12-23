import itertools as it
import random

import pytest

from mathagent_kit import laboratory as lab

a = lab._load("allocation")
f = lab._load("frontier")


def budget():
    return dict(sense="max",cost=dict(a=4,b=2,c=-1),unit="point",
                variables=[dict(id=k,lower=0,upper=1 if k=="a" else 5,unit="box",kind=kind,tolerance=1e-8)
                           for k,kind in zip("abc",("binary","integer","continuous"))],
                rows=[dict(id="capacity",lower=None,upper=9,coef=dict(a=4,b=3,c=1),unit="kg",tolerance=1e-8),
                      dict(id="balance",lower=.5,upper=.5,coef=dict(c=1),unit="box",tolerance=1e-8)])


def test_linear_two_sides_integer_bound_and_exact_claim():
    p=budget()
    r=a.linear(p)
    assert r["status"]=="solver_optimal" and r["feasible"]
    assert r["objective"]==5.5 and r["audit"]["objective_exact"]=="11/2"
    assert r["audit"]["matches"]
    check=a.audit_linear(p,dict(a=.9,b=3,c=.2),claimed=9)
    assert not check["matches"] and not check["feasible"]
    assert check["failed"]==["variable/a","constraint/capacity","constraint/balance"]
    assert check["checks"][-2]["violation"]==3.8
    p["rows"][0]["upper"]=-.01
    assert a.linear(p)["status"]=="solver_infeasible"
    with pytest.raises(ValueError):
        a.audit_linear(p,dict(a=0,b=0))
    p["variables"][0]["upper"]=2
    with pytest.raises(ValueError):
        a.linear(p)


def test_mip_vs_boxes():
    rng=random.Random(802)
    for _ in range(30):
        p=budget()
        p["sense"]=rng.choice(["max","min"])
        p["cost"]={k:rng.randint(-4,4) for k in "abc"}
        p["variables"][2]["kind"]="integer"
        row=p["rows"][1]
        row.update(lower=-2,upper=1,coef={k:rng.randint(-2,2) for k in "abc"})
        vals=[]
        for x,y,z in it.product(range(2),range(6),range(6)):
            if 4*x+3*y+z<=9 and -2<=sum(q*w for q,w in zip((x,y,z),row["coef"].values()))<=1:
                vals.append(sum(q*w for q,w in zip((x,y,z),p["cost"].values())))
        assert a.linear(p)["objective"]==(max if p["sense"]=="max" else min)(vals)


def test_shifts_exhaustive_and_counterexamples():
    rng=random.Random(93)
    ids=list("xyz")
    for i in range(24):
        staff=[dict(id=k,min_work=0,max_work=6,rest=rng.randint(0,5),max_shifts=2) for k in ids]
        jobs=[dict(id=f"{j}",start=21+3*j,end=23+3*j,need=1,
                   cost={w:rng.randint(-3,6) for w in ids if rng.random()>.22}) for j in range(5)]
        best=None
        for roster in it.product(*(list(j["cost"]) for j in jobs)):
            viable=True
            for worker in staff:
                idx=[j for j,k in enumerate(roster) if k==worker["id"]]
                if len(idx)>2 or len(idx)==2 and (idx[1]-idx[0])*3-2<worker["rest"]:
                    viable=False
            if viable:
                cost=sum(j["cost"][v] for j,v in zip(jobs,roster))
                best=cost if best is None else min(cost,best)
        sol=a.staff_shifts(staff,jobs)
        assert (sol["feasible"],sol["objective"])==(best is not None,best)
    for j in jobs:
        j.update(need=2,cost=dict(x=0,y=1,z=2))
    assert not a.check_shifts(staff,jobs,{j["id"]:["x","x"] for j in jobs})["feasible"]
    assert not a.staff_shifts(staff,jobs)["feasible"]


def trip_cost(ids,vehicle,jobs,travel,price):
    if not ids:
        return 0
    if sum(jobs[j-1]["demand"] for j in ids)>vehicle["capacity"]:
        return None
    t=vehicle["start"]
    for i,j in zip((0,)+ids,ids):
        r=jobs[j-1]
        t=max(r["open"],t+travel[i][j])
        if t>r["close"] or vehicle["id"] not in r["eligible"]:
            return None
        t+=r["service"]
    if t+travel[ids[-1]][0]>vehicle["end"]:
        return None
    return vehicle["fixed_cost"]+sum(price[i][j] for i,j in zip((0,)+ids,ids+(0,)))


def test_vrptw_asymmetric_costs_windows_and_zero_legs():
    rng=random.Random(8741)
    outcomes=set()
    for _ in range(28):
        vehicles=[dict(id=k,start=j,end=17-j,capacity=4,fixed_cost=5+2*j) for j,k in enumerate("pq")]
        customers=[dict(id=str(i),open=rng.randint(0,7),close=rng.randint(7,16),demand=rng.randint(0,2),
                        service=rng.randint(0,2),eligible=rng.choice([["p","q"],["p"],["p","q"]]))
                   for i in range(1,6)]
        def matrix():
            return [[0 if i==j else rng.randint(0,6) for j in range(6)] for i in range(6)]
        travel,price=matrix(),matrix()
        values=[]
        for perm in it.permutations(range(1,6)):
            for k in range(6):
                terms=[trip_cost(ids,v,customers,travel,price) for ids,v in zip((perm[:k],perm[k:]),vehicles)]
                if None not in terms:
                    values.append(sum(terms))
        sol=a.vrptw(customers,vehicles,travel,price)
        outcomes.add(sol["status"])
        assert sol["objective"]==min(values,default=None)
        if values:
            assert sol["audit"]["cost"]==sol["bound"] and sol["audit"]["feasible"]
    assert outcomes=={"infeasible","optimal"}


def test_service_on_boundary_and_last_return():
    v=[dict(id="t",start=0,end=8,capacity=1,fixed_cost=7)]
    c=[dict(id="a",open=4,close=4,demand=1,service=3)]
    matrix=[[0,1],[1,0]]
    r=a.vrptw(c,v,matrix,matrix)
    assert r["audit"]["vehicles"]["t"]["stops"][0]["wait"]==3
    assert r["audit"]["cost"]==9
    v[0]["end"]=7
    check=a.check_routes(c,v,matrix,matrix,{"t":["a"]})
    assert check["violations"]==[["return","t",1]]
    assert not a.vrptw(c,v,matrix,matrix)["feasible"]
    check=a.check_routes(c,v,matrix,matrix,{"t":["a","a"]})
    assert {r[0] for r in check["violations"]}=={"return","visits","capacity","window"}


@pytest.mark.parametrize("senses",[["max","max"],["min","min"],["max","min"],["min","max"]])
def test_pareto_mixed_ties_and_exhaustive_integer_area(senses):
    rng=random.Random(551)
    signs=[1 if d=="min" else -1 for d in senses]
    for _ in range(12):
        pts=[[rng.randint(0,6) for _ in range(2)] for i in range(13)]
        pts+=pts[:3]
        original=[[x*p,y*q] for x,y in pts for p,q in [signs]]
        res=f.pareto(original,senses=senses,reference=[7*x for x in signs])
        area=sum(any(x<=i and y<=j for x,y in pts) for i,j in it.product(range(7),repeat=2))
        ids=[k for k,(x,y) in enumerate(pts) if not any(a<=x and b<=y and (a<x or b<y) for a,b in pts)]
        assert area==res["hypervolume"] and ids==sorted(res["indices"])


def test_epsilon_all_points_baseline_and_limits():
    rng=random.Random(26)
    for _ in range(24):
        senses=[rng.choice(["min","max"]) for _ in range(2)]
        p=dict(senses=senses,bounds=[(0,2)]*4,objectives=[[rng.randint(-3,3) for j in range(4)] for i in range(2)],
               constraints=[dict(lower=2,upper=6,coef=[1,3,1,2])],reference=[30 if s=="min" else -30 for s in senses])
        expected=f.enumerate_program(**p)
        actual=f.epsilon_program(**p)
        assert actual["complete"] and actual["hypervolume_exact"]==expected["hypervolume_exact"]
        assert [r["objectives"] for r in actual["front"]]==[r["objectives"] for r in expected["front"]]
    assert not f.epsilon_program(**p,max_points=1)["complete"]
    with pytest.raises(ValueError,match="needs"):
        f.enumerate_program(**p,max_cases=80)
    p["constraints"][0].update(lower=50,upper=None)
    assert f.epsilon_program(**p)["front"]==[]


def test_real_nsga2_counts_coverage_and_invalid_inputs():
    p=dict(senses=["max","min"],reference=[-1,7],integral=[0,1],inequalities=1,
           bounds=[(0,3),(0,3)],population=24,generations=12,seed=4)
    def design(x):
        return [x[0]*2+x[1],sum(x)],[x[0]+2*x[1]-4]
    r=f.nsga2(design,**p)
    assert not r["complete"]
    comparison=f.compare_program(p["bounds"],[[2,1],[1,1]],[dict(coef=[1,2],lower=None,upper=4)],
                                 senses=p["senses"],reference=p["reference"],seeds=list(range(8)),
                                 population=24,generations=12)
    assert comparison["exact"]["hypervolume"]==37
    assert comparison["runs"][4]["front"]==r["front"]
    assert [j["seed"] for j in comparison["runs"]]==list(range(8))
    for result in comparison["runs"]:
        assert result["evaluations"]==288
        assert (result["hypervolume"]==37)==(not result["missed"])
        assert result["hv_gap"]==37-result["hypervolume"]
        assert result["coverage"]==1-len(result["missed"])/4
        for v in result["dominated"]:
            assert any(q[0]>=v[0] and q[1]<=v[1] and q!=v for q in [[0,0],[2,1],[4,2],[6,3]])
    assert any(not j["missed"] and j["hypervolume"]==37 for j in comparison["runs"])
    # With four evaluations we know the search cannot cover e.g. five extreme points.
    short=f.compare_program([(0,5)],[[1],[1]],[],senses=p["senses"],reference=p["reference"],
                            seeds=[0,1],population=4,generations=1)
    assert all(len(j["missed"])>=2 and j["hv_gap"]>0 for j in short["runs"])
    assert r["history"]==f.nsga2(design,**p)["history"]
    hv=[v["hypervolume"] for v in r["history"]]
    assert len(hv)==12 and hv==sorted(hv)
    assert not f.nsga2(lambda x:([3,4],[1]),**p)["front"]
    with pytest.raises(ValueError):
        f.nsga2(lambda x:([x[0],float("nan")],[0]),**p)
    with pytest.raises(ValueError):
        f.pareto([[2,4]],senses=p["senses"],reference=[4,4])


def test_speed_two_clocks_continuous_distance_and_sandwich():
    c=[dict(id="a",open=0,close=2,service=0,demand=1)]
    v=[dict(id="p",start=0,end=3,capacity=2)]
    pts=[[0,0],[1,1]]
    r=a.euclidean_routes(c,v,pts,scale=1000000)
    assert r["feasible"] and r["vehicles"]==1 and r["rounded"]==2.83
    low,high=r["distance_ticks"]
    assert low<2**1.5*10**6<high
    # Real route feasible, but the upper coarse time grid needs four ticks.
    coarse=a.euclidean_routes(c,v,pts,scale=1)
    assert coarse["runs"]["lower"]["feasible"] and coarse["feasible"] is None
    assert not coarse["runs"]["upper"]["feasible"] and not coarse["plan"]
    assert a.euclidean_routes(c,v,pts,speed=.5)["feasible"] is False
    assert a.euclidean_routes(c,v,[[0,0],[1.2,1.6]],speed=2)["distance_ticks"]==[40000,40000]


def test_symmetric_vehicles_not_equivalent_if_eligibility_differs():
    p=[dict(id=k,start=0,end=2,capacity=1,fixed_cost=1) for k in "xy"]
    c=[dict(id=k,open=0,close=2,demand=1,service=0,eligible=[v]) for k,v in zip("ab","yx")]
    m=[[0,0,0],[0,0,0],[0,0,0]]
    assert a.vrptw(c,p,m,m)["routes"]=={"x":["b"],"y":["a"]}

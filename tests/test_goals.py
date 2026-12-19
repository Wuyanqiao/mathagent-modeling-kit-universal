"""Structural controls for soft goals and claims of frontier completeness."""
from fractions import Fraction as F
import itertools as it
import random

import numpy as np
import pytest

from mathagent_kit import laboratory as lab, proofs

opt=lab._load("opt_multiobj")
prior=lab.function("linear_proofs.priorities")
weights=lab.function("frontier.preference_intervals")


def goal(name,row,target,under=1,over=0,level=1,scale=1):
    return dict(id=name,coefficients=row,target=target,under=under,over=over,priority=level,
                unit="g",scale=scale)


def test_nonnegative_ties_scale_and_unbounded_optimal_face():
    g=[goal("a",[2,1],9),goal("b",[1,1],2,0,1,2)]
    r=prior(["i","j"],[None,None],[],g,integer=False)
    assert r["losses"]==["0","5/2"] and r["unique"] and r["solution"]==["9/2","0"]
    assert all(proofs.check(s["certificate"])["ok"] for s in r["stages"])
    h=prior(["i","j"],[None,None],[],g[:1],integer=False)
    assert h["coordinate_bounds"]==[["0","unbounded"],["0","unbounded"]]
    assert all(proofs.check(s["certificate"])["ok"] for s in it.chain(*h["ranges"]))


@pytest.mark.parametrize("integer",[False,True])
def test_no_bigm_on_subsequent_priorities(integer):
    goals=[goal("base",[1],1),goal("other",[10000000],0,0,1,2)]
    r=prior(["i"],[5],[],goals,integer=integer)
    assert r["status"]=="optimal" and r["solution"]==["1"] and r["losses"]==["0","10000000"]
    r=prior(["x"],[0],[dict(id="a",unit="kg",relation=">=",coefficients=[1],limit=1)],
            goals,integer=integer)
    assert r["status"]=="infeasible" and r["solution"] is None


def test_random_integer_goals_against_exhaustive_lexicographic_loss():
    rng=random.Random(1)
    for _ in range(35):
        g=[goal(f"h{j}",[rng.randint(-2,4) for i in range(3)],rng.randint(-1,10),rng.randint(1,4),
               rng.randint(0,2),j//2+1,str(rng.randint(1,9))+"/3") for j in range(4)]
        def obj(h,x):
            d=sum(a*b for a,b in zip(x,h["coefficients"]))-h["target"]
            return max(d*h["over"],-d*h["under"])/F(h["scale"])
        costs={x:tuple(sum(obj(h,x) for h in g if h["priority"]==j) for j in (1,2))
                   for x in it.product(range(4),repeat=3) if sum(x)<=5}
        score=min(costs.values())
        winners=[x for x,v in costs.items() if v==score]
        r=prior(["a","b","c"],[3]*3,[dict(id="sum",unit="g",relation="<=",coefficients=[1]*3,limit=5)],
                g,integer=True)
        assert list(map(str,score))==r["losses"]
        assert r["coordinate_bounds"]==[[str(min(a)),str(max(a))] for a in zip(*winners)]
        assert r["unique"]==(len(winners)==1)


def test_envelope_with_unsupported_ties_and_zero_weight():
    p=[[2,2],[1,3],[3,1],[1,4],[2,2.125],[2,2]]
    r=weights(p,senses=["min"]*2,scales=[1,1],units=["min","d"])
    assert r["options"][3]["status"]=="zero_weight_only"
    assert r["options"][0]["interval"]==["1/2"]*2
    assert r["boundaries"][1]["indices"]==[0,1,2,5]
    q=weights(p[1:5],senses=["min"]*2,scales=[1,1],units=["h","d"])
    assert q["options"][-1]["status"]=="unsupported"
    rng=random.Random(71)
    for _ in range(120):
        pts=[(rng.randint(-5,5),rng.randint(-5,5)) for j in range(18)]
        x=weights(pts,senses=["max","min"],scales=[2,3],units=["m","s"])
        grid=[F(j["weight"]) for j in x["boundaries"]]
        for w in grid+[(a+b)/2 for a,b in zip(grid,grid[1:])]:
            v=[-(1-w)*a/2+w*b/3 for a,b in pts]
            ids=[i for i,y in enumerate(v) if y==min(v)]
            assert ids==[i for i,row in enumerate(x["options"]) if row["interval"] and
                       F(row["interval"][0])<=w<=F(row["interval"][1])]


def test_epsilon_errors_bounds_and_no_rounding():
    def trial(e):
        if e<.2:
            return {"f1":0,"f2":.1}
        if e<.5:
            raise ArithmeticError("bad subproblem")
        return {"f1":1.000000001,"f2":.4}
    r=opt.epsilon_constraint_2d(trial,0,1,n_points=5)
    assert not r["complete_front_proved"] and r["trials"][0]["exit"]=="epsilon_violated"
    assert not r["trials"][1]["ok"] and r["pareto_count"]==1 and r["total_feasible"]==3
    assert r["knee"]["knee_objectives"][0]==1.000000001


def test_shrinking_or_appending_dominated_alternatives_does_not_change_compromise():
    f=[[1,5],[3,2],[5,1]]
    r=opt.extract_knee_point(f)
    q=opt.extract_knee_point(np.array(f+[[1.e15,6]])*[1.e-18,10])
    assert q["knee_index"]==r["knee_index"]==1
    with pytest.raises(ValueError):
        opt.pareto_front_indices([[0,1],[np.nan,2]])
    with pytest.raises(ValueError):
        opt.solve_milp_knapsack_or_assign([1],[[1]],[2],binary=True,upper_bounds=[2])
    r=opt.solve_milp_knapsack_or_assign([1.00000001],[],[],sense="max")
    assert r["ok"] and r["objective"]==1.00000001 and r["integrality_error"]==0


def test_population_shape_and_error_propagation():
    r=opt.nsga2_lite(lambda x: np.c_[x[:,0],1-x[:,0]],[(0,1)],pop_size=5,generations=3,vectorized=True)
    assert r["history"][-1]["evaluations"]==20 and not r["complete_front_proved"]
    with pytest.raises(ValueError):
        opt.nsga2_lite(lambda x:[1,np.nan],[(0,1)],pop_size=6,generations=1)

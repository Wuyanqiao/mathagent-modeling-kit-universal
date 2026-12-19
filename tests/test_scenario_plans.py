from fractions import Fraction as Q
from itertools import product
import random
import pytest

from mathagent_kit import laboratory

a = laboratory._load("allocation")


def resource(name, upper=6, lower=0):
    return dict(id=name, kind="integer", lower=lower, upper=upper, unit="items", tolerance=0)


def row(name, coef, hi, lo=None):
    return dict(id=name, lower=lo, upper=hi, coef=coef, unit="hours", tolerance=0)


def plan():
    return dict(variables=[resource("A"),resource("B")], sense="max", cost={"A":2,"B":3},
                rows=[row("labor",{"A":1,"B":1},8)],unit="points")


def test_budgeted_rounds_against_extreme_points_and_limits():
    spec = dict(deviation={"A":2,"B":1},gamma=0.)
    for gamma in (0,.5,1,1.5,2):
        spec["gamma"] = gamma
        r = a.budgeted(plan(),{"labor":spec})
        extreme = [(u,v) for u,v in product((0,.5,1),repeat=2) if u+v<=gamma]
        brute = max(2*x+3*y for x,y in product(range(7),repeat=2)
                    if all((1+2*u)*x+(1+v)*y<=8 for u,v in extreme))
        assert r["accepted"] and r["original"]["objective"]==brute
        assert all(check["passed"] for check in r["worst_rows"])
    m = plan()
    m["variables"][0]["lower"] = -2
    with pytest.raises(ValueError):
        a.budgeted(m,{"labor":spec})
    with pytest.raises(ValueError):
        a.budgeted(plan(),{"labor":dict(spec,gamma=3)})


def test_joint_chance_finite_events_do_not_sum_individual_risks():
    # Same scenario can violate multiple limits. Different scenarios must
    # not each spend the entire risk budget.
    scen = [dict(id=str(i),probability="1/3",limits=[row("a",{"A":1},hi),row("b",{"B":1},hj)])
            for i,(hi,hj) in enumerate([(1,6),(6,1),(5,5)])]
    result = a.joint_chance(plan(),scen,max_probability="1/3")
    assert result["accepted"] and result["actual_probability"] == "1/3"
    assert result["original"]["objective"] == 17
    assert [v["M"] for v in result["big_m"]] == [5,0,0,5,1,1]
    with pytest.raises(ValueError):
        a.joint_chance(plan(),scen[:2],max_probability=.5)
    m = plan()
    m["variables"][1]["upper"] = None
    with pytest.raises(ValueError,match="finite box"):
        a.joint_chance(m,scen,max_probability=.5)


def test_chance_random_enumeration():
    gen = random.Random(302)
    for _ in range(15):
        scen = [dict(id=str(i),probability=str(Q(i+1,10)),
                     limits=[row(str(j),dict(A=gen.randint(-2,4),B=gen.randint(-2,4)),
                                 gen.randint(0,12)) for j in range(3)]) for i in range(4)]
        p = gen.randint(0,9)
        r = a.joint_chance(plan(),scen,max_probability=p/10)
        def admissible(x,y):
            return x+y<=8 and sum(i+1 for i,s in enumerate(scen)
                                  if any(m["coef"]["A"]*x + m["coef"]["B"]*y>m["upper"]
                                         for m in s["limits"])) <= p
        target = max(2*x+3*y for x,y in product(range(7),repeat=2) if admissible(x,y))
        assert r["accepted"] and r["original"]["objective"]==target


def test_recourse_prevents_perfect_foresight():
    m = dict(variables=[resource("stock",8)],cost={"stock":3},unit="points",sense="min",
             rows=[row("supply",{"stock":1},8)])
    def scenario(d):
        return dict(id=str(d),probability="1/2",variables=[resource("rush",8)],
                    rows=[row("short",{"stock":1,"rush":1},None,d)],cost={"rush":5})
    r = a.recourse(m,[scenario(1),scenario(7)])
    costs = [3*x+sum(5*max(0,d-x) for d in (1,7))/2 for x in range(9)]
    assert r["accepted"] and r["decision"]=={"stock":1}
    assert Q(r["expected"])==min(costs)>3*(1+7)/2
    assert [v["local"]["rush"] for v in r["conditional"]]==[0,6]
    with pytest.raises(ValueError):
        a.recourse(m,[dict(scenario(1),cost={"stock":0}),scenario(7)])


def test_tail_linearization_and_ties_allow_negative_losses():
    m = dict(variables=[resource("spare",8)],cost={"spare":.5},unit="points",sense="min",
             rows=[row("supply",{"spare":1},8)])
    def scenario(key,c,b):
        return dict(id=key,probability="1/4",loss={"spare":c},offset=b)
    scen = [scenario("x",-2,3),scenario("y",1,-9),scenario("w",1,-9),scenario("z",1,-14)]
    for mass in ("1/4","3/8","3/4"):
        r = a.tail_plan(m,scen,tail_mass=mass,risk_weight=1,loss_tolerance=1e-9)
        def target(x):
            values = [-2*x+3, x-9,x-9,x-14]*2
            n = int(8*Q(mass))
            return Q(x,2)+Q(sum(sorted(values,reverse=True)[:n]),n)
        assert r["accepted"] and r["solver"]["objective"]==pytest.approx(float(min(map(target,range(9)))))
        assert Q(r["cvar"])<0 and sum(Q(s["mass"]) for s in r["tail"])==Q(mass)
        assert Q(r["var"]) <= Q(r["cvar"])
    with pytest.raises(ValueError):
        a.tail_plan(m,scen,tail_mass=1.,risk_weight=1,loss_tolerance=0)

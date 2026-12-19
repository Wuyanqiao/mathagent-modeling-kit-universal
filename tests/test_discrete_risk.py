from fractions import Fraction as Q
import itertools
import math

import pytest
from mathagent_kit import laboratory as lab,material_validators as mv

tail=lab.function("discrete_risk.additive_tail")


@pytest.mark.parametrize("threshold",[-10,"-1/3",0,1,4,7,"71/10",9])
def test_exact_tail_matches_every_joint_path(threshold):
    rows=[[[-1,"1/3"],[2,"2/3"]],[[0,"1/4"],[3,"3/4"]],[["-1/3","1/5"],[2,"4/5"]]]
    paths=[(sum(Q(x) for x,_ in sample),math.prod(Q(p) for _,p in sample))
           for sample in itertools.product(*rows)]
    selected=[p for x,p in paths if x>=Q(threshold)]
    r=tail(rows,threshold,dependence="independent",unit="kg",rationale="hypothesis",include_law=True)
    assert Q(r["probability"])==sum(selected)
    assert r["event_paths"]==len(selected)
    assert Q(r["largest_path"])==max(selected,default=0)
    g=Q(r["guaranteed_value"])
    assert sum(p for x,p in paths if x>=g)>=Q(9,10)>sum(p for x,p in paths if x>g)
    assert sum(Q(p) for _,p in r["law"])==1


def test_marginals_do_not_determine_probability():
    rows=[[[0,"1/2"],[1,"1/2"]]]*2
    no=tail(rows,1,unit="1",dependence="unknown")
    assert no["probability"] is None and no["marginal_outer_bounds"]==["1/2","1"]
    indep=tail(rows,1,unit="1",dependence="independent",rationale="scenario A")
    corr=tail(rows,1,unit="1",dependence="common_rank",rationale="scenario B")
    assert indep["probability"]=="3/4" and indep["largest_path"]=="1/4"
    assert corr["probability"]=="1/2" and corr["variance"]=="1"
    with pytest.raises(ValueError):
        tail(rows,1,unit="1",dependence="independent")


@pytest.mark.parametrize("invalid",[[[1,0],[2,1]],[[1,.5],[1,.5]],[[1,"7/8"]],[[True,1]],[]])
def test_reject_malformed_law(invalid):
    with pytest.raises(ValueError):
        tail([invalid],0,unit="usd",dependence="unknown")


def test_integer_certificate_checks_witness_and_ties():
    case=dict(A=[[1,1],[1,-1]],b=[5,2],box=[[-1,5],[0,4]],c=[-1,-1],sense="min",x=[2,3],objective=-5)
    assert mv.integer_optimum(case)[:2]==(True,True)
    assert mv.integer_optimum(dict(case,x=[3,2]))[:2]==(True,True)
    assert not mv.integer_optimum(dict(case,x=[4,1]))[0]
    assert not mv.integer_optimum(dict(case,objective=-4,x=[2,2]))[0]
    with pytest.raises(ValueError):
        mv.integer_optimum(dict(case,box=[[0,5000]]*2))


def test_assignment_exact_against_numerical():
    p=dict(cost=[[2,1,3],[5,4,0],["1/2",3,3]],plan=[1,2,0],objective="3/2")
    assert mv.assignment(p)==(True,True,1)
    assert not mv.assignment(dict(p,plan=[1,0,2]))[0]
    assert not mv.assignment(dict(p,objective="1.6"))[1]
    with pytest.raises(ValueError):
        mv.assignment(dict(p,plan=[2,2,0]))


def test_most_likely_path_can_reverse_the_decision():
    distributed=[[[0,"2/5"],[1,"3/5"]]]*2
    concentrated=[[[0,"1/4"],[1,"3/4"]],[[0,1]]]
    a,b=[tail(x,1,unit="deliveries",dependence="independent",rationale="toy design")
         for x in [distributed,concentrated]]
    assert Q(a["largest_path"])<Q(b["largest_path"])
    assert Q(a["probability"])==Q(21,25)>Q(b["probability"])==Q(3,4)

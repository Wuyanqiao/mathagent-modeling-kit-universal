from itertools import combinations
import numpy as np
import pytest

from mathagent_kit import laboratory

pl = laboratory._load("planning_templates")


def test_slsqp_does_not_return_an_infeasible_or_unattempted_run():
    args = dict(objective=lambda x:x@x, starts=[[0,0],[7,8]],box=[[-2,3]]*2,
                inequalities=[lambda z: 1-z[0]],equalities=[lambda z:z[0]+z[1]-1],
                tolerances=[1e-8]*2)
    r=pl.constrained(**args)
    assert r["best"]["x"]==pytest.approx([1,0],abs=1e-7)
    assert r["trials"][1]["status"]=="outside_box"
    args["inequalities"]=[lambda z:4-z[0]]
    assert pl.constrained(**args)["best"] is None


def test_symmetric_annealing_compared_with_enumeration():
    table=[[0,2,9,2],[2,0,2,4],[9,2,0,2],[2,4,2,0]]
    r=pl.tour(table,seeds=[1,4],iterations=10,temperature=4)
    assert r["oracle"]["cost"]==8
    assert all(8<=t["cost"]<=r["greedy"]["cost"] for t in r["trials"])
    table[0][1]+=1
    with pytest.raises(ValueError):
        pl.tour(table,seeds=[1],iterations=1,temperature=2.)


def test_median_against_all_subsets():
    rng=np.random.default_rng(4)
    for m in (3,4,7):
        w=rng.integers(1,10,9)
        d=rng.integers(0,13,(9,m))
        for p in range(1,m):
            r=pl.p_median(d,w,p=p)
            target=min(d[:,ix].min(axis=1)@w for ix in combinations(range(m),p))
            assert r["accepted"] and r["cost"]==target
    with pytest.raises(ValueError):
        pl.p_median([[1,2]],[-1],p=1)


def test_jobs_busy_overlap_and_precedence_bound():
    jobs={"A":[("cut",3),("mill",5)],"B":[("mill",2),("cut",4)]}
    result=pl.job_shop(jobs,tick_unit="minutes")
    assert result["checked"] and result["makespan"]==8 and result["attains_simple_bound"]
    jobs["B"]=[("cut",2),("mill",4)]
    r=pl.job_shop(jobs,tick_unit="minutes")
    assert r["checked"] and r["makespan"]==min(3+5+4,2+4+5)>r["lower"]
    jobs["A"]=[("cut",.5)]
    with pytest.raises(ValueError):
        pl.job_shop(jobs,tick_unit="minutes")

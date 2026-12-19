import itertools
from fractions import Fraction as F

import numpy as np
import pytest

from mathagent_kit import laboratory as lab, material_validators as mv

analyse=lab.function("finite_chain.analyse")


def test_state_order_and_conditioning_on_initial_law():
    p=[[0,1,0],[1,0,0],[0,0,1]]
    r=analyse(list("abc"),[0,0,1],transition=p,steps=0)
    assert not r["power_converges"] and not r["unique_stationary"]
    assert r["limit"]==["0","0","1"]
    q=analyse(list("abc"),["1/3"]*3,transition=p,steps=95)
    assert q["limit"]==q["distribution"]==q["cesaro"]==["1/3"]*3
    s=analyse(list("abc"),[1,0,0],transition=p,steps=95)
    assert s["limit"] is None and s["cesaro"]==["1/2","1/2","0"]
    assert s["distribution"]==["0","1","0"]


def test_no_edges_between_observational_units():
    r=analyse(["x","y"],[0,1],paths=[list("xxxy"),list("xyxyy")],steps=18)
    assert r["counts"]==[[2,3],[1,1]]
    assert r["common_limit"] and r["limit"]==["5/11","6/11"]
    with pytest.raises(ValueError):
        analyse(["a","b"],[1,0],paths=[["a","b"]],steps=0)
    with pytest.raises(ValueError):
        analyse(["a"],[1],paths=[["a",None,"a"]],steps=1)


def test_unbalanced_geometric_phase_weights():
    p=[["1/4","1/2",0,0,"1/4"],[0,0,1,0,0],[0,0,0,1,0],[0,1,0,0,0],[0,0,0,0,1]]
    r=analyse(list("abcde"),[1,0,0,0,0],transition=p,steps=3)
    assert r["expected_steps_to_closed"]=="4/3"
    assert r["classes"][0]["reached"]=="2/3"
    assert r["limit"] is None
    M=np.array([[float(F(x)) for x in row] for row in p])
    for time in range(300,303):
        prob=np.linalg.matrix_power(M,time)
        expected=list(map(F,r["classes"][0]["limits_by_step_mod_period"][time%3]))
        assert np.allclose(prob[0,1:4],list(map(float,expected)))
    assert r["cesaro"]==["0","2/9","2/9","2/9","1/3"]


def test_all_three_state_deterministic_graphs():
    for dest,start in itertools.product(itertools.product(range(3),repeat=3),range(3)):
        init=np.eye(3,dtype=int)[start].tolist()
        P=[np.eye(3,dtype=int)[i].tolist() for i in dest]
        r=analyse(list("mno"),init,transition=P,steps=6)
        path=[start]
        for _ in range(8):
            path.append(dest[path[-1]])
        assert r["distribution"][path[6]]=="1"
        assert (r["limit"] is None)==(path[7]!=path[6])
        assert [F(x) for x in r["cesaro"]]==[F(path[3:9].count(j),6) for j in range(3)]


@pytest.mark.parametrize("bad",[[["0.9999"]],[["1e+30000"]],[[True]],[[1,0]],[[0]]])
def test_no_silent_row_normalization(bad):
    with pytest.raises(ValueError):
        analyse(["a"],[1],transition=bad,steps=0)


def test_equilibrium_and_exact_taylor_tail():
    for a in [F(-1,3),F(2),F(-2),F(0)]:
        l,u=mv._exp_bounds(a)
        assert 0<=u-l<=F(1,10**60)
        assert abs(float(l)-np.exp(float(a)))<=2.e-15
    assert mv.grey_response(dict(data=[2,3,3,3],start=3,reported=[3]*4,digits=5))==(True,True,4)
    assert mv.grey_response(dict(data=[2,3,3,3],start=3,reported=[4]*4,digits=5))==(False,False,4)
    assert mv.equilibrium(dict(transition=[[0,1],[1,0]],reported=["1/2"]*2,digits=None))==(False,False,2)
    assert mv.equilibrium(dict(transition=[[0,1],["1/3","2/3"]],reported=["1/4","3/4"],digits=None))==(True,True,2)

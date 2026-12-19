import numpy as np
import pytest
from mathagent_kit import laboratory as lab,material_validators as mv

ev=lab._load("eval_weights")
da=lab._load("decision_analysis")


def test_radial_one_does_not_imply_pareto_efficiency():
    x=np.array([[1,2],[1,1],[2,3]],float)
    y=np.array([[1],[1],[1]],float)
    r=ev.dea_ccr_efficiency(x,y)
    assert r["efficiency"]==pytest.approx([1,1,.5])
    assert r["radial_count"]==2 and r["efficient_count"]==1
    assert r["units"][0]["input_slack"]==pytest.approx([0,1])
    s=ev.dea_ccr_efficiency(x*[1e8,.0003],y*12)
    assert s["efficiency"]==pytest.approx(r["efficiency"])


def test_variable_returns_and_zero_outputs():
    p=([[1],[1],[2]],[[1,0],[1,2],[3,3]])
    c=ev.dea_ccr_efficiency(*p)
    v=ev.dea_ccr_efficiency(*p,returns="variable")
    assert c["efficiency"][0]==pytest.approx(2/3)
    assert v["efficiency"][0]==pytest.approx(1)
    assert v["units"][0]["classification"]=="weak_only"
    assert max(abs(t["theta"]-t["dual"]) for t in v["units"])<1.e-9


def test_must_be_finite_and_justified():
    for v in ([[0,1],[0,1]],[[np.nan,2],[1,3]]):
        with pytest.raises(ValueError):
            ev.entropy_weights(v)
    with pytest.raises(ValueError):
        ev.ahp_weights([[1,2],[1,1]])
    with pytest.raises(ValueError):
        ev.critic_weights([[1,1],[2,2]])
    for fun in (ev.rsr_rank,ev.gra_score,ev.topsis_score):
        with pytest.raises(ValueError):
            fun([[1],[2]],[-1])
        with pytest.raises(ValueError):
            fun([[1],[2]],directions=["low?"])
    assert ev.game_combine_weights([[1,2],[3,6]])["dependent"]


def test_no_silent_added_epsilon_or_premature_rounding():
    p=[[0,2],[1,2],[1,2]]
    r=ev.entropy_weights(p,basis="raw")
    assert r["weights"]==pytest.approx([1,0])
    assert r["entropy"][0]==pytest.approx(np.log(2)/np.log(3),abs=2.e-14,rel=1.e-14)
    t=ev.entropy_weights([[0,1],[0,2]])
    assert t["zero_total"]==[0] and t["entropy"][0] is None
    assert ev.normalize_matrix([[3],[4]],["cost"],method="vector")[:,0].tolist()==[-.6,-.8]
    np.testing.assert_allclose(ev.normalize_matrix([[1e-30],[2e-30]]),[[0],[1]])


def test_rating_and_preferred_band():
    p=lab.examples()["grade_aggregation"]
    z=da.rating_tree(**p)
    assert z['final']['tied_max']==['a','b']
    assert z['shared_sources']=={'audit':['p','q']}
    p["tree"]["children"][0]["values"]=[1,1]
    with pytest.raises(ValueError):
        da.rating_tree(**p)
    q=dict(direction="interval",interval=[4,6],limits=[2,10])
    assert [da._oriented(i,q) for i in [0,2,3,5,8,10,12]]==[0,0,.5,1,.5,0,0]


def test_path_strength_and_pagerank_are_distinct():
    net=lab.function("graph_spatial.network_centrality_summary")
    edges=[("x","y",4),("y","z",4),("x","z",1)]
    with pytest.raises(ValueError):
        net(edges)
    def between(m):
        return {a["node"]:a["betweenness"] for a in net(edges,weight_meaning=m)["top_nodes"]}
    assert between("strength")["y"]>between("distance")["y"]
    p=dict(nodes=list("AB"),edges=[["A","B"]],damping="1/2",reported=["2/5","3/5"],digits=None)
    assert mv.stationary_rank(p)==(True,True,2)
    p["edges"]=[["B","A"]]
    assert not mv.stationary_rank(p)[1]

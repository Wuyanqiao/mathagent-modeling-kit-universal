from math import cos, pi
import json
import numpy as np
import pytest

from mathagent_kit import evidence as ev, failure_modes as fm


def val(errors):
    return dict(chronological=True,train_ids=[-1],test_ids=list(range(len(errors))),
                actual=list(map(float,errors)),predictions={"r":[0]*len(errors)})


def check(v,kind,**kwargs):
    probe=dict(kind=kind,minimum=.02,**kwargs)
    return fm.scan(v,"r","rmse",True,dict(test_ids=v["test_ids"],items=[probe]))["probes"][0]


def test_cycle_correction_refuted_out_of_segment(tmp_path):
    err=[cos(2*pi*i/8) for i in range(72)]
    window=val(err)
    assert check(window,"periodic",ticks=list(range(72)),period=8)["explore"]
    assert not check(val(err[:48]+[-x for x in err[48:]]),"periodic",ticks=list(range(72)),period=8)["explore"]
    assert not fm.discover(val([1]*72),"r","rmse",True)["probes"]
    (tmp_path/"dev.json").write_text(json.dumps(window))
    p=dict(baseline="r",metric="mae",lower_is_better=True,validation="dev.json")
    from mathagent_kit.innovation import baseline_diagnosis
    r=baseline_diagnosis(ev._Files(tmp_path),p)
    assert r["directions"]["probes"][0]["design"]["period"]==8 and r["directions"]["explore"]==[0]
    with pytest.raises(ValueError):
        check(window,"periodic",period=8,ticks=[-2]+list(range(1,72)))


def test_bias_between_groups_and_empty_groups():
    y=[1.,-1.]*18
    assert check(val(y),"heterogeneity",groups=["a","b"]*18)["explore"]
    assert not check(val(y),"heterogeneity",groups=["a"]*18+["b"]*18)["explore"]
    assert not check(val([2]*36),"heterogeneity",groups=["a","b"]*18)["explore"]


def test_spatial_motion_distinct_from_location():
    rng=np.random.default_rng(22)
    steps=rng.uniform(.2,1,40)
    t=np.cumsum(steps)
    x=rng.normal(size=40)
    rate=np.diff(x)/np.diff(t)
    assert check(val(np.r_[0,rate]),"moving_boundary",ticks=t.tolist(),boundary=x.tolist())["explore"]
    assert not check(val(x),"moving_boundary",ticks=t.tolist(),boundary=x.tolist())["explore"]


def test_mixed_term_degenerates_when_one_input_constant():
    rng=np.random.default_rng(4)
    a,b=rng.normal(size=(2,36))
    r=check(val(a*b),"coupling",left=a.tolist(),right=b.tolist())
    assert r["explore"] and r["measurement"]["augmented_rmse"]<1e-12
    assert not check(val(a),"coupling",left=a.tolist(),right=[1.]*36)["explore"]


def test_tail_not_truncated_at_a_tied_quantile():
    x=check(val([80,50,50,1,1]),"tail",mass=.3,allowable_loss=65)
    assert x["explore"] and x["measurement"]["tail"]==70
    assert not check(val([1,1,1,0,0]),"tail",mass=.3,allowable_loss=65)["explore"]


def test_two_criteria_ignore_dominated_and_infeasible_rows():
    v=dict(mode="aggregate",test_ids=list("abcd"),values={"r":[1,2,3,0]})
    r=check(v,"tradeoff",second=[4,3,5,0],lower_second=True,feasible=[True]*3+[False])
    assert r["measurement"]["efficient_ids"]==["a","b"]
    assert not check(v,"tradeoff",second=[4,3,5,0],lower_second=True,feasible=[True]*4)["explore"]


def test_no_signal_from_future():
    x=np.random.default_rng(17).normal(size=60)
    v=val(np.roll(x,3))
    p=dict(ticks=list(range(60)),signal=x.tolist(),steps=3,released=list(range(60)))
    assert check(v,"lag",**p)["explore"]
    assert not check(val(x),"lag",**p)["explore"]
    p["released"][8]=9
    with pytest.raises(ValueError):
        check(v,"lag",**p)


def test_indistinguishable_old_predictions_require_an_informative_new_measurement():
    v=val(range(10))
    v["predictions"]["alternative"]=[.1]*10
    z=dict(other="alternative",resolution=.2,locations=["s","t"],first=[1,8],second=[1,9])
    assert check(v,"indistinguishable",**z)["measurement"]["new_condition"]=="t"
    z["second"]=[1,8.1]
    assert not check(v,"indistinguishable",**z)["explore"]
    z.update(locations=["s","1"])
    with pytest.raises(ValueError):
        check(v,"indistinguishable",**z)


def test_probe_order_is_part_of_measurement():
    with pytest.raises(ValueError):
        fm.scan(val([3,1]),"r","mae",True,dict(test_ids=[1,0],items=[dict(kind="tail")]))

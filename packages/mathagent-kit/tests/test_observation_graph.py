import copy
import math
import random

import numpy as np
import pytest

from mathagent_kit import laboratory as lab,domain_checks

snapshot=lab.function("observation_graph.snapshot")
join=lab.function("observation_graph.guarded_join")
difference=lab.function("observation_graph.difference")
integrate=lab.function("observation_graph.integrate")


def rows():
    obs=lab.examples()["at_origin"]["observations"][0]
    return [obs,dict(obs,id="revision",value=4,revised_at=7),
            dict(obs,id="embargo",event_at=2,published_at=5),
            dict(obs,id="schedule",variable="tax",effective_at=9,known_in_advance=True)]


def test_availability_operates_on_revisions_not_file_order():
    events=rows()
    for seed in range(7):
        random.Random(seed).shuffle(events)
        res=snapshot(events,3,consumers=[{"operation":"fit bounds","ids":["m1","revision"]}])
        assert res["ids"]==["m1"] and not res["usable"]
        assert res["conflicts"]==[dict(operation="fit bounds",id="revision",reason="not_available")]
        assert snapshot(events,7)["ids"]==["revision","embargo"]
        assert snapshot(events,3,known_future=["tax"])["ids"]==["m1","schedule"]
    assert not snapshot([events[0]],0)["usable"]
    before=rows()
    after=copy.deepcopy(before)
    for r in after[1:]:
        r["value"]=-999999
    assert snapshot(before,3)==snapshot(after,3)
    superseded=rows()[:2]
    superseded[-1].update(valid=False,reason="instrument recalled")
    assert not snapshot(superseded,7)["rows"]


def test_time_and_release_conflicts():
    r=rows()[0]
    with pytest.raises(ValueError):
        snapshot(rows()+[dict(r,id="twin")],10)
    with pytest.raises(ValueError):
        snapshot([dict(r,unit="km"),rows()[1]],9)
    with pytest.raises(ValueError):
        snapshot([dict(r,available_at=0)],5)
    zones=[dict(r,event_at="2024-02-28T23:12:00Z",available_at="2024-02-29T08:00:00+08:00")]
    assert snapshot(zones,"2024-02-29T00:00:00Z")["ids"]==["m1"]
    assert not snapshot(zones,"2024-02-28T23:59:59Z")["ids"]
    with pytest.raises(ValueError,match="timezone"):
        snapshot(zones,"2024-02-29")


def test_key_collision_unit_ambiguity_and_weight_conservation():
    p=lab.examples()["join_balance"]
    p["left"].append(dict(p["left"][0],mass=3))
    p["right"].append(dict(p["right"][0],group="h"))
    with pytest.raises(ValueError,match="Duplicate right key"):
        join(**p)
    for r,q in zip(p["right"],[.2,.8]):
        r["fraction"]=q
    r=join(**p,split="fraction")
    assert r["before_mass"]==r["after_mass"]=="8" and r["after_rows"]==4
    assert r["duplication_probe"]["would_reject"]
    assert math.fsum(row["mass"] for row in r["rows"])==8
    with pytest.raises(ValueError,match="sum exactly"):
        join(**dict(p,right=p["right"]*2),split="fraction")
    with pytest.raises(ValueError,match="unit conflict"):
        join(**dict(p,right=[dict(station="p",mass=5)],right_units={"mass":"g"}))
    with pytest.raises(ValueError,match="Ambiguous columns"):
        join(**dict(p,left=[dict(station="p",mass=5,group="x")]),split="fraction")
    with pytest.raises(ValueError,match="Conflicting"):
        join(**dict(p,left=[dict(station="p",mass=5,group="x")]),split="fraction",equal_fields=["group"])
    with pytest.raises(ValueError,match="Unmatched"):
        join(**dict(p,right=[dict(station="Q")]))
    s=join(**dict(p,right=[dict(station="Q")]),allow_unmatched=True)
    assert s["unused_right"]==[0] and s["unmatched_left"]==[0,1]


@pytest.mark.parametrize("n",[4,9,23,45])
@pytest.mark.parametrize("method",["lagrange","secant"])
def test_every_mask_against_unequal_quadratic(n,method):
    rng=np.random.default_rng(n)
    t=np.cumsum(rng.uniform(.01,4,n))
    y=(3*t*t-7*t+4).tolist()
    def calc(z):
        return difference(t,z,method=method,unit="m",time_unit="s")["rates"]
    reference=calc(y)
    for j in range(n):
        other=list(y)
        other[j]=None
        after=calc(other)
        for i,(old,new) in enumerate(zip(reference,after)):
            if j in range(max(0,i-1),min(n,i+2)):
                assert new["value"] is None
                assert new["status"]=="unavailable"
            else:
                assert old==new
                slope=6*t[i]-7 if method=="lagrange" and 0<i<n-1 else (
                    3*(t[max(0,i-1)]+t[min(i+1,n-1)])-7)
                assert new["value"]==pytest.approx(slope,rel=1e-9,abs=1e-9)


def test_support_imputation_and_interruption():
    opts=lab.examples()["rate_support"]
    base=difference(**opts,queries=[4])
    assert base["estimates"][0]["reason"]=="blocked_gap"
    assert base["rate_counts"]["computable"]==4
    row=difference(**opts,queries=[4],interpolate_across_missing=True)["estimates"][0]
    assert row["status"]=="modelled" and row["across_gap"]
    assert 3 in row["raw_indices"] and row["value"]==pytest.approx(8)
    fill=[dict(index=3,support=[1,2,4],model="local quadratic",value=16)]
    fg=difference(**opts,fill=fill)
    assert fg["rate_counts"]["modelled"]==3
    assert set(fg["rates"][4]["raw_indices"])=={1,2,3,4,5}
    for args in ({"structural":[3]},{"barriers":[2]}):
        assert difference(**opts,queries=[4],**args,interpolate_across_missing=True)["estimates"][0]["value"] is None
        with pytest.raises(ValueError):
            difference(**opts,fill=fill,**args)
    opts["values"][3]=0
    with pytest.raises(ValueError):
        difference(**opts,structural=[3])


def test_grid_alignment_and_terminal_partial_segment():
    r=integrate([0,1,3.2],[1,3,7.4],evaluated_at=[0,1,3.2],interval=[.5,2])
    assert r["integral"]==pytest.approx(6-.75)
    p=lab.examples()["integral_support"]
    with pytest.raises(ValueError,match="misalignment"):
        integrate(**dict(p,evaluated_at=[0,.97,3]))
    with pytest.raises(ValueError,match="model"):
        integrate(**p,statuses=["computable","modelled","observed"])
    with pytest.raises(ValueError):
        integrate(**dict(p,values=[0,None,6]))
    assert domain_checks.check(dict(kind="integral_support",inputs=p,claim={
        "integral":9,"model_dependent":False}))["ok"]

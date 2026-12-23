"""Property checks for comparisons on different supports. No task fixtures."""
import json
import numpy as np
import pandas as pd
import pytest

from mathagent_kit import invention, lens, visual


def inspect(df, **roles):
    b = {"goal":"Identify limits of a comparison", **roles}
    frame = lens.read_frame(pd.DataFrame(df))
    result = invention.discover(frame, b, lens.propose(frame,b))
    json.dumps(result, allow_nan=False)
    return {r["id"]: r["evidence"] for r in result}


@pytest.mark.parametrize("many", [2, 7, 33])
def test_variation_and_witnesses_are_stable_after_permutation(many):
    rng = np.random.default_rng(403584)
    n = 9
    d = pd.DataFrame(dict(m=np.repeat(np.arange(many),n),
                          t=np.tile(np.arange(n)**2,many), z=rng.integers(-4,5,size=many*n)))
    terms = dict(x="t",group="m",y="z")
    v = inspect(d,**terms)["ordered_variation"]
    assert v == inspect(d.sample(frac=1,random_state=41),**terms)["ordered_variation"]
    for r in v["by_group"]:
        g = d[d.m == r["level"]].set_index("t").z
        steps = [abs(a-b) for a,b in zip(g.iloc[:-1], g.iloc[1:])]
        assert max(steps) == r["max_step"] <= r["span"] == max(abs(a-b) for a in g for b in g)
        assert sum(steps) == r["gross"] >= r["span"]
        edge = r["largest_edge"]
        assert abs(g[edge["start"]["position"]]-g[edge["end"]["position"]]) == max(steps)
        assert edge["ties"] == steps.count(max(steps))


def test_ambiguous_order_and_missing_edges():
    d = pd.DataFrame(dict(a=np.repeat(["x","y","z"],6), u=list(range(6))*3,
                          r=[3,2,None,9,7,2]*3))
    roles = dict(x="u", group="a", y="r")
    r = inspect(d,**roles)["ordered_variation"]["by_group"][0]
    assert r["pairs"] == 3 and r["max_step"] == 5 and r["gross"] == 8
    d.loc[1,"u"] = 0
    assert "ordered_variation" not in inspect(d,**roles)
    assert "ordered_variation" not in inspect(d,**roles,weight="u")


@pytest.mark.parametrize("sense", [">=", "<="])
def test_group_decomposition_on_shifted_scale(sense):
    rng = np.random.default_rng(307)
    t = pd.DataFrame(dict(u=rng.integers(750,770,600), label=rng.integers(0,14,600)))
    p = inspect(t, group="label", y="u", threshold=765, sense=sense,
                threshold_source="protocol")["frequency_magnitude"]
    for row in p["by_group"]:
        v = t.u[t.label==row["level"]]
        assert len(v) == row["above"] + row["below"] + row["equal"]
        assert row["mean"] == pytest.approx(765 + (row["excess"]-row["shortfall"])/len(v))
        assert row["inclusive_fraction"] == pytest.approx((v>=765 if sense==">=" else v<=765).mean())
    assert "frequency_magnitude" not in inspect(t,group="label", y="u", weight="label")


def test_declared_periods_change_run_edges_not_extremes():
    params = dict(time="t",y="v",threshold=3,sense="<=",threshold_source="specification")
    dates = pd.date_range("2021-02-01",periods=11,freq="MS").delete(3)
    d = dict(t=dates, v=[4,3,2,2,3,np.nan,5,2,5,3])
    assert "persistence" not in inspect(d,**params)
    f = inspect(d,**params,cadence="month")["persistence"]
    assert f["met"] == 6 and f["equal"] == 3 and f["missing_periods"] == 1 and f["missing"] == 1
    assert f["longest_ties"] == 2 and f["extreme_ties"] == 3 and f["extremes_in_longest"] == 2
    assert f["runs"][0]["following"]["bound"] == "absent"
    assert f["runs"][1]["following"]["bound"] == "missing"
    assert f["runs"][-1]["following"]["bound"] == "sample_edge"
    assert "persistence" not in inspect(d,**params,cadence="year")
    with pytest.raises(ValueError):
        visual.normalize_brief(dict(params,cadence="fortnight"))


@pytest.mark.parametrize("freq,expected", [("D","day"),("MS","month"),("YS","year"),("7D","week")])
def test_synthetic_run_scan_in_both_directions(freq,expected):
    rng = np.random.default_rng(64)
    v = rng.integers(-3,4,60)
    t = pd.date_range("2000-01-01",periods=len(v),freq=freq)
    for sense in ["<=",">="]:
        actual = inspect(dict(x=t,z=v),time="x",y="z",threshold=1,sense=sense,
                         threshold_source="external")["persistence"]
        assert actual["cadence"] == expected
        lengths = []
        active = False
        for x in v:
            if x<=1 if sense=="<=" else x>=1:
                if not active:
                    lengths.append(0)
                lengths[-1] += 1
                active = True
            else:
                active = False
        assert lengths == [r["count"] for r in actual["runs"]]


def test_numeric_keys_with_infinity_not_anonymous_champions():
    d = dict(k=[1,1,2,2,np.inf,np.inf], v=[1,2,5,6,50,60])
    f = inspect(d,group="k",y="v")["frequency_magnitude"]
    assert f["missing_keys"]==2 and f["leaders"]["mean"]["levels"] == [2]
    assert f["reference"]==3.5
    tied = inspect(dict(k=[1,1,2,2], v=[.1,.2,.15,.15]),group="k",y="v")
    assert tied["frequency_magnitude"]["leaders"]["mean"]["count"]==2


def test_groups_never_pool_errors_or_intervals():
    p=np.arange(20)
    d=dict(k=["a"]*10+["b"]*10,p=p,a=p+np.repeat([-5,5],10),low=p-1,high=p+1)
    assert not inspect(d, group="k", actual="a", predicted="p")
    assert not inspect(d, facet="k", x="a", y="p", lower="low", upper="high",interval_kind="bounds")


def test_no_silent_integer_merging_in_edge_roles_or_thresholds():
    data = dict(a_x=[1,2,3,4],b_x=[2,3,4,5],a_y=[3,1,2,3],b_y=[2**55]*4)
    hypothesis=inspect(data,x="a_x",y="a_y").get("interval_hypothesis",{})
    assert "confirm_roles" not in hypothesis
    with pytest.raises(ValueError):
        visual.normalize_brief(dict(time="a_x",y="a_y", threshold=2**53+1,
                                    sense=">=",threshold_source="outside exact range"))


def test_precision_zero_support_and_ambiguous_bounds():
    flags = dict(group="label", y="value")
    f = inspect(dict(label=["a"]*3+["b"]*3, value=[1e16,1,-1e16,.25,.25,.25]), **flags)
    assert f["frequency_magnitude"]["leaders"]["mean"]["levels"] == ["a"]
    from mathagent_kit.exploration import diagnostic
    for table, roles in [
        (dict(label=list("aabb"),value=[2,None,5,None],w=[0,1,0,2]), dict(flags,weight="w")),
        (dict(x=[1,2,3],z=[4,5,6],lo=[3,1,5],hi=[2,7,7]),
         dict(x="x",y="z",lower="lo",upper="hi",threshold=1,sense=">=",threshold_source="protocol")),
    ]:
        frame = lens.read_frame(pd.DataFrame(table))
        proposal = lens.propose(frame,roles)
        ideas = invention.discover(frame,roles,proposal)
        assert diagnostic(frame, roles, proposal, ideas)["status"]=="check_inputs"


def test_calendar_holes_never_counted_as_exposed_edges():
    days = pd.date_range("2010-01-01",periods=8).delete([3,4])
    f = inspect(dict(day=days,v=[1,2,3,90,None,91]), time="day",y="v",threshold=1,
                threshold_source="protocol",sense=">=",cadence="day")
    assert f["persistence"]["missing_periods"]==2
    assert "observed_path" not in f


def test_time_comparison_independent_of_lines_per_panel():
    d=dict(t=list(range(5))*6, value=np.arange(30), g=np.repeat(list("abcdef"),5))
    f = inspect(d,time="t",y="value",group="g")["common_time"]
    assert len(f["by_pair"])==15 and f["common_times"]==5


def test_shared_object_aggregate_ties_and_order():
    rng = np.random.default_rng(19)
    names = ["first","second","third","fourth"]
    data = pd.DataFrame(rng.integers(-3,4,(28,4)),columns=names)
    data["key"] = np.arange(28)
    data.loc[7,"third"]=np.nan
    b = dict(columns=names, pair="key", units=dict.fromkeys(names, "s"))
    f = inspect(data,**b)["paired_contributions"]
    assert f["omitted"]==1 and f["n"]==27
    for row in f["pairs"]:
        v = data.dropna()
        delta = v[row["first"]] - v[row["second"]]
        assert delta.sum()==row["overall"]["difference"]
        for tag in ["largest","smallest"]:
            assert sum(part["difference"] for part in row[tag])==delta.sum()
            for part in row[tag]:
                assert delta[part["highest"]["key"]]==part["highest"]["delta"]
                assert part["sign_reversal"] == (part["rest"]*delta.sum()<0)
    assert "paired_contributions" not in inspect(data,**dict(b,units={"first":"s"}))
    data.loc[1,"key"]=0
    assert "paired_contributions" not in inspect(data,**b)


def test_mcp_paging_is_lossless_and_plan_invariant(tmp_path):
    from mathagent_kit import mcp_server, studio
    pd.DataFrame(dict(t=range(400),v=[1,0]*200)).to_csv(tmp_path/"s.csv",index=False)
    p=dict(data="s.csv",figure="fig_experiment",brief=dict(
        time="t", y="v", threshold=1, sense=">=",threshold_source="protocol",goal="continuity"))
    original=studio.run("consult",tmp_path,p)
    got=[]
    page=1
    while True:
        blocks, failed=mcp_server._call_tool("figure_studio",dict(action="consult",payload=dict(p,evidence_page=page),
                                                                 workspace=str(tmp_path),include_images=False))
        assert not failed
        response=json.loads(blocks[0]["text"])
        assert response["plan_id"]==original["plan_id"]
        got.extend(response["inventions"][0]["evidence"]["runs"])
        info=response["evidence_pages"]["fields"]["persistence.runs"]
        if info["pages"]==page:
            break
        page+=1
    assert page>1 and got==original["inventions"][0]["evidence"]["runs"]

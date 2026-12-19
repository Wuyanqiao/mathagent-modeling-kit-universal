"""Exercise the local-author path via real canvases, plans and publication checks."""
from pathlib import Path

import pandas as pd
import pytest

from kit_test_support import init_confirmed_workspace
from mathagent_kit import author, figure_research, interfaces, studio, visual


def base(ws):
    pd.DataFrame(dict(rank=range(11), amount=[1,3,6,9,4,6,7,11,13,16,19],
                      period=["dev"]*10+["holdout"])).to_csv(ws / "rows.csv", index=False)
    (ws/"source.txt").write_text("raw")
    (ws/"paint.py").write_text("# fixture")
    return dict(standalone={}, figure="fig_item", data="rows.csv",
                scope={"column":"period", "equals":"dev"}, dependencies=["source.txt"],
                preferences={"figure_palette":"ocean", "figure_format":"pdf_and_png"},
                brief={"goal":"Do the observed changes cross a boundary?", "x":"rank","y":"amount",
                       "threshold":7,"sense":">=","threshold_source":"Trial specification","width_mm":160})


def confirm(ws, query):
    res = studio.run("consult", ws, query)
    assert res["ok"], res
    return dict(query, plan_id=res["plan_id"], confirmed=True, rationale="Identify crossings in original units.",
                argument=dict(contrast="A single mean hides crossings.", construction="Center on the target.",
                              falsifier="Recompute the sign using the original scale."))


def painter(s, d):
    s.canvas(92)
    a = s.axis(18, 10, s.w-26, 65)
    margin = d.amount - s.b["threshold"]
    a.scatter(d["rank"], margin, color=s.c[0])
    a.axhline(0, c=s.c[1], ls="--")
    a.set(xlabel="Position", ylabel="Signed margin")
    s.facts.update(n=len(d), positives=int((margin>0).sum()))


def approval(r, n=1):
    return dict(figure="fig_item", receipt=r["receipt"], proof_id=r["proof_id"],
                observations=[dict(readout=f"The margin crosses zero in view {i}.",
                                   grayscale="The reference line is dashed.", value="A total hides variation.",
                                   limits="Only descriptive on these data.") for i in range(n)])


def test_independent_script_and_inputs(tmp_path):
    query = base(tmp_path)
    res = studio.run("consult", tmp_path, query)
    assert res["population"]["excluded"] == 1
    assert res["inventions"][0]["evidence"]["n"] == 10
    assert not any(v["eligible"] for v in res["candidates"])
    request = confirm(tmp_path, query)
    script = tmp_path/"paint.py"
    designs = {"signed margin":painter}
    for key in ("argument","plan_id","confirmed"):
        with pytest.raises(ValueError):
            author.draw(tmp_path, {**request,key:None}, script=script, designs=designs)
    assert not (tmp_path/".mh").exists()
    receipt = author.draw(tmp_path, request, script=script, designs=designs)
    assert receipt["ok"] and receipt["reviews"][0]["facts"]["n"] == 10
    assert not (tmp_path/"figures").exists()
    for path in (script, tmp_path/"source.txt", tmp_path/"rows.csv"):
        old = path.read_bytes()
        path.write_bytes(old+b" changed")
        assert not studio.run("accept", tmp_path, approval(receipt))["ok"]
        path.write_bytes(old)
    assert studio.run("accept", tmp_path, approval(receipt))["ok"]
    assert (tmp_path/"figures/fig_item.pdf").is_file()
    registered = interfaces.project_action("evidence", tmp_path, "figure_review",
        dict(figure="fig_item", data="rows.csv",code="paint.py",profile={"kind":"association"},
             chart="signed margin",purpose=query["brief"]["goal"],columns=["rank","amount","period"],
             units="Measured units", insight="Four positive margins",alternative="Mean hides direction.",
             readability="Dashed target line at zero."))
    assert registered["ok"], registered
    assert registered["review"]["data_observed"]["rows"] == 10
    assert not (tmp_path/".mh/writing_spec.json").exists()
    assert not studio.run("consult", tmp_path, dict(query, scope={"column":"period","equals":"unknown"}))["ok"]


def test_no_silent_choice_or_override(tmp_path):
    query = base(tmp_path)
    query["standalone"] = dict(variants=2)
    def comparison(s, d):
        painter(s,d)
        s.fig.axes[0].plot(d["rank"], d.amount-7, linestyle=":")
    r = author.draw(tmp_path, confirm(tmp_path,query), script=tmp_path/"paint.py",
                    designs={"margin":painter,"path":comparison})
    assert r["ok"], r
    for choice in (None, False, 0, 3):
        assert not studio.run("accept",tmp_path,dict(approval(r,2),choice=choice))["ok"]
    assert studio.run("accept",tmp_path,dict(approval(r,2),choice=2))["ok"]
    assert (tmp_path/"figures/fig_item.pdf").read_bytes() == Path(r["reviews"][1]["files"]["pdf"]).read_bytes()
    (tmp_path/".mh/writing_spec.json").write_text("{}")
    assert not studio.run("consult",tmp_path,query)["ok"]


def test_authored_project_registers_and_rechecks(tmp_path):
    ws = tmp_path/"project"
    rule = dict(types=["margin"],data_source="data/rows.csv", purpose="How much headroom remains?",
                brief=dict(x="rank",y="amount",threshold=7,sense=">=",threshold_source="Safety constraint"))
    init_confirmed_workspace(ws,preset="cumcm",copy_utils=False,extra_intake=dict(figures={"fig_item":rule}))
    base(ws)
    (ws/"rows.csv").rename(ws/"data/rows.csv")
    request = confirm(ws, dict(figure="fig_item",data="data/rows.csv"))
    proof = author.draw(ws,request,script=ws/"paint.py",designs={"margin":painter})
    assert proof["ok"], proof
    assert studio.run("accept",ws,approval(proof))["ok"]
    review = figure_research.record_review(ws, "fig_item", data="data/rows.csv", code="paint.py",
            columns=["rank","amount"],chart="margin",purpose=rule["purpose"],profile={"kind":"association"},
            units="Original amounts",insight="Five observations exceed the target.",
            alternative="Aggregation would lose sign changes.", readability="The dashed line identifies zero.")
    assert review["paper_proof"]["author"] == request["argument"]
    assert not figure_research.check_workspace(ws)["errors"]
    (ws/"paint.py").write_text("# revised")
    assert figure_research.check_workspace(ws)["errors"]


def test_scientific_roles_and_menu():
    for bad in [dict(threshold=1),dict(numerator="no_unit"),dict(y="col",threshold=True,sense=">=",threshold_source="x")]:
        with pytest.raises(ValueError):
            visual.normalize_brief(bad)
    for item in studio.menu()["original_examples"]:
        assert Path(item["thumb_path"]).is_file()
    ranked = figure_research.compare_designs("两种口径对照", {"kind":"comparison"})
    assert ranked["candidates"][0]["group"] in {"paired","dumbbell"}


def test_discontinuous_domains_require_explicit_limits(tmp_path):
    data = pd.DataFrame(dict(a=[7,0,2], b=[9,2,3], start=[4,8,6], stop=[5,10,7]))
    data.to_csv(tmp_path/"steps.csv", index=False)
    brief = dict(goal="Locate a jump in the prescribed domains", x="a",x_end="b",y="start",y_end="stop")
    query = dict(figure="fig_step", data="steps.csv", brief=brief)
    r = studio.run("consult",tmp_path,query)
    assert r["ok"],r
    summary = r["inventions"][0]["evidence"]
    assert summary["gaps"]==1 and summary["joins"]==1
    assert summary["largest_change"]==dict(x=2,before=10,after=6,delta=-4)
    assert not r["findings"] and not any(c["eligible"] for c in r["candidates"])
    data.loc[0,"a"]=1
    data.to_csv(tmp_path/"steps.csv", index=False)
    assert not studio.run("consult",tmp_path,query)["ok"]


def test_measurement_support_never_fills_unrecorded_dates(tmp_path):
    raw = pd.DataFrame(dict(t=[11,22,31,40,65,78,84,99],v=[1,None,None,5,8,None,6,1]))
    raw.iloc[::-1].to_csv(tmp_path/"table.csv",index=False)
    query = dict(data="table.csv",brief=dict(time="t",y="v",goal="Is the support uniform?"))
    result = studio.run("consult",tmp_path,query)
    assert result["ok"],result
    gap = result["support_checks"][0]["by_group"][0]
    assert gap==dict(group="all",rows=8,missing=3,runs=2,longest=2,first=22,last=31,observed_neighbor_pairs=2)

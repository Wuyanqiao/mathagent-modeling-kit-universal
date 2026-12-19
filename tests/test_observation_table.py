from fractions import Fraction
import pytest
from mathagent_kit import evidence as ev, observation_table as ot, studio
from test_co_research_rc3 import put


def setup(w,data,units,keys=None,**kwargs):
    put(w,".mh/writing_spec.json",dict(intake=dict(confirmed=True)))
    path="data/测量.csv"
    put(w,path,data)
    return dict(source=path,keys=keys or ["id"],units=units,**kwargs)


def run(ws,spec,*ops):
    return ot.run(ev._Files(ws),dict(table=spec,steps=list(ops)))


def calendar():
    return dict(op="calendar",field="date",as_="month",freq="month",start="2021-01",end="2021-05")


def op(which,out,**kwargs):
    return dict(op=which,**{"as":out},**kwargs)


def date_op():
    c=calendar()
    c["as"]=c.pop("as_")
    return c


def dates(w):
    return setup(w,"date,y,split\n2021-04,5,train\n2021-01,2,train\n2021-05,3,train\n2021-02,,train\n2021-06,hidden,test\n",
                 {"y":"cm"},["date"],where=dict(split=["train"]))


def test_calendar_keeps_holes_and_row_lookup(tmp_path):
    s=dates(tmp_path)
    lag=op("lag_change","change",value="y",lag=1)
    t=run(tmp_path,s,date_op(),lag)
    assert t.steps[1]["absent_periods"]==1 and t.steps[2]["unavailable_endpoints"]==3
    assert len(t.rows)==5 and [r.data["change"] for r in t.rows]==[None]*4+[-2]
    match=ot.anchors(t,{"month":"2021-05"})
    assert {r["record"] for r in match["source_records"]}=={2,4}
    assert ot.anchors(t,{"month":"2021-03"})["values"]["change"] is None
    t=run(tmp_path,s,date_op(),op("presence","valid",value="y"))
    assert t.steps[2]["present"]==3
    assert [r.data["valid"] for r in t.rows]==[1,0,0,1,1]
    # Filtering incomplete columns before lagging must not join two non-neighbours.
    t=run(tmp_path,s,date_op(),dict(op="complete",fields=["y"]),lag)
    assert t.steps[-1]["paired"]==1
    t=run(tmp_path,s,date_op(),dict(lag,lag=3,rate="year"))
    assert t.rows[3].data["change"]==12 and t.units["change"]=="cm/year"


def test_match_different_order_and_units(tmp_path):
    s=setup(tmp_path,"id,x\n01,1\n02,2\n03,9\n",dict(x="m"))
    peer=put(tmp_path,"data/b.csv","id,y\n02,250\n04,100\n01,75\n")
    side=dict(source="data/b.csv",keys=["id"],units={"y":"cm"})
    join=dict(op="join",other=side,on=["id"],select={"y":"old_cm"},support="common")
    convert=op("convert","old",value="old_cm",factor=".01",to="m",basis="one metre is 100 cm",**{"from":"cm"})
    diff=op("difference","shift",left="x",right="old",basis="Measured before and after on the same object.")
    t=run(tmp_path,s,join,convert,diff)
    assert [(r.data["id"],r.data["shift"]) for r in t.rows]==[("01",Fraction(1,4)),("02",-.5)]
    assert t.steps[1]["left_only"]==t.steps[1]["right_only"]==1
    assert len(ot.anchors(t,{"id":"02"})["source_records"])==2
    with pytest.raises(ValueError):run(tmp_path,s,dict(join,support="exact"))
    with pytest.raises(ValueError):run(tmp_path,s,join,dict(diff,right="old_cm"))
    peer.write_text("id,y\n01,75\n01,30\n")
    with pytest.raises(ValueError):run(tmp_path,s,join)


def test_exact_and_near_ties_with_signed_cancellation(tmp_path):
    s=setup(tmp_path,"id,group,x\n1,a,1e18\n2,a,.1\n3,a,-1e18\n4,a,.2\n5,b,.30\n6,c,.300000000000000001\n",dict(x="kg"))
    steps=[op("aggregate","mass",by=["group"],value="x",method="sum")]
    t=run(tmp_path,s,*steps)
    assert t.rows[0].data["mass"]==t.rows[1].data["mass"]==Fraction(3,10)
    select=dict(op="extrema",value="mass",which="max",atol=0)
    best=run(tmp_path,s,*steps,select)
    assert [r.data["group"] for r in best.rows]==["c"]
    t=run(tmp_path,s,*steps,dict(select,atol=1e-17))
    assert len(t.rows)==3 and t.steps[-1]["within_tolerance"]==2 and t.steps[-1]["exact_winners"]==1


def test_weighted_means_count_and_zero_denominator(tmp_path):
    s=setup(tmp_path,"id,g,y,w\n1,a,5,.2\n2,a,1,.8\n3,b,3,0\n4,b,3,1\n",dict(y="s",w="kg"))
    agg=op("aggregate","mean",method="weighted_mean",by=["g"],value="y",weight="w",denominator="mass")
    t=run(tmp_path,s,agg)
    assert t.rows[0].data==dict(g="a",mean=Fraction(9,5),mass=1,count=2)
    assert t.steps[-1]["zero_weights"]==1 and t.steps[-1]["constant_groups"]==1
    with pytest.raises(ValueError):
        run(tmp_path,s,op("ratio","adjusted",left="y",right="w",basis="measured paired values"))
    for w in ["","-1","0"]:
        put(tmp_path,s["source"],"id,g,y,w\n01,a,1,"+w+"\n")
        with pytest.raises(ValueError):run(tmp_path,s,agg)


@pytest.mark.parametrize("extra",[
    {"op":"run","code":"x"}, {"op":"filter","condition":"1+2"}, {"op":"complete","fields":["unknown"]},
    {"op":"calendar","field":"date","as":"month","freq":"month","start":"2021-02","end":"2021-05"},
    {"op":"presence","value":"y","as":"y"}, {"op":"lag_change","value":"y","as":"new","lag":1},
    {"op":"ratio","left":"y","right":"y","basis":"wrong","as":"result"},
    {"op":"aggregate","by":["y"],"value":"y","method":"mean","as":"agg"},
])
def test_closed_algebra(tmp_path,extra):
    with pytest.raises((ValueError,KeyError)):
        run(tmp_path,dates(tmp_path),extra)


def test_bind_predeclared_rows_and_audit_order(tmp_path):
    s=dates(tmp_path)
    f=ev._Files(tmp_path)
    rule=dict(observations=dict(program=dict(table=s,steps=[date_op(),op("presence","valid",value="y")]),
                               id="month",value="valid"),unit="ratio")
    sample=dict(ids=[f"2021-0{m}" for m in range(1,6)],observed=[1,0,0,1,1])
    source=[s["source"]]
    t=ot.observed(f,rule,source,sample=sample)
    assert t["rows"]==5
    for change in [dict(ids=sample["ids"][::-1]),dict(observed=[1,0,1,0,1])]:
        with pytest.raises(ValueError):ot.observed(f,rule,source,sample=dict(sample,**change))
    with pytest.raises(ValueError):ot.observed(f,rule,[],sample=sample)
    with pytest.raises(ValueError):ot.observed(f,dict(rule,unit="%"),source,sample=sample)


def test_derived_evidence_figure_ancestry_and_tamper(tmp_path):
    w=tmp_path.resolve()
    s=setup(w,"id,x,y\n"+"".join(f"{i:02d},{i},{i+2}\n" for i in range(1,20)),dict(x="cm",y="cm"))
    program=dict(table=s,steps=[op("ratio","index",left="x",right="y",basis="paired relative length")])
    p=dict(id="relative",program=program,columns=["id","index","x","y"],basis="Same instrument within each object.")
    res=ev.run(w,"derive",p)
    assert res["ok"],res
    assert not ev.run(w,"derive",p)["changed"]
    rel="derived/relative.csv"
    path=w/rel
    assert path.read_text().splitlines()[1].startswith("01,")
    trace=ev.run(w,"trace",{"id":"relative","row":{"id":"02"}})
    assert trace["row"]["values"]["index"]==.5 and trace["row"]["source_records"][0]["record"]==3
    args=dict(figure="rel",data=rel,brief=dict(x="x",y="index",goal="How does the paired ratio change with length?"))
    review=studio.run("consult",w,args)
    assert review["ok"],review
    assert review["lineage"]["id"]=="relative" and s["source"] in review["inputs"]
    linked=ev.run(w,"artifact",dict(kind="data",path=rel,id="analysis_input"))
    assert linked["ok"] and "relative" in linked["record"]["parents"]
    original=(w/s["source"]).read_text(encoding="utf8")
    put(w,s["source"],original.replace("02,2,4","02,2,7"))
    assert ev.run(w,"audit")["stale"]==["relative","analysis_input"]
    assert not studio.run("consult",w,args)["ok"]
    assert not ev.run(w,"derive",p)["ok"]
    assert ev.run(w,"derive",dict(p,replace=True))["changed"]
    assert ev.run(w,"audit")["stale"]==["analysis_input"]
    put(w,rel,"manual edits")
    assert not ev.run(w,"derive",dict(p,replace=True))["ok"]
    assert path.read_text()=="manual edits"

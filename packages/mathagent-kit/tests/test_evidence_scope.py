import json

import pytest

from mathagent_kit import evidence as ev

DATA="data/组别.csv"
TABLE="site,id,y,x\nn,001,1,9\ns,001,9,0\ns,002,2,0\nn,002,3,1\n"


def put(ws,rel,text):
    dest=ws/rel
    dest.parent.mkdir(parents=True,exist_ok=True)
    dest.write_text(text if isinstance(text,str) else json.dumps(text),encoding="utf8",newline="")


def setup(ws):
    put(ws,".mh/writing_spec.json",dict(intake={"confirmed":True}))
    put(ws,DATA,TABLE)


def split(ws,group="s",**args):
    key=group
    payload=dict(id="view_"+key,source=DATA,key=["site","id"],columns=["site","id","y"],
                 where={"site":[key]},basis="每个地点按本地点的两次记录做算术平均，没有共同拟合。")
    return ev.run(ws,"partition",dict(payload,**args))


def run(ws,action,**kwargs):
    r=ev.run(ws,action,kwargs)
    assert r["ok"],r
    return r


def test_partial_fanout_keeps_other_rows_and_columns_live(tmp_path):
    ws=tmp_path.resolve()
    setup(ws)
    put(ws,"paper/m.md","# Abstract\nSouth 5.50\nNorth 2.00\n# Body\nSouth site 5.50\nNorth site 2.00\n")
    run(ws,"artifact",id="all",kind="raw",path=DATA)
    for key,word,x in [("s","South",5.5),("n","North",2)]:
        r=split(ws,key)
        assert r["ok"] and r["record"]["details"]["rows"]==2,r
        view=f"views/view_{key}.csv"
        assert ("001" in (ws/view).read_text()) and b"\r\n" in (ws/view).read_bytes()
        put(ws,key+".json",dict(mean=x))
        out=run(ws,"bind",id="avg_"+key,source=key+".json",pointer="/mean",decimals=2,inputs=[view])
        assert set(out["record"]["parents"])=={"view_"+key}
        run(ws,"claim",id="claim_"+key,binding="avg_"+key,anchor_scope="line",locations=[
            dict(path="paper/m.md",section="abstract",quote=f"{word} {x:.2f}"),
            dict(path="paper/m.md",section="body",quote=f"{word} site {x:.2f}")])
    run(ws,"audit")
    put(ws,DATA,TABLE.replace("n,001,1,9","n,001,2,9"))
    audit=ev.run(ws,"audit")
    assert set(audit["stale"])=={"view_n","avg_n","claim_n","all"}
    assert audit["out_of_scope"]==["view_s"]
    assert [m for m in audit["impact"] if m["id"]=="claim_n"][0]["locations"][0]["line"]==3
    assert not split(ws,"n")["ok"] and not split(ws,"s")["changed"]
    assert not ev.run(ws,"bind",dict(id="dup",source="n.json",pointer="/mean",
                                     inputs=["views/view_n.csv"]))["ok"]
    assert split(ws,"n",replace=True)["changed"]
    assert set(ev.run(ws,"audit")["stale"])=={"avg_n","claim_n","all"}
    put(ws,DATA,TABLE.replace("n,001,1,9","n,001,2,9").replace("s,001,9,0","s,001,9,4"))
    run(ws,"trace",id="claim_s")
    put(ws,"paper/m.md","# Abstract\nSouth 5.50\nNorth 2.50\n# Body\nSouth site 5.50\nNorth site 2.50\n")
    assert set(run(ws,"trace",id="claim_s")["out_of_scope"])=={"view_s","claim_s"}
    put(ws,"paper/m.md","# Abstract\nRevoked South 5.50\n# Body\nSouth site 5.50\n")
    assert not ev.run(ws,"trace",dict(id="claim_s"))["ok"]


@pytest.mark.parametrize("fault",[
    {"where":{"site":["s"],"id":["001"]}}, {"where":{"y":["9"]}}, {"where":{"site":[]}},
    {"where":{"site":["s "]}}, {"where":{"site":["z"]}}, {"columns":["site","id"]},
    {"columns":["site","id","fake"]}, {"basis":"short"}, {"key":[]}, {"key":["id","id"]},
    {"dictionary":"./views/view_s.csv"}, {"source":"./data/组别.csv"}, {"source":"views/s.csv"},
    {"id":"../d"}, {"key":["site","id","y"]}, {"key":["site"]},
])
def test_invalid_partition(tmp_path,fault):
    setup(tmp_path)
    assert not split(tmp_path,**fault)["ok"]
    assert not (tmp_path/"views/view_s.csv").exists()


@pytest.mark.parametrize("bad",["n,001,8,1\n","m,,8,4\n","s,003,2\n",'"s,003,2,4\n',"\x00"])
def test_stale_when_unselected_structure_corrupt(tmp_path,bad):
    setup(tmp_path)
    assert split(tmp_path)["ok"]
    put(tmp_path,DATA,TABLE+bad)
    assert not ev.run(tmp_path,"audit")["ok"]


def test_foreign_view_and_spec_tampering(tmp_path):
    ws=tmp_path.resolve()
    setup(ws)
    view="views/view_s.csv"
    put(ws,view,"a,b\n1,2\n")
    assert not split(ws,replace=True)["ok"]
    assert not ev.run(ws,"artifact",dict(kind="data",id="copy",path=view))["ok"]
    (ws/view).unlink()
    put(ws,"data/units.md","all in cm")
    assert split(ws,dictionary="data/units.md")["ok"]
    put(ws,"data/units.md","all in mm")
    assert ev.run(ws,"audit")["stale"]==["view_s"]
    put(ws,view,"edited")
    assert not split(ws,replace=True)["ok"]
    assert (ws/view).read_bytes()==b"edited"
    assert not ev.run(ws,"artifact",dict(id="view_s",kind="data",path=DATA,replace=True))["ok"]


def test_only_complete_lines_and_default_full(tmp_path):
    setup(tmp_path)
    put(tmp_path,"count.json",{"n":2})
    put(tmp_path,"paper/m.md","Evaluation size 2.\nOther.\n")
    run(tmp_path,"bind",id="n",source="count.json",pointer="/n",decimals=0)
    payload=dict(id="n_claim",binding="n",locations=[dict(path="paper/m.md",quote="size 2.",section="body")])
    assert not ev.run(tmp_path,"claim",dict(payload,anchor_scope="line"))["ok"]
    run(tmp_path,"claim",**payload)
    put(tmp_path,"paper/m.md","Evaluation size 2.\nNext.\n")
    assert ev.run(tmp_path,"audit")["stale"]==["n_claim"]


@pytest.mark.parametrize("changed",[True,False])
def test_docx_scaffold_only_replaced_when_pristine(tmp_path,changed):
    from mathagent_kit import workspace
    ws=tmp_path/"word"
    r=workspace.init_workspace(ws,intake=dict(use_defaults=True,confirmed=True,title="Measurement",
        preset="mcm-docx",problem_scope="1",data_source="none",figure_style="academic",diagram_engine="html",
        run_mode="auto",subagent_mode="off",fast_mode=False,bigdata=False,figure_types=["auto"],figure_variants=1),
        copy_utils=False)
    assert r["ok"],r
    if changed:
        put(ws,"paper/main.md","Author's work")
    put(ws,"paper/main.md.in","New template\n")
    assert ev.run(ws,"render")["ok"] is not changed
    assert (ws/"paper/main.md").read_text(encoding="utf8")==("Author's work" if changed else "New template\n")


def test_math_minus_and_parser_input(tmp_path):
    setup(tmp_path)
    put(tmp_path,"count.json",{"diff":-.02})
    run(tmp_path,"bind",id="change",source="count.json",pointer="/diff",decimals=2)
    line=r"The difference is \maVar{change}, parsed with \num{\maNumber{change}}."
    put(tmp_path,"paper/main.tex",r"\input{_generated/vars.tex}"+"\n"+r"\begin{document}"+"\n"+
        r"The value is \num{\maNumber{change}}."+"\n"+line+"\n"+r"\end{document}")
    run(tmp_path,"render")
    data=(tmp_path/"paper/_generated/vars.tex").read_text(encoding="utf8")
    assert r"\ensuremath{" in data and r"\csname maValchange\endcsname{-0.02}" in data
    run(tmp_path,"claim",id="c",binding="change",locations=[
        dict(path="paper/main.tex",section="body",quote=r"The value is \num{\maNumber{change}}.")])

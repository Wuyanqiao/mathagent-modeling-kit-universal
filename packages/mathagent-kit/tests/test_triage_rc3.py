import json
import pytest

from mathagent_kit import triage,registry,cli,mcp_server


def options(**opts):
    t=dict(triage.TOPIC,verification="small exhaustive search")
    return dict(triage.EXAMPLE,topics=[t,dict(t,id="B",requires={"mechanism":4})]) | opts


def test_team_bottleneck_and_order():
    a=options()
    d=triage.compare(a)
    assert d["recommended"]=="A"
    a["team"]=dict(a["team"],mechanism=4,optimization=0)
    assert triage.compare(a)["recommended"]=="B"
    a["topics"].reverse()
    assert triage.compare(a)["recommended"]=="B"
    for t in a["topics"]:
        t.update(data="missing")
    assert triage.compare(a)["shortlist"]==[]


def test_uncertainty_is_not_a_score_or_a_promise():
    a=triage.compare(triage.EXAMPLE)
    assert a["ok"] and a["recommended"] is None
    assert any("接口" in q for q in a["rows"][1]["questions"])
    assert a["rows"][1]["range_100"][0]<a["rows"][1]["range_100"][1]
    t=options(hours=24)
    t["topics"][0]["hours_min"]=25
    t["topics"][1]["platform"]="blocked"
    assert not triage.compare(t)["shortlist"]


@pytest.mark.parametrize("bad",[{"hours":-2},{"goal":"100%"},{"team":{"writing":True}},{"topics":[]},{"team":{"ambition":3}}])
def test_invalid(bad):
    assert not triage.compare(options(**bad))["ok"]


def test_catalogue_rpc_and_cli(tmp_path,capsys):
    guide=registry.browse("topic_triage")["items"][0]
    p=guide["example"]
    blocks,err=mcp_server._call_tool("recommend_modeling_methods",p)
    assert not err
    result=json.loads(blocks[0]["text"])
    assert "获奖概率" in result["scope"]
    f=tmp_path/"case.json"
    f.write_text(json.dumps(p))
    assert cli.main(["model","triage","--payload",str(f),"--json"])==0
    assert json.loads(capsys.readouterr().out)==result
    assert list(tmp_path.iterdir())==[f]

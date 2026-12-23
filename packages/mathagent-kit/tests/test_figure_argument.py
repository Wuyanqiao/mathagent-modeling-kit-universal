import json

import pytest

from mathagent_kit import studio
from test_figure_studio import sample, proposals, comments


def evidence():
    return dict(role="sensitivity", keys=["run"], comparison="response across doses",
                baseline="all complete pairs", unit="mg, dB", denominator="individual records",
                applies="observed doses only", falsifier="negative slope on deletion",
                change="drop the largest dose")


def test_measured_roles_and_seal(tmp_path):
    ws, p, names = sample(tmp_path, figure_roles="evidence_first")
    result = studio.run("consult", ws, p)
    draft = result["evidence"]
    assert draft["status"] == "draft" and "unit" in draft["missing"]
    assert draft["suggestions"]["unit"]["run"] == "mg"
    assert not studio.run("render", ws, dict(p, choices=names, confirmed=True, rationale="test",
                                           plan_id=result["plan_id"]))["ok"]
    p.update(brief={"evidence":evidence()})
    request = proposals(ws, p, names)
    stale = dict(request, brief={"evidence":dict(evidence(), baseline="a different reference")})
    assert not studio.run("render", ws, stale)["ok"]
    result = studio.run("render", ws, request)
    assert result["ok"], result
    saved = json.loads((ws/result["receipt"]).read_text("utf-8-sig"))
    assert saved["evidence"]["record_lookup"]["rows"] == 60
    assert saved["evidence"]["declared"] == evidence()
    assert studio.run("accept", ws, comments(result))["ok"]


@pytest.mark.parametrize("change", [dict(keys=["other_column"]),dict(applies="tbd"),dict(unit="drop the largest dose")])
def test_bad_declarations(tmp_path, change):
    ws, p, names = sample(tmp_path)
    p.update(brief={"evidence":dict(evidence(), **change)})
    assert not studio.run("consult", ws, p)["ok"]


def test_duplicate_and_selected_keys(tmp_path):
    ws, p, names = sample(tmp_path)
    p.update(brief={"evidence":evidence()}, scope={"column":"run","between":[3,40]})
    assert studio.run("consult", ws, p)["evidence"]["record_lookup"]["first"] == 2
    data = ws/p["data"]
    with data.open("a") as f:
        f.write("5,1,5\n")
    assert not studio.run("consult", ws, p)["ok"]

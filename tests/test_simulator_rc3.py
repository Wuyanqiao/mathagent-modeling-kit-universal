"""No external service or credentials needed. Exercise the real evidence ledger."""
import json
from pathlib import Path

import pytest

from mathagent_kit import execution_checks as checks, evidence, intake, simulation

PROXY = dict(scope="仅覆盖本地标定的速度区间",identity_policy="support_only")
LIVE = dict(endpoint="https://test.invalid/api",quota=2,credential_env="MMA_SIM_TEST_TOKEN",
            identity_env="MMA_SIM_TEST_ACTOR",deadline="2099-01-01T10:00:00+00:00",identity_policy="support_only")


def setup(ws, live=False, override=None):
    i = dict(confirmed=True,deliverables=["code"],problem_scope="1", simulation_mode="official_live" if live else "local_surrogate",
             simulation_contract=override or (LIVE if live else PROXY),subproblem_plans={"q1":{"validation":"simulation"}})
    (ws / ".mh").mkdir()
    (ws / ".mh/writing_spec.json").write_text(json.dumps({"intake":i}), encoding="utf-8")
    return i


def call(ws, operation, **options):
    return evidence.run(ws,"simulator",dict(operation=operation,**options))


def test_confirm_scope_non_default():
    a = dict(preset="cumcm", title="试验设计", problem_scope="all",data_source="none",confirmed=True,use_defaults=True)
    assert "simulation_contract" not in intake.describe_intake(a)["missing"]
    a.update(simulation_mode="official_live")
    assert "simulation_contract" in intake.describe_intake(a)["missing"]
    assert not intake.describe_intake(dict(a,simulation_contract=LIVE))["errors"]
    assert not intake.describe_intake(dict(a,simulation_mode="local_surrogate",simulation_contract=PROXY))["errors"]


@pytest.mark.parametrize("patch", [
    {"robot_id":"hidden-value"}, {"endpoint":"https://x.invalid/api?k=hidden-value"},
    {"endpoint":"https://hidden-value@x.invalid/secure"}, {"endpoint":"http://x.invalid/test"},
    {"credential_env":"other-user-setting"}, {"credential_env":"hidden-value"}, {"quota":False},
    {"quota":0}, {"identity_policy":"visible"}, {"deadline":"2099-01-01"}, {"token":"hidden-value"},
    {"success_key":None},
])
def test_reject_nonpublic_control(patch):
    a = intake.describe_intake(dict(simulation_mode="official_live",simulation_contract=dict(LIVE,**patch)))
    assert any(e["field"] == "simulation_contract" for e in a["errors"])
    assert "hidden-value" not in json.dumps(a)


def record(ws, index, success):
    row = dict(case_id=f"case-{index}",success=success,source="surrogate")
    file = ws / "results/local_surrogate" / f"episode-{index}.json"
    file.parent.mkdir(exist_ok=True,parents=True)
    file.write_text(json.dumps(row),encoding="utf-8")
    return call(ws,"record",case_id=row["case_id"],subproblem="q1",success=success,request={"velocity":index},
                path=file.relative_to(ws).as_posix())


def test_no_proxy_as_official_or_underreporting(tmp_path):
    w=tmp_path.resolve()
    settings=setup(w)
    assert not call(w,"submit",case_id="a",request={},subproblem="q1")["ok"]
    assert record(w,1,True)["ok"] and record(w,2,False)["ok"]
    assert not record(w,2,False)["ok"]
    data=call(w,"materialize",subproblem="q1")
    assignment=data["verification"]
    assert len(assignment["inputs"])==4 and "离线代理" in data["scope"]
    assert not evidence.run(w,"verify",dict(assignment,inputs=assignment["inputs"][:2]))["ok"]
    result=evidence.run(w,"verify",assignment)
    assert result["ok"],result
    assert checks._simulation_audit(w,settings,evidence._store(w))["verified"] == ["q1"]
    assert not checks._simulation_audit(w,dict(settings,simulation_mode="official_live"),evidence._store(w))["verified"]
    assert not call(w,"status",expected_head="bad")["ok"]
    path=w / assignment["path"]
    doc=json.loads(path.read_bytes())
    assert doc["reported_rate"] == .5
    doc["source"]="official"
    path.write_text(json.dumps(doc),encoding="utf8")
    assert not evidence.run(w,"verify",dict(assignment,id="fake"))["ok"]


def test_proxy_input_and_chain_tampering(tmp_path):
    setup(tmp_path)
    assert record(tmp_path,1,True)["ok"]
    (tmp_path/"results/local_surrogate/episode-1.json").write_text("{}")
    assert not call(tmp_path,"materialize",subproblem="q1")["ok"]
    file=tmp_path/"support/private/local_surrogate/000000002.json"
    file.write_text("{}")
    assert not call(tmp_path,"status")["ok"]
    file.unlink()
    assert not call(tmp_path,"status")["ok"]


def test_surrogate_scope_in_caption_summary_and_conclusion(tmp_path):
    a=setup(tmp_path)
    marker=simulation.scope_text(a)
    paper=tmp_path/"paper/main.tex"
    paper.parent.mkdir()
    template=r"\begin{abstract}"+marker+r"\end{abstract}"+"\n"+r"\section{结论} "+marker+"\n"+r"\caption{离线代理的模拟得分}"
    paper.write_text(template,encoding="utf8")
    assert not simulation.scope_findings(tmp_path,a)
    paper.write_text(template.replace("离线代理的","").replace(marker,"官方成绩为 0.98",1)+"\nrobot_id: not-for-publication",encoding="utf8")
    issues=simulation.scope_findings(tmp_path,a)
    assert {"surrogate_as_official","simulation_identity_leak","missing_surrogate_scope"}<={x["code"] for x in issues}
    assert {x["part"] for x in issues} >= {"caption:1","abstract"}
    assert "not-for-publication" not in str(issues)


def live_setup(tmp_path, monkeypatch, **kw):
    w=tmp_path.resolve()
    settings=setup(w,True,dict(LIVE,**kw))
    monkeypatch.setenv("MMA_SIM_TEST_TOKEN","dummy-never-forwarded")
    monkeypatch.setenv("MMA_SIM_TEST_ACTOR","private-identity-test")
    options=dict(confirmed=True,case_id="trial",request={"x":1},subproblem="q1",contract=call(w,"status")["contract"])
    return w, settings, options


def test_live_requires_auth_and_review_and_counts_failure(tmp_path, monkeypatch):
    w,settings,options=live_setup(tmp_path,monkeypatch)
    requests=[]
    def fake(config,data,token):
        requests.append(json.loads(data))
        return 200,json.dumps({"success":len(requests)==1,"receipt_id":f"r{len(requests)}"}).encode()
    monkeypatch.setattr(simulation,"_post",fake)
    monkeypatch.setenv("MATHAGENT_OFFLINE","1")
    assert not call(w,"submit",**options)["ok"]
    monkeypatch.setenv("MATHAGENT_OFFLINE","0")
    for patch in ({"confirmed":1},{"confirmed":False},{"contract":"mismatch"},{"request":{"token":"unsafe"}},{"subproblem":"q2"}):
        assert not call(w,"submit",**dict(options,**patch))["ok"]
    assert not requests
    assert call(w,"submit",**options)["success"]
    assert not call(w,"submit",**dict(options,case_id="second"))["success"]
    assert not call(w,"submit",**dict(options,case_id="third"))["ok"]
    assert len(requests)==2 and all(r["robot_id"]=="private-identity-test" for r in requests)
    status=call(w,"status")
    assert status["remaining"]==0 and not status["errors"]
    assignment=call(w,"materialize",subproblem="q1")["verification"]
    result=evidence.run(w,"verify",assignment)
    assert result["ok"],result
    report=checks._simulation_audit(w,settings,evidence._store(w))
    assert any(row["code"]=="manual_log_review" for row in report["findings"])
    for path in w.rglob("*"):
        if path.is_file():
            assert b"dummy-never-forwarded" not in path.read_bytes()
            assert b"private-identity-test" not in path.read_bytes()
    p=w/"paper/main.tex"
    p.parent.mkdir()
    p.write_text("private-identity-test")
    assert simulation.scope_findings(w,settings)


def test_deadline_and_error_reservation(tmp_path,monkeypatch):
    w,_,options=live_setup(tmp_path,monkeypatch,quota=1)
    monkeypatch.setenv("MATHAGENT_OFFLINE","0")
    monkeypatch.setattr(simulation,"_post",lambda *args:(429,b'{"error":"quota"}'))
    assert not call(w,"submit",**options)["ok"]
    assert call(w,"status")["remaining"]==0 and call(w,"status")["errors"]==1
    assert not call(w,"materialize",subproblem="q1")["ok"]
    expired=tmp_path/"past"
    expired.mkdir()
    w,_,options=live_setup(expired,monkeypatch,deadline="2001-01-01T00:00:00Z")
    assert not call(w,"submit",**options)["ok"]
    assert call(w,"status")["attempts"]==0

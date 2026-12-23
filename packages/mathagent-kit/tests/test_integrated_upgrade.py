"""Cross-entry defects reproduced in disposable workspaces, without contest-specific paths."""
import copy
import io
import json
import zipfile
import pytest
from kit_test_support import make_confirmed_intake
from mathagent_kit import (startup, intake, workspace, execution, execution_checks as checks,
                           source_audit, mcp_server, cli, evidence, research_checks, attachments)


def save(path, doc):
    path.parent.mkdir(exist_ok=True, parents=True)
    path.write_text(json.dumps(doc), encoding="utf8")


def archive(items):
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        for name, content in items:
            z.writestr(name, content)
    return out.getvalue()


def test_nested_no_extraction_and_truncation(tmp_path):
    data = b"length (km),value\n3,4\n3,4\n"
    (tmp_path/"duplicate.csv").write_bytes(data)
    z = archive([("a.csv",data),("../bad.csv",b"bad"),("a.CSV",b"bad")])
    (tmp_path/"pack.zip").write_bytes(archive([("sub.zip",z)]))
    (tmp_path/"a.tar").write_bytes(b"unknown")
    (tmp_path/"rules.md").write_text("exercise instructions",encoding="utf8")
    (tmp_path/"rules-old.md").write_bytes((tmp_path/"rules.md").read_bytes())
    x = startup.preflight(str(tmp_path),"all","mcm")["attachments"]
    assert len(list(tmp_path.iterdir()))==5
    assert x["duplicates"]==2 and x["incomplete"]==3
    nested = next(r for r in x["entries"] if r["name"].endswith("!/a.csv"))
    assert nested["profile"]["duplicate_prefix_rows"]==1
    assert "3,4" not in json.dumps(x)
    path=tmp_path/"many.zip"
    path.write_bytes(archive([(str(i),b"x") for i in range(attachments.MEMBERS+1)]))
    x = startup.preflight(str(path),"all","mcm")["attachments"]
    assert x["truncated"] and x["entries"][0]["reason"]=="entry_limit"


def test_unlabelled_statement_and_empty_scan(tmp_path):
    fitz=pytest.importorskip("fitz")
    with fitz.open() as doc:
        doc.new_page().insert_text((20,60),"Submit result01.csv and supporting materials")
        doc.save(tmp_path/"z9f.pdf")
    x=startup.preflight(str(tmp_path),"all","mcm")
    assert x["statement_files"]==["z9f.pdf"] and x["submission_files"]==["result01.csv"] and x["support"]
    with fitz.open() as doc:
        doc.new_page()
        doc.save(tmp_path/"a.pdf")
    y=startup.preflight(str(tmp_path/"a.pdf"),"all","mcm")
    assert not y["statement_files"] and any("扫描" in x for x in y["notices"])
    assert not startup.preflight("none","all","mcm")["statement_files"]


def test_recommendation_reopen_and_no_silent_freeze(tmp_path):
    ws=tmp_path/"practice"
    raw=make_confirmed_intake(data_source="none",problem_scope="全部",extra={"deadline":"演练无截止"})
    report=intake.describe_intake(raw)
    assert report["ready"] and report["answers"]["problem_scope"]=="all"
    assert report["answers"]["deadline"]==""
    assert workspace.init_workspace(ws,intake=raw,copy_utils=False)["ok"]
    fixed=checks.read_json(ws/".mh/confirmed_plan.json")
    assert fixed["figure_review_version"]==1 and fixed["answers"]["research_protocol"]=="adaptive"
    assert workspace.init_workspace(ws,intake=raw,copy_utils=False)["ok"]
    assert not evidence.run(ws,"design",{"register":True})["ok"]
    assert not (ws/".mh/research_design.jsonl").exists()
    assert not execution.run(ws,"claim",{"task":"solve","owner":"p"})["ok"]
    status=execution.run(ws,"status")
    assert status["next_steps"][0]["task"]=="analysis"
    r=execution.run(ws,"claim",{"task":"analysis","owner":"first"})
    assert not execution.run(ws,"complete",{"task":"analysis","owner":"first"})["ok"]
    assert execution.run(ws,"handoff",{"reason":"interrupted"})["ok"]
    r2=execution.run(ws,"takeover",dict(task="analysis",owner="second",previous_lease=r["lease"],reason="resume"))
    assert not execution.run(ws,"complete",r["complete_with"])["ok"]
    assert execution.run(ws,"fail",dict(r2["complete_with"],reason="stopped"))["ok"]
    assert execution.run(ws,"resume")["ready"]==["analysis"]


def test_requires_applicable_research_reason():
    for options in ({"baseline":"not_applicable"}, {"baseline":"not_applicable","baseline_reason":"x"},
                    {"baseline":"not_applicable","paradigm":"prediction","baseline_reason":"x","contribution":"ablation"}):
        raw=make_confirmed_intake(data_source="none",extra={"subproblem_plans":{"q1":options}})
        assert not intake.describe_intake(raw)["ready"]


def source(ws):
    (ws/"data").mkdir(exist_ok=True)
    (ws/"data/f.csv").write_bytes(b"x,y\n2,9\n2,9\n")
    return dict(path="data/f.csv",origin="https://example.org/public",accessed="2026-01-02",version="1",
                coverage="2 readings",processing="units checked",selection_bias="limited time window",
                fields={"x":{"definition":"distance","unit":"km"}},role="feature",quality_action="retained repeated measures",
                available_at="2026-01-01T00:00:00+01:00",decision_at="2025-12-31T23:00:00Z")


def test_permission_time_header_and_tracing(tmp_path):
    ws=tmp_path
    row=source(ws)
    def audit(row, permission="provided_only",**extra):
        save(ws/source_audit.PATH,dict(sources=[row],**extra))
        return source_audit.audit(ws,dict(additional_data=permission))
    for replace in (dict(acquired_online=True),dict(acquired_online="no"),dict(available_at="2026-01-01T00:00:01+01:00"),
                    dict(decision_at="2026-01-01"),dict(fields={"unknown":row["fields"]["x"]}),dict(quality_action=""),
                    dict(sha256="obsolete"),dict(path="../f.csv")):
        with pytest.raises(ValueError):
            audit(dict(row,**replace))
    with pytest.raises(ValueError):
        audit(dict(row,acquired_online=True,origin="https://example.org/public?x=1"),"public")
    assert audit(dict(row,acquired_online=True),"public")["files"]
    gap=dict(target="city",failure="unavailable",attempt="HTTP 403",impact="sample only",next_step="request permission",resolution="partial")
    assert audit(row,gaps=[gap])["unresolved"]==["city"]
    assert "离线" in audit(row,gaps=[gap])["suggestions"][0]
    with pytest.raises(ValueError):
        audit(row,gaps=[gap],scope="complete")
    with pytest.raises(ValueError):
        audit(row,gaps=[dict(gap,resolution="alternative",replacement="missing.csv")])
    with pytest.raises(ValueError):
        checks.verify(ws,dict(intake=dict(research_protocol="adaptive",data_source="workspace_data")),
                      dict(id="modeling",stage=""),[source_audit.PATH,"MODEL_DESIGN.json"])


def test_sources_cross_entry(tmp_path,capsys):
    ws=tmp_path/"w"
    raw=make_confirmed_intake(data_source="workspace_data")
    assert workspace.init_workspace(ws,intake=raw,copy_utils=False)["ok"]
    save(ws/source_audit.PATH,dict(sources=[source(ws)]))
    assert cli.main(["evidence","sources","--workspace",str(ws)])==0
    result=json.loads(capsys.readouterr().out)
    blocks,error=mcp_server._call_tool("manage_evidence",dict(workspace=str(ws),action="sources",payload={}))
    assert not error and json.loads(blocks[0]["text"])["files"]==result["files"]
    (ws/"data/f.csv").write_bytes(b"broken")
    assert not evidence.run(ws,"sources",{})["ok"]


def test_semantic_and_transitive_changes(tmp_path):
    w=tmp_path
    p=w/"MODEL_DESIGN.json"
    p.write_text('{"a":1,"b":2}')
    def fp():return execution._fingerprints(w,[p.name],{})
    first=fp()
    p.write_text('{\n "b": 2, "a": 1 }')
    assert first==fp()
    p.write_text('{"a":2,"b":1}')
    assert first!=fp()
    for wrong in ('{"a":1,"a":2}','{"a":NaN}','{"a":1e500}'):
        p.write_text(wrong)
        with pytest.raises(ValueError):
            fp()
    for f in ("code/solve.py","code/utility.py","results/perf.json","RESULTS.md"):
        save(w/f,{"value":5})
    spec=dict(intake={})
    state={"tasks":{"solve":{"extra":["code/solve.py","results/perf.json"]}}}
    rule=dict(id="solve",outputs=["RESULTS.md"])
    files=execution._gather(w,rule,spec,state)
    assert "code/utility.py" in files
    save(w/"results/layout_later.json",dict(total=5))
    old=execution._fingerprints(w,files,{})
    save(w/"code/utility.py",{"value":-5})
    assert execution._fingerprints(w,files,{})!=old


def test_compatible_aliases_and_disagreement(tmp_path):
    p=tmp_path/"results/sensitivity.json"
    row=dict(parameter_id="m",nominal=2,response_low=-3,response_high=4)
    save(p,dict(ranked_parameters=[row]))
    assert checks._sensitivity(tmp_path,False)["tested"]==["m"]
    save(p,dict(ranked_parameters=[dict(row,y_high=-2)]))
    with pytest.raises(ValueError):
        checks._sensitivity(tmp_path,False)


@pytest.mark.parametrize("sign", [1,-1])
def test_tie_envelope_never_selects_on_holdout(sign):
    p=copy.deepcopy(research_checks.examples()["decision_stress"])
    p.update(kind="decision_stress",direction="min" if sign==1 else "max")
    for r in p["scenarios"]:
        r["values"]={k:v*sign for k,v in r["values"].items()}
    p["training_ties"]=[dict(action="y",selected="left",rule="lower feasible minimizer",
        options=dict(left=dict(fit=sign,heldout=8*sign),right=dict(fit=sign,heldout=2*sign),
                     ineligible=dict(fit=3*sign,heldout=-10*sign)))]
    result=research_checks.check(p)
    assert "training_tie_reversal" in result["limits"]
    assert result["training_ties"][0]["advantage"]==[-3,3]
    assert result["training_ties"][0]["selected"]=="left"
    p["training_ties"][0]["selected"]="ineligible"
    with pytest.raises(ValueError):
        research_checks.check(p)


def test_roles_and_artifacts_on_cli_mcp(tmp_path,capsys):
    from mathagent_kit import experiments
    schema=next(t["inputSchema"]["properties"]["model_role"] for t in mcp_server.TOOLS
                if "model_role" in t["inputSchema"].get("properties",{}))
    assert set(schema["enum"])==set(experiments._VALID_ROLES)
    for i in ("run.json","cal.json"):
        save(tmp_path/i,dict(value=2))
    for role in ("observation","scenario","diagnostic"):
        assert cli.main(["exp","log","q1",role,"test","--metrics",'{"value":2}',
                         "--artifact","run.json","--artifact","cal.json","--json","--workspace",str(tmp_path)])==0
        assert json.loads(capsys.readouterr().out)["ok"]
        run=experiments.list_experiments(tmp_path)["items"][-1]
        assert run["model_role"]==role and run["artifacts"]==["run.json","cal.json"]


@pytest.mark.parametrize("options", [
    {"subproblem_plans":{"q1":{"solver":"python"}}},
    {"subproblem_plans":{"q1":{"paradigm":"description"},"q2":{"solver":"python"}}},
    {"baseline_strategy":"strict_arena"},
    {"validation_plan":"cv_and_diagnostics"},
])
def test_partial_overrides_preserve_other_research_decisions(tmp_path,options):
    from mathagent_kit import inquiry
    raw=make_confirmed_intake(data_source="none",problem_scope="1,2",extra=options)
    assert workspace.init_workspace(tmp_path,intake=raw,copy_utils=False)["ok"]
    a=checks.read_json(tmp_path/".mh/writing_spec.json")["intake"]
    assert all(inquiry.adaptive(a,q) for q in ("q1","q2"))
    tasks=execution.run(tmp_path,"status")["tasks"]
    assert "MODEL_DESIGN.json" in tasks["modeling"]["outputs"]
    if "validation_plan" not in options:
        assert not tasks["validation"]["required_keys"]
    if "baseline_strategy" in options:
        assert "EXPERIMENT_LEDGER.jsonl" in tasks["code"]["outputs"]


def test_fixed_validation_under_adaptive_baselines_requires_per_question_only(tmp_path):
    from mathagent_kit import execution_policy
    from test_adaptive_research import setup_study
    ex=setup_study(tmp_path)
    spec={"intake":dict(confirmed=True,research_protocol="adaptive",problem_scope="1",
                validation_plan="cv_and_diagnostics",baseline_strategy="adaptive",data_source="none")}
    save(tmp_path/".mh/writing_spec.json",spec)
    task=execution_policy.plan(spec,{})["tasks"]["validation"]
    assert evidence.run(tmp_path,"design",{"register":True})["ok"]
    for item in ex["verify"]:
        assert evidence.run(tmp_path,"verify",item)["ok"]
    v=ex["validation"]
    metrics=dict(spatial_holdout={"mae":2},diagnostics={"residual":0.1})
    doc=tmp_path/"results/validation.json"
    save(doc,dict(v,**metrics))
    with pytest.raises(ValueError,match="cv_and_diagnostics"):
        checks.verify(tmp_path,spec,task,task["outputs"])
    v["subproblems"]["q1"].update(metrics)
    save(doc,v)
    assert checks.verify(tmp_path,spec,task,task["outputs"])["research"]["q1"]["complete"]
    del v["subproblems"]["q1"]["diagnostics"]
    save(doc,v)
    with pytest.raises(ValueError,match="cv_and_diagnostics"):
        checks.verify(tmp_path,spec,task,task["outputs"])


def test_support_paths_do_not_require_copying_scenario(tmp_path):
    from mathagent_kit import submission
    save(tmp_path/"support/inputs/factors.json",{"rho":0.3})
    save(tmp_path/"root.json",{"rho":0.4})
    (tmp_path/"README.md").write_text("Run python code/model.py for a stress analysis.",encoding="utf8")
    (tmp_path/"code").mkdir()
    (tmp_path/"code/model.py").write_text("print('analysis')",encoding="utf8")
    files=["support/inputs/factors.json","root.json","README.md"]
    package=submission.build(tmp_path,dict(files=files,output=r"support\inputs.v1.zip"))
    assert package["ok"] and package["path"]=="support/inputs.v1.zip"
    with zipfile.ZipFile(tmp_path/package["path"]) as f:
        assert set(files)<=set(f.namelist())
    for name in ("../archive.zip","support/../archive.zip",".mh/archive.zip","data/archive.zip",package["path"]):
        with pytest.raises(ValueError):
            submission.build(tmp_path,dict(files=files,output=name))


def test_local_rule_files_include_inert_web_archives(tmp_path):
    page=tmp_path/"rules.HTM"
    page.write_text("<html>Updated language requirements<script>throw Error()</script></html>")
    text=tmp_path/"policy.md"
    text.write_text("Use the local rules as evidence.")
    options=make_confirmed_intake(data_source="none",extra=dict(rules_documents=[str(page),str(text)]))
    intake_doc=intake.describe_intake(options)
    assert intake_doc["ready"],intake_doc["errors"]
    spec={"intake":intake_doc["answers"]}
    original=execution._reference_hash(spec,"analysis")
    page.write_text("<p>Revised after confirmation.</p>")
    assert execution._reference_hash(spec,"analysis")!=original
    page.unlink()
    with pytest.raises(ValueError):
        execution._reference_hash(spec,"analysis")
    for invalid in ([str(text),str(text)],["https://example.org/rules.html"]):
        assert not intake.describe_intake(dict(options,rules_documents=invalid))["ready"]

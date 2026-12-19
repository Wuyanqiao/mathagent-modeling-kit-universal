"""Startup, execution and host contracts. Use local temporary workspaces throughout."""
import json
from pathlib import Path

import pytest
from kit_test_support import make_confirmed_intake, KIT_ROOT
from mathagent_kit import (cli, evidence, execution, execution_checks, intake, interfaces,
                            mcp_server, modeling_kb, registry, workspace)


def config(**options):
    return make_confirmed_intake(data_source="none", extra=options)


def project(ws, **options):
    result = workspace.init_workspace(ws,intake=config(**options),copy_utils=False)
    assert result["ok"],result.get("error")
    return ws


def rpc(name, **options):
    blocks, err = mcp_server._call_tool(name,options)
    doc = json.loads(blocks[0]["text"])
    assert not err,doc.get("error")
    return doc


def test_every_entry_and_interface(tmp_path,monkeypatch,capsys):
    monkeypatch.chdir(tmp_path)
    report = interfaces.check()
    assert report["ok"] and not report["missing"],report
    assert report["startup_fields"]==len(registry.questions())
    assert len(set(q["key"] for q in registry.questions())) == report["startup_fields"]
    for section in registry.SECTIONS:
        data=registry.browse(section,limit=100)
        assert data["ok"] and data["items"]
        assert all(k in data["items"][0] for k in ("name","scenario","acceptance","parameters","network","authorization","available"))
    assert cli.main(["intake","--control-mode","expert","--figure-palette","ocean","--max-parallel","2","--json"])==0
    doc=json.loads(capsys.readouterr().out)
    assert doc["answers"]["max_parallel"]==2 and doc["confirmation"]["mode"]=="expert"
    assert rpc("get_startup_checklist")["confirmation"]["ask_next"]==["control_mode"]
    assert rpc("browse_capabilities",section="algorithms")["total"]==32
    assert "palette_audit" in rpc("inspect_visual",palette="ocean")
    assert not list(tmp_path.iterdir())


def test_registry_catches_missing_host_parameter(monkeypatch):
    entry=next(t for t in mcp_server.TOOLS if t["name"]=="init_workspace")
    monkeypatch.delitem(entry["inputSchema"]["properties"]["intake"]["properties"],"model_depth")
    assert "init_workspace: model_depth" in interfaces.check()["missing"]


def test_recommendations_are_scoped_and_sources_survive_round_trip(tmp_path):
    draft={"control_mode":"grouped","accepted_groups":["modeling_and_validation"],"model_preference":"classic"}
    r=intake.describe_intake(draft)
    assert "model_depth" not in r["missing"] and "data_source" in r["missing"]
    assert "figure_palette" not in r["answers"]
    assert not intake.describe_intake({"control_mode":"recommended","confirmed":True})["ready"]
    r=intake.describe_intake(config(**draft))
    assert r["ready"],r["errors"]
    ws=tmp_path/"project"
    assert workspace.init_workspace(ws,intake=r["answers"],copy_utils=False)["ok"]
    plan=json.loads((ws/".mh/confirmed_plan.json").read_text(encoding="utf8"))
    assert plan["origins"]["model_depth"]=="recommended"
    assert plan["origins"]["model_preference"]=="explicit"
    assert plan["origins"]["lang"]=="contest_rule"
    assert plan["deferred_decisions"] and (ws/".mh/confirmed_plan.md").is_file()
    assert len(r["groups"])==8


def test_history_excludes_authorizations_and_comparison_targets(tmp_path):
    ws=project(tmp_path/"prior",figure_palette="ocean",ai_diagram_opt_in="external_if_configured",
               reviewer_mode="external_if_configured",figures={"fig_q":{"variants":3}})
    res=intake.describe_intake({"control_mode":"history","history_from":str(ws),"title":"本次任务"})
    assert res["answers"]["figure_palette"]=="ocean"
    assert res["confirmation"]["origins"]["figure_palette"]=="history"
    assert res["confirmation"]["history_diff"]["title"]["current"]=="本次任务"
    for field in ("ai_diagram_opt_in","reviewer_mode","figures","data_source","preset","confirmed"):
        assert field in res["missing"]
    assert not res["ready"]


@pytest.mark.parametrize("options",[
    {"control_mode":"history"},{"deadline":"2028-03-04T09:00"},{"max_parallel":False},
    {"budget_minutes":-1},{"method_ids":["fiction"]},{"algorithm_ids":["fake"]},
    {"writing_style":"reference"},{"writing_style":"mcm_report"},{"paper_sections":["a","a"]},
    {"accepted_groups":["unknown"]},{"accepted_fields":["title"]},{"default_variants":3},
    {"figures":{"fig_q":{"variants":3,"types":["a","b"]}}},
])
def test_invalid_startup_blocks_every_write(tmp_path,options):
    assert not workspace.init_workspace(tmp_path/"new",intake=config(**options))["ok"]
    assert not (tmp_path/"new").exists()


def test_host_roundtrip_preserves_unequal_counts_and_selected_methods(tmp_path,capsys):
    figs={"fig_q1":{"variants":3,"types":["折线图","分组柱状图","点图"]},
          "fig_q2":{"variants":2,"types":["相关矩阵热图","气泡热图"]},
          "fig_q3":{"variants":1,"types":["预测区间折线图"]}}
    ws=project(tmp_path/"group",figures=figs,method_ids=["fc_arima"],algorithm_ids=["eval_weights.entropy_weights"])
    result=rpc("plan_figure_pack",workspace=str(ws),figure_name="fig_q1",query="趋势")
    assert result["rendering_plan"]["figure_variants"]==3
    assert cli.main(["figure","recommend","趋势","--workspace",str(ws),"--figure-name","fig_q2","--json"])==0
    result=json.loads(capsys.readouterr().out)
    assert result["rendering_plan"]["figure_variants"]==2,result
    saved=json.loads((ws/".mh/figure_plan.json").read_text(encoding="utf8"))
    assert saved["figures"]==figs
    assert "fig_q2" in (ws/"AGENTS.md").read_text(encoding="utf8")
    model=modeling_kb.recommend_modeling_methods("预测",workspace=ws)
    assert model["primary_candidates"][0]["id"]=="fc_arima"
    assert "eval_weights.entropy_weights" in model["matched_algorithm_specs"][0]["id"]
    assert not (ws/"figures/_variants").exists()


def test_approval_takeover_and_invalidation(tmp_path):
    ws=project(tmp_path/"01",subagent_mode="off",sensitivity_mode="global_sobol_mc")
    def call(action,**payload):
        return execution.run(ws,action,payload)
    assert call("status")["ready"]==["analysis"]
    assert not call("claim",task="modeling",owner="modeler")["ok"]
    assert not call("claim",task="analysis",owner="x",outputs=["../wrong"])["ok"]
    first=call("claim",task="analysis",owner="agent1")
    assert first["ok"] and not call("claim",task="analysis",owner="agent2")["ok"]
    assert call("handoff",reason="quota")["ok"]
    second=call("takeover",task="analysis",owner="agent2",previous_lease=first["lease"],reason="quota")
    assert second["ok"] and first["lease"]!=second["lease"]
    assert not call("complete",task="analysis",owner="agent1",lease=first["lease"])["ok"]
    (ws/"PROBLEM_ANALYSIS.md").write_text("审题结果",encoding="utf8")
    graph=ws/"SUBPROBLEM_DAG.json"
    graph.write_text(json.dumps({"subproblems":[{"id":"q1"},{"id":"q2","depends_on":["q1"]}]}))
    done=call("complete",task="analysis",owner="agent2",lease=second["lease"])
    assert done["ok"] and done["status"]=="awaiting_approval" and not done["ready"],done
    assert not call("approve",task="analysis",confirmed=False,rationale="no")["ok"]
    assert call("approve",task="analysis",confirmed=True,rationale="审题已核对")["ok"]
    resume=call("resume")
    assert resume["ready"]==["modeling"] and resume["budget"]["max_parallel"]==1
    assert "solve.q1" in resume["tasks"]["solve.q2"]["depends_on"]
    audit=call("audit")
    assert not audit["ok"] and audit["requirements"]["sensitivity_mode"]["task"]=="sensitivity"
    assert "sobol" in audit["tasks"]["sensitivity"]["acceptance"]
    assert len(list((ws/".mh/checkpoints").glob("*.json")))>=5
    (ws/"PROBLEM_ANALYSIS.md").write_text("修改",encoding="utf8")
    assert call("resume")["tasks"]["analysis"]["status"]=="stale"
    assert call("status")["ready"]==["analysis"]


def test_budget_and_evidence_boundaries(tmp_path):
    ws=project(tmp_path/"limited",deadline="2020-01-01T00:00:00+08:00")
    view=rpc("manage_execution",workspace=str(ws),action="status")
    assert view["budget"]["exhausted"] and not view["ready"]
    assert not execution.run(ws,"claim",{"owner":"A","task":"analysis"})["ok"]
    with pytest.raises(ValueError):
        execution_checks.check_evidence(ws,json.loads((ws/".mh/writing_spec.json").read_text(encoding="utf8")))
    assert "compare" in rpc("manage_evidence",workspace=str(ws),action="help")["actions"]


def test_tampering_does_not_grant_work(tmp_path):
    ws=project(tmp_path/"tamper")
    record=ws/".mh/writing_spec.json"
    raw=json.loads(record.read_text(encoding="utf8"))
    raw["intake"]["reviewer_mode"]="external_if_configured"
    record.write_text(json.dumps(raw))
    assert not execution.run(ws,"initialize")["ok"]
    assert not execution.run(ws,"claim",{"task":"analysis","owner":"A"})["ok"]


def test_recovery_resets_writers_and_skips_broken_checkpoint(tmp_path):
    ws = project(tmp_path/"lost")
    old = execution.run(ws, "claim", {"owner": "first", "task": "analysis"})
    assert old["ok"]
    assert execution.run(ws, "handoff", {"reason": "timeout"})["ok"]
    checkpoints = sorted((ws/".mh/checkpoints").glob("*.json"))
    checkpoints[-1].write_text("{", encoding="utf8")
    state = ws/".mh/state.json"
    state.write_text("{}", encoding="utf8")
    assert not execution.run(ws, "status")["ok"]
    view = execution.run(ws, "resume")
    assert view["recovered_from"].endswith(checkpoints[-2].name)
    assert view["ready"] == ["analysis"] and view["revision"] > int(checkpoints[-1].stem)
    assert checkpoints[-1].read_text() == "{"
    assert not execution.run(ws, "complete", {"owner":"first", "lease":old["lease"], "task":"analysis"})["ok"]
    state.unlink()
    assert not execution.run(ws, "initialize")["ok"]
    assert execution.run(ws, "resume")["ok"]


def test_parallel_jobs_cannot_claim_overlapping_outputs(tmp_path, monkeypatch):
    ws = project(tmp_path/"parallel", subagent_mode="parallel", max_parallel=2,
                 baseline_strategy="strict_arena", validation_plan="cv_and_diagnostics",
                 risk_and_sanity="strict_both", decision_checkpoints="milestone_summary", run_mode="auto")
    graph = {"subproblems":[{"id":"q1"},{"id":"q2"},{"id":"q3","depends_on":["q2"]}]}
    (ws/"SUBPROBLEM_DAG.json").write_text(json.dumps(graph))
    check = execution_checks.verify
    # Isolate scheduler policy from the separate mathematical validation tests.
    def verify(ws, spec, task, files):
        return {"gate":"pass"} if task["id"] == "modeling" else check(ws, spec, task, files)
    monkeypatch.setattr(execution_checks, "verify", verify)
    for task, path in [("analysis","PROBLEM_ANALYSIS.md"), ("modeling","MODELING_REPORT.md")]:
        args = dict(task=task, owner="main")
        ticket = execution.run(ws, "claim", args)
        assert ticket["ok"], ticket
        (ws/path).write_text("verified", encoding="utf8")
        res = execution.run(ws, "complete", dict(args, lease=ticket["lease"]))
        assert res["ok"], res
    assert set(res["ready"]) == {"solve.q1", "solve.q2"}
    def claim(task, fname):
        return execution.run(ws, "claim", dict(task=task, owner=task, outputs=[fname]))
    ticket = claim("solve.q1","code/a.py")
    assert ticket["ok"], ticket
    assert not claim("solve.q2","code/A.py")["ok"]
    assert not claim("solve.q2","code")["ok"]
    assert not claim("solve.q2","MODELING_REPORT.md")["ok"]
    assert not claim("solve.q3","code/c.py")["ok"]
    assert claim("solve.q2","code/b.py")["ok"]
    assert not execution.run(ws,"status")["ready"]


def test_global_sensitivity_requires_real_indices_and_mc(tmp_path):
    ws = project(tmp_path/"sensitivity", sensitivity_mode="global_sobol_mc")
    path = ws/"results/sensitivity.json"
    path.parent.mkdir(exist_ok=True)
    row = {"parameter":"alpha","base_value":1,"y_low":0.1,"y_high":2}
    report = {"oat":{"ranked_parameters":[row]}}
    path.write_text(json.dumps(report))
    with pytest.raises(ValueError, match="Sobol"):
        execution_checks._sensitivity(ws, True)
    report["sobol"] = {"n_base":2048, "indices":[{"parameter":"alpha","S1":0.89,"ST":0.95}]}
    path.write_text(json.dumps(report))
    with pytest.raises(ValueError, match="ci_95"):
        execution_checks._sensitivity(ws, True)
    report["mc"] = {"n_samples":4096, "mean":1.1, "std":0.1, "ci_95":[0.9,1.3]}
    path.write_text(json.dumps(report))
    assert execution_checks._sensitivity(ws, True)["tested"] == ["alpha"]


def test_bad_inspection_returns_json(tmp_path, capsys):
    args = tmp_path/"args.json"
    args.write_text('{"typo": 1}')
    assert cli.main(["figure", "inspect", "--payload", str(args)]) == 1
    assert "typo" in json.loads(capsys.readouterr().out)["error"]


@pytest.mark.parametrize("mode,trace,owner", [
    ("compile_and_compliance","strict_plus_deliverables_audit","compile"),
    ("compile_and_compliance","strict_l1_l4","compile"),
    ("preset_auto","strict_plus_deliverables_audit","delivery"),
])
def test_delivery_manifest_has_one_owner_before_first_required_check(tmp_path, mode, trace, owner):
    ws = project(tmp_path / "manifest", compile_mode=mode, claim_trace=trace)
    tasks = execution.run(ws, "status")["tasks"]
    assert [k for k, r in tasks.items() if "DELIVERABLES.json" in r["outputs"]] == [owner]


def test_template_does_not_block_earlier_figure_stage(tmp_path, monkeypatch):
    ws = project(tmp_path / "template", impact_audit="continuous_strict")
    spec = json.loads((ws/".mh/writing_spec.json").read_text(encoding="utf8"))
    tasks = execution.run(ws, "status")["tasks"]
    checks = []
    monkeypatch.setattr(execution_checks.gates, "run_gate",
                        lambda *args: {"passed":True, "summary":"ok", "checks":[]})
    monkeypatch.setattr(execution_checks, "_impact", lambda ws, mode: checks.append(mode))
    execution_checks.verify(ws, spec, tasks["figures"], [])
    assert checks == ["snapshot"]
    checks.clear()
    execution_checks.verify(ws, spec, tasks["writing"], [])
    assert checks == ["consistency","snapshot"]


def test_control_questions_are_not_lost_when_no_registry_row_matches():
    draft = rpc("get_startup_checklist", answers={"control_mode": "history"})
    assert draft["confirmation"]["ask_next"] == ["history_from"]
    ready = config()
    ready["confirmed"] = False
    final = rpc("get_startup_checklist", answers=ready)
    assert final["missing"] == ["confirmed"] and not final["ready"]
    assert final["confirmation"]["ask_next"] == ["confirmed"]
    invalid = intake.describe_intake({**ready, "forbidden_field": "test"})
    assert not invalid["ok"] and "confirmed" not in invalid["confirmation"]["ask_next"]
    assert not rpc("get_startup_checklist", answers=config())["confirmation"]["ask_next"]

"""Offline regressions from reported workflow failures, using only constructed inputs."""
import json
import math
from pathlib import Path

import pytest

from mathagent_kit import cli, config, diagnostics, domain_checks, evidence, intake, mcp_server, registry


def interview(**answers):
    blocks, failed = mcp_server._call_tool("get_startup_checklist", {"answers":answers,"summary":True})
    assert not failed
    return json.loads(blocks[0]["text"])


def test_small_interview_with_local_sheet_and_csv(tmp_path, capsys):
    import openpyxl
    private = "样本甲不应出现在问卷"
    raw = "时间,数值,标识\n2025-01-02,3,"+private+"\n2025-01-03,,乙\n2025-01-05,NA,丙"
    path = tmp_path/"series.csv"
    path.write_bytes(raw.encode("gb18030"))
    sheet = openpyxl.Workbook()
    sheet.active.append(["x","score"])
    sheet.active.append([1,"=1+2"])
    sheet.save(tmp_path/"status.xlsx")
    before = {f:f.read_bytes() for f in tmp_path.iterdir()}
    base = dict(preset="cumcm",title="独立样例",problem_scope="all",
                data_source=str(tmp_path),control_mode="recommended")
    doc = interview(**base)
    assert not doc["ready"] and doc["confirmation"]["ask_next"] == ["accepted_groups"]
    assert private not in json.dumps(doc,ensure_ascii=False)
    profile = doc["confirmation"]["preflight"]["data_profile"]
    csv, excel = profile["tables"]
    assert csv["encoding"] == "gb18030" and csv["sampled_rows"]==3
    assert csv["columns"][0]["irregular"]
    assert csv["columns"][1]["types"] == {"blank":1,"missing_marker":1,"numeric":1}
    assert excel["sheets"][0]["columns"][1]["types"] == {"formula":1}
    assert {f:f.read_bytes() for f in tmp_path.iterdir()} == before
    assert cli.main(["intake","--summary"]) == 0
    assert json.loads(capsys.readouterr().out) == interview()
    assert len(json.dumps(interview(),ensure_ascii=False).encode()) < 4000
    assert interview(**base,use_defaults=True)["confirmation"]["ask_next"]==["confirmed"]
    assert not interview(**base,use_defaults=True)["ready"]


def test_invalid_and_partial_files_are_not_consent(tmp_path):
    (tmp_path/"a.xlsx").write_bytes(b"not a workbook")
    (tmp_path/"b.csv").write_text("x\n"+"2\n"*800)
    doc = interview(control_mode="grouped",data_source=str(tmp_path))
    tables = doc["confirmation"]["preflight"]["data_profile"]["tables"]
    assert tables[0]["status"]=="manual_review"
    assert tables[1]["sampled_rows"]==200 and tables[1]["truncated"]
    assert "confirmed" not in doc["confirmation"]["ask_next"]
    assert not doc["ready"]


@pytest.mark.parametrize("kind", diagnostics.KINDS)
def test_checks_are_reachable_and_bound_to_bytes(tmp_path, kind):
    doc = interview(control_mode="recommended",title="同步",preset="cumcm",data_source="none",
                    problem_scope="1",subproblem_plans={"q1":{"validation":kind}},use_defaults=True)
    assert doc["ok"] and doc["answers"]["subproblem_plans"]["q1"]["validation"] == kind
    (tmp_path/".mh").mkdir()
    (tmp_path/".mh/writing_spec.json").write_text('{"intake":{"confirmed":true,"deliverables":["code"]}}')
    data = evidence.run(tmp_path,"help")["verification_inputs"][kind]
    file = tmp_path/"source.json"
    file.write_text(json.dumps(data))
    result = evidence.run(tmp_path,"verify",dict(id="check",subproblem="q1",path="source.json"))
    assert result["ok"],result
    assert domain_checks.check(data)["ok"]
    file.write_text("{}")
    audit = evidence.run(tmp_path, "trace", {"id":"check"})
    assert not audit["ok"] and audit["stale"] == ["check"]


def test_distinguish_grid_points_from_coverage_and_unknown():
    base=diagnostics.examples()["rectangle_coverage"]
    assert domain_checks.check(base)["status"]=="covered"
    failed=domain_checks.check(dict(base,disks=[[0,0,.1],[2,0,.1],[0,1,.1],[2,1,.1]]))
    assert not failed["ok"] and failed["witness"]==["1","1/2"]
    unknown=domain_checks.check(dict(base,max_depth=0))
    assert not unknown["ok"] and unknown["status"]=="inconclusive"


def test_convergence_is_not_an_order_declaration():
    base=diagnostics.examples()["mesh_refinement"]
    result=domain_checks.check(base)
    assert result["observed_orders"] == pytest.approx([2,2]) and result["extrapolated"]==10
    assert not domain_checks.check(dict(base, values=[11,10.5,10.25,10.125]))["ok"]
    assert not domain_checks.check(dict(base, values=[11,10.5,10.6,10.57]))["ok"]
    assert not domain_checks.check(dict(base,max_error=.001))["ok"]


def test_time_order_and_unfavourable_runs():
    base=diagnostics.examples()["paired_forecast"]
    bad=domain_checks.check(dict(base,available_until=[1,2,4,4]))
    assert not bad["ok"] and bad["invalid_rows"] == [2]
    weak=domain_checks.check(dict(base,predicted=[0]*4,baseline=[1]*4))
    assert weak["ok"] and len(weak["warnings"])>=2 and not weak["wins_against_both"]
    assert weak["mae"]["model"]>weak["mae"]["persistence"]


def test_setting_windows_path_twice_retains_literal_backslashes(tmp_path):
    target=tmp_path/"settings.toml"
    for value in (r"C:\tmp\old",r"D:\new\1\g<1>\test"):
        assert config.save_credential_section("runtime",{"path":value},config_file=target)["ok"]
        assert config.load_config(target)["runtime"]["path"]==value

    
def test_partial_proof_plan_does_not_exempt_other_questions():
    opts = dict(control_mode="recommended", title="命题", preset="cumcm", data_source="none",
                subproblem_plans={"1":{"validation":"proof", "baseline":"exempt", "reason":"证明不等式"}},
                use_defaults=True)
    assert interview(**opts, problem_scope="1")["answers"]["deliverables"]==["paper"]
    for scope in ("1,2", "all"):
        assert "code" in interview(**opts, problem_scope=scope)["answers"]["deliverables"]
    assert interview(**opts, problem_scope="1",deliverables=["paper","code"])["answers"]["deliverables"]==["paper","code"]


def test_code_gate_reports_formula_failure_before_writing(tmp_path):
    from mathagent_kit import gates
    (tmp_path/".mh").mkdir()
    (tmp_path/".mh/writing_spec.json").write_text(
        '{"intake":{"confirmed":true,"deliverables":["code"]}}')
    (tmp_path/"code").mkdir()
    source = evidence.run(tmp_path, "help")["formula_probe"]
    (tmp_path/"PROBLEM_FACTS.json").write_text(json.dumps(source["PROBLEM_FACTS.json"]))
    (tmp_path/"results").mkdir()
    probes = source["results/coefficients.json"]
    probes[0]["actual"] = 0.1
    (tmp_path/"results/coefficients.json").write_text(json.dumps(probes))
    report = gates.run_gate("code",tmp_path)
    check = next(c for c in report["checks"] if c["name"]=="research_integrity")
    assert not report["passed"] and check["status"]=="fail"
    assert "formula_output_conflict" in {x["code"] for x in check["findings"]}


def test_task_routes_advertise_local_instructions():
    from mathagent_kit import routing
    routes = {row["id"]: row["parameters"] for row in registry.browse("routes")["items"]}
    for key in ("solve","analysis","review","full"):
        assert "references/verification.md" in routes[key]["guides"]
    assert "references/tikz.md" in routes["diagram"]["guides"]
    for route in routes.values():
        assert all((routing.entry_dir()/p).is_file() for p in route["guides"])

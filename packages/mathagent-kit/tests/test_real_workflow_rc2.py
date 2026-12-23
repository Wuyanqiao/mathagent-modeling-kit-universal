"""End-to-end acceptance of declared outputs using temporary synthetic fixtures only."""
import json
import os
import zipfile

import pytest

from mathagent_kit import decisions, evidence, execution, execution_checks as checks, execution_policy, experiments, submission


def write(ws, name, doc):
    path = ws / name
    path.parent.mkdir(exist_ok=True, parents=True)
    path.write_text(doc if isinstance(doc, str) else json.dumps(doc), encoding="utf-8")
    return path


def simulation(ws, *, mode, source, structured=True):
    plans = {"q1": {"validation": "simulation", "baseline": "exempt", "reason": "replay only"}}
    spec = {"intake": {"confirmed": True, "deliverables": ["code"], "simulation_mode": mode,
                       "subproblem_plans": plans}}
    write(ws, ".mh/writing_spec.json", spec)
    write(ws, "results/validation.json", {"subproblems": {"q1": {"source": source}}})
    cases = [{"case_id": "a", "success": True}, {"case_id": "b", "success": False}]
    doc = {"kind": "simulation", "episodes": cases, "reported_rate": .5, "source": source}
    write(ws, "results/check.json", doc)
    name = "logs/receipt.jsonl" if structured else "logs/raw.log"
    log = "\n".join(json.dumps(dict(c, receipt_id="r-" + c["case_id"])) for c in cases)
    write(ws, name, log if structured else "run 36, a = pass, b = fail")
    payload = {"id": "check", "subproblem": "q1", "path": "results/check.json", "inputs": [name]}
    rec = evidence.run(ws, "verify", payload)
    assert rec["ok"], rec
    task = execution_policy.plan(spec, {})["tasks"]["validation"]
    return spec, task, name, payload


@pytest.mark.parametrize("mode", ["official", "archived"])
def test_local_logs_never_satisfy_a_platform_request(tmp_path, mode):
    ws = tmp_path.resolve()
    spec, task, _, _ = simulation(ws, mode=mode, source="local")
    with pytest.raises(ValueError, match="missing_official_simulation"):
        checks.verify(ws, spec, task, task["outputs"])
    review = evidence.run(ws, "audit")
    assert not review["ok"] and not review["simulation"]["verified"], review


def test_archived_traces_must_stay_current_and_complete(tmp_path):
    ws = tmp_path.resolve()
    spec, task, name, _ = simulation(ws, mode="archived", source="official")
    checked = checks.verify(ws, spec, task, task["outputs"])
    assert checked["simulation"]["verified"] == ["q1"]
    model = {"tasks": {"validation": {**task, "depends_on": []}}}
    state = {"tasks": {"validation": dict(contract=task["contract"], status="done", verified_at="now",
                                         files=execution._fingerprints(ws, task["outputs"], {}), checks=checked)}}
    execution._refresh(ws, spec, state, model)
    assert state["tasks"]["validation"]["status"] == "done"
    audit = evidence.run(ws, "audit")
    assert audit["ok"] and audit["simulation"]["logs"] == [name], audit
    # Dropping unsuccessful cases changes the denominator and invalidates the record.
    write(ws, name, (ws / name).read_text().splitlines()[0])
    execution._refresh(ws, spec, state, model)
    assert state["tasks"]["validation"]["status"] == "stale"
    assert not evidence.run(ws, "audit")["ok"]
    with pytest.raises(ValueError, match="missing_official_simulation"):
        checks.verify(ws, spec, task, task["outputs"])


def test_native_log_requires_user_review_bound_to_its_contents(tmp_path):
    ws = tmp_path.resolve()
    spec, task, name, payload = simulation(ws, mode="official", source="official", structured=False)
    report = evidence.run(ws, "audit")
    row = next(f for f in report["findings"] if f["code"] == "manual_log_review")
    assert row["manual_logs"] == [name] and not report["ok"]
    decision_id = row["decision_id"]
    assert decisions.record_decision(ws, decision_id, "verified", actor="agent", rationale="unchecked")["ok"]
    with pytest.raises(ValueError, match="manual_log_review"):
        checks.verify(ws, spec, task, task["outputs"])
    assert decisions.record_decision(ws, decision_id, "verified", actor="user", rationale="Reviewed run 36, both cases")["ok"]
    assert checks.verify(ws, spec, task, task["outputs"])["simulation"]["verified"] == ["q1"]
    write(ws, name, "run 37, a = pass, b = fail")
    changed = evidence.run(ws, "verify", dict(payload, replace=True))
    assert changed["ok"], changed
    with pytest.raises(ValueError, match="manual_log_review"):
        checks.verify(ws, spec, task, task["outputs"])


def test_submission_workbooks_and_support_zip(tmp_path):
    from openpyxl import Workbook
    ws = tmp_path.resolve()
    spec = {"intake": {"submission_files": ["answer.xlsx"], "deliverables": ["submission_data", "support_zip"]}}
    name = "submission/answer.xlsx"
    def issues():
        return {i["code"] for i in submission.audit_outputs(ws, spec, logs=["logs/platform.log"])}
    assert issues() == {"missing_submission_file", "missing_support_zip"}
    path = write(ws, name, "bogus xlsx")
    assert "invalid_workbook" in issues()
    book = Workbook()
    book.save(path)
    assert "invalid_workbook" in issues()
    book.active.append(["id", "value"])
    book.save(path)
    write(ws, "data/answer.xlsx", "").write_bytes(path.read_bytes())
    assert "unchanged_template" in issues()
    book.active.append(["001", "#REF!"])
    book.save(path)
    assert "invalid_workbook" in issues()
    book.active["B2"] = 2.5
    book.save(path)
    write(ws, "README.md", "python code/solve.py")
    write(ws, "code/solve.py", "from _utils.core import solve\n")
    write(ws, "_utils/core.py", "from _utils.constants import x\ndef solve(): return x")
    write(ws, "_utils/constants.py", "x = 2.5")
    log = write(ws, "logs/platform.log", "user-approved raw receipt")
    request = {"files": ["README.md", name, "data/answer.xlsx"]}
    result = submission.build(ws, request)
    assert result["ok"] and "_utils/constants.py" in result["files"]
    assert issues() == {"missing_protocol_log"}
    request["files"].append("logs/platform.log")
    assert submission.build(ws, dict(request, replace=True))["ok"]
    assert not issues()
    write(ws, "code/extra/report.py", "print('report')")
    missing = submission.audit_outputs(ws, spec, scripts=["code/extra/report.py"])
    assert {row["code"] for row in missing} == {"missing_verified_script"}
    log.write_text("another run", encoding="utf-8")
    assert "missing_protocol_log" in issues()
    book.active["B2"] = 2.6
    book.save(path)
    assert "stale_submission" in issues()
    spec["official_rules"] = {"max_support_mb": .0001}
    assert "support_zip_over_limit" in issues()
    write(ws, ".mh/writing_spec.json", spec)
    assert not submission.build(ws, dict(request, replace=True, max_mb=500))["ok"]
    assert zipfile.is_zipfile(ws / result["path"])


@pytest.mark.parametrize("mode,owner", [("compile_and_compliance", "compile"), ("compile_only", "delivery")])
def test_submission_files_owned_before_manifest_verification(mode, owner):
    spec = {"intake": {"confirmed": True, "compile_mode": mode, "submission_files": ["result1.xlsx"],
                       "claim_trace": "strict_plus_deliverables_audit", "deliverables": ["paper", "submission_data"]}}
    tasks = execution_policy.plan(spec, {})["tasks"]
    for path in ("submission/result1.xlsx", "DELIVERABLES.json"):
        assert [k for k, t in tasks.items() if path in t["outputs"]] == [owner]


def test_local_import_and_result_changes_invalidate_runs_and_older_finals(tmp_path):
    ws = tmp_path.resolve()
    write(ws, "code/solve.py", "from helper import solve\n")
    write(ws, "code/helper.py", "from models.core import coefficient\ndef solve(): return coefficient")
    write(ws, "code/models/core.py", "coefficient = 1")
    write(ws, "results/answer.json", {"answer": 1})
    for role, rid, loss in [("baseline", "b", 3), ("candidate", "x", 1), ("improved", "y", 2), ("ablation", "a", .5)]:
        rec = experiments.log_experiment(ws, "q1", role, rid, {"loss": loss}, run_id=rid,
                                         code_file="code/solve.py", artifacts=["results/answer.json"])
        assert rec["ok"] and "code/models/core.py" in rec["entry"]["dependency_sha256"]
    assert experiments.promote_experiment(ws, "y")["ok"]
    assert experiments.promote_experiment(ws, "x")["ok"]
    result = experiments.compare_subproblem(ws, "q1")
    assert result["recommended_winner"] == "x"
    assert [r["run_id"] for r in result["comparisons"] if r["model_role"] == "final"] == ["q1_final_from_x"]
    assert "a" in {r["run_id"] for r in result["comparisons"]}
    write(ws, "code/models/core.py", "coefficient = 2")
    assert not experiments.promote_experiment(ws, "y")["ok"]
    assert experiments.compare_subproblem(ws, "q1")["stale_runs"]["x"] == ["code/models/core.py"]
    write(ws, "code/models/core.py", "coefficient = 1")
    write(ws, "results/answer.json", {"answer": 2})
    assert experiments.compare_subproblem(ws, "q1")["stale_runs"]["b"] == ["results/answer.json"]


def test_multi_candidate_is_per_question_and_requires_feasibility(tmp_path):
    ws = tmp_path.resolve()
    plans = {"q1": {"baseline": "multi_candidate_arena"}, "q2": {"baseline": "strict_arena"}}
    spec = {"intake": {"confirmed": True, "deliverables": ["code"], "subproblem_plans": plans}}
    for sub in plans:
        for role, method, ok in [("baseline", "m1", True), ("improved", "m2", True), ("candidate", "m3", False)]:
            assert experiments.log_experiment(ws, sub, role, method, {"score": 1}, constraints_ok=ok)["ok"]
    task = dict(execution_policy.plan(spec, {})["tasks"]["code"], stage="")
    with pytest.raises(ValueError, match="q1"):
        checks.verify(ws, spec, task, task["outputs"])
    assert experiments.log_experiment(ws, "q1", "candidate", "m3", {"score": 2})["ok"]
    checks.verify(ws, spec, task, task["outputs"])


def test_explicit_pure_proofs_require_review_instead_of_fabricated_experiments(tmp_path):
    ws = tmp_path.resolve()
    plan = {"validation": "proof", "baseline": "exempt", "reason": "pure theorem"}
    spec = {"intake": {"confirmed": True, "problem_scope": "1", "data_source": "none",
                       "deliverables": ["paper"], "subproblem_plans": {"q1": plan}}}
    write(ws, ".mh/writing_spec.json", spec)
    tasks = execution_policy.plan(spec, {"q1": []})["tasks"]
    assert not {"code", "sensitivity", "figures"}.intersection(tasks)
    assert tasks["writing"]["depends_on"] == ["validation"]
    write(ws, "results/q1.json", {"statement": "x² >= 0", "proof": "product of two terms with the same sign"})
    write(ws, "RESULTS.md", "For real x, x² is nonnegative by the sign rule for products.")
    write(ws, "results/validation.json", {"subproblems": {"q1": {"proof": "checked sign rule", "boundary_cases": "x=0"}}})
    for key in ("solve.q1", "solve"):
        checks.verify(ws, spec, tasks[key], checks.gather(ws, tasks[key], spec))
    task = tasks["validation"]
    with pytest.raises(ValueError, match="missing_proof_review"):
        checks.verify(ws, spec, task, task["outputs"])
    for rid, path, parents in [("proof", "RESULTS.md", []), ("review", "results/validation.json", ["proof"])]:
        record = evidence.run(ws, "artifact", {"id": rid, "kind": "report", "path": path, "depends_on": parents})
        assert record["ok"], record
    checks.verify(ws, spec, task, task["outputs"])
    write(ws, "RESULTS.md", "changed claim")
    with pytest.raises(ValueError, match="missing_proof_review"):
        checks.verify(ws, spec, task, task["outputs"])
    for override in ({"problem_scope": "1,2"}, {"deliverables": ["code", "figures"]}):
        numeric = execution_policy.plan({"intake": {**spec["intake"], **override}}, {})
        assert "code" in numeric["tasks"]


def test_compiler_may_fix_layout_but_never_change_results_or_reuse_an_older_pdf(tmp_path, monkeypatch):
    ws = tmp_path.resolve()
    spec = {"intake": {"confirmed": True, "decision_checkpoints": "none"}}
    write(ws, ".mh/writing_spec.json", spec)
    source = write(ws, "paper/main.tex", "\\setlength{\\tabcolsep}{6pt}\nValue = 42\n")
    write(ws, "CLAIM_TRACE.md", "original")
    write(ws, "REVIEW.md", "verified")
    model = execution_policy.plan(spec, {})
    # Exercise real task ownership and fingerprinting while isolating external compilers.
    model["tasks"] = {k: model["tasks"][k] for k in ("writing", "review", "compile")}
    model["tasks"]["writing"]["depends_on"] = []
    state = {"tasks": {}}
    execution._align(state, model)
    monkeypatch.setattr(checks, "verify", lambda *args: {"gate": {"status": "pass"}})
    def begin(key):
        task = state["tasks"][key]
        task.update(status="running", lease="1", owner="worker", started_epoch=0, started_at="now",
                    attempts=1, history=[], inputs={}, extra=[])
    def complete(key):
        return execution._complete(ws, spec, state, model, key, {"lease": "1", "owner": "worker"}, "complete")
    for name in ("writing", "review"):
        begin(name)
        assert complete(name)["ok"]
    begin("compile")
    pdf = write(ws, "paper/main.pdf", "%PDF-1.4\n%%EOF")
    os.utime(pdf, (100, 100))
    source.write_text("\\small\n\\setlength{\\tabcolsep}{4pt}\nValue = 42\n")
    execution._refresh(ws, spec, state, model)
    assert state["tasks"]["review"]["status"] == "done"
    assert state["tasks"]["writing"]["layout_revisions"]
    assert "PDF" in complete("compile")["error"]
    begin("compile")
    pdf.touch()
    assert complete("compile")["ok"]
    begin("compile")
    source.write_text("\\small\n\\setlength{\\tabcolsep}{4pt}\nValue = 43\n")
    execution._refresh(ws, spec, state, model)
    assert state["tasks"]["writing"]["status"] == "stale"
    assert state["tasks"]["review"]["status"] == "stale"
    assert not complete("compile")["ok"]

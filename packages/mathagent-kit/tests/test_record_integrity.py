"""Regression tests for human approval, experiment provenance and numeric claims."""

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
for directory in (ROOT / "src", ROOT / "vendor" / "shared-scripts"):
    if str(directory) not in sys.path:
        sys.path.insert(0, str(directory))

import claim_trace_check
from mathagent_kit import decisions, experiments


def test_approval_tracks_the_exact_proposal(tmp_path):
    opts = [{"id": "a"}, {"id": "b"}]
    assert not decisions.record_decision(tmp_path, "d", "other", options=opts)["ok"]
    assert not decisions.propose_decision(tmp_path, "d", options=opts * 2)["ok"]
    assert not decisions.propose_decision(tmp_path, "d", options=opts, recommended="other")["ok"]
    assert not list(tmp_path.iterdir())
    proposal = dict(options=opts, question="Which model?")
    decisions.propose_decision(tmp_path, "d", **proposal)
    decisions.record_decision(tmp_path, "d", "b", rationale="first rationale", rejected_reasons={"a": "slow"})
    unchanged = decisions.propose_decision(tmp_path, "d", **proposal)["decision"]
    assert unchanged["chosen"] == "b"
    assert not decisions.record_decision(tmp_path, "d", "a", options=[{"id": "a"}])["ok"]
    revised = decisions.propose_decision(tmp_path, "d", options=opts, question="Which solver?")["decision"]
    assert revised["status"] == "pending" and revised["chosen"] is None
    assert not revised["rationale"] and not revised["rejected_reasons"]


def test_arena_uses_only_feasible_runs_and_preserves_direction(tmp_path):
    def log(role, score, rid="", feasible=True):
        return experiments.log_experiment(tmp_path, "q1", role, "m", {"score": score},
                                          run_id=rid, constraints_ok=feasible)

    log("improved", 80, "best")
    log("baseline", 100, "invalid", False)
    assert not experiments.compare_subproblem(tmp_path, "q1")["ok"]
    assert not experiments.promote_experiment(tmp_path, "best")["ok"]
    log("baseline", 70, "q1_candidate_004")
    assert log("candidate", 75)["entry"]["run_id"] == "q1_candidate_005"
    assert not log("candidate", 20, "best")["ok"]
    assert not log("candidate", float("nan"))["ok"]
    log("sensitivity", 99, "sweep")
    log("ablation", 95, "ablation")
    assert not experiments.promote_experiment(tmp_path, "sweep")["ok"]
    cmp = experiments.compare_subproblem(tmp_path, "q1", primary_metric="score", lower_is_better=False)
    assert cmp["recommended_winner"] == "best"
    promoted = experiments.promote_experiment(tmp_path, "best")
    assert promoted["arena"]["lower_is_better"] is False
    assert promoted["arena"]["recommended_winner"] == "best"
    before = (tmp_path / "EXPERIMENT_LEDGER.jsonl").read_bytes()
    assert not experiments.promote_experiment(tmp_path, "best")["ok"]
    assert (tmp_path / "EXPERIMENT_LEDGER.jsonl").read_bytes() == before


@pytest.mark.parametrize(("rid", "value", "key", "code"), [
    ("-", "1000", "score", "missing_run_id"),
    ("unknown", "1000", "score", "unknown_run_id"),
    ("result", "1000", "other", "unresolvable_result_key"),
    ("result", "1001.0", "score", "value_mismatch"),
    ("result", "NaN", "score", "invalid_claimed_value"),
])
def test_claim_requires_correct_run_and_value(tmp_path, rid, value, key, code):
    experiments.log_experiment(tmp_path, "q1", "baseline", "test", {"score": 1000}, run_id="result")
    (tmp_path / "figures" / "all_results.json").write_text('{"score":1000,"other":1000}')
    (tmp_path / "CLAIM_TRACE.md").write_text(
        f"| claim_id | claimed_value | run_id | result_key |\n| C1 | {value} | {rid} | {key} |\n"
    )
    result = claim_trace_check.verify_workspace_claims(tmp_path)
    assert code in {err["code"] for err in result["errors"]}


def test_duplicate_run_id_in_existing_ledger_is_ambiguous(tmp_path):
    ledger = tmp_path / "EXPERIMENT_LEDGER.jsonl"
    ledger.write_text('{"run_id":"same"}\n' * 2)
    result = claim_trace_check.verify_workspace_claims(tmp_path)
    assert result["errors"][0]["code"] == "duplicate_run_id"
    assert not experiments.promote_experiment(tmp_path, "same")["ok"]


def test_l4_checks_actual_sensitivity_evidence(tmp_path):
    params = {"parameters": [{"level": "L4", "name": "alpha", "sensitivity_tested": "false"}]}
    (tmp_path / "PARAMETER_SOURCES.json").write_text(json.dumps(params))
    results = tmp_path / "figures" / "all_results.json"
    results.parent.mkdir()
    results.write_text('{"alpha": 0.5, "note": "alpha", "sensitivity": {"alpha2": 1}}')
    result = claim_trace_check.verify_workspace_claims(tmp_path)
    assert result["parameter_errors"][0]["code"] == "l4_untested_sensitivity"
    results.write_text('{"sensitivity": {"indices": [{"parameter":"alpha", "S1":0.2}]}}')
    assert claim_trace_check.verify_workspace_claims(tmp_path)["ok"]

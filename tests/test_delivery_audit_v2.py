"""Cross-check the evidence graph against the exact confirmed questions and figures."""
import json

import pytest

from kit_test_support import KIT_ROOT
from mathagent_kit import evidence, execution_checks, experiments


def write(ws, name, payload):
    path = ws / name
    path.parent.mkdir(parents=True, exist_ok=True)
    text = payload if isinstance(payload, str) else json.dumps(payload, ensure_ascii=False)
    path.write_text(text, encoding="utf-8")


def record(ws, action, **payload):
    result = evidence.run(ws, action, payload)
    assert result["ok"], result


def compare(ws, sub, *, multi=False, register=True):
    values = {sub + "b": [10], sub + "x": [9], sub + "y": [8]}
    for rid, role in zip(values, ("baseline", "candidate", "improved")):
        result = experiments.log_experiment(ws, sub, role, rid, {"cost": values[rid][0]},
                                           code_file="code/model.py", data_file="data/raw.csv", run_id=rid)
        assert result["ok"]
    path = f"results/{sub}.json"
    write(ws, path, {"mode": "aggregate", "test_ids": [1], "values": values, "reduction": "sum"})
    if register:
        record(ws, "compare", id=sub, subproblem=sub, baseline=sub + "b", validation=path,
               candidates=[sub + "x", sub + "y"] if multi else [sub + "x"], metric="cost", lower_is_better=True)


def plan(ws, **answers):
    spec = {"intake": {"deliverables": ["code"], "confirmed": True, **answers}}
    write(ws, ".mh/writing_spec.json", spec)
    return spec


@pytest.fixture
def ws(tmp_path):
    plan(tmp_path)
    write(tmp_path, "data/raw.csv", "cost\n10\n")
    write(tmp_path, "code/model.py", "print(10)")
    write(tmp_path, "code/plot.py", "print('plot')")
    compare(tmp_path, "q1")
    return tmp_path


def plot(ws, stem, parent="q1", folder="figures", **extras):
    path = f"{folder}/{stem}.svg"
    write(ws, path, '<svg xmlns="http://www.w3.org/2000/svg"><path d="M0,0 L10,10"/></svg>')
    record(ws, "artifact", id="plot_" + stem, path=path, kind="figure", script="code/plot.py",
           purpose="成本比较", paper_location="图1", depends_on=[parent], **extras)


def test_code_only_all_log_subjects_need_verified_comparison(ws):
    spec = plan(ws)
    assert execution_checks.check_evidence(ws, spec)["valid_kinds"] == ["comparison"]
    compare(ws, "q2", register=False)
    before = (ws / ".mh/evidence.json").read_bytes()
    result = execution_checks.audit_evidence(ws, spec)
    assert result["required_subproblems"] == ["q1", "q2"]
    assert result["findings"] == [{"code": "missing_comparison", "subproblem": "q2", "strategy": "strict_arena"}]
    with pytest.raises(ValueError, match="q2"):
        execution_checks.check_evidence(ws, spec)
    assert (ws / ".mh/evidence.json").read_bytes() == before
    record(ws, "compare", id="second", subproblem="2", baseline="q2b", candidates=["q2x"], metric="cost",
           lower_is_better=True, validation="results/q2.json")
    assert execution_checks.audit_evidence(ws, spec)["ok"]
    assert not (ws / "paper").exists()


def test_requested_and_declared_questions_cannot_disappear(ws):
    spec = plan(ws, problem_scope="1,2")
    assert not execution_checks.audit_evidence(ws, spec)["ok"]
    write(ws, "SUBPROBLEM_DAG.json", {"subproblems": [{"id": "q1"}, {"id": "q2"}]})
    spec = plan(ws)
    assert not execution_checks.audit_evidence(ws, spec)["ok"]
    write(ws, "MODELING_REPORT.md", "## 问题 2\n[EXEMPT_BASELINE] 纯理论推导。")
    assert execution_checks.audit_evidence(ws, spec)["ok"]


def test_two_logged_candidates_do_not_count_unless_compared_together(ws):
    spec = plan(ws, baseline_strategy="multi_candidate_arena")
    assert not execution_checks.audit_evidence(ws, spec)["ok"]
    record(ws, "compare", id="multi", subproblem="1", baseline="q1b", candidates=["q1x", "q1y"],
           metric="cost", lower_is_better=True, validation="results/q1.json")
    assert execution_checks.audit_evidence(ws, spec)["ok"]


def test_per_figure_plan_matches_only_final_render_and_traces_data(ws):
    spec = plan(ws, figures={"cost": {"purpose": "成本比较", "paper_location": "图1",
                                      "data_source": "results/q1.json"}, "trend": {}})
    plot(ws, "cost")
    plot(ws, "trend", folder="figures/variants")
    report = execution_checks.audit_evidence(ws, spec)
    assert report["findings"] == [{"code": "missing_figure_evidence", "figure": "trend"}]
    plot(ws, "trend", replace=True)
    assert execution_checks.audit_evidence(ws, spec)["ok"]
    spec["intake"]["figures"]["cost"].update(purpose="趋势", paper_location="图2", data_source="results/q2.csv")
    report = execution_checks.audit_evidence(ws, spec)
    assert not report["ok"] and report["findings"] == [
        {"code": "figure_plan_mismatch", "id": "plot_cost", "figure": "cost",
         "fields": ["purpose", "paper_location", "data_source"]}]


def test_legacy_targets_do_not_accept_unrelated_or_stale_artifacts(ws):
    spec = plan(ws, figure_variants=2, variant_targets=["trend"])
    record(ws, "artifact", kind="script", id="code", path="code/model.py")
    plot(ws, "trend", parent="code")
    assert execution_checks.audit_evidence(ws, spec)["findings"][0]["fields"] == ["data_source"]
    record(ws, "artifact", kind="raw", id="raw", path="data/raw.csv")
    plot(ws, "trend", parent="raw", replace=True)
    assert execution_checks.audit_evidence(ws, spec)["ok"]
    write(ws, "code/plot.py", "print('changed')")
    report = execution_checks.audit_evidence(ws, spec)
    assert not report["ok"] and report["stale"] == ["plot_trend"]
    assert {"code": "missing_figure_evidence", "figure": "trend"} in report["findings"]


def test_missing_manuscript_does_not_hide_stale_or_missing_inputs(ws):
    spec = plan(ws, deliverables=["paper"], figures={"trend": {"paper_location": "图1"}})
    plot(ws, "trend")
    write(ws, "data/raw.csv", "cost\n99\n")
    report = execution_checks.audit_evidence(ws, spec)
    codes = {finding["code"] for finding in report["findings"]}
    assert not report["ok"] and report["stale"] == ["q1", "plot_trend"]
    assert {"review_unavailable", "missing_comparison", "missing_figure_evidence"} <= codes

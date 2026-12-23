"""Offline provenance, competition and source review from real local fixtures."""
import json
from pathlib import Path

import pytest

from kit_test_support import KIT_ROOT
from mathagent_kit import evidence, experiments


def write(ws, name, data):
    path = ws / name
    path.parent.mkdir(parents=True, exist_ok=True)
    if not isinstance(data, str):
        data = json.dumps(data, ensure_ascii=False)
    path.write_text(data, encoding="utf-8")


def load(ws, name):
    return json.loads((ws / name).read_text(encoding="utf-8"))


def apply(ws, action, **payload):
    result = evidence.run(ws, action, payload)
    assert result["ok"], result
    return result


VALID = {"train_ids": [1, 2], "test_ids": [3, 4], "actual": [10, 20],
         "predictions": {"b": [11, 19], "x": [10.8732, 19.1268], "y": [10.99, 19.01],
                         "a": [10.95, 19.05], "bad": [10.01, 19.99]}, "chronological": True}

COMPARE = dict(id="cmp", subproblem="q1", baseline="b", candidates=["x", "y", "bad"],
               metric="rmse", lower_is_better=True, validation="validation.json",
               innovation={"run_id": "x", "ablation": "a", "change": "添加季节项"})
QUOTE = "加入季节项后 RMSE 降低了 12.68% 。"
LOC = dict(path="paper/main.md", section="abstract", quote=QUOTE)
CLAIM = dict(id="gain", comparison="cmp", run_id="x", quantity="improvement_pct", decimals=2,
             locations=[LOC, dict(LOC, section="conclusion")])


@pytest.fixture
def ws(tmp_path):
    spec = {"output_mode": "docx", "official_rules": {"forbid_identity": True},
            "intake": {"confirmed": True, "paper_sections": ["摘要", "结果", "结论"]}}
    write(tmp_path, ".mh/writing_spec.json", spec)
    write(tmp_path, "data/raw.csv", "1\n2\n10\n20\n")
    write(tmp_path, "code/model.py", "print('example')")
    write(tmp_path, "validation.json", VALID)
    write(tmp_path, "paper/main.md", f"# Example\n## 摘要\n{QUOTE}\n## 结果\n![图1](../figures/ts.png)\n## 结论\n{QUOTE}\n")
    for rid, role, error in [("b", "baseline", 1), ("x", "improved", 0.8732), ("a", "ablation", .95),
                             ("y", "candidate", .99), ("bad", "candidate", .01)]:
        logged = experiments.log_experiment(tmp_path, "q1", role, rid, {"rmse": error}, data_file="data/raw.csv",
                                            run_id=rid, code_file="code/model.py", constraints_ok=rid != "bad")
        assert logged["ok"]
    return tmp_path


def test_full_graph_invalidation_and_reverification(ws):
    raw = dict(id="raw", kind="raw", path="data/raw.csv")
    apply(ws, "artifact", **raw)
    compare = dict(COMPARE, depends_on=["raw"])
    result = apply(ws, "compare", **compare)["record"]["details"]
    assert result["winner"] == "x"
    assert result["innovation"]["gain_vs_ablation"] == pytest.approx(.0768)
    assert result["runs"]["x"]["improvement_pct"] == pytest.approx(12.68)
    assert not result["runs"]["bad"]["constraints_ok"]
    write(ws, "code/draw.py", "print('plot test')")
    write(ws, "figures/ts.png", "example figure bytes")
    fig = dict(id="fig", kind="figure", path="figures/ts.png", script="code/draw.py", purpose="趋势",
               paper_location="图1", depends_on=["cmp"])
    apply(ws, "artifact", **fig)
    claim = dict(CLAIM, depends_on=["fig"])
    entries = apply(ws, "claim", **claim)
    assert entries["record"]["details"]["displayed"] == "12.68%"
    assert not apply(ws, "claim", **claim)["changed"]
    audit = apply(ws, "audit", require=["comparison", "figure", "claim"], review=True)
    assert audit["checked"] == ["raw", "cmp", "fig", "gain"]
    assert audit["review"]["warnings"] == []
    trace = apply(ws, "trace", id="gain")
    assert [loc["line"] for loc in trace["chain"]["gain"]["details"]["locations"]] == [3, 7]

    # An unrelated experiment append must not mark prior runs stale.
    experiments.log_experiment(ws, "q2", "baseline", "other", {"score": 42})
    apply(ws, "audit")
    before = (ws / ".mh/evidence.json").read_bytes()
    write(ws, "code/draw.py", "print('changed')")
    stale = evidence.run(ws, "trace", {"id": "gain"})
    assert not stale["ok"] and stale["stale"] == ["fig", "gain"]
    assert stale["findings"][0]["files"] == ["code/draw.py"]
    assert not evidence.run(ws, "claim", dict(claim, replace=True))["ok"]
    assert (ws / ".mh/evidence.json").read_bytes() == before
    assert not evidence.run(ws, "artifact", fig)["ok"]
    apply(ws, "artifact", **fig, replace=True)
    assert evidence.run(ws, "audit", {})["stale"] == ["gain"]
    apply(ws, "claim", **claim, replace=True)
    apply(ws, "audit")
    assert not evidence.run(ws, "artifact", dict(raw, replace=True, depends_on=["gain"]))["ok"]
    write(ws, "data/raw.csv", "1\n2\n3\n4\n")
    assert evidence.run(ws, "audit", {})["stale"] == ["raw", "cmp", "fig", "gain"]
    apply(ws, "artifact", **raw, replace=True)
    assert "digest" in evidence.run(ws, "compare", dict(compare, replace=True))["error"]


@pytest.mark.parametrize("change", [
    {"train_ids": [1, "3"]}, {"test_ids": [3, 3]}, {"train_ids": [4, 5], "test_ids": [3, 6]},
    {"actual": [1, 2]}, {"actual": [10, float("nan")]}, {"actual": [True, 20]},
    {"actual": [10]}, {"predictions": {"x": []}}, {"chronological": "false"},
])
def test_rejects_bad_or_leaky_validation(ws, change):
    write(ws, "validation.json", dict(VALID, **change))
    assert not evidence.run(ws, "compare", COMPARE)["ok"]
    assert not (ws / ".mh/evidence.json").exists()


@pytest.mark.parametrize("change", [
    {"baseline": "x"}, {"candidates": ["bad"], "innovation": None},
    {"lower_is_better": False}, {"candidates": ["x", "x"]},
    {"metric": "mse"}, {"subproblem": "q2"},
    {"innovation": {"run_id": "y", "change": "scheme", "ablation": "a"}},
    {"innovation": {"run_id": "x", "change": "scheme", "ablation": "y"}},
    {"validation": "../validation.json"}, {"validation": "C:\\outside\\file.json"},
])
def test_rejects_unfair_or_unverifiable_claims(ws, change):
    assert not evidence.run(ws, "compare", dict(COMPARE, **change))["ok"]


def test_optimization_aggregate_and_zero_denominator(ws):
    for rid, role, value in [("base", "baseline", 0), ("new", "candidate", 15)]:
        experiments.log_experiment(ws, "q2", role, "solve", {"profit": value}, code_file="code/model.py",
                                   data_file="data/raw.csv", run_id=rid)
    write(ws, "profit.json", {"mode": "aggregate", "test_ids": [1, 2], "reduction": "sum",
                              "values": {"base": [0, 0], "new": [10, 5]}})
    result = apply(ws, "compare", id="profit", subproblem="q2", baseline="base", candidates=["new"],
                   metric="profit", lower_is_better=False, validation="profit.json")
    details = result["record"]["details"]
    assert details["winner"] == "new" and details["runs"]["new"]["improvement"] == 15
    assert details["runs"]["new"]["improvement_pct"] is None
    assert not evidence.run(ws, "claim", dict(CLAIM, comparison="profit", run_id="new"))["ok"]


@pytest.mark.parametrize("quote", ["112.68%", "-12.68%", "12.68", "12.689%", "12.80%"])
def test_claim_numeric_literal_must_be_exact(ws, quote):
    apply(ws, "compare", **COMPARE)
    write(ws, "paper/main.md", "## 摘要\n" + quote)
    assert not evidence.run(ws, "claim", dict(CLAIM, locations=[dict(LOC, quote=quote)]))["ok"]


def test_section_evidence_and_read_only_recheck(ws):
    apply(ws, "compare", **COMPARE)
    assert not evidence.run(ws, "claim", dict(CLAIM, locations=[dict(LOC, section="body")]))["ok"]
    apply(ws, "claim", **CLAIM)
    write(ws, "paper/main.md", f"## 摘要\n<!-- {QUOTE} -->\n## 结论\n{QUOTE}\n")
    assert evidence.run(ws, "audit")["stale"] == ["gain"]
    ledger = ws / "EXPERIMENT_LEDGER.jsonl"
    lines = ledger.read_text().splitlines()
    ledger.write_text("\n".join(lines + lines[:1]), encoding="utf-8")
    assert evidence.run(ws, "audit")["stale"] == ["cmp", "gain"]


def test_review_tex_sections_bibliography_and_rules(ws):
    write(ws, ".mh/writing_spec.json", {"output_mode": "latex", "intake": {"confirmed": True},
                                         "official_rules": {"ai_disclosure": "required", "forbid_identity": True}})
    tex = r"""\begin{document}
\begin{abstract}
RMSE decreased by 12.68\%.
\end{abstract}
\input{sections/answer}
\section*{Report on Use of AI}
\end{document}
"""
    write(ws, "paper/main.tex", tex)
    write(ws, "paper/sections/answer.tex", r"\section{Results}\label{r} \cite{test} \ref{r}")
    write(ws, "paper/test.bib", '@article{test, author={Sam}, title={Example}, year={2024}, doi={10.1000/abc}}')
    entry = dict(key="test", author="Sam", title="Example", year=2024, doi="10.1000/abc")
    write(ws, "paper/metadata.json", [entry])
    apply(ws, "compare", **COMPARE)
    apply(ws, "claim", **dict(CLAIM, locations=[dict(LOC, path="paper/main.tex", quote=r"RMSE decreased by 12.68\%.")]))
    assert apply(ws, "review", references="paper/metadata.json")["review"]["matched_local_records"] == ["test"]

    write(ws, "paper/sections/answer.tex", r"\cite{test,missing} \ref{unknown} 学号：123456")
    write(ws, "paper/main.tex", tex.replace("Report on Use of AI", "Other"))
    write(ws, "paper/metadata.json", [dict(entry, author="Other", year=2025)])
    result = evidence.run(ws, "review", {"references": "paper/metadata.json"})
    codes = {r["code"] for r in result["findings"]}
    assert not result["ok"]
    assert {"unresolved_citation", "unresolved_label", "possible_identity_leak", "missing_ai_disclosure",
            "reference_mismatch", "changed_files"} <= codes


def test_never_overwrite_corrupt_store_or_unconfirmed_project(ws):
    assert not evidence.run(ws, "audit")["ok"]
    assert evidence.run(ws, "help")["ok"]
    assert not evidence.run(ws, "artifact", {"kind": "raw", "id": "self", "path": ".mh/evidence.json"})["ok"]
    write(ws, ".mh/evidence.json", "{")
    assert not evidence.run(ws, "compare", COMPARE)["ok"]
    assert (ws / ".mh/evidence.json").read_text() == "{"
    write(ws, ".mh/writing_spec.json", {"intake": {"confirmed": False}})
    assert "confirmed" in evidence.run(ws, "compare", COMPARE)["error"]

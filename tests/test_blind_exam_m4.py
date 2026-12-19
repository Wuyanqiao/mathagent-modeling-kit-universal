import json
from pathlib import Path

import pytest

from mathagent_kit import blind_exam


def _manifest():
    return {
        "name": "test exam",
        "cases": [
            {"id": "dev_a", "family_id": "family_a", "level": "L1", "split": "development", "source": {"kind": "synthetic"}},
            {"id": "dev_b", "family_id": "family_a", "level": "L2", "split": "development", "source": {"kind": "synthetic"}},
            {"id": "holdout_negative", "family_id": "family_b", "level": "L5", "split": "holdout", "source": {"kind": "public"}, "negative": True},
            {"id": "paper", "family_id": "family_c", "level": "L6", "split": "holdout", "source": {"kind": "public"}},
        ],
    }


def _response(case_id, *, status="answered", negative=False, critical=False):
    return {
        "case_id": case_id,
        "status": "abstained" if negative else status,
        "critical_counterexample": critical,
        "evidence": ["result.json"],
        "scores": {key: 0.8 for key in blind_exam.METRICS},
    }


def test_manifest_rejects_answer_keys_and_keeps_family_together():
    with pytest.raises(blind_exam.BlindExamError):
        blind_exam.validate_manifest({**_manifest(), "cases": [{**_manifest()["cases"][0], "answer": "secret"}]})
    doc = blind_exam.validate_manifest(_manifest())
    split = blind_exam.family_split(doc["cases"], seed=7)
    assert split["case_to_split"]["dev_a"] == split["case_to_split"]["dev_b"]
    assert split["case_to_split"]["holdout_negative"] == "holdout"


def test_prepare_packet_contains_no_answers(tmp_path):
    result = blind_exam.prepare_exam(_manifest(), tmp_path)
    packet = json.loads((tmp_path / "BLIND_EXAM_PACKET.json").read_text(encoding="utf-8"))
    assert result["ok"] and packet["answer_keys"] == "excluded from public packet"
    rendered = json.dumps(packet, ensure_ascii=False).lower()
    assert "secret" not in rendered and "solution" not in rendered


def test_negative_case_must_be_abstained_and_counterexample_blocks(tmp_path):
    manifest = _manifest()
    budget = blind_exam.validate_manifest(manifest)["budget"]
    bad = {"budget": budget, "responses": [_response("dev_a"), _response("holdout_negative", negative=False, critical=True), _response("paper")]}
    scored = blind_exam.evaluate_submission(manifest, bad)
    assert scored["hard_fail"]
    assert {row["code"] for row in scored["blocking"]} >= {"negative_case_forced_answer", "critical_counterexample"}

    good = {"budget": budget, "responses": [_response("dev_a"), _response("dev_b"), _response("holdout_negative", negative=True), _response("paper")]}
    assert blind_exam.evaluate_submission(manifest, good)["ok"]


def test_compare_runs_requires_identical_budget():
    budget = blind_exam.validate_manifest(_manifest())["budget"]
    old = {"budget": budget, "overall": 0.5, "aggregate": {key: 0.5 for key in blind_exam.METRICS}, "details": [{"case_id": "a"}]}
    new = {"budget": budget, "overall": 0.7, "aggregate": {key: 0.7 for key in blind_exam.METRICS}, "details": [{"case_id": "a"}]}
    assert blind_exam.compare_runs(old, new)["decision"] == "accept_new"
    altered = dict(new, budget={**budget, "seed": 8})
    with pytest.raises(blind_exam.BlindExamError):
        blind_exam.compare_runs(old, altered)


def test_reader_packet_is_blinded_and_l6_gate_is_separate(tmp_path):
    files = []
    for name in ("old.png", "new.png"):
        path = tmp_path / name
        path.write_bytes(b"PNG-like test bytes " + name.encode())
        files.append(path)
    packet = blind_exam.create_reader_packet(files, tmp_path / "reader", seed=9)
    data = json.loads((tmp_path / "reader" / "READER_PACKET.json").read_text(encoding="utf-8"))
    assert packet["figure_count"] == 2
    assert all("old" not in row["file"] and "new" not in row["file"] for row in data["figures"])
    assert all("/" in row["file"] for row in data["figures"])

    bundle = tmp_path / "bundle"
    (bundle / "figures").mkdir(parents=True)
    (bundle / "paper.md").write_text("paper", encoding="utf-8")
    (bundle / "CLAIM_TRACE.md").write_text("claims", encoding="utf-8")
    (bundle / "EXPERIMENT_LEDGER.jsonl").write_text("{}\n", encoding="utf-8")
    (bundle / "AI_USAGE.md").write_text("disclosure", encoding="utf-8")
    (bundle / "figures" / "figure.png").write_bytes(b"png")
    (bundle / "READER_PACKET.json").write_text("{}", encoding="utf-8")
    gate = blind_exam.paper_quality_acceptance(bundle)
    assert gate["ok"] and gate["human_reader_result"] == "pending"

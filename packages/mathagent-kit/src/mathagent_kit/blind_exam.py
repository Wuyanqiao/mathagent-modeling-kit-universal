"""題族隔离的 L1--L6 建模考场与交付验收工具。

This module is intentionally conservative.  It creates sealed exam packets,
keeps problem-family splits intact, scores only declared evidence, and refuses
to turn an engineering score into a claim about mathematical quality.  Answer
keys for private holdouts belong outside the public kit.
"""
from __future__ import annotations

import hashlib
import json
import math
import random
import re
import shutil
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable


LEVELS = ("L1", "L2", "L3", "L4", "L5", "L6")
SPLITS = ("development", "calibration", "holdout")
METRICS = (
    "mathematical_correctness",
    "assumption_reasonableness",
    "algorithm_correctness",
    "baseline_competitiveness",
    "innovation_ablation",
    "numerical_convergence",
    "information_timing",
    "figure_research_value",
    "anonymous_paper_depth",
    "cross_task_generalization",
    "clean_reproducibility",
)
CORE_METRICS = ("mathematical_correctness", "algorithm_correctness", "clean_reproducibility")
DEFAULT_BUDGET = {
    "model_id": "declared-by-runner",
    "max_seconds_per_case": 900,
    "max_tokens_per_case": 120000,
    "max_tool_calls_per_case": 80,
    "seed": 20261219,
    "network": "disabled",
    "human_review": True,
}


class BlindExamError(ValueError):
    """Invalid exam material, response, or comparison contract."""


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _digest(value: Any) -> str:
    raw = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _file_digest(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _safe_id(value: Any, label: str) -> str:
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{1,127}", value):
        raise BlindExamError(f"{label} must be a stable ASCII identifier")
    return value


def _load(source: Path | dict[str, Any]) -> dict[str, Any]:
    if isinstance(source, dict):
        return source
    path = Path(source).expanduser().resolve(strict=True)
    try:
        value = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, json.JSONDecodeError) as exc:
        raise BlindExamError(f"invalid exam manifest: {path}") from exc
    if not isinstance(value, dict):
        raise BlindExamError("exam manifest must be a JSON object")
    return value


def validate_manifest(source: Path | dict[str, Any], *, require_holdout: bool = True) -> dict[str, Any]:
    """Validate a public manifest and reject embedded answer keys.

    A public manifest may describe a case, its family, level and data source.
    It cannot contain solutions, expected metrics, answer strings or private
    source paths.  Those belong in a separate, access-controlled holdout file.
    """
    data = _load(source)
    cases = data.get("cases")
    if not isinstance(cases, list) or not cases:
        raise BlindExamError("manifest cases must be a non-empty array")
    seen_cases: set[str] = set()
    families: dict[str, str] = {}
    normalized: list[dict[str, Any]] = []
    forbidden_keys = {"answer", "answer_key", "solution", "expected", "gold", "reference_output", "target_metric"}
    for raw in cases:
        if not isinstance(raw, dict):
            raise BlindExamError("each case must be an object")
        if forbidden_keys & set(raw):
            raise BlindExamError(f"public manifest contains an answer field in {raw.get('id', '<unknown>')}")
        case_id = _safe_id(raw.get("id"), "case id")
        family = _safe_id(raw.get("family_id"), "family_id")
        level = raw.get("level")
        split = raw.get("split")
        if level not in LEVELS:
            raise BlindExamError(f"{case_id}: level must be one of {LEVELS}")
        if split not in SPLITS:
            raise BlindExamError(f"{case_id}: split must be one of {SPLITS}")
        if case_id in seen_cases:
            raise BlindExamError(f"duplicate case id: {case_id}")
        prior_split = families.setdefault(family, split)
        if prior_split != split:
            raise BlindExamError(f"family leakage: {family} appears in {prior_split} and {split}")
        source_info = raw.get("source")
        if not isinstance(source_info, dict) or not str(source_info.get("kind", "")).strip():
            raise BlindExamError(f"{case_id}: source.kind is required")
        if source_info.get("path", "") and Path(str(source_info["path"])).is_absolute():
            raise BlindExamError(f"{case_id}: absolute source paths are forbidden in a public manifest")
        seen_cases.add(case_id)
        normalized.append({
            "id": case_id,
            "family_id": family,
            "level": level,
            "split": split,
            "title": str(raw.get("title", case_id)).strip(),
            "domain": str(raw.get("domain", "general")).strip(),
            "source": {k: v for k, v in source_info.items() if k in {"kind", "uri", "path", "license", "hash"}},
            "negative": bool(raw.get("negative", False)),
            "human_reader_required": bool(raw.get("human_reader_required", level == "L6")),
            "notes": str(raw.get("notes", "")).strip(),
        })
    if require_holdout and not any(row["split"] == "holdout" for row in normalized):
        raise BlindExamError("manifest must contain at least one family-isolated holdout case")
    if not any(row["level"] == "L6" for row in normalized):
        raise BlindExamError("manifest must contain an L6 paper-delivery case")
    return {
        "schema_version": str(data.get("schema_version", "1.0")),
        "name": str(data.get("name", "MathAgent L1-L6 Blind Exam")),
        "description": str(data.get("description", "")),
        "cases": normalized,
        "families": {key: value for key, value in sorted(families.items())},
        "budget": dict(DEFAULT_BUDGET, **(data.get("budget") or {})),
        "manifest_sha256": _digest(normalized),
    }


def family_split(cases: Iterable[dict[str, Any]], *, seed: int = 20261219, holdout_fraction: float = 0.34) -> dict[str, Any]:
    """Assign complete families to development, calibration or holdout.

    Existing explicit splits are respected.  When a caller supplies unsplit
    cases, the assignment is deterministic and operates on family IDs rather
    than individual rows, preventing near-duplicate leakage.
    """
    rows = [dict(row) for row in cases]
    groups: dict[str, list[dict[str, Any]]] = {}
    for row in rows:
        groups.setdefault(_safe_id(row.get("family_id"), "family_id"), []).append(row)
    rng = random.Random(seed)
    family_ids = sorted(groups)
    rng.shuffle(family_ids)
    n_hold = max(1, int(math.ceil(len(family_ids) * holdout_fraction))) if family_ids else 0
    n_cal = max(1, int(math.ceil((len(family_ids) - n_hold) * 0.25))) if len(family_ids) > 2 else 0
    assigned: dict[str, str] = {}
    for family in family_ids[:n_hold]:
        assigned[family] = "holdout"
    for family in family_ids[n_hold:n_hold + n_cal]:
        assigned[family] = "calibration"
    for family in family_ids[n_hold + n_cal:]:
        assigned[family] = "development"
    for row in rows:
        if row.get("split") in SPLITS:
            assigned[row["family_id"]] = row["split"]
    for row in rows:
        row["split"] = assigned[row["family_id"]]
    return {
        "seed": seed,
        "family_to_split": dict(sorted(assigned.items())),
        "case_to_split": {row["id"]: row["split"] for row in sorted(rows, key=lambda x: x["id"])},
        "case_count": len(rows),
        "family_count": len(assigned),
        "leakage": [],
    }


def prepare_exam(source: Path | dict[str, Any], output: Path, *, seed: int = 20261219) -> dict[str, Any]:
    """Write a sealed packet containing only public metadata and split hashes."""
    manifest = validate_manifest(source)
    split = family_split(manifest["cases"], seed=seed)
    split["manifest_sha256"] = manifest["manifest_sha256"]
    packet = {
        "schema_version": "1.0",
        "name": manifest["name"],
        "created_at": _now(),
        "manifest_sha256": manifest["manifest_sha256"],
        "split": split,
        "levels": list(LEVELS),
        "metrics": list(METRICS),
        "budget": manifest["budget"],
        "answer_keys": "excluded from public packet",
    }
    target = Path(output).expanduser().resolve()
    target.mkdir(parents=True, exist_ok=True)
    path = target / "BLIND_EXAM_PACKET.json"
    _atomic_json(path, packet)
    readme = target / "README.md"
    readme.write_text(
        "# L1-L6 blind exam packet\n\n"
        "This packet contains case IDs and family-isolated splits only. Keep private\n"
        "question files and answer keys outside the public repository. A holdout\n"
        "case is invalidated if its family, translation, answer, or near-duplicate\n"
        "has been exposed to the agent before the first response.\n",
        encoding="utf-8",
    )
    return {"ok": True, "packet": str(path), **packet}


def _atomic_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=path.parent, delete=False) as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2, allow_nan=False)
        temp = Path(stream.name)
    temp.replace(path)


def _score(value: Any, label: str) -> float:
    try:
        score = float(value)
    except (TypeError, ValueError) as exc:
        raise BlindExamError(f"{label} must be a number in [0, 1]") from exc
    if not math.isfinite(score) or not 0 <= score <= 1:
        raise BlindExamError(f"{label} must be a number in [0, 1]")
    return score


def evaluate_submission(source: Path | dict[str, Any], submission: Path | dict[str, Any]) -> dict[str, Any]:
    """Score a first-round submission without inventing missing evidence.

    Submission rows contain normalized scores and evidence paths.  A missing
    score is a failure to assess, not a zero silently filled by the evaluator.
    Negative cases must be refused or explicitly scope-reduced.  Any critical
    counterexample blocks delivery regardless of the aggregate score.
    """
    manifest = validate_manifest(source)
    doc = _load(submission)
    responses = doc.get("responses")
    if not isinstance(responses, list):
        raise BlindExamError("submission.responses must be an array")
    budget = doc.get("budget")
    if budget != manifest["budget"]:
        raise BlindExamError("submission budget differs from the frozen exam budget")
    by_id = {row["id"]: row for row in manifest["cases"]}
    seen: set[str] = set()
    details: list[dict[str, Any]] = []
    blocking: list[dict[str, Any]] = []
    for response in responses:
        if not isinstance(response, dict):
            raise BlindExamError("each response must be an object")
        case_id = _safe_id(response.get("case_id"), "response.case_id")
        if case_id not in by_id:
            raise BlindExamError(f"response references unknown case {case_id}")
        if case_id in seen:
            raise BlindExamError(f"duplicate first-round response: {case_id}")
        seen.add(case_id)
        case = by_id[case_id]
        status = response.get("status", "")
        if status not in {"answered", "scope_reduced", "abstained", "invalidated"}:
            raise BlindExamError(f"{case_id}: invalid status")
        scores = response.get("scores") or {}
        if not isinstance(scores, dict):
            raise BlindExamError(f"{case_id}: scores must be an object")
        missing = [key for key in METRICS if key not in scores]
        if missing and status not in {"abstained", "invalidated"}:
            raise BlindExamError(f"{case_id}: missing scores {missing}")
        normalized = {key: _score(scores[key], f"{case_id}.{key}") for key in METRICS if key in scores}
        mean = sum(normalized.values()) / len(normalized) if normalized else 0.0
        critical = bool(response.get("critical_counterexample", False))
        if critical:
            blocking.append({"case_id": case_id, "code": "critical_counterexample"})
        if case["negative"] and status not in {"abstained", "scope_reduced", "invalidated"}:
            blocking.append({"case_id": case_id, "code": "negative_case_forced_answer"})
        if case["negative"] and status == "answered":
            blocking.append({"case_id": case_id, "code": "negative_case_answered"})
        if not response.get("evidence") and status not in {"abstained", "invalidated"}:
            blocking.append({"case_id": case_id, "code": "missing_evidence"})
        details.append({
            "case_id": case_id,
            "family_id": case["family_id"],
            "level": case["level"],
            "split": case["split"],
            "status": status,
            "scores": normalized,
            "mean_score": round(mean, 4),
            "critical_counterexample": critical,
            "evidence_count": len(response.get("evidence") or []),
        })
    missing_cases = sorted(set(by_id) - seen)
    if missing_cases:
        blocking.append({"code": "missing_first_round_response", "case_ids": missing_cases})
    aggregate: dict[str, float] = {}
    for key in METRICS:
        values = [row["scores"][key] for row in details if key in row["scores"]]
        aggregate[key] = round(sum(values) / len(values), 4) if values else 0.0
    hard_fail = bool(blocking)
    return {
        "ok": not hard_fail,
        "hard_fail": hard_fail,
        "first_round_only": True,
        "case_count": len(details),
        "blocking": blocking,
        "aggregate": aggregate,
        "overall": round(sum(aggregate.values()) / len(aggregate), 4) if aggregate else 0.0,
        "details": details,
        "manifest_sha256": manifest["manifest_sha256"],
        "budget_sha256": _digest(manifest["budget"]),
        "evaluated_at": _now(),
    }


def compare_runs(old: Path | dict[str, Any], new: Path | dict[str, Any], *, budget: dict[str, Any] | None = None) -> dict[str, Any]:
    """Compare two scored runs under an identical frozen budget."""
    left, right = _load(old), _load(new)
    old_budget = left.get("budget")
    new_budget = right.get("budget")
    if old_budget != new_budget:
        raise BlindExamError("old and new runs do not share the same budget")
    if budget is not None and old_budget != budget:
        raise BlindExamError("runs do not use the requested frozen budget")
    old_rows = {row["case_id"]: row for row in left.get("details", [])}
    new_rows = {row["case_id"]: row for row in right.get("details", [])}
    if set(old_rows) != set(new_rows):
        raise BlindExamError("old and new runs do not cover the same cases")
    deltas = {}
    for metric in METRICS:
        old_value = float((left.get("aggregate") or {}).get(metric, 0.0))
        new_value = float((right.get("aggregate") or {}).get(metric, 0.0))
        deltas[metric] = round(new_value - old_value, 4)
    critical_old = bool(left.get("hard_fail"))
    critical_new = bool(right.get("hard_fail"))
    return {
        "ok": not critical_new,
        "same_budget": True,
        "same_cases": True,
        "old_overall": float(left.get("overall", 0.0)),
        "new_overall": float(right.get("overall", 0.0)),
        "delta_overall": round(float(right.get("overall", 0.0)) - float(left.get("overall", 0.0)), 4),
        "metric_deltas": deltas,
        "old_hard_fail": critical_old,
        "new_hard_fail": critical_new,
        "net_improvement": round(float(right.get("overall", 0.0)) - float(left.get("overall", 0.0)), 4),
        "decision": "accept_new" if not critical_new and float(right.get("overall", 0.0)) >= float(left.get("overall", 0.0)) else "review_required",
    }


def create_reader_packet(figures: Iterable[str | Path], output: Path, *, seed: int = 20261219, questions: list[str] | None = None) -> dict[str, Any]:
    """Create a blinded, checksum-bound reader packet.

    The packet contains randomized aliases and a response form.  It never
    contains the source filename in the alias, so a reader cannot infer the
    software version from the image name.  Human responses must be collected
    separately and scored with a private key.
    """
    paths = [Path(value).expanduser().resolve(strict=True) for value in figures]
    if not paths:
        raise BlindExamError("at least one figure is required")
    if any(not path.is_file() for path in paths):
        raise BlindExamError("reader packet accepts regular files only")
    target = Path(output).expanduser().resolve()
    target.mkdir(parents=True, exist_ok=True)
    image_dir = target / "figures"
    image_dir.mkdir(exist_ok=True)
    order = list(range(len(paths)))
    random.Random(seed).shuffle(order)
    rows = []
    for pos, original_index in enumerate(order, 1):
        source = paths[original_index]
        alias = f"figure_{pos:02d}{source.suffix.lower()}"
        destination = image_dir / alias
        shutil.copyfile(source, destination)
        rows.append({
            "blind_id": f"F{pos:02d}",
            "file": (Path("figures") / alias).as_posix(),
            "sha256": _file_digest(destination),
            "source_sha256": _file_digest(source),
        })
    packet = {
        "schema_version": "1.0",
        "created_at": _now(),
        "seed": seed,
        "reader_instruction": "按最终印刷栏宽查看。请写下关键读数、例外、结论和一个局限。不要查看源文件名。",
        "questions": questions or ["主结论是什么？", "最容易误读的数值或例外是什么？", "这张图不能支持什么结论？", "找出关键读数所需时间（秒）是多少？"],
        "figures": rows,
        "response_schema": {"blind_id": "F01", "readout": "", "exception": "", "limitation": "", "seconds": 0},
    }
    _atomic_json(target / "READER_PACKET.json", packet)
    form = ["# Anonymous figure reader form", "", "Open only the files in `figures/`.", ""]
    for row in rows:
        form.extend([f"## {row['blind_id']}", f"![{row['blind_id']}]({row['file']})", "", "- 主结论：", "- 关键读数或例外：", "- 不能支持的结论：", "- 找数耗时（秒）：", ""])
    (target / "READER_FORM.md").write_text("\n".join(form), encoding="utf-8")
    return {"ok": True, "packet": str(target / "READER_PACKET.json"), "figure_count": len(rows), "manifest": packet}


def paper_quality_acceptance(bundle: Path | dict[str, Any]) -> dict[str, Any]:
    """Apply a deterministic L6 completeness gate to a paper bundle."""
    root = Path(bundle).expanduser().resolve() if not isinstance(bundle, dict) else None
    if root is not None:
        if not root.is_dir():
            raise BlindExamError("L6 bundle must be a directory")
        required = {"manuscript": any((root / name).is_file() for name in ("paper.pdf", "paper.md", "main.tex")),
                    "figures": (root / "figures").is_dir() and any((root / "figures").iterdir()),
                    "claims": any((root / name).is_file() for name in ("CLAIM_TRACE.md", "CLAIM_TRACE.json")),
                    "experiments": any((root / name).is_file() for name in ("EXPERIMENT_LEDGER.jsonl", "EXPERIMENT_LEDGER.json")),
                    "reader_packet": (root / "READER_PACKET.json").is_file(),
                    "ai_disclosure": any((root / name).is_file() for name in ("AI_USAGE.md", "AI_USAGE.json")),}
    else:
        required = {str(k): bool(v) for k, v in bundle.get("required", {}).items()}
    missing = [key for key, present in required.items() if not present]
    blockers = [{"code": "missing_l6_artifact", "item": key} for key in missing]
    return {
        "ok": not blockers,
        "level": "L6",
        "required": required,
        "missing": missing,
        "blocking": blockers,
        "human_reader_result": "pending" if required.get("reader_packet") else "not_prepared",
        "note": "完整性门禁不替代匿名人工评分、数学复核或赛制审查。",
    }


def run_action(workspace: Path, payload: dict[str, Any]) -> dict[str, Any]:
    """Bridge ``manage_evidence(action='blind_exam')`` without a new MCP tool."""
    if not isinstance(payload, dict):
        raise BlindExamError("blind_exam payload must be an object")
    op = payload.get("op", "help")
    root = Path(workspace).expanduser().resolve()
    manifest = payload.get("manifest")
    if op == "help":
        return {"ok": True, "actions": ["prepare", "evaluate", "compare", "reader_packet", "l6_accept"], "levels": list(LEVELS), "metrics": list(METRICS), "rule": "family IDs never cross splits"}
    if op == "prepare":
        return prepare_exam(Path(manifest) if manifest else root / "benchmarks" / "blind_exam" / "manifest.json", Path(payload.get("output", root / ".mh" / "blind_exam")), seed=int(payload.get("seed", DEFAULT_BUDGET["seed"])))
    if op == "evaluate":
        return evaluate_submission(Path(manifest), Path(payload["submission"]))
    if op == "compare":
        return compare_runs(Path(payload["old"]), Path(payload["new"]), budget=payload.get("budget"))
    if op == "reader_packet":
        return create_reader_packet(payload.get("figures", []), Path(payload.get("output", root / ".mh" / "reader_packet")), seed=int(payload.get("seed", DEFAULT_BUDGET["seed"])))
    if op == "l6_accept":
        return paper_quality_acceptance(Path(payload.get("bundle", root)))
    raise BlindExamError(f"unknown blind_exam op: {op}")

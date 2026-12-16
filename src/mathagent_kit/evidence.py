"""Local evidence graph for the modeling kit.

Every registration is checked against real files. A digest covers the inputs,
the calculation, and the *versions* of upstream nodes. Re-creating a changed
parent does not silently certify its old descendants. No code from a project
is executed, and audits and traces do not update the graph.
"""

from __future__ import annotations

import hashlib
import json
import math
import os
from pathlib import Path, PureWindowsPath
import re
import stat
import tempfile
from typing import Any

from . import experiments, manuscript

ACTIONS = ("compare", "artifact", "claim", "trace", "review", "audit", "help")
_ARTIFACTS = ("raw", "data", "clean", "script", "parameters", "result", "figure", "table", "report")
_STORE = ".mh/evidence.json"
_SPEC = ".mh/writing_spec.json"
_LEDGER = "EXPERIMENT_LEDGER.jsonl"
_ERRORS = (OSError, ValueError, KeyError, TypeError, OverflowError, RecursionError)


def _help() -> dict[str, Any]:
    return {
        "ok": True, "actions": list(ACTIONS), "artifact_kinds": list(_ARTIFACTS),
        "examples": {
            "artifact": {"id": "raw1", "kind": "raw", "path": "data/series.csv"},
            "compare": {"id": "cmp1", "subproblem": "q1", "baseline": "b", "candidates": ["x"],
                        "metric": "rmse", "lower_is_better": True, "validation": "validation.json",
                        "depends_on": ["raw1"]},
            "claim": {"id": "gain", "comparison": "cmp1", "run_id": "x", "quantity": "improvement_pct",
                      "decimals": 2, "locations": [{"path": "paper/main.md", "section": "abstract",
                                                   "quote": "RMSE 降低了 12.68%"}]},
            "trace": {"id": "gain"},
            "review": {"paper": "paper/main.md", "references": "paper/reference_records.json"},
            "audit": {"require": ["comparison", "claim"], "review": True},
        },
        "validation_example": {"train_ids": [1, 2], "test_ids": [3, 4], "actual": [10, 20],
                               "predictions": {"b": [11, 19], "x": [10.8732, 19.1268]}},
        "guide": [
            "先登记实验。每个 run_id 应有工作区内的 code_file、data_file 和同口径指标。"
            "验证文件共用有序 test_ids，可复算 rmse、mae、mse、r2、accuracy。"
            "时序数据可传 chronological=true 检查编号先后。"
            "非预测任务可用 mode=aggregate，填写 test_ids、values（按运行编号列出逐项值）和 reduction（sum、mean、max、min）。",
            "创新点需另附 innovation 对象，填写 run_id、change 及独立消融运行编号 ablation。"
            "基准、消融和改进模型在相同样本上比较，不能据此推断学术首创。",
            "派生文件以 depends_on 关联证据编号。clean、figure 和 table 需 script，图表另需 purpose 和 paper_location。",
            "论文数字可登记 value、improvement、improvement_pct。"
            "locations 填写实际文件、章节（abstract、body、conclusion）和原句，重复原句另传从 1 开始的 line。",
            "更新记录须显式 replace=true。audit 只读复算并列出所有受影响的下游编号。",
            "review 可传本地 references 数组文件，条目含 key、title、author、year、doi，核对 .bib 信息。"
            "核对字段一致性不证明文献真实性，排版与正式提交要求仍需运行编译门禁。",
        ],
    }


def _digest(obj: Any) -> str:
    data = json.dumps(obj, ensure_ascii=False, sort_keys=True, allow_nan=False, separators=(",", ":"))
    return hashlib.sha256(data.encode("utf-8")).hexdigest()


def _unique(pairs):
    obj = {}
    for key, value in pairs:
        if key in obj:
            raise ValueError(f"Duplicate JSON field {key!r}")
        obj[key] = value
    return obj


def _loads(text: str):
    result = json.loads(text, object_pairs_hook=_unique)
    # Disallow NaN, Infinity and overflows parsed by Python's permissive decoder.
    json.dumps(result, allow_nan=False)
    return result


def _string(value: Any, name: str) -> str:
    if not isinstance(value, str) or not value.strip() or any(ord(c) < 32 for c in value):
        raise ValueError(f"{name} must be a nonempty single line")
    return value.strip()


def _only(payload: dict, fields: set[str]) -> None:
    bad = set(payload) - fields
    if bad:
        raise ValueError(f"Unknown fields: {sorted(bad)}")


def _names(values: Any, label: str) -> list[str]:
    if not isinstance(values, list):
        raise ValueError(f"{label} must be an array")
    result = [_string(v, label) for v in values]
    if len(result) != len(set(result)):
        raise ValueError(f"Duplicate value in {label}")
    return result


def _path(ws: Path, name: str) -> Path:
    """Confine both user paths and paths in a pre-existing ledger to the workspace."""
    rel = Path(_string(name, "path").replace("\\", "/"))
    if rel.anchor or PureWindowsPath(name).anchor or ":" in name or ".." in rel.parts or not rel.parts:
        raise ValueError(f"Expected a workspace-relative file: {name}")
    path = ws
    for part in rel.parts:
        path = path / part
        if part.endswith((" ", ".")) or PureWindowsPath(part).is_reserved():
            raise ValueError(f"Invalid path component: {part}")
        try:
            info = path.lstat()
        except FileNotFoundError:
            continue
        if stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
            raise ValueError(f"Refusing linked path: {name}")
    if not path.resolve().is_relative_to(ws):
        raise ValueError(f"Outside workspace: {name}")
    return path


class _Files:
    """Hash exactly the bytes used to validate a record. Stream large data files."""

    def __init__(self, ws: Path):
        self.ws = ws
        self.hashes: dict[str, str] = {}

    def path(self, name: str) -> Path:
        return _path(self.ws, name)

    def read(self, name: str, *, text: bool = False) -> str:
        path = self.path(name)
        if not path.is_file() or not path.stat().st_size:
            raise ValueError(f"Missing or empty evidence: {name}")
        key = path.relative_to(self.ws).as_posix()
        if key.casefold() == _STORE:
            raise ValueError("The evidence store cannot be its own input")
        with path.open("rb") as fh:
            if text:
                data = fh.read()
                digest = hashlib.sha256(data).hexdigest()
            else:
                digest = hashlib.file_digest(fh, "sha256").hexdigest()
        if self.hashes.setdefault(key, digest) != digest:
            raise ValueError(f"Evidence changed while reading: {name}")
        return data.decode("utf-8-sig") if text else digest

    def json(self, name: str):
        return _loads(self.read(name, text=True))


def _number(value: Any, label: str) -> float:
    if not experiments._is_finite_number(value):
        raise ValueError(f"Expected a finite number for {label}")
    return float(value)


def _series(row: Any, n: int) -> list[float]:
    if not isinstance(row, list) or len(row) != n:
        raise ValueError(f"Expected exactly {n} values matching test_ids")
    return [_number(x, "validation") for x in row]


def _sample_ids(v: Any, key: str) -> list[str]:
    if not isinstance(v, list) or not v or any(type(x) not in (str, int) or not str(x).strip() for x in v):
        raise ValueError(f"{key} needs nonempty string or integer sample IDs")
    return _names([str(x) for x in v], key)


def _verify_values(v: dict, metric: str, runs: list[str]) -> tuple[dict[str, float], dict]:
    """Independent recomputation from one ordered set of evaluation cases."""
    if not isinstance(v, dict):
        raise ValueError("validation must be a JSON object")
    ids = _sample_ids(v.get("test_ids"), "test_ids")
    n = len(ids)
    mode = v.get("mode", "heldout")
    info = {"mode": mode, "count": n, "test_ids_sha256": _digest(ids)}
    scores = {}
    if mode == "aggregate":
        _only(v, {"mode", "test_ids", "values", "reduction"})
        funcs = {"sum": math.fsum, "mean": lambda xs: math.fsum(xs) / n, "min": min, "max": max}
        if v.get("reduction") not in funcs or not isinstance(v.get("values"), dict):
            raise ValueError("aggregate validation needs values by run and a sum, mean, min or max reduction")
        info["reduction"] = v["reduction"]
        for rid in runs:
            scores[rid] = funcs[v["reduction"]](_series(v["values"].get(rid), n))
    elif mode == "heldout":
        _only(v, {"mode", "train_ids", "test_ids", "predictions", "actual", "chronological"})
        train = _sample_ids(v.get("train_ids"), "train_ids")
        if set(train).intersection(ids):
            raise ValueError("Data leakage: train_ids overlap test_ids")
        if not isinstance(v.get("chronological", False), bool):
            raise ValueError("chronological must be a boolean")
        if v.get("chronological"):
            sequence = v["train_ids"] + v["test_ids"]
            if len({type(x) for x in sequence}) > 1 or sequence != sorted(sequence):
                raise ValueError("Time order violation: use ordered integer or ISO date IDs")
        if not isinstance(v.get("predictions"), dict):
            raise ValueError("Expected predictions by run_id")
        info.update(train_count=len(train), train_ids_sha256=_digest(train),
                    chronological=v.get("chronological", False))
        y = _series(v.get("actual"), n)
        mean = math.fsum(y) / n
        for rid in runs:
            pred = _series(v["predictions"].get(rid), n)
            errors = [p - a for p, a in zip(pred, y)]
            if metric == "mae":
                score = math.fsum(map(abs, errors)) / n
            elif metric == "accuracy":
                score = sum(e == 0 for e in errors) / n
            elif metric in ("mse", "rmse"):
                score = math.fsum(e * e for e in errors) / n
                if metric == "rmse":
                    score = math.sqrt(score)
            elif metric == "r2":
                total = math.fsum((a - mean) ** 2 for a in y)
                if total == 0:
                    raise ValueError("R2 undefined for constant targets")
                score = 1 - math.fsum(e * e for e in errors) / total
            else:
                raise ValueError("Supported holdout metrics: rmse, mae, mse, r2, accuracy")
            scores[rid] = score
    else:
        raise ValueError("Use mode=heldout or aggregate")
    return scores, info


def _compare(files: _Files, p: dict) -> dict:
    _only(p, {"id", "depends_on", "subproblem", "baseline", "candidates", "metric", "lower_is_better",
              "validation", "innovation"})
    sub = experiments._norm_sub(_string(p.get("subproblem"), "subproblem"))
    metric = _string(p.get("metric"), "metric")
    lower = p.get("lower_is_better")
    if not isinstance(lower, bool):
        raise ValueError("Set lower_is_better explicitly")
    baseline = _string(p.get("baseline"), "baseline")
    candidates = _names(p.get("candidates"), "candidates")
    if not candidates or baseline in candidates:
        raise ValueError("Choose at least one candidate distinct from the baseline")
    roles = {baseline: ("baseline",), **{rid: experiments._ALTERNATIVE_ROLES for rid in candidates}}
    innovation = p.get("innovation")
    if innovation is not None:
        if not isinstance(innovation, dict) or innovation.get("run_id") not in candidates:
            raise ValueError("innovation.run_id must name a candidate")
        _only(innovation, {"run_id", "change", "ablation"})
        _string(innovation.get("change"), "innovation.change")
        ablation = _string(innovation.get("ablation"), "innovation.ablation")
        if ablation in roles:
            raise ValueError("Specify a separate ablation experiment")
        roles[ablation] = ("ablation",)

    # Bind individual immutable ledger rows, so appending an unrelated trial
    # does not invalidate every figure and paragraph in the workspace.
    ledger = {}
    for line in files.path(_LEDGER).read_text(encoding="utf-8-sig").splitlines():
        if not line.strip():
            continue
        row = _loads(line)
        if not isinstance(row, dict) or not isinstance(row.get("metrics"), dict):
            raise ValueError("Malformed experiment ledger")
        rid = _string(row.get("run_id"), "run_id")
        if rid in ledger:
            raise ValueError(f"Duplicate run_id: {rid}")
        ledger[rid] = row

    scores, validation = _verify_values(files.json(p["validation"]), metric.lower(), list(roles))
    if validation["mode"] == "heldout" and lower != (metric.lower() in {"rmse", "mae", "mse"}):
        raise ValueError(f"Wrong direction for {metric}")
    data_hash = None
    evaluated = {}
    for rid, allowed in roles.items():
        trial = ledger.get(rid)
        if not trial or trial.get("subproblem") != sub or trial.get("model_role") not in allowed:
            raise ValueError(f"Run {rid} must be for {sub}, role in {allowed}")
        for kind in ("code", "data"):
            digest = files.read(trial[f"{kind}_file"])
            if trial.get(f"{kind}_sha256") not in (digest, digest[:16]):
                raise ValueError(f"Run {rid} {kind} digest differs from the experiment ledger")
            if kind == "data":
                if data_hash and digest != data_hash:
                    raise ValueError("Different data files across experiment runs")
                data_hash = digest
        for path in _names(trial.get("artifacts", []), "artifacts"):
            files.read(path)
        logged = _number(trial["metrics"].get(metric), f"{rid}.{metric}")
        observed = _number(scores[rid], f"{rid} validation")
        if not math.isclose(observed, logged, rel_tol=1e-8, abs_tol=1e-10):
            raise ValueError(f"Metric mismatch for {rid}: logged {logged}, independently calculated {observed}")
        gain = (scores[baseline] - observed) * (1 if lower else -1)
        evaluated[rid] = {
            "role": trial["model_role"], "method": trial["method_id"], "value": observed,
            "constraints_ok": trial["constraints_ok"] is True,
            "improvement": gain, "improvement_pct": gain / abs(scores[baseline]) * 100 if scores[baseline] else None,
            "ledger_sha256": _digest(trial), "seed": trial.get("seed"), "code": trial["code_file"],
            "data": trial["data_file"], "artifacts": trial.get("artifacts", []),
        }
    feasible = [r for r in [baseline, *candidates] if evaluated[r]["constraints_ok"]]
    if baseline not in feasible or len(feasible) < 2:
        raise ValueError("Need a feasible baseline and at least one feasible alternative")
    winner = (min if lower else max)(feasible, key=scores.get)
    result = {"subproblem": sub, "metric": metric, "lower_is_better": lower, "baseline": baseline,
              "winner": winner, "runs": evaluated, "validation": validation}
    if innovation is not None:
        rid = innovation["run_id"]
        diff = (scores[ablation] - scores[rid]) * (1 if lower else -1)
        if (rid not in feasible or not evaluated[ablation]["constraints_ok"] or
                diff <= 0 or evaluated[rid]["improvement"] <= 0):
            raise ValueError("Innovation claim requires feasible improvement over baseline and ablation")
        result["innovation"] = {**innovation, "gain_vs_ablation": diff}
    return result


def _artifact(files: _Files, p: dict, kind: str, parents: dict) -> dict:
    _only(p, {"id", "depends_on", "kind", "path", "script", "purpose", "paper_location"})
    if kind not in _ARTIFACTS:
        raise ValueError(f"Unknown artifact kind. Choose from {_ARTIFACTS}")
    files.read(p["path"])
    if kind in ("figure", "table", "clean", "result") and not parents:
        raise ValueError(f"A {kind} needs upstream depends_on records")
    if "script" in p or kind in ("figure", "table", "clean"):
        files.read(p["script"])
        if files.path(p["script"]) == files.path(p["path"]):
            raise ValueError("Provide the script separately from its output")
    if kind in ("figure", "table"):
        _string(p.get("purpose"), "purpose")
        _string(p.get("paper_location"), "paper_location")
    return {"path": p["path"]}


def _claim(files: _Files, p: dict, parents: dict) -> dict:
    _only(p, {"id", "depends_on", "comparison", "run_id", "quantity", "decimals", "locations"})
    parent = parents[p["comparison"]]
    if parent["kind"] != "comparison":
        raise ValueError("Claim requires a comparison")
    result = parent["details"]
    trial = result["runs"].get(p["run_id"])
    if not trial or not trial["constraints_ok"]:
        raise ValueError("Cannot cite an unknown or infeasible trial")
    quantity, decimals = p.get("quantity", "value"), p.get("decimals", 2)
    if quantity not in ("value", "improvement", "improvement_pct"):
        raise ValueError("Expected value, improvement or improvement_pct")
    if type(decimals) is not int or not 0 <= decimals <= 12:
        raise ValueError("decimals must be an integer between 0 and 12")
    if trial[quantity] is None:
        raise ValueError("Relative change is undefined for a zero baseline")
    value = _number(trial[quantity], quantity)
    literal = f"{value:.{decimals}f}" + ("%" if quantity == "improvement_pct" else "")
    locations = p.get("locations")
    if not isinstance(locations, list) or not locations or not all(isinstance(x, dict) for x in locations):
        raise ValueError("A claim needs at least one specific location in the manuscript")
    positions = []
    for loc in locations:
        _only(loc, {"path", "section", "quote", "line"})
        positions.append(manuscript.locate(files, loc, literal))
    return {"value": value, "displayed": literal, "metric": result["metric"], "locations": positions}


def _parents(action: str, payload: dict) -> list[str]:
    deps = _names(payload.get("depends_on", []), "depends_on")
    if action == "claim":
        cid = _string(payload.get("comparison"), "comparison")
        if cid not in deps:
            deps.insert(0, cid)
    return deps


def _build(ws: Path, action: str, payload: dict, records: dict) -> dict:
    files = _Files(ws)
    parents = {key: records[key] for key in _parents(action, payload)}
    if action == "compare":
        kind = "comparison"
        details = _compare(files, payload)
    elif action == "artifact":
        kind = _string(payload.get("kind"), "kind")
        details = _artifact(files, payload, kind, parents)
    elif action == "claim":
        kind = "claim"
        details = _claim(files, payload, parents)
    else:
        raise ValueError(f"Unexpected evidence operation {action}")
    record = {
        "kind": kind, "action": action, "payload": payload, "details": details,
        "files": files.hashes, "parents": {key: r["digest"] for key, r in parents.items()},
    }
    return dict(record, digest=_digest(record))


def _store(ws: Path) -> dict:
    path = _path(ws, _STORE)
    if not path.exists():
        return {}
    data = _loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(data, dict) or data.get("schema_version") != 1 or not isinstance(data.get("records"), dict):
        raise ValueError("Cannot use malformed or unsupported evidence store")
    records = data["records"]
    for key, rec in records.items():
        if (not isinstance(rec, dict) or not isinstance(rec.get("payload"), dict)
                or rec["payload"].get("id") != key or not isinstance(rec.get("parents"), dict)
                or not isinstance(rec.get("files"), dict) or not isinstance(rec.get("kind"), str)
                or not isinstance(rec.get("digest"), str) or rec.get("action") not in ("compare", "artifact", "claim")):
            raise ValueError(f"Malformed evidence record {key}")
    return records


def _save(ws: Path, records: dict) -> None:
    target = _path(ws, _STORE)
    content = json.dumps({"schema_version": 1, "records": records}, indent=2, ensure_ascii=False, allow_nan=False)
    tmp = tempfile.NamedTemporaryFile(dir=target.parent, mode="w", encoding="utf-8", delete=False)
    try:
        with tmp:
            tmp.write(content + "\n")
            tmp.flush()
            os.fsync(tmp.fileno())
        os.replace(tmp.name, target)
    finally:
        Path(tmp.name).unlink(missing_ok=True)


def _audit(ws: Path, records: dict, targets: list[str], require: list[str]) -> dict:
    """Rebuild the selected subgraph, in dependency order, without saving anything."""
    checked, active, stale, findings = [], set(), set(), []
    visited = set()

    def visit(key):
        if key in visited:
            return
        if key in active:
            raise ValueError(f"Circular evidence dependency at {key}")
        if key not in records:
            raise ValueError(f"Unknown evidence ID {key}")
        active.add(key)
        rec = records[key]
        for parent in rec["parents"]:
            visit(parent)
        active.remove(key)
        checked.append(key)
        visited.add(key)
        affected = [k for k, old in rec["parents"].items() if k in stale or records[k]["digest"] != old]
        if affected:
            findings.append({"id": key, "code": "stale_upstream", "parents": affected})
            stale.add(key)
            return
        try:
            actual = _build(ws, rec["action"], rec["payload"], records)
            if actual == rec:
                return
            changed = [f for f, digest in rec["files"].items() if actual["files"].get(f) != digest]
            findings.append({"id": key, "code": "changed_files" if changed else "changed_record",
                             "files": changed})
        except _ERRORS as exc:
            findings.append({"id": key, "code": "invalid_evidence", "error": str(exc)})
        stale.add(key)

    for key in targets:
        visit(key)
    kinds = {records[key]["kind"] for key in checked if key not in stale}
    for kind in require:
        if kind not in kinds:
            findings.append({"code": "missing_evidence", "kind": kind})
    if not checked:
        findings.append({"code": "empty_evidence"})
    return {"ok": not findings, "findings": findings, "checked": checked, "count": len(checked),
            "stale": [k for k in checked if k in stale], "valid_kinds": sorted(kinds)}


def _register(ws: Path, action: str, p: dict) -> dict:
    """Serialize commits across local agents. File locks are released on process exit."""
    key = _string(p.get("id"), "id")
    if key != p["id"]:
        raise ValueError("Remove leading and trailing spaces from id")
    replace = p.pop("replace", False)
    if type(replace) is not bool:
        raise ValueError("replace must be a boolean")
    deps = _parents(action, p)
    with _path(ws, ".mh/evidence.lock").open("a+b") as lock:
        lock.seek(0)
        if os.name == "nt":
            import msvcrt
            msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        records = _store(ws)
        if deps:
            audit = _audit(ws, records, deps, [])
            if key in audit["checked"]:
                raise ValueError(f"Dependency cycle for {key}")
            if not audit["ok"]:
                return dict(audit, error="Revalidate upstream evidence before recording a descendant")
        new = _build(ws, action, p, records)
        previous = records.get(key)
        if previous == new:
            return {"ok": True, "id": key, "changed": False, "record": new}
        if previous and not replace:
            raise ValueError(f"Evidence {key} exists. Review changes before supplying replace=true")
        if previous and previous["kind"] != new["kind"]:
            raise ValueError("Use a new ID for a different evidence kind")
        records[key] = new
        _save(ws, records)
    return {"ok": True, "id": key, "changed": True, "record": new}


def run(workspace: Path, action: str, payload: dict | None = None) -> dict[str, Any]:
    """Register, trace or verify evidence; return structured failures for CLI and MCP."""
    try:
        if action == "help":
            return _help()
        if action not in ACTIONS or (payload is not None and not isinstance(payload, dict)):
            raise ValueError(f"Use an action in {ACTIONS} and an object payload")
        p = dict(payload) if payload is not None else {}
        ws = Path(workspace).resolve(strict=True)
        spec = _Files(ws).json(_SPEC)
        if (not isinstance(spec, dict) or not isinstance(spec.get("intake"), dict)
                or spec["intake"].get("confirmed") is not True):
            raise ValueError("Evidence operations require a confirmed workspace intake")
        if action in ("compare", "artifact", "claim"):
            return _register(ws, action, p)
        records = _store(ws)
        if action == "trace":
            _only(p, {"id"})
            result = _audit(ws, records, [_string(p.get("id"), "id")], [])
            result["chain"] = {key: records[key] for key in result["checked"]}
        else:
            if action == "audit":
                _only(p, {"require", "review", "paper", "references"})
            else:
                _only(p, {"paper", "references"})
            if type(p.get("review", False)) is not bool:
                raise ValueError("review must be a boolean")
            required = _names(p.get("require", []), "require")
            result = _audit(ws, records, list(records), required)
            if action == "review" or p.get("review"):
                review = manuscript.review(_Files(ws), spec, p, records)
                result["review"] = review
                result["findings"].extend(review["findings"])
                result["ok"] = result["ok"] and review["ok"]
        if not result["ok"]:
            result["error"] = "Resolve evidence findings before delivery"
        return result
    except _ERRORS as exc:
        return {"ok": False, "error": str(exc), "findings": [{"code": "invalid_input", "error": str(exc)}]}

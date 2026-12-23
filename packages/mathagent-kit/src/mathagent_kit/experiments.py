"""Versioned Per-Subproblem Experiment Ledger & Baseline-vs-Improved Arena (`EXPERIMENT_LEDGER.jsonl`).

Tracks reproducible Baseline -> Candidate -> Improved -> Final experiment progression per subproblem.
"""

from __future__ import annotations

import ast
import hashlib
import json
import math
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from . import progress
from .local_lock import append_line, atomic_write

_VALID_ROLES = ("baseline", "candidate", "improved", "final", "ablation", "sensitivity", "observation", "scenario", "diagnostic")
_ALTERNATIVE_ROLES = ("candidate", "improved", "final")
_ARENA_ROLES = ("baseline", *_ALTERNATIVE_ROLES)
_SUB_RE = re.compile(r"^(?:q|p|rq|s)?(\d+)$", re.I)


def _is_finite_number(v: Any) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(float(v))


def _arena_path(ws: Path, sub: str) -> Path:
    if not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,47}",sub):
        raise ValueError("Invalid subproblem ID")
    sub_num = re.sub(r"^q", "", sub)
    return ws.resolve() / "figures" / f"problem_{sub_num}_arena.json"


def _read_arena(ws: Path, sub: str) -> dict[str, Any] | None:
    ap = _arena_path(ws, sub)
    if not ap.is_file():
        return None
    try:
        obj = json.loads(ap.read_text(encoding="utf-8"))
        return obj if isinstance(obj, dict) else None
    except Exception:
        return None


def _norm_sub(subproblem: str) -> str:
    s = (subproblem or "q1").strip().lower()
    m = _SUB_RE.match(s)
    return f"q{m.group(1)}" if m else s


def _sha256_file(path: Path | None) -> str:
    if not path or not path.is_file():
        return ""
    try:
        with path.open("rb") as stream:
            return hashlib.file_digest(stream, "sha256").hexdigest()[:16]
    except OSError:
        return ""


def _dependencies(ws, script, artifacts):
    """Track local imports and recorded outputs, without executing the solver."""
    from .evidence import _path
    hashes = {}
    for name in artifacts or ():
        path = _path(ws, name)
        if path.is_file():
            with path.open("rb") as stream:
                hashes[path.relative_to(ws).as_posix()] = hashlib.file_digest(stream, "sha256").hexdigest()
    if not script or not script.is_relative_to(ws) or script.suffix.lower() != ".py":
        return hashes
    queue = [script.relative_to(ws)]
    seen = set()
    while queue:
        rel = queue.pop()
        if rel in seen:
            continue
        seen.add(rel)
        path = _path(ws, rel.as_posix())
        if not path.is_file():
            continue
        body = path.read_bytes()
        if path != script:
            hashes[rel.as_posix()] = hashlib.sha256(body).hexdigest()
        try:
            tree = ast.parse(body)
        except (SyntaxError, UnicodeError, RecursionError):
            continue
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                modules = [item.name for item in node.names]
            elif isinstance(node, ast.ImportFrom):
                prefix = node.module or ""
                modules = [prefix] if prefix else []
                modules.extend((prefix + "." + item.name).lstrip(".") for item in node.names if item.name != "*")
            else:
                continue
            level = getattr(node, "level", 0)
            if level > len(rel.parents):
                continue
            roots = (rel.parents[level-1],) if level else (rel.parent, Path("code"), Path())
            for module in modules:
                for root in roots:
                    candidate = root / module.replace(".", "/")
                    for item in (candidate.with_suffix(".py"), candidate / "__init__.py"):
                        if item not in seen and (ws / item).is_file():
                            queue.append(item)
    return hashes


def _changed_inputs(ws, run, cache):
    from .evidence import _path
    tracked = {run[k + "_file"]: run.get(k + "_sha256") for k in ("code", "data") if run.get(k + "_file")}
    tracked.update(run.get("dependency_sha256", {}))
    changed = []
    for name, expected in tracked.items():
        if name not in cache:
            path = _path(ws, name)
            cache[name] = None
            if path.is_file():
                with path.open("rb") as stream:
                    cache[name] = hashlib.file_digest(stream, "sha256").hexdigest()
        if not cache[name] or expected not in (cache[name], cache[name][:16]):
            changed.append(name)
    return changed


def _ledger_path(ws: Path) -> Path:
    return ws.resolve() / "EXPERIMENT_LEDGER.jsonl"


def _read_entries(ws: Path) -> list[dict[str, Any]]:
    lp = _ledger_path(ws)
    if not lp.is_file():
        return []
    out: list[dict[str, Any]] = []
    from .evidence import _loads
    for i, ln in enumerate(lp.read_text(encoding="utf-8-sig").splitlines(), 1):
        if not ln.strip():
            continue
        try:
            obj = _loads(ln)
        except ValueError as exc:
            raise ValueError(f"实验记录第 {i} 行损坏，不能跳过或继续追加。") from exc
        if not isinstance(obj, dict):
            raise ValueError(f"实验记录第 {i} 行应是 JSON 对象。")
        out.append(obj)
    return out


def _write_summary(ws: Path, entries: list[dict[str, Any]]) -> None:
    by_sub: dict[str, list[dict[str, Any]]] = {}
    for e in entries:
        by_sub.setdefault(str(e.get("subproblem", "q1")), []).append(e)
    summary = {
        "schema_version": 1,
        "updated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "total_runs": len(entries),
        "subproblems": {
            sub: {
                "run_count": len(runs),
                "roles": sorted({str(r.get("model_role", "")) for r in runs}),
                "has_baseline": any(r.get("model_role") == "baseline" and r.get("constraints_ok", True) for r in runs),
                "has_improved_or_final": any(r.get("model_role") in ("improved", "final", "candidate") and r.get("constraints_ok", True) for r in runs),
                "latest_run_id": runs[-1].get("run_id"),
                "final_run_id": next((r.get("run_id") for r in reversed(runs) if r.get("model_role") == "final"), None),
            }
            for sub, runs in sorted(by_sub.items())
        },
    }
    out = ws.resolve() / "figures" / "EXPERIMENT_SUMMARY.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    atomic_write(out, json.dumps(summary, ensure_ascii=False, indent=2) + "\n")


def _serialized(fn):
    from functools import wraps
    from .local_lock import acquire
    @wraps(fn)
    def locked(ws, *args, **kwargs):
        from .evidence import _path
        ws=Path(ws).resolve()
        try:
            lock=_path(ws,".mh/experiments.lock")
            lock.parent.mkdir(exist_ok=True,parents=True)
            _path(ws,"EXPERIMENT_LEDGER.jsonl")
            _path(ws, "figures/EXPERIMENT_SUMMARY.json")
            with acquire(lock):
                return fn(ws,*args,**kwargs)
        except (OSError,ValueError,TypeError,KeyError,OverflowError) as e:
            return {"ok":False,"error":str(e)}
    return locked


def _study(ws,sub):
    from . import evidence, inquiry
    files=evidence._Files(ws)
    if not files.path(evidence._SPEC).is_file():
        return None,None
    answers=files.json(evidence._SPEC)["intake"]
    revision=inquiry.frozen_revision(files,answers,sub)
    if revision:
        return revision,files.json(inquiry.PLAN)[sub]
    if answers.get("subproblem_plans",{}).get(sub,{}).get("contribution")=="ablation":
        plan=files.json(inquiry.PLAN)[sub]
        if not any(t["subproblem"]==sub for t in _read_entries(ws)) or plan.get("protocol"):
            return None,plan
    return None,None


def _log_experiment(
    ws: Path,
    subproblem: str,
    model_role: str,
    method_id: str,
    metrics: dict[str, Any],
    *,
    code_file: str = "",
    data_file: str = "",
    seed: int | None = 42,
    constraints_ok: bool = True,
    max_violation: float = 0.0,
    runtime_sec: float | None = None,
    notes: str = "",
    artifacts: list[str] | None = None,
    run_id: str = "",
    _promoted_from: str | None = None,
) -> dict[str, Any]:
    """Append an immutable experiment run entry to `EXPERIMENT_LEDGER.jsonl`."""
    ws = ws.resolve()
    sub = _norm_sub(subproblem)
    role = (model_role or "candidate").strip().lower()
    if role not in _VALID_ROLES:
        return {"ok": False, "error": f"Invalid model_role '{model_role}'. Valid: {_VALID_ROLES}"}
    if not isinstance(metrics, dict) or not metrics:
        return {"ok": False, "error": "`metrics` must be a non-empty JSON object of quantitative metrics"}
    if type(constraints_ok)!=bool or not _is_finite_number(max_violation) or max_violation<0:
        raise ValueError("约束状态须为布尔值，最大违反量必须为有限非负数。")
    from . import evidence, innovation
    files = evidence._Files(ws)
    if files.path(evidence._LEDGER).is_file():
        for index,line in enumerate(files.path(evidence._LEDGER).read_text(encoding="utf-8-sig").splitlines(),1):
            if line.strip() and not isinstance(evidence._loads(line),dict):
                raise ValueError(f"台账第 {index} 行格式异常，保留原文并核查。")
    revision,plan = _study(ws,sub)
    if revision and (not code_file or not data_file or not files.path(code_file).is_file() or not files.path(data_file).is_file()):
        raise ValueError("新实验须指定当前工作区内的实际代码和数据输入。")

    entries = _read_entries(ws)
    existing_ids = {str(e.get("run_id") or "").strip() for e in entries if e.get("run_id")}
    explicit_rid = (run_id or "").strip()
    alias = None
    if explicit_rid:
        if any(e.get("subproblem")==sub and explicit_rid in (e.get("run_id"),e.get("run_alias")) for e in entries):
            return {"ok": False, "error": f"Duplicate run_id '{explicit_rid}' for {sub}"}
        if explicit_rid in existing_ids:
            # Keep global identifiers unique for paper bindings. Local design
            # and validation files use their original question-scoped names.
            alias,explicit_rid = explicit_rid, f"{sub}__{explicit_rid}"
            if explicit_rid in existing_ids:
                raise ValueError(f"Duplicate qualified ID {explicit_rid}. Choose a new run ID.")
        rid = explicit_rid
    else:
        seq = sum(1 for e in entries if e.get("subproblem") == sub) + 1
        while f"{sub}_{role}_{seq:03d}" in existing_ids:
            seq += 1
        rid = f"{sub}_{role}_{seq:03d}"

    if plan and role not in ("sensitivity","final","diagnostic","observation","scenario") and (
            plan.get("protocol") or not revision):
        protocol=innovation.preflight(files,plan)
        local=alias or rid
        if local in protocol["receipts"]:
            required={protocol["receipts"][local]}
            if role=="baseline" and "calibration" in protocol:
                required.add(protocol["calibration"])
            if required-set(artifacts or []) or not all(files.path(name).is_file() for name in required):
                raise ValueError(f"{local} 缺少实际的实验回执或校准。须在 artifacts 登记 {sorted(required)}。")
    selection={}
    if revision and plan.get("arena"):
        from . import competition
        if role=="final":
            if not _promoted_from:
                raise ValueError("请先核验比较，再用 promote 保留原模型或选取通过对照的候选。")
            selection=competition.selection(files,plan,entries,sub,revision,_promoted_from)
            original=next(r for r in entries if r["run_id"]==_promoted_from)
            if (model_role!="final" or metrics!=original["metrics"] or method_id!=original["method_id"]
                    or data_file!=original["data_file"] or code_file!=original["code_file"] or not constraints_ok
                    or set(artifacts or ())!=set(original["artifacts"])):
                raise ValueError("定稿必须保持原始运行及产物。")
        elif role in ("baseline","candidate","improved","ablation"):
            competition.log_check(files,plan,alias or rid,role,artifacts or [],runtime_sec)
    code_p = (ws / code_file) if code_file and not Path(code_file).is_absolute() else (Path(code_file) if code_file else None)
    data_p = (ws / data_file) if data_file and not Path(data_file).is_absolute() else (Path(data_file) if data_file else None)

    record = {
        "run_id": rid,
        "subproblem": sub,
        "model_role": role,
        "method_id": (method_id or "custom").strip(),
        "metrics": metrics,
        "constraints_ok": bool(constraints_ok),
        "max_violation": float(max_violation),
        "seed": seed,
        "runtime_sec": round(float(runtime_sec), 4) if runtime_sec is not None else None,
        "code_file": code_file,
        "code_sha256": _sha256_file(code_p),
        "data_file": data_file,
        "data_sha256": _sha256_file(data_p),
        "dependency_sha256": _dependencies(ws, code_p, artifacts),
        "artifacts": list(artifacts or []),
        "notes": notes.strip(),
        "timestamp": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }
    if selection:
        record.update(selection)
    if alias:
        record["run_alias"]=alias
    if revision:
        record["revision"]=revision
    try:
        line = json.dumps(record, ensure_ascii=False, allow_nan=False)
    except (TypeError, ValueError) as exc:
        return {"ok": False, "error": f"Invalid experiment record: {exc}"}
    lp = _ledger_path(ws)
    lp.parent.mkdir(parents=True, exist_ok=True)
    append_line(lp, line)

    entries.append(record)
    _write_summary(ws, entries)
    try:
        progress.append_event(ws, "experiment_run", f"[{sub}/{role}] {method_id} ({rid}) -> {list(metrics.items())[:3]}", stage="code")
    except Exception:
        pass
    return {"ok": True, "entry": record, "ledger_path": str(lp)}


log_experiment = _serialized(_log_experiment)


def list_experiments(ws: Path, *, subproblem: str = "", role: str = "") -> dict[str, Any]:
    """List experiment runs optionally filtered by subproblem and/or role."""
    ws = ws.resolve()
    entries = _read_entries(ws)
    sub_f = _norm_sub(subproblem) if subproblem else ""
    role_f = (role or "").strip().lower()
    active = {e["subproblem"]: e["run_id"] for e in entries if e.get("model_role")=="final"}
    filtered = [
        e for e in entries
        if e.get("model_role")!="final" or e["run_id"]==active[e["subproblem"]]
        if (not sub_f or e.get("subproblem") == sub_f)
        and (not role_f or e.get("model_role") == role_f)
    ]
    return {
        "ok": True,
        "count": len(filtered),
        "total_runs": len(entries),
        "ledger_path": str(_ledger_path(ws)),
        "active_final": active,
        "items": filtered,
    }


def _feasible_baseline(runs: list[dict[str, Any]]) -> dict[str, Any] | None:
    for run in reversed(runs):
        if run.get("model_role") == "baseline" and run.get("constraints_ok", True) is True:
            return run
    return None


def _compare_subproblem(
    ws: Path,
    subproblem: str,
    *,
    primary_metric: str = "",
    lower_is_better: bool | None = True,
    diagnostic_baseline: str = "",
) -> dict[str, Any]:
    """Compare all candidate/improved/final runs for a subproblem against its feasible Baseline run."""
    ws = ws.resolve()
    sub = _norm_sub(subproblem)
    runs = list_experiments(ws, subproblem=sub)["items"]
    revision,plan = _study(ws,sub)
    if revision:
        runs=[r for r in runs if r.get("revision")==revision]
        if not plan.get("comparison"):
            raise ValueError("本问未登记同口径增益比较，按研究设计执行 evidence verify 和 design final。")
        if (primary_metric and primary_metric!=plan["metric"]) or lower_is_better is not plan["lower_is_better"]:
            raise ValueError("所选主指标或改进方向与预登记不符。")
        primary_metric=plan["metric"]
    if not runs:
        return {"ok": False, "error": f"No experiment runs logged for subproblem '{sub}'"}

    if len({r.get("run_id") for r in runs}) != len(runs):
        return {"ok": False, "error": f"Duplicate run_id in subproblem '{sub}'"}
    cache = {}
    stale = {r["run_id"]: paths for r in runs if (paths := _changed_inputs(ws, r, cache))}
    runs = [r for r in runs if r["run_id"] not in stale]
    base = _feasible_baseline(runs)
    if base and lower_is_better is not None:
        selected_metric = primary_metric or next((k for k,v in base["metrics"].items() if _is_finite_number(v)),None)
        baselines = [r for r in runs if r["model_role"]=="baseline" and r.get("constraints_ok") is True
                     and _is_finite_number(r["metrics"].get(selected_metric))]
        if baselines:
            base = (min if lower_is_better else max)(baselines,key=lambda r:r["metrics"][selected_metric])
    if base is None and isinstance(diagnostic_baseline, str) and diagnostic_baseline.strip():
        # A deliberate failing control can show a violation, never a percentage gain.
        base = next((r for r in reversed(runs) if r.get("model_role") == "baseline"
                     and r.get("constraints_ok") is False), None)
    if base is None:
        return {"ok": False, "stale_runs": stale,
                "error": f"No current feasible baseline run (constraints_ok=True) logged for subproblem '{sub}'"}
    diagnostic = not base.get("constraints_ok", True)
    base_metrics = base.get("metrics") or {}

    arena_runs = [r for r in runs if r.get("model_role") in (*_ARENA_ROLES, "ablation")]
    comparisons: list[dict[str, Any]] = []
    for r in arena_runs:
        role_norm = str(r.get("model_role") or "").strip().lower()
        m = r.get("metrics") or {}
        deltas: dict[str, Any] = {}
        for k, v in m.items():
            if _is_finite_number(v) and _is_finite_number(base_metrics.get(k)):
                bv = float(base_metrics[k])
                diff = float(v) - bv
                pct = (diff / abs(bv) * 100.0) if abs(bv) > 1e-12 else None
                if diagnostic:
                    continue
                deltas[k] = {
                    "value": round(float(v), 6),
                    "baseline": round(bv, 6),
                    "delta": round(diff, 6),
                    "delta_pct": round(pct, 3) if pct is not None else None,
                }
        comparisons.append({
            "run_id": r["run_id"],
            "model_role": role_norm,
            "method_id": r["method_id"],
            "constraints_ok": bool(r.get("constraints_ok", True)),
            "metrics": m,
            "deltas_vs_baseline": deltas,
        })

    # Recommend winner only by comparing feasible alternatives against the feasible baseline
    metric_key = (primary_metric or "").strip() or next(
        (k for k, v in base_metrics.items() if _is_finite_number(v)),
        "",
    )
    best_run_id = None
    equivalent = []
    margin = None
    if not metric_key or not _is_finite_number(base_metrics.get(metric_key)):
        return {"ok": False, "error": f"Missing numeric baseline metric '{metric_key}' for '{sub}'"}
    if lower_is_better is not None:
        feasible_alternatives = [
            c for c in comparisons
            if c["model_role"] in _ALTERNATIVE_ROLES
            and c["constraints_ok"]
            and _is_finite_number(c["metrics"].get(metric_key))
        ]
        if feasible_alternatives:
            choose = min if lower_is_better else max
            winner = choose(feasible_alternatives if diagnostic else [base, *feasible_alternatives], key=lambda c: c["metrics"][metric_key])
            best_run_id = winner["run_id"]
            ordered=sorted([base,*feasible_alternatives] if not diagnostic else feasible_alternatives,
                           key=lambda c:c["metrics"][metric_key],reverse=not lower_is_better)
            equivalent=[r["run_id"] for r in ordered if math.isclose(
                r["metrics"][metric_key],winner["metrics"][metric_key],rel_tol=1e-12,abs_tol=1e-12)]
            if len(ordered)>1:
                margin=abs(ordered[0]["metrics"][metric_key]-ordered[1]["metrics"][metric_key])

    arena = {
        "ok": True,
        "subproblem": sub,
        "baseline_run_id": base["run_id"],
        "has_explicit_baseline": True,
        "diagnostic_baseline": diagnostic_baseline.strip() if diagnostic else None,
        "primary_metric": metric_key,
        "lower_is_better": lower_is_better,
        "recommended_winner": best_run_id,
        "equivalent_runs": equivalent,
        "runner_up_margin": margin,
        "scope": "仅为台账描述。按同一留出样本复算并核对信息、成本、预算、并列与可行性后再作结论。",
        "stale_runs": stale,
        "comparisons": comparisons,
    }
    if revision and plan.get("arena"):
        from . import competition,evidence
        arena.update(metric_leader=best_run_id,recommended_winner=None)
        try:
            verdict,digest=competition.decision(evidence._Files(ws),plan,sub,revision)
            selected=next((r["run_id"] for r in runs if r.get("run_alias",r["run_id"])==verdict["selected"]),None)
            arena.update(recommended_winner=selected,selection_digest=digest,
                         selection_basis=verdict["instruction"])
        except evidence._ERRORS as exc:
            arena["selection_pending"]=str(exc)
    arena_p = _arena_path(ws, sub)
    arena_p.parent.mkdir(parents=True, exist_ok=True)
    atomic_write(arena_p, json.dumps(arena, ensure_ascii=False, indent=2) + "\n")
    arena["arena_json"] = str(arena_p)
    return arena


compare_subproblem = _serialized(_compare_subproblem)


@_serialized
def promote_experiment(
    ws: Path,
    run_id: str,
    *,
    notes: str = "",
    primary_metric: str | None = None,
    lower_is_better: bool | None = None,
    diagnostic_baseline: str = "",
) -> dict[str, Any]:
    """Promote an existing feasible candidate/improved run as the official `final` run for its subproblem."""
    ws = ws.resolve()
    rid = (run_id or "").strip()
    if not rid:
        return {"ok": False, "error": "run_id is required"}
    entries = _read_entries(ws)
    matches = [e for e in entries if str(e.get("run_id") or "").strip() == rid]
    if not matches:
        return {"ok": False, "error": f"run_id '{rid}' not found in EXPERIMENT_LEDGER.jsonl"}
    if len(matches) > 1:
        return {"ok": False, "error": f"Duplicate run_id '{rid}' found in EXPERIMENT_LEDGER.jsonl; cannot promote ambiguously"}
    target = matches[0]
    if target.get("model_role") not in ("baseline","candidate", "improved"):
        return {"ok":False,"error":"仅可选择已测的正式模型。"}
    if target.get("constraints_ok", True) is not True:
        return {"ok": False, "error": f"Cannot promote '{rid}': constraints_ok is False (max_violation={target.get('max_violation')})"}

    sub = _norm_sub(str(target.get("subproblem") or "q1"))
    revision,plan = _study(ws,sub)
    if target["model_role"]=="baseline" and not (revision and plan.get("arena")):
        return {"ok":False,"error":"仅已登记对照及淘汰判据的比较允许保留基线。"}
    if revision and (target.get("revision")!=revision or not plan.get("comparison")):
        raise ValueError("仅支持与当前已冻结增益设计一致的候选晋级。")
    runs = [e for e in entries if e.get("subproblem") == sub]
    if revision:
        runs=[r for r in runs if r.get("revision")==revision]
    if len({r.get("run_id") for r in runs}) != len(runs):
        return {"ok": False, "error": f"Duplicate run_id in subproblem '{sub}'"}
    base = _feasible_baseline(runs)
    if base is None and isinstance(diagnostic_baseline, str) and diagnostic_baseline.strip():
        # A deliberate failing control can show a violation, never a percentage gain.
        base = next((r for r in reversed(runs) if r.get("model_role") == "baseline"
                     and r.get("constraints_ok") is False), None)
    if base is None:
        return {"ok": False, "error": f"No feasible baseline run logged for subproblem '{sub}'"}
    prev_arena = _read_arena(ws, sub) or {}
    shared_metrics = [
        k for k, value in (base.get("metrics") or {}).items()
        if _is_finite_number(value) and _is_finite_number((target.get("metrics") or {}).get(k))
    ]
    if not shared_metrics:
        return {"ok": False, "error": "Baseline and selected run share no numeric metric"}
    eff_primary = primary_metric or (plan["metric"] if revision else prev_arena.get("primary_metric")) or shared_metrics[0]
    if eff_primary not in shared_metrics:
        return {"ok": False, "error": f"Both runs need a numeric '{eff_primary}' metric"}
    eff_lower = lower_is_better
    if revision:
        eff_lower=plan["lower_is_better"] if eff_lower is None else eff_lower
        if eff_primary!=plan["metric"] or eff_lower is not plan["lower_is_better"]:
            raise ValueError("晋级标准不符合已确认的指标或方向。")
    if eff_lower is None and prev_arena.get("primary_metric") == eff_primary:
        if isinstance(prev_arena.get("lower_is_better"), bool):
            eff_lower = prev_arena["lower_is_better"]

    cache = {}
    for run in (target, base):
        changed = _changed_inputs(ws, run, cache)
        if changed:
            return {"ok":False,"error":f"{changed} 已改变，复算并登记新运行后才能选为最终方案。"}
    latest = next((r for r in reversed(runs) if r["model_role"]=="final"),None)
    previous_id = f"{sub}_final_from_{rid}"
    if latest and (latest["run_id"]==previous_id or latest["run_id"].startswith(previous_id+"__rev")):
        return dict(ok=False, error="该运行已经是当前最终方案，未重复登记。", promoted_from=rid, final_entry=latest, arena=prev_arena, unchanged=True)
    if any(r["run_id"]==previous_id for r in runs):
        previous_id+=f"__rev{len(runs)+1}"
    promoted = _log_experiment(
        ws,
        sub,
        "final",
        str(target["method_id"]),
        dict(target["metrics"]),
        code_file=str(target.get("code_file") or ""),
        data_file=str(target.get("data_file") or ""),
        seed=target.get("seed"),
        constraints_ok=True,
        max_violation=float(target.get("max_violation") or 0.0),
        runtime_sec=target.get("runtime_sec"),
        notes=notes or f"Promoted from {rid}",
        artifacts=list(target.get("artifacts") or []),
        run_id=previous_id,
        _promoted_from=rid,
    )
    if not promoted.get("ok"):
        return {
            "ok": False,
            "error": promoted.get("error", f"Failed to promote '{rid}'"),
            "promoted_from": rid,
        }

    arena = _compare_subproblem(ws, sub, primary_metric=eff_primary, lower_is_better=eff_lower,
                                diagnostic_baseline=diagnostic_baseline)
    if not arena.get("ok"):
        arena.setdefault("arena_json", None)
    return {
        "ok": True,
        "promoted_from": rid,
        "final_entry": promoted.get("entry"),
        "arena": arena,
    }

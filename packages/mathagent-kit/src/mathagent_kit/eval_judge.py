"""ModelingJudge — Engineering evidence coverage (not a competition grade).

Scores any competition workspace objectively across 6 dimensions (total = 100 pts):
  1. problem_and_constraints (15 pts): PROBLEM_ANALYSIS/TOPIC_PLAN, SUBPROBLEM_DAG, PARAMETER_SOURCES, DECISION_LOG
  2. math_rigor_and_sanity   (20 pts): MODELING_REPORT, 6-dim risk probe pass, SymPy dimensional/invariant sanity
  3. baseline_and_arena      (20 pts): EXPERIMENT_LEDGER with feasible Baseline + Improved/Final同口径 comparison
  4. sensitivity_robustness  (15 pts): Sensitivity/robustness evidence & L4 parameter sweep coverage
  5. claim_traceability      (15 pts): CLAIM_TRACE.md exact verification against ledger & manuscript
  6. figure_evidence_chain   (15 pts): [RESULT]+[COMPARE]+[VALIDATE] triplet check + rendered figures
"""

from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from . import decisions, experiments, modeling_kb, paths


def list_benchmark_cases() -> dict[str, Any]:
    fp = paths.BENCHMARKS_DIR / "modeling_eval" / "cases.json"
    if not fp.is_file():
        return {"ok": False, "error": f"Benchmark catalog missing: {fp}", "cases": []}
    data = json.loads(fp.read_text(encoding="utf-8"))
    return {"ok": True, "count": len(data.get("cases", [])), **data}


def _import_shared_script(module_name: str) -> Any:
    sdir = str(paths.VENDOR_SCRIPTS_DIR)
    if sdir not in sys.path:
        sys.path.insert(0, sdir)
    return __import__(module_name)


def evaluate_workspace(ws: Path) -> dict[str, Any]:
    """Score a workspace on the 100-point 6-dimension ModelingJudge rubric."""
    ws = ws.resolve()
    breakdown: dict[str, dict[str, Any]] = {}

    # 1. Problem analysis, DAG, parameters & decisions (15 pts)
    p1 = 0
    p1_notes: list[str] = []
    if (ws / "PROBLEM_ANALYSIS.md").is_file() or (ws / "TOPIC_PLAN.md").is_file():
        p1 += 6
    else:
        p1_notes.append("Missing PROBLEM_ANALYSIS.md / TOPIC_PLAN.md")
    if (ws / "SUBPROBLEM_DAG.json").is_file():
        p1 += 3
    else:
        p1_notes.append("No SUBPROBLEM_DAG.json")
    dec_info = decisions.list_decisions(ws)
    if dec_info.get("decided_count", 0) > 0:
        p1 += 3
    else:
        p1_notes.append("No finalized DECISION_LOG entries")
    if (ws / "PARAMETER_SOURCES.json").is_file() or (ws / "PROBLEM_FACTS.json").is_file():
        p1 += 3
    else:
        p1_notes.append("No PARAMETER_SOURCES.json / PROBLEM_FACTS.json")
    breakdown["problem_and_constraints"] = {"score": p1, "max": 15, "notes": p1_notes}

    # 2. Math rigor, 6-dim risk probe & SymPy sanity (20 pts)
    p2 = 0
    p2_notes: list[str] = []
    if (ws / "MODELING_REPORT.md").is_file():
        p2 += 7
    else:
        p2_notes.append("Missing MODELING_REPORT.md")
    risk_mod = _import_shared_script("model_risk_probe")
    risk_res = risk_mod.probe_workspace_risks(ws, write_report=False)
    if risk_res.get("returncode") == 0:
        p2 += 7 if risk_res.get("medium_risk_count", 0) == 0 else 5
    elif risk_res.get("returncode") == 1:
        p2_notes.append(f"Risk probe found {risk_res.get('high_risk_count')} high risk(s)")
    else:
        p2_notes.append("Risk probe skipped")
    sanity_mod = _import_shared_script("math_sanity_check")
    sanity_res = sanity_mod.run_math_sanity(ws, require_results=True)
    if sanity_res.get("returncode") == 0:
        p2 += 6
    elif sanity_res.get("returncode") == 1:
        p2_notes.append("SymPy dimensional/invariant violation")
    else:
        p2 += 2  # Neutral partial credit if no explicit sanity spec declared
        p2_notes.append("No MATH_SANITY_SPEC.json declared")
    breakdown["math_rigor_and_sanity"] = {"score": min(20, p2), "max": 20, "notes": p2_notes}

    # 3. Baseline -> Improved Arena (20 pts)
    p3 = 0
    p3_notes: list[str] = []
    exp_list = experiments.list_experiments(ws)
    arena_mod = _import_shared_script("baseline_arena_check")
    arena_res = arena_mod.evaluate_baseline_arena(ws)
    if exp_list.get("total_runs", 0) > 0:
        p3 += 6
    else:
        p3_notes.append("No EXPERIMENT_LEDGER.jsonl runs logged")
    if arena_res.get("returncode") == 0:
        p3 += 14
    elif arena_res.get("returncode") == 1:
        p3_notes.append(f"Baseline/Arena incomplete: {arena_res.get('violations')}")
    else:
        p3_notes.append("Baseline/Arena check skipped")
    breakdown["baseline_and_arena"] = {"score": min(20, p3), "max": 20, "notes": p3_notes}

    # 4. Sensitivity & robustness (15 pts)
    p4 = 0
    p4_notes: list[str] = []
    has_sens_run = any(e.get("model_role") == "sensitivity" for e in exp_list.get("items", []))
    fig_dir = ws / "figures"
    has_sens_file = bool(fig_dir.is_dir() and any("sens" in p.name.lower() or "robust" in p.name.lower() for p in fig_dir.iterdir()))
    if has_sens_run or has_sens_file:
        p4 += 10
    else:
        p4_notes.append("No sensitivity run or sensitivity artifact detected")
    if risk_res.get("dimensions", {}).get("perturbation_sensitivity") == "ok":
        p4 += 5
    else:
        p4_notes.append("Perturbation sensitivity dimension flagged")
    breakdown["sensitivity_robustness"] = {"score": min(15, p4), "max": 15, "notes": p4_notes}

    # 5. Claim traceability (15 pts)
    p5 = 0
    p5_notes: list[str] = []
    claim_mod = _import_shared_script("claim_trace_check")
    claim_res = claim_mod.verify_workspace_claims(ws)
    if claim_res.get("returncode") == 0 and claim_res.get("claims_checked", 0) > 0:
        p5 = 15
    elif claim_res.get("returncode") == 0:
        p5 = 10
    elif claim_res.get("returncode") == 1:
        p5 = 3
        p5_notes.append(f"Claim/param errors: {claim_res.get('error_count')} claim, {claim_res.get('parameter_error_count')} param")
    else:
        p5_notes.append("No CLAIM_TRACE.md verified")
    breakdown["claim_traceability"] = {"score": p5, "max": 15, "notes": p5_notes}

    # 6. Figure evidence triplet (15 pts)
    p6 = 0
    p6_notes: list[str] = []
    triplet_mod = _import_shared_script("figure_evidence_triplet_check")
    trip_res = triplet_mod.evaluate_triplet(ws, stage="figures")
    rendered_figs = list(fig_dir.glob("*.pdf")) + list(fig_dir.glob("*.png")) if fig_dir.is_dir() else []
    if rendered_figs:
        p6 += 5
    else:
        p6_notes.append("No rendered figures in figures/")
    if trip_res.get("returncode") == 0:
        p6 += 10
    elif trip_res.get("returncode") == 1:
        p6_notes.append(f"Triplet gaps: {trip_res.get('violations')}")
    else:
        p6_notes.append("No FIGURE_MANIFEST triplet evaluated")
    breakdown["figure_evidence_chain"] = {"score": min(15, p6), "max": 15, "notes": p6_notes}

    total = sum(v["score"] for v in breakdown.values())
    from . import execution_checks, gates
    spec = gates._detect_spec(ws)
    if spec.get("intake", {}).get("confirmed") is True:
        review = execution_checks.audit_evidence(ws, spec)
    else:
        review = {"ok": False, "findings": [{"code": "unconfirmed_workspace"}]}
    score_band = "A+" if total >= 90 else "A" if total >= 78 else "B" if total >= 60 else "C"
    grade = score_band + (" (工程完整度)" if review["ok"] else " (工程完整度，交付证据未通过)")
    return {
        "ok": True,
        "workspace": str(ws),
        "total_score": total,
        "max_score": 100,
        "grade": grade,
        "score_scope": "工程完整度。未衡量假设合理性、原创性、真实泛化效果或获奖水平。",
        "evidence_ready": review["ok"],
        "blocking_findings": review.get("findings", []),
        "dimensions": breakdown,
        "evaluated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }


def evaluate_modeling_retrieval(golden_path: Path | None = None) -> dict[str, Any]:
    """Run quantitative Recall@3, Recall@5, MRR, domain accuracy & misroute-rate eval on Retrieval Golden Set."""
    fp = golden_path or (paths.BENCHMARKS_DIR / "modeling_eval" / "retrieval_golden.json")
    if not fp.is_file():
        return {"ok": False, "error": f"Retrieval golden set missing: {fp}"}
    payload = json.loads(fp.read_text(encoding="utf-8"))
    cases = payload.get("cases") or []
    if not cases:
        return {"ok": False, "error": "Retrieval golden set has zero cases"}

    def _run_mode(use_facets: bool) -> dict[str, Any]:
        n = len(cases)
        hit3 = 0
        hit5 = 0
        dom_hit = 0
        base_hit = 0
        base_total = 0
        misroutes = 0
        rr_sum = 0.0
        details: list[dict[str, Any]] = []

        for c in cases:
            query = str(c.get("prompt", ""))
            expected_dom = str(c.get("expected_domain", ""))
            must3 = set(c.get("must_hit_top3") or [])
            must_not3 = set(c.get("must_not_hit_top3") or [])
            acc_base = set(c.get("acceptable_baselines") or [])
            sample_n = c.get("sample_size")
            facets = (c.get("facets") or {}) if use_facets else {}

            rec = modeling_kb.recommend_modeling_methods(
                query,
                task_family=str(facets.get("task_family", "")),
                decision_type=str(facets.get("decision_type", "")),
                objective_count=str(facets.get("objective_count", "")),
                uncertainty_mode=str(facets.get("uncertainty_mode", "")),
                data_structure=str(facets.get("data_structure", "")),
                sample_size=int(sample_n) if sample_n else None,
                limit=5,
                include_figure_pack=False,
            )
            top5_ids = [m["id"] for m in (rec.get("primary_candidates") or [])][:5]
            top3_ids = top5_ids[:3]
            base_id = str((rec.get("baseline_method") or {}).get("id", ""))
            det_dom = str(rec.get("detected_domain", ""))

            h3 = bool(must3.intersection(top3_ids))
            h5 = bool(must3.intersection(top5_ids))
            bad3 = sorted(must_not3.intersection(top3_ids))
            d_ok = (det_dom == expected_dom) if expected_dom else True

            rr = 0.0
            for rank_i, mid in enumerate(top5_ids, start=1):
                if mid in must3:
                    rr = 1.0 / rank_i
                    break

            if h3:
                hit3 += 1
            if h5:
                hit5 += 1
            if d_ok:
                dom_hit += 1
            if bad3:
                misroutes += 1
            rr_sum += rr

            b_ok = None
            if acc_base:
                base_total += 1
                b_ok = base_id in acc_base
                if b_ok:
                    base_hit += 1

            details.append({
                "id": c["id"],
                "expected_domain": expected_dom,
                "detected_domain": det_dom,
                "top3": top3_ids,
                "top5": top5_ids,
                "baseline": base_id,
                "hit_top3": h3,
                "hit_top5": h5,
                "rr": round(rr, 4),
                "domain_ok": d_ok,
                "baseline_ok": b_ok,
                "misroutes": bad3,
            })

        return {
            "total_cases": n,
            "recall_at_3": round(hit3 / n, 4),
            "recall_at_5": round(hit5 / n, 4),
            "mrr": round(rr_sum / n, 4),
            "domain_accuracy": round(dom_hit / n, 4),
            "baseline_hit_rate": round(base_hit / base_total, 4) if base_total else 1.0,
            "misroute_rate": round(misroutes / n, 4),
            "missed_top3_ids": [d["id"] for d in details if not d["hit_top3"]],
            "misrouted_ids": [d["id"] for d in details if d["misroutes"]],
            "details": details,
        }

    raw_metrics = _run_mode(use_facets=False)
    faceted_metrics = _run_mode(use_facets=True)
    return {
        "ok": True,
        "benchmark": payload.get("name", "ModelingRetrieval-Golden"),
        "schema_version": payload.get("schema_version", "1.0"),
        "case_count": len(cases),
        "raw_prompt_only": raw_metrics,
        "faceted_routing": faceted_metrics,
        "evaluated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }

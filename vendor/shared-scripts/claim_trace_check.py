#!/usr/bin/env python3
"""End-to-End Claim Traceability & Open-Problem Parameter Source Verifier (`writing` / `compile` gate).

Deterministic verification rules:
  1. Parses `CLAIM_TRACE.md` Markdown table:
     | Claim ID | Claimed Value | Run ID | Result Key | Figure/Table | Notes |
     Verifies each claim against:
       - `EXPERIMENT_LEDGER.jsonl` (run_id exists & metrics match)
       - `figures/all_results.json` & `figures/problem_*_results.json` (key resolves & value matches within rounding tol)
       - `paper/main.tex` or `paper/main.md` (the claimed number actually appears accurately in the manuscript!)
  2. Audits `PARAMETER_SOURCES.json` (if present):
     Verifies every `L4` (assumed/scenario) parameter is covered by sensitivity analysis (`sensitivity_tested: true`
     or referenced in sensitivity results).

Exit codes:
  0 = all claims and parameter sources verified
  1 = broken claim trace, value discrepancy, missing manuscript number, missing CLAIM_TRACE when ledger exists, or untested L4 param
  2 = no CLAIM_TRACE.md, PARAMETER_SOURCES.json, or EXPERIMENT_LEDGER.jsonl present (skipped)
"""

from __future__ import annotations

import argparse
import json
import math
import re
import sys
from pathlib import Path
from typing import Any

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace", newline="\n")
except Exception:
    pass

_NUM_RE = re.compile(r"[-+]?\d+(?:,\d{3})*(?:\.\d+)?")


def _load_ledger_map(ws: Path) -> dict[str, dict[str, Any]]:
    lp = ws / "EXPERIMENT_LEDGER.jsonl"
    out: dict[str, dict[str, Any]] = {}
    if not lp.is_file():
        return out
    for ln in lp.read_text(encoding="utf-8", errors="replace").splitlines():
        ln = ln.strip()
        if not ln:
            continue
        try:
            obj = json.loads(ln)
            if isinstance(obj, dict) and obj.get("run_id"):
                out[str(obj["run_id"])] = obj
        except json.JSONDecodeError:
            continue
    return out


def _load_results_pool(ws: Path) -> dict[str, Any]:
    pool: dict[str, Any] = {}
    fig_dir = ws / "figures"
    if not fig_dir.is_dir():
        return pool
    for pf in sorted(fig_dir.glob("*.json")):
        try:
            d = json.loads(pf.read_text(encoding="utf-8"))
            if isinstance(d, dict):
                pool[pf.stem] = d
                if pf.name == "all_results.json":
                    pool.update(d)
        except Exception:
            continue
    return pool


def _resolve_key(obj: Any, dotpath: str) -> Any:
    if not dotpath:
        return None
    cur = obj
    for seg in dotpath.split("."):
        seg = seg.strip()
        if isinstance(cur, dict) and seg in cur:
            cur = cur[seg]
        elif isinstance(cur, list) and seg.isdigit() and int(seg) < len(cur):
            cur = cur[int(seg)]
        else:
            return None
    return cur


def _parse_claim_table(md_text: str) -> list[dict[str, str]]:
    claims: list[dict[str, str]] = []
    col_map: dict[str, int] | None = None
    for ln in md_text.splitlines():
        s = ln.strip()
        if not s.startswith("|") or s.count("|") < 4:
            continue
        cells = [c.strip().strip("`") for c in s.strip("|").split("|")]
        if not cells or all(re.fullmatch(r"[:\-\s]+", c) for c in cells):
            continue
        low_cells = [c.lower().replace(" ", "_") for c in cells]
        if low_cells[0] in ("claim_id", "id", "编号", "结论编号") or any(
            h in ("claimed_value", "run_id", "result_key", "实验id", "结论值") for h in low_cells
        ):
            # Dynamically map columns by header names (supports both 5/6-col layouts with/without `section`)
            cmap: dict[str, int] = {}
            for idx, h in enumerate(low_cells):
                if h in ("claim_id", "id", "编号", "结论编号"):
                    cmap["claim_id"] = idx
                elif h in ("claimed_value", "value", "claim_value", "结论值", "数值", "声称值"):
                    cmap["claimed_value"] = idx
                elif h in ("run_id", "run", "实验id", "实验编号"):
                    cmap["run_id"] = idx
                elif h in ("result_key", "key", "json_key", "metric_key", "键位", "指标键"):
                    cmap["result_key"] = idx
                elif h in ("section", "figure/table", "ref", "location", "章节", "图表"):
                    cmap["ref"] = idx
                elif h in ("note", "notes", "说明", "备注"):
                    cmap["note"] = idx
            col_map = cmap if ("claimed_value" in cmap and "run_id" in cmap) else None
            continue
        if len(cells) < 4:
            continue

        def _get(field: str, default_idx: int) -> str:
            idx = col_map.get(field, default_idx) if col_map else default_idx
            return cells[idx] if 0 <= idx < len(cells) else ""

        claims.append({
            "claim_id": _get("claim_id", 0),
            "claimed_value": _get("claimed_value", 1),
            "run_id": _get("run_id", 2),
            "result_key": _get("result_key", 3),
            "ref": _get("ref", 4),
            "note": _get("note", 5),
        })
    return claims


def _extract_first_number(raw: str) -> tuple[float | None, str, int]:
    m = _NUM_RE.search(raw or "")
    if not m:
        return None, "", 0
    tok = m.group(0)
    clean = tok.replace(",", "")
    decimals = len(clean.split(".")[1]) if "." in clean else 0
    return float(clean), tok, decimals


def _numbers_match(claimed: float, actual: float, decimals: int) -> bool:
    round_tol = 0.55 * (10.0 ** (-decimals))
    rel_tol = max(abs(actual) * 0.005, 1e-6)
    return abs(claimed - actual) <= max(round_tol, rel_tol)


def _read_manuscript(ws: Path) -> tuple[str, str]:
    for rel in ("paper/main.tex", "paper/main.md"):
        p = ws / rel
        if p.is_file():
            return rel, p.read_text(encoding="utf-8-sig", errors="replace")
    return "", ""


def _number_present_in_paper(paper_text: str, raw_num_tok: str, claimed_val: float, decimals: int) -> bool:
    if not paper_text:
        return True  # No manuscript yet -> skip paper substring check
    if raw_num_tok and raw_num_tok in paper_text:
        return True
    no_comma = raw_num_tok.replace(",", "")
    if no_comma and no_comma in paper_text:
        return True
    # Numeric fallback scan (handles e.g. 12.30 vs 12.3)
    for m in _NUM_RE.finditer(paper_text):
        try:
            v = float(m.group(0).replace(",", ""))
        except ValueError:
            continue
        if math.isfinite(v) and abs(v - claimed_val) <= max(0.55 * (10.0 ** (-decimals)), 1e-6):
            return True
    return False


def verify_workspace_claims(ws: Path) -> dict[str, Any]:
    ws = ws.resolve()
    claim_p = ws / "CLAIM_TRACE.md"
    param_p = ws / "PARAMETER_SOURCES.json"
    ledger = _load_ledger_map(ws)
    results_pool = _load_results_pool(ws)

    if not claim_p.is_file() and not param_p.is_file() and not ledger:
        return {
            "ok": True,
            "status": "skipped",
            "returncode": 2,
            "reason": "No CLAIM_TRACE.md, PARAMETER_SOURCES.json, or EXPERIMENT_LEDGER.jsonl found.",
            "claims_checked": 0,
            "errors": [],
            "parameter_errors": [],
        }

    errors: list[dict[str, Any]] = []
    param_errors: list[dict[str, Any]] = []
    claims_checked = 0
    paper_rel, paper_text = _read_manuscript(ws)

    if ledger and not claim_p.is_file() and paper_rel:
        errors.append({
            "claim_id": "CLAIM_TRACE",
            "code": "missing_claim_trace_md",
            "message": (
                f"EXPERIMENT_LEDGER.jsonl has {len(ledger)} run(s) and {paper_rel} exists, "
                "but CLAIM_TRACE.md is missing. Create CLAIM_TRACE.md linking paper numbers to run_ids and JSON keys."
            ),
        })

    if claim_p.is_file():
        claims = _parse_claim_table(claim_p.read_text(encoding="utf-8", errors="replace"))
        claims_checked = len(claims)
        if not claims:
            errors.append({
                "claim_id": "CLAIM_TRACE",
                "code": "empty_claim_table",
                "message": "CLAIM_TRACE.md contains no parseable claim rows.",
            })
        for cl in claims:
            cid = cl["claim_id"]
            rid = cl["run_id"]
            rkey = cl["result_key"]
            c_val, c_tok, c_dec = _extract_first_number(cl["claimed_value"])

            # 1. Verify run_id in ledger (if ledger exists & rid provided)
            actual_val: float | None = None
            if rid and rid != "-":
                if ledger and rid not in ledger:
                    errors.append({
                        "claim_id": cid,
                        "code": "unknown_run_id",
                        "message": f"run_id '{rid}' not found in EXPERIMENT_LEDGER.jsonl.",
                    })
                elif rid in ledger:
                    entry = ledger[rid]
                    v = _resolve_key(entry.get("metrics") or {}, rkey)
                    if v is None:
                        v = _resolve_key(entry, rkey)
                    if isinstance(v, (int, float)):
                        actual_val = float(v)

            # 2. Fallback lookup in figures/*.json
            if actual_val is None and rkey and rkey != "-":
                v = _resolve_key(results_pool, rkey)
                if isinstance(v, (int, float)):
                    actual_val = float(v)

            if c_val is not None:
                if actual_val is None:
                    errors.append({
                        "claim_id": cid,
                        "code": "unresolvable_result_key",
                        "message": f"Could not resolve numeric value for result_key '{rkey}' (run_id='{rid}').",
                    })
                elif not _numbers_match(c_val, actual_val, c_dec):
                    errors.append({
                        "claim_id": cid,
                        "code": "value_mismatch",
                        "message": f"Claimed value {c_val} != computed value {actual_val} (run_id='{rid}', key='{rkey}').",
                    })
                if paper_text and not _number_present_in_paper(paper_text, c_tok, c_val, c_dec):
                    errors.append({
                        "claim_id": cid,
                        "code": "missing_in_manuscript",
                        "message": f"Claimed value '{c_tok}' ({cid}) does not appear in {paper_rel} (possible stale/tampered draft).",
                    })

    # 3. Audit PARAMETER_SOURCES.json L4 assumptions
    if param_p.is_file():
        try:
            pdata = json.loads(param_p.read_text(encoding="utf-8"))
        except Exception as exc:
            param_errors.append({"parameter": "PARAMETER_SOURCES.json", "message": f"Invalid JSON: {exc}"})
            pdata = {}
        sens_blob = json.dumps(results_pool, ensure_ascii=False).lower()
        for item in (pdata.get("parameters") or []):
            if not isinstance(item, dict):
                continue
            lvl = str(item.get("level") or "").upper()
            pname = str(item.get("name") or item.get("symbol") or "unknown")
            if lvl.startswith("L2") and not (item.get("source") or item.get("doi") or item.get("url")):
                param_errors.append({
                    "parameter": pname,
                    "code": "l2_missing_citation",
                    "message": f"L2 literature/yearbook parameter '{pname}' must record `source`/`doi`/`url`.",
                })
            if lvl.startswith("L4"):
                tested = bool(item.get("sensitivity_tested")) or (pname.lower() in sens_blob)
                if not tested:
                    param_errors.append({
                        "parameter": pname,
                        "code": "l4_untested_sensitivity",
                        "message": f"L4 assumed parameter '{pname}' has not been verified in sensitivity analysis (`sensitivity_tested: true`).",
                    })

    ok = not errors and not param_errors
    return {
        "ok": ok,
        "status": "pass" if ok else "fail",
        "returncode": 0 if ok else 1,
        "manuscript": paper_rel or None,
        "claims_checked": claims_checked,
        "error_count": len(errors),
        "parameter_error_count": len(param_errors),
        "errors": errors,
        "parameter_errors": param_errors,
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Verify CLAIM_TRACE.md and PARAMETER_SOURCES.json against ledger & manuscript.")
    ap.add_argument("workspace", nargs="?", default=".")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)

    res = verify_workspace_claims(Path(args.workspace))
    if args.json:
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return int(res["returncode"])
    if res["returncode"] == 2:
        print(f"[SKIP] {res.get('reason', '')}")
        return 2
    print(f"Claim Trace & Parameter Audit: {res['status'].upper()} (claims={res['claims_checked']}, errors={res['error_count']}, param_errors={res['parameter_error_count']})")
    for e in res["errors"]:
        print(f"  [CLAIM FAIL] ({e['claim_id']}/{e['code']}) {e['message']}")
    for pe in res["parameter_errors"]:
        print(f"  [PARAM FAIL] ({pe['parameter']}) {pe['message']}")
    return int(res["returncode"])


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""End-to-End Claim Traceability & Open-Problem Parameter Source Verifier (`writing` / `compile` gate).

Deterministic verification rules:
  1. Parses `CLAIM_TRACE.md` Markdown table:
     | Claim ID | Claimed Value | Run ID | Result Key | Figure/Table | Notes |
     Verifies each claim against:
       - `EXPERIMENT_LEDGER.jsonl` (run_id exists & metrics match)
       - JSON results in figures/ and results/ (explicit file key, matching run or ledger artifact)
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

sys.path.insert(0, str(Path(__file__).resolve().parent))
from paper_source_scope import ExpandedSource, expanded_documents

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace", newline="\n")
except Exception:
    pass

_NONFINITE_RE = re.compile(r"(?<![A-Za-z0-9_])[+-]?(?:nan|inf|infinity)(?![A-Za-z0-9_])", re.I)
_MALFORMED_NUM_RE = re.compile(
    r"(?:(?<![A-Za-z0-9_])[+-]{2,}(?:\d|\.\d))"
    r"|(?:\d+\.\d*\.)"
    r"|(?:\.\d+\.)"
    r"|(?:\.\d+,\d)"
    r"|(?:\d+,(?=\d)(?!\d{3}(?:,\d{3})*(?:\.\d+)?(?![0-9,])))"
    r"|(?:\d{4,},\d)"
    r"|(?:\d[eE](?:[+-](?!\d)|(?=$|[\s,;)\]])))"
    r"|(?:\d[eE][+-]?\d+\.\d)"
)
_NUM_RE = re.compile(
    r"(?<![A-Za-z0-9_.,+-])[-+]?(?:\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?|\.\d+)(?:[eE][-+]?\d+)?"
)
_SCI_EXPONENT = re.compile(
    r"(?<=\d)(?:\s|\\[,;! ])*(?:\\times|\\cdot|[×·])(?:\s|\\[,;! ])*10\s*\^\s*"
    r"(?:\{\s*([+-]?\s*\d+)\s*\}|([+-]?\d+))"
)


def _numeric_text(text: str) -> str:
    return _SCI_EXPONENT.sub(lambda m: "e" + re.sub(r"\s+", "", m[1] or m[2]), text.replace("−", "-"))


_MISSING_RUN_ID_TOKENS = {"", "-", "n/a", "na", "none", "null", "tbd"}
_SENS_NAME_RE = re.compile(r"(?:sensitiv|robust|tornado|sobol|perturb|(?<![a-z])oat(?![a-z])|param(?:eter)?_sweep)", re.I)
_SUB_CONTAINER_RE = re.compile(r"^(?:q|p|problem_?|subproblem_?)\d+$", re.I)
_NON_RESULT_JSONS = {"experiment_summary", "figure_sources"}
_SENS_LIST_KEYS = {
    "ranked_parameters",
    "indices",
    "parameters",
    "tested_parameters",
    "swept_parameters",
    "param_names",
    "params",
}
_SENS_META_KEYS = _SENS_LIST_KEYS | {
    "ok", "status", "base_output", "rel_delta", "n_base", "variance",
    "n_samples", "mean", "std", "median", "ci_95", "var_upper", "cvar_upper",
    "feasibility_rate", "method", "notes", "note", "run_id", "subproblem",
    "summary", "schema_version", "updated_at", "total_runs", "subproblems",
    "baseline_run_id", "primary_metric", "lower_is_better", "recommended_winner",
    "comparisons", "metrics",
}


def _is_finite_number(v: Any) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(float(v))


def _load_ledger_state(ws: Path) -> tuple[bool, dict[str, dict[str, Any]], dict[str, int], list[dict[str, Any]]]:
    lp = ws / "EXPERIMENT_LEDGER.jsonl"
    if not lp.is_file():
        return False, {}, {}, []
    out: dict[str, dict[str, Any]] = {}
    counts: dict[str, int] = {}
    entries: list[dict[str, Any]] = []
    for ln in lp.read_text(encoding="utf-8-sig", errors="replace").splitlines():
        ln = ln.strip()
        if not ln:
            continue
        try:
            obj = json.loads(ln)
            if isinstance(obj, dict):
                entries.append(obj)
                raw_rid = obj.get("run_id")
                if raw_rid is not None:
                    rid = str(raw_rid).strip()
                    if rid:
                        counts[rid] = counts.get(rid, 0) + 1
                        if rid not in out:
                            out[rid] = obj
        except json.JSONDecodeError:
            continue
    dups = {rid: cnt for rid, cnt in counts.items() if cnt > 1}
    return True, out, dups, entries


def _load_ledger_map(ws: Path) -> dict[str, dict[str, Any]]:
    return _load_ledger_state(ws)[1]


def _extract_params_from_sens_obj(obj: Any, out: set[str], *, top_level_map: bool = False) -> None:
    if isinstance(obj, list):
        for el in obj:
            if isinstance(el, str) and el.strip():
                out.add(el.strip().lower())
            elif isinstance(el, dict):
                if el.get("tested") is False or el.get("sensitivity_tested") is False:
                    continue
                for fld in ("parameter", "param", "name", "symbol"):
                    val = el.get(fld)
                    if isinstance(val, str) and val.strip():
                        out.add(val.strip().lower())
                for lk in _SENS_LIST_KEYS:
                    if lk in el:
                        _extract_params_from_sens_obj(el[lk], out, top_level_map=False)
        return

    if not isinstance(obj, dict):
        return

    if obj.get("tested") is False or obj.get("sensitivity_tested") is False:
        return
    for fld in ("parameter", "param"):
        val = obj.get(fld)
        if isinstance(val, str) and val.strip():
            out.add(val.strip().lower())

    for lk in _SENS_LIST_KEYS:
        if lk not in obj:
            continue
        val = obj[lk]
        if isinstance(val, list):
            _extract_params_from_sens_obj(val, out, top_level_map=False)
        elif isinstance(val, dict):
            for pk, pv in val.items():
                pkl = str(pk).strip().lower()
                if pkl and pkl not in _SENS_META_KEYS:
                    if pv is not None and pv is not False and not (isinstance(pv, dict) and (pv.get("tested") is False or pv.get("sensitivity_tested") is False)):
                        out.add(pkl)
                if isinstance(pv, (dict, list)):
                    _extract_params_from_sens_obj(pv, out, top_level_map=False)

    for k, v in obj.items():
        if k in _SENS_LIST_KEYS:
            continue
        kl = str(k).strip().lower()
        if isinstance(v, dict):
            if _SENS_NAME_RE.search(kl) or _SUB_CONTAINER_RE.fullmatch(kl):
                _extract_params_from_sens_obj(v, out, top_level_map=True)
            elif top_level_map and kl and kl not in _SENS_META_KEYS:
                if v and v.get("tested") is not False and v.get("sensitivity_tested") is not False:
                    out.add(kl)
                _extract_params_from_sens_obj(v, out, top_level_map=False)
        elif isinstance(v, list) and _SENS_NAME_RE.search(kl):
            _extract_params_from_sens_obj(v, out, top_level_map=False)
        elif top_level_map and kl not in _SENS_META_KEYS and _is_finite_number(v):
            out.add(kl)


def _collect_sensitivity_params(ws: Path, ledger_entries: list[dict[str, Any]]) -> set[str]:
    tested: set[str] = set()
    sens_artifact_paths: set[Path] = set()
    for entry in ledger_entries:
        if str(entry.get("model_role") or "").strip().lower() == "sensitivity":
            _extract_params_from_sens_obj(entry.get("metrics"), tested)
            for art in (entry.get("artifacts") or []):
                if isinstance(art, str) and art.strip():
                    ap = Path(art.strip())
                    ap = ap if ap.is_absolute() else (ws / ap)
                    if ap.suffix.lower() == ".json" and ap.resolve().is_relative_to(ws) and ap.is_file():
                        sens_artifact_paths.add(ap.resolve())

    def _walk_for_sens_sections(obj: Any) -> None:
        if isinstance(obj, dict):
            for k, v in obj.items():
                if _SENS_NAME_RE.search(str(k)):
                    _extract_params_from_sens_obj(v, tested, top_level_map=True)
                elif isinstance(v, (dict, list)):
                    _walk_for_sens_sections(v)
        elif isinstance(obj, list):
            for el in obj:
                if isinstance(el, (dict, list)):
                    _walk_for_sens_sections(el)

    for pf in sorted(_result_files(ws) | sens_artifact_paths):
        stem_low = pf.stem.lower()
        if stem_low in _NON_RESULT_JSONS or stem_low.endswith("_arena"):
            continue
        try:
            data = json.loads(pf.read_text(encoding="utf-8-sig"))
        except (OSError, ValueError):
            continue
        is_sens_file = bool(_SENS_NAME_RE.search(stem_low)) or (pf.resolve() in sens_artifact_paths)
        if is_sens_file:
            _extract_params_from_sens_obj(data, tested, top_level_map=True)
        else:
            _walk_for_sens_sections(data)
    return tested


def _result_files(ws: Path) -> set[Path]:
    return {
        path for folder in ("figures", "results") for path in (ws / folder).glob("*.json")
        if path.is_file() and path.resolve().is_relative_to(ws) and not path.is_symlink()
        and path.stem.lower() not in _NON_RESULT_JSONS and not path.stem.lower().endswith("_arena")
    }


def _load_results_pool(ws: Path) -> dict[Path, Any]:
    pool = {}
    for pf in sorted(_result_files(ws)):
        try:
            data = json.loads(pf.read_text(encoding="utf-8-sig"))
        except (OSError, ValueError):
            continue
        if isinstance(data, (list, dict)):
            pool[pf.relative_to(ws)] = data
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


def _result_value(pool, key: str, entry: dict | None) -> float | None:
    """Keep bare keys scoped to the run. Never guess between conflicting values."""
    values = set()
    artifacts = {Path(name.replace("\\", "/")) for name in (entry or {}).get("artifacts", [])
                 if isinstance(name, str)}
    for path, data in pool.items():
        # Support both the dotted legacy key and the file.json::key used by
        # results_consistency_check. Keep folder names for duplicate filenames.
        prefixes = (path.as_posix() + "::", path.name + "::", path.stem + ".",
                    path.with_suffix("").as_posix() + ".", path.parent.name + "." + path.stem + ".")
        prefix = next((p for p in prefixes if key.startswith(p)), "")
        field = key[len(prefix):]
        if entry is not None:
            owner = data.get("run_id") if isinstance(data, dict) else None
            if owner is not None and str(owner).strip() != str(entry["run_id"]).strip():
                continue
            if not (prefix or owner is not None or path in artifacts or Path(path.name) in artifacts):
                continue
        value = _resolve_key(data, field)
        if _is_finite_number(value):
            values.add(float(value))
    return values.pop() if len(values) == 1 else None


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


def _extract_claimed_number(raw: str) -> tuple[float | None, str, int, str]:
    text = _numeric_text((raw or "").strip())
    if not text:
        return None, "", 0, "empty claimed value"
    if _NONFINITE_RE.search(text):
        return None, "", 0, "non-finite numeric value"
    if _MALFORMED_NUM_RE.search(text):
        return None, "", 0, "malformed numeric literal"
    m = _NUM_RE.search(text)
    if not m:
        return None, "", 0, "no numeric value found"
    tok = m.group(0)
    clean = tok.replace(",", "")
    try:
        val = float(clean)
    except ValueError:
        return None, "", 0, "unparseable numeric value"
    if not math.isfinite(val):
        return None, "", 0, "non-finite numeric value"
    low_clean = clean.lower()
    if "e" in low_clean:
        mantissa, exp_s = low_clean.split("e", 1)
        mant_dec = len(mantissa.split(".")[1]) if "." in mantissa else 0
        decimals = mant_dec - int(exp_s)
    else:
        decimals = len(clean.split(".")[1]) if "." in clean else 0
    return val, tok, decimals, ""


def _extract_first_number(raw: str) -> tuple[float | None, str, int]:
    val, tok, dec, _ = _extract_claimed_number(raw)
    return val, tok, dec


def _numbers_match(claimed: float, actual: float, decimals: int) -> bool:
    if not (math.isfinite(claimed) and math.isfinite(actual)):
        return False
    eff_dec = max(-300, min(300, decimals))
    return abs(claimed - actual) <= 0.5 * (10.0 ** (-eff_dec)) + math.ulp(actual)


_BINDING_ID = r"([A-Za-z][A-Za-z0-9_]{0,63})"
_BINDING_DEF = re.compile(r"(?m)^\\expandafter\\def\\csname maVal" + _BINDING_ID
                          + r"\\endcsname\{(-?\d+(?:\.\d+)?)\}$")
_BINDING_USE = re.compile(r"\\maVar\{" + _BINDING_ID + r"\}")


def _bound_text(doc: ExpandedSource, paper: Path) -> str:
    """Read only bindings.render's literal declarations from the imported file.

    Declarations themselves are never manuscript claims. Reuse the expansion's
    file offsets so unused files and arbitrary TeX definitions cannot supply values.
    """
    generated = paper / "_generated/vars.tex"
    values = {}
    parts = []
    for index, (start, source, _) in enumerate(doc.origins):
        stop = doc.origins[index + 1][0] if index + 1 < len(doc.origins) else len(doc.text)
        chunk = doc.text[start:stop]
        if source == generated:
            values.update(_BINDING_DEF.findall(chunk))
            continue
        chunk = _BINDING_DEF.sub("", chunk)
        parts.append(_BINDING_USE.sub(lambda match: values.get(match[1], " "), chunk))
    return "".join(parts)


def _read_manuscript(ws: Path) -> tuple[str, str]:
    files = ["paper/main.tex", "paper/main.md"]
    try:
        spec = json.loads((ws / ".mh/writing_spec.json").read_text(encoding="utf-8-sig"))
        if isinstance(spec, dict) and spec.get("output_mode") == "docx":
            files.reverse()
    except (OSError, ValueError):
        pass
    for rel in files:
        p = ws / rel
        if not p.is_file() or not p.resolve().is_relative_to(ws):
            continue
        if p.suffix == ".tex":
            text = "\n".join(_bound_text(doc, p.parent) for doc in expanded_documents(p.parent))
            text = text.split(r"\begin{document}", 1)[-1].split(r"\end{document}", 1)[0]
            text = re.sub(r"\\(?:label|ref|eqref|cite|upcite|input|include|includegraphics)"
                          r"(?:\[[^\]]*\])*\{[^{}]*\}", " ", text)
        else:
            from ai_tell_check import strip_noscan
            text = strip_noscan(p.read_text(encoding="utf-8-sig", errors="replace"), markdown=True)
        return rel, _numeric_text(text)
    return "", ""


def _number_present_in_paper(paper_text: str, raw_num_tok: str, claimed_val: float, decimals: int) -> bool:
    # Match whole numeric tokens. A mantissa or exponent alone is not a
    # result, and a fixed absolute tolerance makes small exponents meaningless.
    for m in _NUM_RE.finditer(paper_text):
        try:
            v = float(m.group(0).replace(",", ""))
        except ValueError:
            continue
        if _numbers_match(claimed_val, v, decimals):
            return True
    return False


def verify_workspace_claims(ws: Path) -> dict[str, Any]:
    ws = ws.resolve()
    claim_p = ws / "CLAIM_TRACE.md"
    param_p = ws / "PARAMETER_SOURCES.json"
    ledger_present, ledger, duplicate_run_ids, ledger_entries = _load_ledger_state(ws)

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

    for dup_rid, cnt in sorted(duplicate_run_ids.items()):
        errors.append({
            "claim_id": "EXPERIMENT_LEDGER",
            "code": "duplicate_run_id",
            "message": f"Duplicate run_id '{dup_rid}' appears {cnt} times in EXPERIMENT_LEDGER.jsonl.",
        })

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
        claims = _parse_claim_table(claim_p.read_text(encoding="utf-8-sig", errors="replace"))
        results_pool = _load_results_pool(ws)
        claims_checked = len(claims)
        if not claims:
            errors.append({
                "claim_id": "CLAIM_TRACE",
                "code": "empty_claim_table",
                "message": "CLAIM_TRACE.md contains no parseable claim rows.",
            })
        for cl in claims:
            cid = cl["claim_id"]
            rid = (cl["run_id"] or "").strip()
            rkey = (cl["result_key"] or "").strip()
            c_val, c_tok, c_dec, c_err = _extract_claimed_number(cl["claimed_value"])

            # 1. Verify run_id in ledger (strict when ledger is present)
            actual_val: float | None = None
            run_id_invalid = False
            if ledger_present:
                if rid.lower() in _MISSING_RUN_ID_TOKENS:
                    run_id_invalid = True
                    errors.append({
                        "claim_id": cid,
                        "code": "missing_run_id",
                        "message": f"Claim '{cid}' is missing run_id while EXPERIMENT_LEDGER.jsonl is present.",
                    })
                elif rid in duplicate_run_ids:
                    run_id_invalid = True
                    errors.append({
                        "claim_id": cid,
                        "code": "duplicate_run_id",
                        "message": f"run_id '{rid}' is duplicated in EXPERIMENT_LEDGER.jsonl; cannot verify claim unambiguously.",
                    })
                elif rid not in ledger:
                    run_id_invalid = True
                    errors.append({
                        "claim_id": cid,
                        "code": "unknown_run_id",
                        "message": f"run_id '{rid}' not found in EXPERIMENT_LEDGER.jsonl.",
                    })
                else:
                    entry = ledger[rid]
                    v = _resolve_key(entry.get("metrics") or {}, rkey)
                    if v is None:
                        v = _resolve_key(entry, rkey)
                    if _is_finite_number(v):
                        actual_val = float(v)

            if not run_id_invalid and actual_val is None and rkey and rkey != "-":
                actual_val = _result_value(results_pool, rkey, ledger.get(rid))

            if c_val is None:
                errors.append({
                    "claim_id": cid,
                    "code": "invalid_claimed_value",
                    "message": f"Claimed value '{cl['claimed_value']}' is not a valid finite number ({c_err}).",
                })
            else:
                if not run_id_invalid:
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
                if paper_rel and not _number_present_in_paper(paper_text, c_tok, c_val, c_dec):
                    errors.append({
                        "claim_id": cid,
                        "code": "missing_in_manuscript",
                        "message": f"Claimed value '{c_tok}' ({cid}) does not appear in {paper_rel} (possible stale/tampered draft).",
                    })

    # 3. Audit PARAMETER_SOURCES.json L4 assumptions
    if param_p.is_file():
        try:
            pdata = json.loads(param_p.read_text(encoding="utf-8-sig"))
        except Exception as exc:
            param_errors.append({"parameter": "PARAMETER_SOURCES.json", "code": "invalid_json", "message": f"Invalid JSON: {exc}"})
            pdata = {}
        if not isinstance(pdata, dict):
            param_errors.append({"parameter": "PARAMETER_SOURCES.json", "code": "invalid_schema", "message": "PARAMETER_SOURCES.json root must be a JSON object."})
            pdata = {}
        tested_sens_params = _collect_sensitivity_params(ws, ledger_entries)
        parameters = pdata.get("parameters", [])
        if not isinstance(parameters, list):
            param_errors.append({"parameter": "parameters", "code": "invalid_schema", "message": "parameters must be a list."})
            parameters = []
        for item in parameters:
            if not isinstance(item, dict):
                param_errors.append({"parameter": "parameters", "code": "invalid_schema", "message": "Every parameter must be an object."})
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
                candidates = {
                    str(item.get(f) or "").strip().lower()
                    for f in ("name", "symbol")
                    if isinstance(item.get(f), str) and str(item.get(f)).strip()
                }
                tested = (item.get("sensitivity_tested") is True) or bool(candidates & tested_sens_params)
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

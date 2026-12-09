#!/usr/bin/env python3
"""Deterministic Symbolic Math Sanity Checker (SymPy Dimensional Analysis + Conservation Invariants).

Performs two zero-LLM deterministic audits:
  1. Dimensional Homogeneity Audit:
     Verifies that equations declared in `MATH_SANITY_SPEC.json` (or explicit `<!-- MATH_CHECK ... -->`
     blocks in `MODELING_REPORT.md`) never add/subtract quantities with incompatible physical/economic units
     (e.g., `cost_wan + cost_yuan`, `km + km/h`, `dimensionless + yuan`).
  2. Conservation & Boundary Invariant Audit:
     Evaluates declared algebraic invariants against computed workspace results (`figures/all_results.json`
     or `figures/problem_*_results.json`), such as `abs(sum(weights) - 1) < 1e-4`, `0 <= eff <= 1`,
     or `flow_in == flow_out`.

Exit codes:
  0 = all dimensional equations & invariants passed
  1 = dimensional mismatch or invariant violation detected
  2 = no MATH_SANITY_SPEC.json / explicit math check block found (skipped)
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

import sympy as sp

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace", newline="\n")
except Exception:
    pass

# Canonical base dimension symbols (unit-scale aware for catching wan-yuan vs yuan!)
_D_LEN = sp.Symbol("LEN", positive=True)
_D_MASS = sp.Symbol("MASS", positive=True)
_D_TIME = sp.Symbol("TIME", positive=True)
_D_CURR_YUAN = sp.Symbol("CNY", positive=True)
_D_CURR_WAN = sp.Symbol("WAN_CNY", positive=True)
_D_CURR_USD = sp.Symbol("USD", positive=True)
_D_ENERGY = sp.Symbol("ENERGY", positive=True)
_D_TEMP = sp.Symbol("TEMP", positive=True)
_D_COUNT = sp.Symbol("COUNT", positive=True)
_D_UNITLESS = sp.Integer(1)

_UNIT_MAP: dict[str, sp.Expr] = {
    "": _D_UNITLESS,
    "1": _D_UNITLESS,
    "-": _D_UNITLESS,
    "none": _D_UNITLESS,
    "dimensionless": _D_UNITLESS,
    "无量纲": _D_UNITLESS,
    "%": _D_UNITLESS,
    "ratio": _D_UNITLESS,
    "prob": _D_UNITLESS,
    # Length
    "m": _D_LEN, "meter": _D_LEN, "米": _D_LEN,
    "km": sp.Symbol("KM", positive=True), "千米": sp.Symbol("KM", positive=True), "公里": sp.Symbol("KM", positive=True),
    # Mass
    "kg": _D_MASS, "千克": _D_MASS,
    "t": sp.Symbol("TON", positive=True), "ton": sp.Symbol("TON", positive=True), "吨": sp.Symbol("TON", positive=True),
    # Time
    "s": _D_TIME, "sec": _D_TIME, "秒": _D_TIME,
    "min": sp.Symbol("MIN", positive=True), "分钟": sp.Symbol("MIN", positive=True),
    "h": sp.Symbol("HOUR", positive=True), "hr": sp.Symbol("HOUR", positive=True), "小时": sp.Symbol("HOUR", positive=True),
    "d": sp.Symbol("DAY", positive=True), "day": sp.Symbol("DAY", positive=True), "天": sp.Symbol("DAY", positive=True),
    "yr": sp.Symbol("YEAR", positive=True), "year": sp.Symbol("YEAR", positive=True), "年": sp.Symbol("YEAR", positive=True),
    # Currency (deliberately distinct symbols for yuan vs wan-yuan to catch 10^4 scale mixing!)
    "元": _D_CURR_YUAN, "yuan": _D_CURR_YUAN, "cny": _D_CURR_YUAN, "rmb": _D_CURR_YUAN,
    "万元": _D_CURR_WAN, "wan_yuan": _D_CURR_WAN, "wanyuan": _D_CURR_WAN,
    "usd": _D_CURR_USD, "dollar": _D_CURR_USD, "美元": _D_CURR_USD,
    # Energy / Power
    "j": _D_ENERGY, "kwh": sp.Symbol("KWH", positive=True), "mw": sp.Symbol("MW", positive=True), "w": sp.Symbol("WATT", positive=True),
    # Temperature
    "k": _D_TEMP, "c": _D_TEMP, "°c": _D_TEMP, "℃": _D_TEMP,
    # Count
    "辆": _D_COUNT, "台": _D_COUNT, "人": _D_COUNT, "件": _D_COUNT, "count": _D_COUNT,
}


def parse_unit_expr(unit_str: str) -> sp.Expr:
    """Parse simple unit expression like 'km/h', '元/吨', 'kg/(m^2*s)', '万元' into a SymPy monomial."""
    raw = (unit_str or "").strip().lower()
    if raw in _UNIT_MAP:
        return _UNIT_MAP[raw]
    # Split numerator / denominator by first '/'
    parts = raw.split("/")
    if len(parts) == 2:
        num = _parse_unit_product(parts[0])
        den = _parse_unit_product(parts[1])
        return sp.simplify(num / den)
    return _parse_unit_product(raw)


def _parse_unit_product(seg: str) -> sp.Expr:
    s = seg.strip().strip("()")
    if not s:
        return _D_UNITLESS
    if s in _UNIT_MAP:
        return _UNIT_MAP[s]
    expr: sp.Expr = sp.Integer(1)
    for tok in re.split(r"[*·×\s]+", s):
        tok = tok.strip()
        if not tok:
            continue
        m = re.match(r"^([^\^]+)\^([+-]?\d+)$", tok)
        if m:
            base, exp_n = m.group(1).strip(), int(m.group(2))
            sym = _UNIT_MAP.get(base, sp.Symbol(f"U_{re.sub(r'[^a-z0-9_]', '_', base)}", positive=True))
            expr *= sym ** exp_n
        else:
            sym = _UNIT_MAP.get(tok, sp.Symbol(f"U_{re.sub(r'[^a-z0-9_]', '_', tok)}", positive=True))
            expr *= sym
    return sp.simplify(expr)


def _infer_expr_dimension(expr: sp.Expr, sym_dims: dict[sp.Symbol, sp.Expr], errors: list[str]) -> sp.Expr:
    """Recursively infer SymPy dimensional expression and record any additive/equality mismatch."""
    if expr.is_Number:
        return _D_UNITLESS
    if isinstance(expr, sp.Symbol):
        return sym_dims.get(expr, _D_UNITLESS)
    if isinstance(expr, sp.Add):
        dims = [_infer_expr_dimension(arg, sym_dims, errors) for arg in expr.args]
        ref = dims[0]
        for idx, d in enumerate(dims[1:], start=1):
            if sp.simplify(d / ref) != 1:
                errors.append(
                    f"Additive dimensional mismatch in `{expr}`: term `{expr.args[0]}` has dim `{ref}` "
                    f"vs term `{expr.args[idx]}` has dim `{d}`"
                )
        return ref
    if isinstance(expr, sp.Mul):
        res: sp.Expr = sp.Integer(1)
        for arg in expr.args:
            res = sp.simplify(res * _infer_expr_dimension(arg, sym_dims, errors))
        return res
    if isinstance(expr, sp.Pow):
        base_d = _infer_expr_dimension(expr.base, sym_dims, errors)
        exp_d = _infer_expr_dimension(expr.exp, sym_dims, errors)
        if exp_d != _D_UNITLESS:
            errors.append(f"Exponent `{expr.exp}` in `{expr}` must be dimensionless, got `{exp_d}`")
        if expr.exp.is_Number:
            return sp.simplify(base_d ** expr.exp)
        if base_d != _D_UNITLESS:
            errors.append(f"Non-numeric exponent on dimensioned base `{expr.base}` (dim `{base_d}`)")
        return _D_UNITLESS
    # Transcendental functions (exp, log, sin, cos, etc.) require dimensionless argument
    if isinstance(expr, sp.Function):
        for arg in expr.args:
            ad = _infer_expr_dimension(arg, sym_dims, errors)
            if ad != _D_UNITLESS:
                errors.append(f"Function `{expr.func.__name__}` requires dimensionless argument, got `{arg}` with dim `{ad}`")
        return _D_UNITLESS
    return _D_UNITLESS


def check_equation_dimensions(equations: list[str], units: dict[str, str]) -> list[dict[str, Any]]:
    """Audit a list of equations ('lhs = rhs' or expression) against variable unit definitions."""
    local_syms = {name: sp.Symbol(name) for name in units}
    sym_dims = {local_syms[name]: parse_unit_expr(u) for name, u in units.items()}
    findings: list[dict[str, Any]] = []

    for eq_str in equations:
        raw = str(eq_str).strip()
        if not raw:
            continue
        eq_errors: list[str] = []
        try:
            if "=" in raw and "==" not in raw and "<=" not in raw and ">=" not in raw:
                lhs_s, rhs_s = raw.split("=", 1)
                lhs = sp.sympify(lhs_s.strip(), locals=local_syms)
                rhs = sp.sympify(rhs_s.strip(), locals=local_syms)
                d_l = _infer_expr_dimension(lhs, sym_dims, eq_errors)
                d_r = _infer_expr_dimension(rhs, sym_dims, eq_errors)
                if sp.simplify(d_l / d_r) != 1:
                    eq_errors.append(f"LHS `{lhs_s.strip()}` has dim `{d_l}` != RHS `{rhs_s.strip()}` dim `{d_r}`")
            else:
                ex = sp.sympify(raw.replace("==", "-(") + (")" if "==" in raw else ""), locals=local_syms)
                _infer_expr_dimension(ex, sym_dims, eq_errors)
        except Exception as exc:
            eq_errors.append(f"SymPy parse error for `{raw}`: {exc}")

        if eq_errors:
            findings.append({"equation": raw, "errors": eq_errors})
    return findings


def _load_workspace_results(ws: Path) -> dict[str, Any]:
    merged: dict[str, Any] = {}
    fig_dir = ws / "figures"
    if not fig_dir.is_dir():
        return merged
    all_p = fig_dir / "all_results.json"
    if all_p.is_file():
        try:
            d = json.loads(all_p.read_text(encoding="utf-8"))
            if isinstance(d, dict):
                merged.update(d)
        except Exception:
            pass
    for pf in sorted(fig_dir.glob("problem_*_results.json")):
        try:
            d = json.loads(pf.read_text(encoding="utf-8"))
            if isinstance(d, dict):
                merged[pf.stem] = d
                for k, v in d.items():
                    merged.setdefault(k, v)
        except Exception:
            continue
    return merged


def _resolve_dotpath(data: dict[str, Any], path: str) -> Any:
    cur: Any = data
    for part in path.split("."):
        if isinstance(cur, dict) and part in cur:
            cur = cur[part]
        else:
            return None
    return cur


def check_invariants(invariants: list[dict[str, Any]], results: dict[str, Any]) -> list[dict[str, Any]]:
    """Evaluate declared conservation / simplex / bound invariants against workspace result JSONs."""
    violations: list[dict[str, Any]] = []
    for inv in invariants:
        if not isinstance(inv, dict):
            continue
        name = str(inv.get("name") or inv.get("kind") or "invariant")
        kind = str(inv.get("kind") or "").strip().lower()
        key = str(inv.get("key") or "").strip()
        tol = float(inv.get("tol") or 1e-4)

        if kind == "sum_to":
            val = _resolve_dotpath(results, key)
            if val is None:
                continue
            target = float(inv.get("target", 1.0))
            if isinstance(val, list):
                s = sum(float(x) for x in val)
                if abs(s - target) > tol:
                    violations.append({"invariant": name, "reason": f"sum({key})={s:.6f} != {target} (tol={tol})"})
        elif kind == "bounds":
            val = _resolve_dotpath(results, key)
            if val is None:
                continue
            lo = inv.get("min")
            hi = inv.get("max")
            arr = val if isinstance(val, list) else [val]
            for x in arr:
                fx = float(x)
                if lo is not None and fx < float(lo) - tol:
                    violations.append({"invariant": name, "reason": f"{key} value {fx} < min {lo}"})
                    break
                if hi is not None and fx > float(hi) + tol:
                    violations.append({"invariant": name, "reason": f"{key} value {fx} > max {hi}"})
                    break
        elif kind == "conservation":
            lhs_keys = inv.get("lhs_keys") or []
            rhs_keys = inv.get("rhs_keys") or []
            lhs_vals = [_resolve_dotpath(results, k) for k in lhs_keys]
            rhs_vals = [_resolve_dotpath(results, k) for k in rhs_keys]
            if any(v is None for v in lhs_vals + rhs_vals):
                continue
            s_l = sum(sum(v) if isinstance(v, list) else float(v) for v in lhs_vals)
            s_r = sum(sum(v) if isinstance(v, list) else float(v) for v in rhs_vals)
            if abs(s_l - s_r) > tol:
                violations.append({"invariant": name, "reason": f"Conservation breach: sum({lhs_keys})={s_l:.6f} != sum({rhs_keys})={s_r:.6f}"})
    return violations


def run_math_sanity(ws: Path) -> dict[str, Any]:
    ws = ws.resolve()
    spec_p = ws / "MATH_SANITY_SPEC.json"
    spec: dict[str, Any] = {}
    if spec_p.is_file():
        try:
            spec = json.loads(spec_p.read_text(encoding="utf-8"))
        except Exception as exc:
            return {"ok": False, "status": "fail", "returncode": 1, "error": f"Invalid MATH_SANITY_SPEC.json: {exc}"}

    # Also support embedded <!-- BEGIN MATH_SANITY_SPEC --> JSON inside MODELING_REPORT.md
    if not spec and (ws / "MODELING_REPORT.md").is_file():
        txt = (ws / "MODELING_REPORT.md").read_text(encoding="utf-8", errors="replace")
        m = re.search(r"<!--\s*BEGIN MATH_SANITY_SPEC\s*-->([\s\S]*?)<!--\s*END MATH_SANITY_SPEC\s*-->", txt)
        if m:
            raw_blk = re.sub(r"^```(?:json)?\s*|\s*```$", "", m.group(1).strip())
            try:
                spec = json.loads(raw_blk)
            except Exception:
                spec = {}

    if not spec:
        return {
            "ok": True,
            "status": "skipped",
            "returncode": 2,
            "reason": "No MATH_SANITY_SPEC.json or embedded MATH_SANITY_SPEC block found.",
            "dimensional_errors": [],
            "invariant_violations": [],
        }

    units = spec.get("units") or {}
    equations = spec.get("equations") or []
    invariants = spec.get("invariants") or []

    dim_errors = check_equation_dimensions(equations, units) if equations and units else []
    results = _load_workspace_results(ws)
    inv_errors = check_invariants(invariants, results) if invariants and results else []

    ok = not dim_errors and not inv_errors
    return {
        "ok": ok,
        "status": "pass" if ok else "fail",
        "returncode": 0 if ok else 1,
        "equations_checked": len(equations),
        "invariants_checked": len(invariants),
        "dimensional_errors": dim_errors,
        "invariant_violations": inv_errors,
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="SymPy dimensional analysis & conservation invariant checker.")
    ap.add_argument("workspace", nargs="?", default=".")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)

    res = run_math_sanity(Path(args.workspace))
    if args.json:
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return int(res["returncode"])
    if res["returncode"] == 2:
        print(f"[SKIP] {res.get('reason', '')}")
        return 2
    print(f"Math Sanity Check (SymPy): {res['status'].upper()} (equations={res['equations_checked']}, invariants={res['invariants_checked']})")
    for item in res["dimensional_errors"]:
        print(f"  [DIM FAIL] {item['equation']}")
        for err in item["errors"]:
            print(f"             -> {err}")
    for inv in res["invariant_violations"]:
        print(f"  [INV FAIL] {inv['invariant']}: {inv['reason']}")
    return int(res["returncode"])


if __name__ == "__main__":
    raise SystemExit(main())

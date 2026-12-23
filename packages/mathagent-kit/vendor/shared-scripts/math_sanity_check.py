#!/usr/bin/env python3
"""Deterministic Symbolic Math Sanity Checker (SymPy Dimensional Analysis + Conservation Invariants).

Performs two zero-LLM deterministic audits:
  1. Dimensional Homogeneity Audit:
     Verifies that equations declared in `MATH_SANITY_SPEC.json` (or explicit `<!-- BEGIN MATH_SANITY_SPEC -->`
     blocks in `MODELING_REPORT.md`) never add/subtract quantities with incompatible physical/economic units
     (e.g., `cost_wan + cost_yuan`, `km + km/h`, `dimensionless + yuan`).
  2. Conservation & Boundary Invariant Audit:
     Evaluates declared algebraic invariants against computed workspace results (results/*.json,
     results.json, or legacy figures/*results.json), such as `abs(sum(weights) - 1) < 1e-4`, `0 <= eff <= 1`,
     or `flow_in == flow_out`.

Exit codes:
  0 = all dimensional equations & invariants passed
  1 = dimensional mismatch or invariant violation detected
  2 = no spec (skipped), or results not yet available before solving (pending)

Physical dimensions do not certify numeric scale factors. Convert quantities
to consistent units before substitution and check the actual numerical outputs.
"""

from __future__ import annotations

import argparse
import ast
import json
import math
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
_D_FORCE = _D_MASS * _D_LEN / _D_TIME**2
_D_ENERGY = _D_FORCE * _D_LEN
_D_POWER = _D_ENERGY / _D_TIME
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
    "km": _D_LEN, "千米": _D_LEN, "公里": _D_LEN, "mm": _D_LEN, "cm": _D_LEN,
    # Mass
    "kg": _D_MASS, "千克": _D_MASS, "g": _D_MASS, "mg": _D_MASS,
    "t": _D_MASS, "ton": _D_MASS, "吨": _D_MASS,
    # Time
    "s": _D_TIME, "sec": _D_TIME, "秒": _D_TIME,
    "min": _D_TIME, "分钟": _D_TIME,
    "h": _D_TIME, "hr": _D_TIME, "小时": _D_TIME,
    "d": _D_TIME, "day": _D_TIME, "天": _D_TIME,
    "yr": _D_TIME, "year": _D_TIME, "年": _D_TIME,
    # Currency (deliberately distinct symbols for yuan vs wan-yuan to catch 10^4 scale mixing!)
    "元": _D_CURR_YUAN, "yuan": _D_CURR_YUAN, "cny": _D_CURR_YUAN, "rmb": _D_CURR_YUAN,
    "万元": _D_CURR_WAN, "wan_yuan": _D_CURR_WAN, "wanyuan": _D_CURR_WAN,
    "usd": _D_CURR_USD, "dollar": _D_CURR_USD, "美元": _D_CURR_USD,
    # Energy / Power
    "j": _D_ENERGY, "kj": _D_ENERGY, "mj": _D_ENERGY, "wh": _D_ENERGY, "kwh": _D_ENERGY,
    "mw": _D_POWER, "w": _D_POWER, "kw": _D_POWER, "瓦": _D_POWER, "千瓦": _D_POWER,
    "n": _D_FORCE, "kn": _D_FORCE, "hz": 1 / _D_TIME,
    "pa": _D_FORCE / _D_LEN**2, "kpa": _D_FORCE / _D_LEN**2, "mpa": _D_FORCE / _D_LEN**2,
    "l": _D_LEN**3, "ml": _D_LEN**3,
    # Temperature
    "k": _D_TEMP, "c": _D_TEMP, "°c": _D_TEMP, "℃": _D_TEMP,
    # Count
    "辆": _D_COUNT, "台": _D_COUNT, "人": _D_COUNT, "件": _D_COUNT, "count": _D_COUNT,
}


def parse_unit_expr(unit_str: str) -> sp.Expr:
    """Parse simple unit expression like 'km/h', '元/吨', 'kg/(m^2*s)', '万元' into a SymPy monomial."""
    # Dimensions only. The caller still needs to normalize scales (e.g. km vs m).
    if not isinstance(unit_str, str):
        raise ValueError("unit must be a string")
    raw = unit_str.strip().lower().replace("²", "^2").replace("³", "^3").replace("**", "^")
    if raw in _UNIT_MAP:
        return _UNIT_MAP[raw]
    # Treat unknown names as distinct dimensions, including non-ASCII labels.
    raw = re.sub(r"\s*([/*·×^()])\s*", r"\1", raw)
    raw = re.sub(r"(?<=[\w)])\s+(?=[\w(])", "*", raw)
    tokens = re.findall(r"[^/*·×^()]+|[/*·×^()]", raw)
    pos = 0

    def product() -> sp.Expr:
        nonlocal pos
        res = _D_UNITLESS
        op = "*"
        while True:
            if pos >= len(tokens) or tokens[pos] in {")", "^", "*", "/", "·", "×"}:
                raise ValueError(f"missing unit in {raw}")
            token = tokens[pos]
            pos += 1
            if token == "(":
                dim = product()
                if pos >= len(tokens) or tokens[pos] != ")":
                    raise ValueError(f"unbalanced parentheses in {raw}")
                pos += 1
            else:
                dim = _UNIT_MAP.get(token, sp.Symbol(f"U_{token}", positive=True))
            if pos < len(tokens) and tokens[pos] == "^":
                if pos + 1 == len(tokens) or not re.fullmatch(r"[-+]?\d+", tokens[pos + 1]):
                    raise ValueError(f"invalid unit power in {raw}")
                dim **= int(tokens[pos + 1])
                pos += 2
            res = res / dim if op == "/" else res * dim
            if pos == len(tokens) or tokens[pos] == ")":
                return res
            op = tokens[pos]
            if op not in {"*", "/", "·", "×"}:
                raise ValueError(f"invalid product in {raw}")
            pos += 1

    dim = product()
    if pos != len(tokens):
        raise ValueError(f"unbalanced parentheses in {raw}")
    return dim


def _infer_expr_dimension(node: ast.AST, units: dict[str, sp.Expr]) -> sp.Expr:
    """Check the original expression tree before simplification, without executing formula text."""
    def infer(arg):
        return _infer_expr_dimension(arg, units)

    def compatible(args):
        reference = None
        for arg in args:
            dim = infer(arg)
            if isinstance(arg, ast.Constant) and arg.value == 0:
                continue  # A quantity can be compared with or added to zero.
            if reference is not None and reference != dim:
                raise ValueError(f"Dimensional mismatch: {reference} != {dim} in {ast.unparse(node)}")
            reference = dim
        return _D_UNITLESS if reference is None else reference

    if isinstance(node, ast.Constant) and type(node.value) in (int, float) and math.isfinite(node.value):
        return _D_UNITLESS
    if isinstance(node, ast.Name):
        if node.id in units:
            return units[node.id]
        if node.id in {"pi", "e", "E"}:
            return _D_UNITLESS
        raise ValueError(f"Missing unit for {node.id} (use 1 for a dimensionless variable)")
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.USub, ast.UAdd)):
        return infer(node.operand)
    if isinstance(node, ast.Compare) and all(isinstance(op, (ast.Eq, ast.Lt, ast.LtE, ast.Gt, ast.GtE)) for op in node.ops):
        return compatible([node.left, *node.comparators])
    if isinstance(node, ast.BinOp):
        if isinstance(node.op, (ast.Add, ast.Sub)):
            return compatible([node.left, node.right])
        left, right = infer(node.left), infer(node.right)
        if isinstance(node.op, ast.Mult):
            return left * right
        if isinstance(node.op, ast.Div):
            return left / right
        if isinstance(node.op, ast.Pow):
            if right != _D_UNITLESS:
                raise ValueError("Exponent must be dimensionless")
            if left == _D_UNITLESS:
                return left
            exponent = node.right
            if isinstance(exponent, ast.BinOp) and isinstance(exponent.op, ast.Div):
                power = sp.Rational(ast.literal_eval(exponent.left), ast.literal_eval(exponent.right))
            else:
                power = sp.Rational(str(ast.literal_eval(exponent)))
            if not power.is_finite:
                raise ValueError("Exponent must be finite")
            return left ** power
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.args and not node.keywords:
        name = node.func.id.lower()
        if name in {"min", "max", "eq"}:
            return compatible(node.args)
        if len(node.args) == 1:
            dim = infer(node.args[0])
            if name == "abs":
                return dim
            if name == "sqrt":
                return sp.sqrt(dim)
            if name in {"exp", "log", "ln", "sin", "cos", "tan", "asin", "acos", "atan", "tanh"}:
                if dim != _D_UNITLESS:
                    raise ValueError(f"Function {name} requires a dimensionless argument")
                return dim
    raise ValueError(f"Unsupported expression: {ast.unparse(node)}")


def check_equation_dimensions(equations: list, units: dict[str, str]) -> list[dict[str, Any]]:
    """Accept strings and objects with equation/expr or lhs and rhs, plus optional local units."""
    findings = []
    for item in equations:
        raw, local = item, units
        try:
            if isinstance(item, dict):
                if "lhs" in item and "rhs" in item:
                    raw = f"{item['lhs']} = {item['rhs']}"
                else:
                    raw = item.get("equation") or item.get("expr") or item.get("expression")
                local = {**units, **item.get("units", {})}
            if not isinstance(raw, str) or not raw.strip():
                raise ValueError("Provide equation text or both lhs and rhs")
            dims = {key: parse_unit_expr(value) for key, value in local.items()}
            formula = re.sub(r"(?<![!<>=])=(?!=)", "==", raw.strip()).replace("^", "**")
            _infer_expr_dimension(ast.parse(formula, mode="eval").body, dims)
        except (ValueError, TypeError, SyntaxError, ArithmeticError, RecursionError) as exc:
            findings.append({"equation": str(raw or item), "errors": [str(exc)]})
    return findings


def _load_workspace_results(ws: Path) -> dict[str, Any]:
    """Allow q1.weights for results/q1.json. Require qualification for ambiguous per-question keys."""
    merged = {}
    for directory in (ws / "figures", ws, ws / "results"):
        if directory == ws:
            files = []
        elif directory.name == "figures":
            files = sorted(directory.glob("problem_*_results.json"))
        else:
            files = sorted(directory.glob("*.json"))
        keys, duplicates, namespaced = {}, set(), {}
        for path in files:
            if path.stem in {"results", "all_results"} or not path.is_file():
                continue
            obj = json.loads(path.read_text(encoding="utf-8-sig"))
            namespaced[path.stem] = obj
            if isinstance(obj, dict):
                duplicates.update(keys.keys() & obj.keys())
                keys.update(obj)
        merged.update(keys)
        for key in duplicates:
            merged.pop(key, None)
        merged.update(namespaced)
        for filename in (("results.json",) if directory == ws else ("results.json", "all_results.json")):
            path = directory / filename
            if path.is_file():
                obj = json.loads(path.read_text(encoding="utf-8-sig"))
                if not isinstance(obj, dict):
                    raise ValueError(f"{path} must contain a JSON object")
                merged.update(obj)
    return merged


def _resolve_dotpath(data: dict[str, Any], path: str) -> Any:
    cur = data
    for part in path.split("."):
        if isinstance(cur, dict) and part in cur:
            cur = cur[part]
        elif isinstance(cur, list) and part.isdigit() and int(part) < len(cur):
            cur = cur[int(part)]
        else:
            raise KeyError(f"Missing or ambiguous result key {path!r}. Qualify it as q1.key for results/q1.json.")
    return cur


def _number(value):
    if isinstance(value, bool) or not math.isfinite(float(value)):
        raise ValueError(f"Expected a finite number, received {value!r}")
    return float(value)


def _check_invariant(inv: dict, results: dict) -> None:
    kind = str(inv.get("kind", "")).strip().lower()
    tol = _number(inv.get("tol", 1e-4))
    if tol < 0:
        raise ValueError("Negative tolerance")
    if kind not in {"sum_to", "bounds", "conservation"}:
        raise ValueError(f"Unknown invariant kind {kind!r}")

    def values(key, *, vector=False):
        val = _resolve_dotpath(results, key)
        if vector and not isinstance(val, list):
            raise ValueError(f"{key} must be a list")
        if isinstance(val, list) and not val:
            raise ValueError(f"{key} is empty")
        return [_number(v) for v in (val if isinstance(val, list) else [val])]

    if kind == "conservation":
        left, right = inv.get("lhs_keys"), inv.get("rhs_keys")
        if not all(isinstance(group, list) and group and all(isinstance(k, str) and k for k in group)
                   for group in (left, right)):
            raise ValueError("conservation requires nonempty lhs_keys and rhs_keys")
        lhs, rhs = (math.fsum(x for k in group for x in values(k)) for group in (left, right))
        if abs(lhs - rhs) > tol:
            raise ValueError(f"Conservation breach: sum({left})={lhs} != sum({right})={rhs} (tol={tol})")
        return

    key = inv.get("key")
    if not isinstance(key, str) or not key.strip():
        raise ValueError("Missing 'key'")
    if kind == "sum_to":
        target = _number(inv.get("target", 1.0))
        total = math.fsum(values(key, vector=True))
        if abs(total - target) > tol:
            raise ValueError(f"sum({key})={total} != {target} (tol={tol})")
    else:
        if inv.get("min") is None and inv.get("max") is None:
            raise ValueError("bounds requires min or max")
        lo = _number(inv["min"]) if inv.get("min") is not None else -math.inf
        hi = _number(inv["max"]) if inv.get("max") is not None else math.inf
        if lo > hi:
            raise ValueError("min exceeds max")
        for x in values(key):
            if x < lo - tol or x > hi + tol:
                raise ValueError(f"{key} value {x} outside [{lo}, {hi}] (tol={tol})")


def check_invariants(invariants: list[dict[str, Any]], results: dict[str, Any], *, pending=None) -> list[dict[str, Any]]:
    """Only pre-solve planning can explicitly defer checks with no available outputs."""
    violations = []
    for idx, inv in enumerate(invariants):
        name = f"invariants[{idx}]"
        try:
            if not isinstance(inv, dict):
                raise ValueError("Each invariant must be an object")
            name = str(inv.get("name") or inv.get("kind") or name)
            _check_invariant(inv, results)
        except (KeyError, ValueError, TypeError, ArithmeticError) as exc:
            target = pending if isinstance(exc, KeyError) and pending is not None else violations
            target.append({"invariant": name, "reason": str(exc)})
    return violations


def run_math_sanity(ws: Path, *, require_results: bool = False) -> dict[str, Any]:
    ws = ws.resolve()
    spec_p = ws / "MATH_SANITY_SPEC.json"
    try:
        raw = spec_p.read_text(encoding="utf-8-sig") if spec_p.is_file() else None
        if raw is None and (ws / "MODELING_REPORT.md").is_file():
            txt = (ws / "MODELING_REPORT.md").read_text(encoding="utf-8", errors="replace")
            m = re.search(r"<!--\s*BEGIN MATH_SANITY_SPEC\s*-->([\s\S]*?)<!--\s*END MATH_SANITY_SPEC\s*-->", txt)
            if m:
                raw = re.sub(r"^```(?:json)?\s*|\s*```$", "", m.group(1).strip())
        if raw is None:
            return {
                "ok": True, "status": "skipped", "returncode": 2,
                "reason": "No MATH_SANITY_SPEC.json or embedded MATH_SANITY_SPEC block found.",
                "dimensional_errors": [], "invariant_violations": [],
            }

        spec = json.loads(raw)
        if not isinstance(spec, dict):
            raise ValueError("MATH_SANITY_SPEC must be a JSON object")
        units = spec.get("units", {})
        equations = spec.get("equations", [])
        invariants = spec.get("invariants", [])
        if not isinstance(units, dict) or not isinstance(equations, list) or not isinstance(invariants, list):
            raise ValueError("Expected units object, equations list and invariants list")
        if not equations and not invariants:
            raise ValueError("Specify at least one equation or invariant")
        dim_errors = check_equation_dimensions(equations, units)
        results = _load_workspace_results(ws) if invariants else {}
    except (OSError, ValueError) as exc:
        return {"ok": False, "status": "fail", "returncode": 1, "error": str(exc)}

    pending = []
    inv_errors = check_invariants(invariants, results, pending=pending if not require_results and not results else None)
    passed = not dim_errors and not inv_errors
    return {
        "ok": passed and not pending,
        "status": "fail" if not passed else "pending" if pending else "pass",
        "returncode": 1 if not passed else 2 if pending else 0,
        "equations_checked": len(equations),
        "invariants_checked": len(invariants) - len(pending),
        "dimensional_errors": dim_errors,
        "invariant_violations": inv_errors,
        "invariants_pending": pending,
        "reason": "No computed outputs yet. Repeat with --require-results after solving." if pending else "",
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="SymPy dimensional analysis & conservation invariant checker.")
    ap.add_argument("workspace", nargs="?", default=".")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--require-results", action="store_true", help="Fail if any declared invariant lacks output data")
    args = ap.parse_args(argv)

    res = run_math_sanity(Path(args.workspace), require_results=args.require_results)
    if args.json:
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return int(res["returncode"])
    if res.get("error"):
        print(f"[FAIL] {res['error']}")
        return 1
    if res["returncode"] == 2:
        print(f"[{res['status'].upper()}] {res.get('reason', '')}")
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

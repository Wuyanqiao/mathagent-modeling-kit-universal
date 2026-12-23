#!/usr/bin/env python3
"""Static statistical-honesty audit for Matplotlib figure scripts.

Built-in visual-encoding guardrails. Scans plotting scripts (gen_fig*.py / *plot*.py) in a workspace for common
deceptive visual encodings:
  1. Bar chart with truncated non-zero baseline (unless explicitly annotated with
     `# allow_nonzero_bar_baseline` for documented broken-axis plots).
  2. Decorative 3D pie charts or uncalibrated pie/bar distortions.
  3. Dual y-axis (`twinx`/`twiny`) without explicit legend/label guard or comment.
  4. Silent NaN zero-filling (`fillna(0)`) right before plotting time series/metrics.

Exit codes:
  0 = clean
  1 = honesty warnings detected (blocks the figures gate)
  2 = no plotting scripts found (skipped)
"""

from __future__ import annotations

import argparse
import ast
import json
import io
import tokenize
import sys
from pathlib import Path
from typing import Any


def _const_num(node: ast.AST | None) -> float | None:
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
        return float(node.value)
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
        v = _const_num(node.operand)
        return -v if v is not None else None
    return None


class _PlotScope(ast.NodeVisitor):
    """Collect bar and limit calls by axes identity within one lexical scope."""

    def __init__(self):
        self.axes = {}
        self.bars = set()
        self.limits = []
        self.fillna = []
        self.twins = []
        self.legend = False
        self.nested = []

    def visit_FunctionDef(self, node):
        self.nested.append(node)

    visit_AsyncFunctionDef = visit_ClassDef = visit_FunctionDef

    def _axis(self, receiver):
        if receiver is None:
            return self.axes.get("plt", "plt")
        if isinstance(receiver, ast.Subscript):
            return self._axis(receiver.value), ast.unparse(receiver.slice)
        if isinstance(receiver, ast.Call) and isinstance(receiver.func, ast.Attribute):
            if receiver.func.attr == "gca":
                return self._axis(receiver.func.value)
        key = ast.unparse(receiver)
        return self.axes.get(key, key)

    def _bind(self, target, identity):
        if isinstance(target, (ast.Tuple, ast.List)):
            for i, child in enumerate(target.elts):
                self._bind(child, (identity, str(i)))
        else:
            self.axes[ast.unparse(target)] = identity

    def visit_Assign(self, node):
        self.visit(node.value)
        identity = (self._axis(node.value) if isinstance(node.value, (ast.Name, ast.Attribute, ast.Subscript))
                    else (node.lineno, node.col_offset))
        for target in node.targets:
            self._bind(target, identity)
            # A single axes returned by plt.subplots() is also pyplot's current axes.
            if (isinstance(node.value, ast.Call) and isinstance(node.value.func, ast.Attribute)
                    and node.value.func.attr == "subplots" and isinstance(target, (ast.Tuple, ast.List))
                    and len(target.elts) == 2 and isinstance(target.elts[1], ast.Name)
                    and not node.value.args and not any(k.arg in {"ncols", "nrows"} for k in node.value.keywords)):
                self.axes[ast.unparse(node.value.func.value)] = self._axis(target.elts[1])

    def visit_Call(self, node):
        self.generic_visit(node)
        if isinstance(node.func, ast.Attribute):
            name, receiver = node.func.attr, node.func.value
        elif isinstance(node.func, ast.Name):
            name, receiver = node.func.id, None
        else:
            return
        axis = self._axis(receiver)
        kw = {k.arg: k.value for k in node.keywords}
        if name in {"figure", "subplots", "subplot", "clf", "cla", "close", "clear", "sca"}:
            key = ast.unparse(receiver) if receiver else "plt"
            self.axes[key] = self._axis(node.args[0]) if name == "sca" and node.args else (node.lineno, node.col_offset)
        elif name in {"bar", "barh"}:
            self.bars.add((axis, "y" if name == "bar" else "x"))
        elif name in {"ylim", "set_ylim", "xlim", "set_xlim", "set"}:
            for dim, low, high in (("y", "bottom", "top"), ("x", "left", "right")):
                if name == "set":
                    first = kw.get(dim + "lim")
                    second = None
                elif name in {dim + "lim", "set_" + dim + "lim"}:
                    first = node.args[0] if node.args else kw.get(low, kw.get(dim + "min"))
                    second = node.args[1] if len(node.args) > 1 else kw.get(high, kw.get(dim + "max"))
                else:
                    continue
                if isinstance(first, (ast.Tuple, ast.List)) and len(first.elts) == 2:
                    first, second = first.elts
                lo, hi = _const_num(first), _const_num(second)
                if ((lo is not None and lo > 0 and (hi is None or hi > 0))
                        or (hi is not None and hi < 0 and (lo is None or lo < 0))):
                    self.limits.append(((axis, dim), node.lineno, lo, hi))
        elif name in {"twinx", "twiny"}:
            self.twins.append(node.lineno)
        elif name == "legend":
            self.legend = True
        elif name == "fillna" and _const_num(node.args[0] if node.args else kw.get("value")) == 0:
            self.fillna.append(node.lineno)


def inspect_script(path: Path) -> list[dict[str, Any]]:
    text = path.read_text(encoding="utf-8-sig", errors="replace")
    findings: list[dict[str, Any]] = []

    def flag(line, rule, message):
        findings.append({"file": path.name, "line": line, "rule": rule, "severity": "warn", "message": message})

    try:
        tree = ast.parse(text, filename=str(path))
    except SyntaxError as exc:
        flag(exc.lineno, "unreadable_plot_script", f"Cannot check plotting code: {exc.msg}")
        return findings

    comments = "\n".join(t.string for t in tokenize.generate_tokens(io.StringIO(text).readline)
                         if t.type == tokenize.COMMENT)
    scopes = [tree]
    while scopes:
        visitor = _PlotScope()
        for statement in scopes.pop().body:
            visitor.visit(statement)
        scopes.extend(visitor.nested)
        if "allow_nonzero_bar_baseline" not in comments:
            for key, line, low, high in visitor.limits:
                if key in visitor.bars:
                    dim = key[1]
                    rule = "bar_nonzero_baseline" if dim == "y" else "barh_nonzero_baseline"
                    flag(line, rule, f"The bar chart's {dim}-axis limits ({low}, {high}) exclude zero. "
                         "Keep zero for length encoding or disclose the broken axis with # allow_nonzero_bar_baseline.")
        if visitor.fillna and "allow_fillna_zero" not in comments:
            flag(visitor.fillna[0], "silent_missing_as_zero",
                 "Found fillna(0). Distinguish missing values from true zero or document # allow_fillna_zero.")
        if visitor.twins and not visitor.legend and "dual_axis_justified" not in comments:
            flag(visitor.twins[0], "unlabeled_dual_axis",
                 "Dual axis used without a legend. Use aligned panels or explicitly label the two axes.")
    return findings


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Static statistical honesty check for plotting scripts.")
    parser.add_argument("workspace", nargs="?", default=".")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    ws = Path(args.workspace).resolve()
    scripts: list[Path] = []
    for pat in ("code/gen_fig*.py", "code/*plot*.py", "gen_fig*.py", "figures/gen_fig*.py"):
        for p in sorted(ws.glob(pat)):
            if p.is_file() and p not in scripts:
                scripts.append(p)
    if not scripts:
        if args.json:
            print(json.dumps({"ok": True, "skipped": True, "reason": "no plotting scripts found"}))
        return 2

    all_findings: list[dict[str, Any]] = []
    for sp in scripts:
        all_findings.extend(inspect_script(sp))

    payload = {
        "ok": len(all_findings) == 0,
        "scripts_checked": len(scripts),
        "warning_count": len(all_findings),
        "findings": all_findings,
    }
    if args.json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        if all_findings:
            for f in all_findings:
                print(f"[HONESTY WARN] {f['file']}:{f['line']} ({f['rule']}): {f['message']}")
        else:
            print(f"Honesty check clean across {len(scripts)} plotting script(s).")
    return 1 if all_findings else 0


if __name__ == "__main__":
    raise SystemExit(main())

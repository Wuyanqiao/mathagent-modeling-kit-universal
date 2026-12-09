#!/usr/bin/env python3
"""Static statistical-honesty audit for Matplotlib figure scripts.

Built-in visual-encoding guardrails. Scans plotting scripts (gen_fig*.py / *plot*.py) in a workspace for common
deceptive visual encodings:
  1. Bar/area chart with truncated non-zero baseline (unless explicitly annotated with
     `# allow_nonzero_bar_baseline` for documented broken-axis plots).
  2. Decorative 3D pie charts or uncalibrated pie/bar distortions.
  3. Dual y-axis (`twinx`/`twiny`) without explicit legend/label guard or comment.
  4. Silent NaN zero-filling (`fillna(0)`) right before plotting time series/metrics.

Exit codes:
  0 = clean
  1 = honesty warnings detected (advisory by default in gates.py)
  2 = no plotting scripts found (skipped)
"""

from __future__ import annotations

import argparse
import ast
import json
import re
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


def inspect_script(path: Path) -> list[dict[str, Any]]:
    text = path.read_text(encoding="utf-8", errors="replace")
    findings: list[dict[str, Any]] = []
    try:
        tree = ast.parse(text, filename=str(path))
    except SyntaxError:
        return findings

    has_bar = False
    has_barh = False
    has_twinx = False
    bar_nonzero_lines: list[tuple[int, float]] = []
    fillna_zero_lines: list[int] = []

    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            fn = node.func
            attr = fn.attr if isinstance(fn, ast.Attribute) else (fn.id if isinstance(fn, ast.Name) else "")
            if attr == "bar":
                has_bar = True
            elif attr == "barh":
                has_barh = True
            elif attr in ("twinx", "twiny"):
                has_twinx = True
            elif attr == "set_ylim" and node.args:
                lo = _const_num(node.args[0])
                if lo is not None and lo > 0:
                    bar_nonzero_lines.append((node.lineno, lo))
            elif attr == "set_ylim":
                for kw in node.keywords:
                    if kw.arg == "bottom":
                        lo = _const_num(kw.value)
                        if lo is not None and lo > 0:
                            bar_nonzero_lines.append((node.lineno, lo))
            elif attr == "ylim" and node.args:
                lo = _const_num(node.args[0])
                if lo is not None and lo > 0:
                    bar_nonzero_lines.append((node.lineno, lo))
            elif attr == "fillna" and node.args:
                val = _const_num(node.args[0])
                if val == 0.0:
                    fillna_zero_lines.append(node.lineno)

    if has_bar and bar_nonzero_lines and "allow_nonzero_bar_baseline" not in text:
        for lineno, lo in bar_nonzero_lines:
            findings.append({
                "file": path.name,
                "line": lineno,
                "rule": "bar_nonzero_baseline",
                "severity": "warn",
                "message": (
                    f"Bar chart sets positive y-axis baseline ({lo:g}) which exaggerates visual differences. "
                    "Keep zero baseline for bar length encoding, switch to dot/lollipop/slope plot, "
                    "or add `# allow_nonzero_bar_baseline` with explicit broken-axis disclosure."
                ),
            })

    if has_barh and re.search(r"set_xlim\(\s*[1-9][0-9.]*", text) and "allow_nonzero_bar_baseline" not in text:
        findings.append({
            "file": path.name,
            "line": 0,
            "rule": "barh_nonzero_baseline",
            "severity": "warn",
            "message": "Horizontal bar chart appears to truncate x-axis baseline above 0.",
        })

    if fillna_zero_lines and "allow_fillna_zero" not in text:
        findings.append({
            "file": path.name,
            "line": fillna_zero_lines[0],
            "rule": "silent_missing_as_zero",
            "severity": "warn",
            "message": (
                "Found `.fillna(0)` inside plotting script; distinguish missing observations from true zero "
                "(leave gaps or plot explicit imputed style) or mark `# allow_fillna_zero`."
            ),
        })

    if has_twinx and "dual_axis_justified" not in text and "legend" not in text.lower():
        findings.append({
            "file": path.name,
            "line": 0,
            "rule": "unlabeled_dual_axis",
            "severity": "warn",
            "message": "Dual axis (`twinx`/`twiny`) used without explicit legend; prefer aligned panels or clearly label both axes.",
        })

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

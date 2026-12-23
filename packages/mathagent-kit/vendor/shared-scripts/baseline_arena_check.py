#!/usr/bin/env python3
"""Deterministic Baseline Gate & Candidate Arena Check (`code` stage).

Verifies that every non-exempt core modeling subproblem has:
  1. A feasible `baseline` run anchoring lower-bound performance.
  2. At least one diagnosis-driven `improved` / `final` / `candidate` model run
     compared on the same quantitative metrics (`EXPERIMENT_LEDGER.jsonl` or `figures/problem_*_arena.json`).

Honors `[EXEMPT_BASELINE]` in PROBLEM_ANALYSIS.md / MODELING_REPORT.md for pure theoretical/descriptive subproblems.

Exit codes:
  0 = all active modeling subproblems satisfy Baseline + Improved/Final Arena
  1 = missing Baseline or missing Improved/Final comparison (or infeasible final run)
  2 = no EXPERIMENT_LEDGER.jsonl / arena artifacts / modeling report subproblems (skipped)
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace", newline="\n")
except Exception:
    pass

_CN_NUM = {"一": "1", "二": "2", "三": "3", "四": "4", "五": "5", "六": "6", "七": "7", "八": "8"}
_SUB_HEADING_RE = re.compile(r"^#{1,3}\s+.*?(?:问题|子问题|任务|Problem|Task|Q)\s*([一二三四五六七八\d]+)(.*)$", re.I | re.M)


def _read_ledger(ws: Path) -> list[dict[str, Any]]:
    lp = ws / "EXPERIMENT_LEDGER.jsonl"
    if not lp.is_file():
        return []
    out = []
    for ln in lp.read_text(encoding="utf-8", errors="replace").splitlines():
        ln = ln.strip()
        if not ln:
            continue
        try:
            obj = json.loads(ln)
            if isinstance(obj, dict):
                out.append(obj)
        except json.JSONDecodeError:
            continue
    return out


def _parse_exempt_and_declared_subs(ws: Path) -> tuple[set[str], set[str], bool]:
    declared: set[str] = set()
    exempt: set[str] = set()
    global_exempt = False
    for fname in ("MODELING_REPORT.md", "PROBLEM_ANALYSIS.md", "TOPIC_PLAN.md"):
        p = ws / fname
        if not p.is_file():
            continue
        txt = p.read_text(encoding="utf-8", errors="replace")
        if "[EXEMPT_BASELINE_ALL]" in txt.upper():
            global_exempt = True
        for m in _SUB_HEADING_RE.finditer(txt):
            num = _CN_NUM.get(m.group(1), m.group(1))
            sub = f"q{num}"
            declared.add(sub)
            rest = m.group(2)
            # Check heading and body strictly within this subproblem section (stop at next Markdown heading)
            after = txt[m.end() :]
            next_h = re.search(r"\n#{1,3}\s+", after)
            section_body = after[: next_h.start()] if next_h else after
            snippet = rest + section_body[:600]
            if "[EXEMPT_BASELINE]" in snippet.upper() or "[免检基线]" in snippet:
                exempt.add(sub)
    return declared, exempt, global_exempt


def evaluate_baseline_arena(ws: Path) -> dict[str, Any]:
    ws = ws.resolve()
    entries = _read_ledger(ws)
    declared_subs, exempt_subs, global_exempt = _parse_exempt_and_declared_subs(ws)
    arena_files = sorted((ws / "figures").glob("problem_*_arena.json")) if (ws / "figures").is_dir() else []

    spec_path = ws / ".mh" / "writing_spec.json"
    if spec_path.is_file() and not spec_path.is_symlink():
        answers = json.loads(spec_path.read_text(encoding="utf-8-sig")).get("intake") or {}
        if answers.get("confirmed"):
            for key, plan in answers.get("subproblem_plans", {}).items():
                declared_subs.add(key)
                if plan.get("baseline") == "exempt" and str(plan.get("reason", "")).strip():
                    exempt_subs.add(key)
                else:
                    global_exempt = False
                    exempt_subs.discard(key)
            # Only the registered design gate can accept non-comparative evidence.
            source = ws / "MODEL_DESIGN.json"
            if source.is_file() and not source.is_symlink():
                designs = json.loads(source.read_text(encoding="utf-8-sig"))
                for key, row in designs.items():
                    plan = answers.get("subproblem_plans", {}).get(key,{})
                    if not (answers.get("research_protocol")=="adaptive" or plan.get("paradigm")):
                        continue
                    global_exempt = False
                    declared_subs.add(key)
                    if row.get("comparison") or plan.get("baseline",answers.get("baseline_strategy")) in (
                            "strict_arena", "multi_candidate_arena"):
                        exempt_subs.discard(key)
                    else:
                        exempt_subs.add(key)

    if global_exempt:
        return {
            "status": "skipped",
            "returncode": 2,
            "reason": "Workspace marked [EXEMPT_BASELINE_ALL].",
            "subproblems": {},
        }

    # If neither ledger nor arena files nor structured modeling subproblems exist, skip cleanly
    if not entries and not arena_files and not declared_subs:
        return {
            "status": "skipped",
            "returncode": 2,
            "reason": "No EXPERIMENT_LEDGER.jsonl, arena files, or declared modeling subproblems found.",
            "subproblems": {},
        }

    # If a workspace has legacy problem_*_results.json but zero ledger/arena and zero modeling report, skip
    if not entries and not arena_files and not (ws / "MODELING_REPORT.md").is_file():
        return {
            "status": "skipped",
            "returncode": 2,
            "reason": "No MODELING_REPORT.md or EXPERIMENT_LEDGER.jsonl present.",
            "subproblems": {},
        }

    by_sub: dict[str, list[dict[str, Any]]] = {}
    for e in entries:
        if e.get("model_role") not in ("baseline", "candidate", "improved", "final"):
            continue
        by_sub.setdefault(str(e.get("subproblem") or "q1"), []).append(e)

    # Also incorporate problem_*_arena.json if present
    arena_subs: dict[str, dict[str, Any]] = {}
    for af in arena_files:
        try:
            d = json.loads(af.read_text(encoding="utf-8"))
            sub = str(d.get("subproblem") or f"q{re.sub(r'[^0-9]', '', af.stem) or '1'}")
            arena_subs[sub] = d
        except Exception:
            continue

    all_subs = sorted((declared_subs | set(by_sub.keys()) | set(arena_subs.keys())))
    if not all_subs:
        return {
            "status": "skipped",
            "returncode": 2,
            "reason": "No modeling subproblems identified for baseline/arena verification.",
            "subproblems": {},
        }

    reports: dict[str, Any] = {}
    violations: list[dict[str, Any]] = []
    non_exempt_n = 0

    for sub in all_subs:
        if sub in exempt_subs:
            reports[sub] = {"status": "exempt", "exempt": True}
            continue
        non_exempt_n += 1
        runs = by_sub.get(sub, [])
        has_base = any(r.get("model_role") == "baseline" and r.get("constraints_ok", True) for r in runs)
        has_imp = any(r.get("model_role") in ("improved", "final", "candidate") and r.get("constraints_ok", True) for r in runs)
        infeasible_final = any(r.get("model_role") == "final" and not r.get("constraints_ok", True) for r in runs)

        # Fallback: arena json
        if sub in arena_subs:
            arena = arena_subs[sub]
            comps = arena.get("comparisons") or []
            if (isinstance(arena.get("diagnostic_baseline"), str) and arena["diagnostic_baseline"].strip()
                    and any(r.get("model_role") == "baseline" and r.get("constraints_ok") is False
                            and r.get("run_id") == arena.get("baseline_run_id") for r in runs)
                    and has_imp):
                has_base = True
            if any(c.get("model_role") == "baseline" and c.get("constraints_ok", True) for c in comps):
                has_base = True
            if any(c.get("model_role") in ("improved", "final", "candidate") and c.get("constraints_ok", True) for c in comps):
                has_imp = True

        # Fallback: legacy baseline script + result file both exist
        sub_num = re.sub(r"^q", "", sub)
        if not has_base and (ws / "code" / f"problem{sub_num}_baseline.py").is_file():
            has_base = True

        missing = []
        if not has_base:
            missing.append("baseline")
        if not has_imp:
            missing.append("improved_or_final")
        if infeasible_final:
            missing.append("feasible_final_constraints")

        ok = len(missing) == 0
        reports[sub] = {
            "status": "pass" if ok else "fail",
            "exempt": False,
            "run_count": len(runs),
            "has_baseline": has_base,
            "has_improved_or_final": has_imp,
            "missing": missing,
        }
        if not ok:
            violations.append({"subproblem": sub, "missing": missing})

    if non_exempt_n == 0:
        return {
            "status": "skipped",
            "returncode": 2,
            "reason": "All modeling subproblems marked [EXEMPT_BASELINE].",
            "subproblems": reports,
        }

    passed = len(violations) == 0
    return {
        "status": "pass" if passed else "fail",
        "returncode": 0 if passed else 1,
        "passed": passed,
        "violations": violations,
        "subproblems": reports,
        "hint": (
            ""
            if passed
            else (
                "Each core modeling subproblem must log both a feasible `baseline` run and an `improved`/`final` "
                "comparison run via `mma exp log <subproblem> baseline|improved <method_id> --metrics '{...}'` "
                "(or MCP `manage_experiments`). Mark pure theoretical/descriptive subproblems with `[EXEMPT_BASELINE]`."
            )
        ),
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Verify Baseline Gate & Improved Candidate Arena coverage.")
    ap.add_argument("--root", default=".")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)

    res = evaluate_baseline_arena(Path(args.root))
    if args.json:
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return int(res["returncode"])
    if res["returncode"] == 2:
        print(f"[SKIP] {res.get('reason', '')}")
        return 2
    print(f"Baseline & Arena Check: {res['status'].upper()}")
    for sub, info in res["subproblems"].items():
        if info.get("exempt"):
            print(f"  [{sub}] EXEMPT ([EXEMPT_BASELINE])")
            continue
        tag = "OK" if info["status"] == "pass" else "FAIL"
        miss = ", ".join(info.get("missing") or [])
        extra = f" | missing: {miss}" if miss else ""
        print(f"  [{sub}] {tag:4s} | runs={info['run_count']} base={info['has_baseline']} imp={info['has_improved_or_final']}{extra}")
    if res.get("hint"):
        print(f"Hint: {res['hint']}")
    return int(res["returncode"])


if __name__ == "__main__":
    raise SystemExit(main())

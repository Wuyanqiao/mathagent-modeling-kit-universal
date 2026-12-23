#!/usr/bin/env python3
"""6-Dimension Deterministic Modeling Risk Probe (pre-coding & modeling gate).

Evaluates a workspace's modeling plan across 6 quantitative risk dimensions BEFORE heavy coding:
  1. data_coverage            : sample size vs selected model complexity (e.g. n < 150 + LSTM/deep learning)
  2. compute_scale            : huge integer/grid/combinatorial scale without decomposition or heuristic plan
  3. assumption_testability   : presence of falsifiable diagnostic/statistical checks (ADF/VIF/CR/residual/feasibility)
  4. output_degeneracy        : multi-objective unweighted sum, unbounded objective, or constant-weight traps
  5. perturbation_sensitivity : explicit sensitivity / robustness plan & L4 parameter sweep coverage
  6. baseline_improvement     : explicit Baseline + Improved model progression (unless [EXEMPT_BASELINE])

Exit codes:
  0 = clean or low/medium advisory risks only
  1 = one or more HIGH-risk blockers detected
  2 = no modeling plan / analysis document present yet (skipped)
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
from claim_code_check import _active_claim_text

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace", newline="\n")
except Exception:
    pass

_DEEP_METHODS_RE = re.compile(r"(?a:\b)(lstm|gru|transformer|tft|pinn|neural\s*network|deep\s*learning|cnn|gnn)(?a:\b)|深度学习|神经网络|长短期记忆", re.I)
_SEM_METHODS_RE = re.compile(r"(?a:\b)(sem|structural\s*equation)(?a:\b)|结构方程", re.I)
_ARIMA_RE = re.compile(r"(?a:\b)(s?arima|var|vecm|garch)(?a:\b)", re.I)
_EXACT_INT_RE = re.compile(r"(?a:\b)(milp|integer\s*program|branch[\s-]and[\s-]bound|exact\s*solver)(?a:\b)|混合整数|整数规划", re.I)
_DECOMP_HEUR_RE = re.compile(r"(?a:\b)(heuristic|nsga|genetic|annealing|tabu|benders|column\s*generation|lagrangian|greedy|alns)(?a:\b)|启发式|遗传|退火|分解|列生成|松弛|禁忌", re.I)
_DIAG_TEST_RE = re.compile(r"(?a:\b)(adf|kpss|vif|shapiro|ljung|durbin|hausman|cr\s*<|spearman|kmo|bartlett|cross[\s-]val|cv|loocv|placebo|parallel[\s-]trend|cfl|residual|feasib)(?a:\b)|残差|检验|一致性|交叉验证|平稳|共线性|平行趋势|安慰剂|可行性|置信区间", re.I)
_SENS_RE = re.compile(r"(?a:\b)(sensitivity|robust(?:ness)?|tornado|sobol|monte\s*carlo|bootstrap|perturbation|stress\s*test)(?a:\b)|灵敏度|敏感性|鲁棒|稳健|龙卷风|蒙特卡洛|扰动|压力测试", re.I)
_BASELINE_RE = re.compile(r"(?a:\b)(baseline|benchmark|ablation|improved|v1|v2|compare|comparison)(?a:\b)|基线|对照|基准|改进模型|优化后|消融|对比实验", re.I)
_MULTI_OBJ_RE = re.compile(r"多目标|双目标|multi[\s-]*objective|pareto|帕累托", re.I)
_NORM_OR_PARETO_RE = re.compile(r"无量纲|归一化|标准化|帕累托|pareto|epsilon|ε-约束|nsga|乌托邦|膝点|normaliz", re.I)
_SCALE_NUM_RE = re.compile(
    r"(?:(?:变量|决策变量|整数变量|节点|网格|scenarios?|variables?)\s*(?:数|规模|数量)?\s*(?:约为|约|为|=|:|：|≥|>=|>)?\s*([0-9][0-9,]{3,})(\s*万)?)"
    r"|(?:([0-9][0-9,]{3,})(\s*万)?\s*(?:个|条|项)?\s*(?:决策变量|整数变量|变量|节点|网格|scenarios?|variables?))",
    re.I,
)


def _read_text(path: Path) -> str:
    if not path.is_file():
        return ""
    return path.read_text(encoding="utf-8", errors="replace")


def _load_json(path: Path) -> dict[str, Any]:
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _extract_max_rows(data_profile: dict[str, Any]) -> int:
    max_r = int(data_profile.get("n_rows") or 0)
    for k in ("files", "tables", "sheets"):
        arr = data_profile.get(k)
        if isinstance(arr, list):
            for it in arr:
                if isinstance(it, dict):
                    max_r = max(max_r, int(it.get("rows") or it.get("n_rows") or 0))
    return max_r


def _extract_declared_scale(text: str) -> int:
    peak = 0
    for m in _SCALE_NUM_RE.finditer(text):
        raw = (m.group(1) or m.group(3) or "").replace(",", "")
        if raw.isdigit():
            val = int(raw)
            if "万" in m.group(0):
                val *= 10000
            peak = max(peak, val)
    return peak


def probe_workspace_risks(ws: Path, *, write_report: bool = True) -> dict[str, Any]:
    ws = ws.resolve()
    analysis_txt = _read_text(ws / "PROBLEM_ANALYSIS.md") or _read_text(ws / "TOPIC_PLAN.md")
    modeling_txt = _read_text(ws / "MODELING_REPORT.md")
    combined = f"{analysis_txt}\n\n{modeling_txt}".strip()
    if not combined:
        return {
            "ok": True,
            "status": "skipped",
            "returncode": 2,
            "reason": "No PROBLEM_ANALYSIS.md / MODELING_REPORT.md / TOPIC_PLAN.md found yet.",
            "risks": [],
            "dimensions": {},
        }

    combined = _active_claim_text(combined)
    data_profile = _load_json(ws / "DATA_PROFILE.json")
    param_sources = _load_json(ws / "PARAMETER_SOURCES.json")
    dag = _load_json(ws / "SUBPROBLEM_DAG.json")
    max_rows = _extract_max_rows(data_profile)
    exempt_baseline = "[EXEMPT_BASELINE]" in combined.upper() or "[免检基线]" in combined

    risks: list[dict[str, Any]] = []

    def _flag(dim: str, severity: str, code: str, message: str, mitigation: str) -> None:
        risks.append({
            "dimension": dim,
            "severity": severity,  # high | medium | low
            "code": code,
            "message": message,
            "mitigation": mitigation,
        })

    # 1. Data coverage vs model complexity
    if max_rows > 0:
        if _DEEP_METHODS_RE.search(combined) and max_rows < 150:
            _flag(
                "data_coverage",
                "high",
                "small_sample_deep_learning",
                f"Deep learning / neural sequence model planned on small dataset (max_rows={max_rows} < 150); severe overfitting risk.",
                "Switch primary model to ARIMA/ETS/Ridge/GM(1,1)/LightGBM with rolling CV, or document physics-informed regularization.",
            )
        if _SEM_METHODS_RE.search(combined) and max_rows < 80:
            _flag(
                "data_coverage",
                "high",
                "small_sample_sem",
                f"Structural Equation Modeling (SEM) planned with max_rows={max_rows} < 80; covariance fit indices will be unstable.",
                "Use Bootstrap mediation/moderation or Ridge/PLS regression instead of full latent-variable SEM.",
            )
        if _ARIMA_RE.search(combined) and max_rows < 18:
            _flag(
                "data_coverage",
                "medium",
                "short_series_arima",
                f"Classical ARIMA/VAR/GARCH planned with max_rows={max_rows} < 18.",
                "Consider Grey GM(1,1), Holt-Winters ETS, or regularized trend baseline.",
            )

    # 2. Compute scale & combinatorial explosion
    scale = _extract_declared_scale(combined)
    if scale >= 10000 and _EXACT_INT_RE.search(combined) and not _DECOMP_HEUR_RE.search(combined):
        _flag(
            "compute_scale",
            "high",
            "combinatorial_scale_no_fallback",
            f"Exact integer optimization declared with ~{scale:,} variables/nodes but no decomposition or heuristic fallback.",
            "Add Benders/Column Generation, LP relaxation bound, or NSGA-II/ALNS/Simulated Annealing fallback with time-limit guard.",
        )

    # 3. Assumption testability
    if modeling_txt and not _DIAG_TEST_RE.search(combined):
        _flag(
            "assumption_testability",
            "medium",
            "missing_falsifiable_diagnostics",
            "No explicit statistical or feasibility diagnostic checks (ADF/VIF/CR/Shapiro/residual/CV/feasibility) found in modeling docs.",
            "Specify concrete falsifiable diagnostic checks per subproblem before implementing solvers.",
        )

    # 4. Output degeneracy (multi-objective scale mixing)
    if _MULTI_OBJ_RE.search(combined) and not _NORM_OR_PARETO_RE.search(combined):
        _flag(
            "output_degeneracy",
            "high",
            "unnormalized_multi_objective",
            "Multi-objective optimization declared without mentioning normalization, Pareto frontier, or epsilon-constraint trade-off.",
            "Use epsilon-constraint / NSGA-II Pareto frontier + utopia knee extraction, or normalize objectives to dimensionless ratios.",
        )

    # 5. Perturbation sensitivity & L4 assumed parameter sweep
    if modeling_txt and not _SENS_RE.search(combined):
        _flag(
            "perturbation_sensitivity",
            "medium",
            "missing_sensitivity_plan",
            "No sensitivity or robustness analysis (OAT tornado / Sobol / Monte Carlo / Bootstrap) declared in MODELING_REPORT.md.",
            "Add +/-10%~20% OAT tornado or Monte Carlo parameter robustness plan using `_utils/algorithms/sensitivity_kit.py`.",
        )
    l4_unplanned = [
        p.get("name") or p.get("symbol")
        for p in (param_sources.get("parameters") or [])
        if isinstance(p, dict) and str(p.get("level", "")).upper().startswith("L4") and not p.get("sensitivity_range")
    ]
    if l4_unplanned:
        _flag(
            "perturbation_sensitivity",
            "high",
            "l4_params_without_range",
            f"L4 assumed parameters lack declared sensitivity_range in PARAMETER_SOURCES.json: {', '.join(str(x) for x in l4_unplanned[:6])}.",
            "Add explicit `sensitivity_range: [lo, hi]` for every L4 estimated parameter.",
        )

    # 6. Baseline -> Improved model ladder
    if modeling_txt and not exempt_baseline and not _BASELINE_RE.search(combined):
        _flag(
            "baseline_improvement_ladder",
            "medium",
            "missing_baseline_improvement_plan",
            "Modeling report does not explicitly plan a Baseline -> Improved model progression / comparison.",
            "Define a transparent Baseline model and a diagnosis-driven Improved model per core subproblem (or mark `[EXEMPT_BASELINE]` for pure theory).",
        )

    # Optional DAG sanity check if SUBPROBLEM_DAG.json exists
    if dag:
        nodes = {str(n.get("id")) for n in (dag.get("subproblems") or []) if isinstance(n, dict) and n.get("id")}
        for n in dag.get("subproblems") or []:
            if not isinstance(n, dict):
                continue
            nid = str(n.get("id") or "")
            for dep in n.get("depends_on") or []:
                if str(dep) not in nodes:
                    _flag(
                        "data_coverage",
                        "medium",
                        "dag_unknown_dependency",
                        f"SUBPROBLEM_DAG.json: subproblem '{nid}' depends on unknown id '{dep}'.",
                        "Fix `depends_on` references in SUBPROBLEM_DAG.json.",
                    )

    high_n = sum(1 for r in risks if r["severity"] == "high")
    med_n = sum(1 for r in risks if r["severity"] == "medium")
    dim_status = {}
    for d in ("data_coverage", "compute_scale", "assumption_testability", "output_degeneracy", "perturbation_sensitivity", "baseline_improvement_ladder"):
        d_risks = [r for r in risks if r["dimension"] == d]
        dim_status[d] = "high" if any(r["severity"] == "high" for r in d_risks) else ("medium" if d_risks else "ok")

    payload = {
        "ok": high_n == 0,
        "status": "fail" if high_n > 0 else ("warn" if med_n > 0 else "pass"),
        "returncode": 1 if high_n > 0 else 0,
        "workspace": str(ws),
        "max_data_rows": max_rows,
        "declared_scale": scale,
        "high_risk_count": high_n,
        "medium_risk_count": med_n,
        "dimensions": dim_status,
        "risks": risks,
        "updated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }
    if write_report:
        (ws / "MODEL_RISK_PROBE.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return payload


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="6-Dimension Modeling Risk Probe (pre-coding & modeling gate).")
    ap.add_argument("workspace", nargs="?", default=".")
    ap.add_argument("--no-write", action="store_true")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)

    res = probe_workspace_risks(Path(args.workspace), write_report=not args.no_write)
    if args.json:
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return int(res["returncode"])
    if res["returncode"] == 2:
        print(f"[SKIP] {res.get('reason', '')}")
        return 2
    print(f"Model Risk Probe: {res['status'].upper()} (high={res['high_risk_count']}, medium={res['medium_risk_count']})")
    for r in res["risks"]:
        print(f"  [{r['severity'].upper():6s}] ({r['dimension']}/{r['code']}) {r['message']}")
        print(f"           Mitigation: {r['mitigation']}")
    return int(res["returncode"])


if __name__ == "__main__":
    raise SystemExit(main())

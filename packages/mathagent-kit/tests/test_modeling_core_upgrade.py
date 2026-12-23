"""Comprehensive tests for Phase M1-M4 Core Mathematical Modeling Business Capability Upgrade:

- M1: HMML-Lite 96-Method KB + Smart Router + 32 Verified Pure-Python Algorithms (all 7 modules)
- M2: 6-Dimension Model Risk Probe + Human Gate Decisions (`DECISION_LOG.md`) via CLI & MCP
- M3: Versioned Experiment Ledger + Baseline-vs-Improved Arena Gate (regular FAIL vs fast WARN vs [EXEMPT_BASELINE])
      + SymPy Dimensional Homogeneity & Algebraic Conservation Sanity Checker
- M4: Paper Claim Traceability (`CLAIM_TRACE.md`) + L1-L4 Parameter Sources Audit + ModelingBench-Mini
      + 100-Point 6-Dimension ModelingJudge + CLI & 5 New High-Cohesion MCP Tools
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

TESTS_DIR = Path(__file__).resolve().parent
KIT_ROOT = TESTS_DIR.parent
for _p in (
    str(KIT_ROOT / "src"),
    str(KIT_ROOT / "vendor"),
    str(KIT_ROOT / "vendor" / "shared-scripts"),
    str(TESTS_DIR),
):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import algorithms as alg  # noqa: E402
import baseline_arena_check  # noqa: E402
import claim_trace_check  # noqa: E402
import math_sanity_check  # noqa: E402
import model_risk_probe  # noqa: E402
from kit_test_support import init_confirmed_workspace, rpc_call as _rpc  # noqa: E402
from mathagent_kit import (  # noqa: E402
    cli,
    decisions,
    eval_judge,
    experiments,
    gates,
    modeling_kb,
    runtime,
)


def _make_png(dest: Path) -> None:
    from PIL import Image, ImageDraw
    dest.parent.mkdir(parents=True, exist_ok=True)
    im = Image.new("RGB", (640, 400), (255, 255, 255))
    draw = ImageDraw.Draw(im)
    draw.rectangle([30, 30, 610, 370], outline=(30, 90, 160), width=4)
    im.save(dest)


# ---------------------------------------------------------------------------
# Phase M1: HMML-Lite 96-Method KB, Smart Router, Workspace Sync & Doctor
# ---------------------------------------------------------------------------


def test_m1_hmml_lite_96_methods_and_smart_router(tmp_path: Path):
    t0 = time.perf_counter()
    res = modeling_kb.search_modeling_methods("多目标 路径优化 碳排放", limit=10)
    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    assert res["ok"] is True
    assert res["total_library"] == 96
    assert len(res["domains"]) == 8
    assert res["returned"] >= 3
    assert elapsed_ms < 250.0  # fast offline retrieval

    # Exact method lookup
    card = modeling_kb.get_modeling_method("opt_milp")
    assert card["ok"] is True
    m = card["method"]
    for req_key in ("id", "name", "en", "domain", "mathematical_form", "baseline_pair", "recommended_triplet_recipe"):
        assert m.get(req_key)

    # Smart recommendation with small-sample & high-missingness pre-risk detection
    rec = modeling_kb.recommend_modeling_methods(
        "时序预测 深度学习 LSTM 负荷",
        data_profile={"n_rows": 18, "files": [{"rows": 18, "missing_rate": 0.22}]},
        limit=3,
    )
    assert rec["ok"] is True
    assert rec["baseline_method"]["id"]
    assert rec["fallback_method"]["id"]
    assert len(rec["primary_candidates"]) == 3
    assert rec["matched_algorithms"]
    assert any(rf["severity"] == "high" for rf in rec["pre_risk_flags"])
    assert any(rf["method_id"] == "data_quality" for rf in rec["pre_risk_flags"])

    # List 32 pure-Python algorithms
    alg_list = modeling_kb.list_reusable_algorithms()
    assert alg_list["ok"] is True
    assert alg_list["count"] == 32

    # Workspace initialization copies _utils/algorithms/ and doctor reports sympy + assets
    ws = tmp_path / "sync_ws"
    init_res = init_confirmed_workspace(ws, preset="cumcm", title="算法库同步测试", copy_utils=True)
    assert init_res["ok"] is True
    assert (ws / "_utils" / "algorithms" / "__init__.py").is_file()
    assert (ws / "_utils" / "algorithms" / "eval_weights.py").is_file()
    assert "mma model recommend" in (ws / "AGENTS.md").read_text(encoding="utf-8")

    doc = runtime.doctor_report()
    assert doc["active_packages"].get("sympy") is True
    assert doc["assets"]["model_library"]["exists"] is True
    assert doc["assets"]["algorithms"]["exists"] is True


# ---------------------------------------------------------------------------
# Phase M1: Numerical Accuracy Tests Across All 7 Vendor Algorithm Modules
# ---------------------------------------------------------------------------


def test_m1_algorithms_eval_weights():
    X = np.array([
        [90.0, 20.0, 85.0],
        [75.0, 35.0, 70.0],
        [60.0, 50.0, 65.0],
        [95.0, 15.0, 92.0],
    ])
    dirs = ["benefit", "cost", "benefit"]

    norm = alg.normalize_matrix(X, dirs, method="minmax")
    assert norm.shape == X.shape
    assert np.min(norm) >= -1e-9 and np.max(norm) <= 1.0 + 1e-9

    ew = alg.entropy_weights(X, dirs)
    cw = alg.critic_weights(X, dirs)
    assert abs(sum(ew["weights"]) - 1.0) < 1e-6
    assert abs(sum(cw["weights"]) - 1.0) < 1e-6

    # AHP consistent matrix passes CR < 0.10
    A_ok = [[1, 3, 5], [1 / 3, 1, 2], [1 / 5, 1 / 2, 1]]
    ahp_ok = alg.ahp_weights(A_ok)
    assert ahp_ok["consistent"] is True
    assert ahp_ok["CR"] < 0.10
    assert abs(sum(ahp_ok["weights"]) - 1.0) < 1e-6

    # AHP inconsistent matrix fails CR >= 0.10
    A_bad = [[1, 9, 1 / 9], [1 / 9, 1, 9], [9, 1 / 9, 1]]
    ahp_bad = alg.ahp_weights(A_bad)
    assert ahp_bad["consistent"] is False
    assert ahp_bad["CR"] >= 0.10

    gc = alg.game_combine_weights([ahp_ok["weights"], ew["weights"], cw["weights"]])
    assert abs(sum(gc["weights"]) - 1.0) < 1e-6

    top = alg.topsis_score(X, gc["weights"], dirs)
    rsr = alg.rsr_rank(X, gc["weights"], dirs)
    gra = alg.gra_score(X, gc["weights"], dirs)
    assert top["ranks"][3] == 1  # Row 3 dominates every criterion
    assert gra["ranks"][3] == 1
    cons = alg.cross_method_rank_consistency(top["ranks"], rsr["ranks"])
    assert cons["spearman_rho"] > 0.8

    # DEA-CCR exact efficiency: DMU 0 & 1 are frontier (1.0), DMU 2 uses 2x inputs for same output (0.5)
    dea = alg.dea_ccr_efficiency([[1.0, 2.0], [2.0, 1.0], [2.0, 4.0]], [[1.0], [1.0], [1.0]])
    assert abs(dea["efficiency"][0] - 1.0) < 1e-5
    assert abs(dea["efficiency"][1] - 1.0) < 1e-5
    assert abs(dea["efficiency"][2] - 0.5) < 1e-5


def test_m1_algorithms_optimization_and_multiobj():
    pts = np.array([[1.0, 5.0], [2.0, 3.0], [4.0, 1.0], [3.0, 4.0], [5.0, 5.0]])
    pf_idx = alg.pareto_front_indices(pts)
    assert set(pf_idx) == {0, 1, 2}

    knee = alg.extract_knee_point(pts[pf_idx])
    assert knee["knee_index"] == 1  # [2, 3] is the balanced compromise knee

    # Bi-objective epsilon-constraint sweep on f1 = x, f2 = (1 - x)^2
    def _solve_eps(eps2: float) -> dict:
        x = max(0.0, 1.0 - float(np.sqrt(max(eps2, 0.0))))
        return {"f1": x, "f2": (1.0 - x) ** 2, "x": x}

    ec = alg.epsilon_constraint_2d(_solve_eps, 0.0, 1.0, n_points=9)
    assert len(ec["pareto_solutions"]) >= 5

    # Exact 0-1 knapsack: values [60, 100, 120], weights [10, 20, 30], cap=50 -> best = 220 (items 1+2)
    milp = alg.solve_milp_knapsack_or_assign([60, 100, 120], [[10, 20, 30]], [50], binary=True, sense="max")
    assert milp["feasible"] is True
    assert milp["max_violation"] <= 1e-8
    assert abs(milp["objective"] - 220.0) < 1e-5

    # Seeded deterministic NSGA-II
    def _zdt_mini(x: np.ndarray) -> np.ndarray:
        return np.array([x[0], (1.0 - x[0]) ** 2 + x[1] ** 2])

    ns1 = alg.nsga2_lite(_zdt_mini, [(0.0, 1.0), (0.0, 1.0)], pop_size=24, generations=18, seed=7)
    ns2 = alg.nsga2_lite(_zdt_mini, [(0.0, 1.0), (0.0, 1.0)], pop_size=24, generations=18, seed=7)
    assert ns1["pareto_count"] >= 5
    assert ns1["pareto_f"] == ns2["pareto_f"]


def test_m1_algorithms_forecast_ode_causal_sensitivity_spatial():
    # Forecast suite: GM(1,1), rolling CV, conformal intervals, residual diagnostics
    seq = [100.0 * (1.12 ** k) for k in range(8)]
    gm = alg.gm11_forecast(seq, steps=2)
    assert gm["posterior_error_C"] < 0.35
    assert gm["small_error_prob_P"] > 0.95
    assert len(gm["forecast"]) == 2 and gm["forecast"][0] > seq[-1]

    y = np.linspace(10.0, 40.0, 30)
    cv = alg.rolling_cv_evaluate(y, lambda tr, h: [float(tr[-1] + (tr[-1] - tr[-2]))] * h, horizon=1, initial_train=15, step=1)
    assert cv["folds"] >= 10
    assert cv["rmse"] < 1e-4

    rng = np.random.default_rng(123)
    cal_true = rng.normal(0.0, 1.0, 80)
    cal_pred = np.zeros(80)
    test_true = rng.normal(0.0, 1.0, 60)
    test_pred = np.zeros(60)
    conf = alg.conformal_prediction_interval(cal_true, cal_pred, test_pred, alpha=0.10, test_true=test_true)
    assert conf["half_width"] > 0 and conf["empirical_coverage"] >= 0.75

    rdiag = alg.residual_diagnostics(rng.normal(0.0, 0.5, 40))
    assert 1.0 < rdiag["durbin_watson"] < 3.0

    # ODE suite: SEIR conservation, calibration, MC bands
    dy = alg.seir_model(0.0, [0.9, 0.05, 0.04, 0.01], beta=0.4, sigma=0.2, gamma=0.1, N=1.0)
    assert abs(sum(dy)) < 1e-12

    t_obs = np.linspace(0.0, 5.0, 16)
    y_true = np.exp(-0.35 * t_obs)[:, None]
    fit = alg.fit_ode_parameters(
        lambda t, yv, th: [-th[0] * yv[0]],
        t_obs,
        y_true,
        [1.0],
        [0.1],
        bounds=([0.01], [2.0]),
    )
    assert fit["ok"] is True
    assert abs(fit["theta"][0] - 0.35) < 1e-3
    mc = alg.mc_ode_uncertainty(
        lambda t, yv, th: [-th[0] * yv[0]],
        t_obs,
        [1.0],
        fit["theta"],
        [0.03],
        n_samples=30,
        seed=42,
    )
    assert all(lo <= md <= hi for lo, md, hi in zip(mc["q05"], mc["q50"], mc["q95"]))

    # Causal suite: synthetic panel with exact ATT = +3.5
    rows = []
    rng_c = np.random.default_rng(99)
    for u in range(20):
        treated = 1 if u < 10 else 0
        u_fe = rng_c.normal(0.0, 1.0)
        for t in range(1, 9):
            post = 1 if t >= 5 else 0
            y_val = 10.0 + u_fe + 0.5 * t + (3.5 if (treated and post) else 0.0) + rng_c.normal(0.0, 0.25)
            rows.append({"unit": u, "time": t, "treat": treated, "post": post, "y": y_val})
    df_did = pd.DataFrame(rows)
    did = alg.did_twfe(df_did, y_col="y", unit_col="unit", time_col="time", treat_col="treat", post_col="post")
    assert abs(did["att"] - 3.5) < 0.35 and did["p_value"] < 0.001

    ev = alg.parallel_trend_event_study(df_did, y_col="y", unit_col="unit", time_col="time", treat_col="treat", event_time=5, window=(-3, 3))
    assert ev["parallel_trend_pass"] is True

    plac = alg.placebo_permutation_test(df_did, y_col="y", unit_col="unit", time_col="time", treat_col="treat", post_col="post", n_iter=60, seed=42)
    assert plac["empirical_p_value"] < 0.05

    # PSM nearest neighbor reduces covariate SMD
    n_psm = 160
    x1 = rng_c.normal(0, 1, n_psm)
    x2 = rng_c.normal(0, 1, n_psm)
    prob = 1.0 / (1.0 + np.exp(-(0.9 * x1 - 0.6 * x2)))
    tr_vec = (rng_c.uniform(0, 1, n_psm) < prob).astype(int)
    df_psm = pd.DataFrame({"treat": tr_vec, "x1": x1, "x2": x2})
    psm = alg.psm_nearest_neighbor(df_psm, treat_col="treat", covariates=["x1", "x2"], caliper=0.15)
    assert psm["matched_pair_count"] >= 20
    assert max(psm["smd_after"].values()) < max(psm["smd_before"].values())

    # Sensitivity suite: OAT tornado, Sobol Saltelli, Monte Carlo robustness
    oat = alg.oat_tornado_analysis(lambda p: 10.0 * p["a"] + 2.0 * p["b"], {"a": 1.0, "b": 1.0}, rel_delta=0.2)
    assert oat["ranked_parameters"][0]["parameter"] == "a"

    sobol = alg.sobol_saltelli_indices(
        lambda Xm: 5.0 * Xm[:, 0] + 1.0 * Xm[:, 1],
        ["x1", "x2"],
        [(0.0, 1.0), (0.0, 1.0)],
        n_base=64,
        seed=42,
    )
    s1_map = {r["parameter"]: r["S1"] for r in sobol["indices"]}
    assert s1_map["x1"] > s1_map["x2"]

    mcr = alg.monte_carlo_robustness(
        lambda p: (p["c"] * 10.0, p["c"] <= 1.25),
        {"c": (1.0, 0.1)},
        n_samples=200,
        seed=42,
    )
    assert 0.85 <= mcr["feasibility_rate"] <= 1.0 and mcr["cvar_upper"] >= mcr["var_upper"]

    # Graph & spatial suite: Moran's I, centrality, IDW LOOCV
    vals = [10, 10, 10, 10, 1, 1, 1, 1]
    W = np.zeros((8, 8))
    for i in range(4):
        for j in range(4):
            if i != j:
                W[i, j] = 1.0
    for i in range(4, 8):
        for j in range(4, 8):
            if i != j:
                W[i, j] = 1.0
    mi = alg.morans_i(vals, W, permutations=199, seed=42)
    assert mi["morans_i"] > 0.5 and mi["p_value"] < 0.05

    net = alg.network_centrality_summary([("A", "B", 1), ("B", "C", 1), ("C", "D", 1), ("C", "E", 1)])
    top_bet = max(net["top_nodes"], key=lambda r: r["betweenness"])
    assert top_bet["node"] == "C"

    coords = np.array([[x, y] for x in (0.0, 0.5, 1.0) for y in (0.0, 0.5, 1.0)])
    z = coords[:, 0] + coords[:, 1]
    idw = alg.idw_interpolate(coords, z, [[0.5, 0.5], [0.25, 0.75]])
    assert abs(idw["predictions"][0] - 1.0) < 1e-6
    assert abs(idw["predictions"][1] - 1.0) < 0.25
    assert idw["loocv_rmse"] < 0.55


# ---------------------------------------------------------------------------
# Phase M2: 6-Dim Model Risk Probe + Human Gate Decisions (CLI & MCP)
# ---------------------------------------------------------------------------


def test_m2_risk_probe_and_human_gate_decisions(tmp_path: Path, capsys):
    ws = tmp_path / "m2_ws"
    init_confirmed_workspace(ws, preset="cumcm", copy_utils=False)

    # Risky plan: tiny dataset (n=30) + LSTM, 50,000-var MILP without fallback, unnormalized multi-obj, L4 w/o range, bad DAG
    (ws / "DATA_PROFILE.json").write_text(json.dumps({"n_rows": 30}), encoding="utf-8")
    (ws / "SUBPROBLEM_DAG.json").write_text(
        json.dumps({"subproblems": [{"id": "q1", "depends_on": ["q99"]}]}),
        encoding="utf-8",
    )
    (ws / "PARAMETER_SOURCES.json").write_text(
        json.dumps({"parameters": [{"name": "alpha", "level": "L4", "value": 0.3}]}),
        encoding="utf-8",
    )
    (ws / "MODELING_REPORT.md").write_text(
        "# 建模报告\n## 问题 1\n采用 LSTM 深度神经网络预测，并建立 50000 决策变量的 MILP 多目标加权求和模型。\n",
        encoding="utf-8",
    )
    bad_probe = model_risk_probe.probe_workspace_risks(ws, write_report=True)
    assert bad_probe["returncode"] == 1
    assert bad_probe["high_risk_count"] >= 2
    codes = {r["code"] for r in bad_probe["risks"]}
    assert "small_sample_deep_learning" in codes
    assert "combinatorial_scale_no_fallback" in codes
    assert "l4_params_without_range" in codes
    assert "dag_unknown_dependency" in codes
    assert (ws / "MODEL_RISK_PROBE.json").is_file()

    # Clean well-mitigated plan passes
    (ws / "SUBPROBLEM_DAG.json").write_text(
        json.dumps({"subproblems": [{"id": "q1", "depends_on": []}]}),
        encoding="utf-8",
    )
    (ws / "PARAMETER_SOURCES.json").write_text(
        json.dumps({"parameters": [{"name": "alpha", "level": "L4", "value": 0.3, "sensitivity_range": [0.2, 0.4]}]}),
        encoding="utf-8",
    )
    (ws / "MODELING_REPORT.md").write_text(
        "# 建模报告\n## 问题 1\n采用无量纲化归一化多目标优化，包含 Baseline 基线与 Improved 改进模型对比，并通过灵敏度分析与残差检验验证假设。\n",
        encoding="utf-8",
    )
    ok_probe = model_risk_probe.probe_workspace_risks(ws, write_report=True)
    assert ok_probe["returncode"] == 0 and ok_probe["high_risk_count"] == 0

    # Human Gate Decisions via CLI & MCP (no HTTP dashboard server)
    p_res = decisions.propose_decision(
        ws,
        "q1_model",
        stage="modeling",
        title="问题 1 主模型选型",
        question="选择精确 MILP 还是 NSGA-II 近似求解？",
        options=[
            {"id": "opt_milp", "label": "ε-约束 + HiGHS MILP", "pros": "精确最优", "cons": "大规模较慢", "risk_level": "low"},
            {"id": "opt_nsga", "label": "NSGA-II 启发式", "pros": "扩展性好", "cons": "近似解", "risk_level": "medium"},
        ],
        recommended="opt_milp",
    )
    assert p_res["ok"] is True
    assert (ws / "DECISION_LOG.md").is_file()
    assert decisions.list_decisions(ws)["pending_count"] == 1

    # List pending decision via MCP and CLI
    r_list = _rpc("tools/call", {"name": "record_modeling_decision", "arguments": {"workspace": str(ws), "action": "list"}})
    assert r_list["isError"] is False
    d_before = json.loads(r_list["content"][0]["text"])
    assert d_before["pending_count"] == 1

    assert cli.main(["decide", "list", "--workspace", str(ws), "--json"]) == 0
    cli_before = json.loads(capsys.readouterr().out)
    assert cli_before["pending_count"] == 1

    # Finalize via MCP record_modeling_decision
    r_choose = _rpc(
        "tools/call",
        {
            "name": "record_modeling_decision",
            "arguments": {
                "workspace": str(ws),
                "action": "choose",
                "decision_id": "q1_model",
                "chosen_option": "opt_milp",
                "rationale": "小规模可精确求解",
            },
        },
    )
    assert r_choose["isError"] is False
    sel = json.loads(r_choose["content"][0]["text"])
    assert sel["ok"] is True
    assert sel["decision"]["status"] == "decided"
    assert sel["decision"]["chosen"] == "opt_milp"

    # Also round-trip propose + choose via CLI
    cli_opts = json.dumps([
        {"id": "opt_exact", "label": "精确约束求解", "pros": "无松弛误差", "cons": "耗时稍长", "risk_level": "low"},
        {"id": "opt_heur", "label": "启发式搜索", "pros": "速度快", "cons": "局部最优风险", "risk_level": "medium"},
    ])
    assert cli.main([
        "decide", "propose", "q2_solver",
        "--title", "问题 2 求解器选择",
        "--question", "采用精确求解还是启发式？",
        "--options-json", cli_opts,
        "--recommended", "opt_exact",
        "--workspace", str(ws),
        "--json",
    ]) == 0
    assert json.loads(capsys.readouterr().out)["ok"] is True

    assert cli.main([
        "decide", "choose", "q2_solver", "opt_exact",
        "--rationale", "满足约束精度要求",
        "--workspace", str(ws),
        "--json",
    ]) == 0
    cli_sel = json.loads(capsys.readouterr().out)
    assert cli_sel["ok"] is True and cli_sel["decision"]["chosen"] == "opt_exact"

    log_md = (ws / "DECISION_LOG.md").read_text(encoding="utf-8")
    assert "opt_milp" in log_md and "小规模可精确求解" in log_md
    assert "opt_exact" in log_md and "满足约束精度要求" in log_md


# ---------------------------------------------------------------------------
# Phase M3: Experiment Ledger, Baseline Arena Gate & SymPy Math Sanity
# ---------------------------------------------------------------------------


def test_m3_experiment_ledger_arena_gate_and_sympy_sanity(tmp_path: Path):
    ws = tmp_path / "m3_reg"
    # Exercise the original rc2 comparison contract independently of adaptive registration.
    init_confirmed_workspace(ws, preset="cumcm", fast_mode=False, copy_utils=False,
        extra_intake={"baseline_strategy":"strict_arena","validation_plan":"cv_and_diagnostics"})
    (ws / "MODELING_REPORT.md").write_text(
        "# 建模报告\n## 问题 1\n基线模型与改进模型对比。\n\n## 问题 2\n[EXEMPT_BASELINE] 纯理论推导子问题。\n",
        encoding="utf-8",
    )
    (ws / "code" / "problem1.py").write_text("print('ok')\n", encoding="utf-8")

    # Log ONLY baseline for q1 -> regular mode code gate must HARD FAIL on baseline_arena_check
    r1 = experiments.log_experiment(
        ws, "q1", "baseline", "opt_lp", {"total_cost": 1200.0, "runtime_s": 0.2}, code_file="code/problem1.py"
    )
    assert r1["ok"] is True
    cg_fail = gates.run_gate("code", ws)
    arena_chk = next(c for c in cg_fail["checks"] if c["name"] == "baseline_arena_check")
    assert arena_chk["status"] == "fail"
    assert cg_fail["passed"] is False

    # Under fast_mode=True, missing improved run downgrades to WARN (advisory)
    ws_fast = tmp_path / "m3_fast"
    # Exercise the original rc2 comparison contract independently of adaptive registration.
    init_confirmed_workspace(ws_fast, preset="cumcm", fast_mode=True, copy_utils=False,
        extra_intake={"baseline_strategy":"strict_arena","validation_plan":"cv_and_diagnostics"})
    (ws_fast / "MODELING_REPORT.md").write_text("# 建模报告\n## 问题 1\n基线。\n", encoding="utf-8")
    experiments.log_experiment(ws_fast, "q1", "baseline", "opt_lp", {"total_cost": 1200.0})
    cg_fast = gates.run_gate("code", ws_fast)
    arena_fast = next(c for c in cg_fast["checks"] if c["name"] == "baseline_arena_check")
    assert arena_fast["status"] == "warn"
    assert cg_fast["passed"] is True

    # Log improved run, compare, promote -> regular mode baseline_arena_check PASSES (and q2 exempt!)
    r2 = experiments.log_experiment(
        ws, "q1", "improved", "opt_milp", {"total_cost": 960.0, "runtime_s": 1.1}, code_file="code/problem1.py"
    )
    assert r2["ok"] is True
    cmp_res = experiments.compare_subproblem(ws, "q1", primary_metric="total_cost", lower_is_better=True)
    assert cmp_res["ok"] is True
    assert cmp_res["recommended_winner"] == r2["entry"]["run_id"]
    imp_row = next(c for c in cmp_res["comparisons"] if c["run_id"] == r2["entry"]["run_id"])
    assert abs(imp_row["deltas_vs_baseline"]["total_cost"]["delta_pct"] - (-20.0)) < 1e-3
    assert Path(cmp_res["arena_json"]).is_file()

    promo = experiments.promote_experiment(ws, r2["entry"]["run_id"])
    assert promo["ok"] is True
    arena_ok = baseline_arena_check.evaluate_baseline_arena(ws)
    assert arena_ok["returncode"] == 0
    assert arena_ok["subproblems"]["q2"]["exempt"] is True

    # SymPy Math Sanity Check: catch dimensional mismatch (万元 + 元, km + km/h) & conservation violation
    (ws / "figures" / "all_results.json").write_text(
        json.dumps({"weights": [0.4, 0.4, 0.4], "inflow": 100.0, "outflow": 80.0}),
        encoding="utf-8",
    )
    (ws / "MATH_SANITY_SPEC.json").write_text(
        json.dumps({
            "units": {"cost_wan": "万元", "cost_yuan": "元", "dist": "km", "vel": "km/h"},
            "equations": ["cost_wan + cost_yuan", "dist + vel"],
            "invariants": [
                {"name": "weights_simplex", "kind": "sum_to", "key": "weights", "target": 1.0, "tol": 1e-4},
                {"name": "mass_balance", "kind": "conservation", "lhs_keys": ["inflow"], "rhs_keys": ["outflow"], "tol": 1e-3},
            ],
        }),
        encoding="utf-8",
    )
    bad_sanity = math_sanity_check.run_math_sanity(ws)
    assert bad_sanity["returncode"] == 1
    assert len(bad_sanity["dimensional_errors"]) == 2
    assert len(bad_sanity["invariant_violations"]) == 2

    # Fix units & invariants -> SymPy sanity check PASSES
    (ws / "figures" / "all_results.json").write_text(
        json.dumps({"weights": [0.5, 0.3, 0.2], "inflow": 100.0, "outflow": 100.0}),
        encoding="utf-8",
    )
    (ws / "MATH_SANITY_SPEC.json").write_text(
        json.dumps({
            "units": {"dist": "km", "vel": "km/h", "t": "h", "total_cost": "元", "unit_cost": "元", "qty": "dimensionless"},
            "equations": ["dist = vel * t", "total_cost = unit_cost * qty"],
            "invariants": [
                {"name": "weights_simplex", "kind": "sum_to", "key": "weights", "target": 1.0, "tol": 1e-4},
                {"name": "mass_balance", "kind": "conservation", "lhs_keys": ["inflow"], "rhs_keys": ["outflow"], "tol": 1e-3},
            ],
        }),
        encoding="utf-8",
    )
    ok_sanity = math_sanity_check.run_math_sanity(ws)
    assert ok_sanity["returncode"] == 0, ok_sanity


# ---------------------------------------------------------------------------
# Phase M4: Claim Traceability, L1-L4 Parameter Audit, ModelingJudge, CLI & MCP
# ---------------------------------------------------------------------------


def test_m4_claim_trace_judge_cli_and_5_new_mcp_tools(tmp_path: Path):
    ws = tmp_path / "m4_gold"
    # Exercise the original rc2 comparison contract independently of adaptive registration.
    init_confirmed_workspace(ws, preset="cumcm-docx", title="黄金全链验收", fast_mode=False, copy_utils=False,
        extra_intake={"baseline_strategy":"strict_arena","validation_plan":"cv_and_diagnostics"})

    (ws / "PROBLEM_ANALYSIS.md").write_text(
        "# 赛题分析\n<!-- BEGIN FIGURE_MANIFEST -->\n**数据图**\n"
        "- fig_q1_result — [RESULT] 优化结果图\n"
        "- fig_q1_compare — [COMPARE] 基线对比图\n"
        "- fig_q1_validate — [VALIDATE] 灵敏度验证图\n"
        "<!-- END FIGURE_MANIFEST -->\n",
        encoding="utf-8",
    )
    (ws / "SUBPROBLEM_DAG.json").write_text(json.dumps({"subproblems": [{"id": "q1", "depends_on": []}]}), encoding="utf-8")
    (ws / "MODELING_REPORT.md").write_text(
        "# 建模报告\n## 问题 1\n采用归一化多目标优化，对比 Baseline 基线与 Improved 改进模型，并做残差检验与灵敏度分析。\n",
        encoding="utf-8",
    )
    decisions.record_decision(ws, "q1_route", "opt_milp", rationale="精确求解", actor="user")
    (ws / "MATH_SANITY_SPEC.json").write_text(
        json.dumps({"units": {"d": "km", "v": "km/h", "t": "h"}, "equations": ["d = v * t"], "invariants": []}),
        encoding="utf-8",
    )
    for fn in ("fig_q1_result.png", "fig_q1_compare.png", "fig_q1_validate.png"):
        _make_png(ws / "figures" / fn)

    # Log baseline, improved, final, sensitivity
    experiments.log_experiment(ws, "q1", "baseline", "opt_lp", {"total_cost": 1200.0}, run_id="q1_base_001")
    experiments.log_experiment(ws, "q1", "improved", "opt_milp", {"total_cost": 960.0, "savings_pct": 20.0}, run_id="q1_imp_002")
    experiments.log_experiment(ws, "q1", "sensitivity", "unc_oat", {"max_swing_pct": 4.2}, run_id="q1_sens_003")
    experiments.promote_experiment(ws, "q1_imp_002")

    (ws / "paper" / "main.md").write_text(
        "# 基于多目标优化的调度模型\n\n## 摘要\n\n改进模型总成本降至 960.0 元，较基线（1200.0 元）降低 20.0%。\n\n"
        "**关键词**：多目标优化, 基线对比, 灵敏度分析\n\n## 一、结果分析\n\n"
        + ("模型建立与算例分析说明。" * 15)
        + "\n\n核心结果：改进模型总成本 960.0 元，基线 1200.0 元，降幅 20.0%。\n\n"
        "![图 1](figures/fig_q1_result.png)\n![图 2](figures/fig_q1_compare.png)\n![图 3](figures/fig_q1_validate.png)\n",
        encoding="utf-8",
    )

    # 1. Tampered claim + missing L2 citation + untested L4 -> HARD FAIL in regular writing gate
    (ws / "CLAIM_TRACE.md").write_text(
        "| claim_id | section | claimed_value | run_id | result_key | note |\n"
        "|---|---|---|---|---|---|\n"
        "| C1 | 摘要 | 888.0 | q1_imp_002 | total_cost | 故意篡改数值 |\n"
        "| C2 | 正文 | 20.0% | nonexistent_run | savings_pct | 假 run_id |\n",
        encoding="utf-8",
    )
    (ws / "PARAMETER_SOURCES.json").write_text(
        json.dumps({
            "parameters": [
                {"name": "carbon_factor", "level": "L2", "value": 0.58},
                {"name": "alpha", "level": "L4", "value": 0.3, "sensitivity_range": [0.2, 0.4], "sensitivity_tested": False},
            ]
        }),
        encoding="utf-8",
    )
    bad_claim = claim_trace_check.verify_workspace_claims(ws)
    assert bad_claim["returncode"] == 1
    err_codes = {e["code"] for e in bad_claim["errors"]}
    p_codes = {e["code"] for e in bad_claim["parameter_errors"]}
    assert "value_mismatch" in err_codes
    assert "missing_in_manuscript" in err_codes
    assert "unknown_run_id" in err_codes
    assert "l2_missing_citation" in p_codes
    assert "l4_untested_sensitivity" in p_codes

    wg_bad = gates.run_gate("writing", ws)
    ct_chk = next(c for c in wg_bad["checks"] if c["name"] == "claim_trace_check")
    assert ct_chk["status"] == "fail"
    assert wg_bad["passed"] is False

    # Under fast_mode=True, claim_trace_check downgrades to WARN
    spec_p = ws / ".mh" / "writing_spec.json"
    sp = json.loads(spec_p.read_text(encoding="utf-8"))
    sp["fast_mode"] = True
    spec_p.write_text(json.dumps(sp, ensure_ascii=False, indent=2), encoding="utf-8")
    wg_fast = gates.run_gate("writing", ws)
    ct_fast = next(c for c in wg_fast["checks"] if c["name"] == "claim_trace_check")
    assert ct_fast["status"] == "warn"
    sp["fast_mode"] = False
    spec_p.write_text(json.dumps(sp, ensure_ascii=False, indent=2), encoding="utf-8")

    # 2. Fix CLAIM_TRACE.md & PARAMETER_SOURCES.json -> PASS + ModelingJudge >= 90 (A+)
    (ws / "CLAIM_TRACE.md").write_text(
        "| claim_id | section | claimed_value | run_id | result_key | note |\n"
        "|---|---|---|---|---|---|\n"
        "| C1 | 摘要 | 960.0 | q1_imp_002 | total_cost | 改进模型总成本 |\n"
        "| C2 | 摘要 | 1200.0 | q1_base_001 | total_cost | 基线总成本 |\n"
        "| C3 | 摘要 | 20.0% | q1_imp_002 | savings_pct | 成本降幅 |\n",
        encoding="utf-8",
    )
    (ws / "PARAMETER_SOURCES.json").write_text(
        json.dumps({
            "parameters": [
                {"name": "carbon_factor", "level": "L2", "value": 0.58, "source": "中国能源统计年鉴 2025"},
                {"name": "alpha", "level": "L4", "value": 0.3, "sensitivity_range": [0.2, 0.4], "sensitivity_tested": True},
            ]
        }),
        encoding="utf-8",
    )
    ok_claim = claim_trace_check.verify_workspace_claims(ws)
    assert ok_claim["returncode"] == 0, ok_claim
    assert ok_claim["claims_checked"] == 3

    # ModelingBench-Mini & ModelingJudge comparison: gold >= 90 vs empty < 30
    bench = eval_judge.list_benchmark_cases()
    assert bench["ok"] is True and bench["count"] == 6

    gold_eval = eval_judge.evaluate_workspace(ws)
    assert gold_eval["total_score"] >= 90, gold_eval
    assert gold_eval["grade"].startswith("A+")

    empty_ws = tmp_path / "m4_empty"
    empty_ws.mkdir()
    empty_eval = eval_judge.evaluate_workspace(empty_ws)
    assert empty_eval["total_score"] < 30

    # 3. Round-trip all 5 new MCP tools
    m1 = _rpc("tools/call", {"name": "recommend_modeling_methods", "arguments": {"query": "多目标优化", "mode": "recommend"}})
    assert m1["isError"] is False
    assert json.loads(m1["content"][0]["text"])["ok"] is True

    m2 = _rpc("tools/call", {"name": "probe_modeling_risks", "arguments": {"workspace": str(ws), "mode": "both"}})
    assert m2["isError"] is False
    assert json.loads(m2["content"][0]["text"])["ok"] is True

    m3 = _rpc("tools/call", {"name": "record_modeling_decision", "arguments": {"workspace": str(ws), "action": "list"}})
    assert m3["isError"] is False
    assert json.loads(m3["content"][0]["text"])["decided_count"] == 1

    m4 = _rpc("tools/call", {"name": "manage_experiments", "arguments": {"workspace": str(ws), "action": "check_arena"}})
    assert m4["isError"] is False
    assert json.loads(m4["content"][0]["text"])["passed"] is True

    m5_c = _rpc("tools/call", {"name": "verify_claim_trace", "arguments": {"workspace": str(ws), "mode": "claims"}})
    assert m5_c["isError"] is False
    assert json.loads(m5_c["content"][0]["text"])["ok"] is True

    m5_j = _rpc("tools/call", {"name": "verify_claim_trace", "arguments": {"workspace": str(ws), "mode": "eval_judge"}})
    assert m5_j["isError"] is False
    assert json.loads(m5_j["content"][0]["text"])["total_score"] >= 90

    m5_b = _rpc("tools/call", {"name": "verify_claim_trace", "arguments": {"mode": "benchmarks"}})
    assert m5_b["isError"] is False
    assert json.loads(m5_b["content"][0]["text"])["count"] == 6

    # 4. Direct CLI command smoke tests via cli.main()
    assert cli.main(["model", "search", "双重差分", "--json"]) == 0
    assert cli.main(["model", "recommend", "多目标路径优化", "--workspace", str(ws), "--json"]) == 0
    assert cli.main(["model", "algo-list", "--json"]) == 0
    assert cli.main(["model", "probe", "--workspace", str(ws), "--json"]) == 0
    assert cli.main(["model", "sanity", "--workspace", str(ws), "--json"]) == 0
    assert cli.main(["decide", "list", "--workspace", str(ws), "--json"]) == 0
    assert cli.main(["exp", "list", "--workspace", str(ws), "--json"]) == 0
    assert cli.main(["verify", "claims", "--workspace", str(ws), "--json"]) == 0
    assert cli.main(["eval", "list", "--json"]) == 0
    assert cli.main(["eval", "run", "--workspace", str(ws), "--json"]) == 0

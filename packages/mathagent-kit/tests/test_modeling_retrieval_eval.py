"""Quantitative Retrieval Precision & Executable Algorithm Contract Verification Tests.

Locks in three engineering guarantees so growing the KB/algorithm library never degrades agent accuracy:
  1. Progressive-Disclosure L1 Catalog (`mode='catalog'`): complete 96-method + 32-algorithm menu
     within compact token budget.
  2. Zero-Drift Executable API Contracts (`mode='algorithm_spec'`): live reflection + runtime execution
     audit verifying ALL 32 algorithms' documented `return_keys` match real Python outputs 100%.
  3. 36-Case Real Competition Retrieval Golden Set (`ModelingRetrieval-Golden-36`):
     Measures Recall@3, Recall@5, MRR, domain accuracy, baseline hit rate, and cross-domain misroute rate
     under BOTH Mode A (raw free-text prompt only) and Mode B (6-dim structured facets + prompt).
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

KIT_ROOT = Path(__file__).resolve().parents[1]
if str(KIT_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(KIT_ROOT / "src"))
if str(KIT_ROOT / "vendor") not in sys.path:
    sys.path.insert(0, str(KIT_ROOT / "vendor"))

import algorithms as alg  # noqa: E402
from mathagent_kit import cli, eval_judge, mcp_server, modeling_kb  # noqa: E402


def _rpc(method: str, params: dict | None = None) -> dict:
    resp = mcp_server.handle_message({"jsonrpc": "2.0", "id": 1, "method": method, "params": params or {}})
    assert resp is not None and "error" not in resp, resp
    return resp["result"]


def test_l1_progressive_disclosure_catalog_compact_and_complete():
    cat = modeling_kb.get_modeling_catalog()
    assert cat["ok"] is True
    assert cat["method_count"] == 96
    assert cat["algorithm_count"] == 32
    assert len(cat["domains"]) == 8
    # Compact enough to fit comfortably in any LLM prompt as L1 progressive-disclosure menu
    assert cat["approx_tokens"] < 4500
    assert "`opt_vrptw`" in cat["catalog_markdown"]
    assert "`cs_did`" in cat["catalog_markdown"]
    assert "`eval_weights.dea_ccr_efficiency`" in cat["catalog_markdown"]

    # Domain-filtered L1 catalog is ultra-compact
    opt_cat = modeling_kb.get_modeling_catalog(domain="optimization")
    assert opt_cat["ok"] is True
    assert opt_cat["method_count"] == 18
    assert opt_cat["approx_tokens"] < 900

    # MCP & CLI round-trip
    r_mcp = _rpc("tools/call", {"name": "recommend_modeling_methods", "arguments": {"mode": "catalog"}})
    assert r_mcp["isError"] is False
    assert json.loads(r_mcp["content"][0]["text"])["method_count"] == 96
    assert cli.main(["model", "catalog", "--domain", "evaluation", "--json"]) == 0


def test_all_32_algorithm_contracts_match_actual_runtime_return_keys():
    """Execute every one of the 32 algorithms and verify documented return_keys == actual runtime keys."""
    X_eval = np.array([[90.0, 20.0, 85.0], [75.0, 35.0, 70.0], [60.0, 50.0, 65.0], [95.0, 15.0, 92.0]])
    dirs = ["benefit", "cost", "benefit"]
    w3 = [0.4, 0.3, 0.3]

    rng = np.random.default_rng(7)
    rows = []
    for u in range(12):
        tr = 1 if u < 6 else 0
        for t in range(1, 7):
            post = 1 if t >= 4 else 0
            rows.append({"unit": u, "time": t, "treat": tr, "post": post, "y": 5.0 + 0.5 * u + t + 2.0 * tr * post + rng.normal(0, 0.2)})
    df_did = pd.DataFrame(rows)
    df_psm = pd.DataFrame({"treat": [1] * 15 + [0] * 15, "x1": rng.normal(0, 1, 30), "x2": rng.normal(0, 1, 30)})
    W_sp = np.array([[0, 1, 0, 0], [1, 0, 1, 0], [0, 1, 0, 1], [0, 0, 1, 0]], dtype=float)
    coords = np.array([[0.0, 0.0], [1.0, 0.0], [0.0, 1.0], [1.0, 1.0]])

    runtime_outputs = {
        "eval_weights.normalize_matrix": alg.normalize_matrix(X_eval, dirs),
        "eval_weights.entropy_weights": alg.entropy_weights(X_eval, dirs),
        "eval_weights.critic_weights": alg.critic_weights(X_eval, dirs),
        "eval_weights.ahp_weights": alg.ahp_weights([[1, 3, 5], [1 / 3, 1, 2], [1 / 5, 1 / 2, 1]]),
        "eval_weights.game_combine_weights": alg.game_combine_weights([[0.5, 0.3, 0.2], [0.3, 0.4, 0.3]]),
        "eval_weights.topsis_score": alg.topsis_score(X_eval, w3, dirs),
        "eval_weights.rsr_rank": alg.rsr_rank(X_eval, w3, dirs),
        "eval_weights.gra_score": alg.gra_score(X_eval, w3, dirs),
        "eval_weights.cross_method_rank_consistency": alg.cross_method_rank_consistency([1, 2, 3, 4], [1, 2, 4, 3]),
        "eval_weights.dea_ccr_efficiency": alg.dea_ccr_efficiency([[1, 2], [2, 1], [2, 4]], [[1], [1], [1]]),
        "opt_multiobj.pareto_front_indices": alg.pareto_front_indices([[1, 5], [2, 3], [4, 1], [3, 4]]),
        "opt_multiobj.extract_knee_point": alg.extract_knee_point([[1, 5], [2, 3], [4, 1]]),
        "opt_multiobj.epsilon_constraint_2d": alg.epsilon_constraint_2d(lambda e: {"f1": 1.0 - e, "f2": e}, 0.0, 1.0, n_points=5),
        "opt_multiobj.solve_milp_knapsack_or_assign": alg.solve_milp_knapsack_or_assign([60, 100, 120], [[10, 20, 30]], [50], binary=True, sense="max"),
        "opt_multiobj.nsga2_lite": alg.nsga2_lite(lambda x: [x[0], (1 - x[0]) ** 2 + x[1] ** 2], [(0, 1), (0, 1)], pop_size=12, generations=5, seed=42),
        "forecast_suite.gm11_forecast": alg.gm11_forecast([100, 112, 125, 140, 157, 176], steps=2),
        "forecast_suite.rolling_cv_evaluate": alg.rolling_cv_evaluate(np.linspace(1, 25, 25), lambda tr, h: [float(tr[-1])] * h, horizon=1, initial_train=15),
        "forecast_suite.conformal_prediction_interval": alg.conformal_prediction_interval([1, 2, 3, 4], [1.1, 1.9, 3.2, 3.8], [5.0, 6.0]),
        "forecast_suite.residual_diagnostics": alg.residual_diagnostics([0.1, -0.2, 0.05, 0.15, -0.1, 0.08]),
        "ode_calibrate.seir_model": alg.seir_model(0.0, [0.9, 0.05, 0.04, 0.01], 0.4, 0.2, 0.1, 1.0),
        "ode_calibrate.fit_ode_parameters": alg.fit_ode_parameters(lambda t, y, th: [-th[0] * y[0]], np.linspace(0, 3, 8), np.exp(-0.3 * np.linspace(0, 3, 8)), [1.0], [0.1], bounds=([0.01], [2.0])),
        "ode_calibrate.mc_ode_uncertainty": alg.mc_ode_uncertainty(lambda t, y, th: [-th[0] * y[0]], np.linspace(0, 2, 5), [1.0], [0.3], [0.02], n_samples=12, seed=42),
        "causal_suite.did_twfe": alg.did_twfe(df_did, y_col="y", unit_col="unit", time_col="time", treat_col="treat", post_col="post"),
        "causal_suite.parallel_trend_event_study": alg.parallel_trend_event_study(df_did, y_col="y", unit_col="unit", time_col="time", treat_col="treat", event_time=4, window=(-2, 2)),
        "causal_suite.placebo_permutation_test": alg.placebo_permutation_test(df_did, y_col="y", unit_col="unit", time_col="time", treat_col="treat", post_col="post", n_iter=20, seed=42),
        "causal_suite.psm_nearest_neighbor": alg.psm_nearest_neighbor(df_psm, treat_col="treat", covariates=["x1", "x2"], caliper=0.5),
        "sensitivity_kit.oat_tornado_analysis": alg.oat_tornado_analysis(lambda p: 3.0 * p["a"] + p["b"], {"a": 1.0, "b": 2.0}),
        "sensitivity_kit.sobol_saltelli_indices": alg.sobol_saltelli_indices(lambda Xm: 2.0 * Xm[:, 0] + Xm[:, 1], ["a", "b"], [(0, 1), (0, 1)], n_base=64, seed=42),
        "sensitivity_kit.monte_carlo_robustness": alg.monte_carlo_robustness(lambda p: (p["a"] * 2.0, True), {"a": (1.0, 0.1)}, n_samples=30, seed=42),
        "graph_spatial.morans_i": alg.morans_i([10, 9, 1, 2], W_sp, permutations=50, seed=42),
        "graph_spatial.network_centrality_summary": alg.network_centrality_summary([("A", "B", 1), ("B", "C", 1), ("C", "D", 1)]),
        "graph_spatial.idw_interpolate": alg.idw_interpolate(coords, [0, 1, 1, 2], [[0.5, 0.5]]),
    }

    all_algos = alg.list_algorithms()
    assert len(all_algos) == 32
    assert set(runtime_outputs.keys()) == {a["id"] for a in all_algos}

    for entry in all_algos:
        aid = entry["id"]
        spec = modeling_kb.get_algorithm_spec(aid)
        assert spec["ok"] is True, aid
        assert spec["signature"].startswith(entry["function"] + "(")
        assert spec["import_stmt"] == f"from _utils.algorithms import {entry['function']}"
        assert spec["example"] and spec["pitfalls"]
        out = runtime_outputs[aid]
        if isinstance(out, dict):
            assert set(spec["return_keys"].keys()) == set(out.keys()), (
                f"Contract drift for {aid}: doc={sorted(spec['return_keys'].keys())} != runtime={sorted(out.keys())}"
            )

    # Also verify get_modeling_method auto-attaches live algorithm_spec + MCP/CLI round-trip
    card = modeling_kb.get_modeling_method("eval_dea_ccr")
    assert card["ok"] is True
    assert card["algorithm_spec"]["id"] == "eval_weights.dea_ccr_efficiency"
    assert "efficiency" in card["algorithm_spec"]["return_keys"]

    r_spec = _rpc("tools/call", {"name": "recommend_modeling_methods", "arguments": {"mode": "algorithm_spec", "algo_ref": "dea_ccr_efficiency"}})
    assert r_spec["isError"] is False
    assert "efficiency" in json.loads(r_spec["content"][0]["text"])["return_keys"]
    assert cli.main(["model", "algo-spec", "dea_ccr_efficiency", "--json"]) == 0


def test_44_case_retrieval_golden_set_quantitative_gates():
    res = eval_judge.evaluate_modeling_retrieval()
    assert res["ok"] is True
    assert res["case_count"] == 44

    raw = res["raw_prompt_only"]
    fac = res["faceted_routing"]

    # Mode A: Blind natural-language problem statement ONLY (incl. 8 adversarial zero-overlap paraphrases)
    assert raw["recall_at_3"] >= 0.80, f"Mode A Recall@3 too low: {raw}"
    assert raw["recall_at_5"] >= 0.86, f"Mode A Recall@5 too low: {raw}"
    assert raw["mrr"] >= 0.72, f"Mode A MRR too low: {raw}"
    assert raw["misroute_rate"] <= 0.05, f"Mode A Misroute rate too high: {raw['misrouted_ids']}"

    # Mode B: 6-Dimension Structured Facets + Problem Statement (must rescue hard adversarial paraphrases!)
    assert fac["recall_at_3"] >= 0.93, f"Mode B Recall@3 too low: {fac}"
    assert fac["recall_at_5"] >= 0.95, f"Mode B Recall@5 too low: {fac}"
    assert fac["mrr"] >= 0.88, f"Mode B MRR too low: {fac}"
    assert fac["domain_accuracy"] == 1.0, f"Mode B domain accuracy imperfect: {fac}"
    assert fac["misroute_rate"] == 0.0, f"Mode B had forbidden misroutes: {fac['misrouted_ids']}"
    assert fac["recall_at_3"] >= raw["recall_at_3"]

    # Explicit small-sample hard-pruning check: n=10 yearly points must NEVER recommend LSTM in top-3
    rec_tiny = modeling_kb.recommend_modeling_methods("预测未来 3 年趋势，样本量仅 10 年，是否可以用 LSTM 深度学习", sample_size=10, limit=3)
    top3 = [m["id"] for m in rec_tiny["primary_candidates"]]
    assert "fc_lstm_tft" not in top3, top3
    assert any(rf["method_id"] == "fc_lstm_tft" and rf["severity"] == "high" for rf in rec_tiny["pre_risk_flags"])

    # MCP & CLI round-trip for retrieval_eval
    r_eval = _rpc("tools/call", {"name": "verify_claim_trace", "arguments": {"mode": "retrieval_eval"}})
    assert r_eval["isError"] is False
    ev_payload = json.loads(r_eval["content"][0]["text"])
    assert ev_payload["case_count"] == 44
    assert cli.main(["eval", "retrieval", "--json"]) == 0

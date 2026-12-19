"""MathAgent Modeling Kit — Verified Pure-Python Reusable Mathematical Modeling Algorithm Library.

Auto-synced into `<workspace>/_utils/algorithms/` by `mma init`.
Every function returns a structured dict (or ndarray/list) containing diagnostic metrics,
feasibility/consistency flags, and reproducible results — eliminating ad-hoc re-implementation bugs.
Includes `get_algorithm_spec()` for live reflected signatures, exact return-key schemas, pitfalls,
and minimal runnable examples so AI agents never guess argument or return keys.
"""

from __future__ import annotations

import importlib
import inspect
from typing import Any

ALGORITHM_CATALOG: list[dict[str, str]] = [
    {"id": "eval_weights.normalize_matrix", "domain": "evaluation", "summary": "Indicator direction alignment (benefit/cost) + minmax/vector/zscore normalization"},
    {"id": "eval_weights.entropy_weights", "domain": "evaluation", "summary": "Entropy dispersion weights on oriented minmax or raw benefit shares"},
    {"id": "eval_weights.critic_weights", "domain": "evaluation", "summary": "CRITIC objective weighting (contrast * conflict)"},
    {"id": "eval_weights.ahp_weights", "domain": "evaluation", "summary": "AHP principal eigenvector weighting + exact Saaty RI & CR < 0.10 check"},
    {"id": "eval_weights.game_combine_weights", "domain": "evaluation", "summary": "Nonnegative Gram residual fit with rank check. No equilibrium proof"},
    {"id": "eval_weights.topsis_score", "domain": "evaluation", "summary": "Weighted TOPSIS closeness scores and rankings"},
    {"id": "eval_weights.rsr_rank", "domain": "evaluation", "summary": "Rank-Sum Ratio (RSR) weighted midranks and plotting Probit values, no automatic tiers"},
    {"id": "eval_weights.gra_score", "domain": "evaluation", "summary": "Grey Relational Analysis (GRA) multi-criteria scoring"},
    {"id": "eval_weights.cross_method_rank_consistency", "domain": "evaluation", "summary": "Spearman rank correlation check across evaluation methods"},
    {"id": "eval_weights.dea_ccr_efficiency", "domain": "evaluation", "summary": "Input-oriented DEA-CCR/BCC with independent dual and maximal slack checks"},
    {"id": "opt_multiobj.pareto_front_indices", "domain": "optimization", "summary": "Non-dominated rows preserving all tied decisions"},
    {"id": "opt_multiobj.extract_knee_point", "domain": "optimization", "summary": "Normalized utopia-point compromise knee selector"},
    {"id": "opt_multiobj.epsilon_constraint_2d", "domain": "optimization", "summary": "Sampled epsilon grid with bound checks and a failure ledger"},
    {"id": "opt_multiobj.solve_milp_knapsack_or_assign", "domain": "optimization", "summary": "SciPy HiGHS integer proposal with decimal constraint readback"},
    {"id": "opt_multiobj.nsga2_lite", "domain": "optimization", "summary": "Deterministic seeded NSGA-II multi-objective optimizer"},
    {"id": "forecast_suite.gm11_forecast", "domain": "forecasting", "summary": "Grey GM(1,1) small-sample forecaster with stage-ratio, C & P tests"},
    {"id": "forecast_suite.rolling_cv_evaluate", "domain": "forecasting", "summary": "Leak-free expanding-window rolling time-series cross-validation"},
    {"id": "forecast_suite.conformal_prediction_interval", "domain": "forecasting", "summary": "Split-conformal distribution-free prediction intervals + coverage audit"},
    {"id": "forecast_suite.residual_diagnostics", "domain": "forecasting", "summary": "Shapiro-Wilk normality, Durbin-Watson & lag-1 autocorrelation audit"},
    {"id": "ode_calibrate.seir_model", "domain": "mechanism", "summary": "Mass-conserving SEIR compartmental ODE dynamics"},
    {"id": "ode_calibrate.fit_ode_parameters", "domain": "mechanism", "summary": "Bounded ODE calibration, solver comparison and conditional local uncertainty"},
    {"id": "ode_calibrate.mc_ode_uncertainty", "domain": "mechanism", "summary": "Monte Carlo ODE parameter uncertainty propagation (q05..q95 bands)"},
    {"id": "causal_suite.did_twfe", "domain": "causal_stats", "summary": "Common-date fixed-effect contrasts with HC3 or unit-cluster uncertainty"},
    {"id": "causal_suite.parallel_trend_event_study", "domain": "causal_stats", "summary": "Event-window coefficients and a joint Wald pre-period screen"},
    {"id": "causal_suite.placebo_permutation_test", "domain": "causal_stats", "summary": "Random unit reassignment placebo permutation test for DID"},
    {"id": "causal_suite.psm_nearest_neighbor", "domain": "causal_stats", "summary": "Maximum cardinality 1:1 propensity matching and pre-match scale SMD"},
    {"id": "sensitivity_kit.oat_tornado_analysis", "domain": "game_uncertainty", "summary": "One-at-a-time +/- delta tornado sensitivity ranking"},
    {"id": "sensitivity_kit.sobol_saltelli_indices", "domain": "game_uncertainty", "summary": "Saltelli QMC Sobol S1 & ST global sensitivity decomposition"},
    {"id": "sensitivity_kit.monte_carlo_robustness", "domain": "game_uncertainty", "summary": "Independent draws, central simulation range, empirical tail mean and optional feasibility"},
    {"id": "graph_spatial.morans_i", "domain": "graph_spatial", "summary": "Global Moran's I spatial autocorrelation + permutation p-value"},
    {"id": "graph_spatial.network_centrality_summary", "domain": "graph_spatial", "summary": "NetworkX degree/betweenness/PageRank + greedy modularity communities"},
    {"id": "graph_spatial.idw_interpolate", "domain": "graph_spatial", "summary": "Inverse distance weighting with leave-one and optional leave-block-out RMSE"},
]

# Executable API contracts verified against actual runtime return keys in pytest
ALGORITHM_CONTRACTS: dict[str, dict[str, Any]] = {
    "eval_weights.normalize_matrix": {
        "return_type": "np.ndarray (shape n x m)",
        "return_keys": {},
        "pitfalls": ["X must be 2D with >=2 rows", "Use 'cost'/'min' for smaller-is-better indicators"],
        "example": "from _utils.algorithms import normalize_matrix\nZ = normalize_matrix([[90, 20], [60, 50]], ['benefit', 'cost'], method='minmax')",
    },
    "eval_weights.entropy_weights": {
        "return_type": "dict",
        "return_keys": {"weights": "list[float]", "entropy": "list[float|None]", "sum_weights": "float", "basis": "str", "score": "list[float]", "shares": "list[list[float]]", "zero_total": "list[int]", "scope": "str"},
        "pitfalls": ["For minmax declare directions. Raw shares need oriented nonnegative data. Check weight sensitivity to the chosen origin."],
        "example": "from _utils.algorithms import entropy_weights\nres = entropy_weights([[90, 20], [75, 35], [60, 50]], ['benefit', 'cost'])\nw = res['weights']",
    },
    "eval_weights.critic_weights": {
        "return_type": "dict",
        "return_keys": {"weights": "list[float]", "std": "list[float]", "conflict": "list[float]", "info_content": "list[float]", "sum_weights": "float", "single_varying": "bool"},
        "pitfalls": ["Requires >=2 indicators to compute inter-column conflict (1-corr)"],
        "example": "from _utils.algorithms import critic_weights\nres = critic_weights([[90, 20], [75, 47], [60, 50]], ['benefit', 'cost'])\nw = res['weights']",
    },
    "eval_weights.ahp_weights": {
        "return_type": "dict",
        "return_keys": {"weights": "list[float]", "lambda_max": "float", "CI": "float", "RI": "float", "CR": "float", "consistent": "bool", "sum_weights": "float"},
        "pitfalls": ["All matrix entries must be strictly > 0; check `res['consistent']` (CR < 0.10)"],
        "example": "from _utils.algorithms import ahp_weights\nres = ahp_weights([[1, 3, 5], [1/3, 1, 2], [1/5, 1/2, 1]])\nassert res['consistent']",
    },
    "eval_weights.game_combine_weights": {
        "return_type": "dict",
        "return_keys": {"weights": "list[float]", "combination_coefficients": "list[float]", "sum_weights": "float", "unnormalized": "list[float]", "residual": "float", "rank": "int", "dependent": "bool", "independent_votes_established": "bool"},
        "pitfalls": ["Provide >=2 weight vectors of identical length"],
        "example": "from _utils.algorithms import game_combine_weights\nres = game_combine_weights([[0.5, 0.3, 0.2], [0.3, 0.4, 0.3]])\nw_star = res['weights']",
    },
    "eval_weights.topsis_score": {
        "return_type": "dict",
        "return_keys": {"scores": "list[float]", "ranks": "list[int]", "d_pos": "list[float]", "d_neg": "list[float]"},
        "pitfalls": ["`ranks` are 1-based (1 = best); pass `directions` for cost indicators"],
        "example": "from _utils.algorithms import topsis_score\nres = topsis_score([[90, 20], [60, 50]], [0.6, 0.4], ['benefit', 'cost'])\nscores, ranks = res['scores'], res['ranks']",
    },
    "eval_weights.rsr_rank": {
        "return_type": "dict",
        "return_keys": {"rsr": "list[float]", "ranks": "list[int]", "probit": "list[float]", "midranks": "list[list[float]]", "denominator": "int"},
        "pitfalls": ["Rank agreement only describes the sample. Check shared sources, midranks and reversals under admissible perturbations."],
        "example": "from _utils.algorithms import rsr_rank\nres = rsr_rank([[90, 20], [75, 35], [60, 50]], [0.6, 0.4], ['benefit', 'cost'])",
    },
    "eval_weights.gra_score": {
        "return_type": "dict",
        "return_keys": {"scores": "list[float]", "ranks": "list[int]", "rho": "float"},
        "pitfalls": ["Default distinguishing coefficient `rho=0.5`; run sensitivity across rho in [0.3, 0.7]"],
        "example": "from _utils.algorithms import gra_score\nres = gra_score([[90, 20], [75, 35], [60, 50]], [0.6, 0.4], ['benefit', 'cost'], rho=0.5)",
    },
    "eval_weights.cross_method_rank_consistency": {
        "return_type": "dict",
        "return_keys": {"spearman_rho": "float", "p_value": "float", "consistent": "bool", "independent_votes_established": "bool", "scope": "str"},
        "pitfalls": ["Pass rank lists of identical length (>=3 items)"],
        "example": "from _utils.algorithms import cross_method_rank_consistency\nres = cross_method_rank_consistency([1, 2, 3, 4], [1, 2, 4, 3])",
    },
    "eval_weights.dea_ccr_efficiency": {
        "return_type": "dict",
        "return_keys": {"efficiency": "list[float]", "efficient_count": "int", "mean_efficiency": "float", "dmu_count": "int", "radial_count": "int", "units": "list[dict]", "returns": "str", "tolerance": "float", "scope": "str"},
        "pitfalls": ["Use nonnegative matrices without all-zero rows or columns. Read efficiency (radial), maximal slacks and residuals separately."],
        "example": "from _utils.algorithms import dea_ccr_efficiency\nres = dea_ccr_efficiency([[1, 2], [2, 1], [2, 4]], [[1], [1], [1]])\neffs = res['efficiency']",
    },
    "opt_multiobj.pareto_front_indices": {
        "return_type": "list[int]",
        "return_keys": {},
        "pitfalls": ["Assumes MINIMIZATION on every column; negate maximization objectives first"],
        "example": "from _utils.algorithms import pareto_front_indices\nidx = pareto_front_indices([[1, 5], [2, 3], [4, 1], [3, 4]])",
    },
    "opt_multiobj.extract_knee_point": {
        "return_type": "dict",
        "return_keys": {"knee_index": "int", "knee_objectives": "list[float]", "utopia_distance": "float", "utopia_point": "list[float]", "nadir_point": "list[float]", "tied_indices": "list[int]", "active_dimensions": "list[int]"},
        "pitfalls": ["Pass non-dominated Pareto objectives (minimization)"],
        "example": "from _utils.algorithms import extract_knee_point\nknee = extract_knee_point([[1, 5], [2, 3], [4, 1]])",
    },
    "opt_multiobj.epsilon_constraint_2d": {
        "return_type": "dict",
        "return_keys": {"ok": "bool", "total_feasible": "int", "pareto_count": "int", "pareto_solutions": "list[dict]", "knee": "dict|None", "trials": "list[dict]", "complete_front_proved": "bool", "constraint_tolerance": "float"},
        "pitfalls": ["`solve_subproblem(eps)` must return a dict containing keys `'f1'` and `'f2'` (or None if infeasible). A fixed grid cannot prove completeness."],
        "example": "from _utils.algorithms import epsilon_constraint_2d\nres = epsilon_constraint_2d(lambda e: {'f1': 1-e, 'f2': e}, 0.0, 1.0, n_points=10)",
    },
    "opt_multiobj.solve_milp_knapsack_or_assign": {
        "return_type": "dict",
        "return_keys": {"ok": "bool", "feasible": "bool", "status": "str", "objective": "float|None", "x": "list[int]|None", "max_violation": "float|None", "integrality_error": "float|None", "row_slacks": "list[str]|None", "solver_status": "int"},
        "pitfalls": ["Constraints use `A_ub @ x <= b_ub`; set `sense='max'` for maximization and check res['ok'] and row_slacks. Solver status is not an exact optimality proof."],
        "example": "from _utils.algorithms import solve_milp_knapsack_or_assign\nres = solve_milp_knapsack_or_assign([60, 100, 120], [[10, 20, 30]], [50], binary=True, sense='max')",
    },
    "opt_multiobj.nsga2_lite": {
        "return_type": "dict",
        "return_keys": {"ok": "bool", "pareto_count": "int", "pareto_x": "list[list[float]]", "pareto_f": "list[list[float]]", "knee": "dict|None", "seed": "int", "history": "list[dict]", "unique_objectives": "int", "complete_front_proved": "bool"},
        "pitfalls": ["Single-point eval_fn by default. Set vectorized=True explicitly for population evaluation. Stochastic front is only approximate."],
        "example": "from _utils.algorithms import nsga2_lite\nres = nsga2_lite(lambda x: [x[0], (1-x[0])**2 + x[1]**2], [(0,1),(0,1)], pop_size=32, generations=25, seed=42)",
    },
    "forecast_suite.gm11_forecast": {
        "return_type": "dict",
        "return_keys": {"a": "float", "b": "float", "fitted": "list[float]", "forecast": "list[float]", "mape_pct": "float", "posterior_error_C": "float | None", "small_error_prob_P": "float | None", "original_n": "int", "forecast_status": "str", "diagnostic_scope": "str", "dispersion": "dict", "grade": "str", "stage_ratio_ok": "bool", "stage_ratio_bounds": "list[float]"},
        "pitfalls": ["At least four positive equally spaced measurements. Grade is in-sample only. C and P undefined on constants. Benchmark against persistence and trends at rolling origins. Never treat forecasts as measurements."],
        "example": "from _utils.algorithms import gm11_forecast\nres = gm11_forecast([100, 112, 125, 140, 157, 176], steps=3)",
    },
    "forecast_suite.rolling_cv_evaluate": {
        "return_type": "dict",
        "return_keys": {"folds": "int", "horizon": "int", "rmse": "float", "mae": "float", "mape_pct": "float | None", "smape_pct": "float", "r2": "float | None", "residuals": "list[float]", "by_horizon": "list[dict]", "overlapping_targets": "bool", "zero_targets": "int"},
        "pitfalls": ["`fit_predict_fn(train_1d, horizon)` must ONLY read `train_1d` (no leakage); fold count key is `folds`"],
        "example": "from _utils.algorithms import rolling_cv_evaluate\nres = rolling_cv_evaluate(y, lambda tr, h: [float(tr[-1])]*h, horizon=1, initial_train=15)",
    },
    "forecast_suite.conformal_prediction_interval": {
        "return_type": "dict",
        "return_keys": {"alpha": "float", "target_coverage": "float", "half_width": "float | None", "lower": "list[float | None]", "upper": "list[float | None]"},
        "pitfalls": ["Exchangeability required. If ceil((n+1)(1-alpha))>n, widths and endpoints are null. Use forecast_lab for serial dependence.", "Pass `test_true` to also receive `'empirical_coverage'`; interval radius key is `half_width`"],
        "example": "from _utils.algorithms import conformal_prediction_interval\nres = conformal_prediction_interval(y_cal, pred_cal, pred_test, alpha=0.05, test_true=y_test)",
    },
    "forecast_suite.residual_diagnostics": {
        "return_type": "dict",
        "return_keys": {"n": "int", "mean": "float", "std": "float", "shapiro_stat": "float | None", "shapiro_p": "float | None", "normal_pass": "bool | None", "durbin_watson": "float", "lag1_autocorr": "float", "no_strong_autocorr": "bool", "shapiro_n": "int"},
        "pitfalls": ["Needs >=4 finite residuals; Durbin-Watson near 2.0 indicates no lag-1 autocorrelation"],
        "example": "from _utils.algorithms import residual_diagnostics\ndiag = residual_diagnostics(y_true - y_pred)",
    },
    "ode_calibrate.seir_model": {
        "return_type": "list[float] ([dS, dE, dI, dR])",
        "return_keys": {},
        "pitfalls": ["Sum of derivatives is identically 0 (strict mass conservation S+E+I+R=N)"],
        "example": "from _utils.algorithms import seir_model\ndy = seir_model(0.0, [0.95, 0.03, 0.02, 0.0], beta=0.4, sigma=0.2, gamma=0.1, N=1.0)",
    },
    "ode_calibrate.fit_ode_parameters": {
        "return_type": "dict",
        "return_keys": {"ok": "bool", "theta": "list[float]", "theta_se": "list[float] | None", "rmse": "float | None", "r2": "float | None", "fitted": "list[list[float]]", "nfev": "int", "local_covariance": "matrix | None", "scaled_rmse": "float", "diagnostics": "dict", "by_state": "list[dict]"},
        "pitfalls": ["`rhs_fn(t, y, theta)` returns derivative sequence; known first state excluded from fit. Scale multiple responses. ok concerns numerical convergence. Check diagnostics before using nullable theta_se"],
        "example": "from _utils.algorithms import fit_ode_parameters\nres = fit_ode_parameters(lambda t, y, th: [-th[0]*y[0]], t_obs, y_obs, [1.0], [0.2], bounds=([0.01], [5.0]))",
    },
    "ode_calibrate.mc_ode_uncertainty": {
        "return_type": "dict",
        "return_keys": {"ok": "bool", "valid_runs": "int", "t": "list[float]", "q05": "list[float] | None", "q25": "list[float] | None", "q50": "list[float] | None", "q75": "list[float] | None", "q95": "list[float] | None", "requested_runs": "int", "clipped_runs": "int", "scope": "str", "failed": "list[dict]"},
        "pitfalls": ["q50 is pointwise. Inspect failed and clipped_runs. Parameter propagation excludes observation error. Preserve joint covariance when known."],
        "example": "from _utils.algorithms import mc_ode_uncertainty\nif fit['local_covariance'] is not None:\n    bands = mc_ode_uncertainty(rhs, t_eval, y0, fit['theta'], covariance=fit['local_covariance'], n_samples=100, seed=42)",
    },
    "causal_suite.did_twfe": {
        "return_type": "dict",
        "return_keys": {"att": "float", "se": "float", "t_stat": "float|None", "p_value": "float|None", "ci_95": "list[float]|None", "significant_05": "bool|None", "r2": "float|None", "n_obs": "int", "support": "dict", "covariance": "str", "df": "int", "scaled_condition": "float", "scope": "str"},
        "pitfalls": ["Fixed groups, common switch time. Use unit_cluster for serial dependence with many independent clusters. Never infer causality from the p-value."],
        "example": "from _utils.algorithms import did_twfe\nres = did_twfe(df, y_col='y', unit_col='city', time_col='year', treat_col='treat', post_col='post')",
    },
    "causal_suite.parallel_trend_event_study": {
        "return_type": "dict",
        "return_keys": {"ref_rel_time": "int", "effects": "list[dict]", "parallel_trend_pass": "bool|None", "min_pre_p_value": "float|None", "joint_pre": "dict", "support": "dict", "covariance": "str", "excluded": "int", "scope": "str"},
        "pitfalls": ["Non-rejection of a joint pre-period test does not establish parallel trends. No testable lead returns null."],
        "example": "from _utils.algorithms import parallel_trend_event_study\nev = parallel_trend_event_study(df, y_col='y', unit_col='city', time_col='year', treat_col='treat', event_time=2018)",
    },
    "causal_suite.placebo_permutation_test": {
        "return_type": "dict",
        "return_keys": {"true_att": "float", "placebo_mean": "float", "placebo_std": "float", "empirical_p_value": "float", "placebo_pass": "bool", "n_iter": "int", "exhaustive": "bool", "extreme": "int", "correction": "int", "seed": "int|None", "scope": "str"},
        "pitfalls": ["Set `seed` for reproducibility; `n_iter>=200` recommended for final competition runs"],
        "example": "from _utils.algorithms import placebo_permutation_test\npl = placebo_permutation_test(df, y_col='y', unit_col='city', time_col='year', treat_col='treat', post_col='post', n_iter=200, seed=42)",
    },
    "causal_suite.psm_nearest_neighbor": {
        "return_type": "dict",
        "return_keys": {"matched_pair_count": "int", "matched_indices": "list[int]", "smd_before": "dict[str,float]", "smd_after": "dict[str,float]", "balance_pass": "bool", "pairs": "list[list[int]]", "retained_treated": "float", "scores": "list[float]", "distance_sum": "float", "scope": "str"},
        "pitfalls": ["Use `df.iloc[res['matched_indices']]` as matched sample; balance checks `|SMD| < 0.15`"],
        "example": "from _utils.algorithms import psm_nearest_neighbor\nres = psm_nearest_neighbor(df, treat_col='treat', covariates=['gdp', 'pop'], caliper=0.05)",
    },
    "sensitivity_kit.oat_tornado_analysis": {
        "return_type": "dict",
        "return_keys": {"base_output": "float", "rel_delta": "float", "ranked_parameters": "list[dict]"},
        "pitfalls": ["Zero inputs need abs_delta={'a': 0.1} or bounds={'a': (0, 1)}. Rows report value_low/high and swing_abs. Zero output makes delta_low_pct and delta_high_pct undefined (None)."],
        "example": "from _utils.algorithms import oat_tornado_analysis\nres = oat_tornado_analysis(lambda p: 3*p['a']+p['b'], {'a': 0.0, 'b': 2.0}, bounds={'a': (0, 1)}, rel_delta=0.15)",
    },
    "sensitivity_kit.sobol_saltelli_indices": {
        "return_type": "dict",
        "return_keys": {"ok": "bool", "n_base": "int", "variance": "float | None", "indices": "list[dict]", "law": "str", "evaluations": "int", "replicates": "int", "warning": "str | None"},
        "pitfalls": ["`eval_fn(X_2d)` receives `(N, d)` ndarray and returns 1D `(N,)`; independent uniforms, n_base power of two. Use replicates for sampling error. Indices undefined at zero variance."],
        "example": "from _utils.algorithms import sobol_saltelli_indices\nres = sobol_saltelli_indices(lambda X: 5*X[:,0]+X[:,1], ['x1','x2'], [(0,1),(0,1)], n_base=256, seed=42)",
    },
    "sensitivity_kit.monte_carlo_robustness": {
        "return_type": "dict",
        "return_keys": {"n_samples": "int", "mean": "float", "std": "float", "median": "float", "ci_95": "list[float]", "var_upper": "float", "cvar_upper": "float", "feasibility_rate": "float | None", "scope": "str", "tail_mass": "float"},
        "pitfalls": ["Return a finite float or (value, boolean). Only the latter estimates feasibility. ci_95 is a simulation range. Use {'dist':'uniform','low':0,'high':1} for bounds. Legacy tuples mean normal (mean, std)."],
        "example": "from _utils.algorithms import monte_carlo_robustness\nres = monte_carlo_robustness(lambda p: (10*p['c'], p['c']<=1.2), {'c': {'dist':'normal','mean':1.0,'std':0.1}}, n_samples=500, seed=42)",
    },
    "graph_spatial.morans_i": {
        "return_type": "dict",
        "return_keys": {"morans_i": "float", "expected_i": "float", "z_score": "float | None", "p_value": "float", "significant_05": "bool", "permutations": "int", "null": "str", "isolates": "list[int]", "enumerated": "bool"},
        "pitfalls": ["Require nonnegative W, zero diagonal. Row standardized. Check isolates before label randomization."],
        "example": "from _utils.algorithms import morans_i\nres = morans_i(vals, W, permutations=499, seed=42)",
    },
    "graph_spatial.network_centrality_summary": {
        "return_type": "dict",
        "return_keys": {"nodes": "int", "edges": "int", "density": "float", "community_count": "int", "modularity": "float | None", "top_nodes": "list[dict]", "directed": "bool", "damping": "float", "weight_meaning": "str", "community_projection": "str", "dangling": "list[str]", "pagerank_l1_residual": "float", "pagerank_error_bound_ignoring_roundoff": "float"},
        "pitfalls": ["`top_nodes` rows contain `node`, `degree_centrality`, `betweenness`, `pagerank` sorted by pagerank"],
        "example": "from _utils.algorithms import network_centrality_summary\nres = network_centrality_summary([('A','B',1.0), ('B','C',2.0)], weight_meaning='strength')",
    },
    "graph_spatial.idw_interpolate": {
        "return_type": "dict",
        "return_keys": {"predictions": "list[float]", "loocv_rmse": "float", "power": "float", "block_rmse": "float | None"},
        "pitfalls": ["`coords` must be 2D `(n, d)` matching `len(values)`; same metric scale, distinct sites. Compare leave-block-out error before geographical transfer."],
        "example": "from _utils.algorithms import idw_interpolate\nres = idw_interpolate(coords, vals, query_coords, power=2.0)",
    },
}

_FUNC_TO_MODULE: dict[str, str] = {
    entry["id"].split(".", 1)[1]: entry["id"].split(".", 1)[0]
    for entry in ALGORITHM_CATALOG
}
_CATALOG_BY_ID: dict[str, dict[str, str]] = {e["id"]: e for e in ALGORITHM_CATALOG}


def __getattr__(name: str) -> Any:
    """Support convenient top-level imports like `from _utils.algorithms import topsis_score`."""
    mod_name = _FUNC_TO_MODULE.get(name)
    if mod_name:
        mod = importlib.import_module(f".{mod_name}", __name__)
        return getattr(mod, name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


def list_algorithms(domain: str = "") -> list[dict[str, str]]:
    d = (domain or "").strip().lower()
    out: list[dict[str, str]] = []
    for a in ALGORITHM_CATALOG:
        if d and a["domain"] != d:
            continue
        mod, fn = a["id"].split(".", 1)
        out.append({**a, "module": mod, "function": fn})
    return out


def resolve_algorithm_id(algo_ref: str) -> str | None:
    """Resolve short name (`dea_ccr_efficiency`), `module.fn`, or `_utils.algorithms.module.fn`."""
    raw = (algo_ref or "").strip()
    if not raw:
        return None
    for prefix in ("_utils.algorithms.", "algorithms."):
        if raw.startswith(prefix):
            raw = raw[len(prefix) :]
    if raw in _CATALOG_BY_ID:
        return raw
    if raw in _FUNC_TO_MODULE:
        return f"{_FUNC_TO_MODULE[raw]}.{raw}"
    low = raw.lower()
    for cid in _CATALOG_BY_ID:
        if cid.lower() == low or cid.split(".", 1)[1].lower() == low:
            return cid
    return None


def get_algorithm_spec(algo_ref: str) -> dict[str, Any]:
    """Return live reflected signature, parameter defaults, return-key schema, pitfalls & example."""
    cid = resolve_algorithm_id(algo_ref)
    if not cid:
        return {
            "ok": False,
            "error": f"Unknown algorithm reference '{algo_ref}'",
            "available_sample": [a["id"] for a in ALGORITHM_CATALOG[:12]],
        }
    meta = _CATALOG_BY_ID[cid]
    mod_name, fn_name = cid.split(".", 1)
    mod = importlib.import_module(f".{mod_name}", __name__)
    fn = getattr(mod, fn_name)
    sig = inspect.signature(fn)
    params = []
    for pname, p in sig.parameters.items():
        params.append({
            "name": pname,
            "kind": str(p.kind.name).lower(),
            "required": p.default is inspect.Parameter.empty,
            "default": None if p.default is inspect.Parameter.empty else repr(p.default),
            "annotation": "" if p.annotation is inspect.Parameter.empty else str(p.annotation),
        })
    contract = ALGORITHM_CONTRACTS.get(cid, {})
    return {
        "ok": True,
        "id": cid,
        "module": mod_name,
        "function": fn_name,
        "domain": meta["domain"],
        "summary": meta["summary"],
        "import_stmt": f"from _utils.algorithms import {fn_name}",
        "signature": f"{fn_name}{sig}",
        "docstring": inspect.getdoc(fn) or "",
        "parameters": params,
        "return_type": contract.get("return_type", "dict"),
        "return_keys": contract.get("return_keys", {}),
        "pitfalls": contract.get("pitfalls", []),
        "example": contract.get("example", ""),
    }

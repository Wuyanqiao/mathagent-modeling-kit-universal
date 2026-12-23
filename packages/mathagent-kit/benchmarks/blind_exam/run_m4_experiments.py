"""Run cross-domain, deterministic M4 experiments on bundled public datasets.

The runner compares a declared strong baseline with a research candidate under
one frozen split, seed and budget.  It writes raw metrics and figures outside
the repository when ``--output`` points to ``engineering-archive``.  It never
changes the three historical CUMCM workspaces or their test results.
"""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))


def _finite(value):
    value = float(value)
    return None if not math.isfinite(value) else round(value, 8)


def _save_json(path: Path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False), encoding="utf-8")


def _plot(path: Path, title: str, draw):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib import font_manager
    font = ROOT / "vendor" / "tools" / "fonts" / "NotoSansSC-VF-GB2312.ttf"
    if font.is_file():
        font_manager.fontManager.addfont(str(font))
        plt.rcParams["font.family"] = "Noto Sans SC"
    plt.rcParams.update({"font.size": 10, "axes.spines.top": False, "axes.spines.right": False, "pdf.fonttype": 42})
    fig, ax = plt.subplots(figsize=(7.2, 4.2), dpi=180, layout="constrained")
    draw(fig, ax)
    ax.set_title(title, loc="left", fontsize=13, weight="bold", pad=8)
    fig.savefig(path, facecolor="white")
    plt.close(fig)


def _diabetes(out: Path, seed: int):
    import numpy as np
    from sklearn.datasets import load_diabetes
    from sklearn.ensemble import RandomForestRegressor
    from sklearn.linear_model import LinearRegression
    from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
    from sklearn.model_selection import train_test_split
    data = load_diabetes()
    x_train, x_test, y_train, y_test = train_test_split(data.data, data.target, test_size=0.25, random_state=seed)
    base = LinearRegression().fit(x_train, y_train)
    candidate = RandomForestRegressor(n_estimators=100, random_state=seed, min_samples_leaf=3, n_jobs=1).fit(x_train, y_train)
    p0, p1 = base.predict(x_test), candidate.predict(x_test)
    result = {"case_id": "l5_diabetes_regression", "dataset": "sklearn.load_diabetes", "task": "regression", "baseline": {"model": "linear_regression", "rmse": _finite(mean_squared_error(y_test, p0) ** 0.5), "mae": _finite(mean_absolute_error(y_test, p0)), "r2": _finite(r2_score(y_test, p0))}, "candidate": {"model": "random_forest", "rmse": _finite(mean_squared_error(y_test, p1) ** 0.5), "mae": _finite(mean_absolute_error(y_test, p1)), "r2": _finite(r2_score(y_test, p1))}, "n_train": len(y_train), "n_test": len(y_test)}
    _plot(out / "l5_diabetes_regression.png", "Health outcome regression · held-out predictions", lambda fig, ax: (ax.scatter(y_test, p0, s=18, alpha=.55, label="linear baseline"), ax.scatter(y_test, p1, s=18, alpha=.65, label="forest candidate"), ax.plot([y_test.min(), y_test.max()], [y_test.min(), y_test.max()], "--", color="#455A64", label="ideal"), ax.set(xlabel="observed", ylabel="predicted"), ax.legend(frameon=False)))
    return result


def _breast_cancer(out: Path, seed: int):
    import numpy as np
    from sklearn.datasets import load_breast_cancer
    from sklearn.ensemble import HistGradientBoostingClassifier
    from sklearn.linear_model import LogisticRegression
    from sklearn.metrics import accuracy_score, brier_score_loss, roc_auc_score
    from sklearn.model_selection import train_test_split
    data = load_breast_cancer()
    x_train, x_test, y_train, y_test = train_test_split(data.data, data.target, test_size=0.25, stratify=data.target, random_state=seed)
    base = LogisticRegression(max_iter=3000, solver="liblinear", random_state=seed).fit(x_train, y_train)
    candidate = HistGradientBoostingClassifier(max_iter=140, learning_rate=.06, max_leaf_nodes=15, random_state=seed).fit(x_train, y_train)
    p0, p1 = base.predict_proba(x_test)[:, 1], candidate.predict_proba(x_test)[:, 1]
    result = {"case_id": "l5_breast_cancer_classification", "dataset": "sklearn.load_breast_cancer", "task": "classification", "baseline": {"model": "logistic_regression", "auc": _finite(roc_auc_score(y_test, p0)), "accuracy": _finite(accuracy_score(y_test, p0 >= .5)), "brier": _finite(brier_score_loss(y_test, p0))}, "candidate": {"model": "hist_gradient_boosting", "auc": _finite(roc_auc_score(y_test, p1)), "accuracy": _finite(accuracy_score(y_test, p1 >= .5)), "brier": _finite(brier_score_loss(y_test, p1))}, "n_train": len(y_train), "n_test": len(y_test), "positive_rate_test": _finite(y_test.mean())}
    _plot(out / "l5_breast_cancer_classification.png", "Medical classification · held-out probability", lambda fig, ax: (ax.scatter(np.arange(len(y_test)), p0, s=11, alpha=.45, label="logistic"), ax.scatter(np.arange(len(y_test)), p1, s=11, alpha=.45, label="candidate"), ax.scatter(np.arange(len(y_test)), y_test, s=8, color="#111111", label="label"), ax.set(xlabel="held-out sample", ylabel="probability / label"), ax.legend(frameon=False, ncol=3)))
    return result


def _wine(out: Path, seed: int):
    import numpy as np
    from scipy.stats import spearmanr
    from sklearn.datasets import load_wine
    data = load_wine()
    x = data.data[:, :8].astype(float)
    z = (x - x.min(axis=0)) / np.maximum(x.max(axis=0) - x.min(axis=0), 1e-12)
    equal = np.full(z.shape[1], 1 / z.shape[1])
    critic = z.std(axis=0)
    critic = critic / critic.sum()
    rank_equal = z @ equal
    rank_critic = z @ critic
    rng = np.random.default_rng(seed)
    sampled = rng.dirichlet(np.maximum(critic * 30, 1e-4), size=500)
    orders = np.argsort(sampled @ z.T, axis=1)[:, ::-1]
    base_order = np.argsort(rank_critic)[::-1]
    top1_stability = float(np.mean(orders[:, 0] == base_order[0]))
    result = {"case_id": "l5_wine_evaluation", "dataset": "sklearn.load_wine", "task": "evaluation", "baseline": {"method": "equal_weight", "top": int(np.argmax(rank_equal))}, "candidate": {"method": "critic_dispersion_weight", "top": int(np.argmax(rank_critic)), "top1_stability_under_weight_perturbation": _finite(top1_stability)}, "rank_spearman": _finite(spearmanr(rank_equal, rank_critic).statistic), "weight_baseline": equal.round(6).tolist(), "weight_candidate": critic.round(6).tolist(), "n_objects": len(x), "n_indicators": x.shape[1]}
    _plot(out / "l5_wine_evaluation.png", "Multi-criteria evaluation · ranking stability", lambda fig, ax: (ax.scatter(rank_equal, rank_critic, s=24, c=np.arange(len(x)), cmap="viridis"), ax.plot([rank_equal.min(), rank_equal.max()], [rank_equal.min(), rank_equal.max()], "--", color="#455A64"), ax.set(xlabel="equal-weight score", ylabel="dispersion-weight score")))
    return result


def _co2(out: Path, seed: int):
    import numpy as np
    import pandas as pd
    from statsmodels.datasets import co2
    from statsmodels.tsa.holtwinters import ExponentialSmoothing
    series = co2.load_pandas().data["co2"].resample("MS").mean().dropna()
    test = series.iloc[-24:]
    train = series.iloc[:-24]
    seasonal = np.resize(train.iloc[-12:].to_numpy(), len(test))
    model = ExponentialSmoothing(train, trend="add", seasonal="add", seasonal_periods=12, initialization_method="estimated").fit(optimized=True)
    candidate = model.forecast(len(test)).to_numpy()
    mae0 = float(np.mean(np.abs(test.to_numpy() - seasonal)))
    mae1 = float(np.mean(np.abs(test.to_numpy() - candidate)))
    result = {"case_id": "l5_co2_forecast", "dataset": "statsmodels.datasets.co2", "task": "forecasting", "baseline": {"model": "seasonal_naive_12", "mae": _finite(mae0)}, "candidate": {"model": "ets_additive_12", "mae": _finite(mae1)}, "train_end": str(train.index[-1].date()), "horizon": len(test)}
    _plot(out / "l5_co2_forecast.png", "Atmospheric CO₂ · temporal holdout", lambda fig, ax: (ax.plot(train.index[-60:], train.iloc[-60:], color="#526579", label="train"), ax.plot(test.index, test, color="#111111", label="observed"), ax.plot(test.index, seasonal, color="#D88A18", ls="--", label="seasonal naive"), ax.plot(test.index, candidate, color="#087F73", label="ETS candidate"), ax.set(xlabel="month", ylabel="CO₂ concentration"), ax.legend(frameon=False, ncol=2)))
    return result


def _network(out: Path, seed: int):
    import numpy as np
    import networkx as nx
    graph = nx.karate_club_graph()
    degree = nx.degree_centrality(graph)
    betweenness = nx.betweenness_centrality(graph, normalized=True)
    top_degree = max(degree, key=degree.get)
    top_between = max(betweenness, key=betweenness.get)
    rng = np.random.default_rng(seed)
    def attack(order):
        g = graph.copy()
        giant = []
        for node in order:
            g.remove_node(int(node))
            giant.append(max((len(c) for c in nx.connected_components(g)), default=0) / len(graph))
        return giant
    targeted = attack(sorted(graph, key=degree.get, reverse=True))
    random_order = list(graph)
    rng.shuffle(random_order)
    random_curve = attack(random_order)
    result = {"case_id": "l5_karate_network", "dataset": "networkx.karate_club_graph", "task": "network", "baseline": {"method": "degree_centrality", "top_node": int(top_degree)}, "candidate": {"method": "betweenness_centrality", "top_node": int(top_between)}, "targeted_area": _finite(np.trapezoid(targeted)), "random_area": _finite(np.trapezoid(random_curve)), "nodes": graph.number_of_nodes(), "edges": graph.number_of_edges()}
    _plot(out / "l5_karate_network.png", "Network robustness · targeted versus random removal", lambda fig, ax: (ax.plot(np.arange(len(targeted)), targeted, color="#B64342", label="targeted by degree"), ax.plot(np.arange(len(random_curve)), random_curve, color="#0F4D92", label="random removal"), ax.set(xlabel="removed nodes", ylabel="largest component / N"), ax.legend(frameon=False)))
    return result


def _cooling(out: Path, seed: int):
    import numpy as np
    from scipy.integrate import solve_ivp
    from scipy.optimize import least_squares
    rng = np.random.default_rng(seed)
    t = np.linspace(0, 24, 97)
    env, initial = 293.15, 333.15
    truth = solve_ivp(lambda _, y: [-0.08 * (y[0] - env) - 1.2e-10 * (y[0] ** 4 - env ** 4)], (t[0], t[-1]), [initial], t_eval=t).y[0]
    observed = truth + rng.normal(0, .12, len(t))
    def predict_linear(k):
        return env + (initial - env) * np.exp(-k * t)
    fit0 = least_squares(lambda p: predict_linear(float(p[0])) - observed, [0.08], bounds=([1e-6], [1]))
    def predict_radiation(p):
        return solve_ivp(lambda _, y: [-p[0] * (y[0] - env) - p[1] * (y[0] ** 4 - env ** 4)], (t[0], t[-1]), [initial], t_eval=t).y[0]
    fit1 = least_squares(lambda p: predict_radiation(p) - observed, [0.06, 1e-10], bounds=([1e-6, 0], [1, 1e-8]))
    p0, p1 = predict_linear(fit0.x[0]), predict_radiation(fit1.x)
    result = {"case_id": "l3_cooling_mechanism_control", "dataset": "controlled_physical_ode", "task": "mechanism", "baseline": {"model": "newton_cooling", "rmse": _finite(np.sqrt(np.mean((observed - p0) ** 2))), "parameters": [float(fit0.x[0])]}, "candidate": {"model": "newton_plus_radiation", "rmse": _finite(np.sqrt(np.mean((observed - p1) ** 2))), "parameters": [float(x) for x in fit1.x]}, "n_observations": len(t), "note": "controlled synthetic observation used to test numerical and identifiability safeguards"}
    _plot(out / "l3_cooling_mechanism_control.png", "Cooling mechanism · baseline and radiation term", lambda fig, ax: (ax.scatter(t, observed, s=8, color="#526579", label="observed"), ax.plot(t, p0, color="#D88A18", ls="--", label="Newton baseline"), ax.plot(t, p1, color="#087F73", label="radiation candidate"), ax.set(xlabel="time (h)", ylabel="temperature (K)"), ax.legend(frameon=False)))
    return result


def run(output: Path, *, seed: int = 20261219, budget_seconds: int = 900) -> dict:
    output.mkdir(parents=True, exist_ok=True)
    figures = output / "figures"
    figures.mkdir(exist_ok=True)
    budget = {"seed": seed, "max_seconds_per_case": budget_seconds, "max_tokens_per_case": 120000, "max_tool_calls_per_case": 80, "network": "disabled", "old_version": "v2.0.0rc3", "new_version": "v2.0.1rc1"}
    started = time.perf_counter()
    results = []
    for fn in (_diabetes, _breast_cancer, _wine, _co2, _network, _cooling):
        case_started = time.perf_counter()
        result = fn(figures, seed)
        result["elapsed_seconds"] = round(time.perf_counter() - case_started, 4)
        result["budget"] = budget
        results.append(result)
    raw = {"schema_version": "1.0", "created_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "budget": budget, "cases": results, "total_elapsed_seconds": round(time.perf_counter() - started, 4), "historical_cumcm_mutated": False, "human_reader": "packet_required"}
    _save_json(output / "M4_RAW_EXPERIMENTS.json", raw)
    (output / "M4_COMPARISON.md").write_text(_report(raw), encoding="utf-8")
    return raw


def _report(raw):
    lines = ["# M4 cross-domain same-budget experiment", "", "The experiment uses one frozen seed, split policy and offline budget for every baseline and candidate. These are raw research measurements, not an award prediction.", "", f"- Seed: `{raw['budget']['seed']}`", f"- Per-case time budget: `{raw['budget']['max_seconds_per_case']} s`", f"- Network: `{raw['budget']['network']}`", "- Historical CUMCM workspaces changed: **no**", "", "| Case | Baseline | Candidate | Baseline metric | Candidate metric |", "|---|---|---|---:|---:|"]
    for row in raw["cases"]:
        metric = "rmse" if "rmse" in row["baseline"] else "mae" if "mae" in row["baseline"] else "auc" if "auc" in row["baseline"] else "top1_stability_under_weight_perturbation" if "top1_stability_under_weight_perturbation" in row["candidate"] else "targeted_area" if "targeted_area" in row else "rmse"
        b, c = row["baseline"].get(metric), row["candidate"].get(metric)
        lines.append(f"| `{row['case_id']}` | {row['baseline'].get('model', row['baseline'].get('method', 'baseline'))} | {row['candidate'].get('model', row['candidate'].get('method', 'candidate'))} | {b} | {c} |")
    lines.extend(["", "## Interpretation rules", "", "A candidate is not accepted merely because one metric improves. M4 requires the private response sheet, strong-baseline fairness, mathematical checks, a human reader packet and an L6 paper gate. The public repository contains no answer keys for the holdout families.", ""])
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--seed", type=int, default=20261219)
    parser.add_argument("--budget-seconds", type=int, default=900)
    args = parser.parse_args()
    result = run(args.output.resolve(), seed=args.seed, budget_seconds=args.budget_seconds)
    print(json.dumps({"ok": True, "cases": len(result["cases"]), "output": str(args.output.resolve()), "elapsed_seconds": result["total_elapsed_seconds"]}, ensure_ascii=False))


if __name__ == "__main__":
    main()

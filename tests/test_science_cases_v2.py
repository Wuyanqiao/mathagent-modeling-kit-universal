"""Small, deterministic offline scenarios with independent numeric checks.

These are synthetic regression fixtures, not actual contestant results.
"""
from __future__ import annotations

import json
from pathlib import Path
import shutil
import sys

import numpy as np
import pandas as pd
import pytest
from scipy.integrate import solve_ivp
from scipy.stats import t

from kit_test_support import KIT_ROOT
from mathagent_kit import evidence, experiments

for root in (KIT_ROOT / "vendor", KIT_ROOT / "vendor/shared-scripts"):
    if str(root) not in sys.path:
        sys.path.insert(0, str(root))

from algorithms import did_twfe, entropy_weights, topsis_score
from math_sanity_check import run_math_sanity


def _write(ws, rel, data):
    path = ws / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, allow_nan=False), encoding="utf-8")


def test_mixed_objective_evaluation_rank_and_weight_guard(tmp_path):
    matrix = [[10, 2], [7, 5], [4, 8]]
    direction = ["benefit", "cost"]
    weights = entropy_weights(matrix, direction)["weights"]
    result = topsis_score(matrix, weights, direction)
    assert weights == pytest.approx([.5, .5])
    assert result["scores"] == pytest.approx([1, .5, 0])
    assert result["ranks"] == [1, 2, 3]
    with pytest.raises(ValueError):
        topsis_score(matrix, weights, ["cost"])
    _write(tmp_path, "MATH_SANITY_SPEC.json", {"invariants": [
        {"kind": "sum_to", "key": "weights", "target": 1},
        {"kind": "bounds", "key": "scores", "min": 0, "max": 1},
    ]})
    _write(tmp_path, "figures/all_results.json", dict(result, weights=weights))
    assert run_math_sanity(tmp_path)["status"] == "pass"
    _write(tmp_path, "figures/all_results.json", dict(result, weights=[.6, .6]))
    assert run_math_sanity(tmp_path)["status"] == "fail"


def test_three_fold_classification_and_leakage_guard(tmp_path):
    from sklearn.dummy import DummyClassifier
    from sklearn.linear_model import LogisticRegression
    from sklearn.metrics import accuracy_score
    from sklearn.model_selection import StratifiedKFold
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler

    x = np.r_[np.arange(-12, -3), np.arange(4, 13)][:, None]
    y = (x[:, 0] > 0).astype(int)
    _write(tmp_path, ".mh/writing_spec.json", {"intake": {"confirmed": True}})
    _write(tmp_path, "inputs.json", {"x": x.tolist(), "y": y.tolist()})
    shutil.copy2(Path(__file__), tmp_path / "experiment.py")
    folds = StratifiedKFold(n_splits=3, shuffle=True, random_state=23)
    heldout = []
    for k, (train, test) in enumerate(folds.split(x, y), start=1):
        heldout.extend(test)
        predictions = {}
        for role, estimator in (("baseline", DummyClassifier(strategy="prior")),
                                ("candidate", make_pipeline(StandardScaler(), LogisticRegression()))):
            pred = estimator.fit(x[train], y[train]).predict(x[test])
            run_id = f"{role}_{k}"
            predictions[run_id] = pred.tolist()
            assert experiments.log_experiment(
                tmp_path, str(k), role, type(estimator).__name__, {"accuracy": float(accuracy_score(y[test], pred))},
                seed=23, run_id=run_id, code_file="experiment.py", data_file="inputs.json",
            )["ok"]
        path = f"fold_{k}.json"
        validation = {"actual": y[test].tolist(), "train_ids": train.tolist(),
                      "test_ids": test.tolist(), "predictions": predictions}
        _write(tmp_path, path, validation)
        request = {"id": f"fold{k}", "subproblem": str(k), "metric": "accuracy", "lower_is_better": False,
                   "baseline": f"baseline_{k}", "candidates": [f"candidate_{k}"], "validation": path}
        comparison = evidence.run(tmp_path, "compare", request)
        assert comparison["ok"], comparison
        result = comparison["record"]["details"]
        assert result["winner"] == f"candidate_{k}"
        assert result["runs"][result["winner"]]["improvement"] == pytest.approx(.5)
        _write(tmp_path, "leaky.json", dict(validation, train_ids=[*train.tolist(), int(test[0])]))
        blocked = evidence.run(tmp_path, "compare", dict(request, id="leak", validation="leaky.json"))
        assert not blocked["ok"] and "overlap" in blocked["error"]
    assert sorted(heldout) == list(range(len(y)))
    assert evidence.run(tmp_path, "audit", {})["count"] == 3


def test_statistical_effect_against_known_null_and_local_provenance(tmp_path):
    # Balanced panel with an orthogonal residual term and a known treatment effect.
    def panel(effect):
        return pd.DataFrame([
            dict(unit=u, period=p, treated=int(u < 4), post=int(p >= 2),
                 outcome=30 + 2 * u + p + effect * (u < 4 and p >= 2) + .1 * (-1) ** (u + p))
            for u in range(8) for p in range(4)
        ])

    kwargs = dict(y_col="outcome", unit_col="unit", time_col="period", treat_col="treated", post_col="post")
    df = panel(2.5)
    result = did_twfe(df, **kwargs)
    means = df.groupby(["treated", "post"]).outcome.mean()
    contrast = means[1, 1] - means[1, 0] - (means[0, 1] - means[0, 0])
    assert result["att"] == pytest.approx(contrast)
    assert contrast == pytest.approx(2.5)
    assert result["ci_95"][0] < 2.5 < result["ci_95"][1]
    # 32 observations minus intercept, treatment interaction, 7 unit and 3 period effects.
    assert result["p_value"] == pytest.approx(2 * t.sf(abs(result["t_stat"]), 20), abs=1e-6)
    assert result["significant_05"] and not did_twfe(panel(0), **kwargs)["significant_05"]
    _write(tmp_path, ".mh/writing_spec.json", {"intake": {"confirmed": True}})
    df.to_csv(tmp_path / "data.csv", index=False)
    _write(tmp_path, "did.json", result)
    assert evidence.run(tmp_path, "artifact", {"id": "panel", "kind": "raw", "path": "data.csv"})["ok"]
    assert evidence.run(tmp_path, "artifact", {"id": "did", "kind": "result",
                                              "path": "did.json", "depends_on": ["panel"]})["ok"]
    panel(0).to_csv(tmp_path / "data.csv", index=False)
    assert evidence.run(tmp_path, "audit")["stale"] == ["panel", "did"]


def test_two_tanks_mass_conservation_and_dimensional_rejection(tmp_path):
    rate, initial = 0.25, 9.0
    t_grid = np.arange(5)
    sol = solve_ivp(lambda _, y: [-rate * y[0], rate * y[0]], (0, 4), [initial, 0.0],
                    t_eval=t_grid, atol=1e-11, rtol=1e-10)
    assert sol.success
    np.testing.assert_allclose(sol.y[0], initial * np.exp(-rate * t_grid), rtol=1e-8)
    np.testing.assert_allclose(sol.y.sum(axis=0), initial, atol=1e-10)
    spec = {"units": {"mass": "kg", "flow": "kg/s", "duration": "s"},
            "equations": ["mass = flow * duration"],
            "invariants": [{"kind": "conservation", "lhs_keys": ["initial"],
                            "rhs_keys": ["left", "right"], "tol": 1e-8}]}
    final = {"initial": initial, "left": float(sol.y[0, -1]), "right": float(sol.y[1, -1])}
    _write(tmp_path, "MATH_SANITY_SPEC.json", spec)
    _write(tmp_path, "figures/all_results.json", final)
    assert run_math_sanity(tmp_path)["status"] == "pass"
    _write(tmp_path, "MATH_SANITY_SPEC.json", dict(spec, equations=["mass = flow / duration"]))
    _write(tmp_path, "figures/all_results.json", dict(final, right=final["right"] + .1))
    rejected = run_math_sanity(tmp_path)
    assert not rejected["ok"] and rejected["dimensional_errors"] and rejected["invariant_violations"]

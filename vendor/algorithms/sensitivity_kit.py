"""Verified sensitivity analysis & uncertainty quantification toolkit (pure NumPy/SciPy).

Includes:
  - oat_tornado_analysis (sorted +/- delta local elasticity for tornado plots)
  - sobol_saltelli_indices (Saltelli QMC Sobol first-order S1 & total-order ST global sensitivity)
  - monte_carlo_robustness (joint perturbation propagation with VaR, CVaR & constraint satisfaction rate)
"""

from __future__ import annotations

from typing import Any, Callable, Mapping, Sequence

import numpy as np
from scipy.stats import qmc


def oat_tornado_analysis(
    eval_fn: Callable[[dict[str, float]], float],
    base_params: Mapping[str, float],
    *,
    rel_delta: float = 0.15,
) -> dict[str, Any]:
    """One-at-a-time +/- rel_delta parameter sensitivity sorted descending by total swing."""
    base = {str(k): float(v) for k, v in base_params.items()}
    y0 = float(eval_fn(dict(base)))
    rows: list[dict[str, Any]] = []
    for k, v in base.items():
        p_lo = dict(base)
        p_hi = dict(base)
        p_lo[k] = v * (1.0 - rel_delta)
        p_hi[k] = v * (1.0 + rel_delta)
        y_lo = float(eval_fn(p_lo))
        y_hi = float(eval_fn(p_hi))
        d_lo_pct = ((y_lo - y0) / abs(y0) * 100.0) if abs(y0) > 1e-12 else (y_lo - y0)
        d_hi_pct = ((y_hi - y0) / abs(y0) * 100.0) if abs(y0) > 1e-12 else (y_hi - y0)
        rows.append({
            "parameter": k,
            "base_value": round(v, 6),
            "y_low": round(y_lo, 6),
            "y_high": round(y_hi, 6),
            "delta_low_pct": round(d_lo_pct, 4),
            "delta_high_pct": round(d_hi_pct, 4),
            "swing_abs": round(abs(y_hi - y_lo), 6),
        })
    rows.sort(key=lambda r: -r["swing_abs"])
    return {
        "base_output": round(y0, 6),
        "rel_delta": rel_delta,
        "ranked_parameters": rows,
    }


def sobol_saltelli_indices(
    eval_fn: Callable[[np.ndarray], np.ndarray],
    param_names: Sequence[str],
    bounds: Sequence[tuple[float, float]],
    *,
    n_base: int = 256,
    seed: int = 42,
) -> dict[str, Any]:
    """Compute Sobol first-order (S1) and total-order (ST) global sensitivity indices via Saltelli QMC."""
    d = len(param_names)
    if d != len(bounds) or d < 1:
        raise ValueError("param_names and bounds must have identical non-zero length")
    lo = np.array([b[0] for b in bounds], dtype=float)
    hi = np.array([b[1] for b in bounds], dtype=float)

    # Round n_base up to power of 2 for balanced Sobol low-discrepancy sequence
    m = max(6, int(np.ceil(np.log2(max(64, int(n_base))))))
    sampler = qmc.Sobol(d=2 * d, scramble=True, seed=int(seed))
    U = sampler.random_base2(m=m)
    A = lo + U[:, :d] * (hi - lo)
    B = lo + U[:, d:] * (hi - lo)

    yA = np.asarray(eval_fn(A), dtype=float).ravel()
    yB = np.asarray(eval_fn(B), dtype=float).ravel()
    y_all = np.concatenate([yA, yB])
    var_y = float(np.var(y_all, ddof=1))
    if var_y <= 1e-15:
        return {
            "ok": True,
            "n_base": int(A.shape[0]),
            "variance": 0.0,
            "indices": [{"parameter": nm, "S1": 0.0, "ST": 0.0, "interaction": 0.0} for nm in param_names],
        }

    indices: list[dict[str, Any]] = []
    for i, nm in enumerate(param_names):
        AB_i = A.copy()
        AB_i[:, i] = B[:, i]
        yAB_i = np.asarray(eval_fn(AB_i), dtype=float).ravel()
        # Jansen / Saltelli estimators
        s1 = float(np.mean(yB * (yAB_i - yA)) / var_y)
        st = float(0.5 * np.mean((yA - yAB_i) ** 2) / var_y)
        indices.append({
            "parameter": str(nm),
            "S1": round(s1, 4),
            "ST": round(st, 4),
            "interaction": round(max(0.0, st - s1), 4),
        })
    indices.sort(key=lambda r: -r["ST"])
    return {
        "ok": True,
        "n_base": int(A.shape[0]),
        "variance": round(var_y, 6),
        "indices": indices,
    }


def monte_carlo_robustness(
    eval_fn: Callable[[dict[str, float]], tuple[float, bool] | float],
    param_specs: Mapping[str, tuple[float, float]],
    *,
    n_samples: int = 500,
    seed: int = 42,
    alpha: float = 0.05,
) -> dict[str, Any]:
    """Propagate Gaussian parameter perturbations (mean, std) and compute CI, VaR, CVaR & feasibility rate."""
    rng = np.random.default_rng(int(seed))
    vals: list[float] = []
    feas: list[bool] = []
    keys = list(param_specs.keys())
    for _ in range(max(20, int(n_samples))):
        sample = {k: float(rng.normal(param_specs[k][0], param_specs[k][1])) for k in keys}
        out = eval_fn(sample)
        if isinstance(out, tuple):
            vals.append(float(out[0]))
            feas.append(bool(out[1]))
        else:
            vals.append(float(out))
            feas.append(True)
    arr = np.asarray(vals, dtype=float)
    q025, q50, q975 = np.percentile(arr, [2.5, 50.0, 97.5])
    var_95 = float(np.quantile(arr, 1.0 - alpha))
    tail = arr[arr >= var_95]
    cvar_95 = float(np.mean(tail)) if len(tail) else var_95
    return {
        "n_samples": int(len(arr)),
        "mean": round(float(np.mean(arr)), 6),
        "std": round(float(np.std(arr, ddof=1)), 6),
        "median": round(float(q50), 6),
        "ci_95": [round(float(q025), 6), round(float(q975), 6)],
        "var_upper": round(var_95, 6),
        "cvar_upper": round(cvar_95, 6),
        "feasibility_rate": round(float(np.mean(feas)), 4),
    }

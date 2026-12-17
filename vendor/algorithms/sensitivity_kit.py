"""Verified sensitivity analysis & uncertainty quantification toolkit (pure NumPy/SciPy).

Includes:
  - oat_tornado_analysis (sorted +/- delta local elasticity for tornado plots)
  - sobol_saltelli_indices (Saltelli QMC Sobol first-order S1 & total-order ST global sensitivity)
  - monte_carlo_robustness (joint perturbation propagation with VaR, CVaR & constraint satisfaction rate)
"""

from __future__ import annotations

import warnings
from typing import Any, Callable, Mapping, Sequence

import numpy as np
from scipy.stats import qmc


def _finite(value: float, label: str) -> float:
    if np.iscomplexobj(value):
        raise ValueError(f"{label} must be real")
    x = float(value)
    if not np.isfinite(x):
        raise ValueError(f"{label} must be finite")
    return x


def _interval(pair: Sequence[float], name: str) -> tuple[float, float]:
    lo, hi = (_finite(v, name) for v in pair)
    if lo >= hi:
        raise ValueError(f"{name}: bounds require low < high")
    return lo, hi


def oat_tornado_analysis(
    eval_fn: Callable[[dict[str, float]], float],
    base_params: Mapping[str, float],
    *,
    rel_delta: float = 0.15,
    abs_delta: Mapping[str, float] | None = None,
    bounds: Mapping[str, tuple[float, float]] | None = None,
) -> dict[str, Any]:
    """Rank one-at-a-time swings. For zero baselines supply abs_delta or explicit bounds.

    bounds gives the two actual trial points, e.g. {"switch": (0, 1)}.
    Percentage changes are undefined for zero output, so use delta_low/high_abs.
    """
    base = {str(k): _finite(v, str(k)) for k, v in base_params.items()}
    abs_delta, bounds = abs_delta or {}, bounds or {}
    if (abs_delta.keys() | bounds.keys()) - base.keys() or abs_delta.keys() & bounds.keys():
        raise ValueError("abs_delta and bounds must name distinct base parameters")
    rel_delta = _finite(rel_delta, "rel_delta")
    if rel_delta <= 0:
        raise ValueError("rel_delta must be positive")
    trials = {}
    for k, v in base.items():
        if k in bounds:
            lo, hi = _interval(bounds[k], k)
            if not lo <= v <= hi:
                raise ValueError(f"{k}: base value must be inside bounds")
        else:
            step = _finite(abs_delta.get(k, abs(v) * rel_delta), k)
            if step <= 0:
                raise ValueError(f"{k}: a positive abs_delta or explicit bounds is required for a zero baseline")
            lo, hi = _interval((v - step, v + step), k)
        trials[k] = lo, hi
    y0 = _finite(eval_fn(dict(base)), "base output")
    rows: list[dict[str, Any]] = []
    for k, v in base.items():
        p_lo = dict(base)
        p_hi = dict(base)
        lo, hi = trials[k]
        p_lo[k], p_hi[k] = lo, hi
        y_lo = _finite(eval_fn(p_lo), f"{k} low output")
        y_hi = _finite(eval_fn(p_hi), f"{k} high output")
        rows.append({
            "parameter": k,
            "base_value": v,
            "value_low": lo, "value_high": hi,
            "y_low": y_lo, "y_high": y_hi,
            "delta_low_abs": y_lo - y0, "delta_high_abs": y_hi - y0,
            "delta_low_pct": round((y_lo - y0) / abs(y0) * 100.0, 4) if y0 else None,
            "delta_high_pct": round((y_hi - y0) / abs(y0) * 100.0, 4) if y0 else None,
            "swing_abs": abs(y_hi - y_lo),
        })
    rows.sort(key=lambda r: -r["swing_abs"])
    return {
        "base_output": y0,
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
    if len(set(param_names)) != d:
        raise ValueError("param_names must be unique")
    lo, hi = np.asarray([_interval(b, name) for b, name in zip(bounds, param_names)]).T

    # Round n_base up to power of 2 for balanced Sobol low-discrepancy sequence
    m = max(6, int(np.ceil(np.log2(max(64, int(n_base))))))
    sampler = qmc.Sobol(d=2 * d, scramble=True, seed=int(seed))
    U = sampler.random_base2(m=m)
    A = lo + U[:, :d] * (hi - lo)
    B = lo + U[:, d:] * (hi - lo)

    def evaluate(samples: np.ndarray) -> np.ndarray:
        values = np.asarray(eval_fn(samples))
        if np.iscomplexobj(values) or values.size != samples.shape[0] or not np.isfinite(values).all():
            raise ValueError("Sobol eval_fn must return one finite real value per sample")
        return values.astype(float).ravel()

    yA, yB = evaluate(A), evaluate(B)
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
        yAB_i = evaluate(AB_i)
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
    param_specs: Mapping[str, Mapping[str, Any] | tuple[float, float]],
    *,
    n_samples: int = 500,
    seed: int = 42,
    alpha: float = 0.05,
) -> dict[str, Any]:
    """Use {"dist":"uniform","low":0,"high":1} or {"dist":"normal","mean":1,"std":0.1}.

    Legacy pairs still mean (mean, std), never (low, high), and produce a warning.
    """
    if not 0 < alpha < 1 or not param_specs:
        raise ValueError("alpha must be in (0, 1) and param_specs must be nonempty")
    rng = np.random.default_rng(int(seed))
    samplers = {}
    for k, spec in param_specs.items():
        if not isinstance(spec, Mapping):
            warnings.warn(
                f"{k}: legacy Monte Carlo tuple means normal (mean, std). "
                "For bounded samples use {'dist':'uniform','low':lo,'high':hi}.",
                FutureWarning, stacklevel=2,
            )
            mean, std = spec
            spec = {"dist": "normal", "mean": mean, "std": std}
        dist = str(spec.get("dist", spec.get("distribution", ""))).lower()
        if dist == "normal" and "mean" in spec and "std" in spec:
            mean, std = _finite(spec["mean"], k), _finite(spec["std"], k)
            if std < 0:
                raise ValueError(f"{k}: normal std must be nonnegative. For bounds specify dist='uniform'.")
            samplers[k] = rng.normal, mean, std
        elif dist == "uniform" and "low" in spec and "high" in spec:
            lo, hi = _interval((spec["low"], spec["high"]), k)
            samplers[k] = rng.uniform, lo, hi
        else:
            raise ValueError(f"{k}: specify dist='normal' with mean,std or dist='uniform' with low,high")
    vals: list[float] = []
    feas: list[bool] = []
    for _ in range(max(20, int(n_samples))):
        sample = {k: float(draw(a, b)) for k, (draw, a, b) in samplers.items()}
        out = eval_fn(sample)
        if isinstance(out, tuple):
            vals.append(_finite(out[0], "Monte Carlo output"))
            feas.append(bool(out[1]))
        else:
            vals.append(_finite(out, "Monte Carlo output"))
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

"""Verified sensitivity analysis & uncertainty quantification toolkit (pure NumPy/SciPy).

Includes:
  - oat_tornado_analysis (sorted +/- delta local elasticity for tornado plots)
  - sobol_saltelli_indices (Saltelli QMC Sobol first-order S1 & total-order ST global sensitivity)
  - monte_carlo_robustness (joint perturbation propagation with VaR, CVaR & constraint satisfaction rate)
"""

from __future__ import annotations

import warnings
from fractions import Fraction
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
    if not base or len(base) != len(base_params):
        raise ValueError("use distinct, nonempty parameter names")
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
            "delta_low_pct": (y_lo - y0) / abs(y0) * 100.0 if y0 else None,
            "delta_high_pct": (y_hi - y0) / abs(y0) * 100.0 if y0 else None,
            "swing_abs": max(y_lo, y0, y_hi) - min(y_lo, y0, y_hi),
            "endpoint_change": y_hi - y_lo,
            "baseline_extreme": (y_lo - y0) * (y_hi - y0) > 0,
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
    replicates: int = 1,
) -> dict[str, Any]:
    """Compute Sobol first-order (S1) and total-order (ST) global sensitivity indices via Saltelli QMC."""
    d = len(param_names)
    if d != len(bounds) or d < 1:
        raise ValueError("param_names and bounds must have identical non-zero length")
    if len(set(param_names)) != d:
        raise ValueError("param_names must be unique")
    lo, hi = np.asarray([_interval(b, name) for b, name in zip(bounds, param_names)]).T

    if (type(n_base) is not int or n_base < 2 or n_base & (n_base - 1)
            or type(replicates) is not int or replicates <= 0):
        raise ValueError("choose a power-of-two n_base >= 2 and a positive replicate count")

    def evaluate(samples):
        values = np.asarray(eval_fn(samples.copy()))
        if (np.iscomplexobj(values) or values.shape != (n_base,)
                or not np.isfinite(values).all()):
            raise ValueError("Sobol eval_fn must return one finite real value per sample")
        return values.astype(float)

    # Keep the integration budget explicit. Independent scrambles estimate
    # sampling uncertainty, not the adequacy of the supplied parameter law.
    blocks, variances = [], []
    report = {"n_base": n_base, "replicates": replicates,
              "evaluations": 0, "law": "independent continuous uniforms"}
    for offset in range(replicates):
        sampler = qmc.Sobol(d=2 * d, scramble=True, seed=int(seed) + offset)
        U = sampler.random_base2(m=n_base.bit_length() - 1)
        A = lo + U[:, :d] * (hi - lo)
        B = lo + U[:, d:] * (hi - lo)
        yA, yB = evaluate(A), evaluate(B)
        report["evaluations"] += 2 * n_base
        reference = yA[0]
        output = np.concatenate([yA - reference, yB - reference])
        var = float(np.var(output, ddof=1))
        if not np.isfinite(var) or var <= 0:
            return dict(report, ok=False, variance=var if np.isfinite(var) else None,
                        indices=[], warning="indices undefined at zero or unrepresentable variance")
        variances.append(var)
        centered_b = (yB - reference) - np.mean(output)
        index = []
        for i in range(d):
            hybrid = A.copy()
            hybrid[:, i] = B[:, i]
            difference = evaluate(hybrid) - yA
            report["evaluations"] += n_base
            first = float(np.mean(centered_b * difference) / var)
            total = float(.5 * np.mean(difference ** 2) / var)
            index.append((first, total, total - first))
        blocks.append(index)
    values = np.asarray(blocks)
    if not np.isfinite(values).all():
        raise ValueError("nonfinite indices, rescale the response")
    indices, unstable = [], False
    for i, name in enumerate(param_names):
        row = values[:, i, :]
        means = row.mean(axis=0)
        # Keep negative estimates visible to diagnose a coarse design.
        unstable |= bool(min(means) < 0 or max(means) > 1)
        indices.append(dict(parameter=str(name), S1=float(means[0]), ST=float(means[1]),
                            interaction=float(means[2]),
                            scramble_se=(dict(zip(("S1", "ST", "interaction"),
                                (row.std(axis=0, ddof=1) / np.sqrt(replicates)).tolist()))
                                if replicates > 1 else None)))
    return dict(report, ok=True, variance=float(np.mean(variances)),
                indices=sorted(indices, key=lambda r: -r["ST"]),
                warning="finite sample outside theoretical bounds. Check convergence" if unstable else None)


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
    if type(n_samples) is not int or n_samples < 2:
        raise ValueError("n_samples must be an integer >= 2")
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
    for _ in range(n_samples):
        sample = {k: float(draw(a, b)) for k, (draw, a, b) in samplers.items()}
        out = eval_fn(sample)
        if (vals and bool(feas) != isinstance(out, tuple)):
            raise ValueError("inconsistent feasibility return type across draws")
        if isinstance(out, tuple):
            if len(out) != 2 or not isinstance(out[1], (bool, np.bool_)):
                raise ValueError("explicit boolean feasibility indicator required")
            vals.append(_finite(out[0], "Monte Carlo output"))
            feas.append(bool(out[1]))
        else:
            vals.append(_finite(out, "Monte Carlo output"))

    arr = np.asarray(vals, dtype=float)
    q025, q50, q975 = np.percentile(arr, [2.5, 50.0, 97.5])
    # The upper tail occupies exactly alpha of the empirical probability
    # mass, including a fractional contribution at ties in the VaR atom.
    mass = Fraction(str(alpha)) * len(arr)
    ordered = np.sort(arr)[::-1]
    k = int(mass)
    var = float(ordered[k])
    tail_mean = float(var + np.sum(ordered[:k] - var) / float(mass))
    return {
        "n_samples": int(len(arr)),
        "mean": float(np.mean(arr)), "std": float(np.std(arr, ddof=1)),
        "median": float(q50), "ci_95": [float(q025), float(q975)],
        "var_upper": var, "cvar_upper": tail_mean,
        "tail_mass": float(alpha), "feasibility_rate": float(np.mean(feas)) if feas else None,
        "scope": "independent inputs. ci_95 is a central simulation range, not a mean CI",
    }

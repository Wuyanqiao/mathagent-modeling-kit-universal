"""Checked initial-value calibration and parameter propagation for smooth ODEs."""

from __future__ import annotations

from typing import Any, Callable, Sequence

import numpy as np
from scipy.integrate import solve_ivp
from scipy.optimize import least_squares


def seir_model(
    t: float,
    y: Sequence[float],
    beta: float,
    sigma: float,
    gamma: float,
    N: float = 1.0,
) -> list[float]:
    """Canonical mass-conserving SEIR compartmental ODE right-hand side."""
    S, E, I, R = y
    dS = -beta * S * I / N
    dE = beta * S * I / N - sigma * E
    dI = sigma * E - gamma * I
    dR = gamma * I
    return [dS, dE, dI, dR]


def _vector(x, name):
    v = np.asarray(x, dtype=float)
    if v.ndim != 1 or not v.size or not np.isfinite(v).all():
        raise ValueError(f"{name}: a finite nonempty vector is required")
    return v


def _domain(times, initial, components):
    t, y = _vector(times, "time"), _vector(initial, "initial state")
    if t.size < 2 or not (np.diff(t) > 0).all():
        raise ValueError("need at least two distinct times, in increasing order")
    idx = np.asarray(components)
    if (idx.ndim != 1 or not idx.size or idx.dtype.kind not in "iu"
            or min(idx) < 0 or max(idx) >= y.size or len(set(idx)) != idx.size):
        raise ValueError("state component indices must be unique and in range")
    return t, y, idx


class _IntegrationError(ValueError):
    pass


def _trajectory(rhs, t, y, idx, theta, method, rtol):
    def checked(clock, state):
        dy = np.asarray(rhs(clock, state, theta), dtype=float)
        if dy.shape != y.shape:
            raise ValueError("derivative dimension does not match initial state")
        if not np.isfinite(dy).all():
            raise _IntegrationError("nonfinite derivative")
        return dy

    # Require physical units chosen to make the component error scales meaningful.
    output = solve_ivp(checked, (t[0], t[-1]), y, t_eval=t, method=method,
                       rtol=rtol, atol=rtol * np.maximum(1e-6, np.abs(y)) * .01)
    if (not output.success or np.shape(output.y) != (y.size, t.size)
            or not np.isfinite(output.y).all()):
        raise _IntegrationError(f"{method} incomplete trajectory: {output.message}")
    return output.y[idx, :].T


def fit_ode_parameters(
    rhs_fn: Callable[[float, np.ndarray, np.ndarray], Sequence[float]],
    t_obs: Sequence[float],
    y_obs: np.ndarray | Sequence[Sequence[float]],
    y0: Sequence[float],
    theta_init: Sequence[float],
    *,
    bounds: tuple[Sequence[float], Sequence[float]] = (-np.inf, np.inf),
    obs_indices: Sequence[int] | None = None,
    response_scale: Sequence[float] | None = None,
    parameter_scale: Sequence[float] | None = None,
    method: str = "RK45",
) -> dict[str, Any]:
    """Calibrate a smooth IVP with known y0 at t_obs[0].

    The first row checks the initial state and is excluded from inference.
    Use response_scale for errors with unequal physical units. Report local
    uncertainty only under independent errors of common variance after scaling.
    ok describes numerical convergence, not uniqueness or external validity.
    """
    obs = np.asarray(y_obs, dtype=float)
    if obs.ndim == 1:
        obs = obs[:, None]
    if obs.ndim != 2 or not np.isfinite(obs).all():
        raise ValueError("expected a finite observation matrix")
    t, y, idx = _domain(t_obs, y0, range(obs.shape[1]) if obs_indices is None else obs_indices)
    if obs.shape != (len(t), len(idx)):
        raise ValueError("observations must match times and observed state components")
    start = _vector(theta_init, "initial parameters")
    if method not in {"RK45", "BDF", "Radau", "DOP853"}:
        raise ValueError("choose RK45, DOP853, Radau or BDF")
    if idx.size > 1 and response_scale is None:
        raise ValueError("explicit response_scale required for multiple responses")
    scale = np.ones(idx.size) if response_scale is None else _vector(response_scale, "response_scale")
    units = (np.where(start != 0, np.abs(start), 1.) if parameter_scale is None
             else _vector(parameter_scale, "parameter_scale"))
    if (scale.shape != idx.shape or units.shape != start.shape or min(scale) <= 0
            or min(units) <= 0):
        raise ValueError("one positive scale per component or parameter required")
    lo, hi = [np.broadcast_to(np.asarray(b, dtype=float), start.shape) for b in bounds]
    if not ((lo < hi) & (lo <= start) & (start <= hi)).all():
        raise ValueError("invalid bounds or infeasible initial parameters")

    def simulate(z, verify=False):
        check_method = "Radau" if method in {"RK45", "DOP853", "BDF"} else "BDF"
        return _trajectory(rhs_fn, t, y, idx, z * units, check_method if verify else method,
                           2e-11 if verify else 1e-9)

    def residual(z):
        return ((simulate(z)[1:] - obs[1:]) / scale).ravel()

    opt = least_squares(residual, start / units, bounds=(lo / units, hi / units),
                        jac="3-point", max_nfev=400, gtol=1e-12, ftol=1e-11, xtol=1e-11)
    fitted, cross = simulate(opt.x), simulate(opt.x, True)
    delta = fitted - obs
    check = float(np.max(np.abs(fitted - cross) / (scale + np.abs(cross))))
    error = delta[1:] / scale
    sse = float(np.sum(error ** 2))
    df = int(error.size - len(start))
    _, singular, vt = np.linalg.svd(opt.jac, full_matrices=False)
    rank = int(np.sum(singular > max(singular[0], 1.) * 1e-7))
    reasons = []
    if rank < len(start):
        reasons.append("weak_or_dependent_sensitivity")
    if df <= 0:
        reasons.append("no_residual_degrees_of_freedom")
    if np.any(opt.active_mask) or np.any(
        np.minimum(opt.x - lo / units, hi / units - opt.x) <= 1e-6 * (1 + np.abs(opt.x))
    ):
        reasons.append("active_bound")
    if not opt.success:
        reasons.append("optimizer_failed")
    if check > 1e-6:
        reasons.append("integrators_disagree")
    if np.linalg.norm(error) <= max(np.linalg.norm(((fitted - cross) / scale)[1:]), 1e-13):
        reasons.append("error_at_numerical_floor")
    se, cov = None, None
    if not reasons:
        factor = units[:, None] * vt.T / singular
        covariance = (sse / df) * (factor @ factor.T)
        se, cov = np.sqrt(np.diag(covariance)).tolist(), covariance.tolist()
    by_state = []
    for k, component in enumerate(idx):
        v = obs[1:, k]
        tot = float(np.sum((v - np.mean(v)) ** 2))
        rss = float(np.sum(delta[1:, k] ** 2))
        by_state.append({"component": int(component), "rmse": float(np.sqrt(rss / len(v))),
                         "r2": 1 - rss / tot if np.ptp(v) > 0 and tot > 0 else None,
                         "initial_mismatch": float(delta[0, k])})
    return {
        "ok": bool(opt.success and check <= 1e-6),
        "theta": (opt.x * units).tolist(), "theta_se": se, "local_covariance": cov,
        "rmse": by_state[0]["rmse"] if idx.size == 1 else None,
        "r2": by_state[0]["r2"] if idx.size == 1 else None,
        "scaled_rmse": float(np.sqrt(sse / error.size)),
        "by_state": by_state, "fitted": fitted.tolist(), "nfev": int(opt.nfev),
        "diagnostics": {"scaled_jacobian_rank": rank, "singular_values": singular.tolist(),
                        "df": df, "se_withheld": reasons, "scaled_integration_gap": check,
                        "response_scale": scale.tolist(), "parameter_scale": units.tolist(),
                        "message": opt.message, "fixed_initial_row": True,
                        "scope": "local, independent errors in scaled units. No global uniqueness test"},
    }


def mc_ode_uncertainty(
    rhs_fn: Callable[[float, np.ndarray, np.ndarray], Sequence[float]],
    t_eval: Sequence[float],
    y0: Sequence[float],
    theta_mean: Sequence[float],
    theta_std: Sequence[float] | None = None,
    *,
    covariance: Sequence[Sequence[float]] | None = None,
    obs_index: int = 0,
    n_samples: int = 200,
    seed: int = 42,
    clip_min: float | None = None,
) -> dict[str, Any]:
    """Pointwise ensemble quantiles under a declared Gaussian parameter law.

    These are neither simultaneous bands nor intervals for noisy observations.
    Failed draws are identified. Nonempty bands then describe survivors only.
    An explicit floor puts mass on the floor, not a truncated Gaussian.
    """
    t, y, idx = _domain(t_eval, y0, [obs_index])
    mu = _vector(theta_mean, "parameter mean")
    if isinstance(n_samples, bool) or not isinstance(n_samples, (int, np.integer)) or n_samples < 1:
        raise ValueError("positive integer n_samples required")
    if clip_min is not None and not np.isfinite(clip_min):
        raise ValueError("floor must be finite")
    rng = np.random.default_rng(seed)
    if (theta_std is None) == (covariance is None):
        raise ValueError("provide either standard deviations or a covariance matrix")
    if covariance is None:
        sd = _vector(theta_std, "parameter standard deviations")
        if sd.shape != mu.shape or np.any(sd < 0):
            raise ValueError("standard deviations must match parameters and be nonnegative")
        draws = rng.normal(mu, sd, size=(n_samples, len(mu)))
    else:
        cov = np.asarray(covariance, dtype=float)
        if (cov.shape != (mu.size, mu.size) or not np.isfinite(cov).all()
                or not np.allclose(cov, cov.T, rtol=1e-10, atol=0)
                or np.min(np.diag(cov)) < 0
                or np.min(np.linalg.eigvalsh(cov)) < -1e-12 * np.max(np.abs(cov))):
            raise ValueError("invalid parameter covariance")
        draws = rng.multivariate_normal(mu, cov, size=n_samples, check_valid="raise")
    clipped = 0
    if clip_min is not None:
        clipped = int(np.count_nonzero((draws < clip_min).any(axis=1)))
        draws = np.maximum(draws, clip_min)
    paths, failures = [], []
    for i, theta in enumerate(draws):
        try:
            paths.append(_trajectory(rhs_fn, t, y, idx, theta, "RK45", 1e-8)[:, 0])
        except (_IntegrationError, FloatingPointError, OverflowError) as exc:
            failures.append({"draw": i, "error": str(exc)})
    quantiles = (np.percentile(paths, [5, 25, 50, 75, 95], axis=0).tolist()
                 if paths else [None] * 5)
    return {
        "ok": not failures, "valid_runs": len(paths), "requested_runs": int(n_samples),
        "failed": failures, "clipped_runs": clipped, "t": t.tolist(),
        "scope": "pointwise parameter propagation" + (" conditional on successful integration" if failures else ""),
        **dict(zip(("q05", "q25", "q50", "q75", "q95"), quantiles)),
    }

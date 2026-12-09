"""Verified ODE dynamical modeling, nonlinear parameter calibration & Monte Carlo uncertainty."""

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


def fit_ode_parameters(
    rhs_fn: Callable[[float, np.ndarray, np.ndarray], Sequence[float]],
    t_obs: Sequence[float],
    y_obs: np.ndarray | Sequence[Sequence[float]],
    y0: Sequence[float],
    theta_init: Sequence[float],
    *,
    bounds: tuple[Sequence[float], Sequence[float]] = (-np.inf, np.inf),
    obs_indices: Sequence[int] | None = None,
) -> dict[str, Any]:
    """Calibrate ODE parameters via RK45 + bounded Trust-Region least squares with Jacobian SE."""
    t_arr = np.asarray(t_obs, dtype=float)
    y_arr = np.asarray(y_obs, dtype=float)
    if y_arr.ndim == 1:
        y_arr = y_arr[:, None]
    y0_arr = np.asarray(y0, dtype=float)
    idx = list(obs_indices) if obs_indices is not None else list(range(y_arr.shape[1]))

    def _sim(theta: np.ndarray) -> np.ndarray:
        sol = solve_ivp(
            lambda t, y: rhs_fn(t, y, theta),
            (float(t_arr[0]), float(t_arr[-1])),
            y0_arr,
            t_eval=t_arr,
            method="RK45",
            rtol=1e-6,
            atol=1e-8,
        )
        if not sol.success or sol.y.shape[1] != len(t_arr):
            return np.full_like(y_arr, 1e6)
        return sol.y[idx, :].T

    def _resid(theta: np.ndarray) -> np.ndarray:
        return (_sim(theta) - y_arr).ravel()

    opt = least_squares(_resid, np.asarray(theta_init, dtype=float), bounds=bounds, max_nfev=400)
    pred = _sim(opt.x)
    err = pred - y_arr
    rmse = float(np.sqrt(np.mean(err ** 2)))
    ss_tot = float(np.sum((y_arr - np.mean(y_arr)) ** 2))
    r2 = 1.0 - float(np.sum(err ** 2)) / ss_tot if ss_tot > 1e-12 else 0.0

    # Approximate parameter standard errors from Jacobian J^T J
    n_obs = err.size
    p = len(opt.x)
    dof = max(1, n_obs - p)
    s2 = float(np.sum(err ** 2)) / dof
    try:
        cov = np.linalg.pinv(opt.jac.T @ opt.jac) * s2
        se = np.sqrt(np.maximum(0.0, np.diag(cov)))
    except Exception:
        se = np.zeros(p)

    return {
        "ok": bool(opt.success),
        "theta": [round(float(v), 6) for v in opt.x],
        "theta_se": [round(float(v), 6) for v in se],
        "rmse": round(rmse, 6),
        "r2": round(r2, 6),
        "fitted": [[round(float(v), 6) for v in row] for row in pred],
        "nfev": int(opt.nfev),
    }


def mc_ode_uncertainty(
    rhs_fn: Callable[[float, np.ndarray, np.ndarray], Sequence[float]],
    t_eval: Sequence[float],
    y0: Sequence[float],
    theta_mean: Sequence[float],
    theta_std: Sequence[float],
    *,
    obs_index: int = 0,
    n_samples: int = 200,
    seed: int = 42,
    clip_min: float | None = 0.0,
) -> dict[str, Any]:
    """Propagate parameter uncertainty through an ODE system to obtain q05/q25/q50/q75/q95 bands."""
    rng = np.random.default_rng(int(seed))
    t_arr = np.asarray(t_eval, dtype=float)
    y0_arr = np.asarray(y0, dtype=float)
    mu = np.asarray(theta_mean, dtype=float)
    sd = np.asarray(theta_std, dtype=float)

    trajs: list[np.ndarray] = []
    for _ in range(max(10, int(n_samples))):
        th = rng.normal(mu, sd)
        if clip_min is not None:
            th = np.maximum(th, clip_min)
        sol = solve_ivp(
            lambda t, y, _th=th: rhs_fn(t, y, _th),
            (float(t_arr[0]), float(t_arr[-1])),
            y0_arr,
            t_eval=t_arr,
            method="RK45",
        )
        if sol.success and sol.y.shape[1] == len(t_arr):
            trajs.append(sol.y[obs_index])

    if not trajs:
        return {"ok": False, "valid_runs": 0}
    ens = np.vstack(trajs)
    qs = np.percentile(ens, [5, 25, 50, 75, 95], axis=0)
    return {
        "ok": True,
        "valid_runs": int(len(trajs)),
        "t": [round(float(v), 6) for v in t_arr],
        "q05": [round(float(v), 6) for v in qs[0]],
        "q25": [round(float(v), 6) for v in qs[1]],
        "q50": [round(float(v), 6) for v in qs[2]],
        "q75": [round(float(v), 6) for v in qs[3]],
        "q95": [round(float(v), 6) for v in qs[4]],
    }

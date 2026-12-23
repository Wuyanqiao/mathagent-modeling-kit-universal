"""Verified forecasting, leak-free time-series CV, conformal intervals & residual diagnostics."""

from __future__ import annotations

import math
from typing import Any, Callable, Sequence

import numpy as np
from scipy.stats import shapiro


def gm11_forecast(series: Sequence[float], steps: int = 3) -> dict[str, Any]:
    """Grey GM(1,1) small-sample forecaster with stage-ratio, posterior-error C & small-error P."""
    if type(steps) is not int or not 0<=steps<=1_000_000:
        raise ValueError("Use a nonnegative integer horizon up to one million")
    if any(not isinstance(v,(int,float,np.integer,np.floating)) or isinstance(v,bool) for v in series):
        raise ValueError("Use real observations only")
    original = np.asarray(series, dtype=float)
    n = len(original)
    if original.ndim!=1 or not np.isfinite(original).all() or n < 4 or np.any(original <= 0):
        raise ValueError("GM(1,1) requires >= 4 strictly positive observations")
    unit = float(original.max())
    x0 = original / unit
    if not x0.min():
        raise ValueError("Series exceeds numeric scale, respecify the model")
    ratios = x0[:-1] / x0[1:]
    lo_bound = float(np.exp(-2.0 / (n + 1)))
    hi_bound = float(np.exp(2.0 / (n + 1)))
    stage_ratio_ok = bool(np.all((ratios >= lo_bound) & (ratios <= hi_bound)))

    x1 = np.cumsum(x0)
    z1 = 0.5 * (x1[:-1] + x1[1:])
    B = np.column_stack([-z1, np.ones(n - 1)])
    Y = x0[1:]
    params, _, rank, _ = np.linalg.lstsq(B, Y, rcond=None)
    if rank < 2:
        raise ValueError("Background values do not identify the grey coefficients")
    a, b = map(float,params)
    # Difference the analytic accumulated response algebraically. This avoids
    # subtracting b/a from nearly equal levels when growth is near zero.
    phi = -math.expm1(-a)/a if a != 0 else 1.
    with np.errstate(over="raise",invalid="raise"):
        inc = (b-a*x0[0])*phi*np.exp(-a*np.arange(n+steps-1))
        estimates=np.r_[original[0],inc*unit]
    fitted=estimates[:n]
    residual=x0-fitted/unit
    s1=float(np.std(x0,ddof=1))
    s2=float(np.std(residual,ddof=1))
    constant=original.max()==original.min()
    if constant:
        estimates.fill(original[0])
        residual.fill(0.)
        s2=0.
    C = None if constant or not s1 else s2/s1
    P = None if C is None else float(np.mean(abs(residual-residual.mean())<.6745*s1))
    grade = ("undefined" if C is None else "good" if C<=.35 and P>=.95
             else "qualified" if C<=.50 and P>=.80 else "marginal" if C<=.65 and P>=.70 else "poor")
    return {
        "a": a, "b": b*unit, "fitted": fitted.tolist(), "forecast": estimates[n:].tolist(),
        "mape_pct": float(np.mean(abs(residual)/x0)*100),
        "posterior_error_C": C, "small_error_prob_P": P, "grade": grade,
        "stage_ratio_ok": stage_ratio_ok, "stage_ratio_bounds": [lo_bound, hi_bound],
        "original_n":n, "forecast_status":"modelled",
        "dispersion":{"residual_sd":s2*unit,"sample_sd":s1*unit,"multiplier":.6745},
        "diagnostic_scope":"In-sample heuristic including the initial condition. "
                           "Forecasts are not independent measurements or resampling units.",
    }


def rolling_cv_evaluate(
    y: Sequence[float],
    fit_predict_fn: Callable[[np.ndarray, int], Sequence[float]],
    *,
    horizon: int = 1,
    initial_train: int = 20,
    step: int = 1,
) -> dict[str, Any]:
    """Strict leak-free expanding-window rolling origin time-series cross-validation."""
    arr = np.asarray(y, dtype=float)
    n = len(arr)
    if (arr.ndim!=1 or not np.isfinite(arr).all() or
            not all(type(v) is int and v>=1 for v in (horizon,initial_train,step))):
        raise ValueError("Use a complete scalar series and positive integer windows.")
    if n < initial_train + horizon:
        raise ValueError("Series too short for requested initial_train + horizon")
    y_true_all: list[float] = []
    y_pred_all: list[float] = []
    folds = 0
    for split in range(initial_train, n - horizon + 1, max(1, int(step))):
        train = arr[:split].copy()
        test = arr[split : split + horizon]
        pred = np.asarray(fit_predict_fn(train, horizon), dtype=float)
        if pred.shape!=(horizon,) or not np.isfinite(pred).all():
            raise ValueError('Every fold requires exactly horizon finite predictions')
        y_true_all.extend(test.tolist())
        y_pred_all.extend(pred.tolist())
        folds += 1

    yt = np.asarray(y_true_all, dtype=float)
    yp = np.asarray(y_pred_all, dtype=float)
    err = yt - yp
    rmse = float(np.sqrt(np.mean(err ** 2)))
    mae = float(np.mean(np.abs(err)))
    zero = int(np.sum(yt == 0))
    mape = float(np.mean(np.abs(err / yt)) * 100) if not zero else None
    den = np.abs(yt) + np.abs(yp)
    ratios = np.divide(np.abs(err), den, out=np.zeros_like(err), where=den > 0)
    ss_tot = float(np.sum((yt - np.mean(yt)) ** 2))
    columns = err.reshape(folds, horizon).T
    return {
        "folds": folds, "horizon": horizon, "rmse": rmse, "mae": mae,
        "mape_pct": mape, "zero_targets": zero,
        "smape_pct": float(200 * np.mean(ratios)),
        "r2": 1 - float(np.sum(err ** 2)) / ss_tot if np.ptp(yt) and ss_tot > 0 else None,
        "residuals": err.tolist(), "overlapping_targets": step < horizon and folds > 1,
        "by_horizon": [dict(h=i+1, rmse=float(np.sqrt(np.mean(e**2))),
                            mae=float(np.mean(np.abs(e))), n=len(e)) for i,e in enumerate(columns)],
    }


def conformal_prediction_interval(
    cal_true: Sequence[float],
    cal_pred: Sequence[float],
    test_pred: Sequence[float],
    *,
    alpha: float = 0.05,
    test_true: Sequence[float] | None = None,
) -> dict[str, Any]:
    """Split-conformal distribution-free prediction intervals with finite-sample correction."""
    ct = np.asarray(cal_true, dtype=float)
    cp = np.asarray(cal_pred, dtype=float)
    tp = np.asarray(test_pred, dtype=float)
    if (not 0 < alpha < 1 or ct.ndim!=1 or ct.shape!=cp.shape or tp.ndim!=1 or not len(tp)
            or not all(np.isfinite(z).all() for z in (ct,cp,tp))):
        raise ValueError("Use aligned finite vectors and 0 < alpha < 1")
    if test_true is not None:
        tt = np.asarray(test_true, dtype=float)
        if tt.shape != tp.shape or not np.isfinite(tt).all():
            raise ValueError("Require one finite observation per test forecast")
    scores = np.abs(ct - cp)
    n_cal = len(scores)
    if n_cal < 2:
        raise ValueError("Need at least 2 calibration residuals for conformal intervals")
    from fractions import Fraction
    rank = math.ceil((n_cal + 1) * (1 - Fraction(str(alpha))))
    if rank > n_cal:
        # A distribution-free finite width is unavailable at this resolution.
        # Null endpoints keep exported JSON free of Infinity.
        return {"alpha":alpha,"target_coverage":1-alpha,"half_width":None,
                "lower":[None]*len(tp),"upper":[None]*len(tp)}
    q = float(np.partition(scores,rank-1)[rank-1])
    lower = tp - q
    upper = tp + q
    out: dict[str, Any] = {
        "alpha": alpha,
        "target_coverage": 1.0 - alpha,
        "half_width": q,
        "lower": lower.tolist(),
        "upper": upper.tolist(),
    }
    if test_true is not None:
        cov = float(np.mean((tt >= lower) & (tt <= upper)))
        out["empirical_coverage"] = cov
    return out


def residual_diagnostics(residuals: Sequence[float]) -> dict[str, Any]:
    """Audit forecast/regression residuals: bias, Shapiro-Wilk normality, Durbin-Watson, lag-1 autocorr."""
    r = np.asarray(residuals, dtype=float)
    if r.ndim!=1 or r.size < 1 or not np.isfinite(r).all() or np.ptp(r)==0:
        raise ValueError('Require consecutive residuals of positive variance')
    n = len(r)
    if n < 4:
        raise ValueError("Need at least 4 finite residuals for diagnostics")
    mean_r = float(np.mean(r))
    std_r = float(np.std(r, ddof=1))
    # Avoid silently running a normality test on a convenient prefix.
    sw_stat, sw_p = map(float, shapiro(r)) if n <= 5000 else (None, None)
    centered = (r - mean_r) / std_r
    scaled = r / np.max(np.abs(r))
    dw = float(np.sum(np.diff(scaled) ** 2) / np.sum(scaled ** 2))
    acf1 = float((centered[:-1] @ centered[1:]) / (centered @ centered))
    return {
        "n": n, "mean": mean_r, "std": std_r,
        "shapiro_stat": sw_stat, "shapiro_p": sw_p, "shapiro_n": n if sw_p is not None else 0,
        "normal_pass": sw_p >= .05 if sw_p is not None else None,
        "durbin_watson": dw, "lag1_autocorr": acf1,
        "no_strong_autocorr": bool(abs(acf1) < 2.0 / np.sqrt(n)),
    }

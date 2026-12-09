"""Verified forecasting, leak-free time-series CV, conformal intervals & residual diagnostics."""

from __future__ import annotations

from typing import Any, Callable, Sequence

import numpy as np
from scipy.stats import shapiro


def gm11_forecast(series: Sequence[float], steps: int = 3) -> dict[str, Any]:
    """Grey GM(1,1) small-sample forecaster with stage-ratio, posterior-error C & small-error P."""
    x0 = np.asarray(series, dtype=float)
    n = len(x0)
    if n < 4 or np.any(x0 <= 0):
        raise ValueError("GM(1,1) requires >= 4 strictly positive observations")
    ratios = x0[:-1] / x0[1:]
    lo_bound = float(np.exp(-2.0 / (n + 1)))
    hi_bound = float(np.exp(2.0 / (n + 1)))
    stage_ratio_ok = bool(np.all((ratios >= lo_bound) & (ratios <= hi_bound)))

    x1 = np.cumsum(x0)
    z1 = 0.5 * (x1[:-1] + x1[1:])
    B = np.column_stack([-z1, np.ones(n - 1)])
    Y = x0[1:]
    params, *_ = np.linalg.lstsq(B, Y, rcond=None)
    a, b = float(params[0]), float(params[1])

    def _x1_hat(k: int) -> float:
        if abs(a) < 1e-10:
            return float(x0[0] + b * k)
        return float((x0[0] - b / a) * np.exp(-a * k) + b / a)

    total = n + max(0, int(steps))
    x1_pred = np.array([_x1_hat(k) for k in range(total)], dtype=float)
    x0_pred = np.empty(total, dtype=float)
    x0_pred[0] = x0[0]
    x0_pred[1:] = np.diff(x1_pred)

    fitted = x0_pred[:n]
    forecast = x0_pred[n:]
    resid = x0 - fitted
    s1 = float(np.std(x0, ddof=1))
    s2 = float(np.std(resid, ddof=1))
    C = s2 / max(s1, 1e-12)
    P = float(np.mean(np.abs(resid - np.mean(resid)) < 0.6745 * s1))
    mape = float(np.mean(np.abs(resid) / np.maximum(np.abs(x0), 1e-12)) * 100.0)
    grade = "good" if (C <= 0.35 and P >= 0.95) else ("qualified" if (C <= 0.50 and P >= 0.80) else ("marginal" if C <= 0.65 else "poor"))
    return {
        "a": round(a, 6),
        "b": round(b, 6),
        "fitted": [round(float(v), 6) for v in fitted],
        "forecast": [round(float(v), 6) for v in forecast],
        "mape_pct": round(mape, 4),
        "posterior_error_C": round(C, 4),
        "small_error_prob_P": round(P, 4),
        "grade": grade,
        "stage_ratio_ok": stage_ratio_ok,
        "stage_ratio_bounds": [round(lo_bound, 4), round(hi_bound, 4)],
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
    if n < initial_train + horizon:
        raise ValueError("Series too short for requested initial_train + horizon")
    y_true_all: list[float] = []
    y_pred_all: list[float] = []
    folds = 0
    for split in range(initial_train, n - horizon + 1, max(1, int(step))):
        train = arr[:split]
        test = arr[split : split + horizon]
        pred = np.asarray(fit_predict_fn(train, horizon), dtype=float)[:horizon]
        y_true_all.extend(test.tolist())
        y_pred_all.extend(pred.tolist())
        folds += 1

    yt = np.asarray(y_true_all, dtype=float)
    yp = np.asarray(y_pred_all, dtype=float)
    err = yt - yp
    rmse = float(np.sqrt(np.mean(err ** 2)))
    mae = float(np.mean(np.abs(err)))
    mape = float(np.mean(np.abs(err) / np.maximum(np.abs(yt), 1e-8)) * 100.0)
    smape = float(np.mean(2.0 * np.abs(err) / np.maximum(np.abs(yt) + np.abs(yp), 1e-8)) * 100.0)
    ss_tot = float(np.sum((yt - np.mean(yt)) ** 2))
    r2 = 1.0 - float(np.sum(err ** 2)) / ss_tot if ss_tot > 1e-12 else 0.0
    return {
        "folds": folds,
        "horizon": horizon,
        "rmse": round(rmse, 6),
        "mae": round(mae, 6),
        "mape_pct": round(mape, 4),
        "smape_pct": round(smape, 4),
        "r2": round(r2, 6),
        "residuals": [round(float(e), 6) for e in err],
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
    scores = np.abs(ct - cp)
    n_cal = len(scores)
    if n_cal < 2:
        raise ValueError("Need at least 2 calibration residuals for conformal intervals")
    q_level = min(1.0, np.ceil((n_cal + 1) * (1.0 - alpha)) / n_cal)
    q = float(np.quantile(scores, q_level, method="higher"))
    lower = tp - q
    upper = tp + q
    out: dict[str, Any] = {
        "alpha": alpha,
        "target_coverage": round(1.0 - alpha, 4),
        "half_width": round(q, 6),
        "lower": [round(float(v), 6) for v in lower],
        "upper": [round(float(v), 6) for v in upper],
    }
    if test_true is not None:
        tt = np.asarray(test_true, dtype=float)
        cov = float(np.mean((tt >= lower) & (tt <= upper)))
        out["empirical_coverage"] = round(cov, 4)
    return out


def residual_diagnostics(residuals: Sequence[float]) -> dict[str, Any]:
    """Audit forecast/regression residuals: bias, Shapiro-Wilk normality, Durbin-Watson, lag-1 autocorr."""
    r = np.asarray(residuals, dtype=float)
    r = r[np.isfinite(r)]
    n = len(r)
    if n < 4:
        raise ValueError("Need at least 4 finite residuals for diagnostics")
    mean_r = float(np.mean(r))
    std_r = float(np.std(r, ddof=1))
    sw_stat, sw_p = shapiro(r[:5000])
    dw = float(np.sum(np.diff(r) ** 2) / max(float(np.sum(r ** 2)), 1e-12))
    r0, r1 = r[:-1] - mean_r, r[1:] - mean_r
    denom = float(np.sqrt(np.sum(r0 ** 2) * np.sum(r1 ** 2)))
    acf1 = float(np.sum(r0 * r1) / denom) if denom > 1e-12 else 0.0
    return {
        "n": n,
        "mean": round(mean_r, 6),
        "std": round(std_r, 6),
        "shapiro_stat": round(float(sw_stat), 6),
        "shapiro_p": round(float(sw_p), 6),
        "normal_pass": bool(sw_p >= 0.05),
        "durbin_watson": round(dw, 4),
        "lag1_autocorr": round(acf1, 4),
        "no_strong_autocorr": bool(abs(acf1) < 2.0 / np.sqrt(n)),
    }

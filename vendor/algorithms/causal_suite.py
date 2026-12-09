"""Verified causal inference & empirical econometrics helpers (NumPy/SciPy/pandas/sklearn)."""

from __future__ import annotations

from typing import Any, Sequence

import numpy as np
import pandas as pd
from scipy.stats import norm, t as student_t


def _ols_hc3(X: np.ndarray, y: np.ndarray) -> tuple[np.ndarray, np.ndarray, float]:
    """OLS with HC3 heteroscedasticity-consistent standard errors."""
    n, k = X.shape
    XtX_inv = np.linalg.pinv(X.T @ X)
    beta = XtX_inv @ (X.T @ y)
    resid = y - X @ beta
    h = np.clip(np.sum((X @ XtX_inv) * X, axis=1), 0.0, 0.999)
    scale = (resid / (1.0 - h)) ** 2
    meat = (X * scale[:, None]).T @ X
    cov = XtX_inv @ meat @ XtX_inv
    se = np.sqrt(np.maximum(0.0, np.diag(cov)))
    ss_tot = float(np.sum((y - np.mean(y)) ** 2))
    r2 = 1.0 - float(np.sum(resid ** 2)) / ss_tot if ss_tot > 1e-12 else 0.0
    return beta, se, r2


def did_twfe(
    df: pd.DataFrame,
    *,
    y_col: str,
    unit_col: str,
    time_col: str,
    treat_col: str,
    post_col: str,
    controls: Sequence[str] | None = None,
) -> dict[str, Any]:
    """Two-Way Fixed Effects Difference-in-Differences with HC3 robust SE and 95% CI."""
    work = df.copy()
    work["_did"] = work[treat_col].astype(float) * work[post_col].astype(float)
    ctrl_cols = list(controls or [])
    u_dum = pd.get_dummies(work[unit_col], prefix="_u", drop_first=True, dtype=float)
    t_dum = pd.get_dummies(work[time_col], prefix="_t", drop_first=True, dtype=float)
    X_df = pd.concat(
        [pd.Series(1.0, index=work.index, name="_const"), work[["_did", *ctrl_cols]].astype(float), u_dum, t_dum],
        axis=1,
    )
    X = X_df.to_numpy(dtype=float)
    y = work[y_col].to_numpy(dtype=float)
    beta, se, r2 = _ols_hc3(X, y)
    att = float(beta[1])
    att_se = float(se[1])
    dof = max(1, len(y) - X.shape[1])
    t_stat = att / max(att_se, 1e-12)
    p_val = float(2.0 * (1.0 - student_t.cdf(abs(t_stat), df=dof)))
    ci_lo = att - 1.96 * att_se
    ci_hi = att + 1.96 * att_se
    return {
        "att": round(att, 6),
        "se": round(att_se, 6),
        "t_stat": round(t_stat, 4),
        "p_value": round(p_val, 6),
        "ci_95": [round(ci_lo, 6), round(ci_hi, 6)],
        "significant_05": bool(p_val < 0.05),
        "r2": round(r2, 6),
        "n_obs": int(len(y)),
    }


def parallel_trend_event_study(
    df: pd.DataFrame,
    *,
    y_col: str,
    unit_col: str,
    time_col: str,
    treat_col: str,
    event_time: int | float,
    window: tuple[int, int] = (-3, 3),
    ref_rel: int = -1,
) -> dict[str, Any]:
    """Event-study dynamic treatment effects relative to `ref_rel` (typically t = -1)."""
    work = df.copy()
    work["_rel"] = work[time_col].astype(float) - float(event_time)
    rel_vals = [int(k) for k in range(window[0], window[1] + 1) if k != ref_rel]
    rel_cols: list[str] = []
    for k in rel_vals:
        cname = f"_ev_{k}"
        work[cname] = ((work["_rel"] == k) & (work[treat_col].astype(float) > 0.5)).astype(float)
        rel_cols.append(cname)

    u_dum = pd.get_dummies(work[unit_col], prefix="_u", drop_first=True, dtype=float)
    t_dum = pd.get_dummies(work[time_col], prefix="_t", drop_first=True, dtype=float)
    X_df = pd.concat([pd.Series(1.0, index=work.index, name="_const"), work[rel_cols], u_dum, t_dum], axis=1)
    beta, se, _ = _ols_hc3(X_df.to_numpy(dtype=float), work[y_col].to_numpy(dtype=float))

    effects = []
    pre_pvals = []
    for idx, k in enumerate(rel_vals, start=1):
        b = float(beta[idx])
        s = float(se[idx])
        z = b / max(s, 1e-12)
        p = float(2.0 * (1.0 - norm.cdf(abs(z))))
        effects.append({
            "rel_time": k,
            "coef": round(b, 6),
            "se": round(s, 6),
            "ci_95": [round(b - 1.96 * s, 6), round(b + 1.96 * s, 6)],
            "p_value": round(p, 6),
        })
        if k < 0:
            pre_pvals.append(p)
    return {
        "ref_rel_time": ref_rel,
        "effects": effects,
        "parallel_trend_pass": bool(all(p >= 0.05 for p in pre_pvals)) if pre_pvals else True,
        "min_pre_p_value": round(min(pre_pvals), 6) if pre_pvals else None,
    }


def placebo_permutation_test(
    df: pd.DataFrame,
    *,
    y_col: str,
    unit_col: str,
    time_col: str,
    treat_col: str,
    post_col: str,
    n_iter: int = 200,
    seed: int = 42,
) -> dict[str, Any]:
    """Randomly permute treated units N times to test whether true DID ATT beats placebo noise."""
    rng = np.random.default_rng(int(seed))
    true_res = did_twfe(df, y_col=y_col, unit_col=unit_col, time_col=time_col, treat_col=treat_col, post_col=post_col)
    true_att = float(true_res["att"])

    unit_treat = df.groupby(unit_col)[treat_col].max()
    units = unit_treat.index.to_numpy()
    n_treated = int((unit_treat > 0.5).sum())
    fake_atts: list[float] = []
    work = df[[y_col, unit_col, time_col, post_col]].copy()
    for _ in range(max(20, int(n_iter))):
        chosen = set(rng.choice(units, size=n_treated, replace=False).tolist())
        work["_fake_t"] = work[unit_col].isin(chosen).astype(float)
        r = did_twfe(work, y_col=y_col, unit_col=unit_col, time_col=time_col, treat_col="_fake_t", post_col=post_col)
        fake_atts.append(float(r["att"]))

    arr = np.asarray(fake_atts, dtype=float)
    emp_p = float(np.mean(np.abs(arr) >= abs(true_att)))
    return {
        "true_att": round(true_att, 6),
        "placebo_mean": round(float(np.mean(arr)), 6),
        "placebo_std": round(float(np.std(arr, ddof=1)), 6),
        "empirical_p_value": round(emp_p, 4),
        "placebo_pass": bool(emp_p < 0.05),
        "n_iter": int(len(arr)),
    }


def psm_nearest_neighbor(
    df: pd.DataFrame,
    *,
    treat_col: str,
    covariates: Sequence[str],
    caliper: float = 0.05,
) -> dict[str, Any]:
    """1:1 nearest-neighbor propensity score matching with standardized mean difference (SMD) balance."""
    from sklearn.linear_model import LogisticRegression
    from sklearn.preprocessing import StandardScaler

    work = df.reset_index(drop=True).copy()
    X_raw = work[list(covariates)].to_numpy(dtype=float)
    t = (work[treat_col].to_numpy(dtype=float) > 0.5).astype(int)
    X_std = StandardScaler().fit_transform(X_raw)
    clf = LogisticRegression(max_iter=500).fit(X_std, t)
    ps = clf.predict_proba(X_std)[:, 1]
    work["_ps"] = ps

    tr_idx = np.where(t == 1)[0]
    ct_idx = np.where(t == 0)[0]
    matched_pairs: list[tuple[int, int]] = []
    used_ct: set[int] = set()
    for i in tr_idx:
        avail = [j for j in ct_idx if j not in used_ct]
        if not avail:
            break
        diffs = np.abs(ps[avail] - ps[i])
        best_pos = int(np.argmin(diffs))
        if float(diffs[best_pos]) <= caliper:
            j = avail[best_pos]
            used_ct.add(j)
            matched_pairs.append((int(i), int(j)))

    def _smd_map(indices_t: Sequence[int], indices_c: Sequence[int]) -> dict[str, float]:
        out: dict[str, float] = {}
        for col in covariates:
            vt = work.loc[list(indices_t), col].to_numpy(dtype=float)
            vc = work.loc[list(indices_c), col].to_numpy(dtype=float)
            pooled = float(np.sqrt(0.5 * (np.var(vt, ddof=1) + np.var(vc, ddof=1))))
            out[col] = round(abs(float(np.mean(vt) - np.mean(vc))) / max(pooled, 1e-12), 4)
        return out

    smd_before = _smd_map(tr_idx, ct_idx)
    if matched_pairs:
        m_tr = [p[0] for p in matched_pairs]
        m_ct = [p[1] for p in matched_pairs]
        smd_after = _smd_map(m_tr, m_ct)
    else:
        m_tr, m_ct, smd_after = [], [], {}

    return {
        "matched_pair_count": len(matched_pairs),
        "matched_indices": m_tr + m_ct,
        "smd_before": smd_before,
        "smd_after": smd_after,
        "balance_pass": bool(smd_after and all(v < 0.15 for v in smd_after.values())),
    }

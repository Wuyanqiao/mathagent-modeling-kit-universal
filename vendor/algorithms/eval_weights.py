"""Verified multi-criteria evaluation & weighting algorithms (pure NumPy/SciPy).

Includes:
  - normalize_matrix (benefit/cost/interval direction alignment + minmax/vector/zscore)
  - entropy_weights (EWM with numerical safety)
  - critic_weights (contrast intensity * conflict)
  - ahp_weights (principal eigenvector + exact Saaty RI & CR consistency test)
  - game_combine_weights (game-theoretic optimal combination with non-negativity projection)
  - topsis_score, rsr_rank, gra_score, dea_ccr_efficiency
"""

from __future__ import annotations

from typing import Any, Sequence

import numpy as np
from scipy.optimize import linprog
from scipy.stats import norm, rankdata, spearmanr

_SAATY_RI = {
    1: 0.0, 2: 0.0, 3: 0.58, 4: 0.90, 5: 1.12, 6: 1.24, 7: 1.32, 8: 1.41,
    9: 1.45, 10: 1.49, 11: 1.51, 12: 1.54, 13: 1.56, 14: 1.57, 15: 1.59,
}


def normalize_matrix(
    X: np.ndarray | Sequence[Sequence[float]],
    directions: Sequence[str] | None = None,
    *,
    method: str = "minmax",
    eps: float = 1e-12,
) -> np.ndarray:
    """Align indicator directions ('max'/'benefit' vs 'min'/'cost') and normalize columns."""
    arr = np.asarray(X, dtype=float)
    if arr.ndim != 2 or arr.shape[0] < 2 or arr.shape[1] < 1:
        raise ValueError("X must be a 2D array with at least 2 rows and 1 column")
    n, m = arr.shape
    dirs = list(directions) if directions is not None else ["max"] * m
    if len(dirs) != m:
        raise ValueError(f"directions length ({len(dirs)}) must match columns ({m})")

    aligned = arr.copy()
    for j, d in enumerate(dirs):
        dl = str(d).strip().lower()
        if dl in ("min", "cost", "negative", "-"):
            aligned[:, j] = np.max(aligned[:, j]) - aligned[:, j]

    if method == "minmax":
        lo = np.min(aligned, axis=0)
        hi = np.max(aligned, axis=0)
        span = np.where((hi - lo) > eps, hi - lo, 1.0)
        return (aligned - lo) / span
    if method == "vector":
        denom = np.linalg.norm(aligned, axis=0)
        denom = np.where(denom > eps, denom, 1.0)
        return aligned / denom
    if method == "zscore":
        mu = np.mean(aligned, axis=0)
        sd = np.std(aligned, axis=0, ddof=1)
        sd = np.where(sd > eps, sd, 1.0)
        return (aligned - mu) / sd
    raise ValueError(f"Unknown normalization method: {method!r}")


def entropy_weights(
    X: np.ndarray | Sequence[Sequence[float]],
    directions: Sequence[str] | None = None,
    *,
    eps: float = 1e-12,
) -> dict[str, Any]:
    """Compute objective Entropy Weights (EWM) on an n x m indicator matrix."""
    Z = normalize_matrix(X, directions, method="minmax", eps=eps)
    n, m = Z.shape
    Z_shift = Z + eps
    P = Z_shift / np.sum(Z_shift, axis=0, keepdims=True)
    k = 1.0 / np.log(float(n))
    entropy = -k * np.sum(P * np.log(P), axis=0)
    redundancy = np.clip(1.0 - entropy, 0.0, None)
    if float(np.sum(redundancy)) <= eps:
        w = np.full(m, 1.0 / m)
    else:
        w = redundancy / np.sum(redundancy)
    return {
        "weights": [round(float(v), 6) for v in w],
        "entropy": [round(float(v), 6) for v in entropy],
        "sum_weights": round(float(np.sum(w)), 6),
    }


def critic_weights(
    X: np.ndarray | Sequence[Sequence[float]],
    directions: Sequence[str] | None = None,
    *,
    eps: float = 1e-12,
) -> dict[str, Any]:
    """Compute CRITIC objective weights combining column variability and inter-column conflict."""
    Z = normalize_matrix(X, directions, method="minmax", eps=eps)
    _, m = Z.shape
    sd = np.std(Z, axis=0, ddof=1)
    if m == 1:
        return {"weights": [1.0], "info_content": [round(float(sd[0]), 6)], "sum_weights": 1.0}
    with np.errstate(invalid="ignore"):
        corr = np.corrcoef(Z, rowvar=False)
    corr = np.nan_to_num(corr, nan=0.0)
    conflict = np.sum(1.0 - corr, axis=1)
    info = sd * conflict
    total = float(np.sum(info))
    w = np.full(m, 1.0 / m) if total <= eps else (info / total)
    return {
        "weights": [round(float(v), 6) for v in w],
        "std": [round(float(v), 6) for v in sd],
        "conflict": [round(float(v), 6) for v in conflict],
        "info_content": [round(float(v), 6) for v in info],
        "sum_weights": round(float(np.sum(w)), 6),
    }


def ahp_weights(judgment_matrix: np.ndarray | Sequence[Sequence[float]]) -> dict[str, Any]:
    """Compute AHP principal-eigenvector weights and verify Saaty consistency (CR < 0.10)."""
    A = np.asarray(judgment_matrix, dtype=float)
    if A.ndim != 2 or A.shape[0] != A.shape[1] or A.shape[0] < 1:
        raise ValueError("judgment_matrix must be a non-empty square matrix")
    n = A.shape[0]
    if np.any(A <= 0):
        raise ValueError("AHP judgment matrix entries must be strictly positive")

    eigvals, eigvecs = np.linalg.eig(A)
    idx = int(np.argmax(eigvals.real))
    lam_max = float(eigvals[idx].real)
    vec = np.abs(eigvecs[:, idx].real)
    w = vec / np.sum(vec)

    ci = 0.0 if n <= 1 else max(0.0, (lam_max - n) / (n - 1))
    ri = _SAATY_RI.get(n, 1.59)
    cr = 0.0 if ri == 0.0 else (ci / ri)
    return {
        "weights": [round(float(v), 6) for v in w],
        "lambda_max": round(lam_max, 6),
        "CI": round(ci, 6),
        "RI": ri,
        "CR": round(cr, 6),
        "consistent": bool(cr < 0.10),
        "sum_weights": round(float(np.sum(w)), 6),
    }


def game_combine_weights(weight_vectors: Sequence[Sequence[float]]) -> dict[str, Any]:
    """Combine L weight vectors via game-theoretic equilibrium (non-negative simplex projection)."""
    W = np.asarray(weight_vectors, dtype=float)
    if W.ndim != 2 or W.shape[0] < 2:
        raise ValueError("Provide at least 2 weight vectors of identical length")
    # Ensure each input vector is normalized
    W = W / np.sum(W, axis=1, keepdims=True)
    L = W.shape[0]
    G = W @ W.T
    rhs = np.diag(G)
    try:
        alpha = np.linalg.solve(G + 1e-10 * np.eye(L), rhs)
    except np.linalg.LinAlgError:
        alpha = np.ones(L)
    # Non-negative projection (prevents negative combination coefficients in near-collinear weights)
    alpha = np.clip(alpha, 0.0, None)
    if float(np.sum(alpha)) <= 1e-12:
        alpha = np.full(L, 1.0 / L)
    else:
        alpha = alpha / np.sum(alpha)
    w_star = alpha @ W
    w_star = w_star / np.sum(w_star)
    return {
        "weights": [round(float(v), 6) for v in w_star],
        "combination_coefficients": [round(float(a), 6) for a in alpha],
        "sum_weights": round(float(np.sum(w_star)), 6),
    }


def topsis_score(
    X: np.ndarray | Sequence[Sequence[float]],
    weights: Sequence[float] | None = None,
    directions: Sequence[str] | None = None,
) -> dict[str, Any]:
    """Weighted TOPSIS closeness scores C_i in [0, 1] and 1-based rankings."""
    Z = normalize_matrix(X, directions, method="minmax")
    n, m = Z.shape
    w = np.asarray(weights, dtype=float) if weights is not None else np.full(m, 1.0 / m)
    w = w / np.sum(w)
    V = Z * w[None, :]
    ideal_pos = np.max(V, axis=0)
    ideal_neg = np.min(V, axis=0)
    d_pos = np.linalg.norm(V - ideal_pos[None, :], axis=1)
    d_neg = np.linalg.norm(V - ideal_neg[None, :], axis=1)
    denom = d_pos + d_neg
    scores = np.where(denom > 1e-12, d_neg / denom, 0.5)
    ranks = rankdata(-scores, method="min").astype(int)
    return {
        "scores": [round(float(s), 6) for s in scores],
        "ranks": [int(r) for r in ranks],
        "d_pos": [round(float(v), 6) for v in d_pos],
        "d_neg": [round(float(v), 6) for v in d_neg],
    }


def rsr_rank(
    X: np.ndarray | Sequence[Sequence[float]],
    weights: Sequence[float] | None = None,
    directions: Sequence[str] | None = None,
) -> dict[str, Any]:
    """Rank-Sum Ratio (RSR) non-parametric evaluation + Probit value."""
    Z = normalize_matrix(X, directions, method="minmax")
    n, m = Z.shape
    w = np.asarray(weights, dtype=float) if weights is not None else np.full(m, 1.0 / m)
    w = w / np.sum(w)
    R = np.column_stack([rankdata(Z[:, j], method="average") for j in range(m)])
    rsr = (R @ w) / float(n)
    ranks = rankdata(-rsr, method="min").astype(int)
    cum_p = np.clip(rankdata(rsr, method="average") / (n + 1.0), 1e-4, 1.0 - 1e-4)
    probit = 5.0 + norm.ppf(cum_p)
    return {
        "rsr": [round(float(v), 6) for v in rsr],
        "ranks": [int(r) for r in ranks],
        "probit": [round(float(v), 4) for v in probit],
    }


def gra_score(
    X: np.ndarray | Sequence[Sequence[float]],
    weights: Sequence[float] | None = None,
    directions: Sequence[str] | None = None,
    *,
    rho: float = 0.5,
) -> dict[str, Any]:
    """Grey Relational Analysis (GRA) closeness to the ideal reference sequence."""
    Z = normalize_matrix(X, directions, method="minmax")
    _, m = Z.shape
    w = np.asarray(weights, dtype=float) if weights is not None else np.full(m, 1.0 / m)
    w = w / np.sum(w)
    ref = np.max(Z, axis=0)
    delta = np.abs(Z - ref[None, :])
    d_min, d_max = float(np.min(delta)), float(np.max(delta))
    coeff = (d_min + rho * d_max) / (delta + rho * d_max + 1e-12)
    scores = coeff @ w
    ranks = rankdata(-scores, method="min").astype(int)
    return {
        "scores": [round(float(s), 6) for s in scores],
        "ranks": [int(r) for r in ranks],
        "rho": rho,
    }


def cross_method_rank_consistency(ranks_a: Sequence[int], ranks_b: Sequence[int]) -> dict[str, Any]:
    """Verify Spearman rank correlation between two evaluation methods (e.g., TOPSIS vs RSR)."""
    rho, pval = spearmanr(ranks_a, ranks_b)
    return {
        "spearman_rho": round(float(rho), 6),
        "p_value": round(float(pval), 6),
        "consistent": bool(float(rho) >= 0.80),
    }


def dea_ccr_efficiency(
    inputs: np.ndarray | Sequence[Sequence[float]],
    outputs: np.ndarray | Sequence[Sequence[float]],
) -> dict[str, Any]:
    """Input-oriented CCR Data Envelopment Analysis solved via exact SciPy HiGHS LP."""
    X = np.asarray(inputs, dtype=float)
    Y = np.asarray(outputs, dtype=float)
    if X.ndim != 2 or Y.ndim != 2 or X.shape[0] != Y.shape[0]:
        raise ValueError("inputs and outputs must be 2D matrices with equal DMU counts")
    if np.any(X <= 0) or np.any(Y <= 0):
        raise ValueError("DEA inputs and outputs must be strictly positive")
    n, m = X.shape
    s = Y.shape[1]
    effs: list[float] = []
    for k in range(n):
        # Decision vector: [theta, lambda_0, ..., lambda_{n-1}]
        c = np.zeros(1 + n)
        c[0] = 1.0
        # Constraints: X^T lam - theta x_k <= 0  and  -Y^T lam <= -y_k
        A_in = np.hstack([-X[k : k + 1].T, X.T])
        b_in = np.zeros(m)
        A_out = np.hstack([np.zeros((s, 1)), -Y.T])
        b_out = -Y[k]
        A_ub = np.vstack([A_in, A_out])
        b_ub = np.concatenate([b_in, b_out])
        bounds = [(0.0, None)] * (1 + n)
        res = linprog(c, A_ub=A_ub, b_ub=b_ub, bounds=bounds, method="highs")
        if not res.success:
            raise RuntimeError(f"DEA LP failed for DMU {k}: {res.message}")
        effs.append(round(float(np.clip(res.x[0], 0.0, 1.0)), 6))
    return {
        "efficiency": effs,
        "efficient_count": sum(1 for e in effs if e >= 0.9999),
        "mean_efficiency": round(float(np.mean(effs)), 6),
        "dmu_count": n,
    }

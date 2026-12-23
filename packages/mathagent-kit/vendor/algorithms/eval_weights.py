"""Verified multi-criteria evaluation & weighting algorithms (pure NumPy/SciPy).

Includes:
  - normalize_matrix (benefit/cost direction alignment + minmax/vector/zscore)
  - entropy_weights (EWM with numerical safety)
  - critic_weights (contrast intensity * conflict)
  - ahp_weights (principal eigenvector + tabulated Saaty RI & CR consistency test)
  - game_combine_weights (nonnegative least-squares combination with diagnostics)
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


def _matrix(X):
    raw = np.asarray(X, dtype=object)
    if (raw.ndim!=2 or min(raw.shape)<1 or any(
            isinstance(v,(bool,np.bool_)) or not isinstance(v,(int,float,np.integer,np.floating)) for v in raw.flat)):
        raise ValueError("Expected a rectangular numeric matrix")
    a=raw.astype(float)
    if not np.all(np.isfinite(a)):
        raise ValueError("Supply finite values; handle missing observations explicitly")
    return a


def _weights(values,m):
    if values is None:
        return np.full(m,1./m)
    w=_matrix([values])[0]
    if len(w)!=m or np.any(w<0) or not np.any(w>0):
        raise ValueError("Supply one nonnegative weight per criterion, with positive sum")
    w=w/w.max()
    return w/w.sum()


def normalize_matrix(
    X: np.ndarray | Sequence[Sequence[float]],
    directions: Sequence[str] | None = None,
    *,
    method: str = "minmax",
    eps: float = 1e-12,
) -> np.ndarray:
    """Align indicator directions ('max'/'benefit' vs 'min'/'cost') and normalize columns."""
    arr = _matrix(X)
    if not 0<eps<1:
        raise ValueError("Check numerical tolerance")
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
            # Vector normalization uses sign reversal to keep the original
            # Euclidean norm. Only minmax uses the observed range.
            aligned[:, j] = -aligned[:, j]
        elif dl not in ("max", "benefit", "positive", "+"):
            raise ValueError("Unknown direction; state benefit or cost or transform targets explicitly")

    if method == "minmax":
        lo = np.min(aligned, axis=0)
        hi = np.max(aligned, axis=0)
        span = np.where(hi > lo, hi - lo, 1.0)
        return (aligned - lo) / span
    if method == "vector":
        peak=np.max(np.abs(aligned), axis=0)
        aligned=aligned/np.where(peak>0,peak,1.)
        denom = np.linalg.norm(aligned, axis=0)
        denom = np.where(denom > 0., denom, 1.0)
        return aligned / denom
    if method == "zscore":
        mu = np.mean(aligned, axis=0)
        sd = np.std(aligned, axis=0, ddof=1)
        sd = np.where(sd > 0., sd, 1.0)
        return (aligned - mu) / sd
    raise ValueError(f"Unknown normalization method: {method!r}")


def entropy_weights(X, directions=None, *, eps=1e-12, basis="minmax"):
    """Column entropy on declared nonnegative shares, with zero log zero = 0.

    minmax first makes all criteria benefit-oriented. raw uses existing
    nonnegative benefit observations. Do not infer importance from dispersion.
    """
    from scipy.special import rel_entr
    if basis=="minmax":
        Z=normalize_matrix(X,directions,method=basis,eps=eps)
    elif basis=="raw" and directions is None:
        Z=_matrix(X)
        if len(Z)<2 or np.any(Z<0) or not 0<eps<1:
            raise ValueError("Raw shares need nonnegative benefit data and at least two rows")
    else:
        raise ValueError("Choose minmax or raw (already oriented, omit directions)")
    n,m=Z.shape
    peak=Z.max(0)
    K=Z/np.where(peak>0,peak,1.)
    P=K/np.where(peak>0,K.sum(0),1.)
    # Use divergence from uniform directly. Constant criteria convey no
    # dispersion. Their zero total is not a normalized distribution.
    g=np.maximum(np.sum(rel_entr(P,1./n),axis=0)/np.log(n),0.)
    g[np.ptp(Z,axis=0)==0]=0
    if np.sum(g)<=eps:
        raise ValueError("Insufficient dispersion to identify entropy weights")
    w=g/g.sum()
    return dict(weights=w.tolist(), entropy=[float(1-t) if a else None for a,t in zip(peak,g)],
                sum_weights=float(w.sum()),basis=basis,shares=P.tolist(),score=(P@w).tolist(),
                zero_total=np.flatnonzero(peak==0).tolist(),
                scope="Dispersion in this sample only. Re-estimate after a change of scale or choice set.")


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
    active=sd>0.
    if not np.any(active):
        raise ValueError("No varying criterion")
    conflict=np.zeros(m)
    if sum(active)==1:
        conflict[active]=1.
    else:
        corr=np.corrcoef(Z[:,active],rowvar=False)
        conflict[active]=(1-np.clip(corr,-1.,1.)).sum(axis=1)
    info=sd*conflict
    if info.sum()<=eps:
        raise ValueError("CRITIC cannot distinguish fully coincident signals")
    w=info/info.sum()
    return dict(weights=w.tolist(), std=sd.tolist(), conflict=conflict.tolist(),
                info_content=info.tolist(),sum_weights=float(w.sum()),
                single_varying=bool(sum(active)==1))


def ahp_weights(judgment_matrix: np.ndarray | Sequence[Sequence[float]]) -> dict[str, Any]:
    """Compute AHP principal-eigenvector weights and verify Saaty consistency (CR < 0.10)."""
    A = _matrix(judgment_matrix)
    if A.ndim != 2 or A.shape[0] != A.shape[1] or A.shape[0] < 1:
        raise ValueError("judgment_matrix must be a non-empty square matrix")
    n = A.shape[0]
    if np.any(A <= 0):
        raise ValueError("AHP judgment matrix entries must be strictly positive")

    if n not in _SAATY_RI or not np.allclose(A*A.T,1.,atol=1e-10,rtol=1e-8):
        raise ValueError("Require a reciprocal matrix with unit diagonal and a tabulated order")
    eigvals, eigvecs = np.linalg.eig(A)
    idx = int(np.argmax(eigvals.real))
    lam_max = float(eigvals[idx].real)
    vec = np.abs(eigvecs[:, idx].real)
    w = vec / np.sum(vec)

    ci = 0.0 if n <= 1 else max(0.0, (lam_max - n) / (n - 1))
    ri = _SAATY_RI[n]
    cr = 0.0 if ri == 0.0 else (ci / ri)
    return {
        "weights": w.tolist(),
        "lambda_max": lam_max,
        "CI": ci,
        "RI": ri,
        "CR": cr,
        "consistent": bool(cr < 0.10),
        "sum_weights": float(w.sum()),
    }


def game_combine_weights(weight_vectors: Sequence[Sequence[float]]) -> dict[str, Any]:
    """Fit Gram system G a ≈ diag(G) by NNLS and normalize positive mass.

    Reports dependence and residual, not a proof of a Nash equilibrium.
    Repeating the same source is not an independent vote.
    """
    from scipy.optimize import nnls
    raw=_matrix(weight_vectors)
    if len(raw)<2:
        raise ValueError("Provide at least two vectors")
    W=np.stack([_weights(row,raw.shape[1]) for row in raw])
    G=W @ W.T
    a,rnorm=nnls(G,np.diag(G))
    if a.sum()<=0:
        raise ValueError("No positive combination identified")
    alpha=a/a.sum()
    w=alpha@W
    rank=int(np.linalg.matrix_rank(W))
    return dict(weights=w.tolist(),combination_coefficients=alpha.tolist(),
                unnormalized=a.tolist(),residual=float(rnorm),rank=rank,dependent=bool(rank<len(W)),
                sum_weights=float(w.sum()),independent_votes_established=False)


def topsis_score(
    X: np.ndarray | Sequence[Sequence[float]],
    weights: Sequence[float] | None = None,
    directions: Sequence[str] | None = None,
) -> dict[str, Any]:
    """Weighted TOPSIS closeness scores C_i in [0, 1] and 1-based rankings."""
    Z = normalize_matrix(X, directions, method="minmax")
    n, m = Z.shape
    w = _weights(weights,m)
    V = Z * w[None, :]
    ideal_pos = np.max(V, axis=0)
    ideal_neg = np.min(V, axis=0)
    d_pos = np.linalg.norm(V - ideal_pos[None, :], axis=1)
    d_neg = np.linalg.norm(V - ideal_neg[None, :], axis=1)
    denom = d_pos + d_neg
    if np.any(denom==0):
        raise ValueError("All weighted options coincide; closeness ratio is undefined")
    scores = d_neg / denom
    ranks = rankdata(-scores, method="min").astype(int)
    return {
        "scores": scores.tolist(),
        "ranks": [int(r) for r in ranks],
        "d_pos": d_pos.tolist(),
        "d_neg": d_neg.tolist(),
    }


def rsr_rank(
    X: np.ndarray | Sequence[Sequence[float]],
    weights: Sequence[float] | None = None,
    directions: Sequence[str] | None = None,
) -> dict[str, Any]:
    """Rank-Sum Ratio (RSR) non-parametric evaluation + Probit value."""
    Z = normalize_matrix(X, directions, method="minmax")
    n, m = Z.shape
    w = _weights(weights,m)
    R = np.column_stack([rankdata(Z[:, j], method="average") for j in range(m)])
    rsr = (R @ w) / float(n)
    ranks = rankdata(-rsr, method="min").astype(int)
    cum_p = np.clip(rankdata(rsr, method="average") / (n + 1.0), 1e-4, 1.0 - 1e-4)
    probit = 5.0 + norm.ppf(cum_p)
    return {
        "rsr": rsr.tolist(),
        "ranks": [int(r) for r in ranks],
        "probit": probit.tolist(),
        "midranks": R.tolist(), "denominator": n,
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
    w = _weights(weights,m)
    ref = np.max(Z, axis=0)
    delta = np.abs(Z - ref[None, :])
    d_min, d_max = float(np.min(delta)), float(np.max(delta))
    if type(rho) not in (int,float) or not 0<rho<=1 or d_max==0:
        raise ValueError("Require a positive resolution <=1 and nonconstant comparison")
    coeff = (d_min + rho * d_max) / (delta + rho * d_max)
    scores = coeff @ w
    ranks = rankdata(-scores, method="min").astype(int)
    return {
        "scores": scores.tolist(),
        "ranks": [int(r) for r in ranks],
        "rho": rho,
    }


def cross_method_rank_consistency(ranks_a: Sequence[int], ranks_b: Sequence[int]) -> dict[str, Any]:
    """Verify Spearman rank correlation between two evaluation methods (e.g., TOPSIS vs RSR)."""
    if len(ranks_a)!=len(ranks_b) or len(ranks_a)<3:
        raise ValueError("At least three aligned pairs required")
    v=_matrix([ranks_a,ranks_b])
    if np.any(np.ptp(v,axis=1)==0):
        raise ValueError("Rank correlation undefined for constant ranks")
    rho, pval = spearmanr(*v)
    return {
        "spearman_rho": float(rho),
        "p_value": float(pval),
        "consistent": bool(float(rho) >= 0.80), "independent_votes_established": False,
        "scope": "Descriptive 0.80 convention. The asymptotic p value is not a test of independent sources.",
    }


def dea_ccr_efficiency(inputs, outputs, *, returns="constant", tolerance=1e-8):
    """Input-oriented radial and slack tests under constant (CCR) or variable (BCC) returns.

    Rows must represent comparable production units. Inputs are costly resources,
    outputs desirable quantities. Normalize by positive column maxima, solve
    envelopment and multiplier problems separately and cross-check in scaled
    units. Maximize remaining normalized slacks at optimal radial contraction.
    Radial score 1 alone need not imply strong efficiency.
    """
    if (returns not in ("constant","variable") or type(tolerance) not in (int,float)
            or not 1e-9<=tolerance<=1.e-5):
        raise ValueError("Check returns assumption and numerical tolerance")
    X,Y=_matrix(inputs),_matrix(outputs)
    n,m=X.shape
    p=Y.shape[1]
    if len(Y)!=n or n<2:
        raise ValueError("At least two aligned decision units required")
    for mat in (X,Y):
        if np.any(mat<0) or np.any(mat.max(1)==0) or np.any(mat.max(0)==0):
            raise ValueError("Use nonnegative inputs and outputs, no all-zero rows or columns")
    sx,sy=X.max(0),Y.max(0)
    a,b=X/sx,Y/sy
    if min(a[a>0].min(),b[b>0].min())<1e-9:
        raise ValueError("Dynamic range too large for this numerical score; separate extreme scales")
    vrs=returns=="variable"
    rows=[]
    def lp(cost,matrix,rhs,E=None,h=None,intercept=False):
        nonnegative=[(0,None)]*(len(cost)-int(intercept))
        result=linprog(cost,A_ub=matrix,b_ub=rhs,A_eq=E,b_eq=h,
                       bounds=nonnegative+([(None,None)] if intercept else []),method="highs",
                       options=dict(dual_feasibility_tolerance=1e-10,primal_feasibility_tolerance=1e-10))
        if not result.success or not np.all(np.isfinite(result.x)):
            raise ArithmeticError(f"Frontier subproblem failed: {result.message}")
        return result.x
    for k in range(n):
        E=np.ones((1,n)) if vrs else None
        h=[1.] if vrs else None
        G=np.vstack([a.T,-b.T])
        c=lp(np.r_[1.,np.zeros(n)],np.column_stack([np.r_[-a[k],np.zeros(p)],G]),
             np.r_[np.zeros(m),-b[k]],np.c_[0.,E] if vrs else None,h)
        theta=float(c[0])
        # Multiplier normalization v'x_k=1. The optional intercept is free.
        price=lp(np.r_[np.zeros(m),-b[k],-1.],np.c_[-a,b,np.ones(n)],
                 np.zeros(n),[np.r_[a[k],np.zeros(p+1)]],[1.],True) if vrs else lp(
                 np.r_[np.zeros(m),-b[k]],np.c_[-a,b],np.zeros(n),
                 [np.r_[a[k],np.zeros(p)]],[1.])
        v,u=price[:m],price[m:m+p]
        offset=float(price[-1]) if vrs else 0.
        lower=float(u@b[k]+offset)
        lam=lp(G.sum(0),G,np.r_[theta*a[k],-b[k]],E,h)
        slack_x=theta*a[k]-lam@a
        slack_y=lam@b-b[k]
        err=max(0.,theta-1.,-theta,abs(lower-theta),float((b@u+offset-a@v).max()),
                abs(float(v@a[k])-1.),-float(lam.min()),-float(slack_x.min()),
                -float(slack_y.min()),-float(u.min()),-float(v.min()),
                abs(lam.sum()-1.) if vrs else 0.)
        if err>tolerance:
            raise ArithmeticError(f"Unit {k} exceeds primal/dual feasibility tolerance")
        radial=theta>=1-tolerance
        slack=float(np.maximum(slack_x,0).sum()+np.maximum(slack_y,0).sum())
        status=("inefficient" if not radial else
                "weak_only" if slack>tolerance else "strong_to_tolerance")
        rows.append(dict(index=k,theta=theta,dual=lower,classification=status,normalized_slack=slack,
                         input_slack=(slack_x*sx).tolist(),output_slack=(slack_y*sy).tolist(),
                         peers=lam.tolist(),input_prices=(v/sx).tolist(),output_prices=(u/sy).tolist(),
                         offset=offset,max_scaled_residual=float(err)))
    scores=[d["theta"] for d in rows]
    return dict(efficiency=scores,mean_efficiency=float(np.mean(scores)),dmu_count=n,
                efficient_count=sum(d["classification"]=="strong_to_tolerance" for d in rows),
                radial_count=sum(e>=1-tolerance for e in scores),units=rows,returns=returns,tolerance=tolerance,
                scope="Numerical frontier conditional on comparison set, disposability and returns. "
                      "Slacks and peers can be nonunique. This does not prove absolute productivity or causality.")

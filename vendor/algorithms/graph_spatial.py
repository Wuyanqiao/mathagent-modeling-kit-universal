"""Verified graph/network analysis & spatial econometrics helpers (NumPy/NetworkX)."""

from __future__ import annotations

from typing import Any, Sequence

import numpy as np


def morans_i(
    values: Sequence[float],
    weight_matrix: np.ndarray | Sequence[Sequence[float]],
    *,
    permutations: int = 499,
    seed: int = 42,
) -> dict[str, Any]:
    """Compute Global Moran's I spatial autocorrelation with permutation p-value."""
    x = np.asarray(values, dtype=float)
    W = np.asarray(weight_matrix, dtype=float).copy()
    n = len(x)
    if W.shape != (n, n) or n < 3:
        raise ValueError("weight_matrix must be n x n matching values (n >= 3)")
    np.fill_diagonal(W, 0.0)
    row_sums = np.sum(W, axis=1, keepdims=True)
    W = np.where(row_sums > 0, W / np.where(row_sums > 0, row_sums, 1.0), 0.0)
    S0 = float(np.sum(W))
    if S0 <= 1e-12:
        raise ValueError("Spatial weight matrix has zero total weight")
    z = x - np.mean(x)
    denom = float(z @ z)
    if denom <= 1e-12:
        return {"morans_i": 0.0, "expected_i": round(-1.0 / (n - 1), 6), "z_score": 0.0, "p_value": 1.0, "significant_05": False}

    I_obs = float((n / S0) * (z @ W @ z) / denom)
    rng = np.random.default_rng(int(seed))
    sims = np.empty(max(50, int(permutations)), dtype=float)
    for k in range(len(sims)):
        zp = rng.permutation(z)
        sims[k] = (n / S0) * (zp @ W @ zp) / denom
    sim_mu = float(np.mean(sims))
    sim_sd = float(np.std(sims, ddof=1))
    z_score = (I_obs - sim_mu) / max(sim_sd, 1e-12)
    p_val = float((1 + np.sum(np.abs(sims - sim_mu) >= abs(I_obs - sim_mu))) / (len(sims) + 1))
    return {
        "morans_i": round(I_obs, 6),
        "expected_i": round(-1.0 / (n - 1), 6),
        "z_score": round(z_score, 4),
        "p_value": round(p_val, 4),
        "significant_05": bool(p_val < 0.05),
    }


def network_centrality_summary(
    edges: Sequence[tuple[Any, Any] | tuple[Any, Any, float]],
    *,
    directed: bool = False,
) -> dict[str, Any]:
    """Compute NetworkX degree, betweenness, PageRank & greedy modularity communities."""
    import networkx as nx

    G = nx.DiGraph() if directed else nx.Graph()
    for e in edges:
        if len(e) >= 3:
            G.add_edge(e[0], e[1], weight=float(e[2]))
        else:
            G.add_edge(e[0], e[1], weight=1.0)
    if G.number_of_nodes() == 0:
        return {"nodes": 0, "edges": 0, "top_nodes": [], "modularity": 0.0}

    deg = nx.degree_centrality(G)
    bet = nx.betweenness_centrality(G, weight="weight")
    pr = nx.pagerank(G, weight="weight")
    rows = [
        {
            "node": str(u),
            "degree_centrality": round(float(deg[u]), 5),
            "betweenness": round(float(bet[u]), 5),
            "pagerank": round(float(pr[u]), 5),
        }
        for u in G.nodes()
    ]
    rows.sort(key=lambda r: -r["pagerank"])

    G_und = G.to_undirected()
    comms = list(nx.community.greedy_modularity_communities(G_und, weight="weight"))
    mod = float(nx.community.modularity(G_und, comms, weight="weight")) if G_und.number_of_edges() else 0.0
    return {
        "nodes": int(G.number_of_nodes()),
        "edges": int(G.number_of_edges()),
        "density": round(float(nx.density(G)), 5),
        "community_count": len(comms),
        "modularity": round(mod, 5),
        "top_nodes": rows[:10],
    }


def idw_interpolate(
    coords: np.ndarray | Sequence[Sequence[float]],
    values: Sequence[float],
    query_coords: np.ndarray | Sequence[Sequence[float]],
    *,
    power: float = 2.0,
) -> dict[str, Any]:
    """Inverse Distance Weighting (IDW) spatial interpolation with Leave-One-Out CV RMSE."""
    pts = np.asarray(coords, dtype=float)
    vals = np.asarray(values, dtype=float)
    qpts = np.asarray(query_coords, dtype=float)
    if pts.ndim != 2 or len(pts) != len(vals):
        raise ValueError("coords must be (n, d) matching values length")

    def _predict_one(q: np.ndarray, ref_pts: np.ndarray, ref_vals: np.ndarray) -> float:
        d = np.linalg.norm(ref_pts - q[None, :], axis=1)
        zero_hit = np.where(d <= 1e-12)[0]
        if len(zero_hit):
            return float(ref_vals[zero_hit[0]])
        w = 1.0 / (d ** power)
        return float(np.sum(w * ref_vals) / np.sum(w))

    preds = [_predict_one(q, pts, vals) for q in qpts]
    loo_errs = []
    for i in range(len(pts)):
        mask = np.arange(len(pts)) != i
        loo_errs.append(_predict_one(pts[i], pts[mask], vals[mask]) - float(vals[i]))
    loocv_rmse = float(np.sqrt(np.mean(np.square(loo_errs))))
    return {
        "predictions": [round(float(v), 6) for v in preds],
        "loocv_rmse": round(loocv_rmse, 6),
        "power": power,
    }

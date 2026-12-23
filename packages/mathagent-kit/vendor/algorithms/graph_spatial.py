"""Verified graph/network analysis & spatial econometrics helpers (NumPy/NetworkX)."""

from __future__ import annotations

from typing import Any, Sequence

import numpy as np


def morans_i(
    values: Sequence[float],
    weight_matrix: np.ndarray | Sequence[Sequence[float]],
    *,
    permutations: int | str = 499,
    seed: int = 42,
) -> dict[str, Any]:
    """Compute Global Moran's I spatial autocorrelation with permutation p-value."""
    x = np.asarray(values, dtype=float)
    W = np.asarray(weight_matrix, dtype=float).copy()
    if x.ndim != 1 or len(x) < 3 or W.shape != (x.size, x.size):
        raise ValueError("weight_matrix must be n x n matching values (n >= 3)")
    if (not np.isfinite(x).all() or not np.isfinite(W).all() or np.any(W < 0)
            or np.any(np.diag(W) != 0) or not np.ptp(x)):
        raise ValueError("varying observations and finite nonnegative weights with zero diagonal required")
    n = len(x)
    sums = W.sum(axis=1, keepdims=True)
    if not np.isfinite(sums).all() or not np.any(sums):
        raise ValueError("need finite row sums and at least one neighbor")
    W /= np.where(sums > 0, sums, 1.)
    centered = (x - x.min()) / np.ptp(x)
    z = centered - centered.mean()
    factor = float(n / W.sum() / (z @ z))
    observed = float(factor * (z @ W @ z))
    expected = -1. / (n - 1)
    if permutations == "exact":
        from itertools import permutations as all_arrangements
        if n > 8:
            raise ValueError("exact label enumeration limited to eight observations")
        labels, correction = all_arrangements(z), 0
    else:
        if type(permutations) is not int or permutations < 2:
            raise ValueError("choose an integer >= 2 or 'exact'")
        rng = np.random.default_rng(seed)
        labels, correction = (rng.permutation(z) for _ in range(permutations)), 1
    # Predeclare the center of the two-sided statistic before drawing.
    sims = np.fromiter((factor * (zp @ W @ zp) for zp in labels), dtype=float)
    extreme = np.abs(sims - expected) >= abs(observed - expected) - 1e-13
    p = float((correction + int(extreme.sum())) / (len(sims) + correction))
    sd = float(np.std(sims, ddof=correction))
    return {
        "morans_i": observed, "expected_i": expected,
        "z_score": float((observed - expected) / sd) if sd > 1e-14 else None,
        "p_value": p, "significant_05": p < .05, "permutations": len(sims),
        "null": "exchangeable labels. two sided around -1/(n-1)",
        "isolates": np.flatnonzero(sums[:, 0] == 0).tolist(),
        "enumerated": correction == 0,
    }


def network_centrality_summary(
    edges: Sequence[tuple[Any, Any] | tuple[Any, Any, float]],
    *, directed=False, nodes=None, weight_meaning=None, damping=.85, limit=10,
) -> dict[str, Any]:
    """Separate interaction strength from path length on a simple network.

    For non-unit edges declare 'strength' (length=1/strength) or 'distance'
    (strength=1/length). This reciprocity is an explicit assumption. Run
    separate analyses when the two matrices are not reciprocal. The source
    of a citation points to the cited item. PageRank uses uniform teleportation
    and uniform redistribution from dangling vertices.
    """
    import networkx as nx
    if (type(directed) is not bool or weight_meaning not in (None,"strength","distance")
            or type(damping) not in (int,float) or not 0<=damping<1 or type(limit) is not int or limit<1):
        raise ValueError("Check direction, edge units, damping and output size")
    G=nx.DiGraph() if directed else nx.Graph()
    if nodes is not None:
        if len(set(nodes))!=len(nodes):
            raise ValueError("Duplicate node")
        G.add_nodes_from(nodes)
    for row in edges:
        if len(row) not in (2,3):
            raise ValueError("Edges require a source, target and optional positive value")
        i,j=row[:2]
        if nodes is not None and (i not in G or j not in G):
            raise ValueError("Unknown node")
        if i==j or G.has_edge(i,j):
            raise ValueError("Declare a simple graph; aggregate duplicates before analysis")
        val=row[2] if len(row)==3 else 1
        if (isinstance(val,(bool,np.bool_)) or not isinstance(val,(int,float,np.integer,np.floating))
                or not np.isfinite(val) or val<=0 or (val!=1 and weight_meaning is None)):
            raise ValueError("Use positive values and declare distance or strength")
        weight=float(val)
        a,b=(weight,1./weight) if weight_meaning=="distance" else (1./weight,weight)
        if not np.isfinite(a+b):
            raise ValueError("Rescale edge values")
        G.add_edge(i,j,distance=a,strength=b)
    n=len(G)
    if not n:
        return dict(nodes=0,edges=0,top_nodes=[],modularity=None,density=0.,community_count=0,
                    directed=directed,damping=damping,weight_meaning=weight_meaning or "unit",
                    pagerank_l1_residual=0.,dangling=[],pagerank_error_bound_ignoring_roundoff=0.,
                    community_projection='empty')
    if len(set(map(str,G)))!=n:
        raise ValueError("Node labels must remain unique when rendered as strings")
    deg=nx.degree_centrality(G)
    bet=nx.betweenness_centrality(G,weight="distance")
    pr=nx.pagerank(G,alpha=damping,weight="strength",tol=1.e-12/n,max_iter=10000)
    mass={i:sum(d["strength"] for d in G[i].values()) for i in G}
    dangling=[i for i in G if not mass[i]]
    base=(1.-damping+damping*sum(pr[i] for i in dangling))/n
    check={j:base for j in G}
    for i in G:
        for j,z in G[i].items():
            check[j]+=damping*pr[i]*(z["strength"]/mass[i])
    residual=float(sum(abs(pr[i]-check[i]) for i in G))
    if not np.isfinite(residual) or residual>1.e-9 or abs(sum(pr.values())-1.)>1.e-10:
        raise ArithmeticError("Stationarity or normalization failed")
    rows=sorted([dict(node=str(i),degree_centrality=float(deg[i]),
                      betweenness=float(bet[i]),pagerank=float(pr[i])) for i in G],
                key=lambda r:(-r["pagerank"],r["node"]))
    U=nx.Graph()
    U.add_nodes_from(G)
    for i,j,w in G.edges(data="strength"):
        if U.has_edge(i,j):
            U[i][j]["strength"]+=w
        else:
            U.add_edge(i,j,strength=w)
    if U.number_of_edges():
        comms=list(nx.community.greedy_modularity_communities(U,weight="strength"))
        mod=float(nx.community.modularity(U,comms,weight="strength"))
    else:
        comms=list(U)
        mod=None
    return dict(nodes=n,edges=G.number_of_edges(),density=float(nx.density(G)),
                weight_meaning=weight_meaning or "unit",directed=directed,
                damping=damping,pagerank_l1_residual=residual,
                pagerank_error_bound_ignoring_roundoff=residual/(1-damping),
                dangling=list(map(str,dangling)),community_count=len(comms),modularity=mod,
                community_projection="sum of both directed strengths" if directed else "undirected",
                top_nodes=rows[:limit])


def idw_interpolate(
    coords: np.ndarray | Sequence[Sequence[float]],
    values: Sequence[float],
    query_coords: np.ndarray | Sequence[Sequence[float]],
    *,
    power: float = 2.0,
    blocks: Sequence[str] | None = None,
) -> dict[str, Any]:
    """Inverse Distance Weighting (IDW) spatial interpolation with Leave-One-Out CV RMSE."""
    pts = np.asarray(coords, dtype=float)
    vals = np.asarray(values, dtype=float)
    qpts = np.asarray(query_coords, dtype=float)
    if (pts.ndim != 2 or vals.shape != (pts.shape[0],) or not pts.shape[1] or len(pts) < 2
            or qpts.ndim != 2 or qpts.shape[1] != pts.shape[1] or not len(qpts)
            or not all(np.isfinite(a).all() for a in (pts, vals, qpts))
            or not np.isfinite(power) or power <= 0):
        raise ValueError("use aligned finite metric coordinates and values, positive power")
    if len(np.unique(pts, axis=0)) < len(pts):
        raise ValueError("duplicate coordinates. reconcile locations before spatial validation")
    if blocks is not None and (len(blocks) != len(pts) or len(set(blocks)) < 2
            or any(not isinstance(s, str) or not s.strip() for s in blocks)):
        raise ValueError("assign every reference site to one of at least two spatial blocks")

    def predict(q, locations, readings):
        d = np.hypot.reduce(locations - q, axis=1)
        if not np.isfinite(d).all():
            raise ValueError("coordinate distances overflow. rescale first")
        if d.min() == 0:
            return float(readings[np.argmin(d)])
        weights = np.power(d.min() / d, power)
        return float(np.dot(weights / weights.sum(), readings))

    def validation(labels):
        errs = []
        for i, label in enumerate(labels):
            keep = labels != label
            errs.append(predict(pts[i], pts[keep], vals[keep]) - vals[i])
        return float(np.hypot.reduce(errs) / np.sqrt(len(pts)))

    preds = [predict(q, pts, vals) for q in qpts]
    return {
        "predictions": preds,
        "loocv_rmse": validation(np.arange(len(pts))),
        "block_rmse": validation(np.asarray(blocks)) if blocks is not None else None,
        "power": power,
    }

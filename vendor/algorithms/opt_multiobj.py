"""Verified multi-objective & combinatorial optimization helpers (NumPy/SciPy/PuLP).

Includes:
  - pareto_front_indices (exact non-dominated set extraction)
  - extract_knee_point (utopia-point normalized compromise decision selector)
  - epsilon_constraint_2d (exact bi-objective epsilon-constraint sweep)
  - solve_milp_knapsack_or_assign (exact MILP with explicit feasibility & max_violation report)
  - nsga2_lite (deterministic seeded NSGA-II evolutionary multi-objective solver)
"""

from __future__ import annotations

from typing import Any, Callable, Sequence

import numpy as np


def pareto_front_indices(objectives: np.ndarray | Sequence[Sequence[float]]) -> list[int]:
    """Return sorted indices of non-dominated points (minimization across all columns)."""
    F = np.asarray(objectives, dtype=float)
    if F.ndim != 2 or F.shape[0] == 0:
        return []
    n = F.shape[0]
    keep = np.ones(n, dtype=bool)
    for i in range(n):
        if not keep[i]:
            continue
        dom = np.all(F <= F[i], axis=1) & np.any(F < F[i], axis=1)
        if np.any(dom):
            keep[i] = False
    return [int(i) for i in np.where(keep)[0]]


def extract_knee_point(pareto_objectives: np.ndarray | Sequence[Sequence[float]]) -> dict[str, Any]:
    """Pick the compromise knee solution minimizing Euclidean distance to normalized utopia point."""
    F = np.asarray(pareto_objectives, dtype=float)
    if F.ndim != 2 or F.shape[0] == 0:
        raise ValueError("pareto_objectives must be a non-empty 2D array")
    lo = np.min(F, axis=0)
    hi = np.max(F, axis=0)
    span = np.where((hi - lo) > 1e-12, hi - lo, 1.0)
    norm_F = (F - lo) / span
    dists = np.linalg.norm(norm_F, axis=1)
    idx = int(np.argmin(dists))
    return {
        "knee_index": idx,
        "knee_objectives": [round(float(v), 6) for v in F[idx]],
        "utopia_distance": round(float(dists[idx]), 6),
        "utopia_point": [round(float(v), 6) for v in lo],
        "nadir_point": [round(float(v), 6) for v in hi],
    }


def epsilon_constraint_2d(
    solve_subproblem: Callable[[float], dict[str, Any] | None],
    f2_min: float,
    f2_max: float,
    *,
    n_points: int = 15,
) -> dict[str, Any]:
    """Sweep eps in [f2_min, f2_max] to trace an exact bi-objective Pareto front."""
    eps_grid = np.linspace(float(f2_min), float(f2_max), max(3, int(n_points)))
    raw_solutions: list[dict[str, Any]] = []
    for eps in eps_grid:
        sol = solve_subproblem(float(eps))
        if sol and sol.get("feasible", True):
            raw_solutions.append({**sol, "epsilon": round(float(eps), 6)})
    if not raw_solutions:
        return {"ok": False, "pareto_solutions": [], "knee": None}
    objs = np.array([[float(s["f1"]), float(s["f2"])] for s in raw_solutions], dtype=float)
    pf_idx = pareto_front_indices(objs)
    pf_sols = [raw_solutions[i] for i in pf_idx]
    pf_sols.sort(key=lambda s: float(s["f1"]))
    pf_objs = np.array([[float(s["f1"]), float(s["f2"])] for s in pf_sols], dtype=float)
    return {
        "ok": True,
        "total_feasible": len(raw_solutions),
        "pareto_count": len(pf_sols),
        "pareto_solutions": pf_sols,
        "knee": extract_knee_point(pf_objs),
    }


def solve_milp_knapsack_or_assign(
    costs: Sequence[float],
    A_ub: Sequence[Sequence[float]],
    b_ub: Sequence[float],
    *,
    binary: bool = True,
    sense: str = "min",
    upper_bounds: Sequence[float] | None = None,
) -> dict[str, Any]:
    """Solve linear/binary/integer program via SciPy HiGHS MILP and audit max constraint violation."""
    from scipy.optimize import Bounds, LinearConstraint, milp

    c = np.asarray(costs, dtype=float)
    if sense.lower().startswith("max"):
        c_eff = -c
    else:
        c_eff = c
    A = np.asarray(A_ub, dtype=float)
    b = np.asarray(b_ub, dtype=float)
    n = len(c)
    ub = np.ones(n) if (binary and upper_bounds is None) else (
        np.asarray(upper_bounds, dtype=float) if upper_bounds is not None else np.full(n, np.inf)
    )
    integrality = np.ones(n, dtype=int) if binary else np.zeros(n, dtype=int)
    res = milp(
        c=c_eff,
        integrality=integrality,
        bounds=Bounds(np.zeros(n), ub),
        constraints=LinearConstraint(A, -np.inf, b),
    )
    if not res.success or res.x is None:
        return {"ok": False, "status": res.message, "feasible": False}
    x = res.x
    if binary:
        x = np.round(x)
    lhs = A @ x
    max_viol = float(np.max(np.maximum(0.0, lhs - b))) if len(b) else 0.0
    obj_val = float(c @ x)
    return {
        "ok": True,
        "feasible": bool(max_viol <= 1e-6),
        "status": "optimal",
        "objective": round(obj_val, 6),
        "x": [round(float(v), 6) for v in x],
        "max_violation": round(max_viol, 9),
    }


def _fast_non_dominated_sort(F: np.ndarray) -> list[list[int]]:
    n = F.shape[0]
    S: list[list[int]] = [[] for _ in range(n)]
    n_dom = np.zeros(n, dtype=int)
    fronts: list[list[int]] = [[]]
    for p in range(n):
        for q in range(n):
            if p == q:
                continue
            if np.all(F[p] <= F[q]) and np.any(F[p] < F[q]):
                S[p].append(q)
            elif np.all(F[q] <= F[p]) and np.any(F[q] < F[p]):
                n_dom[p] += 1
        if n_dom[p] == 0:
            fronts[0].append(p)
    i = 0
    while fronts[i]:
        nxt: list[int] = []
        for p in fronts[i]:
            for q in S[p]:
                n_dom[q] -= 1
                if n_dom[q] == 0:
                    nxt.append(q)
        i += 1
        fronts.append(nxt)
    return [f for f in fronts if f]


def _crowding_distance(F: np.ndarray, front: list[int]) -> np.ndarray:
    k = len(front)
    dist = np.zeros(k, dtype=float)
    if k <= 2:
        dist[:] = np.inf
        return dist
    sub = F[front]
    for m in range(sub.shape[1]):
        order = np.argsort(sub[:, m])
        dist[order[0]] = np.inf
        dist[order[-1]] = np.inf
        span = float(sub[order[-1], m] - sub[order[0], m])
        if span <= 1e-12:
            continue
        for i in range(1, k - 1):
            dist[order[i]] += (sub[order[i + 1], m] - sub[order[i - 1], m]) / span
    return dist


def nsga2_lite(
    eval_fn: Callable[[np.ndarray], np.ndarray],
    bounds: Sequence[tuple[float, float]],
    *,
    pop_size: int = 48,
    generations: int = 40,
    seed: int = 42,
    crossover_prob: float = 0.85,
    mutation_sigma: float = 0.08,
) -> dict[str, Any]:
    """Deterministic seeded NSGA-II continuous multi-objective optimizer (pure NumPy)."""
    rng = np.random.default_rng(int(seed))
    lo = np.array([b[0] for b in bounds], dtype=float)
    hi = np.array([b[1] for b in bounds], dtype=float)
    span = hi - lo
    dim = len(bounds)
    def _eval_pop(X_pop: np.ndarray) -> np.ndarray:
        try:
            cand = np.asarray(eval_fn(X_pop), dtype=float)
            if cand.ndim == 2 and cand.shape[0] == X_pop.shape[0]:
                return cand
        except Exception:
            pass
        return np.vstack([np.asarray(eval_fn(row), dtype=float).ravel() for row in X_pop])

    pop = lo + rng.random((pop_size, dim)) * span
    F = _eval_pop(pop)

    for _ in range(max(1, int(generations))):
        # Binary tournament + blend crossover + Gaussian mutation
        idx1 = rng.integers(0, pop_size, size=pop_size)
        idx2 = rng.integers(0, pop_size, size=pop_size)
        parents = np.where(
            (np.all(F[idx1] <= F[idx2], axis=1) & np.any(F[idx1] < F[idx2], axis=1))[:, None],
            pop[idx1],
            pop[idx2],
        )
        children = parents.copy()
        for i in range(0, pop_size - 1, 2):
            if rng.random() < crossover_prob:
                alpha = rng.uniform(0.15, 0.85, size=dim)
                c1 = alpha * parents[i] + (1.0 - alpha) * parents[i + 1]
                c2 = (1.0 - alpha) * parents[i] + alpha * parents[i + 1]
                children[i], children[i + 1] = c1, c2
        mut_mask = rng.random((pop_size, dim)) < (1.5 / max(1, dim))
        children = children + mut_mask * rng.normal(0.0, mutation_sigma, size=(pop_size, dim)) * span
        children = np.clip(children, lo, hi)
        F_child = _eval_pop(children)

        comb_pop = np.vstack([pop, children])
        comb_F = np.vstack([F, F_child])
        fronts = _fast_non_dominated_sort(comb_F)
        next_idx: list[int] = []
        for fr in fronts:
            if len(next_idx) + len(fr) <= pop_size:
                next_idx.extend(fr)
            else:
                cd = _crowding_distance(comb_F, fr)
                need = pop_size - len(next_idx)
                top = [fr[j] for j in np.argsort(-cd)[:need]]
                next_idx.extend(top)
                break
        pop = comb_pop[next_idx]
        F = comb_F[next_idx]

    pf_idx = pareto_front_indices(F)
    pf_X = pop[pf_idx]
    pf_F = F[pf_idx]
    order = np.argsort(pf_F[:, 0])
    pf_X = pf_X[order]
    pf_F = pf_F[order]
    return {
        "ok": True,
        "pareto_count": int(len(pf_F)),
        "pareto_x": [[round(float(v), 6) for v in row] for row in pf_X],
        "pareto_f": [[round(float(v), 6) for v in row] for row in pf_F],
        "knee": extract_knee_point(pf_F) if len(pf_F) else None,
        "seed": seed,
    }

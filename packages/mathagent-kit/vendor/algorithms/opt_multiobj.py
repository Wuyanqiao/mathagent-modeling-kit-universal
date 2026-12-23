"""Numeric search and diagnostics for small multiobjective studies.

Both objectives in a sweep must be minimized. An epsilon *grid* cannot
certify completeness. Use frontier.epsilon_program for bounded integer
problems. Use linear_proofs.recover when an exact LP witness is required.
"""
from __future__ import annotations

from fractions import Fraction
import math
from typing import Any, Callable, Sequence

import numpy as np


def _array(values,dimensions):
    raw=np.asarray(values,dtype=object)
    if (raw.ndim!=dimensions or not raw.size or any(
            isinstance(x,(bool,np.bool_)) or not isinstance(x,(int,float,np.integer,np.floating))
            or (isinstance(x,(int,np.integer)) and abs(int(x))>2**53)
            or not math.isfinite(x) for x in raw.flat)):
        raise ValueError("Use a nonempty finite numeric array of the expected shape and representable scale.")
    return np.asarray(raw,dtype=float)


def pareto_front_indices(objectives: np.ndarray | Sequence[Sequence[float]]) -> list[int]:
    """All non-dominated point indices in input order, keeping genuine ties."""
    if len(objectives)==0:
        return []
    F=_array(objectives,2)
    return [i for i,row in enumerate(F)
            if not np.any(np.all(F<=row,axis=1)&np.any(F<row,axis=1))]


def extract_knee_point(pareto_objectives: np.ndarray | Sequence[Sequence[float]]) -> dict[str, Any]:
    """Normalized ideal-point compromise, not a curvature estimate.

    Fit the scale on the non-dominated rows only. Constant dimensions
    carry no information. Distances use equal weights on the active axes.
    """
    F=_array(pareto_objectives,2)
    indices=pareto_front_indices(F)
    valid=F[indices]
    lo,hi=valid.min(0),valid.max(0)
    active=hi>lo
    with np.errstate(over="raise",invalid="raise",divide="raise"):
        distances=np.linalg.norm((valid[:,active]-lo[active])/(hi[active]-lo[active]),axis=1)
    pick=int(np.argmin(distances))
    idx=indices[pick]
    return dict(knee_index=idx,knee_objectives=F[idx].tolist(),utopia_distance=float(distances[pick]),
                utopia_point=lo.tolist(),nadir_point=hi.tolist(),
                tied_indices=[j for j,d in zip(indices,distances) if d==distances[pick]],
                active_dimensions=np.flatnonzero(active).tolist())


def epsilon_constraint_2d(
    solve_subproblem: Callable[[float], dict[str, Any] | None],
    f2_min: float,
    f2_max: float,
    *,
    n_points: int = 15,
    constraint_tolerance: float = 0.,
) -> dict[str, Any]:
    """Sample min f1 subject to f2 <= epsilon. Record every failed call.

    Feasibility of the original constraints remains the caller's duty.
    Equal objective vectors are represented once with their grid indices.
    """
    lo,hi,tol=_array([f2_min,f2_max,constraint_tolerance],1)
    if hi<lo or tol<0 or type(n_points) is not int or not 2<=n_points<=100000:
        raise ValueError("Check epsilon range, number of points and absolute tolerance")
    rows=[]
    points={}
    for i,e in enumerate(np.linspace(lo,hi,n_points)):
        eps=float(e)
        status=dict(epsilon=eps,ok=False)
        rows.append(status)
        try:
            sol=solve_subproblem(eps)
            if sol is None:
                status["exit"]="no_solution_reported"
                continue
            if not isinstance(sol,dict):
                raise ValueError("Require a solution record or None")
            if any(sol.get(k,True) is not True for k in ("ok","feasible")):
                status["exit"]=str(sol.get("status","rejected"))[:200]
                continue
            f,g=map(float,_array([sol["f1"],sol["f2"]],1))
            status.update(f1=f,f2=g,violation=max(0.,g-eps))
            if status["violation"]>tol:
                status["exit"]="epsilon_violated"
                continue
            status.update(ok=True,exit="returned")
            p=points.setdefault((f,g),dict(sol,f1=f,f2=g,epsilon=eps,grid_indices=[]))
            p["grid_indices"].append(i)
        except (KeyError,TypeError,ValueError,ArithmeticError,RuntimeError) as exc:
            status["exit"]=f"{type(exc).__name__} {str(exc)[:300]}"
    pairs=list(points)
    front=sorted(pairs[j] for j in pareto_front_indices(pairs))
    return dict(ok=bool(front),total_feasible=sum(row["ok"] for row in rows),
                pareto_count=len(front),pareto_solutions=[points[v] for v in front],
                knee=extract_knee_point(front) if front else None,trials=rows,
                complete_front_proved=False,constraint_tolerance=float(tol))


def solve_milp_knapsack_or_assign(
    costs: Sequence[float], A_ub: Sequence[Sequence[float]], b_ub: Sequence[float],
    *, binary: bool = True, sense: str = "min", upper_bounds: Sequence[float] | None = None,
) -> dict[str, Any]:
    """HiGHS integer proposal. Check bounds and original decimal rows after rounding."""
    from scipy.optimize import Bounds, LinearConstraint, milp
    c=_array(costs,1)
    n=len(c)
    if type(binary) is not bool or sense not in ("max","min"):
        raise ValueError("Use a binary flag and sense min or max")
    if len(b_ub) or len(A_ub):
        A,b=_array(A_ub,2),_array(b_ub,1)
        if A.shape!=(len(b),n):
            raise ValueError("Row dimensions do not match")
    else:
        A,b=np.empty((0,n)),np.empty(0)
    ub=np.full(n,1. if binary else np.inf) if upper_bounds is None else _array(upper_bounds,1)
    if len(ub)!=n or np.any(ub<0) or (binary and np.any(ub>1)):
        raise ValueError("Check upper bounds and the binary domain")
    res=milp(-c if sense=="max" else c,integrality=np.ones(n),
             bounds=Bounds(np.zeros(n),ub),constraints=LinearConstraint(A,-np.inf,b),
             options={"mip_rel_gap":0.})
    result=dict(ok=False,feasible=False,status=res.message,objective=None,x=None,
                max_violation=None,integrality_error=None,row_slacks=None,solver_status=int(res.status))
    if res.x is None or not np.isfinite(res.x).all():
        return result
    error=float(np.max(abs(res.x-np.rint(res.x))))
    x=[round(float(v)) for v in res.x]
    def exact_sum(a):
        return sum((Fraction(str(v))*i for v,i in zip(a,x)),Fraction())
    slacks=[Fraction(str(d))-exact_sum(row) for row,d in zip(A_ub,b_ub)]
    gaps=slacks+[Fraction(i) for i in x]+[Fraction(str(u))-i for i,u in zip(x,ub) if np.isfinite(u)]
    violation=-min(Fraction(),*gaps)
    feasible=violation==0 and error<=1.e-6
    result.update(feasible=feasible,ok=feasible and bool(res.success),objective=float(exact_sum(costs)),
                  x=x,max_violation=float(violation),integrality_error=error,row_slacks=list(map(str,slacks)))
    if not feasible:
        result["status"]="rounded_solution_rejected"
    elif res.success:
        result["status"]="solver_optimal"
    return result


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
        order = np.argsort(sub[:, m],kind="stable")
        span = float(sub[order[-1], m] - sub[order[0], m])
        if not span:
            continue
        dist[order[0]] = np.inf
        dist[order[-1]] = np.inf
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
    vectorized: bool = False,
) -> dict[str, Any]:
    """Deterministic seeded NSGA-II continuous multi-objective optimizer (pure NumPy)."""
    if (type(seed) is not int or seed<0 or type(vectorized) is not bool or
            type(pop_size) is not int or pop_size<4 or type(generations) is not int or generations<1
            or not 0<=crossover_prob<=1 or not math.isfinite(mutation_sigma) or mutation_sigma<0):
        raise ValueError("Check seed, population, generation count and variation settings")
    rng=np.random.default_rng(seed)
    limits=_array(bounds,2)
    if limits.shape[1]!=2 or np.any(limits[:,0]>limits[:,1]):
        raise ValueError("Use ordered lower/upper bounds")
    lo,hi=limits.T
    span=hi-lo
    dim=len(bounds)
    def _eval_pop(rows):
        evaluated=(eval_fn(rows.copy()) if vectorized else [eval_fn(row.copy()) for row in rows])
        values=_array(evaluated,2)
        if values.shape[0]!=len(rows) or values.shape[1]<2:
            raise ValueError("One vector of two or more objectives per decision point")
        return values

    pop=lo+rng.random((pop_size,dim))*span
    F=_eval_pop(pop)
    history=[]
    for step in range(generations):
        ranks=np.empty(pop_size,int)
        density=np.empty(pop_size,float)
        for rank,members in enumerate(_fast_non_dominated_sort(F)):
            ranks[members]=rank
            density[members]=_crowding_distance(F,members)
        idx1,idx2=rng.integers(0,pop_size,size=(2,pop_size))
        preferred=(ranks[idx1]<ranks[idx2]) | ((ranks[idx1]==ranks[idx2]) & (density[idx1]>density[idx2]))
        parents=pop[np.where(preferred,idx1,idx2)]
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
        history.append(dict(generation=step+1,evaluations=pop_size*(step+2),minima=F.min(0).tolist(),
                            unique_points=len(np.unique(F,axis=0))))

    pf_idx = pareto_front_indices(F)
    pf_X = pop[pf_idx]
    pf_F = F[pf_idx]
    order = np.argsort(pf_F[:, 0],kind="stable")
    pf_X = pf_X[order]
    pf_F = pf_F[order]
    return {
        "ok": True,
        "pareto_count": int(len(pf_F)),
        "pareto_x": pf_X.tolist(),
        "pareto_f": pf_F.tolist(),
        "knee": extract_knee_point(pf_F) if len(pf_F) else None,
        "history": history,
        "unique_objectives": int(len(np.unique(pf_F,axis=0))),
        "complete_front_proved": False,
        "seed": seed,
    }

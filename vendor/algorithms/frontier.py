"""Two-objective decisions with fixed evaluation conventions.

Dominance is weak in both criteria and strict in at least one. The reference
point must be fixed before comparing methods, in the original units. Never
re-normalize separately by each method's observed range.
"""
from __future__ import annotations

from fractions import Fraction
from itertools import product
import math
import time


def _num(x):
    if type(x) not in (int,float) or not math.isfinite(x):
        raise ValueError("Supply finite objectives in the declared units")
    return x


def _sign(senses):
    if len(senses) != 2 or any(d not in ("min","max") for d in senses):
        raise ValueError("Pass two directions min or max")
    return tuple(1 if d == "min" else -1 for d in senses)


def _direction(row, sign):
    if len(row) != 2:
        raise ValueError("Two objectives required")
    return tuple(_num(v)*s for v,s in zip(row,sign))


def _sky(rows):
    """Indices in ascending first (minimized) objective, retaining exact ties."""
    ids = []
    last = None
    for i in sorted(range(len(rows)),key=rows.__getitem__):
        p = rows[i]
        if last is None or p[1] < last[1] or p == last:
            ids.append(i)
            last = p
    return ids


def _area(front, ref):
    # Disjoint strips integrated from small to large x. No rounded labels.
    rx, y = map(lambda x:Fraction(str(x)),ref)
    v = Fraction()
    parts = []
    for x1,y1 in dict.fromkeys(front):
        x1,y1 = Fraction(str(x1)),Fraction(str(y1))
        if x1 > rx or y1 > y or x1 == rx or y1 == Fraction(str(ref[1])):
            raise ValueError("Reference must be strictly worse than each efficient point in both criteria")
        parts.append((rx-x1)*(y-y1))
        y = y1
    return sum(parts,v)


def pareto(points, *, senses, reference):
    """Return efficient row indices including ties and exact-decimal area.

    Input contains feasible points only. Efficiency is relative to this set.
    Duplicate outcomes contribute to hypervolume only once.
    """
    s = _sign(senses)
    ref = _direction(reference,s)
    rows = [_direction(p,s) for p in points]
    ids = _sky(rows)
    front = [rows[i] for i in ids]
    area = _area(front,ref)
    return dict(indices=ids,unique=len(set(front)),reference=list(reference),senses=list(senses),
                hypervolume=float(area),hypervolume_exact=str(area))


def _validated(bounds, objectives, constraints, senses, reference):
    sign = _sign(senses)
    _direction(reference,sign)
    n = len(bounds)
    def integer(x):
        if type(x) is not int or abs(x) >= 2**50:
            raise ValueError("Use integer data, scaled before solution")
        return x
    if (not bounds or any(len(b) != 2 or integer(b[0]) > integer(b[1]) for b in bounds)
            or len(objectives) != 2):
        raise ValueError("Need bounded integer variables and two objective vectors")
    for row in constraints:
        if set(row) != {"coef","lower","upper"}:
            raise ValueError("Each row needs coef, lower, upper")
        lo,hi = row["lower"],row["upper"]
        if lo is not None:
            integer(lo)
        if hi is not None:
            integer(hi)
        if (lo is None and hi is None) or (lo is not None and hi is not None and lo > hi):
            raise ValueError("Check constraint interval")
    for c in [*objectives, *(r["coef"] for r in constraints)]:
        if len(c) != n or sum(abs(integer(a))*max(abs(l),abs(u)) for a,(l,u) in zip(c,bounds)) >= 2**50:
            raise ValueError("Check coefficient dimension and integer magnitude")
    return sign


def _dot(a,x):
    return sum(z*w for z,w in zip(a,x))


def _meets(rows,x):
    for r in rows:
        z = _dot(r["coef"],x)
        if ((r["lower"] is not None and z < r["lower"])
                or (r["upper"] is not None and z > r["upper"])):
            return False
    return True


def enumerate_program(bounds, objectives, constraints, *, senses, reference, max_cases=100000):
    """Exhaustive small integer reference. Retain multiplicity of ties.

    Enumerate the full inclusive Cartesian box. Each constraint is {coef,
    lower, upper}; null allows a one-sided bound. Objectives are two vectors
    of integer coefficients. Directions and reference use original signs.
    """
    _validated(bounds,objectives,constraints,senses,reference)
    count = math.prod(u-l+1 for l,u in bounds)
    if type(max_cases) is not int or count > max_cases:
        raise ValueError(f"Enumeration needs {count} assignments; do not silently sample")
    cases = {}
    feasible = 0
    for x in product(*(range(l,u+1) for l,u in bounds)):
        if _meets(constraints,x):
            feasible += 1
            y = tuple(_dot(c,x) for c in objectives)
            if y not in cases:
                cases[y] = dict(x=list(x),objectives=list(y),multiplicity=0)
            cases[y]["multiplicity"] += 1
    pts = list(cases)
    measure = pareto(pts,senses=senses,reference=reference)
    return dict(count=count,feasible_count=feasible,complete=True,
                front=[cases[pts[i]] for i in measure["indices"]],
                hypervolume=measure["hypervolume"],hypervolume_exact=measure["hypervolume_exact"])


def epsilon_program(bounds, objectives, constraints, *, senses, reference, max_points=1000, seconds=30.):
    """Lexicographic epsilon-constraint method for bounded integer programs.

    Solve f1 then f2, fixing f1 at its optimum. Tighten the signed f2 cap by
    one integer unit and repeat. A time limit or point budget is incomplete.
    A sampled epsilon grid would not provide this completion criterion.
    """
    from ortools.sat.python import cp_model as cp
    sign = _validated(bounds,objectives,constraints,senses,reference)
    if _num(seconds) <= 0 or type(max_points) is not int or max_points <= 0:
        raise ValueError("Use a positive time and point budget")
    before = time.monotonic()
    cap = None
    log, front = [], []
    stop = "point_limit"
    while len(front) < max_points:
        m = cp.CpModel()
        variables = [m.new_int_var(l,u,f"x{i}") for i,(l,u) in enumerate(bounds)]
        for r in constraints:
            expr = _dot(r["coef"],variables)
            if r["lower"] is not None:
                m.add(expr >= r["lower"])
            if r["upper"] is not None:
                m.add(expr <= r["upper"])
        targets = [s*_dot(c,variables) for s,c in zip(sign,objectives)]
        if cap is not None:
            m.add(targets[1] <= cap)
        solved = []
        for j,obj in enumerate(targets):
            remaining = seconds-(time.monotonic()-before)
            if remaining <= 0:
                stop = "time_limit"
                break
            m.minimize(obj)
            solver = cp.CpSolver()
            solver.parameters.num_search_workers = 1
            solver.parameters.max_time_in_seconds = remaining
            status = solver.solve(m)
            log.append(dict(upper_signed_second=cap,priority=j+1,status=status.name.lower()))
            if status == cp.INFEASIBLE and not j:
                stop = "exhausted"
                break
            if status in (cp.MODEL_INVALID,cp.INFEASIBLE):
                raise ArithmeticError("Invalid integer program or inconsistent lexicographic optimum")
            if status != cp.OPTIMAL:
                stop = "unproven"
                break
            solved.append(int(solver.value(obj)))
            m.add(obj == solved[-1])
        if len(solved) != 2:
            break
        x = [int(solver.value(v)) for v in variables]
        y = [_dot(c,x) for c in objectives]
        if (not _meets(constraints,x) or not all(l <= a <= u for (l,u),a in zip(bounds,x))
                or _direction(y,sign) != tuple(solved) or cap is not None and solved[1] > cap):
            raise ArithmeticError("Back-substitution failed")
        front.append(dict(x=x,objectives=y))
        cap = solved[1]-1
    r = pareto([p["objectives"] for p in front],senses=senses,reference=reference)
    if r["unique"] != len(front):
        raise ArithmeticError("Repeated or dominated outcome")
    return dict(complete=stop == "exhausted",stop=stop,front=front,log=log,
                hypervolume=r["hypervolume"],hypervolume_exact=r["hypervolume_exact"])


def nsga2(evaluate, bounds, *, senses, reference, inequalities=0, integral=(),
          population=64, generations=50, seed=0):
    """Search for two-objective trade-offs using PyMOO NSGA-II and archive.

    evaluate(x) returns (two objectives, constraint residuals <= 0).
    Arguments and results use the original signs. The model must be
    deterministic. Specify integer coordinates by zero-based index. Rounded
    search can bias boundary sampling. The archive includes one decision
    per distinct nondominated outcome seen, not just the last generation.
    """
    import numpy as np
    from pymoo.core.problem import ElementwiseProblem
    from pymoo.algorithms.moo.nsga2 import NSGA2
    from pymoo.optimize import minimize

    directions = _sign(senses)
    ref = _direction(reference,directions)
    if (not bounds or any(len(b) != 2 or _num(b[0]) >= _num(b[1]) for b in bounds)
            or type(inequalities) is not int or inequalities < 0 or type(seed) is not int or seed < 0
            or type(population) is not int or population < 4
            or type(generations) is not int or generations < 1):
        raise ValueError("Check strict box bounds, random seed and search sizes")
    if (len(set(integral)) != len(integral)
            or any(type(i) is not int or not 0 <= i < len(bounds)
                   or any(type(v) is not int or abs(v) >= 2**50 for v in bounds[i]) for i in integral)):
        raise ValueError("Check the integer coordinates and their bounds")

    counts = dict(evaluations=0,feasible=0)
    archive, seen, history = {}, set(), []
    xl,xu = map(np.array,zip(*bounds))
    def calculate(values):
        answer, violations = evaluate(list(values))
        y, g = np.asarray(answer), np.asarray(violations)
        if (y.shape != (2,) or g.shape != (inequalities,)
                or any(a.dtype.kind not in "iuf" or not np.isfinite(a).all() for a in (y,g))):
            raise ValueError("Each call must return two finite values and one residual per inequality")
        return _direction(y.tolist(),directions),g.tolist()

    class Study(ElementwiseProblem):
        def _evaluate(self,x,out,*args,**kwargs):
            decision = tuple(int(round(z)) if i in integral else float(z) for i,z in enumerate(x))
            if not all(l <= q <= u for q,(l,u) in zip(decision,bounds)):
                raise ArithmeticError("Decision outside the declared search box")
            yr,g = calculate(decision)
            out["F"] = np.asarray(yr,dtype=float)
            if inequalities:
                out["G"] = np.asarray(g,dtype=float)
            counts["evaluations"] += 1
            seen.add(decision)
            if all(v <= 0 for v in g):
                counts["feasible"] += 1
                if yr not in archive or decision < archive[yr]:
                    archive[yr] = decision

    def track(algorithm):
        keys = list(archive)
        keep = [keys[k] for k in _sky(keys)]
        filtered = {k:archive[k] for k in keep}
        archive.clear()
        archive.update(filtered)
        hv = _area(keep,ref)
        if history and hv < Fraction(history[-1]["hypervolume_exact"]):
            raise ArithmeticError("Cumulative hypervolume decreased")
        history.append(dict(generation=int(algorithm.n_gen),**counts,distinct_evaluated=len(seen),size=len(keep),
                            hypervolume=float(hv),hypervolume_exact=str(hv)))

    problem = Study(n_var=len(bounds),n_obj=2,n_ieq_constr=inequalities,xl=xl,xu=xu)
    minimize(problem,NSGA2(pop_size=population),("n_gen",generations),seed=seed,
             verbose=False,callback=track)
    front = []
    for y,x in archive.items():
        fresh, violations = calculate(x)
        if fresh != y or any(v > 0 for v in violations):
            raise ArithmeticError("Final plan changed under re-evaluation")
        front.append(dict(x=list(x),objectives=list(_direction(y,directions)),residuals=violations))
    return dict(front=front,history=history,**counts,seed=seed,population=population,
                reference=list(reference),senses=list(senses),complete=False,distinct_evaluated=len(seen),
                hypervolume=history[-1]["hypervolume"],hypervolume_exact=history[-1]["hypervolume_exact"],
                scope="Feasible evaluated archive. Neither optimality nor infeasibility is certified.")


def compare_program(bounds, objectives, constraints, *, senses, reference,
                    seeds, population=32, generations=20, max_cases=100000):
    """Challenge every NSGA-II run with complete enumeration on a small box.

    Use the same box, constraints, directions, reference and evaluation
    budget. Report ALL seeds. The exact oracle costs extra and is not a
    competing run under the search budget.
    """
    if (not seeds or len(set(seeds)) != len(seeds)
            or any(type(s) is not int or s < 0 for s in seeds)):
        raise ValueError("Supply a nonempty list of distinct nonnegative seeds")
    exact = enumerate_program(bounds,objectives,constraints,senses=senses,reference=reference,max_cases=max_cases)
    truth = {tuple(v["objectives"]) for v in exact["front"]}
    oracle = Fraction(exact["hypervolume_exact"])
    count = sum(r[key] is not None for r in constraints for key in ("lower","upper"))
    fixed = {i:l for i,(l,u) in enumerate(bounds) if l == u}
    free = [i for i in range(len(bounds)) if i not in fixed]
    def restore(x):
        stream = iter(x)
        return [fixed[i] if i in fixed else next(stream) for i in range(len(bounds))]
    def evaluate(decision):
        x = restore(decision)
        y = [_dot(a,x) for a in objectives]
        g = []
        for r in constraints:
            z = _dot(r["coef"],x)
            if r["lower"] is not None:
                g.append(r["lower"]-z)
            if r["upper"] is not None:
                g.append(z-r["upper"])
        return y,g
    if not free:
        raise ValueError("All decisions are fixed; use enumeration directly")
    runs = []
    for s in seeds:
        res = nsga2(evaluate,[bounds[i] for i in free],senses=senses,reference=reference,
                    integral=list(range(len(free))),inequalities=count,population=population,
                    generations=generations,seed=s)
        for row in res["front"]:
            row["x"] = restore(row["x"])
        got = {tuple(v["objectives"]) for v in res["front"]}
        area = Fraction(res["hypervolume_exact"])
        if area > oracle:
            raise ArithmeticError("Search exceeds the exhaustive reference hypervolume")
        runs.append(dict(res,missed=[list(v) for v in sorted(truth-got)],
                         dominated=[list(v) for v in sorted(got-truth)],
                         coverage=len(truth & got)/len(truth) if truth else None,
                         area_ratio=float(area/oracle) if oracle else None,
                         hv_gap=float(oracle-area)))
    return dict(exact=exact,runs=runs,requested_evaluations=population*generations,
                all_equal=all(not r["missed"] and not r["dominated"] for r in runs))


def preference_intervals(points, *, senses, scales, units):
    """Exact weight intervals for two criteria on a finite feasible list.

    The first objective gets (1-w), the second w, after direction and
    division by the fixed positive *physical* scales. Includes singleton
    ties and dominated decisions optimal only at w=0 or w=1. Unsupported
    non-dominated points cannot be found by trying more linear weights.
    """
    direction=_sign(senses)
    if (not points or len(scales)!=2 or isinstance(units,str) or len(units)!=2 or
            not all(isinstance(u,str) and u.strip() for u in units)):
        raise ValueError("Declare two units and two positive physical scales")
    scale=[Fraction(str(_num(v))) for v in scales]
    if min(scale)<=0:
        raise ValueError("Nonpositive scale")
    values=[tuple(Fraction(str(a))/s for a,s in zip(_direction(row,direction),scale)) for row in points]
    # Lines a+(b-a)w enter the lower envelope in decreasing slope order.
    # Keep the best intercept for parallel lines, retaining identical rows.
    by_slope={}
    for a,b in values:
        by_slope[b-a]=min(by_slope.get(b-a,a),a)
    stack=[]
    for slope,a in sorted(by_slope.items(),reverse=True):
        while stack:
            m,c,start=stack[-1]
            w=(a-c)/(m-slope)
            if start is None or w>=start:
                break
            stack.pop()
        stack.append((slope,a,w if stack else None))
    intervals={}
    for j,(m,c,start) in enumerate(stack):
        lo=max(Fraction(),start) if start is not None else Fraction()
        hi=min(Fraction(1),stack[j+1][2]) if j+1<len(stack) else Fraction(1)
        if lo<=hi:
            intervals[(c,c+m)]=(lo,hi)
    efficient=set(_sky(values))
    ties={}
    options=[]
    for i,pair in enumerate(values):
        segment=intervals.get(pair)
        if segment:
            for q in set(segment):
                ties.setdefault(q,[]).append(i)
        label=("unsupported" if i in efficient else "dominated") if not segment else (
               "interval" if segment[0]<segment[1] else "point" if i in efficient else "zero_weight_only")
        options.append(dict(index=i,efficient=i in efficient,status=label,
                            interval=list(map(str,segment)) if segment else None))
    return dict(units=list(units),scales=list(scales),senses=list(senses),options=options,
                boundaries=[dict(weight=str(w),indices=ties[w]) for w in sorted(ties)],
                scope="Finite supplied alternatives only. Endpoints allow zero weights. "
                      "Scale choices change the meaning of equal weights.")

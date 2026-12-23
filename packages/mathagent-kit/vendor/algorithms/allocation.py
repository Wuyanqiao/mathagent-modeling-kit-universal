"""Local LP/MILP, shift staffing and capacitated vehicle routing with checks.

All calendars use the same integer tick on one absolute timeline, not hours
modulo a day. Convert durations and units before solving; retain the conversion
and its effect on feasibility in the report. No implicit dropping penalties.
"""
from __future__ import annotations

from fractions import Fraction
from itertools import combinations
import math


def _num(x):
    if type(x) not in (int, float) or not math.isfinite(x):
        raise ValueError("Pass finite real numbers, not status codes or booleans")
    return x


def _tick(x, lo=0):
    if type(x) is not int or x < lo or x >= 2**50:
        raise ValueError("Use bounded integers on one common scale")
    return x


def _label(x):
    if not isinstance(x, str) or not x.strip() or x != x.strip():
        raise ValueError("Use explicit identifiers and units")
    return x


def _records(rows, keys, *, optional=()):
    if not isinstance(rows, (list, tuple)) or not rows:
        raise ValueError("Provide a nonempty list of records")
    table = {}
    for r in rows:
        if not isinstance(r, dict) or not keys <= set(r) or set(r)-keys-set(optional):
            raise ValueError(f"Expected {sorted(keys)}, optional {sorted(optional)}")
        name = _label(r["id"])
        if name in table:
            raise ValueError("Repeated identifier")
        table[name] = r
    return table


def _q(x):
    return Fraction(str(_num(x)))


def _validate(model):
    common = {"id","lower","upper","unit","tolerance"}
    if set(model) != {"sense","cost","unit","variables","rows"} or model["sense"] not in ("min","max"):
        raise ValueError("Specify sense min/max, linear cost, objective unit, variables and constraints")
    _label(model["unit"])
    vars_ = _records(model["variables"], common | {"kind"})
    rows = _records(model["rows"], common | {"coef"})
    for r in list(vars_.values()) + list(rows.values()):
        _label(r["unit"])
        lo, hi = r["lower"], r["upper"]
        if lo is not None:
            _num(lo)
        if hi is not None:
            _num(hi)
        if (lo is not None and hi is not None and lo > hi) or _num(r["tolerance"]) < 0:
            raise ValueError("Check ordered bounds and physical tolerances")
        if "kind" in r:
            if r["kind"] not in ("continuous","integer","binary"):
                raise ValueError("Use binary, integer or continuous")
            if r["kind"] == "binary" and (lo not in (0,1) or hi not in (0,1)):
                raise ValueError("Binary variables require explicit bounds in {0,1}")
            if r["kind"] != "continuous" and r["tolerance"] >= .5:
                raise ValueError("Integer tolerance must resolve adjacent integers")
        elif lo is None and hi is None:
            raise ValueError("An unconstrained row is not a constraint")
    for row in [model["cost"], *(r["coef"] for r in rows.values())]:
        if not isinstance(row, dict) or not set(row) <= set(vars_):
            raise ValueError("Use a mapping keyed by existing variable IDs")
        for a in row.values():
            _num(a)
    return vars_, rows


def audit_linear(model, solution, *, claimed=None, objective_tolerance=0):
    """Re-evaluate original bounds, integrality, rows and objective exactly
    on the decimal text of delivered values. Does not establish optimality.

    model: sense=min/max, unit, cost keyed by variable id, variables and
    rows. Each record has id, lower, upper (null denotes an infinite bound),
    unit and absolute tolerance. Variables add kind (binary/integer/continuous).
    Rows add coef keyed by variable id. Use lower=upper for equality.
    """
    variables, rows = _validate(model)
    if not isinstance(solution, dict) or set(solution) != set(variables):
        raise ValueError("Return every decision exactly once")
    values = {k:_q(x) for k, x in solution.items()}
    def evaluate(weights):
        return sum((_q(w)*values[k] for k, w in weights.items()), Fraction())
    checks = []
    def add(kind, spec, v, *, integer=False):
        lo, hi = spec["lower"], spec["upper"]
        distance = abs(v-round(v)) if integer else Fraction()
        lower = _q(lo)-v if lo is not None else None
        upper = v-_q(hi) if hi is not None else None
        residual = max(distance, lower or 0, upper or 0)
        checks.append(dict(id=spec["id"],kind=kind,unit=spec["unit"],value=float(v),exact=str(v),
                           lower_residual=None if lower is None else float(lower),
                           upper_residual=None if upper is None else float(upper),
                           integrality_error=float(distance), violation=float(residual),
                           tolerance=spec["tolerance"],passed=residual <= _q(spec["tolerance"])))
    for k, v in variables.items():
        add("variable", v, values[k], integer=v["kind"] != "continuous")
    for v in rows.values():
        add("constraint", v, evaluate(v["coef"]))
    objective = evaluate(model["cost"])
    if _num(objective_tolerance) < 0:
        raise ValueError("Invalid objective tolerance")
    agrees = None if claimed is None else abs(_q(claimed)-objective) <= _q(objective_tolerance)
    return dict(feasible=all(r["passed"] for r in checks),checks=checks,
                failed=[(r["kind"] + "/" + r["id"]) for r in checks if not r["passed"]],
                objective=float(objective),objective_exact=str(objective),unit=model["unit"],matches=agrees)


def linear(model, *, seconds=30., mip_gap=0.):
    """Solve a declared LP/MILP with HiGHS; back-substitute the published plan.

    A time limit without an incumbent is unknown, not an infeasibility proof.
    Numerical solver status is distinct from a mathematical certificate.
    """
    import numpy as np
    from scipy.optimize import Bounds, LinearConstraint, milp
    from scipy.sparse import coo_matrix
    variables, rows = _validate(model)
    if _num(seconds) <= 0 or not 0 <= _num(mip_gap) < 1:
        raise ValueError("Check solve time and requested gap")
    sign = 1 if model["sense"] == "min" else -1
    loc = {k:i for i, k in enumerate(variables)}
    def bounds(data):
        return ([r["lower"] if r["lower"] is not None else -np.inf for r in data.values()],
                [r["upper"] if r["upper"] is not None else np.inf for r in data.values()])
    ix, jx, coef = [], [], []
    for i, row in enumerate(rows.values()):
        for key, value in row["coef"].items():
            ix.append(i)
            jx.append(loc[key])
            coef.append(float(value))
    matrix = coo_matrix((coef,(ix,jx)),shape=(len(rows),len(variables))).tocsc()
    res = milp([sign*model["cost"].get(k,0.) for k in variables],
               integrality=[int(v["kind"] != "continuous") for v in variables.values()],
               bounds=Bounds(*bounds(variables)),constraints=LinearConstraint(matrix,*bounds(rows)),
               options={"time_limit":seconds,"mip_rel_gap":mip_gap})
    def optional(key):
        z = getattr(res,key,None)
        return float(z) if z is not None and math.isfinite(z) else None
    bound = optional("mip_dual_bound")
    status = {0:"solver_optimal",1:"limit",2:"solver_infeasible",3:"solver_unbounded"}.get(res.status,"unknown")
    if res.status == 0 and (optional("mip_gap") or 0) > 0:
        status = "gap_terminated"
    report = dict(status=status,message=res.message,gap=optional("mip_gap"),bound=sign*bound if bound is not None else None)
    if res.x is None:
        return dict(report, solution=None,feasible=False if res.status == 2 else None,objective=None)
    raw = dict(zip(variables,map(float,res.x)))
    answer = {k:(v if variables[k]["kind"] == "continuous" else round(v)) for k,v in raw.items()}
    value = sign*res.fun
    audit = audit_linear(model,answer,claimed=float(value),objective_tolerance=1e-8*max(1,abs(value)))
    report["termination"] = status
    if not audit["feasible"] or not audit["matches"]:
        report["status"] = "failed_backcheck"
    return dict(report,solution=answer,raw=raw,feasible=audit["feasible"],audit=audit,
                objective=audit["objective"],solver_objective=float(value))


def _solve(cp, model, seconds):
    if _num(seconds) <= 0:
        raise ValueError("Set a positive solver time limit")
    errors = model.validate()
    if errors:
        raise ValueError("Invalid integer model: " + errors[:400])
    solver = cp.CpSolver()
    solver.parameters.num_search_workers = 1
    solver.parameters.random_seed = 0
    solver.parameters.max_time_in_seconds = seconds
    status = solver.solve(model)
    ok = status in (cp.FEASIBLE, cp.OPTIMAL)
    result = dict(status=status.name.lower(),feasible=True if ok else False if status == cp.INFEASIBLE else None,
                  objective=solver.objective_value if ok else None,
                  bound=solver.best_objective_bound if ok else None,branches=solver.num_branches)
    return (solver if ok else None), result


def _workers(workers, shifts):
    staff = _records(workers, {"id","min_work","max_work","rest"},optional={"max_shifts"})
    jobs = _records(shifts, {"id","start","end","need","cost"})
    for w in staff.values():
        if _tick(w["min_work"]) > _tick(w["max_work"]):
            raise ValueError("Invalid work interval")
        _tick(w["rest"])
        _tick(w.get("max_shifts",len(jobs)))
    for s in jobs.values():
        if _tick(s["end"]) <= _tick(s["start"]):
            raise ValueError("End must follow start on an absolute clock")
        _tick(s["need"],1)
        if not isinstance(s["cost"],dict) or not set(s["cost"]) <= set(staff):
            raise ValueError("Name qualified and available workers only")
        for c in s["cost"].values():
            _tick(c,-2**50)
    return staff,jobs


def check_shifts(workers, shifts, assignment):
    """Rebuild coverage, eligibility, rest, working time and costs from a roster."""
    staff, jobs = _workers(workers,shifts)
    if not isinstance(assignment,dict) or set(assignment) != set(jobs):
        raise ValueError("Every shift needs a roster")
    totals, errors = {}, []
    cost = 0
    for k, names in assignment.items():
        if not isinstance(names,list) or not set(names) <= set(staff):
            raise ValueError("Supply a list of worker identifiers")
        s = jobs[k]
        if len(set(names)) != s["need"] or len(names) != s["need"]:
            errors.append(["coverage",k])
        for w in names:
            if w not in s["cost"]:
                errors.append(["eligibility",k,w])
            else:
                cost += s["cost"][w]
    for w, spec in staff.items():
        assigned = sorted((jobs[k] for k, names in assignment.items() if w in names), key=lambda s:s["start"])
        totals[w] = sum(s["end"]-s["start"] for s in assigned)
        if not spec["min_work"] <= totals[w] <= spec["max_work"]:
            errors.append(["working_time",w])
        if len(assigned) > spec.get("max_shifts",len(jobs)):
            errors.append(["shift_limit",w])
        for a, b in zip(assigned,assigned[1:]):
            if b["start"]-a["end"] < spec["rest"]:
                errors.append(["rest",w,a["id"],b["id"]])
    return dict(feasible=not errors,violations=errors,work=totals,cost=cost if not errors else None)


def staff_shifts(workers, shifts, *, seconds=30.):
    """Minimum-cost roster on fixed, absolute-time shifts with mandatory breaks.

    Workers: id, min_work, max_work, rest and optional max_shifts. Shifts:
    id, start, end, need (exact headcount), cost (integer costs keyed by
    eligible and available worker). No unqualified substitutes.
    """
    from ortools.sat.python import cp_model as cp
    staff, jobs = _workers(workers,shifts)
    m = cp.CpModel()
    x = {(w,k):m.new_bool_var(f"x{j}_{i}") for j,(k,s) in enumerate(jobs.items())
         for i,w in enumerate(s["cost"])}
    for k, s in jobs.items():
        m.add(sum(x[w,k] for w in s["cost"]) == s["need"])
    for w, spec in staff.items():
        eligible = [s for k,s in jobs.items() if (w,k) in x]
        total = sum((s["end"]-s["start"])*x[w,s["id"]] for s in eligible)
        m.add(total >= spec["min_work"])
        m.add(total <= spec["max_work"])
        m.add(sum(x[w,s["id"]] for s in eligible) <= spec.get("max_shifts",len(jobs)))
        for a, b in combinations(eligible,2):
            if min(a["end"],b["end"])+spec["rest"] > max(a["start"],b["start"]):
                m.add(x[w,a["id"]]+x[w,b["id"]] <= 1)
    m.minimize(sum(jobs[k]["cost"][w]*v for (w,k),v in x.items()))
    solver, result = _solve(cp,m,seconds)
    if solver is None:
        return dict(result,assignment=None)
    assignments = {k:[w for w in jobs[k]["cost"] if solver.value(x[w,k])] for k in jobs}
    audit = check_shifts(workers,shifts,assignments)
    if not audit["feasible"] or audit["cost"] != result["objective"]:
        raise ArithmeticError("Independent roster check failed")
    return dict(result,assignment=assignments,audit=audit)


def _delivery(customers,vehicles,travel,cost):
    jobs = _records(customers,{"id","open","close","demand","service"},optional={"eligible"})
    fleet = _records(vehicles,{"id","start","end","capacity","fixed_cost"})
    for r in jobs.values():
        if _tick(r["open"]) > _tick(r["close"]):
            raise ValueError("Empty service window")
        _tick(r["demand"])
        _tick(r["service"])
        if "eligible" in r and (not isinstance(r["eligible"],list) or not set(r["eligible"]) <= set(fleet)):
            raise ValueError("Unknown vehicle")
    for r in fleet.values():
        if _tick(r["start"]) > _tick(r["end"]):
            raise ValueError("Empty vehicle window")
        _tick(r["capacity"])
        _tick(r["fixed_cost"])
    n = len(jobs)+1
    for matrix in (travel,cost):
        if len(matrix) != n or any(len(row) != n for row in matrix):
            raise ValueError("Supply square matrices, depot first then customers in input order")
        for i,row in enumerate(matrix):
            for j,v in enumerate(row):
                if _tick(v) and i == j:
                    raise ValueError("Self-travel must be zero")
    return jobs,fleet


def check_routes(customers, vehicles, travel, cost, routes):
    """Replay ordered stops from each vehicle's earliest departure.

    Earliest arrivals with waiting are conclusive for these fixed,
    time-independent travel times and service-start windows only.
    """
    jobs,fleet = _delivery(customers,vehicles,travel,cost)
    if not isinstance(routes,dict) or set(routes) != set(fleet):
        raise ValueError("List every vehicle, using [] for idle vehicles")
    idx = {k:i+1 for i,k in enumerate(jobs)}
    counts = dict.fromkeys(jobs,0)
    errors, records = [], {}
    total = 0
    for v, route in routes.items():
        if not isinstance(route,list) or not set(route) <= set(jobs):
            raise ValueError("Use customer identifiers without depot markers")
        vehicle = fleet[v]
        t, start, used = vehicle["start"], 0, 0
        amount = vehicle["fixed_cost"] if route else 0
        stops = []
        for k in route:
            kx = idx[k]
            counts[k] += 1
            job = jobs[k]
            arrival = t+travel[start][kx]
            began = max(job["open"],arrival)
            if v not in job.get("eligible",fleet):
                errors.append(["vehicle",v,k])
            if began > job["close"]:
                errors.append(["window",v,k,began-job["close"]])
            used += job["demand"]
            cost_leg = cost[start][kx]
            amount += cost_leg
            t = began+job["service"]
            stops.append(dict(id=k,arrival=arrival,start=began,wait=began-arrival,
                              slack=job["close"]-began,leave=t,cumulative=used,cost_in=cost_leg))
            start = kx
        t += travel[start][0]
        amount += cost[start][0]
        if t > vehicle["end"]:
            errors.append(["return",v,t-vehicle["end"]])
        if used > vehicle["capacity"]:
            errors.append(["capacity",v,used-vehicle["capacity"]])
        records[v] = dict(stops=stops,load=used,return_at=t,return_slack=vehicle["end"]-t,
                          cost=amount,cost_home=cost[start][0])
        total += amount
    errors.extend(["visits",k,n] for k,n in counts.items() if n != 1)
    return dict(feasible=not errors,violations=errors,visits=counts,vehicles=records,
                cost=total if not errors else None)


def vrptw(customers, vehicles, travel, cost, *, seconds=60.):
    """Single-depot capacitated routing with waiting and integer inputs.

    Customers: id, open, close (inclusive bounds on service START), demand,
    service, optional eligible vehicle IDs. Vehicles: id, start, end (latest
    depot return), capacity and fixed_cost. Travel times and additive costs
    are separate nonnegative matrices, depot index 0 then customers in input
    order. Each vehicle makes at most one trip, empty routes are free. CP-SAT
    with circuits for small to moderate cases. Check incumbent AND bound.
    """
    from ortools.sat.python import cp_model as cp
    jobs,fleet = _delivery(customers,vehicles,travel,cost)
    m = cp.CpModel()
    arcs, visits = {}, {k:[] for k in jobs}
    objective = []
    names = [None]+list(jobs)
    previous = {}
    for a, (v, specs) in enumerate(fleet.items()):
        active = m.new_bool_var(f"u{a}")
        objective.append(active*specs["fixed_cost"])
        circuit = [(0,0,active.Not())]
        used, at = {}, {}
        for i, k in enumerate(names[1:],1):
            row = jobs[k]
            use = m.new_bool_var(f"use{a}_{i}")
            m.add(use <= active)
            used[i] = use
            visits[k].append(use)
            if v not in row.get("eligible",fleet) or row["demand"] > specs["capacity"]:
                m.add(use == 0)
            at[i] = m.new_int_var(row["open"],row["close"],f"at{a}_{i}")
            circuit.append((i,i,use.Not()))
        m.add(sum(jobs[names[i]]["demand"]*u for i,u in used.items()) <= specs["capacity"])
        m.add(sum(used.values()) >= active)
        # Identical vehicles are interchangeable only if eligibility matches.
        # Sort them by the minimum served index, with unused vehicles last.
        signature = (specs["start"],specs["end"],specs["capacity"],specs["fixed_cost"],
                     tuple(v in r.get("eligible",fleet) for r in customers))
        smallest = m.new_int_var(1,len(names),f"first{a}")
        m.add_min_equality(smallest, [len(names)-(len(names)-i)*u for i,u in used.items()])
        if signature in previous:
            m.add(previous[signature] <= smallest)
        previous[signature] = smallest
        arcs[v] = {}
        for i, k in enumerate(names):
            depart = (at[i]+jobs[k]["service"]) if i else specs["start"]
            earliest = (jobs[k]["open"]+jobs[k]["service"]) if i else specs["start"]
            for j, q in enumerate(names):
                if i == j or earliest+travel[i][j] > (jobs[q]["close"] if j else specs["end"]):
                    continue
                z = m.new_bool_var(f"arc{a}_{i}_{j}")
                arcs[v][i,j] = z
                circuit.append((i,j,z))
                deadline = at[j] if j else specs["end"]
                m.add(depart+travel[i][j] <= deadline).only_enforce_if(z)
                objective.append(cost[i][j]*z)
        m.add_circuit(circuit)
    for choices in visits.values():
        m.add_exactly_one(choices)
    m.minimize(sum(objective))
    solver, result = _solve(cp,m,seconds)
    if solver is None:
        return dict(result,routes=None)
    routes = {}
    for v, edges in arcs.items():
        nxt = {i:j for (i,j), z in edges.items() if solver.value(z)}
        route = []
        i = nxt.get(0,0)
        while i:
            if len(route) >= len(jobs):
                raise ArithmeticError("Cycle does not return to depot")
            route.append(names[i])
            i = nxt[i]
        if len(nxt) != len(route)+bool(route):
            raise ArithmeticError("Unreachable components in selected arcs")
        routes[v] = route
    audit = check_routes(customers,vehicles,travel,cost,routes)
    if not audit["feasible"] or audit["cost"] != result["objective"]:
        raise ArithmeticError("Independent route feasibility or objective check failed")
    return dict(result,routes=routes,audit=audit)


def euclidean_routes(customers, vehicles, coordinates, *, scale=10000, speed=1,
                     seconds_each=30., decimals=2):
    """Bound continuous-distance routing by two integer programs.

    Minimize vehicle count first, then Euclidean distance. Coordinates are
    in depot-then-customer order; speed is distance per clock tick. Use the
    vrptw customer and vehicle schema but omit fixed_cost. Supply integer
    clock readings and integer loads; coordinates and speed can be decimal.
    All durations are independent of departure time. A rounded-down time
    model relaxes feasibility, a rounded-up one tightens it. Bound distances
    separately in distance units. Always return both statuses and integer
    brackets; do not infer a real optimum solely from one scaled solver.
    """
    _tick(scale,1)
    if type(decimals) is not int or not 0 <= decimals <= 12 or _num(speed) <= 0:
        raise ValueError("Use a positive speed and valid display precision")
    if any(set(v) != {"id","start","end","capacity"} for v in vehicles):
        raise ValueError("Vehicle count has priority, omit fixed_cost")
    if (len(coordinates) != len(customers)+1 or len(coordinates[0]) < 1
            or any(len(row) != len(coordinates[0]) for row in coordinates)):
        raise ValueError("Supply rectangular coordinates including the depot")
    points = [tuple(_q(x) for x in row) for row in coordinates]
    sq = [[sum((xi-yi)**2 for xi,yi in zip(x,y)) for y in points] for x in points]
    def root(z,up):
        q = math.isqrt(z.numerator//z.denominator)
        return q+int(up and q*q < z)
    def matrix(divisor,up):
        return [[root(w*scale**2/divisor**2,up) for w in row] for row in sq]
    high = matrix(Fraction(1),True)
    penalty = (len(customers)+len(vehicles))*max(map(max,high))+1
    _tick(penalty,1)
    if penalty*(len(vehicles)+1) >= 2**52:
        raise ValueError("Reduce scale to preserve the integer objective in solver output")
    clients = [dict(c,open=scale*_tick(c["open"]),close=scale*_tick(c["close"]),
                    service=scale*_tick(c["service"])) for c in customers]
    fleet = [dict(v,start=scale*_tick(v["start"]),end=scale*_tick(v["end"]),fixed_cost=penalty)
             for v in vehicles]
    price = matrix(Fraction(1),False)
    records = {}
    for name,up in (("lower",False),("upper",True)):
        travel = matrix(_q(speed),up)
        result = vrptw(clients,fleet,travel,high if up else price,seconds=seconds_each)
        if result["feasible"]:
            n = sum(bool(v) for v in result["routes"].values())
            result["vehicles"] = n
            result["distance_ticks"] = int(result["objective"])-penalty*n
        records[name] = result
    low,high_result = records["lower"],records["upper"]
    summary = dict(runs=records,scale=scale,vehicle_penalty=penalty,vehicles=None,distance_ticks=None,
                   feasible=False if low["feasible"] is False else None,rounded=None,
                   precision=decimals,plan=None,
                   scope="Lower run is a relaxation, its route can violate actual windows. "
                         "Upper route is feasible; only coincident brackets support rounded digits.")
    if not high_result["feasible"]:
        return summary
    if low["feasible"] is False:
        raise ArithmeticError("Relaxation cannot exclude a feasible inner route")
    n = high_result["vehicles"]
    summary.update(feasible=True,plan=high_result["routes"])
    if low["bound"] is not None:
        lower = math.floor(low["bound"])
        if lower > high_result["objective"]:
            raise ArithmeticError("Inverted distance bounds")
        if lower//penalty == n:
            left, right = lower-n*penalty, high_result["distance_ticks"]
            summary.update(vehicles=n,distance_ticks=[left,right])
            ends = [round(Fraction(x,scale),decimals) for x in (left,right)]
            if ends[0] == ends[1]:
                summary["rounded"] = float(ends[0])
    return summary


# Deterministic equivalents. Preserve original rows, units and finite-scenario
# probabilities so that checks need not trust the auxiliary variables.
_AUX = "__plan_"


def _first(model):
    from copy import deepcopy
    variables, rows = _validate(model)
    if any(name.startswith(_AUX) for name in [*variables, *rows]):
        raise ValueError("Use names outside the reserved __plan_ namespace")
    return variables, rows, deepcopy(model)


def _add(m, name, unit, *, coef=None, lo=0, hi=None, binary=False, tol=0.):
    base = dict(id=_AUX + name, unit=unit, lower=lo, upper=hi, tolerance=tol)
    if coef is None:
        m["variables"].append(dict(base, kind="binary" if binary else "continuous"))
    else:
        m["rows"].append(dict(base, coef=coef))
    return base["id"]


def _variable(values, row):
    return sum((_q(v) * _q(values[name]) for name, v in row.items()), Fraction())


def _scenarios(scenarios, extra):
    _records(scenarios, {"id", "probability"} | set(extra))
    ps = [Fraction(str(s["probability"])) for s in scenarios]
    if min(ps) <= 0 or sum(ps) != 1:
        raise ValueError("Positive scenario masses must sum exactly to one. Use ratios such as '1/3'.")
    return ps


def _result(model, expanded, seconds):
    result = linear(expanded, seconds=seconds)
    values = result.get("solution")
    decision = None if not values else {v["id"]:values[v["id"]] for v in model["variables"]}
    original = None if not decision else audit_linear(model, decision)
    return dict(decision=decision, original=original, solver=result, equivalent=expanded,
                accepted=bool(original and original["feasible"] and result["status"] == "solver_optimal"))


def budgeted(model, rows, *, seconds=30.):
    """Protect selected upper rows against independent row budgets of coefficient increases.

    rows maps row IDs to {deviation: {variable: maximum increase}, gamma: ...}.
    Applied variables must be nonnegative. With gamma=k+f the adversary may
    raise k coefficients fully and one by f. A row-wise worst case does not
    assert simultaneous realization of all losses or a violation probability.
    """
    variables, original, expanded = _first(model)
    if not isinstance(rows, dict) or not rows or set(rows) - set(original):
        raise ValueError("Identify every protected row")
    for j, (name, rule) in enumerate(rows.items()):
        row = original[name]
        if (set(rule) != {"gamma", "deviation"} or row["upper"] is None
                or row["lower"] is not None):
            raise ValueError("Protect upper inequalities only. Specify gamma and deviation.")
        dev, gamma = rule["deviation"], _num(rule["gamma"])
        if (not dev or not 0 <= gamma <= len(dev) or not set(dev) <= variables.keys()
                or any(variables[k]["lower"] is None or variables[k]["lower"] < 0
                       or _num(d) < 0 for k, d in dev.items())):
            raise ValueError("Check budget range and nonnegative increases and variables")
        unit = row["unit"]
        price = _add(expanded, f"p{j}", unit)
        terms = {**row["coef"], price:gamma}
        for i,(k,d) in enumerate(dev.items()):
            slack = _add(expanded, f"q{j}_{i}", unit)
            _add(expanded, f"dual{j}_{i}", unit, coef={price:1, slack:1, k:-d}, tol=row["tolerance"])
            terms[slack] = 1
        _add(expanded, f"worst{j}", unit, coef=terms, lo=None,
             hi=row["upper"], tol=row["tolerance"])
    report = _result(model, expanded, seconds)
    decision = report["decision"]
    checks = []
    if decision:
        dual = report["solver"]["solution"].copy()
        for j,(name,rule) in enumerate(rows.items()):
            row, left = original[name], _q(rule["gamma"])
            shocks, extra = {}, Fraction()
            loss = {k:_q(d)*_q(decision[k]) for k,d in rule["deviation"].items()}
            # Direct dual minimizer at the next order statistic. It avoids
            # relying on a floating point slack when the tolerance is zero.
            ordered = sorted(loss.values(), reverse=True) + [Fraction()]
            price = max(0, ordered[int(left)])
            dual[_AUX+f"p{j}"] = float(price)
            for i,v in enumerate(loss.values()):
                dual[_AUX+f"q{j}_{i}"] = float(max(0,v-price))
            for k in sorted(loss, key=loss.get, reverse=True):
                frac = min(1,left) if loss[k] > 0 else 0
                shocks[k] = str(frac)
                extra += loss[k]*frac
                left -= frac
            value = _variable(decision,row["coef"]) + extra
            margin = _q(row["upper"]) - value
            checks.append(dict(row=name, unit=row["unit"], shock=shocks, premium=str(extra),
                               value=str(value), margin=str(margin), passed=margin >= -_q(row["tolerance"])))
            report["accepted"] &= checks[-1]["passed"]
        result = report["solver"]
        if result["status"] == "failed_backcheck" and result["termination"] == "solver_optimal":
            # Preserve the original failed check, and require the exact same
            # decision, full feasible witness and unchanged objective.
            witness = audit_linear(expanded,dual,claimed=result["solver_objective"],
                                   objective_tolerance=0)
            report["dual_witness"] = {"values":dual,"audit":witness}
            report["accepted"] = bool(report["original"]["feasible"]
                                      and all(c["passed"] for c in checks)
                                      and witness["feasible"] and witness["matches"])
    return dict(report, worst_rows=checks, scope="coefficient increases with row-specific budgets")


def joint_chance(model, scenarios, *, max_probability, seconds=30.):
    """Protect simultaneous upper inequalities under a declared finite law.

    Each scenario has id, probability, and limits (a list of allocation rows,
    upper bounds only). One binary per scenario covers all its inequalities.
    Big-M is derived separately from the box for each row and checked again
    against actual violations. No population guarantee outside this law.
    """
    variables, _, expanded = _first(model)
    ps = _scenarios(scenarios, {"limits"})
    budget = Fraction(str(max_probability))
    if not 0 <= budget < 1:
        raise ValueError("Set maximum violation probability in [0,1)")
    denominator = math.lcm(*(p.denominator for p in [*ps, budget]))
    if denominator >= 2**42:
        raise ValueError("Use coarser justified probability masses to preserve integer discrimination")
    costs, relaxations = {}, []
    for i,(scenario,p) in enumerate(zip(scenarios, ps)):
        limits = _validate(dict(model,rows=scenario["limits"]))[1]
        switch = _add(expanded, f"skip{i}", "switch", binary=True, hi=1)
        costs[switch] = int(p * denominator)
        for j, row in enumerate(limits.values()):
            if row["upper"] is None or row["lower"] is not None:
                raise ValueError("Use scenario upper rows only")
            peak = Fraction()
            for k,a in row["coef"].items():
                if a:
                    bound = variables[k]["upper" if a>0 else "lower"]
                    if bound is None:
                        raise ValueError(f"Need a finite box for {k} to derive M")
                    peak += _q(a)*_q(bound)
            M = max(Fraction(),peak-_q(row["upper"]))
            m = float(M)
            if _q(m) < M:
                m = math.nextafter(m,math.inf)
            relaxations.append(dict(scenario=scenario["id"], row=row["id"], M=m, unit=row["unit"]))
            _add(expanded,f"limit{i}_{j}",row["unit"],coef={**row["coef"],switch:-m},
                 lo=None,hi=row["upper"],tol=row["tolerance"])
    _add(expanded,"risk","mass ticks",coef=costs,lo=None,hi=int(budget*denominator))
    report = _result(model,expanded,seconds)
    x, violations, mass = report["decision"], [], None
    if x:
        mass = Fraction()
        for scenario,p in zip(scenarios,ps):
            check = audit_linear(dict(model, rows=scenario["limits"]),x)
            if not check["feasible"]:
                mass += p
                violations.append(dict(id=scenario["id"],probability=str(p),failed=check["failed"]))
        report["accepted"] &= mass <= budget
    return dict(report,violations=violations,actual_probability=None if mass is None else str(mass),
                big_m=relaxations,scope="joint, finite scenarios only. Recheck independently on new data")


def recourse(model, scenarios, *, seconds=30.):
    """Expected cost or value with one shared first-stage decision.

    Each scenario supplies id, probability, variables (only local recourse),
    cost and rows. Local rows may refer to first-stage and local decisions.
    A scenario is observed before recourse. Do not pass a multi-stage tree
    where future outcomes are still unknown at recourse time.
    """
    variables, _, expanded = _first(model)
    ps = _scenarios(scenarios, {"variables","rows","cost"})
    links = []
    for i,(s,p) in enumerate(zip(scenarios,ps)):
        sub = dict(model,variables=model["variables"]+s["variables"], rows=s["rows"], cost=s["cost"])
        all_vars, rows = _validate(sub)
        local = list(all_vars)[len(variables):]
        if not local or not set(s["cost"]) <= set(local):
            raise ValueError("Specify local decisions and charge only their cost at stage two")
        mapping = {k:k for k in variables}
        for j,k in enumerate(local):
            name = _AUX + f"y{i}_{j}"
            mapping[k] = name
            expanded["variables"].append(dict(all_vars[k],id=name))
            expanded["cost"][name] = float(p*_q(s["cost"].get(k,0)))
        for j,row in enumerate(rows.values()):
            expanded["rows"].append(dict(row,id=_AUX+f"event{i}_{j}",
                                         coef={mapping[k]:v for k,v in row["coef"].items()}))
        links.append((s,sub,mapping,p))
    report = _result(model,expanded,seconds)
    plan, value = [], None
    if report["decision"]:
        value = _variable(report["decision"],model["cost"])
        for s,sub,mapping,p in links:
            solution = {k:report["solver"]["solution"][name] for k,name in mapping.items()}
            check = audit_linear(sub,solution)
            value += p*_variable(solution,sub["cost"])
            plan.append(dict(id=s["id"],probability=str(p),
                             local={k:v for k,v in solution.items() if k not in variables}, audit=check))
            report["accepted"] &= check["feasible"]
        report["accepted"] &= math.isclose(float(value),report["solver"]["objective"],
                                           rel_tol=1e-8,abs_tol=1e-8)
    return dict(report,conditional=plan,expected=None if value is None else str(value),
                scope="first stage here and now. Recourse after scenario revelation")


def tail_plan(model, scenarios, *, tail_mass, risk_weight, loss_tolerance, seconds=30.):
    """Minimize deterministic cost plus risk_weight times upper CVaR of loss.

    Each scenario has id, probability, loss (linear coefficients) and offset
    in objective units. An expected cost term must already be in model.cost.
    tail_mass is the probability in the upper tail, NOT a confidence level.
    """
    variables, _, expanded = _first(model)
    ps = _scenarios(scenarios, {"loss","offset"})
    unit = model["unit"]
    mass = Fraction(str(tail_mass))
    weight = _q(risk_weight)
    if model["sense"] != "min" or not 0 < mass < 1 or weight <= 0:
        raise ValueError("Require min, 0 < tail_mass < 1 and positive risk_weight")
    threshold = _add(expanded,"threshold",unit,lo=None)
    expanded["cost"][threshold] = float(weight)
    for i,(s,p) in enumerate(zip(scenarios,ps)):
        loss = s["loss"]
        if not isinstance(loss,dict) or not set(loss) <= set(variables):
            raise ValueError("Check loss coefficients")
        excess = _add(expanded,f"excess{i}",unit)
        expanded["cost"][excess] = float(weight * p / mass)
        _add(expanded,f"tail{i}",unit,coef={threshold:1,excess:1,**{k:-_num(v) for k,v in loss.items()}},
             lo=_num(s["offset"]),tol=loss_tolerance)
    report = _result(model,expanded,seconds)
    x = report["decision"]
    mean, value, VaR, worst = None, None, None, []
    if x:
        remaining = mass
        pairs = [(_variable(x,s["loss"])+_q(s["offset"]),p,s["id"]) for s,p in zip(scenarios,ps)]
        mean = sum(loss*p for loss,p,_ in pairs)
        value = Fraction()
        # Use the lower inverse CDF at 1 - tail_mass. At a tie all members
        # contribute proportionally to mass, irrespective of input order.
        groups = {}
        for loss,p,key in pairs:
            groups.setdefault(loss,[]).append((p,key))
        for loss,group in sorted(groups.items(), reverse=True):
            if remaining < 0:
                break
            atom = sum(p for p,_ in group)
            take = min(remaining, atom)
            VaR = loss
            if take:
                worst.extend(dict(id=key,loss=str(loss),mass=str(take*p/atom)) for p,key in group)
                value += loss*take/mass
            remaining -= atom
        total = _variable(x,model["cost"]) + weight*value
        report["accepted"] &= math.isclose(float(total),report["solver"]["objective"],
                                           rel_tol=1e-8,abs_tol=1e-8)
    return dict(report,tail=worst,cvar=None if value is None else str(value),
                var=None if VaR is None else str(VaR),mean_loss=None if mean is None else str(mean),
                scope="upper tail under declared discrete law. No distribution shift guarantee")

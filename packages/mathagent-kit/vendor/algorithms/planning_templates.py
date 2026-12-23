"""T2 examples. Supply the actual constraints, units, costs and budget.

Each template reports its scope and a reproducible check. Nothing here
invents a model from column names or certifies a local optimum as global.
"""
import math
import numpy as np


def _array(x, ndim):
    a = np.asarray(x, dtype=float)
    if a.ndim != ndim or a.size == 0 or not np.isfinite(a).all():
        raise ValueError("Use nonempty finite arrays of the required dimension")
    return a


def constrained(objective, starts, box, *, inequalities, equalities, tolerances, iterations=500):
    """SLSQP multi-start minimization. Supply lists of scalar g(x)<=0 and h(x)=0.

    tolerances in row order (g then h). Rescale ill-conditioned problems
    before fitting. Box faces are checked at the supplied bounds.
    """
    from scipy.optimize import minimize
    x, bounds = _array(starts,2),_array(box,2)
    if bounds.shape != (x.shape[1],2) or np.any(bounds[:,0] >= bounds[:,1]):
        raise ValueError("Specify one finite ordered box per free variable")
    if type(iterations) is not int or iterations < 1:
        raise ValueError("Set the iteration budget before comparing starts")
    g,h = list(inequalities),list(equalities)
    tol = np.asarray(tolerances,float)
    if tol.shape != (len(g)+len(h),) or np.any(tol < 0) or not np.isfinite(tol).all():
        raise ValueError("Supply finite row tolerances in original units")
    def number(v):
        f = float(v)
        if not math.isfinite(f):
            raise ValueError("Invalid function evaluation")
        return f
    constraints = [dict(type="ineq",fun=lambda z,f=f: -number(f(z))) for f in g]
    constraints += [dict(type="eq",fun=lambda z,f=f: number(f(z))) for f in h]
    trials = []
    for start in x:
        row = dict(start=start.tolist(),eligible=False)
        trials.append(row)
        if np.any((start < bounds[:,0]) | (start > bounds[:,1])):
            row["status"]="outside_box"
            continue
        try:
            res = minimize(lambda z:number(objective(z)),start,bounds=bounds,constraints=constraints,
                           method="SLSQP",options={"maxiter":iterations,"ftol":1e-10})
            z = _array(res.x,1)
            residuals = [number(f(z)) for f in g+h]
            violations = [max(0,v) for v in residuals[:len(g)]] + [abs(v) for v in residuals[len(g):]]
            feasible = bool(np.all(violations <= tol) and np.all((z>=bounds[:,0]) & (z<=bounds[:,1])))
            value = number(objective(z))
            row.update(eligible=bool(feasible and res.success and math.isclose(
                value,float(res.fun),rel_tol=1e-10,abs_tol=1e-12)), x=z.tolist(),
                objective=value, residuals=residuals, feasible=feasible,
                status=str(res.message),iterations=int(res.nit),evaluations=int(res.nfev))
        except (ValueError, ArithmeticError, RuntimeError) as exc:
            row["status"]=str(exc)
    return dict(trials=trials,best=min((r for r in trials if r["eligible"]),
                key=lambda r:r["objective"],default=None), scope="local solution candidates only")


def tour(costs, *, seeds, iterations, temperature):
    """Symmetric complete cost table. Compare annealing with greedy and, for n<=9, enumeration."""
    import networkx as nx
    from itertools import permutations
    c = _array(costs,2)
    n = len(c)
    if (c.shape != (n,n) or n<3 or not np.array_equal(c,c.T) or np.any(c<0)
            or np.any(np.diag(c))):
        raise ValueError("Use a complete symmetric nonnegative table with a zero diagonal")
    if (not seeds or len(set(seeds))!=len(seeds) or any(type(s) is not int for s in seeds)
            or type(iterations) is not int or iterations<1 or not 0 < temperature < np.inf):
        raise ValueError("Declare distinct seeds, iterations and positive temperature")
    G=nx.complete_graph(n)
    for u,v in G.edges:
        G[u][v]["weight"]=c[u,v]
    def check(path):
        if len(path)!=n+1 or path[0]!=0 or path[-1]!=0 or set(path)!=set(range(n)):
            raise ArithmeticError("Invalid tour")
        return dict(route=list(map(int,path)),cost=math.fsum(c[u,v] for u,v in zip(path,path[1:])))
    start = nx.approximation.greedy_tsp(G,source=0)
    rows = []
    for seed in seeds:
        path = nx.approximation.simulated_annealing_tsp(
            G,list(start),source=0,seed=seed,temp=temperature,max_iterations=iterations,N_inner=n)
        rows.append(dict(seed=seed,**check(path)))
    exact = min((check((0,*route,0)) for route in permutations(range(1,n))),
                key=lambda row:row["cost"]) if n<=9 else None
    return dict(greedy=check(start),trials=rows,oracle=exact,
                scope="one round trip. No capacities, time windows or optimality guarantee for annealing")


def p_median(distance, demand, *, p, seconds=30.):
    """Build and solve the uncapacitated weighted p-median MILP with SciPy."""
    from scipy.optimize import Bounds,LinearConstraint,milp
    from scipy.sparse import lil_matrix
    d,w = _array(distance,2),_array(demand,1)
    n,m = d.shape
    if (type(p) is not int or not 1<=p<=m or w.size!=n or np.any(w<0) or np.any(d<0)
            or not np.any(w) or not 0<seconds<np.inf):
        raise ValueError("Check distances, nonnegative demand, number of sites and budget")
    # z[j] opens a site. y[i,j] assigns one unit of demand share.
    A = lil_matrix((1+n+n*m,m+n*m))
    A[0,:m] = 1
    for i in range(n):
        A[1+i,m+i*m:m+(i+1)*m] = 1
        for j in range(m):
            row = 1+n+i*m+j
            A[row,j], A[row,m+i*m+j] = -1, 1
    r = milp(np.r_[np.zeros(m),(d*w[:,None]).ravel()],
             integrality=np.r_[np.ones(m),np.zeros(m*n)],bounds=Bounds(0,1),
             constraints=LinearConstraint(A.tocsc(),np.r_[p,np.ones(n),np.full(n*m,-np.inf)],
                                          np.r_[p,np.ones(n),np.zeros(n*m)]),
             options={"time_limit":seconds,"mip_rel_gap":0.})
    result = dict(accepted=False,status=r.message,sites=None,cost=None,
                  scope="uncapacitated, indivisible clients. Distances and p supplied")
    if r.x is not None:
        sites = np.flatnonzero(r.x[:m]>.5)
        if len(sites)!=p:
            return result
        lengths = d[:,sites].min(axis=1)
        value = float(lengths@w)
        ties = [sites[d[i,sites]==v].tolist() for i,v in enumerate(lengths)]
        gap = float(r.mip_gap) if r.mip_gap is not None and np.isfinite(r.mip_gap) else None
        result.update(sites=sites.tolist(),assignable=ties,cost=value, gap=gap,
                      accepted=bool(r.success and gap==0 and math.isclose(
                          r.fun,value,rel_tol=1e-8,abs_tol=1e-9)))
    return result


def job_shop(jobs, *, tick_unit, seconds=30.):
    """Minimize makespan for fixed machine chains of non-preemptive operations.

    jobs maps job names to (machine, positive integer ticks) pairs. All
    jobs are available at the start, with no setup or travel. Machines have
    unit capacity. Precompute calendars or use optional intervals for variants.
    """
    from ortools.sat.python import cp_model
    def identifier(name):
        return isinstance(name,str) and bool(name.strip())
    if (not identifier(tick_unit) or not isinstance(jobs,dict) or not jobs
            or not all(identifier(k) and jobs[k] for k in jobs)
            or not 0<seconds<np.inf):
        raise ValueError("Use explicit tick unit, jobs and solve time")
    load, durations = {}, {}
    for k,ops in jobs.items():
        durations[k]=0
        for m,d in ops:
            if not identifier(m) or type(d) is not int or d<=0:
                raise ValueError("Use named machines and positive integer ticks")
            durations[k]+=d
            load[m]=load.get(m,0)+d
    horizon=sum(load.values())
    if horizon>=2**48:
        raise ValueError("Choose a coarser tick with quantified error")
    lower=max(*load.values(),*durations.values())
    cp=cp_model.CpModel()
    finish=cp.new_int_var(lower,horizon,"finish")
    starts={}
    slots={m:[] for m in load}
    for j,(job,ops) in enumerate(jobs.items()):
        previous=0
        for i,(machine,length) in enumerate(ops):
            key=f"o{j}_{i}"
            start=cp.new_int_var(0,horizon-length,key)
            cp.add(start>=previous)
            starts[job,i]=start
            slots[machine].append(cp.new_fixed_size_interval_var(start,length,"slot"+key))
            previous=start+length
        cp.add(finish>=previous)
    for row in slots.values():
        cp.add_no_overlap(row)
    cp.minimize(finish)
    solver=cp_model.CpSolver()
    solver.parameters.max_time_in_seconds=seconds
    solver.parameters.num_search_workers=1
    status=solver.solve(cp)
    report=dict(status=solver.status_name(status),lower=lower,tick=tick_unit,checked=False,
                scope="single unit per machine, fixed routes, all jobs released at zero")
    if status not in (cp_model.FEASIBLE,cp_model.OPTIMAL):
        return report
    calendar={m:[] for m in load}
    for job,ops in jobs.items():
        earliest=0
        for i,(m,d) in enumerate(ops):
            t=int(solver.value(starts[job,i]))
            if t<earliest:
                raise ArithmeticError("Precedence violation")
            calendar[m].append(dict(start=t,finish=t+d,job=job,operation=i))
            earliest=t+d
    end=0
    for machine,row in calendar.items():
        row.sort(key=lambda op:op["start"])
        if any(u["finish"]>v["start"] for u,v in zip(row,row[1:])):
            raise ArithmeticError("Machine conflict")
        end=max(end,row[-1]["finish"])
    if not lower<=end<=solver.value(finish):
        raise ArithmeticError("Makespan mismatch")
    report.update(checked=True,calendar=calendar,makespan=end,
                  solver_bound=float(solver.best_objective_bound),attains_simple_bound=end==lower)
    return report

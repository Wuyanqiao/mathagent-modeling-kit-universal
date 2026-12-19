"""Recover exact witnesses for small continuous linear programs.

The only normal form is max c @ x, A @ x <= b, x >= 0. Treat the linear
solver as a conjecture generator. Witnesses are read back in exact rational
arithmetic, with no feasibility tolerances.
"""
from __future__ import annotations

from fractions import Fraction
import re


def _q(v):
    if type(v) not in (int,str) or not re.fullmatch(r"-?[0-9]{1,32}(?:/[1-9][0-9]{0,31})?",str(v)):
        raise ValueError("Use integers or exact fractional strings. Do not pass fitted decimals as exact.")
    return Fraction(v)


def _values(v):
    return list(map(str,v))


def _dot(a,v):
    return sum((x*y for x,y in zip(a,v,strict=True)),Fraction())


def _residual(a,b,x):
    return [limit-_dot(row,x) for row,limit in zip(a,b,strict=True)]


def _recover(z, mat, rhs, *, max_denominator):
    """Try small fractions, then solve the numerically suggested active set."""
    import numpy as np
    import sympy as sp
    yield [Fraction(float(v)).limit_denominator(max_denominator) for v in z]
    near = [k for k,v in enumerate(z) if abs(float(v))>1e-10]
    if not near:
        return
    lhs = np.asarray(mat,float)@z
    active = [i for i,(v,q) in enumerate(zip(lhs,rhs))
              if abs(v-float(q)) <= 1e-7*max(1,abs(float(q)))]
    if len(active)<len(near):
        return
    # The threshold only selects candidates. Every original inequality is
    # checked again below, including those omitted as inactive here.
    matrix = sp.Matrix([[sp.Rational(mat[i][j]) for j in near] for i in active])
    target = sp.Matrix([sp.Rational(rhs[i]) for i in active])
    sol = sp.linsolve((matrix,target))
    if sol is sp.EmptySet:
        return
    point = list(next(iter(sol)))
    if any(v.free_symbols for v in point):
        return
    out = [Fraction(0)]*len(z)
    for j,v in zip(near,point):
        if len(str(abs(v.p)))>64 or len(str(v.q))>64:
            return
        out[j] = Fraction(int(v.p),int(v.q))
    yield out


def recover(A,b,c,*,max_denominator=100000):
    """Return a checkable optimal pair, infeasibility witness or improving ray.

    Use integer or 'm/n' entries. Constraints with equality need two opposite
    rows. Bounds other than nonnegativity must appear in A. A minimum can be
    converted by negating c and the reported optimum. At most 64 rows and
    columns. Failure to find a witness leaves the question open.
    """
    import numpy as np
    from scipy.optimize import linprog
    m,n=len(b),len(c)
    if (not 1<=m<=64 or not 1<=n<=64 or len(A)!=m or any(len(row)!=n for row in A)
            or type(max_denominator) is not int or not 1<=max_denominator<=10**12):
        raise ValueError("Check LP dimensions or rational reconstruction size")
    A=[list(map(_q,row)) for row in A]
    b,c=list(map(_q,b)),list(map(_q,c))
    a,d,w=map(lambda v:np.asarray(v,float),(A,b,c))
    res=linprog(-w,A_ub=a,b_ub=d,bounds=(0,None),method="highs")
    base={"kind":"proof_certificate","A":[_values(row) for row in A],"b":_values(b)}
    conjecture=dict(solver_status=int(res.status),solver_message=res.message,
                    numerical_value=-float(res.fun) if res.success else None)
    def options(z,matrix,limits):
        return _recover(z,matrix,limits,max_denominator=max_denominator)
    if res.success:
        trans=[[-v for v in col] for col in zip(*A)]
        minus=[-z for z in c]
        for x in options(res.x,A,b):
            slack=_residual(A,b,x)
            if min(x+slack)<0:
                continue
            val=_dot(c,x)
            for y in options(-res.ineqlin.marginals,trans,minus):
                dual=_residual(trans,minus,y)
                if min(y+dual)<0 or val!=_dot(b,y):
                    continue
                cert=dict(base,method="lp_optimality",c=_values(c),x=_values(x),y=_values(y))
                # Two optima must coincide on all equalities forced by this
                # dual pair. Full column rank is sufficient, not necessary.
                import sympy as sp
                rows=[r for r,v in zip(A,y) if v>0]
                rows.extend([int(i==j) for i in range(n)] for j,e in enumerate(dual) if e>0)
                rank=sp.Matrix(rows).rank() if rows else 0
                return dict(conjecture,status="optimal",value=str(val),certificate=cert,forced_rank=rank,
                            unique_proved=rank==n,slack=_values(slack),reduced_slack=_values(dual))
    elif res.status==2:
        # Alternative: y>=0, A^T y>=0, b^T y <= -1.
        trans=[[-v for v in col] for col in zip(*A)]+[b]
        limits=[Fraction()]*n+[Fraction(-1)]
        witness=linprog(np.zeros(m),A_ub=np.asarray(trans,float),b_ub=np.asarray(limits,float),
                        bounds=(0,None),method="highs")
        if witness.success:
            for y in options(witness.x,trans,limits):
                if min(y+_residual(trans,limits,y))>=0:
                    return dict(conjecture,status="infeasible",value=None,
                                certificate=dict(base,method="lp_infeasible",y=_values(y)))
    elif res.status==3:
        # Unboundedness requires a feasible base and a strictly improving ray.
        rows=A+[[-q for q in c]]
        bounds=[Fraction()]*m+[Fraction(-1)]
        origin=linprog(np.zeros(n),A_ub=a,b_ub=d,bounds=(0,None),method="highs")
        ray=linprog(np.zeros(n),A_ub=np.asarray(rows,float),b_ub=np.asarray(bounds,float),
                    bounds=(0,None),method="highs")
        if origin.success and ray.success:
            for x in options(origin.x,A,b):
                if min(x+_residual(A,b,x))<0:
                    continue
                for h in options(ray.x,rows,bounds):
                    if min(h+_residual(rows,bounds,h))>=0:
                        return dict(conjecture,status="unbounded",value=None,certificate=dict(
                            base,method="lp_unbounded",x=_values(x),c=_values(c),direction=_values(h)))
    return dict(conjecture,status="inconclusive",value=None,certificate=None)


def _goal_row(row,n,hard):
    common={"id","coefficients","unit"}
    expected=common|({"relation","limit"} if hard else {"priority","target","under","over","scale"})
    if (set(row)!=expected or not all(isinstance(row[k],str) and row[k].strip() for k in ("id","unit"))
            or not isinstance(row["coefficients"],(tuple,list)) or len(row["coefficients"])!=n):
        raise ValueError("Give each expression an ID, coefficients and physical unit")
    item=dict(row,coefficients=list(map(_q,row["coefficients"])))
    if hard:
        if row["relation"] not in ("<=","=",">="):
            raise ValueError("An absolute condition needs a direction")
        item.update(limit=_q(row["limit"]))
    else:
        if type(row["priority"]) is not int or row["priority"]<1:
            raise ValueError("Smaller positive integer means higher priority")
        item.update({k:_q(row[k]) for k in ("target","under","over","scale")})
        if min(item["under"],item["over"])<0 or item["under"]+item["over"]<=0 or item["scale"]<=0:
            raise ValueError("Penalties must be nonnegative, with at least one positive weight and positive scale")
    return item


def _priority_score(goals,x):
    rows=[]
    for g in goals:
        y=_dot(g["coefficients"],x)
        gap=y-g["target"]
        under,over=max(-gap,Fraction()),max(gap,Fraction())
        loss=(g["under"]*under+g["over"]*over)/g["scale"]
        rows.append(dict(id=g["id"],value=str(y),unit=g["unit"],under=str(under),
                         over=str(over),priority=g["priority"],loss=str(loss)))
    return rows


def _aggregate(goals,x,priority):
    return sum((Fraction(row["loss"]) for row in _priority_score(goals,x)
                if row["priority"]==priority),Fraction())


def _absolute_rows(n,upper,requirements):
    M,t=[],[]
    for j,u in enumerate(upper):
        if u is not None:
            M.append([Fraction(i==j) for i in range(n)])
            t.append(u)
    for r in requirements:
        for sign in {"<=":[1],">=":[-1],"=":[1,-1]}[r["relation"]]:
            M.append([a*sign for a in r["coefficients"]])
            t.append(r["limit"]*sign)
    return M,t


def _lp_steps(n,M,t,goals,priorities,intervals):
    """Hinge epigraphs need no artificial cap even before their priority is active."""
    penalties=[]
    for g in goals:
        for side,sign in (("under",-1),("over",1)):
            if g[side]:
                penalties.append((g,sign,g[side]/g["scale"]))
    w=len(penalties)
    A=[r+[0]*w for r in M]
    b=t.copy()
    for j,(g,sign,_) in enumerate(penalties):
        A.append([sign*q for q in g["coefficients"]]+[-int(i==j) for i in range(w)])
        b.append(sign*g["target"])

    def solve(c):
        # Bring the common multiplier to a reasonable magnitude for HiGHS;
        # every witness is checked on equivalent, exactly scaled rows.
        import math
        def scale(row):
            f=math.lcm(*(q.denominator for q in row))
            values=[int(q*f) for q in row]
            div=math.gcd(*values) or 1
            return [v//div for v in values],Fraction(f,div)
        pairs=[scale(list(row)+[rhs])[0] for row,rhs in zip(A,b)]
        obj,f=scale(c)
        trial=recover([p[:-1] for p in pairs],[p[-1] for p in pairs],obj)
        trial["objective_multiplier"]=str(f)
        if trial["status"]=="optimal":
            trial["value"]=str(Fraction(trial["value"])/f)
        return trial
    log=[]
    for p in priorities:
        loss=[0]*n+[val if g["priority"]==p else 0 for g,_,val in penalties]
        result=solve([-v for v in loss])
        if result["status"]!="optimal":
            return dict(status=result["status"] if not log else "inconclusive",stages=log,failed=result)
        x=list(map(Fraction,result["certificate"]["x"][:n]))
        cost=-Fraction(result["value"])
        if cost!=_aggregate(goals,x,p):
            raise ArithmeticError("Hinge objective does not match the original expression")
        log.append(dict(priority=p,loss=str(cost),x=_values(x),certificate=result["certificate"],
                        objective_multiplier=result["objective_multiplier"]))
        A.append(loss)
        b.append(cost)
    ranges=[]
    if intervals:
        for j in range(n):
            spans=[]
            for sign in (-1,1):
                r=solve([sign*int(i==j) for i in range(n+w)])
                if r["status"]=="optimal":
                    spans.append(dict(bound=str(sign*Fraction(r["value"])),certificate=r["certificate"]))
                elif sign==1 and r["status"]=="unbounded":
                    spans.append(dict(bound="unbounded",certificate=r["certificate"]))
                else:
                    return dict(status="inconclusive",stages=log,failed=r)
            ranges.append(spans)
    return dict(status="optimal",stages=log,ranges=ranges)


def _cp_steps(n,M,t,goals,priorities,upper,intervals,seconds):
    import math
    from time import perf_counter
    from ortools.sat.python import cp_model as cp
    deadline=perf_counter()+seconds
    model=cp.CpModel()
    z=[model.new_int_var(0,int(h),f"x{i}") for i,h in enumerate(upper)]
    def scaled(row,rhs,variables):
        den=math.lcm(rhs.denominator,*(q.denominator for q in row))
        weights=[int(q*den) for q in row]
        if abs(rhs*den)+sum(abs(v) for v in weights)>10**15:
            raise ValueError("Rescale exact coefficients before integer conversion")
        return sum(k*v for k,v in zip(weights,variables)),int(rhs*den),den
    for row,rhs in zip(M,t):
        expr,cap,_=scaled(row,rhs,z)
        model.add(expr<=cap)
    objectives={p:[] for p in priorities}
    for i,g in enumerate(goals):
        row,rhs=g["coefficients"],g["target"]
        expr,cap,den=scaled(row,rhs,z)
        for side,sign in (("under",-1),("over",1)):
            if not g[side]:
                continue
            largest=max(0,sum(max(w*sign,0)*u for w,u in zip(row,upper))-sign*rhs)*den
            if largest>10**15:
                raise ValueError("Rescale deviation domains")
            d=model.new_int_var(0,int(largest),f"loss{i}_{side}")
            model.add_max_equality(d,[0,sign*(expr-cap)])
            objectives[g["priority"]].append((d,g[side]/g["scale"]/den))
    def solve(expr):
        model.minimize(expr)
        invalid=model.validate()
        if invalid:
            raise ValueError(f"Invalid integer representation: {invalid[:120]}")
        remain=deadline-perf_counter()
        if remain<=0:
            return "time_limit",None,None
        s=cp.CpSolver()
        s.parameters.max_time_in_seconds=remain
        s.parameters.num_search_workers=1
        s.parameters.random_seed=0
        status=s.solve(model)
        if status!=cp.OPTIMAL:
            return ("infeasible" if status==cp.INFEASIBLE else "inconclusive"),None,None
        return "optimal",[Fraction(s.value(v)) for v in z],s.value(expr)
    log=[]
    for p in priorities:
        variables,weights=zip(*objectives[p])
        loss,_,den=scaled(weights,Fraction(),variables)
        status,point,v=solve(loss)
        if status!="optimal":
            return dict(status=status if not log else "inconclusive",stages=log,failed=status)
        cost=Fraction(v,den)
        if cost!=_aggregate(goals,point,p):
            raise ArithmeticError("Integer goal readback mismatch")
        log.append(dict(priority=p,loss=str(cost),x=_values(point),objective_multiplier=str(den)))
        model.add(loss==v)
    ranges=[]
    if intervals:
        for var in z:
            span=[]
            for sign in (1,-1):
                status,_,v=solve(sign*var)
                if status!="optimal":
                    return dict(status="inconclusive",stages=log,failed=status)
                span.append(dict(bound=str(sign*v)))
            ranges.append(span)
    return dict(status="optimal",stages=log,ranges=ranges)


def priorities(variables, upper, requirements, goals, *, integer, intervals=True, seconds=30):
    """Preemptive goal programming over nonnegative variables in the given order.

    Give each variable an upper bound (continuous only: None means no bound).
    Hard rows: id, coefficients, unit, relation (<=, = or >=), limit.
    Soft rows: id, coefficients, unit, target, under, over, scale, priority.
    Penalties at a level add after division by each positive physical scale.
    Only completed levels are frozen. Constraints are never penalized away.
    Use integers or strings p/q for data. Bounds on optimal coordinates are
    separate extrema and need not be simultaneously attainable. Continuous
    LP witnesses cover the scaled epigraph formulation. Bounded integers use
    CP-SAT with exact row readback and a time budget, not an LP certificate.
    """
    import math
    n=len(variables)
    if (not isinstance(variables,(tuple,list)) or not 1<=n<=28 or
            len(upper)!=n or not goals or len(goals)>64 or len(requirements)>128 or
            not all(isinstance(v,str) and v.strip() for v in variables) or len(set(variables))!=n or
            type(integer) is not bool or type(intervals) is not bool or
            type(seconds) not in (int,float) or not math.isfinite(seconds) or not 0<seconds<=3600):
        raise ValueError("Invalid goal program dimensions, domains or time limit")
    upper=[None if v is None else _q(v) for v in upper]
    if any((v is not None and v<0) or
           (integer and (v is None or v.denominator!=1 or v>10**10)) for v in upper):
        raise ValueError("Integer programs need nonnegative finite integer bounds")
    hard=[_goal_row(r,n,True) for r in requirements]
    soft=[_goal_row(g,n,False) for g in goals]
    if len({g["id"] for g in hard+soft})!=len(hard)+len(soft):
        raise ValueError("Duplicate requirement IDs")
    levels=sorted({g["priority"] for g in soft})
    M,t=_absolute_rows(n,upper,hard)
    if integer:
        results=_cp_steps(n,M,t,soft,levels,upper,intervals,seconds)
    else:
        results=_lp_steps(n,M,t,soft,levels,intervals)
    results.update(domain="integer" if integer else "continuous",variables=list(variables),
                   solution=None,losses=[],evaluated=[],unique=None,coordinate_bounds=[])
    for j,stage in enumerate(results["stages"]):
        x=list(map(Fraction,stage["x"]))
        if (min(x+_residual(M,t,x))<0 or any(_aggregate(soft,x,r["priority"])!=Fraction(r["loss"])
                 for r in results["stages"][:j+1])):
            raise ArithmeticError("A frozen earlier level or hard requirement was lost")
        results["losses"].append(stage["loss"])
    if results["status"]=="optimal":
        results.update(solution=_values(x),evaluated=_priority_score(soft,x))
        if intervals:
            bounds=[[z["bound"] for z in pair] for pair in results["ranges"]]
            results.update(coordinate_bounds=bounds,unique=all(a==b for a,b in bounds))
    results["evidence"]=("solver status and exact feasibility readback" if integer else
                         "rational LP witnesses for scaled objectives where recovered")
    return results

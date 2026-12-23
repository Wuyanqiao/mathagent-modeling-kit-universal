"""Attempt to refute separate parameter claims before fitting.

Exact part: rational polynomial vector fields or observation maps and a box
domain. Numerical part: any trusted local Python observation operator. Neither
full sensitivity rank nor an unsuccessful witness search proves uniqueness.
"""
from __future__ import annotations

import ast
from decimal import Decimal
from fractions import Fraction
from itertools import combinations, permutations
from math import isfinite


def _q(x):
    if isinstance(x, Fraction):
        return x
    try:
        if type(x) is bool or len(str(x)) > 80:
            raise ValueError
        if isinstance(x, str) and "/" in x:
            return Fraction(x)
        d = Decimal(str(x))
        if not d.is_finite() or abs(d.adjusted()) > 60:
            raise ValueError
        return Fraction(d)
    except (ValueError, ArithmeticError):
        raise ValueError("expected a finite bounded number or an integer fraction") from None


def _dim(d):
    if not isinstance(d, dict) or any(not isinstance(k,str) or not k or type(v) is not int
                                     or abs(v)>32 for k,v in d.items()):
        raise ValueError("dimension must map base unit names to integer exponents")
    if any(k.casefold() in {"°c","°f","degc","degf","celsius","fahrenheit","摄氏度","华氏度"} for k in d):
        raise ValueError("Convert absolute temperatures and temperatures in powers to K first.")
    return {k:v for k,v in d.items() if v}


def _compose(a, b, sign):
    return {k:a.get(k,0)+sign*b.get(k,0) for k in a.keys() | b.keys()
            if a.get(k,0)+sign*b.get(k,0)}


def _polynomial(text, syms, dims, expected):
    """Small closed grammar. Never evaluate source text or let SymPy parse names."""
    import sympy as sp
    if not isinstance(text,str) or len(text)>600:
        raise ValueError("Split the expression into small polynomial laws")
    try:
        tree=ast.parse(text,mode="eval")
    except (SyntaxError, RecursionError, ValueError):
        raise ValueError("invalid expression") from None
    if len(list(ast.walk(tree))) > 125:
        raise ValueError("too many nodes")
    def visit(t):
        if isinstance(t,ast.Name) and t.id in syms:
            return syms[t.id],dims[t.id],1,1
        if isinstance(t,ast.Constant) and type(t.value) in (int,float):
            q=_q(ast.get_source_segment(text,t))
            return sp.Rational(q.numerator,q.denominator),{},0,1
        if isinstance(t,ast.UnaryOp) and isinstance(t.op,(ast.USub,ast.UAdd)):
            x,d,g,n=visit(t.operand)
            return (-x if isinstance(t.op,ast.USub) else x),d,g,n
        if not isinstance(t,ast.BinOp):
            raise ValueError("only polynomial arithmetic on declared symbols is allowed")
        x,d,g,n=visit(t.left)
        y,e,h,m=visit(t.right)
        if isinstance(t.op,(ast.Add,ast.Sub)):
            if d!=e:
                raise ValueError(f"incompatible dimensions in sum: {d} and {e}")
            part=(x+y if isinstance(t.op,ast.Add) else x-y),d,max(g,h),n+m
        elif isinstance(t.op,ast.Mult):
            part=x*y,_compose(d,e,1),g+h,n*m
        elif isinstance(t.op,ast.Div) and h==0 and y!=0:
            part=x/y,_compose(d,e,-1),g,n
        elif (isinstance(t.op,ast.Pow) and isinstance(t.right,ast.Constant) and
              type(t.right.value) is int and 0<=t.right.value<=8):
            p=t.right.value
            part=x**p,({k:v*p for k,v in d.items()} if p else {}),g*p,n**p
        else:
            raise ValueError("powers must be small nonnegative integers; divisors must be constants")
        if part[2]==0 and (part[0].is_Rational and
                max(int(part[0].p).bit_length(),int(part[0].q).bit_length())>1024):
            raise ValueError("Numerical constant exceeds polynomial budget")
        if part[2]>16 or part[3]>256:
            raise ValueError("expanded polynomial exceeds the audit budget")
        return part
    v,d,_,_=visit(tree.body)
    if d!=_dim(expected):
        raise ValueError(f"output dimensions {d} disagree with {expected}")
    return v.expand()


def _in_box(pair,box):
    return all(box[k][0]<=v<=box[k][1] for k,v in pair.items())


def _design(candidates, witnesses, initial, coeffs, params, syms, dims, fixed):
    """Least cost subset on the offered menu. Does not claim global experimental optimality."""
    import sympy as sp
    if len(candidates)>10:
        raise ValueError("Provide up to ten feasible measurement types at a time")
    items=[]
    for entry in candidates:
        name=entry["name"]
        price=_q(entry["cost"])
        if not isinstance(name,str) or not name or price<0 or any(a[0]==name for a in items):
            raise ValueError("Each proposed observation needs a different name and nonnegative cost")
        v=_polynomial(entry["formula"],syms,dims,entry["unit"]).subs(fixed)
        if set(v.free_symbols)-set(params):
            raise ValueError("Plug the design point into proposed parameter readouts first")
        resolution=_q(entry.get("resolution",0))
        if resolution<0:
            raise ValueError("Resolution cannot be negative")
        hits={i for i,y in enumerate(witnesses)
              if abs(v.subs(initial)-v.subs(y))>resolution}
        items.append((name,price,hits,v))
    def rank(rows):
        return int(sp.Matrix(rows).jacobian(params).subs(initial).rank())
    original=rank(coeffs)
    rows=[{"measurement":name,"price":str(price),"separates_witnesses":sorted(hits),
           "local_rank":rank(coeffs+[v])} for name,price,hits,v in items]
    goal=set(range(len(witnesses)))
    best=None
    for k in range(len(items)+1):
        for subset in combinations(items,k):
            cost=sum((row[1] for row in subset),Fraction(0))
            if best and (cost,k)>=(best[0],len(best[1])):
                continue
            if set().union(*(a[2] for a in subset))!=goal:
                continue
            if rank(coeffs+[a[3] for a in subset])==len(params):
                best=(cost,[a[0] for a in subset])
    return {"initial_rank":original,"menu":rows,
            "cheapest": None if not best else {"cost":str(best[0]),"observations":best[1]},
            "criterion":"Separate known witnesses beyond declared resolution and restore local coefficient rank. "
                        "A repeated reading of the same combination can reduce noise, not remove equivalence."}


def structural(laws, inputs, parameters, *, units, constants=None, proposals=(),
               measurements=(), regularization=None):
    """Find exact observationally equivalent parameters for a declared law.

    laws = [{formula, unit}]. inputs are the independent states/covariates.
    parameters map a symbol to {value, bounds:[min,max]}. A partial proposal
    fixes some parameters and asks the audit to compensate with one other.
    """
    import sympy as sp
    constants=constants or {}
    names=list(inputs)+list(parameters)+list(constants)
    if (not 1<=len(parameters)<=8 or not 1<=len(inputs)<=8 or not 1<=len(laws)<=8
            or len(constants)>12 or len(proposals)>32 or len(set(names))!=len(names)
            or not all(isinstance(k,str) and k.isidentifier() and len(k)<=45 for k in names)
            or set(units)!=set(names)):
        raise ValueError("Declare distinct symbols and their dimensions, including known constants")
    symbols={k:sp.Symbol(k,real=True) for k in names}
    def number(v):
        q=_q(v)
        return sp.Rational(q.numerator,q.denominator)
    dims={k:_dim(v) for k,v in units.items()}
    p=[symbols[k] for k in parameters]
    x=[symbols[k] for k in inputs]
    point={symbols[k]:number(v["value"]) for k,v in parameters.items()}
    box={symbols[k]:tuple(map(number,v["bounds"])) for k,v in parameters.items()}
    if any(len(b)!=2 or b[0]>=b[1] for b in box.values()) or not _in_box(point,box):
        raise ValueError("Check parameter bounds and starting point")
    fixed={symbols[k]:number(v) for k,v in constants.items()}
    expr=[_polynomial(v["formula"],symbols,dims,v["unit"]).subs(fixed) for v in laws]
    mapping=[]
    for idx,e in enumerate(expr):
        for powers,term in sp.Poly(e,*x).terms():
            mapping.append((idx,powers,term))
    coeff=list(dict.fromkeys(t for _,_,t in mapping if t.free_symbols))
    if len(coeff)>40:
        raise ValueError("Reduce the number of independent terms")
    at={t:t.subs(point) for t in coeff}
    def valid(v):
        return v!=point and _in_box(v,box) and all(t.subs(v)==at[t] for t in coeff)
    solutions=[]
    def accept(v):
        if len(solutions)<24 and v not in solutions and valid(v):
            solutions.append(v)
    def try_adjust(partial):
        v=point|partial
        if valid(v):
            accept(v)
            return
        for z in p:
            if z in partial:
                continue
            others={k:b for k,b in v.items() if k!=z}
            terms=[(a.subs(others)-b).expand() for a,b in at.items()]
            if any(t!=0 and z not in t.free_symbols for t in terms):
                continue
            polys=[sp.Poly(t,z) for t in terms if t!=0]
            if not polys:
                continue
            target=min(polys,key=lambda a:a.degree())
            if target.degree()==1:
                roots=[-target.nth(0)/target.nth(1)]
            elif target.degree()<=4:
                roots=target.ground_roots()
            else:
                continue
            for q in roots:
                accept(v|{z:q})
    for partial in proposals:
        if set(partial)-set(parameters):
            raise ValueError("Witness proposals may only change parameters")
        trial={symbols[k]:number(v) for k,v in partial.items()}
        if not _in_box(trial,box):
            raise ValueError("Witness outside permitted bounds")
        try_adjust(trial)
    for a,b in combinations(p,2):
        accept(point|{a:point[b],b:point[a]})
    for a in p:
        v=point[a]
        lo,hi=box[a]
        for test in (-v, (lo+v)/2, (v+hi)/2, v+(hi-v)/100, v-(v-lo)/100, lo, hi):
            if test!=v and lo<=test<=hi:
                try_adjust({a:test})
    def named(v):
        return {str(k):str(b) for k,b in v.items()}
    design=_design(measurements,solutions,point,coeff or [sp.Integer(0)],p,
                   symbols,dims,fixed)
    proof=[]
    for v in solutions:
        diffs=[sp.Poly(e.subs(v)-e.subs(point),*x) for e in expr]
        if any(not d.is_zero for d in diffs):
            raise ArithmeticError("Witness did not survive polynomial verification")
        proof.append({"alternate":named(v), "changed":[str(k) for k in v if v[k]!=point[k]],
                      "identically_zero":[bool(d.is_zero) for d in diffs]})
    return {"status":"structural_counterexample" if proof else "no_witness_found",
            "at":named(point), "witnesses":proof, "design":design,
            "separate_estimates_proved":False, "regularization_preference":regularization,
            "coefficient_map":[{"law":i,"powers":list(h),"coefficient":str(t),"at":str(t.subs(point))}
                               for i,h,t in mapping],
            "reparameterize":[str(t) for t in coeff],
            "scope":"Identity for every declared input, with the given constants and parameter bounds. "
                    "Equal polynomial vector fields give equal trajectories while solutions exist, only with "
                    "common initial/boundary data, forcing and observation operator. A witness refutes global "
                    "injectivity but need not imply a continuum or failure at all parameter values. "
                    "A prior or penalty can select one representative, not demonstrate separate identification."}


def bounded_fit(predict, observations, sigma, parameters, *, starts=6, seed=0, profile_points=9,
                max_evaluations=300, structural_check=None, regularization=None, rank_rtol=1e-8):
    """Fit calibration data only. predict(dict)->vector is a trusted local function.

    Physical box supplied as {name:{value,bounds}}. Values marked structural are
    alternative coordinates only if a declared reduced parameterization was used.
    Profile scores assume independent Gaussian errors with known standard deviations.
    """
    import numpy as np
    from scipy.optimize import least_squares
    y=np.asarray(observations,dtype=float)
    s=np.broadcast_to(np.asarray(sigma,dtype=float),y.shape)
    names=list(parameters)
    if y.ndim!=1 or not 1<=len(names)<=20 or not len(y) or not np.all(np.isfinite(y)):
        raise ValueError("Provide a nonempty vector and 1–20 parameters")
    if not np.all(np.isfinite(s)) or np.any(s<=0):
        raise ValueError("Every observation needs a positive noise scale")
    if any(type(k) is not int for k in [starts,profile_points,max_evaluations]) or (
            not 1<=starts<=64 or profile_points not in (0,*range(3,52)) or not 1<=max_evaluations<=5000):
        raise ValueError("Use 1–64 starts, 0 or 3–51 profile points, 1–5000 evaluations")
    if not 0<rank_rtol<1:
        raise ValueError("Specify a relative rank tolerance between zero and one")
    if structural_check is not None and structural_check["status"]=="structural_counterexample":
        return {"status":"refit_combinations_or_change_experiment",
                "combinations":structural_check["reparameterize"],"starts":[],
                "separate_estimates_proved":False}
    vals=np.array([float(_q(parameters[k]["value"])) for k in names])
    lo,hi=np.asarray([[float(_q(b)) for b in parameters[k]["bounds"]] for k in names]).T
    width=hi-lo
    if np.any((width<=0)|(vals<lo)|(vals>hi)) or not np.all(np.isfinite(width)):
        raise ValueError("Invalid physical box or start outside box")
    reg=[]
    for key,d in (regularization or {}).items():
        mean,sd=map(float,[d["center"],d["scale"]])
        if not (sd>0 and isfinite(sd) and isfinite(mean)):
            raise ValueError("Invalid prior center or scale")
        reg.append((names.index(key),mean,sd))
    def unpack(u):
        return dict(zip(names,map(float,lo+u*width)))
    def residual(u):
        estimate=np.asarray(predict(unpack(u)),dtype=float)
        if estimate.shape!=y.shape or not np.all(np.isfinite(estimate)):
            raise ValueError("Nonfinite or misaligned prediction")
        return (estimate-y)/s
    def penalty(u):
        if not reg:
            return residual(u)
        x=lo+u*width
        return np.r_[residual(u),[(x[i]-mean)/sd for i,mean,sd in reg]]
    x0=(vals-lo)/width
    rng=np.random.default_rng(seed)
    trial=[]
    convergence=[]
    for t in range(starts):
        init=x0 if not t else rng.uniform(.01,.99,len(names))
        row={"initial":unpack(init)}
        try:
            result=least_squares(penalty,init,bounds=(0.,1.),max_nfev=max_evaluations,jac="3-point")
            value=residual(result.x)
            row.update(estimate=unpack(result.x),chi_square=float(value@value),
                       objective=float(result.cost*2),converged=bool(result.success),
                       evaluations=int(result.nfev),reason=str(result.message))
            if result.success:
                convergence.append(result)
        except (ArithmeticError,ValueError,RuntimeError) as exc:
            row.update(converged=False,reason=str(exc))
        trial.append(row)
    result={"starts":trial,"separate_estimates_proved":False,"regularization_preference":regularization,
            "scope":"Calibration only, scaled by the box widths. Local rank cannot prove global uniqueness. "
                    "A prior favors selected values; it contributes no rows to the reported data sensitivity."}
    if not convergence:
        return {**result,"status":"solver_not_converged"}
    best=min(convergence,key=lambda r:r.cost)
    J=best.jac[:len(y)]
    _,sv,vh=np.linalg.svd(J,full_matrices=False)
    rank=int(np.sum(sv>rank_rtol*sv[0]))
    se=(np.sqrt(np.sum((vh.T/sv)**2,axis=1)) if rank==len(names) else None)
    weak=([k for k,e in zip(names,se) if e>=1] if se is not None else [])
    profiles={}
    # Profile the DATA likelihood. Refitting excludes any regularizer. Failed
    # slices are retained as missing, never treated as an improbable parameter.
    failure=False
    for j,name in enumerate(names):
        if not profile_points:
            break
        free=np.arange(len(names))!=j
        slices=[]
        for z in np.unique(np.r_[np.linspace(0,1,profile_points),best.x[j]]):
            base=best.x.copy()
            base[j]=z
            row={"fixed":float(lo[j]+z*width[j])}
            def f(v):
                current=base.copy()
                current[free]=v
                return residual(current)
            try:
                if np.any(free):
                    opt=least_squares(f,base[free],bounds=(0,1),max_nfev=max_evaluations,jac="3-point")
                    if not opt.success:
                        raise RuntimeError(str(opt.message))
                    err=opt.fun
                else:
                    err=residual(base)
                row.update(chi_square=float(err@err), converged=True)
            except (ArithmeticError,ValueError,RuntimeError) as exc:
                failure=True
                row.update(reason=str(exc),chi_square=None,converged=False)
            slices.append(row)
        valid=[s["chi_square"] for s in slices if s["converged"]]
        for row in slices:
            row["delta_chi_square_vs_grid_min"]=row["chi_square"]-min(valid) if row["converged"] else None
        if len(valid)==len(slices) and max(valid)-min(valid)<1 and name not in weak:
            weak.append(name)
        profiles[name]=slices
    objective=residual(best.x)
    alternative=[unpack(r.x) for r in convergence if abs(r.cost-best.cost)<1e-7
                 and np.linalg.norm(r.x-best.x, ord=np.inf)>.02]
    status=("sample_resolution_insufficient" if weak or alternative or rank<len(names) else
            "profile_incomplete" if failure else "local_fit_only")
    return {**result,"status":status,"estimate":unpack(best.x),
            "chi_square":float(objective@objective),"profiles":profiles,
            "profile_scope":"One nuisance fit per grid point, without penalty; local values, not global confidence limits.",
            "weak_parameters":weak,"alternative_minima":alternative,
            "at_bound":[k for k,a in zip(names,best.active_mask) if a],
            "sensitivity":J.tolist(),"rank":rank,"singular_values":sv.tolist(),
            "relative_rank_tolerance":rank_rtol,
            "linearized_standard_errors":None if se is None else dict(zip(names,map(float,se*width)))}

"""Independent checks for narrowly specified source propositions.

Each verifier returns (symbolic verification, numerical agreement with
the reported result, number of checked claims). Never execute a source
program. A true verdict does not authorize transfer to a new problem.
"""
from __future__ import annotations

from fractions import Fraction
import math
import re

from . import laboratory, proofs


def rational(x):
    if type(x) not in (str,int) or not re.fullmatch(r"-?\d{1,32}(?:\.\d{1,32}|/[1-9]\d{0,31})?",str(x)):
        raise ValueError("Use bounded integers, decimal text or exact fractions")
    return Fraction(str(x))


def agrees(exact, printed, digits):
    """Nearest, ties to even. Require explicit units and precision upstream."""
    if digits is not None and (type(digits) is not int or not 0<=digits<=12):
        raise ValueError("Use null for exact equality or 0-12 decimal places")
    target=rational(printed)
    return target==(round(exact,digits) if digits is not None else exact)


def linear_optimum(p):
    """A single reported objective in standard nonnegative-variable form."""
    import sympy as sp
    if set(p)!={"A","b","c","sense","objective","digits"} or p["sense"] not in ("min","max"):
        raise ValueError("Supply a bounded model description and the reported optimum")
    s=1 if p["sense"]=="max" else -1
    c=[str(s*rational(v)) for v in p["c"]]
    a=[[str(rational(x)) for x in row] for row in p["A"]]
    b=[str(rational(x)) for x in p["b"]]
    result=laboratory.function("linear_proofs.recover")(a,b,c)
    cert=result["certificate"]
    if result["status"]!="optimal" or not cert or not proofs.check(cert)["ok"]:
        return False,False,0
    x=sp.Matrix(list(map(sp.Rational,cert["x"])))
    y=sp.Matrix(list(map(sp.Rational,cert["y"])))
    at=sp.Matrix([[sp.Rational(v) for v in row] for row in a])
    bt=sp.Matrix(list(map(sp.Rational,b)))
    ct=sp.Matrix(list(map(sp.Rational,c)))
    # Express the full objective gap for an arbitrary feasible z as a sum
    # of nonnegative slack products, not only at the recovered vertex.
    z=sp.Matrix(sp.symbols(f"z0:{len(c)}"))
    reduced=at.T*y-ct
    gap=bt.dot(y)-ct.dot(z)
    identity=sp.expand(gap-y.dot(bt-at*z)-reduced.dot(z))
    symbolic=(identity==0 and min(y)>=0 and min(reduced)>=0 and min(x)>=0
              and min(bt-at*x)>=0 and ct.dot(x)==bt.dot(y))
    exact=Fraction(result["value"])*s
    numerical=(math.isclose(result["numerical_value"]*s,float(exact),abs_tol=1e-8,rel_tol=1e-10)
               and agrees(exact,p["objective"],p["digits"]))
    return bool(symbolic),numerical,1


VALIDATORS={"linear_optimum":linear_optimum}


def integer_optimum(p):
    """Finite integer box. Exact affine forms on every lattice point vs HiGHS."""
    import itertools
    import numpy as np
    import sympy as sp
    from scipy.optimize import Bounds, LinearConstraint, milp
    if set(p)!={"A","b","c","box","sense","objective","x"} or p["sense"] not in ("min","max"):
        raise ValueError("Provide an integer box, A*x<=b, c, sense, objective and reported optimizer")
    A,b,c,box,x=(p[k] for k in ("A","b","c","box","x"))
    n=len(c)
    if (not 1<=n<=16 or not 1<=len(A)==len(b)<=36 or len(x)!=n or len(box)!=n
            or any(len(row)!=n for row in A) or any(len(pair)!=2 for pair in box)
            or any(type(i) is not int or abs(i)>10**6 for line in [*A,b,c,*box,x] for i in line)
            or any(l>h for l,h in box)):
        raise ValueError("Use conformable bounded integer arrays; scale fractions first")
    if math.prod(h-l+1 for l,h in box)*n*(len(A)+1)>750000:
        raise ValueError("Use a separately checked certificate for large lattices")
    sign=1 if p["sense"]=="min" else -1
    z=sp.Matrix(sp.symbols(f"z0:{n}"))
    slack=sp.Matrix(b)-sp.Matrix(A)*z
    gap=sign*(sp.Matrix(c).dot(z)-sp.Rational(rational(p["objective"])))
    forms=[sp.Poly(expr,*z) for expr in list(slack)+[gap]]
    # Compile only coefficients, never executable input. Every integer in
    # the finite box must violate a constraint or have non-negative gap.
    exact=[[v.nth(*e) for e in [tuple(i==j and 1 or 0 for i in range(n)) for j in range(n)]+[(0,)*n]]
           for v in forms]
    witnessed=False
    count=0
    for point in itertools.product(*(range(l,h+1) for l,h in box)):
        values=[sum(v*t for v,t in zip(row,point))+row[-1] for row in exact]
        if min(values[:-1])<0:
            continue
        count+=1
        if values[-1]<0:
            return False,False,count
        witnessed |= bool(list(point)==x and values[-1]==0)
    low,high=zip(*box)
    r=milp(sign*np.array(c,dtype=float),integrality=1,
           bounds=Bounds(low,high),constraints=LinearConstraint(A,-np.inf,b),
           options={"time_limit":5.0,"mip_rel_gap":0.0})
    numeric=bool(r.success and abs(r.fun*sign-float(rational(p["objective"])))<=1e-7
                 and int(np.dot(c,x))==rational(p["objective"]) and np.all(np.dot(A,x)<=b))
    return witnessed,numeric,count


def assignment(p):
    """A square assignment by exact subset recursion vs independent matching."""
    import sympy as sp
    from scipy.optimize import linear_sum_assignment
    if set(p)!={"cost","plan","objective"}:
        raise ValueError("Supply a square cost matrix, zero-based column plan and minimum cost")
    n=len(p["cost"])
    if (not 1<=n<=12 or any(len(r)!=n for r in p["cost"])
            or any(type(j) is not int for j in p["plan"]) or sorted(p["plan"])!=list(range(n))):
        raise ValueError("Require a permutation on a small square matrix")
    mat=sp.Matrix([[sp.Rational(rational(v)) for v in row] for row in p["cost"]])
    total=sp.Rational(rational(p["objective"]))
    dp={0:sp.Integer(0)}
    for mask in range(1,1<<n):
        row=mask.bit_count()-1
        dp[mask]=min(dp[mask^(1<<j)]+mat[row,j] for j in range(n) if mask>>j&1)
    P=sp.eye(n)[p["plan"],:]
    symbolic=(P*P.T==sp.eye(n) and (mat*P.T).trace()==dp[(1<<n)-1]==total)
    rows,cols=linear_sum_assignment([[float(rational(v)) for v in r] for r in p["cost"]])
    numeric=sum(rational(p["cost"][i][j]) for i,j in zip(rows,cols))==rational(p["objective"])
    return symbolic,numeric,1


VALIDATORS.update(integer_optimum=integer_optimum,assignment=assignment)


def polynomial_bound(p):
    """Prove an attainable polynomial bound, compare symbolic and numerical forms."""
    import numpy as np
    import sympy as sp
    from scipy.optimize import minimize
    if set(p)!={"certificate","start","objective","digits"}:
        raise ValueError("Supply the proof, independent start, printed value and rounding")
    q=p["certificate"]
    if q.get("method")!="polynomial_optimum" or "terms" in q or len(q.get("nonnegative",[]))>16:
        raise ValueError("This verifier supports small constant-multiplier bounds")
    if not proofs.check(q)["ok"]:
        return False,False,0
    ring=proofs._Ring(q["variables"])
    n=len(ring.names)
    start=list(map(rational,p["start"]))
    point=list(map(rational,q["x"]))
    if len(start)!=n or start==point:
        raise ValueError("Use a different numerical starting point of the same dimension")
    z=sp.symbols(f"z0:{n}")
    def forms(expr):
        poly=ring.parse(expr)
        if len(poly)>64 or max((sum(k) for k in poly),default=0)>6:
            raise ValueError("Split complex identities into smaller parts")
        expr=sum((sp.Rational(v)*math.prod(t**a for t,a in zip(z,k)) for k,v in poly.items()),sp.Integer(0))
        # Arithmetic callable without lambdify or code generation.
        items=[(float(c),k) for k,c in poly.items()]
        def evaluate(x):
            return sum(c*math.prod(t**a for t,a in zip(x,k)) for c,k in items)
        return expr,evaluate
    f,num=forms(q["objective"])
    sign=1 if q["sense"]=="min" else -1
    value=rational(q["value"])
    gap=sign*(f-sp.Rational(value))
    constraints=[]
    for key,mults,typ in [("nonnegative","weights","ineq"),("zero","multiples","eq")]:
        polys=q.get(key,[])
        for formula,m in zip(polys,q.get(mults,[0]*len(polys)),strict=True):
            expr,fun=forms(formula)
            constraints.append({"type":typ,"fun":fun})
            gap-=forms(m)[0]*expr
    r=sp.expand(gap)
    if sp.Poly(r,*z).total_degree()>2:
        return False,False,0
    u=dict(zip(z,(sp.Rational(v) for v in point)))
    symbolic=(r.subs(u)==0 and all(sp.diff(r,t).subs(u)==0 for t in z)
              and sp.hessian(r,z).is_positive_semidefinite is True)
    with np.errstate(over="raise",invalid="raise"):
        opt=minimize(lambda x:sign*num(x),np.array(start,dtype=float),constraints=constraints,
                     method="SLSQP",options={"ftol":1e-10,"maxiter":350})
    good=all((abs(row["fun"](opt.x)) if row["type"]=="eq" else -row["fun"](opt.x))<=1e-7
             for row in constraints)
    numeric=(opt.success and good and math.isclose(sign*opt.fun,float(value),abs_tol=1e-7,rel_tol=1e-10)
             and agrees(value,p["objective"],p["digits"]))
    return symbolic,bool(numeric),1


def rayleigh(p):
    """Enclose a rational symmetric quadratic form on the unit sphere."""
    import numpy as np
    import sympy as sp
    if set(p)!={"matrix","sense","digits","value"} or p["sense"] not in ("min","max"):
        raise ValueError("Supply a symmetric matrix, extremum and stated precision")
    n=len(p["matrix"])
    digits=p["digits"]
    if not 1<=n<=10 or any(len(row)!=n for row in p["matrix"]) or type(digits) is not int or not 0<=digits<=12:
        raise ValueError("Small square matrix and up to twelve decimals")
    t=rational(p["value"])
    if round(t,digits)!=t:
        return False,False,0
    a=sp.Matrix([[sp.Rational(rational(v)) for v in row] for row in p["matrix"]])
    if a!=a.T:
        raise ValueError("This verifier requires a symmetric matrix")
    # Isolate the extreme root with exact endpoints. Refuse rounding ties.
    intervals=a.charpoly().as_poly().intervals(eps=sp.Rational(1,10**(digits+7)))
    sign=0 if p["sense"]=="min" else -1
    l,u=intervals[sign][0]
    h=sp.Rational(1,2*10**digits)
    inside=bool(sp.Rational(t)-h<l<=u<sp.Rational(t)+h)
    num=np.asarray(a,dtype=float)
    w,v=np.linalg.eigh(num)
    loss=np.linalg.norm(num@v[:,sign]-w[sign]*v[:,sign])
    return inside,bool(abs(w[sign]-float(t))<float(h) and loss<float(h)),1


VALIDATORS.update(polynomial_bound=polynomial_bound,rayleigh=rayleigh)


def precedence(p):
    """Path polynomial vs. event recursion. Verify duration only."""
    import sympy as sp
    if set(p)!={"tasks","unit","duration"} or not 1<=len(p["tasks"])<=13:
        raise ValueError("Use a small precedence graph")
    tasks=p["tasks"]
    r=laboratory.function("project_network.schedule")(tasks,p["unit"])
    if any(type(t["duration"]) is not int or not 0<=t["duration"]<=10000 for t in tasks.values()):
        raise ValueError("Use integer ticks")
    z=sp.Symbol("z")
    sinks=tasks.keys()-{v for row in tasks.values() for v in row.get("after",[])}
    def terms(k,total):
        pred=tasks[k].get("after",[])
        total+=tasks[k]["duration"]
        if not pred:
            yield z**total
        for i in pred:
            yield from terms(i,total)
    poly=sp.Poly(sp.Add(*(term for k in sinks for term in terms(k,0))),z)
    return (bool(poly.degree()==rational(p["duration"]) and poly.LC()==r["critical_path_count"]),
            r["duration"]==rational(p["duration"]),1)


def marginal_flow(p):
    """Check the value of the quoted order plan under specified arc data.
    Only the reported optimum and the feasibility of this plan are covered.
    """
    import sympy as sp
    if (set(p)!={"supply","arcs","plan","optimum","digits","scale"} or
            len(p["arcs"])>300 or len(p["supply"])>80 or
            sum(bool(e.get("setup") or e.get("minimum",0)>1) and
                not e.get("required") for e in p["arcs"])>8):
        raise ValueError("Use a bounded integral network")
    scale=rational(p["scale"])
    if scale<=0:
        raise ValueError("Explicit positive cost units per reported unit")
    r=laboratory.function("convex_flow.minimize")(p["supply"],p["arcs"])
    if not r["feasible"]:
        return False,False,0
    rows=list(p["supply"])
    edges=p["arcs"]
    f=p["plan"]
    if set(f)!={e["id"] for e in edges}:
        raise ValueError("Supply the entire written plan")
    B=sp.zeros(len(rows),len(edges))
    w=sp.zeros(len(edges),1)
    cost=0
    j,a,b,n=sp.symbols("j a b n",integer=True)
    expression=sp.summation(a+(j-1)*b,(j,1,n))
    for i,e in enumerate(edges):
        x=f[e["id"]]
        if (type(x) is not int or not 0<=x<=e["capacity"]
                or ((x>0 or e.get("required")) and x<e.get("minimum",0))):
            return False,False,0
        B[rows.index(e["tail"]),i]=1
        B[rows.index(e["head"]),i]=-1
        w[i]=x
        cost+=expression.subs({a:e["first"],b:e.get("step",0),n:x})+(e.get("setup",0) if x else 0)
    exact=(B*w==sp.Matrix(list(p["supply"].values())) and cost==r["optimum"])
    return bool(exact),agrees(Fraction(r["optimum"])/scale,p["optimum"],p["digits"]),1


VALIDATORS.update(precedence=precedence,marginal_flow=marginal_flow)


def polynomial_ls(p):
    """Unweighted ordinary least squares, descending coefficient order."""
    import numpy as np
    import sympy as sp
    if set(p)!={"x","y","coefficients","digits"}:
        raise ValueError("Use x,y and descending coefficients")
    n=len(p["x"])
    m=len(p["coefficients"])
    if not (1<=m<=8 and m<=n<=160 and n==len(p["y"])):
        raise ValueError("Small polynomial problem required")
    x=[sp.Rational(rational(v)) for v in p["x"]]
    y=sp.Matrix([sp.Rational(rational(v)) for v in p["y"]])
    A=sp.Matrix([[v**j for j in reversed(range(m))] for v in x])
    if A.rank()!=m:
        raise ValueError("Polynomial not uniquely estimable")
    exact=(A.T*A).inv()*A.T*y
    if type(p["digits"]) is not int:
        raise ValueError("Give the number of printed decimals")
    ok=all(agrees(Fraction(w),v,p["digits"]) for w,v in zip(exact,p["coefficients"]))
    num,_,rank,_=np.linalg.lstsq(np.asarray(A,dtype=float),np.array(y,dtype=float).ravel(),rcond=None)
    matches=all(abs(u-float(v))<=.500001*10**-p["digits"] for u,v in zip(num,p["coefficients"]))
    return bool(ok and A.T*(A*exact-y)==sp.zeros(m,1)),bool(rank==m and matches),m


def interpolant(p):
    """Exact truncated power basis versus a numeric piecewise interpolant."""
    import sympy as sp
    if set(p)!={"x","y","method","values","queries","integral","digits"}:
        raise ValueError("Supply the observations, printed values and optional full integral")
    n=len(p["x"])
    method=p["method"]
    if (method not in ("linear","not-a-knot","four-point") or len(p["y"])!=n
            or not (2 if method=="linear" else 4)<=n<=28
            or len(p["values"])!=len(p["queries"]) or len(p["queries"])>100
            or (not p["values"] and p["integral"] is None) or type(p["digits"]) is not int):
        raise ValueError("Use bounded paired observations and a printed check value")
    x,y,q=([sp.Rational(rational(z)) for z in p[k]] for k in ("x","y","queries"))
    if any(u>=v for u,v in zip(x,x[1:])) or not all(x[0]<=v<=x[-1] for v in q):
        raise ValueError("Ordered abscissae and no extrapolation")
    deg=1 if method=="linear" else 3
    knots=x[2:-2] if method=="not-a-knot" else x[1:-1]
    def basis(v,integrate=False):
        t=int(integrate)
        return sp.Matrix([(v-x[0])**(i+t)/(i+t if t else 1) for i in range(deg+1)]+[
            max(sp.S.Zero,v-z)**(deg+t)/(deg+t if t else 1) for z in knots])
    A=sp.Matrix.hstack(*(basis(v) for v in x)).T
    values=sp.Matrix(y)
    if method=="four-point":
        u=sp.Symbol("u")
        for region in (slice(0,4),slice(None,-5,-1)):
            end=x[region][0]
            deriv=sp.interpolate(list(zip(x[region],y[region])),u).diff(u).subs(u,end)
            row=[0,1,2*(end-x[0]),3*(end-x[0])**2]+[3*max(sp.S.Zero,end-z)**2 for z in knots]
            A=A.col_join(sp.Matrix([row]))
            values=values.col_join(sp.Matrix([deriv]))
    c=A.inv(method="DM")*values
    vals=[basis(v).dot(c) for v in q]
    exp=list(p["values"])
    result=laboratory.function("interpolation_lab.compare")(
        list(map(float,x)),list(map(float,y)),x_unit="u",y_unit="v",regime="given",
        queries=list(map(float,q)),methods=[method],max_gap=float(x[-1]-x[0]),crosscheck=False)["methods"][method]
    num=result["samples"]
    if p["integral"] is not None:
        vals.append(basis(x[-1],True).dot(c))
        exp.append(p["integral"])
        num.append(result["integral"])
    symbolic=all(agrees(Fraction(a),v,p["digits"]) for a,v in zip(vals,exp))
    numeric=all(abs(a-float(rational(v)))<=.500001*10**-p["digits"] for a,v in zip(num,exp))
    return bool(symbolic),bool(numeric),len(exp)


VALIDATORS.update(interpolant=interpolant,polynomial_ls=polynomial_ls)


def linear_modes(p):
    """Check a quoted analytic vector solution of a real linear IVP.

    Each mode is exp(rate*t) times a vector amplitude. Include constant
    forcing as a constant state. Compare independently to implicit integration.
    """
    import numpy as np
    import sympy as sp
    if set(p)!={"matrix","initial","modes","end"}:
        raise ValueError("Provide matrix, initial, modes and a positive endpoint")
    n=len(p["initial"])
    if (not 1<=n<=10 or len(p["matrix"])!=n or any(len(v)!=n for v in p["matrix"])
            or not 1<=len(p["modes"])<=12):
        raise ValueError("Small system and one initial value per component required")
    def rational_array(v):
        if len(v)!=n:
            raise ValueError("State dimensions differ")
        return [sp.Rational(rational(x)) for x in v]
    A=sp.Matrix([rational_array(v) for v in p["matrix"]])
    z=sp.Matrix(rational_array(p["initial"]))
    end=rational(p["end"])
    if end<=0 or max(sum(abs(u) for u in row) for row in A.tolist())*end>24:
        raise ValueError("Choose a short verification interval")
    coeff={}
    for mode in p["modes"]:
        if set(mode)!={"rate","amplitude"}:
            raise ValueError("Provide rate and amplitude")
        v=sp.Matrix(rational_array(mode["amplitude"]))
        r=sp.Rational(rational(mode["rate"]))
        if abs(r)*end>24:
            raise ValueError("Reduce the comparison horizon")
        coeff[r]=coeff.get(r,sp.zeros(n,1))+v
    symbolic=all(A*v==a*v for a,v in coeff.items()) and sum(coeff.values(),sp.zeros(n,1))==z
    t=np.linspace(0,float(end),19)
    f=np.asarray(A,dtype=float)
    sol=laboratory.function("evolution.ode")(
        lambda x,y:f@y,np.asarray(z,dtype=float).ravel(),t,method="Radau",rtol=1e-11,atol=1e-13,max_steps=5000)
    analytic=sum(np.exp(float(a)*t[:,None])*np.asarray(v,dtype=float).ravel() for a,v in coeff.items())
    numeric=np.allclose(sol["state"],analytic,rtol=1e-9,atol=1e-10)
    return bool(symbolic),bool(numeric),n


VALIDATORS.update(linear_modes=linear_modes)


def one_factor(p):
    """Rebuild one-way fixed-effect sums of squares and the omnibus F."""
    import sympy as sp
    from scipy.stats import f_oneway
    if set(p)!={"groups","between","within","statistic","digits"}:
        raise ValueError("Provide groups, between and within sums, F and precision per result")
    raw=p["groups"]
    if not 2<=len(raw)<=16 or any(not 2<=len(g)<=60 for g in raw) or len(p["digits"])!=3:
        raise ValueError("Use 2..16 groups, 2..60 readings each, and three precisions")
    groups=[[sp.Rational(rational(v)) for v in g] for g in raw]
    n=sum(map(len,groups))
    total=sum(map(sum,groups))
    reduction=sum(sum(g)**2/len(g) for g in groups)
    within=sum(u*u for g in groups for u in g)-reduction
    if within==0:
        raise ValueError("No error scale")
    between=reduction-total**2/n
    f=between*(n-len(groups))/(within*(len(groups)-1))
    pairs=list(zip([p["between"],p["within"],p["statistic"]],p["digits"]))
    symbolic=all(agrees(Fraction(v),ref,d) for v,(ref,d) in zip([between,within,f],pairs))
    x=[list(map(float,g)) for g in groups]
    mean=math.fsum(map(math.fsum,x))/n
    u=math.fsum(len(g)*(math.fsum(g)/len(g)-mean)**2 for g in x)
    v=math.fsum((val-math.fsum(g)/len(g))**2 for g in x for val in g)
    numerical=all(abs(value-float(rational(key)))<=.500001*10**-digits
                  for value,(key,digits) in zip([u,v,f_oneway(*x).statistic],pairs))
    return bool(symbolic),bool(numerical),3


def design_ls(p):
    """Check all coefficients in a fixed design. No implicit intercept."""
    import numpy as np
    import sympy as sp
    if set(p)!={"design","response","coefficients","digits"}:
        raise ValueError("Provide the full design matrix, response, coefficients and digits")
    n=len(p["design"])
    m=len(p["coefficients"])
    if (not 1<=m<=12 or not m<n<=120 or len(p["response"])!=n or
            any(len(row)!=m for row in p["design"]) or type(p["digits"]) is not int):
        raise ValueError("Require a small complete rectangular regression with residual degrees of freedom")
    A=sp.Matrix([[sp.Rational(rational(v)) for v in row] for row in p["design"]])
    b=sp.Matrix([sp.Rational(rational(v)) for v in p["response"]])
    if A.rank()!=m:
        raise ValueError("Rank deficient")
    exact=(A.T*A).inv()*(A.T*b)
    ok=all(agrees(Fraction(v),ref,p["digits"]) for v,ref in zip(exact,p["coefficients"]))
    fit,_,rank,_=np.linalg.lstsq(np.asarray(A,float),np.asarray(b,float).ravel(),rcond=None)
    good=all(abs(x-float(rational(y)))<=.500001*10**-p["digits"] for x,y in zip(fit,p["coefficients"]))
    return bool(ok and A.T*(A*exact-b)==sp.zeros(m,1)),bool(good and rank==m),m


VALIDATORS.update(one_factor=one_factor,design_ls=design_ls)


def matrix_steps(p):
    """Finite matrix powers, independent iteration and selected entries."""
    import sympy as sp
    if set(p)!={"matrix","initial","outputs","digits"} or not 1<=len(p["outputs"])<=64:
        raise ValueError("Give one or more finite iterates")
    d=len(p["initial"])
    if not 1<=d<=10 or len(p["matrix"])!=d or any(len(r)!=d for r in p["matrix"]):
        raise ValueError("Use small square systems")
    marks={}
    for v in p["outputs"]:
        if (set(v)!={"step","variable","value"} or type(v["step"]) is not int or
                type(v["variable"]) is not int or not 1<=v["step"]<=100 or not 0<=v["variable"]<d):
            raise ValueError("Invalid step or zero-based variable")
        key=(v["step"],v["variable"])
        if key in marks:
            raise ValueError("Duplicate requested output")
        marks[key]=v["value"]
    A=sp.Matrix([[sp.Rational(rational(v)) for v in r] for r in p["matrix"]])
    x=sp.Matrix([sp.Rational(rational(v)) for v in p["initial"]])
    exact={t:A**t*x for t in set(t for t,i in marks)}
    matched=all(agrees(Fraction(exact[t][i]),v,p["digits"]) for (t,i),v in marks.items())
    ref=laboratory.function("recurrence.affine")(
        [list(map(float,r)) for r in A.tolist()],list(map(float,x)),steps=max(exact))["values"]
    tol=1e-12 if p["digits"] is None else .500001*10**-p["digits"]
    numeric=all(abs(float(rational(v))-ref[t][i])<=tol for (t,i),v in marks.items())
    return bool(matched),bool(numeric),len(marks)


VALIDATORS.update(matrix_steps=matrix_steps)


def column_moments(p):
    """Check reported moments including ddof and nearest-even square root rounding."""
    import numpy as np
    import sympy as sp
    if set(p)!={"matrix","mean","std","ddof","digits"}:
        raise ValueError("Provide the exact training rows, ddof and reported precision")
    a,ddof,k = p["matrix"],p["ddof"],p["digits"]
    if (type(ddof) is not int or ddof not in (0,1) or type(k) is not int or not 0<=k<=12
            or not 2<=len(a)<=256 or not 1<=len(p["mean"])==len(p["std"])<=24
            or not all(len(row)==len(p["mean"]) for row in a)):
        raise ValueError("Check sample size, dimensions and reporting precision")
    n = len(a)
    for values,mean,sd in zip(zip(*a),p["mean"],p["std"]):
        q = [rational(v) for v in values]
        v = sp.Matrix(list(map(sp.Rational,q)))
        u = sum(v)/n
        d = v-sp.ones(n,1)*u
        var = d.dot(d)/(n-ddof)
        if sum(d)!=0 or var*(n-ddof)!=v.dot(v)-n*u**2:
            return False,False,0
        # Test squared half-unit endpoints exactly. Avoid float conversion at ties.
        t = rational(sd)*10**k
        w = Fraction(var)*10**(2*k)*4
        lo,hi = max(2*t-1,0)**2,(2*t+1)**2
        if (not agrees(Fraction(u),mean,k) or t<0 or t.denominator!=1 or not lo<=w<=hi
                or (w in (lo,hi) and t%2)):
            return True,False,0
        x = np.array(q,dtype=float)
        if (not math.isclose(x.mean(),float(u),abs_tol=1e-12,rel_tol=1e-10) or
                not math.isclose(x.std(ddof=ddof),math.sqrt(float(var)),abs_tol=1e-12,rel_tol=1e-10)):
            return True,False,0
    return True,True,len(p["mean"])*2


VALIDATORS.update(column_moments=column_moments)


def spectrum(p):
    """Check an entire printed PCA spectrum, CA singular spectrum or CCA roots.

    Form a rational (possibly non-symmetric) matrix similar to the whitened
    symmetric problem. Isolate its characteristic roots with multiplicity.
    Require every root interval to be inside its reported rounding cell.
    Independently compare with a floating point SVD on the data/whitened blocks.
    """
    import sympy as sp
    import numpy as np
    from scipy.linalg import solve_triangular

    mode=p["form"]
    if set(p)!={"matrix","form","digits","values"}|({"split"} if mode=="canonical" else set()):
        raise ValueError("Specify the spectrum, complete input and precision")
    k = p["digits"]
    m = p["matrix"]
    if (type(k) is not int or not 0<=k<=10 or not 2<=len(m)<=100
            or not 2<=len(m[0])<=12 or not all(len(a)==len(m[0]) for a in m)
            or any(len(str(z))>14 for a in m for z in a)):
        raise ValueError("Check small matrix bounds and precision")
    M=sp.Matrix([[sp.Rational(rational(z)) for z in a] for a in m])
    Z=np.array(M,dtype=float)
    n,q=M.shape
    squared = mode!="pca"
    if mode=="canonical":
        j=p["split"]
        if (type(j) is not int or not 1<=j<n or n!=q or M!=M.T
                or any(M[i,i]!=1 for i in range(n)) or not M.is_positive_definite):
            raise ValueError("Supply a positive definite correlation matrix partitioned by column")
        A,B,C=M[:j,:j],M[:j,j:],M[j:,j:]
        S=A.inv()*B*C.inv()*B.T if j<=q-j else C.inv()*B.T*A.inv()*B
        Q=solve_triangular(np.linalg.cholesky(Z[:j,:j]),Z[:j,j:],lower=True)
        W=solve_triangular(np.linalg.cholesky(Z[j:,j:]),Q.T,lower=True)
        ref=np.linalg.svd(W,compute_uv=False)
    elif mode=="pca":
        if q>8 or n<=q:
            raise ValueError("Check a tall matrix with at most eight features")
        G=n*M.T*M-(sp.ones(1,n)*M).T*(sp.ones(1,n)*M)
        if min(G.diagonal())<=0:
            raise ValueError("Constant columns have undefined correlation")
        S=sp.diag(*[1/d for d in G.diagonal()])*G
        ref=np.linalg.svd((Z-Z.mean(0))/Z.std(0),compute_uv=False)**2/n
    elif mode=="correspondence":
        if min(M)<0 or min(n,q)>8:
            raise ValueError("Need a small nonnegative mass table")
        if n<q:
            M,Z,n,q=M.T,Z.T,q,n
        r,c=M*sp.ones(q,1),M.T*sp.ones(n,1)
        if min(r)<=0 or min(c)<=0:
            raise ValueError("Zero margin")
        T=M-r*c.T/sum(r)
        S=sp.diag(*[1/t for t in c])*T.T*sp.diag(*[1/t for t in r])*T
        uv=np.outer(Z.sum(1),Z.sum(0))
        ref=np.linalg.svd((Z-uv/Z.sum())/np.sqrt(uv),compute_uv=False)[:-1]
    else:
        raise ValueError("Select pca, canonical or correspondence")
    cells=S.charpoly().as_poly().intervals(eps=sp.Rational(1,10**(2*k+7)))
    roots=[(Fraction(a),Fraction(b)) for (a,b),mult in reversed(cells) for _ in range(mult)]
    if mode=="correspondence":
        if roots[-1]!=(0,0):
            return False,False,0
        roots=roots[:-1]
    if len(p["values"])!=len(roots) or len(roots)!=len(ref):
        return False,False,0
    D=10**k
    for (a,b),target,x in zip(roots,p["values"],ref):
        t=rational(target)*D
        if t<0 or t.denominator!=1:
            raise ValueError("Use nonnegative values at the stated precision")
        l,h=max(0,t-Fraction(1,2))/D,(t+Fraction(1,2))/D
        if squared:
            l,h=l*l,h*h
        if not 0<=l<=a<=b<=h or ((a==l>0 or b==h) and t%2):
            return False,False,0
        if not math.isfinite(x) or abs(float(x)-float(t/D))>.5/D:
            return True,False,0
    return True,True,len(roots)


VALIDATORS.update(spectrum=spectrum)


def lattice_box(p):
    """Small diagonal quadratic over an integer box plus optional affine cuts.

    Check an attained separable lower bound in three independent ways. The
    coordinate minima alone suffice only when their combination is feasible.
    """
    import itertools
    import sympy as sp
    if set(p)!={"quadratic","linear","x","box","A","b","objective","ties"}:
        raise ValueError("Supply diagonal quadratic, linear part, integer box, cuts, optimizer, min and count")
    a,b,x,box,A,d=(p[k] for k in ("quadratic","linear","x","box","A","b"))
    n=len(a)
    if (not 1<=n<=8 or not n==len(b)==len(x)==len(box) or not len(A)==len(d)<=24
            or any(len(r)!=n for r in A) or any(len(row)!=2 for row in box)
            or any(type(t) is not int or abs(t)>100000 for row in [a,b,x,*box,*A,d] for t in row)
            or any(t<=0 for t in a) or type(p["ties"]) is not int
            or any(not lo<=v<=hi or hi-lo>2000 for (lo,hi),v in zip(box,x))):
        raise ValueError("Expected positive diagonal integer quadratics and small conformable integer data")
    target=rational(p["objective"])
    names=[f"u{i}" for i in range(n)]
    z=sp.symbols(f"u0:{n}")
    expr=sum(c*w**2+g*w for c,g,w in zip(a,b,z))
    conditions=[str(h-sum(c*w for c,w in zip(row,z))) for row,h in zip(A,d)]
    conditions+=[str(term) for w,(l,r) in zip(z,box) for term in (w-l,r-w)]
    cert=dict(kind="proof_certificate",method="lattice_optimum",variables=names,sense="min",
              x=x,value=str(target),objective=str(expr),nonnegative=conditions)
    controls=proofs.check(cert)
    symbolic_gap=expr-sp.Rational(target)
    for i,t in enumerate(z):
        lo,hi=box[i]
        root=-sp.Rational(b[i],2*a[i])
        best=max(lo,min(hi,sp.floor(root+sp.Rational(1,2))))
        symbolic_gap-=a[i]*(t**2-best**2)+b[i]*(t-best)
    symbolic=sp.expand(symbolic_gap)==0 and controls["ok"]
    minimizers=[]
    cost=0
    for a0,b0,(lo,hi) in zip(a,b,box):
        values=[(a0*v*v+b0*v,v) for v in range(lo,hi+1)]
        low=min(values)[0]
        cost+=low
        minimizers.append([v for val,v in values if val==low])
    valid=[list(row) for row in itertools.product(*minimizers)
           if all(sum(c*w for c,w in zip(r,row))<=h for r,h in zip(A,d))]
    return bool(symbolic),bool(x in valid and cost==target and len(valid)==p["ties"]),len(valid)


VALIDATORS.update(lattice_box=lattice_box)


def stationary_rank(p):
    """Independent rational resolvent of a directed unweighted graph with uniform sinks."""
    import sympy as sp
    if set(p)!={"nodes","edges","damping","reported","digits"}:
        raise ValueError("Give a directed graph, damping factor and reported vector")
    nodes,edges,d = p["nodes"],p["edges"],rational(p["damping"])
    n=len(nodes)
    if (not 2<=n<=24 or not 0<d<1 or any(len(e)!=2 for e in edges)
            or not all(isinstance(s,str) and s.strip() for s in nodes)
            or len(set(nodes))!=n or len(p["reported"])!=n):
        raise ValueError("Use a small simple graph and an aligned score list")
    result=laboratory.function("graph_spatial.network_centrality_summary")(
        edges,nodes=nodes,directed=True,damping=float(d),limit=n)
    scores={r["node"]:r["pagerank"] for r in result["top_nodes"]}
    A=sp.zeros(n)
    for i,j in edges:
        A[nodes.index(i),nodes.index(j)]=1
    d=sp.Rational(d)
    for i in range(n):
        total=sum(A.row(i))
        A[i,:]=A.row(i)/total if total else sp.ones(1,n)/n
    r=(sp.eye(n)-d*A.T).inv()*sp.ones(n,1)*(1-d)/n
    exact=bool(min(r)>0 and sum(r)==1 and A*sp.ones(n,1)==sp.ones(n,1)
               and d*A.T*r+sp.ones(n,1)*(1-d)/n==r)
    numeric=all(agrees(Fraction(int(t.p),int(t.q)),s,p["digits"]) and
                math.isclose(scores[i],float(t),rel_tol=0,abs_tol=1.e-10)
                for i,t,s in zip(nodes,r,p["reported"]))
    return exact,numeric,n


VALIDATORS.update(stationary_rank=stationary_rank)


def _exp_bounds(value):
    """Outward bounds by an absolute Taylor tail followed by directed rounding."""
    if abs(value)>2:
        raise ValueError("Outside the certified exponent range")
    term=total=Fraction(1)
    for k in range(1,65):
        term*=value/k
        total+=term
    # For terms k>=65 the next ratio is below 1/2.
    error=2*abs(term*value)/65
    scale=10**64
    return (Fraction(math.floor((total-error)*scale),scale),
            Fraction(math.ceil((total+error)*scale),scale))


def grey_response(p):
    """Verify printed GM(1,1) increments. Index zero is the initial observation."""
    import sympy as sp
    if set(p)!={"data","start","reported","digits"}:
        raise ValueError("Supply data, start index, reported increments and digits")
    x=[rational(v) for v in p["data"]]
    k=p["start"]
    m=len(p["reported"])
    if not (4<=len(x)<=64 and min(x)>0 and type(k) is int and 1<=k<k+m<=100
            and type(p["digits"]) is int and 0<=p["digits"]<=12):
        raise ValueError("Small positive equal-interval series and non-initial terms required")
    A=sp.Matrix([[-sp.Rational(sum(x[:i])+v/2),1] for i,v in enumerate(x) if i])
    b=sp.Matrix([sp.Rational(v) for v in x[1:]])
    a,u=map(Fraction,(A.T*A).inv()*A.T*b)
    lo,hi=_exp_bounds(-a)
    result=laboratory.function("forecast_suite.gm11_forecast")(
        list(map(float,x)),steps=max(0,k+m-len(x)))
    pred=result["fitted"]+result["forecast"]
    exact=good=True
    for t,answer in enumerate(p["reported"],k):
        # Difference of two cumulative responses. The limits apply
        # independently to both powers, including when a<0.
        limits=(u,u) if not a else ((x[0]-u/a)*(lo**t-hi**(t-1)),
                                     (x[0]-u/a)*(hi**t-lo**(t-1)))
        exact &= all(agrees(v,answer,p["digits"]) for v in limits)
        good &= abs(pred[t]-float(rational(answer)))<=.500001*10**-p["digits"]
    return exact,good,m


def equilibrium(p):
    """Common limiting law. A stationary vector alone does not suffice."""
    import numpy as np
    if set(p)!={"transition","reported","digits"}:
        raise ValueError("Provide exact transitions and the claimed common limiting law")
    n=len(p["reported"])
    r=laboratory.function("finite_chain.analyse")([str(i) for i in range(n)],
        [1]+[0]*(n-1),steps=1,transition=p["transition"])
    if not r["common_limit"] or len(r["limit"])!=n:
        return False,False,n
    M=np.asarray([[float(Fraction(x)) for x in row] for row in r["transition"]])
    sol,_,rank,_=np.linalg.lstsq(np.vstack((M.T-np.eye(n),np.ones(n))),np.r_[np.zeros(n),1.],rcond=None)
    ok=all(agrees(Fraction(f),ref,p["digits"]) for f,ref in zip(r["limit"],p["reported"]))
    return ok,bool(rank==n and all(abs(float(Fraction(v))-t)<1.e-10 for v,t in zip(r["limit"],sol))),n


VALIDATORS.update(grey_response=grey_response,equilibrium=equilibrium)

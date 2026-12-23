"""Small auditable IVP solvers and checks for numerical refinement.

Library callbacks are for trusted local scripts. The JSON interface uses only
linear_ode and refinement. Wall time is intentionally not a numerical output.
"""
from __future__ import annotations

from fractions import Fraction
import math

import numpy as np


def _array(v, ndim=None):
    a=np.asarray(v)
    if (a.dtype.kind not in "fiu" or (ndim is not None and a.ndim!=ndim)
            or not a.size or not np.isfinite(a).all()):
        raise ValueError("Use finite arrays of the stated shape")
    return a.astype(float)


def _number(x):
    if type(x) not in (int,float) or not math.isfinite(x):
        raise ValueError("Use a finite scalar")
    return float(x)


def _times(v):
    t=_array(v,1)
    if t.size<2 or np.any(np.diff(t)<=0) or not np.all(np.isfinite(np.diff(t))):
        raise ValueError("Use strictly increasing time stamps or grid coordinates")
    return t


def bisect_grid(grid, parts=2):
    """Subdivide every interval, including short final steps and break points."""
    x=_times(grid)
    if type(parts) is not int or parts<2:
        raise ValueError("parts must be an integer >=2")
    mid=x[:-1,None]+np.diff(x)[:,None]*(np.arange(parts)/parts)[None,:]
    return _times(np.r_[mid.ravel(),x[-1]])


def explicit_amplification(eigenvalues, steps, method):
    """Scalar stability polynomial |R(h lambda)|. Not a nonnormal or nonlinear bound."""
    a=np.asarray(eigenvalues,dtype=complex)
    t=_array(steps,1)
    if not a.size or not np.isfinite(a).all() or np.any(t<=0) or method not in ("heun","rk4"):
        raise ValueError("Pass finite eigenvalues and positive steps for heun or rk4")
    z=np.unique(t)[:,None]*a.ravel()[None,:]
    poly=1+z+z**2/2
    if method=="rk4":
        poly+=z**3/6+z**4/24
    return float(np.abs(poly).max())


def ode(rhs, initial, times, *, method="rk4", max_step=None, breakpoints=(), rtol=1e-8, atol=1e-10,
        jac=None, invariants=None, nonnegative=(), exact=None, max_steps=500000):
    """Solve y'=rhs(t,y) on requested times with Heun, RK4, Radau or BDF.

    Fixed steps terminate exactly on requested times and breakpoints.
    At a declared interior jump, stages use the one-sided RHS of the
    active interval. Breakpoints do not implement impulses or state resets.
    Adaptive solvers restart at breakpoints and use dense output in between.
    Segment a discontinuity explicitly if the function has two one-sided
    values there. Invariants are ROWS c for constant c@y. Negative components
    are reported at requested times and internal nodes; none are clipped.
    """
    from scipy.integrate import solve_ivp
    y=_array(initial,1)
    t=_times(times)
    if method not in ("heun","rk4","Radau","BDF") or min(_number(atol),_number(rtol))<=0:
        raise ValueError("Choose a supported method and positive tolerances")
    if type(max_steps) is not int or max_steps<1:
        raise ValueError("max_steps must be a positive integer")
    if jac is not None and method in ("rk4","heun"):
        raise ValueError("Only implicit solvers use a Jacobian")
    step=float(np.max(np.diff(t))) if max_step is None else _number(max_step)
    if step<=0:
        raise ValueError("max_step must be positive")
    breaks=np.array([_number(x) for x in breakpoints],float)
    knots=_times(np.r_[t[0],breaks,t[-1]])
    if ((t[-1]-t[0])/step>max_steps or len(knots)>max_steps+1
            or (method in ("heun","rk4") and len(t)>max_steps+1)):
        raise ValueError("The requested interval exceeds the numerical step budget")
    if any(not isinstance(k,(int,np.integer)) or isinstance(k,bool) or not 0<=k<len(y) for k in nonnegative):
        raise ValueError("Invalid component for nonnegativity")
    initial_copy=y.copy()
    calls=0
    def f(x,u):
        nonlocal calls
        calls+=1
        if calls>(64+4*len(y))*max_steps:
            raise RuntimeError("Exceeded RHS evaluation budget")
        b=_array(rhs(x,u.copy()),1)
        if b.shape!=y.shape:
            raise ValueError("RHS output must be one derivative per state")
        return b
    switches=set(breaks)
    def interior(stamp,left,right):
        # The value at a jump has no mass. Always take the limit on
        # the active side, independently of the callback's < vs <= rule.
        if stamp==left and left in switches:
            q=np.nextafter(left,right)
        elif stamp==right and right in switches:
            q=np.nextafter(right,left)
        else:
            return stamp
        if not left<q<right:
            raise ArithmeticError("Unresolved switch at machine time resolution")
        return q
    out=np.full((len(t),len(y)),np.nan)
    out[0]=y
    xs,ys=[t[0]],[y.copy()]
    if method in ("heun","rk4"):
        union=np.union1d(t,knots)
        k=1
        for a,b in zip(union,union[1:]):
            n=max(1,math.ceil((b-a)/step-16*np.finfo(float).eps*max(1,(b-a)/step)))
            if len(xs)+n>max_steps+1:
                raise RuntimeError("Exceeded fixed-step budget")
            for x1 in np.linspace(a,b,n+1)[1:]:
                x0=xs[-1]
                h=x1-x0
                if h<=0:
                    raise ArithmeticError("Step size below coordinate resolution")
                k1=f(interior(x0,a,b),y)
                if method=="heun":
                    y=y+h*(k1+f(interior(x1,a,b),y+h*k1))/2
                else:
                    k2=f(interior(x0+h/2,a,b),y+h*k1/2)
                    k3=f(interior(x0+h/2,a,b),y+h*k2/2)
                    k4=f(interior(x1,a,b),y+h*k3)
                    y=y+h*(k1+2*(k2+k3)+k4)/6
                xs.append(x1)
                ys.append(y.copy())
            if k<len(t) and b==t[k]:
                out[k]=y
                k+=1
    else:
        for a,b in zip(knots,knots[1:]):
            def sided(x,u):
                return f(interior(x,a,b),u)
            j=(lambda x,u:jac(interior(x,a,b),u)) if callable(jac) else jac
            sol=solve_ivp(sided,(a,b),y,method=method,jac=j,rtol=rtol,atol=atol,
                          max_step=step,dense_output=True)
            if not sol.success or sol.t[-1]!=b:
                raise ArithmeticError(sol.message)
            if len(xs)+len(sol.t)-2>max_steps:
                raise RuntimeError("Exceeded implicit-step budget")
            js=np.flatnonzero((t>a)&(t<=b))
            if len(js):
                out[js]=sol.sol(t[js]).T
            y=sol.y[:,-1].copy()
            xs.extend(sol.t[1:])
            ys.extend(sol.y[:,1:].T)
    combined=_array(np.vstack((out,ys)),2)
    quantities=None
    if invariants is not None:
        c=_array(invariants,2)
        if c.shape[1]!=len(y):
            raise ValueError("Provide invariant coefficient rows of length n")
        reference=c@initial_copy
        quantities=dict(initial=reference.tolist(),
                        max_abs_drift=np.max(np.abs(combined@c.T-reference),axis=0).tolist())
    err=None
    if exact is not None:
        truth=_array([exact(x) for x in t],2)
        if truth.shape!=out.shape:
            raise ValueError("The exact solution needs one value per component")
        err=np.max(np.abs(out-truth),axis=0).tolist()
    negative={str(k):float(combined[:,k].min()) for k in nonnegative if combined[:,k].min()<0}
    return dict(method=method,time=t.tolist(),state=out.tolist(),internal_time=list(map(float,xs)),steps=len(xs)-1,
                min_step=float(np.min(np.diff(xs))),max_step=float(np.max(np.diff(xs))),rhs_evaluations=calls,
                negative=negative,invariants=quantities,max_abs_error=err,nonnegative_checked=list(map(int,nonnegative)))


def linear_ode(matrix, initial, times, *, forcing=None, method="rk4", max_step=None, invariants=None,
               nonnegative=(), rtol=1e-8, atol=1e-10):
    """Solve y'=Ay+b. Independently compare to a bordered matrix exponential."""
    from scipy.linalg import expm
    y=_array(initial,1)
    t=_times(times)
    a=_array(matrix,2)
    b=np.zeros_like(y) if forcing is None else _array(forcing,1)
    if b.shape!=y.shape or a.shape!=(len(y),len(y)):
        raise ValueError("Expected n-by-n matrix and length n vectors")
    block=np.zeros((len(y)+1,len(y)+1))
    block[:-1,:-1]=a
    block[:-1,-1]=b
    inv=None
    if invariants is not None:
        inv=_array(invariants,2)
        if inv.shape[1]!=len(y) or not np.allclose(inv@block[:-1],0,atol=1e-13,rtol=0):
            raise ValueError("Proposed linear invariant is not constant for all states")
    def oracle(x):
        return (expm((x-t[0])*block)@np.r_[y,1])[:-1]
    report=ode(lambda x,u:a@u+b,y,t,method=method,max_step=max_step,jac=a if method in ("Radau","BDF") else None,
               invariants=inv,nonnegative=nonnegative,exact=oracle,atol=atol,rtol=rtol)
    report["reference_final"]=oracle(t[-1]).tolist()
    report["amplification"]=None
    if method in ("heun","rk4"):
        poles=np.linalg.eigvals(a)
        stable=poles[poles.real<=0]
        if stable.size:
            report["amplification"]=explicit_amplification(stable,np.diff(report["internal_time"]),method)
    return report


def _nested(a,b,axis):
    ratio,extra=divmod(len(b)-1,len(a)-1)
    if extra or ratio<2:
        raise ValueError(f"{axis} refinement does not subdivide each interval")
    expected=bisect_grid(a,ratio)
    if not np.allclose(expected,b,rtol=0,atol=min(np.diff(b).min()/100,64*np.spacing(max(np.max(np.abs(b)),1)))):
        raise ValueError(f"{axis} grid is not nested or the last step has a different refinement ratio")
    return ratio


def _rounded(values,decimals):
    # Decimal text is the input contract. The machine-value rounding boundary
    # is itself indeterminate when the estimated uncertainty reaches a tie.
    return np.array([round(Fraction(str(v)),decimals) for v in values.ravel()],object)


def refinement(levels, *, axis, order, tolerance, decimals, unit, order_slack=.25,
               bounds=(None,None), extra_error=0, delivered=None):
    """Audit three or more actual nested levels, not nominal step sizes.

    Each level has 'grids' (named coordinate arrays including fixed axes),
    'controls' (identical simulation settings), 'ids' (output sampling
    coordinates in a common order), and 'values' (unrounded scalar per id).
    axis may be a string or a list of simultaneously refined spatial axes.
    Richardson extrapolation requires decreasing differences compatible with
    the formal order, consistent direction and physically admissible output.
    The adjacent extrapolation difference is a diagnostic, not a rigorous bound.
    """
    axes=[axis] if isinstance(axis,str) else axis
    if (not isinstance(axes,(tuple,list)) or not axes or not all(isinstance(k,str) and k for k in axes)
            or len(axes)!=len(set(axes)) or not isinstance(unit,str) or not unit.strip()
            or not isinstance(levels,(tuple,list)) or len(levels)<3):
        raise ValueError("Name refined axes, a unit and at least three levels")
    if (not 0<_number(order)<=16 or _number(tolerance)<0 or type(decimals) is not int
            or not 0<=decimals<=14 or _number(extra_error)<0 or not 0<=_number(order_slack)<1):
        raise ValueError("Invalid order, error budget or displayed precision")
    low,high=bounds
    if low is not None:
        _number(low)
    if high is not None:
        _number(high)
    if high is not None and low is not None and high<low:
        raise ValueError("Inverted physical bounds")
    def physical(u):
        return bool(np.isfinite(u).all() and (low is None or u.min()>=low) and (high is None or u.max()<=high))
    main=levels[0]
    ids=main["ids"]
    controls=main["controls"]
    if (not isinstance(ids,list) or not ids or not all(isinstance(k,str) and k.strip() for k in ids)
            or len(set(ids))!=len(ids) or not isinstance(controls,dict) or not controls):
        raise ValueError("Provide named, unique measurement coordinates and the held-fixed controls")
    solutions,ratios,meshes=[],[],[]
    for lv in levels:
        if lv["controls"]!=controls or lv["ids"]!=ids:
            raise ValueError("Compare the same measurements with other controls held fixed")
        v=_array(lv["values"],1)
        if len(v)!=len(ids) or not physical(v):
            raise ValueError("Each level needs one physically admissible raw value per identifier")
        solutions.append(v)
        grids={k:_times(a) for k,a in lv["grids"].items()}
        if not set(axes)<=set(grids):
            raise ValueError("Specify all refined axes")
        if meshes:
            previous=meshes[-1]
            if (grids.keys()!=previous.keys() or any(not np.array_equal(previous[k],grids[k])
                                                    for k in grids.keys()-set(axes))):
                raise ValueError("The non-refined space or time grids differ")
            ratios.extend(_nested(previous[k],grids[k],k) for k in axes)
        meshes.append(grids)
    if len(set(ratios))!=1:
        raise ValueError("Inconsistent refinement ratio")
    ratio=ratios[0]
    den=math.expm1(order*math.log(ratio))
    if den<=64*np.finfo(float).eps:
        raise ValueError("Unresolved refinement")
    diff=np.diff(solutions,axis=0)
    errors=np.abs(diff).max(axis=1)
    if not np.isfinite(errors).all():
        raise ValueError("Differences overflowed")
    floor=64*np.finfo(float).eps*max(float(np.max(np.abs(solutions))),np.finfo(float).tiny)
    observed=[math.log(a/b)/math.log(ratio) if min(a,b)>floor else None for a,b in zip(errors,errors[1:])]
    changes=[int(np.count_nonzero(_rounded(a,decimals)!=_rounded(b,decimals)))
             for a,b in zip(solutions,solutions[1:])]
    risk=[]
    if observed[-1] is None:
        risk.append("order_unresolved")
    elif observed[-1]<=0 or abs(observed[-1]-order)>order_slack*order:
        risk.append("outside_asymptotic_regime")
    # A decreasing global norm must not disguise an oscillatory or worsening component.
    significant=np.maximum(np.abs(diff[-1]),np.abs(diff[-2]))>max(floor,tolerance/8)
    bad=np.flatnonzero(significant & ((np.sign(diff[-1])!=np.sign(diff[-2])) |
                                      (np.abs(diff[-1])>=np.abs(diff[-2]))))
    if bad.size:
        risk.append("local_instability")
    extrapolated=solutions[-1]+diff[-1]/den
    prior=solutions[-2]+diff[-2]/den
    if not physical(extrapolated):
        risk.append("extrapolation_violates_bounds")
    correction=np.abs(diff[-1])/den
    gap=np.abs(extrapolated-prior)
    if not np.isfinite(gap).all():
        raise ValueError("Extrapolation overflowed")
    if np.max(gap)+extra_error>tolerance:
        risk.append("extrapolates_disagree")
    chosen=extrapolated if not risk else solutions[-1]
    # Two independent issues: changes in displayed digits AND distance to
    # rounding boundaries. Model discrepancy is separate from discretization.
    budget=gap+extra_error+floor
    round_low=_rounded(chosen-budget,decimals)
    round_high=_rounded(chosen+budget,decimals)
    uncertain=(round_low!=round_high)
    if risk:
        uncertain[:]=True
    mismatch=[]
    if delivered is not None:
        got=_array(delivered,1)
        if got.shape!=chosen.shape:
            raise ValueError("The delivered result must cover every requested sample")
        mismatch=[ids[k] for k in np.flatnonzero(_rounded(got,decimals)!=_rounded(chosen,decimals))]
    return dict(unit=unit,axis=axes,ratio=ratio,observed=observed,max_pair_differences=errors.tolist(),
                displayed_changes=changes,flags=risk,unstable=[ids[i] for i in bad],
                max_fine_error_estimate=None if risk else float(np.max(correction)),
                max_extrapolation_change=float(np.max(gap)),accepted_extrapolation=not risk,
                recommended=chosen.tolist(),method="raw_finest" if risk else "richardson",
                uncertain_digits=[k for k,v in zip(ids,uncertain) if v],delivered_mismatch=mismatch,
                numerically_supported=not (risk or mismatch or bool(uncertain.any())),
                scope="A numerical diagnostic on named outputs only. Further refine on a flag. "
                      "Verify nonlinear iteration, sampling, units, input and model uncertainty separately.")


def turning_points(rhs, initial, interval, *, max_step, components=None, rtol=1e-9, atol=1e-11,
                   time_atol=1e-6, value_atol=1e-6, max_calls=500000):
    """Two independent searches for component extrema, for smooth IVPs.

    Include both endpoints. Locate derivative sign changes on internal steps
    and re-run with half steps, tighter tolerances and a different integrator.
    Repeated peaks estimate return intervals, not a proof of periodicity.
    Missed even numbers of crossings within a step remain possible.
    """
    from scipy.integrate import solve_ivp
    y0=_array(initial,1)
    t0,tf=map(float,_times(interval))
    h=_number(max_step)
    if (min(map(_number,[h,rtol,atol,time_atol,value_atol]))<=0 or
            type(max_calls) is not int or (tf-t0)/h>max_calls):
        raise ValueError("Specify positive tolerances and a feasible step budget")
    ids=list(range(len(y0))) if components is None else list(components)
    if not ids or len(set(ids))!=len(ids) or any(type(i) is not int or not 0<=i<len(y0) for i in ids):
        raise ValueError("Select distinct state positions")

    def trial(method,ratio):
        calls=0
        def f(t,y):
            nonlocal calls
            calls+=1
            if calls>max_calls:
                raise ArithmeticError("Function budget exhausted during event search")
            dy=_array(rhs(t,y.copy()),1)
            if dy.shape!=y0.shape:
                raise ValueError("One derivative per state required")
            return dy
        events=[lambda t,y,i=i:f(t,y)[i] for i in ids]
        sol=solve_ivp(f,(t0,tf),y0,method=method,max_step=h/ratio,
                      atol=atol/ratio**2,rtol=rtol/ratio**2,events=events,dense_output=True)
        if not sol.success or sol.t[-1]!=tf:
            raise ArithmeticError(sol.message)
        result={}
        for i,ts in zip(ids,sol.t_events):
            interior=[float(v) for v in ts if t0<v<tf]
            points=[t0,*interior,tf]
            values=sol.sol(points)[i]
            changes=[]
            for j,t in enumerate(interior,1):
                a=(points[j-1]+t)/2
                b=(points[j+1]+t)/2
                dl=f(a,sol.sol(a))[i]
                dr=f(b,sol.sol(b))[i]
                if dl*dr<0:
                    changes.append(dict(kind="maximum" if dl>0 else "minimum",time=t,value=float(values[j])))
            record={}
            for kind,arg in (("minimum",np.argmin),("maximum",np.argmax)):
                j=int(arg(values))
                record[kind]=dict(time=points[j],value=float(values[j]),endpoint=j in (0,len(points)-1))
                visits=[z["time"] for z in changes if z["kind"]==kind]
                record[kind]["return_intervals"]=np.diff(visits).tolist()
            record.update(turns=changes,ambiguous=len(interior)-len(changes),
                          initial=float(values[0]),final=float(values[-1]))
            result[str(i)]=record
        return dict(method=method,calls=calls,steps=len(sol.t)-1,components=result)

    coarse=trial("DOP853",1)
    fine=trial("Radau",2)
    errors={}
    for i,first in coarse["components"].items():
        second=fine["components"][i]
        a,b=first["turns"],second["turns"]
        same=[z["kind"] for z in a]==[z["kind"] for z in b]
        dt=max((abs(g["time"]-w["time"]) for g,w in zip(a,b)),default=0) if same else None
        diff=max(abs(first[key]["value"]-second[key]["value"]) for key in ("minimum","maximum"))
        dy=max([diff,abs(first["final"]-second["final"])]+
               [abs(g["value"]-w["value"]) for g,w in zip(a,b)]) if same else None
        errors[i]=dict(sequence_match=same,worst_time=dt,worst_value=dy,
                       resolved=bool(same and dt<=time_atol and dy<=value_atol
                                     and first["ambiguous"]==second["ambiguous"]==0))
    return dict(agreement=errors,resolved=all(q["resolved"] for q in errors.values()),
                trials=[coarse,fine],scope="Numerical event check, no guarantee of exhaustive roots or periodicity")


def boundary_trials(rhs, bc, grid, guesses, *, tolerance=1e-6, max_nodes=5000, report_grid=None):
    """Collocation trials for two-point BVPs, optionally with unknown parameters.

    Trusted local functions rhs(x,y[,p]) and bc(ya,yb[,p]). guesses is a list
    of dicts with state shaped (variables, grid points) and optional parameters.
    Check boundary residuals and re-evaluate the differential residual away
    from knots and midpoints. Distinct solutions need a domain argument.
    """
    import warnings
    from scipy.integrate import solve_bvp
    x=_times(grid)
    q=x if report_grid is None else _times(report_grid)
    tol=_number(tolerance)
    if (not guesses or type(max_nodes) is not int or max_nodes<len(x) or tol<=0
            or q[0]<x[0] or q[-1]>x[-1]):
        raise ValueError("Review tolerance, trial guesses and evaluation support")
    first=None
    trials=[]
    for j,guess in enumerate(guesses):
        y=_array(guess["state"],2)
        p=_array(guess["parameters"],1) if "parameters" in guess else None
        shape=(len(y),0 if p is None else len(p))
        if y.shape[1]!=len(x) or first is not None and first!=shape:
            raise ValueError("Consistent state, parameter and grid dimensions required")
        first=shape
        row=dict(index=j,success=False)
        trials.append(row)
        with warnings.catch_warnings(record=True) as notices:
            warnings.simplefilter("always")
            try:
                # The solver controls an RMS defect. Leave a margin for the
                # separate pointwise test, without weakening that acceptance test.
                sol=solve_bvp(rhs,bc,x,y,p=p,tol=tol/4,bc_tol=tol,max_nodes=max_nodes)
                row.update(nodes=len(sol.x),iterations=int(sol.niter),status=int(sol.status),message=sol.message)
                if not sol.success:
                    continue
                args=[] if p is None else [sol.p]
                test=(sol.x[:-1,None]+np.diff(sol.x)[:,None]*np.array([.13,.37,.63,.87])).ravel()
                dy=_array(rhs(test,sol.sol(test),*args),2)
                defect=np.abs(sol.sol(test,1)-dy)/(1+np.abs(dy))
                resid=_array(bc(sol.y[:,0],sol.y[:,-1],*args),1)
                if dy.shape!=(len(y),len(test)) or len(resid)!=sum(shape):
                    raise ValueError("Residual shape mismatch")
                val=_array(sol.sol(q),2)
                row.update(success=True,parameters=None if not args else _array(sol.p,1).tolist(),
                           state=val.tolist(),boundary_error=float(max(abs(resid))),
                           max_scaled_defect=float(defect.max()),max_rms_residual=float(max(sol.rms_residuals)))
                row["residuals_pass"]=bool(row["max_scaled_defect"]<=tol and row["boundary_error"]<=tol)
            except (ArithmeticError,ValueError,RuntimeError,np.linalg.LinAlgError) as exc:
                row["error"]=str(exc)
            finally:
                row["warnings"]=[str(z.message) for z in notices]
    return dict(grid=q.tolist(),tolerance=tol,trials=trials,
                converged=sum(r["success"] for r in trials),
                checked=sum(r.get("residuals_pass",False) for r in trials))

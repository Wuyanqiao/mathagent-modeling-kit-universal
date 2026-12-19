"""Audit interpolation as a modeling decision, with no implicit extrapolation."""
from __future__ import annotations

import math


def _number(v):
    if type(v) not in (int,float) or not math.isfinite(v) or abs(v)>1e120:
        raise ValueError("Use finite, reasonably scaled data")
    return float(v)


def _label(v):
    if not isinstance(v,str) or not v.strip():
        raise ValueError("Specify units and the regime")
    return v


def _series(x,y):
    import numpy as np
    x=np.asarray([_number(v) for v in x])
    y=np.asarray([_number(v) for v in y])
    if len(x)<2 or len(x)!=len(y) or not (np.diff(x)>0).all():
        raise ValueError("Use complete ordered observations without duplicate abscissae")
    return x,y


def _curve(x,y,method):
    import numpy as np
    from scipy.interpolate import CubicSpline, PchipInterpolator, PPoly
    if method=="linear":
        return PPoly(np.array([np.diff(y)/np.diff(x),y[:-1]]),x,extrapolate=False)
    if method=="pchip":
        return PchipInterpolator(x,y,extrapolate=False)
    if method=="four-point":
        # Interpolate the nearest four observations at either endpoint.
        # Local centering and scaling avoid powers of absolute dates.
        if len(x)<4:
            raise ValueError("Four-point slopes require four distinct sites")
        def slope(s):
            dx=x[s]-x[s][0]
            length=dx[-1]
            left=np.vander(dx/length,4,increasing=True)
            return float(np.linalg.solve(left,y[s]-y[s][0])[1]/length)
        bc=((1,slope(slice(0,4))),(1,slope(slice(None,-5,-1))))
        return CubicSpline(x,y,bc_type=bc,extrapolate=False)
    if method in ("natural","not-a-knot"):
        return CubicSpline(x,y,bc_type=method,extrapolate=False)
    raise ValueError("Use linear, pchip, natural, not-a-knot or four-point")


def _limits(f,y,left,right):
    import numpy as np
    # Candidate extrema are at the interval endpoints, the internal knots,
    # and real stationary points of the polynomial pieces.
    r=f.derivative().roots(extrapolate=False)
    z=np.unique(np.r_[left,right,f.x,r])
    z=z[(z>=left)&(z<=right)]
    val=f(z)
    ix=np.searchsorted(f.x,z)
    knot=f.x[ix]==z
    val[knot]=y[ix[knot]]
    if not np.isfinite(val).all():
        raise ArithmeticError("Non-finite critical value")
    def point(i):
        return dict(x=float(z[i]),value=float(val[i]))
    return point(np.argmin(val)),point(np.argmax(val)),z,val


def compare(x,y,*,x_unit,y_unit,regime,max_gap,interval=None,queries=(),limits=None,
            methods=("linear","pchip","natural","not-a-knot"),crosscheck=True):
    """Single, complete regime. Require a justified maximum observation gap.
    Split on missing records, interventions or invalid samples before use.
    Compare extrema on polynomial pieces with extrema on requested samples.
    Interior leave-one-out tests omit points that would cross max_gap.
    """
    import numpy as np
    x,y=_series(x,y)
    allowed_gap=_number(max_gap)
    safe_gap=allowed_gap*(1+8*np.finfo(float).eps)
    if (not methods or len(set(methods))!=len(methods) or type(crosscheck) is not bool or
            safe_gap<np.diff(x).max()):
        raise ValueError("Invalid methods or an unsupported gap. Split the series or justify its support")
    if crosscheck and "four-point" in methods and len(x)<5:
        raise ValueError("Use at least five observations for four-point leave-one-out or crosscheck=false")
    if crosscheck and len(x)>700:
        raise ValueError("Use crosscheck=false for longer series, validate in blocked subsets")
    left,right=map(_number,interval if interval is not None else [float(x[0]),float(x[-1])])
    if not x[0]<=left<right<=x[-1]:
        raise ValueError("Do not extrapolate an integral")
    bounds=[None,None] if limits is None else list(limits)
    low,high=[None if v is None else _number(v) for v in bounds]
    if low is not None and high is not None and low>high:
        raise ValueError("Reversed physical bounds")
    if low is None and high is None and limits is not None:
        raise ValueError("Specify a lower or upper bound")
    want=[_number(v) for v in queries]
    omitted=[]
    eligible=[]
    if crosscheck:
        for i in range(1,len(x)-1):
            (eligible if x[i+1]-x[i-1]<=safe_gap else omitted).append(i)
    out={}
    for name in methods:
        f=_curve(x,y,name)
        minimum,maximum,z,v=_limits(f,y,left,right)
        observed=dict(zip(x.tolist(),y.tolist()))
        samples=[observed[q] if q in observed and left<=q<=right else
                 float(f(q)) if left<=q<=right else None for q in want]
        visible=[w for w in samples if w is not None]
        violations=[]
        if low is not None and minimum["value"]<low:
            violations.append(dict(bound="lower",excess=low-minimum["value"],**minimum))
        if high is not None and maximum["value"]>high:
            violations.append(dict(bound="upper",excess=maximum["value"]-high,**maximum))
        # Deviation beyond the range of the two knots of each piece. Use
        # original y at knots, with a roundoff guard independent of units.
        idx=np.clip(np.searchsorted(x,z,side="right")-1,0,len(x)-2)
        off=np.maximum(np.minimum(y[idx],y[idx+1])-v,v-np.maximum(y[idx],y[idx+1]))
        worst=int(np.argmax(off))
        tol=64*np.finfo(float).eps*max(np.finfo(float).tiny,np.abs(y).max())
        errors=[]
        for i in eligible:
            mask=np.arange(len(x))!=i
            g=_curve(x[mask],y[mask],name)
            errors.append(float(g(x[i])-y[i]))
        diff=f.derivative()
        out[name]=dict(minimum=minimum,maximum=maximum,integral=float(f.integrate(left,right)),
                       left_derivative=float(diff(left)),right_derivative=float(diff(np.nextafter(right,left))),
                       samples=samples,sampled_minimum=min(visible,default=None),sampled_maximum=max(visible,default=None),
                       violations=violations,largest_overshoot=None if off[worst]<=tol else
                       dict(x=float(z[worst]),excess=float(off[worst]),segment=int(idx[worst])),
                       internal_error=errors if crosscheck else None,
                       internal_mae=float(np.abs(errors).mean()) if errors else None)
    areas=[v["integral"] for v in out.values()]
    return dict(methods=out,regime=_label(regime),interval=[left,right],
                x_unit=_label(x_unit),y_unit=_label(y_unit),queries=want,
                max_gap=max_gap,interior_tested=eligible,interior_unsupported=omitted,
                integral_range=[min(areas),max(areas)],any_violation=any(v["violations"] for v in out.values()),
                scope="Conditional on complete observations in one regime. Method spread is not a confidence interval.")


def scattered(points,values,queries,*,coordinate_unit,value_unit,max_edge,region):
    """Linear barycentric estimates on a declared contiguous planar region.

    Use projected Euclidean coordinates in the same horizontal unit. The
    caller supplies a justified maximum triangle edge. No nearest-neighbor
    extrapolation. Never pool disconnected regions. Exclude holes, barriers
    and coastlines with a separate physical mask before interpretation.
    """
    import numpy as np
    from scipy.spatial import Delaunay,QhullError
    if not 3<=len(points)<=100000 or len(values)!=len(points) or _number(max_edge)<=0:
        raise ValueError("Specify at least three locations and a positive edge limit")
    def pt(p):
        x,y=map(_number,p)
        return (x,y)
    exact={pt(p):i for i,p in enumerate(points)}
    if len(exact)!=len(points):
        raise ValueError("Resolve repeated sites and conflicting observations first")
    v=np.asarray([_number(t) for t in values])
    locations=np.array(list(exact))
    try:
        tri=Delaunay(locations)
    except QhullError as exc:
        raise ValueError("Degenerate locations. Reconsider the physical dimension") from exc
    if len(set(tri.simplices.flat))!=len(points):
        raise ValueError("Some sites lost during triangulation. Check precision and coordinates")
    result=[]
    for q in queries:
        p=pt(q)
        row=dict(point=list(p),value=None,support=[],status="outside_hull")
        result.append(row)
        if p in exact:
            i=exact[p]
            row.update(status="observed",value=float(v[i]),support=[i])
            continue
        t=tri.find_simplex(np.asarray(p),tol=0.0).item()
        if t<0:
            continue
        ids=tri.simplices[t]
        z=tri.transform[t,:2]@(np.asarray(p)-tri.transform[t,2])
        w=np.array([*z,1-z.sum()])
        if not np.isfinite(w).all() or min(w)<0:
            row.update(status="numerically_ambiguous")
            continue
        # On a shared edge, only the endpoints with positive mass matter.
        active=w>0
        ids=ids[active]
        loc=locations[ids]
        edge=float(np.linalg.norm(loc[:,None,:]-loc[None,:,:],axis=-1).max())
        row.update(support=ids.tolist(),longest_edge=edge,weights=w[active].tolist())
        if edge>max_edge:
            row.update(status="unsupported_gap")
        else:
            row.update(status="interpolated",value=float(w[active]@v[ids]))
    tags=["observed","interpolated","unsupported_gap","outside_hull","numerically_ambiguous"]
    return dict(region=_label(region),coordinate_unit=_label(coordinate_unit),value_unit=_label(value_unit),
                points=result,counts={tag:sum(r["status"]==tag for r in result) for tag in tags})

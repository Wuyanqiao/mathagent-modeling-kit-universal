"""Small linear margin experiments. Decimal inputs, explicit slack penalties.

This diagnostic solver reports a *training* objective bracket. For prediction
use independent units and fully nested preprocessing and calibration.
"""
from fractions import Fraction as Q


def _r(v):
    if type(v) not in (int, float, str) or len(str(v)) > 32:
        raise ValueError("Supply a finite decimal number or a short rational")
    import re
    s = str(v)
    if not re.fullmatch(r"-?\d+(?:/\d+|(?:\.\d+)?(?:[eE][+-]?\d{1,2})?)?", s):
        raise ValueError("Invalid scalar")
    try:
        r = Q(s)
    except ZeroDivisionError as exc:
        raise ValueError("Zero denominator") from exc
    if abs(r)>10**6 or r.denominator>10**20:
        raise ValueError("Rescale the training columns or shorten the input decimals")
    return r


def _intercept(labels, knots, linear, squared):
    # Breakpoints + the root of the affine derivative on each open piece.
    # Include both endpoints of any flat minimum, even without free support vectors.
    pairs = sorted(zip(knots,labels))
    candidates = sorted(set(knots))
    if squared:
        for a, b in zip(candidates, candidates[1:]):
            active = [((a+b)/2 < d if t>0 else (a+b)/2 > d) for d,t in pairs]
            if any(active):
                root = sum(d+t*linear/(2*squared) for (d,t),keep in zip(pairs,active)
                           if keep)/sum(active)
                if a < root < b:
                    candidates.append(root)

    def loss(b):
        return sum(linear*s+squared*s*s for d,t in pairs for s in [max(0,t*(d-b))])
    prices = list(map(loss,candidates))
    best = min(prices)
    options = [b for b,c in zip(candidates,prices) if c==best]
    return min(options), max(options)


def _balanced(values, labels, cap):
    a = [max(Q(0),Q(str(round(float(z),12)))) for z in values]
    if cap is not None:
        a = [min(cap,v) for v in a]
    extra = sum(t*v for t,v in zip(labels,a))
    for i in sorted(range(len(a)),key=lambda i:-a[i]):
        if labels[i]*extra>0:
            d = min(abs(extra),a[i])
            a[i] -= d
            extra -= d*labels[i]
    if extra:
        raise ArithmeticError("Dual balance failed")
    return a


def bracket(x, y, *, linear, squared):
    """Bound min ||w||² + sum(linear*s + squared*s²), s=max(0,1−y*(wx+b)).

    No statistical assumptions or scaling here. Inputs are exact decimals or
    fractions. Small problems only. Approximate dual ascent proposes a point.
    A separate rational reconstruction gives an objective interval even on
    failed convergence. Verify the bracket with proofs.check(certificate).
    """
    import numpy as np
    from scipy.optimize import minimize

    if (not isinstance(y,(list,tuple)) or not 2<=len(y)<=96 or len(x)!=len(y)
            or any(type(t) is not int for t in y) or set(y)!={1,-1}
            or not all(isinstance(r,(list,tuple)) and 1<=len(r)==len(x[0])<=24 for r in x)):
        raise ValueError("Use 2–96 rows, 1–24 columns and both signed integer classes")
    u,v = _r(linear), _r(squared)
    if min(u,v)<0 or u+v<=0:
        raise ValueError("Nonnegative penalties with a positive sum required")
    X = [[_r(z) for z in row] for row in x]
    t = np.asarray(y,dtype=float)
    z = t[:,None]*np.asarray(X,dtype=float)

    def dual(a):
        b = z.T@a
        obj = b@b/4-a.sum()
        grad = z@b/2-1
        if v:
            d = np.maximum(a-float(u),0.)
            obj += d@d/(4*float(v))
            grad += d/(2*float(v))
        return obj,grad

    attempt = minimize(dual,np.zeros_like(t),method="SLSQP",jac=True,
                       constraints=[dict(type="eq",fun=lambda a:t@a,jac=lambda a:t)],
                       bounds=[(0,None if v else float(u))]*len(t),
                       options=dict(maxiter=500,ftol=1e-13))
    if not np.isfinite(attempt.x).all():
        raise ValueError("No finite proposal. Rescale the problem")
    alpha = _balanced(attempt.x,y,None if v else u)
    w = [sum(a*s*d for a,s,d in zip(alpha,y,col))/2 for col in zip(*X)]
    knots = [s-sum(d*f for d,f in zip(row,w)) for s,row in zip(y,X)]
    lo,hi = _intercept(y,knots,u,v)
    intercept = (lo+hi)/2
    slack = [max(Q(0),s*(d-intercept)) for s,d in zip(y,knots)]
    norm = sum(d*d for d in w)
    upper = norm+sum(h*(u+v*h) for h in slack)
    lower = sum(alpha)-norm
    if v:
        lower -= sum(max(a-u,0)**2 for a in alpha)/(4*v)
    if upper < lower:
        raise ArithmeticError("Weak duality violated")
    cert = dict(kind="proof_certificate",method="margin_bound",x=[list(map(str,r)) for r in X],
                y=list(y),linear=str(u),squared=str(v),weights=list(map(str,w)),bias=str(intercept),
                alpha=list(map(str,alpha)),lower=str(lower),upper=str(upper))
    # The Markdown/JSON proof interface limits an input integer to 64 decimal digits.
    if any(len(piece.lstrip("-"))>64 for q in [*w,intercept,*alpha,lower,upper]
           for piece in str(q).split("/")):
        cert = None
    return dict(weights=list(map(float,w)),bias=float(intercept),bias_interval=[float(lo),float(hi)],
                alpha=list(map(float,alpha)),slack=list(map(float,slack)),
                lower=str(lower),upper=str(upper),gap=str(upper-lower),gap_float=float(upper-lower),
                training_correct=sum(h<1 for h in slack),ties=slack.count(1),
                at_linear_cap=None if v else alpha.count(u),certificate=cert,
                numerical_search=dict(success=bool(attempt.success),message=str(attempt.message),
                                      iterations=int(attempt.nit)),
                scope="Training loss only. The bias interval is conditional on the displayed weights. "
                      "Report the achieved gap even when the solver says success. Oversized fractions "
                      "require a separate exact check.")

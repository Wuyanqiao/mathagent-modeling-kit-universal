"""Discrete evolution. Distinguish the state update from its derivative."""
from __future__ import annotations

import math
import numpy as np


def _as_real(data, shape, label):
    a=np.asarray(data)
    if (a.shape!=shape or a.dtype.kind not in 'fiu' or not np.isfinite(a).all()):
        raise ValueError(f"Use finite real {label} with shape {shape}")
    return a.astype(float)


def _spectrum(matrix, horizon, margin):
    eigen=np.linalg.eigvals(matrix)
    modulus=float(abs(eigen).max())
    status=("inside" if modulus<1-margin else "outside" if modulus>1+margin else "boundary_unresolved")
    mat=np.eye(len(matrix))
    growth,at=1.,0
    for step in range(1,horizon+1):
        mat=mat@matrix
        amp=float(np.linalg.norm(mat,ord=2))
        if not math.isfinite(amp):
            raise ArithmeticError("Power norm overflow, reduce transient horizon")
        if amp>growth:
            at,growth=step,amp
    return dict(radius=modulus,roots=[[float(v.real),float(v.imag)] for v in eigen],
                linearized_test=status,maximum_two_norm=growth,at=at,horizon=horizon)


def _parameters(d,horizon,margin):
    if (not 1<=d<=100 or type(horizon) is not int or not 0<=horizon<=10000 or
            type(margin) not in (float,int) or not 0<margin<1):
        raise ValueError("Check state dimension, integer horizon and test margin")


def affine(matrix, initial, *, bias=None, steps, margin=1e-8):
    """x_{j+1}=A x_j+b. Numerical trajectory, modes and fixed point consistency.

    Strict spectral contraction implies asymptotic decay of perturbations.
    Unit roots may describe neutral modes, periodicity or secular growth.
    An affinely constrained trajectory can have fewer modes than the full map.
    """
    d=len(matrix)
    _parameters(d,steps,margin)
    a=_as_real(matrix,(d,d),"transition")
    z=_as_real(initial,(d,),"state")
    b=_as_real(bias,(d,),"bias") if bias is not None else np.zeros(d)
    lhs=np.eye(d)-a
    point,_,rank,sv=np.linalg.lstsq(lhs,b,rcond=None)
    residual=float(np.linalg.norm(lhs@point-b))
    scale=float(np.linalg.norm(lhs)*np.linalg.norm(point)+np.linalg.norm(b))
    structure="unique" if rank==d else "family" if residual<=margin*scale else "inconsistent"
    trajectory=[z.tolist()]
    with np.errstate(invalid="raise",over="raise"):
        for _ in range(steps):
            z=a@z+b
            trajectory.append(z.tolist())
        transition=_spectrum(a,steps,margin)
    return dict(values=trajectory,transition=transition,rank=int(rank),fixed_point_type=structure,
                fixed_point=point.tolist() if structure=="unique" else None,
                fixed_point_residual=residual,singular_values=sv.tolist(),
                scope="Floating point trajectory and full-space spectrum. Check invariants and unit modes separately.")


def saturating_feedback(matrix, injection, weights, capacity, *, horizon=16, margin=1e-8):
    r"""Find all nonnegative fixed points of A x + b (w'x)/(1 + w'x/K).

    A >= 0 must be transient. For u=(I-A)^(-1)b, any nonzero fixed point
    must equal u s/(1+s/K) with s=w'x>0. Thus 1+s/K=w'u. Include zero
    explicitly. The matrix A+b w'/(1+s/K) that propagates x is NOT the
    derivative. Check the latter against independent complex-step columns.
    The linearized test is local. No global or optimality claim is made.
    """
    n=len(matrix)
    _parameters(n,horizon,margin)
    a=_as_real(matrix,(n,n),"state transfer")
    b=_as_real(injection,(n,),"injection")
    w=_as_real(weights,(n,),"weight")
    if (min(a.min(),b.min(),w.min())<0 or type(capacity) not in (float,int) or
            not math.isfinite(capacity) or capacity<=0):
        raise ValueError("Need a nonnegative map and positive finite capacity")
    lhs=np.eye(n)-a
    try:
        witness=np.linalg.solve(lhs,np.ones(n))
        u=np.linalg.solve(lhs,b)
    except np.linalg.LinAlgError as e:
        raise ValueError("Transient linear part required") from e
    if not np.all(witness>0) or not np.all(a@witness<witness) or np.any(u<0):
        raise ValueError("Cannot validate transience by positive scaling")
    gain=float(w@u)
    if not math.isfinite(gain):
        raise ArithmeticError("Scale the input/output units")
    def update(x):
        v=w@x
        return a@x+b*(v/(1+v/capacity))
    def audit(name,x):
        q=1+float(w@x)/capacity
        jac=a+np.outer(b,w)/q**2
        frozen=a+np.outer(b,w)/q
        h=1e-20
        independent=np.column_stack([np.imag(update(x+1j*h*e))/h for e in np.eye(n)])
        defect=float(np.linalg.norm(update(x)-x,np.inf)/max(np.linalg.norm(x,np.inf),np.finfo(float).tiny))
        err=float(np.linalg.norm(jac-independent,np.inf)/max(1,np.linalg.norm(jac,np.inf)))
        if not max(err,defect)<=margin or not np.isfinite([defect,err]).all():
            raise ArithmeticError("State or derivative consistency failed, rescale or use higher precision")
        return dict(branch=name,state=x.tolist(),relative_residual=defect,jacobian=jac.tolist(),
                    complex_step_defect=err,propagator_radius=float(abs(np.linalg.eigvals(frozen)).max()),
                    perturbation=_spectrum(jac,horizon,margin))
    rows=[audit("zero",np.zeros(n))]
    if gain>1+margin:
        state=capacity*((gain-1)/gain)*u
        if not np.isfinite(state).all() or not np.any(state>0):
            raise ArithmeticError("State outside representable range")
        rows.append(audit("nonzero",state))
    return dict(gain=gain,near_threshold=abs(gain-1)<=margin,
                positive_scaling_bound=float(max((a@witness)/witness)),states=rows,
                scope="Nonnegative saturation map. Nonzero branch withheld near threshold. "
                      "Numerical Jacobian spectrum is a local diagnostic, not a global theorem.")

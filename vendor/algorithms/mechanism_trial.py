"""Restricted, reproducible trials of a nested change in a response or loss.

The parent model need not be linear. The new component is a declared function
of observed inputs with fixed or least-squares coefficients. Neither module
paths nor Python expressions are read from a design file. Counterfactual
outputs for other solvers can instead be *recorded* and checked separately.
"""
from __future__ import annotations

import math
import random


def _vector(values, n):
    import numpy as np
    if (not isinstance(values,(tuple,list)) or len(values)!=n
            or any(type(x) not in (int,float) or not math.isfinite(x) for x in values)):
        raise ValueError("Expected a finite numeric vector in case order")
    return np.asarray(values,dtype=float)


def _finite(x, name):
    if type(x) not in (int,float) or not math.isfinite(x):
        raise ValueError(f"Expected finite {name}")
    return float(x)


def features(terms):
    """Exact list of inputs with stable order, without invoking any formula."""
    if not isinstance(terms,list) or not 1<=len(terms)<=16:
        raise ValueError("Declare 1 to 16 explicit terms")
    needed=[]
    for t in terms:
        op=t["kind"]
        args={"linear":(), "product":("other",), "hinge":("threshold",),
              "saturating":("half",), "sin":("period",), "cos":("period",),
              "difference":("other",),"hinge_product":("threshold","other")}.get(op)
        if args is None or set(t)!={"kind","feature",*args}:
            raise ValueError("Check operation and exact term arguments")
        for name in ("feature","other"):
            if name in t:
                col=t[name]
                if not isinstance(col,str) or not col or col.strip()!=col:
                    raise ValueError("Use exact column names")
                if col not in needed:
                    needed.append(col)
    return needed


def _matrix(terms, x, n):
    import numpy as np
    fields={k:_vector(x[k],n) for k in features(terms)}
    result=[]
    for t in terms:
        op=t["kind"]
        v=fields[t["feature"]]
        if op in ("product","difference"):
            w=fields[t["other"]]
            v=v*w if op=="product" else v-w
        elif op in ("hinge","hinge_product"):
            v=np.maximum(v-_finite(t["threshold"],"threshold"),0)
            if op=="hinge_product":
                v=v*fields[t["other"]]
        elif op=="saturating":
            k=_finite(t["half"],"half saturation")
            if k<=0 or np.any(v<0):
                raise ValueError("Only nonnegative inputs and positive half saturation are supported")
            v=v/(v+k)
        elif op in ("sin","cos"):
            period=_finite(t["period"],"period")
            if period<=0:
                raise ValueError("Positive period in input units required")
            v=(np.sin if op=="sin" else np.cos)(2*np.pi*v/period)
        result.append(v)
    X=np.column_stack(result)
    if not np.isfinite(X).all():
        raise ValueError("Scale component inputs before fitting")
    return X


def _design(terms,link,x,y0):
    if link not in ("additive","relative"):
        raise ValueError("Use additive or relative nested response")
    m=_matrix(terms,x,len(y0))
    return m if link=="additive" else m*y0[:,None]


def calibrate(terms, link, signals, base, actual, *, fixed=None):
    """Fit to development errors, conditional on the frozen parent prediction.

    Only the rank of the added component conditional on a fixed parent is
    measured here. Joint structural identification requires another check.
    """
    import numpy as np
    n=len(base)
    y,y0=_vector(actual,n),_vector(base,n)
    m=_design(terms,link,signals,y0)
    if not len(m):
        raise ValueError("Need development observations")
    scale=np.linalg.norm(m,axis=0)
    if not np.isfinite(scale).all():
        raise ValueError("Rescale component columns")
    safe=np.where(scale>0,scale,1.)
    if fixed is None and n<=len(terms):
        raise ValueError("No residual degrees of freedom")
    coef,_,rank,s=np.linalg.lstsq(m/safe,y-y0,rcond=None)
    condition=float(s[0]/s[-1]) if rank==len(terms) and s[-1]>0 else None
    if fixed is None:
        if condition is None or condition>1e8:
            raise ValueError("Ambiguous new coefficients. Combine terms or obtain independent excitation")
        coef=coef/safe
    else:
        coef=_vector(fixed,len(terms))
    result=y0+m@coef
    if not np.isfinite(result).all():
        raise ValueError("Fitted responses overflowed")
    return dict(terms=terms,link=link,coefficients=coef.tolist(),fitted=fixed is None,
                effective_rank=int(rank),column_condition=condition,
                calibration_count=n,predictions=result.tolist(),
                scope="Conditional on the recorded parent and on the given basis. No joint identification claim.")


def predict(plan, signals, base, *, strength=1.):
    """Recompute a frozen component at its declared strength, without labels."""
    import numpy as np
    y=_vector(base,len(base))
    m=_design(plan["terms"],plan["link"],signals,y)
    z=y+_finite(strength,"strength")*(m@_vector(plan["coefficients"],m.shape[1]))
    if not np.isfinite(z).all():
        raise ValueError("Invalid component prediction")
    return z.tolist()


def signal_id(test_ids,signals):
    """Commit to the exact ordered measurement vectors without reading outcomes."""
    import hashlib
    import json
    if not isinstance(test_ids,list) or not test_ids or len(set(map(str,test_ids)))!=len(test_ids):
        raise ValueError("Supply a unique ordered set of test identifiers")
    if not isinstance(signals,dict) or not signals:
        raise ValueError("Supply the declared signal columns")
    for k,x in signals.items():
        if not isinstance(k,str) or not k.strip():
            raise ValueError("Signal columns have nonempty names")
        _vector(x,len(test_ids))
    data=json.dumps(dict(test_ids=test_ids,signals=signals),sort_keys=True,allow_nan=False,
                    ensure_ascii=False,separators=(",",":"))
    return hashlib.sha256(data.encode("utf8")).hexdigest()


def assignments(blocks, seed, count):
    """Preserve the full tuple of added features within each exchangeability block.

    Include each distinct non-identity index assignment at most once. Ties in
    the data are handled by the downstream comparison. Replicates are a
    stress test, not independent observations or calibrated significance.
    """
    import itertools
    if (type(seed) is not int or type(count) is not int or not 1<=count<=499 or not blocks
            or not all(isinstance(b,str) and b.strip() for b in blocks)):
        raise ValueError("Pass block labels, an integer seed and 1 to 499 permutations")
    order=tuple(range(len(blocks)))
    groups={}
    for i,label in enumerate(blocks):
        groups.setdefault(label,[]).append(i)
    cells=[v for v in groups.values() if len(v)>1]
    if not cells:
        return
    total=1
    for group in cells:
        if len(group)>7:
            total=4097
            break
        total*=math.factorial(len(group))
        if total>4096:
            break
    if total<=4096 and total-1<=count:
        for maps in itertools.product(*(itertools.permutations(c) for c in cells)):
            idx=list(order)
            for block,perm in zip(cells,maps):
                for j,k in zip(block,perm):
                    idx[j]=k
            if tuple(idx)!=order:
                yield idx
        return
    rng=random.Random(seed)
    seen={order}
    for _ in range(30*count):
        idx=list(order)
        for block in cells:
            for j,k in zip(block,rng.sample(block,len(block))):
                idx[j]=k
        perm=tuple(idx)
        if perm in seen:
            continue
        seen.add(perm)
        yield idx
        if len(seen)-1==count:
            return


def mask_inputs(signals, moved, permutation):
    """Move the declared new information only, preserving all base covariates."""
    return {k:[values[i] for i in permutation] if k in moved else values for k,values in signals.items()}


def replay(plan, signals, base, *, blocks, moved, seed, count):
    """Run an independent coefficient path and blocked information controls."""
    if (len(blocks)!=len(base) or not isinstance(moved,list) or not moved or len(set(moved))!=len(moved)
            or set(moved)-set(features(plan["terms"]))):
        raise ValueError("Specify which mechanism inputs should move jointly")
    if len(base)*count>2000000:
        raise ValueError("Use a smaller prespecified permutation budget")
    path=[dict(strength=s,outputs=predict(plan,signals,base,strength=s)) for s in (1.,.5,.25,0.)]
    shuffled=[]
    for order in assignments(blocks,seed,count):
        new=mask_inputs(signals,moved,order)
        if any(new[k]!=signals[k] for k in moved):
            shuffled.append(dict(order=order,outputs=predict(plan,new,base)))
    return dict(path=path,shuffles=shuffled)

"""Audits for controlled changes, field support and first-passage reporting."""
from __future__ import annotations

from fractions import Fraction
import math


def _text(s):
    if not isinstance(s,str) or not s.strip() or s.strip()!=s:
        raise ValueError("Use non-empty identifiers and descriptions")
    return s


def _number(v):
    if type(v) not in (float,int) or not math.isfinite(v):
        raise ValueError("Use unrounded, finite numbers without unit suffixes")
    return v


def _q(v):
    return Fraction(str(_number(v)))


def contrast(reference, alternative, *, changed, frozen, scope, denominator="reference",
             statistic="relative_decrease", isolate=None):
    """Reconstruct a signed contrast from raw operands and an exhaustive factor partition.

    Both measurements require value, metric, unit, population, period, start, endpoint,
    and factors. Specify identical metadata even for non-temporal responses, e.g.
    start='allocation approved', endpoint='sum of paid cost'. Separate the *factor*
    being studied from changes to what is measured. Relative changes require a
    positive reference. Only one declared change may be called isolated.
    """
    keys = ("metric","unit","population","period","start","endpoint")
    for a in (reference,alternative):
        for k in keys:
            _text(a[k])
        if set(a) != {*keys,"factors","value"} or not isinstance(a["factors"],dict):
            raise ValueError("Each scenario needs factor values, a raw number and all comparison metadata")
        for k,v in a["factors"].items():
            _text(k)
            _text(v) if isinstance(v,str) else _number(v)
    conflicts = [k for k in keys if reference[k] != alternative[k]]
    if conflicts:
        raise ValueError(f"Definitions differ {conflicts}. Re-evaluate under common definitions")
    a,b = reference["factors"],alternative["factors"]
    for g in (frozen,changed):
        if not isinstance(g,(list,tuple)) or len(set(map(_text,g)))!=len(g):
            raise ValueError("List each factor exactly once")
    if set(a)!=set(b) or not a or not changed or set(changed).intersection(frozen) or set(changed)|set(frozen)!=set(a):
        raise ValueError("Both runs must declare the same factors and account for every change")
    if set(changed)!={k for k in a if a[k]!=b[k]}:
        raise ValueError("The factual changes differ from those claimed")
    if isolate is not None and (set(changed)!={isolate} or not frozen):
        raise ValueError("An isolated change requires one varying factor and explicit controls")
    if denominator!="reference":
        raise ValueError("Designate the actual denominator as the reference run")
    before,after = _q(reference["value"]),_q(alternative["value"])
    if statistic in ("relative_decrease","relative_increase","ratio"):
        if before<=0:
            raise ValueError("Use a difference when the reference is not positive")
        out = {"relative_decrease":1-after/before,"relative_increase":after/before-1,
               "ratio":after/before}[statistic]
        unit = "1"
    elif statistic=="difference":
        out,unit = after-before,reference["unit"]
    else:
        raise ValueError("Unknown contrast")
    if not math.isfinite(float(out)):
        raise ValueError('Scale contrast before display')
    return dict(value=float(out),exact=str(out), unit=unit, statistic=statistic,
                reference_value=float(before),alternative_value=float(after),
                denominator=None if statistic=="difference" else float(before),
                finite_scope=_text(scope),definitions={k:reference[k] for k in keys},
                changed={k:[a[k],b[k]] for k in changed},frozen={k:a[k] for k in frozen},isolated=isolate,
                interpretation="Comparison within the declared design. This does not establish causality.")


def _field_at(record, count, coordinates, fixed):
    vals, state = record["values"],record["state"]
    if len(vals)!=count or len(state)!=count:
        raise ValueError("Each field row must account for the same set of positions")
    bounds = record.get("bounds")
    if bounds is not None:
        if (coordinates is None or len(bounds)!=2 or _number(bounds[0])>_number(bounds[1])):
            raise ValueError("Supply coordinates and ordered domain bounds")
    elif fixed:
        raise ValueError("Supply domain bounds for each snapshot")
    known, missing = {}, []
    for j,(raw,s) in enumerate(zip(vals,state)):
        if s not in ("observed","computed","imputed","outside","missing","uncomputed"):
            raise ValueError("Unknown position state")
        if bounds is not None and (bounds[0]<=coordinates[j]<=bounds[1]) == (s=="outside"):
            raise ValueError(f"Position {j} is inconsistent with the physical domain")
        if s=="outside" or s=="missing" or s=="uncomputed":
            if raw is not None:
                raise ValueError(f"{s} position {j} requires null, never a numerical zero")
            if s!="outside":
                missing.append(j)
        else:
            known[j] = _q(raw)
    if not known and not missing:
        raise ValueError("An empty domain cannot certify a threshold")
    return known, missing


def _window(a,b,threshold,direction):
    """Intersection of each node's feasible linear segment, with equality allowed."""
    low, high = Fraction(0),Fraction(1)
    for i,left in a.items():
        l,r = direction*(left-threshold),direction*(b[i]-threshold)
        if min(l,r)>0:
            return None
        if l>0:
            low = max(low, l/(l-r))
        if r>0:
            high = min(high,l/(l-r))
    return (low,high) if low<=high else None


def _safe(points,j,limit,sign,radius,error):
    t, center = points[j]
    bound = limit-sign*error
    if any(sign*(v-bound)>=0 for v in center.values()):
        return False
    for side in (-1,1):
        k = j
        while side*(points[k][0]-t)<radius:
            if not 0<=k+side<len(points):
                return False
            t0, v0 = points[k]
            t1, v1 = points[k+side]
            if not v1 or v1.keys()!=v0.keys():
                return False
            u = min(Fraction(1),(t+side*radius-t0)/(t1-t0))
            if any(sign*(v+(v1[i]-v)*u-bound)>=0 for i,v in v0.items()):
                return False
            k+=side
    return True


def field_event(snapshots, *, threshold, unit, time_unit, condition="all_below", coordinates=None,
                time_error=0, value_error=0):
    """Distinguish an interpolated contact from the first rechecked strict report.

    Each snapshot has time, values and state per position. States: observed, computed,
    imputed, outside, missing or uncomputed. Use null for the last three. When
    coordinates are supplied also specify [lo, hi] bounds at every sample. Supply
    report=True only at actual admissible output instants (possibly an irregular tail).
    For changing geometry, use shared material nodes for interpolation. A changing
    set of active nodes or missing values prevents certification across that gap.
    first_with_margin checks the entire closed time-error band on both sides
    against the value-error budget. No extrapolation or gap bridging is allowed.
    An interpolated event is conditional on the piecewise-linear field model.
    """
    _text(unit)
    _text(time_unit)
    if not isinstance(snapshots,(list,tuple)) or len(snapshots)<2:
        raise ValueError("At least two complete field snapshots required")
    count = len(snapshots[0]["values"])
    if not count:
        raise ValueError('Empty field')
    if coordinates is not None:
        if (len(coordinates)!=count or not all(_number(a)<_number(b)
                for a,b in zip(coordinates,coordinates[1:]))):
            raise ValueError("Physical coordinates must be strictly increasing")
        _number(coordinates[0])
    if not count or min(_number(time_error),_number(value_error))<0:
        raise ValueError("Check domain size and uncertainty budgets")
    if condition not in ("all_below","all_above"):
        raise ValueError("Choose all_below or all_above")
    limit = _q(threshold)
    sign = 1 if condition=="all_below" else -1
    prev, prior_time = None,None
    gaps, spans, levels = [],[],[]
    counts = {s:0 for s in ("observed","computed","imputed","outside","missing","uncomputed")}
    first_report, first_possible, first_strict, first_safe = None,None,None,None
    report_gap = False
    reports, points = [], []
    first_contact_proven, first_strict_proven = True, True
    for i,row in enumerate(snapshots):
        if (set(row)-{"time","values","state","bounds","report"}
                or type(row.get("report",False)) is not bool):
            raise ValueError("Use a boolean report marker and known snapshot fields")
        t = _q(row["time"])
        known,missing = _field_at(row,count,coordinates,coordinates is not None)
        for s in row["state"]:
            counts[s] += 1
        if i:
            if t<=prior_time:
                raise ValueError("Use strictly increasing, unrounded time stamps")
            spans.append(float(t-prior_time))
            if prev is None or missing or known.keys()!=prev.keys():
                gaps.append(i-1)
                if first_possible is None:
                    first_contact_proven = False
                if first_strict is None:
                    first_strict_proven = False
            elif first_possible is None or first_strict is None:
                region = _window(prev,known,limit,sign)
                if region:
                    low,high = region
                    edge = prior_time + low*(t-prior_time)
                    if first_possible is None:
                        first_possible=edge
                    mid=(low+high)/2
                    if first_strict is None and all(sign*(v+(known[j]-v)*mid-limit)<0
                                                    for j,v in prev.items()):
                        first_strict=edge
        worst = max(known,key=lambda j: sign*known[j]) if known else None
        margin = sign*(limit-known[worst]) if known else None
        if first_possible is None and not missing and margin>=0:
            first_possible=t
        if first_strict is None and not missing and margin>0:
            first_strict=t
        points.append((t,known if not missing else None))
        if row.get("report"):
            if missing and first_report is None:
                report_gap = True
            if not missing and margin>0:
                if first_report is None:
                    first_report = dict(time=float(t), index=i, margin=float(margin),
                                        controlling_position=worst, first_among_declared=not report_gap)
                reports.append(i)
        levels.append(dict(time=float(t), controlling_position=worst, missing=missing,
                           extreme=None if missing else float(known[worst]),
                           margin=None if missing else float(margin)))
        prev, prior_time = (known if not missing else None),t
    for j in reports:
        t = points[j][0]
        if _safe(points,j,limit,sign,_q(time_error),_q(value_error)):
            first_safe = float(t)
            break
    as_float = lambda x: None if x is None else float(x)
    return dict(levels=levels, counts=counts, unit=unit,time_unit=time_unit,
                step_lengths=spans, irregular=len({str(x) for x in spans})>1,
                unresolved_intervals=gaps,
                first_non_strict=None if not first_contact_proven else as_float(first_possible),
                strict_infimum=None if not first_strict_proven else as_float(first_strict),
                first_checked_report=first_report, first_with_margin=first_safe,
                last_time=float(prior_time), model_dependent=counts["imputed"]>0,
                scope="Evaluated positions only. Segment crossings use componentwise linear interpolation. "
                      "Use solver substeps and spatial error bounds to make a continuum claim. "
                      "A strict feasible set need not contain its infimum.")


def constraints(cases, rules, rows, *, require=None):
    """Reconstruct a feasibility certificate from evaluations in original units.

    Each rule specifies id, unit, op (<=, >=, ==, <, >), tolerance and its
    physical or numerical justification (basis). Each row gives case, rule,
    lhs, rhs and unit. require is a nested {"all":[...]}/{"any":[...]}
    expression with leaves equal to rule ids; every rule must be represented.
    For strict constraints a tolerance is a safety margin inside the open set.
    Residuals are never pooled across units. Every case must meet require.
    """
    if not isinstance(cases,(list,tuple)) or not cases or len(set(map(_text,cases)))!=len(cases):
        raise ValueError("List each scenario once")
    by_id={}
    for rule in rules:
        k=_text(rule["id"])
        _text(rule["unit"])
        _text(rule["basis"])
        if (k in by_id or rule["op"] not in ("<=",">=","==","<",">")
                or _number(rule["tolerance"])<0):
            raise ValueError("Invalid constraint definition")
        by_id[k]=dict(rule)
    if not by_id or len(rows)!=len(cases)*len(by_id):
        raise ValueError("Evaluate every constraint under every scenario")
    if require is None:
        require={"all":list(by_id)}
    visited=set()

    def step(op, condition, budget):
        if budget<=0:
            raise ValueError("Split large expressions before evaluating")
        if isinstance(op,str):
            if op not in condition:
                raise ValueError("Unregistered constraint "+op)
            visited.add(op)
            return condition[op]
        if not isinstance(op,dict) or set(op) not in ({"all"},{"any"}):
            raise ValueError("Use all or any groups")
        name=next(iter(op))
        if not isinstance(op[name],list) or not op[name]:
            raise ValueError("A logical group cannot be empty")
        flags=[step(k,condition,budget-1) for k in op[name]]
        return (all if name=="all" else any)(flags)

    evaluated, worst, accepted = {},{},{}
    for row in rows:
        i,k=row["case"],row["rule"]
        if i not in evaluated:
            evaluated[i]={}
        if k not in by_id or k in evaluated[i]:
            raise ValueError("Repeated or unknown constraint in a scenario")
        spec=by_id[k]
        op=spec["op"]
        if row["unit"]!=spec["unit"]:
            raise ValueError("Convert both sides to the rule's original unit")
        raw = _q(row["lhs"])-_q(row["rhs"])
        residual=abs(raw) if op=="==" else (-raw if op.startswith(">") else raw)
        tol=_q(spec["tolerance"])
        strict=op in ("<",">")
        excess=residual+tol if strict else residual-tol
        ok=bool(excess<0 if strict else excess<=0)
        record=dict(row,op=op,tolerance=float(tol),signed_difference=float(raw),
                    residual=float(residual),excess=float(excess),ok=ok)
        evaluated[i][k]=record
        if k not in worst or residual>worst[k][0]:
            worst[k]=(residual,record)
    if set(evaluated)!=set(cases):
        raise ValueError("Scenario mismatch")
    for i in cases:
        accepted[i]=step(require,{k:r["ok"] for k,r in evaluated[i].items()},32)
    if visited!=set(by_id):
        raise ValueError("A declared constraint was ignored")
    return {"feasible":all(accepted.values()),"per_case":accepted, "rules":by_id,
            "logic":require,"failed_cases":[k for k in cases if not accepted[k]],
            "evaluations":evaluated,"worst":{k:v[1] for k,v in worst.items()},
            "scope":"Checks supplied original-unit evaluations. Independently verify their derivation and scenario coverage."}


def statistic_range(statistic, value, *, definition, unit="1"):
    """Check a registered scalar against mathematical invariants, never by its label alone.

    R2 here means 1 - SSE/SST with positive SST. AUC is oriented and may be zero.
    Raw KS D and scaled KS differ. Classic VIF excludes nonstandard variants.
    """
    _text(definition)
    _number(value)
    if unit not in ("1","%"):
        raise ValueError("Specify 1 or % for a dimensionless statistic")
    v=_q(value)/(100 if unit=="%" else 1)
    domains={"auc":(0,1),"r2":(None,1),"vif":(1,None),"correlation":(-1,1),
             "ks_raw":(0,1),"ks_scaled":(0,None),"brier_binary":(0,1),
             "probability":(0,1),"accuracy":(0,1)}
    if statistic not in domains:
        raise ValueError("Specify a defined statistic from "+str(list(domains)))
    lo,hi=domains[statistic]
    ok=(lo is None or v>=lo) and (hi is None or v<=hi)
    return dict(statistic=statistic,value=value,unit=unit,definition=definition,
                normalized=float(v),bounds=[lo,hi],within_bounds=ok,
                scope="Range check only. Inspect scaling, weighting, degrees of freedom and input orientation.")


def _leading_mode(errors, dx, dy, tolerance):
    """Real spatial frequencies, counted once per conjugate pair."""
    import numpy as np
    if not (np.allclose(dx,dx[0],atol=0,rtol=1e-10) and np.allclose(dy,dy[0],atol=0,rtol=1e-10)):
        return {"status":"nonuniform_spacing"}
    z = errors-errors.mean()
    if np.ptp(errors)==0:
        return {"status":"no_fluctuations"}
    if np.ptp(errors) <= 2*tolerance:
        return dict(status="unresolved",constant_error_compatible=True,radius=tolerance)
    f = np.fft.fft2(z,norm="ortho")
    energy = (np.abs(f)**2)
    total = float(np.square(z).sum())
    if not math.isclose(total,float(energy.sum()),rel_tol=1e-9):
        raise ArithmeticError("Spectrum does not preserve squared error")
    ny,nx=errors.shape
    r,c = np.ogrid[:ny,:nx]
    # Count conjugate bins jointly except DC and self-conjugate Nyquist bins.
    pair=energy+np.where(((2*r)%ny==0)&((2*c)%nx==0),0.,energy[(-r)%ny,(-c)%nx])
    pair[0,0]=0.
    i,j=np.unravel_index(np.argmax(pair),pair.shape)
    fy=float(np.fft.fftfreq(ny,dy[0])[i])
    fx=float(np.fft.fftfreq(nx,dx[0])[j])
    return dict(status="diagnostic",fraction=float(pair[i,j]/total),
                cycles_per_unit=[fx,fy],wavelength=1/math.hypot(fx,fy),
                distinct_maxima=int(np.count_nonzero(
                    np.isclose(pair,pair.max(),rtol=1e-9,atol=0)&
                    (nx*r+c<=nx*((-r)%ny)+(-c)%nx))),
                scope="Mean removed. Periodic extension and grid aliasing can create apparent structure.")


def field_loss(reference, estimate, *, domain, x_edges, y_edges, length_unit, value_unit,
               threshold, uncertainty=0, dynamic_range=None):
    """Compare two aligned finite-volume fields, rows y then columns x.

    Cells have a boolean physical domain. Both values outside it must be
    null, never zero. Null inside means unavailable. Missing output counts
    against coverage and may not silently improve a score. A high reading is
    >= threshold. Uncertainty is an absolute bound on each measurement and
    estimate. Reports the largest edge-connected decision reversal of each
    sign. Spatial frequencies require full, uniform rectangular coverage.
    For PSNR in dB provide the instrument's full signal range, not the
    observed peak. Spatial integrals here are area-weighted, not fluxes.
    """
    import numpy as np
    from scipy import ndimage
    def edges(values):
        v=np.array([_number(t) for t in values],float)
        if len(v)<2 or not np.all(np.diff(v)>0):
            raise ValueError("Use strictly increasing cell edges")
        return v
    x,y=edges(x_edges),edges(y_edges)
    dx,dy=np.diff(x),np.diff(y)
    area=np.outer(dy,dx)
    support=np.asarray(domain,dtype=object)
    if support.shape!=area.shape or any(type(t) not in (bool,np.bool_) for t in support.flat):
        raise ValueError("Give a boolean cell domain consistent with the edge coordinates")
    active=support.astype(bool)
    if not np.any(active):
        raise ValueError("No physical domain")
    def values(data):
        raw=np.asarray(data,dtype=object)
        if raw.shape!=active.shape:
            raise ValueError("Check field alignments")
        if any(t is not None for t in raw[~active]):
            raise ValueError("Outside the domain leave both readings null. Do not fill with zero")
        for t in raw[active]:
            if t is not None:
                _number(t.item() if isinstance(t,np.generic) else t)
        return raw.astype(float)
    a,b=values(reference),values(estimate)
    valid=active&np.isfinite(a)&np.isfinite(b)
    weight=area[valid]
    if not np.any(valid) or np.any(area<=0) or not np.isfinite(area).all():
        raise ValueError("No valid comparison or degenerate cell areas")
    threshold,uncertainty=_number(threshold),_number(uncertainty)
    if uncertainty<0 or (dynamic_range is not None and _number(dynamic_range)<=0):
        raise ValueError("Uncertainty is a radius, dynamic range must be positive")
    total=float(weight.sum())
    err=b-a
    residual=err[valid]
    rmse=float(np.sqrt(np.average(residual**2,weights=weight)))
    def cell(i,j):
        return dict(row=int(i),column=int(j),x=float((x[j]+x[j+1])/2),y=float((y[i]+y[i+1])/2),
                    reference=float(a[i,j]),estimate=float(b[i,j]),error=float(err[i,j]))
    def worst(mask):
        return cell(*np.unravel_index(np.argmax(np.where(mask,abs(err),-1)),mask.shape))
    def direction(low,high):
        mask=valid&(low<threshold)&(high>=threshold)
        robust=mask&(low+uncertainty<threshold)&(high-uncertainty>=threshold)
        clusters,n=ndimage.label(mask)
        first=None
        if n:
            sizes=np.bincount(clusters.ravel(),weights=area.ravel())
            peak=clusters==(1+sizes[1:].argmax())
            first=dict(area=float(area[peak].sum()),cells=int(peak.sum()),worst=worst(peak))
        return dict(area=float(area[mask].sum()),cells=int(mask.sum()),robust_area=float(area[robust].sum()),
                    count=int(n),largest=first)
    psnr=None
    if dynamic_range is not None and rmse>0:
        psnr=20*(math.log10(dynamic_range)-math.log10(rmse))
    # Two uncertain readings per cell. If the half-range fits the error
    # radius everywhere, a single common offset explains the entire field.
    floor=32*np.finfo(float).eps*float(max(abs(a[valid]).max(),abs(b[valid]).max()))
    radius=max(float(floor),2*uncertainty)
    return dict(shape=list(area.shape),length_unit=_text(length_unit),value_unit=_text(value_unit),
                n_outside=int((~active).sum()),paired=int(valid.sum()),paired_area=total,
                missing_reference=int((active&np.isnan(a)).sum()),
                missing_estimate=int((active&np.isnan(b)).sum()),
                coverage=total/float(area[active].sum()),complete=bool((valid==active).all()),
                mae=float(np.average(abs(residual),weights=weight)),rmse=rmse,
                bias=float(np.average(residual,weights=weight)),exact_match=bool(np.all(residual==0)),
                dynamic_range=dynamic_range,psnr_db=psnr,worst=worst(valid),
                threshold=threshold,uncertainty=uncertainty,false_high=direction(a,b),missed_high=direction(b,a),
                spectrum=_leading_mode(err,dx,dy,radius) if valid.all() else dict(status="incomplete_rectangle"),
                scope="Common observed cells only. Out-of-domain, missing, and measured zero are different. "
                      "Report area coverage, worst location and decisions separately from average accuracy.")

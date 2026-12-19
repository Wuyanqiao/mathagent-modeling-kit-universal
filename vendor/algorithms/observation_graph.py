"""Provenance-preserving operations for revisions, relation joins and irregular time series.

All calculations use explicitly supplied snapshots. Neither dropping gaps nor
using values from a later revision is an implicit fallback.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from datetime import datetime, timezone
from decimal import Decimal
from fractions import Fraction
import math


def _finite(x):
    if isinstance(x, (bool, str)) or not math.isfinite(float(x)):
        raise ValueError("Expected finite numeric data")
    return float(x)


def _name(x):
    if not isinstance(x,str) or not x.strip():
        raise ValueError("Require a nonempty field name, unit, ID or reason")
    return x


def _time(x):
    if isinstance(x, str):
        dt=datetime.fromisoformat(x)
        if dt.tzinfo is None:
            raise ValueError("ISO times must include a timezone offset")
        return "iso",dt.astimezone(timezone.utc)
    _finite(x)
    return "numeric",Decimal(str(x))


def snapshot(observations, origin, *, known_future=(), consumers=()):
    """Return the latest available revision of each entity/variable/event.

    Consumers record the concrete IDs used to estimate a threshold, weights,
    normalizers, features, bounds or any other data-dependent step. Scheduled
    values known early can be used only for the named variables.
    """
    axis,cut=_time(origin)
    def clock(v):
        k,t=_time(v)
        if k!=axis:
            raise ValueError("Mixed numeric and calendar clocks")
        return t
    allow={_name(x) for x in known_future}
    chosen,latest,excluded,units,all_ids={},{},{},{},set()
    releases=set()
    for row in observations:
        rid,entity,var,unit=[_name(row[f]) for f in ("id","entity","variable","unit")]
        if rid in all_ids:
            raise ValueError(f"Duplicate observation ID {rid}")
        all_ids.add(rid)
        if type(row["valid"]) is not bool:
            raise ValueError("valid must be a boolean")
        if row["valid"] and row.get("value") is None:
            raise ValueError("A valid value is missing")
        if not row["valid"]:
            _name(row.get("reason"))
        event=clock(row["event_at"])
        ready=clock(row["available_at"])
        for field in ("published_at","revised_at"):
            if row.get(field) is not None:
                ready=max(ready,clock(row[field]))
        if ready>cut:
            excluded[rid]="not_available"
            continue
        effective=clock(row.get("effective_at",row["event_at"]))
        if (event>cut or effective>cut) and not (var in allow and row.get("known_in_advance") is True):
            excluded[rid]="future_effect"
            continue
        if ready<event and not (var in allow and row.get("known_in_advance") is True):
            raise ValueError(f"Claimed observation before event: {rid}")
        key=entity,var,event
        if units.setdefault(var,unit)!=unit:
            raise ValueError(f"Conflicting units for {var}")
        if (key,ready) in releases:
            raise ValueError(f"Ambiguous release at identical time for {entity} {var}: {rid}")
        releases.add((key,ready))
        if key in latest:
            if ready<latest[key]:
                excluded[rid]="superseded"
                continue
            excluded[chosen[key]["id"]]="superseded"
        chosen[key],latest[key]=row,ready
    selected=[]
    for key in sorted(chosen):
        row=chosen[key]
        if not row["valid"]:
            excluded[row["id"]]="missing_or_withdrawn"
        else:
            selected.append(row)
    ids=[r["id"] for r in selected]
    retained=set(ids)
    conflicts=[]
    for consumer in consumers:
        op=_name(consumer["operation"])
        deps=consumer["ids"]
        if not isinstance(deps,list) or not deps or len(deps)!=len(set(deps)):
            raise ValueError("A data-dependent fit must name distinct source observations")
        for rid in deps:
            if _name(rid) not in retained:
                conflicts.append({"operation":op,"id":rid,"reason":excluded.get(rid,"unknown_id")})
    return {"origin":origin,"rows":selected,"ids":ids,"excluded":excluded,"conflicts":conflicts,
            "usable":not conflicts and bool(ids),
            "scope":"Released information as of this origin. Undeclared sources or unrecorded fitting steps cannot be checked."}


def _weight(x):
    try:
        if type(x) is bool or len(str(x))>70:
            raise ValueError
        d=Decimal(str(x))
        if not d.is_finite() or d<0 or abs(d.adjusted())>120:
            raise ValueError
        return Fraction(d)
    except (ArithmeticError, ValueError):
        raise ValueError("Sample mass and split shares must be finite nonnegative decimals") from None


def guarded_join(left, right, keys, *, left_units, right_units, mass=None, split=None,
                 equal_fields=(), allow_unmatched=False):
    """Left join with equal-field agreement or explicit upstream renames.

    A split column on the right is the share of EACH matched left row. Both
    cardinality and mass are checked before emitting flat records.
    """
    if not isinstance(keys,(list,tuple)) or not keys or len(keys)!=len(set(keys)):
        raise ValueError("Declare a nonempty, unique join key")
    if not left or not right:
        raise ValueError("Both sides of the join need a declared population")
    lc,rc=set(left[0]),set(right[0])
    if any(set(r)!=lc for r in left) or any(set(r)!=rc for r in right):
        raise ValueError("Inconsistent row schema")
    if (not set(keys)<=lc&rc or not set(left_units)<=lc or not set(right_units)<=rc
            or (mass is not None and (mass not in lc or mass in keys or mass not in left_units))
            or (split is not None and (split not in rc or split in lc))
            or "_join_weight" in lc|rc):
        raise ValueError("Check key fields, weights and unit columns")
    for cols,units,rows in ((lc,left_units,left),(rc,right_units,right)):
        for k in cols:
            if k not in keys and k!=split and any(isinstance(r[k],(float,int)) and type(r[k])!=bool for r in rows):
                _name(units.get(k))
        for unit in units.values():
            _name(unit)
    if split and right_units.get(split,"1")!="1":
        raise ValueError("Allocation shares must be dimensionless")
    common=lc&rc
    for k in common:
        if left_units.get(k)!=right_units.get(k):
            raise ValueError(f"Resolve the unit conflict for {k} before joining")
    overlap=common-set(keys)
    if set(equal_fields)!=overlap or (mass and mass in overlap):
        raise ValueError(f"Ambiguous columns {sorted(overlap)}: rename or declare equality")
    def key(r):
        vals=tuple(r[k] for k in keys)
        if any(type(x) not in (str,int) or (type(x) is str and not x.strip()) for x in vals):
            raise ValueError("Use explicit non-empty string or integer IDs for all keys")
        return vals
    grouped=defaultdict(list)
    for j,r in enumerate(right):
        grouped[key(r)].append(j)
    shares=[]
    for r in right:
        shares.append(_weight(r[split]) if split else Fraction(1))
    def validate_key(k,js):
        if not split and len(js)>1:
            raise ValueError(f"Duplicate right key {k!r}; this would multiply left observations")
        if sum(shares[j] for j in js)!=1 or any(not shares[j] for j in js):
            raise ValueError(f"Shares for {k!r} must be positive and sum exactly to one")
    for k,js in grouped.items():
        validate_key(k,js)
    counts=Counter(key(r) for r in left)
    unmatched=[i for i,r in enumerate(left) if key(r) not in grouped]
    unused=[j for j,r in enumerate(right) if key(r) not in counts]
    if unmatched and not allow_unmatched:
        raise ValueError(f"Unmatched left records {unmatched[:12]}; explicitly decide missingness")
    total=out=Fraction(0)
    records=[]
    lineage=[]
    for i,r in enumerate(left):
        k=key(r)
        wt=_weight(r[mass]) if mass else Fraction(1)
        total+=wt
        for j in grouped.get(k,[None]):
            peer=right[j] if j is not None else {c:None for c in rc-lc}
            if j is not None:
                for f in overlap:
                    if r[f] is None or r[f]!=peer[f]:
                        raise ValueError(f"Conflicting same-named field {f} at key {k!r}")
            part=wt*(shares[j] if j is not None else 1)
            row={**r,**peer,"_join_weight":float(part)}
            if mass:
                row[mass]=float(part)
            records.append(row)
            out+=part
            lineage.append({"left":i,"right":j,"mass_fraction":str(part)})
    if total!=out or total<=0 or {key(r) for r in records}!=set(counts):
        raise ArithmeticError("Join changed the sample mass or population")
    # Duplicating any right record must fail the SAME share/cardinality checks.
    j=next((i for i,r in enumerate(right) if key(r) in counts),None)
    challenge=None
    if j is not None:
        dup_key=key(right[j])
        try:
            validate_key(dup_key,grouped[dup_key]+[j])
        except ValueError as exc:
            challenge={"key":list(dup_key),"duplicate_right":j,"unprotected_extra_rows":counts[dup_key],
                       "would_reject":True,"reason":str(exc)}
        else:
            raise ArithmeticError("A duplicated right row escaped validation")
    return {"rows":records,"lineage":lineage,"before_mass":str(total),"after_mass":str(out),
            "unique_left":len(counts),"unique_after":len({key(r) for r in records}),
            "unmatched_left":unmatched,"unused_right":unused,"before_rows":len(left),"after_rows":len(records),
            "unit":left_units[mass] if mass else "1", "duplication_probe":challenge}


def difference(time, values, *, unit, time_unit, method="lagrange", reasons=None, fill=None,
               factor=1, boundaries="one_sided", structural=(), barriers=(), queries=(),
               interpolate_across_missing=False):
    """Differentiate on the uncompressed time axis. Track the support of every result.

    The centered secant estimates average change over two adjacent intervals.
    Lagrange differentiates a local quadratic at the actual observation time.
    The central record must be present even when its value coefficient is zero.
    Interpolation is optional and refers to rates, not to raw levels.
    """
    import bisect
    ts=[_finite(t) for t in time]
    n=len(ts)
    if (n!=len(values) or n<2 or any(a>=b for a,b in zip(ts,ts[1:]))
            or method not in {"lagrange","secant"} or boundaries not in {"one_sided","undefined"}):
        raise ValueError("Expected aligned, strictly increasing times and a supported difference convention")
    _name(unit)
    _name(time_unit)
    scale=_finite(factor)
    if not scale:
        raise ValueError("An identically zero conversion would hide missing measurements")
    def positions(seq,limit=n):
        if any(type(i) is not int or not 0<=i<limit for i in seq):
            raise ValueError("Out-of-range position")
        return set(seq)
    holes=positions(structural)
    cuts=positions(barriers,n-1)
    if reasons is not None and len(reasons)!=n:
        raise ValueError("Each record needs its own missingness marker")
    source=[]
    for i,y in enumerate(values):
        if i in holes and y is not None:
            raise ValueError("An out-of-domain position cannot contain a measured number, even zero")
        missing=y is None
        why=(reasons[i] if reasons is not None else "unspecified") if missing else None
        source.append({"index":i,"t":ts[i],"value":None if missing else _finite(y),
                       "status":"outside" if i in holes else "missing" if missing else "observed",
                       "reason":_name(why) if missing else None,"raw_indices":[i]})
    for entry in fill or ():
        i=entry["index"]
        deps=positions(entry["support"])
        positions([i])
        if (source[i]["status"]!="missing" or not deps
                or any(source[k]["status"]!="observed" for k in deps)
                or any(min(i,k)<=b<max(i,k) for k in deps for b in cuts)
                or any(min(i,k)<b<max(i,k) for k in deps for b in holes)):
            raise ValueError("Only missing positions may be imputed from direct, in-regime measurements")
        source[i].update(status="imputed",value=_finite(entry["value"]),model=_name(entry["model"]),
                         raw_indices=sorted(deps|{i}))
    rates=[]
    for i,t in enumerate(ts):
        a,b=max(i-1,0),min(i+1,n-1)
        deps=sorted({a,i,b})
        all_raw=sorted({p for k in deps for p in source[k]["raw_indices"]})
        node={"t":t,"index":i,"raw_indices":all_raw,"raw_times":[ts[k] for k in all_raw],
              "stencil":deps,"value":None,"status":"unavailable"}
        rates.append(node)
        if i in holes:
            node["status"]="outside"
            continue
        if i in (0,n-1) and boundaries=="undefined":
            node["reason"]="boundary"
            continue
        if any(a<=k<b for k in cuts):
            node["reason"]="regime_change"
            continue
        if any(source[k]["value"] is None for k in deps):
            node["reason"]="missing_support"
            continue
        if method=="secant" or i in (0,n-1):
            v=(source[b]["value"]-source[a]["value"])/(ts[b]-ts[a])
        else:
            hl,hr=t-ts[a],ts[b]-t
            left=(source[i]["value"]-source[a]["value"])/hl
            right=(source[b]["value"]-source[i]["value"])/hr
            v=(hr*left+hl*right)/(hl+hr)
        imputed=any(source[k]["status"]=="imputed" for k in deps)
        node.update(status="modelled" if imputed else "computable",value=_finite(v*scale))
    # An interpolation across missing RATE records has to be marked as modelled.
    # Hard barriers or structural nonexistence are never bridged.
    valid=[i for i,r in enumerate(rates) if r["value"] is not None]
    grid=[ts[i] for i in valid]
    samples=[]
    for q in queries:
        t=_finite(q)
        pos=bisect.bisect_left(grid,t)
        if pos<len(valid) and grid[pos]==t:
            samples.append(dict(rates[valid[pos]],rate_indices=[valid[pos]]))
            continue
        row={"t":t,"status":"unavailable","value":None,"raw_indices":[],"rate_indices":[]}
        samples.append(row)
        if pos in (0,len(valid)):
            row["reason"]="no_extrapolation"
            continue
        i,j=valid[pos-1:pos+1]
        if (any(i<=k<j for k in cuts) or any(i<=k<=j for k in holes)
                or (j>i+1 and interpolate_across_missing is not True)):
            row["reason"]="blocked_gap"
            continue
        fraction=(t-ts[i])/(ts[j]-ts[i])
        deps=sorted(set(rates[i]["raw_indices"])|set(rates[j]["raw_indices"])|set(range(i+1,j)))
        row.update(value=rates[i]["value"]*(1-fraction)+rates[j]["value"]*fraction,
                   raw_indices=deps,raw_times=[ts[k] for k in deps],rate_indices=[i,j],
                   status="modelled",method="linear_between_rates",across_gap=j>i+1)
    def tally(rows,options):
        counts=Counter(v["status"] for v in rows)
        return {k:counts[k] for k in options}
    labels=("computable","modelled","unavailable","outside")
    return {"source":source,"rates":rates,"estimates":samples,"unit":unit+"/"+time_unit,
            "method":method,"source_counts":tally(source,("observed","imputed","missing","outside")),
            "rate_counts":tally(rates,labels),"query_counts":tally(samples,labels),
            "scope":"Never interpret the derivative as an unobserved flux without checking other inputs and losses."}


def integrate(time, values, *, evaluated_at, interval=None, statuses=None, allow_modelled=False,
              clock_tolerance=1e-10):
    """Trapezoids on actual coordinates, with explicit local support and no silent bridging."""
    t=[_finite(x) for x in time]
    samples=[_finite(x) for x in evaluated_at]
    tol=_finite(clock_tolerance)
    if (not 0<=tol<=1e-5 or len(t)<2 or len(t)!=len(samples) or len(t)!=len(values)
            or any(a>=b for a,b in zip(t,t[1:]))):
        raise ValueError("Provide aligned strictly increasing grids")
    for i,(a,b) in enumerate(zip(t,samples)):
        if abs(a-b)>tol:
            raise ValueError(f"Time misalignment at {i}: integrated at {a}, evaluated at {b}")
    lo,hi=map(_finite,interval if interval is not None else [t[0],t[-1]])
    if not t[0]<=lo<hi<=t[-1]:
        raise ValueError("Integration requires observations bracketing both endpoints")
    if statuses is None:
        statuses=["unavailable" if v is None else "observed" for v in values]
    if len(statuses)!=len(t) or any(s not in ("observed","computable","modelled","unavailable","outside")
                                      for s in statuses):
        raise ValueError("Specify one supported status per integrand")
    pieces=[]
    for i,(a,b) in enumerate(zip(t,t[1:])):
        l,h=max(a,lo),min(b,hi)
        if l>=h:
            continue
        u,v=values[i:i+2]
        kinds=statuses[i:i+2]
        if u is None or v is None or any(k in ("outside","unavailable") for k in kinds):
            raise ValueError(f"No complete evidence for interval {i}")
        if "modelled" in kinds and allow_modelled is not True:
            raise ValueError("An estimate must be explicitly approved as model-dependent")
        slope=(_finite(v)-_finite(u))/(b-a)
        contribution=(_finite(u)+slope*((l-a)+(h-a))/2)*(h-l)
        pieces.append({"indices":[i,i+1],"interval":[l,h],"contribution":_finite(contribution),
                       "modelled":"modelled" in kinds})
    return {"integral":math.fsum(r["contribution"] for r in pieces),"interval":[lo,hi],
            "pieces":pieces,"model_dependent":any(p["modelled"] for p in pieces)}

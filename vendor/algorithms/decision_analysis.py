"""Traceable multi-criteria decisions. No weights or monotonicity are inferred from data.

The metric is Euclidean on weighted coordinates (weights multiply coordinates,
not squared distances). Cost is reflected, not reciprocated, unless requested.
For unrounded input, distance squares and pairwise order use rational arithmetic.
"""
from __future__ import annotations

from decimal import Decimal, localcontext, ROUND_HALF_EVEN
from fractions import Fraction as F
from functools import cmp_to_key
from math import isqrt


def _number(x):
    try:
        if isinstance(x, (bool, type(None))) or (not isinstance(x, F) and len(str(x)) > 120):
            raise ValueError
        if isinstance(x, F):
            return x
        if type(x) is str and "/" in x:
            import re
            if not re.fullmatch(r"-?[0-9]{1,60}/[1-9][0-9]{0,59}",x):
                raise ValueError
            return F(x)
        n = Decimal(str(x))
        if not n.is_finite() or abs(n.adjusted()) > 150:
            raise ValueError
        return F(n)
    except (ArithmeticError, ValueError):
        raise ValueError("Use finite decimal inputs with consistent units.") from None


def _decimal(x):
    return Decimal(x.numerator) / Decimal(x.denominator)


def _name(x, field):
    if not isinstance(x, str) or not x.strip():
        raise ValueError(f"{field} must be explicitly documented")
    return x.strip()


def _oriented(x, criterion):
    d = criterion["direction"]
    if d == "benefit":
        return x
    if d == "cost":
        return -x
    if d == "reciprocal":
        if x <= 0:
            raise ValueError("Reciprocal cost requires strictly positive observations.")
        return 1 / x
    if d == "target":
        return -abs(x - _number(criterion["target"]))
    if d == "interval":
        lo, hi = map(_number, criterion["interval"])
        if lo > hi:
            raise ValueError("The acceptable interval is reversed.")
        if "limits" in criterion:
            L,U=map(_number,criterion["limits"])
            if not L<lo<=hi<U:
                raise ValueError("Require outer tolerance limits strictly beyond the preferred interval")
            return max(F(0),min(F(1),(x-L)/(lo-L),(U-x)/(U-hi)))
        return min(F(0), x - lo, hi - x)
    raise ValueError("direction must be benefit, cost, reciprocal, target or interval")


def _components(raw, criteria, weights, normalization, digits=None):
    # Orient first. A negative cost has exactly the same norm as its raw column.
    # A zero-range criterion contributes identically zero, never an arbitrary rank.
    cols = []
    for j, c in enumerate(criteria):
        values = [_oriented(r[j], c) for r in raw]
        lo, hi = min(values), max(values)
        if normalization == "range":
            values = [x - lo for x in values]
            sq = (hi-lo)**2
        elif normalization == "vector":
            sq = sum(t*t for t in values)
        else:
            raise ValueError("normalization must be vector or range")
        sq = sq or F(1)
        if digits is not None:
            scale = _decimal(sq).sqrt()
            values = [F(round(_decimal(t) / scale, digits)) for t in values]
            sq = F(1)
        lo, hi = min(values), max(values)
        ratio = weights[j]**2 / sq
        cols.append([((x - lo)**2 * ratio, (hi - x)**2 * ratio) for x in values])
    return list(zip(*cols))


def _total(components):
    return [(sum(a for a, _ in r), sum(b for _, b in r)) for r in components]


def _better(t, i, j):
    # Compare D-/(D-+D+) by clearing positive denominators, then squaring.
    val = t[i][0]*t[j][1] - t[i][1]*t[j][0]
    return int(val > 0) - int(val < 0)


def _calc(raw, criteria, weights, normalization, digits=None):
    c = _components(raw, criteria, weights, normalization, digits)
    t = _total(c)
    order = sorted(range(len(raw)), key=cmp_to_key(lambda i,j: -_better(t, i, j)))
    values, ranks = {}, {}
    for k, i in enumerate(order):
        a, b = [_decimal(q).sqrt() for q in t[i]]
        values[i] = (a/(a+b), a, b) if a+b else (None, a, b)
        ranks[i] = (k+1 if k == 0 or _better(t, order[k-1], i) else ranks[order[k-1]])
    return c, t, values, ranks


def _sqrt_bounds(x, places=25):
    # Rational enclosures. int(floor(sqrt(p/q))) = isqrt(p//q).
    scale = 10**places
    n = isqrt((x.numerator*scale*scale)//x.denominator)
    lo = F(n, scale)
    return (lo, lo if lo*lo == x else F(n+1, scale))


def _positive_roots(a, b, c):
    """Roots of a*z²+b*z+c for z=relative_weight², with rigorous enclosures."""
    if not a and not b:
        return []
    if not a:
        pairs = [(-c/b, -c/b)]
    else:
        d = b*b - 4*a*c
        if d < 0:
            return []
        # Avoid cancellation and keep enough *absolute* digits after dividing by a.
        scale = max(0, len(str(a.denominator))-len(str(abs(a.numerator))))
        l, h = _sqrt_bounds(d, 54 + scale)
        pairs = [sorted(((-b + sign*l)/(2*a), (-b + sign*h)/(2*a)))
                 for sign in ((1,) if d == 0 else (-1, 1))]
    return [(lo, hi) for lo, hi in pairs if hi > 0]


def _scaled_str(x, places=25):
    n, d = divmod(x.numerator * 10**places // x.denominator, 10**places)
    return f"{n}.{d:0{places}d}"


def _stability(components, labels, names, weights, ranks):
    top = [i for i, rank in ranks.items() if rank == 1]
    scope = ("One positive weight multiplied at a time, all other ratios fixed. "
             "Open intervals certify the same unique winner, not a joint perturbation bound.")
    if len(top) != 1:
        return {"scope": scope, "status": "tied_at_origin", "tied": [labels[i] for i in top]}
    i = top[0]
    t = _total(components)
    report = []
    for k, name in enumerate(names):
        hits = {"below": [], "above": []}
        if not weights[k]:
            report.append({"name": name, "status": "excluded_zero_weight"})
            continue
        # All squared distances are affine functions of z. The equality
        # polynomial has degree at most two. Tangencies are ties too.
        def parts(row, axis):
            slope = components[row][k][axis]
            return slope, t[row][axis] - slope
        def product(u, v):
            m, n = parts(i, u)
            p, q = parts(j, v)
            return m*p, m*q+n*p, n*q
        unresolved = False
        for j in ranks:
            if j == i:
                continue
            a,b,c = [x-y for x,y in zip(product(0,1), product(1,0))]
            if a+b+c <= 0:
                raise ArithmeticError("inconsistent winner or zero span")
            for lo, hi in _positive_roots(a,b,c):
                if lo <= 0 or lo <= 1 <= hi:
                    unresolved = True
                    continue
                left, right = _sqrt_bounds(lo)[0], _sqrt_bounds(hi)[1]
                if left <= 1 <= right or left <= 0:
                    unresolved = True
                    continue
                hits["below" if right < 1 else "above"].append((left, right, labels[j], (a,b,c)))
        if unresolved:
            report.append({"name": name, "status": "resolution_insufficient"})
            continue
        def edge(key):
            seq = hits[key]
            if not seq:
                return None
            if key == "below":
                lo, hi = max(v[0] for v in seq), max(v[1] for v in seq)
            else:
                lo, hi = min(v[0] for v in seq), min(v[1] for v in seq)
            return {"factor_bounds": [_scaled_str(lo), _scaled_str(hi)],
                    "ties": [{"other": label, "polynomial_z2_z_1": list(map(str,p)),
                              "contact": "touch" if p[1]**2 == 4*p[0]*p[2] else "cross"}
                             for l,h,label,p in seq if l <= hi and h >= lo]}
        lower, upper = edge("below"), edge("above")
        report.append({"name": name, "status": "isolated", "lower": lower, "upper": upper,
                       "open_safe_multipliers": [lower["factor_bounds"][1] if lower else "0",
                                                upper["factor_bounds"][0] if upper else "unbounded"]})
    return {"scope": scope, "status": "per_criterion", "winner": labels[i], "columns": report}


def _redundancy(raw, criteria, names):
    """Detect duplicate signals, including a rescaling or a sign change."""
    findings, seen = [], {}
    for j, c in enumerate(criteria):
        values = tuple(row[j] for row in raw)
        offset = [x - values[0] for x in values]
        denom = next((x for x in offset if x), None)
        if denom is None:
            findings.append({"kind": "constant", "criteria": [names[j]]})
        else:
            key = tuple(x/denom for x in offset)
            if key in seen:
                findings.append({"kind": "affine_copy", "criteria": [seen[key],names[j]]})
            seen[key] = names[j]
        for i in range(j):
            if c["source"] == criteria[i]["source"]:
                findings.append({"kind": "shared_source", "criteria": [names[i], names[j]]})
            if c.get("denominator") and c.get("denominator") == criteria[i].get("denominator"):
                findings.append({"kind": "shared_denominator", "criteria": [names[i], names[j]]})
    return findings


def _changes(base, trial, labels):
    # Adjacent rank order plus ties suffices to detect any change of weak order.
    ordered = [i for i in base if i in trial]
    changed = []
    for i, j in zip(ordered, ordered[1:]):
        if (trial[i] > trial[j]) or ((base[i] == base[j]) != (trial[i] == trial[j])):
            changed.append({"pair": [labels[i], labels[j]], "reversed": trial[i] > trial[j] and base[i] < base[j]})
    return changed


def evaluate(matrix, criteria, weights, *, weight_basis, labels=None, normalization="vector",
             round_after_normalization=(4,3), display_places=6, manuscript=None,
             weight_sources=None, sensitivity_budget=3000):
    """Audit a chosen compensatory rule. The caller must justify compensation and direction.

    Each criterion needs name, direction, unit, source and rationale. Optional fields
    denominator, resolution (full instrument step), target, interval, threshold_step.
    Cost uses sign reversal. Target and interval represent absolute distance penalties.
    Set interval limits for trapezoidal utility (zero outside, one inside).
    threshold_step shifts only the preferred interval, holding outer limits fixed.
    Reported positions are competition ranks with ties; an undefined index remains null.
    """
    n, m = len(matrix), len(criteria)
    if n < 2 or not m or any(len(r)!=m for r in matrix) or len(weights) != m:
        raise ValueError("Need >=2 alternatives with aligned columns, definitions and weights.")
    if type(sensitivity_budget) is not int or sensitivity_budget < 0:
        raise ValueError("sensitivity_budget must be a nonnegative integer")
    if any(type(v) is not int or not 0 <= v <= 20 for v in [display_places, *round_after_normalization]):
        raise ValueError("Decimal places must be integers between 0 and 20.")
    if labels is None:
        labels = [str(i+1) for i in range(n)]
    labels = [_name(v, "alternative") for v in labels]
    if len(set(labels)) != n or len(labels) != n:
        raise ValueError("Each row must have a different label.")
    names = []
    for c in criteria:
        for field in ("name", "direction", "unit", "source", "rationale"):
            _name(c.get(field), field)
        names.append(c["name"])
        if (c["direction"] == "target" and "target" not in c) or (
                c["direction"] == "interval" and len(c.get("interval", [])) != 2):
            raise ValueError("Supply the numerical target or both ends of the acceptable interval.")
        if "limits" in c and (c["direction"]!="interval" or len(c["limits"])!=2):
            raise ValueError("Outer limits need an interval and two endpoints")
        for arg in ("resolution", "threshold_step"):
            if arg in c and _number(c[arg]) <= 0:
                raise ValueError(f"{arg} must be positive")
        if "threshold_step" in c and c["direction"] not in ("target", "interval"):
            raise ValueError("A perturbed threshold needs a target or interval.")
    if len(set(names)) != m:
        raise ValueError("Duplicate criterion names")
    _name(weight_basis, "weight_basis")
    w = [_number(x) for x in weights]
    if min(w) < 0 or not sum(w):
        raise ValueError("Nonnegative weights with a positive sum are required.")
    raw = [[_number(x) for x in r] for r in matrix]
    origins = [_name(x,"weight source") for x in (weight_sources or [])]
    with localcontext() as ctx:
        ctx.prec, ctx.rounding = 40, ROUND_HALF_EVEN
        c,t,values,ranks = _calc(raw, criteria, w, normalization)
        base = [{"label": labels[i], "rank": ranks[i], "score": str(s) if s is not None else None,
                 "display": format(s,f".{display_places}f") if s is not None else None,
                 "d_negative": str(dn), "d_positive": str(dp)}
                for i,(s,dn,dp) in values.items()]
        if manuscript is not None:
            if set(manuscript) != set(labels):
                raise ValueError("Manuscript readback must correspond exactly to the alternatives.")
            for row in base:
                actual = manuscript[row["label"]]
                row["readback"] = actual
                row["matches"] = ((actual is None and row["display"] is None)
                                  or (actual is not None and row["display"] is not None and
                                      _number(actual) == _number(row["display"])))
        def table(cs,rs):
            return {labels[i]: {"rank": r, "score": str(cs[i][0]) if cs[i][0] is not None else None}
                    for i, r in rs.items()}
        rounding = {}
        for place in round_after_normalization:
            _,_,vs,rs = _calc(raw, criteria, w, normalization, place)
            rounding[str(place)] = {"values": table(vs,rs), "changes": _changes(ranks,rs,labels)}
        other = "vector" if normalization == "range" else "range"
        _,_,vs,rs = _calc(raw, criteria, w, other)
        norm = {"used": normalization, "contrast": other, "values": table(vs,rs),
                "changes": _changes(ranks,rs,labels),
                "preserves_oriented_order": True,
                "note": "Positive rescaling cancels. A change of zero point can affect vector distances."}
        witnesses = {k: {"tested": 0, "requested": 0, "hits": 0, "examples": []}
                     for k in ("deletion","measurement","threshold","extremes")}
        def challenge(kind, meta, trialdata, trialcriteria=criteria, drop=None):
            log = witnesses[kind]
            log["requested"] += 1
            if log["tested"] >= sensitivity_budget:
                return
            log["tested"] += 1
            try:
                candidate = _calc(trialdata, trialcriteria, w, normalization)[3]
                reindex = {i+int(drop is not None and i>=drop): rank for i,rank in candidate.items()}
                changes = _changes(ranks, reindex, labels)
                if not changes:
                    return
                result = {"changes": changes[:8], "winner": [labels[i] for i,v in reindex.items() if v==1]}
            except ValueError as exc:
                result = {"domain_violation": str(exc)}
            log["hits"] += 1
            if len(log["examples"]) < 16:
                log["examples"].append(dict(meta, **result))
        if n > 2:
            for i in range(n):
                challenge("deletion", {"removed": labels[i]}, raw[:i]+raw[i+1:], drop=i)
        for j, criterion in enumerate(criteria):
            def cell(i, new, kind):
                variant = raw.copy()
                variant[i] = variant[i].copy()
                variant[i][j] = new
                challenge(kind, {"row":labels[i], "column":names[j], "to":str(new)}, variant)
            vals = sorted(range(n), key=lambda i: raw[i][j])
            if n > 2:
                for i, nn in [(vals[0],vals[1]),(vals[-1],vals[-2])]:
                    if raw[i][j] != raw[nn][j]:
                        cell(i, raw[nn][j], "extremes")
            for sign in (-1,1):
                if "resolution" in criterion:
                    dx = sign*_number(criterion["resolution"])/2
                    for i in range(n):
                        cell(i, raw[i][j]+dx, "measurement")
                if "threshold_step" in criterion:
                    shift = sign*_number(criterion["threshold_step"])
                    v = dict(criterion)
                    if v["direction"] == "target":
                        v["target"] = _number(v["target"])+shift
                    else:
                        v["interval"] = [_number(x)+shift for x in v["interval"]]
                    challenge("threshold", {"column":names[j], "shift":str(shift)}, raw,
                              [v if k==j else a for k,a in enumerate(criteria)])
        for log in witnesses.values():
            log["status"] = ("not_specified_or_not_applicable" if not log["requested"] else
                             "truncated" if log["tested"] < log["requested"] else "tested")
        findings = _redundancy(raw, criteria, names)
        any_hit = any(l["hits"] or l["status"] == "truncated" for l in witnesses.values())
        return {
            "scores": base, "undefined": values[0][0] is None,
            "inputs": {"labels": labels, "criteria": list(criteria), "raw": [[str(x) for x in row] for row in matrix]},
            "precision": {"order": "exact rational squared distances", "score_digits": 40,
                          "display_places": display_places, "rounding": "half_even",
                          "after_normalization_before_ideals": rounding},
            "checks": {
                "purpose": {"rationale": [x["rationale"] for x in criteria],
                            "needs_domain_review": True, "compensatory": True},
                "dependence": findings,
                "directions": [x["direction"] for x in criteria],
                "normalization": norm,
                "weights": {"values": [str(x) for x in w], "basis": weight_basis,
                            "metric": "weight times normalized coordinate",
                            "sources": origins, "shared_origin": len(set(origins)) < len(origins),
                            "independent_votes_established": False},
                "outliers": witnesses.pop("extremes"),
                "deletion": witnesses.pop("deletion"),
                "stability": _stability(c, labels, names, w, ranks),
            },
            "stress": {**witnesses, "scope": "single-cell half steps and whole threshold shifts; "
                       "witnesses only, never a minimum or a joint certificate"},
            "requires_review": bool(findings or norm["changes"] or any(v.get("matches") is False for v in base)
                                    or any(r["changes"] for r in rounding.values()) or values[0][0] is None
                                    or any_hit or len(set(origins)) < len(origins) or list(ranks.values()).count(1) > 1),
        }


def prototypes(observations,levels,criteria,*,weight_basis,reference_basis):
    """Grade against a fixed ordered list of *point* prototypes in original units.

    Both samples and references use the same prespecified per-criterion scale.
    No dependence on the observed cohort. Compare weighted absolute vs squared
    error. For a Cartesian measurement box find the exact worst pairwise margin
    and a witness, not a probability or an asserted change of official grade.
    Regulatory limits, censoring and veto rules require a separate model.
    """
    _name(weight_basis,"weight_basis")
    _name(reference_basis,"reference_basis")
    names=[_name(c["name"],"criterion") for c in criteria]
    units=[_name(c["unit"],"unit") for c in criteria]
    if (not names or len(set(names))!=len(names) or len(levels)<2 or not observations
            or any(set(c)!={"name","unit","scale","weight"} for c in criteria)):
        raise ValueError("Specify distinct criteria, shared units, scales, weights and at least two point levels")
    w=[_number(c["weight"]) for c in criteria]
    scales=[_number(c["scale"]) for c in criteria]
    if min(scales)<=0 or min(w)<=0:
        raise ValueError("Give strictly positive scales and weights")
    weights=[v/sum(w) for v in w]

    def row(r,allowed):
        if set(r)-allowed or len(r["values"])!=len(names):
            raise ValueError("Use only point values in criterion order with an id and optional measurement half_width")
        return _name(r["id"],"id"),list(map(_number,r["values"]))

    standards=[row(e,{"id","values"}) for e in levels]
    if (len(set(a for a,_ in standards))!=len(standards) or
            len(set(tuple(z) for _,z in standards))!=len(standards)):
        raise ValueError("Duplicate level or prototype")
    for col in zip(*(z for _,z in standards)):
        if not (all(a<=b for a,b in zip(col,col[1:])) or all(a>=b for a,b in zip(col,col[1:]))):
            raise ValueError("Expect monotone columns in ordered levels; document a different similarity model")
    def distance(x,power):
        return {name:sum(h*(abs(v-b)/s)**power for v,b,h,s in zip(x,z,weights,scales))
                for name,z in standards}

    def rule(x,e,power):
        prices=distance(x,power)
        winners=[a for a,p in prices.items() if p==min(prices.values())]
        check=[]
        if len(winners)==1:
            name=winners[0]
            origin=dict(standards)[name]
            for other,pt in standards:
                if name==other:
                    continue
                def cell(i):
                    l,r=x[i]-e[i],x[i]+e[i]
                    # Squared-distance difference is affine. For L1, both
                    # breakpoints plus endpoints exhaust the pieces.
                    options = [l,r]+[v for v in (pt[i],origin[i]) if l<v<r]
                    return min(options,key=lambda v:abs(v-pt[i])**power-abs(v-origin[i])**power)
                witness=[cell(i) for i in range(len(x))]
                after=distance(witness,power)
                margin=after[other]-after[name]
                check.append(dict(other=other,min_margin=str(margin),threatens_unique=margin<=0,
                                  witness=list(map(str,witness)) if margin<=0 else None))
        return dict(winners=winners,distances={a:str(v) for a,v in prices.items()},pairwise=check,
                    unique_throughout=len(winners)==1 and not any(t["threatens_unique"] for t in check))

    result = {}
    for obs in observations:
        name,x=row(obs,{"id","values","half_width"})
        e=list(map(_number,obs.get("half_width",[0]*len(names))))
        if name in result or len(e)!=len(x) or min(e)<0:
            raise ValueError("Check observation ids and nonnegative measurement half_width")
        a,b=rule(x,e,1),rule(x,e,2)
        result[name]=dict(absolute=a,squared=b,metric_sensitive=a["winners"]!=b["winners"],
                          outside_columns=[k for k,v,col in zip(names,x,zip(*(z for _,z in standards)))
                                           if not min(col)<=v<=max(col)])
    return dict(criteria=names,units=units,scales=list(map(str,scales)),weights=list(map(str,weights)),
                observations=result,weight_basis=weight_basis,reference_basis=reference_basis,
                scope="Ordered point prototypes only. Both metrics weight the loss, not coordinates. "
                      "Margins are exact for independent interval perturbations. Agreement of metrics "
                      "does not validate the reference, scale or measurement model.")


def rating_tree(grades, tree, *, basis, rule, weight_basis):
    """Hierarchical evaluation of shares or membership values, reported as rationals.

    Leaves have name, source and values (same grade order). Each branch has
    name, weights, children. Weights at each level must sum to one. Independent
    memberships need not sum to one. Weighted sums preserve normalized shares,
    max-min composition does not. Membership is not event probability.
    """
    if (basis not in ("shares","membership") or rule not in ("weighted_sum","max_min")
            or not isinstance(grades,(list,tuple)) or len(grades)<2):
        raise ValueError("Specify the grade axis, rating definition and rule")
    grades=[_name(x,"grade") for x in grades]
    if len(set(grades))!=len(grades):
        raise ValueError("Duplicate grade")
    _name(weight_basis,"weight_basis")
    seen=set()
    rows=[]
    sources={}
    def visit(node,depth,mass):
        if not isinstance(node,dict) or depth>12 or len(seen)>500:
            raise ValueError("Use a bounded hierarchy of named records")
        label=_name(node["name"],"factor")
        if label in seen:
            raise ValueError("Check for a reused factor or a cycle")
        seen.add(label)
        if "values" in node:
            if set(node)!={"name","source","values"}:
                raise ValueError("A leaf needs raw values and the source")
            sources.setdefault(_name(node["source"],"source"),[]).append(label)
            values=list(map(_number,node["values"]))
            if len(values)!=len(grades) or not all(0<=t<=1 for t in values):
                raise ValueError("Membership requires one value in [0,1] per grade")
            if basis=="shares" and sum(values)!=1:
                raise ValueError(f"{label}: incomplete or rounded shares. Recover counts before aggregation")
        else:
            if set(node)!={"name","weights","children"}:
                raise ValueError("A branch needs a weight vector and child records")
            w=list(map(_number,node["weights"]))
            if len(w)!=len(node["children"]) or sum(w)!=1 or min(w)<0:
                raise ValueError(f"{label}: weights must be nonnegative and sum to one")
            child=[visit(row,depth+1,mass*t) for row,t in zip(node["children"],w)]
            def combine(col):
                if rule=="weighted_sum":
                    return sum(a*b for a,b in zip(w,col))
                return max(min(a,b) for a,b in zip(w,col))
            values=[combine(col) for col in zip(*child)]
        winners=[g for g,v in zip(grades,values) if v==max(values)]
        rows.append(dict(factor=label,values=list(map(str,values)),level=depth,
                         effective_weight=str(mass) if rule=="weighted_sum" else None,
                         total=str(sum(values)),tied_max=winners))
        return values
    if not isinstance(tree,dict) or "children" not in tree:
        raise ValueError("A nonempty hierarchy is required")
    visit(tree,0,F(1))
    return dict(grades=grades,basis=basis,rule=rule,weight_basis=weight_basis,nodes=rows,
                final=rows[-1],shared_sources={s:v for s,v in sources.items() if len(v)>1},
                scope="Exact aggregation of supplied inputs only. No causal, probability or fairness conclusion.")

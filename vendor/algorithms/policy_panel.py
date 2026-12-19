"""Unadjusted changes in balanced absorbing-treatment panels.

Each cell is the difference of the two within-unit mean changes since the
cohort's last clean pre-period. No already-exposed units serve as controls.
Calendar periods are labels. Event times count observed waves, not years.
"""
from __future__ import annotations

import math


def _panel(outcomes, exposed, units, periods):
    import numpy as np
    ids=list(units)
    if (not ids or any(not isinstance(u,str) or not u.strip() or u!=u.strip() for u in ids)
            or len(set(ids))!=len(ids)):
        raise ValueError("Unique nonempty unit labels required")
    waves=list(periods)
    if (len(waves)<2 or any(type(t) is not int for t in waves) or sorted(set(waves))!=waves):
        raise ValueError("Declare strictly increasing integer period labels")
    z=np.asarray(exposed)
    y=np.asarray(outcomes)
    if (z.shape!=y.shape or z.shape!=(len(ids),len(waves)) or z.dtype.kind not in "bifu"
            or y.dtype.kind not in "ifu" or not np.isfinite(y).all() or not np.isin(z,[0,1]).all()):
        raise ValueError("Require aligned rectangular finite outcomes and binary exposure")
    z=z.astype(bool)
    if np.any(z[:,:-1] & ~z[:,1:]):
        raise ValueError("Reversal violates absorbing exposure")
    if y.dtype.kind in "iu" and (y.max()>2**53 or y.min()<-(2**53)):
        raise ValueError("Recenter large integer outcomes before floating-point differencing")
    groups=np.where(z.any(axis=1),z.argmax(axis=1),len(waves))
    if not z.any():
        raise ValueError("No treated cohort")
    return y.astype(float),groups,waves


def _error(scores, groups, included):
    # Condition on adoption dates and stratum counts. Center the sum of each
    # independent unit's contributions within its own adoption stratum. This
    # preserves covariance from shared controls and repeated measurements.
    import numpy as np
    variance=0.
    for g in included:
        s=scores[groups==g]
        if len(s)<2:
            return None
        variance += float(np.var(s,ddof=1)*len(s))
    return math.sqrt(variance)


def group_time(outcomes, exposed, units, periods, *, events, controls, anticipation,
               independent_units, outcome_unit):
    """Group × time contrasts, pre-period placebos and constant-composition aggregates.

    Input rows follow units, columns follow periods, including untreated periods.
    Exposure must start at the first treated wave and stay on thereafter. Assume
    complete follow-up, no interference, no anticipation beyond the declared
    window, and common counterfactual changes relative to the eligible controls.
    Never-exposed means untreated throughout observation with no anticipation
    from beyond the panel. These restrictions need external justification.

    Optional standard errors condition on observed cohort sizes and independent
    units within adoption strata. No adjustment for common shocks across units,
    few clusters, joint inference, attrition, covariates or endogenous timing.
    """
    import numpy as np
    y,group,waves=_panel(outcomes,exposed,units,periods)
    n,T=y.shape
    if (controls not in ("never","not_yet") or type(anticipation) is not int or not 0<=anticipation<T
            or not isinstance(independent_units,bool) or not isinstance(outcome_unit,str)
            or not outcome_unit.strip()):
        raise ValueError("Specify controls, anticipation in waves, sampling design and response unit")
    horizons=list(events)
    if (not horizons or any(type(e) is not int or abs(e)>=T for e in horizons)
            or len(set(horizons))!=len(horizons) or max(horizons)<0):
        raise ValueError("Request distinct wave offsets including at least one post-period")
    strata=sorted(set(map(int,group)))
    treated=[g for g in strata if g!=T]
    counts={g:int((group==g).sum()) for g in strata}
    if len(horizons)*len(treated)>20000:
        raise ValueError("Narrow the event window for a transparent support audit")
    base_offset=-1-anticipation
    cells=[]
    supported={e:set() for e in horizons}
    design={}
    by_event={}
    for g in treated:
        ref=g+base_offset
        for e in sorted(horizons):
            t=g+e
            record=dict(cohort=waves[g],event=e,n=counts[g],time=waves[t] if 0<=t<T else None,
                        base=waves[ref] if ref>=0 else None,estimate=None,se=None)
            cells.append(record)
            if ref<0:
                record.update(status="no_clean_base")
                continue
            if not 0<=t<T:
                record.update(status="outside_panel")
                continue
            if base_offset<=e<0:
                record.update(status="reference" if e==base_offset else "anticipation_window")
                continue
            eligible=[h for h in strata if h!=g and (h==T or
                      (controls=="not_yet" and h>max(t,ref)+anticipation))]
            m=sum(counts[h] for h in eligible)
            record.update(control_n=m,control_mix=[dict(first=waves[h] if h<T else None,n=counts[h])
                                                  for h in eligible])
            if not m:
                record.update(status="no_eligible_controls")
                continue
            delta=y[:,t]-y[:,ref]
            take=group==g
            compare=np.isin(group,eligible)
            own=float(delta[take].mean())
            net=float(delta[compare].mean())
            value=own-net
            se=None
            if independent_units:
                scores=delta*(take/counts[g]-compare/m)
                se=_error(scores,group,[g,*eligible])
            record.update(status="post" if e>=0 else "placebo",estimate=value,se=se,
                          observed_change=own,control_change=net)
            supported[e].add(g)
            design[g,e]=(t,ref,eligible,m)
            by_event[g,e]=value

    # Never silently change the cohort mix across a stated comparison window.
    targets=[e for e in horizons if e>=0 or e<base_offset]
    common=set.intersection(*(supported[e] for e in targets))

    def aggregate(e, selected):
        G=sorted(selected)
        size=sum(counts[g] for g in G)
        if not size:
            return dict(event=e,estimate=None,se=None,represented=0,weights=[])
        est=math.fsum(by_event[g,e]*counts[g]/size for g in G)
        se=None
        if independent_units:
            scores=np.zeros(n)
            strata_used=set()
            for g in G:
                t,ref,eligible,m=design[g,e]
                strata_used.update([g,*eligible])
                coeff=(group==g)/size-(np.isin(group,eligible)/m)*(counts[g]/size)
                scores+=(y[:,t]-y[:,ref])*coeff
            se=_error(scores,group,strata_used)
        return dict(event=e,estimate=est,se=se,represented=size,
                    weights=[dict(cohort=waves[g],weight=counts[g]/size) for g in G])

    all_events=[aggregate(e,supported[e]) for e in sorted(targets)]
    balanced=[aggregate(e,common) for e in sorted(targets)]
    for r in cells+all_events+balanced:
        if any(isinstance(v,float) and not math.isfinite(v) for v in r.values()):
            raise ValueError("Nonfinite result, recenter and rescale outcomes")
    return dict(cells=cells,available=all_events,balanced=balanced,common_cohorts=[waves[g] for g in sorted(common)],
                event_scale="observed waves",outcome_unit=outcome_unit,comparison=controls,
                baseline_offset=base_offset,total_treated=sum(counts[g] for g in treated),
                supported_post_cells=sum(len(v) for e,v in supported.items() if e>=0),
                uncertainty=("Independent units conditional on cohort sizes. A singleton stratum prevents estimation."
                             if independent_units else "No unit-independence claim; no standard errors."),
                scope="Unadjusted contrasts. Pre-period contrasts do not establish parallel counterfactual changes. "
                      "Unobserved post-panel anticipation, interference, reversals or composition changes require a new design.")

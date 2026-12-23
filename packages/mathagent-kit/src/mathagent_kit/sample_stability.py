"""Paired leave-one-unit-out checks on the original evaluation metric.

Deletion here changes the evaluation set only, never the fitted models. Units
represent common shocks, sites, subjects or batches. They need not be the
blocks inside which exchanging a measurement makes sense. No iid or
randomization assumptions are made and this is not a significance test.
"""
from __future__ import annotations

import math
from collections import defaultdict

from . import evidence as ev


def _labels(xs,n):
    if not isinstance(xs,list) or len(xs)!=n:
        raise ValueError("逐样本登记独立删除的分组，不能删去重复对象的部分记录。")
    if any(ev._string(x,"unit")!=x for x in xs):
        raise ValueError("单元编号不能带首尾空白。")
    return xs


def check_units(clock):
    """The unit split is optional. Without it interpret only case influence."""
    units=clock.get("sampling_units")
    if "sampling_units" not in clock:
        return
    ev._only(units,{"train","test","basis","require_stability"})
    ev._string(units["basis"],"basis")
    fit=_labels(units["train"],len(clock["train_ids"]))
    test=_labels(units["test"],len(clock["test_ids"]))
    if set(fit)&set(test):
        raise ValueError("训练和评价重复使用同一保留单元。不能声称对独立对象的迁移。")
    if type(units["require_stability"]) is not bool:
        raise ValueError("明确逐组删除后是否仍须达到最低增益。")


def _merge(a,b):
    if not a or not b:
        return a or b
    n1,m1,v1=a
    n2,m2,v2=b
    n=n1+n2
    d=m2-m1
    return n,m1+d*(n2/n),math.fsum([v1,v2,d*d*(n1*n2/n)])


def _without(items,combine):
    """Exclusive prefix/suffix scan. Never subtract a large deletion."""
    left=[None]
    for item in items:
        left.append(combine(left[-1],item))
    right=None
    for i in reversed(range(len(items))):
        yield i,combine(left[i],right)
        right=combine(items[i],right)


def _sum_except(values,groups):
    # Accumulate binary floats exactly, including signed objective values.
    # Otherwise a single outlier can eliminate all other units by cancellation.
    num_exp=[v.as_integer_ratio() for v in values]
    den=max(d for _,d in num_exp)
    x=[p*(den//d) for p,d in num_exp]
    sums=[sum(x[i] for i in g) for g in groups]
    total=sum(sums)
    return [(total-a)/den for a in sums]


def _scores(v,key,groups,metric):
    if v.get("mode")=="aggregate":
        values=v["values"][key]
        reduction=v["reduction"]
        if reduction in ("min","max"):
            op=min if reduction=="min" else max
            partial=[op(values[j] for j in g) for g in groups]
            extrema=sorted(partial,reverse=reduction=="max")
            return [extrema[1] if value==extrema[0] else extrema[0] for value in partial]
        loss=values
    else:
        y=v["actual"]
        e=[a-b for a,b in zip(y,v["predictions"][key])]
        if metric=="accuracy":
            loss=[int(x==0) for x in e]
        elif metric=="mae":
            loss=list(map(abs,e))
        else:
            loss=[x*x for x in e]
        reduction=metric
    sizes=[len(loss)-len(g) for g in groups]
    totals=_sum_except(loss,groups)
    if reduction=="sum":
        return totals
    if reduction=="r2":
        # Stable second moments. Center before the scan for large offsets.
        centered=[float(x-y[0]) for x in y]
        stats=[]
        for g in groups:
            mean=math.fsum(centered[j] for j in g)/len(g)
            stats.append((len(g),mean,math.fsum((centered[j]-mean)**2 for j in g)))
        result=[None]*len(groups)
        for i,(_,_,denom) in _without(stats,_merge):
            if denom>0:
                result[i]=1-totals[i]/denom
        return result
    means=[s/n for s,n in zip(totals,sizes)]
    return list(map(math.sqrt,means)) if reduction=="rmse" else means


def influence(clock,v,metric,lower,target,references,minimum):
    """Find the strongest rival anew after each unit deletion."""
    plan=clock.get("sampling_units")
    labels=plan["test"] if plan else list(map(str,v["test_ids"]))
    rows=defaultdict(list)
    for i,k in enumerate(labels):
        rows[k].append(i)
    info=dict(unit="sampling_unit" if plan else "row",count=len(rows),required=bool(plan and plan["require_stability"]),
              basis=plan["basis"] if plan else "未声明相互独立的批次。只测逐行影响。",
              scope="固定预测，逐单元重算原指标和最强对手。不能替代独立重训或置信区间。")
    if len(rows)<2 or not references:
        return dict(info,assessable=False,stable=False,reason="没有可比较的其余单元或可行对照。")
    labels=list(rows)
    groups=list(rows.values())
    rivals={r:_scores(v,r,groups,metric) for r in sorted(references)}
    chosen=_scores(v,target,groups,metric)
    gain=[]
    missing=[]
    sign=1 if lower else -1
    for i,u in enumerate(labels):
        if chosen[i] is None or any(a[i] is None for a in rivals.values()):
            missing.append(u)
            continue
        other=min(rivals,key=lambda r:sign*rivals[r][i])
        margin=ev._number(sign*(rivals[other][i]-chosen[i]),"leave_unit_out")
        gain.append((margin,u,other,len(groups[i])))
    if gain:
        worst,u,other,n=min(gain)
        info.update(worst_omitted=u,omitted_rows=n,worst_rival=other,minimum_gain=worst,
                    tied_or_lost=sum(d<=0 for d,*_ in gain),below_floor=sum(d<minimum and
                        not math.isclose(d,minimum,rel_tol=1e-12) for d,*_ in gain))
    return dict(info,assessable=not missing,undefined=len(missing),first_undefined=next(iter(missing),None),
                stable=not missing and not info["tied_or_lost"] and not info["below_floor"])

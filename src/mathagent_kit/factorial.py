"""Matched factorial replay. Attribute an observed gap and expose conditional reversals."""
from __future__ import annotations

from itertools import combinations, product
import math
from statistics import fmean


def example():
    return {"kind":"factorial_replay", "factors":["update_rate","forecast_quality"],
            "metric":"cost","lower_is_better":True,
            "runs":[{"mask":mask,"case_ids":["weekday","peak"],"values":values}
                    for mask,values in (("00",[120,180]), ("10",[110,160]),
                                        ("01",[80,120]), ("11",[82,124]))]}


def _names(value):
    return (isinstance(value,list) and all(isinstance(v,str) and v.strip() and v==v.strip() for v in value)
            and len(set(value))==len(value))


def check(data):
    factors=data["factors"]
    runs=data["runs"]
    if not _names(factors) or not 2<=len(factors)<=8:
        raise ValueError("需指定 2 至 8 个不同因素。")
    metric=data["metric"]
    lower=data["lower_is_better"]
    if not isinstance(metric,str) or not metric.strip() or type(lower) is not bool:
        raise ValueError("请明确指标及优劣方向。")
    n=len(factors)
    masks={"".join(m) for m in product("01",repeat=n)}
    if not isinstance(runs,list) or len(runs)!=len(masks):
        raise ValueError("必须运行每个因素开关组合，缺少组合时不可将差额归因于单一因素。")
    ids=None
    values={}
    for row in runs:
        mask=row["mask"]
        cases=row["case_ids"]
        arr=row["values"]
        if not isinstance(mask,str) or mask not in masks or mask in values:
            raise ValueError("组合编号重复或非法。")
        if (not _names(cases) or not cases or (ids is not None and cases!=ids)
                or not isinstance(arr,list) or len(arr)!=len(cases)
                or any(type(x) not in (float,int) or not math.isfinite(x) for x in arr)):
            raise ValueError("所有组合必须具有完全相同的有序案例编号与逐例有限值。")
        ids=cases
        values[mask]=arr
    means={m:fmean(v) for m,v in values.items()}
    sign=-1 if lower else 1
    contributions={}
    reverse=[]
    warnings=[]
    for k,name in enumerate(factors):
        changes=[]
        for start in sorted(m for m in masks if m[k]=="0"):
            end=start[:k]+"1"+start[k+1:]
            # Average over orders of introducing factors (Shapley weighting).
            weight=1/(n*math.comb(n-1,start.count("1")))
            delta=sign*(means[end]-means[start])
            changes.append((weight,delta,start))
        best=max(changes,key=lambda x:x[1])
        worst=min(changes,key=lambda x:x[1])
        if worst[1]<0<best[1]:
            reverse.append(name)
        contributions[name]=dict(attributed_gain=math.fsum(w*d for w,d,_ in changes),
                                 independently=sign*(means["0"*k+"1"+"0"*(n-k-1)]-means["0"*n]),
                                 worst_gain=worst[1],worst_context=worst[2],best_gain=best[1],
                                 best_context=best[2])
    total_gain=sign*(means["1"*n]-means["0"*n])
    attributed=math.fsum(x["attributed_gain"] for x in contributions.values())
    if not math.isclose(total_gain,attributed,rel_tol=1e-9,abs_tol=1e-10):
        raise ValueError("数值尺度不足以稳定分解差额，请检查单位和精度。")
    interactions=[]
    for a,b in combinations(range(n),2):
        diffs=[]
        for start in sorted(m for m in masks if m[a]==m[b]=="0"):
            def val(x,y):
                key=list(start)
                key[a],key[b]=x,y
                return means["".join(key)]
            diffs.append(sign*(val("1","1")-val("1","0")-val("0","1")+val("0","0")))
        interactions.append(dict(factors=[factors[a],factors[b]],average=fmean(diffs),
                                 minimum=min(diffs),maximum=max(diffs)))
    delta=[sign*(b-a) for a,b in zip(values["0"*n],values["1"*n])]
    if reverse:
        warnings.append("下列因素的增益随其他因素取值而反转，须报告适用条件："+"、".join(reverse))
    if min(delta)<0:
        warnings.append("存在联合改动后表现更差的案例。")
    if len(ids)<2:
        warnings.append("仅一个实例，无法推断跨场景稳定性。")
    return dict(ok=True,kind=data["kind"],metric=metric,case_count=len(ids),means=means,
                total_gain=total_gain,contributions=contributions,interactions=interactions,
                reversed_factors=reverse,worst_case=ids[delta.index(min(delta))],worst_gain=min(delta),
                warnings=warnings,scope="按相同案例和所给开关组合进行等权分解。需另核原始脚本、信息可用性和其他固定条件，不能推断因果或统计显著性。")

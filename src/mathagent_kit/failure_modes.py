"""Falsifiable directions from calibration data only.

Screens are exploratory. A discrepancy suggests an intervention and a way
to disprove it. It never supplies causal identification, a p-value or a
claim of novelty. A held-out trial is a separate task.
"""
from __future__ import annotations

import math

from . import evidence as ev

# Symptom, a change in the law or estimand, cheap independent refutation.
DIRECTIONS = {
    "periodic": ("同一相位反复偏离", "在驱动中加入 a cos(2πt/T) + b sin(2πt/T)，与季节朴素及趋势项比较。",
                 "将窗口推迟完整周期，检查相位和幅度是否保持。"),
    "heterogeneity": ("全局误差掩盖组间差异", "令组截距部分汇聚，比较 τ=0 与分组估计。样本不足时回退总体系数。",
                      "留出整批对象，检查组别是否只是数据来源的替身。"),
    "moving_boundary": ("相同位置在不同边界速度下误差不同", "对相对边界速度写通量或动态容量约束，再检查总体收支。",
                        "冻结边界或令相对速度归零，核旧解及两侧极限。"),
    "coupling": ("单项叠加漏掉联合作用", "先无量纲化，再检验 k·u·v 交互或由定律约束参数组合。",
                 "固定一个因子交叉改变另一个，核对预测梯度和设计秩。"),
    "tail": ("平均误差掩盖不可承受的尾部", "在相同动作集下对照条件分位数或最差 α 质量的平均损失。",
             "保留交界处的分数质量。重新抽取整批冲击，检查尾损与均值代价。"),
    "tradeoff": ("可行方案间存在真实目标交换", "保持可行集不变，沿 ε 约束扫描两种目标，先保留未被支配方案。",
                 "逐点复算原约束，改变偏好并查被遗漏的非凸前沿。"),
    "lag": ("当前驱动不足以解释延迟响应", "在已有同期项之外加入可用的 u(t−τ) 或潜在状态，标明发布与响应时刻。",
            "用相同发布历史滚动比较，打乱可交换的对齐关系。"),
    "indistinguishable": ("多个解释给出近似相同的观测", "先改用可识别参数组合，在竞争解释差异最大的工况补测。",
                          "新工况若仍落在测量噪声内，保留等价类。"),
}


def guide():
    return {k:dict(symptom=s,intervention=i,falsifier=f) for k,(s,i,f) in DIRECTIONS.items()}


def _values(a,n):
    import numpy as np
    return np.asarray(ev._series(a,n),dtype=float)


def _ticks(v,p,n,regular=False):
    import numpy as np
    if v.get("chronological") is not True:
        raise ValueError("时间结构须先登记 chronological 和有序编号。")
    t=_values(p["ticks"],n)
    dt=np.diff(t)
    if not len(dt) or not np.all(dt>0):
        raise ValueError("请声明严格递增的实际观测时刻。")
    if regular and not np.allclose(dt,dt[0],rtol=1e-8,atol=0.):
        raise ValueError("等间距周期和离散时滞探针不能直接作用于不规则时刻。")
    return t


def _crossfit(residual, base, extra):
    """One forward split within calibration. All nuisance fits use the first part."""
    import numpy as np
    n=len(residual)
    cut=(2*n)//3
    if n-cut<3 or cut<len(base)+len(extra)+2:
        return dict(identified=False,reason="早期估计或后段复核的自由度不足。")
    losses=[]
    norms=[]
    for cols in (base,base+extra):
        X=np.column_stack([np.ones(n),*cols])
        scales=np.linalg.norm(X[:cut],axis=0)
        if not np.isfinite(X).all() or not np.isfinite(scales).all() or np.any(scales==0):
            return dict(identified=False,reason="开发前段缺乏变异或量纲溢出。")
        M=X/scales
        beta,_,rank,s=np.linalg.lstsq(M[:cut],residual[:cut],rcond=None)
        if rank<len(scales) or s[-1]/s[0]<1e-9:
            return dict(identified=False,reason="新增列与已有信息近似重合，先增加独立激励。")
        norms.append(float(s[0]/s[-1]))
        errors=residual[cut:]-M[cut:]@beta
        losses.append(float(np.sqrt(np.mean(errors**2))))
    return dict(identified=True,n_fit=cut,n_check=n-cut,base_rmse=losses[0],augmented_rmse=losses[1],
                normalized_condition=norms,increment=losses[0]-losses[1],scale="calibration_rmse")


def _residual(v,run,metric,kind,p,n):
    import numpy as np
    if v.get("mode","heldout")!="heldout" or metric=="accuracy":
        raise ValueError("此探针须有连续响应的观测值与开发段外推预测。")
    residual=_values(v["actual"],n)-_values(v["predictions"][run],n)
    if kind=="periodic":
        _ticks(v,p,n,True)
        period=p["period"]
        if type(period) is not int or period<2 or n<3*period:
            raise ValueError("选择至少两个观测间隔的周期，并覆盖三个完整周期。")
        a=2*np.pi*np.arange(n)/period
        extra=[np.cos(a)] if period==2 else [np.cos(a),np.sin(a)]
        return _crossfit(residual,[np.arange(n)],extra)
    if kind=="heterogeneity":
        groups=p["groups"]
        if not isinstance(groups,list) or len(groups)!=n or any(not isinstance(g,str) or not g.strip() for g in groups):
            raise ValueError("逐行给出分组。")
        labels=sorted(set(groups))
        if not 2<=len(labels)<=40:
            raise ValueError("请为可比的有限组别单独检查。")
        cut=2*n//3
        if any(min(groups[:cut].count(g),groups[cut:].count(g))<2 for g in labels):
            return dict(identified=False,reason="各组在早期和复核段都应有重复观测。")
        return _crossfit(residual,[],[np.asarray(groups)==g for g in labels[1:]])
    if kind=="coupling":
        u,z=(_values(p[k],n) for k in ("left","right"))
        return _crossfit(residual,[u,z],[u*z])
    if kind=="moving_boundary":
        t=_ticks(v,p,n)
        x=_values(p["boundary"],n)
        speed=np.diff(x)/np.diff(t)
        return _crossfit(residual[1:],[x[1:]],[speed])
    if kind=="lag":
        t=_ticks(v,p,n,True)
        source,available=_values(p["signal"],n),_values(p["released"],n)
        lag=p["steps"]
        if type(lag) is not int or not 1<=lag<n or np.any(available>t):
            raise ValueError("时滞须为正整数，且同期参照不能提前看见未来驱动。")
        return _crossfit(residual[lag:],[source[lag:]],[source[:-lag]])
    raise ValueError("未知残差结构。")


def _tail(v,run,metric,lower,p,n):
    mass=ev._number(p["mass"],"mass")
    threshold=ev._number(p["allowable_loss"],"allowable_loss")
    if not 0<mass<1 or mass*n<1:
        raise ValueError("尾部至少覆盖一个观测，且应小于总体。")
    if v.get("mode")=="aggregate":
        if not lower:
            raise ValueError("声明损失并使用最小化方向。")
        losses=ev._series(v["values"][run],n)
        scale="loss"
    else:
        if metric=="accuracy":
            raise ValueError("请逐例定义错误决策代价后再核尾部。")
        losses=[abs(a-b) for a,b in zip(v["actual"],v["predictions"][run])]
        scale="absolute_error"
    # Integrate the upper empirical quantile function, including a partial atom.
    tail=math.fsum(x*max(0,min(1,mass*n-i)) for i,x in enumerate(sorted(losses,reverse=True)))/(mass*n)
    return dict(identified=True,tail=tail,mean=math.fsum(losses)/n,scale=scale,increment=tail-threshold)


def _tradeoff(v,run,lower,p,n):
    if v.get("mode")!="aggregate" or type(p["lower_second"]) is not bool:
        raise ValueError("双目标准则需给出同一批实际方案的两个代价及方向。")
    a=ev._series(v["values"][run],n)
    b=ev._series(p["second"],n)
    flags=p["feasible"]
    if not isinstance(flags,list) or len(flags)!=n or any(type(f) is not bool for f in flags):
        raise ValueError("逐方案用布尔值记录可行性。")
    z=sorted((x if lower else -x,y if p["lower_second"] else -y,i)
             for i,(x,y,ok) in enumerate(zip(a,b,flags)) if ok)
    front=[]
    for x,y,i in z:
        if not front or y<front[-1][1]:
            front.append((x,y,i))
    if len(front)<2:
        return dict(identified=False,reason="已给可行集没有两个目标互有牺牲的有效点。")
    x,y,_=front[0]
    u,w,_=front[-1]
    return dict(identified=True,efficient_ids=[v["test_ids"][i] for _,_,i in front],
                exchange=[u-x,y-w],increment=u-x,scale="first_objective")


def _equivalent(v,run,p,n):
    if v.get("mode","heldout")!="heldout":
        raise ValueError("等价性检查须比较两套解释的逐例预测。")
    other=ev._string(p["other"],"other")
    a,b=(ev._series(v["predictions"][k],n) for k in (run,other))
    m=ev._number(p["resolution"],"resolution")
    ids=ev._sample_ids(p["locations"],"locations")
    if m<=0 or run==other or set(ids)&set(map(str,v["test_ids"]+v["train_ids"])):
        raise ValueError("需要两套解释，正的测量分辨率以及未使用的新条件。")
    u,w=(ev._series(p[k],len(ids)) for k in ("first","second"))
    distance=max(abs(x-y) for x,y in zip(a,b))
    if distance>m:
        return dict(identified=False,reason="现有观测尺度下已经能区分两组预测。",max_current_difference=distance)
    future=[abs(x-y) for x,y in zip(u,w)]
    return dict(identified=True,max_current_difference=distance,new_condition=ids[future.index(max(future))],
                increment=max(future)-m,scale="difference_above_resolution")


_FIELDS=dict(periodic="ticks period",heterogeneity="groups",coupling="left right",
             moving_boundary="ticks boundary",lag="ticks signal released steps",tail="mass allowable_loss",
             tradeoff="second lower_second feasible",indistinguishable="other resolution locations first second")


def scan(v,run,metric,lower,probes):
    """Input baseline predictions have already been checked by _verify_values."""
    if (not isinstance(probes,dict) or set(probes)!={"test_ids","items"}
            or ev._sample_ids(probes["test_ids"],"test_ids")!=ev._sample_ids(v["test_ids"],"test_ids")
            or not isinstance(probes["items"],list) or not 1<=len(probes["items"])<=40):
        raise ValueError("校准探针须绑定同序 test_ids，并提交 1 至 40 个明确检验。")
    out=[]
    for p in probes["items"]:
        if not isinstance(p,dict) or p.get("kind") not in DIRECTIONS:
            raise ValueError("未知诊断。")
        kind=p["kind"]
        if set(p)!={"kind","minimum",*_FIELDS[kind].split()}:
            raise ValueError(f"请提供 kind、minimum 及 {_FIELDS[kind]}。")
        minimum=ev._number(p["minimum"],"minimum")
        if minimum<0:
            raise ValueError("开发段最小可辨差异应非负。")
        n=len(v["test_ids"])
        if kind=="indistinguishable":
            d=_equivalent(v,run,p,n)
        elif kind=="tradeoff":
            d=_tradeoff(v,run,lower,p,n)
        elif kind=="tail":
            d=_tail(v,run,metric,lower,p,n)
        else:
            d=_residual(v,run,metric,kind,p,n)
        if d["identified"]:
            for key,val in d.items():
                if isinstance(val,float):
                    ev._number(val,key)
        delta=d.get("increment",0)
        floor=1e-12*max(abs(d.get("base_rmse",0)),abs(d.get("augmented_rmse",0)))
        active=d["identified"] and delta>max(0,floor) and delta>=minimum
        out.append(dict(kind=kind,minimum=minimum,measurement=d,explore=active,
                        **(guide()[kind] if active else {})))
    return dict(probes=out,explore=[i for i,d in enumerate(out) if d["explore"]],
                scope="仅为开发数据上的定向探查，保留所有尝试。尚未检验独立收益、因果性、显著性或首创性。")

def discover(v,run,metric,lower, *, inputs=None, names=None):
    """Unprompted suggestions. Use only an early segment for frequency search."""
    items=[]
    suggestions=[]
    if v.get("mode","heldout")=="heldout" and metric!="accuracy":
        import numpy as np
        ids=v["test_ids"]
        n=len(ids)
        if (v.get("chronological") and n>=12 and all(type(i) is int for i in ids)
                and len(set(b-a for a,b in zip(ids,ids[1:])))==1):
            early=2*n//3
            t=np.arange(early)
            y=np.asarray(v["actual"][:early])-np.asarray(v["predictions"][run][:early])
            trend=np.column_stack([np.ones(early),t])
            err=y-trend@np.linalg.lstsq(trend,y,rcond=None)[0]
            if np.linalg.norm(err)>max(np.linalg.norm(y),1e-300)*1e-10:
                amplitude=abs(np.fft.rfft(err))
                valid=np.arange(2,len(amplitude))
                j=int(valid[np.argmax(amplitude[valid])])
                period=round(early/j)
                if 2<=period<=n//3:
                    items.append(dict(kind="periodic",period=period,ticks=ids,minimum=0))
                    suggestions.append(dict(period=period,observations=early,
                        caution="按等间隔编号作周期线索。请核对真实采样时刻和缺期。"))
        if inputs is not None and names and n>=12:
            from itertools import combinations
            for i,j in combinations(range(len(names)),2):
                items.append(dict(kind="coupling",left=inputs[:,i].tolist(),right=inputs[:,j].tolist(),minimum=0))
                suggestions.append(dict(pair=[names[i],names[j]]))
    if not items:
        return dict(probes=[],explore=[],scope="未找到可直接检验的结构。按题意提供分组、边界、发布时刻或损失上限。")
    reply=scan(v,run,metric,lower,dict(test_ids=v["test_ids"],items=items))
    for r,context in zip(reply["probes"],suggestions):
        r["design"]=context
    return reply


def trace_component(probe,signals,terms,moved):
    """Trace the diagnosed variation into the proposed mathematical term.

    A failure of one signal cannot authorize testing an unrelated coefficient.
    More elaborate structural changes belong to the separately audited path.
    """
    import numpy as np
    kind=probe["kind"]
    move=set(moved)
    def match(xs,ys):
        return len(xs)==len(ys) and np.allclose(xs,ys,rtol=1e-10,atol=0)
    for i,t in enumerate(terms):
        a=t["feature"]
        if not move.intersection((a,t.get("other"))):
            continue
        v=signals[a]
        op=t["kind"]
        if kind=="coupling" and op in ("product","hinge_product"):
            w=signals[t["other"]]
            if any(match(v,probe[x]) and match(w,probe[y]) for x,y in (("left","right"),("right","left"))):
                return dict(kind=kind,term=i)
        elif kind=="periodic" and op in ("sin","cos"):
            dt=np.diff(v)
            if (len(dt) and dt[0]>0 and np.allclose(dt,dt[0],rtol=1e-8,atol=0) and
                    math.isclose(probe["period"]*dt[0],t["period"],rel_tol=1e-8)):
                return dict(kind=kind,term=i)
        elif kind=="lag":
            s=probe["steps"]
            if match(v[s:],probe["signal"][:-s]):
                return dict(kind=kind,term=i,initial_conditions=s)
        elif kind=="moving_boundary":
            velocity=np.diff(probe["boundary"])/np.diff(probe["ticks"])
            if match(v[1:],velocity):
                return dict(kind=kind,term=i,initial_conditions=1)
        elif kind=="heterogeneity":
            groups=probe["groups"]
            if any(match(v,[int(g==label) for g in groups]) for label in set(groups)):
                return dict(kind=kind,term=i)
    raise ValueError("新增项没有使用本次诊断识别的交互、组别、周期、滞后或边界速度。"
                     "检查实际信号及打乱列。风险、权衡或观测设计应另作结构验证。")

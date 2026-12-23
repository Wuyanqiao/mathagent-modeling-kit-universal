"""Independent, deterministic checks on observations and decision records.

An adverse result is still evidence. "ok" means the receipt can be recomputed,
while "limits" gives the reasons it cannot support an unqualified conclusion.
No model code from the workspace is imported or run.
"""
from __future__ import annotations

from math import ceil, floor, fsum, isclose
from bisect import bisect_right
from statistics import mean
from . import evidence as ev


def _series(p, *names):
    n = len(ev._sample_ids(p.get("ids"), "ids"))
    return [ev._series(p.get(k), n) for k in names]


def _name(p, key):
    return ev._string(p.get(key), key)


def _summary(p):
    x, = _series(p, "observed")
    stat = _name(p, "statistic")
    funcs = {"mean": mean, "sum": fsum, "min": min, "max": max}
    if stat not in funcs:
        raise ValueError("statistic 必须为 mean、sum、min 或 max。")
    value = funcs[stat](x)
    if not isclose(ev._number(p.get("reported"), "reported"), value, rel_tol=1e-10, abs_tol=1e-12):
        raise ValueError("报告值与原观测列复算不符。")
    return dict(n=len(x), statistic=stat, value=value, spread=max(x)-min(x),
                limitation="仅核对给定样本的汇总，不说明样本代表性或总体规律。")


def _zero(p):
    before, after, delta = _series(p, "before", "after", "change")
    tol = ev._number(p.get("atol", 0), "atol")
    if not 0 <= tol <= .01:
        raise ValueError("零变化绝对容差须在 0 到 0.01。")
    unchanged = [i for i, (a,b) in enumerate(zip(before, after)) if a == b]
    if not unchanged:
        raise ValueError("缺少两次输入完全一致的负对照。")
    broken = [str(p["ids"][i]) for i in unchanged if abs(delta[i]) > tol]
    return dict(unchanged=len(unchanged), violations=broken, max_abs=max(abs(delta[i]) for i in unchanged),
                limits=["nonzero_under_identity"] if broken else [],
                limitation="零变化对照只检验判据的一致性，无法估计真实场景误报率。")


def _support(p):
    treated, x, outcome = _series(p, "treated", "covariate", "outcome")
    if set(treated) != {0., 1.}:
        raise ValueError("共同支撑检验需要两个处理水平 0 和 1。")
    groups = [[i for i,t in enumerate(treated) if t==g] for g in (0,1)]
    low = max(min(x[i] for i in group) for group in groups)
    high = min(max(x[i] for i in group) for group in groups)
    common = [[i for i in group if low<=x[i]<=high] for group in groups]
    def diff(rows):
        if all(rows):
            return mean(outcome[i] for i in rows[1])-mean(outcome[i] for i in rows[0])
    limits = []
    if not all(common):
        limits.append("no_overlap")
    elif min(map(len, common)) < 2:
        limits.append("singleton_overlap")
    elif sum(map(len,common)) < len(x):
        limits.append("partial_overlap")
    return dict(bounds=[low,high] if low<=high else None, support_n=list(map(len,common)),
                raw_difference=diff(groups), overlap_difference=diff(common), limits=limits,
                limitation="一维重叠不能排除未观测混杂，也不构成因果证明。")


def _alerts(p):
    actual, predicted, radius = _series(p,"actual","predicted","radius")
    if min(radius)<0:
        raise ValueError("不确定区间不能使用负半径。")
    cutoffs = [ev._number(x,"cutoffs") for x in p["cutoffs"]]
    if not cutoffs or cutoffs != sorted(set(cutoffs)):
        raise ValueError("按递增顺序给出不重复分级切点。")
    test = ev._sample_ids(p["ids"], "ids")
    calibration = ev._sample_ids(p["calibration_ids"], "calibration_ids")
    if set(calibration) & set(test):
        raise ValueError("校准与测试样本重叠。")
    level = lambda x: bisect_right(cutoffs,x)
    missed = []
    covered = alerts = wrong = 0
    for key,a,b,r in zip(test,actual,predicted,radius):
        covered += abs(a-b) <= r
        alert = level(b-r) != level(b+r)
        alerts += alert
        if level(a) != level(b):
            wrong += 1
            if not alert:
                missed.append(key)
    nominal = ev._number(p.get("nominal"), "nominal")
    if not 0<nominal<1:
        raise ValueError("名义覆盖率必须在 (0,1) 内。")
    return dict(covered=covered, n=len(test), empirical=covered/len(test), nominal=nominal,
                alerts=alerts, wrong=wrong, missed=missed,
                missed_share=len(missed)/wrong if wrong else None,
                limits=["below_nominal"] if covered/len(test)<nominal else [],
                limitation="实测覆盖偏低需要检查分布漂移和不确定性，不据此断言校准算法错误。")


def _indicator(p):
    """Recompute effective influence and leave-one-indicator-out reversals."""
    ids = ev._sample_ids(p.get("ids"),"ids")
    weights = p["weights"]
    features = p["columns"]
    if not isinstance(weights,dict) or not weights or set(features)!=set(weights):
        raise ValueError("每项指标须有唯一名称和对应权重。")
    w = {k:ev._number(v,k) for k,v in weights.items()}
    if min(w.values()) < 0 or not isclose(fsum(w.values()), 1, abs_tol=1e-9):
        raise ValueError("权重必须非负且和为 1。")
    x = {k:ev._series(v,len(ids)) for k,v in features.items()}
    contributions = {k:w[k]*(max(v)-min(v)) for k,v in x.items()}
    def ranking(drop=None):
        vals = [fsum(w[k]*v[i] for k,v in x.items() if k!=drop) for i in range(len(ids))]
        maximum=max(vals)
        return vals,[key for key,val in zip(ids,vals) if isclose(val,maximum,abs_tol=1e-12)]
    values,winners = ranking()
    omitted = {k:ranking(k)[1] for k in w}
    inactive = [k for k,d in contributions.items() if not d and w[k]>0]
    duplicates = [[k,j] for k in x for j in x if k<j and x[k]==x[j]]
    limits = (["inactive_indicator"] if inactive else []) + (["duplicated_indicator"] if duplicates else [])
    if any(set(v)!=set(winners) for v in omitted.values()):
        limits.append("rank_changes_on_deletion")
    return dict(scores=values, winners=winners, omitted=omitted, effective_span=contributions,
                inactive=inactive, duplicates=duplicates, limits=limits,
                limitation="按提供的正向同尺度指标计算，仅核对样本内排序及其稳定性。")


def _allocation(p):
    """Envelope over all valid largest-remainder tie breaks. No factorial search."""
    demand, weight = _series(p, "demand", "weight")
    supply = p.get("supply")
    floor_rate = ev._number(p.get("floor_rate",0), "floor_rate")
    if min(demand)<0 or min(weight)<0 or not 0<=floor_rate<=1 or type(supply)!=int:
        raise ValueError("需求、权重须非负，保底率在 [0,1]，供给为整数。")
    need = list(map(ceil,demand))
    total = sum(need)
    if not 0<=supply<=total or total==0:
        raise ValueError("供给越界或无有效需求。")
    minima = [floor(floor_rate*d) for d in need]
    base = [(d*supply)//total for d in need]
    rest = [(d*supply)%total for d in need]
    if any(m>b for m,b in zip(minima,base)):
        raise ValueError("比例法初次取整不满足保底约束，须重建可行基准。")
    remaining = supply-sum(base)
    ranked = sorted(range(len(need)),key=lambda i:-rest[i])
    boundary = rest[ranked[remaining-1]] if remaining else total
    tied = [i for i in ranked if rest[i]==boundary]
    count = remaining-sum(v>boundary for v in rest)
    def loss(idx):
        return fsum((n-b-int(i in idx))*w for i,(n,b,w) in enumerate(zip(need,base,weight)))
    def chosen(reverse):
        return set(i for i,r in enumerate(rest) if r>boundary) | set(
            sorted(tied,key=weight.__getitem__,reverse=reverse)[:count])
    best,worst = loss(chosen(True)),loss(chosen(False))
    limits = []
    aggregate = ceil(fsum(demand))
    if total!=aggregate:
        limits.append("rounding_changes_total")
    if floor_rate>0 and not any(minima):
        limits.append("inactive_minima")
    if not isclose(best,worst):
        limits.append("tie_break_affects_gain")
    return dict(sum_of_ceilings=total, ceiling_of_sum=aggregate, lower_bounds=minima,
                tie_count=len(tied) if count<len(tied) else 0, shortfall_bounds=[best,worst], limits=limits,
                limitation="仅适用按单元上取整和最大余数比例基准；保底若约束该基准须另行求解。")


def _tie_envelope(spec, scores, sign):
    """Stress a frozen tie rule. Held-out values never participate in selection."""
    family = _name(spec, "action")
    rule = _name(spec, "selected")
    _name(spec, "rule")
    if family not in scores:
        raise ValueError("并列检验必须指向一个已登记的方案。")
    rows = spec.get("options")
    if not isinstance(rows,dict) or len(rows) < 2 or rule not in rows:
        raise ValueError("登记原先选定的规则和其余训练候选。")
    training = {}
    test = {}
    for key, row in rows.items():
        ev._string(key, "option")
        if not isinstance(row,dict):
            raise ValueError("每种规则给出训练和留出目标。")
        training[key] = sign * ev._number(row.get("fit"), "fit")
        test[key] = sign * ev._number(row.get("heldout"), "heldout")
    best = max(training.values())
    tied = [k for k,v in training.items() if isclose(v,best,rel_tol=1e-12,abs_tol=1e-12)]
    if rule not in tied or not isclose(test[rule],scores[family],rel_tol=1e-12,abs_tol=1e-12):
        raise ValueError("并列检验的已选规则与训练最优集或原始情景不符。")
    rival = max(v for k,v in scores.items() if k != family)
    margins = [test[k]-rival for k in tied]
    states = {"tie" if isclose(x,0,abs_tol=1e-12) else "win" if x>0 else "loss" for x in margins}
    return dict(action=family, selected=rule, optimal_count=len(tied), candidates=len(rows),
                advantage=[min(margins),max(margins)], ranking_sensitive=len(states)>1,
                scope="仅检验已登记的训练并列方案，正向差额表示优于最强其他方案。不得据留出结果重新选型。")


def _decision(p):
    """Conservative opportunity cost against every feasible, comparable action."""
    actions = ev._names(p.get("alternatives"),"alternatives")
    choice = _name(p,"choice")
    if len(actions)<2 or choice not in actions:
        raise ValueError("至少登记两个可行方案并指定决策。")
    direction = _name(p,"direction")
    if direction not in ("min","max"):
        raise ValueError("每个目标明确 min 或 max。")
    sign = 1 if direction=="max" else -1
    scenarios = p["scenarios"]
    if not isinstance(scenarios,list) or not scenarios:
        raise ValueError("缺少基准情景。")
    result,warnings = [],set()
    ties = []
    for row in scenarios:
        effects = row["values"]
        if not isinstance(effects,dict) or set(effects)!=set(actions):
            raise ValueError("情景遗漏可行备选方案或增加未登记方案。")
        metrics={k:sign*ev._number(v,k) for k,v in effects.items()}
        conditions = row["conditions"]
        if (not isinstance(conditions,dict) or not conditions or set(conditions)!=set(actions) or
                not all(isinstance(v,dict) for v in conditions.values())):
            raise ValueError("每个方案提供预算、信息、约束、初值和评价时窗。")
        shared = conditions[choice]
        for key in ("budget","information","constraints","initial","window","unit","metric","data"):
            if key not in shared or shared[key] is None or not str(shared[key]).strip():
                raise ValueError(f"无可核对条件 {key}。")
        if any(v!=shared for v in conditions.values()):
            raise ValueError("各方案的条件或指标定义不同，不能直接比较。")
        if shared["metric"]!=p["target"] or shared["unit"]!=p["unit"]:
            raise ValueError("比较量或单位与研究目标不符。")
        factors = row["factors"]
        initial = scenarios[0]["factors"]
        if not isinstance(factors,dict) or set(factors)!=set(initial):
            raise ValueError("各场景必须记录相同的控制因素。")
        changed = sorted(k for k,v in factors.items() if initial[k]!=v)
        if result:
            moved = sorted(k for k,v in shared.items() if scenarios[0]["conditions"][choice].get(k)!=v)
            if set(shared)!=set(scenarios[0]["conditions"][choice]):
                raise ValueError("情景间控制条件缺失。")
            if set(moved)-set(changed) or not changed or sorted(ev._names(row.get("vary"),"vary"))!=changed:
                raise ValueError(f"存在混杂或无法复算的因素变化。实际变动 {changed}，条件变化 {moved}。")
            if len(changed)>1 and row.get("joint") is not True:
                raise ValueError("单因素试验含联动因素。另登记联合情景 joint=true。")
        elif row.get("vary"):
            raise ValueError("第一组作为基准，不允许标注变化。")
        if not result and "training_ties" in p:
            specs = p["training_ties"]
            if not isinstance(specs,list) or not specs or not all(isinstance(s,dict) for s in specs):
                raise ValueError("training_ties 需逐方案提供并列检验。")
            ties = [_tie_envelope(s,metrics,sign) for s in specs]
            if len({s["action"] for s in ties})!=len(ties):
                raise ValueError("同一方案的并列规则应合并核对。")
            if any(t["ranking_sensitive"] for t in ties):
                warnings.add("training_tie_reversal")
        order = sorted(actions,key=lambda k:-metrics[k])
        best = metrics[order[0]]
        tied = [k for k in order if isclose(metrics[k],best,abs_tol=1e-12)]
        gains = {k:metrics[choice]-v for k,v in metrics.items() if k!=choice}
        if min(gains.values())<0<max(gains.values()):
            warnings.add("baseline_reversal")
        if min(gains.values())<0:
            warnings.add("dominated_choice")
        if len(tied)>1:
            warnings.add("nonunique_optimum")
        if result and set(result[0]["best"])!=set(tied):
            warnings.add("decision_reversal")
        result.append(dict(best=tied, runner_up_gap=best-metrics[order[1]], changed=changed,
                           regret=best-metrics[choice], gains=gains, factors=factors))
    if len(result)==1:
        warnings.add("single_scenario")
    return dict(choice=choice, alternatives=actions, direction=direction, cases=result, limits=sorted(warnings),
                **({"training_ties":ties} if ties else {}),
                limitation="仅对列出的可行方案及给定情景成立。未证明全局最优、约束完整或真实发生概率。")


def _sensitivity(p):
    """Direct checks for claimed quantities across registered factors, not draw counts."""
    ref = p["reference"]
    factors = ref["factors"]
    if not isinstance(factors,dict) or not factors:
        raise ValueError("需提供基准因素值。")
    base = ev._number(ref["value"],"value")
    critical = ev._number(p["threshold"],"threshold")
    tests = p["tests"]
    if not isinstance(tests,list) or not tests:
        raise ValueError("缺少实际扰动。")
    isolated,joint,flipped = {},[],[]
    for i,test in enumerate(tests):
        x = test["factors"]
        value = ev._number(test["value"],"value")
        if not isinstance(x,dict) or set(x)!=set(factors):
            raise ValueError("扰动前后须包括相同的全部因素。")
        changes = sorted(k for k,v in x.items() if v!=factors[k])
        if not changes or sorted(ev._names(test.get("vary"),"vary"))!=changes:
            raise ValueError(f"扰动 #{i} 登记因素与实际变动 {changes} 不符。")
        if len(changes)==1:
            isolated.setdefault(changes[0],[]).append(x[changes[0]])
        elif test.get("joint") is True:
            joint.append(changes)
        else:
            raise ValueError("单因素试验存在混杂。请锁定非目标变量或单列联合扰动。")
        if (value>=critical)!=(base>=critical):
            flipped.append(i)
    return dict(reference=factors, isolated=isolated, joint=joint, reversals=flipped,
                limits=["crosses_threshold"] if flipped else [],
                limitation="只验证列出的扰动结果和翻转，不能据此断言整个参数域稳定。")


def _heldout(p):
    validation = p.get("validation")
    if not isinstance(validation,dict) or validation.get("mode","heldout")!="heldout":
        raise ValueError("须提供独立留出的原始值及逐例预测。")
    ids = ev._sample_ids(validation.get("test_ids"),"test_ids")
    scores,info = ev._verify_values(validation,_name(p,"metric"),list(validation["predictions"]))
    if not scores:
        raise ValueError("缺少预测向量。")
    calibration = ev._sample_ids(p["calibration_ids"],"calibration_ids") if p.get("calibration_ids") else []
    if set(calibration)&set(ids):
        raise ValueError("测试和校准集重叠。")
    return dict(scores=scores,validation=info,limitation="仅在给定留出样本上测量预测误差，不能识别因果。")


def _derivation(p):
    steps = ev._names(p.get("steps"),"steps")
    if len(steps)<2:
        raise ValueError("列明推导链和每一步依据。")
    return dict(statement=_name(p,"statement"),domain=_name(p,"domain"),steps=steps,
                boundary=_name(p,"boundary"),counterexample_search=_name(p,"counterexample_search"),
                limits=["manual_proof_review"],limitation="仅记录推导和反例检索。需要独立读者核对，未作形式化证明。")


CHECKS = {"heldout":_heldout,"derivation":_derivation,
          "sample_summary":_summary,"zero_change":_zero,"common_support":_support,
          "alert_coverage":_alerts,"indicator_stability":_indicator,"allocation_rounding":_allocation,
          "decision_stress":_decision,"structural_sensitivity":_sensitivity}


def check(p):
    target = _name(p,"target")
    unit = _name(p,"unit")
    result = CHECKS[p["kind"]](p)
    status = "limited" if result.get("limits") else "computed"
    if result.get("violations"):
        status = "counterexample"
    return dict(ok=True, kind=p["kind"], target=target, unit=unit,
                verification_status=status, establishes_claim=False, **result)


def examples():
    """Small runnable inputs. Adverse diagnostics are intentionally retained."""
    ids = ["A","B","C","D"]
    common = dict(metric="cost",unit="CNY",data="batch",window="week",budget="fixed",
                  information="previous week",constraints="capacity",initial="empty")
    def case(rate,a,b,c):
        return dict(factors={"rate":rate},vary=["rate"] if rate!=1 else [],
                    conditions={k:common.copy() for k in ("x","y","z")},values={"x":a,"y":b,"z":c})
    samples = {
        "sample_summary":dict(ids=ids,observed=[2,3,4,7],statistic="mean",reported=4),
        "zero_change":dict(ids=ids,before=[2,3,4,5],after=[2,3,5,5],change=[0,0,1,0]),
        "common_support":dict(ids=ids,treated=[0,1,0,1],covariate=[2,2,5,5],outcome=[7,6,8,9]),
        "alert_coverage":dict(ids=ids,actual=[.1,.2,.5,.8],predicted=[.12,.19,.51,.79],
                              radius=[.05]*4,nominal=.9,cutoffs=[.25,.45,.75],calibration_ids=["E","F"]),
        "indicator_stability":dict(ids=ids,weights={"speed":.5,"cost":.5},
                                   columns={"speed":[.3,.6,.4,.2],"cost":[.2,.8,.7,.1]}),
        "allocation_rounding":dict(ids=ids,demand=[4,7,6,8],weight=[3,1,3,5],supply=10,floor_rate=.3),
        "decision_stress":dict(target="cost",unit="CNY",choice="x",alternatives=["x","y","z"],direction="min",
                               scenarios=[case(1,5,8,6),case(2,9,8,7)]),
        "structural_sensitivity":dict(reference={"factors":{"elasticity":.4},"value":3},threshold=2,
                                     tests=[{"factors":{"elasticity":.8},"vary":["elasticity"],"value":1}]),
        "heldout":dict(metric="mae",validation=dict(train_ids=[1,2],test_ids=[3,4],actual=[5,3],
                                                   predictions={"reference":[4,5],"candidate":[5,4]})),
        "derivation":dict(statement="x² 非负",domain="实数",steps=["正负两种符号分别相乘。","零点取等。"],
                          boundary="x=0",counterexample_search="复数 i 不满足，须保留实数域。"),
    }
    return {k:{"kind":k,"target":"quantity","unit":"1",**v} for k,v in samples.items()}

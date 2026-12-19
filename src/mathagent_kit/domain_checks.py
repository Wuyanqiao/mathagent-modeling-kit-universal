"""Recompute basic domain checks from finite raw arrays. No eval, plug-ins or project imports."""
from __future__ import annotations
import math

from . import diagnostics, laboratory, research_checks

KINDS = ("optimization", "continuous_system", "temporal_holdout", "simulation", "evaluation") + diagnostics.KINDS + tuple(research_checks.CHECKS) + tuple(laboratory.OPERATORS)


def _num(v):
    if type(v) not in (float, int) or not math.isfinite(v):
        raise ValueError("需要有限数值，不能使用布尔值、NaN 或缺失值。")
    return v


def _vec(v, n=None):
    if not isinstance(v, list) or not v or (n is not None and len(v) != n):
        raise ValueError("数组非空且各量必须一一对应。")
    return [_num(x) for x in v]


def _dot(a, x):
    return _num(math.fsum(i*j for i,j in zip(_vec(a, len(x)), x)))


def _tol(p):
    value = _num(p.get("atol", 1e-7))
    if not 0 <= value <= 0.01:
        raise ValueError("绝对容差应在 0 和 0.01 之间。请先统一单位、数值尺度。")
    return value


def _availability(p, result, observed):
    """The summary cutoff cannot overrule a later publication or fit timestamp."""
    availability = p.get("feature_available_at", {})
    if not isinstance(availability,dict) or any(
        not isinstance(k,str) or not k.strip() or k=="[fit_until]" for k in availability
    ):
        raise ValueError("feature_available_at 应提供按变量登记的可用时刻序列。")
    windows = {k:_vec(v,len(observed)) for k,v in availability.items()}
    if "fit_until" in p:
        windows["[fit_until]"] = _vec(p["fit_until"],len(observed))
    if windows:
        late = {name:[i for i,(x,t) in enumerate(zip(xs,observed)) if x>t] for name,xs in windows.items()}
        bad = sorted(set(result.get("invalid_rows", [])).union(*late.values()))
        result.update(ok=result["ok"] and not bad, invalid_rows=bad,
                      availability_conflicts={k:v for k,v in late.items() if v})
    return result


def check(p):
    """An independent check of the supplied inputs, not a certificate of their provenance."""
    if isinstance(p, dict) and p.get("kind") in laboratory.OPERATORS:
        return laboratory.run(p, verify=True)
    if isinstance(p, dict) and p.get("kind") in research_checks.CHECKS:
        return research_checks.check(p)
    if isinstance(p, dict) and p.get("kind") in diagnostics.KINDS:
        result = diagnostics.check(p)
        if p["kind"] == "paired_forecast":
            return _availability(p, result, p["available_until"])
        return result
    if not isinstance(p, dict) or p.get("kind") not in KINDS:
        raise ValueError("kind 应为 " + ", ".join(KINDS))
    kind = p["kind"]
    tol = _tol(p)
    if kind == "optimization":
        x = _vec(p["x"])
        objective = _num(_dot(p["c"], x) + _num(p.get("offset", 0)))
        if p.get("sense", "min") not in ("min", "max"):
            raise ValueError("目标方向应为 min 或 max。")
        violations = []
        if not isinstance(p["constraints"], list) or not p["constraints"]:
            raise ValueError("请按原题提供线性约束。")
        for row in p["constraints"]:
            d = _num(_dot(row["a"], x) - _num(row["b"]))
            violations.append({"<=": max(d,0), ">=": max(-d,0), "=":abs(d)}[row["op"]])
        for i, bounds in enumerate(p.get("bounds", [])):
            if len(p["bounds"]) != len(x) or len(bounds)!=2:
                raise ValueError("变量上下界维数不符。")
            lo,hi = bounds
            if lo is not None:
                violations.append(max(0,_num(lo)-x[i]))
            if hi is not None:
                violations.append(max(0,x[i]-_num(hi)))
        for i in p.get("integer", []):
            if type(i) is not int or not 0 <= i < len(x):
                raise ValueError("整数变量索引越界。")
            violations.append(abs(x[i]-round(x[i])))
        gap = None
        if "bound" in p:
            if "sense" not in p:
                raise ValueError("核对求解界需要目标方向 sense。")
            diff = (objective - _num(p["bound"])) * {"min":1,"max":-1}[p["sense"]]
            if diff < -tol:
                raise ValueError("目标值与给定界的方向矛盾。")
            gap = max(0,diff)/max(abs(objective),1e-12)
        error = abs(_num(p["objective"])-objective)
        result = dict(kind=kind,ok=max(violations)<=tol and error<=tol,objective=objective,
                      max_violation=max(violations),objective_error=error,relative_gap=gap,
                      limitation="仅核对给定约束与界，不证明约束完整或解的全局唯一性。")
        if "alternative_x" in p:
            if "sense" not in p:
                raise ValueError("核对第二个可行解时应提供目标方向 sense。")
            alt = _vec(p["alternative_x"], len(x))
            if max(abs(u-v) for u,v in zip(x,alt)) <= tol:
                raise ValueError("替代解在给定容差内与原解相同。")
            other = {k:v for k,v in p.items() if k not in ("bound", "alternative_x")}
            value = _dot(p["c"], alt) + p.get("offset", 0)
            if not check(dict(other, x=alt, objective=value))["ok"]:
                raise ValueError("替代解未满足同一组约束，不能充当反例。")
            improvement = (objective-value) * (1 if p["sense"] == "min" else -1)
            result.update(alternative_objective=value, alternative_gain=improvement,
                          equally_good=abs(improvement) <= tol, strictly_better=improvement > tol)
            if "bound" in p and (value-p["bound"])*(1 if p["sense"] == "min" else -1) < -tol:
                raise ValueError("存在严格超过给定界的可行解。")
        return result
    if kind == "continuous_system":
        # Integrated net flux, not an instantaneous derivative. Works on irregular grids.
        times = _vec(p["time"])
        states = _vec(p["state"],len(times))
        net = _vec(p["net_change"],len(times)-1)
        if any(a>=b for a,b in zip(times,times[1:])):
            raise ValueError("时间轴必须严格递增。")
        residuals = [b-a-q for a,b,q in zip(states,states[1:],net)]
        worst = max(range(len(net)),key=lambda i:abs(residuals[i]))
        return dict(kind=kind,ok=max(abs(residuals[worst]),abs(math.fsum(residuals)))<=tol,
                    worst_interval=worst,max_residual=abs(residuals[worst]),drift=math.fsum(residuals),
                    limitation="收支守恒不能替代独立实测验证。")
    if kind == "temporal_holdout":
        y = _vec(p["actual"])
        pred, observed, issued, target = [_vec(p[k],len(y)) for k in
                                         ("predicted","available_until","decision_time","target_time")]
        if any(a>=b for a,b in zip(target,target[1:])):
            raise ValueError("按时间顺序登记测试点，不得重复。")
        if any(a>b for a,b in zip(issued,issued[1:])):
            raise ValueError("决策时间不得倒退。")
        bad = [i for i,(a,b,c) in enumerate(zip(observed,issued,target)) if not a<=b<c]
        result = dict(kind=kind,ok=not bad,invalid_rows=bad,mae=_num(math.fsum(abs(a-b) for a,b in zip(y,pred))/len(y)),
                      limitation="还需核对实际特征来源、拟合窗口和线上可用信息。")
        return _availability(p, result, observed)
    if kind == "simulation":
        rows = p["episodes"]
        if not isinstance(rows,list) or not rows or any(type(r["success"]) is not bool for r in rows):
            raise ValueError("每个独立场景必须提供实际成功或失败状态。")
        ids = [r["case_id"] for r in rows]
        if any(not isinstance(x,str) or not x.strip() or x != x.strip() for x in ids) or len(set(ids))!=len(ids):
            raise ValueError("缺少场景标识或重复计数。")
        n = len(rows)
        failed = [r["case_id"] for r in rows if not r["success"]]
        if p["source"] not in ("local","official","surrogate"):
            raise ValueError("标明本地、官方或代理试验。")
        rate = 1-len(failed)/n
        z = 1.959963984540054
        shift = z*z/n
        radius = z*math.sqrt((rate*(1-rate)+shift/4)/n)
        limits = [min(1,max(0,(rate+shift/2+s*radius)/(1+shift))) for s in (-1,1)]
        return dict(kind=kind,ok=abs(_num(p["reported_rate"])-rate)<=tol,source=p["source"],
                    n=n,success_rate=rate,failures=failed,wilson_95=limits,
                    limitation="区间以独立二项试验为前提。本地或代理通过率不能作为官方测试成绩。")
    weights = _vec(p["weights"])
    if min(weights)<0 or abs(math.fsum(weights)-1)>tol:
        raise ValueError("权重应非负且和为一。")
    scores = [_dot(row, weights) for row in p["normalized_benefits"]]
    proposed = _vec(p["scores"], len(scores))
    order = sorted(range(len(scores)),key=lambda i:-scores[i])
    max_error = max(abs(a-b) for a,b in zip(scores,proposed))
    rank = p["order"]
    if not isinstance(rank,list) or any(type(i) is not int for i in rank) or sorted(rank)!=list(range(len(scores))):
        raise ValueError("order 应为从零开始的完整排列。")
    return dict(kind=kind,ok=max_error<=tol and all(scores[b]-scores[a]<=tol for a,b in zip(rank,rank[1:])),
                order=order,scores=scores,max_error=max_error,
                limitation="按已正向归一化输入回算权重总分及顺序，另查指标方向。")


def optimize(model, *, seconds=60):
    """Solve a bounded-time LP or mixed integer model. Independently check the incumbent."""
    if not isinstance(model, dict) or model.get("kind") != "optimization":
        raise ValueError("solve 需要 optimization 类型的线性模型。")
    if type(seconds) is not int or not 1 <= seconds <= 3600:
        raise ValueError("seconds 取 1 到 3600 的整数。")
    unknown = set(model) - {"kind", "sense", "c", "offset", "bounds", "integer", "constraints", "atol"}
    if unknown:
        raise ValueError(f"请核对模型中的未识别字段 {sorted(unknown)}。")
    try:
        from scipy.optimize import Bounds, LinearConstraint, milp
    except ImportError as exc:
        raise ValueError("当前 Python 缺少 SciPy 的 HiGHS 求解器。") from exc
    cost = _vec(model["c"])
    n = len(cost)
    sense = {"max": -1, "min": 1}[model["sense"]]
    integer = model.get("integer", [])
    if not isinstance(integer, list) or any(type(i) is not int or not 0 <= i < n for i in integer):
        raise ValueError("integer 为从 0 开始的整数变量索引。")
    lower, upper, rows, lo, hi = [], [], [], [], []
    if len(model["bounds"]) != n:
        raise ValueError("各变量要提供上下界，无界使用 null。")
    for a, b in model["bounds"]:
        lower.append(-math.inf if a is None else _num(a))
        upper.append(math.inf if b is None else _num(b))
        if lower[-1] > upper[-1]:
            raise ValueError("变量下界超过上界。")
    for r in model["constraints"]:
        if set(r) != {"a", "op", "b"} or r["op"] not in (">=", "=", "<="):
            raise ValueError("每个约束用 a, op, b 表达，方向限 >=, =, <=。")
        rows.append(_vec(r["a"], n))
        b = _num(r["b"])
        lo.append(-math.inf if r["op"] == "<=" else b)
        hi.append(math.inf if r["op"] == ">=" else b)
    if not rows:
        raise ValueError("请提供约束。")
    mask = [0]*n
    for idx in integer:
        mask[idx] = 1
    result = milp([sense*v for v in cost], integrality=mask, bounds=Bounds(lower, upper),
                  constraints=LinearConstraint(rows, lo, hi), options={"time_limit": seconds, "mip_rel_gap": 0.0})
    if result.x is None:
        return {"ok":False, "status":int(result.status), "error":str(result.message)}
    offset = _num(model.get("offset", 0))
    inputs = dict(model, x=result.x.tolist(), objective=sense*float(result.fun)+offset)
    bound = getattr(result, "mip_dual_bound", None)
    if bound is not None and math.isfinite(bound):
        inputs["bound"] = sense*float(bound)+offset
    verified = check(inputs)
    return {"ok": verified["ok"], "solver":"scipy_highs", "optimal": bool(result.success and verified["ok"]),
            "status":int(result.status), "message":str(result.message), "verification_input":inputs, "check":verified,
            "limitation":"回代只覆盖提交的约束。若求解提前停止，只能报告已验证可行解及可用界。"}

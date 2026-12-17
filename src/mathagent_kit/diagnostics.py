"""Independent numerical checks. These operate on submitted arrays, never on project code."""
from __future__ import annotations

from fractions import Fraction
import math

from . import baselines, dynamics, factorial, physics, proofs

KINDS = ("mesh_refinement", "rectangle_coverage", "paired_forecast") + dynamics.KINDS + ("factorial_replay", "proof_certificate", "baseline_arena", "physical_replay")


def examples():
    return {
        **dynamics.examples(),
        "physical_replay": physics.example(),
        "proof_certificate": proofs.example(),
        "baseline_arena": baselines.example(),
        "factorial_replay": factorial.example(),
        "mesh_refinement": dict(kind="mesh_refinement", steps=[1, .5, .25, .125],
                                values=[12, 10.5, 10.125, 10.03125], min_order=1.9,
                                max_error=.04, quantity="temperature", unit="K"),
        "rectangle_coverage": dict(kind="rectangle_coverage", rectangle=[0, 0, 2, 1],
                                   disks=[[.5, .5, .75], [1.5, .5, .75]], max_depth=8),
        "paired_forecast": dict(kind="paired_forecast", decision_time=[1, 2, 3, 4],
                                available_until=[1, 2, 3, 4], target_time=[2, 3, 4, 5],
                                actual=[6, 7, 8, 9], last_observed=[5, 6, 7, 8],
                                baseline=[6, 7, 7.5, 8.5], predicted=[6, 7, 8, 8.75]),
    }


def _finite(x):
    if type(x) not in (int, float) or not math.isfinite(x):
        raise ValueError("每项均须为有限数值。")
    return x


def _vector(seq, n=None):
    if not isinstance(seq, list) or not seq or (n is not None and len(seq) != n):
        raise ValueError("数组须非空且按观测逐项对齐。")
    return [_finite(v) for v in seq]


def _refinement(p):
    h = _vector(p["steps"])
    v = _vector(p["values"], len(h))
    if len(h) < 3 or min(h) <= 0 or h[0] <= h[1]:
        raise ValueError("请提供至少三级从粗到细、等比加密的正步长。")
    ratio = h[0] / h[1]
    if not all(math.isclose(a/b, ratio, rel_tol=1e-6) and a > b for a,b in zip(h,h[1:])):
        raise ValueError("步长加密倍率不一致，不能使用等比 Richardson 估计。")
    threshold = _finite(p["max_error"])
    order = _finite(p.get("min_order", 0))
    if threshold < 0 or order < 0:
        raise ValueError("误差上限与最低观测阶应非负。")
    delta = [_finite(a-b) for a,b in zip(v,v[1:])]
    if any(a*b <= 0 or abs(a) <= abs(b) for a,b in zip(delta, delta[1:])):
        return dict(ok=False, reason="差值为零、振荡或未收敛，无法从这些数据支持阶数声明。", differences=delta[-5:])
    orders = [_finite(math.log(abs(a/b)) / math.log(ratio)) for a,b in zip(delta,delta[1:])]
    correction = delta[-1] / (delta[-2]/delta[-1]-1)
    return dict(ok=min(orders)+1e-9 >= order and abs(correction) <= threshold,
                observed_orders=orders, extrapolated=_finite(v[-1]-correction),
                estimated_error=abs(_finite(correction)), max_error=threshold, min_order=order,
                scope="仅检查指定量的离散收敛。外推误差为估计，不证明物理假设或实现格式。")


def _coverage(p):
    # Exact rational comparisons avoid promoting roundoff at a disk boundary to a proof.
    def values(row, n):
        return tuple(Fraction(str(v)) for v in _vector(row, n))
    x0,y0,x1,y1 = values(p["rectangle"],4)
    depth = p.get("max_depth", 10)
    if x0 >= x1 or y0 >= y1 or type(depth) is not int or not 0 <= depth <= 20:
        raise ValueError("矩形按 xmin,ymin,xmax,ymax 给出。max_depth 范围 0 至 20。")
    if not isinstance(p["disks"], list) or not 1 <= len(p["disks"]) <= 10000:
        raise ValueError("至少提供一个覆盖圆，最多一万个。")
    disks = [values(row,3) for row in p["disks"]]
    if any(r <= 0 for x,y,r in disks):
        raise ValueError("半径必须为正。")
    stack = [(x0,y0,x1,y1,0)]
    certified = unresolved = cells = 0
    while stack:
        if (cells+1)*len(disks) > 250000:
            unresolved += len(stack)
            break
        l,b,r,t,k = stack.pop()
        cells += 1
        # One convex disk containing all corners contains the closed cell.
        if any(max(abs(x-l),abs(x-r))**2 + max(abs(y-b),abs(y-t))**2 <= rad**2
               for x,y,rad in disks):
            certified += 1
            continue
        midx,midy = (l+r)/2,(b+t)/2
        for u,v in ((midx,midy),(l,b),(l,t),(r,b),(r,t)):
            if all((u-x)**2+(v-y)**2 > rad**2 for x,y,rad in disks):
                return dict(ok=False, status="uncovered", witness=[str(u),str(v)], cells=cells)
        if k == depth:
            unresolved += 1
        else:
            stack.extend((a,c,d,e,k+1) for a,d in ((l,midx),(midx,r)) for c,e in ((b,midy),(midy,t)))
    return dict(ok=not unresolved, status="inconclusive" if unresolved else "covered", cells=cells,
                certified_cells=certified, unresolved_cells=unresolved,
                scope="仅对所给平面矩形与静态闭圆成立，不涵盖遮挡、动态目标、噪声或协议成功率。")


def _paired(p):
    actual = _vector(p["actual"])
    size = len(actual)
    if size < 2:
        raise ValueError("至少需要两个不同的预测时点。")
    decision, available, target, naive, baseline, prediction = [
        _vector(p[k], size) for k in ("decision_time","available_until","target_time",
                                     "last_observed","baseline","predicted")]
    if (any(x > y for x,y in zip(decision,decision[1:]))
            or any(x >= y for x,y in zip(target,target[1:]))):
        raise ValueError("决策时点不能回退，预测目标必须严格递增，重复目标不能充当独立样本。")
    leaks = [i for i,(a,d,t) in enumerate(zip(available,decision,target)) if not a <= d < t]
    if leaks:
        return dict(ok=False, reason="发现未来信息或非未来的预测目标。", invalid_rows=leaks[:20])
    errors = [[_finite(abs(x-y)) for x,y in zip(seq,actual)] for seq in (naive,baseline,prediction)]
    persistence, reference, model = [math.fsum(e)/size for e in errors]
    excess = [m-min(n,b) for n,b,m in zip(*errors)]
    worst = max(range(size),key=excess.__getitem__)
    warnings = []
    if len(set(decision)) != size:
        warnings.append("多个预测步来自同一决策时点，不能把它们当作相互独立的回测。")
    if reference >= persistence:
        warnings.append("指定基线没有优于末值预测，请提供更有竞争力的同信息基线。")
    if model >= min(persistence,reference):
        warnings.append("预测误差未优于两个参照，不能据此宣称改进。")
    if size < 20:
        warnings.append("回测时点较少，仅报告描述性结果。")
    return dict(ok=True, n=size, mae=dict(persistence=persistence,baseline=reference,model=model),
                worst_target_time=target[worst], worst_excess=excess[worst],
                wins_against_both=sum(v < 0 for v in excess), warnings=warnings,
                scope="只核对给定时间戳与同一批观测的误差。仍需检查特征生产时间、预测代码及样本外稳定性。")


def check(p):
    kind = p["kind"]
    if kind == "physical_replay":
        return physics.check(p)
    if kind == "proof_certificate":
        return proofs.check(p)
    if kind == "baseline_arena":
        return baselines.check(p)
    if kind == "factorial_replay":
        return factorial.check(p)
    if kind in dynamics.KINDS:
        return dynamics.check(p)
    checks = {"mesh_refinement": _refinement, "rectangle_coverage": _coverage, "paired_forecast": _paired}
    return dict(kind=kind, **checks[kind](p))

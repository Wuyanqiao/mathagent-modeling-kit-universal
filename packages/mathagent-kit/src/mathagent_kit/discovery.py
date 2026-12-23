"""Bounded structure search for continuous responses. Never evaluate user expressions.

Candidate structures are built from the fitting partition only. Calibration chooses
an equation and a rival. The evaluation function accepts frozen coefficients only.
"""
from __future__ import annotations

import itertools
import math
import re


def guide():
    def row(i):
        t = i / 8
        return dict(id=f"r{i}", x=[t], y=2 + t + 4 * max(t - 1, 0))
    return {
        "propose": dict(id="shape", path="development.json", subproblem="q1"),
        "development.json": dict(features=["load"], fit=[row(i) for i in range(0, 17, 2)],
                                 calibration=[row(i) for i in (1, 5, 9, 13)],
                                 increasing=["load"], nonnegative=True, minimum_gain=.01, max_terms=2),
        "verify": dict(id="unseen", path="holdout.json", subproblem="q1", depends_on=["shape"]),
        "holdout.json": dict(kind="model_discovery", test=[row(i) for i in (3, 7, 11, 15)]),
        "scope": "连续响应，1–4 个已知输入，预先划分独立样本。每行是 id、x 向量和 y。"
                 "可设 through_origin、increasing、nonnegative、max_terms(1–3)、minimum_gain(原单位 RMSE)。"
                 "先拟合，再在校准集上选式并冻结。单独保管留出集，最后才 verify。"
                 "分组、时间先后、测量含义和原创性仍需独立检查。"
    }


def _number(x):
    if type(x) not in (float, int) or not math.isfinite(x) or abs(x) > 1e12:
        raise ValueError("输入须为有限数，绝对值大于 1e12 请先换算单位。")
    return float(x)


def _rows(rows, count, minimum, seen):
    import numpy as np
    if not isinstance(rows, list) or not minimum <= len(rows) <= 5000:
        raise ValueError(f"该分区需要 {minimum} 到 5000 个独立样本。")
    xs, ys = [], []
    for row in rows:
        if not isinstance(row, dict) or set(row) != {"id", "x", "y"}:
            raise ValueError("每行只接受 id、x 和 y。")
        key = row["id"]
        if not isinstance(key, str) or not key.strip() or key != key.strip() or key in seen:
            raise ValueError("样本 id 为空、有多余空白或分区重叠。")
        seen.add(key)
        if not isinstance(row["x"], list) or len(row["x"]) != count:
            raise ValueError("每个样本都须按 features 依次给出输入。")
        xs.append([_number(x) for x in row["x"]])
        ys.append(_number(row["y"]))
    return np.array(xs), np.array(ys)


def _library(z):
    """Knots and saturation scales belong to the training design."""
    import numpy as np
    n = z.shape[1]
    terms = [["linear", j] for j in range(n)]
    terms += [["product", i, j] for i, j in itertools.combinations_with_replacement(range(n), 2)]
    for j in range(n):
        for t in sorted(set(np.quantile(z[:, j], [.25, .5, .75]).tolist())):
            terms.append(["hinge", j, t])
            for k in range(n):
                if k != j:
                    terms.append(["gate", j, t, k])
            if t > 1e-6 and z[:, j].min() >= 0:
                terms.append(["saturate", j, t])
                for k in range(n):
                    if k != j:
                        terms.append(["couple", j, t, k])
    return terms


def _value(z, term):
    import numpy as np
    op, j, *args = term
    x = z[:, j]
    if op == "linear":
        return x
    if op == "product":
        return x * z[:, args[0]]
    if op in ("hinge", "gate"):
        v = np.maximum(0, x - args[0])
    elif op in ("saturate", "couple"):
        if x.min() < 0:
            raise ValueError("饱和项的输入超出预定非负域，须重新审查外推。")
        v = x / (x + args[0])
    else:
        raise ValueError("未知的基函数。")
    return v * z[:, args[1]] if len(args) == 2 else v


def _label(term, names):
    op, j, *args = term
    x = "z_" + names[j]
    if op == "linear":
        return x
    if op == "product":
        return x + "*z_" + names[args[0]]
    v = (f"max(0,{x}-({args[0]:.17g}))" if op in ("hinge", "gate")
         else f"({x}/({x}+{args[0]:.17g}))")
    return v + "*z_" + names[args[1]] if len(args) == 2 else v


def _predict(z, model):
    import numpy as np
    pred = np.full(z.shape[0], model["intercept"], dtype=float)
    for c, term in zip(model["coefficients"], model["terms"], strict=True):
        pred += c * _value(z, term)
    if not np.isfinite(pred).all():
        raise ValueError("超出计算范围，请检查尺度和特征域。")
    return pred


def _rmse(errors):
    return math.sqrt(math.fsum(float(e)**2 for e in errors) / len(errors))


def _derivative(z, term, axis, right):
    """Coordinate derivative on one side of a possible knot."""
    op, i, *args = term
    x = z[:, i]
    if op == "linear":
        return float(i == axis)
    if op == "product":
        return (i == axis) * z[:, args[0]] + (args[0] == axis) * x
    if i != axis:
        if len(args) < 2 or args[1] != axis:
            return 0.
        return _value(z, ["hinge" if op == "gate" else "saturate", i, args[0]])
    if op in ("hinge", "gate"):
        slope = (x >= args[0]) if right else (x > args[0])
    else:
        slope = args[0] / (x + args[0])**2
    return slope * z[:, args[1]] if len(args) > 1 else slope


def _screen(z, model, rules):
    """Use analytic one-sided derivatives at every point, including knots."""
    import numpy as np
    y = _predict(z, model)
    eps = 64 * np.finfo(float).eps
    pairs = list(zip(model["coefficients"], model["terms"], strict=True))
    if rules["nonnegative"]:
        scale = abs(model["intercept"]) + sum(abs(c * _value(z, t)) for c, t in pairs)
        if np.any(y < -eps * np.max(scale)):
            return "negative"
    for j in rules["increasing"]:
        for right in (False, True):
            slopes = [c * _derivative(z, t, j, right) for c, t in pairs]
            if np.any(sum(slopes) < -eps * sum(map(abs, slopes))):
                return "decreasing"
    return None


def _observations(rows):
    return {(tuple(r["x"]), r["y"]) for r in rows}


def propose(data):
    import numpy as np
    keys = {"features", "fit", "calibration", "minimum_gain", "max_terms",
            "nonnegative", "through_origin", "increasing"}
    if not isinstance(data, dict) or set(data) - keys:
        raise ValueError("提案只接受拟合、校准及预定结构约束，不能提供测试集。")
    names = data["features"]
    if (not isinstance(names, list) or not 1 <= len(names) <= 4 or
            not all(isinstance(x, str) and re.fullmatch(r"[^\W\d]\w{0,39}", x) for x in names)
            or len(set(names)) != len(names)):
        raise ValueError("features 需要 1–4 个不同的变量名。")
    inc = data.get("increasing", [])
    if not isinstance(inc, list) or any(s not in names for s in inc) or len(set(inc)) != len(inc):
        raise ValueError("increasing 必须选自 features 且不能重复。")
    origin, positive = data.get("through_origin", False), data.get("nonnegative", False)
    limit = data.get("max_terms", 3)
    gain = _number(data["minimum_gain"])
    if (type(origin) != bool or type(positive) != bool or type(limit) != int
            or not 1 <= limit <= 3 or gain < 0):
        raise ValueError("检查约束开关、项数和预先指定的误差下降门槛。")
    rules = dict(through_origin=origin, nonnegative=positive, increasing=[names.index(s) for s in inc])
    seen = set()
    n = len(names)
    x, y = _rows(data["fit"], n, max(8, n + 3), seen)
    u, v = _rows(data["calibration"], n, 3, seen)
    repeated = len(_observations(data["fit"]) & _observations(data["calibration"]))
    scales = np.max(abs(x), axis=0)
    if np.any(scales < 1e-12) or np.any(np.ptp(x, axis=0) == 0):
        raise ValueError("拟合分区存在常量或不可辨识输入，请删去或换算单位。")
    a, b = x / scales, u / scales
    grid = np.vstack((a, b))
    terms = [t for t in _library(a) if t[0] not in ("saturate", "couple") or b[:, t[1]].min() >= 0]
    # Every column vanishes at the origin when requested, including negative knots.
    if origin:
        terms = [t for t in terms if t[0] != "hinge" or t[2] >= 0]
    train = np.column_stack([_value(a, t) for t in terms])
    counts = dict(evaluated=0, unstable=0, shape_rejected=0, redundant=0)

    def fit(indices, family, adjusted=None):
        active = [terms[i] for i in indices] if adjusted is None else adjusted
        # Two nearly coincident knots from the same family can trade
        # coefficients freely, fabricating a second mechanism. z is scaled.
        for left, right in itertools.combinations(active, 2):
            if (left[0] in ("saturate", "couple", "hinge", "gate")
                    and left[:2] == right[:2] and left[3:] == right[3:]
                    and math.isclose(left[2], right[2], abs_tol=1e-5, rel_tol=1e-5)):
                counts["redundant"] += 1
                return None
        mat = (train[:, list(indices)] if adjusted is None else
               np.column_stack([_value(a, t) for t in active]))
        if not origin:
            mat = np.column_stack((np.ones(len(y)), mat))
        if mat.shape[1] >= len(y):
            return None
        try:
            coef, _, rank, sv = np.linalg.lstsq(mat, y, rcond=1e-10)
        except np.linalg.LinAlgError:
            counts["unstable"] += 1
            return None
        if rank < mat.shape[1] or sv[0] > 1e8 * sv[-1]:
            counts["unstable"] += 1
            return None
        intercept, slopes = (0., coef) if origin else (float(coef[0]), coef[1:])
        model = dict(family=family, intercept=intercept, coefficients=slopes.tolist(),
                     terms=active, condition=float(sv[0]/sv[-1]))
        if _screen(grid, model, rules):
            counts["shape_rejected"] += 1
            return None
        counts["evaluated"] += 1
        model["calibration_rmse"] = _rmse(_predict(b, model) - v)
        model["formula"] = f"{intercept:.17g}" + "".join(
            f" {c:+.17g}*{_label(t, names)}" for c, t in zip(slopes, model["terms"]))
        return model

    def rank(model):
        return model["calibration_rmse"], len(model["terms"]), model["formula"]

    references = []
    for family, ops in [("linear", {"linear"}), ("quadratic", {"linear", "product"}),
                        ("additive_spline", {"linear", "hinge"})]:
        fitted = fit(tuple(i for i, t in enumerate(terms) if t[0] in ops), family)
        if fitted:
            references.append(fitted)
    if not references:
        raise ValueError("无可辨识且满足约束的参照。检查共线性、采样范围和形状约束。")
    # A narrow beam explores interactions without enumerating arbitrary expression trees.
    frontier, pool = [()], []
    for depth in range(1, limit + 1):
        children = {tuple(sorted((*parent, j))) for parent in frontier
                    for j in range(len(terms)) if j not in parent}
        scored = []
        for idx in sorted(children):
            model = fit(idx, "sparse")
            if model:
                scored.append((idx, model))
        scored.sort(key=lambda pair: rank(pair[1]))
        pool.extend(m for _, m in scored)
        frontier = [idx for idx, _ in scored[:8]]
    if not pool:
        raise ValueError("没有符合约束的稀疏方程。")
    # Variable projection: optimize one threshold/half-saturation parameter at
    # a time on training data, solving the linear coefficients at every step.
    # Calibration can reject a refinement. It is never used in the objective.
    from scipy.optimize import least_squares, minimize_scalar
    refined = set()
    # Optimize the single-term alternatives before the multi-term beam. A
    # complex fit at coarse knots can otherwise crowd out a simpler equation
    # whose true threshold lies between the training quantiles.
    ordered = sorted(pool, key=lambda m: (len(m["terms"]) > 1, *rank(m)))
    multi = 0
    for start in ordered:
        signature = tuple((t[0], t[1], tuple(t[3:])) for t in start["terms"])
        if signature in refined or all(t[0] in ("linear","product") for t in start["terms"]):
            continue
        refined.add(signature)
        structure = [t[:] for t in start["terms"]]
        for k, term in enumerate(structure):
            op, j = term[:2]
            if op in ("linear", "product"):
                continue
            low, high = (float(v) for v in np.quantile(a[:, j], [.05,.95]))
            if op in ("saturate", "couple"):
                low, high = 1e-5, 3.
            if op == "hinge" and origin:
                low = max(low, 0.)
            if low >= high:
                continue

            def residual(theta):
                trial = [t[:] for t in structure]
                trial[k][2] = float(theta)
                basis = np.column_stack([_value(a, t) for t in trial])
                if not origin:
                    basis = np.column_stack((np.ones(len(y)), basis))
                try:
                    c, _, dim, _ = np.linalg.lstsq(basis, y, rcond=1e-10)
                except np.linalg.LinAlgError:
                    return None
                return basis @ c - y if dim == basis.shape[1] else None

            def objective(theta):
                errors = residual(theta)
                return np.linalg.norm(errors) if errors is not None else math.inf

            optimum = minimize_scalar(objective, bounds=(low, high), method="bounded",
                                      options={"xatol": 1e-10, "maxiter": 64})
            if optimum.success and math.isfinite(optimum.fun) and optimum.fun < objective(term[2]):
                theta = float(optimum.x)
                # The scalar minimizer stops at about sqrt(eps) * |theta|.
                # Polish near-exact fits so roundoff at a known zero does not
                # make the correct law appear to violate a sign constraint.
                if optimum.fun <= 1e-5 * np.linalg.norm(y):
                    def errors_at(point):
                        values = residual(point[0])
                        if values is None:
                            raise ValueError("rank changed at refined knot")
                        return values

                    try:
                        local = least_squares(errors_at, [theta], bounds=([low], [high]),
                                              max_nfev=12, xtol=1e-14, gtol=1e-14)
                        if objective(local.x[0]) < optimum.fun:
                            theta = float(local.x[0])
                    except (ValueError, np.linalg.LinAlgError):
                        pass  # Keep the bounded, full-rank fit.
                term[2] = theta
        if structure != start["terms"]:
            improved = fit((), "refined", structure)
            if improved:
                pool.append(improved)
        if len(start["terms"]) > 1:
            multi += 1
            if multi >= 6:
                break
    # Prefer the shortest equation within a predeclared practical tolerance.
    best = min(pool, key=rank)["calibration_rmse"]
    tolerance = max(1e-12, gain / 10)
    winner = min((m for m in pool if m["calibration_rmse"] <= best + tolerance),
                 key=lambda m: (len(m["terms"]), *rank(m)))
    reference = min(references, key=rank)
    # Suggest a new measurement near disagreement, without querying the holdout.
    p1, p2 = _predict(b, winner), _predict(b, reference)
    i = int(np.argmax(abs(p1-p2)))
    witness = dict(calibration_id=data["calibration"][i]["id"], x=u[i].tolist(),
                   candidate=float(p1[i]), reference=float(p2[i]), observed=float(v[i]))
    from . import failure_modes
    study = dict(test_ids=[r["id"] for r in data["calibration"]],actual=v.tolist(),
                 predictions={"reference":p2.tolist()})
    screen = failure_modes.discover(study,"reference","rmse",True,inputs=b,names=names)
    return dict(features=names, scales=scales.tolist(), minimum_gain=gain, failure_directions=screen,
                fit_range=[x.min(axis=0).tolist(), x.max(axis=0).tolist()], rules=rules,
                calibration_overlap=repeated, counts=counts, candidate=winner, reference=reference, references=references,
                alternatives=sorted((m for m in pool if m is not winner), key=rank)[:2],
                disagreement=witness, normalization="z_name = name / scales[j]，顺序见 features。",
                scope="建议在分歧附近独立复测。仅作结构假设，非学术首创证明。形状检查限于样本与邻近探针。")


def evaluate(plan, development, holdout):
    import numpy as np
    if set(holdout) != {"kind", "test"} or holdout["kind"] != "model_discovery":
        raise ValueError("留出文件只允许 kind 和 test。")
    seen = {row["id"] for group in ("fit", "calibration") for row in development[group]}
    x, y = _rows(holdout["test"], len(plan["features"]), 3, seen)
    z = x / plan["scales"]
    cand, ref = plan["candidate"], plan["reference"]
    pred, base = _predict(z, cand), _predict(z, ref)
    e, r = pred - y, base - y
    loss, old = _rmse(e), _rmse(r)
    gain = old - loss
    violations = {key: code for key in ("candidate", "reference")
                  if (code := _screen(z, plan[key], plan["rules"]))}
    ok = not violations
    known = _observations(development["fit"]) | _observations(development["calibration"])
    observed = _observations(holdout["test"])
    overlap = len(observed & known)
    duplicate = len(y) - len(observed)
    independent = not (overlap or duplicate or plan["calibration_overlap"])
    supported = ok and independent and gain > 1e-12 * max(1, old) and gain >= plan["minimum_gain"]
    lo, hi = plan["fit_range"]
    shifted = ((x < lo) | (x > hi)).any(axis=1)
    warnings = [] if independent else ["发现同值样本。核对分组或重复测量来源，暂不支持独立增益。"]
    # Drop the observation that contributes the most to the squared-error lead.
    # Recompute instead of subtracting nearly equal sums.
    j = int(np.argmax(r*r - e*e))
    reduced_gain = _rmse(np.delete(r, j)) - _rmse(np.delete(e, j))
    stable = reduced_gain > 1e-12 * max(1, old) and reduced_gain >= plan["minimum_gain"]
    if supported and not stable:
        warnings.append("去掉贡献最大的一个样本后不再达标，不应宣称稳定改善。")
    subsets = {}
    for name, mask in [("in_range", ~shifted), ("outside_fit_range", shifted)]:
        if mask.any():
            subsets[name] = dict(n=int(mask.sum()), rmse=_rmse(e[mask]), reference_rmse=_rmse(r[mask]))
    if shifted.any():
        warnings.append("部分输入超出拟合范围。须分别报告域内和外推的表现。")
    losses = [name for name, v in subsets.items() if v["rmse"] > v["reference_rmse"] + 1e-12]
    if losses:
        warnings.append("以下分区误差高于预选参照，不能宣称全域改善：" + ", ".join(losses))
    consistent = bool(supported and stable and not losses)
    i = int(np.argmax(abs(e)-abs(r)))
    return dict(kind="model_discovery", ok=ok, violations=violations, n=len(y),
                test_ids=[r["id"] for r in holdout["test"]],
                predictions=pred.tolist(), reference_predictions=base.tolist(),
                rmse=loss, reference_rmse=old, gain=gain, minimum_gain=plan["minimum_gain"],
                meets_threshold=supported, reference=ref["family"], formula=cand["formula"],
                test_overlap=overlap, test_duplicates=duplicate, calibration_overlap=plan["calibration_overlap"],
                warnings=warnings, extrapolated=int(shifted.sum()), by_range=subsets,
                regions_worse_than_reference=losses, passes_stability_checks=consistent,
                recommendation=("可在受测范围讨论改进，须另行验证机理。" if consistent else
                                "保留既定基准并报告反例。若改变结构、域或策略，须在新留出集验证。"),
                drop_largest_contributor=dict(id=holdout["test"][j]["id"], gain=reduced_gain,
                                               still_meets_threshold=bool(supported and stable)),
                case_losses=int((abs(e) > abs(r) + 1e-12).sum()),
                worst_relative_case=dict(id=holdout["test"][i]["id"], actual=float(y[i]),
                                         predicted=float(pred[i]), reference=float(base[i])),
                scope="删点检查针对平方误差差值贡献最大的一点。未达门槛须保留负结果。不可推断因果、统计显著或学术首创。")

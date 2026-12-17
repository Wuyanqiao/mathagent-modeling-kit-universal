"""Recompute competing references under a common information set or a common feasible set."""
from __future__ import annotations

from fractions import Fraction
from hashlib import sha256
import json
import math
from statistics import fmean, median


def example():
    series = [20 + t // 4 + (0, 6, 2, -2)[t % 4] for t in range(32)]
    return dict(kind="baseline_arena", task="forecast", series=series, season=4,
                calibration_start=12, test_start=24, horizon=1,
                candidate=dict(predictions=[series[t - 4] for t in range(24, 32)],
                               available_until=list(range(23, 31))))


def guide():
    return {
        "forecast": example(),
        "inventory": dict(example(), task="inventory", capacity=30, shortage_cost=5, surplus_cost=1,
                          scenario_ids=["regular", "peak", "regular", "regular"] * 2,
                          candidate=dict(predictions=[27] * 8, available_until=list(range(23, 31)))),
        "knapsack": dict(kind="baseline_arena", task="knapsack", capacity=50,
                         items=[dict(id="A", weight=10, value=60), dict(id="B", weight=20, value=100),
                                dict(id="C", weight=30, value=120)], candidate=dict(items=["A", "B"])),
    }


def _fields(row, allowed):
    if not isinstance(row, dict) or set(row) - set(allowed):
        raise ValueError("需要对象，支持字段为 " + ", ".join(allowed))


def _int(x, name, minimum=1):
    if type(x) is not int or not minimum <= x <= 10**15:
        raise ValueError(f"{name} 需要不小于 {minimum}、不超过 10^15 的整数。")
    return x


def _number(x):
    if type(x) not in (int, float) or not -1e60 <= x <= 1e60:
        raise ValueError("请提供有限数值，绝对值超过 10^60 时先换算单位。")
    return float(x)


def _ridge(y, h):
    """Direct h-step ridge with two lagged levels and unpenalized intercept."""
    # Each row uses a target already observed at this origin. Scale all three
    # columns by the same local scale to make the penalty unit independent.
    center = fmean(y)
    scale = max(abs(x - center) for x in y)
    if not scale:
        return center
    z = [(x - center) / scale for x in y]
    a, b, c = z[1:-h], z[:-h-1], z[h+1:]
    ma, mb, mc = fmean(a), fmean(b), fmean(c)
    aa = bb = 0.03 * len(a)
    ab = ac = bc = 0.
    for x, w, v in zip(a, b, c):
        x, w, v = x - ma, w - mb, v - mc
        aa += x * x
        bb += w * w
        ab += x * w
        ac += x * v
        bc += w * v
    det = aa * bb - ab * ab
    slope1, slope2 = (bb * ac - ab * bc) / det, (aa * bc - ab * ac) / det
    return center + scale * (mc + slope1 * (z[-1] - ma) + slope2 * (z[-2] - mb))


def _references(y, start, h, season, inventory):
    """At target t only observations through t-h can affect any action."""
    predictions = {}
    errors = []
    for t in range(start, len(y)):
        origin = t - h
        recent = y[max(0, origin - 127):origin + 1]
        # A short trend and a slowly adapting level/trend have different failure modes.
        tail = recent[-8:]
        middle = (len(tail) - 1) / 2
        slope = math.fsum((i - middle) * v for i, v in enumerate(tail)) / sum(
            (i - middle)**2 for i in range(len(tail)))
        level, trend = recent[0], 0.
        for value in recent[1:]:
            previous = level
            level = .45 * value + .55 * (level + trend)
            trend = .2 * (level - previous) + .8 * trend
        row = dict(persistence=recent[-1], rolling_median=median(recent),
                   local_trend=fmean(tail) + (middle + h) * slope,
                   holt=level + h * trend, ridge_ar2=_ridge(recent, h))
        if season:
            cycles = (h + season - 1) // season
            same_phase = t - cycles * season
            row["seasonal_naive"] = y[same_phase]
            row["seasonal_drift"] = y[same_phase] + cycles * (y[same_phase] - y[same_phase - season])
        # Only score residuals once the target has been revealed, including when h > 1.
        anchor = "seasonal_naive" if season else "persistence"
        if origin >= start:
            errors.append(y[origin] - predictions[anchor][origin - start])
        if inventory:
            row[anchor] = min(inventory[0], row[anchor])
        correction = median(errors[-32:]) if errors else 0
        row["adaptive_bias"] = row[anchor] + correction
        if inventory:
            capacity, shortage, surplus = inventory

            def quantile(sample):
                # Smallest empirical quantile minimizing the asymmetric absolute cost.
                rank = math.ceil(len(sample) * shortage / (shortage + surplus))
                return sorted(sample)[max(0, min(len(sample), rank) - 1)]

            row["critical_fractile"] = quantile(recent)
            row["recent_fractile"] = quantile(recent[-16:])
            row["residual_fractile"] = row[anchor] + quantile(errors[-32:]) if errors else quantile(recent)
            row = {k: min(capacity, max(0., v)) for k, v in row.items()}
        for key, value in row.items():
            predictions.setdefault(key, []).append(value)
    return predictions


def _submitted(row, targets, h, inventory):
    _fields(row, ("predictions", "available_until", "fit_until", "feature_available_at"))

    def vector(values, name):
        if not isinstance(values, list) or len(values) != len(targets):
            raise ValueError(f"{name} 必须按目标下标 {targets.start} 至 {targets.stop - 1} 逐点对齐。")
        if name == "predictions":
            return [_number(x) for x in values]
        return [_int(x, name, 0) for x in values]

    pred = vector(row.get("predictions"), "predictions")
    available = vector(row.get("available_until"), "available_until")
    features = row.get("feature_available_at", {})
    if not isinstance(features, dict) or any(not isinstance(k, str) or not k.strip() for k in features):
        raise ValueError("feature_available_at 按变量登记可用时点。")
    windows = [vector(v, "feature_available_at") for v in features.values()]
    if "fit_until" in row:
        windows.append(vector(row["fit_until"], "fit_until"))
    invalid = [t for i, t in enumerate(targets) if available[i] > t - h
               or any(w[i] > available[i] for w in windows)
               or (inventory and not 0 <= pred[i] <= inventory[0])]
    return pred, invalid


def _rolling(p):
    fields = ("kind", "task", "series", "calibration_start", "test_start", "horizon", "season",
              "stage", "selection_id", "candidate", "references", "metric", "scenario_ids")
    if p["task"] == "inventory":
        fields += ("capacity", "shortage_cost", "surplus_cost")
    _fields(p, fields)
    if not isinstance(p.get("series"), list) or not 1 <= len(p["series"]) <= 20000:
        raise ValueError("series 需要按等间隔时点排列，最多 20000 个观测。")
    y = [_number(v) for v in p["series"]]
    start = _int(p.get("calibration_start"), "calibration_start")
    test = _int(p.get("test_start"), "test_start")
    h = _int(p.get("horizon", 1), "horizon")
    season = _int(p["season"], "season", 2) if "season" in p else None
    if h > 120 or start - h + 1 < max(h + 5, 2 * (season or 0)):
        raise ValueError("预测步长上限 120。首轮历史需覆盖至少 horizon+5 个观测，有季节时还需覆盖两个完整周期。")
    # A calibration label must already be known at the FIRST test decision.
    end = test - h + 1
    select = p.get("stage", "evaluate") == "select"
    if end - start < 3 or p.get("stage", "evaluate") not in ("select", "evaluate"):
        raise ValueError("stage 取 select 或 evaluate。首次测试决策前至少要有 3 个可评分的校准目标。")
    if select and (len(y) != end or {"candidate", "selection_id", "scenario_ids"}.intersection(p)):
        raise ValueError(f"select 只接收前 {end} 个观测及同段参照，不接收候选或已有 selection_id。")
    if not select and len(y) < test + 2:
        raise ValueError("evaluate 至少需要两个完整测试目标。")
    inventory = None
    if p["task"] == "inventory":
        inventory = tuple(_number(p.get(k)) for k in ("capacity", "shortage_cost", "surplus_cost"))
        if min(inventory) <= 0 or min(y) < 0 or p.get("metric", "mean_cost") != "mean_cost":
            raise ValueError("各期独立备货需正容量和正的单位短缺、过量成本，需求非负，使用 mean_cost。")
        metric = "mean_cost"
    else:
        metric = p.get("metric", "mae")
        if metric not in ("mae", "rmse"):
            raise ValueError("同一回测使用统一指标 mae 或 rmse。")

    def losses(actual, pred):
        if inventory:
            _, under, over = inventory
            return [max(under * (x - v), over * (v - x)) for x, v in zip(actual, pred)]
        return [abs(x - v) for x, v in zip(actual, pred)]

    def score(values):
        return math.sqrt(fmean(x*x for x in values)) if metric == "rmse" else fmean(values)

    scope = ("零基下标，等间隔、即时公布，逐点滚动更新。只用首次测试决策时已公布的校准真值选方法。"
             "供稿预测的截止时间由提交者声明，另查原始脚本及调参记录。得分差不证明统计显著或跨任务优势。")
    if inventory:
        scope += "各期独立备货，无跨期库存。成本为单位损失乘短缺量或过量，完全信息值只作下界。"
    result = dict(kind=p["kind"], task=p["task"], ok=True, metric=metric, scope=scope,
                  selected=None, evaluation=None, warnings=[])
    pred = _references(y, start, h, season, inventory)
    extra = p.get("references", {})
    if not isinstance(extra, dict) or len(extra) > 12:
        raise ValueError("references 可追加至多 12 个同信息、同口径的专业对照。")
    if any(not isinstance(k, str) for k in extra):
        raise ValueError("对照名称必须是字符串。")
    cut = end - start
    provenance = {}
    for name, spec in sorted(extra.items()):
        if not name.strip() or name.strip() != name or name in pred:
            raise ValueError("对照名称不能为空或与内置方法重名。")
        pred[name], bad = _submitted(spec, range(start, len(y)), h, inventory)
        if bad:
            return dict(result, ok=False, reason=f"{name} 越过信息截止或容量约束。", invalid_targets=bad)
        provenance[name] = [spec["available_until"][:cut], spec.get("fit_until", [])[:cut],
                            {k: v[:cut] for k, v in spec.get("feature_available_at", {}).items()}]
    scores = {k: score(losses(y[start:end], values[:cut])) for k, values in pred.items()}
    selected = min(scores, key=scores.get)
    # Fingerprint the pre-test protocol and forecasts, excluding all test outcomes and candidate data.
    lock = [p["task"], metric, inventory, y[:end], start, test, h, season, selected,
            [(k, v[:cut]) for k, v in pred.items()], provenance]
    selection_id = sha256(json.dumps(lock, separators=(",", ":"), sort_keys=True).encode()).hexdigest()
    if "selection_id" in p and p["selection_id"] != selection_id:
        raise ValueError("selection_id 与给定数据的校准选择不一致。请检查切分、参照、指标和参数。")
    result.update(selected=selected, selection_id=selection_id,
                  calibration=dict(first=start, last=end - 1, count=cut, scores=scores,
                                   embargoed_targets=list(range(end, test)), tie_order=list(scores)))
    if select:
        return result
    warnings = result["warnings"]
    if "selection_id" not in p:
        warnings.append("已按前缀重算选择。预登记时请先用 stage=select 保存 selection_id，再用完整序列核对。")
    if len(y) - test < 20:
        warnings.append("测试时点较少，仅作描述性比较。")
    actual = y[test:]
    test_scores = {k: score(losses(actual, v[test-start:])) for k, v in pred.items()}
    hindsight = min(test_scores, key=test_scores.get)
    frozen = pred[selected][test-start:]
    baseline = losses(actual, frozen)
    report = dict(first=test, last=len(y)-1, count=len(actual), scores=test_scores, candidate=None,
                  selected_predictions=frozen, selected_score=test_scores[selected],
                  worst_target=test + baseline.index(max(baseline)), worst_loss=max(baseline),
                  retrospective_best=hindsight, retrospective_gap=test_scores[selected]-test_scores[hindsight])
    result["evaluation"] = report
    if report["retrospective_gap"] > 0:
        warnings.append("测试段有更优参照。保留校准段冻结的选择，后验最低误差仅供诊断。")
    if inventory:
        report["perfect_information_lower_bound"] = fmean(
            max(0., x - inventory[0]) * inventory[1] for x in actual)
    groups = {}
    if "scenario_ids" in p:
        labels = p["scenario_ids"]
        if not isinstance(labels, list) or len(labels) != len(actual):
            raise ValueError("scenario_ids 需为每个测试时点各提供一个场景。")
        for i, key in enumerate(labels):
            if not isinstance(key, str) or not key.strip() or key.strip() != key:
                raise ValueError("场景名需为非空字符串。")
            groups.setdefault(key, []).append(i)
        if len(groups) > 100:
            raise ValueError("最多支持 100 个场景。")
        report["scenarios"] = {
            key: dict(count=len(ids), selected_score=score([baseline[i] for i in ids]))
            for key, ids in groups.items()
        }
    if "candidate" not in p:
        warnings.append("未提供候选预测，只能报告基线。")
        return result
    candidate, bad = _submitted(p["candidate"], range(test, len(y)), h, inventory)
    if bad:
        return dict(result, ok=False, reason="候选越过信息截止或容量约束。", invalid_targets=bad)
    errors = losses(actual, candidate)
    excess = [x - b for x, b in zip(errors, baseline)]
    value = score(errors)
    gain = test_scores[selected] - value
    report["candidate"] = dict(score=value, gain=gain, better=gain > 0,
                               beats_all=value < test_scores[hindsight],
                               wins=sum(v < 0 for v in excess), losses=sum(v > 0 for v in excess),
                               worst_target=test + excess.index(max(excess)), worst_excess=max(excess),
                               point_loss="cost" if inventory else "absolute_error")
    if groups:
        for key, ids in groups.items():
            row = report["scenarios"][key]
            cost = score([errors[i] for i in ids])
            row.update(candidate_score=cost, gain=row["selected_score"] - cost)
        worst = min(groups, key=lambda name: report["scenarios"][name]["gain"])
        report["candidate"]["worst_scenario"] = worst
        if gain > 0 and report["scenarios"][worst]["gain"] < 0:
            warnings.append(f"总体改善但在 {worst} 场景退化。场景切分仅用于诊断。")
    if inventory:
        for label, actions in [("selected", frozen), ("candidate", candidate)]:
            report[label + "_risk"] = dict(
                shortage_units=math.fsum(max(0., x-q) for x, q in zip(actual, actions)),
                surplus_units=math.fsum(max(0., q-x) for x, q in zip(actual, actions)),
                shortage_periods=sum(x > q for x, q in zip(actual, actions)))
    if gain <= 0:
        warnings.append("候选未优于冻结参照，保留负结果。")
    elif not report["candidate"]["beats_all"]:
        warnings.append("候选优于冻结参照，但未超越测试段全部参照。")
    if max(excess) > 0:
        warnings.append("部分时点候选损失更大，需报告最差时点和适用条件。")
    return result


def _exact(items, capacity):
    """0/1 dynamic program, reconstructing the witness from per-row improvement bits."""
    unit = math.gcd(*(row["weight"] for row in items)) or 1
    size = min(capacity, sum(row["weight"] for row in items)) // unit
    if size > 200000 or (size + 1) * len(items) > 5000000:
        return None
    best = [0] * (size + 1)
    steps = []
    for row in items:
        weight = row["weight"] // unit
        take = bytearray(size + 1)
        for j in range(size, weight - 1, -1):
            value = best[j - weight] + row["value"]
            if value > best[j]:
                best[j] = value
                take[j] = 1
        steps.append(take)
    j = size
    ids = []
    for row, take in zip(reversed(items), reversed(steps)):
        if take[j]:
            ids.append(row["id"])
            j -= row["weight"] // unit
    return ids[::-1]


def _knapsack(p):
    _fields(p, ("kind", "task", "capacity", "items", "candidate"))
    capacity = _int(p.get("capacity"), "capacity")
    rows = p.get("items")
    if not isinstance(rows, list) or not 1 <= len(rows) <= 10000:
        raise ValueError("需提供 1 至 10000 件物品。")
    by_id = {}
    for row in rows:
        _fields(row, ("id", "weight", "value"))
        key = row.get("id")
        if not isinstance(key, str) or not key.strip() or key.strip() != key or key in by_id:
            raise ValueError("物品编号必须非空且唯一。")
        _int(row.get("weight"), "weight")
        _int(row.get("value"), "value", 0)
        by_id[key] = row

    def score(ids):
        if (not isinstance(ids, list) or any(not isinstance(i, str) or i not in by_id for i in ids)
                or len(set(ids)) != len(ids)):
            raise ValueError("0-1 背包必须按物品编号提交，每件最多使用一次。")
        weight = sum(by_id[i]["weight"] for i in ids)
        return dict(items=ids, weight=weight, feasible=weight <= capacity,
                    value=sum(by_id[i]["value"] for i in ids))

    fit = [r for r in rows if r["weight"] <= capacity]
    ordered = sorted(fit, key=lambda r: Fraction(r["value"], r["weight"]), reverse=True)
    greedy, left = [], capacity
    upper, residual = 0, capacity
    for row in ordered:
        w, v = row["weight"], row["value"]
        if w <= left:
            greedy.append(row["id"])
            left -= w
        # After dropping impossible items the divisible relaxation is still an
        # upper bound. At most one fraction occurs, and the objective is integral.
        used = min(w, residual)
        upper += used * v // w
        residual -= used
    single = [max(fit, key=lambda r: r["value"])["id"]] if fit else []
    methods = dict(density=score(greedy), best_single=score(single))
    solution = _exact(fit, capacity)
    if solution is not None:
        methods["exact_dp"] = score(solution)
        selected = "exact_dp"
    else:
        selected = max(methods, key=lambda k: methods[k]["value"])
    lower = methods[selected]["value"]
    bound = lower if solution is not None else upper
    report = dict(methods=methods, selected_score=lower, fractional_upper_floor=upper,
                  lower_bound=lower, upper_bound=bound, candidate=None)
    warnings = []
    ok = True
    if solution is None:
        warnings.append("状态规模超出精确动态规划预算，使用可行参照与整数上界。")
    if "candidate" in p:
        _fields(p["candidate"], ("items",))
        trial = score(p["candidate"].get("items"))
        report["candidate"] = trial
        ok = trial["feasible"]
        if ok:
            gain = trial["value"] - lower
            report["lower_bound"] = max(lower, trial["value"])
            trial.update(gain=gain, better=gain > 0, optimality_gap_upper=bound - trial["value"],
                         optimality_gap_lower=report["lower_bound"] - trial["value"])
            if gain < 0:
                warnings.append("候选可行但劣于所选参照。")
        else:
            warnings.append("候选总重量超过容量，不能比较目标值。")
    else:
        warnings.append("未提交候选物品编号，只报告参照和界。")
    report["optimal_value_certified"] = bound == report["lower_bound"]
    return dict(kind=p["kind"], task=p["task"], ok=ok, selected=selected,
                metric="max_value", evaluation=report, warnings=warnings,
                scope="单容量整数 0-1 背包，价值非负。上下界重合可确认最优值，不能推出解唯一或适用于额外约束。")


def check(p):
    if isinstance(p, dict) and p.get("kind") == "baseline_arena":
        if p.get("task") in ("forecast", "inventory"):
            return _rolling(p)
        if p.get("task") == "knapsack":
            return _knapsack(p)
    raise ValueError("kind 使用 baseline_arena，task 取 forecast、inventory 或 knapsack。")

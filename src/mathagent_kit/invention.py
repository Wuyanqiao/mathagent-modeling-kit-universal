"""Suggest arguments a bespoke figure could test, not finished designs.

Each suggestion starts at an identity, a constraint or a possible counterexample.
No dataset-specific column matching, fitting, sampling or automatic approval.
The public input is the same read_frame / propose pair used by studio.
"""

from __future__ import annotations

from fractions import Fraction

import numpy as np
import pandas as pd

from .lens import _native, _numeric


def _idea(key, question, facts, construction, falsifier, limits):
    return dict(
        id=key, question=question, evidence=facts, construction=construction,
        falsifier=falsifier, limits=limits,
    )


def _rows(frame, b, roles):
    names = roles.split()
    cols = [b.get(r) for r in names]
    if len(set(cols)) != len(cols) or any(c not in frame or not _numeric(frame[c]) for c in cols):
        return None
    data = frame[cols].to_numpy(dtype=float, na_value=np.nan, copy=True)
    # Do not silently coalesce distinct integer amounts into the same float.
    if any(pd.api.types.is_integer_dtype(frame[c]) and
           ((frame[c] > 2**53) | (frame[c] < -(2**53))).any() for c in cols):
        return None
    data[~np.isfinite(data)] = np.nan
    return pd.DataFrame(data, columns=names, index=frame.index)


def _pair_counts(x, y, gap=0., tol=0.):
    """All unordered pairs with dx > gap. Return total, dy > tol, dy < -tol.

    Sweep in x, indexing eligible predecessors by y in a Fenwick tree.
    O(n log n) operations and O(n) memory even with repeated coordinates.
    """
    order = np.argsort(x)
    x, y = x[order], y[order]
    values, ranks = np.unique(y, return_inverse=True)
    ranks = ranks.reshape(-1).tolist()
    tree = [0] * (len(values) + 1)

    def prefix(k):
        count = 0
        while k:
            count += tree[k]
            k &= k - 1
        return count

    ends = np.searchsorted(x, x - gap, side="left")
    left = np.searchsorted(values, y - tol, side="left")
    right = np.searchsorted(values, y + tol, side="right")
    seen = up = down = 0
    for stop, lo, hi in zip(ends.tolist(), left.tolist(), right.tolist()):
        while seen < stop:
            i = ranks[seen] + 1
            while i < len(tree):
                tree[i] += 1
                i += i & -i
            seen += 1
        up += prefix(lo)
        down += seen - prefix(hi)
    return int(ends.sum()), up, down


def _ratio(frame, b):
    raw = b.get("numerator")
    q = _rows(frame, b, "denominator y numerator" if raw else "denominator y")
    if q is None:
        return
    q = q.dropna()
    facts = dict(n=len(q), missing=len(frame) - len(q), nonpositive=int((q <= 0).any(axis=1).sum()))
    if not len(q):
        return
    if not facts["nonpositive"]:
        d, r = np.log(q.denominator.to_numpy()), np.log(q.y.to_numpy())
        p = d + r
        if raw:
            # Verify scale only. Percentages, rates per 1000 and fractions are
            # not interchangeable, nor do we infer a unit from an apparent fit.
            shift = p - np.log(q.numerator.to_numpy())
            facts["log_scale_span"] = float(np.ptp(shift))
            facts["scale_consistent"] = bool(facts["log_scale_span"] <= np.log1p(1e-8))
    if facts["nonpositive"] or not facts.get("scale_consistent", True):
        return _idea(
            "ratio_check", "比值与原量能否用同一个倍率换算？", facts,
            "先列出零负值和缺测，再将分母乘比值与实测分子对照。只在有效正值上核对换算因子。",
            "逐行复算比值，核对计量期、倍率与取整，明确允许误差后再判断。",
            "当前不能套用正值倍数分区，不删异常行或把换算差异当作机制。",
        )
    if len(q) < 4 or np.ptp(d) == 0 or np.ptp(r) == 0:
        return
    # With positive amounts, if D rises and N = R*D does not,
    # R must fall. There is no need to materialise the triangular pair table.
    tol = np.log1p(1e-10)
    pairs, _, lower = _pair_counts(d, r, 2 * tol, tol)
    _, higher, _ = _pair_counts(d, p, 2 * tol, tol)
    if not pairs:
        return
    facts.update(
        comparable=pairs, denominator_ties=len(q) * (len(q) - 1) // 2 - pairs,
        numerator_not_higher=pairs - higher, higher_but_rate_lower=lower + higher - pairs,
        rate_not_lower=pairs - lower, log_tolerance=tol,
    )
    return _idea(
        "ratio_geometry", f"{b['denominator']} 更大时，绝对量更高与 {b['y']} 更低能否同时成立？", facts,
        "用 N=分母×比值核对等比线，再按分母由小到大比较每一对。以分母和 N 的对数增量作两轴，"
        "零线至等增量线之间对应绝对量升、比值降。按分母跨度重算各区计数和行内比例。",
        "用原始分子独立复算三区，检查近似并列和极端规模。对数差在容差内视作并列，分母用双倍容差。",
        "N 只是按输入倍率还原的代理量，需核实单位和分子定义。配对共享记录，不能把配对数量当独立样本数。",
    )


def _response(frame, b):
    table = _rows(frame, b, "x y response")
    if table is None:
        return
    # Sparse coordinates only. Do not allocate the Cartesian product or
    # interpolate across an absent observation, even on an irregular mesh.
    groups = table.dropna(subset=["x", "y"]).groupby(["y", "x"], sort=True).response
    nodes = groups.agg(["size", "count", "min", "max"]).reset_index()
    xs, ys = np.unique(nodes.x), np.unique(nodes.y)
    nx, ny = len(xs), len(ys)
    valid = (nodes["size"] == nodes["count"]).to_numpy()
    if min(nx, ny) < 2 or valid.sum() < 3:
        return
    ix = np.searchsorted(xs, nodes.x)
    iy = np.searchsorted(ys, nodes.y)
    ids = iy * nx + ix
    facts = dict(
        n=len(table), x_levels=nx, y_levels=ny, nodes=len(ids), unobserved=nx * ny - len(ids),
        repeated_nodes=int((nodes["size"] > 1).sum()), incomplete_nodes=int((~valid).sum()),
        missing_coordinates=len(table) - int(nodes["size"].sum()),
    )

    def neighbors(offset, inside):
        j = np.minimum(np.searchsorted(ids, ids + offset), len(ids) - 1)
        return j, inside & (ids[j] == ids + offset) & valid & valid[j]

    east, horizontal = neighbors(1, ix < nx - 1)
    north, vertical = neighbors(nx, iy < ny - 1)
    threshold = b.get("threshold")
    if threshold is not None:
        passed, failed = (
            (nodes["max"] <= threshold, nodes["min"] > threshold)
            if b["sense"] == "<=" else (nodes["min"] >= threshold, nodes["max"] < threshold)
        )
        state = np.where(valid, passed.to_numpy(int) - failed.to_numpy(int), 0)
        facts.update(
            threshold=threshold, sense=b["sense"], threshold_source=b["threshold_source"],
            pass_all=int((state > 0).sum()), fail_all=int((state < 0).sum()),
            mixed=int(((state == 0) & valid).sum()),
        )
        for axis, j, mask in (("x", east, horizontal), ("y", north, vertical)):
            flips = np.flatnonzero(mask & (state * state[j] == -1))
            facts[axis + "_flips"] = len(flips)
            if len(flips):
                # First in (y, x) order. Never select the largest jump.
                i = flips[0]
                facts[axis + "_example"] = [
                    dict(x=nodes.x[k], y=nodes.y[k], low=nodes["min"][k], high=nodes["max"][k])
                    for k in (i, j[i])
                ]
        return _idea(
            "response_boundary", f"{b['response']} {b['sense']} {threshold} 在哪些输入组合上成立？", facts,
            f"在 {b['x']} × {b['y']} 实测坐标标记达标、未达标、重复结果跨界和缺测。"
            "沿固定另一输入的剖面对齐响应范围与阈值。用括号标出相邻已测点异侧的区间，无相邻点时只标实测状态。",
            "逐点用原始响应复判，特别检查恰等于阈值和重复测量。若另有备选动作，逐动作核对达标与成本再画切换带。",
            "相邻异侧不证明中间有唯一交点。不得跨缺测连线，空白并不代表不可行，未核验约束不宣称最优。",
        )

    single = nodes["size"].to_numpy() == 1
    corners = np.flatnonzero(horizontal & vertical & vertical[east] & horizontal[north]
                             & single & single[east] & single[north] & single[north[east]])
    if not len(corners):
        return
    z = nodes["min"].to_numpy()
    delta = z[east] - z
    interaction = delta[north[corners]] - delta[corners]
    if not np.isfinite(interaction).all():
        return
    facts.update(
        rectangles=len(corners), contrast_range=[interaction.min(), interaction.max()],
        opposite_x_changes=int(np.sum(np.sign(delta[corners]) * np.sign(delta[north[corners]]) < 0)),
    )
    return _idea(
        "interaction", f"改变 {b['x']} 时，{b['response']} 的变化是否依赖 {b['y']}？", facts,
        "在相邻四角齐全且每点只有一次观测的格内，计算上边从左到右的变化减下边同向变化。"
        "用零心对称色标显示差中之差，对照共轴原始剖面，标明两轴实际间距。",
        "对调两轴重算四角差，结果应一致。用不同跨度时先核对单位和步长，检查方向是否仍成立。",
        "相邻格共享观测，原始差值随步长变化，不能当作混合偏导、因果效应或显著性。",
    )


def _switches(frame, b, findings):
    # Reuse feasibility checks, including a profile that flags infeasible rows.
    if "nondominated" not in findings or findings["nondominated"]["metrics"]["efficient_points"] < 2:
        return
    q = _rows(frame, b, "x y")
    if q is None:
        return
    q = q.dropna()
    # Change signs so cost is minimized and gain maximized.
    sign = [1 if b["directions"][0] == "min" else -1, 1 if b["directions"][1] == "max" else -1]
    cost, gain = (q.to_numpy() * sign).T
    order = np.lexsort((-gain, cost))
    keep = np.r_[True, np.diff(np.maximum.accumulate(gain[order])) > 0]
    frontier = order[keep]
    if len(frontier) != findings["nondominated"]["metrics"]["efficient_points"]:
        return

    # Upper concave envelope. Remove a point only if strictly below a chord.
    # Exact decimal slopes preserve multi-way ties at a single penalty.
    stack, slopes = [], []
    for i in frontier:
        c, g = Fraction(str(cost[i])), Fraction(str(gain[i]))
        while stack:
            slope = (g - stack[-1][1]) / (c - stack[-1][0])
            if not slopes or slopes[-1] >= slope:
                slopes.append(slope)
                break
            stack.pop()
            slopes.pop()
        stack.append((c, g, i))
    if not slopes:
        return
    # Do not report an overflowing or underflowing threshold as zero.
    if slopes[-1] < Fraction(5e-324) or slopes[0] > Fraction(float(np.finfo(float).max)):
        return
    unique = sorted(set(slopes))
    k = len(slopes) // 2
    facts = dict(
        n=len(q), missing=len(frame) - len(q), directions=b["directions"], sign=sign,
        pareto=len(frontier), unsupported=len(frontier) - len(stack),
        at_tie_only=len(slopes) - len(unique), distinct_switches=len(unique),
        penalty_range=[float(unique[0]), float(unique[-1])],
        example=dict(penalty=float(slopes[k]),
                     xy=[q.iloc[stack[j][2]].tolist() for j in (k, k + 1)]),
    )
    return _idea(
        "switch_cost", f"每单位 {b['x']} 折算多少 {b['y']} 时，首选方案才会改变？", facts,
        "按 sign 将 x、y 转为越小越好的成本 C 和越大越好的收益 G。在可行前沿标出上凹包，"
        "按相邻斜率 ΔG/ΔC 画最大化 G−λC 的切换带，标出仅在临界值并列和从不入选的非支配点。",
        "在每个临界值及两侧对所有可行记录直接枚举评分，核对并列，再改变单位并同步换算 λ。",
        "只对 λ>0 的线性折算和已观测可行点成立，权重需决策者确认，线段内部未必可行。",
    )


def _composition(frame, b, proposal):
    q = _rows(frame, b, "x y")
    if q is None:
        return
    keys = list(dict.fromkeys(b[r] for r in ("group", "facet") if r in b))
    screened = 0
    if not keys:
        keys = [f["columns"][-1] for f in proposal["findings"] if f["id"].startswith("possible_reversal/")]
        if len(keys) != 1:
            return
        screened = len(proposal["profile"]["strata_screen"])
    if b["x"] in keys or b["y"] in keys:
        return
    q = q[frame[keys].notna().all(axis=1)].dropna()
    if len(q) < 6 or min(q.nunique()) < 2:
        return
    strata = [frame.loc[q.index, k] for k in keys]
    groups = q.groupby(strata, observed=True, sort=False)
    counts = groups.size()
    if not (2 <= len(counts) <= 24) or counts.min() < 2:
        return
    # Divide both terms by the SAME total sum-of-squares normalization.
    # A within-group correlation would have a different denominator.
    scaled = q / q.abs().max()
    z = scaled - scaled.mean()
    z /= np.sqrt((z * z).sum())
    if not np.isfinite(z.to_numpy()).all():
        return
    between = z.groupby(strata, observed=True, sort=False).transform("mean")
    within = z - between
    a, c = (float((v.x * v.y).sum()) for v in (within, between))
    common = [groups.x.min().max(), groups.x.max().min()]
    facts = dict(
        n=len(q), missing=len(frame) - len(q), by=keys, strata=len(counts), screened=screened,
        min_n=counts.min(), max_n=counts.max(), pooled_r=float((z.x * z.y).sum()),
        within_term=a, between_term=c, common_x_span=common if common[0] <= common[1] else None,
    )
    return _idea(
        "composition", f"总体关联来自 {'、'.join(keys)} 各层内部，还是层间位置差？", facts,
        "共享坐标标出原始点、各层重心与公共横轴范围。将总离差乘积和拆为层内项与层间项，"
        "都除以总体两列离差平方和的几何平均，在同一零线上展示对总体相关的带符号贡献。",
        "逐层去均值再复算层内项，核对两项之和等于总体 r。逐层留一检查方向，横轴无交集时不要外推。",
        "两项不是各层相关系数。" + ("分层来自探索筛查，须先核实依据。" if screened else "")
        + "分层不等于因果调整，无法排除混杂。",
    )


def _margin(frame, b, findings):
    cut = b["threshold"]
    compare = not b.get("response") and b.get("actual") and b.get("predicted")
    role = "response" if b.get("response") else "y"
    if compare and "errors" not in findings:
        return
    q = _rows(frame, b, "actual predicted" if compare else role)
    if q is None:
        return
    q = q.dropna()
    if len(q) < 3:
        return
    distance = (q - cut) * (1 if b["sense"] == ">=" else -1)
    if not np.isfinite(distance.to_numpy()).all():
        return
    facts = dict(n=len(q), missing=len(frame) - len(q), threshold=cut, sense=b["sense"],
                 threshold_source=b["threshold_source"])
    if compare:
        a, p = distance.actual >= 0, distance.predicted >= 0
        facts.update(
            false_pass=(~a & p).sum(), false_fail=(a & ~p).sum(),
            both_pass=(a & p).sum(), both_fail=(~a & ~p).sum(),
        )
        return _idea(
            "decision_errors", "哪些预测误差真正改变了达标判断？", facts,
            "将实测与预测都换算为同向达标余量，非负为达标。等尺度坐标以双零线划出四区，"
            "突出误放与误拒。沿实测余量分层，分别给出错判数与对应分母。",
            "在原单位上逐行复核四格表，含恰好等于界限者。另用事先允许的阈值复判，避免按结果选界。",
            "须核对数值单位和独立验证集。若为二分类标签和概率，另行确认正类，不能直接解释余量。",
        )
    v = distance[role]
    facts.update(passed=(v >= 0).sum(), at_limit=(v == 0).sum(), closest_abs_margin=v.abs().min())
    geometry = "以零为分界，正向表示达标，保留等号与并列。对照余量分布与实测达标率随界限变化的阶梯。"
    if role == "y" and "bounds" in findings and b.get("interval_kind"):
        bounds = _rows(frame, b, "y lower upper")
        if bounds is not None:
            bounds = bounds[frame[b["x"]].notna()].dropna()
            if len(bounds) and (bounds.lower <= bounds.upper).all():
                ok, miss = (
                    (bounds.upper <= cut, bounds.lower > cut)
                    if b["sense"] == "<=" else (bounds.lower >= cut, bounds.upper < cut)
                )
                facts["intervals"] = dict(
                    n=len(bounds), kind=b["interval_kind"], pass_all=ok.sum(),
                    fail_all=miss.sum(), crosses=(~ok & ~miss).sum(),
                    estimate_outside=(~bounds.y.between(bounds.lower, bounds.upper)).sum(),
                )
                geometry = ("在共用判据线上比较点估计与整个区间。分开标记全段达标、全段未达与跨界，"
                            "保留恰好压线的端点。注明区间类型、缺测与分母，不把跨界视为显著性检验。")
    return _idea(
        "margin", f"{b[role]} 距离给定界限还有多少余量？", facts,
        geometry,
        "在原始单位上独立统计达标数，对照测量精度下可能翻转的点。",
        "门槛必须有外部依据。观测频率不等于未来达标概率，不按样本反向挑选标准。",
    )


def _weight(frame, b):
    q = _rows(frame, b, "weight y")
    if q is None:
        return
    q = q.dropna()
    if len(q) < 3 or q.weight.nunique() < 2 or q.y.nunique() < 2 or (q.weight < 0).any():
        return
    scaled = q.weight / q.weight.max()
    shift = (scaled / scaled.sum() - 1 / len(q)) * (q.y - q.y.mean())
    if not np.isfinite(shift).all():
        return
    return _idea(
        "weight_shift", f"哪些观测使 {b['y']} 的加权均值偏离等权均值？",
        dict(n=len(q), missing=len(frame) - len(q), zero_weight=(q.weight == 0).sum(),
             shift=shift.sum(), positive=shift[shift > 0].sum(), negative=shift[shift < 0].sum()),
        "将归一化权重减等权份额，乘以观测值减等权均值。按原值排序，以共同零线并列每项贡献及累计偏移。",
        "独立重算两种均值之差，核对贡献和。去掉单个最大权重再算，检查结论由谁主导。",
        "先核实权重含义与目标总体。这是按有效行分解，不代替复杂抽样方差或组内分析。",
    )


def _balance(frame, b, findings):
    if "errors" in findings:
        if "brier" in findings["errors"]["metrics"]:
            return
        q = _rows(frame, b, "actual predicted")
        if q is None:
            return
        q = q.dropna()
        delta = q.actual - q.predicted
        key, text, geometry = "error_balance", "平均误差接近零是否掩盖高估和低估？", (
            "按预测水平排列实测减预测的残差，零线上下分别累计低估与高估的量，核对均误差和绝对误差。"
        )
        facts = dict(missing=len(frame)-len(q))
        limit = "需核实预测与实测同单位且评估独立，不能从样本内拟合推断未来表现。"
    elif "changes" in findings and b.get("order"):
        q = frame[[b["pair"], b["group"], b["y"]]].dropna().copy()
        q = q[np.isfinite(q[b["y"]].to_numpy(float))]
        q[b["group"]] = q[b["group"]].astype(str)
        q = q.pivot(index=b["pair"], columns=b["group"], values=b["y"]).dropna()
        first, last = map(str, b["order"])
        if first not in q or last not in q:
            return
        delta = q[last].astype(float) - q[first].astype(float)
        key, text, geometry = "pair_balance", f"{first} 到 {last} 的总体变化是否掩盖相反的个体方向？", (
            "以两次测量的均值与第二次减第一次的差作坐标，标出零线。分别累计正负变化，列出并列与失访数。"
        )
        facts = dict(incomplete=findings["changes"]["metrics"]["incomplete"], order=b["order"])
        limit = "只描述完整配对，不能据此排除失访偏差、回归均值或测量误差。"
    elif "timing" in findings and not b.get("group"):
        timing = findings["timing"]
        if timing["n"] != len(frame) or not timing["metrics"]["series"] or not timing["metrics"]["series"][0]["regular"]:
            return
        t = frame[b["time"]]
        if not _numeric(t):
            t = pd.to_datetime(t)
        delta = frame.loc[t.sort_values().index, b["y"]].astype(float).diff().iloc[1:]
        key, text, geometry = "turnover", "端点净变化掩盖了多少中途往返？", (
            "按真实时间排列水平与相邻增量，共享时间坐标。以首值为基准，分开累计上升量和下降量，核对净变化。"
        )
        facts = dict(observations=len(frame))
        limit = "只描述观测时点之间的变化，无法恢复时点内路径或识别原因，增量不是变化率。"
    else:
        return
    if len(delta) < 4 or not (delta.min() < 0 < delta.max()):
        return
    up, down = delta[delta > 0].sum(), delta[delta < 0].sum()
    if not np.isfinite([up, down, up-down]).all():
        return
    facts.update(n=len(delta), positive=up, negative=down, net=up + down,
                 gross=up - down, increases=(delta > 0).sum(), decreases=(delta < 0).sum())
    return _idea(
        key, text, facts, geometry,
        "独立复算有符号总和与绝对值之和。标出绝对变化最大的记录，检查是否由单次异常主导。", limit,
    )


def _crossing(frame, b):
    """A distributional order that changes with the threshold, at all tied values."""
    q = _rows(frame, b, "y")
    if q is None or b["group"] == b["y"]:
        return
    g = frame[b["group"]]
    if g.nunique() != 2:
        return
    groups = [np.sort(block.y.dropna().to_numpy()) for _, block in q.groupby(g, sort=False, observed=True)]
    if len(groups) != 2 or min(map(len, groups)) < 5:
        return
    a, c = groups
    levels = np.union1d(a, c)
    # Count Y >= t. Cross-multiply integers rather than comparing rounded percentages.
    da = len(a) - np.searchsorted(a, levels)
    dc = len(c) - np.searchsorted(c, levels)
    contrast = da * len(c) - dc * len(a)
    signs = np.sign(contrast[contrast != 0])
    changes = np.count_nonzero(np.diff(signs))
    if not changes:
        return
    facts = dict(n=len(a) + len(c), missing=len(q) - len(a) - len(c), levels=len(levels),
                 min_group_n=min(len(a), len(c)), reversals=changes)
    return _idea(
        "crossing", f"改变 {b['y']} 的比较门槛时，两组的超越比例是否会互换次序？", facts,
        "在所有观测取值 t 处比较各组 Y≥t 的比例，以同一横轴画阶梯和带符号的比例差。"
        "保留并列、零差区和每组有效数。越过并列后再计换向，不在跳点之间插值。",
        "在换向两侧逐组列出原始计数，剔除单个极端值重算，检查是否由稀疏尾部产生。",
        "扫描全部门槛只作描述，不能据此确定决策界限或宣称显著差异。",
    )


def _contrast(frame, b):
    q = _rows(frame, b, "x y")
    if q is None:
        return
    q = q.dropna()
    if len(q) < 10 or q.x.nunique() < 4:
        return
    x, y = q.x.to_numpy(), q.y.to_numpy()
    gap = float(np.subtract(*np.percentile(x, [75, 25])))
    if gap <= 0 or not np.isfinite(gap):
        return
    all_n, up, down = _pair_counts(x, y)
    if not up or not down:
        return
    far, rising, falling = _pair_counts(x, y, gap)
    if min(far, all_n - far) < 3:
        return
    return _idea(
        "scale_contrast", f"相隔较近和较远的 {b['x']} 下，{b['y']} 的变化方向是否一致？",
        dict(n=len(q), missing=len(frame) - len(q), x_iqr=gap,
             equal_x=len(q) * (len(q) - 1) // 2 - all_n,
             near=dict(n=all_n-far, up=up-rising, down=down-falling),
             far=dict(n=far, up=rising, down=falling)),
        "按 x 由低到高比较不同横坐标的观测对。将 Δx 与有符号 Δy 映射为计数图，标出 Δy=0。"
        "用横坐标四分位距划分近（不超过）和远，保留纵坐标并列，核对各区配对数。",
        "回到原始散点，标出与总体方向相反的点对。换用不同跨度界限，检查是否仅由端点驱动。",
        "仅适用于横坐标差值有意义的情形。行对共享观测，不代表独立重复，不能解释成个体变化。",
    )


def discover(frame, brief, proposal) -> list[dict]:
    """Use declared roles and validated lens evidence. Never choose or render."""
    b = brief
    if type(b.get("threshold")) is int and abs(b["threshold"]) > 2**53:
        raise ValueError("整数判据超出浮点精确范围，请先等价换算或使用精确算术。")
    findings = {f["id"]: f for f in proposal["findings"]}
    ideas = []
    with np.errstate(over="ignore", invalid="ignore", divide="ignore", under="ignore"):
        if b.get("x_end"):
            ideas.append(_segments(frame, b))
        elif b.get("weight"):
            # Other decompositions assume equal mass. Do not pass them off as
            # weighted inference, even if lens supplied unweighted diagnostics.
            ideas.append(_weight(frame, b))
        elif b.get("response"):
            ideas.append(_response(frame, b))
            if not ideas[0] and "threshold" in b:
                ideas.append(_margin(frame, b, findings))
        else:
            if b.get("denominator"):
                ideas.append(_ratio(frame, b))
            if "threshold" in b:
                ideas.append(_margin(frame, b, findings))
            if b.get("directions"):
                ideas.append(_switches(frame, b, findings))
            if not b.get("pair") and not b.get("directions"):
                ideas.append(_composition(frame, b, proposal))
            ideas.append(_balance(frame, b, findings))
            if (not any(ideas) and b.get("group") and "spread" in findings
                    and not any(b.get(k) for k in ("x", "time", "pair", "facet", "denominator"))):
                ideas.append(_crossing(frame, b))
            if not any(ideas) and "association" in findings and not any(
                b.get(k) for k in ("group", "facet", "pair", "time", "denominator", "directions")
            ):
                ideas.append(_contrast(frame, b))
    result = [idea for idea in ideas if idea]
    for idea in result:
        if (b.get("group") or b.get("facet")) and idea["id"] not in ("composition", "pair_balance", "crossing"):
            idea["limits"] += "此处汇总各层，须核实合并依据并逐层复算。"
    from .exploration import finish
    with np.errstate(all="ignore"):
        return finish(frame, b, proposal, result)


def support(frame, brief, proposal):
    """Describe observable support, independent of any chosen chart or inference.

    A run of empty values on recorded rows is not an estimate of unrecorded
    samples. In particular, do not infer a sampling frequency from dates.
    """
    timing = next((f for f in proposal["findings"] if f["id"] == "timing"), None)
    checks = []
    if timing:
        t, y, g = brief["time"], brief["y"], brief.get("group")
        usable = frame.dropna(subset=[t, g] if g else [t])
        groups = usable.groupby(g, sort=False, observed=True) if g else [("all", usable)]
        runs = []
        for label, rows in groups:
            stamps = rows[t] if _numeric(rows[t]) else pd.to_datetime(rows[t])
            idx = stamps.sort_values().index
            mask = ~np.isfinite(rows.loc[idx, y].to_numpy(float, na_value=np.nan))
            if not mask.any():
                continue
            start = np.flatnonzero(mask & ~np.r_[False, mask[:-1]])
            last = np.flatnonzero(mask & ~np.r_[mask[1:], False])
            i = int(np.argmax(last - start))
            runs.append(dict(group=str(label), rows=len(rows), missing=int(mask.sum()),
                             runs=len(start), longest=int(last[i]-start[i]+1),
                             first=stamps[idx[start[i]]], last=stamps[idx[last[i]]],
                             observed_neighbor_pairs=int((~mask[:-1] & ~mask[1:]).sum())))
        if runs:
            checks.append(dict(
                id="gaps", by_group=runs, unlocated=len(frame)-len(usable),
                construction="在原时间轴下对齐有效覆盖和连续缺口。比较不同窗口时再用一致的覆盖条件复算，"
                             "明确哪些结论随覆盖改变。相邻记录不保证时间等距。",
                limit="仅统计表内空值段。未记录的时间点须另查采样规则，不能按零值或自动插值处理。",
            ))
    if any(f["id"] == "association" and f["n"] <= 6 for f in proposal["findings"]):
        checks.append(dict(
            id="unit_of_analysis", rows=len(frame),
            construction="先辨别一行是独立个体、分组摘要、区间端点还是模型情景。汇总值少时优先核对原表，"
                         "若每行描述一个区段，用 x、x_end、y、y_end 明确两端的单侧值，再逐段对照。",
            limit="不得从几个摘要的相关系数推断原始个体的关系，也不能默认用斜线接续不同区段。",
        ))
    return _native(checks)


def _segments(frame, b):
    """One numeric function per row on a non-overlapping x interval.

    Equal stored coordinates are required to compare one-sided limits.
    Do not assume interpolation, continuity, ownership of the break or
    an objective function from endpoint values.
    """
    data = _rows(frame, b, "x x_end y y_end")
    if data is None or data.isna().any().any():
        raise ValueError("需要四个独立、实数且完整的区段端点列。")
    for a, c in (("x", "x_end"), ("y", "y_end")):
        units = b.get("units", {})
        left, right = units.get(b[a]), units.get(b[c])
        if left and right and left != right:
            raise ValueError("同一轴的区段两端单位不同，请先换算。")
    q = data.sort_values("x")
    left, right, first, last = q.to_numpy().T
    if (left >= right).any() or (left[1:] < right[:-1]).any():
        raise ValueError("区段重叠或宽度非正，请按同一函数与支持域拆分。")
    shared = left[1:] == right[:-1]
    delta = first[1:][shared] - last[:-1][shared]
    widths = right-left
    if not np.isfinite(delta).all() or not np.isfinite(widths).all():
        raise ValueError("区段尺度溢出，请更换计量单位。")
    facts = dict(n=len(q), joins=int(shared.sum()), gaps=int((~shared).sum()),
                 shortest=widths.min(), longest=widths.max(),
                 rises=int((delta>0).sum()), falls=int((delta<0).sum()), equal=int((delta==0).sum()))
    if shared.any():
        index = int(np.argmax(np.abs(delta)))
        i = int(np.flatnonzero(shared)[index])
        facts["largest_change"] = dict(x=right[i], before=last[i], after=first[i+1], delta=delta[index])
    return _idea(
        "segments", "同一位置两侧的极限值是否相同？区段内的变化与边界变化有何不同？", facts,
        "用真实宽度标示各段，在共用端点区分两侧极限和实际取值。窄段用引线或附表保留精确值。"
        "只有已知函数形式才画段内曲线。缺口保持空白。",
        "逐段回代起止位置与内部点。独立核实边界处的规则、量纲、舍入误差与并列处理。",
        "端点按表中数值精确比较。未指定边界归属，不能自动推断开闭、连续性、插值或可行性。",
    )

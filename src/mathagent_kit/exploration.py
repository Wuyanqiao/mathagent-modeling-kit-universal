"""Structural comparisons for figures, evaluated before a chart is selected.

Only the declared unit of analysis gives measured values a meaning. A
structural match in other columns can propose a role, never authorise it.
All the statistics here are descriptive. No search over labels or outcomes
for the most flattering subgroup, split date, cut-off or p-value.
"""
from __future__ import annotations

from itertools import combinations
import math
import re

import numpy as np
import pandas as pd

from .lens import _ID, _numeric, _native, _r


def _idea(key, question, evidence, construction, falsifier, limits, *, axes, compare, status="descriptive"):
    return dict(id=key, question=question, evidence=evidence, construction=construction,
                falsifier=falsifier, limits=limits, status=status,
                blueprint=dict(axes=axes, compare=compare))


def _numbers(frame, *names):
    if len(set(names)) != len(names) or any(v not in frame or not _numeric(frame[v]) for v in names):
        return None
    for name in names:
        c = frame[name]
        if pd.api.types.is_integer_dtype(c) and ((c > 2**53) | (c < -(2**53))).any():
            return None
    data = frame[list(names)].to_numpy(dtype=float, na_value=np.nan, copy=True)
    data[~np.isfinite(data)] = np.nan
    return data


def _same_unit(b, first, second):
    u = b.get("units", {})
    return not u.get(first) or not u.get(second) or u[first] == u[second]


def _tokens(label):
    return re.findall(r"[^\W_]+", str(label).casefold())


def _analogues(x, x2, y, names):
    """If two axes use the same naming transformation, suggest the other label.

    Accept prefix/suffix changes such as phase0_V -> phase1_V with
    phase0_A -> phase1_A. Do not silently break a tie between two matches.
    """
    a, c, d = map(_tokens, (x, x2, y))
    if len(a) != len(c) or len(a) < 2:
        return []
    changed = [i for i in range(len(a)) if a[i] != c[i]]
    if len(changed) != 1:
        return []
    i = changed[0]
    if d.count(a[i]) != 1:
        return []
    pattern = [c[i] if v == a[i] else v for v in d]
    return sorted(k for k in names if _tokens(k)[:len(pattern)] == pattern)


def endpoint_question(frame, b):
    """A run of exact touches is a clue about row shape, not a discontinuity."""
    x, y = b.get("x"), b.get("y")
    raw = _numbers(frame, x, y)
    if raw is None or len(raw) < 4 or not np.isfinite(raw).all() or _ID.search(x):
        return
    order = np.argsort(raw[:, 0])
    start = raw[order, 0]
    if not np.all(start[1:] > start[:-1]):
        return
    # A unique integer identifier next to another index is not enough.
    matches = []
    for col in sorted(frame):
        if col in {x, y} or _ID.search(col) or not _same_unit(b, x, col):
            continue
        cand = _numbers(frame, col)
        if cand is None:
            continue
        end = cand[order, 0]
        if not np.isfinite(end).all() or not np.all(end > start) or not np.array_equal(end[:-1], start[1:]):
            continue
        analogues = _analogues(x, col, y, [k for k in frame if k not in {x, y, col}
                                          and _numeric(frame[k]) and _same_unit(b, y, k)])
        if not analogues and np.all(np.diff(start) == np.diff(start)[0]):
            continue
        matches.append(dict(x_end=col, possible_y_ends=analogues))
    if not matches:
        return
    facts = dict(n=len(raw), exact_adjacencies=len(raw)-1, matches=matches,
                 ordered_starts=[start[0], start[-1]])
    if len(matches) == 1 and len(matches[0]["possible_y_ends"]) == 1:
        end = matches[0]["possible_y_ends"][0]
        candidate = _numbers(frame, end)
        if candidate is not None and np.isfinite(candidate).all():
            facts["confirm_roles"] = dict(x_end=matches[0]["x_end"], y_end=end)
    return _idea(
        "interval_hypothesis", "每行是否代表一个区间？相邻两行在共同边界上应如何读数？", facts,
        "按起点排序后发现连续接合。请从字典或推导核实终点列、两端的单侧值与边界归属，"
        "确认后把角色补入 brief 再咨询。保留真实段宽、端点差与缺口。",
        "逐行检查端点与下一起点相等是否源自移位、样本窗口或区间定义。若为普通观测，放弃区间解释。",
        "相等只说明列之间的数值关系，无法证明分段函数或跳变。候选列名只作提示，尚未应用。",
        axes=["共用位置轴", "左右单侧值"], compare="相邻区段与独立样本的解释不同，不能从端点相关性推断段内关系。",
        status="confirm_roles",
    )


def _times(frame, b, proposal):
    if not any(f["id"] == "timing" for f in proposal["findings"]):
        return
    x, y = b["time"], b["y"]
    if frame[x].isna().any() or b.get("group") or b.get("facet"):
        return
    idx = frame[x]
    if _numbers(frame, y) is None or (_numeric(idx) and _numbers(frame,x) is None):
        return
    if not _numeric(idx):
        idx = pd.to_datetime(idx)
    ordered = pd.Series(frame[y].to_numpy(dtype=float, na_value=np.nan), index=idx).sort_index()
    if ordered.index.has_duplicates:
        return
    ordered = ordered.where(np.isfinite(ordered))
    if ordered.count() < 3:
        return
    return ordered


def gaps(series, cadence=None):
    """Separate the movement on observed edges from unknown paths across holes."""
    missing = series.isna().to_numpy()
    if not missing.any():
        return
    values = series.to_numpy()
    valid = np.flatnonzero(~missing)
    step = np.diff(values[valid])
    adjacent = np.diff(valid) == 1
    if cadence:
        from .comparisons import _clock
        clock = _clock(series.index, cadence)
        # Do not present row adjacency as exposure across absent periods.
        # The persistence study records these on the explicit calendar.
        if clock is None or (clock[2] != 1).any():
            return
    if not np.isfinite(step).all() or not adjacent.any():
        return
    exposed, unknown = step[adjacent], step[~adjacent]
    before = valid[:-1][~adjacent]
    after = valid[1:][~adjacent]
    data = dict(n=len(valid), missing=int(missing.sum()), observed_edges=adjacent.sum(),
                interior_gaps=len(unknown), exposed_change=exposed.sum(),
                gap_endpoint_change=unknown.sum(), observed_travel=np.abs(exposed).sum(),
                net=values[valid[-1]] - values[valid[0]],
                leading=int(valid[0]), trailing=len(values) - int(valid[-1])-1)
    if len(before):
        i = int(np.argmax(after-before))
        data["widest_by_rows"] = dict(start=series.index[before[i]+1], end=series.index[after[i]-1],
                                      missing=after[i]-before[i]-1,
                                      endpoint_difference=unknown[i])
    if not all(np.isfinite(data[k]) for k in ("net","exposed_change","gap_endpoint_change","observed_travel")):
        return
    return _idea(
        "observed_path", "总变化中多少来自相邻有效记录，多少只能由缺口两端确定？", data,
        "主图按真实位置断线。下方对齐覆盖轨，将相邻有效记录的净变动和缺口两侧的端点差分开列示。"
        "标出内部最长缺段和头尾未观测范围，核对首末有效值之差。",
        "将两类差分分别求和，还原首末有效值之差。加密采样或换成共同完整区间后复查结论。",
        "缺口两端之差不是缺口内的路径。只识别表内空值，未知频率时相邻记录也未必等距。",
        axes=["真实时间","观测量与覆盖标记","分解后的净变动"], compare="连续连线会假造未观测的过程。",
    )


def _cycle(cells, full):
    """Year-month means, one vote per cell. Residualise time inside phase."""
    m = cells[cells.n.eq(cells.slots) if full else cells.n.gt(0)]
    support = m.groupby("month").size()
    if len(support) != 12 or support.min() < 2:
        return
    raw = m[["t", "v"]]
    centered = raw - m.groupby("month")[["t", "v"]].transform("mean")
    ss = centered.t @ centered.t
    if ss <= 0:
        return
    slope = centered.t @ centered.v / ss
    level = (m.v - slope*m.t).groupby(m.month).mean()
    shape = level - level.mean()
    spread = float(shape.max()-shape.min())
    if not (np.isfinite(slope) and np.isfinite(spread)):
        return
    return dict(cells=len(m), records=int(m.n.sum()), slope_per_year=float(slope),
                amplitude=spread, phase=shape.to_list(), counts=support.to_list())


def calendar(series):
    """Explore a declared date axis. No imputation and no outcome-driven split."""
    if not isinstance(series.index, pd.DatetimeIndex) or series.index.tz is not None:
        return
    dates = series.index
    if dates.year.max() - dates.year.min() < 5:
        return
    # Cast before subtraction to avoid nanosecond overflow on long spans.
    seconds = dates.to_numpy(dtype="datetime64[s]").astype(np.float64)
    data = pd.DataFrame(dict(year=dates.year,month=dates.month, v=series.to_numpy(),
                             t=(seconds-seconds.min())/(86400*365.2425)))
    data.loc[data.v.isna(), "t"] = np.nan
    cells = data.groupby(["year","month"], as_index=False).agg(
        slots=("v","size"), n=("v","count"), t=("t","mean"), v=("v","mean"))
    # Missing whole calendar months are counted, never interpolated.
    first = int(cells.year.min()) + (dates[0].month != 1)
    last = int(cells.year.max()) - (dates[-1].month != 12)
    half = (last-first+1)//2
    if half < 3:
        return
    spans = []
    for lo, hi in ((first, first+half-1), (last-half+1, last)):
        take = cells[cells.year.between(lo,hi)]
        fit = _cycle(take, False)
        if not fit:
            return
        spans.append(dict(years=[lo,hi], months_without_rows=12*half-len(take),
                          observed=fit, complete=_cycle(take, True)))
    diff = spans[1]["observed"]["amplitude"] - spans[0]["observed"]["amplitude"]
    strict = None
    if all(r["complete"] for r in spans):
        strict = spans[1]["complete"]["amplitude"] - spans[0]["complete"]["amplitude"]
    return _idea(
        "calendar_contrast", "剥离各期的长期漂移后，年内曲线形状和峰谷差是否仍一致？",
        dict(n=int(series.count()), phases=spans, amplitude_difference=diff, complete_difference=strict,
             omitted_middle_year=first+half if last-first+1==2*half+1 else None),
        "全景标出缺测和比较时段。分段以年月等权拟合线性时间项和月份效应，"
        "对齐去趋势的十二个月，给出各月支持数。把有实测的年月与表内无缺值的年月对照。",
        "独立拟合月份虚拟变量与时间项。更换有依据的窗口或检查非线性趋势；覆盖不足时注明不能比较。",
        "探索性对照。按日历等长划分，奇数年略去中年，不替代用户指定时段。"
        "以表内记录判定完整性，缺行要另核采样日历。月份效应不是机制证明，不能据此推断未来。",
        axes=["日历时间","月份 × 中心化月效应","每月有效年数"], compare="原序列的峰谷差同时含趋势与年内起伏。",
    )


def _slices(x, y, bins, *, error):
    """Quantile boundaries belong to the right block. Never split tied x."""
    edges = np.unique(np.quantile(x, np.linspace(0, 1, bins + 1)))
    groups = np.searchsorted(edges[1:-1], x, side="right")
    blocks = []
    for i in np.unique(groups):
        keep = groups == i
        if keep.sum() < 3:  # Do not suppress a small block and keep its neighbours.
            return []
        a, z = x[keep], y[keep]
        q1, mid, q3 = np.percentile(z, [25, 50, 75])
        row = dict(n=len(a), left=a.min(), right=a.max(), x=np.median(a),
                   q1=q1, median=mid, q3=q3, iqr=q3-q1)
        if error:
            row.update(bias=z.mean(), mae=np.abs(z).mean(), above_zero=int((z > 0).sum()))
        blocks.append(row)
    return blocks if len(blocks) >= 2 else []


def conditional(frame, b, *, error=False):
    x, y = (b.get("predicted"), b.get("actual")) if error else (b.get("x"), b.get("y"))
    values = _numbers(frame, x, y)
    if values is None or _ID.search(x) or _ID.search(y):
        return
    clean = values[np.isfinite(values).all(axis=1)]
    if len(clean) < 12 or min(len(np.unique(col)) for col in clean.T) < 4:
        return
    a, z = clean.T
    if error:
        if not _same_unit(b, x, y):
            return
        z = z-a
    if not np.isfinite(z).all() or not np.ptp(z):
        return
    # Identical eligibility and boundaries for primary and stress views.
    coarse, fine = [_slices(a, z, k, error=error) for k in (3, 5)]
    if not coarse:
        return

    def summary(rows):
        levels = np.array([row["median"] for row in rows])
        spread = np.array([row["iqr"] for row in rows])
        return dict(blocks=rows, delta_median=levels[-1]-levels[0],
                    delta_iqr=spread[-1]-spread[0],
                    interior_extremum=bool(levels.min() < min(levels[0],levels[-1]) or
                                           levels.max() > max(levels[0],levels[-1])))

    facts = dict(n=len(a), missing=len(frame)-len(a), horizontal=x, measure=y,
                 primary=summary(coarse), sensitivity=summary(fine) if fine else None)
    if fine:
        facts["stable_direction"] = all(np.sign(facts["primary"][k]) == np.sign(facts["sensitivity"][k])
                                        for k in ("delta_median","delta_iqr"))
    return _idea(
        "error_profile" if error else "conditional_profile",
        (f"在 {x} 的哪些范围内，正负偏差抵消了实际误差？" if error else
         f"沿 {x} 变化，{y} 的典型值与组内离散度是否一起变化？"),
        facts,
        "保留原始点，按横坐标经验分位点分组，保留并列。沿同一横轴标出各组中位数、四分位距与样本数。"
        + ("在相同分组比较有符号均误差和平均绝对误差，误差为实际减预测。" if error else
           "分开阅读位置变化和离散度变化，不把分组中心连成拟合曲线。"),
        "对照三分和五分方案的方向、转折与支持数。细分后不足时回到原点，不更换切点追求差异。",
        "仅描述实际支持范围。箱内四分位距不是置信区间。分组依赖本表，不能当作未来数据的训练边界。",
        axes=[x, "实际减预测" if error else y, "同组条件分布与支持数"],
        compare="局部偏差会被总体平均掩盖，单一回归线也没有表达离散程度。",
    )


def intervals(frame, b, findings):
    if not b.get("interval_kind") or "bounds" not in findings:
        return
    keys = [b.get(k) for k in ("y", "lower", "upper")]
    data = _numbers(frame, *keys)
    if data is None:
        return
    keep = np.isfinite(data).all(axis=1) & frame[b["x"]].notna().to_numpy()
    y, lo, hi = data[keep].T
    if len(y) < 3 or (lo > hi).any() or not np.ptp(y):
        return
    # For each interval, strict separation from another interval forces a
    # rank relation even before we know its internal ordering.
    above = len(y) - np.searchsorted(np.sort(lo), hi, "right")
    below = np.searchsorted(np.sort(hi), lo, "left")
    first = above+1
    last = len(y)-below
    index = np.argsort(-y, kind="stable")
    positions = frame.loc[keep, b["x"]].to_numpy()
    facts = dict(n=len(y), missing=len(data)-len(y), separated=int(above.sum()),
                 possible_first=int((first==1).sum()), outside=int(((y<lo)|(y>hi)).sum()),
                 rank_ranges=[dict(label=str(positions[i]), first=first[i], last=last[i])
                              for i in index[:12]], truncated=len(y)>12)
    return _idea("order_bounds", "按中心值排列后，哪些先后次序由区间严格分离支持？", facts,
                 "左侧保留中心值与原始界限，右侧同一行画由严格分离得到的可能名次范围，"
                 "明确按数值从大到小比较。端点相等不能判为严格分离。",
                 "逐对枚举下界严格大于另一上界的关系，核对上下名次界。若存在联合约束，另查允许的组合。",
                 "这是给定界限的几何外包。不能当作同时置信等级、显著性或最优概率。名次不代表效用。",
                 axes=["原单位区间","名次外界"],compare="点排序忽略可交换的名次。")


def matrix(frame, b, findings):
    if not b.get("columns") or "correlations" not in findings:
        return
    cols = b["columns"]
    v = _numbers(frame, *cols)
    if v is None:
        return
    shared = np.isfinite(v).all(axis=1)
    if shared.all() or shared.sum() < 4:
        return
    paired = {(r["x"],r["y"]):r for r in findings["correlations"]["metrics"]["pairs"]}
    rows = []
    for i,j in combinations(range(len(cols)),2):
        p = paired[cols[i],cols[j]]
        r = _r(pd.Series(v[shared,i]), pd.Series(v[shared,j]))
        if r is None:
            continue
        rows.append(dict(x=cols[i],y=cols[j],n=p["n"],pair=p["pearson"],common=r))
    if not rows:
        return
    return _idea("common_support", "改用同一批完整观测后，各变量关系会改变吗？",
                 dict(n=len(frame), complete=shared.sum(), pairs=rows,
                      sign_changes=sum(p["pair"]*p["common"]<0 for p in rows)),
                 "两张矩阵共用色阶和变量顺序，逐格标明成对与共同分母，突出变号和支持数变化。",
                 "独立核对缺失组合与交集，删除缺失最多的变量后重新比较有效对象。",
                 "完整记录本身可能有选择偏差。只用于敏感性分析，不能筛选后宣称显著。",
                 axes=["变量对","相关系数与有效样本量"], compare="单张热图隐藏了不同分母。")


def opportunities(frame, b, proposal):
    """Return independent perspectives without silently changing approved roles."""
    findings = {v["id"]:v for v in proposal["findings"]}
    if any(b.get(k) for k in ("response","denominator","x_end","directions")):
        return []
    from .strata import explore
    from .comparisons import paired_matrix, strata_contrasts, persistence
    out = []
    if b.get("group") or b.get("facet"):
        if any(b.get(k) for k in ("actual", "predicted", "lower", "upper")):
            return []
        return strata_contrasts(frame, b) + explore(frame, b, proposal)
    if b.get("columns") and b.get("pair") and not b.get("weight"):
        return [v for v in (paired_matrix(frame,b),matrix(frame,b,findings)) if v]
    if b.get("weight") or b.get("pair"):
        return []
    if "bounds" in findings:
        out.append(intervals(frame, b, findings))
    elif b.get("lower") or b.get("upper"):
        return []
    elif "timing" in findings:
        series = _times(frame, b, proposal)
        if series is not None:
            out.append(persistence(series, b))
            if series.nunique() > 1:
                out.extend([gaps(series,b.get("cadence")), calendar(series)])
    elif "errors" in findings:
        if "brier" not in findings["errors"]["metrics"]:
            out.append(conditional(frame,b,error=True))
    elif b.get("columns"):
        out.append(matrix(frame,b,findings))
    elif "association" in findings and "threshold" not in b:
        hypothesis = None if b.get("row_kind") == "observations" else endpoint_question(frame,b)
        out.append(hypothesis or conditional(frame,b))
    return [v for v in out if v]


def _calibration(frame, b):
    a, p = b["actual"], b["predicted"]
    data = _numbers(frame, a, p)
    if data is None:
        return
    complete = data[np.isfinite(data).all(axis=1)]
    y, probability = complete.T
    if len(y) < 12 or len(np.unique(y)) < 2 or len(np.unique(probability)) < 2:
        return
    # Exact decomposition by unique score, no loss caused by rounding bins.
    score, inv, count = np.unique(probability,return_inverse=True,return_counts=True)
    rate = np.bincount(inv.ravel(),weights=y)/count
    base = y.mean()
    reliability = np.average((score-rate)**2,weights=count)
    resolution = np.average((rate-base)**2,weights=count)
    uncertainty = base*(1-base)
    observed = np.mean((y-probability)**2)
    if not np.isclose(observed,reliability-resolution+uncertainty,atol=1e-12,rtol=0):
        return
    groups = np.searchsorted(np.unique(np.quantile(probability,[0,.2,.4,.6,.8,1]))[1:-1], probability, side="right")
    shown = []
    for index in np.unique(groups):
        mask = groups == index
        shown.append(dict(n=mask.sum(), positive=y[mask].sum(), forecast=probability[mask].mean(),
                          observed=y[mask].mean()))
    return _idea("probability_audit", "准确概率的改善来自区分能力，还是误差相互抵消？",
                 dict(n=len(y), missing=len(frame)-len(y), events=y.sum(), brier=observed, reliability=reliability,
                      resolution=resolution, uncertainty=uncertainty, distinct_scores=len(score),
                      singletons=(count==1).sum(), display_bins=shown),
                 "共轴比较分组平均预测和实际正例比例，保留同分对象、每组分母和阳性数。"
                 "旁列精确分数分解与总体事件率基准，分箱只用于显示。",
                 "用逐行均方误差核对可靠性项减分辨率项加不确定性项。改变显示箱数并在独立评估集复查。",
                 "确认 1 为目标事件且输入为概率。精确分数组内样本少时分解只是样本恒等式，"
                 "特别是每个分数仅一行时，分辨率项退化为不确定性项，不代表真实区分能力。",
                 axes=["预测概率","观测频率","分箱支持数"], compare="阈值准确率不能说明概率偏差。")


def _distribution(frame, b):
    data = _numbers(frame, b.get("y"))
    if data is None:
        return
    v = data[np.isfinite(data)]
    if len(v)<8 or len(np.unique(v))<4:
        return
    mean = v.mean()
    if not np.isfinite(mean):
        return
    # Deletion influence, not a prescription to drop the extremes.
    short = (mean - v) / (len(v)-1)
    quantiles = np.quantile(v,[.1,.25,.5,.75,.9])
    return _idea("deletion_range","用均值代表这一批观测，会多大程度依赖单个极端值？",
                 dict(n=len(v), missing=len(frame)-len(v), mean=mean,
                      q10_q25_q50_q75_q90=quantiles.tolist(), min=v.min(), max=v.max(),
                      without_one_range=[mean+short.min(),mean+short.max()]),
                 "保留原始分布和中位数，在同一标尺上单独标出均值及每次只去掉一行后的均值范围。",
                 "分别删除最大和最小记录直接重算，核对极值、并列和样本数。若存在重复观测须改以主体为单位。",
                 "删一范围不是置信区间，不能据此剔除观测或把观测行当独立对象。",
                 axes=["原值","分布与位置统计量"],compare="单值柱图不说明均值由哪些尾部观测决定。")


def finish(frame, brief, proposal, ideas):
    """Rank by declared structure, keep measured contrasts ahead of generic charts."""
    b = brief
    extra = opportunities(frame,b,proposal)
    if b.get("offsets") or b.get("cadence"):
        from .increments import contrast
        scale = contrast(frame,b,proposal)
        if scale:
            extra.insert(0, scale)
    if any("brier" in v["metrics"] for v in proposal["findings"] if v["id"]=="errors") and not any(
            b.get(k) for k in ("group","weight","facet","pair","directions","response","denominator")):
        extra.append(_calibration(frame,b))
    if not set(b).intersection({"x","group","time","pair","facet","weight","actual","predicted","lower",
                            "upper","directions","response","columns","denominator","threshold"}) and b.get("y"):
        extra.append(_distribution(frame,b))
    special = {"segments","response_boundary","ratio_check","decision_errors","margin","switch_cost"}
    candidates = [v for v in extra+ideas if v]
    if b.get("group") or b.get("facet"):
        # A qualified statement about a pooled estimate still does not
        # answer a stratified question. Never score it as a discovery here.
        if any(b.get(k) for k in ("actual", "predicted", "lower", "upper")):
            return []
        candidates = [v for v in candidates if v["id"] not in {"turnover","margin"}]
    if any(v["id"]=="interval_hypothesis" for v in candidates):
        candidates = [v for v in candidates if v["id"]=="interval_hypothesis"]
    if b.get("weight") and (b.get("group") or b.get("facet")):
        candidates = [v for v in candidates if v["id"]!="weight_shift"]
    # Respect explicit boundaries, strata and paired designs before pooled summaries.
    comparative = {"scale_increments", "persistence", "frequency_magnitude", "ordered_variation", "group_weights", "common_time"}
    candidates.sort(key=lambda r: 0 if r["id"] in comparative else 1 if r["id"] in special else 2)
    answer = []
    for v in candidates:
        if v["id"] in {x["id"] for x in answer}:
            continue
        if v["id"] == "group_weights" and not v["evidence"]["ranked"]:
            v["status"] = "check_inputs"
        v.setdefault("status", "check_inputs" if v["id"]=="ratio_check" else "descriptive")
        v.setdefault("blueprint", dict(
            axes=list(dict.fromkeys(b[r] for r in ("time","x","y","response","actual","predicted",
                                                   "group","denominator","weight") if b.get(r))),
            compare=v["limits"]))
        answer.append(v)
    return _native(answer[:3])


def diagnostic(frame, b, proposal, ideas):
    """Distinguish an unsupported question from a negative finding."""
    studied = [k for k in ("time","x","x_end","y","y_end","actual","predicted","group","pair","weight",
                            "lower","upper","response","facet","columns","denominator") if b.get(k)]
    out = dict(roles=studied, alternatives=[v["id"] for v in ideas],
               status="measured", next="先核对证据与反例。按研究问题选一种表达，用户指定多版时按确认总数执行。")
    out["support"] = {k: {field: proposal["profile"]["columns"][b[k]][field]
                          for field in ("n", "missing", "unique")}
                       for k in studied if k != "columns" and b[k] in proposal["profile"]["columns"]}
    if "interval" in proposal["excluded"] and b.get("y") and (b.get("lower") or b.get("upper")):
        return dict(out, status="check_inputs", next=proposal["excluded"]["interval"])
    if ideas:
        item=ideas[0]
        if b.get("time") and "threshold" in b and "persistence" not in out["alternatives"]:
            out["next"] = "只核实逐观测达标情况。连续期需核实时间单位、空档、重复时点和是否有达标值，必要时补 cadence 再咨询。"
        if item["status"]!="descriptive":
            out.update(status=item["status"],next=item["construction"])
            if item["id"] == "group_weights":
                out["next"] = "所有组在有效记录上的权重和都为零，不能比较加权均值或名次。请先核实分母。"
        return out
    if not studied or not set(studied).intersection({"x","y","actual","predicted","response","columns"}):
        cols=proposal["profile"]["columns"]
        return dict(out,status="need_roles", next="先确认一行代表什么、研究量和可比较的对象。不要跨未授权字段自动挑相关性。",
                    numeric_candidates=sorted(k for k,r in cols.items()
                                              if r["type"]=="numeric" and r["unique"]>1 and not _ID.search(k))[:12])
    if (b.get("group") or b.get("facet")) and any(b.get(k) for k in ("actual","predicted","lower","upper")):
        return dict(out,status="check_inputs",next="分组的误差或区间比较需逐层复算。使用 scope 分层重询，或按相同口径制作分层表。不要用总体判断代替组内结果。")
    if b.get("pair") and b.get("columns") and not b.get("group"):
        return dict(out,status="check_inputs",next="宽表将 pair 用作每行唯一键。核对键是否完整唯一、各列是否同量纲可比，并显式给出 units。不要虚构长表组别。")
    gates = (("time", "trajectory"), ("actual", "calibration"), ("predicted","calibration"),
             ("lower", "interval"), ("pair","paired"), ("columns", "matrix"))
    blocked = {view:proposal["excluded"][view] for role, view in gates
               if role in studied and view in proposal["excluded"]}
    if blocked:
        return dict(out, status="check_inputs", blocked=blocked, next=next(iter(blocked.values())))
    if b.get("y") and out["support"]["y"]["unique"] < 2:
        return dict(out, status="insufficient_evidence", next="观测量无有效变化。先区分常数、缺报与检测限，用原值和覆盖数说明。")
    if b.get("time"):
        return dict(out, status="insufficient_evidence", next="核实频率、重复时点和缺测日历。没有足够的往返、共同支持或可比分期，保留真实时距，勿插值造趋势。")
    if b.get("pair") and not b.get("order"):
        return dict(out, status="need_roles", next="按字典核实配对标识和条件先后，确认 order 后复查不完整对象及个体方向。")
    if b.get("weight"):
        return dict(out, status="check_inputs", next="核实权重口径和分层内有效分母。不能用未加权或跨层汇总结果代替。")
    if proposal["questions"] and any("当前不能直接使用内置设计" not in q for q in proposal["questions"]):
        return dict(out,status="check_inputs",next=next(q for q in proposal["questions"] if "当前不能直接使用内置设计" not in q))
    if b.get("x") and b.get("y") and len(frame) < 10:
        return dict(out, status="insufficient_evidence", next="行数不足以支持多尺度比较。核实是否区间、汇总值或少量原始对象。若有确定边界或规则，请补角色后重算。")
    return dict(out,status="insufficient_evidence",next="未找到有额外信息的可复算对照。审查分母、样本支持、目标约束和单位；"
                "若只有少量数值或常量，比较表格与正文，不为凑数增加图形。")

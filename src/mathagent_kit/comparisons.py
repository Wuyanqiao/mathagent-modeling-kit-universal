"""Compare level with dispersion, frequency or persistence on the same support.

These contrasts depend only on declared roles and observed coordinates.
Names, task text, preferred examples and renderer capacity play no part.
"""
from __future__ import annotations

from decimal import Decimal, localcontext

import numpy as np
import pandas as pd

from .exploration import _idea, _numbers
from .lens import _ID, _numeric
from .strata import _mean


def _leaders(rows, field, largest=True):
    valid = [r for r in rows if r.get(field) is not None]
    if not valid:
        return None
    best = (max if largest else min)(r[field] for r in valid)
    ties = [r["level"] for r in valid if r[field] == best]
    return dict(value=best, count=len(ties), levels=ties)


def _signed(v, ref):
    distance = v - ref
    above, below = distance > 0, distance < 0
    upper = distance[above].sum()
    lower = -distance[below].sum()
    if not np.isfinite([upper, lower, v.mean(), np.median(v)]).all():
        return
    with localcontext() as ctx:
        ctx.prec = 1400
        mean = float(_mean(v))
        offset = sum(Decimal(str(x)) for x in v) - len(v)*Decimal(str(ref))
    return dict(n=len(v), net_offset_decimal=str(offset), above=above.sum(), below=below.sum(), equal=(distance == 0).sum(),
                fraction_above=above.mean(), fraction_below=below.mean(),
                mean=mean, median=np.median(v), excess=upper, shortfall=lower,
                mean_excess=upper/above.sum() if above.any() else None,
                mean_shortfall=lower/below.sum() if below.any() else None)


def levels(frame, b, key, values):
    """Mean offset = p(+) E[excess|+] - p(-) E[shortfall|-]."""
    measure = pd.Series(values, index=frame.index)
    usable = measure[frame[key].notna() & measure.notna()]
    if len(usable) < 4 or usable.nunique() < 2:
        return
    # Zero is always a numerical reference on a signed scale, never
    # automatically a success criterion. Otherwise use the pooled median.
    if "threshold" in b:
        ref, origin = b["threshold"], "declared"
    elif usable.min() <= 0 <= usable.max():
        ref, origin = 0, "zero"
    else:
        ref, origin = usable.median(), "pooled_median"
    rows, variable = [], False
    for label, block in measure.groupby(frame[key], observed=True, sort=True):
        v = block.dropna().to_numpy()
        row = dict(level=label, rows=len(block), missing=len(block)-len(v), n=len(v))
        if len(v):
            variable |= np.ptp(v) > 0
            stats = _signed(v, ref)
            if stats is None:
                return
            row.update(stats)
        rows.append(row)
    if not variable or sum(r["n"] > 0 for r in rows) < 2:
        return
    leaders = {k:_leaders(rows,k) for k in ("mean", "fraction_above", "fraction_below")}
    leaders["min_mean"] = _leaders(rows, "mean", False)
    facts = dict(reference=ref, reference_origin=origin, by=key, rows=len(frame),
                 missing_keys=frame[key].isna().sum(), by_group=rows, leaders=leaders)
    if origin == "declared":
        lower = b["sense"] == "<="
        for r in rows:
            if r["n"]:
                r["inclusive_fraction"] = (r["below" if lower else "above"] + r["equal"])/r["n"]
        facts.update(sense=b["sense"], threshold_source=b["threshold_source"])
        leaders["inclusive_fraction"] = _leaders(rows,"inclusive_fraction")
    return _idea(
        "frequency_magnitude", "各组平均值的差异来自越过参照的频率，还是每次偏离的幅度？", facts,
        "按同一参照对齐原值、均值和中位数。分开标记严格高于、等于、低于参照的个数和分母。"
        "把两侧偏差总量各除本组有效数，查看哪一侧主导了均值。对照占比与均值的排序，保留并列。",
        "用参照加（正偏差总和减负偏差绝对值总和）除以本组有效数重建均值。"
        "逐组检查含等号与不含等号的分子，再检查极值对幅度的贡献。",
        "仅描述已观测行。数值零和合并中位数都没有自动的决策含义。未确认界限或方向时勿称达标。"
        "没有落在某一侧的观测时该侧条件均值未定义。",
        axes=[key, b["y"], "同组有效数与两侧比例"], compare="均值不区分少量大幅变化与普遍的小幅变化。",
    )


def _trace(u, v):
    """Use original consecutive positions only. Never hop over a missing value."""
    valid = np.isfinite(v)
    observed = np.flatnonzero(valid)
    row = dict(n=len(observed), missing=len(v)-len(observed), pairs=0)
    if not len(observed):
        return row
    low, high = v[valid].min(), v[valid].max()
    span = high-low
    if not np.isfinite(span):
        return

    def point(i):
        return dict(position=u[i], value=v[i])

    def mark(value):
        idx = np.flatnonzero(v == value)
        return dict(**point(idx[0]), ties=len(idx))

    row.update(low=mark(low), high=mark(high), span=span,
               start=point(observed[0]), end=point(observed[-1]))
    left = np.flatnonzero(valid[:-1] & valid[1:])
    if not len(left):
        return row
    d = v[left+1]-v[left]
    step = np.abs(d)
    gross = step.sum()
    if not np.isfinite(gross):
        return
    largest = step.max()
    ix = left[step == largest]
    row.update(pairs=len(left), gross=gross, net_observed=d.sum(), max_step=largest,
               median_step=np.median(step), rising=(d>0).sum(), falling=(d<0).sum(), flat=(d==0).sum(),
               largest_edge=dict(start=point(ix[0]), end=point(ix[0]+1), ties=len(ix)),
               step_share_of_travel=largest/gross if gross else None,
               step_relative_to_span=largest/span if span else None)
    return row


def paths(frame, b, key, x, values):
    if _ID.search(x) or x == key or x == b["y"]:
        return
    u = _numbers(frame, x)
    if u is None or not np.isfinite(u).all():
        return
    data = pd.DataFrame(dict(level=frame[key].to_numpy(), u=u[:,0], v=values))
    located = data.dropna(subset=["level"])
    if located.duplicated(["level","u"]).any():
        return  # Ordering replicates is a substantive decision.
    rows = []
    support = None
    common_axis = True
    for level, block in located.groupby("level", sort=True, observed=True):
        block = block.sort_values("u")
        axis = block.u.to_numpy()
        if support is None:
            support = axis
        common_axis &= np.array_equal(axis, support)
        row = _trace(axis, block.v.to_numpy())
        if row is None:
            return
        rows.append(dict(level=level, **row))
    if sum(r["pairs"] >= 2 and r["span"] > 0 for r in rows) < 2:
        return
    facts = dict(by=key, coordinate=x, missing_keys=len(frame)-len(located),
                 same_coordinates=common_axis,
                 leaders={k:_leaders(rows,k) for k in ("span","max_step","gross","median_step")},
                 by_group=rows)
    return _idea(
        "ordered_variation", f"按 {x} 排列后，{b['y']} 的变化集中在局部，还是分布在整个观测范围？", facts,
        "以组为索引，对齐各组取值范围、典型相邻变化、最大相邻变化和累计绝对变动。"
        "从改变判断的组回到原坐标，明确标出贡献最大的原始点或点对。重合时分开标注端点，给出并列数。",
        "逐组在原始行找极值，重新枚举相邻点。核对最大步长不超过极差，连续完整时极差不超过累计变动。"
        "检查相邻间距和有效边数，比较限制到共同坐标后的差异。",
        "只按实测坐标排序，不跨表内空值。未记录的整行、不同采样间距和不同长度会影响比较。"
        "差值不是斜率，坐标无邻接意义时弃用。并列时示例仅列最先出现的一处。",
        axes=[key, x, b["y"]],compare="同样的取值范围可能来自一个突变，也可能来自反复小幅变动。",
    )


def strata_contrasts(frame, b):
    key = b.get("group") or b.get("facet")
    if (not key or not b.get("y") or key == b["y"] or _ID.search(b["y"])
            or (b.get("group") and b.get("facet"))
            or any(b.get(k) for k in ("weight","pair","actual","predicted","time","upper","lower"))):
        return []
    if _numeric(frame[key]):
        frame = frame.copy(deep=False)
        frame[key] = frame[key].where(np.isfinite(frame[key]))
    values = _numbers(frame, b["y"])
    if values is None:
        return []
    v = values[:,0]
    out = []
    if b.get("x"):
        out.append(paths(frame, b, key, b["x"], v))
    if not b.get("x") or "threshold" in b:
        out.append(levels(frame, b, key, v))
    return [item for item in out if item]


_PERIODS = {"year": "Y", "quarter": "Q", "month": "M", "week": "W", "day": "D", "hour":"h"}


def _clock(index, cadence):
    """Return evidence about sampling. Observed regularity is never a protocol."""
    if isinstance(index, pd.DatetimeIndex):
        if index.tz is not None:
            return
        if cadence:
            if cadence not in _PERIODS:
                return
            numbers = index.to_period(_PERIODS[cadence]).asi8
            if np.any(np.diff(numbers) <= 0):
                return
            return cadence, "declared", np.diff(numbers)
        # Only recognise exact, gapless labelled calendars. A change in the
        # number of days in a month cannot establish irregular collection.
        if len(index) >= 4:
            same_clock = (index == index.normalize()).all()
            anchored = len(set(index.day)) == 1 or index.is_month_end.all()
            if same_clock and anchored:
                for k, step in (("year", 12), ("quarter", 3), ("month", 1)):
                    if (np.diff(index.to_period("M").asi8) == step).all():
                        return k, "observed_labels", np.ones(len(index)-1, dtype=int)
            for k, step in (("week", 168), ("day", 24), ("hour", 1)):
                if ((index[1:]-index[:-1]) == pd.Timedelta(hours=step)).all():
                    return k, "observed_labels", np.ones(len(index)-1, dtype=int)
    elif pd.api.types.is_numeric_dtype(index):
        ticks = _numbers(pd.DataFrame(dict(tick=index)), "tick")
        if ticks is not None:
            if cadence and (np.abs(ticks)<=2**53).all() and (ticks==np.floor(ticks)).all():
                return cadence, "declared", np.diff(ticks[:,0].astype(np.int64))
            if cadence:
                return
            diff = np.diff(ticks[:,0])
            if len(diff) and diff[0] > 0 and np.isfinite(diff).all() and (diff == diff[0]).all():
                return "step", "observed_labels", np.ones(len(diff), dtype=int)


def persistence(series, b):
    if "threshold" not in b or len(series) < 3:
        return
    clock = _clock(series.index,b.get("cadence"))
    if clock is None:
        return
    unit, origin, jumps = clock
    values = series.to_numpy()
    times = series.index
    up = b["sense"] == ">="
    met = values >= b["threshold"] if up else values <= b["threshold"]
    if not met.any():
        return
    connected = (jumps == 1) & met[1:] & met[:-1]
    starts = np.flatnonzero(met & ~np.r_[False, connected])
    ends = np.flatnonzero(met & ~np.r_[connected, False])
    sizes = ends-starts+1
    target = (np.nanmax if up else np.nanmin)(values)
    extreme = values == target

    def point(j):
        return dict(time=times[j], value=values[j])

    def neighbor(j, step):
        k = j+step
        if not 0 <= k < len(values):
            return dict(bound="sample_edge")
        if jumps[min(k,j)] != 1:
            return dict(bound="absent", missing_periods=jumps[min(k,j)]-1)
        return dict(bound="measured" if np.isfinite(values[k]) else "missing", **point(k))

    runs = []
    longest = sizes.max()
    for start,end,size in zip(starts,ends,sizes):
        runs.append(dict(first=point(start), last=point(end), count=size, longest=size==longest,
                         extremes=extreme[start:end+1].sum(), previous=neighbor(start,-1), following=neighbor(end,1)))
    assert sum(r["count"] for r in runs) == met.sum()
    facts = dict(cadence=unit, cadence_source=origin, sense=b["sense"], threshold=b["threshold"],
                 threshold_source=b["threshold_source"], n=series.count(), missing=series.isna().sum(),
                 missing_periods=(jumps-1).sum(), met=met.sum(), equal=(values==b["threshold"]).sum(),
                 extreme=point(np.flatnonzero(extreme)[0]), extreme_ties=extreme.sum(),
                 longest=sizes.max(), longest_ties=(sizes==sizes.max()).sum(),
                 extremes_in_longest=sum(r["extremes"] for r in runs if r["longest"]),
                 segments=len(runs), runs=runs)
    return _idea(
        "persistence", "偏离界限最远的时点与持续满足判据最久的区间是否一致？", facts,
        "把原量、判据线和连续区间带放在同一时间轴。分别标出沿达标方向的极值、最长区间和紧邻的反例，"
        "保留所有并列和中断。合并区间前检查时钟，持续期按含首尾的观测期数计算。",
        "逐期扫描与布尔跳变分别定位起止时点，所有段长之和应等于满足判据的期数。"
        "复查等号、缺报、未记录时段与样本首尾截断。",
        "仅描述观测期。由标签读出的等间距不保证没有漏采，须按字典核实 cadence 和时区。"
        "缺期断段并不证明当时未达标。时点值不代表期间一直成立。",
        axes=[b["time"],b["y"],"连续期数与中断原因"],compare="总达标比例和最大值都无法回答持续性。",
    )


def paired_matrix(frame, b):
    """Matched alternatives in wide form. Partition signed differences both ways.

    Compare extrema per object with the aggregate, then remove each extremum
    stratum in turn. This is an arithmetic sensitivity analysis, not a
    recommendation to discard objects selected by outcomes.
    """
    from itertools import combinations
    from fractions import Fraction

    key, cols = b.get("pair"), b.get("columns")
    if not key or not cols or key in cols or not 2 <= len(cols) <= 10:
        return
    if any(b.get(k) for k in ("x","y","group","facet","time","weight","actual","predicted","response")):
        return
    labels = frame[key]
    if labels.isna().any() or labels.duplicated().any() or (_numeric(labels) and not np.isfinite(labels).all()):
        return
    units = [b.get("units",{}).get(c) for c in cols]
    if not all(units) or len(set(units)) != 1:
        return
    values = _numbers(frame, *cols)
    if values is None:
        return
    complete = np.isfinite(values).all(axis=1)
    z = values[complete]
    ids = labels[complete].to_numpy()
    if len(z)<3 or not np.any(z != z[0]):
        return
    hi, lo = z == z.max(axis=1)[:,None], z == z.min(axis=1)[:,None]
    scores = []
    parts = {}
    for tag, edge in (("largest",hi), ("smallest",lo)):
        # Keep ties separate rather than choosing whichever column appeared first.
        owner = np.where(edge.sum(axis=1)==1,edge.argmax(axis=1),-1)
        parts[tag] = [(None if i==-1 else cols[i], owner==i) for i in np.unique(owner)]
    # Use decimal inputs for cancellation near ties. A common power-of-ten
    # scale permits exact integer reduction, including the subgroups.
    decimal = [[Decimal(str(v)) for v in row] for row in z]
    exp = max(0, -min(v.as_tuple().exponent for row in decimal for v in row))
    scale = 10**exp
    exact = [[int(Fraction(v)*scale) for v in row] for row in decimal]
    sums = list(map(sum, zip(*exact)))
    for j, name in enumerate(cols):
        scores.append(dict(measure=name, total=sums[j]/scale, mean=sums[j]/(scale*len(z)),
                           descending_rank=1+sum(v>sums[j] for v in sums),
                           unique_high=(hi[:,j] & (hi.sum(axis=1)==1)).sum(),
                           unique_low=(lo[:,j] & (lo.sum(axis=1)==1)).sum(),
                           shared_high=(hi[:,j] & (hi.sum(axis=1)>1)).sum(),
                           shared_low=(lo[:,j] & (lo.sum(axis=1)>1)).sum()))
    pairs = []
    for i,j in combinations(range(len(cols)),2):
        d = [row[i]-row[j] for row in exact]
        total = sum(d)
        assert total == sums[i]-sums[j]

        def summarize(indices):
            diff = [d[k] for k in indices]
            signed = sum(diff)
            def witness(value):
                return dict(key=ids[indices[diff.index(value)]], delta=value/scale, ties=diff.count(value))
            return dict(n=len(diff), positive=sum(v>0 for v in diff), negative=sum(v<0 for v in diff),
                        tied=diff.count(0), difference=signed/scale, rest=(total-signed)/scale,
                        sign_reversal=(total-signed)*total<0,
                        highest=witness(max(diff)), lowest=witness(min(diff)))

        row = dict(first=cols[i], second=cols[j], overall=summarize(range(len(z))))
        for tag, groups in parts.items():
            row[tag] = [dict(measure=name,**summarize(np.flatnonzero(mask))) for name,mask in groups]
        pairs.append(row)
    return _idea(
        "paired_contributions", "对象内的相对位置、差值方向与跨对象累计差是否一致？", dict(
            by=key, n=len(z), omitted=len(frame)-len(z), unit=units[0], scores=scores, pairs=pairs),
        "按对象对齐同量纲各列。并排读逐列均值与各自在行内单独最高、最低的次数。"
        "任选有研究依据的一对，用带符号差的分布与分层贡献解释次序。用原键定位两端例证，保留并列。",
        "每对均为第一列减第二列。核对正负平数之和以及每层差加其余层差等于总体差。"
        "分别按行内最大项和最小项分层，检查逐层去掉后是否翻转。两套划分不能重复相加。",
        "仅保留各列共同完整的行。先确认同单位同含义及跨行可加性。不能相加时仅比较差值和均值。"
        "行内同极值者另列并列层，层名为空。分层由结果决定，只说明算术贡献，不推断机制或效果。",
        axes=[key,"对象内差","累计贡献"], compare="相关矩阵无法区分低频大幅与高频小幅的净贡献。",
    )

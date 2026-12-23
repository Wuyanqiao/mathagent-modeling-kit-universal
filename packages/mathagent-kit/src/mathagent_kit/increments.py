"""Descriptive structure functions at specified separations on discrete axes.

An offset joins actual coordinate labels, not positions in the file. Shared
origins and separate denominators are reported together. The defaults are
dyadic scales, chosen without ever looking at the response.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from .comparisons import _clock
from .exploration import _idea, _numbers, _times
from .lens import _ID


def _moments(delta):
    # Scale before squaring to avoid overflow on a finite physical scale.
    scale = np.max(np.abs(delta))
    if not scale:
        return dict(mean=0., mean_absolute=0., rms=0.)
    z = delta/scale
    return dict(mean=z.mean()*scale, mean_absolute=np.abs(z).mean()*scale,
                rms=np.sqrt(np.mean(z*z))*scale)


def _sample(series, cadence):
    index = series.index
    if isinstance(index, pd.DatetimeIndex):
        if not cadence:
            raise ValueError("日期间隔比较需指定 cadence。")
        clock = _clock(index, cadence)
        if not clock:
            raise ValueError("时间单位内有重复或时间带不明确，请先确认周期和聚合规则。")
        return np.r_[0, np.cumsum(clock[2])]
    ticks = index.to_numpy(dtype=float)
    if (not np.isfinite(ticks).all() or (np.abs(ticks)>2**53).any()
            or not np.equal(ticks,np.floor(ticks)).all()):
        raise ValueError("请用精确整数刻度表示声明的间隔，勿按行号或浮点近似配对。")
    return ticks.astype(np.int64)


def contrast(frame,b,proposal):
    if not (b.get("offsets") or b.get("cadence")):
        return
    if "threshold" in b and not b.get("offsets"):
        return  # Independent event checks do not require an increment analysis.
    axis = b.get("time") or b.get("x")
    if not axis or not b.get("y") or any(b.get(k) for k in (
            "group","facet","pair","weight","actual","lower","upper","directions","response","x_end","denominator")):
        if b.get("offsets"):
            raise ValueError("间隔比较需一条具有明确位置和测量量的序列。请先按研究对象分开。")
        return
    if b.get("time"):
        series = _times(frame,b,proposal)
    else:
        v = _numbers(frame,axis,b["y"])
        if v is None or not np.isfinite(v[:,0]).all() or _ID.search(axis):
            raise ValueError("指定有距离意义且无缺测的坐标，不能用标识码作为距离。")
        series = pd.Series(v[:,1],index=v[:,0]).sort_index()
    if series is None or series.index.has_duplicates:
        if b.get("offsets"):
            raise ValueError("位置缺失、重复或有效样本不足，不能建立唯一的坐标配对。")
        return
    ticks = _sample(series, b.get("cadence"))
    values = series.to_numpy()
    offsets = b.get("offsets")
    if not offsets:
        if len(ticks)<8 or series.nunique()<2:
            return
        # Stop before scales consume most of the span. Limit the exploratory
        # family on long records; the explicit route accepts other scales.
        offsets = [2**j for j in range(12) if 2**j <= (ticks[-1]-ticks[0])//3]
    index = pd.Index(ticks)

    def matches(h):
        right = index.get_indexer(ticks+h)
        left = np.flatnonzero((right>=0) & np.isfinite(values) & np.isfinite(values[right]))
        return left, right[left]

    shared = np.isfinite(values)
    for h in offsets:
        left,_ = matches(h)
        valid = np.zeros(len(ticks), dtype=bool)
        valid[left] = True
        shared &= valid
    rows = []
    for h in offsets:
        left,right = matches(h)
        n = len(left)
        row = dict(offset=h,n=n)
        rows.append(row)
        if not n:
            continue
        delta = values[right]-values[left]
        if not np.isfinite(delta).all():
            raise ValueError("差值超出数值范围，请先等价换算。")
        absolute = np.abs(delta)

        def examples(mask):
            loc = np.flatnonzero(mask)
            return dict(count=len(loc), truncated=len(loc)>6, examples=[
                dict(start=series.index[left[j]], end=series.index[right[j]],
                     first=values[left[j]], second=values[right[j]], delta=delta[j])
                for j in loc[:6]])

        row.update(**_moments(delta), median_absolute=np.median(absolute),
                   rising=(delta>0).sum(), falling=(delta<0).sum(),
                   unchanged=examples(delta==0), largest=examples(absolute==absolute.max()),
                   shared=_moments(delta[shared[left]]) if shared.any() else None)
    if not b.get("offsets") and sum(r["n"]>=3 for r in rows)<2:
        return
    facts = dict(axis=axis, measure=b["y"], unit=b.get("cadence",b.get("units",{}).get(axis)),
                 source="declared" if b.get("offsets") else "dyadic",
                 domain=[series.index[0],series.index[-1]], shared_origins=shared.sum(), comparisons=rows)
    return _idea("scale_increments","改变比较距离以后，典型差异、漂移方向和极端变化是否一致？",facts,
                 "按真实坐标差配对。横轴为间隔，用同一单位比较有符号均差、绝对均差或均方根，"
                 "标明可配对数。回到原量标出方向、相等或极值的端点。若需分窗，先限定两个端点所在范围再配对。",
                 "按原坐标独立枚举，核对不重复计数、边界、缺测和重叠起点。比较所有可配对与各间隔共同起点的读数。",
                 "共享起点不能消除序列依赖。端点之间可以有缺测，不能解释为连续路径。"
                 "二倍间隔仅供探索，不能替代指定距离。某一距离差异较小不证明周期、机制或预测能力。",
                 axes=[axis,b["y"],"间隔与配对数"],compare="相邻差只覆盖一个尺度，平均有符号差可能抵消。",
                 status="descriptive" if any(r["n"] for r in rows) else "check_inputs")

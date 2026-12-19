"""Comparisons on declared strata, ordered pairs and observed common support."""

from __future__ import annotations

from decimal import Decimal, localcontext
from fractions import Fraction
from itertools import combinations

import numpy as np
import pandas as pd

from .lens import _native, _numeric


def _mean(values):
    # Work with the round-trip decimals so e.g. (0.1 + 0.2) / 2 ties 0.15.
    return Fraction(sum(Decimal(str(v)) for v in values)) / len(values)


def _weight_row(block):
    q = block.dropna()
    n = len(q)
    row = dict(rows=len(block), n=n, missing=len(block) - n, zero_weight=(q.weight == 0).sum(),
               equal_mean=None, weighted_mean=None, shift=None, max_weight_share=None,
               max_weight_ties=0, after_drop=None, equal_rank=None, weighted_rank=None, rank_change=None)
    if not n:
        return row
    y = [Decimal(str(v)) for v in q.y]
    w = [Decimal(str(v)) for v in q.weight]
    total, top = sum(w), max(w)
    sy, swy = sum(y), sum(a * v for a, v in zip(w, y))
    row["equal_mean"] = Fraction(sy) / n
    if not total:
        return row
    row["weighted_mean"] = Fraction(swy) / Fraction(total)
    row["shift"] = row["weighted_mean"] - row["equal_mean"]
    largest = [v for a, v in zip(w, y) if a == top]
    row.update(max_weight_share=float(top / total), max_weight_ties=len(largest))
    if total > top:
        # The remaining means and their difference are affine in the removed
        # observation. Two endpoints cover all tied choices in linear time.
        equal, weighted, shifts = [], [], []
        for v in (min(largest), max(largest)):
            a = Fraction(sy - v) / (n - 1)
            c = Fraction(swy - v * top) / Fraction(total - top)
            equal.append(float(a))
            weighted.append(float(c))
            shifts.append(float(c - a))
        row["after_drop"] = dict(n=n - 1, equal_range=sorted(equal),
                                 weighted_range=sorted(weighted), shift_range=sorted(shifts))
    return row


def _weights(frame, b, q, keys):
    from .invention import _idea

    if q.weight.isna().any() or (q.weight < 0).any() or not (q.weight > 0).any():
        return
    groupers = [frame[k] for k in keys]
    rows = []
    for name, block in q.groupby(groupers, observed=True, sort=True):
        levels = name if isinstance(name, tuple) else (name,)
        rows.append(dict(levels=dict(zip(keys, levels)), **_weight_row(block)))
    if not rows:
        return
    valid = [r for r in rows if r["shift"] is not None]
    for field, rank in (("equal_mean", "equal_rank"), ("weighted_mean", "weighted_rank")):
        ordered = sorted((r[field] for r in valid), reverse=True)
        ranks = {}
        for i, v in enumerate(ordered, 1):
            ranks.setdefault(v, i)
        for r in valid:
            r[rank] = ranks[r[field]]
    for r in rows:
        if r["shift"] is not None:
            r["rank_change"] = r["weighted_rank"] - r["equal_rank"]
        for key in ("equal_mean", "weighted_mean", "shift"):
            if r[key] is not None:
                r[key] = float(r[key])
    facts = dict(by=keys, rows=len(frame), missing_keys=frame[keys].isna().any(axis=1).sum(),
                 ranked=len(valid), ranks_changed=sum(r["rank_change"] != 0 for r in valid), by_group=rows)
    return _idea(
        "group_weights", f"按{'、'.join(keys)}分别加权，{b['y']} 的均值与排序如何改变？",
        facts,
        "逐组标有效行数、两种均值和降序名次。共用零线画加权减等权的差，叠加逐一去掉一条最大权重记录"
        "后的差值范围。仅在两均值都可算的组内排名，并列同名次且占位，名次变化为加权名次减等权名次。",
        "用各组自身的权重总和复算。核对零权重行是否计入等权分母，最大权重并列时逐条单独删除并重算两种均值。",
        "仅比较组键和数值齐全的行。权重总和为零时加权结果未定义，删除范围不是置信区间。"
        "核实一行的含义及权重口径，降序不表示优劣，改权重不说明因果。",
    )


def _paired(frame, b, q, changes):
    from .invention import _idea, _pair_counts

    first, last = changes["metrics"]["order"]
    q = q.assign(unit=frame[b["pair"]], condition=frame[b["group"]]).dropna()
    complete = q.pivot(index="unit", columns="condition", values="y").reindex(columns=[first, last]).dropna()
    n = len(complete)
    if n < 2 or n != changes["n"]:
        return
    a, c = complete.to_numpy().T
    delta = c - a
    if not np.isfinite(delta).all():
        return
    comparable, same, reversed_count = _pair_counts(a, c)
    both = sum(int(k) * (int(k) - 1) // 2 for k in complete.value_counts())
    total = n * (n - 1) // 2
    facts = dict(n=n, order=[first, last], incomplete=changes["metrics"]["incomplete"],
                 missing_id=frame[b["pair"]].isna().sum(), increases=(delta > 0).sum(),
                 decreases=(delta < 0).sum(), unchanged=(delta == 0).sum(),
                 change_range=[delta.min(), delta.max()], mean_change=float(_mean(c) - _mean(a)),
                 comparisons=total, concordant=same, discordant=reversed_count, tied_both=both,
                 tied_first_only=total - comparable - both, tied_last_only=comparable - same - reversed_count)
    if reversed_count:
        # Equal first values are secondarily sorted by the last value, so an
        # adjacent descent always witnesses a strict reversal on both axes.
        idx = np.lexsort((c, a))
        i = np.flatnonzero(c[idx[1:]] < c[idx[:-1]])[0]
        facts["example"] = [[a[j], c[j]] for j in idx[i:i + 2]]
    return _idea(
        "pair_order", f"从 {first} 到 {last}，对象各自的增减与相互次序的变化一致吗？", facts,
        "按首个条件排序，逐对象对齐两个条件下的值及后减前的差。另比较任意两个完整对象在两次测量中"
        "是同序、逆序、仅一侧并列还是两侧均并列，标出逆序实例。",
        "对调两个条件再按同一对象配齐，逆序数应不变，个体增减应对调。枚举小样本核对五类之和。",
        "仅限条件顺序明确的完整对象。对象对共享观测，不能作为独立样本。方向一致也可能有次序翻转。",
    )


def _distribution(frame, b, q):
    from .invention import _idea

    groups, pairs = [], []
    arrays = {}
    for label, block in q.y.groupby(frame[b["group"]], observed=True, sort=True):
        v = np.sort(block.dropna().to_numpy())
        mean = _mean(v) if len(v) else None
        groups.append(dict(group=label, n=len(v), missing=len(block) - len(v),
                           mean=float(mean) if mean is not None else None))
        if len(v):
            arrays[label] = v, mean
    if not any(v[0] != v[-1] for v, _ in arrays.values()):
        return
    for a, c in combinations(arrays, 2):
        x, mx = arrays[a]
        y, my = arrays[c]
        n = len(x) * len(y)
        above = int(np.searchsorted(x, y, side="left").sum())
        below = n - int(np.searchsorted(x, y, side="right").sum())
        pairs.append(dict(first=a, second=c, comparisons=n, second_higher=above, first_higher=below,
                          ties=n - above - below, mean_difference=float(my - mx),
                          opposite=(above - below) * (my - mx) < 0))
    if not pairs:
        return
    return _idea(
        "group_distribution", f"均值较高的一组，{b['y']} 在跨组逐行比较中也更常较高吗？",
        dict(by=b["group"], missing_keys=frame[b["group"]].isna().sum(), by_group=groups, by_pair=pairs),
        "每组显示原始值、均值和有效行数。对每两组取全部跨组组合，在同一行并列第二组减第一组的均值差"
        "及第二组较高、并列、第一组较高的比例。突出均值方向与多数比较相反的情形。",
        "用两组有效数的乘积核验三类计数之和，逐组去掉一个极端值重算，核对均值方向是否稳定。",
        "组合数不是独立样本量。未指定配对时只比较两个经验分布，不推断个体变化、因果或显著性。",
    )


def _time(frame, b, q):
    from .invention import _idea

    located = q.assign(stamp=frame[b["time"]], label=frame[b["group"]]).dropna(subset=["stamp", "label"])
    if not _numeric(located.stamp):
        located["stamp"] = pd.to_datetime(located.stamp)
    if located.stamp.nunique() * located.label.nunique() > 5_000_000:
        return  # Avoid materialising a sparse Cartesian product.
    wide = located.pivot(index="stamp", columns="label", values="y").sort_index()
    if len(wide.columns) < 2:
        return
    shared = wide.dropna()
    means = {k: _mean(v.dropna()) for k, v in wide.items()}
    groups, pairs = [], []
    for k, v in wide.items():
        groups.append(dict(group=k, n=v.count(), own_mean=float(means[k]),
                           common_mean=float(_mean(shared[k])) if len(shared) else None))
    for a, c in combinations(wide.columns, 2):
        both = wide[[a, c]].dropna()
        own = means[c] - means[a]
        row = dict(first=a, second=c, n=len(both), own_difference=float(own),
                   common_difference=None, opposite=None)
        if len(both):
            common = _mean(both[c]) - _mean(both[a])
            row.update(common_difference=float(common), opposite=own * common < 0,
                       first_time=both.index[0], last_time=both.index[-1],
                       second_higher=(both[c] > both[a]).sum(), first_higher=(both[a] > both[c]).sum(),
                       ties=(both[a] == both[c]).sum())
        pairs.append(row)
    return _idea(
        "common_time", "只保留各组都有实测值的时点，组间均值差的方向会改变吗？",
        dict(by=b["group"], unlocated=len(frame) - len(located), missing=located.y.isna().sum(),
             recorded_times=len(wide), common_times=len(shared), by_group=groups, by_pair=pairs),
        "对齐真实时间轴画各组覆盖带，分开标缺测、未记录与实测值。组别表列各自和所有组共同时点的均值。"
        "两两比较另取该两组的交集，并列各自均值差与交集上的均值差，方向为第二组减第一组。",
        "逐时点核对两个组都有值，再平均同一时点之差。核对共同分母和差值正负次数，空交集保留空白。",
        "只按完全相同的时点匹配，首末时点之间可能有空缺。不插值。均值按实测时点等权，"
        "不代表按时长加权的均值，共同支持也不能排除缺失偏差。",
    )


def explore(frame, b, proposal) -> list[dict]:
    """Use the original brief for explicit order and lens for structural checks."""
    from .invention import _rows

    keys = list(dict.fromkeys(b[k] for k in ("group", "facet") if b.get(k)))
    if not keys or not b.get("y") or b["y"] in keys:
        return []
    findings = {f["id"]: f for f in proposal["findings"]}
    weighted = bool(b.get("weight"))
    q = _rows(frame, b, "weight y" if weighted else "y")
    if q is None:
        return []
    # Lens cleans non-finite numeric keys on its own copy. Match that support
    # without casting integer identifiers to float or changing the source.
    frame = frame.copy(deep=False)
    for k in keys + [b[r] for r in ("pair", "time") if b.get(r)]:
        if _numeric(frame[k]):
            frame[k] = frame[k].where(np.isfinite(frame[k]))
    idea = None
    with localcontext() as ctx, np.errstate(over="ignore", invalid="ignore"):
        # Exact sums of products across the full binary64 exponent range.
        ctx.prec = 1400
        try:
            if weighted:
                if "weights" in findings and b["weight"] not in keys:
                    idea = _weights(frame, b, q, keys)
            elif not any(b.get(k) for k in ("facet", "x", "response", "actual", "predicted", "denominator")):
                if b.get("pair"):
                    if b.get("order") and not b.get("time") and "changes" in findings:
                        idea = _paired(frame, b, q, findings["changes"])
                elif b.get("time"):
                    if "timing" in findings:
                        idea = _time(frame, b, q)
                elif "spread" in findings:
                    idea = _distribution(frame, b, q)
        except OverflowError:
            # A difference outside the finite representable range is not a usable axis.
            return []
    return [_native(idea)] if idea else []

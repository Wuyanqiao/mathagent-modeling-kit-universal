"""Evidence for figure design, before any rendering or statistical inference.

The brief names *roles* in the data. No matching on familiar dataset/column
names, no training, no tests of significance, no invented uncertainty.
Each view reports its own denominator, so that selecting another view cannot
quietly transfer results calculated on a different set of observations.
"""

from __future__ import annotations

import csv
from itertools import combinations
import math
from pathlib import Path
import re

import numpy as np
import pandas as pd

_ROLES = "x y x_end y_end group facet time pair weight lower upper actual predicted denominator numerator response".split()
_ID = re.compile(r"(^|[_\s-])(id|index|uuid|code|key)$|编号|编码|序号|标识", re.I)
_INTENTS = {
    "joint": "关系|相关性|关联|交互|重叠|association|relationship|overlap|scatter",
    "distribution": "分布|分位|尾部|长尾|组间|distribution|quantile|tail",
    "trajectory": "时序|时间|趋势|轨迹|动态|演化|trend|series|trajectory|evolution",
    "seasonality": "周期|季节|距平|seasonal|anomal",
    "paired": "配对|同一对象|前后|paired|within.subject",
    "calibration": "残差|校准|预测误差|预测偏差|拟合诊断|residual|calibrat|prediction error",
    "interval": "区间|误差棒|不确定|interval|uncertainty",
    "frontier": "权衡|帕累托|非支配|pareto|trade[ -]?off|frontier",
    "matrix": "矩阵|多变量|多重共线|matrix|multivariate|collinear",
}


def read_frame(data) -> pd.DataFrame:
    """Use the same local table for discovery and drawing. Never fetch URLs."""
    if isinstance(data, pd.DataFrame):
        frame = data.copy()
    else:
        if not isinstance(data, (str, Path)) or re.match(r"^([a-zA-Z]+://|[\\/]{2})", str(data)):
            raise ValueError("需要本地数据表或 DataFrame。")
        path = Path(data)
        ext = path.suffix.lower()
        if ext in {".csv", ".tsv"}:
            sep = "\t" if ext == ".tsv" else ","
            with path.open("rb") as raw:
                codecs = (
                    ("utf-16",) if raw.read(2) in (b"\xff\xfe", b"\xfe\xff") else ("utf-8-sig", "gb18030")
                )
            for codec in codecs:
                try:
                    with path.open(encoding=codec, newline="") as stream:
                        header = next(csv.reader(stream, delimiter=sep), [])
                        if len(header) != len(set(header)):
                            raise ValueError("列名重复，请先消歧。")
                    # Preserve identifiers with leading zeros and string codes such as "NA".
                    frame = pd.read_csv(
                        path, sep=sep, encoding=codec, dtype=str, keep_default_na=False, na_values=[""]
                    )
                    for label in frame:
                        values = frame[label]
                        if not values.astype("string").str.match(r"^0\d+", na=False).any():
                            clean = values.mask(values.isin(["NA", "NaN", "nan", "N/A", "null", "NULL"]))
                            numbers = pd.to_numeric(clean, errors="coerce")
                            if numbers.notna().sum() == clean.notna().sum():
                                frame[label] = numbers
                    break
                except UnicodeDecodeError:
                    if codec == codecs[-1]:
                        raise
        elif ext in {".xlsx", ".xls", ".xlsm"}:
            frame = pd.read_excel(path, sheet_name=0, header=None, keep_default_na=False, na_values=[""])
            if frame.empty:
                raise ValueError("工作表为空。")
            frame.columns = frame.iloc[0].tolist()
            frame = frame.iloc[1:].infer_objects()
        else:
            raise ValueError("只支持 CSV、TSV、Excel 或 DataFrame。")
    frame.columns = frame.columns.map(str)
    if not frame.columns.is_unique:
        raise ValueError("列名重复，请先消歧。")
    # Ensure subsequent differences stay signed even with uint arrays.
    for c in frame:
        if _numeric(frame[c]) and (
            pd.api.types.is_unsigned_integer_dtype(frame[c]) or pd.api.types.is_float_dtype(frame[c])
        ):
            if pd.api.types.is_unsigned_integer_dtype(frame[c]) and (frame[c].dropna() > 2**53).any():
                continue
            frame[c] = frame[c].astype(float)
    return frame.reset_index(drop=True)


def _native(obj):
    if isinstance(obj, dict):
        return {str(k): _native(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple, np.ndarray)):
        return [_native(x) for x in obj]
    if isinstance(obj, np.generic):
        obj = obj.item()
    if isinstance(obj, float) and not math.isfinite(obj):
        return None
    if obj is None or isinstance(obj, (int, float, str, bool)):
        return obj
    return str(obj)


def _numeric(s):
    return (
        pd.api.types.is_numeric_dtype(s)
        and not pd.api.types.is_bool_dtype(s)
        and not pd.api.types.is_complex_dtype(s)
    )


def _column(s, roles):
    values = s.dropna()
    n, k = len(values), values.nunique()
    details = dict(n=n, missing=len(s) - n, unique=k, roles=roles)
    if not n:
        kind = "empty"
    elif "pair" in roles or (_ID.search(s.name) and not roles):
        kind = "identifier"
    elif "time" in roles or pd.api.types.is_datetime64_any_dtype(s):
        kind = "time"
    elif {"facet", "group"}.intersection(roles) or pd.api.types.is_bool_dtype(s):
        kind = "category"
    elif _numeric(s):
        kind = "numeric"
        lo, q1, median, q3, hi = values.quantile([0, 0.25, 0.5, 0.75, 1]).astype(float)
        gap = 1.5 * (q3 - q1)
        details.update(
            min=lo,
            q1=q1,
            median=median,
            q3=q3,
            max=hi,
            mean=values.mean(),
            skew=values.skew() if n >= 3 and k > 1 else None,
            outside_iqr_fences=int(((values < q1 - gap) | (values > q3 + gap)).sum()) if n >= 4 else None,
            log_candidate=0 < lo and hi > 100 * lo,
        )
    else:
        kind = "category" if k <= 30 or k <= n / 2 else "text"
    return dict(type=kind, missing_rate=(len(s) - n) / len(s) if len(s) else None, **details)


def _r(x, y):
    if len(x) < 3 or x.nunique() < 2 or y.nunique() < 2:
        return None
    # Scaling avoids overflow when the units are extremely large or small.
    a, b = x.astype(float), y.astype(float)
    r = (a / a.abs().max()).corr(b / b.abs().max())
    return float(r) if np.isfinite(r) else None


def _bands(x, y, bins_requested=None):
    """Empirical strata. Keep ties together, sparse strata visible."""
    if len(x) < 20 or x.nunique() < 3:
        return []
    bins = pd.qcut(x, q=bins_requested or min(5, len(x) // 10), duplicates="drop", labels=False)
    summary = []
    for _, g in y.groupby(bins, observed=True):
        xs = x.loc[g.index]
        p10, q1, mid, q3, p90 = g.quantile([0.10, 0.25, 0.50, 0.75, 0.90])
        summary.append(
            dict(
                n=len(g),
                x_min=xs.min(),
                x_max=xs.max(),
                x_median=xs.median(),
                p10=p10,
                q1=q1,
                median=mid,
                q3=q3,
                p90=p90,
            )
        )
    return summary


def _bin_sensitivity(x, y):
    """Vary one display choice. Never optimize binning on evaluation results."""
    runs = []
    for k in range(3, min(7, len(x) // 10) + 1):
        rows = _bands(x, y, k)
        if len(rows) != k or min(row["n"] for row in rows) < 5:
            continue
        med = np.asarray([row["median"] for row in rows])
        width = np.array([row["q3"] - row["q1"] for row in rows])
        delta = np.diff(med)
        runs.append(
            dict(
                groups=k,
                smallest_group=min(row["n"] for row in rows),
                endpoint_difference=med[-1] - med[0],
                reversal=bool((delta > 0).any() and (delta < 0).any()),
                narrowest=(np.flatnonzero(width == width.min()) + 1).tolist(),
                widest=(np.flatnonzero(width == width.max()) + 1).tolist(),
            )
        )
    return runs if len(runs) > 1 else []


def _frontier(x, y, directions):
    """Observed non-dominance, allowing exact ties, in O(n log n)."""
    values = np.column_stack([x, y]).astype(float)
    a, b = (values * [1 if d == "min" else -1 for d in directions]).T
    order = np.lexsort((b, a))
    best = np.minimum.accumulate(b[order])
    keep = np.r_[True, best[1:] < best[:-1]]
    points = values[order[keep]]
    return dict(
        distinct_points=len(np.unique(values, axis=0)),
        efficient_points=len(points),
        efficient_rows=int(pd.MultiIndex.from_arrays([x, y]).isin(list(map(tuple, points))).sum()),
        x_range=[points[:, 0].min(), points[:, 0].max()],
        y_range=[points[:, 1].min(), points[:, 1].max()],
    )


POOLED = frozenset(("calibration", "frontier", "seasonality", "interval", "matrix"))


def frontier_blocker(frame, profile=None):
    """Never rank a known infeasible point, even if it dominates both axes."""
    flags = {"feasible", "is_feasible", "valid_solution", "可行", "是否可行", "可行性"}
    inverse = {"infeasible", "is_infeasible", "不可行", "是否不可行"}
    message = "先核实约束，分层标出不可行或可行性未知的点，仅用可行解计算支配关系。请定制绘图后 proof。"
    if (profile or {}).get("includes_infeasible"):
        return message
    for c in frame:
        key = str(c).strip().lower()
        if key in flags | inverse:
            allowed = (
                {"true", "1", "1.0", "yes", "是", "可行", "feasible"}
                if key in flags
                else {"false", "0", "0.0", "no", "否"}
            )
            if not frame[c].map(lambda x: str(x).strip().lower() in allowed).all():
                return message
    return ""


class _Study:
    def __init__(self, df, brief, designs, data_profile):
        self.designs, self.data_profile = set(designs), data_profile
        self.df, self.b = df, dict(brief)
        self.findings, self.risks, self.questions = [], [], []
        self.views, self.excluded = [], {}
        self.custom = []
        self.cautions = {}
        self.ack = self.b.get("acknowledge_risks", [])
        if not isinstance(self.ack, list) or not all(isinstance(v, str) for v in self.ack):
            raise ValueError("acknowledge_risks 需列出已核实的具体风险代码。")
        roles = {r: self.b[r] for r in _ROLES if self.b.get(r) is not None}
        for r, c in roles.items():
            if not isinstance(c, str) or c not in df:
                raise ValueError(f"{r} 列无效。请按原表指定列名。")
        self.units = self.b.get("units", {})
        if not isinstance(self.units, dict):
            raise ValueError("units 需按实际列名映射单位。")
        if any(not isinstance(v, str) for v in self.units.values()):
            raise ValueError("每个单位须为文本。")
        if not isinstance(self.b.get("labels", {}), dict):
            raise ValueError("labels 须为按列名映射的标签。")
        self.goal = str(self.b.get("goal") or "").strip()
        self.intent = str(self.b.get("intent") or "").lower()
        self.chart = str(self.b.get("chart") or "").lower()
        if not self.goal:
            self.questions.append("这张图要回答什么问题？请明确比较对象、目标量和足以推翻预期的现象。")
        for c in df:
            if _numeric(df[c]):
                valid = np.isfinite(df[c].to_numpy(dtype=float, na_value=np.nan))
                nonfinite = (~valid & df[c].notna()).sum()
                if nonfinite:
                    self.risks.append(f"{c} 有 {nonfinite} 个非有限值，排除并披露分母。")
                    df.loc[~valid, c] = np.nan
        self.columns = {c: _column(df[c], [r for r in roles if roles[r] == c]) for c in df}
        self.profile = dict(rows=len(df), columns=self.columns)
        for c, meta in self.columns.items():
            if not meta["roles"]:
                continue
            if _ID.search(c) and set(meta["roles"]).intersection({"x", "y", "actual", "predicted"}):
                self.caution(f"identifier/{c}", f"{c} 疑似标识码，请确认是否有数值距离含义。")
            if meta["missing"]:
                self.risks.append(f"{c} 缺 {meta['missing']}/{len(df)}，核对缺测分组与原因，严禁补零。")
            if abs(meta.get("skew") or 0) >= 1:
                self.risks.append(f"{c} 偏态，比较中位数和分位距，保留极端值。")
            if meta.get("log_candidate"):
                self.risks.append(f"{c} 为正且跨两级以上，比较原轴与对数轴，注明单位与底数。")
        if self.b.get("denominator") and self.b["denominator"] == self.b.get("x"):
            self.risks.append("横轴同时进入分母，关联可能源于数学耦合，对照原始分子或绝对量。")
            self.custom.append("共用横轴叠对原始分子与占比的条件分位数，辨别分母耦合。")

    def caution(self, code, text):
        """Acknowledge a specific interpretation risk, never an invalid input."""
        self.cautions[code] = dict(warning=text, acknowledged=code in self.ack)
        self.risks.append(text)
        if code not in self.ack:
            self.questions.append(f"{text} 核实后可在 acknowledge_risks 列出 {code}。")

    def find(self, key, columns, n, text, **metrics):
        self.findings.append(dict(id=key, columns=columns, n=n, metrics=metrics, interpretation=text))

    def eligible(self, key, n, reason, panels, caveat, evidence, priority):
        self.views.append(
            dict(
                id=key,
                eligible=True,
                n=n,
                reason=reason,
                panels=panels,
                caveat=caveat,
                evidence=evidence,
                priority=priority,
            )
        )

    def need(self, key, names, numeric, minimum=2):
        cols = [self.b.get(r) for r in names.split()]
        if not all(cols):
            self.excluded[key] = f"需要指定 {names}。"
        elif len(set(cols)) != len(cols):
            self.excluded[key] = "各角色须为不同列。"
        elif any(not _numeric(self.df[self.b[r]]) for r in numeric.split()):
            self.excluded[key] = f"需要实数列 {numeric}，核对类型和单位。"
        else:
            frame = self.df[cols].dropna()
            if len(frame) >= minimum:
                return frame
            self.excluded[key] = f"共同有效记录不足 {minimum} 条。"
        return None

    def groups(self):
        b, df = self.b, self.df
        keys = list(dict.fromkeys(b[r] for r in ("group", "facet") if b.get(r)))
        if keys:
            counts = df.groupby(keys, observed=True, sort=False).size()
            expected = math.prod(df[c].nunique() for c in keys)
            self.profile["strata"] = dict(
                by=keys,
                levels=len(counts),
                unobserved_cells=expected - len(counts),
                minimum=counts.min(),
                maximum=counts.max(),
                missing_keys=len(df) - counts.sum(),
            )
            if len(counts) > 12:
                self.risks.append("交叉组超过 12 个，用共享尺度的分面或分图，勿将小组静默合并。")
            if len(counts) and counts.max() > counts.min() * 3:
                self.risks.append("组间样本失衡，标注各组有效样本数，核实组别占比。")
        if b.get("group"):
            labels = list(df[b["group"]].dropna().unique())
            names = set(map(str, labels))
            if len(names) != len(labels):
                raise ValueError("分组名转为文本后重复，请先统一类型。")
            if "order" in b:
                order = b["order"]
                if (
                    not isinstance(order, (list, tuple))
                    or len(order) != len(names)
                    or set(map(str, order)) != names
                ):
                    raise ValueError("order 必须列出全部实测组别且不得重复。")
        if b.get("weight"):
            w = df[b["weight"]]
            if not _numeric(w) or w.isna().any() or (w < 0).any() or w.sum() <= 0:
                raise ValueError("权重须完整、有限、非负且总和大于零。")
            self.find(
                "weights",
                [w.name],
                len(w),
                "权重集中度仅为描述，不替代抽样设计。",
                zero=(w == 0).sum(),
                kish_n=1 / ((w / w.sum()) ** 2).sum(),
            )
            self.custom.append("先确认频数或抽样权重及目标总体，对照加权和未加权分位数。")
            if b.get("y") and _numeric(df[b["y"]]):
                v = df[b["y"]].dropna()
                wv = w.loc[v.index]
                if wv.sum() > 0:
                    self.find(
                        "weighted_mean",
                        [w.name, v.name],
                        len(v),
                        "同一有效样本按输入权重与按行等权计算。",
                        mean=v.mean(),
                        weighted_mean=np.average(v, weights=wv),
                    )

    def distribution(self):
        g, y = self.b.get("group"), self.b.get("y")
        q = self.need("distribution", "group y" if g else "y", "y")
        if q is None:
            return
        groups = self.df.groupby(g, sort=False, observed=True) if g else [("all", self.df)]
        if len(groups) > 8:
            self.excluded["distribution"] = "组数多于 8，分面后再比较。"
            return
        stats = []
        for label, block in groups:
            v = block[y].dropna()
            stats.append(
                dict(
                    label=str(label),
                    total=len(block),
                    n=len(v),
                    median=v.median() if len(v) else None,
                    q1=v.quantile(0.25) if len(v) >= 4 else None,
                    q3=v.quantile(0.75) if len(v) >= 4 else None,
                )
            )
        smallest = min(row["n"] for row in stats)
        self.find("spread", list(q), len(q), "各组使用自身非缺失观测，保留失访分母。", groups=stats)
        if smallest < 10:
            self.risks.append(f"最小组只有 {smallest} 个有效值，优先逐点，不画平滑密度或裸均值柱。")
        if len(q) < 5 or q[y].nunique() == 1:
            self.risks.append(
                "仅有少量观测或数值不变，比较一句话、数字表和逐点图，不绘制虚假的平滑结构。"
            )
        if smallest == 0:
            self.excluded["distribution"] = "至少一组完全缺测，先显示缺失率。"
            return
        if self.b.get("pair"):
            self.risks.append("组间分布忽略同一对象的配对结构，不据此判断个体变化。")
        panels = ["保留原始观测及并列频次，比较范围"]
        if smallest >= 5 and len(stats) <= 4:
            panels.append("对照各组经验分位数，检查差异集中在中心或尾部")
        self.eligible(
            "distribution",
            len(q),
            f"{len(stats)} 组，最小有效 n={smallest}，核对分布形态。",
            panels,
            "标明每组分母，四分位区间不代表均值置信区间。",
            ["spread"],
            1,
        )

    def joint(self):
        x, y, g = (self.b.get(r) for r in ("x", "y", "group"))
        q = self.need("joint", "x y group" if g else "x y", "x y", 3)
        if q is None:
            return
        if q[x].nunique() < 2 or q[y].nunique() < 2:
            self.excluded["joint"] = "至少一列为常量，不能估计关联。"
            return
        a, b = q[x], q[y]
        r, rho = _r(a, b), _r(a.rank(), b.rank())
        if r is None or rho is None:
            self.excluded["joint"] = "数值精度不足，请核对重复与量纲。"
            return
        bands = _bands(a, b)
        overlaps = len(a) - len(q.drop_duplicates([x, y]))
        self.find(
            "association",
            list(q),
            len(q),
            "同一批完整行的线性与秩相关，分位分箱仅作探索。",
            pearson=r,
            spearman=rho,
            repeated_positions=overlaps,
            x_bands=bands,
            bin_sensitivity=self.sensitivity(a, b) if not g else [],
        )
        evidence = ["association"]
        panels = ["定位联合分布、重叠和异常样本"]
        if overlaps or len(q) > 1000:
            self.risks.append(
                f"联合坐标有 {overlaps} 个重位观测，核对点数，尝试频数编码或带计数标尺的六边分箱。"
            )
        if len(bands) >= 3:
            medians = [row["median"] for row in bands]
            peak = max(medians) - max(medians[0], medians[-1])
            dip = min(medians[0], medians[-1]) - min(medians)
            if max(peak, dip) > 0.15 * (b.max() - b.min()):
                self.risks.append("中间分箱的中位数超出两端，线性汇总可能遮蔽转折，检查箱界敏感性。")
                self.custom.append("同一横轴下叠加分箱中位数和四分位范围，比较转折在不同箱数下能否保留。")
        if not g:
            self._check_strata(q, x, y)
        if g and q[g].nunique() != self.df[g].nunique():
            self.excluded["joint"] = "至少一组无有效双变量观测，先披露组别缺测。"
            return
        if g and q[g].nunique() > 4:
            self.excluded["joint"] = "超过四组，改用固定轴限分面与分层估计。"
            return
        if g and q[g].nunique() > 1:
            grouped = q.groupby(g, sort=False, observed=True)
            strata = [
                dict(
                    group=str(name), n=len(v), pearson=_r(v[x], v[y]), x_min=v[x].min(), x_max=v[x].max()
                )
                for name, v in grouped
            ]
            within = _r(a - grouped[x].transform("mean"), b - grouped[y].transform("mean"))
            common = max(z["x_min"] for z in strata) <= min(z["x_max"] for z in strata)
            windows = []
            for (na, da), (nb, db) in combinations(grouped, 2):
                bounds = [(max(da[c].min(), db[c].min()), min(da[c].max(), db[c].max())) for c in (x, y)]
                if all(l < h for l, h in bounds):
                    mask = a.between(*bounds[0]) & b.between(*bounds[1])
                    counts = [int(mask.loc[d.index].sum()) for d in (da, db)]
                    if min(counts) > 0:
                        windows.append(dict(labels=[str(na), str(nb)], bounds=bounds, counts=counts))
            self.find(
                "heterogeneity",
                list(q),
                len(q),
                "组内去均值相关按行汇总。两组矩形交集只用于放大，不能作为误判率。",
                groups=strata,
                within_centered_r=within,
                shared_x_range=common,
                windows=windows,
            )
            evidence.append("heterogeneity")
            if r is not None and within is not None and r * within < 0:
                self.risks.append("组内去均值相关与总体符号反转，分别展示，勿将总体关系外推到个体。")
                self.custom.append("按同一尺度分面，对照各组内方向和总体方向，标记共同支持区。")
            if not common:
                self.risks.append("各组横轴无共同范围，组间差异可能源于取值范围不同。")
            panels.append(
                "放大共同取值区域，辨别不同组观测是否交叠"
                if windows
                else "按组比较经验分布，核对各分位点差异"
            )
        elif len(bands) > 1:
            panels.append("对照横轴分层的中位数和尾部，检查转折或异方差")
        self.eligible(
            "joint",
            len(q),
            f"{len(q)} 个共同观测，r={r:.2f}，ρ={rho:.2f}，检验形态是否吻合。",
            panels,
            "核对变量定义和共同范围，关联不等于因果。",
            evidence,
            3,
        )

    def _check_strata(self, q, x, y):
        """Surface possible reversals without silently selecting a subgroup."""
        options = [
            c
            for c, v in self.columns.items()
            if not v["roles"] and v["type"] == "category" and 2 <= v["unique"] <= 6
        ]
        if len(options) > 12:
            self.questions.append("可作分层的类别列超过 12，请预先指定有机理依据的分层变量。")
            return
        self.profile["strata_screen"] = options
        for c in options:
            rows = self.df.loc[q.index, [x, y, c]].dropna()
            grouped = rows.groupby(c, sort=False, observed=True)
            if len(grouped) < 2 or grouped.size().min() < 5:
                continue
            pooled = _r(rows[x], rows[y])
            within = _r(rows[x] - grouped[x].transform("mean"), rows[y] - grouped[y].transform("mean"))
            if pooled and within and pooled * within < 0:
                self.find(
                    "possible_reversal/" + c,
                    [x, y, c],
                    len(rows),
                    "补充分层筛查，只作探索，比较同一分析集，需验证混杂机制。",
                    pooled_r=pooled,
                    within_centered_r=within,
                )
                self.custom.append(f"按 {c} 分层后相关符号反转，比较逐层表现，不能据此选择最有利分层。")
                self.caution(
                    f"strata/{c}",
                    f"是否有依据按 {c} 分层？在 {len(options)} 个备选类别列中发现方向变化。",
                )

    def sensitivity(self, x, y):
        rows = _bin_sensitivity(x, y)
        if rows and len({v["reversal"] for v in rows}) > 1:
            self.risks.append("组中位数的局部转折随分箱数而变，避免宣称严格单调或固定拐点。")
        if len({np.sign(v["endpoint_difference"]) for v in rows}) > 1:
            self.risks.append("首末组差异方向依赖分箱，请优先展示原始点，核对取值密度和异质性。")
        return rows

    def calibration(self):
        a, p, lo, hi = (self.b.get(k) for k in ("actual", "predicted", "lower", "upper"))
        q = self.need("calibration", "actual predicted", "actual predicted", 3)
        if q is None:
            return
        if len({self.units[c] for c in [a, p] if self.units.get(c)}) > 1:
            self.excluded["calibration"] = "预测与真值单位不一致，不可作差。"
            return
        err = q[a].astype(float) - q[p].astype(float)
        metrics = dict(
            mean_error=err.mean(),
            mae=err.abs().mean(),
            rmse=np.sqrt((err**2).mean()),
            error_by_prediction=_bands(q[p], err),
            bin_sensitivity=self.sensitivity(q[p], err),
            abs_error_rho=_r(q[p].rank(), err.abs().rank()),
            absolute_by_prediction=_bands(q[p], err.abs()),
        )
        if q[a].isin([0, 1]).all() and q[p].between(0, 1).all():
            metrics.update(brier=(err**2).mean())
            self.custom.append("二分类按预测概率分箱，比较实际频率、分箱样本量和基线发生率。")
            self.risks.append("二值真值需检查概率语义、正类定义和基准率，残差图不能代替概率校准。")
        if (
            lo
            and hi
            and len({a, p, lo, hi}) == 4
            and _numeric(self.df[lo])
            and _numeric(self.df[hi])
            and len({self.units[c] for c in [a, p, lo, hi] if self.units.get(c)}) <= 1
        ):
            interval = self.df[[a, p, lo, hi]].dropna()
            if len(interval) and (interval[lo] <= interval[hi]).all():
                inside = interval[a].between(interval[lo], interval[hi])
                metrics.update(
                    inside_bounds=inside.sum(),
                    n_bounds=len(inside),
                    mean_width=(interval[hi] - interval[lo]).mean(),
                )
                self.risks.append("落入界内的计数只有在界限为同尺度样本外预测区间时才可解释为预测覆盖。")
        self.find(
            "errors",
            list(dict.fromkeys([a, p] + ([lo, hi] if "n_bounds" in metrics else []))),
            len(q),
            "残差取实际值减预测值，正号表示低估。",
            **metrics,
        )
        self.eligible(
            "calibration",
            len(q),
            f"共同 n={len(q)}，MAE={metrics['mae']:.3g}，检查误差方向与尺度。",
            ["以零线定位系统性偏差及大误差聚集区"]
            + (["比较预测水平分组后的绝对误差分布"] if len(metrics["error_by_prediction"]) >= 2 else []),
            "确认训练与评估独立、预测步长及抽样单位，再解释泛化表现。",
            ["errors"],
            5,
        )

    def interval(self):
        x, y, lo, hi = (self.b.get(k) for k in ("x", "y", "lower", "upper"))
        q = self.need("interval", "x y lower upper", "y lower upper", 1)
        if q is None:
            return
        if len({self.units[c] for c in [y, lo, hi] if self.units.get(c)}) > 1:
            self.excluded["interval"] = "估计量与上下界单位不一致。"
            return
        if (q[lo] > q[hi]).any() or q[x].duplicated().any():
            self.excluded["interval"] = "下界高于上界或同一横轴值有多个区间，请先核实。"
            return
        widths = q[hi] - q[lo]
        outside = (~q[y].between(q[lo], q[hi])).sum()
        self.find(
            "bounds",
            list(q),
            len(q),
            "区间宽度与估计值是否落在界内。",
            outside=outside,
            min_width=widths.min(),
            median_width=widths.median(),
            max_width=widths.max(),
        )
        if outside:
            self.risks.append(f"{outside} 个点估计不在界内，核实区间含义，不对称区间勿当误差棒。")
        kind = self.b.get("interval_kind")
        if not isinstance(kind, str) or not kind.strip():
            self.questions.append(
                "上下界如何生成？请注明区间类型、水平和样本量，仅给界限时不得称为置信区间。"
            )
            self.excluded["interval"] = "缺少 interval_kind，无法解释界限。"
            return
        if len(q) > 25:
            self.excluded["interval"] = "项目数超过 25，请按机制分组或转为共轴区间带。"
            return
        self.eligible(
            "interval",
            len(q),
            f"{len(q)} 个估计及其界限，中位宽度 {widths.median():.3g}。",
            ["核对点估计相对位置", "比较区间宽度，检查决策对区间的敏感性"],
            "区间交叠本身不构成显著性检验。",
            ["bounds"],
            4,
        )

    def paired(self):
        i, g, y = (self.b.get(r) for r in ("pair", "group", "y"))
        q = self.need("paired", "pair group y", "y")
        if q is None:
            return
        labels = list(self.df[g].dropna().unique())
        levels = {str(k): k for k in labels}
        order = [levels[str(k)] for k in self.b.get("order", labels)]
        if len(order) != 2 or len(labels) != 2 or set(order) != set(labels):
            self.excluded["paired"] = "需要两个观测条件并核对先后顺序。"
            return
        if self.df.dropna(subset=[i, g]).duplicated([i, g]).any():
            self.excluded["paired"] = "同一对象同一条件存在多条记录，禁止自动均值配对。"
            return
        complete = q.pivot(index=i, columns=g, values=y).reindex(columns=order).dropna()
        if not len(complete):
            self.excluded["paired"] = "没有完整配对。"
            return
        self.b["order"] = order
        diff = complete[order[1]] - complete[order[0]]
        missing = self.df[i].nunique() - len(complete)
        self.find(
            "changes",
            list(q),
            len(diff),
            "按对象配对，第二条件减第一条件，n 为完整对象数。",
            order=order,
            incomplete=missing,
            median=diff.median(),
            positive=(diff > 0).sum(),
            ties=(diff == 0).sum(),
            negative=(diff < 0).sum(),
        )
        self.eligible(
            "paired",
            len(diff),
            f"{len(diff)} 个完整配对，另有 {missing} 个对象未配齐。",
            ["核对同一对象的两次测量", "比较成对变化相对零点的方向与分散程度"],
            "确认差值方向及脱落原因。",
            ["changes"],
            5,
        )

    def frontier(self):
        q = self.need("frontier", "x y", "x y")
        if q is None:
            return
        directions = self.b.get("directions")
        if (
            not isinstance(directions, (list, tuple))
            or len(directions) != 2
            or not all(d in ("min", "max") for d in directions)
        ):
            self.excluded["frontier"] = "必须按 x、y 顺序明确各目标 min 或 max。"
            return
        blocked = frontier_blocker(self.df, self.data_profile)
        if blocked:
            self.excluded["frontier"] = blocked
            self.custom.append(blocked)
            return
        stats = _frontier(q.iloc[:, 0], q.iloc[:, 1], directions)
        self.find(
            "nondominated",
            list(q),
            len(q),
            "另一观测两目标均不劣且至少一项严格改善时判为被支配。",
            directions=directions,
            **stats,
        )
        n = stats["efficient_points"]
        if n == 1:
            self.risks.append("只有一个非支配坐标，勿声称存在目标冲突或连续权衡边界。")
        panels = ["保留支配关系及全部观测"]
        repeated = (q.iloc[:, 0].value_counts() > 1).sum()
        if 0 < repeated <= 12:
            panels.append("比较相同目标水平下的极差，核对各水平样本量")
        elif n > 1:
            panels.append("比较相邻非支配方案的各目标增量绝对值")
        self.eligible(
            "frontier",
            len(q),
            f"{stats['distinct_points']} 个不同坐标，{n} 个非支配点。",
            panels,
            "核对可行性。未采样点不可当可行解，不推断全局最优。",
            ["nondominated"],
            5,
        )

    def trajectory(self):
        t, y, g = (self.b.get(r) for r in ("time", "y", "group"))
        q = self.need("trajectory", "time y group" if g else "time y", "y", 3)
        if q is None:
            return
        keys = [t, g] if g else [t]
        dated = self.df[list(q)].dropna(subset=keys).copy()
        if not _numeric(dated[t]):
            try:
                if not (
                    pd.api.types.is_datetime64_any_dtype(dated[t])
                    or dated[t].astype(str).str.match(r"^\d{4}-\d\d-\d\d(?:$|[ T])").all()
                ):
                    raise ValueError
                dated[t] = pd.to_datetime(dated[t], errors="raise")
                if not pd.api.types.is_datetime64_any_dtype(dated[t]):
                    raise ValueError
            except (TypeError, ValueError):
                self.excluded["trajectory"] = "时间坐标须为数值或明确的 ISO 日期。"
                return
        q = dated.dropna()
        if g and q[g].nunique() != self.df[g].nunique():
            self.excluded["trajectory"] = "部分组无有效时间序列，核对缺失。"
            return
        if dated.duplicated(keys).any():
            self.excluded["trajectory"] = "组内同一时间有重复观测，先确认是独立重复、子组还是录入重复。"
            return
        groups = q.groupby(g, observed=True, sort=False) if g else [("all", q)]
        if len(groups) > 64:
            self.excluded["trajectory"] = "逐组配对规模过大，请按预定比较范围分批核对时点。"
            return
        series = []
        for name, block in groups:
            block = block.sort_values(t)
            v = block[y].reset_index(drop=True)
            step = block[t].diff().dropna()
            if pd.api.types.is_timedelta64_dtype(step):
                step = step.dt.total_seconds()
            regular = len(step) >= 2 and np.allclose(step, step.iloc[0], rtol=1e-6, atol=0)
            if not regular or len(self.df) != len(q):
                self.risks.append("采样稀疏、间距不等或有缺口，保留真实时间坐标，缺测处断线。")
            series.append(
                dict(
                    label=str(name),
                    n=len(v),
                    first=block[t].iloc[0],
                    last=block[t].iloc[-1],
                    end_change=v.iloc[-1] - v.iloc[0] if len(v) >= 2 else None,
                    regular=regular,
                    lag1_r=(
                        _r(v.iloc[1:], v.shift().iloc[1:])
                        if regular and len(q) == len(self.df) and len(v) >= 5
                        else None
                    ),
                )
            )
        self.find(
            "timing", list(q), len(q), "按真实时间排序，仅对完整等间隔序列描述相邻关联。", series=series
        )
        if len(groups) > 4:
            self.excluded["trajectory"] = "超过四条轨迹，请按同一时间轴分面。"
            return
        self.eligible(
            "trajectory",
            len(q),
            f"{len(series)} 条时间序列，共 {len(q)} 个观测。",
            ["核对演变阶段、峰谷与缺测时段", "检查相邻变化是否集中在局部时段"],
            "趋势和自相关会降低独立信息量，勿把时点数当独立重复数。",
            ["timing"],
            3,
        )

    def seasonality(self):
        x, t, y = (self.b.get(r) for r in ("x", "time", "y"))
        q = self.need("seasonality", "time x y", "time x y", 4)
        if q is None:
            return
        if (q[[t, x]] % 1 != 0).any().any() or self.df.dropna(subset=[x, t]).duplicated([x, t]).any():
            self.excluded["seasonality"] = "周期与期内位置须为整数且每个单元最多一行。"
            return
        cycles, positions = q[t].nunique(), q[x].nunique()
        counts = q.groupby(x)[y].size()
        if cycles < 2 or positions < 2 or counts.min() < 2:
            self.excluded["seasonality"] = "至少两期、两位置，每个位置至少两期实测值。"
            return
        stride = float(q[x].max()) - float(q[x].min()) + 1
        if self.b.get("monthly"):
            if not self.df[x].dropna().isin(range(1, 13)).all():
                self.excluded["seasonality"] = "月份必须为 1 到 12 的整数。"
                return
            stride = 12
        cells = (float(q[t].max()) - float(q[t].min()) + 1) * stride
        if (
            q[t].max() - q[t].min() > 400
            or q[x].max() - q[x].min() > 400
            or cells > max(10000, 10 * len(q))
        ):
            self.excluded["seasonality"] = "周期网格极稀疏，核实缺口与时间单位后定制。"
            return
        anomaly = q[y] - q.groupby(x)[y].transform("mean")
        if anomaly.max() <= 0:
            self.excluded["seasonality"] = "周期内各位置没有跨期变化，不作峰值分析。"
            return
        index = anomaly.abs().idxmax()
        self.find(
            "deviation",
            list(q),
            len(q),
            "相对每个位置全样本平均的距平，仅回顾，不可用来验证预测。",
            cycles=cycles,
            positions=positions,
            missing_cells=int(cells) - len(q),
            min_per_position=counts.min(),
            max_abs_at=[q.at[index, t], q.at[index, x]],
            signed_peak=anomaly[index],
            max_positive=anomaly.max(),
        )
        if cells > len(q):
            self.risks.append("周期网格有缺口，保留缺测遮罩并标注各位置参考样本数。")
        self.eligible(
            "seasonality",
            len(q),
            f"{cycles} 期、{positions} 个位置，比较跨期异常的持续时间。",
            ["用共享零点与对称色限显示正负距平", "核对整段序列", "放大首个最大正距平所在时段"],
            "基准期选择影响距平，谨防把长期漂移解释为周期。",
            ["deviation"],
            4,
        )

    def matrix(self):
        columns = self.b.get("columns")
        if columns is None:
            columns = [c for c, v in self.columns.items() if v["type"] == "numeric" and v["unique"] >= 3]
        if not isinstance(columns, (list, tuple)) or not all(
            isinstance(c, str) and c in self.df for c in columns
        ):
            raise ValueError("columns 须列出原表中用于比较的变量。")
        if (
            not 3 <= len(columns) <= 10
            or len(set(columns)) != len(columns)
            or not all(_numeric(self.df[c]) and self.columns[c]["type"] == "numeric" for c in columns)
        ):
            self.excluded["matrix"] = "需 3 到 10 个不同数值变量，排除时间、组别和识别码。"
            return
        pairs = []
        for i, c in enumerate(columns):
            for d in columns[:i]:
                q = self.df[[c, d]].dropna()
                pairs.append(dict(x=d, y=c, n=len(q), pearson=_r(q[c], q[d])))
        if any(p["pearson"] is None for p in pairs):
            self.excluded["matrix"] = "部分变量成对有效记录不足 3 或为常量，不填零。"
            return
        self.b["columns"] = list(columns)
        self.find("correlations", columns, len(self.df), "各格仅用两列共同有效观测。", pairs=pairs)
        self.eligible(
            "matrix",
            len(self.df),
            f"{len(columns)} 个变量，有效配对 n 最少 {min(p['n'] for p in pairs)}。",
            ["固定色标比较正负方向", "检查各格有效样本量，回看关键变量的二维形态"],
            "多对探索存在择优风险，不据此断言机制。",
            ["correlations"],
            1,
        )

    def finish(self):
        b = self.b
        if b.get("x_scale") == "log":
            # A candidate must honor the requested scale before it can be offered.
            for option in self.views:
                key = option["id"]
                x_col = {"joint": "x", "calibration": "predicted"}.get(key)
                if not x_col:
                    self.excluded[key] = "不支持所选对数横轴。若改变尺度需重新确认。"
                elif (self.df[b[x_col]].dropna() <= 0).any():
                    self.excluded[key] = (
                        "对数轴不能显示零或负数，不得静默删点。保留原尺度或明确分层后定制。"
                    )
            self.views = [v for v in self.views if v["id"] not in self.excluded]
        if b.get("response") or "threshold" in b or b.get("numerator") or b.get("x_end"):
            reason = "内置设计不能完整表达分段函数、响应、临界判据或原始分子核验，需用原创设计。"
            self.excluded.update({v["id"]: reason for v in self.views})
            self.views.clear()
            self.custom.append(reason)
        if b.get("facet") or b.get("weight"):
            reason = "需要按分面或权重语义定制，不得直接合并。"
            self.excluded.update({v["id"]: reason for v in self.views})
            self.risks.append(reason + "现有单列与探索统计按原始行描述。")
            self.views.clear()
            if b.get("facet"):
                self.custom.append("各面板固定轴限、色标和参考线，逐层比较方向、样本数与缺失。")
        if re.search("饼图|三维|双.?轴|pie|3d|dual.?axis|rainbow|jet", self.chart, re.I):
            self.risks.append("检查透视、角度、双轴或非均匀色标造成的虚假差异，比较共轴和分面方案。")
        if re.search("柱|bar", self.chart, re.I):
            self.risks.append("均值柱会丢失异质性，优先保留原始观测；如用长度编码需以零为基线。")
        if re.search("折线|line", self.chart, re.I) and "trajectory" in self.excluded:
            self.risks.append("未确认连续顺序或重复时间结构，勿把类别连成轨迹。")
        requested = self.chart if self.chart in _INTENTS else self.intent
        if requested in self.excluded:
            self.questions.append(
                f"{requested} 暂不满足条件。{self.excluded[requested]}请核对或确认替代方案。"
            )
        for key in sorted(self.designs.intersection(self.excluded) - {requested}):
            self.questions.append(f"{key} 暂不满足条件。{self.excluded[key]}请核对或确认替代方案。")
        planned = {v["id"] for v in self.views} if "auto" in self.designs else self.designs
        if b.get("group") and (planned | {requested}).intersection(POOLED):
            self.caution(
                f"pooled/{b['group']}",
                "当前设计按总体展示，是否另需分组比较？请勿将总体效应解释为分组内效应。",
            )
        if self.chart and self.chart not in {*_INTENTS, "auto"}:
            self.questions.append("请与用户核对原指定图型和推荐方案，未确认前不替换。")
        self.views.sort(
            key=lambda v: (
                v["id"] == self.chart,
                v["id"] == self.intent,
                bool(re.search(_INTENTS[v["id"]], self.goal, re.I)),
                v["priority"],
            ),
            reverse=True,
        )
        for v in self.views:
            del v["priority"]
        if not self.views:
            self.questions.append("请核对研究问题、观测单位与角色列，当前不能直接使用内置设计。")
        self.views += [
            dict(
                id="custom",
                eligible=False,
                n=len(self.df),
                reason="按机制与实际支持范围设计，需作者核验。",
                panels=self.custom or ["围绕反例或失效区间设计对照视图，用同一分母和尺度复核主结论。"],
                caveat="先明确变量、分母和每个面板提供的新增证据。",
                evidence=[],
            ),
            dict(
                id="table",
                eligible=False,
                n=len(self.df),
                reason="仅需查数或只有少量汇总值时，表格更准确。",
                panels=["逐项列出估计量、单位、有效样本数与界限含义。"],
                caveat="若尾部或个体变化会改变判断，应保留图。",
                evidence=[],
            ),
        ]
        unknown = set(self.ack) - set(self.cautions)
        if unknown:
            raise ValueError(f"未发现对应风险，请核对 acknowledge_risks 中的 {sorted(unknown)}。")
        return _native(
            dict(
                resolved=b,
                profile=self.profile,
                findings=self.findings,
                cautions=self.cautions,
                risks=list(dict.fromkeys(self.risks)),
                candidates=self.views,
                excluded=self.excluded,
                questions=self.questions,
                review_required=bool(self.questions),
            )
        )


def propose(data, brief: dict, *, designs=(), data_profile=None) -> dict:
    """Compare designs without rendering or deciding for the user.

    Pass a research question in goal and explicit column names in x, y, group,
    time, pair, actual/predicted, lower/upper, or columns for a matrix.
    A time-by-slot design uses integer cycle (time) and position (x).
    Trade-offs require directions in x, y order. Input weights and facets are
    analyzed but require a bespoke plate. Other brief keys pass through.

    eligible means that a view has the required data. It does not grant
    approval or guarantee legibility at the chosen print width. Review every
    question before using resolved as the renderer brief. acknowledge_risks
    may contain exact interpretation codes from cautions, never a wildcard.
    """
    if not isinstance(brief, dict):
        raise ValueError("brief 需要提供研究问题和变量角色。")
    study = _Study(read_frame(data), brief, designs, data_profile)
    study.groups()
    # Endpoint rows do not constitute a sample of independent observations.
    if not brief.get("x_end"):
        for key in _INTENTS:
            getattr(study, key)()
    return study.finish()

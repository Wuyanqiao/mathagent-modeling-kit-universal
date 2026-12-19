"""Compare designs without rendering alternatives. Audit actual figure inputs separately.

The ranked catalogue is planning evidence, never a measurement or authorization.
Use record_review once per final figure, after checking the rendered paper size.
"""
from __future__ import annotations

import csv
import hashlib
import json
import math
from pathlib import Path
import re
from typing import Any

from . import assets, gallery, visual

# Each intent identifies what a reader should learn and what the view can hide.
# A scored family may have dozens of layouts. Compare families first.
_INTENTS = {
    "prediction": ("预测带|预测区间|forecast interval|coverage|uncertainty", "显示不确定性随预测步长变化", "标出训练终点、区间水平和留出值，核对实际覆盖率"),
    "line": ("时间|趋势|时序|周期性|年内|长期变化|季节|缺测|观测间隔|trend|time series|seasonal|temporal", "定位转折和持续时长", "用真实时间坐标，缺测处断线"),
    "horizon": ("多步|步长|horizon", "对比分步误差衰减", "每步标注可用样本数并对齐测试窗口"),
    "residual": ("残差|异方差|诊断|diagnos|residual", "暴露结构误差和影响点", "报告留出方式、零线及异常观测"),
    "scatter": ("放大|极端值|离群|局部|zoom|outlier|scatter", "核实原始对应和离群位置", "保留全景和局部范围，避免选择性放大"),
    "joint_density": ("联合分布|过绘|密度|joint|overplot|hexbin", "揭示重叠样本的集中区和边际偏态", "标明计数或密度、分箱或带宽，保留尾部"),
    "dot_ci": ("置信区间|效应差|confidence|interval estimate", "比较差异及其区间与零的关系", "标明估计方法、置信水平及配对单位"),
    "forest": ("异质性|森林图|heterogen|forest", "检验效应跨亚组的一致性", "核实效应尺度、无效值和亚组样本量"),
    "paired": ("配对|同一对象|前后|两种口径|不同口径|口径(?:变化|差异|对照|比较)|paired|before.after|within.subject|matched units", "显示个体轨迹与变化方向反转", "核对同一对象，披露脱落"),
    "dumbbell": ("两期|差额|两种口径|口径差|加权与|weighted vs|dumbbell", "看同单位两端值及距离", "对齐比较对象，解释排序依据"),
    "bland_altman": ("一致性|agreement|bland", "检查偏差是否随量级变化", "方法须测同一量，均值和差值单位一致"),
    "spacetime": ("时空|传播|spatiotemporal|propagation", "识别跨位置传播、延迟和突变", "比较物理坐标与采样频次，区别缺失和零"),
    "surface": ("响应面|等高|交互|contour|surface|interaction", "定位二维参数的交互和稳健区间", "标出网格、可行域和采样外区域"),
    "convergence": ("收敛|converg", "区分早停与持续改进", "统一计算预算，局部放大须展示全程"),
    "pareto_front": ("前沿|权衡|pareto|trade.?off", "显示非支配解和机会成本", "标清优化方向并分开可行和不可行解"),
    "parallel": ("平行坐标|多目标|parallel|multiple objectives", "检查多目标冲突和极端方案", "说明归一化与轴顺序，不比较折线面积"),
    "sensitivity": ("敏感性|灵敏度|sensitivity", "比较相同扰动预算下的响应方向", "注明参数范围依据，区分固定条件和联动条件"),
    "pdp": ("异质响应|边际效应|partial dependence|ice.pdp", "显示个体响应及平均边际趋势", "标出数据支撑范围，不外推到稀疏组合"),
    "importance": ("重要性|置换|importance|permutation|shap", "显示贡献方向或置换后的误差差异", "区别关联、预测贡献和因果解释"),
    "network": ("网络|关系链|network|graph", "保留节点、边和社群结构", "标出边权及阈值，布局距离不能充当观测值"),
    "sankey": ("流向|流量|流失|flow|sankey", "追踪分流、损耗和转移", "检查方向、单位及守恒关系"),
    "pairplot": ("多变量|成对关系|multivariate|pairwise", "同时识别变量间非线性、偏态和反转", "控制维数和印刷字号，保留分组编码"),
    "corr": ("相关|correlation", "识别变量簇和相关方向", "固定相关范围，标明成对样本量与缺失处理"),
    "calibration": ("校准|可靠性|calibrat|reliability", "检查预测概率与实际频率的偏差", "使用独立真值，展示分箱数量及空箱"),
    "confusion": ("漏判|误判|混淆|class error|confusion|false negative", "定位各类错误去向和少数类漏判", "同时报告各类分母和归一化方向"),
    "roc": (r"\broc\b|判别|discrimination", "比较阈值改变时的错分代价", "类别不均衡时结合 PR 和实际阈值"),
    "raincloud": ("雨云|raincloud", "比较原始点、中位数和尾部", "检查小样本、边界和密度带宽"),
    "ridgeline": ("山脊|ridgeline", "识别有序组分布形态漂移", "统一带宽与坐标，控制前后遮挡"),
    "beeswarm": ("蜂群|beeswarm", "展示每个观测及重复值", "只沿无数值含义的轴抖动"),
    "column_scatter": ("原始点|raw points", "展示样本数与离散度", "不要用平滑推断稀疏样本分布"),
    "score_table": ("指标矩阵|score matrix", "检查逐项得失和排序反转", "注明指标方向，保留原值并正确处理并列"),
    "layer_map": ("空间分层|layer map", "比较相同地理范围的多个空间场", "统一投影，区别未观测和观测零"),
    "heatmap": ("热图|热力图|heatmap", "定位高低值和局部反转", "单变量顺序色标，正负差值用对称范围，标明缺失"),
    "moran": ("空间自相关|moran", "区分相邻集聚与空间异常", "说明邻接权重、孤立点和置换检验"),
    "ablation": ("消融|ablation", "分离组件贡献及其波动", "固定相同切分和预算，披露重复次数"),
    "taylor": ("泰勒图|taylor diagram", "分解方差差异与相关程度", "固定同一参照和样本，另报系统偏差"),
    "perf_profile": ("性能剖面|performance profile", "比较不同算例容差下的成功比例", "定义比值、超时和不可行处理"),
    "mcmc": ("后验|mcmc", "比较各链轨迹、混合和边际分布", "记录烧入、有效样本和收敛检查"),
    "param_recovery": ("参数恢复|parameter recovery", "揭露不可辨识与估计偏差", "已知真值，披露噪声与重复次数"),
    "placebo": ("安慰剂|placebo", "比较实际与伪处理的效应尺度", "检验可交换性，说明置换机制与次数"),
    "did": ("事件研究|平行趋势|event study", "检查处理前走势和处理后持续性", "明确参考期、样本构成及政策分期"),
    "survival": ("生存曲线|删失|kaplan.meier", "揭示风险随时间变化", "注明风险集、删失规则和观察截止"),
    "quantile": ("分位数回归|quantile regression", "显示不同条件分位数上的效应变化", "报告估计区间，避免把分位数解释成群组"),
    "coef_stability": ("系数稳定|coefficient stability", "揭示不同设定下的符号反转", "保持可比样本、尺度与变量含义"),
    "pca": (r"主成分|\bpca\b", "检查主要方向和组间重叠", "标注解释方差、标准化和缺失策略"),
    "sets": ("集合交集|upset", "分解共同与独有成分", "区分精确交集和含子集计数"),
    "chord": ("和弦图|弦图|chord diagram", "比较跨群体双向交换", "核对边的方向、总量和删边阈值"),
    "bump": ("排[名序]反转|名次变|排名变化|rank (?:change|reversal|trajectory)", "追踪排名交替", "标出并列和缺测，保留原值差距的依据"),
    "multi_panel": ("联合诊断|多面板|分面比较|multi.panel", "对齐相互补充的结果和验证视角", "每个面板必须回答不同问题，统一可比轴和图例"),
}
# These families only become eligible on a matching question. A bare data
# type (e.g. regression) cannot justify a specialized design (e.g. placebo).
_ON_REQUEST = {
    "regression": {"ablation", "mcmc", "quantile", "coef_stability", "did", "placebo",
                   "survival", "param_recovery", "taylor", "multi_panel"},
    "classification": {"ablation", "perf_profile", "multi_panel"},
    "optimization": {"perf_profile", "multi_panel"},
    "sensitivity": {"mcmc", "param_recovery", "coef_stability", "multi_panel"},
    "field": {"multi_panel", "moran"}, "pde": {"multi_panel", "param_recovery"},
    "comparison": {"paired", "dumbbell", "ablation", "bump", "perf_profile", "taylor", "sets", "multi_panel"},
    "network": {"chord"}, "composition": {"sets", "sankey", "chord"}, "spatial": {"moran"},
    "time_series": {"bump", "taylor", "did", "survival", "multi_panel"},
    "association": {"pca", "pairplot", "sets"}, "explanation": {"ablation", "coef_stability"},
}
# Additional constraints on specific layouts that share a broad catalogue group.
_PREFERRED = {
    "line": "basic #3", "prediction": "empirical #13", "surface": "competition #14",
    "convergence": "advanced #36", "joint_density": "competition #24", "scatter": "journal #41",
    "network": "advanced #15", "importance": "competition #9", "spacetime": "advanced #29",
    "heatmap": "journal #106", "spatial_dot": "journal #151",
    "residual": "competition #8", "raincloud": "advanced #35",
}
_LOW_CONTENT = {"bar", "line", "lollipop", "donut", "stacked_bar", "radar", "circular_bar", "dumbbell"}
_NUMERIC_GUIDE = "少量汇总值先用一句话或一张表。只有相对位置、次序、变化、阈值或误差等结构支持判断时才保留图。"


def _incompatible(group, key, p):
    """Reject unsupported inferences, without vetoing an explicit user choice."""
    kind = p.get("kind")
    minimum = p.get("min_group_n", p.get("sample_size", 0))
    if kind == "distribution" and minimum < 10 and group in {"raincloud", "violin", "ridgeline", "joint_density"}:
        return "组内样本量未核实或偏小，先看原始点。"
    if group in {"calibration", "roc"} and p.get("has_probabilities") is not True:
        return "缺少连续评分或预测概率。"
    if (group in {"calibration", "roc", "confusion", "residual", "param_recovery", "taylor"}
            or key in {"competition #4", "empirical #13", "competition #9"}) and p.get("has_truth") is False:
        return "没有独立真值，不能宣称验证精度。"
    if group in {"paired", "bland_altman", "dumbbell"} and p.get("has_pairs") is False:
        return "没有同一对象的配对数据。"
    if group in {"network", "sankey", "route", "chord"} and p.get("has_edges") is False:
        return "缺少边或流向记录。"
    if group in {"pareto_front", "parallel"} and p.get("objectives") == 1:
        return "单目标不支持目标间权衡。"
    if group == "spacetime" and (p.get("has_time") is False or kind == "time_series" and p.get("dimensions", 1) < 2):
        return "没有时间与位置的联合观测。"
    if key in {"advanced #27", "empirical #13"} and p.get("has_intervals") is not True:
        return "尚未核实区间上下界。"
    if (group == "surface" or key == "advanced #34") and p.get("has_grid") is False:
        return "缺少二维网格。"
    if group in {"dot_ci", "forest"} and not (p.get("has_intervals") or p.get("has_replicates")):
        return "缺少区间或可用于估计区间的重复观测。"
    if group == "ternary" and p.get("dimensions", 3) != 3:
        return "三元图需要三个构成分量。"
    if key in {"journal #65", "journal #66", "journal #67", "journal #68"} and p.get("has_replicates") is not True:
        return "未核实重复观测。"
    if group in {"china_map", "world_map", "layer_map"} and kind == "spatial" and p.get("uses_rates") is not True:
        return "总量不宜直接作分区填色。"
    return ""


def compare_designs(query: str, profile: dict | None, *, workspace: Path | None = None, limit=5) -> dict:
    """A read-only shortlist. No extra result images, no expansion of confirmed filters."""
    if not isinstance(query, str) or type(limit) is not int or limit < 1:
        raise ValueError("query 须为文字，limit 须为正整数。")
    p = visual._profile(profile) if profile is not None else {}
    groups = visual._suitability(p, [])["recommended_groups"] if p else []
    pool = assets.search_recipes("", limit=None, code_only=True, workspace=workspace)["items"]
    keywords = {item["recipe"]: item["score"] for item in
                assets.search_recipes(query, limit=None, workspace=workspace)["items"]} if query.strip() else {}
    best, rejected = {}, {}
    for row in pool:
        key, group = row["recipe"], row["group"]
        pattern, gain, risk = _INTENTS.get(group, (None, row["when"], "核对数据要求、单位、抽样及比较口径"))
        intent = bool(pattern and re.search(pattern, query, re.I))
        explicit = query.strip().casefold() in (key.casefold(), row["name"].casefold(), row["en"].casefold())
        if p and group not in groups and not explicit and not (
                intent and group in _ON_REQUEST.get(p["kind"], ())):
            continue
        if not p and not (intent or key in keywords):
            continue
        reason = _incompatible(group, key, p)
        if reason and p:
            rejected.setdefault(group, reason)
            continue
        preferred = _PREFERRED.get(group)
        if group == "scatter" and (p.get("has_outliers") or re.search("局部|zoom|outlier|极端", query, re.I)):
            preferred = "journal #131"
        if group == "importance" and re.search("shap", query, re.I):
            preferred = "advanced #7"
        if group == "heatmap" and re.search("双变量|两变量|bivariate", query, re.I):
            preferred = "advanced #34"
        if group == "prediction" and p.get("kind") == "regression" and not p.get("has_intervals"):
            preferred = "competition #4"
        if group == "prediction" and re.search("分位|扇形|fan|quantile", query, re.I):
            preferred = "advanced #27"
        evidence = len(groups) - groups.index(group) if group in groups else 0
        rank = (explicit, intent, evidence, row["selection"] != "conditional",
                key == preferred, keywords.get(key, 0), row["selection"] == "representative")
        if group not in best or rank > best[group][0]:
            best[group] = (rank, {"recipe": key, "group": group, "name": row["name"], "needs": row["needs"],
                                  "gain": gain, "check": risk, "caution": row["caution"],
                                  "matched_by": "exact" if explicit else "intent" if intent else "profile" if p else "query",
                                  "thumb_path": row["thumb_path"]})
    ordered = sorted(best.values(), key=lambda pair: pair[0], reverse=True)
    return {"candidates": [item for _, item in ordered[:limit]], "considered": len(pool),
            "excluded": [{"group": k, "reason": r} for k, r in rejected.items() if k not in best],
            "non_graphical": _NUMERIC_GUIDE,
            "instruction": "先明确实际要计算的统计量、分母、时间窗与基准。原始轨迹或区间带不能替代逐窗覆盖率。"
                           "逐项比较信息增量、假设、读者可辨性和结论支撑，按已确认数量渲染。"}


def _path(ws: Path, relative: str, *, existing=True) -> Path:
    if not isinstance(relative, str) or not relative.strip() or Path(relative).is_absolute():
        raise ValueError("证据路径须为工作区内的相对路径。")
    file = (ws / relative).resolve()
    if not file.is_relative_to(ws) or existing and (not file.is_file() or not file.stat().st_size):
        raise ValueError(f"证据路径越界、缺失或为空 {relative}")
    return file


def _read(file: Path) -> dict:
    if not file.exists():
        return {}
    record = json.loads(file.read_text(encoding="utf-8-sig"))
    if not isinstance(record, dict):
        raise ValueError(f"{file.name} 应为对象。")
    return record


def _hash(file: Path) -> str:
    with file.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def _table(file: Path, columns: list[str], scope=None):
    """Inspect actual plotted columns. Arbitrary Python code is never executed here."""
    if not isinstance(columns, list) or not columns or not all(isinstance(k, str) and k.strip() for k in columns):
        raise ValueError("columns 需要列出绘图使用的列。")
    if len(set(columns)) != len(columns):
        raise ValueError("绘图字段不可重复。")
    suffix = file.suffix.lower()
    if suffix not in {".csv", ".tsv", ".json"}:
        raise ValueError("请导出本图可复核的 CSV、TSV 或 JSON 绘图数据，列名与 columns 对应。")
    codec = "utf-8-sig"
    if suffix != ".json":
        with file.open("rb") as stream:
            if stream.read(2) in (b"\xff\xfe",b"\xfe\xff"):
                codec = "utf-16"
        if codec == "utf-8-sig":
            try:
                with file.open(encoding=codec) as stream:
                    while stream.read(65536):
                        pass
            except UnicodeDecodeError:
                codec = "gb18030"
    with file.open(encoding=codec, newline="") as handle:
        if suffix == ".json":
            obj = json.load(handle)
            if isinstance(obj, dict):
                if not set(columns).issubset(obj):
                    raise ValueError("JSON 中找不到绘图列。")
                lengths = {len(obj[c]) for c in columns if isinstance(obj.get(c), list)}
                if len(lengths) > 1:
                    raise ValueError("JSON 绘图列长度不一致。")
                rows = ({c: obj[c][j] if isinstance(obj.get(c), list) else obj.get(c) for c in columns}
                        for j in range(next(iter(lengths), 1)))
            elif isinstance(obj, list):
                rows = obj
            else:
                raise ValueError("JSON 需要列对象或逐行记录。")
        else:
            rows = csv.DictReader(handle, delimiter="\t" if suffix == ".tsv" else ",")
            header = rows.fieldnames or []
            if len(set(header)) != len(header):
                raise ValueError("表头重复，列无法唯一定位。")
        if scope:
            from . import studio, lens
            df = studio._subset(lens.read_frame(file), scope)
            rows = df.astype(object).where(df.notna(), None).to_dict(orient="records")
        n = 0
        numeric, variable, seen = set(), set(), {}
        missing = 0
        for row in rows:
            if not isinstance(row, dict) or None in row or any(c not in row for c in columns):
                raise ValueError("绘图列缺失或行格式不一致。")
            n += 1
            for col in columns:
                value = row[col]
                if isinstance(value, (list, dict)):
                    raise ValueError("嵌套结构请先按绘图单位转换为逐行记录。")
                if value is None or str(value).strip().lower() in {"", "na", "nan", "null"}:
                    missing += 1
                    continue
                try:
                    x = float(value)
                except (TypeError, ValueError):
                    x = str(value)
                else:
                    if not math.isfinite(x):
                        raise ValueError(f"第 {n} 行的 {col} 含无穷值。")
                    numeric.add(col)
                if seen.setdefault(col, x) != x:
                    variable.add(col)
    if not n or set(columns) != set(seen):
        raise ValueError("所选列无可用记录。")
    return {"rows": n, "numeric_columns": sorted(numeric), "varying_columns": sorted(variable),
            "missing_cells": missing}


def _chart_groups(name: str) -> set[str]:
    aliases = {"bar chart":"bar","bar plot":"bar","line chart":"line","line plot":"line",
               "pie":"donut","pie chart":"donut","饼图":"donut","柱图":"bar","条形图":"bar",
               "柱形图":"bar", "折线对比图":"line", "横向条形图":"bar"}
    if name.casefold() in aliases:
        return {aliases[name.casefold()]}
    keys = gallery.recipe_ids_for_label(name) or ()
    return {gallery.by_id("recipes")[key]["group"] for key in keys}


# A design ID belongs to the renderer. A recipe label belongs to the catalogue.
# Only a verified render receipt establishes which namespace the author used.
# In particular, the calibration plate shows signed errors, not an estimate of
# event frequency, and distribution always preserves individual observations.
_DESIGN_GROUPS = {
    "joint": "scatter",
    "distribution": "column_scatter",
    "calibration": "residual",
    "frontier": "pareto_front",
    "seasonality": "heatmap",
    "trajectory": "line",
    "paired": "paired",
    "interval": "dot_ci",
    "matrix": "corr",
}


def _review(ws: Path, stem: str, *, data: str, code: str, profile: dict, chart: str,
            purpose: str, columns: list[str], units: str, insight: str, alternative: str,
            readability: str, retain_reason: str = "", derivation: str = "") -> dict:
    from .figure_variants import is_valid_figure_stem, RENDERED_EXTS

    if not is_valid_figure_stem(stem):
        raise ValueError("figure 须为无后缀的本地图名。")
    profile = visual._profile(profile)
    details = {"chart": chart, "purpose": purpose, "units": units, "insight": insight,
               "alternative": alternative, "readability": readability}
    if retain_reason:
        details["retain_reason"] = retain_reason
    if derivation:
        details["derivation"] = derivation
    for key, value in details.items():
        visual._text(value, key)
        if value.strip().casefold() in {"todo", "ok", "pass", "n/a", "tbd", "待定", "无", "已审", "通过"}:
            raise ValueError(f"{key} 需要具体证据或取舍。")
    if len(set(s.strip() for s in details.values())) < len(details):
        raise ValueError("请分别说明证据、表达目的、替代方案和可读性，不能重复填充。")
    src = _path(ws, data)
    script = _path(ws, code)
    if src == script or script.suffix.lower() not in {".py", ".ipynb", ".r", ".m", ".jl", ".tex", ".gnuplot", ".gp", ".js", ".svg", ".html", ".xlsx", ".do", ".cpp"}:
        raise ValueError("需保留单独、可编辑的绘图源文件。")
    if any(f.relative_to(ws).parts[0].casefold() == ".mh" for f in (src, script)):
        raise ValueError("请使用工作区内的可交付数据和绘图脚本。")
    renders = [f for f in (ws / "figures").iterdir() if f.stem == stem and f.suffix.lower() in RENDERED_EXTS]
    if not renders:
        raise ValueError(f"figures/{stem} 缺少已渲染文件。")
    plan = _read(_path(ws, ".mh/figure_plan.json", existing=False))
    assigned = plan.get("figures", {}).get(stem, {})
    for name, value in assigned.get("data_profile", {}).items():
        if profile.get(name) != value:
            raise ValueError(f"登记时的 {name} 与已确认的数据条件不同，请先核实差异并更新逐图计划。")
    allowed = assigned.get("types", ["auto"])
    if len(allowed) > 1:
        selection = _read(_path(ws, ".mh/figure_variants.json", existing=False))
        label = selection.get("selections", {}).get(stem, {}).get("label")
        if label:
            allowed = [label]
    source = assigned.get("data_source", "").partition("::")[0]
    paths = [src, script]
    if source:
        confirmed = (ws / source).resolve()
        if confirmed.is_relative_to(ws) and confirmed != src:
            # Natural-language descriptions remain valid. If the plan names
            # an actual file, bind both it and the export used by this plot.
            if confirmed.is_file() or confirmed.suffix.lower() in {".csv", ".json", ".tsv", ".npz", ".xlsx", ".parquet"}:
                if not derivation:
                    raise ValueError("绘图表与确认的文件不同，需提供 derivation 说明提取或计算方法。")
                paths.append(_path(ws, confirmed.relative_to(ws).as_posix()))
    from .studio import binding
    stamp = binding(ws, stem, src, script, chart, purpose, columns, derivation)
    try:
        summary = _table(src, columns, stamp.get("scope"))
    except csv.Error as exc:
        raise ValueError("无法解析绘图数据表。") from exc
    design = stamp.get("design")
    conditions = profile.copy()
    if stamp.get("author"):
        # A local artist is allowed to introduce a new chart name. Keep the
        # same small-sample, compatibility, exact-label and source checks.
        if design != chart:
            raise ValueError("原创设计须与实际审定的图型一致。")
        groups = _chart_groups(chart)
        summary["argument"] = stamp["author"]
    elif design:
        if design != chart or design not in _DESIGN_GROUPS:
            raise ValueError("实绘设计与登记图型不一致或缺少对应的审查规则。")
        summary["design_group"] = _DESIGN_GROUPS[design]
        groups = {summary["design_group"]}
        if design == "frontier" and profile.get("includes_infeasible"):
            raise ValueError("须先分离不可行点，不能将其纳入非支配解计算。")
        if design == "interval":
            # The bound plate requires both limits and checks their order.
            if profile.get("has_intervals") is False:
                raise ValueError("实绘区间与登记的区间条件不一致。")
            conditions["has_intervals"] = True
        if design in {"trajectory", "seasonality"} and profile.get("has_time") is False:
            raise ValueError("实绘时间顺序与登记的时间条件不一致。")
    else:
        groups = _chart_groups(chart)
    if allowed != ["auto"] and chart not in allowed and (
            design or not any(_chart_groups(a) & groups for a in allowed)):
        raise ValueError(f"{chart} 与已确认图型 {allowed} 不一致，先核对选择。")
    warnings = []
    if check := stamp.get("evidence"):
        if check.get("missing"):
            warnings.append("绘图前未明确的证据条件，须回查 " + "、".join(check["missing"]))
        if check.get("strict") and check["declared"].get("unit") != units:
            raise ValueError("登记单位与证据表的 unit 不同。")
    if design == "calibration" and profile["kind"] == "classification":
        warnings.append("本图显示逐例预测残差，不能替代按预测概率分箱的实际频率校准图。")
    if summary["missing_cells"]:
        warnings.append("标注缺失处理及分母，不得将缺失当作零。")
    if profile.get("sample_size") and profile["sample_size"] != summary["rows"]:
        warnings.append("原样本数与绘图行数不同，核对筛选、聚合及权重。")
    if not summary["numeric_columns"]:
        warnings.append("没有数值列，核查类别计数、关系边或编码过程。")
    # A confirmed design alone cannot justify plotting a handful of summaries.
    few_values = summary["rows"] <= 6 and len(summary["numeric_columns"]) <= 2
    if not summary["varying_columns"] or (few_values and (design or not groups or groups & _LOW_CONTENT)):
        if not retain_reason:
            raise ValueError(f"{stem} 仅少量汇总值或无变化。{_NUMERIC_GUIDE} 保留时请提供 retain_reason。")
        warnings.append("少量值或恒值，请独立复核保留依据和表格替代方案。")
    for group in groups:
        unsupported = _incompatible(group, chart, conditions)
        if unsupported:
            raise ValueError(unsupported)
    if profile.get("has_intervals") and len(summary["numeric_columns"]) < 2:
        raise ValueError("区间至少需要两个数值字段。请提供上下界或中心值和误差。")
    if "pareto_front" in groups and len(summary["numeric_columns"]) < 2:
        raise ValueError("帕累托前沿缺少多个可核对的数值目标。")
    if profile["kind"] == "classification" and "calibration" in groups and len(summary["numeric_columns"]) < 2:
        raise ValueError("校准需要逐例预测和真值，或分箱后的预测与实际频率。")
    comparison = compare_designs(purpose, profile, workspace=ws)
    if groups and not groups.intersection({r["group"] for r in comparison["candidates"]}):
        warnings.append("已选图型未进入数据推荐组，核对数据适用条件和替代方案。")
    if profile.get("kind") in {"time_series", "paired"} and summary["rows"] < 2:
        raise ValueError("请提供逐点或逐对观测，单行汇总无法核验变化。")
    paths.extend(_path(ws, f"figures/{p.name}") for p in sorted(renders))
    return {**({"paper_proof":stamp} if stamp else {}), "inputs": {**details, "data": data, "code": code, "profile": profile, "columns": columns},
            "data_observed": summary, "sha256": {f.relative_to(ws).as_posix(): _hash(f) for f in paths},
            "compared": [{k: v for k, v in item.items() if k != "thumb_path"}
                         for item in comparison["candidates"]], "warnings": warnings}


def record_review(workspace: str | Path, stem: str, **params: Any) -> dict:
    """Record a single reviewed rendering, preserving the other figures."""
    from .progress import _atomic_write_json
    ws = Path(workspace).resolve(strict=True)
    target = _path(ws, ".mh/figure_review.json", existing=False)
    review = _review(ws, stem, **params)
    lock = target.with_suffix(".lock")
    try:
        lock.touch(exist_ok=False)
    except FileExistsError as exc:
        raise ValueError("另一个图表登记正在写入，请稍后重试。异常退出时先核实 .mh/figure_review.lock。") from exc
    try:
        records = _read(target)
        records[stem] = review
        _atomic_write_json(target, records)
    finally:
        lock.unlink(missing_ok=True)
    return review


def check_workspace(workspace: str | Path) -> dict:
    """Check all named or rendered data plots. Do not invalidate legacy workspaces."""
    from . import gates
    ws = Path(workspace).resolve()
    errors, warnings, figures = [], [], []
    result = {"name": "figure_research", "errors": errors, "warnings": warnings, "figures": figures}
    try:
        plan = _read(_path(ws, ".mh/figure_plan.json", existing=False))
        records = _read(_path(ws, ".mh/figure_review.json", existing=False))
        confirmed = _read(_path(ws, ".mh/confirmed_plan.json", existing=False))
        if confirmed.get("figure_review_version") == 1:
            if plan.get("review_version") != 1:
                raise ValueError("新工作区缺少已确认的逐图审查计划，请先恢复。")
            original = confirmed["answers"].get("figures")
            if original and original != plan.get("figures"):
                raise ValueError("逐图计划与开工确认单不符，请核实是否更改了已确认范围。")
        if not plan.get("review_version") and not records:
            return {**result, "status": "skip", "reason": "旧项目未启用逐图分析价值核验。"}
        if plan.get("review_version", 1) != 1:
            raise ValueError("未知的图表审查版本。")
        stems = set(plan.get("figures", {})).union(records)
        module = gates._load_figure_manifest_module()
        if module:
            _, data_figs, diagrams = module.read_manifest(ws)
            stems.update(data_figs)
        else:
            diagrams = []
        for name in gates._list_formal_rendered_stems(ws / "figures"):
            if name in diagrams or name.startswith(("fig_arch", "fig_flow", "fig_roadmap", "fig_framework",
                                                    "fig_pipeline", "tikz_", "fig_schematic", "fig_mechanism")):
                continue
            if not any((ws / "figures" / (name + ext)).is_file() for ext in (".drawio", ".html", ".pptx")):
                stems.add(name)
        if not stems:
            return {**result, "status": "skip", "reason": "未识别到需核查的数据图。"}
        for stem in sorted(stems):
            if stem not in records:
                errors.append(f"{stem} 缺少设计与数据依据，用 mma figure review 登记。")
                continue
            try:
                item = records[stem]
                recomputed = _review(ws, stem, **item["inputs"])
                if item != recomputed:
                    errors.append(f"{stem} 数据、代码、成图或方案已变化，请复核并重新登记。")
                warnings.extend(f"{stem} {msg}" for msg in recomputed["warnings"])
                figures.append({"figure": stem, "observed": recomputed["data_observed"],
                                "compared": [r["recipe"] for r in recomputed["compared"]]})
            except (OSError, KeyError, TypeError, ValueError, AttributeError, csv.Error) as exc:
                errors.append(f"{stem} {exc}")
    except (OSError, KeyError, TypeError, ValueError, AttributeError, csv.Error) as exc:
        errors.append(str(exc))
    return {**result, "status": "fail" if errors else "warn" if warnings else "pass"}

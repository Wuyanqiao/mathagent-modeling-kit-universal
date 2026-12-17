"""Offline HMML-Lite Mathematical Modeling Method Knowledge Base & Precision Router.

Upgraded with 3 retrieval-precision & executable-contract pillars:
  1. Progressive-disclosure L1 Catalog (`get_modeling_catalog`): compact ~1.5k-token full menu
     of all 96 methods across 8 domains + 32 verified Python algorithms so agents browse with
     full visibility instead of guessing keywords blindly.
  2. Hybrid Offline Retrieval (BM25 + CJK 2-gram + Math-Structure Phrase Extraction + Anti-Signature
     Guards) combined with 6-Dimension Structured Facet Filtering (`task_family`, `decision_type`,
     `objective_count`, `uncertainty_mode`, `data_structure`, `sample_size`).
  3. Live Reflected Algorithm API Contracts (`get_algorithm_spec`): auto-attached signatures,
     exact return-key schemas, pitfalls & runnable snippets so agents never guess dict keys.
"""

from __future__ import annotations

import json
import math
import re
import sys
from pathlib import Path
from typing import Any

from . import assets, paths

_MODEL_INDEX_CACHE: dict[str, Any] | None = None
_BM25_CACHE: dict[str, Any] | None = None

# Strictly MATHEMATICAL-STRUCTURE synonym clusters (intentionally excludes neutral industry words
# such as "碳排放", "医疗", "能源", "城市" so domain background never hijacks mathematical routing).
_MATH_SYNONYM_GROUPS: tuple[tuple[str, ...], ...] = (
    ("optimization", "优化", "规划", "调度", "排班", "排程", "线性规划", "整数规划", "非线性规划", "milp", "lp", "sqp"),
    ("multi_objective", "多目标", "双目标", "帕累托", "折中", "权衡", "兼顾", "pareto", "nsga", "epsilon", "tradeoff"),
    ("routing", "路径", "车辆路径", "配送", "物流配送", "冷链", "时间窗", "巡检", "旅行商", "vrp", "vrptw", "tsp", "routing", "delivery"),
    ("location", "选址", "布局", "覆盖", "基站", "应急仓库", "充电桩", "facility", "location", "coverage"),
    ("scheduling", "排产", "车间", "流水线", "甘特图", "完工时间", "makespan", "job shop", "scheduling"),
    ("network_flow", "网络流", "最大流", "最小费用", "管网", "调水", "流量平衡", "network flow"),
    ("stochastic_robust", "随机需求", "情景树", "不确定", "最坏情况", "极端波动", "鲁棒", "保守度", "机会约束", "失负荷概率", "服务水平", "stochastic", "robust", "chance"),
    ("bilevel_game", "双层规划", "主从", "政府与企业", "补贴", "定价博弈", "先动", "bilevel", "stackelberg"),
    ("dynamic_control", "动态规划", "多阶段", "跨期", "库存控制", "模型预测控制", "滚动时域", "充放电", "mpc", "optimal control", "dynamic programming"),
    ("forecasting", "预测", "时序", "时间序列", "负荷", "销量", "客流", "趋势", "外推", "arima", "sarima", "ets", "prophet", "forecast", "timeseries"),
    ("small_sample_fc", "极小样本", "少样本", "年鉴", "贫信息", "灰色预测", "gm11", "grey"),
    ("growth_diffusion", "渗透率", "饱和", "s型增长", "技术扩散", "承载上限", "bass", "logistic", "adoption"),
    ("conformal_interval", "预测区间", "置信扇形带", "覆盖率校准", "分布无关区间", "conformal", "interval"),
    ("volatility", "波动率", "收益率", "异方差", "garch", "volatility"),
    ("state_space", "卡尔曼", "含噪观测", "状态估计", "轨迹滤波", "状态空间", "kalman"),
    ("markov_chain", "马尔可夫", "状态转移", "等级转移", "土地利用转移", "markov", "transition"),
    ("evaluation", "综合评价", "评分", "排序", "排名", "方案优选", "权重", "赋权", "指标体系", "topsis", "ahp", "entropy", "critic", "rsr", "gra", "vikor", "bwm"),
    ("efficiency_dea", "投入产出", "效率", "全要素生产率", "非期望产出", "松弛", "dea", "sbm", "malmquist", "efficiency"),
    ("fuzzy_eval", "模糊综合", "隶属度", "满意度", "定性等级", "fuzzy"),
    ("dim_reduction", "主成分", "因子分析", "降维", "多重共线性", "pca", "factor"),
    ("mechanism_ode", "动力学", "微分方程", "机理", "速率参数", "参数反演", "传染病", "病毒", "舆情传播", "捕食", "生态竞争", "硝化", "温室气体通量", "ode", "seir", "sir", "lotka"),
    ("mechanism_pde", "偏微分", "传热", "热传导", "温度场", "热防护", "扩散方程", "对流扩散", "污染物扩散", "水体污染", "大气扩散", "pde", "heat", "diffusion", "advection"),
    ("spatial_sim", "元胞自动机", "火灾蔓延", "交通流", "空间局部规则", "多智能体", "人群疏散", "系统动力学", "存量流量", "反馈回路", "cellular automata", "abm", "system dynamics"),
    ("queueing", "排队", "等待时间", "服务台", "泊位", "安检", "门诊", "充电站排队", "queue", "erlang"),
    ("physics_mech", "刚体", "运动学", "抛体", "受力平衡", "能量守恒", "机械臂", "弹簧", "振动", "kinematics", "physics"),
    ("causal_did", "因果", "政策评估", "试点", "双重差分", "平行趋势", "安慰剂", "交错", "分批试点", "倾向得分", "自选择", "面板", "固定效应", "did", "twfe", "psm", "causal", "panel"),
    ("causal_rdd_iv", "断点回归", "阈值政策", "分数线", "门槛", "工具变量", "内生性", "双向因果", "rdd", "iv", "2sls", "endogeneity"),
    ("stats_survival_sem", "生存分析", "右删失", "设备寿命", "留存时长", "结构方程", "潜变量", "问卷", "量表", "中介效应", "调节效应", "传导机制", "分位数回归", "贝叶斯层次", "survival", "cox", "sem", "mediation", "quantile"),
    ("ml_supervised", "机器学习", "二分类", "多分类", "违约", "信用评分", "疾病筛查", "随机森林", "梯度提升", "支持向量机", "特征交互", "lightgbm", "xgboost", "svm", "classification"),
    ("ml_explain", "可解释", "特征归因", "特征贡献", "黑箱解释", "边际效应", "shap", "pdp", "permutation", "explainable"),
    ("ml_unsupervised", "聚类", "分群", "画像", "密度聚类", "热点聚集", "异常检测", "离群点", "欺诈检测", "传感器故障", "kmeans", "gmm", "dbscan", "anomaly", "outlier", "clustering"),
    ("graph_network", "图论", "最短路", "最小生成树", "铺设成本", "复杂网络", "中心性", "关键节点", "级联失效", "抗毁性", "社区发现", "模块度", "dijkstra", "mst", "centrality", "pagerank", "louvain", "community"),
    ("spatial_econ", "空间自相关", "空间集聚", "空间溢出", "空间计量", "空间杜宾", "地理加权", "空间异质性", "空间插值", "离散站点插值", "克里金", "反距离加权", "moran", "lisa", "sdm", "slm", "gwr", "kriging", "idw"),
    ("game_theory", "博弈", "纳什均衡", "演化博弈", "三方博弈", "复制动态", "稳定策略", "合作博弈", "利益分配", "成本分摊", "联盟", "拍卖", "激励相容", "nash", "evolutionary", "shapley", "auction", "vcg"),
    ("sensitivity_uq", "灵敏度", "敏感性", "龙卷风", "全局灵敏度", "参数交互", "误差传播", "压力测试", "鲁棒性检验", "不确定性传播", "sobol", "tornado", "bootstrap", "sensitivity"),
)

_SYN_MAP: dict[str, set[str]] = {}
_ALL_LEXICON_PHRASES: list[str] = []
for _grp in _MATH_SYNONYM_GROUPS:
    _norm = {x.lower() for x in _grp}
    for _tok in _norm:
        _SYN_MAP.setdefault(_tok, set()).update(_norm)
        if len(_tok) >= 2:
            _ALL_LEXICON_PHRASES.append(_tok)
_ALL_LEXICON_PHRASES = sorted(set(_ALL_LEXICON_PHRASES), key=len, reverse=True)

_CJK_RUN_RE = re.compile(r"[\u4e00-\u9fff]{2,}")
_EN_WORD_RE = re.compile(r"[a-z][a-z0-9_+-]{1,}", re.I)
_SAMPLE_N_RE = re.compile(
    r"(?:仅|只有|共|样本量|数据量|观测|n\s*=|N\s*=)\s*(?:约)?\s*(\d{1,6})\s*(?:个|条|行|年|月|期|组|家|省|市|份)?",
    re.I,
)
_CJK_STOP_BIGRAMS = {
    "问题", "模型", "方法", "数据", "分析", "结果", "建立", "求解", "研究", "进行", "基于", "给定", "制定",
    "方案", "系统", "影响", "因素", "评估", "计算", "考虑", "需要", "使用", "如何", "实现", "主要", "其中",
}


def _load_index() -> dict[str, Any] | None:
    global _MODEL_INDEX_CACHE, _BM25_CACHE
    if _MODEL_INDEX_CACHE is None and paths.MODEL_METHODS_INDEX_FILE.is_file():
        _MODEL_INDEX_CACHE = json.loads(paths.MODEL_METHODS_INDEX_FILE.read_text(encoding="utf-8"))
        _BM25_CACHE = None
    return _MODEL_INDEX_CACHE


def _invalidate_cache() -> None:
    global _MODEL_INDEX_CACHE, _BM25_CACHE
    _MODEL_INDEX_CACHE = None
    _BM25_CACHE = None


def _extract_terms(text: str) -> list[str]:
    """Extract normalized English words, matched math-structure phrases, and informative CJK bigrams."""
    low = (text or "").strip().lower()
    if not low:
        return []
    terms: list[str] = []
    # 1. Alphanumeric/English words
    for w in _EN_WORD_RE.findall(low):
        terms.append(w)
    # 2. Exact math-structure phrases found in text
    for ph in _ALL_LEXICON_PHRASES:
        if ph in low:
            terms.append(ph)
    # 3. CJK 2-grams (and 3-grams for precision) excluding generic modeling stopwords
    for run in _CJK_RUN_RE.findall(low):
        if len(run) <= 4 and run not in _CJK_STOP_BIGRAMS:
            terms.append(run)
        for i in range(len(run) - 1):
            bg = run[i : i + 2]
            if bg not in _CJK_STOP_BIGRAMS:
                terms.append(bg)
        for i in range(len(run) - 2):
            tg = run[i : i + 3]
            terms.append(tg)
    return terms


def _build_bm25_index(methods: list[dict[str, Any]]) -> dict[str, Any]:
    global _BM25_CACHE
    if _BM25_CACHE is not None and _BM25_CACHE.get("count") == len(methods):
        return _BM25_CACHE

    docs: list[dict[str, float]] = []
    df: dict[str, int] = {}
    doc_lens: list[float] = []

    for m in methods:
        # Weighted term frequency across method metadata fields
        tf: dict[str, float] = {}
        weighted_fields = [
            (3.0, str(m.get("name", ""))),
            (2.4, str(m.get("en", ""))),
            (3.2, " ".join(str(x) for x in m.get("problem_signatures", []))),
            (1.8, str(m.get("subdomain", "")).replace("_", " ") + " " + str(m.get("domain_zh", ""))),
            (1.2, str(m.get("id", "")).replace("_", " ")),
            (1.0, str(m.get("mathematical_form", ""))),
            (0.7, " ".join((m.get("assumptions_and_pitfalls") or {}).get("assumptions", []))),
        ]
        for w, raw in weighted_fields:
            for t in _extract_terms(raw):
                tf[t] = tf.get(t, 0.0) + w
        docs.append(tf)
        doc_lens.append(sum(tf.values()) or 1.0)
        for t in tf:
            df[t] = df.get(t, 0) + 1

    N = max(1, len(methods))
    avgdl = sum(doc_lens) / N
    idf = {t: math.log((N - freq + 0.5) / (freq + 0.5) + 1.0) for t, freq in df.items()}
    _BM25_CACHE = {"count": len(methods), "docs": docs, "doc_lens": doc_lens, "avgdl": avgdl, "idf": idf}
    return _BM25_CACHE


def _import_algorithms_pkg() -> Any:
    alg_parent = str(paths.VENDOR_DIR)
    if alg_parent not in sys.path:
        sys.path.insert(0, alg_parent)
    import algorithms  # type: ignore
    return algorithms


def list_reusable_algorithms(domain: str = "") -> dict[str, Any]:
    """List verified pure-Python reusable modeling algorithm helpers under vendor/algorithms/."""
    alg = _import_algorithms_pkg()
    items = alg.list_algorithms(domain)
    return {
        "ok": True,
        "count": len(items),
        "algorithms_dir": str(paths.VENDOR_ALGORITHMS_DIR),
        "workspace_import_prefix": "from _utils.algorithms import ...",
        "items": items,
    }


def get_algorithm_spec(algo_ref: str) -> dict[str, Any]:
    """Fetch live reflected signature, return-key schema, pitfalls & runnable snippet for a Python algorithm."""
    alg = _import_algorithms_pkg()
    return alg.get_algorithm_spec(algo_ref)


def get_modeling_catalog(domain: str = "") -> dict[str, Any]:
    """Return compact Progressive-Disclosure L1 Catalog of all 96 methods + 32 Python algorithms."""
    idx = _load_index()
    if not idx:
        return {"ok": False, "error": f"Model library missing: {paths.MODEL_METHODS_INDEX_FILE}"}

    dom_f = (domain or "").strip().lower()
    methods = idx.get("methods", [])
    domains_meta = idx.get("domains", {})
    grouped: dict[str, list[dict[str, Any]]] = {}
    lines: list[str] = [
        "# HMML-Lite Modeling Catalog (L1 Progressive Disclosure)",
        "Use `mode='get'` with exact `method_id` or `mode='algorithm_spec'` with `algo_ref` to fetch full equations & API contracts.",
        "",
    ]

    for m in methods:
        d = str(m.get("domain", ""))
        if dom_f and d != dom_f:
            continue
        grouped.setdefault(d, []).append(m)

    compact_domains: dict[str, list[dict[str, Any]]] = {}
    total_shown = 0
    for d, items in grouped.items():
        dm = domains_meta.get(d, {})
        lines.append(f"## {d} ({dm.get('zh', d)}, {len(items)})")
        compact_list: list[dict[str, Any]] = []
        for m in items:
            sigs = [str(s) for s in (m.get("problem_signatures") or [])[:3]]
            has_py = bool(m.get("algorithm_ref"))
            py_tag = " [PY]" if has_py else ""
            tier_tag = "B" if m.get("role_tier") == "baseline" else ("A" if m.get("role_tier") == "advanced" else "P")
            lines.append(f"- `{m['id']}` ({tier_tag}{py_tag}): {m['name']} — {' / '.join(sigs)}")
            compact_list.append({
                "id": m["id"],
                "name": m["name"],
                "role_tier": m.get("role_tier", "primary"),
                "triggers": sigs,
                "algorithm_ref": m.get("algorithm_ref") or "",
                "facets": m.get("facets") or {},
            })
            total_shown += 1
        compact_domains[d] = compact_list
        lines.append("")

    alg_res = list_reusable_algorithms(dom_f)
    alg_ids = [it["id"] for it in alg_res.get("items", [])]
    lines.append(f"## Verified Pure-Python Algorithms ({len(alg_ids)})")
    lines.append(", ".join(f"`{aid}`" for aid in alg_ids))

    md_text = "\n".join(lines).strip() + "\n"
    return {
        "ok": True,
        "schema_version": idx.get("schema_version", "2.0"),
        "domain_filter": dom_f or "all",
        "method_count": total_shown,
        "algorithm_count": len(alg_ids),
        "approx_tokens": max(1, len(md_text) // 3),
        "catalog_markdown": md_text,
        "domains": compact_domains,
        "algorithms": alg_ids,
    }


def _infer_sample_size_from_query(query: str) -> int | None:
    m = _SAMPLE_N_RE.search(query or "")
    if not m:
        return None
    try:
        val = int(m.group(1))
        return val if 2 <= val <= 10_000_000 else None
    except ValueError:
        return None


def _score_method_hybrid(
    query: str,
    method: dict[str, Any],
    doc_idx: int,
    bm25: dict[str, Any],
    *,
    decision_type: str = "",
    objective_count: str = "",
    uncertainty_mode: str = "",
    data_structure: str = "",
    sample_size: int | None = None,
) -> float:
    low_q = (query or "").strip().lower()
    raw_terms = _extract_terms(low_q)

    # Expand synonyms strictly from math-structure clusters (lower weight than direct query terms)
    direct_set = set(raw_terms)
    syn_terms: set[str] = set()
    for t in raw_terms:
        if t in _SYN_MAP:
            syn_terms.update(_SYN_MAP[t])
    syn_terms.difference_update(direct_set)

    tf = bm25["docs"][doc_idx]
    dl = bm25["doc_lens"][doc_idx]
    avgdl = bm25["avgdl"]
    idf = bm25["idf"]
    k1, b = 1.4, 0.55

    score = 0.0
    if raw_terms:
        # BM25 over direct query terms
        for t in direct_set:
            f = tf.get(t, 0.0)
            if f > 0:
                term_idf = idf.get(t, 1.0)
                # Reward multi-char exact math phrases over generic 2-grams
                phrase_boost = 1.45 if t in _SYN_MAP else 1.0
                bm = term_idf * (f * (k1 + 1.0)) / (f + k1 * (1.0 - b + b * dl / avgdl))
                score += bm * phrase_boost

        # Controlled synonym expansion (capped so synonyms never drown direct phrase hits)
        syn_score = 0.0
        for s in syn_terms:
            f = tf.get(s, 0.0)
            if f > 0:
                term_idf = idf.get(s, 1.0)
                syn_score += 0.35 * term_idf * (f * (k1 + 1.0)) / (f + k1 * (1.0 - b + b * dl / avgdl))
        score += min(syn_score, 8.5)

        # Direct exact signature hit bonus (strongest signal when problem uses exact signature phrase)
        for sig in method.get("problem_signatures") or []:
            sl = str(sig).strip().lower()
            if len(sl) >= 2 and sl in low_q:
                score += 4.2

        # Anti-signature negative guard
        for anti in method.get("anti_signatures") or []:
            al = str(anti).strip().lower()
            if len(al) >= 2 and al in low_q:
                score -= 5.0
    else:
        score = 1.0

    # 6-Dimension Structured Facet Scoring & Sample-Size Pruning
    facets = method.get("facets") or {}
    if decision_type:
        dt = decision_type.strip().lower()
        m_dts = [str(x).lower() for x in (facets.get("decision_type") or [])]
        score += 4.5 if dt in m_dts else -4.0

    if objective_count:
        oc = objective_count.strip().lower()
        m_oc = str(facets.get("objective_count") or "any").lower()
        if oc == "multi":
            if m_oc == "multi":
                score += 4.5
            elif m_oc == "single":
                score -= 3.5
        elif oc == "single":
            if m_oc == "single":
                score += 2.0
            elif m_oc == "multi" and method.get("domain") == "optimization":
                score -= 2.5

    if uncertainty_mode:
        um = uncertainty_mode.strip().lower()
        m_ums = [str(x).lower() for x in (facets.get("uncertainty_mode") or [])]
        score += 4.5 if um in m_ums else -3.5

    if data_structure:
        ds = data_structure.strip().lower()
        m_dss = [str(x).lower() for x in (facets.get("data_structure") or [])]
        score += 4.5 if ds in m_dss else -4.0

    # Sample-size compatibility pruning (both explicit sample_size & inferred from DATA_PROFILE / query)
    eff_n = sample_size if (sample_size is not None and sample_size > 0) else _infer_sample_size_from_query(low_q)
    if eff_n is not None and eff_n > 0:
        min_n = int((method.get("data_requirements") or {}).get("min_n") or 0)
        if min_n >= 100 and eff_n < min_n * 0.5:
            # Hard prune severely data-starved deep/large-sample models (e.g. LSTM/MLP/SEM on tiny n)
            return -100.0
        if min_n > 0 and eff_n < min_n:
            ratio = min_n / max(eff_n, 1)
            score -= min(14.0, 4.0 * math.log1p(ratio) + 3.0)
        if method.get("id") == "fc_gm11":
            if 4 <= eff_n <= 15:
                score += 4.5
            elif eff_n >= 40:
                score -= 3.5

    return round(score, 4)


def search_modeling_methods(
    query: str = "",
    *,
    domain: str = "",
    task_family: str = "",
    decision_type: str = "",
    objective_count: str = "",
    uncertainty_mode: str = "",
    data_structure: str = "",
    sample_size: int | None = None,
    role_tier: str = "",
    limit: int = 8,
) -> dict[str, Any]:
    """Search the offline HMML-Lite method library using hybrid BM25 + 6-dim structured facets."""
    idx = _load_index()
    if not idx:
        return {"ok": False, "error": f"Model library missing: {paths.MODEL_METHODS_INDEX_FILE}", "items": []}

    methods = idx.get("methods", [])
    bm25 = _build_bm25_index(methods)
    dom_q = (task_family or domain or "").strip().lower()
    role_q = (role_tier or "").strip().lower()
    has_facets = any([dom_q, decision_type, objective_count, uncertainty_mode, data_structure])

    scored: list[tuple[float, dict[str, Any]]] = []
    for i, m in enumerate(methods):
        if dom_q and str(m.get("domain", "")).lower() != dom_q:
            continue
        if role_q and str(m.get("role_tier", "")).lower() != role_q:
            continue
        sc = _score_method_hybrid(
            query,
            m,
            i,
            bm25,
            decision_type=decision_type,
            objective_count=objective_count,
            uncertainty_mode=uncertainty_mode,
            data_structure=data_structure,
            sample_size=sample_size,
        )
        if sc > 0 or (has_facets and not query.strip()):
            scored.append((sc, m))

    scored.sort(key=lambda x: (-x[0], str(x[1].get("id", ""))))
    out = [{**m, "score": sc} for sc, m in scored[: max(1, min(limit, 40))]]
    return {
        "ok": True,
        "total_library": idx.get("count", 0),
        "total_matched": len(scored),
        "returned": len(out),
        "domains": idx.get("domains", {}),
        "applied_facets": {
            "task_family": dom_q or None,
            "decision_type": decision_type or None,
            "objective_count": objective_count or None,
            "uncertainty_mode": uncertainty_mode or None,
            "data_structure": data_structure or None,
            "sample_size": sample_size,
        },
        "items": out,
    }


def get_modeling_method(method_id: str, *, include_algorithm_spec: bool = True) -> dict[str, Any]:
    """Fetch a complete Method Card by exact id (auto-attaches live reflected `algorithm_spec`)."""
    idx = _load_index()
    if not idx:
        return {"ok": False, "error": f"Model library missing: {paths.MODEL_METHODS_INDEX_FILE}"}
    key = (method_id or "").strip().lower()
    for m in idx.get("methods", []):
        if str(m.get("id", "")).lower() == key:
            out: dict[str, Any] = {"ok": True, "method": m}
            algo_ref = str(m.get("algorithm_ref") or "").strip()
            if include_algorithm_spec and algo_ref:
                spec = get_algorithm_spec(algo_ref)
                if spec.get("ok"):
                    out["algorithm_spec"] = spec
            return out
    return {
        "ok": False,
        "error": f"Unknown method_id '{method_id}'",
        "sample_ids": [m["id"] for m in idx.get("methods", [])[:15]],
    }


def _extract_data_summary(workspace: Path | None, data_profile: dict[str, Any] | None) -> dict[str, Any]:
    prof = dict(data_profile) if isinstance(data_profile, dict) else {}
    if not prof and workspace:
        dp = workspace.resolve() / "DATA_PROFILE.json"
        if dp.is_file():
            try:
                prof = json.loads(dp.read_text(encoding="utf-8"))
            except Exception:
                prof = {}
    max_rows = 0
    max_missing_pct = 0.0
    if isinstance(prof.get("n_rows"), (int, float)):
        max_rows = int(prof["n_rows"])
    for key in ("files", "tables", "sheets"):
        entries = prof.get(key)
        if isinstance(entries, list):
            for it in entries:
                if isinstance(it, dict):
                    r = int(it.get("rows") or it.get("n_rows") or 0)
                    max_rows = max(max_rows, r)
                    mp = float(it.get("missing_rate") or it.get("missing_pct") or 0.0)
                    max_missing_pct = max(max_missing_pct, mp * 100.0 if mp <= 1.0 else mp)
    return {"max_rows": max_rows, "max_missing_pct": round(max_missing_pct, 2), "has_profile": bool(prof)}


def recommend_modeling_methods(
    query: str,
    *,
    domain: str = "",
    task_family: str = "",
    decision_type: str = "",
    objective_count: str = "",
    uncertainty_mode: str = "",
    data_structure: str = "",
    sample_size: int | None = None,
    data_profile: dict[str, Any] | None = None,
    workspace: Path | None = None,
    limit: int = 3,
    include_figure_pack: bool = True,
) -> dict[str, Any]:
    """One-stop mathematical modeling router: Baseline + Primary + Fallback + API Contracts + Pre-Risks."""
    idx = _load_index()
    if not idx:
        return {"ok": False, "error": f"Model library missing: {paths.MODEL_METHODS_INDEX_FILE}"}
    by_id = {m["id"]: m for m in idx.get("methods", [])}

    data_meta = _extract_data_summary(workspace, data_profile)
    eff_sample_size = sample_size if (sample_size is not None and sample_size > 0) else (
        data_meta["max_rows"] if data_meta["max_rows"] > 0 else _infer_sample_size_from_query(query)
    )

    eff_dom = (task_family or domain or "").strip().lower()
    sr = search_modeling_methods(
        query,
        domain=eff_dom,
        decision_type=decision_type,
        objective_count=objective_count,
        uncertainty_mode=uncertainty_mode,
        data_structure=data_structure,
        sample_size=eff_sample_size,
        limit=max(6, limit * 2),
    )
    hits = sr.get("items", [])
    if not hits:
        hits = idx.get("methods", [])[:3]

    from . import config
    preferences = config.project_choices(workspace) or {}
    preferred = preferences.get("model_preference","auto_hmml")
    pinned = preferences.get("method_ids", [])
    if any(k not in by_id for k in pinned):
        return {"ok":False, "error":"已确认方法已不在当前方法目录内。"}
    detected_domain = eff_dom or str(by_id[pinned[0]]["domain"] if pinned else hits[0].get("domain", "optimization"))
    ties = {
        "ml_hybrid": ("ml_", "fc_gbdt", "fc_lstm"), "optimization_first":("opt_",),
        "statistical_causal":("cs_",), "mechanistic":("mech_",), "ensemble":("fc_ensemble","ml_rf","ml_gbdt"),
        "interpretable_first": ("fc_linear", "cs_ols", "ml_logistic", "mech_"),
    }
    # Re-rank a shortlist within its inferred domain, never across unrelated tasks.
    def preference_score(row):
        if row["domain"] != detected_domain:
            return 0
        if preferred in ("classic","efficient") or preferences.get("model_depth")=="compact":
            return int(row.get("role_tier")=="baseline")
        if preferred=="innovation":
            return int(row.get("role_tier")=="advanced")
        return int(row["id"].startswith(ties.get(preferred, ())))
    if preferred!="auto_hmml" or preferences.get("model_depth")=="compact":
        hits = sorted(hits,key=preference_score,reverse=True)
    if pinned:
        hits = [by_id[k] for k in pinned] + [r for r in hits if r["id"] not in pinned]
    from . import design
    selected = design.shortlist(query, eff_dom, pinned)
    if selected:
        special, detected_domain, reference, suggestions = selected
        strategy = design.guidance(detected_domain,special)
        if special == "proof":
            return dict(ok=True, query=query, detected_domain="proof", research_strategy=strategy,
                        primary_candidates=[], baseline_method=None, fallback_method=None,
                        comparison_plan={"preference":preferred,"pinned":[],"baseline":None,"candidates":[],
                                         "requires_ablation_for_innovation":False,"next":strategy["falsification"]},
                        data_context=data_meta, applied_facets=sr.get("applied_facets",{}),
                        matched_algorithms=[], matched_algorithm_specs=[], pre_risk_flags=[],
                        recommended_triplet_recipe=None, recommended_palette=None,workflow_hint=strategy["question"])
        hits = [by_id[mid] for mid in suggestions]
    else:
        strategy = design.guidance(detected_domain)
    slots = max(len(pinned), min(limit,5), 2 if preferences.get("baseline_strategy")=="multi_candidate_arena" else 1)
    primary_cands = hits[:slots]

    # Resolve transparent baseline from top candidate's baseline_pair
    base_id = reference if selected else str(primary_cands[0].get("baseline_pair") or "")
    baseline_method = by_id.get(base_id) or next(
        (m for m in idx.get("methods", []) if m.get("domain") == detected_domain and m.get("role_tier") == "baseline"),
        primary_cands[0],
    )

    # Resolve fallback (robust secondary option distinct from top primary)
    used_ids = {primary_cands[0]["id"], baseline_method["id"]}
    fallback_method = next((m for m in hits if m["id"] not in used_ids), baseline_method)

    # Collect verified algorithm refs, live API contracts & data pre-risk flags
    pre_risk_flags: list[dict[str, str]] = []
    algo_refs: list[str] = []
    algo_specs: list[dict[str, Any]] = []
    for ref in preferences.get("algorithm_ids",[]):
        sp = get_algorithm_spec(ref)
        if not sp.get("ok"):
            return {"ok":False,"error":f"已确认算法不可用 {ref}"}
        algo_specs.append(sp)
        algo_refs.append(ref)
    for cand in [baseline_method, *primary_cands]:
        ref = str(cand.get("algorithm_ref") or "").strip()
        if ref and ref not in algo_refs:
            algo_refs.append(ref)
            sp = get_algorithm_spec(ref)
            if sp.get("ok"):
                algo_specs.append({
                    "id": sp["id"],
                    "import_stmt": sp["import_stmt"],
                    "signature": sp["signature"],
                    "return_type": sp["return_type"],
                    "return_keys": sp["return_keys"],
                    "pitfalls": sp["pitfalls"],
                    "example": sp["example"],
                })
        min_n = int((cand.get("data_requirements") or {}).get("min_n") or 0)
        if eff_sample_size and min_n > 0 and eff_sample_size < min_n:
            pre_risk_flags.append({
                "method_id": cand["id"],
                "severity": "high",
                "reason": (
                    f"Method '{cand['name']}' recommends n >= {min_n}, but effective sample_size={eff_sample_size}. "
                    f"Consider simpler baseline '{baseline_method['name']}' or small-sample method."
                ),
            })
    if data_meta["max_missing_pct"] >= 15.0:
        pre_risk_flags.append({
            "method_id": "data_quality",
            "severity": "medium",
            "reason": f"High missingness ({data_meta['max_missing_pct']}%) detected; declare explicit imputation + sensitivity check.",
        })

    # Also check if query explicitly names a method whose min_n exceeds sample_size (e.g., LSTM on n=18)
    if eff_sample_size and eff_sample_size < 150:
        low_q = (query or "").lower()
        for deep_kw, deep_id in (("lstm", "fc_lstm_tft"), ("gru", "fc_lstm_tft"), ("transformer", "fc_lstm_tft"), ("深度学习", "fc_lstm_tft"), ("mlp", "ml_mlp"), ("神经网络", "ml_mlp")):
            if deep_kw in low_q and not any(rf["method_id"] == deep_id for rf in pre_risk_flags):
                dm = by_id.get(deep_id)
                if dm:
                    pre_risk_flags.append({
                        "method_id": deep_id,
                        "severity": "high",
                        "reason": f"Query mentions '{deep_kw}' ({dm['name']}, min_n={dm['data_requirements']['min_n']}), which is high-overfitting risk on n={eff_sample_size}; pruned in favor of small-sample alternatives.",
                    })
                    break

    fig_task_map = {
        "optimization": "optimize",
        "forecasting": "forecast",
        "evaluation": "evaluate",
        "mechanism": "mechanism",
        "causal_stats": "empirical",
        "ml_explainable": "evaluate",
        "graph_spatial": "mechanism",
        "game_uncertainty": "mechanism",
    }
    fig_pack = assets.plan_figure_pack(query, task_type=fig_task_map.get(detected_domain, ""),
                                       workspace=workspace) if include_figure_pack else {}

    return {
        "ok": True,
        "query": query,
        "detected_domain": detected_domain,
        "applied_facets": sr.get("applied_facets", {}),
        "data_context": {**data_meta, "effective_sample_size": eff_sample_size},
        "baseline_method": baseline_method,
        "primary_candidates": primary_cands,
        "research_strategy": strategy,
        "comparison_plan": {"preference":preferred, "pinned":pinned,
                            "baseline":baseline_method["id"],
                            "candidates":[c["id"] for c in primary_cands if c["id"]!=baseline_method["id"]],
                            "requires_ablation_for_innovation":True,
                            "next":"先用校准样本诊断失效原因，再冻结方案。用独立样本和相同条件比较，分别登记实验后用 mma evidence compare 复核。"},
        "fallback_method": fallback_method,
        "matched_algorithms": [f"_utils.algorithms.{r}" for r in algo_refs],
        "matched_algorithm_specs": algo_specs,
        "pre_risk_flags": pre_risk_flags,
        "recommended_triplet_recipe": primary_cands[0].get("recommended_triplet_recipe", "advanced #42"),
        "recommended_palette": fig_pack.get("recommended_palette"),
        "workflow_hint": (
            "1) Optionally browse full L1 menu via `mode='catalog'`; "
            "2) Record candidate comparison & choice via `record_modeling_decision` (DECISION_LOG.md); "
            "3) Run `probe_modeling_risks` before coding; "
            "4) Solve Baseline first -> diagnose residuals/bottlenecks -> run Improved model & log both via `manage_experiments`."
        ),
    }

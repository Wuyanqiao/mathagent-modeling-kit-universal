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
import inspect
from copy import deepcopy
from functools import lru_cache
import math
import re
import sys
from pathlib import Path
from typing import Any

from . import assets, paths, problem_structure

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
    r"(?:(?:样本量|数据量|样本数|观测数|(?<!\w)n\s*=)\s*[为是=:：]?\s*(?:约)?\s*(\d{1,8})(?![.\d%])"
    r"|(?<![\d.])(\d{1,8})\s*(?:个|条|行|份|期|组)?(?:观测值|样本|数据点|独立单位|观测记录|记录|数据|"
    r"observations?\b|samples?\b|measurements?\b|rows\b)"
    r"|(?:仅有?|只有|共有?|观测)\s*(?:约)?\s*(\d{1,8})(?!\d)\s*(?:个|条|行|年|月|期|组|家|省|市|份))",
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


@lru_cache(maxsize=4096)
def _literal(phrase):
    # Latin abbreviations require word boundaries even inside bilingual queries.
    left = r"(?<![a-z0-9])" if re.match(r"[a-z0-9]",phrase) else ""
    right = r"(?![a-z0-9])" if re.search(r"[a-z0-9]$",phrase) else ""
    return re.compile(left+re.escape(phrase)+right)


def _has_phrase(text, phrase):
    return phrase in text and bool(_literal(phrase).search(text))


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
        if _has_phrase(low, ph):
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


def _contract(algo_ref: str) -> dict[str, Any]:
    """Fetch live reflected signature, return-key schema, pitfalls & runnable snippet for a Python algorithm."""
    alg = _import_algorithms_pkg()
    from . import laboratory
    key = str(algo_ref or "").strip().removeprefix("_utils.algorithms.")
    if key not in laboratory.FUNCTIONS:
        return alg.get_algorithm_spec(algo_ref)
    if any(row["id"]==key for row in alg.list_algorithms()):
        return alg.get_algorithm_spec(key)
    # Only resolve bundled allowlisted functions, never a path from user data.
    fn = laboratory.function(key)
    line = "from _utils.algorithms." + key.replace(".", " import ")
    contract = fn.__name__+str(inspect.signature(fn))
    ops = [op for op,name in laboratory.OPERATORS.items() if name==key]
    sample = laboratory.examples().get(ops[0]) if ops else None
    desc = laboratory.FUNCTIONS[key]
    linked = [r for r in (_load_index() or {}).get("methods",[])
              if key in (r["algorithm_ref"],r["template_ref"])]
    return {"ok":True,"id":key,"signature":contract,"import_stmt":line,
            "function":fn.__name__,"module":key.split(".")[0],"summary":desc,
            "return_type":"dict" if linked else "see function","return_keys":{},
            "pitfalls":[r["knowledge"]["solver"]["scope"] for r in linked] or [desc],
            "example":line+("\nresult = "+fn.__name__+"(**"+repr(sample)+")" if sample is not None
                           and len(repr(sample))<1600 else "\nhelp("+fn.__name__+")"),
            "help":inspect.getdoc(fn),"operators":ops,
            "methods":[{"id":m["id"],"tier":m["solver_tier"],
                        "checks":m["knowledge"]["provenance"]["checks"]} for m in linked]}


def get_algorithm_spec(algo_ref: str, *, method_id: str = "") -> dict[str, Any]:
    """Give the appropriate use of a shared solver. Never run caller-supplied code."""
    spec = _contract(algo_ref)
    if not spec.get("ok"):
        return spec
    methods = [r["id"] for r in (_load_index() or {}).get("methods", [])
               if r["knowledge"]["solver"]["entry"] == spec["id"]]
    if method_id and method_id not in methods:
        return {"ok":False, "error":"方法不对应此求解器", "method_ids":methods}
    if not methods:
        return spec
    from .method_examples import example
    selected = method_id or methods[0]
    return dict(spec, example=example(selected,spec["id"]), example_method=selected,
                method_ids=methods, example_data="synthetic")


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
        "# 数学方法目录",
        "T1 限定模型可求解，T2 需按题校准，T3 需另写主模型。用 mode=get 查范围和核验方法。",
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
            lines.append(f"- `{m['id']}` {m['solver_tier']} {m['name']}")
            compact_list.append({
                "id": m["id"],
                "name": m["name"],
                "role_tier": m.get("role_tier", "primary"),
                "triggers": sigs, "solver_tier":m["solver_tier"],
                "template_ref":m.get("template_ref"),
                "algorithm_ref": m.get("algorithm_ref") or "",
                "facets": m.get("facets") or {},
            })
            total_shown += 1
        compact_domains[d] = compact_list
        lines.append("")

    alg_res = list_reusable_algorithms(dom_f)
    alg_ids = [it["id"] for it in alg_res.get("items", [])]
    lines.append(f"## 通用函数 ({len(alg_ids)})")
    lines.append(", ".join(f"`{aid}`" for aid in alg_ids))

    md_text = "\n".join(lines).strip() + "\n"
    return {
        "ok": True,
        "schema_version": idx.get("schema_version", "2.0"),
        "domain_filter": dom_f or "all",
        "method_count": total_shown, "tier_guide":idx["solver_tiers"],
        "tier_counts":{key:sum(m["solver_tier"]==key for group in grouped.values() for m in group)
                       for key in idx["solver_tiers"]},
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
        val = int(next(g for g in m.groups() if g is not None))
        if 1800 <= val <= 2300 and m[0].endswith("年"):
            return None  # a calendar year
        return val if 1 <= val <= 10_000_000 else None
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
        for t in sorted(direct_set):
            f = tf.get(t, 0.0)
            if f > 0:
                term_idf = idf.get(t, 1.0)
                # Reward multi-char exact math phrases over generic 2-grams
                phrase_boost = 1.45 if t in _SYN_MAP else 1.0
                bm = term_idf * (f * (k1 + 1.0)) / (f + k1 * (1.0 - b + b * dl / avgdl))
                score += bm * phrase_boost

        # Controlled synonym expansion (capped so synonyms never drown direct phrase hits)
        syn_score = 0.0
        for s in sorted(syn_terms):
            f = tf.get(s, 0.0)
            if f > 0:
                term_idf = idf.get(s, 1.0)
                syn_score += 0.35 * term_idf * (f * (k1 + 1.0)) / (f + k1 * (1.0 - b + b * dl / avgdl))
        score += min(syn_score, 8.5)

        # Direct exact signature hit bonus (strongest signal when problem uses exact signature phrase)
        for sig in method.get("problem_signatures") or []:
            sl = str(sig).strip().lower()
            if len(sl) >= 2 and _has_phrase(low_q,sl):
                score += 4.2

        # Anti-signature negative guard
        for anti in method.get("anti_signatures") or []:
            al = str(anti).strip().lower()
            if len(al) >= 2 and _has_phrase(low_q,al):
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


def _brief(m,score=None,structure=None):
    """Allowlist shortlist fields so research and solver details load on demand."""
    k=m.get("knowledge")
    if not k:
        return deepcopy(m)
    out={key:deepcopy(m[key]) for key in (
        "id","name","en","domain","domain_zh","role_tier","solver_tier","algorithm_ref",
        "template_ref","diagnostic_refs","baseline_pair","mathematical_form","data_requirements",
        "recommended_triplet_recipe","chart_group","facets",
    )}
    if score is not None:
        out["score"]=score
    tags=[e["tag"] for e in (structure or {}).get("evidence",[]) if m["id"] in e["methods"]]
    return dict(out,scope=k["solver"]["scope"],conditions=k["applicability"],
                excludes=k["exclusions"],strong_baseline=k["strong_baseline"],
                tags=tags,check=k["diagnostics"],failure=k["failure_conditions"],
                visual=k["visualization"])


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
    conditions: dict[str, bool] | None = None,
) -> dict[str, Any]:
    """Search the offline HMML-Lite method library using hybrid BM25 + 6-dim structured facets."""
    idx = _load_index()
    if not idx:
        return {"ok": False, "error": f"Model library missing: {paths.MODEL_METHODS_INDEX_FILE}", "items": []}

    methods = idx.get("methods", [])
    if sample_size is not None and (type(sample_size) is not int or sample_size<=0):
        return {"ok":False,"error":"样本量须为正整数。","items":[]}
    bm25 = _build_bm25_index(methods)
    dom_q = (task_family or domain or "").strip().lower()
    role_q = (role_tier or "").strip().lower()
    has_facets = any([dom_q, decision_type, objective_count, uncertainty_mode, data_structure])

    positive, skipped = problem_structure.requested_text(query)
    try:
        structure = problem_structure.extract(positive,conditions)
    except ValueError as exc:
        return {"ok":False,"error":str(exc),"items":[]}
    excluded = structure["excluded"]
    if skipped:
        for m in methods:
            aliases={m["id"],m["en"].lower(),m["name"].lower().split(" (")[0],
                     *(a.lower() for a in m["problem_signatures"])}
            if any(x in aliases for x in skipped):
                excluded[m["id"]]="本次明确排除此方法。"
        structure["has_opt_outs"]=True
    # A literal method name may get only a small lexical score. An acronym in
    # parentheses may also include punctuation, e.g. a model order.
    named={m["id"] for m in methods if any(_has_phrase(positive.lower(),a)
           for a in (m["id"],m["en"].lower(),m["name"].lower().split(" (")[0],
                     *(s.lower() for s in m["problem_signatures"] if len(s)>=3)))}
    structure["named"]=sorted(named)
    contradictions={mid for mid in excluded if any(
        _has_phrase(positive.lower(),word.lower()) for word in
        [mid,*re.findall(r"(?<![a-zA-Z])[A-Z]{2,}(?![a-zA-Z])",next(
            m["name"] for m in methods if m["id"]==mid))])}
    structure["explicit_conflicts"]=sorted(contradictions | named.intersection(excluded))
    effective_n = sample_size or _infer_sample_size_from_query(query)
    scored: list[tuple[float, dict[str, Any]]] = []
    for i, m in enumerate(methods):
        if dom_q and str(m.get("domain", "")).lower() != dom_q:
            continue
        if role_q and str(m.get("role_tier", "")).lower() != role_q:
            continue
        mid=m["id"]
        if mid in excluded:
            continue
        minimum=m["data_requirements"]["min_n"]
        if effective_n and minimum>=100 and effective_n < minimum/2:
            excluded[mid]=f"样本数 {effective_n} 对高容量模型风险很高，先核独立样本数和留出条件。"
            continue
        sc = _score_method_hybrid(
            positive,
            m,
            i,
            bm25,
            decision_type=decision_type,
            objective_count=objective_count,
            uncertainty_mode=uncertainty_mode,
            data_structure=data_structure,
            sample_size=sample_size,
        )
        sc += structure["boosts"].get(mid,0)
        if (sc > 0 and (positive or not skipped)) or (has_facets and not query.strip()):
            scored.append((sc, m))

    scored.sort(key=lambda x: (-x[0], str(x[1].get("id", ""))))
    out = [_brief(m, sc, structure) for sc, m in scored[: max(1, min(limit, 40))]]
    return {
        "ok": True,
        "total_library": idx.get("count", 0),
        "total_matched": len(scored),"structure":structure,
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


def get_modeling_method(method_id: str, *, include_algorithm_spec: bool = True,
                        workspace: Path | None = None, excluded_families=()) -> dict[str, Any]:
    """Fetch a complete Method Card by exact id (auto-attaches live reflected `algorithm_spec`)."""
    idx = _load_index()
    if not idx:
        return {"ok": False, "error": f"Model library missing: {paths.MODEL_METHODS_INDEX_FILE}"}
    key = (method_id or "").strip().lower()
    for m in idx.get("methods", []):
        if str(m.get("id", "")).lower() == key:
            solver = m["knowledge"]["solver"]
            out = {"ok": True,"method": deepcopy(m),"solver":deepcopy(solver),
                   "role":idx["solver_tiers"][solver["tier"]],
                   "diagnostic_refs":m["diagnostic_refs"][:]}
            if workspace is not None:
                from .private_kb import method_notes
                try:
                    out["local_checks"]=method_notes(workspace,m,excluded_families)
                except (OSError, TypeError, ValueError, KeyError, RuntimeError):
                    return {"ok":False,"error":"请检查项目路径、资料索引和排除题族。"}
            if include_algorithm_spec and solver["entry"]:
                spec = get_algorithm_spec(solver["entry"],method_id=key)
                if not spec.get("ok"):
                    return {"ok":False,"error":"方法卡指向不可用的计算入口","method_id":key}
                out["algorithm_spec" if solver["tier"]=="T1" else "template_spec"] = spec
            return out
    return {
        "ok": False,
        "error": f"Unknown method_id '{method_id}'",
        "sample_ids": [m["id"] for m in idx.get("methods", [])[:15]],
    }


def _count(value, name="sample_size", *, allow_zero=False):
    if type(value) is not int or value < (0 if allow_zero else 1):
        raise ValueError(f"{name} 须为整数，请核对样本口径。")
    return value


def _extract_data_summary(workspace: Path | None, data_profile: dict[str, Any] | None):
    """Read both the native files → sheets report and compact caller profiles.

    A row count is at most a heuristic in screening, never an estimate of the
    effective number of independent observations in clustered or panel data.
    """
    prof={}
    if workspace:
        dp = workspace.resolve() / "DATA_PROFILE.json"
        if dp.is_file():
            if dp.is_symlink():
                raise ValueError("请使用项目内的实际数据概况文件。")
            prof=json.loads(dp.read_text(encoding="utf-8-sig"))
            if not isinstance(prof,dict):
                raise ValueError("DATA_PROFILE.json 需要为对象。")
    incoming=data_profile or {}
    conditions=prof.get("conditions",{})
    if not isinstance(conditions,dict) or not isinstance(incoming.get("conditions",{}),dict):
        raise ValueError("conditions 须为布尔条件表。")
    for k,v in incoming.get("conditions",{}).items():
        if k in conditions and conditions[k] is not v:
            raise ValueError("工作区条件与本次说明不一致，核对后再推荐。")
        conditions[k]=v
    prof.update(incoming)
    rows, rates, problems = [], [], []

    def pct(value,scale):
        if type(value) not in (int,float) or not 0 <= value <= scale:
            raise ValueError("请用 0–1 表示缺失率，0–100 表示缺失百分比。")
        rates.append(value*(100/scale))

    def visit(table,depth=0):
        if depth>4 or not isinstance(table,dict):
            raise ValueError("请检查数据表与工作表层级。")
        if table.get("error"):
            problems.append("unreadable_table")
        if depth and ("rows" in table or "n_rows" in table):
            rows.append(_count(table.get("rows",table.get("n_rows")),"rows",allow_zero=True))
        if "missing_pct" in table:
            pct(table["missing_pct"],100)
        if "missing_rate" in table:
            pct(table["missing_rate"],1)
        nulls=table.get("null_rate",{})
        if not isinstance(nulls,dict):
            raise ValueError("null_rate 须按列列出缺失率。")
        for rate in nulls.values():
            pct(rate,1)
        for key in ("files","tables","sheets"):
            entries=table.get(key,[])
            if not isinstance(entries,(list,dict)):
                raise ValueError("数据概况须逐份列出文件或工作表。")
            for item in entries.values() if isinstance(entries,dict) else entries:
                visit(item,depth+1)
    visit(prof)
    if "n_rows" in prof:
        n=_count(prof["n_rows"],"n_rows",allow_zero=True)
    elif len(rows)==1:
        n=rows[0]
    else:
        n=None
    independent=_count(prof["n_independent"],"n_independent") if "n_independent" in prof else None
    if n is not None and independent and independent>n:
        raise ValueError("独立单位数超过目标表行数，请先核对观测单位。")
    return dict(max_rows=max([n or 0,*rows]),max_missing_pct=round(max(rates,default=0.),2),
                target_rows=n,independent_units=independent,table_count=len(rows),read_errors=len(problems),
                has_profile=bool(prof),conditions=conditions)


def _research_route(query, domain, preferences):
    """Expose relevant routes without forcing an experiment."""
    from . import inquiry, study_brief
    patterns = (
        ("theory",r"严格证明|数学证明|\bprove\b"),
        ("change",r"变化检测|前后差异|新增识别|change detection|before[- ]after"),
        ("policy",r"政策效|因果|准实验|干预效|policy eval|causal|treatment effect"),
        ("classification",r"分类|分级预警|classif|threshold alert"),
        ("dynamics",r"动态系统|动力学|恢复时间|脉冲扰动|dynamic system|recovery time"),
        ("scenario",r"情景|压力测试|反事实|scenario|stress test|counterfactual"),
        ("prediction",r"预测|预报|predict|forecast"),
        ("optimization",r"优化|调度|分配|optimi[sz]|schedul|allocation"),
        ("description",r"描述统计|汇总数据|descriptive statistics|summari[sz]e"),
    )
    defaults = {"forecasting":"prediction","causal_stats":"policy","ml_explainable":"classification",
                "game_uncertainty":"scenario","graph_spatial":"evaluation","proof":"theory"}
    inferred = [key for key,pattern in patterns if re.search(pattern,query,re.I)]
    if not inferred:
        inferred = [defaults.get(domain,domain if domain in inquiry.ROUTES else "description")]
    confirmed = {q:p["paradigm"] for q,p in preferences.get("subproblem_plans",{}).items() if p.get("paradigm")}
    modes = list(dict.fromkeys([*confirmed.values(), *inferred]))
    return dict(paradigms=modes,confirmed=confirmed,questions=study_brief.QUESTIONS.copy(),
                mechanism_steps=study_brief.MECHANISM.copy() if {"mechanism","dynamics"}.intersection(modes) else {},
                check_groups={k:[sorted(g) for g in inquiry.ROUTES[k]] for k in modes if k in inquiry.ROUTES},
                basis="由确认项与题意推断。按各问实际目标选取。探索、描述、机制和证明不要求虚构增益。",
                counterexample="先构造能区分竞争解释的观测或反例，再检查数据能否识别目标。交代现有证据不能说明什么。")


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
    """Recommend methods, falsification routes, optional comparisons and selection risks."""
    idx = _load_index()
    if not idx:
        return {"ok": False, "error": f"Model library missing: {paths.MODEL_METHODS_INDEX_FILE}"}
    by_id = {m["id"]: m for m in idx.get("methods", [])}

    if data_profile is not None and not isinstance(data_profile,dict):
        return {"ok":False, "error":"data_profile 须为对象，其中 conditions 是布尔条件表。"}
    try:
        data_meta = _extract_data_summary(workspace, data_profile)
        if sample_size is not None:
            _count(sample_size)
            if data_meta["independent_units"] not in (None,sample_size):
                raise ValueError("独立样本量的两份声明不一致。")
    except (ValueError, OSError, RecursionError) as exc:
        return {"ok":False,"error":str(exc) if isinstance(exc,ValueError) else "无法读取数据概况。"}
    declared = sample_size or data_meta["independent_units"]
    inferred = _infer_sample_size_from_query(query)
    eff_sample_size = declared or inferred or data_meta["target_rows"] or None
    data_meta.update(effective_sample_size=declared,screening_count=eff_sample_size,
                     sample_basis="declared" if declared else "query_hint" if inferred else
                     "rows_upper_bound" if data_meta["target_rows"] else "unknown")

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
        conditions=data_meta["conditions"],
    )
    if not sr.get("ok"):
        return sr
    structure=sr["structure"]
    excluded=structure["excluded"]
    hits = sr["items"]
    positive,_ = problem_structure.requested_text(query)
    terms=set(_extract_terms(positive))
    short = re.sub(r"[\s.。！？?!]", "", positive)
    weak = (not eff_dom and not structure["boosts"] and (
        not terms or (hits and hits[0]["score"]<=8.5 and not terms.intersection(_SYN_MAP))
        or len(short)<80 and re.fullmatch(r"(?:麻烦|请|帮我|做个|来个|一个|给个|关于|给出|这个|如何|怎么|数学|题目|建模|问题|模型|框架|情况|看看|解决|分析|一下|完全|未知|有效|方法|推荐|例子|想法|不清楚|不确定|数据|预测吗)*",short)))
    unsupported=[v for v in structure["evidence"] if v["status"]=="candidate" and not v["methods"]]
    if not positive or (weak and not set(structure["named"]).difference(excluded)) or (unsupported and not structure["boosts"]):
        hits=[]

    from . import config
    preferences = config.project_choices(workspace) or {}
    preferred = preferences.get("model_preference","auto_hmml")
    pinned = preferences.get("method_ids", [])
    if any(k not in by_id for k in pinned):
        return {"ok":False, "error":"已确认方法已不在当前方法目录内。"}
    detected_domain = eff_dom or str(by_id[pinned[0]]["domain"] if pinned else hits[0]["domain"] if hits else "unresolved")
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
            return 0  # Complexity does not establish innovation.
        return int(row["id"].startswith(ties.get(preferred, ())))
    if preferred!="auto_hmml" or preferences.get("model_depth")=="compact":
        hits = sorted(hits,key=lambda row: -(row["score"]+2*preference_score(row)))
    if pinned:
        hits = [by_id[k] for k in pinned] + [r for r in hits if r["id"] not in pinned]
    from . import design
    selected = design.shortlist(positive, eff_dom, pinned)
    if not selected and not eff_dom and not pinned and hits and hits[0]["id"] in ("mech_pde_fdm","mech_adr_pde"):
        selected = ("transport", *design._ROUTES["transport"][:3])
    if selected:
        special, detected_domain, reference, suggestions = selected
        strategy = design.guidance(detected_domain,special)
        strategy.update(_research_route(positive, detected_domain, preferences))
        if special == "proof":
            return dict(ok=True, query=query, detected_domain="proof", research_strategy=strategy,
                        primary_candidates=[], baseline_method=None, fallback_method=None,
                        comparison_plan={"preference":preferred,"pinned":[],"baseline":None,"candidates":[],
                                         "requires_ablation_for_innovation":False,"next":strategy["falsification"]},
                        data_context=data_meta, applied_facets=sr.get("applied_facets",{}),
                        matched_algorithms=[], matched_algorithm_specs=[], pre_risk_flags=[],
                        recommended_triplet_recipe=None, recommended_palette=None,workflow_hint=strategy["question"])
        if special=="transport":
            reference="mech_pde_fdm" if "mech_adr_pde" in structure["boosts"] else "mech_ode_fit"
            suggestions=(["mech_adr_pde","mech_pde_fdm","mech_ode_fit"]
                         if "mech_adr_pde" in structure["boosts"] else ["mech_pde_fdm","mech_ode_fit"])
        hits = [_brief(by_id[mid],structure=structure) for mid in suggestions if mid not in excluded]
        if reference in excluded:
            reference=""
    else:
        strategy = design.guidance(detected_domain)
        strategy.update(_research_route(positive, detected_domain, preferences))
    blocked=[mid for mid in pinned if mid in excluded]
    if not pinned and (not hits or not structure["boosts"]):
        blocked.extend(mid for mid in structure.get("explicit_conflicts",[]) if mid not in blocked)
    if not hits or blocked:
        question=("方法与当前条件冲突，先核实 "+ "、".join(blocked) if blocked else
                  "目标与可用数据冲突，请核对 "+ "、".join(v["tag"] for v in unsupported) if unsupported else
                  "先说明研究对象、要比较或求解的量、可观察数据及硬约束，再推荐方法。")
        return dict(ok=True, query=query,detected_domain=detected_domain,requires_clarification=True,
                    research_strategy=dict(strategy,question=question),structure=structure,
                    applied_facets=sr.get("applied_facets",{}),data_context=data_meta,
                    primary_candidates=[],baseline_method=None,fallback_method=None,
                    comparison_plan=dict(preference=preferred,pinned=pinned,baseline=None,candidates=[],next=question),
                    matched_algorithms=[],matched_algorithm_specs=[],matched_templates=[],
                    pre_risk_flags=[dict(method_id=k,severity="high",reason=excluded[k]) for k in blocked],
                    recommended_triplet_recipe=None,recommended_palette=None,workflow_hint=question)
    slots = max(len(pinned), min(limit,5), 2 if preferences.get("baseline_strategy")=="multi_candidate_arena" else 1)
    # Cross-domain candidates must be supported by the query or a declared design.
    # A domain keyword such as "adoption" alone cannot turn a policy design into
    # a growth-curve prediction.
    if not selected:
        level=hits[0].get("score",0)
        first=hits[0]["id"]
        supported=set(pinned) | set(structure["boosts"])
        supported.update(k for k in structure["named"] if by_id[k]["domain"]==detected_domain)
        # A synonym-only hit is capped at 8.5. Do not fill empty places with it.
        hits=[m for m in hits if m["id"]==first or m["id"] in supported or
              (m["domain"]==detected_domain and m.get("score",0)>max(8.5,.35*level))]
    primary_cands = [_brief(m,structure=structure) for m in hits[:slots]]

    # Resolve transparent baseline from top candidate's baseline_pair
    base_id = reference if selected else str(primary_cands[0].get("baseline_pair") or "")
    base = by_id.get(base_id) if base_id not in excluded else None
    baseline_method = (_brief(base,structure=structure) if base else
                       next((m for m in primary_cands if m["role_tier"]=="baseline"),primary_cands[0]))

    # Resolve fallback (robust secondary option distinct from top primary)
    used_ids = {primary_cands[0]["id"], baseline_method["id"]}
    fallback_method = _brief(next((m for m in hits if m["id"] not in used_ids), baseline_method),structure=structure)

    # Collect verified algorithm refs, live API contracts & data pre-risk flags
    pre_risk_flags: list[dict[str, str]] = []
    algo_refs: list[str] = []
    algo_specs: list[dict[str, Any]] = []
    for mid in structure.get("explicit_conflicts",[]):
        pre_risk_flags.append(dict(method_id=mid,severity="high",reason=excluded[mid]))
    for ref in preferences.get("algorithm_ids",[]):
        sp = get_algorithm_spec(ref)
        if not sp.get("ok"):
            return {"ok":False,"error":f"已确认算法不可用 {ref}"}
        algo_specs.append(sp)
        algo_refs.append(ref)
    # One solver may support distinct families. The representative call is
    # bound to the first requested primary method, not its comparator.
    for cand in {m["id"]:m for m in [*primary_cands,baseline_method]}.values():
        ref = str(cand.get("algorithm_ref") or "").strip()
        if ref and ref not in algo_refs:
            algo_refs.append(ref)
            sp = get_algorithm_spec(ref,method_id=cand["id"])
            if sp.get("ok"):
                algo_specs.append({
                    "id": sp["id"],
                    "import_stmt": sp["import_stmt"],
                    "signature": sp["signature"],
                    "return_type": sp["return_type"],
                    "return_keys": sp["return_keys"],
                    "pitfalls": sp["pitfalls"],
                    "example": sp["example"], "example_method":cand["id"],
                    "method_ids":sp.get("method_ids",[]),
                })
        min_n = int((cand.get("data_requirements") or {}).get("min_n") or 0)
        if eff_sample_size and min_n > 0 and eff_sample_size < min_n:
            pre_risk_flags.append({
                "method_id": cand["id"],
                "severity": "high",
                "reason": (
                    f"Method '{cand['name']}' recommends n >= {min_n}, but the screening count is {eff_sample_size}. "
                    f"Consider simpler baseline '{baseline_method['name']}' or small-sample method."
                ),
            })
    if data_meta["has_profile"] and not declared:
        pre_risk_flags.append(dict(method_id="sample_basis",severity="medium",
            reason="请按响应变量、留出和独立单位核对样本量。多表最大行数不作为有效样本量。"))
    if data_meta["read_errors"]:
        pre_risk_flags.append(dict(method_id="data_quality",severity="high",reason="有表未能读取，先查数据概况。"))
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
        "data_context": data_meta,
        "baseline_method": baseline_method,
        "primary_candidates": primary_cands,
        "research_strategy": strategy, "structure":structure,
        "comparison_plan": {"preference":preferred, "pinned":pinned,
                            "baseline":baseline_method["id"],
                            "strong_comparator":primary_cands[0]["strong_baseline"],
                            "candidates":[c["id"] for c in primary_cands if c["id"]!=baseline_method["id"]],
                            "requires_ablation_for_innovation":preferred=="innovation",
                            "next":"声称单一组件增益时登记并核验消融。没有同口径对照时说明理由，按研究目标核验。"},
        "fallback_method": fallback_method,
        "matched_algorithms": [f"_utils.algorithms.{r}" for r in algo_refs],
        "matched_algorithm_specs": algo_specs,
        "matched_templates": [{"id":m["id"],"ref":m["template_ref"],"scope":m["scope"]}
                              for m in primary_cands if m.get("template_ref")],
        "diagnostics_only":{m["id"]:m["diagnostic_refs"] for m in primary_cands if m["solver_tier"]=="T3"},
        "figure_evidence": dict(purpose=primary_cands[0]["visual"],
            group=primary_cands[0]["chart_group"],fixed=False,
            alternatives=by_id[primary_cands[0]["id"]]["figure_options"]),
        "pre_risk_flags": pre_risk_flags,
        "recommended_triplet_recipe": primary_cands[0].get("recommended_triplet_recipe", "advanced #42"),
        "recommended_palette": fig_pack.get("recommended_palette"),
        "workflow_hint": (
            "先核对题面目标、信息边界、反例和数据。按问登记可检验设计并冻结。"
            "只在同口径比较成立时用 manage_experiments，其他问题使用相应的独立验证，保留否定或未决结果。"
        ),
    }

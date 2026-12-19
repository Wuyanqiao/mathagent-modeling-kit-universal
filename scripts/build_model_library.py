#!/usr/bin/env python3
"""Build offline Hierarchical Mathematical Modeling Library (`assets/model_library/methods_index.json`).

Structured 3-tier Domain -> Subdomain -> Method Node catalog for offline modeling method routing.
"""

from __future__ import annotations

import json
from collections import Counter
import ast
import hashlib
from pathlib import Path
from typing import Any

KIT_ROOT = Path(__file__).resolve().parents[1]
OUT_FILE = KIT_ROOT / "assets" / "model_library" / "methods_index.json"

DOMAINS: dict[str, dict[str, str]] = {
    "optimization": {"zh": "运筹与数学规划", "en": "Operations Research & Optimization"},
    "forecasting": {"zh": "预测与时间序列", "en": "Forecasting & Time Series"},
    "evaluation": {"zh": "综合评价与多属性决策", "en": "Evaluation & Multi-Criteria Decision"},
    "mechanism": {"zh": "机理建模与动力学仿真", "en": "Mechanistic & Dynamical Simulation"},
    "causal_stats": {"zh": "统计推断与因果识别", "en": "Statistical Inference & Causal Identification"},
    "ml_explainable": {"zh": "机器学习与可解释分析", "en": "Machine Learning & Explainability"},
    "graph_spatial": {"zh": "图论网络与空间计量", "en": "Graph Theory & Spatial Econometrics"},
    "game_uncertainty": {"zh": "博弈论与不确定性量化", "en": "Game Theory & Uncertainty Quantification"},
}


def _derive_facets(
    mid: str,
    domain: str,
    subdomain: str,
    *,
    min_n: int,
    requires_time: bool,
    requires_panel: bool,
    requires_spatial: bool,
) -> tuple[dict[str, Any], list[str]]:
    """Derive 6-dimension structured routing facets and anti-signature guards for a method card."""
    # 1. decision_type
    if mid in ("opt_vrptw", "opt_tsp_aco", "gs_shortest_path"):
        dec_types = ["routing_sequence", "discrete_integer"]
    elif mid in ("opt_eps_constraint", "opt_nsga2"):
        dec_types = ["continuous", "discrete_integer", "routing_sequence", "allocation"]
    elif mid in ("opt_lp", "opt_nlp_sqp", "opt_portfolio_cvar", "opt_mpc"):
        dec_types = ["continuous", "allocation"]
    elif mid in ("opt_jobshop", "opt_dp"):
        dec_types = ["discrete_integer", "routing_sequence", "allocation"]
    elif mid in ("opt_min_cost_flow", "gs_mst_steiner"):
        dec_types = ["allocation", "continuous", "discrete_integer"]
    elif mid in ("opt_stochastic", "opt_robust", "opt_chance", "opt_colgen", "opt_bilevel"):
        dec_types = ["discrete_integer", "continuous", "allocation"]
    elif domain == "optimization":
        dec_types = ["discrete_integer", "allocation"]
    elif mid in ("game_nash", "game_stackelberg", "game_evolutionary", "game_shapley", "game_auction"):
        dec_types = ["allocation", "continuous", "discrete_integer"]
    else:
        dec_types = ["none_estimation"]

    # 2. objective_count
    if mid in (
        "opt_eps_constraint", "opt_nsga2", "opt_portfolio_cvar", "opt_bilevel",
        "game_nash", "game_stackelberg", "game_evolutionary", "game_shapley", "game_auction",
    ) or (domain == "evaluation" and mid not in ("eval_dea_ccr", "eval_sbm_malmquist", "eval_pca_factor")):
        obj_count = "multi"
    elif mid in ("opt_lp", "opt_tsp_aco", "opt_min_cost_flow", "opt_dp", "opt_colgen"):
        obj_count = "single"
    else:
        obj_count = "any"

    # 3. uncertainty_mode
    if mid in ("opt_robust", "game_oat_tornado", "game_sobol"):
        unc_modes = ["robust_interval", "stochastic"]
    elif mid in (
        "opt_stochastic", "opt_chance", "fc_conformal", "fc_garch", "fc_kalman",
        "fc_markov", "mech_mc_sim", "mech_queue_des", "mech_abm", "cs_bayes_hier", "game_bootstrap_mc",
    ):
        unc_modes = ["stochastic"]
    elif mid in ("opt_bilevel", "game_nash", "game_stackelberg", "game_evolutionary", "game_shapley", "game_auction"):
        unc_modes = ["game_strategic"]
    elif domain in ("forecasting", "causal_stats", "ml_explainable"):
        unc_modes = ["deterministic", "stochastic"]
    else:
        unc_modes = ["deterministic"]

    # 4. data_structure
    data_structs: list[str] = []
    if requires_panel or mid in ("cs_twfe", "cs_did", "cs_staggered_did", "eval_sbm_malmquist", "gs_slm_sem"):
        data_structs.append("panel")
    if requires_time or domain == "forecasting" or mid in (
        "mech_ode_fit", "mech_seir", "mech_lotka_volterra", "mech_sd", "mech_biogeochem", "opt_mpc",
    ):
        data_structs.append("time_series")
    if requires_spatial or mid in ("mech_pde_fdm", "mech_adr_pde", "mech_ca", "ml_dbscan", "opt_facility", "opt_vrptw"):
        data_structs.append("spatial")
    if mid in ("gs_shortest_path", "gs_mst_steiner", "gs_centrality", "gs_community", "opt_min_cost_flow", "opt_tsp_aco", "opt_vrptw"):
        data_structs.append("graph")
    if mid in ("eval_ahp", "eval_bwm"):
        data_structs.extend(["pairwise_matrix", "no_data_mechanistic"])
    if domain in ("optimization", "mechanism") or mid in ("game_nash", "game_stackelberg", "game_evolutionary", "game_shapley", "game_auction", "game_oat_tornado", "game_sobol", "game_bootstrap_mc"):
        data_structs.append("no_data_mechanistic")
    if domain in ("evaluation", "causal_stats", "ml_explainable", "optimization") and mid not in ("eval_ahp", "eval_bwm"):
        data_structs.append("tabular")
    if not data_structs:
        data_structs.append("tabular")
    data_structs = list(dict.fromkeys(data_structs))

    # 5. sample_size_band
    if min_n <= 0:
        size_band = "any"
    elif min_n <= 15:
        size_band = "tiny"
    elif min_n <= 40:
        size_band = "small"
    elif min_n <= 120:
        size_band = "medium"
    else:
        size_band = "large"

    # 6. anti_signatures (negative domain guards against common misroutes)
    anti_map: dict[str, list[str]] = {
        "mech_seir": ["车辆路径", "物流配送", "时间窗", "选址", "排班", "投资组合", "双重差分"],
        "mech_pde_fdm": ["车辆路径", "物流配送", "时间窗", "排班", "政策评估", "问卷", "信用评分"],
        "mech_adr_pde": ["车辆路径", "物流配送", "时间窗", "排班", "信用评分"],
        "mech_lotka_volterra": ["车辆路径", "物流配送", "电力负荷", "信用评分", "双重差分"],
        "mech_biogeochem": ["车辆路径", "物流配送", "时间窗", "排班", "信用评分", "投资组合"],
        "fc_lstm_tft": ["极小样本", "年鉴少样本", "4-15个数据点", "纯机理"],
        "ml_mlp": ["极小样本", "年鉴少样本"],
        "opt_vrptw": ["传染病", "问卷", "双重差分", "基因"],
        "opt_tsp_aco": ["传染病", "问卷", "双重差分", "基因"],
        "cs_did": ["车辆路径", "车间调度", "热传导", "传染病"],
        "cs_sem": ["车辆路径", "车间调度", "热传导", "传染病"],
    }
    anti = list(anti_map.get(mid, []))

    facets = {
        "task_family": domain,
        "decision_type": dec_types,
        "objective_count": obj_count,
        "uncertainty_mode": unc_modes,
        "data_structure": data_structs,
        "sample_size_band": size_band,
    }
    return facets, anti


FIELDS = frozenset("essence applicability exclusions formula derivation estimation solver "
                   "selection_validation strong_baseline diagnostics failure_conditions improvement "
                   "visualization writing provenance".split())
TIERS = {"T1":"原生求解，限卡片声明的模型",
         "T2":"校准模板，需按题填入设计与边界",
         "T3":"只有辅助核查，须另建核心模型"}
HERE = Path(__file__).resolve().parent
PUBLIC = KIT_ROOT / "vendor" / "algorithms"


def _declared(path, name):
    for node in ast.parse(path.read_text(encoding="utf8")).body:
        candidates = (node.targets if isinstance(node, ast.Assign) else
                      [node.target] if isinstance(node, ast.AnnAssign) else [])
        if any(isinstance(t, ast.Name) and t.id == name for t in candidates):
            return ast.literal_eval(node.value)
    raise ValueError(f"Missing {name} in {path.name}")


def _entries():
    """Compile from the same public allowlists used for import and delivery."""
    names = set(_declared(KIT_ROOT / "src/mathagent_kit/laboratory.py", "FUNCTIONS"))
    names.update(r["id"] for r in _declared(PUBLIC / "__init__.py", "ALGORITHM_CATALOG"))
    tables = {}
    entries = {}
    for key in sorted(names):
        module, fn = key.split(".")
        if not module.isidentifier() or not fn.isidentifier() or fn.startswith("_"):
            raise ValueError(f"Invalid callable {key}")
        if module not in tables:
            path = PUBLIC / (module + ".py")
            if path.is_symlink() or path.resolve().parent != PUBLIC.resolve():
                raise ValueError("Use project-owned source")
            source = path.read_text(encoding="utf8")
            tables[module] = {node.name:node for node in ast.parse(source).body
                              if isinstance(node, ast.FunctionDef)}
        if fn not in tables[module]:
            raise ValueError(f"Missing public callable {key}")
        entries[key] = f"vendor/algorithms/{module}.py#{fn}"
    return entries


def _card(domain, row, recipes, entries):
    key, k = row["id"],row["knowledge"]
    if set(k)!=FIELDS or any(not isinstance(v,str) or not v.strip() for n,v in k.items()
                             if n not in ("solver","provenance")):
        raise ValueError(f"Incomplete method {key}")
    solver, basis = k["solver"],k["provenance"]
    tier, ref = solver["tier"],solver["entry"]
    checks = row["diagnostic_refs"]
    if (tier not in TIERS or not solver["scope"] or (tier=="T3") != (ref is None)
            or (not ref and not checks) or (ref and ref not in entries)
            or any(c not in entries or c==ref for c in checks)
            or len(set(checks))!=len(checks)):
        raise ValueError(f"Misclassified or unavailable entry in {key}")
    if ref and (tier=="T2") != ref.split(".")[0].endswith("_templates"):
        raise ValueError(f"Do not promote templates to T1: {key}")
    # This public note is not a privately verified theorem, answer, or license to
    # use a method. Keep software checks and task applicability distinct.
    if (basis["verified"] is not False or basis["kind"]!="independent_method_note"
            or basis["locator"]!=f"scripts/methods/{domain}.json#{key}"
            or (tier!="T3" and not basis["checks"])):
        raise ValueError(f"Missing review scope for {key}")
    for item in basis.get("references",[]):
        page=item["page"]
        if (not item["url"].startswith("https://") or not item["section"]
                or (page is not None and (type(page) is not int or page < 1))
                or (item["url"].endswith(".pdf") and not page)):
            raise ValueError(f"Use a public section or a 1-based PDF page for {key}")
    for test in basis["checks"]:
        path=KIT_ROOT/test
        if not path.is_file() or path.resolve().parent!=(KIT_ROOT/"tests").resolve() or path.suffix!=".py":
            raise ValueError(f"Missing public source check for {key}: {test}")
    if ref:
        solver["locator"] = entries[ref]
    d = row["data_requirements"]
    facets,anti = _derive_facets(key,domain,row["subdomain"], min_n=d["min_n"],
                                requires_time=d["requires_time_index"],requires_panel=d["requires_panel"],
                                requires_spatial=d["requires_spatial"])
    group = recipes[row["chart_group"]]
    return {
        **row, "domain":domain,"domain_zh":DOMAINS[domain]["zh"],
        "facets":facets,"anti_signatures":anti,"mathematical_form":k["formula"],
        "assumptions_and_pitfalls":{"assumptions":[k["applicability"]],
                                    "pitfalls":[k["exclusions"],k["failure_conditions"]]},
        "solver_tier":tier,
        "algorithm_ref":ref if tier=="T1" else None,
        "template_ref":ref if tier=="T2" else None,
        # Compatibility hint only. Never a chart quota or a substitute for a data-specific design.
        "recommended_triplet_recipe":group["variants"][0],
        "figure_options":group["variants"],
    }


def build_methods():
    entries = _entries()
    gallery = json.loads((KIT_ROOT/"assets/recipe_gallery/index.json").read_text(encoding="utf8"))
    groups = {g["id"]:g for g in gallery["groups"]}
    methods = []
    for domain in DOMAINS:
        path = HERE / "methods" / (domain+".json")
        for row in json.loads(path.read_text(encoding="utf8")):
            methods.append(_card(domain,row,groups,entries))
    ids={m["id"] for m in methods}
    if len(ids)!=len(methods):
        raise ValueError("Duplicate method identifier")
    for m in methods:
        if ({m["baseline_pair"]}|set(m["upgrade_paths"]))-ids:
            raise ValueError(f"Missing link in {m['id']}")
    return methods


def compile_catalog():
    methods=build_methods()
    counts=Counter(m["domain"] for m in methods)
    digest=hashlib.sha256(json.dumps(methods,sort_keys=True,ensure_ascii=False).encode()).hexdigest()
    return {
        "schema_version":"2.1", "content_sha256":digest,
        "description":"独立方法说明。工具验证范围见求解分级，任务适用性需要另行论证。",
        "count":len(methods),"solver_tiers":TIERS,
        "domains":{k:{**v,"count":counts[k]} for k,v in DOMAINS.items()},
        "methods":methods,
    }


def main():
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check",action="store_true",help="Verify the committed offline catalog")
    args=parser.parse_args()
    data=compile_catalog()
    rendered=json.dumps(data,ensure_ascii=False,indent=2)+"\n"
    if args.check:
        if not OUT_FILE.exists() or OUT_FILE.read_text(encoding="utf8")!=rendered:
            parser.error("Stale modeling catalog. Run scripts/build_model_library.py")
    else:
        OUT_FILE.parent.mkdir(parents=True,exist_ok=True)
        OUT_FILE.write_text(rendered,encoding="utf8",newline="\n")
    print(f"{data['count']} methods. {dict(Counter(m['solver_tier'] for m in data['methods']))}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

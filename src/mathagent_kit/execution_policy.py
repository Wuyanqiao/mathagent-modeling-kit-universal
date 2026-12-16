"""Pure task planning for confirmed workspaces. No host calls or writes here."""
from __future__ import annotations

import hashlib
import json
import re
from typing import Any


def digest(value: Any) -> str:
    encoded = json.dumps(value, sort_keys=True, allow_nan=False, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def subproblems(raw: dict, scope: str) -> dict[str, list[str]]:
    """Sort the existing SUBPROBLEM_DAG format. Model output names are not file paths."""
    rows = raw.get("subproblems")
    if not isinstance(rows, list) or not rows:
        raise ValueError("SUBPROBLEM_DAG.json 应提供非空 subproblems 列表。")
    nodes = {}
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError("子问题必须包含 id 和 depends_on。")
        key, parents = str(row.get("id") or ""), row.get("depends_on", [])
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,47}", key) or key.casefold() in nodes:
            raise ValueError(f"重复或非法子问题编号 {key!r}。")
        if not isinstance(parents, list):
            raise ValueError("depends_on 必须为列表。")
        nodes[key.casefold()] = [str(n).casefold() for n in parents]
    if scope != "all":
        requested = {n.strip().lower().removeprefix("q") for n in scope.split(",")}
        if {k.removeprefix("q") for k in nodes} != requested:
            raise ValueError("子问题图与确认的 problem_scope 不符。只登记授权求解的子问题。")
    ordered = {}
    while nodes:
        ready = [key for key, parents in nodes.items() if set(parents) <= ordered.keys()]
        if not ready:
            raise ValueError(f"子问题依赖存在循环或引用了未知编号 {nodes}。")
        for key in ready:
            ordered[key] = nodes.pop(key)
    return ordered


def _route(key: str) -> str:
    """Ownership of a setting determines the earliest affected deliverable."""
    if key in ("data_source", "data_copy_policy", "stats_data_fallback", "additional_data") or key.startswith(("data_", "clean", "missing_", "external_data")):
        return "data"
    if key in ("model_preference", "modeling_preference", "risk_and_sanity", "method_ids",
               "algorithm_ids", "baseline_strategy", "innovation", "model_difficulty", "model_depth"):
        return "modeling"
    if key in ("fast_mode", "bigdata"):
        return "solve"
    if key == "validation_plan":
        return "validation"
    if key == "sensitivity_mode":
        return "sensitivity"
    if key.startswith(("figure", "diagram", "reference_")) or key in (
        "variant_targets", "default_variants", "journal_profile", "illustration_style", "flow_per_problem",
        "ai_diagram_opt_in", "vision_qc_mode", "editable_pptx"
    ):
        return "figures"
    if key.startswith(("writing", "paper_", "citation", "section", "template", "literature")) or key in (
        "stats_en_abstract", "claim_trace",
    ):
        return "writing"
    if key == "reviewer_mode":
        return "review"
    if key == "compile_mode":
        return "compile"
    if key in ("qa_gate_mode", "deliverables", "submission_check"):
        return "delivery"
    if key in ("deadline", "budget_minutes", "max_parallel", "compute_budget", "subagent_mode", "run_mode",
               "control_mode", "decision_checkpoints", "impact_audit", "confirmed", "use_defaults", "allow_reinit",
               "history_from", "accepted_fields", "accepted_groups"):
        return "scheduler"
    return "analysis"


def plan(spec: dict, dag: dict[str, list[str]]) -> dict:
    a = spec["intake"]
    if a.get("confirmed") is not True:
        raise ValueError("尚未确认启动计划。")
    options = {k: v for k, v in a.items() if k not in ("allow_reinit", "use_defaults")}
    selected = set(a.get("deliverables", ["paper", "code", "figures"]))
    paper = "paper" in selected
    figures = a.get("figures") or {
        stem: {"variants": a.get("figure_variants", 1), "types": a.get("figure_types", ["auto"])}
        for stem in a.get("variant_targets", [])
    }
    drawing = bool(figures or "figures" in selected or "slides_pptx" in selected or a.get("editable_pptx") or paper)
    docx = spec.get("output_mode") == "docx"
    stats = spec.get("stats_mode") or str(spec.get("preset", "")).startswith("stats")
    analysis = "TOPIC_PLAN.md" if stats else "PROBLEM_ANALYSIS.md"
    strict = a.get("decision_checkpoints") == "every_stage" or a.get("run_mode") == "checkpoint"
    subagent = a.get("subagent_mode", "auto")
    independent = sum(1 for deps in dag.values() if not deps)
    parallel = (subagent == "parallel" or
                (subagent == "auto" and (independent >= 3 or len(figures) >= 8)))
    slots = max(1, int(a.get("max_parallel", 3))) if parallel else 1
    if a.get("compute_budget") == "economy":
        slots = 1
    policy = dict(subagent_mode=subagent, max_parallel=slots, compute_budget=a.get("compute_budget", "balanced"),
                  budget_minutes=a.get("budget_minutes", 0), deadline=a.get("deadline", ""),
                  impact_audit=a.get("impact_audit", "snapshot_and_check"))
    tasks = {}
    routes = {k: _route(k) for k in options}
    if a.get("data_source") == "none":
        routes = {k: ("analysis" if v == "data" else v) for k, v in routes.items()}
    if not paper:
        routes["claim_trace"] = "delivery"
    stage_fields = {"preset": spec.get("preset"), "official_rules": spec.get("official_rules"),
                    "language": spec.get("language"), "output_mode": spec.get("output_mode")}

    def add(key, role, deps, outputs, acceptance, *, stage="", group=None, settings=None):
        approval = bool(stage) and (strict or (
            a.get("decision_checkpoints", "key_decisions") == "key_decisions" and stage in ("analysis", "modeling")
        ))
        if settings is None:
            settings = {k: options[k] for k in options if routes[k] == (group or key)}
        task = dict(id=key, role=role, depends_on=deps, outputs=outputs, acceptance=acceptance,
                    stage=stage, requires_approval=approval, settings=settings)
        task["contract"] = digest([task, policy["impact_audit"] if stage else None,
                                   stage_fields if key == "analysis" else None])
        tasks[key] = task

    add("analysis", "analysis", [], [analysis],
        "审题与赛制核对。提供 SUBPROBLEM_DAG.json 后按依赖分问求解。", stage="analysis")
    modeling_deps = ["analysis"]
    if a.get("data_source") != "none":
        add("data", "data", ["analysis"], ["DATA_AUDIT.md"],
            "记录来源、清洗、缺失值处理和可复查的本地输入。原地引用的外部数据应在报告中记录版本与摘要。")
        modeling_deps.append("data")
    add("modeling", "modeling", modeling_deps, [] if stats else ["MODELING_REPORT.md"],
        "固定模型假设、基准、约束、方法和算法选择。运行建模风险与数学检查。", stage="modeling")
    solver_deps = ["modeling"]
    if a.get("risk_and_sanity") == "strict_with_critic":
        add("critic", "reviewer", ["modeling"], ["CRITIC_REVIEW.md"], "独立核对数学假设、单位和实现方案。")
        solver_deps.append("critic")
    for sub, parents in dag.items():
        add("solve." + sub, "solver", solver_deps + ["solve." + p for p in parents],
            [f"results/{sub}.json"], "每问输出独立 JSON。认领时登记自行写入的求解脚本以及额外参数输入。", settings={})
    add("solve", "solver", ["solve." + sub for sub in dag] or solver_deps, ["RESULTS.md"],
        "汇总基准与改进实验。提供 code 下求解脚本和 results 或 figures 内的数值 JSON/CSV。")
    validation = {
        "comprehensive": ["diagnostics", "cv", "uncertainty", "ablation"],
        "mechanistic_conservation": ["residual", "conservation", "boundary", "units"],
    }.get(a.get("validation_plan"), ["diagnostics", "cv"])
    add("validation", "verifier", ["solve"], ["results/validation.json"],
        "独立验证。非空字段 " + ", ".join(validation) + "，同时提供量化验证结果。")
    tasks["validation"]["required_keys"] = validation
    global_sens = a.get("sensitivity_mode") == "global_sobol_mc"
    add("sensitivity", "verifier", ["solve"], ["results/sensitivity.json"],
        "oat 填写 oat_tornado_analysis 返回值，覆盖所有 L4 假设。" +
        ("sobol 和 mc 分别填写 sobol_saltelli_indices 与 monte_carlo_robustness 返回值。" if global_sens else ""))
    add("code", "controller", ["validation", "sensitivity"], ["EXPERIMENT_LEDGER.jsonl"],
        "核对实验台账、输入、计算一致性及基准比较，运行代码阶段门禁。", stage="code")
    last = "code"
    if drawing:
        for stem, choice in figures.items():
            if not re.fullmatch("[A-Za-z0-9][A-Za-z0-9_-]{0,79}", stem):
                raise ValueError("非法图名。")
            formats = {"pdf_and_png": ["pdf", "png"], "png_only": ["png"],
                       "svg_and_pdf": ["svg", "pdf"]}.get(a.get("figure_format"), [])
            settings = {k: options[k] for k in options if routes[k] == "figures" and k not in
                        ("figures", "variant_targets", "figure_variants", "figure_types")}
            settings["choice"] = choice
            add("draw." + stem, "illustrator", ["code"], [f"figures/{stem}.{ext}" for ext in formats],
                f"按已确认的 {choice['variants']} 种图型出图，提供 figures/{stem} 定稿及约定格式。", settings=settings)
        add("figures", "illustrator", ["draw." + stem for stem in figures] or ["code"], [],
            "核对定稿、图表清单、选图记录与配色。", stage="figures")
        last = "figures"
    manifest_at_compile = paper and a.get("compile_mode") == "compile_and_compliance"
    if paper:
        add("writing", "writer", [last], ["paper/main.md" if docx else "paper/main.tex", "CLAIM_TRACE.md"],
            "核对原始结果、全部正文数字、引用和赛制排版。", stage="writing")
        add("review", "reviewer", ["writing"], ["REVIEW.md"],
            "依据原始题目与结果独立审稿，记录方法、发现、修正及外部审稿受限时的替代方案。")
        products = ["paper/main.docx" if docx else "paper/main.pdf"]
        if manifest_at_compile:
            products.append("DELIVERABLES.json")
        add("compile", "delivery", ["review"], products,
            "使用 build 编译或完成本地编译后提交。强制执行编译、匿名和交付检查。", stage="compile")
        last = "compile"
    extra = a.get("claim_trace") == "strict_plus_deliverables_audit"
    add("delivery", "delivery", [last], ["DELIVERABLES.json"] if extra and not manifest_at_compile else [],
        "检查所有已选交付物、数据摘要、签字、评测和可用性。")
    requirements = {
        key: {"task": routes[key], "value": value, "applicable": routes[key] in tasks or routes[key] == "scheduler"}
        for key, value in options.items()
    }
    return dict(version=2, id=digest([options, stage_fields, dag]), tasks=tasks, policy=policy,
                requirements=requirements)

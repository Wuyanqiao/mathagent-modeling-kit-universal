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
    if key in ("prior_strategy","literature_mode","research_protocol", "model_preference", "modeling_preference", "risk_and_sanity", "method_ids",
               "algorithm_ids", "subproblem_plans", "solver_stack", "simulation_mode", "simulation_contract", "baseline_strategy", "innovation", "model_difficulty", "model_depth"):
        return "modeling"
    if key in ("fast_mode", "bigdata"):
        return "solve"
    if key == "validation_plan":
        return "validation"
    if key == "sensitivity_mode":
        return "sensitivity"
    if key.startswith(("figure", "diagram", "reference_")) or key in (
        "variant_targets", "default_variants", "journal_profile", "visual_profile", "illustration_style", "flow_per_problem",
        "ai_diagram_opt_in", "vision_qc_mode", "editable_pptx"
    ):
        return "figures"
    if key.startswith(("writing", "paper_", "citation", "section", "template", "literature")) or key in (
        "stats_en_abstract", "claim_trace", "ai_disclosure",
    ):
        return "writing"
    if key == "reviewer_mode":
        return "review"
    if key == "compile_mode":
        return "compile"
    if key in ("plot_bridge","code_delivery","qa_gate_mode", "deliverables", "submission_check", "submission_files", "submission_channel"):
        return "delivery"
    if key in ("deadline", "budget_minutes", "max_parallel", "compute_budget", "subagent_mode", "run_mode",
               "control_mode", "execution_rhythm", "decision_checkpoints", "impact_audit", "confirmed", "use_defaults", "allow_reinit",
               "history_from", "accepted_fields", "accepted_groups"):
        return "scheduler"
    return "analysis"


def plan(spec: dict, dag: dict[str, list[str]]) -> dict:
    from .startup import proof_only
    a = spec["intake"]
    if a.get("confirmed") is not True:
        raise ValueError("尚未确认启动计划。")
    options = {k: v for k, v in a.items() if k not in ("allow_reinit", "use_defaults")}
    theory = proof_only(a)
    selected = set(a.get("deliverables", ["paper"] if theory else ["paper", "code", "figures"]))
    paper = "paper" in selected
    figures = a.get("figures") or {
        stem: {"variants": a.get("figure_variants", 1), "types": a.get("figure_types", ["auto"])}
        for stem in a.get("variant_targets", [])
    }
    drawing = bool(figures or "figures" in selected or "slides_pptx" in selected or a.get("editable_pptx"))
    docx = spec.get("output_mode") == "docx"
    stats = spec.get("stats_mode") or str(spec.get("preset", "")).startswith("stats")
    analysis = "TOPIC_PLAN.md" if stats else "PROBLEM_ANALYSIS.md"
    strict = a.get("decision_checkpoints") == "every_stage" or a.get("run_mode") == "checkpoint"
    subagent = a.get("subagent_mode", "auto")
    # Validation and sensitivity can overlap even for one question. A slot is a
    # ceiling, not a request to launch an agent or to bypass task dependencies.
    parallel = subagent in ("auto", "parallel")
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

    def add(key, role, deps, outputs, acceptance, *, stage="", group=None, settings=None, confirm=False):
        approval = confirm or bool(stage) and (strict or (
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
    from . import source_audit
    adaptive = source_audit.active(a)
    modeling_deps = ["analysis"]
    if a.get("data_source") != "none":
        data_files = ["DATA_AUDIT.md"]
        if adaptive:
            data_files.append(source_audit.PATH)
        add("data", "data", ["analysis"], data_files,
            "记录来源、清洗、缺失值处理和可复查的本地输入。原地引用的外部数据应在报告中记录版本与摘要。")
        modeling_deps.append("data")
    from . import design
    model_files = [] if stats else ["MODELING_REPORT.md"]
    model_checks = ("列明命题、前提、定义域、推导路线及各问免除实验基准的依据。" if theory else
                    "固定模型假设、基准、约束、方法和算法选择。运行建模风险与数学检查。")
    if a.get("prior_strategy") in ("scout","matrix"):
        model_checks += " 先运行 evidence scout 或核对本地检索，再说明先例、失效条件和可证伪预期。无先例时保留空缺。"
    if design.required(a):
        model_files.append(design.PATH)
        model_checks += (" 求解前用 MODEL_DESIGN.json 登记逐问可反驳假设与验收标准，运行 mma evidence design。"
                         "证书题预登记 formal_statement。选 model_discovery 或 baseline_arena 时，"
                         "compare.depends_on 关联同问最终 verify 证据，逐例复核参照和候选。")
    if adaptive:
        model_checks += " 开始任何实验前写逐问方案，调用 evidence design 并显式 register。先说明反证、强参照、结构扰动、识别边界与交付，改变设计须留存理由并重跑。"
    add("modeling", "modeling", modeling_deps, model_files, model_checks, stage="modeling")
    solver_deps = ["modeling"]
    if a.get("risk_and_sanity") == "strict_with_critic":
        add("critic", "reviewer", ["modeling"], ["CRITIC_REVIEW.md"], "独立核对数学假设、单位和实现方案。")
        solver_deps.append("critic")
    overrides = a.get("subproblem_plans", {})
    if dag and set(overrides) - {("q"+key if key.isdigit() else key) for key in dag}:
        raise ValueError("已确认的分问方案在 SUBPROBLEM_DAG.json 中缺少对应问题。")
    if a.get("execution_rhythm") == "subproblem_co_research":
        from . import co_research
        ends = co_research.build(add,dag,solver_deps,a,paper=paper,theory=theory)
    else:
        for sub, parents in dag.items():
            add("solve." + sub, "solver", solver_deps + ["solve." + p for p in parents],
                [f"results/{sub}.json"], "每问独立 JSON，填写非空命题 statement 和推导 proof。" if theory else
                "每问输出独立 JSON。认领时登记自行写入的求解脚本以及额外参数输入。",
                settings={"plan": overrides.get("q"+sub if sub.isdigit() else sub, {}), "solver": a.get("solver_stack", "auto")})
        ends = ["solve." + sub for sub in dag]
    add("solve", "solver", ends or solver_deps, ["RESULTS.md"],
        "在 RESULTS.md 逐问列出命题、前提与推导，用 evidence artifact 登记 kind=report、path=RESULTS.md。" if theory else
        "汇总基准与改进实验。提供 code 下求解脚本和 results 或 figures 内的数值 JSON/CSV。")
    validation = {
        "comprehensive": ["diagnostics", "cv", "uncertainty", "ablation"],
        "mechanistic_conservation": ["residual", "conservation", "boundary", "units"],
    }.get(a.get("validation_plan"), ["diagnostics", "cv"])
    subjects = list(dag) or (a.get("problem_scope", "all").split(",") if a.get("problem_scope", "all") != "all" else list(overrides))
    validators = {}
    if overrides:
        for key in subjects:
            sub = "q"+key if key.isdigit() else key
            kind = overrides.get(sub, {}).get("validation") or a.get("validation_plan", "cv_and_diagnostics")
            validators[sub] = "cv_and_diagnostics" if kind == "adaptive" and not adaptive else kind
    criteria = (("分问核验，按 subproblems 记录证明或诊断。对独立回算题型登记 evidence verify。" + str(validators))
                if validators else "独立验证。非空字段 " + ", ".join(validation) + "，同时提供量化验证结果。")
    if a.get("simulation_mode") == "local_surrogate":
        criteria += " 用 evidence simulator record 登记本地原始结果，materialize 后 verify。摘要、图注与结论注明离线代理适用范围。"
    if a.get("simulation_mode") in ("official", "archived", "official_live"):
        criteria += (" 正式或归档测试须用 evidence verify 登记 source=official 的全部成功与失败场景，"
                     "inputs 绑定独立原始日志。正式验证及无法解析的归档日志须由用户复核原始回执，平台不可用时显式报告缺口。")
    if adaptive and (a.get("validation_plan") == "adaptive" or a.get("research_protocol") == "adaptive"):
        requested = "" if a.get("validation_plan") == "adaptive" else (
            "同一题号下按明确的分问要求或全局默认值填写 " + ", ".join(validation) + "，无需在顶层重复。")
        validation = []
        criteria = "按冻结的逐问方案在 subproblems.qN.research 中关联原始证据，保留反例和受限结论。" + requested + str(validators)
    if theory:
        validation = []
        criteria = ("独立复核每一问的证明，results/validation.json 中 subproblems.qN 填写 proof 推导核查与 "
                    "boundary_cases 边界或反例检查。用 evidence artifact 登记 kind=report，"
                    "path=results/validation.json，depends_on 指向 RESULTS.md 的报告证据。")
    if "proof" in validators.values():
        criteria += " 人工论证须逐问写明 proof 的关键推导复核与 boundary_cases 的边界或反例检查。"
    if "proof_certificate" in validators.values():
        criteria += " 证书题用 verify 登记 proof_certificate。validation.json 对应题号填 certificate 证据 ID、formal_statement、bridge、proof 和 boundary_cases，核对命题与题意。"
    if "baseline_arena" in validators.values():
        criteria += " 时序类先用 verify 锁定 stage=select，再用 depends_on 关联同问完整回测与 selection_id。"
    if "model_discovery" in validators.values():
        criteria += " 用 propose 冻结拟合及校准数据，再用 verify 的 model_discovery 关联独立测试集。"
    add("validation", "verifier", ["solve"], ["results/validation.json"], criteria,
        settings={**{k: options[k] for k in options if routes[k] == "validation"}, "validators": validators})
    tasks["validation"]["required_keys"] = validation
    last = "validation"
    if not theory:
        global_sens = a.get("sensitivity_mode") == "global_sobol_mc" or any(
            v.get("sensitivity") == "global_sobol_mc" for v in overrides.values())
        add("sensitivity", "verifier", ["solve"], ["results/sensitivity.json"],
            "oat 填写 oat_tornado_analysis 返回值，覆盖所有 L4 假设。" +
            ("sobol 和 mc 分别填写 sobol_saltelli_indices 与 monte_carlo_robustness 返回值。" if global_sens else ""))
        add("code", "controller", ["validation", "sensitivity"],
            [] if adaptive and a.get("baseline_strategy") == "adaptive" else ["EXPERIMENT_LEDGER.jsonl"],
            "核对实验台账、输入、计算一致性及基准比较，运行代码阶段门禁。", stage="code")
        last = "code"
    if drawing:
        for stem, choice in figures.items():
            if a.get("execution_rhythm")=="subproblem_co_research" and dag:
                # The per-question solver already owns these files. The global figure gate still runs.
                continue
            if not re.fullmatch("[A-Za-z0-9][A-Za-z0-9_-]{0,79}", stem):
                raise ValueError("非法图名。")
            formats = {"pdf_and_png": ["pdf", "png"], "png_only": ["png"],
                       "svg_and_pdf": ["svg", "pdf"]}.get(a.get("figure_format"), [])
            settings = {k: options[k] for k in options if routes[k] == "figures" and k not in
                        ("figures", "variant_targets", "figure_variants", "figure_types")}
            settings["choice"] = choice
            add("draw." + stem, "illustrator", [last], [f"figures/{stem}.{ext}" for ext in formats],
                f"按已确认的 {choice['variants']} 种图型出图，提供 figures/{stem} 定稿及约定格式。", settings=settings)
        add("figures", "illustrator", ["draw." + stem for stem in figures if "draw." + stem in tasks] or [last], [],
            "核对定稿、图表清单、选图记录与配色。", stage="figures")
        last = "figures"
    requested = ["submission/" + name for name in a.get("submission_files", [])]
    manifest_at_compile = paper and a.get("compile_mode") == "compile_and_compliance"
    if paper:
        add("writing", "writer", [last], ["paper/main.md" if docx else "paper/main.tex", "CLAIM_TRACE.md"],
            "核对原始结果、全部正文数字、引用和赛制排版。用 evidence ai_usage 逐项登记实际辅助，从当届条款生成草稿，待队员复核。", stage="writing")
        add("review", "reviewer", ["writing"], ["REVIEW.md"],
            "依据原始题目与结果独立审稿，记录方法、发现、修正及外部审稿受限时的替代方案。")
        products = ["paper/main.docx" if docx else "paper/main.pdf"]
        if manifest_at_compile:
            products.append("DELIVERABLES.json")
            # The compliance gate reads every file in the manifest. A later task
            # cannot reserve those outputs or the compiler can never claim them.
            products.extend(requested)
            requested = []
        add("compile", "delivery", ["review"], products,
            "使用 build 编译或完成本地编译后提交。强制执行编译、匿名和交付检查。", stage="compile")
        last = "compile"
        from .review_packet import required as independent
        if independent(a):
            add("independent_review","reviewer",["compile"],["INDEPENDENT_REVIEW.md"],
                "盲读当前匿名 PDF。用 evidence blind_review isolate 固定评委与页图，冻结全部回执。逐项处理摘要与成稿的分歧。")
            last="independent_review"
    extra = a.get("claim_trace") == "strict_plus_deliverables_audit"
    criteria = "检查所有已选交付物、数据摘要、签字、评测和可用性。正式论文核对 ai_usage status，队员确认后再交付。"
    if "submission_data" in selected:
        criteria += " 指定文件必须保存在 submission/，未指定文件名时也可放在 output/。"
    if "tables" in selected:
        criteria += " 交付表格请放在 tables/ 或 output/。"
    if "support_zip" in selected or a.get("submission_check") == "official_plus_support_zip":
        criteria += " 在根目录或 output/、support/、submission/ 提交支撑 ZIP，核对运行依赖、日志及大小上限。"
    add("delivery", "delivery", [last], requested + (["DELIVERABLES.json"] if extra and not manifest_at_compile else []),
        criteria)
    requirements = {
        key: {"task": routes[key], "value": value, "applicable": routes[key] in tasks or routes[key] == "scheduler"}
        for key, value in options.items()
    }
    return dict(version=2, id=digest([options, stage_fields, dag]), tasks=tasks, policy=policy,
                requirements=requirements)

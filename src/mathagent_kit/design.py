"""Problem-specific experimental design and falsifiable model selection."""
from __future__ import annotations

import math
import re

from . import experiments, inquiry

PATH = "MODEL_DESIGN.json"

# An intervention is a proposed experiment. No novelty or gain is presumed.
_ROUTES = {
    "transport": ("mechanism", "mech_pde_fdm", ["mech_adr_pde", "mech_ode_fit"],
        "控制体随谁移动？区分材料与网格速度，写出库存、边界相对通量和源项的量纲。",
        "与同边界固定域及独立离散解比较。先让均匀场、零通量和静止边界退化成立。",
        "若收支残差随体积变化系统漂移，单独引入移动面通量。分别加密时空网格并留出未用工况。",
        "数值守恒、离散误差和实测误差分开报告。改变外推边界后若结论反转，限定适用区间。",
        ["moving_balance", "mesh_refinement", "inverse_fit"]),
    "control": ("optimization", "opt_lp", ["opt_mpc", "opt_stochastic", "opt_robust"],
        "把事前承诺、观测和补救动作排成时间轴。具有同一历史的情景在揭晓前能否执行不同动作？",
        "用相同信息的滚动确定性控制作强对照。全知规划只能提供界。单列预测损失和执行偏差。",
        "若尾部损失集中在终端库存不足的窗口，固定预报和时域后仅改变终端价值，跨季节回放。",
        "对照实际执行轨迹的跨期状态和费用。交换同价时段的动作，检查是否存在同目标的不同最优解。",
        ["storage_dispatch", "optimization", "paired_forecast"]),
    "search": ("optimization", "gs_shortest_path", ["opt_dp", "opt_robust", "mech_mc_sim"],
        "写出观测函数、不可区分的状态和停止条件。区分无信号、超距、遮挡与已完成。",
        "在同一批隐藏场景复放固定巡检与按剩余可行域挑选下一步的策略。计入转移和执行开销。",
        "若失败集中在歧义观测，比较最坏剩余可行域收缩量与单位时间信息增益，逐一移除剪枝。",
        "构造观测谓词沿路径两次翻转的例子。未证单调前不可依赖二分。分开报告定位率、完成率和耗时尾部。",
        ["mission_replay","simulation"]),
    "proof": ("proof", None, [],
        "先写量词、定义域、退化情形和需要证明的方向，逐条检查推导用到的条件。",
        "给出解析界或独立证明。找边界取等的例子，再试删去一个条件。",
        "若有限枚举遗漏边界，尝试给每个分区建立解析余量界，对未证区域自适应细分。",
        "并列给出保证、反例或剩余未证区域。离散误差与几何逼近误差分别控制。",
        ["proof","proof_certificate"]),
}

# Guided follow-ups also work when the user explicitly pins a method or domain.
_GENERAL = {
    "forecasting": ("明确每个变量何时发布，固定训练和预测窗口。", "同时比较末值、季节同位和可实施的强预测器。",
        "若残差随时段成簇，先检验分段或状态更新机制，在未参与选择的后续窗口复验。",
        "按预测步和极端事件分层。相邻重叠窗口不能充当独立重复。", ["temporal_holdout","paired_forecast","baseline_arena"]),
    "causal_stats": ("先定义目标效应、干预时点、对照来源和混杂路径。", "给出未经调整的差异及同一估计目标的可比设计。",
        "若暴露前趋势分离，检查组别和时间异质性，重新论证识别条件。",
        "用负对照、安慰剂时点和样本重叠范围检验。识别条件不成立时限定为关联。", []),
    "mechanism": ("列状态、通量、单位、边界和可观测量。", "与退化情形的解析解和独立测量分别比较。",
        "若多组参数给出等价输出，合并不可辨识参数或选择能区分它们的新观测。",
        "在不同初值与未标定工况复算，分开报告拟合与独立验证误差。", ["inverse_fit","continuous_system","physical_replay","model_discovery"]),
    "optimization": ("逐项定义变量、信息时点和硬约束。", "在小实例上枚举或求精确界，同时比较可行强启发式。",
        "固定计算预算，按紧约束和不可行原因设计一项结构改动，再移除该改动复测。",
        "回代原始约束，报告界、超时和间隙。单一可行解不能证明唯一性。", ["optimization","baseline_arena","proof_certificate"]),
    "evaluation": ("谁在做决策？同源指标是否重复计权？", "同样本比较等权、选定权重和删去冗余指标后的排序。",
        "若排名由单项支配，建模指标替代性或不可补偿阈值。",
        "找出使前两名互换的最小权重扰动，保留不稳定与并列情形。", ["evaluation"]),
    "graph_spatial": ("明确连边、空间单元、尺度和邻域假设。", "比较无空间模型和邻域基线。",
        "若误差呈空间聚集，单独改变邻接结构，按地理区块留出复核。",
        "用断连图、边界节点和跨区样本检验，避免邻近信息穿越测试边界。", []),
    "ml_explainable": ("先隔离重复实体、后验特征与测试集。", "与同预处理的正则化简单模型和强树模型比较。",
        "根据误差切片改变一个特征机制或损失函数，在独立群组消融。",
        "记录最差群组和校准误差。解释值不提供因果识别。", []),
    "game_uncertainty": ("写清参与人信息集、策略域与目标。", "比较确定性情形和允许单边偏离的收益。",
        "若结果依赖某一先验，改变信息揭示机制并估计最坏遗憾。",
        "报告均衡残差、可能多解、极端分布与先验敏感性。", []),
}


def route(query):
    def has(pattern):
        return bool(re.search(pattern, query, re.I))
    if (has(r"严格证明|证明.*(?:覆盖|存在|唯一|不等式)|证[明伪].*成立|\bprove\b|mathematical proof")
            and not has(r"无需证明|不要求证明|无需严格证明|无需.*证明|(?:再|并|然后|同时)(?:求解|计算|给出.*方案|预测|优化)|\b(?:do not|don't)\s+prove\b|\bno proof (?:required|needed)\b|\band (?:solve|compute|predict)\b")):
        return "proof"
    if (has(r"热质|传热|传质|热传导|对流扩散|扩散方程|移动边界|动边界|移动控制体|流固耦合|advection|heat transfer|moving boundary")
            and has(r"机理|系数|通量|控制体|物性|边界|温度|偏微分|收缩|传递|守恒|方程|求解|flux|PDE|balance")):
        return "transport"
    if (has(r"储能|电池|库容|水库|微网|微电网|battery|reservoir|storage")
            and has(r"滚动|调度|充放|最小化|日前|优化控制|dispatch|horizon|scheduling")):
        return "control"
    if (has(r"在线搜索|自适应搜索|主动定位|在线定位|搜寻|目标搜索|active search|adaptive search")
            and has(r"观测|测向|距离|未知|传感器|目标|时间|定位|sensor|locat")):
        return "search"
    return None


def guidance(domain, special=None):
    if special:
        prompts = _ROUTES[special][3:]
    else:
        prompts = _GENERAL.get(domain)
    if not prompts:
        return {}
    return dict(zip(("question","strong_reference","experiment","falsification","checks"),prompts))


def shortlist(query, explicit, pinned):
    if pinned or explicit:
        return None
    key = route(query)
    return (key, *_ROUTES[key][:3]) if key else None


def required(answers):
    return (answers.get("research_protocol")=="adaptive" or
            answers.get("model_depth") == "advanced" or answers.get("model_preference") == "innovation"
            or any(v.get("paradigm") or v.get("contribution") or v.get("validation") == "proof_certificate"
                   for v in answers.get("subproblem_plans",{}).values()))


def guide():
    return {
        "file": PATH,
        "adaptive": inquiry.guide(),
        "when": "按题确认研究范式和证据，建模阶段调用 design 检查，register=true 冻结。只有提出可比增益的研究才需要改进量。",
        "example": {"q1": {"question":"极端需求下怎样减少缺货？", "assumption":"提前一期可知下单量",
            "falsifier":"若独立高峰周的缺货量没有减少至少两件，保留原策略",
            "change":"依据滞后需求调整安全库存", "reference":"等预算滚动补货", "metric":"shortage",
            "lower_is_better":True,"minimum_gain":2,"comparison":"cmp1","candidate":"adaptive",
            "reference_run":"rolling"}},
        "proof": {"q2":{"question":"退化情况下界是否可达？","assumption":"端点属于定义域",
                        "falsifier":"在开区间尝试构造取等点","reason":"此问只要求证明"}},
        "proof_certificate": {"formal_statement":{"kind":"proof_certificate","method":"identity",
            "variables":["x","d"],"lhs":"(x+d)**2-x**2","rhs":"2*x*d+d**2"},
            "instructions":"在对应题号设计中增加 formal_statement。证书去掉 terms、margin、probes 和对偶向量 y，保留原始解 x。"
                           "在 validation.json 对应 subproblems.qN 填相同命题、certificate 证据 ID、bridge 题意映射、proof 推导复核、boundary_cases 边界检查。"},
        "scope":"用 design 不带参数核对设计，传 final=true 回查实际证据。比较中须包含指定的可行对照。负结果保留。创新偏好还要登记消融和 protocol。"
    }


def _subjects(files, answers):
    from .execution_policy import subproblems
    scope = answers.get("problem_scope","all")
    keys = set(answers.get("subproblem_plans", {}))
    if scope != "all":
        keys.update("q"+n for n in scope.split(","))
    dag = "SUBPROBLEM_DAG.json"
    if files.path(dag).is_file():
        keys.update(experiments._norm_sub(q) for q in subproblems(files.json(dag),scope))
    return keys


def _validate(row, proof):
    if not isinstance(row,dict):
        raise ValueError("每问设计必须为对象。")
    fields = ["question","assumption","falsifier"]
    fields.extend(["reason"] if proof else ["change","reference","metric","comparison","candidate","reference_run"])
    missing = [k for k in fields if not isinstance(row.get(k),str) or row[k].strip().lower() in
               ("","-","tbd","todo","待定","待补充","无","略","n/a","同上")]
    if missing:
        raise ValueError("空缺或占位字段 " + ", ".join(missing))
    if len({row[k].strip() for k in fields[:3]}) != 3:
        raise ValueError("问题、假设与推翻假设的条件需要分别说明。")
    if proof:
        return
    if row["candidate"].strip() == row["reference_run"].strip():
        raise ValueError("对照与待检方法不能使用同一个运行编号。")
    delta = row.get("minimum_gain")
    if type(delta) not in (int,float) or not math.isfinite(delta) or delta<0 or type(row.get("lower_is_better"))!=bool:
        raise ValueError("需指定 lower_is_better 和非负的指标改进阈值 minimum_gain。")


def _compare(details, row, subject, innovative):
    if (details.get("subproblem")!=subject or details.get("metric")!=row["metric"]
            or details.get("lower_is_better") is not row["lower_is_better"]):
        raise ValueError("比较题号、主指标或优劣方向与求解前设计不一致。")
    ref = details["runs"].get(row["reference_run"])
    trial = details["runs"].get(row["candidate"])
    if not ref or not trial or "ablation" in (ref["role"], trial["role"]) or trial["role"]=="baseline":
        raise ValueError("指定的两次运行需要参与本问对照，消融不能充当参照。")
    if not (ref["constraints_ok"] and trial["constraints_ok"]):
        raise ValueError("主对照和待检方法必须都满足原问题的约束。不可行方案只能用于诊断。")
    gain = (ref["value"] - trial["value"])*(1 if row["lower_is_better"] else -1)
    info = details.get("innovation") or {}
    if innovative and (info.get("run_id")!=row["candidate"] or not info.get("protocol")):
        raise ValueError("创新偏好须核对候选方法及独立消融。请按 evidence help 登记 innovation.protocol。")
    if innovative and (info.get("challenger")!=row["reference_run"]
                       or info.get("minimum_gain")!=row["minimum_gain"]
                       or info.get("change")!=row["change"]):
        raise ValueError("创新协议与预先声明的强参照、改进量门槛或改动不一致。不能在看过结果后替换标准。")
    meets = gain > 0 and (gain >= row["minimum_gain"] or math.isclose(gain,row["minimum_gain"],rel_tol=1e-12))
    # A declared challenger may be weaker than another feasible control that
    # actually competed. Keep the preregistered result, qualify the conclusion.
    rivals = {key:r["value"] for key,r in details["runs"].items()
              if r["constraints_ok"] and r["role"] != "ablation" and key != row["candidate"]}
    strongest = (min if row["lower_is_better"] else max)(rivals, key=rivals.get)
    robust_gain = (rivals[strongest] - trial["value"])*(1 if row["lower_is_better"] else -1)
    ok = (meets and robust_gain > 0 and
          (robust_gain >= row["minimum_gain"] or math.isclose(robust_gain,row["minimum_gain"],rel_tol=1e-12))
          and (not innovative or info.get("supported") is True))
    contest=details.get("competition")
    if row.get("arena"):
        if not contest:
            raise ValueError("没有复算预登记的竞争条件。")
        ok=ok and contest["granted"] is True
    return dict(gain=gain, meets_threshold=meets, supports_change=ok,
                best_observed_rival=strongest, gain_vs_best_observed=robust_gain,
                selected=contest["selected"] if contest else details["winner"], innovation_status=info.get("status"),
                numeric_leader=details["winner"],competition=contest,
                instruction=("仅在给定样本和比较范围内讨论效果。"
                             if ok else "保留未达标或相反的结果。报告失败场景，不能宣称改动有效。"))


def _link_evaluation(files, row, subject, kind, comparison, records):
    """Reconcile the actual ordered test vectors, not just two reported scores."""
    from .evidence import _series
    refs = [records[k] for k in comparison["parents"]
            if records[k]["kind"] == "verification" and records[k]["details"]["kind"] == kind
            and records[k]["details"]["subproblem"] == subject]
    if len(refs) != 1:
        raise ValueError(f"compare.depends_on 须关联同问唯一的 {kind} 最终复算。")
    rec = refs[0]
    check = rec["details"]
    sample = files.json(rec["payload"]["path"])
    validation = files.json(comparison["payload"]["validation"])
    reference, candidate = row["reference_run"], row["candidate"]
    metric = row["metric"].lower()

    def match(values, expected):
        actual = _series(values, len(expected))
        if not all(math.isclose(x, y, rel_tol=1e-10, abs_tol=1e-12) for x, y in zip(actual,expected)):
            raise ValueError("参照、候选或实测值与独立复算逐例不符。")

    if kind == "model_discovery":
        if (metric != "rmse" or row["minimum_gain"] != check["minimum_gain"]
                or list(map(str,validation["test_ids"])) != check["test_ids"]):
            raise ValueError("方程评价应使用相同留出编号、RMSE 与预定门槛。")
        y = [r["y"] for r in sample["test"]]
        ref, pred = check["reference_predictions"], check["predictions"]
        supported = check["passes_stability_checks"]
    else:
        report = check["evaluation"]
        if (metric != check["metric"] or not report.get("candidate")
                or row["lower_is_better"] != (check["task"] != "knapsack")):
            raise ValueError("须提供同一主指标、方向与实际候选。")
        supported = report["candidate"]["better"] and report["candidate"].get("beats_all", True)
        if check["task"] == "knapsack":
            if validation["mode"] != "aggregate" or len(validation["test_ids"]) != 1:
                raise ValueError("背包用单实例 aggregate 对照。")
            match(validation["values"][reference], [report["selected_score"]])
            match(validation["values"][candidate], [report["candidate"]["value"]])
            return supported
        if not check.get("frozen_reference"):
            raise ValueError("缺少同问强参照预先选择记录。")
        y = sample["series"][sample["test_start"]:]
        ref, pred = report["selected_predictions"], sample["candidate"]["predictions"]
        if check["task"] == "inventory":
            if (validation.get("reduction") != "mean" or validation.get("mode") != "aggregate"):
                raise ValueError("备货应逐期核算成本，在 aggregate 下取 mean。")
            for name, orders in [(reference, ref), (candidate, pred)]:
                costs = [max((d-u)*sample["shortage_cost"],(u-d)*sample["surplus_cost"])
                         for d,u in zip(y,orders)]
                match(validation["values"][name], costs)
            return supported
        if validation.get("chronological") is not True:
            raise ValueError("时序比较须使用 chronological=true，并保持观测次序。")
    if validation.get("mode","heldout") != "heldout":
        raise ValueError("预测和方程须按留出真值与预测列逐例比较。")
    match(validation["actual"], y)
    match(validation["predictions"][reference], ref)
    match(validation["predictions"][candidate], pred)
    return supported


def comparison_decision(files, row, subject, records, innovative, linked_checks):
    """Resolve the strongest feasible rival and any independent replay before propagation."""
    comparison = records[row["comparison"]]
    decision = _compare(comparison["details"], row, subject, innovative)
    for kind in sorted(linked_checks):
        if not _link_evaluation(files, row, subject, kind, comparison, records):
            decision.update(supports_change=False, instruction="独立复算不足以支持稳定增益。检查更强对照、删点敏感性、重复样本和不利个案。")
        decision["evaluation_matched"] = True
    if row.get("arena") and not decision["supports_change"] and decision["selected"]==row["candidate"]:
        decision["selected"]=decision["competition"]["eligible_rival"]
    return decision


def assess(ws,spec,p):
    from . import evidence
    evidence._only(p, {"final","register","revision_reason"})
    final = p.get("final",False)
    freeze = p.get("register",False)
    if type(final)!=bool or type(freeze)!=bool or final and freeze:
        raise ValueError("final 与 register 应为布尔量且不能同时为真。")
    files = evidence._Files(ws)
    answers = spec["intake"]
    innovation = answers.get("model_preference")=="innovation"
    result = {"ok":True,"findings":[],"decisions":{}, "required":required(answers),"frozen":False,
              "scope":"按已确认的题号、预先声明的标准和实际观测判读。不能自动评定对照的理论强度或学术首创性。"}

    def issue(code,message,key=None,severity="error"):
        result["findings"].append(dict(code=code,message=message,subproblem=key,severity=severity,path=PATH))
        if severity=="error":
            result["ok"]=False

    if not files.path(PATH).is_file():
        if required(answers):
            issue("missing_design","在建模阶段先为各问登记假设、依据和反例条件。查看 evidence help 的 modeling_design。")
        result["instructions"]=guide()
        return result
    if answers.get("prior_strategy") in ("scout","matrix"):
        from . import precedents
        try:
            result["precedents"]=precedents.check(ws,answers)
        except (KeyError,ValueError,OSError,TypeError) as exc:
            issue("unresolved_prior",str(exc))
    data = files.json(PATH)
    if not isinstance(data,dict) or not data:
        raise ValueError("MODEL_DESIGN.json 应按题号提供非空设计。")
    subjects = _subjects(files, answers)
    if answers.get("problem_scope","all")!="all" or files.path("SUBPROBLEM_DAG.json").is_file():
        for key in sorted(set(data)-subjects):
            issue("outside_design_scope","核对题号与题目依赖图。",key)
    records = evidence._store(ws) if final else {}
    targets = [k for k,v in records.items() if v["kind"]=="comparison"]
    stale = set(evidence._audit(ws,records,targets,[])["stale"]) if targets else set()
    adaptive = {k for k in subjects|data.keys() if inquiry.adaptive(answers,k)}
    if adaptive:
        decisions,frozen = inquiry.assess(files,answers,data,adaptive,records,final,
                                          freeze and result["ok"],p.get("revision_reason"),issue)
        result.update(decisions=decisions,frozen=frozen)
    elif freeze:
        issue("legacy_protocol","旧协议没有按题登记的研究范式，不能事后冻结。新项目先确认 paradigm。")
    for sub in sorted(subjects | data.keys()):
        row = data.get(sub)
        override = answers.get("subproblem_plans",{}).get(sub,{})
        per_question = override.get("contribution")
        certificate = override.get("validation") == "proof_certificate"
        if sub in adaptive:
            # inquiry.assess judges these in topological order. A later pass
            # would allow descendants to consume a rejected intermediate claim.
            continue
        if (not certificate and not per_question and not innovation and answers.get("model_depth")!="advanced"
                and sub not in data and required(answers)):
            continue
        exempt = override.get("baseline")=="exempt" and bool(override.get("reason"))
        kind = override.get("validation")
        try:
            _validate(row,exempt)
            if not final and not exempt and (per_question=="ablation" or (innovation and not per_question)):
                from .innovation import preflight
                try:
                    preflight(files,row)
                except evidence._ERRORS as exc:
                    issue("ablation_prerequisites",str(exc),sub,"error" if row.get("protocol") else "warning")
            if certificate:
                statement = row.get("formal_statement")
                if (not isinstance(statement, dict) or statement.get("kind") != "proof_certificate"
                        or not statement.get("method")):
                    raise ValueError("证书题先登记 formal_statement 的命题、原始变量与定义域。")
                if final:
                    from .execution_checks import _validation_findings
                    ids = [k for k,v in records.items() if v["kind"] == "verification"]
                    bad = set(evidence._audit(ws,records,ids,[])["stale"])
                    if list(_validation_findings(ws, answers, {k:records[k] for k in ids if k not in bad},
                                                 {sub:"proof_certificate"})):
                        raise ValueError("证书与预登记命题、题意映射或独立验证记录不一致。")
            if exempt:
                if final and kind and kind != "proof_certificate":
                    from .execution_checks import _validation_findings
                    ids = [k for k,v in records.items() if v["kind"] == "verification"]
                    bad = set(evidence._audit(ws,records,ids,[])["stale"])
                    if list(_validation_findings(ws, answers, {k:records[k] for k in ids if k not in bad}, {sub:kind})):
                        raise ValueError("只豁免了基准对照，尚缺本问独立验证。")
                result["decisions"].setdefault(sub,{}).update(route="exempt",validation=kind,
                    review="核对豁免依据。证明题逐项核对边界，实证题仍须独立验证。")
                continue
            if not final:
                result["decisions"].setdefault(sub,{}).update(comparison=row["comparison"],metric=row["metric"],
                    test=row["falsifier"],minimum_gain=row["minimum_gain"])
                continue
            key = row["comparison"]
            if key not in targets or key in stale:
                raise ValueError(f"对照 {key} 未登记或上游已变，请重新核算。")
            decision = comparison_decision(files,row,sub,records,
                         innovation if not per_question else per_question=="ablation",
                         {kind} & {"model_discovery","baseline_arena"})
            result["decisions"].setdefault(sub,{}).update(decision)
            if not decision["supports_change"]:
                issue("design_result_limited",decision["instruction"],sub,"warning")
        except ValueError as e:
            issue("design_mismatch",str(e),sub)
    if final and (innovation or answers.get("model_depth")=="advanced") and answers.get("problem_scope","all")=="all":
        for q in {records[k]["details"]["subproblem"] for k in targets}-set(data):
            issue("design_unplanned","该问已有实际对照，设计文件没有覆盖。请说明变更并重新审查。",q)
    answered = [result["decisions"].get(q,{}) for q in adaptive
                if result["decisions"].get(q,{}).get("status")!="optional_omitted"]
    if final and adaptive and not answered:
        issue("empty_research","所有问题均被标记为可选未答，没有可交付的研究结论。")
    result["research_complete"] = bool(final and result["ok"] and answered and
                                        all(d.get("complete") for d in answered))
    return result


def claim_checks(ws, rows, answers):
    """Avoid certifying literature priority or effects inferred from rejected designs."""
    from . import evidence, science_audit as sci
    claims = []
    for row in rows:
        for sentence in re.split(r"[。；;！？]|\.\s+",row.text):
            if (re.search(r"(?:本文|本研究|我们).{0,12}(?:全球首次|世界首创|国内外首次|全球首创|填补了?国内外空白)|"
                          r"(?:world['’]s first|first ever) (?:model|method|algorithm)",sentence,re.I)
                    and not re.search(r"不(?:能|足|主张)|未(?:能|必)|无(?:法|意)|并非|not\b",sentence,re.I)):
                yield sci._finding("unbounded_priority",row,"局部比较不能证明全球首创。",
                                   "限定检索范围、日期与检索式，在 paper/prior_art.json 定位最近先例并比较具体机制。")
            if not re.search(r"消融(?:实验|试验|分析|结果)?(?:表明|显示|证实|证明)|ablation (?:shows|demonstrates|confirms)",sentence,re.I):
                continue
            if (not re.search(r"提升|改善|增益|更优|降低|有效|贡献|improv|reduc|gain",sentence,re.I)
                    or re.search(r"未|没有|无法|无显著|不(?:足|能|支持|显著)|没有|no\b|not\b|fails? to",sentence,re.I)):
                continue
            claims.append((row,sci._subject(sentence)))
    if not claims:
        return
    records=evidence._store(ws)
    targets=[k for k,v in records.items() if v["kind"]=="comparison"]
    stale=set(evidence._audit(ws,records,targets,[])["stale"]) if targets else set()
    files=evidence._Files(ws)
    subjects=_subjects(files,answers) | {records[k]["details"]["subproblem"] for k in targets}
    designs=files.json(PATH) if files.path(PATH).is_file() else {}
    for loc,q in claims:
        if not q and len(subjects)>1:
            yield sci._finding("ambiguous_ablation",loc,"消融结论没有唯一对应的子问题。","注明题号和方法，逐项复核。",severity="warning")
            continue
        q = q or next(iter(subjects),None)
        plan=designs.get(q,{})
        valid = [records[k]["details"] for k in targets if k not in stale and records[k]["details"]["subproblem"]==q
                 and (not plan or k==plan.get("comparison"))]
        if plan and valid and (valid[0].get("innovation") or {}).get("supported"):
            try:
                _validate(plan,False)
                kind = answers.get("subproblem_plans",{}).get(q,{}).get("validation")
                if (not _compare(valid[0],plan,q,True)["supports_change"] or
                        (kind in ("model_discovery","baseline_arena") and
                         not _link_evaluation(files,plan,q,kind,records[plan["comparison"]],records))):
                    valid=[]
            except ValueError:
                valid=[]
        if not any((d.get("innovation") or {}).get("supported") is True for d in valid):
            yield sci._finding("unsupported_ablation",loc,"明确的消融增益缺少同问、未失效的独立对照。",
                               "登记同条件消融与强对照，或将结论改为尚待验证的假设。")

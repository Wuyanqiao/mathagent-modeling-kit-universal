"""Per-question preregistration, claim boundaries and evidence reconciliation.

A design is frozen per subject, not per file. Registration is an explicit local
action and creates an append-only history. The history is a consistency check,
not a trusted timestamp or a proof that outside observations were never seen.
"""
from __future__ import annotations

from datetime import datetime, timezone
import ast
import json
import os
import re

from . import evidence as ev, experiments, study_brief
from .local_lock import acquire


HISTORY = ".mh/research_design.jsonl"
PLAN = "MODEL_DESIGN.json"
SOURCES = ("observed","given","official","literature","estimated","expert","dimensionless","scenario")
# Each tuple of sets is a conjunction of independent checks with alternatives.
ROUTES = {
    "prediction": ({"paired_forecast","temporal_holdout","baseline_arena","model_discovery","heldout","conditional_forecast"},),
    "classification": ({"alert_coverage","heldout","classification_trials"},),
    "optimization": ({"optimization","storage_dispatch","proof_certificate","baseline_arena","mission_replay","lp_certificate","goal_program","activity_schedule",
                      "network_paths","network_flow","spanning_forest","convex_flow","policy_replay",
                      "nash_response","follower_ties","crash_cost","pareto_reference"},),
    "dynamics": ({"continuous_system","moving_balance","physical_replay","structural_sensitivity","state_transition","discrete_response","linear_response"},),
    "mechanism": ({"inverse_fit","physical_replay","mesh_refinement","continuous_system","moving_balance","proof_certificate","heat_equation","linear_response","grid_accuracy"},),
    "evaluation": ({"indicator_stability","decision_stress","frontier_efficiency","coalition_split","weight_switch"},),
    "policy": ({"common_support","factorial_replay","sample_summary","cohort_controls"},),
    "scenario": ({"decision_stress","structural_sensitivity","factorial_replay","simulation","event_tail","path_switch","crossed_design"},),
    "theory": ({"proof_certificate","rectangle_coverage","derivation"},),
    "description": ({"sample_summary","ordination","table_geometry","distance_map","fitted_gaussian","resampling_law"},),
    "change": ({"zero_change"},),
}


def adaptive(answers, subproblem):
    return bool(answers.get("research_protocol")=="adaptive" or
                answers.get("subproblem_plans",{}).get(experiments._norm_sub(subproblem),{}).get("paradigm"))


def example():
    quote = "核对给定批次的平均等待时间。"
    claim = "该批次平均等待时间为 4 分钟。"
    row = dict(paradigm="description", requirement="mandatory", source="problem.txt", quote=quote,
               question="这一批记录的平均等待时长是多少？", assumption="同批次到达与开始服务的时间戳可配对。",
               method="逐条计算间隔后等权平均。", falsifier="若汇总结果与明细复算不同，则拒绝报告值。",
               target="wait", observed="wait", scope="sample", model="batch_mean",
               data=["data/wait.json"], baseline_reason="只复核明细均值，没有要比较的策略。",
               checks={"wait_mean":{"kind":"sample_summary","target":"wait","unit":"min",
                                    "detects":"漏记或错误汇总等待时间。","cannot_establish":"其他时段的负荷。"}})
    row["reasoning"]=dict(object="给定这一批工单，不推广到其他日期或站点。",states="单张工单从到达到开始服务。",
        unknowns="只求样本均值，无总体参数要估计。",laws="W=开始服务时刻−到达时刻，批均值为各 W 的和除以工单数。",
        constraints="同一时钟，等待时间非负，工单标识不重复。",omissions="题目只问该批，故不建到达率与排队分布。",
        adequacy="按明细反算总分钟数，与报告的均值乘以工单数一致。")
    item = dict(status="supported", result="RESULTS.md", claim=claim,
                boundary="仅适用给定的三条记录。", evidence=["wait_mean"])
    return dict(design={"q1":row}, validation={"subproblems":{"q1":{"research":item}}},
                inputs={"problem.txt":quote, "data/wait.json":[2,3,7],"RESULTS.md":claim,
                        "results/wait.json":dict(kind="sample_summary",target="wait",unit="min",ids=["a","b","c"],
                                                 observed=[2,3,7],statistic="mean",reported=4)},
                verify=[{"id":"wait_mean","subproblem":"q1","path":"results/wait.json","inputs":["data/wait.json"]}])


def guide():
    return dict(example=example(), ten_questions=study_brief.guide(), routes={k:[sorted(g) for g in v] for k,v in ROUTES.items()},
                parameter_sources=list(SOURCES),
                instructions=["按题面原句定位强制及可选任务。为每个关键结论登记目标量、单位、方法、数据、适用范围与可推翻条件。",
                              "调用 design 检查，再明确传 register=true 冻结。更改设计附 revision_reason，保留旧证据并换新编号。",
                              "按 checks 中的编号和 kind 用 verify 登记，inputs 绑定实际输入。先核上游再核下游。设计与明确委托的原验证方式同时有效。",
                              "heldout 可预登记 test_ids。首次验证后不得修改预测或留出集，修订时用新编号和独立样本。单一 JSON 数组默认逐值核对，转换须在检验中预登记 transformation 及其 script，随 inputs 附转换程序。",
                              "在 results/validation.json 的 subproblems.qN.research 中引用核验编号和交付原句，传 final=true 复查。",
                              "不确定时保留 negative、partial 或 inconclusive 及 missing、boundary，禁止将未验证说成通过。"])


def _text(obj,key):
    s = ev._string(obj.get(key), key)
    if s.lower() in {"-","无","待定","略","同上","待补充","ok","n/a","todo","tbd","passed"}:
        raise ValueError(f"{key} 不得为占位文字。")
    return s


def _declared_ids(row):
    ids = set(row.get("checks",{}))
    if row.get("comparison"):
        if row["comparison"] in ids:
            raise ValueError("对照比较和验证需要独立的证据编号。")
        ids.add(row["comparison"])
    return ids


def audit_parameters(files, parameters):
    """Parameter metadata checks shared by the global audit and each study."""
    if not isinstance(parameters,dict):
        return [dict(code="invalid_parameters", severity="error", message="parameters 应为名称到参数记录的映射。")]
    issues = []
    for key,param in parameters.items():
        try:
            ev._string(key,"parameter")
            if not isinstance(param,dict) or param.get("source_type") not in SOURCES:
                raise ValueError("source_type 取 " + "、".join(SOURCES))
            for field in ("source","locator","unit","rationale","uncertainty"):
                _text(param,field)
            lo,hi = ev._series(param.get("range"),2)
            if not lo<=ev._number(param.get("value"),"value")<=hi or type(param.get("critical"))!=bool:
                raise ValueError("核对 range、value 与布尔 critical。")
            files.read(param["source"])
            if param["source_type"]=="literature":
                quote = _text(param,"quote")
                if quote not in files.read(param["source"],text=True):
                    raise ValueError("未在所附文献摘录中找到 quote。")
                if param.get("support")!="quantitative":
                    raise ValueError("文献仅支持机制时请按情景参数记录。请核对数值与单位后标 support=quantitative。")
                numbers = [float(s) for s in re.findall(r"[-+]?(?:\d*\.\d+|\d+)(?:[eE][+-]?\d+)?",quote)]
                if not numbers:
                    raise ValueError("定量出处需包含原始数字。")
                if param["value"] not in numbers:
                    _text(param,"conversion")
            if param.get("fixed_reason"):
                _text(param,"fixed_reason")
                if param["source_type"] not in ("given","official") or lo!=hi:
                    raise ValueError("只有题面或规则明确固定的单点值可免扰动。")
            if lo==hi and param["critical"] and not param.get("fixed_reason"):
                raise ValueError("关键参数的范围只有单点。提供 fixed_reason 或检验合理变化区间。")
        except (OSError,ValueError,TypeError,OverflowError) as e:
            issues.append(dict(code="invalid_parameter",parameter=key,message=f"{key}: {e}",severity="error"))
    return issues


def _depends(files, answers, sub):
    from .execution_policy import subproblems
    name = "SUBPROBLEM_DAG.json"
    if not files.path(name).is_file():
        return set()
    dag = subproblems(files.json(name), answers.get("problem_scope","all"))
    return {experiments._norm_sub(parent) for k,v in dag.items()
            if experiments._norm_sub(k)==sub for parent in v}


def _requirements(files, answers, sub, row, design):
    from .domain_checks import KINDS
    if not isinstance(row,dict):
        raise ValueError("每问须登记设计。")
    override = answers.get("subproblem_plans",{}).get(sub,{})
    validator = override.get("validation") or answers.get("validation_plan")
    mode = row.get("paradigm")
    if mode not in ROUTES or mode!=override.get("paradigm",mode):
        raise ValueError("paradigm 缺失或与确认的研究范式不同。")
    if row.get("requirement") not in {"mandatory","optional"}:
        raise ValueError("requirement 须区分 mandatory 与 optional。")
    if _text(row,"quote") not in files.read(_text(row,"source"),text=True):
        raise ValueError("未在可读题面或题面摘录中找到原句 quote。")
    if row["requirement"]=="optional" and row.get("omit_reason"):
        if override.get("validation") or override.get("contribution") or override.get("paradigm"):
            raise ValueError("已明确委托的问题不可自行标记为可选未答。")
        if row.get("checks") or row.get("comparison"):
            raise ValueError("已排除的可选任务不应冒充已登记的检验。")
        _text(row,"omit_reason")
        return
    for field in ("question","assumption","method","falsifier","target","observed","model"):
        _text(row,field)
    if len({row["question"],row["assumption"],row["falsifier"]})<3:
        raise ValueError("分别说明问题、前提和反证条件。")
    if study_brief.required(answers,sub,row):
        study_brief.read(row)
    if row.get("scope") not in {"sample","local","population","scenario","mathematical"}:
        raise ValueError("scope 须区分 sample、local、population、scenario 或 mathematical。")
    if row["scope"]=="population":
        _text(row,"representativeness")
    if row["target"]!=row["observed"]:
        for k in ("proxy_rationale","counterexample"):
            _text(row,k)
    if row.get("inference","descriptive") not in ("descriptive","predictive","causal","decision","theoretical"):
        raise ValueError("未知推断类型 inference。")
    if mode=="policy" or row.get("inference")=="causal":
        for k in ("selection","confounders","identification","alternative_explanation"):
            _text(row,k)
    data = ev._names(row.get("data",[]),"data")
    if not data and mode!="theory":
        raise ValueError("请在 data 中列出原始观测、题面数值或情景设定的本地路径。")
    for name in data:
        files.read(name)
    if row.get("comparison"):
        if override.get("baseline") in ("exempt","not_applicable"):
            raise ValueError("此问已确认为基准不适用，请先核对比较设计。")
        from .design import _validate
        _validate(row,False)
        innovative = (override.get("contribution")=="ablation" or
                      (not override.get("contribution") and answers.get("model_preference")=="innovation"))
        if innovative or row.get("protocol"):
            from .innovation import preflight
            protocol=preflight(files,row)
            if not protocol.get("challenge"):
                raise ValueError("新增组件须在 protocol.challenge 登记退化、消融、同预算和打乱试验。")
        elif "arena" in row:
            from .competition import preflight
            preflight(files,row)
        elif answers.get("model_depth"):
            raise ValueError("比较前登记 arena 的参照层级、可见信息、实际运行回执路径和共同预算。")
        for k in ("strong_reference_reason","metric_definition","metric_unit"):
            _text(row,k)
        if row.get("objective") not in ("error","utility","constraint","cost","score"):
            raise ValueError("注明可比较的 objective，不能把原始计数大小当作精度改进。")
    else:
        if override.get("contribution") or override.get("baseline",answers.get("baseline_strategy")) in (
                "strict_arena","multi_candidate_arena") or override.get("validation") in ("model_discovery","baseline_arena"):
            raise ValueError("已有明确对照要求。登记同口径比较，或先确认不适用并说明理由。")
        if not (override.get("baseline_reason") or override.get("reason")):
            _text(row,"baseline_reason")
    if validator=="proof_certificate":
        statement = row.get("formal_statement")
        if not isinstance(statement,dict) or statement.get("kind")!="proof_certificate" or not statement.get("method"):
            raise ValueError("证书题须预先登记 formal_statement、method 和定义域。")
    checks = row.get("checks")
    if not isinstance(checks,dict) or not checks:
        raise ValueError("须事先为每项结论指定验证方法及证据编号。")
    for key,test in checks.items():
        ev._string(key,"check_id")
        if not isinstance(test,dict) or _text(test,"kind") not in (*KINDS,"model_discovery","derivation","heldout"):
            raise ValueError(f"未识别的检验 {key}。")
        for k in ("target","unit","detects","cannot_establish"):
            _text(test,k)
        if test["detects"]==test["cannot_establish"]:
            raise ValueError(f"{key} 须区分可发现的问题与不能证明的内容。")
        if "independent" in test or "solver" in test:
            if files.path(_text(test,"solver"))==files.path(_text(test,"independent")):
                raise ValueError("独立复算与求解程序不能是同一文件。")
        if test["kind"]=="sample_summary" and "transformation" in test:
            _text(test,"transformation")
            files.path(_text(test,"script"))
        if "observations" in test:
            if test["kind"]!="sample_summary":
                raise ValueError("observations 适用于直接核对观测或变换后的样本统计量。")
            from .observation_table import observed
            observed(files,test,data)
        if test["kind"]=="heldout" and "test_ids" in test:
            ev._sample_ids(test["test_ids"],"test_ids")
    if validator in (*KINDS,"model_discovery") and not any(t["kind"]==validator for t in checks.values()):
        raise ValueError(f"checks 未覆盖用户指定的 {validator} 验证。")
    groups = list(ROUTES[mode])
    if row.get("inference")=="causal":
        groups.append({"common_support","factorial_replay","cohort_controls"})
    if row.get("inference")=="decision":
        groups.append({"decision_stress"})
    if row.get("alerts"):
        groups.append({"alert_coverage"})
    if row.get("integer_rounding"):
        groups.append({"allocation_rounding"})
    if row.get("changes"):
        groups.append({"zero_change"})
    params = row.get("parameters",{})
    problems = audit_parameters(files,params)
    if problems:
        raise ValueError(" / ".join(d["message"] for d in problems))
    if mode in ("dynamics","mechanism","scenario") and not params:
        _text(row,"no_parameters_reason")
    if any(v["critical"] and not v.get("fixed_reason") for v in params.values()) or row.get("structural_factors"):
        groups.append({"structural_sensitivity","decision_stress"})
    if row.get("structural_factors"):
        ev._names(row["structural_factors"],"structural_factors")
    for group in groups:
        if not any(c["kind"] in group and c["target"]==row["target"] for c in checks.values()):
            raise ValueError(f"必须直接核验 {row['target']}，可选 " + " / ".join(sorted(group)))
    if any(c["kind"]=="decision_stress" for c in checks.values()):
        if len(ev._names(row.get("alternatives"),"alternatives"))<2:
            raise ValueError("登记决策涉及的全部可行备选方案。")
        _text(row,"strong_reference_reason")
    transfer = row.get("upstream",{})
    if not isinstance(transfer,dict) or _depends(files,answers,sub)-set(transfer):
        raise ValueError("upstream 需逐项说明题间传递内容。")
    for q,link in transfer.items():
        if q not in design or q==sub:
            raise ValueError("前序问题不存在或循环引用。")
        for field in ("input","model","score_scale","relation"):
            _text(link,field)
        if link["relation"] not in {"reuse","replacement","result"} or link["input"]!=design[q].get("target"):
            raise ValueError("上游目标与下游输入不连续，或关系未区分 reuse、replacement 与 result。")
        if link["relation"]=="reuse" and (link["model"]!=design[q].get("model") or link["model"]!=row["model"]):
            raise ValueError("替换模型不能申报为沿用上游模型。")
        if link.get("accepts_negative"):
            _text(link,"accepts_negative")
            if link["relation"]!="result":
                raise ValueError("使用被否证的结果须说明如何使用该结论，不能继续假设原模型成立。")
        if link["relation"]!="result" and type(link.get("inherits_threshold"))!=bool:
            raise ValueError("模型迁移时须明确 inherits_threshold。")
        if link["relation"]=="replacement":
            _text(link,"reason")
        if link.get("inherits_threshold") and (link["relation"]!="reuse" or
                link["score_scale"]!=design[q].get("score_scale") or link["score_scale"]!=row.get("score_scale")):
            raise ValueError("模型或得分尺度改变，不得直接迁移阈值。应独立校准并重新验证。")


def _history(files):
    current = {}
    if files.path(HISTORY).is_file():
        for line in files.read(HISTORY,text=True).splitlines():
            if not line.strip():
                continue
            event = ev._loads(line)
            old = current.get(event["subproblem"],{})
            if event["previous"]!=old.get("revision") or ev._digest(
                    {k:v for k,v in event.items() if k!="revision"})!=event["revision"]:
                raise ValueError("设计登记历史不一致，须核对原记录。")
            current[event["subproblem"]]=event
    return current


def _signature(files, answers, sub, row, data, cache=None, active=()):
    if sub in active:
        raise ValueError("研究设计上游依赖存在循环 " + " → ".join((*active,sub)))
    if cache is None:
        cache = {}
    if sub in cache:
        return cache[sub]
    source = ev._Files(files.ws)
    _requirements(source,answers,sub,row,data)
    # Sign transitive data and model dependencies, without signing unrelated
    # questions or the whitespace of the entire design document.
    parents = {k:(_signature(files,answers,k,data[k],data,cache,(*active,sub))
                if adaptive(answers,k) else ev._digest(data[k])) for k in row.get("upstream",{})}
    if answers.get("prior_strategy") in ("scout","matrix"):
        from .precedents import signatures
        prior=signatures(files.ws,sub)
        if prior:
            source.hashes["prior."+sub]=ev._digest(prior)
    cache[sub] = ev._digest(dict(plan=row,inputs=source.hashes,upstream=parents,
                                confirmed=answers.get("subproblem_plans",{}).get(sub,{})))
    return cache[sub]


def frozen_revision(files, answers, sub):
    if not adaptive(answers,sub):
        return None
    data = files.json(PLAN)
    current = _history(files).get(sub)
    if not current or _signature(files,answers,sub,data.get(sub),data)!=current["signature"]:
        raise ValueError(f"{sub} 尚未冻结或设计已变。先执行 evidence design register=true，修改须说明 revision_reason。")
    return current["revision"]


def register(files, answers, data, signatures, reason):
    """Serialize with both the ledger and evidence graph. A revision is prospective."""
    with acquire(files.path(".mh/experiments.lock")), acquire(files.path(".mh/evidence.lock")):
        current = _history(files)
        records = ev._store(files.ws)
        old_runs = experiments._read_entries(files.ws)
        lines = []
        for sub,sig in signatures.items():
            prior = current.get(sub,{})
            if prior.get("signature")==sig:
                continue
            previous = prior.get("revision")
            if previous:
                _text({"revision_reason":reason},"revision_reason")
            row = data[sub]
            if not previous and (any(r.get("subproblem")==sub for r in old_runs) or
                    any(r["details"].get("subproblem")==sub for r in records.values())):
                raise ValueError(f"{sub} 已有实验或验证记录，不可追认事前登记。保留原结果为探索，另立前瞻问题。")
            ids = _declared_ids(row)
            if ids.intersection(records):
                raise ValueError(f"{sub} 修订须使用新的证据编号，保留旧证据。")
            event = dict(subproblem=sub,signature=sig,plan=row,previous=previous,
                         reason=reason if previous else None,time=datetime.now(timezone.utc).isoformat())
            event["revision"]=ev._digest(event)
            lines.append(json.dumps(event,ensure_ascii=False,allow_nan=False)+"\n")
            current[sub]=event
        if lines:
            with files.path(HISTORY).open("a",encoding="utf-8") as stream:
                stream.writelines(lines)
                stream.flush()
                os.fsync(stream.fileno())
        return current

def _comparison_source(text):
    """Detect simple copies, including identifier and comment changes."""
    tree = ast.parse(text)
    identifiers = {}
    for node in ast.walk(tree):
        if isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef)):
            node.name = "function"
        elif isinstance(node,(ast.arg,ast.Name)):
            attr = "arg" if isinstance(node,ast.arg) else "id"
            name = getattr(node,attr)
            setattr(node,attr,identifiers.setdefault(name,"sym"+str(len(identifiers))))
        elif isinstance(node,ast.Expr) and isinstance(node.value,ast.Constant) and isinstance(node.value.value,str):
            node.value.value = ""
    return ast.dump(tree)


def independent_check(files, spec):
    source, audit = _text(spec,"solver"), _text(spec,"independent")
    if files.read(source)==files.read(audit):
        raise ValueError("两个复算文件内容相同，不能支持独立实现。")
    if source.lower().endswith(".py") and audit.lower().endswith(".py"):
        try:
            if _comparison_source(files.read(source,text=True))==_comparison_source(files.read(audit,text=True)):
                raise ValueError("两个程序的语法结构相同，改名或注释不能支持独立实现。")
        except SyntaxError as exc:
            raise ValueError("复算程序无法解析。") from exc
    return "已排除完全复制及简单改名。仍需核对推导、算法独立性与共同偏差。"


def _final(files, answers, sub, row, revision, records, stale, design, decisions):
    validation = files.json("results/validation.json").get("subproblems",{})
    research = validation.get(sub,{}).get("research")
    if not isinstance(research,dict):
        raise ValueError(f"在 results/validation.json 的 subproblems.{sub}.research 登记实际结论与证据。")
    status = research.get("status")
    if status not in ("supported","negative","partial","inconclusive"):
        raise ValueError("status 区分 supported、negative、partial、inconclusive。")
    _text(research,"boundary")
    if _text(research,"claim") not in files.read(_text(research,"result"),text=True):
        raise ValueError("无法在结果文件中定位 claim 原句。")
    evidence = ev._names(research.get("evidence"),"evidence")
    if set(evidence)!=set(row["checks"]):
        raise ValueError("最终结论须逐项覆盖预登记验证证据。")
    override = answers.get("subproblem_plans",{}).get(sub,{})
    validator = override.get("validation") or answers.get("validation_plan")
    if validator and validator!="adaptive":
        from .execution_checks import _validation_findings
        current = {k:records[k] for k in evidence if k in records and k not in stale}
        if any(_validation_findings(files.ws,answers,current,{sub:validator})):
            raise ValueError(f"缺少用户指定的 {validator} 核验或所需逐问材料。")
    limits, covered = set(),set()
    layers = {"implementation":[],"structure":[],"applicability":[],"conclusion":[],"decision":[]}
    checks = {}
    if row.get("comparison"):
        key = row["comparison"]
        cmp = records.get(key,{})
        info = cmp.get("details",{})
        if (key in stale or cmp.get("kind")!="comparison" or info.get("subproblem")!=sub
                or info.get("revision")!=revision or {f.replace("\\","/") for f in row.get("data",[])}-cmp.get("files",{}).keys()):
            raise ValueError(f"登记的增益比较 {key} 缺失、失效或与设计的输入、版本不一致。")
        from .design import comparison_decision
        contribution = override.get("contribution")
        innovative = bool(row.get("protocol")) or (contribution=="ablation" if contribution else answers.get("model_preference")=="innovation")
        linked = {test["kind"] for test in row["checks"].values()} & {"model_discovery","baseline_arena"}
        for kind in linked:
            if not any(k in cmp["parents"] and t["kind"]==kind for k,t in row["checks"].items()):
                raise ValueError(f"比较须绑定预登记的 {kind} 复算。")
        verdict = comparison_decision(files,row,sub,records,innovative,linked)
        # Preserve the measured gains and the identity of the stronger rival
        # even when the submitted interpretation has to be rejected below.
        decisions[sub].update(verdict)
        if not verdict["supports_change"]:
            limits.add("gain_not_supported")
            if status=="negative" and _positive_gain_claim(research["claim"]):
                raise ValueError("负结果与增益表述矛盾，请保留未达标的事实和更强对照。")
        layers["conclusion"].append(key)
    for key,rule in row["checks"].items():
        record = records.get(key,{})
        detail = record.get("details",{})
        if (key in stale or record.get("kind")!="verification" or detail.get("subproblem")!=sub
                or detail.get("kind")!=rule["kind"] or detail.get("revision")!=revision or detail.get("ok") is not True):
            raise ValueError(f"缺少本问、当前登记版本的有效验证证据 {key}。")
        if {f.replace("\\","/") for f in row.get("data",[])}-set(record.get("files",{})):
            raise ValueError(f"核验 {key} 缺少预登记数据输入。通过 verify.inputs 绑定。")
        if rule["target"]!=detail.get("target") or rule["unit"]!=detail.get("unit"):
            raise ValueError(f"核验 {key} 的目标或单位与设计不同。")
        if rule.get("independent") and not detail.get("independent_check"):
            raise ValueError(f"核验 {key} 缺少独立实现与原程序。")
        layers["implementation"].append(key)
        kind = rule["kind"]
        if kind in {"zero_change","derivation","proof_certificate","rectangle_coverage","moving_balance",
                    "continuous_system","physical_replay","optimization","inverse_fit","mesh_refinement"}:
            layers["structure"].append(key)
        if kind in {"common_support","alert_coverage","temporal_holdout","heldout","paired_forecast",
                    "model_discovery","inverse_fit","indicator_stability"}:
            layers["applicability"].append(key)
        if rule["target"]==row["target"]:
            layers["conclusion"].append(key)
        if kind in {"decision_stress","allocation_rounding","storage_dispatch","indicator_stability"}:
            layers["decision"].append(key)
        limits.update(detail.get("limits",[]))
        if kind=="cohort_controls":
            if detail["computed"].get("supported_post_cells",0)==0:
                limits.add("no_eligible_post_contrast")
            if detail["computed"]["outcome_unit"]!=rule["unit"]:
                raise ValueError("组别时点差异的结局单位与题面不一致。")
        if kind in ("linear_response","grid_accuracy","heat_equation","state_transition",
                    "lp_certificate","goal_program","network_flow","network_paths","policy_replay"):
            layers["structure"].append(key)
        if kind in ("conditional_forecast","classification_trials","cohort_controls"):
            layers["applicability"].append(key)
        if kind in ("frontier_efficiency","weight_switch","coalition_split","event_tail"):
            layers["decision"].append(key)
        if detail.get("strictly_better"):
            limits.add("better_feasible_alternative")
        if kind=="decision_stress":
            existing = set(row["alternatives"])
            for parent in row.get("upstream",{}):
                if design[parent].get("target")==row["target"]:
                    existing.update(design[parent].get("alternatives",[]))
            if existing!=set(detail["alternatives"]):
                raise ValueError(f"{key} 需覆盖已经列出的同目标可行备选方案，或明示不同决策目标。")
            for trial in experiments._read_entries(files.ws):
                if (trial.get("subproblem")==sub and trial.get("revision")==revision
                        and trial.get("constraints_ok") is True and trial.get("model_role") in ("baseline","candidate","improved","scenario")
                        and rule["target"] in trial.get("metrics",{}) and trial.get("method_id") not in existing):
                    raise ValueError(f"遗漏台账中已经计算的可行参照 {trial['method_id']}。")
        if kind in ("decision_stress","structural_sensitivity") and rule["target"]==row["target"]:
            if kind=="decision_stress":
                ref = detail["cases"][0]["factors"]
                isolated = {c["changed"][0] for c in detail["cases"] if len(c["changed"])==1}
            else:
                ref,isolated = detail["reference"],set(detail["isolated"])
            for k in isolated:
                if k in row.get("parameters",{}) and row["parameters"][k]["value"]!=ref[k]:
                    raise ValueError(f"{k} 灵敏度试验的中心值与设计不符。")
            covered.update(isolated)
        checks[key] = dict(kind=kind,target=rule["target"],detects=rule["detects"],
                           cannot_establish=rule["cannot_establish"],record=record["digest"])
    params = row.get("parameters",{})
    critical = {k for k,v in params.items() if v["critical"] and not v.get("fixed_reason")}
    critical.update(row.get("structural_factors",[]))
    missing = sorted(critical-covered)
    if missing:
        limits.add("unexamined_structural_factors")
    if any(p["critical"] and p["source_type"] in {"expert","scenario","dimensionless"} for p in params.values()):
        if row["scope"] not in ("scenario","mathematical"):
            limits.add("uncalibrated_parameters")
    if row["target"]!=row["observed"]:
        bridge = row.get("proxy_check")
        if bridge not in checks or checks[bridge]["kind"] not in {"heldout","inverse_fit","alert_coverage"} or checks[bridge]["target"]!=row["target"]:
            limits.add("unidentified_proxy")
    if row.get("inference")=="causal":
        limits.add("causal_identification_requires_review")
    if row.get("paradigm")=="change" and not any(c["kind"] in ("heldout","alert_coverage","inverse_fit")
                                                for c in checks.values()):
        limits.add("change_detection_needs_reference")
    if row.get("paradigm")=="policy" and row.get("inference")!="causal" and row["target"]!=row["observed"]:
        limits.add("association_only")
    for q,link in row.get("upstream",{}).items():
        if link["relation"]=="replacement":
            limits.add("model_replaced")
        parent = decisions.get(q,{})
        if parent.get("status")=="negative":
            usable = link.get("accepts_negative") and not set(parent["limits"])-{"gain_not_supported"}
        else:
            usable = parent.get("complete") is True
        if not usable:
            limits.add("upstream_limited")
    if limits and status=="supported":
        raise ValueError("验证存在边界，不能登记为充分支持。请复核或限定结论 " + ", ".join(sorted(limits)))
    if status in ("partial","inconclusive"):
        _text(research,"missing")
    return dict(status=status, layers=layers, checks=checks, limits=sorted(limits), missing_factors=missing,
                claim=research["claim"],scope=row["scope"],boundary=research["boundary"],
                complete=status in ("supported","negative") and not limits)


def _positive_gain_claim(claim):
    """Flag explicit superiority language, not a numerical gain over a weaker rival."""
    for part in re.split(r"[。；;，,！？]|\.\s+",claim):
        if re.search(r"没有|并非|无法|不(?:能|足|支持|比|优于)|未|不及|否定|无显著|(?:never|no|not|failed to)\b",part,re.I):
            continue
        if re.search(r"优于(?:所有|全部|最强)|(?:候选|新方法|改进方法).{0,12}(?:最优|最佳)|"
                     r"outperforms? (?:all|every|the strongest)|beats? (?:all|every|the strongest)",part,re.I):
            return True
    return False


def assess(files,answers,data,subjects,records,final,freeze,reason,issue):
    """Return decisions and whether all adaptive designs have been frozen."""
    signatures,decisions,seen = {},{},set()
    cache = {}
    for sub in sorted(subjects):
        row = data.get(sub)
        try:
            signature = _signature(files,answers,sub,row,data,cache)
            ids = _declared_ids(row)
            if seen & ids:
                raise ValueError("不同问题须使用不同的证据编号。运行 ID 可按题复用。")
            seen.update(ids)
            signatures[sub] = signature
            decisions[sub] = dict(paradigm=row["paradigm"],checks=row.get("checks",{}),status="planned")
            if row.get("reasoning"):
                decisions[sub]["reasoning"]=study_brief.read(row)
            if row.get("arena"):
                from . import competition
                protocol=files.json(row["protocol"]) if row.get("protocol") else None
                contest=competition.preflight(files,row,protocol)
                contest.pop("clock")
                decisions[sub]["arena"]=contest
            if row.get("comparison"):
                decisions[sub].update(comparison=row["comparison"],metric=row["metric"],
                                      test=row["falsifier"],minimum_gain=row["minimum_gain"])
        except ev._ERRORS as exc:
            issue("study_design",str(exc),sub)
    current = _history(files)
    if freeze and len(signatures)==len(subjects):
        current = register(files,answers,data,signatures,reason)
    stale = set()
    if final:
        keys = [k for k in seen if k in records]
        stale = set(ev._audit(files.ws,records,keys,[])["stale"]) if keys else set()
    frozen = len(signatures)==len(subjects)
    # The order of cache insertion is topological: ancestors precede consumers.
    for sub in cache:
        if sub not in signatures:
            continue
        sig = signatures[sub]
        event = current.get(sub,{})
        if event.get("signature")!=sig:
            frozen = False
            issue("study_not_frozen","求解前调用 evidence design，传 register=true。修订设计附 revision_reason。",
                  sub,"error" if final else "warning")
            continue
        row = data[sub]
        if row.get("requirement")=="optional" and row.get("omit_reason"):
            decisions[sub].update(status="optional_omitted",reason=row["omit_reason"])
            continue
        if final:
            try:
                decision = _final(files,answers,sub,row,event["revision"],records,stale,data,decisions)
                decisions[sub].update(decision)
                if decisions[sub].get("supports_change") is False:
                    issue("design_result_limited",decisions[sub]["instruction"],sub,"warning")
                if not decision["complete"]:
                    issue("limited_conclusion","仅保留限定结论，未验证范围不可标为完成。"+", ".join(decision["limits"]),sub,"warning")
            except ev._ERRORS as exc:
                decisions[sub].update(status="rejected",complete=False)
                issue("study_evidence",str(exc),sub)
        decisions[sub]["revision"]=event["revision"]
    return decisions,frozen

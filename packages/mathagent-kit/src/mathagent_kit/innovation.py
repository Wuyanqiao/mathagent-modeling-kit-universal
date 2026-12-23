"""Paired model diagnostics and local evidence of an isolated algorithmic change.

The unit of a case is explicit. No independence or statistical significance
is inferred from more rows, and submitted project code is never executed.
"""
from __future__ import annotations

import ast
import math

from . import evidence as ev


def guide():
    from . import failure_modes, competition
    return {
        "competition":competition.guide(),
        "diagnostic_directions":failure_modes.guide(),
        "probe_inputs":failure_modes._FIELDS,
        "probe_file":"diagnose 可附 probes 文件，含与校准相同顺序的 test_ids 和 items。每项写 kind、minimum 和 probe_inputs 列出的字段。",
        "diagnose": {"baseline":"b","metric":"mae","lower_is_better":True,
                     "validation":"results/calibration.json"},
        "compare": {"id":"cmp","subproblem":"q1","metric":"mae","lower_is_better":True,
                    "baseline":"b","candidates":["strong","x"],"validation":"results/test.json",
                    "innovation":{"run_id":"x","change":"节假日偏差修正","ablation":"a",
                                  "protocol":"results/protocol.json"}},
        "results/protocol.json": {
            "scope":"slices", "component":"holiday_adjust", "challenger":"strong",
            "diagnosis":"校准集在节假日前夕系统性低估客流。", "calibration":"results/calibration.json",
            "rationale":"以同一发布时间的周季节预测为竞争参照，检验修正项在假期与平日的增益。",
            "minimum_gain":0.1, "slices":["假期","平日","假期","平日"],
            "receipts":{k:f"results/{k}.json" for k in ("b","strong","x","a")}},
        "results/x.json": {
            "run_id":"x","test_ids":[11,12,13,14],"outputs":[9,4,11,5],
            "conditions":{"information":"预测前一晚已公开的日历和历史值","constraints":"非负",
                          "precision":"原始浮点输出","budget":"每轮一次拟合"},
            "config":{"window":7,"holiday_adjust":True}},
        "guide":[
            "先在校准集上 diagnose 基线。使用与 compare 相同的 validation 文件结构。校准文件和基线回执须在基线实验 log 时一起登记 artifacts。禁止根据最终测试样本调整方法。",
            "每次运行分别生成 JSON 回执，log 实验时在 artifacts 中登记。outputs 是该次逐例原始预测或聚合前的值。",
            "新方法与消融用同一程序、种子和配置，只切换 component 布尔选项。Python 中用该选项控制分支。",
            "slices 按测试集顺序逐例指定两个以上不同条件，覆盖不利工况。额外竞争参照用 candidate 身份登记。",
            "单次确定性算例可用 scope=single_instance，使用单个 aggregate 结果，省略 slices、calibration。"
            "若基线本身已有竞争力，可令 challenger 等于 baseline，并在 rationale 中说明选择依据。",
            "minimum_gain 以所选指标的原始单位给出。逐例对比中 RMSE 与 R² 使用平方误差贡献。"
            "supported 仅描述已核对范围内的独立增益，不能推断首创、统计显著性、未来表现或全局最优。",
        ],
    }


def preflight(files,row):
    """Validate the data to be captured before the first ablation run."""
    if not row.get("protocol"):
        raise ValueError("本问须做消融。先指定 protocol 及 ablation 运行编号，规划校准分割、逐例回执和组件开关。"
                         "登记时在 artifacts 中绑定回执及基线校准，事后补录不能通过。")
    plan = files.json(row["protocol"])
    if not isinstance(plan,dict) or plan.get("scope") not in ("slices","single_instance"):
        raise ValueError("消融协议须选择 slices 或 single_instance。")
    for key in ("component","diagnosis","rationale","challenger"):
        ev._string(plan.get(key),key)
    if plan["challenger"]!=row["reference_run"] or plan.get("minimum_gain")!=row["minimum_gain"]:
        raise ValueError("消融协议的强参照及改进门槛须对应设计。")
    ablation = ev._string(row.get("ablation"),"ablation")
    baseline = row.get("baseline_run",row["reference_run"])
    receipts = plan.get("receipts")
    expected = {baseline,row["reference_run"],row["candidate"],ablation}
    if "challenge" in plan:
        from . import competition
        if "arena" not in row:
            raise ValueError("控制试验须登记 arena 的参照层级、可用信息与预算。")
        competition.preflight(files,row,plan)
        expected.update(row["arena"]["levels"])
    if (ablation in (baseline,row["reference_run"],row["candidate"]) or not isinstance(receipts,dict)
            or set(receipts)!=expected or len(set(receipts.values()))!=len(expected)):
        raise ValueError("独立指定消融、基线、强参照、候选各自的运行回执。")
    for path in receipts.values():
        files.path(path)
    if plan["scope"]=="slices":
        files.path(plan["calibration"])
        groups = plan.get("slices")
        if not isinstance(groups,list) or len(set(groups))<2:
            raise ValueError("按留出顺序登记两个以上独立工况。")
    elif "slices" in plan or ("calibration" in plan and "challenge" not in plan):
        raise ValueError("单实例协议不使用校准和分组。")
    return plan


def _case_scores(v, rid, metric, lower):
    """Return case values and sign so positive differences always mean a gain."""
    if v.get("mode") == "aggregate":
        return v["values"][rid], -1 if lower else 1, metric
    predictions = v["predictions"][rid]
    errors = [float(p)-float(y) for p,y in zip(predictions,v["actual"])]
    if metric == "accuracy":
        return [int(e == 0) for e in errors], 1, "correct"
    if metric == "mae":
        return list(map(abs, errors)), -1, "absolute_error"
    return [e*e for e in errors], -1, "squared_error"


def diagnose(v, baseline, metric, lower):
    values, sign, unit = _case_scores(v, baseline, metric, lower)
    worst = min(range(len(values)), key=lambda i:sign*values[i])
    info = {"worst_case":v["test_ids"][worst], "unit":unit, "worst_value":values[worst]}
    if v.get("mode") != "aggregate" and metric != "accuracy":
        errors = [float(p)-float(y) for p,y in zip(v["predictions"][baseline],v["actual"])]
        bias = math.fsum(errors)/len(errors)
        info.update(bias=bias, worst_signed_error=errors[worst])
        if v.get("chronological") and len(errors) > 2:
            centered = [e-bias for e in errors]
            scale = max(map(abs, centered))
            if scale:
                normalized = [e/scale for e in centered]
                info["lag1_residual_acf"] = (math.fsum(a*b for a,b in zip(normalized,normalized[1:]))
                                             / math.fsum(a*a for a in normalized))
    return info


def baseline_diagnosis(files, p):
    from . import failure_modes
    ev._only(p, {"baseline","metric","lower_is_better","validation","probes"})
    baseline = ev._string(p["baseline"],"baseline")
    metric = ev._string(p["metric"],"metric").lower()
    lower = p["lower_is_better"]
    v = files.json(p["validation"])
    scores, info = ev._verify_values(v, metric, [baseline])
    if type(lower) is not bool or (info["mode"]=="heldout" and lower != (metric in {"mae","mse","rmse"})):
        raise ValueError("核对指标方向 lower_is_better。")
    screen=(failure_modes.scan(v,baseline,metric,lower,files.json(p["probes"]))
            if p.get("probes") else failure_modes.discover(v,baseline,metric,lower))
    return dict(ok=True,baseline=baseline,metric=metric,value=scores[baseline],validation=info,
                directions=screen,
                inputs=files.hashes,diagnosis=diagnose(v,baseline,metric,lower),
                scope="仅供校准诊断。用此样本调整方案后，改用独立未调参样本作最终比较。")


def paired(v, target, reference, metric, lower):
    left, sign, unit = _case_scores(v, target, metric, lower)
    right = _case_scores(v, reference, metric, lower)[0]
    gains = [sign*(a-b) for a,b in zip(left,right)]
    worst = min(range(len(gains)), key=gains.__getitem__)
    wins = sum(g>0 for g in gains)
    losses = sum(g<0 for g in gains)
    info = dict(wins=wins, losses=losses, ties=len(gains)-wins-losses,
                unit=unit, worst_case=v["test_ids"][worst], worst_gain=gains[worst])
    # For additive criteria, removing the largest gain is the worst deletion.
    # Computing the remaining sum directly avoids cancellation on a single outlier.
    if len(gains)>1 and v.get("reduction") not in ("min","max"):
        best = max(range(len(gains)), key=gains.__getitem__)
        remaining = math.fsum(g for i,g in enumerate(gains) if i!=best)
        info.update(largest_gain_case=v["test_ids"][best],
                    gain_survives_one_deletion=remaining>0)
    return info


def _uses_switch(source, component):
    """Check that a real control branch mentions the intervention, not just a comment."""
    try:
        tree = ast.parse(source)
    except (SyntaxError, ValueError):
        return False
    for node in ast.walk(tree):
        if not isinstance(node, (ast.If,ast.IfExp)):
            continue
        if ast.unparse(node.body) == ast.unparse(node.orelse):
            continue
        if isinstance(node,ast.If):
            # Printing a variant name or executing an empty branch is not a
            # model intervention. Opaque, side-effect-only branches need review.
            writes = (ast.Assign,ast.AugAssign,ast.AnnAssign,ast.Return,ast.Yield)
            if not any(isinstance(n,writes) for line in node.body+node.orelse for n in ast.walk(line)):
                continue
        if isinstance(node.test,ast.BoolOp) and any(
                isinstance(x,ast.Constant) and bool(x.value)==isinstance(node.test.op,ast.Or)
                for x in node.test.values):
            continue
        for ref in ast.walk(node.test):
            if isinstance(ref,ast.Name) and ref.id==component:
                return True
            if isinstance(ref,ast.Attribute) and ref.attr==component:
                return True
            if isinstance(ref,ast.Subscript) and isinstance(ref.slice,ast.Constant) and ref.slice.value==component:
                return True
            if (isinstance(ref,ast.Call) and isinstance(ref.func,ast.Attribute)
                    and ref.func.attr=="get" and ref.args and isinstance(ref.args[0],ast.Constant)
                    and ref.args[0].value==component):
                return True
    return False


def _recorded(files, path, trial):
    key = files.path(path).relative_to(files.ws).as_posix()
    recorded = {files.path(p).relative_to(files.ws).as_posix() for p in trial.get("artifacts",[])}
    if key not in recorded or files.read(key) != trial.get("dependency_sha256",{}).get(key):
        raise ValueError(f"{trial['run_id']} 的 {key} 须在 log 时登记到 artifacts，不能事后补录或替换。")
    return files.json(key)


def _receipt(files, path, trial, validation):
    rid = trial.get("run_alias",trial["run_id"])
    rec = _recorded(files,path,trial)
    if not isinstance(rec,dict) or rec.get("run_id") != rid:
        raise ValueError(f"{rid} 的回执编号不符。")
    values = validation["values" if validation.get("mode")=="aggregate" else "predictions"][rid]
    outputs = ev._series(rec.get("outputs"),len(values))
    if ev._sample_ids(rec.get("test_ids"),"test_ids") != ev._sample_ids(validation["test_ids"],"test_ids") or outputs != values:
        raise ValueError(f"{rid} 回执与验证集顺序或逐例输出不符。")
    if not isinstance(rec.get("config"),dict) or not isinstance(rec.get("conditions"),dict):
        raise ValueError(f"{rid} 缺少 config 或 conditions。")
    for field in ("budget","precision","information","constraints"):
        ev._string(rec["conditions"].get(field),f"{rid}.conditions.{field}")
    return rec


def _slices(validation, labels, runs, target, metric, lower):
    """Recompute the actual metric within each stratum, including nonlinear reductions."""
    if not isinstance(labels,list) or len(labels)!=len(validation["test_ids"]):
        raise ValueError("slices 必须按 test_ids 顺序为每条观测指定工况。")
    groups = {}
    for i,name in enumerate(labels):
        groups.setdefault(ev._string(name,"slice"),[]).append(i)
    if len(groups)<2:
        raise ValueError("分组检验需要两个以上实际工况。单一确定性算例请用 single_instance。")
    results = []
    aggregate = validation.get("mode")=="aggregate"
    values = "values" if aggregate else "predictions"
    for label,indices in groups.items():
        sub = dict(validation)
        sub["test_ids"] = [validation["test_ids"][i] for i in indices]
        sub[values] = {r:[validation[values][r][i] for i in indices] for r in runs}
        if not aggregate:
            sub["actual"] = [validation["actual"][i] for i in indices]
            if metric=="r2" and len(set(sub["actual"]))<2:
                results.append(dict(name=label,count=len(indices),error="组内真值恒定，R² 无定义。"))
                continue
        scores = ev._verify_values(sub,metric,runs)[0]
        gains = {r:(scores[target]-scores[r])*(-1 if lower else 1) for r in runs if r!=target}
        results.append(dict(name=label,count=len(indices),gains=gains))
    return results


def inspect(files, result, declaration, validation, ledger):
    """A positive arithmetic difference alone cannot establish independent contribution."""
    target = declaration["run_id"]
    ablation = declaration["ablation"]
    baseline = result["baseline"]
    metric = result["metric"].lower()
    lower = result["lower_is_better"]
    rows = result["runs"]
    def gain(r):
        return (rows[target]["value"]-rows[r]["value"])*(-1 if lower else 1)

    issues = []
    report = dict(declaration, gain_vs_ablation=gain(ablation), supported=False, status="unverified",
                  scope="comparison", issues=issues,
                  boundary="局限于所报条件及样本。仍须核查数据源、算法实现、参照竞争力及文献先例。")
    if "protocol" not in declaration:
        issues.append("缺少 protocol。只复算了数值增益，不能据此主张独立贡献。")
        return report
    design = files.json(declaration["protocol"])
    if not isinstance(design,dict):
        raise ValueError("protocol 应指向 JSON 对象。")
    ev._only(design, {"scope","component","challenger","diagnosis","calibration","rationale",
                      "minimum_gain","slices","receipts","challenge"})
    scope = design["scope"]
    if scope not in {"single_instance","slices"}:
        raise ValueError("scope 可取 single_instance 或 slices。")
    component = ev._string(design["component"],"component")
    challenger = ev._string(design["challenger"],"challenger")
    if (challenger not in rows or challenger==target or not rows[challenger]["constraints_ok"]
            or rows[challenger]["role"]=="ablation"):
        raise ValueError("challenger 需要已纳入比较的可行对照，不能是消融运行或目标自身。")
    margin = ev._number(design["minimum_gain"],"minimum_gain")
    if margin < 0:
        raise ValueError("最低实际增益不能为负。")
    report.update(scope=scope, component=component, challenger=challenger, minimum_gain=margin,
                  diagnosis=ev._string(design["diagnosis"],"diagnosis"),
                  rationale=ev._string(design["rationale"],"rationale"))
    runs = list(dict.fromkeys([baseline,challenger,target,ablation]))
    if "challenge" in design:
        if not result.get("revision"):
            raise ValueError("仅冻结后的设计可以主张受控机制贡献。")
        runs=list(rows)
    if not isinstance(design["receipts"],dict) or set(design["receipts"])!=set(runs):
        raise ValueError("receipts 应逐项对应基线、竞争对照、被检验方法及消融运行。")
    logs = {r:_receipt(files,design["receipts"][r],ledger[r],validation) for r in runs}
    for r, log in logs.items():
        if log["conditions"] != logs[target]["conditions"]:
            raise ValueError(f"{r} 的信息、约束、预算或求解精度不同，不能主张同条件增益。")
        if ledger[r].get("seed") != ledger[target].get("seed"):
            raise ValueError(f"{r} 随机种子不一致。按相同情景配对并重新验证。")
    modified = logs[target]["config"]
    disabled = logs[ablation]["config"]
    if (modified.get(component) is not True or disabled.get(component) is not False
            or ev._digest({**disabled,component:True})!=ev._digest(modified)):
        raise ValueError("消融配置必须只关闭所声明的单一布尔组件，其他参数保持不变。")
    script = ledger[target]["code_file"]
    if files.read(script) != files.read(ledger[ablation]["code_file"]):
        raise ValueError("消融须与被测方法使用同一版本的实现。")
    if not (script.endswith(".py") and _uses_switch(files.read(script,text=True),component)):
        issues.append("未在 Python 求解脚本中识别差异开关的实际控制分支，请人工复核。")
    for r in dict.fromkeys((baseline,challenger)):
        if files.read(ledger[r]["code_file"])==files.read(script) and logs[r]["config"]==modified:
            raise ValueError(f"{r} 与新方法使用相同代码和配置，仅修改名称无法证明方法不同。")
    if challenger != baseline and logs[baseline]["outputs"] == logs[challenger]["outputs"]:
        issues.append("竞争对照与原基线的逐例输出完全相同，请核查方法差异。")
    if scope == "single_instance":
        if (validation.get("mode")!="aggregate" or len(validation["test_ids"])!=1
                or "slices" in design or ("calibration" in design and "challenge" not in design)):
            raise ValueError("单算例必须对应唯一的 aggregate 结果，不混用场景切片或校准集。")
        report["boundary"] = "仅证明所给算例中的数值贡献。不能推出跨场景稳定、普遍优越、最优性或首创性。"
    else:
        calibration = _recorded(files,design["calibration"],ledger[baseline])
        ev._verify_values(calibration,metric,[baseline])
        if (calibration.get("mode","heldout") != validation.get("mode","heldout")
                or calibration.get("reduction") != validation.get("reduction")):
            raise ValueError("校准集与最终评估应使用相同评价口径。")
        if set(map(str,calibration["test_ids"])).intersection(map(str,validation["test_ids"])):
            raise ValueError("基线诊断用过的校准样本不能复用为最终测试样本。")
        if validation.get("chronological"):
            if (not calibration.get("chronological")
                    or type(calibration["test_ids"][-1]) is not type(validation["test_ids"][0])
                    or calibration["test_ids"][-1] >= validation["test_ids"][0]):
                raise ValueError("时序校准应先于最终留出集。")
        report["calibration_diagnosis"] = diagnose(calibration,baseline,metric,lower)
        groups = _slices(validation,design["slices"],runs,target,metric,lower)
        report["slices"] = groups
        if any("error" in group or min(group["gains"].values())<=0 for group in groups):
            issues.append("至少一个工况未显示独立增益或指标无定义。报告不利条件，限制适用范围。")
        if any(group["count"]<2 for group in groups):
            issues.append("存在单样本工况，无法区分个例与工况差异。")
    refs = [r for r in runs if r!=target]
    report["paired"] = {r:paired(validation,target,r,metric,lower) for r in refs}
    report["gains"] = {r:gain(r) for r in refs}
    if any(item.get("gain_survives_one_deletion") is False for item in report["paired"].values()):
        issues.append("去掉最有利样本后增益消失，不能认定稳定改进。")
    if any(gain(r)<margin and not math.isclose(gain(r),margin,rel_tol=1e-12) for r in refs):
        issues.append("增益未达到事先声明的实际意义阈值。")
    if result["winner"] not in runs:
        issues.append("另有可行方案达到或超过待检验方法。请核对更强参照及其比较条件。")
    if any(gain(r)<=0 for r in refs):
        issues.append("至少一个参照的指标不劣于被检验方案。")
        report["status"] = "contradicted"
    elif issues:
        report["status"] = "limited"
    else:
        report.update(status="supported", supported=True)
    return report

"""Preregister model alternatives, opportunities and counterfactual controls.

Test outputs are never an input of preflight(). Replays read finite arrays and
the bundled operator vocabulary only. Work counters are analyst receipts, not
trusted monitoring of processes, outside experiments, or preregistration time.
"""
from __future__ import annotations

import math

from . import evidence as ev, failure_modes, laboratory, sample_stability


def guide():
    return dict(
        arena=dict(levels={"simple":"M0","parent":"M1","revised":"M2"},manifest="design/clock.json",
                   budget=dict(attempts=5,seconds=60,workers=1)),
        levels={"M0":"透明参照","M1":"经典强参照","M2":"缺陷定向修改","M3":"经对照的机制或组合候选"},
        challenge=dict(probes="design/probes.json",probe=0,mechanism="由响应方程中的交互项估计修正。",
                       identification="给定父模型后，两个驱动独立改变，核增量列秩。",
                       complexity="新增一个尺度系数，另计校准与求值开销。",boundary="只在两个驱动的共同观测域内讨论。",
                       dev_inputs="design/development.json",controls="results/component.json",
                       link="additive",terms=[dict(kind="product",feature="u",other="v")],
                       moved=["u"],seed=7,replicates=39),
        paths="比较要写 qN.arena。无消融时回执路径放在 arena.receipts。做消融时沿用 protocol.receipts，在协议增加 challenge。",
        work="回执写 work 的 available、used、parameters、attempts 和 selected。次数、秒和并发按相同上限，失败也计入。",
        sampling="manifest 可附 sampling_units，含训练、留出逐行组标 train、test，划分依据 basis 和逐组删除是否须达标 require_stability。与组内可交换的 blocks 区分。",
        scope="初步观察和单算例可如实报告。独立机制增益需可复算退化、消融、预算和信息打乱。未支持即保留强对照。")


def _positive_int(x, name, zero=False):
    if type(x) is not int or (x<0 if zero else x<=0):
        raise ValueError(f"{name} 计数无效。")
    return x


def _clock(raw):
    ev._only(raw,{"train_ids","test_ids","train_released","decision","available_at","blocks","chronological","sampling_units"})
    sample_stability.check_units(raw)
    train=ev._sample_ids(raw["train_ids"],"train_ids")
    test=ev._sample_ids(raw["test_ids"],"test_ids")
    if set(train).intersection(test):
        raise ValueError("开发与最终评估有重复编号。")
    n=len(test)
    if type(raw["chronological"]) is not bool:
        raise ValueError("显式说明是否按时间检验。")
    t=ev._series(raw["decision"],n)
    y=ev._series(raw["train_released"],len(train))
    if max(y)>min(t) or (raw["chronological"] and any(a>b for a,b in zip(t,t[1:]))):
        raise ValueError("训练标签在决策前尚未发布，或决策时刻未排序。")
    features=raw["available_at"]
    if (not isinstance(features,dict) or not features or
            any(ev._string(k,"feature")!=k for k in features)):
        raise ValueError("按输入列登记各例最晚可得时刻。")
    for k,v in features.items():
        if any(a>b for a,b in zip(ev._series(v,n),t)):
            raise ValueError(f"{k} 含未来信息。")
    if (not isinstance(raw["blocks"],list) or len(raw["blocks"])!=n
            or any(ev._string(label,"block")!=label for label in raw["blocks"])):
        raise ValueError("逐例明确允许交换信息的区组。")
    return raw


def _roles(cfg,row,protocol):
    levels=cfg["levels"]
    if not isinstance(levels,dict) or len(levels)<2:
        raise ValueError("列出参加本次比较的全部正式运行及层级。")
    for run,level in levels.items():
        if run!=ev._string(run,"run") or level not in ("M0","M1","M2","M3"):
            raise ValueError("按需选用 M0 到 M3，消融不得列作正式候选。")
    parent,target=row["reference_run"],row["candidate"]
    base=row.get("baseline_run",parent)
    if (levels.get(base) not in ("M0","M1") or parent not in levels or target not in levels
            or levels[target]=="M0" or levels[parent]>levels[target]
            or all(x!="M1" for x in levels.values())):
        raise ValueError("至少明确一项 M1 强参照或经典方法。M0、M2、M3 按需纳入。")
    if base==target or any(k!=target and (v=="M3" or v>levels[target]) for k,v in levels.items()):
        raise ValueError("待检方法不能是基线。M3 作为唯一待检机制，其他对手不超过待检层级。")
    if protocol:
        if levels[parent]=="M0" or levels[parent]>=levels[target] or levels[target] not in ("M2","M3"):
            raise ValueError("新机制须与预先确定的 M1 或 M2 父模型比试。")
        if row["ablation"] in levels or "receipts" in cfg:
            raise ValueError("独立消融只在 protocol.receipts 中登记。")
        receipts=protocol["receipts"]
        keys={*levels,row["ablation"]}
    else:
        if "M3" in levels.values():
            raise ValueError("M3 需要独立组件和四项对照。普通对比以 M1 或 M2 记录。")
        receipts=cfg["receipts"]
        keys=set(levels)
    if not isinstance(receipts,dict) or set(receipts)!=keys:
        raise ValueError("回执应覆盖全部实测方法和指定的独立消融。")
    return receipts


def _challenge(files,row,protocol,clock):
    from .inquiry import _text
    c=protocol.get("challenge")
    if not isinstance(c,dict):
        raise ValueError("在消融协议中写入 challenge。先用开发数据诊断父模型。")
    ev._only(c,{"mechanism","identification","complexity","boundary","probes","probe","dev_inputs",
                "controls","signal_id","moved","seed","replicates","link","terms","fixed","atol","rtol"})
    notes={k:_text(c,k) for k in ("mechanism","identification","complexity","boundary")}
    if len(set(notes.values()))!=4:
        raise ValueError("分别说明数学依据、可辨识性、代价和失效边界。")
    if type(c.get("seed")) is not int or _positive_int(c["replicates"],"replicates")>499:
        raise ValueError("指定整数种子和 1–499 次置换。")
    files.path(c["controls"])
    if "signal_id" in c and (not isinstance(c["signal_id"],str) or len(c["signal_id"])!=64
            or any(ch not in "0123456789abcdef" for ch in c["signal_id"])):
        raise ValueError("signal_id 必须是冻结输入向量的 SHA-256。")
    if any(not 0<=ev._number(c.get(k,0),k)<=limit for k,limit in (("rtol",1e-5),("atol",1e-7))):
        raise ValueError("请先换算尺度，再声明足够严格的数值容差。")
    parent=row["reference_run"]
    if not protocol.get("calibration"):
        raise ValueError("需要冻结独立开发段的强对照失败记录，即使最终只评价一个实例。")
    dev=files.json(protocol["calibration"])
    expected=set(row["arena"]["levels"])-{row["candidate"]}
    source=dev["values" if dev.get("mode")=="aggregate" else "predictions"]
    if expected-set(source):
        raise ValueError("缺少一项已登记竞争参照的开发段输出。")
    lower=row["lower_is_better"]
    metric=row["metric"].lower()
    values,info=ev._verify_values(dev,metric,list(source))
    if info["mode"]=="heldout" and lower!=(metric in {"mae","mse","rmse"}):
        raise ValueError("开发段指标与优化方向相反。")
    if set(source)-expected and c["link"]!="external":
        raise ValueError("校准遗漏了参照，或新增机制预先使用了校准后的候选结果。")
    all_dev=set(map(str,dev.get("train_ids",[])+dev["test_ids"]))
    target_ids=set(map(str,clock["test_ids"]))
    if all_dev&target_ids or not all_dev.issubset(set(map(str,clock["train_ids"]))):
        raise ValueError("开发探针或原训练行与最终样本重合，或未纳入可用信息记录。")
    if (dev.get("chronological",False)!=clock["chronological"] or clock["chronological"] and
            (type(dev["test_ids"][-1])!=type(clock["test_ids"][0]) or dev["test_ids"][-1]>=clock["test_ids"][0])):
        raise ValueError("校准集须先于同口径时间留出。")
    strongest=(min if lower else max)(sorted(expected),key=values.get)
    if not math.isclose(values[strongest],values[parent],rel_tol=1e-10,abs_tol=1e-12):
        raise ValueError("还有开发段更强的对照，不能避开它来选父模型。")
    probes=files.json(c["probes"])
    scan=failure_modes.scan(dev,parent,metric,lower,probes)
    index=_positive_int(c["probe"],"probe",zero=True)
    if index not in scan["explore"]:
        raise ValueError("所选缺陷未达到开发诊断条件。保留原方法，或登记有依据的其他机制。")
    moved=ev._names(c["moved"],"moved")
    if not moved or set(moved)-set(clock["available_at"]):
        raise ValueError("打乱的须为实际可得的新增信息。")
    earliest={}
    for key,t in zip(clock["blocks"],clock["decision"]):
        earliest[key]=min(earliest.get(key,t),t)
    for k in moved:
        if any(time>earliest[block] for time,block in zip(clock["available_at"][k],clock["blocks"])):
            raise ValueError("组内打乱会将信息送回发布日期之前，重新划分可交换组。")
    if c["link"]=="external":
        if any(k in c for k in ("terms","fixed","dev_inputs")):
            raise ValueError("外部求解器逐例回放与内置嵌套公式不能混用。")
        model=None
        trace=None
    else:
        if info["mode"]!="heldout" or metric=="accuracy":
            raise ValueError("内置增量公式限连续响应，其他求解器可用 external 回执。")
        mod=laboratory._load("mechanism_trial")
        fields=set(mod.features(c["terms"]))
        if not set(moved)<=fields<=set(clock["available_at"]):
            raise ValueError("公式、可用信息和扰动列不对应。")
        signal=files.json(c["dev_inputs"])
        ev._only(signal,{"test_ids","signals"})
        if signal["test_ids"]!=dev["test_ids"] or set(signal["signals"])!=fields:
            raise ValueError("开发信号必须与已登记编号和增量公式一致。")
        model=mod.calibrate(c["terms"],c["link"],signal["signals"],source[parent],dev["actual"],fixed=c.get("fixed"))
        trace=failure_modes.trace_component(probes["items"][index],signal["signals"],c["terms"],moved)
        # Do not duplicate raw per-person predictions in model-facing decisions.
        model.pop("predictions")
    return dict(calibration=values,diagnosed_run=parent,defect=scan["probes"][index],linkage=trace,
                probes=scan["probes"],mechanism=model,**{k:v for k,v in notes.items() if k!="mechanism"},
                mathematics=notes["mechanism"])


def preflight(files,row,protocol=None):
    cfg=row["arena"]
    if not isinstance(cfg,dict):
        raise ValueError("arena 须登记参赛层级、预算与时点表。")
    ev._only(cfg,{"manifest","levels","budget","receipts"})
    limits=cfg["budget"]
    ev._only(limits,{"seconds","attempts","workers"})
    for k in ("attempts","workers"):
        _positive_int(limits[k],k)
    if ev._number(limits["seconds"],"seconds")<=0:
        raise ValueError("声明每一模型相同的正时间上限。")
    clock=_clock(files.json(cfg["manifest"]))
    receipts=_roles(cfg,row,protocol)
    paths=[files.path(p) for p in receipts.values()]
    if protocol:
        paths.append(files.path(protocol["challenge"]["controls"]))
    if len(set(paths))!=len(paths):
        raise ValueError("每次运行及干预试验都要使用独立回执。")
    result=dict(budget=limits,levels=cfg["levels"],clock=clock)
    if protocol:
        result["development"]=_challenge(files,row,protocol,clock)
    return result

def _work(rec, trial, spec):
    clock,limits=spec["clock"],spec["budget"]
    work=rec["work"]
    ev._only(work,{"train_ids","available","used","parameters","attempts","selected"})
    if (work["train_ids"]!=clock["train_ids"] or rec["test_ids"]!=clock["test_ids"]
            or set(ev._names(work["available"],"available"))!=set(clock["available_at"])
            or set(ev._names(work["used"],"used"))-set(work["available"])):
        raise ValueError("回执中的训练或评价样本、可见信息与登记不一致。")
    size=_positive_int(work["parameters"],"parameters",zero=True)
    attempts=work["attempts"]
    selected=_positive_int(work["selected"],"selected",zero=True)
    if not isinstance(attempts,list) or not 0<=selected<len(attempts):
        raise ValueError("列出全部搜索、重试与选用的运行下标。")
    spent=[]
    for item in attempts:
        ev._only(item,{"config","seconds","workers","status","exit"})
        seconds=ev._number(item["seconds"],"seconds")
        workers=_positive_int(item["workers"],"workers")
        if not isinstance(item["config"],dict) or item["status"] not in ("ok","failed","skipped"):
            raise ValueError("每次尝试记录配置和退出状态。")
        ev._string(item["exit"],"exit")
        if seconds<0 or (item["status"]=="skipped" and seconds!=0):
            raise ValueError("检查运行耗时和未执行项。")
        if item["status"]!="skipped":
            spent.append((seconds,workers))
    winner=attempts[selected]
    if winner["status"]!="ok" or ev._digest(winner["config"])!=ev._digest(rec["config"]):
        raise ValueError("最终输出必须对应一次成功且配置相符的真实运行。")
    elapsed=math.fsum(s for s,w in spent)
    runtime=ev._number(trial["runtime_sec"],"runtime_sec")
    if runtime<0 or not math.isclose(elapsed,runtime,rel_tol=1e-7,abs_tol=5.1e-5):
        raise ValueError("台账 runtime_sec 与尝试累计耗时不符。并发作业按批计时，批内合计并发数。")
    peak=max(w for s,w in spent)
    return dict(attempts=len(spent),failed=sum(a["status"]=="failed" for a in attempts),
                skipped=len(attempts)-len(spent),seconds=elapsed,workers=peak,parameters=size,
                in_budget=(len(spent)<=limits["attempts"] and elapsed<=limits["seconds"] and peak<=limits["workers"]))


def _equal(x,y,defn):
    return len(x)==len(y) and all(math.isclose(a,b,abs_tol=defn.get("atol",1e-10),
                                              rel_tol=defn.get("rtol",1e-9)) for a,b in zip(x,y))


def _measure(validation,outputs,metric):
    value="values" if validation.get("mode")=="aggregate" else "predictions"
    v=dict(validation,**{value:{"trial":outputs}})
    return ev._verify_values(v,metric,["trial"])[0]["trial"]


def _external(mod,c,clock,raw,signals,n):
    """Check the limited evidence of a separately implemented intervention.

    Unlike the built-in basis, externally recorded solver values cannot be
    derived from the input vectors here. Never report independent replay.
    """
    expected=[]
    for order in mod.assignments(clock["blocks"],c["seed"],c["replicates"]):
        changed=mod.mask_inputs(signals,c["moved"],order)
        if any(changed[k]!=signals[k] for k in c["moved"]):
            expected.append(order)
    if not isinstance(raw["path"],list) or len(raw["path"])!=4:
        raise ValueError("记录四个强度上的完整求解结果。")
    for row,s in zip(raw["path"],[1.,.5,.25,0.]):
        if ev._number(row["strength"],"strength")!=s:
            raise ValueError("外部回放的嵌套强度不同。")
        ev._series(row["outputs"],n)
    if not isinstance(raw["shuffles"],list) or len(raw["shuffles"])!=len(expected):
        raise ValueError("不能只交有利的置换结果。")
    for row,order in zip(raw["shuffles"],expected):
        if ev._digest(row["order"])!=ev._digest(order):
            raise ValueError("打乱顺序与冻结的种子、分组不一致。")
        ev._series(row["outputs"],n)
    return raw


def _controls(files, protocol, spec, target, parent, ablation, logs, ledger, validation, result):
    from .innovation import _recorded
    clock,dev=spec["clock"],spec["development"]
    c=protocol["challenge"]
    model=dev["mechanism"]
    raw=_recorded(files,c["controls"],ledger[target])
    ev._only(raw,{"test_ids","signals"} if model else {"test_ids","signals","path","shuffles"})
    if raw["test_ids"]!=clock["test_ids"]:
        raise ValueError("回放数据顺序与预定评估编号不同。")
    signals=raw["signals"]
    mod=laboratory._load("mechanism_trial")
    keys=set(mod.features(c["terms"])) if model else set(c["moved"])
    if set(signals)!=keys or not keys<=set(logs[target]["work"]["used"]):
        raise ValueError("干预列与声明的新增信息、实际使用列不符。")
    n=len(clock["test_ids"])
    if n*c["replicates"]>2000000:
        raise ValueError("请控制置换组合规模。")
    for xs in signals.values():
        ev._series(xs,n)
    frozen=mod.signal_id(clock["test_ids"],signals)
    if "signal_id" in c and frozen!=c["signal_id"]:
        raise ValueError("干预信号与预登记的留出向量不一致。")
    parent_y=logs[parent]["outputs"]
    if model:
        runs=mod.replay(model,signals,parent_y,blocks=clock["blocks"],moved=c["moved"],
                        seed=c["seed"],count=c["replicates"])
    else:
        runs=_external(mod,c,clock,raw,signals,n)
    metric=result["metric"].lower()
    sign=-1 if result["lower_is_better"] else 1
    score=result["runs"][target]["value"]
    path=[dict(strength=r["strength"],score=_measure(validation,r["outputs"],metric),
               max_to_parent=max(abs(x-y) for x,y in zip(parent_y,r["outputs"]))) for r in runs["path"]]
    if not _equal(runs["path"][0]["outputs"],logs[target]["outputs"],c):
        raise ValueError("申报的新增项无法在留出输入上重现候选结果。")
    errors=[]
    if "signal_id" not in c:
        errors.append("未在比较前独立封存新增信号，不能排除按结果回填输入。")
    endpoint=_equal(runs["path"][-1]["outputs"],parent_y,c)
    if not endpoint or any(v["max_to_parent"]>u["max_to_parent"]+c.get("atol",1e-10)
                           for u,v in zip(path,path[1:])):
        errors.append("退化试验未能退回已登记父模型，不能把差异归给单一机制。")
        endpoint=False
    isolated=_equal(logs[ablation]["outputs"],parent_y,c)
    if not isolated:
        errors.append("关闭组件后仍不能重现父模型，请拆分其他变化项。")
    null=[_measure(validation,trial["outputs"],metric) for trial in runs["shuffles"]]
    better=sum((v-score)*sign>=0 for v in null)
    if not null:
        errors.append("没有改变新增信息的合格置换。本次不支持独立增益判断。")
    elif better:
        errors.append("存在不劣于实测对齐的打乱结果。检查新增信息的真实作用。")
    if not model:
        errors.append("外部求解器只核对原始回执和置换次序，仍需独立复现机制输出。")
    return dict(path=path,signal_id=frozen,committed="signal_id" in c,recovers_parent=endpoint,ablation_recovers_parent=isolated,
                shuffles=len(null),shuffled_scores=null,no_worse=better,independent_replay=model is not None,
                mean_advantage=sign*(score-math.fsum(null)/len(null)) if null else None,
                issues=errors,scope="信息打乱只作压力试验。区组可交换性要另证，不能用置换次数代替样本量。")


def assess(files,row,validation,result,ledger):
    """Reconcile the signed design, separate effort receipts and trial vector."""
    from .innovation import _receipt
    protocol=files.json(row["protocol"]) if row.get("protocol") else None
    spec=preflight(files,row,protocol)
    target,parent=row["candidate"],row["reference_run"]
    clock,levels=spec["clock"],spec["levels"]
    receipts=protocol["receipts"] if protocol else row["arena"]["receipts"]
    if set(result["runs"])!=set(receipts) or result["baseline"]!=row.get("baseline_run",parent):
        raise ValueError("未按登记层级覆盖全部运行，或基线已被替换。")
    if (clock["test_ids"]!=validation["test_ids"] or
            validation.get("mode","heldout")=="heldout" and
            (validation["train_ids"]!=clock["train_ids"]
             or validation.get("chronological",False)!=clock["chronological"])):
        raise ValueError("比较数据与已冻结的训练、评估顺序不同。")
    logs={rid:_receipt(files,path,ledger[rid],validation) for rid,path in receipts.items()}
    effort={}
    for rid,rec in logs.items():
        if rid in levels and result["runs"][rid]["role"]=="ablation":
            raise ValueError("正式比较不能把已登记的参照降级成消融。")
        if ledger[rid]["seed"]!=ledger[target]["seed"] or rec["conditions"]!=logs[target]["conditions"]:
            raise ValueError("各方案须按相同的种子、信息、预算、约束和精度进行比较。")
        for k in ("information","budget","constraints"):
            if rec["conditions"][k]!=result["contract"][k]:
                raise ValueError("运行回执与评价契约不一致。")
        effort[rid]=_work(rec,ledger[rid],spec)
    over=[rid for rid,work in effort.items() if not work["in_budget"]]
    issues=["运行超出预定共同预算 "+", ".join(over)] if over else []
    parent_cost=effort[parent]
    report=dict(levels=levels,effort=effort,budget=spec["budget"],within_budget=not over,issues=issues,
                source="按登记回执复算，无法排除未登记的先行试验。")
    direction=1 if result["lower_is_better"] else -1
    valid=[r for r in levels if result["runs"][r]["constraints_ok"] and effort[r]["in_budget"]]
    def rank(k):
        return direction*result["runs"][k]["value"],levels[k],effort[k]["parameters"],k
    rivals=[r for r in valid if r!=target]
    influence=sample_stability.influence(clock,validation,result["metric"].lower(),result["lower_is_better"],
                                         target,rivals,row["minimum_gain"])
    report["influence"]=influence
    if influence["required"] and not influence["stable"]:
        issues.append("未满足预先约定的逐单元删除门槛，或删除后指标未定义。")
    elif protocol and (influence.get("tied_or_lost") or influence.get("undefined")):
        issues.append("删除一个评价单元就会改变结论或使指标无定义。不能声称独立稳健增益。")
    if protocol:
        ctrl=_controls(files,protocol,spec,target,parent,row["ablation"],logs,ledger,validation,result)
        issues.extend(ctrl["issues"])
        innovation=result["innovation"]
        if (innovation["run_id"]!=target or innovation["challenger"]!=parent
                or innovation["change"]!=row["change"] or innovation["minimum_gain"]!=row["minimum_gain"]):
            raise ValueError("贡献说明或待检验机制与登记设计不同。")
        dev=spec["development"]
        growth={k:effort[target][k]-parent_cost[k] for k in ("parameters","seconds","attempts")}
        changes=dict(defect=protocol["diagnosis"],measurement=dev["defect"],mathematics=dev["mathematics"],
                     identification=dev["identification"],net_gain=innovation["gains"][parent],
                     cost=dict(reason=dev["complexity"],change=growth),boundary=dev["boundary"])
        if issues:
            innovation["issues"].extend(issues)
            innovation["supported"]=False
            if innovation["status"]=="supported":
                innovation["status"]="limited"
        report.update(controls=ctrl,contribution=changes,development=dev)
    best=min(rivals,key=rank) if rivals else None
    margin=(direction*(result["runs"][best]["value"]-result["runs"][target]["value"])
            if best else None)
    granted=bool(best and target in valid and not issues and margin>0
                 and (margin>=row["minimum_gain"] or math.isclose(margin,row["minimum_gain"],rel_tol=1e-12))
                 and (not protocol or result["innovation"]["supported"]))
    if not best:
        issues.append("没有可行且满足预算的正式对照。")
    elif margin<=0 or (margin<row["minimum_gain"] and not math.isclose(margin,row["minimum_gain"],rel_tol=1e-12)):
        issues.append("与可行的最强参照相比未取得预设净增益。")
    report.update(granted=granted,leader=result["winner"],eligible_rival=best,selected=target if granted else best,
                  margin_vs_strongest=margin)
    if not granted:
        report["advice"]="保留可行且未超预算的较强参照。若参照也不合格，则不选定新模型。呈报所有失败和边界。"
    return report

def log_check(files,row,rid,role,artifacts,elapsed):
    protocol=files.json(row["protocol"]) if row.get("protocol") else None
    spec=preflight(files,row,protocol)
    receipts=(protocol or row["arena"])["receipts"]
    if rid not in receipts:
        raise ValueError("未预先登记的参赛运行，修订设计后再开始新的比较。")
    ablation=row.get("ablation")
    if ((role=="ablation")!=(rid==ablation) or
            (role=="baseline")!=(rid==row.get("baseline_run",row["reference_run"]))):
        raise ValueError("运行角色与已登记的层级及消融分工不一致。")
    need={receipts[rid]}
    if protocol and rid==row["candidate"]:
        need.add(protocol["challenge"]["controls"])
    if need-set(artifacts) or any(not files.path(p).is_file() for p in need):
        raise ValueError(f"运行时必须绑定回执和干预材料 {sorted(need)}。")
    rec=files.json(receipts[rid])
    if rec.get("run_id")!=rid:
        raise ValueError("回执标识与本次运行不一致。")
    _work(rec,dict(runtime_sec=elapsed),spec)


def decision(files,row,sub,revision):
    """A numerical leader is not necessarily the supported model."""
    from . import design
    records=ev._store(files.ws)
    key=row["comparison"]
    if key not in records or key in ev._audit(files.ws,records,[key],[])["stale"]:
        raise ValueError("竞争证据尚未登记或已经失效。先核验 compare。")
    entry=records[key]
    if entry.get("kind")!="comparison" or entry["details"].get("revision")!=revision:
        raise ValueError("须提交本题当前设计版本的竞争证据。")
    linked={x["kind"] for x in row["checks"].values()}&{"baseline_arena","model_discovery"}
    verdict=design.comparison_decision(files,row,sub,records,bool(row.get("protocol")),linked)
    return verdict,entry["digest"]


def selection(files,row,entries,sub,revision,rid):
    verdict,digest=decision(files,row,sub,revision)
    target=next((r for r in entries if r["run_id"]==rid and r["subproblem"]==sub
                 and r.get("revision")==revision),None)
    if not target or target.get("run_alias",rid)!=verdict["selected"]:
        raise ValueError("与已核验结果不符。当前可保留的方案 "+str(verdict["selected"]))
    return dict(selected_from=rid,selection_evidence=row["comparison"],selection_digest=digest)

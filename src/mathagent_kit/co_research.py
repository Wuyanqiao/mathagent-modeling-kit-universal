"""Per-question investigation, reviewed proposals and versioned transfers."""
from __future__ import annotations

import csv
import math
from pathlib import Path
import re
import statistics

from .execution_checks import local, read_json, fingerprint
from .execution_policy import digest

PREFIXES=("micro_eda.", "proposal_card.", "solve_and_plot.", "result_critique.", "write_question.")
PHASES={
    "micro_eda":("data","micro_eda.json","核对前问输出与单位。用 probe 检查本问可用的开发样本，解释缺失、偏差和模型选择。"),
    "proposal_card":("modeling","proposal.json","给出推导、前提、参照、可推翻预期的检验、求解路径和图表计划。交用户确认后再编写本问求解代码。"),
    "solve_and_plot":("solver",None,"依照已批准方案实算。保留实际代码、带单位的结果与原图，提供可供后问使用的参数和输出。"),
    "result_critique":("verifier","critique.json","从真实结果核对指标、异常和已渲染的图。需要改动时调用 revise，最多两次。"),
    "write_question":("writer","draft.md","仅对已审查的最终结果撰写本问方法、证据与适用条件。"),
}


def build(add, dag, deps, a, *, paper, theory):
    ends=[]
    for raw, prior in dag.items():
        sub=question(raw)
        parents=[question(p) for p in prior]
        chain=deps+["result_critique."+p for p in parents]
        for phase,(role,filename,instruction) in PHASES.items():
            if phase=="write_question" and not paper:
                break
            key=f"{phase}.{sub}"
            outputs=([f"research/{sub}/{filename}"] if filename else
                     [f"results/{sub}.json", f"handoff_{sub}.json"])
            settings=dict(subject=sub, parents=parents, theory=theory,
                          plan=a.get("subproblem_plans",{}).get(sub,{}))
            add(key, role, chain, outputs, instruction, settings=settings,confirm=phase=="proposal_card")
            chain=[key]
        ends.extend(chain)
    return ends


def question(value):
    sub=str(value).casefold()
    if sub.isdigit():
        sub="q"+sub
    if not re.fullmatch("q[1-9][0-9]{0,4}",sub):
        raise ValueError("共创模式需要 q1、q2 等分问编号。")
    return sub


def _number(x):
    return type(x) in (int,float) and math.isfinite(x)


def _text(data, key, n=6):
    value=data.get(key)
    if not isinstance(value,str) or len(value.strip())<n or len(value)>4000 or value.strip().casefold() in {
            "todo","pending","待完成","尚未填写","placeholder","unknown","to be determined"}:
        raise ValueError(f"请具体填写 {key}。")
    return value.strip()


def _match(value, expected, message):
    if digest(value)!=digest(expected):
        raise ValueError(message)


def _columns(source, config):
    names=config.get("columns")
    if (not isinstance(names,list) or not 1<=len(names)<=32 or
            any(not isinstance(s,str) or not s for s in names) or len(names)!=len(set(names))):
        raise ValueError("请给出不重复的开发集变量名。")
    split=config.get("split")
    if split:
        if (not isinstance(split,dict) or not isinstance(split.get("column"),str)
                or not isinstance(split.get("development"),list) or not split["development"]
                or not all(isinstance(v,str) and v.strip() and
                           not re.search("(?i)test|hold.?out|final|留出|测试|终评", v) for v in split["development"])):
            raise ValueError("split 仅允许明确指定开发集标签，不能使用最终留出。")
    elif config.get("development_only") is not True:
        raise ValueError("请指定 split 或确认输入已单独划出开发集。")
    if source.suffix.casefold() not in (".csv",".tsv"):
        raise ValueError("自动微探查支持 CSV/TSV。其他数据需先保存经授权的开发集切片。")
    with source.open("r",encoding="utf-8-sig",newline="") as f:
        reader=csv.reader(f,delimiter="\t" if source.suffix.casefold()==".tsv" else ",",strict=True)
        header=next(reader,[])
        if not header or len(header)!=len(set(header)) or not set(names)<=set(header):
            raise ValueError("字段缺失或重复。")
        reserved = {"split", "partition", "sample_split", "fold_role", "数据分区", "样本集"}
        known_split = [h for h in header if h.strip().casefold() in reserved]
        if known_split and (not split or split["column"] not in known_split):
            raise ValueError("发现显式样本分区，须按其开发标签筛选。")
        ids=[header.index(name) for name in names]
        split_id=header.index(split["column"]) if split else None
        for row in reader:
            if len(row)!=len(header):
                raise ValueError("文件中列数不一致。")
            if split and row[split_id] not in split["development"]:
                continue
            if any(re.search(r"(?i)test|hold.?out|final|留出|测试|终评", row[header.index(col)]) for col in known_split):
                raise ValueError("发现最终评估标签，已停止微探查。")
            yield [row[j].strip() for j in ids]


def probe(ws, settings, config):
    """No target-dependent search. Return only summaries for explicitly available rows."""
    if not isinstance(config,dict):
        raise ValueError("需要 input.path、columns 和 split 或 development_only。")
    name=config.get("path")
    path=local(ws,name)
    if not name.startswith(("data/","user_data/","results/")) or re.search(
            r"(?:^|[/_.-])(?:test|holdout|final|留出|测试)(?:$|[/_.-])",name,re.I):
        raise ValueError("需要分离的本地开发数据。")
    if name.startswith("results/") and not any(name in _handoff(ws,p)["files"] for p in settings["parents"]):
        raise ValueError("前问输出尚未在交接单中授权。")
    before=fingerprint(path)
    columns=config.get("columns",[])
    if not isinstance(columns,list):
        raise ValueError("columns 应为列名列表。")
    values=[[] for _ in columns]
    n=0
    try:
        for row in _columns(path,config):
            n+=1
            if n*len(columns)>5_000_000:
                raise ValueError("请先指定可重现的开发集切片。")
            for group,raw in zip(values,row):
                if raw.casefold() not in {"","na","n/a","nan","null","none","?"}:
                    group.append(raw)
    except csv.Error as e:
        raise ValueError("微探查表格格式错误。") from e
    if not n or fingerprint(path)!=before:
        raise ValueError("无适用开发样本或输入已变化。")
    result={}
    for name_,group in zip(columns,values):
        sizes=sorted(_frequencies(group),reverse=True)
        row=dict(missing=n-len(group),distinct=len(sizes),dominant_count=max(sizes,default=0))
        try:
            x=[float(v) for v in group]
        except ValueError:
            x=[]
        if x:
            if not all(map(math.isfinite,x)):
                raise ValueError("输入包含无穷值。")
            lo,med,hi=statistics.quantiles(x,n=4,method="inclusive") if len(x)>1 else x*3
            row.update(minimum=min(x),median=med,maximum=max(x),iqr=hi-lo,
                       outside_fences=sum(v<lo-1.5*(hi-lo) or v>hi+1.5*(hi-lo) for v in x))
        result[name_]=row
    return dict(path=name,sha256=before,rows=n,columns=result,
                caveat="分位距仅筛查极端观测，不能据此自动删点。需另核对分割依据和决策时点。")


def _frequencies(values):
    from collections import Counter
    return Counter(values).values()


def _handoff(ws, sub):
    return read_json(local(ws,f"handoff_{sub}.json"))


def _proposal(ws, sub):
    return read_json(local(ws,f"research/{sub}/proposal.json"))


def upstream(ws, settings):
    bound={}
    for sub in settings["parents"]:
        doc=_handoff(ws,sub)
        for path,h in doc["files"].items():
            if fingerprint(local(ws,path))!=h:
                raise ValueError(f"{sub} 的交接数据发生变化。")
        bound[sub]={"sha256":fingerprint(local(ws,f"handoff_{sub}.json")),"parameters":doc["parameters"],
                    "files":doc["files"],"domain":doc["domain"],"limits":doc["limits"]}
    return bound


def _parameter(value, source):
    if not isinstance(value,dict) or not _number(value.get("value")):
        raise ValueError("传递参数须为有限数值。")
    _text(value,"unit",1)
    field=_text(value,"field",1)
    from .coordination import _pointer, _unsafe
    if _unsafe(field) or _unsafe(value["unit"]) or not re.fullmatch(r"[\w.]{1,100}",field):
        raise ValueError("交接字段与单位必须是无敏感内容的短字符串。")
    parent,_,name=field.rpartition(".")
    obj=_pointer(source,parent) if parent else source
    if isinstance(obj,dict):
        unit=obj.get(name+"_unit",obj.get("unit") if name=="value" else None)
        if unit is not None and unit!=value["unit"]:
            raise ValueError("交接参数与求解结果的单位不符。")
    source=_pointer(source,field)
    if not _number(source) or value["value"]!=source:
        raise ValueError("交接参数与求解结果不符。")


def _plans(card, answers):
    figures=card.get("figures")
    if not isinstance(figures,list):
        raise ValueError("须列出本问计划制图项目，空列表须说明理由。")
    if not figures:
        _text(card,"no_figure_reason")
    stems=set()
    for row in figures:
        if not isinstance(row,dict) or not re.fullmatch("[a-zA-Z][a-zA-Z0-9_-]{0,79}",str(row.get("stem",""))):
            raise ValueError("预留的图表文件名应为唯一的不含扩展名的标识。")
        for k in ("purpose","source","limit"):
            _text(row,k,3)
        _text(row,"unit",1)
        stem=row["stem"]
        if stem.casefold() in {v.casefold() for v in stems}:
            raise ValueError("图名重复。")
        stems.add(stem)
        variants=answers.get("figures",{}).get(stem,{}).get("variants",
            answers.get("figure_variants",1) if stem in answers.get("variant_targets",[]) else 1)
        if row.get("variants",variants)!=variants:
            raise ValueError("候选数量与开工确认单不同。")
    return stems


def dependencies(ws, rule):
    """Files consumed by a cycle, fingerprinted even if the host omitted 'inputs'."""
    key=rule["id"]
    if not key.startswith(PREFIXES):
        return []
    phase,sub=key.split(".")
    declared=rule["outputs"]
    if any(not local(ws,f).is_file() for f in declared):
        return []
    if phase=="micro_eda":
        cfg=read_json(local(ws,declared[0])).get("input",{})
        return [cfg["path"]] if isinstance(cfg,dict) and "path" in cfg else []
    if phase=="solve_and_plot":
        transfer=_handoff(ws,sub)
        return [*transfer.get("files",{}),*transfer.get("figures",{}),*transfer.get("scripts",{})]
    return []


def _check_bundle(ws, name, report, prefixes):
    if not isinstance(report,dict):
        raise ValueError(f"{name} 须提供相对路径与 SHA-256 映射。")
    for p,h in report.items():
        if not p.startswith(prefixes) or fingerprint(local(ws,p))!=h:
            raise ValueError(f"交接 {name} 路径或文件内容发生变化。")


def verify(ws, rule, answers):
    phase,sub=rule["id"].split(".")
    settings=rule["settings"]
    outputs=rule["outputs"]
    if phase=="write_question":
        text=local(ws,outputs[0]).read_text(encoding="utf8")
        if not text.strip() or re.search(r"(?:TODO|待填写|待补充)",text):
            raise ValueError("本问正文尚未完成。")
        return {"draft":outputs[0],"critique":fingerprint(local(ws,f"research/{sub}/critique.json"))}
    row=read_json(local(ws,outputs[0]))
    if phase=="micro_eda":
        _match(row.get("upstream"),upstream(ws,settings),"前问交接摘要、数值、单位或适用性不一致。")
        for k in ("question","risk","implication"):
            _text(row,k)
        if row.get("input"):
            summary=probe(ws,settings,row["input"])
            _match(row.get("summary"),summary,"开发集统计与单独回算不符。")
            return {"rows":summary["rows"],"source":summary["sha256"]}
        if not settings["theory"] and answers.get("data_source","none")!="none":
            raise ValueError("数据题须检查本问相关的开发样本。")
        _text(row,"no_data_reason")
        return {"scope":"analytical","limitations":row["risk"]}
    if phase=="proposal_card":
        for k in ("objective","derivation","assumptions","baseline","falsifier","validation","solution"):
            _text(row,k)
        if len({row[k].strip() for k in ("derivation","assumptions","falsifier","validation","solution")})!=5:
            raise ValueError("推导、假设、反证、检验和求解必须分别说明。")
        return {"reserved":sorted(_plans(row,answers)), "approval_basis":digest(row)}
    if phase=="solve_and_plot":
        from .execution_checks import _quantitative
        if settings["theory"]:
            _text(row,"statement")
            _text(row,"proof")
        elif not _quantitative(row):
            raise ValueError("本问缺少实算结果。")
        hand=_handoff(ws,sub)
        _text(hand,"domain")
        _text(hand,"limits")
        if not isinstance(hand.get("parameters"),dict):
            raise ValueError("parameters 必须是参数字典。")
        for parameter in hand["parameters"].values():
            _parameter(parameter,row)
        _check_bundle(ws,"files",hand.get("files"),("results/","tables/"))
        if outputs[0] not in hand["files"]:
            raise ValueError("交接单没有绑定本问结果。")
        _check_bundle(ws,"figures",hand.get("figures"),"figures/")
        _check_bundle(ws,"scripts",hand.get("scripts"),"code/")
        if not settings["theory"] and not hand["scripts"]:
            raise ValueError("请列出实际运行的脚本。")
        expected=_plans(_proposal(ws,sub),answers)
        if expected!={Path(p).stem for p in hand["figures"]}:
            raise ValueError("本问图表与批准的图名清单不符，修改方案后须重新确认。")
        return {"transfer":digest(hand), "parameters":list(hand["parameters"]), "figures":sorted(expected)}
    if phase=="result_critique":
        for k in ("finding","counterevidence","limitations","downstream"):
            _text(row,k)
        if row.get("decision")!="accept":
            raise ValueError("存在待改进项时用 revise 退回求解或方案，不可继续写作。")
        hand=_handoff(ws,sub)
        _match(row.get("transfer"),digest(hand),"评议未绑定最新的交接数据。")
        result=read_json(local(ws,f"results/{sub}.json"))
        if not settings["theory"]:
            metrics=row.get("metrics")
            if not isinstance(metrics,dict) or not metrics:
                raise ValueError("请核对关键实算指标。")
            for metric in metrics.values():
                _parameter(metric,result)
        _match(sorted(row.get("reviewed_figures",{})),sorted(hand["figures"]),"须逐图审查。")
        for f,review in row.get("reviewed_figures",{}).items():
            if hand["figures"][f]!=review["sha256"]:
                raise ValueError("图表版本发生变化。")
            _text(review,"readout")
            _text(review,"limitation")
        return {"decision":"accept", "transfer":row["transfer"]}
    raise ValueError("未知分问阶段。")

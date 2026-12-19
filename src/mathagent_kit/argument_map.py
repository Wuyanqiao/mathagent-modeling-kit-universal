"""Match mathematical intent and claim scope to active manuscript sources.

No project code is imported. This checks declared contracts against visible
uses and replayed evidence, not the truth of prose or arbitrary TeX semantics.
"""
from __future__ import annotations

from collections import Counter
import hashlib
import math
from pathlib import Path
import re

from . import evidence as ev, laboratory, manuscript, arithmetic_display, objective_signature

PATH = "paper/arguments.json"
KINDS = ("definition", "observation", "deduction", "inference", "hypothesis", "action")
CHANNELS = ("body", "abstract", "summary", "memo", "letter")
_DISPLAY = re.compile(
    r"\\begin\{(equation\*?|align\*?|gather\*?|multline\*?|flalign\*?|eqnarray\*?)\}"
    r"(.*?)\\end\{\1\}|\\\[(.*?)\\\]|(?<!\\)\$\$(.*?)(?<!\\)\$\$", re.S)
_LABEL = re.compile(r"\\label\s*\{([^{}\s]+)\}|\{#(eq[-:][\w.:-]+)\}")
_TAG = re.compile(r"\\tag\*?\s*\{([^{}]+)\}")
_REF = re.compile(r"\\(eqref|[cC]ref|ref|autoref)\*?\{([^{}]+)\}|@(eq[-:][\w.:-]+)")
_STEP = re.compile(r"\\(?:State[x]?|STATE)\b|(?:step|步骤|算法|algorithm)\s*[\d一二三四五六七八九]+",re.I)
_NUMREF = re.compile(
    r"(?:公式|方程|式|eqs?\.?|equations?)\s*((?:\(\s*[\w.:-]+\s*\)\s*(?:,|和|、|and\b|&)?\s*)+)", re.I)
_DUTY = {
    "risk":r"\b(?:cvar|tail[- ]risk|expected shortfall|value.at.risk)\b|尾部风险|条件风险价值",
    "horizon":r"\b(?:multi[- ]?year|life[- ]?cycle|over the years|lifetime)\b|跨年|全生命周期|全期聚合",
    "uncertainty":r"\b(?:credible|confidence|prediction) (?:interval|band)|置信区间|预测区间",
    "balance":r"\b(?:mass|energy|supply.demand) balance|质量守恒|能量平衡|供需平衡",
    "shortest_path":r"\bshortest (?:path|route)\b|最短路",
    "derivative":r"\b(?:jacobian|gradient)\b|梯度|雅可比",
    "feasibility":r"\b(?:constraints?|feasibility)\b|(?:核对|检查|验算|验证)(?:所有)?约束|可行性",
}
_JUMPS = {
    "weighting_to_equilibrium": (r"(?:组合赋权|非负最小二乘|nnls|combin\w+ weights?)"
        r".{0,36}?(?:得到|达到|保证|证明|等价于|gives?|achieves?|proves?|implies)"
        r".{0,12}?(?:纳什均衡|nash equilibrium)"),
    "pretrend_to_identification": (r"(?:事前趋势|前趋势|平行趋势检验|pre.?trend\w*)"
        r".{0,25}?(?:不显著|通过|insignificant|passes?)"
        r".{0,15}?(?:证明|保证|确保|establishes?|proves?|guarantees?).{0,16}?(?:识别|因果|平行趋势|parallel trends?|causal)"),
    "association_to_cause": (r"(?:相关(?:性|系数)?|关联|correlat\w+|association)"
        r".{0,55}?(?:证实|说明|表明|证明|必然|即为|implies|proves?|establishes?|confirms?)"
        r".{0,35}?(?:因果|导致|引起|caus\w+)"),
    "sample_to_universal": (r"(?:样本内|训练集|样本(?:排名|排序)|in.sample|training set|sample rank\w*)"
        r".{0,60}?(?:普遍|所有(?:地区|未来|场景|人群|问题|情形|新样本)|恒优|一定最优|必然优于|universal\w*|always (?:best|superior)|all populations)"),
    "necessity_to_sufficiency": (r"(?:必要条件|necessary condition)"
        r".{0,26}?(?:所以|故|因此|则|therefore|hence|thus|implies).{0,22}?(?:足以|充分|必然成立|suffic\w+|guarantee\w*)"),
    "discrete_to_physical": (r"(?:离散守恒|数值收敛|守恒残差|网格收敛|mesh convergence|discrete conservation)"
        r".{0,30}?(?:证明|保证|证实|validates?|proves?|guarantees?)"
        r".{0,30}?(?:物理闭合|预测准确|符合实际|物理真实|physical (?:closure|accuracy|validity)|predictive accuracy)"),
}
_NEG = re.compile(r"不(?:能|足|可|代表|证明|意味|一定|等于)|未能|并非|反例|谬误|错误|尚需|能否|\b(?:not|no|cannot|never|insufficient|fallacy)\b",re.I)
_CHANGE = re.compile(r"提高|提升|增加|降低|下降|节省|缩短|降幅|增幅|改善|相差|相对差|下降幅度|(?:increas|decreas|improv|reduc|sav|drop|gain|fell|rose)\w*",re.I)
_PERCENT = re.compile(r"(?<![\d.])([-+]?\d+(?:\.\d+)?)\s*\\?[%％](?!\s*(?:ile|分位))")
_UNSAFE = ("", "todo", "tbd", "待填", "未知", "...", "同上", "待确认", "待核对", "n/a", "?")


def _text(x):
    return isinstance(x,str) and x.strip().casefold() not in _UNSAFE


def _digest(text):
    return hashlib.sha256(text.strip().encode("utf-8")).hexdigest()


def _rules(s):
    """Expand short constraint ranges. Do not infer a condition from an equation number."""
    pat=r"(?<![A-Za-z])([A-Z])_?\{?(\d{1,5})\}?(?![A-Za-z0-9])"
    ids={a+b for a,b in re.findall(pat,s)}
    for a,lo,hi in re.findall(pat+r"\s*(?:[-–—~至]+|to|through)\s*(?:\1)?_?\{?(\d{1,5})\}?",s):
        if 0<=int(hi)-int(lo)<=500:
            ids.update(a+str(i) for i in range(int(lo),int(hi)+1))
    return sorted(ids)


def _refs(s,aliases,step):
    used=[]
    for m in _REF.finditer(s):
        for v in (m[2] or m[3]).split(","):
            v=v.strip()
            if v in aliases or m[1]=="eqref" or re.match(r"eq[-:]",v):
                used.append(v)
    for m in _NUMREF.finditer(s.replace("（","(").replace("）",")")):
        used.extend(re.findall(r"\(\s*([\w.:-]+)\s*\)",m[1]))
    if step:
        used.extend(k for k in re.findall(r"(?<!\w)\((\d+(?:\.\d+)?)\)",s) if k in aliases)
    return list(dict.fromkeys(aliases.get(k,k) for k in used))


def _sources(files,spec):
    order=["paper/main.tex","paper/main.md"]
    if spec.get("output_mode")=="docx":
        order.reverse()
    for main in order:
        if files.path(main).is_file():
            return manuscript._sources(files,main,skip_generated=True)
    return {}


def _extract(docs):
    exhibits, masked, aliases, issues = {},{}, {},[]
    for path,text in docs.items():
        ordinal=0
        def formula(m):
            nonlocal ordinal
            env=m[1] or ""
            raw=next(x for x in m.groups()[1:] if x is not None)
            pieces=[raw]
            if env.rstrip("*") in {"align","gather","flalign","eqnarray"}:
                parts=re.split(r"\\\\(?:\s*\[[^\]]+\])?",raw)
                if not re.search(r"\\begin\{(?:cases|matrix|aligned)",raw):
                    pieces=[]
                    for part in parts:
                        if pieces and not _LABEL.search(part) and re.match(r"^\s*&\s*[-+=]",part):
                            pieces[-1]+=r"\\"+part
                        elif part.strip():
                            pieces.append(part)
            for part in pieces:
                ordinal+=1
                labels=[a or b for a,b in _LABEL.findall(part)]
                tags=[t.strip() for t in _TAG.findall(part)]
                line=text.count("\n",0,m.start())+1
                key=(labels+tags+[f"{path}@{ordinal}"])[0]
                if key in exhibits or len(labels)>1 or len(tags)>1:
                    issues.append(dict(code="ambiguous_display",message="请拆开计算作用不同的公式，使用唯一标签。",path=path,line=line))
                for alias in [key,*labels,*tags]:
                    if alias in aliases and aliases[alias]!=key:
                        issues.append(dict(code="equation_alias_conflict",message="同一标识对应不同公式。",path=path,line=line))
                    aliases[alias]=key
                exhibits[key]=dict(path=path,line=line,sha256=_digest(part),preview=part.strip()[:320],
                                   rules=_rules(part) if re.search(r"(?:[A-Z]_?\{?\d+\}?\s*[:：)]|\\leq?|\\geq?)",part) else [])
                literal=arithmetic_display.verify(_TAG.sub("",_LABEL.sub("",part)))
                if literal is not None:
                    exhibits[key]["arithmetic"]=literal
                    if not literal["ok"]:
                        message=("出现零分母，请调整数学定义域。" if literal["code"]=="undefined_arithmetic"
                                 else "闭合算式各项的精确结果不同。若作近似请明确近似号及精度依据。")
                        issues.append(dict(code="arithmetic_display",message=message,path=path,line=line))
                    elif not (labels or tags) and (not env or env.endswith("*")):
                        exhibits[key]["computed_contract"]=dict(
                            sha256=_digest(part),role="literal_equality",inputs={},outputs={"value":"1"},
                            constant=True,domain="所列有理数的算术恒等式。只核数值，不推出原始观测、物理量纲或模型成立。",
                            namespace="literal:"+key)
                elif signature:=objective_signature.infer(_TAG.sub("",_LABEL.sub("",part)),_digest(part)):
                    exhibits[key]["suggested_contract"]=signature
            return re.sub(r"[^\n]"," ",m[0])
        masked[path]=_DISPLAY.sub(formula,text)
    return exhibits,masked,aliases,issues


def _jumps(line):
    for code,pattern in _JUMPS.items():
        for m in re.finditer(pattern,line,re.I):
            if not _NEG.search(line[max(0,m.start()-12):m.end()]):
                yield code


def _changes(sentence):
    # A confidence level or absolute endpoint can share a sentence with a change.
    pairs=[]
    for match in _PERCENT.finditer(sentence):
        pre,post=sentence[:match.start()],sentence[match.end():]
        if re.match(r"^\s*(?:的)?(?:置信|可信|分位|区间|覆盖|CI\b|confidence|credible|prediction interval|quantile)",post,re.I):
            continue
        if re.search(r"(?:达到|到|至|\bto|\bfrom)\s*$",pre,re.I) or re.search(r"(?:从|由)\s*$",pre):
            continue
        before=re.split(r"[，,；;。]",pre)[-1][-44:]
        after=re.split(r"[，,；;。]",post)[0][:24]
        verbs=list(_CHANGE.finditer(before))
        if not verbs and re.match(r"^\s*(?:的)?(?:降低|提升|降幅|增幅|reduction|gain|increase|decrease|drop|improvement)",after,re.I):
            verbs=list(_CHANGE.finditer(after))
        if verbs:
            down=re.search(r"降低|下降|节省|缩短|降幅|decreas|reduc|sav|drop|fell",verbs[-1][0],re.I)
            up=re.search(r"提高|提升|增加|增幅|increas|rose|gain",verbs[-1][0],re.I)
            pairs.append((match[1],"relative_decrease" if down else "relative_increase" if up else None))
    return pairs


def _scan(masked,aliases):
    steps,statements=[],[]
    for path,source in masked.items():
        inside=False
        for n,line in enumerate(source.splitlines(),1):
            if re.search(r"\\begin\{(?:algorithm\w*|pseudocode)\}",line,re.I):
                inside=True
            stop=re.search(r"\\end\{(?:algorithm\w*|pseudocode)\}",line,re.I)
            for sentence in re.split(r"(?<=[。！？；;])|(?<=\.)\s+(?=[A-Z])",line):
                s=sentence.strip()
                if not s:
                    continue
                step=inside or bool(_STEP.search(s))
                refs=_refs(s,aliases,step)
                rules=_rules(s) if step and re.search(_DUTY["feasibility"],s,re.I) else []
                loc=dict(path=path,line=n,quote=s)
                if (refs or rules) and (step or re.search(
                        r"计算|求取|求解|按式|代入|得到|\b(?:evaluat|comput|solv|obtain|calculat|apply|using)\w*",s,re.I)):
                    steps.append(dict(**loc,equations=refs,checks=rules,
                                      suggested=[k for k,p in _DUTY.items() if re.search(p,s,re.I)]))
                jumps=list(_jumps(s))
                relative=_changes(s)
                if jumps or relative:
                    statements.append(dict(**loc,jumps=jumps,percent=relative or []))
            if stop:
                inside=False
    return steps,statements


def inventory(files,spec):
    docs=_sources(files,spec)
    displays,masked,aliases,issues=_extract(docs)
    steps,claims=_scan(masked,aliases)
    draft=dict(equations={k:r.get("computed_contract") or r.get("suggested_contract") or dict(sha256=r["sha256"],role="",inputs={},outputs={},domain="")
                          for k,r in displays.items()},
               steps=[dict(path=s["path"],quote=s["quote"],line=s["line"],
                           needs=[dict(equation=k,role="",outputs={}) for k in s["equations"]]) for s in steps],
               statements=[dict(path=s["path"],quote=s["quote"],line=s["line"],kind="",
                                basis="",weakest="",limits="",evidence=[]) for s in claims],
               constraints=[],decisions=[])
    return dict(ok=not issues,path=PATH,equations=displays,steps=steps,critical=claims,
                draft=draft,findings=issues,kinds=KINDS,channels=CHANNELS,reviewed=list(docs),
                instructions="保留源码摘要，逐式填唯一计算作用、输入、输出与单位、适用域。逐步独立填写所需作用和输出。"
                "把关键推理、行动句和跨载体读回补到草案。保存到 paper/arguments.json 后用 audit 复核。"
                "显式标签比手写编号可靠，内联式、宏、图中文字与扫描件还需要原页复查。")


def _units(d,*,empty=False):
    return isinstance(d,dict) and (d or empty) and all(_text(k) and _text(v) for k,v in d.items())


def _binding(docs,entry):
    quote, path=entry.get("quote"),entry.get("path")
    if not _text(quote) or path not in docs:
        return False
    if "line" not in entry:
        return docs[path].count(quote)==1
    line=entry["line"]
    return (type(line) is int and 0<line<=len(docs[path].splitlines())
            and docs[path].splitlines()[line-1].count(quote)==1)


def _equations(doc,book,emit):
    cited={}
    equations=book["equations"]
    for key,item in doc["equations"].items():
        row=equations.get(key,{})
        if row.get("sha256")!=item["sha256"]:
            emit("equation_stale",f"{key} 缺少有效登记，公式改动后需重新核对数学作用。",item)
            continue
        role=row.get("role")
        if (not _text(role) or not _text(row.get("domain")) or not _units(row.get("outputs"))
                or not _units(row.get("inputs"),empty=row.get("constant") is True)):
            emit("equation_contract",f"{key} 请写清作用、适用域和每个输入输出的单位。无量纲写 1。",item)
            continue
        if "suggested_contract" in item and "inference" not in row:
            try:
                objective_signature.validate(item["suggested_contract"],row,book.get("dimensions",{}))
            except ValueError as exc:
                emit("objective_contract",str(exc),item)
        for name,units in [*row["inputs"].items(),*row["outputs"].items()]:
            ident=(row.get("namespace","shared"),name)
            if cited.setdefault(ident,units)!=units:
                emit("quantity_unit_conflict",f"{key} 的 {name} 单位冲突，核查换算或区分命名空间。",item)
        # A linear balance must not add a component also inside a total.
        if "sum_components" in row:
            accounts=row["sum_components"]
            if (not isinstance(accounts,dict) or not accounts or not set(accounts)<=set(row["inputs"])
                    or any(not isinstance(v,list) or not v or not all(map(_text,v)) for v in accounts.values())):
                emit("account_required",f"{key} 对求和项列明所含的互斥来源。",item)
            else:
                repeated=[k for k,n in Counter(t for v in accounts.values() for t in v).items() if n>1]
                if repeated:
                    emit("double_counted_component",f"{key} 有重复计入的组成项 {repeated}。先扣除重叠。",item)
        if "law" in row:
            from .dimensions import check
            try:
                check(row["law"],row["inputs"],row["outputs"],book.get("dimensions",{}))
            except ValueError as exc:
                emit("equation_dimensions",f"{key} 量纲不符或需分解推导。{exc}",item)
    for key in equations.keys()-doc["equations"].keys():
        emit("orphan_equation",f"{key} 未出现在当前生效稿件中。",{})


def _evidence(ws,book,emit):
    ids=[]
    for row in book["statements"]+book.get("constraints",[]):
        keys=row.get("evidence",[])
        if not isinstance(keys,list) or any(not _text(k) for k in keys):
            raise ValueError("Use an array of evidence IDs")
        ids.extend(keys)
    if not ids:
        return {}
    records=ev._store(ws)
    missing=set(ids)-set(records)
    if missing:
        emit("unregistered_evidence",f"缺少证据 {sorted(missing)}。先用 evidence 登记。",{})
    ids=sorted(set(ids)-missing)
    if not ids:
        return {}
    checked=ev._audit(ws,records,ids,[],current_only=True)
    invalid=set(checked["stale"]+checked["superseded"])
    if invalid:
        emit("argument_evidence_stale",f"引用了过期或无法复算的证据 {sorted(invalid)}。",{})
    return {k:records[k]["details"] for k in ids if k not in invalid}


def _constraints(doc,book,records,emit):
    validated=set()
    for group in book.get("constraints",[]):
        keys=group["evidence"]
        result=records.get(keys[0],{}) if len(keys)==1 else {}
        if result.get("kind")!="scenario_constraints" or result.get("verified") is not True:
            emit("missing_constraint_certificate","每组约束应关联一个按原单位复算的 scenario_constraints。",{})
            continue
        value=result["computed"]
        ids=set(value["rules"])
        if validated & ids:
            emit("ambiguous_constraint","不同约束组请使用唯一编号。",{})
        if group.get("feasible") is not value["feasible"]:
            emit("constraint_status","可行性宣称与原单位复算不一致。",{})
        if set(group["cases"])!=set(value["per_case"]):
            emit("constraint_cases","核对全部场景与条件组合，勿跳过最坏情形。",{})
        eq=group.get("equation")
        locations=doc["equations"]
        rule_set=set(group["rules"])
        if (eq not in locations or rule_set!=ids or
                (set(locations[eq]["rules"]) and set(locations[eq]["rules"])!=rule_set)):
            emit("constraint_definition","约束编号、公式定义和实际回代清单不一致。",locations.get(eq,{}))
        else:
            validated.update(ids)
    return validated


def _steps(doc,docs,book,validated,emit):
    pending=list(book["steps"])
    for use in doc["steps"]:
        matches=[s for s in pending if s.get("path")==use["path"] and s.get("quote")==use["quote"]
                 and _binding(docs,s) and s.get("line",use["line"])==use["line"]]
        if len(matches)!=1:
            emit("step_contract","按原稿保留算法步骤的完整引句，再独立填写所需计算作用和输出。",use)
            continue
        step=matches[0]
        pending.remove(step)
        needs=step["needs"]
        if Counter(use["equations"])!=Counter(x.get("equation") for x in needs):
            emit("step_references","登记引用集合与真实步骤不一致。",use)
        for need in needs:
            key=need["equation"]
            row=book["equations"].get(key,{})
            wanted=need.get("outputs")
            if (not row or not _text(need.get("role")) or row.get("role")!=need["role"] or not _units(wanted)
                    or any(row.get("outputs",{}).get(k)!=v for k,v in wanted.items())
                    or ("inputs" in need and any(row.get("inputs",{}).get(k)!=v for k,v in need["inputs"].items()))):
                emit("equation_purpose",f"{key} 的计算作用、变量或单位与算法需要不一致。",use)
        for purpose in use["suggested"]:
            if purpose=="feasibility" and use["checks"]:
                continue
            if not any(purpose in (x.get("role"),book["equations"].get(x["equation"],{}).get("function"))
                       for x in needs):
                requested=re.search(r"(?:求取|计算|求解|估计|compute|calculate|evaluate|determine|estimate)\s*(?:the |该)?(?:\w{0,6} )?(?:"+_DUTY[purpose]+")",use["quote"],re.I)
                emit("unserved_operation",f"原文涉及 {purpose}。请核对该步的计算目标和在先给定量，指出提供该作用的公式。",use,"error" if requested else "warning")
        missing=sorted(set(use["checks"])-validated)
        if missing:
            emit("unchecked_constraints",f"步骤中以下约束尚无原单位回代或无对应定义 {missing}。",use)
    for entry in pending:
        emit("stale_step","步骤已修改、移除或未能解析。改用显式公式标签，核对真实算法。",entry)


_LEVELS = {
    "definition":{"definition"},
    "observation":{"measurement","calculation","association","sample_rank","discrete_balance"},
    "deduction":{"proof","necessary","sufficient","discrete_balance","analytical"},
    "inference":{"association","identified_cause","heldout","physical_closure","population","uncertainty"},
    "hypothesis":{"conjecture","association","assumption"},
    "action":{"decision","policy","scenario"},
}


def _statements(doc,docs,book,records,emit):
    for required in doc["critical"]:
        for code in required["jumps"]:
            emit(code,"结论超过前提能支持的范围。补独立论据，或收窄结论并明确所需条件。",required)
        rows=[s for s in book["statements"] if s.get("path")==required["path"]
              and required["quote"] in s.get("quote","")
              and s.get("line",required["line"])==required["line"]]
        if required["percent"] and not rows:
            emit("missing_contrast","未登记比较口径。注明分母、变化项与冻结项、起止事件和外推边界。",required)
        if required["percent"] and rows:
            vals=[records[k]["computed"] for s in rows for k in s["evidence"]
                  if records.get(k,{}).get("kind")=="controlled_contrast" and records[k].get("verified")]
            for number,direction in required["percent"]:
                tol=.5*10**(-len(number.partition(".")[2]))+1e-10
                if not any(x["statistic"].startswith("relative_") and (not direction or direction==x["statistic"])
                           and abs(x["value"]*100-float(number))<=tol for x in vals):
                    emit("contrast_readback",f"{number}% 与核对过的分子、分母和方向不符。",required)
    for row in book["statements"]:
        if not _binding(docs,row):
            emit("claim_anchor","关键句在生效稿件中不存在或不唯一。",row)
            continue
        kind=row.get("kind")
        if (kind not in KINDS or row.get("basis") not in _LEVELS[kind] or
                not all(_text(row.get(k)) for k in ("weakest","limits"))):
            emit("claim_strength","选择论断类型及相应论据，说明最弱成立条件和失效边界。",row)
            continue
        if kind in ("observation","deduction","inference","action") and not (
                any(k in records for k in row["evidence"])
                or (kind=="deduction" and row.get("premises") and set(row["premises"])<=set(doc["equations"]))):
            emit("claim_support","请关联可回查证据，数学推论也可列明已登记的推导前提。",row)
        if kind=="hypothesis" and not _text(row.get("falsifier")):
            emit("hypothesis_falsifier","机制假设应说明足以推翻它的观测。",row)
        extra={"identified_cause":"identification","population":"sampling_frame","physical_closure":"external_balance",
               "heldout":"independent_test","sufficient":"reverse_implication","action":"loss"}
        field=extra.get(row["basis"],extra.get(kind))
        if field and not _text(row.get(field)):
            emit("missing_stronger_premise",f"明确额外的论据 {field}，不能由较弱结论升级。",row)
        result=row.get("concludes",row["basis"])
        if result!=row["basis"]:
            emit("unsupported_jump",f"{row['basis']} 无法直接支持 {result}，请单列独立论证。",row)


def _decisions(docs,book,emit):
    for decision in book.get("decisions",[]):
        common=decision["canonical"]
        fields={"object","period","unit","trigger"}
        places=decision.get("readbacks",[])
        channels=decision["channels"]
        if (not set(channels)<=set(CHANNELS) or "body" not in channels or len(set(channels))<2
                or set(channels)!={r["channel"] for r in places} or set(common)!=fields
                or not all(_text(v) for v in common.values())):
            emit("action_coverage","正文与所需各摘要、Memo、Letter 须提供对象、时段、单位、行动门槛的原文。",{})
        for r in places:
            if not _binding(docs,r):
                emit("action_anchor","请使用已纳入稿件的载体原句。",r)
            if set(r["tokens"])!=fields:
                emit("incomplete_action","逐项读回对象、时段、单位和门槛。",r)
                continue
            for k,value in common.items():
                actual=r["tokens"][k]
                aliases=decision.get("translations",{}).get(k,[]) if k in ("object","period") else []
                if (not _text(actual) or actual not in [value,*aliases] or actual not in r["quote"]
                        or (k=="trigger" and not re.search(r"(?<![.0-9])"+re.escape(actual)+r"(?!\d|\.\d)",r["quote"]))):
                    emit("action_mismatch",f"{r['channel']} 的 {k} 与原文或正文不一致。",r)


def audit(ws,spec,book=None,*,stage="delivery"):
    f=ev._Files(Path(ws).resolve(strict=True))
    doc=inventory(f,spec)
    docs=_sources(f,spec)
    issues=doc["findings"][:]

    def emit(code,message,where,severity="error"):
        item={k:where[k] for k in ("path","line") if k in where}
        issues.append(dict(**item,code=code,message=message,severity=severity))

    if book is None:
        if f.path(PATH).is_file():
            book=f.json(PATH)
        else:
            literal={k:r["computed_contract"] for k,r in doc["equations"].items() if "computed_contract" in r}
            # Manuscript production may proceed with an explicit symbolic role.
            # The final research audit always requires the physical interpretation.
            if stage in ("writing","compile","review"):
                literal.update({k:r["suggested_contract"] for k,r in doc["equations"].items()
                                if "suggested_contract" in r})
            book=dict(equations=literal,steps=[],statements=[])
            if doc["equations"].keys()-literal.keys() or doc["steps"] or doc["critical"]:
                emit("argument_register","先用 evidence arguments 导出 draft，核对计算作用与关键论断后保存到 "+PATH+"。",{})
    for name,row in book["equations"].items():
        if "inference" in row or any(re.fullmatch(r"\[[A-Za-z0-9_]+\]",str(u)) for kind in ("inputs","outputs")
                                     for u in (row.get(kind) or {}).values()):
            emit("objective_dimensions_pending",f"{name} 的目标与各加项应同量纲。"
                 "请核对实际可行域、单位、比例尺和推导，然后替换符号单位并移除 inference。",
                 doc["equations"].get(name,{}),"warning" if stage in ("writing","compile","review") else "error")
    _equations(doc,book,emit)
    records=_evidence(f.ws,book,emit)
    validated=_constraints(doc,book,records,emit)
    _steps(doc,docs,book,validated,emit)
    _statements(doc,docs,book,records,emit)
    _decisions(docs,book,emit)
    counts={k:len(doc[k]) for k in ("reviewed","equations","steps","critical")}
    counts.update(exact_arithmetic=sum(bool(r.get("arithmetic",{}).get("ok")) for r in doc["equations"].values()),
                  statements=len(book["statements"]),constraints=len(validated),decisions=len(book.get("decisions",[])))
    return dict(ok=not any(x.get("severity","error")=="error" for x in issues),counts=counts,
                findings=issues,files=f.hashes,
                limits="核对可见主稿、登记的论据和复算结果。漏标的公式、反事实合理性、语义翻译和完整证明仍需独立审阅。")


def run(ws,spec,payload):
    if set(payload)-{"op","book"} or payload.get("op","inventory") not in ("inventory","audit"):
        raise ValueError("Use inventory or audit and optionally supply the candidate book for a dry run")
    if payload.get("op")=="audit":
        return audit(ws,spec,payload.get("book"))
    info=inventory(ev._Files(ws),spec)
    return dict(info,basis={k:sorted(v) for k,v in _LEVELS.items()})

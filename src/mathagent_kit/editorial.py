"""Make a short account of an argument only after the body has been checked.

No rewriting model runs here. Extractive mode is intentionally strict. Reuse
the same measured quantity and its unit. Topical or causal interpretation and
the appropriateness of a recommendation still need a reader.
"""
from __future__ import annotations

import math
import re
import unicodedata

from . import argument_map, bindings, evidence as ev, manuscript

GENRES = {"memo":"Decision memo", "letter":"Letter", "engineering":"Design recommendation",
          "policy":"Policy brief", "risk":"Risk communication"}
FORMATS = ("pdf", "docx", "pptx")
TITLE = ("question", "method", "finding")
ABSTRACT = (*TITLE, "check", "boundary")
MARK = re.compile(r"\{\{([a-zA-Z][a-zA-Z_0-9.-]{0,62})\}\}")
RISK = re.compile(
    r"\b(?:breakthrough|revolutionary|unprecedented|definitive|guarantee[sd]?|universally|"
    r"proves?|optimal|causes?|perfect|first ever|best ever|without risk)\b|"
    r"首创|颠覆|首次|突破性|无风险|必然|全面领先|普遍适用|绝对最优|全球最优|证明了因果", re.I)
PRIVATE = re.compile(
    r"[\x00-\x1f\x7f]|[\u200b-\u200f\u202a-\u202e\u2066-\u2069\ufeff]|"
    r"(?i:https?://|file:|www\.|[a-z]:[\\/]|@|/Users/|/home/|\\\\|[\\]|\.mh[/\\]|"
    r"\b(?:token|api[_-]?key|password|secret)\s*[=:])")


def guide():
    return dict(operations=["sources","synopsis","proof","accept","audit"],
        facts={"name":{"claim":"正文 claim 的 ID","check":"同一条计算链的 verify ID",
                       "pointer":"复算输出 /value、/scores/某模型 或 /computed/字段"}},
        synopsis=dict(title=list(TITLE),abstract=list(ABSTRACT),language=["en","zh"]),
        proof=dict(content=["title","opening","actions","exhibit","limits","closing"],
                   action=["instruction","condition","reason","fallback"],genre=GENRES, coverage=["all","q1","q2","q3", "..."],
                   exhibit=["compare 同场复算、同量纲、同一指标和支持集","plan 按实算尺寸标注矩形和可选分区"]),
        scope="先写正文并登记数值，再从同一段抽取一条行动和理由。{{name}} 带出已核对单位。仅摘录，不提升论断强度。"
              "proof 依确认单生成单页，核对成图后 accept。检查路径、数值与原文，策略合理性及语义由独立读者判断。")


def _plain(value, field, limit=800):
    if not isinstance(value,str) or not value.strip() or len(value)>limit or PRIVATE.search(value):
        raise ValueError(f"{field} 使用简短的不含路径、联系方式或控制符的文字，最多 {limit} 字符。")
    if RISK.search(value):
        raise ValueError(f"{field} 含强断言。请在正文充分论证，在短文中标出条件和范围。")
    return " ".join(value.split())


def preference(value):
    if value=={}:
        return {}
    if not isinstance(value,dict) or set(value)-{"genre","formats","audience","stock","coverage"}:
        raise ValueError("决策页可选 genre、audience、formats 和 stock，留空对象表示不另制决策页。")
    audience=_plain(value.get("audience"),"audience",65)
    genre=value.get("genre")
    outputs=value.get("formats",["pdf"])
    stock=value.get("stock","A4")
    if (genre not in GENRES or stock not in ("A4","Letter") or not isinstance(outputs,list)
            or not outputs or len(set(outputs))!=len(outputs) or set(outputs)-set(FORMATS)):
        raise ValueError("请选择 memo、letter、engineering、policy、risk 之一，纸型 A4 或 Letter，格式为 pdf、docx、pptx 的非空数组。")
    coverage=value.get("coverage","all")
    if coverage != "all" and (not isinstance(coverage,list) or not coverage or
                              any(not isinstance(x,str) or not x.strip() for x in coverage) or
                              len(set(coverage)) != len(coverage)):
        raise ValueError("coverage 使用 all 或明确的题号/研究范围列表。")
    return dict(genre=genre,audience=audience,formats=outputs,stock=stock,coverage=coverage)


def _squash(text):
    text=unicodedata.normalize("NFC",text.replace("−","-")).replace(r"\%","%").replace("~"," ")
    text=re.sub(r"\\(?:,|;|quad\b| )"," ",text)
    return " ".join(text.split())


def _lines(files,spec):
    for path,doc in argument_map._sources(files,spec).items():
        for section,start,end in manuscript._sections(doc):
            if section!="body":
                continue
            for m in re.finditer(r"[^\n](?:(?!\n\s*\n)[\s\S])*",doc[start:end]):
                i=doc.count("\n",0,start+m.start())+1
                yield path,i,i+m.group().count("\n"),m.group()


def _check_claim(key,rec,parts,records):
    if rec.get("kind")!="claim":
        raise ValueError(f"{key} 未登记为 claim。")
    data=rec["details"]
    eligible=[]
    for loc in data["locations"]:
        if loc["section"]=="body" and any(
                path==loc["path"] and lo<=loc["line"]<=hi and loc["quote"] in raw
                for path,lo,hi,raw in parts):
            eligible.append(loc)
    if not eligible:
        raise ValueError(f"{key} 缺少生效正文中的原句。摘要、注释、废弃章节均不能作依据。")
    parent=records[rec["payload"].get("binding",rec["payload"].get("comparison"))]
    return dict(displayed=data["displayed"],value=data["value"],locations=eligible,
                unit=parent["details"].get("unit"),binding=data.get("binding"),parent=parent)


def _dependencies(records,key):
    seen=set()
    stack=[key]
    while stack:
        k=stack.pop()
        for name in records[k]["parents"]:
            if name not in seen:
                seen.add(name)
                stack.append(name)
    return seen


def _measure(details,pointer):
    """Only expose numeric outputs, never input declarations or flags."""
    if not re.fullmatch(r"/(?:value|scores/[\w.-]+|computed/[\w.-]+)",pointer):
        raise ValueError(f"请给出可重算的实数输出路径，不能引用输入列或样本条件。{pointer}")
    value=details
    for component in pointer[1:].split("/"):
        value=value[component]
    return ev._number(value,pointer)


def _resolve(records,parts,alias,spec):
    if (not MARK.fullmatch("{{"+alias+"}}") or not isinstance(spec,dict)
            or set(spec)!={"claim","check","pointer"} or not all(isinstance(x,str) for x in spec.values())):
        raise ValueError("facts 使用简短标识符作为键，每项指定 claim、check、pointer。")
    key,check,pointer=spec["claim"],spec["check"],spec["pointer"]
    record=records[key]
    data=_check_claim(key,record,parts,records)
    if check not in _dependencies(records,key) or records[check]["kind"]!="verification":
        raise ValueError(f"{key} 须通过 depends_on 关联实际的 verify 复算项。")
    details=records[check]["details"]
    value=_measure(details,pointer)
    if not details.get("ok") or not math.isclose(data["value"],value,rel_tol=1e-12,abs_tol=0):
        raise ValueError(f"{key} 的原值和指定复算项不一致。")
    unit=_plain(details.get("unit"),"复算单位",26)
    if data["binding"]:
        if unit!=data["unit"]:
            raise ValueError(f"{key} 正文绑定与复算单位不一致。")
    elif (record["payload"].get("quantity","value")!="value" or
          pointer!="/scores/"+record["payload"]["run_id"] or
          data["parent"]["details"]["subproblem"]!=details["subproblem"]):
        raise ValueError("只能直接引用同问、同运行编号的量。相对变化请单独做数值和分母核验。")
    if value!=0 and float(data["displayed"])==0:
        raise ValueError("本精度会把非零量写成零。请提高精度或更换恰当单位。")
    visible=data["displayed"]+("" if unit in ("%", "‰","°") else " ")+unit
    return {**spec,"binding":data["binding"],"value":value,"unit":unit,"label":visible,
            "display":data["displayed"],"locations":data["locations"],
            "calculation":details["kind"],"target":details.get("target"),"subproblem":details["subproblem"],
            "limits":details.get("limitation",""),"digest":record["digest"]}


def _inventory(ws,records,parts):
    ids=[k for k,x in records.items() if x["kind"]=="claim"]
    verdict=ev._audit(ws,records,ids,[],current_only=True) if ids else {}
    blocked=set(verdict.get("superseded",[])+verdict.get("stale",[]))
    ready,issues={},{}
    for k in ids:
        try:
            if (blocked & (_dependencies(records,k)|{k})):
                raise ValueError("已失效")
            rec=_check_claim(k,records[k],parts,records)
            choices=[]
            for name in sorted(_dependencies(records,k)):
                if records[name]["kind"]!="verification":
                    continue
                details=records[name]["details"]
                paths=["/value", *["/scores/"+i for i in details.get("scores",{})]]
                if isinstance(details.get("computed"),dict):
                    paths+=["/computed/"+i for i in details["computed"]]
                for ptr in paths:
                    row=dict(claim=k,check=name,pointer=ptr)
                    try:
                        resolved=_resolve(records,parts,"quantity",row)
                    except (KeyError,TypeError,ValueError):
                        continue
                    choices.append(dict(fact=row,label=resolved["label"]))
            if not choices:
                raise ValueError("尚无与正文原值、单位及计算链一致的复算值。")
            ready[k]=dict(choices=choices,locations=rec["locations"])
        except (KeyError,ValueError,TypeError) as exc:
            issues[k]=str(exc)
    return dict(ok=True,available=ready,ineligible=issues,guide=guide())


def _token(text,phrase):
    start=r"(?<![A-Za-z0-9.+−-])" if phrase[:1].isdigit() or phrase.startswith("-") else (
        r"(?<![A-Za-z0-9])" if re.match("[a-zA-Z]",phrase) else "")
    end=r"(?![A-Za-z0-9]|\.[0-9])" if re.search(r"[a-zA-Z0-9]$",phrase) else ""
    return bool(re.search(start+re.escape(phrase)+end,text))


def _body(parts,facts):
    out=[]
    printable={d["binding"]:d["display"] for d in facts.values() if d["binding"]}
    for path,first,last,raw in parts:
        expanded=bindings.TEX.sub(lambda m:printable.get(m[1],m[0]),raw)
        here={k for k,d in facts.items() if any(loc["path"]==path and first<=loc["line"]<=last
                                                 for loc in d["locations"])}
        out.append(dict(path=path,first=first,last=last,text=_squash(expanded),facts=here))
    return out


class Sources:
    def __init__(self,ws,spec,values):
        if not isinstance(values,dict) or not 1<=len(values)<=40:
            raise ValueError("列出本次实际引用的 facts。运行 sources 查看可选正文依据。")
        self.files=ev._Files(ws)
        parts=list(_lines(self.files,spec))
        records=ev._store(ws)
        targets=list(dict.fromkeys(row["claim"] for row in values.values()))
        audit=ev._audit(ws,records,targets,[],current_only=True)
        if not audit["ok"] or audit.get("superseded"):
            raise ValueError("正文计算或引用已失效，请先按 trace 重核。")
        self.facts={k:_resolve(records,parts,k,x) for k,x in values.items()}
        self.body=_body(parts,self.facts)
        self.used=set()
        self.locations={}

    def paragraph(self,items,field):
        """Find all components together. No stitching different decisions across sections."""
        keys={k for s in items.values() for k in MARK.findall(s)}
        if keys-set(self.facts):
            raise ValueError(f"{field} 有未核查的引用 {sorted(keys-set(self.facts))}。")
        terms={}
        for k,v in items.items():
            text=_plain(v,field+"."+k)
            remainder=MARK.sub("",text)
            if re.search(r"[{}]",remainder) or re.search(r"(?<![A-Za-z])[+\-−]?(?:\d|[.]\d)",remainder):
                raise ValueError(f"{field}.{k} 数值请用双大括号引用正文计算项，时段可用正文的原词。")
            if re.search(r"(?:[+−-]|\d)\s*\{\{|\}\}\s*[%‰\d]",v):
                raise ValueError("请保持正文数值的符号和单位，避免手工改写单位。")
            terms[k]=_squash(MARK.sub(lambda m:self.facts[m[1]]["label"],text))
        matches=[r for r in self.body if keys<=r["facts"] and all(_token(r["text"],s) for s in terms.values())]
        if not matches:
            raise ValueError(f"{field} 请在有效正文同一段保留相同表述、数值引用、时段及单位。"
                             "请勿拼接不同情形或替换决策方向。")
        self.locations[field]=[{k:r[k] for k in ("path","first","last")} for r in matches]
        self.used.update(keys)
        return terms

    def finish(self):
        if self.used!=set(self.facts):
            raise ValueError(f"以下计算量未实际引用 {sorted(set(self.facts)-self.used)}。")
        return dict(anchors=self.locations,facts=self.facts,
                    scope="核对当前正文的字面出处、单位、已登记计算路径和数值。句意、损失函数、因果关系和实际适用性仍须独立阅读。")


def synopsis(sources,title,abstract,lang):
    if not isinstance(title,dict) or set(title)!=set(TITLE) or not isinstance(abstract,dict) or set(abstract)!=set(ABSTRACT):
        raise ValueError(f"标题三项为 {TITLE}，摘要覆盖 {ABSTRACT}。")
    if lang not in ("zh","en"):
        raise ValueError("language 选 zh 或 en。")
    labels={k:sources.paragraph({k:v},"title_"+k)[k] for k,v in title.items()}
    statements={k:sources.paragraph({k:abstract[k]},"abstract_"+k)[k] for k in ABSTRACT}
    if (len(set(labels.values()))<3 or len(set(statements.values()))!=5 or
            not MARK.findall(abstract["finding"]) or not MARK.findall(abstract["check"]) or
            set(MARK.findall(title["finding"]))-set(MARK.findall(abstract["finding"]))):
        raise ValueError("请分别说明研究对象、方法、实算发现、定量检验与失效条件。标题数字须回到主要发现。")
    problem,method,finding=(labels[k].rstrip("。. ") for k in TITLE)
    if lang=="en":
        names=[f"{problem} with {method} — {finding}",f"{method} for {problem} — {finding}"]
    else:
        names=[f"基于{method}的{problem}研究——{finding}",f"{problem}中的{finding}——来自{method}的证据"]
    texts=[s if re.search(r"[.!?。！？]$",s) else s+("。" if lang=="zh" else ".") for s in statements.values()]
    summary=("" if lang=="zh" else " ").join(texts)
    return dict(ok=True,titles=names,abstract=summary,parts=statements,
                caution="仅为候选题名及摘录稿。读回限定词，核查题名是否夸大。使用年份、编号或其他原文条件时不得改成实算量。"
                        "正式入稿后仍须登记摘要 claim，核对引用及匿名页。",
                **sources.finish())


def _exhibit(sources,data):
    if not isinstance(data,dict) or data.get("type") not in ("compare","plan"):
        raise ValueError("exhibit 可选 compare 或 plan，也可不画。")
    kind=data["type"]
    if kind=="compare":
        if set(data)!={"type","label","items"} or not isinstance(data["items"],list) or not 2<=len(data["items"])<=3:
            raise ValueError("compare 提供同口径指标 label 与 2 至 3 个名称及值。")
        ids=[s["fact"] for s in data["items"]]
        if (len(set(ids))!=len(ids) or any(set(s)!={"label","fact"} for s in data["items"])):
            raise ValueError("请逐项提供不同的事实和对应标签。")
        # The label of the estimator must be stated explicitly beside the estimate in the body.
        head=_plain(data["label"],"label",65)
        series=[]
        for row in data["items"]:
            alias=row["fact"]
            name=_plain(row["label"],"类别",34)
            sources.paragraph({"metric":head,"item":name+" {{"+alias+"}}"},"comparison_"+alias)
            series.append(dict(label=name,fact=alias))
        facts=[sources.facts[k] for k in ids]
        if (len({f["check"] for f in facts})!=1 or len({f["pointer"] for f in facts})!=len(ids)
                or any(not f["pointer"].startswith("/scores/") or f["value"]<0 for f in facts)
                or max(f["value"] for f in facts)<=0 or len({r["label"] for r in series})!=len(ids)):
            raise ValueError("条形对照要求同一次复算的不同非负 scores、同一量纲、非零支撑。")
        if len({f["value"] for f in facts})!=len({f["display"] for f in facts}):
            raise ValueError("并列显示掩盖实际差异。请增加有效精度或改用文字说明。")
        return dict(type=kind,label=head,items=series)
    if not {"type","width","depth","label"}<=set(data) or set(data)-{"type","width","depth","label","bays"}:
        raise ValueError("plan 的 width、depth、可选 bays 均引用事实编号。")
    segments=data.get("bays",[])
    if not isinstance(segments,list) or len(segments)>4 or len(segments)==1:
        raise ValueError("分区可选，提供二至四段实测或设计宽度。")
    ids=[data["width"],data["depth"],*segments]
    facts=[sources.facts[k] for k in ids]
    if (len({r["unit"] for r in facts})!=1 or facts[0]["unit"] not in ("m","cm","mm","km","in","ft")
            or min(f["value"] for f in facts)<=0 or len({r["subproblem"] for r in facts})!=1):
        raise ValueError("方案图需要同一问的正长度和相同长度单位。")
    if segments and (not math.isclose(facts[0]["value"],math.fsum(f["value"] for f in facts[2:]),abs_tol=0,rel_tol=1e-12)
                     or not math.isclose(float(facts[0]["display"]),math.fsum(float(f["display"]) for f in facts[2:]),rel_tol=1e-12)):
        raise ValueError("各分区实算与标注宽度之和均需等于总宽度。")
    terms=dict(label=_plain(data["label"],"label",54),width="width {{"+ids[0]+"}}",depth="depth {{"+ids[1]+"}}")
    if segments:
        terms["bays"]="bays "+", ".join("{{"+v+"}}" for v in segments)
    sources.paragraph(terms,"dimensioned_plan")
    return dict(type=kind,label=terms["label"],width=ids[0],depth=ids[1],bays=segments)


def _decision(sources,content,prefs):
    required={"title","opening","actions","limits"}
    if (not isinstance(content,dict) or not required<=set(content)
            or set(content)-required-{"closing","exhibit"}):
        raise ValueError("需要 title、opening、actions、limits，可加 closing 和 exhibit。")
    letter=prefs["genre"]=="letter"
    if letter!=("closing" in content):
        raise ValueError("仅 Letter 使用 closing 写明回访或复核请求。")
    page={"title":_plain(content["title"],"title",100)}
    if re.search(r"[\d{}]",page["title"]):
        raise ValueError("请以简短的非定量议题作页眉，量化依据列在行动之后。")
    for k in ("opening","limits","closing"):
        if k in content:
            page[k]=sources.paragraph({k:content[k]},k)[k]
    actions=content["actions"]
    if not isinstance(actions,list) or not 1<=len(actions)<=2:
        raise ValueError("一页只放一项或两项关键建议。其余留在正文。")
    output=[]
    for i,row in enumerate(actions,1):
        if (not isinstance(row,dict) or set(row)!={"instruction","condition","reason","fallback"}
                or len(set(row.values()))<4 or not MARK.findall(row["reason"])):
            raise ValueError("每条建议分别给出 instruction、condition、reason（含复算项）和 fallback。")
        item=sources.paragraph(row,"action_"+str(i))
        if item["instruction"] in {z["instruction"] for z in output}:
            raise ValueError("请合并相同行动，按条件解释例外。")
        output.append(item)
    if "exhibit" in content:
        page["exhibit"]=_exhibit(sources,content["exhibit"])
    return dict(content=dict(page,actions=output),preference=prefs,**sources.finish())


def prepare(ws,spec,p):
    prefs=preference(spec["intake"].get("decision_page",{}))
    if not prefs:
        raise ValueError("本工作区未确认另外制作决策页。请先核对题面、读者与交付格式。")
    if set(p)!={"content","facts"}:
        raise ValueError("提交 content 与 facts。用 sources 查看所需计算项。")
    design = _decision(Sources(ws,spec,p["facts"]),p["content"],prefs)
    covered = {v.get("subproblem") for v in design["facts"].values() if v.get("subproblem")}
    if prefs["coverage"] == "all":
        model_path = ev._path(ws, "MODEL_DESIGN.json")
        required = set(ev._Files(ws).json("MODEL_DESIGN.json")) if model_path.is_file() else set()
        required = {x for x in required if re.fullmatch(r"q[0-9A-Za-z_-]+", str(x))}
    else:
        required = set(prefs["coverage"])
    if required - covered:
        raise ValueError("决策页声明的题号没有全部出现在已绑定事实中。请补充证据或缩小 coverage。")
    design["coverage_found"] = sorted(covered)
    return design


def run(ws,spec,p):
    op=p.get("op","sources")
    payload={k:v for k,v in p.items() if k!="op"}
    if op=="sources":
        ev._only(payload,set())
        return _inventory(ws,ev._store(ws),list(_lines(ev._Files(ws),spec)))
    if op=="synopsis":
        ev._only(payload,{"title","abstract","language","facts"})
        return synopsis(Sources(ws,spec,p["facts"]),p["title"],p["abstract"],p["language"])
    if op in ("proof","accept","audit"):
        from . import decision_page
        return decision_page.run(ws,spec,op,payload)
    raise ValueError(f"可用操作 {guide()['operations']}。")

"""Compare research opportunities before choosing a topic. Scores describe stated constraints."""
from __future__ import annotations

import re

SKILLS=("mechanism","optimization","statistics","writing")
CRITERIA=("data_readiness","cleanup","platform","tractability","explanation","visual","fit","testability")
WEIGHTS={
    "completion":(20,14,16,15,8,4,14,9),
    "depth":(12,8,10,10,14,8,18,20),
    "communication":(12,7,10,10,17,12,14,18),
}
TARGETS={"保奖":"completion","国一":"depth","O奖":"communication","O":"communication"}
DEMAND={
    "mechanism":r"反应|机理|守恒|微分|热传|力学|传播|动力|边界|mechanis|motion|flow|dynamics?|diffusion",
    "optimization":r"规划|约束|分配|路径|网络|调度|资源|最优|优化|allocation|optimi|rout|network|scheduling",
    "statistics":r"预测|估计|分类|测量|概率|误差|抽样|回归|评价|检验|forecast|predict|classif|infer|estimat|regress|statistic",
    "writing":r"英文|非专业|建议|备忘|信件|管理层|决策者|利益相关|memo|letter|brief|recommendation|executive"
}
LABELS=dict(zip(CRITERIA,("数据可用性","清洗可行性","平台独立性","建模可行性","可解释性","图表表达","团队匹配","独立验证空间")))
TOPIC={"id":"A","description":"带时间窗的约束分配。需可行性复算。","data":"available","cleanup_risk":1,
       "platform":"none","barrier":3,"explanation":3,"visual":3,"testability":4,"requires":{"optimization":4},
       "basis":"已核对字段、单位和约束，存在小规模可枚举实例。"}
EXAMPLE={"mode":"topic_triage","goal":"depth","team":dict(zip(SKILLS,[2,4,3,2])),
         "topics":[TOPIC,{"id":"B","description":"预测与趋势解释，需外部实时仿真","platform":"unknown"}]}


def guide():
    return dict(name="多题横评决策表",parameters=dict(goal=list(WEIGHTS)+list(TARGETS),team=SKILLS,
        scale="对能力、门槛、清洗风险和正向评价均用 0–4，4 表示最高。未知留空。",
        data=["available","partial","missing","not_needed","unknown"],
        platform=["none","ready","limited","blocked","unknown"],
        optional=["eligible","requires","hours_min","basis","verification"]),
        example=EXAMPLE,description="以队伍能力和目标做约束筛查、条件排序、缺口追问及权重敏感性复核。无项目写入。")


def _number(value,name):
    if type(value) is not int or value not in range(5):
        raise ValueError(f"{name} 请用 0 至 4 的整数，未知时省略。")
    return value


def _levels(data):
    if not isinstance(data,dict) or not data or set(data)-set(SKILLS):
        raise ValueError("队伍能力和题目要求只使用 "+", ".join(SKILLS))
    return {k:_number(x,k) for k,x in data.items()}


def _index(levels,weights):
    low=sum(w*(v or 0) for v,w in zip(levels,weights))
    high=low+sum(4*w for v,w in zip(levels,weights) if v is None)
    return [round(low/4,2),round(high/4,2)]


def _assess(t,team,goal,budget):
    if (not isinstance(t,dict) or set(t)-set(TOPIC)-{"eligible","hours_min","verification"} or
            not isinstance(t.get("id"),str) or not re.fullmatch(r"[\w-]{1,30}",t["id"]) or
            not isinstance(t.get("description"),str) or not 3<=len(t["description"].strip())<=25000):
        raise ValueError("请逐题提供 id、description 和可核实的条件。")
    text=t["description"]
    unknown=[]
    blocks=[]
    clues={k:m.group(0) for k,r in DEMAND.items() if (m:=re.search(r,text,re.I))}
    inferred="requires" not in t
    required={k:3 for k in clues} if inferred else _levels(t["requires"])
    if inferred:
        unknown.append("按任务词初估能力需求，请核对各维度及难度。")
    data=t.get("data","unknown")
    platform=t.get("platform","unknown")
    availability={"available":4,"partial":2,"missing":0,"not_needed":4,"unknown":None}
    readiness={"none":4,"ready":3,"limited":1,"blocked":0,"unknown":None}
    if data not in availability or platform not in readiness:
        raise ValueError("数据或平台状态不明确。请查看 topic_triage 参数。")
    risk=t.get("cleanup_risk")
    barrier=t.get("barrier")
    if data=="not_needed" and risk not in (None,0):
        raise ValueError("无数据的题目不能同时有清洗风险。")
    gaps={k:required[k]-team[k] for k in required if k in team and required[k]>team[k]}
    fit=None
    if required and required.keys()<=team.keys():
        # The weakest required capability can be decisive in a small team.
        fit=4-max(gaps.values(),default=0)
    if t.get("eligible",True) is False:
        blocks.append("不符合给定参赛资格。")
    if type(t.get("eligible",True)) is not bool:
        raise ValueError("eligible 应为布尔值。")
    if data=="missing":
        blocks.append("当前拿不到必需数据。")
    if platform=="blocked":
        blocks.append("必要的实测平台无法调用。")
    if platform=="unknown" and re.search(r"(?:接口|仿真器|在线提交|实时|live|api\b|server|simulator)",text,re.I):
        unknown.append("题面疑似需要外部接口。核对权限、限额、截止、替代验证是否有效。")
    hours=t.get("hours_min")
    if hours is not None and (type(hours) not in (int,float) or not 0<hours<=87600):
        raise ValueError("hours_min 应为完成全部必需环节的正数小时。")
    if budget is not None and hours is not None and hours>budget:
        blocks.append("最低所需时间已超过可用时间。")
    elif budget is not None and hours is None:
        unknown.append("核算最小可交付方案所需时间。")
    levels=[availability[data],4 if data=="not_needed" else None if risk is None else 4-_number(risk,"cleanup_risk"),
            readiness[platform],None if barrier is None else 4-_number(barrier,"barrier"),
            t.get("explanation"),t.get("visual"),fit,t.get("testability")]
    for key,v in zip(CRITERIA,levels):
        if v is None:
            unknown.append("待确认"+LABELS[key])
        else:
            _number(v,key)
    for k in ("basis","verification"):
        if k in t and (not isinstance(t[k],str) or not t[k].strip()):
            raise ValueError(f"{k} 请填写依据或省略。")
    if not t.get("basis"):
        unknown.append("核对评分依据、题面要求和附件字段。")
    if not t.get("verification"):
        unknown.append("找一个可独立复核的小实例、留出样本或极限情形。")
    scenarios={k:_index(levels,weights) for k,weights in WEIGHTS.items()}
    return dict(id=t["id"],basis=t.get("basis"),verification=t.get("verification"),
                data=data,platform=platform,cleanup_risk=risk,barrier=barrier,requires=required,
                inferred_from=clues if inferred else {},gaps=gaps,levels=dict(zip(CRITERIA,levels)),
                blocked=blocks,questions=unknown,scenarios=scenarios,range_100=scenarios[goal],
                status="blocked" if blocks else "provisional" if unknown else "assessed")


def compare(request):
    try:
        if set(request)-{"topics","goal","team","hours","mode"}:
            raise ValueError("选题请提供 topics、team、goal 和可选 hours。")
        topics=request["topics"]
        team=_levels(request["team"])
        raw=request["goal"].strip().replace(" ","")
        goal=TARGETS.get(raw,raw)
        hours=request.get("hours")
        if (not isinstance(topics,list) or not 2<=len(topics)<=20 or goal not in WEIGHTS
                or (hours is not None and (type(hours) not in (int,float) or not 0<hours<=87600))):
            raise ValueError("请提供 2 至 20 道备选题、目标与有效的时间预算。")
        rows=[_assess(t,team,goal,hours) for t in topics]
        if len({r["id"].casefold() for r in rows})!=len(rows):
            raise ValueError("题号不能重复。")
        rows.sort(key=lambda r:(bool(r["blocked"]),-r["range_100"][0],r["id"]))
        eligible=[r for r in rows if not r["blocked"]]
        def leading(mode):
            if not eligible:
                return []
            bound=max(r["scenarios"][mode][0] for r in eligible)
            return sorted(r["id"] for r in eligible if r["scenarios"][mode][1]>=bound)
        sensitivity={s:leading(s) for s in WEIGHTS}
        shortlist=sensitivity[goal]
        winner=next((r["id"] for r in eligible if shortlist==[r["id"]] and r["status"]=="assessed"),None)
        lines=["| 题目 | 数据 | 清洗 | 平台 | 建模 | 解释 | 图表 | 匹配 | 验证 | 综合范围 | 状态 |",
               "|---|---|---|---|---|---|---|---|---|---|---|"]
        for r in rows:
            values=["?" if v is None else str(v) for v in r["levels"].values()]
            lines.append("| "+" | ".join([r["id"],*values,"–".join(map(str,r["range_100"])),r["status"]])+" |")
        return dict(ok=True,goal=goal,shortlist=shortlist,recommended=winner,rows=rows,table="\n".join(lines),
                    weights=dict(zip(CRITERIA,WEIGHTS[goal])),alternative_goals=sensitivity,
                    next="先解决阻断条件。" if not eligible else "按问题清单查缺口，再由队伍决定选题。",
                    scope="各列是正向的 0–4 评分，仅反映声明和待复核估计。未知项给出最坏至最好范围，硬约束优先。目标只改变权重，不能估计获奖概率。")
    except (KeyError,AttributeError,TypeError,ValueError) as exc:
        return dict(ok=False,error=str(exc),guide=guide())

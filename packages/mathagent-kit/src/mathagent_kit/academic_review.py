"""Independent checks of visible arguments, arithmetic and claimed directions.

Only explicit calculation errors or contradictions of the linked comparison
are blocking. Potentially different scenarios need a reader, not a verdict.
"""
from __future__ import annotations

from decimal import Decimal
import re

_NUM = r"(?:\d{1,3}(?:,\d{3}){1,5}|\d{1,18})(?:\.\d{1,15})?"
_UNIT = r"万元|亿元|元|千米|公里|米|秒|小时|分钟|天|度|吨|件|次|kWh|MWh|kW|MW|km|kg|mm|cm|ms|min|s|m|h|℃|°C|%"
_DOWN = r"降幅|降(?:低|少)?|减少|下降|缩短|节省|reduction|decrease(?:d)?|drop(?:ped)?"
_UP = r"增幅|增加|提高|上升|提升|增长|increase(?:d)?|improve(?:d)?|rise"
_CHANGE = re.compile(
    rf"(?:从|由|\bfrom\s+)\s*({_NUM})\s*({_UNIT})?\s*"
    rf"(?:增加|降低|减少|提高|上升|下降|变化|提升|降|增|变|升)?(?:至|为|到|to)\s*"
    rf"({_NUM})\s*({_UNIT})?\s*[，,、;；(（]?\s*"
    rf"(?:相对|累计|总体|relative\s+)?({_DOWN}|{_UP})(?:了|为|达|约|幅度|by| of)?\s*"
    rf"({_NUM})\s*(%|个?百分点)", re.I)
_FRACTION = re.compile(
    rf"(?<![\d,.])({_NUM})\s*(?:次|个|组|例|条|项|份)\s*"
    r"(?:随机|独立|重复|测试|试验|实验|仿真|运行|样本|场景|案例|任务|观测|记录|预测){1,5}"
    rf"(?:中|里|内)?[，,\s]*(?:其中|有|共|累计)?\s*"
    rf"(?:({_NUM})\s*(?:次|例|组|条|项|个)?\s*(成功|失败|通过|命中|违约|失效)|"
    rf"(成功|失败|通过|命中|违约|失效)\s*({_NUM})\s*(?:次|例|组|条|项|个)?)"
    rf"[，,\s]*(?:故|即|因此|对应|实际|样本)*(成功|失败|通过|命中|违约|失效)率(?:为|等于|达|约为|约|=|：)?\s*({_NUM})\s*%")
_NEG = re.compile(r"(?:不能|不足以|未能|不能据此|并未|并非|无法|没有|尚未|不宜|未证明|不应|未曾|"
                  r"\b(?:not|never|cannot|insufficient)\b)[^，。！？；,;.!?\n]{0,20}$", re.I)
_QUALIFIED = re.compile(r"近似|假设|假如|例如|假定|预计|目标|若|倘若|假想|并非|未必|不应|无法|不能|假说|"
                        r"约|至少|至多|超过|接近|不低于|不足|多于|少于|上限|下限|about|approx", re.I)


def _interval(value):
    """Rounding envelope under the reported final digit, including integer displays."""
    x = Decimal(value.replace(",", ""))
    half = Decimal(5).scaleb(x.as_tuple().exponent - 1)
    return x - half, x + half


def _outside(value, low, high):
    a, b = _interval(value)
    return high < a or low > b


def _arithmetic(s, path, n, emit):
    for m in _CHANGE.finditer(s):
        a, au, b, bu, direction, pct, suffix = m.groups()
        if (au and bu and au != bu) or (suffix != "%" and (bu or au) != "%"):
            continue
        low_a, high_a = _interval(a)
        low_b, high_b = _interval(b)
        if suffix != "%":
            low, high = low_b-high_a, high_b-low_a
        elif low_a > 0:
            low, high = 100*(low_b/high_a-1), 100*(high_b/low_a-1)
        else:
            emit("relative_zero_baseline", "warning", "基准显示为零，无法可靠复算相对变化。给出未舍入值或绝对差。",
                 path, n, excerpt=m[0])
            continue
        # "Improved" can describe either sign, depending on the objective.
        # Accept the favourable magnitude in either direction for this wording.
        ambiguous = bool(re.fullmatch(r"improve(?:d)?|提升",direction,re.I))
        if ambiguous and not _outside(pct,-high,-low):
            continue
        if re.fullmatch(_DOWN, direction, re.I) or (ambiguous and high<0):
            low, high = -high, -low
        if _outside(pct, low, high):
            uncertain = _QUALIFIED.search(s[max(0, m.start()-12):m.end()])
            emit("relative_change_mismatch", "warning" if uncertain else "error",
                 f"按显示精度放宽舍入后，{direction}范围为 [{low:.6g}, {high:.6g}]{suffix}。核对分母、方向与百分点。",
                 path, n, excerpt=m[0], admissible_range=[str(low),str(high)])
    for m in _FRACTION.finditer(s):
        total, first, event, second_event, last, rate, pct = m.groups()
        if (event or second_event) != rate:
            continue
        x, count = Decimal((first or last).replace(",", "")), Decimal(total.replace(",",""))
        if not count or x != x.to_integral_value() or count != count.to_integral_value():
            continue
        actual = 100 * x / count
        if max(abs(x),abs(count)) > 10**18 or (x <= count and not _outside(pct, actual, actual)):
            continue
        uncertain = _QUALIFIED.search(s[max(0, m.start()-12):m.end()])
        emit("observed_rate_mismatch", "warning" if uncertain else "error",
             f"按给出的{rate}次数与总数复算为 {actual:.8g}%，请核对分母及失败样本。",
             path, n, excerpt=m[0], numerator=int(x), denominator=int(count))


# These are questions for a reviewer. An independent reference, a proof, or a
# different experimental scope can resolve them without editing a correct claim.
_JUMPS = (
    ("numerical_vs_physical",
     r"(?:网格(?:收敛|加密|细化)|数值(?:收敛|一致|自洽)|残差(?:极小|接近零)|守恒(?:残差|误差))"
     r".{0,38}?(?:证明|证实|保证|验证了).{0,18}?(?:物理(?:真实性|准确|可靠)|真实(?:系统|工况)|符合实际|模型真实)",
     "收敛检验回答给定方程是否算稳。列出独立实测或解析参照、边界假设及误差，区分数值误差与模型偏差。"),
    ("internal_check_vs_optimality",
     r"(?:对账|费用复算|成本复算|复算误差|约束残差|可行性验证).{0,32}?(?:证明|证实|保证|说明).{0,16}?(?:最优|无改进空间)",
     "可行性和账目复算不能给出最优界。核对同一信息集下的界、间隙、停止原因或更优可行解。"),
    ("discrete_vs_continuous",
     r"(?:离散点|相同顶点|同一顶点|多边形|顶点枚举).{0,42}?(?:证明|证实|说明|保证).{0,23}?(?:连续|圆弧|曲面).{0,20}?(?:精确|无误差|完全一致|严格成立)",
     "两个离散算法可能共享同一几何近似。给出独立的连续参照、曲率误差界或加密误差。"),
    ("causal_interpretation",
     r"(?:相关系数|皮尔逊相关|相关性检验|显著相关|高相关性).{0,32}?(?:证明|证实|表明|说明).{0,16}?(?:因果|直接导致|必然导致)",
     "核对混杂因素、时间顺序与识别假设。只有相关证据时，应限定为关联并讨论反向解释。"),
    ("algorithm_stack_claim",
     r"(?:将|通过|基于|结合|融合|集成|串联).{0,60}?(?:串联|组合|结合|融合|集成|叠加).{0,26}?(?:创新点|具有创新|实质创新|首次实现|首创)",
     "指出既有方法的具体失效机制、修改的公式或决策规则，以及去掉该修改后哪项指标会退化。检查同预算对照和独立文献依据。"),
    ("unqualified_precision",
     r"(?:外推|长期预测|预测时长|预计耗时|预测结果).{0,28}?\d+\.\d{4,}\s*(?:小时|分钟|秒|天|万元|元|h\b|s\b)",
     "区分数值输出精度与外推精度。核对观测窗口、模型误差与敏感参数范围，按预测区间决定有效数字。"),
)
_JUMPS = [(code,re.compile(pattern,re.I),advice) for code,pattern,advice in _JUMPS]

# Compare named measurements only. Different questions, conditions, units or
# versions can explain discrepancies, so this evidence is advisory.
_MEASURE = re.compile(
    rf"(?<![a-zA-Z])(RMSE|MAPE|MAE|MSE|总成本|总费用|最坏可听距(?:离)?|逸出距离|平均耗时|平均时长|"
    rf"成功率|清除率|失效率|准确率|均方根误差|平均绝对误差)"
    rf"(?:\s*(?:为|是|等于|达|约|=|[:：]|达到|约为|is))?\s*({_NUM})\s*({_UNIT})?(?!\.\d|[\dA-Za-z])", re.I)
_STATES = re.compile(rf"(?<![.,\d])({_NUM})(万?)\s*(?:组|次|个)\s*(?:对抗状态|网格穷举|状态检验|网格状态)")
_TARGET = re.compile(r"(图|表|Fig(?:ure)?\.?|Table)\s*(\d+)\s*(?:[(（]([a-zA-Z])[)）])?", re.I)
_QUESTION = re.compile(r"(?:问题\s*|第\s*(?=[\d一二三四五六七八九十]{1,2}\s*[问题])|[Qq])([1-9]\d?|[一二三四五六七八九十])")
_MAP = {"均方根误差":"rmse", "平均绝对误差":"mae", "最坏可听距离":"最坏可听距"}
_CODE = re.compile(r"\\(?:lstinputlisting|inputminted)(?:\s*\[[^\]]*\])?(?:\{python\})?\s*\{([^{}]+\.py)\}")
_STAGE = re.compile(r"^#{1,6}\s*|^\\(?:chapter|(?:sub)*section)\*?\{")


def _comments(files, docs):
    """Read comments in explicitly included Python appendices, never execute them."""
    import io
    import tokenize
    seen = set()
    for s in docs.values():
        for name in _CODE.findall(s):
            name = name.removeprefix("./").removeprefix("../")
            if not name.startswith("code/") or name in seen or len(seen)>=32:
                continue
            seen.add(name)
            try:
                p = files.path(name)
                if not p.is_file() or p.stat().st_size > 2_000_000:
                    continue
                text = files.read(name, text=True)
                for token in tokenize.generate_tokens(io.StringIO(text).readline):
                    if token.type == tokenize.COMMENT or (token.type == tokenize.STRING and
                                                         token.string.startswith(('"""',"'''"))):
                        for offset, line in enumerate(token.string.splitlines()):
                            yield name, token.start[0]+offset, line
            except (ValueError, OSError, SyntaxError, tokenize.TokenError):
                continue


def _question(raw, default=None):
    match = _QUESTION.search(raw)
    if not match:
        return default
    return match[1] if match[1].isdigit() else str("一二三四五六七八九十".index(match[1])+1)


def _measures(s):
    for m in _MEASURE.finditer(s):
        metric = m[1].casefold()
        yield _MAP.get(metric,metric), (m[3] or "").casefold(), _interval(m[2]), m[0]
    for m in _STATES.finditer(s):
        factor = 10000 if m[2] else 1
        yield "状态数","",tuple(v*factor for v in _interval(m[1])),m[0]


def _plain(s):
    s = s.replace(r"\%", "%").replace("％","%").replace("，",",")
    s = re.sub(r"\\(?:textbf|text|mathrm|mathbf|emph)\{([^{}]*)\}",r"\1",s)
    return s.replace("$","").replace("**","").replace("~"," ")


_FLOAT = re.compile(r"\\begin\{(figure\*?|table\*?)\}(.*?)\\end\{\1\}", re.S)
_CAPTION = re.compile(r"\\caption\s*(?:\[[^\]]*\])?\s*\{((?:[^{}]|\{(?:[^{}]|\{[^{}]*\})*\})*)\}")
_REF = re.compile(r"\\(?:ref|autoref|[cC]ref)\*?\s*\{([^,{}]+)\}")


def _tex_captions(docs, lines, emit, variables):
    """Compare caption values against explicit references to that exact float."""
    from .bindings import TEX
    def literal(text):
        return _plain(TEX.sub(lambda m: variables.get(m[1],m[0]), text))

    active = {(name, n) for name, n, _ in lines}
    captions, references = {}, {}
    for name, text in docs.items():
        for block in _FLOAT.finditer(text):
            labels = re.findall(r"\\label\{([^{}]+)\}", block[2])
            captions_found = list(_CAPTION.finditer(block[2]))
            if len(labels) != 1 or len(captions_found) != 1:
                continue
            cap = captions_found[0]
            line = 1 + text.count("\n", 0, block.start(2) + cap.start())
            if (name, line) in active:
                captions[labels[0]] = (name, line, literal(cap[1]))
        # A caption mentioning its own label is not analysis in the body.
        body = _FLOAT.sub(lambda m: "\n" * m[0].count("\n"), text)
        for n, line in enumerate(body.splitlines(), 1):
            if (name, n) not in active:
                continue
            for sentence in re.split(r"[。；;！？]|\.\s+(?=[A-Z])", line):
                labels = _REF.findall(sentence)
                if len(labels) == 1:
                    references.setdefault(labels[0], []).append((name, n, literal(sentence)))
    for label, (name, n, caption) in captions.items():
        measures = list(_measures(caption))
        if measures and label not in references:
            emit("caption_needs_interpretation", "warning",
                 "图表题含定量结论，未找到明确指向它的正文引用。请解释该结果回答了哪一问、比较条件和局限。",
                 name, n, target=label)
        for path, line, sentence in references.get(label, []):
            for metric, unit, (a,b), excerpt in _measures(sentence):
                peers = [(x, y, term) for k, u, (x,y), term in measures if k == metric and u == unit]
                if peers and all(b < x or a > y for x, y, _ in peers):
                    emit("caption_measurement_conflict", "warning",
                         "正文与所引图表题中同名指标的舍入范围不相交。核对版本、样本和比较对象。",
                         path, line, target=label, metric=metric, excerpt=excerpt,
                         counterpart=dict(path=name, line=n, excerpt=peers[0][2]))


def _variables(ws, main):
    """Only substitute the kit's generated decimal literals. No TeX execution."""
    from . import bindings, evidence, manuscript

    files = evidence._Files(ws)
    if main != "paper/main.tex" or not files.path(bindings.MACROS).is_file():
        return {}
    raw = manuscript._source(files, main, full=True)
    if not re.search(r"\\input\s*\{(?:\./)?_generated/vars(?:\.tex)?\}",raw):
        return {}
    rendered = files.read(bindings.MACROS, text=True)
    return dict(re.findall(r"\\csname maVal("+bindings.NAME+r")\\endcsname\{(-?\d+(?:\.\d+)?)\}",rendered))


def examine(ws, main, lines, emit):
    """Audit one active manuscript. Ignore unused sections and boilerplate code."""
    from .bindings import TEX
    variables = _variables(ws, main)
    sheet = {}
    seen = set()
    stage, group = "body", None
    context = []
    for path, n, line in lines:
        if path.endswith(".md") and re.match(r"^#{1,6}\s*(?:\d+[.、 ]*)?(?:参考文献|references|bibliography)\s*$", line,re.I):
            break
        if r"\begin{thebibliography}" in line:
            break
        s = _plain(TEX.sub(lambda x: variables.get(x[1],x[0]), line) if variables else line)
        if _STAGE.match(s) or re.search(r"\\(?:begin|end)\{abstract\}", s):
            if re.search(r"摘要|abstract|summary",s,re.I) and r"\end{abstract}" not in s:
                stage = "abstract"
            elif re.search(r"结论|总结|conclusions?",s,re.I):
                stage = "conclusion"
            else:
                stage = "body"
            group = _question(s)
        for sentence in re.split(r"[。；;！？]|\.\s+(?=[A-Z])", s):
            if not sentence.strip():
                continue
            _arithmetic(sentence, path, n, emit)
            for code, pattern, advice in _JUMPS:
                m = pattern.search(sentence)
                if m and not _NEG.search(sentence[:m.start()]) and not _NEG.search(m[0]):
                    emit(code,"warning",advice,path,n,excerpt=m[0][:165])
            if any(c.isdigit() for c in sentence):
                context.append((path,n,sentence,_question(sentence,group),stage))

    if main.endswith(".tex"):
        try:
            from . import evidence, manuscript
            files = evidence._Files(ws)
            docs = manuscript._sources(files, main)
            _tex_captions(docs, lines, emit, variables)
            for name, n, line in _comments(files, docs):
                q = re.search(r"(?i)(?:problem|q)[_-]?(\d+)",name)
                context.append((name,n,_plain(line),_question(line,q[1] if q else None),"appendix"))
        except (ValueError,OSError):
            # A partial audit of an inaccessible chapter must be visible.
            emit("appendix_comparison_unavailable","warning","无法读取全部章节，需人工核对附录代码和正文中的实验条件。",main)
    for path,n,s,subject,stage in context:
        targets = list(_TARGET.finditer(s))
        target = ""
        if len(targets)==1:
            k = targets[0]
            target = ("表" if k[1] in ("表","Table") else "图")+k[2]+(k[3] or "").lower()
        for metric,unit,(lo,hi),quote in _measures(s):
            link = (path,n,quote)
            for key in ((metric,unit,target), (metric,unit,"")) if target else ((metric,unit,""),):
                samples = sheet.setdefault(key,[])
                for oldlo,oldhi,prior,role,other in samples:
                    if subject and prior and subject!=prior or (other,link) in seen or link==other:
                        continue
                    if not key[2] and (role==stage or
                           (role not in ("abstract","conclusion") and stage!="appendix")):
                        continue
                    if lo<=oldhi and hi>=oldlo:
                        continue
                    seen.add((other,link))
                    emit("measurement_needs_reconciliation","warning",
                         "同名指标的显示精度区间不相交。检查是否为不同场景、单位或版本，标注口径并回查计算文件。",
                         path,n,excerpt=quote,metric=metric,target=key[2],
                         counterpart={"path":other[0],"line":other[1],"excerpt":other[2]})
                    break
                if len(samples)<8:
                    samples.append((lo,hi,subject,stage,link))


def compare_claims(records):
    """Read registered comparisons independently of the author's conclusion."""
    for key, record in records.items():
        if record.get("kind") != "claim":
            continue
        p = record.get("payload",{})
        if p.get("quantity") != "improvement_pct":
            continue
        record_id = p.get("comparison")
        comparison = records.get(record_id,{}).get("details",{})
        rid = p.get("run_id")
        run = comparison.get("runs",{}).get(rid,{})
        paired = comparison.get("paired",{}).get(rid) or {}
        metric = comparison.get("metric","")
        gain = run.get("improvement_pct")
        if not metric or gain is None:
            continue
        displayed = record["details"]["displayed"]
        if displayed.startswith("-") or float(displayed.rstrip("%"))==0:
            continue
        # Match the actual metric and number in the same phrase. Inferring
        # direction from an unrelated metric elsewhere would give false alarms.
        direction = re.compile(rf"(?<![A-Za-z0-9_]){re.escape(metric)}\s*(?:相对|平均)?\s*"
                               rf"({_DOWN}|{_UP})(?:了|达|为|约|by)?\s*{re.escape(displayed[:-1])}\s*%",re.I)
        for loc in record["details"]["locations"]:
            quote = _plain(loc["quote"])
            where = dict(id=key,comparison=record_id,run_id=rid,path=loc["path"],line=loc["line"],excerpt=quote[:160])
            match = direction.search(quote)
            if match and not _NEG.search(quote[:match.start()]):
                decrease = bool(re.fullmatch(_DOWN,match[1],re.I))
                if decrease != comparison["lower_is_better"] and not re.fullmatch(
                        r"improve(?:d)?|提升", match[1], re.I):
                    yield dict(code="metric_direction_reversed",severity="error",
                               message="改进百分比对应的指标变化方向与原句相反，核对基准和候选的原始值。",**where)
            if (paired.get("gain_survives_one_deletion") is False and
                    re.search("稳定改善|稳定优于|稳健提升|鲁棒性强|stable improvement",quote,re.I) and
                    not _NEG.search(quote)):
                yield dict(code="gain_depends_on_one_case",severity="warning",
                           message="移除单个最大贡献样本后不再有正收益。请报告最差表现、异质性与稳健性限制。",
                           largest_gain_case=paired.get("largest_gain_case"),**where)
            universal = re.search(
                r"(?:全部|所有|每(?:一)?个|每(?:一)?组)(?:测试|验证|留出)?(?:样本|场景|时点|案例)"
                r"(?:上|中|下)?(?:均|都|全部|始终)(?:优于|胜过|有改进|得到改进)",quote)
            if universal and not _NEG.search(quote[:universal.start()]) and paired:
                if paired["losses"] or paired["ties"]:
                    yield dict(code="paired_counterexample",severity="warning",
                               message="逐样本比较存在退化或持平。明确对照对象，并讨论最差样本和适用边界。",
                               unit=paired.get("unit"), losses=paired["losses"],ties=paired["ties"],
                               worst_case=paired.get("worst_case"),worst_gain=paired.get("worst_gain"),**where)


# Organize the manuscript around the evidence needed by its intended reader.
_EXHIBITS = {
    "prediction": "时间截点、留出样本、逐折误差和区间校准。列最强可行参照及失效段。",
    "classification": "样本分层、类别基率、错分交叉表、阈值选择与独立校准。",
    "optimization": "变量、单位与约束。列可行性回代、活跃约束、替代方案、并列及资源冲击。",
    "mechanism": "状态和量纲、推导、初边值、参数范围及来源、守恒或独立推导。",
    "dynamics": "时序更新、稳定性定义、恢复路径、冲击时机与结构参数反例。",
    "evaluation": "指标方向、权重依据、代理与目标联系、归一化前后数值和排名翻转。",
    "policy": "识别目标、样本来源与匹配表、共同支撑、混杂、反事实和可执行条件。",
    "scenario": "区分观测和情景。列参数区间、依赖结构、抽样实现和结论翻转边界。",
    "theory": "命题、量词、定义域、证明依赖与边界反例。数值例证单列。",
    "description": "总体与样本、缺失、指标定义、来源、关键汇总表及外推边界。",
    "change": "两期测量规则、零变化对照、时空配准、可见范围及误报漏报。",
}
_INFERENCE_ALERTS = (
    ("scenario_as_probability", r"(?:情景|场景|模拟|仿真|scenarios?|simulation|draws?).{0,110}(?:实际|现实|真实|real.world|actual).{0,25}(?:概率|probability|chance)",
     "区分设定范围内的试验比例与实际概率。请提供抽样机制、代表性和校准证据。"),
    ("relative_absolute_loss", r"(?:亏损|赔钱|lose money|loses money|net loss|unprofitable)",
     "核对决策文书中的盈亏。相对参照下降仍可能净收益为正，需列绝对净值和比较基准。"),
    ("internal_evidence_reference", r"(?:accompanying|attached|provided|supplied|see|参见|见另附|随附).{0,36}(?:README|manifest|清单|\.json\b|\.csv\b)|(?:\.\./|\.mh/)(?:evidence|records|results)/",
     "确认评委实际可见的文件。仅交论文时应给出来源编号、关键输入、匹配表和复算步骤。"),
    ("uncalibrated_decision", r"(?:recommend|建议|should|应当|应将).{0,45}(?:budget|threshold|补贴|单价|预算|阈值).{0,34}\d+\.\d+",
     "核对建议的适用对象、替代方案、成本与校准。列出会改变建议的输入，情景数值须说明适用范围。"),
    ("precision_as_validation", r"(?:复算一致|数值一致|精度达|machine precision).{0,32}(?:证明|验证了|proves?).{0,28}(?:有效|可靠|适用|valid|accuracy)",
     "计算一致性不能证明模型适用。请提供能推翻核心主张的独立检验。"),
)


def plan(spec, lines=(), emit=None):
    """Give per-question evidence priorities without allocating arbitrary page quotas."""
    rules = spec.get("official_rules") or {}
    intake = spec.get("intake") or {}
    questions = {}
    for q, cfg in (intake.get("subproblem_plans") or {}).items():
        kind = cfg.get("paradigm")
        questions[q] = {"paradigm": kind, "evidence": _EXHIBITS.get(kind, "按题面目标定位证据、直接检验和限制。"),
                        "validation": cfg.get("validation"), "baseline": cfg.get("baseline")}
    priorities = ["首页摘要交代任务、方法、结果量级和适用边界。", "先给出最能改变判断的推导、原始依据和失败条件。",
                  "按问题共用的机制合并说明，保留必要的输入、参数、对照与失败案例。"]
    if rules.get("support") == "pdf_only":
        priorities.append("单份论文应能脱离工作区复核。优先补必要输入表、算法与种子、结果分解。")
    if rules.get("documents"):
        priorities.append("面向指定读者写作。列建议成立的条件、代价及证据不足时可采取的核查。")
    out = dict(questions=questions, priorities=priorities, documents=rules.get("documents", []),
               max_body=rules.get("body_page_limit"), max_total=rules.get("total_page_limit"))
    if not lines or not emit:
        return out
    text = "\n".join(s for _, _, s in lines)
    previous = ""
    for path, n, s in lines:
        for code, pat, tip in _INFERENCE_ALERTS:
            m = re.search(pat, previous+" "+s, re.I)
            if m and m.end()>len(previous) and not _NEG.search(m[0]) and not _NEG.search((previous+" "+s)[:m.start()]):
                emit(code,"warning",tip,path,n,excerpt=m[0][:150])
        previous = s[-130:]
    first = lines[0][0]
    if len(text) >= 400:
        tabulated = re.search(r"\\(?:begin\{(?:tabular|table|longtable)|input\{[^}]*table)|(?m:^\s*\|.+\|)",text,re.I)
        if not tabulated and any(p["paradigm"] in {"prediction","evaluation","classification","optimization","policy","scenario"}
                                 for p in questions.values()):
            emit("evidence_table_review","warning","未识别关键输入、参数或结果表。核对读者能否从成稿重建核心判断。",first)
        if len(re.findall(r"(?:无法|局限|限制|cannot|unable|limitations?)",text,re.I)) >= 3 and not re.search(
                r"替代|对照|消融|反例|推导|alternative|ablat|counterexample|deriv|baseline",text,re.I):
            emit("limitations_without_test","warning","多处说明局限，仍需交代哪些已用替代数据、反例或敏感性检验处理。",first)
        if re.search(r"随机种子|random seed|\bseed\s*[=:]?\s*\d+",text,re.I) and not re.search(
                r"(?i)NumPy|SciPy|PCG\d+|Mersenne|MT19937|rng\(|随机数生成器|随机算法",text):
            emit("random_generator_unspecified","warning","列明随机数生成算法、软件版本、种子、抽样和重复规则。",first)
    return out

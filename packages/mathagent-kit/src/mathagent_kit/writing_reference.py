"""Local writing guidance. Return heading roles and levels, never source text."""
from __future__ import annotations

import hashlib
from io import BytesIO
from pathlib import Path
import re


STYLES = {
    "preset":"智能推荐",
    "personal_cumcm":"我的国赛论文风格",
    "personal_mcm":"我的美赛论文风格",
    "derivation":"数学推导与理论分析优先",
    "data":"数值实验与数据分析优先",
    "engineering":"工程设计与实际应用优先",
    "international":"国际学术报告风格",
    "reference":"按本次提供的参考论文现场定制",
}
BY_REFERENCE = {"reference","personal_cumcm","personal_mcm"}
LEGACY = {"zh_contest","mcm_report","concise","detailed"}


STYLE_GUIDANCE = {
    "personal_cumcm":"从你提供的国赛论文提取逐问展开顺序、符号引入、图表与验证安排。重新解释本题的假设和结论。",
    "personal_mcm":"从你提供的美赛论文提取摘要、逐问分析、比较与面向决策者的表达节奏。以本届题面决定交付文种。",
    "international":"在研究问题后交代对照、设计与证据，再讨论替代解释、局限和可复现条件。按赛制使用指定语言。",
    "preset": "按比赛模板组织章节，逐问说明方法、检验和结论。摘要只引用核验通过的结果。",
    "zh_contest": "用中文摘要概括各问方法和量化结论。正文按各问展开，明确假设、符号、模型求解与评价。",
    "mcm_report": "用英文 Summary Sheet 说明决策、方法、主要结果与局限。按赛题要求安排正文及备忘录。",
    "derivation": "先给出假设、量纲与符号，逐步推导关键方程，说明适用条件并用数据或特例检验。",
    "data": "先交代数据来源、清洗及划分，再用统一指标对比基准、误差与不确定性，避免把相关写成因果。",
    "engineering": "先明确需求、单位与约束，再报告可实施方案、资源成本、可行性和失效边界。",
    "concise": "每问先给结论和关键依据，删去重复描述。保留复现所需参数及必要推导，按规则安排附录。",
    "detailed": "解释方法选择与关键推导，逐图说明发现，交代验证过程、反例及模型局限。",
    "reference": "先满足赛制和已确认章节要求，再借鉴范文的层级和论述顺序。独立撰写，不沿用原文、图表或结论。",
}

_ROLES = {
    "abstract": r"摘\s*要|abstract|summary(?: sheet)?",
    "memo": r"\bmemo(?:randum)?\b|\bletter\b|备忘录|建议书",
    "problem": r"问题重述|问题分析|背景|引言|introduction|problem (?:statement|background)|restatement|问题要求|问题[一二三四五六七八九十0-9]+的分析",
    "assumptions": r"假设|assumptions?",
    "notation": r"符号|变量说明|notation|nomenclature",
    "data": r"数据|预处理|\bdata\b|preprocessing",
    "validation": r"检验|灵敏|敏感|稳健|验证|收敛|稳定性|退化模型|validation|sensitivity|robustness",
    "evaluation": r"评价|优缺点|局限|讨论|改进方向|evaluation|limitations|discussion",
    "model": r"建立与求解|our work|建模|模型的建立|foundation of|^task\b|^problem\s*\d",
    "results": r"结果|求解|results?|solution",
    "method": r"模型|方法|建模|model|method",
    "conclusion": r"结论|总结|conclusion",
    "references": r"参考文献|references|bibliography",
    "disclosure": r"人工智能|ai\s*(?:工具)?使用|use of ai",
    "appendix": r"附录|appendi(?:x|ces)",
}


def _role(heading):
    return next(("model" if role=="method" else role for role, pattern in _ROLES.items()
                 if re.search(pattern, heading, re.I)), "other")


def _headings(text, kind):
    fence = None
    previous = ""
    chapters = kind == "tex" and re.search(r"^[ \t]*\\chapter\*?\s*[\[{]", text, re.M)
    for raw in text.splitlines():
        line = raw.strip()
        if kind == "md":
            if line.startswith(("```", "~~~")):
                if not fence or line.startswith(fence):
                    fence = None if fence else line[:3]
                previous = ""
            elif fence:
                continue
            elif match := re.match(r"(#{1,6})\s+(.+)", line):
                yield len(match[1]), match[2]
                previous = ""
            elif previous and re.fullmatch("={3,}|-{3,}", line):
                yield 1 if line.startswith("=") else 2, previous
                previous = ""
            else:
                previous = line
        elif kind == "tex":
            # Never follow \input, compile the example, or expand any commands.
            line = re.split(r"(?<!\\)%", line, 1)[0]
            if line.startswith(r"\begin{abstract}"):
                yield 1, "abstract"
            elif match := re.match(r"\\((?:sub){0,2}section|chapter)\*?\s*(?:\[[^]]*\])?\s*\{([^}]*)\}", line):
                base = 2 if chapters and match[1] != "chapter" else 1
                yield base + match[1].count("sub"), match[2]
        elif kind == "txt" and len(line) <= 100:
            if match := re.match(r"(\d+(?:\.\d+)*)(?:[.、]|\s)\s*(.+)", line):
                yield 1 + match[1].count("."), match[2]
            elif re.match(r"^(?:[一二三四五六七八九十]+、|第[一二三四五六七八九十\d]+章)", line):
                yield 1, line
            elif any(re.fullmatch(pattern, line, re.I) for pattern in _ROLES.values()):
                yield 1, line


def _outline(kind, data):
    if kind == "docx":
        from docx import Document
        for paragraph in Document(BytesIO(data)).paragraphs:
            if match := re.fullmatch(r"(?:heading|标题)\s*([1-9])", paragraph.style.name, re.I):
                yield int(match[1]), paragraph.text
    else:
        yield from _headings(data.decode("utf-8-sig"), kind)


def writing_guidance(style: str, reference: str | dict | None, *, check_pages=()) -> dict:
    result = {"style_guidance": STYLE_GUIDANCE[style or "preset"]}
    if style not in BY_REFERENCE or not reference:
        return result
    path = Path(reference["path"] if isinstance(reference,dict) else reference)
    data = path.read_bytes()
    result["reference_sha256"] = hashlib.sha256(data).hexdigest()
    kind = path.suffix.lower().lstrip(".")
    summary = result["reference_structure"] = {"format": kind, "status": "manual_review"}
    from . import reference_layout
    marks=[]
    if isinstance(reference,dict):
        marks=reference_layout.annotations({k:v for k,v in reference.items() if k!="path"})
        if kind!="pdf" or reference["sha256"]!=result["reference_sha256"]:
            raise ValueError("看图记录须对应同一份本地 PDF。")
    try:
        if kind=="pdf":
            result["profile"]=reference_layout.analyse(data,_role,check_pages=check_pages,marks=marks)
            sections=[dict(level=r["level"],role=r["role"]) for r in result["profile"]["outline"]]
        else:
            sections=[{"level": level, "role": _role(title)} for level, title in _outline(kind, data)]
            result["limitations"]="源文件只提取章节结构。版面、图表位置和公式分布需要 PDF 或人工确认。"
    except ImportError:
        summary["reason"] = "缺少本地解析依赖，请人工确认范文章节结构。"
    except Exception:
        # Parsers differ across versions. Do not leak exception messages containing
        # source fragments or treat a partial outline as a successful extraction.
        summary["reason"] = "无法解析范文，请检查文件格式、编码或加密状态，并人工核对结构。"
    else:
        if sections:
            summary.update(status="extracted", sections=sections, section_count=len(sections),
                           max_level=max(section["level"] for section in sections))
        else:
            summary["reason"] = "未识别出可靠标题。请看原页，确认扫描件、图像页或缺失标题。"
    return result


# These are problems for the author to address. They are not prose to paste
# into a manuscript, and never become recommendations of a problem solver.
_PATTERNS={
    "preset":(("problem","assumptions","model","results","validation","conclusion"),
              "正文保留定义、关键等式、条件和推论。繁复代数附后。","优先解释关键例外和最能改变判断的对照。"),
    "personal_cumcm":(("problem","assumptions","notation","data","model","results","validation","evaluation"),
              "符号先定义，每问说明继承的条件和本问新推导。","将结果图与该问的求解和误差讨论相邻放置。"),
    "personal_mcm":(("abstract","problem","assumptions","notation","model","results","validation","evaluation"),
              "聚焦可被复查的核心关系和求解逻辑。","按任务摆放结果和检验，面向决策者的材料另行编排。"),
    "derivation":(("assumptions","notation","model","validation","results","evaluation"),
              "从前提、变量域和定义导至关键式。明确等号条件、极限情况与数值检验。","画理论极限与实测偏离，或展示反例如何限定命题。"),
    "data":(("problem","data","model","validation","results","evaluation"),
              "正文定义评价量、分母、抽样单位和风险函数。给出必要的估计式。","并列原始观测、同条件对照和误差结构，标出异常和不确定性。"),
    "engineering":(("problem","assumptions","model","results","validation","conclusion"),
              "给出带单位的约束、控制规律和安全余量。","用可行边界、失效模式和资源代价说明建议会在何处改变。"),
    "international":(("abstract","problem","data","model","results","evaluation","conclusion"),
              "交代目标量、可识别性与推断前提。将完整推导放在可定位的位置。","让图注能独立解释样本、比较组、区间含义与外推边界。"),
    "reference":(("problem","model","results","validation","evaluation"),
              "借鉴参考文献的推导节奏，独立确定本题所需等式。","借鉴图文先后关系，重做所有数据分析与图注。"),
}
_PRIORITY={
    "prediction":"划分时点与同信息对照，报告分步误差、异常时段与预测区间。",
    "classification":"说明独立样本单位、类别比例和阈值代价，检验校准。",
    "optimization":"先给出可行方案。交代约束、界、时间预算、误差或未收敛状态。",
    "mechanism":"逐项解释物理来源、初边值条件和单位。讨论辨识性与适用区间。",
    "evaluation":"说明偏好和标准化的理由，用排序变化范围约束结论。",
    "proof":"列出命题、假设和等号条件。将证明与数值例证分开。",
    "policy":"区分描述、关联与因果。说明适用对象、代价、反事实和执行风险。",
}
_REVIEW={
    "preset":("method","finding","boundary"),
    "personal_cumcm":("symbol","method","finding","validation","boundary"),
    "personal_mcm":("finding","comparison","validation","boundary"),
    "derivation":("symbol","derivation","condition","validation"),
    "data":("sample","comparison","validation","uncertainty"),
    "engineering":("constraint","cost","boundary","action"),
    "international":("method","comparison","uncertainty","boundary"),
    "reference":("method","finding","validation","boundary"),
}
_LEGACY_MODE={"zh_contest":"preset","mcm_report":"international","concise":"preset","detailed":"derivation"}


def chapter_plan(answers,reading=None):
    """Use rhetorical order only. No equation counts, specific topics or forecasts."""
    style=answers.get("writing_style") or "preset"
    mode=_LEGACY_MODE.get(style,style)
    if mode not in _PATTERNS:
        raise ValueError("选择已登记的论文风格。")
    reading=reading or {}
    profile=reading.get("profile",{})
    roles,equations,figures=_PATTERNS[mode]
    checks=list(_REVIEW[mode])
    observations=[]
    summary=reading.get("reference_structure",{})
    status=summary.get("status","not_requested")
    if mode in BY_REFERENCE:
        if status!="extracted":
            status="manual_review"
        else:
            dims=profile.get("dimensions",{})
            source=dims.get("structure",{}).get("body_sequence") or [
                v["role"] for v in summary.get("sections",[])]
            # Never import appendix topics, a particular kind of model, the number
            # of questions, or the absence of a necessary experiment.
            sequence=list(dict.fromkeys(k for k in source if k in {
                "abstract","problem","assumptions","notation","data","model","results","validation",
                "evaluation","conclusion"}))
            if len(sequence)>=2:
                roles=tuple(sequence)
            if dims:
                exp=dims["exhibits"]
                outline=dims["structure"]
                math=dims["mathematics"]
                lang=dims["language"]
                observations.append(dict(body_pages=len(outline["analysis_pages"]),
                    numbered_equations_per_page=math["numbered_per_page"],exhibits_per_page=exp["per_page"],
                    median_sentence_units=lang["median_length"],language=lang["primary"]))
                if math["numbered"] and "symbol" not in checks:
                    checks.append("symbol")
                if math["numbered_per_page"]>=1:
                    equations+=" 参考稿常分步编号。给后文确实调用的中间式编号，首次出现即解释变量。"
                elif math["numbered"]:
                    equations+=" 优先保留会影响后文判断的编号公式，不为贴近参考密度补式子。"
                cites=exp["reference_order"]
                if exp["figures"] or exp["tables"]:
                    checks.append("exhibit")
                    figures+=(" 先点明问题并引用编号，紧接着展示证据。" if cites.get("before",0)>=cites.get("after",0)
                              else " 图表邻段写出读数、例外和对下一步的影响。")
                if exp.get("relative_references"):
                    figures+=" 避免随排版变化的相对位置指代，改用明确图号或表号。"
                if dims["progression"]["transfer"]:
                    observations.append(dict(transition="复用上问输出时，写明传入条件、变动的假设和误差传播。"))
    subjects=answers.get("subproblem_plans") or {}
    if not subjects:
        scope=str(answers.get("problem_scope",""))
        subjects={"q"+k:{} for k in scope.split(",") if k.isdigit()}
    return dict(style=style,source_status=status,explicit_sections=answers.get("paper_sections") or [],
                suggested_order=list(roles),formula_treatment=equations,exhibit_treatment=figures,
                by_question={q:_PRIORITY.get(cfg.get("paradigm"),"回答本问题面要求，说明方法依据、主要发现、检验和限制。")
                             for q,cfg in subjects.items()},
                review=checks,measurements=observations,
                look_at=[r["page"] for r in profile.get("visual_checks",[]) if r["inspect"] and not r["reviewed_forms"]],
                visual_forms=[dict(page=r["page"],forms=r["reviewed_forms"]) for r in profile.get("visual_checks",[]) if r["reviewed_forms"]],
                scope="赛制和用户指定章节优先。单篇观测只提示组织方式。不得据参考稿推荐模型、设置数量指标或沿用原结论。")


def source_check(style,path):
    """Read only the file explicitly chosen by the user."""
    result=writing_guidance(style,path)
    meta=result["reference_structure"]
    if meta["status"]!="extracted":
        return dict(ok=False,reason=meta.get("reason","需看原稿确认层级。"))
    profile=result.get("profile",{})
    dimensions=profile.get("dimensions",{})
    lang=dimensions.get("language",{}).get("primary")
    expected={"personal_cumcm":"zh","personal_mcm":"en"}.get(style)
    if expected and lang and lang not in (expected,"uncertain"):
        return dict(ok=False,reason="本地文件主体语言与所选个人样本不一致。请核对文件，跨语言借鉴可选现场定制。")
    plan=chapter_plan({"writing_style":style},result)
    return dict(ok=True,sha256=result["reference_sha256"],levels=meta["max_level"],sections=meta["section_count"],
                structure=plan["suggested_order"],measurements=plan["measurements"],check_pages=plan["look_at"])


def read_for_project(answers,*,expected_hash=None):
    style=answers.get("writing_style") or "preset"
    path=answers.get("writing_reference")
    if style in BY_REFERENCE and not path:
        raise ValueError("请指定要学习的本地论文。")
    result=writing_guidance(style,path)
    if expected_hash and expected_hash!=result.get("reference_sha256"):
        raise ValueError("参考稿在确认后发生变化，请先核对新文件。")
    result["composition"]=chapter_plan(answers,result)
    return result


_CHECKS={
    "method":(r"方法|模型|推导|algorithm|model|method","指出所用方法为何能回答题面，交代其适用条件。"),
    "finding":(r"结果|得到|表明|发现|results?|findings?|shows?|suggests?","写出直接回答任务的结果，并给出其适用范围。"),
    "boundary":(r"边界|局限|限制|误差|假设|适用|不确定|limitations?|uncertain|only if|assum","哪些观测会推翻结论或改变建议？"),
    "symbol":(r"符号|记为|定义|其中|denot|notat|where\b|defin","在首次出现处解释变量、单位及取值范围。"),
    "derivation":(r"由此|代入|联立|推得|当且仅当|可得|substitut|impli|derive|follows|if and only if","检查从假设到关键式之间缺了哪一步，数值代入不能证明一般结论。"),
    "condition":(r"成立条件|条件|取等|范围|极限|存在|唯一|valid|domain|condition|exist|iff|unique","明确命题的条件、等号情形和不适用情形。"),
    "validation":(r"残差|验证|检验|反例|收敛|误差|敏感|对照|test|validat|error|diagnos|converg|residual","给出独立检验，说明它能排除什么错误。"),
    "sample":(r"样本|数据|训练|留出|观测值|sample|dataset|training|observations","明确采样单位、分母、隔离方式和可得时点。"),
    "comparison":(r"对照|比较|相比|基准|差值|vs\.?|compar|baseline|reference|control","交代最强可行参照与同条件差值，保留不利结果。"),
    "uncertainty":(r"不确定|置信|区间|稳定性|变异|波动|误差界|反例|uncertain|interval|stability|sensitivity|variation","报告离散程度、敏感范围或不可估计的原因。"),
    "constraint":(r"约束|单位|可行|限制|容量|上限|capacity|feasible|limit|constraint","确认实际约束及单位，说明如何检查可行性。"),
    "cost":(r"成本|代价|资源|能耗|预算|工时|cost|resources?|trade.?off|budget","说明实施代价或采用方案所需资源。"),
    "action":(r"建议|实施|方案|决策|启动|行动|recommend|decision|propose|implement|action","给出能让读者采取行动的条件和建议。"),
    "exhibit":(r"图\s*\d|表\s*\d|\\(?:auto|c|C)?ref\{|(?:fig(?:ure)?\.?|table)\s*\d","按编号定位被讨论的图表，避免仅用相对位置。"),
}


def composition_for(ws,answers):
    """Load the project-local outline only, never pass it to model selection."""
    from .execution_checks import read_json, local
    path=local(ws,".mh/writing_plan.json",internal=True)
    style=answers.get("writing_style") or "preset"
    if path.is_file():
        saved=read_json(path)
        if saved.get("writing_style") in (style,None) and style in BY_REFERENCE:
            confirmed=local(ws,".mh/confirmed_plan.json",internal=True)
            expected=read_json(confirmed).get("preflight",{}).get("writing_reference",{}) if confirmed.is_file() else {}
            if not expected or saved.get("reference_sha256")!=expected.get("sha256"):
                raise ValueError("没有匹配的本次范文确认记录，请重新核对本次写作方案。")
            return chapter_plan(answers,saved)
    return chapter_plan(answers)


def review(ws,answers,lines,emit):
    plan=composition_for(ws,answers)
    if not lines:
        return plan
    text="\n".join(s for _,_,s in lines)
    observed={}
    for name in plan["review"]:
        pattern,hint=_CHECKS[name]
        found=any(re.search(pattern,s,re.I) for _,_,s in lines)
        observed[name]="signal" if found else "inspect"
        if not found and len(text)>400:
            emit("writing_focus_"+name,"warning",hint,lines[0][0])
    if len(text)>400:
        for path,n,s in lines:
            if re.search(r"上图|下图|上表|下表|\b(?:figure|table|chart|plot)\s+(?:above|below)\b",s,re.I):
                emit("relative_exhibit_reference","warning","检查图表编号。重排后仅说上图或下表可能指向错误。",path,n)
    return dict(plan,signals=observed,interpretation="文字线索用于定位人工审稿项。识别到关键词不证明内容正确。")

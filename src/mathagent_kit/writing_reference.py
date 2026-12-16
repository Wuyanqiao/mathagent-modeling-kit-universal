"""Local writing guidance. Return heading roles and levels, never source text."""
from __future__ import annotations

import hashlib
from io import BytesIO
from pathlib import Path
import re


STYLE_GUIDANCE = {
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
    "abstract": r"摘要|abstract|summary sheet",
    "problem": r"问题重述|问题分析|背景|引言|introduction|problem statement|restatement",
    "assumptions": r"假设|assumptions?",
    "notation": r"符号|变量说明|notation|nomenclature",
    "data": r"数据|预处理|\bdata\b|preprocessing",
    "validation": r"检验|灵敏|敏感|稳健|验证|validation|sensitivity|robustness",
    "evaluation": r"评价|优缺点|局限|讨论|evaluation|limitations|discussion",
    "results": r"结果|求解|results|solution",
    "model": r"模型|方法|建模|model|method",
    "conclusion": r"结论|总结|conclusion",
    "references": r"参考文献|references|bibliography",
    "disclosure": r"人工智能|ai 使用|use of ai",
    "appendix": r"附录|appendi(?:x|ces)",
}


def _role(heading):
    return next((role for role, pattern in _ROLES.items()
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
    if kind == "pdf":
        import pymupdf
        with pymupdf.open(stream=data, filetype="pdf") as pdf:
            for level, title, _ in pdf.get_toc():
                yield level, title
    elif kind == "docx":
        from docx import Document
        for paragraph in Document(BytesIO(data)).paragraphs:
            if match := re.fullmatch(r"(?:heading|标题)\s*([1-9])", paragraph.style.name, re.I):
                yield int(match[1]), paragraph.text
    else:
        yield from _headings(data.decode("utf-8-sig"), kind)


def writing_guidance(style: str, reference: str | None) -> dict:
    result = {"style_guidance": STYLE_GUIDANCE[style or "preset"]}
    if style != "reference" or not reference:
        return result
    path = Path(reference)
    data = path.read_bytes()
    result["reference_sha256"] = hashlib.sha256(data).hexdigest()
    kind = path.suffix.lower().lstrip(".")
    summary = result["reference_structure"] = {"format": kind, "status": "manual_review"}
    try:
        sections = [{"level": level, "role": _role(title)} for level, title in _outline(kind, data)]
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
            summary["reason"] = "未识别出标题或 PDF 书签，请人工确认章节层级和顺序。"
    return result

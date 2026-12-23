#!/usr/bin/env python
"""Validate restrained emphasis in competition abstracts and summary sheets.

The checker intentionally verifies structure, not model semantics.  It accepts
LaTeX ``\\textbf{...}`` and Markdown ``**...**`` and only becomes active when
the located abstract contains per-problem paragraphs.  This keeps the shared
``writing_check.sh`` safe for ordinary academic papers that do not use the
competition-paper abstract pattern.

统计建模档（主稿 ``ABSTRACT_PROFILE=stats``——旧稿的 ``MODEX_ABSTRACT_PROFILE=stats`` 照认——、Word 源稿同名注释，或工作区
CLAUDE.md 的 ``MH_STATS_MODE=1``）另有四处不同：能定位手排摘要（从“摘要”标题行
到“关键词：”行，关键词标签前允许有字体命令）；段落开头认“研究问题N/针对研究问题N/
针对问题N”；字数按 500--700；摘要里必须有明说的创新表述（官方须知：摘要包括研究目的、
方法、结果、结论、创新点）。其他赛事的行为不变。
"""
from __future__ import annotations

import argparse
import html
import re
import shutil
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path


sys.path.insert(0, str(Path(__file__).resolve().parent))
from paper_source_scope import active_sources, strip_comments
from typing import NamedTuple


if __name__ == "__main__" and hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")


PROBLEM_RE = re.compile(
    r"(?:针对\s*)?问题\s*([一二三四五六七八九十百0-9]+)"
    r"|(?:for\s+)?(?:sub-?)?problem\s*([A-Z0-9]+)",
    re.IGNORECASE,
)
NAV_ONLY_RE = re.compile(
    r"^(?:针对\s*)?(?:问题\s*[一二三四五六七八九十百0-9]+"
    r"|(?:for\s+)?(?:sub-?)?problem\s*[A-Z0-9]+)[：:]?$",
    re.IGNORECASE,
)
KEYWORD_RE = re.compile(
    r"^(?:\\?keywords?|key\s+words?|关键词|关键字)\s*[：:]",
    re.IGNORECASE,
)
CHINESE_TOKEN_RE = re.compile(
    r"[\u3400-\u9fff]|[，。；：、！？（）“”《》—…]|"
    r"[A-Za-z]+(?:[-–][A-Za-z0-9]+)*|\d+(?:\.\d+)?%?"
)
STANDARD_FULLNESS_TARGET = (680, 760)
ENGLISH_FULLNESS_TARGET = (330, 380)
STANDARD_MIN_RENDERED_FILL = 0.80
STATS_MIN_RENDERED_FILL = 0.72
ENGLISH_MIN_RENDERED_FILL = 0.80
ABSTRACT_FILE_RE = re.compile(
    r"(?<![A-Za-z0-9_])(?:[A-Za-z0-9_.-]+[/\\])*[A-Za-z0-9_.-]+\."
    r"(?:xlsx?|csv|json|py|m|md|tex|pdf|docx?|png|jpe?g|drawio)(?![A-Za-z0-9_])",
    re.IGNORECASE,
)
# ---- 统计建模档（模板标记由 _source_profile 识别，这里补工作区标记）----
STATS_WORKSPACE_MARKER_RE = re.compile(r"MH_STATS_MODE\s*=\s*1\b")
_CN_NUMBER = r"[一二三四五六七八九十百0-9]+"
STATS_OPENER_RE = re.compile(
    r"^(?:针对\s*(?:研究)?|研究)问题\s*" + _CN_NUMBER + r"(?=[，,：:\s（(])"
)
STATS_NAV_ONLY_RE = re.compile(r"^(?:针对\s*)?(?:研究)?问题\s*" + _CN_NUMBER + r"[：:]?$")
# 官方须知：摘要包括研究目的、方法、结果、结论、创新点。只认明说的创新表述；
# “贡献率”是统计量，“科技创新投入”“创新能力”是变量名，都不算。
STATS_INNOVATION_RE = re.compile(
    r"创新(?:点|之处|在于|体现在)|本文的?(?:主要)?(?:创新|新意|贡献|特色)|新意|贡献在于|首次|首创|"
    r"(?:有别于|不同于|区别于)(?:以往|已有|常规|传统|现有)"
)
# “摘要”标题：标题命令的参数，或独占一行的可见文字恰为“摘要”（中间可有空格/\quad）。
_STATS_HEADING_CMD_RE = re.compile(r"\\(?:section\*?|subsection\*?|mhfronttitle)\s*\{")
# “关键词：”标签：允许“关键词}：”（\textbf{关键词}：）与“关键词：}”（{\heiti 关键词：}）。
_STATS_KEYWORD_LABEL_RE = re.compile(r"关\s*键\s*[词字]\s*\}?\s*[：:]\s*\}?")
# 标签之前同一逻辑行只能是排版命令、花括号和空白，正文里提到“关键词：”不算。
_STATS_COMMAND_ONLY_RE = re.compile(
    r"(?:\s|\\[A-Za-z@]+\*?(?:\[[^\]]*\])?(?:\{[^{}]*\})*|[{}~])*"
)
# 摘要正文里纯排版用、带参数的命令（命令名 → 参数个数）：连同参数一起去掉，
# 免得 \zihao{-4}、\setlength{\baselineskip}{24pt} 里的 4、24pt 混进字数和 PDF 锚点。
_STATS_LAYOUT_ARGS = {
    "zihao": 1, "setlength": 2, "addtolength": 2, "linespread": 1, "fontsize": 2,
    "vspace": 1, "hspace": 1, "label": 1, "pdfbookmark": 2, "addcontentsline": 3,
    "thispagestyle": 1, "pagenumbering": 1, "markboth": 2, "setcounter": 2,
}
_STATS_LAYOUT_CMD_RE = re.compile(
    r"\\(" + "|".join(_STATS_LAYOUT_ARGS) + r")(?![A-Za-z@])\*?\s*(?:\[[^\]]*\]\s*)?"
)
_BRACE_ARG_RE = re.compile(r"\s*\{(?:[^{}]|\{[^{}]*\})*\}")
_STATS_ABSTRACT_END_RE = re.compile(
    r"\\(?:clearpage|newpage|cleardoublepage|tableofcontents|listoftables|listoffigures|"
    r"ifmhenabstract|section|end\{document\})"
)


class PdfWord(NamedTuple):
    text: str
    y0: float
    y1: float


class PdfPageLayout(NamedTuple):
    height: float
    words: tuple[PdfWord, ...]


def _balanced_latex_spans(text: str) -> list[str]:
    marker = r"\textbf{"
    spans: list[str] = []
    start = 0
    while True:
        pos = text.find(marker, start)
        if pos < 0:
            return spans
        i = pos + len(marker)
        depth = 1
        while i < len(text) and depth:
            if text[i] == "{" and (i == 0 or text[i - 1] != "\\"):
                depth += 1
            elif text[i] == "}" and (i == 0 or text[i - 1] != "\\"):
                depth -= 1
            i += 1
        if depth == 0:
            spans.append(text[pos + len(marker) : i - 1].strip())
            start = i
        else:
            # Malformed LaTeX will be caught by compilation; avoid looping here.
            return spans


def _markdown_spans(text: str) -> list[str]:
    return [m.group(1).strip() for m in re.finditer(r"(?<!\*)\*\*([^*\n]+?)\*\*(?!\*)", text)]


def emphasis_spans(text: str, kind: str) -> list[str]:
    return _balanced_latex_spans(text) if kind == "latex" else _markdown_spans(text)


def _extract_latex_abstract(text: str) -> str | None:
    begin = r"\begin{abstract}"
    end = r"\end{abstract}"
    i0 = text.find(begin)
    i1 = text.find(end, i0 + len(begin)) if i0 >= 0 else -1
    if 0 <= i0 < i1:
        return text[i0 + len(begin) : i1]
    return None


def _extract_markdown_abstract(text: str) -> str | None:
    heading = re.search(r"(?mi)^#{1,3}\s*(?:摘要|abstract|summary(?:\s+sheet)?)\s*$", text)
    if not heading:
        return None
    tail = text[heading.end() :]
    next_heading = re.search(r"(?m)^#{1,3}\s+", tail)
    return tail[: next_heading.start()] if next_heading else tail


def _expand_latex_inputs(text: str, paper_dir: Path, depth: int = 0) -> str:
    if depth >= 3:
        return text
    root = paper_dir.resolve()

    def replace(match: re.Match[str]) -> str:
        raw = match.group(1).strip()
        candidate = (paper_dir / raw).with_suffix(".tex") if not Path(raw).suffix else paper_dir / raw
        try:
            resolved = candidate.resolve()
            resolved.relative_to(root)
            payload = resolved.read_text(encoding="utf-8", errors="ignore")
        except (OSError, ValueError):
            return match.group(0)
        return _expand_latex_inputs(payload, paper_dir, depth + 1)

    return re.sub(r"\\input\{([^{}]+)\}", replace, text)


def _workspace_is_stats(paper_dir: Path) -> bool:
    """后台为统计建模工作区在 CLAUDE.md 里写 MH_STATS_MODE=1。"""
    try:
        text = (Path(paper_dir).resolve().parent / "CLAUDE.md").read_text(
            encoding="utf-8", errors="ignore")
    except OSError:
        return False
    return bool(STATS_WORKSPACE_MARKER_RE.search(text))


def paper_profile(paper_dir: Path, source: str = "") -> str:
    """模板档：主稿标记/赛事全称（见 _source_profile）或工作区标记任一命中即为 stats。"""
    if _source_profile(source) == "stats" or _workspace_is_stats(paper_dir):
        return "stats"
    return "standard"


def _strip_stats_layout_commands(text: str) -> str:
    """去掉摘要正文里纯排版命令及其参数（只用于统计档定位到的摘要）。"""
    pieces: list[str] = []
    cursor = 0
    for match in _STATS_LAYOUT_CMD_RE.finditer(text):
        if match.start() < cursor:
            continue
        pieces.append(text[cursor:match.start()])
        end = match.end()
        for _ in range(_STATS_LAYOUT_ARGS[match.group(1)]):
            argument = _BRACE_ARG_RE.match(text, end)
            if argument is None:
                break
            end = argument.end()
        pieces.append(" ")
        cursor = end
    pieces.append(text[cursor:])
    return "".join(pieces)


def _visible_heading_text(text: str) -> str:
    """标题行去掉命令、花括号和各种空白后剩下的可见文字。"""
    text = _strip_stats_layout_commands(text)
    text = re.sub(r"\\[A-Za-z@]+\*?(?:\[[^\]]*\])?", "", text)
    return re.sub(r"[{}~\s\u3000]", "", text)


def _balanced_group_end(text: str, open_index: int) -> int:
    """text[open_index] 是 ``{``，返回与之配对的 ``}`` 之后的位置；不配对返回 -1。"""
    depth = 0
    for index in range(open_index, len(text)):
        char = text[index]
        if char == "{" and (index == 0 or text[index - 1] != "\\"):
            depth += 1
        elif char == "}" and (index == 0 or text[index - 1] != "\\"):
            depth -= 1
            if depth == 0:
                return index + 1
    return -1


def _stats_heading_end(text: str) -> int | None:
    """统计档手排摘要的“摘要”标题之后的位置。

    先认 ``\\section*{…摘要…}`` / ``\\mhfronttitle{摘要}`` 这类标题命令（标题后紧跟正文
    也能分开）；再认可见文字恰为“摘要”的独立行（如 center 环境里的 ``{\\heiti 摘要}``）。
    """
    for match in _STATS_HEADING_CMD_RE.finditer(text):
        end = _balanced_group_end(text, match.end() - 1)
        if end > 0 and _visible_heading_text(text[match.end():end - 1]) == "摘要":
            return end
    offset = 0
    for line in text.splitlines(keepends=True):
        if "摘" in line and _visible_heading_text(line) == "摘要":
            return offset + len(line)
        offset += len(line)
    return None


def _stats_keyword_split(text: str, start: int = 0) -> tuple[int, int] | None:
    """找“关键词：”标签：返回（标签所在逻辑行的起点，标签之后的位置）。

    标签前同一逻辑行（以换行或 \\par 分段）只能是排版命令、花括号与空白，
    所以 ``\\heiti\\zihao{-4} 关键词：`` 和 ``\\noindent{\\heiti 关键词：}`` 都算，
    正文句子里提到“关键词：”不算。
    """
    for match in _STATS_KEYWORD_LABEL_RE.finditer(text, start):
        line_start = text.rfind("\n", start, match.start()) + 1
        par = text.rfind("\\par", max(start, line_start), match.start())
        if par >= 0 and not re.match(r"\\par[A-Za-z@]", text[par:par + 5]):
            line_start = max(line_start, par + len("\\par"))
        line_start = max(line_start, start)
        if _STATS_COMMAND_ONLY_RE.fullmatch(text[line_start:match.start()]):
            return line_start, match.end()
    return None


def _stats_normalize_abstract(text: str) -> str:
    """把统计档摘要整理成“正文 + 空行 + 关键词：…”的形状。

    原样的关键词行前面挂着字体命令（``\\heiti\\zihao{-4}... 关键词：``），通用的
    ``_without_keywords`` 只认行首标签，会把关键词算进字数，编译后定位也找不到
    摘要末尾；这里把标签移到独立一段的行首，并去掉正文里的纯排版命令。
    """
    split = _stats_keyword_split(text)
    if split is None:
        return _strip_stats_layout_commands(text)
    cut, label_end = split
    body = _strip_stats_layout_commands(text[:cut]).rstrip()
    tail = text[label_end:]
    stop = re.search(r"\r?\n\s*\r?\n", tail)
    stop_at = stop.start() if stop else len(tail)
    end_match = _STATS_ABSTRACT_END_RE.search(tail, 0, stop_at)
    if end_match:
        stop_at = end_match.start()
    keywords = " ".join(_strip_stats_layout_commands(tail[:min(stop_at, 400)]).split())
    return f"{body}\n\n关键词：{keywords}\n"


def _extract_stats_manual_abstract(text: str) -> str | None:
    """统计档手排摘要：从“摘要”标题到“关键词：”行（含关键词）。"""
    source = strip_comments(text)
    begin = source.find("\\begin{document}")
    start = _stats_heading_end(source[begin:] if begin >= 0 else source)
    if start is None:
        return None
    if begin >= 0:
        start += begin
    split = _stats_keyword_split(source, start)
    if split is not None:
        tail = source[split[1]:]
        stop = re.search(r"\r?\n\s*\r?\n", tail)
        end = split[1] + (stop.start() if stop else min(len(tail), 400))
    else:
        found = _STATS_ABSTRACT_END_RE.search(source, start)
        end = found.start() if found else min(len(source), start + 6000)
    return _stats_normalize_abstract(source[start:end])


def locate_abstract(paper_dir: Path, source_format: str = "auto") -> tuple[str, str, Path] | None:
    if source_format == "markdown":
        main_md = paper_dir / "main.md"
        if main_md.is_file():
            abstract = _extract_markdown_abstract(main_md.read_text(encoding="utf-8", errors="ignore"))
            if abstract is not None:
                return abstract, "markdown", main_md
        return None
    main_tex = paper_dir / "main.tex"
    active = active_sources(paper_dir)
    main_text = main_tex.read_text(encoding="utf-8", errors="ignore") if main_tex.is_file() else ""
    stats = paper_profile(paper_dir, main_text) == "stats"
    # 统计档定位到的摘要统一整理关键词行；其他档原样返回（行为不变）。
    tidy = _stats_normalize_abstract if stats else (lambda value: value)
    if main_tex.is_file():
        text = main_text
        abstract = _extract_latex_abstract(text)
        if abstract is not None:
            return tidy(_expand_latex_inputs(abstract, paper_dir)), "latex", main_tex

        for path in active:
            if path == main_tex.resolve():
                continue
            text = path.read_text(encoding="utf-8", errors="ignore")
            abstract = _extract_latex_abstract(text)
            if abstract is not None:
                return tidy(_expand_latex_inputs(abstract, paper_dir)), "latex", path

        if stats:
            # 统计模板手排摘要：\section*{…摘要…} 到“关键词：”行。
            abstract = _extract_stats_manual_abstract(_expand_latex_inputs(main_text, paper_dir))
            if abstract is not None:
                return abstract, "latex", main_tex

    for pattern in ("sections/0_*.tex", "sections/*abstract*.tex", "sections/*summary*.tex"):
        for path in sorted(paper_dir.glob(pattern)):
            if main_tex.is_file() and path.resolve() not in active:
                continue
            text = path.read_text(encoding="utf-8", errors="ignore")
            abstract = _extract_latex_abstract(text) or text
            if PROBLEM_RE.search(abstract):
                return tidy(abstract), "latex", path

    main_md = paper_dir / "main.md"
    if main_md.is_file() and source_format != "latex":
        text = main_md.read_text(encoding="utf-8", errors="ignore")
        abstract = _extract_markdown_abstract(text)
        if abstract is not None:
            return abstract, "markdown", main_md
    return None


def _paragraphs(text: str) -> list[str]:
    return [p.strip() for p in re.split(r"\r?\n\s*\r?\n", text) if p.strip()]


_SOURCE_KEYWORDS = re.compile(
    r"(?im)^\s*(?:\\keywords\b|\\begin\s*\{\s*keywords\s*\}|"
    r"(?:\\noindent\s*)?\\textbf\{\s*关键[词字]|"
    r"\*{0,2}(?:关键[词字]|keywords?|key\s+words)\*{0,2}\s*[：:])"
)


def _without_keywords(text: str) -> str:
    return _SOURCE_KEYWORDS.split(text, maxsplit=1)[0]


def _visible_text(text: str, kind: str = 'latex') -> str:
    """Strip source syntax only in its own format, never Markdown percentage tails."""
    body = _without_keywords(text)
    if kind not in ('md', 'markdown'):
        body = re.sub(r"(?m)(?<!\\)%.*$", "", body)
        body = re.sub(r"\\(?:begin|end)\{[^{}]+\}", " ", body)
        body = re.sub(r"\\[A-Za-z@]+\*?(?:\[[^]]*\])?", " ", body)
    return body.replace("**", " ").replace("{", " ").replace("}", " ")


def visible_units(text: str, kind: str = 'latex') -> int:
    """Approximate Word-style Chinese abstract length without counting TeX syntax."""
    return len(CHINESE_TOKEN_RE.findall(_visible_text(text, kind)))


def _source_profile(source: str) -> str:
    """Return the competition template profile, never the paper's method type.

    A CUMCM paper may legitimately contain phrases such as ``统计建模`` or
    ``statistical model``.  Treating those method descriptions as the separate
    National Statistical Modeling Competition silently weakened CUMCM's
    600--800-character contract.  Only an explicit template marker or the full
    competition name selects the statistics profile.
    """
    if re.search(
        r"(?:MODEX_)?ABSTRACT_PROFILE\s*=\s*stats|"      # 模板标记 2026-10-16 起不带软件名，旧工作区的旧标记照认
        r"全国大学生统计建模大赛|"
        r"national\s+(?:college|university)\s+student\s+statistical\s+modeling\s+competition",
        source,
        re.IGNORECASE,
    ):
        return "stats"
    return "standard"


def validate_length(text: str, source: str = "", kind: str = 'latex') -> list[str]:
    """Validate the shared competition-summary length contract."""
    cjk_count = len(re.findall(r"[\u3400-\u9fff]", text))
    if cjk_count >= 40:
        count = visible_units(text, kind)
        profile = _source_profile(source)
        lower, upper = {
            "standard": (600, 800),
            "stats": (500, 700),
        }[profile]
        if not lower <= count <= upper:
            return [
                f"中文摘要约 {count} 字，不符合 {profile} 模式 {lower}--{upper} 字要求"
            ]
        return []

    words = re.findall(r"\b[A-Za-z0-9]+(?:[-'][A-Za-z0-9]+)*\b", _without_keywords(text))
    if not 300 <= len(words) <= 400:
        return [f"English summary has about {len(words)} words; expected 300--400"]
    return []


def validate_fullness_target(text: str, source: str = "", kind: str = 'latex') -> list[str]:
    """Require a source-only draft to target a visually full summary page.

    The official compatibility range remains 600--800 Chinese units.  This
    narrower target is used before Word pagination is available.  A compiled
    PDF is instead judged by real geometry so a template that genuinely fills
    a page with fewer characters is not rejected merely by character count.
    """
    cjk_count = len(re.findall(r"[\u3400-\u9fff]", text))
    if cjk_count >= 40:
        if _source_profile(source) != "standard":
            return []
        count = visible_units(text, kind)
        lower, upper = STANDARD_FULLNESS_TARGET
        if not lower <= count <= upper:
            return [
                f"中文摘要约 {count} 字；Word/未渲染源稿应优先控制在 {lower}--{upper} 字，"
                "以兼顾接近满页和绝不跨页"
            ]
        return []

    words = re.findall(r"\b[A-Za-z0-9]+(?:[-'][A-Za-z0-9]+)*\b", _without_keywords(text))
    lower, upper = ENGLISH_FULLNESS_TARGET
    if not lower <= len(words) <= upper:
        return [
            f"English source-only summary has about {len(words)} words; "
            f"aim for {lower}--{upper} before rendering"
        ]
    return []


def validate_page_stable_content(text: str, kind: str) -> list[str]:
    """Keep summary pagination stable across LaTeX and Word renderers."""
    if kind == "latex":
        block_tokens = (
            r"\begin{equation", r"\begin{align", r"\begin{figure",
            r"\begin{table", r"\[", r"\]",
        )
        has_block = any(token in text for token in block_tokens) or "$$" in text
    else:
        has_block = bool(
            "$$" in text
            or re.search(r"(?m)^\s*!\[[^]]*\]\([^)]*\)\s*$", text)
            or re.search(r"(?m)^\s*\|.+\|\s*$", text)
            or re.search(r"(?m)^\s*```", text)
        )
    if has_block:
        return ["摘要不得包含独立公式、图、表或代码块；请改成行内表达并把展开内容放回正文"]
    return []


def validate_problem_openers(text: str, profile: str = "standard") -> list[str]:
    """Keep per-problem summary paragraphs immediately scannable.

    统计档按研究问题分段：开头认“研究问题N/针对研究问题N/针对问题N”，
    同一段反复提到同一个研究问题不算“同时叙述了多个问题”。
    """
    errors: list[str] = []
    paragraphs = [
        paragraph for paragraph in _paragraphs(text)
        if not KEYWORD_RE.search(re.sub(r"[\\*{}]", "", paragraph).strip())
    ]
    for index, paragraph in enumerate(paragraphs, 1):
        matches = list(PROBLEM_RE.finditer(paragraph))
        if not matches:
            continue
        cleaned = re.sub(r"^(?:\\noindent|\\par)\s*", "", paragraph.lstrip())
        is_chinese_problem = bool(re.search(
            r"(?:针对\s*)?问题\s*[一二三四五六七八九十百0-9]+", paragraph
        ))
        if is_chinese_problem and profile == "stats":
            opener = STATS_OPENER_RE
            expected = "研究问题一/针对研究问题一/针对问题一……"
        elif is_chinese_problem:
            opener = re.compile(
                r"^针对\s*问题\s*[一二三四五六七八九十百0-9]+(?:[-－–.]\d+)*(?=[，,：:\s])"
            )
            expected = "针对问题一/二/三……"
        else:
            opener = re.compile(
                r"^For\s+(?:Sub-?)?Problem\s*[A-Z0-9]+(?:[-－–.]\d+)*(?=[,.:：\s])",
                re.IGNORECASE,
            )
            expected = "For Problem 1/2/3 ..."
        if not opener.search(cleaned):
            errors.append(f"段 {index} 的子问题叙述必须以“{expected}”开头")
        # 问题四、问题 4-2 和问题 4-3 都属于第四问。重复引用不增加问题数。
        numbers = {name: str(i) for i, name in enumerate("一二三四五六七八九十", 1)}
        ids = [(match[1] or match[2]).casefold() for match in matches]
        count = len({numbers.get(key, key) for key in ids})
        if count > 1:
            errors.append(f"段 {index} 同时叙述了 {count} 个子问题；每个问题必须独占一段")
    return errors


def validate_stats_innovation(text: str, kind: str = 'latex') -> list[str]:
    """统计建模摘要要素：创新点必须明说（目的、方法、结果、结论由分段与字数把关）。"""
    body = _visible_text(text, kind)
    if len(re.findall(r"[\u3400-\u9fff]", body)) < 40 or STATS_INNOVATION_RE.search(body):
        return []
    return [
        "统计建模摘要没有写创新点：官方须知要求摘要包括研究目的、方法、结果、结论、创新点。"
        "在结尾段用一句话明说本文创新（如“创新在于……”），写本题建模层面的具体做法，"
        "不写“用了机器学习”“做了稳健性检验”这类换个题目也成立的套话"
    ]


class AbstractFinding(NamedTuple):
    check_id: str
    outcome: str
    message: str


def problem_balance_findings(text: str, kind: str = 'latex', profile: str = "standard") -> list[AbstractFinding]:
    """Heuristics suggest a review, never prove missing mathematical semantics."""
    body = _without_keywords(text)
    # This budget is the Chinese competition-paper contract.  English Summary
    # Sheets use word counts and a different paragraph budget.
    if len(re.findall(r"[\u3400-\u9fff]", body)) < 40:
        return []
    paragraphs = _paragraphs(body)
    problem_indexes = [index for index, paragraph in enumerate(paragraphs) if PROBLEM_RE.search(paragraph)]
    if not problem_indexes:
        return []
    errors: list[AbstractFinding] = []
    def advisory(check_id: str, message: str):
        errors.append(AbstractFinding(check_id, 'ADVISORY', message))
    total = visible_units(body, kind)
    first, last = problem_indexes[0], problem_indexes[-1]
    opening = sum(visible_units(paragraph, kind) for paragraph in paragraphs[:first])
    conclusion = sum(visible_units(paragraph, kind) for paragraph in paragraphs[last + 1:])
    problem_lengths = [visible_units(paragraphs[index], kind) for index in problem_indexes]
    problem_total = sum(problem_lengths)
    if total and opening / total > 0.15 + 1e-9:
        advisory('abstract.background_ratio',
            f"摘要开头约 {opening} 字，占正文 {opening / total:.1%}；不得超过 15%，应把篇幅让给各问题的方法与结果"
        )
    if opening > 90:
        advisory('abstract.background_length', f"摘要开头约 {opening} 字，明显长于 45--75 字常用范围；删去宏观背景和重复结论")
    if total and problem_total / total < 0.75 - 1e-9:
        advisory('abstract.problem_ratio',
            f"各问题段合计只占摘要正文 {problem_total / total:.1%}；应至少占 75%"
        )
    if conclusion > 60 and profile == "stats":
        # 统计建模结尾段必写（总体结论 + 创新点），不能提示“应删除”，否则模型会把创新点一起删掉。
        advisory('abstract.conclusion_length',
            f"摘要结尾约 {conclusion} 字；统计建模结尾段必写总体结论与创新点，压到 60 字以内，不要整段删除")
    elif conclusion > 60:
        advisory('abstract.conclusion_length', f"摘要结尾约 {conclusion} 字；没有新的跨问题结论时应删除，通常不超过 40 字")
    n = len(problem_lengths)
    soft_floor = {2: 180, 3: 130, 4: 100, 5: 82}.get(n, 70)
    method_re = re.compile(r"建立|构建|采用|利用|基于|通过|定义|推导|求解|拟合|优化|判定|搜索|递推")
    result_re = re.compile(
        r"\d+(?:\.\d+)?%?|得到|确定|求得|表明|发现|说明|证明|不存在|无法|可行|相切|"
        r"单调|不变|最短|最长|最大|最小|终止时刻"
    )
    for ordinal, (index, length) in enumerate(zip(problem_indexes, problem_lengths), 1):
        paragraph = paragraphs[index]
        if length < soft_floor:
            advisory('abstract.problem_length',
                f"第 {ordinal} 个问题段约 {length} 字，低于当前 {n} 问摘要的实质内容下限 {soft_floor} 字；"
                "补足题意到数学对象、关键关系、求解路线和结果"
            )
        if not method_re.search(paragraph):
            advisory('abstract.method_evidence', f"第 {ordinal} 个问题段未匹配到常用建模动作词，建议核对方法表述；关键词未匹配不等于缺少方法")
        if not result_re.search(paragraph):
            advisory('abstract.result_evidence', f"第 {ordinal} 个问题段未匹配到常用结果词，建议核对结果表述；不能仅凭关键词判断结果缺失")
    filenames = ABSTRACT_FILE_RE.findall(body)
    if filenames:
        errors.append(AbstractFinding('abstract.internal_filenames', 'DEFECT', "摘要出现交付文件名；只写模型、方法和结果，不罗列工作簿、脚本或内部产物"))
    return errors


def validate_problem_balance(text: str, kind: str = 'latex') -> list[str]:
    """Legacy inspection API; callers routing decisions use typed findings above."""
    return [f.message for f in problem_balance_findings(text, kind)]


def _page_texts(pdf_path: Path) -> list[str]:
    fitz_pages: list[str] = []
    try:
        import fitz
        with fitz.open(pdf_path) as doc:
            fitz_pages = [page.get_text() for page in doc]
        if any(re.search(r"[\u3400-\u9fff]", page) for page in fitz_pages):
            return fitz_pages
    except Exception:
        fitz_pages = []
    pypdf_pages: list[str] = []
    try:
        from pypdf import PdfReader

        pypdf_pages = [page.extract_text() or "" for page in PdfReader(str(pdf_path)).pages]
        # Some CJK PDFs return replacement/mojibake text without raising.  Do
        # not accept that as a successful extraction for the physical-page
        # gate; try Poppler/MiKTeX before falling back to the unusable text.
        if any(re.search(r"[\u3400-\u9fff]", page) for page in pypdf_pages):
            return pypdf_pages
    except Exception as pypdf_error:  # pragma: no cover - depends on host packages
        pypdf_pages = []
        pypdf_failure = pypdf_error
    else:
        pypdf_failure = RuntimeError("pypdf did not expose usable CJK text")

    candidates: list[str] = []
    xelatex = shutil.which("xelatex")
    if xelatex:
        sibling = Path(xelatex).with_name("pdftotext.exe")
        if sibling.is_file():
            candidates.append(str(sibling))
    executable = shutil.which("pdftotext")
    if executable and executable not in candidates:
        candidates.append(executable)
    for executable in candidates:
        try:
            result = subprocess.run(
                [executable, "-layout", str(pdf_path), "-"],
                stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False, timeout=30,
            )
        except (OSError, subprocess.TimeoutExpired):
            continue
        if result.returncode == 0:
            pages = result.stdout.decode("utf-8", errors="replace").split("\f")
            while pages and not pages[-1].strip():
                pages.pop()
            # Git for Windows also bundles a pdftotext binary, but on some
            # CJK PDFs it returns page separators with no Chinese text.
            if pages and any(re.search(r"[\u3400-\u9fff]", page) for page in pages):
                return pages
    if pypdf_pages:
        return pypdf_pages
    if any(page.strip() for page in fitz_pages):
        return fitz_pages
    raise RuntimeError(
        "无法读取已编译 PDF（需要 pypdf 或可正确提取中文的 pdftotext）: "
        f"{pypdf_failure}"
    ) from pypdf_failure


def _pdf_layout_with_fitz(pdf_path: Path) -> list[PdfPageLayout] | None:
    try:
        import fitz

        doc = fitz.open(str(pdf_path))
        pages: list[PdfPageLayout] = []
        try:
            for page in doc:
                words = tuple(
                    PdfWord(str(item[4]), float(item[1]), float(item[3]))
                    for item in page.get_text("words")
                    if len(item) >= 5 and str(item[4]).strip()
                )
                pages.append(PdfPageLayout(float(page.rect.height), words))
        finally:
            doc.close()
        return pages or None
    except Exception:
        return None


def _pdftotext_candidates() -> list[str]:
    candidates: list[str] = []
    xelatex = shutil.which("xelatex")
    if xelatex:
        sibling = Path(xelatex).with_name("pdftotext.exe")
        if sibling.is_file():
            candidates.append(str(sibling))
    executable = shutil.which("pdftotext")
    if executable and executable not in candidates:
        candidates.append(executable)
    return candidates


def _pdf_layout_with_pdftotext(pdf_path: Path) -> list[PdfPageLayout] | None:
    for executable in _pdftotext_candidates():
        try:
            result = subprocess.run(
                [executable, "-bbox-layout", str(pdf_path), "-"],
                stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False, timeout=30,
            )
        except (OSError, subprocess.TimeoutExpired):
            continue
        if result.returncode != 0:
            continue
        try:
            root = ET.fromstring(result.stdout.decode("utf-8", errors="replace"))
        except ET.ParseError:
            continue
        pages: list[PdfPageLayout] = []
        for page in root.iter():
            if not page.tag.endswith("page"):
                continue
            try:
                height = float(page.attrib["height"])
            except (KeyError, ValueError):
                continue
            words: list[PdfWord] = []
            for word in page.iter():
                if not word.tag.endswith("word"):
                    continue
                try:
                    words.append(PdfWord(
                        html.unescape("".join(word.itertext())).strip(),
                        float(word.attrib["yMin"]),
                        float(word.attrib["yMax"]),
                    ))
                except (KeyError, ValueError):
                    continue
            pages.append(PdfPageLayout(height, tuple(words)))
        if pages:
            return pages
    return None


def _pdf_layout(pdf_path: Path) -> list[PdfPageLayout]:
    pages = _pdf_layout_with_fitz(pdf_path) or _pdf_layout_with_pdftotext(pdf_path)
    if not pages:
        raise RuntimeError("无法读取 PDF 文字坐标，不能验证摘要版面丰满度")
    return pages


def _normalised_chars(text: str) -> str:
    return "".join(re.findall(r"[\u3400-\u9fffA-Za-z0-9]+", text)).lower()


def _anchor(text: str, *, tail: bool, size: int = 16) -> str:
    chars = _normalised_chars(text)
    if len(chars) <= size:
        return chars
    return chars[-size:] if tail else chars[:size]


def _find_anchor(chars: str, anchor: str, start: int = 0, end: int | None = None) -> tuple[int, int] | None:
    """Project BOTH sides for CJK fallback, retaining original char offsets."""
    if not anchor:
        return None
    end = len(chars) if end is None else end
    if re.fullmatch(r"[\u3400-\u9fff]+", anchor):
        positions = [i for i in range(start, end) if '\u3400' <= chars[i] <= '\u9fff']
        projected = ''.join(chars[i] for i in positions)
        pos = projected.find(anchor)
        return (positions[pos], positions[pos + len(anchor) - 1] + 1) if pos >= 0 else None
    pos = chars.find(anchor, start, end)
    return (pos, pos + len(anchor)) if pos >= 0 else None


def _tail_page_across_break(pages: list[str], raw_pages: list[str], start: int, start_pos: int,
                            end_anchors: tuple[str, ...]) -> int | None:
    """摘要结尾正好被分页切开（结尾锚点前半在一页末、后半在下一页开头）时，每页单独都找不到它。
    把相邻两页接起来找：找到且跨过分页处，返回结尾所在的页（0 起）；不是这种情况返回 None。
    下一页只看到关键词行为止；这一页已经有关键词行，说明摘要在这一页就结束了，不往后找。
    10-18 MathorCup Word：首页信息表把摘要最后两行挤到第 2 页，原来报“无法定位摘要首尾”（当成检查做不了，不返修）。"""
    for index in range(start, len(pages) - 1):
        offset = start_pos if index == start else 0
        labels = [len(_normalised_chars(raw_pages[index][:m.start()]))
                  for m in _RENDERED_KEYWORD_LABEL.finditer(raw_pages[index])]
        if any(p >= offset for p in labels):
            return None
        following = raw_pages[index + 1]
        cut = next((m.start() for m in _RENDERED_KEYWORD_LABEL.finditer(following)), len(following))
        head = pages[index][offset:]
        joined = head + _normalised_chars(following[:cut])
        for anchor in end_anchors:
            found = _find_anchor(joined, anchor)
            if found is not None and found[0] < len(head) < found[1]:
                return index + 1
    return None


def _spill_page_from_pdf(target: Path, start_anchors: tuple[str, ...], end_anchors: tuple[str, ...]) -> int | None:
    """同上，从 PDF 文字重新算（丰满度检查按文字坐标定位，结尾被分页切开时用它判断是不是跨页）。"""
    try:
        raw_pages = _page_texts(target)
    except RuntimeError:
        return None
    pages = [_normalised_chars(page) for page in raw_pages]
    for index, page in enumerate(pages):
        spans = [match[0] for anchor in start_anchors if (match := _find_anchor(page, anchor)) is not None]
        if spans:
            return _tail_page_across_break(pages, raw_pages, index, min(spans), end_anchors)
    return None


def _word_span_for_anchor(words: tuple[PdfWord, ...], anchor: str) -> tuple[float, float] | None:
    if not anchor:
        return None
    joined: list[str] = []
    owners: list[int] = []
    for index, word in enumerate(words):
        normalised = _normalised_chars(word.text)
        joined.append(normalised)
        owners.extend([index] * len(normalised))
    haystack = "".join(joined)
    match = _find_anchor(haystack, anchor)
    if match is None or not owners:
        return None
    first = owners[match[0]]
    last = owners[match[1] - 1]
    selected = words[first:last + 1]
    return min(word.y0 for word in selected), max(word.y1 for word in selected)


_RENDERED_KEYWORD_LABEL = re.compile(
    r"(?im)^[ \t]*(?:关[ \t]*键[ \t]*[词字]|key[ \t]*words?)"
    r"(?:[ \t]*[：:]|[ \t]*$)"
)


def _keyword_line_bottom(words: tuple[PdfWord, ...], *, after_y: float = 0.0) -> float | None:
    for word in words:
        if word.y1 < after_y:
            continue
        baseline = word.y0
        line_words = [candidate for candidate in words if abs(candidate.y0 - baseline) <= 3.0]
        # A word mentioned in prose is not the printed keyword label. Preserve
        # line boundaries and join split CJK glyphs before classifying the line.
        if not _RENDERED_KEYWORD_LABEL.match(" ".join(w.text for w in line_words)):
            continue
        return max((candidate.y1 for candidate in line_words), default=word.y1)
    return None


def validate_compiled_fullness(
    text: str,
    kind: str,
    paper_dir: Path,
    pdf_path: Path | None = None,
    profile: str | None = None,
) -> list[str]:
    """Check real rendered vertical use, without changing fonts or margins.

    ``profile`` 由调用方按主稿与工作区标记确定；不给时沿用旧口径（只看主稿源码）。
    """
    target = Path(pdf_path) if pdf_path is not None else paper_dir / "main.pdf"
    if not target.is_file():
        return [f"未找到 {target.name}，无法验证摘要版面丰满度"]
    body = _without_keywords(text)
    start_anchors = _anchor_candidates(body, tail=False, kind=kind)
    end_anchors = _anchor_candidates(body, tail=True, kind=kind)
    if not start_anchors or not end_anchors:
        return ["摘要正文过短，无法定位首尾并测量版面"]
    try:
        layouts = _pdf_layout(target)
    except RuntimeError as exc:
        return [str(exc)]

    start_match: tuple[int, tuple[float, float]] | None = None
    end_match: tuple[int, tuple[float, float]] | None = None
    for index, page in enumerate(layouts):
        if start_match is None:
            for anchor in start_anchors:
                span = _word_span_for_anchor(page.words, anchor)
                if span is not None:
                    start_match = (index, span)
                    break
        if start_match is not None and end_match is None:
            for anchor in end_anchors:
                span = _word_span_for_anchor(page.words, anchor)
                if span is not None and (index > start_match[0] or span[1] >= start_match[1][0]):
                    end_match = (index, span)
                    break
        if start_match is not None and end_match is not None:
            break  # later repeated conclusions are outside the abstract
    if start_match is None or end_match is None:
        if start_match is not None and _spill_page_from_pdf(target, start_anchors, end_anchors) is not None:
            return []  # 结尾被分页切开：是摘要跨页，由物理页检查报出来（能返修），不当成“定位不了”
        return ["无法从 PDF 文字坐标定位摘要首尾，不能确认版面丰满度"]
    if start_match[0] != end_match[0]:
        return []  # The physical-page validator reports the clearer spill error.

    page_index = start_match[0]
    page = layouts[page_index]
    keyword_bottom = _keyword_line_bottom(page.words, after_y=end_match[1][1])
    if keyword_bottom is None:
        # A missing keyword line is a real submission defect, and also makes
        # "abstract page" fullness ambiguous.
        other_pages = [
            i for i, candidate in enumerate(layouts)
            if _keyword_line_bottom(candidate.words) is not None
        ]
        if other_pages:
            return [
                f"摘要正文在第 {page_index + 1} 页，但关键词位于第 {other_pages[0] + 1} 页；"
                "摘要与关键词必须同页"
            ]
        return ["未在最终 PDF 中找到关键词行，不能确认摘要单页排版"]

    first_y = start_match[1][0]
    last_y = max(end_match[1][1], keyword_bottom)
    safe_bottom = page.height * 0.90
    usable = safe_bottom - first_y
    if usable <= 0:
        return ["摘要正文起始位置异常，无法测量版面丰满度"]
    fill = max(0.0, min(1.0, (last_y - first_y) / usable))
    cjk = len(re.findall(r"[\u3400-\u9fff]", text)) >= 40
    if cjk:
        if profile is None:
            source_files = [paper_dir / ("main.md" if kind in ("md", "markdown") else "main.tex")]
            source = "\n".join(
                path.read_text(encoding="utf-8", errors="ignore")
                for path in source_files if path.is_file()
            )
            profile = _source_profile(source)
        minimum = (
            STATS_MIN_RENDERED_FILL
            if profile == "stats"
            else STANDARD_MIN_RENDERED_FILL
        )
    else:
        minimum = ENGLISH_MIN_RENDERED_FILL
    if fill + 1e-9 < minimum:
        return [
            f"摘要正文至关键词仅使用约 {fill:.1%} 的安全可排版高度，目标至少 {minimum:.0%}；"
            "请补充具名方法的适用理由、关键条件、带单位结果或误差/对比证据，"
            "不得缩小字号、行距或页边距"
        ]
    return []


def _cjk_anchor(text: str, *, tail: bool) -> str:
    chars = re.findall(r"[\u3400-\u9fff]", _without_keywords(text))
    chosen = chars[-12:] if tail else chars[:12]
    return "".join(chosen)


def _anchor_candidates(text: str, *, tail: bool, kind: str = 'latex') -> tuple[str, ...]:
    """Return stable anchors for both normal and fragmented CJK extraction."""
    text = _visible_text(text, kind)
    candidates = [_anchor(text, tail=tail)]
    if len(re.findall(r"[\u3400-\u9fff]", text)) >= 12:
        candidates.append(_cjk_anchor(text, tail=tail))
    return tuple(dict.fromkeys(candidate for candidate in candidates if candidate))


def keywords_spill(text: str, raw_pages: list[str], start: int) -> bool:
    """Require a visible continuation, not just a repeated keyword on page two."""
    label = _SOURCE_KEYWORDS.search(text)
    if label is None or start + 1 >= len(raw_pages):
        return False
    keywords = text[label.end():].split(r"\end{keywords}", 1)[0]
    expected = _normalised_chars(re.sub(r"\\[A-Za-z]+", "", keywords))
    if len(expected) < 3:
        return False
    current, following = raw_pages[start:start + 2]
    if printed := _RENDERED_KEYWORD_LABEL.search(current):
        previous = _normalised_chars(re.sub(r"\n\s*\d+\s*$", "", current[printed.end():]))
    elif printed := _RENDERED_KEYWORD_LABEL.search(following):
        previous = ""
        following = following[printed.end():]
    else:
        return False
    following = re.sub(r"^\s*\d+\s*\n", "", following)
    return len(previous) < len(expected) and (previous + _normalised_chars(following)).startswith(expected)


def validate_compiled_page(
    text: str,
    kind: str,
    paper_dir: Path,
    pdf_path: Path | None = None,
) -> list[str]:
    """Verify that an abstract begins and ends on one rendered PDF page.

    The 600--800 character gate prevents an under-filled summary.  This physical-page
    check catches the opposite failure: the abstract silently spilling to page two.
    """
    target = Path(pdf_path) if pdf_path is not None else paper_dir / "main.pdf"
    if not target.is_file():
        return ["未找到 main.pdf，无法验证摘要是否恰好占一页"]
    source_files = ([paper_dir / "main.md"] if kind in ("md", "markdown") else active_sources(paper_dir))
    newest_source = max(
        (path.stat().st_mtime_ns for path in source_files if path.is_file()),
        default=0,
    )
    if newest_source and target.stat().st_mtime_ns < newest_source:
        return ["main.pdf 早于论文源文件，必须重新编译后再验证摘要物理页"]
    try:
        raw_pages = _page_texts(target)
        pages = [_normalised_chars(page) for page in raw_pages]
    except RuntimeError as exc:
        return [str(exc)]
    body = _without_keywords(text)
    start_anchors = _anchor_candidates(body, tail=False, kind=kind)
    end_anchors = _anchor_candidates(body, tail=True, kind=kind)
    start_pages = [
        i for i, page in enumerate(pages)
        if any(_find_anchor(page, anchor) is not None for anchor in start_anchors)
    ]
    if not start_pages:
        return ["无法在 PDF 中定位摘要首尾文本，不能确认摘要单页排版"]
    start = start_pages[0]
    start_pos = min(match[0] for a in start_anchors if (match := _find_anchor(pages[start], a)) is not None)
    end = None
    for index in range(start, len(pages)):
        page = pages[index]
        offset = start_pos if index == start else 0
        # Find labels BEFORE removing whitespace/punctuation. Flattening first
        # mistook business prose containing “关键词” for the abstract boundary,
        # while failing to recognize the common printed label “关键字：”.
        boundaries = [len(_normalised_chars(raw_pages[index][:m.start()]))
                      for m in _RENDERED_KEYWORD_LABEL.finditer(raw_pages[index])]
        boundary = next((p for p in boundaries if p >= offset), len(page))
        keyword = any(p >= offset for p in boundaries)
        if any(_find_anchor(page, a, offset, boundary) is not None for a in end_anchors):
            end = index
            break
        if keyword:
            break  # never match the abstract tail in the body after keywords
    if end is None:
        end = _tail_page_across_break(pages, raw_pages, start, start_pos, end_anchors)
    if end is None:
        return ["无法在 PDF 中定位摘要首尾文本，不能确认摘要单页排版"]
    if start != end:
        return [
            f"摘要从 PDF 第 {start + 1} 页延续到第 {end + 1} 页，"
            "中文竞赛摘要必须收在同一页"
        ]
    if keywords_spill(text, raw_pages, start):
        return [f"关键词延续到 PDF 第 {start + 2} 页，需与摘要排在同一页"]
    return []


def validate(text: str, kind: str, profile: str = "standard") -> list[str]:
    nav_only = STATS_NAV_ONLY_RE if profile == "stats" else NAV_ONLY_RE
    paragraphs = _paragraphs(text)
    problem_paragraphs = [p for p in paragraphs if PROBLEM_RE.search(p)]
    if not problem_paragraphs:
        spans = [
            span
            for paragraph in paragraphs
            if not KEYWORD_RE.search(re.sub(r"[\\*{}]", "", paragraph).strip())
            for span in emphasis_spans(paragraph, kind)
        ]
        errors: list[str] = []
        if not 2 <= len(spans) <= 8:
            errors.append(f"非分问题摘要应有 2--8 处方法/结果加粗，实际 {len(spans)} 处")
        for span in spans:
            if len(re.sub(r"\\[A-Za-z]+|[{}$]", "", span).strip()) > 48:
                errors.append("非分问题摘要存在疑似整句加粗（超过 48 字符）")
        return errors

    errors: list[str] = validate_problem_openers(text, profile)
    # Short snippets are used by the editor and by focused unit checks before
    # the abstract has reached submission length.  Length validation already
    # rejects them at the quality gate; applying whole-page percentage budgets
    # here would turn a useful structural diagnostic into several misleading
    # secondary errors.  The complete abstract is always long enough to enter
    # the balance check during writing/compile validation.
    if visible_units(text, kind) >= 500:
        errors.extend(f.message for f in problem_balance_findings(text, kind, profile) if f.outcome == 'DEFECT')
    all_spans: list[str] = []
    for index, paragraph in enumerate(paragraphs, 1):
        if KEYWORD_RE.search(re.sub(r"[\\*{}]", "", paragraph).strip()):
            continue
        spans = emphasis_spans(paragraph, kind)
        all_spans.extend(spans)
        if not PROBLEM_RE.search(paragraph):
            if len(spans) > 1:
                errors.append(f"段 {index} 不是子问题段，却有 {len(spans)} 处加粗（开头/结尾最多 1 处）")
            continue
        if not 1 <= len(spans) <= 3:
            errors.append(f"段 {index} 是子问题段，应有 1--3 处加粗，实际 {len(spans)} 处")
            continue
        navigation_spans = [
            s for s in spans
            if nav_only.fullmatch(re.sub(r"[\\{}]", "", s).strip())
        ]
        content_spans = [s for s in spans if s not in navigation_spans]
        if navigation_spans:
            errors.append(f"段 {index} 不应加粗“问题N/Problem N”导航词")
        if not content_spans:
            errors.append(f"段 {index} 只加粗了“问题N”导航词，未突出模型/方法或关键结果")
        for span in spans:
            if len(re.sub(r"\\[A-Za-z]+|[{}$]", "", span).strip()) > 48:
                errors.append(f"段 {index} 存在疑似整句加粗（超过 48 字符）")

    if not all_spans:
        errors.append("摘要没有任何内容加粗")
    elif len(all_spans) > 12:
        errors.append(f"摘要共有 {len(all_spans)} 处加粗，超过 12 处上限")
    return errors


def split_advisories(findings: list[str]) -> tuple[list[str], list[str]]:
    """Editorial targets are not evidence of a broken or invalid submission.

    Keep unknown findings blocking. Only known presentation/count heuristics
    are advisory; missing output, stale output, real page spill and inability
    to run a check must never be swallowed by this classification.
    """
    editorial = (
        # Keep missing emphasis / navigation-only emphasis repairable. A
        # modest excess is presentation, not grounds to discard the paper.
        r"^段 \d+ 是子问题段，应有 1--3 处加粗，实际 (?:[4-9]|[1-9]\d+) 处",
        r"^非分问题摘要应有 2--8 处方法/结果加粗，实际 (?:1|9|[1-9]\d+) 处",
        r"^段 \d+ 不是子问题段，却有 .*加粗",
        r"^(?:段 \d+|非分问题摘要) 存在疑似整句加粗",
        r"^段 \d+ 不应加粗.*导航词",
        r"^摘要共有 \d+ 处加粗",
        r"^段 \d+ 的子问题叙述必须以",
        r"^段 \d+ 同时叙述了.*每个问题必须独占一段",
        r"^中文摘要约 \d+ 字",
        r"^English (?:source-only )?summary has about",
        r"^摘要开头约|^摘要结尾约",
        r"^各问题段合计只占摘要正文",
        r"^第 \d+ 个问题段约 \d+ 字",
        r"^摘要正文至关键词仅使用约",
        r"^摘要没有任何内容加粗$",
        r"^段 \d+ 是子问题段，应有 1--3 处加粗，实际 \d+ 处$",
        r"^段 \d+ 只加粗了“问题N”导航词，未突出模型/方法或关键结果$",
    )
    errors, advisories = [], []
    for finding in findings:
        target = advisories if any(re.search(pattern, finding) for pattern in editorial) else errors
        target.append(finding)
    return errors, advisories


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("paper_dir", nargs="?", default="paper")
    parser.add_argument("--compiled", action="store_true")
    parser.add_argument("--pdf", type=Path)
    parser.add_argument("--require-fullness-target", action="store_true")
    parser.add_argument("--source-format", choices=("auto", "markdown", "latex"), default="auto")
    args = parser.parse_args(argv[1:])
    paper_dir = Path(args.paper_dir)
    located = locate_abstract(paper_dir, args.source_format)
    if located is None:
        print("  FAIL: 未定位到摘要；论文核心内容缺失")
        return 1
    text, kind, path = located
    source = path.read_text(encoding="utf-8", errors="ignore")
    # 统计档也可能只由工作区标记识别（主稿被改写丢了模板标记），字数口径要跟着走。
    profile = paper_profile(paper_dir, source)
    if profile == "stats" and _source_profile(source) != "stats":
        source += "\n% MODEX_ABSTRACT_PROFILE=stats"
    errors = validate(text, kind, profile) + validate_length(text, source, kind)
    if profile == "stats":
        errors += validate_stats_innovation(text, kind)
    # Advisory word targets must not let a placeholder count as an abstract.
    cjk = len(re.findall(r"[\u3400-\u9fff]", text))
    if (cjk >= 20 and visible_units(text, kind) < 100) or (
        cjk < 20 and len(re.findall(r"\b[A-Za-z0-9]+\b", _without_keywords(text))) < 60
    ):
        errors.append("摘要实质内容过少，疑似占位摘要；需补全方法、关键关系与真实结果")
    errors += validate_page_stable_content(text, kind)
    if args.require_fullness_target:
        errors += validate_fullness_target(text, source, kind)
    if args.compiled:
        errors += validate_compiled_page(text, kind, paper_dir, args.pdf)
        errors += validate_compiled_fullness(
            text, kind, paper_dir, args.pdf, profile="stats" if profile == "stats" else None)
    errors, advisories = split_advisories(errors)
    if visible_units(text, kind) >= 500:
        advisories.extend(f.message for f in problem_balance_findings(text, kind, profile) if f.outcome == 'ADVISORY')
    for advisory in advisories:
        print(f"  WARN: 摘要排版建议（不阻断）：{advisory}")
    if errors:
        print(f"  FAIL: 摘要内容或最终产物检查未通过 ({path})")
        for error in errors:
            print(f"    - {error}")
        return 1
    count = len(emphasis_spans(text, kind))
    detail = "摘要核心内容检查通过；加粗、字数和丰满度偏差仅作建议"
    print(f"  OK: 摘要关键检查通过（约 {visible_units(text, kind)} 字，{count} 处加粗，{detail}）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))

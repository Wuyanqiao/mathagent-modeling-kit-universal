#!/usr/bin/env python3
"""Normalize and verify structural rules for mathematical-modeling papers.

统计建模（全国大学生统计建模大赛，模板 ``comp_stats``）单独一档：2026 参赛须知要求
章节目录与“表格和插图清单”，所以这一档**要求**而不是禁止目录命令；公式编号与
正文强制分页的规则照旧，摘要/目录/清单之间的前置分页不算正文分页。识别依据只用
明确标记（主稿 ``ABSTRACT_PROFILE=stats``，旧稿的 ``MODEX_ABSTRACT_PROFILE=stats`` 照认；或工作区 CLAUDE.md 的
``MH_STATS_MODE=1``），论文里出现“统计建模”字样不算。

MathorCup（工作区 CLAUDE.md 的 ``- template: comp_mathorcup`` / ``comp_mathorcup_bigdata``）官方要求
第二页为目录页：正文目录保留、缺了在摘要之后补上，图/表目录照旧删除；其他赛事仍不出目录。
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path


sys.path.insert(0, str(Path(__file__).resolve().parent))
from paper_source_scope import active_sources, strip_comments

if hasattr(sys.stdout, "reconfigure"):
    # 统计档的提示是中文；Windows 默认 GBK 控制台会让调用方按 UTF-8 读到乱码。
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")


FORBIDDEN = ("tableofcontents", "listoftables", "listoffigures")
COMMAND_RE = re.compile(r"\\(" + "|".join(FORBIDDEN) + r")\b(?:\s*\{\s*\})?")
# MathorCup（春季挑战赛与大数据竞赛）的官方《论文格式及提交规范》写明：第一页写题目、摘要和关键词，
# 第二页为目录页，目录页之后开始正文、从正文开始编页码（不符合即取消评奖资格）。工作区 CLAUDE.md 有下面
# 这几行模板之一的，正文目录要保留、缺了补上；图/表目录照旧不要。统计建模另有一档（见 stats_policy，要目录与
# 表格和插图清单）；其他赛事（含同用 MathorCupmodeling 文档类的亚太中文赛项）一律不出目录。
TOC_REQUIRED_TEMPLATE_LINES = ("- template: comp_mathorcup", "- template: comp_mathorcup_bigdata")
LIST_COMMAND_RE = re.compile(r"\\(listoftables|listoffigures)\b(?:\s*\{\s*\})?")
TOC_COMMAND_RE = re.compile(r"\\tableofcontents\b")
END_ABSTRACT_RE = re.compile(r"\\end\s*\{\s*abstract\s*\}")
# 目录页不编页码，正文第一页是“第 1 页”（与 templates/mathorcup/、mathorcup_bigdata/ 的 main.tex 同一行）
OFFICIAL_TOC_LINE = (r"\pagestyle{empty}\tableofcontents\clearpage\pagestyle{fancy}\setcounter{page}{1}"
                     r"% 官方格式：第二页目录，正文从 1 编页码")
# MCM/ICM is the one competition whose official statement asks for a contents page
# ("One-page Summary Sheet. Table of Contents. Your complete solution. ..."), so a
# workspace declared ``- template: comp_mcm`` must keep a TOC; list-of pages stay out.
MCM_TEMPLATE_LINE = "- template: comp_mcm"
# mcmthesis sets \parskip to half a line, which pushes a normal contents list onto a
# second page; drop it inside the TOC group only.
MCM_TOC_BLOCK = r"{\setlength{\parskip}{0pt}\tableofcontents}"
MAKETITLE_RE = re.compile(r"\\maketitle\b")
MARKDOWN_DIRECTORY_RE = re.compile(
    r"^\s*(?:\[TOC\]|#{1,6}\s*(?:目录|插图目录|表格目录|"
    r"table\s+of\s+contents|contents|list\s+of\s+figures|list\s+of\s+tables)\s*)$",
    re.IGNORECASE,
)
# Word mode: md_to_docx.js turns a lone ``<!-- toc -->`` line into a real contents field when the
# profile enables layout markers (competition_mcm.json does); the two page breaks keep the Summary
# Sheet alone on page 1 and the contents on page 2.
MD_TOC_MARKER_RE = re.compile(r"<!--\s*toc\s*-->", re.IGNORECASE)
MD_SUMMARY_HEADING_RE = re.compile(r"#{1,2}\s*(?:summary\s*sheet|summary|abstract)\s*", re.IGNORECASE)
MD_SECTION_HEADING_RE = re.compile(r"#{1,2}\s+\S")
MCM_MD_TOC_LINES = ("<!-- pagebreak -->", "<!-- toc -->", "<!-- pagebreak -->")
# ``<!-- summary-sheet problem=B [control=…] [year=…] -->`` on top becomes the official Summary Sheet header
# (Problem Chosen / year MCM/ICM Summary Sheet / Team Control Number); the letter comes from CLAUDE.md.
MD_SHEET_MARKER_RE = re.compile(r"<!--\s*summary-sheet\b([^\n]*?)-->", re.IGNORECASE)
MD_ATTR_RE = re.compile(r"""(\w+)\s*=\s*(?:"([^"]*)"|'([^']*)'|(\S+))""")
PROBLEM_ID_RE = re.compile(r"- problem_id: *([A-Fa-f]) *")
# The memo/letter a problem asks for is solution text: COMAP wants 12-pt type on every page, so it keeps the
# body size; squeezing it onto its one page with a smaller size is a FAIL, the wording gets tightened instead.
SIZE_SHRINK_RE = re.compile(r"\\(small|footnotesize|scriptsize|tiny|fontsize)(?![A-Za-z@])"
                            r"|\\begin\s*\{\s*(small|footnotesize|scriptsize|tiny)\s*\}")
MEMO_BEGIN_RE = re.compile(r"\\begin\s*\{\s*memo\s*\}")
MEMO_END_RE = re.compile(r"\\end\s*\{\s*memo\s*\}")
TOP_SECTION_RE = re.compile(r"\\(?:part|chapter|section)\*?\s*(?:\[[^\]]*\])?\s*\{([^}]*)\}")
MEMO_TITLE_RE = re.compile(r"\b(?:memo|memorandum|letter)\b", re.IGNORECASE)
MEMO_STOP_RE = re.compile(r"\\appendix\b|\\begin\s*\{\s*(?:appendices|thebibliography)\s*\}")
UNNUMBERED_ENV_RE = re.compile(
    r"\\begin\s*\{\s*(equation|align|gather|multline|flalign|alignat)\*\s*\}",
    re.IGNORECASE,
)
DISPLAYMATH_ENV_RE = re.compile(r"\\begin\s*\{\s*displaymath\s*\}", re.IGNORECASE)
# Match the display-math opener ``\[`` but not the line-break spacing syntax
# ``\\[2pt]`` commonly used inside TikZ nodes and tables.
BRACKET_DISPLAY_RE = re.compile(r"(?<!\\)\\\[")
DOUBLE_DOLLAR_RE = re.compile(r"(?<!\\)\$\$")
PAGE_BREAK_LINE_RE = re.compile(r"^\s*\\(newpage|clearpage)\s*$", re.IGNORECASE)
SECTION_INPUT_RE = re.compile(r"\\input\s*\{\s*sections/([^}]+)\}", re.IGNORECASE)
SPECIAL_SECTION_RE = re.compile(
    r"abstract|summary|摘要|appendix|appendices|附录|reference|references|"
    r"bibliography|参考文献",
    re.IGNORECASE,
)
SPECIAL_BOUNDARY_RE = re.compile(
    r"\\(?:input|include)\s*\{[^}]*(?:appendix|reference|bibliograph|附录|参考文献)[^}]*\}"
    r"|\\begin\s*\{(?:appendices|thebibliography|landscape|sidewaysfigure|sidewaystable)\}"
    r"|\\end\s*\{(?:landscape|sidewaysfigure|sidewaystable)\}"
    r"|\\(?:printbibliography|bibliography)\b"
    r"|\\(?:section|section\*)\s*\{[^}]*(?:附录|参考文献|Appendix|References)[^}]*\}",
    re.IGNORECASE,
)
MODELING_CLASS_RE = re.compile(
    r"\\documentclass(?:\[[^\]]*\])?\{(?:cumcmthesis|gmcmthesis|"
    r"MathorCupmodeling|JXUSTmodeling|yrdmcm|neepumcm|nemcmthesis|"
    r"mcmthesis|apmcmthesis)\}",
    re.IGNORECASE,
)
# 统计建模档的识别标记：模板第 2 行 / Word 源稿注释，以及后台写进 CLAUDE.md 的工作区标记。
STATS_SOURCE_MARKER_RE = re.compile(r"(?:MODEX_)?ABSTRACT_PROFILE\s*=\s*stats\b", re.IGNORECASE)
STATS_WORKSPACE_MARKER_RE = re.compile(r"MH_STATS_MODE\s*=\s*1\b")
# 2026 统计建模参赛须知：目录（到三级标题）+ 表格和插图清单（先表后图）。
STATS_REQUIRED_DIRECTORIES = FORBIDDEN


def _split_comment(line: str) -> tuple[str, str]:
    """Split a TeX line at its first unescaped percent sign."""
    for pos, char in enumerate(line):
        if char != "%":
            continue
        slash_count = 0
        cursor = pos - 1
        while cursor >= 0 and line[cursor] == "\\":
            slash_count += 1
            cursor -= 1
        if slash_count % 2 == 0:
            return line[:pos], line[pos:]
    return line, ""


def is_modeling_paper(paper_dir: Path, source: str) -> bool:
    root = paper_dir.parent
    if MODELING_CLASS_RE.search(source):
        return True
    # ⛔ 学术论文的明确标记优先：内置学术模板里的 ``MH-PAPER-KIND: academic`` 注释，或后台写进
    #    CLAUDE.md 的 ``- template: <流水线>`` 不是竞赛（comp_ 开头）。学术论文的题目里写“数学建模”
    #    “mathematical model”、计划步骤写出 PROBLEM_ANALYSIS.md 都很正常，不能据此删掉目录和附录前的分页。
    if re.search(r"MH-PAPER-KIND:\s*academic\b", source):
        return False
    claude = root / "CLAUDE.md"
    try:
        text = claude.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        text = ""
    declared = re.findall(r"(?m)^- template:[ \t]*([A-Za-z0-9_]+)[ \t]*\r?$", text)
    if declared and not any(name.startswith("comp_") for name in declared):
        return False
    markers = (
        root / "PROBLEM_ANALYSIS.md",
        root / "MODELING_REPORT.md",
        root / "PROBLEM_FACTS.json",
    )
    if any(marker.exists() for marker in markers):
        return True
    return bool(re.search(r"数学建模|mathematical\s+model", text, re.IGNORECASE))


def is_stats_paper(paper_dir: Path, source: str) -> bool:
    """统计建模论文：主稿带模板标记，或工作区 CLAUDE.md 写了 MH_STATS_MODE=1。

    ⛔ 不按“统计建模”字样判断：国赛论文里写“采用统计建模方法”很正常，
    据此切到统计档会让它反过来被要求加目录。
    """
    if STATS_SOURCE_MARKER_RE.search(source):
        return True
    claude = paper_dir.parent / "CLAUDE.md"
    try:
        text = claude.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return False
    return bool(STATS_WORKSPACE_MARKER_RE.search(text))


def paper_active_directory_commands(paper_dir: Path) -> set[str]:
    """主稿及其 \\input 的活动源码里出现过的目录类命令（注释里的不算）。"""
    found: set[str] = set()
    for tex_file in active_sources(paper_dir):
        source = tex_file.read_text(encoding="utf-8", errors="ignore")
        found.update(command for _line, command in active_commands(source))
    return found


def _toc_rule(paper_dir: Path):
    try:
        spec = json.loads((paper_dir.parent / ".mh" / "writing_spec.json").read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return None
    if isinstance(spec, dict):
        rules = spec.get("official_rules") or {}
        if rules.get("forbid_toc"):
            return False
        if rules.get("require_toc"):
            return True
        if spec.get("preset") in ("apmcm", "apmcm-docx"):
            return True
    return None


def requires_toc(paper_dir: Path) -> bool:
    """Use the scoped rule before legacy workspace text."""
    scoped = _toc_rule(paper_dir)
    if scoped is not None:
        return scoped
    try:
        lines = (paper_dir.parent / "CLAUDE.md").read_text(encoding="utf-8", errors="ignore").splitlines()
    except OSError:
        return False
    return any(line.strip("\r").strip() in TOC_REQUIRED_TEMPLATE_LINES for line in lines)


def is_mcm_paper(paper_dir: Path) -> bool:
    """Exact template line, as the MCM figure branch uses (never a loose ``grep MCM``)."""
    if _toc_rule(paper_dir) is False:
        return False
    claude = paper_dir.parent / "CLAUDE.md"
    try:
        lines = claude.read_text(encoding="utf-8", errors="ignore").splitlines()
    except OSError:
        return False
    return any(line.strip("\r").strip() == MCM_TEMPLATE_LINE for line in lines)


def active_commands(source: str, pattern: re.Pattern = COMMAND_RE) -> list[tuple[int, str]]:
    found: list[tuple[int, str]] = []
    for number, line in enumerate(source.splitlines(), start=1):
        active, _comment = _split_comment(line)
        found.extend((number, match.group(1)) for match in pattern.finditer(active))
    return found


def has_active_toc(source: str) -> bool:
    return any(TOC_COMMAND_RE.search(_split_comment(line)[0]) for line in source.splitlines())


def ensure_toc(source: str) -> tuple[str, bool]:
    """在摘要结束之后插入官方目录页那一行；已有正文目录就不动。找不到摘要结尾则原样返回。"""
    if has_active_toc(source):
        return source, False
    lines = source.splitlines(keepends=True)
    for index, line in enumerate(lines):
        if END_ABSTRACT_RE.search(_split_comment(line.rstrip("\r\n"))[0]):
            ending = "\r\n" if line.endswith("\r\n") else "\n"
            if not line.endswith(("\n", "\r")):
                lines[index] = line + ending
            lines.insert(index + 1, OFFICIAL_TOC_LINE + ending)
            return "".join(lines), True
    return source, False


def ensure_mcm_toc(source: str) -> tuple[str, bool]:
    """Insert the MCM contents block after ``\\maketitle`` (or the summary) when it is missing."""
    if has_active_toc(source):
        return source, False
    lines = source.splitlines(keepends=True)
    for pattern in (MAKETITLE_RE, END_ABSTRACT_RE):
        for index, line in enumerate(lines):
            if pattern.search(_split_comment(line.rstrip("\r\n"))[0]):
                ending = "\r\n" if line.endswith("\r\n") else "\n"
                if not line.endswith(("\n", "\r")):
                    lines[index] = line + ending
                lines.insert(index + 1, MCM_TOC_BLOCK + ending)
                return "".join(lines), True
    return source, False


def markdown_directory_markers(source: str) -> list[tuple[int, str]]:
    """Return explicit Markdown TOC/list headings and ``[TOC]`` directives."""
    return [
        (number, line.strip())
        for number, line in enumerate(source.splitlines(), start=1)
        if MARKDOWN_DIRECTORY_RE.fullmatch(line)
    ]


def _markdown_lines_outside_code(source: str):
    """(0-based index, line) for lines outside fenced code blocks."""
    in_code = False
    for index, line in enumerate(source.splitlines()):
        if line.lstrip().startswith("```"):
            in_code = not in_code
            continue
        if not in_code:
            yield index, line


def mcm_markdown_toc_layout(source: str) -> tuple[int | None, int | None, int | None]:
    """0-based indexes of the Summary Sheet heading, the first section after it and the contents marker."""
    summary = section = marker = None
    for index, line in _markdown_lines_outside_code(source):
        stripped = line.strip()
        if marker is None and MD_TOC_MARKER_RE.fullmatch(stripped):
            marker = index
        if summary is None and MD_SUMMARY_HEADING_RE.fullmatch(stripped):
            summary = index
        elif summary is not None and section is None and MD_SECTION_HEADING_RE.match(stripped):
            section = index
    return summary, section, marker


def mcm_problem_id(paper_dir: Path) -> str | None:
    """``- problem_id: B`` in the workspace CLAUDE.md (the LaTeX template reads the same line)."""
    try:
        lines = (paper_dir.parent / "CLAUDE.md").read_text(encoding="utf-8", errors="ignore").splitlines()
    except OSError:
        return None
    for line in lines:
        match = PROBLEM_ID_RE.fullmatch(line.strip("\r").strip())
        if match:
            return match.group(1).upper()
    return None


def mcm_sheet_marker(source: str) -> tuple[int | None, dict[str, str]]:
    """0-based line of ``<!-- summary-sheet problem=B ... -->`` and its attributes."""
    for index, line in _markdown_lines_outside_code(source):
        match = MD_SHEET_MARKER_RE.fullmatch(line.strip())
        if match:
            return index, {key.lower(): (dq or sq or bare).strip()
                           for key, dq, sq, bare in MD_ATTR_RE.findall(match.group(1))}
    return None, {}


def ensure_mcm_markdown_layout(source: str, problem: str | None) -> tuple[str, list[str]]:
    """Add what the Word export needs and the writer left out: the contents marker block after the
    Summary Sheet, and the Summary Sheet header line on top (problem letter from CLAUDE.md)."""
    changes: list[str] = []
    newline = "\r\n" if "\r\n" in source else "\n"
    summary, section, marker = mcm_markdown_toc_layout(source)
    if marker is None and summary is not None and section is not None:
        lines = source.splitlines(keepends=True)
        lines[section:section] = [text + newline for text in MCM_MD_TOC_LINES] + [newline]
        source = "".join(lines)
        changes.append("contents marker inserted after the Summary Sheet")
    sheet_line, attrs = mcm_sheet_marker(source)
    if problem and sheet_line is None:
        source = f"<!-- summary-sheet problem={problem} -->{newline}{newline}" + source
        changes.append(f"Summary Sheet header line inserted (problem {problem})")
    elif problem and attrs.get("problem", "").upper() != problem:
        lines = source.splitlines(keepends=True)
        ending = lines[sheet_line][len(lines[sheet_line].rstrip("\r\n")):]
        extra = "".join(f' {key}="{value}"' if " " in value else f" {key}={value}"
                        for key, value in attrs.items() if key != "problem")
        lines[sheet_line] = f"<!-- summary-sheet problem={problem}{extra} -->" + ending
        source = "".join(lines)
        changes.append(f"Summary Sheet problem letter set to {problem} (CLAUDE.md problem_id)")
    return source, changes


def check_mcm_markdown(source: str, markers: list[tuple[int, str]], problem: str | None = None) -> int:
    summary, _section, marker = mcm_markdown_toc_layout(source)
    sheet_line, attrs = mcm_sheet_marker(source)
    failed = False
    first_heading = next((i for i, line in _markdown_lines_outside_code(source) if line.lstrip().startswith("#")), None)
    if sheet_line is None:
        failed = True
        print(f"FAIL: English competition Word paper has no Summary Sheet header line; put `<!-- summary-sheet problem={problem or 'X'} -->` "
              "as the first line (the Word export turns it into the official Problem Chosen / Team Control Number header)")
    else:
        letter = attrs.get("problem", "").upper()
        if not re.fullmatch(r"[A-F]", letter):
            failed = True
            print("FAIL: the Summary Sheet header line needs problem=<A-F>"
                  + (f" (CLAUDE.md problem_id is {problem})" if problem else ""))
        elif problem and letter != problem:
            failed = True
            print(f"FAIL: the Summary Sheet header says problem {letter} but CLAUDE.md problem_id is {problem}")
        if first_heading is not None and sheet_line > first_heading:
            print("WARN: the Summary Sheet header line should be the first line, above the title")
    if marker is None:
        failed = True
        print("FAIL: English competition Word paper has no contents marker; the official statement requires a contents page "
              "after the one-page Summary Sheet. Put the three lines " + ", ".join(f"`{x}`" for x in MCM_MD_TOC_LINES)
              + " right after the Summary Sheet keywords, before the first section (the Word export turns them "
              "into the contents page; it counts toward the 25 pages).")
    elif summary is None or marker < summary:
        print("WARN: the contents marker should sit right after the Summary Sheet, before the first section")
    for line, text in markers:
        failed = True
        print(f"FAIL: typed contents heading {text!r} at main.md:{line}; delete it, the <!-- toc --> line "
              "already generates the contents page")
    if failed:
        return 1
    print("OK: MCM Summary Sheet header line and contents marker present"
          "; the Word export builds the header and the contents page")
    return 0


def normalize(source: str, *, keep_toc: bool = False) -> tuple[str, int]:
    changed = 0
    output: list[str] = []
    pattern = LIST_COMMAND_RE if keep_toc else COMMAND_RE
    for line in source.splitlines(keepends=True):
        active, comment = _split_comment(line)
        active, count = pattern.subn("", active)
        changed += count
        output.append(active + comment)
    return "".join(output), changed


def active_unnumbered_displays(source: str) -> list[tuple[int, str]]:
    """Return active unnumbered display-math openings, ignoring TeX comments."""
    found: list[tuple[int, str]] = []
    for number, line in enumerate(source.splitlines(), start=1):
        active, _comment = _split_comment(line)
        for match in UNNUMBERED_ENV_RE.finditer(active):
            found.append((number, f"{match.group(1)}*"))
        if DISPLAYMATH_ENV_RE.search(active):
            found.append((number, "displaymath"))
        if BRACKET_DISPLAY_RE.search(active):
            found.append((number, r"\["))
        if DOUBLE_DOLLAR_RE.search(active):
            found.append((number, "$$"))
    return found


def paper_unnumbered_displays(paper_dir: Path) -> list[tuple[Path, int, str]]:
    found: list[tuple[Path, int, str]] = []
    for tex_file in active_sources(paper_dir):
        source = tex_file.read_text(encoding="utf-8", errors="ignore")
        found.extend(
            (Path(os.path.relpath(tex_file, paper_dir)), line, token)
            for line, token in active_unnumbered_displays(source)
        )
    return found


def active_memo_font_shrinks(source: str) -> list[tuple[int, str]]:
    """Size-reducing commands inside a ``memo`` environment or a section titled memo/memorandum/letter."""
    found: list[tuple[int, str]] = []
    depth, in_section = 0, False
    for number, line in enumerate(source.splitlines(), start=1):
        active, _comment = _split_comment(line)
        heading = TOP_SECTION_RE.search(active)
        if heading:
            in_section = bool(MEMO_TITLE_RE.search(heading.group(1)))
        if MEMO_STOP_RE.search(active):
            in_section = False
        opened = len(MEMO_BEGIN_RE.findall(active))
        if depth or opened or in_section:
            found.extend((number, match.group(1) or match.group(2)) for match in SIZE_SHRINK_RE.finditer(active))
        depth = max(0, depth + opened - len(MEMO_END_RE.findall(active)))
    return found


def paper_memo_font_shrinks(paper_dir: Path) -> list[tuple[Path, int, str]]:
    found: list[tuple[Path, int, str]] = []
    for tex_file in active_sources(paper_dir):
        source = tex_file.read_text(encoding="utf-8", errors="ignore")
        found.extend(
            (Path(os.path.relpath(tex_file, paper_dir)), line, token)
            for line, token in active_memo_font_shrinks(source)
        )
    return found


def _body_start_line(source: str) -> int | None:
    """Locate the first real body section input, excluding abstract/summary files."""
    for number, line in enumerate(source.splitlines(), start=1):
        active, _comment = _split_comment(line)
        if r"\label{mh:body-start}" in active:
            return number
        match = SECTION_INPUT_RE.search(active)
        if match and not re.search(r"abstract|summary|摘要", match.group(1), re.IGNORECASE):
            return number
    return None


def active_page_breaks(source: str, *, start_line: int = 1) -> list[tuple[int, str]]:
    found: list[tuple[int, str]] = []
    for number, line in enumerate(source.splitlines(), start=1):
        if number < start_line:
            continue
        active, _comment = _split_comment(line)
        match = PAGE_BREAK_LINE_RE.fullmatch(active)
        if match:
            found.append((number, match.group(1)))
    return found


def structural_page_breaks(source: str, *, start_line: int = 1) -> list[tuple[int, str]]:
    """Return unsafe manual body breaks while preserving explicit special boundaries.

    Appendix, bibliography and landscape boundaries sometimes require a real page flush.
    Those are not the source of the stranded-line defect and must remain untouched.
    """
    active_lines = [_split_comment(line)[0].strip() for line in source.splitlines()]
    found: list[tuple[int, str]] = []
    for number, token in active_page_breaks(source, start_line=start_line):
        index = number - 1
        previous = next((active_lines[i] for i in range(index - 1, -1, -1) if active_lines[i]), "")
        following = next((active_lines[i] for i in range(index + 1, len(active_lines)) if active_lines[i]), "")
        if SPECIAL_BOUNDARY_RE.search(previous) or SPECIAL_BOUNDARY_RE.search(following):
            continue
        found.append((number, token))
    return found


def _remove_page_breaks(source: str, *, line_numbers: set[int]) -> tuple[str, int]:
    output: list[str] = []
    changed = 0
    for number, line in enumerate(source.splitlines(keepends=True), start=1):
        active, comment = _split_comment(line.rstrip("\r\n"))
        ending = "\r\n" if line.endswith("\r\n") else ("\n" if line.endswith("\n") else "")
        if number in line_numbers and PAGE_BREAK_LINE_RE.fullmatch(active):
            changed += 1
            output.append((comment if comment else "") + ending)
        else:
            output.append(line)
    return "".join(output), changed


def paper_body_page_breaks(paper_dir: Path) -> list[tuple[Path, int, str]]:
    found: list[tuple[Path, int, str]] = []
    main_tex = paper_dir / "main.tex"
    if main_tex.is_file():
        source = main_tex.read_text(encoding="utf-8", errors="ignore")
        start = _body_start_line(source)
        if start is not None:
            found.extend((Path("main.tex"), line, token) for line, token in structural_page_breaks(source, start_line=start + 1))
    sections = paper_dir / "sections"
    if sections.is_dir():
        for tex_file in active_sources(paper_dir):
            if tex_file.resolve() == main_tex.resolve() or not tex_file.is_relative_to(sections.resolve()):
                continue
            if SPECIAL_SECTION_RE.search(tex_file.stem):
                continue
            source = tex_file.read_text(encoding="utf-8", errors="ignore")
            found.extend(
                (tex_file.relative_to(paper_dir), line, token)
                for line, token in structural_page_breaks(source)
            )
    return found


def normalize_body_page_breaks(paper_dir: Path) -> int:
    changed = 0
    main_tex = paper_dir / "main.tex"
    if main_tex.is_file():
        source = main_tex.read_text(encoding="utf-8", errors="ignore")
        start = _body_start_line(source)
        if start is not None:
            unsafe = structural_page_breaks(source, start_line=start + 1)
            normalized, count = _remove_page_breaks(
                source, line_numbers={line for line, _token in unsafe}
            )
            if count:
                main_tex.write_text(normalized, encoding="utf-8", newline="")
                changed += count
    sections = paper_dir / "sections"
    if sections.is_dir():
        for tex_file in active_sources(paper_dir):
            if tex_file.resolve() == main_tex.resolve() or not tex_file.is_relative_to(sections.resolve()):
                continue
            if SPECIAL_SECTION_RE.search(tex_file.stem):
                continue
            source = tex_file.read_text(encoding="utf-8", errors="ignore")
            unsafe = structural_page_breaks(source)
            normalized, count = _remove_page_breaks(
                source, line_numbers={line for line, _token in unsafe}
            )
            if count:
                tex_file.write_text(normalized, encoding="utf-8", newline="")
                changed += count
    return changed


def stats_policy(mode: str, paper_dir: Path, markdown: bool, strict: bool) -> int:
    """统计建模档：要求目录与表格和插图清单，公式须编号，正文不强制分页。

    摘要页、英文摘要、目录、清单之间的分页位于正文起点之前，本来就不计入正文分页。
    """
    if markdown:
        # Word 源稿的目录与清单由导出环节处理，源稿里的标记既不禁止也不强求。
        print("SKIP: 统计建模 Word 源稿不检查目录命令（不适用）")
        return 0
    if mode == "normalize":
        page_break_count = normalize_body_page_breaks(paper_dir)
        print(
            "OK: 统计建模论文保留目录与表格和插图清单；"
            f"正文分页归一化（移除 {page_break_count} 处正文强制分页）"
        )
        return 0

    present = paper_active_directory_commands(paper_dir)
    missing = [command for command in STATS_REQUIRED_DIRECTORIES if command not in present]
    unnumbered_displays = paper_unnumbered_displays(paper_dir)
    body_page_breaks = paper_body_page_breaks(paper_dir)
    if missing or unnumbered_displays or body_page_breaks:
        level = "FAIL" if strict else "WARN"
        for command in missing:
            print(
                f"{level}: 统计建模论文缺少 \\{command}"
                "（2026 参赛须知要求章节目录与表格和插图清单，按模板放在摘要之后、正文之前）"
            )
        for tex_file, line, token in unnumbered_displays:
            print(f"{level}: unnumbered display math {token} at {tex_file}:{line}")
        for tex_file, line, token in body_page_breaks:
            print(f"{level}: forced body page break \\{token} at {tex_file}:{line}")
        return 1 if strict else 0
    print("OK: 统计建模论文含目录与表格和插图清单；正文无强制分页；公式均已编号")
    return 0


# --- Row breaks reduced to a single backslash --------------------------------
# This machine's Bash tool collapses ``\\`` into ``\`` even inside a quoted
# heredoc (measured 2026-10-08).  A table/alignment row then ends with a lone
# backslash (a control space): the next row merges into it ("Extra alignment
# tab") or a rule lands mid-row ("Misplaced \noalign").  Only row-structured
# environments are inspected: in prose a backslash before a newline is a legal
# control space (``Fig.\`` + newline), and in Markdown it is a hard line break.
# Even inside rows it can be deliberate (a long ``cases`` condition continued
# on the next line after ``:\``), so a lone row end counts as lost only when
# the whole environment has no intact ``\\`` -- a collapsing write loses every
# one of them -- or when a rule such as ``\midrule`` follows (always an error).
ROW_ENVIRONMENTS = frozenset({
    "tabular", "tabularx", "tabulary", "tabu", "longtable", "longtabu",
    "xltabular", "supertabular", "mpsupertabular", "tabbing", "array",
    "NiceTabular", "NiceTabularX", "NiceArray", "tblr", "longtblr", "talltblr",
    "matrix", "pmatrix", "bmatrix", "Bmatrix", "vmatrix", "Vmatrix",
    "smallmatrix", "psmallmatrix", "bsmallmatrix", "Bsmallmatrix",
    "vsmallmatrix", "Vsmallmatrix", "cases", "dcases", "rcases", "drcases",
    "numcases", "subnumcases", "aligned", "alignedat", "gathered", "split",
    "multlined", "align", "alignat", "flalign", "gather", "multline",
    "eqnarray", "subarray", "IEEEeqnarray", "IEEEeqnarraybox",
    "center", "flushleft", "flushright",
})
LITERAL_BLOCK_RE = re.compile(
    r"\\begin\s*\{\s*(verbatim\*?|Verbatim\*?|BVerbatim|LVerbatim|lstlisting|minted"
    r"|comment|filecontents\*?)\s*\}[\s\S]*?\\end\s*\{\s*\1\s*\}"
    r"|\\iffalse(?![A-Za-z@])[\s\S]*?\\fi(?![A-Za-z@])"
)
ENV_TOKEN_RE = re.compile(r"(?<!\\)(?:\\\\)*\\(begin|end)\s*\{\s*([^{}\s]+)\s*\}")
# A \begin inside a macro definition does not open an environment here.
DEFINITION_RE = re.compile(
    r"\\(?:(?:re)?newcommand|providecommand|(?:re)?newenvironment|[gex]?def"
    r"|(?:New|Renew|Provide|Declare)Document(?:Command|Environment)|newcolumntype)(?![A-Za-z@])"
)
# Rows never span these; resetting here stops one unclosed environment from
# turning the rest of the paper into "table rows".
SECTIONING_RE = re.compile(
    r"\\(?:part|chapter|section|subsection|subsubsection)\*?\s*[\[{]|\\end\s*\{\s*document\s*\}"
)
# Group 1 is the lone backslash (an odd run ends in it).
RULE_NAMES = (
    r"\\(?:hline|toprule|midrule|bottomrule|cline|cmidrule|specialrule|addlinespace"
    r"|hdashline|cdashline|morecmidrules)(?![A-Za-z@])"
)
RULE_AFTER_LONE_RE = re.compile(r"(?<!\\)(?:\\\\)*(\\)[ \t]+" + RULE_NAMES)
RULE_START_RE = re.compile(RULE_NAMES)
# The compact ``\\\midrule`` collapses to ``\\midrule``: a line break followed
# by the plain word "midrule".  The missing backslash goes before the name.
GLUED_NAMES = (
    r"(?:hline|toprule|midrule|bottomrule|cline|cmidrule|specialrule|addlinespace"
    r"|hdashline|cdashline|morecmidrules|rowcolor|noalign)(?![A-Za-z@])"
)
GLUED_RULE_RE = re.compile(r"(?<!\\)(?:\\\\)+(?=" + GLUED_NAMES + ")")
# An even run of backslashes: an intact ``\\`` row separator (a glued rule
# name means the run itself is what is left of a collapsed ``\\\midrule``).
INTACT_BREAK_RE = re.compile(r"(?<!\\)(?:\\\\)+(?!\\)(?!" + GLUED_NAMES + ")")
LOST_SPACING_RE = re.compile(
    r"(?<!\\)(?:\\\\)*(\\)\[\s*(?:[-+]?(?:\d+(?:\.\d*)?|\.\d+)\s*(?:pt|em|ex|mm|cm|bp|in|mu|pc|dd|cc|sp)"
    r"|[-+]?(?:\d+(?:\.\d*)?|\.\d+)?\s*\\(?:baselineskip|normalbaselineskip|parskip|jot"
    r"|smallskipamount|medskipamount|bigskipamount)(?![A-Za-z@]))\s*\]"
)
# ``\\*`` (no page break here) reduced to ``\*`` at a row end.
LONE_STAR_END_RE = re.compile(r"(?<!\\)(?:\\\\)*(\\)\*(?:\s*\[[^\]\n]*\])?$")
CASES_BLOCK_RE = re.compile(
    r"(?<!\\)(?:\\\\)*\\begin\s*\{\s*(d?r?cases|numcases|subnumcases)(\*?)\s*\}"
    r"((?:(?!\\begin\s*\{)[\s\S])*?)\\end\s*\{\s*\1\2\s*\}"
)
ROW_SEPARATOR_RE = re.compile(r"(?<!\\)(?:\\\\)+\*?(?:[ \t]*\[[^\]\n]*\])?")
AMPERSAND_RE = re.compile(r"(?<!\\)(?:\\\\)*&")
ROW_BREAK_MESSAGES = {
    "row": (True, r"表格/公式行尾只剩一个反斜杠，应为 \\（用 Bash heredoc 写文件会把 \\ 吃成 \）；用 Edit 在原处补回，不要整章重写"),
    "rule": (True, r"\hline/\midrule 等表线前只剩一个反斜杠，应为 \\；用 Edit 在原处补回"),
    "glued": (True, r"\\midrule/\\hline 这类写法少了一个反斜杠（成了换行加普通文字），应为 \\\midrule；用 Edit 在原处补回"),
    "spacing": (True, r"\[长度] 应为 \\[长度]（单个反斜杠会被当成行间公式开头）；用 Edit 在原处补回"),
    "cases": (True, r"cases 环境里一行出现两个以上 &，多半是行尾的 \\ 丢了、两行被并成了一行；在两行之间补回 \\"),
    "last": (False, r"环境最后一行行尾只剩一个反斜杠，不影响排版；但说明这个文件写入时 \\ 被吃掉过，请核对同一文件里其他 \\"),
}


def _row_scan_lines(source: str, *, markdown: bool) -> list[str]:
    """Active text per line with columns preserved.

    TeX comments are cut, literal blocks and ``\\iffalse`` regions become
    spaces.  Markdown keeps ``%`` (a percent sign in prose) and blanks fenced
    code instead.
    """
    lines = [line.rstrip("\r") for line in source.split("\n")]
    if markdown:
        fence = ""
        for index, line in enumerate(lines):
            stripped = line.strip()
            if fence:
                lines[index] = ""
                if stripped.startswith(fence) and set(stripped) == {fence[0]}:
                    fence = ""
                continue
            opening = re.match(r"(`{3,}|~{3,})", stripped)
            if opening:
                fence = opening.group(1)
                lines[index] = ""
        return lines
    text = "\n".join(_split_comment(line)[0] for line in lines)
    text = LITERAL_BLOCK_RE.sub(lambda match: re.sub(r"[^\n]", " ", match.group(0)), text)
    return text.split("\n")


def _innermost_rows(stack: list[tuple[str, dict | None]]) -> dict | None:
    """Row record of the innermost open environment, if it is row-structured."""
    return stack[-1][1] if stack else None


def row_break_findings(source: str, *, markdown: bool = False) -> list[tuple[int, int, str]]:
    """Return ``(line, column, kind)`` for row breaks reduced to one backslash.

    ``column`` is where the missing backslash belongs in that source line
    (-1 for ``cases``).  Kinds: ``row`` (the next row merges into this one),
    ``rule`` (before ``\\hline`` and friends), ``glued`` (``\\\\\\midrule``
    reduced to ``\\\\midrule``), ``spacing`` (``\\\\[2pt]`` reduced to
    ``\\[2pt]``), ``cases`` (a row of a ``cases`` environment holds two
    ``&``: rows already merged on one line) and ``last`` (the final row of
    an environment; harmless, advice only).
    """
    lines = _row_scan_lines(source, markdown=markdown)
    following = [""] * len(lines)
    upcoming = ""
    for index in range(len(lines) - 1, -1, -1):
        following[index] = upcoming
        if lines[index].strip():
            upcoming = lines[index].strip()
    found: list[tuple[int, int, str]] = []
    stack: list[tuple[str, dict | None]] = []

    def close(entries: list[tuple[str, dict | None]]) -> None:
        for _name, record in entries:
            if record is None:
                continue
            for number, column, follow in record["lone"]:
                if not record["intact"]:
                    harmless = not follow or re.match(r"\\end\s*\{", follow) is not None
                    found.append((number, column, "last" if harmless else "row"))
                elif RULE_START_RE.match(follow):
                    found.append((number, column, "row"))

    display = False
    for index, line in enumerate(lines):
        number = index + 1
        if (markdown and not line.strip()) or SECTIONING_RE.search(line):
            close(stack)
            stack.clear()
        rows_before = _innermost_rows(stack) is not None
        # Walk environment tokens and intact breaks in order, so that a break
        # is credited to the environment it is written in.
        events = [(match.start(), 1, match) for match in INTACT_BREAK_RE.finditer(line)]
        if not DEFINITION_RE.search(line):
            events.extend((match.start(), 0, match) for match in ENV_TOKEN_RE.finditer(line))
        for _position, is_break, match in sorted(events, key=lambda event: event[:2]):
            if is_break:
                record = _innermost_rows(stack)
                if record is not None:
                    record["intact"] = True
            elif match.group(1) == "begin":
                name = match.group(2)
                rows = name.rstrip("*") in ROW_ENVIRONMENTS
                stack.append((name, {"intact": False, "lone": []} if rows else None))
            else:
                names = [name for name, _record in stack]
                if match.group(2) in names:
                    cut = len(names) - 1 - names[::-1].index(match.group(2))
                    close(stack[cut:])
                    del stack[cut:]
        record = _innermost_rows(stack)
        if rows_before or record is not None:
            found.extend((number, match.start(1), "rule") for match in RULE_AFTER_LONE_RE.finditer(line))
            found.extend((number, match.end(), "glued") for match in GLUED_RULE_RE.finditer(line))
        if not markdown or rows_before or record is not None:
            found.extend((number, match.start(1), "spacing") for match in LOST_SPACING_RE.finditer(line))
        body = line.rstrip(" \t")
        odd = (len(body) - len(body.rstrip("\\"))) % 2
        star = None if odd else LONE_STAR_END_RE.search(body)
        if record is not None and (odd or star):
            record["lone"].append((number, star.start(1) if star else len(body) - 1, following[index]))
        if markdown and "$$" in line:
            for _token in DOUBLE_DOLLAR_RE.finditer(line):
                display = not display
            if not display:
                close(stack)
                stack.clear()
    close(stack)
    row_lines = {line for line, _column, kind in found if kind in {"row", "last"}}
    text = "\n".join(lines)
    for block in CASES_BLOCK_RE.finditer(text):
        body = block.group(3)
        start = 0
        for separator in [*ROW_SEPARATOR_RE.finditer(body), None]:
            end = separator.start() if separator else len(body)
            row = body[start:end]
            if len(AMPERSAND_RE.findall(row)) >= 2:
                offset = block.start(3) + start + len(row) - len(row.lstrip())
                first = text.count("\n", 0, offset) + 1
                last_line = text.count("\n", 0, block.start(3) + end) + 1
                if not any(first <= line <= last_line for line in row_lines):
                    found.append((first, -1, "cases"))
            if separator:
                start = separator.end()
    return sorted(set(found))


def restore_row_breaks(source: str) -> tuple[str, list[tuple[int, str]]]:
    """Insert the missing backslash where a lost TeX row break is unambiguous.

    A row end is rewritten only when the next line visibly starts a new row
    (it holds an ``&`` or is a rule); otherwise it may be a deliberate control
    space and stays for the writer to judge from the report.  ``last``
    (harmless; a trailing ``\\\\`` would add an empty numbered line in
    ``align``) and ``cases`` (position unknown) are never rewritten.
    """
    scanned = _row_scan_lines(source, markdown=False)

    def next_row(number: int) -> bool:
        upcoming = next((text.strip() for text in scanned[number:] if text.strip()), "")
        return bool(RULE_START_RE.match(upcoming) or AMPERSAND_RE.search(upcoming))

    fixes = [
        item for item in row_break_findings(source)
        if item[2] in {"rule", "glued", "spacing"} or (item[2] == "row" and next_row(item[0]))
    ]
    if not fixes:
        return source, []
    lines = source.split("\n")
    for number, column, _kind in sorted(fixes, reverse=True):
        text = lines[number - 1]
        lines[number - 1] = text[:column] + "\\" + text[column:]
    return "\n".join(lines), [(number, kind) for number, _column, kind in fixes]


def _line_list(numbers: list[int]) -> str:
    numbers = sorted(set(numbers))
    shown = "、".join(str(number) for number in numbers[:12])
    return shown + (f" 等共 {len(numbers)} 处" if len(numbers) > 12 else "")


def report_row_breaks(paper_dir: Path, sources: list[Path], *, markdown: bool) -> bool:
    """Print row-break findings; return True when any of them blocks."""
    blocked = False
    for path in sources:
        text = path.read_text(encoding="utf-8", errors="ignore")
        label = Path(os.path.relpath(path, paper_dir)).as_posix()
        grouped: dict[str, list[int]] = {}
        for number, _column, kind in row_break_findings(text, markdown=markdown):
            grouped.setdefault(kind, []).append(number)
        for kind in ("row", "rule", "glued", "spacing", "cases", "last"):
            if kind in grouped:
                blocking, message = ROW_BREAK_MESSAGES[kind]
                print(f"{'FAIL' if blocking else 'WARN'}: {label} 第 {_line_list(grouped[kind])} 行：{message}")
                blocked = blocked or blocking
    return blocked


def restore_paper_row_breaks(paper_dir: Path) -> int:
    """Rewrite only unambiguous lost row breaks, keeping bytes and line endings."""
    restored = 0
    for path in active_sources(paper_dir):
        label = Path(os.path.relpath(path, paper_dir)).as_posix()
        try:
            source = path.read_bytes().decode("utf-8")
        except UnicodeDecodeError:
            print(f"WARN: {label} 不是 UTF-8 编码，未自动补回行尾反斜杠")
            continue
        fixed, fixes = restore_row_breaks(source)
        if fixes:
            path.write_bytes(fixed.encode("utf-8"))
            restored += len(fixes)
            print(rf"FIXED: {label} 第 {_line_list([number for number, _kind in fixes])} 行：只剩一个反斜杠的行尾/表线前/行距处已补回 \\")
    print(f"OK: restored {restored} lost row break(s)")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=("normalize", "check", "restore-rows"))
    parser.add_argument("paper_dir", type=Path)
    parser.add_argument("--source-format", choices=("auto", "markdown", "latex"), default="auto")
    parser.add_argument("--strict-layout", action="store_true", help="显式排版审计；默认目录、编号、分页只建议，不阻断生成")
    args = parser.parse_args()

    paper_dir = args.paper_dir.resolve()
    main_tex = paper_dir / "main.tex"
    main_md = paper_dir / "main.md"
    if not main_tex.exists() and not main_md.exists():
        print(f"FAIL: active manuscript missing: {main_tex} / {main_md}")
        return 1

    source_path = (main_md if args.source_format == "markdown" else main_tex
                   if args.source_format == "latex" or main_tex.exists() else main_md)
    if not source_path.is_file():
        print(f"FAIL: active manuscript missing: {source_path.name}")
        return 1
    source = source_path.read_text(encoding="utf-8", errors="ignore")
    markdown = source_path == main_md
    if args.mode == "restore-rows":
        if markdown:
            print("SKIP: Markdown source; row breaks are restored only in TeX")
            return 0
        return restore_paper_row_breaks(paper_dir)
    # A lost row break breaks any paper, modeling or not, so it is checked
    # before the modeling-only policy and blocks regardless of --strict-layout.
    rows_blocked = args.mode == "check" and report_row_breaks(
        paper_dir, [main_md] if markdown else active_sources(paper_dir), markdown=markdown,
    )
    if is_stats_paper(paper_dir, source):
        stats_rc = stats_policy(args.mode, paper_dir, markdown, args.strict_layout)
        return 1 if rows_blocked else stats_rc
    if not is_modeling_paper(paper_dir, source):
        print("SKIP: non-modeling paper")
        return int(rows_blocked)
    mcm = is_mcm_paper(paper_dir)

    if markdown:
        markers = markdown_directory_markers(source)
        try:
            spec = json.loads((paper_dir.parent / ".mh" / "writing_spec.json").read_text(encoding="utf-8-sig"))
        except (OSError, ValueError):
            spec = {}
        if mcm or (spec.get("preset")=="apmcm-docx" and requires_toc(paper_dir)):
            problem = ((spec.get("official_rules") or {}).get("context") or {}).get("problem") or mcm_problem_id(paper_dir)
            if args.mode == "normalize":
                # Keep the file's own line endings (read_text above folded CRLF into LF).
                with main_md.open(encoding="utf-8", errors="ignore", newline="") as handle:
                    raw = handle.read()
                updated, changes = ensure_mcm_markdown_layout(raw, problem)
                if changes:
                    main_md.write_bytes(updated.encode("utf-8"))
                for change in changes:
                    print(f"OK: MCM {change}")
                if mcm_markdown_toc_layout(updated)[2] is None:
                    print("WARN: no Summary Sheet heading followed by a section; contents marker not inserted")
                elif not changes:
                    print("OK: MCM Word layout lines kept")
                return 0
            return max(check_mcm_markdown(source, markers, problem), int(rows_blocked))
        if markers:
            for line, marker in markers:
                print(f"{'FAIL' if args.strict_layout else 'WARN'}: Markdown directory marker {marker!r} at main.md:{line}")
            return 1 if args.strict_layout or rows_blocked else 0
        print("OK: Markdown modeling paper has no body/figure/table directory")
        return int(rows_blocked)

    keep_toc = requires_toc(paper_dir)
    if args.mode == "normalize":
        normalized, count = normalize(source, keep_toc=keep_toc or mcm)
        inserted = False
        if mcm:
            normalized, inserted = ensure_mcm_toc(normalized)
        elif keep_toc:
            if _toc_rule(paper_dir) and "apmcmthesis" in normalized and not has_active_toc(normalized):
                normalized, inserted = re.subn(r"(\\end\{abstract\})", lambda m: m[0]+"\n"+r"\clearpage"+MCM_TOC_BLOCK+r"\clearpage", normalized, count=1)
            else:
                normalized, inserted = ensure_toc(normalized)
        if count or inserted:
            main_tex.write_text(normalized, encoding="utf-8", newline="")
            for suffix in (("lof", "lot") if keep_toc or mcm else ("toc", "lof", "lot")):
                stale = paper_dir / f"main.{suffix}"
                if stale.exists():
                    stale.unlink()
        page_break_count = normalize_body_page_breaks(paper_dir)
        print(
            "OK: modeling structural policy normalized "
            f"({count} directory command(s), {page_break_count} body page break(s) removed"
            + (("; MCM contents page inserted" if inserted else "; MCM contents page kept") if mcm
               else "; official contents page inserted after the abstract" if inserted else "")
            + ")"
        )
        return 0

    if keep_toc and not has_active_toc(source):
        # 官方硬性格式（不符合取消评奖资格），不论是否 --strict-layout 都阻断
        print("FAIL: 按当届要求在摘要页后补目录，核对页码和页眉。")
        return 1
    directory_commands = active_commands(source, LIST_COMMAND_RE if keep_toc or mcm else COMMAND_RE)
    missing_mcm_toc = mcm and not has_active_toc(source)
    unnumbered_displays = paper_unnumbered_displays(paper_dir)
    body_page_breaks = paper_body_page_breaks(paper_dir)
    memo_shrinks = paper_memo_font_shrinks(paper_dir) if mcm else []
    if missing_mcm_toc:
        # An official MCM/ICM submission item, not a layout preference: always blocking.
        print("FAIL: MCM/ICM paper has no active \\tableofcontents; the official statement requires a contents "
              "page right after the one-page Summary Sheet. Put "
              + MCM_TOC_BLOCK + " on the line after \\maketitle (it counts toward the 25 pages).")
    for tex_file, line, token in memo_shrinks:
        # Also blocking: COMAP asks for 12-pt type, and the memo/letter is part of the solution text.
        print(f"FAIL: memo/letter font size changed with \\{token} at {tex_file}:{line}; remove it and keep the "
              "12-pt body size, and tighten the wording if the memo then runs past the length the problem allows")
    if directory_commands or unnumbered_displays or body_page_breaks:
        level = "FAIL" if args.strict_layout else "WARN"
        for line, command in directory_commands:
            print(f"{level}: active \\{command} at main.tex:{line}")
        for tex_file, line, token in unnumbered_displays:
            print(f"{level}: unnumbered display math {token} at {tex_file}:{line}")
        for tex_file, line, token in body_page_breaks:
            print(f"{level}: forced body page break \\{token} at {tex_file}:{line}")
        return 1 if (args.strict_layout or rows_blocked or missing_mcm_toc or memo_shrinks) else 0
    if missing_mcm_toc or memo_shrinks:
        return 1
    if mcm:
        print("OK: MCM contents page present; no list-of pages/forced body page breaks; all display formulas are numbered")
        return int(rows_blocked)
    print("OK: no directories/forced body page breaks; all display formulas are numbered")
    return int(rows_blocked)


if __name__ == "__main__":
    sys.exit(main())

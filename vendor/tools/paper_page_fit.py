#!/usr/bin/env python3
"""压篇幅时量一次页数（编辑器在工作副本里用；2026-10-26）。

用户 10-26 真机实测“论文现在 28 页，美赛限制 25 页，帮我压到 25 页以内”：改稿的模型不能编译，只能在思考里推算
“删这句省一行、这张图限高省零点几页”，三段思考七八万个词元、十几分钟一个字没改，还去 PDF 文件里搜 MediaBox 估图高。
Claude Code 的做法是让模型能验证自己改的结果：改一批、量一下、不够再改。

做的事：在 paper/ 下的临时目录里编译两遍（中间按需跑一次 bibtex / biber，目录和参考文献才在），按比赛口径数页，
量一量哪几页下面有大块留白，打印几行中文，删掉临时目录。不动 paper/main.pdf：改完后台照常统一导出、数页、报回执。

口径和 web/backend/services/editor_pages.py 一致（tests/test_paper_page_fit_1026.py 核对两边数得一样）：
  美赛 = AI Use Report 之前的全部页；国赛 = 摘要页之后、附录之前（PDF 里找不到附录时数摘要页之后的全部页，
  口径里写明这是含附录的上限，不报还差几页）；别的有页数规定的比赛照配置里的 rule 数（赛事口径表
  workflow_engine._PAGE_RULES 的一条，11-04 包 N：MathorCup 这类以前按全文数，和回执、提交包三处三个数；规定没说
  参考文献算不算的两个数都报）；没有 rule 的 = 全文。每次数完记进 _tmp/paper_page_fit_last.json，后台回执拿它对照。
大块留白只在这里写一份：后台开工前也加载这个文件，量正式项目里那份 PDF，写进给改稿模型的提示。

后台开工前把它复制成工作副本里的 _tmp/paper_page_fit.py，旁边的 _tmp/paper_page_fit.json 写好编译器、口径、目标页数、
主文件、这一轮能量几次（max_runs）、参考文献的搜索路径（bib_env，和导出同一套），模型只要在副本根目录运行
`python _tmp/paper_page_fit.py`。也可以手动带参数：
    python paper_page_fit.py [--main paper/main.tex] [--template comp_mcm] [--goal 25] [--engine xelatex 路径]
量过几次记在 _tmp/paper_page_fit_runs.txt（返修轮接着记）；配置里没写 max_runs 时一轮最多量 4 次。
退出码：0 = 量出来了（到没到目标都是 0）或这一轮的次数用完；1 = 编译没过（LaTeX、bibtex / biber 报错，打印出错的几行）；
2 = 没法量（找不到编译器、bibtex / biber、PyMuPDF，编完没出 PDF，超时或别的意外：只打印一句中文，不打印堆栈）。

10-26 审查补的：国赛附录标题被拆成同一行的几段字（\\section*{附\\quad 录}）、书签指在前一页（标题前没加
\\phantomsection）、书签标题有空格或挂在二级下、书签指不到页，附录起点都认得出；国赛找不到附录书签时以前按全文数、
一遍遍说“还多 45 页”，可能诱导模型删附录；bibtex / biber 报错以前不当回事；4 次跨返修轮共用，第一轮用满返修轮一次都
量不了；只剩页眉页脚的整页空白以前不报、正文自然结束处的空白反倒报；意外时打印 Python 堆栈（模型会去读源码、
当成自己改坏了）；后台按文件路径加载这个模块时，以前会改后台进程的标准输出编码。
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from collections import Counter
from pathlib import Path

MAX_RUNS = 4                # 配置里没写 max_runs 时一轮最多量几次（后台写的：第一轮 4 次，返修轮在已用次数上再给 2 次）
PASS_SECONDS = 300
BLANK_SHARE = 0.15          # 正文高度的 15% 以上空着才算“大块留白”（约 6 行）
EMPTY = 100                 # 留白记 100 = 这一页只剩页眉页脚、正文是空的（“整页空着”）；有正文的页最多记 99
MAX_LISTED = 8
CONFIG = Path("_tmp") / "paper_page_fit.json"
RUNS = Path("_tmp") / "paper_page_fit_runs.txt"
TRIAL_RECORD = Path("_tmp") / "paper_page_fit_last.json"   # 最后一次试排数的（后台回执对照用，11-04）
# 国赛 PDF 里找不到“附录”书签时的口径（10-26 审查）：以前按全文数（连摘要页一起算），目标却是正文 30 页，脚本一遍遍说
# “还多 45 页”，可能诱导模型去删附录。现在数摘要页之后的全部页，口径里写清这是含附录的上限；后台 editor_pages 用同一句。
CUMCM_NO_APPENDIX = ("国赛正文上限（摘要页之后到最后一页：PDF 里没找到“附录”书签，后面要是有附录也算进去了，"
                     "正文实际更少，不要为这个数删附录）")

_AI_REPORT = re.compile(r"report\s+on\s+(?:the\s+)?use\s+of\s+(?:generative\s+)?ai|ai\s+use\s+report|"
                        r"use\s+of\s+(?:generative\s+)?ai\s+report", re.I)
_AI_HEADING = re.compile(r"^\s*(?:appendix\s+[a-z0-9]+\s*[:.\-–]?\s*|[a-z0-9]{1,3}[.)]?\s+)?(?:" + _AI_REPORT.pattern
                         + r")(?:\s+tools?)?\s*$", re.I)
_HEADER = re.compile(r"^\s*(?:team\s*#|page\s+\d+\s+of\s+\d+)", re.I)
_TEMPLATE_LINE = re.compile(r"^\s*-\s*template:\s*([A-Za-z0-9_]+)\s*$", re.M)


def say(text: str) -> None:
    print(text, flush=True)


# ── 数页（和 editor_pages._mcm_counted / _pdf_count 同一套规则）──────────────────────────────
def mcm_counted(doc) -> int:
    total = doc.page_count
    texts = [page.get_text() for page in doc]
    start = next((page for _level, title, page in doc.get_toc(simple=True)
                  if page > 1 and _AI_REPORT.search(str(title))), None)
    if start is None:
        start = next((number for number in range(2, total + 1)
                      if any(_AI_HEADING.match(line) for line in texts[number - 1].splitlines())), None)
    if start is None:
        return total
    page = doc[start - 1]
    tops = [line["bbox"][1] for block in page.get_text("dict")["blocks"] for line in block.get("lines", [])
            if _AI_HEADING.match("".join(span["text"] for span in line["spans"]))]
    if not tops:
        for needle in ("Use of AI", "AI Use Report", "USE OF AI"):
            tops.extend(rect.y0 for rect in page.search_for(needle))
    if tops:
        at_top = min(tops) / (float(page.rect.height) or 1.0) <= 0.35
    else:
        lines = [line.strip() for line in texts[start - 1].splitlines() if line.strip()]
        at_top = any(_AI_HEADING.match(line) for line in [x for x in lines if not _HEADER.match(x)][:8])
    return start - 1 if at_top else start


# 国赛：附录从哪一页、哪个位置起（下面几个函数和 editor_pages 里逐字一样，测试核对源码）
_APPENDIX_HEAD = re.compile(r"^\s*(?:附\s*录|appendi(?:x|ces)\b)", re.I)       # 英文赛事的 Appendix 也认（11-04）


def _rows(page) -> list[tuple[float, str, list[str]]]:
    """页上的字按行拼好，从上到下：[(纵坐标, 拼起来的整行, 拼进去的各段)]。纵坐标相差 2pt 以内的几段算同一行，
    按横坐标从左到右拼（10-26 审查：\\section*{附\\quad 录} 在 PDF 里是同一行的“附”“录”两段，逐段匹配找不到标题）。"""
    pieces = []
    for block in page.get_text("dict").get("blocks", []):
        for line in block.get("lines", []):
            text = "".join(span.get("text", "") for span in line.get("spans", [])).strip()
            if text:
                pieces.append((float(line["bbox"][1]), float(line["bbox"][0]), text))
    rows: list[tuple[float, list[tuple[float, str]]]] = []
    for y, x, text in sorted(pieces):
        if rows and y - rows[-1][0] <= 2:
            rows[-1][1].append((x, text))
        else:
            rows.append((y, [(x, text)]))
    out = []
    for y, parts in rows:
        texts = [text for _x, text in sorted(parts)]
        out.append((y, " ".join(texts), texts))
    return out


def _appendix_head(page) -> tuple[float, bool] | None:
    """这一页上“附录”标题那一行（拼好的整行或其中一段以“附录”开头，字间可以有空格）的纵坐标，和它是不是在页首
    （上面除了页眉——页顶 8% 以内——没有别的字）；这一页上没有是 None。"""
    return _head_at(page, _APPENDIX_HEAD)


def appendix_at_top(page) -> bool:
    """附录是不是从这一页的开头起：“附录”标题那一行上面，除了页眉（页顶 8% 以内）没有别的字。找不到标题当在页首。"""
    found = _appendix_head(page)
    return True if found is None else found[1]


def appendix_bookmark(doc) -> int | None:
    """附录书签指的页：标题以“附录”开头（字间可以有空格、全角空格）、哪一级都行，取文档顺序第一个；指不到页的
    （页码小于 1）跳过。没有是 None。10-26 审查：以前只认一级、原样以“附录”开头的，“附 录”、挂在二级下的“附录 A”
    都找不到，整篇当成没有附录；指不到页的书签（页码 -1）还会拿倒数第二页去量。"""
    total = int(doc.page_count)
    return next((int(page) for _level, title, page in doc.get_toc()
                 if _APPENDIX_HEAD.match(str(title)) and 1 <= int(page) <= total), None)


def appendix_split(doc) -> tuple[int, int, str] | None:
    """（附录书签页, 正文最后一页, 附录从哪起）；没有附录书签是 None。附录从哪起：
    "top" = 书签页页首；"middle" = 书签页中间（接在参考文献后面同一页起，这一页的上半截也算正文，10-26 真机实测）；
    "next" = 书签页的下一页页首（10-26 审查：标题前没加 \\phantomsection，书签指在前一页，书签页上找不到标题、
    下一页页首是标题：书签页整页是正文）。两页都找不到标题照旧当附录从书签页页首起。
    PDF 里没有附录书签时（Word 另存的 PDF，11-04 包 N）：从参考文献那页起（没认出参考文献就从第 2 页起）逐页找“附录”
    标题那一行，第一项是标题所在的页；也找不到才是 None。"""
    if appendix_bookmark(doc) is not None:
        return _section_split(doc, _APPENDIX_HEAD, 1, 1)
    refs = _section_split(doc, _REFS_HEAD, 2, 2)
    return _section_split(doc, _APPENDIX_HEAD, 1, refs[0] if refs else 2)


def cumcm_body(doc) -> tuple[int, int, int] | None:
    """国赛正文（页数, 第一页, 最后一页）：摘要页之后、附录之前；PDF 里没有附录书签是 None（编译后的提交检查
    paper_submission_contract._cumcm_page_note 靠它不报）。"""
    split = appendix_split(doc)
    if split is None:
        return None
    last = split[1]
    return max(0, last - 1), 2, last


# ── 正文从哪到哪（11-04 包 N：赛事口径登记在 workflow_engine._PAGE_RULES）：编辑器（editor_pages）、量页数的脚本
#    （tools/paper_page_fit.py）、大数据赛提交包（skills/shared-scripts/bigdata_package.py）里下面几个函数逐字一样，
#    测试核对源码。参考文献、AI 工具使用声明、附录的标题：书签优先，没有书签（Word 另存的 PDF）就逐页找像标题的那一行 ──
_REFS_HEAD = re.compile(r"^\s*(?:[一二三四五六七八九十]+、\s*|\d+(?:\.\d+)*\.?\s+)?(?:参\s*考\s*文\s*献|references|bibliography)\s*$",
                        re.I)
_DECLARATION_HEAD = re.compile(r"^\s*(?:[一二三四五六七八九十]+、\s*|\d+(?:\.\d+)*\.?\s+)?(?:(?:关于\s*)?(?:使用\s*)?(?:生成式\s*)?"
                               r"(?:AI|人工智能)\s*(?:工具\s*)?(?:的\s*)?(?:使用\s*)?(?:情况\s*)?(?:声明|说明|报告)"
                               r"|statement\s+on\s+the\s+use\s+of\s+ai\s+tools|ai\s+tool\s+usage\s+(?:statement|report))\s*$", re.I)
_FRONT_TITLE = re.compile(r"^\s*(?:摘\s*要|目\s*录|承\s*诺\s*书|封\s*面|abstract|summary|(?:table\s+of\s+)?contents)", re.I)
_TOC_ENTRY = re.compile(r"(?:\.{3,}|．{3,}|…{2,}|·{3,}|(?:\.\s+){3,})\s*\d+\s*$")
_SENTENCE_END = re.compile(r"[。，；、,;.]\s*$")


def _head_at(page, head, strict: bool = False) -> tuple[float, bool] | None:
    """这一页上标题那一行（拼好的整行或其中一段合 head，字间可以有空格）的纵坐标，和它是不是在页首（上面除了页眉——页顶
    8% 以内——没有别的字）；这一页上没有是 None。strict（没有书签、逐页找的时候）只认像标题的那一行：去掉空白不超过 30 个
    字、不是带引导点和页码的目录条目、不以句号逗号收尾（正文里折到行首的“附录 B。”这种半句不算）。"""
    rows = _rows(page)

    def fits(line: str, parts: list[str]) -> bool:
        if not (head.match(line) or any(head.match(part) for part in parts)):
            return False
        return not strict or (len(re.sub(r"\s+", "", line)) <= 30 and not _TOC_ENTRY.search(line)
                              and not _SENTENCE_END.search(line))
    found = next((y for y, line, parts in rows if fits(line, parts)), None)
    if found is None:
        return None
    top = 0.08 * (float(page.rect.height) or 1.0)
    return found, not any(top < y < found - 2 for y, _line, _parts in rows)


def _section_split(doc, head, start: int, scan: int, stop: int | None = None) -> tuple[int, int, str] | None:
    """（这一节的书签页或标题页, 它前面正文的最后一页, 从哪起）：标题合 head 的书签（哪一级都行、在第 start 页及以后、
    指得到页的第一个）优先，"top" / "middle" / "next" 和 appendix_split 一样；PDF 里没有这种书签时从第 scan 页起（到第
    stop 页为止，不给就到最后一页）逐页找像标题的那一行（_head_at 的 strict）。都没有是 None。"""
    total = int(doc.page_count)
    mark = next((int(page) for _level, title, page in doc.get_toc()
                 if head.match(str(title)) and max(1, start) <= int(page) <= total), None)
    if mark is not None:
        here = _head_at(doc[mark - 1], head)
        if here is not None:
            return (mark, mark - 1, "top") if here[1] else (mark, mark, "middle")
        if mark < total:
            there = _head_at(doc[mark], head)
            if there is not None and there[1]:
                return mark, mark, "next"
        return mark, mark - 1, "top"
    for number in range(max(1, scan), min(total, stop or total) + 1):
        found = _head_at(doc[number - 1], head, strict=True)
        if found is not None:
            return (number, number - 1, "top") if found[1] else (number, number, "middle")
    return None


def _toc_page(page) -> bool:
    """这一页是目录（或目录的续页）：有字的行一大半（至少两行）是带引导点和页码的目录条目。"""
    lines = [line for _y, line, _parts in _rows(page)]
    entries = sum(1 for line in lines if _TOC_ENTRY.search(line))
    return entries >= 2 and entries >= 0.6 * len(lines)


def _body_first(doc, kind: str) -> int:
    """正文第一页。kind：first = 第 1 页；page2 = 第 2 页（国赛电子版第 1 页是摘要页）；chapter / toc = 书签里摘要、目录、
    承诺书、封面之后的第一章（参考文献、附录、AI 声明不算章），没有这种书签时第 2 页——toc 的第 2 页是目录就从目录后面
    那页起（目录排到第 3 页的，续页大半是带引导点和页码的目录条目）。"""
    total = int(doc.page_count)
    if kind == "first" or total < 2:
        return 1
    if kind == "page2":
        return 2
    ends = (_APPENDIX_HEAD, _REFS_HEAD, _DECLARATION_HEAD)
    chapter = next((int(page) for level, title, page in doc.get_toc() if level == 1 and 1 <= int(page) <= total
                    and not _FRONT_TITLE.match(str(title)) and not any(end.match(str(title)) for end in ends)), None)
    if chapter is not None:
        return chapter
    first = 2
    if kind == "toc" and re.sub(r"\s+", "", doc[1].get_text()).lower().startswith(("目录", "contents")):
        first = 3
        while first < total and _toc_page(doc[first - 1]):
            first += 1
    return first


def body_span(doc, rule: dict) -> tuple[int, int, int, bool, int | None]:
    """按口径表的一条（start、end、refs，见 workflow_engine._PAGE_RULES）数正文：（页数, 第一页, 最后一页, 认没认出数到哪,
    不算参考文献的页数）。end 里的附录、AI 声明哪个先出现就数到它前面；参考文献算正文的（refs 为 True）不在参考文献停，
    不算的（False）停，规定没说的（None）两个都数：页数是连参考文献的（严的那个），最后一项是不算参考文献的（认不出参考文献
    从哪起、或者别的口径都是 None）。附录、参考文献后面的 AI 声明只从参考文献那页起逐页找（正文里折行出现的字不会被认成
    标题）；参考文献前面的 AI 声明也不算正文（MathorCup 规定页数检查不算声明那几行，11-04 c 方案 9.4 第 6 条），只在不算
    参考文献的数里扣得出来。一个结束标题都没认出来：数到全文最后一页，第四项是 False（这是含附录的上限，不能拿去和规定
    比还差几页）。"""
    total = int(doc.page_count)
    first = _body_first(doc, str(rule.get("start") or "page2"))
    ends = [kind for kind in rule.get("end") or ("appendix",) if kind in ("appendix", "declaration")]
    choice = rule.get("refs")
    refs = _section_split(doc, _REFS_HEAD, first, first)
    floor = refs[0] if refs else first
    appendix = _section_split(doc, _APPENDIX_HEAD, first, floor) if "appendix" in ends else None
    late = (_section_split(doc, _DECLARATION_HEAD, first, floor, appendix[0] if appendix else None)
            if "declaration" in ends else None)
    end_with = min((found[1] for found in (appendix, late) if found is not None), default=None)
    end_without = None
    if refs is not None and choice is not True:
        end_without = refs[1] if end_with is None else min(refs[1], end_with)
        # 参考文献前面的声明紧挨着参考文献：只往前看两页
        early = _section_split(doc, _DECLARATION_HEAD, first, max(first, refs[0] - 2), refs[0])
        if early is not None and early[0] <= refs[0]:
            end_without = min(end_without, early[1])
    last = end_without if choice is False and end_without is not None else end_with
    known = last is not None
    last = max(first - 1, last) if known else total
    other = max(0, end_without - first + 1) if choice is None and end_without is not None else None
    return max(0, last - first + 1), first, last, known, other


def span_basis(rule: dict, known: bool = True, without_refs: bool = False) -> str:
    """按口径表的一条（body_span）数出来的页数怎么称呼：编辑器回执、量页数的脚本、项目状态里同一句（脚本里逐字一样）。
    没认出数到哪止的写明是含附录的上限；without_refs 是不算参考文献的那个数。"""
    name = str(rule.get("name") or "")
    name += " " if name[-1:].isascii() and name[-1:].isalnum() else ""          # “MathorCup 正文”“国赛正文”
    start = {"first": "第 1 页起", "page2": "摘要页之后", "chapter": "摘要之后", "toc": "目录之后"}.get(
        str(rule.get("start") or ""), "正文第一页起")
    if not known:
        return (f"{name}正文上限（{start}到最后一页：没认出附录从哪页开始，后面要是有附录也算进去了，正文实际更少，"
                "不要为这个数删附录）")
    chosen = "；按你们定的口径" if rule.get("refs_chosen") else ""
    if without_refs or rule.get("refs") is False:
        return f"{name}正文（{start}、参考文献之前{chosen}）"
    tail = "，不算 AI 声明" if "declaration" in (rule.get("end") or ()) else ""
    return f"{name}正文（{start}到附录之前，含参考文献{tail}{chosen}）"


def counted(doc, template: str, rule: dict | None = None) -> tuple[int, int, str, int, int]:
    """（按口径数的页数, 全文页数, 口径, 计数范围的第一页, 最后一页）。rule：后台写进配置的那条赛事口径（workflow_engine
    .page_rule，11-04 包 N）；国赛、美赛不看它，照下面那两套数，别的比赛照它数，没有就按全文。"""
    total = int(doc.page_count)
    if rule and template not in ("comp_cumcm", "comp_mcm"):
        pages, first, last, known, _other = body_span(doc, rule)
        return pages, total, span_basis(rule, known), first, last
    if template == "comp_cumcm":
        split = appendix_split(doc)
        if split is None:
            return max(0, total - 1), total, CUMCM_NO_APPENDIX, 2, total
        _appendix, last, where = split
        note = f"；附录接在第 {last} 页中间起，这一页的上半截也算正文" if where == "middle" else ""
        return max(0, last - 1), total, f"国赛正文（摘要页之后、附录之前{note}）", 2, last
    if template == "comp_mcm":
        pages = mcm_counted(doc)
        return pages, total, "美赛页数（AI Use Report 之前的全部页）", 1, pages
    return total, total, "全文", 1, total


# ── 大块留白（后台开工前也用这一份）─────────────────────────────────────────────────────
def _boxes(page) -> list[tuple[int, int]]:
    area = page.rect.width * page.rect.height
    out = []
    for kind, rect in page.get_bboxlog():
        if kind.startswith("ignore") or kind == "clip":
            continue
        x0, y0, x1, y1 = rect
        if x1 <= x0 and y1 <= y0:
            continue
        if (x1 - x0) * (y1 - y0) >= 0.9 * area:        # 整页底色
            continue
        out.append((round(y0), round(y1)))
    return out


def blank_pages(doc, first: int, last: int) -> list[tuple[int, int, bool]]:
    """[(页码, 下面空着的百分比, 下一页是不是新的一节开头)]，空得最多的排前面，最多 8 页；百分比 100（EMPTY）=
    整页空着：只剩页眉页脚、正文是空的（10-26 审查：以前这种页直接跳过，最该报的反倒不报）。
    页眉页脚（六成以上的页上同一位置都有、离页边 12% 以内）不算正文；“写满”的位置按各页正文最低处的高位数算。
    第 1 页、全文最后一页、计数范围的最后一页（正文、参考文献写到那里自然结束，下面空着不是排版的毛病，10-26 审查）、
    目录页、计数范围以外的页不列。"""
    pages = [_boxes(page) for page in doc]
    if len(pages) < 3:
        return []
    height = float(doc[0].rect.height) or 1.0
    edge = 0.12 * height
    seen = Counter()
    for boxes in pages:
        for y0, y1 in set(boxes):
            if y1 <= edge or y0 >= height - edge:
                seen[(y0, y1)] += 1
    repeated = {pos for pos, n in seen.items() if n >= 0.6 * len(pages)}
    bodies = [[b for b in boxes if b not in repeated] for boxes in pages]
    inner = [b for b in bodies[1:-1] if b]
    if not inner:
        return []
    tops = sorted(min(y0 for y0, _ in b) for b in inner)
    bottoms = sorted(max(y1 for _, y1 in b) for b in inner)
    top, floor = tops[len(tops) // 2], bottoms[int(len(bottoms) * 0.8)]
    span = max(1.0, floor - top)
    starts = {page for level, _title, page in doc.get_toc() if level == 1}
    out = []
    for number in range(max(2, first), min(last - 1, doc.page_count - 1) + 1):
        body = bodies[number - 1]
        head = doc[number - 1].get_text()[:200]
        if "目录" in head or "Contents" in head:
            continue
        if not body:
            out.append((number, EMPTY, (number + 1) in starts))
            continue
        share = (floor - max(y1 for _, y1 in body)) / span
        if share >= BLANK_SHARE:
            out.append((number, min(EMPTY - 1, int(round(share * 100))), (number + 1) in starts))
    out.sort(key=lambda item: -item[1])
    return out[:MAX_LISTED]


def blank_text(items) -> str:
    return "、".join((f"第 {n} 页整页空着" if share >= EMPTY else f"第 {n} 页下面约 {share}% 空着")
                    + ("（下一页是新的一节）" if starts else "") for n, share, starts in items)


def pdf_blanks(pdf, template: str, rule: dict | None = None) -> list[tuple[int, int, bool]]:
    """一份 PDF 按口径数的页里的大块留白（后台开工前用；rule 同 counted，只量正文范围，11-04 包 N：以前 MathorCup 按全文数，
    把附录第 34、35 页也列进去）。读不了是空列表。"""
    try:
        import fitz
        with fitz.open(str(pdf)) as doc:
            if not doc.is_pdf or doc.needs_pass:
                return []
            _pages, _total, _basis, first, last = counted(doc, template, rule)
            return blank_pages(doc, first, last)
    except Exception:  # noqa: BLE001 - 量不出来就不报留白
        return []


# ── 编译 ──────────────────────────────────────────────────────────────────────────────
class CannotMeasure(Exception):
    """没法量（找不到 bibtex / biber、程序起不来……）：main 打印一句中文、退出 2，不打印堆栈（10-26 审查）。"""


def _template(root: Path) -> str:
    try:
        found = _TEMPLATE_LINE.search((root / "CLAUDE.md").read_text(encoding="utf-8", errors="replace"))
    except OSError:
        return ""
    return found.group(1) if found else ""


def _max_runs(preset: dict) -> int:
    try:
        value = int(preset.get("max_runs") or MAX_RUNS)
    except (TypeError, ValueError):
        value = MAX_RUNS
    return max(1, value)


def _count_run(root: Path, limit: int) -> tuple[int, bool]:
    """（这是第几次, 能不能量）。量过几次记在 _tmp/ 里，返修轮接着记；这一轮能量到第几次看配置的 max_runs（后台每轮放
    脚本时写：第一轮 4 次，副本里量过的话在已用次数上再给 2 次。10-26 审查：以前 4 次跨返修轮共用，第一轮用满、返修轮
    一次都量不了）。次数用完了不再往上记。"""
    path = root / RUNS
    try:
        done = int(path.read_text(encoding="utf-8").strip() or 0)
    except (OSError, ValueError):
        done = 0
    if done >= limit:
        return done, False
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(str(done + 1), encoding="utf-8")
    return done + 1, True


def _errors(log: str) -> str:
    lines = log.splitlines()
    picked = []
    for i, line in enumerate(lines):
        if line.startswith("!") or re.search(r"\.tex:\d+:", line):
            picked.extend(lines[i:i + 2])
            if len(picked) >= 8:
                break
    return "\n".join(picked) or "\n".join(lines[-8:])


# “ : \bibdata{refs” 这种上下文行以“空白 + 冒号 + 空白”开头；统计表里的“:= -- 7”不算
_BIB_ERROR = re.compile(r"error|couldn't|could not|can't|cannot|not found|i found no|repeated entry|illegal|---line|^\s*:\s",
                        re.I)


def _bib_errors(text: str) -> str:
    """bibtex / biber 日志（.blg）或输出里出错的几行；挑不出来给最后几行。"""
    lines = [line.rstrip() for line in text.splitlines() if line.strip()]
    picked = [line for line in lines if _BIB_ERROR.search(line)] or lines[-8:]
    return "\n".join(picked[:8])


def compile_twice(paper: Path, main: str, engine: str, build: Path, bib_env: dict | None = None) -> tuple[bool, str]:
    env = dict(os.environ)
    env["PATH"] = os.pathsep.join([str(Path(engine).parent), env.get("PATH", "")])
    # 参考文献的搜索路径和导出一样（10-26 审查）：后台用 editor_tex_runtime.bibliography_environment 算好写进配置的
    # bib_env（paper/、随软件带的 bst 目录，结尾的分隔符保留默认搜索路径），有就用；手动运行没有配置时照旧只加 paper/
    for name in ("BIBINPUTS", "BSTINPUTS"):
        mine = str((bib_env or {}).get(name) or "").rstrip(os.pathsep) or str(paper)
        env[name] = os.pathsep.join([mine, env.get(name, "")])
    cmd = [engine, "-interaction=nonstopmode", "-halt-on-error", "-file-line-error", "-no-shell-escape",
           f"-output-directory={build}", main]
    flags = {"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {}
    stem = Path(main).stem

    def run(args, cwd):
        try:
            return subprocess.run(args, cwd=cwd, env=env, capture_output=True, text=True, encoding="utf-8",
                                  errors="replace", timeout=PASS_SECONDS, **flags)
        except OSError as exc:                      # 程序不在、起不来
            raise CannotMeasure(f"{Path(str(args[0])).name} 起不来（{exc.strerror or exc}）") from exc

    def failed(result) -> str:
        log = build / (stem + ".log")
        return _errors(log.read_text(encoding="utf-8", errors="replace") if log.is_file() else result.stdout or "")

    def bibliography(tool: str, args, cwd, *, retry: bool = False) -> str:
        """跑 bibtex / biber；退出码不是 0 就当编译没过，和导出一样（editor_exports.latex_draft；10-26 审查：以前不看
        退出码，参考文献没出来照样报页数）。bibtex 原生崩溃（退出码为负或 0x80000000 以上）像导出那样再跑一次。"""
        for _attempt in range(2 if retry else 1):
            result = run(args, cwd)
            if result.returncode == 0:
                return ""
            if not (result.returncode < 0 or result.returncode >= 0x80000000):
                break
        blg = build / (stem + ".blg")
        text = blg.read_text(encoding="utf-8", errors="replace") if blg.is_file() else ""
        detail = _bib_errors(text if text.strip() else (result.stdout or "") + "\n" + (result.stderr or ""))
        return f"参考文献没处理过（{tool} 退出码 {result.returncode}）：\n{detail}"

    first = run(cmd, paper)
    if first.returncode != 0:
        return False, failed(first)
    aux = build / (stem + ".aux")
    why = ""
    if (build / (stem + ".bcf")).is_file():
        biber = shutil.which("biber", path=env["PATH"])
        if not biber:
            raise CannotMeasure("这台电脑上找不到 biber（论文用 biblatex 排参考文献，要用它处理）")
        why = bibliography("biber", [biber, "--input-directory", str(build), "--output-directory", str(build), stem],
                           paper)
    elif aux.is_file() and "\\bibdata" in aux.read_text(encoding="utf-8", errors="replace"):
        sibling = Path(engine).parent / ("bibtex.exe" if os.name == "nt" else "bibtex")
        bibtex = str(sibling) if sibling.is_file() else shutil.which("bibtex", path=env["PATH"])
        if not bibtex:
            raise CannotMeasure("这台电脑上找不到 bibtex（论文的参考文献要用它处理）")
        why = bibliography("bibtex", [bibtex, stem], build, retry=True)
    if why:
        return False, why
    second = run(cmd, paper)
    if second.returncode != 0:
        return False, failed(second)
    return True, ""


def _config(root: Path) -> dict:
    try:
        value = json.loads((root / CONFIG).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return value if isinstance(value, dict) else {}


def main(argv=None) -> int:
    """意外（文件读写不了、PDF 打不开……）也只打印一句中文、退出 2（10-26 审查：以前打印 Python 堆栈，模型会去读脚本
    源码、当成自己改坏了）。"""
    try:
        return _measure(argv)
    except CannotMeasure as exc:
        say(f"没法量：{exc}。按现在的改动交给后台，后台导出时会数页。")
        return 2
    except subprocess.TimeoutExpired:
        say(f"试排超过 {PASS_SECONDS} 秒没编完，不再量：按现在的改动交给后台。")
        return 2
    except Exception as exc:  # noqa: BLE001 - 量不了就说一句，不打印堆栈
        say(f"没法量：试排时出了意外（{type(exc).__name__}：{exc}）。按现在的改动交给后台，后台导出时会数页。")
        return 2


def _measure(argv) -> int:
    parser = argparse.ArgumentParser(description="压篇幅时量一次页数")
    parser.add_argument("--main", default="")
    parser.add_argument("--template", default="")
    parser.add_argument("--goal", type=int, default=0)
    parser.add_argument("--engine", default="")
    args = parser.parse_args(argv)
    root = Path.cwd()
    preset = _config(root)
    main_rel = args.main or str(preset.get("main") or "paper/main.tex")
    main_tex = (root / main_rel).resolve()
    if not main_tex.is_file() or not main_tex.is_relative_to(root.resolve()):
        say(f"没法量：工作副本里找不到 {main_rel}（要在副本根目录运行）。")
        return 2
    engine = args.engine or str(preset.get("engine") or "")
    if not engine or not Path(engine).is_file():
        engine = shutil.which("xelatex") or shutil.which("pdflatex") or ""
    if not engine:
        say("没法量：这台电脑上找不到 LaTeX 编译器。按估算改完交给后台，后台导出时会数页。")
        return 2
    try:
        import fitz
    except ImportError:
        say("没法量：这台电脑的 Python 里没有 PyMuPDF（import fitz 失败），数不了页。按估算改完交给后台，后台导出时会数页。")
        return 2
    limit = _max_runs(preset)
    runs, allowed = _count_run(root, limit)
    if not allowed:
        say(f"已经量过 {runs} 次了，这一轮能量的次数用完了，不再量：按现在的改动交给后台，后台导出时会数页、在回执里报。")
        return 0
    template = args.template or str(preset.get("template") or "") or _template(root)
    try:
        goal = int(args.goal or preset.get("goal") or 0)
    except (TypeError, ValueError):
        goal = 0
    bib_env = preset.get("bib_env") if isinstance(preset.get("bib_env"), dict) else None
    # 赛事口径（11-04 包 N）：后台按 workflow_engine.page_rule 写进配置；手动运行没有配置时国赛、美赛照旧，别的按全文
    rule = preset.get("rule") if isinstance(preset.get("rule"), dict) else None
    paper = main_tex.parent
    build = Path(tempfile.mkdtemp(prefix=".page-fit-", dir=paper))
    try:
        ok, why = compile_twice(paper, main_tex.name, engine, build, bib_env=bib_env)
        if not ok:
            say("试排没编译过（改到的地方可能有语法错，先修好再量）：\n" + why)
            say(f"这一次也算：这是第 {runs} 次量，还能量 {max(0, limit - runs)} 次。")
            return 1
        pdf = build / (main_tex.stem + ".pdf")
        if not pdf.is_file():
            say("没法量：编译没报错，但没生成 PDF（正文是不是空了，或者 \\end{document} 提前了？）。"
                "按现在的改动交给后台，后台导出时会数页。")
            return 2
        with fitz.open(str(pdf)) as doc:
            pages, total, basis, first, last = counted(doc, template, rule)
            span = body_span(doc, rule) if rule and template not in ("comp_cumcm", "comp_mcm") else None
            blanks = blank_pages(doc, first, last)
    finally:
        shutil.rmtree(build, ignore_errors=True)
    upper = basis == CUMCM_NO_APPENDIX or bool(span and not span[3])     # 含附录的上限（认不出正文数到哪止）
    other = span[4] if span else None                                     # 规定没说参考文献算不算时：不算参考文献的数
    if other is not None:
        line = (f"试排结果：{span_basis(rule, True, without_refs=True)} {other} 页；连参考文献算（{basis}）{pages} 页"
                + (f"（全文 {total} 页）" if total != pages else ""))
    else:
        line = f"试排结果：{basis} {pages} 页" + (f"（全文 {total} 页）" if total != pages else "")
    if goal:
        over = pages - goal
        if over <= 0:
            line += f"；目标 {goal} 页以内，已经到了，可以停了。"
        elif upper:
            # 含附录的上限（10-26 审查）：不说“还多 N 页”，免得模型为凑这个数去删附录
            line += f"；目标 {goal} 页以内。这个数是含附录的上限，不要拿它算还差几页；正文到底几页请以用户核对为准。"
        elif other is not None:
            line += (f"；目标 {goal} 页以内：连参考文献算还多 {over} 页"
                     + ("，不算参考文献已经到了" if other <= goal else f"，不算参考文献也还多 {other - goal} 页")
                     + "（规定没说参考文献算不算，两个数都照实告诉用户，别替他定）。")
        else:
            line += f"；目标 {goal} 页以内，还多 {over} 页。"
    else:
        line += "。"
    say(line)
    try:
        # 记下这一次数的（11-04 包 N）：后台回执拿它和最后导出后数的对照，对不上就两边都写
        record = {"pages": pages, "total": total, "basis": basis, "run": runs}
        if other is not None:
            record["without_refs"] = other
        (root / TRIAL_RECORD).write_text(json.dumps(record, ensure_ascii=False), encoding="utf-8")
    except OSError:
        pass
    if blanks:
        say("大块留白：" + blank_text(blanks) + "。")
    left = max(0, limit - runs)
    say(f"这是第 {runs} 次量，还能量 {left} 次" + ("（这一轮不能再量了，改完直接交给后台）" if not left else "")
        + "；只编译两遍，和后台最后导出的可能差一两行；paper/main.pdf 没动。")
    return 0


if __name__ == "__main__":
    # 只在直接运行时改标准输出的编码（10-26 审查：以前写在文件开头，后台按文件路径加载这个模块量留白时，
    # 把后台进程自己的标准输出也改了）
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())

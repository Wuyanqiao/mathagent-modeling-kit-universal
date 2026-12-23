#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""统计建模“自圆其说”轻检查：结果、数据登记、论文三者前后对得上。

统计建模（全国大学生统计建模大赛）不追求“算得对”，只查零歧义的自相矛盾：

  analysis 阶段（数据采集与统计分析之后）
    FAIL  TOPIC_PLAN.md 列了 K 个研究问题（### 研究问题N：短标题），某个 n≤K 缺
          figures/problem_{n}_results.json，或该文件自报失败（status=failed/error、
          带 error/traceback）或不是合法 JSON
    FAIL  DATA_SOURCES.json 缺失、解析失败、没有登记数据集、登记的文件不存在；
          模拟数据（origin=simulated）的 source 没写“模拟生成”（不得冒充真实机构）
    FAIL  有模拟数据，但 RESULTS.md 没写“模拟”
    提示  code/*.py 读取的 user_data/、data/raw/ 文件没登记；结果缺 n_obs；
          回归类结果缺 p 值或置信区间（统计规范只提示、不拦）

  paper 阶段（论文写完之后）
    FAIL  有模拟数据，但论文（paper/main.tex、paper/sections/*.tex 或 paper/main.md）没写“模拟”
    FAIL  某个研究问题在论文里既没出现“研究问题N”，也没出现它的短标题
    FAIL  正文字符数（计空格）超过上限（2026 年大赛通知：不得超过 16000；工作区说明可用
          MH_STATS_BODY_CHAR_LIMIT=<n> 改上限）。正文 = 第一章到最后一章，不含摘要、目录、
          清单、参考文献、附录；表格文字、图题、公式计入，图片不计（按 Word“字符数(计空格)”口径估算）
    FAIL  内容太薄（正文 ≥3000 字符才查；K = 研究问题数）：正文表格少于 2+2K 张、带编号的公式少于
          3+3K 个（新建页面填了“最少表格数”时表格按用户的数）
    提示  结论部分没提到某个研究问题；正文字符数超过上限的 95%；附录表格少于 K 张；叙述文字
          （不含表格、公式、图题）超过正文字符数的 65%；某段复述了 8 个及以上小数（数字应进表）

  plan 阶段（选题与数据规划之后，核对 TOPIC_PLAN.md 的图表规划）
    FAIL  缺 FIGURE_MANIFEST；数据图在“图表预规划”里没有说明行或没写配方编号
    FAIL  研究问题用到某类方法，却缺该方法套餐的必选图（综合评价→多维度对比、DID→平行趋势/
          事件研究、空间计量→Moran/LISA、预测→预测对比、分类→混淆矩阵/ROC、机器学习→SHAP/
          特征重要性、中介/调节/门槛/异质性/分位数→各自的结果图）
    提示  已确认开工问卷的项目按用户计划作图。进阶图型占比 40%、同一配方最多使用 3 次、
          数据图 3+3K 张（K = 研究问题数）仅供参考，无需凑数补图。旧项目仍执行原有数量检查。
    FAIL  “图表预规划”缺“表格清单”一节，或放正文的表少于 2+2K 张（章节写“附录”的算附录表；
          新建页面填了“最少表格数”时按用户的数）
    提示  某个研究问题没有对应的结果图；综合评价没有指标体系结构图；数据是省/市/县等地理单元
          却没有空间分布图（地图或时空热力图，只建议、不强制）；附录表少于 K 张

用法：python _utils/stats_coherence_check.py --stage analysis|paper|plan [--root .]
退出码：0 通过（可带提示）；1 有自相矛盾；2 不适用（不是统计建模工作区：CLAUDE.md
        没有 MH_STATS_MODE=1 且没有 TOPIC_PLAN.md）；3 检查本身没跑成。
末行固定打印：STATS_COHERENCE stage=<stage> fail=<n> warn=<n>
只用 Python 标准库。
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

EXIT_OK, EXIT_FAIL, EXIT_NOT_APPLICABLE, EXIT_UNAVAILABLE = 0, 1, 2, 3
STATS_FLAG_RE = re.compile(r"MH_STATS_MODE\s*=\s*1\b")
QUESTION_HEADING_RE = re.compile(
    r"^###\s*研究问题\s*([一二三四五六七八九十]+|\d+)\s*(?:[：:、.．\s]\s*(.*?))?\s*#*\s*$"
)
CN_DIGITS = {"一": 1, "二": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7, "八": 8, "九": 9}
CN_NUMERALS = ["", "一", "二", "三", "四", "五", "六", "七", "八", "九", "十",
               "十一", "十二", "十三", "十四", "十五", "十六", "十七", "十八", "十九", "二十"]
FAILED_STATUSES = {"failed", "fail", "error", "exception", "crashed"}
DATA_EXTENSIONS = r"csv|tsv|txt|xlsx?|json|parquet|feather|dta|sav|sas7bdat|rds|pkl|pickle|h5|npz|npy|zip"
DATA_PATH_RE = re.compile(
    r"""["']((?:\.{1,2}/)*(?:user_data|data/raw)/[^"'\n]+?\.(?:""" + DATA_EXTENSIONS + r"""))["']""",
    re.IGNORECASE,
)
REGRESSION_RE = re.compile(
    r"回归|regress|固定效应|随机效应|面板|双重差分|工具变量|"
    r"\b(?:ols|logit|probit|glm|tobit|did|iv|2sls|panel)\b",
    re.IGNORECASE,
)
P_VALUE_KEY_RE = re.compile(
    r"(?:^|[_\s])(?:p|pval|pvalue|p_value|p_values|pvalues)(?:$|[_\s])|^p值$|^p>\|[tz]\|$|^sig(?:nificance)?$",
    re.IGNORECASE,
)
CI_KEY_RE = re.compile(r"(?:^|_)ci(?:_|$|\d)|conf|置信区间|interval|lower|upper", re.IGNORECASE)


class Report:
    def __init__(self) -> None:
        self.fails: list[str] = []
        self.warns: list[str] = []
        self.notes: list[str] = []

    def fail(self, message: str) -> None:
        self.fails.append(message)

    def warn(self, message: str) -> None:
        self.warns.append(message)


def chinese_to_int(token: str) -> int | None:
    """一~九十九 与阿拉伯数字。"""
    if token.isdigit():
        return int(token)
    if token == "十":
        return 10
    if "十" in token:
        head, _, tail = token.partition("十")
        tens = CN_DIGITS.get(head, 1) if head else 1
        ones = CN_DIGITS.get(tail, 0) if tail else 0
        if (head and head not in CN_DIGITS) or (tail and tail not in CN_DIGITS):
            return None
        return tens * 10 + ones
    return CN_DIGITS.get(token)


def numeral(n: int) -> str:
    return CN_NUMERALS[n] if 0 < n < len(CN_NUMERALS) else str(n)


def read_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def is_stats_workspace(root: Path) -> bool:
    return bool(STATS_FLAG_RE.search(read_text(root / "CLAUDE.md"))) or (root / "TOPIC_PLAN.md").is_file()


def has_confirmed_intake(root: Path) -> bool:
    """This script also runs from a copied _utils directory without the kit package."""
    try:
        spec = json.loads((root / ".mh" / "writing_spec.json").read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return False
    intake = spec.get("intake") if isinstance(spec, dict) else None
    return isinstance(intake, dict) and intake.get("confirmed") is True


def research_questions(root: Path) -> list[tuple[int, str]]:
    """TOPIC_PLAN.md 里的（序号, 短标题），按序号去重排序。

    有“## 研究问题”一节时只数这一节（候选题目里也可能写研究问题），没有就数全文。
    """
    lines = read_text(root / "TOPIC_PLAN.md").splitlines()
    start = next((i for i, line in enumerate(lines) if re.match(r"^##\s*研究问题\s*$", line.strip())), None)
    if start is not None:
        end = next((i for i in range(start + 1, len(lines)) if re.match(r"^##\s", lines[i].strip())), len(lines))
        lines = lines[start + 1:end]
    found: dict[int, str] = {}
    for line in lines:
        match = QUESTION_HEADING_RE.match(line.strip())
        if not match:
            continue
        number = chinese_to_int(match.group(1))
        if number is None or number in found:
            continue
        found[number] = (match.group(2) or "").strip().strip("*").strip()
    return sorted(found.items())


def load_data_sources(root: Path, report: Report) -> list[dict[str, Any]] | None:
    path = root / "DATA_SOURCES.json"
    if not path.is_file():
        report.fail("缺少 DATA_SOURCES.json：每份数据都要登记来源（用户上传/公开下载/模拟生成）、文件和处理说明")
        return None
    try:
        payload = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        report.fail(f"DATA_SOURCES.json 不是合法 JSON：{exc}")
        return None
    datasets = payload.get("datasets") if isinstance(payload, dict) else None
    if not isinstance(datasets, list) or not datasets:
        report.fail("DATA_SOURCES.json 没有登记任何数据集（顶层应为 {\"datasets\": [...]}）")
        return None
    clean: list[dict[str, Any]] = []
    for index, item in enumerate(datasets, 1):
        if not isinstance(item, dict):
            report.fail(f"DATA_SOURCES.json 第 {index} 项不是对象")
            continue
        clean.append(item)
    return clean


def normalise(path_text: str) -> str:
    text = path_text.replace("\\", "/").strip()
    while text.startswith("./"):
        text = text[2:]
    return text.lstrip("/")


def check_data_sources(root: Path, datasets: list[dict[str, Any]], report: Report) -> set[str]:
    registered: set[str] = set()
    for index, item in enumerate(datasets, 1):
        name = str(item.get("name") or f"第 {index} 个数据集")
        origin = str(item.get("origin") or "").strip().lower()
        source = str(item.get("source") or "").strip()
        if origin not in {"user", "public", "simulated"}:
            report.warn(f"数据集“{name}”的 origin 应为 user/public/simulated，实际为“{origin or '空'}”")
        if origin == "simulated" and "模拟" not in source:
            report.fail(f"数据集“{name}”是模拟数据，source 必须写“模拟生成”，不得写真实机构名（现为“{source or '空'}”）")
        files = item.get("files")
        if not isinstance(files, list) or not files:
            report.fail(f"数据集“{name}”没有登记文件（files 为空）")
            continue
        for raw in files:
            relative = normalise(str(raw))
            candidate = Path(str(raw))
            target = candidate if candidate.is_absolute() else root / relative
            if candidate.is_absolute():
                try:
                    relative = candidate.resolve().relative_to(root).as_posix()
                except ValueError:
                    pass
            registered.add(relative)
            if not target.is_file():
                report.fail(f"DATA_SOURCES.json 登记的文件不存在：{raw}（数据集“{name}”）")
    return registered


def has_simulated(datasets: list[dict[str, Any]] | None) -> bool:
    return any(str(item.get("origin") or "").strip().lower() == "simulated" for item in datasets or [])


def iter_keys(value: Any):
    if isinstance(value, dict):
        for key, child in value.items():
            yield str(key)
            yield from iter_keys(child)
    elif isinstance(value, list):
        for child in value:
            yield from iter_keys(child)


def check_results(root: Path, questions: list[tuple[int, str]], report: Report) -> None:
    for number, _title in questions:
        path = root / "figures" / f"problem_{number}_results.json"
        label = f"研究问题{numeral(number)}"
        if not path.is_file():
            report.fail(f"{label} 缺少结果文件 figures/problem_{number}_results.json")
            continue
        raw = read_text(path)
        if "Traceback (most recent call last)" in raw:
            report.fail(f"{label} 的结果文件里有 Python 报错堆栈（Traceback），分析没有跑通")
            continue
        try:
            payload = json.loads(raw.lstrip("\ufeff"))
        except json.JSONDecodeError as exc:
            report.fail(f"{label} 的结果文件不是合法 JSON：{exc}")
            continue
        if not isinstance(payload, dict):
            report.fail(f"{label} 的结果文件顶层应为对象（含 research_question、status、method 等）")
            continue
        status = str(payload.get("status") or "").strip().lower()
        error = payload.get("error")
        trace = payload.get("traceback")
        # ⛔ "error" 也可能是统计量（如预测误差 "error": 3.6），只有状态不是 ok 且它是报错文字时才算失败。
        failed = (
            status in FAILED_STATUSES
            or (status != "ok" and isinstance(error, str) and error.strip())
            or (isinstance(trace, str) and trace.strip())
        )
        if failed:
            report.fail(f"{label} 的结果文件自报失败（status={payload.get('status')!r}），分析没有完成")
            continue
        if not status:
            report.warn(f"{label} 的结果文件缺 status 字段（约定为 \"status\": \"ok\"）")
        if "research_question" not in payload:
            report.warn(f"{label} 的结果文件缺 research_question 字段")
        if "n_obs" not in payload:
            report.warn(f"{label} 的结果缺 n_obs（样本量），论文里无法说明结论基于多少观测")
        method = str(payload.get("method") or "")
        if REGRESSION_RE.search(method):
            keys = list(iter_keys(payload))
            if not any(P_VALUE_KEY_RE.search(key) for key in keys):
                report.warn(f"{label} 是回归类方法（{method[:30]}），结果里没有 p 值（统计规范提示，不拦）")
            if not any(CI_KEY_RE.search(key) for key in keys):
                report.warn(f"{label} 是回归类方法（{method[:30]}），结果里没有置信区间（统计规范提示，不拦）")


def check_code_reads(root: Path, registered: set[str], report: Report) -> None:
    code_dir = root / "code"
    if not code_dir.is_dir():
        return
    unregistered: list[str] = []
    for script in sorted(code_dir.rglob("*.py")):
        for match in DATA_PATH_RE.finditer(read_text(script)):
            relative = normalise(re.sub(r"^(?:\.\./)+", "", match.group(1).replace("\\", "/")))
            if relative not in registered and relative not in unregistered:
                unregistered.append(relative)
    for relative in unregistered[:10]:
        report.warn(f"代码读取的数据文件未在 DATA_SOURCES.json 登记：{relative}")


def strip_tex_comments(text: str) -> str:
    text = re.sub(r"(?m)(?<!\\)%.*$", "", text)
    # 模板里没替换掉的占位说明（如“[中文摘要内容：…使用模拟数据时如实写明]”）不是论文内容。
    return re.sub(r"\[(?:中文摘要内容|English abstract|附录内容|致谢内容)[^\]]*\]", "", text)


def paper_text(root: Path) -> tuple[str, list[tuple[str, str]]]:
    """论文全文（注释已去）与（文件名, 正文）列表；LaTeX 与 Word 源稿都认。"""
    paper = root / "paper"
    parts: list[tuple[str, str]] = []
    main_tex = paper / "main.tex"
    if main_tex.is_file():
        parts.append(("main.tex", strip_tex_comments(read_text(main_tex))))
    for section in sorted((paper / "sections").glob("*.tex")):
        parts.append((f"sections/{section.name}", strip_tex_comments(read_text(section))))
    main_md = paper / "main.md"
    if main_md.is_file():
        parts.append(("main.md", re.sub(r"<!--.*?-->", "", read_text(main_md), flags=re.S)))
    return "\n".join(text for _name, text in parts), parts


def squash(text: str) -> str:
    return re.sub(r"[\s\u3000~]+", "", text)


def mentions_question(text: str, number: int, title: str) -> bool:
    flat = squash(text)
    if f"研究问题{numeral(number)}" in flat or re.search(rf"研究问题{number}(?!\d)", flat):
        return True
    short = squash(re.sub(r"[“”\"'《》]", "", title))
    return bool(short) and len(short) >= 2 and short in squash(re.sub(r"[“”\"'《》]", "", text))


def conclusion_text(parts: list[tuple[str, str]]) -> str | None:
    """最后一个标题含“结论”的章节正文（LaTeX \\section 或 Markdown ##）。"""
    joined = "\n".join(text for _name, text in parts)
    tex_heads = list(re.finditer(r"\\section\*?\s*\{([^{}]*)\}", joined))
    for index in range(len(tex_heads) - 1, -1, -1):
        if "结论" in tex_heads[index].group(1):
            end = tex_heads[index + 1].start() if index + 1 < len(tex_heads) else len(joined)
            return joined[tex_heads[index].end():end]
    md_heads = list(re.finditer(r"(?m)^#{1,2}\s+(.+)$", joined))
    for index in range(len(md_heads) - 1, -1, -1):
        if "结论" in md_heads[index].group(1):
            end = md_heads[index + 1].start() if index + 1 < len(md_heads) else len(joined)
            return joined[md_heads[index].end():end]
    return None


def run_analysis(root: Path, questions: list[tuple[int, str]], report: Report) -> None:
    check_results(root, questions, report)
    datasets = load_data_sources(root, report)
    registered: set[str] = set()
    if datasets is not None:
        registered = check_data_sources(root, datasets, report)
    results_md = root / "RESULTS.md"
    if has_simulated(datasets):
        if not results_md.is_file():
            report.fail("使用了模拟数据，但缺少 RESULTS.md，无法如实说明数据是模拟的")
        elif "模拟" not in read_text(results_md):
            report.fail("使用了模拟数据（DATA_SOURCES.json 有 origin=simulated），但 RESULTS.md 没有写明“模拟”")
    elif not results_md.is_file():
        report.warn("缺少 RESULTS.md（数据说明与各研究问题结果汇总）")
    check_code_reads(root, registered, report)


# ---------------------------------------------------------------------------
# 正文字符数（计空格）：按 Word“字数统计 → 字符数(计空格)”口径从源稿估算
# ---------------------------------------------------------------------------
DEFAULT_BODY_CHAR_LIMIT = 16000          # 2026 年（第十二届）大赛通知：论文正文字符数（计空格）不得超过 16000
CHAR_LIMIT_RE = re.compile(r"MH_STATS_BODY_CHAR_LIMIT\s*=\s*(\d+)")
CJK_CHAR = r"\u3000-\u303f\u3400-\u9fff\uf900-\ufaff\uff00-\uffef"
DROP_ARG_COMMANDS = ("label", "includegraphics", "vspace", "hspace", "needspace", "cline", "cmidrule", "zihao",
                     "fontsize", "CJKfamily", "setcounter", "addtocounter", "resizebox", "scalebox",
                     "bibliographystyle", "bibliography", "input", "include", "pdfbookmark", "addcontentsline",
                     "setlength", "phantomsection", "linespread", "renewcommand", "captionsetup", "pagenumbering")


def body_char_limit(root: Path) -> int:
    match = CHAR_LIMIT_RE.search(read_text(root / "CLAUDE.md"))
    return int(match.group(1)) if match else DEFAULT_BODY_CHAR_LIMIT


def user_minimum(root: Path, key: str) -> int | None:
    """新建页面“高级选项”里用户填的最少数量（CLAUDE.md 参数段 `- min_figures: 8`）；auto/没填返回 None。"""
    match = re.search(rf"(?m)^\s*-\s*{re.escape(key)}\s*:\s*(\d+)\s*$", read_text(root / "CLAUDE.md"))
    value = int(match.group(1)) if match else 0
    return value if value > 0 else None


def _braced(text: str, start: int) -> tuple[str, int]:
    """text[start] 是 '{'：返回花括号里的内容和右括号之后的位置（容忍不配平）。"""
    depth, index = 0, start
    while index < len(text):
        char = text[index]
        if char == "\\":
            index += 2
            continue
        if char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                return text[start + 1:index], index + 1
        index += 1
    return text[start + 1:], len(text)


def _expand_tex_inputs(text: str, paper: Path, depth: int = 0) -> str:
    """展开 \\input / \\include（路径相对 paper/，与 LaTeX 一致）。"""
    def replace(match: re.Match) -> str:
        name = match.group(1).strip()
        path = paper / name
        if not path.suffix:
            path = path.with_suffix(".tex")
        if depth >= 4 or not path.is_file():
            return ""
        return _expand_tex_inputs(strip_tex_comments(read_text(path)), paper, depth + 1)
    return re.sub(r"\\(?:input|include)\s*\{([^{}]+)\}", replace, text)


def _math_chars(math: str) -> str:
    """公式按符号计：每个命令（\\beta、\\sum）算一个字符，花括号与上下标记号不计。"""
    math = re.sub(r"\\(?:begin|end)\s*\{[^{}]*\}(?:\s*\{[^{}]*\})?", "", math)
    math = re.sub(r"\\(?:text|mathrm|mathbf|mathit|operatorname)\s*\{([^{}]*)\}", r"\1", math)
    math = re.sub(r"\\(?:left|right|big|Big|bigg|Bigg)[lr]?\b", "", math)
    math = re.sub(r"\\(?:label|tag|nonumber|notag)\b(?:\{[^{}]*\})?", "", math)
    math = re.sub(r"\\[,;:! ]", "", math)
    math = re.sub(r"\\[A-Za-z]+", "x", math)
    return re.sub(r"[{}^_&\\\s]", "", math)


APPENDIX_START_RE = re.compile(r"\\mhbackmattertitle\s*\{\s*附\s*录\s*\}|\\appendix\b|\\section\*?\s*\{\s*附\s*录")


def _tex_body_source(paper: Path) -> str | None:
    """正文源码（第一章到参考文献/附录之前，已展开 \\input）；没有 main.tex 返回 None。"""
    main = strip_tex_comments(read_text(paper / "main.tex"))
    if not main:
        return None
    start, end = main.find(r"\label{mh:body-start}"), main.find(r"\label{mh:body-end}")
    if start >= 0 and end > start:
        body = main[start:end]
    else:
        begin = max(main.find(r"\pagenumbering{arabic}"), main.find(r"\begin{document}"))
        stops = [i for i in (main.find(r"\bibliography{", begin), main.find(r"\begin{thebibliography}", begin),
                             main.find(r"\mhbackmattertitle{附录}", begin), main.find(r"\appendix", begin)) if i > 0]
        body = main[max(begin, 0):min(stops) if stops else len(main)]
    return _expand_tex_inputs(body, paper)


def _tex_appendix_source(paper: Path) -> str:
    """附录源码（附录标题到致谢/文末，已展开 \\input）。"""
    main = strip_tex_comments(read_text(paper / "main.tex"))
    found = APPENDIX_START_RE.search(main)
    if not found:
        return ""
    tail = main[found.start():]
    stops = [i for i in (tail.find(r"\ifmhfull"), tail.find(r"\end{document}")) if i > 0]
    return _expand_tex_inputs(tail[:min(stops)] if stops else tail, paper)


def _tex_body_text(paper: Path) -> str | None:
    body = _tex_body_source(paper)
    return None if body is None else _tex_to_text(body)


def _tex_to_text(body: str) -> str:
    """源码 → 按 Word 口径计字的文字（图片不计只留图题、公式按符号计、引用按版面样子计）。"""
    # 图：图片不计字，只保留图题
    def figure(match: re.Match) -> str:
        block, captions, index = match.group(0), [], 0
        while True:
            index = block.find(r"\caption", index)
            if index < 0:
                break
            brace = block.find("{", index)
            if brace < 0:
                break
            content, index = _braced(block, brace)
            captions.append(content)
        return " " + " ".join(captions) + " "
    body = re.sub(r"\\begin\{(figure\*?|subfigure)\}.*?\\end\{\1\}", figure, body, flags=re.S)
    # 公式
    pieces: list[str] = []
    def math(match: re.Match) -> str:
        pieces.append(_math_chars(match.group(1)))
        return f"\x00{len(pieces) - 1}\x00"
    body = re.sub(r"\\begin\{(equation|align|gather|multline|eqnarray)\*?\}(.*?)\\end\{\1\*?\}",
                  lambda m: math(re.match(r"(.*)", m.group(2), re.S)), body, flags=re.S)
    body = re.sub(r"\\\[(.*?)\\\]", math, body, flags=re.S)
    body = re.sub(r"\\\((.*?)\\\)", math, body, flags=re.S)
    body = re.sub(r"(?<!\\)\$(.+?)(?<!\\)\$", math, body, flags=re.S)
    # 引用按版面上的样子计：上标 [1]、公式 (1)、图表编号 1
    body = re.sub(r"\\(?:cite|upcite|citep|citet)\s*(?:\[[^\]]*\])?\s*\{[^{}]*\}", "[1]", body)
    body = re.sub(r"\\eqref\s*\{[^{}]*\}", "(1)", body)
    body = re.sub(r"\\(?:ref|pageref|autoref)\s*\{[^{}]*\}", "1", body)
    for name in DROP_ARG_COMMANDS:
        body = re.sub(rf"\\{name}\*?\s*(?:\[[^\]]*\])?\s*(?:\{{[^{{}}]*\}}\s*){{0,2}}", " ", body)
    body = re.sub(r"\\(?:begin|end)\s*\{[^{}]*\}(?:\s*\[[^\]]*\])?(?:\s*\{[^{}]*\})*", " ", body)
    body = re.sub(r"\\multicolumn\s*\{[^{}]*\}\s*\{[^{}]*\}", " ", body)
    body = re.sub(r"\\multirow\s*\{[^{}]*\}\s*\{[^{}]*\}", " ", body)
    body = body.replace("\\\\", " ").replace("&", " ").replace("~", " ")
    body = re.sub(r"\\([%$#&_{}])", r"\1", body)
    body = re.sub(r"---?", "—", body)
    body = re.sub(r"\\[A-Za-z]+\*?", " ", body)               # 其余排版命令（\textbf、\section 等）只保留其文字参数
    body = re.sub(r"\\.", "", body)
    body = re.sub(r"\[[^\]]*\]", lambda m: m.group(0) if re.fullmatch(r"\[\d+\]", m.group(0)) else " ", body)
    body = body.replace("{", "").replace("}", "")
    return re.sub(r"\x00(\d+)\x00", lambda m: pieces[int(m.group(1))], body)


def _md_body_text(paper: Path) -> str | None:
    source = read_text(paper / "main.md")
    if not source:
        return None
    source = re.sub(r"<!--.*?-->", "", source, flags=re.S)
    lines = source.splitlines()
    start = next((i for i, line in enumerate(lines)
                  if re.match(r"^#{1,2}\s*(?:第[一二三四五六七八九十]+章|[一二三四五六七八九十]+、|1\s)", line.strip())), None)
    if start is None:
        return None
    end = next((i for i in range(start + 1, len(lines))
                if re.match(r"^#{1,2}\s*(?:参考文献|附\s*录|致\s*谢)", lines[i].strip())), len(lines))
    body = "\n".join(lines[start:end])
    body = re.sub(r"```.*?```", "", body, flags=re.S)
    body = re.sub(r"!\[([^\]]*)\]\([^)]*\)", r" \1 ", body)          # 图片不计，只留图题
    body = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", body)
    body = re.sub(r"(?m)^\s*\|?\s*:?-{3,}.*$", "", body)             # 表格分隔行
    pieces: list[str] = []
    def math(match: re.Match) -> str:
        pieces.append(_math_chars(match.group(1)))
        return f"\x00{len(pieces) - 1}\x00"
    body = re.sub(r"\$\$(.+?)\$\$", math, body, flags=re.S)
    body = re.sub(r"(?<!\\)\$(.+?)(?<!\\)\$", math, body, flags=re.S)
    body = re.sub(r"(?m)^#{1,6}\s*", "", body).replace("|", " ")
    body = re.sub(r"[*_]{1,3}", "", body)
    body = re.sub(r"\{#[^}]*\}", "", body)                           # pandoc 标签
    return re.sub(r"\x00(\d+)\x00", lambda m: pieces[int(m.group(1))], body)


def _word_len(text: str) -> int:
    """汉字、标点、字母、数字各算 1，英文词间的空格算 1；汉字旁的空白不算。"""
    text = re.sub(r"\s+", " ", text)
    text = re.sub(rf"\s*([{CJK_CHAR}])\s*", r"\1", text)
    return len(text.strip())


def body_char_count(root: Path) -> int | None:
    """正文字符数（计空格）：汉字、标点、字母、数字各算 1，英文词间的空格算 1；汉字旁的空白不算。"""
    paper = root / "paper"
    text = _tex_body_text(paper) if (paper / "main.tex").is_file() else _md_body_text(paper)
    if text is None:
        return None
    return _word_len(text)


# ---------------------------------------------------------------------------
# 内容密度：没有页数要求、正文只限字符数——额度要花在表格和公式上，不花在复述数字的叙述上
# ---------------------------------------------------------------------------
TEX_TABLE_RE = re.compile(r"\\begin\{(table\*?|longtable)\}.*?\\end\{\1\}", re.S)
TEX_FIGURE_RE = re.compile(r"\\begin\{(figure\*?)\}.*?\\end\{\1\}", re.S)
TEX_DISPLAY_RE = re.compile(r"\\begin\{(equation|align|gather|multline|eqnarray|flalign)(\*?)\}(.*?)\\end\{\1\2\}", re.S)
TEX_UNNUMBERED_RE = re.compile(r"\\\[.*?\\\]|\$\$.*?\$\$", re.S)
TEX_INLINE_RE = re.compile(r"(?<!\\)\$(.+?)(?<!\\)\$|\\\((.*?)\\\)", re.S)
DECIMAL_RE = re.compile(r"(?<![\d.])[-−+]?\d+\.\d+")


def _numbered_equations(source: str) -> int:
    total = 0
    for match in TEX_DISPLAY_RE.finditer(source):
        kind, star, inner = match.groups()
        if star:
            continue
        if kind == "equation":
            total += 0 if re.search(r"\\(?:nonumber|notag)\b", inner) else 1
            continue
        rows = [row for row in re.split(r"\\\\(?:\[[^\]]*\])?", inner) if row.strip()]
        total += sum(1 for row in rows if not re.search(r"\\(?:nonumber|notag)\b", row))
    return total


def content_density(root: Path) -> dict[str, Any] | None:
    """正文的表、编号公式、图、附录表与叙述文字字符数；没有论文源稿返回 None。"""
    paper = root / "paper"
    if (paper / "main.tex").is_file():
        body = _tex_body_source(paper)
        if body is None:
            return None
        appendix = _tex_appendix_source(paper)
        prose_source = TEX_UNNUMBERED_RE.sub(" ", TEX_DISPLAY_RE.sub(" ", TEX_FIGURE_RE.sub(" ", TEX_TABLE_RE.sub(" ", body))))
        paragraphs = [_tex_to_text(TEX_INLINE_RE.sub(lambda m: " " + (m.group(1) or m.group(2) or "") + " ", block))
                      for block in re.split(r"\n\s*\n", prose_source)]
        return {
            "chars": _word_len(_tex_to_text(body)),
            "prose": _word_len(_tex_to_text(TEX_INLINE_RE.sub(" ", prose_source))),
            "tables": len(TEX_TABLE_RE.findall(body)),
            "equations": _numbered_equations(body),
            "figures": len(TEX_FIGURE_RE.findall(body)),
            "appendix_tables": len(TEX_TABLE_RE.findall(appendix)),
            "paragraphs": paragraphs,
        }
    source = read_text(paper / "main.md")
    if not source:
        return None
    text = _md_body_text(paper)
    if text is None:
        return None
    appendix = re.split(r"(?m)^#{1,2}\s*附\s*录.*$", source, maxsplit=1)
    lines = source.splitlines()
    start = next((i for i, line in enumerate(lines)
                  if re.match(r"^#{1,2}\s*(?:第[一二三四五六七八九十]+章|[一二三四五六七八九十]+、|1\s)", line.strip())), 0)
    end = next((i for i in range(start + 1, len(lines))
                if re.match(r"^#{1,2}\s*(?:参考文献|附\s*录|致\s*谢)", lines[i].strip())), len(lines))
    body = "\n".join(lines[start:end])
    separator = re.compile(r"(?m)^\s*\|?\s*:?-{3,}:?\s*(?:\|\s*:?-{3,}:?\s*)+\|?\s*$")
    prose_md = re.sub(r"\$\$.+?\$\$", " ", body, flags=re.S)
    prose_md = "\n".join(line for line in prose_md.splitlines() if not line.strip().startswith("|"))
    prose_md = re.sub(r"!\[[^\]]*\]\([^)]*\)", " ", prose_md)
    return {
        "chars": _word_len(text),
        "prose": _word_len(re.sub(r"(?<!\\)\$(.+?)(?<!\\)\$", " ", re.sub(r"(?m)^#{1,6}\s*", "", prose_md))),
        "tables": len(separator.findall(body)),
        "equations": len(re.findall(r"\$\$.+?\$\$", body, flags=re.S)),
        "figures": len(re.findall(r"!\[[^\]]*\]\([^)]*\)", body)),
        "appendix_tables": len(separator.findall(appendix[1])) if len(appendix) > 1 else 0,
        "paragraphs": [block for block in re.split(r"\n\s*\n", prose_md) if block.strip()],
    }


DENSITY_MIN_CHARS = 3000          # 正文不到 3000 字符（草稿、测试样例）不谈内容密度
PROSE_SHARE_WARN = 0.65
DENSE_PARAGRAPH_DECIMALS = 8


def check_density(root: Path, questions: list[tuple[int, str]], report: Report) -> None:
    density = content_density(root)
    if density is None or not questions:
        return
    if density["chars"] < DENSITY_MIN_CHARS:
        report.notes.append(f"正文不足 {DENSITY_MIN_CHARS} 字符，内容密度未核对")
        return
    k = len(questions)
    user_tables = user_minimum(root, "min_tables")
    table_floor = user_tables or 2 + 2 * k
    if density["tables"] < table_floor:
        basis = "新建页面设定" if user_tables else f"2 + 2×{k} 个研究问题"
        report.fail(f"正文只有 {density['tables']} 张表，至少 {table_floor} 张（{basis}）：变量定义、描述统计，"
                    "每个研究问题至少 2 张（主结果 + 诊断检验/稳健性汇总/异质性或模型对比），数字只取自结果 JSON；"
                    "排进表的数字正文不再逐个复述")
    equation_floor = 3 + 3 * k
    if density["equations"] < equation_floor:
        report.fail(f"正文带编号的公式只有 {density['equations']} 个，至少 {equation_floor} 个（3 + 3×{k} 个研究问题）："
                    "每个研究问题写出主模型、关键变量或指数的构造、估计量或检验统计量（带编号的 equation/align）；"
                    "推导细节放附录")
    if density["appendix_tables"] < k:
        report.warn(f"附录只有 {density['appendix_tables']} 张表，建议至少 {k} 张（完整稳健性明细、分组或逐年明细、"
                    "模拟数据生成参数等；附录不计正文字数，可以比正文详尽）")
    share = density["prose"] / density["chars"] if density["chars"] else 0.0
    if share > PROSE_SHARE_WARN:
        report.warn(f"叙述文字约 {density['prose']} 字符，占正文 {share:.1%}（建议 ≤{PROSE_SHARE_WARN:.0%}、约 9000 以内）："
                    "字数花在复述上、表格和公式偏少——把复述的数字挪进表，正文只写结论与含义")
    dense = []
    for paragraph in density["paragraphs"]:
        decimals = len(DECIMAL_RE.findall(paragraph))
        if decimals >= DENSE_PARAGRAPH_DECIMALS:
            head = re.sub(r"\s+", "", paragraph)[:24]
            dense.append(f"“{head}…”（{decimals} 个）")
    if dense:
        report.warn(f"{len(dense)} 段在逐个复述数字（每段 ≥{DENSE_PARAGRAPH_DECIMALS} 个小数）：" + "；".join(dense[:3])
                    + "——这些数字已在表/图里，正文每段只点 2–3 个关键数并引用表图")
    report.notes.append(f"正文表 {density['tables']} 张、编号公式 {density['equations']} 个、图 {density['figures']} 张、"
                        f"附录表 {density['appendix_tables']} 张；叙述文字约 {density['prose']} 字符（{share:.1%}）")


def run_paper(root: Path, questions: list[tuple[int, str]], report: Report) -> None:
    text, parts = paper_text(root)
    if not parts:
        report.fail("没有找到论文源稿（paper/main.tex、paper/sections/*.tex 或 paper/main.md）")
        return
    limit, count = body_char_limit(root), body_char_count(root)
    if count is None:
        report.warn("没有定位到正文范围（第一章到参考文献之前），正文字符数未核对")
    elif count > limit:
        report.fail(f"正文字符数（计空格）约 {count}，超过上限 {limit}（大赛通知：超标可被取消参赛资格）：先把次要表格"
                    "（稳健性细表、参数对照、补充检验）和推导细节移到附录（附录不计入正文），再删重复的解读与过渡句；"
                    "图不计字，不要删图")
    else:
        if count > limit * 0.95:
            report.warn(f"正文字符数（计空格）约 {count}，已接近上限 {limit}（估算与 Word 统计可能差几个百分点），建议再精简")
        report.notes.append(f"正文字符数（计空格）约 {count} / 上限 {limit}")
    check_density(root, questions, report)
    datasets = None
    if (root / "DATA_SOURCES.json").is_file():
        probe = Report()
        datasets = load_data_sources(root, probe)
    if has_simulated(datasets) and "模拟" not in text:
        report.fail("使用了模拟数据（DATA_SOURCES.json 有 origin=simulated），但论文里没有写明“模拟”")
    for number, title in questions:
        if not mentions_question(text, number, title):
            label = f"研究问题{numeral(number)}"
            hint = f"或其短标题“{title}”" if title else ""
            report.fail(f"论文里既没出现“{label}”{hint}，规划的这个研究问题没有交代")
    if questions:
        conclusion = conclusion_text(parts)
        if conclusion is None:
            report.warn("没有找到标题含“结论”的章节，未核对结论是否覆盖每个研究问题")
        else:
            for number, title in questions:
                if not mentions_question(conclusion, number, title):
                    report.warn(f"结论部分没有提到研究问题{numeral(number)}{('（' + title + '）') if title else ''}")


# ---------------------------------------------------------------------------
# plan 阶段：图表规划按统计建模图表套餐（figure_exemplars.md“统计建模大赛”一节）核对
# ---------------------------------------------------------------------------
RECIPE_TAG_RE = re.compile(r"\(\s*(advanced|basic|empirical|competition|comp|academic)\s*#\s*(\d+)[^)]*\)"
                           r"|\(\s*custom\b[^)]*\)", re.IGNORECASE)
ADVANCED_CATEGORIES = {"advanced", "empirical", "competition", "academic", "custom"}
# 空间分布图：中国省份地图、重心迁移、时空热力图、LISA 集聚图、双变量地图（省市县数据只建议、不强制）
SPATIAL_RECIPES = {("competition", 7), ("competition", 13), ("competition", 18), ("empirical", 18),
                   ("advanced", 34)}
SPATIAL_UNIT_RE = re.compile(
    r"\d+\s*个\s*(?:省|省份|省级行政区|省区市|地级市|地级及以上城市|城市|县|区县|县域)"
    r"|(?:省级|省际|省域|分省|省份|地级市|城市|县域|区县)\s*(?:面板|数据|样本)"
)
# （方法名, 识别方法的正则, 可接受的配方, 说明行里可接受的关键词, 缺图时告诉模型补什么）
METHOD_PACKAGES = (
    ("综合评价", r"熵权|TOPSIS|层次分析|AHP|综合评价|耦合协调|模糊综合|灰色关联",
     {("competition", 5), ("academic", 10), ("advanced", 16), ("advanced", 17)}, r"雷达|维度对比|平行坐标",
     "多维度对比图：雷达图 (competition #5)、对象×维度热力图 (advanced #16) 或平行坐标图 (advanced #17)，任选其一"),
    ("双重差分", r"双重差分|\bDID\b|事件研究",
     {("empirical", 2), ("empirical", 3)}, r"平行趋势|事件研究",
     "平行趋势图 (empirical #2) 或事件研究图 (empirical #3)"),
    ("空间计量", r"空间杜宾|空间滞后|空间误差|空间计量|\bSDM\b|Moran|莫兰|空间自相关|空间溢出",
     {("empirical", 17), ("empirical", 18)}, r"Moran|莫兰|LISA|空间自相关",
     "Moran's I 散点图 (empirical #17) 或 LISA 集聚图 (empirical #18)"),
    ("预测", r"预测|ARIMA|LSTM|GM\s*\(\s*1\s*,\s*1\s*\)|灰色模型|指数平滑",
     {("empirical", 13), ("empirical", 16), ("competition", 4), ("competition", 17), ("advanced", 27)}, r"预测",
     "预测值与实际值对比图 (empirical #13 或 competition #4) 或预测扇形图 (advanced #27)"),
    ("分类", r"分类模型|分类器|二分类|多分类|混淆矩阵|\bROC\b|\bAUC\b",
     {("competition", 10), ("competition", 11)}, r"混淆矩阵|ROC",
     "混淆矩阵 (competition #10) 或 ROC 曲线 (competition #11)"),
    ("机器学习", r"随机森林|XGBoost|LightGBM|GBDT|梯度提升|神经网络|机器学习|SHAP",
     {("advanced", 7), ("advanced", 26), ("competition", 9)}, r"SHAP|特征重要性|部分依赖|PDP",
     "SHAP 图 (advanced #7)、特征重要性图 (competition #9) 或 ICE+PDP (advanced #26)"),
    ("中介效应", r"中介效应|中介机制|中介变量|中介作用",
     {("advanced", 6), ("competition", 20), ("advanced", 13), ("advanced", 20)}, r"中介|间接效应|效应分解|路径系数",
     "中介效应专门的结果图（效应分解瀑布图 advanced #6、点估计+置信区间 advanced #13 等）"),
    ("调节效应", r"调节效应|调节作用|调节变量", {("empirical", 9)}, r"调节|边际效应",
     "调节效应的边际效应图 (empirical #9)"),
    ("门槛效应", r"门槛模型|门槛效应|门槛回归|门限", set(), r"门槛|门限",
     "门槛效应专门的结果图（门槛值 LR 统计量曲线等，可写 custom）"),
    ("异质性", r"异质性", {("empirical", 10), ("advanced", 21)}, r"异质性|分组|分区域|分样本",
     "异质性对比图（分组森林图 empirical #10、背靠背柱状图 advanced #21 等）"),
    ("分位数回归", r"分位数回归", {("empirical", 11)}, r"分位数",
     "分位数回归系数图 (empirical #11)"),
)


def strip_sections(text: str, titles: tuple[str, ...]) -> str:
    """去掉指定二级标题（## 标题）开头的整节。"""
    out, skip = [], False
    for line in text.splitlines():
        heading = re.match(r"^##\s+(.+?)\s*$", line.strip())
        if heading and not line.strip().startswith("###"):
            skip = any(title in heading.group(1) for title in titles)
        if not skip:
            out.append(line)
    return "\n".join(out)


def manifest_figures(text: str) -> tuple[list[str], list[str]] | None:
    """FIGURE_MANIFEST 里的（数据图, 流程/架构/TikZ 图）；没有区块返回 None。"""
    block = re.search(r"<!--\s*BEGIN FIGURE_MANIFEST\s*-->(.*?)<!--\s*END FIGURE_MANIFEST\s*-->", text, re.S)
    if not block:
        return None
    data, diagrams, current = [], [], None
    for line in block.group(1).splitlines():
        stripped = line.strip()
        if stripped.startswith("**"):
            lowered = stripped.lower()
            current = "data" if "数据图" in stripped else ("diagram" if re.search(r"html|drawio|tikz|流程|架构", lowered) else None)
            continue
        item = re.match(r"^[-*]\s+`?((?:fig|tikz)_[A-Za-z0-9_]+)`?", stripped)
        if item and current == "data":
            data.append(item.group(1))
        elif item and current == "diagram":
            diagrams.append(item.group(1))
    return data, diagrams


def recipe_tags(line: str) -> list[tuple[str, int]]:
    tags = []
    for match in RECIPE_TAG_RE.finditer(line):
        if match.group(1):
            category = match.group(1).lower()
            tags.append(("competition" if category == "comp" else category, int(match.group(2))))
        else:
            tags.append(("custom", 0))
    return tags


def run_plan(root: Path, questions: list[tuple[int, str]], report: Report) -> None:
    text = read_text(root / "TOPIC_PLAN.md")
    figures = manifest_figures(text)
    if figures is None:
        report.fail("TOPIC_PLAN.md 缺 FIGURE_MANIFEST 区块（<!-- BEGIN/END FIGURE_MANIFEST -->），下游无法对账")
        return
    data_figs, diagrams = figures
    confirmed = has_confirmed_intake(root)
    if not data_figs and not confirmed:
        report.warn("没有规划数据图（用户关闭数据图表时属正常）；套餐必选图与进阶图检查未执行")
        return
    outside = re.sub(r"<!--\s*BEGIN FIGURE_MANIFEST\s*-->.*?<!--\s*END FIGURE_MANIFEST\s*-->", "", text, flags=re.S)
    plan_lines: dict[str, str] = {}
    for name in data_figs:
        found = re.search(rf"(?m)^\s*[-*]\s*`?{re.escape(name)}`?(?![A-Za-z0-9_]).*$", outside)
        if not found:
            report.fail(f"数据图 {name} 在“图表预规划”里没有说明行（图型、配方编号、核心信息、章节）")
            continue
        plan_lines[name] = found.group(0)
        if not recipe_tags(found.group(0)):
            report.fail(f"数据图 {name} 没写配方编号：说明行要带 (advanced #N)/(empirical #N)/(competition #N)/"
                        "(basic #N)/(academic #N)，配方库没有的写 (custom)")
    lines = list(plan_lines.values())
    # 方法与空间单元只从规划正文识别：去掉候选题目（其他候选的方法不算）和图表规划本身
    body = strip_sections(outside, ("候选题目", "图表预规划", "图表清单"))
    if SPATIAL_UNIT_RE.search(body) and not any(
            SPATIAL_RECIPES & set(recipe_tags(line)) or "地图" in line for line in lines):
        # 地图只作建议。
        report.warn("数据是省/市/县等地理单元，建议规划一张空间分布图（中国省份地图 competition #7，可做多年份"
                    "小多图；或时空热力图 competition #18、LISA 集聚图 empirical #18）；不强制，按研究需要取舍")
    for method, detect, recipes, keywords, need in METHOD_PACKAGES:
        if not re.search(detect, body, re.IGNORECASE):
            continue
        if not any(recipes & set(recipe_tags(line)) or re.search(keywords, line, re.IGNORECASE) for line in lines):
            report.fail(f"研究问题用到{method}，但图表规划缺该方法套餐的必选图：{need}")
    tagged = [recipe_tags(line) for line in lines]
    advanced = sum(1 for tags in tagged if any(category in ADVANCED_CATEGORIES for category, _n in tags))
    need = min(len(data_figs), max(2, -(-len(data_figs) * 2 // 5)))
    if advanced < need and confirmed:
        report.warn(f"进阶图型占 {advanced}/{len(data_figs)}。40% 仅供参考，按已确认的图型和证据需求作图。")
    elif advanced < need:
        report.fail(f"数据图 {len(data_figs)} 张里只有 {advanced} 张用进阶图型（advanced/empirical/competition/academic "
                    f"配方或 custom），至少要 {need} 张：把能升级的基础图换成套餐里对应的进阶图")
    counts: dict[tuple[str, int], int] = {}
    for tags in tagged:
        for tag in set(tags):
            if tag[0] != "custom":
                counts[tag] = counts.get(tag, 0) + 1
    for (category, number), count in sorted(counts.items()):
        if count >= 4 and confirmed:
            report.warn(f"配方 ({category} #{number}) 用了 {count} 次。重复使用有助于比较时可保留，无需为增加种类换图。")
        elif count >= 4:
            report.fail(f"配方 ({category} #{number}) 用了 {count} 次：同一种图型不超过 3 次，换别的图型")
    for number, title in questions:
        label = f"研究问题{numeral(number)}"
        if not any(label in line or re.search(rf"(?<![A-Za-z0-9])q{number}(?!\d)", name)
                   for name, line in plan_lines.items()):
            report.warn(f"{label}{('（' + title + '）') if title else ''}没有找到对应的结果图（说明行写“章节: …{label}…”）")
    if re.search(METHOD_PACKAGES[0][1], body, re.IGNORECASE) and not any(
            "指标体系" in line and re.search(r"(?:fig|tikz)_[A-Za-z0-9_]+", line) for line in outside.splitlines()):
        report.warn("综合评价套餐推荐：规划一张指标体系结构图（目标层→准则层→指标层的树图，由流程图步骤绘制）")
    table_note = check_plan_quantities(root, questions, data_figs, outside, report, confirmed=confirmed)
    if not report.fails:
        report.notes.append(f"数据图 {len(data_figs)} 张，其中进阶图型 {advanced} 张；流程/架构图 {len(diagrams)} 张"
                            + (f"；{table_note}" if table_note else ""))


def planned_tables(text: str) -> tuple[list[str], list[str]] | None:
    """“表格清单”一节里的（正文表, 附录表）说明行；没有这一节返回 None。章节写“附录”的算附录表。"""
    lines = text.splitlines()
    start = next((i for i, line in enumerate(lines) if re.match(r"^#{2,4}\s*[^#]*表格清单", line.strip())), None)
    if start is None:
        return None
    body, appendix = [], []
    for line in lines[start + 1:]:
        stripped = line.strip()
        if re.match(r"^#{1,4}\s", stripped):
            break
        if not re.match(r"^[-*]\s*表\s*[：:\d]", stripped):
            continue
        chapter = re.search(r"章节\s*[:：]\s*(.+)$", stripped)
        (appendix if "附录" in (chapter.group(1) if chapter else stripped) else body).append(stripped)
    return body, appendix


def check_plan_quantities(root: Path, questions: list[tuple[int, str]], data_figs: list[str], outside: str,
                          report: Report, *, confirmed: bool) -> str:
    """检查表格规划。已确认问卷的项目按用户计划确定图数。"""
    k = len(questions)
    if not k:
        return ""
    user_figures = None if confirmed else user_minimum(root, "min_figures")
    figure_floor = user_figures or 3 + 3 * k
    if len(data_figs) < figure_floor and confirmed:
        report.warn(f"已规划 {len(data_figs)} 张数据图。常规参考数 {figure_floor} 张，按已确认的计划执行，无需为凑数自动补图。")
    elif len(data_figs) < figure_floor:
        basis = "新建页面设定" if user_figures else f"3 + 3×{k} 个研究问题"
        report.fail(f"数据图只规划了 {len(data_figs)} 张，至少 {figure_floor} 张（{basis}）：数据描述至少 3 张，"
                    "每个研究问题至少 3 张（主结果 + 诊断或稳健性 + 异质性/机制/扩展，按方法选图型）；图不计正文字数")
    tables = planned_tables(outside)
    if tables is None:
        report.fail("“图表预规划”缺“表格清单”一节：逐行写“- 表：<表名> — 数据: <结果文件> — 章节: <章名或附录>”")
        return ""
    body_tables, appendix_tables = tables
    user_tables = user_minimum(root, "min_tables")
    table_floor = user_tables or 2 + 2 * k
    if len(body_tables) < table_floor:
        basis = "新建页面设定" if user_tables else f"2 + 2×{k} 个研究问题"
        report.fail(f"表格清单里放正文的表只有 {len(body_tables)} 张，至少 {table_floor} 张（{basis}）：变量定义表、"
                    "描述性统计表，每个研究问题至少 2 张（主结果 + 诊断检验/稳健性/异质性或模型对比）——数字进表，"
                    "正文只写结论")
    if len(appendix_tables) < k:
        report.warn(f"附录表只规划了 {len(appendix_tables)} 张，建议至少 {k} 张（完整稳健性明细、分组或逐年明细、"
                    "模拟数据生成参数等，章节写“附录”；附录不计正文字数）")
    return f"正文表 {len(body_tables)} 张、附录表 {len(appendix_tables)} 张"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="统计建模“自圆其说”轻检查：结果文件↔研究问题、数据登记↔实际文件、模拟数据如实标注、论文覆盖每个研究问题。",
        epilog="退出码：0 通过（可带提示）；1 有自相矛盾；2 不适用（非统计建模工作区）；3 检查没跑成。",
    )
    parser.add_argument("--stage", choices=("analysis", "paper", "plan"), required=True,
                        help="analysis = 统计分析之后；paper = 论文写完之后；plan = 选题与数据规划之后（核对图表规划）")
    parser.add_argument("--root", default=".", help="工作区根目录（默认当前目录）")
    args = parser.parse_args(argv)
    root = Path(args.root).resolve()
    if not is_stats_workspace(root):
        print("SKIP: 不适用（不是统计建模工作区：CLAUDE.md 没有 MH_STATS_MODE=1，也没有 TOPIC_PLAN.md）")
        print(f"STATS_COHERENCE stage={args.stage} fail=0 warn=0")
        return EXIT_NOT_APPLICABLE
    report = Report()
    questions: list[tuple[int, str]] = []
    if not (root / "TOPIC_PLAN.md").is_file():
        report.fail("缺少 TOPIC_PLAN.md（选题与数据规划），无法核对研究问题")
    else:
        questions = research_questions(root)
        if not questions:
            report.warn("TOPIC_PLAN.md 没有按“### 研究问题一：短标题”列出研究问题，逐问核对未执行")
        else:
            expected = list(range(1, len(questions) + 1))
            if [number for number, _title in questions] != expected:
                report.warn("TOPIC_PLAN.md 的研究问题编号不连续：" + "、".join(
                    f"研究问题{numeral(number)}" for number, _title in questions))
    if args.stage == "analysis":
        run_analysis(root, questions, report)
    elif args.stage == "plan":
        run_plan(root, questions, report)
    else:
        run_paper(root, questions, report)
    for message in report.warns:
        print(f"WARN: {message}")
    for message in report.fails:
        print(f"FAIL: {message}")
    if not report.fails:
        scope = {"analysis": "结果文件、数据登记与研究问题前后一致",
                 "paper": "论文与研究问题、数据说明前后一致",
                 "plan": "图表规划检查通过"}[args.stage]
        detail = "；".join(report.notes)
        print(f"OK: 统计建模{scope}（{detail + '；' if detail else ''}提示 {len(report.warns)} 条，不阻断）")
    print(f"STATS_COHERENCE stage={args.stage} fail={len(report.fails)} warn={len(report.warns)}")
    return EXIT_FAIL if report.fails else EXIT_OK


def run(argv: list[str] | None = None) -> int:
    """命令行入口：检查器自身出错时如实说没跑成（退出 3），不能当成通过或失败。"""
    try:
        return main(argv)
    except Exception as exc:
        print(f"[CHECK_UNAVAILABLE] 统计建模一致性检查没有跑成：{type(exc).__name__}: {exc}")
        return EXIT_UNAVAILABLE


if __name__ == "__main__":
    raise SystemExit(run())

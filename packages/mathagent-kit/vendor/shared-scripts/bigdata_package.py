# -*- coding: utf-8 -*-
"""大数据竞赛提交包：按官方命名整理论文、支撑材料和计算结果，写清四项东西分别怎么交。

用法（在工作区根目录运行，论文 PDF 编译完成之后）：
  python _utils/bigdata_package.py [--problem-id A] [--team-id MCB2600001]

不传参数时从 CLAUDE.md 的「参数」段读题号（problem_id）和参赛编号（team_id）。
产出目录 提交包/（工作区根目录，每次整体重建；submission/ 是编程步骤的产物，这里只读）：
  <题号><参赛编号>.pdf        ← paper/main.pdf（选了 Word 输出：导出 Word 时本机 Word 另存的 PDF，不比 main.docx 旧
                                才用；没有或过期就放 .docx，提醒自己另存为 PDF）
  <题号><参赛编号>附件.zip    ← code/（源程序、README、requirements）+ submission/ 下的结果文件
  计算结果/                   ← 题目要求单独上传的结果文件（按 SUBMISSION_SPEC.json，文件名保持题目要求）
  提交说明.md                 ← 上传位置、承诺书、核对结论（含论文格式）、待办
  PACKAGE_REPORT.json
官方命名示例：MCB2600001 队选 A 题 → AMCB2600001.pdf / AMCB2600001承诺书.pdf（或 .jpg）/ AMCB2600001附件.rar。
支撑材料官方示例写的是 .rar，本脚本生成 .zip（内容相同），提交说明里写了平台只收 .rar 时怎么办。
承诺书要每个队员手写或电子签名后扫描/拍照成 PDF 或 JPG，本脚本不生成、不代签。
论文格式按官方《论文格式及提交规范》核对最终 PDF（不符合会被取消评奖资格）：第一页题目、摘要和关键词，
第二页目录页，目录之后的正文从 1 开始在页脚连续编页码，不能有页眉。

退出码：0=已生成 1=缺论文或代码，没法打包 2=不是大数据竞赛工作区
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import sys
import zipfile
from datetime import datetime
from pathlib import Path

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

MARKER = "<!-- MH_BIGDATA=1 -->"
PACKAGE_DIR = Path("提交包")
SKIP_DIRS = {"__pycache__", ".ipynb_checkpoints", ".venv", "venv", "env", "node_modules", ".git", "_tmp"}
SKIP_SUFFIXES = {".pyc", ".pyo"}
MAX_MEMBER_MB = 100      # 单个文件超过这个大小（多半是模型权重）不进压缩包，提交说明里列出
WARN_ZIP_MB = 50
BODY_PAGE_REFERENCE = 30  # 官方：正文控制在 30 页以内，附录页数不限（只提醒）
STALE_PDF_SLACK_S = 60    # Word 稿：main.docx 比 main.pdf 新这么多秒以上，算 PDF 过期（导出时先存 Word 再另存 PDF）
FOOTER_PAGE_RE = re.compile(r"第\s*(\d+)\s*页")
TOC_LINE_RE = re.compile(r"(?m)(?:\.{4,}|…{2,}|·{4,})[ \t]*\d+[ \t]*$")   # 目录条目：引导点 + 页码
FOOTER_TOP = 0.92        # 页脚区：页面下方 8% 以内（正文最后一行在 2.5cm 页边距之上，不会落进来）
HEADER_BOTTOM = 0.075    # 页眉区：页面上方 7.5% 以内（正文从 2.5cm 页边距开始）


def _params(root: Path) -> dict:
    try:
        text = (root / "CLAUDE.md").read_text(encoding="utf-8", errors="replace")
    except OSError:
        return {}
    out = {"_marker": MARKER in text}
    for key in ("problem_id", "team_id", "contest_stage", "output_format"):
        match = re.search(rf"(?m)^- {key}: *(.+?)\s*$", text)
        if match:
            out[key] = match.group(1).strip()
    return out


def _clean(value: str, pattern: str) -> str:
    return re.sub(pattern, "", value or "").strip()


def _members(root: Path):
    """压缩包成员：(磁盘路径, 包内路径)。只收代码和结果文件，不收原始数据与内部工具。"""
    code = root / "code"
    skipped = []
    out = []
    if code.is_dir():
        for path in sorted(code.rglob("*")):
            rel = path.relative_to(code)
            if not path.is_file() or any(part in SKIP_DIRS for part in rel.parts) or path.suffix in SKIP_SUFFIXES:
                continue
            if path.stat().st_size > MAX_MEMBER_MB * 1024 * 1024:
                skipped.append(f"code/{rel.as_posix()}（{path.stat().st_size / 1024 / 1024:.0f}MB）")
                continue
            out.append((path, Path("code") / rel))
    results = root / "submission"
    if results.is_dir():
        for path in sorted(results.rglob("*")):
            rel = path.relative_to(results)
            if not path.is_file():
                continue
            if path.stat().st_size > MAX_MEMBER_MB * 1024 * 1024:
                skipped.append(f"submission/{rel.as_posix()}（{path.stat().st_size / 1024 / 1024:.0f}MB）")
                continue
            out.append((path, Path("结果文件") / rel))
    return out, skipped


def _checks(root: Path) -> dict:
    """最新的结果文件与代码核对结论（只读，不写报告）。"""
    here = Path(__file__).resolve().parent
    if str(here) not in sys.path:
        sys.path.insert(0, str(here))
    summary = {}
    try:
        import submission_check
        spec = submission_check.load_spec(root)
        spec_errors, _ = submission_check.validate_spec(root, spec)
        errors, warnings, _ = submission_check.check_results(root, spec) if not spec_errors else (spec_errors, [], [])
        summary["results"] = {"ok": not errors, "errors": errors[:8], "warnings": warnings[:5],
                              "paper_tables": [t.get("title") for t in spec.get("paper_tables") or []
                                               if isinstance(t, dict)]}
    except FileNotFoundError:
        summary["results"] = {"ok": None, "errors": ["没有 SUBMISSION_SPEC.json，结果文件未核对"]}
    except Exception as exc:
        summary["results"] = {"ok": None, "errors": [f"结果文件核对没跑成（{type(exc).__name__}）"]}
    try:
        import code_package_check
        errors, warnings, _ = code_package_check.check(root)
        summary["code"] = {"ok": not errors, "errors": errors[:8], "warnings": warnings[:5]}
    except Exception as exc:
        summary["code"] = {"ok": None, "errors": [f"代码核对没跑成（{type(exc).__name__}）"]}
    try:
        import code_package_check
        if (root / "paper").is_dir():
            gaps, _ = code_package_check.appendix_gaps(root)
            summary["appendix"] = {"ok": not gaps, "errors": ["缺：" + "；".join(gaps[:8])] if gaps else [],
                                   "warnings": code_package_check.appendix_statement_warnings(root)}
    except Exception as exc:
        summary["appendix"] = {"ok": None, "errors": [f"附录核对没跑成（{type(exc).__name__}）"]}
    return summary


def _result_files(root: Path) -> list[tuple[Path, str]]:
    """题目要求单独上传的计算结果文件：(磁盘路径, 题面原文)。没写 SUBMISSION_SPEC.json 时退回 submission/ 下的文件。"""
    found: list[tuple[Path, str]] = []
    try:
        spec = json.loads((root / "SUBMISSION_SPEC.json").read_text(encoding="utf-8-sig"))
        entries = spec.get("result_files") or []
    except (OSError, ValueError, AttributeError):
        entries = []
    base = root.resolve()
    for entry in entries:
        if not isinstance(entry, dict):
            continue
        path = (root / str(entry.get("path") or "")).resolve()
        if path.is_file() and path.is_relative_to(base):
            found.append((path, str(entry.get("raw_quote") or "").strip()))
    if not found and not entries and (root / "submission").is_dir():
        found = [(path, "") for path in sorted((root / "submission").iterdir()) if path.is_file()][:20]
    return found


def _page_number(page) -> int | None:
    """页脚中部的页码（“第 N 页”或单独的数字）；没有返回 None。"""
    height = page.rect.height
    texts = [block[4] for block in page.get_text("blocks") if block[6] == 0 and block[1] >= height * FOOTER_TOP]
    for text in texts:
        match = FOOTER_PAGE_RE.search(text)
        if match:
            return int(match.group(1))
    for text in texts:
        match = re.fullmatch(r"\s*(\d{1,3})\s*", text)
        if match:
            return int(match.group(1))
    return None


def _has_header(page) -> bool:
    height = page.rect.height
    return any(block[6] == 0 and block[4].strip() and block[3] <= height * HEADER_BOTTOM
               for block in page.get_text("blocks"))


def _compile_log_errors(pdf: Path) -> list[str]:
    """PDF 旁边那份编译日志里的报错（! 开头的行）。日志明显比 PDF 旧时不算（不是这次编译的日志）。"""
    log = pdf.with_suffix(".log")
    try:
        if log.stat().st_mtime + 120 < pdf.stat().st_mtime:
            return []
        text = log.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return []
    return [line[2:].strip() for line in text.splitlines() if line.startswith("! ")][:3]


def _pdf_format(pdf: Path) -> dict:
    """按官方《论文格式及提交规范》核对最终 PDF：首页、目录页、页码、页眉；正文页数只提醒。"""
    try:
        import fitz
    except Exception:
        return {"ok": None, "errors": ["没有 PDF 读取库，论文格式未核对，请自己翻一遍 PDF"]}
    errors: list[str] = []
    warnings: list[str] = []
    try:
        doc = fitz.open(pdf)
    except Exception as exc:
        return {"ok": None, "errors": [f"论文 PDF 打不开（{type(exc).__name__}），格式未核对"]}
    with doc:
        pages = doc.page_count
        compact = [re.sub(r"\s+", "", doc[i].get_text()) for i in range(pages)]
        numbers = [_page_number(doc[i]) for i in range(pages)]
        outline = [(title.strip(), page) for level, title, page in doc.get_toc() if level == 1 and page >= 1]
        log_errors = _compile_log_errors(pdf)
        if log_errors:
            # 例：重跑图表步骤时有人就地编译、缺图中断，正式 PDF 被盖成只有几页的半成品
            errors.append(f"最后一次编译的日志里有报错，PDF 可能不完整（现在 {pages} 页）：" + "；".join(log_errors)
                          + "。在编辑器里重新编译，或重跑编译步骤")
        if pages < 3:
            errors.append(f"论文只有 {pages} 页：官方要求第一页写题目、摘要和关键词，第二页为目录页，之后才是正文")
            return {"ok": False, "errors": errors, "warnings": warnings, "pages": pages}
        if not ("摘要" in compact[0] and "关键词" in compact[0]):
            errors.append("第一页没有同时出现“摘要”和“关键词”：官方要求论文题目、摘要和关键词写在第一页"
                          "（摘要超出一页也会这样，要压回一页）")
        # 正文从哪页开始：优先看 PDF 书签里摘要之后的第一章，没有书签就按第二页是不是目录推断
        body_start = next((page for title, page in outline
                           if not re.search(r"摘\s*要|目\s*录|abstract|contents", title, re.IGNORECASE)), None)
        if body_start is None:
            body_start = 3 if "目录" in compact[1] else 2
            if body_start == 3:
                # 没有书签（Word 另存的 PDF）：目录占了两页时，第 3 页是目录续页（满是引导点和页码），正文从后面
                # 第一张印着“第 1 页”的页开始；第 3 页不像目录就照旧按第 3 页算（正文漏印页码要报出来）
                first_numbered = next((index for index in range(2, pages) if numbers[index] == 1), None)
                if first_numbered is not None and all(TOC_LINE_RE.search(doc[index].get_text())
                                                      for index in range(2, first_numbered)):
                    body_start = first_numbered + 1
        if not compact[1].startswith("目录"):
            errors.append("第二页不是目录页：官方要求第二页为目录页，目录页之后开始正文"
                          + ("（现在正文从第 2 页就开始了）" if body_start == 2 else ""))
        elif body_start > 3:
            warnings.append(f"目录占了 {body_start - 2} 页（PDF 第 2–{body_start - 1} 页）：官方写的是第二页为目录页，"
                            "可以减少目录层级压成一页")
        for index in range(min(body_start - 1, pages)):
            if numbers[index] is not None:
                errors.append(f"PDF 第 {index + 1} 页（{'摘要页' if index == 0 else '目录页'}）印了页码 {numbers[index]}："
                              "官方要求从正文开始编页码")
        body = numbers[body_start - 1:]
        if body:
            if body[0] != 1:
                errors.append(f"正文第一页（PDF 第 {body_start} 页）的页码是"
                              + (f" {body[0]}" if body[0] is not None else "空的")
                              + "：官方要求从正文开始编页码，页脚中部用阿拉伯数字从 1 连续编号")
            else:
                missing = [body_start + i for i, number in enumerate(body) if number is None]
                broken = [body_start + i for i, number in enumerate(body) if number is not None and number != i + 1]
                if missing:
                    errors.append("这些页页脚没有页码（PDF 页序）：第 " + "、".join(map(str, missing[:8])) + " 页")
                if broken:
                    errors.append("页码不连续（PDF 页序）：第 " + "、".join(map(str, broken[:8])) + " 页")
        headers = [index + 1 for index in range(pages) if _has_header(doc[index])]
        if headers:
            errors.append("这些页的页眉位置有文字（官方规定论文不能有页眉）：PDF 第 "
                          + "、".join(map(str, headers[:8])) + " 页")
        appendix = next((page for title, page in outline if re.match(r"附\s*录", title)), None)
        if appendix is None and not outline:
            # Word 导出的 PDF 没有书签：正文之后第一处以“附录”开头的行所在页算附录起点（附录页数不限，不算进正文）
            appendix = next((index + 1 for index in range(body_start - 1, pages)
                             if re.search(r"(?m)^[ \t]*附[ \t]*录(?![^\n]*(?:\.{4,}|…{2,}|·{4,}))",
                                          doc[index].get_text())), None)
        body_pages = (appendix if appendix else pages + 1) - body_start
        if body_pages > BODY_PAGE_REFERENCE:
            warnings.append(f"正文（目录之后到{'附录之前' if appendix else '结尾'}）约 {body_pages} 页：官方要求正文控制在"
                            f" {BODY_PAGE_REFERENCE} 页以内，附录页数不限")
    return {"ok": not errors, "errors": errors, "warnings": warnings, "pages": pages,
            "body_start_page": body_start, "body_pages": body_pages}


def _paper_pdf(root: Path) -> Path | None:
    """最近一次编译出的论文 PDF：paper/ 下 main.pdf 与 main_<时间戳>.pdf 里最新的那个。

    编辑器在 main.pdf 被阅读器占用时会编译到 main_<时间戳>.pdf；只认 main.pdf 会把旧论文打进提交包。
    """
    found = [path for path in (root / "paper").glob("main*.pdf")
             if re.fullmatch(r"main(_\d{6,})?", path.stem) and path.is_file() and path.stat().st_size > 0]
    return max(found, key=lambda path: path.stat().st_mtime) if found else None


def _size_text(size: int) -> str:
    return f"{size / 1024 / 1024:.1f} MB" if size >= 1024 * 1024 else f"{max(1, round(size / 1024))} KB"


def _promise_templates(root: Path) -> list[str]:
    found = []
    data = root / "user_data"
    if data.is_dir():
        for path in data.rglob("*"):
            if path.is_file() and "承诺书" in path.name and not path.name.endswith(("_extracted.md", "_extracted.txt")):
                found.append(path.relative_to(root).as_posix())
    return sorted(found)[:5]


def build(root: Path, problem_id: str = "", team_id: str = "") -> tuple[int, dict]:
    params = _params(root)
    if not params.get("_marker"):
        return 2, {"error": "不是大数据竞赛工作区（CLAUDE.md 没有 MH_BIGDATA 标记）"}
    problem = _clean(problem_id or params.get("problem_id", ""), r"[^A-Za-z0-9]")[:4].upper()
    team = _clean(team_id or params.get("team_id", ""), r"[^A-Za-z0-9_-]")[:32]
    todo = []
    if not problem:
        todo.append("题号未填写：文件名里的「题号」要改成实际选的题（如 A）")
    if not team:
        todo.append("参赛编号未填写：文件名里的「参赛编号」要改成报名系统里的编号（如 MCB2600001），"
                    "论文首页的参赛编号也要补上")
    base = f"{problem or '题号'}{team or '参赛编号'}"

    paper_pdf = _paper_pdf(root)
    paper_docx = next((p for p in (root / "paper" / "main.docx", root / "paper.docx") if p.is_file()), None)
    if paper_pdf is None and paper_docx is None:
        return 1, {"error": "还没有论文：先完成编译（paper/main.pdf）再打包"}
    stale_pdf = None
    if (params.get("output_format") == "docx" and paper_pdf is not None and paper_docx is not None
            and paper_docx.stat().st_mtime > paper_pdf.stat().st_mtime + STALE_PDF_SLACK_S):
        # Word 稿：PDF 是导出 Word 时用本机 Word 另存的；Word 后来又改过（编辑器里改稿、重新导出），旧 PDF 不能交
        stale_pdf, paper_pdf = paper_pdf, None
    members, skipped = _members(root)
    if not any(dest.parts[0] == "code" for _, dest in members):
        return 1, {"error": "code/ 里没有可提交的源程序"}

    out = root / PACKAGE_DIR
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    if paper_pdf is not None:
        paper_out = out / f"{base}.pdf"
        shutil.copy2(paper_pdf, paper_out)
    else:
        paper_out = out / f"{base}.docx"
        shutil.copy2(paper_docx, paper_out)
        todo.append(f"论文是 Word 文件：用 Word 打开 {paper_out.name} 另存为 PDF（{base}.pdf）后再上传"
                    + (f"（paper/{stale_pdf.name} 是 Word 改稿之前导出的，内容是旧的，没有放进来）"
                       if stale_pdf is not None else "")
                    + "；另存前在 Word 里右键目录选“更新域”，PDF 的论文格式（第一页摘要、第二页目录、正文从 1 编页码）"
                      "请自己翻一遍")

    zip_out = out / f"{base}附件.zip"
    readme_lines = [
        f"# 支撑材料说明（{base}）",
        "",
        "- `code/`：全部源程序；运行环境、安装依赖和运行步骤见 `code/README.md`，入口是 `code/main.py`。",
        "- `结果文件/`：按赛题要求生成的结果文件（与论文中的结果一致）。",
        "- 赛题原始数据由组委会提供，未重复打包；运行前按 `code/README.md` 放到指定目录。",
    ]
    if skipped:
        readme_lines.append("- 以下大文件（多为模型权重）未放入压缩包，可按 README 重新训练生成："
                            + "、".join(skipped))
    with zipfile.ZipFile(zip_out, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
        for source, dest in members:
            archive.write(source, dest.as_posix())
        archive.writestr("支撑材料说明.md", "\n".join(readme_lines) + "\n")
    zip_mb = zip_out.stat().st_size / 1024 / 1024

    result_files = _result_files(root)
    if result_files:
        result_dir = out / "计算结果"
        result_dir.mkdir()
        for source, _quote in result_files:
            shutil.copy2(source, result_dir / source.name)
    else:
        todo.append("没找到题目要求的计算结果文件：按赛题要求生成后单独上传（编程步骤的 submission/）")

    checks = _checks(root)
    if paper_pdf is not None:
        checks["format"] = _pdf_format(paper_pdf)
    promise = _promise_templates(root)
    result_names = "、".join(f"`计算结果/{source.name}`" for source, _quote in result_files[:6])
    if len(result_files) > 6:
        result_names += f" 等 {len(result_files)} 个"
    lines = [
        f"# 提交说明（{datetime.now():%Y-%m-%d %H:%M} 生成）",
        "",
        "官方要求通过报名系统分别提交计算结果、论文、承诺书和支撑材料四项（章程：每队每天最多提交一次，以最后一次为准；"
        "组委会建议截止前 1 小时以上上传，以免网络拥堵导致提交失败）：",
        "",
        "| 上传位置 | 文件 | 状态 |",
        "|---|---|---|",
        f"| 论文 | `{base}.pdf` | {'已生成' if paper_pdf is not None else '需先从 Word 另存为 PDF'} |",
        f"| 承诺书 | `{base}承诺书.pdf`（或 `.jpg`） | ⚠ 需每个队员在官方模板上手写或电子签名，扫描或拍照成 PDF 或 JPG"
        "（软件不代签） |",
        f"| 支撑材料 | `{base}附件.zip` | 已生成，{_size_text(zip_out.stat().st_size)}；不含赛题原始数据。官方示例写的是"
        f" `.rar`，上传页若只收 .rar，用 WinRAR 把这个压缩包另存为 `{base}附件.rar` |",
        f"| 计算结果 | {result_names or '（没找到）'} | "
        + ("按赛题要求的位置和格式单独上传，文件名保持题目要求 |" if result_files else "⚠ 缺，见下方待办 |"),
        "",
    ]
    quotes = [quote for _source, quote in result_files if quote]
    if quotes:
        lines.append("赛题对计算结果的原文要求：" + "；".join(f"“{quote}”" for quote in quotes[:4]))
        lines.append("")
    if promise:
        lines.append("赛题材料里的承诺书模板：" + "、".join(f"`{p}`" for p in promise))
        lines.append("")
    results = checks.get("results", {})
    code = checks.get("code", {})
    lines.append("## 提交前核对")
    rows = [("结果文件", results), ("代码与操作说明", code)]
    if "format" in checks:
        rows.append(("论文格式（第一页摘要、第二页目录、正文从 1 编页码、无页眉；官方规定不符合取消评奖资格）",
                     checks["format"]))
    if "appendix" in checks:
        rows.append(("论文附录收录全部源程序（官方硬性要求）", checks["appendix"]))
    for title, item in rows:
        state = "通过" if item.get("ok") else ("未核对" if item.get("ok") is None else "⚠ 有问题")
        lines.append(f"- {title}：{state}")
        for err in item.get("errors") or []:
            lines.append(f"  - {err}")
        for warn in item.get("warnings") or []:
            lines.append(f"  - 提醒：{warn}")
    if results.get("paper_tables"):
        lines.append("- 题目要求放进正文的结果表：" + "、".join(map(str, results["paper_tables"]))
                     + "（请在论文里逐一确认）")
    if zip_mb > WARN_ZIP_MB:
        lines.append(f"- 提醒：支撑材料 {zip_mb:.0f} MB，上传可能较慢，注意预留时间")
    if todo:
        lines += ["", "## 还要你做的事"] + [f"- {item}" for item in todo]
    lines += ["", "以上文件都在本目录。之后在编辑器里重新编译论文、或重跑某一步，提交包会自动整体重建；"
              "上传前请再看一眼本说明的生成时间。", ""]
    (out / "提交说明.md").write_text("\n".join(lines), encoding="utf-8")
    report = {
        "base_name": base, "paper": paper_out.name, "attachment": zip_out.name,
        "attachment_mb": round(zip_mb, 2), "members": len(members), "skipped_large_files": skipped,
        "result_files": [source.name for source, _quote in result_files],
        "checks": checks, "todo": todo, "promise_templates": promise,
        "generated_at": datetime.now().isoformat(timespec="seconds"),
    }
    (out / "PACKAGE_REPORT.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return 0, report


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="大数据竞赛提交包")
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--problem-id", default="")
    parser.add_argument("--team-id", default="")
    args = parser.parse_args(argv)
    code, report = build(args.root.resolve(), args.problem_id, args.team_id)
    if code:
        print(("⚠ " if code == 2 else "❌ ") + report.get("error", ""))
        return code
    print(f"✅ 提交包已生成：提交包/（{report['paper']}、{report['attachment']} "
          f"{report['attachment_mb']} MB、提交说明.md）")
    for item in report["todo"]:
        print(f"⚠ {item}")
    labels = {"results": "结果文件", "code": "代码", "format": "论文格式（官方规定不符合取消评奖资格）",
              "appendix": "论文附录"}
    for name, label in labels.items():
        item = report["checks"].get(name, {})
        if item.get("ok") is False:
            print(f"⚠ {label}核对未通过：" + "；".join(item.get("errors") or [])[:300] + "。详见 提交说明.md")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

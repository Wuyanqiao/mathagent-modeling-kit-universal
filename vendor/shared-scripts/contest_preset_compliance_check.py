#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Check the active competition edition, or report the limitations of legacy presets.

Validates compiled competition deliverables (`paper/main.pdf` or `paper/main.docx`)
against the official rules recorded for the active preset in `.mh/writing_spec.json`
and `assets/contest_rules/presets_official.json`:
  - Total / body page limits (excluding MCM/ICM 'Report on Use of AI' appendix)
  - Character limits (e.g., National Statistical Modeling Contest <= 16,000 chars)
  - Electronic PDF size ceiling (e.g., <= 20 MB)
  - Strict blind-review anonymity (school/university/author/team-name leaks)
  - Mandatory AI usage disclosure where required (Huawei Cup, Huazhong Cup)
  - Accidental inclusion of signed Commitment / Control Sheet inside electronic PDF
    for contests forbidding it (CUMCM, APMCM, Huashubei, Huazhong, MathorCup)

Exit codes:
  0 = All hard official rules passed
  1 = One or more hard official rules violated
  2 = Skipped (no compiled PDF/DOCX or unknown preset without rules)
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path
from typing import Any

try:
    if __name__=="__main__":
        sys.stdout.reconfigure(encoding="utf-8", errors="replace", newline="\n")
except Exception:
    pass

_IDENTITY_LEAK_RE = re.compile(
    r"(?:(?:参赛|所在)?学校\s*[:：]\s*\S+|队员\s*[123一二三]?\s*[:：]\s*[\u4e00-\u9fff]{2,4}|"
    r"指导教师\s*[:：]\s*[\u4e00-\u9fff]{2,4}|学号\s*[:：]\s*\d{6,}|"
    r"(?:北京|清华|复旦|上海交通|浙江|南京|武汉|华中科技|哈尔滨工业|西安交通|中山|同济|南开|天津|山东|四川|吉林|厦门|中南|东南|大连理工|华南理工|电子科技|西北工业|北京航空航天|北京理工|中国人民)大学(?!\s*出\s*版\s*社))",
    re.I,
)
_COVER_SHEET_RE = re.compile(r"承诺书|编号专用页|赛区评阅编号|全国统一编号|control\s+sheet", re.I)
_AI_REPORT_HEADING_RE = re.compile(
    r"(?:report\s+on\s+use\s+of\s+ai|ai\s+use\s+report|人工智能(?:工具)?使用声明|ai\s*工具使用声明|ai\s*使用说明)",
    re.I,
)
_APPENDIX_HEADING_RE = re.compile(
    r"^[ \t]*(?:(?:[IVXLCDM]+|[0-9]+)[.、]\s*)?(?:附[ \t]*录(?:[ \t]*[A-ZＡ-Ｚ0-9一二三四五六七八九十]+)?|appendix|appendices)"
    r"(?=[ \t\r\n:：.、·\-—]|$)(?![ \t]*(?:给出|提供|参见|说明了|显示了|中[的有]|contains\b|shows\b))",
    re.I | re.M,
)


def _without_header(text):
    return re.sub(r"(?im)^[ \t]*(?:Team\s*#?\s*[\w-]+(?:\s+Page\s+\d+(?:\s+of\s+\d+)?)?|Page\s+\d+(?:\s+of\s+\d+)?)[ \t]*$", "", text).strip()


def _ai_start(pages):
    # Only a standalone heading at the start of a new page is exempt. A
    # sentence or a table-of-contents entry must not exempt the whole body.
    for idx, page in enumerate(pages[1:], 1):
        top = _without_header(page).splitlines()[:1]
        if top and re.fullmatch(r"(?:report\s+on\s+(?:the\s+)?use\s+of\s+(?:generative\s+)?AI(?:\s+tools)?|AI\s+use\s+report)\s*[:.]?", top[0], re.I):
            if not any(re.search(r"(?mi)^\s*(?:references|bibliography|contents|appendix\s+[A-Z]|[1-9]\d*\.\s+[A-Z].*)\s*$", tail)
                       for tail in pages[idx+1:] if not _AI_REPORT_HEADING_RE.search(tail[:140])):
                return idx
    return None


def _body_pages(paper: Path, pages: list[str], metrics: dict, warnings: list[str]) -> int:
    """Use checked page labels first. A heading below prose shares that page with the body."""
    appendix = None
    for index, text in enumerate(pages[1:], 1):
        if re.search(r"(?mi)^\s*(?:contents|table of contents|目\s*录)\s*$", text):
            continue
        for found in _APPENDIX_HEADING_RE.finditer(text):
            line = text[found.start():].splitlines()[0].strip()
            # Inline references or statements at a line break must not end the paper.
            if len(line) > 80 or re.search(r"[。；，]|\.{3,}", line):
                continue
            before = _without_header(text[:found.start()]).strip()
            appendix = index + int(bool(before and not before.isdigit()))
            break
        if appendix is not None:
            break
    if appendix is not None:
        metrics["appendix_page"] = index + 1
    aux = paper / "main.aux"
    if aux.is_file() and not aux.is_symlink() and (paper / "main.tex").is_file():
        try:
            labels = re.findall(
                r"(?m)^\\newlabel\{mh:body-(start|end)\}\{\{(?:[^{}\n]|\{[^{}\n]*\})*\}\{(\d+)\}",
                aux.read_text(encoding="utf-8", errors="replace"),
            )
            markers = dict(labels)
            start, end = int(markers.get("start", 0)), int(markers.get("end", 0))
            if len(labels) == 2 and 1 <= start <= end <= len(pages) and (
                    end == (len(pages) if appendix is None else appendix)):
                metrics.update(body_page_source="main.aux", body_start_page=start, body_end_page=end)
                return end - start + 1
            if labels:
                warnings.append("正文标签超出 PDF 范围或与附录标题不符。请重新编译并核对页码。")
        except OSError as exc:
            warnings.append(f"读取正文标签失败 {exc}")
    metrics["body_page_source"] = "pdf_heading" if appendix is not None else "pdf_total"
    return appendix if appendix is not None else len(pages)


def _load_preset_rules(ws: Path) -> tuple[str, dict[str, Any]]:
    spec_p = ws / ".mh" / "writing_spec.json"
    spec: dict[str, Any] = {}
    if spec_p.is_file():
        try:
            spec = json.loads(spec_p.read_text(encoding="utf-8"))
        except Exception:
            spec = {}
    preset = str(spec.get("preset") or "").strip().lower()
    rules = spec.get("official_rules") if isinstance(spec.get("official_rules"), dict) else None
    if not rules:
        kit_root = Path(os.environ.get("MATHAGENT_KIT_ROOT") or Path(__file__).resolve().parents[2])
        rules_file = kit_root / "assets" / "contest_rules" / "presets_official.json"
        if rules_file.is_file():
            try:
                all_r = json.loads(rules_file.read_text(encoding="utf-8")).get("presets", {})
                rules = all_r.get(preset)
            except Exception:
                rules = None
    return preset, (rules if isinstance(rules, dict) else {})


def _extract_pdf_pages(pdf_path: Path) -> list[str]:
    import fitz
    with fitz.open(str(pdf_path)) as doc:
        return [page.get_text("text") or "" for page in doc]


def _extract_docx_text(docx_path: Path) -> str:
    with zipfile.ZipFile(docx_path, "r") as zf:
        root = ET.fromstring(zf.read("word/document.xml"))
    w_ns = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
    paras = ["".join(p.itertext()) for p in root.findall(f".//{w_ns}p")]
    return "\n".join(paras)


def _review_pages(pages, rules, risks, warnings):
    ctx = rules["context"]
    first = pages[0]
    text = "\n".join(pages)
    if rules.get("summary_max_pages") and not re.search(r"summary|abstract|摘\s*要", first, re.I):
        risks.append("未定位首页摘要，请检查标题页错位。")
    toc = [i for i, txt in enumerate(pages, 1) if re.search(r"(?mi)^\s*(?:table of contents|contents|目\s*录)\s*$", txt)]
    if rules.get("require_toc") and 2 not in toc:
        risks.append("请核实摘要后第二页的目录。")
    if rules.get("forbid_toc") and toc:
        risks.append("适用规则禁止目录。")
    team = ctx.get("team", "")
    problem = ctx.get("problem", "")
    if rules.get("header") in {"team_page", "problem_team_page"}:
        expects_problem = rules["header"] == "problem_team_page"
        if (not team or team.casefold() in {"practice","example","test","placeholder"}
                or not team.strip("0") or expects_problem and not problem):
            risks.append("页眉需要真实队号和适用的题号。占位标识仅限演练。")
        else:
            if rules.get("team_format") and not re.fullmatch(re.escape(rules["team_format"]).replace(r"\#", "[0-9]"), team):
                risks.append("队号与当届报名编号格式不一致。")
            prefix = re.escape(problem+team) if expects_problem else r"#?\s*"+re.escape(team)
            bad = []
            for i, page in enumerate(pages, 1):
                top = page[:200]
                if not (re.search(r"\bTeam\s*"+prefix+r"\b", top, re.I)
                        and re.search(rf"\bPage\s+{i}\b(?!\s+of\s+(?!{len(pages)}\b))", top, re.I)):
                    bad.append(str(i))
            if bad:
                risks.append("队号或页码与预期不一致，请核验物理页 "+"、".join(bad[:10]))
    if rules.get("footer") == "center_page":
        missing = [str(n) for n, page in enumerate(pages, 1)
                   if not re.search(rf"(?m)^\s*{n}\s*$", page)]
        if missing:
            risks.append("未定位连续页码，核验页脚 "+"、".join(missing[:10]))
    if rules.get("require_source_code_in_appendix") and not re.search(r"本论文没有用到程序", text):
        if not _APPENDIX_HEADING_RE.search(text):
            risks.append("未定位附录标题，请核验软件清单与完整自编代码。")
    if ctx.get("language") == "en" and rules.get("header") == "problem_team_page":
        if re.search(r"[\u4e00-\u9fff]{2}", _APPENDIX_HEADING_RE.split(text, 1)[0]):
            risks.append("英文正文含中文，请核对图注、表格和引用。")
    if rules.get("ai_disclosure") in ("required_exempt_from_page_limit","report_end_if_used") and ctx.get("ai_used") and _ai_start(pages) is None:
        risks.append("使用 AI 时请追加文末使用报告并核实适用页数。")
    if rules.get("ai_disclosure") == "before_references":
        content = "\n".join(p for p in pages if not re.search(r"(?mi)^\s*(?:目\s*录|table of contents)\s*$",p))
        decl = re.search(r"(?mi)^[ \t]*(?:(?:[一二三四五六七八九十\d]+)[.、]?\s*)?AI\s*工具使用声明[：:。．]?\s*$", content)
        refs = re.search(r"(?m)^\s*(?:\d+[.、]?\s*)?参\s*考\s*文\s*献\s*$", content)
        if not (decl and refs and decl.start() < refs.start()):
            risks.append("参考文献前未识别 AI 工具使用声明。")
    if rules.get("ai_disclosure") == "separate_if_used" and ctx.get("ai_used") is False:
        if not re.search(r"未使用任何\s*AI|(?:no\s+AI\s+tools|not\s+used\s+any\s+AI)", text, re.I):
            risks.append("未使用 AI 时请核对文献后的声明。")
    if rules.get("inline_ai") and ctx.get("ai_used") and rules.get("ai_disclosure")!="attribute_at_use":
        body = "\n".join(pages[2:])
        body = re.split(r"(?mi)^\s*(?:[IVX\d]+\.\s*)?(?:references|bibliography)\s*$", body)[0]
        if not re.search(r"(?:\bAI\b|generated|assisted|OpenAI|DeepSeek).{0,90}\[\d+\]", body, re.I):
            risks.append("未定位正文 AI 内容的行内引证。须核对全部适用段落、表图和文献。")
    for document in rules.get("documents", []):
        kind=re.search(r"(?i)\b(memo|letter)\b",document)
        if (not kind and document.casefold() not in text.casefold()) or (kind and
                not re.search(r"(?mi)^\s*(?:[0-9]+\s*)?(?:memorandum\b|memo\b|to\s*[:：])" if
                              kind[1].casefold()=="memo" else r"(?mi)^\s*(?:[0-9]+\s*)?(?:letter\b|dear\s+)",text)):
            risks.append(f"未定位指定文种 {document}。请核对受众、篇幅及顺序。")
    if "Letter" in rules.get("paper_size", []) and rules.get("documents"):
        warnings.append("指定文种按实际题面核对页数。自动检索只验证文字线索。")


def check_compliance(ws: Path) -> dict[str, Any]:
    ws = ws.resolve()
    preset, rules = _load_preset_rules(ws)
    if not preset or not rules:
        return {"status": "skipped", "returncode": 2, "reason": "No preset official rules found."}

    pdf_p = ws / "paper" / "main.pdf"
    docx_p = ws / "paper" / "main.docx"
    if not pdf_p.is_file() and not docx_p.is_file():
        return {"status": "skipped", "returncode": 2, "preset": preset, "reason": "No compiled main.pdf or main.docx found."}

    issues: list[str] = []
    warnings: list[str] = []
    context = rules.get("context") or {}
    formal = context.get("mode") == "official"
    risks = issues if formal else warnings
    risks.extend(rules.get("unresolved", []))
    if not rules.get("sources"):
        risks.append("旧版预设仅供参考，尚未核对当届原文。")
    metrics: dict[str, Any] = {"preset": preset}

    pages: list[str] = []
    full_text = ""

    if pdf_p.is_file():
        size_mb = pdf_p.stat().st_size / (1024 * 1024)
        metrics["pdf_size_mb"] = round(size_mb, 2)
        max_mb = rules.get("max_pdf_mb")
        if max_mb and (size_mb > float(max_mb) or rules.get("strict_size") and size_mb == float(max_mb)):
            issues.append(f"电子版 PDF 体积 {size_mb:.2f} MB 超出官方上限 {max_mb} MB")
        try:
            pages = _extract_pdf_pages(pdf_p)
            full_text = "\n".join(pages)
            metrics["total_pages"] = len(pages)
        except Exception as exc:
            issues.append(f"无法解析 PDF 文本层: {exc}")
    elif docx_p.is_file():
        try:
            full_text = _extract_docx_text(docx_p)
        except Exception as exc:
            issues.append(f"无法解析 DOCX 正文: {exc}")

    # 1. Total page limit (MCM/ICM excludes trailing 'Report on Use of AI' pages!)
    if pages:
        ai_start_idx = _ai_start(pages)
        if not full_text.strip():
            risks.append("PDF 文本层为空，无法核实摘要、页眉、附录和匿名性。")
        if rules.get("sources"):
            _review_pages(pages, rules, risks, warnings)
        counted_total = ai_start_idx if (ai_start_idx is not None and rules.get("ai_disclosure") in ("required_exempt_from_page_limit","report_end_if_used")) else len(pages)
        metrics["counted_total_pages"] = counted_total
        tot_lim = rules.get("total_page_limit")
        if tot_lim and counted_total > int(tot_lim):
            issues.append(f"总页数 {counted_total} 页超过 {preset} 官方硬上限 {tot_lim} 页")

        # Body page limit (exclude appendix pages)
        body_lim = rules.get("body_page_limit")
        if body_lim:
            body_pages = _body_pages(pdf_p.parent, pages[:counted_total], metrics, warnings)
            if "body_start" in rules:
                # A dated rule overrides historical labels, including a
                # manually reset page counter in the LaTeX source.
                last = metrics.get("body_end_page", body_pages)
                body_pages = max(0, last - rules["body_start"] + 1)
            metrics["body_pages"] = body_pages
            if body_pages > int(body_lim):
                issues.append(f"正文页数 {body_pages} 页超过 {preset} 官方上限 {body_lim} 页")

        # Electronic PDF accidentally includes signed Commitment / Control Sheet on page 1
        if rules.get("exclude_cover_in_electronic_pdf") and pages:
            p1 = pages[0][:800]
            if _COVER_SHEET_RE.search(p1):
                issues.append(
                    f"{preset} 官方规定电子版论文第 1 页须为摘要页，严禁将承诺书/编号专用页/Control Sheet 合并进电子版 PDF"
                )

    # 2. Strict character count limit (e.g., stats <= 16,000 chars including spaces)
    char_lim = rules.get("char_limit")
    if char_lim and full_text:
        # Exclude appendix section when counting body characters
        app_m = _APPENDIX_HEADING_RE.search(full_text)
        body_str = full_text[:app_m.start()] if app_m else full_text
        char_cnt = len(re.sub(r"\r?\n", "", body_str).strip())
        metrics["body_chars"] = char_cnt
        if char_cnt > int(char_lim):
            issues.append(f"正文字符数 {char_cnt} 超出 {preset} 官方硬上限 {char_lim} 字")

    # 3. Strict anonymity leak check
    if rules.get("forbid_identity") and full_text:
        # For stats complete docx (which legitimately has cover + acknowledgments), skip page 1 check only if docx
        scan_text = full_text
        if preset == "stats-docx" and not pdf_p.is_file():
            scan_text = full_text[600:]
        m_id = _IDENTITY_LEAK_RE.search(scan_text)
        if m_id:
            issues.append(f"疑似违反匿名盲审规定（正文检测到身份/院校字样：“{m_id.group(0)[:24]}”）")

    # 4. Mandatory AI usage disclosure check (e.g., Huawei Cup, Huazhong Cup)
    if rules.get("ai_disclosure") == "required" and full_text:
        if not _AI_REPORT_HEADING_RE.search(full_text):
            issues.append(f"{preset} 官方规定必须附 AI 工具使用声明（即使未使用也须声明），当前成稿未检测到声明章节")

    passed = len(issues) == 0
    return {
        "status": "pass" if passed else "fail",
        "returncode": 0 if passed else 1,
        "preset": preset,
        "official_site": rules.get("official_site", ""),
        "rule_status": rules.get("rule_status", "unverified"),
        "conflicts": rules.get("conflicts", []),
        "sources": rules.get("sources", {}),
        "metrics": metrics,
        "issues": issues,
        "warnings": warnings,
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Validate compiled paper against 2025-2026 official contest preset rules.")
    ap.add_argument("workspace", nargs="?", default=".")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)
    res = check_compliance(Path(args.workspace))
    if args.json:
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return int(res["returncode"])
    if res["returncode"] == 2:
        print(f"[SKIP] {res.get('reason')}")
        return 2
    print(f"Official Contest Compliance [{res['preset']}]: {res['status'].upper()}")
    for iss in res["issues"]:
        print(f"  [FAIL] {iss}")
    for w in res["warnings"]:
        print(f"  [WARN] {w}")
    return int(res["returncode"])


if __name__ == "__main__":
    raise SystemExit(main())

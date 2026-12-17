#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Deterministic 2025-2026 Official Contest Preset Compliance Gate.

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
    r"^[ \t]*(?:附[ \t]*录(?:[ \t]*[A-ZＡ-Ｚ0-9一二三四五六七八九十]+)?|appendix|appendices)"
    r"(?=[ \t\r\n:：.、·\-—]|$)(?![ \t]*(?:给出|提供|参见|说明了|显示了|中[的有]|contains\b|shows\b))",
    re.I | re.M,
)


def _body_pages(paper: Path, pages: list[str], metrics: dict, warnings: list[str]) -> int:
    """Use checked page labels first. A heading below prose shares that page with the body."""
    appendix = None
    for index, text in enumerate(pages[1:], 1):
        for found in _APPENDIX_HEADING_RE.finditer(text):
            line = text[found.start():].splitlines()[0].strip()
            # Inline references or statements at a line break must not end the paper.
            if len(line) > 80 or re.search(r"[。；，]|\.{3,}", line):
                continue
            before = text[:found.start()].strip()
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
                    appendix is None or end == appendix):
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
    metrics: dict[str, Any] = {"preset": preset}

    pages: list[str] = []
    full_text = ""

    if pdf_p.is_file():
        size_mb = pdf_p.stat().st_size / (1024 * 1024)
        metrics["pdf_size_mb"] = round(size_mb, 2)
        max_mb = rules.get("max_pdf_mb")
        if max_mb and size_mb > float(max_mb):
            issues.append(f"电子版 PDF 体积 {size_mb:.2f} MB 超出官方上限 {max_mb} MB")
        try:
            pages = _extract_pdf_pages(pdf_p)
            full_text = "\n".join(pages)
            metrics["total_pages"] = len(pages)
        except Exception as exc:
            warnings.append(f"无法解析 PDF 文本层: {exc}")
    elif docx_p.is_file():
        try:
            full_text = _extract_docx_text(docx_p)
        except Exception as exc:
            warnings.append(f"无法解析 DOCX 正文: {exc}")

    # 1. Total page limit (MCM/ICM excludes trailing 'Report on Use of AI' pages!)
    if pages:
        ai_start_idx = None
        for idx, ptxt in enumerate(pages):
            if idx >= 1 and _AI_REPORT_HEADING_RE.search(ptxt[:400]):
                ai_start_idx = idx
                break
        counted_total = ai_start_idx if (ai_start_idx is not None and rules.get("ai_disclosure") == "required_exempt_from_page_limit") else len(pages)
        metrics["counted_total_pages"] = counted_total
        tot_lim = rules.get("total_page_limit")
        if tot_lim and counted_total > int(tot_lim):
            issues.append(f"总页数 {counted_total} 页超过 {preset} 官方硬上限 {tot_lim} 页")

        # Body page limit (exclude appendix pages)
        body_lim = rules.get("body_page_limit")
        if body_lim:
            body_pages = _body_pages(pdf_p.parent, pages[:counted_total], metrics, warnings)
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

"""Plaintext replacement for docx_precheck: body word/char counting & pre-export Markdown checks."""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

_CJK_RE = re.compile(r"[\u4e00-\u9fff\u3400-\u4dbf]")
_WORD_RE = re.compile(r"[A-Za-z0-9]+(?:[-'][A-Za-z0-9]+)*")
_SKIP_HEADING_RE = re.compile(
    r"^\s*#{1,6}\s*(?:摘要|abstract|summary|关键词|keywords?|参考文献|references?|附录|appendix|致谢|acknowledg(?:e)?ments?)\b",
    re.I,
)
_REF_OR_APP_RE = re.compile(
    r"^\s*#{1,3}\s*(?:参考文献|references?|附录|appendix|致谢|acknowledg(?:e)?ments?)\b",
    re.I,
)
_KEYWORD_LINE_RE = re.compile(r"^\s*(?:\*\*)?(?:关键词|keywords?)(?:\*\*)?\s*[：:]", re.I)


def body_count(text: str) -> tuple[int, str]:
    """Count body words/chars excluding title, headings, abstract, keywords, references, images & citations."""
    lines = (text or "").replace("\r\n", "\n").splitlines()
    kept: list[str] = []
    in_code = False
    in_math = False
    in_skip_section = False

    for ln in lines:
        stripped = ln.strip()
        if stripped.startswith("```"):
            in_code = not in_code
            continue
        if in_code:
            continue
        if stripped == "$$":
            in_math = not in_math
            continue
        if in_math:
            continue
        if re.match(r"^\s*#{1,6}\s+", ln):
            if _REF_OR_APP_RE.match(ln):
                break
            in_skip_section = bool(_SKIP_HEADING_RE.match(ln))
            continue
        if in_skip_section or _KEYWORD_LINE_RE.match(ln):
            continue
        # Remove images, citations, inline math, markdown formatting
        s = re.sub(r"!\[[^\]]*\]\([^)]+\)", "", ln)
        s = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", s)
        s = re.sub(r"\[\d+(?:\s*[-,，]\s*\d+)*\]", "", s)
        s = re.sub(r"\$[^$]+\$", "", s)
        s = re.sub(r"[`*_~>|#]", "", s)
        kept.append(s)

    body = "\n".join(kept)
    cjk = len(_CJK_RE.findall(body))
    words = len(_WORD_RE.findall(body))
    if cjk >= words:
        return cjk + words, "字"
    return words + cjk, "词"


def precheck_markdown(md_path: Path) -> dict:
    text = md_path.read_text(encoding="utf-8-sig")
    issues: list[dict] = []
    lines = text.splitlines()

    # Check unbalanced fenced code blocks
    fences = [i + 1 for i, ln in enumerate(lines) if ln.strip().startswith("```")]
    if len(fences) % 2 != 0:
        issues.append({"rule": "unclosed_code_fence", "line": fences[-1], "msg": "代码块 ``` 未成对闭合"})

    # Check unbalanced display math $$
    maths = [i + 1 for i, ln in enumerate(lines) if ln.strip() == "$$"]
    if len(maths) % 2 != 0:
        issues.append({"rule": "unclosed_display_math", "line": maths[-1], "msg": "块公式 $$ 未成对闭合"})

    # Check bare LaTeX commands outside math/code
    in_code = False
    in_math = False
    for idx, ln in enumerate(lines, 1):
        s = ln.strip()
        if s.startswith("```"):
            in_code = not in_code
            continue
        if s == "$$":
            in_math = not in_math
            continue
        if in_code or in_math:
            continue
        # Strip inline $...$ and `...`
        stripped = re.sub(r"`[^`]+`", "", re.sub(r"\$[^$]+\$", "", ln))
        if re.search(r"\\(?:frac|sum|int|sqrt|alpha|beta|gamma|sigma|theta|lambda|times|cdot|leq|geq)\b", stripped):
            issues.append({"rule": "bare_latex", "line": idx, "msg": f"正文发现未用 $ 包裹的 LaTeX 命令: {s[:80]}"})
        if re.match(r"^\s*[-*]\s*(?:摘要|参考文献|附录|[一二三四五六七八九十]+、)", ln):
            issues.append({"rule": "heading_as_list", "line": idx, "msg": f"章节标题被写成了列表项: {s[:60]}"})
        if re.search(r"\*\*关键词[：:]\*\*", ln):
            issues.append({"rule": "keyword_colon_inside_bold", "line": idx, "msg": "关键词冒号应放在 ** 外面，例如 **关键词**：..."})

    # Check missing referenced images
    for m in re.finditer(r"!\[[^\]]*\]\(([^)]+)\)", text):
        ref = m.group(1).strip().split()[0]
        if ref.startswith(("http://", "https://")):
            continue
        p1 = (md_path.parent / ref).resolve()
        p2 = (md_path.parent.parent / ref).resolve()
        if not p1.is_file() and not p2.is_file():
            issues.append({"rule": "missing_image", "line": 0, "msg": f"引用的图片不存在: {ref}"})
        elif ref.lower().endswith(".pdf"):
            issues.append({"rule": "pdf_image_in_docx_md", "line": 0, "msg": f"Word 导出不支持直接嵌入 PDF 图片，请改为 PNG: {ref}"})

    count, unit = body_count(text)
    return {
        "file": str(md_path),
        "body_count": count,
        "body_unit": unit,
        "issue_count": len(issues),
        "issues": issues,
        "ok": len(issues) == 0,
    }


def main() -> int:
    ap = argparse.ArgumentParser(description="Markdown Word 导出前格式预检")
    ap.add_argument("markdown_file", help="待检查的 Markdown 文件路径")
    ap.add_argument("--json", action="store_true", help="输出 JSON 格式")
    args = ap.parse_args()
    res = precheck_markdown(Path(args.markdown_file))
    if args.json:
        print(json.dumps(res, ensure_ascii=False, indent=2))
    else:
        print(f"正文字数：{res['body_count']} {res['body_unit']} | 问题数：{res['issue_count']}")
        for it in res["issues"]:
            loc = f"L{it['line']}" if it["line"] else "-"
            print(f"  [{it['rule']}] ({loc}) {it['msg']}")
    return 0 if res["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())

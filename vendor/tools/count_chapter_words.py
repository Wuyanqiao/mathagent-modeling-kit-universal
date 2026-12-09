from __future__ import annotations

import re
import sys
from pathlib import Path

from markdown_utils import compute_text_metrics


CHAPTER_RE = re.compile(r"^##\s+(.+)$", flags=re.M)


def chapter_spans(text: str) -> list[tuple[str, int, int]]:
    matches = list(CHAPTER_RE.finditer(text))
    spans: list[tuple[str, int, int]] = []

    for index, match in enumerate(matches):
        start = match.end()
        end = matches[index + 1].start() if index + 1 < len(matches) else len(text)
        spans.append((match.group(1).strip(), start, end))

    return spans


def format_metrics(label: str, metrics: dict[str, int]) -> str:
    return (
        f"{label}\t"
        f"APPROX_WORDS={metrics['approx_word_count']}\t"
        f"CHAR_NO_SPACES={metrics['char_no_spaces']}\t"
        f"CHAR_WITH_SPACES={metrics['char_with_spaces']}\t"
        f"CJK_CHARS={metrics['chinese_chars']}\t"
        f"NON_CJK_WORDS={metrics['non_chinese_words']}\t"
        f"EN_WORDS={metrics['english_words']}"
    )


def body_line(text: str) -> str:
    """正文字数那一行（11-10 第十三轮 V09，R4-A9：毕业论文撰写那一步自己写脚本数出 21793 个汉字，评审、要求核对、导出前检查
    各说各的）：和导出前检查、要求核对、模拟评审、成品快照同一个数（docx_precheck.body_count：不含题目、各级标题、摘要、
    关键词、参考文献、图片和引用标记；中文为主按字，英文为主按词）。写作技能自检、“给用户的话”说字数都照这一行原样写。"""
    from docx_precheck import body_count
    count, unit = body_count(text)
    return (f"正文字数：{count} {unit}（不含题目、各级标题、摘要、关键词、参考文献、图片和引用标记；"
            "和导出前检查、要求核对、模拟评审同一个数，说字数照这个数原样写）")


def main() -> int:
    if "--body" in sys.argv[1:]:
        files = [arg for arg in sys.argv[1:] if arg != "--body"]
        if not files:
            print("Usage: python count_chapter_words.py --body <markdown-file>")
            return 1
        print(body_line(Path(files[0]).read_text(encoding="utf-8-sig")))
        return 0
    if len(sys.argv) < 2:
        print("Usage: python count_chapter_words.py <markdown-file>")
        return 1

    path = Path(sys.argv[1])
    text = path.read_text(encoding="utf-8")
    print(format_metrics("TOTAL", compute_text_metrics(text)))

    for title, start, end in chapter_spans(text):
        print(format_metrics(title, compute_text_metrics(text[start:end])))

    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""Plaintext replacement for markdown_utils: text metric counting for CJK & English Markdown."""

from __future__ import annotations

import re

_CJK_RE = re.compile(r"[\u4e00-\u9fff\u3400-\u4dbf]")
_EN_WORD_RE = re.compile(r"[A-Za-z]+(?:[-'][A-Za-z]+)*")
_NON_CJK_WORD_RE = re.compile(r"[A-Za-z0-9]+(?:[._'-][A-Za-z0-9]+)*")
_CODE_BLOCK_RE = re.compile(r"```[\s\S]*?```", re.M)
_IMG_RE = re.compile(r"!\[[^\]]*\]\([^)]+\)")
_LINK_RE = re.compile(r"\[([^\]]+)\]\([^)]+\)")
_INLINE_CODE_RE = re.compile(r"`([^`]+)`")


def strip_markdown_markup(text: str) -> str:
    s = _CODE_BLOCK_RE.sub("", text)
    s = _IMG_RE.sub("", s)
    s = _LINK_RE.sub(r"\1", s)
    s = _INLINE_CODE_RE.sub(r"\1", s)
    s = re.sub(r"^\s{0,3}#{1,6}\s+", "", s, flags=re.M)
    s = re.sub(r"[*_~>|]", " ", s)
    return s


def compute_text_metrics(text: str) -> dict[str, int]:
    cleaned = strip_markdown_markup(text or "")
    chinese_chars = len(_CJK_RE.findall(cleaned))
    english_words = len(_EN_WORD_RE.findall(cleaned))
    non_chinese_words = len(_NON_CJK_WORD_RE.findall(cleaned))
    char_with_spaces = len(cleaned)
    char_no_spaces = len(re.sub(r"\s+", "", cleaned))
    approx_word_count = chinese_chars + non_chinese_words
    return {
        "approx_word_count": approx_word_count,
        "char_no_spaces": char_no_spaces,
        "char_with_spaces": char_with_spaces,
        "chinese_chars": chinese_chars,
        "non_chinese_words": non_chinese_words,
        "english_words": english_words,
    }

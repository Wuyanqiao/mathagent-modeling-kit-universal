"""Plaintext replacement for analyze_docx line-spacing helpers."""

from __future__ import annotations

from typing import Any


def line_spacing_of(pf: Any) -> tuple[float | None, float | None, str | None]:
    """Return (multiple, points, rule_name) for a python-docx ParagraphFormat."""
    if pf is None:
        return None, None, None
    ls = getattr(pf, "line_spacing", None)
    rule_obj = getattr(pf, "line_spacing_rule", None)
    rule_name = str(rule_obj).split(".")[-1].lower() if rule_obj is not None else None

    if ls is None:
        if rule_name == "single":
            return 1.0, None, "single"
        if rule_name == "one_point_five":
            return 1.5, None, "one_point_five"
        if rule_name == "double":
            return 2.0, None, "double"
        return None, None, rule_name

    # Length object (fixed/at-least in EMU, has .pt attribute)
    if hasattr(ls, "pt"):
        return None, round(float(ls.pt), 2), rule_name or "exactly"
    # Numeric multiple (float/int)
    if isinstance(ls, (int, float)):
        if rule_name in ("exactly", "at_least"):
            return None, round(float(ls), 2), rule_name
        return round(float(ls), 3), None, rule_name or "multiple"
    return None, None, rule_name


def paragraph_line_spacing(paragraph: Any) -> tuple[float | None, float | None, str | None]:
    """Resolve effective line spacing for a paragraph, walking up its style chain."""
    mult, pts, rule = line_spacing_of(getattr(paragraph, "paragraph_format", None))
    if mult is not None or pts is not None:
        return mult, pts, rule
    st = getattr(paragraph, "style", None)
    seen: set[int] = set()
    while st is not None and id(st) not in seen:
        seen.add(id(st))
        mult, pts, rule = line_spacing_of(getattr(st, "paragraph_format", None))
        if mult is not None or pts is not None:
            return mult, pts, rule
        st = getattr(st, "base_style", None)
    return None, None, None

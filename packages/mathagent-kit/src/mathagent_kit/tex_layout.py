"""Conservative fingerprints for TeX presentation changes.

Only a small grammar of dimensions and explicit typographic instructions is
erased. Source code, formulas, tables' cell separators and paragraph boundaries
remain significant. Unknown constructs default to a fresh editorial review.
"""
from __future__ import annotations

import hashlib
import json
import re

_PROTECTED = re.compile(r"\\(?:newcommand|renewcommand|providecommand|def|let)\b")
_LITERAL = re.compile(
    r"\\begin\{(verbatim\*?|lstlisting|minted|equation\*?|align(?:at)?\*?|gather\*?|"
    r"multline\*?|eqnarray\*?|displaymath|math|cases|[bpvV]?matrix|array)\}.*?\\end\{\1\}"
    r"|\\verb\*?([^\s\w]).*?\2"
    r"|\\\[.*?\\\]|\\\(.*?\\\)|(?<!\\)\$\$.*?(?<!\\)\$\$"
    r"|(?<!\\)\$(?:\\.|[^$\\])*(?<!\\)\$"
    r"|(?<!\\)%[^\n]*(?:\n|$)"
    r"|\\(?:re)?newcommand\*?\s*(?!\{\\arraystretch\})\{[^}]*\}[^\n]*"
    r"|\\(?:def|let|providecommand)\b[^\n]*", re.S)
# Scope \renewcommand{\arraystretch} separately, without admitting arbitrary macros.
_POS = r"(?:[1-9]\d*(?:\.\d*)?|0?\.\d*[1-9]\d*)"
_DIM = rf"(?:{_POS}(?:pt|mm|cm|em|ex|in)|(?:{_POS})?\\(?:linewidth|textwidth|columnwidth|textheight))"
_LAYOUT = re.compile(
    r"(?<!\\)\\(?:(?:small|footnotesize|scriptsize|normalsize|allowbreak|centering)(?![A-Za-z@])"
    r"|setlength\s*\{\\tabcolsep\}\s*\{\s*[0-9.]+(?:pt|mm|cm|em)\s*\}"
    rf"|renewcommand\s*\{{\\arraystretch\}}\s*\{{\s*{_POS}\s*\}})"
)
_RESIZE = re.compile(rf"(?<!\\)\\resizebox\*?\s*\{{\s*({_DIM}|!)\s*\}}\s*\{{\s*({_DIM}|!)\s*\}}\s*\{{")
_IMAGE = re.compile(r"(?<!\\)\\includegraphics(\*?)\s*\[([^\[\]]*)\]")
_WIDTH = re.compile(rf"^\s*(?:width|height|totalheight)\s*=\s*{_DIM}\s*$")
_COLUMN = re.compile(rf"([pmb])\{{\s*{_DIM}\s*\}}")
_BREAK = re.compile(r"(?<!\\)\\(?:linebreak(?:\[[0-4]\])?|newline|pagebreak(?:\[[0-4]\])?|"
                    r"clearpage|newpage|nobreak)(?![A-Za-z@])")
_TABULAR = re.compile(r"\\(begin|end)\{(tabular\*?|tabularx|longtable)\}")
_NUMBER = re.compile(r"(?<!\w)[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?")


def _sha(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode()).hexdigest()


def _closing(s, pos):
    depth = 1
    while pos < len(s):
        char = s[pos]
        if char == "\\":
            pos += 2
            continue
        if char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                return pos
        pos += 1
    return None


def _unwrap(text):
    start = 0
    for _ in range(250):
        m = _RESIZE.search(text, start)
        if not m:
            break
        last = _closing(text, m.end())
        if last is None or m[1] == m[2] == "!":
            start = m.end()
            continue
        body = text[m.end():last]
        if _PROTECTED.search(body):
            start = m.end()
            continue
        start = m.start()
        text = text[:start] + body + text[last+1:]
    return text


def _graphics(m):
    items = [x.strip() for x in m[2].split(",") if not _WIDTH.fullmatch(x)]
    return r"\includegraphics" + m[1] + ("[" + ",".join(items) + "]" if items else "")


def signature(path):
    text = path.read_text(encoding="utf-8-sig")
    literals = []

    def freeze(m):
        token = m[0]
        if re.fullmatch(r"\\renewcommand\s*\{\\arraystretch\}\s*\{[\d.]+\}\s*", token):
            return token
        literals.append(token)
        return "\x01" + _sha(token) + "\x02"
    text = _LITERAL.sub(freeze, text)
    text = _IMAGE.sub(_graphics, _unwrap(text))
    parts = []
    last = 0
    tables = 0
    for m in _TABULAR.finditer(text):
        region = text[last:m.start()]
        if tables:
            # Never erase a row break or a cell value in a tabular environment.
            parts.append(region)
        else:
            parts.append(re.sub(r"(?<!\\)\\\\(?:\[[\d.]+(?:pt|mm|cm|ex|em)\])?", " ", region))
        parts.append(m[0])
        tables += 1 if m[1] == "begin" else -1
        last = m.end()
        if m[1] == "begin":
            # Only the declaration may contain a presentation-only column width.
            groups = 2 if m[2] in ("tabular*", "tabularx") else 1
            for group in range(groups):
                brace = re.match(r"\s*(?:\[[tbc]\]\s*)?\{", text[last:])
                if not brace:
                    break
                end = _closing(text, last + brace.end())
                if end is None:
                    break
                declaration = text[last:end+1]
                if groups == 2 and group == 0 and re.fullmatch(rf"\s*\{{{_DIM}\}}", declaration):
                    declaration = "{width}"
                parts.append(_COLUMN.sub(r"\1{width}", declaration))
                last = end + 1
    tail = text[last:]
    parts.append(tail if tables else re.sub(r"(?<!\\)\\\\(?:\[[\d.]+(?:pt|mm|cm|ex|em)\])?", " ", tail))
    normalized = []
    for line in "".join(parts).splitlines():
        new = _BREAK.sub(" ", _LAYOUT.sub("", line))
        if line == new or new.strip():
            normalized.append(new.strip())
    # A newline inside a paragraph is a space, an empty line creates a paragraph.
    paragraphs = [re.sub(r"\s+", " ", chunk).strip() for chunk in re.split(r"\n{2,}", "\n".join(normalized).strip())]
    return {"version": 3, "text": _sha(paragraphs), "literals": _sha(literals),
            "numeric": _sha(_NUMBER.findall("\n".join(paragraphs + literals)))}

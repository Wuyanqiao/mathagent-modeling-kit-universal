#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""编译前的两处 LaTeX 源码修正（compile_utils.sh 调用）。

原来这两处用 sed 全文替换，会改坏论文：
  · ``≤ ≥ × ± → ←`` 不分是否已在公式里，``$d(x)≤0$`` 被改成 ``$d(x)$\\leq$0$``；
  · 章节标题里只要有"符号"二字就把整个文件当符号说明表改写，
    「基于符号距离函数的……」这样的问题章会被删图片、删题注。

用法：
  python tex_compile_fixes.py unicode-ops FILE...
      数学环境内写成命令（``\\leq ``），正文写成 ``$\\leq$``；
      verbatim/lstlisting/minted、``\\verb``、注释原样保留。
  python tex_compile_fixes.py symbol-longtable FILE
      只把「符号说明」节里（或文件名含 symbol 时整个文件里）的 table 环境转 longtable，
      同文件的其他表、插图不动。stdout 输出转换的表数。

全部先在内存里算完，成功才写回；出错不写文件、以非零退出。
"""
from __future__ import annotations

import os
import re
import sys

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

# ---------------------------------------------------------------------------
# unicode-ops
# ---------------------------------------------------------------------------
_OPS = {
    "≤": r"\leq", "≥": r"\geq", "×": r"\times", "±": r"\pm",
    "→": r"\rightarrow", "←": r"\leftarrow",
}
_MATH_ENVS = {
    "equation", "equation*", "align", "align*", "gather", "gather*",
    "multline", "multline*", "eqnarray", "eqnarray*", "displaymath", "math",
    "flalign", "flalign*", "alignat", "alignat*",
}
_VERBATIM_ENVS = {
    "verbatim", "verbatim*", "Verbatim", "BVerbatim", "LVerbatim",
    "lstlisting", "minted", "comment",
}
# Commands whose braced argument is text even inside math.
_TEXT_IN_MATH = {
    "text", "mbox", "textrm", "textit", "textbf", "textsf", "texttt",
    "textup", "textnormal", "intertext", "hbox",
}
_ENV_RE = re.compile(r"\{([A-Za-z]+\*?)\}")


def convert_unicode_ops(text: str) -> tuple[str, int]:
    """Replace the six Unicode operators according to the mode at each position."""
    out: list[str] = []
    # Mode stack entries: ("T", None) text; ("M", closer) math;
    # ("B", depth) text argument inside math, closed by the matching brace.
    stack: list[list] = [["T", None]]
    changes = 0
    i, n = 0, len(text)

    def mode() -> str:
        top = stack[-1][0]
        return "M" if top == "M" else "T"

    while i < n:
        ch = text[i]
        top = stack[-1]

        if ch == "%":
            j = text.find("\n", i)
            j = n if j < 0 else j
            out.append(text[i:j])
            i = j
            continue

        if ch == "\\" and i + 1 < n:
            nxt = text[i + 1]
            if nxt.isalpha():
                j = i + 1
                while j < n and text[j].isalpha():
                    j += 1
                name = text[i + 1:j]
                if name == "verb" and j < n:
                    delim = text[j]
                    k = text.find(delim, j + 1)
                    k = n if k < 0 else k + 1
                    out.append(text[i:k])
                    i = k
                    continue
                if name in ("begin", "end"):
                    m = _ENV_RE.match(text, j)
                    if m:
                        env = m.group(1)
                        if name == "begin" and env in _VERBATIM_ENVS:
                            end_tag = "\\end{%s}" % env
                            k = text.find(end_tag, m.end())
                            k = n if k < 0 else k + len(end_tag)
                            out.append(text[i:k])
                            i = k
                            continue
                        if name == "begin" and env in _MATH_ENVS and mode() == "T":
                            stack.append(["M", "env:" + env])
                        elif name == "end" and top[0] == "M" and top[1] == "env:" + env:
                            stack.pop()
                        out.append(text[i:m.end()])
                        i = m.end()
                        continue
                if name in _TEXT_IN_MATH and mode() == "M":
                    k = j
                    while k < n and text[k] in " \t":
                        k += 1
                    if k < n and text[k] == "{":
                        out.append(text[i:k + 1])
                        stack.append(["B", 1])
                        i = k + 1
                        continue
                out.append(text[i:j])
                i = j
                continue
            # Control symbol: \( \) \[ \] \$ \\ \{ \} ...
            if nxt in "([" and mode() == "T":
                stack.append(["M", "\\)" if nxt == "(" else "\\]"])
            elif nxt in ")]" and top[0] == "M" and top[1] == "\\" + nxt:
                stack.pop()
            out.append(text[i:i + 2])
            i += 2
            continue

        if top[0] == "B":
            if ch == "{":
                top[1] += 1
            elif ch == "}":
                top[1] -= 1
                if top[1] == 0:
                    stack.pop()
                    out.append(ch)
                    i += 1
                    continue

        if ch == "$":
            if top[0] == "M" and top[1] == "$":
                # closes inline math even when the next math starts right away: $a$$b$
                stack.pop()
                token = "$"
            elif top[0] == "M" and top[1] == "$$" and text.startswith("$$", i):
                stack.pop()
                token = "$$"
            elif mode() == "T":
                token = "$$" if text.startswith("$$", i) else "$"
                stack.append(["M", token])
            else:  # stray $ inside environment math; keep it
                token = "$"
            out.append(token)
            i += len(token)
            continue

        if ch in _OPS:
            cmd = _OPS[ch]
            out.append(cmd + " " if mode() == "M" else "$" + cmd + "$")
            changes += 1
            i += 1
            continue

        out.append(ch)
        i += 1
    return "".join(out), changes


# ---------------------------------------------------------------------------
# symbol-longtable
# ---------------------------------------------------------------------------
# A symbol-description section title, not any title that happens to contain 符号:
# 「符号说明」「模型假设与符号说明」「主要符号」「Nomenclature」count;
# 「基于符号距离函数的……」「符号表示下的……」do not.
_SYMBOL_TITLE_RE = re.compile(
    r"(?:符号|记号)\s*(?:说明|约定|定义|一览|列表|含义|注释|对照|及其?说明|与说明|表(?!示|征|达))"
    r"|主要符号|常用符号|[Nn]omenclature|[Nn]otations?\b|[Ss]ymbols?\b"
)
_SECTION_RE = re.compile(r"\\section\*?\s*\{")
_TABLE_ENV_RE = re.compile(r"\\begin\{table\}(?:\[[^\]]*\])?(.*?)\\end\{table\}", re.DOTALL)
_PAGE_CTRL_LINE_RE = re.compile(
    r"^[ \t]*(?:\\clearpage|\\needspace\{[^}]*baselineskip\}|\\nopagebreak(?:\[\d\])?)[ \t]*\n?",
    re.MULTILINE,
)


def _braced(text: str, open_idx: int) -> int:
    """Index just past the brace group that starts at ``open_idx`` ('{'), or -1."""
    depth = 0
    i = open_idx
    while i < len(text):
        c = text[i]
        if c == "\\":
            i += 2
            continue
        if c == "{":
            depth += 1
        elif c == "}":
            depth -= 1
            if depth == 0:
                return i + 1
        i += 1
    return -1


def _section_titles(text: str):
    """Yield (start_of_section_command, title_text)."""
    for m in _SECTION_RE.finditer(text):
        end = _braced(text, m.end() - 1)
        if end < 0:
            continue
        yield m.start(), text[m.end():end - 1]


_PAGE_CTRL_ONLY_RE = re.compile(
    r"^[ \t]*(?:\\clearpage|\\newpage|\\needspace\{[^}]*\}|\\nopagebreak(?:\[\d\])?)?[ \t]*$"
)


def _extend_back_over_page_controls(text: str, start: int) -> int:
    """Include blank / page-control lines right before a section (e.g. a \\clearpage)."""
    pos = text.rfind("\n", 0, start) + 1
    if text[pos:start].strip():
        return start
    while pos > 0:
        prev_start = text.rfind("\n", 0, pos - 1) + 1
        line = text[prev_start:pos - 1]
        if not _PAGE_CTRL_ONLY_RE.match(line):
            break
        pos = prev_start
    return pos


def symbol_regions(text: str, by_filename: bool) -> list[tuple[int, int]]:
    if by_filename:
        return [(0, len(text))]
    sections = list(_section_titles(text))
    regions = []
    for idx, (start, title) in enumerate(sections):
        if _SYMBOL_TITLE_RE.search(title):
            end = sections[idx + 1][0] if idx + 1 < len(sections) else len(text)
            begin = _extend_back_over_page_controls(text, start)
            if regions and begin < regions[-1][1]:
                begin = regions[-1][1]
            regions.append((begin, end))
    return regions


def _extract_caption_line(inner: str):
    """Find the table's own \\caption{...} (balanced braces) plus an optional \\label."""
    m = re.search(r"\\caption\s*\{", inner)
    if not m:
        return None
    end = _braced(inner, m.end() - 1)
    if end < 0:
        return None
    lab = re.match(r"[ \t]*\\label\{[^}]*\}", inner[end:])
    if lab:
        end += lab.end()
    line_start = inner.rfind("\n", 0, m.start()) + 1
    line_end = inner.find("\n", end)
    line_end = len(inner) if line_end < 0 else line_end + 1
    # Only lift a caption that sits on its own line; otherwise keep the block as is.
    if inner[line_start:m.start()].strip() or inner[end:line_end].strip():
        return None
    return line_start, line_end, inner[m.start():end].strip()


def convert_table_env(block_inner: str) -> str | None:
    """Turn the inside of a table environment into a longtable, or None if not applicable."""
    if "\\begin{tabular}" not in block_inner or block_inner.count("\\begin{tabular}") != 1:
        return None
    # longtable cannot live inside a box; leave scaled tables alone.
    if re.search(r"\\(?:resizebox|scalebox|adjustbox)\b", block_inner):
        return None
    inner = re.sub(r"^[ \t]*\\centering[ \t]*\n?", "", block_inner, flags=re.MULTILINE)
    cap = _extract_caption_line(inner)
    caption = ""
    if cap:
        start, end, caption = cap
        inner = inner[:start] + inner[end:]
    inner = inner.replace("\\begin{tabular}", "\\begin{longtable}")
    inner = inner.replace("\\end{tabular}", "\\end{longtable}")
    if caption:
        line = caption + r" \\"
        new, k = re.subn(r"(^[ \t]*\\toprule)", lambda mm: line + "\n" + mm.group(1),
                         inner, count=1, flags=re.MULTILINE)
        if k == 0:
            m = re.search(r"\\begin\{longtable\}", new)
            spec_end = _braced(new, m.end()) if m and new[m.end():m.end() + 1] == "{" else -1
            if spec_end < 0:
                return None
            new = new[:spec_end] + "\n" + line + new[spec_end:]
        inner = new
    return inner.strip("\n") + "\n"


def convert_symbol_tables(text: str, by_filename: bool) -> tuple[str, int]:
    regions = symbol_regions(text, by_filename)
    if not regions:
        return text, 0
    converted = 0
    pieces = []
    last = 0
    for r_start, r_end in regions:
        pieces.append(text[last:r_start])
        region = text[r_start:r_end]
        region = _PAGE_CTRL_LINE_RE.sub("", region)

        def repl(m):
            nonlocal converted
            new_inner = convert_table_env(m.group(1))
            if new_inner is None:
                return m.group(0)
            converted += 1
            return new_inner

        region = _TABLE_ENV_RE.sub(repl, region)
        pieces.append(region)
        last = r_end
    pieces.append(text[last:])
    return "".join(pieces), converted


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------
def _read(path: str) -> str:
    with open(path, "r", encoding="utf-8") as fh:
        return fh.read()


def _write(path: str, content: str) -> None:
    tmp = path + ".tmp_texfix"
    with open(tmp, "w", encoding="utf-8", newline="") as fh:
        fh.write(content)
    os.replace(tmp, path)


def main(argv: list[str]) -> int:
    if len(argv) < 2:
        print(__doc__)
        return 2
    cmd, files = argv[0], argv[1:]
    try:
        if cmd == "unicode-ops":
            results = []
            for path in files:
                if not os.path.isfile(path):
                    continue
                original = _read(path)
                new, n = convert_unicode_ops(original)
                if n:
                    results.append((path, new, n))
            for path, new, n in results:
                _write(path, new)
                print("  %s: %d 个 Unicode 运算符 → LaTeX" % (os.path.basename(path), n))
            return 0
        if cmd == "symbol-longtable":
            path = files[0]
            original = _read(path)
            by_name = "symbol" in os.path.basename(path).lower()
            new, n = convert_symbol_tables(original, by_name)
            if n or new != original:
                _write(path, new)
            print(n)
            return 0
    except Exception as exc:  # leave the paper untouched
        print("  ⚠ tex_compile_fixes %s 失败，未改动文件：%s: %s" % (cmd, type(exc).__name__, exc))
        return 1
    print("unknown command: %s" % cmd)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

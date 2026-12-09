# -*- coding: utf-8 -*-
"""md_math_normalize.py — 导出 Word 前把 Markdown 里的公式写法规范成导出脚本认得的样子。

软著（copyright-build）和专利（patent-build）两个导出脚本共用这一份，规则与前端预览
（MarkdownViewer.normalizeDisplayMathFences / convertBlockMathTags）一致：预览里看着正常
的写法，导出成 Word 也必须正常，不能出现"检查点里是公式、Word 里是源码"。

处理的写法（代码块里的内容一律不动）：
- 单行块公式 ``$$ x $$``、``\\[ x \\]``，以及带编号 ``$$ x $$ (1)``；
- 开头或结尾和公式写在同一行：``$$x`` …… ``y$$``、``\\[x`` …… ``y \\]``；
- 结尾行带编号或尾巴：``\\] (1)``、``$$ (1)``、``x \\] 其中 x 为……``；
- 公式块没写结尾：遇到空行或标题就在那里补上结尾（LaTeX 公式里本来就不能有空行）；
- 句子中间的 ``$$x$$``、``\\[x\\]`` 改成行内公式 ``\\(x\\)``；
- 没写定界符、单独成行的 ``\\begin{align}`` 等公式环境，补上 ``$$``；
- 加粗里含公式 ``**文字 \\(x\\) 文字**``：拆成 ``**文字** \\(x\\) **文字**``，加粗和公式都保留。

输出里所有块公式都是"``$$`` 独占一行 → 公式 → ``$$`` 独占一行"，编号写成 ``\\tag{N}``。
返回 (新文本, 修正说明列表)，说明写进导出报告，便于用户知道哪里被自动修过。
"""
from __future__ import annotations

import re

__all__ = [
    "normalize_markdown_math",
    "split_bold_around_math",
    "cn_quotes",
    "INLINE_DOLLAR_RE",
    "INLINE_PAREN_RE",
    "inline_math_spans",
]

# 行内 $…$：开头 $ 后不能是空白，结尾 $ 前不能是空白、后面不能紧跟数字（pandoc 的规则）。
# 这样"价格 $5 和 $10"这类金额不会被当成公式。
INLINE_DOLLAR_RE = re.compile(r"(?<![\\$])\$(?![\s$])((?:\\.|[^$\n\\])*?(?:\\.|[^\s$\\]))\$(?![\d$])")
INLINE_PAREN_RE = re.compile(r"\\\(((?:\\.|[^\\\n])+?)\\\)")

_FENCE_RE = re.compile(r"^\s*(```|~~~)")
_HEADING_RE = re.compile(r"^\s{0,3}#{1,6}\s")
_TAG_TAIL_RE = re.compile(r"^[\(（]\s*([0-9A-Za-z][0-9A-Za-z.\-]*)\s*[\)）]$")
_MATH_ENVS = (
    "align", "aligned", "equation", "gather", "gathered", "multline", "eqnarray",
    "alignat", "flalign", "split", "cases", "subequations",
)
_BARE_ENV_RE = re.compile(r"^\s*\\begin\{(" + "|".join(_MATH_ENVS) + r")(\*?)\}")
_INLINE_CODE_RE = re.compile(r"`[^`\n]+`")
_BOLD_RE = re.compile(r"\*\*([^*\n]+?)\*\*")


def _mask_inline_code(line: str) -> str:
    """把行内代码换成同长度的占位，找定界符时不受代码里的 $$ 影响。"""
    return _INLINE_CODE_RE.sub(lambda m: "\x00" * len(m.group(0)), line)


def inline_math_spans(text: str) -> list[tuple[int, int]]:
    """文本里所有行内公式（\\(…\\) 与合规的 $…$）的位置。"""
    spans: list[tuple[int, int]] = []
    masked = _mask_inline_code(text)
    for m in INLINE_PAREN_RE.finditer(masked):
        spans.append((m.start(), m.end()))
    for m in INLINE_DOLLAR_RE.finditer(masked):
        if not any(s < m.end() and m.start() < e for s, e in spans):
            spans.append((m.start(), m.end()))
    return sorted(spans)


def split_bold_around_math(line: str) -> str:
    """``**文字 \\(x\\) 文字**`` → ``**文字** \\(x\\) **文字**``：加粗段里的公式移到加粗外面。

    导出脚本按"加粗"和"公式"两种记号切分一行，两者重叠时以前会放弃加粗、把 ``**`` 原样印出来。
    """
    if "**" not in line:
        return line

    def repl(match: re.Match) -> str:
        inner = match.group(1)
        spans = inline_math_spans(inner)
        if not spans:
            return match.group(0)
        pieces: list[str] = []
        pos = 0
        for start, end in spans:
            text = inner[pos:start]
            if text.strip():
                lead = text[: len(text) - len(text.lstrip())]
                trail = text[len(text.rstrip()):]
                pieces.append(f"{lead}**{text.strip()}**{trail}")
            else:
                pieces.append(text)
            pieces.append(inner[start:end])
            pos = end
        tail = inner[pos:]
        if tail.strip():
            lead = tail[: len(tail) - len(tail.lstrip())]
            trail = tail[len(tail.rstrip()):]
            pieces.append(f"{lead}**{tail.strip()}**{trail}")
        else:
            pieces.append(tail)
        return "".join(pieces)

    return _BOLD_RE.sub(repl, line)


_CJK_RE = re.compile(r"[㐀-鿿豈-﫿　-〿＀-￯]")
_QUOTE_PAIR_RE = re.compile(r'"([^"\n]{1,120})"')
_HTML_TAG_RE = re.compile(r"<[^<>\n]+>")
_LINK_TARGET_RE = re.compile(r"\]\([^)\n]*\)")


def cn_quotes(md: str) -> str:
    """中文正文里成对的英文直引号 ``"…"`` 换成中文引号 ``“…”``。

    10-11 真跑：交底书、操作手册满篇 ``"保底"``，Word/PDF 里是直引号。只换引号里或紧挨着引号是中文的；
    代码块、块公式、行内代码、行内公式、HTML 标签/注释、链接地址里的引号不动。幂等。
    """
    if '"' not in md:
        return md
    out: list[str] = []
    in_fence = False
    fence_mark = ""
    in_math = False
    for raw in md.splitlines(keepends=True):
        stripped = raw.strip()
        fm = _FENCE_RE.match(raw)
        if in_fence:
            in_fence = not (fm and stripped.startswith(fence_mark))
            out.append(raw)
            continue
        if fm:
            in_fence, fence_mark = True, fm.group(1)
            out.append(raw)
            continue
        if stripped == "$$":
            in_math = not in_math
            out.append(raw)
            continue
        if stripped in ("\\[", "\\]"):
            in_math = stripped == "\\["
            out.append(raw)
            continue
        if in_math or '"' not in raw or stripped.startswith("<!--"):
            out.append(raw)
            continue
        masked = list(raw)
        protected = [(m.start(), m.end()) for rx in (_INLINE_CODE_RE, _HTML_TAG_RE, _LINK_TARGET_RE)
                     for m in rx.finditer(raw)] + inline_math_spans(raw)
        for start, end in protected:
            masked[start:end] = "\x00" * (end - start)
        line = list(raw)
        for m in reversed(list(_QUOTE_PAIR_RE.finditer("".join(masked)))):
            start, end = m.span()
            before = raw[start - 1] if start else ""
            after = raw[end] if end < len(raw) else ""
            if _CJK_RE.search(m.group(1)) or _CJK_RE.match(before or " ") or _CJK_RE.match(after or " "):
                line[start] = "“"
                line[end - 1] = "”"
        out.append("".join(line))
    return "".join(out)


def _with_tag(latex: str, tag: str | None) -> str:
    latex = latex.rstrip()
    if not tag or "\\tag" in latex:
        return latex
    return f"{latex} \\tag{{{tag}}}"


def _tag_from_tail(tail: str) -> tuple[str | None, str]:
    """结尾定界符后面的尾巴：是编号就返回 (编号, "")，否则返回 (None, 尾巴原文)。"""
    tail = tail.strip()
    if not tail:
        return None, ""
    m = _TAG_TAIL_RE.match(tail)
    if m:
        return m.group(1), ""
    return None, tail


def _find_closer(masked: str) -> tuple[int, int] | None:
    """一行里第一个块公式结尾定界符（$$ 或 \\]）的位置。"""
    hits = []
    i = masked.find("$$")
    if i >= 0:
        hits.append((i, i + 2))
    j = masked.find("\\]")
    if j >= 0:
        hits.append((j, j + 2))
    return min(hits) if hits else None


def _midline_display_to_inline(line: str) -> tuple[str, bool]:
    """句子中间（前后都有正文）的 $$x$$ / \\[x\\] 改成行内公式 \\(x\\)。"""
    changed = False

    def repl(match: re.Match) -> str:
        nonlocal changed
        body = match.group(1) or match.group(2) or ""
        if not body.strip():
            return match.group(0)
        changed = True
        return "\\(" + body.strip() + "\\)"

    masked = _mask_inline_code(line)
    if not re.search(r"\$\$[^$\n]+?\$\$|\\\[[^\n]+?\\\]", masked):
        return line, False
    # 只换掉不在行内代码里的那些（按位置回填）
    out = []
    pos = 0
    for m in re.finditer(r"\$\$([^$\n]+?)\$\$|\\\[([^\n]+?)\\\]", masked):
        out.append(line[pos:m.start()])
        real = line[m.start():m.end()]
        out.append(re.sub(r"^\$\$([^$\n]+?)\$\$$|^\\\[([^\n]+?)\\\]$", repl, real))
        pos = m.end()
    out.append(line[pos:])
    return "".join(out), changed


def normalize_markdown_math(md: str) -> tuple[str, list[str]]:
    """把块公式写法规范成"$$ 独占一行"的形式。返回 (新文本, 修正说明)。幂等。"""
    if not md:
        return md or "", []
    lines = md.splitlines()
    out: list[str] = []
    notes: list[str] = []
    in_fence = False
    fence_mark = ""
    block: list[str] | None = None   # 正在收集的块公式内容
    block_start = 0
    block_env: str | None = None     # 没写定界符的 \begin{…} 环境名

    def open_block_blank() -> None:
        if out and out[-1].strip() != "":
            out.append("")

    def emit_block(content: list[str], tag: str | None = None) -> None:
        body = [ln for ln in content]
        while body and not body[-1].strip():
            body.pop()
        while body and not body[0].strip():
            body.pop(0)
        if not body:
            return
        body[-1] = _with_tag(body[-1], tag)
        open_block_blank()
        out.append("$$")
        out.extend(body)
        out.append("$$")
        out.append("")

    def close_block(tag: str | None = None) -> None:
        nonlocal block, block_env
        content = block or []
        block = None
        block_env = None
        emit_block(content, tag)

    i = 0
    n = len(lines)
    while i < n:
        raw = lines[i]
        line_no = i + 1
        i += 1
        stripped = raw.strip()

        # ---- 围栏代码块：原样输出 ----
        if block is None:
            fm = _FENCE_RE.match(raw)
            if in_fence:
                out.append(raw)
                if fm and stripped.startswith(fence_mark):
                    in_fence = False
                continue
            if fm:
                in_fence = True
                fence_mark = fm.group(1)
                out.append(raw)
                continue

        masked = _mask_inline_code(stripped)

        # ---- 块公式内部 ----
        if block is not None:
            if block_env is not None:
                block.append(raw)
                if re.search(r"\\end\{" + re.escape(block_env) + r"\*?\}", stripped):
                    close_block()
                continue
            if not stripped:
                if not any(ln.strip() for ln in block):
                    continue        # 开头定界符后紧跟的空行：跳过
                nxt = next((lines[k].strip() for k in range(i, n) if lines[k].strip()), "")
                nxt_masked = _mask_inline_code(nxt)
                if (nxt_masked.startswith(("$$", "\\]"))
                        or nxt_masked.endswith(("$$", "\\]"))):
                    continue        # 空行后面就是结尾：只是多空了一行
                # LaTeX 公式里不能有空行：这里就是公式结尾（作者漏写了结尾定界符）
                notes.append(f"第 {block_start} 行开始的块公式没有结尾，已在第 {line_no} 行的空行处补上")
                close_block()
                out.append("")
                continue
            if _HEADING_RE.match(raw):
                notes.append(f"第 {block_start} 行开始的块公式没有结尾，已在第 {line_no} 行的标题前补上")
                close_block()
                i -= 1          # 标题按块外重新处理
                continue
            hit = _find_closer(masked)
            if hit is not None:
                start, end = hit
                before = stripped[:start].rstrip()
                tag, tail = _tag_from_tail(stripped[end:])
                if before:
                    block.append(before)
                close_block(tag)
                if tail:
                    notes.append(f"第 {line_no} 行公式结尾后面的文字已另起一段")
                    lines.insert(i, tail)
                    n += 1
                continue
            block.append(raw)
            continue

        # ---- 块外 ----
        if not stripped:
            out.append(raw)
            continue

        # 单独一行的 \begin{align} 等（没写 $$ / \[）：补定界符
        env = _BARE_ENV_RE.match(stripped)
        if env and "$" not in masked and "\\[" not in masked and "\\(" not in masked:
            block = [raw]
            block_start = line_no
            block_env = env.group(1)
            notes.append(f"第 {line_no} 行的 \\begin{{{block_env}}} 没写公式定界符，已按块公式处理")
            if re.search(r"\\end\{" + re.escape(block_env) + r"\*?\}", stripped):
                close_block()
            continue

        # 块外单独出现的"结尾 + 编号"（`$$ (1)`、`\] (1)`）：不是开头，不能进块吞后文
        if re.fullmatch(r"(\$\$|\\\])\s*[\(（]\s*[0-9A-Za-z][0-9A-Za-z.\-]*\s*[\)）]", masked):
            notes.append(f"第 {line_no} 行多余的公式结尾符已去掉")
            continue

        opener = None
        if masked.startswith("$$"):
            opener = "$$"
        elif masked.startswith("\\["):
            opener = "\\["
        if opener is not None:
            rest = stripped[2:]
            rest_masked = masked[2:]
            hit = _find_closer(rest_masked)
            if hit is not None:
                start, end = hit
                content = rest[:start].strip()
                tag, tail = _tag_from_tail(rest[end:])
                if content:
                    emit_block([content], tag)
                    if tail:
                        notes.append(f"第 {line_no} 行公式后面的文字已另起一段")
                        lines.insert(i, tail)
                        n += 1
                    continue
                # "$$$$" 之类空公式：原样
                out.append(raw)
                continue
            # 只有开头：进入块
            block = []
            block_start = line_no
            if rest.strip():
                tag, _ = _tag_from_tail(rest)
                if tag is None:
                    block.append(rest.strip())
            continue

        # 没有开头却单独出现的结尾（多半是上一个公式已经被当作单行处理）：丢掉，免得原样印出
        if masked in ("$$", "\\]"):
            notes.append(f"第 {line_no} 行多余的公式结尾符已去掉")
            continue

        new_line, changed = _midline_display_to_inline(raw)
        if changed:
            notes.append(f"第 {line_no} 行句子中间的块公式已按行内公式处理")
        out.append(split_bold_around_math(new_line))

    if block is not None:
        notes.append(f"第 {block_start} 行开始的块公式直到文末都没有结尾，已在文末补上")
        close_block()

    text = "\n".join(out)
    text = re.sub(r"\n{3,}", "\n\n", text)
    if md.endswith("\n") and not text.endswith("\n"):
        text += "\n"
    return text, notes


if __name__ == "__main__":  # pragma: no cover - 手工排查用
    import sys
    data = sys.stdin.read()
    new, msgs = normalize_markdown_math(data)
    sys.stdout.write(new)
    for msg in msgs:
        sys.stderr.write(msg + "\n")

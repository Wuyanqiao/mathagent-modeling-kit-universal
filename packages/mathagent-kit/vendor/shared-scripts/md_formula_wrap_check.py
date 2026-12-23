#!/usr/bin/env python3
r"""Markdown 里的裸 LaTeX 命令检查（缺 $$ / $ 包围）。

用法：python _utils/md_formula_wrap_check.py MODELING_REPORT.md
      python _utils/md_formula_wrap_check.py paper/main.md
退出码：0 = 通过；1 = 发现裸 LaTeX（逐行列出行号）；2 = 文件读不了。

⛔ 这段检查原来写在技能说明里，靠模型用 heredoc（python - <<'PY'）现场跑。本机 Bash 工具会把
   成对的反斜杠吃成一个：正则 r'\\(tag|...)' 变成 r'\(tag|...)'，括号不配对，脚本一跑就报错
   （09-30 国赛实跑建模步为此折腾 6 轮）。做成文件后不再经过 heredoc，正则原样生效。
"""
from __future__ import annotations

import re
import sys

# 公式里常见、正文里不该裸露的 LaTeX 命令（与 docx-format-check Check E2 同一张表）
BARE_LATEX = re.compile(
    r"\\(tag|sqrt|hat|frac|tfrac|dot|ddot|begin\{(?:aligned|cases|bmatrix|pmatrix|equation)|cdot|pm|mp|in"
    r"|exists|forall|big|cap|cup|vec|widehat|widetilde|left|right|sum|prod|int|partial|nabla|infty"
    r"|leq|geq|neq|approx)\b"
)


def _blank(match: re.Match) -> str:
    # ⛔ 移除多行结构时保住行号：整段删掉会让后面报出的行号全部前移
    return "\n" * match.group(0).count("\n")


def bare_latex_lines(text: str) -> list[tuple[int, str]]:
    """返回 (行号, 行内容) —— 去掉代码块、行内代码、$$…$$ 与 $…$ 之后仍含 LaTeX 命令的行。"""
    cleaned = re.sub(r"```[\s\S]*?```", _blank, text.replace("\r\n", "\n"))
    cleaned = re.sub(r"`[^`\n]+`", "", cleaned)
    cleaned = re.sub(r"\$\$[\s\S]*?\$\$", _blank, cleaned)
    cleaned = re.sub(r"\$[^\n$]+\$", "", cleaned)
    return [(number, line.strip()[:90]) for number, line in enumerate(cleaned.split("\n"), 1)
            if BARE_LATEX.search(line)]


def main(argv: list[str] | None = None) -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # Windows 控制台默认 GBK
    except (AttributeError, ValueError):
        pass
    args = list(sys.argv[1:] if argv is None else argv)
    if len(args) != 1:
        print("用法：python md_formula_wrap_check.py <Markdown 文件>")
        return 2
    try:
        with open(args[0], encoding="utf-8") as handle:
            text = handle.read()
    except OSError as exc:
        print(f"❌ 读不了 {args[0]}：{exc}")
        return 2
    bad = bare_latex_lines(text)
    if bad:
        print(f"❌ 发现 {len(bad)} 处裸 LaTeX（缺 $$ 包围）：")
        for number, line in bad[:15]:
            print(f"  L{number}: {line}")
        return 1
    print("✓ 公式包围检查通过")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

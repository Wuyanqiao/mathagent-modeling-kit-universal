# -*- coding: utf-8 -*-
r"""论文版式判断：单栏还是双栏、栏宽多少。

编译清理脚本（compile_utils.sh 的长表转换、图宽改写、TikZ 包装）、图 PDF 终检
（figure_pdf_quality_check.py）、画图工具（plot_utils.py）共用这一份，判断只写一次。

双栏的判据（只看文档类选项和正文，不看导言区：期刊模板的双栏保护段里就有 \twocolumn，
单栏期刊稿不能因此被当成双栏）：
  - \documentclass 的选项里有 twocolumn；
  - 正文里用了 \twocolumn；
  - 默认双栏的文档类：IEEEtran（没写 onecolumn）、cas-dc、elsarticle 的 5p（没写 onecolumn）、
    acmart 的 sigconf/sigplan/siggraph/sigchi/sigchi-a/acmtog；
  - 用了 icml 的类或宏包。
图步在写作步之前，那时 paper/main.tex 往往还没有，就看工作区 CLAUDE.md 里后台写的栏数设定。

栏宽：优先读 main.log 里模板打印的 ``* \columnwidth=...pt``（内置双栏模板在 \AtBeginDocument
里打印），没有就按 (版心宽 - 栏间距 10pt) / 2 估算。

用法（给 shell 脚本）：
  python tex_layout.py is-twocolumn paper/main.tex      → 打印 1 或 0
  python tex_layout.py fig-unit paper/                  → 打印 linewidth（双栏）或 textwidth（单栏）
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

PT_PER_IN = 72.27
DEFAULT_COLUMNSEP_PT = 10.0

_COMMENT_RE = re.compile(r"(?m)(?<!\\)%.*$")
_DOCCLASS_RE = re.compile(r"\\documentclass\s*(?:\[([^\]]*)\])?\s*\{([^}]*)\}")
_ICML_PKG_RE = re.compile(r"\\usepackage\s*(?:\[[^\]]*\])?\{icml\d*\}")
_BODY_TWOCOL_RE = re.compile(r"\\twocolumn(?![A-Za-z@])")
_ACMART_TWOCOL = {"sigconf", "sigplan", "siggraph", "sigchi", "sigchi-a", "acmtog"}
_LOG_DIM_RE = re.compile(r"\*\s*\\(textwidth|columnwidth|columnsep)\s*=\s*([0-9.]+)pt", re.I)
# 内置模板里双栏版式保护段定义的开关；有它，栏内浮动体里的 \textwidth 会按栏宽排
PROTECTION_MARK = r"\newif\ifmh@colfloat"


def strip_comments(source: str) -> str:
    return _COMMENT_RE.sub("", source or "")


def document_class(source: str) -> tuple[list[str], str]:
    """(文档类选项列表, 文档类名)；没有 \\documentclass 返回 ([], '')。"""
    match = _DOCCLASS_RE.search(strip_comments(source))
    if not match:
        return [], ""
    options = [item.strip() for item in (match.group(1) or "").split(",") if item.strip()]
    return options, match.group(2).strip()


def is_twocolumn(source: str) -> bool:
    """按主文件源码判断是不是双栏论文。"""
    text = strip_comments(source)
    options, cls = document_class(text)
    body = text.split("\\begin{document}", 1)[1] if "\\begin{document}" in text else ""
    if "twocolumn" in options or _BODY_TWOCOL_RE.search(body):
        return True
    if "onecolumn" in options:
        return False
    if cls == "IEEEtran" or cls == "cas-dc":
        return True
    if cls == "elsarticle" and "5p" in options:
        return True
    if cls == "acmart" and any(option in _ACMART_TWOCOL for option in options):
        return True
    return cls.startswith("icml") or bool(_ICML_PKG_RE.search(text))


def claude_md_twocolumn_hint(notes: str) -> bool | None:
    """从工作区 CLAUDE.md 判断栏数：明确双栏 True、明确单栏 False、看不出来 None。"""
    text = notes or ""
    if re.search(r"column_layout\s*=\s*double|栏数：双栏|MH_TWOCOLUMN\s*=\s*['\"]?1", text):
        return True
    if re.search(r"column_layout\s*=\s*single|栏数：单栏|MH_TWOCOLUMN\s*=\s*['\"]?0", text):
        return False
    if re.search(r"(?m)^-\s*TARGET_VENUE:\s*ICML\b", text):
        return True
    # 中文期刊模板默认双栏：没给栏数时按模板默认
    if re.search(r"(?m)^-\s*template:\s*paper_writing_zh\s*$", text) and re.search(
            r"(?m)^-\s*paper_type:\s*journal\s*$", text):
        return True
    return None


def layout_from_log(log_text: str) -> dict[str, float]:
    """main.log 里 ``* \\textwidth=...pt`` 这类行 → 英寸；只收合理范围内的值。"""
    values: dict[str, float] = {}
    for name, raw in _LOG_DIM_RE.findall(log_text or ""):
        try:
            inches = float(raw) / PT_PER_IN
        except ValueError:
            continue
        key = name.lower()
        if key == "columnsep" and 0.0 <= inches <= 2.0:
            values[key] = inches
        elif key != "columnsep" and 1.0 <= inches <= 20.0:
            values[key] = inches
    return values


def _read(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return ""


def user_template_layout(paper_dir: Path | None) -> dict | None:
    """用户上传的 LaTeX 模板试编译时量到的版式（工作区 .mh/user_template.json 的 layout 段，投稿格式库 1C）。

    没有上传模板、模板还不能用、或是 Word 模板时返回 None。
    """
    if paper_dir is None:
        return None
    try:
        data = json.loads((Path(paper_dir).parent / ".mh" / "user_template.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(data, dict) or data.get("kind") != "latex" or data.get("status") != "ready":
        return None
    layout = data.get("layout")
    return layout if isinstance(layout, dict) and layout.get("columns") in (1, 2) else None


def user_template_text_area(paper_dir: Path | None) -> tuple[float, float] | None:
    """用户模板实测的版心 (宽, 高)，英寸；量不到时 None。"""
    layout = user_template_layout(paper_dir) or {}
    try:
        width, height = float(layout.get("textwidth_in") or 0), float(layout.get("textheight_in") or 0)
    except (TypeError, ValueError):
        return None
    return (width, height) if 2.0 <= width <= 20.0 and 2.0 <= height <= 30.0 else None


def paper_layout(paper_dir: Path | None) -> dict:
    """当前论文的版式：{'twocolumn', 'protected', 'columnwidth_in', 'textwidth_in', 'source'}。

    columnwidth_in / textwidth_in 只在 main.log 里有实测值时给出，否则为 None
    （调用方按自己的版心宽，用 column_fraction 估算）。
    """
    result = {"twocolumn": False, "protected": False, "columnwidth_in": None,
              "textwidth_in": None, "source": "默认单栏"}
    if paper_dir is None:
        return result
    paper_dir = Path(paper_dir)
    main = _read(paper_dir / "main.tex")
    if main.strip():
        result["twocolumn"] = is_twocolumn(main)
        result["protected"] = PROTECTION_MARK in main
        result["source"] = "paper/main.tex"
    else:
        hint = claude_md_twocolumn_hint(_read(paper_dir.parent / "CLAUDE.md"))
        if hint is not None:
            result["twocolumn"] = hint
            result["source"] = "工作区 CLAUDE.md 的栏数设定"
    template = user_template_layout(paper_dir)
    if template:
        # 用户上传的模板：栏数和栏宽以试编译实测为准（不认识的文档类按源码判断不出默认双栏）
        result["twocolumn"] = template["columns"] == 2
        result["source"] = "用户上传的模板（试编译实测）"
        if template.get("textwidth_in"):
            result["textwidth_in"] = template["textwidth_in"]
        if result["twocolumn"] and template.get("columnwidth_in"):
            result["columnwidth_in"] = template["columnwidth_in"]
    measured = layout_from_log(_read(paper_dir / "main.log"))
    if "textwidth" in measured:
        result["textwidth_in"] = measured["textwidth"]
    if result["twocolumn"] and "columnwidth" in measured:
        result["columnwidth_in"] = measured["columnwidth"]
    return result


def column_fraction(layout: dict, textwidth_in: float) -> float:
    """栏宽占版心宽的比例；单栏为 1。"""
    if not layout.get("twocolumn") or not textwidth_in or textwidth_in <= 0:
        return 1.0
    column = layout.get("columnwidth_in")
    if column and 0 < column < textwidth_in:
        return column / textwidth_in
    estimate = (textwidth_in - DEFAULT_COLUMNSEP_PT / PT_PER_IN) / 2.0
    return max(0.3, min(0.5, estimate / textwidth_in))


def _main(argv: list[str]) -> int:
    if len(argv) >= 2 and argv[0] == "is-twocolumn":
        print(1 if is_twocolumn(_read(Path(argv[1]))) else 0)
        return 0
    if len(argv) >= 2 and argv[0] == "fig-unit":
        print("linewidth" if paper_layout(Path(argv[1]))["twocolumn"] else "textwidth")
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(_main(sys.argv[1:]))

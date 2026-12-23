# -*- coding: utf-8 -*-
"""
omml_helper.py — 复用竞赛 Node 公式链，把 LaTeX 转成 Word 可编辑的 OMML 矢量公式，
供软著 / 专利两个 Python 引擎调用（保持各自 md 解析结构不变，仅替换公式嵌入方式）。

对外接口：
  omml_available()                 -> bool     node 与 latex_to_omml.js 是否就绪
  render_omml_batch(items)         -> list      items=[(latex, display_bool), ...]，
                                                 返回等长 list，每项为 OMML XML str 或 None（失败）
  append_inline_omml(paragraph, omml_xml)             在段落行内追加一个公式
  add_display_omml(document, omml_xml, *, center=True) 追加一个独立(块级)居中公式段落

Node 不可用或转换失败时返回 None / False，调用方应自行降级（PNG / 原文）。
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

_M_NS = "http://schemas.openxmlformats.org/officeDocument/2006/math"

_CACHED_NODE: str | None = None
_CACHED_JS: Path | None = None
_PROBED = False


def _find_repo_root(start: Path) -> Path | None:
    cur = start.resolve()
    for _ in range(8):
        if (cur / "tools" / "docx-cn-engine" / "latex_to_omml.js").is_file():
            return cur
        if cur.parent == cur:
            break
        cur = cur.parent
    return None


def _probe() -> None:
    global _CACHED_NODE, _CACHED_JS, _PROBED
    if _PROBED:
        return
    _PROBED = True
    root = _find_repo_root(Path(__file__).parent)
    if root is None:
        return
    js = root / "tools" / "docx-cn-engine" / "latex_to_omml.js"
    if not js.is_file():
        return
    node_exe = None
    builtin = root / "desktop" / "runtime" / "node" / ("node.exe" if os.name == "nt" else "node")
    if builtin.is_file():
        node_exe = str(builtin)
    else:
        import shutil
        node_exe = shutil.which("node")
    if node_exe is None:
        return
    _CACHED_NODE = node_exe
    _CACHED_JS = js


def omml_available() -> bool:
    _probe()
    return _CACHED_NODE is not None and _CACHED_JS is not None


def render_omml_batch(items):
    """批量转换。items=[(latex, display), ...]；返回等长 OMML str / None。"""
    n = len(items)
    if n == 0:
        return []
    if not omml_available():
        return [None] * n
    payload = [{"latex": latex, "display": bool(display)} for latex, display in items]
    try:
        proc = subprocess.run(
            [_CACHED_NODE, str(_CACHED_JS)],
            input=json.dumps(payload),
            capture_output=True,
            text=True,
            encoding="utf-8",
            cwd=str(_CACHED_JS.parent),
            timeout=120,
        )
    except Exception as e:  # noqa: BLE001
        print(f"[omml_helper] 调用 Node 失败，降级：{e}", file=sys.stderr)
        return [None] * n
    if proc.returncode != 0:
        print(f"[omml_helper] Node 返回码 {proc.returncode}，降级；stderr={proc.stderr[:300]}", file=sys.stderr)
        return [None] * n
    try:
        data = json.loads(proc.stdout)
    except Exception as e:  # noqa: BLE001
        print(f"[omml_helper] 解析 Node 输出失败，降级：{e}", file=sys.stderr)
        return [None] * n
    if isinstance(data, dict) and data.get("error"):
        print(f"[omml_helper] Node 报错，降级：{str(data['error'])[:300]}", file=sys.stderr)
        return [None] * n
    if not isinstance(data, list) or len(data) != n:
        print("[omml_helper] Node 输出条数不匹配，降级", file=sys.stderr)
        return [None] * n
    out = []
    for r in data:
        if isinstance(r, dict) and r.get("ok") and r.get("omml"):
            out.append(r["omml"])
        else:
            out.append(None)
    # 批量转换偶发丢条（Node/temml 大批处理时个别短公式返回空），但逐条单独转 100% 成功。
    # 对 None 项各补一次单条重试，把 (0,1)/\mathbf{1}(\cdot) 这类救回。防死循环：仅整批未全废时重试。
    _miss = [i for i, v in enumerate(out) if v is None]
    if _miss and len(_miss) < n:
        for i in _miss:
            latex, display = items[i]
            try:
                proc2 = subprocess.run(
                    [_CACHED_NODE, str(_CACHED_JS)],
                    input=json.dumps([{"latex": latex, "display": bool(display)}]),
                    capture_output=True, text=True, encoding="utf-8",
                    cwd=str(_CACHED_JS.parent), timeout=60,
                )
                if proc2.returncode != 0:
                    continue
                d2 = json.loads(proc2.stdout)
                if isinstance(d2, list) and len(d2) == 1:
                    r2 = d2[0]
                    if isinstance(r2, dict) and r2.get("ok") and r2.get("omml"):
                        out[i] = r2["omml"]
            except Exception:  # noqa: BLE001
                continue
    return out


def _omath_element(omml_xml: str):
    """把裸 <m:oMath> 片段注入 xmlns:m 后 parse 成 lxml 元素。"""
    from docx.oxml import parse_xml
    frag = omml_xml.strip()
    if frag.startswith("<m:oMath>"):
        frag = frag.replace("<m:oMath>", f'<m:oMath xmlns:m="{_M_NS}">', 1)
    elif frag.startswith("<m:oMath "):
        frag = frag.replace("<m:oMath ", f'<m:oMath xmlns:m="{_M_NS}" ', 1)
    else:
        frag = f'<m:oMath xmlns:m="{_M_NS}">{frag}</m:oMath>'
    return parse_xml(frag)


def append_inline_omml(paragraph, omml_xml: str) -> bool:
    """在段落末尾行内插入公式。成功返回 True。"""
    try:
        paragraph._p.append(_omath_element(omml_xml))
        return True
    except Exception as e:  # noqa: BLE001
        print(f"[omml_helper] 行内 OMML 插入失败：{e}", file=sys.stderr)
        return False


def add_display_omml(document, omml_xml: str, *, center: bool = True) -> bool:
    """新建一个独立段落，居中放置块级公式。成功返回 True。"""
    try:
        from docx.enum.text import WD_ALIGN_PARAGRAPH
        p = document.add_paragraph()
        if center:
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p._p.append(_omath_element(omml_xml))
        return True
    except Exception as e:  # noqa: BLE001
        print(f"[omml_helper] 块级 OMML 插入失败：{e}", file=sys.stderr)
        return False

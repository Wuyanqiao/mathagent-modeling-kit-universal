#!/usr/bin/env python3
"""GPT Image 2 命令行工具 — 供 Claude skill 调用生成示意图/技术路线图/流程图。

用法:
  python _utils/gpt_image.py --check
  python _utils/gpt_image.py --prompt "..." --output figures/fig_xxx.png --lang zh
  python _utils/gpt_image.py --prompt "..." --output figures/fig_xxx.png --lang en --aspect-ratio 16:9

环境变量:
  GPT_IMAGE_API_KEY  — API Key（必须）
  MODEX_SIGNED_GATEWAY_CONFIG — 由父进程传入、经本工具验签的网关配置

退出码:
  0 = 成功（--check 模式：API Key 已配置；生成模式：图片已保存）
  1 = 失败（未配置 key / API 错误 / 网络错误）
  3 = 照线框重绘不可用（本机工具票据），没有发请求
  4 = 构图不合规（method 图非 multi_panel 却带字母面板，或本篇已用过同一构图族；第 4 版画法另查安全网和提示词自查），
      没有发请求、不算次数

输出 PNG 后自动转 PDF（LaTeX 需要 PDF 格式）。
"""
from __future__ import annotations

import argparse
import base64
import colorsys
import hashlib
import http.client
import json
import math
import os
import random
import re
import socket
import ssl
import sys
import time as _time
from io import BytesIO
from pathlib import Path
from urllib.parse import urlparse

_TOOLS_DIR = str(Path(__file__).resolve().parent)
if _TOOLS_DIR not in sys.path:
    sys.path.insert(0, _TOOLS_DIR)
from trusted_gateway_config import verified_tls_context

MAX_IMAGE_BYTES = 32 * 1024 * 1024
MAX_RESPONSE_BYTES = 48 * 1024 * 1024


def image_model_id(value: str | None = None) -> str:
    """Only legacy/absent settings use the default; invalid IDs never fall back."""
    value = os.environ.get("GPT_IMAGE_MODEL_ID", "gpt-image-2") if value is None else value
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._:/@+-]{0,199}", value):
        raise ValueError("生图模型 ID 无效，请重新选择模型")
    return value

# ============================================================
# 提示词模板（集中管理，方便修改替换）
# ============================================================

# 中文语言适配前缀（精简版——GPT Image 越简洁效果越好）
ZH_LANG_PREFIX = (
    "生成一张科研级别的学术论文插图。"
    "字体不要出现乱码，确保生成简体中文可适配。"
    "数学变量保持拉丁字母。\n\n"
)

# 英文语言适配前缀
EN_LANG_PREFIX = (
    "Generate a research-grade academic paper illustration. "
    "All text in English, clean sans-serif font.\n\n"
)

# 统一风格后缀（极简——只保留必要约束，让 GPT Image 自由发挥）
UNIFIED_STYLE_SUFFIX = (
    "\n\n图表上方不需要标题。白色背景，无水印无签名无装饰边框。"
    "配色自由搭配，丰富专业。4K分辨率。"
)

# 安全约束后缀（精简）
SAFETY_SUFFIX = (
    "\n不要生成真人面孔或肖像照片，需要人物时用抽象图标代替。"
)


def build_prompt(user_prompt: str, lang: str) -> str:
    """注入语言适配 + 统一风格 + 安全约束。Claude 只需写核心场景描述。"""
    if lang == "zh":
        prefix = ZH_LANG_PREFIX
    else:
        prefix = EN_LANG_PREFIX
    return prefix + user_prompt + UNIFIED_STYLE_SUFFIX + SAFETY_SUFFIX


# ============================================================
# 论文风格合同（--style paper-* / --spec）
# ============================================================
# 上面的 legacy 后缀写着"配色自由搭配，丰富专业"，同样内容会画出 3D 彩虹板、纹理、
# 写实物体，还自加二十来处文字。下面两份合同来自 2026-10-08 美赛 A 题实测：把风格写死成
# 论文矢量图，并只准写规格里列出的文字。legacy 调用方（编辑器等）行为不变。

PAPER_STYLE_ARCHITECTURE = (
    "STYLE: it must look like a figure drawn by a researcher in PowerPoint or Adobe Illustrator "
    "for a top-conference or top-journal paper (\"Figure 1: overview of our method\"), not like AI art.\n"
    "- Pure white background. Flat 2D vector graphics only.\n"
    "- Rounded rectangles with a small corner radius, thin 1-1.5 px dark-gray (#4A4A4A) outlines and very "
    "light flat fills. Related boxes sit inside a larger lightly tinted region with a bold region title.\n"
    "- Palette: muted blue #4C72B0, muted orange #DD8452, muted green #55A868, used only as pale tints for "
    "region fills and as thin accent lines; everything else black or gray.\n"
    "- Text: black, clean sans-serif (Helvetica or Arial style), consistent sizes, bold only for region and "
    "box titles; math set in italic serif like LaTeX. The smallest text must stay readable when the whole "
    "figure is printed 6.5 inches wide.\n"
    "- Arrows: straight and orthogonal (horizontal or vertical with right-angle bends), thin dark-gray lines "
    "with small solid triangular heads.\n"
    "- Everything aligned to a grid with consistent spacing and margins; generous whitespace; balanced and "
    "uncluttered.\n"
    "- Tiny inline glyphs only where the description asks for them: simple one-color line drawings. "
    "No other icons.\n"
)

PAPER_STYLE_SCHEMATIC = (
    "STYLE: a clean scientific schematic in the style of a Nature or Science paper figure, drawn as flat 2D "
    "vector art in Adobe Illustrator. It must not look like AI art or a storybook illustration.\n"
    "- Pure white background. Panels separated by whitespace, no panel borders; bold lowercase panel letters "
    "at each panel's top-left corner when there are several panels.\n"
    "- Objects are simplified geometric drawings: clean straight or smooth lines, flat light-gray fills "
    "(#E6E6E6) with dark-gray outlines (#4A4A4A); one or two muted accent colors (#DD8452, #4C72B0) only "
    "where the description asks for emphasis.\n"
    "- Thin lines (1-1.5 px), consistent stroke widths, small solid arrowheads.\n"
    "- Text: small black sans-serif labels (Helvetica or Arial style) with thin leader lines; math in italic "
    "serif like LaTeX. The smallest text must stay readable when the figure is printed 6.5 inches wide.\n"
    "- Schematic only: no axis ticks, no numbers that are not listed below, no data values, no grids.\n"
)

PAPER_AVOID = (
    "STRICTLY AVOID: hand-drawn, pencil, sketch, watercolor, paper or stone texture, photorealism, 3D, "
    "perspective, drop shadows, glow, gradients, neon colors, colormaps, charts with numeric axes or tick "
    "values, clip-art, emoji, cartoon people, decorative icons, a title at the top of the image, "
    "sentence-long captions, logos, signatures, watermarks, a frame around the whole image.\n"
)

PAPER_TEXT_RULE = (
    "TEXT RULES: the only text allowed in the image is the list below. Render each string exactly as "
    "written (same spelling, symbols and capitalization). Do not add any other words, numbers, units, "
    "axis labels, legends or numbering."
)

WIREFRAME_INSTRUCTION = (
    "The attached image is a rough wireframe made by the authors. Keep exactly the same layout, the same "
    "blocks in the same positions, the same arrows and the same text strings. Redraw it as a polished "
    "publication figure following the STYLE below; you may adjust spacing and alignment slightly, but do "
    "not move, add or remove any block, arrow or text."
)

PAPER_STYLE_3D_CLEAN_BASE = (
    "STYLE: a clean, high-precision 2.5D / 3D isometric scientific cutaway illustration suitable for a "
    "Nature, Science, or Cell mechanism graphical abstract.\n"
    "- Pure white background (#FFFFFF) with generous clean outer whitespace margins (12-15% empty white margin "
    "around all four sides reserved for external annotations and legends).\n"
    "- Clean, crisp architectural/scientific ink outlines (#2D3748, 1-1.5 px) with soft flat-shaded or gentle "
    "watercolor-like matte academic fills (muted sage greens, slate blues, warm soil ochres, soft grays); "
    "clean layered cross-section cutaway showing subsurface/internal structure clearly.\n"
    "- Soft, even top-left studio lighting with subtle depth separation, zero photorealistic glare or dark shadows.\n"
    "- Clean composition with uncluttered open areas above and beside key physical objects so external vector "
    "arrows and labels can be overlaid later.\n"
)

PAPER_AVOID_3D_CLEAN_BASE = (
    "STRICTLY FORBIDDEN (ZERO TEXT / ZERO ARROWS BASE LAYER): DO NOT draw ANY text, words, Chinese characters, "
    "English letters, numbers, digits, chemical formulas (such as CO2, CH4, N2O, NO3), equations, units, arrows, "
    "dashed lines, flow vectors, leader lines, callout boxes, text boxes, legends, titles, subtitles, captions, "
    "borders, frames, watermarks, or logos ANYWHERE in the image. Render ONLY the pure silent 3D physical/biological/"
    "engineering cutaway scene geometry on a pure white background.\n"
)

PAPER_STYLES = {
    "paper-architecture": PAPER_STYLE_ARCHITECTURE,
    "paper-schematic": PAPER_STYLE_SCHEMATIC,
    "paper-3d-clean-base": PAPER_STYLE_3D_CLEAN_BASE,
}
# method = 每问流程图、模型/算法原理图：版式由图规格的 grammar（版式库）定，造型由本篇 house style 定。
SPEC_KINDS = {"architecture": "paper-architecture", "schematic": "paper-schematic", "method": "paper-method"}

# 图规格可带 palette，让一篇论文的 AI 图跟随本篇的流程图风格族（美赛：A 暖棕 / B 靛蓝 / C 黑白），
# 不同论文的 AI 图因此不撞色。不带时用上面合同里的默认三色。
_ARCH_BOX_LINE = (
    "- Rounded rectangles with a small corner radius, thin 1-1.5 px dark-gray (#4A4A4A) outlines and very "
    "light flat fills. Related boxes sit inside a larger lightly tinted region with a bold region title.\n"
)
_ARCH_PALETTE_LINE = (
    "- Palette: muted blue #4C72B0, muted orange #DD8452, muted green #55A868, used only as pale tints for "
    "region fills and as thin accent lines; everything else black or gray.\n"
)
_SCHEMATIC_COLOR_LINE = (
    "- Objects are simplified geometric drawings: clean straight or smooth lines, flat light-gray fills "
    "(#E6E6E6) with dark-gray outlines (#4A4A4A); one or two muted accent colors (#DD8452, #4C72B0) only "
    "where the description asks for emphasis.\n"
)
_HEX_COLOR = re.compile(r"#[0-9A-Fa-f]{6}")


def _paper_style(kind: str, palette=None, *, v4: bool = False) -> str:
    """kind=architecture/schematic；palette=None（默认三色）/ "mono"（纯黑白）/ [强调色, 浅底…]。
    v4=True（第 4 版本篇的背景图）：不再写任何淡色，浅底一律中性浅灰 #F3F3F3。"""
    style = PAPER_STYLES[SPEC_KINDS[kind]]
    if palette is None:
        return style
    if palette == "mono":
        if kind == "architecture":
            return style.replace(_ARCH_BOX_LINE, (
                "- Rounded rectangles with a small corner radius, thin 1-1.5 px black outlines and white fills. "
                "Related boxes sit inside a larger region drawn with a thin black solid or dashed outline and a bold "
                "region title.\n")).replace(_ARCH_PALETTE_LINE, (
                "- Palette: black and white only. No color and no gray fills anywhere; separate regions with thin "
                "solid or dashed black outlines and whitespace; mark the single most important box with a slightly "
                "thicker black outline.\n"))
        return style.replace(_SCHEMATIC_COLOR_LINE, (
            "- Objects are simplified geometric drawings: clean straight or smooth lines, white or light-gray "
            "fills (#E6E6E6) with black outlines; emphasis only by line weight, dashed lines or hatching, never "
            "by color.\n"))
    accent, tints = palette[0], palette[1:]
    if v4:
        if kind == "architecture":
            return style.replace(_ARCH_BOX_LINE, (
                "- Rounded rectangles with a small corner radius, thin 1-1.5 px dark-gray (#4A4A4A) outlines and white "
                "fills. Related boxes sit inside a larger region drawn with a thin light-gray outline and a bold region "
                "title.\n")).replace(_ARCH_PALETTE_LINE, (
                f"- Palette: a single accent color {accent}, used only for thin accent lines, the arrowheads of the "
                "main flow and the outline of the one most important box; region fills are white or light gray "
                "#F3F3F3; everything else black or gray. No other colors.\n"))
        return style.replace(_SCHEMATIC_COLOR_LINE, (
            "- Objects are simplified geometric drawings: clean straight or smooth lines, flat light-gray fills "
            f"(#E6E6E6) with dark-gray outlines (#4A4A4A); the accent color {accent} (light gray fill: #F3F3F3) only "
            "where the description asks for emphasis. No other colors.\n"))
    tint_text = ", ".join(tints) if tints else f"very pale tints of {accent}"
    if kind == "architecture":
        return style.replace(_ARCH_PALETTE_LINE, (
            f"- Palette: a single accent color {accent}, used only for thin accent lines, the arrowheads of the "
            f"main flow and the outline of the one most important box; region fills are white or very pale tints "
            f"({tint_text}); everything else black or gray. No other colors.\n"))
    return style.replace(_SCHEMATIC_COLOR_LINE, (
        "- Objects are simplified geometric drawings: clean straight or smooth lines, flat light-gray fills "
        f"(#E6E6E6) with dark-gray outlines (#4A4A4A); the accent color {accent} (pale fill: {tint_text}) only "
        "where the description asks for emphasis. No other colors.\n"))

_MAX_SPEC_STRINGS = 80
_MAX_SPEC_STRING_LEN = 120
_MAX_SPEC_DESCRIPTION = 6000
_MAX_SPEC_RELATIONS = 12
_MAX_SPEC_RELATION_LEN = 200
# 带图请求（线框重绘、参考图）的粗上限 16 MiB：Key 模式直连上游用（画廊参考图、线框重绘，原样不变），和本机工具代理的通用
# 请求体上限（routers/cli_gateway._MAX_BODY）同值。本机代理的带图路由 images/edits 收得更少：单张 PNG ≤ 4 MiB
# （_REF_MAX_SENT_BYTES）、整个请求体 ≤ 8 MiB（_LOCAL_EDITS_MAX_BODY），用票据（mxtp_/mxcp_）发之前就按它们核，超了不发、
# 改发只用文字（11-01：以前这里只写“与本机工具代理的请求体上限一致”，没说带图路由更严）
_MAX_REFERENCE_BYTES = 16 * 1024 * 1024
# 中文图（规格写 "lang": "zh"，10-30 对话 / 画廊的规格生图）：汉字一笔一画地画、看图核对逐字比，小字比英文更容易写错，
# 条数、每条字数都比英文（规程最多 35 条、每条 ≤8 个词）收紧。不写 lang 的规格（美赛）不受影响。
_ZH_MAX_SPEC_STRINGS = 24
_ZH_MAX_STRING_HAN = 10          # 每条最多 10 个汉字（建议 8 个以内）；公式、拉丁字母不算
_ZH_MAX_STRING_LEN = 40
_HAN_CHAR = re.compile(r"[㐀-䶿一-鿿豈-﫿]")


class EditsUnavailable(Exception):
    """带图请求（images/edits）这次不能用：没发出去，或者发出去被明确拒（404/405/413/415，没计价）。
    10-31 起本机工具票据也能发 edits（后端本机代理放行）；命令行线框重绘遇到它退出码 3，规格图的顶刊参考图改发文字版。"""
    # 规格图改发文字版时账本 ref.fallback 记的原因代码（REF_WHY_ZH）
    why = "ticket"


class LayoutRefProblem(ValueError):
    """规格的 layout_ref（AI 用 _utils/ref_pick.py 从参考图库挑的构图参考，11-16）写得不对。和构图问题一样是“规格要改”：
    命令行打印 COMPOSITION:、退出码 4（没发请求、不花钱），规程照提示改了再跑（11-16 复查：以前打 ERROR、退出码 1，
    规程当生图失败登记 GEN_FAIL，整张图退回软件画）。是 ValueError 的子类：后端照旧当“规格不对”说。"""


class _LocalEditsTooLarge(EditsUnavailable):
    """用票据发带图请求之前本机先核出来：参考图或整个请求体超过本机代理收的上限（4 MiB / 8 MiB，11-01）。没发、没花钱；
    账本记 local_check，和以前发过去被代理回 413 时一样（不算生图服务不接带图请求，不触发 24 小时不带图）。"""
    why = "local_check"


def parse_aspect(value) -> float | None:
    """'2:1' → 2.0；只接受 GPT Image 支持的 1:3–3:1 范围，其余返回 None。"""
    m = re.fullmatch(r"\s*(\d+(?:\.\d+)?)\s*:\s*(\d+(?:\.\d+)?)\s*", str(value or ""))
    if not m:
        return None
    w, h = float(m.group(1)), float(m.group(2))
    if w <= 0 or h <= 0 or not (1 / 3 <= w / h <= 3):
        return None
    return w / h


def validate_size(size: str) -> str:
    """GPT Image 自定义尺寸：宽高为 16 的倍数、比例 1:3–3:1、单边 ≤3840、总像素 655360–8294400。"""
    m = re.fullmatch(r"(\d{3,4})x(\d{3,4})", str(size or ""))
    if not m:
        raise ValueError("size 必须写成 宽x高，例如 2048x1024")
    w, h = int(m.group(1)), int(m.group(2))
    if (w % 16 or h % 16 or not (1 / 3 <= w / h <= 3) or max(w, h) > 3840
            or not (655_360 <= w * h <= 8_294_400)):
        raise ValueError("size 不在 GPT Image 支持范围内")
    return f"{w}x{h}"


def validate_spec(spec) -> dict:
    """校验图规格：kind / description / strings 必填；只返回清洗后的副本。"""
    if not isinstance(spec, dict):
        raise ValueError("图规格必须是 JSON 对象")
    if spec.get("kind") not in SPEC_KINDS:
        raise ValueError("图规格 kind 只能是 architecture、schematic 或 method")
    grammar = spec.get("grammar")
    if grammar is not None and grammar not in FIGURE_GRAMMARS:
        raise ValueError("图规格 grammar 必须是版式库里的 id："
                         + ", ".join(g for g in FIGURE_GRAMMARS if g not in GRAMMARS_LIBRARY))
    ref_image = spec.get("reference_image")
    if ref_image is not None:
        # 照参考图画（11-15 晚）：排法和长相照它，所以不写构图。图表库挑的在项目「参考图」文件夹里；用户自己放进项目的图
        # （传上来的在 user_data/）也行（11-18，用户：“能不能把参考图代入啊”，他自己的图以前在这里就被退回）
        if not own_image_path(ref_image):
            raise ValueError("图规格 reference_image 写项目里那张参考图的路径（PNG / JPG / WebP）：图表库挑的在「参考图」文件夹"
                             "（如 参考图/acl2025-2025.acl-long.211.webp），用户自己传的写它在项目里的路径（如 "
                             "user_data/photo.jpg，用 list_files 看）")
        if spec.get("kind") != "architecture" or grammar is not None or spec.get("candidates") is not None:
            raise ValueError("照参考图画（写了 reference_image）时 kind 写 architecture，不写 grammar、candidates："
                             "排法和长相照参考图来")
    layout_ref = spec.get("layout_ref")
    if layout_ref is not None:
        borrow = layout_ref.get("borrow") if isinstance(layout_ref, dict) else None
        if (not isinstance(layout_ref, dict) or set(layout_ref) - {"id", "borrow"}
                or not isinstance(layout_ref.get("id"), str) or not _LAYOUT_REF_ID.fullmatch(layout_ref["id"])
                or not isinstance(borrow, str) or not 10 <= len(borrow.strip()) <= 300
                or any(ord(c) < 32 for c in borrow) or _HAN_CHAR.search(borrow)):
            raise LayoutRefProblem('图规格 layout_ref 写成 {"id": "<ref_pick.py 打印的图号>", "borrow": "<英文一句：借它哪种'
                                   '排法，10–300 字符>"}：图号照 _utils/ref_pick.py use 打印的 REF_READY 那一行抄；'
                                   '不用参考图就删掉 layout_ref')
        if ref_image is not None:
            raise LayoutRefProblem("layout_ref（自己从参考图库挑的构图参考）和 reference_image（用户点名照着画的参考图）"
                                   "只写一个")
    if spec.get("kind") == "method" and grammar is None:
        raise ValueError("kind=method 的图规格必须写 grammar（按内容从版式库里选）")
    cands = spec.get("candidates")
    # 第 4 版：候选 1–12 个（AI 按 8 个内容形状问题判强弱，工具在同档里按本篇顺序排）；第 3 版本篇的“至少 3 个”在 composition_problem 查
    if cands is not None and (
            not isinstance(cands, list) or not 1 <= len(cands) <= 12 or len(set(map(str, cands))) != len(cands)
            or not all(c in FIGURE_GRAMMARS for c in cands) or grammar not in cands):
        raise ValueError("图规格 candidates 必须是 1–12 个不重复的版式库 id，并且包含 grammar 本身")
    strong = spec.get("strong")
    if strong is not None and (
            not isinstance(strong, list) or len(set(map(str, strong))) != len(strong) or not isinstance(cands, list)
            or not all(s in cands for s in strong)):
        raise ValueError("图规格 strong 必须是 candidates 的子集（答“强”的构图），不重复")
    note = spec.get("fit_note")
    if note is not None and (not isinstance(note, str) or len(note) > 300 or any(ord(c) < 32 for c in note)):
        raise ValueError("图规格 fit_note 是一句单行理由，不超过 300 字符")
    relations = spec.get("relations")
    if relations is not None and (
            not isinstance(relations, list) or not 1 <= len(relations) <= _MAX_SPEC_RELATIONS
            or not all(isinstance(r, str) and r.strip() and len(r) <= _MAX_SPEC_RELATION_LEN
                       and not any(ord(c) < 32 for c in r) for r in relations)):
        raise ValueError(f"图规格 relations 必须是 1–{_MAX_SPEC_RELATIONS} 条单行文字，每条不超过 "
                         f"{_MAX_SPEC_RELATION_LEN} 字符")
    if spec.get("allow_two_way") is not None and not isinstance(spec["allow_two_way"], bool):
        raise ValueError("图规格 allow_two_way 只能是 true 或 false")
    desc = spec.get("description")
    if not isinstance(desc, str) or not desc.strip() or len(desc) > _MAX_SPEC_DESCRIPTION:
        raise ValueError("图规格 description 必须是 1–6000 字符的文字")
    strings = spec.get("strings")
    if not isinstance(strings, list) or not strings or len(strings) > _MAX_SPEC_STRINGS:
        raise ValueError("图规格 strings 必须是 1–80 条文字")
    clean = []
    for item in strings:
        if (not isinstance(item, str) or not item.strip() or len(item) > _MAX_SPEC_STRING_LEN
                or any(ord(c) < 32 for c in item)):
            raise ValueError("图规格 strings 每条必须是 1–120 字符的单行文字")
        clean.append(item.strip())
    if len(set(clean)) != len(clean):
        raise ValueError("图规格 strings 有重复条目")
    ticks = spec.get("time_ticks")
    if ticks is not None and (
            not isinstance(ticks, list) or not 2 <= len(ticks) <= 6 or len(set(map(str, ticks))) != len(ticks)
            or not all(isinstance(t, str) and t.strip() in clean for t in ticks)):
        raise ValueError("图规格 time_ticks 要写 2–6 个时间刻度，每个都原样在 strings 里（不编年份）")
    focus = spec.get("focus_object")
    if focus is not None and (not isinstance(focus, str) or not focus.strip() or len(focus) > 60
                              or any(ord(c) < 32 for c in focus) or _HAN_CHAR.search(focus)):
        raise ValueError("图规格 focus_object 要写被剖开的那个对象的英文名（不超过 60 字符）")
    _validate_colour_field(spec.get("colour"))
    if spec.get("target_aspect") is not None and parse_aspect(spec["target_aspect"]) is None:
        raise ValueError("图规格 target_aspect 必须写成 宽:高，且在 1:3–3:1 之间")
    fig_id = spec.get("id")
    if fig_id is not None and (not isinstance(fig_id, str) or not re.fullmatch(r"[A-Za-z0-9_\-]{1,64}", fig_id)):
        raise ValueError("图规格 id 只能用字母、数字、下划线和连字符")
    palette = spec.get("palette")
    if palette is not None and palette != "mono" and (
            not isinstance(palette, list) or not 1 <= len(palette) <= 4
            or not all(isinstance(c, str) and _HEX_COLOR.fullmatch(c) for c in palette)):
        raise ValueError('图规格 palette 只能是 "mono" 或 1–4 个 #RRGGBB 颜色（第一个是强调色）')
    lang = spec.get("lang")
    if lang is not None and lang not in ("en", "zh"):
        raise ValueError('图规格 lang 只能是 "en"（英文图）或 "zh"（中文图）')
    if lang == "zh" and ref_image is None:
        # 照参考图画（11-15 晚，用户：“复杂粗细都可以，没有局限性”）不受中文图的条数、字数限制，只守上面的总上限
        if len(clean) > _ZH_MAX_SPEC_STRINGS:
            raise ValueError(f"中文图规格 strings 最多 {_ZH_MAX_SPEC_STRINGS} 条（中文小字更容易写错：删次要标签或拆成两张图）")
        long = [s for s in clean if len(_HAN_CHAR.findall(s)) > _ZH_MAX_STRING_HAN or len(s) > _ZH_MAX_STRING_LEN]
        if long:
            raise ValueError(f"中文图规格 strings 每条最多 {_ZH_MAX_STRING_HAN} 个汉字、{_ZH_MAX_STRING_LEN} 个字符"
                             "（建议 8 个字以内）：" + " | ".join(long[:4]))
    return {**spec, "description": desc.strip(), "strings": clean}


# ============================================================
# 版式库（grammar）与本篇版式风格（house style）
# ============================================================
# 2026-10-10 实验（修改记录 2026-10-10_1057）：同一份"编号阶段 + 圆角卡片 + 插画 + 小字"
# 的风格合同让 4 张图一个模子。顶会主图（FigureForge 画廊 3452 张）的共性是"版式跟着方法逻辑走"，
# 所以 method 图按内容从下面的版式库选 grammar，造型细节（标号、分隔、圆角、箭头、线宽、填充、字体、
# 配色）由本篇 house style 统一：同一篇一致，不同论文、不同用户各不相同。
# house style 的种子就是 paper-figure-html Step 1 的 SEED（工作区名的 cksum），旋钮位段对齐那边的
# TONE/RADIUS/ARROW/SECT/NUMBER/INK/GENRE_SEED，所以退回 HTML 画的图在同一篇里造型也相近。

FIGURE_GRAMMARS = {
    "decomposition": (
        "Visual-equation layout: the observed object is shown once, followed by \"≈\" or \"=\" and a row of "
        "equal-size component tiles joined by \"+\" (or \"×\"), all on one baseline and vertically centred; each "
        "tile is a miniature of the same object showing one component; labels sit centred under the tiles."),
    "constraint_plane": (
        "Concept-plot layout: one clean coordinate plane (thin black L-shaped axes, axis labels only) in which "
        "each source of information or constraint is a band or region with straight or smooth edges and a pale "
        "flat fill; where they overlap, a small solid shape marks the joint estimate or optimum; a dashed outline "
        "may show the prior or the feasible set; other groups feed into or read off this plane."),
    "model_optimizer_tiers": (
        "Two-tier layout: the upper tier shows the model or simulator; the lower tier is a full-width, very light "
        "gray band holding the optimizer or algorithm, with the decision variables at its left and the objective "
        "at its right; thin vertical arrows connect the tiers, one going up and one coming down, each with a "
        "short label."),
    "nested_scales": (
        "Nested-scale layout: the fast process sits inside a dashed rounded region labelled with its index range "
        "(for example each day), the slow process in another region labelled with its own range (for example "
        "each year) that contains or follows it; one feedback arrow returns from the slow scale to the fast one."),
    "forward_inverse": (
        "Forward-inverse layout: the forward model runs left to right with solid arrows from parameters to "
        "predicted observations; the measured data enter from below; a comparison step joins them; the inverse or "
        "fitting step returns to the parameters with dashed accent-coloured arrows; estimates are read off at the "
        "end."),
    "stage_strip": (
        "Stage-strip layout: three to five stages from left to right separated by whitespace (no cards, no "
        "numbered badges); each stage shows a small, real-looking visual of the data or object at that stage "
        "(mini plot, map, matrix or profile), and each arrow between stages carries the operation as a short math "
        "or word label."),
    "iteration_loop": (
        "Loop layout: the steps of the iteration sit on one closed loop with all arrows going the same way round; "
        "the convergence test is a small diamond or a labelled gate on the loop; the initialisation enters the "
        "loop from outside and one exit arrow leaves it towards the result."),
    "causal_loop": (
        "Causal-loop layout in system-dynamics notation: variables are plain text nodes or small stock boxes; "
        "links are curved arrows, each with a small \"+\" or \"−\" near its head; every feedback loop has a small "
        "circular-arrow marker with its loop name at its centre; policy inputs enter with dashed arrows."),
    "side_by_side": (
        "Side-by-side comparison: two or three settings are drawn next to each other with identical or mirrored "
        "internal layouts; what changes between them is in the accent colour and what stays the same is gray; a "
        "shared element sits between them and connects to each."),
    "rank_slope": (
        "Slope-chart layout: two or three vertical axes, one per condition; the same items are listed at their "
        "rank positions on every axis with small dots and joined across axes by straight lines, so crossings show "
        "rank changes; one or two highlighted lines in the accent colour, all other lines gray."),
    "network_map": (
        "Network layout: sites or agents are nodes placed like a simple schematic map; links are thin lines or "
        "flows whose width or dash style encodes their role; where described, an outline ring shows a node's "
        "capacity and an inner filled disc its load; each node carries a short label next to it."),
    "timeline": (
        "Timeline layout: one horizontal time axis with an arrowhead; events are short ticks with labels; "
        "durations are brackets above or below the axis; states at chosen times may sit above the axis as small "
        "aligned drawings."),
    "layered_stack": (
        "Layered layout: three to five horizontal layers stacked from top to bottom (for example data, models, "
        "solution, answers), each a labelled band holding its items, with arrows only where one item really "
        "feeds another."),
    "tree_branch": (
        "Branching layout: the root (problem or data) on the left splits into branches to the right; each branch "
        "is one model or sub-problem and ends in the output it answers; branches rejoin only where results are "
        "really combined."),
    "matrix_grid": (
        "Grid layout: rows and columns of a scenario or comparison grid with short header labels; each cell holds "
        "a small glyph (mini plot, symbol or shape) rather than text; at most one row or column is highlighted in "
        "the accent colour."),
    "zoom_inset": (
        "Inset layout: one overview drawing of the object with one or two magnified circular or rectangular insets "
        "linked to their locations by thin lines; the mechanism is drawn inside the insets."),
    # 10-10 画廊 216 张构图普查后补的 6 种（普查结论见修改记录 2026-10-10_1226"续"一节）
    "pipeline_row": (
        "Single-row pipeline: one main line runs from left to right through four to seven modules (cards, data "
        "glyphs or small illustrations) joined by arrows; side inputs enter from above or below; the whole figure "
        "is one connected diagram, not separate panels."),
    "snake_flow": (
        "Snake layout: a long process runs left to right along the top row, turns down at the right edge and "
        "continues along a second row, so it reads as one continuous path; a feedback arrow may cut back through "
        "the middle."),
    "hub_spoke": (
        "Hub layout: the core model or system sits large in the centre; its inputs, components or uses sit around "
        "it, left and right or in a ring, each joined to the hub by a short arrow; satellites of one kind share a "
        "colour."),
    "hero_callouts": (
        "Hero layout: one large flat illustration of the real object or scene fills a third to a half of the "
        "canvas; thin callout lines lead from its parts to the cards, glyphs and formulas that explain the method "
        "around it."),
    "fan_out_in": (
        "Fan layout: one source fans out into several parallel branches or components of equal size (spread on a "
        "gentle arc or stacked in a column), which then converge into the result or results, so the split and the "
        "merge are both obvious."),
    "multi_panel": (
        "Multi-panel layout: two to four panels of different kinds (for example a schematic, a mini plot and a "
        "map) arranged in a grid or an L shape, each with its panel letter and a short title; this is the only "
        "layout that uses panel letters."),
    # 10-31 第 4 版 8 种新构图（img1030 style_v4b.json grammars.<id>.layout 去掉 "LAYOUT (…): " 那一句，一字不改）；
    # 提示词里的整段 LAYOUT（Ground / Containers / Connectors / 插画行）见 _V4_GRAMMAR_PARTS
    "hero_orbit": (
        "one large protagonist sits in the centre and takes about half of the canvas height: a round or "
        "rounded-square hub holding a flat illustration of the core object or the shared core. Four to six "
        "satellite clusters sit around it at clock positions, grouped by kind (one kind per side). Each satellite"
        " is a small unboxed cluster that reads outward from the hub: a picture or data drawing with its label, "
        "then the model with at most one formula, then the output. A short thick spoke joins the hub to each "
        "satellite."),
    "cutaway_zoom": (
        "one large flat illustration of the whole real object or site, drawn as a side view or a cut-away "
        "section, fills 40–50% of the canvas on one side. One circular magnified inset (a plain circle with no "
        "handle; at most two) is pulled out of the exact part where the mechanism happens, joined to that part by"
        " two thin straight lines that form a cone; inside the inset the mechanism is drawn larger with its parts"
        " labelled directly. Forces, flows or quantities are arrows drawn on the illustration itself, labelled "
        "beside them. The remaining side holds the equations and the result as a short chain."),
    "scene_strip": (
        "two horizontal layers. The upper layer, about a third of the height, is one continuous flat scene strip "
        "that shows the real situation or data source as a straight-on scene; its objects are labelled directly "
        "and there are no boxes in it. One broad arrow leads down from the scene into the lower layer. The lower "
        "layer, about two thirds of the height, carries the method as a left-to-right chain whose central step is"
        " clearly the largest block, and ends with the results."),
    "ring_cycle": (
        "a thick flat ring band, about two thirds of the canvas height, is the backbone of the figure; it is "
        "split into two to four arc segments, one per phase, and arrowheads on the band show one direction of "
        "travel. Steps sit on the ring at even spacing, each with a small picture or data drawing just inside the"
        " band and its label outside the ring, written horizontally. The core object sits large in the centre of "
        "the ring. The exit arrow leaves the ring toward the result; side items sit in the corners outside the "
        "ring."),
    "map_canvas": (
        "a flat light base map or plan of the real site fills most of the canvas, 60–70%. Model elements sit on "
        "their real positions on this map (nodes, flows, zones, markers) and are labelled directly on small white"
        " label tags. Insets along one side or in one corner hold what has no position: a magnified detail, the "
        "equations, a search or optimisation panel."),
    "mosaic_panels": (
        "three or four panels of different sizes fitted together like a magazine page: one large panel takes "
        "about half of the canvas, the others are smaller and stacked beside it. Each panel uses the kind of "
        "drawing that fits its own content (for example a scene or plan, formulas with a data drawing, objects "
        "compared side by side), and results sit inside the panel that produces them. Each panel has a short bold "
        "title at its top-left, with no letter. Inside panels the items are unboxed and labelled directly. Arrows "
        "between panels carry the flow."),
    "time_spine": (
        "one long thick dark-gray horizontal time axis with an arrowhead runs across the full width; stations are"
        " ticks on it with their time labels written beside the ticks. What belongs to each time hangs from its "
        "tick on a short stem: small stacks, scenes or data drawings, all of one size and one view. Work that "
        "precedes the time span enters at the left end; steps that gather the stations converge on the other side"
        " of the axis into the result, which ends at the right."),
    "ribbon_flow": (
        "the content travels from left to right as broad flat colour ribbons, like a simplified Sankey diagram. "
        "Sources pour into one ribbon; the ribbon splits into parallel branch ribbons and merges again where the "
        "description says so; width shows the main path versus side inputs, not quantities. Each branch carries "
        "its small data drawing riding on the ribbon and its label on a white tag beside it. Model steps are "
        "compact nodes where ribbons enter and leave; a small arrowhead at each ribbon end shows the direction."),
}

# 构图族：同一篇里每张 AI 图的族都不一样（出图前按本篇账本拦），字母面板只属于 panels 族
GRAMMAR_FAMILY = {
    "decomposition": "fan", "fan_out_in": "fan",
    "constraint_plane": "plot", "rank_slope": "plot",
    "model_optimizer_tiers": "bands", "layered_stack": "bands",
    "nested_scales": "nest", "zoom_inset": "nest",
    "forward_inverse": "loop", "iteration_loop": "loop", "causal_loop": "loop",
    "stage_strip": "columns", "side_by_side": "contrast", "network_map": "map", "timeline": "timeline",
    "tree_branch": "tree", "matrix_grid": "grid", "pipeline_row": "flow", "snake_flow": "flow",
    "hub_spoke": "hub", "hero_callouts": "hero", "multi_panel": "panels",
    # 第 4 版新构图（mosaic_panels 同在 panels 族，但不许带字母：composition_problem 按 id 判）
    "hero_orbit": "hub", "cutaway_zoom": "nest", "scene_strip": "bands", "ring_cycle": "loop", "map_canvas": "map",
    "mosaic_panels": "panels", "time_spine": "timeline", "ribbon_flow": "fan",
}
FAMILY_LABELS = {
    "fan": "汇聚/发散", "plot": "示意坐标图", "bands": "上下分带", "nest": "总图+放大/嵌套", "loop": "闭环",
    "columns": "并列分栏", "contrast": "对照", "map": "示意地图", "timeline": "时间线", "tree": "树/层级",
    "grid": "网格", "flow": "流水线", "hub": "中心辐射", "hero": "主插画", "panels": "多面板拼版",
}
# 面板标号：(a) xxx、(A) xxx，或本篇 panel_label 的 "a  xxx" / "A  xxx"（两个空格）；"E environment" 这类一空格的不算
_LETTERED_TITLE = re.compile(r"^\([a-hA-H]\)\s|^[a-hA-H]\s{2,}\S")

# ---------- 第 4 版构图库（10-31：img1030 第 4 版 8 种新构图 + 沿用的 9 种；13 种停用） ----------
# 新 8 种的英文原句来自 img1030/specs_v4b/style_v4b.json grammars.<id>（layout 一字不改；map、cutaway 的 Ground 行改成
# 通用句，原句写死了定日镜、浮子的内容）。FIGURE_GRAMMARS 里存的是 layout 去掉 "LAYOUT (…): " 的那一句，给校验和旧接口用。
GRAMMARS_NEW = ("hero_orbit", "cutaway_zoom", "scene_strip", "ring_cycle", "map_canvas", "mosaic_panels", "time_spine",
                "ribbon_flow")
GRAMMARS_V3 = tuple(g for g in FIGURE_GRAMMARS if g not in GRAMMARS_NEW)   # 第 3 版的 22 种（顺序不变）
# 总览图（技术路线图）不分强弱、至少几个候选（用户 11-16“路线图不固定骨架”；见 _composition_problem_v4）
OVERVIEW_MIN_CANDIDATES = 3
GRAMMARS_KEPT = tuple(g for g in FIGURE_GRAMMARS if g in {
    "side_by_side", "matrix_grid", "causal_loop", "constraint_plane", "decomposition", "rank_slope", "forward_inverse",
    "nested_scales", "tree_branch"})
GRAMMARS_OFFERED = GRAMMARS_NEW + GRAMMARS_KEPT          # 第 4 版本篇能选的 17 种
GRAMMARS_RETIRED = {                                     # 停用 id → 取代它的新 id（design_v3.md 3.3）
    "hub_spoke": ("hero_orbit",), "zoom_inset": ("cutaway_zoom",), "hero_callouts": ("cutaway_zoom",),
    "layered_stack": ("scene_strip",), "model_optimizer_tiers": ("scene_strip",), "iteration_loop": ("ring_cycle",),
    "network_map": ("map_canvas",), "multi_panel": ("mosaic_panels",), "timeline": ("time_spine",),
    "fan_out_in": ("ribbon_flow",), "stage_strip": ("ribbon_flow",),
    "pipeline_row": ("ribbon_flow", "scene_strip"), "snake_flow": ("ribbon_flow", "scene_strip"),
}
GRAMMAR_LABELS_ZH = {
    "hero_orbit": "主角居中环绕", "cutaway_zoom": "剖面放大（宏观到微观）", "scene_strip": "场景带 + 方法带",
    "ring_cycle": "粗环闭环", "map_canvas": "底图叠模型", "mosaic_panels": "不等大拼版", "time_spine": "时间脊柱",
    "ribbon_flow": "色带主干",
    "decomposition": "分量分解", "constraint_plane": "约束平面", "model_optimizer_tiers": "模型—优化上下两层",
    "nested_scales": "多尺度嵌套", "forward_inverse": "正演与反演", "stage_strip": "分段数据条",
    "iteration_loop": "迭代闭环", "causal_loop": "因果回路", "side_by_side": "并排对照", "rank_slope": "排名斜线",
    "network_map": "示意网络地图", "timeline": "时间线", "layered_stack": "分层横带", "tree_branch": "树状分支",
    "matrix_grid": "矩阵网格", "zoom_inset": "总图加放大圈", "pipeline_row": "单行流水线", "snake_flow": "蛇形长流程",
    "hub_spoke": "中心辐射", "hero_callouts": "主插画加引线", "fan_out_in": "发散再汇聚", "multi_panel": "多面板拼版",
}
# 六个旋钮（主角尺度、底、容器、配色结构、画幅、阅读路线），只比相同不相同：相邻两张同 ≥3 个就算撞脸（design 2.4）。
# 10-31 审查 F11：主角尺度、容器、阅读路线三列每种构图写的都是自己独有的字，原来的“≥4 个”永远凑不齐；改成 ≥3（拦得住
# decomposition↔matrix_grid、causal_loop↔rank_slope 这类沿用的旧构图撞脸，新构图之间最多同 2 个，不受影响）
GRAMMAR_KNOBS_SAME_MAX = 3
_GRAMMAR_KNOBS_BASE = {
    "hero_orbit": ("中心半屏", "白", "中心大块+无框卫星", "主色唱主角", "3:2", "中心到四周"),
    "cutaway_zoom": ("大插画半屏", "白+本色", "放大圆+锥线", "本色+最深色", "3:2", "大图到放大到方程"),
    "scene_strip": ("场景条三分之一", "一条浅灰", "上无框下细边", "场景对方法", "3:2", "上到下"),
    "ring_cycle": ("粗环三分之二", "白", "环上无框", "分段台阶", "1:1", "绕环"),
    "map_canvas": ("底图六成", "两档灰", "白签+插框", "底图+叠加色", "3:2", "认位置"),
    "mosaic_panels": ("大面板一半", "白+细线", "不等大面板", "一套贯穿", "3:2", "大面板到其余"),
    "time_spine": ("全宽轴", "白", "挂件无框", "时间台阶", "3:2", "沿轴"),
    "ribbon_flow": ("色带", "白", "少数节点", "每支一档", "3:2", "看分合"),
    "side_by_side": ("两半对等", "白+一档灰", "镜像两半", "两族对照", "3:2", "左右对照"),
    "matrix_grid": ("网格", "白", "格阵", "单族台阶", "3:2", "行乘列"),
    "causal_loop": ("回路", "白", "节点无框", "主色+配角", "3:2", "绕圈"),
    "constraint_plane": ("示意平面", "白", "平面+签", "主色+点睛", "3:2", "看区域"),
    "decomposition": ("左侧对象", "白", "等式行", "单族台阶", "3:2", "左到右"),
    "rank_slope": ("斜线", "白", "两列", "主色+配角", "3:2", "左右对比"),
    "forward_inverse": ("双通路", "白", "两条通道", "两族", "3:2", "去与回"),
    "nested_scales": ("嵌套", "白+一档灰", "嵌套框", "单族由浅到深", "3:2", "外到内"),
    "tree_branch": ("根", "白", "树节点", "单族+配角", "3:2", "左到右分叉"),
}
GRAMMAR_KNOBS = {**_GRAMMAR_KNOBS_BASE,
                 **{g: _GRAMMAR_KNOBS_BASE[repl[0]] for g, repl in GRAMMARS_RETIRED.items()}}   # 停用 id 取取代者的值
GRAMMAR_REQUEST_ASPECT = {"ring_cycle": "1:1"}            # 其余一律 3:2（1536x1024）；只请求这两种尺寸，不补白
# 提示词里 LAYOUT 段的名字（style_v4b.json 的 "LAYOUT (hero orbit): …"）
_V4_LAYOUT_NAMES = {"hero_orbit": "hero orbit", "cutaway_zoom": "cut-away and zoom", "scene_strip": "scene over method",
                    "ring_cycle": "ring", "map_canvas": "map", "mosaic_panels": "mosaic", "time_spine": "time spine",
                    "ribbon_flow": "ribbons"}
_V4_GRAMMAR_PARTS = {
    "hero_orbit": {
        "ground": "- Ground: white everywhere; the hub is white inside with a main-deep outline; satellites sit on white "
                  "with no zones; tabs and boxes are white with coloured outlines unless FIGURE fills them; no tinted fills.",
        "containers": "- Containers: the hub is the only large shape; inside clusters, models may sit in compact "
                      "thin-outlined boxes and outputs in small white tabs outlined in the cluster colour (except a tab "
                      "that FIGURE fills); no rows of boxes anywhere.",
        "connectors": "- Connectors: short straight spokes, medium weight, in the satellite's colour; short thin arrows "
                      "inside clusters; no long cross-figure links.",
        "pictures": ""},
    "cutaway_zoom": {
        "ground": "- Ground: white; in the large illustration, media such as water, air or soil are white, light neutral "
                  "gray or the dull mid-tones that the Colours line gives, never a tint; the device parts carry the main "
                  "colours and the subject's own flat colours; the inside of the circular inset is white and its parts "
                  "carry the deepest colours; no tinted fills behind boxes or inside the inset.",
        "containers": "- Containers: no boxes around labels on the illustration (white label tags only where text crosses "
                      "colour); only the equation block and the result have thin outlines.",
        "connectors": "- Connectors: arrows on the illustration follow the real directions of the forces or flows; arrows "
                      "from labels to the equation block are short and do not cross the circular inset.",
        "pictures": "- The large illustration is a flat engineering-style section: two or three flat tones, thin outlines, "
                    "no shading, no highlights, no perspective, no elliptical ends, no curved top faces, no scenery beyond "
                    "what the description names."},
    "scene_strip": {
        "ground": "- Ground: the canvas is pure white; the upper scene strip sits on one very light neutral gray (#F3F3F3, "
                  "no hue); the lower layer is white; no other zones and no tinted fills.",
        "containers": "- Containers: the upper layer has no boxes; in the lower layer, steps are unboxed items or compact "
                      "boxes with thin main-colour outlines and bold title text inside (no header strips), of clearly "
                      "different sizes, never a column or row of equal boxes; the core step is one larger white block "
                      "with a main-deep outline; each output sits next to the step that produces it as a small "
                      "labelled object, not in a separate list or box.",
        "connectors": "- Connectors: the broad down arrow is in the main colour; arrows in the lower layer are "
                      "medium-weight in the main deep colour.",
        "pictures": "- The scene is drawn like one frame of a flat comic strip: straight-on, one ground line, no "
                    "perspective, no sky."},
    "ring_cycle": {
        "ground": "- Ground: white inside and outside the ring; nothing is tinted; the ring arcs are solid flat fills.",
        "containers": "- Containers: no boxes on the ring; corner items sit in small thin-outlined boxes.",
        "connectors": "- Connectors: the ring band itself is the main path (solid flat colour, no gradient); only short "
                      "connectors, the exit arrow and dashed side links besides it.",
        "pictures": ""},
    "map_canvas": {
        "ground": "- Ground: the canvas is white; the base map is a flat plan in light neutral grays only, in two flat gray "
                  "levels with thin outlines (#F2F2F2 for the ground, #E3E3E3 for the next level, thin #B5B5B5 outlines); "
                  "no beige, sand, parchment or any tinted fill; no terrain shading, no satellite texture, no sky; on the "
                  "map, colour sits only on the drawn objects, flows, markers, arrows and inset outlines that FIGURE names.",
        "containers": "- Containers: labels on the map sit on small white tags; insets have thin outlines; no other boxes.",
        "connectors": "- Connectors: flows on the map follow positions; arrows between the map and the insets are few and "
                      "short.",
        "pictures": "- The map is a plan drawn like a printed site diagram, not a satellite image."},
    "mosaic_panels": {
        "ground": "- Ground: white; panels are separated by whitespace and one thin light-gray hairline; nothing is "
                  "tinted; the protagonist stands out by its size and its main-colour title.",
        "containers": "- Containers: no boxes inside panels except small tabs for outputs.",
        "connectors": "- Connectors: one medium-weight arrow between neighbouring panels, labelled with what flows.",
        "pictures": ""},
    "time_spine": {
        "ground": "- Ground: white; station items use the main colour family as a light-to-dark ramp in time order (order "
                  "only, not values); boxes are white with thin outlines; no zones and no tinted fills.",
        "containers": "- Containers: station items are unboxed; only the gathering step and the formula have thin outlines.",
        "connectors": "- Connectors: the axis is the heaviest line in the figure; stems and converging arrows are thin.",
        "pictures": ""},
    "ribbon_flow": {
        "ground": "- Ground: white; ribbons are solid flat fills in the main colour steps (one step per branch) with crisp "
                  "edges, never gradients; side inputs are thinner ribbons in the support colour; boxes are white with "
                  "thin outlines unless FIGURE fills them with a solid colour; no zones and no tinted fills anywhere.",
        "containers": "- Containers: only the model nodes and the result have outlines; the core model node is filled with "
                      "the main deep colour, with its label on a white tag inside it.",
        "connectors": "- Connectors: the ribbons are the connectors; no extra arrows run parallel to them; labels never run "
                      "along a ribbon.",
        "pictures": ""},
}
# 中性浅灰分区 / 单色冷灰框时，FIGURE 点名的那一块（写 "on the one light zone that the Colours line gives"）写进 Ground 行，
# 构图自带白底的几种不再说“那一块是白的”（10-31 审查 F1：以前按构图固定挑一块，和 FIGURE 写的 white inside 打架）
_V4_GROUND_ONE = {
    "hero_orbit": "- Ground: white everywhere except the one block that FIGURE puts on the light zone, which sits on "
                  "{one}; the hub has a main-deep outline; satellites sit on white with no other zones; tabs and boxes "
                  "are white with coloured outlines unless FIGURE fills them; no tinted fills.",
    "cutaway_zoom": "- Ground: white; in the large illustration, media such as water, air or soil are white, light neutral "
                    "gray or the dull mid-tones that the Colours line gives, never a tint; the device parts carry the "
                    "main colours and the subject's own flat colours; the inside of the circular inset is white and its "
                    "parts carry the deepest colours; only the one block that FIGURE puts on the light zone sits on "
                    "{one}; no tinted fills behind boxes or inside the inset.",
    "ring_cycle": "- Ground: white inside and outside the ring, except the one area that FIGURE puts on the light zone, "
                  "which sits on {one}; nothing is tinted; the ring arcs are solid flat fills.",
    "mosaic_panels": "- Ground: white; panels are separated by whitespace and one thin light-gray hairline; only the one "
                     "panel or block that FIGURE puts on the light zone sits on {one}, and nothing is tinted; the "
                     "protagonist stands out by its size and its main-colour title.",
    "time_spine": "- Ground: white; station items use the main colour family as a light-to-dark ramp in time order (order "
                  "only, not values); boxes are white with thin outlines, except the one block that FIGURE puts on the "
                  "light zone, which sits on {one}; no other zones and no tinted fills.",
    "ribbon_flow": "- Ground: white; ribbons are solid flat fills in the main colour steps (one step per branch) with crisp "
                   "edges, never gradients; side inputs are thinner ribbons in the support colour; boxes are white with "
                   "thin outlines unless FIGURE fills them with a solid colour, except the one block that FIGURE puts on "
                   "the light zone, which sits on {one}; no other zones and no tinted fills anywhere.",
}
_V4_ZONE_TARGET = "the one block that FIGURE puts on the light zone"
# 环的方向行（11-03 落地 F1）：环带自己当连线、LAYOUT 只说 "one direction of travel" 时，出图模型常把下半圈的箭头画成从左往右
# （同一份示例规格 10-30～11-01 画了 5 次，下半圈 4 次画反、1 次没画箭头，看图核对还放过了 2 次）。按 FIGURE 写的方向把四边各朝
# 哪边写明白；FIGURE 没写方向（或顺、逆都写了）时只说下边和上边、左边和右边相反，不替它定方向。只给第 4 版 ring_cycle：
# 第 3 版、iteration_loop、causal_loop 不动。
_RING_ANTICLOCKWISE = re.compile(r"(?i)\b(?:anti|counter)[- ]?clockwise\b")
_RING_CLOCKWISE = re.compile(r"(?i)\bclockwise\b")
_V4_RING_DIRECTION_TAIL = ("between each pair of neighbouring steps one arrowhead points to the next step, and no two "
                           "arrowheads point toward each other; the exit arrow starts at the step that FIGURE names and "
                           "points away from the ring, and neither it nor the side links change the direction on the "
                           "band.")
_V4_RING_DIRECTION = {
    "clockwise": ("- Direction: the arrowheads on the band run clockwise all the way round: along the top of the ring "
                  "they point right, down the right side they point down, along the bottom they point left and up the "
                  "left side they point up; "),
    "anticlockwise": ("- Direction: the arrowheads on the band run anticlockwise all the way round: along the top of the "
                      "ring they point left, down the left side they point down, along the bottom they point right and "
                      "up the right side they point up; "),
    "either": ("- Direction: the arrowheads on the band all run the same way round, in the order of travel that FIGURE "
               "gives: along the bottom of the ring they point the opposite way to those along the top, and on the left "
               "side the opposite way to those on the right side; "),
}


def _v4_ring_direction(spec: dict) -> str:
    """ring_cycle 的 "- Direction:" 行：按 FIGURE 写的顺 / 逆时针定四边朝向（只认 description 里的词，不猜）。"""
    desc = str(spec.get("description") or "")
    anti = bool(_RING_ANTICLOCKWISE.search(desc))
    clock = bool(_RING_CLOCKWISE.search(_RING_ANTICLOCKWISE.sub(" ", desc)))
    way = "anticlockwise" if anti and not clock else "clockwise" if clock and not anti else "either"
    return _V4_RING_DIRECTION[way] + _V4_RING_DIRECTION_TAIL


# 给写规格的 AI 的建议（guide() 和规程里照抄）：本篇是 graybase / frost 时，哪一块适合落在浅灰上。不选会被填点睛色的结果块，
# 拼版不选大面板（太大，冷灰面积会超）。场景条、底图自带灰区，不用另写
V4_ZONE_HINTS = {
    "hero_orbit": "the inside of the central hub", "cutaway_zoom": "the equation block",
    "ring_cycle": "the disc inside the ring", "mosaic_panels": "one small panel (not the large one)",
    "time_spine": "the gathering step", "ribbon_flow": "the side-input block or one model node (not the result block)",
    "side_by_side": "the setting being compared", "nested_scales": "the outermost layer",
}
V4_ZONE_HINT_DEFAULT = "one block that FIGURE names (not the block that takes the highlight colour)"
# 沿用、停用构图的 LAYOUT 后几行（design 8.3）；Ground 按用色方式写
_V4_KEPT_CONTAINERS = ("- Containers: boxes only where FIGURE names them, compact, with thin outlines and bold title text "
                       "inside (no header strips); never rows or columns of equal boxes")
_V4_KEPT_CONNECTORS = ("- Connectors: thin arrows in the main deep colour or dark gray; the main path may be medium weight; "
                       "feedback or side links are dashed.")
_V4_KEPT_GROUND_NONE = "- Ground: white; no zones and no tinted fills."
_V4_KEPT_GROUND_ONE = "- Ground: white; only {target} sits on {one}; no zone behind every group and no tinted fills."
# 第 3 版的版式句里带淡色词的，第 4 版换掉（第 3 版提示词照旧用原句）
_V4_LAYOUT_OVERRIDES = {
    "constraint_plane": FIGURE_GRAMMARS["constraint_plane"].replace(
        "a pale flat fill", "a flat fill in one of the main colour steps"),
}
# 一定带台阶色行的构图和它的默认用途（规格写了 colour.steps_for 时也加）
_V4_STEPS_DEFAULT = {"time_spine": "the station items in time order (order only, not values)",
                     "ribbon_flow": "the branch ribbons, one step per branch",
                     "constraint_plane": "the bands and regions of the concept plot"}
_V4_STEPS_FALLBACK_ROLE = "the small data drawings"


# ---------- 图表库的版式库（11-15）：用户在图表库「AI 插图」里点名才用的 16 种版式 ----------
# 从真实论文的插图里归纳出来的排法（图表库改造方案 5.2）。英文版式句照归纳结果一字不改；中文名、线框、论文出处在后端的
# services/layout_library.py，两边的 id 和顺序有测试对着。只在用户点名时按点名的构图画（fixed_grammar：不排先后、不查
# 同篇构图族）：不进 GRAMMARS_OFFERED（本篇自动选、写规格的要点、规程里的构图表都不列它），也不进 GRAMMARS_RETIRED；
# 规格里写了它、又不是点名的，composition_problem 退回一句明白话（_library_problem）。提示词走 _v4_layout_section 的
# 通用几行（不进 _V4_GRAMMAR_PARTS）。
_LIBRARY_LAYOUTS = {
    "flow_drilldown": (
        "A single-row pipeline runs across the top 30% of the canvas: an input thumbnail at the far left, then "
        "five module blocks joined by short horizontal arrows. Two of these blocks carry a stronger fill. From "
        "the bottom corners of each highlighted block, thin dashed lines fan downward like a trapezoid into a "
        "large dashed rounded frame in the lower 55%, which shows that block's internals as a small circuit of "
        "sub-blocks or an illustrated example. The two expansion frames sit side by side in different pale "
        "tints. Read the top row first, then drop into each expansion."),
    "overview_detail": (
        "A large overview panel with a thin dashed rounded border occupies the left 45–55% of the canvas and "
        "holds the complete flow: an input image on top and three or four module blocks chained by short arrows. "
        "A column of two or three smaller titled panels fills the right side, stacked vertically and equal in "
        "width. Each small panel expands the inside of one module from the overview as a short row of "
        "sub-blocks, and is tied to that module by a thin leader line. Read the overview first, then each detail "
        "panel from top to bottom."),
    "core_container": (
        "One left-to-right flow whose middle step is blown up into a container. A narrow input column on the "
        "left, about 15 percent of the width, holds a real picture above a short text card. A large rounded "
        "container with a solid tinted fill takes the central 60 percent of the canvas and nearly its full "
        "height; inside, three parallel branches stand side by side, each a small header box feeding a larger "
        "box below, and all three drop into one wide image strip along the container's bottom. A stacked pile of "
        "output pictures sits at the right. Thick arrows enter and leave the container at mid-height."),
    "twin_streams": (
        "Two parallel horizontal streams stacked one above the other, mirror images of each other, together "
        "filling about 70% of the canvas width. Each stream starts at the left with a small real image or sample "
        "tile, then passes through two or three matching module blocks. The two first-stage blocks are wrapped "
        "by one thin dashed outline to show they are shared. A single bridge block sits in the gap between the "
        "streams, linked to both by short vertical arrows. At the right, both streams bend inward and merge into "
        "one fusion block followed by a single output tile. No background panels; white canvas, straight arrows, "
        "read left to right."),
    "fork_compare_lanes": (
        "A tall narrow input column sits on the far left, about 15% of the width: two or three stacked sample "
        "thumbnails inside a soft tinted panel. From its right edge a line forks into two or three full-width "
        "horizontal lanes stacked vertically, each a rounded band with its own pale tint. Every lane repeats the "
        "same skeleton left to right: one large module block, a short arrow, a small output list or thumbnail, "
        "then a short outcome tag at the far right. Lanes align column by column; the last lane is the proposed "
        "approach. Read left to right, then compare top against bottom."),
    "parallel_lanes": (
        "Three full-width horizontal lanes stacked top to bottom, each on its own pale tinted band with a short "
        "lane title at its top-left corner. Every lane is an independent left-to-right pipeline with the same "
        "rhythm: an input picture at the far left, two or three module boxes in the middle, a result picture at "
        "the far right, joined by straight horizontal arrows. Modules in different lanes sit in shared vertical "
        "columns so the lanes line up like a grid. Two short vertical dashed arrows hop between neighbouring "
        "lanes at aligned modules to show exchanged signals. Read each lane left to right, top lane first."),
    "lanes_merge": (
        "A single input image sits at the left edge, vertically centred, about 12% wide. From it one line forks "
        "into three horizontal lanes stacked top to bottom, each lane a rounded band in its own pale tint with a "
        "small title at its top-left corner. Every lane holds the same kind of short pipeline: two to four "
        "blocks left to right joined by short arrows, optionally ending in a result thumbnail. On the right, the "
        "lane outputs bend into one fusion block, which feeds a final output image at the far right edge. Arrows "
        "are thin and orthogonal; one or two dashed vertical connectors may cross between neighbouring lanes."),
    "columns_compare": (
        "Three equal-width vertical columns stand side by side with clear white gutters and no outer frame. Each "
        "column repeats one small top-down flow: a compact module block at the top stating what that approach "
        "relies on, an arrow down into a framed card holding a row of small thumbnails, and a tall thin vertical "
        "bar hugging the column's right edge as the common destination. A short caption strip sits under each "
        "column. Columns get simpler from left to right; the rightmost is the proposed one and carries a "
        "distinct accent colour. Read each column top to bottom, then compare across the row."),
    "stage_columns": (
        "The canvas is split into three full-height columns of unequal width, roughly 25, 40 and 35 percent, "
        "each enclosed by a thin dashed outline. Each column is one stage and carries a colored title bar across "
        "its top. Content inside a column runs vertically: the first column stacks a data thumbnail and two "
        "narrow step boxes downward; the middle column holds one dominant large block with a row of small chips "
        "above and below it; the third column is a short vertical chain ending in a result picture. One bold "
        "horizontal arrow crosses each column boundary to hand off between stages. White background, no outer "
        "frame."),
    "bottom_up_towers": (
        "Two or three vertical towers stand side by side, each read from bottom to top. At the foot of each "
        "tower sit one or two small rounded input cards; short upward arrows lead into a narrow base bar, then "
        "into a tall outlined container that stacks two or three solid-colour module blocks, and finally to a "
        "small output label or head bar above the roof. One tower is wider, holding two columns inside a single "
        "container under a shared head bar. Thin vertical dashed rules separate the towers; plain-text level "
        "labels may run down the left margin. Flat fills, no background bands, all arrows vertical."),
    "base_bar_columns": (
        "Shared-base layout. One long flat bar spans almost the full width along the bottom edge, about a tenth "
        "of the height, standing for the common foundation. Above it, a large pale-tinted workspace fills the "
        "upper 55% and holds four columns; three columns stack a small picture on top of a module box, the last "
        "is one tall box. Between workspace and base bar sits a row of three short connector boxes, each tied to "
        "the workspace above and to the bar below by short vertical arrows running both ways. A narrow dashed "
        "legend column stands at the far right. Read across the columns, then down to the base."),
    "method_evidence": (
        "The canvas is split into a method half and an evidence half. The left 50–55% is one lightly outlined "
        "area holding a compact schematic: a strip of small sample images along the top feeding down into a row "
        "of three module blocks, the middle one largest. The right 45% is a tidy grid of two or three small data "
        "plots, such as two square plots above one wide plot, all sharing the same axis style. A single arrow "
        "leads from the schematic to the plots. One thin legend strip runs along the full bottom edge. Read the "
        "schematic first, then the plots as proof."),
    "grouped_card_wall": (
        "The canvas is a wall of equal-sized rounded cards in a regular grid, two rows by three or four columns, "
        "one card per sub-category. Cards are gathered into two or three groups; each group sits on its own pale "
        "tint or inside a dashed frame, with a title bar or small tab on its top edge. Every card repeats the "
        "same inner layout: a short heading, a line or two of text, then an example thumbnail with a brief "
        "caption or attribute strip at the bottom. No arrows run between cards; grouping is carried only by tint "
        "and frames. Read group by group, row by row."),
    "flanked_center": (
        "A three-part horizontal composition with mirror symmetry. The centre, about 45% of the width, is the "
        "dominant element: one large illustration or exchange zone drawn larger than everything else, frameless. "
        "The left flank is a narrow column of three small stacked panels standing for one party; the right flank "
        "is a matching column of three stacked panels for the other party. Arrows travel inward from both flanks "
        "and meet in the centre, with a few dashed curved connectors linking corresponding items. A thin strip "
        "of four small auxiliary thumbnails sits directly under the centre. Flank panels have thin borders; no "
        "outer frame. Read from both sides inward."),
    "header_columns": (
        "A single row of four to six equal category headers runs across the top quarter of the canvas, drawn "
        "either as large flat circles or as chevron segments joined into one ribbon when the categories follow "
        "an order. Directly below each header hangs its own column of two to five short items, either small "
        "identical rectangles or unboxed bullet lines, aligned to the header's width. Columns differ in length, "
        "so the bottom edge is ragged. There are no connector lines; membership is shown only by vertical "
        "alignment and shared color. Read the headers left to right, then down each column. Keep generous white "
        "space and no outer frame."),
    "band_tiers": (
        "Three or four full-width horizontal bands are stacked from top to bottom, each a rounded strip in its "
        "own flat tint; every band has a short heading, either centered on its top edge or set as an unboxed row "
        "label in a narrow column on the far left. Inside a band, several small cards or dashed sub-groups sit "
        "side by side, and the count varies from band to band. The top band may carry a row of picture "
        "thumbnails. Thin vertical arrows link neighboring bands, and the bottom band drops column-aligned "
        "arrows to a row of plain unboxed source labels underneath. Read top to bottom, tier by tier."),
}
GRAMMARS_LIBRARY = tuple(_LIBRARY_LAYOUTS)
# 追加在原来 30 种后面；GRAMMARS_V3 / GRAMMARS_KEPT / GRAMMARS_OFFERED 上面已经算好，不含这 16 种
FIGURE_GRAMMARS.update(_LIBRARY_LAYOUTS)
# 另开 7 个构图族，不和原来 15 个族共用：点名画的图不占住本篇自动选的那些族
GRAMMAR_FAMILY.update({
    "flow_drilldown": "drill", "overview_detail": "drill", "core_container": "drill", "twin_streams": "lanes",
    "fork_compare_lanes": "lanes", "parallel_lanes": "lanes", "lanes_merge": "lanes", "columns_compare": "stages",
    "stage_columns": "stages", "bottom_up_towers": "stages", "base_bar_columns": "stages",
    "method_evidence": "evidence", "grouped_card_wall": "cards", "flanked_center": "flank",
    "header_columns": "cards", "band_tiers": "tiers",
})
FAMILY_LABELS.update({"drill": "总览加展开", "lanes": "并行横带", "stages": "分栏分塔", "evidence": "方法配证据",
                      "cards": "卡片清单", "flank": "两侧夹中心", "tiers": "分层排卡"})
GRAMMAR_LABELS_ZH.update({
    "flow_drilldown": "上流程下展开", "overview_detail": "左总览右细节", "core_container": "中段大框展开",
    "twin_streams": "上下双路镜像", "fork_compare_lanes": "同源分叉对照", "parallel_lanes": "多条并行泳道",
    "lanes_merge": "一入多路再汇合", "columns_compare": "多列同构对照", "stage_columns": "分阶段竖栏",
    "bottom_up_towers": "自下而上竖塔", "base_bar_columns": "共用底座托多列", "method_evidence": "左方法右证据",
    "grouped_card_wall": "分组卡片墙", "flanked_center": "两侧夹中心", "header_columns": "类别头下挂清单",
    "band_tiers": "分层横带排卡片",
})
# 六个旋钮照上面的顺序（主角尺度、底、容器、配色结构、画幅、阅读路线）。主角尺度、容器、配色结构、阅读路线每种写的都是
# 自己独有的字：和任何别的构图最多只有“底”“画幅”两样相同，不会被算成撞脸（GRAMMAR_KNOBS_SAME_MAX），也不让别的构图撞上它
GRAMMAR_KNOBS.update({
    "flow_drilldown": ("顶上一行流程", "白", "下方两个虚线展开框", "重点两步加深", "3:2", "先横读再下钻"),
    "overview_detail": ("左半总览框", "白", "右侧一列细节小框", "总览对细节", "3:2", "先全貌后逐格"),
    "core_container": ("中段大容器六成", "白", "容器里三支并列", "容器内外两档", "3:2", "进容器再出来"),
    "twin_streams": ("上下两路镜像", "白", "两路共用一段虚线", "两路各一色", "3:2", "双路并读到汇合"),
    "fork_compare_lanes": ("左侧输入列", "白", "分叉出的对照横带", "末带突出", "3:2", "横读再上下比"),
    "parallel_lanes": ("三条通栏泳道", "白", "带标题的泳道", "每道一色", "3:2", "逐道横读"),
    "lanes_merge": ("左入口右汇合", "白", "中间几条支路带", "支路各一档", "3:2", "分出去再收回来"),
    "columns_compare": ("三列同构", "白", "列内自上而下小流程", "末列突出", "3:2", "逐列下读再横比"),
    "stage_columns": ("不等宽阶段栏", "白", "虚线阶段栏加栏头", "栏头分色", "3:2", "逐栏推进"),
    "bottom_up_towers": ("并排竖塔", "白", "塔身叠块", "塔内同色", "3:2", "自下而上"),
    "base_bar_columns": ("底部通长横条", "白", "工作区加连接块", "底座对上层", "3:2", "横看各列再落到底座"),
    "method_evidence": ("左方法右图表", "白", "示意区加图表格", "方法色对数据色", "3:2", "先方法后证据"),
    "grouped_card_wall": ("等大卡片墙", "白", "分组框里排卡", "按组分色", "3:2", "逐组逐行"),
    "flanked_center": ("中心四成五", "白", "两侧各一列小框", "两方各一色", "3:2", "两边向中间"),
    "header_columns": ("顶上一排类别头", "白", "头下挂清单列", "一类一色", "3:2", "先横读头再竖读列"),
    "band_tiers": ("通栏层带", "白", "层带里排卡片", "一层一档", "3:2", "逐层向下"),
})
# 版式句是照论文插图归纳的，有几条写了淡色底（pale tint、tinted）和“input image”：新画法（第 4 版）的提示词里不许有淡色底的
# 说法（prompt_problems 会拦，Ground 行也写着 no tinted fills），“input image”会被当成在说附图。第 4 版里把这几处换成
# 白底细线、input picture；FIGURE_GRAMMARS 里的原句不动（上一版画法的提示词照旧用原句）
_V4_LIBRARY_REWORDS = {
    "flow_drilldown": (
        (" in different pale tints.",
         ", told apart by the colour of their dashed outlines."),),
    "overview_detail": (
        ("an input image on top",
         "an input picture on top"),),
    "core_container": (
        ("with a solid tinted fill",
         "with a white fill and an outline in the main deep colour"),),
    "fork_compare_lanes": (
        ("inside a soft tinted panel",
         "inside a thin-outlined white panel"),
        ("each a rounded band with its own pale tint",
         "each a rounded white band with a thin outline"),),
    "parallel_lanes": (
        ("each on its own pale tinted band",
         "each on its own thin-outlined white band"),),
    "lanes_merge": (
        ("A single input image sits",
         "A single input picture sits"),
        ("each lane a rounded band in its own pale tint with",
         "each lane a rounded white band with a thin outline and"),),
    "base_bar_columns": (
        ("a large pale-tinted workspace",
         "a large thin-outlined white workspace"),),
    "grouped_card_wall": (
        ("each group sits on its own pale tint or inside a dashed frame",
         "each group sits inside its own thin frame, solid or dashed"),
        ("grouping is carried only by tint and frames",
         "grouping is carried only by the frames"),),
    "band_tiers": (
        ("each a rounded strip in its own flat tint",
         "each a rounded white strip with a thin outline"),),
}


def _reworded(text: str, pairs) -> str:
    for old, new in pairs:
        text = text.replace(old, new)
    return text


_V4_LAYOUT_OVERRIDES.update({g: _reworded(_LIBRARY_LAYOUTS[g], pairs) for g, pairs in _V4_LIBRARY_REWORDS.items()})


def layout_sentence(grammar) -> str:
    """这个构图在新画法（第 4 版）提示词里的版式句（给写规格的 AI 看它怎么排）；没有这个构图是空串。"""
    if not isinstance(grammar, str) or grammar not in FIGURE_GRAMMARS:
        return ""
    return _V4_LAYOUT_OVERRIDES.get(grammar, FIGURE_GRAMMARS[grammar])


def _library_problem(spec: dict) -> str | None:
    """图表库的版式只在用户点名时用：规格的 grammar、candidates 里写了它、又不是按点名的构图画（那时不查先后，走不到这里）
    就退回，不让它 KeyError，也不让它悄悄参与本篇的排序。"""
    cands = spec.get("candidates")
    listed = [spec.get("grammar"), *(cands if isinstance(cands, list) else [])]
    named = [g for g in dict.fromkeys(g for g in listed if isinstance(g, str)) if g in GRAMMARS_LIBRARY]
    if not named:
        return None
    return ("、".join(_grammar_name(g) for g in named) + " 是图表库里的版式，只在用户在图表库点名时用：用户点名了，"
            "就照他那句话带上 style_ref（layout:版式号/画法）再调；没点名就从本篇可选的构图里挑，candidates 里也别写它")


# 环要有回到起点的流向（10-31 审查 F12：原来只要出现 ring 一词就算，“... sits in the centre of the ring”这类排版句也能过）：
# back into / returns to / loops back，或首尾相接的 "B" follows "A" on the ring
_RING_RELATION = re.compile(r"(?i)\bback into\b|\breturns? to\b|\bloops? back\b|\bcloses? the loop\b"
                            r"|\bfollows\s+[\"“][^\"”]+[\"”]\s+(?:\w+\s+){0,3}on the ring\b")
_MAP_WORDS = re.compile(r"(?i)\bmaps?\b|\bplan\b|\bsite\b|\blayout of\b")


def _grammar_name(g: str) -> str:
    return f"{g}（{GRAMMAR_LABELS_ZH.get(g, g)}）"


def _letter_problem(spec: dict) -> str | None:
    lettered = [s for s in spec.get("strings", []) if _LETTERED_TITLE.match(s)]
    if lettered and spec.get("grammar") != "multi_panel":   # 只按 id 判：mosaic_panels 同在 panels 族，也不许带字母
        return (f"构图 {spec['grammar']} 画成一整张连贯的图，不分字母面板；把这些标号去掉或改成不带字母的小标题："
                + " | ".join(lettered[:4]) + "。只有 multi_panel 才用 (a)(b)")
    return None


def _safety_problem(spec: dict) -> str | None:
    """新构图的安全网（design 2.3）：不为换花样歪曲内容。"""
    g = spec.get("grammar")
    if g == "ring_cycle" and not any(_RING_RELATION.search(r) for r in spec.get("relations") or []):
        return ("ring_cycle（粗环闭环）要真有闭环：relations 里至少写一条回到起点的流向（back into / returns to / loops back，"
                "或首尾相接的 \"B\" follows \"A\" on the ring）；只出现 ring 一词不算；直线流程不画成环，换别的构图")
    if g == "map_canvas" and not _MAP_WORDS.search(spec.get("description", "")):
        return ("map_canvas（底图叠模型）要有真实位置：description 里写明底图（map / plan / site / layout of …）；"
                "没有位置就换构图，不编地图")
    if g == "time_spine" and not spec.get("time_ticks"):
        return ("time_spine（时间脊柱）要写 time_ticks：2–6 个时间刻度，每个都原样在 strings 里（只用规格里的字，不编年份）")
    if g == "cutaway_zoom":
        focus = str(spec.get("focus_object") or "").strip()
        if not focus:
            return ("cutaway_zoom（剖面放大）要写 focus_object：被剖开的那个具体对象的英文名（不超过 60 字符），"
                    "并在 description 里出现")
        if focus.lower() not in spec.get("description", "").lower():
            return f"cutaway_zoom（剖面放大）的 focus_object「{focus}」要在 description 里出现"
    return None


def _used_families(ledger_rows, spec: dict) -> dict:
    used = {}
    for row in ledger_rows:
        if (isinstance(row, dict) and row.get("ok") and row.get("spec_id") != spec.get("id")
                and row.get("grammar") in GRAMMAR_FAMILY):
            used.setdefault(GRAMMAR_FAMILY[row["grammar"]], (row.get("spec_id"), row["grammar"]))
    return used


def _prev_figure(ledger_rows, spec: dict):
    """“上一张图”：账本里别的图（spec_id 不同）、出图成功的，按 time 取最近一行。"""
    rows = [(str(r.get("time") or ""), i, r) for i, r in enumerate(ledger_rows)
            if isinstance(r, dict) and r.get("ok") and r.get("spec_id") != spec.get("id")
            and r.get("grammar") in GRAMMAR_KNOBS]
    return max(rows, key=lambda t: (t[0], t[1]))[2] if rows else None


def _description_problem(spec: dict) -> str | None:
    desc = spec.get("description", "")
    hexes = _HEX_COLOR.findall(desc)
    if hexes:
        return ("description 里不写色值（" + "、".join(hexes[:4]) + "）：颜色只写角色词 the main deep colour / the main mid "
                "colour / the main colour steps / the support colour / the highlight colour / gray / white，物件本色写 "
                "in its own colour，具体颜色由本篇版式风格给")
    hits = _banned_hits(desc)
    if hits:
        return ("description 里不写淡色词（…" + hits[0] + "…）：面板、框、签一律写 white（白底细线），要分区由版式风格给，"
                "颜色上在物件、小图、箭头和细边上")
    return None


def _composition_problem_plain(spec: dict, ledger_rows) -> str | None:
    """没有 house（画廊点名构图、单独调用）：不排先后，只查字母面板、安全网，以及账本里的同篇构图族。"""
    if spec.get("kind") != "method" or spec.get("grammar") not in GRAMMAR_FAMILY:
        return None
    problem = _letter_problem(spec) or _safety_problem(spec)
    if problem:
        return problem
    family = GRAMMAR_FAMILY[spec["grammar"]]
    used = _used_families(ledger_rows, spec)
    if family in used:
        spec_id, grammar = used[family]
        return (f"本篇的 {spec_id} 已经用了「{FAMILY_LABELS[family]}」构图（{grammar}），"
                "同一篇不重复：按内容换一个别的构图族的 grammar")
    return None


def v3_colour_problem(spec: dict) -> str | None:
    """第 3 版本篇收到用户点名的颜色 / 用色方式（colour.user、colour.mood）时的说明（10-31 审查 R6）：上一版的拼法不认
    colour 字段，照画就是悄悄不照用户说的画。退回（不花钱），让对话里的 AI 先问用户要不要换新画法。"""
    colour = spec.get("colour") if isinstance(spec, dict) and isinstance(spec.get("colour"), dict) else {}
    named = [key for key in ("user", "mood") if colour.get(key)]
    if not named:
        return None
    return ("本篇沿用上一版画法（已经有图用它画过），用户点名的颜色 / 用色方式（" + "、".join(f"colour.{k}" for k in named)
            + "）只在新画法里生效：要照用户说的画，先跟用户说一声、用 restyle 换新画法（美赛全自动不换画法）；"
            "不换就把它去掉再画")


def _composition_problem_v3(spec: dict, ledger_rows, house: dict) -> str | None:
    """第 3 版本篇（老项目已经用上一版画法出过图）：原来的规则，构图只在 22 种里选。"""
    problem = v3_colour_problem(spec)
    if problem:
        return problem
    problem = _library_problem(spec)
    if problem:
        return problem
    cands = spec.get("candidates") or []
    newer = [g for g in [spec.get("grammar"), *cands] if g in GRAMMARS_NEW]
    if newer or spec.get("strong"):
        return ("本篇沿用上一版画法（已经有图用它画过），构图从这 22 种里选、不写 strong：" + "、".join(GRAMMARS_V3)
                + "。要换新画法先跟用户说一声")
    if spec.get("kind") != "method" or spec.get("grammar") not in GRAMMAR_FAMILY:
        return None
    problem = _letter_problem(spec)
    if problem:
        return problem
    used = _used_families(ledger_rows, spec)
    if not cands or len(cands) < 3:
        return ("规格要写 \"candidates\"：内容合适的全部构图（至少 3 个，尽量跨不同构图族），"
                "工具按本篇 grammar_order 从中挑；grammar 写挑中的那个")
    expected = next((g for g in house["grammar_order"] if g in cands and GRAMMAR_FAMILY[g] not in used), None)
    if expected is None:
        return "candidates 里的构图族本篇都用过了：再补几个内容合适、且本篇没用过的构图族"
    if spec["grammar"] != expected:
        return (f"按本篇偏好顺序，candidates 里应选 {expected}（「{FAMILY_LABELS[GRAMMAR_FAMILY[expected]]}」）："
                "把 grammar 改成它，并按它的画法重写 description")
    return None


def _composition_problem_v4(spec: dict, ledger_rows, house: dict, prev_row) -> str | None:
    """第 4 版（design 2.2–2.4）：先 strong 后其余，同档里新构图在前、沿用构图在后（10-31 审查 F13，设计稿 4.2 第 4 条：
    新的 8 种用过了才回到沿用的），再按本篇顺序；族不重复；和上一张六个旋钮同 ≥3 个跳过；停用 id 报取代者；新构图的
    安全网。总览图写了 grammar 也走这一套，只是候选多于 1 个时不分强弱、不偏向新构图，只按本篇顺序挑（场景带排最后），
    规格眼下满足不了硬条件的候选不挑（11-16）。"""
    problem = _description_problem(spec)
    if problem:
        return problem
    grammar = spec.get("grammar")
    if not grammar or spec.get("kind") not in ("method", "architecture"):
        return None
    problem = _library_problem(spec)      # 图表库的版式没点名不参与本篇的排序
    if problem:
        return problem
    problem = _letter_problem(spec)
    if problem:
        return problem
    cands = spec.get("candidates")
    if not cands:
        return ("规格要写 \"candidates\"：先按 8 个内容形状问题判强弱，把内容合适的构图都列上（1–12 个，含 grammar），"
                "答“强”的再写进 \"strong\"；工具在同一档里按本篇 grammar_order 排")
    for g in cands:
        if g in GRAMMARS_RETIRED:
            repl = GRAMMARS_RETIRED[g]
            tip = ("；主体是一股流时用 ribbon_flow，前面有现实情境时用 scene_strip" if len(repl) > 1 else "")
            return (f"{_grammar_name(g)} 已由 " + " 或 ".join(_grammar_name(r) for r in repl)
                    + " 取代：候选里改写取代它的那个" + tip)
    used = _used_families(ledger_rows, spec)
    prev = prev_row if isinstance(prev_row, dict) else _prev_figure(ledger_rows, spec)
    prev_knobs = GRAMMAR_KNOBS.get(prev.get("grammar")) if isinstance(prev, dict) else None
    order = list(house["grammar_order"])
    strong = set(spec.get("strong") or [])
    overview = spec.get("kind") == "architecture" and len(cands) > 1
    if overview:
        # 总览图（技术路线图）不分强弱（用户 11-16“路线图不固定骨架”）：美赛这类论文几乎都是“一个核心模型、后面几问都在
        # 用它”，按强弱挑，篇篇都选中主角居中环绕（11-16 A、B、C 三题真跑都是）。只写一个候选的当作用户点名了构图，照旧画它
        if len(cands) < OVERVIEW_MIN_CANDIDATES:
            return (f"总览图（技术路线图）的 candidates 写一个（用户点名了构图时）或至少 {OVERVIEW_MIN_CANDIDATES} 个内容上"
                    "说得通的构图（含 grammar，尽量跨构图族）：总览图不分强弱，工具按本篇顺序挑，每篇的路线图才长得不一样")
        # 11-16 复查：只按本篇顺序挑，不再“新构图优先”（候选里只有一个新构图时永远选它）；场景带对总览图排最后（用户定“少画
        # 场景图”）；眼下满足不了构图硬条件的候选（没写 time_ticks 的时间脊柱、没有回到起点那条关系的粗环……）不挑，免得
        # “该选 X”“要写 time_ticks”来回改，或者为了凑条件编时间刻度
        ranked = sorted(cands, key=lambda g: (g == "scene_strip", order.index(g) if g in order else len(order)))
        unmet = {g: _safety_problem(dict(spec, grammar=g)) for g in ranked}
        if all(unmet.values()):
            return ("总览图的 candidates 眼下都满足不了构图的硬条件：" + "；".join(unmet[g] for g in ranked[:3])
                    + "。内容里真有的就照实补上（不编时间刻度、地图、闭环），没有就换几个说得通、不需要这些条件的构图")
        ranked = [g for g in ranked if not unmet[g]]
    else:
        ranked = sorted(cands, key=lambda g: (0 if g in strong else 1, 0 if g in GRAMMARS_NEW else 1,
                                              order.index(g) if g in order else len(order)))
    expected, look_alike = None, []
    for g in ranked:
        if GRAMMAR_FAMILY[g] in used:
            continue
        if prev_knobs and sum(a == b for a, b in zip(GRAMMAR_KNOBS[g], prev_knobs)) >= GRAMMAR_KNOBS_SAME_MAX:
            look_alike.append(g)
            continue
        expected = g
        break
    if expected is None:
        free = [g for g in order if GRAMMAR_FAMILY[g] not in used and g not in cands][:6]
        head = ("候选里的 " + "、".join(look_alike) + f" 和上一张图（{prev.get('grammar')}）的主角、底、容器、配色、画幅、"
                f"阅读路线有 {GRAMMAR_KNOBS_SAME_MAX} 样以上相同，会撞脸；" if look_alike else
                "candidates 里的构图族本篇都用过了（" + "、".join(FAMILY_LABELS[f] for f in used) + "）；")
        if free:
            return head + "按内容再补几个本篇没用过的构图，可选：" + "、".join(_grammar_name(g) for g in free)
        return head + "本篇能用的构图族都用过了：这张改用 HTML 或 draw.io 画"
    if grammar != expected:
        why = "总览图不分强弱、只按本篇顺序挑" if overview else "按内容强弱和本篇顺序"
        # 11-16 复查：layout_ref（AI 从参考图库挑的构图参考）是照原来的构图挑的，换了构图还带着它，旧骨架和新构图打架
        again = ("；规格里的 layout_ref 是照原来的构图挑的：按新构图重新挑一张（_utils/ref_pick.py candidates 再 use），"
                 "或者去掉 layout_ref" if spec.get("layout_ref") else "")
        return f"{why}，该选 {_grammar_name(expected)}：把 grammar 改成它，并按它的画法重写 description{again}"
    return _safety_problem(spec)


def composition_problem(spec: dict, ledger_rows=(), house: dict | None = None, *, prev_row=None) -> str | None:
    """构图规则；违反时返回给规格作者看的说明（出图前就拦，不发请求、不算次数）。

    - 没有 house（画廊点名构图 fixed_grammar、单独调用）：只查字母面板、新构图安全网、账本里同篇构图族不重复。
    - 第 3 版本篇：原规则（候选至少 3 个，按本篇 grammar_order 排第一、本篇没用过的那一族）；写了新构图或 strong 就退回。
    - 第 4 版本篇：AI 按内容判强弱（strong），工具在同一档里先新构图后沿用构图、再按本篇种子排；族不重复、相邻两张不撞脸、停用 id 报取代者、
      安全网（环要有闭环、地图要有位置、时间脊柱要 time_ticks、剖面要 focus_object）。description 不许写色值和淡色词。
      总览图（候选多于 1 个）不分强弱、只按本篇顺序挑，场景带排最后，跳过眼下满足不了上面那几条硬条件的候选（11-16）。
    """
    ledger_rows = list(ledger_rows or ())
    if house is None:
        return _composition_problem_plain(spec, ledger_rows)
    house = validate_house_style(house)
    if house["version"] == 4:
        return _composition_problem_v4(spec, ledger_rows, house, prev_row)
    return _composition_problem_v3(spec, ledger_rows, house)

# 第 4 版（10-31）：构图语法库 17 种可选 + 不固定的配色（用色方式、每张轮换、护栏）+ 顶刊参考图；老项目已经用第 3 版
# 出过图的照旧画第 3 版（house_style(..., version=3) 逐字节复现）。第 3 版（10-15）：丰满画法加点睛色 + 分区底色。
HOUSE_STYLE_VERSION = 4
# 10-10 用户嫌第一版接入的线稿"没有那么丰满，不像画廊那些"：三档都改成画廊主图常见的丰满画法（种子位不变）
_HS_FILLS = (
    "Tinted-zone look: each group of elements sits on a soft tinted rounded zone with a slightly darker header "
    "strip; the items inside are white cards with thin coloured outlines.",
    "Card look: elements are white rounded cards with thin coloured outlines and a coloured top edge; the "
    "background stays white; exactly one focal element is filled with the accent colour.",
    "Framed-section look: each group is enclosed by a medium-weight coloured outline with its title on a small "
    "coloured tab; inside, pale tinted cards and colourful glyphs.",
)
# 用户可选两种画法（10-10 用户："可以选择两种风格，一个是丰满的一个是之前的那种"）：
#   rich  丰满：浅色分区、领域小插画、彩色数据小图形、胶囊标签（默认）
#   clean 简洁：午前接入时的线稿画法，原话保留；构图规则（不分字母面板、同篇构图族不重复）两种都适用
#   journal 期刊扁平（11-12 用户：学术论文也出图像版方法图，竞赛照旧）：只给学术论文（期刊、会议、学位、课程论文）用。白底细线、
#     主线和关键步骤用本篇数据图的颜色、带少量题目实物小图标；不刻意离期刊色板远一点（竞赛那条护栏不管它，见 _journal_free）
#   11-16 用户（美赛几篇的 AI 图“很像，很容易看出来是我们软件做出来的”，选了“每篇换一种画风”）：再加三种同样丰满、长相不同的
#   inkline   线描点彩：统一墨线勾边、里面留白，只在关键部位点几块颜色，不画框
#   flatshape 块面剪影：不描边，全靠扁平色块和深一档的色块分出部件
#   technical 工程线图：正投影线图、引线标注、直角走线，颜色只标主线和关键部位
#   用户没亲手选画法时（look=auto）按本篇种子从 AUTO_LOOKS 里定一种（auto_look），篇内统一、篇间不同
HOUSE_LOOKS = ("rich", "clean", "journal", "inkline", "flatshape", "technical")
AUTO_LOOKS = ("rich", "inkline", "technical")      # 11-16 用户看了小样选进轮换的三种；块面剪影只在用户亲手选时用
LOOK_NAMES_ZH = {"rich": "丰满插画", "clean": "简洁线稿", "journal": "期刊扁平", "inkline": "线描点彩",
                 "flatshape": "块面剪影", "technical": "工程线图"}
# 一句话生图（不带规格：对话 generate_image、编辑器“生成示意图”、paper-figure 场景图）套本篇第 4 版配色的画法：丰满和 11-16
# 新加的三种（11-16 复查：以前只认丰满，线描点彩、工程线图的项目退回旧外壳）；简洁、期刊扁平照旧外壳。后端
# spec_figures.free_colours 同一个口径
FREE_COLOUR_LOOKS = ("rich", "inkline", "flatshape", "technical")


def auto_look(seed: int) -> str:
    """用户没亲手选画法时本篇用哪一种（11-16）：按种子从 AUTO_LOOKS 里定，同一篇永远是同一种。"""
    digest = hashlib.sha256(f"house-look|{int(seed)}".encode("utf-8")).hexdigest()
    return AUTO_LOOKS[int(digest, 16) % len(AUTO_LOOKS)]
_HS_FILLS_CLEAN = (
    "Line-art look: white fills everywhere; colour appears only in thin strokes, small markers and the single "
    "highlighted element.",
    "Outlined look: shapes are white with thin outlines; elements on the main thread have accent-coloured "
    "outlines, all others gray outlines.",
    "Tinted-group look: related elements sit on pale tinted regions without borders; exactly one focal element "
    "is filled with the accent colour.",
)
# 第 3 版丰满画法：分组的底由 _rich_style_text 的分区行负责，这里只管分组里的方框（不用 card 一词：出图模型会画成带投影的界面卡片）
_HS_FILLS_V3 = (
    "Boxes: white boxes with thin outlines and a slightly darker header strip in their category colour.",
    "Boxes: white boxes with thin coloured outlines and a thin coloured top edge; exactly one focal element is "
    "filled with the accent colour.",
    "Boxes: lightly tinted boxes with thin outlines and titles on small coloured tabs; colourful glyphs inside.",
)
# 黑白配色（PALETTE 为 "mono"）时规格里的颜色词照样写（规程不分配色），这里统一换成灰度。
# 10-15：以前只说"只用黑白灰"，规格写 the highlight colour / the third colour 时出图模型只能自己猜
_MONO_ROLE_WORDS = (
    "The description's colour words map to grays: 'the accent colour' is black, 'the secondary colour' is dark "
    "gray (#555555), 'the third colour' is mid gray (#8C8C8C) and 'the highlight colour' is a black fill with "
    "white text or a thick black outline")
# 第 3 版丰满画法的黑白版方框写法（和 _HS_FILLS_V3 按同一个 fill 旋钮取）
_HS_FILLS_V3_MONO = (
    "Boxes: white boxes with thin black outlines and a light gray header strip.",
    "Boxes: white boxes with thin dark-gray outlines; exactly one focal element is filled with black and carries "
    "white text.",
    "Boxes: very light gray boxes with thin outlines and titles on small dark-gray tabs; gray glyphs inside.",
)
_HS_CORNERS = ("square corners on every box", "slightly rounded corners (about 3 px)",
               "rounded corners (about 8 px)", "pill-shaped small node boxes, square-cornered large regions")
_HS_CONNECTORS = (
    "straight thin arrows with small solid triangular heads",
    "straight medium-weight arrows with solid triangular heads",
    "gently curved thin arrows with small open V-shaped heads",
    "orthogonal connectors with right-angle bends and small solid heads",
)
# {unit}：multi_panel 是 panel，其余构图是 group（一整张图里的分组，不带字母）
_HS_SEPARATORS = (
    "{unit}s separated by generous whitespace only",
    "{unit}s separated by thin light-gray dashed lines",
    "each {unit} title preceded by a short thin {bar} vertical bar; whitespace between {unit}s",
)
_HS_TITLES = (
    "{unit} titles in bold sans-serif (Helvetica-like)",
    "{unit} titles in bold serif (Times-like), all other labels sans-serif",
    "{unit} titles in semibold sans-serif with a thin hairline rule under each title",
)
_HS_STROKES = ("hairline strokes (about 0.6 pt)", "thin strokes (about 0.8 pt)", "regular strokes (about 1 pt)")
_HS_INKS = ("#1F1F1F", "#24292E", "#2E2A26", "#1E2B33")
# 面板标题怎么写：规格作者按本篇格式把标号写进 strings（核对时括号与大小写不影响比对）
_HS_LABELS = ("(a) {title}", "a  {title}", "A  {title}")
_HS_KNOBS = {"fill": len(_HS_FILLS), "corners": len(_HS_CORNERS), "connector": len(_HS_CONNECTORS),
             "separator": len(_HS_SEPARATORS), "label": len(_HS_LABELS), "title": len(_HS_TITLES),
             "stroke": len(_HS_STROKES), "ink": len(_HS_INKS)}

METHOD_AVOID = (
    "STRICTLY AVOID: panel letters such as (a), (b), A or 1 unless the layout above asks for them, numbered circle "
    "badges for steps unless the description asks for them, a row of identical rounded cards, app-style cards with "
    "drop shadows or glossy fills, neon colours, saturated background zones, generic clip-art or stock icons that "
    "the description does not name (gears, documents, magnifiers, light bulbs, map pins, robots, computers, brains, rockets), 3-D, "
    "isometric or perspective views, drop shadows, glow, decorative gradients, textures, photorealism, hand-drawn "
    "or sketchy lines, watercolor, blurred or smudged patches, emoji, logos, a title at the top of the image, a "
    "frame around the whole image, long sentences, double-headed arrows that were not asked for, and any text "
    "that is not in the list.\n"
)
METHOD_AVOID_CLEAN = (
    "STRICTLY AVOID: panel letters such as (a), (b), A or 1 unless the layout above asks for them, numbered circle "
    "badges for steps, a row of identical rounded cards, large pastel boxes around every element, icons or "
    "clip-art (gears, documents, magnifiers, light bulbs, map pins, people, robots, computers, shoes), 3-D, "
    "isometric or perspective views, drop shadows, glow, decorative gradients, textures, photorealism, hand-drawn "
    "or sketchy lines, watercolor, blurred or smudged patches, emoji, logos, a title at the top of the image, a "
    "frame around the whole image, long sentences, double-headed arrows that were not asked for, and any text "
    "that is not in the list.\n"
)


def _hsl_hex(h_deg: float, s: float, l: float) -> str:
    """与 plot_utils.paper_accent / paper-figure-html 的 hsl(H,S%,L%) 同一换算。"""
    r, g, b = colorsys.hls_to_rgb((h_deg % 360) / 360.0, l, s)
    return "#%02X%02X%02X" % (round(r * 255), round(g * 255), round(b * 255))


def _hex_hls(color: str) -> tuple[float, float, float]:
    """#RRGGBB → (色相度数, 明度, 饱和度)。"""
    r, g, b = (int(color[i:i + 2], 16) / 255 for i in (1, 3, 5))
    h, l, s = colorsys.rgb_to_hls(r, g, b)
    return h * 360, l, s


def _hue_gap(a: float, b: float) -> float:
    d = abs(a - b) % 360
    return min(d, 360 - d)


_HS_SECONDARY_SL = ((0.38, 0.44), (0.45, 0.48), (0.52, 0.52))
# 第三色比副色再收一档：10-10 实测 0.52/0.52 落在绿色上是荧光绿（#61C445），顶刊配色要沉稳
_HS_THIRD_SL = ((0.30, 0.40), (0.36, 0.44), (0.42, 0.48))
# 10-15 画廊提取（画廊 40 张高分图逐张看 + 1633 张同类图量化 + PaperBanana 的 NeurIPS 2025 方法图风格指南）：
# 我们的丰满图颜色全压在低饱和中明度（彩色 C* 中位 22，鲜艳色只占画面 0.2%，画廊高分图 4.3%），图与图一个模子。
# 顶会方法图的配色结构是：很淡的多色分区底 + 中高饱和的功能色 + 高饱和只给结果/最终输出。丰满画法改用这个结构：
# 色相规则不变（主色色相 = 本篇 PALETTE，和流程图步骤的 H0 同源；副色、第三色仍取本篇数据图配色），
# 饱和度/明度改成中高饱和、按种子三档（并保证白底对比度），另加点睛色和一套分区底色（或白底 + 彩色虚线框）。
_HS_RICH_ACCENT_SL = ((0.58, 0.40), (0.52, 0.33), (0.64, 0.45))
_HS_RICH_SECONDARY_SL = ((0.60, 0.48), (0.66, 0.45), (0.55, 0.40))
_HS_RICH_THIRD_SL = ((0.50, 0.44), (0.56, 0.48), (0.46, 0.38))
_HS_ZONE_SETS = (
    ("#FBF5E6", "#E9F2FB", "#E7F4EE", "#F2EBF7"),   # 奶油 / 冰蓝 / 薄荷 / 淡紫（PaperBanana 指南的四种分区底）
    ("#FDF0E6", "#E8F0F7", "#EDF5E5", "#F9E9EE"),   # 淡桃 / 雾蓝 / 淡鼠尾草 / 淡玫瑰
    ("#FFF7DA", "#E6F1FA", "#EFE9F8", "#E4F3F2"),   # 柠檬 / 天蓝 / 丁香 / 淡水绿
    ("#F3F3F0", "#E9EFF5", "#F5EEE4", "#ECF2E8"),   # 暖灰 / 石板蓝 / 沙色 / 苔绿（沉稳）
    ("#F5EFFA", "#E9F5EF", "#FFF2E4", "#E9EFFA"),   # 淡紫罗兰 / 薄荷 / 杏色 / 长春花蓝
    ("#F0F6EA", "#FDF1EA", "#EBF0F7", "#F8F1DE"),   # 开心果 / 淡桃 / 雾霾蓝 / 麦色
)
_HS_ZONE_STYLES = ("zones", "zones", "dashed")   # 约三分之二淡彩分区，三分之一白底 + 彩色虚线框（指南：约两成）
_HS_HIGHLIGHTS = ((32.0, 0.88, 0.52), (6.0, 0.80, 0.50), (48.0, 0.90, 0.50), (336.0, 0.78, 0.50),
                  (152.0, 0.62, 0.36), (268.0, 0.55, 0.52))   # 点睛色（色相, 饱和度, 明度）：橙、朱红、金黄、品红、祖母绿、紫罗兰；
# 绿、紫按各自的饱和度明度压住，不出荧光色；
# 与主色、副色、第三色都差 ≥40° 的里按种子挑（只取第一个时，蓝橙配色的论文总落到品红，又撞色；
# 10-15 第四轮 B 题只看前两色时，点睛橙和第三色橙棕撞成一类，图例上分不清"关键输出"和第三类）


def _house_palette(palette, data_colors, seed: int = 0) -> dict:
    """本篇 PALETTE token（[强调色, 浅底] 或 "mono"）+ 数据图配色 → 强调色、副色、浅底、深色。

    副色取数据图配色里第一个与强调色色相相差 ≥40° 的饱和色，饱和度/明度按种子在三档里取，所以示意图和
    本篇数据图同一套颜色、不同论文各不相同；数据图里找不到就取强调色的近补色。
    强调色不在这里改：它与 paper-figure-html 的 --accent 同源（plot_utils.paper_accent），退回 HTML 的图要同色。
    """
    if palette == "mono" or palette is None:
        return {"mode": "mono"}
    if (not isinstance(palette, list) or not palette
            or not all(isinstance(c, str) and _HEX_COLOR.fullmatch(c) for c in palette)):
        raise ValueError('palette 必须是 "mono" 或 [强调色, 浅底]（#RRGGBB）')
    accent = palette[0].upper()
    h_acc, _, _ = _hex_hls(accent)
    tint = palette[1].upper() if len(palette) > 1 else _hsl_hex(h_acc, 0.40, 0.95)
    h_sec = None
    for color in data_colors or []:
        if not (isinstance(color, str) and _HEX_COLOR.fullmatch(color)):
            continue
        h, l, s = _hex_hls(color)
        if s >= 0.2 and 0.15 <= l <= 0.8 and _hue_gap(h, h_acc) >= 40:
            h_sec = h
            break
    if h_sec is None:
        h_sec = (h_acc + 160) % 360
    s_sec, l_sec = _HS_SECONDARY_SL[(seed // 223) % len(_HS_SECONDARY_SL)]
    h_third = _third_hue(h_acc, h_sec, data_colors)
    s_th, l_th = _HS_THIRD_SL[(seed // 229) % len(_HS_THIRD_SL)]
    return {"mode": "color", "accent": accent, "accent_tint": tint,
            "secondary": _hsl_hex(h_sec, s_sec, l_sec), "secondary_tint": _hsl_hex(h_sec, 0.40, 0.94),
            "third": _hsl_hex(h_third, s_th, l_th), "third_tint": _hsl_hex(h_third, 0.40, 0.94),
            "dark": _hsl_hex(h_acc, 0.45, 0.22)}


def _third_hue(h_acc: float, h_sec: float, data_colors=None) -> float:
    """第三色（丰满画法要三类颜色）：数据图配色里第一个与强调色、副色都相差 ≥40° 的饱和色；没有就在色相环上
    取离两者都最远的位置。"""
    for color in data_colors or []:
        if not (isinstance(color, str) and _HEX_COLOR.fullmatch(color)):
            continue
        h, l, s = _hex_hls(color)
        if s >= 0.2 and 0.15 <= l <= 0.8 and min(_hue_gap(h, h_acc), _hue_gap(h, h_sec)) >= 40:
            return h
    return max(((h_acc + d) % 360 for d in range(0, 360, 5)),
               key=lambda h: (min(_hue_gap(h, h_acc), _hue_gap(h, h_sec)), -h))


def _contrast_on_white(color: str) -> float:
    """WCAG 对比度（相对白底）。"""
    def lum(part: str) -> float:
        v = int(part, 16) / 255
        return v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4
    y = 0.2126 * lum(color[1:3]) + 0.7152 * lum(color[3:5]) + 0.0722 * lum(color[5:7])
    return 1.05 / (y + 0.05)


def _readable(h: float, s: float, l: float, ratio: float) -> str:
    """hsl → 色号；白底对比度不到 ratio 就把明度往下压（黄、绿这类亮色相常要压），保证线条和字清楚。"""
    color = _hsl_hex(h, s, l)
    while _contrast_on_white(color) < ratio and l > 0.18:
        l -= 0.02
        color = _hsl_hex(h, s, l)
    return color


def _rich_palette(palette, data_colors, seed: int = 0) -> dict:
    """丰满画法第 3 版配色（10-15 画廊提取）：色相同 _house_palette（主色 = PALETTE 的色相，副色/第三色取本篇数据图配色），
    饱和度/明度改成中高饱和三档（主色白底对比度 ≥4.5、副色/第三色 ≥3）；加点睛色 highlight（只给最终输出/关键结果，
    色相与主色、副色、第三色都错开）、
    一套很淡的分区底色 zones（分组依次用）和分区方式 zone_style（淡彩分区 / 白底彩色虚线框）。"""
    base = _house_palette(palette, data_colors, seed)
    if base["mode"] == "mono":
        return base
    h_acc, h_sec, h_th = (_hex_hls(base[k])[0] for k in ("accent", "secondary", "third"))
    s_a, l_a = _HS_RICH_ACCENT_SL[(seed // 233) % len(_HS_RICH_ACCENT_SL)]
    s_s, l_s = _HS_RICH_SECONDARY_SL[(seed // 223) % len(_HS_RICH_SECONDARY_SL)]
    s_t, l_t = _HS_RICH_THIRD_SL[(seed // 229) % len(_HS_RICH_THIRD_SL)]
    ok = ([c for c in _HS_HIGHLIGHTS if min(_hue_gap(c[0], h_acc), _hue_gap(c[0], h_sec), _hue_gap(c[0], h_th)) >= 40]
          or [c for c in _HS_HIGHLIGHTS if min(_hue_gap(c[0], h_acc), _hue_gap(c[0], h_sec)) >= 40]
          or [_HS_HIGHLIGHTS[3]])   # 三色把合格的全占了才退到只看主色、副色
    h_hl, s_hl, l_hl = ok[(seed // 257) % len(ok)]
    return dict(base, accent=_readable(h_acc, s_a, l_a, 4.5), secondary=_readable(h_sec, s_s, l_s, 3.0),
                third=_readable(h_th, s_t, l_t, 3.0), highlight=_hsl_hex(h_hl, s_hl, l_hl),
                accent_tint=_hsl_hex(h_acc, 0.55, 0.94), secondary_tint=_hsl_hex(h_sec, 0.55, 0.94),
                third_tint=_hsl_hex(h_th, 0.50, 0.94), dark=_hsl_hex(h_acc, 0.50, 0.20),
                zones=list(_HS_ZONE_SETS[(seed // 241) % len(_HS_ZONE_SETS)]),
                zone_style=_HS_ZONE_STYLES[(seed // 251) % len(_HS_ZONE_STYLES)])


def house_style(seed: int, palette=None, data_colors=None, look: str = "rich", *, version: int = HOUSE_STYLE_VERSION,
                family=None) -> dict:
    """本篇版式风格。seed = paper-figure-html 的 SEED；同 seed、同配色输入必得同一结果（不用时间戳）。
    look = 用户选的画法（rich 丰满 / clean 简洁 / journal 期刊扁平）。version=3 逐字节复现上一版（老项目、金样测试用）；
    family = 美赛新建任务手选的流程图风格族 "A" / "B"（锁主色族）/ "R" / "C"（黑白）/ None。"""
    if isinstance(seed, bool) or not isinstance(seed, int) or seed < 0:
        raise ValueError("seed 必须是非负整数（工作区名的 cksum）")
    auto = look == "auto"          # 11-16：用户没亲手选画法，按本篇种子定一种（第 3 版没有新画法，照旧丰满）
    if auto:
        look = auto_look(seed) if version == 4 else "rich"
    if look not in HOUSE_LOOKS:
        raise ValueError("look 只能是 auto（每篇自动换）、" + "、".join(f"{k}（{v}）" for k, v in LOOK_NAMES_ZH.items()))
    if version == 4:
        return _house_style_v4(seed, palette, data_colors, look, family, auto=auto)
    if look not in ("rich", "clean", "journal"):
        raise ValueError("第 3 版只有 rich、clean、journal 三种画法")
    if version != 3:
        raise ValueError("house style 只能新建第 3 版或第 4 版")
    knobs = {
        "fill": seed % 3,                # = TONE
        "corners": (seed // 7) % 4,      # = RADIUS
        "connector": (seed // 11) % 4,   # = ARROW
        "separator": (seed // 17) % 3,   # = SECT
        "label": (seed // 41) % 3,       # ≈ NUMBER
        "title": (seed // 59) % 3,
        "stroke": (seed // 61) % 3,
        "ink": (seed // 113) % 4,        # ≈ INK
    }
    order = list(GRAMMARS_V3)
    random.Random(seed // 127).shuffle(order)   # ≈ GENRE_SEED：同样合适的版式里，本篇先用哪个
    body = {"version": 3, "seed": seed, "look": look, **knobs,
            "palette": (_rich_palette(palette, data_colors, seed) if look == "rich"
                        else _house_palette(palette, data_colors, seed)), "grammar_order": order,
            "panel_label": _HS_LABELS[knobs["label"]]}
    body["id"] = hashlib.sha256(json.dumps(body, sort_keys=True).encode("utf-8")).hexdigest()[:12]
    return body


def validate_house_style(house) -> dict:
    """读回 house_style.json 时校验：旋钮在范围内、颜色合法、版式顺序只含版式库里的 id。

    第 1 版文件（10-10 午前生成，没有第三色、版式库只有 16 种）就地升级成第 3 版：补第三色，把第 3 版的版式按本篇种子
    排在原顺序后面；旋钮、强调色、副色都不变，所以同一篇前后出的图仍是一套风格。
    第 4 版（10-31）：另有 colour_plan（用色方式、锚色……），grammar_order 只含 17 种可选构图。
    """
    if not isinstance(house, dict) or house.get("version") not in (1, 2, 3, 4):
        raise ValueError("house style 文件版本不对，请重新生成")
    for name, size in _HS_KNOBS.items():
        value = house.get(name)
        if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value < size:
            raise ValueError(f"house style 的 {name} 不在范围内")
    pal = house.get("palette")
    if not isinstance(pal, dict) or pal.get("mode") not in ("color", "mono"):
        raise ValueError("house style 的 palette 无效")
    base = ("accent", "accent_tint", "secondary", "secondary_tint", "dark")
    if pal["mode"] == "color" and not all(isinstance(pal.get(k), str) and _HEX_COLOR.fullmatch(pal[k]) for k in base):
        raise ValueError("house style 的颜色无效")
    order = house.get("grammar_order")
    if house["version"] == 4:
        if (not isinstance(order, list) or not order or len(set(map(str, order))) != len(order)
                or not set(order) <= set(GRAMMARS_OFFERED)):
            raise ValueError("house style 的 grammar_order 无效")
    elif not isinstance(order, list) or not order or not set(order) <= set(FIGURE_GRAMMARS):
        raise ValueError("house style 的 grammar_order 无效")
    if house.get("panel_label") not in _HS_LABELS:
        raise ValueError("house style 的 panel_label 无效")
    # 第 1 版文件是线稿时代生成的 → 简洁；第 2 版早期文件没有 look 字段 → 丰满（当时只有丰满）
    look = house.get("look", "clean" if house["version"] == 1 else "rich")
    if look not in HOUSE_LOOKS or (house["version"] != 4 and look not in ("rich", "clean", "journal")):
        raise ValueError("house style 的 look 只能是 " + "、".join(HOUSE_LOOKS) + "（第 3 版只有 rich、clean、journal）")
    if house.get("look") != look:
        house = dict(house, look=look)
    if house["version"] == 4:
        _validate_colour_plan(house.get("colour_plan"))
        if pal["mode"] == "color" and not all(
                isinstance(pal.get(k), str) and _HEX_COLOR.fullmatch(pal[k]) for k in ("third", "third_tint")):
            raise ValueError("house style 的第三色无效")
        missing = [g for g in GRAMMARS_OFFERED if g not in order]
        if missing:   # 以后可选构图变多时，老的第 4 版文件按本篇种子把新的排在后面
            random.Random(int(house.get("seed", 0)) // 127).shuffle(missing)
            house = dict(house, grammar_order=list(order) + missing)
        return house
    if house["version"] == 1:
        house = dict(house, version=3)
        if pal["mode"] == "color":
            h_third = _third_hue(_hex_hls(pal["accent"])[0], _hex_hls(pal["secondary"])[0])
            s_th, l_th = _HS_THIRD_SL[(int(house.get("seed", 0)) // 229) % len(_HS_THIRD_SL)]
            house["palette"] = dict(pal, third=_hsl_hex(h_third, s_th, l_th), third_tint=_hsl_hex(h_third, 0.40, 0.94))
        extra = [g for g in GRAMMARS_V3 if g not in order]
        random.Random(int(house.get("seed", 0)) // 127).shuffle(extra)
        house["grammar_order"] = list(order) + extra
    elif pal["mode"] == "color" and not all(
            isinstance(pal.get(k), str) and _HEX_COLOR.fullmatch(pal[k]) for k in ("third", "third_tint")):
        raise ValueError("house style 的第三色无效")
    if pal["mode"] == "color" and "zones" in pal:
        zones = pal.get("zones")
        if (not isinstance(zones, list) or len(zones) != 4
                or not all(isinstance(z, str) and _HEX_COLOR.fullmatch(z) for z in zones)
                or pal.get("zone_style") not in _HS_ZONE_STYLES
                or not (isinstance(pal.get("highlight"), str) and _HEX_COLOR.fullmatch(pal["highlight"]))):
            raise ValueError("house style 的分区底色或点睛色无效")
    return house


def house_in_use(path, fresh: dict, also_ledger=None):
    """本篇已经用 path 这份版式风格成功出过图时返回 (原文件内容, 出过几张)，再跑 token 块就保留它；否则返回 None。

    10-15：token 块每次都重新生成版式风格，软件中途升级（如第 2 版 → 第 3 版）时，已采用的旧画法图和新图会混在
    同一篇论文里。只认账本里成功出图的记录（背景示意图不用版式风格，不算）；用户改了画法、黑白/彩色或配色族
    （主色色相差 >12°）时照常换新。账本按规程放在版式风格文件旁边（_mcm_ai/AI_IMAGE_LEDGER.jsonl）。
    10-31 审查 R1：对话、画廊画的规格图也会用美赛这份版式风格，记在对话那本账本里（.mh/ai_figures/AI_IMAGE_LEDGER.jsonl）。
    also_ledger 是那本账本（--also-ledger）；不给时，版式风格放在 <工作区>/_mcm_ai/ 里就自己找 <工作区>/.mh/ai_figures/ 的。
    那本只算采用了、图还在 figures/ 里、不是画廊示例、house_style 是这份 id 的行。
    """
    path = Path(path)
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        old = validate_house_style(raw)
    except (OSError, ValueError, TypeError):
        return None
    # 11-16：画法是自动定的（look_auto，用户没亲手选）时，本篇已经用哪种画法出过图就接着用哪种，不在半篇里换画风
    if raw.get("seed") != fresh["seed"] or (old["look"] != fresh["look"] and not fresh.get("look_auto")):
        return None
    po, pf = old["palette"], fresh["palette"]
    if po["mode"] != pf["mode"]:
        return None
    if pf["mode"] == "color" and _hue_gap(_hex_hls(po["accent"])[0], _hex_hls(pf["accent"])[0]) > 12:
        return None
    used = sum(1 for row in read_ledger_rows(path.parent / "AI_IMAGE_LEDGER.jsonl")
               if row.get("ok") is True and row.get("house_style") == raw.get("id")
               and row.get("style") != "paper-schematic")
    if also_ledger is None and path.parent.name == "_mcm_ai":
        also_ledger = path.parent.parent / ".mh" / "ai_figures" / "AI_IMAGE_LEDGER.jsonl"
    if also_ledger:
        used += sum(1 for row in _also_ledger_rows(also_ledger)
                    if row.get("house_style") == raw.get("id") and row.get("style") != "paper-schematic")
    return (raw, used) if used else None


def house_summary(house: dict) -> str:
    if house.get("version") == 4:
        plan = house["colour_plan"]
        look = house.get("look", "rich")
        return (f"HOUSE_STYLE id={house['id']} version=4 look={look} "
                f"mood={plan['mood']}({MOOD_NAMES_ZH[plan['mood']]}) anchor={plan['anchor'] or 'none'} "
                f"second={plan['second'] or 'none'} lock={plan['lock'] or 'none'} "
                f"grammar_order={','.join(house['grammar_order'])} "
                f"look_name={LOOK_NAMES_ZH.get(look, look)}{'（按本篇种子自动定）' if house.get('look_auto') else ''}")
    pal = house["palette"]
    colors = ("mono" if pal["mode"] == "mono"
              else f"accent={pal['accent']} secondary={pal['secondary']} third={pal['third']} "
                   f"tints={pal['accent_tint']},{pal['secondary_tint']},{pal['third_tint']}"
                   + (f" highlight={pal['highlight']} zones={','.join(pal['zones'])} zone_style={pal['zone_style']}"
                      if pal.get("zones") else ""))
    knobs = " ".join(f"{k}={house[k]}" for k in _HS_KNOBS)
    return (f"HOUSE_STYLE id={house['id']} look={house.get('look', 'rich')} {knobs} {colors} "
            f"panel_label=\"{house['panel_label']}\" grammar_order={','.join(house['grammar_order'])}")


def _house_style_text(house: dict, palette=None, *, overview: bool = False, panels: bool = False) -> str:
    """house style → 提示词的 STYLE 段。palette 是图规格自带的 token，优先于 house 的强调色（"mono" 则全黑白）。

    panels=True 只给 multi_panel：分字母面板；其余构图一律写成"一整张连贯的图、不带面板字母"。
    """
    raw_version = house.get("version") if isinstance(house, dict) else None   # 第 1 版会被就地升级成第 3 版，先记下原版本
    house = validate_house_style(house)
    pal = dict(house["palette"])
    if palette == "mono":
        pal = {"mode": "mono"}
    elif isinstance(palette, list) and palette and pal.get("mode") == "color" and not (
            pal.get("zones") and _hue_gap(_hex_hls(palette[0])[0], _hex_hls(pal["accent"])[0]) <= 12):
        # 第 3 版丰满：图规格照规程抄的 PALETTE 是流程图公式的低饱和强调色；同色相时用本篇加深后的主色
        pal["accent"] = palette[0]
        if len(palette) > 1:
            pal["accent_tint"] = palette[1]
    ink = _HS_INKS[house["ink"]]
    mono = pal["mode"] == "mono"
    unit = "panel" if panels else "group"
    separator = _HS_SEPARATORS[house["separator"]].format(unit=unit, bar="black" if mono else "accent-coloured")
    titles = _HS_TITLES[house["title"]].format(unit=unit)
    what = ("an overview figure (\"Figure 1: overview of our approach\")" if overview
            else "a method figure")
    if panels:
        layout = f"- Panels: {separator}; {titles}; each panel letter sits at the top-left of its panel."
    else:
        layout = (f"- Composition: one connected diagram that follows the layout above, with no panel letters such "
                  f"as (a), (b), A or 1 anywhere; {separator}; {titles}, where the description gives titles.")
    if house["look"] in ("clean", "journal"):     # 第 3 版没有期刊扁平的写法，按简洁画（新建的都是第 4 版）
        return _clean_style_text(house, pal, ink, what, layout)
    if pal.get("zones") or (mono and raw_version == 3):
        return _rich_style_text(house, pal, ink, what, layout)
    lines = [
        f"STYLE: {what} drawn by the authors in Adobe Illustrator for a top-venue paper (Nature-family journals, "
        "NeurIPS, ICML, CVPR) and printed 6.5 inches wide. Rich, colourful and carefully finished, yet orderly; it "
        "must look like a real publication figure, not AI art, a poster, a slide or a marketing infographic.",
        f"- Pure white background; crisp flat vector shapes; {_HS_STROKES[house['stroke']]}; "
        f"{_HS_CORNERS[house['corners']]}.",
        "- " + _HS_FILLS[house["fill"]],
        layout,
        f"- Connectors: {_HS_CONNECTORS[house['connector']]}, colour-coded by meaning. Every arrow has exactly one "
        "arrowhead, at its destination end, unless the description explicitly asks for a two-way arrow; feedback "
        "or secondary links are dashed.",
        f"- Text: small sans-serif labels in ink {ink}; all math in italic serif like LaTeX (Computer Modern); "
        "every label readable at print size (about 7 pt or larger); no sentences.",
        # 10-10 实测：画成带森林雪山的小风景时会被判"照片感 / 3D"，所以写死成图标式小插画
        "- Pictures: the real objects named in the description are small flat pictogram-style illustrations (two or "
        "three flat colours, thin dark outlines, a dozen simple shapes at most; no scenery, no shading, no realistic "
        "detail; one consistent style), each placed next to the element it explains; no generic icons.",
        "- Data appear as colourful glyphs (mini-plots, cell strips, bars, heatmap tiles): thin L-shaped axes with "
        "axis labels only; no ticks, no tick numbers, no grids, no legend boxes, no colour bars.",
        "- Solvers and operations appear as pill-shaped tags; key formulas sit in small pale callout boxes.",
    ]
    if mono:
        lines.append("- Colour: black, white and grays only; tell categories apart by line style (solid, dashed, "
                     "dotted), hatching or line weight, never by colour. " + _MONO_ROLE_WORDS + ".")
        lines.append("- Shading, only where the description asks for it: one ramp from white to black.")
    else:
        lines.append(f"- Colour: accent {pal['accent']} for the main thread and the focal element; secondary "
                     f"{pal['secondary']} and third {pal['third']} for the other categories named in the "
                     f"description; pale fills {pal['accent_tint']}, {pal['secondary_tint']} and "
                     f"{pal['third_tint']}; text and outlines ink {ink}; everything else grays. The same colour "
                     "always means the same thing everywhere in the figure. If the description names 'the highlight "
                     f"colour', use the accent {pal['accent']} on that element.")
        lines.append(f"- Heatmaps or density shading, only where the description asks for them: one sequential "
                     f"ramp from white through {pal['accent']} to {pal['dark']}.")
    lines.append("- Fill the canvas evenly with no large empty areas, keeping clear gutters between groups.")
    return "\n".join(lines) + "\n"


def _clean_style_text(house: dict, pal: dict, ink: str, what: str, layout: str) -> str:
    """简洁画法（clean）：午前接入时的线稿原话，只把面板一行换成构图规则那一行。"""
    lines = [
        f"STYLE: {what} drawn by the authors in Adobe Illustrator for a top-venue paper (Nature-family journals, "
        "NeurIPS, ICML) and printed 6.5 inches wide. It must look like a real publication figure, not AI art, "
        "a poster, a slide or a marketing infographic.",
        f"- Pure white background; crisp flat vector shapes; {_HS_STROKES[house['stroke']]}; "
        f"{_HS_CORNERS[house['corners']]}.",
        "- " + _HS_FILLS_CLEAN[house["fill"]],
        layout,
        f"- Connectors: {_HS_CONNECTORS[house['connector']]}. Every arrow has exactly one arrowhead, at its "
        "destination end, unless the description explicitly asks for a two-way arrow; feedback or secondary "
        "links are dashed.",
        f"- Text: small sans-serif labels in ink {ink}; all math in italic serif like LaTeX (Computer Modern); "
        "every label readable at print size (about 7 pt or larger); no sentences.",
        "- Mini-plots: thin L-shaped axes with axis labels only; no ticks, no tick numbers, no grids, no legend "
        "boxes, no colour bars.",
        "- Pictures: only flat outline drawings of the real objects named in the description; no generic icons.",
    ]
    if pal["mode"] == "mono":
        lines.append("- Colour: black, white and grays only; tell categories apart by line style (solid, dashed, "
                     "dotted), hatching or line weight, never by colour. " + _MONO_ROLE_WORDS + ".")
        lines.append("- Shading, only where the description asks for it: one ramp from white to black.")
    else:
        lines.append(f"- Colour: accent {pal['accent']} for the main thread and the single highlight; secondary "
                     f"{pal['secondary']} only for the one contrasting category named in the description; pale "
                     f"fills {pal['accent_tint']} and {pal['secondary_tint']}; everything else ink {ink} and grays. "
                     "The same colour always means the same thing everywhere in the figure. If the description names "
                     f"'the highlight colour', use the accent {pal['accent']}; if it names 'the third colour', use a "
                     "mid gray (#8C8C8C).")
        lines.append(f"- Heatmaps or density shading, only where the description asks for them: one sequential "
                     f"ramp from white through {pal['accent']} to {pal['dark']}.")
    return "\n".join(lines) + "\n"


def _rich_style_text(house: dict, pal: dict, ink: str, what: str, layout: str) -> str:
    """丰满画法第 3 版（10-15 画廊提取 + PaperBanana NeurIPS 2025 方法图风格指南）：
    很淡的多色分区底 + 中高饱和功能色 + 点睛色只给结果；印刷式平面；靠描述里的内容撑满，不加装饰。
    黑白配色（PALETTE 为 "mono"）同一套画法，颜色换成灰度：分区是浅灰底或灰色虚线框（比例同彩色），颜色词映射成灰度。"""
    mono = pal["mode"] == "mono"
    seed = house.get("seed")
    seed = seed if isinstance(seed, int) and not isinstance(seed, bool) and seed >= 0 else 0
    zone_style = _HS_ZONE_STYLES[(seed // 251) % len(_HS_ZONE_STYLES)] if mono else pal.get("zone_style")
    if mono and zone_style == "dashed":
        ground = ("- Groups: white background; each group is enclosed by a thin dashed gray border; a title, when the "
                  "group has one, is in black.")
    elif mono:
        ground = ("- Groups: each group sits on its own very light gray zone (#F4F4F4 or #ECECEC, alternating between "
                  "neighbouring groups); zone shading is background only and never carries meaning.")
    elif zone_style == "dashed":
        ground = ("- Groups: white background; each group is enclosed by a thin dashed border in the colour of the "
                  "category it belongs to (gray when it has none); a title, when the group has one, is in that colour.")
    else:
        ground = (f"- Groups: each group sits on its own very pale zone; use these zone colours for successive "
                  f"groups: {', '.join(pal['zones'])}. Zone colours are backgrounds only and never carry meaning.")
    # 10-15 第四轮：分区让出图模型自己给每列编标题（多出规格之外的字被核对拦下），分区比内容大一圈留成整列空白
    ground += (" A group has a title only when the description names one; never invent group titles. Each zone or "
               "border wraps closely around what it holds, with no large empty part.")
    arrow_tint = "gray shade or dash style" if mono else "category colour"
    pictures = "black, white and two or three grays" if mono else "two or three flat colours"
    glyphs, cells = ("small gray glyphs", "small shaded cells") if mono else ("small colourful glyphs", "small colour cells")
    if mono:
        colour = [
            "- Colour: black, white and grays only, no hue anywhere. " + _MONO_ROLE_WORDS + ", in one or two small "
            "spots; where categories must be told apart, also use line style (solid, dashed, dotted) or hatching; "
            f"text ink {ink}. The same shade always means the same thing everywhere in the figure.",
            "- Heatmaps or density shading, only where the description asks for them: one ramp from white to black.",
        ]
    else:
        colour = [
            f"- Colour: functional colours carry meaning. Accent {pal['accent']} for the main model and the main "
            f"thread; secondary {pal['secondary']} and third {pal['third']} for the other categories named in the "
            f"description (outlines, header text, glyph fills, small tags); their light fills {pal['accent_tint']}, "
            f"{pal['secondary_tint']} and {pal['third_tint']} only inside small elements; the vivid highlight "
            f"{pal['highlight']} only on the final output or the single key result that the description marks with the "
            f"highlight colour, in one or two small spots; text ink {ink}; everything else grays. The same colour "
            "always means the same thing everywhere in the figure.",
            f"- Heatmaps or density shading, only where the description asks for them: one sequential ramp from white "
            f"through {pal['accent']} to {pal['dark']}.",
        ]
    lines = [
        f"STYLE: {what} drawn by the authors in Adobe Illustrator for a top-venue paper (Nature-family journals, "
        "NeurIPS, ICML, CVPR) and printed 6.5 inches wide. Rich and information-dense yet orderly, like the method "
        "figures of top papers: every group is packed with labelled items, small data or structure glyphs and math "
        "symbols, and the main path reads at a glance. It must look like a real publication figure, not AI art, a "
        "poster, a slide, an app screen or a marketing infographic.",
        f"- Print-flat vector rendering: crisp solid fills and {_HS_STROKES[house['stroke']]}; absolutely no drop "
        f"shadows, glows, gradients, bevels or 3-D lighting on boxes, so every box looks printed on paper, not like "
        f"an app card; {_HS_CORNERS[house['corners']]}.",
        ground,
        "- " + (_HS_FILLS_V3_MONO if mono else _HS_FILLS_V3)[house["fill"]],
        layout,
        f"- Connectors: {_HS_CONNECTORS[house['connector']]}. The main flow is solid dark gray; feedback, optional "
        f"or auxiliary links are dashed; an arrow takes a {arrow_tint} only when the description gives it one. "
        "Where the description names what an arrow carries, write that short label on the arrow. Every arrow has "
        "exactly one arrowhead, at its destination end, unless the description explicitly asks for a two-way "
        "arrow.",
        f"- Text: small sans-serif labels in ink {ink}, module names bold and details regular; all math in italic "
        "serif like LaTeX (Computer Modern); every label at least 6.5 pt at print size; no sentences.",
        f"- Pictures: the real objects named in the description are small flat pictogram-style illustrations ({pictures}, "
        "thin dark outlines, a dozen simple shapes at most; no scenery, no shading, no realistic detail; one "
        "consistent style), each placed next to the element it explains; no generic icons.",
        f"- Data and structure appear as {glyphs}, only where the description asks for them: flat grids for "
        f"matrices, rows of {cells} for state vectors or sequences, a few offset stacked sheets for many samples, "
        "scenarios or time steps, cylinders for data stores, smooth distribution curves, heatmap tiles, small network "
        "graphs, map outlines, and mini-plots with thin L-shaped axes and axis labels only (no ticks, tick numbers, "
        "grids, legend boxes or colour bars).",
        "- Solvers and operations appear as pill-shaped tags; key formulas sit in small light callout boxes; a "
        "legend strip, when the description asks for one, runs along the bottom edge in a single row.",
        *colour,
        "- Density: a compact rectangular layout without dead zones; fill the space with the described content "
        "(labelled items, glyphs, formulas), never with decorative filler; do not add mini-plots, icons, badges or "
        "pictures that the description does not ask for; a box that the description gives only a title is a "
        "compact title box, with no empty body under the title.",
    ]
    return "\n".join(lines) + "\n"

def _avoid_for(house: dict | None) -> str:
    return (METHOD_AVOID_CLEAN if house is not None and validate_house_style(house)["look"] in ("clean", "journal")
            else METHOD_AVOID)


def default_house_style() -> dict:
    """没有本篇 house style 时（单独调用、旧调用方）的中性默认：种子 0、旧合同的蓝橙两色、第 3 版画法（行为不变）。"""
    return house_style(0, ["#4C72B0", "#E4ECF6"], ["#DD8452"], version=3)


# 中文图（规格 "lang": "zh"，10-30）：文字清单后加一句逐字照写，风格段加一行中文字体。字体口径同中文 HTML 图
# （paper-figure-html 0 节硬约束 4：无衬线用雅黑 / 思源黑体，衬线标题用宋体；西文、数字仍用西文字体）。英文图不加。
ZH_TEXT_RULE = (
    "The Chinese strings are Simplified Chinese: draw every Chinese character exactly as written, stroke by stroke, "
    "with no missing, extra, swapped or look-alike characters and no traditional forms; Latin letters, digits and "
    "math stay exactly as written.")


def _zh_font_line(house: dict | None = None) -> str:
    line = ("- Chinese text: Simplified Chinese labels in a clean sans-serif CJK typeface like Microsoft YaHei or "
            "Noto Sans SC (Source Han Sans), every stroke crisp, complete and legible at print size; Latin letters and "
            "digits in the Western sans-serif of the other labels; all math in italic serif like LaTeX.")
    if house is not None and house.get("title") == 1:   # 标题是衬线体（Times 一类）时，中文标题配宋体
        line += " Group titles use a bold Song typeface (SimSun-like) for their Chinese characters."
    return line + "\n"


def _build_spec_prompt_v3(spec: dict, *, reference: bool = False, house: dict | None = None) -> str:
    """第 3 版（和没有 house）的拼法，一字不改：图意描述 + 版式 + 唯一允许的文字清单 + 风格合同 + 禁用清单。

    method 图（每问流程图、原理图）一律用 house style；architecture 总览图给了 house 就用 house，
    否则保持原合同；schematic 背景图保持原合同。
    """
    spec = validate_spec(spec)
    parts = [WIREFRAME_INSTRUCTION] if reference else []
    parts.append("FIGURE: " + spec["description"])
    ratio = parse_aspect(spec["target_aspect"]) if spec.get("target_aspect") and spec["kind"] != "method" else None
    if ratio is not None and ratio >= 1.3 and not reference:   # 照线框重绘时版面由线框定，不再叫它铺满
        # 10-15：总览图提示词里不写画布比例时，5 张里 3–4 张画成 1.5:1，补白到 2:1 后左右各空约 13%
        parts.append(f"CANVAS: one wide landscape figure about {round(ratio, 1):g} times as wide as it is tall; "
                     "spread the content over the full width, with no empty strip at the left or right edge.")
    if spec.get("grammar"):
        parts.append(f"LAYOUT GRAMMAR ({spec['grammar']}): {FIGURE_GRAMMARS[spec['grammar']]}")
    zh = spec.get("lang") == "zh"
    parts.append(PAPER_TEXT_RULE + "\n" + "\n".join(f'- "{s}"' for s in spec["strings"])
                 + ("\n" + ZH_TEXT_RULE if zh else ""))
    if spec["kind"] == "method":
        panels = spec.get("grammar") == "multi_panel"
        house = house or default_house_style()
        parts.append(_house_style_text(house, spec.get("palette"), panels=panels)
                     + (_zh_font_line(house) if zh else "") + _avoid_for(house))
    elif spec["kind"] == "architecture" and house is not None:
        parts.append(_house_style_text(house, spec.get("palette"), overview=True)
                     + (_zh_font_line(house) if zh else "") + _avoid_for(house))
    else:
        parts.append(_paper_style(spec["kind"], spec.get("palette")) + (_zh_font_line() if zh else "") + PAPER_AVOID)
    return "\n\n".join(parts)


def build_spec_prompt(spec: dict, *, reference: bool = False, house: dict | None = None, colours: dict | None = None) -> str:
    """旧签名保留：= build_spec_prompts(...)["text_only"]；reference=True 仍是照线框重绘。"""
    return build_spec_prompts(spec, house=house, colours=colours, wireframe=reference)["text_only"]


def build_paper_prompt(user_prompt: str, style: str, *, reference: bool = False) -> str:
    """没有图规格时套用论文风格合同（不注入 legacy 的"配色自由搭配"后缀）。"""
    parts = [WIREFRAME_INSTRUCTION] if reference else []
    parts.append("FIGURE: " + user_prompt.strip())
    avoid = PAPER_AVOID_3D_CLEAN_BASE if style == "paper-3d-clean-base" else PAPER_AVOID
    parts.append(PAPER_STYLES[style] + avoid)
    return "\n\n".join(parts)


# ============================================================
# 第 4 版画法（2026-10-31）：不固定的配色 + 拼法 + 核对 + 顶刊参考图
# ============================================================
# 依据 D:/Modex-work/fig1031/design_internalize.md（img1030 第 4 版构图 + v4b 配色综合；用户 10-31："两套都可以看看能不能
# 综合一套完美的就是不固定随机的呢然后详细内化进去"）。
# - 每篇按种子抽一种用色方式（mood）；每张在 v4b 的数值框里按“house id + 图名”随机取主色、配角、点睛，相邻两张主色桶不同、
#   点睛同篇不重复；第一次画就把结果写进账本（pin），重画同一张颜色不跳。
# - 护栏（出图前、不花钱）：v4b 数值框、离 8 套期刊色板 ΔE76 ≥ 8、对比度、全图有彩色相 ≤ 3、不许淡彩、红绿不配对。
# - 判断交给写规格的 AI（题材色、气质、配角管什么、点睛给谁、物件本色）：代码只按色名查色相、套数值框、查重。

MOODS = ("crisp", "vivid", "graybase", "frost")
MOOD_NAMES_ZH = {"crisp": "白底细线", "vivid": "白底浓彩", "graybase": "中性浅灰分区", "frost": "单色冷灰框"}
# 每篇抽中的概率（整数权重）。用户看了小样不喜欢哪种，把它改成 0 就不再抽到。frost 只在主色是冷色时可用。
MOOD_WEIGHTS = {"crisp": 30, "vivid": 30, "graybase": 25, "frost": 15}
TEMPERS = ("deep", "earthy", "bright", "quiet")   # 深沉 / 大地 / 明亮 / 素雅：规格没写时用本篇默认
# 色名 → (LCh 色相, 彩度系数)；色相 None 是中性色。写规格的 AI 按题材自己选名字（判断在 AI，代码不看题目内容）
SUBJECT_HUES = {
    "leaf green": (135, 1.0), "olive": (105, 1.0), "moss": (120, 1.0), "forest green": (145, 1.0), "jade": (168, 1.0),
    "pine": (158, 1.0), "sage": (125, 0.6), "teal": (195, 1.0), "sea teal": (208, 1.0), "gray teal": (222, 0.5),
    "steel blue": (260, 1.0), "slate blue": (258, 0.5), "cobalt": (272, 1.0), "navy": (282, 1.0), "indigo": (290, 1.0),
    "stage blue": (279, 1.0), "plum": (325, 1.0), "eggplant": (317, 1.0), "wine": (16, 1.0), "claret": (10, 1.0),
    "brick": (40, 1.0), "rust": (42, 1.0), "terracotta": (46, 1.0), "copper": (50, 1.0), "sienna": (52, 0.9),
    "carrot": (55, 1.0), "ochre": (70, 1.0), "wood brown": (70, 0.6), "brass": (79, 1.0), "gold": (80, 1.0),
    "mustard": (88, 1.0), "khaki": (85, 0.5), "graphite": (None, 0.0),
}
OBJECT_COLOURS = {**SUBJECT_HUES, "chili red": (40, 1.0), "eggplant purple": (317, 1.0), "mushroom brown": (60, 0.4),
                  "leaf": (122, 1.0), "wood": (78, 1.0), "steel": (250, 0.4), "sea": (215, 0.5),
                  "sand ground": (80, 0.3), "light gray": (None, 0.0), "dark gray": (None, 0.0)}
# 物件本色自己的深浅（L*、C* 区间；10-31 审查 F6：以前一律 L* 32–58、C* 20–40，茄子出成淡紫、辣椒出成橙粉、金币出成土棕、
# 木地板太暗、写 light gray 的票出成深灰）。数值按 v4b 定稿实测（茄子 #4F305E L*26、辣椒 #A54530 L*42 C*50、金币 #C9A23A
# L*68 C*57、木地板 #C4AA81 L*71、篮球 #93502A L*41、蘑菇 #9B8170 L*56 C*15、青菜 #768F3A L*56、票和地图 #D9D9D9 L*87）。
# 不在表里的按原来的框（L* 32–58、C* 20–40 乘彩度系数）。
OBJECT_TONES = {
    "eggplant purple": ((22, 32), (26, 36)), "eggplant": ((22, 32), (26, 36)), "plum": ((24, 34), (24, 34)),
    "chili red": ((38, 46), (44, 54)), "brick": ((36, 46), (34, 46)), "rust": ((38, 46), (38, 50)),
    "mushroom brown": ((50, 60), (10, 18)), "leaf": ((48, 58), (36, 48)), "leaf green": ((44, 56), (34, 46)),
    "wood": ((62, 72), (18, 28)), "wood brown": ((44, 56), (20, 30)), "gold": ((60, 70), (45, 57)),
    "brass": ((52, 62), (32, 44)), "copper": ((38, 46), (36, 46)), "sand ground": ((66, 76), (10, 18)),
    "steel": ((45, 58), (6, 14)), "sea": ((45, 60), (10, 20)),
    "light gray": ((82, 88), (0, 1)), "dark gray": ((30, 40), (0, 1.5)), "graphite": ((24, 34), (0, 2)),
}
# 点睛池（LCh 中心；取的时候 L*±3、C*±4、h±6° 抖动再夹回框）：数值取自 v4b 定稿实测；第 4 版彩度高的洋红、紫罗兰、宝蓝、天青不进池
HIGHLIGHT_POOL = {
    "carrot": (50, 56, 55), "rust": (42, 52, 42), "claret": (36, 43, 10), "ochre_gold": (60, 54, 81),
    "amber": (59, 56, 79), "stage_blue": (37, 42, 279), "cool_blue": (58, 40, 262), "jade": (46, 38, 162),
    "plum": (36, 36, 330), "deep_teal": (50, 32, 198),   # 深青：v4b 的 L*40 C*34 在 sRGB 里到不了（最高 C*25），抬到 L*50
}
HIGHLIGHT_NAMES_ZH = {"carrot": "胡萝卜橙", "rust": "铁锈朱", "claret": "暗红", "ochre_gold": "赭金", "amber": "电量金",
                      "stage_blue": "舞台灯蓝", "cool_blue": "冷气蓝", "jade": "翠玉", "plum": "梅紫", "deep_teal": "深青",
                      "solid_main": "主色深档实心签"}
# 没有锚色、第二色、题材色时的主色色相（避开期刊色板的红 29–40°、绿 138–176°、蓝 245–293° 主色）。10-31 审查 F7：
# 去掉 322、344 两个紫红（紫红一带最容易出淡紫、豆沙粉）；起点按本篇种子定（同篇一套），不按每张图的种子
FALLBACK_HUES = (8, 50, 70, 92, 112, 126, 190, 206, 222, 302)
# 紫红一带（LCh 285–360°、0–25°）：中档、配角压到 L* ≤ 50，台阶最浅一档压到 L* 60–67（10-31 审查 F7：同一个数值框落到这一带，
# 台阶最浅一档会出淡紫 #BDA9C3、配角会出豆沙粉 #C07B90，都过得了“L* ≥ 80 且 C* ≥ 4”的淡彩护栏）
_PURPLE_RED_L_MAX = 50.0


def _purple_red(h) -> bool:
    return h is not None and (h % 360 >= 285 or h % 360 <= 25)
# 常见“期刊配色”成品色板（palette_v4b.py:60–70）：每个有彩色离它们 ΔE76 ≥ 8，不硬套期刊色板（用户 10-29）
JOURNAL_PALETTES = {
    "NPG": "#E64B35 #4DBBD5 #00A087 #3C5488 #F39B7F #8491B4 #91D1C2 #DC0000 #7E6148 #B09C85",
    "AAAS": "#3B4992 #EE0000 #008B45 #631879 #008280 #BB0021 #5F559B #A20056 #808180",
    "NEJM": "#BC3C29 #0072B5 #E18727 #20854E #7876B1 #6F99AD #FFDC91 #EE4C97",
    "Lancet": "#00468B #ED0000 #42B540 #0099B4 #925E9F #FDAF91 #AD002A #ADB6B6",
    "JAMA": "#374E55 #DF8F44 #00A1D5 #B24745 #79AF97 #6A6599 #80796B",
    "JCO": "#0073C2 #EFC000 #868686 #CD534C #7AA6DC #003C67 #8F7700 #3B3B3B #A73030 #4A6990",
    "Okabe-Ito": "#E69F00 #56B4E9 #009E73 #F0E442 #0072B2 #D55E00 #CC79A7",
    "tab10": "#1F77B4 #FF7F0E #2CA02C #D62728 #9467BD #8C564B #E377C2 #7F7F7F #BCBD22 #17BECF",
}
JOURNAL_MIN_DE = 8.0
# 角色的 L*、C* 总框（palette_v4b.py:50–57，印刷感：深一点、彩度适中，不要糖果色和荧光）
ROLE_LIMITS = {
    "main_deep": {"L": (18, 42), "C": (18, 48)},
    "main_mid": {"L": (38, 62), "C": (20, 52)},
    "support": {"L": (35, 62), "C": (12, 56)},
    "highlight": {"L": (30, 66), "C": (30, 62)},
    "partition_gray": {"L": (93, 97), "C": (0, 1.5)},
    "ink": {"L": (8, 22), "C": (0, 6)},
}
# 按用色方式取的子区间（design 3.5）：calm = crisp / graybase / frost
_V4_BOXES = {
    "calm": {"main_deep": ((22, 38), (18, 36)), "main_mid": ((40, 58), (20, 38)), "support": ((38, 60), (12, 34)),
             "highlight": ((30, 66), (30, 50))},
    "vivid": {"main_deep": ((20, 36), (28, 48)), "main_mid": ((40, 58), (32, 52)), "support": ((38, 60), (26, 52)),
              "highlight": ((30, 66), (40, 62))},
}
# 提示词里允许出现、但不在每张配色里的固定中性色（底图两档灰和灰线、白、深灰、背景图合同的灰）
_V4_FIXED_NEUTRALS = frozenset({"#FFFFFF", "#F2F2F2", "#F3F3F3", "#F4F4F4", "#E3E3E3", "#B5B5B5", "#9E9E9E", "#C8C8C8",
                                "#666666", "#E6E6E6", "#4A4A4A"})
# 拼完提示词就查的淡色词（AVOID 段不算；同一分句里前面有否定词的不算）
BANNED_PROMPT_WORDS = re.compile(r"(?i)\bpale\b|\bpalest\b|\btints?\b|\btinted\b|pastel|sand-coloured|\bmaple|parchment"
                                 r"|\bcream|\bbeige|colour areas|light formula box|lightly tinted")
_BANNED_NEGATION = re.compile(r"(?i)\b(?:no|never|not|nothing|without|unless)\b")
# 只用文字那份不许提到附图（和 feat1029/gallery_images/gen_refs.py 一字不差）
ATTACH_RE = re.compile(r"(?i)\battach(?:ed|ment)\b|\breference (?:image|picture|figure)\b|\binput image\b")
_PT_RE = re.compile(r"\b(\d+(?:\.\d+)?)\s?pt\b")
V4_PROMPT_MAX_CHARS = 12000
# 照参考图画的图（11-15 晚，用户：复杂粗细都可以）字多、写得细：提示词放宽到 30000 字符（GPT Image 收 32000）
V4_LOOK_PROMPT_MAX_CHARS = 30000
# 照参考图画（11-15 晚）：spec.reference_image 写项目里的一张图。起初只认「参考图」文件夹里、图号是参考图库的那种
# （小写字母、数字、点、短横线）；11-18 用户：“能不能把参考图代入啊，兔子两只都不像”——他自己传的照片文件名带下划线，
# 在写法这一关就被退回，改了名也过不了“必须是参考图库里那张”。现在项目里的图片都行，写相对路径。这里只看写法
# （不许绝对路径、盘符、..、反斜杠、控制字符），文件在不在、是不是链接、能不能读由后端和 prepare_reference 核
OWN_IMAGE_SUFFIXES = (".png", ".jpg", ".jpeg", ".webp")
OWN_IMAGE_PATH_MAX = 300
# 一句话生图带用户的图（不按规格画）：不补白边，只把长边缩到这几档里第一个能压进 _REF_OWN_SENT_BYTES 的（照片存成 PNG 很大）
_REF_OWN_LONG_SIDES = (1536, 1280, 1024, 896, 768, 640, 512)
_REF_OWN_SENT_BYTES = 3 * 1024 * 1024 + 512 * 1024
_REF_OWN_MAX_PIXELS = 60_000_000
_REF_OWN_LICENSE = "user"


def own_image_path(value) -> bool:
    """reference_image 的写法对不对：项目里一张图片的相对路径（见 OWN_IMAGE_SUFFIXES）。"""
    if not isinstance(value, str) or not 0 < len(value) <= OWN_IMAGE_PATH_MAX:
        return False
    if value != value.strip() or "\\" in value or ":" in value or value.startswith("/") or any(ord(c) < 32 for c in value):
        return False
    parts = value.split("/")
    if any(part in ("", ".", "..") for part in parts):
        return False
    return value.lower().endswith(OWN_IMAGE_SUFFIXES)
# AI 从参考图库挑的构图参考（11-16，用户：“参考图打散”“自己去画廊里面挑合适的”）：spec.layout_ref = {"id": 参考图库图号,
# "borrow": 英文一句借它哪种排法}；图由 _utils/ref_pick.py use 拷进 _mcm_ai/refs/<图号>.png，旁边有出处登记 <图号>.json。
# 只借构图骨架（和软件登记的顶刊参考图同一段 _V4_REFERENCE_FRAME），颜色、画风、内容照本篇
# Both the AI gallery and the longer journal/DOI slugs from the CNS index are valid.
_LAYOUT_REF_ID = re.compile(r"[a-z0-9](?:[a-z0-9-]|[.](?![.])){1,78}[a-z0-9]")
_LAYOUT_REFS_DIR = Path("_mcm_ai") / "refs"
# 出图后本机量色核对的门槛（比 v4b 目标宽一倍左右，只拦明显的回潮；design 6.3）
AUDIT_LIMITS = {
    "long_side": 600, "flat_win": 5, "flat_tol": 12,
    "tint_px_all_max": 0.05,          # 彩色淡底（平涂、L*≥80、4≤C*<30）占全图
    "single_tint_region_max": 0.02,   # 单块彩色淡底
    "tint_hues_max": 1,               # 淡彩底色相（每 30° 一桶、占全图 ≥0.5% 才算一种）≥2 种判不过
    "tint_hue_min_share": 0.005,
    "pale_img_max": 0.10,             # 淡彩像素（不管平不平）
    "border_frac": 0.02,              # 画布四周这么宽的边框
    "border_ok_min": 0.5,             # 边框里白（底图、介质贴边的构图：白或中性灰）至少占这么多
    "frost_de": 6.0, "medium_de": 8.0, "user_ground_de": 8.0,
    # 冷灰总面积（防整页冷灰）。10-31 审查 F8：按铺冷灰的那一块分开给——场景条约占三分之一高（v4b zh1 实测 0.153），
    # FIGURE 点名的那一块可能是大面板（第 4 版 en3 那块实测约 0.207）；别的（没有冷灰区却量出冷灰）照旧 0.18
    "frost_area_max": {"default": 0.18, "scene": 0.30, "frost_one": 0.35},
    # 只提醒。10-31 审查 F9：“可能偏素”的门槛从 0.08 提到 0.11（v4b 最素的定稿也有 0.12–0.13），另加饱和像素下限
    # （C* ≥ 25、25 ≤ L* ≤ 85 占全图；v4b 定稿 0.020–0.095，底图那种主要是灰的 0.008）
    "content_ink_min": 0.11, "sat_px_min": {"default": 0.015, "map": 0.005},
    "sat_c95_max": 72.0, "n_hue_max": 3.5, "gray_cast_max": 3.0,
    "neutral_px_max": {"default": 0.15, "one": 0.35, "scene": 0.40, "map": 0.75, "medium": 0.25},
    # 黑白图上有颜色（11-03）：C* ≥ 15 的像素占全图超过 0.5% 判不过。真图：黑白定稿 C* 最大 5.5，这一档 0；按计划上色的定稿
    # 这一档最少也有 2%。提示词层的颜色词自查不穷尽，这一道才是硬判据。黑白版式里用户点名了颜色（gray_rest）的，
    # 色相离计划色 40° 以外才算，只提醒
    "mono_hue_c_min": 15.0, "mono_hue_px_max": 0.005, "mono_hue_plan_deg": 40.0,
    # 没计划的淡彩框（11-03，只提醒、不判不过）：现有淡底口径（L* ≥ 80、按大块算）漏的那一档，主色冲淡出来的小胶囊、小框。
    # 平涂、L* ≥ 70、6 ≤ C* < 30、离这张图所有有色计划色 ΔE > 10；4 连通的一块占全图 ≥ 0.2% 才算一块，≥ 2 块或合计 ≥ 0.8% 才提醒。
    # 实测（67 张，修改记录 11-03）：单独一小块的多半是数据小图里的色块，不凭一块就提醒；C* 4–6 的是接近中性灰的物件，不算；
    # 样本少、门槛离实测那张不远（胶囊离最浅台阶色差 12.8），先不判不过
    "unplanned_tint_l_min": 70.0, "unplanned_tint_c_min": 6.0, "unplanned_tint_de": 10.0, "unplanned_tint_block_min": 0.002,
    "unplanned_tint_blocks_warn": 2, "unplanned_tint_all_warn": 0.008,
}
_REFS_DIR = Path(__file__).resolve().parent / "figure_refs"
_REF_LICENSES = ("CC BY 4.0", "CC BY 3.0")
_REF_MAX_SOURCE_BYTES = 25 * 1024 * 1024
# 本机工具代理收的上限（和后端 newapi_direct_http 的 MAX_REFERENCE_PNG_BYTES、MAX_MULTIPART_BYTES 同值，这份工具会拷进
# 技能进程的 _utils、引不到后端模块，由测试核对两边一致）：单张参考图 PNG、整个带图请求体
_REF_MAX_SENT_BYTES = 4 * 1024 * 1024
_LOCAL_EDITS_MAX_BODY = 8 * 1024 * 1024
# 美赛全自动这类技能进程（_utils/gpt_image.py，10-31 G2）带不带顶刊参考图：后端按 spec_figures 的开关和接入方式算好，
# 写进这个环境变量（claude_runner）。"on" 才带；"off" / "key_mode" / "proxy" 是不带的原因；没有这个变量（不是软件派的
# 任务、或者老后端）一律只用文字，免得 Key 模式悄悄发带图请求（11-03 实测 Key 模式的网关会把它挡下，见
# web/backend/services/spec_figures.py 的 REFS_KEY_MODE）。
FIGURE_REFS_ENV = "MODEX_FIGURE_REFS"
# "ticket"：算出来该带，但后端没能给这一步的生图票据另开带图接口（10-31 审查 S1：后端代理那一侧也按开关把住）
_RUNTIME_REF_REASONS = ("off", "key_mode", "proxy", "ticket")
# 带图请求被明确拒、没进计价的状态码（和 gen_refs、后端 newapi_images / editor_images 同一组）：当场改发只用文字的那份
EDITS_UNSUPPORTED_STATUSES = frozenset({404, 405, 413, 415})
# 带图请求被上游拦截页挡下（11-03 实测：某些上游网关把 multipart 的 /v1/images/edits 当攻击，
# 回 403 网页，到不了模型、不扣钱）：也当“这条网关不接带图请求”，改发只用文字的那份。只认 403 且回的是网页：经本机代理
# 认代理写进 error.code 的固定标记（和后端 cli_gateway_proxy.UPSTREAM_PAGE_CODE 同值，代理认出上游回的是 HTML 才写，
# 不认中文原话），直连看响应体是不是 HTML（looks_like_block_page）。网关自己回的 403 / 401 JSON 照旧报错。
# 账本 ref.fallback 记 BLOCK_PAGE_FALLBACK（和后端 editor_images 同值；http_ 开头，24 小时内这个模型照样不再带图）
UPSTREAM_PAGE_CODE = "upstream_error_page"
BLOCK_PAGE_FALLBACK = "http_403_page"
_EDITS_REFUSED_SECONDS = 24 * 3600          # 账本里 24 小时内回过“不接带图请求”的模型，这次直接只用文字
# 参考图没带上的原因（命令行打印、账本 ref.fallback；和后端 spec_figures._REF_WHY 同一套代码，别的 http_<状态码> 另说）
REF_WHY_ZH = {
    "none": "这种构图没配参考图",
    "missing": "参考图素材不在（_utils/figure_refs/ 没拷进来）",
    "bad_file": "参考图文件核对没过（sha256、尺寸或许可不对）",
    "off": "参考图开关关着",
    "key_mode": "Key 模式的生图网关会把带参考图的请求挡下（实测过），所以只用文字；构图和配色照常",
    "proxy": "积分模式现在走本机代理的回滚通路，只转文字生图",
    "refused_before": "生图服务 24 小时内回过不接带图请求",
    BLOCK_PAGE_FALLBACK: "生图服务前面的网关把带参考图的请求挡下了（没到模型、没扣费），当场改发了只用文字的那份",
    "runtime": "这次运行没开带图请求",
    "ticket": "本机代理还够不着带图接口（后端没放行），没发出去",
    "old_style": "本篇沿用上一版画法",
    "wireframe": "这张是线框重绘，不另带顶刊参考图",
    "prompt_check": "带参考图那份提示词自查没过（多半是加上参考图说明后太长）",
    "local_check": "本机代理核对带图请求没过（参考图或请求体不对、太大），没发出去",
}
_V4_MAX_DRAWS = 24
_V4_HEADS = ("small solid triangular heads", "solid triangular heads", "small open V-shaped heads", "small solid heads")
_V4_TITLE_WORDS = ("bold sans-serif", "bold serif", "semibold sans-serif")
_V4_FAMILY_COLOURS = {"A": ["#A37043", "#F7F2ED"], "B": ["#435CA3", "#EDF0F7"]}   # 美赛流程图 A 暖棕 / B 靛蓝
_V4_FAMILY_ALIASES = {"0": "A", "1": "B", "2": "C", "A": "A", "B": "B", "C": "C", "R": "R"}
# 保底配色：24 次重抽都没过护栏时用（测试钉住它本身满足全部护栏）
_V4_FALLBACK = {"hue": 226.0, "main_deep": "#044E5D", "main_mid": "#368094", "support": "#8F6A3B",
                "highlight": "#8C2D3F", "highlight_key": "claret"}
_MONO_V4 = {"main_deep": "#262626", "main_mid": "#5E5E5E", "steps": ["#D0D0D0", "#A6A6A6", "#737373", "#404040"],
            "support": "#8C8C8C", "support2": "#B4B4B4", "ink": "#222222", "gray": "#F3F3F3", "hairline": "#C8C8C8", "line_gray": "#9E9E9E",
            "medium_top": "#B8B8B8", "medium_deep": "#A3A3A3"}


# ---------- 颜色换算（sRGB D65 ↔ CIELAB；和 img1030 measure_fills_v4b.hex_lab 同一套公式） ----------

def _srgb_lin(v: float) -> float:
    v /= 255.0
    return v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4


_SRGB_LIN = tuple(_srgb_lin(i) for i in range(256))


def _rgb_lab(r: int, g: int, b: int) -> tuple:
    rl, gl, bl = _SRGB_LIN[r], _SRGB_LIN[g], _SRGB_LIN[b]
    x = (0.4124564 * rl + 0.3575761 * gl + 0.1804375 * bl) / 0.95047
    y = 0.2126729 * rl + 0.7151522 * gl + 0.0721750 * bl
    z = (0.0193339 * rl + 0.1191920 * gl + 0.9503041 * bl) / 1.08883

    def f(t):
        return t ** (1 / 3) if t > 216 / 24389 else (24389 / 27 * t + 16) / 116
    fx, fy, fz = f(x), f(y), f(z)
    return 116 * fy - 16, 500 * (fx - fy), 200 * (fy - fz)


def _hex_lch(color: str) -> tuple:
    """#RRGGBB → (L*, C*, h°)。"""
    L, a, b = _rgb_lab(int(color[1:3], 16), int(color[3:5], 16), int(color[5:7], 16))
    return L, math.hypot(a, b), (math.degrees(math.atan2(b, a)) + 360) % 360


def _lab_rgb(L: float, a: float, b: float) -> tuple:
    eps, kappa = 216 / 24389, 24389 / 27
    fy = (L + 16) / 116
    fx, fz = fy + a / 500, fy - b / 200
    xr = fx ** 3 if fx ** 3 > eps else (116 * fx - 16) / kappa
    yr = fy ** 3 if L > kappa * eps else L / kappa
    zr = fz ** 3 if fz ** 3 > eps else (116 * fz - 16) / kappa
    x, y, z = xr * 0.95047, yr, zr * 1.08883
    lin = (3.2404542 * x - 1.5371385 * y - 0.4985314 * z,
           -0.9692660 * x + 1.8760108 * y + 0.0415560 * z,
           0.0556434 * x - 0.2040259 * y + 1.0572252 * z)

    def gamma(v):
        return 12.92 * v if v <= 0.0031308 else 1.055 * v ** (1 / 2.4) - 0.055
    return tuple(gamma(v) * 255 for v in lin)


def _lch_hex(L: float, C: float, h: float) -> str:
    """LCh → #RRGGBB；出了 sRGB 色域就降彩度（色相、明度不动）。"""
    C = max(0.0, C)
    while True:
        a, b = C * math.cos(math.radians(h)), C * math.sin(math.radians(h))
        rgb = _lab_rgb(L, a, b)
        if all(-0.5 <= v <= 255.5 for v in rgb) or C <= 0:
            return "#%02X%02X%02X" % tuple(min(255, max(0, round(v))) for v in rgb)
        C = max(0.0, C - 0.5)


def _de76(c1: str, c2: str) -> float:
    l1 = _rgb_lab(int(c1[1:3], 16), int(c1[3:5], 16), int(c1[5:7], 16))
    l2 = _rgb_lab(int(c2[1:3], 16), int(c2[3:5], 16), int(c2[5:7], 16))
    return math.dist(l1, l2)


_JOURNAL_LIST = tuple(c for seq in JOURNAL_PALETTES.values() for c in seq.split())


def _journal_de(color: str) -> float:
    """离 8 套期刊色板里最近一色的 ΔE76。"""
    return min(_de76(color, j) for j in _JOURNAL_LIST)


def _journal_free(house) -> bool:
    """期刊扁平画法（look=journal）不管“离期刊色板 ΔE76 ≥ 8”这条护栏（11-12 用户：期刊风和本篇数据图同色系，本篇数据图
    常常就是期刊色板）；丰满、简洁（竞赛）照旧拦。"""
    return isinstance(house, dict) and house.get("look") == "journal"


def _journal_far(color: str, free: bool = False) -> bool:
    return free or _journal_de(color) >= JOURNAL_MIN_DE


def _hue_bucket(h: float) -> str:
    return f"h{int((h % 360) // 30) * 30}"


def _is_cool(h: float) -> bool:
    return 195 <= h % 360 <= 290


def _red_green(h1: float, h2: float) -> bool:
    """一个红（LCh 340–50°）一个绿（110–175°）：不用红绿配对区分两类。"""
    def red(h):
        return h % 360 < 50 or h % 360 >= 340

    def green(h):
        return 110 <= h % 360 < 175
    return (red(h1) and green(h2)) or (green(h1) and red(h2))


def _pale_hex(color: str) -> bool:
    L, C, _ = _hex_lch(color)
    return L >= 80 and C >= 4


def _clamp(v: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, v))


def _norm_name(name) -> str:
    return " ".join(str(name or "").lower().split())


# ---------- 本篇版式风格第 4 版：用色方式、锚色 ----------

def _v4_colour_plan(seed: int, palette, data_colors, family) -> dict:
    """本篇层的配色计划（design 3.3）：锚色、第二色、用色方式、默认气质、点睛池起点、锁定的流程图风格族。
    锚色 = 本篇 PALETTE 的主色：数据图主色、手选的 A / B 族色，都没有时是后端按本篇种子取的那一色（“本篇色”）。
    10-31 审查 F3：以前没有数据图时锚色留空，同一篇的图没有共同的颜色，相邻两张换桶时每隔一张换成一个和题目无关的
    随机色相；现在本篇色当锚色参与轮换，也用来满足“每张至少一处锚色”。"""
    mono = palette == "mono" or palette is None
    lock = family if family in ("A", "B") and not mono else None
    data = [c for c in (data_colors or []) if isinstance(c, str) and _HEX_COLOR.fullmatch(c)]
    anchor = None
    if not mono and isinstance(palette, list) and palette and _HEX_COLOR.fullmatch(str(palette[0])):
        anchor = palette[0].upper()
    second = None
    if anchor:
        h_anchor = _hex_lch(anchor)[2]
        for color in data:
            L, C, h = _hex_lch(color)
            if C >= 20 and 25 <= L <= 85 and _hue_gap(h, h_anchor) >= 40:
                second = color.upper()
                break
    frost_ok = bool(anchor) and lock != "A" and _is_cool(_hex_lch(anchor)[2])
    weights = [(m, int(MOOD_WEIGHTS.get(m, 0))) for m in MOODS if m != "frost" or frost_ok]
    weights = [(m, w) for m, w in weights if w > 0]
    mood = "crisp"
    total = sum(w for _, w in weights)
    if total:
        r = (seed // 263) % total
        for m, w in weights:
            if r < w:
                mood = m
                break
            r -= w
    return {"mood": mood, "anchor": anchor, "second": second, "temper": TEMPERS[(seed // 269) % len(TEMPERS)],
            "highlight_start": (seed // 271) % len(HIGHLIGHT_POOL), "lock": lock, "frost_ok": frost_ok}


def _house_style_v4(seed: int, palette, data_colors, look: str, family, *, auto: bool = False) -> dict:
    fam = _V4_FAMILY_ALIASES.get(str(family).upper()) if family is not None else None
    if family is not None and fam is None:
        raise ValueError('family 只能是 "A"、"B"、"R"、"C"（或美赛的 0、1、2、R）')
    if fam == "C":
        palette = "mono"
    elif fam in ("A", "B") and not (isinstance(palette, list) and palette):
        palette = list(_V4_FAMILY_COLOURS[fam])
    knobs = {"fill": seed % 3, "corners": (seed // 7) % 4, "connector": (seed // 11) % 4, "separator": (seed // 17) % 3,
             "label": (seed // 41) % 3, "title": (seed // 59) % 3, "stroke": (seed // 61) % 3, "ink": (seed // 113) % 4}
    order = list(GRAMMARS_OFFERED)
    random.Random(seed // 127).shuffle(order)
    base = _house_palette(palette, data_colors, seed)
    if base["mode"] == "color":   # 只给老调用方的兼容摘要（背景图、house_in_use 比色相）；浅底一律中性灰，不再出现淡彩
        base = dict(base, accent_tint="#F3F3F3", secondary_tint="#F3F3F3", third_tint="#F3F3F3")
    body = {"version": 4, "seed": seed, "look": look, **knobs, "palette": base,
            "colour_plan": _v4_colour_plan(seed, palette, data_colors, fam), "grammar_order": order,
            "panel_label": _HS_LABELS[knobs["label"]]}
    if auto:
        body["look_auto"] = True        # 画法是按本篇种子自动定的（11-16），不是用户选的
    body["id"] = hashlib.sha256(json.dumps(body, sort_keys=True).encode("utf-8")).hexdigest()[:12]
    return body


def _validate_colour_plan(plan) -> None:
    if not isinstance(plan, dict) or plan.get("mood") not in MOODS or plan.get("temper") not in TEMPERS:
        raise ValueError("house style 的 colour_plan 无效")
    for key in ("anchor", "second"):
        value = plan.get(key)
        if value is not None and not (isinstance(value, str) and _HEX_COLOR.fullmatch(value)):
            raise ValueError(f"house style 的 colour_plan.{key} 无效")
    start = plan.get("highlight_start")
    if isinstance(start, bool) or not isinstance(start, int) or not 0 <= start < len(HIGHLIGHT_POOL):
        raise ValueError("house style 的 colour_plan.highlight_start 无效")
    if plan.get("lock") not in (None, "A", "B") or not isinstance(plan.get("frost_ok"), bool):
        raise ValueError("house style 的 colour_plan 锁定族无效")


def house_version(house) -> int:
    """读回后的版本号（第 1 版文件升级后算 3）。"""
    return int(validate_house_style(house)["version"])


def house_with_look(house, look: str) -> dict:
    """本篇第 4 版版式风格换一种画法的副本（11-16 复查：画廊、图表库点名的画法只管这一张，配色、构图顺序照本篇那份）。
    和用同样的输入、按这种画法新建的那份一模一样（id 也一样）；去掉 look_auto（这种画法是点名的，不是按种子定的）。"""
    house = validate_house_style(house)
    if house["version"] != 4:
        raise ValueError("只有第 4 版版式风格能换画法")
    if look not in HOUSE_LOOKS:
        raise ValueError("look 只能是 " + "、".join(f"{k}（{v}）" for k, v in LOOK_NAMES_ZH.items()))
    body = {key: value for key, value in house.items() if key not in ("id", "look_auto")}
    body["look"] = look
    body["id"] = hashlib.sha256(json.dumps(body, sort_keys=True).encode("utf-8")).hexdigest()[:12]
    return body


def _is_v4(house) -> bool:
    return isinstance(house, dict) and house.get("version") == 4


# ---------- 规格新字段 colour（AI 写，可以整段不写） ----------

_COLOUR_KEYS = ("subject", "temper", "main_from", "support", "support_for", "support2_for", "highlight_on", "steps_for",
                "objects", "mood", "user")


def _validate_colour_field(colour) -> None:
    if colour is None:
        return
    if not isinstance(colour, dict):
        raise ValueError("图规格 colour 必须是 JSON 对象")
    extra = [k for k in colour if k not in _COLOUR_KEYS]
    if extra:
        raise ValueError("图规格 colour 只认这些字段：" + "、".join(_COLOUR_KEYS) + "；多了：" + "、".join(map(str, extra)))

    def name_ok(key, table):
        value = colour.get(key)
        if value is not None and (not isinstance(value, str) or _norm_name(value) not in table):
            raise ValueError(f"图规格 colour.{key} 只能用色名表里的名字：" + "、".join(table))
    name_ok("subject", SUBJECT_HUES)
    name_ok("support", SUBJECT_HUES)
    if colour.get("subject") and SUBJECT_HUES[_norm_name(colour["subject"])][0] is None:
        raise ValueError("图规格 colour.subject 不能是中性色（graphite）：主色要有色相")
    if colour.get("temper") is not None and colour["temper"] not in TEMPERS:
        raise ValueError("图规格 colour.temper 只能是 " + "、".join(TEMPERS))
    if colour.get("main_from") is not None and colour["main_from"] not in ("anchor", "second", "subject"):
        raise ValueError("图规格 colour.main_from 只能是 anchor、second 或 subject")
    if colour.get("main_from") == "subject" and not colour.get("subject"):
        raise ValueError("图规格 colour.main_from 写了 subject，就要写 colour.subject")
    if colour.get("mood") is not None and colour["mood"] not in MOODS:
        raise ValueError("图规格 colour.mood 只能是 " + "、".join(MOODS) + "（只在用户点名用色方式时写）")
    for key in ("support_for", "support2_for", "highlight_on", "steps_for"):
        value = colour.get(key)
        if value is not None and (not isinstance(value, str) or not value.strip() or len(value) > 80
                                  or any(ord(c) < 32 for c in value) or _HEX_COLOR.search(value)
                                  or _HAN_CHAR.search(value)):
            raise ValueError(f"图规格 colour.{key} 要写 1–80 字符的英文短语，不写色值")
    objects = colour.get("objects")
    if objects is not None:
        if not isinstance(objects, list) or len(objects) > 6:
            raise ValueError("图规格 colour.objects 最多 6 个")
        for item in objects:
            if (not isinstance(item, dict) or set(item) - {"name", "colour", "medium"}
                    or not isinstance(item.get("name"), str) or not item["name"].strip() or len(item["name"]) > 60
                    or _HAN_CHAR.search(item["name"]) or _HEX_COLOR.search(item["name"])
                    or not isinstance(item.get("colour"), str) or _norm_name(item["colour"]) not in OBJECT_COLOURS
                    or not isinstance(item.get("medium", False), bool)):
                raise ValueError("图规格 colour.objects 每项是 {\"name\": 英文名, \"colour\": 色名表里的名字, "
                                 "\"medium\": true/false}；色名：" + "、".join(OBJECT_COLOURS))
        if sum(1 for item in objects if item.get("medium")) > 2:
            raise ValueError("图规格 colour.objects 里的介质（medium）最多 2 个")
    user = colour.get("user")
    if user is not None:
        if not isinstance(user, dict) or set(user) - {"main", "support", "highlight", "ground", "note"}:
            raise ValueError("图规格 colour.user 只认 main、support、highlight、ground、note")
        for key in ("main", "support", "highlight", "ground"):
            if user.get(key) is not None and not (isinstance(user[key], str) and _HEX_COLOR.fullmatch(user[key])):
                raise ValueError(f"图规格 colour.user.{key} 要写 #RRGGBB")
        if user.get("note") is not None and (not isinstance(user["note"], str) or len(user["note"]) > 200):
            raise ValueError("图规格 colour.user.note 最多 200 字")


# ---------- 每张的配色（design 3.3 每张层；结构见 3.8 节） ----------

def _spec_key(spec: dict) -> str:
    if spec.get("id"):
        return str(spec["id"])
    return "_" + hashlib.sha256(str(spec.get("description", "")).encode("utf-8")).hexdigest()[:10]


# FIGURE 自己点名的那一块浅灰区（10-31 审查 F1）：graybase / frost 只在 description 里写了这句时才铺那一块（哪一块由
# FIGURE 定），没写就全白——以前按构图固定挑一块（中心圆里、环心、大面板……），和 FIGURE 写的 white inside 打架
LIGHT_ZONE_PHRASE = "on the one light zone that the Colours line gives"
_LIGHT_ZONE = re.compile(r"(?i)\bthe one light zone\b")
# FIGURE 用了“第二配角”却没写 support2_for：自动给第二配角（10-31 审查 F5）
_SECOND_SUPPORT = re.compile(r"(?i)\bsecond support colou?r\b")


def _figure_flags(spec: dict) -> dict:
    """description 里会改变这张配色结构的说法：点名浅灰区、用了第二配角。"""
    desc = str(spec.get("description") or "")
    colour = spec.get("colour") if isinstance(spec.get("colour"), dict) else {}
    return {"zone": bool(_LIGHT_ZONE.search(desc)),
            "support2": bool(_SECOND_SUPPORT.search(desc)) and not colour.get("support2_for")}


def _colour_pin(house: dict, spec: dict, sample: bool) -> str:
    def dump(value):
        return json.dumps(value, sort_keys=True, ensure_ascii=False)
    raw = f"{house['id']}|{_spec_key(spec)}|{bool(sample)}|{dump(spec.get('colour'))}|{dump(spec.get('palette'))}"
    flags = _figure_flags(spec)
    # description 里点名浅灰区、用了第二配角时配色结构不同：另算一份（只改别的描述，pin 照旧不变、颜色不跳）
    raw += ("|zone1" if flags["zone"] else "") + ("|support2" if flags["support2"] else "")
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:12]


def _colours_valid(c) -> bool:
    if not isinstance(c, dict) or c.get("v") != 1 or c.get("mode") not in ("color", "mono"):
        return False
    hexes = [c.get("main_deep"), c.get("main_mid"), c.get("highlight"), c.get("ink"), c.get("gray"), c.get("hairline"),
             c.get("line_gray")]
    lists = (c.get("steps"), c.get("support"))
    return (all(isinstance(x, str) and _HEX_COLOR.fullmatch(x) for x in hexes)
            and all(isinstance(lst, list) and lst and all(isinstance(x, str) and _HEX_COLOR.fullmatch(x) for x in lst)
                    for lst in lists)
            and c.get("zone") in ("none", "scene", "map", "medium", "gray_one", "frost_one", "user")
            and c.get("highlight_mode") in ("accent", "fill_only", "solid_main"))


def _colour_rows(rows) -> list:
    """账本行里带合法 colours 的，按 time 排（没有 time 的按原顺序）。"""
    out = [(str(r.get("time") or ""), i, r) for i, r in enumerate(rows or ())
           if isinstance(r, dict) and _colours_valid(r.get("colours"))]
    return [r for _, _, r in sorted(out, key=lambda t: (t[0], t[1]))]


def _anchor_ok(h: float, anchor_h) -> bool:
    """主色色相 h 下，锚色还能不能出现在这张图里：主色本身接近锚色（≤40°），或锚色能当配角（≥62° 且不红绿配对）。"""
    if anchor_h is None:
        return True
    gap = _hue_gap(h, anchor_h)
    return gap <= 40 or (gap >= 62 and not _red_green(h, anchor_h))


def _push_from_anchor(h: float, anchor_h) -> float:
    """主色离锚色 40–62° 时（锚色当不了配角、主色又不算锚色）往外推到 62°。"""
    if anchor_h is None:
        return h % 360
    gap = _hue_gap(h, anchor_h)
    if 40 < gap < 62:
        sign = 1 if ((h - anchor_h) % 360) < 180 else -1
        return (anchor_h + sign * 62) % 360
    return h % 360


def _v4_main_choice(plan: dict, colour: dict, kind, prev_bucket, paper_seed: int, user_main,
                    prefer_cool: bool = False, journal: bool = False) -> tuple:
    """→ (main_from, 基础色相, 彩度系数, 是否按轮换选的)。prefer_cool：单色冷灰框的篇，轮换时先试冷色来源。
    本篇自己的颜色来源（锚色、第二色、题材色）都和上一张同一个桶时，留在同一个桶、只换深浅和配角，不换成和题目无关的
    随机色相（10-31 审查 F3）；一个来源都没有才从 FALLBACK_HUES 里取，起点按本篇种子（paper_seed），同篇一套。
    journal（期刊扁平画法，11-12）：和本篇数据图同色系——主色一律取锚色（数据图主色），没有才取第二色、题材色，
    相邻两张不换桶（不轮换）；都没有按本篇种子取一个固定色相，整篇一个主色。"""
    anchor_h = _hex_lch(plan["anchor"])[2] if plan.get("anchor") else None
    if user_main:
        return "user", _hex_lch(user_main)[2], 1.0, False
    if plan.get("lock") and anchor_h is not None:
        return "family", anchor_h, 1.0, False
    subj = _norm_name(colour.get("subject")) if colour.get("subject") else None
    subj_h, subj_f = SUBJECT_HUES.get(subj, (None, 1.0)) if subj else (None, 1.0)
    if journal:
        explicit = colour.get("main_from")
        if explicit == "subject" and subj_h is not None:
            return "subject", _push_from_anchor(subj_h, anchor_h), subj_f, False
        if explicit == "second" and plan.get("second"):
            return "second", _push_from_anchor(_hex_lch(plan["second"])[2], anchor_h), 1.0, False
        if anchor_h is not None:
            return "anchor", anchor_h, 1.0, False
        if plan.get("second"):
            return "second", _hex_lch(plan["second"])[2], 1.0, False
        if subj_h is not None:
            return "subject", subj_h, subj_f, False
        return "fallback", float(FALLBACK_HUES[paper_seed % len(FALLBACK_HUES)]), 1.0, False
    cands = {}
    if anchor_h is not None:
        h = anchor_h
        if subj_h is not None and kind != "architecture":      # 题材把锚色往自己那边拉，最多 40°；总览图不拉
            d = ((subj_h - anchor_h + 180) % 360) - 180
            h = (anchor_h + _clamp(d, -40, 40)) % 360
        cands["anchor"] = (h, 1.0)
    if plan.get("second"):
        cands["second"] = (_push_from_anchor(_hex_lch(plan["second"])[2], anchor_h), 1.0)
    if subj_h is not None:
        cands["subject"] = (_push_from_anchor(subj_h, anchor_h), subj_f)
    explicit = colour.get("main_from")
    if explicit in cands:
        return explicit, cands[explicit][0], cands[explicit][1], False
    order = ("anchor", "subject", "second") if kind == "architecture" else ("subject", "second", "anchor")
    if prefer_cool:
        order = sorted(order, key=lambda n: 0 if n in cands and _is_cool(cands[n][0]) else 1)
    for name in order:
        if name in cands:
            h, f = cands[name]
            if (prev_bucket is None or _hue_bucket(h) != prev_bucket) and (name == "anchor" or _anchor_ok(h, anchor_h)):
                return name, h, f, True
    for name in order:
        if name in cands and (name == "anchor" or _anchor_ok(cands[name][0], anchor_h)):
            return name, cands[name][0], cands[name][1], False
    start = paper_seed % len(FALLBACK_HUES)
    hues = [float(FALLBACK_HUES[(start + k) % len(FALLBACK_HUES)]) for k in range(len(FALLBACK_HUES))]
    if prefer_cool:
        hues.sort(key=lambda x: 0 if _is_cool(x) else 1)
    for h in hues:
        if (prev_bucket is None or _hue_bucket(h) != prev_bucket) and (
                anchor_h is None or (_hue_gap(h, anchor_h) >= 62 and not _red_green(h, anchor_h))):
            return "fallback", h, 1.0, True
    return "fallback", float(FALLBACK_HUES[start]), 1.0, True


def _temper(L: float, C: float, temper: str) -> tuple:
    if temper == "deep":
        L -= 4
    elif temper == "earthy":
        C *= 0.8
    elif temper == "bright":
        C, L = C + 6, L + 3
    elif temper == "quiet":
        C *= 0.7
    return L, C


def _draw_role(rng, role: str, box: dict, temper: str, h: float, factor: float = 1.0, c_max=None, tries: int = 6,
               journal_free: bool = False) -> str:
    """在角色框里随机取一个色；就地多抽几次，避开期刊色板（ΔE76 < 8；期刊扁平画法不避，journal_free）和出了框的
    （色域里压彩度后可能掉出框）。"""
    (l0, l1), (c0, c1) = box[role]
    lim = ROLE_LIMITS[role]
    color = None
    for _ in range(tries):
        L, C = rng.uniform(l0, l1), rng.uniform(c0, c1)
        L, C = _temper(L, C, temper)
        C *= factor
        L = _clamp(L, *lim["L"])
        C = _clamp(C, *lim["C"])
        if c_max is not None:
            C = max(lim["C"][0], min(C, c_max))
        color = _lch_hex(L, C, h)
        aL, aC, _ = _hex_lch(color)
        if (_journal_far(color, journal_free) and lim["L"][0] - 0.5 <= aL <= lim["L"][1] + 0.5
                and lim["C"][0] - 0.5 <= aC <= lim["C"][1] + 0.5):
            break
    return color


def _darken_to(color: str, ratio: float, l_min: float) -> str:
    L, C, h = _hex_lch(color)
    while _contrast_on_white(color) < ratio and L > l_min:
        L -= 1
        color = _lch_hex(L, C, h)
    return color


def _tame_purple_red(color: str) -> str:
    """紫红一带的配角压到 L* ≤ 50（10-31 审查 F7：冷色主色配出的第二配角 #C07B90 是豆沙粉）；别的色相原样。"""
    L, C, h = _hex_lch(color)
    if C >= 8 and _purple_red(h) and L > _PURPLE_RED_L_MAX:
        return _lch_hex(_PURPLE_RED_L_MAX, C, h)
    return color


def _hue_families(hues) -> int:
    reps = []
    for h in hues:
        if all(_hue_gap(h, r) > 30 for r in reps):
            reps.append(h)
    return len(reps)


def _v4_draw(rng, ctx: dict) -> dict:
    """一次随机取值（护栏不过就用同一个随机序列再取，结果可复现）。"""
    box, temper = ctx["box"], ctx["temper"]
    if ctx["main_from"] in ("family", "user"):
        jitter = 0.0
    else:   # 题材色 ±8°（design 3.3），其余来源 ±4°：小幅抖动，好在护栏不过时换个值
        jitter = rng.uniform(-8, 8) if ctx["main_from"] == "subject" else rng.uniform(-4, 4)
    h = (ctx["base_h"] + jitter) % 360
    if ctx["main_from"] != "anchor":
        h = _push_from_anchor(h, ctx["anchor_h"])
    free = bool(ctx.get("journal_free"))
    deep = _darken_to(_draw_role(rng, "main_deep", box, temper, h, ctx["factor"], journal_free=free), 7.0, 18)
    mid = _draw_role(rng, "main_mid", box, temper, h, ctx["factor"], journal_free=free)
    dL, dC, _ = _hex_lch(deep)
    mL, mC, _ = _hex_lch(mid)
    if mL < dL + 10:
        mid = _lch_hex(min(62.0, dL + 10), mC, h)
        mL, mC, _ = _hex_lch(mid)
    if _purple_red(h) and mL > _PURPLE_RED_L_MAX:   # 紫红一带中档不亮过 L* 50（不出珊瑚红、豆沙粉）
        mid = _lch_hex(max(_PURPLE_RED_L_MAX, dL + 8), mC, h)
    mid = _darken_to(mid, 3.0, 38)
    mL, mC, _ = _hex_lch(mid)
    n_steps = 4 if ctx["grammar"] in ("ribbon_flow", "time_spine") else rng.choice((3, 4))
    light_L, light_C = rng.uniform(*((60, 67) if _purple_red(h) else (70, 78))), dC * rng.uniform(0.35, 0.55)
    steps = [_lch_hex(light_L + (dL - light_L) * i / (n_steps - 1), light_C + (dC - light_C) * i / (n_steps - 1), h)
             for i in range(n_steps - 1)] + [deep]
    # 配角：主色不是锚色时先用锚色（每张至少一处锚色），再第二色、规格点名的配角、按种子离主色 90–180°
    sources = []
    if ctx["anchor_h"] is not None and ctx["main_from"] not in ("anchor", "family"):
        sources.append(("anchor", ctx["anchor_h"], 1.0))
    if ctx["second_h"] is not None:
        sources.append(("second", ctx["second_h"], 1.0))
    if ctx["support_name"]:
        sh, sf = SUBJECT_HUES[ctx["support_name"]]
        if sh is not None:
            sources.append(("named", float(sh), sf))
    for _ in range(6 if ctx["support2"] else 3):
        sources.append(("seeded", (h + rng.uniform(90, 180) * rng.choice((-1, 1))) % 360, 1.0))
    chosen = []
    for name, sh, sf in sources:
        if (_hue_gap(sh, h) >= 62 and not _red_green(sh, h)
                and all(_hue_gap(sh, c[1]) >= 40 for c in chosen)):
            chosen.append((name, sh, sf))
            if len(chosen) == (2 if ctx["support2"] else 1):
                break
    support, support_neutral, anchor_in = [], False, None
    if ctx["main_from"] == "family" or (ctx["anchor_h"] is not None and _hue_gap(h, ctx["anchor_h"]) <= 40):
        anchor_in = "main"
    if chosen:
        name, sh, sf = chosen[0]
        support.append(_tame_purple_red(_draw_role(rng, "support", box, temper, sh, sf, c_max=mC - 4,
                                                   journal_free=free)))
        if name == "anchor":
            anchor_in = anchor_in or "support"
    if ctx["support2"]:
        neutral_ok = len(support) == 1 and anchor_in == "main"
        if (neutral_ok and rng.random() < 0.2) or len(chosen) < 2:   # 找不到第二个合适色相时也用中性深灰，不加新色相
            v = rng.randint(0x5E, 0x6A)
            support.append("#%02X%02X%02X" % (v, v, v))
            support_neutral = True
        else:
            support.append(_tame_purple_red(_draw_role(rng, "support", box, temper, chosen[1][1], chosen[1][2],
                                                       c_max=mC - 4, journal_free=free)))
    chroma_supports = [s for s in support if _hex_lch(s)[1] >= 8]
    # 点睛：池子从本篇起点轮，同篇不重复；20% 用主色深档实心签（只在素一点的用色方式里）；两个有彩配角时一律实心签。
    # 池子里合适的都被本篇别的图用过时也改用实心签，不重复同一个点睛色（10-31 多种子统计：按方案退到“只和上一张不同”
    # 时 300 篇里 7% 有重复，全在浓彩篇）
    hl, hl_key, hl_mode = deep, "solid_main", "solid_main"
    force_solid = len(chroma_supports) >= 2
    if not force_solid and not (ctx["mood"] != "vivid" and rng.random() < 0.2):
        keys = list(HIGHLIGHT_POOL)
        start = ctx["highlight_start"]
        order = [keys[(start + k) % len(keys)] for k in range(len(keys))]
        picked = None
        used_hex = ctx["used_highlight_hexes"]

        def near_used(key):   # 赭金和电量金几乎同色：和本篇用过的点睛 ΔE < 12 也算用过
            return any(_de76(_lch_hex(*HIGHLIGHT_POOL[key]), u) < 12 for u in used_hex)
        avoid = {k for k in keys if k in ctx["used_highlights"] or near_used(k)}
        lim = ROLE_LIMITS["highlight"]
        (bl0, bl1), (bc0, bc1) = box["highlight"]
        for key in order:
            if key in avoid:
                continue
            cL, cC, ch = HIGHLIGHT_POOL[key]
            cand = _lch_hex(_clamp(cL + rng.uniform(-3, 3), bl0, bl1), _clamp(cC + rng.uniform(-4, 4), bc0, bc1),
                            (ch + rng.uniform(-6, 6)) % 360)
            aL, aC, ah = _hex_lch(cand)
            if (lim["L"][0] <= aL <= lim["L"][1] and lim["C"][0] <= aC <= lim["C"][1]
                    and _hue_gap(ah, h) >= 45 and _de76(cand, deep) >= 30 and _de76(cand, mid) >= 30
                    and all(_de76(cand, s) >= 25 for s in support) and _journal_far(cand, free)
                    and not _pale_hex(cand)):
                picked = (cand, key)
                break
        if picked:
            hl, hl_key = picked
            hl_mode = "accent" if _contrast_on_white(hl) >= 3.0 else "fill_only"
    ink = _lch_hex(rng.uniform(12, 18), rng.uniform(1.0, 3.5), h)
    gray = rng.choice(("#F2F2F2", "#F3F3F3", "#F4F4F4"))
    hv = rng.randint(0xC4, 0xCC)
    hairline = "#%02X%02X%02X" % (hv, hv, hv)
    frost = None
    mood = ctx["mood"]
    if mood == "frost":
        if _is_cool(h):   # 彩度只有 3 左右，取整后色相会漂：往冷色区间里收 5°
            frost = _lch_hex(rng.uniform(94.5, 96.5), rng.uniform(2.5, 4.5), _clamp(h, 200, 285))
        else:
            mood = "graybase"
    objects = []
    for item in ctx["objects"]:
        cname = _norm_name(item["colour"])
        oh, of = OBJECT_COLOURS[cname]
        tones = OBJECT_TONES.get(cname)
        best = None
        for _ in range(8):
            if tones:                        # 这种物件自己的深浅（茄子深、金币亮、木地板浅、浅灰真浅）
                L, C = rng.uniform(*tones[0]), rng.uniform(*tones[1])
            else:                            # 物件本色压暗一档（方案框 L* 30–65；10-31 色板看 60 以上的紫、绿偏粉）
                L, C = rng.uniform(32, 58), min(45.0, rng.uniform(20, 40) * of)
            if oh is None:
                cand = _lch_hex(L, C if tones else rng.uniform(0, 2.5), 0)
            else:
                cand = _lch_hex(L, C, (oh + rng.uniform(-6, 6)) % 360)
            gap = min([_de76(cand, x) for x in [deep, mid, *support] + ([hl] if hl_mode != "solid_main" else [])])
            if best is None or gap > best[1]:
                best = (cand, gap)
            if gap >= 12:
                break
        objects.append({"name": item["name"].strip(), "hex": best[0], "de_min": round(best[1], 1)})
    medium = []
    for item in ctx["medium"]:
        oh, _ = OBJECT_COLOURS[_norm_name(item["colour"])]
        top_L, C = rng.uniform(66, 75), rng.uniform(6, 12) if oh is not None else rng.uniform(0, 2)
        hh = oh if oh is not None else 0
        medium.append({"name": item["name"].strip(), "top": _lch_hex(top_L, C, hh),
                       "deep": _lch_hex(top_L - rng.uniform(8, 10), C * 0.9, hh)})
    return {"h": h, "main_deep": deep, "main_mid": mid, "steps": steps, "support": support,
            "support_neutral": support_neutral, "highlight": hl, "highlight_key": hl_key, "highlight_mode": hl_mode,
            "ink": ink, "gray": gray, "hairline": hairline, "frost": frost, "mood": mood, "objects": objects,
            "medium": medium, "anchor_in": anchor_in}


def _v4_guard(c: dict, ctx: dict) -> list:
    """护栏（出图前、不花钱）：返回没过的条目；空列表 = 合格。"""
    bad = []
    h = c["h"]
    for role, color in (("main_deep", c["main_deep"]), ("main_mid", c["main_mid"])):
        L, C, _ = _hex_lch(color)
        lim = ROLE_LIMITS[role]
        if not (lim["L"][0] - 0.5 <= L <= lim["L"][1] + 0.5 and lim["C"][0] - 0.5 <= C <= lim["C"][1] + 0.5):
            bad.append(f"{role} {color} 不在 v4b 框里")
    chroma_supports = [s for s in c["support"] if _hex_lch(s)[1] >= 8]
    h_mid = _hex_lch(c["main_mid"])[2]   # 取整成色值后色相会漂 1–2°：红绿、色相差两边都查（边界上不漏）
    for s in chroma_supports:
        L, C, sh = _hex_lch(s)
        lim = ROLE_LIMITS["support"]
        if not (lim["L"][0] - 0.5 <= L <= lim["L"][1] + 0.5 and lim["C"][0] - 0.5 <= C <= lim["C"][1] + 0.5):
            bad.append(f"support {s} 不在 v4b 框里")
        if min(_hue_gap(sh, h), _hue_gap(sh, h_mid)) < 60:
            bad.append(f"配角 {s} 离主色色相不到 60°")
        if _red_green(sh, h) or _red_green(sh, h_mid):
            bad.append(f"配角 {s} 和主色红绿配对")
    if not c["support"]:
        bad.append("没有配角")
    if _contrast_on_white(c["main_deep"]) < 7 or _contrast_on_white(c["main_mid"]) < 3:
        bad.append("主色对白底对比度不够")
    accents = [c["main_deep"], c["main_mid"], *chroma_supports]
    if c["highlight_mode"] != "solid_main":
        accents.append(c["highlight"])
        L, C, hh = _hex_lch(c["highlight"])
        lim = ROLE_LIMITS["highlight"]
        if not (lim["L"][0] - 0.5 <= L <= lim["L"][1] + 0.5 and lim["C"][0] - 0.5 <= C <= lim["C"][1] + 0.5):
            bad.append(f"点睛 {c['highlight']} 不在 v4b 框里")
        if _hue_gap(hh, h) < 45 or _de76(c["highlight"], c["main_deep"]) < 30 or _de76(c["highlight"], c["main_mid"]) < 30:
            bad.append("点睛和主色拉不开")
        if any(_de76(c["highlight"], s) < 25 for s in c["support"]):
            bad.append("点睛和配角拉不开")
    for color in accents:
        if not _journal_far(color, bool(ctx.get("journal_free"))):
            bad.append(f"{color} 离期刊色板太近（ΔE76 < {JOURNAL_MIN_DE:g}）")
    hues = [h] + [_hex_lch(s)[2] for s in chroma_supports]
    if c["highlight_mode"] != "solid_main":
        hues.append(_hex_lch(c["highlight"])[2])
    if _hue_families(hues) > 3:
        bad.append("全图有彩色相超过 3 个")
    plain = [c["main_deep"], c["main_mid"], *c["support"], c["highlight"], *c["steps"], c["ink"], c["hairline"],
             *(o["hex"] for o in c["objects"])]
    if any(_pale_hex(x) for x in plain):
        bad.append("有淡彩色值（L* ≥ 80 且 C* ≥ 4）")
    # 紫红一带另设一条（10-31 审查 F7）：台阶浅档 L* ≥ 68 且 C* ≥ 12 是淡紫 / 粉；中档、配角亮过 L* 50 是珊瑚红、豆沙粉
    for x in c["steps"][:-1]:
        L, C, sh = _hex_lch(x)
        if _purple_red(sh) and C >= 4 and L >= 68 and C >= 12:
            bad.append(f"台阶 {x} 是淡紫 / 粉")
    for x in [c["main_mid"], *chroma_supports]:
        L, C, sh = _hex_lch(x)
        if _purple_red(sh) and C >= 8 and L > _PURPLE_RED_L_MAX + 0.5:
            bad.append(f"{x} 在紫红一带亮过 L* {_PURPLE_RED_L_MAX:g}")
    L, C, _ = _hex_lch(c["ink"])
    if not (ROLE_LIMITS["ink"]["L"][0] <= L <= ROLE_LIMITS["ink"]["L"][1] and C <= ROLE_LIMITS["ink"]["C"][1]):
        bad.append("字色不在框里")
    if ctx["anchor_h"] is not None and c["anchor_in"] is None:
        bad.append("这张图里没有锚色")
    if c.get("frost") and not _is_cool(_hex_lch(c["frost"])[2]):
        bad.append("冷灰的实测色相不在冷色区间")
    if ctx["rotation"] and ctx["prev_bucket"] is not None and _hue_bucket(h) == ctx["prev_bucket"]:
        bad.append("和上一张图主色同一个色相桶")
    return bad


def _v4_fallback_draw(ctx: dict) -> dict:
    fb = _V4_FALLBACK
    return {"h": fb["hue"], "main_deep": fb["main_deep"], "main_mid": fb["main_mid"],
            "steps": [_lch_hex(76, 9, fb["hue"]), _lch_hex(53, 18, fb["hue"]), fb["main_deep"]],
            "support": [fb["support"]], "support_neutral": False, "highlight": fb["highlight"],
            "highlight_key": fb["highlight_key"], "highlight_mode": "accent", "ink": _lch_hex(15, 2, fb["hue"]),
            "gray": "#F3F3F3", "hairline": "#C8C8C8", "frost": None,
            "mood": "graybase" if ctx["mood"] == "frost" else ctx["mood"], "objects": [], "medium": [],
            "anchor_in": None}


def _zone_kind(grammar, mood: str, has_medium: bool, user_ground, opt_in: bool = False) -> str:
    """这张图的“区”。graybase / frost 那一块只在 FIGURE 自己点名时铺（opt_in，见 LIGHT_ZONE_PHRASE；10-31 审查 F1）。"""
    if user_ground:
        return "user"
    if grammar == "scene_strip":
        return "scene"
    if grammar == "map_canvas":
        return "map"
    if has_medium:
        return "medium"
    if opt_in:
        return {"graybase": "gray_one", "frost": "frost_one"}.get(mood, "none")
    return "none"


def _zone_one(zone: str, mood: str, flags: dict) -> bool:
    """这张有没有“FIGURE 点名的那一块浅灰”：graybase / frost 下的 gray_one、frost_one，以及带介质的图另外点名的那一块
    （方案 3.6：一张图最多一种区，外加介质）。"""
    if not flags.get("zone") or mood not in ("graybase", "frost"):
        return False
    return zone in ("gray_one", "frost_one", "medium")


def _user_main_pair(main: str) -> tuple:
    """用户点名的主色 → (深档, 中档, 色相)：深的当深档、浅的当中档，另一档按它派生（原样用，不压进数值框）。"""
    L, C, h = _hex_lch(main)
    if L <= 45:
        return main, _lch_hex(min(62.0, L + 18), C, h), h
    return _lch_hex(max(18.0, L - 18), C, h), main, h


def _user_steps(deep: str, n: int, h: float) -> list:
    """从用户主色的深档派生台阶（紫红一带最浅一档压到 L* 64，不出淡紫）。"""
    dL, dC, _ = _hex_lch(deep)
    light = 64 if _purple_red(h) else 76
    return [_lch_hex(light + (dL - light) * i / (n - 1), dC * (0.45 + 0.55 * i / (n - 1)), h)
            for i in range(n - 1)] + [deep]


def _mood_warning(named, final: str, why: str) -> list:
    """用户点名了用色方式：照用了就说照用了，没照用就照实说没照用、为什么（10-31 审查 R5）。"""
    if not named:
        return []
    if named == final:
        return [f"用色方式按用户点名的「{MOOD_NAMES_ZH[named]}」画"]
    return [f"没按用户点名的用色方式「{MOOD_NAMES_ZH[named]}」画（{why}），这张按「{MOOD_NAMES_ZH[final]}」画"]


def figure_colours(house, spec, *, used_rows=(), pin_rows=(), sample=False) -> dict | None:
    """这张图的配色（结构见 design 3.8）。第 3 版本篇返回 None。

    used_rows：本篇别的图画过的账本行（用来轮换主色桶、点睛不重复）；pin_rows：同 pin 的任何一行（画了没采用的也算）
    ——找到就原样返回第一次画时记下的配色，重画同一张颜色不跳。同一篇、同一份版式风格、同一个图名，结果永远一样。
    10-31 审查：本篇版式风格是黑白、规格里有用户点名的颜色时照用户的画（其余保持灰，R4）；规格自己写 palette=mono 才全灰。"""
    house = validate_house_style(house)
    if house["version"] != 4:
        return None
    spec = spec if isinstance(spec, dict) else {}
    pin = _colour_pin(house, spec, sample)
    for row in _colour_rows(pin_rows):
        if row["colours"].get("pin") == pin:
            return json.loads(json.dumps(row["colours"]))
    key = _spec_key(spec)
    others = [r for r in _colour_rows(used_rows)
              if str(r.get("spec_id") or "") != key and r["colours"].get("pin") != pin]
    plan = house["colour_plan"]
    colour = spec.get("colour") if isinstance(spec.get("colour"), dict) else {}
    user = colour.get("user") if isinstance(colour.get("user"), dict) else {}
    user_named = {k: str(v).upper() for k, v in user.items() if k in ("main", "support", "highlight", "ground") and v}
    flags = _figure_flags(spec)
    grammar, kind = spec.get("grammar"), spec.get("kind")
    house_mono, spec_mono = house["palette"]["mode"] == "mono", spec.get("palette") == "mono"
    gray_paper = house_mono or spec_mono
    named_mood = colour.get("mood")
    clean = house.get("look") == "clean"
    journal = house.get("look") == "journal"     # 期刊扁平（11-12）：和简洁一样白底细线，主色跟本篇数据图、不轮换
    mood = named_mood or plan["mood"]
    warnings = []
    if clean or journal:
        mood = "crisp"
    flat_why = "简洁画法不分区、不加浓彩" if clean else "期刊扁平画法不分区、不加浓彩"
    if gray_paper:
        mood = {"vivid": "crisp", "frost": "graybase"}.get(mood, mood)
    support2 = bool(colour.get("support2_for")) or flags["support2"]
    roles = {"highlight_on": colour.get("highlight_on") or "the items that FIGURE puts in the highlight colour",
             "support_for": colour.get("support_for") or (
                 "the items that FIGURE puts in the first support colour" if support2
                 else "the items that FIGURE puts in the support colour"),
             "support2_for": colour.get("support2_for") or (
                 "the items that FIGURE puts in the second support colour" if support2 else None),
             "steps_for": colour.get("steps_for")}
    objs = [o for o in colour.get("objects") or [] if isinstance(o, dict)]
    medium_objs = [o for o in objs if o.get("medium")][:2]
    plain_objs = [o for o in objs if not o.get("medium")][:6]
    fseed = int(hashlib.sha256(f"{house['id']}|{key}|{bool(sample)}".encode("utf-8")).hexdigest()[:16], 16)
    rng = random.Random(fseed)
    base = {"v": 1, "pin": pin, "mood_paper": plan["mood"], "temper": colour.get("temper") or plan["temper"],
            "zone_target": _V4_ZONE_TARGET, "user": bool(user),
            "user_ground": user.get("ground").upper() if user.get("ground") else None, **roles}
    gray_why = "规格要黑白" if spec_mono else "本篇是黑白配色"
    if gray_paper and not (house_mono and not spec_mono and user_named):
        m = _MONO_V4
        medium = [{"name": o["name"].strip(), "top": m["medium_top"], "deep": m["medium_deep"]} for o in medium_objs]
        zone = _zone_kind(grammar, mood, bool(medium), None, flags["zone"])
        if user_named:
            warnings.append("规格要黑白（palette=mono），用户点名的颜色没用上" + (
                f"（{user['note']}）" if user.get("note") else ""))
        warnings += _mood_warning(named_mood, mood, flat_why if clean or journal else gray_why)
        return {**base, "mode": "mono", "mood": mood, "main_from": "mono", "bucket": "mono",
                "main_deep": m["main_deep"], "main_mid": m["main_mid"], "steps": list(m["steps"]),
                "support": [m["support"]] + ([m["support2"]] if support2 else []), "support_neutral": False,
                "highlight": m["main_deep"],
                "highlight_key": "solid_main", "highlight_mode": "solid_main", "highlight_fill_only": False,
                "ink": m["ink"], "gray": m["gray"], "hairline": m["hairline"], "line_gray": m["line_gray"],
                "frost": None, "zone": zone, "zone_one": _zone_one(zone, mood, flags), "objects": [], "medium": medium,
                "anchor_in": None, "user_ground": None, "user": False, "user_colours": [], "warnings": warnings}
    if gray_paper:
        # 本篇是黑白版式、用户这次点名了具体颜色（方案 3.11：用户这次明说的优先于项目设置）：点名的那几样照用户的，其余保持灰
        m = _MONO_V4
        deep, mid, steps, h = m["main_deep"], m["main_mid"], list(m["steps"]), None
        if user_named.get("main"):
            deep, mid, h = _user_main_pair(user_named["main"])
            steps = _user_steps(deep, len(steps), h)
        support = [user_named.get("support") or m["support"]] + ([m["support2"]] if support2 else [])
        hl, hl_key, hl_mode = deep, "solid_main", "solid_main"
        if user_named.get("highlight"):
            hl, hl_key = user_named["highlight"], "user"
            hl_mode = "accent" if _contrast_on_white(hl) >= 3.0 else "fill_only"
        medium = [{"name": o["name"].strip(), "top": m["medium_top"], "deep": m["medium_deep"]} for o in medium_objs]
        zone = _zone_kind(grammar, mood, bool(medium), base["user_ground"], flags["zone"])
        warnings.append("本篇版式风格是黑白：用户点名的颜色照用，其余保持灰" + (
            f"（{user['note']}）" if user.get("note") else ""))
        warnings += _mood_warning(named_mood, mood, flat_why if clean or journal else gray_why)
        return {**base, "mode": "color", "gray_rest": True, "user_colours": sorted(set(user_named.values())),
                "mood": mood, "main_from": "user" if user_named.get("main") else "mono",
                "bucket": _hue_bucket(h) if h is not None else "mono", "main_deep": deep, "main_mid": mid,
                "steps": steps, "support": support, "support_neutral": not user_named.get("support"),
                "highlight": hl, "highlight_key": hl_key, "highlight_mode": hl_mode,
                "highlight_fill_only": hl_mode == "fill_only", "ink": m["ink"], "gray": m["gray"],
                "hairline": m["hairline"], "line_gray": m["line_gray"], "frost": None, "zone": zone,
                "zone_one": _zone_one(zone, mood, flags), "objects": [], "medium": medium, "anchor_in": None,
                "warnings": warnings}
    prev = others[-1]["colours"] if others else None
    prev_bucket = prev.get("bucket") if prev else None
    used_hl = {r["colours"].get("highlight_key") for r in others} - {"solid_main", None}
    used_hl_hex = [r["colours"]["highlight"] for r in others if r["colours"].get("highlight_mode") != "solid_main"]
    main_from, base_h, factor, rotation = _v4_main_choice(plan, colour, kind, prev_bucket, int(house["seed"]),
                                                          user.get("main"), prefer_cool=mood == "frost",
                                                          journal=journal)
    anchor_h = _hex_lch(plan["anchor"])[2] if plan.get("anchor") else None
    ctx = {"box": _V4_BOXES["vivid" if mood == "vivid" else "calm"], "temper": base["temper"], "main_from": main_from,
           "base_h": base_h, "factor": factor, "anchor_h": anchor_h,
           "second_h": _hex_lch(plan["second"])[2] if plan.get("second") else None,
           "support_name": _norm_name(colour.get("support")) if colour.get("support") else None,
           "support2": support2, "mood": mood, "grammar": grammar,
           "highlight_start": plan["highlight_start"], "used_highlights": used_hl, "used_highlight_hexes": used_hl_hex,
           "objects": plain_objs, "medium": medium_objs,
           "rotation": rotation, "prev_bucket": prev_bucket, "journal_free": _journal_free(house)}
    if main_from in ("user", "family"):
        ctx["anchor_h"] = None if main_from == "user" else anchor_h
    problems = []
    for _ in range(_V4_MAX_DRAWS):
        drawn = _v4_draw(rng, ctx)
        problems = _v4_guard(drawn, ctx)
        if not problems:
            break
    else:
        drawn = _v4_fallback_draw(ctx)
        warnings.append(f"配色护栏 {_V4_MAX_DRAWS} 次都没过（{problems[0]}），用了保底配色")
    if drawn["mood"] != mood:
        warnings.append("这张主色是暖色，单色冷灰框改成中性浅灰分区")
    if (prev_bucket and not rotation and main_from not in ("user", "family") and not colour.get("main_from")
            and not journal and _hue_bucket(drawn["h"]) == prev_bucket):   # 期刊扁平本来就整篇一个主色，不提醒
        warnings.append("和上一张图主色同一个色相桶（本篇的颜色来源都在这一桶），只换了深浅和配角")
    if user:
        warnings.append("用户点名的颜色，没按印刷深色压" + (f"（{user['note']}）" if user.get("note") else ""))
        if user.get("main"):
            drawn["main_deep"], drawn["main_mid"], h = _user_main_pair(user["main"].upper())
            drawn["steps"] = _user_steps(drawn["main_deep"], len(drawn["steps"]), h)
            drawn["h"] = h
            if drawn["highlight_mode"] == "solid_main":
                drawn["highlight"] = drawn["main_deep"]
        if user.get("support"):
            drawn["support"] = [user["support"].upper()] + drawn["support"][1:]
        if user.get("highlight"):
            drawn["highlight"], drawn["highlight_key"] = user["highlight"].upper(), "user"
            drawn["highlight_mode"] = "accent" if _contrast_on_white(drawn["highlight"]) >= 3.0 else "fill_only"
    warnings += _mood_warning(named_mood, drawn["mood"], flat_why if clean or journal else "这张主色是暖色")
    for obj in drawn["objects"]:
        if obj.pop("de_min", 99) < 12:
            warnings.append(f"物件本色 {obj['name']} 和主色、配角、点睛靠得近")
    zone = _zone_kind(grammar, drawn["mood"], bool(drawn["medium"]), base["user_ground"], flags["zone"])
    return {**base, "mode": "color", "user_colours": sorted(set(user_named.values())), "mood": drawn["mood"],
            "main_from": main_from, "bucket": _hue_bucket(drawn["h"]),
            "main_deep": drawn["main_deep"], "main_mid": drawn["main_mid"], "steps": drawn["steps"],
            "support": drawn["support"], "support_neutral": drawn["support_neutral"],
            "highlight": drawn["highlight"], "highlight_key": drawn["highlight_key"],
            "highlight_mode": drawn["highlight_mode"], "highlight_fill_only": drawn["highlight_mode"] == "fill_only",
            "ink": drawn["ink"], "gray": drawn["gray"], "hairline": drawn["hairline"], "line_gray": "#9E9E9E",
            "frost": drawn["frost"], "zone": zone, "zone_one": _zone_one(zone, drawn["mood"], flags),
            "objects": drawn["objects"], "medium": drawn["medium"], "anchor_in": drawn["anchor_in"], "warnings": warnings}


def request_aspect(spec, house) -> str:
    """请求画幅：第 4 版环形构图 1:1、其余 3:2（只请求这两种，不补白）；第 3 版和没有 house：16:9（原样）。"""
    if not _is_v4(house):
        return "16:9"
    return GRAMMAR_REQUEST_ASPECT.get((spec or {}).get("grammar"), "3:2")


def _aspect_words(aspect: str) -> str:
    w, h = (float(x) for x in aspect.split(":"))
    r = w / h
    shape = "landscape" if r > 1.05 else ("square" if r >= 0.95 else "portrait")
    return f"{aspect} ({shape}, about {r:.1f} times as wide as it is tall)"


# ---------- 第 4 版的提示词（design 8.3 拼法） ----------

_V4_STYLE_HEAD = (
    "STYLE: {what} by the authors for a Nature-family or top-venue paper, about 6.5 inches wide: rich in real content "
    "(the actual objects, small data drawings, formulas, labelled flows) yet calm and orderly, with one clear protagonist; "
    "a real publication figure, not AI art, a poster, a slide, an app screen or an infographic.")
_V4_STYLE_FLAT = ("- Print-flat vector: solid flat fills, at most three flat tones per object, one thin stroke weight "
                  "(about 0.75 pt); no shadows, glows, gradients, gloss, textures, 3-D or perspective.")
_V4_STYLE_PROTAGONIST = ("- The protagonist named in the layout is clearly the largest element; secondary items share one "
                         "smaller size.")
_V4_STYLE_ILLUSTRATIONS = ("- Illustrations: only the real objects in the description, as flat front, side, top or "
                           "cut-away views in one style and one level of detail; people as simple flat silhouettes; small "
                           "pictograms may keep their own muted colours.")
_V4_STYLE_DATA = ("- Data drawings show the data's actual form (matrix, cell sequence, stacked samples, distribution, "
                  "network, map outline); mini-plots have thin L-shaped axes with axis labels only: no ticks, numbers, "
                  "grids, legends or colour bars.")
_V4_STYLE_TEXT = ("- Text: each label sits next to what it names, always horizontal, never along a curve; on colour, bold "
                  "white or black; three sizes only ({title} titles, regular labels, small gray notes), none below "
                  "{min_pt} pt at print size; math in italic serif like LaTeX; no sentences.")
_V4_COLOURS_LINE = (
    "- Colours: the canvas is pure white; {zone_clause} Colour lives only in the drawn objects, the small data drawings, "
    "arrows, the highlight, and thin outlines or small labels that mark key items. Main family {main_deep} / {main_mid} "
    "{main_role}; {support_sentence}; {highlight_sentence}; {objects_sentence}ink {ink} for text and thin lines; nothing "
    "else is coloured. Same colour, same meaning; no other hues{hue_tail}.")
_V4_MONO_COLOURS_LINE = (
    "- Colours: black, white and grays only, no hue anywhere; the canvas is pure white; {zone_clause} The darker grays "
    "live only in the drawn objects, the small data drawings, arrows, the highlight, and thin outlines or small labels "
    "that mark key items. Main grays {main_deep} / {main_mid} {main_role}; the support gray {support} only for "
    "{support_for}; the highlight colour is the main deep gray {main_deep}, used only on {highlight_on}, with bold white "
    "text on a filled highlight; ink {ink} for text and thin lines; where categories must be told apart, also use solid, "
    "dashed or dotted lines and line weight.")
_V4_ZONE_CLAUSES = {
    "none": "panels, boxes and tabs are white with thin outlines (light gray {hairline} or the group colour) unless "
            "FIGURE fills them with a solid colour; no filled zones, not even light gray ones.",
    "scene": "panels and boxes are white with thin outlines (light gray {hairline} or the group colour) unless FIGURE "
             "fills them with a solid colour; the scene strip is the only zone, on {scene_ground}, never a tint.",
    "map": "panels, boxes and tags are white with thin outlines (light gray {hairline} or the group colour) unless FIGURE "
           "fills them with a solid colour; the base map uses only the two light neutral grays that LAYOUT gives, never "
           "a tint, and there are no other zones.",
    "medium": "panels and boxes are white with thin outlines (light gray {hairline} or the group colour) unless FIGURE "
              "fills them with a solid colour; {medium_sentence}; {one_block}every other ground is white or light neutral "
              "gray, and there are no other zones.",
    "gray_one": "panels and boxes are white with thin outlines (light gray {hairline} or the group colour) unless FIGURE "
                "fills them with a solid colour; only {target} sits on one very light neutral gray {gray} with no hue; "
                "there are no other zones.",
    "frost_one": "panels and boxes are white with thin outlines (light gray {hairline} or the group colour) unless FIGURE "
                 "fills them with a solid colour; only {target} sits on one very light cool gray {frost} (almost no "
                 "hue); there are no other zones.",
    "user": "panels and boxes are white with thin outlines (light gray {hairline} or the group colour) unless FIGURE fills "
            "them with a solid colour; the ground colour that the request names, {user_ground}, is used only behind the "
            "groups that FIGURE sets apart; there are no other zones.",
}
# 颜色上在哪（10-31 审查 F4、F9）：按构图写主角是什么。地图的主角是底图（保持两档灰），只给图上的物件上色；场景带只给场景里的
# 物件；拼版给大面板里的主角插画、不给面板本身；中心环绕给中心插画和辐条。浓彩（vivid）写“颜色分量”，另外三种写一句短的
# “颜色上在画上”（v4b 实测白底细线类比第 4 版掉了两成到四成饱和像素：底变白以后颜色要真挪到主体上）
_V4_WEIGHT_SUBJECTS = {
    "hero_orbit": "the illustration inside the hub (drawn large) and the spokes",
    "cutaway_zoom": "the device parts of the large section and of the inset",
    "scene_strip": "the drawn objects in the scene",
    "ring_cycle": "the ring band and the core object in its centre",
    "map_canvas": "the drawn objects, flows and markers on the map (the base map keeps its two light neutral grays)",
    "mosaic_panels": "the protagonist illustration and its objects in the large panel (drawn large; the panel itself "
                     "stays white)",
    "time_spine": "the drawings that hang from the stations and the drawing of the gathering step",
    "ribbon_flow": "the ribbons and the core node",
}
_V4_WEIGHT_SUBJECT_DEFAULT = "the main drawn objects and the main path"
_V4_COLOUR_WEIGHT = (
    "- Colour weight: {subject} carry solid fills in the main colours; the support colour fills the second kind of drawn "
    "object; {data}; boxes, panels and tabs stay white unless FIGURE fills them; outlines stay thin.")
_V4_COLOUR_WEIGHT_DATA_STEPS = "every small data drawing is filled with the main colour steps"
_V4_COLOUR_WEIGHT_DATA_MAIN = "small data drawings take solid fills in the main deep and mid colours"
_V4_COLOUR_ON = ("- Colour on the drawings: {subject} carry solid flat fills in the main colours, not just coloured "
                 "outlines; where a block stays white, the drawing in it is drawn large.")
_V4_ARROWS = ("- Arrows: one head, at the destination, unless the description asks for two; labels that the description "
              "gives sit beside the arrow; feedback or side links are dashed; arrowheads are {head}.")
_V4_DENSITY = ("- Density: the figure feels full, with drawings, lines and labels covering {cover}, but no filler; the "
               "colour sits inside the drawings, never as fills behind groups or boxes; generous space only around the "
               "protagonist, tight spacing inside groups; add nothing that the description does not ask for.")
_V4_ZH_FONT = ("- Chinese text: Simplified Chinese in a clean sans-serif CJK typeface like Microsoft YaHei or Noto Sans SC, "
               "every stroke crisp and complete, never below 8 pt at print size, always on white or very light gray "
               "ground (white label tags on illustrations, maps and ribbons); Latin letters and digits in the Western "
               "sans-serif; math in italic serif like LaTeX.")
_V4_AVOID = (
    "AVOID: panel letters or numbered badges unless asked; rows and columns of equal boxes; header strips or title bars "
    "on boxes; any pale or tinted zone behind a group; tinted panels, zones or box fills (cream, beige, parchment, sand, "
    "kraft, mint, peach, salmon, pink, lavender, pale blue, pale green); a different colour for every box; pastel or "
    "candy colours; app-style cards; neon colours or purple-to-blue gradients; rainbow rows of colour cells; a legend "
    "strip unless asked; generic icons not named in the description (gears, documents, magnifying glasses, light bulbs, "
    "map pins, robots, computers, brains, rockets, sparkles, stars); slider, funnel, star or check-mark glyphs unless "
    "asked; 3-D, isometric or perspective views; shading or gloss on illustrations; terrain shading, sky, clouds or "
    "scenery that is not named; photorealism; sketchy lines; watercolor; emoji; logos; a title at the top; a frame "
    "around the image; text along curves or vertical text; sentences; double-headed arrows unless asked; any text not in "
    "the list.")
_V4_TINT_AVOID = ("tinted panels, zones or box fills (cream, beige, parchment, sand, kraft, mint, peach, salmon, pink, "
                  "lavender, pale blue, pale green); a different colour for every box; pastel or candy colours")
_V4_REFERENCE_FRAME = (
    "- Use the reference for its composition skeleton only. Everything drawn here (every object, picture, label, number, "
    "formula and arrow) comes from FIGURE and TEXT RULES above; nothing is copied from the reference.\n"
    "- Unlike the reference, fill the canvas: drawings and labels cover about half of it or more, as full and richly "
    "illustrated as STYLE asks, with white or light-gray grounds only.\n"
    "- The plain white bands around the reference are only padding; spread this figure over the whole canvas as CANVAS "
    "says.\n"
    "- Take every colour from the Colours line above and no colours or fills from the reference.")
# 照用户在图表库挑的参考图画（11-15 晚，用户：照顶刊图复刻的“根本不像”）：排法和长相都照附图，字、数字、例子、商标不照搬，
# 颜色照本篇配色（用户选的）。只给带 reference_image 的规格；软件自己登记的顶刊参考图照旧只借构图骨架（上面那段）
_V4_REFERENCE_LOOK_FRAME = (
    "- Follow the attached figure closely for both its composition and its look: the same blocks in the same places and "
    "proportions, the same kinds of containers (dashed rounded frames, dividers, header tabs), the same density of small "
    "icons and pictograms, the same text-size hierarchy and the same line weights.\n"
    "- Everything written or depicted comes from FIGURE and TEXT RULES above: replace every word, number, formula, example "
    "and icon subject of the reference with this paper's own; copy no text, logo or brand mark from it, and draw a plain "
    "generic icon wherever it shows a logo.\n"
    "- Take every colour from the Colours line above; where the reference uses several colours, map them onto the main, "
    "support and highlight colours and the grays of that line.\n"
    "- The plain white bands around the reference are only padding; spread this figure over the whole canvas as CANVAS "
    "says.")
# 11-15 晚用户：“复杂粗细都可以，没有局限性”——立体小图标、阴影、整句说明、竖排字跟着参考图来，不再列进避免；商标、标题、
# 外框、规格以外的字照样不许
_V4_LOOK_AVOID = (
    "AVOID: panel letters unless asked; any pale or tinted zone behind a group; " + _V4_TINT_AVOID + "; neon colours or "
    "purple-to-blue gradients; logos, brand marks, mascots or trademarked symbols; photorealism; sketchy lines; "
    "watercolor; emoji; a title at the top; a frame around the image; double-headed arrows unless asked; any text not in "
    "the list.")
# 照参考图画的中文字（11-15 晚）：字号照 FIGURE 写的层级，不再定最小磅数，也不限定只放在白底上（实心框上的字照样画）
_V4_LOOK_ZH_FONT = ("- Chinese text: Simplified Chinese in a clean sans-serif CJK typeface like Microsoft YaHei or Noto "
                    "Sans SC, every stroke crisp and complete, sized by the text-size hierarchy that FIGURE describes; "
                    "Latin letters and digits in the Western sans-serif; math in italic serif like LaTeX.")
_HS_FILLS_CLEAN_V4 = (
    "Line-art look: white fills everywhere; colour appears only in thin strokes, small markers and the single highlighted "
    "element.",
    "Outlined look: shapes are white with thin outlines; elements on the main thread have main-colour outlines, all others "
    "gray outlines.",
    "Grouped look: related elements sit inside thin light-gray outlines with white fills; exactly one focal element is "
    "filled with the main mid colour.",
)
# 期刊扁平画法（look=journal，11-12）的三档方框写法（按本篇种子的 fill 旋钮取，和简洁画法同一个旋钮）
_HS_FILLS_JOURNAL_V4 = (
    "Flat-box look: boxes are white with thin outlines in the main colour or gray; only the one or two key steps that "
    "the description names are filled solid with the main mid colour, with white text on them.",
    "Outlined look: shapes are white with thin outlines; elements on the main path have main-colour outlines and a thin "
    "main-colour top edge, all others gray outlines.",
    "Grouped look: related elements sit inside thin light-gray outlines with white fills and a small bold group title; "
    "exactly one focal element is filled with the main mid colour.",
)


def _v4_one(colours: dict) -> str:
    if colours.get("frost") and (colours.get("zone") == "frost_one"
                                 or (colours.get("zone_one") and colours.get("mood") == "frost")):
        return f"one very light cool gray {colours['frost']} (almost no hue)"
    return f"one very light neutral gray {colours['gray']} with no hue"


def _v4_has_steps_line(spec: dict, colours: dict) -> bool:
    """丰满画法的 LAYOUT 有没有“Main colour steps ... only for …”那一行（构图自带台阶，或规格写了 steps_for）。"""
    return spec.get("grammar") in _V4_STEPS_DEFAULT or bool(colours.get("steps_for"))


def _v4_layout_section(spec: dict, colours: dict, house: dict, *, clean: bool) -> str:
    grammar = spec.get("grammar")
    zone = colours.get("zone")
    one_zone = zone in ("gray_one", "frost_one") or bool(colours.get("zone_one"))
    if grammar in _V4_GRAMMAR_PARTS:
        head = f"LAYOUT ({_V4_LAYOUT_NAMES[grammar]}): {FIGURE_GRAMMARS[grammar]}"
    elif grammar:
        head = f"LAYOUT ({grammar}): {_V4_LAYOUT_OVERRIDES.get(grammar, FIGURE_GRAMMARS[grammar])}"
    else:
        head = "LAYOUT: follow the arrangement that FIGURE describes, as one connected diagram with no panel letters."
    if clean:
        return head + ("\n" + _v4_ring_direction(spec) if grammar == "ring_cycle" else "")
    lines = [head]
    if grammar in _V4_GRAMMAR_PARTS:
        parts = _V4_GRAMMAR_PARTS[grammar]
        ground = parts["ground"]
        if grammar == "scene_strip":
            ground = ground.replace("one very light neutral gray (#F3F3F3, no hue)",
                                    f"one very light cool gray {colours['frost']} (almost no hue)"
                                    if colours.get("frost") and colours.get("mood") == "frost"
                                    else f"one very light neutral gray ({colours['gray']}, no hue)")
        elif one_zone and grammar in _V4_GROUND_ONE:
            ground = _V4_GROUND_ONE[grammar].format(one=_v4_one(colours))
        lines += [ground, parts["containers"], parts["connectors"]]
        if grammar == "ring_cycle":
            lines.append(_v4_ring_direction(spec))
        if parts["pictures"]:
            lines.append(parts["pictures"])
    else:
        lines.append(_V4_KEPT_GROUND_ONE.format(target=colours["zone_target"], one=_v4_one(colours)) if one_zone
                     else _V4_KEPT_GROUND_NONE)
        lines.append(_V4_KEPT_CONTAINERS + "; " + _HS_CORNERS[house["corners"]] + ".")
        lines.append(_V4_KEPT_CONNECTORS)
    if _v4_has_steps_line(spec, colours):
        role = colours.get("steps_for") or _V4_STEPS_DEFAULT.get(grammar, _V4_STEPS_FALLBACK_ROLE)
        lines.append(f"- Main colour steps, light to deep or deep to light as the description says, only for {role}, "
                     f"never as the fill of a box, panel or zone: {', '.join(colours['steps'])}.")
    return "\n".join(lines)


_OLD_COLOUR_WORDS = re.compile(r"(?i)\b(?:accent|secondary|third) colou?r\b|\blight fills?\b|\bpale\b|\btint")


def _v4_colour_words(colours: dict, description: str = "", *, steps: bool = False, highlight_word: bool = False) -> str:
    """FIGURE 里颜色词对应的色值。只写颜色行里没直接出现的叫法（10-31 离线核对：整句全列时 STYLE+AVOID 超过一半）；
    台阶色在描述提到、或别的行要用台阶色（steps=True，如浓彩的颜色分量行）时才列；旧规格的 accent / secondary / third /
    light fill 在描述用到时才加映射。highlight_word：颜色行没把“the highlight colour”说成哪个色时补一句（简洁画法）。
    10-31 审查 F2：点睛改用主色深档时只说“点睛色就是主色深档”，不再把它说成“实心签加白字”（星形、下划线、描边的结果块
    都会被说成签）。"""
    c = colours
    sup = c["support"]
    parts = [f'"the main deep colour" is {c["main_deep"]}', f'"the main mid colour" is {c["main_mid"]}']
    if steps or re.search(r"(?i)colou?r steps", description):
        parts.append(f'"the main colour steps" are {", ".join(c["steps"])}')
    if highlight_word:
        parts.append(f'"the highlight colour" is the main deep colour {c["main_deep"]}'
                     if c["highlight_mode"] == "solid_main" else f'"the highlight colour" is {c["highlight"]}')
    parts.append(f'gray is {c["line_gray"]}')
    if _gray_paper_colours(c) and _MONO_OWN_DONE.search(description):
        parts.append(_MONO_OWN_DEFINITION)   # 黑白：FIGURE 里换过的“本色”说法指什么（11-01）
    line = "- Colour words in FIGURE: " + ", ".join(parts)
    if _OLD_COLOUR_WORDS.search(description):
        third = sup[1] if len(sup) > 1 else "dark gray #666666"
        line += ('; older words map the same way: "the accent colour" is the main mid colour, "the secondary colour" '
                 f'is the support colour {sup[0]}, "the third colour" is {third}, and any light fill is white')
    return line + "."


def _v4_zone_clause(colours: dict) -> str:
    c = colours
    zone = c["zone"]
    scene_ground = (f"one very light cool gray {c['frost']} (almost no hue)" if c.get("frost") and c.get("mood") == "frost"
                    else f"one very light neutral gray {c['gray']} with no hue")
    medium = "; ".join(f"{m['name']} is two flat bands of dull mid-tone, {m['top']} over {m['deep']} (never lighter, "
                       "never a candy colour)" for m in c.get("medium") or [])
    # 带介质的图另外点名了一块浅灰（方案 3.6：一张图最多一种区，外加介质）
    one_block = f"only {c['zone_target']} sits on {_v4_one(c)}; " if zone == "medium" and c.get("zone_one") else ""
    return _V4_ZONE_CLAUSES[zone].format(hairline=c["hairline"], scene_ground=scene_ground, medium_sentence=medium,
                                         target=c["zone_target"], gray=c["gray"], frost=c.get("frost"),
                                         user_ground=c.get("user_ground"), one_block=one_block)


def _v4_colours_line(colours: dict, grammar) -> str:
    c = colours
    main_role = ("for the drawn objects, flows and markers on the map" if grammar == "map_canvas"
                 else "for the method and the protagonist")
    if c["mode"] == "mono":
        return _V4_MONO_COLOURS_LINE.format(zone_clause=_v4_zone_clause(c), main_deep=c["main_deep"],
                                            main_mid=c["main_mid"], main_role=main_role, support=c["support"][0],
                                            support_for=c["support_for"] + (  # FIGURE 用了第二配角：第二档灰
                                                f"; the second support gray {c['support'][1]} only for {c['support2_for']}"
                                                if len(c["support"]) > 1 else ""), highlight_on=c["highlight_on"],
                                            ink=c["ink"])
    sup = c["support"]
    if len(sup) > 1:
        second = ("the second support colour, a dark neutral gray," if c.get("support_neutral")
                  else "the second support colour")
        support_sentence = (f"the first support colour {sup[0]} only for {c['support_for']}; {second} {sup[1]} only for "
                            f"{c['support2_for'] or 'the items that FIGURE puts in the second support colour'}")
    elif c.get("gray_rest") and c.get("support_neutral"):
        support_sentence = f"the support gray {sup[0]} only for {c['support_for']}"
    else:
        support_sentence = f"the support colour {sup[0]} only for {c['support_for']}"
    target = c["highlight_on"]
    if c["highlight_mode"] == "solid_main":
        # 10-31 审查 F2：不管点睛给的是签、星形、下划线还是描边的块，都只说颜色，形状照 FIGURE 写的画
        highlight_sentence = (f"the highlight colour is the main deep colour {c['main_deep']}, used only on {target}, with "
                              "bold white text on a filled highlight; no other highlight colour")
    elif c["highlight_mode"] == "fill_only":
        highlight_sentence = f"highlight {c['highlight']} only as a solid fill on {target}, with dark text on it"
    else:
        highlight_sentence = f"highlight {c['highlight']} only on {target}"
    objects = c.get("objects") or []
    objects_sentence = (", ".join(f"{o['name']} in {o['hex']}" for o in objects) + " (their own muted flat colours); "
                        if objects else "")
    hue_tail = " besides these" if objects or c.get("medium") else ""
    return _V4_COLOURS_LINE.format(zone_clause=_v4_zone_clause(c), main_deep=c["main_deep"], main_mid=c["main_mid"],
                                   main_role=main_role, support_sentence=support_sentence,
                                   highlight_sentence=highlight_sentence, objects_sentence=objects_sentence,
                                   ink=c["ink"], hue_tail=hue_tail)


def _v4_style_section(spec: dict, house: dict, colours: dict) -> str:
    zh = spec.get("lang") == "zh"
    what = ("an overview figure (\"Figure 1: overview of our approach\")" if spec["kind"] == "architecture"
            else "a method figure")
    illustrations = _V4_STYLE_ILLUSTRATIONS
    if colours["mode"] == "mono" or colours.get("gray_rest"):
        illustrations = illustrations.replace("small pictograms may keep their own muted colours",
                                              "small pictograms are drawn in grays")
    grammar = spec.get("grammar")
    vivid = colours["mode"] == "color" and colours["mood"] == "vivid"
    subject = _V4_WEIGHT_SUBJECTS.get(grammar, _V4_WEIGHT_SUBJECT_DEFAULT)
    weight, words_steps = None, False
    if vivid:
        # 有台阶行（LAYOUT 点名台阶给谁）时数据小图不再说“全用台阶色”，免得和台阶行的“only for”打架；要用台阶色时
        # Colour words 里一定列出台阶色值（10-31 审查 F4）
        data = _V4_COLOUR_WEIGHT_DATA_MAIN if _v4_has_steps_line(spec, colours) else _V4_COLOUR_WEIGHT_DATA_STEPS
        weight = _V4_COLOUR_WEIGHT.format(subject=subject, data=data)
        words_steps = data == _V4_COLOUR_WEIGHT_DATA_STEPS
    elif colours["mode"] == "color" and not colours.get("gray_rest"):
        weight = _V4_COLOUR_ON.format(subject=subject)
    lines = [_V4_STYLE_HEAD.format(what=what), _V4_STYLE_FLAT, _V4_STYLE_PROTAGONIST, illustrations, _V4_STYLE_DATA,
             _V4_STYLE_TEXT.format(title="bold sans-serif" if zh else _V4_TITLE_WORDS[house["title"]],
                                   min_pt="8" if zh else "6.5"),
             _v4_colours_line(colours, grammar), _v4_colour_words(colours, spec["description"], steps=words_steps)]
    if weight:
        lines.append(weight)
    lines.append(_V4_ARROWS.format(head=_V4_HEADS[house["connector"]]))
    lines.append(_V4_DENSITY.format(cover="well over half of the canvas" if vivid else "about half of the canvas or more"))
    if zh:
        lines.append(_V4_ZH_FONT)
    return "\n".join(lines)


def _v4_look_style(spec: dict, house: dict, colours: dict) -> str:
    """照用户挑的参考图画（11-15 晚）：不套丰满 / 简洁 / 期刊那几套画风，长相照 FIGURE 写的（带图那份另有 REFERENCE 段让它
    照附图）；颜色行、颜色词和丰满画法同一套（用户选了颜色用本篇配色）。只用文字那份也用这段，所以这里不提附图。
    不定最小字号、不限字多字少和细节（11-15 晚用户：“复杂粗细都可以，没有局限性”）。"""
    zh = spec.get("lang") == "zh"
    what = ("an overview figure (\"Figure 1: overview of our approach\")" if spec["kind"] == "architecture"
            else "a method figure")
    lines = [
        f"STYLE: {what} drawn by the authors for a top-venue paper (NeurIPS, ICML, ACL, Nature-family journals) and "
        "printed at page width. It must look like a real publication figure, not AI art, a poster, a slide or a marketing "
        "infographic.",
        "- Look: exactly the look that FIGURE describes: its kinds of small icons and pictograms (each row or block gets "
        "its own icon that fits its own content, never one icon repeated everywhere), its text-size hierarchy and density, "
        "its line weights, its dashed rounded containers, dividers, header tabs and highlight marks. Keep all of its "
        "detail: fine lines, many small icons, dense blocks and long labels are all fine.",
        f"- Text: crisp labels in ink {colours['ink']}, every one complete, at the sizes FIGURE gives them (titles, row "
        "names, notes and numbered steps each at their own size, like a real paper figure); math in italic serif like "
        "LaTeX.",
        "- Icons: simple flat vector icons drawn in the colours below; never a logo, brand mark, mascot or trademarked "
        "symbol.",
        _v4_colours_line(colours, spec.get("grammar")),
        _v4_colour_words(colours, spec["description"]),
        _V4_ARROWS.format(head=_V4_HEADS[house["connector"]]),
    ]
    if zh:
        lines.append(_V4_LOOK_ZH_FONT)
    return "\n".join(lines)


def _v4_clean_style(spec: dict, house: dict, colours: dict) -> str:
    """简洁画法第 4 版：线稿原话 + 构图库，颜色行换成不写淡色的新写法（design 4.2）。"""
    zh = spec.get("lang") == "zh"
    what = ("an overview figure (\"Figure 1: overview of our approach\")" if spec["kind"] == "architecture"
            else "a method figure")
    panels = spec.get("grammar") == "multi_panel"
    unit = "panel" if panels else "group"
    mono = colours["mode"] == "mono"
    separator = _HS_SEPARATORS[house["separator"]].format(unit=unit, bar="black" if mono else "main-colour")
    titles = _HS_TITLES[house["title"]].format(unit=unit)
    if panels:
        layout = f"- Panels: {separator}; {titles}; each panel letter sits at the top-left of its panel."
    else:
        layout = (f"- Composition: one connected diagram that follows the layout above, with no panel letters such as "
                  f"(a), (b), A or 1 anywhere; {separator}; {titles}, where the description gives titles.")
    c = colours
    lines = [
        f"STYLE: {what} drawn by the authors in Adobe Illustrator for a top-venue paper (Nature-family journals, "
        "NeurIPS, ICML) and printed 6.5 inches wide. It must look like a real publication figure, not AI art, a poster, "
        "a slide or a marketing infographic.",
        f"- Pure white background; crisp flat vector shapes; {_HS_STROKES[house['stroke']]}; "
        f"{_HS_CORNERS[house['corners']]}.",
        "- " + _HS_FILLS_CLEAN_V4[house["fill"]],
        layout,
        f"- Connectors: {_HS_CONNECTORS[house['connector']]}. Every arrow has exactly one arrowhead, at its destination "
        "end, unless the description explicitly asks for a two-way arrow; feedback or secondary links are dashed.",
        f"- Text: small sans-serif labels in ink {c['ink']}; all math in italic serif like LaTeX (Computer Modern); every "
        f"label readable at print size (about {'8' if zh else '7'} pt or larger); no sentences.",
        "- Mini-plots: thin L-shaped axes with axis labels only; no ticks, no tick numbers, no grids, no legend boxes, no "
        "colour bars.",
        "- Pictures: only flat outline drawings of the real objects named in the description; no generic icons.",
    ]
    # FIGURE 用了第二配角（审查 F5）：简洁画法也写出来，免得 FIGURE 里的词没有对应的颜色
    second = (f"; the second support {'gray' if mono else 'colour'} {c['support'][1]} only for {c['support2_for']}"
              if len(c["support"]) > 1 else "")
    if mono:
        lines.append(f"- Colour: black, white and grays only; tell categories apart by line style (solid, dashed, "
                     f"dotted), hatching or line weight, never by colour; main grays {c['main_deep']} / {c['main_mid']}, "
                     f"support gray {c['support'][0]}{second}; the highlight is a black fill with white text or a thick "
                     "black outline; every fill is white.")
    else:
        # 10-31 审查 R5：用户点名的点睛色、底色在简洁画法里也照用（以前点睛一律主色深档、底一律白，回执却说照用户的画了）
        user_hl = c.get("highlight_key") == "user"
        if not user_hl:
            highlight = f"the single highlight in the main deep colour {c['main_deep']}"
        elif c["highlight_mode"] == "fill_only":
            highlight = f"the single highlight {c['highlight']}, only as a solid fill with dark text on it"
        else:
            highlight = f"the single highlight in {c['highlight']}"
        fills = ("every fill is white" if not c.get("user_ground") else
                 "every fill is white except behind the groups that FIGURE sets apart, which use the ground colour that "
                 f"the request names, {c['user_ground']}")
        lines.append(f"- Colour: main mid {c['main_mid']} for the main thread; {highlight}; support {c['support'][0]} "
                     f"only for the one contrasting category named in the description{second}; everything else ink "
                     f"{c['ink']} and grays; {fills}. The same colour always means the same thing everywhere in the figure.")
    clean_words = c if c.get("highlight_key") == "user" else dict(c, highlight_mode="solid_main")
    lines.append(_v4_colour_words(clean_words, spec["description"], highlight_word=True))
    lines.append(f"- Heatmaps or density shading, only where the description asks for them: one sequential ramp from "
                 f"white through {c['main_mid']} to {c['main_deep']}.")
    if zh:
        lines.append(_V4_ZH_FONT)
    return "\n".join(lines)


def _v4_clean_avoid() -> str:
    return METHOD_AVOID_CLEAN.replace(
        "large pastel boxes around every element, ",
        "large pastel boxes around every element, any pale or tinted zone behind a group, "
        + _V4_TINT_AVOID.replace("; ", ", ") + ", ").rstrip("\n")


def _v4_journal_style(spec: dict, house: dict, colours: dict) -> str:
    """期刊扁平画法第 4 版（11-12）：期刊、会议、学位、课程论文的图像版方法图。白底细线、扁平，主线和一两个关键步骤用本篇
    数据图的颜色（主色取锚色，见 _v4_main_choice 的 journal），可以带少量题目实物的扁平小图标；不画大插画、场景，不分区、
    不加浓彩。构图库照用；颜色行、颜色词的写法和简洁画法一样（点睛没点名时就是主色深档）。"""
    zh = spec.get("lang") == "zh"
    what = ("an overview figure (\"Figure 1: overview of the proposed approach\")" if spec["kind"] == "architecture"
            else "a method figure")
    panels = spec.get("grammar") == "multi_panel"
    unit = "panel" if panels else "group"
    mono = colours["mode"] == "mono"
    separator = _HS_SEPARATORS[house["separator"]].format(unit=unit, bar="black" if mono else "main-colour")
    titles = _HS_TITLES[house["title"]].format(unit=unit)
    if panels:
        layout = f"- Panels: {separator}; {titles}; each panel letter sits at the top-left of its panel."
    else:
        layout = (f"- Composition: one connected diagram that follows the layout above, with no panel letters such as "
                  f"(a), (b), A or 1 anywhere; {separator}; {titles}, where the description gives titles.")
    c = colours
    lines = [
        f"STYLE: {what} drawn by the authors for a peer-reviewed journal or conference paper (IEEE, Elsevier or ACM "
        "style) and printed at column or page width. Flat, restrained and precise, like a figure a careful researcher "
        "builds in Adobe Illustrator; it must look like a real publication figure, not AI art, a poster, a slide or a "
        "marketing infographic.",
        f"- Pure white background; crisp flat vector shapes; {_HS_STROKES[house['stroke']]}; "
        f"{_HS_CORNERS[house['corners']]}.",
        "- " + _HS_FILLS_JOURNAL_V4[house["fill"]],
        layout,
        f"- Connectors: {_HS_CONNECTORS[house['connector']]}. Every arrow has exactly one arrowhead, at its destination "
        "end, unless the description explicitly asks for a two-way arrow; feedback or secondary links are dashed.",
        f"- Text: small sans-serif labels in ink {c['ink']}; all math in italic serif like LaTeX (Computer Modern); every "
        f"label readable at print size (about {'8' if zh else '7'} pt or larger); no sentences.",
        "- Mini-plots: thin L-shaped axes with axis labels only; no ticks, no tick numbers, no grids, no legend boxes, no "
        "colour bars.",
        "- Icons: small flat icons of the real objects named in the description, at most one beside a box and about the "
        "height of two text lines, in one or two tones of the main colours or gray; no large illustrations, no scenery, "
        "no people unless the description names them, no generic icons.",
    ]
    second = (f"; the second support {'gray' if mono else 'colour'} {c['support'][1]} only for {c['support2_for']}"
              if len(c["support"]) > 1 else "")
    if mono:
        lines.append(f"- Colour: black, white and grays only; tell categories apart by line style (solid, dashed, "
                     f"dotted), hatching or line weight, never by colour; main grays {c['main_deep']} / {c['main_mid']}, "
                     f"support gray {c['support'][0]}{second}; the highlight is a black fill with white text or a thick "
                     "black outline; every other fill is white.")
    else:
        user_hl = c.get("highlight_key") == "user"
        if not user_hl:
            highlight = f"the single highlight in the main deep colour {c['main_deep']}"
        elif c["highlight_mode"] == "fill_only":
            highlight = f"the single highlight {c['highlight']}, only as a solid fill with dark text on it"
        else:
            highlight = f"the single highlight in {c['highlight']}"
        fills = ("every other fill is white" if not c.get("user_ground") else
                 "every other fill is white except behind the groups that FIGURE sets apart, which use the ground "
                 f"colour that the request names, {c['user_ground']}")
        lines.append(f"- Colour: the colours of this paper's data figures: main deep {c['main_deep']} and main mid "
                     f"{c['main_mid']} for the main path and the filled key steps; {highlight}; support "
                     f"{c['support'][0]} only for the one contrasting category named in the description{second}; "
                     f"everything else ink {c['ink']} and grays; {fills}. The same colour always means the same thing "
                     "everywhere in the figure.")
    words = c if c.get("highlight_key") == "user" else dict(c, highlight_mode="solid_main")
    lines.append(_v4_colour_words(words, spec["description"], highlight_word=True))
    lines.append(f"- Heatmaps or density shading, only where the description asks for them: one sequential ramp from "
                 f"white through {c['main_mid']} to {c['main_deep']}.")
    if zh:
        lines.append(_V4_ZH_FONT)
    return "\n".join(lines)


def _v4_journal_avoid() -> str:
    """期刊扁平画法的避免项：丰满那份（题目里点名的实物小图标可以画，没点名的通用图标不画）加上不许淡彩分区、大插画。"""
    return METHOD_AVOID.replace(
        "saturated background zones, ",
        "saturated background zones, any pale or tinted zone behind a group, large illustrations or scenery, "
        + _V4_TINT_AVOID.replace("; ", ", ") + ", ").rstrip("\n")


# ---------- 11-16 新加的三种画法（每篇一种画风；和丰满一样内容丰满，长相不同） ----------
# 用户 11-16：美赛几篇的 AI 图“很像，很容易看出来是我们软件做出来的”，选了“每篇换一种画风”。三种都先出小样给用户挑过
# （D:/Modex-work/img1030/style1116/）。构图句照简洁、期刊扁平那样只写骨架（丰满那份 LAYOUT 细节行写死了实色填充、白框，
# 和线描、块面、工程线图的长相打架）；颜色行、颜色词和丰满同一套。

def _what(spec: dict) -> str:
    return ("an overview figure (\"Figure 1: overview of our approach\")" if spec["kind"] == "architecture"
            else "a method figure")


def _v4_text_line(spec: dict, house: dict) -> str:
    zh = spec.get("lang") == "zh"
    return _V4_STYLE_TEXT.format(title="bold sans-serif" if zh else _V4_TITLE_WORDS[house["title"]],
                                 min_pt="8" if zh else "6.5")


def _v4_inkline_style(spec: dict, house: dict, colours: dict) -> str:
    lines = [
        f"STYLE: {_what(spec)} by the authors for a Nature Reviews-style article or a top-venue paper, about 6.5 inches "
        "wide, drawn as a precise ink line illustration: rich in real content (the actual objects, small data drawings, "
        "formulas, labelled flows) yet airy and orderly, with one clear protagonist; a real publication figure, not AI "
        "art, a poster, a slide, an app screen or an infographic.",
        f"- Ink line drawing: every object, block and arrow is drawn with one even dark outline (about 1 pt, ink "
        f"{colours['ink']}) with rounded joins; inside the outlines everything is white except the spot colours below; a "
        "few fine interior lines (seams, ribs, windows, layers) make each object read as the real thing; no shadows, "
        "glows, gradients, gloss, textures, 3-D or perspective.",
        "- Spot colour: the main colours fill only the key parts inside the outlines (the protagonist's core, the main "
        "path, the highlight), about a quarter of the drawn area; every other object stays ink on white.",
        _V4_STYLE_PROTAGONIST,
        "- Illustrations: only the real objects in the description, as front, side, top or cut-away line drawings in one "
        "style and one level of detail; people as simple outlined figures without faces.",
        "- Grouping: no boxes or cards around groups; groups are set apart by white space and a small bold heading with a "
        "short thin rule under it; any box that FIGURE asks for is white with the ink outline.",
        "- Data drawings: thin ink line drawings in the data's actual form (bars, cells, curves, distributions), with only "
        "the key series or cells filled in the main colours; thin L-shaped axes with axis labels only: no ticks, numbers, "
        "grids, legends or colour bars.",
        _v4_text_line(spec, house),
        _v4_colours_line(colours, spec.get("grammar")),
        _v4_colour_words(colours, spec["description"]),
        f"- Arrows: thin ink arrows with one head at the destination, unless the description asks for two; arrows on the "
        f"main path are in the main deep colour; feedback or side links are dashed; arrowheads are "
        f"{_V4_HEADS[house['connector']]}.",
        "- Density: the figure feels full but airy: line drawings, labels and small plots spread over about half of the "
        "canvas or more; colour stays a spot accent inside the drawings; add nothing that the description does not ask "
        "for.",
    ]
    return "\n".join(lines + ([_V4_ZH_FONT] if spec.get("lang") == "zh" else []))


def _v4_flatshape_style(spec: dict, house: dict, colours: dict) -> str:
    lines = [
        f"STYLE: {_what(spec)} by the authors for a Cell Press or Nature-family paper, about 6.5 inches wide, built from "
        "crisp flat colour shapes: rich in real content (the actual objects, small data drawings, formulas, labelled "
        "flows) yet calm and orderly, with one clear protagonist; a real publication figure, not AI art, a poster, a "
        "slide, an app screen or an infographic.",
        "- Flat shapes without outlines: every object is built from flat solid shapes with crisp edges and no stroke at "
        "all; each object uses two or three flat tones of its own colour, a slightly darker flat shape marking its shaded "
        "side or its parts, never a gradient; forms are simplified to clean geometric shapes; no shadows, glows, gloss, "
        "textures, 3-D or perspective.",
        _V4_STYLE_PROTAGONIST,
        "- Illustrations: only the real objects in the description, as flat front, side, top or cut-away silhouettes in "
        "one style and one level of detail; people as simple flat silhouettes without faces.",
        "- Grouping: no cards or frames around groups; groups sit on the white canvas, set apart by space and a bold "
        "heading; boxes that FIGURE asks for are white with a thin light-gray outline, except a highlighted one, which is "
        "a solid flat shape with bold white text.",
        "- Data drawings: solid flat bars, cells, dots and areas in the data's actual form, without outlines; thin "
        "L-shaped axes with axis labels only: no ticks, numbers, grids, legends or colour bars.",
        _v4_text_line(spec, house),
        _v4_colours_line(colours, spec.get("grammar")),
        _v4_colour_words(colours, spec["description"]),
        "- Colour weight: the drawn objects and the main path carry solid flat fills in the main colours; the support "
        "colour fills the second kind of object; colour covers about a third of the canvas, always inside the drawn "
        "shapes, never as a ground behind a group.",
        f"- Arrows: solid flat arrows without outlines, one head at the destination unless the description asks for two; "
        f"labels sit beside them; feedback or side links are dashed; arrowheads are {_V4_HEADS[house['connector']]}.",
        "- Density: the figure feels full, with shapes and labels covering about half of the canvas or more, but no "
        "filler; generous space only around the protagonist; add nothing that the description does not ask for.",
    ]
    return "\n".join(lines + ([_V4_ZH_FONT] if spec.get("lang") == "zh" else []))


def _v4_technical_style(spec: dict, house: dict, colours: dict) -> str:
    lines = [
        f"STYLE: {_what(spec)} by the authors for an engineering journal (IEEE Transactions, Applied Energy, Nature "
        "Energy), about 6.5 inches wide, drawn as a precise technical schematic: rich in real content (the actual "
        "objects, small data drawings, formulas, labelled flows), exact and orderly, with one clear protagonist; a real "
        "publication figure, not AI art, a poster, a slide, an app screen or an infographic.",
        "- Technical line work: objects as precise orthographic line drawings (front, side, top or cross-section) with "
        "crisp outlines of about 1 pt and clearly thinner detail lines, thin dash-dot centre lines and leader lines; cut "
        "faces are flat light gray; no shadows, glows, gradients, gloss, textures, 3-D or perspective.",
        "- Callouts: labels that name parts of a drawing are joined to them by thin straight leader lines ending in a "
        "small dot; other labels sit next to what they name.",
        "- Blocks and wiring: blocks are square-cornered white boxes with thin ink outlines; connectors run orthogonally "
        "with right-angle bends and small solid heads, with a small junction dot where a line splits; feedback or side "
        "links are dashed.",
        _V4_STYLE_PROTAGONIST,
        "- Data drawings: thin line plots in the data's actual form with the key series in the main colour; thin L-shaped "
        "axes with axis labels only: no ticks, numbers, grids, legends or colour bars.",
        _v4_text_line(spec, house),
        _v4_colours_line(colours, spec.get("grammar")),
        _v4_colour_words(colours, spec["description"]),
        "- Colour on the drawings: the main colours mark the main path and the key parts of the drawings as solid flat "
        "fills; everything else is ink and grays on white.",
        "- Density: dense but exact: drawings, callouts and blocks cover about half of the canvas or more, aligned on a "
        "clean grid; add nothing that the description does not ask for.",
    ]
    return "\n".join(lines + ([_V4_ZH_FONT] if spec.get("lang") == "zh" else []))


_NEW_LOOK_STYLES = {"inkline": _v4_inkline_style, "flatshape": _v4_flatshape_style, "technical": _v4_technical_style}
_NEW_LOOK_AVOID_TAIL = {
    "inkline": " Also avoid: thick cartoon outlines, colour fills on every object, and boxes or cards around groups.",
    "flatshape": " Also avoid: outlines or strokes around shapes, cartoon faces, eyes or mascots, and boxes or cards "
                 "around groups.",
    "technical": " Also avoid: hatching or patterned fills, blueprint-blue or dark backgrounds, grid paper, title blocks "
                 "or drawing frames, and rounded bubbly shapes.",
}
# 背景示意图（kind=schematic）跟着本篇画法换物件的画法（11-16：以前一律细线浅灰小物件，几篇一个样）
_NEW_LOOK_SCHEMATIC_OBJECTS = {
    "inkline": ("- Objects are ink line drawings: one even dark outline with a few interior detail lines, white inside; "
                "the accent color {accent} only as small spot fills where the description asks for emphasis. No other "
                "colors.\n"),
    "flatshape": ("- Objects are flat silhouettes without outlines, built from two or three flat tones each (a slightly "
                  "darker flat shape for the shaded side, never a gradient); the accent color {accent} only where the "
                  "description asks for emphasis, everything else in grays. No other colors.\n"),
    "technical": ("- Objects are precise orthographic line drawings with thin leader-line callouts; cut faces flat light "
                  "gray; the accent color {accent} only on the key parts the description names. No other colors.\n"),
}


def _v4_reference_section(reference) -> str | None:
    if not isinstance(reference, dict):
        return None
    note = str(reference.get("note_en") or "").strip()
    if not note or not ATTACH_RE.search(note):
        raise ValueError("参考图的 note_en 要写明附图只当构图参考（得提到 attached image）")
    # 用户在图表库挑的参考图（11-15 晚）：排法和长相都照它；软件自己登记的顶刊参考图照旧只借构图骨架
    return note + "\n" + (_V4_REFERENCE_LOOK_FRAME if reference.get("mode") == "look" else _V4_REFERENCE_FRAME)


def _v4_schematic_style(spec: dict, house: dict, colours) -> str:
    palette = spec.get("palette")
    if palette == "mono" or house["palette"]["mode"] == "mono":
        pal = "mono"
    elif isinstance(palette, list) and palette:
        pal = [palette[0], "#F3F3F3"]
    elif colours and colours.get("mode") == "color":
        pal = [colours["main_mid"], "#F3F3F3"]
    else:
        pal = [house["palette"]["accent"], "#F3F3F3"]
    style = _paper_style("schematic", pal, v4=True)
    objects = _NEW_LOOK_SCHEMATIC_OBJECTS.get(house.get("look"))
    if objects and pal != "mono":
        # 11-16：背景图的物件画法跟着本篇画法（线描点彩、块面剪影、工程线图）；黑白照旧那一句
        style = re.sub(r"(?m)^- Objects are simplified geometric drawings:.*\n", lambda _m: objects.format(accent=pal[0]),
                       style, count=1)
    if _gray_paper_colours(colours) and _MONO_OWN_DONE.search(spec["description"]):
        # 背景图不走 Colour words 那一行（11-03 审查）：FIGURE 里换过的“本色”说法在这里补一句它指什么，和别的构图同一句
        style = style.rstrip("\n") + f"\n- {_MONO_OWN_DEFINITION}.\n"
    return style


# ---------- 黑白配色下的“本色”说法（11-01，10-31 全面验证审读 ①②） ----------
# 规程让写规格的 AI 不分配色照一套写：物件本色写 "in its own colour"、介质写 "in its own dull colour"，有本色的物件写进
# colour.objects，颜色名常紧挨着物件名（规程示例 "purple eggplants, red chili peppers and brown mushrooms"）。彩色配色由颜色行
# 给出物件色值；黑白配色（和“黑白版式 + 用户这次点名几样颜色”的 gray_rest）丢掉了 colour.objects，FIGURE 里这些说法却原样
# 留着，和颜色行的 "no hue anywhere" 打架，可能画出彩色蔬菜。所以只在黑白时把它们换成灰度说法：
#   - “本色”类：own / natural / realistic / real / true-to-life / true / lifelike / different / distinct（可带 dull、flat 这类
#     修饰）colour(s) → shade(s) of gray；
#   - colour.objects 里登记的物件（含介质）名字前紧挨着的颜色名（可带 light、dark 这类修饰）→ dark-gray / mid-gray / light-gray，
#     深浅按这个物件本色（OBJECT_TONES 的 L*），表里没有的按颜色名；
#   - 带色相的灰（blue-gray、bluish gray、gray-blue）→ gray（11-01：画廊示例 system-dynamics 写了 blue-gray crevasses）；
#   - 引号里的字（图上的标签）一律不动；没有可换的原样不变。
# 彩色配色不走这里，提示词逐字节不变。不挨着已登记物件的颜色名（比如 green roofs、red blood cells）不替换，免得改坏意思，
# 由 prompt_problems 报出来（_mono_colour_problems），让写规格的 AI 换个不带颜色的说法。
# 11-03 审查后：专名（Yellow River、Red Sea）、靠颜色区分两组的（red team versus blue team，换成一种灰就没区别了）不换；
# real / true colour 只有跟在 in、its、their、with 后面才算本色说法；“每框一色”类的 different / distinct colour 在真否定句里
# （do not give each box a different colour）不换。物件前的颜色名、本色说法换成灰度时不看否定（第二轮审查）：同一小句里
# 不相干的否定词（without a lid、does not tip over）曾让它们原样留着、和颜色行打架；换了在黑白图里意思不变，漏换才会画出颜色。
# 这道自查只查常见说法、不穷尽，只为省一次生图的钱：出图后量色（colour_audit 的 hue_px）才是黑白图有没有颜色的硬判据，
# 所以不把词表越列越长；误伤靠退回说明解决（引号里的字不查），只给几个和颜色无关的常见术语开例外（_MONO_TERMS）。
_MONO_OWN_COLOUR = re.compile(
    r"(?i)\b(own|natural|realistic|real|true-to-life|true|life-?like|different|distinct)((?:[ -](?:dull|muted|flat|soft|"
    r"plain|natural|realistic|real|true|mid-tone|"
    r"deep|dark|light))*)[ -]colou?r(s?)\b(?![ -](?:steps|famil(?:y|ies)|words|palettes?|schemes?|maps?|cod(?:e|es|ed|ing)"
    r"|scales?|legends?|keys?|bars?|wheels?|images?)\b)")
_MONO_HUE_TIER = {
    "red": "mid", "reddish": "mid", "crimson": "mid", "scarlet": "mid", "maroon": "dark", "orange": "mid",
    "yellow": "light", "yellowish": "light", "golden": "light", "green": "mid", "greenish": "mid", "blue": "mid",
    "bluish": "mid", "teal": "mid", "cyan": "mid", "turquoise": "mid", "magenta": "mid", "purple": "dark",
    "purplish": "dark", "violet": "dark", "pink": "light", "pinkish": "light", "brown": "dark", "brownish": "dark",
}
_MONO_HUE_ALT = "|".join(sorted(_MONO_HUE_TIER, key=len, reverse=True))
_MONO_GRAY_WORDS = {"dark": "dark-gray", "mid": "mid-gray", "light": "light-gray"}
# 带色相的灰：blue-gray、bluish gray、gray-blue 这类（任何地方，不只物件前）→ gray / grey。只认连字符写法和 -ish 加空格的写法，
# blue gray 这种空格分开的不认（可能是两种颜色），留给自查报出来
_MONO_HUE_GRAY = re.compile(
    r"(?i)(?<![\w'-])(?:(?:" + _MONO_HUE_ALT + r")-(gr[ae]y)\b|(?:" + "|".join(h for h in _MONO_HUE_TIER if h.endswith("ish"))
    + r") (gr[ae]y)\b|(gr[ae]y)-(?:" + _MONO_HUE_ALT + r")\b)")
# 引号里的字：图上的标签（TEXT RULES 要逐字照画），不换也不查
_MONO_QUOTED = re.compile(r'("[^"\n]*"|“[^”\n]*”)')
# 换过的“本色”说法在 Colour words 行里补一句它指什么（不写 colour 一词，免得自查当成没换掉的说法）
_MONO_OWN_DONE = re.compile(r"(?i)\b(?:own|natural|real|true)\b(?:[ -][a-z-]+){0,3}? shades? of gray\b")
_MONO_OWN_DEFINITION = '"its own shade of gray" is a gray as light or dark as that thing is in life, never a hue'
# 自查兜底：小写的颜色名（句首、括号或破折号后面大写、后面接小写词的也算；Red Sea、Green's function 这类专名不算，
# 和 _mono_proper_name 同一口径），以及“彩色”类说法
_MONO_HUE_RESIDUE = re.compile(
    r"\b(?:" + _MONO_HUE_ALT + r")\b(?!['’]s\b)"
    r"|(?:^|(?<=[.:;!?)\]\"”—–-] )|(?<=[(\[—–]))(?:" + _MONO_HUE_ALT.title() + r")\b(?=[ -][a-z])"
    r"|(?i:\bcolou?rful\b|\bmulti-?colou?red\b|\bin full colou?r\b)", re.M)
# 只放这几个和颜色没关系、数模里又常见的术语（11-03 审查）；别的术语（green hydrogen、red tide……）靠退回说明，不往这里加
_MONO_TERMS = re.compile(r"(?i)\bgolden[ -](?:section|ratio|mean)\b|\bred[ -]black\b|\bpink noise\b")
# 否定词只管它真正否定的那一处（11-03 审查，第二轮收窄）：
#   - 紧跟着的颜色名：never red or blue、no purple、nothing is green、without any orange、isn't red；
#   - “没有一样是这个颜色”：no box is red、nothing on the map is green、none of the boxes are red；
#   - 上色一类动词的否定，到下一个动词、小句为止：do not paint it red、never use different colours、do not give each box a
#     different colour。
# without 和 no 一样只管紧跟的（without a handle shows a red buoy 里管的是 handle）；别的动词的否定（never sinks、does not tip
# over、never overlap the red buoy）不管后面的颜色名。这是近似判断，只给自查和 different colour 一类说法用（见 _mono_own_counts），
# 换成灰度那一步不看它；漏网的出图后量色还会查
_MONO_NEG_NEAR = re.compile(
    r"(?i)(?:\b(?:no|not|never|nothing|none|nor|without|unless)\b|n['’]t\b)"
    r"(?:\s+(?:any|a|an|the|even|other|them|is|are|be|being|in|of|use|uses|using|colou?red))*\s+"
    r"(?:(?:" + _MONO_HUE_ALT + r")\b[\s,-]*(?:(?:or|and|nor)\s+)?(?:(?:no|not)\s+)?)*$")
_MONO_NEG_NONE = re.compile(
    r"(?i)\b(?:no|nothing|none)\b(?:(?!\b(?:and|but|while)\b)[^,;:.!?\n]){0,60}?\b(?:is|are|was|were|be|looks?|gets?)\s+"
    r"(?:(?:colou?red|painted|drawn|shown|filled|shaded|tinted)\s+)?(?:in\s+)?(?:(?:any|a|an)\s+)?$")
_MONO_NEG_VERB = re.compile(
    r"(?i)(?:\b(?:not|never)\b|n['’]t\b)\s+(?:(?:ever|be|been|get|gets|got|\w+ly)\s+){0,2}"
    r"(?:paint\w*|colou?r(?:s|ed|ing)?|fill\w*|tint\w*|shad(?:e|es|ed|ing)|us(?:e|es|ed|ing)|giv(?:e|es|en|ing)|gave"
    r"|mak(?:e|es|ing)|made|add(?:s|ed|ing)?|turn(?:s|ed|ing)?|mark(?:s|ed|ing)?|highlight\w*|draw(?:s|n|ing)?|drew"
    r"|render\w*|show(?:s|n|ed|ing)?)\b"
    r"(?:(?!\b(?:and|but|while|that|which|who|where|is|are|was|were|has|have|had|shows|sits|holds|carries|contains"
    r"|stands|lies|floats|rests)\b)[^,;:.!?\n]){0,80}$")
_MONO_OWN_AFTER = re.compile(r"(?i)\b(?:in|its|their|with)(?: (?:its|their|the))? $")


def _gray_paper_colours(colours) -> bool:
    """这张图的配色是黑白（mode=mono），或黑白版式里只有用户点名的几样上色（gray_rest）：物件都画成灰。"""
    c = colours if isinstance(colours, dict) else {}
    return c.get("mode") == "mono" or bool(c.get("gray_rest"))


def _mono_negated(text: str, pos: int) -> bool:
    """text[pos:] 开头这个颜色词（或“本色”说法）是不是被否定了。"""
    start = max(text.rfind(ch, 0, pos) for ch in ";.:!?\n") + 1
    before = text[max(start, pos - 240):pos]
    return bool(_MONO_NEG_NEAR.search(before) or _MONO_NEG_NONE.search(before) or _MONO_NEG_VERB.search(before))


def _mono_own_counts(m) -> bool:
    """_MONO_OWN_COLOUR 的这一处算不算要换（自查也照它）的说法：
    - 本色（own、natural、realistic、lifelike、true-to-life colour）一律算，不看否定：换成 shade of gray 在黑白图里意思不变；
    - real / true 只有跟在 in、its、their、with 后面才算（in its true colour、apples with true colours 算，the true colour
      of the data、never use real colours 不算）；
    - “每框一色”类的 different / distinct colour 被否定时不算（do not give each box a different colour 原样留着）。"""
    text, pos = m.string, m.start()
    word = m.group(1).lower()
    if word in ("real", "true"):
        return bool(_MONO_OWN_AFTER.search(text[max(0, pos - 20):pos]))
    if word in ("different", "distinct"):
        return not _mono_negated(text, pos)
    return True


def _mono_proper_name(m) -> bool:
    """物件名前的颜色名是不是专名的一部分（Yellow River、Red Sea、Green Bay）：物件名也大写，或颜色名大写、紧跟在句中一个词
    后面（the Yellow river）。句首、括号或破折号后面的大写（(Purple eggplants、— Purple eggplants）是普通颜色名，照换。
    和自查放过大写颜色词同一个口径（_MONO_HUE_RESIDUE）。"""
    if not m.group(0)[0].isupper():
        return False
    head = m.string[:m.start()].rstrip()
    return m.group(3)[0].isupper() or (bool(head) and (head[-1].isalnum() or head[-1] in ",&'’"))


def _mono_object_patterns(spec: dict) -> list:
    """colour.objects 里登记的物件 → [(名字的正则, 这个物件本色的深浅 dark/mid/light 或 None, 是不是介质)]。"""
    colour = spec.get("colour") if isinstance(spec.get("colour"), dict) else {}
    out = []
    for item in colour.get("objects") or []:
        if not isinstance(item, dict) or not isinstance(item.get("name"), str):
            continue
        name = re.sub(r"(?i)^(?:the|a|an)\s+", "", item["name"].strip())
        words = [re.escape(w) for w in name.split()]
        if not words:
            continue
        if words[-1].endswith("s") and not words[-1].endswith("ss") and len(words[-1]) > 3:
            words[-1] = words[-1][:-1]           # 单复数都认：the chili peppers ↔ chili pepper（grass ↔ grasses 不去 s）
        tone = OBJECT_TONES.get(_norm_name(item.get("colour")))
        tier = None
        if tone:
            mid_l = sum(tone[0]) / 2
            tier = "dark" if mid_l < 40 else ("light" if mid_l >= 65 else "mid")
        out.append((r"\s+".join(words) + r"(?:s|es)?\b", tier, bool(item.get("medium"))))
    return out


def _mono_words_plain(text: str, objects: list) -> str:
    """一段不含引号的文字：换掉“本色”说法、带色相的灰和已登记物件前的颜色名（见上面的说明）。介质（水、空气、土）前的颜色名直接去掉：
    颜色行已经给了它两档灰。"""
    text = _MONO_OWN_COLOUR.sub(lambda m: f"{m.group(1)}{m.group(2)} shade{m.group(3)} of gray" if _mono_own_counts(m)
                                else m.group(0), text)

    def plain_gray(m):
        word = next(g for g in m.groups() if g)
        return word[0].upper() + word[1:] if m.group(0)[0].isupper() else word.lower()
    text = _MONO_HUE_GRAY.sub(plain_gray, text)
    for name_pat, tier, medium in objects:
        rx = re.compile(r"(?i)(?<![\w'-])(?:(light|dark|deep|bright|vivid|dull|muted|soft)[ -])?((?:" + _MONO_HUE_ALT
                        + r")(?:-(?:" + _MONO_HUE_ALT + r"))*)(?:-colou?red)?[ -]+(" + name_pat + ")")
        # 同一样东西前面写了两种颜色（red team versus blue team）：颜色就是用来区分的，换成一种灰区别就没了；不换，留给自查退回
        if len({m.group(2).lower() for m in rx.finditer(text) if not m.group(3)[0].isupper()}) > 1:
            continue

        def gray(m, tier=tier, medium=medium):
            # 不看否定（第二轮审查）："Do not draw purple eggplants" 换成 "do not draw dark-gray eggplants"，黑白图里意思不变
            if _mono_proper_name(m) or _MONO_TERMS.fullmatch(m.group(0)):
                return m.group(0)
            capital = m.group(0)[0].isupper()
            if medium:
                name = m.group(3)
                return name[0].upper() + name[1:] if capital else name
            mod = (m.group(1) or "").lower()
            level = ("light" if mod == "light" else "dark" if mod in ("dark", "deep")
                     else tier or _MONO_HUE_TIER[m.group(2).split("-")[0].lower()])
            word = _MONO_GRAY_WORDS[level]
            return (word[0].upper() + word[1:] if capital else word) + " " + m.group(3)
        text = rx.sub(gray, text)
    return text


def _mono_figure_words(text: str, spec: dict) -> str:
    """黑白配色：FIGURE、LAYOUT、STYLE 里的“本色”说法和已登记物件前的颜色名换成灰度；引号里的字不动。"""
    objects = _mono_object_patterns(spec)
    parts = _MONO_QUOTED.split(text)
    # 引号外的字连成一段再换（\0 占着标签的位置）：否定词、同一样东西的两种颜色可能隔着标签
    parts[0::2] = _mono_words_plain("\0".join(p.replace("\0", "") for p in parts[0::2]), objects).split("\0")
    return "".join(parts)


def _mono_colour_problems(sections, colours) -> list:
    """黑白配色的兜底自查：FIGURE、LAYOUT、STYLE（引号里的标签不算；被否定的不算，见 _mono_negated）还留着会引出颜色的说法
    （“本色”说法、颜色名、colourful 这类），就报出来。颜色行本身的灰阶说法（no hue、light neutral gray 等）不在查的词里。
    只查常见说法、不穷尽：这道只为省一次生图的钱，出图后量色（colour_audit 的 hue_px）才是硬判据。第一条带上怎么改。"""
    if not _gray_paper_colours(colours) or (colours or {}).get("v") != 1:
        return []
    problems, seen = [], set()
    for name, body in sections:
        if name not in ("FIGURE", "LAYOUT", "STYLE"):
            continue
        text = _MONO_TERMS.sub('""', _MONO_QUOTED.sub('""', body))
        for rx in (_MONO_OWN_COLOUR, _MONO_HUE_RESIDUE):
            for m in rx.finditer(text):
                counts = _mono_own_counts(m) if rx is _MONO_OWN_COLOUR else not _mono_negated(text, m.start())
                if not counts or (name, m.group(0).lower()) in seen:
                    continue
                seen.add((name, m.group(0).lower()))
                hit = text[max(0, m.start() - 30):m.end() + 25].replace("\n", " ")
                problems.append(f"黑白配色，{name} 段还有会引出颜色的说法“{m.group(0)}”：…{hit}…" + ("" if problems else (
                    "（怎么改：物件本色写 in its own colour，有本色的物件写进 colour.objects、颜色名紧挨着物件名，工具会换成灰度；"
                    "两组东西靠颜色区分的写 dark-gray、light-gray 或实线、虚线；别的地方写 gray、white 或角色词。术语、方法名、"
                    "地名（如 green hydrogen）要上图就加英文双引号并写进 strings，引号里的字不查；不上图的换个说法）")))
    return problems


def build_spec_prompts(spec: dict, *, house: dict | None = None, colours: dict | None = None, reference=None,
                       wireframe: bool = False, project_style: bool = False) -> dict:
    """图规格 → {"prompt": 发出去的那份, "text_only": 只用文字的那份}。reference 为 None 时两份相同；
    wireframe=True 是原来的线框重绘（--reference 程序画的线框）；第 3 版本篇、没有 house 时照原样拼（逐字不变）。"""
    if not _is_v4(house):
        text = _build_spec_prompt_v3(spec, reference=wireframe, house=house)
        return {"prompt": text, "text_only": text}
    house = validate_house_style(house)
    spec = validate_spec(spec)
    if colours is None:
        colours = figure_colours(house, spec)
    zh = spec.get("lang") == "zh"
    gray = _gray_paper_colours(colours)
    if gray:
        # 黑白（11-01）：FIGURE 里的“本色”说法、已登记物件前的颜色名换成灰度（_mono_figure_words）；彩色配色不走这里
        spec = dict(spec, description=_mono_figure_words(spec["description"], spec))
    sections = [("FIGURE", "FIGURE: " + spec["description"])]
    if not wireframe:
        sections.append(("CANVAS", f"CANVAS: one figure about {_aspect_words(request_aspect(spec, house))}; spread the "
                                   "content over the whole canvas, with no empty strip along any edge."))
    text_rules = (PAPER_TEXT_RULE + "\n" + "\n".join(f'- "{s}"' for s in spec["strings"])
                  + ("\n" + ZH_TEXT_RULE if zh else ""))
    if spec["kind"] == "schematic":
        sections.append(("TEXT", text_rules))
        sections.append(("STYLE", _v4_schematic_style(spec, house, colours).rstrip("\n")
                         + ("\n- " + _LOOK_DIRECTIONS[house["look"]] if project_style else "")
                         + ("\n" + _V4_ZH_FONT if zh else "")))
        avoid = PAPER_AVOID.rstrip("\n") + " Also avoid " + _V4_TINT_AVOID + "."
    elif spec.get("reference_image"):
        # 照用户挑的参考图画（11-15 晚）：构图句只写骨架（排法照 FIGURE），STYLE、AVOID 换成照参考图长相的那份
        sections.append(("LAYOUT", _v4_layout_section(spec, colours, house, clean=True)))
        sections.append(("TEXT", text_rules))
        sections.append(("STYLE", _v4_look_style(spec, house, colours)))
        avoid = _V4_LOOK_AVOID
    elif house["look"] == "clean":
        sections.append(("LAYOUT", _v4_layout_section(spec, colours, house, clean=True)))
        sections.append(("TEXT", text_rules))
        sections.append(("STYLE", _v4_clean_style(spec, house, colours)))
        avoid = _v4_clean_avoid()
    elif house["look"] == "journal":
        # 期刊扁平（11-12）：构图句和简洁画法一样只写骨架，STYLE 换成期刊扁平那份
        sections.append(("LAYOUT", _v4_layout_section(spec, colours, house, clean=True)))
        sections.append(("TEXT", text_rules))
        sections.append(("STYLE", _v4_journal_style(spec, house, colours)))
        avoid = _v4_journal_avoid()
    elif house["look"] in _NEW_LOOK_STYLES:
        # 11-16 新加的三种画法（线描点彩、块面剪影、工程线图）：构图句只写骨架，STYLE、AVOID 换成那一种的
        sections.append(("LAYOUT", _v4_layout_section(spec, colours, house, clean=True)))
        sections.append(("TEXT", text_rules))
        sections.append(("STYLE", _NEW_LOOK_STYLES[house["look"]](spec, house, colours)))
        avoid = _V4_AVOID + _NEW_LOOK_AVOID_TAIL[house["look"]]
    else:
        sections.append(("LAYOUT", _v4_layout_section(spec, colours, house, clean=False)))
        sections.append(("TEXT", text_rules))
        sections.append(("STYLE", _v4_style_section(spec, house, colours)))
        avoid = _V4_AVOID
    if gray:
        # 构图句里的“本色”（剖面图的 the subject's own flat colours）和规格写进颜色行的那几句（配角、点睛给谁）也一样换
        sections = [(name, _mono_figure_words(body, spec) if name in ("LAYOUT", "STYLE") else body)
                    for name, body in sections]
    head = [WIREFRAME_INSTRUCTION] if wireframe else []
    text_only = "\n\n".join(head + [body for _, body in sections] + [avoid])
    ref = None if wireframe else _v4_reference_section(reference)
    if ref is None:
        return {"prompt": text_only, "text_only": text_only}
    prompt = "\n\n".join(head + [body for _, body in sections] + [ref, avoid])
    return {"prompt": prompt, "text_only": text_only}


def build_free_prompt(prompt: str, lang: str, colours: dict | None) -> str:
    """一句话生图（不带规格）的新外壳：用户写了颜色、画风就照用户的，否则用本篇第 4 版的配色和 v4b 的禁淡彩项。
    colours 为 None（第 3 版本篇、简洁、黑白以外取不到配色时）照旧 build_prompt。"""
    if not colours:
        return build_prompt(prompt, lang)
    prefix = ZH_LANG_PREFIX if lang == "zh" else EN_LANG_PREFIX
    c = colours
    if c.get("mode") == "mono":
        colour_text = ("Colours: If the request names colours or a style, follow the request; otherwise: black, white "
                       "and grays only on a pure white canvas; panels, boxes and tabs are white with thin outlines; main "
                       f"grays {c['main_deep']} / {c['main_mid']}; ink {c['ink']} for text and thin lines.")
    else:
        hl = (f"the main deep colour {c['main_deep']} as a solid tag with white text" if c["highlight_mode"] == "solid_main"
              else c["highlight"])
        colour_text = ("Colours: If the request names colours or a style, follow the request; otherwise: the canvas is "
                       "pure white; panels, boxes and tabs are white with thin outlines; colour lives only in the drawn "
                       "objects, small data drawings, arrows and thin outlines; main colours "
                       f"{c['main_deep']} / {c['main_mid']}; the support colour {c['support'][0]} only for a second "
                       f"kind of item; the highlight {hl} only on the single key element; ink {c['ink']} for text and "
                       "thin lines; no other hues.")
    avoid = "Avoid: any pale or tinted zone behind a group; " + _V4_TINT_AVOID + "."
    return (prefix + prompt + "\n\n图表上方不需要标题。白色背景，无水印无签名无装饰边框。内容丰富专业。\n"
            + colour_text + "\n" + avoid + SAFETY_SUFFIX)


def _prompt_sections(prompt: str) -> list:
    out = []
    for part in prompt.split("\n\n"):
        head = part.split(":", 1)[0]
        name = {"FIGURE": "FIGURE", "CANVAS": "CANVAS", "TEXT RULES": "TEXT", "STYLE": "STYLE", "REFERENCE": "REFERENCE",
                "AVOID": "AVOID", "STRICTLY AVOID": "AVOID"}.get(head)
        if name is None and head.startswith("LAYOUT"):
            name = "LAYOUT"
        if name is None and part.startswith("The attached image is a rough wireframe"):
            name = "WIREFRAME"
        out.append((name or "OTHER", part))
    return out


def _colour_hexes(colours) -> set:
    found = set()

    def walk(x):
        if isinstance(x, dict):
            for v in x.values():
                walk(v)
        elif isinstance(x, list):
            for v in x:
                walk(v)
        elif isinstance(x, str) and _HEX_COLOR.fullmatch(x):
            found.add(x.upper())
    walk(colours or {})
    return found


def _banned_hits(text: str) -> list:
    hits = []
    for m in BANNED_PROMPT_WORDS.finditer(text):
        start = max(text.rfind(ch, 0, m.start()) for ch in ";.:\n")
        if not _BANNED_NEGATION.search(text[start + 1:m.start()]):
            hits.append(text[max(0, m.start() - 30):m.end() + 20].replace("\n", " "))
    return hits


def prompt_problems(prompt: str, colours, *, limit: int | None = None) -> list:
    """拼完的第 4 版提示词自查：淡色词、色值来源、线宽写法、长度、附图说法、占位符；黑白配色还查有没有残留会引出颜色的说法（11-01）。空列表 = 合格。
    limit：提示词最长多少字符（照参考图画的图另给更长的 V4_LOOK_PROMPT_MAX_CHARS，11-15 晚）。"""
    if not isinstance(prompt, str) or not prompt.strip():
        return ["提示词是空的"]
    problems = []
    limit = V4_PROMPT_MAX_CHARS if limit is None else limit      # 调用时再取：调用方、测试改这个常量照样生效
    if len(prompt) > limit:
        problems.append(f"提示词 {len(prompt)} 字符，超过 {limit}：description 写短一点或拆成两张图")
    sections = _prompt_sections(prompt)
    for name, body in sections:
        if name in ("AVOID", "FIGURE", "TEXT"):
            continue
        left = re.findall(r"\{[a-z_0-9]+\}", body)
        if left or re.search(r"\bNone\b", body):
            problems.append(f"{name} 段有没填的占位符：{left or 'None'}")
    for name, body in sections:
        if name == "AVOID":
            continue
        scan = body
        if name == "TEXT":
            scan = "\n".join(line for line in body.splitlines() if not line.startswith('- "'))
        for hit in _banned_hits(scan):
            problems.append(f"{name} 段有淡色说法：…{hit}…")
    allowed = _colour_hexes(colours) | _V4_FIXED_NEUTRALS
    exempt = {x.upper() for x in [(colours or {}).get("frost"), (colours or {}).get("user_ground")] if x}
    exempt |= set((colours or {}).get("user_colours") or [])        # 用户点名的颜色照用户的，不按淡彩拦
    for m in (colours or {}).get("medium") or []:
        exempt |= {m.get("top", "").upper(), m.get("deep", "").upper()}
    for hx in sorted({h.upper() for h in _HEX_COLOR.findall(prompt)}):
        if hx not in allowed:
            problems.append(f"色值 {hx} 不在这张图的配色里")
        elif hx not in exempt and hx not in _V4_FIXED_NEUTRALS and _pale_hex(hx) and hx not in (colours or {}).get("steps", []):
            problems.append(f"色值 {hx} 是淡彩")
    strokes = 0
    for name, body in sections:
        for m in _PT_RE.finditer(body):
            value = float(m.group(1))
            if name != "STYLE":
                problems.append(f"{name} 段写了线宽或字号“{m.group(0)}”：线宽、字号只在 STYLE 写一处")
            elif value < 5:
                strokes += 1
    if strokes > 1:
        problems.append(f"STYLE 段的线宽写了 {strokes} 处，只许一种细线")
    has_ref = any(name == "REFERENCE" for name, _ in sections)
    wire = any(name == "WIREFRAME" for name, _ in sections)
    if has_ref and not ATTACH_RE.search(prompt):
        problems.append("带参考图那份没提到附图")
    if not has_ref and not wire and ATTACH_RE.search(prompt):
        problems.append("只用文字那份提到了附图")
    problems += _figure_colour_problems(sections, colours)
    problems += _mono_colour_problems(sections, colours)
    return problems


def _figure_colour_problems(sections, colours) -> list:
    """FIGURE 和颜色行对不对得上（10-31 审查 F10：以前只查淡色词和色值，FIGURE 写白、颜色行说那一块是灰这类矛盾查不出）。"""
    c = colours if isinstance(colours, dict) else {}
    if c.get("v") != 1:
        return []
    figure = next((body for name, body in sections if name == "FIGURE"), "")
    rest = "\n\n".join(body for name, body in sections if name not in ("AVOID", "FIGURE", "TEXT"))
    problems = []
    zone = c.get("zone")
    zoned = zone in ("scene", "gray_one", "frost_one") or bool(c.get("zone_one"))
    if _LIGHT_ZONE.search(figure) and not zoned:
        why = {"map": "底图那种构图的灰区是底图本身", "user": "这张按用户点名的底色画"}.get(
            zone, f"这张的用色方式是「{MOOD_NAMES_ZH.get(c.get('mood'), '')}」")
        problems.append(f"FIGURE 写了 the one light zone，但这张没有浅灰区（{why}）：那一块写 white，别写这句")
    if (zone in ("gray_one", "frost_one") or c.get("zone_one")) and not _LIGHT_ZONE.search(figure):
        problems.append("颜色行写了一块浅灰区，FIGURE 里却没有点名哪一块（the one light zone）：配色和描述对不上，重新拼一次")
    if _SECOND_SUPPORT.search(figure) and len(c.get("support") or []) < 2:
        problems.append("FIGURE 用了 the second support colour，这张配色只有一个配角：写 colour.support2_for，或者改成 "
                        "the support colour / gray")
    mentions_steps = re.search(r"(?i)colou?r steps", figure) or re.search(r"(?i)colou?r steps", rest)
    steps = [s.upper() for s in c.get("steps") or []]
    if mentions_steps and steps:
        shown = {h.upper() for h in _HEX_COLOR.findall(rest)}
        if not all(s in shown for s in steps):
            problems.append("提到了台阶色（the main colour steps），却没给台阶色值")
    return problems


# ---------- 顶刊参考图（后端规格生图带；10-31 G2 起美赛全自动的命令行也带，运行环境没开时只用文字） ----------

def _ref_is_link(path: Path) -> bool:
    """链接或 Windows 目录联接（junction；is_symlink 认不出它，resolve 却会跟过去）。
    这一层只防误用：技能进程改得了 _utils 里的一切（refs.json 和里面的 sha256 也在内），安全边界在后端本机代理——
    它把参考图解码、按像素重新编码，只转发重编码的那份（cli_gateway_proxy._clean_reference_png，10-31 审查 S2）。"""
    try:
        if path.is_symlink():
            return True
        import stat
        return bool(getattr(path.lstat(), "st_file_attributes", 0) & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400))
    except OSError:
        return False


def _refs_table() -> dict:
    try:
        path = _REFS_DIR / "refs.json"
        if _ref_is_link(path) or _ref_is_link(_REFS_DIR):
            return {}
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    table = data.get("refs") if isinstance(data, dict) else None
    return table if isinstance(table, dict) else {}


def pick_reference(grammar) -> dict | None:
    """按构图挑参考图：只有 7 种新构图分配了（scene_strip 和沿用、停用构图都没有）；素材不在就是 None。"""
    entry = _refs_table().get(grammar) if isinstance(grammar, str) else None
    if not isinstance(entry, dict) or not isinstance(entry.get("file"), str):
        return None
    return {"id": entry.get("id"), "grammar": grammar, "path": str(_REFS_DIR / entry["file"]),
            "sha256": entry.get("sha256"), "size": list(entry.get("size") or []), "note_en": entry.get("ref_note_en"),
            "credit": entry.get("credit"), "license": entry.get("license")}


def layout_reference(spec) -> dict | None:
    """规格写了 layout_ref（11-16：AI 用 _utils/ref_pick.py 从参考图库挑、拷进 _mcm_ai/refs/ 的构图参考）→ 参考图登记；
    图或出处登记不在、对不上是 None（调用方照旧按构图挑软件登记的那张）。"""
    chosen = spec.get("layout_ref") if isinstance(spec, dict) else None
    if not isinstance(chosen, dict) or not _LAYOUT_REF_ID.fullmatch(str(chosen.get("id") or "")):
        return None
    ref_id = chosen["id"]
    folder = Path.cwd() / _LAYOUT_REFS_DIR
    try:
        if _ref_is_link(folder):
            return None
        meta = json.loads((folder / f"{ref_id}.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(meta, dict) or meta.get("id") != ref_id or meta.get("file") != f"{ref_id}.png":
        return None
    borrow = " ".join(str(chosen.get("borrow") or "").split()).rstrip(".")
    domain = "cns" if meta.get("source") == "builtin-cns-gallery" else "ai"
    note = ("REFERENCE: the attached image is a published figure, given only as a layout "
            f"reference; borrow {borrow}. Copy none of its text, data, icons, colours or subject matter.")
    return {"id": ref_id, "grammar": spec.get("grammar"), "path": str(folder / meta["file"]), "folder": str(folder),
            "mode": "layout", "domain": domain, "sha256": meta.get("sha256"), "size": list(meta.get("size") or []), "note_en": note,
            "credit": meta.get("credit"), "license": meta.get("license")}


def layout_ref_problem(spec) -> str | None:
    """命令行出图前核一下规格写的 layout_ref 在不在 _mcm_ai/refs/（11-16 复查）：图号抄错一个字、还没跑 ref_pick.py use 时，
    以前悄悄改带软件按构图配的那张，和照借来的排法写的 description 打架。返回给规格作者看的说明（退出码 4，没发请求、
    不花钱），没写 layout_ref 或核得上是 None。"""
    chosen = spec.get("layout_ref") if isinstance(spec, dict) else None
    if not isinstance(chosen, dict) or layout_reference(spec) is not None:
        return None
    return (f"layout_ref 写的图号 {str(chosen.get('id') or '')[:60]} 在 _mcm_ai/refs/ 里没有（图号抄错了，或者还没跑 "
            "_utils/ref_pick.py use）：照 use 打印的 REF_READY 那一行抄图号，没跑就先跑 use；不用参考图就删掉 layout_ref")


def _shrunk_reference_png(picture) -> bytes:
    """用户自己的图不补白边时（一句话生图）：长边一档档缩，取第一个 PNG 不超过 _REF_OWN_SENT_BYTES 的；不放大。"""
    from PIL import Image
    for side in _REF_OWN_LONG_SIDES:
        scale = min(1.0, side / max(picture.size))
        fitted = picture if scale >= 1.0 else picture.resize(
            (max(1, round(picture.width * scale)), max(1, round(picture.height * scale))), Image.LANCZOS)
        out = BytesIO()
        fitted.save(out, "PNG", optimize=True)
        png = out.getvalue()
        if png and len(png) <= _REF_OWN_SENT_BYTES:
            return png
    raise ValueError("参考图缩到最小一档还超过能发的大小")


def prepare_reference(ref, request_size, *, pad: bool = True) -> bytes:
    """核对许可、sha256、像素尺寸后，按 EXIF 摆正、透明处铺白，等比放进和请求尺寸一样大的白底新画布（不带原文件的
    任何元数据），存 PNG（≤4 MiB）。不过就抛 ValueError：调用方当没有参考图、改发只用文字的那份。
    这些核对只防误用、不是安全边界（见 _ref_is_link）。
    用户自己的图（11-18，ref 带 own=True、license 是 _REF_OWN_LICENSE，后端核过它是项目里一张能看的图）：不查出版许可；
    pad=False（一句话生图带的照片、截图）不补白边，只缩小（见 _shrunk_reference_png），request_size 不用。"""
    from PIL import Image, ImageOps
    if not isinstance(ref, dict):
        raise ValueError("没有参考图")
    own = ref.get("own") is True and ref.get("license") == _REF_OWN_LICENSE and ref.get("mode") == "look"
    if not own and ref.get("license") not in _REF_LICENSES:
        raise ValueError("参考图许可不是 CC BY 4.0 / 3.0，不用")
    if not pad and not own:
        raise ValueError("只有用户自己的图可以不补白边")
    width, height = (int(v) for v in validate_size(request_size).split("x")) if pad else (0, 0)
    path = Path(str(ref.get("path") or ""))
    # 用户在图表库挑的参考图（11-15 晚）：在项目的「参考图」文件夹里（后端核过和参考图库那张一模一样），是 webp；
    # AI 自己从参考图库挑的构图参考（11-16，mode=layout）：在 _mcm_ai/refs/ 里，是 PNG
    look = ref.get("mode") in ("look", "layout") and bool(ref.get("folder"))
    base = Path(str(ref.get("folder"))) if look else _REFS_DIR
    try:
        if _ref_is_link(path) or _ref_is_link(base):
            raise ValueError("参考图是链接或目录联接，不用")
        real, folder = path.resolve(strict=True), base.resolve(strict=True)
    except OSError:
        raise ValueError("参考图文件不在") from None
    if real.parent != folder or not real.is_file():
        raise ValueError(("参考图不在 _mcm_ai/refs 里，不用" if ref.get("mode") == "layout" else
                          "参考图不在登记的那个文件夹里，不用" if own else
                          "参考图不在项目的「参考图」文件夹里，不用") if look else "参考图不在 figure_refs 目录里，不用")
    data = real.read_bytes()
    if not 0 < len(data) <= _REF_MAX_SOURCE_BYTES:
        raise ValueError("参考图为空或太大")
    if hashlib.sha256(data).hexdigest() != ref.get("sha256"):
        raise ValueError("参考图的 sha256 和登记的不一样，可能被换过")
    try:
        with Image.open(BytesIO(data)) as image:
            if image.format not in (("PNG", "JPEG", "WEBP") if look else ("PNG", "JPEG")):
                raise ValueError("参考图只认 PNG / JPEG" + (" / WEBP" if look else ""))
            if own and image.width * image.height > _REF_OWN_MAX_PIXELS:
                raise ValueError("参考图像素太多（超过 6000 万），先缩小再用")
            upright = ImageOps.exif_transpose(image)
            if upright.mode in ("RGBA", "LA", "PA") or (upright.mode == "P" and "transparency" in upright.info):
                rgba = upright.convert("RGBA")
                picture = Image.new("RGB", rgba.size, (255, 255, 255))
                picture.paste(rgba, mask=rgba.getchannel("A"))
            else:
                picture = upright.convert("RGB")
    except ValueError:
        raise
    except Exception as exc:                      # noqa: BLE001 - 打不开就不用，不花钱
        raise ValueError(f"参考图打不开（{type(exc).__name__}）") from None
    if ref.get("size") and list(picture.size) != list(ref["size"]):
        raise ValueError(f"参考图像素尺寸 {picture.size} 和登记的 {ref['size']} 不一样")
    if not pad:
        return _shrunk_reference_png(picture)
    scale = min(width / picture.width, height / picture.height)
    fitted = picture.resize((max(1, min(width, round(picture.width * scale))),
                             max(1, min(height, round(picture.height * scale)))), Image.LANCZOS)
    canvas = Image.new("RGB", (width, height), (255, 255, 255))
    canvas.paste(fitted, ((width - fitted.width) // 2, (height - fitted.height) // 2))
    out = BytesIO()
    canvas.save(out, "PNG", optimize=True)
    png = out.getvalue()
    if not png or len(png) > _REF_MAX_SENT_BYTES:
        raise ValueError("处理后的参考图超过 4 MiB")
    return png


def runtime_ref_policy() -> str:
    """技能进程（美赛全自动）这次带不带参考图：后端写的 MODEX_FIGURE_REFS 是 "on" 才带，否则返回不带的原因代码。"""
    value = os.environ.get(FIGURE_REFS_ENV, "").strip()
    if value == "on":
        return "on"
    return value if value in _RUNTIME_REF_REASONS else "runtime"


def _edits_refused_recently(rows, model, *, now=None) -> bool:
    """这本账本 24 小时内这个模型回过“不接带图请求”（ref.fallback 是 http_<状态码>）：这次直接只用文字，不再白试一次。"""
    from datetime import datetime
    now = _time.time() if now is None else now
    for row in rows or ():
        ref = row.get("ref") if isinstance(row, dict) else None
        if not isinstance(ref, dict) or not str(ref.get("fallback") or "").startswith("http_"):
            continue
        if str(row.get("model") or "") != str(model or ""):
            continue
        try:
            when = datetime.strptime(str(row.get("time") or ""), "%Y-%m-%dT%H:%M:%S%z").timestamp()
        except ValueError:
            continue
        if 0 <= now - when < _EDITS_REFUSED_SECONDS:
            return True
    return False


def runtime_reference(spec: dict, request_size: str, *, model=None, ledger_rows=()) -> tuple:
    """命令行（美赛全自动）第 4 版规格图要带的顶刊参考图 → (参考图登记 或 None, 处理好的 PNG 或 None, 没带的原因 或 None)。
    发之前就退回（不发请求、不花钱）：这种构图没配；素材没拷进来；运行环境没开（Key 模式、回滚通路、开关关着）；
    账本 24 小时内被拒过；文件核对没过。登记有、只是这次不带时第一项照样返回，账本里记得清是哪张没带。"""
    # 11-16：规格写了 layout_ref（AI 从参考图库挑的）先用它；没写或图不在才按构图挑软件登记的那张
    if isinstance(spec, dict) and spec.get("layout_ref"):
        ref = layout_reference(spec)
    else:
        ref = pick_reference(spec.get("grammar") if isinstance(spec, dict) else None)
    if ref is None:
        return None, None, ("none" if (_REFS_DIR / "refs.json").is_file() else "missing")
    policy = runtime_ref_policy()
    if policy != "on":
        return ref, None, policy
    if _edits_refused_recently(ledger_rows, model):
        return ref, None, "refused_before"
    try:
        png = prepare_reference(ref, request_size)
    except (ValueError, OSError, ImportError) as exc:
        print(f"[GPT Image] reference not used: {exc}")
        return ref, None, "bad_file"
    if type(png) is not bytes or not png:
        return ref, None, "bad_file"
    return ref, png, None


def _ref_record(ref, sent: bool, why) -> dict:
    """账本里的参考图那一笔（不含图本身、不含凭据）：哪张、带没带、没带为什么；带上了再记署名。"""
    ref = ref if isinstance(ref, dict) else {}
    row = {"id": str(ref.get("id") or "")[:80], "sent": bool(sent), "sha256": str(ref.get("sha256") or "")[:64],
           "fallback": None if sent else (why or "none")}
    if sent:
        row["credit"] = str(ref.get("credit") or "")[:300]
    elif why == BLOCK_PAGE_FALLBACK:
        # 被上游拦截页挡下（11-03）：光看原因代码看不出怎么回事，账本里另记一句大白话（和打印的 REFERENCE 行同一句）
        row["note"] = REF_WHY_ZH[BLOCK_PAGE_FALLBACK]
    return row


def _reference_line(ref, sent: bool, why) -> str:
    """出图前打印的一行：带上了哪张参考图，或者为什么只用文字（规程：打印 REFERENCE: text-only 时照常往下走）。"""
    if sent:
        return (f"REFERENCE: {(ref or {}).get('id')} attached（只借构图骨架，颜色照本篇配色；"
                "接口不接就当场改发只用文字的那份）")
    why = why or "none"
    text = REF_WHY_ZH.get(why) or (f"生图服务不接带参考图的请求（HTTP {why[5:]}，没扣费），当场改发了只用文字的那份"
                                   if why.startswith("http_") else "只用文字")
    return f"REFERENCE: text-only ({why}) 没带参考图：{text}"


# ---------- 出图后本机量色核对（design 6.3；只用 PIL，不用 numpy） ----------

def _plan_colours_lab(colours: dict) -> list:
    """这张图计划里有颜色的色值（C* ≥ 4）→ Lab：主色、台阶、配角、点睛、物件本色、介质、用户点名的。"""
    picks = [colours.get("main_deep"), colours.get("main_mid"), colours.get("highlight"), colours.get("user_ground"),
             *(colours.get("steps") or []), *(colours.get("support") or []), *(colours.get("user_colours") or [])]
    for obj in colours.get("objects") or []:
        picks.append(obj.get("hex") if isinstance(obj, dict) else None)
    for med in colours.get("medium") or []:
        picks += [med.get("top"), med.get("deep")] if isinstance(med, dict) else []
    labs = []
    for hx in picks:
        if isinstance(hx, str) and _HEX_COLOR.fullmatch(hx):
            lab = _rgb_lab(int(hx[1:3], 16), int(hx[3:5], 16), int(hx[5:7], 16))
            if math.hypot(lab[1], lab[2]) >= 4:
                labs.append(lab)
    return labs


def _audit_regions(mask, W: int, H: int) -> list:
    """mask 里 4 连通的块 → [(像素数, 块里第一个像素的下标)]，大的在前。"""
    seen = bytearray(W * H)
    out = []
    for start in range(W * H):
        if not mask[start] or seen[start]:
            continue
        stack, size = [start], 0
        seen[start] = 1
        while stack:
            p = stack.pop()
            size += 1
            x, y = p % W, p // W
            for q in ((p - 1) if x > 0 else -1, (p + 1) if x < W - 1 else -1, (p - W) if y > 0 else -1,
                      (p + W) if y < H - 1 else -1):
                if q >= 0 and mask[q] and not seen[q]:
                    seen[q] = 1
                    stack.append(q)
        out.append((size, start))
    return sorted(out, key=lambda r: (-r[0], r[1]))


def colour_audit(png_path, colours=None, *, grammar=None) -> dict:
    """量“大块均匀底色”：彩色淡底回潮就判不过（只给第 4 版本篇的规格图做；第 3 版本来就有淡彩分区，返回 SKIPPED）。"""
    if not colours:
        return {"verdict": "SKIPPED", "reasons": [], "warnings": [], "metrics": {}}
    from PIL import Image, ImageChops, ImageFilter
    lim = AUDIT_LIMITS
    img = Image.open(png_path)
    if img.mode in ("RGBA", "LA", "P", "PA"):
        img = img.convert("RGBA")
        bg = Image.new("RGBA", img.size, (255, 255, 255, 255))
        img = Image.alpha_composite(bg, img)
    img = img.convert("RGB")
    long_side = max(img.size)
    if long_side > lim["long_side"]:
        s = lim["long_side"] / long_side
        img = img.resize((max(1, round(img.width * s)), max(1, round(img.height * s))), Image.BOX)
    W, H = img.size
    N = W * H
    bands = img.split()
    flat = None
    for band in bands:
        spread = ImageChops.subtract(band.filter(ImageFilter.MaxFilter(lim["flat_win"])),
                                     band.filter(ImageFilter.MinFilter(lim["flat_win"])))
        ok = spread.point(lambda v, t=lim["flat_tol"]: 255 if v <= t else 0)
        flat = ok if flat is None else ImageChops.darker(flat, ok)
    flat_px = flat.tobytes()                       # tobytes：新旧 Pillow 都有（getdata 在新版里要淘汰）
    raw = img.tobytes()
    pixels = list(zip(raw[0::3], raw[1::3], raw[2::3]))
    cache = {}
    exempt_cols = []
    if colours.get("frost"):
        exempt_cols.append(("frost", colours["frost"], lim["frost_de"]))
    for m in colours.get("medium") or []:
        exempt_cols += [("medium", m["top"], lim["medium_de"]), ("medium", m["deep"], lim["medium_de"])]
    if colours.get("user_ground"):
        exempt_cols.append(("user", colours["user_ground"], lim["user_ground_de"]))
    exempt_lab = [(kind, _rgb_lab(int(c[1:3], 16), int(c[3:5], 16), int(c[5:7], 16)), de) for kind, c, de in exempt_cols]

    def info(rgb):
        got = cache.get(rgb)
        if got is None:
            L, a, b = _rgb_lab(*rgb)
            C = math.hypot(a, b)
            h = (math.degrees(math.atan2(b, a)) + 360) % 360
            white = L >= 96.5 and C < 3.5          # 白不算冷灰（#EEF2F7 离纯白只有 ΔE 5.5）
            ex = None if white else next((kind for kind, lab, de in exempt_lab if math.dist((L, a, b), lab) <= de), None)
            got = cache[rgb] = (L, C, h, ex)
        return got

    gray_paper = _gray_paper_colours(colours)
    plan_lab = _plan_colours_lab(colours)
    plan_hues = [(math.degrees(math.atan2(b, a)) + 360) % 360 for _, a, b in plan_lab]

    def off_plan_hue(h):
        return not any(min(abs(h - p), 360 - abs(h - p)) <= lim["mono_hue_plan_deg"] for p in plan_hues)

    hue_px = 0
    # 没计划的淡彩框：有配色计划才量（第 3 版、缺字段的跳过）；黑白图的计划里本来就没有颜色，有就算
    check_unplanned = bool(plan_lab) or colours.get("mode") == "mono"
    unplanned_mask = bytearray(N)
    unplanned_cache = {}

    def off_plan_colour(rgb):
        got = unplanned_cache.get(rgb)
        if got is None:
            lab = _rgb_lab(*rgb)
            got = unplanned_cache[rgb] = all(math.dist(lab, p) > lim["unplanned_tint_de"] for p in plan_lab)
        return got

    tint_mask = bytearray(N)
    tint_px = pale_px = ink_px = frost_px = neutral_px = 0
    hue_bins = [0] * 12
    sat_bins = [0] * 12
    sat_c = []
    gray_c_sum = gray_c_n = 0
    for i, rgb in enumerate(pixels):
        L, C, h, ex = info(rgb)
        white = L >= 96.5 and C < 3.5
        if gray_paper and C >= lim["mono_hue_c_min"] and off_plan_hue(h):
            hue_px += 1
        if ex == "frost":
            frost_px += 1
        if not (L >= 97 and C < 4) and (L < 85 or C >= 30):
            ink_px += 1
        if not white and L >= 86 and 4 <= C < 30 and ex is None:
            pale_px += 1
        if C >= 25 and not white:
            sat_c.append(C)
            if 25 <= L <= 85:
                sat_bins[int(h // 30) % 12] += 1
        if flat_px[i]:
            if not white and C < 4 and L >= 85 and ex != "frost":
                neutral_px += 1
                gray_c_sum += C
                gray_c_n += 1
            elif L >= 80 and 4 <= C < 30 and ex is None:
                tint_mask[i] = 1
                tint_px += 1
                hue_bins[int(h // 30) % 12] += 1
            if (check_unplanned and L >= lim["unplanned_tint_l_min"] and lim["unplanned_tint_c_min"] <= C < 30 and ex is None
                    and off_plan_colour(rgb)):
                unplanned_mask[i] = 1
    # 单块淡彩底：4 连通
    largest = 0
    if tint_px:
        seen = bytearray(N)
        for start in range(N):
            if not tint_mask[start] or seen[start]:
                continue
            stack, size = [start], 0
            seen[start] = 1
            while stack:
                p = stack.pop()
                size += 1
                x, y = p % W, p // W
                for q in ((p - 1) if x > 0 else -1, (p + 1) if x < W - 1 else -1, (p - W) if y > 0 else -1,
                          (p + W) if y < H - 1 else -1):
                    if q >= 0 and tint_mask[q] and not seen[q]:
                        seen[q] = 1
                        stack.append(q)
            largest = max(largest, size)
    tint_hues = sum(1 for n in hue_bins if n >= lim["tint_hue_min_share"] * N)
    # 四周 2% 的边框
    bw, bh = max(1, round(W * lim["border_frac"])), max(1, round(H * lim["border_frac"]))
    relaxed = (grammar in ("map_canvas", "scene_strip") or colours.get("zone") in ("map", "medium", "scene")
               or bool(colours.get("medium")))   # 底图、场景条、介质贴边的构图：边框可以是中性灰
    border_ok = border_n = 0
    edge_xs = sorted(set(range(min(bw, W))) | set(range(max(0, W - bw), W)))
    for y in range(H):
        for x in (range(W) if y < bh or y >= H - bh else edge_xs):
            L, C, h, ex = info(pixels[y * W + x])
            border_n += 1
            if (L >= 96.5 and C < 3.5) or (relaxed and (C < 4 or ex == "medium")):
                border_ok += 1
    sat_c.sort()
    sat_c95 = sat_c[min(len(sat_c) - 1, int(0.95 * len(sat_c)))] if len(sat_c) > 50 else 0.0
    tot = sum(sat_bins)
    n_hue = math.exp(-sum((n / tot) * math.log(n / tot) for n in sat_bins if n)) if tot else 0.0
    gray_cast = gray_c_sum / gray_c_n if gray_c_n else 0.0
    zone = colours.get("zone")
    npx_key = "scene" if grammar == "scene_strip" or zone == "scene" else (
        "map" if grammar == "map_canvas" or zone == "map" else (
            "medium" if colours.get("medium") else ("one" if zone in ("gray_one", "frost_one") else "default")))
    frost_key = "scene" if grammar == "scene_strip" or zone == "scene" else (
        "frost_one" if zone == "frost_one" or colours.get("zone_one") else "default")
    frost_max = lim["frost_area_max"][frost_key]
    sat_key = "map" if grammar == "map_canvas" or zone == "map" else "default"
    metrics = {"size": [W, H], "tint_px_all": round(tint_px / N, 4), "largest_tint_region": round(largest / N, 4),
               "n_tint_hues": tint_hues, "pale_img": round(pale_px / N, 4),
               "border_ok": round(border_ok / border_n, 3) if border_n else 1.0, "frost_px": round(frost_px / N, 4),
               "neutral_px": round(neutral_px / N, 4), "content_ink": round(ink_px / N, 4),
               "sat_px": round(tot / N, 4),
               "sat_c95": round(sat_c95, 1), "n_hue": round(n_hue, 2), "gray_cast": round(gray_cast, 2)}
    reasons, warnings = [], []
    if gray_paper:
        metrics["hue_px"] = round(hue_px / N, 4)
        if hue_px / N > lim["mono_hue_px_max"]:
            if colours.get("mode") == "mono":
                reasons.append(f"黑白图上有颜色：明显带色相的像素占全图 {metrics['hue_px']:.3f} > {lim['mono_hue_px_max']}")
            else:
                warnings.append(f"黑白版式里用户点名的颜色以外还有别的颜色，占全图 {metrics['hue_px']:.3f}")
    if metrics["tint_px_all"] > lim["tint_px_all_max"]:
        reasons.append(f"彩色淡底占全图 {metrics['tint_px_all']:.3f} > {lim['tint_px_all_max']}")
    if metrics["largest_tint_region"] > lim["single_tint_region_max"]:
        reasons.append(f"有一块彩色淡底占全图 {metrics['largest_tint_region']:.3f} > {lim['single_tint_region_max']}")
    if tint_hues > lim["tint_hues_max"]:
        reasons.append(f"淡彩底用了 {tint_hues} 种色相（每个框一个颜色）")
    if metrics["pale_img"] > lim["pale_img_max"]:
        reasons.append(f"淡彩像素占全图 {metrics['pale_img']:.3f} > {lim['pale_img_max']}")
    if metrics["border_ok"] < lim["border_ok_min"]:
        reasons.append("画布四周不是白底" + ("或中性灰" if relaxed else ""))
    if metrics["frost_px"] > frost_max:
        reasons.append(f"冷灰框总面积 {metrics['frost_px']:.3f} > {frost_max}（整页冷灰）")
    if metrics["content_ink"] < lim["content_ink_min"]:
        warnings.append(f"内容着墨 {metrics['content_ink']:.3f}，可能偏素")
    if check_unplanned:
        blocks = [r for r in _audit_regions(unplanned_mask, W, H) if r[0] >= lim["unplanned_tint_block_min"] * N]
        metrics["unplanned_tint_blocks"] = len(blocks)
        metrics["unplanned_tint_px"] = round(sum(r[0] for r in blocks) / N, 4)
        metrics["largest_unplanned_tint"] = round(blocks[0][0] / N, 4) if blocks else 0.0
        if len(blocks) >= lim["unplanned_tint_blocks_warn"] or metrics["unplanned_tint_px"] >= lim["unplanned_tint_all_warn"]:
            sample = "#%02X%02X%02X" % pixels[blocks[0][1]]
            warnings.append(f"没计划的淡彩框 {len(blocks)} 块，合计占全图 {metrics['unplanned_tint_px']:.3f}，最大一块 "
                            f"{metrics['largest_unplanned_tint']:.3f}（如 {sample}，这张的配色里没有）")
    if not gray_paper and metrics["sat_px"] < lim["sat_px_min"][sat_key]:
        warnings.append(f"饱和像素只占全图 {metrics['sat_px']:.3f}，颜色可能偏少（主角插画、色带、环带该用实色）")
    if sat_c95 > lim["sat_c95_max"]:
        warnings.append(f"饱和像素彩度 95 分位 {sat_c95:.0f}，颜色偏艳")
    if n_hue > lim["n_hue_max"]:
        warnings.append(f"有效色相数 {n_hue:.1f}，偏彩虹")
    if gray_c_n >= 0.005 * N and gray_cast > lim["gray_cast_max"]:
        warnings.append(f"大块浅灰平均 C* {gray_cast:.1f}，灰底带色")
    if metrics["neutral_px"] > lim["neutral_px_max"][npx_key]:
        warnings.append(f"浅灰占全图 {metrics['neutral_px']:.3f}，超过这种构图的 {lim['neutral_px_max'][npx_key]}")
    return {"verdict": "FAIL" if reasons else "PASS", "reasons": reasons, "warnings": warnings, "metrics": metrics}


def _multipart_body(fields: dict, file_field: tuple) -> tuple[bytes, str]:
    """images/edits 的 multipart/form-data 请求体（标准库手写，不依赖 requests）。"""
    import secrets
    boundary = "----ModexImage" + secrets.token_hex(12)
    out = BytesIO()
    for key, value in fields.items():
        out.write(f'--{boundary}\r\nContent-Disposition: form-data; name="{key}"\r\n\r\n'.encode("utf-8"))
        out.write(str(value).encode("utf-8"))
        out.write(b"\r\n")
    name, filename, data, mime = file_field
    out.write((f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"; filename="{filename}"\r\n'
               f"Content-Type: {mime}\r\n\r\n").encode("utf-8"))
    out.write(data)
    out.write(f"\r\n--{boundary}--\r\n".encode("utf-8"))
    return out.getvalue(), f"multipart/form-data; boundary={boundary}"


def _local_edits_url(api_key: str) -> str:
    """本机工具票据的带图路由：签名配置验证器有 edits 这条就用它的；老的验证器只认 generations 时，照同一个前缀换成
    /images/edits（后端本机代理的 /api/internal/model-tools/images/edits）。票据、端口不对照样在这里报错，不发请求。"""
    from trusted_gateway_config import GatewayConfigError, local_model_proxy_url
    try:
        return local_model_proxy_url("/v1/images/edits", api_key)
    except GatewayConfigError:
        generations = local_model_proxy_url("/v1/images/generations", api_key)
    suffix = "/images/generations"
    if not generations.endswith(suffix):
        raise EditsUnavailable("本机代理的生图路由不认识，没发带图请求")
    return generations[: -len(suffix)] + "/images/edits"


_EDITS_UNCONFIRMED_NOTE = "带参考图的请求结果拿不准，可能已扣费（积分模式没有回执可查），没有重发"


def _proxy_error_type(data: bytes):
    """出错回复里的错误类型短代码（只取代码、不留正文）：分得清带图请求是根本没到上游（本机代理不认这条路由），还是上游拒的。"""
    try:
        body = json.loads(data.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        return None
    if not isinstance(body, dict):
        return None
    error = body.get("error")
    kind = error.get("type") if isinstance(error, dict) else None
    if isinstance(kind, str) and re.fullmatch(r"[a-z0-9_]{1,60}", kind):
        return kind
    if body.get("detail") == "invalid desktop control token":
        # 后端门禁在路由之前拦的：这条本机路由老后端没有（没转发、没计价）
        return "desktop_control_token"
    return None


_JSON_MEDIA = ("application/json", "text/event-stream", "application/x-ndjson")
_PAGE_TAGS = (b"<html", b"<head", b"<title", b"<body")


def looks_like_block_page(status, content_type, data) -> bool:
    """直连时：回的是不是上游的拦截页——403，而且回的是 HTML 网页（CDN、防火墙挡下的），不是模型服务的回复（JSON）。
    后端积分直连（newapi_images）也用这一条；后端本机代理认网页用同一个判法（cli_gateway_proxy._is_html_page，测试核对）。"""
    if status != 403 or not isinstance(data, (bytes, bytearray)) or not data:
        return False
    media = str(content_type or "").split(";", 1)[0].strip().lower()
    if media in _JSON_MEDIA or media.endswith("+json"):
        return False
    head = bytes(data[:4096]).lstrip(b"\xef\xbb\xbf \t\r\n").lower()
    if head.startswith((b"<!doctype html", b"<html")):
        return True
    return media in ("text/html", "application/xhtml+xml") and any(tag in head for tag in _PAGE_TAGS)


def _proxy_block_page(data) -> bool:
    """经本机代理时：代理认出上游回的是网页，在 error.code 写了固定标记 UPSTREAM_PAGE_CODE（只认标记，不认中文原话）。"""
    try:
        body = json.loads(bytes(data).decode("utf-8"))
    except (UnicodeDecodeError, ValueError, TypeError):
        return False
    error = body.get("error") if isinstance(body, dict) else None
    return (isinstance(error, dict) and error.get("code") == UPSTREAM_PAGE_CODE
            and error.get("type") == "upstream_http_error")


def _response_header(res, name: str) -> str:
    getter = getattr(res, "getheader", None)
    try:
        value = getter(name) if callable(getter) else None
    except Exception:          # noqa: BLE001 - 读不到响应头就当没有
        return ""
    return value if isinstance(value, str) else ""


# 本机代理自己在发上游之前拒的带图请求（错误类型是代理的，生图服务不会这么写）：没连网、没花钱，改发只用文字的那份；
# 不记成 http_<状态码>，也不触发“24 小时内这个模型不再带图”（10-31 审查 S5：以前本机的 413 被记到了服务商头上）
_LOCAL_EDIT_REFUSALS = {"account_messages_budget_exceeded": "prompt_check", "cli_proxy_body_too_large": "local_check",
                        "cli_proxy_body_invalid": "local_check"}


def edits_refused(meta) -> str | None:
    """带图请求出错后：明确是“不接带图请求”、没计价的，返回原因代码（http_<状态码>；被上游拦截页挡下的是
    BLOCK_PAGE_FALLBACK；本机代理拒的是 ticket、prompt_check 或 local_check），别的错返回 None（照旧报错）。"""
    if not isinstance(meta, dict):
        return None
    status = meta.get("status")
    kind = meta.get("error_type")
    if kind in ("desktop_control_token", "cli_proxy_path_denied"):
        return "ticket"
    if kind in _LOCAL_EDIT_REFUSALS:
        return _LOCAL_EDIT_REFUSALS[kind]
    if status in EDITS_UNSUPPORTED_STATUSES:
        return f"http_{status}"
    if status == 403 and meta.get("block_page") is True:
        # 403 且回的是网页（_call_gpt_image_api 认的，见 looks_like_block_page）：请求没到模型、没计价
        return BLOCK_PAGE_FALLBACK
    return None


# ============================================================
# GPT Image API 调用（基于用户提供的 GPTImage2ChatProvider 代码）
# ============================================================

def _download_image_bytes(url: str) -> bytes:
    """Public HTTPS only, pinned DNS, no credentials/proxy/redirect to local services."""
    import ipaddress
    parsed = urlparse(url)
    if (parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password
            or parsed.fragment or parsed.port not in (None, 443) or len(url) > 8192
            or any(ord(c) <= 32 or ord(c) == 127 for c in url)):
        raise ValueError("图片下载地址无效")
    addresses = socket.getaddrinfo(parsed.hostname, 443, type=socket.SOCK_STREAM)
    if not addresses or any(not ipaddress.ip_address(row[4][0]).is_global for row in addresses):
        raise ValueError("图片下载地址不允许访问")
    # HTTPSConnection keeps the original Host and TLS SNI; connect to the vetted IP.
    conn = http.client.HTTPSConnection(parsed.hostname, 443, timeout=60, context=verified_tls_context())
    conn._create_connection = lambda address, timeout, source_address=None: socket.create_connection(
        (addresses[0][4][0], 443), timeout, source_address)
    try:
        conn.request("GET", parsed.path + ("?" + parsed.query if parsed.query else ""), headers={"User-Agent": "Modex-Image/1"})
        response = conn.getresponse()
        if response.status != 200:
            raise ValueError("图片下载失败；未重新发送生图请求")
        data = response.read(MAX_IMAGE_BYTES + 1)
        if not data or len(data) > MAX_IMAGE_BYTES:
            raise ValueError("图片为空或超过大小限制")
        return data
    finally:
        conn.close()


def _aspect_to_size(aspect_ratio: str) -> str:
    """把 skill 传入的宽高比映射成 OpenAI images API 的标准 size。
    gpt-image 系列支持 1024x1024 / 1024x1536(竖) / 1536x1024(横)。"""
    m = {
        "1:1": "1024x1024",
        "16:9": "1536x1024", "3:2": "1536x1024", "4:3": "1536x1024",
        "9:16": "1024x1536", "2:3": "1024x1536", "3:4": "1024x1536",
    }
    return m.get((aspect_ratio or "").strip(), "1024x1024")


def resolve_image_protocol(protocol: str | None, model: str, api_base: str) -> str:
    """Resolve active image generation API protocol: openai-images | gemini | openai-chat."""
    raw = (protocol or os.environ.get("GPT_IMAGE_PROTOCOL", "auto") or "auto").strip().lower()
    if raw in ("openai-images", "gemini", "openai-chat"):
        return raw
    base_low = (api_base or "").strip().lower()
    mod_low = (model or "").strip().lower()
    if any(k in base_low for k in ("generativelanguage.googleapis.com", "aiplatform.googleapis.com", ":generatecontent")):
        return "gemini"
    is_gemini_model = any(k in mod_low for k in ("gemini", "nano-banana", "paperbanana"))
    if is_gemini_model:
        if not base_low or "googleapis" in base_low or "/v1beta" in base_low:
            return "gemini"
        return "openai-chat"
    return "openai-images"


_DATA_PLOT_BLOCK_RE = re.compile(
    r"(?:柱状图|条形图|折线图|散点图|箱线图|小提琴图|热力图|相关性矩阵|饼图|雷达图|ROC\s*曲线|混淆矩阵|帕累托前沿|残差图|"
    r"\b(?:bar\s*chart|line\s*chart|scatter\s*plot|box\s*plot|violin\s*plot|heatmap|pie\s*chart|histogram|roc\s*curve|confusion\s*matrix)\b)",
    re.I,
)


def preflight_guardrails(
    prompt: str,
    style: str,
    *,
    allow_data_plot: bool = False,
    ledger_rows: list[dict] | None = None,
    output_stem: str = "",
) -> list[str]:
    """Zero-cost pre-flight checks: block AI data plots and enforce project/per-figure attempt budgets."""
    issues: list[str] = []
    if not allow_data_plot and style != "paper-3d-clean-base":
        m = _DATA_PLOT_BLOCK_RE.search(prompt or "")
        if m:
            issues.append(
                f"禁止用 AI 生图画定量数据图（命中“{m.group(0)}”）：数据图必须用 Python Matplotlib 真实数据绘制（mma recipe search）"
            )
    if ledger_rows:
        try:
            max_fig = int(os.environ.get("GPT_IMAGE_MAX_FIGURES", "6") or "6")
        except ValueError:
            max_fig = 6
        try:
            max_att = int(os.environ.get("GPT_IMAGE_MAX_ATTEMPTS", "2") or "2")
        except ValueError:
            max_att = 2
        stems = set()
        this_attempts = 0
        for row in ledger_rows:
            if not isinstance(row, dict) or not row.get("attempt"):
                continue
            out_s = Path(str(row.get("output") or "")).stem
            if out_s:
                stems.add(out_s)
                if output_stem and out_s == output_stem:
                    this_attempts += 1
        if output_stem and max_att > 0 and this_attempts >= max_att:
            issues.append(f"单图尝试上限拦截：{output_stem} 已尝试 {this_attempts}/{max_att} 次，停止重复扣费")
        if output_stem and output_stem not in stems and max_fig > 0 and len(stems) >= max_fig:
            issues.append(f"单项目 AI 生图配额拦截：已生成 {len(stems)}/{max_fig} 张，超出 max_figures_per_project 上限")
    return issues


def validate_generated_image_quality(png_path: Path) -> dict:
    """Offline deterministic post-generation QC: resolution, aspect ratio, and blank/corrupt detection."""
    from PIL import Image, ImageStat

    with Image.open(png_path) as raw:
        rgb = raw.convert("RGB")
        w, h = rgb.size
        stat = ImageStat.Stat(rgb)
        mean_std = sum(stat.stddev) / 3.0
        # Estimate non-white pixel ratio on a downscaled probe for speed
        probe = rgb.resize((min(w, 256), min(h, 256)))
        px = list(probe.get_flattened_data()) if hasattr(probe, "get_flattened_data") else list(probe.getdata())
        non_white = sum(1 for r, g, b in px if (255 - r > 10 or 255 - g > 10 or 255 - b > 10))
        content_ratio = non_white / max(1, len(px))

    aspect = w / max(1, h)
    issues: list[str] = []
    if min(w, h) < 512 or max(w, h) < 768:
        issues.append(f"分辨率过低（{w}x{h} < 768px 出版最低要求）")
    if not (0.30 <= aspect <= 3.6):
        issues.append(f"宽高比极端异常（{aspect:.2f}）")
    if mean_std < 6.0 or content_ratio < 0.025:
        issues.append(f"疑似空白/纯色废图（内容占比={content_ratio:.1%}, stddev={mean_std:.1f}）")
    return {
        "ok": len(issues) == 0,
        "width": w,
        "height": h,
        "aspect": round(aspect, 3),
        "content_ratio": round(content_ratio, 4),
        "stddev": round(mean_std, 2),
        "issues": issues,
    }


def _call_gemini_image_api(
    api_base: str,
    api_key: str,
    prompt: str,
    aspect_ratio: str = "16:9",
    timeout: int = 180,
    *,
    model: str,
    reference_png: bytes | None = None,
    meta: dict | None = None,
) -> bytes:
    """Call Google Gemini generateContent native image output (gemini-3-pro-image-preview / Nano Banana)."""
    base = (api_base or "https://generativelanguage.googleapis.com/v1beta").strip().rstrip("/")
    if not base.startswith(("http://", "https://")):
        base = "https://" + base
    if ":generateContent" in base:
        full_url = base
    else:
        if not base.endswith(("/v1beta", "/v1")):
            base = base + "/v1beta"
        full_url = f"{base}/models/{model}:generateContent"
    if isinstance(meta, dict):
        meta["endpoint"] = f"/models/{model}:generateContent"

    parts: list[dict] = [{"text": prompt}]
    if reference_png is not None:
        parts.append({
            "inlineData": {
                "mimeType": "image/png",
                "data": base64.b64encode(reference_png).decode("ascii"),
            }
        })

    gen_cfg: dict = {"responseModalities": ["IMAGE", "TEXT"]}
    ar = (aspect_ratio or "").strip()
    if ar in ("1:1", "3:2", "2:3", "4:3", "3:4", "16:9", "9:16"):
        gen_cfg["imageConfig"] = {"aspectRatio": ar}
    payload_bytes = json.dumps({"contents": [{"parts": parts}], "generationConfig": gen_cfg}).encode("utf-8")

    parsed = urlparse(full_url)
    host = parsed.hostname
    if not host:
        raise ValueError(f"Gemini API Base URL 格式错误: {api_base}")
    port = parsed.port or (443 if parsed.scheme == "https" else 80)
    path = parsed.path + (f"?{parsed.query}" if parsed.query else "")
    headers = {
        "Content-Type": "application/json",
        "x-goog-api-key": api_key,
        "Content-Length": str(len(payload_bytes)),
    }
    conn = None
    try:
        if parsed.scheme == "https":
            from trusted_gateway_config import https_connection
            conn = https_connection(host, port, timeout=timeout, context=verified_tls_context())
        else:
            conn = http.client.HTTPConnection(host, port, timeout=timeout)
        if isinstance(meta, dict):
            meta["dispatched"] = True
        conn.request("POST", path, payload_bytes, headers)
        res = conn.getresponse()
        data = res.read(MAX_RESPONSE_BYTES + 1)
        if isinstance(meta, dict):
            meta["status"] = res.status
        if res.status != 200:
            raise Exception(f"Gemini 生图返回 HTTP {res.status}: {data[:300].decode('utf-8', 'replace')}")
        obj = json.loads(data.decode("utf-8"))
        for cand in obj.get("candidates") or []:
            for part in ((cand.get("content") or {}).get("parts") or []):
                inline = part.get("inlineData") or part.get("inline_data")
                if isinstance(inline, dict) and inline.get("data"):
                    raw = base64.b64decode(inline["data"])
                    if raw and len(raw) <= MAX_IMAGE_BYTES:
                        return raw
        raise ValueError("Gemini 响应中未找到 inlineData 图像内容")
    finally:
        if conn:
            conn.close()


def _call_openai_chat_image_api(
    api_base: str,
    api_key: str,
    prompt: str,
    aspect_ratio: str = "16:9",
    timeout: int = 180,
    *,
    model: str,
    reference_png: bytes | None = None,
    meta: dict | None = None,
) -> bytes:
    """Call OpenAI-compatible /v1/chat/completions for multimodal image-generating models/relays."""
    base = (api_base or os.environ.get("GPT_IMAGE_BASE_URL") or "https://api.openai.com/v1").strip().rstrip("/")
    if not base.startswith(("http://", "https://")):
        base = "https://" + base
    if base.endswith("/chat/completions"):
        full_url = base
    elif base.endswith("/v1"):
        full_url = base + "/chat/completions"
    else:
        full_url = base + "/v1/chat/completions"
    if isinstance(meta, dict):
        meta["endpoint"] = "/v1/chat/completions"

    content: list[dict] | str
    if reference_png is not None:
        b64_ref = base64.b64encode(reference_png).decode("ascii")
        content = [
            {"type": "text", "text": f"{prompt}\n\nTarget aspect ratio: {aspect_ratio}."},
            {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{b64_ref}"}},
        ]
    else:
        content = f"{prompt}\n\nTarget aspect ratio: {aspect_ratio}."

    payload_bytes = json.dumps({
        "model": model,
        "messages": [{"role": "user", "content": content}],
        "modalities": ["image", "text"],
    }).encode("utf-8")

    parsed = urlparse(full_url)
    host = parsed.hostname
    if not host:
        raise ValueError(f"OpenAI Chat Base URL 格式错误: {api_base}")
    port = parsed.port or (443 if parsed.scheme == "https" else 80)
    path = parsed.path + (f"?{parsed.query}" if parsed.query else "")
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
        "Content-Length": str(len(payload_bytes)),
    }
    conn = None
    try:
        if parsed.scheme == "https":
            conn = http.client.HTTPSConnection(host, port, timeout=timeout, context=verified_tls_context())
        else:
            conn = http.client.HTTPConnection(host, port, timeout=timeout)
        if isinstance(meta, dict):
            meta["dispatched"] = True
        conn.request("POST", path, payload_bytes, headers)
        res = conn.getresponse()
        data = res.read(MAX_RESPONSE_BYTES + 1)
        if isinstance(meta, dict):
            meta["status"] = res.status
        if res.status != 200:
            raise Exception(f"OpenAI Chat 生图返回 HTTP {res.status}: {data[:300].decode('utf-8', 'replace')}")
        obj = json.loads(data.decode("utf-8"))
        msg = ((obj.get("choices") or [{}])[0].get("message") or {})
        # 1. message.images (OpenRouter / New-API convention)
        for im in msg.get("images") or []:
            u = (im.get("image_url") or {}).get("url") if isinstance(im, dict) else ""
            if isinstance(u, str) and u.startswith("data:image/") and ";base64," in u:
                return base64.b64decode(u.split(";base64,", 1)[1])
            if isinstance(u, str) and u.startswith("https://"):
                return _download_image_bytes(u)
        # 2. Structured content blocks
        cval = msg.get("content")
        if isinstance(cval, list):
            for blk in cval:
                if not isinstance(blk, dict):
                    continue
                if blk.get("type") == "image_url":
                    u = (blk.get("image_url") or {}).get("url") or ""
                    if u.startswith("data:image/") and ";base64," in u:
                        return base64.b64decode(u.split(";base64,", 1)[1])
                    if u.startswith("https://"):
                        return _download_image_bytes(u)
                if blk.get("b64_json"):
                    return base64.b64decode(blk["b64_json"])
        # 3. Markdown data URI or https URL embedded in string content
        if isinstance(cval, str):
            m_b64 = re.search(r"data:image/(?:png|jpeg|webp);base64,([A-Za-z0-9+/=\s]+)", cval)
            if m_b64:
                return base64.b64decode(re.sub(r"\s+", "", m_b64.group(1)))
            m_url = re.search(r"https://[^\s)\"'>]+\.(?:png|jpg|jpeg|webp)(?:\?[^\s)\"'>]+)?", cval, re.I)
            if m_url:
                return _download_image_bytes(m_url.group(0))
        raise ValueError("Chat 响应中未找到生成的图像数据")
    finally:
        if conn:
            conn.close()


def _call_gpt_image_api(
    api_base: str,
    api_key: str,
    prompt: str,
    aspect_ratio: str = "16:9",
    timeout: int = 180,
    *,
    config_snapshot=None,
    model: str | None = None,
    api_url_resolver=None,
    https_connection_factory=None,
    quality: str | None = None,
    size: str | None = None,
    reference_png: bytes | None = None,
    meta: dict | None = None,
) -> bytes:
    """调用已选 images-compatible 模型；一次派发，异常不代表未计费。

    仅关键字参数都是可选的：不传时请求体与旧版完全相同（编辑器沿用）。
    reference_png → /v1/images/edits（multipart）；meta 会被填入 endpoint/status/usage。
    """
    selected_model = image_model_id(model)
    endpoint = "/v1/images/edits" if reference_png is not None else "/v1/images/generations"
    if isinstance(meta, dict):
        meta["endpoint"] = endpoint
    if reference_png is not None and (not reference_png or len(reference_png) > _MAX_REFERENCE_BYTES):
        raise ValueError("参考图为空或超过 16 MiB")
    if api_key.startswith(("mxtp_", "mxcp_")):
        # 本机工具代理（后端核对票据绑定的付费方、模型和请求体）：generations 和带参考图的 edits 在同一个前缀下（10-31 G2）
        if reference_png is not None:
            if len(reference_png) > _REF_MAX_SENT_BYTES:
                # 本机代理只收 4 MiB 以内的参考图（超了回 413、不计价）：这里先拦下、不发，调用方当带不上图
                raise _LocalEditsTooLarge("参考图超过本机代理收的 4 MiB，没发带图请求")
            parsed = urlparse(_local_edits_url(api_key))
        else:
            from trusted_gateway_config import local_model_proxy_url
            parsed = urlparse(local_model_proxy_url("/v1/images/generations", api_key))
    else:
        if api_url_resolver is not None:
            parsed = urlparse(api_url_resolver(endpoint, snapshot=config_snapshot))
        elif (api_base or "").strip():
            base_clean = api_base.strip().rstrip("/")
            if "://" not in base_clean:
                base_clean = "https://" + base_clean
            ep = "/" + endpoint.lstrip("/")
            if base_clean.endswith("/v1") and ep.startswith("/v1/"):
                ep = ep[3:]
            parsed = urlparse(base_clean + ep)
        else:
            env_base = (os.environ.get("GPT_IMAGE_BASE_URL") or "https://api.openai.com/v1").strip().rstrip("/")
            ep = "/" + endpoint.lstrip("/")
            if env_base.endswith("/v1") and ep.startswith("/v1/"):
                ep = ep[3:]
            parsed = urlparse(env_base + ep)
    host = parsed.hostname
    if not host:
        raise ValueError(f"API Base URL 格式错误: {api_base}")
    port = parsed.port or (443 if parsed.scheme == "https" else 80)

    path = parsed.path

    # ⛔ OpenAI images API 的标准参数是 size（不是 aspect_ratio）；gpt-image 系列不支持
    #    response_format（传了会报 unknown parameter）。把宽高比映射成标准 size。
    size_value = validate_size(size) if size else _aspect_to_size(aspect_ratio)
    if quality is not None and quality not in ("low", "medium", "high", "xhigh", "max", "auto"):
        raise ValueError("quality 只能是 low/medium/high/xhigh/max/auto")
    if reference_png is not None:
        fields = {"model": selected_model, "prompt": prompt, "n": "1", "size": size_value}
        if quality:
            fields["quality"] = quality
        payload_bytes, content_type = _multipart_body(
            fields, ("image", "reference.png", reference_png, "image/png"))
        if api_key.startswith(("mxtp_", "mxcp_")) and len(payload_bytes) > _LOCAL_EDITS_MAX_BODY:
            raise _LocalEditsTooLarge("带图请求体超过本机代理收的 8 MiB，没发带图请求")
    else:
        payload_dict = {
            "model": selected_model,
            "prompt": prompt,
            "n": 1,
            "size": size_value,
        }
        if quality:
            payload_dict["quality"] = quality
        payload_bytes = json.dumps(payload_dict).encode("utf-8")
        content_type = "application/json"

    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": content_type,
        "Content-Length": str(len(payload_bytes)),
    }

    conn = None
    try:
        if parsed.scheme == "https":
            # 默认 CERT_REQUIRED + check_hostname，防 MITM（端点已锁定且持有效证书）
            ctx = verified_tls_context()
            ctx.check_hostname = True
            ctx.verify_mode = ssl.CERT_REQUIRED
            ctx.minimum_version = ssl.TLSVersion.TLSv1_2
            if https_connection_factory is None:
                from trusted_gateway_config import https_connection as https_connection_factory
            conn = https_connection_factory(host, port, timeout=timeout, context=ctx)
        else:
            conn = http.client.HTTPConnection(host, port, timeout=timeout)

        if isinstance(meta, dict):
            meta["dispatched"] = True      # 从这里起算发出去了：结果拿不准就当可能计费（账本 attempt）
        conn.request("POST", path, payload_bytes, headers)
        res = conn.getresponse()
        data = res.read(MAX_RESPONSE_BYTES + 1)
        if len(data) > MAX_RESPONSE_BYTES:
            raise ValueError("生图响应超过大小限制；未重新发送请求")

        if isinstance(meta, dict):
            meta["status"] = res.status
        if res.status != 200:
            if isinstance(meta, dict):
                meta["error_type"] = _proxy_error_type(data)
                if reference_png is not None and res.status == 403 and (
                        _proxy_block_page(data) if api_key.startswith(("mxtp_", "mxcp_"))
                        else looks_like_block_page(res.status, _response_header(res, "Content-Type"), data)):
                    # 带图请求被上游拦截页挡下（11-03 Key 模式实测见过）：edits_refused 当“不接带图请求”，调用方改发文字版
                    meta["block_page"] = True
            if reference_png is not None and res.status >= 500:
                # 服务端直连回执不记带参考图的请求（10-31 审查 S3），“核对调用记录”在积分模式查不到它
                raise Exception(f"生图服务返回 HTTP {res.status}；{_EDITS_UNCONFIRMED_NOTE}")
            raise Exception(f"生图服务返回 HTTP {res.status}；未自动重试，请先核对调用记录")

        response_json = json.loads(data.decode("utf-8"))
        if isinstance(meta, dict) and isinstance(response_json, dict) and isinstance(response_json.get("usage"), dict):
            meta["usage"] = response_json["usage"]
        data_list = response_json.get("data", []) if isinstance(response_json, dict) else []
        if not isinstance(data_list, list) or len(data_list) != 1 or not isinstance(data_list[0], dict):
            raise ValueError("生图响应格式无效")

        item = data_list[0]

        # 优先 base64
        if item.get("b64_json"):
            decoded = base64.b64decode(item["b64_json"], validate=True)
            if not decoded or len(decoded) > MAX_IMAGE_BYTES:
                raise ValueError("图片为空或超过大小限制")
            return decoded

        # URL 下载（兼容 data URL：某些 API 返回 data:image/png;base64,... 而非 HTTP 链接）
        if item.get("url"):
            url_val = item["url"]
            if not isinstance(url_val, str):
                raise ValueError("图片下载地址无效")
            if url_val.startswith("data:"):
                # data URL：直接解码 base64 部分
                if not re.match(r"^data:image/(?:png|jpeg|webp);base64,", url_val):
                    raise ValueError("图片 data URL 无效")
                decoded = base64.b64decode(url_val.split(",", 1)[1], validate=True)
                if not decoded or len(decoded) > MAX_IMAGE_BYTES:
                    raise ValueError("图片为空或超过大小限制")
                return decoded
            return _download_image_bytes(url_val)

        raise ValueError("响应中既无 b64_json 也无 url")

    except socket.timeout:
        raise Exception(f"请求超时（{timeout}秒），图片生成可能需要更长时间"
                        + (f"；{_EDITS_UNCONFIRMED_NOTE}" if reference_png is not None else ""))
    except socket.gaierror:
        raise Exception("无法解析域名，请检查 GPT_IMAGE_BASE_URL")
    except ConnectionRefusedError:
        raise Exception("连接被拒绝，请检查 API 地址和端口")
    finally:
        if conn:
            conn.close()


# ============================================================
# PNG → PDF 转换
# ============================================================

def _png_to_pdf(png_path: str) -> str:
    """将 PNG 转为 PDF（LaTeX 需要），返回 PDF 路径。"""
    pdf_path = png_path.rsplit(".", 1)[0] + ".pdf"
    try:
        from PIL import Image
        img = Image.open(png_path)
        if img.mode == "RGBA":
            # PDF 不支持透明通道，合成白色背景
            bg = Image.new("RGB", img.size, (255, 255, 255))
            bg.paste(img, mask=img.split()[3])
            img = bg
        elif img.mode != "RGB":
            img = img.convert("RGB")
        img.save(pdf_path, "PDF", resolution=300)
        return pdf_path
    except ImportError:
        # PIL 不可用，直接用 PNG（LaTeX 也能用，只是不如 PDF）
        print("WARNING: PIL not available, skipping PNG→PDF conversion")
        return png_path


# ============================================================
# 补白到目标比例 / 用量账本 / AI 使用记录
# ============================================================

def trim_white_margins(png_path: str, keep: float = 0.02) -> tuple[int, int]:
    """裁掉四周大片纯白边（10-10 实测出图常在上下各留 15% 以上空白，放进论文白占版面），四周留 keep 的余量。

    只认接近纯白的像素为空白（任一通道与 255 相差 >6 即算内容），浅色底纹、浅色分区不会被裁；整张近乎全白时不动。
    """
    from PIL import Image, ImageChops
    img = Image.open(png_path).convert("RGB")
    r, g, b = ImageChops.difference(img, Image.new("RGB", img.size, (255, 255, 255))).split()
    bbox = ImageChops.lighter(ImageChops.lighter(r, g), b).point(lambda v: 255 if v > 6 else 0).getbbox()
    if not bbox:
        return img.size
    pad = round(max(img.size) * keep)
    box = (max(0, bbox[0] - pad), max(0, bbox[1] - pad), min(img.width, bbox[2] + pad), min(img.height, bbox[3] + pad))
    if box == (0, 0, img.width, img.height):
        return img.size
    img.crop(box).save(png_path, "PNG")
    return box[2] - box[0], box[3] - box[1]


def pad_to_aspect(png_path: str, ratio: float) -> tuple[int, int]:
    """GPT Image 不照办 size（实测 Flare 固定返回约 2.4:1）；只补白边、不裁剪，内容不变。"""
    from PIL import Image
    img = Image.open(png_path).convert("RGB")
    w, h = img.size
    if abs(w / h - ratio) / ratio < 0.01:
        return img.size
    new_w, new_h = (w, round(w / ratio)) if w / h > ratio else (round(h * ratio), h)
    canvas = Image.new("RGB", (new_w, new_h), (255, 255, 255))
    canvas.paste(img, ((new_w - w) // 2, (new_h - h) // 2))
    canvas.save(png_path, "PNG")
    return canvas.size


def read_ledger_rows(ledger_path) -> list:
    """读本篇用量账本（JSONL）；文件不存在或某行坏了就跳过，不影响出图。"""
    rows = []
    try:
        lines = Path(ledger_path).read_text(encoding="utf-8").splitlines()
    except OSError:
        return rows
    for line in lines:
        try:
            row = json.loads(line)
        except ValueError:
            continue
        if isinstance(row, dict):
            rows.append(row)
    return rows


def append_ledger(ledger_path: str, record: dict) -> None:
    """每次调用一行 JSON，导出成内部生图记录 _mcm_ai/AI_USE_IMAGES.md（论文里不写 AI 使用报告，队伍需要时照它自己写）。绝不写入凭据。"""
    path = Path(ledger_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(record, ensure_ascii=False) + "\n")


def _ledger_figure(row: dict) -> str:
    """账本行 → 图名（与 STATUS.json 的键一致）：优先图规格 id，否则用输出文件名去掉 cand_ 前缀。"""
    if row.get("spec_id"):
        return str(row["spec_id"])
    stem = Path(str(row.get("output", ""))).stem
    return stem[len("cand_"):] if stem.startswith("cand_") else stem


def ledger_report(ledger_path: str, out_path: str) -> int:
    """账本 → 英文 AI 使用记录（Markdown）。只如实列出生图调用，不替团队声明其他 AI 用途。

    是否用进论文看 STATUS.json（键是图名）。同一张图生成过多次时，每次都覆盖同一个候选文件，
    所以只有最后一次成功的才是被采用的那张，之前的记为被后一次替换。
    """
    rows = []
    for line in Path(ledger_path).read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line:
            try:
                row = json.loads(line)
            except json.JSONDecodeError:
                continue
            if isinstance(row, dict) and row.get("ok"):
                rows.append(row)
    status = {}
    status_path = Path(ledger_path).with_name("STATUS.json")
    if status_path.is_file():
        try:
            status = json.loads(status_path.read_text(encoding="utf-8")) or {}
        except (OSError, json.JSONDecodeError):
            status = {}
    if not isinstance(status, dict):
        status = {}
    used = {name for name, item in status.items()
            if isinstance(item, dict) and item.get("source") == "ai"}
    last = {_ledger_figure(row): index for index, row in enumerate(rows)}
    lines = [
        "## AI image generation records",
        "",
        "These records are generated automatically from the image-tool ledger. They cover image "
        "generation only; any other AI tools used by the team must be reported separately.",
        "",
    ]
    n = 0
    for index, row in enumerate(rows):
        n += 1
        figure = _ledger_figure(row)
        if figure not in used:
            in_paper = "no (a deterministic version was used instead)"
        elif last[figure] == index:
            in_paper = "yes"
        else:
            in_paper = "no (superseded by a later attempt)"
        lines += [
            f"### Record {n}: {figure}",
            f"- Output file: `{row.get('output', '')}`",
            f"- Tool: OpenAI GPT Image, model `{row.get('model', '')}`, via API "
            f"(`{row.get('endpoint', '')}`)",
            f"- Date: {str(row.get('time', ''))[:10]}",
            "- Purpose: visual rendering of a figure whose structure, labels and formulas were specified "
            "by the team",
            *([f"- Layout reference image sent with the prompt (composition only; no text, data or colours "
               f"taken from it): {str(row['ref'].get('credit') or row['ref'].get('id') or '')[:300]}"]
              if isinstance(row.get("ref"), dict) and row["ref"].get("sent") else []),
            f"- Used in the paper: {in_paper}",
            "- Prompt (verbatim):",
            "",
            "```text",
            str(row.get("prompt", "")),
            "```",
            "",
        ]
    if n == 0:
        lines.append("No AI-generated images were produced.")
    Path(out_path).parent.mkdir(parents=True, exist_ok=True)
    Path(out_path).write_text("\n".join(lines) + "\n", encoding="utf-8")
    return n


# ============================================================
# 主函数
# ============================================================

def _ledger_ws_root(path) -> Path:
    """账本在 <工作区>/.mh/ai_figures/ 里时返回工作区（图的相对路径 figures/... 按它算）；别处的按当前目录（命令行在工作区跑）。"""
    parent = Path(path).parent
    if parent.name == "ai_figures" and parent.parent.name == ".mh":
        return parent.parent.parent
    return Path(".")


def _also_ledger_rows(path) -> list:
    """--also-ledger：对话 / 画廊那本账本（.mh/ai_figures/AI_IMAGE_LEDGER.jsonl），只读。只算采用了、图还在 figures/ 里、
    不是画廊示例的行，让美赛全自动也避开用户之前在对话里画过的构图族和点睛色；house_style、style 给 house_in_use 认
    “这份版式风格出过图”（10-31 审查 R1）。"""
    rows = []
    root = _ledger_ws_root(path)
    for row in read_ledger_rows(path):
        figure = str(row.get("figure") or "")
        if row.get("source") == "gallery_sample" or row.get("adopted") is not True:
            continue
        if not figure.startswith("figures/") or not (root / figure).is_file():
            continue
        rows.append({"ok": True, "spec_id": row.get("spec_id"), "grammar": row.get("grammar"), "time": row.get("time"),
                     "colours": row.get("colours"), "house_style": row.get("house_style"), "style": row.get("style"),
                     "source": "also_ledger"})
    return rows


_PROJECT_FAMILIES = {"warm_brown": "A", "indigo": "B", "mono": "C"}
_LOOK_DIRECTIONS = {
    "rich": "Detailed scientific illustration with well-defined objects and informative interior details.",
    "clean": "Minimal line art with sparse contours and generous whitespace.",
    "journal": "Flat journal illustration with precise geometric forms and consistent line weights.",
    "inkline": "Fine ink contours and sparse, localized accents on the key details.",
    "flatshape": "Bold flat silhouettes with crisp edges and minimal outlines.",
    "technical": "Engineering line drawing with precise orthographic geometry and fine leader lines.",
}


def _project_illustration():
    """This tool is also copied into standalone workspaces without mathagent_kit."""
    import zlib

    start = Path.cwd().resolve()
    for root in (start, *start.parents):
        path = root / ".mh" / "writing_spec.json"
        if not path.is_file():
            continue
        try:
            spec = json.loads(path.read_text(encoding="utf-8-sig"))
        except (OSError, ValueError):
            return {}, None
        if isinstance(spec, dict) and "intake" not in spec:
            break  # Legacy workspace.
        answers = spec.get("intake") if isinstance(spec, dict) else None
        if not isinstance(answers, dict) or answers.get("confirmed") is not True:
            return {}, None
        return answers, zlib.crc32(root.name.encode("utf-8", "replace"))
    return None, None


def _check_project_house(house, look, family):
    """Reject stale files rather than silently drawing in another project's style."""
    if not look:
        return
    plan = house.get("colour_plan", {})
    if not _is_v4(house) or (look != "auto" and house["look"] != look):
        raise ValueError("--house-style 与已确认的 illustration_style 不符，请重新运行 --house-style-init")
    if family == "C":
        matches = house["palette"]["mode"] == "mono"
    elif family in _V4_FAMILY_COLOURS:
        accent = _V4_FAMILY_COLOURS[family][0]
        matches = (house["palette"].get("accent") == accent and plan.get("lock") == family
                   and plan.get("anchor") == accent)
    else:
        matches = True
    if not matches:
        raise ValueError("--house-style 与已确认的 diagram_style 不符，请重新运行 --house-style-init")


def _project_prompt(prompt, lang, style, house, wireframe):
    """Apply the selected look and colour to both free-form and paper prompts."""
    parts = [WIREFRAME_INSTRUCTION] if wireframe else []
    direction = _LOOK_DIRECTIONS[house["look"]]
    accent = house["palette"].get("accent")
    if style == "legacy":
        prefix = ZH_LANG_PREFIX if lang == "zh" else EN_LANG_PREFIX
        colours = f"Use {accent} as the single accent on white." if accent else "Black and white only."
        parts.extend([prefix + prompt, direction + " " + colours +
                      " No title, watermark, signature or decorative border." + SAFETY_SUFFIX])
    else:
        palette = [accent, "#F3F3F3"] if accent else "mono"
        contract = _paper_style(style.removeprefix("paper-"), palette, v4=True)
        parts.extend(["FIGURE: " + prompt.strip(), contract + "- " + direction + "\n" + PAPER_AVOID])
    return "\n\n".join(parts)


def main():
    parser = argparse.ArgumentParser(description="GPT Image 2 生成工具")
    parser.add_argument("--check", action="store_true", help="仅检查 API Key 是否配置")
    parser.add_argument("--prompt", type=str, help="生成提示词（核心内容，语言/风格自动注入）")
    parser.add_argument("--output", type=str, help="输出路径（.png），自动生成同名 .pdf")
    parser.add_argument("--lang", type=str, default="zh", choices=["zh", "en"], help="语言：zh 中文（默认）/ en 英文")
    parser.add_argument("--aspect-ratio", type=str, default=None,
                        help="宽高比（默认 16:9；第 4 版画法的规格图按构图定：环形 1:1、其余 3:2）")
    parser.add_argument("--model", type=str, default=None, help="生图模型；默认使用任务启动时的设置")
    parser.add_argument("--max-retries", type=int, default=1, help="兼容旧参数；生图不自动重发，避免重复计费")
    parser.add_argument("--spec", type=str, default=None,
                        help="图规格 JSON（kind/description/strings/target_aspect）；按论文风格合同组提示词")
    parser.add_argument("--style", type=str, default="legacy",
                        choices=["legacy", "paper-architecture", "paper-schematic", "paper-3d-clean-base"],
                        help="没有 --spec 时的风格：legacy=旧前后缀；paper-*=论文风格合同；paper-3d-clean-base=无字3D剖面底图")
    parser.add_argument("--protocol", type=str, default=None,
                        choices=["auto", "openai-images", "gemini", "openai-chat"],
                        help="生图协议：auto（自动识别）/ openai-images / gemini / openai-chat")
    parser.add_argument("--allow-data-plot", action="store_true",
                        help="仅调试用：关闭禁止 AI 画定量数据图的前置拦截")
    parser.add_argument("--reference", type=str, default=None,
                        help="线框重绘：程序画的线框 PNG → images/edits（只在真 Key 下试）；本机工具票据下不发、接口不接时"
                             "也不重发（退出码 3）。第 4 版规格图的顶刊参考图不用这个参数，工具按构图自己挑")
    parser.add_argument("--quality", type=str, default=None,
                        choices=["low", "medium", "high", "xhigh", "max", "auto"])
    parser.add_argument("--size", type=str, default=None, help="自定义尺寸 宽x高（16 的倍数）")
    parser.add_argument("--target-aspect", type=str, default=None,
                        help="出图后补白到 宽:高（不裁剪）；--spec 里的 target_aspect 也生效（第 4 版画法不补白）")
    parser.add_argument("--ledger", type=str, default=None, help="用量账本 JSONL（不含凭据）")
    parser.add_argument("--also-ledger", type=str, default=None,
                        help="另一本只读账本（对话里画过的图）：同篇构图族、点睛色也避开它记的；--house-style-init 时"
                             "它记的图用过这份版式风格也算出过图（不给时自己找 <工作区>/.mh/ai_figures/ 的）")
    parser.add_argument("--ledger-report", type=str, default=None,
                        help="把这个账本整理成英文 AI 使用记录写到 --output（不调用接口）")
    parser.add_argument("--house-style-init", type=str, default=None, metavar="OUT.json",
                        help="本地保存插画风格，不调用接口。自动读取已确认的画法和配色，旧项目需传 --seed")
    parser.add_argument("--seed", type=int, default=None, help="本篇种子：工作区名的 cksum（同 paper-figure-html）")
    parser.add_argument("--palette", type=str, default=None,
                        help='本篇 PALETTE token：JSON 列表 ["#强调色", "#浅底"] 或 "mono"')
    parser.add_argument("--accent", type=str, default=None,
                        help="plot_utils.py --paper-accent 的 JSON 输出（取本篇数据图配色做副色）")
    parser.add_argument("--family", type=str, default=None, choices=["0", "1", "2", "R", "A", "B", "C"],
                        help="--house-style-init 用：用户新建任务手选的流程图风格族（0/A 暖棕、1/B 靛蓝锁主色族，2/C 黑白，R 随机）")
    parser.add_argument("--house-style", type=str, default=None, metavar="HOUSE.json",
                        help="按本篇版式风格出图（--spec 的 method/architecture 图用；--prompt 时用本篇配色）")
    parser.add_argument("--look", type=str, default=None, choices=HOUSE_LOOKS + ("auto",),
                        help="--house-style-init 用：用户选的画法 rich（丰满，默认）/ clean（简洁线稿）/ "
                             "journal（期刊扁平）/ inkline（线描点彩）/ flatshape（块面剪影）/ technical（工程线图）；"
                             "auto = 用户没亲手选，按本篇种子从 AUTO_LOOKS 里定一种（11-16 每篇一种画风）")
    args = parser.parse_args()
    answers, project_seed = _project_illustration()
    look = (answers or {}).get("illustration_style")
    diagram = (answers or {}).get("diagram_style")
    family = _PROJECT_FAMILIES.get(diagram) if look and isinstance(diagram, str) else None
    project_style = bool(look and (args.house_style_init or args.spec or args.style != "paper-3d-clean-base"))
    if project_style:
        if diagram is not None and family is None:
            parser.error("项目的 diagram_style 无效，请重新确认启动问卷")
        if look not in HOUSE_LOOKS + ("auto",) or (args.look and args.look != look):
            parser.error("--look 与项目已确认的 illustration_style 不符")
        if args.family and family and _V4_FAMILY_ALIASES[args.family] != family:
            parser.error("--family 与项目已确认的 diagram_style 不符")
        if args.seed is None:
            args.seed = project_seed

    if args.house_style_init:
        try:
            palette = json.loads(args.palette) if args.palette else None
            accent_info = json.loads(args.accent) if args.accent else {}
            data_colors = accent_info.get("palette") if isinstance(accent_info, dict) else None
            if args.seed is None:
                raise ValueError("--house-style-init 需要 --seed")
            house = house_style(args.seed, palette, data_colors if isinstance(data_colors, list) else None,
                                look=look or args.look or "rich", family=family or args.family)
            _check_project_house(house, look, family)
            out = Path(args.house_style_init)
            kept = house_in_use(out, house, args.also_ledger)
            if kept is not None:
                previous = validate_house_style(kept[0])
                try:
                    _check_project_house(previous, look, family)
                except ValueError:
                    print("HOUSE_STYLE_UPDATED: 按本次已确认的画法和配色更新旧版式")
                else:
                    print(house_summary(previous))
                    print(f"HOUSE_STYLE_KEPT: 本篇已有 {kept[1]} 张图用这份版式风格出过，保留它（同一篇前后一套画法）")
                    sys.exit(0)
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_text(json.dumps(house, ensure_ascii=False, indent=1), encoding="utf-8")
        except (ValueError, TypeError, json.JSONDecodeError, OSError) as exc:
            print(f"ERROR: {exc}")
            sys.exit(1)
        print(house_summary(house))
        sys.exit(0)

    if args.ledger_report:
        if not args.output:
            print("ERROR: --output is required")
            sys.exit(1)
        try:
            n = ledger_report(args.ledger_report, args.output)
        except OSError as exc:
            print(f"ERROR: {exc}")
            sys.exit(1)
        print(f"OK {args.output} ({n} records)")
        sys.exit(0)

    api_key = os.environ.get("GPT_IMAGE_API_KEY", "").strip()
    api_base = os.environ.get("GPT_IMAGE_BASE_URL", "").strip()

    try:
        selected_model = image_model_id(args.model)
    except ValueError as exc:
        print(str(exc))
        sys.exit(1)
    selected_protocol = resolve_image_protocol(args.protocol, selected_model, api_base)
    # --check 模式
    if args.check:
        if api_key:
            print(f"GPT_IMAGE_AVAILABLE=YES (protocol={selected_protocol}, model={selected_model})")
            sys.exit(0)
        else:
            print("GPT_IMAGE_AVAILABLE=NO (GPT_IMAGE_API_KEY not set)")
            sys.exit(1)

    # 生成模式：参数校验
    if answers is not None and answers.get("ai_diagram_opt_in") != "external_if_configured":
        print("ERROR: 当前项目未确认启用外部生图。请使用本地矢量绘图。")
        sys.exit(1)
    if not args.prompt and not args.spec:
        print("ERROR: --prompt is required")
        sys.exit(1)
    if not args.output:
        print("ERROR: --output is required")
        sys.exit(1)
    if not api_key:
        print("GPT_IMAGE_NOT_CONFIGURED: Set GPT_IMAGE_API_KEY in settings")
        sys.exit(1)

    reference_png = None
    spec = None
    house = None
    try:
        if args.reference:
            reference_png = Path(args.reference).read_bytes()
        if args.spec:
            spec = validate_spec(json.loads(Path(args.spec).read_text(encoding="utf-8")))
        if args.house_style:
            house = validate_house_style(json.loads(Path(args.house_style).read_text(encoding="utf-8")))
        if project_style:
            if house is None:
                house = house_style(args.seed, look=look, family=family or args.family)
            _check_project_house(house, look, family)
            if spec is not None and family:
                if family == "C":
                    spec["palette"] = "mono"
                elif spec.get("palette"):
                    # The confirmed house supplies the palette used by figure_colours.
                    spec.pop("palette")
        if args.size:
            validate_size(args.size)
        v4 = spec is not None and _is_v4(house)
        target = args.target_aspect or (spec or {}).get("target_aspect")
        if not args.target_aspect and target and spec["kind"] == "method":
            # 流程/原理图保持出图原比例（规程 2.2 节）；照抄总览图的 2:1 会把刚裁掉的白边补回来
            print(f"[GPT Image] method figure: spec target_aspect {target} ignored, keeping the native ratio")
            target = None
        elif not args.target_aspect and target and v4:
            # 第 4 版画法：画幅跟构图走（请求 3:2 或 1:1），不补白（img1030 审查 F10）
            print(f"[GPT Image] house style v4: spec target_aspect {target} ignored, the canvas follows the layout")
            target = None
        target_ratio = parse_aspect(target) if target else None
        if target and target_ratio is None:
            raise ValueError("target-aspect 必须写成 宽:高，且在 1:3–3:1 之间")
    except LayoutRefProblem as exc:
        # layout_ref 写得不对是“规格要改”（11-16 复查）：和构图问题同一套，改了再跑；以前当生图失败、整张退回软件画
        print(f"COMPOSITION: {exc}（没发请求、不花钱）")
        sys.exit(4)
    except (OSError, ValueError) as exc:
        print(f"ERROR: {exc}")
        sys.exit(1)

    ledger_rows = read_ledger_rows(args.ledger) if args.ledger else []
    also_rows = _also_ledger_rows(args.also_ledger) if args.also_ledger else []
    # 构图规则（method 图；第 4 版本篇的总览图写了 grammar 也算）：非 multi_panel 不分字母面板；同一篇每张图的构图族不重复。
    # 不发请求、不记账本、不算尝试次数，退出码 4：规格作者按提示改了再跑
    if spec is not None:
        problem = composition_problem(spec, [*ledger_rows, *also_rows], house)
        if not problem and spec.get("layout_ref") and answers:
            selected = answers.get("reference_ids", [])
            domain = answers.get("reference_domain", "auto")
            if answers.get("figure_reference") == "none":
                problem = "本项目已关闭构图参考，请移除 layout_ref。"
            elif selected and spec["layout_ref"]["id"] not in selected:
                problem = "layout_ref 未在已确认的 reference_ids 中。"
            elif domain != "auto" and (registered := layout_reference(spec)) and registered["domain"] != domain:
                problem = "layout_ref 与项目已确认的参考图库来源不符。"
        if not problem and v4 and reference_png is None:
            problem = layout_ref_problem(spec)
        if problem:
            print(f"COMPOSITION: {problem}")
            sys.exit(4)

    colours = None
    aspect = args.aspect_ratio or "16:9"
    if v4:
        colours = figure_colours(house, spec, used_rows=[r for r in [*ledger_rows, *also_rows] if r.get("ok")],
                                 pin_rows=[*ledger_rows, *also_rows])
        aspect = args.aspect_ratio or request_aspect(spec, house)

    # 顶刊参考图（10-31 G2：美赛全自动也带）：只给第 4 版规格图、不是线框重绘的；按构图从 _utils/figure_refs/ 挑，
    # 发之前核对、补白到请求尺寸。带不上的（构图没配、素材不在、运行环境没开、24 小时内被拒过、核对没过）只用文字
    ref_info = ref_png = ref_why = None
    text_prompt = None
    if spec is not None:
        if not v4:
            ref_why = "old_style"
        elif reference_png is not None:
            ref_why = "wireframe"
        elif (answers or {}).get("figure_reference") == "none":
            ref_why = "disabled"
        elif (answers and not spec.get("layout_ref") and
              (answers.get("reference_ids") or answers.get("reference_domain", "auto") != "auto")):
            # The user may be borrowing only a caption. Never attach a different sample.
            ref_why = "disabled"
            print("[GPT Image] 本图未指定 layout_ref，保留已确认的参考范围，仅使用文字说明。")
        else:
            try:
                request_size = validate_size(args.size) if args.size else _aspect_to_size(aspect)
                ref_info, ref_png, ref_why = runtime_reference(spec, request_size, model=selected_model,
                                                               ledger_rows=ledger_rows)
            except Exception as exc:          # noqa: BLE001 - 挑参考图出错不影响出图：只用文字
                print(f"[GPT Image] reference not used: {type(exc).__name__}")
                ref_info, ref_png, ref_why = None, None, "bad_file"

    # 构建完整 prompt：图规格 > 论文风格 > legacy（注入语言/风格/安全约束）
    if spec is not None:
        try:
            prompts = build_spec_prompts(spec, house=house, colours=colours,
                                         reference=ref_info if ref_png is not None else None,
                                         wireframe=reference_png is not None, project_style=project_style)
        except ValueError:
            if ref_png is None:
                raise
            # 参考图登记不对（note_en 没写明附图只当构图参考）：当没有参考图，构图、配色照样
            ref_png, ref_why = None, "bad_file"
            prompts = build_spec_prompts(spec, house=house, colours=colours,
                                         wireframe=reference_png is not None, project_style=project_style)
        full_prompt, text_prompt = prompts["prompt"], prompts["text_only"]
        style_name = SPEC_KINDS[spec["kind"]]
        if v4:
            problems = prompt_problems(text_prompt, colours)
            if not problems and ref_png is not None and prompt_problems(full_prompt, colours):
                # 只有带图那份自查没过（多半是加上 REFERENCE 段后超长）：这张不带参考图，规格本身没问题，不退回给规格作者
                full_prompt, ref_png, ref_why = text_prompt, None, "prompt_check"
            if problems:
                print("COMPOSITION: 提示词自查没过（没发请求）：" + "；".join(problems[:4]))
                sys.exit(4)
            print(f"[GPT Image] house style v4: mood={colours['mood']} main={colours['main_mid']} "
                  f"highlight={colours['highlight']} ({colours['highlight_key']}) request {aspect}")
            print(_reference_line(ref_info, ref_png is not None, ref_why))
    elif project_style:
        full_prompt = _project_prompt(args.prompt, args.lang, args.style, house, reference_png is not None)
        style_name = args.style
    elif args.style != "legacy":
        full_prompt = build_paper_prompt(args.prompt, args.style, reference=reference_png is not None)
        style_name = args.style
    else:
        # 和后端 spec_figures.free_colours 同一个口径：第 4 版丰满（和 11-16 新加的三种画法）、彩色的版式风格才套新配色外壳；
        # 黑白（比如本篇还取不到数据图主色时）、简洁、期刊扁平照旧外壳，场景插画不跟着变黑白（10-31 集成核对）
        free = (figure_colours(house, {"id": "_free", "kind": "method"})
                if _is_v4(house) and house.get("look") in FREE_COLOUR_LOOKS and house["palette"]["mode"] != "mono"
                else None)
        full_prompt = build_free_prompt(args.prompt, args.lang, free) if free else build_prompt(args.prompt, args.lang)
        style_name = "legacy"

    # 确保输出目录存在
    out_path = Path(args.output)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    # 前置零成本安全护栏：拦截用 AI 画数据图 & 强制单图/单项目额度熔断
    guard_issues = preflight_guardrails(
        args.prompt or (spec or {}).get("description", ""),
        style_name,
        allow_data_plot=bool(args.allow_data_plot),
        ledger_rows=ledger_rows,
        output_stem=out_path.stem,
    )
    if guard_issues:
        print("GUARDRAIL_BLOCKED: " + "；".join(guard_issues))
        sys.exit(4)

    meta: dict = {}
    record = {
        "time": _time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "tool": "gpt_image.py", "model": selected_model, "style": style_name,
        "spec_id": (spec or {}).get("id"), "output": str(out_path).replace("\\", "/"),
        "reference_sha256": hashlib.sha256(reference_png).hexdigest() if reference_png is not None else None,
        "grammar": (spec or {}).get("grammar"),
        "family": GRAMMAR_FAMILY.get((spec or {}).get("grammar")),
        "candidates": (spec or {}).get("candidates"),
        "house_style": house["id"] if house and (spec is not None or project_style) else None,
        "prompt": full_prompt,
    }
    if spec is not None:
        record.update({"strong": spec.get("strong"), "request_aspect": aspect if v4 else None, "colours": colours,
                       "ref": _ref_record(ref_info, ref_png is not None, ref_why)})

    def _ledger(ok: bool, **extra) -> None:
        if not args.ledger:
            return
        try:
            # attempt：这一行算不算一次生图尝试（发出去了、可能计费）。规程按它数每张 2 次、积分模式失败即停；
            # 没发出去的、带图被明确拒（没计价）的不算
            append_ledger(args.ledger, {**record, "ok": ok, "endpoint": meta.get("endpoint"),
                                        "http_status": meta.get("status"), "usage": meta.get("usage"),
                                        "attempt": bool(ok or meta.get("dispatched")), **extra})
        except OSError as exc:  # 账本写失败不影响出图结果
            print(f"[GPT Image] WARNING: ledger write failed: {exc}")

    def _dispatch():
        """发一次；带顶刊参考图被明确拒（404/405/413/415 没计价，被上游拦截页挡下的 403 网页，或本机代理没放行、核对没过）
        时当场改发只用文字的那份，账本只记这一次的结局（ref 写明没带上、为什么）。线框重绘被拒就退出码 3
        （调用方用程序画的线框终稿）；本机工具票据下线框重绘一律不发（规程第 3 节：只在真 Key 下试）。"""
        def call(prompt, png):
            if selected_protocol == "gemini":
                return _call_gemini_image_api(
                    api_base, api_key, prompt,
                    aspect_ratio=aspect,
                    timeout=240,
                    model=selected_model,
                    reference_png=png,
                    meta=meta,
                )
            if selected_protocol == "openai-chat":
                return _call_openai_chat_image_api(
                    api_base, api_key, prompt,
                    aspect_ratio=aspect,
                    timeout=240,
                    model=selected_model,
                    reference_png=png,
                    meta=meta,
                )
            return _call_gpt_image_api(
                api_base, api_key, prompt,
                aspect_ratio=aspect,
                timeout=240,
                model=selected_model,
                quality=args.quality, size=args.size,
                reference_png=png, meta=meta,
            )
        if reference_png is not None:
            if api_key.startswith(("mxtp_", "mxcp_")):
                # 10-31 审查 CR5：G2 之前票据加线框重绘一律退出码 3、不花钱；带图请求只给第 4 版规格图的顶刊参考图用，
                # 不论这次开没开（MODEX_FIGURE_REFS），票据下都不发线框重绘，老项目、积分模式不多一条花钱的路
                meta["endpoint"] = "/v1/images/edits"
                raise EditsUnavailable("本机工具票据不做线框重绘（images/edits），没发请求")
            try:
                return call(full_prompt, reference_png)
            except EditsUnavailable:
                raise
            except Exception:
                refused = edits_refused(meta)
                if refused is None:
                    raise
                meta["dispatched"] = False         # 被明确拒、没计价：不算一次尝试
                raise EditsUnavailable(f"生图接口不接线框重绘（{refused}，没扣费）") from None
        if ref_png is None:
            return call(full_prompt, None)
        try:
            return call(full_prompt, ref_png)
        except EditsUnavailable as exc:
            refused = getattr(exc, "why", None) or "ticket"
            print(f"[GPT Image] reference not sent: {exc}")
        except Exception:
            refused = edits_refused(meta)
            if refused is None:
                raise                               # 别的错照旧：拿不准的不重发
        record["ref"] = _ref_record(ref_info, False, refused)
        record["prompt"] = text_prompt
        print(_reference_line(ref_info, False, refused))
        meta.clear()
        return call(text_prompt, None)

    # Dispatch only once, including legacy callers passing --max-retries=3.
    args.max_retries = 1
    last_error = None
    audit_path = out_path.with_suffix(".colour.json")
    if spec is not None:
        # 上一张图的量色结果先删掉（10-31 审查 R7）：这次写不成时，看图核对不会把上一次的 FAIL 并进这张
        try:
            audit_path.unlink()
        except FileNotFoundError:
            pass
        except OSError as exc:
            print(f"[GPT Image] WARNING: old colour audit not removed: {exc}")
    for attempt in range(1, args.max_retries + 1):
        try:
            print(f"[GPT Image] Attempt {attempt}/{args.max_retries} ...")
            # 新参数全为空时请求体与旧版一致（legacy 调用方行为不变）。
            img_bytes = _dispatch()

            # 保存 PNG（确保格式统一）
            try:
                from PIL import Image as _PILImage
                _img = _PILImage.open(BytesIO(img_bytes))
                if _img.mode == "RGBA":
                    _bg = _PILImage.new("RGB", _img.size, (255, 255, 255))
                    _bg.paste(_img, mask=_img.split()[3])
                    _img = _bg
                elif _img.mode != "RGB":
                    _img = _img.convert("RGB")
                _img.save(str(out_path), "PNG")
            except ImportError:
                # PIL 不可用，直接写原始 bytes
                out_path.write_bytes(img_bytes)
            print(f"[GPT Image] PNG saved: {out_path} ({out_path.stat().st_size} bytes)")
            qc_res = None
            try:
                qc_res = validate_generated_image_quality(out_path)
                out_path.with_suffix(".qc.json").write_text(
                    json.dumps(qc_res, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
                )
                if not qc_res["ok"]:
                    raise ValueError("离线图像硬质检未通过：" + "；".join(qc_res["issues"]))
            except ImportError:
                pass
            pixels = None
            if spec is not None and reference_png is None and style_name != "paper-3d-clean-base":
                try:
                    pixels = trim_white_margins(str(out_path))
                    print(f"[GPT Image] white margins trimmed: {pixels[0]}x{pixels[1]}")
                except ImportError:
                    pass
            if target_ratio is not None:
                try:
                    pixels = pad_to_aspect(str(out_path), target_ratio)
                    print(f"[GPT Image] padded to {target}: {pixels[0]}x{pixels[1]}")
                except ImportError:
                    print("[GPT Image] WARNING: PIL not available, target aspect not applied")
            audit = None
            if spec is not None:
                # 量色核对（第 4 版本篇、本机算、不花钱）：结果写在旁边的 .colour.json，看图核对命令行把它并进报告；退出码不变
                try:
                    audit = colour_audit(str(out_path), colours if reference_png is None else None,
                                         grammar=spec.get("grammar"))
                except Exception as exc:  # noqa: BLE001 - 量色失败不影响出图
                    audit = {"verdict": "SKIPPED", "reasons": [], "warnings": [f"量色没做成：{type(exc).__name__}"],
                             "metrics": {}}
                try:
                    # 带上量的那张图（裁好白边后的 PNG）的 sha256：看图核对认得出是不是这张的结果（R7）
                    digest = hashlib.sha256(out_path.read_bytes()).hexdigest()
                    audit_path.write_text(json.dumps(
                        {**audit, "grammar": spec.get("grammar"), "pin": (colours or {}).get("pin"),
                         "mood": (colours or {}).get("mood"), "image_sha256": digest}, ensure_ascii=False, indent=1),
                        encoding="utf-8")
                except OSError as exc:
                    print(f"[GPT Image] WARNING: colour audit write failed: {exc}")
                print(f"COLOUR_AUDIT: {audit['verdict']}"
                      + (" " + "；".join(audit["reasons"]) if audit["reasons"] else "")
                      + (" | 提醒：" + "；".join(audit["warnings"]) if audit["warnings"] else ""))

            # 转 PDF
            pdf_path = _png_to_pdf(str(out_path))
            print(f"[GPT Image] PDF saved: {pdf_path}")
            if spec is not None:
                _ledger(True, pixels=list(pixels) if pixels else None, colour_audit=audit)
            else:
                _ledger(True, pixels=list(pixels) if pixels else None)
            print(f"OK {pdf_path}")
            sys.exit(0)

        except EditsUnavailable as e:
            # 没有发出请求、或带图请求被明确拒（没计价）：调用方应直接采用程序画的底稿（线框重绘才会走到这里）。
            _ledger(False, error=str(e))
            print(f"EDITS_UNAVAILABLE: {e}")
            sys.exit(3)
        except Exception as e:
            last_error = str(e)
            _ledger(False, error=last_error[:300])
            print(f"[GPT Image] Attempt {attempt} failed: {last_error}")
            if attempt < args.max_retries:
                import time
                wait = 3 * attempt  # 3s, 6s, 9s
                print(f"[GPT Image] Retrying in {wait}s ...")
                time.sleep(wait)

    # 所有重试都失败
    print(f"FAILED after {args.max_retries} attempts: {last_error}")
    sys.exit(1)


if __name__ == "__main__":
    main()

"""Local Python authoring. No command, script path or callback is executed by MCP.

Each artist receives a fresh plates.Sheet and a copy of the consulted table.
Use studio.accept only after viewing the actual proofs. The original script
remains under the author's control and is checked again at approval and reuse.
"""
from __future__ import annotations

from copy import deepcopy
from pathlib import Path
import math

from . import studio, visual, figure_variants, gallery
from .execution_checks import local


def draw(workspace, request, *, script, designs):
    """Render exactly the approved original designs, in insertion order.

    designs maps a specific design label to a local function(sheet, frame).
    The function sets sheet.canvas(height_mm) and records numeric readouts
    in sheet.facts. The return value is a studio proof, not an approval.
    """
    ws = Path(workspace).resolve(strict=True)
    p = deepcopy(request)
    name = p["figure"]
    if not figure_variants.is_valid_figure_stem(name):
        raise ValueError("请使用无后缀安全图名。")
    rel = Path(script).absolute().relative_to(ws).as_posix()
    path = local(ws, rel)
    if path.suffix.lower() != ".py" or not path.is_file():
        raise ValueError("请指向工作区中的实际绘图脚本。")
    if not isinstance(designs, dict) or not designs or not all(callable(f) for f in designs.values()):
        raise ValueError("designs 使用图型名称到本地绘图函数的映射。")
    if len(set(map(id, designs.values()))) != len(designs):
        raise ValueError("不同图型需各有绘图函数。")
    for label in designs:
        visual._text(label, "design")
        if label in ("auto", "custom", "table") or label in gallery.DESIGNS:
            raise ValueError("原创图型请用准确的新名称。内置图型使用 render。")
    if p.get("choices", list(designs)) != list(designs):
        raise ValueError("图型或顺序与要求不同。")
    argument = p.get("argument")
    if not isinstance(argument, dict) or set(argument) != {"contrast", "construction", "falsifier"}:
        raise ValueError("argument 需说明替代方案的损失 contrast、变量到几何的推导 construction 和反例 falsifier。")
    notes = {visual._text(v, k).strip() for k, v in argument.items()}
    if len(notes) < 3 or min(map(len, notes)) < 6:
        raise ValueError("请分别写明设计取舍、推导和反例。")
    p["choices"] = list(designs)
    with studio.LOCK:
        return studio._render(ws, p, name, artists=designs, script=rel)


def _number(value):
    if isinstance(value, (list, dict)):
        return any(_number(v) for v in (value.values() if isinstance(value, dict) else value))
    return type(value) in (int, float) and math.isfinite(value)


def paint(artist, frame, brief, theme, *, studies=()):
    from .plates import Sheet

    sheet = Sheet(deepcopy(brief), deepcopy(theme))
    # Bind the actual consult to the artist, never evidence supplied by a caller.
    sheet.studies = {v["id"]: deepcopy(v) for v in studies if v["status"] == "descriptive"}
    artist(sheet, frame.copy(deep=True))
    if not isinstance(sheet.facts, dict) or not _number(sheet.facts):
        raise ValueError("sheet.facts 应包含据实计算、可从图中核对的定量结果。")
    info = dict(facts=sheet.facts, caption_notes=sheet.notes)
    studio._digest(info)  # JSON must round trip, without NaN.
    fig = sheet.fig
    axes = [a for a in fig.axes if a.get_visible() and a.has_data() and a.get_label() != "<colorbar>"]
    if not axes or (theme["single"] and len(axes) != 1):
        raise ValueError("实际数据面板为空，或不符合用户的单面板要求。")
    if brief.get("x_scale") == "log" and not any(a.get_xscale() == "log" for a in axes):
        raise ValueError("请落实已确认的对数横轴。")
    if abs(fig.get_figwidth() * 25.4 - theme["width_mm"]) > 0.05:
        raise ValueError("请按已确认的实际栏宽设计。")
    return fig, info

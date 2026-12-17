"""Read-only figure decisions before intake and before rendering a named result.

A reference image yields suggestions only. It is never sent to a remote model,
copied into a workspace, or used as evidence for the user's numerical results.
"""
from __future__ import annotations

import importlib.util
import itertools
import math
import re
from functools import lru_cache
from pathlib import Path
from typing import Any

from . import gallery, paths


# Group IDs live in the recipe catalogue. These are ordered starting points,
# not instructions to render every recommendation.
PROFILE_GROUPS = {
    "time_series": ("line", "prediction", "spacetime"),
    "distribution": ("raincloud", "violin", "box", "beeswarm"),
    "optimization": ("pareto_front", "parallel", "convergence"),
    "spatial": ("layer_map", "china_map", "world_map", "spatial_dot"),
    "field": ("heatmap", "surface", "spacetime"),
    "pde": ("spacetime", "heatmap", "surface"),
    "matrix": ("heatmap", "corr", "cluster_heatmap"),
    "explanation": ("importance", "pdp"),
    "sensitivity": ("sensitivity", "surface"),
    "classification": ("roc", "confusion", "calibration"),
}
PALETTE_TAGS = {
    "nature": ("nature", "npg"),
    "science": ("science",),
    "cell": (),
    "colorblind": ("colorblind", "okabe_ito", "tol_muted", "tol_vibrant"),
    "monochrome": (),
    "muted": ("morandi", "tol_muted", "nord", "pastel", "sage_rose"),
    "high_contrast": ("vivid_bold", "tol_vibrant", "okabe_ito", "tableau"),
}
_NUMERIC = {"type": "integer", "minimum": 1}
_TEXT = {"type": "string", "minLength": 1}
_CHARTS = {"type": "array", "minItems": 1, "uniqueItems": True, "items": _TEXT}
_HEX = {"type": "string", "pattern": "^#[0-9a-fA-F]{6}$"}
_FLAGS = ("irregular_time", "has_intervals", "includes_infeasible", "uses_rates",
          "causal_design", "ranges_justified", "has_probabilities")
PROFILE_SCHEMA = {
    "type": "object", "required": ["kind"], "additionalProperties": False,
    "properties": {
        "kind": {"type": "string", "enum": list(PROFILE_GROUPS)},
        "min_group_n": _NUMERIC, "sample_size": _NUMERIC, "objectives": _NUMERIC,
        "minority_fraction": {"type": "number", "minimum": 0, "maximum": 0.5},
        "coordinate_system": _TEXT,
        **{key: {"type": "boolean"} for key in _FLAGS},
    },
}
_FIGURE_FIELDS = {
    "variants": _NUMERIC, "types": _CHARTS, "series_count": _NUMERIC,
    "data_source": _TEXT, "purpose": _TEXT, "paper_location": _TEXT,
    "data_profile": PROFILE_SCHEMA,
}
FIGURES_SCHEMA = {
    "type": "object",
    "description": "Map each suffix-free figure name to its total different chart types, default 1.",
    "additionalProperties": {"type": "object", "additionalProperties": False, "properties": _FIGURE_FIELDS},
}
INSPECT_SCHEMA = {
    "type": "object", "additionalProperties": False,
    "properties": {
        "reference_image": {"type": "string", "description": "User-selected local PNG, JPEG or WebP file."},
        "palette": {"type": "string", "description": "A fixed palette ID or CNS alias."},
        "colors": {"type": "array", "minItems": 1, "items": _HEX},
        "background": _HEX, "series_count": _NUMERIC, "chart_types": _CHARTS,
        "data_profile": PROFILE_SCHEMA, "category": {"type": "string", "enum": list(PALETTE_TAGS)},
    },
}


def _positive(value: Any, key: str) -> int:
    if type(value) is not int or value < 1:
        raise ValueError(f"{key} 必须是正整数。")
    return value


def _text(value: Any, key: str) -> str:
    from . import intake

    if (not isinstance(value, str) or not value.strip() or re.search(r"[\x00-\x1f]", value)
            or intake._SECRET_VALUE_RE.search(value)):
        raise ValueError(f"{key} 需要无凭据的单行内容。")
    return value.strip()


def _profile(raw: Any) -> dict:
    if not isinstance(raw, dict) or set(raw) - PROFILE_SCHEMA["properties"].keys():
        raise ValueError("请按 data_profile 的可选字段提供数据结构。")
    if not isinstance(raw.get("kind"), str) or raw["kind"] not in PROFILE_GROUPS:
        raise ValueError(f"data_profile.kind 可选 {', '.join(PROFILE_GROUPS)}。")
    for key, value in raw.items():
        if key in _FLAGS and type(value) is not bool:
            raise ValueError(f"data_profile.{key} 只能为布尔值。")
        if key in ("min_group_n", "sample_size", "objectives"):
            _positive(value, key)
        if key == "coordinate_system":
            _text(value, key)
        if key == "minority_fraction" and (type(value) not in (float, int) or not 0 <= value <= 0.5):
            raise ValueError("minority_fraction 必须在 0 到 0.5 之间。")
    if raw.get("min_group_n", 1) > raw.get("sample_size", math.inf):
        raise ValueError("最小组样本量不能超过总样本量。")
    return dict(raw)


def normalize_figures(value: Any) -> dict[str, dict]:
    """Validate each count and its chart labels without allocating N candidates."""
    from . import intake

    if not isinstance(value, dict):
        raise ValueError("figures 必须是以无后缀图名为键的对象。")
    stems, error = intake.normalize_variant_targets(list(value))
    if error:
        raise ValueError(error)
    result = {}
    for name in stems:
        if name not in value or re.fullmatch(r"(?i:con|prn|aux|nul|com[1-9]|lpt[1-9])", name):
            raise ValueError("图名不能含首尾空格或使用系统保留名。")
        entry = value[name]
        if not isinstance(entry, dict) or set(entry) - _FIGURE_FIELDS.keys():
            raise ValueError(f"figures.{name} 只接受 {', '.join(_FIGURE_FIELDS)}。")
        count = _positive(entry.get("variants", 1), f"figures.{name}.variants")
        types, error = intake.normalize_figure_types(entry.get("types", ["auto"]), count)
        if error or (types != ["auto"] and len(types) != count):
            raise ValueError(f"figures.{name}.types 必须与 variants 匹配且各不相同，也可使用 ['auto']。")
        resolved = {"variants": count, "types": types}
        for key in ("data_source", "purpose", "paper_location"):
            if key in entry:
                resolved[key] = _text(entry[key], key)
        if "data_profile" in entry:
            resolved["data_profile"] = _profile(entry["data_profile"])
        if "series_count" in entry:
            resolved["series_count"] = _positive(entry["series_count"], "series_count")
        result[name] = resolved
    return result


def validate_figure_plan(answers: dict) -> dict[str, dict]:
    from . import assets

    if _positive(answers.get("default_variants", 1), "default_variants") != 1:
        raise ValueError("未指定的图仅生成定稿，default_variants 固定为 1。")
    figures = normalize_figures(answers.get("figures", {}))
    if not figures:
        return {}
    if (_positive(answers.get("figure_variants", 1), "figure_variants") != 1
            or answers.get("variant_targets", []) != [] or answers.get("figure_types", ["auto"]) != ["auto"]):
        raise ValueError("逐图 figures 与全局多图型配置冲突。请在各图内填写 variants 和 types。")
    groups = answers.get("figure_groups", [])
    goals = answers.get("figure_purposes", [])
    pins = answers.get("figure_recipes", [])
    single = answers.get("figure_layout") == "single_panel_only"
    if groups or goals or pins or single:
        allowed = {key for key, row in gallery.by_id("recipes").items()
                   if (not groups or row["group"] in groups) and (not goals or row["fit"] in goals)
                   and (not pins or key in pins) and not (single and assets.recipe_requires_multipanel(row))}
        for name, entry in figures.items():
            for label in entry["types"]:
                ids = gallery.recipe_ids_for_label(label)
                if ids is not None and ids.isdisjoint(allowed):
                    raise ValueError(f"{name} 的 {label} 与当前图型组、用途、配方或面板限制冲突。")
    return figures


def _suitability(profile: dict, labels: list[str]) -> dict:
    kind = profile["kind"]
    groups = list(PROFILE_GROUPS[kind])
    notes = []
    if kind == "time_series":
        if profile.get("irregular_time") is not False:
            notes.append("先核实采样间隔。若时间不等距，按实际日期定位并标记断点。")
        if profile.get("has_intervals") is not True:
            groups.remove("prediction")
            notes.append("确认存在上下界列后再绘制置信带，缺少区间时先画观测折线。")
    elif kind == "distribution":
        minimum = profile.get("min_group_n", profile.get("sample_size"))
        if minimum is None or minimum < 10:
            groups = ["beeswarm", "box"]
            notes.append("各组样本量未核实或不足 10。小样本优先显示原始点，谨慎使用平滑密度。")
    elif kind == "optimization":
        if profile.get("objectives") == 1:
            groups = ["convergence"]
            notes.append("单目标无法展示目标间权衡，建议展示收敛过程。")
        if profile.get("includes_infeasible") is not False:
            notes.append("单独标出不可行解，只在可行解中判断帕累托前沿。")
    elif kind in ("field", "pde"):
        notes.append("标明物理坐标、时间、单位和网格间距。非均匀网格按实际坐标绘制，分面比较统一色标。")
    elif kind == "matrix":
        notes.append("核对行列含义、排序和缺测位置。含正负值且有明确零点时可用以零为中心的发散色标。")
    elif kind == "spatial":
        if not profile.get("coordinate_system"):
            notes.append("叠加空间图层前确认各层坐标系。")
        if profile.get("uses_rates") is not True:
            groups = ["spatial_dot"]
            notes.append("总量用点或比例符号，分级设色需确认归一化分母以减少面积误导。")
    elif kind == "explanation" and profile.get("causal_design") is not True:
        notes.append("特征重要性与部分依赖图表示模型关联，不能单独支持因果推断。")
    elif kind == "sensitivity" and profile.get("ranges_justified") is not True:
        notes.append("先记录参数范围、单位及上下限依据，再解释灵敏度和响应曲面。")
    elif kind == "classification":
        if profile.get("minority_fraction", 0.0) < 0.1:
            notes.append("检查类别不平衡，报告各类召回率和精确率，补充 PR 曲线或混淆矩阵。")
        if profile.get("has_probabilities") is not True:
            groups = ["confusion"]
            notes.append("仅有硬标签时展示混淆矩阵。ROC 需要连续评分，校准曲线需要预测概率。")
    records = gallery.by_id("recipes")
    for label in labels:
        if label == "auto":
            continue
        ids = gallery.recipe_ids_for_label(label)
        if not ids:
            notes.append(f"请人工核对 {label} 的数据字段和表达目的，目录中没有精确匹配。")
        elif not any(records[k]["group"] in groups for k in ids):
            notes.append(f"请核对 {label} 是否适合当前数据结构，保留原选择并提示用户确认。")
    return {"kind": kind, "recommended_groups": groups, "warnings": notes}


@lru_cache(maxsize=1)
def _audit_module():
    path = paths.VENDOR_SCRIPTS_DIR / "palette_audit.py"
    spec = importlib.util.spec_from_file_location("_mathagent_palette_audit", path)
    if not spec or not spec.loader:
        raise ImportError(f"Cannot load {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# Linear RGB projections for the three dichromacy endpoints (Machado et al.,
# 2009). Thresholding the resulting distance is a screen, not a certification.
_CVD = {
    "protanopia": ((.152286, 1.052583, -.204868), (.114503, .786281, .099216), (-.003882, -.048116, 1.051998)),
    "deuteranopia": ((.367322, .860646, -.227968), (.280085, .672501, .047413), (-.011820, .042940, .968881)),
    "tritanopia": ((1.255528, -.076749, -.178779), (-.078411, .930809, .147602), (.004733, .691367, .303900)),
}


def _simulate(rgb: list[int], matrix: tuple) -> tuple:
    channels = [_audit_module()._linear_channel(v) for v in rgb]
    return tuple(min(1., max(0., sum(a * b for a, b in zip(row, channels)))) for row in matrix)


def _palette_check(colors: list, background: str, series_count: int | None) -> dict:
    if not colors or not all(isinstance(c, str) and re.fullmatch(_HEX["pattern"], c) for c in [*colors, background]):
        raise ValueError("配色和背景只接受 #RRGGBB 格式。")
    module = _audit_module()
    report = module.audit_palette(colors[:min(32, series_count or len(colors))], background=background)
    records = report["palette"]["colors"]
    alerts = []
    if series_count and series_count > len(colors):
        alerts.append("数据系列超过色板长度，请增加线型、标记或分面以避免重复颜色。")
    if len(records) < min(len(colors), series_count or len(colors)):
        alerts.append("本次仅检查前 32 种实际用色，其余颜色需要分批核对。")
    weak = [r for r in records if r["background_screen"] == "review"]
    close = [pair for pair in report["pairs"] if pair["grayscale_screen"] == "review"]
    if weak:
        alerts.append("对背景对比度低于 3 的颜色有 " + "、".join(r["hex"] for r in weak) + "。建议改深浅或加轮廓。")
    if close:
        alerts.append(f"{len(close)} 对颜色的灰度明度差低于 10。可添加不同的纹理、点型或直接标注。")
    risky = []
    for name, matrix in _CVD.items():
        transformed = [_simulate(r["rgb"], matrix) for r in records]
        for a, b in itertools.combinations(range(len(records)), 2):
            distance = math.dist(transformed[a], transformed[b])
            if distance < .10:
                risky.append({"mode": name, "colors": [records[a]["hex"], records[b]["hex"]], "distance": round(distance, 4)})
    if risky:
        alerts.append(f"色觉模拟中发现 {len(risky)} 处潜在混淆。建议同时使用形状和文字区分。")
    return {
        "background": report["background"], "checked_colors": len(records),
        "contrast": {"minimum": 3, "review": weak},
        "grayscale": {"minimum_delta_lstar": 10, "review_count": len(close), "review": close[:16]},
        "color_vision": {"method": "线性 RGB 三类色觉投影的距离初筛，不能保证所有人均可区分。",
                         "threshold": .10, "review_count": len(risky), "review": risky[:16]},
        "warnings": alerts, "alternatives": ["okabe_ito", "tol_muted", "colorblind"] if alerts else [],
    }


def _image_suggestion(location: str, background: str) -> dict:
    from PIL import Image, ImageOps

    raw = str(location)
    if "://" in raw or raw.replace("\\", "/").startswith("//") or "\x00" in raw:
        raise ValueError("参考图只接受本机文件路径。")
    path = Path(raw).expanduser()
    if not path.is_file() or path.stat().st_size > 32 * 1024 * 1024:
        raise ValueError("请选择不超过 32 MiB 的本地 PNG、JPEG 或 WebP 参考图。")
    try:
        image = Image.open(path, formats=["PNG", "JPEG", "WEBP"])
    except Image.DecompressionBombError:
        raise ValueError("参考图过大，请减小图像尺寸。") from None
    with image as original:
        if original.width * original.height > 40_000_000:
            raise ValueError("参考图过大，请提供不超过 4000 万像素的版本。")
        original.thumbnail((480, 480))
        rgba = ImageOps.exif_transpose(original).convert("RGBA")
        rgb = Image.new("RGB", rgba.size, background)
        rgb.paste(rgba, mask=rgba.getchannel("A"))
    audit = _audit_module()
    quantized = rgb.quantize(colors=24).convert("RGB")
    by_count = sorted(quantized.getcolors(24), reverse=True)
    colors = []
    for n, color in by_count:
        if n < rgb.width * rgb.height * .0005 or min(color) > 235:
            continue
        if any(math.dist(color, previous) < 40 for previous in colors):
            continue
        colors.append(color)
    chromatic = [c for c in colors if max(c) - min(c) > 30]
    swatches = [audit.canonical_hex(c) for c in (chromatic if len(chromatic) >= 2 else colors)[:8]]
    gray = rgb.convert("L")

    def rules(image):
        # Number of prominent, nearly continuous rules, ignoring line thickness.
        count, prev = 0, False
        buf = image.tobytes()
        for i in range(0, len(buf), image.width):
            muted = sum(1 for b in buf[i:i + image.width] if 120 <= b < 249)
            active = muted > .5 * image.width
            count += int(active and not prev)
            prev = active
        return count

    xlines, ylines = rules(gray), rules(gray.transpose(Image.Transpose.TRANSPOSE))
    family = ("framed_journal" if xlines >= 3 and ylines >= 3 else
              "soft_grid" if xlines >= 3 else "clean_open")
    return {"figure_style": "academic", "figure_style_family": family, "colors": swatches,
            "horizontal_rules": xlines, "vertical_rules": ylines,
            "note": "根据主色与长线条估计网格和版式。请用户核对后应用，不能据此推断字体或期刊规范。"}


def inspect_visual(*, reference_image: str = "", palette: str = "", colors: list[str] | None = None,
                   background: str = "#FFFFFF", data_profile: dict | None = None,
                   chart_types: list[str] | None = None, category: str = "",
                   series_count: int | None = None) -> dict:
    """Generate read-only, explainable visual choices. Never change confirmed settings."""
    from . import intake

    result = {"ok": True, "warnings": [], "selection": {}}
    try:
        if not isinstance(background, str) or not re.fullmatch(_HEX["pattern"], background):
            raise ValueError("background 应为 #RRGGBB。")
        if series_count is not None:
            _positive(series_count, "series_count")
        if not isinstance(category, str) or (category and category not in PALETTE_TAGS):
            raise ValueError(f"category 可选 {', '.join(PALETTE_TAGS)}。")
        if not isinstance(palette, str) or (palette and colors is not None):
            raise ValueError("请提供固定色板名称或自定义色值，两者只选一项。")
        if colors is not None and not isinstance(colors, list):
            raise ValueError("colors 需要色值列表。")
        if chart_types is not None:
            chart_types, error = intake.normalize_figure_types(chart_types)
            if error:
                raise ValueError(error)
        if data_profile is not None:
            suitability = _suitability(_profile(data_profile), chart_types or [])
            result["suitability"] = suitability
            result["warnings"].extend(suitability["warnings"])
        if category:
            choices = list(PALETTE_TAGS[category])
            if category in ("nature", "science", "cell"):
                choices += [pid for pid in gallery.renderer().CNS_PALETTES if pid.startswith(f"cns_{category}_")]
            result["palette_options"] = choices
            if category == "monochrome" and not palette and colors is None and not reference_image:
                colors = ["#151515", "#414141", "#696969", "#919191"]
        if reference_image:
            suggestion = _image_suggestion(reference_image, background)
            result["reference"] = suggestion
            result["selection"].update(figure_style="academic", figure_style_family=suggestion["figure_style_family"])
            if not palette and colors is None:
                colors = suggestion["colors"] or None
                if not colors or len(colors) < 2:
                    result["warnings"].append("参考图未检测到两个可分辨的颜色，请手选色板。")
        if palette:
            renderer = gallery.renderer()
            pid = palette if palette in renderer.PALETTES else renderer.resolve_cns_palette_id(palette)
            if pid not in renderer.PALETTES:
                raise ValueError("请选择固定色板或提供自定义颜色。")
            result["selection"]["figure_palette"] = pid
            colors = list(renderer.PALETTES[pid])
        if colors is not None:
            report = _palette_check(colors, background, series_count)
            result["palette_audit"] = report
            result["warnings"].extend(report["warnings"])
            if not palette and len({c.upper() for c in colors}) == len(colors) >= 2:
                result["selection"].update(figure_palette="custom", figure_colors=list(colors))
    except (ImportError, OSError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}
    return result

"""Read-only selectors shared by the startup questionnaire, CLI and MCP.

Small menus come directly from the renderer and bundled indexes. Large sets
use stable IDs and paging so no host has to accept a 15,000-value tool schema.
No workspace, temporary files or network calls are needed to browse.
"""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any

from . import assets, paths


DESIGNS = {
    "seasonality": "周期距平与峰值窗口", "joint": "联合分布与局部结构",
    "calibration": "预测误差与条件分布", "frontier": "非支配解与同条件离散",
    "paired": "个体轨迹与配对差", "trajectory": "时间变化与相邻增量",
    "interval": "区间与估计精度", "distribution": "原始点与经验分布",
    "matrix": "相关结构与成对样本数",
}

STYLE_LABELS = {
    "clean_open": "简洁开放 · 左下轴线，无网格",
    "soft_grid": "柔和网格 · 横向虚线辅助读数",
    "framed_journal": "传统期刊 · 四边框、内向刻度、浅网格",
    "minimal_bare": "极简留白 · 淡化轴线，去除柱体描边",
    "bold_edge": "强化轮廓 · 粗线条和较大标记",
    "crisp_dark": "深色轴框 · 白底、深色四边框",
}
DIMENSIONS = {
    "frame": ("边框", "开放、四边框"),
    "grid": ("网格", "关闭、水平、完整"),
    "lw": ("线宽", "细、中、粗"),
    "font": ("字号", "小、中、大"),
    "legend": ("图例", "无框、有框"),
    "bg": ("背景", "白色、浅灰"),
}
LOOKS = {
    "rich": "丰满插画", "clean": "简洁线稿", "journal": "期刊扁平",
    "inkline": "线描点彩", "flatshape": "块面剪影", "technical": "工程线图",
}
LOOK_NOTES = {
    "rich": "通过实物、数据和公式展示方法，强调主线与输出。",
    "clean": "细线和留白为主，颜色集中在主线或焦点。",
    "journal": "期刊式扁平排版，突出模块分组和清晰标注。",
    "inkline": "线描刻画轮廓，局部点彩表现重点。",
    "flatshape": "用简洁色块和剪影表现对象、区域和层级。",
    "technical": "用工程线条表现部件、连接和结构关系。",
}
DOMAIN_LABELS = {"auto": "按题材匹配", "ai": "AI 顶会图例", "cns": "CNS 跨学科参考"}
SECTIONS = {
    "designs": ("figures", "研究设计与合成样图"),
    "styles": ("figure_style", "数据图版式"),
    "custom": ("figure_style_custom", "自定义版式"),
    "palettes": ("figure_palette", "数据图固定色板"),
    "publishers": ("journal_profile", "出版方与栏宽"),
    "purposes": ("figure_purposes", "数据表达目的"),
    "groups": ("figure_groups", "图型组"),
    "recipes": ("figure_recipes", "绘图配方与缩略图"),
    "templates": ("diagram_templates", "图示模板与样图"),
    "diagram_palettes": ("diagram_palette", "图示模板配色"),
    "illustrations": ("illustration_style", "插画表现方式"),
    "ai": ("reference_ids", "AI 顶会构图参考"),
    "cns": ("reference_ids", "CNS 论文与图注索引"),
}
INDEX = {
    "recipes": paths.RECIPE_GALLERY_DIR / "index.json",
    "templates": paths.FIGURE_GALLERY_DIR / "index.json",
    "publishers": paths.PUBLISHER_PROFILES_FILE,
    "ai": paths.REF_GALLERY_DIR / "index.json",
    "cns": paths.CNS_GALLERY_DIR / "cns_index.json",
}
SHEETS = paths.ASSETS_DIR / "gallery_guides"


@lru_cache(maxsize=None)
def index(section: str) -> dict:
    path = INDEX[section]
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}


@lru_cache(maxsize=None)
def by_id(section: str) -> dict[str, dict]:
    src, field = {"groups": ("recipes", "groups"), "templates": ("templates", "templates")}.get(
        section, (section, "items"))
    key = "recipe" if src == "recipes" and field == "items" else "id"
    return {row[key]: row for row in index(src).get(field, [])}


@lru_cache(maxsize=1)
def _label_index() -> dict[str, frozenset[str]]:
    """Map chart names to their recipes. A group name takes precedence over one example."""
    recipes: dict[str, set[str]] = {}
    groups: dict[str, set[str]] = {}
    for key, meta in by_id("recipes").items():
        for term in (key, meta["name"], meta["en"]):
            if term:
                recipes.setdefault(term.casefold(), set()).add(key)
        groups.setdefault(meta["group"], set()).add(key)
    for key, meta in by_id("groups").items():
        for term in (key, meta["name"], meta["name"].removesuffix("图")):
            recipes[term.casefold()] = groups.get(key, set())
    recipes["热力图"] = groups.get("heatmap", set())
    interval = {r for r in groups.get("prediction", ()) if "置信带" in by_id("recipes")[r]["name"]}
    for term in ("预测区间折线图", "带置信区间的折线图", "置信带折线图", "forecast interval plot"):
        if interval:
            recipes[term] = interval
    return {term: frozenset(keys) for term, keys in recipes.items()}


def recipe_ids_for_label(label: str) -> frozenset[str] | None:
    """Unknown free-form requests stay eligible for keyword search or custom plotting."""
    return _label_index().get(label.strip().casefold())


def renderer():
    return assets._plot_defaults()


def style_dimensions(engine: str | None = None) -> dict[str, list[str]]:
    return {key: list(values) for key, values in renderer()._STYLE_CUSTOM_DIMS.items()
            if engine != "nature" or key in ("grid", "lw")}


def publisher_choices() -> dict[str, str]:
    return {f"{key}_{slot.replace('-', '_')}": f"{data['label']} · {slot} · {width:g} mm"
            for key, data in index("publishers").get("profiles", {}).items()
            for slot, width in data["widths_mm"].items()}


def diagram_palettes() -> dict[str, str]:
    return {row["id"]: row["name"] for row in index("templates").get("palettes", [])}


def palette_labels() -> dict[str, str]:
    labels = {}
    for key in renderer().PALETTES:
        info = renderer().CNS_PALETTES.get(key)
        if info:
            parts = [info.get(field) for field in ("journal", "year", "discipline", "figure_type")]
            labels[key] = "CNS · " + " · ".join(str(v) for v in parts if v)
        else:
            labels[key] = key.replace("_", " ").title()
    return labels


def _catalogue(section: str, palette: str):
    """Yield metadata only, resolving filenames exclusively from trusted gallery entries."""
    if section == "designs":
        for key, name in DESIGNS.items():
            yield {"id":key,"name":name,"thumb_path":str(SHEETS / "designs" / f"{key}.png"),
                   "note":"仅为合成样图。先核实目标、尺度和变量，再选择是否用于当前数据。"}
    elif section == "styles":
        for key in renderer().STYLE_FAMILIES:
            yield {"id": key, "name": STYLE_LABELS.get(key, key), "figure_style": "academic",
                   "figure_style_family": key}
        yield {"id": "nature", "name": "Nature 极简 · 独立排版引擎", "figure_style": "nature",
               "figure_style_family": "auto"}
    elif section == "custom":
        for key, values in style_dimensions().items():
            title, detail = DIMENSIONS.get(key, (key, ""))
            yield {"id": key, "name": title, "choices": values, "labels": detail,
                   "nature_supported": key in ("grid", "lw")}
    elif section == "palettes":
        for key, name in palette_labels().items():
            yield {"id": key, "name": name, "category": "cns" if key in renderer().CNS_PALETTES else "builtin",
                   "colors": list(renderer().PALETTES[key])}
    elif section == "publishers":
        for key, name in publisher_choices().items():
            pub, slot = key.split("_", 1)
            spec = index("publishers")["profiles"][pub]
            yield {"id": key, "name": name, "category": pub,
                   "width_mm": spec["widths_mm"][slot.replace("_", "-")],
                   "raster_dpi": spec.get("raster_dpi"), "formats": spec.get("formats")}
    elif section == "purposes":
        for goal in index("recipes").get("fits", []):
            yield {"id": goal, "name": goal, "fit": goal}
    elif section == "groups":
        goals: dict[str, set[str]] = {}
        for rec in by_id("recipes").values():
            goals.setdefault(rec["group"], set()).add(rec["fit"])
        for key, group in by_id("groups").items():
            yield {"id": key, "name": group["name"], "fit": group["fit"],
                   "purposes": sorted(goals.get(key, [])), "variants": group["variants"]}
    elif section == "recipes":
        for key, row in by_id("recipes").items():
            slug = key.replace(" #", "-")
            yield {"id": key, **assets.recipe_example_info(key),
                   **{k: row[k] for k in ("name", "en", "fit", "group", "category", "category_name", "when", "needs")},
                   "selection": row.get("selection", "unreviewed"), "caution": row.get("caution", ""),
                   "thumb_path": str(paths.RECIPE_GALLERY_DIR / "thumb" / f"{slug}.webp")}
    elif section == "templates":
        for key, row in by_id("templates").items():
            yield {"id": key, **{k: row[k] for k in ("name", "category", "use", "engines", "scenes", "keywords")},
                   "palette": palette, "thumb_path": str(paths.FIGURE_GALLERY_DIR / key / f"{palette}.png")}
    elif section in ("diagram_palettes", "illustrations"):
        records = index("templates").get("palettes" if section == "diagram_palettes" else "image_styles", [])
        labels = diagram_palettes() if section == "diagram_palettes" else LOOKS
        for key, label in labels.items():
            row = next((v for v in records if v["id"] == key), {})
            item = {"id": key, "name": label, "note": LOOK_NOTES.get(key, row.get("note", ""))}
            if section == "illustrations":
                references = [record for row in by_id("templates").values()
                              for record in row.get("images", {}).values() if record["style"] == key]
                item["example_count"] = len(references)
                if references:
                    item["thumb_path"] = str(paths.FIGURE_GALLERY_DIR / references[0]["thumb"])
            if section == "diagram_palettes":
                item["thumb_path"] = str(paths.FIGURE_GALLERY_DIR / "overview-competition" / f"{key}.png")
            yield item
    elif section == "ai":
        for key, row in by_id("ai").items():
            yield {"id": key, "name": row["title"], "category": row["venue"], "fit": row["fit"],
                   "year": row["year"], "layout": row.get("layout"), "source": row["paper"],
                   "thumb_path": str(paths.REF_GALLERY_DIR / "thumb" / f"{key}.webp")}
    elif section == "cns":
        for key, row in by_id("cns").items():
            yield {"id": key, "name": row.get("t"), "category": row.get("disc"), "journal": row.get("j"),
                   "pattern": row.get("pat"), "year": row.get("y"), "cc_by": row.get("cc_by"),
                   "license": row.get("lic"), "doi": row.get("doi"), "caption": (row.get("cap") or "")[:250]}


def summary() -> list[dict[str, Any]]:
    """Load large reference indexes only on an explicit gallery request."""
    return [{"id": section, "field": field, "name": name,
             "total": len(by_id(section)) if section in ("ai", "cns", "recipes", "groups", "templates")
             else sum(1 for _ in _catalogue(section, "ink"))}
            for section, (field, name) in SECTIONS.items()]


def category_menu(section: str) -> list[dict[str, Any]]:
    """Expose filter names without requiring a client to walk every page."""
    names = {}
    if section == "templates":
        names = {c["id"]: c["name"] for c in index(section)["categories"]}
    elif section == "recipes":
        names = {r["category"]: r["category_name"] for r in by_id(section).values()}
    if not names:
        return []
    counts = dict.fromkeys(names, 0)
    for row in by_id(section).values():
        counts[row["category"]] += 1
    return [{"id": key, "name": name, "total": counts[key]} for key, name in names.items()]


def browse(section: str = "overview", *, query: str = "", fit: str = "", group: str = "", engine: str = "",
           category: str = "", palette: str = "ink", offset: int = 0, limit: int = 20) -> dict[str, Any]:
    """Browse one offline catalogue with stable one-based numbers and zero-based paging."""
    if section not in ("overview", *SECTIONS):
        return {"ok": False, "error": f"Unknown gallery section. Choose from {list(SECTIONS)}."}
    if type(limit) is not int or not 1 <= limit <= 100 or type(offset) is not int or offset < 0:
        return {"ok": False, "error": "Use offset >= 0 and 1 <= limit <= 100."}
    if not all(isinstance(x, str) for x in (query, fit, group, category, palette, engine)):
        return {"ok": False, "error": "Filters must be strings."}
    if engine and (section != "templates" or engine not in ("html", "drawio", "image")):
        return {"ok": False, "error": "Use engine=html, drawio or image only in the templates section."}
    if palette not in diagram_palettes():
        return {"ok": False, "error": "Choose a palette from diagram_palettes."}
    exact = query.strip().casefold()
    tokens = exact.split()
    if tokens and section in ("recipes", "groups", "templates", "ai", "cns"):
        exact_id = any(x.casefold() == exact for x in by_id(section))
    elif tokens and section != "overview":
        exact_id = any(r["id"].casefold() == exact for r in _catalogue(section, palette))
    else:
        exact_id = False
    page = []
    count = 0
    records = summary() if section == "overview" else _catalogue(section, palette)
    for n, row in enumerate(records, 1):
        if engine and engine not in row["engines"]:
            continue
        if category and category.casefold() != str(row.get("category", "")).casefold():
            continue
        if group and row.get("group", row["id"]) != group:
            continue
        if fit and fit not in row.get("purposes", [row.get("fit")]):
            continue
        if exact_id:
            if row["id"].casefold() != exact:
                continue
        elif tokens:
            haystack = " ".join(str(v) for k, v in row.items() if k != "thumb_path").casefold()
            if section == "cns":
                haystack += " " + (by_id("cns")[row["id"]].get("cap") or "").casefold()
            if not all(s in haystack for s in tokens):
                continue
        if offset <= count < offset + limit:
            if engine == "image":
                examples = assets._illustrations(by_id("templates")[row["id"]], "auto")
                row["illustration_examples"] = examples
                row["diagram_thumb_path"] = row.pop("thumb_path")
                if examples:
                    row["thumb_path"] = examples[0].get("thumb_path")
            page.append({"number": n, **row})
        count += 1
    result = {"ok": True, "section": section, "field": SECTIONS.get(section, (None,))[0], "items": page,
              "total": count, "offset": offset, "returned": len(page),
              "next_offset": offset + limit if offset + limit < count else None}
    if section in ("templates", "recipes"):
        result["categories"] = category_menu(section)
    if section == "recipes":
        result["ordering"] = "目录按固定编号浏览。选图请使用 plan_figure_pack 的 design_comparison 核对目的与数据要求。"
    if section == "ai":
        result.update({k: index("ai").get(k) for k in ("license", "license_note")})
    sheet_name = {"styles": "styles_v2.png", "palettes": "palettes_v2.png"}.get(section, f"{section}.png")
    sheet = SHEETS / sheet_name
    if section in ("styles", "palettes") and sheet.is_file():
        result["guide_path"] = str(sheet)
    return result

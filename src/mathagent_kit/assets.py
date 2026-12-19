"""Asset search & retrieval: 274 chart recipes, 188 diagram templates, 2535 AI refs, 13,048 CNS refs.

Includes bilingual math-modeling synonym expansion and weighted BM25-style ranking so queries
like 'SHAP 可解释性', 'Pareto 多目标', 'ARIMA 时序', or '生态 空间演化 多面板' recall
relevant recipes, diagram templates, and CNS journal references reliably offline.
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import math
import os
import re
import urllib.request
from functools import lru_cache
from pathlib import Path
from typing import Any

from . import config, paths, runtime

RECIPE_FILES = {
    "basic": "figure_recipes_basic.md",
    "advanced": "figure_recipes_advanced.md",
    "competition": "figure_recipes_competition.md",
    "empirical": "figure_recipes_empirical.md",
    "academic": "figure_recipes_academic.md",
    "journal": "figure_recipes_journal.md",
}

# Bilingual math-modeling & scientific visualization synonym clusters
_SYNONYM_GROUPS: tuple[tuple[str, ...], ...] = (
    ("heatmap", "热力图", "热图", "相关矩阵", "相关性", "corr", "correlation", "matrix"),
    ("radar", "雷达图", "蛛网图", "多维评价", "综合评价", "多指标"),
    ("violin", "小提琴", "分布", "雨云", "raincloud", "ridgeline", "山脊", "箱线", "boxplot", "kde", "核密度"),
    ("forest", "森林图", "回归系数", "系数", "置信区间", "ci", "coef", "did", "事件研究", "平行趋势", "因果"),
    ("pareto", "帕累托", "多目标", "前沿", "nsga", "权衡", "tradeoff"),
    ("sensitivity", "灵敏度", "敏感性", "龙卷风", "tornado", "鲁棒", "稳健"),
    ("convergence", "收敛", "迭代", "优化过程", "loss", "训练曲线", "适应度"),
    ("timeseries", "时序", "时间序列", "arima", "预测", "趋势", "折线", "line", "forecast", "扇形图"),
    ("shap", "可解释性", "特征重要性", "feature", "importance", "pdp", "ice", "机器学习", "ml"),
    ("sankey", "桑基图", "流向", "迁移", "转移", "chord", "和弦", "alluvial"),
    ("map", "地图", "地理", "空间", "省", "区域", "choropleth", "china", "world", "moran", "lisa"),
    ("network", "网络", "图论", "拓扑", "路径", "最短路", "graph", "tree", "树"),
    ("bar", "柱状", "条形", "堆叠", "棒棒糖", "lollipop", "哑铃", "dumbbell", "对比", "排名"),
    ("scatter", "散点", "回归拟合", "气泡", "bubble", "volcano", "火山", "pca", "umap", "聚类", "cluster"),
    ("roc", "auc", "混淆矩阵", "confusion", "分类", "pr曲线", "模型效果"),
    ("roadmap", "技术路线", "路线图", "总览", "overview", "总体思路", "研究思路"),
    ("pipeline", "流水线", "流程", "流程图", "flow", "架构", "architecture", "框架", "framework"),
    ("ablation", "消融", "对比实验", "benchmark", "baseline", "基线"),
    ("schedule", "调度", "排程", "甘特", "gantt", "swimmer", "时间窗"),
    ("ternary", "三元", "比例", "构成", "成分"),
    ("waterfall", "瀑布", "增量", "分解", "效应分解"),
    ("bio-med", "生物", "医学", "临床", "基因", "细胞", "生态", "疾病", "病理", "单细胞"),
    ("phys-eng", "物理", "工程", "力学", "流体", "量子", "控制", "电路", "光学", "声学"),
    ("energy-env", "能源", "环境", "气候", "碳排放", "气象", "海洋", "水文", "污染", "新能源"),
    ("mat-chem", "材料", "化学", "催化", "电池", "分子", "晶体", "聚合物"),
    ("ai-comp", "人工智能", "深度学习", "神经网络", "机器学习", "大模型", "算法", "计算"),
    ("inter-soc", "社会", "经济", "金融", "人口", "城市", "交通", "政策", "交叉"),
    ("multipanel", "多面板", "多子图", "组合图", "拼图"),
    ("spatial-system", "空间演化", "时空演化", "地理分布", "热图谱"),
    ("quantitative-benchmark", "定量评测", "性能对比", "基准评测", "统计对比"),
    ("mechanism", "机理", "机制", "通路", "原理示意", "动力学"),
)

_SYNONYM_MAP: dict[str, set[str]] = {}
for _grp in _SYNONYM_GROUPS:
    _norm = {t.lower() for t in _grp}
    for _tok in _norm:
        _SYNONYM_MAP.setdefault(_tok, set()).update(_norm)


def _load_json(path: Path) -> Any:
    if not path.is_file():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def _reference_policy(answers: dict[str, Any] | None) -> str | None:
    """Only confirmed projects can opt into downloads. Standalone tools keep their API."""
    if answers is None:
        return None
    if not answers:
        return "none"
    policy = answers.get("figure_reference", "offline_gallery")
    return policy if policy in ("offline_gallery", "cns_contact_sheet") else "none"


def _tokenize(query: str) -> list[str]:
    q = (query or "").strip().lower()
    if not q:
        return []
    parts = [p for p in re.split(r"[\s,，、;/|+]+", q) if p]
    return parts


def _expand_tokens(tokens: list[str]) -> tuple[list[str], set[str]]:
    """Return (primary_tokens, expanded_synonyms) for bilingual semantic recall."""
    expanded: set[str] = set()
    for tok in tokens:
        if tok in _SYNONYM_MAP:
            expanded.update(_SYNONYM_MAP[tok])
        else:
            for key, syns in _SYNONYM_MAP.items():
                if len(key) >= 2 and (key in tok or tok in key):
                    expanded.update(syns)
    expanded.difference_update(tokens)
    return tokens, expanded


def _score_weighted(tokens: list[str], weighted_fields: list[tuple[float, str]]) -> float:
    if not tokens:
        return 1.0
    primary, synonyms = _expand_tokens(tokens)
    score = 0.0
    for weight, raw in weighted_fields:
        text = (raw or "").lower()
        if not text:
            continue
        length_norm = 1.0 / (1.0 + 0.15 * math.log1p(max(0, len(text) - 24)))
        for tok in primary:
            if tok == text:
                score += weight * 4.0
            elif tok in text:
                score += weight * 2.2 * length_norm
        for syn in synonyms:
            if syn in text:
                score += weight * 0.85 * length_norm
    return round(score, 4)


def recipe_requires_multipanel(item: dict[str, Any]) -> bool:
    """Shared single-panel exclusion for the checklist and recommendations."""
    return item.get("multipanel") is True or item.get("group") in ("multi_panel", "pairplot") or bool(re.search(
        r"[多双二三四]面板|[双二三四]联|边际分布|边际图|分面|multi[- ]?panel|triplet|faceted",
        f"{item.get('name', '')} {item.get('en', '')}", re.I,
    ))


def search_recipes(
    query: str = "",
    *,
    category: str = "",
    fit: str = "",
    group: str = "",
    limit: int | None = 12,
    code_only: bool = False,
    workspace: Path | None = None,
) -> dict[str, Any]:
    """Search the 274 curated matplotlib/scientific chart recipes with bilingual semantic expansion."""
    data = _load_json(paths.RECIPE_GALLERY_DIR / "index.json")
    if not isinstance(data, dict):
        return {"error": f"recipe_gallery index not found at {paths.RECIPE_GALLERY_DIR}", "items": []}

    items = data.get("items", [])
    tokens = _tokenize(query)
    cat_low = category.strip().lower()
    fit_low = fit.strip().lower()
    group_low = group.strip().lower()
    if group_low:
        group_low = next((g["id"] for g in data["groups"] if g["name"].lower() == group_low), group_low)
    choices = config.project_choices(workspace) or {}
    selected = {key: pos for pos, key in enumerate(choices.get("figure_recipes", []))}
    groups = set(choices.get("figure_groups", []))
    purposes = set(choices.get("figure_purposes", []))
    single_panel = choices.get("figure_layout") == "single_panel_only"
    exact = query.strip().lower() if re.fullmatch(r"[A-Za-z]+ #\d+", query.strip()) else ""

    scored: list[tuple[float, bool, dict[str, Any]]] = []
    for item in items:
        key = item["recipe"]
        if (selected and key not in selected) or (exact and key.lower() != exact):
            continue
        if (groups and item["group"] not in groups) or (group_low and item["group"].lower() != group_low):
            continue
        if purposes and item["fit"] not in purposes:
            continue
        if single_panel and recipe_requires_multipanel(item):
            continue
        rec_cat = str(item.get("category", "")).lower()
        code_avail = rec_cat in RECIPE_FILES
        if code_only and not code_avail:
            continue
        if cat_low and rec_cat != cat_low:
            continue
        if fit_low and fit_low not in str(item.get("fit", "")).lower():
            continue
        weighted_fields = [
            (3.0, str(item.get("name", ""))),
            (2.8, str(item.get("en", ""))),
            (2.4, str(item.get("group", ""))),
            (2.0, str(item.get("recipe", ""))),
            (1.8, str(item.get("fit", ""))),
            (1.6, str(item.get("when", ""))),
            (1.2, str(item.get("needs", ""))),
            (1.2, str(item.get("category", ""))),
            (1.2, str(item.get("category_name", ""))),
        ]
        sc = _score_weighted(tokens, weighted_fields)
        if sc > 0:
            # Slight boost for runnable code availability so runnable recipes rank first
            scored.append((sc + (0.25 if code_avail else 0.0), code_avail, item))

    # A pin is a contract. Otherwise keep lexical relevance and use reviewed
    # examples to resolve ties, without the old alphabetical category bias.
    tier = {"representative": 0, "alternative": 1, "conditional": 2}
    scored.sort(key=lambda x: (selected.get(x[2]["recipe"], 0), -x[0], not x[1],
                               tier.get(x[2].get("selection"), 1)))
    if not selected and not exact and not group_low:
        # Give each equally relevant family a turn before showing near copies.
        from itertools import groupby
        ranked = []
        for _, bucket in groupby(scored, key=lambda x: x[0]):
            seen, first, more = set(), [], []
            for candidate in bucket:
                family = candidate[2]["group"]
                (more if family in seen else first).append(candidate)
                seen.add(family)
            # No query means discovery. A short first page should expose
            # different research goals and sources without favoring #1..#12.
            if not query.strip():
                goals, sources = {}, {}
                while first:
                    top = min(first, key=lambda x: (tier.get(x[2].get("selection"), 1),
                                                     goals.get(x[2]["fit"], 0),
                                                     sources.get(x[2]["category"], 0)))
                    ranked.append(top)
                    first.remove(top)
                    for counter, field in ((goals, "fit"), (sources, "category")):
                        key = top[2][field]
                        counter[key] = counter.get(key, 0) + 1
            ranked.extend(first)
            ranked.extend(more)
        scored = ranked
    out = []
    for sc, code_avail, item in scored[:max(1, limit) if limit is not None else None]:
        recipe_ref = str(item.get("recipe", ""))
        slug = recipe_ref.replace(" #", "-").replace("#", "-").replace(" ", "")
        thumb = paths.RECIPE_GALLERY_DIR / "thumb" / f"{slug}.webp"
        rec_cat = str(item.get("category", ""))
        rec_num = recipe_ref.split("#")[-1].strip() if "#" in recipe_ref else ""
        out.append({
            "recipe": recipe_ref,
            **recipe_example_info(recipe_ref),
            "category": rec_cat,
            "number": int(rec_num) if rec_num.isdigit() else rec_num,
            "name": item.get("name", ""),
            "en": item.get("en", ""),
            "group": item.get("group", ""),
            "fit": item.get("fit", ""),
            "when": item.get("when", ""),
            "needs": item.get("needs", ""),
            "selection": item.get("selection", "unreviewed"),
            "caution": item.get("caution", ""),
            "score": round(sc, 3),
            "code_available": code_avail,
            "thumb_path": str(thumb) if thumb.is_file() else None,
        })

    return {
        "total_matched": len(scored),
        "returned": len(out),
        "available_fits": data.get("fits", []),
        "code_categories": sorted(RECIPE_FILES.keys()),
        "items": out,
    }


@lru_cache(maxsize=1)
def _recipe_examples():
    """Find examples that differ only by demo seed and exported file name."""
    import ast
    from collections import defaultdict

    shared = defaultdict(list)
    for category, filename in RECIPE_FILES.items():
        source = paths.VENDOR_SCRIPTS_DIR / filename
        if not source.is_file():
            continue
        for block in re.split(r"(?m)(?=^##\s+\d+\.)", source.read_text(encoding="utf8")):
            number = re.match(r"##\s+(\d+)\.", block)
            code = re.search(r"\x60{3}python\n([\s\S]+?)\x60{3}", block)
            if not (number and code):
                continue
            try:
                tree = ast.parse(code[1])
            except SyntaxError:
                continue
            for call in ast.walk(tree):
                if not isinstance(call, ast.Call):
                    continue
                name = ast.unparse(call.func)
                if name == "np.random.default_rng" and call.args and isinstance(call.args[0], ast.Constant):
                    call.args[0] = ast.Constant(0)
                if name == "save_fig" and len(call.args) > 1 and isinstance(call.args[1], ast.Constant):
                    call.args[1] = ast.Constant("output")
            shared[ast.dump(tree)].append(f"{category} #{number[1]}")
    return {name: names[0] for names in shared.values() if len(names) > 1 for name in names}


def recipe_example_info(recipe):
    example = _recipe_examples().get(recipe)
    if example:
        return {"shared_example": example,
                "example_note": "多条配方共用基础示例。需按所选图型和真实数据适配，不能把换种子或文件名当作不同图型。"}
    return {}


def get_recipe_code(category: str, number: int | str) -> dict[str, Any]:
    """Extract the full Markdown & Python recipe snippet for a given category and number."""
    cat = category.strip().lower()
    fname = RECIPE_FILES.get(cat)
    if not fname:
        return {
            "ok": False,
            "error": f"Unknown recipe category '{category}'. Valid code categories: {sorted(RECIPE_FILES)}",
        }
    fpath = paths.VENDOR_SCRIPTS_DIR / fname
    if not fpath.is_file():
        return {"ok": False, "error": f"Recipe file not found: {fpath}"}

    content = fpath.read_text(encoding="utf-8", errors="replace")
    num_str = str(number).strip().lstrip("#")
    pattern = re.compile(rf"^##\s+{re.escape(num_str)}\.\s.*?(?=\n##\s+\d+\.|\Z)", re.M | re.S)
    m = pattern.search(content)
    if not m:
        headers = re.findall(r"^##\s+(\d+\.\s+.+)$", content, re.M)
        return {
            "ok": False,
            "error": f"Recipe {cat} #{num_str} not found",
            "available_in_category": headers[:40],
        }
    thumb = paths.RECIPE_GALLERY_DIR / "thumb" / f"{cat}-{num_str}.webp"
    from . import gallery
    meta = gallery.by_id("recipes").get(f"{cat} #{num_str}", {})
    return {
        "ok": True,
        "recipe": f"{cat} #{num_str}",
        "selection": meta.get("selection", "unreviewed"),
        "caution": meta.get("caution", ""),
        "needs": meta.get("needs", ""),
        **recipe_example_info(f"{cat} #{num_str}"),
        "source_file": str(fpath),
        "thumb_path": str(thumb) if thumb.is_file() else None,
        "markdown": m.group(0).strip(),
    }


def _diagram_palette(choices: dict[str, Any], requested: str = "auto") -> str:
    palette = choices.get("diagram_palette", "auto")
    if palette != "auto":
        return palette
    if requested and requested != "auto":
        return requested
    return {"indigo": "blue", "mono": "print", "warm_brown": "ink"}.get(choices.get("diagram_style"), "ink")


def _illustrations(template: dict[str, Any], style: str) -> list[dict[str, str]]:
    """Only expose real example assets for the selected illustration style."""
    examples = []
    for example in template.get("images", {}).values():
        if style != "auto" and example.get("style") != style:
            continue
        entry = {"style": example["style"]}
        for key in ("thumb", "full", "spec"):
            path = paths.FIGURE_GALLERY_DIR / example.get(key, "")
            if path.is_file():
                entry[key + "_path"] = str(path)
        if len(entry) > 1:
            examples.append(entry)
    return examples


def search_figure_templates(
    query: str = "",
    *,
    scene: str = "",
    category: str = "",
    palette: str = "auto",
    limit: int = 12,
    workspace: Path | None = None,
) -> dict[str, Any]:
    """Search the 188 curated diagram templates in figure_gallery with bilingual semantic expansion."""
    data = _load_json(paths.FIGURE_GALLERY_DIR / "index.json")
    if not isinstance(data, dict):
        return {"ok": False, "error": f"figure_gallery index not found at {paths.FIGURE_GALLERY_DIR}", "items": []}

    templates = data.get("templates", [])
    choices = config.project_choices(workspace) or {}
    pinned = {key: pos for pos, key in enumerate(choices.get("diagram_templates", []))}
    palette = _diagram_palette(choices, palette)
    if palette not in {p["id"] for p in data.get("palettes", [])}:
        return {"ok": False, "error": f"Unknown diagram palette: {palette}", "items": []}
    style = choices.get("illustration_style", "auto")
    tokens = _tokenize(query)
    scene_q = scene.strip().lower()
    # Resolve scene aliases (e.g. CUMCM -> 国赛, MCM -> 美赛)
    aliases = data.get("scene_aliases", {})
    if scene_q and isinstance(aliases, dict):
        for canonical, alts in aliases.items():
            if scene_q in [a.lower() for a in alts]:
                scene_q = canonical.lower()
                break
    cat_q = category.strip().lower()

    scored: list[tuple[float, dict[str, Any]]] = []
    for tpl in templates:
        if choices.get("diagram_engine") in ("drawio", "tikz", "ai-schematic") and choices["diagram_engine"] not in tpl.get("engines", []):
            continue
        if pinned and tpl["id"] not in pinned:
            continue
        scenes = [str(s) for s in tpl.get("scenes", [])]
        if scene_q and not any(scene_q in s.lower() for s in scenes):
            continue
        if cat_q and cat_q != str(tpl.get("category", "")).lower():
            continue
        weighted_fields = [
            (3.0, str(tpl.get("name", ""))),
            (2.5, str(tpl.get("id", ""))),
            (2.2, " ".join(str(x) for x in tpl.get("keywords", []))),
            (1.8, str(tpl.get("use", ""))),
            (1.5, str(tpl.get("category", ""))),
            (1.4, " ".join(str(x) for x in tpl.get("sections", []))),
            (1.2, " ".join(scenes)),
            (1.0, " ".join(str(x) for x in tpl.get("disciplines", []))),
        ]
        sc = _score_weighted(tokens, weighted_fields)
        if sc > 0:
            scored.append((sc, tpl))

    scored.sort(key=lambda x: (pinned.get(x[1]["id"], 0), -x[0], int(x[1].get("no", 9999))))
    out = []
    for sc, tpl in scored[:max(1, limit)]:
        tid = str(tpl.get("id", ""))
        tdir = paths.FIGURE_GALLERY_DIR / tid
        drawio_p = tdir / f"{palette}.drawio"
        html_p = tdir / f"{palette}.html"
        png_p = tdir / f"{palette}.png"
        out.append({
            "id": tid,
            "palette": palette,
            "illustration_style": style,
            "illustration_examples": _illustrations(tpl, style),
            "no": tpl.get("no"),
            "name": tpl.get("name", ""),
            "category": tpl.get("category", ""),
            "use": tpl.get("use", ""),
            "scenes": tpl.get("scenes", []),
            "sections": tpl.get("sections", []),
            "score": round(sc, 3),
            "has_drawio": drawio_p.is_file(),
            "has_html": html_p.is_file(),
            "drawio_path": str(drawio_p) if drawio_p.is_file() else None,
            "html_path": str(html_p) if html_p.is_file() else None,
            "preview_png": str(png_p) if png_p.is_file() else None,
        })

    return {
        "total_matched": len(scored),
        "returned": len(out),
        "palettes": [p.get("id") for p in data.get("palettes", [])],
        "categories": [c.get("id") for c in data.get("categories", [])],
        "scenes": data.get("scenes", []),
        "items": out,
    }


def get_figure_template(
    template_id: str,
    *,
    palette: str = "auto",
    include_source: bool = True,
    workspace: Path | None = None,
) -> dict[str, Any]:
    """Fetch full metadata, preview PNG path, and drawio/html/spec source for a diagram template."""
    data = _load_json(paths.FIGURE_GALLERY_DIR / "index.json") or {}
    meta = next((t for t in data.get("templates", []) if t.get("id") == template_id), None)
    tdir = paths.FIGURE_GALLERY_DIR / template_id
    if not meta or not tdir.is_dir():
        return {"ok": False, "error": f"Template '{template_id}' not found in {paths.FIGURE_GALLERY_DIR}"}

    choices = config.project_choices(workspace) or {}
    pal = _diagram_palette(choices, palette)
    if pal not in {p["id"] for p in data.get("palettes", [])}:
        return {"ok": False, "error": f"Unknown diagram palette: {pal}"}
    style = choices.get("illustration_style", "auto")
    examples = _illustrations(meta, style)
    if style != "auto":
        meta = dict(meta, images={key: entry for key, entry in meta.get("images", {}).items()
                                  if entry.get("style") == style})
    drawio_p = tdir / f"{pal}.drawio"
    html_p = tdir / f"{pal}.html"
    png_p = tdir / f"{pal}.png"
    spec_files = [Path(entry["spec_path"]) for entry in examples if "spec_path" in entry]

    res: dict[str, Any] = {
        "ok": True,
        "id": template_id,
        "palette": pal,
        "illustration_style": style,
        "illustration_examples": examples,
        "metadata": meta,
        "dir": str(tdir),
        "drawio_path": str(drawio_p) if drawio_p.is_file() else None,
        "html_path": str(html_p) if html_p.is_file() else None,
        "preview_png": str(png_p) if png_p.is_file() else None,
        "spec_files": [str(s) for s in spec_files],
    }
    if include_source:
        if drawio_p.is_file():
            res["drawio_source"] = drawio_p.read_text(encoding="utf-8", errors="replace")
        if html_p.is_file():
            res["html_source"] = html_p.read_text(encoding="utf-8", errors="replace")
        if spec_files:
            res["spec_sample"] = _load_json(spec_files[0])
    return res


_CNS_INDEX_CACHE: dict[str, Any] | None = None
_CNS_PALETTES_CACHE: dict[str, Any] | None = None
_CNS_NON_CS_DISCIPLINES = frozenset({"bio-med", "phys-eng", "energy-env", "mat-chem", "inter-soc"})


def _load_cns_index() -> dict[str, Any] | None:
    global _CNS_INDEX_CACHE
    if _CNS_INDEX_CACHE is None:
        data = _load_json(paths.CNS_GALLERY_DIR / "cns_index.json")
        if isinstance(data, dict):
            _CNS_INDEX_CACHE = data
    return _CNS_INDEX_CACHE


def _load_cns_palettes() -> dict[str, Any] | None:
    global _CNS_PALETTES_CACHE
    if _CNS_PALETTES_CACHE is None:
        data = _load_json(paths.CNS_GALLERY_DIR / "cns_palettes.json")
        if isinstance(data, dict):
            _CNS_PALETTES_CACHE = data
    return _CNS_PALETTES_CACHE


def list_cns_palettes(
    *,
    discipline: str = "",
    tier: str = "",
    colorblind_only: bool = False,
) -> dict[str, Any]:
    """Return offline WCAG/grayscale-audited CNS journal palettes."""
    data = _load_cns_palettes()
    if not data:
        return {"ok": False, "error": f"cns_palettes.json not found at {paths.CNS_GALLERY_DIR}", "palettes": []}
    disc_q = discipline.strip().lower()
    tier_q = tier.strip().lower()
    out = []
    for p in data.get("palettes", []):
        if disc_q and disc_q not in str(p.get("discipline", "")).lower() and disc_q not in str(p.get("id", "")).lower():
            continue
        if tier_q and str(p.get("tier", "")).lower() != tier_q:
            continue
        if colorblind_only and not p.get("colorblind_safe"):
            continue
        out.append(p)
    return {
        "ok": True,
        "count": len(out),
        "total_available": data.get("count", len(out)),
        "updated_at": data.get("updated_at"),
        "palettes": out,
    }


def get_cns_palette(palette_id: str) -> dict[str, Any]:
    """Resolve a CNS palette by exact id, discipline alias (e.g. 'cns:energy-env'), or figure id."""
    data = _load_cns_palettes()
    if not data:
        return {"ok": False, "error": f"cns_palettes.json not found at {paths.CNS_GALLERY_DIR}"}
    raw = (palette_id or "").strip().lower()
    norm = raw.replace(":", "_").replace("-", "_")
    pals = data.get("palettes", [])
    for p in pals:
        pid = str(p.get("id", "")).lower()
        sid = str(p.get("source_id", "")).lower()
        if raw in (pid, sid) or norm == pid or (not norm.startswith("cns_") and f"cns_{norm}" == pid):
            return {"ok": True, "palette": p}
    # Discipline/family prefix fallback (e.g. 'energy-env', 'nature', 'bio-med')
    # Use the same family preference as plot_utils.resolve_cns_palette_id().
    for p in sorted(pals, key=lambda p: p.get("tier") != "synthesized"):
        disc = str(p.get("discipline", "")).lower()
        fam = str(p.get("journal", "")).lower()
        if raw.removeprefix("cns:") in (disc, fam) or norm.removeprefix("cns_") in (disc.replace("-", "_"), fam):
            return {"ok": True, "palette": p}
    return {
        "ok": False,
        "error": f"CNS palette '{palette_id}' not found",
        "available": [p.get("id") for p in pals],
    }


def _recommended_palette_for_cns(item: dict[str, Any]) -> dict[str, Any]:
    cur = item.get("cur")
    if isinstance(cur, dict) and cur.get("roles"):
        return {
            "source": "curated",
            "roles": cur["roles"],
            "colorblind_safe": bool(cur.get("colorblind_safe")),
        }
    pal_res = get_cns_palette(f"cns:{item.get('disc') or item.get('fam') or 'nature_flagship'}")
    if pal_res.get("ok"):
        p = pal_res["palette"]
        return {
            "source": f"audited:{p['id']}",
            "palette_id": p["id"],
            "roles": p.get("roles") or {"primary": p.get("colors", [])},
            "colorblind_safe": bool(p.get("colorblind_safe")),
            "raw_extracted_hex": item.get("pal", []),
        }
    return {"source": "raw", "raw_extracted_hex": item.get("pal", [])}


def search_cns_references(
    query: str = "",
    *,
    section: str = "all",
    discipline: str = "",
    pattern: str = "",
    panels: int = 0,
    curated_only: bool = False,
    cc_by_only: bool = False,
    limit: int = 6,
    include_contact_sheet: bool = False,
    workspace: Path | None = None,
) -> dict[str, Any]:
    """Offline search over 13,048 CNS flagship/subjournal figures for layout playbooks & palettes.

    When `include_contact_sheet=True`, attempts to fetch top thumbnail previews online into
    `workspace/_tmp/cns_preview/` (or temp dir) and stitch a 3x2 visual contact sheet PNG;
    gracefully falls back to offline text playbooks when offline.
    """
    choices = config.project_choices(workspace)
    policy = _reference_policy(choices)
    single = (choices or {}).get("figure_layout") == "single_panel_only"
    if policy == "none":
        return {"ok": True, "items": [], "total_matched": 0, "returned": 0, "skipped": "figure_reference=none"}
    if (choices or {}).get("reference_domain") == "ai":
        return {"ok": True, "items": [], "total_matched": 0, "returned": 0, "skipped": "reference_domain=ai"}
    pinned = {key: pos for pos, key in enumerate((choices or {}).get("reference_ids", []))}
    if policy and policy != "cns_contact_sheet":
        include_contact_sheet = False
    data = _load_cns_index()
    if not data:
        return {"ok": False, "error": f"cns_index.json not found at {paths.CNS_GALLERY_DIR}", "items": []}

    items = data.get("items", [])
    tokens = _tokenize(query)
    sec_q = (section or "all").strip().lower()
    disc_q = (discipline or "").strip().lower()
    pat_q = (pattern or "").strip().lower()

    scored: list[tuple[float, dict[str, Any]]] = []
    for it in items:
        if pinned and it.get("id") not in pinned:
            continue
        if sec_q not in ("", "all") and it.get("sec") != sec_q:
            continue
        if disc_q and disc_q not in str(it.get("disc", "")).lower():
            continue
        if pat_q and pat_q not in str(it.get("pat", "")).lower():
            continue
        if curated_only and "cur" not in it:
            continue
        if cc_by_only and not it.get("cc_by"):
            continue
        it_panels = it.get("panels") or []
        # A pinned paper can still inform a single-panel chart through its
        # caption, even when the source image is a multi-panel composition.
        if (single and not pinned and len(it_panels) > 1) or (panels > 0 and len(it_panels) < panels):
            continue

        if tokens:
            weighted_fields = [
                (3.0, str(it.get("t", ""))),
                (2.6, str(it.get("pat", ""))),
                (2.4, str(it.get("disc", ""))),
                (2.2, str((it.get("cur") or {}).get("layout_notes", ""))),
                (1.8, str(it.get("cap", ""))),
                (1.5, str(it.get("j", ""))),
                (1.0, str(it.get("fam", ""))),
            ]
            sc = _score_weighted(tokens, weighted_fields)
            if sc <= 0:
                continue
        else:
            sc = 1.0

        # Prioritize curated layout notes, flagship journals, multi-panel captions, and CC BY
        if "cur" in it:
            sc += 4.5
        if it.get("tier") == "flagship":
            sc += 0.8
        if it_panels:
            sc += 0.45
        if it.get("cc_by"):
            sc += 0.3
        scored.append((sc, it))

    scored.sort(key=lambda x: (pinned.get(x[1]["id"], 0), -x[0], -int(x[1].get("y") or 0), x[1]["id"]))
    top_slice = scored[:max(1, min(limit, len(pinned) if pinned else 30))]
    out = []
    for sc, it in top_slice:
        cur = it.get("cur") or {}
        out.append({
            "id": it.get("id"),
            "section": it.get("sec"),
            "journal": it.get("j"),
            "family": it.get("fam"),
            "tier": it.get("tier"),
            "year": it.get("y"),
            "discipline": it.get("disc"),
            "pattern": it.get("pat"),
            "figure_label": it.get("lbl"),
            "title": it.get("t"),
            "aspect_ratio": it.get("ar"),
            "size_px": [it.get("w", 0), it.get("h", 0)],
            "panels": it.get("panels") or [],
            "panel_count": len(it.get("panels") or []),
            "layout_notes": cur.get("layout_notes") or "",
            "caption_playbook": it.get("cap") or "",
            "recommended_palette": _recommended_palette_for_cns(it),
            "license": it.get("lic") or "",
            "cc_by_safe": bool(it.get("cc_by")),
            "doi": it.get("doi") or "",
            "pmcid": it.get("pmc") or "",
            "image_url": it.get("img") or "",
            "highres_url": it.get("hi") or it.get("img") or "",
            "score": round(sc, 3),
        })
        if single and len(it.get("panels") or []) > 1:
            out[-1]["caption_only_reason"] = "single_panel_only"
            out[-1].pop("image_url")
            out[-1].pop("highres_url")

    sheet_path: str | None = None
    sheet_note = ""
    if include_contact_sheet and top_slice:
        import tempfile as _tf
        base_dir = (workspace.resolve() / "_tmp" / "cns_preview") if workspace else (Path(_tf.gettempdir()) / "ma_cns_preview")
        fetched: list[tuple[dict[str, Any], Path]] = []
        eligible = [raw for (_, raw), ref in zip(top_slice, out)
                    if ref["cc_by_safe"] and not ref.get("caption_only_reason")]
        for raw_it in eligible[:6]:
            url = str(raw_it.get("img") or "")
            if not url:
                continue
            base_dir.mkdir(parents=True, exist_ok=True)
            ext = ".webp" if url.lower().endswith(".webp") else ".img"
            dst = base_dir / f"{raw_it['id']}{ext}"
            if _download_cns_image(url, dst, timeout=4):
                fetched.append((raw_it, dst))
        if fetched:
            sig = hashlib.sha256(f"{query}|{section}|{discipline}|{pattern}|{panels}".encode("utf-8")).hexdigest()[:10]
            out_sheet = base_dir / f"cns_sheet_{sig}.png"
            try:
                _render_cns_contact_sheet(fetched, out_sheet)
                sheet_path = str(out_sheet)
            except Exception as exc:
                sheet_note = f"contact_sheet_render_failed:{type(exc).__name__}"
        else:
            sheet_note = "offline_text_playbook_only"

    res: dict[str, Any] = {
        "ok": True,
        "total_matched": len(scored),
        "returned": len(out),
        "counts": data.get("counts", {}),
        "items": out,
    }
    if include_contact_sheet:
        res["contact_sheet_path"] = sheet_path
        if sheet_note:
            res["contact_sheet_note"] = sheet_note
    return res


def _download_cns_image(url: str, dest: Path, timeout: int = 6) -> bool:
    if dest.is_file() and dest.stat().st_size > 1000:
        return True
    if not url:
        return False
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "MathAgent-Modeling-Kit/1.1"})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read(12 * 1024 * 1024)
        if len(raw) < 500:
            return False
        dest.parent.mkdir(parents=True, exist_ok=True)
        tmp = dest.with_suffix(".part")
        tmp.write_bytes(raw)
        os.replace(tmp, dest)
        return True
    except Exception:
        return False


def _render_cns_contact_sheet(cands: list[tuple[dict[str, Any], Path]], out: Path) -> None:
    from PIL import Image, ImageDraw

    cols, cw, ch, gap, top, foot = 3, 480, 320, 14, 34, 48
    rows = max(1, (len(cands) + cols - 1) // cols)
    sheet = Image.new("RGB", (cols * cw + (cols + 1) * gap, rows * (ch + top + foot) + (rows + 1) * gap), (244, 244, 246))
    draw = ImageDraw.Draw(sheet)
    for idx, (item, img_path) in enumerate(cands):
        r, c = divmod(idx, cols)
        x = gap + c * (cw + gap)
        y = gap + r * (ch + top + foot + gap)
        draw.rectangle([x, y, x + cw, y + top + ch + foot], fill=(255, 255, 255), outline=(210, 214, 220))
        header = f"[{idx + 1}] {item.get('j', '')} {item.get('y', '')} | {item.get('disc', '')} / {item.get('pat', '')}"
        draw.text((x + 8, y + 8), header[:62], fill=(20, 24, 31))
        try:
            with Image.open(img_path) as im:
                rgb = im.convert("RGB")
                rgb.thumbnail((cw - 12, ch - 8))
                ox = x + (cw - rgb.width) // 2
                oy = y + top + (ch - rgb.height) // 2
                sheet.paste(rgb, (ox, oy))
        except Exception:
            draw.text((x + 16, y + top + 40), "(preview unavailable)", fill=(160, 40, 40))
        footer = f"{item.get('id', '')} ({item.get('lic', 'CC BY')})"
        draw.text((x + 8, y + top + ch + 12), footer[:64], fill=(80, 90, 105))
    out.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out, "PNG", optimize=True)


def _pick_cns_candidates(
    workspace: Path,
    figure_name: str,
    *,
    kind: str,
    shape: str,
    round_num: int,
    discipline: str,
    license_policy: str,
    query: str = "",
) -> dict[str, Any] | None:
    data = _load_cns_index()
    if not data:
        return None
    items = data.get("items", [])
    ar_lo, ar_hi = (1.15, 2.8) if shape == "wide" else (0.7, 1.45)
    pref_pats = (
        {"pipeline", "multipanel", "characterization", "graphical-abstract"}
        if kind == "architecture"
        else {"mechanism", "pipeline", "mechanism-validation", "spatial-system"}
    )
    disc_q = (discipline or "").strip().lower()
    pol = (license_policy or "cc-by").strip().lower()
    strict_cc_by = pol != "all"
    single = (config.project_choices(workspace) or {}).get("figure_layout") == "single_panel_only"

    pool = []
    for it in items:
        if single and len(it.get("panels") or []) > 1:
            continue
        if strict_cc_by and not it.get("cc_by"):
            continue
        if not it.get("img"):
            continue
        if disc_q and disc_q not in str(it.get("disc", "")).lower():
            continue
        ar = float(it.get("ar") or 0.0)
        if ar > 0 and not (ar_lo <= ar <= ar_hi):
            continue
        pat = str(it.get("pat", ""))
        if pat and pat not in pref_pats:
            continue
        pool.append(it)
    if not pool:
        return None

    # Deterministic per-workspace-and-figure shuffle without reusing already chosen refs;
    # when query is given, score semantically first and draw from the Top-30 pool.
    used_dir = workspace / "_mcm_ai" / "refs"
    used_ids = {p.stem for p in used_dir.glob("*.png")} if used_dir.is_dir() else set()
    pool = [it for it in pool if it.get("id") not in used_ids]
    seed_bytes = f"{workspace.name}:{figure_name}:r{round_num}:{query}".encode("utf-8")
    seed_val = int(hashlib.sha256(seed_bytes).hexdigest()[:8], 16)
    tokens = _tokenize(query)
    if tokens:
        scored_pool = []
        for it in pool:
            sc = _score_weighted(tokens, [(3.0, str(it.get("t", ""))), (2.2, str(it.get("pat", ""))), (1.6, str(it.get("cap", "")))])
            scored_pool.append((sc, it))
        scored_pool.sort(key=lambda x: (-x[0], str(x[1].get("id", ""))))
        pool = [it for _, it in scored_pool[: max(30, round_num * 6)]]
    pool.sort(key=lambda it: hashlib.md5(f"{seed_val}:{it['id']}".encode()).hexdigest())

    cache_dir = workspace / "_mcm_ai" / "cns_cache"
    downloaded: list[tuple[dict[str, Any], Path]] = []
    for it in pool[:18]:
        if len(downloaded) >= 6:
            break
        ext = ".webp" if str(it.get("img", "")).lower().endswith(".webp") else ".img"
        dst = cache_dir / f"{it['id']}{ext}"
        if _download_cns_image(str(it.get("img", "")), dst, timeout=5):
            downloaded.append((it, dst))

    if not downloaded:
        return None

    sheet_path = workspace / "_mcm_ai" / "ref_cands" / f"{figure_name}_cns_r{round_num}.png"
    _render_cns_contact_sheet(downloaded, sheet_path)
    cands = []
    lines = [f"REF_SHEET {sheet_path.relative_to(workspace).as_posix()}  (CNS CC-BY cross-disciplinary refs)"]
    for idx, (it, _) in enumerate(downloaded, 1):
        summary = f"{it.get('j', '')} {it.get('y', '')} {it.get('disc', '')}/{it.get('pat', '')} {it.get('w', 0)}x{it.get('h', 0)} [{it.get('lic', '')}]"
        cands.append({
            "index": str(idx),
            "ref_id": str(it["id"]),
            "source": "cns",
            "license": str(it.get("lic", "")),
            "doi": str(it.get("doi", "")),
            "summary": summary,
        })
        lines.append(f"CAND {idx} {it['id']} {summary}")
    return {
        "ok": True,
        "returncode": 0,
        "source": "cns",
        "license_policy": license_policy,
        "figure_name": figure_name,
        "kind": kind,
        "shape": shape,
        "round": round_num,
        "sheet_path": str(sheet_path),
        "candidates": cands,
        "stdout": "\n".join(lines),
        "stderr": "",
    }


def _selected_references(
    choices: dict[str, Any],
    cns: list[dict[str, Any]],
    domain: str = "auto",
    *,
    license_policy: str = "cc-by",
) -> list[dict[str, Any]]:
    """Resolve exact IDs in the user's order without downloading or adding recommendations."""
    ids = choices.get("reference_ids", [])
    if not ids or _reference_policy(choices) == "none":
        return []
    by_id = {}
    if domain != "ai":
        for item in cns:
            ref = dict(item, domain="cns")
            if license_policy != "all" and not item["cc_by_safe"]:
                ref["caption_only_reason"] = "license_policy"
                ref.pop("image_url", None)
                ref.pop("highres_url", None)
            by_id[ref["id"]] = ref
    if domain != "cns":
        requested = set(ids)
        gallery = _load_json(paths.REF_GALLERY_DIR / "index.json") or {}
        for item in gallery.get("items", []):
            key = item["id"]
            if key not in requested:
                continue
            thumb = paths.REF_GALLERY_DIR / "thumb" / f"{key}.webp"
            view = paths.REF_GALLERY_DIR / "view" / f"{key}.webp"
            by_id[key] = {
                **item, "domain": "ai", "license": gallery.get("license", ""),
                "thumb_path": str(thumb) if thumb.is_file() else None,
                "view_path": str(view) if view.is_file() else None,
            }
    return [by_id[key] for key in ids if key in by_id]


def pick_reference_candidates(
    workspace: Path,
    figure_name: str,
    *,
    kind: str = "architecture",
    shape: str = "wide",
    round_num: int = 1,
    domain: str = "auto",
    discipline: str = "",
    license_policy: str = "cc-by",
    query: str = "",
    layout: str = "",
) -> dict[str, Any]:
    """Draw 6 deduplicated composition reference candidates and render a numbered contact sheet PNG.

    Supports semantic query + topology layout filtering (Top-30 pool + workspace-seeded dedup)
    and domain routing ('ai' offline ref_gallery vs 'cns' CC-BY CNS refs with offline fallback).
    """
    workspace = workspace.resolve()
    choices = config.project_choices(workspace)
    policy = _reference_policy(choices)
    if policy == "none":
        return {"ok": False, "returncode": 2, "error": "Reference lookup disabled by figure_reference=none."}
    choices = choices or {}
    dom = (domain or "auto").strip().lower()
    selected_domain = choices.get("reference_domain", "auto")
    if selected_domain != "auto":
        if dom not in ("auto", selected_domain):
            return {"ok": False, "returncode": 2, "error": f"Project requires reference_domain={selected_domain}."}
        dom = selected_domain
    ids = choices.get("reference_ids", [])
    disc = (discipline or "").strip().lower()
    use_cns = dom == "cns" or (dom == "auto" and disc in _CNS_NON_CS_DISCIPLINES)
    fallback_note = ""
    if not ids and use_cns and policy in (None, "cns_contact_sheet"):
        cns_res = _pick_cns_candidates(
            workspace,
            figure_name,
            kind=kind,
            shape=shape,
            round_num=round_num,
            discipline=disc,
            license_policy=license_policy,
            query=query,
        )
        if cns_res and cns_res.get("ok"):
            return cns_res
        fallback_note = "cns_unavailable_or_offline_fallback_to_ref_gallery"

    if ids or selected_domain == "cns":
        # A pinned domain cannot fall back to unrelated AI examples. An offline
        # CNS project can still consult indexed captions and layout notes.
        cns_items = []
        pol = (license_policy or "cc-by").strip().lower()
        if dom != "ai":
            cns_items = search_cns_references(
                "" if ids else query, workspace=workspace, discipline="" if ids else disc,
                limit=len(ids) or 6, cc_by_only=not ids and pol != "all",
            )["items"]
        selected = (_selected_references(choices, cns_items, dom, license_policy=pol) if ids
                    else [dict(item, domain="cns") for item in cns_items])
        if not selected and not ids:
            return {"ok": False, "returncode": 2, "error": "No selected reference matches the domain and license policy."}
        refs = [item for item in selected if not item.get("caption_only_reason")]
        available = {item["id"] for item in refs}
        missing = [key for key in ids if key not in available]
        error = ("No image candidate under the confirmed domain, layout and license policy for: "
                 + ", ".join(missing)) if missing else ""
        candidates = [dict(item, index=str(i), ref_id=item["id"], summary=item["title"])
                      for i, item in enumerate(refs, 1)]
        sources = {item["domain"] for item in selected}
        return {
            "ok": not missing, "returncode": 2 if missing else 0,
            "source": next(iter(sources), dom) if len(sources) <= 1 else "mixed",
            **({"error": error, "unresolved_selections": {"reference_ids": missing},
                "caption_only": [item for item in selected if item.get("caption_only_reason")]}
               if missing else {}),
            "figure_name": figure_name, "kind": kind, "shape": shape, "round": round_num,
            "sheet_path": None, "candidates": candidates,
            "stdout": "\n".join(f"CAND {it['index']} {it['id']} {it['title']}" for it in candidates),
            "stderr": error,
        }

    workspace.mkdir(parents=True, exist_ok=True)
    script = paths.VENDOR_TOOLS_DIR / "ref_pick.py"
    cmd_args = ["candidates", figure_name, "--kind", kind, "--shape", shape, "--round", str(round_num)]
    if query and query.strip():
        cmd_args += ["--query", query.strip()]
    if layout and layout.strip():
        cmd_args += ["--layout", layout.strip()]
    proc = runtime.run_python_script(
        script,
        cmd_args,
        cwd=workspace,
        capture=True,
    )
    sheet_path = None
    candidates: list[dict[str, str]] = []
    for ln in proc.stdout.splitlines():
        if ln.startswith("REF_SHEET "):
            parts = ln.split()
            if len(parts) >= 2:
                rel = parts[1]
                p = (workspace / rel).resolve()
                sheet_path = str(p) if p.is_file() else rel
        elif ln.startswith("CAND "):
            parts = ln.split()
            if len(parts) >= 4:
                candidates.append({
                    "index": parts[1],
                    "ref_id": parts[2],
                    "summary": " ".join(parts[3:]),
                })
    res = {
        "ok": proc.returncode == 0,
        "returncode": proc.returncode,
        "source": "ai",
        "figure_name": figure_name,
        "kind": kind,
        "shape": shape,
        "round": round_num,
        "sheet_path": sheet_path,
        "candidates": candidates,
        "stdout": proc.stdout.strip(),
        "stderr": proc.stderr.strip(),
    }
    if fallback_note:
        res["fallback_note"] = fallback_note
    return res


def use_reference_figure(
    workspace: Path,
    figure_name: str,
    ref_id: str,
    *,
    license_policy: str = "cc-by",
) -> dict[str, Any]:
    """Commit a chosen reference figure (AI ref_gallery or CC-BY CNS gallery) into workspace/_mcm_ai/refs/."""
    workspace = workspace.resolve()
    choices = config.project_choices(workspace)
    policy = _reference_policy(choices)
    if policy == "none":
        return {"ok": False, "returncode": 2, "error": "Reference lookup disabled by figure_reference=none."}
    domain = (choices or {}).get("reference_domain", "auto")
    ids = (choices or {}).get("reference_ids", [])
    if ids and ref_id not in ids:
        return {"ok": False, "returncode": 2, "error": "Reference is outside the confirmed reference_ids."}
    if domain == "ai":
        ai_data = _load_json(paths.REF_GALLERY_DIR / "index.json") or {}
        if not any(it["id"] == ref_id for it in ai_data.get("items", [])):
            return {"ok": False, "returncode": 2, "error": "Project requires reference_domain=ai."}
    cns_data = _load_cns_index() if domain != "ai" else None
    cns_item = (
        next((it for it in cns_data.get("items", []) if it.get("id") == ref_id), None)
        if cns_data
        else None
    )
    if cns_item is None and domain == "cns":
        return {"ok": False, "returncode": 2, "error": "Project requires reference_domain=cns."}
    if cns_item is not None:
        if (choices or {}).get("figure_layout") == "single_panel_only" and len(cns_item.get("panels") or []) > 1:
            return {"ok": False, "returncode": 2, "error": f"{ref_id} is caption-only under single_panel_only."}
        pol = (license_policy or "cc-by").strip().lower()
        if pol == "preview-only":
            return {
                "ok": False,
                "returncode": 2,
                "figure_name": figure_name,
                "ref_id": ref_id,
                "error": (
                    f"CNS figure '{ref_id}' cannot be downloaded into _mcm_ai/refs/ under "
                    "license_policy='preview-only'. Use license_policy='cc-by' for CC-BY entries."
                ),
            }
        strict_cc_by = pol != "all"
        if strict_cc_by and not cns_item.get("cc_by"):
            return {
                "ok": False,
                "returncode": 2,
                "figure_name": figure_name,
                "ref_id": ref_id,
                "error": (
                    f"CNS figure '{ref_id}' has license '{cns_item.get('lic', 'unknown')}' which is not "
                    "CC-BY permissive; blocked under license_policy='cc-by'."
                ),
            }
        cache_dir = workspace / "_mcm_ai" / "cns_cache"
        cached = next((p for p in cache_dir.glob(f"{ref_id}.*") if p.is_file()), None) if cache_dir.is_dir() else None
        if cached is None:
            if policy and policy != "cns_contact_sheet":
                return {"ok": False, "returncode": 2, "error": "This workspace only allows offline references."}
            ext = ".webp" if str(cns_item.get("hi") or cns_item.get("img") or "").lower().endswith(".webp") else ".img"
            cached = cache_dir / f"{ref_id}{ext}"
            if not _download_cns_image(str(cns_item.get("hi") or cns_item.get("img") or ""), cached, timeout=10):
                return {
                    "ok": False,
                    "returncode": 3,
                    "figure_name": figure_name,
                    "ref_id": ref_id,
                    "error": f"Failed to fetch CNS image for '{ref_id}' (offline or CDN timeout).",
                }
        from PIL import Image

        refs_dir = workspace / "_mcm_ai" / "refs"
        refs_dir.mkdir(parents=True, exist_ok=True)
        out_png = refs_dir / f"{ref_id}.png"
        with Image.open(cached) as im:
            rgb = im.convert("RGB")
            rgb.save(out_png, "PNG", optimize=True)
            size = list(rgb.size)
        record = {
            "id": ref_id,
            "source": "builtin-cns-gallery",
            "figure": figure_name,
            "file": out_png.name,
            "sha256": hashlib.sha256(out_png.read_bytes()).hexdigest(),
            "size": size,
            "license": cns_item.get("lic") or "CC BY 4.0",
            "doi": cns_item.get("doi") or "",
            "pmcid": cns_item.get("pmc") or "",
            "authors": cns_item.get("authors") or [],
            "journal": cns_item.get("j") or "",
            "year": cns_item.get("y") or 0,
            "discipline": cns_item.get("disc") or "",
            "pattern": cns_item.get("pat") or "",
            "title": cns_item.get("t") or "",
            "recommended_palette": _recommended_palette_for_cns(cns_item),
            "credit": (
                f"{cns_item.get('t', '')}. {cns_item.get('j', '')} {cns_item.get('y', '')}, "
                f"DOI: https://doi.org/{cns_item.get('doi', '')}. Licensed under {cns_item.get('lic', '')}. "
                "Used strictly as layout reference; nothing reproduced."
            ),
        }
        out_meta = refs_dir / f"{ref_id}.json"
        out_meta.write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8")
        return {
            "ok": True,
            "returncode": 0,
            "source": "cns",
            "figure_name": figure_name,
            "ref_id": ref_id,
            "copied_png": str(out_png),
            "metadata_json": str(out_meta),
            "stdout": f"REF_READY {out_png.relative_to(workspace).as_posix()} (CNS {cns_item.get('j', '')}, {cns_item.get('lic', '')})",
            "stderr": "",
        }

    script = paths.VENDOR_TOOLS_DIR / "ref_pick.py"
    proc = runtime.run_python_script(
        script,
        ["use", figure_name, ref_id],
        cwd=workspace,
        capture=True,
    )
    out_png = workspace / "_mcm_ai" / "refs" / f"{ref_id}.png"
    out_meta = workspace / "_mcm_ai" / "refs" / f"{ref_id}.json"
    return {
        "ok": proc.returncode == 0,
        "returncode": proc.returncode,
        "source": "ai",
        "figure_name": figure_name,
        "ref_id": ref_id,
        "copied_png": str(out_png) if out_png.is_file() else None,
        "metadata_json": str(out_meta) if out_meta.is_file() else None,
        "stdout": proc.stdout.strip(),
        "stderr": proc.stderr.strip(),
    }


_TASK_TYPE_RULES: dict[str, dict[str, Any]] = {
    "forecast": {
        "keywords": ("预测", "时序", "时间序列", "趋势", "arima", "lstm", "prophet", "forecast", "predict", "传染病", "销量", "负荷", "需求"),
        "triplet_recipe": "advanced #41",
        "triplet_blueprint": {
            "RESULT": "历史+多步预测曲线与95%置信扇形带 (advanced #41 / competition #4 / advanced #27)",
            "COMPARE": "多模型 RMSE/MAE/MAPE 0基线误差棒对照 (advanced #41 / basic #1)",
            "VALIDATE": "残差四联诊断或多步预测精度衰减检验 (competition #8 / competition #17)",
        },
        "cns_pattern": "quantitative-benchmark",
        "diagram_query": "时序 预测 pipeline",
    },
    "optimize": {
        "keywords": ("优化", "规划", "调度", "排班", "路径", "选址", "多目标", "帕累托", "vrp", "tsp", "pareto", "nsga", "milp", "optimize", "schedule"),
        "triplet_recipe": "advanced #42",
        "triplet_blueprint": {
            "RESULT": "帕累托前沿/最优调度方案/路径空间图 (advanced #42 / competition #3 / competition #15 / competition #16)",
            "COMPARE": "多启发式算法收敛曲线+局部放大镜对照 (advanced #36 / competition #1)",
            "VALIDATE": "关键参数±15%龙卷风灵敏度或蒙特卡洛鲁棒性检验 (competition #2 / academic #6)",
        },
        "cns_pattern": "quantitative-benchmark",
        "diagram_query": "优化 迭代 架构",
    },
    "evaluate": {
        "keywords": ("评价", "综合评价", "决策", "排名", "权重", "分类", "聚类", "信用", "风险", "topsis", "ahp", "entropy", "shap", "roc", "evaluate", "classify"),
        "triplet_recipe": "advanced #43",
        "triplet_blueprint": {
            "RESULT": "综合得分排序棒棒糖图/ROC曲线/聚类分群 (advanced #43 / advanced #1 / competition #11)",
            "COMPARE": "消融实验或多模型多指标横向对比板 (advanced #40 / academic #1)",
            "VALIDATE": "SHAP 特征重要性或权重扰动排名稳定性验证 (advanced #7 / competition #9 / empirical #19)",
        },
        "cns_pattern": "quantitative-benchmark",
        "diagram_query": "评价 决策 指标体系",
    },
    "mechanism": {
        "keywords": ("机理", "机制", "仿真", "动力学", "微分方程", "生态", "气候", "环境", "碳排放", "农田", "流体", "传热", "物理", "化学", "生物", "mechanism", "ode", "pde", "simulation"),
        "triplet_recipe": "advanced #44",
        "triplet_blueprint": {
            "RESULT": "时空场等高线阴影/相轨迹/3D机制剖面图 (advanced #44 / competition #14 / 3D layered overlay)",
            "COMPARE": "多控制策略或情景演化对比曲线 (basic #3 / advanced #36)",
            "VALIDATE": "蒙特卡洛参数不确定性带或理论vs实测拟合残差验证 (advanced #32 / competition #4)",
        },
        "cns_pattern": "spatial-system",
        "diagram_query": "机理 仿真 路线",
    },
    "empirical": {
        "keywords": ("实证", "因果", "计量", "回归", "政策", "面板", "did", "psm", "var", "分位数", "异质性", "安慰剂", "empirical", "causal", "regression"),
        "triplet_recipe": "empirical #1",
        "triplet_blueprint": {
            "RESULT": "基准回归/事件研究动态效应图 (empirical #3 / empirical #1)",
            "COMPARE": "分组异质性森林图或调节效应对比 (empirical #10 / empirical #9)",
            "VALIDATE": "平行趋势检验+安慰剂检验+系数稳定性检验 (empirical #2 / empirical #4 / empirical #19)",
        },
        "cns_pattern": "mechanism-validation",
        "diagram_query": "实证 回归 研究框架",
    },
}

_DISC_KEYWORDS = {
    "energy-env": ("能源", "环境", "气候", "碳", "排放", "农田", "生态", "气象", "水文", "海洋", "污染", "新能源", "carbon", "climate", "env", "energy"),
    "bio-med": ("生物", "医学", "临床", "基因", "细胞", "疾病", "健康", "药物", "病毒", "传染病", "bio", "med", "clinical", "gene"),
    "phys-eng": ("物理", "工程", "力学", "流体", "电路", "控制", "量子", "光学", "声学", "交通", "机械", "physics", "engineering", "control"),
    "mat-chem": ("材料", "化学", "电池", "催化", "分子", "合金", "反应", "material", "chem", "battery"),
    "inter-soc": ("社会", "经济", "金融", "人口", "城市", "政策", "教育", "贸易", "economic", "social", "policy", "finance"),
    "ai-comp": ("算法", "深度学习", "神经网络", "机器学习", "大模型", "视觉", "自然语言", "nlp", "llm", "neural", "graph"),
}


def _infer_task_type(query: str) -> str:
    low = (query or "").lower()
    best_t, best_hits = "optimize", 0
    for tname, cfg in _TASK_TYPE_RULES.items():
        hits = sum(1 for kw in cfg["keywords"] if kw in low)
        if hits > best_hits:
            best_t, best_hits = tname, hits
    return best_t


def _infer_discipline(query: str) -> str:
    low = (query or "").lower()
    best_d, best_hits = "ai-comp", 0
    for disc, kws in _DISC_KEYWORDS.items():
        hits = sum(1 for kw in kws if kw in low)
        if hits > best_hits:
            best_d, best_hits = disc, hits
    return best_d


@lru_cache(maxsize=1)
def _plot_defaults():
    """Use the kit's trusted renderer, never import scripts from the target workspace."""
    path = paths.VENDOR_SCRIPTS_DIR / "plot_utils.py"
    spec = importlib.util.spec_from_file_location("_mathagent_plot_defaults", path)
    if not spec or not spec.loader:
        raise ImportError(f"Cannot load plotting defaults from {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _rendering_plan(spec: dict[str, Any] | None, figure_name: str = "", workspace: Path | None = None) -> dict[str, Any]:
    """Read only confirmed answers, especially for target-specific comparisons."""
    from . import intake, visual

    answers = (spec or {}).get("intake", {})
    prefs = {
        key: value for key, value in answers.items()
        if key.startswith("figure_") or key in (
            "variant_targets", "diagram_engine", "diagram_style", "flow_per_problem", "editable_pptx",
            "ai_diagram_opt_in", "vision_qc_mode", "diagram_palette", "diagram_templates",
            "illustration_style", "journal_profile", "visual_profile", "reference_domain", "reference_ids",
        )
    }
    count = prefs.get("figure_variants", 1)
    targets, error = intake.normalize_variant_targets(prefs.get("variant_targets", []))
    if type(count) is not int or count < 2 or error or not targets:
        count, targets = 1, []
    types, error = intake.normalize_figure_types(prefs.get("figure_types", ["auto"]), count)
    if error:
        count, targets, types = 1, [], ["auto"]
    figures = visual.validate_figure_plan(answers)
    by_target = {name: count for name in targets}
    if figures:
        by_target = {name: row["variants"] for name, row in figures.items() if row["variants"] > 1}
        targets = list(by_target)
    if figure_name:
        names, error = intake.normalize_variant_targets([figure_name])
        if error or names != [figure_name]:
            raise ValueError(error or "Invalid figure_name")
        if figures or (count > 1 and figure_name not in targets):
            row = figures.get(figure_name, {"variants": 1, "types": ["auto"]})
            count, types = row["variants"], row["types"]
        else:
            row = {"variants": count, "types": types}
        prefs.update(figure_name=figure_name, figure_plan=row)
    prefs.update(figure_variants=count, variant_targets=targets, figure_types=types,
                 variants_by_target=by_target, default_variants=1, figures=figures)
    prefs.setdefault("diagram_style", "mono" if spec else "warm_brown")
    prefs.setdefault("diagram_palette", "auto")
    prefs["resolved_diagram_palette"] = _diagram_palette(prefs)
    prefs.setdefault("reference_domain", "auto")
    prefs.setdefault("illustration_style", "auto")
    prefs.setdefault("journal_profile", "preset_auto")
    if prefs["journal_profile"] != "preset_auto":
        renderer = _plot_defaults()
        prefs["requested_journal_width_in"] = renderer.publisher_width_in(prefs["journal_profile"])
        prefs["journal_width_in"] = renderer.project_publisher_width_in(prefs["journal_profile"], workspace)
    if spec:
        prefs["figure_reference"] = _reference_policy(answers)
        if prefs.get("figure_language", "follow_preset") == "follow_preset":
            prefs["figure_language"] = spec.get("language", "zh")
        prefs["output_formats"] = list(_plot_defaults().figure_export_formats(spec))
    elif spec is not None:
        prefs["figure_reference"] = "none"
    return prefs


def _recommended_project_palette(
    spec: dict[str, Any] | None, workspace: Path | None, discipline: str
) -> dict[str, Any] | None:
    name = (spec or {}).get("intake", {}).get("figure_palette")
    if name:
        renderer = _plot_defaults()
        pid, colors = renderer._resolve_named_palette(name, spec, workspace=workspace)
        if not pid or not colors:
            return None
        # A seed-selected CNS palette may be rotated, so its original roles do not apply.
        if name != "random" and pid in renderer.CNS_PALETTES:
            return renderer.CNS_PALETTES[pid]
        return {"id": pid, "colors": colors}
    result = get_cns_palette(f"cns:{discipline}")
    if not result.get("ok"):
        result = get_cns_palette("cns:nature")
    return result.get("palette")


def _plan_recipes(
    query: str, plan: dict[str, Any], composite: str | None, workspace: Path | None,
) -> tuple[list[dict[str, Any]], list[str]]:
    """Match explicitly requested types independently. A recipe is a reference, not a render."""
    def matches(term: str, limit: int | None = 20) -> list[dict[str, Any]]:
        return search_recipes(term, limit=limit, code_only=True, workspace=workspace)["items"]

    pinned = plan.get("figure_recipes", [])
    groups = plan.get("figure_groups", [])
    purposes = plan.get("figure_purposes", [])
    labels = [] if plan["figure_types"] == ["auto"] else plan["figure_types"]
    if pinned or groups or purposes or labels:
        candidates = matches("", None)
        if not pinned and query:
            candidates = matches(query, None) + candidates
        recipes = []
        missing = []
        if labels:
            from . import gallery

            # Resolve catalog names against the whole index first. Falling back
            # to synonyms after filtering can substitute a violin for a boxplot.
            allowed = set()
            for label in labels:
                term = label.casefold()
                ids = gallery.recipe_ids_for_label(label)
                if ids is not None:
                    items = [it for it in candidates if it["recipe"] in ids]
                else:
                    items = matches(label, None)
                if not items:
                    missing.append(label)
                    continue
                allowed.update(it["recipe"] for it in items)
                if not pinned or plan.get("figure_name"):
                    def rank(item):
                        names = [item["name"].casefold(), item["en"].casefold()]
                        return (term in names, any(n.startswith(term) for n in names),
                                any(term in n for n in names), "3d" not in names[1])

                    recipes.append(dict(max(items, key=rank), requested_type=label))
            if plan.get("figure_name"):
                return recipes, missing
            candidates = [it for it in candidates if it["recipe"] in allowed]
        if pinned:
            return candidates, missing
        # A single group can support several purposes, and vice versa. Add
        # only the missing representatives within the confirmed intersection.
        for field, selected in (("group", groups), ("fit", purposes)):
            covered = {it[field] for it in recipes}
            first = {}
            for item in candidates:
                first.setdefault(item[field], item)
            recipes.extend(first[key] for key in selected if key not in covered and key in first)
        return recipes, missing

    recipes = matches(query, max(20, plan["figure_variants"]))
    if composite:
        selected = next((item for item in recipes if item["recipe"] == composite), None)
        if selected:
            recipes.remove(selected)
            recipes.insert(0, selected)
        else:
            recipes[:0] = matches(composite, 1)
    return recipes[:max(5, plan["figure_variants"])], []


def plan_figure_pack(
    query: str,
    *,
    task_type: str = "",
    discipline: str = "",
    scene: str = "",
    include_contact_sheet: bool = False,
    figure_name: str = "",
    workspace: Path | None = None,
) -> dict[str, Any]:
    """One-stop figure router: returns triplet blueprint, recipes, CNS playbooks, templates & audited palette."""
    from . import visual, figure_research

    t_type = (task_type or "").strip().lower()
    if t_type not in _TASK_TYPE_RULES:
        t_type = _infer_task_type(query)
    disc = (discipline or "").strip().lower() or _infer_discipline(query)
    cfg = _TASK_TYPE_RULES[t_type]

    spec = config.project_spec(workspace)
    try:
        plan = _rendering_plan(spec, figure_name, workspace)
    except ValueError as exc:
        return {"ok": False, "error": str(exc), "unresolved_selections": {"figures": [str(exc)]}}
    single = plan.get("figure_layout") == "single_panel_only"
    auto = (plan["figure_types"] == ["auto"]
            and not any(plan.get(key) for key in ("figure_purposes", "figure_groups", "figure_recipes"))
            and not re.fullmatch(r"[A-Za-z]+ #\d+", query.strip()))
    triplet_ref = cfg["triplet_recipe"] if auto and not single and not (figure_name or plan["figures"]) else None
    recipes_list, missing_types = _plan_recipes(query, plan, triplet_ref, workspace)
    if triplet_ref:
        roles = dict(cfg["triplet_blueprint"])
        manifest = f"- fig_q1_{t_type}_triplet [3-panel] [RESULT+COMPARE+VALIDATE] — {triplet_ref}"
    else:
        roles = {"RESULT": "核心模型结果", "COMPARE": "基准或情景对比", "VALIDATE": "误差与稳健性检验"}
        manifest = "\n".join(f"- fig_q1_{role.lower()} [{role}] — {desc}" for role, desc in roles.items())
    if plan.get("figure_roles") == "triplet_plus_eda":
        roles["EDA"] = "数据分布与异常值探索"
        manifest += "\n- fig_q1_eda [EDA] — 数据分布与异常值探索"

    cns_res = {}
    reference_ids = plan.get("reference_ids", [])
    domain = plan["reference_domain"]
    if plan.get("figure_reference") != "none" and domain != "ai" and reference_ids:
        cns_res = search_cns_references(
            "", limit=len(reference_ids), include_contact_sheet=include_contact_sheet, workspace=workspace,
        )
    elif plan.get("figure_reference") != "none" and domain != "ai":
        for filters in (
            {"section": "results" if t_type != "mechanism" else "all",
             "pattern": cfg["cns_pattern"], "panels": 0 if single else 2},
            {},
        ):
            cns_res = search_cns_references(
                query, discipline=disc, limit=4, include_contact_sheet=include_contact_sheet,
                workspace=workspace, **filters,
            )
            if cns_res.get("returned"):
                break

    references = _selected_references(plan, cns_res.get("items", []), domain)
    pinned_templates = plan.get("diagram_templates", [])
    tpl_res = {}
    if plan.get("diagram_engine") == "tikz":
        plan["diagram_hint"] = "按已确认版心编写 TikZ 源码，图中文字沿用论文字体。编译后核对标签、箭头、印刷字号和边界。"
    elif plan.get("diagram_engine") != "ai-schematic":
        tpl_res = search_figure_templates(
            "" if pinned_templates else f"{query} {cfg['diagram_query']}", scene="" if pinned_templates else scene,
            palette=plan["resolved_diagram_palette"], limit=len(pinned_templates) or 3, workspace=workspace,
        )
    pal = _recommended_project_palette(spec, workspace, disc)
    is_cns = bool(pal and pal.get("roles"))
    target = plan.get("figure_plan", {})
    review = visual.inspect_visual(
        colors=(pal or {}).get("colors") or None, chart_types=plan["figure_types"],
        data_profile=target.get("data_profile"), series_count=target.get("series_count"),
        background="#F7F8FA" if plan.get("figure_style_custom", {}).get("bg") == "graytint" else "#FFFFFF",
    )
    review.pop("design_comparison", None)  # The project-aware comparison below supersedes open browsing.
    if plan.get("journal_width_in") and plan["journal_width_in"] < plan["requested_journal_width_in"]:
        review.setdefault("warnings", []).append(
            f"期刊目标宽度 {plan['requested_journal_width_in']:.3f} in 超出版心，"
            f"按当前可用栏宽 {plan['journal_width_in']:.3f} in 估计插图字号。")
    # Reason over the entire eligible catalogue and compare on paper only.
    # The existing recipes field still respects the number of user-authorized renders.
    comparison = figure_research.compare_designs(
        " ".join(dict.fromkeys([query, target.get("purpose", "")])).strip(),
        target.get("data_profile"), workspace=workspace, limit=max(5, plan["figure_variants"]),
    )
    if figure_name:
        manifest = f"- {figure_name} — {target.get('purpose', query)}"
        if plan["figure_types"] == ["auto"]:
            if not plan.get("figure_recipes") and not re.fullmatch(r"[A-Za-z]+ #\d+", query.strip()):
                pool = {r["recipe"]: r for r in search_recipes("", workspace=workspace,
                                                              code_only=True, limit=None)["items"]}
                ranked = [pool[item["recipe"]] for item in comparison["candidates"]]
                recipes_list = ranked if target.get("data_profile") else ranked + recipes_list
            chosen = {}
            for row in recipes_list:
                chosen.setdefault(row["group"], row)
            recipes_list = list(chosen.values())[:target["variants"]]
    elif plan["figures"]:
        manifest = "\n".join(f"- {key} — {row.get('purpose', query)}" for key, row in plan["figures"].items())

    hint = ""
    if t_type == "mechanism" and (spec is None or plan.get("figure_3d_mode") == "layered_overlay"):
        external = spec is None or plan.get("ai_diagram_opt_in") == "external_if_configured"
        base = "`mma figure gen-image --style paper-3d-clean-base`" if external else "a local base image"
        pptx = " --export-pptx" if spec is None or plan.get("editable_pptx") else ""
        hint = (f"For 2.5D/3D mechanism illustrations, use {base} -> "
                f"`mma figure grid-overlay` -> `mma figure build-3d-overlay --export-pdf{pptx}`.")
    elif t_type == "mechanism" and triplet_ref:
        roles["RESULT"] = "时空场等高线阴影或相轨迹 (advanced #44 / competition #14)"

    pal_css: dict[str, str] | None = None
    if pal:
        roles_d = pal.get("roles") or {}
        prim_c = roles_d.get("primary") or pal.get("colors") or []
        fills_c = roles_d.get("fills") or prim_c
        pal_css = {
            "--mh-palette-id": pal["id"],
            "--mh-primary": prim_c[0] if prim_c else "#0F4D92",
            "--mh-secondary": prim_c[1] if len(prim_c) > 1 else (prim_c[0] if prim_c else "#3775BA"),
            "--mh-accent": roles_d.get("accent") or (prim_c[1] if len(prim_c) > 1 else "#C84B31"),
            "--mh-neutral": roles_d.get("neutral") or "#7F7F7F",
            "--mh-surface": fills_c[0] if fills_c else "#F4F8FC",
            "--mh-border": roles_d.get("neutral") or "#CBD5E1",
            "--mh-bg": roles_d.get("background") or "#FFFFFF",
        }

    unresolved = {"figure_types": missing_types} if missing_types else {}
    if figure_name and target.get("data_profile") and not recipes_list:
        unresolved["data_profile"] = "当前数据条件没有可核验的适配图型。请检查候选排除原因或改用表格。"
    for field, key, records in (
        ("figure_recipes", "recipe", recipes_list),
        ("figure_groups", "group", recipes_list),
        ("figure_purposes", "fit", recipes_list),
        ("diagram_templates", "id", tpl_res.get("items", [])),
        ("reference_ids", "id", references),
    ):
        # Cross-project filters define an allowed set. No individual target
        # must contain every recipe requested for the entire paper.
        if figure_name and field in {"figure_recipes", "figure_groups", "figure_purposes"}:
            continue
        found = {item[key] for item in records}
        missing = [name for name in plan.get(field, []) if name not in found]
        if missing:
            unresolved[field] = missing
    if not recipes_list and (plan.get("figure_groups") or plan.get("figure_purposes")):
        unresolved["recipe_filters"] = "No recipe matches the confirmed types, layout, groups and purposes."
    detail = " · ".join(f"{key} = {', '.join(value) if isinstance(value, list) else value}"
                        for key, value in unresolved.items())
    from . import figure_argument
    requested_triplet = plan.get("figure_roles") in ("triplet_required","triplet_plus_eda")
    return {
        "ok": not unresolved,
        "evidence_planning": {"roles": figure_argument.ROLES, "required_triplet": requested_triplet,
                              "guide": "先 consult 回查原记录、基准与反例。只画能改变判断的面板。三联配方仅为示例，除非确认单明确要求。"},
        **({"error": f"Some confirmed selections are unavailable or incompatible. {detail}",
            "unresolved_selections": unresolved} if unresolved else {}),
        "query": query,
        "rendering_plan": plan,
        "visual_check": review,
        "design_comparison": comparison,
        "detected_task_type": t_type,
        "detected_discipline": disc,
        "triplet_blueprint": {
            "recommended_composite_recipe": triplet_ref,
            "roles": roles,
            "manifest_hint": (manifest if figure_name or plan["figures"] or requested_triplet
                              else "根据读者问题逐图填写，图表和面板均无数量下限。"),
        },
        "recipes": recipes_list,
        "selected_references": references,
        "cns_playbooks": ([ref for ref in references if ref["domain"] == "cns"]
                          if reference_ids else cns_res.get("items", [])),
        "cns_contact_sheet": cns_res.get("contact_sheet_path"),
        "diagram_templates": tpl_res.get("items", []),
        "recommended_palette": {
            "id": pal["id"],
            "colors": pal.get("colors", []),
            "roles": pal.get("roles", {}),
            "colorblind_safe": bool(pal.get("colorblind_safe")),
            "python_usage": f"use_cns_palette('{pal['id']}')" if is_cns else "setup_style()",
            "html_usage": f"plot_utils.cns_css_vars('{pal['id']}')" if is_cns else "",
            "css_vars": pal_css,
        } if pal else None,
        "editable_3d_hint": hint,
    }


def list_docx_profiles() -> list[dict[str, Any]]:
    out = []
    if not paths.DOCX_PROFILES_DIR.is_dir():
        return out
    for p in sorted(paths.DOCX_PROFILES_DIR.glob("*.json")):
        info = _load_json(p) or {}
        out.append({
            "id": p.stem,
            "file": p.name,
            "path": str(p),
            "name": info.get("name") or info.get("profile_name") or p.stem,
            "description": info.get("description", ""),
        })
    return out

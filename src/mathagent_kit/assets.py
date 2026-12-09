"""Asset search & retrieval: 274 chart recipes, 188 diagram templates, 2535 AI refs, 13,048 CNS refs.

Includes bilingual math-modeling synonym expansion and weighted BM25-style ranking so queries
like 'SHAP 可解释性', 'Pareto 多目标', 'ARIMA 时序', or '生态 空间演化 多面板' recall
relevant recipes, diagram templates, and CNS journal references reliably offline.
"""

from __future__ import annotations

import hashlib
import json
import math
import os
import re
import urllib.request
from pathlib import Path
from typing import Any

from . import paths, runtime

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


def search_recipes(
    query: str = "",
    *,
    category: str = "",
    fit: str = "",
    limit: int = 12,
    code_only: bool = False,
) -> dict[str, Any]:
    """Search the 274 curated matplotlib/scientific chart recipes with bilingual semantic expansion."""
    data = _load_json(paths.RECIPE_GALLERY_DIR / "index.json")
    if not isinstance(data, dict):
        return {"error": f"recipe_gallery index not found at {paths.RECIPE_GALLERY_DIR}", "items": []}

    items = data.get("items", [])
    tokens = _tokenize(query)
    cat_low = category.strip().lower()
    fit_low = fit.strip().lower()

    scored: list[tuple[float, bool, dict[str, Any]]] = []
    for item in items:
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

    scored.sort(key=lambda x: (-x[0], not x[1], str(x[2].get("recipe", ""))))
    out = []
    for sc, code_avail, item in scored[: max(1, min(limit, 50))]:
        recipe_ref = str(item.get("recipe", ""))
        slug = recipe_ref.replace(" #", "-").replace("#", "-").replace(" ", "")
        thumb = paths.RECIPE_GALLERY_DIR / "thumb" / f"{slug}.webp"
        rec_cat = str(item.get("category", ""))
        rec_num = recipe_ref.split("#")[-1].strip() if "#" in recipe_ref else ""
        out.append({
            "recipe": recipe_ref,
            "category": rec_cat,
            "number": int(rec_num) if rec_num.isdigit() else rec_num,
            "name": item.get("name", ""),
            "en": item.get("en", ""),
            "group": item.get("group", ""),
            "fit": item.get("fit", ""),
            "when": item.get("when", ""),
            "needs": item.get("needs", ""),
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
    return {
        "ok": True,
        "recipe": f"{cat} #{num_str}",
        "source_file": str(fpath),
        "thumb_path": str(thumb) if thumb.is_file() else None,
        "markdown": m.group(0).strip(),
    }


def search_figure_templates(
    query: str = "",
    *,
    scene: str = "",
    category: str = "",
    palette: str = "ink",
    limit: int = 12,
) -> dict[str, Any]:
    """Search the 188 curated diagram templates in figure_gallery with bilingual semantic expansion."""
    data = _load_json(paths.FIGURE_GALLERY_DIR / "index.json")
    if not isinstance(data, dict):
        return {"error": f"figure_gallery index not found at {paths.FIGURE_GALLERY_DIR}", "items": []}

    templates = data.get("templates", [])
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

    scored.sort(key=lambda x: (-x[0], int(x[1].get("no", 9999))))
    out = []
    for sc, tpl in scored[: max(1, min(limit, 50))]:
        tid = str(tpl.get("id", ""))
        tdir = paths.FIGURE_GALLERY_DIR / tid
        drawio_p = tdir / f"{palette}.drawio"
        html_p = tdir / f"{palette}.html"
        png_p = tdir / f"{palette}.png"
        if not png_p.is_file():
            png_p = tdir / "ink.png"
        out.append({
            "id": tid,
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
    palette: str = "ink",
    include_source: bool = True,
) -> dict[str, Any]:
    """Fetch full metadata, preview PNG path, and drawio/html/spec source for a diagram template."""
    data = _load_json(paths.FIGURE_GALLERY_DIR / "index.json") or {}
    meta = next((t for t in data.get("templates", []) if t.get("id") == template_id), None)
    tdir = paths.FIGURE_GALLERY_DIR / template_id
    if not tdir.is_dir():
        return {"ok": False, "error": f"Template '{template_id}' not found in {paths.FIGURE_GALLERY_DIR}"}

    pal = palette if (tdir / f"{palette}.png").is_file() or (tdir / f"{palette}.drawio").is_file() else "ink"
    drawio_p = tdir / f"{pal}.drawio"
    html_p = tdir / f"{pal}.html"
    png_p = tdir / f"{pal}.png"
    spec_files = sorted(tdir.glob("*.spec.json"))

    res: dict[str, Any] = {
        "ok": True,
        "id": template_id,
        "palette": pal,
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
    for p in pals:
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
        if panels > 0 and len(it_panels) < panels:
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

    scored.sort(key=lambda x: (-x[0], -int(x[1].get("y") or 0), str(x[1].get("id", ""))))
    top_slice = scored[: max(1, min(limit, 30))]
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

    sheet_path: str | None = None
    sheet_note = ""
    if include_contact_sheet and top_slice:
        import tempfile as _tf
        base_dir = (workspace.resolve() / "_tmp" / "cns_preview") if workspace else (Path(_tf.gettempdir()) / "ma_cns_preview")
        base_dir.mkdir(parents=True, exist_ok=True)
        fetched: list[tuple[dict[str, Any], Path]] = []
        for _, raw_it in top_slice[:6]:
            url = str(raw_it.get("img") or "")
            if not url:
                continue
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

    pool = []
    for it in items:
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
    workspace.mkdir(parents=True, exist_ok=True)
    dom = (domain or "auto").strip().lower()
    disc = (discipline or "").strip().lower()
    use_cns = dom == "cns" or (dom == "auto" and disc in _CNS_NON_CS_DISCIPLINES)
    fallback_note = ""
    if use_cns:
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
    cns_data = _load_cns_index()
    cns_item = (
        next((it for it in cns_data.get("items", []) if it.get("id") == ref_id), None)
        if cns_data
        else None
    )
    if cns_item is not None:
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


def plan_figure_pack(
    query: str,
    *,
    task_type: str = "",
    discipline: str = "",
    scene: str = "",
    include_contact_sheet: bool = False,
    workspace: Path | None = None,
) -> dict[str, Any]:
    """One-stop figure router: returns triplet blueprint, recipes, CNS playbooks, templates & audited palette."""
    t_type = (task_type or "").strip().lower()
    if t_type not in _TASK_TYPE_RULES:
        t_type = _infer_task_type(query)
    disc = (discipline or "").strip().lower() or _infer_discipline(query)
    cfg = _TASK_TYPE_RULES[t_type]

    # 1. Recipes (always promote task's golden triplet composite recipe to index 0)
    rec_res = search_recipes(query, limit=6, code_only=True)
    recipes_list = list(rec_res.get("items", []))
    triplet_ref = cfg["triplet_recipe"]
    existing_idx = next((i for i, it in enumerate(recipes_list) if it.get("recipe") == triplet_ref), None)
    if existing_idx is not None:
        if existing_idx > 0:
            recipes_list.insert(0, recipes_list.pop(existing_idx))
    else:
        t_cat, t_num = triplet_ref.split("#")
        t_code = get_recipe_code(t_cat.strip(), int(t_num.strip()))
        if t_code.get("ok"):
            recipes_list.insert(0, {
                "recipe": triplet_ref,
                "category": t_cat.strip(),
                "number": int(t_num.strip()),
                "name": f"{t_type} 三件套黄金组合模板",
                "code_available": True,
                "thumb_path": t_code.get("thumb_path"),
            })

    # 2. CNS multi-panel layout playbooks (with optional 3x2 contact sheet)
    cns_res = search_cns_references(
        query,
        section="results" if t_type != "mechanism" else "all",
        discipline=disc,
        pattern=cfg["cns_pattern"],
        panels=2,
        limit=4,
        include_contact_sheet=include_contact_sheet,
        workspace=workspace,
    )
    if cns_res.get("returned", 0) == 0:
        cns_res = search_cns_references(
            query,
            discipline=disc,
            limit=4,
            include_contact_sheet=include_contact_sheet,
            workspace=workspace,
        )

    # 3. HTML/Draw.io diagram templates
    tpl_res = search_figure_templates(f"{query} {cfg['diagram_query']}", scene=scene, limit=3)

    # 4. Offline WCAG/grayscale-audited CNS palette
    pal_res = get_cns_palette(f"cns:{disc}")
    if not pal_res.get("ok"):
        pal_res = get_cns_palette("cns:nature")
    pal = pal_res.get("palette") if pal_res.get("ok") else None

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

    return {
        "ok": True,
        "query": query,
        "detected_task_type": t_type,
        "detected_discipline": disc,
        "triplet_blueprint": {
            "recommended_composite_recipe": triplet_ref,
            "roles": cfg["triplet_blueprint"],
            "manifest_hint": f"- fig_q1_{t_type}_triplet [3-panel] [RESULT+COMPARE+VALIDATE] — {triplet_ref}",
        },
        "recipes": recipes_list[:5],
        "cns_playbooks": cns_res.get("items", [])[:4],
        "cns_contact_sheet": cns_res.get("contact_sheet_path"),
        "diagram_templates": tpl_res.get("items", [])[:3],
        "recommended_palette": {
            "id": pal["id"],
            "colors": pal.get("colors", []),
            "roles": pal.get("roles", {}),
            "colorblind_safe": bool(pal.get("colorblind_safe")),
            "python_usage": f"use_cns_palette('{pal['id']}')",
            "html_usage": f"plot_utils.cns_css_vars('{pal['id']}')",
            "css_vars": pal_css,
        } if pal else None,
        "editable_3d_hint": (
            "For 2.5D/3D mechanism illustrations, use `mma figure gen-image --style paper-3d-clean-base` -> "
            "`mma figure grid-overlay` -> `mma figure build-3d-overlay --export-pdf --export-pptx`."
        ) if t_type == "mechanism" else "",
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

"""Competition workspace scaffolding (replaces proprietary backend workspace initialization)."""

from __future__ import annotations

import json
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from . import config, paths, progress

_OFFICIAL_RULES_CACHE: dict[str, dict[str, Any]] | None = None


def load_official_rules() -> dict[str, dict[str, Any]]:
    """Load verified 2025-2026 official contest rules for all 23 presets."""
    global _OFFICIAL_RULES_CACHE
    if _OFFICIAL_RULES_CACHE is None:
        if paths.CONTEST_RULES_FILE.is_file():
            try:
                data = json.loads(paths.CONTEST_RULES_FILE.read_text(encoding="utf-8"))
                raw = data.get("presets") if isinstance(data, dict) else {}
                _OFFICIAL_RULES_CACHE = raw if isinstance(raw, dict) else {}
            except Exception:
                _OFFICIAL_RULES_CACHE = {}
        else:
            _OFFICIAL_RULES_CACHE = {}
    return _OFFICIAL_RULES_CACHE


def get_preset_official_rules(preset_id: str) -> dict[str, Any]:
    return dict(load_official_rules().get(preset_id, {}))


def get_all_presets_with_rules() -> dict[str, dict[str, Any]]:
    rules_map = load_official_rules()
    out: dict[str, dict[str, Any]] = {}
    for pid, spec in PRESETS.items():
        merged = dict(spec)
        if pid in rules_map:
            merged["official_rules"] = rules_map[pid]
        out[pid] = merged
    return out

PRESETS: dict[str, dict[str, Any]] = {
    "cumcm": {
        "name": "高教社杯全国大学生数学建模竞赛（LaTeX 中文）",
        "scene": "国赛",
        "lang": "zh",
        "mode": "latex",
        "tex_engine": "xelatex",
        "latex_template": "zh/cumcm",
        "docx_profile": "competition_zh.json",
        "recommended_skills": [
            "comp-prob-analysis", "comp-modeling", "comp-code",
            "paper-figure", "paper-figure-html", "comp-paper-zh", "comp-compile-zh",
        ],
    },
    "cumcm-docx": {
        "name": "高教社杯全国大学生数学建模竞赛（Word docx 中文）",
        "scene": "国赛",
        "lang": "zh",
        "mode": "docx",
        "tex_engine": None,
        "latex_template": None,
        "docx_profile": "competition_zh.json",
        "recommended_skills": [
            "comp-prob-analysis", "comp-modeling", "comp-code",
            "paper-figure", "paper-figure-html", "comp-paper-zh-docx", "docx-format-check",
        ],
    },
    "mcm": {
        "name": "MCM/ICM 美国大学生数学建模竞赛（LaTeX 英文）",
        "scene": "美赛",
        "lang": "en",
        "mode": "latex",
        "tex_engine": "pdflatex",
        "latex_template": "en/mcm",
        "docx_profile": "competition_mcm.json",
        "recommended_skills": [
            "comp-prob-analysis", "comp-modeling", "comp-code",
            "paper-figure", "paper-figure-html", "comp-paper-en", "comp-compile-en",
        ],
    },
    "mcm-docx": {
        "name": "MCM/ICM 美国大学生数学建模竞赛（Word docx 英文）",
        "scene": "美赛",
        "lang": "en",
        "mode": "docx",
        "tex_engine": None,
        "latex_template": None,
        "docx_profile": "competition_mcm.json",
        "recommended_skills": [
            "comp-prob-analysis", "comp-modeling", "comp-code",
            "paper-figure", "paper-figure-html", "comp-paper-en-docx", "docx-format-check",
        ],
    },
    "huawei": {
        "name": "华为杯中国研究生数学建模竞赛（LaTeX 中文）",
        "scene": "华为杯",
        "lang": "zh",
        "mode": "latex",
        "tex_engine": "xelatex",
        "latex_template": "zh/huawei",
        "docx_profile": "competition_zh.json",
        "recommended_skills": [
            "comp-prob-analysis", "comp-modeling", "comp-code",
            "paper-figure", "paper-figure-html", "comp-paper-huawei-zh", "comp-compile-zh",
        ],
    },
    "huawei-docx": {
        "name": "华为杯中国研究生数学建模竞赛（Word docx 中文）",
        "scene": "华为杯",
        "lang": "zh",
        "mode": "docx",
        "tex_engine": None,
        "latex_template": None,
        "docx_profile": "competition_zh.json",
        "recommended_skills": [
            "comp-prob-analysis", "comp-modeling", "comp-code",
            "paper-figure", "paper-figure-html", "comp-paper-huawei-zh-docx", "docx-format-check",
        ],
    },
    "mathorcup": {
        "name": "MathorCup 数学应用挑战赛（LaTeX 中文）",
        "scene": "MathorCup",
        "lang": "zh",
        "mode": "latex",
        "tex_engine": "xelatex",
        "latex_template": "zh/mathorcup",
        "docx_profile": "competition_mathorcup.json",
        "recommended_skills": [
            "comp-prob-analysis", "comp-modeling", "comp-code",
            "paper-figure", "paper-figure-html", "comp-paper-zh", "comp-compile-zh",
        ],
    },
    "mathorcup-docx": {
        "name": "MathorCup 数学应用挑战赛（Word docx 中文）",
        "scene": "MathorCup",
        "lang": "zh",
        "mode": "docx",
        "tex_engine": None,
        "latex_template": None,
        "docx_profile": "competition_mathorcup.json",
        "recommended_skills": [
            "comp-prob-analysis", "comp-modeling", "comp-code",
            "paper-figure", "paper-figure-html", "comp-paper-zh-docx", "docx-format-check",
        ],
    },
    "mathorcup-bigdata": {
        "name": "MathorCup 大数据竞赛（LaTeX 中文）",
        "scene": "MathorCup",
        "lang": "zh",
        "mode": "latex",
        "tex_engine": "xelatex",
        "latex_template": "zh/mathorcup_bigdata",
        "docx_profile": "competition_mathorcup.json",
        "bigdata": True,
        "recommended_skills": [
            "comp-prob-analysis", "comp-modeling", "comp-code",
            "paper-figure", "paper-figure-html", "comp-paper-zh", "comp-compile-zh",
        ],
    },
    "apmcm": {
        "name": "APMCM 亚太地区大学生数学建模竞赛（LaTeX 英文）",
        "scene": "其他杯赛",
        "lang": "en",
        "mode": "latex",
        "tex_engine": "pdflatex",
        "latex_template": "en/apmcm",
        "docx_profile": "competition_en.json",
        "recommended_skills": [
            "comp-prob-analysis", "comp-modeling", "comp-code",
            "paper-figure", "paper-figure-html", "comp-paper-en", "comp-compile-en",
        ],
    },
    "apmcm-docx": {
        "name": "APMCM 亚太地区大学生数学建模竞赛（Word docx 英文）",
        "scene": "其他杯赛",
        "lang": "en",
        "mode": "docx",
        "tex_engine": None,
        "latex_template": None,
        "docx_profile": "competition_en.json",
        "recommended_skills": [
            "comp-prob-analysis", "comp-modeling", "comp-code",
            "paper-figure", "paper-figure-html", "comp-paper-en-docx", "docx-format-check",
        ],
    },
    "apmcm-zh": {
        "name": "APMCM 亚太杯中文赛（LaTeX 中文）",
        "scene": "其他杯赛",
        "lang": "zh",
        "mode": "latex",
        "tex_engine": "xelatex",
        "latex_template": "zh/apmcm_zh",
        "docx_profile": "competition_zh.json",
        "recommended_skills": [
            "comp-prob-analysis", "comp-modeling", "comp-code",
            "paper-figure", "paper-figure-html", "comp-paper-zh", "comp-compile-zh",
        ],
    },
    "stats": {
        "name": "全国大学生统计建模大赛（LaTeX 中文）",
        "scene": "统计建模",
        "lang": "zh",
        "mode": "latex",
        "tex_engine": "xelatex",
        "latex_template": "zh/stats",
        "docx_profile": "stats_zh.json",
        "recommended_skills": [
            "comp-stats-topic", "comp-stats-analysis",
            "paper-figure", "paper-figure-html", "comp-paper-zh", "comp-compile-zh",
        ],
    },
    "stats-docx": {
        "name": "全国大学生统计建模大赛（Word docx 中文）",
        "scene": "统计建模",
        "lang": "zh",
        "mode": "docx",
        "tex_engine": None,
        "latex_template": None,
        "docx_profile": "stats_zh.json",
        "recommended_skills": [
            "comp-stats-topic", "comp-stats-analysis",
            "paper-figure", "paper-figure-html", "comp-paper-zh-docx", "docx-format-check",
        ],
    },
    "shuweibei": {
        "name": "数维杯数学建模竞赛（LaTeX 中文）",
        "scene": "其他杯赛",
        "lang": "zh",
        "mode": "latex",
        "tex_engine": "xelatex",
        "latex_template": "zh/shuweibei",
        "docx_profile": "competition_zh.json",
        "recommended_skills": [
            "comp-prob-analysis", "comp-modeling", "comp-code",
            "paper-figure", "paper-figure-html", "comp-paper-zh", "comp-compile-zh",
        ],
    },
    "diangongbei": {
        "name": "电工杯数学建模竞赛（LaTeX 中文）",
        "scene": "电工杯",
        "lang": "zh",
        "mode": "latex",
        "tex_engine": "xelatex",
        "latex_template": "zh/diangongbei",
        "docx_profile": "competition_zh.json",
        "recommended_skills": [
            "comp-prob-analysis", "comp-modeling", "comp-code",
            "paper-figure", "paper-figure-html", "comp-paper-zh", "comp-compile-zh",
        ],
    },
    "wuyi": {
        "name": "五一数学建模竞赛（LaTeX 中文）",
        "scene": "其他杯赛",
        "lang": "zh",
        "mode": "latex",
        "tex_engine": "xelatex",
        "latex_template": "zh/wuyi",
        "docx_profile": "competition_zh.json",
        "recommended_skills": [
            "comp-prob-analysis", "comp-modeling", "comp-code",
            "paper-figure", "paper-figure-html", "comp-paper-zh", "comp-compile-zh",
        ],
    },
    "changsanjiao": {
        "name": "长三角数学建模竞赛（LaTeX 中文）",
        "scene": "其他杯赛",
        "lang": "zh",
        "mode": "latex",
        "tex_engine": "xelatex",
        "latex_template": "zh/changsanjiao",
        "docx_profile": "competition_zh.json",
        "recommended_skills": [
            "comp-prob-analysis", "comp-modeling", "comp-code",
            "paper-figure", "paper-figure-html", "comp-paper-zh", "comp-compile-zh",
        ],
    },
    "dongsansheng": {
        "name": "东北三省数学建模联赛（LaTeX 中文）",
        "scene": "其他杯赛",
        "lang": "zh",
        "mode": "latex",
        "tex_engine": "xelatex",
        "latex_template": "zh/dongsansheng",
        "docx_profile": "competition_zh.json",
        "recommended_skills": [
            "comp-prob-analysis", "comp-modeling", "comp-code",
            "paper-figure", "paper-figure-html", "comp-paper-zh", "comp-compile-zh",
        ],
    },
    "huashubei": {
        "name": "华数杯全国大学生数学建模竞赛（LaTeX 中文）",
        "scene": "其他杯赛",
        "lang": "zh",
        "mode": "latex",
        "tex_engine": "xelatex",
        "latex_template": "zh/huashubei",
        "docx_profile": "competition_zh.json",
        "recommended_skills": [
            "comp-prob-analysis", "comp-modeling", "comp-code",
            "paper-figure", "paper-figure-html", "comp-paper-zh", "comp-compile-zh",
        ],
    },
    "huazhong": {
        "name": "华中杯大学生数学建模挑战赛（LaTeX 中文）",
        "scene": "其他杯赛",
        "lang": "zh",
        "mode": "latex",
        "tex_engine": "xelatex",
        "latex_template": "zh/huazhong",
        "docx_profile": "competition_zh.json",
        "recommended_skills": [
            "comp-prob-analysis", "comp-modeling", "comp-code",
            "paper-figure", "paper-figure-html", "comp-paper-zh", "comp-compile-zh",
        ],
    },
    "default-zh": {
        "name": "通用数学建模中文论文（LaTeX 中文）",
        "scene": "其他杯赛",
        "lang": "zh",
        "mode": "latex",
        "tex_engine": "xelatex",
        "latex_template": "zh/default",
        "docx_profile": "competition_zh.json",
        "recommended_skills": [
            "comp-prob-analysis", "comp-modeling", "comp-code",
            "paper-figure", "paper-figure-html", "comp-paper-zh", "comp-compile-zh",
        ],
    },
    "default-en": {
        "name": "General Mathematical Modeling Paper (LaTeX English)",
        "scene": "其他杯赛",
        "lang": "en",
        "mode": "latex",
        "tex_engine": "pdflatex",
        "latex_template": "en/default",
        "docx_profile": "competition_en.json",
        "recommended_skills": [
            "comp-prob-analysis", "comp-modeling", "comp-code",
            "paper-figure", "paper-figure-html", "comp-paper-en", "comp-compile-en",
        ],
    },
}


def _copy_tree_no_overwrite(src: Path, dst: Path) -> list[str]:
    copied: list[str] = []
    if not src.is_dir():
        return copied
    for item in src.rglob("*"):
        if item.is_dir() or "__pycache__" in item.parts or item.suffix == ".pyc":
            continue
        rel = item.relative_to(src)
        target = dst / rel
        if not target.exists():
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(item, target)
            copied.append(str(rel))
    return copied


def _populate_utils(workspace: Path) -> tuple[list[str], list[str]]:
    """Populate workspace/_utils/ and workspace/_templates/ so modeling skills work out of the box."""
    utils_dir = workspace / "_utils"
    utils_dir.mkdir(parents=True, exist_ok=True)
    init_file = utils_dir / "__init__.py"
    if not init_file.exists():
        init_file.write_text("# Auto-generated by mathagent-modeling-kit\n", encoding="utf-8")

    copied = _copy_tree_no_overwrite(paths.VENDOR_SCRIPTS_DIR, utils_dir)
    for tool_name in (
        "screenshot_capture.py",
        "vision_ledger.py",
        "ref_pick.py",
        "gpt_image.py",
        "data_fig_vision_check.py",
        "drawio_vision_check.py",
        "tikz_vision_check.py",
        "reviewer_client.py",
        "scholar_fetch.py",
        "arxiv_fetch.py",
        "docx_export.py",
        "docx_precheck.py",
        "docx_text.py",
        "docx_template_analyze.py",
        "docx_template_fill.py",
        "markdown_utils.py",
        "count_chapter_words.py",
        "academic_writing_check.py",
        "trusted_gateway_config.py",
        "template_ingest.py",
        "venue_submission_check.py",
    ):
        src = paths.VENDOR_TOOLS_DIR / tool_name
        dst = utils_dir / tool_name
        if src.is_file() and not dst.exists():
            shutil.copy2(src, dst)
            copied.append(tool_name)

    # Sync HTML figure templates & html_pdf_check.py into workspace/_templates/
    html_tpl_src = paths.SKILLS_DIR / "pack-modeling-figures" / "paper-figure-html" / "templates"
    tpl_copied = _copy_tree_no_overwrite(html_tpl_src, workspace / "_templates")
    html_check_src = paths.SKILLS_DIR / "pack-modeling-figures" / "paper-figure-html" / "tools" / "html_pdf_check.py"
    if html_check_src.is_file() and not (utils_dir / "html_pdf_check.py").exists():
        shutil.copy2(html_check_src, utils_dir / "html_pdf_check.py")
        copied.append("html_pdf_check.py")

    # Sync offline audited CNS palettes into workspace/_utils/ so plot_utils works 100% offline
    cns_pal_src = paths.CNS_GALLERY_DIR / "cns_palettes.json"
    if cns_pal_src.is_file() and not (utils_dir / "cns_palettes.json").exists():
        shutil.copy2(cns_pal_src, utils_dir / "cns_palettes.json")
        copied.append("cns_palettes.json")

    # Sync verified pure-Python reusable modeling algorithms into workspace/_utils/algorithms/
    algo_copied = _copy_tree_no_overwrite(paths.VENDOR_ALGORITHMS_DIR, utils_dir / "algorithms")
    copied.extend(f"algorithms/{p}" for p in algo_copied)

    return copied, tpl_copied


def _ingest_data_source(data_source: str, data_dir: Path) -> list[str]:
    """Copy local problem statement / dataset files referenced by --data-source into workspace/data/."""
    if not data_source or not data_source.strip():
        return []
    src = Path(data_source).expanduser()
    if not src.exists():
        return []
    src_res = src.resolve()
    dst_res = data_dir.resolve()
    if src_res == dst_res:
        return []
    try:
        src_res.relative_to(dst_res)
        return []  # Already inside workspace/data
    except ValueError:
        pass
    if src_res.is_file():
        target = dst_res / src_res.name
        if not target.exists():
            dst_res.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src_res, target)
            return [src_res.name]
        return []
    if src_res.is_dir():
        return _copy_tree_no_overwrite(src_res, dst_res)
    return []


def _build_agent_guide(
    preset_id: str,
    spec: dict[str, Any],
    title: str,
    *,
    fast_mode: bool = False,
    bigdata: bool = False,
    stats_mode: bool = False,
    problem_scope: str = "",
) -> str:
    mode = spec["mode"]
    lang = spec["lang"]
    scene = spec["scene"]
    is_docx = mode == "docx"

    mode_rules = (
        f"""### Word (DOCX) 写作铁律
- 主稿写到 `paper/main.md`，**严禁**写 `\\documentclass` / `\\section{{}}` 等 LaTeX 壳。
- 所有图表**只输出高分辨率 PNG（≥350 DPI）**，不嵌入 PDF；结果表格输出 Markdown 三线表（`.md`）。
- 块公式独占一对 `$$ ... $$` 并编号 `\\tag{{1}}`；代码 ≥3 行必须用 fenced code block。
- 关键词写成 `**关键词**：词1, 词2`（冒号在 `**` 外面）。
- 导出前运行：`mma docx precheck paper/main.md`，导出运行：`mma docx export --source paper/main.md --output paper/main.docx --profile {spec['docx_profile']} --workspace .`
"""
        if is_docx
        else f"""### LaTeX 写作与编译铁律
- 主稿位于 `paper/main.tex`（已预置 `{spec['latex_template']}` 官方模板与字体），编译引擎：`{spec['tex_engine']}`。
- 数据图优先输出矢量 PDF（300+ DPI 兜底 PNG），脚本开头统一 `from _utils.plot_utils import setup_style, save_fig; setup_style()`。
- 编译与排错运行：`mma compile . --engine {spec['tex_engine']}`。
"""
    )

    lang_rules = (
        "- 本项目为**中文竞赛论文**：图表坐标轴、图例、标注、题注一律使用中文（仅变量符号与 SI 单位保留英文/LaTeX）。"
        if lang == "zh"
        else "- This is an **English competition paper**: all figure labels, legends, annotations, and captions must be in English."
    )

    skills_str = " → ".join(f"`{s}`" for s in spec["recommended_skills"])
    mma_cmd = str(paths.KIT_ROOT / "mma.cmd")

    # Structured runtime flags (primary truth is .mh/writing_spec.json; mirrored here for legacy skill compatibility)
    compat_lines = [f"- preset: `{preset_id}`"]
    if preset_id.startswith("mcm"):
        compat_lines.append("- template: comp_mcm")
    elif preset_id.startswith("mathorcup-bigdata"):
        compat_lines.append("- template: comp_mathorcup_bigdata")
    elif preset_id.startswith("mathorcup"):
        compat_lines.append("- template: comp_mathorcup")
    elif preset_id.startswith("cumcm"):
        compat_lines.append("- template: comp_cumcm")
    if fast_mode:
        compat_lines.append("- `MH_FAST_MODE=1`")
    if bigdata:
        compat_lines.append("- `MH_BIGDATA=1`")
    if stats_mode:
        compat_lines.append("- `MH_STATS_MODE=1`")
    if problem_scope:
        compat_lines.append(f"<!-- MH_PROBLEM_SCOPE={problem_scope} -->")
        compat_lines.append(f"- 只做其中几问：`{problem_scope}`")
    compat_block = "\n".join(compat_lines)

    official_rules = get_preset_official_rules(preset_id)
    rules_lines = []
    if official_rules:
        if official_rules.get("official_site"):
            rules_lines.append(f"- **官网与核对年份**：{official_rules['official_site']}（{official_rules.get('checked_year', '2025-2026')}）")
        limits = []
        if official_rules.get("total_page_limit"):
            limits.append(f"总页数 ≤ {official_rules['total_page_limit']} 页")
        if official_rules.get("body_page_limit"):
            limits.append(f"正文 ≤ {official_rules['body_page_limit']} 页")
        if official_rules.get("char_limit"):
            limits.append(f"正文字符数（计空格）≤ {official_rules['char_limit']:,} 字")
        if official_rules.get("plagiarism_limit_pct"):
            limits.append(f"查重 ≤ {official_rules['plagiarism_limit_pct']}%")
        if official_rules.get("aigc_limit_pct"):
            limits.append(f"AIGC ≤ {official_rules['aigc_limit_pct']}%")
        if limits:
            rules_lines.append(f"- **官方硬指标**：{' | '.join(limits)}")
        if official_rules.get("ai_disclosure") in ("required", "required_exempt_from_page_limit"):
            extra_ai = "（独立附于文末且不计入 25 页上限）" if official_rules["ai_disclosure"] == "required_exempt_from_page_limit" else "（必写，即使未使用也须声明）"
            rules_lines.append(f"- **AI 使用声明**：**强制要求**{extra_ai}")
        if official_rules.get("typography"):
            rules_lines.append(f"- **排版与匿名要求**：{official_rules['typography']}")
        if official_rules.get("deliverables"):
            rules_lines.append("- **官方交付清单**：" + "；".join(official_rules["deliverables"]))
    official_block = ("\n## 官方赛项规则与硬红线（2025–2026 核定）\n" + "\n".join(rules_lines) + "\n") if rules_lines else ""

    return f"""# 数学建模竞赛工作区指南（MathAgent Modeling Kit）

- **题目 / 项目**：{title or "（待填写）"}
- **竞赛预设**：`{preset_id}` — {spec['name']}
- **场景**：`{scene}` | **语言**：`{lang}` | **输出格式**：`{mode}`
- **推荐技能链路**：{skills_str}

> 若 `mma` 未加入 PATH，可直接调用 `{mma_cmd}`（或 `python -m mathagent_kit.cli`）。
> 权威工作区规格存储于 `.mh/writing_spec.json`，下方同步镜像为兼容标记。

## 工作区运行标记（同步自 `.mh/writing_spec.json`）
{compat_block}

## 常用统一命令（所有通用 Agent 均可通过 Shell 调用）

```bash
# 0. 启动实时可视化成果与进度预览台（返回 http://127.0.0.1:<port>/ 供随时预览图表/文档/进度）
mma preview . --background

# 1. 使用内置科学计算 Python 运行一切建模与绘图脚本（含 numpy/scipy/pandas/sympy/matplotlib/pulp/cvxpy/ortools/pymoo/statsmodels/torch）
#    可直接复用 32 个已验证纯 Python 核心算法模块：from _utils.algorithms import topsis_score, entropy_weights, ahp_weights, sobol_saltelli_indices, did_twfe, ...
mma python code/solve_q1.py
mma python figures/gen_fig_1.py

# 1.5 数学建模方法论知识库 (96 套 HMML-Lite 方法卡) · L1 目录浏览 · 6 维分面路由 · 算法 API 契约 · 风险探测 · 审批与台账
mma model catalog
mma model recommend "多目标路径优化 碳排放" --objective-count multi --decision-type routing_sequence --workspace .
mma model algo-list
mma model algo-spec dea_ccr_efficiency
mma model probe --workspace .
mma model sanity --workspace .
mma decide list --workspace .
mma decide choose q1_model opt_a --rationale "满足多目标约束且可解释性强" --workspace .
mma exp log q1 baseline opt_lp --metrics '{{"total_cost": 12500.0, "runtime_s": 0.42}}' --code-file code/q1_base.py --workspace .
mma exp log q1 improved opt_milp_nsga2 --metrics '{{"total_cost": 10840.0, "runtime_s": 4.15}}' --code-file code/q1_imp.py --workspace .
mma exp compare q1 --primary-metric total_cost --workspace .
mma exp promote q1_improved_002 --workspace .
mma verify claims --workspace .
mma eval run --workspace .
mma eval retrieval

# 2. 实时汇报阶段进度（自动刷新 PROGRESS.md 与 Web 预览台；每阶段开始与结束务必调用）
mma progress set analysis running --note "开始拆解赛题与数据探索"
mma progress set modeling running --note "建立主模型与约束推导"
mma status .

# 3. 查数据图配方（274 套，含 156 套顶刊 journal 与 #41–#44 三件套组合图配方）与提取完整绘图代码
mma recipe search "折线图 置信区间"
mma recipe get advanced 41

# 3.5 一站式配图路由（一次返回 [RESULT]+[COMPARE]+[VALIDATE] 三件套蓝图 + 配方 + CNS 多面板剧本 + 审计色卡）
mma figure recommend "多目标路径优化 碳排放 灵敏度" --scene {scene}

# 3.6 离线检索 13,048 条 CNS 顶刊多面板版式剧本与 WCAG/灰度审计色板
mma cns search "能源 空间演化" --panels 3 --contact-sheet --workspace .
mma cns palettes --colorblind-only

# 4. 查流程/架构图模板（188 套，按竞赛场景筛选）+ 原生可编辑 PPTX 导出 + A/B 选优
mma figure search "总览" --scene {scene}
mma figure get overview-competition --palette ink
mma figure export-pptx figures/fig_roadmap.html
mma figure list-ab --workspace .
mma figure pick-ab fig_roadmap B --workspace .

# 4.5 可编辑分层 3D 科研机制图 & AI 示意图分级打分自动重绘
mma figure gen-image --style paper-3d-clean-base --prompt "..." --output figures/base_mech.png
mma figure gen-image --auto-refine --doc-type competition --max-retries 2 --prompt "..." --output figures/fig_ai_schematic.png
mma figure grid-overlay figures/base_mech.png
mma figure build-3d-overlay figures/fig_mech_spec.json --export-pdf --export-pptx

# 5. 抽取顶会构图参考图（2,535 AI + CC-BY CNS 跨学科分流，支持语义 --query 与拓扑 --layout）
mma ref candidates fig_arch_overview --workspace . --kind architecture --shape wide --query "架构 双流" --layout twin_streams

# 6. 文献检索与真实 BibTeX 获取（严禁编造参考文献）
mma scholar bibtex "your topic" --max 5
mma arxiv search "your topic" --max 5

# 7. 阶段质量门禁（每完成一个阶段必跑，自动记录验收结果并更新进度看板）
mma gate modeling --workspace .
mma gate code --workspace .
mma gate figures --workspace .
mma gate writing --workspace .
mma gate compile --workspace .
```

## 格式与语言规范
{lang_rules}

{mode_rules}{official_block}
## 变更牵连同步与弹性作图铁律
- **改一处必查牵连**：凡修改参数、模型、代码结果或论文章节后，必须运行 `mma impact check --workspace .`（MCP `check_change_impact`），核对摘要、符号表、表格、图表、结论是否同步更新。
- **弹性作图与备选图挑选（n ≤ m ≤ n+5）**：核心主图（n 张）落入 `figures/`，AI 可额外生成 1–5 张高价值备选图放入 `figures/_optional/`；请引导用户在预览台对比并确认要将哪些备选图「采纳进论文」后再编入正文。

## 关键产物约定
- `data/`：赛题原文与原始附件数据（脚本同时兼容 `user_data/`）
- `PROBLEM_ANALYSIS.md` + `SUBPROBLEM_DAG.json` + `PARAMETER_SOURCES.json`：赛题拆解、子问题依赖 DAG、变量定义与 L1–L4 参数溯源台账（统计建模为 `TOPIC_PLAN.md`）
- `DECISION_LOG.md`：关键建模决策审批日志（Human Gate：候选方案对比与定稿依据，同步至 Web 预览台）
- `MODELING_REPORT.md` + `MODEL_RISK_PROBE.json` + `MATH_SANITY_SPEC.json`：逐问数学模型、6 维风险探测报告与 SymPy 量纲/守恒校验规格
- `code/` + `EXPERIMENT_LEDGER.jsonl`：可复现求解脚本、Baseline/Improved/Final 逐问实验台账与 JSON/CSV 数值结果（禁止在论文中编造数字）
- `figures/`：所有图表与 `FIGURE_REPORT.md`、`figures/FIGURE_SOURCES.json`、`figures/problem_*_arena.json`
- `CLAIM_TRACE.md`：论文核心结论数字 ↔ `run_id` ↔ JSON 键位双向溯源表
- `paper/`：`{'main.md 与 main.docx' if is_docx else 'main.tex 与 main.pdf'}`
"""


def init_workspace(
    workspace_dir: Path,
    preset: str = "cumcm",
    *,
    title: str = "",
    copy_utils: bool = True,
    figure_style: str = "academic",
    diagram_engine: str = "html",
    run_mode: str = "auto",
    preview_mode: str = "silent",
    preview_port: int | None = None,
    subagent_mode: str = "auto",
    start_preview: bool = False,
    data_source: str = "",
    fast_mode: bool = False,
    bigdata: bool = False,
    problem_scope: str = "",
    copy_data: bool = True,
) -> dict[str, Any]:
    """Initialize a competition workspace ready for any coding agent (Antigravity / DSH / Claude / Codex / Cursor)."""
    if preset not in PRESETS:
        raise ValueError(f"Unknown preset '{preset}'. Valid presets: {sorted(PRESETS)}")

    spec = PRESETS[preset]
    official_rules = get_preset_official_rules(preset)
    ws = workspace_dir.resolve()
    ws.mkdir(parents=True, exist_ok=True)
    for sub in ("data", "code", "figures", "figures/_optional", "paper", ".mh"):
        (ws / sub).mkdir(parents=True, exist_ok=True)

    is_bigdata = bool(bigdata or spec.get("bigdata", False))
    is_stats = preset.startswith("stats")
    scope_clean = ",".join(x.strip() for x in (problem_scope or "").split(",") if x.strip())
    eff_port = int(preview_port) if (preview_port and 1024 <= int(preview_port) <= 65535) else config.default_preview_port()
    eff_subagent = subagent_mode if subagent_mode in ("off", "auto", "parallel") else "auto"
    preview_url = f"http://127.0.0.1:{eff_port}/"

    copied_template: list[str] = []
    if spec["latex_template"]:
        tpl_src = paths.LATEX_TEMPLATES_DIR / spec["latex_template"]
        copied_template = _copy_tree_no_overwrite(tpl_src, ws / "paper")
    else:
        main_md = ws / "paper" / "main.md"
        if not main_md.exists():
            heading = title or "论文题目"
            if spec["lang"] == "zh":
                main_md.write_text(
                    f"# {heading}\n\n## 摘要\n\n（待撰写）\n\n**关键词**：关键词1, 关键词2, 关键词3\n\n## 一、问题重述\n\n",
                    encoding="utf-8",
                )
            else:
                main_md.write_text(
                    f"# {heading}\n\n## Summary\n\n(To be written)\n\n**Keywords**: keyword1, keyword2, keyword3\n\n## 1 Introduction\n\n",
                    encoding="utf-8",
                )
            copied_template.append("main.md")

    copied_utils: list[str] = []
    copied_html_tpls: list[str] = []
    if copy_utils:
        copied_utils, copied_html_tpls = _populate_utils(ws)

    copied_data: list[str] = []
    if copy_data and data_source:
        copied_data = _ingest_data_source(data_source, ws / "data")

    writing_spec = {
        "schema_version": 3,
        "preset": preset,
        "name": spec["name"],
        "scene": spec["scene"],
        "language": spec["lang"],
        "output_mode": spec["mode"],
        "tex_engine": spec["tex_engine"],
        "docx_profile": spec["docx_profile"],
        "official_rules": official_rules,
        "title": title,
        "figure_style": figure_style,
        "diagram_engine": diagram_engine,
        "ab_diagram_mode": "off" if fast_mode else "key_only",
        "optional_figure_budget": 5,
        "run_mode": run_mode,
        "subagent_mode": eff_subagent,
        "fast_mode": bool(fast_mode),
        "bigdata": is_bigdata,
        "stats_mode": is_stats,
        "problem_scope": scope_clean,
        "preview_port": eff_port,
        "preview_url": preview_url,
        "preview_mode": "silent_port",
        "auto_open_preview_on_artifact": False,
        "data_source": data_source,
        "data_dirs": ["data", "user_data"],
        "kit_root": str(paths.KIT_ROOT),
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    (ws / ".mh" / "writing_spec.json").write_text(
        json.dumps(writing_spec, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    guide_md = _build_agent_guide(
        preset,
        spec,
        title,
        fast_mode=fast_mode,
        bigdata=is_bigdata,
        stats_mode=is_stats,
        problem_scope=scope_clean,
    )
    extra_prefs = (
        f"\n## 本项目用户表单配置\n"
        f"- **数据与赛题位置**：`{data_source or './data/'}`\n"
        f"- **数据图风格**：`{figure_style}` | **架构/流程图引擎**：`{diagram_engine}` | **备选图额度**：`0–5 张`（`figures/_optional/`）\n"
        f"- **执行模式**：`{run_mode}` | **子代理并行模式**：`{eff_subagent}` | **快速模式**：`{'on' if fast_mode else 'off'}`\n"
        f"- **成果展示预览台地址**：`{preview_url}`（后台静默运行、不自动弹窗；可随时自行在浏览器打开预览与下载全部成果；若未启动可运行 `mma preview . --port {eff_port} --background`）\n"
    )
    guide_md = guide_md + extra_prefs
    for guide_name in ("AGENTS.md", "CLAUDE.md"):
        gp = ws / guide_name
        if not gp.exists():
            gp.write_text(guide_md, encoding="utf-8")

    progress.append_event(
        ws,
        "init",
        f"初始化竞赛工作区 ({preset}: {spec['name']} | 绘图:{figure_style}/{diagram_engine} | 子代理:{eff_subagent} | 预览端口:{eff_port})",
        stage="analysis",
    )
    progress.write_progress_markdown(ws)

    preview_info = None
    if start_preview:
        try:
            from . import dashboard
            preview_info = dashboard.launch_dashboard_background(ws, port=eff_port, open_browser=False)
        except Exception:
            preview_info = None

    return {
        "ok": True,
        "workspace": str(ws),
        "preset": preset,
        "spec": writing_spec,
        "official_rules": official_rules,
        "preview_url": (preview_info or {}).get("url") or preview_url,
        "template_files_copied": len(copied_template),
        "utils_files_copied": len(copied_utils),
        "html_templates_copied": len(copied_html_tpls),
        "data_files_copied": len(copied_data),
        "guides_created": ["AGENTS.md", "CLAUDE.md", "PROGRESS.md"],
        "preview": preview_info,
    }

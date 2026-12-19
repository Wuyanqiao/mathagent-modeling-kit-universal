"""Competition workspace scaffolding (replaces proprietary backend workspace initialization)."""

from __future__ import annotations

import hashlib
import json
import re
import shutil
import stat
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from . import intake as intake_mod
from . import paths, progress, startup

GUIDE_BEGIN_MARKER = "<!-- BEGIN MATHAGENT_GENERATED_GUIDE -->"
GUIDE_END_MARKER = "<!-- END MATHAGENT_GENERATED_GUIDE -->"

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
        "recommended_skills": ["math-modeling-orchestrator"],
        "recommended_modules": [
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
        "recommended_skills": ["math-modeling-orchestrator"],
        "recommended_modules": [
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
        "recommended_skills": ["math-modeling-orchestrator"],
        "recommended_modules": [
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
        "recommended_skills": ["math-modeling-orchestrator"],
        "recommended_modules": [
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
        "recommended_skills": ["math-modeling-orchestrator"],
        "recommended_modules": [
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
        "recommended_skills": ["math-modeling-orchestrator"],
        "recommended_modules": [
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
        "recommended_skills": ["math-modeling-orchestrator"],
        "recommended_modules": [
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
        "recommended_skills": ["math-modeling-orchestrator"],
        "recommended_modules": [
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
        "recommended_skills": ["math-modeling-orchestrator"],
        "recommended_modules": [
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
        "docx_profile": "competition_apmcm.json",
        "recommended_skills": ["math-modeling-orchestrator"],
        "recommended_modules": [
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
        "docx_profile": "competition_apmcm.json",
        "recommended_skills": ["math-modeling-orchestrator"],
        "recommended_modules": [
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
        "recommended_skills": ["math-modeling-orchestrator"],
        "recommended_modules": [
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
        "recommended_skills": ["math-modeling-orchestrator"],
        "recommended_modules": [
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
        "recommended_skills": ["math-modeling-orchestrator"],
        "recommended_modules": [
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
        "recommended_skills": ["math-modeling-orchestrator"],
        "recommended_modules": [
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
        "recommended_skills": ["math-modeling-orchestrator"],
        "recommended_modules": [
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
        "recommended_skills": ["math-modeling-orchestrator"],
        "recommended_modules": [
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
        "recommended_skills": ["math-modeling-orchestrator"],
        "recommended_modules": [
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
        "recommended_skills": ["math-modeling-orchestrator"],
        "recommended_modules": [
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
        "recommended_skills": ["math-modeling-orchestrator"],
        "recommended_modules": [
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
        "recommended_skills": ["math-modeling-orchestrator"],
        "recommended_modules": [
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
        "recommended_skills": ["math-modeling-orchestrator"],
        "recommended_modules": [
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
        "recommended_skills": ["math-modeling-orchestrator"],
        "recommended_modules": [
            "comp-prob-analysis", "comp-modeling", "comp-code",
            "paper-figure", "paper-figure-html", "comp-paper-en", "comp-compile-en",
        ],
    },
}


# Exact known bytes of the universal 1.x series and the gallery update. Never treat a version string,
# a filename, or locally supplied metadata as proof an old copy is unmodified.
_LEGACY_GALLERY_SHA256 = {
    "plot_utils.py": {
        "f94d262781d2677750816654239853d8de57335632d034d6fa0759c022f83728",
        "8b2d578ca8285bed564980591314636f39caf4f0c51b705585045d7ab1285ada",
    },
    "gpt_image.py": {
        "05531713662cd9576a27a406d4923aba0204571b1b49ad1e759d2650720bf167",  # 1.0.2
        "ff22eb29b98707b960957093876b0a52990a49976020bb92b141e16868556411",  # 1.0.3–4
    },
    "figure_recipes_empirical.md": {"bdef6881fe80c43a5fe5d78cfb42fbfc1d60e4c9cba95fbe137e48c2a5fe018f"},
    "figure_recipes_advanced.md": {
        "eed2b25609aa2dcde732bca7c6331a5fc7b0a0e4fcd8aef6f5b4d0857bbe77a3",
        "2d304a93495943f2edbdf1fedc045744066a49510df60fb32c9dad1463cd7fd2",
        "61241697092d261dc4c8e9950c5c61f225605c7397d3ee5148997ff00e7c4916",
    },
    "figure_recipes_competition.md": {"6a114471f72b30f395c1760d0c73821885e05cffa923381fa85bf9d362b58900"},
    "figure_recipes_academic.md": {"56e1e5c0ec1759d8c99865c7188e52ea9c1898b602f6ef74fa29c5fd0adcbeb9"},
    "figure_recipes_journal.md": {
        "ea272466427ad8098cfd5d54e3b22e07633710cb4cb3651554a6c97e8111f26e",
        "1476a024484812782c3e77ada4a7514dbfaec6c3e6214ebc9a0092c1d63b36d7",
    },
    "figure_style_guide.md": {"d099b3f6da7225a86372dc0c5438ce195e1498398c8086bcddece0e59226ac61"},
    "mcm_ai_figures.md": {"5a6634a7265f7ab86956dcf62f28bb56f2612679ce860992f8287c95604a4df2"},
}


def _is_link(path: Path) -> bool:
    """Include broken symlinks and Windows junctions on Python 3.11."""
    try:
        info = path.lstat()
    except FileNotFoundError:
        return False
    return stat.S_ISLNK(info.st_mode) or bool(
        getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
    )


def _refresh_gallery_utils(ws: Path, *, authorized: bool) -> dict[str, Any]:
    """Report stale helpers and migrate only byte-identical, confirmed originals."""
    sources = {name: (paths.VENDOR_TOOLS_DIR if name == "gpt_image.py" else paths.VENDOR_SCRIPTS_DIR) / name
               for name in _LEGACY_GALLERY_SHA256}
    return _sync_copies(ws, sources, _LEGACY_GALLERY_SHA256, authorized, gallery=True)


def _sync_copies(ws, sources, history, authorized, *, gallery=False):
    from .execution_checks import local
    updated: list[str] = []
    preserved: dict[str, str] = {}
    guidance: list[str] = []
    backup: Path | None = None
    for name, source in sources.items():
        hashes = history.get(name, ())
        try:
            target = local(ws, "_utils/" + name)
            if not target.exists() and not gallery:
                preserved[name] = "缺失，可用 init 补齐"
                continue
            if _is_link(target) or not target.is_file() or target.stat().st_nlink != 1:
                preserved[name] = "链接或非常规文件"
                continue
            if _is_link(source) or not source.is_file():
                preserved[name] = "套件源文件缺失或为链接"
                continue
            old = target.read_bytes()
            new = source.read_bytes()
            if old == new:
                continue
            if hashlib.sha256(old).hexdigest() not in hashes:
                preserved[name] = "本地修改或未知版本"
                continue
            if not authorized:
                preserved[name] = "旧版原件，尚未授权升级"
                continue
            if backup is None:
                base = local(ws, ".mh", internal=True)
                base.mkdir(exist_ok=True)
                backup = Path(tempfile.mkdtemp(prefix="gallery-backup-" if gallery else "utils-backup-", dir=base))
            (backup / name).parent.mkdir(parents=True, exist_ok=True)
            with (backup / name).open("xb") as out:
                out.write(old)
            # Stage beside the destination for an atomic replacement. A failed
            # write leaves the old file intact, and never truncates a linked file.
            staged = tempfile.NamedTemporaryFile(dir=target.parent, delete=False)
            temp = Path(staged.name)
            try:
                with staged:
                    staged.write(new)
                shutil.copymode(source, temp)
                if local(ws, "_utils/" + name) != target or _is_link(target) or target.read_bytes() != old:
                    preserved[name] = "升级期间文件发生变化"
                    continue
                temp.replace(target)
                updated.append(name)
            finally:
                temp.unlink(missing_ok=True)
        except (ValueError, OSError) as exc:
            preserved[name] = f"无法安全升级 ({exc})"

    backup_dir = backup.relative_to(ws).as_posix() if backup else ""
    if updated:
        guidance.append(f"已刷新 _utils 下的 {', '.join(updated)}。原件备份在 {backup_dir}。")
    if preserved and not gallery:
        guidance.append("检测到工作区辅助文件漂移。可用 mma gate analysis --sync-utils 同步已识别的发行原件。自改文件请手动合并。")
    if preserved and gallery:
        detail = "、".join(f"{name}（{reason}）" for name, reason in preserved.items())
        guidance.append(f"已保留 _utils 下的 {detail}。这些副本可能缺少新版图库功能。")
        if not authorized:
            guidance.append("经用户确认后可用 allow_reinit=true 重新初始化，仅升级已识别的未修改原件。")
        guidance.append("自改或未知版本请与套件 vendor/shared-scripts（gpt_image.py 位于 vendor/tools）逐项对比并手动合并。")
    return {"updated": updated, "backup_dir": backup_dir, "preserved": preserved, "guidance": guidance}


def _copy_tree_no_overwrite(src: Path, dst: Path) -> list[str]:
    copied: list[str] = []
    if not src.is_dir() or _is_link(dst):
        return copied
    for item in src.rglob("*"):
        if item.is_dir() or "__pycache__" in item.parts or item.suffix == ".pyc":
            continue
        rel = item.relative_to(src)
        target = dst / rel
        if not target.exists() and not any(_is_link(dst / part) for part in (rel, *rel.parents)):
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(item, target)
            copied.append(str(rel))
    return copied


def _cumcm_sections(paper: Path, answers: dict, copied: list[str]) -> None:
    """Only edit a newly copied preset. Preserve all existing manuscript files."""
    if "main.tex" not in copied or _is_link(paper/"sections"):
        return
    scope = answers.get("problem_scope", "all")
    first = ["1_restatement","2_analysis","3_assumptions","4_symbols"]
    models = (["5_models"] if scope=="all" else
              [f"{i}_problem{n}" for i,n in enumerate(scope.split(","),5)])
    if not all(re.fullmatch(r"\d+_(?:problem\d+|models)",name) for name in models):
        raise ValueError("无法按题号生成论文章节。")
    names = first + models
    if not startup.proof_only(answers):
        names.append(f"{len(names)+1}_sensitivity")
    names.append(f"{len(names)+1}_evaluation")
    main = paper/"main.tex"
    source = main.read_text(encoding="utf-8")
    block = re.search(r"\\input\{sections/1_restatement\}.*?\\input\{sections/9_evaluation\}",source,re.S)
    if not block:
        return
    source = source[:block.start()] + "\n".join(r"\input{sections/"+name+"}" for name in names) + source[block.end():]
    (paper/"sections").mkdir(exist_ok=True)
    for name in names+["A_code"]:
        section=paper/"sections"/(name+".tex")
        if not section.exists() and not _is_link(section):
            with section.open("x",encoding="utf-8",newline="\n") as stream:
                stream.write("% "+name+" — 按实际论证撰写，合并或删除不适用章节时同步修改 main.tex。\n")
            copied.append(section.relative_to(paper).as_posix())
    main.write_text(source,encoding="utf-8",newline="\n")


_WORKSPACE_TOOLS = (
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
)


def check_utils(ws: Path, *, sync=False) -> dict[str, Any]:
    """Only trust digests from the kit. Never run the workspace's copy to identify it."""
    from .execution_checks import local
    from .local_lock import acquire
    from contextlib import nullcontext
    if type(sync) is not bool:
        raise ValueError("sync_utils 必须为布尔值。")
    report = {"updated": [], "preserved": {}, "backup_dir": "", "guidance": [], "checked": 0}
    try:
        target = local(ws, "_utils")
        if not target.is_dir():
            return report
        history = json.loads((paths.VENDOR_DIR / "notices/workspace-helpers.json").read_text(encoding="utf8"))
        sources = {p.relative_to(paths.VENDOR_SCRIPTS_DIR).as_posix(): p
                   for p in paths.VENDOR_SCRIPTS_DIR.rglob("*")
                   if p.is_file() and p.suffix in (".py", ".md", ".json") and "__pycache__" not in p.parts}
        sources.update({n: paths.VENDOR_TOOLS_DIR / n for n in _WORKSPACE_TOOLS})
        sources.update({"algorithms/" + p.relative_to(paths.VENDOR_ALGORITHMS_DIR).as_posix(): p
                        for p in paths.VENDOR_ALGORITHMS_DIR.rglob("*.py")})
        sources.update({"cns_palettes.json": paths.CNS_GALLERY_DIR / "cns_palettes.json",
                        "html_pdf_check.py": paths.SKILLS_DIR / "pack-modeling-core" /
                        "math-modeling-orchestrator/modules/paper-figure-html/tools/html_pdf_check.py"})
        for name, originals in _LEGACY_GALLERY_SHA256.items():
            history.setdefault(name, []).extend(originals)
        if sync:
            lock = local(ws, ".mh/helpers.lock", internal=True)
            lock.parent.mkdir(exist_ok=True)
        with acquire(lock) if sync else nullcontext():
            report.update(_sync_copies(ws, sources, history, sync))
            report["checked"] = len(sources)
    except (ValueError, OSError) as exc:
        report["preserved"]["_utils"] = str(exc)
        report["guidance"].append("请检查目录链接和套件文件。")
    return report


def _populate_utils(workspace: Path) -> tuple[list[str], list[str]]:
    """Populate workspace/_utils/ and workspace/_templates/ so modeling skills work out of the box."""
    utils_dir = workspace / "_utils"
    utils_dir.mkdir(parents=True, exist_ok=True)
    init_file = utils_dir / "__init__.py"
    if not init_file.exists() and not _is_link(init_file):
        init_file.write_text("# Auto-generated by mathagent-modeling-kit\n", encoding="utf-8")

    copied = _copy_tree_no_overwrite(paths.VENDOR_SCRIPTS_DIR, utils_dir)
    for tool_name in _WORKSPACE_TOOLS:
        src = paths.VENDOR_TOOLS_DIR / tool_name
        dst = utils_dir / tool_name
        if src.is_file() and not dst.exists() and not _is_link(dst):
            shutil.copy2(src, dst)
            copied.append(tool_name)

    # Sync HTML figure templates & html_pdf_check.py into workspace/_templates/
    html_tpl_src = paths.SKILLS_DIR / "pack-modeling-core" / "math-modeling-orchestrator" / "modules" / "paper-figure-html" / "templates"
    tpl_copied = _copy_tree_no_overwrite(html_tpl_src, workspace / "_templates")
    html_check_src = paths.SKILLS_DIR / "pack-modeling-core" / "math-modeling-orchestrator" / "modules" / "paper-figure-html" / "tools" / "html_pdf_check.py"
    if html_check_src.is_file() and not (utils_dir / "html_pdf_check.py").exists() and not _is_link(utils_dir / "html_pdf_check.py"):
        shutil.copy2(html_check_src, utils_dir / "html_pdf_check.py")
        copied.append("html_pdf_check.py")

    # Sync offline audited CNS palettes into workspace/_utils/ so plot_utils works 100% offline
    cns_pal_src = paths.CNS_GALLERY_DIR / "cns_palettes.json"
    if cns_pal_src.is_file() and not (utils_dir / "cns_palettes.json").exists() and not _is_link(utils_dir / "cns_palettes.json"):
        shutil.copy2(cns_pal_src, utils_dir / "cns_palettes.json")
        copied.append("cns_palettes.json")

    # Sync verified pure-Python reusable modeling algorithms into workspace/_utils/algorithms/
    algo_copied = _copy_tree_no_overwrite(paths.VENDOR_ALGORITHMS_DIR, utils_dir / "algorithms")
    copied.extend(f"algorithms/{p}" for p in algo_copied)

    return copied, tpl_copied


def _is_same_or_descendant(child: Path, ancestor: Path) -> bool:
    try:
        child.relative_to(ancestor)
        return True
    except ValueError:
        return False


def _validate_data_ingest(
    data_source: str,
    ws: Path,
    *,
    copy_data: bool = True,
) -> dict[str, Any]:
    """Validate local data_source BEFORE any workspace writes.

    Guards against:
      - Missing filesystem paths
      - Copying the workspace itself or any ancestor directory into workspace/data/ (recursive copy)
    And treats paths already inside workspace/data/ (or special tokens pasted/none/workspace_data) as safe no-ops.
    """
    raw = (data_source or "").strip()
    if not raw or raw.lower() in intake_mod.DATA_SOURCE_SPECIAL_TOKENS:
        return {"ok": True, "action": "skip", "src": None}

    src = Path(raw).expanduser()
    if not src.exists():
        return {
            "ok": False,
            "code": "missing_data_source",
            "error": (
                f"data_source path does not exist: '{data_source}'. "
                "Provide an existing local file/directory path or explicitly specify 'pasted', 'none', or 'workspace_data'."
            ),
        }

    src_res = src.resolve()
    ws_res = ws.resolve()
    data_res = (ws_res / "data").resolve()

    if _is_same_or_descendant(src_res, data_res):
        return {"ok": True, "action": "noop_in_data", "src": src_res}

    if copy_data and src_res.is_dir():
        if _is_same_or_descendant(ws_res, src_res) or _is_same_or_descendant(data_res, src_res):
            return {
                "ok": False,
                "code": "ancestor_data_source",
                "error": (
                    f"Refusing to copy data_source '{data_source}' into '{data_res}': "
                    "source is the workspace directory itself or an ancestor directory, "
                    "which would recursively copy the workspace into data/."
                ),
            }

    if not (src_res.is_file() or src_res.is_dir()):
        return {
            "ok": False,
            "code": "unsupported_data_source",
            "error": f"data_source '{data_source}' must be a regular file or directory.",
        }

    return {
        "ok": True,
        "action": "copy" if copy_data else "reference_only",
        "src": src_res,
    }


def _ingest_data_source(
    data_source: str,
    data_dir: Path,
    *,
    workspace_dir: Path | None = None,
) -> list[str]:
    """Copy local problem statement / dataset files referenced by data_source into workspace/data/."""
    ws = (workspace_dir or data_dir.parent).resolve()
    guard = _validate_data_ingest(data_source, ws, copy_data=True)
    if not guard["ok"]:
        raise ValueError(guard["error"])
    if guard["action"] != "copy" or guard["src"] is None:
        return []
    src_res: Path = guard["src"]
    dst_res = data_dir.resolve()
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


def _merge_generated_guide(existing_text: str | None, generated_body: str) -> str:
    """Update only the generated guide block in AGENTS.md / CLAUDE.md without clobbering user content."""
    managed_block = f"{GUIDE_BEGIN_MARKER}\n{generated_body.strip()}\n{GUIDE_END_MARKER}"
    if existing_text is None or not existing_text.strip():
        return managed_block + "\n"
    existing_text = existing_text.replace("\r\n", "\n").replace("\r", "\n")

    begin_idx = existing_text.find(GUIDE_BEGIN_MARKER)
    end_idx = existing_text.find(GUIDE_END_MARKER)
    if begin_idx != -1 and end_idx != -1 and begin_idx < end_idx:
        end_after = end_idx + len(GUIDE_END_MARKER)
        prefix = existing_text[:begin_idx]
        suffix = existing_text[end_after:]
        merged = prefix + managed_block + suffix
        return merged if merged.endswith("\n") else merged + "\n"

    # Detect an unmarked legacy MathAgent guide so re-init cleanly removes stale legacy commands
    # while keeping any user-authored notes appended below it.
    if (
        existing_text.startswith("# 数学建模竞赛工作区指南（MathAgent Modeling Kit）")
        and "\n## 常用统一命令" in existing_text
        and "\n## 关键产物约定" in existing_text
    ):
        prefs_marker = "\n## 本项目用户表单配置\n"
        p_idx = existing_text.find(prefs_marker)
        if p_idx != -1:
            after_prefs = existing_text[p_idx + len(prefs_marker):]
            lines = after_prefs.splitlines(keepends=True)
            consumed = 0
            for ln in lines:
                if ln.startswith("- ") or not ln.strip():
                    consumed += len(ln)
                else:
                    break
            tail = after_prefs[consumed:].lstrip("\r\n")
            if tail:
                merged = managed_block + "\n\n" + tail
                return merged if merged.endswith("\n") else merged + "\n"
            return managed_block + "\n"

    # Pre-existing user-authored AGENTS.md / CLAUDE.md: preserve verbatim and append managed block.
    return existing_text.rstrip() + "\n\n" + managed_block + "\n"


def _detect_existing_project_changes(
    existing_spec: dict[str, Any],
    normalized_intake: dict[str, Any],
) -> list[str]:
    """Return list of project setting keys that differ between existing writing_spec.json and new intake."""
    control_keys = set(intake_mod.CONTROL_FIELDS)
    changed: list[str] = []
    existing_intake = existing_spec.get("intake")
    if isinstance(existing_intake, dict):
        all_keys = sorted((set(existing_intake.keys()) | set(normalized_intake.keys())) - control_keys)
        for k in all_keys:
            if existing_intake.get(k) != normalized_intake.get(k):
                changed.append(k)
        return changed

    # Existing legacy workspace without structured intake block
    changed.append("intake(legacy_upgrade)")
    legacy_map = {
        "preset": existing_spec.get("preset"),
        "title": existing_spec.get("title"),
        "problem_scope": existing_spec.get("problem_scope"),
        "data_source": existing_spec.get("data_source"),
        "figure_style": existing_spec.get("figure_style"),
        "diagram_engine": existing_spec.get("diagram_engine"),
        "run_mode": existing_spec.get("run_mode"),
        "subagent_mode": existing_spec.get("subagent_mode"),
        "fast_mode": existing_spec.get("fast_mode"),
        "bigdata": existing_spec.get("bigdata"),
    }
    for k, old_v in legacy_map.items():
        if old_v != normalized_intake.get(k):
            changed.append(k)
    return changed


def _build_agent_guide(
    preset_id: str,
    spec: dict[str, Any],
    intake_answers: dict[str, Any],
) -> str:
    mode = spec["mode"]
    lang = spec["lang"]
    scene = spec["scene"]
    is_docx = mode == "docx"

    title = str(intake_answers.get("title") or "")
    problem_scope = str(intake_answers.get("problem_scope") or "all")
    data_source = str(intake_answers.get("data_source") or "")
    data_copy_policy = str(intake_answers.get("data_copy_policy") or "copy_to_data")
    figure_style = str(intake_answers.get("figure_style") or "academic")
    diagram_engine = str(intake_answers.get("diagram_engine") or "html")
    figure_types = list(intake_answers.get("figure_types") or ["auto"])
    figure_variants = int(intake_answers.get("figure_variants") or 1)
    variant_targets = list(intake_answers.get("variant_targets") or [])
    figure_palette = str(intake_answers.get("figure_palette") or "auto_cns")
    figure_language = str(intake_answers.get("figure_language") or "follow_preset")
    figure_layout = str(intake_answers.get("figure_layout") or "single_and_multipanel")
    figure_reference = str(intake_answers.get("figure_reference") or "offline_gallery")
    figure_format = str(intake_answers.get("figure_format") or "preset_auto")
    figure_roles = str(intake_answers.get("figure_roles") or "purpose_driven")
    editable_pptx = bool(intake_answers.get("editable_pptx", False))
    figure_3d_mode = str(intake_answers.get("figure_3d_mode") or "off")
    run_mode = str(intake_answers.get("run_mode") or "auto")
    subagent_mode = str(intake_answers.get("subagent_mode") or "auto")
    fast_mode = bool(intake_answers.get("fast_mode", False))
    bigdata = bool(intake_answers.get("bigdata", False))
    is_stats = preset_id.startswith("stats")

    eff_fig_lang = lang if figure_language == "follow_preset" else figure_language
    diagram_style = intake_answers.get("diagram_style", "mono")
    style_marker = {"warm_brown": "0", "indigo": "1", "mono": "2"}[diagram_style]

    mode_rules = (
        f"""### Word (DOCX) 写作铁律
- 主稿写到 `paper/main.md`，绑定数值和图时用 `paper/main.md.in` 再运行 `mma evidence render`。**严禁**写 `\\documentclass` / `\\section{{}}` 等 LaTeX 壳。
- 正文嵌图使用高分辨率 PNG（≥350 DPI），按已确认的 figure_format 另存所需格式；结果表格输出 Markdown 三线表（`.md`）。
- 块公式独占一对 `$$ ... $$` 并编号 `\\tag{{1}}`；代码 ≥3 行必须用 fenced code block。
- 关键词写成 `**关键词**：词1, 词2`（冒号在 `**` 外面）。
- 导出前运行：`mma docx precheck paper/main.md`，导出运行：`mma docx export --source paper/main.md --output paper/main.docx --profile {spec['docx_profile']} --workspace .`
"""
        if is_docx
        else f"""### LaTeX 写作与编译铁律
- 主稿位于 `paper/main.tex`（已预置 `{spec['latex_template']}` 官方模板与字体），编译引擎：`{spec['tex_engine']}`。
- 数据图按 figure_format 输出，preset_auto 优先矢量 PDF 并保留高清 PNG，脚本开头统一 `from _utils.plot_utils import setup_style, save_fig; setup_style()`。
- 编译与排错运行：`mma compile . --engine {spec['tex_engine']}`。
"""
    )

    if template_path := intake_answers.get("template_path"):
        if is_docx:
            mode_rules += (
                f"\n### 用户上传的 Word 模板\n原件位于 `{template_path}`。先用 `mma docx analyze` "
                "核对样式和字段，再用 `mma docx fill` 填充副本，保留原件。\n"
            )
        else:
            mode_rules = (
                f"### 用户上传的 LaTeX 模板\n主文件位于 `{template_path}`。先检查主文件和依赖，"
                "将所需模板文件复制到独立目录，用 `mma python _utils/template_ingest.py inspect <模板副本目录> --main <主文件名>` "
                "核对版式和引擎，再将主文件和依赖整理到 `paper/`，入口为 `paper/main.tex`。"
                "保留原件和用户已有稿件，沿用模板导言区与类文件，编译时禁用 shell escape。\n"
            )

    lang_rules = (
        "- 图内标注采用**中文**（仅变量符号与 SI 单位保留英文/LaTeX）。"
        if eff_fig_lang == "zh"
        else "- Figure labels, legends, annotations, and captions must be in **English**."
    )

    skills_str = " → ".join(f"`{s}`" for s in spec["recommended_modules"])
    mma_cmd = str(paths.KIT_ROOT / "mma.cmd")

    # Structured runtime & plot_utils compatibility markers (primary truth is .mh/writing_spec.json)
    compat_lines = [
        f"- preset: `{preset_id}`",
        f"<!-- MH_DIAGRAM_STYLE={style_marker} -->",
        "- 语言: English" if eff_fig_lang == "en" else "- 语言: 中文",
        f"<!-- MH_DATA_FIG_ENGINE={'nature' if figure_style == 'nature' else 'default'} -->",
    ]
    if intake_answers.get("flow_per_problem"):
        compat_lines.append("<!-- MH_FLOW_PER_PROBLEM=1 -->")
    if intake_answers.get("vision_qc_mode") == "external_if_configured":
        compat_lines.append("<!-- MH_DATA_FIG_VISION=1 -->")
    elif intake_answers.get("vision_qc_mode") == "deterministic_only":
        compat_lines.append("<!-- MH_SKIP_DIAGRAM_VISION=1 -->")
    if figure_palette != "auto_cns" and re.fullmatch(r"[A-Za-z0-9_:-]+", figure_palette):
        compat_lines.append(f"<!-- MH_DATA_FIG_PALETTE={figure_palette} -->")
    if (family := intake_answers.get("figure_style_family", "auto")) != "auto":
        compat_lines.append(f"<!-- MH_DATA_FIG_STYLE={family} -->")
    if custom := intake_answers.get("figure_style_custom"):
        settings = ";".join(f"{k}:{v}" for k, v in custom.items())
        compat_lines.append(f"<!-- MH_DATA_FIG_STYLE_CUSTOM={settings} -->")
    if colors := intake_answers.get("figure_colors"):
        compat_lines.append(f"<!-- MH_DATA_FIG_COLORS={','.join(colors)} -->")
    if figure_layout == "twocolumn_aware":
        compat_lines.append("<!-- MH_TWOCOLUMN=1 -->")
        compat_lines.append("- column_layout=double")

    if preset_id.startswith("mcm"):
        compat_lines.append("- template: comp_mcm")
    elif preset_id.startswith("mathorcup-bigdata"):
        compat_lines.append("- template: comp_mathorcup_bigdata")
    elif preset_id.startswith("mathorcup"):
        compat_lines.append("- template: comp_mathorcup")
    elif preset_id.startswith("cumcm"):
        compat_lines.append("- template: comp_cumcm")
    elif preset_id.startswith("stats"):
        compat_lines.append("- template: comp_stats")

    if fast_mode:
        compat_lines.append("- `MH_FAST_MODE=1`")
    if bigdata:
        compat_lines.append("- `MH_BIGDATA=1`")
    if is_stats:
        compat_lines.append("- `MH_STATS_MODE=1`")
        if intake_answers.get("stats_en_abstract"):
            compat_lines.append("<!-- MH_STATS_EN_ABSTRACT=1 -->")
        compat_lines.append(f"- 统计数据不足时遵循 `stats_data_fallback={intake_answers.get('stats_data_fallback', 'provided_only')}`。模拟仅供明确标注的方法验证和演示，不得作为真实观测。")
    if problem_scope and problem_scope != "all":
        compat_lines.append(f"<!-- MH_PROBLEM_SCOPE={problem_scope} -->")
        compat_lines.append(f"- 只做其中几问：`{problem_scope}`")
    else:
        compat_lines.append("- 求解范围：`all`（全题所有子问题）")
    compat_block = "\n".join(compat_lines)

    from .contest_rules import resolve
    context = dict(intake_answers.get("contest_context") or {})
    if intake_answers.get("contest_year", "preset") != "preset":
        context.setdefault("year", intake_answers["contest_year"])
    official_rules = resolve(preset_id, context)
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
            rules_lines.append(f"- **篇幅与格式限制**　{' | '.join(limits)}")
        from .ai_usage import LABELS,NO_DEFAULT
        policy=official_rules.get("ai_disclosure")
        rules_lines.append("- AI 使用与披露　"+LABELS.get(policy,NO_DEFAULT))
        if official_rules.get("typography"):
            rules_lines.append(f"- **排版与匿名要求**：{official_rules['typography']}")
        if official_rules.get("deliverables"):
            rules_lines.append("- **官方交付清单**：" + "；".join(official_rules["deliverables"]))
    official_block = ("\n## 赛项要求与待核条款（仅适用所选届次及组别）\n" + "\n".join(rules_lines) + "\n") if rules_lines else ""

    if intake_answers.get("figures"):
        variant_policy_line = (
            "- 每张图按 `.mh/figure_plan.json` 的 variants 总数和 types 执行。未点名的图只出一种。"
            "需要比较的先按编号写入 figures/_variants/<stem>，在对话展示并等待用户决定。"
            "选定后调用 mma figure pick-variant <stem> <index>。记录来源、用途和论文位置。"
            + json.dumps(intake_answers["figures"],ensure_ascii=False)
        )
    elif figure_variants == 1:
        variant_policy_line = (
            "- **按计划直接出图**：当前 `figure_variants = 1`，每张规划图直接产出 1 份定稿落入 `figures/<figure_name>.*`，不额外生成对比变体或任意多余图。"
        )
    else:
        targets_str = ", ".join(f"`{t}`" for t in variant_targets)
        variant_policy_line = (
            f"- **指定目标多图型对比（`figure_variants = {figure_variants}`）**：仅针对用户显式指定的目标图 {targets_str}，"
            f"在 `figures/_variants/<figure_name>/` 下生成共计 **{figure_variants} 种不同图表类型**（含第 1 种，编号 `1.*`, `2.*`, ...，同编号允许多格式如 `1.png` + `1.pdf`），"
            f"并在 `figures/_variants/<figure_name>/meta.json` 中标注每个编号对应的图型名称（例如 `{{\"1\": {{\"label\": \"折线图\"}}, \"2\": {{\"label\": \"热力图\"}}}}`）；"
            "严禁对未列入 `variant_targets` 的图擅自产出多余变体。用户确认后运行 `mma figure pick-variant <figure_name> <index> --workspace .`（或 MCP `select_figure_variant`）将选定编号晋升至 `figures/<figure_name>.*`。"
        )

    deliverables_str = ", ".join(f"`{d}`" for d in (intake_answers.get("deliverables") or []))
    fig_types_str = ", ".join(f"`{t}`" for t in figure_types)
    variant_targets_str = ", ".join(f"`{t}`" for t in variant_targets) if variant_targets else "无（`[]`）"

    visual_keys = ("figure_style_family", "figure_style_custom", "figure_colors", "journal_profile", "visual_profile",
                   "figure_purposes", "figure_groups", "figure_recipes", "diagram_templates",
                   "diagram_palette", "illustration_style", "reference_domain", "reference_ids")
    gallery_settings = " | ".join(
        f"`{k}={json.dumps(intake_answers[k], ensure_ascii=False)}`"
        for k in visual_keys if intake_answers.get(k)
    )
    prefs_block = f"""## 已确认启动配置（权威来源：`.mh/writing_spec.json` → `intake`）

下游所有阶段与子代理**必须严格执行以下已确认偏好**。指定的图型组、配方、模板和参考图用于约束画法，不增加图数。遇到不兼容的用户选择先沟通。

- **执行** 先读 `.mh/confirmed_plan.md`，用 `mma workflow status` 看可领取任务和预算。写入前 claim，完成后 complete。按要求等待用户批准。中断后先 resume。禁止跨任务写入他人负责的文件。
- **交付** 按 `.mh/writing_plan.json` 分步撰写和独立核查。用 `mma evidence help` 查看实验对照、图表、结论登记格式。完成后运行 `mma evidence audit` 和 `mma workflow audit`，未完成事项逐项说明。
- **写作** {intake_answers.get("writing_style")}，引用 {intake_answers.get("citation_style")}。请核对赛制的强制要求。
- **科研数据图** 使用 `mma figure studio consult` 读取结果表，按确认的图型和候选总数绘制。先读总控 references/original-figures.md，从 inventions 与题目机理推导核心图。用 author.draw 或 render，外部自定义脚本出图后用 proof，逐张查看原图和灰印，修正后 accept，再登记 figure review。编译后用 page 核对论文中的实际区域。禁止用空文本代替读图。
- **图库选项** {gallery_settings}。逐图配置见 `.mh/figure_plan.json`，查询单图加 `--figure-name <stem>`。
- 运行 `mma figure recommend "题意" --workspace . --json` 读取当前计划。图示模板和构图参考按用户指定的编号与顺序选用。离线模式下仅查看本地图库及图注索引，不下载图片。

- **任务与交付**：`preset={preset_id}` | `title={title}` | `problem_scope={problem_scope}` | `deliverables=[{deliverables_str}]` | `template_mode={intake_answers.get('template_mode')}` | `submission_check={intake_answers.get('submission_check')}`
- **数据与复制**：`data_source={data_source}` | `data_copy_policy={data_copy_policy}`
- **建模深度** `model_depth={intake_answers.get('model_depth')}`。逐问先答问题十问，按题面确定需要被反驳的假设和强对照。核对 evidence help 的 modeling_design.adaptive.ten_questions。模型设计以执行任务清单为准，需要时在建模阶段完成 `MODEL_DESIGN.json`，用 `mma evidence design` 核对。在校准集诊断，冻结方案后才用独立案例做比较。失败结果同样登记。
- **建模与验证**：`model_preference={intake_answers.get('model_preference')}` | `baseline_strategy={intake_answers.get('baseline_strategy')}` | `risk_and_sanity={intake_answers.get('risk_and_sanity')}` | `validation_plan={intake_answers.get('validation_plan')}` | `sensitivity_mode={intake_answers.get('sensitivity_mode')}` | `decision_checkpoints={intake_answers.get('decision_checkpoints')}`
- **执行与并行**：`run_mode={run_mode}` | `subagent_mode={subagent_mode}` | `fast_mode={'on' if fast_mode else 'off'}` | `bigdata={'on' if bigdata else 'off'}`
- **精细化配图**：`figure_style={figure_style}` | `diagram_engine={diagram_engine}` | `diagram_style={diagram_style}` | `figure_roles={figure_roles}` | `figure_types=[{fig_types_str}]` | `figure_variants={figure_variants}` | `variant_targets={variant_targets_str}` | `figure_palette={figure_palette}` | `figure_language={figure_language}` (实际=`{eff_fig_lang}`) | `figure_layout={figure_layout}` | `figure_reference={figure_reference}` | `figure_format={figure_format}` | `editable_pptx={'on' if editable_pptx else 'off'}` | `figure_3d_mode={figure_3d_mode}`
- **文献与可选 AI 服务**（绝不收集密钥；外部凭据仅从 `~/.mathagent/config.toml` 读取，未配置自动离线/宿主兜底）：`literature_mode={intake_answers.get('literature_mode')}` | `ai_diagram_opt_in={intake_answers.get('ai_diagram_opt_in')}` | `vision_qc_mode={intake_answers.get('vision_qc_mode')}` | `reviewer_mode={intake_answers.get('reviewer_mode')}`
- **质量门禁与编译**：`qa_gate_mode={intake_answers.get('qa_gate_mode')}` | `impact_audit={intake_answers.get('impact_audit')}` | `claim_trace={intake_answers.get('claim_trace')}` | `compile_mode={intake_answers.get('compile_mode')}`
"""

    return f"""# 数学建模竞赛工作区指南（MathAgent Modeling Kit）

- **题目 / 项目**：{title or "（待填写）"}
- **竞赛预设**：`{preset_id}` — {spec['name']}
- **场景**：`{scene}` | **语言**：`{lang}` | **输出格式**：`{mode}`
- **总控入口**：`math-modeling-orchestrator`。按需读取其 `modules/<名称>/GUIDE.md`。推荐顺序为 {skills_str}

> 若 `mma` 未加入 PATH，可直接调用 `{mma_cmd}`（或 `python -m mathagent_kit.cli`）。
> 权威工作区规格与已确认启动表单存储于 `.mh/writing_spec.json`，下方同步镜像为兼容标记。

## 工作区运行标记（同步自 `.mh/writing_spec.json`）
{compat_block}

{prefs_block}
## 常用统一命令（所有通用 Agent 均可通过 Shell 调用）

```bash
# 0. 查看启动表单契约或按已确认 JSON 初始化/核对
mma intake --json
mma init <workspace> --intake <confirmed_intake.json>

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

# 2. 实时汇报阶段进度（自动刷新 PROGRESS.md 与 .mh/progress.json；每阶段开始与结束务必调用）
mma progress set analysis running --note "开始拆解赛题与数据探索"
mma progress set modeling running --note "建立主模型与约束推导"
mma status .

# 3. 查看图库全部选项与编号样图。配方展示仅供选型，按用户确认数量绘图。
mma figure catalog
mma figure catalog styles
mma figure catalog palettes --limit 100
mma recipe search "折线图 置信区间"
mma recipe get advanced 41

# 3.5 一站式配图路由（返回 [RESULT]+[COMPARE]+[VALIDATE] 三件套蓝图 + 配方 + CNS 多面板剧本 + 审计色卡）
mma figure recommend "多目标路径优化 碳排放 灵敏度" --scene {scene}

# 3.6 按用户授权查看构图参考。仅当选择 cns_contact_sheet 并明确要求联网时，才附加 --contact-sheet。
mma cns search "能源 空间演化" --panels 3 --workspace .
mma cns palettes --colorblind-only

# 4. 查流程/架构图模板（188 套含离线缩略图）+ 原生可编辑 PPTX 导出 + 指定目标多图型变体挑选
mma figure search "总览" --scene {scene}
mma figure get overview-competition --workspace .
mma figure export-pptx figures/fig_roadmap.html
mma figure list-variants --workspace .
mma figure pick-variant fig_q1_result 1 --workspace .

# 4.5 可编辑分层 3D 科研机制图（仅在 ai_diagram_opt_in=external_if_configured 时按需调用外部生图底图）
mma figure grid-overlay figures/base_mech.png
mma figure build-3d-overlay figures/fig_mech_spec.json --export-pdf --export-pptx

# 5. 抽取顶会构图参考图（2,535 离线 AI + CC-BY CNS 跨学科分流，支持语义 --query 与拓扑 --layout）
mma ref candidates fig_arch_overview --workspace . --kind architecture --shape wide --query "架构 双流" --layout twin_streams

# 6. 仅当本项目允许联网查文献时执行。offline_provided 只核对已提供的文献。
mma scholar bibtex "your topic" --max 5 --workspace .
mma arxiv search "your topic" --max 5 --workspace .

# 7. 全链路修改牵连审计与阶段质量门禁（每完成一个阶段必跑，自动记录验收结果并更新 PROGRESS.md）
mma impact snapshot --workspace .
mma impact check --workspace .
mma gate analysis --workspace .
mma gate modeling --workspace .
mma gate code --workspace .
mma gate figures --workspace .
mma gate writing --workspace .
mma gate compile --workspace .
```

## 格式与语言规范
{lang_rules}

{mode_rules}{official_block}
## 变更牵连同步与配图变体铁律
- **改一处必查牵连**：凡修改参数、模型、代码结果或论文章节后，必须运行 `mma impact check --workspace .`（MCP `check_change_impact`），核对摘要、符号表、表格、图表、结论是否同步更新。
{variant_policy_line}

## 关键产物约定
- `data/`：赛题原文与原始附件数据（脚本同时兼容 `user_data/`）
- `PROBLEM_ANALYSIS.md` + `SUBPROBLEM_DAG.json` + `PARAMETER_SOURCES.json`：赛题拆解、子问题依赖 DAG、变量定义与 L1–L4 参数溯源台账（统计建模为 `TOPIC_PLAN.md`）
- `DECISION_LOG.md`：关键建模决策审批日志（Human Gate：候选方案对比与定稿依据，落盘于 `.mh/decisions.json` 与 `DECISION_LOG.md`）
- `MODELING_REPORT.md` + `MODEL_RISK_PROBE.json` + `MATH_SANITY_SPEC.json`：逐问数学模型、6 维风险探测报告与 SymPy 量纲/守恒校验规格
- `code/` + `EXPERIMENT_LEDGER.jsonl`：可复现求解脚本、Baseline/Improved/Final 逐问实验台账与 JSON/CSV 数值结果（禁止在论文中编造数字）
- `figures/`：所有定稿图表与 `FIGURE_REPORT.md`、`figures/FIGURE_SOURCES.json`、`figures/problem_*_arena.json`（仅当逐图计划或兼容配置要求多种图型时在 `figures/_variants/<figure_name>/` 存放待选不同图型及 `meta.json`）
- `CLAIM_TRACE.md`：论文核心结论数字 ↔ `run_id` ↔ JSON 键位双向溯源表
- `paper/`：`{'main.md 与 main.docx' if is_docx else 'main.tex 与 main.pdf'}`
"""


def init_workspace(
    workspace_dir: Path | str,
    preset: str | None = None,
    *,
    intake: dict[str, Any] | None = None,
    title: str | None = None,
    copy_utils: bool = True,
    figure_style: str | None = None,
    diagram_engine: str | None = None,
    run_mode: str | None = None,
    subagent_mode: str | None = None,
    data_source: str | None = None,
    fast_mode: bool | None = None,
    bigdata: bool | None = None,
    problem_scope: str | None = None,
    copy_data: bool | None = None,
    figure_types: list[str] | None = None,
    figure_variants: int | None = None,
    variant_targets: list[str] | None = None,
    allow_reinit: bool = False,
) -> dict[str, Any]:
    """Initialize a competition workspace strictly from a confirmed JSON intake contract.

    Refuses to create or modify ANY directory or file when:
      - intake is missing, incomplete, invalid, or not explicitly confirmed (`confirmed=True`)
      - local data_source does not exist or would copy the workspace / an ancestor into workspace/data/
      - workspace already has a different initialized project and `allow_reinit` is not explicitly confirmed
    """
    # 1. Evaluate JSON intake authoritatively (NEVER silently apply legacy defaults).
    inherited = []
    if isinstance(intake, dict) and (allow_reinit is True or intake.get("allow_reinit") is True):
        base = Path(workspace_dir).expanduser()
        cfg = base / ".mh" / "writing_spec.json"
        if not any(_is_link(p) for p in (base, cfg.parent, cfg)) and cfg.is_file():
            try:
                previous = json.loads(cfg.read_text(encoding="utf-8-sig")).get("intake", {})
            except (ValueError, OSError, AttributeError):
                previous = {}
            if (isinstance(previous, dict) and previous.get("confirmed") is True and
                    all(intake.get(key, previous.get(key)) == previous.get(key)
                        for key in ("preset", "title", "data_source"))):
                # Only merge within the same project. Confirmation and service grants
                # must come from this request, never from a file in the workspace.
                ignore = {"accepted_fields", "accepted_groups", "confirmed", "use_defaults", "allow_reinit",
                          "history_from", "control_mode", "research_protocol"}
                ignore.update(k for k, v in previous.items() if v == "external_if_configured")
                for parent, children in (
                    ("figure_style", ("figure_style_family", "figure_style_custom", "reference_image")),
                    ("figure_palette", ("figure_colors",)),
                    ("figures", ("variant_targets", "figure_variants", "figure_types")),
                    ("variant_targets", ("figures",)), ("figure_variants", ("figures",)),
                    ("template_mode", ("template_path",)), ("writing_style", ("writing_reference",)),
                ):
                    if parent in intake and intake[parent] != previous.get(parent):
                        ignore.update(children)
                retained = {k: v for k, v in previous.items() if k not in ignore and k not in intake}
                inherited = sorted(retained)
                intake = {**retained, **intake}
    if intake is not None:
        intake_res = intake_mod.describe_intake(intake)
    else:
        legacy_partial: dict[str, Any] = {}
        for k, v in (
            ("preset", preset),
            ("title", title),
            ("data_source", data_source),
            ("problem_scope", problem_scope),
            ("figure_style", figure_style),
            ("diagram_engine", diagram_engine),
            ("run_mode", run_mode),
            ("subagent_mode", subagent_mode),
            ("fast_mode", fast_mode),
            ("bigdata", bigdata),
            ("figure_types", figure_types),
            ("figure_variants", figure_variants),
            ("variant_targets", variant_targets),
        ):
            if v is not None:
                legacy_partial[k] = v
        if copy_data is not None:
            legacy_partial["data_copy_policy"] = "copy_to_data" if copy_data else "reference_only"
        intake_res = intake_mod.describe_intake(legacy_partial or None)

    if not intake_res["ready"]:
        if intake_res["errors"]:
            err_parts = [f"{e['field']}: {e['message']}" for e in intake_res["errors"][:5]]
            err_msg = "Invalid startup intake — " + "; ".join(err_parts)
        elif intake_res["missing"] == ["confirmed"]:
            err_msg = (
                "Startup intake is not confirmed yet (`confirmed=true` is required only after explicit user confirmation). "
                "No workspace files were created."
            )
        else:
            miss_str = ", ".join(intake_res["missing"][:10])
            more = f" (+{len(intake_res['missing']) - 10} more)" if len(intake_res["missing"]) > 10 else ""
            err_msg = (
                f"Startup intake is incomplete (missing: {miss_str}{more}). "
                "Complete all choices or explicitly confirm shown defaults (use_defaults=true AND confirmed=true). "
                "No workspace files were created."
            )
        return {
            "ok": False,
            "error": err_msg,
            "intake": intake_res,
        }

    normalized = dict(intake_res["answers"])
    eff_preset = str(normalized["preset"])
    eff_title = str(normalized["title"])
    eff_scope = str(normalized["problem_scope"])
    eff_data_source = str(normalized["data_source"])
    eff_copy_data = normalized["data_copy_policy"] == "copy_to_data"
    eff_figure_style = str(normalized["figure_style"])
    eff_diagram_engine = str(normalized["diagram_engine"])
    eff_figure_types = list(normalized["figure_types"])
    eff_figure_variants = int(normalized["figure_variants"])
    eff_variant_targets = list(normalized["variant_targets"])
    eff_run_mode = str(normalized["run_mode"])
    eff_subagent = str(normalized["subagent_mode"])
    eff_fast = bool(normalized["fast_mode"])
    eff_bigdata = bool(normalized["bigdata"])
    eff_allow_reinit = allow_reinit is True or normalized.get("allow_reinit") is True

    ws_path = Path(workspace_dir).expanduser()
    # Do not follow a redirected workspace, generated file or backup parent.
    protected = [".mh/intake.json", ".mh/confirmed_plan.json", ".mh/confirmed_plan.md", ".mh/figure_plan.json",
                 ".mh/writing_plan.json", ".mh/execution_plan.json", ".mh/state.json", ".mh/figure_variants.json",
                 ".mh/artifacts.json", ".mh/checkpoints", ".mh/task_graph.json", ".mh/handoff.md", ".mh/compact_state.json",
                 ".mh/evidence.json", ".mh/execution.lock", ".mh", ".mh/writing_spec.json", ".mh/events.jsonl", "AGENTS.md", "CLAUDE.md", "PROGRESS.md"]
    protected.extend(("data", "code", "results", "figures", "paper", "submission", "tables", "support"))
    if copy_utils:
        protected.extend(("_utils", "_templates"))
    for path in (ws_path, *(ws_path / part for part in protected)):
        if _is_link(path):
            return {
                "ok": False,
                "error": f"Refusing to write through a symlink or junction at '{path}'. 请使用实际工作区目录和常规文件。",
                "intake": intake_res,
            }
    ws = ws_path.resolve()

    # 2. Guard data ingest BEFORE creating any directories or files.
    ingest_guard = _validate_data_ingest(eff_data_source, ws, copy_data=eff_copy_data)
    if not ingest_guard["ok"]:
        return {
            "ok": False,
            "error": ingest_guard["error"],
            "intake": intake_res,
        }

    # References must still resolve after the agent changes into the workspace.
    if not eff_copy_data and ingest_guard["src"] is not None:
        eff_data_source = str(ingest_guard["src"])
        normalized["data_source"] = eff_data_source
        intake_res["answers"]["data_source"] = eff_data_source
        for item in intake_res["confirmation"]["items"]:
            if item["field"]=="data_source":
                item["value"] = eff_data_source

    # 3. Guard existing initialized workspaces against silent project changes BEFORE any writes.
    spec_path = ws / ".mh" / "writing_spec.json"
    existing_spec: dict[str, Any] | None = None
    changed_fields: list[str] = []
    is_reinit = False
    if spec_path.is_file():
        is_reinit = True
        try:
            loaded = json.loads(spec_path.read_text(encoding="utf-8"))
            existing_spec = loaded if isinstance(loaded, dict) else None
        except Exception:
            existing_spec = None
        if existing_spec is None:
            if not eff_allow_reinit:
                return {
                    "ok": False,
                    "error": (
                        f"Workspace '{ws}' already contains an unreadable .mh/writing_spec.json. "
                        "Pass allow_reinit=True (or intake['allow_reinit']=True) to explicitly re-initialize."
                    ),
                    "intake": intake_res,
                }
            changed_fields = ["writing_spec.json(corrupt)"]
        else:
            desired = dict(normalized)
            if startup.adaptive_default(desired):
                desired["research_protocol"] = "adaptive"
            changed_fields = _detect_existing_project_changes(existing_spec, desired)
            if changed_fields and not eff_allow_reinit:
                return {
                    "ok": False,
                    "error": (
                        f"Workspace '{ws}' already contains an initialized project with different settings "
                        f"({', '.join(changed_fields[:8])}). Refusing to silently change an existing project; "
                        "explicitly confirm the update with allow_reinit=True (or intake['allow_reinit']=True)."
                    ),
                    "intake": intake_res,
                    "existing_spec": existing_spec,
                    "changed_fields": changed_fields,
                }

    spec = PRESETS[eff_preset]
    official_rules = intake_res.get("official_rules") or get_preset_official_rules(eff_preset)
    is_stats = eff_preset.startswith("stats")

    # All checks above must remain side-effect free.
    ws.mkdir(parents=True, exist_ok=True)
    folders = ["data", "code", "results", "figures", "paper", ".mh"]
    for key, dirname in (("submission_data", "submission"), ("tables", "tables"), ("support_zip", "support")):
        if key in normalized.get("deliverables", []):
            folders.append(dirname)
    for sub in folders:
        (ws / sub).mkdir(parents=True, exist_ok=True)

    copied_template: list[str] = []
    if spec["latex_template"] and normalized["template_mode"] == "preset":
        tpl_src = paths.LATEX_TEMPLATES_DIR / spec["latex_template"]
        copied_template = _copy_tree_no_overwrite(tpl_src, ws / "paper")
        for rel in copied_template:
            if rel.endswith(".tex"):
                path = ws / "paper" / rel
                content = path.read_bytes()
                if b"\r" in content:
                    path.write_bytes(content.replace(b"\r\n", b"\n").replace(b"\r", b"\n"))
        if eff_preset in ("mcm","apmcm") and "main.tex" in copied_template:
            from .contest_rules import configure_template
            configure_template(ws/"paper"/"main.tex",eff_preset,official_rules)
        if eff_preset == "cumcm":
            _cumcm_sections(ws / "paper", normalized, copied_template)
    elif spec["mode"] == "docx":
        main_md = ws / "paper" / "main.md"
        if not main_md.exists():
            heading = eff_title or "论文题目"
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
            # Only a newly written scaffold belongs to us. Never adopt a
            # pre-existing manuscript on init/reinit or clobber a generator log.
            from . import evidence
            stamp=evidence._path(ws,".mh/generated.json")
            if not stamp.exists():
                startup.write_local(stamp,{"paper/main.md":evidence._digest(main_md.read_text(encoding="utf8"))})

    copied_utils: list[str] = []
    copied_html_tpls: list[str] = []
    gallery_migration: dict[str, Any] = {"updated": [], "backup_dir": "", "preserved": {}, "guidance": []}
    if copy_utils:
        copied_utils, copied_html_tpls = _populate_utils(ws)
        if is_reinit:
            gallery_migration = _refresh_gallery_utils(ws, authorized=eff_allow_reinit)

    utils_migration = check_utils(ws, sync=bool(is_reinit and eff_allow_reinit and copy_utils))
    copied_data: list[str] = []
    if ingest_guard["action"] == "copy":
        copied_data = _ingest_data_source(eff_data_source, ws / "data", workspace_dir=ws)

    now_iso = datetime.now(timezone.utc).isoformat()
    created_at = (existing_spec or {}).get("created_at") or now_iso

    writing_spec = {
        "schema_version": 4,
        "preset": eff_preset,
        "name": spec["name"],
        "scene": spec["scene"],
        "language": spec["lang"],
        "output_mode": spec["mode"],
        "tex_engine": spec["tex_engine"],
        "docx_profile": spec["docx_profile"],
        "official_rules": official_rules,
        "title": eff_title,
        "figure_style": eff_figure_style,
        "diagram_engine": eff_diagram_engine,
        "figure_types": eff_figure_types,
        "figure_variants": eff_figure_variants,
        "variant_targets": eff_variant_targets,
        "run_mode": eff_run_mode,
        "subagent_mode": eff_subagent,
        "fast_mode": eff_fast,
        "bigdata": eff_bigdata,
        "stats_mode": is_stats,
        "problem_scope": eff_scope,
        "data_source": eff_data_source,
        "data_copy_policy": normalized["data_copy_policy"],
        "data_dirs": ["data", "user_data"],
        "intake": normalized,
        "kit_root": str(paths.KIT_ROOT),
        "created_at": created_at,
        "updated_at": now_iso,
    }
    # Derived only at creation. Historical specifications keep their explicit protocol.
    from .startup import adaptive_default
    if adaptive_default(normalized):
        writing_spec["intake"] = dict(normalized, research_protocol="adaptive")
    spec_path.write_text(
        json.dumps(writing_spec, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

    from . import execution
    startup.save(ws, intake or normalized, intake_res)
    task_status = execution.initialize(ws)
    if not task_status.get("ok"):
        return {"ok":False,"error":task_status.get("error","Failed to initialize execution plan"),"workspace":str(ws)}
    guide_body = _build_agent_guide(eff_preset, spec, normalized)
    guides_updated: list[str] = []
    for guide_name in ("AGENTS.md", "CLAUDE.md"):
        gp = ws / guide_name
        existing_txt = gp.read_text(encoding="utf-8", errors="replace") if gp.is_file() else None
        merged = _merge_generated_guide(existing_txt, guide_body)
        if existing_txt != merged:
            gp.write_text(merged, encoding="utf-8")
            guides_updated.append(guide_name)

    event_kind = "reinit" if is_reinit else "init"
    event_prefix = "更新竞赛工作区配置" if is_reinit else "初始化竞赛工作区"
    progress.append_event(
        ws,
        event_kind,
        (
            f"{event_prefix} ({eff_preset}: {spec['name']} | 绘图:{eff_figure_style}/{eff_diagram_engine}/"
            f"variants={eff_figure_variants} | 子代理:{eff_subagent})"
        ),
        stage="analysis",
    )
    progress.write_progress_markdown(ws)

    return {
        "ok": True,
        "workspace": str(ws),
        "preset": eff_preset,
        "spec": writing_spec,
        "execution": task_status,
        "confirmation_path": str(ws / ".mh" / "confirmed_plan.md"),
        "intake": normalized,
        "official_rules": official_rules,
        "template_files_copied": len(copied_template),
        "utils_files_copied": len(copied_utils),
        "gallery_migration": gallery_migration,
        "utils_migration": utils_migration,
        "html_templates_copied": len(copied_html_tpls),
        "data_files_copied": len(copied_data),
        "inherited_fields": inherited,
        "delivery_paths": ["submission/" + name for name in normalized.get("submission_files", [])],
        "guides_created": ["AGENTS.md", "CLAUDE.md", "PROGRESS.md"],
        "guides_updated": guides_updated,
        "reinitialized": is_reinit,
        "changed_fields": changed_fields,
    }

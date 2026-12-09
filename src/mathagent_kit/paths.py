"""Centralized path resolution for MathAgent Modeling Kit."""

from __future__ import annotations

import os
from pathlib import Path


def kit_root() -> Path:
    env = os.environ.get("MATHAGENT_KIT_ROOT") or os.environ.get("MATHAGENT_HOME")
    if env:
        p = Path(env).expanduser().resolve()
        if p.exists():
            return p
    return Path(__file__).resolve().parents[2]


KIT_ROOT: Path = kit_root()
SRC_DIR: Path = KIT_ROOT / "src"
VENDOR_DIR: Path = KIT_ROOT / "vendor"
VENDOR_TOOLS_DIR: Path = VENDOR_DIR / "tools"
VENDOR_SCRIPTS_DIR: Path = VENDOR_DIR / "shared-scripts"
VENDOR_ALGORITHMS_DIR: Path = VENDOR_DIR / "algorithms"
DOCX_ENGINE_DIR: Path = VENDOR_TOOLS_DIR / "docx-cn-engine"
DOCX_PROFILES_DIR: Path = VENDOR_TOOLS_DIR / "docx_style_profiles"
JOURNAL_REGISTRY_FILE: Path = VENDOR_TOOLS_DIR / "journal_registry" / "families.json"
FIGURE_REFS_FALLBACK_DIR: Path = VENDOR_TOOLS_DIR / "figure_refs"

ASSETS_DIR: Path = Path(os.environ.get("MATHAGENT_ASSETS_DIR") or (KIT_ROOT / "assets")).expanduser().resolve()
FIGURE_GALLERY_DIR: Path = ASSETS_DIR / "figure_gallery"
RECIPE_GALLERY_DIR: Path = ASSETS_DIR / "recipe_gallery"
REF_GALLERY_DIR: Path = ASSETS_DIR / "ref_gallery"
CNS_GALLERY_DIR: Path = ASSETS_DIR / "cns_gallery"
MODEL_LIBRARY_DIR: Path = ASSETS_DIR / "model_library"
MODEL_METHODS_INDEX_FILE: Path = MODEL_LIBRARY_DIR / "methods_index.json"
BENCHMARKS_DIR: Path = KIT_ROOT / "benchmarks"
CONTEST_RULES_FILE: Path = ASSETS_DIR / "contest_rules" / "presets_official.json"
PUBLISHER_PROFILES_FILE: Path = VENDOR_SCRIPTS_DIR / "publisher_profiles.json"

TEMPLATES_DIR: Path = KIT_ROOT / "templates"
LATEX_TEMPLATES_DIR: Path = TEMPLATES_DIR / "latex"
PROMPTS_TEMPLATES_DIR: Path = TEMPLATES_DIR / "prompts"
REFERENCES_TEMPLATES_DIR: Path = TEMPLATES_DIR / "references"

SKILLS_DIR: Path = KIT_ROOT / "skills"

USER_CONFIG_DIR: Path = Path(os.environ.get("MATHAGENT_CONFIG_DIR") or (Path.home() / ".mathagent")).expanduser()
USER_CONFIG_FILE: Path = Path(os.environ.get("MATHAGENT_CONFIG") or (USER_CONFIG_DIR / "config.toml")).expanduser()
REVIEW_JOBS_DIR: Path = USER_CONFIG_DIR / "review_jobs"


def find_portable_zip() -> Path | None:
    """Locate optional sibling portable runtime zip if present."""
    env = os.environ.get("MATHAGENT_PORTABLE_ZIP")
    if env:
        p = Path(env).expanduser()
        if p.is_file():
            return p.resolve()
    for base in (KIT_ROOT, KIT_ROOT.parent):
        candidate = base / "mathagent-runtime-portable.zip"
        if candidate.is_file():
            return candidate.resolve()
    return None

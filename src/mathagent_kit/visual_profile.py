"""One source for native rendering and exported Python figures."""
from __future__ import annotations

from functools import lru_cache
from importlib.util import module_from_spec, spec_from_file_location

from . import paths


@lru_cache(maxsize=2)
def _load(name):
    path = paths.VENDOR_SCRIPTS_DIR / (name + ".py")
    spec = spec_from_file_location("_mathagent_" + name, path)
    if spec is None or not spec.loader:
        raise ImportError(name)
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


layout = _load("physical_layout")
normalize = layout.normalize
SCHEMA = layout.SCHEMA


def from_spec(spec):
    return normalize(spec.get("preset"), spec.get("visual_profile", {}))


def check_width(answers):
    preset = answers.get("preset")
    from . import gallery
    engine = gallery.renderer()
    project = {"cumcm": 6.299, "cumcm-docx": engine.PAGE_MAX_W_IN}.get(preset)
    profile = answers.get("journal_profile")
    requested = engine.publisher_width_in(profile) if profile and profile != "preset_auto" else None
    user = answers.get("visual_profile", {}).get("column_mm")
    limit = min((item*25.4 for item in (project, requested) if item), default=250)
    if user and user > limit + .05:
        return "visual_profile", f"column_mm 不能超过 {limit:.1f} mm。"
    bound = min(limit, user or limit)
    if requested and requested*25.4 > bound + .05:
        return "journal_profile", f"{profile} 要求 {requested*25.4:.1f} mm，版心限制 {bound:.1f} mm。保留出版方样式，按较窄值重排，编译后复测。" 


def pdf_issues(path):
    return _load("figure_pdf_quality_check")._source_analysis(path)[3]

"""Unified configuration & optional credential book loader (~/.mathagent/config.toml + env vars).

Strict isolation guarantees:
  - All 4 optional API credentials ([image], [vision], [reviewer], [scholar]) are decoupled.
  - Missing or disabled credentials NEVER silently cross-fallback from [reviewer] to [image]
    (preventing text-only LLM endpoints from crashing image generation).
  - Skipping any/all credentials keeps 100% of offline modeling, plotting, diagram, export,
    and deterministic quality gates fully operational.
"""

from __future__ import annotations

import json
import os
import re
import tomllib
from pathlib import Path
from typing import Any

from . import paths


def load_config(config_file: Path | None = None) -> dict[str, Any]:
    target = config_file or paths.USER_CONFIG_FILE
    try:
        if not target.is_file():
            return {}
        with open(target, "rb") as f:
            data = tomllib.load(f)
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _cfg_get(cfg: dict[str, Any], section: str, key: str, default: str = "") -> str:
    sec = cfg.get(section)
    if isinstance(sec, dict):
        val = sec.get(key)
        if val is not None and str(val).strip():
            return str(val).strip()
    return default


def _cfg_bool(cfg: dict[str, Any], section: str, key: str, default: bool = True) -> bool:
    sec = cfg.get(section)
    if isinstance(sec, dict) and key in sec:
        val = sec[key]
        if isinstance(val, bool):
            return val
        s = str(val).strip().lower()
        if s in ("false", "0", "no", "off"):
            return False
        if s in ("true", "1", "yes", "on"):
            return True
    return default


def resolve_runtime_dir(cfg: dict[str, Any] | None = None) -> Path | None:
    cfg = cfg if cfg is not None else load_config()
    candidates = [
        os.environ.get("MATHAGENT_RUNTIME_DIR", "").strip(),
        _cfg_get(cfg, "runtime", "dir", ""),
        str(paths.KIT_ROOT / "runtime"),
        str(paths.KIT_ROOT.parent / "runtime"),
        str(paths.KIT_ROOT.parent / "mathagent-runtime" / "runtime"),
    ]
    for raw in candidates:
        if not raw:
            continue
        p = Path(raw).expanduser()
        if p.is_dir():
            return p.resolve()
    return None


def mask_secret(val: str) -> str:
    if not val:
        return ""
    if len(val) <= 6:
        return "***"
    return f"{val[:4]}...{val[-2:]}"


def credential_catalog(cfg: dict[str, Any] | None = None, env: dict[str, str] | None = None) -> dict[str, Any]:
    """Return structured '账号密码本' listing every optional external credential and its offline fallback."""
    cfg = cfg if cfg is not None else load_config()
    eff_env = env if env is not None else build_tool_env(cfg=cfg)

    img_enabled = _cfg_bool(cfg, "image", "enabled", True)
    vis_enabled = _cfg_bool(cfg, "vision", "enabled", True)
    rev_enabled = _cfg_bool(cfg, "reviewer", "enabled", True)
    sch_enabled = _cfg_bool(cfg, "scholar", "enabled", True)

    img_key = eff_env.get("GPT_IMAGE_API_KEY", "").strip()
    vis_key = eff_env.get("EDITOR_AI_API_KEY", "").strip()
    rev_key = eff_env.get("OPENAI_API_KEY", "").strip()
    sch_key = eff_env.get("AMINER_API_KEY", "").strip()

    items = [
        {
            "section": "image",
            "title": "AI 精美插图 / 3D 无字底图生成模型",
            "optional": True,
            "enabled": img_enabled,
            "configured": bool(img_enabled and img_key),
            "protocol": eff_env.get("GPT_IMAGE_PROTOCOL") or _cfg_get(cfg, "image", "protocol", "auto"),
            "base_url": eff_env.get("GPT_IMAGE_BASE_URL") or _cfg_get(cfg, "image", "base_url", ""),
            "model": eff_env.get("GPT_IMAGE_MODEL_ID") or _cfg_get(cfg, "image", "model", "gpt-image-1"),
            "api_key_masked": mask_secret(img_key),
            "required_fields": ["base_url", "api_key", "model", "protocol (auto|openai-images|gemini|openai-chat)"],
            "used_by": ["mma figure gen-image", "paper-3d-clean-base 3D 机制底图", "AI 概念示意图"],
            "fallback_when_skipped": "可使用本地 274 套 Matplotlib 配方、188 套 HTML/DrawIO 模板或 TikZ 矢量制图。",
        },
        {
            "section": "vision",
            "title": "独立多模态看图质检模型",
            "optional": True,
            "enabled": vis_enabled,
            "configured": bool(vis_enabled and vis_key),
            "base_url": eff_env.get("EDITOR_AI_BASE_URL") or _cfg_get(cfg, "vision", "base_url", ""),
            "model": eff_env.get("EDITOR_AI_MODEL_ID") or _cfg_get(cfg, "vision", "model", "gpt-4o"),
            "api_key_masked": mask_secret(vis_key),
            "required_fields": ["base_url", "api_key", "model"],
            "used_by": ["mma vision check", "AI 示意图评分自动重绘 (--auto-refine)"],
            "fallback_when_skipped": "由当前宿主多模态 Agent 直接看图复核 + 本地确定性几何/PDF/字号/遮挡/对比度门禁兜底。",
        },
        {
            "section": "reviewer",
            "title": "外部异构大模型审稿人",
            "optional": True,
            "enabled": rev_enabled,
            "configured": bool(rev_enabled and rev_key),
            "base_url": eff_env.get("OPENAI_BASE_URL") or _cfg_get(cfg, "reviewer", "base_url", ""),
            "model": eff_env.get("REVIEWER_MODEL_ID") or _cfg_get(cfg, "reviewer", "model", "gpt-5.4"),
            "api_key_masked": mask_secret(rev_key),
            "required_fields": ["base_url", "api_key", "model"],
            "used_by": ["mma review start / run", "MCP review_start"],
            "fallback_when_skipped": "使用全套本地确定性写作/引用/AI味/排版硬门禁 + 当前主 Agent 独立批判性自审。",
        },
        {
            "section": "scholar",
            "title": "AMiner 中文学术检索增强",
            "optional": True,
            "enabled": sch_enabled,
            "configured": bool(sch_enabled and sch_key),
            "base_url": eff_env.get("AMINER_BASE_URL") or _cfg_get(cfg, "scholar", "aminer_base_url", "https://datacenter.aminer.cn"),
            "model": "",
            "api_key_masked": mask_secret(sch_key),
            "required_fields": ["aminer_api_key"],
            "used_by": ["mma scholar search / bibtex 中文文献加权检索"],
            "fallback_when_skipped": "自动走 5 个免费免 Key 公开源（OpenAlex / CrossRef / DBLP / Semantic Scholar / arXiv）。",
        },
    ]
    return {
        "ok": True,
        "config_file": str(paths.USER_CONFIG_FILE),
        "config_exists": paths.USER_CONFIG_FILE.is_file(),
        "all_optional": True,
        "summary": "以下 4 项均为可选外部 API 凭证；任意项留空或跳过都不会影响本地建模、求解、画图、排版与硬安检门。",
        "credentials": items,
    }


def save_credential_section(
    section: str,
    values: dict[str, Any],
    *,
    config_file: Path | None = None,
) -> dict[str, Any]:
    """Safely create or update a TOML section inside ~/.mathagent/config.toml."""
    valid_sections = ("image", "vision", "reviewer", "scholar", "defaults", "runtime")
    sec = section.strip().lower()
    if sec not in valid_sections:
        return {"ok": False, "error": f"Unknown config section '{section}'. Valid: {valid_sections}"}

    target = config_file or paths.USER_CONFIG_FILE
    target.parent.mkdir(parents=True, exist_ok=True)
    if not target.is_file():
        tpl = paths.KIT_ROOT / "config.example.toml"
        if tpl.is_file():
            target.write_text(tpl.read_text(encoding="utf-8"), encoding="utf-8")
        else:
            target.write_text(f"[{sec}]\n", encoding="utf-8")

    text = target.read_text(encoding="utf-8")

    def _fmt(v: Any) -> str:
        if isinstance(v, bool):
            return "true" if v else "false"
        if isinstance(v, (int, float)):
            return str(v)
        import json
        return json.dumps(str(v), ensure_ascii=False)

    # Locate [section] block
    sec_re = re.compile(rf"(?m)^\[{re.escape(sec)}\]\s*$")
    m = sec_re.search(text)
    if not m:
        block_lines = [f"\n[{sec}]"]
        for k, v in values.items():
            block_lines.append(f"{k} = {_fmt(v)}")
        text = text.rstrip() + "\n" + "\n".join(block_lines) + "\n"
    else:
        start = m.end()
        next_sec = re.search(r"(?m)^\[[A-Za-z0-9_.-]+\]\s*$", text[start:])
        end = start + next_sec.start() if next_sec else len(text)
        body = text[start:end]
        for k, v in values.items():
            key_re = re.compile(rf"(?m)^({re.escape(k)}\s*=\s*).*$")
            if key_re.search(body):
                body = key_re.sub(lambda match: match[1] + _fmt(v), body, count=1)
            else:
                body = body.rstrip() + f"\n{k} = {_fmt(v)}\n"
        text = text[:start] + body + text[end:]

    target.write_text(text, encoding="utf-8")
    return {"ok": True, "config_file": str(target), "section": sec, "updated_keys": sorted(values.keys())}


# Each service is independently opt-in, even when keys are present on the host.
_SERVICE_CHOICES = {
    "image": ("ai_diagram_opt_in", "external_if_configured", "GPT_IMAGE_API_KEY"),
    "vision": ("vision_qc_mode", "external_if_configured", "EDITOR_AI_API_KEY"),
    "reviewer": ("reviewer_mode", "external_if_configured", "OPENAI_API_KEY"),
    "scholar": ("literature_mode", "aminer_if_configured", "AMINER_API_KEY"),
}


def project_spec(workspace: Path | None = None) -> dict[str, Any] | None:
    """Use the closest project's consent. Standalone tools keep their existing settings."""
    start = (workspace or Path.cwd()).resolve()
    for folder in (start, *start.parents):
        path = folder / ".mh" / "writing_spec.json"
        if not path.is_file():
            continue
        try:
            spec = json.loads(path.read_text(encoding="utf-8-sig"))
        except (ValueError, OSError):
            return {}
        if not isinstance(spec, dict):
            return {}
        if "intake" not in spec:
            return None  # Legacy projects had no intake.
        answers = spec["intake"]
        return spec if isinstance(answers, dict) and answers.get("confirmed") is True else {}
    return None


def project_choices(workspace: Path | None = None) -> dict[str, Any] | None:
    spec = project_spec(workspace)
    return spec.get("intake", {}) if spec is not None else None


def service_restriction(service: str, workspace: Path | None = None) -> str | None:
    choices = project_choices(workspace)
    if choices is None:
        return None
    if service == "literature":
        if choices.get("literature_mode") in ("free_public", "aminer_if_configured"):
            return None
        return "当前项目仅使用本地文献。请使用用户提供的文献和 BibTeX。"
    key, enabled, _ = _SERVICE_CHOICES[service]
    if choices.get(key) == enabled:
        return None
    return {
        "vision": "当前项目未启用外部看图。请按已确认的视觉质检方式执行本地检查。",
        "image": "当前项目未启用外部生图。请使用本地矢量绘图。",
        "reviewer": "当前项目未启用外部审稿。要求独立审稿时请使用全新独立会话或人工盲审。",
        "scholar": "当前项目未启用 AMiner。请按已确认的文献来源执行检索。",
    }[service]


def build_tool_env(
    extra: dict[str, str] | None = None,
    workspace: Path | None = None,
    cfg: dict[str, Any] | None = None,
) -> dict[str, str]:
    """Assemble environment variables for vendored tools and scripts with strict credential isolation."""
    cfg = cfg if cfg is not None else load_config()
    env = dict(os.environ)

    # Core kit & asset paths
    env["MATHAGENT_KIT_ROOT"] = str(paths.KIT_ROOT)
    env["MATHAGENT_ASSETS_DIR"] = str(paths.ASSETS_DIR)
    env["MH_TOOLS_DIR"] = str(paths.VENDOR_TOOLS_DIR)
    env["DOCX_CN_ENGINE_DIR"] = str(paths.DOCX_ENGINE_DIR)
    if paths.REF_GALLERY_DIR.is_dir():
        env.setdefault("MODEX_REF_PACK", str(paths.REF_GALLERY_DIR))

    # Python import path & clean UTF-8 execution
    py_entries = [
        str(paths.SRC_DIR),
        str(paths.VENDOR_TOOLS_DIR),
        str(paths.VENDOR_SCRIPTS_DIR),
    ]
    if workspace:
        py_entries.insert(0, str(workspace))
    existing_pp = env.get("PYTHONPATH", "")
    if existing_pp:
        py_entries.append(existing_pp)
    env["PYTHONPATH"] = os.pathsep.join(py_entries)
    env["PYTHONUTF8"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONDONTWRITEBYTECODE"] = "1"

    # 1. Reviewer credentials (strictly gated by enabled & non-empty key)
    rev_enabled = _cfg_bool(cfg, "reviewer", "enabled", True)
    rev_url = _cfg_get(cfg, "reviewer", "base_url") if rev_enabled else ""
    rev_key = _cfg_get(cfg, "reviewer", "api_key") if rev_enabled else ""
    rev_model = _cfg_get(cfg, "reviewer", "model") if rev_enabled else ""
    if rev_enabled and rev_key:
        if rev_url:
            env.setdefault("OPENAI_BASE_URL", rev_url)
        env.setdefault("OPENAI_API_KEY", rev_key)
        if rev_model:
            env.setdefault("REVIEWER_MODEL_ID", rev_model)
    elif not rev_enabled:
        env.pop("OPENAI_API_KEY", None)

    # 2. Vision credentials (only inherits reviewer if explicitly opted in via inherit_from_reviewer=true)
    vis_enabled = _cfg_bool(cfg, "vision", "enabled", True)
    vis_inherit = _cfg_bool(cfg, "vision", "inherit_from_reviewer", False)
    if vis_enabled:
        vis_url = _cfg_get(cfg, "vision", "base_url") or (rev_url if vis_inherit else "")
        vis_key = _cfg_get(cfg, "vision", "api_key") or (rev_key if vis_inherit else "")
        vis_model = _cfg_get(cfg, "vision", "model")
        if vis_key:
            if vis_url:
                env.setdefault("EDITOR_AI_BASE_URL", vis_url)
            env.setdefault("EDITOR_AI_API_KEY", vis_key)
            if vis_model:
                env.setdefault("EDITOR_AI_MODEL_ID", vis_model)
    else:
        env.pop("EDITOR_AI_API_KEY", None)

    # 3. Image generation credentials (NEVER silently cross-falls back to [reviewer])
    img_enabled = _cfg_bool(cfg, "image", "enabled", True)
    if img_enabled:
        img_url = _cfg_get(cfg, "image", "base_url")
        img_key = _cfg_get(cfg, "image", "api_key")
        img_model = _cfg_get(cfg, "image", "model")
        img_proto = _cfg_get(cfg, "image", "protocol", "auto")
        if img_key:
            if img_url:
                env.setdefault("GPT_IMAGE_BASE_URL", img_url)
            env.setdefault("GPT_IMAGE_API_KEY", img_key)
            if img_model:
                env.setdefault("GPT_IMAGE_MODEL_ID", img_model)
            if img_proto:
                env.setdefault("GPT_IMAGE_PROTOCOL", img_proto)
        for k_cfg, k_env in (
            ("max_attempts_per_figure", "GPT_IMAGE_MAX_ATTEMPTS"),
            ("max_figures_per_project", "GPT_IMAGE_MAX_FIGURES"),
            ("min_vision_score", "GPT_IMAGE_MIN_VISION_SCORE"),
        ):
            val = _cfg_get(cfg, "image", k_cfg)
            if val:
                env.setdefault(k_env, val)
    else:
        env.pop("GPT_IMAGE_API_KEY", None)

    # 4. Scholar optional AMiner key
    sch_enabled = _cfg_bool(cfg, "scholar", "enabled", True)
    if sch_enabled:
        aminer_key = _cfg_get(cfg, "scholar", "aminer_api_key")
        aminer_url = _cfg_get(cfg, "scholar", "aminer_base_url")
        if aminer_key:
            env.setdefault("AMINER_API_KEY", aminer_key)
            if aminer_url:
                env.setdefault("AMINER_BASE_URL", aminer_url)
    else:
        env.pop("AMINER_API_KEY", None)

    fig_lang = _cfg_get(cfg, "defaults", "figure_lang")
    if fig_lang:
        env.setdefault("MH_FIGURE_LANG", fig_lang)

    # Inject runtime binaries onto PATH if available
    rt = resolve_runtime_dir(cfg)
    if rt:
        env["MATHAGENT_RUNTIME_DIR"] = str(rt)
        path_adds: list[str] = []
        for sub in (
            rt / "node",
            rt / "node" / "bin",
            rt / "pandoc",
            rt / "draw.io",
            rt / "texlive" / "bin" / "windows",
            rt / "texlive" / "bin" / "win32",
            rt / "texlive" / "bin" / "x86_64-linux",
            rt / "texlive" / "bin" / "universal-darwin",
            rt / "git" / "cmd",
        ):
            if sub.is_dir():
                path_adds.append(str(sub))
        drawio_exe = rt / "draw.io" / "draw.io.exe"
        if drawio_exe.is_file():
            env.setdefault("MH_DRAWIO", str(drawio_exe))
        for node_cand in (
            rt / "node" / "node.exe",
            rt / "node" / "bin" / "node",
            rt / "python" / "Lib" / "site-packages" / "playwright" / "driver" / "node.exe",
            rt / "python" / "Lib" / "site-packages" / "playwright" / "driver" / "node",
        ):
            if node_cand.is_file():
                env.setdefault("MH_NODE_EXE", str(node_cand))
                break
        if path_adds:
            env["PATH"] = os.pathsep.join(path_adds + [env.get("PATH", "")])

    if extra:
        env.update(extra)
    if workspace is not None:
        choices = project_choices(workspace)
        if choices is not None:
            for field, allowed, secret in _SERVICE_CHOICES.values():
                if choices.get(field) != allowed:
                    env.pop(secret, None)
    return env

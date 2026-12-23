"""Central startup intake questionnaire, validation, and normalization contract.

Provides a side-effect-free, JSON-ready startup checklist (`describe_intake`) that:
  - Exposes all grouped startup choices before work begins (contest preset/rules,
    deliverables/templates, data source & copy policy, modeling/baseline/risk/validation/
    sensitivity/decision checkpoints, execution & parallelism, detailed plotting &
    explicit multi-type figure variants, real literature, optional external AI opt-ins
    vs host/offline execution, QA/impact/claim-trace/compile).
  - Clearly distinguishes already-supplied answers from missing items and explicitly
    defaulted items.
  - Requires explicit user confirmation (`confirmed=True`) and NEVER applies silent
    defaults on partial replies.
  - Allows explicit acceptance of shown recommended defaults via `use_defaults=True`
    AND `confirmed=True`, while STILL requiring core user-supplied project fields
    (`preset`, `title`, `problem_scope`, `data_source` — local path or explicit
    `pasted`/`none`/`workspace_data`) and `variant_targets` whenever `figure_variants > 1`.
  - Rejects secrets, arbitrary passthrough fields, retired dashboard/optional/A/B keys,
    and any attempt to bypass official contest rules or deterministic quality gates.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from . import assets, gallery, registry, startup, visual
from .registry import DELIVERABLE_CHOICES, INTAKE_GROUPS, questions as _build_question_specs

BUILTIN_PALETTE_CHOICES = registry.palette_choices()

SCHEMA_VERSION = 2

# Core fields that MUST be explicitly supplied by the user even when `use_defaults=True`.
CORE_REQUIRED_FIELDS: tuple[str, ...] = (
    "preset",
    "title",
    "problem_scope",
    "data_source",
)

# Control flags (not regular domain questions; never defaulted to True).
CONTROL_FIELDS: tuple[str, ...] = (
    "confirmed",
    "use_defaults",
    "allow_reinit",
    "accepted_groups",
    "accepted_fields",
    "history_from",
)

# Explicit non-path tokens allowed for `data_source`.
DATA_SOURCE_SPECIAL_TOKENS: tuple[str, ...] = (
    "pasted",
    "none",
    "workspace_data",
)

CNS_PALETTE_SHORTHANDS: tuple[str, ...] = (
    "cns:ai-comp",
    "cns:bio-med",
    "cns:energy-env",
    "cns:inter-soc",
    "cns:mat-chem",
    "cns:phys-eng",
    "cns:nature",
    "cns:science",
    "cns:cell",
)

_SAFE_STEM_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,79}$")
_SECRET_KEY_RE = re.compile(
    r"(?:api[_-]?key|secret|token|password|passwd|credential|auth(?:orization)?|bearer|private[_-]?key|access[_-]?key)",
    re.I,
)
_SECRET_VALUE_RE = re.compile(
    r"(?:\bsk-[A-Za-z0-9_-]{20,}\b|\bghp_[A-Za-z0-9]{20,}\b|\bAIza[0-9A-Za-z_-]{30,}\b|\bBearer\s+[A-Za-z0-9._-]{16,})",
    re.I,
)

_BYPASS_KEYS: frozenset[str] = frozenset({
    "skip_gates",
    "bypass_gates",
    "disable_gates",
    "no_gates",
    "bypass_rules",
    "skip_rules",
    "ignore_official_rules",
    "skip_compliance",
    "disable_compliance",
    "skip_claim_trace",
    "skip_impact_audit",
    "skip_anonymity",
    "skip_ai_disclosure",
    "skip_baseline",
    "disable_quality_gates",
})

_DEPRECATED_KEYS: frozenset[str] = frozenset({
    "preview_port",
    "preview_mode",
    "start_preview",
    "preview_url",
    "auto_open_preview_on_artifact",
    "dashboard_port",
    "optional_figure_budget",
    "optional_figures",
    "ab_diagram_mode",
    "ab_mode",
})




def _get_presets() -> dict[str, dict[str, Any]]:
    from . import workspace
    return workspace.PRESETS


def _get_official_rules(preset_id: str) -> dict[str, Any]:
    from . import workspace
    return workspace.get_preset_official_rules(preset_id)


_GALLERY_LISTS = {
    "figure_purposes": "purposes", "figure_groups": "groups", "figure_recipes": "recipes",
    "diagram_templates": "templates", "reference_ids": "references",
}


def _gallery_list(key: str, values: Any) -> list[str]:
    if not isinstance(values, list):
        raise ValueError(f"{key} must be a list of gallery IDs.")
    section = _GALLERY_LISTS[key]
    result = []
    seen = set()
    for item in values:
        if not isinstance(item, str) or not item.strip():
            raise ValueError(f"{key} requires non-empty IDs.")
        value = item.strip()
        if section == "references":
            if value not in gallery.by_id("ai") and value not in gallery.by_id("cns"):
                raise ValueError("Unknown reference ID. Browse the ai and cns sections.")
        elif section == "purposes":
            if value not in gallery.index("recipes")["fits"]:
                raise ValueError("Unknown purpose. Browse the purposes section.")
        else:
            records = gallery.by_id(section)
            if value not in records:
                matches = [k for k, v in records.items()
                           if value.casefold() in {k.casefold(), str(v.get("name", "")).casefold()}]
                if len(matches) != 1:
                    raise ValueError(f"Choose a unique ID from mma figure catalog {section}.")
                value = matches[0]
        if value in seen:
            raise ValueError(f"Duplicate ID in {key}.")
        seen.add(value)
        result.append(value)
    return result


def _normalize_problem_scope(raw: Any) -> tuple[str | None, str | None]:
    """Validate and normalize `problem_scope` ('all' or comma-separated subproblem IDs)."""
    if isinstance(raw, bool):
        return None, "problem_scope must be 'all' or comma-separated subproblem IDs (e.g. '1,2'), not a boolean."
    if isinstance(raw, list):
        if not raw:
            return None, "problem_scope list cannot be empty; use 'all' or subproblem IDs such as ['1', '2']."
        parts: list[str] = []
        for item in raw:
            if isinstance(item, bool) or not isinstance(item, (str, int)):
                return None, "problem_scope list items must be strings or integers."
            tok = str(item).strip()
            if not tok:
                return None, "problem_scope list cannot contain empty items."
            parts.append(tok)
        joined = ",".join(parts)
    elif isinstance(raw, str):
        joined = raw.strip()
    else:
        return None, "problem_scope must be a string ('all' or e.g. '1,2') or a list of subproblem IDs."

    if not joined:
        return None, "problem_scope cannot be empty; use 'all' or comma-separated subproblem IDs (e.g. '1,2')."
    if "\n" in joined or "\r" in joined or "-->" in joined or "\x00" in joined:
        return None, "problem_scope must be a clean single-line value without newlines or comment markers."
    if _SECRET_VALUE_RE.search(joined):
        return None, "problem_scope appears to contain a secret token, which is forbidden."

    if joined.lower() in ("all","全部","全部问题","所有问题","所有题目","全做"):
        return "all", None

    # Both scope checks consume a numeric, comma-separated MH_PROBLEM_SCOPE marker.
    numbers: list[str] = []
    for token in re.split(r"[,，;；]", joined):
        match = re.fullmatch(r"[qQ]?([0-9]+)", token.strip())
        if not match:
            return None, "problem_scope must be 'all' or positive subproblem numbers (e.g. '1,3' or 'q1,q3')."
        try:
            number = int(match.group(1))
        except ValueError:
            return None, "problem_scope contains an excessively long subproblem number."
        if number < 1:
            return None, "problem_scope numbers must start at 1."
        numbers.append(str(number))
    return ",".join(dict.fromkeys(numbers)), None


def _normalize_data_source(raw: Any) -> tuple[str | None, str | None]:
    if not isinstance(raw, str):
        return None, "data_source must be a non-empty local path string or one of 'pasted', 'none', 'workspace_data'."
    cleaned = raw.strip()
    if not cleaned:
        return None, "data_source cannot be empty; provide a local path or 'pasted' / 'none' / 'workspace_data'."
    if "\n" in cleaned or "\r" in cleaned or "\x00" in cleaned:
        return None, "data_source must be a single-line path or special token ('pasted', 'none', 'workspace_data')."
    if _SECRET_VALUE_RE.search(cleaned):
        return None, "data_source appears to contain a secret token, which is forbidden."
    if startup._remote(cleaned):
        return None, "data_source requires a local path or explicit pasted, none, or workspace_data."
    low = cleaned.lower()
    if low in DATA_SOURCE_SPECIAL_TOKENS:
        return low, None
    return cleaned, None


def figure_type_key(label: str) -> str:
    """Canonical form used for both requested and rendered chart-type labels."""
    return " ".join(label.split()).casefold()


def normalize_figure_types(raw: Any, count: int | None = None) -> tuple[list[str] | None, str | None]:
    if not isinstance(raw, list):
        return None, "figure_types must be a list of distinct chart type names or ['auto']."
    if not raw:
        return None, "figure_types cannot be empty; use ['auto'] or a list of distinct chart types."
    cleaned: list[str] = []
    seen_low: set[str] = set()
    for item in raw:
        if not isinstance(item, str) or not item.strip():
            return None, "Every entry in figure_types must be a non-empty string."
        tok = item.strip()
        if "\n" in tok or "\r" in tok or "\x00" in tok:
            return None, f"figure_types entry {tok!r} must be single-line text."
        if _SECRET_VALUE_RE.search(tok):
            return None, "figure_types appears to contain a secret token, which is forbidden."
        low = figure_type_key(tok)
        if low in seen_low:
            return None, f"figure_types contains duplicate chart type {tok!r}; all entries must be distinct."
        seen_low.add(low)
        cleaned.append("auto" if low == "auto" else tok)
    if "auto" in seen_low and len(cleaned) > 1:
        return None, "figure_types cannot mix 'auto' with explicit chart types; use either ['auto'] or concrete chart types."
    if count is not None and count > 1 and cleaned != ["auto"] and len(cleaned) != count:
        return None, f"figure_variants={count} requires exactly {count} distinct figure_types or ['auto']."
    return cleaned, None


def normalize_variant_targets(raw: Any) -> tuple[list[str] | None, str | None]:
    if not isinstance(raw, list):
        return None, "variant_targets must be a list of suffix-free figure stems (e.g. ['fig_q1_result'])."
    cleaned: list[str] = []
    seen_low: set[str] = set()
    for item in raw:
        if not isinstance(item, str) or not item.strip():
            return None, "Every entry in variant_targets must be a non-empty suffix-free figure stem."
        stem = item.strip()
        if "/" in stem or "\\" in stem or ".." in stem:
            return None, f"variant_targets entry {stem!r} must be a bare figure stem, not a file path."
        if "." in stem:
            return None, f"variant_targets entry {stem!r} must be suffix-free (e.g. 'fig_q1_result', without '.png'/'.pdf')."
        if not _SAFE_STEM_RE.fullmatch(stem):
            return None, (
                f"variant_targets entry {stem!r} must be a valid ASCII figure stem "
                "(letters, digits, '_' or '-', starting with letter/digit, max 80 chars)."
            )
        low = stem.lower()
        if low in seen_low:
            return None, f"variant_targets contains duplicate figure stem {stem!r}."
        seen_low.add(low)
        cleaned.append(stem)
    return cleaned, None


def _sheet_choice(text: str, ids: list[str], prefix: str, columns: int) -> str | None:
    """Resolve the original row-major sheet, independently of filters and pagination."""
    token = re.sub(r"\s+", "", text.casefold())
    match = re.fullmatch(r"第?([0-9一二三四五六七八九十]{1,3})[排行]第?([123一二三])[套列个种款]", token)
    if match:
        digits = "一二三四五六七八九"
        lookup = {c: i for i, c in enumerate(digits, 1)}
        lookup.update({"十": 10, **{"十" + c: n for n, c in enumerate(digits, 11)}})
        row, col = (int(s) if s.isdecimal() else lookup.get(s, 0) for s in match.groups())
        if col > columns:
            return None
        number = (row - 1) * columns + col
    elif match := re.fullmatch(rf"(?:{prefix}|第)?(\d{{1,3}})(?:号|套|款)?", token):
        number = int(match[1])
    else:
        return None
    return ids[number - 1] if 1 <= number <= len(ids) else None


def _normalize_palette(raw: Any) -> tuple[str | None, str | None]:
    if not isinstance(raw, str) or not raw.strip():
        return None, "figure_palette must be a non-empty palette name."
    val = raw.strip()
    low = val.lower()
    resolved = _sheet_choice(low, list(gallery.renderer().PALETTES), "p", 3)
    if resolved:
        return resolved, None
    named = low.replace(" ", "_").replace("-", "_")
    if named in gallery.renderer().PALETTES:
        return named, None
    if low in registry.palette_choices():
        return low, None
    if low in CNS_PALETTE_SHORTHANDS:
        return low, None
    return None, (
        f"Invalid figure_palette {raw!r}. Valid choices: {list(BUILTIN_PALETTE_CHOICES)} "
        f"or offline CNS palette IDs / shorthands (e.g. 'cns:energy-env', 'cns_nature_2025_pmc11711098')."
    )


def _normalize_deliverables(raw: Any) -> tuple[list[str] | None, str | None]:
    if not isinstance(raw, list) or not raw:
        return None, f"deliverables must be a non-empty list chosen from {list(DELIVERABLE_CHOICES)}."
    cleaned: list[str] = []
    seen: set[str] = set()
    for item in raw:
        if not isinstance(item, str) or not item.strip():
            return None, f"deliverables entries must be strings chosen from {list(DELIVERABLE_CHOICES)}."
        tok = item.strip().lower()
        if tok not in DELIVERABLE_CHOICES:
            return None, f"Invalid deliverable {item!r}. Valid choices: {list(DELIVERABLE_CHOICES)}."
        if tok in seen:
            return None, f"deliverables contains duplicate entry {tok!r}."
        seen.add(tok)
        cleaned.append(tok)
    return cleaned, None


def _render_qa_markdown(
    groups: list[dict[str, Any]],
    questions: list[dict[str, Any]],
    *,
    supplied: list[str],
    defaulted: list[str],
    missing: list[str],
    errors: list[dict[str, str]],
    confirmed: bool,
    use_defaults: bool,
    ready: bool,
) -> str:
    q_by_key = {q["key"]: q for q in questions}
    lines: list[str] = [
        "# 启动前项目配置清单（MathAgent Startup Intake）",
        "",
        f"- **就绪状态**：`{'READY' if ready else 'PENDING'}` | **已确认 (`confirmed`)**：`{str(confirmed).lower()}` | **采用推荐默认 (`use_defaults`)**：`{str(use_defaults).lower()}`",
        f"- **已提供**：{len(supplied)} 项 | **采用推荐默认**：{len(defaulted)} 项 | **待确认/缺失**：{len(missing)} 项 | **校验错误**：{len(errors)} 项",
        "",
    ]
    if errors:
        lines.append("## 校验错误（需先修正）")
        for err in errors:
            lines.append(f"- `{err['field']}` [{err['code']}]: {err['message']}")
        lines.append("")

    for grp in groups:
        lines.append(f"## {grp['title']}")
        lines.append(grp["description"])
        lines.append("")
        for key in grp["question_keys"]:
            q = q_by_key[key]
            st = q["status"]
            if not q["applicable"] and st != "error":
                continue
            val_repr = json.dumps(q["value"], ensure_ascii=False) if q["value"] is not None else "（未填写）"
            def_repr = json.dumps(q["default"], ensure_ascii=False) if q["default"] is not None else "无"
            condition = f"（适用条件 {q['required_when']}）" if q.get("required_when") else ""
            lines.append(
                f"- **`{key}`** [{st}] {q['prompt']}{condition} 当前=`{val_repr}` | 推荐默认=`{def_repr}`"
            )
            if sections := q.get("gallery"):
                for section in sections if isinstance(sections, list) else [sections]:
                    lines.append(f"  - 完整目录 `mma figure catalog {section}` / `browse_figure_gallery(section='{section}')`")
            for dim, variants in q.get("dimensions", {}).items():
                lines.append(f"  - {gallery.DIMENSIONS[dim][0]} `{dim}` {' / '.join(variants)}")
            for dim, variants in q.get("parameters", {}).items():
                lines.append(f"  - `{dim}` {' / '.join(variants)}")
            if q.get("example"):
                lines.append(f"  - 示例 `{json.dumps(q['example'],ensure_ascii=False)}`")
            for choice in q["choices"] or ():
                value = json.dumps(choice) if isinstance(choice, bool) else str(choice)
                label = q["choice_labels"].get(value, "")
                lines.append(f"  - `{value}` {label}".rstrip())
        lines.append("")

    lines.append("## 确认方式")
    lines.append(
        "- 先核对赛制、标题、求解范围和数据来源。自定义模板须提供 `template_path`。优先逐图指定 `figures`，仅旧版统一多图型配置需要 `variant_targets`。"
    )
    lines.append(
        "- 若认可其余项的推荐默认值，可在补齐必填项后显式回复确认并设置 `use_defaults=true` 且 `confirmed=true`；否则逐项指定后设置 `confirmed=true`。"
    )
    return "\n".join(lines)


def describe_intake(answers: dict[str, Any] | None = None) -> dict[str, Any]:
    """Validate, normalize, and describe the complete startup intake checklist without side effects.

    Returns a JSON-ready dictionary containing:
      - ok: True iff no validation errors occurred
      - ready: True iff ok, no missing fields, and confirmed is explicitly True
      - confirmed, use_defaults, allow_reinit: normalized control booleans
      - missing: ordered list of still-missing fields (includes 'confirmed' until confirmed=True)
      - supplied: ordered list of valid question keys explicitly provided by the user
      - defaulted: ordered list of question keys filled via explicit `use_defaults=True`
      - questions: full ordered catalogue with explicit choices, defaults, status, and values
      - groups: grouped question summary for plain Agent Q&A
      - answers: normalized JSON intake dictionary (no silent defaults on partial replies)
      - errors: structured list of validation errors [{field, code, message}]
      - preset_info / official_rules: resolved official 2025-2026 rules once a valid preset is supplied
      - qa_prompt_markdown: plain-text grouped Q&A prompt for conversational agents
    """
    errors: list[dict[str, str]] = []

    def _add_error(field: str, code: str, message: str) -> None:
        errors.append({"field": field, "code": code, "message": message})

    raw_answers: dict[str, Any]
    if answers is None:
        raw_answers = {}
    elif isinstance(answers, dict):
        raw_answers = dict(answers)
    else:
        _add_error("answers", "invalid_type", "intake answers must be a JSON object (dict) or null.")
        raw_answers = {}

    presets = _get_presets()
    inherited, previous = {}, {}
    history_from = raw_answers.get("history_from")
    if history_from is not None:
        if str(raw_answers.get("control_mode", "")).strip().lower() != "history":
            _add_error("history_from", "invalid_combination", "请切换到历史方案模式或移除来源路径。")
        else:
            try:
                if not isinstance(history_from, str) or _SECRET_VALUE_RE.search(history_from):
                    raise ValueError("Invalid history path")
                inherited, previous = startup.history(history_from)
                if "figure_palette" in raw_answers and raw_answers["figure_palette"] != "custom":
                    inherited.pop("figure_colors", None)
                if "figure_style" in raw_answers and raw_answers["figure_style"] != inherited.get("figure_style"):
                    inherited.pop("figure_style_family", None)
                    inherited.pop("figure_style_custom", None)
                lang = presets.get(str(raw_answers.get("preset", "")).strip().lower(), {}).get("lang")
                style = inherited.get("writing_style")
                if (lang == "en" and style == "zh_contest") or (lang == "zh" and style == "mcm_report"):
                    inherited.pop("writing_style")
                raw_answers = {**inherited, **raw_answers}
            except (OSError, ValueError, RuntimeError):
                _add_error("history_from", "invalid_history", "请选择本机含已确认方案的工作区。")

    # A user can name a family directly, even via a host that exposes only figure_style.
    family = str(raw_answers.get("figure_style", "")).strip().lower()
    style_ids = [*gallery.renderer().STYLE_FAMILIES, "nature"]
    named_styles = {label.split(" · ")[0]: key for key, label in gallery.STYLE_LABELS.items()}
    named_styles["nature 极简"] = "nature"
    resolved = _sheet_choice(family, style_ids, "s", 2) or named_styles.get(family.removesuffix("风"))
    if resolved:
        raw_answers["figure_style"] = family = resolved
    if family in gallery.renderer().STYLE_FAMILIES:
        if str(raw_answers.get("figure_style_family", family)).strip().lower() not in ("auto", family):
            _add_error("figure_style_family", "invalid_combination", "Two different layout families were selected.")
        raw_answers.update(figure_style="academic", figure_style_family=family)

    # Probe preset & diagram_engine early only to compute dynamic recommended defaults in the catalogue.
    early_preset = raw_answers.get("preset")
    valid_early_preset = (
        early_preset.strip().lower()
        if isinstance(early_preset, str) and early_preset.strip().lower() in presets
        else None
    )
    early_diag = raw_answers.get("diagram_engine")
    valid_early_diag = (
        early_diag.strip().lower()
        if isinstance(early_diag, str) and early_diag.strip().lower() in ("html", "drawio", "tikz", "ai-schematic")
        else None
    )

    specs = _build_question_specs(preset_id=valid_early_preset, diagram_engine=valid_early_diag)
    for q in specs:
        if q["key"] == "figure_style_custom":
            q["dimensions"] = gallery.style_dimensions(str(raw_answers.get("figure_style", "")).lower())
        if q["key"] == "reference_ids":
            q["gallery"] = ["ai", "cns"]
            q["notes"] = "浏览完整目录用 mma figure catalog ai 或 mma figure catalog cns。"
    requested, _ = _normalize_deliverables(raw_answers.get("deliverables"))
    source, _ = _normalize_data_source(raw_answers.get("data_source"))
    scope, _ = _normalize_problem_scope(raw_answers.get("problem_scope"))
    from . import writing_reference
    inspected = startup.preflight(source, scope, valid_early_preset)
    spec_by_key = {q["key"]:q for q in specs}
    need_file_list = inspected["submission_files"]
    need_support = inspected["support"] or (
        valid_early_preset in ("cumcm","cumcm-docx") and
        (need_file_list or inspected["simulation"] or raw_answers.get("submission_files"))
    )
    # Scanned hints update recommendations only. Never override explicit answers.
    recommended_outputs = spec_by_key["deliverables"]["default"]
    raw_plans = raw_answers.get("subproblem_plans")
    if isinstance(raw_plans, dict) and not need_file_list and not inspected["simulation"]:
        preview = dict(raw_answers, problem_scope=scope, deliverables=requested,
                       subproblem_plans={"q"+str(k).lower().removeprefix("q"):v for k,v in raw_plans.items()})
        if startup.proof_only(preview):
            recommended_outputs[:] = ["paper"]
    if raw_answers.get("submission_files") or need_file_list:
        recommended_outputs.append("submission_data")
    if need_file_list and (requested is None or "submission_data" in requested):
        spec_by_key["submission_files"]["default"] = list(need_file_list)
    if need_support or raw_answers.get("submission_check") == "official_plus_support_zip":
        recommended_outputs.append("support_zip")
    if "support_zip" in (requested if requested is not None else recommended_outputs):
        spec_by_key["submission_check"]["default"] = "official_plus_support_zip"
    if raw_answers.get("solver_stack") in ("python","scipy_highs","ortools") and "code" in (requested or recommended_outputs):
        spec_by_key["code_delivery"]["default"] = "click_to_run"
    if inspected["simulation"]:
        spec_by_key["simulation_mode"].update(default=None, required_without_default=True)
    if valid_early_diag == "ai-schematic":
        spec_by_key["ai_diagram_opt_in"]["notes"] = "须单独授权外部生图，或改用 HTML、DrawIO、TikZ。"
    if raw_answers.get("figure_variants") not in (None, 1) and not raw_answers.get("figures"):
        spec_by_key["variant_targets"]["default"] = None
    if valid_early_preset in ("cumcm","cumcm-docx"):
        spec_by_key["submission_channel"]["notes"] = inspected["notices"][0]
    if "slides_pptx" in (requested or []):
        pptx = next(q for q in specs if q["key"] == "editable_pptx")
        pptx["default"] = True
        pptx["notes"] = "已选交付可编辑 PPTX，若要关闭导出，请同步取消 slides_pptx。"
    known_question_keys = {s["key"] for s in specs}
    known_all_keys = known_question_keys | set(CONTROL_FIELDS)

    def read_acceptance(field, known):
        value = raw_answers.get(field, [])
        if not isinstance(value, list) or not all(isinstance(k,str) and k in known for k in value):
            _add_error(field, "invalid_choice", f"{field} 仅接受公开的组名或字段列表。")
            return []
        return list(dict.fromkeys(value))

    accepted_groups = read_acceptance("accepted_groups", {g["id"] for g in INTAKE_GROUPS})
    accepted_fields = read_acceptance("accepted_fields", known_question_keys - set(CORE_REQUIRED_FIELDS))

    # 1. Strictly reject secrets, bypass attempts, deprecated fields, and arbitrary passthrough keys.
    for raw_key in raw_answers.keys():
        key = str(raw_key)
        if key in known_all_keys:
            continue
        if _SECRET_KEY_RE.search(key):
            _add_error(
                key,
                "secret_forbidden",
                f"Field '{key}' looks like a secret/API credential and is forbidden in intake. "
                "Configure optional external credentials separately via `mma config list` / `mma config set` in ~/.mathagent/config.toml.",
            )
        elif key.lower() in _BYPASS_KEYS:
            _add_error(
                key,
                "bypass_forbidden",
                f"Field '{key}' is forbidden: official 2025-2026 contest rules and deterministic quality gates cannot be bypassed.",
            )
        elif key.lower() in _DEPRECATED_KEYS:
            _add_error(
                key,
                "deprecated_field",
                f"Field '{key}' is retired (no dashboard/preview port, no elastic optional figure pool, and no mandatory A/B mode). "
                "Use `figure_variants` and `variant_targets` when deliberately requesting multi-type figure comparisons.",
            )
        else:
            _add_error(
                key,
                "unknown_field",
                f"Unrecognized intake field '{key}' (arbitrary passthrough is not allowed). Inspect describe_intake()['questions'] for valid keys.",
            )

    # 2. Validate control booleans strictly (never coerce strings like 'false' via bool()).
    def _parse_control_bool(field: str) -> bool:
        if field not in raw_answers or raw_answers[field] is None:
            return False
        val = raw_answers[field]
        if not isinstance(val, bool):
            _add_error(field, "invalid_type", f"'{field}' must be a boolean (true/false).")
            return False
        return val

    confirmed = _parse_control_bool("confirmed")
    use_defaults = _parse_control_bool("use_defaults")
    allow_reinit = _parse_control_bool("allow_reinit")

    # 3. Validate each explicitly provided question field.
    normalized: dict[str, Any] = {}
    supplied: list[str] = []
    defaulted: list[str] = []
    field_errors: set[str] = set()

    def _record_field_error(field: str, code: str, message: str) -> None:
        field_errors.add(field)
        if field in supplied:
            supplied.remove(field)
        _add_error(field, code, message)

    for q in specs:
        key = q["key"]
        if key not in raw_answers or raw_answers[key] is None:
            continue
        val = raw_answers[key]

        if key == "preset":
            if not isinstance(val, str) or not val.strip():
                _record_field_error(key, "invalid_value", f"preset must be one of {sorted(presets)}.")
            else:
                pid = val.strip().lower()
                if pid not in presets:
                    _record_field_error(key, "invalid_choice", f"Unknown preset '{pid}'. Valid presets: {sorted(presets)}.")
                else:
                    normalized[key] = pid
                    supplied.append(key)

        elif key == "title":
            if not isinstance(val, str) or not val.strip():
                _record_field_error(key, "invalid_value", "title must be a non-empty string.")
            else:
                cleaned = val.strip()
                if "\n" in cleaned or "\r" in cleaned or "\x00" in cleaned:
                    _record_field_error(key, "invalid_value", "title must be a single-line string.")
                elif len(cleaned) > 200:
                    _record_field_error(key, "invalid_value", "title must be at most 200 characters.")
                elif _SECRET_VALUE_RE.search(cleaned):
                    _record_field_error(key, "secret_forbidden", "title appears to contain a secret token, which is forbidden.")
                else:
                    normalized[key] = cleaned
                    supplied.append(key)

        elif key == "problem_scope":
            scope_val, err_msg = _normalize_problem_scope(val)
            if err_msg:
                _record_field_error(key, "invalid_value", err_msg)
            else:
                normalized[key] = scope_val
                supplied.append(key)

        elif key == "data_source":
            ds_val, err_msg = _normalize_data_source(val)
            if err_msg:
                _record_field_error(key, "invalid_value", err_msg)
            else:
                normalized[key] = ds_val
                supplied.append(key)

        elif key == "deliverables":
            deliv_val, err_msg = _normalize_deliverables(val)
            if err_msg:
                _record_field_error(key, "invalid_value", err_msg)
            else:
                normalized[key] = deliv_val
                supplied.append(key)

        elif key == "template_path":
            if (not isinstance(val, str) or not val.strip() or startup._remote(val.strip()) or any(c in val for c in "\n\r\x00")
                    or _SECRET_VALUE_RE.search(val)):
                _record_field_error(key, "invalid_value", "Provide a local template file path.")
                continue
            try:
                template = Path(val.strip()).expanduser().absolute()
                if not startup._local_file(template) or not template.is_file():
                    raise ValueError
            except (OSError, ValueError, RuntimeError):
                _record_field_error(key, "invalid_value", "Choose an existing local template file.")
                continue
            normalized[key] = str(template.resolve())
            supplied.append(key)

        elif key in {"deadline", "budget_minutes", "max_parallel", "contest_year", "paper_sections",
                     "method_ids", "algorithm_ids", "writing_reference", "figures", "default_variants",
                     "rules_documents", "submission_files", "subproblem_plans", "contest_context"}:
            try:
                normalized[key] = startup.extra_value(q, val, _SECRET_VALUE_RE)
                supplied.append(key)
            except (OSError, ValueError, TypeError, OverflowError, RuntimeError) as exc:
                _record_field_error(key, "invalid_value", str(exc))

        elif key in _GALLERY_LISTS:
            try:
                normalized[key] = _gallery_list(key, val)
                supplied.append(key)
            except ValueError as exc:
                _record_field_error(key, "invalid_choice", str(exc))

        elif key == "decision_page":
            from . import editorial
            try:
                normalized[key] = editorial.preference(val)
                supplied.append(key)
            except (TypeError, ValueError) as exc:
                _record_field_error(key, "invalid_value", str(exc))

        elif key == "simulation_contract":
            from .simulation import validate
            try:
                normalized[key] = validate(normalized.get("simulation_mode"),val)
                supplied.append(key)
            except (TypeError, ValueError) as exc:
                _record_field_error(key, "invalid_value", str(exc))

        elif key == "visual_profile":
            from . import visual_profile
            try:
                normalized[key] = visual_profile.normalize(valid_early_preset, val)
                supplied.append(key)
            except ValueError as exc:
                _record_field_error(key, "invalid_value", str(exc))

        elif key == "figure_style_custom":
            options = gallery.style_dimensions()
            if not isinstance(val, dict) or any(dim not in options or item not in options[dim]
                                                for dim, item in val.items()):
                _record_field_error(key, "invalid_choice", f"Use an object with these settings: {options}.")
            else:
                normalized[key] = dict(val)
                supplied.append(key)

        elif key == "figure_colors":
            if (not isinstance(val, list) or len(val) < 2 or
                    any(not isinstance(c, str) or not re.fullmatch(r"#[A-Fa-f0-9]{6}", c) for c in val) or
                    len({c.upper() for c in val}) != len(val)):
                _record_field_error(key, "invalid_value", "Specify at least two distinct #RRGGBB colors.")
            else:
                normalized[key] = [c.upper() for c in val]
                supplied.append(key)

        elif key == "figure_types":
            count = raw_answers.get("figure_variants")
            ft_val, err_msg = normalize_figure_types(val, count if isinstance(count, int) else None)
            if err_msg:
                _record_field_error(key, "invalid_value", err_msg)
            else:
                normalized[key] = ft_val
                supplied.append(key)

        elif key == "figure_variants":
            if isinstance(val, bool) or not isinstance(val, int) or val < 1:
                _record_field_error(
                    key,
                    "invalid_value",
                    "figure_variants must be a positive integer >= 1 (1 = no comparison; >=2 = total distinct chart types per target, no fixed cap).",
                )
            else:
                normalized[key] = val
                supplied.append(key)

        elif key == "variant_targets":
            vt_val, err_msg = normalize_variant_targets(val)
            if err_msg:
                _record_field_error(key, "invalid_value", err_msg)
            else:
                normalized[key] = vt_val
                supplied.append(key)

        elif key == "figure_palette":
            pal_val, err_msg = _normalize_palette(val)
            if err_msg:
                _record_field_error(key, "invalid_choice", err_msg)
            else:
                normalized[key] = pal_val
                supplied.append(key)

        elif q["type"] == "boolean":
            if not isinstance(val, bool):
                _record_field_error(key, "invalid_type", f"'{key}' must be a boolean (true/false).")
            else:
                normalized[key] = val
                supplied.append(key)

        elif q["type"] == "enum":
            if not isinstance(val, str) or not val.strip():
                _record_field_error(key, "invalid_choice", f"'{key}' must be one of {q['choices']}.")
            else:
                low = val.strip().lower()
                allowed = [str(c) for c in (q["choices"] or [])]
                if low not in allowed and not (key=="writing_style" and low in writing_reference.LEGACY):
                    _record_field_error(key, "invalid_choice", f"Invalid '{key}' value {val!r}. Valid choices: {allowed}.")
                else:
                    normalized[key] = low
                    supplied.append(key)

    # 4. Apply recommended defaults ONLY when `use_defaults=True` (never for core fields, never for confirmed, never for variant_targets when figure_variants > 1).
    stats_fields = {"stats_en_abstract", "stats_data_fallback"}
    stats_applicable = normalized.get("preset") in ("stats", "stats-docx")
    if use_defaults or accepted_groups or accepted_fields:
        for q in specs:
            key = q["key"]
            if not (use_defaults or q["group"] in accepted_groups or key in accepted_fields):
                continue
            if key in accepted_fields and normalized.get(key) == q["default"] and key in supplied:
                supplied.remove(key)
                defaulted.append(key)
            if key in stats_fields and not stats_applicable:
                continue
            if key in normalized or key in field_errors:
                continue
            if q["required_without_default"]:
                continue
            default_val = q["default"]
            if default_val is None:
                continue
            normalized[key] = default_val.copy() if isinstance(default_val, (list, dict)) else default_val
            defaulted.append(key)

    if scope and scope != "all":
        extra = set(normalized.get("subproblem_plans", {})) - {"q"+n for n in scope.split(",")}
        if extra:
            _record_field_error("subproblem_plans", "invalid_combination", f"逐问方案超出求解范围 {sorted(extra)}。")
    if normalized.get("submission_files") and "deliverables" in normalized and "submission_data" not in normalized["deliverables"]:
        _record_field_error("deliverables", "invalid_combination", "指定了提交文件，请勾选 submission_data 或修改提交范围。")
    if need_file_list and any(name not in normalized.get("submission_files",[]) for name in need_file_list):
        inspected["notices"].append("请核对发现的提交文件与本次交付范围。缺少的文件须经核实后排除，不能声称已完成提交。")
    if normalized.get("figure_palette")=="custom" and "figure_colors" not in normalized and "figure_colors" not in field_errors:
        _record_field_error("figure_colors","missing_required","自定义配色须提供至少两个不同的 #RRGGBB 色值。")
    if normalized.get("figures"):
        try:
            normalized["figures"] = visual.validate_figure_plan(normalized)
            for k, val in {"figure_types":["auto"], "figure_variants":1, "default_variants":1}.items():
                normalized.setdefault(k, val)
        except ValueError as exc:
            _record_field_error("figures", "invalid_combination", str(exc))
    style=normalized.get("writing_style")
    if normalized.get("writing_reference"):
        reference=normalized["writing_reference"]
        if style and style not in writing_reference.BY_REFERENCE:
            _record_field_error("writing_reference","invalid_combination","个人风格或现场定制才会使用本地论文。")
        elif style in ("personal_cumcm","personal_mcm") and Path(reference["path"] if isinstance(reference,dict) else reference).suffix.lower()!=".pdf":
            _record_field_error("writing_reference","invalid_combination","个人风格请指定对应 PDF。源文件可选现场定制。")
        elif style:
            try:
                preview=writing_reference.source_check(style,reference)
                inspected["writing_reference"]=preview
                if not preview["ok"]:
                    _record_field_error("writing_reference","manual_review",preview["reason"])
            except (ValueError,OSError,TypeError,RuntimeError):
                _record_field_error("writing_reference","invalid_value","无法安全读取参考稿。请检查本地文件。")
    if normalized.get("preset"):
        expected_lang = {"mcm_report":"en","zh_contest":"zh"}.get(normalized.get("writing_style"))
        if expected_lang and expected_lang != presets[normalized["preset"]]["lang"]:
            _record_field_error("writing_style","invalid_combination","选定的写作语言不符合赛制要求。")
    if normalized.get("stats_data_fallback") in ("public_only","public_then_simulation"):
        if "additional_data" in supplied and normalized["additional_data"] != "public":
            _record_field_error("additional_data","invalid_combination","统计补充数据方式与外部数据许可冲突。")
        elif "additional_data" in defaulted:
            normalized["additional_data"] = "public"
            defaulted.remove("additional_data")
    from . import visual_profile
    width_limit = visual_profile.check_width(normalized)
    if width_limit and width_limit[0] == "visual_profile":
        _record_field_error("visual_profile", "invalid_combination", width_limit[1])
    # 5. Cross-field validation & conditional `variant_targets` handling.
    if "slides_pptx" in normalized.get("deliverables", []) and normalized.get("editable_pptx") is False:
        _record_field_error("editable_pptx", "invalid_combination",
                            "Enable editable_pptx or remove slides_pptx from the requested deliverables.")
    if normalized.get("figure_style") == "nature":
        if normalized.get("figure_style_family", "auto") != "auto":
            _record_field_error("figure_style_family", "invalid_combination", "Nature has its own style. Choose auto or use academic.")
        if set(normalized.get("figure_style_custom", {})) - {"grid", "lw"}:
            _record_field_error("figure_style_custom", "invalid_combination", "Nature supports only grid and lw overrides.")
    if "figure_colors" in normalized and normalized.get("figure_palette", "custom") != "custom":
        _record_field_error("figure_colors", "invalid_combination", "Set figure_palette to custom or remove the color list.")
    domain = normalized.get("reference_domain", "auto")
    if normalized.get("figure_reference") == "none":
        if normalized.get("reference_ids") or domain != "auto":
            _record_field_error("figure_reference", "invalid_combination", "Enable references or clear the requested source and IDs.")
    elif domain != "auto" and any(r not in gallery.by_id(domain) for r in normalized.get("reference_ids", [])):
        _record_field_error("reference_ids", "invalid_combination", "Choose reference IDs from the requested domain or use auto.")

    goals = normalized.get("figure_purposes", [])
    groups = normalized.get("figure_groups", [])
    pinned = normalized.get("figure_recipes", [])
    single = normalized.get("figure_layout") == "single_panel_only"
    if goals or groups or pinned or single:
        candidates = {rid: r for rid, r in gallery.by_id("recipes").items()
                      if (not goals or r["fit"] in goals) and (not groups or r["group"] in groups)
                      and (not pinned or rid in pinned) and not (single and assets.recipe_requires_multipanel(r))}
        labels = normalized.get("figure_types", [])
        if labels and labels != ["auto"]:
            resolved = {label: gallery.recipe_ids_for_label(label) for label in labels}
            conflicts = [label for label, ids in resolved.items()
                         if ids is not None and ids.isdisjoint(candidates)]
            if conflicts:
                _record_field_error("figure_types", "invalid_combination",
                                    f"所选图型与版面或图库选择不兼容，请调整 {conflicts}。")
            if all(ids is not None for ids in resolved.values()):
                permitted = set().union(*resolved.values())
                candidates = {rid: r for rid, r in candidates.items() if rid in permitted}
        for field, choices, attr in (("figure_recipes", pinned, "recipe"), ("figure_groups", groups, "group"),
                                     ("figure_purposes", goals, "fit")):
            covered = {r[attr] for r in candidates.values()}
            missing_choices = [name for name in choices if name not in covered]
            if missing_choices:
                _record_field_error(field, "invalid_combination",
                                    f"无法同时满足以下选项 {missing_choices}。请核对图型、用途、配方和单面板限制。")
    if normalized.get("diagram_engine") == "drawio":
        for tid in normalized.get("diagram_templates", []):
            if "drawio" not in gallery.by_id("templates")[tid]["engines"]:
                _record_field_error("diagram_templates", "invalid_combination",
                                    f"{tid} has no DrawIO source. Choose HTML or another template.")
    if normalized.get("diagram_engine") in ("tikz", "ai-schematic") and normalized.get("diagram_templates"):
        _record_field_error("diagram_templates", "invalid_combination",
                            "当前模板库适用于 HTML 和 DrawIO。请清空模板列表或切换到兼容引擎。")
    if "preset" in normalized and not stats_applicable:
        for field in sorted(stats_fields.intersection(normalized)):
            _record_field_error(field, "invalid_combination", f"{field} applies only to stats or stats-docx.")
    template_mode = normalized.get("template_mode")
    custom_template = template_mode in ("custom_latex", "custom_docx")
    if custom_template:
        if "preset" in normalized and template_mode != "custom_" + presets[normalized["preset"]]["mode"]:
            _record_field_error("template_mode", "invalid_combination", "Select a preset matching the custom template format.")
        suffixes = (".tex",) if template_mode == "custom_latex" else (".docx", ".dotx")
        if "template_path" in normalized and Path(normalized["template_path"]).suffix.lower() not in suffixes:
            hint = (" 旧版 .doc 格式说明请通过 rules_documents 登记。实际套版须先转换成 .docx 或 .dotx。"
                    if Path(normalized["template_path"]).suffix.lower() == ".doc" else "")
            _record_field_error("template_path", "invalid_combination", f"Expected a template ending in {suffixes}." + hint)
    elif template_mode == "preset" and "template_path" in normalized:
        _record_field_error("template_path", "invalid_combination", "Choose a custom template mode or omit template_path.")
    if "figures" in normalized or "figure_types" in normalized or normalized.get("variant_targets"):
        normalized.setdefault("figure_variants", 1)
    if "figure_variants" in normalized:
        normalized.setdefault("default_variants", 1)
        normalized.setdefault("figure_types", ["auto"])
    eff_variants = normalized.get("figure_variants")
    if eff_variants == 1:
        if "variant_targets" in normalized:
            if normalized["variant_targets"]:
                _record_field_error(
                    "variant_targets",
                    "invalid_combination",
                    "variant_targets must be empty when figure_variants is 1 (1 = no variant comparison). "
                    "Set figure_variants >= 2 to generate multi-type variants for those targets.",
                )
        elif "variant_targets" not in field_errors:
            normalized["variant_targets"] = []
    elif isinstance(eff_variants, int) and eff_variants > 1:
        if "variant_targets" in normalized and len(normalized["variant_targets"]) == 0:
            _record_field_error(
                "variant_targets",
                "required_when_variants",
                f"variant_targets must list at least one suffix-free figure stem when figure_variants={eff_variants} (> 1).",
            )

    if normalized.get("diagram_engine") == "ai-schematic" and normalized.get("ai_diagram_opt_in") == "offline_vector":
        _record_field_error(
            "ai_diagram_opt_in",
            "invalid_combination",
            "ai_diagram_opt_in cannot be 'offline_vector' when diagram_engine is 'ai-schematic'. "
            "Set ai_diagram_opt_in='external_if_configured' or choose an offline diagram_engine ('html', 'drawio', 'tikz').",
        )

    # 6. Compute ordered `missing` list (distinguishing supplied, defaulted, conditional, missing, error).
    missing: list[str] = []
    selected = set(normalized.get("deliverables", []))
    paper = not selected or "paper" in selected
    proof_only = startup.proof_only(normalized)
    visuals = (paper and not proof_only) or bool(selected & {"figures", "slides_pptx"} or normalized.get("figures")
                            or normalized.get("variant_targets") or normalized.get("editable_pptx")
                            or normalized.get("diagram_engine") == "ai-schematic"
                            or normalized.get("figure_palette") == "custom" or (eff_variants or 1) > 1)
    unneeded = {"default_variants", "figure_types", "figure_variants", "figure_style_family"}
    if "code" not in (selected or recommended_outputs):
        unneeded.add("code_delivery")
        if normalized.get("code_delivery") == "click_to_run":
            _record_field_error("code_delivery","invalid_combination","请在交付物中勾选 code。")
    if normalized.get("code_delivery") == "click_to_run" and normalized.get("solver_stack") in ("matlab","r"):
        _record_field_error("code_delivery","invalid_combination","无参导出适用于 Python。请为所选语言保留原始脚本与运行说明。")
    if not visuals and normalized.get("plot_bridge","python_only") != "python_only":
        _record_field_error("plot_bridge","invalid_combination","需要绘图数据时请指定要交付的图表。")
    if normalized.get("simulation_mode") not in ("official_live", "local_surrogate"):
        unneeded.add("simulation_contract")
    else:
        spec_by_key["simulation_contract"]["required"] = True
        if normalized["simulation_mode"] == "local_surrogate":
            spec_by_key["simulation_contract"]["example"] = {"scope":"已标定的场景范围内，不能外推到真实平台",
                                                            "identity_policy":"support_only"}
    if proof_only:
        unneeded.update(("sensitivity_mode", "solver_stack", "baseline_strategy", "validation_plan"))
    if not paper:
        if normalized.get("decision_page"):
            _record_field_error("decision_page","invalid_combination","简报需要逐项回查正文，请同时选择 paper。")
        unneeded.update(q["key"] for q in specs if q["group"] == "writing")
        unneeded.update(("reviewer_mode","compile_mode"))
    if not visuals:
        unneeded.update(q["key"] for q in specs if q["group"] in ("figures_and_visualization","diagrams"))
        unneeded.update(("ai_diagram_opt_in", "vision_qc_mode"))
    if normalized.get("data_source") in DATA_SOURCE_SPECIAL_TOKENS:
        unneeded.add("data_copy_policy")
    if normalized.get("subagent_mode") == "off":
        unneeded.add("max_parallel")
    if normalized.get("data_source") == "none":
        unneeded.update(("cleaning_policy","missing_policy"))
    if normalized.get("diagram_engine") in ("tikz","ai-schematic"):
        unneeded.add("diagram_templates")
    if "submission_data" not in (selected or recommended_outputs) and not need_file_list:
        unneeded.add("submission_files")
    if normalized.get("figure_reference") == "none":
        unneeded.update(("reference_domain","reference_ids"))
    if normalized.get("writing_style") in writing_reference.BY_REFERENCE:
        unneeded.discard("writing_reference")
    if custom_template:
        unneeded.discard("template_path")
    if eff_variants and eff_variants > 1:
        unneeded.discard("variant_targets")
    else:
        unneeded.add("variant_targets")
    # Keep neutral compatibility values for older renderers. They are not new
    # choices or accepted recommendations, even if a client replays answers.
    derived = set()
    for q in specs:
        key = q["key"]
        if key in unneeded:
            q["required"] = False
            if key not in normalized and key not in field_errors and q["default"] is not None and confirmed:
                normalized[key] = q["default"]
            if key in normalized and normalized[key] == q["default"] and key not in field_errors:
                derived.add(key)
                if key in defaulted:
                    defaulted.remove(key)
                if key in supplied:
                    supplied.remove(key)
            continue
        if key == "writing_reference" and normalized.get("writing_style") not in writing_reference.BY_REFERENCE:
            continue
        if key == "figure_colors" and normalized.get("figure_palette") != "custom":
            continue
        if (key in stats_fields and not stats_applicable) or (key == "template_path" and not custom_template):
            continue
        if key == "variant_targets":
            if isinstance(eff_variants, int) and eff_variants > 1:
                if key not in normalized or not normalized[key]:
                    missing.append(key)
            continue
        if key not in normalized:
            missing.append(key)

    if normalized.get("control_mode") == "history" and not history_from:
        missing.append("history_from")
    if not confirmed:
        missing.append("confirmed")

    # 7. If caller explicitly set `confirmed=True` while required fields are still missing, emit clear validation errors.
    if confirmed and missing:
        for mk in missing:
            if mk in field_errors:
                continue
            if mk in CORE_REQUIRED_FIELDS:
                _add_error(
                    mk,
                    "missing_required",
                    f"Required user-supplied field '{mk}' is missing (must be explicitly provided even when use_defaults=true).",
                )
            elif mk == "simulation_contract":
                _add_error(mk,"missing_required","请核实仿真条件和身份保护范围，无法使用默认值。")
            elif mk == "figure_colors":
                _add_error(mk, "missing_required", "Custom colors require two or more explicit #RRGGBB values.")
            elif mk == "template_path":
                _add_error(mk, "missing_required", "A custom template requires an explicit template_path.")
            elif mk == "variant_targets":
                _add_error(
                    mk,
                    "missing_required",
                    f"variant_targets is required when figure_variants={eff_variants} (> 1); provide suffix-free figure stems (e.g. ['fig_q1_result']).",
                )
            else:
                _add_error(
                    mk,
                    "missing_required",
                    f"Field '{mk}' is missing (no silent defaults on partial replies; either supply '{mk}' explicitly or set use_defaults=true after reviewing shown defaults).",
                )

    # Attach control flags to normalized answers (never mutate caller dict).
    normalized["confirmed"] = confirmed
    normalized["use_defaults"] = use_defaults
    normalized["allow_reinit"] = allow_reinit
    if accepted_groups:
        normalized["accepted_groups"] = accepted_groups
    if defaulted:
        normalized["accepted_fields"] = list(defaulted)
    if history_from and previous:
        normalized["history_from"] = history_from

    # 8. Build enriched questions list & group summaries.
    group_map = {g["id"]: g for g in INTAKE_GROUPS}
    questions_out: list[dict[str, Any]] = []
    for q in specs:
        key = q["key"]
        if key in field_errors:
            status = "error"
        elif key in supplied:
            status = "supplied"
        elif key in defaulted:
            status = "defaulted"
        elif key == "variant_targets" and key not in missing:
            status = "conditional"
        elif key in missing:
            status = "missing"
        else:
            status = "conditional"
        origin = None
        if key in normalized:
            origin = ("derived" if key in derived else "recommended" if key in defaulted
                      else "history" if key in inherited and normalized[key]==inherited[key]
                      else "explicit" if key in supplied else "derived")
        applicable = key in missing or key in field_errors or key in supplied or (
            key not in unneeded and key in normalized and key != "variant_targets")
        questions_out.append({
            **q, "origin": origin,
            "applicable": applicable,
            "group_title": group_map[q["group"]]["title"],
            "status": status,
            "value": normalized.get(key),
        })

    groups_out: list[dict[str, Any]] = []
    for g in INTAKE_GROUPS:
        gid = g["id"]
        g_keys = [q["key"] for q in questions_out if q["group"] == gid]
        groups_out.append({
            "id": gid,
            "title": g["title"],
            "description": g["description"],
            "question_keys": g_keys,
            "applicable_keys": [q["key"] for q in questions_out if q["group"] == gid and q["applicable"]],
            "supplied_keys": [k for k in g_keys if k in supplied],
            "defaulted_keys": [k for k in g_keys if k in defaulted],
            "missing_keys": [k for k in g_keys if k in missing],
        })

    ok = len(errors) == 0
    ready = ok and len(missing) == 0 and confirmed

    preset_info: dict[str, Any] | None = None
    official_rules: dict[str, Any] | None = None
    if "preset" in normalized:
        pid = normalized["preset"]
        preset_info = dict(presets[pid])
        preset_info["id"] = pid
        from .contest_rules import resolve
        context = dict(normalized.get("contest_context") or {})
        year = normalized.get("contest_year","preset")
        if year != "preset":
            if str(context.get("year", year)) != year:
                _record_field_error("contest_context","invalid_combination","规则年份与所选比赛年份不一致，请核对。")
                ok = ready = False
            context["year"] = int(year)
        try:
            official_rules = resolve(pid, context)
        except ValueError as exc:
            _record_field_error("contest_context","invalid_value",str(exc))
            ok = ready = False

    if ready:
        summary = f"Startup intake is complete and confirmed for preset '{normalized['preset']}' ({normalized['title']})."
        next_action = "Call init_workspace(workspace, intake=answers) or `mma init <workspace> --intake <path>`."
    elif not ok:
        summary = f"Startup intake has {len(errors)} validation error(s) and cannot proceed."
        next_action = "Fix all reported validation errors and re-run describe_intake() before confirming."
    elif missing == ["confirmed"]:
        summary = "All startup options are resolved; awaiting explicit user confirmation (confirmed=true)."
        next_action = "Present the resolved answers to the user and set confirmed=true only after explicit confirmation."
    else:
        non_confirm_missing = [m for m in missing if m != "confirmed"]
        summary = (
            f"Startup intake is incomplete: {len(non_confirm_missing)} field(s) unanswered "
            f"(supplied={len(supplied)}, defaulted={len(defaulted)})."
        )
        next_action = (
            "Ask the user for the missing grouped choices (or collect core fields preset/title/problem_scope/data_source "
            "plus explicit use_defaults=true & confirmed=true after showing recommended defaults)."
        )

    confirmation = startup.receipt(questions_out, normalized, preset_info, official_rules, missing, previous,
                                   errors, preflight_info=inspected)
    palette = normalized.get("figure_palette")
    warnings = [width_limit[1]] if width_limit else []
    if palette in gallery.renderer().PALETTES or palette in CNS_PALETTE_SHORTHANDS or normalized.get("figure_colors"):
        count = max((entry.get("series_count", 0) for entry in normalized.get("figures", {}).values()), default=0)
        selection = {"colors":normalized["figure_colors"]} if normalized.get("figure_colors") else {"palette":palette}
        review = visual.inspect_visual(**selection, series_count=count or None)
        warnings.extend(review.get("warnings", []))
    for name, item in normalized.get("figures", {}).items():
        if item.get("data_profile"):
            report = visual.inspect_visual(data_profile=item["data_profile"], chart_types=item["types"])
            warnings.extend(f"{name} · {w}" for w in report.get("warnings", []))
    confirmation["visual_warnings"] = warnings
    qa_md = _render_qa_markdown(
        groups_out,
        questions_out,
        supplied=supplied,
        defaulted=defaulted,
        missing=missing,
        errors=errors,
        confirmed=confirmed,
        use_defaults=use_defaults,
        ready=ready,
    )

    return {
        "ok": ok,
        "ready": ready,
        "confirmed": confirmed,
        "use_defaults": use_defaults,
        "allow_reinit": allow_reinit,
        "missing": missing,
        "supplied": supplied,
        "defaulted": defaulted,
        "core_required_fields": list(CORE_REQUIRED_FIELDS),
        "questions": questions_out,
        "confirmation": confirmation,
        "groups": groups_out,
        "answers": normalized,
        "errors": errors,
        "preset_info": preset_info,
        "official_rules": official_rules,
        "summary": summary,
        "next_action": next_action,
        "qa_prompt_markdown": qa_md,
        "schema_version": SCHEMA_VERSION,
    }

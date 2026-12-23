"""Lightweight, zero-dependency MCP stdio server (JSON-RPC 2.0) over mathagent_kit core.

Exposes high-cohesion modeling, figure, gate, and delivery tools + domain contract resources:
- Startup intake checklist (`get_startup_checklist`) and user-confirmed workspace initialization across official 2025-2026 competition presets (`init_workspace`)
- HMML-Lite 96-method mathematical modeling knowledge base + 32 verified pure-Python algorithm helpers (`recommend_modeling_methods`)
- 6-dimension deterministic modeling risk probe & SymPy dimensional/invariant sanity checker (`probe_modeling_risks`)
- Human Gate decision approval & shared `DECISION_LOG.md` manager (`record_modeling_decision`)
- Versioned per-subproblem experiment ledger & Baseline-vs-Improved Arena (`manage_experiments`)
- Manuscript claim-to-ledger traceability, L1–L4 parameter audit, ModelingBench-Mini & ModelingJudge 100-pt rubric (`verify_claim_trace`)
- Optional credential book inspection (`get_credential_guide`) with zero-block offline fallbacks
- Full-chain change-impact ripple audit & cross-artifact consistency check (`check_change_impact`)
- One-stop figure planning router (triplet blueprint + recipes + CNS playbooks + templates + audited palette)
- Figure recipes (274 full-code recipes incl. 156 journal, 5 Rougier ornaments, and 4 triplet composites) & 188 diagram templates
- Deduplicated paper composition reference picker (2,535 AI refs with semantic+layout Top-30 + CC-BY CNS cross-disciplinary refs)
- Offline CNS journal figure layout playbook search (13,048 entries + optional 3x2 visual contact sheet) & WCAG/grayscale-audited role palettes
- Native editable PowerPoint (.pptx) exporter from HTML diagrams via Playwright DOM probe (with <img> & HTML <sub>/<sup>)
- Layered editable 3D scientific mechanism diagram builder (coordinate ruler grid + declarative SVG/HTML overlay -> PDF & PPTX)
- Deliberate multi-type figure variant listing and promotion (`select_figure_variant`)
- Academic literature & real BibTeX search (5 sources + arXiv)
- Contest presets & style specs
- Stage quality gate runner (analysis/modeling/code/figures/writing/compile/all; hard blocking on deterministic violations + evidence triplet check + next_actions)
- Visual figure QC ledger (files optional for status mode)
- Async external LLM reviewer (start/status, respects config timeout)
- Controlled workspace Python execution (bundled scientific runtime + path & timeout guard)
- LaTeX compilation & Word (.docx) native OMML export
- Live 6-stage progress & event reporter (`report_progress`)
"""

from __future__ import annotations

import base64
import os
import json
import sys
from pathlib import Path
from typing import Any

from . import interfaces, registry, visual
from . import __version__, assets, config, decisions, eval_judge, experiments, figure_variants, gallery, gates, intake, mechanism_overlay, modeling_kb, paths, pptx_export, progress, reviewer, runtime, workspace

PROTOCOL_VERSION = "2024-11-05"

_CONTROL_FLAG_DESCRIPTIONS: dict[str, str] = {
    "confirmed": (
        "Explicit user confirmation flag. Set true ONLY after the user explicitly confirms all startup "
        "selections; false or omitted blocks workspace initialization with zero side effects."
    ),
    "use_defaults": (
        "Explicitly accept shown recommended defaults for non-core questions (core fields preset, "
        "title, problem_scope, data_source, and variant_targets when figure_variants > 1 remain required)."
    ),
    "allow_reinit": (
        "Explicitly approve re-initializing an existing workspace directory."
    ),
}

_FREEFORM_CHOICE_KEYS: frozenset[str] = frozenset({"figure_palette"})


def _build_intake_properties() -> dict[str, Any]:
    """Build compact JSON Schema properties dynamically from intake.describe_intake()."""
    props: dict[str, Any] = {}
    for flag in intake.CONTROL_FIELDS:
        props[flag] = {
            "type": "boolean",
            "description": _CONTROL_FLAG_DESCRIPTIONS.get(
                flag,
                f"Startup intake control boolean flag '{flag}'.",
            ),
        }

    props.update({
        "accepted_groups":{"type":"array","items":{"type":"string","enum":[r["id"] for r in registry.INTAKE_GROUPS]},
                           "description":"Only groups whose displayed defaults the user has accepted."},
        "accepted_fields":{"type":"array","items":{"type":"string"},"description":"Accepted per-field recommendations."},
        "history_from":{"type":"string","description":"Local confirmed project directory for history mode."},
    })
    catalogue = intake.describe_intake(None)
    for q in catalogue.get("questions") or []:
        if not isinstance(q, dict):
            continue
        key = str(q.get("key") or "").strip()
        if not key:
            continue
        qtype = str(q.get("type") or "string").strip()
        label = str(q.get("label") or key).strip()
        prompt = str(q.get("prompt") or "").strip()
        desc = f"{label}: {prompt}" if prompt and prompt != label else label
        str_choices = [
            c.strip()
            for c in (q.get("choices") or [])
            if isinstance(c, str) and c.strip()
        ]

        prop: dict[str, Any]
        if key == "contest_context":
            prop = {"type": "object", "additionalProperties":False, "properties":{
                "mode":{"enum":["practice","research","official"]},
                "year":{"type":["integer","string"]},
                "rules":{"type":"array","items":{"type":"object"}},
                **{k:{"type":"string"} for k in ("division","language","team","problem")},
                **{k:{"type":"boolean"} for k in ("ai_used","independent_work","independent_review","human_verified")}}}
        elif key == "subproblem_plans":
            prop = dict(registry.SUBPROBLEM_SCHEMA)
        elif key == "figures":
            prop = dict(visual.FIGURES_SCHEMA)
        elif qtype == "boolean":
            prop = {"type": "boolean"}
        elif qtype == "object" and "schema" in q:
            prop = dict(q["schema"])
        elif qtype == "object":
            prop = {"type": "object", "additionalProperties": False,
                    "properties": {dim: {"type": "string", "enum": values}
                                   for dim, values in q["dimensions"].items()}}
        elif qtype == "integer":
            prop = {"type": "integer"}
            if key == "figure_variants":
                prop["minimum"] = 1
        elif qtype == "string_list":
            items_schema: dict[str, Any] = {"type": "string"}
            if str_choices and key not in _FREEFORM_CHOICE_KEYS:
                items_schema["enum"] = str_choices
            prop = {"type": "array", "items": items_schema}
        elif qtype == "enum":
            prop = {"type": "string"}
            if key in _FREEFORM_CHOICE_KEYS:
                if str_choices:
                    desc = (
                        f"{desc} Built-in choices: {', '.join(str_choices)}; "
                        "also accepts CNS shorthands (cns:*) and offline CNS palette IDs."
                    )
            elif str_choices:
                prop["enum"] = str_choices
        else:
            prop = {"type": "string"}

        for bound in ("minimum","maximum"):
            if bound in q:
                prop[bound] = q[bound]
        if section := q.get("gallery"):
            desc += f" Browse via browse_figure_gallery: {section}."
        prop["description"] = desc
        props[key] = prop

    return props


_INTAKE_PROPERTIES: dict[str, Any] = _build_intake_properties()

_INTAKE_OBJECT_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": _INTAKE_PROPERTIES,
    "additionalProperties": True,
}

TOOLS: list[dict[str, Any]] = [
    *interfaces.tool_definitions(),
    {
        "name": "get_startup_checklist",
        "description": (
            "Use summary=true for normal interviews. Inspect or validate the startup checklist without writing files. "
            "Returns a compact checklist {ok, ready, missing, groups, questions, answers, errors, summary, next_action, ...} "
            "with all groups and complete choices (pass full=true for verbose choice_labels, notes, and qa_prompt_markdown). "
            "Always call this first, present unresolved questions to the user, and set confirmed=true ONLY after explicit user confirmation."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "answers": {
                    **_INTAKE_OBJECT_SCHEMA,
                    "description": "Optional partial or full intake answers object to normalize and validate.",
                },
                "summary": {"type":"boolean","description":"Return just active questions, current answers, errors and the next confirmation step."},
                "full": {
                    "type": "boolean",
                    "default": False,
                    "description": (
                        "Return the full verbose intake payload (including choice_labels, notes, group descriptions, "
                        "and qa_prompt_markdown). Default false returns a compact structured checklist."
                    ),
                },
            },
        },
    },
    {
        "name": "init_workspace",
        "description": (
            "Initialize a mathematical modeling competition workspace with preset templates, _utils/, _templates/, "
            ".mh/writing_spec.json, AGENTS.md/CLAUDE.md, and PROGRESS.md. "
            "Requires a complete, explicitly user-confirmed `intake` object (`confirmed: true`). "
            "Calling without a complete confirmed `intake` performs NO filesystem changes and returns `{ok: false, error, intake}` containing the startup checklist."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "workspace": {"type": "string", "description": "Target workspace directory path"},
                "intake": {
                    **_INTAKE_OBJECT_SCHEMA,
                    "description": (
                        "Complete, explicitly user-confirmed startup intake object (confirmed MUST be true only after explicit user confirmation). "
                        "Call get_startup_checklist first to collect and validate all required fields."
                    ),
                },
                "allow_reinit": {"type":"boolean"},
                "confirmed": {"type":"boolean","description":"Only after the user approves the entire plan."},
                "use_defaults": {"type":"boolean"},
                "copy_utils": {
                    "type": "boolean",
                    "default": True,
                    "description": "Whether to copy _utils/ and _templates/ helpers into the workspace (false matches CLI --no-utils).",
                },
            },
            "required": ["workspace"],
        },
    },
    {
        "name": "browse_figure_gallery",
        "description": (
            "Browse all visual choices before intake confirmation, locally and without network or writes. "
            "First show styles and palettes with include_images=true for numbered sample sheets. "
            "Use overview, purposes, groups, recipes, templates, publishers, custom, diagram_palettes, "
            "illustrations, ai or cns for detailed choices. Use item IDs in the indicated intake field. "
            "For styles, use each item's figure_style and figure_style_family. Continue at next_offset."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "section": {"type": "string", "enum": ["overview", *gallery.SECTIONS], "default": "overview"},
                "query": {"type": "string", "description": "Optional keyword(s), Chinese or English, or ID"},
                "category": {"type": "string", "description": "Recipe category, template category, publisher, venue, CNS discipline or builtin/cns palette group"},
                "fit": {"type": "string", "description": "Goal from purposes"},
                "group": {"type": "string", "description": "Recipe group ID"},
                "engine": {"type": "string", "enum": ["html", "drawio", "image"],
                           "description": "Templates only. Filter by available source or illustration examples."},
                "palette": {"type": "string", "enum": list(gallery.diagram_palettes()), "default": "ink"},
                "offset": {"type": "integer", "minimum": 0, "default": 0},
                "limit": {"type": "integer", "minimum": 1, "maximum": 100, "default": 20},
                "include_images": {"type": "boolean", "default": False,
                    "description": "Attach numbered style/palette guide or local thumbnails in order. Use limit=4 for thumbnails."},
            },
        },
    },
    {
        "name": "search_figure_recipes",
        "description": "Search the 274 curated scientific matplotlib chart recipes (including 156 journal recipes, 5 Rougier ornaments, and 4 triplet composites) using bilingual semantic matching.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Chinese or English keywords, e.g. '热力图', 'SHAP', 'Pareto', '三联 预测'"},
                "category": {"type": "string", "description": "Optional: basic | advanced | competition | empirical | academic | journal"},
                "fit": {"type": "string", "description": "Optional goal tag, e.g. 比大小, 看趋势, 看分布, 看关系, 看构成"},
                "group": {"type": "string", "description": "Chart group ID from browse_figure_gallery"},
                "workspace": {"type": "string", "description": "Use confirmed project preferences"},
                "code_only": {"type": "boolean", "default": False, "description": "Filter strictly to recipes with runnable code"},
                "limit": {"type": "integer", "default": 10},
            },
        },
    },
    {
        "name": "get_figure_recipe",
        "description": "Retrieve the complete runnable Python matplotlib recipe code and styling instructions for any of the 274 recipes.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "category": {"type": "string", "enum": ["basic", "advanced", "competition", "empirical", "academic", "journal"]},
                "number": {"type": "integer", "description": "Recipe number within the category (e.g. 1, 8, 16)"},
            },
            "required": ["category", "number"],
        },
    },
    {
        "name": "search_figure_templates",
        "description": "Search the 188 curated academic/competition diagram templates (.drawio / .html) by keyword, contest scene, or category.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Keywords, e.g. '总览', '迭代', '对比', 'pipeline'"},
                "scene": {"type": "string", "description": "Contest scene or alias: 国赛 | CUMCM | 美赛 | MCM | 华为杯 | 统计建模 | MathorCup | 电工杯"},
                "category": {"type": "string", "description": "Optional category id from gallery"},
                "palette": {"type": "string", "default": "auto", "enum": ["auto", *gallery.diagram_palettes()]},
                "workspace": {"type": "string", "description": "Project with selected template palette and illustration style"},
                "limit": {"type": "integer", "default": 10},
            },
        },
    },
    {
        "name": "get_figure_template",
        "description": "Get diagram template metadata, .drawio/.html source, and optionally its rendered PNG preview image.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "template_id": {"type": "string", "description": "Template ID from search_figure_templates, e.g. 'overview-competition'"},
                "palette": {"type": "string", "default": "auto", "enum": ["auto", *gallery.diagram_palettes()]},
                "workspace": {"type": "string", "description": "Project with selected template palette and illustration style"},
                "include_source": {"type": "boolean", "default": True},
                "include_preview_image": {"type": "boolean", "default": True},
            },
            "required": ["template_id"],
        },
    },
    {
        "name": "pick_reference_figures",
        "description": "Draw 6 deduplicated CC-BY paper figure layout references (2,535 offline AI top-venue refs or cross-disciplinary CC-BY CNS flagship refs with automatic offline fallback) and return a numbered 3x2 contact sheet image.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "workspace": {"type": "string", "description": "Absolute path to competition workspace directory"},
                "figure_name": {"type": "string", "description": "Target figure name starting with fig_, e.g. 'fig_arch_overview'"},
                "kind": {"type": "string", "default": "architecture", "enum": ["architecture", "method"]},
                "shape": {"type": "string", "default": "wide", "enum": ["wide", "square"]},
                "round": {"type": "integer", "default": 1, "minimum": 1, "maximum": 3},
                "domain": {"type": "string", "default": "auto", "enum": ["auto", "ai", "cns"], "description": "'ai' uses offline ref_gallery, 'cns' uses CC-BY CNS journal refs (auto-fallback to ai if offline), 'auto' routes non-CS disciplines to cns"},
                "discipline": {"type": "string", "default": "", "description": "Optional discipline: bio-med | phys-eng | energy-env | mat-chem | ai-comp | inter-soc"},
                "license_policy": {"type": "string", "default": "cc-by", "enum": ["cc-by", "preview-only", "all"]},
                "query": {"type": "string", "default": "", "description": "Optional bilingual semantic keywords to rank Top-30 pool before dedup draw"},
                "layout": {"type": "string", "default": "", "description": "Optional preferred topology layout tag (e.g. twin_streams, flow_drilldown, parallel_lanes, stage_columns, overview_detail)"},
            },
            "required": ["workspace", "figure_name"],
        },
    },
    {
        "name": "use_reference_figure",
        "description": "Commit a chosen reference figure ID (AI ref_gallery or CC-BY CNS gallery) into workspace/_mcm_ai/refs/ with provenance metadata.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "workspace": {"type": "string", "description": "Absolute path to competition workspace directory"},
                "figure_name": {"type": "string", "description": "Target figure name, e.g. 'fig_arch_overview'"},
                "ref_id": {"type": "string", "description": "Selected reference ID from pick_reference_figures"},
                "license_policy": {"type": "string", "default": "cc-by", "enum": ["cc-by", "preview-only", "all"]},
            },
            "required": ["workspace", "figure_name", "ref_id"],
        },
    },
    {
        "name": "search_cns_references",
        "description": "Offline search across 13,048 Cell/Nature/Science Hero & Result figures for multi-panel GridSpec / HTML layout playbooks, parsed panel captions, aspect ratios, and WCAG-audited role palettes.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "default": "", "description": "Chinese or English keywords, e.g. '能源 空间演化 多面板', 'quantitative benchmark', 'climate'"},
                "section": {"type": "string", "default": "all", "enum": ["all", "hero", "results"]},
                "discipline": {"type": "string", "default": "", "description": "Optional: bio-med | phys-eng | energy-env | mat-chem | ai-comp | inter-soc"},
                "pattern": {"type": "string", "default": "", "description": "Optional: multipanel | pipeline | mechanism | characterization | quantitative-benchmark | spatial-system | mechanism-validation | omics-matrix"},
                "panels": {"type": "integer", "default": 0, "description": "Minimum number of parsed subpanels (e.g. 3 for a/b/c plates)"},
                "curated_only": {"type": "boolean", "default": False},
                "cc_by_only": {"type": "boolean", "default": False},
                "include_contact_sheet": {"type": "boolean", "default": False, "description": "When true, fetches up to 6 CNS thumbnails online and returns a 3x2 visual contact sheet PNG (graceful offline fallback)"},
                "workspace": {"type": "string", "default": "", "description": "Optional workspace path to store cached preview sheet under _tmp/cns_preview/"},
                "limit": {"type": "integer", "default": 6, "minimum": 1, "maximum": 30},
            },
        },
    },
    {
        "name": "plan_figure_pack",
        "description": "One-stop figure planning router: given a subproblem modeling goal/keywords, returns an evidence-chain triplet blueprint ([RESULT]+[COMPARE]+[VALIDATE]), matched full-code matplotlib recipes, CNS multi-panel layout playbooks (with optional 3x2 visual contact sheet), diagram templates, and an offline WCAG-audited CNS palette.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Chinese or English description of the subproblem/modeling goal, e.g. '多目标路径优化 碳排放 灵敏度'"},
                "figure_name": {"type":"string", "description":"Confirmed figure stem from figures."},
                "task_type": {"type": "string", "enum": ["forecast", "optimize", "evaluate", "mechanism", "empirical"]},
                "discipline": {"type": "string", "default": "", "description": "Optional: bio-med | phys-eng | energy-env | mat-chem | ai-comp | inter-soc"},
                "scene": {"type": "string", "default": "", "description": "Optional contest scene: 国赛 | 美赛 | 华为杯 | 统计建模 | MathorCup"},
                "include_contact_sheet": {"type": "boolean", "default": False},
                "workspace": {"type": "string", "default": ""},
            },
            "required": ["query"],
        },
    },
    {
        "name": "get_cns_palette",
        "description": "List or fetch offline WCAG/grayscale-audited Cell/Nature/Science role palettes for Matplotlib (plot_utils.py) and HTML architecture diagrams.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "palette_id": {"type": "string", "default": "", "description": "Optional exact palette ID or shorthand like 'cns:energy-env', 'cns:phys-eng', 'cns:nature'. Omit to list all."},
                "discipline": {"type": "string", "default": ""},
                "tier": {"type": "string", "enum": ["curated", "synthesized"]},
                "colorblind_only": {"type": "boolean", "default": False},
            },
        },
    },
    {
        "name": "search_literature",
        "description": "Search real academic papers or fetch authentic BibTeX via AMiner / OpenAlex / CrossRef / DBLP / Semantic Scholar / arXiv.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "workspace": {"type": "string", "description": "Pass the project path to apply its literature permissions."},
                "query": {"type": "string", "description": "Search query, paper title, or DOI"},
                "mode": {"type": "string", "default": "bibtex", "enum": ["search", "bibtex", "bibtex-doi", "arxiv", "scout"]},
                "domain_query":{"type":"string","description":"For scout, use query for mathematical structure and domain_query for domain mechanism. Only public terms."},
                "question":{"type":"string","pattern":"^q[1-9][0-9]*$"},
                "providers":{"type":"array","uniqueItems":True,"items":{"enum":["openalex","crossref","semantic_scholar","arxiv","dblp","aminer"]}},
                "refresh":{"type":"boolean"},
                "max_results": {"type": "integer", "default": 5, "minimum": 1, "maximum": 20},
            },
            "required": ["query"],
        },
    },
    {
        "name": "get_contest_spec",
        "description": "Return all 23 competition presets (CUMCM, MCM/ICM, Huawei Cup, MathorCup, Stats Modeling, Huazhong, Huashubei, Dongsansheng, etc.), LaTeX/DOCX modes, and style profiles.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "preset": {"type": "string", "description": "Optional specific preset id, e.g. 'cumcm', 'mcm', 'huawei', 'cumcm-docx'. Omit to list all."},
            },
        },
    },
    {
        "name": "run_python_script",
        "description": "Run a Python modeling or plotting script strictly inside the workspace using the bundled 254+ package scientific Python runtime with timeout enforcement.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "workspace": {"type": "string", "description": "Absolute path to competition workspace directory"},
                "script": {"type": "string", "description": "Relative path to .py file inside workspace, e.g. 'code/problem1.py'"},
                "args": {"type": "array", "items": {"type": "string"}, "default": []},
                "timeout_seconds": {"type": "integer", "default": 120, "minimum": 5, "maximum": 300},
            },
            "required": ["workspace", "script"],
        },
    },
    {
        "name": "compile_paper",
        "description": "Compile the workspace LaTeX competition paper (paper/main.tex -> paper/main.pdf) with BibTeX/Biber. Pass async_mode=true then poll manage_execution build_status using job_id.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "workspace": {"type": "string", "description": "Absolute path to competition workspace directory"},
                "main": {"type": "string", "default": "paper/main.tex"},
                "engine": {"type": "string", "enum": ["xelatex", "pdflatex", "lualatex"]},
                "async_mode": {"type": "boolean", "default": False},
                "timeout_seconds": {"type": "integer", "minimum": 1, "maximum": 7200},
            },
            "required": ["workspace"],
        },
    },
    {
        "name": "export_docx",
        "description": "Precheck and export a Markdown competition paper (paper/main.md) to formatted Word (.docx) with native editable OMML formulas via docx-cn-engine.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "workspace": {"type": "string", "description": "Absolute path to competition workspace directory"},
                "source": {"type": "string", "default": "paper/main.md"},
                "output": {"type": "string", "default": "paper/main.docx"},
                "profile": {"type": "string", "default": "", "description": "Optional profile filename, e.g. 'competition_zh.json'"},
                "run_precheck": {"type": "boolean", "default": True},
            },
            "required": ["workspace"],
        },
    },
    {
        "name": "run_quality_gate",
        "description": "Run deterministic competition quality gate checks (analysis, modeling, code, figures, writing, compile, or all) on a workspace and return pass/warn/fail diagnostics.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "workspace": {"type": "string", "description": "Absolute path to competition workspace directory"},
                "stage": {"type": "string", "enum": ["analysis", "modeling", "code", "figures", "writing", "compile", "all"]},
                "sync_utils": {"type": "boolean", "default": False},
            },
            "required": ["workspace", "stage"],
        },
    },
    {
        "name": "vision_check_figure",
        "description": "Check rendered figure quality using the vision QC ledger (supports data plots, DrawIO, TikZ, or inspecting ledger status). `files` is optional when mode='status'.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "workspace": {"type": "string", "description": "Absolute path to workspace directory"},
                "mode": {"type": "string", "default": "status", "enum": ["status", "data", "drawio", "tikz"]},
                "kind": {"type": "string", "default": "data", "enum": ["data", "drawio", "tikz"]},
                "files": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Figure file paths (relative to workspace or absolute). Auto-discovered from figures/ if omitted in status mode.",
                },
            },
            "required": ["workspace"],
        },
    },
    {
        "name": "review_start",
        "description": "Start a review. For an approved anonymous packet pass blind only, poll review_status, then collect via blind_review.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "workspace": {"type": "string", "description": "Pass the project path to apply its reviewer permissions."},
                "blind": {"type":"object","properties":{"id":{"type":"string"},"reviewer":{"type":"string"},
                    "digest":{"type":"string"},"consent":{"type":"boolean"}},
                    "required":["id","reviewer","digest","consent"],"additionalProperties":False},
                "prompt": {"type": "string", "description": "Review prompt for ordinary text review"},
                "system": {"type": "string", "default": "", "description": "Optional reviewer system role"},
                "thread_file": {"type": "string", "default": "", "description": "Optional multi-round conversation JSON path"},
                "review_doc": {"type": "string", "default": "", "description": "Optional AUTO_REVIEW.md path to annotate reviewer provenance"},
                "timeout": {"type": "integer", "description": "Optional timeout seconds (defaults to config.toml [reviewer].timeout_seconds)"},
            },
            "required": ["workspace"],
        },
    },
    {
        "name": "review_status",
        "description": "Check the status and result of an asynchronous review job started with review_start.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "job_id": {"type": "string", "description": "Job ID returned by review_start"},
            },
            "required": ["job_id"],
        },
    },
    {
        "name": "export_figure_pptx",
        "description": "Export an HTML architecture/flowchart/3D-overlay figure (figures/fig_*.html) to a native editable PowerPoint (.pptx) via Playwright DOM extraction + python-pptx. Supports bottom <img> layers, HTML <sub>/<sup> chemical runs, editable inline formulas, and 3x DPR transparent PNG insets for complex stacked equations.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "workspace": {"type": "string", "description": "Absolute path to competition workspace directory"},
                "html_file": {"type": "string", "description": "Path to source .html file (relative to workspace or absolute), e.g. 'figures/fig_roadmap.html'"},
                "output": {"type": "string", "default": "", "description": "Optional output .pptx path (defaults to same stem as html_file)"},
                "render_math": {"type": "boolean", "default": True},
                "math_fallback": {"type": "string", "default": "png", "enum": ["png", "text"], "description": "Default 'png' embeds complex fraction/matrix formulas as 3x DPR transparent PNG insets; 'text' keeps plain editable text"},
                "width_in": {"type": "number", "default": 10.0, "minimum": 4.0, "maximum": 20.0},
            },
            "required": ["workspace", "html_file"],
        },
    },
    {
        "name": "prepare_3d_grid_overlay",
        "description": "Overlay a temporary 0-100% coordinate ruler grid on a clean zero-text 3D scientific cutaway base image and return the gridded preview image so multimodal agents can pick exact [x%, y%] anchors for vector arrows and labels.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "workspace": {"type": "string", "description": "Absolute path to competition workspace directory"},
                "image_path": {"type": "string", "description": "Path to clean 3D base PNG/JPG (relative to workspace or absolute)"},
                "output_path": {"type": "string", "default": "", "description": "Optional preview grid PNG path (defaults to workspace/_tmp/<stem>_grid.png)"},
                "step": {"type": "integer", "default": 10, "minimum": 5, "maximum": 25},
            },
            "required": ["workspace", "image_path"],
        },
    },
    {
        "name": "build_3d_mechanism_overlay",
        "description": "Compile a layered editable 3D scientific mechanism diagram from a clean 3D base image + declarative vector overlay spec (solid/double/dashed/curved arrows, chemical <sub>/<sup> labels, boxes/halos, legend) into HTML, optional vector-annotated PDF, and optional native editable .pptx.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "workspace": {"type": "string", "description": "Absolute path to competition workspace directory"},
                "output_html": {"type": "string", "description": "Output HTML path (relative to workspace or absolute), e.g. 'figures/fig_mech_ghg.html'"},
                "spec": mechanism_overlay.OVERLAY_SCHEMA,
                "spec_file": {"type": "string", "default": "", "description": "Optional path to a JSON spec file instead of inline spec object"},
                "export_pdf": {"type": "boolean", "default": True},
                "export_pptx": {"type": "boolean", "default": True},
                "math_fallback": {"type": "string", "default": "png", "enum": ["png", "text"]},
            },
            "required": ["workspace", "output_html"],
        },
    },
    {
        "name": "select_figure_variant",
        "description": "List deliberately requested multi-type figure variants under figures/_variants/<figure_name>/ (when figure_name is omitted), or promote one chosen 1-based variant index atomically into figures/<figure_name>.*.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "workspace": {"type": "string", "description": "Absolute path to competition workspace directory"},
                "figure_name": {
                    "type": "string",
                    "default": "",
                    "description": "Target suffix-free figure stem (e.g. 'fig_q1_result'). Omit to list all variant groups under figures/_variants/.",
                },
                "choice": {
                    "type": "string",
                    "default": "",
                    "description": "Chosen 1-based variant index to promote (e.g. '1', '2', '3'). Required when figure_name is provided.",
                },
            },
            "required": ["workspace"],
        },
    },
    {
        "name": "report_progress",
        "description": "Report live progress (or custom timeline events) for any of the 6 competition stages (analysis/modeling/code/figures/writing/compile). Automatically updates PROGRESS.md and .mh/progress.json.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "workspace": {"type": "string", "description": "Absolute path to competition workspace directory"},
                "stage": {"type": "string", "enum": ["analysis", "modeling", "code", "figures", "writing", "compile"]},
                "status": {"type": "string", "enum": ["pending", "running", "passed", "failed", "skipped"]},
                "note": {"type": "string", "default": "", "description": "Concise human-readable description of current milestone or findings"},
                "percent": {"type": "integer", "minimum": 0, "maximum": 100, "description": "Optional stage percentage (0-100)"},
                "event_type": {"type": "string", "default": "", "description": "Optional extra timeline event category (e.g. 'milestone', 'subagent')"},
            },
            "required": ["workspace", "stage", "status"],
        },
    },
    {
        "name": "get_credential_guide",
        "description": "Return the optional API credential book (~/.mathagent/config.toml) listing all 4 optional tools ([image], [vision], [reviewer], [scholar]), their current configured/skipped status, and zero-block offline fallbacks.",
        "inputSchema": {
            "type": "object",
            "properties": {},
        },
    },
    {
        "name": "check_change_impact",
        "description": "Run full-chain change-impact ripple analysis ('impact'), record artifact fingerprints ('snapshot'), or run hard cross-artifact consistency checks ('consistency': broken figure refs, orphan core figures, Abstract-vs-Body numeric sync). Call after modifying any formula, code, figure, or paper section.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "workspace": {"type": "string", "description": "Absolute path to competition workspace directory"},
                "mode": {"type": "string", "default": "impact", "enum": ["impact", "snapshot", "consistency"]},
                "changed": {"type": "array", "items": {"type": "string"}, "default": [], "description": "Optional relative path(s) that were just modified"},
            },
            "required": ["workspace"],
        },
    },
    {
        "name": "recommend_modeling_methods",
        "description": "Offline mathematical routing (96 methods). Use recommend/search for structure, conditions, counterexamples and T1 bounded solver, T2 calibrated template or T3 diagnostics only. Use get for a full card, catalog to browse, laboratory for replay operators and algorithm_spec for a qualified callable.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "mode": {"type": "string", "default": "recommend", "enum": ["recommend", "search", "get", "catalog", "algorithms", "algorithm_spec", "topic_triage", "laboratory"]},
                "topics":{"type":"array","items":{"type":"object"},"description":"List id, description, data, platform, 0–4 cleanup_risk, barrier, explanation, visual and testability. See topic_triage catalogue."},
                "goal":{"type":"string","description":"completion, depth, communication, 保奖, 国一 or O奖"},
                "team":{"type":"object","description":"0–4 strengths: mechanism, optimization, statistics, writing"},
                "hours":{"type":"number"},
                "query": {"type": "string", "default": "", "description": "Chinese or English modeling goal/problem description"},
                "domain": {"type": "string", "default": "", "description": "Optional domain filter: optimization | forecasting | evaluation | mechanism | causal_stats | ml_explainable | graph_spatial | game_uncertainty"},
                "task_family": {"type": "string", "default": "", "description": "Structured facet 1: optimization | forecasting | evaluation | mechanism | causal_stats | ml_explainable | graph_spatial | game_uncertainty"},
                "decision_type": {"type": "string", "enum": ["continuous", "discrete_integer", "routing_sequence", "allocation", "none_estimation"], "description": "Structured facet 2: decision variable type"},
                "objective_count": {"type": "string", "enum": ["single", "multi"], "description": "Structured facet 3: single vs multi-objective/criteria"},
                "uncertainty_mode": {"type": "string", "enum": ["deterministic", "stochastic", "robust_interval", "game_strategic"], "description": "Structured facet 4: uncertainty/game nature"},
                "data_structure": {"type": "string", "enum": ["tabular", "time_series", "panel", "spatial", "graph", "no_data_mechanistic", "pairwise_matrix"], "description": "Structured facet 5: input data topology"},
                "sample_size": {"type": "integer", "description": "Structured facet 6: observation count n (auto-prunes data-hungry models on small samples)"},
                "method_id": {"type": "string", "default": "", "description": "Exact method_id when mode='get'"},
                "algo_ref": {"type": "string", "default": "", "description": "Algorithm name or module.fn when mode='algorithm_spec', e.g. 'dea_ccr_efficiency'"},
                "role_tier": {"type": "string", "enum": ["baseline", "primary", "advanced"]},
                "workspace": {"type": "string", "default": "", "description": "Optional workspace path to read DATA_PROFILE.json for small-sample/missingness pre-risk flags"},
                "data_profile": {"type": "object", "description": "get: local_pages + workspace, optional excluded_families. n_rows, files, boolean conditions: regular_time, common_treatment_date, independent_inputs, positive_series, observed_labels, panel_ids, exchangeable_scores, single_depot"},
                "limit": {"type": "integer", "default": 3, "minimum": 1, "maximum": 40},
            },
        },
    },
    {
        "name": "probe_modeling_risks",
        "description": "Run the 6-dimension deterministic modeling risk probe (`model_risk_probe.py` -> MODEL_RISK_PROBE.json) and/or SymPy dimensional homogeneity & algebraic conservation invariant check (`math_sanity_check.py`).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "workspace": {"type": "string", "description": "Absolute path to competition workspace directory"},
                "mode": {"type": "string", "default": "both", "enum": ["both", "risk_probe", "math_sanity"]},
                "write_report": {"type": "boolean", "default": True, "description": "Persist MODEL_RISK_PROBE.json in workspace root"},
            },
            "required": ["workspace"],
        },
    },
    {
        "name": "record_modeling_decision",
        "description": "Manage Human Gate modeling decisions (`DECISION_LOG.md` + `.mh/decisions.json`): list decisions, propose candidate options, or finalize a chosen option with rationale.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "workspace": {"type": "string", "description": "Absolute path to competition workspace directory"},
                "action": {"type": "string", "default": "list", "enum": ["list", "propose", "choose", "decide"]},
                "decision_id": {"type": "string", "default": "", "description": "Unique decision ID, e.g. 'q1_model_choice'"},
                "stage": {"type": "string", "default": "modeling"},
                "title": {"type": "string", "default": ""},
                "question": {"type": "string", "default": ""},
                "options": {"type": "array", "items": {"type": "object"}, "description": "Candidate options [{id, label, pros, cons, risk_level}]"},
                "recommended": {"type": "string", "default": ""},
                "context": {"type": "string", "default": ""},
                "chosen": {"type":"string", "description":"Alias for chosen_option."},
                "chosen_option": {"type": "string", "default": "", "description": "Selected option ID when action='choose'"},
                "rationale": {"type": "string", "default": ""},
                "actor": {"type": "string", "default": "user"},
                "rejected_reasons": {"type": "object", "description": "Optional map of rejected option_id -> reason"},
            },
            "required": ["workspace"],
        },
    },
    {
        "name": "manage_experiments",
        "description": "Manage the versioned per-subproblem experiment ledger (`EXPERIMENT_LEDGER.jsonl`) and Baseline-vs-Improved Arena: log runs, list runs, compare against Baseline (writes `figures/problem_N_arena.json`), promote a feasible run to `final`, or check Baseline Arena compliance.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "workspace": {"type": "string", "description": "Absolute path to competition workspace directory"},
                "action": {"type": "string", "default": "list", "enum": ["list", "log", "compare", "promote", "check_arena"]},
                "subproblem": {"type": "string", "default": "", "description": "Subproblem ID, e.g. 'q1', 'q2'"},
                "model_role": {"type": "string", "default": "candidate", "enum": list(experiments._VALID_ROLES)},
                "method_id": {"type": "string", "default": ""},
                "metrics": {"type": "object", "description": "Quantitative metrics dict (required when action='log')"},
                "code_file": {"type": "string", "default": ""},
                "data_file": {"type": "string", "default": ""},
                "seed": {"type": "integer", "default": 42},
                "constraints_ok": {"type": "boolean", "default": True},
                "max_violation": {"type": "number", "default": 0.0},
                "runtime_sec": {"type": "number"},
                "notes": {"type": "string", "default": ""},
                "artifacts": {"type": "array", "items": {"type": "string"}, "default": []},
                "run_id": {"type": "string", "default": ""},
                "primary_metric": {"type": "string", "default": ""},
                "diagnostic_baseline": {"type":"string","description":"Explain why the infeasible baseline is used solely to expose a constraint violation. No gain or innovation claims."},
                "lower_is_better": {"type": "boolean", "default": True},
            },
            "required": ["workspace"],
        },
    },
    {
        "name": "verify_claim_trace",
        "description": "Verify `CLAIM_TRACE.md` and `PARAMETER_SOURCES.json` (L1-L4) against `EXPERIMENT_LEDGER.jsonl` and the paper manuscript ('claims'), report engineering evidence coverage and separate blocking findings, never award readiness ('eval_judge'), list ModelingBench-Mini cases ('benchmarks'), or run the quantitative Recall@3/MRR modeling retrieval benchmark ('retrieval_eval').",
        "inputSchema": {
            "type": "object",
            "properties": {
                "workspace": {"type": "string", "default": "", "description": "Absolute path to competition workspace directory (required for mode='claims' or 'eval_judge')"},
                "mode": {"type": "string", "default": "claims", "enum": ["claims", "eval_judge", "benchmarks", "retrieval_eval"]},
            },
        },
    },
]


def _text_block(obj: Any) -> dict[str, Any]:
    txt = obj if isinstance(obj, str) else json.dumps(obj, ensure_ascii=False, indent=2)
    return {"type": "text", "text": txt}


def _compact_text_block(obj: Any) -> dict[str, Any]:
    txt = obj if isinstance(obj, str) else json.dumps(obj, ensure_ascii=False, separators=(",", ":"))
    return {"type": "text", "text": txt}


def _page_studies(result, page=1):
    """Bound long evidence lists in chat. The plan binds every original row."""
    if type(page) is not int or page < 1:
        return {"ok":False,"error":"evidence_page 从 1 开始。"}
    pages = {}
    for idea in result.get("inventions", ()):
        data = idea["evidence"]
        for field, rows in list(data.items()):
            if not isinstance(rows, list) or not rows:
                continue
            page_bytes = 12000
            sizes = [len(json.dumps(r, ensure_ascii=False).encode("utf-8"))+1 for r in rows]
            if sum(sizes) <= page_bytes:
                continue
            bounds, used = [0], 0
            for i, size in enumerate(sizes):
                if used and used + size > page_bytes:
                    bounds.append(i)
                    used = 0
                used += size
            bounds.append(len(rows))
            a, z = (bounds[page-1:page+1] if page < len(bounds) else (len(rows), len(rows)))
            data[field] = rows[a:z]
            pages[idea["id"]+"."+field] = dict(total=len(rows),pages=len(bounds)-1,start=a,stop=z)
    if pages:
        result["evidence_pages"] = dict(page=page,fields=pages,
            next="长列表已分页，start 从零起、stop 不含。保持咨询输入不变，递增 payload.evidence_page。"
                 "本地 CLI 和 author.draw 的 sheet.studies 保留全部明细，不可用单页重算总体。")
    if page > max((v["pages"] for v in pages.values()), default=1):
        return {"ok":False,"error":"evidence_page 超出当前明细页数。"}
    return result


def _compact_intake_response(doc: dict[str, Any], *, full: bool = False) -> dict[str, Any]:
    """Return either the full Python intake payload (full=True) or a compact MCP checklist."""
    if full:
        return doc

    compact_groups: list[dict[str, Any]] = []
    for grp in doc.get("groups") or []:
        if not isinstance(grp, dict):
            continue
        compact_groups.append({
            "id": grp.get("id"),
            "title": grp.get("title"),
            "question_keys": list(grp.get("question_keys") or []),
        })

    compact_questions: list[dict[str, Any]] = []
    for q in doc.get("questions") or []:
        if not isinstance(q, dict):
            continue
        raw_choices = q.get("choices")
        item: dict[str, Any] = {
            "key": q.get("key"),
            "group": q.get("group"),
            "label": q.get("label"),
            "prompt": q.get("prompt"),
            "type": q.get("type"),
            "required": bool(q.get("required")),
            "status": q.get("status"),
            "choices": list(raw_choices) if raw_choices is not None else None,
            "default": q.get("default"),
            "value": q.get("value"),
        }
        if q.get("required_when"):
            item["required_when"] = q["required_when"]
        item["applicable"] = q.get("applicable", True)
        for extra in ("gallery", "dimensions", "catalog", "example", "origin", "parameters", "compatibility_only"):
            if q.get(extra):
                item[extra] = q[extra]
        compact_questions.append(item)

    return {
        "ok": bool(doc.get("ok", True)),
        "ready": bool(doc.get("ready", False)),
        "confirmed": bool(doc.get("confirmed", False)),
        "use_defaults": bool(doc.get("use_defaults", False)),
        "allow_reinit": bool(doc.get("allow_reinit", False)),
        "core_required_fields": list(doc.get("core_required_fields") or intake.CORE_REQUIRED_FIELDS),
        "missing": list(doc.get("missing") or []),
        "supplied": list(doc.get("supplied") or []),
        "defaulted": list(doc.get("defaulted") or []),
        "groups": compact_groups,
        "confirmation": doc.get("confirmation", {}),
        "questions": compact_questions,
        "answers": dict(doc.get("answers") or {}),
        "errors": list(doc.get("errors") or []),
        "preflight": doc.get("preflight") or doc.get("confirmation", {}).get("preflight", {}),
        "history_reuse": doc.get("history_reuse") or doc.get("confirmation", {}).get("history_reuse", {}),
        "preset_info": doc.get("preset_info"),
        "official_rules": doc.get("official_rules"),
        "summary": doc.get("summary") or "",
        "next_action": doc.get("next_action") or "",
        "schema_version": doc.get("schema_version", intake.SCHEMA_VERSION),
    }


def _image_block(img_path: Path) -> dict[str, Any] | None:
    if not img_path.is_file():
        return None
    raw = img_path.read_bytes()
    if len(raw) > 4 * 1024 * 1024:
        return None
    ext = img_path.suffix.lower()
    mime = {".png": "image/png", ".webp": "image/webp", ".jpg": "image/jpeg", ".jpeg": "image/jpeg"}.get(ext, "image/png")
    return {"type": "image", "data": base64.b64encode(raw).decode("ascii"), "mimeType": mime}


def _call_tool(name: str, args: dict[str, Any]) -> tuple[list[dict[str, Any]], bool]:
    result,error=_invoke_tool(name,args)
    if not error and args.get("workspace"):
        from . import ai_usage
        try:
            ai_usage.observe(args["workspace"],"mcp",name,args.get("action",""))
        except (ValueError,OSError,TypeError,AttributeError,KeyError):
            result.append(_text_block({"warning":"本次工具已执行，AI 使用记录未能保存。请手工补记并检查原文件，不要重复运行。"}))
    return result,error


def _invoke_tool(name, args):
    if name in ("manage_execution","manage_evidence"):
        if not isinstance(args.get("workspace"), str) or not args["workspace"].strip():
            return [_compact_text_block({"ok":False,"error":"workspace required"})], True
        command = "workflow" if name=="manage_execution" else "evidence"
        data = args.get("payload", {})
        if not isinstance(data, dict):
            return [_compact_text_block({"ok":False,"error":"payload must be an object"})], True
        payload = {}
        for key, val in [*data.items(), *((k,v) for k,v in args.items() if k not in ("workspace","action","payload"))]:
            key = "task" if command == "workflow" and key == "task_id" else key
            if key in payload and payload[key] != val:
                return [_compact_text_block({"ok":False,"error":f"Conflicting {key} fields"})], True
            payload[key] = val
        res = interfaces.project_action(command,args["workspace"],args.get("action"),payload)
        return [_compact_text_block(res)], not res.get("ok")
    if name == "browse_capabilities":
        res = interfaces.check() if args.get("check") is True else registry.browse(**{k:v for k,v in args.items() if k!="check"})
        return [_compact_text_block(res)], not res["ok"]
    if name == "figure_studio":
        from . import studio
        action=args.get("action")
        res=studio.run(action,args.get("workspace","."),args.get("payload"))
        if action == "consult" and res.get("ok"):
            res = _page_studies(res, (args.get("payload") or {}).get("evidence_page",1))
        images=[]
        if args.get("include_images",True):
            if action=="menu" and res.get("ok"):
                images=[res["styles"],res["palettes"]]
            if action=="sample" and res.get("thumb_path"):
                images=[res["thumb_path"]]
            if action=="consult":
                # Surface the reasoning example before visually anchoring the author
                # on generic thumbnails. Do not mix demonstrations into result proofs.
                examples = {v["id"]: v["thumb_path"] for v in studio.menu()["original_examples"]}
                relevant = {"response_boundary":"boundary", "switch_cost":"boundary", "ratio_geometry":"identity"}
                images = list(dict.fromkeys(examples[relevant[v["id"]]] for v in res.get("inventions", [])
                                            if v["id"] in relevant))
                if res.get("discovery", {}).get("status") != "confirm_roles":
                    images.extend(r["thumb_path"] for r in res.get("candidates",[]) if r.get("eligible"))
                images = images[:3]
            if action=="page" and res.get("files"):
                images=[res["files"][k] for k in ("png","gray")]
            for row in res.get("reviews",[])[:2]:
                images.extend(row["files"][k] for k in ("png","gray"))
        return [_compact_text_block(res),*[img for f in images if (img:=_image_block(Path(f)))]],not res["ok"]
    if name == "inspect_visual":
        res = visual.inspect_visual(**args)
        return [_compact_text_block(res)], not res["ok"]
    if name == "browse_figure_gallery":
        params = {k: v for k, v in args.items() if k != "include_images"}
        show = args.get("include_images") is True
        if show and params.get("section") in ("designs", "recipes", "templates", "ai", "diagram_palettes"):
            if type(params.get("limit", 4)) is int and 1 <= params.get("limit", 4) <= 100:
                params["limit"] = min(4, params.get("limit", 4))
        if params.get("section") == "palettes":
            params.setdefault("limit", 100)
        res = gallery.browse(**params)
        blocks = []
        if show and res["ok"]:
            if res.get("guide_path"):
                if img := _image_block(Path(res["guide_path"])):
                    blocks.append(img)
            else:
                attached = []
                for row in res["items"][:4]:
                    if row.get("thumb_path") and (img := _image_block(Path(row["thumb_path"]))):
                        blocks.append(img)
                        attached.append(row["id"])
                res["image_ids"] = attached
        return [_compact_text_block(res), *blocks], not res["ok"]

    if name == "get_startup_checklist":
        raw_answers = args.get("answers")
        extra = {k:v for k,v in args.items() if k not in ("summary","full","answers")}
        if extra and (raw_answers is None or isinstance(raw_answers, dict)):
            for key, value in extra.items():
                if key in (raw_answers or {}) and raw_answers[key] != value:
                    return [_compact_text_block({"ok":False,"error":f"Conflicting {key} fields"})], True
            raw_answers = {**(raw_answers or {}), **extra}
        full = args.get("full") is True
        block_fn = _text_block if full else _compact_text_block
        if raw_answers is not None and not isinstance(raw_answers, dict):
            res = {
                "ok": False,
                "ready": False,
                "error": f"`answers` must be a JSON object (dict), got {type(raw_answers).__name__}.",
                "intake": _compact_intake_response(intake.describe_intake(None), full=full),
            }
            return [block_fn(res)], True
        doc = intake.describe_intake(raw_answers)
        if args.get("summary") is True and not full:
            from .startup import conversation
            res = conversation(doc)
        else:
            res = _compact_intake_response(doc, full=full)
        # Invalid answers are a normal conversation state, not a failed MCP transport.
        return [block_fn(res)], False

    if name == "init_workspace":
        ws_raw = str(args.get("workspace") or "").strip()
        raw_intake = args.get("intake")
        if isinstance(raw_intake, dict):
            for key in ("allow_reinit","use_defaults","confirmed"):
                if key in args:
                    if key in raw_intake and args[key] != raw_intake[key]:
                        return [_compact_text_block({"ok":False,"error":f"Conflicting {key} fields"})], True
                    raw_intake = {**raw_intake, key:args[key]}
        if not ws_raw:
            res = {
                "ok": False,
                "error": "`workspace` is required.",
                "intake": _compact_intake_response(
                    intake.describe_intake(raw_intake if isinstance(raw_intake, dict) else None),
                    full=False,
                ),
            }
            return [_compact_text_block(res)], True
        if raw_intake is not None and not isinstance(raw_intake, dict):
            res = {
                "ok": False,
                "error": f"`intake` must be a JSON object (dict), got {type(raw_intake).__name__}.",
                "intake": _compact_intake_response(intake.describe_intake(None), full=False),
            }
            return [_compact_text_block(res)], True
        res = workspace.init_workspace(
            Path(ws_raw),
            intake=raw_intake,
            copy_utils=bool(args.get("copy_utils", True)),
        )
        if not res.get("ok") and isinstance(res.get("intake"), dict):
            res = {**res, "intake": _compact_intake_response(res["intake"], full=False)}
            return [_compact_text_block(res)], True
        return [_text_block(res)], not bool(res.get("ok"))

    if name == "search_figure_recipes":
        res = assets.search_recipes(
            args.get("query", ""),
            category=args.get("category", ""),
            fit=args.get("fit", ""),
            group=args.get("group", ""),
            workspace=Path(args.get("workspace") or "."),
            limit=int(args.get("limit", 10)),
            code_only=bool(args.get("code_only", False)),
        )
        return [_text_block(res)], not res.get("ok", True)

    if name == "get_figure_recipe":
        res = assets.get_recipe_code(args["category"], args["number"])
        blocks = [_text_block(res)]
        if res.get("thumb_path"):
            img = _image_block(Path(res["thumb_path"]))
            if img:
                blocks.append(img)
        return blocks, not bool(res.get("ok"))

    if name == "search_figure_templates":
        res = assets.search_figure_templates(
            args.get("query", ""),
            scene=args.get("scene", ""),
            category=args.get("category", ""),
            palette=args.get("palette", "auto"),
            workspace=Path(args.get("workspace") or "."),
            limit=int(args.get("limit", 10)),
        )
        return [_text_block(res)], not res.get("ok", True)

    if name == "get_figure_template":
        res = assets.get_figure_template(
            args["template_id"],
            palette=args.get("palette", "auto"),
            workspace=Path(args.get("workspace") or "."),
            include_source=bool(args.get("include_source", True)),
        )
        blocks = [_text_block(res)]
        if args.get("include_preview_image", True) and res.get("preview_png"):
            img = _image_block(Path(res["preview_png"]))
            if img:
                blocks.append(img)
        return blocks, not bool(res.get("ok"))

    if name == "pick_reference_figures":
        res = assets.pick_reference_candidates(
            Path(args["workspace"]),
            args["figure_name"],
            kind=args.get("kind", "architecture"),
            shape=args.get("shape", "wide"),
            round_num=int(args.get("round", 1)),
            domain=args.get("domain", "auto"),
            discipline=args.get("discipline", ""),
            license_policy=args.get("license_policy", "cc-by"),
            query=args.get("query", ""),
            layout=args.get("layout", ""),
        )
        blocks = [_text_block(res)]
        if res.get("sheet_path"):
            img = _image_block(Path(res["sheet_path"]))
            if img:
                blocks.append(img)
        return blocks, not bool(res.get("ok"))

    if name == "use_reference_figure":
        res = assets.use_reference_figure(
            Path(args["workspace"]),
            args["figure_name"],
            args["ref_id"],
            license_policy=args.get("license_policy", "cc-by"),
        )
        return [_text_block(res)], not bool(res.get("ok"))

    if name == "search_cns_references":
        ws_raw = (args.get("workspace") or "").strip()
        res = assets.search_cns_references(
            args.get("query", ""),
            section=args.get("section", "all"),
            discipline=args.get("discipline", ""),
            pattern=args.get("pattern", ""),
            panels=int(args.get("panels", 0)),
            curated_only=bool(args.get("curated_only", False)),
            cc_by_only=bool(args.get("cc_by_only", False)),
            limit=int(args.get("limit", 6)),
            include_contact_sheet=bool(args.get("include_contact_sheet", False)),
            workspace=Path(ws_raw) if ws_raw else None,
        )
        blocks = [_text_block(res)]
        if res.get("contact_sheet_path"):
            img = _image_block(Path(res["contact_sheet_path"]))
            if img:
                blocks.append(img)
        return blocks, not bool(res.get("ok"))

    if name == "plan_figure_pack":
        ws_raw = (args.get("workspace") or "").strip()
        res = assets.plan_figure_pack(
            args.get("query", ""),
            figure_name=args.get("figure_name",""),
            task_type=args.get("task_type", ""),
            discipline=args.get("discipline", ""),
            scene=args.get("scene", ""),
            include_contact_sheet=bool(args.get("include_contact_sheet", False)),
            workspace=Path(ws_raw) if ws_raw else None,
        )
        blocks = [_text_block(res)]
        if res.get("cns_contact_sheet"):
            img = _image_block(Path(res["cns_contact_sheet"]))
            if img:
                blocks.append(img)
        return blocks, not bool(res.get("ok"))

    if name == "get_cns_palette":
        pid = (args.get("palette_id") or "").strip()
        if pid:
            res = assets.get_cns_palette(pid)
        else:
            res = assets.list_cns_palettes(
                discipline=args.get("discipline", ""),
                tier=args.get("tier", ""),
                colorblind_only=bool(args.get("colorblind_only", False)),
            )
        return [_text_block(res)], not bool(res.get("ok"))

    if name == "search_literature":
        ws = Path(args.get("workspace") or ".").resolve()
        mode = args.get("mode", "bibtex")
        if mode == "scout":
            from . import precedents
            try:
                if not args.get("workspace"):
                    raise ValueError("双通道检索需要已确认的项目目录。")
                res=precedents.scout(ws,{k:v for k,v in args.items() if k not in {"workspace","mode"}})
                return [_text_block(res)],False
            except (ValueError,OSError,KeyError,TypeError,RuntimeError) as exc:
                return [_text_block({"ok":False,"error":str(exc)})],True
        query = args["query"]
        max_n = str(int(args.get("max_results", 5)))
        # Explicit catalogue searches must never fall back to a different provider.
        if mode == "search" and args.get("providers"):
            providers = args["providers"]
            allowed = {"openalex", "crossref", "semantic_scholar", "arxiv", "dblp", "aminer"}
            if not isinstance(providers, list) or not all(isinstance(p, str) and p in allowed for p in providers):
                return [_text_block({"ok": False, "error": "Invalid catalogue"})], True
            items, statuses = [], {}
            for provider in dict.fromkeys(providers):
                proc = runtime.run_python_script(
                    paths.VENDOR_TOOLS_DIR / "scholar_fetch.py",
                    ["scout-source", provider, "--term=" + query, "--max", max_n],
                    cwd=ws, capture=True, timeout=90,
                )
                if proc.returncode:
                    statuses[provider] = "unavailable"
                    continue
                result = json.loads(proc.stdout)
                statuses[provider] = result["status"]
                items.extend(result["items"])
            ok = any(status in ("ok", "empty") for status in statuses.values())
            return [_text_block({"ok": ok, "items": items[:int(max_n)], "providers": statuses})], not ok
        if mode == "arxiv":
            proc = runtime.run_python_script(
                paths.VENDOR_TOOLS_DIR / "arxiv_fetch.py",
                ["search", query, "--max", max_n],
                cwd=ws,
                capture=True,
                timeout=90,
            )
        elif mode == "bibtex-doi":
            proc = runtime.run_python_script(
                paths.VENDOR_TOOLS_DIR / "scholar_fetch.py",
                ["bibtex-doi", query],
                cwd=ws,
                capture=True,
                timeout=90,
            )
        else:
            proc = runtime.run_python_script(
                paths.VENDOR_TOOLS_DIR / "scholar_fetch.py",
                [mode, query, "--max", max_n],
                cwd=ws,
                capture=True,
                timeout=90,
            )
        res = {"ok": proc.returncode == 0, "stdout": proc.stdout.strip(), "stderr": proc.stderr.strip()}
        diagnostic = (res["stdout"]+" "+res["stderr"]).lower()
        if not res["ok"] or any(word in diagnostic for word in ("429","urlerror","timed out","timeout")):
            res.update(verification_incomplete=True,
                       recovery="保留已有记录，按 DOI 和原文核验。已获联网授权才可换来源或延后重试，离线时使用用户提供的文献。未核实不得当作已核实。")
        return [_text_block(res)], proc.returncode != 0

    if name == "get_contest_spec":
        preset = (args.get("preset") or "").strip()
        if preset:
            if preset not in workspace.PRESETS:
                return [_text_block({"ok": False, "error": f"Unknown preset '{preset}'", "available": sorted(workspace.PRESETS)})], True
            spec = dict(workspace.PRESETS[preset])
            spec["preset"] = preset
            spec["official_rules"] = workspace.get_preset_official_rules(preset)
            spec["docx_profiles"] = assets.list_docx_profiles()
            return [_text_block(spec)], False
        return [_text_block({"presets": workspace.get_all_presets_with_rules(), "docx_profiles": assets.list_docx_profiles()})], False

    if name == "run_python_script":
        res = runtime.run_workspace_python(
            Path(args["workspace"]),
            args["script"],
            args=args.get("args") or [],
            timeout_seconds=int(args.get("timeout_seconds", 120)),
        )
        return [_text_block(res)], not bool(res.get("ok"))

    if name == "compile_paper":
        res = runtime.compile_latex_paper(
            Path(args["workspace"]),
            main=args.get("main", "paper/main.tex"),
            engine=args.get("engine", ""),
            async_mode=args.get("async_mode", False), timeout_seconds=args.get("timeout_seconds", 1800),
        )
        return [_text_block(res)], not bool(res.get("ok"))

    if name == "export_docx":
        res = runtime.export_docx_paper(
            Path(args["workspace"]),
            source=args.get("source", "paper/main.md"),
            output=args.get("output", "paper/main.docx"),
            profile=args.get("profile", ""),
            run_precheck=bool(args.get("run_precheck", True)),
        )
        return [_text_block(res)], not bool(res.get("ok"))

    if name == "run_quality_gate":
        res = gates.run_gate(args["stage"], Path(args["workspace"]), sync_utils=args.get("sync_utils", False))
        return [_text_block(res)], not bool(res.get("passed"))

    if name == "vision_check_figure":
        ws = Path(args["workspace"]).resolve()
        mode = args.get("mode", "status")
        files = [str(f) for f in (args.get("files") or []) if str(f).strip()]
        if mode == "status":
            if not files:
                fig_dir = ws / "figures"
                if fig_dir.is_dir():
                    files = sorted(
                        p.relative_to(ws).as_posix()
                        for p in fig_dir.iterdir()
                        if p.is_file() and p.suffix.lower() in (".png", ".pdf")
                    )
            if not files:
                ledger_p = ws / ".mh" / "vision_ledger.json"
                ledger = json.loads(ledger_p.read_text(encoding="utf-8")) if ledger_p.is_file() else {}
                return [_text_block({"ok": True, "files": [], "ledger": ledger})], False
            proc = runtime.run_python_script(
                paths.VENDOR_TOOLS_DIR / "vision_ledger.py",
                ["status", "--kind", args.get("kind", "data"), *files],
                cwd=ws,
                capture=True,
                timeout=60,
            )
        else:
            if not files:
                return [_text_block({"ok": False, "error": f"`files` is required when mode='{mode}'"})], True
            script_name = {
                "data": "data_fig_vision_check.py",
                "drawio": "drawio_vision_check.py",
                "tikz": "tikz_vision_check.py",
            }[mode]
            proc = runtime.run_python_script(
                paths.VENDOR_TOOLS_DIR / script_name,
                files,
                cwd=ws,
                capture=True,
                timeout=180,
            )
        res = {"ok": proc.returncode == 0, "returncode": proc.returncode, "stdout": proc.stdout.strip(), "stderr": proc.stderr.strip()}
        # vision_ledger status reports missing reviews and open issues with exit 1.
        # The query succeeded even though the figures have not passed review.
        if mode == "status" and proc.returncode in (0, 1) and not res["stderr"]:
            return [_text_block({**res, "ok": True, "passed": proc.returncode == 0})], False
        return [_text_block(res)], not res["ok"]

    if name == "review_start":
        if "blind" in args:
            from . import evidence
            if (not isinstance(args["blind"],dict) or not args.get("workspace")
                    or set(args)-{"workspace","blind","timeout"}):
                return [_text_block({"ok":False,"error":"隔离盲审只接受阅读包标识、工作区和超时。"})],True
            res=evidence.run(Path(args["workspace"]),"blind_review",
                             dict(args["blind"],op="dispatch",timeout=args.get("timeout")))
            return [_text_block(res)],not res.get("ok")
        if reason := config.service_restriction("reviewer", Path(args.get("workspace") or ".").resolve()):
            return [_text_block({"ok":False,"error":reason,"external_started":False,
                "fallback":{"mode":"independent_host","output":"REVIEW.md",
                            "instructions":"用原题、原始输入和结果独立复核。记录约束、反例、适用范围、未验证主张与修订，注明未进行外部审稿。"}})], True
        res = reviewer.start_review_async(
            args.get("prompt",""),
            workspace=Path(args.get("workspace") or "."),
            system=args.get("system", ""),
            thread_file=args.get("thread_file", ""),
            review_doc=args.get("review_doc", ""),
            timeout=args.get("timeout"),
        )
        return [_text_block(res)], not res["ok"]

    if name == "review_status":
        res = reviewer.get_review_status(args["job_id"])
        return [_text_block(res)], not bool(res.get("ok"))

    if name == "export_figure_pptx":
        ws = Path(args["workspace"]).resolve()
        html_raw = Path(args["html_file"])
        html_p = html_raw if html_raw.is_absolute() else (ws / html_raw)
        out_raw = (args.get("output") or "").strip()
        out_p = (Path(out_raw) if Path(out_raw).is_absolute() else (ws / out_raw)) if out_raw else None
        res = pptx_export.export_html_to_pptx(
            html_p,
            output=out_p,
            render_math=bool(args.get("render_math", True)),
            math_fallback=args.get("math_fallback", "png"),
            width_in=float(args.get("width_in", 10.0)),
        )
        return [_text_block(res)], not bool(res.get("ok"))

    if name == "prepare_3d_grid_overlay":
        ws = Path(args["workspace"]).resolve()
        img_raw = Path(args["image_path"])
        img_p = img_raw if img_raw.is_absolute() else (ws / img_raw)
        out_raw = (args.get("output_path") or "").strip()
        if out_raw:
            out_p = Path(out_raw) if Path(out_raw).is_absolute() else (ws / out_raw)
        else:
            out_p = ws / "_tmp" / f"{img_p.stem}_grid.png"
        res = mechanism_overlay.render_coordinate_grid(img_p, out_grid_path=out_p, step=int(args.get("step", 10)))
        blocks = [_text_block(res)]
        if res.get("ok") and res.get("grid_image"):
            img = _image_block(Path(res["grid_image"]))
            if img:
                blocks.append(img)
        return blocks, not bool(res.get("ok"))

    if name == "build_3d_mechanism_overlay":
        ws = Path(args["workspace"]).resolve()
        out_raw = Path(args["output_html"])
        out_html = out_raw if out_raw.is_absolute() else (ws / out_raw)
        spec_obj = args.get("spec")
        base_dir = ws
        spec_file = (args.get("spec_file") or "").strip()
        if not spec_obj and spec_file:
            sp = Path(spec_file)
            sp = sp if sp.is_absolute() else (ws / sp)
            if not sp.is_file():
                return [_text_block({"ok": False, "error": f"spec_file not found: {sp}"})], True
            try:
                spec_obj = json.loads(sp.read_text(encoding="utf-8-sig"))
            except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
                return [_text_block({"ok": False, "error": f"Failed to parse spec_file '{sp}': {exc}"})], True
            base_dir = sp.parent
        if not isinstance(spec_obj, dict):
            return [_text_block({"ok": False, "error": "Provide `spec` object or `spec_file` path"})], True
        res = mechanism_overlay.build_3d_mechanism_html(
            spec_obj,
            out_html,
            base_dir=base_dir,
            export_pdf=bool(args.get("export_pdf", True)),
            export_pptx=bool(args.get("export_pptx", True)),
            math_fallback=args.get("math_fallback", "png"),
        )
        return [_text_block(res)], not bool(res.get("ok"))

    if name == "select_figure_variant":
        ws_raw = str(args.get("workspace") or "").strip()
        if not ws_raw:
            return [_text_block({"ok": False, "error": "`workspace` is required."})], True
        ws = Path(ws_raw)
        fig = str(args.get("figure_name") or "").strip()
        raw_choice = args.get("choice")
        if raw_choice is None and "index" in args:
            raw_choice = args.get("index")
        choice = "" if raw_choice is None else str(raw_choice).strip()
        if not fig:
            res = figure_variants.list_variants(ws)
        elif not choice:
            res = {
                "ok": False,
                "error": "`choice` (1-based variant index, e.g. '1', '2') is required when `figure_name` is provided.",
                "variants": figure_variants.list_variants(ws),
            }
        else:
            res = figure_variants.select_variant(ws, fig, choice)
        return [_text_block(res)], not bool(res.get("ok", True))

    if name == "report_progress":
        ws = Path(args["workspace"])
        ev_type = (args.get("event_type") or "").strip()
        if ev_type and args.get("note"):
            progress.append_event(ws, ev_type, str(args["note"]), stage=args["stage"])
        snap = progress.update_progress(
            ws,
            args["stage"],
            args["status"],
            note=args.get("note", ""),
            percent=args.get("percent"),
        )
        summary = {
            "ok": True,
            "overall_percent": snap["overall_percent"],
            "current_stage": snap["current_stage"],
            "metrics": snap["metrics"],
            "progress_md": str(ws.resolve() / "PROGRESS.md"),
        }
        return [_text_block(summary)], False

    if name == "get_credential_guide":
        return [_text_block(config.credential_catalog())], False

    if name == "check_change_impact":
        ws = Path(args["workspace"]).resolve()
        mode = args.get("mode", "impact")
        cli_args = [mode, "--root", str(ws), "--json"]
        for ch in args.get("changed") or []:
            if str(ch).strip():
                cli_args += ["--changed", str(ch).strip()]
        proc = runtime.run_python_script(
            paths.VENDOR_SCRIPTS_DIR / "change_impact_audit.py",
            cli_args,
            cwd=ws,
            capture=True,
            timeout=60,
        )
        try:
            payload = json.loads(proc.stdout)
        except Exception:
            payload = {"ok": proc.returncode in (0, 2), "returncode": proc.returncode, "stdout": proc.stdout.strip(), "stderr": proc.stderr.strip()}
        is_err = proc.returncode not in (0, 2)
        return [_text_block(payload)], is_err

    if name == "recommend_modeling_methods":
        mode = (args.get("mode") or "recommend").strip()
        if mode == "laboratory":
            from . import laboratory
            res=laboratory.catalog(args.get("algo_ref"))
        elif mode == "topic_triage":
            from . import triage
            res=triage.compare(args)
        elif mode == "catalog":
            res = modeling_kb.get_modeling_catalog(domain=args.get("task_family") or args.get("domain", ""))
        elif mode == "search":
            res = modeling_kb.search_modeling_methods(
                args.get("query", ""),
                domain=args.get("domain", ""),
                task_family=args.get("task_family", ""),
                decision_type=args.get("decision_type", ""),
                objective_count=args.get("objective_count", ""),
                uncertainty_mode=args.get("uncertainty_mode", ""),
                data_structure=args.get("data_structure", ""),
                sample_size=args.get("sample_size"),
                role_tier=args.get("role_tier", ""),conditions=(args.get("data_profile") or {}).get("conditions"),
                limit=int(args.get("limit", 8)),
            )
        elif mode == "get":
            profile = args.get("data_profile") or {}
            ws = (args.get("workspace") or "").strip() if profile.get("local_pages") is True else None
            if ws == "":
                res={"ok":False,"error":"查看本地校验位置须明确提供 workspace。"}
            else:
                res = modeling_kb.get_modeling_method(args.get("method_id", ""),
                    workspace=ws, excluded_families=profile.get("excluded_families",()))
        elif mode == "algorithms":
            res = modeling_kb.list_reusable_algorithms(args.get("task_family") or args.get("domain", ""))
        elif mode == "algorithm_spec":
            res = modeling_kb.get_algorithm_spec(args.get("algo_ref") or args.get("method_id", ""))
        else:
            ws_raw = (args.get("workspace") or "").strip()
            res = modeling_kb.recommend_modeling_methods(
                args.get("query", ""),
                domain=args.get("domain", ""),
                task_family=args.get("task_family", ""),
                decision_type=args.get("decision_type", ""),
                objective_count=args.get("objective_count", ""),
                uncertainty_mode=args.get("uncertainty_mode", ""),
                data_structure=args.get("data_structure", ""),
                sample_size=args.get("sample_size"),
                data_profile=args.get("data_profile"),
                workspace=Path(ws_raw) if ws_raw else None,
                limit=int(args.get("limit", 3)),
            )
        return [_text_block(res)], not bool(res.get("ok"))

    if name == "probe_modeling_risks":
        ws = Path(args["workspace"]).resolve()
        mode = (args.get("mode") or "both").strip()
        out: dict[str, Any] = {"ok": True, "workspace": str(ws), "mode": mode}
        if mode in ("both", "risk_probe"):
            cli_args = [str(ws), "--json"]
            if not bool(args.get("write_report", True)):
                cli_args.append("--no-write")
            proc = runtime.run_python_script(paths.VENDOR_SCRIPTS_DIR / "model_risk_probe.py", cli_args, cwd=ws, capture=True, timeout=60)
            try:
                rp = json.loads(proc.stdout)
            except Exception:
                rp = {"ok": proc.returncode in (0, 2), "returncode": proc.returncode, "stdout": proc.stdout.strip(), "stderr": proc.stderr.strip()}
            out["risk_probe"] = rp
            if proc.returncode not in (0, 2):
                out["ok"] = False
        if mode in ("both", "math_sanity"):
            proc = runtime.run_python_script(paths.VENDOR_SCRIPTS_DIR / "math_sanity_check.py", [str(ws), "--json"], cwd=ws, capture=True, timeout=60)
            try:
                ms = json.loads(proc.stdout)
            except Exception:
                ms = {"ok": proc.returncode in (0, 2), "returncode": proc.returncode, "stdout": proc.stdout.strip(), "stderr": proc.stderr.strip()}
            out["math_sanity"] = ms
            if proc.returncode not in (0, 2):
                out["ok"] = False
        return [_text_block(out)], not bool(out["ok"])

    if name == "record_modeling_decision":
        ws = Path(args["workspace"])
        action = (args.get("action") or "list").strip()
        if action == "list":
            res = decisions.list_decisions(ws)
        elif action == "propose":
            res = decisions.propose_decision(
                ws,
                args.get("decision_id", ""),
                stage=args.get("stage", "modeling"),
                title=args.get("title", ""),
                question=args.get("question", ""),
                options=args.get("options"),
                recommended=args.get("recommended", ""),
                context=args.get("context", ""),
            )
        elif action in ("choose","decide"):
            if args.get("chosen") and args.get("chosen_option") and args["chosen"]!=args["chosen_option"]:
                return [_text_block({"ok":False,"error":"Conflicting chosen_option and chosen."})], True
            res = decisions.record_decision(
                ws,
                args.get("decision_id", ""),
                args.get("chosen_option") or args.get("chosen",""),
                rationale=args.get("rationale", ""),
                actor=args.get("actor", "user"),
                rejected_reasons=args.get("rejected_reasons"),
                stage=args.get("stage", "modeling"),
                title=args.get("title", ""),
                question=args.get("question", ""),
                options=args.get("options"),
            )
        else:
            res = {"ok": False, "error": f"Unknown action: {action}"}
        return [_text_block(res)], not bool(res.get("ok"))

    if name == "manage_experiments":
        ws = Path(args["workspace"]).resolve()
        action = (args.get("action") or "list").strip()
        if action == "list":
            res = experiments.list_experiments(
                ws,
                subproblem=args.get("subproblem", ""),
                role=args.get("model_role", "") if args.get("model_role") and "model_role" in args else "",
            )
            return [_text_block(res)], not bool(res.get("ok"))
        if action == "log":
            res = experiments.log_experiment(
                ws,
                args.get("subproblem", "q1"),
                args.get("model_role", "candidate"),
                args.get("method_id", "custom"),
                args.get("metrics") or {},
                code_file=args.get("code_file", ""),
                data_file=args.get("data_file", ""),
                seed=args.get("seed", 42),
                constraints_ok=bool(args.get("constraints_ok", True)),
                max_violation=float(args.get("max_violation", 0.0)),
                runtime_sec=args.get("runtime_sec"),
                notes=args.get("notes", ""),
                artifacts=args.get("artifacts"),
                run_id=args.get("run_id", ""),
            )
            return [_text_block(res)], not bool(res.get("ok"))
        if action == "compare":
            res = experiments.compare_subproblem(
                ws,
                args.get("subproblem", "q1"),
                primary_metric=args.get("primary_metric", ""),
                lower_is_better=bool(args.get("lower_is_better", True)),
                diagnostic_baseline=args.get("diagnostic_baseline", ""),
            )
            return [_text_block(res)], not bool(res.get("ok"))
        if action == "promote":
            res = experiments.promote_experiment(ws, args.get("run_id", ""), notes=args.get("notes", ""),
                primary_metric=args.get("primary_metric"), lower_is_better=args.get("lower_is_better"),
                diagnostic_baseline=args.get("diagnostic_baseline",""))
            return [_text_block(res)], not bool(res.get("ok"))
        if action == "check_arena":
            proc = runtime.run_python_script(paths.VENDOR_SCRIPTS_DIR / "baseline_arena_check.py", ["--root", str(ws), "--json"], cwd=ws, capture=True, timeout=60)
            try:
                payload = json.loads(proc.stdout)
            except Exception:
                payload = {"ok": proc.returncode in (0, 2), "returncode": proc.returncode, "stdout": proc.stdout.strip(), "stderr": proc.stderr.strip()}
            return [_text_block(payload)], proc.returncode not in (0, 2)
        return [_text_block({"ok": False, "error": f"Unknown action: {action}"})], True

    if name == "verify_claim_trace":
        mode = (args.get("mode") or "claims").strip()
        if mode == "benchmarks":
            res = eval_judge.list_benchmark_cases()
            return [_text_block(res)], not bool(res.get("ok"))
        if mode == "retrieval_eval":
            res = eval_judge.evaluate_modeling_retrieval()
            return [_text_block(res)], not bool(res.get("ok"))
        ws_raw = (args.get("workspace") or "").strip()
        if not ws_raw:
            return [_text_block({"ok": False, "error": f"`workspace` is required when mode='{mode}'"})], True
        ws = Path(ws_raw).resolve()
        if mode == "eval_judge":
            res = eval_judge.evaluate_workspace(ws)
            return [_text_block(res)], not bool(res.get("ok"))
        proc = runtime.run_python_script(paths.VENDOR_SCRIPTS_DIR / "claim_trace_check.py", [str(ws), "--json"], cwd=ws, capture=True, timeout=60)
        try:
            payload = json.loads(proc.stdout)
        except Exception:
            payload = {"ok": proc.returncode in (0, 2), "returncode": proc.returncode, "stdout": proc.stdout.strip(), "stderr": proc.stderr.strip()}
        return [_text_block(payload)], proc.returncode not in (0, 2)

    return [_text_block({"error": f"Unknown tool: {name}"})], True


def _list_resources() -> list[dict[str, Any]]:
    resources: list[dict[str, Any]] = []
    for base, prefix in (
        (paths.PROMPTS_TEMPLATES_DIR, "prompt"),
        (paths.VENDOR_SCRIPTS_DIR, "contract"),
    ):
        if not base.is_dir():
            continue
        for md in sorted(base.glob("*.md")):
            if prefix == "contract" and not any(k in md.name for k in ("contract", "rules", "format", "guide")):
                continue
            resources.append({
                "uri": f"mathagent://{prefix}/{md.name}",
                "name": md.stem,
                "description": f"MathAgent modeling reference: {md.name}",
                "mimeType": "text/markdown",
            })
    return resources


def _read_resource(uri: str) -> dict[str, Any]:
    if not uri.startswith("mathagent://"):
        raise ValueError(f"Unsupported URI: {uri}")
    rest = uri[len("mathagent://"):]
    kind, _, fname = rest.partition("/")
    if "/" in fname or "\\" in fname or ".." in fname:
        raise ValueError("Invalid resource filename")
    base = paths.PROMPTS_TEMPLATES_DIR if kind == "prompt" else paths.VENDOR_SCRIPTS_DIR
    target = base / fname
    if not target.is_file():
        raise FileNotFoundError(f"Resource not found: {uri}")
    return {
        "contents": [{
            "uri": uri,
            "mimeType": "text/markdown",
            "text": target.read_text(encoding="utf-8", errors="replace"),
        }]
    }


def _wire_tools():
    """Keep action discovery cheap. Full intake choices remain available on demand."""
    if os.environ.get("MATHAGENT_MCP_FULL_SCHEMA") == "1":
        return TOOLS
    wire = []
    for tool in TOOLS:
        key = {"get_startup_checklist":"answers", "init_workspace":"intake"}.get(tool["name"])
        if key:
            schema = tool["inputSchema"]
            props = schema["properties"]
            hint = props[key]["description"] + " Discover all fields with get_startup_checklist(full=true) or ask the active group with summary=true."
            obj = {"type":"object", "additionalProperties":True, "description":hint}
            tool = {**tool,"inputSchema":{**schema,"properties":{**props,key:obj}}}
        wire.append(tool)
    return wire


def handle_message(msg: dict[str, Any]) -> dict[str, Any] | None:
    method = msg.get("method")
    req_id = msg.get("id")
    params = msg.get("params") or {}

    if req_id is None:
        return None

    try:
        if method == "initialize":
            client_proto = params.get("protocolVersion") or PROTOCOL_VERSION
            result = {
                "protocolVersion": client_proto,
                "instructions": (
                    "Use math-modeling-orchestrator and browse_capabilities(section='routes') to scope the task. "
                    "For standalone work, confirm only applicable fields on the matching routes using get_startup_checklist as a catalog. "
                    "Do not initialize a competition project or run unrelated stages. "
                    "For a complete competition workflow, first call get_startup_checklist(summary=true) "
                    "and get_credential_guide. Offer grouped, recommended, expert or history mode. Follow confirmation.ask_next across eight groups. "
                    "Read preflight data limits, submission requirements and simulation conditions. Ask which validation applies per question. "
                    "Use browse_capabilities to inspect choices. Present origins, visual warnings and deferred decisions. "
                    "For each figure, set its own variants and types in figures. Before deciding the design, "
                    "use figure_studio consult with actual roles and check inventions against the raw data. "
                    "Read references/original-figures.md. Use local author.draw for bespoke figures, "
                    "standalone for independent work, and accept only after viewing both proofs. "
                    "Use manage_execution with status and claim before writing, "
                    "manage_evidence to trace results and audit before delivery. "
                    "Use browse_figure_gallery to show numbered styles and palettes, then offer every visual "
                    "category with search and paging. Collect explicit IDs or user-approved defaults. "
                    "Review missing fields and errors after each response. Show defaults before requesting "
                    "permission to use them. Wait for explicit confirmation of the summary before init_workspace "
                    "or project work. Reuse a confirmed project plan on continuation. Pass the workspace "
                    "for project tools. Generate one chart per planned figure unless the user requests "
                    "a total number of distinct chart types for named targets. Ask before selecting a variant."
                ),
                "capabilities": {
                    "tools": {"listChanged": False},
                    "resources": {"subscribe": False, "listChanged": False},
                },
                "serverInfo": {
                    "name": "mathagent-modeling",
                    "version": __version__,
                },
            }
        elif method == "ping":
            result = {}
        elif method == "tools/list":
            result = {"tools": _wire_tools()}
        elif method == "tools/call":
            tname = str(params.get("name") or "")
            targs = params.get("arguments") or {}
            content, is_err = _call_tool(tname, targs)
            result = {"content": content, "isError": is_err}
        elif method == "resources/list":
            result = {"resources": _list_resources()}
        elif method == "resources/read":
            result = _read_resource(str(params.get("uri") or ""))
        else:
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "error": {"code": -32601, "message": f"Method not found: {method}"},
            }
        return {"jsonrpc": "2.0", "id": req_id, "result": result}
    except Exception as exc:
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "error": {"code": -32603, "message": str(exc)},
        }


def run_stdio_server() -> None:
    """Run newline-delimited JSON-RPC 2.0 MCP server over stdin/stdout (UTF-8)."""
    stdin = sys.stdin.buffer
    stdout = sys.stdout.buffer

    while True:
        line = stdin.readline()
        if not line:
            break
        line_str = line.decode("utf-8", errors="replace").strip()
        if not line_str:
            continue
        if line_str.lower().startswith("content-length:"):
            length = int(line_str.split(":", 1)[1].strip())
            while True:
                hdr = stdin.readline()
                if not hdr or hdr in (b"\r\n", b"\n"):
                    break
            body = stdin.read(length).decode("utf-8", errors="replace")
            msg = json.loads(body)
            resp = handle_message(msg)
            if resp is not None:
                raw = json.dumps(resp, ensure_ascii=False).encode("utf-8")
                stdout.write(f"Content-Length: {len(raw)}\r\n\r\n".encode("ascii") + raw)
                stdout.flush()
            continue

        try:
            msg = json.loads(line_str)
        except json.JSONDecodeError as exc:
            err = {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": f"Parse error: {exc}"}}
            stdout.write((json.dumps(err, ensure_ascii=False) + "\n").encode("utf-8"))
            stdout.flush()
            continue

        resp = handle_message(msg)
        if resp is not None:
            stdout.write((json.dumps(resp, ensure_ascii=False) + "\n").encode("utf-8"))
            stdout.flush()


def main() -> None:
    run_stdio_server()


if __name__ == "__main__":
    main()

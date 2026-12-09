"""Lightweight, zero-dependency MCP stdio server (JSON-RPC 2.0) over mathagent_kit core.

Exposes 33 high-cohesion tools + domain contract resources:
- Workspace initialization across 23 official 2025-2026 competition presets (with silent port & subagent mode)
- HMML-Lite 96-method mathematical modeling knowledge base + 32 verified pure-Python algorithm helpers (`recommend_modeling_methods`)
- 6-dimension deterministic modeling risk probe & SymPy dimensional/invariant sanity checker (`probe_modeling_risks`)
- Human Gate decision approval & shared `DECISION_LOG.md` manager (`record_modeling_decision`)
- Versioned per-subproblem experiment ledger & Baseline-vs-Improved Arena (`manage_experiments`)
- Manuscript claim-to-ledger traceability, L1–L4 parameter audit, ModelingBench-Mini & ModelingJudge 100-pt rubric (`verify_claim_trace`)
- Optional credential book inspection (`get_credential_guide`) with zero-block offline fallbacks
- Full-chain change-impact ripple audit & cross-artifact consistency check (`check_change_impact`)
- Elastic optional figure pool (`n <= m <= n+5`) management (`manage_optional_figures`)
- One-stop figure planning router (triplet blueprint + recipes + CNS playbooks + templates + audited palette)
- Figure recipes (274 full-code recipes incl. 156 journal, 5 Rougier ornaments, and 4 triplet composites) & 188 diagram templates
- Deduplicated paper composition reference picker (2,535 AI refs with semantic+layout Top-30 + CC-BY CNS cross-disciplinary refs)
- Offline CNS journal figure layout playbook search (13,048 entries + optional 3x2 visual contact sheet) & WCAG/grayscale-audited role palettes
- Native editable PowerPoint (.pptx) exporter from HTML diagrams via Playwright DOM probe (with <img> & HTML <sub>/<sup>)
- Layered editable 3D scientific mechanism diagram builder (coordinate ruler grid + declarative SVG/HTML overlay -> PDF & PPTX)
- A/B dual-candidate architecture figure selector synced with the live Web preview dashboard
- Academic literature & real BibTeX search (5 sources + arXiv)
- Contest presets & style specs
- Stage quality gate runner (hard blocking on deterministic violations + evidence triplet check + next_actions)
- Visual figure QC ledger (files optional for status mode)
- Async external LLM reviewer (start/status, respects config timeout)
- Controlled workspace Python execution (bundled scientific runtime + path & timeout guard)
- LaTeX compilation & Word (.docx) native OMML export
- Live 6-stage progress & event reporter + real-time Web preview dashboard launcher
"""

from __future__ import annotations

import base64
import json
import sys
from pathlib import Path
from typing import Any

from . import __version__, assets, config, dashboard, decisions, eval_judge, experiments, gates, mechanism_overlay, modeling_kb, optional_figures, paths, pptx_export, progress, reviewer, runtime, workspace

PROTOCOL_VERSION = "2024-11-05"

TOOLS: list[dict[str, Any]] = [
    {
        "name": "init_workspace",
        "description": "Initialize a mathematical modeling competition workspace with preset templates, _utils/, _templates/, .mh/writing_spec.json, AGENTS.md/CLAUDE.md, and PROGRESS.md.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "workspace": {"type": "string", "description": "Target workspace directory path"},
                "preset": {"type": "string", "default": "cumcm", "enum": sorted(workspace.PRESETS.keys())},
                "title": {"type": "string", "default": "", "description": "Competition problem title or short topic"},
                "data_source": {"type": "string", "default": "", "description": "Optional local path to problem statement or dataset directory to copy into data/"},
                "figure_style": {"type": "string", "default": "academic", "enum": ["academic", "nature"]},
                "diagram_engine": {"type": "string", "default": "html", "enum": ["html", "drawio", "tikz", "ai-schematic"]},
                "run_mode": {"type": "string", "default": "auto", "enum": ["auto", "checkpoint"]},
                "subagent_mode": {"type": "string", "default": "auto", "enum": ["off", "auto", "parallel"], "description": "User-selectable subagent concurrency mode compatible with Antigravity/Codex/Claude/DSH"},
                "preview_port": {"type": "integer", "default": 18765, "minimum": 1024, "maximum": 65535, "description": "Fixed local port for minimalist deliverables preview gallery (silent, never auto-pops browser)"},
                "start_preview": {"type": "boolean", "default": False, "description": "If true, binds preview server silently in background without opening browser"},
                "preview_mode": {"type": "string", "default": "silent", "enum": ["silent", "now", "on_artifact"]},
                "fast_mode": {"type": "boolean", "default": False},
                "bigdata": {"type": "boolean", "default": False},
                "problem_scope": {"type": "string", "default": "", "description": "Optional comma-separated subproblem IDs, e.g. '1,2'"},
            },
            "required": ["workspace"],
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
                "palette": {"type": "string", "default": "ink", "enum": ["ink", "blue", "mist", "print"]},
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
                "palette": {"type": "string", "default": "ink", "enum": ["ink", "blue", "mist", "print"]},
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
                "task_type": {"type": "string", "default": "", "enum": ["", "forecast", "optimize", "evaluate", "mechanism", "empirical"]},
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
                "tier": {"type": "string", "default": "", "enum": ["", "curated", "synthesized"]},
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
                "query": {"type": "string", "description": "Search query, paper title, or DOI"},
                "mode": {"type": "string", "default": "bibtex", "enum": ["search", "bibtex", "bibtex-doi", "arxiv"]},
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
        "description": "Compile the workspace LaTeX competition paper (paper/main.tex -> paper/main.pdf) using auto-detected XeLaTeX/PDFLaTeX + BibTeX.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "workspace": {"type": "string", "description": "Absolute path to competition workspace directory"},
                "main": {"type": "string", "default": "paper/main.tex"},
                "engine": {"type": "string", "default": "", "enum": ["", "xelatex", "pdflatex"]},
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
        "description": "Run deterministic competition quality gate checks (modeling, code, figures, writing, compile, or all) on a workspace and return pass/warn/fail diagnostics.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "workspace": {"type": "string", "description": "Absolute path to competition workspace directory"},
                "stage": {"type": "string", "enum": ["modeling", "code", "figures", "writing", "compile", "all"]},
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
        "description": "Start an asynchronous external LLM review job (avoids MCP timeout on long competition papers). Poll with review_status.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "prompt": {"type": "string", "description": "Review prompt or paper draft content"},
                "system": {"type": "string", "default": "", "description": "Optional reviewer system role"},
                "thread_file": {"type": "string", "default": "", "description": "Optional multi-round conversation JSON path"},
                "review_doc": {"type": "string", "default": "", "description": "Optional AUTO_REVIEW.md path to annotate reviewer provenance"},
                "timeout": {"type": "integer", "description": "Optional timeout seconds (defaults to config.toml [reviewer].timeout_seconds)"},
            },
            "required": ["prompt"],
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
                "spec": {"type": "object", "description": "Declarative overlay spec with base_image, canvas_width_px, optional title, arrows, labels, and legend"},
                "spec_file": {"type": "string", "default": "", "description": "Optional path to a JSON spec file instead of inline spec object"},
                "export_pdf": {"type": "boolean", "default": True},
                "export_pptx": {"type": "boolean", "default": True},
                "math_fallback": {"type": "string", "default": "png", "enum": ["png", "text"]},
            },
            "required": ["workspace", "output_html"],
        },
    },
    {
        "name": "select_ab_figure",
        "description": "List pending A/B architecture diagram candidates under figures/_ab/, or adopt candidate 'A' or 'B' atomically into figures/<figure_name>.*.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "workspace": {"type": "string", "description": "Absolute path to competition workspace directory"},
                "figure_name": {"type": "string", "default": "", "description": "Figure name (e.g. 'fig_roadmap'). Omit together with choice to list all A/B candidates."},
                "choice": {"type": "string", "default": "", "enum": ["", "A", "B"]},
            },
            "required": ["workspace"],
        },
    },
    {
        "name": "report_progress",
        "description": "Report live progress (or custom timeline events) for any of the 6 competition stages (analysis/modeling/code/figures/writing/compile). Automatically updates PROGRESS.md, .mh/progress.json, and the live Web preview dashboard.",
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
        "name": "start_live_preview",
        "description": "Bind (or reuse) the local minimalist dual-theme deliverables preview gallery on a fixed port silently (never auto-pops browser unless open_browser=true). Returns http://127.0.0.1:<port>/.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "workspace": {"type": "string", "description": "Absolute path to competition workspace directory"},
                "port": {"type": "integer", "description": "Optional port (defaults to workspace setting or 18765)"},
                "open_browser": {"type": "boolean", "default": False},
            },
            "required": ["workspace"],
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
        "name": "manage_optional_figures",
        "description": "Manage the elastic optional figure pool under figures/_optional/ (n <= m <= n+5): list bonus figures, register metadata (max 5), adopt a user-selected optional figure into core figures/ (with LaTeX/Markdown include snippet), or reject it.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "workspace": {"type": "string", "description": "Absolute path to competition workspace directory"},
                "action": {"type": "string", "default": "list", "enum": ["list", "register", "adopt", "reject"]},
                "name": {"type": "string", "default": "", "description": "Optional figure stem without extension (required for register/adopt/reject)"},
                "title": {"type": "string", "default": ""},
                "reason": {"type": "string", "default": ""},
                "suggested_section": {"type": "string", "default": ""},
                "category": {"type": "string", "default": "bonus"},
            },
            "required": ["workspace"],
        },
    },
    {
        "name": "recommend_modeling_methods",
        "description": "Precision mathematical modeling router over 96 offline HMML-Lite methods + 32 verified pure-Python algorithms: browse compact L1 catalog (`mode='catalog'`), filter by 6 structured facets (`task_family`, `decision_type`, `objective_count`, `uncertainty_mode`, `data_structure`, `sample_size`) + hybrid BM25 (`mode='recommend'|'search'`), fetch full method card + live API contract (`mode='get'`), or inspect any algorithm's reflected signature, return_keys, pitfalls & runnable snippet (`mode='algorithm_spec'`).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "mode": {"type": "string", "default": "recommend", "enum": ["recommend", "search", "get", "catalog", "algorithms", "algorithm_spec"]},
                "query": {"type": "string", "default": "", "description": "Chinese or English modeling goal/problem description"},
                "domain": {"type": "string", "default": "", "description": "Optional domain filter: optimization | forecasting | evaluation | mechanism | causal_stats | ml_explainable | graph_spatial | game_uncertainty"},
                "task_family": {"type": "string", "default": "", "description": "Structured facet 1: optimization | forecasting | evaluation | mechanism | causal_stats | ml_explainable | graph_spatial | game_uncertainty"},
                "decision_type": {"type": "string", "default": "", "enum": ["", "continuous", "discrete_integer", "routing_sequence", "allocation", "none_estimation"], "description": "Structured facet 2: decision variable type"},
                "objective_count": {"type": "string", "default": "", "enum": ["", "single", "multi"], "description": "Structured facet 3: single vs multi-objective/criteria"},
                "uncertainty_mode": {"type": "string", "default": "", "enum": ["", "deterministic", "stochastic", "robust_interval", "game_strategic"], "description": "Structured facet 4: uncertainty/game nature"},
                "data_structure": {"type": "string", "default": "", "enum": ["", "tabular", "time_series", "panel", "spatial", "graph", "no_data_mechanistic", "pairwise_matrix"], "description": "Structured facet 5: input data topology"},
                "sample_size": {"type": "integer", "description": "Structured facet 6: observation count n (auto-prunes data-hungry models on small samples)"},
                "method_id": {"type": "string", "default": "", "description": "Exact method_id when mode='get'"},
                "algo_ref": {"type": "string", "default": "", "description": "Algorithm name or module.fn when mode='algorithm_spec', e.g. 'dea_ccr_efficiency'"},
                "role_tier": {"type": "string", "default": "", "enum": ["", "baseline", "primary", "advanced"]},
                "workspace": {"type": "string", "default": "", "description": "Optional workspace path to read DATA_PROFILE.json for small-sample/missingness pre-risk flags"},
                "data_profile": {"type": "object", "description": "Optional inline data profile dict (e.g. {'n_rows': 25})"},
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
        "description": "Manage Human Gate modeling decisions (`DECISION_LOG.md` + `.mh/decisions.json`, synced to Web preview dashboard): list decisions, propose candidate options, or finalize a chosen option with rationale.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "workspace": {"type": "string", "description": "Absolute path to competition workspace directory"},
                "action": {"type": "string", "default": "list", "enum": ["list", "propose", "choose"]},
                "decision_id": {"type": "string", "default": "", "description": "Unique decision ID, e.g. 'q1_model_choice'"},
                "stage": {"type": "string", "default": "modeling"},
                "title": {"type": "string", "default": ""},
                "question": {"type": "string", "default": ""},
                "options": {"type": "array", "items": {"type": "object"}, "description": "Candidate options [{id, label, pros, cons, risk_level}]"},
                "recommended": {"type": "string", "default": ""},
                "context": {"type": "string", "default": ""},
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
                "model_role": {"type": "string", "default": "candidate", "enum": ["baseline", "candidate", "improved", "final", "ablation", "sensitivity"]},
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
                "lower_is_better": {"type": "boolean", "default": True},
            },
            "required": ["workspace"],
        },
    },
    {
        "name": "verify_claim_trace",
        "description": "Verify `CLAIM_TRACE.md` and `PARAMETER_SOURCES.json` (L1-L4) against `EXPERIMENT_LEDGER.jsonl` and the paper manuscript ('claims'), score a workspace on the 100-point 6-dimension ModelingJudge rubric ('eval_judge'), list ModelingBench-Mini cases ('benchmarks'), or run the quantitative Recall@3/MRR modeling retrieval benchmark ('retrieval_eval').",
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
    if name == "init_workspace":
        res = workspace.init_workspace(
            Path(args["workspace"]),
            preset=args.get("preset", "cumcm"),
            title=args.get("title", ""),
            data_source=args.get("data_source", ""),
            figure_style=args.get("figure_style", "academic"),
            diagram_engine=args.get("diagram_engine", "html"),
            run_mode=args.get("run_mode", "auto"),
            preview_mode=args.get("preview_mode", "silent"),
            preview_port=args.get("preview_port"),
            subagent_mode=args.get("subagent_mode", "auto"),
            start_preview=bool(args.get("start_preview", False)),
            fast_mode=bool(args.get("fast_mode", False)),
            bigdata=bool(args.get("bigdata", False)),
            problem_scope=args.get("problem_scope", ""),
        )
        return [_text_block(res)], not bool(res.get("ok"))

    if name == "search_figure_recipes":
        res = assets.search_recipes(
            args.get("query", ""),
            category=args.get("category", ""),
            fit=args.get("fit", ""),
            limit=int(args.get("limit", 10)),
            code_only=bool(args.get("code_only", False)),
        )
        return [_text_block(res)], False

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
            palette=args.get("palette", "ink"),
            limit=int(args.get("limit", 10)),
        )
        return [_text_block(res)], False

    if name == "get_figure_template":
        res = assets.get_figure_template(
            args["template_id"],
            palette=args.get("palette", "ink"),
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
        mode = args.get("mode", "bibtex")
        query = args["query"]
        max_n = str(int(args.get("max_results", 5)))
        if mode == "arxiv":
            proc = runtime.run_python_script(
                paths.VENDOR_TOOLS_DIR / "arxiv_fetch.py",
                ["search", query, "--max", max_n],
                capture=True,
                timeout=90,
            )
        elif mode == "bibtex-doi":
            proc = runtime.run_python_script(
                paths.VENDOR_TOOLS_DIR / "scholar_fetch.py",
                ["bibtex-doi", query],
                capture=True,
                timeout=90,
            )
        else:
            proc = runtime.run_python_script(
                paths.VENDOR_TOOLS_DIR / "scholar_fetch.py",
                [mode, query, "--max", max_n],
                capture=True,
                timeout=90,
            )
        res = {"ok": proc.returncode == 0, "stdout": proc.stdout.strip(), "stderr": proc.stderr.strip()}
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
        res = gates.run_gate(args["stage"], Path(args["workspace"]))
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
        return [_text_block(res)], False

    if name == "review_start":
        res = reviewer.start_review_async(
            args["prompt"],
            system=args.get("system", ""),
            thread_file=args.get("thread_file", ""),
            review_doc=args.get("review_doc", ""),
            timeout=args.get("timeout"),
        )
        return [_text_block(res)], False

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
            spec_obj = json.loads(sp.read_text(encoding="utf-8"))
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

    if name == "select_ab_figure":
        ws = Path(args["workspace"])
        fig = (args.get("figure_name") or "").strip()
        choice = (args.get("choice") or "").strip().upper()
        if not fig or not choice:
            res = dashboard.list_ab_candidates(ws)
        else:
            res = dashboard.select_ab_candidate(ws, fig, choice)
        return [_text_block(res)], not bool(res.get("ok"))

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
            "preview_url": (snap.get("preview_server") or {}).get("url"),
            "progress_md": str(ws.resolve() / "PROGRESS.md"),
        }
        return [_text_block(summary)], False

    if name == "start_live_preview":
        ws = Path(args["workspace"]).resolve()
        port_raw = args.get("port")
        if port_raw is None:
            spec_p = ws / ".mh" / "writing_spec.json"
            port_val = config.default_preview_port()
            if spec_p.is_file():
                try:
                    sp = json.loads(spec_p.read_text(encoding="utf-8"))
                    p_cand = int(sp.get("preview_port") or 0)
                    if 1024 <= p_cand <= 65535:
                        port_val = p_cand
                except Exception:
                    pass
        else:
            port_val = int(port_raw)
        info = dashboard.launch_dashboard_background(
            ws,
            port=port_val,
            open_browser=bool(args.get("open_browser", False)),
        )
        snap = progress.scan_workspace_snapshot(ws)
        info["overall_percent"] = snap["overall_percent"]
        info["metrics"] = snap["metrics"]
        return [_text_block(info)], False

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

    if name == "manage_optional_figures":
        ws = Path(args["workspace"])
        action = (args.get("action") or "list").strip()
        fig_name = (args.get("name") or "").strip()
        if action == "list":
            res = optional_figures.list_optional_figures(ws)
        elif action == "register":
            res = optional_figures.register_optional_figure(
                ws,
                fig_name,
                title=args.get("title", ""),
                reason=args.get("reason", ""),
                suggested_section=args.get("suggested_section", ""),
                category=args.get("category", "bonus"),
            )
        elif action == "adopt":
            res = optional_figures.adopt_optional_figure(ws, fig_name)
        elif action == "reject":
            res = optional_figures.reject_optional_figure(ws, fig_name)
        else:
            res = {"ok": False, "error": f"Unknown action: {action}"}
        return [_text_block(res)], not bool(res.get("ok"))

    if name == "recommend_modeling_methods":
        mode = (args.get("mode") or "recommend").strip()
        if mode == "catalog":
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
                role_tier=args.get("role_tier", ""),
                limit=int(args.get("limit", 8)),
            )
        elif mode == "get":
            res = modeling_kb.get_modeling_method(args.get("method_id", ""))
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
        elif action == "choose":
            res = decisions.record_decision(
                ws,
                args.get("decision_id", ""),
                args.get("chosen_option", ""),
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
            )
            return [_text_block(res)], not bool(res.get("ok"))
        if action == "promote":
            res = experiments.promote_experiment(ws, args.get("run_id", ""), notes=args.get("notes", ""))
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
            result = {"tools": TOOLS}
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

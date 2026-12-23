"""Unified stage-based quality gates (analysis / modeling / code / figures / writing / compile / all)."""

from __future__ import annotations

import importlib.util
import json
import re
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path
from typing import Any

from . import decisions, figure_variants, paths, progress, runtime

_FIGURE_MANIFEST_MOD: Any | None = None
_FORMAL_RENDERED_EXTS: tuple[str, ...] = (".pdf", ".png", ".svg", ".webp", ".jpg", ".jpeg")


def _load_figure_manifest_module() -> Any | None:
    global _FIGURE_MANIFEST_MOD
    if _FIGURE_MANIFEST_MOD is not None:
        return _FIGURE_MANIFEST_MOD
    script = paths.VENDOR_SCRIPTS_DIR / "figure_manifest.py"
    if not script.is_file():
        return None
    spec = importlib.util.spec_from_file_location("_mma_figure_manifest", str(script))
    if spec is None or spec.loader is None:
        return None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    _FIGURE_MANIFEST_MOD = mod
    return mod


def _read_planned_manifest(ws: Path) -> tuple[bool, list[str]]:
    mod = _load_figure_manifest_module()
    if mod is None or not hasattr(mod, "read_manifest"):
        return False, []
    found, data_figs, drawio_figs = mod.read_manifest(ws)
    return bool(found), list(dict.fromkeys(list(data_figs) + list(drawio_figs)))


def _list_formal_rendered_stems(fig_dir: Path) -> list[str]:
    """Return sorted unique formal rendered figure stems directly under figures/ (PDF+PNG counted once)."""
    if not fig_dir.is_dir():
        return []
    stems: set[str] = set()
    for p in fig_dir.iterdir():
        if not p.is_file() or p.name.startswith((".", "_")):
            continue
        if p.suffix.lower() not in _FORMAL_RENDERED_EXTS:
            continue
        if p.stem.endswith(("_grid", "_raw")):
            continue
        stems.add(p.stem)
    return sorted(stems)


def _check_planned_core_renders(ws: Path) -> dict[str, Any]:
    """Verify every figure planned in FIGURE_MANIFEST has a rendered file directly under figures/."""
    found, planned = _read_planned_manifest(ws)
    if not found or not planned:
        return {
            "name": "planned_core_figures",
            "status": "skipped",
            "reason": "No FIGURE_MANIFEST found.",
        }
    fig_dir = ws / "figures"
    missing_core: list[str] = []
    for name in planned:
        if not any((fig_dir / f"{name}{ext}").is_file() for ext in _FORMAL_RENDERED_EXTS):
            missing_core.append(name)
    rendered_core = len(planned) - len(missing_core)
    if missing_core:
        return {
            "name": "planned_core_figures",
            "status": "fail",
            "planned_count": len(planned),
            "rendered_count": rendered_core,
            "missing_core": missing_core,
            "reason": f"Missing {len(missing_core)} planned core figure render(s) in figures/: {', '.join(missing_core[:8])}",
        }
    return {
        "name": "planned_core_figures",
        "status": "pass",
        "planned_count": len(planned),
        "rendered_count": rendered_core,
        "missing_core": [],
    }


def _check_figure_variants(ws: Path) -> dict[str, Any]:
    """Enforce explicit opt-in, structural integrity, and completed selection for figures/_variants/."""
    report = figure_variants.list_variants(ws)
    has_any = bool(
        report["opt_in"]
        or report["config_errors"]
        or report["groups"]
        or report["malformed_entries"]
    )
    if not has_any:
        return {
            "name": "figure_variants",
            "status": "skipped",
            "reason": "No multi-variant figure comparison configured or present.",
        }

    unauthorized = list(report["unauthorized_groups"])
    incomplete = [
        g["figure"]
        for g in report["groups"]
        if g["authorized"] and (not g["exists"] or not g["valid"])
    ]
    stale = list(report["stale_figures"])
    pending = [
        g["figure"]
        for g in report["groups"]
        if g["authorized"] and g["valid"] and g["selected"] is None
    ]

    all_issues: list[str] = list(report["issues"])
    unselected_only = [f for f in pending if f not in stale]
    if unselected_only:
        all_issues.append(
            f"Pending figure variant choice(s) awaiting selection before final writing: {', '.join(unselected_only[:8])}"
        )

    passed = len(all_issues) == 0
    return {
        "name": "figure_variants",
        "status": "pass" if passed else "fail",
        "opt_in": report["opt_in"],
        "expected_variants": report["figure_variants"],
        "variant_targets": report["variant_targets"],
        "unauthorized_groups": unauthorized,
        "incomplete_groups": incomplete,
        "stale_figures": stale,
        "pending_figures": pending,
        "issues": all_issues,
        "reason": "; ".join(all_issues[:6]) if all_issues else "",
    }


def _detect_spec(ws: Path) -> dict[str, Any]:
    spec_file = ws / ".mh" / "writing_spec.json"
    if spec_file.is_file():
        try:
            return json.loads(spec_file.read_text(encoding="utf-8"))
        except Exception:
            pass
    mode = "docx" if (ws / "paper" / "main.md").is_file() and not (ws / "paper" / "main.tex").is_file() else "latex"
    return {"output_mode": mode, "language": "zh", "preset": "unknown"}


def _run_script_check(
    name: str,
    script: Path,
    args: list[str],
    ws: Path,
    *,
    advisory: bool = False,
    skip_codes: tuple[int, ...] = (2,),
    warn_codes: tuple[int, ...] = (),
) -> dict[str, Any]:
    if not script.is_file():
        return {"name": name, "status": "skipped", "reason": f"script missing: {script.name}"}
    try:
        proc = runtime.run_python_script(script, args, cwd=ws, capture=True, timeout=120)
        out = (proc.stdout or "").strip()
        err = (proc.stderr or "").strip()
        rc = proc.returncode
        if rc == 0:
            status = "pass"
            if name == "venue_submission_check":
                counts = json.loads(out).get("counts", {})
                if counts.get("issue", 0) or counts.get("error", 0):
                    status = "warn" if advisory else "fail"
        elif rc in warn_codes:
            status = "warn"
        elif rc in skip_codes:
            status = "skipped"
        elif advisory:
            status = "warn"
        else:
            status = "fail"
        return {
            "name": name,
            "status": status,
            "returncode": rc,
            "stdout": out[-2000:],
            "stderr": err[-1000:],
        }
    except Exception as exc:
        return {"name": name, "status": "warn" if advisory else "fail", "error": str(exc)}


def _check_bibliography(ws: Path, source_format: str) -> dict[str, Any]:
    return _run_script_check(
        "bib_authenticity_check", paths.VENDOR_SCRIPTS_DIR / "bib_authenticity_check.py",
        ["--source-format", source_format, "--warn-exit"], ws, warn_codes=(3,),
    )


def _check_exists(name: str, path: Path, *, advisory: bool = False) -> dict[str, Any]:
    if path.exists():
        size = path.stat().st_size if path.is_file() else len(list(path.iterdir()))
        return {"name": name, "status": "pass", "path": str(path), "size_or_count": size}
    return {
        "name": name,
        "status": "warn" if advisory else "fail",
        "path": str(path),
        "reason": "missing",
    }


def _check_docx_integrity(docx_path: Path, main_md: Path) -> dict[str, Any]:
    """Validate generated .docx archive structure, native OMML equations, and embedded images."""
    if not docx_path.is_file():
        return {"name": "docx_integrity_check", "status": "fail", "reason": "main.docx missing"}
    try:
        with zipfile.ZipFile(docx_path, "r") as zf:
            bad_member = zf.testzip()
            if bad_member:
                return {"name": "docx_integrity_check", "status": "fail", "reason": f"corrupt zip member: {bad_member}"}
            doc_xml = ET.fromstring(zf.read("word/document.xml"))
            ET.fromstring(zf.read("[Content_Types].xml"))
    except Exception as exc:
        return {"name": "docx_integrity_check", "status": "fail", "reason": f"invalid docx archive: {exc}"}

    w_ns = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
    m_ns = "{http://schemas.openxmlformats.org/officeDocument/2006/math}"
    paragraphs = doc_xml.findall(f".//{w_ns}p")
    non_empty_paras = sum(1 for p in paragraphs if "".join(p.itertext()).strip())
    drawings = len(doc_xml.findall(f".//{w_ns}drawing"))
    omaths = len(doc_xml.findall(f".//{m_ns}oMath")) + len(doc_xml.findall(f".//{m_ns}oMathPara"))

    problems: list[str] = []
    if non_empty_paras < 3:
        problems.append(f"正文段落过少 ({non_empty_paras})")

    expected_imgs = 0
    has_math_src = False
    if main_md.is_file():
        md_txt = main_md.read_text(encoding="utf-8-sig", errors="replace")
        has_math_src = bool(re.search(r"\$\$[\s\S]+?\$\$|(?<!\\)\$[^$\n]+\$", md_txt))
        for m in re.finditer(r"!\[[^\]]*\]\(([^)]+)\)", md_txt):
            ref = m.group(1).strip().split()[0]
            if not ref.startswith(("http://", "https://")):
                expected_imgs += 1
        if expected_imgs > 0 and drawings < expected_imgs:
            problems.append(f"嵌入图片不足（Markdown 引用 {expected_imgs} 张，docx 仅含 {drawings} 张）")
        if has_math_src and omaths == 0:
            problems.append("源稿含 LaTeX 公式但 docx 中未检测到原生 OMML 公式对象")

    return {
        "name": "docx_integrity_check",
        "status": "fail" if problems else "pass",
        "paragraphs": non_empty_paras,
        "drawings": drawings,
        "expected_images": expected_imgs,
        "omml_equations": omaths,
        "reason": "；".join(problems) if problems else "",
    }


def _infer_drawio_kind(path: Path) -> str:
    low = path.stem.lower()
    if "roadmap" in low or "route" in low:
        return "roadmap"
    if "flow" in low or "algo" in low or "pipeline" in low:
        return "flow"
    return "generic"


def _compute_next_actions(
    ws: Path,
    stage: str,
    checks: list[dict[str, Any]],
    *,
    passed: bool = True,
) -> list[dict[str, str]]:
    """Produce deterministic, actionable tool recommendations from gate diagnostics and workspace state."""
    actions: list[dict[str, str]] = []
    seen_ids: set[str] = set()

    def _add(aid: str, reason: str, cli_cmd: str, mcp_tool: str, priority: str = "medium") -> None:
        if aid in seen_ids:
            return
        seen_ids.add(aid)
        actions.append({
            "id": aid,
            "priority": priority,
            "tool": mcp_tool,
            "command": cli_cmd,
            "reason": reason,
            "cli": cli_cmd,
            "mcp_tool": mcp_tool,
        })

    by_name = {c.get("name", ""): c for c in checks}

    triplet = by_name.get("figure_evidence_triplet")
    if triplet and triplet.get("status") in ("warn", "fail"):
        detail_bits = re.findall(r"\[(q\d+|overall)\]\s+FAIL[^\n]*missing:\s*([A-Z, ]+)", triplet.get("stdout", ""))
        if detail_bits:
            summary_txt = "; ".join(f"{sub} missing {roles.strip()}" for sub, roles in detail_bits[:4])
            msg = f"Evidence-chain triplet gaps detected ({summary_txt}); add missing [RESULT]/[COMPARE]/[VALIDATE] figures or 3-panel composites."
        else:
            msg = "One or more core modeling subproblems are missing [RESULT], [COMPARE], or [VALIDATE] figures."
        _add(
            "complete_evidence_triplet",
            msg,
            'mma figure recommend "<subproblem topic>"',
            "plan_figure_pack",
            priority="high" if triplet.get("status") == "fail" else "medium",
        )

    pal = by_name.get("palette_audit")
    if pal and pal.get("status") in ("warn", "fail"):
        _add(
            "fix_palette_contrast",
            "Palette WCAG contrast or grayscale luminance separation flagged issues.",
            "mma cns palettes --colorblind-only",
            "get_cns_palette",
            priority="medium",
        )

    honesty = by_name.get("honesty_code_check")
    if honesty and honesty.get("status") in ("warn", "fail"):
        _add(
            "fix_visual_honesty",
            "Detected bar baseline truncation or axis dishonesty in plotting code; keep bars starting at 0 or document broken axis explicitly.",
            "mma script run honesty_code_check -- .",
            "run_quality_gate",
            priority="high" if honesty.get("status") == "fail" else "medium",
        )

    impact = by_name.get("change_impact_audit")
    if impact and impact.get("status") == "fail":
        _add(
            "sync_cross_artifact_impact",
            "Detected broken figure references, orphan core figures, or Abstract-vs-Body numeric drift; synchronize all impacted sections.",
            "mma impact check --workspace .",
            "check_change_impact",
            priority="high",
        )

    comp = by_name.get("contest_preset_compliance")
    if comp and comp.get("status") == "fail":
        _add(
            "fix_official_contest_compliance",
            "Compiled paper violated official 2025-2026 contest hard limits (page/char cap, anonymity, AI disclosure, or cover sheet rule).",
            "mma script run contest_preset_compliance_check -- .",
            "get_contest_spec",
            priority="high",
        )

    risk_chk = by_name.get("model_risk_probe")
    if risk_chk and risk_chk.get("status") in ("warn", "fail"):
        _add(
            "resolve_modeling_risks",
            "6-dimension model risk probe flagged modeling/data/scale/sensitivity risks; review MODEL_RISK_PROBE.json and update MODELING_REPORT.md.",
            "mma model probe --workspace .",
            "probe_modeling_risks",
            priority="high" if risk_chk.get("status") == "fail" else "medium",
        )

    sanity_chk = by_name.get("math_sanity_check")
    if sanity_chk and sanity_chk.get("status") == "fail":
        _add(
            "fix_math_sanity",
            "SymPy dimensional homogeneity or algebraic conservation invariant check failed; fix units/equations or solver outputs.",
            "mma model sanity --workspace .",
            "probe_modeling_risks",
            priority="high",
        )

    arena_chk = by_name.get("baseline_arena_check")
    if arena_chk and arena_chk.get("status") in ("warn", "fail"):
        _add(
            "complete_baseline_arena",
            "One or more core subproblems lack a feasible Baseline + Improved/Final comparison in EXPERIMENT_LEDGER.jsonl.",
            "mma exp list --workspace .",
            "manage_experiments",
            priority="high" if arena_chk.get("status") == "fail" else "medium",
        )

    claim_chk = by_name.get("claim_trace_check")
    if claim_chk and claim_chk.get("status") in ("warn", "fail"):
        _add(
            "fix_claim_traceability",
            "CLAIM_TRACE.md or PARAMETER_SOURCES.json verification failed (tampered/stale paper number, missing run_id, or untested L4 assumption).",
            "mma verify claims --workspace .",
            "verify_claim_trace",
            priority="high" if claim_chk.get("status") == "fail" else "medium",
        )

    analysis_doc_chk = by_name.get("problem_analysis_doc") or by_name.get("topic_plan_doc")
    if analysis_doc_chk and analysis_doc_chk.get("status") == "fail":
        expected_doc = "TOPIC_PLAN.md" if analysis_doc_chk.get("name") == "topic_plan_doc" else "PROBLEM_ANALYSIS.md"
        _add(
            "complete_analysis_doc",
            f"Analysis stage document missing ({expected_doc}); complete problem decomposition / topic planning before modeling.",
            "mma progress set analysis running --workspace .",
            "report_progress",
            priority="high",
        )

    planned_chk = by_name.get("planned_core_figures")
    if planned_chk and planned_chk.get("status") == "fail":
        missing_core = planned_chk.get("missing_core") or []
        _add(
            "render_missing_core_figures",
            f"Missing planned core figure render(s) in figures/: {', '.join(missing_core[:6])}. Render each planned figure or promote chosen variants.",
            'mma figure recommend "<subproblem topic>"',
            "plan_figure_pack",
            priority="high",
        )

    try:
        dec = decisions.list_decisions(ws)
        if dec.get("pending_count", 0) > 0:
            p_ids = [d["id"] for d in dec["items"] if d.get("status") != "decided"][:4]
            _add(
                "approve_pending_modeling_decisions",
                f"{dec['pending_count']} Human Gate modeling decision(s) awaiting confirmation ({', '.join(p_ids)}).",
                "mma decide list --workspace .",
                "record_modeling_decision",
                priority="high",
            )
    except Exception:
        pass

    try:
        vrep = figure_variants.list_variants(ws) if stage in ("figures", "writing", "compile", "all") else {}
        struct_issues: list[str] = list(vrep.get("config_errors") or []) + list(vrep.get("malformed_entries") or [])
        for g in vrep.get("groups") or []:
            if not g.get("authorized") or not g.get("exists") or not g.get("valid"):
                struct_issues.extend(g.get("errors") or [])
        if struct_issues:
            _add(
                "fix_figure_variants",
                f"Figure variant validation failed ({'; '.join(struct_issues[:3])}). Inspect via `mma figure list-variants --workspace .` and keep only confirmed variant_targets with exact distinct labeled types.",
                "mma figure list-variants --workspace .",
                "select_figure_variant",
                priority="high",
            )
        pending_or_stale = [
            g["figure"]
            for g in (vrep.get("groups") or [])
            if g.get("authorized") and g.get("valid") and g.get("selected") is None
        ]
        if pending_or_stale:
            first_fig = pending_or_stale[0]
            _add(
                "select_figure_variant",
                f"Pending/stale figure variant choice(s) awaiting user selection before final writing: {', '.join(pending_or_stale[:4])}. List with `mma figure list-variants --workspace .` and adopt one index.",
                f"mma figure pick-variant {first_fig} <index> --workspace .",
                "select_figure_variant",
                priority="high",
            )
    except Exception:
        pass

    fig_dir = ws / "figures"
    if fig_dir.is_dir():
        if stage in ("figures", "compile", "all"):
            htmls_no_pptx = [
                hf for hf in sorted(fig_dir.glob("fig_*.html"))
                if not hf.with_suffix(".pptx").is_file()
            ]
            if htmls_no_pptx:
                rel = htmls_no_pptx[0].relative_to(ws).as_posix()
                _add(
                    "export_editable_pptx",
                    f"{len(htmls_no_pptx)} HTML diagram(s) can be exported to native editable PowerPoint (.pptx) for defense/editing.",
                    f"mma figure export-pptx {rel}",
                    "export_figure_pptx",
                    priority="low",
                )

    if stage == "modeling" and triplet and triplet.get("status") == "skipped":
        _add(
            "plan_figures_with_router",
            "No FIGURE_MANIFEST detected yet; use the one-stop router to plan [RESULT]+[COMPARE]+[VALIDATE] figures and CNS palettes.",
            'mma figure recommend "<modeling topic>"',
            "plan_figure_pack",
            priority="medium",
        )

    return actions


def run_gate(stage: str, workspace: Path | str, *, sync_utils=False) -> dict[str, Any]:
    from .workspace import check_utils
    ws = Path(workspace).resolve()
    helper_report = check_utils(ws, sync=sync_utils)
    spec = _detect_spec(ws)
    mode = spec.get("output_mode", "latex")
    preset = str(spec.get("preset", "")).lower()
    fast_mode = bool(spec.get("fast_mode", False))
    choices = spec.get("intake") or {}
    from .startup import proof_only
    theory = proof_only(choices)
    triplets = not theory and choices.get("figure_roles", "purpose_driven") in ("triplet_required", "triplet_plus_eda")
    is_stats = preset.startswith("stats") or ((ws / "TOPIC_PLAN.md").is_file() and not (ws / "PROBLEM_ANALYSIS.md").is_file())
    stage = stage.strip().lower()
    checks: list[dict[str, Any]] = []
    if helper_report["preserved"]:
        checks.append({"name": "workspace_utils", "status": "warn",
                       "reason": " ".join(helper_report["guidance"]), "files": helper_report["preserved"]})
    S = paths.VENDOR_SCRIPTS_DIR
    T = paths.VENDOR_TOOLS_DIR
    html_pdf_check = paths.SKILLS_DIR / "pack-modeling-core" / "math-modeling-orchestrator" / "modules" / "paper-figure-html" / "tools" / "html_pdf_check.py"

    stages = list(progress.STAGE_IDS) if stage == "all" else [stage]

    if theory and stage == "all":
        stages = [s for s in stages if s not in ("code", "figures")]
    for st in stages:
        if st == "analysis":
            if is_stats:
                checks.append(_check_exists("topic_plan_doc", ws / "TOPIC_PLAN.md"))
            else:
                checks.append(_check_exists("problem_analysis_doc", ws / "PROBLEM_ANALYSIS.md"))

        elif st == "modeling":
            if is_stats:
                if "analysis" not in stages:
                    checks.append(_check_exists("topic_plan_doc", ws / "TOPIC_PLAN.md"))
                checks.append(_run_script_check("stats_coherence_plan", S / "stats_coherence_check.py", ["--stage", "plan"], ws, advisory=False, skip_codes=(2,)))
            else:
                if "analysis" not in stages:
                    checks.append(_check_exists("problem_analysis_doc", ws / "PROBLEM_ANALYSIS.md"))
                checks.append(_check_exists("modeling_report_doc", ws / "MODELING_REPORT.md"))
                if (ws / "CAPABILITY_CHECKLIST.json").is_file():
                    checks.append(_run_script_check("capability_check", S / "capability_check.py", [], ws, advisory=False, skip_codes=(2,)))
                if (ws / "MODELING_REPORT.md").is_file():
                    checks.append(_run_script_check("modeling_coverage_check", S / "modeling_coverage_check.py", [], ws, advisory=False, skip_codes=(2,)))
                    checks.append(_run_script_check("logic_audit_syntax", S / "logic_audit.py", ["--syntax-only"], ws, advisory=False, skip_codes=(2,)))
                    if (ws / "PROBLEM_FACTS.json").is_file():
                        checks.append(_run_script_check("facts_audit_modeling", S / "facts_audit.py", ["--stage", "modeling"], ws, advisory=False, skip_codes=(), warn_codes=(2,)))
            checks.append(_run_script_check("model_risk_probe", S / "model_risk_probe.py", ["."], ws, advisory=fast_mode, skip_codes=(2,)))
            checks.append(_run_script_check("math_sanity_check", S / "math_sanity_check.py", ["."], ws, advisory=False, skip_codes=(2,)))
            if triplets:
                checks.append(_run_script_check("figure_evidence_triplet", S / "figure_evidence_triplet_check.py", ["--root", ".", "--stage", "modeling"], ws, advisory=True, skip_codes=(2,)))

        elif st == "code":
            from . import delivery_code
            try:
                issues = delivery_code.source_policy(ws)
            except (OSError,ValueError) as exc:
                issues = [{"error":str(exc)}]
            checks.append({"name":"portable_code","status":"fail" if issues else "pass",
                           "reason":"请使用按文件执行的入口和同目录模块，避免与标准库 code 冲突。" if issues else "",
                           "issues":issues[:25]})
            checks.append(_check_exists("code_dir", ws / "code"))
            checks.append(_run_script_check("data_ingest_check", S / "data_ingest_check.py", ["--codedir", "code"], ws, advisory=False, skip_codes=(2,)))
            checks.append(_run_script_check("results_consistency_check", S / "results_consistency_check.py", ["--root", "."], ws, advisory=False, skip_codes=(2,)))
            if is_stats:
                checks.append(_run_script_check("stats_coherence_analysis", S / "stats_coherence_check.py", ["--stage", "analysis"], ws, advisory=False, skip_codes=(2,)))
            else:
                checks.append(_run_script_check("logic_audit", S / "logic_audit.py", ["--stage", "code"], ws, advisory=False, skip_codes=(2,)))
                checks.append(_run_script_check("cross_problem_check", S / "cross_problem_check.py", [], ws, advisory=False, skip_codes=(2,)))
                if (ws / "PROBLEM_FACTS.json").is_file():
                    checks.append(_run_script_check("facts_audit", S / "facts_audit.py", ["--stage", "code"], ws, advisory=False, skip_codes=(), warn_codes=(2,)))
                if (ws / "MODELING_REPORT.md").is_file():
                    checks.append(_run_script_check("claim_code_check", S / "claim_code_check.py", ["--modeling", "MODELING_REPORT.md", "--codedir", "code", "--strict"], ws, advisory=False, skip_codes=(2,)))
            checks.append(_run_script_check("baseline_arena_check", S / "baseline_arena_check.py", ["--root", "."], ws, advisory=fast_mode, skip_codes=(2,)))
            checks.append(_run_script_check("math_sanity_check", S / "math_sanity_check.py", [".", "--require-results"], ws, advisory=False, skip_codes=(2,)))
            checks.append(_run_script_check("code_package_check", S / "code_package_check.py", [], ws, advisory=True, skip_codes=(2,)))

        elif st == "figures":
            fig_dir = ws / "figures"
            checks.append(_check_exists("figures_dir", fig_dir))
            checks.append(_check_figure_variants(ws))
            checks.append(_check_planned_core_renders(ws))
            if fig_dir.is_dir():
                formal_stems = _list_formal_rendered_stems(fig_dir)
                checks.append({
                    "name": "rendered_figures_present",
                    "status": "pass" if formal_stems else "fail",
                    "count": len(formal_stems),
                    "stems": formal_stems,
                })
                checks.append(_run_script_check("figure_manifest", S / "figure_manifest.py", ["--root", "."], ws, advisory=False, skip_codes=(2,)))
                if triplets:
                    checks.append(_run_script_check("figure_evidence_triplet", S / "figure_evidence_triplet_check.py", ["--root", ".", "--stage", "figures"], ws, advisory=False, skip_codes=(2,)))
                checks.append(_run_script_check("figure_pdf_quality_check", S / "figure_pdf_quality_check.py", ["figures"], ws, advisory=False, skip_codes=(2,)))
                checks.append(_run_script_check("palette_audit", S / "palette_audit.py", ["--workspace", ".", "--fail-on", "any"], ws, advisory=True, skip_codes=(2,), warn_codes=(3,)))
                checks.append(_run_script_check("honesty_code_check", S / "honesty_code_check.py", ["."], ws, advisory=False, skip_codes=(2,)))
                checks.append(_run_script_check("figure_text_budget", S / "figure_text_budget.py", ["."], ws, advisory=False, skip_codes=(2,)))
                for df in sorted(fig_dir.glob("*.drawio"))[:12]:
                    kind = _infer_drawio_kind(df)
                    checks.append(_run_script_check(f"drawio_check:{df.name}", S / "drawio_check.py", [str(df), kind], ws, advisory=False, skip_codes=(2,)))
                if html_pdf_check.is_file():
                    for hf in sorted(fig_dir.glob("*.html"))[:12]:
                        pdf_pair = hf.with_suffix(".pdf")
                        if pdf_pair.is_file():
                            checks.append(_run_script_check(f"html_pdf_check:{pdf_pair.name}", html_pdf_check, [str(pdf_pair)], ws, advisory=False, skip_codes=(2,)))

        elif st == "writing":
            if not theory and "figures" not in stages:
                checks.append(_check_figure_variants(ws))
                checks.append(_check_planned_core_renders(ws))
            if mode == "docx" or ((ws / "paper" / "main.md").is_file() and not (ws / "paper" / "main.tex").is_file()):
                main_md = ws / "paper" / "main.md"
                checks.append(_check_exists("paper_main_md", main_md))
                if main_md.is_file():
                    checks.append(_run_script_check("docx_precheck", T / "docx_precheck.py", [str(main_md), "--json"], ws, advisory=False, skip_codes=()))
                    checks.append(_run_script_check("md_formula_wrap_check", S / "md_formula_wrap_check.py", [str(main_md)], ws, advisory=False, skip_codes=(2,)))
                    checks.append(_run_script_check("modeling_tex_policy", S / "modeling_tex_policy.py", ["check", "paper", "--source-format", "markdown"], ws, advisory=False, skip_codes=(2,)))
                    checks.append(_run_script_check("ai_tell_check", S / "ai_tell_check.py", ["--source-format", "markdown"], ws, advisory=False, skip_codes=(2,)))
                    checks.append(_check_bibliography(ws, "markdown"))
                    checks.append(_run_script_check("change_impact_audit", S / "change_impact_audit.py", ["consistency", "--root", "."], ws, advisory=False, skip_codes=(2,)))
                    checks.append(_run_script_check("claim_trace_check", S / "claim_trace_check.py", ["."], ws, advisory=fast_mode, skip_codes=(2,)))
                    checks.append(_run_script_check("abstract_emphasis_check", S / "abstract_emphasis_check.py", ["paper", "--source-format", "markdown"], ws, advisory=True, skip_codes=(2,)))
                    checks.append(_run_script_check("count_chapter_words", T / "count_chapter_words.py", ["--body", str(main_md)], ws, advisory=True, skip_codes=(2,)))
            else:
                main_tex = ws / "paper" / "main.tex"
                checks.append(_check_exists("paper_main_tex", main_tex))
                if main_tex.is_file():
                    checks.append(_run_script_check("modeling_tex_policy", S / "modeling_tex_policy.py", ["check", "paper", "--source-format", "latex"], ws, advisory=False, skip_codes=(2,)))
                    checks.append(_check_bibliography(ws, "latex"))
                    checks.append(_run_script_check("ai_tell_check", S / "ai_tell_check.py", ["--source-format", "latex"], ws, advisory=False, skip_codes=(2,)))
                    checks.append(_run_script_check("change_impact_audit", S / "change_impact_audit.py", ["consistency", "--root", "."], ws, advisory=False, skip_codes=(2,)))
                    checks.append(_run_script_check("claim_trace_check", S / "claim_trace_check.py", ["."], ws, advisory=fast_mode, skip_codes=(2,)))
                    checks.append(_run_script_check("latex_typography_check", S / "latex_typography_check.py", ["paper"], ws, advisory=True, skip_codes=(2,)))
                    checks.append(_run_script_check("abstract_emphasis_check", S / "abstract_emphasis_check.py", ["paper", "--source-format", "latex"], ws, advisory=True, skip_codes=(2,)))

        elif st == "compile":
            if not theory and "figures" not in stages and "writing" not in stages:
                checks.append(_check_figure_variants(ws))
                checks.append(_check_planned_core_renders(ws))
            if mode == "docx" or ((ws / "paper" / "main.md").is_file() and not (ws / "paper" / "main.tex").is_file()):
                main_docx = ws / "paper" / "main.docx"
                checks.append(_check_exists("paper_main_docx", main_docx))
                if main_docx.is_file():
                    checks.append(_check_docx_integrity(main_docx, ws / "paper" / "main.md"))
                    checks.append(_run_script_check("contest_preset_compliance", S / "contest_preset_compliance_check.py", [str(ws)], ws, advisory=False, skip_codes=(2,)))
            else:
                main_pdf = ws / "paper" / "main.pdf"
                checks.append(_check_exists("paper_main_pdf", main_pdf))
                if main_pdf.is_file():
                    checks.append(_run_script_check("contest_preset_compliance", S / "contest_preset_compliance_check.py", [str(ws)], ws, advisory=False, skip_codes=(2,)))
                    if preset.startswith("mcm"):
                        checks.append(_run_script_check("mcm_page_budget", S / "mcm_page_budget.py", [str(main_pdf), "--workspace", str(ws)], ws, advisory=False, skip_codes=(2,)))
                    checks.append(_run_script_check("pdf_page_density_check", S / "pdf_page_density_check.py", [str(main_pdf)], ws, advisory=True, skip_codes=(2,)))
                    checks.append(_run_script_check("venue_submission_check", T / "venue_submission_check.py", [str(ws), "--json"], ws, advisory=True, skip_codes=(2,)))
            checks.append(_run_script_check("change_impact_audit", S / "change_impact_audit.py", ["consistency", "--root", "."], ws, advisory=False, skip_codes=(2,)))
            checks.append(_run_script_check("claim_trace_check", S / "claim_trace_check.py", ["."], ws, advisory=fast_mode, skip_codes=(2,)))
            checks.append(_run_script_check("delivery_audit", S / "delivery_audit.py", [], ws, advisory=False, skip_codes=(2,)))
        else:
            raise ValueError(f"Unknown gate stage: {stage}. Valid: {', '.join(progress.STAGE_IDS)}, all")

    if set(stages).intersection(("analysis","modeling","code","writing","compile")):
        from . import parameter_contract as constants, evidence
        try:
            if choices.get("execution_rhythm")=="subproblem_co_research" and constants.sources(ws):
                checks.append(dict(name="original_problem_sources",status="pass"))
            if "analysis" not in stages or "modeling" in stages:
                checked=constants.check(ws,code=bool({"code","writing","compile"}.intersection(stages)))
                if checked:
                    checks.append(dict(name="parameter_contract",status="pass",**checked))
        except evidence._ERRORS as exc:
            checks.append(dict(name="parameter_contract",status="fail",error=str(exc)))

    if choices.get("simulation_mode") in ("official_live","local_surrogate") and {"writing","compile"}.intersection(stages):
        from . import simulation
        try:
            findings = simulation.scope_findings(ws,choices,compiled="compile" in stages)
        except (OSError, ValueError, RuntimeError, KeyError, TypeError, ImportError, zipfile.BadZipFile):
            findings = [{"code":"simulation_scope_unreadable"}]
        checks.append({"name":"simulation_scope", "status":"fail" if findings else "pass","findings":findings})

    # Older or stand-alone workspaces may lack a confirmed intake. Do not
    # let that bypass review of the files that will actually be delivered.
    if "compile" in stages and (not choices.get("confirmed") or "paper" not in choices.get("deliverables", ["paper"])):
        from . import paper_audit
        report = paper_audit.audit(ws)
        checks.append({"name": "compiled_manuscript", "status": "fail" if not report["ok"]
                       else "warn" if report["findings"] else "pass", **report})

    if choices.get("confirmed") and stage in ("modeling", "code", "writing", "compile", "all"):
        from . import research
        report = research.audit(ws, "compile" if stage == "all" else stage, spec=spec)
        if report["checks"] or report["findings"]:
            checks.append({"name": "research_integrity", "status": "fail" if not report["ok"]
                           else "warn" if report["findings"] else "pass", **report})

    if choices.get("confirmed") and stage in ("modeling", "code", "writing", "compile", "all"):
        from . import source_audit
        if source_audit.active(choices):
            from . import design
            try:
                report = design.assess(ws,spec,{"final":stage != "modeling"})
                passed = report["ok"] and report.get("frozen")
                checks.append(dict(name="registered_design",status="pass" if passed else "fail",
                                   findings=report["findings"], decisions=report["decisions"]))
            except (ValueError,OSError,TypeError,KeyError,AttributeError) as exc:
                checks.append(dict(name="registered_design",status="fail",error=str(exc)))
    if not theory and choices.get("confirmed") and stage in ("figures","writing","compile","all"):
        from . import figure_research
        rating = figure_research.check_workspace(ws)
        if rating["status"]=="skip":
            rating = dict(rating,status="skipped")
        checks.append(rating)
    hard_fails = [c for c in checks if c.get("status") == "fail"]
    warns = [c for c in checks if c.get("status") == "warn"]
    passes = [c for c in checks if c.get("status") == "pass"]
    skips = [c for c in checks if c.get("status") == "skipped"]

    next_actions = _compute_next_actions(ws, stage, checks, passed=(len(hard_fails) == 0))
    result = {
        "stage": stage,
        "workspace": str(ws),
        "output_mode": mode,
        "passed": len(hard_fails) == 0,
        "utils_migration": helper_report,
        "summary": {
            "pass": len(passes),
            "warn": len(warns),
            "fail": len(hard_fails),
            "skipped": len(skips),
            "total": len(checks),
        },
        "checks": checks,
        "next_actions": next_actions,
    }
    try:
        progress.record_gate_result(ws, result)
    except Exception:
        pass
    return result

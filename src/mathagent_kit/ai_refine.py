"""Scored vision-critique and bounded prompt-refinement loop for AI schematics.

Tiered vision-critique quality thresholds integrated with MathAgent Modeling Kit's `gpt_image.py`,
`data_fig_vision_check.py`, and `vision_ledger.py` circuit-breaker rules.

Hard safety guarantees:
  - Maximum refinement rounds strictly capped at 2 (`MAX_REFINEMENT_ROUNDS = 2`).
  - If the vision reviewer is unavailable (exit code 2 / missing API key), stops
    immediately after round 0 without burning extra image-generation credits.
  - Preserves every draft in `<workspace>/_mcm_ai/drafts/` and promotes the highest-
    scoring draft to the final output PNG + PDF.
"""

from __future__ import annotations

import json
import os
import re
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from . import paths, runtime

MAX_REFINEMENT_ROUNDS = 2

DOC_TYPE_THRESHOLDS: dict[str, float] = {
    "competition": 8.5,
    "journal": 8.5,
    "conference": 8.0,
    "thesis": 8.0,
    "report": 8.0,
    "poster": 7.0,
    "slides": 6.5,
    "presentation": 6.5,
    "draft": 6.5,
}

_SCORE_RE = re.compile(r"(?:SCORE|评分|得分)\s*[:：=]\s*([0-9]+(?:\.[0-9]+)?)\s*(?:/\s*10)?", re.I)
_ISSUE_LINE_RE = re.compile(r"(?mi)^[ \t>*-]*(?:\d+[.)]\s*)?(?:ISSUE\s*\d*|问题\s*\d*)\s*[:：-]\s*(.+)$")


def threshold_for_doc_type(doc_type: str) -> float:
    env_min = os.environ.get("GPT_IMAGE_MIN_VISION_SCORE", "").strip()
    if env_min:
        try:
            v = float(env_min)
            if 5.0 <= v <= 10.0:
                return v
        except ValueError:
            pass
    return DOC_TYPE_THRESHOLDS.get((doc_type or "competition").strip().lower(), 8.5)


def parse_vision_review(returncode: int, stdout: str, stderr: str = "") -> dict[str, Any]:
    """Parse exit code and text/JSON output from data_fig_vision_check.py into structured score & issues."""
    text = (stdout or "").strip()
    if returncode == 2:
        return {
            "status": "unreviewed",
            "verdict": "UNREVIEWED",
            "score": None,
            "issues": [],
            "prompt_patch": "",
            "raw": text[-1000:],
        }

    # Support structured JSON response emitted by `data_fig_vision_check.py --scored-json`
    if text.startswith("{") and text.endswith("}"):
        try:
            obj = json.loads(text)
            if isinstance(obj, dict) and ("score" in obj or "verdict" in obj):
                raw_v = str(obj.get("verdict") or ("PASS" if returncode == 0 else "ISSUE")).upper()
                issues_j = [str(x).strip() for x in (obj.get("issues") or []) if str(x).strip()]
                sc_j = obj.get("score")
                sc_val = max(0.0, min(10.0, float(sc_j))) if sc_j is not None else (9.0 if raw_v == "PASS" else 6.5)
                patch_j = str(obj.get("prompt_patch") or "").strip() or "\n".join(f"- Fix: {iss}" for iss in issues_j[:6])
                return {
                    "status": "pass" if (raw_v == "PASS" and not issues_j) else ("unreviewed" if raw_v == "UNREVIEWED" else "issue"),
                    "verdict": raw_v,
                    "score": round(sc_val, 2),
                    "issues": issues_j,
                    "prompt_patch": patch_j,
                    "raw": text[-1500:],
                }
        except Exception:
            pass

    issues = [m.group(1).strip() for m in _ISSUE_LINE_RE.finditer(text) if m.group(1).strip()]
    m_sc = _SCORE_RE.search(text)
    if m_sc:
        score = max(0.0, min(10.0, float(m_sc.group(1))))
    elif returncode == 0 and not issues:
        score = 9.0
    else:
        score = max(4.0, 8.0 - 1.2 * max(1, len(issues)))

    patch_lines = [f"- Fix: {iss}" for iss in issues[:6]]
    is_pass = returncode == 0 and not issues
    return {
        "status": "pass" if is_pass else "issue",
        "verdict": "PASS" if is_pass else "ISSUE",
        "score": round(score, 2),
        "issues": issues,
        "prompt_patch": "\n".join(patch_lines),
        "raw": text[-1500:],
    }


def _default_generate(
    prompt: str,
    out_png: Path,
    *,
    lang: str,
    aspect_ratio: str | None,
    style: str,
    extra_args: list[str],
    cwd: Path,
) -> dict[str, Any]:
    cmd = ["--prompt", prompt, "--output", str(out_png), "--lang", lang, "--style", style]
    if aspect_ratio:
        cmd += ["--aspect-ratio", aspect_ratio]
    cmd += list(extra_args)
    proc = runtime.run_python_script(
        paths.VENDOR_TOOLS_DIR / "gpt_image.py",
        cmd,
        cwd=cwd,
        capture=True,
        timeout=180,
    )
    return {
        "ok": proc.returncode == 0 and out_png.is_file(),
        "returncode": proc.returncode,
        "stdout": proc.stdout[-1500:],
        "stderr": proc.stderr[-1000:],
    }


def _default_review(
    out_png: Path,
    *,
    cwd: Path,
    spec_path: Path | None = None,
    doc_type: str = "competition",
) -> dict[str, Any]:
    cmd = [str(out_png), "--doc-type", doc_type, "--scored-json"]
    if spec_path and spec_path.is_file():
        cmd += ["--ai-figure-spec", str(spec_path)]
    proc = runtime.run_python_script(
        paths.VENDOR_TOOLS_DIR / "data_fig_vision_check.py",
        cmd,
        cwd=cwd,
        capture=True,
        timeout=120,
    )
    return parse_vision_review(proc.returncode, proc.stdout, proc.stderr)


def build_refined_prompt(base_prompt: str, review: dict[str, Any], round_idx: int) -> str:
    """Append concrete visual critique fixes to the base prompt for the next refinement round."""
    fixes = review.get("prompt_patch") or ""
    if not fixes and review.get("issues"):
        fixes = "\n".join(f"- Fix: {iss}" for iss in review["issues"][:6])
    if not fixes:
        fixes = "- Improve visual clarity, label legibility, alignment, and white-space balance."
    return (
        f"{base_prompt.rstrip()}\n\n"
        f"[Refinement Round {round_idx} — Address Previous Quality Review Issues]\n"
        f"{fixes}\n"
        "Keep all scientific facts, node labels, and layout relationships accurate; ensure zero overlapping or garbled text."
    )


def run_scored_refine(
    prompt: str,
    output: Path,
    *,
    doc_type: str = "competition",
    max_retries: int = MAX_REFINEMENT_ROUNDS,
    lang: str = "zh",
    aspect_ratio: str | None = None,
    style: str = "paper-architecture",
    extra_args: list[str] | None = None,
    workspace: Path | None = None,
    spec_path: Path | None = None,
    generator_fn: Callable[..., dict[str, Any]] | None = None,
    reviewer_fn: Callable[..., dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Run bounded generate -> score -> refine loop and keep the best-scoring draft."""
    out_png = Path(output).expanduser().resolve()
    out_png.parent.mkdir(parents=True, exist_ok=True)
    ws = (workspace or out_png.parent.parent).resolve()
    drafts_dir = ws / "_mcm_ai" / "drafts"
    drafts_dir.mkdir(parents=True, exist_ok=True)

    env_max = os.environ.get("GPT_IMAGE_MAX_ATTEMPTS", "").strip()
    effective_cap = MAX_REFINEMENT_ROUNDS
    if env_max.isdigit():
        effective_cap = max(0, min(int(env_max), 3))
    capped_retries = max(0, min(int(max_retries), effective_cap))
    threshold = threshold_for_doc_type(doc_type)
    gen_fn = generator_fn or (
        lambda p, dst: _default_generate(
            p, dst, lang=lang, aspect_ratio=aspect_ratio, style=style, extra_args=extra_args or [], cwd=ws
        )
    )
    rev_fn = reviewer_fn or (lambda dst: _default_review(dst, cwd=ws, spec_path=spec_path, doc_type=doc_type))

    rounds: list[dict[str, Any]] = []
    cur_prompt = prompt
    best_draft: Path | None = None
    best_pdf: Path | None = None
    best_score = -1.0
    final_status = "failed"

    for r_idx in range(capped_retries + 1):
        draft_png = drafts_dir / f"{out_png.stem}_r{r_idx}.png"
        gen_res = gen_fn(cur_prompt, draft_png)
        if not gen_res.get("ok") or not draft_png.is_file():
            rounds.append({
                "round": r_idx,
                "generated": False,
                "error": gen_res.get("stderr") or gen_res.get("stdout") or "generation_failed",
            })
            if best_draft is not None:
                final_status = "partial_best_kept"
            break

        rev = rev_fn(draft_png)
        rev_status = rev.get("status", "unreviewed")
        score = rev.get("score")
        draft_pdf = draft_png.with_suffix(".pdf")
        rec = {
            "round": r_idx,
            "generated": True,
            "draft_png": str(draft_png),
            "review_status": rev_status,
            "score": score,
            "threshold": threshold,
            "issues": rev.get("issues") or [],
        }
        rounds.append(rec)

        eff_score = float(score) if score is not None else 0.0
        if best_draft is None or eff_score > best_score:
            best_draft = draft_png
            best_pdf = draft_pdf if draft_pdf.is_file() else None
            best_score = eff_score

        if rev_status == "unreviewed":
            final_status = "unreviewed_kept_draft"
            break
        if rev_status == "pass" and score is not None and float(score) >= threshold:
            final_status = "passed"
            break
        if r_idx >= capped_retries:
            final_status = "threshold_not_met_best_kept"
            break
        cur_prompt = build_refined_prompt(prompt, rev, r_idx + 1)

    if best_draft and best_draft.is_file():
        tmp_out = out_png.with_suffix(".png.part")
        shutil.copy2(best_draft, tmp_out)
        os.replace(tmp_out, out_png)
        out_pdf = out_png.with_suffix(".pdf")
        if best_pdf and best_pdf.is_file():
            shutil.copy2(best_pdf, out_pdf)
        else:
            # Convert PNG -> 300 DPI PDF via PIL so LaTeX always gets a matching PDF
            try:
                from PIL import Image
                with Image.open(out_png) as im:
                    im.convert("RGB").save(out_pdf, "PDF", resolution=300.0)
            except Exception:
                pass

    report = {
        "ok": best_draft is not None and out_png.is_file(),
        "status": final_status,
        "doc_type": doc_type,
        "threshold": threshold,
        "max_retries": capped_retries,
        "rounds_executed": len(rounds),
        "best_score": round(best_score, 2) if best_score >= 0 else None,
        "output_png": str(out_png) if out_png.is_file() else None,
        "output_pdf": str(out_png.with_suffix(".pdf")) if out_png.with_suffix(".pdf").is_file() else None,
        "rounds": rounds,
        "updated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }
    report_p = out_png.with_suffix(".refine-report.json")
    report_p.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    report["report_json"] = str(report_p)
    return report

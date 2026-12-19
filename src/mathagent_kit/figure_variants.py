"""Local explicit multi-variant figure listing, validation, and promotion.

Supports user-confirmed, per-target chart-type comparison under
`figures/_variants/<figure_name>/1.<ext>, 2.<ext>, ...` with distinct type labels
declared in `figures/_variants/<figure_name>/meta.json`, e.g.::

    {"1": {"label": "折线图"}, "2": {"label": "热力图"}}

Design invariants:
- No extra figure pool, no server/URLs, no binary or 1-5 cap (any positive integer count).
- Only confirmed figures with variants > 1 are authorized. Legacy projects
  may instead declare a shared count plus explicit variant_targets.
- One logical chart per positive integer variant index regardless of how many file
  formats (e.g. `.pdf` + `.png`) belong to that index.
- Atomic promotion to `figures/<figure_name>.*` with reliable SHA-256 selection records,
  stale-version detection, stale mixed-format cleanup on choice switch, and strict
  preservation of unrelated user artifacts.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from . import intake, progress, visual

RENDERED_EXTS: tuple[str, ...] = (".pdf", ".png", ".svg", ".webp", ".jpg", ".jpeg")
VARIANT_EXTS: tuple[str, ...] = (
    ".pdf",
    ".png",
    ".svg",
    ".webp",
    ".jpg",
    ".jpeg",
    ".html",
    ".pptx",
    ".drawio",
    ".tex",
)
_SAFE_FIG_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,119}$")
_POS_INT_RE = re.compile(r"^[1-9][0-9]*$")
_ALLOWED_META_TOP_KEYS = frozenset({"schema_version", "figure", "description", "notes"})

LEDGER_REL = Path(".mh") / "figure_variants.json"
SPEC_REL = Path(".mh") / "writing_spec.json"


def _now_utc_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def is_valid_figure_stem(name: Any) -> bool:
    """Return True iff `name` is a safe, suffix-free figure stem (e.g. 'fig_q1_result')."""
    if not isinstance(name, str):
        return False
    if name != name.strip() or not name:
        return False
    return bool(_SAFE_FIG_NAME_RE.fullmatch(name))


def _parse_choice(choice: Any) -> tuple[int | None, str | None]:
    if isinstance(choice, bool) or choice is None:
        return None, f"Choice must be a positive integer index (1..N), got {choice!r}"
    if isinstance(choice, int):
        if choice < 1:
            return None, f"Choice must be >= 1, got {choice!r}"
        return choice, None
    if isinstance(choice, str):
        s = choice.strip()
        if not _POS_INT_RE.fullmatch(s):
            return None, f"Choice must be a canonical positive integer index (e.g. 1, 2, 3), got {choice!r}"
        try:
            return int(s), None
        except ValueError:
            return None, "Choice is too large to parse as an integer."
    return None, f"Choice must be a positive integer index (1..N), got {choice!r}"


def _load_ledger(ws: Path) -> dict[str, Any]:
    fp = ws / LEDGER_REL
    if fp.is_file():
        try:
            data = json.loads(fp.read_text(encoding="utf-8"))
            if isinstance(data, dict) and isinstance(data.get("selections"), dict):
                return data
        except Exception:
            pass
    return {"schema_version": 1, "selections": {}}


def _save_ledger(ws: Path, data: dict[str, Any]) -> Path:
    fp = ws / LEDGER_REL
    fp.parent.mkdir(parents=True, exist_ok=True)
    tmp = fp.with_suffix(f".json.{os.getpid()}.tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, fp)
    return fp


def _is_within(child: Path, parent: Path) -> bool:
    try:
        child.resolve().relative_to(parent.resolve())
        return True
    except ValueError:
        return False


def load_variant_config(ws: Path | str) -> dict[str, Any]:
    """Read and validate figure variant authorization from `.mh/writing_spec.json`."""
    ws = Path(ws).resolve()
    spec_path = ws / SPEC_REL
    if not spec_path.is_file():
        return {
            "spec_exists": False,
            "confirmed": False,
            "opt_in": False,
            "figure_variants": 1,
            "variant_targets": [],
            "figure_types": ["auto"],
            "config_errors": [],
        }

    try:
        spec = json.loads(spec_path.read_text(encoding="utf-8"))
    except Exception as exc:
        return {
            "spec_exists": True,
            "confirmed": False,
            "opt_in": False,
            "figure_variants": 1,
            "variant_targets": [],
            "figure_types": ["auto"],
            "config_errors": [f"Invalid JSON in .mh/writing_spec.json: {exc}"],
        }

    if not isinstance(spec, dict):
        return {
            "spec_exists": True,
            "confirmed": False,
            "opt_in": False,
            "figure_variants": 1,
            "variant_targets": [],
            "figure_types": ["auto"],
            "config_errors": [".mh/writing_spec.json must be a JSON object"],
        }

    # Only the confirmed questionnaire can authorize extra renders. The
    # top-level copies are for legacy readers, never a source of consent.
    answers = spec.get("intake")
    if not isinstance(answers, dict):
        answers = {}
    confirmed = answers.get("confirmed") is True
    raw_count = answers.get("figure_variants", 1)
    raw_targets = answers.get("variant_targets", [])
    raw_types = answers.get("figure_types", ["auto"])

    config_errors: list[str] = []

    if isinstance(raw_count, bool) or not isinstance(raw_count, int) or raw_count < 1:
        config_errors.append(
            f"figure_variants must be a positive integer (>= 1), got {raw_count!r}"
        )
        fig_variants = 1
    else:
        fig_variants = raw_count

    targets, target_error = intake.normalize_variant_targets(raw_targets)
    fig_types, type_error = intake.normalize_figure_types(raw_types, fig_variants)
    if target_error:
        config_errors.append(target_error)
    if type_error:
        config_errors.append(type_error)
    targets = targets or []
    fig_types = fig_types or ["auto"]

    if fig_variants > 1 and not targets:
        config_errors.append("variant_targets must be non-empty when figure_variants > 1")
    if fig_variants == 1 and targets:
        config_errors.append("variant_targets must be empty when figure_variants == 1")

    figures = {}
    try:
        figures = visual.validate_figure_plan(answers)
    except ValueError as exc:
        config_errors.append(str(exc))
    if figures:
        targets = [key for key, item in figures.items() if item["variants"] > 1]
    opt_in = bool(confirmed and targets and not config_errors)
    return {
        "spec_exists": True,
        "confirmed": confirmed,
        "opt_in": opt_in,
        "figure_variants": fig_variants,
        "figures": figures,
        "variant_targets": targets,
        "figure_types": fig_types,
        "config_errors": config_errors,
    }


def _inspect_group(
    ws: Path,
    fig_name: str,
    gdir: Path,
    *,
    authorized: bool,
    expected_count: int,
    expected_types: list[str],
    selection_rec: dict[str, Any] | None,
    unconfirmed_reason: str = "",
    figure_plan: dict | None = None,
) -> dict[str, Any]:
    errors: list[str] = []
    variants_out: list[dict[str, Any]] = []
    variants_by_idx: dict[int, dict[str, Path]] = {}
    meta_labels: dict[int, tuple[str, str]] = {}

    if not authorized:
        if unconfirmed_reason:
            errors.append(unconfirmed_reason)
        else:
            errors.append(f"Unauthorized variant group '{fig_name}' (not in confirmed variant_targets)")

    exists = gdir.exists() and gdir.is_dir()
    if not exists:
        if authorized:
            errors.append(f"Missing variant directory: figures/_variants/{fig_name}/")
        return {
            "figure": fig_name,
            "authorized": authorized,
            "exists": False,
            "expected_count": expected_count,
            "variant_count": 0,
            "valid": False,
            "errors": errors,
            "variants": [],
            "selected": None,
            "recorded_choice": (selection_rec or {}).get("choice"),
            "selected_label": None,
            "selected_at": (selection_rec or {}).get("selected_at"),
            "selection_stale": bool(selection_rec),
            "selection_issues": ["Variant directory missing"] if selection_rec else [],
            "promoted_files": list((selection_rec or {}).get("promoted_files") or []),
            "status": "missing" if authorized else "unauthorized",
        }

    # Guard against symlink escape on the group directory itself
    variants_root = ws / "figures" / "_variants"
    if (gdir.is_symlink() or variants_root.is_symlink() or (ws / "figures").is_symlink()
            or not _is_within(gdir, variants_root) or not _is_within(gdir, ws)):
        errors.append(f"Malformed/unsafe variant directory path: figures/_variants/{fig_name}")
        return {
            "figure": fig_name,
            "authorized": authorized,
            "exists": True,
            "expected_count": expected_count,
            "variant_count": 0,
            "valid": False,
            "errors": errors,
            "variants": [],
            "selected": None,
            "recorded_choice": (selection_rec or {}).get("choice"),
            "selected_label": None,
            "selected_at": (selection_rec or {}).get("selected_at"),
            "selection_stale": bool(selection_rec),
            "selection_issues": ["Unsafe variant directory path"] if selection_rec else [],
            "promoted_files": [],
            "status": "invalid" if authorized else "unauthorized",
        }

    # Scan files inside figures/_variants/<fig_name>/
    for entry in sorted(gdir.iterdir(), key=lambda p: p.name):
        if entry.name.startswith("."):
            errors.append(f"Unexpected hidden entry in figures/_variants/{fig_name}/: {entry.name}")
            continue
        if entry.is_symlink() or not _is_within(entry, gdir):
            errors.append(f"Unsafe symlink or path escape in figures/_variants/{fig_name}/: {entry.name}")
            continue
        if entry.is_dir():
            errors.append(f"Unexpected subdirectory in figures/_variants/{fig_name}/: {entry.name}")
            continue
        if entry.name == "meta.json":
            continue
        ext = entry.suffix.lower()
        stem = entry.stem
        if ext not in VARIANT_EXTS or not _POS_INT_RE.fullmatch(stem):
            errors.append(
                f"Malformed variant filename in figures/_variants/{fig_name}/: '{entry.name}' "
                "(expected '<positive_int>.<ext>' such as '1.png', '2.pdf')"
            )
            continue
        try:
            size = entry.stat().st_size
        except OSError as exc:
            errors.append(f"Cannot read variant file '{entry.name}': {exc}")
            continue
        if size <= 0:
            errors.append(f"Empty variant file (0 bytes): figures/_variants/{fig_name}/{entry.name}")
            continue
        idx = int(stem)
        ext_key = ext.lstrip(".")
        variants_by_idx.setdefault(idx, {})[ext_key] = entry

    # Parse and validate meta.json
    meta_path = gdir / "meta.json"
    meta_raw: dict[str, Any] | None = None
    if not meta_path.is_file():
        errors.append(f"Missing meta.json in figures/_variants/{fig_name}/")
    elif meta_path.is_symlink() or not _is_within(meta_path, gdir):
        errors.append(f"Unsafe meta.json symlink in figures/_variants/{fig_name}/")
    else:
        try:
            parsed = json.loads(meta_path.read_text(encoding="utf-8"))
            if not isinstance(parsed, dict):
                errors.append(f"meta.json in figures/_variants/{fig_name}/ must be a JSON object")
            else:
                meta_raw = parsed
        except Exception as exc:
            errors.append(f"Invalid JSON in figures/_variants/{fig_name}/meta.json: {exc}")

    bad_meta_indices: set[int] = set()
    if meta_raw is not None:
        if "figure" in meta_raw and meta_raw["figure"] != fig_name:
            errors.append(f"meta.json does not belong to '{fig_name}'")
        for k, v in meta_raw.items():
            if k in _ALLOWED_META_TOP_KEYS and not isinstance(v, dict):
                continue
            if not isinstance(k, str) or not _POS_INT_RE.fullmatch(k):
                errors.append(
                    f"Malformed key {k!r} in figures/_variants/{fig_name}/meta.json "
                    "(expected canonical positive integer strings '1', '2', ...)"
                )
                continue
            try:
                idx = int(k)
            except ValueError:
                errors.append(f"Unparseable variant index in figures/_variants/{fig_name}/meta.json")
                continue
            if not isinstance(v, dict):
                errors.append(f"meta.json entry '{k}' must be an object with a non-empty 'label' field")
                bad_meta_indices.add(idx)
                continue
            lbl = v.get("label")
            if not isinstance(lbl, str) or not lbl.strip():
                errors.append(f"Missing or empty 'label' for variant {idx} in figures/_variants/{fig_name}/meta.json")
                bad_meta_indices.add(idx)
                continue
            note = v.get("note", "")
            note_str = note.strip() if isinstance(note, str) else ""
            meta_labels[idx] = (lbl.strip(), note_str)

    # Validate logical variant indices & count
    found_indices = sorted(variants_by_idx.keys())
    if authorized and expected_count > 1:
        if len(found_indices) != expected_count:
            errors.append(
                f"Wrong variant count for '{fig_name}': expected {expected_count} logical variant(s), "
                f"found {len(found_indices)} ({found_indices})"
            )
        elif found_indices[-1] != expected_count:
            # The indices are unique positive integers. Only enumerate missing
            # entries once the requested and observed counts match.
            missing_idx = [i for i in range(1, len(found_indices) + 1) if i not in variants_by_idx]
            extra_idx = [i for i in found_indices if i > expected_count]
            errors.append(
                f"Non-contiguous variant indices for '{fig_name}': expected 1..{expected_count}, "
                f"missing={missing_idx}, unexpected={extra_idx}"
            )
        # Check for extra meta keys not matching expected indices
        extra_meta = sorted(i for i in meta_labels if i > expected_count)
        if extra_meta:
            errors.append(
                f"meta.json for '{fig_name}' contains unexpected variant index key(s): {extra_meta}"
            )
    else:
        extra_meta = sorted(i for i in meta_labels if i not in variants_by_idx)
        if extra_meta:
            errors.append(f"meta.json for '{fig_name}' references missing variant file index(es): {extra_meta}")

    # Validate each logical variant has at least one rendered format, a label, and distinct chart type
    seen_labels: dict[str, tuple[int, str]] = {}
    for idx in found_indices:
        ext_map = variants_by_idx[idx]
        rendered_fmts = [e for e in ext_map if f".{e}" in RENDERED_EXTS]
        if not rendered_fmts:
            errors.append(
                f"Variant {idx} of '{fig_name}' has no rendered image/vector file "
                f"(found formats: {sorted(ext_map.keys())})"
            )
        label_info = meta_labels.get(idx)
        if label_info is None:
            if meta_raw is not None and idx not in bad_meta_indices:
                errors.append(f"Missing label in meta.json for variant {idx} of '{fig_name}'")
            lbl_str, note_str = "", ""
        else:
            lbl_str, note_str = label_info
            norm = intake.figure_type_key(lbl_str)
            if norm in seen_labels:
                prev_idx, prev_lbl = seen_labels[norm]
                errors.append(
                    f"Duplicate chart type label '{lbl_str}' for variant {idx} of '{fig_name}' "
                    f"(conflicts with variant {prev_idx}: '{prev_lbl}')"
                )
            else:
                seen_labels[norm] = (idx, lbl_str)

        rel_files = {
            ext_k: fp.relative_to(ws).as_posix()
            for ext_k, fp in sorted(ext_map.items())
        }
        variants_out.append({
            "index": idx,
            "label": lbl_str,
            "note": note_str,
            "files": rel_files,
            "formats": sorted(rel_files.keys()),
        })

    if authorized and expected_types != ["auto"]:
        requested = {intake.figure_type_key(t) for t in expected_types}
        if seen_labels.keys() != requested:
            errors.append(
                f"Chart labels for '{fig_name}' do not match confirmed figure_types. "
                f"Expected {expected_types}, found {[label for _, label in seen_labels.values()]}."
            )
    valid = authorized and len(errors) == 0

    # Validate selection state & detect stale versions or lingering mixed-format files
    recorded_choice: int | None = None
    selected_at: str | None = None
    recorded_promoted: list[str] = []
    selection_issues: list[str] = []
    selection_stale = False
    effective_selected: int | None = None
    selected_label: str | None = None

    if isinstance(selection_rec, dict) and selection_rec.get("choice") is not None:
        if (selection_rec.get("figure_plan") or {}) != (figure_plan or {}):
            selection_stale = True
            selection_issues.append(f"Confirmed chart plan changed for '{fig_name}'")
        parsed_c, parse_err = _parse_choice(selection_rec.get("choice"))
        selected_at = selection_rec.get("selected_at") if isinstance(selection_rec.get("selected_at"), str) else None
        recorded_promoted = [
            str(p) for p in (selection_rec.get("promoted_files") or selection_rec.get("copied") or [])
            if isinstance(p, str)
        ]
        if parse_err or parsed_c is None:
            selection_stale = True
            selection_issues.append(f"Corrupt selection record choice: {selection_rec.get('choice')!r}")
        else:
            recorded_choice = parsed_c
            if recorded_choice not in variants_by_idx:
                selection_stale = True
                selection_issues.append(
                    f"Recorded choice {recorded_choice} no longer exists in figures/_variants/{fig_name}/"
                )
            else:
                fig_dir = ws / "figures"
                chosen_map = variants_by_idx[recorded_choice]
                if (selection_rec.get("label") is not None and
                        selection_rec["label"] != meta_labels.get(recorded_choice, (None,))[0]):
                    selection_stale = True
                    selection_issues.append(f"Selected chart label changed for '{fig_name}'")
                expected_promoted_rels: set[str] = set()
                for ext_k, src_p in sorted(chosen_map.items()):
                    dst_p = fig_dir / f"{fig_name}.{ext_k}"
                    rel_dst = dst_p.relative_to(ws).as_posix()
                    expected_promoted_rels.add(rel_dst)
                    if not dst_p.is_file():
                        selection_stale = True
                        selection_issues.append(f"Promoted file missing: {rel_dst}")
                    else:
                        try:
                            digest = _sha256_file(src_p)
                            recorded = selection_rec.get("sha256")
                            if (isinstance(recorded, dict) and recorded.get(ext_k) != digest):
                                selection_stale = True
                                selection_issues.append(f"Selected variant changed since approval: {rel_dst}")
                            if _sha256_file(dst_p) != digest:
                                selection_stale = True
                                selection_issues.append(
                                    f"Promoted file '{rel_dst}' is stale (differs from variant {recorded_choice})"
                                )
                        except OSError as exc:
                            selection_stale = True
                            selection_issues.append(f"Unable to verify '{rel_dst}': {exc}")

                # Detect lingering stale files from prior choices or non-chosen variants
                other_hashes: dict[str, set[str]] = {}
                for other_idx, other_map in variants_by_idx.items():
                    if other_idx == recorded_choice:
                        continue
                    for ext_k, other_p in other_map.items():
                        try:
                            other_hashes.setdefault(ext_k, set()).add(_sha256_file(other_p))
                        except OSError:
                            pass

                checked_rels: set[str] = set()
                for prev_rel in recorded_promoted:
                    if prev_rel in expected_promoted_rels or prev_rel in checked_rels:
                        continue
                    checked_rels.add(prev_rel)
                    prev_p = ws / prev_rel
                    if prev_p.is_file():
                        selection_stale = True
                        selection_issues.append(f"Stale promoted file from prior choice still present: {prev_rel}")

                for ext in VARIANT_EXTS:
                    ext_k = ext.lstrip(".")
                    sib_p = fig_dir / f"{fig_name}{ext}"
                    rel_sib = sib_p.relative_to(ws).as_posix()
                    if rel_sib in expected_promoted_rels or rel_sib in checked_rels or not sib_p.is_file():
                        continue
                    if ext_k in other_hashes:
                        try:
                            if _sha256_file(sib_p) in other_hashes[ext_k]:
                                selection_stale = True
                                selection_issues.append(
                                    f"Stale mixed-format file matching another variant present: {rel_sib}"
                                )
                        except OSError:
                            pass

                if not selection_stale and valid:
                    effective_selected = recorded_choice
                    selected_label = meta_labels.get(recorded_choice, ("", ""))[0] or None

    if not authorized:
        status = "unauthorized"
    elif not valid:
        status = "invalid"
    elif effective_selected is not None:
        status = "selected"
    elif selection_stale:
        status = "stale"
    else:
        status = "pending"

    return {
        "figure": fig_name,
        "authorized": authorized,
        "exists": True,
        "expected_count": expected_count,
        "variant_count": len(variants_out),
        "valid": valid,
        "errors": errors,
        "variants": variants_out,
        "selected": effective_selected,
        "recorded_choice": recorded_choice,
        "selected_label": selected_label,
        "selected_at": selected_at,
        "selection_stale": selection_stale,
        "selection_issues": selection_issues,
        "promoted_files": sorted(
            f"figures/{fig_name}.{ext_k}" for ext_k in variants_by_idx.get(effective_selected, {})
        ) if effective_selected is not None else recorded_promoted,
        "status": status,
    }


def list_variants(ws: Path | str) -> dict[str, Any]:
    """List and validate multi-variant figure candidates under `figures/_variants/`."""
    ws = Path(ws).resolve()
    cfg = load_variant_config(ws)
    ledger = _load_ledger(ws)
    selections: dict[str, Any] = ledger.get("selections") or {}

    variants_root = ws / "figures" / "_variants"
    malformed_entries: list[str] = []
    discovered_dirs: dict[str, Path] = {}

    if variants_root.exists():
        if variants_root.is_symlink() or not variants_root.is_dir():
            malformed_entries.append("figures/_variants must be a regular directory")
        else:
            for entry in sorted(variants_root.iterdir(), key=lambda p: p.name):
                if entry.is_symlink() or not _is_within(entry, variants_root):
                    malformed_entries.append(f"Unsafe entry under figures/_variants/: {entry.name}")
                    continue
                if not entry.is_dir():
                    malformed_entries.append(f"Unexpected file directly under figures/_variants/: {entry.name}")
                    continue
                if not is_valid_figure_stem(entry.name):
                    malformed_entries.append(
                        f"Malformed figure variant directory name: figures/_variants/{entry.name}/ "
                        "(must be a suffix-free stem e.g. 'fig_q1_result')"
                    )
                    continue
                discovered_dirs[entry.name] = entry

    authorized_targets = cfg["variant_targets"] if cfg["opt_in"] else []
    authorized_set = set(authorized_targets)
    all_names = list(authorized_targets) + sorted(n for n in discovered_dirs if n not in authorized_set)

    unconfirmed_reason = ""
    if not cfg["spec_exists"]:
        unconfirmed_reason = "No confirmed workspace intake (.mh/writing_spec.json missing); figure variants are not enabled"
    elif not cfg["confirmed"]:
        unconfirmed_reason = "Workspace intake is not confirmed (confirmed != true); figure variants are not enabled"
    elif not cfg["opt_in"]:
        unconfirmed_reason = "Figure variant comparison is not opted in (figure_variants == 1)"

    groups: list[dict[str, Any]] = []
    for name in all_names:
        gdir = discovered_dirs.get(name, variants_root / name)
        is_auth = name in authorized_set
        rules = cfg.get("figures", {}).get(name, {})
        grp = _inspect_group(
            ws,
            name,
            gdir,
            authorized=is_auth,
            expected_count=rules.get("variants", cfg["figure_variants"]) if is_auth else 0,
            expected_types=rules.get("types", cfg["figure_types"]),
            selection_rec=selections.get(name),
            figure_plan=rules,
            unconfirmed_reason="" if is_auth else (unconfirmed_reason if not cfg["opt_in"] else ""),
        )
        grp["expected_types"] = rules.get("types", cfg["figure_types"]) if is_auth else []
        groups.append(grp)

    unauthorized_groups = [g["figure"] for g in groups if not g["authorized"]]
    missing_targets = [g["figure"] for g in groups if g["authorized"] and not g["exists"]]
    pending_figures = [g["figure"] for g in groups if g["authorized"] and g["selected"] is None]
    stale_figures = [g["figure"] for g in groups if g["authorized"] and g["selection_stale"]]
    selected_count = sum(1 for g in groups if g["authorized"] and g["selected"] is not None)
    valid_count = sum(1 for g in groups if g["valid"])

    issues: list[str] = list(cfg["config_errors"]) + list(malformed_entries)
    for g in groups:
        issues.extend(g["errors"])
        if g["authorized"] and g["selection_stale"]:
            issues.extend(g["selection_issues"])

    return {
        "ok": True,
        "workspace": str(ws),
        "opt_in": cfg["opt_in"],
        "confirmed": cfg["confirmed"],
        "figure_variants": cfg["figure_variants"],
        "figures": cfg.get("figures", {}),
        "variants_by_target": {g["figure"]: g["expected_count"] for g in groups if g["authorized"]},
        "variant_targets": cfg["variant_targets"],
        "figure_types": cfg["figure_types"],
        "config_errors": cfg["config_errors"],
        "count": len(groups),
        "valid_count": valid_count,
        "selected_count": selected_count,
        "pending_count": len(pending_figures),
        "pending_figures": pending_figures,
        "stale_figures": stale_figures,
        "unauthorized_groups": unauthorized_groups,
        "missing_targets": missing_targets,
        "malformed_entries": malformed_entries,
        "groups": groups,
        "selections": selections,
        "issues": issues,
    }


def select_variant(ws: Path | str, figure_name: str, choice: int | str) -> dict[str, Any]:
    """Validate and atomically promote `figures/_variants/<figure_name>/<choice>.*` to `figures/<figure_name>.*`."""
    ws = Path(ws).resolve()
    if not isinstance(figure_name, str) or not is_valid_figure_stem(figure_name.strip()):
        return {
            "ok": False,
            "error": (
                f"Malformed figure name {figure_name!r}: must be a suffix-free stem "
                "containing only letters, digits, '_' or '-' (e.g. 'fig_q1_result')"
            ),
        }
    fig = figure_name.strip()

    idx, choice_err = _parse_choice(choice)
    if choice_err or idx is None:
        return {"ok": False, "error": choice_err or f"Invalid choice: {choice!r}"}

    cfg = load_variant_config(ws)
    if not cfg["spec_exists"]:
        return {
            "ok": False,
            "error": "Figure variant comparison is not enabled: .mh/writing_spec.json not found (no opt-in).",
        }
    if not cfg["confirmed"]:
        return {
            "ok": False,
            "error": "Figure variant comparison is not authorized: workspace intake is not confirmed (confirmed != true).",
        }
    if cfg["config_errors"]:
        return {
            "ok": False,
            "error": "Invalid figure variant configuration in .mh/writing_spec.json: " + "; ".join(cfg["config_errors"]),
            "errors": cfg["config_errors"],
        }
    if not cfg["opt_in"]:
        return {
            "ok": False,
            "error": f"Figure variant comparison is not opted in (figure_variants={cfg['figure_variants']}).",
        }
    if fig not in cfg["variant_targets"]:
        return {
            "ok": False,
            "error": (
                f"Figure '{fig}' is not an authorized variant target. "
                f"Confirmed variant_targets: {cfg['variant_targets']}"
            ),
        }

    variants_root = ws / "figures" / "_variants"
    gdir = variants_root / fig
    if not gdir.exists() or not gdir.is_dir():
        return {"ok": False, "error": f"Variant directory not found: figures/_variants/{fig}/"}
    if (gdir.is_symlink() or variants_root.is_symlink() or (ws / "figures").is_symlink()
            or not _is_within(gdir, variants_root) or not _is_within(gdir, ws)):
        return {"ok": False, "error": f"Unsafe variant directory path: figures/_variants/{fig}/"}

    ledger = _load_ledger(ws)
    selections: dict[str, Any] = ledger.setdefault("selections", {})
    prev_rec = selections.get(fig) if isinstance(selections.get(fig), dict) else None

    rules = cfg["figures"].get(fig, {})
    grp = _inspect_group(
        ws,
        fig,
        gdir,
        authorized=True,
        expected_count=rules.get("variants", cfg["figure_variants"]),
        expected_types=rules.get("types", cfg["figure_types"]),
        selection_rec=prev_rec,
        figure_plan=rules,
    )
    if not grp["valid"]:
        return {
            "ok": False,
            "error": f"Variant group '{fig}' failed validation: " + "; ".join(grp["errors"]),
            "errors": grp["errors"],
        }

    chosen_variant = next((v for v in grp["variants"] if v["index"] == idx), None)
    if chosen_variant is None:
        avail = [v["index"] for v in grp["variants"]]
        return {
            "ok": False,
            "error": f"Choice {idx} does not exist for '{fig}'. Available choices: {avail}",
        }

    # Pre-verify all source files and collect hashes of non-chosen variants for safe stale cleanup
    chosen_src_paths: dict[str, Path] = {}
    for ext_k, rel_src in sorted(chosen_variant["files"].items()):
        sp = ws / rel_src
        if not sp.is_file() or sp.is_symlink() or not _is_within(sp, gdir):
            return {"ok": False, "error": f"Invalid source variant file: {rel_src}"}
        chosen_src_paths[ext_k] = sp

    if not chosen_src_paths:
        return {"ok": False, "error": f"No files found for variant {idx} of '{fig}'"}

    other_variant_hashes: dict[str, set[str]] = {}
    for v in grp["variants"]:
        if v["index"] == idx:
            continue
        for ext_k, rel_src in v["files"].items():
            op = ws / rel_src
            if op.is_file() and not op.is_symlink():
                try:
                    other_variant_hashes.setdefault(ext_k, set()).add(_sha256_file(op))
                except OSError:
                    pass

    # Check the actual reviewed bytes before a stale candidate can replace a final.
    try:
        from . import studio
        from .execution_checks import local
        approval = studio._record(ws, f"studio/{fig}/accepted")
        if approval.get("mode") == "render":
            record,_ = studio._verify_receipt(ws,fig,approval["receipt"],approval["proof_id"])
            if record["items"][idx-1]["design"] != chosen_variant["label"]:
                raise ValueError("所选候选标签已变化。")
            for rel,digest in approval["outputs"].items():
                if _sha256_file(local(ws,rel)) != digest:
                    raise ValueError(f"候选或脚本已变化 {rel}")
            for ext in VARIANT_EXTS:
                final = local(ws, f"figures/{fig}{ext}")
                if final.exists() and _sha256_file(final) != (prev_rec or {}).get("sha256",{}).get(ext[1:]):
                    raise ValueError(f"保护已存在的人工改稿 {final.name}")
    except (OSError, TypeError, KeyError, IndexError, ValueError) as exc:
        return {"ok":False, "error":str(exc)}

    # Atomically promote chosen variant files to figures/<fig>.<ext>
    fig_dir = ws / "figures"
    fig_dir.mkdir(parents=True, exist_ok=True)
    fig_dir_resolved = fig_dir.resolve()

    promoted_files: list[str] = []
    hashes: dict[str, str] = {}
    for ext_k, src_p in sorted(chosen_src_paths.items()):
        dst_p = fig_dir / f"{fig}.{ext_k}"
        tmp_p = fig_dir / f".{fig}.{ext_k}.{os.getpid()}.part"
        shutil.copy2(src_p, tmp_p)
        os.replace(tmp_p, dst_p)
        rel_dst = dst_p.relative_to(ws).as_posix()
        promoted_files.append(rel_dst)
        hashes[ext_k] = _sha256_file(dst_p)

    # Clean up stale mixed-format files from prior choices or other variants without deleting unrelated artifacts
    new_promoted_set = set(promoted_files)
    removed_stale: list[str] = []
    seen_cleanup: set[str] = set()

    prev_hashes = (prev_rec.get("sha256") or {}) if isinstance(prev_rec, dict) else {}
    prev_promoted = (
        (prev_rec.get("promoted_files") or prev_rec.get("copied") or [])
        if isinstance(prev_rec, dict)
        else []
    )

    def _try_remove_stale(candidate: Path, rel_str: str, *, allow_prev_hash: bool) -> None:
        if rel_str in new_promoted_set or rel_str in seen_cleanup:
            return
        seen_cleanup.add(rel_str)
        if not candidate.is_file() or candidate.is_symlink():
            return
        try:
            if candidate.resolve().parent != fig_dir_resolved:
                return
        except OSError:
            return
        if candidate.stem != fig or candidate.suffix.lower() not in VARIANT_EXTS:
            return
        ext_k = candidate.suffix.lower().lstrip(".")
        try:
            cur_hash = _sha256_file(candidate)
        except OSError:
            return
        matches_prev = allow_prev_hash and bool(prev_hashes.get(ext_k)) and cur_hash == prev_hashes.get(ext_k)
        matches_other_variant = cur_hash in other_variant_hashes.get(ext_k, set())
        if matches_prev or matches_other_variant:
            try:
                candidate.unlink()
                removed_stale.append(rel_str)
            except OSError:
                pass

    for prev_rel in prev_promoted:
        if isinstance(prev_rel, str):
            norm_rel = prev_rel.replace("\\", "/")
            _try_remove_stale(ws / norm_rel, norm_rel, allow_prev_hash=True)

    for ext in VARIANT_EXTS:
        cand = fig_dir / f"{fig}{ext}"
        rel_str = cand.relative_to(ws).as_posix()
        _try_remove_stale(cand, rel_str, allow_prev_hash=False)

    now_iso = _now_utc_iso()
    record = {
        "figure": fig,
        "choice": idx,
        "label": chosen_variant["label"],
        "source_files": dict(chosen_variant["files"]),
        "expected_count": grp["expected_count"],
        "expected_types": rules.get("types", cfg["figure_types"]),
        **({"figure_plan": rules} if rules else {}),
        "promoted_files": promoted_files,
        "sha256": hashes,
        "selected_at": now_iso,
    }
    selections[fig] = record
    ledger_path = _save_ledger(ws, ledger)

    try:
        progress.append_event(
            ws,
            "variant_select",
            f"Selected variant {idx} ({chosen_variant['label']}) for {fig}",
            stage="figures",
        )
    except Exception:
        pass

    return {
        "ok": True,
        "figure": fig,
        "choice": idx,
        "label": chosen_variant["label"],
        "copied": promoted_files,
        "promoted_files": promoted_files,
        "removed_stale": removed_stale,
        "sha256": hashes,
        "selected_at": now_iso,
        "selection_file": ledger_path.relative_to(ws).as_posix(),
    }

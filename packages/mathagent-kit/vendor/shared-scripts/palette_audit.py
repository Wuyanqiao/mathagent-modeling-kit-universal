#!/usr/bin/env python3
"""Audit palette contrast and heuristic grayscale distinguishability.

Designed for standalone offline operation in MathAgent Modeling Kit.

WCAG 2.2 contrast calculations are exact for sRGB values. The CIE L* pairwise
grayscale delta-L* threshold is a screening heuristic for black-and-white print
distinguishability.
"""

from __future__ import annotations

import argparse
import colorsys
import itertools
import json
import math
import re
import sys
from pathlib import Path
from typing import Any, Iterable

SCHEMA_VERSION = "1.0"
DEFAULT_BACKGROUND = "#FFFFFF"
DEFAULT_GRAYSCALE_DELTA = 10.0
ROLE_THRESHOLDS = {
    "graphical": 3.0,
    "large-text": 3.0,
    "normal-text": 4.5,
    "enhanced-text": 7.0,
}

_HEX_RE = re.compile(r"#(?:[0-9A-Fa-f]{6})\b")


class CliError(ValueError):
    """Structured CLI error for invalid arguments or colors."""


def _positive_float(raw: str) -> float:
    try:
        value = float(raw)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"expected float, got {raw!r}") from exc
    if not math.isfinite(value) or value <= 0:
        raise argparse.ArgumentTypeError(f"expected positive finite float, got {raw!r}")
    return value


def parse_hex_color(value: str) -> tuple[int, int, int]:
    """Parse an opaque six-digit sRGB hex color."""
    normalized = value.strip().lstrip("#")
    if len(normalized) == 3:
        normalized = "".join(ch * 2 for ch in normalized)
    if len(normalized) != 6:
        raise CliError(f"expected six-digit hex color, got {value!r}")
    try:
        r = int(normalized[0:2], 16)
        g = int(normalized[2:4], 16)
        b = int(normalized[4:6], 16)
    except ValueError as exc:
        raise CliError(f"invalid hex color: {value!r}") from exc
    return (r, g, b)


def canonical_hex(rgb: tuple[int, int, int]) -> str:
    return "#" + "".join(f"{channel:02X}" for channel in rgb)


def _linear_channel(channel: int) -> float:
    encoded = channel / 255.0
    return encoded / 12.92 if encoded <= 0.04045 else ((encoded + 0.055) / 1.055) ** 2.4


def relative_luminance(rgb: tuple[int, int, int]) -> float:
    """Return WCAG relative luminance for an sRGB color."""
    red, green, blue = (_linear_channel(channel) for channel in rgb)
    return 0.2126 * red + 0.7152 * green + 0.0722 * blue


def contrast_ratio(
    first: tuple[int, int, int], second: tuple[int, int, int]
) -> float:
    """Return WCAG contrast ratio for two opaque sRGB colors."""
    first_luminance = relative_luminance(first)
    second_luminance = relative_luminance(second)
    lighter = max(first_luminance, second_luminance)
    darker = min(first_luminance, second_luminance)
    return (lighter + 0.05) / (darker + 0.05)


def cie_lstar(rgb: tuple[int, int, int]) -> float:
    """Return CIE L* from sRGB/D65, used for grayscale screening."""
    luminance = relative_luminance(rgb)
    delta = 6.0 / 29.0
    if luminance > delta**3:
        transformed = luminance ** (1.0 / 3.0)
    else:
        transformed = luminance / (3.0 * delta**2) + 4.0 / 29.0
    return 116.0 * transformed - 16.0


def hsv_saturation(rgb: tuple[int, int, int]) -> float:
    _, s, _ = colorsys.rgb_to_hsv(rgb[0] / 255.0, rgb[1] / 255.0, rgb[2] / 255.0)
    return s


def darken_to_contrast(
    hex_color: str,
    *,
    background: str = DEFAULT_BACKGROUND,
    min_contrast: float = 3.0,
) -> str:
    """Darken an sRGB hex color along its hue/saturation until contrast meets min_contrast."""
    rgb = parse_hex_color(hex_color)
    bg_rgb = parse_hex_color(background)
    if contrast_ratio(rgb, bg_rgb) >= min_contrast:
        return canonical_hex(rgb)
    h, l, s = colorsys.rgb_to_hls(rgb[0] / 255.0, rgb[1] / 255.0, rgb[2] / 255.0)
    lo, hi = 0.05, l
    best = rgb
    for _ in range(18):
        mid = (lo + hi) / 2.0
        r, g, b = colorsys.hls_to_rgb(h, mid, min(1.0, s * 1.05))
        cand = (int(round(r * 255)), int(round(g * 255)), int(round(b * 255)))
        if contrast_ratio(cand, bg_rgb) >= min_contrast:
            best = cand
            lo = mid
        else:
            hi = mid
    return canonical_hex(best)


def clean_palette_colors(
    colors: Iterable[str],
    *,
    background: str = DEFAULT_BACKGROUND,
    min_contrast: float = 2.6,
    min_saturation: float = 0.14,
    min_lstar_delta: float = 8.0,
    max_colors: int = 6,
    auto_darken: bool = False,
) -> dict[str, Any]:
    """Purify raw extracted palette colors into publication-ready primary/accent/neutral roles.

    Drops washed-out near-white/gray background tints and greedily maximizes grayscale
    distinguishability (CIE L* separation) while preserving color identity.
    """
    bg_rgb = parse_hex_color(background)
    seen: set[str] = set()
    candidates: list[tuple[str, tuple[int, int, int], float, float, float]] = []
    neutrals: list[str] = []

    for raw in colors:
        try:
            rgb = parse_hex_color(str(raw))
        except CliError:
            continue
        hx = canonical_hex(rgb)
        if hx in seen:
            continue
        seen.add(hx)
        cr = contrast_ratio(rgb, bg_rgb)
        sat = hsv_saturation(rgb)
        lstar = cie_lstar(rgb)

        if sat < min_saturation:
            if 1.8 <= cr <= 9.0:
                neutrals.append(hx)
            continue
        if cr < min_contrast:
            if auto_darken and cr >= 1.45 and sat >= 0.20:
                darkened = darken_to_contrast(hx, background=background, min_contrast=max(3.0, min_contrast))
                rgb = parse_hex_color(darkened)
                hx = darkened
                cr = contrast_ratio(rgb, bg_rgb)
                lstar = cie_lstar(rgb)
            else:
                continue
        candidates.append((hx, rgb, cr, sat, lstar))

    if not candidates:
        return {
            "primary": [],
            "accent": None,
            "neutral": neutrals[0] if neutrals else "#7F7F7F",
            "background": canonical_hex(bg_rgb),
            "min_pair_delta_lstar": 0.0,
            "all_contrast_ok": False,
        }

    # Greedy selection: start from strongest contrast+saturation anchor, then prefer colors
    # that stay well-separated in CIE L* and RGB hue space.
    candidates.sort(key=lambda item: (item[2] * 0.6 + item[3] * 4.0), reverse=True)
    selected: list[tuple[str, tuple[int, int, int], float, float, float]] = [candidates[0]]
    remaining = candidates[1:]

    while remaining and len(selected) < max_colors:
        best_idx = -1
        best_score = -1.0
        for idx, cand in enumerate(remaining):
            min_dl = min(abs(cand[4] - s[4]) for s in selected)
            min_rgb_dist = min(
                math.sqrt(sum((a - b) ** 2 for a, b in zip(cand[1], s[1])))
                for s in selected
            )
            if min_rgb_dist < 42.0:
                continue
            score = min_dl * 1.4 + (min_rgb_dist / 10.0) + cand[3] * 8.0
            if min_dl >= min_lstar_delta:
                score += 15.0
            if score > best_score:
                best_score = score
                best_idx = idx
        if best_idx < 0:
            break
        selected.append(remaining.pop(best_idx))

    primaries = [item[0] for item in selected]
    accent = max(selected, key=lambda item: item[3] * 0.7 + (item[2] / 10.0) * 0.3)[0]
    min_delta = (
        min(abs(a[4] - b[4]) for a, b in itertools.combinations(selected, 2))
        if len(selected) >= 2
        else 100.0
    )
    return {
        "primary": primaries,
        "accent": accent,
        "neutral": neutrals[0] if neutrals else "#7F7F7F",
        "background": canonical_hex(bg_rgb),
        "min_pair_delta_lstar": round(min_delta, 2),
        "all_contrast_ok": all(item[2] >= 3.0 for item in selected),
    }


def audit_palette(
    colors: Iterable[str],
    *,
    background: str = DEFAULT_BACKGROUND,
    role: str = "graphical",
    contrast_threshold: float | None = None,
    grayscale_min_delta: float = DEFAULT_GRAYSCALE_DELTA,
    name: str | None = None,
) -> dict[str, Any]:
    """Return deterministic palette contrast and grayscale screening results."""
    if role not in ROLE_THRESHOLDS and contrast_threshold is None:
        raise CliError(f"unknown role {role!r}; provide an explicit contrast threshold")
    threshold = (
        float(contrast_threshold)
        if contrast_threshold is not None
        else ROLE_THRESHOLDS[role]
    )
    if not math.isfinite(threshold) or threshold <= 1:
        raise CliError("contrast threshold must be finite and greater than 1")
    if not math.isfinite(grayscale_min_delta) or grayscale_min_delta <= 0:
        raise CliError("grayscale delta threshold must be positive and finite")

    canonical = [canonical_hex(parse_hex_color(color)) for color in colors]
    if not canonical:
        raise CliError("at least one color is required")
    if len(canonical) > 32:
        raise CliError("palette is limited to 32 colors")
    background_rgb = parse_hex_color(background)
    background_hex = canonical_hex(background_rgb)

    color_records: list[dict[str, Any]] = []
    parsed: list[tuple[int, int, int]] = []
    for index, color in enumerate(canonical):
        rgb = parse_hex_color(color)
        parsed.append(rgb)
        ratio = contrast_ratio(rgb, background_rgb)
        color_records.append(
            {
                "index": index,
                "hex": color,
                "rgb": list(rgb),
                "relative_luminance": round(relative_luminance(rgb), 6),
                "cie_lstar": round(cie_lstar(rgb), 3),
                "contrast_against_background": round(ratio, 3),
                "background_screen": "pass" if ratio >= threshold else "review",
            }
        )

    pair_records: list[dict[str, Any]] = []
    for first, second in itertools.combinations(range(len(parsed)), 2):
        first_rgb = parsed[first]
        second_rgb = parsed[second]
        delta = abs(cie_lstar(first_rgb) - cie_lstar(second_rgb))
        pair_records.append(
            {
                "first_index": first,
                "second_index": second,
                "first_hex": canonical[first],
                "second_hex": canonical[second],
                "contrast_ratio": round(contrast_ratio(first_rgb, second_rgb), 3),
                "grayscale_delta_lstar": round(delta, 3),
                "grayscale_screen": "pass" if delta >= grayscale_min_delta else "review",
            }
        )

    background_reviews = sum(item["background_screen"] == "review" for item in color_records)
    grayscale_reviews = sum(item["grayscale_screen"] == "review" for item in pair_records)
    return {
        "schema_version": SCHEMA_VERSION,
        "palette": {
            "name": name,
            "colors": color_records,
            "color_count": len(color_records),
        },
        "background": background_hex,
        "contrast_screen": {
            "role": role,
            "threshold": threshold,
            "review_count": background_reviews,
            "basis": (
                "WCAG 2.2 contrast mathematics (SC 1.4.11 graphical >= 3.0, "
                "SC 1.4.3 normal text >= 4.5)."
            ),
        },
        "grayscale_screen": {
            "minimum_delta_lstar": grayscale_min_delta,
            "review_count": grayscale_reviews,
            "pair_count": len(pair_records),
            "basis": "Heuristic CIE L* separation for grayscale print legibility.",
        },
        "pairs": pair_records,
        "notice": (
            "Pair color with redundant encodings (line styles, markers, direct labels, "
            "or hatching) when grayscale_screen reports review items."
        ),
    }


def _load_kit_palettes() -> dict[str, list[str]]:
    """Load bundled palettes from plot_utils.py and assets/cns_gallery/cns_palettes.json."""
    out: dict[str, list[str]] = {}
    here = Path(__file__).resolve().parent
    plot_utils_p = here / "plot_utils.py"
    if plot_utils_p.is_file():
        text = plot_utils_p.read_text(encoding="utf-8", errors="replace")
        m = re.search(r"PALETTES\s*=\s*\{(.*?)\n\}", text, re.S)
        if m:
            for km in re.finditer(r"['\"]([A-Za-z0-9_:-]+)['\"]\s*:\s*\[([^\]]+)\]", m.group(1)):
                cols = _HEX_RE.findall(km.group(2))
                if cols:
                    out[km.group(1)] = [canonical_hex(parse_hex_color(c)) for c in cols]

    # Also inspect cns_palettes.json if present in kit assets
    for cand in (
        here.parents[1] / "assets" / "cns_gallery" / "cns_palettes.json",
        here / "cns_palettes.json",
    ):
        if cand.is_file():
            try:
                data = json.loads(cand.read_text(encoding="utf-8"))
                for item in data.get("palettes", []):
                    pid = item.get("id")
                    cols = (item.get("roles") or {}).get("primary") or item.get("colors") or []
                    if pid and cols:
                        out[pid] = [canonical_hex(parse_hex_color(c)) for c in cols[:12]]
                break
            except Exception:
                pass
    return out


def _raster_pages(path):
    """Measure visible paint at print scale. Transparent objects are composited on paper."""
    from PIL import Image
    if path.suffix.casefold() == ".pdf":
        import pymupdf
        with pymupdf.open(path) as doc:
            for page in doc:
                if not page.rect.width or not page.rect.height:
                    continue
                scale = min(3., 2400 / max(page.rect.width, page.rect.height))
                pix = page.get_pixmap(matrix=pymupdf.Matrix(scale, scale), colorspace=pymupdf.csRGB, alpha=False)
                yield Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
    else:
        with Image.open(path) as image:
            if image.width * image.height > 60_000_000:
                raise ValueError("请另行检查超大画布。")
            pixels = image.convert("RGBA")
            pixels.thumbnail((3000, 3000), Image.Resampling.NEAREST)
            background = Image.new("RGB", pixels.size, "white")
            background.paste(pixels, mask=pixels.getchannel("A"))
            yield background


def _swatches(image, palette):
    """Use repeated RGB values, not anti-aliased edges or hidden objects."""
    import numpy as np
    pixels = np.asarray(image).reshape(-1, 3)
    # Exact histogram, bounded by the number of pixels in the sampled page.
    rgb = pixels.astype(np.uint32)
    packed = (rgb[:, 0] << 16) | (rgb[:, 1] << 8) | rgb[:, 2]
    keys, counts = np.unique(packed, return_counts=True)
    order = np.argsort(-counts)
    floor = max(4, len(pixels) // 1500000)
    hist = [(int(counts[i]), ((int(keys[i]) >> 16), (int(keys[i]) >> 8) & 255, int(keys[i]) & 255))
            for i in order[:512] if counts[i] >= floor]
    declared = [parse_hex_color(c) for c in palette]
    matches, other = [], []
    for count, paint in hist:
        if min(paint) >= 253:
            continue  # paper
        distance = lambda x: max(abs(a - b) for a, b in zip(x, paint))
        selected = min(declared, key=distance)
        if distance(selected) <= 2:
            if selected not in matches:
                matches.append(selected)
        elif (count >= max(10, len(pixels) // 5000) and max(paint) - min(paint) > 14
              and not any(distance(c) < 14 for c in other + declared) and len(other) < 12):
            other.append(paint)
    return [canonical_hex(rgb) for rgb in matches], [canonical_hex(rgb) for rgb in other]


def _observed_swatches(ws, palette):
    observed, warnings = {}, []
    base = ws / "figures"
    for path in sorted(base.rglob("*")):
        if path.suffix.casefold() not in (".pdf", ".png") or not path.is_file():
            continue
        name = path.relative_to(base).as_posix()
        if any(p.startswith((".", "_")) or p.lower() in {"drafts", "variants", "candidates", "archive"}
               for p in path.relative_to(base).parts[:-1]):
            continue
        if not path.resolve().is_relative_to(ws) or path.is_symlink():
            warnings.append(f"{name} 路径不在可审查范围。")
            continue
        try:
            pages = 0
            for pages, image in enumerate(_raster_pages(path), 1):
                page_id = name if pages == 1 else f"{name}#{pages}"
                selected, other = _swatches(image, palette)
                if selected or other:
                    observed[page_id] = {"selected": selected, "other": other}
                if not selected:
                    warnings.append(f"{page_id} 未发现声明色槽，需核对自定色、灰阶或渐变。")
            if not pages:
                warnings.append(f"{name} 没有可读取的页面。")
        except (ImportError, OSError, ValueError, RuntimeError, SyntaxError, MemoryError) as exc:
            warnings.append(f"{name} 无法核对图面颜色 {type(exc).__name__}")
    return observed, warnings


def audit_workspace_palettes(
    workspace: Path,
    *,
    role: str = "graphical",
    grayscale_min_delta: float = DEFAULT_GRAYSCALE_DELTA,
) -> dict[str, Any]:
    """Audit active workspace palette (from CLAUDE.md/.mh/writing_spec.json or gen_fig scripts)."""
    ws = workspace.resolve()
    palettes = _load_kit_palettes()
    chosen_name: str | None = None
    colors: list[str] = []

    spec = ws / ".mh" / "writing_spec.json"
    chosen_slots = []
    if spec.is_file() and spec.resolve().is_relative_to(ws):
        intake = json.loads(spec.read_text(encoding="utf-8-sig")).get("intake", {})
        choice = intake.get("figure_palette")
        if choice in palettes:
            chosen_name, colors = choice, palettes[choice]
        if intake.get("figure_colors"):
            chosen_name, colors = "workspace_custom", intake["figure_colors"]
        chosen_slots = intake.get("figure_palette_slots", [])
    for meta_file in (ws / "CLAUDE.md", ws / "AGENTS.md"):
        if colors:
            break
        if meta_file.is_file():
            txt = meta_file.read_text(encoding="utf-8", errors="replace")
            m_custom = re.search(r"MH_DATA_FIG_COLORS\s*=\s*([^\n]+)", txt)
            if m_custom:
                found = _HEX_RE.findall(m_custom.group(1))
                if found:
                    chosen_name = "workspace_custom"
                    colors = found[:12]
                    break
            m_pal = re.search(r"MH_DATA_FIG_PALETTE\s*=\s*([A-Za-z0-9_:-]+)", txt)
            if m_pal:
                cand_name = m_pal.group(1).strip()
                if cand_name in palettes:
                    chosen_name = cand_name
                    colors = palettes[cand_name]
                    break

    if not colors:
        # Check plotting scripts in code/ or root for explicit hex palettes
        script_hexes: list[str] = []
        for pattern in ("code/gen_fig*.py", "code/*plot*.py", "gen_fig*.py"):
            for sp in sorted(ws.glob(pattern))[:8]:
                txt = sp.read_text(encoding="utf-8", errors="replace")
                for hx in _HEX_RE.findall(txt):
                    up = hx.upper()
                    if up not in ("#FFFFFF", "#000000", "#CCCCCC", "#EEEEEE", "#F5F5F5") and up not in script_hexes:
                        script_hexes.append(up)
        if script_hexes:
            chosen_name = "workspace_scripts_extracted"
            colors = script_hexes[:8]

    if not colors:
        # Fallback: verify default WCAG-audited palette when workspace has not declared custom colors yet
        audited_default = next((k for k in sorted(palettes) if k.startswith("cns_")), "")
        chosen_name = f"default:{audited_default or 'audited'}"
        colors = palettes.get(audited_default, ["#0F4D92", "#C84B31", "#2E7D32", "#6A4C93"])

    if chosen_slots:
        if not all(type(i) is int and 1 <= i <= len(colors) for i in chosen_slots):
            raise CliError("Invalid selected palette slots")
        colors = [colors[i-1] for i in dict.fromkeys(chosen_slots)]
    observed, notes = _observed_swatches(ws, colors)
    report = audit_palette(
        colors[:32],
        role=role,
        grayscale_min_delta=grayscale_min_delta,
        name=chosen_name,
    )
    report["scope"] = "全色板仅供选色参考。验收读取 effective，逐页检查不透明纸面渲染色。"
    report["observed"] = {}
    for name, record in observed.items():
        inks = record["selected"] or record["other"]
        item = audit_palette(inks, role=role, grayscale_min_delta=grayscale_min_delta)
        report["observed"][name] = {"inks": inks, **record, "contrast_screen": item["contrast_screen"],
                                    "grayscale_screen": item["grayscale_screen"]}
    report["notes"] = notes
    screens = list(report["observed"].values())
    report["effective"] = {
        "basis": "rendered" if screens else "selected_slots" if chosen_slots else "manual_review",
        "unchecked": len(notes),
        "background": sum(r["contrast_screen"]["review_count"] for r in screens or ([report] if chosen_slots else [])),
        "grayscale": sum(r["grayscale_screen"]["review_count"] for r in screens or ([report] if chosen_slots else [])),
    }
    report["workspace"] = str(ws)
    return report


def _emit_json(payload: dict[str, Any], output: str | None = None, force: bool = False) -> None:
    encoded = json.dumps(payload, ensure_ascii=False, indent=2)
    if output:
        out_p = Path(output)
        if out_p.exists() and not force:
            raise CliError(f"output already exists (pass --force): {out_p}")
        out_p.parent.mkdir(parents=True, exist_ok=True)
        out_p.write_text(encoded + "\n", encoding="utf-8")
    print(encoded)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Audit sRGB palette contrast (WCAG) and grayscale distinguishability (CIE L*)."
    )
    source = parser.add_mutually_exclusive_group(required=False)
    source.add_argument("--palette", help="Bundled palette name (use --list-palettes)")
    source.add_argument("--color", action="append", default=[], help="Six-digit hex color; repeatable")
    source.add_argument("--workspace", help="Audit active palette in a modeling workspace")
    parser.add_argument("--list-palettes", action="store_true", help="List bundled palettes and exit")
    parser.add_argument("--background", default=DEFAULT_BACKGROUND)
    parser.add_argument("--role", choices=sorted(ROLE_THRESHOLDS), default="graphical")
    parser.add_argument("--contrast-threshold", type=_positive_float)
    parser.add_argument("--grayscale-min-delta", type=_positive_float, default=DEFAULT_GRAYSCALE_DELTA)
    parser.add_argument("--fail-on", choices=("none", "background", "grayscale", "any"), default="none")
    parser.add_argument("--output", help="Optional JSON report path")
    parser.add_argument("--force", action="store_true")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    try:
        args = parser.parse_args(argv)
        palettes = _load_kit_palettes()
        if args.list_palettes:
            _emit_json(
                {
                    "schema_version": SCHEMA_VERSION,
                    "count": len(palettes),
                    "palettes": {k: {"count": len(v), "colors": v} for k, v in sorted(palettes.items())},
                },
                output=args.output,
                force=args.force,
            )
            return 0
        if args.workspace:
            report = audit_workspace_palettes(
                Path(args.workspace),
                role=args.role,
                grayscale_min_delta=args.grayscale_min_delta,
            )
        else:
            if args.palette:
                if args.palette not in palettes:
                    raise CliError(f"unknown palette {args.palette!r}; available: {', '.join(sorted(palettes)[:20])}")
                colors = palettes[args.palette]
                palette_name = args.palette
            else:
                colors = args.color
                palette_name = "custom"
            if not colors:
                raise CliError("provide --palette, --workspace, or at least one --color")
            report = audit_palette(
                colors,
                background=args.background,
                role=args.role,
                contrast_threshold=args.contrast_threshold,
                grayscale_min_delta=args.grayscale_min_delta,
                name=palette_name,
            )
        _emit_json(report, output=args.output, force=args.force)
        bg_rev = report["contrast_screen"]["review_count"] > 0
        gs_rev = report["grayscale_screen"]["review_count"] > 0
        if args.workspace:
            bg_rev = report["effective"]["background"] > 0
            gs_rev = report["effective"]["grayscale"] > 0
        should_fail = (
            (args.fail_on in {"background", "any"} and bg_rev)
            or (args.fail_on in {"grayscale", "any"} and gs_rev)
        )
        if not should_fail and args.workspace and args.fail_on != "none" and (
                report["notes"] or report["effective"]["basis"] == "manual_review"):
            return 3
        return 1 if should_fail else 0
    except CliError as exc:
        parser.exit(2, f"error: {exc}\n")


if __name__ == "__main__":
    sys.exit(main())

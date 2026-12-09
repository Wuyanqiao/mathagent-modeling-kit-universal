#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Elastic Figure Budget & Optional Pool Gate: n <= m <= n + 5.

Checks:
  1. Every core figure planned in FIGURE_MANIFEST (n figures) is rendered under `figures/`.
  2. Optional bonus figures under `figures/_optional/` count <= 5, so total m = n + optional
     strictly satisfies `n <= m <= n + 5`.
  3. Every optional figure file passes basic integrity & readability checks (non-empty,
     valid PDF/PNG, minimum width >= 400px for raster).

Exit codes:
  0 = PASS
  1 = FAIL (missing core manifest figure, optional pool > 5, or corrupt optional figure)
  2 = SKIP (neither FIGURE_MANIFEST nor figures/_optional/ present)
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace", newline="\n")
except Exception:
    pass

MAX_OPTIONAL = 5


def _read_manifest_all(ws: Path) -> tuple[bool, list[str]]:
    here = Path(__file__).resolve().parent
    if str(here) not in sys.path:
        sys.path.insert(0, str(here))
    import figure_manifest
    found, data_figs, drawio_figs = figure_manifest.read_manifest(ws)
    return found, list(dict.fromkeys(data_figs + drawio_figs))


def _check_file_integrity(path: Path) -> str | None:
    if path.stat().st_size < 500:
        return f"{path.name} 文件过小（{path.stat().st_size} bytes），疑似空图或渲染失败"
    ext = path.suffix.lower()
    if ext in (".png", ".jpg", ".jpeg", ".webp"):
        try:
            from PIL import Image
            with Image.open(path) as im:
                w, h = im.size
            if w < 400 or h < 200:
                return f"{path.name} 分辨率过低（{w}x{h}）"
        except Exception as exc:
            return f"{path.name} 无法打开图片（{exc}）"
    elif ext == ".pdf":
        try:
            import fitz
            with fitz.open(str(path)) as doc:
                if doc.page_count < 1:
                    return f"{path.name} PDF 页数为 0"
        except ImportError:
            pass
        except Exception as exc:
            return f"{path.name} PDF 损坏（{exc}）"
    return None


def evaluate(ws: Path) -> dict[str, Any]:
    ws = ws.resolve()
    found, planned = _read_manifest_all(ws)
    odir = ws / "figures" / "_optional"
    opt_stems: dict[str, list[Path]] = {}
    if odir.is_dir():
        for p in sorted(odir.iterdir()):
            if p.is_file() and p.name != "manifest.json" and not p.name.startswith("."):
                if p.suffix.lower() in (".pdf", ".png", ".jpg", ".jpeg", ".webp"):
                    opt_stems.setdefault(p.stem, []).append(p)

    if not found and not opt_stems:
        return {"status": "skipped", "returncode": 2, "reason": "No FIGURE_MANIFEST or figures/_optional/ present."}

    issues: list[str] = []
    fig_dir = ws / "figures"
    missing_core: list[str] = []
    if found and planned:
        for name in planned:
            if not any((fig_dir / f"{name}{ext}").is_file() for ext in (".pdf", ".png", ".jpg", ".jpeg", ".webp")):
                missing_core.append(name)
        if missing_core:
            issues.append(f"核心规划图缺失 {len(missing_core)} 张（m < n）：{', '.join(missing_core[:8])}")

    # Count optional figures not already identical to planned core names
    planned_set = set(planned)
    extra_opt = [s for s in sorted(opt_stems.keys()) if s not in planned_set]
    if len(extra_opt) > MAX_OPTIONAL:
        issues.append(
            f"备选图超出上限：{len(extra_opt)} 张 > 最大允许 {MAX_OPTIONAL} 张（要求 n ≤ m ≤ n+5）"
        )

    for stem, files in opt_stems.items():
        for fp in files:
            err = _check_file_integrity(fp)
            if err:
                issues.append(f"备选图质检未通过：{err}")

    n = len(planned)
    m = (n - len(missing_core)) + len(extra_opt)
    passed = len(issues) == 0
    return {
        "status": "pass" if passed else "fail",
        "returncode": 0 if passed else 1,
        "planned_core_n": n,
        "rendered_core": n - len(missing_core),
        "optional_bonus": len(extra_opt),
        "total_m": m,
        "allowed_range": [n, n + MAX_OPTIONAL],
        "missing_core": missing_core,
        "optional_names": extra_opt,
        "issues": issues,
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Check elastic figure budget (n <= m <= n+5) and optional figure quality.")
    ap.add_argument("--root", default=".")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)
    res = evaluate(Path(args.root))
    if args.json:
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return int(res["returncode"])
    if res["returncode"] == 2:
        print(f"[SKIP] {res.get('reason')}")
        return 2
    print(f"Figure Budget & Optional Pool: {res['status'].upper()} (n={res['planned_core_n']}, m={res['total_m']}, allowed={res['allowed_range']})")
    for iss in res["issues"]:
        print(f"  [FAIL] {iss}")
    return int(res["returncode"])


if __name__ == "__main__":
    raise SystemExit(main())

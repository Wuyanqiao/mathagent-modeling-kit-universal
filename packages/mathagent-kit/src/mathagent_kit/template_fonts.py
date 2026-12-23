"""Resolve shared LaTeX fonts without writing into the installed kit."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import re


def shared_fonts(latex: Path, source: Path):
    """Yield (pool file, original path relative to source) for one template or all."""
    pool = latex / "_shared_fonts"
    if not source.is_relative_to(latex):
        return
    if pool.resolve().parent != latex.resolve():
        raise ValueError("Shared font pool is outside the LaTeX directory")
    manifest = json.loads((pool / "font_manifest.json").read_text(encoding="utf-8"))
    checked = set()
    for name, entry in manifest.items():
        original = latex / name
        if not original.is_relative_to(source):
            continue
        relative = original.relative_to(source)
        digest = entry["sha256"]
        filename = entry["filename"]
        if (".." in relative.parts or original.relative_to(latex).as_posix() != name
                or not re.fullmatch(r"[0-9a-f]{64}\.(tt[fc]|ot[fc])", filename)
                or digest != Path(filename).stem):
            raise ValueError(f"Invalid shared font entry: {name}")
        font = pool / filename
        if font not in checked:
            if font.resolve().parent != pool.resolve() or hashlib.sha256(font.read_bytes()).hexdigest() != digest:
                raise ValueError(f"Shared font failed integrity check: {name}")
            checked.add(font)
        yield font, relative


def template_files(latex: Path, source: Path):
    for item in source.rglob("*"):
        if not item.is_dir() and "__pycache__" not in item.parts and item.suffix != ".pyc":
            yield item, item.relative_to(source)
    yield from shared_fonts(latex, source)

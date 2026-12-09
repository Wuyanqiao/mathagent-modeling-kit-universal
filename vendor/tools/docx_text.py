"""Plaintext replacement for docx_text: robust multi-encoding Markdown reader."""

from __future__ import annotations

from pathlib import Path


def read_markdown(path: Path | str) -> str:
    """Read a Markdown file with UTF-8-SIG -> UTF-8 -> GB18030 -> Latin-1 fallback."""
    p = Path(path)
    raw = p.read_bytes()
    for enc in ("utf-8-sig", "utf-8", "gb18030", "gbk"):
        try:
            text = raw.decode(enc)
            return text.replace("\r\n", "\n").replace("\r", "\n")
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace").replace("\r\n", "\n").replace("\r", "\n")

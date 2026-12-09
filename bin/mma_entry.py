"""Direct entry script for `mma` CLI (works even on Windows embeddable Python that ignores PYTHONPATH)."""

from __future__ import annotations

import sys
from pathlib import Path

_SRC = str(Path(__file__).resolve().parents[1] / "src")
if _SRC not in sys.path:
    sys.path.insert(0, _SRC)

from mathagent_kit.cli import main  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(main())

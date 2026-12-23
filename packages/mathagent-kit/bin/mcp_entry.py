"""Direct entry script for `mathagent-modeling` stdio MCP server (works on any Python including embeddable ._pth)."""

from __future__ import annotations

import sys
from pathlib import Path

_SRC = str(Path(__file__).resolve().parents[1] / "src")
if _SRC not in sys.path:
    sys.path.insert(0, _SRC)

from mathagent_kit.mcp_server import main  # noqa: E402

if __name__ == "__main__":
    main()

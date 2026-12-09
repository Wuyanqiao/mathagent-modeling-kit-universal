#!/usr/bin/env bash
set -euo pipefail
KIT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
export MATHAGENT_KIT_ROOT="$KIT_ROOT"
export PYTHONPATH="$KIT_ROOT/src:${PYTHONPATH:-}"
export PYTHONUTF8=1
export PYTHONDONTWRITEBYTECODE=1
if [ -x "$KIT_ROOT/runtime/python/bin/python3" ]; then
    exec "$KIT_ROOT/runtime/python/bin/python3" -X utf8 "$KIT_ROOT/bin/mma_entry.py" "$@"
elif command -v python3 >/dev/null 2>&1; then
    exec python3 -X utf8 "$KIT_ROOT/bin/mma_entry.py" "$@"
else
    exec python -X utf8 "$KIT_ROOT/bin/mma_entry.py" "$@"
fi

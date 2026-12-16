"""Shared test helpers for confirmed workspace intake and MCP JSON-RPC calls."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

KIT_ROOT = Path(__file__).resolve().parents[1]
if str(KIT_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(KIT_ROOT / "src"))


def make_input_dir(base_dir: Path, name: str = "_input_data") -> Path:
    """Create and return an existing temporary input directory for intake `data_source`."""
    d = base_dir / name
    d.mkdir(parents=True, exist_ok=True)
    return d


def make_confirmed_intake(
    base_dir: Path | None = None,
    *,
    preset: str = "cumcm",
    title: str = "测试建模项目",
    data_source: str | Path | None = None,
    problem_scope: str = "all",
    figure_style: str = "academic",
    diagram_engine: str = "html",
    run_mode: str = "auto",
    subagent_mode: str = "auto",
    fast_mode: bool = False,
    bigdata: bool | None = None,
    figure_types: list[str] | None = None,
    figure_variants: int = 1,
    variant_targets: list[str] | None = None,
    use_defaults: bool = True,
    confirmed: bool = True,
    extra: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Build an explicit JSON intake payload with normalized canonical keys."""
    if data_source is None:
        if base_dir is None:
            raise ValueError("Provide either `data_source` or `base_dir`.")
        ds_str = str(make_input_dir(base_dir))
    else:
        ds_str = str(data_source)

    payload: dict[str, Any] = {
        "confirmed": confirmed,
        "use_defaults": use_defaults,
        "preset": preset,
        "title": title,
        "data_source": ds_str,
        "problem_scope": problem_scope,
        "figure_style": figure_style,
        "diagram_engine": diagram_engine,
        "run_mode": run_mode,
        "subagent_mode": subagent_mode,
        "fast_mode": bool(fast_mode),
        "bigdata": bool(bigdata) if bigdata is not None else (preset == "mathorcup-bigdata"),
        "figure_types": list(figure_types) if figure_types is not None else ["auto"],
        "figure_variants": int(figure_variants),
        "variant_targets": list(variant_targets) if variant_targets is not None else [],
    }
    if extra:
        payload.update(extra)
    return payload


def init_confirmed_workspace(
    ws: Path,
    *,
    preset: str = "cumcm",
    title: str = "测试建模项目",
    data_source: str | Path | None = None,
    problem_scope: str = "all",
    figure_style: str = "academic",
    diagram_engine: str = "html",
    run_mode: str = "auto",
    subagent_mode: str = "auto",
    fast_mode: bool = False,
    bigdata: bool | None = None,
    figure_types: list[str] | None = None,
    figure_variants: int = 1,
    variant_targets: list[str] | None = None,
    use_defaults: bool = True,
    copy_utils: bool = True,
    copy_data: bool = True,
    extra_intake: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Initialize a normal test workspace via the explicit confirmed intake API."""
    from mathagent_kit import workspace

    input_dir = data_source if data_source is not None else make_input_dir(ws.parent, f".{ws.name}_input")
    intake_payload = make_confirmed_intake(
        preset=preset,
        title=title,
        data_source=input_dir,
        problem_scope=problem_scope,
        figure_style=figure_style,
        diagram_engine=diagram_engine,
        run_mode=run_mode,
        subagent_mode=subagent_mode,
        fast_mode=fast_mode,
        bigdata=bigdata,
        figure_types=figure_types,
        figure_variants=figure_variants,
        variant_targets=variant_targets,
        use_defaults=use_defaults,
        confirmed=True,
        extra=extra_intake,
    )
    if not copy_data:
        intake_payload["data_copy_policy"] = "reference_only"
    res = workspace.init_workspace(ws, intake=intake_payload, copy_utils=copy_utils)
    assert res.get("ok") is True, f"workspace.init_workspace failed: {res}"
    return res


def write_json(path: Path, data: Any) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def rpc_call(method: str, params: dict[str, Any] | None = None, req_id: int = 1) -> dict[str, Any]:
    """Send an in-process JSON-RPC 2.0 message to the MCP server and assert no protocol error."""
    from mathagent_kit import mcp_server

    resp = mcp_server.handle_message(
        {"jsonrpc": "2.0", "id": req_id, "method": method, "params": params or {}}
    )
    assert resp is not None
    assert "error" not in resp, resp
    return resp["result"]

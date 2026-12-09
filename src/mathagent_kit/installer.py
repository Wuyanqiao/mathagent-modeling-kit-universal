"""Unified multi-agent Skill installer & MCP config generator (Antigravity / DSH / Claude / Codex / Cursor / Agents)."""

from __future__ import annotations

import shutil
import sys
from pathlib import Path
from typing import Any

from . import config, paths, runtime

MCP_SERVER_NAME = "mathagent-modeling"

PACK_ALIASES = {
    "core": "pack-modeling-core",
    "writing": "pack-modeling-writing",
    "figures": "pack-modeling-figures",
    "pack-modeling-core": "pack-modeling-core",
    "pack-modeling-writing": "pack-modeling-writing",
    "pack-modeling-figures": "pack-modeling-figures",
}

ALL_TARGETS = ("claude", "codex", "dsh", "antigravity", "cursor", "agents")


def posix_path(p: Path | str) -> str:
    return str(p).replace("\\", "/")


def best_mcp_python() -> Path:
    rt_py = runtime.find_runtime_python()
    if rt_py and rt_py.is_file():
        return rt_py.resolve()
    return Path(sys.executable).resolve()


def mcp_entry_script() -> str:
    return posix_path(paths.KIT_ROOT / "bin" / "mcp_entry.py")


def build_mcp_env() -> dict[str, str]:
    env = {
        "PYTHONPATH": posix_path(paths.SRC_DIR),
        "MATHAGENT_KIT_ROOT": posix_path(paths.KIT_ROOT),
        "PYTHONUTF8": "1",
        "PYTHONDONTWRITEBYTECODE": "1",
    }
    rt = config.resolve_runtime_dir()
    if rt:
        env["MATHAGENT_RUNTIME_DIR"] = posix_path(rt)
    return env


def build_std_mcp_entry() -> dict[str, Any]:
    return {
        "command": posix_path(best_mcp_python()),
        "args": ["-X", "utf8", mcp_entry_script()],
        "env": build_mcp_env(),
    }


def default_skill_dest(target: str) -> Path:
    home = Path.home()
    t = target.strip().lower()
    if t == "claude":
        return home / ".claude" / "skills"
    if t == "codex":
        return home / ".codex" / "skills"
    if t in ("dsh", "deepseek"):
        return home / ".dsh" / "skills"
    if t == "antigravity":
        return home / ".gemini" / "config" / "skills"
    if t == "cursor":
        return home / ".cursor" / "skills-cursor"
    if t in ("agents", "universal", "universal_agents"):
        return home / ".agents" / "skills"
    raise ValueError(
        f"Unknown target '{target}'. Use {', '.join(ALL_TARGETS)}, or pass --dest."
    )


def install_skills(
    target: str = "agents",
    *,
    packs: list[str] | None = None,
    dest: Path | None = None,
    dry_run: bool = False,
) -> dict[str, Any]:
    """Install selected math modeling skill packs to a target agent's skills directory."""
    dest_dir = dest.expanduser().resolve() if dest else default_skill_dest(target)
    pack_names = []
    for p in (packs or ["core", "writing", "figures"]):
        key = PACK_ALIASES.get(p.strip().lower())
        if not key:
            raise ValueError(f"Unknown pack '{p}'. Valid: core, writing, figures")
        if key not in pack_names:
            pack_names.append(key)

    installed: list[str] = []
    for pack in pack_names:
        pack_dir = paths.SKILLS_DIR / pack
        if not pack_dir.is_dir():
            continue
        for sk_dir in sorted(pack_dir.iterdir()):
            if not sk_dir.is_dir() or not (sk_dir / "SKILL.md").is_file():
                continue
            dst = dest_dir / sk_dir.name
            installed.append(sk_dir.name)
            if not dry_run:
                dest_dir.mkdir(parents=True, exist_ok=True)
                if dst.exists():
                    shutil.rmtree(dst)
                shutil.copytree(sk_dir, dst)

    return {
        "ok": True,
        "target": target,
        "dest": str(dest_dir),
        "packs": pack_names,
        "skill_count": len(installed),
        "skills": installed,
        "dry_run": dry_run,
    }


def generate_mcp_config(target: str = "generic") -> dict[str, Any]:
    """Generate ready-to-use MCP server configuration for any supported Agent host."""
    py = posix_path(best_mcp_python())
    entry = mcp_entry_script()
    env = build_mcp_env()
    mcp_entry = build_std_mcp_entry()
    cmd_wrapper = str(paths.KIT_ROOT / "mathagent-mcp.cmd")
    t = target.strip().lower()

    if t == "claude":
        return {
            "target": "claude",
            "cli_command": (
                f'claude mcp add {MCP_SERVER_NAME} -e PYTHONPATH="{env["PYTHONPATH"]}" '
                f'-e MATHAGENT_KIT_ROOT="{env["MATHAGENT_KIT_ROOT"]}" -- "{py}" -X utf8 "{entry}"'
            ),
            "settings_json_snippet": {"mcpServers": {MCP_SERVER_NAME: mcp_entry}},
            "windows_cmd_wrapper": cmd_wrapper,
        }
    if t == "codex":
        env_lines = "\n".join(f'{k} = "{v}"' for k, v in env.items())
        toml_snippet = (
            f"[mcp_servers.{MCP_SERVER_NAME}]\n"
            f'command = "{py}"\n'
            f'args = ["-X", "utf8", "{entry}"]\n'
            "tool_timeout_sec = 300\n\n"
            f"[mcp_servers.{MCP_SERVER_NAME}.env]\n"
            f"{env_lines}\n"
        )
        return {
            "target": "codex",
            "cli_command": (
                f'codex mcp add {MCP_SERVER_NAME} --env PYTHONPATH="{env["PYTHONPATH"]}" '
                f'--env MATHAGENT_KIT_ROOT="{env["MATHAGENT_KIT_ROOT"]}" -- "{py}" -X utf8 "{entry}"'
            ),
            "config_toml_snippet": toml_snippet,
            "settings_json_snippet": {"mcpServers": {MCP_SERVER_NAME: mcp_entry}},
        }
    if t in ("dsh", "deepseek"):
        env_yaml = "\n".join(f"          {k}: '{v}'" for k, v in env.items())
        yaml_snippet = (
            "- insert:\n"
            "    - id: mathagent-modeling-mcp\n"
            "      name: '@deepseek-ai/dsh-mcp-client'\n"
            "      config:\n"
            f"        serverName: {MCP_SERVER_NAME}\n"
            "        transport: stdio\n"
            f"        command: '{py}'\n"
            "        args:\n"
            "          - '-X'\n"
            "          - 'utf8'\n"
            f"          - '{entry}'\n"
            "        env:\n"
            f"{env_yaml}\n"
            "        toolCallTimeoutMs: 300000\n"
            "        failOnStartupError: false\n"
        )
        return {
            "target": "dsh",
            "recommended_mode": "Skills + `mma` CLI + stdio MCP (18 tools)",
            "skills_install_cmd": f'"{paths.KIT_ROOT / "mma.cmd"}" install-skills --target dsh',
            "cordis_patch_yaml_snippet": yaml_snippet,
            "mcp_json_snippet": {"mcpServers": {MCP_SERVER_NAME: mcp_entry}},
            "cli_wrapper": str(paths.KIT_ROOT / "mma.cmd"),
            "server_script": entry,
        }
    if t in ("antigravity", "cursor"):
        cfg_file = "~/.gemini/config/mcp_config.json" if t == "antigravity" else "~/.cursor/mcp.json"
        return {
            "target": t,
            "config_file": cfg_file,
            "mcpServers": {MCP_SERVER_NAME: mcp_entry},
            "windows_cmd_wrapper": cmd_wrapper,
        }
    return {
        "target": "generic",
        "mcpServers": {MCP_SERVER_NAME: mcp_entry},
        "windows_cmd_wrapper": cmd_wrapper,
    }

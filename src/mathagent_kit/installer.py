"""Unified multi-agent Skill installer & MCP config generator (Antigravity / DSH / Claude / Codex / Cursor / Agents)."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from . import __version__, config, paths, runtime, routing
from .legacy_skills import LEGACY_SKILLS

MCP_SERVER_NAME = "mathagent-modeling"
SKILL_OWNER_MARKER = ".mathagent-kit-owned.json"
SKILL_OWNER_ID = "mathagent-modeling-kit"
BACKUP_DIR_NAME = "_mathagent_backups"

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
        # Codex discovers both roots. The shared installation must have one owner.
        if (routing.entry_dir() / "SKILL.md").is_file():
            return home / ".agents" / "skills"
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


def iter_pack_skills(packs: list[str] | None = None) -> tuple[list[str], list[tuple[str, Path]]]:
    """Return normalized pack names and ordered (pack_name, skill_dir) pairs from kit assets."""
    pack_names: list[str] = []
    for p in (packs or ["core", "writing", "figures"]):
        key = PACK_ALIASES.get(p.strip().lower())
        if not key:
            raise ValueError(f"Unknown pack '{p}'. Valid: core, writing, figures")
        if key not in pack_names:
            pack_names.append(key)

    if (routing.entry_dir() / "SKILL.md").is_file():
        # A legacy --packs selector must never leave the sole router half installed.
        return [PACK_ALIASES["core"]], [(PACK_ALIASES["core"], routing.entry_dir())]

    items: list[tuple[str, Path]] = []
    for pack in pack_names:
        pack_dir = paths.SKILLS_DIR / pack
        if not pack_dir.is_dir():
            continue
        for sk_dir in sorted(pack_dir.iterdir()):
            if sk_dir.is_dir() and (sk_dir / "SKILL.md").is_file():
                items.append((pack, sk_dir))
    return pack_names, items


def read_skill_owner_marker(skill_dir: Path) -> dict[str, Any] | None:
    """Read ownership marker metadata for a real (non-symlink) installed skill directory."""
    try:
        if skill_dir.is_symlink() or not skill_dir.is_dir():
            return None
        marker = skill_dir / SKILL_OWNER_MARKER
        if marker.is_symlink() or not marker.is_file():
            return None
        data = json.loads(marker.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else None
    except Exception:
        return None


def is_owned_skill_dir(skill_dir: Path, *, expected_skill: str | None = None) -> bool:
    """Return True only when skill_dir has a valid ownership marker written by this kit."""
    data = read_skill_owner_marker(skill_dir)
    if not data:
        return False
    if data.get("owner") != SKILL_OWNER_ID:
        return False
    if expected_skill is not None and data.get("skill") != expected_skill:
        return False
    return True


def _next_backup_path(dest_dir: Path, skill_name: str, stamp: str, reserved: set[Path]) -> Path:
    backup_root = dest_dir.parent / BACKUP_DIR_NAME / dest_dir.name
    base = f"{skill_name}.before-mathagent-{stamp}"
    cand = backup_root / base
    idx = 1
    while cand.exists() or cand.is_symlink() or cand in reserved:
        cand = backup_root / f"{base}-{idx}"
        idx += 1
    reserved.add(cand)
    return cand


def _install_single_skill(
    sk_dir: Path,
    dst: Path,
    *,
    pack: str,
    backup_path: Path | None,
) -> None:
    """Stage skill copy + ownership marker, non-destructively back up unowned targets, then swap in."""
    dest_dir = dst.parent
    dest_dir.mkdir(parents=True, exist_ok=True)
    stage_base = f".mathagent-stage-{sk_dir.name}-{os.getpid()}"
    staged = dest_dir / stage_base
    n = 1
    while staged.exists() or staged.is_symlink():
        staged = dest_dir / f"{stage_base}-{n}"
        n += 1

    moved_to_backup = False
    try:
        shutil.copytree(sk_dir, staged, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
        marker_payload = {
            "owner": SKILL_OWNER_ID,
            "skill": sk_dir.name,
            "pack": pack,
            "version": __version__,
            "kit_root": posix_path(paths.KIT_ROOT),
            "installed_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        }
        (staged / SKILL_OWNER_MARKER).write_text(
            json.dumps(marker_payload, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        if backup_path is not None:
            backup_path.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(dst), str(backup_path))
            moved_to_backup = True
        elif dst.exists() or dst.is_symlink():
            shutil.rmtree(dst)
        staged.rename(dst)
    except Exception:
        if staged.exists():
            shutil.rmtree(staged, ignore_errors=True)
        if moved_to_backup and backup_path is not None and (backup_path.exists() or backup_path.is_symlink()) and not (dst.exists() or dst.is_symlink()):
            try:
                shutil.move(str(backup_path), str(dst))
            except Exception:
                pass
        raise


def _plain(path: Path) -> bool:
    # Treat Windows junctions as links on Python 3.11 too.
    return not (path.is_symlink() or getattr(path.lstat(), "st_file_attributes", 0) & 0x400)


def _retire_legacy(dest_dir, stamp, reserved, dry_run):
    """Back up known registrations outside the discovery tree. Never rely on name alone."""
    roots = [dest_dir]
    native = Path.home() / ".codex" / "skills"
    if dest_dir == default_skill_dest("agents") and native.resolve() != dest_dir.resolve():
        roots.append(native)
    migrated, preserved = [], []
    for root in roots:
        if not root.is_dir() or not _plain(root):
            continue
        for name, known in LEGACY_SKILLS.items():
            if root == dest_dir and name == routing.ENTRY:
                continue
            folder = root / name
            doc = folder / "SKILL.md"
            if not doc.is_file():
                continue
            try:
                digest = hashlib.sha256(doc.read_text(encoding="utf-8-sig").encode()).hexdigest()
                match = _plain(folder) and _plain(doc) and digest in known
            except (UnicodeError, OSError):
                match = False
            if not match:
                preserved.append(str(doc))
                continue
            backup = _next_backup_path(root, name, stamp, reserved)
            migrated.append({"skill":name, "original":str(folder), "backup":str(backup)})
            if not dry_run:
                backup.parent.mkdir(parents=True, exist_ok=True)
                folder.rename(backup)
    return migrated, preserved


def install_skills(
    target: str = "agents",
    *,
    packs: list[str] | None = None,
    dest: Path | None = None,
    dry_run: bool = False,
) -> dict[str, Any]:
    """Install selected math modeling skill packs with ownership markers and visible non-destructive backups."""
    dest_dir = dest.expanduser().resolve() if dest else default_skill_dest(target)
    pack_names, skill_items = iter_pack_skills(packs)

    single = any(sk.name == routing.ENTRY for _, sk in skill_items)
    if single and dest_dir == Path.home() / ".codex" / "skills":
        dest_dir = default_skill_dest("agents")
    installed: list[str] = []
    replaced_owned: list[str] = []
    backups: list[dict[str, str]] = []
    reserved_backups: set[Path] = set()
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")

    for pack, sk_dir in skill_items:
        dst = dest_dir / sk_dir.name
        dst_present = dst.exists() or dst.is_symlink()
        bak_path: Path | None = None
        if dst_present:
            if is_owned_skill_dir(dst, expected_skill=sk_dir.name):
                replaced_owned.append(sk_dir.name)
            else:
                bak_path = _next_backup_path(dest_dir, sk_dir.name, stamp, reserved_backups)
                backups.append({
                    "skill": sk_dir.name,
                    "original": str(dst),
                    "backup": str(bak_path),
                })

        installed.append(sk_dir.name)
        if not dry_run:
            _install_single_skill(sk_dir, dst, pack=pack, backup_path=bak_path)

    migrated, preserved = _retire_legacy(dest_dir, stamp, reserved_backups, dry_run) if single else ([], [])
    return {
        "ok": True,
        "target": target,
        "dest": str(dest_dir),
        "migrated": migrated,
        "preserved": preserved,
        "packs": pack_names,
        "skill_count": len(installed),
        "skills": installed,
        "replaced_owned": replaced_owned,
        "backups": backups,
        "backup_dir": str(dest_dir.parent / BACKUP_DIR_NAME / dest_dir.name) if backups or migrated else None,
        "ownership_marker": SKILL_OWNER_MARKER,
        "dry_run": dry_run,
    }


def uninstall_skills(
    dest_or_target: Path | str = "agents",
    *,
    packs: list[str] | None = None,
    dest: Path | None = None,
    dry_run: bool = False,
) -> dict[str, Any]:
    """Remove only kit-owned skills matching our ownership marker; preserve unowned same-named skills and backups."""
    if dest is not None:
        dest_dir = Path(dest).expanduser().resolve()
    elif isinstance(dest_or_target, Path):
        dest_dir = dest_or_target.expanduser().resolve()
    elif dest_or_target.strip().lower() in (*ALL_TARGETS, "deepseek", "universal", "universal_agents"):
        dest_dir = default_skill_dest(dest_or_target)
    else:
        dest_dir = Path(dest_or_target).expanduser().resolve()

    pack_names, skill_items = iter_pack_skills(packs)
    if any(sk.name == routing.ENTRY for _, sk in skill_items):
        if dest_dir == Path.home() / ".codex" / "skills":
            dest_dir = default_skill_dest("agents")
        skill_items.extend(("legacy", Path(name)) for name in LEGACY_SKILLS)
    removed: list[str] = []
    skipped_unowned: list[str] = []

    if dest_dir.is_dir():
        seen: set[str] = set()
        for _, sk_dir in skill_items:
            nm = sk_dir.name
            if nm in seen:
                continue
            seen.add(nm)
            t = dest_dir / nm
            if not (t.exists() or t.is_symlink()):
                continue
            if _plain(t) and is_owned_skill_dir(t, expected_skill=nm):
                removed.append(nm)
                if not dry_run:
                    shutil.rmtree(t)
            else:
                skipped_unowned.append(nm)

    return {
        "ok": True,
        "dest": str(dest_dir),
        "packs": pack_names,
        "removed_count": len(removed),
        "removed": removed,
        "skipped_unowned_count": len(skipped_unowned),
        "skipped_unowned": skipped_unowned,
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
            "recommended_mode": "Skills + `mma` CLI + stdio MCP",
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

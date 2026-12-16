"""One-command universal setup: offline/cross-platform runtime + global CLI + config + all local Agents.

Auto-detects and configures (with backup & idempotent merge):
- Claude Code  (~/.claude/skills/ + ~/.claude.json)
- Codex        (~/.agents/skills/ + ~/.codex/config.toml)
- DSH          (~/.dsh/skills/ + ~/.dsh/profiles/*/cordis.patch.yml)
- Antigravity  (~/.gemini/config/skills/ + ~/.gemini/config/mcp_config.json)
- Cursor       (~/.cursor/skills-cursor/ + ~/.cursor/mcp.json)
- Universal    (~/.agents/skills/)
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

from . import config, installer, paths, runtime

MCP_SERVER_NAME = installer.MCP_SERVER_NAME
BEGIN_MARKER = "# BEGIN mathagent-modeling MCP"
END_MARKER = "# END mathagent-modeling MCP"


def _posix(p: Path | str) -> str:
    return installer.posix_path(p)


def _backup_once(path: Path) -> Path | None:
    if not path.is_file() or path.stat().st_size == 0:
        return None
    stamp = datetime.now().strftime("%Y%m%d")
    bak = path.with_name(f"{path.name}.before-mathagent-{stamp}.bak")
    if not bak.exists():
        shutil.copy2(path, bak)
    return bak


def _ensure_offline_runtime(
    *,
    with_texlive: bool = False,
    install_deps: bool = False,
    dry_run: bool = False,
) -> dict[str, Any]:
    rt_dest = paths.KIT_ROOT / "runtime"

    # macOS / Linux cross-platform guidance & optional dependency bootstrap
    if sys.platform != "win32":
        req_file = paths.KIT_ROOT / "requirements.txt"
        hints: list[str] = []
        if not runtime.find_binary("node"):
            hints.append("Node.js missing (needed for Word native OMML equations): install via Homebrew/apt/nvm")
        if not runtime.find_binary("pandoc"):
            hints.append("Pandoc missing: install via `brew install pandoc` or `apt install pandoc`")
        if not runtime.find_binary("xelatex"):
            hints.append("XeLaTeX missing: install TeX Live / MacTeX for PDF compilation")
        if install_deps and req_file.is_file():
            if dry_run:
                return {"status": "dry_run", "platform": sys.platform, "would_install": str(req_file), "hints": hints}
            uv = shutil.which("uv")
            cmd = [uv, "pip", "install", "-r", str(req_file)] if uv else [sys.executable, "-m", "pip", "install", "-r", str(req_file)]
            proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
            return {
                "status": "deps_installed" if proc.returncode == 0 else "deps_failed",
                "platform": sys.platform,
                "returncode": proc.returncode,
                "tail": (proc.stderr or proc.stdout or "")[-400:],
                "hints": hints,
            }
        return {
            "status": "host_unix_runtime",
            "platform": sys.platform,
            "note": "Portable zip contains Windows binaries; using host Python/tools on macOS/Linux (pass --install-deps to install requirements.txt).",
            "hints": hints,
        }

    needed: list[str] = []
    checks = {
        "python": rt_dest / "python" / "python.exe",
        "drawio": rt_dest / "draw.io" / "draw.io.exe",
        "pandoc": rt_dest / "pandoc" / "pandoc.exe",
    }
    for comp, marker in checks.items():
        if not marker.is_file():
            needed.append(comp)
    if not (rt_dest / "node" / "node.exe").is_file() and not runtime.find_binary("node"):
        needed.append("node")
    if with_texlive or not runtime.find_binary("xelatex"):
        if not (rt_dest / "texlive" / "bin").is_dir():
            needed.append("texlive")

    if not needed:
        return {"status": "ready", "runtime_dir": str(rt_dest), "extracted": []}

    zip_p = paths.find_portable_zip()
    if not zip_p:
        return {
            "status": "skipped_no_zip",
            "missing": needed,
            "note": "Portable zip not found next to kit; using host binaries.",
        }
    if dry_run:
        return {"status": "dry_run", "would_extract": needed, "from_zip": str(zip_p)}

    res = runtime.extract_runtime_from_zip(zip_p, needed, dest_root=rt_dest)
    return {"status": "extracted", "runtime_dir": res["runtime_dir"], "extracted": needed, "files": res["extracted_files"]}


def _discover_host_pythons() -> list[str]:
    """Find host Python interpreters on PATH (excluding our bundled runtime/python) so global `mma` works in all shells."""
    found: list[str] = []
    seen: set[str] = set()
    rt_root = str((paths.KIT_ROOT / "runtime").resolve()).lower()

    def add(p: str | None) -> None:
        if not p:
            return
        try:
            rp = str(Path(p).resolve())
        except OSError:
            return
        low = rp.lower()
        if low.startswith(rt_root) or "\\windowsapps\\" in low or low in seen or not _safe_is_file(Path(rp)):
            return
        seen.add(low)
        found.append(rp)

    add(shutil.which("python"))
    add(shutil.which("python3"))
    for entry in os.environ.get("PATH", "").split(os.pathsep):
        if not entry:
            continue
        for exe in ("python.exe", "python3"):
            cand = Path(entry) / exe
            if _safe_is_file(cand):
                add(str(cand))
    if not found:
        add(sys.executable)
    return found


def _install_global_cli(*, dry_run: bool = False) -> dict[str, Any]:
    """Install editable package into discovered host Pythons and register .pth inside bundled runtime Python."""
    host_pys = _discover_host_pythons()
    out: dict[str, Any] = {"host_pythons": host_pys, "host_pip": {}, "runtime_pth": "skipped"}
    if dry_run:
        out["host_pip"] = {p: "dry_run" for p in host_pys}
        out["runtime_pth"] = "dry_run"
        return out

    for hpy in host_pys[:3]:
        proc = subprocess.run(
            [hpy, "-m", "pip", "install", "--no-build-isolation", "--no-deps", "-e", str(paths.KIT_ROOT)],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        if proc.returncode != 0 and "setuptools" in (proc.stderr or "").lower():
            proc = subprocess.run(
                [hpy, "-m", "pip", "install", "--no-deps", "-e", str(paths.KIT_ROOT)],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
            )
        out["host_pip"][hpy] = "ok" if proc.returncode == 0 else f"failed (rc={proc.returncode}): {proc.stderr[-200:]}"

    rt_py = runtime.find_runtime_python()
    if rt_py:
        sp = rt_py.parent / "Lib" / "site-packages"
        if sp.is_dir():
            pth_file = sp / "mathagent_kit.pth"
            pth_content = "\n".join([
                str(paths.SRC_DIR),
                str(paths.VENDOR_TOOLS_DIR),
                str(paths.VENDOR_SCRIPTS_DIR),
                "import os, sys; [sys.path.insert(0, p) for p in reversed([os.getcwd()] + [x for x in os.environ.get('PYTHONPATH', '').split(os.pathsep) if x]) if p and p not in sys.path]",
            ]) + "\n"
            pth_file.write_text(pth_content, encoding="utf-8")
            out["runtime_pth"] = str(pth_file)
    out["mma_on_path"] = shutil.which("mma") or shutil.which("mma.exe")
    out["mcp_on_path"] = shutil.which("mathagent-mcp") or shutil.which("mathagent-mcp.exe")
    return out


def _ensure_user_config(
    *,
    api_url: str = "",
    api_key: str = "",
    model: str = "",
    dry_run: bool = False,
) -> dict[str, Any]:
    cfg_path = paths.USER_CONFIG_FILE
    rt = config.resolve_runtime_dir()
    rt_str = _posix(rt) if rt else ""
    if dry_run:
        return {"config_file": str(cfg_path), "status": "dry_run", "runtime_dir": rt_str}

    cfg_path.parent.mkdir(parents=True, exist_ok=True)
    if not cfg_path.is_file():
        tpl = (paths.KIT_ROOT / "config.example.toml").read_text(encoding="utf-8")
        if rt_str:
            tpl = re.sub(r'^dir\s*=\s*""', f'dir = "{rt_str}"', tpl, count=1, flags=re.M)
        if api_url:
            tpl = re.sub(r'^base_url\s*=\s*"https://api\.openai\.com/v1"', f'base_url = "{api_url}"', tpl, count=1, flags=re.M)
        if api_key:
            tpl = re.sub(r'^api_key\s*=\s*""', f'api_key = "{api_key}"', tpl, count=1, flags=re.M)
        if model:
            tpl = re.sub(r'^model\s*=\s*"gpt-5\.4"', f'model = "{model}"', tpl, count=1, flags=re.M)
        cfg_path.write_text(tpl, encoding="utf-8")
        return {"config_file": str(cfg_path), "status": "created", "runtime_dir": rt_str}

    txt = cfg_path.read_text(encoding="utf-8")
    updated = False
    if rt_str and re.search(r'^dir\s*=\s*""', txt, flags=re.M):
        txt = re.sub(r'^dir\s*=\s*""', f'dir = "{rt_str}"', txt, count=1, flags=re.M)
        updated = True
    if updated:
        cfg_path.write_text(txt, encoding="utf-8")
    return {"config_file": str(cfg_path), "status": "updated" if updated else "preserved", "runtime_dir": rt_str}


def _merge_json_mcp(json_path: Path, server_cfg: dict[str, Any], *, remove: bool = False, dry_run: bool = False) -> str:
    if dry_run:
        return f"dry_run ({'remove' if remove else 'merge'} -> {json_path})"
    data: dict[str, Any] = {}
    if json_path.is_file():
        raw = json_path.read_text(encoding="utf-8-sig", errors="replace").strip()
        if raw:
            data = json.loads(raw)
        _backup_once(json_path)
    else:
        json_path.parent.mkdir(parents=True, exist_ok=True)

    servers = data.setdefault("mcpServers", {})
    if not isinstance(servers, dict):
        servers = {}
        data["mcpServers"] = servers

    if remove:
        if MCP_SERVER_NAME in servers:
            del servers[MCP_SERVER_NAME]
            json_path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            return f"removed from {json_path}"
        return f"not present in {json_path}"

    servers[MCP_SERVER_NAME] = server_cfg
    json_path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return f"merged into {json_path}"


def _replace_marked_block(path: Path, new_block: str, *, remove: bool = False, dry_run: bool = False) -> str:
    if not path.is_file():
        if remove:
            return f"missing ({path})"
        if dry_run:
            return f"dry_run (create {path})"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(new_block.strip() + "\n", encoding="utf-8")
        return f"created {path}"

    if dry_run:
        return f"dry_run ({'remove' if remove else 'update'} -> {path})"

    _backup_once(path)
    txt = path.read_text(encoding="utf-8", errors="replace")
    pat = re.compile(rf"\n?{re.escape(BEGIN_MARKER)}[\s\S]*?{re.escape(END_MARKER)}\n?", re.M)
    cleaned = pat.sub("\n", txt).rstrip()
    # Recover cleanly if external YAML tools stripped the BEGIN comment while leaving our DSH entry.
    orphan_dsh_pat = re.compile(
        rf"\n?- insert:\s*\n\s+- id: mathagent-modeling-mcp\b[\s\S]*?(?=\n(?:-\s|\Z|{re.escape(END_MARKER)}))(?:\n?{re.escape(END_MARKER)})?",
        re.M,
    )
    cleaned = orphan_dsh_pat.sub("", cleaned).rstrip()

    if remove:
        path.write_text(cleaned + "\n", encoding="utf-8")
        return f"removed from {path}"

    final = (cleaned + "\n\n" + new_block.strip() + "\n") if cleaned else (new_block.strip() + "\n")
    path.write_text(final, encoding="utf-8")
    return f"merged into {path}"


def _codex_toml_block(py: Path, env: dict[str, str]) -> str:
    env_lines = "\n".join(f'{k} = "{v}"' for k, v in env.items())
    return (
        f"{BEGIN_MARKER}\n"
        f"[mcp_servers.{MCP_SERVER_NAME}]\n"
        f'command = "{_posix(py)}"\n'
        f'args = ["-X", "utf8", "{installer.mcp_entry_script()}"]\n'
        "tool_timeout_sec = 300\n\n"
        f"[mcp_servers.{MCP_SERVER_NAME}.env]\n"
        f"{env_lines}\n"
        f"{END_MARKER}"
    )


def _dsh_yaml_block(py: Path, env: dict[str, str]) -> str:
    env_lines = "\n".join(f"          {k}: '{v}'" for k, v in env.items())
    return (
        f"{BEGIN_MARKER}\n"
        "# MathAgent Modeling Kit — modeling/figure/gate/compile MCP tools\n"
        "- insert:\n"
        "    - id: mathagent-modeling-mcp\n"
        "      name: '@deepseek-ai/dsh-mcp-client'\n"
        "      config:\n"
        f"        serverName: {MCP_SERVER_NAME}\n"
        "        transport: stdio\n"
        f"        command: '{_posix(py)}'\n"
        "        args:\n"
        "          - '-X'\n"
        "          - 'utf8'\n"
        f"          - '{installer.mcp_entry_script()}'\n"
        "        env:\n"
        f"{env_lines}\n"
        "        toolCallTimeoutMs: 300000\n"
        "        failOnStartupError: false\n"
        f"{END_MARKER}"
    )


def _remove_installed_skills(dest_dir: Path, *, dry_run: bool = False) -> int:
    return installer.uninstall_skills(dest_dir, dry_run=dry_run)["removed_count"]


def _safe_is_dir(p: Path) -> bool:
    try:
        return p.is_dir()
    except OSError:
        return False


def _safe_is_file(p: Path) -> bool:
    try:
        return p.is_file()
    except OSError:
        return False


def detect_agents() -> dict[str, dict[str, Any]]:
    home = Path.home()
    dsh_profiles = []
    dsh_prof_root = home / ".dsh" / "profiles"
    if _safe_is_dir(dsh_prof_root):
        seen_profs: set[str] = set()
        for prof in ("desktop", "web", "tui", "headless", "acp"):
            pf = dsh_prof_root / prof / "cordis.patch.yml"
            if _safe_is_file(pf):
                dsh_profiles.append(pf)
                seen_profs.add(prof)
        for pdir in sorted(dsh_prof_root.iterdir()):
            if pdir.is_dir() and pdir.name not in seen_profs:
                pf = pdir / "cordis.patch.yml"
                if _safe_is_file(pf):
                    dsh_profiles.append(pf)
    return {
        "claude": {
            "detected": _safe_is_dir(home / ".claude") or _safe_is_file(home / ".claude.json"),
            "skills_dir": installer.default_skill_dest("claude"),
            "mcp_file": home / ".claude.json",
        },
        "codex": {
            "detected": _safe_is_dir(home / ".codex"),
            "skills_dir": installer.default_skill_dest("codex"),
            "mcp_file": home / ".codex" / "config.toml",
        },
        "dsh": {
            "detected": _safe_is_dir(home / ".dsh"),
            "skills_dir": installer.default_skill_dest("dsh"),
            "mcp_files": dsh_profiles,
        },
        "antigravity": {
            "detected": _safe_is_dir(home / ".gemini" / "config") or _safe_is_dir(home / ".gemini" / "antigravity"),
            "skills_dir": installer.default_skill_dest("antigravity"),
            "mcp_file": home / ".gemini" / "config" / "mcp_config.json",
        },
        "cursor": {
            "detected": _safe_is_dir(home / ".cursor"),
            "skills_dir": installer.default_skill_dest("cursor"),
            "mcp_file": home / ".cursor" / "mcp.json",
        },
        "universal_agents": {
            "detected": True,
            "skills_dir": installer.default_skill_dest("agents"),
        },
    }


def _check_skill_content(agent: str, dest: Path, skills: list[tuple[str, Path]]) -> dict[str, Any]:
    """Compare SKILL.md, independent of the ownership marker and release number."""
    missing, drifted, unreadable = [], [], []
    owned, present, affected = set(), set(), set()
    installed = 0
    for pack, source in skills:
        name = source.name
        target = dest / name
        document = target / "SKILL.md"
        if target.exists() or target.is_symlink():
            present.add(name)
            if installer.is_owned_skill_dir(target, expected_skill=name):
                owned.add(name)
        if not _safe_is_file(document):
            missing.append(name)
        else:
            installed += 1
            try:
                # Text mode normalizes CRLF/LF. A UTF-8 BOM alone is not a local edit.
                if document.read_text(encoding="utf-8-sig") == (source / "SKILL.md").read_text(encoding="utf-8-sig"):
                    required = [*source.rglob("GUIDE.md"), *source.glob("references/full-workflow.md")]
                    if all((target/p.relative_to(source)).is_file() and
                           (target/p.relative_to(source)).read_text(encoding="utf-8-sig") ==
                           p.read_text(encoding="utf-8-sig") for p in required):
                        continue
            except (OSError, UnicodeError):
                unreadable.append(name)
            else:
                drifted.append(name)
        affected.add(pack)

    total = len(skills)
    result = {
        "skills_installed": f"{installed}/{total}",
        "skills_owned": f"{len(owned)}/{total}",
        "skills_current": f"{installed - len(drifted) - len(unreadable)}/{total}",
        "skills_drifted": drifted,
        "skills_unreadable": unreadable,
        "skills_missing": missing,
    }
    if affected:
        # install-skills replaces entire packs, including current siblings of a stale file.
        target = "agents" if agent == "universal_agents" else agent
        packs = [key for key, pack in installer.PACK_ALIASES.items() if pack in affected and key != pack]
        scope = [source.name for pack, source in skills if pack in affected]
        command = f"mma install-skills --target {target} --packs {','.join(packs)}"
        result["skills_upgrade"] = {
            "dry_run": command + " --dry-run",
            "install": command,
            "skills": scope,
            "replace_without_backup": [name for name in scope if name in owned],
            "automatic_backup": [name for name in scope if name in present and name not in owned],
            "backup_dir": str(dest.parent / installer.BACKUP_DIR_NAME / dest.name),
            "guidance": (
                "Review local changes first. Save custom files outside the skills directory before installing. "
                "All kit-owned directories in these packs are replaced without backup. "
                "Only unowned same-name entries are backed up automatically."
            ),
        }
    return result


def check_setup_status() -> dict[str, Any]:
    agents = detect_agents()
    _, skill_items = installer.iter_pack_skills(["core", "writing", "figures"])
    html_cap = runtime.check_html_renderer()
    status: dict[str, Any] = {
        "kit_root": str(paths.KIT_ROOT),
        "runtime_python": str(runtime.find_runtime_python() or ""),
        "node": runtime.find_binary("node") or "",
        "html_pdf_renderer": f"{html_cap['backend']} ({html_cap['binary']})" if html_cap["ready"] else "",
        "drawio": runtime.find_binary("drawio") or "",
        "pandoc": runtime.find_binary("pandoc") or "",
        "xelatex": runtime.find_binary("xelatex") or "",
        "global_mma": shutil.which("mma") or shutil.which("mma.exe") or "",
        "config_file": str(paths.USER_CONFIG_FILE),
        "config_exists": _safe_is_file(paths.USER_CONFIG_FILE),
        "expected_skills": len(skill_items),
        "agents": {},
    }
    for name, info in agents.items():
        if not info["detected"]:
            status["agents"][name] = {"detected": False}
            continue
        sk_dir: Path = info["skills_dir"]
        entry: dict[str, Any] = {
            "detected": True,
            "skills_dir": str(sk_dir),
            **_check_skill_content(name, sk_dir, skill_items),
        }
        if "mcp_file" in info:
            mf: Path = info["mcp_file"]
            has_mcp = _safe_is_file(mf) and (MCP_SERVER_NAME in mf.read_text(encoding="utf-8", errors="replace"))
            entry["mcp_file"] = str(mf)
            entry["mcp_configured"] = has_mcp
        elif "mcp_files" in info:
            mfs = []
            for mf in info["mcp_files"]:
                has_mcp = _safe_is_file(mf) and (MCP_SERVER_NAME in mf.read_text(encoding="utf-8", errors="replace"))
                mfs.append({"file": str(mf), "mcp_configured": has_mcp})
            entry["mcp_profiles"] = mfs
        status["agents"][name] = entry
    return status


def run_universal_setup(
    *,
    with_texlive: bool = False,
    install_deps: bool = False,
    api_url: str = "",
    api_key: str = "",
    model: str = "",
    dry_run: bool = False,
    uninstall: bool = False,
) -> dict[str, Any]:
    """Execute full one-command setup (or clean uninstall) across all detected local agents."""
    report: dict[str, Any] = {"mode": "uninstall" if uninstall else "install", "dry_run": dry_run}

    if not uninstall:
        report["offline_runtime"] = _ensure_offline_runtime(
            with_texlive=with_texlive, install_deps=install_deps, dry_run=dry_run
        )
        report["global_cli"] = _install_global_cli(dry_run=dry_run)
        report["user_config"] = _ensure_user_config(api_url=api_url, api_key=api_key, model=model, dry_run=dry_run)

    py = installer.best_mcp_python()
    env = installer.build_mcp_env()
    std_mcp_entry = installer.build_std_mcp_entry()

    agents = detect_agents()
    agents_report: dict[str, Any] = {}
    installed_roots = {}

    for name, info in agents.items():
        if not info["detected"]:
            agents_report[name] = {"detected": False, "action": "skipped"}
            continue
        sk_dir: Path = info["skills_dir"]
        if uninstall:
            uninst = installer.uninstall_skills(sk_dir, dry_run=dry_run)
            act: dict[str, Any] = {
                "detected": True,
                "skills_removed": uninst["removed_count"],
                "skills_skipped_unowned": uninst["skipped_unowned"],
            }
            if name in ("claude", "antigravity", "cursor"):
                act["mcp"] = _merge_json_mcp(info["mcp_file"], std_mcp_entry, remove=True, dry_run=dry_run)
            elif name == "codex":
                act["mcp"] = _replace_marked_block(info["mcp_file"], "", remove=True, dry_run=dry_run)
            elif name == "dsh":
                act["mcp"] = [_replace_marked_block(pf, "", remove=True, dry_run=dry_run) for pf in info["mcp_files"]]
            agents_report[name] = act
            continue

        if sk_dir not in installed_roots:
            installed_roots[sk_dir] = installer.install_skills("custom", dest=sk_dir, dry_run=dry_run)
        sk_res = installed_roots[sk_dir]
        act = {
            "detected": True,
            "skills_dir": str(sk_dir),
            "skills_installed": sk_res["skill_count"],
            "backups": sk_res["backups"],
            "migrated": sk_res["migrated"],
            "preserved": sk_res["preserved"],
        }

        if name in ("claude", "antigravity", "cursor"):
            act["mcp"] = _merge_json_mcp(info["mcp_file"], std_mcp_entry, remove=False, dry_run=dry_run)
        elif name == "codex":
            act["mcp"] = _replace_marked_block(info["mcp_file"], _codex_toml_block(py, env), remove=False, dry_run=dry_run)
        elif name == "dsh":
            act["mcp"] = [_replace_marked_block(pf, _dsh_yaml_block(py, env), remove=False, dry_run=dry_run) for pf in info["mcp_files"]]

        agents_report[name] = act

    report["mcp_python"] = str(py)
    report["agents"] = agents_report
    return report

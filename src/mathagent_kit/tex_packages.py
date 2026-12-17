"""Repair distribution-managed TeX dependencies after a specific compiler diagnostic."""
from __future__ import annotations

import re
import shutil
import subprocess
import tempfile
from pathlib import Path

# Never feed manuscript paths, missing chapters, figures, .bib data, or command
# fragments to a package manager. Only distribution file basenames are eligible.
_FILE = r"([A-Za-z0-9][A-Za-z0-9_.+-]{0,100}\.(?:sty|cls|def|bst|fd|tfm|ldf|clo|bbx|cbx|lbx))"
_ERRORS = [
    re.compile(r"File\s+[\x60'\"]" + _FILE + r"['\"]\s+not found", re.I),
    re.compile(r"I couldn't open style file\s+" + _FILE + r"(?:\s|$)", re.I),
    re.compile(r"I can't find file\s+[\x60'\"]" + _FILE + r"['\"]", re.I),
]
_PACKAGE = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9_.+-]*:$", re.M)
_FALSE = {"false", "0", "no", "off"}


def missing_file(log):
    for pattern in _ERRORS:
        match = pattern.search(log)
        if match and ".." not in match[1]:
            return match[1]
    return None


def _texlive(package_file, binary, env, run):
    # Look in the engine's own bin directory first, including tlmgr.bat.
    manager = (shutil.which("tlmgr", path=str(Path(binary).parent)) or
               shutil.which("tlmgr", path=env.get("PATH", "")))
    if not manager:
        return None, "TeX Live 缺少 tlmgr，请安装对应发行版的宏包管理器。"
    with tempfile.TemporaryDirectory(prefix="mma-tlmgr-") as cwd:
        def invoke(*args):
            return run([manager, *args], cwd=cwd, env=env, capture_output=True,
                       text=True, encoding="utf-8", errors="replace", timeout=180)

        result = invoke("search", "--global", "--file", "/" + re.escape(package_file) + "$")
        owners = _PACKAGE.findall(result.stdout or "")
        if result.returncode or not owners:
            return None, (result.stderr or "tlmgr 未找到对应宏包，检查镜像及 TeX Live 版本。")[-450:]
        package = owners[0][:-1]
        result = invoke("install", package)
        if result.returncode:
            return None, (result.stderr or result.stdout or "tlmgr 无法安装，请检查写权限。")[-450:]
        return package, None


def run_with_repair(cmd, run_step, env, reports, run_manager=None):
    """Start offline, retry only a missing dependency, and preserve compiler flags."""
    step = run_step(cmd)
    if not step.returncode:
        return step
    disabled = (env.get("MATHAGENT_OFFLINE", "0").strip().lower() not in _FALSE or
                env.get("MATHAGENT_TEX_AUTO_INSTALL", "").strip().lower() not in {"1", "true", "yes", "on"})
    attempted = set()
    while step.returncode and len(attempted) < 32:
        missing = missing_file((step.stdout or "") + "\n" + (step.stderr or ""))
        if not missing or missing in attempted:
            break
        attempted.add(missing)
        miktex = "--disable-installer" in cmd
        event = {"file": missing, "manager": "MiKTeX" if miktex else "tlmgr", "resolved": False}
        reports.append(event)
        if disabled:
            event["error"] = "已关闭在线补包。请离线安装缺失依赖。"
            break
        try:
            if miktex:
                # Native filename-to-package mapping, no persistent installer setting.
                retry = ["--enable-installer" if arg == "--disable-installer" else arg for arg in cmd]
                step = run_step(retry)
            else:
                package, error = _texlive(missing, cmd[0], env, run_manager or subprocess.run)
                if error:
                    event["error"] = error
                    break
                event["package"] = package
                step = run_step(cmd)
        except (OSError, subprocess.TimeoutExpired) as exc:
            event["error"] = str(exc)
            break
        next_file = missing_file((step.stdout or "") + "\n" + (step.stderr or ""))
        event["resolved"] = not step.returncode or bool(next_file and next_file != missing)
        if miktex or not event["resolved"]:
            break
    return step

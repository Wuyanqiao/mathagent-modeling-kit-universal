"""Runtime discovery, health doctor, subprocess execution, and selective runtime extraction."""

from __future__ import annotations

import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import time
import zipfile
from pathlib import Path
from typing import Any

from . import config, paths

RUNTIME_COMPONENT_PREFIXES = {
    "python": "runtime/python/",
    "texlive": "runtime/texlive/",
    "node": "runtime/node/",
    "drawio": "runtime/draw.io/",
    "pandoc": "runtime/pandoc/",
    "git": "runtime/git/",
}


def find_runtime_python(rt: Path | None = None) -> Path | None:
    rt = rt or config.resolve_runtime_dir()
    if not rt:
        return None
    for cand in (rt / "python" / "python.exe", rt / "python" / "bin" / "python3"):
        if cand.is_file():
            return cand
    return None


def _find_playwright_node(rt: Path | None = None) -> str | None:
    """Locate bundled Node.js shipped inside Playwright's Python driver as zero-install fallback."""
    candidates: list[Path] = []
    if rt:
        candidates.extend([
            rt / "python" / "Lib" / "site-packages" / "playwright" / "driver" / "node.exe",
            rt / "python" / "Lib" / "site-packages" / "playwright" / "driver" / "node",
        ])
    try:
        spec = importlib.util.find_spec("playwright")
        if spec and spec.origin:
            pw_root = Path(spec.origin).resolve().parent
            candidates.extend([
                pw_root / "driver" / "node.exe",
                pw_root / "driver" / "node",
            ])
    except Exception:
        pass
    for cand in candidates:
        if cand.is_file():
            return str(cand.resolve())
    return None


def find_binary(name: str, rt: Path | None = None) -> str | None:
    rt = rt or config.resolve_runtime_dir()
    if rt:
        checks: dict[str, list[Path]] = {
            "node": [rt / "node" / "node.exe", rt / "node" / "bin" / "node"],
            "pandoc": [rt / "pandoc" / "pandoc.exe", rt / "pandoc" / "pandoc"],
            "drawio": [rt / "draw.io" / "draw.io.exe", rt / "draw.io" / "drawio"],
            "xelatex": [
                rt / "texlive" / "bin" / "windows" / "xelatex.exe",
                rt / "texlive" / "bin" / "win32" / "xelatex.exe",
                rt / "texlive" / "bin" / "x86_64-linux" / "xelatex",
                rt / "texlive" / "bin" / "universal-darwin" / "xelatex",
            ],
            "pdflatex": [
                rt / "texlive" / "bin" / "windows" / "pdflatex.exe",
                rt / "texlive" / "bin" / "win32" / "pdflatex.exe",
                rt / "texlive" / "bin" / "x86_64-linux" / "pdflatex",
                rt / "texlive" / "bin" / "universal-darwin" / "pdflatex",
            ],
            "bibtex": [
                rt / "texlive" / "bin" / "windows" / "bibtex.exe",
                rt / "texlive" / "bin" / "win32" / "bibtex.exe",
                rt / "texlive" / "bin" / "x86_64-linux" / "bibtex",
                rt / "texlive" / "bin" / "universal-darwin" / "bibtex",
            ],
            "latexmk": [
                rt / "texlive" / "bin" / "windows" / "latexmk.exe",
                rt / "texlive" / "bin" / "win32" / "latexmk.exe",
                rt / "texlive" / "bin" / "x86_64-linux" / "latexmk",
                rt / "texlive" / "bin" / "universal-darwin" / "latexmk",
            ],
            "git": [rt / "git" / "cmd" / "git.exe", rt / "git" / "bin" / "git"],
        }
        if name in {"lualatex", "biber"}:
            checks[name] = [path.with_name(name + path.suffix) for path in checks["xelatex"]]
        for c in checks.get(name, []):
            if c.is_file():
                return str(c)
    aliases = {"drawio": ["draw.io", "drawio"]}.get(name, [name])
    for alias in aliases:
        found = shutil.which(alias)
        if found:
            return found
    if name == "node":
        for std_path in (
            r"C:\Program Files\nodejs\node.exe",
            r"D:\Program Files\nodejs\node.exe",
            r"D:\nodejs\node.exe",
            "/opt/homebrew/bin/node",
            "/usr/local/bin/node",
        ):
            if Path(std_path).is_file():
                return std_path
        pw_node = _find_playwright_node(rt)
        if pw_node:
            return pw_node
    return None


def check_html_renderer(rt: Path | None = None) -> dict[str, Any]:
    """Check whether HTML->Vector PDF diagram export (Electron / Playwright / Chromium) is ready."""
    el_exe = os.environ.get("MH_ELECTRON_EXE", "").strip()
    if el_exe and Path(el_exe).is_file():
        return {"ready": True, "backend": "electron", "binary": el_exe}
    # Check Chromium/Edge/Chrome availability
    browser_exe = None
    if sys.platform == "win32":
        for p in (
            r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
            r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
            r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        ):
            if Path(p).is_file():
                browser_exe = p
                break
    elif sys.platform == "darwin":
        for p in (
            "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
            "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
        ):
            if Path(p).is_file():
                browser_exe = p
                break
    else:
        for nm in ("chromium", "chromium-browser", "google-chrome", "microsoft-edge"):
            found = shutil.which(nm)
            if found:
                browser_exe = found
                break

    active_py = select_python(prefer_runtime=True)
    has_pw = False
    try:
        if Path(active_py).resolve() == Path(sys.executable).resolve():
            has_pw = importlib.util.find_spec("playwright") is not None
        else:
            p = subprocess.run(
                [active_py, "-c", "import importlib.util; print(1 if importlib.util.find_spec('playwright') else 0)"],
                capture_output=True, text=True, timeout=15,
            )
            has_pw = p.returncode == 0 and p.stdout.strip() == "1"
    except Exception:
        has_pw = False

    if has_pw:
        return {"ready": True, "backend": "playwright", "binary": browser_exe or "bundled-chromium"}
    if browser_exe:
        return {"ready": True, "backend": "cli-chromium", "binary": browser_exe}
    return {"ready": False, "backend": "none", "binary": None}


def select_python(prefer_runtime: bool = True) -> str:
    """Choose best Python interpreter (defaults to bundled 307-pkg scientific Python when mounted)."""
    if prefer_runtime:
        rt_py = find_runtime_python()
        if rt_py:
            return str(rt_py)
    return sys.executable


def check_packages(python_exe: str | None = None) -> dict[str, bool]:
    pkgs = [
        "numpy", "scipy", "pandas", "sympy", "matplotlib", "seaborn",
        "sklearn", "statsmodels", "networkx", "pulp",
        "docx", "pptx", "fitz", "PIL", "openpyxl",
    ]
    if not python_exe or Path(python_exe).resolve() == Path(sys.executable).resolve():
        return {p: importlib.util.find_spec(p) is not None for p in pkgs}
    probe = (
        "import importlib.util, json; "
        f"pkgs={pkgs!r}; "
        "print(json.dumps({p: importlib.util.find_spec(p) is not None for p in pkgs}))"
    )
    try:
        proc = subprocess.run([python_exe, "-c", probe], capture_output=True, text=True, timeout=20)
        if proc.returncode == 0:
            return json.loads(proc.stdout.strip())
    except Exception:
        pass
    return {p: False for p in pkgs}


def check_host_packages() -> dict[str, bool]:
    return check_packages(sys.executable)


def _is_house_style_init(args: list[str]) -> bool:
    """Only the offline style writer and its own options may bypass the image gate."""
    fields = {"--house-style-init", "--seed", "--palette", "--accent",
              "--family", "--look", "--also-ledger"}
    values = {}
    tokens = iter(args)
    for arg in tokens:
        key, equals, value = arg.partition("=")
        if key not in fields or key in values:
            return False
        if not equals:
            value = next(tokens, "")
        if not value or value.startswith("--"):
            return False
        values[key] = value
    return "--house-style-init" in values


def run_python_script(
    script_path: Path,
    args: list[str],
    *,
    cwd: Path | None = None,
    extra_env: dict[str, str] | None = None,
    prefer_runtime: bool = True,
    timeout: int | None = None,
    capture: bool = False,
) -> subprocess.CompletedProcess[str]:
    py = select_python(prefer_runtime=prefer_runtime)
    ws = cwd or Path.cwd()
    env = config.build_tool_env(extra=extra_env, workspace=ws)
    cmd = [py, "-X", "utf8", str(script_path), *args]
    service = {
        "gpt_image.py": "image",
        "data_fig_vision_check.py": "vision",
        "drawio_vision_check.py": "vision",
        "tikz_vision_check.py": "vision",
        "reviewer_client.py": "reviewer",
        "scholar_fetch.py": "literature",
        "arxiv_fetch.py": "literature",
    }.get(script_path.name)
    if service and (script_path.resolve().parent == paths.VENDOR_TOOLS_DIR.resolve()
                    or script_path.resolve().parent.name == "_utils"):
        if service == "vision" and config.project_choices(ws) is not None:
            # A review credential is not permission to upload an image to that service.
            env.pop("OPENAI_API_KEY", None)
        restricted = config.service_restriction(service, ws)
        if service == "image" and _is_house_style_init(args):
            # Generating a local style file never needs credentials, even on
            # projects that also allow external illustration requests.
            for key in ("GPT_IMAGE_API_KEY", "EDITOR_AI_API_KEY", "OPENAI_API_KEY", "AMINER_API_KEY"):
                env.pop(key, None)
            restricted = None
        if restricted and args not in (["--help"], ["-h"]):
            if not capture:
                print(restricted, file=sys.stderr)
            # Scored refinement treats unavailable vision (exit 2) as unreviewed.
            # Reporting a quality issue instead would trigger needless paid redraws.
            return subprocess.CompletedProcess(cmd, 2 if service == "vision" else 1, stdout="", stderr=restricted)
    return subprocess.run(
        cmd,
        cwd=str(cwd) if cwd else None,
        env=env,
        timeout=timeout,
        text=True,
        encoding="utf-8",
        errors="replace",
        capture_output=capture,
    )


def run_python_args(
    args: list[str],
    *,
    cwd: Path | None = None,
    extra_env: dict[str, str] | None = None,
    prefer_runtime: bool = True,
) -> int:
    """Run arbitrary Python command/script using the full scientific modeling Python runtime."""
    if args and not args[0].startswith("-"):
        script = ((cwd or Path.cwd()) / args[0]).resolve()
        if script.parent.name == "_utils" or script.parent == paths.VENDOR_TOOLS_DIR.resolve():
            return run_python_script(script, args[1:], cwd=cwd, extra_env=extra_env,
                                     prefer_runtime=prefer_runtime).returncode
    py = select_python(prefer_runtime=prefer_runtime)
    env = config.build_tool_env(extra=extra_env, workspace=cwd or Path.cwd())
    proc = subprocess.run([py, "-X", "utf8", *args], cwd=str(cwd) if cwd else None, env=env)
    return int(proc.returncode)


def doctor_report() -> dict[str, Any]:
    cfg = config.load_config()
    rt = config.resolve_runtime_dir(cfg)
    env = config.build_tool_env(cfg=cfg)
    host_pkgs = check_host_packages()

    binaries = {
        name: find_binary(name, rt=rt)
        for name in ("node", "xelatex", "pdflatex", "bibtex", "latexmk", "pandoc", "drawio", "git")
    }
    rt_py = find_runtime_python(rt)
    active_py = str(rt_py) if rt_py else sys.executable
    active_pkgs = check_packages(active_py) if rt_py else host_pkgs

    assets_status = {}
    for label, p in (
        ("figure_gallery", paths.FIGURE_GALLERY_DIR / "index.json"),
        ("recipe_gallery", paths.RECIPE_GALLERY_DIR / "index.json"),
        ("ref_gallery", paths.REF_GALLERY_DIR / "index.json"),
        ("cns_gallery", paths.CNS_GALLERY_DIR / "cns_index.json"),
        ("model_library", paths.MODEL_METHODS_INDEX_FILE),
        ("algorithms", paths.VENDOR_ALGORITHMS_DIR / "__init__.py"),
        ("contest_rules", paths.CONTEST_RULES_FILE),
        ("docx_cn_engine", paths.DOCX_ENGINE_DIR / "package.json"),
        ("docx_style_profiles", paths.DOCX_PROFILES_DIR),
        ("journal_registry", paths.JOURNAL_REGISTRY_FILE),
        ("latex_templates_zh", paths.LATEX_TEMPLATES_DIR / "zh"),
        ("latex_templates_en", paths.LATEX_TEMPLATES_DIR / "en"),
    ):
        if label == "cns_gallery":
            pal_p = paths.CNS_GALLERY_DIR / "cns_palettes.json"
            assets_status[label] = {
                "exists": p.exists() and pal_p.exists(),
                "path": str(p),
                "palettes_path": str(pal_p),
            }
        else:
            assets_status[label] = {"exists": p.exists(), "path": str(p)}

    ai_roles = {
        "reviewer": {
            "configured": bool(env.get("OPENAI_API_KEY")),
            "base_url": env.get("OPENAI_BASE_URL", ""),
            "model": env.get("REVIEWER_MODEL_ID", ""),
            "api_key": config.mask_secret(env.get("OPENAI_API_KEY", "")),
        },
        "vision": {
            "configured": bool(env.get("EDITOR_AI_API_KEY")),
            "base_url": env.get("EDITOR_AI_BASE_URL", ""),
            "model": env.get("EDITOR_AI_MODEL_ID", ""),
            "api_key": config.mask_secret(env.get("EDITOR_AI_API_KEY", "")),
        },
        "image": {
            "configured": bool(env.get("GPT_IMAGE_API_KEY")),
            "protocol": env.get("GPT_IMAGE_PROTOCOL", "auto"),
            "base_url": env.get("GPT_IMAGE_BASE_URL", ""),
            "model": env.get("GPT_IMAGE_MODEL_ID", ""),
            "api_key": config.mask_secret(env.get("GPT_IMAGE_API_KEY", "")),
        },
        "scholar": {
            "configured": bool(env.get("AMINER_API_KEY")),
            "base_url": env.get("AMINER_BASE_URL", "https://datacenter.aminer.cn"),
            "model": "aminer",
            "api_key": config.mask_secret(env.get("AMINER_API_KEY", "")),
        },
    }

    html_cap = check_html_renderer(rt)
    word_engine_ready = bool(
        binaries["node"]
        and (paths.DOCX_ENGINE_DIR / "md_to_docx.js").is_file()
        and (paths.DOCX_ENGINE_DIR / "node_modules").is_dir()
    )
    capabilities = {
        "word_math_engine": {
            "ready": word_engine_ready,
            "node": binaries["node"],
            "engine_dir": str(paths.DOCX_ENGINE_DIR),
        },
        "html_pdf_renderer": html_cap,
        "pptx_exporter": {
            "ready": bool(active_pkgs.get("pptx") and html_cap["ready"]),
            "python_pptx": bool(active_pkgs.get("pptx")),
            "html_backend": html_cap.get("backend"),
        },
        "drawio_exporter": {"ready": bool(binaries["drawio"]), "binary": binaries["drawio"]},
        "latex_compiler": {
            "ready": bool(binaries["xelatex"] or binaries["pdflatex"]),
            "xelatex": binaries["xelatex"],
            "pdflatex": binaries["pdflatex"],
        },
    }

    missing_science = [k for k in ("numpy", "scipy", "pandas", "matplotlib") if not active_pkgs.get(k)]
    recommendations: list[str] = []
    if missing_science:
        recommendations.append(
            f"Active scientific Python lacks {missing_science}. Run one-command setup: `setup.cmd` or `mma setup`"
        )
    if not word_engine_ready:
        recommendations.append("Word native formula engine (docx-cn-engine) lacks Node.js; install Node.js or run `mma runtime extract --components node`")
    if not html_cap["ready"]:
        recommendations.append("HTML->PDF diagram renderer unavailable; install Playwright or Chrome/Edge for `paper-figure-html`")
    if not active_pkgs.get("pptx"):
        recommendations.append("python-pptx not installed in active Python; install `python-pptx>=1.0.2` for native editable .pptx export")
    if not binaries["drawio"]:
        recommendations.append("draw.io CLI not found; run `setup.cmd` or `mma setup` to extract bundled draw.io")
    if not binaries["xelatex"]:
        recommendations.append("xelatex not found; install MiKTeX/TeX Live or run `mma setup --with-texlive`")
    if not ai_roles["reviewer"]["configured"]:
        recommendations.append(f"Optional: edit {paths.USER_CONFIG_FILE} to add base_url/api_key for external reviewer & vision QC")

    try:
        cfg_exists = paths.USER_CONFIG_FILE.is_file()
    except OSError:
        cfg_exists = False

    return {
        "kit_root": str(paths.KIT_ROOT),
        "config_file": str(paths.USER_CONFIG_FILE),
        "config_exists": cfg_exists,
        "host_python": {"executable": sys.executable, "version": sys.version.split()[0]},
        "runtime_dir": str(rt) if rt else None,
        "runtime_python": str(rt_py) if rt_py else None,
        "active_compute_python": active_py,
        "portable_zip_detected": str(paths.find_portable_zip()) if paths.find_portable_zip() else None,
        "binaries": binaries,
        "capabilities": capabilities,
        "host_packages": host_pkgs,
        "active_packages": active_pkgs,
        "assets": assets_status,
        "ai_roles": ai_roles,
        "recommendations": recommendations,
    }


def extract_runtime_from_zip(
    zip_path: Path,
    components: list[str],
    dest_root: Path | None = None,
) -> dict[str, Any]:
    """Selectively extract runtime components (python/drawio/pandoc/texlive/node/git) from portable zip."""
    dest_root = (dest_root or (paths.KIT_ROOT / "runtime")).resolve()
    dest_root.mkdir(parents=True, exist_ok=True)
    selected: list[tuple[str, str]] = []
    for c in components:
        key = c.strip().lower()
        if key not in RUNTIME_COMPONENT_PREFIXES:
            raise ValueError(f"Unknown component: {c}. Valid: {sorted(RUNTIME_COMPONENT_PREFIXES)}")
        selected.append((key, RUNTIME_COMPONENT_PREFIXES[key]))

    extracted = {k: 0 for k, _ in selected}
    with zipfile.ZipFile(zip_path, "r") as zf:
        for info in zf.infolist():
            if info.filename.endswith("/"):
                continue
            for key, pref in selected:
                comp_sub = pref[len("runtime/"):]
                marker = f"/runtime/{comp_sub}"
                if info.filename.startswith(pref):
                    rel = info.filename[len("runtime/"):]
                elif marker in info.filename:
                    idx = info.filename.index(marker)
                    rel = info.filename[idx + len("/runtime/"):]
                else:
                    continue
                target = dest_root / rel
                target.parent.mkdir(parents=True, exist_ok=True)
                with zf.open(info, "r") as src, open(target, "wb") as dst:
                    shutil.copyfileobj(src, dst)
                extracted[key] += 1
                break
    return {"runtime_dir": str(dest_root), "extracted_files": extracted}


def _is_miktex(binary: str) -> bool:
    path = Path(binary)
    return "miktex" in str(path).lower() or (path.parent / ("miktex" + path.suffix)).is_file()


def _binding_error(ws):
    if (ws / "paper").is_dir() or (ws / ".mh" / "evidence.json").is_file():
        from . import bindings
        try:
            report = bindings.render(ws)
            if not report["ok"]:
                return report
        except (OSError, ValueError, TypeError, KeyError, RecursionError) as exc:
            return {"ok": False, "error": f"无法核对绑定数值 {exc}"}


def compile_latex_paper(
    workspace: Path,
    *,
    main: str = "paper/main.tex",
    engine: str = "",
    async_mode: bool = False,
    timeout_seconds: int = 1800,
    _notify=None,
) -> dict[str, Any]:
    """Compile synchronously or return a durable handle for build_status."""
    from . import tex_jobs
    from .local_lock import acquire
    from .execution_checks import local
    try:
        ws = Path(workspace).resolve(strict=True)
        if type(async_mode) is not bool or type(timeout_seconds) is not int or not 1 <= timeout_seconds <= 7200:
            raise ValueError("async_mode 需为布尔值，timeout_seconds 需为 1–7200 的整数。")
        if not isinstance(engine, str) or engine not in ("", "xelatex", "pdflatex", "lualatex"):
            raise ValueError("请指定 xelatex、pdflatex 或 lualatex。")
        tex = local(ws, main)
        if not tex.is_file() or tex.suffix.lower() != ".tex":
            raise ValueError("请提供工作区中的 .tex 主文件。")
        for suffix in (".pdf", ".aux", ".bcf", ".bbl", ".log", ".toc", ".out"):
            local(ws, tex.with_suffix(suffix).relative_to(ws).as_posix())
        lock = local(ws, ".mh/compile.lock", internal=True)
        lock.parent.mkdir(exist_ok=True, parents=True)
        if async_mode:
            return tex_jobs.start(ws, main, engine, timeout_seconds)
        with acquire(lock, timeout=0):
            return _compile(ws, main, engine, time.monotonic() + timeout_seconds, _notify)
    except BlockingIOError:
        return {"ok": False, "status": "busy", "error": "当前项目正在编译，请稍后再试。"}
    except (ValueError, OSError, ImportError, TypeError) as exc:
        return {"ok": False, "error": str(exc), "pdf": None}


def _compile(ws, main, engine, deadline, notify):
    from . import progress, tex_jobs, bibliography
    if error := _binding_error(ws):
        return error
    main_tex = (ws / main).resolve()
    if not main_tex.is_file():
        return {"ok": False, "error": f"LaTeX main file not found: {main_tex}"}

    eff_engine = (engine or "").strip()
    if not eff_engine:
        spec_p = ws / ".mh" / "writing_spec.json"
        if spec_p.is_file():
            try:
                eff_engine = json.loads(spec_p.read_text(encoding="utf-8")).get("tex_engine") or "xelatex"
            except Exception:
                eff_engine = "xelatex"
        else:
            eff_engine = "xelatex"

    if eff_engine not in ("xelatex", "pdflatex", "lualatex"):
        return {"ok": False, "error": f"Unsupported LaTeX engine: {eff_engine}"}
    tex_bin = find_binary(eff_engine)
    if not tex_bin:
        return {
            "ok": False,
            "engine": eff_engine,
            "error": f"'{eff_engine}' not found. Install MiKTeX/TeX Live or run `mma runtime extract --components texlive`.",
        }

    env = dict(config.build_tool_env(workspace=ws))
    # The compiler never needs service credentials, even if a profile supplies them.
    env = {key: val for key, val in env.items()
           if not re.search(r"(?:KEY|TOKEN|PASSWORD|SECRET|AUTHORIZATION|CREDENTIAL)$", key, re.I)}
    # A missing package is not permission to contact an external package manager.
    if env.get("MATHAGENT_TEX_AUTO_INSTALL", "").strip().lower() not in {"1", "true", "yes", "on"}:
        env["MATHAGENT_TEX_AUTO_INSTALL"] = "0"
    tex_dir = main_tex.parent
    stem = main_tex.stem

    from .tex_packages import run_with_repair
    repairs = []

    def compile_step(cmd, *, cwd=tex_dir):
        if notify:
            notify(Path(cmd[0]).stem)
        def run_step(command):
            environment = env
            if cwd != tex_dir:
                environment = {**env, "TMP": str(cwd), "TEMP": str(cwd), "TMPDIR": str(cwd)}
            return tex_jobs.run_step(command, cwd=str(cwd), env=environment, capture_output=True,
                                     text=True, encoding="utf-8", errors="replace",
                                     timeout=min(600, deadline - time.monotonic()))

        def manager(command, **opts):
            opts["timeout"] = min(opts["timeout"], deadline - time.monotonic())
            return tex_jobs.run_step(command, **opts)
        try:
            result = run_with_repair(cmd, run_step, env, repairs, manager)
        except subprocess.TimeoutExpired:
            return subprocess.CompletedProcess(cmd, 124, "", f"{cmd[0]} 编译超时，已停止本次进程树。")
        if result.returncode < 0 or result.returncode >= 0x80000000:
            result.stderr = (result.stderr or "") + f"\n{cmd[0]} 异常终止 0x{result.returncode & 0xffffffff:08X}，请检查 TeX 日志和本机发行版。"
        return result

    # Try local packages before querying the distribution's own installer.
    flags = ["--disable-installer", "--disable-write18"] if _is_miktex(tex_bin) else ["-no-shell-escape"]
    tex_cmd = [tex_bin, *flags, "-halt-on-error", "-interaction=nonstopmode", "-file-line-error", "./" + main_tex.name]
    pdf_out = tex_dir / f"{stem}.pdf"
    previous = pdf_out.stat().st_mtime_ns if pdf_out.is_file() else None
    bcf = tex_dir / f"{stem}.bcf"
    previous_bcf = bcf.stat().st_mtime_ns if bcf.is_file() else None
    bib_report = {}
    step = compile_step(tex_cmd)
    if step.returncode == 0:
        bib_step = bibliography.run(ws, main_tex, bcf.is_file() and bcf.stat().st_mtime_ns != previous_bcf,
                                    find_binary, _is_miktex, compile_step, bib_report)
        if bib_step is not None:
            step = bib_step
    for _ in range(2):
        if step.returncode != 0:
            break
        step = compile_step(tex_cmd)

    # Earlier passes usually have unresolved references even in a valid document.
    # Only act on diagnostics from the final successful pass, never on an old log.
    issues = []
    if step.returncode == 0:
        for match in re.finditer(
                r"(?im)^(?:LaTeX|Package (?:natbib|biblatex|hyperref)) Warning:\s*(?:"
                r"(?:Citation|Reference)\b[^\n]*?\bundefined\b|There were undefined (?:citations|references)"
                r"|There were multiply-defined labels|Please \(re\)run Biber)[^\n]*",
                (step.stdout or "") + "\n" + (step.stderr or "")):
            if len(issues) < 8:
                issues.append(match[0].strip())
        if not pdf_out.is_file() or pdf_out.stat().st_mtime_ns == previous or not pdf_out.stat().st_size:
            issues.append("没有生成新的非空 PDF，请核对输出目录和日志。")
    else:
        unresolved = [item for item in repairs if not item.get("resolved")]
        if unresolved:
            issues.extend(f"缺少 {item['file']}。{item.get('error') or '请检查本机宏包或镜像。'}"
                          for item in unresolved[-3:])
        else:
            summary = ((step.stdout or "")[-700:] + "\n" + (step.stderr or "")[-240:]).strip()
            if eff_engine == "pdflatex" and "fontspec" in summary and "cannot-use-pdftex" in summary:
                issues.append("当前稿件使用 fontspec，pdfLaTeX 无法加载它。请核对模板要求，指定 engine=xelatex 或 lualatex，或换用兼容字体设置。")
            issues.append(f"{Path(step.args[0]).name} 执行失败（退出码 {step.returncode}）。{summary[-900:]}")
    ok = step.returncode == 0 and not issues
    progress.append_event(
        ws,
        "compile",
        f"LaTeX 编译{'成功' if ok else '失败'} ({eff_engine}): {pdf_out.name if ok else main_tex.name}",
        stage="compile",
    )
    progress.write_progress_markdown(ws)
    return {
        "ok": ok,
        "engine": eff_engine,
        "main_tex": str(main_tex),
        "package_repairs": repairs,
        "bibliography": bib_report,
        "diagnostics": issues,
        **({"error": "编译未完成。" + " ".join(issues)} if issues else {}),
        "pdf": str(pdf_out) if ok else None,
        "returncode": step.returncode,
        "tail_log": ((step.stdout or "") + (step.stderr or ""))[-1500:],
    }


def export_docx_paper(
    workspace: Path,
    *,
    source: str = "paper/main.md",
    output: str = "paper/main.docx",
    profile: str = "",
    run_precheck: bool = True,
) -> dict[str, Any]:
    """Run optional docx_precheck and export Markdown paper to Word (.docx) with native OMML equations."""
    from . import progress

    ws = workspace.resolve()
    if error := _binding_error(ws):
        return error
    src_p = (ws / source).resolve()
    out_p = (ws / output).resolve()
    if not src_p.is_file():
        return {"ok": False, "error": f"Markdown source not found: {src_p}"}

    eff_profile = (profile or "").strip()
    if not eff_profile:
        spec_p = ws / ".mh" / "writing_spec.json"
        if spec_p.is_file():
            try:
                eff_profile = str(json.loads(spec_p.read_text(encoding="utf-8")).get("docx_profile") or "")
            except Exception:
                eff_profile = ""

    precheck_res = None
    if run_precheck:
        pre = run_python_script(
            paths.VENDOR_TOOLS_DIR / "docx_precheck.py",
            [str(src_p), "--json"],
            cwd=ws,
            capture=True,
            timeout=60,
        )
        try:
            precheck_res = json.loads(pre.stdout)
        except Exception:
            precheck_res = {"returncode": pre.returncode, "stdout": pre.stdout[-800:], "stderr": pre.stderr[-400:]}

    args = ["--source", str(src_p), "--output", str(out_p), "--workspace", str(ws)]
    if eff_profile:
        prof_path = Path(eff_profile)
        if not prof_path.is_file():
            prof_path = paths.DOCX_PROFILES_DIR / eff_profile
        if prof_path.is_file():
            args += ["--profile", str(prof_path)]

    old = out_p.stat().st_mtime_ns if out_p.is_file() else None
    proc = run_python_script(
        paths.VENDOR_TOOLS_DIR / "docx_export.py",
        args,
        cwd=ws,
        capture=True,
        timeout=180,
    )
    ok = (proc.returncode == 0 and out_p.is_file() and out_p.stat().st_mtime_ns != old
          and zipfile.is_zipfile(out_p))
    if ok:
        try:
            with zipfile.ZipFile(out_p) as archive:
                ok = archive.getinfo("word/document.xml").file_size > 0
        except (OSError, KeyError, zipfile.BadZipFile):
            ok = False
    progress.append_event(
        ws,
        "compile",
        f"Word 导出{'成功' if ok else '失败'}: {out_p.name}",
        stage="compile",
    )
    progress.write_progress_markdown(ws)
    return {
        "ok": ok,
        "source": str(src_p),
        "docx": str(out_p) if ok else None,
        **({"error": "未生成新的有效 DOCX。请检查导出日志与文件占用情况。"} if not ok else {}),
        "profile": eff_profile or "default",
        "precheck": precheck_res,
        "returncode": proc.returncode,
        "stdout": (proc.stdout or "")[-1200:],
        "stderr": (proc.stderr or "")[-1200:],
    }


def run_workspace_python(
    workspace: Path,
    script: str,
    *,
    args: list[str] | None = None,
    timeout_seconds: int = 120,
) -> dict[str, Any]:
    """Run a Python script strictly inside workspace using the bundled scientific runtime with timeout cap."""
    import time

    ws = workspace.resolve()
    target = (ws / script).resolve()
    try:
        target.relative_to(ws)
    except ValueError:
        return {"ok": False, "error": f"Security block: script '{script}' escapes workspace '{ws}'"}
    if not target.is_file() or target.suffix.lower() != ".py":
        return {"ok": False, "error": f"Python script not found inside workspace: {target}"}

    capped_timeout = max(5, min(int(timeout_seconds), 300))
    t0 = time.monotonic()
    try:
        proc = run_python_script(
            target,
            [str(a) for a in (args or [])],
            cwd=ws,
            capture=True,
            timeout=capped_timeout,
        )
        elapsed = round(time.monotonic() - t0, 2)
        return {
            "ok": proc.returncode == 0,
            "script": str(target.relative_to(ws).as_posix()),
            "returncode": proc.returncode,
            "elapsed_seconds": elapsed,
            "stdout": (proc.stdout or "")[-4000:],
            "stderr": (proc.stderr or "")[-2000:],
        }
    except subprocess.TimeoutExpired:
        return {
            "ok": False,
            "script": str(target.relative_to(ws).as_posix()),
            "error": f"Timed out after {capped_timeout}s",
            "elapsed_seconds": round(time.monotonic() - t0, 2),
        }

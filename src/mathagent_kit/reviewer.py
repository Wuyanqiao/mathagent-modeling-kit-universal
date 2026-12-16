"""Sync & async external LLM reviewer wrapper (prevents MCP/Codex timeout on long paper reviews)."""

from __future__ import annotations

import json
import subprocess
import time
import uuid
from pathlib import Path
from typing import Any

from . import config, paths, runtime


def _jobs_dir() -> Path:
    d = paths.REVIEW_JOBS_DIR
    d.mkdir(parents=True, exist_ok=True)
    return d


def resolve_reviewer_timeout(explicit_timeout: int | None = None) -> int:
    """Resolve reviewer timeout from explicit arg, ~/.mathagent/config.toml, or default 600s."""
    if explicit_timeout is not None and int(explicit_timeout) > 0:
        return int(explicit_timeout)
    cfg = config.load_config()
    sec = cfg.get("reviewer") if isinstance(cfg, dict) else None
    if isinstance(sec, dict):
        raw = sec.get("timeout_seconds")
        try:
            if raw is not None and int(raw) > 0:
                return int(raw)
        except (TypeError, ValueError):
            pass
    return 600


def run_review_sync(
    prompt: str,
    *,
    workspace: Path | None = None,
    system: str = "",
    thread_file: str = "",
    review_doc: str = "",
    timeout: int | None = None,
) -> dict[str, Any]:
    eff_timeout = resolve_reviewer_timeout(timeout)
    script = paths.VENDOR_TOOLS_DIR / "reviewer_client.py"
    args = ["--prompt", prompt, "--timeout", str(eff_timeout)]
    if system:
        args += ["--system", system]
    if thread_file:
        args += ["--thread-file", thread_file]
    if review_doc:
        args += ["--review-doc", review_doc]
    proc = runtime.run_python_script(script, args, cwd=workspace, capture=True, timeout=eff_timeout + 30)
    return {
        "ok": proc.returncode == 0,
        "returncode": proc.returncode,
        "timeout_seconds": eff_timeout,
        "response": proc.stdout.strip(),
        "stderr": proc.stderr.strip(),
    }


def start_review_async(
    prompt: str,
    *,
    workspace: Path | None = None,
    system: str = "",
    thread_file: str = "",
    review_doc: str = "",
    timeout: int | None = None,
) -> dict[str, Any]:
    """Launch an independent background reviewer process using runtime Python and return a pollable job_id."""
    workspace = (workspace or Path.cwd()).resolve()
    if reason := config.service_restriction("reviewer", workspace):
        return {"ok": False, "error": reason}
    eff_timeout = resolve_reviewer_timeout(timeout)
    py_exe = runtime.select_python(prefer_runtime=True)

    job_id = f"rev-{int(time.time())}-{uuid.uuid4().hex[:8]}"
    jdir = _jobs_dir() / job_id
    jdir.mkdir(parents=True, exist_ok=True)

    prompt_file = jdir / "prompt.txt"
    prompt_file.write_text(prompt, encoding="utf-8")
    out_file = jdir / "response.txt"
    err_file = jdir / "error.txt"
    meta_file = jdir / "meta.json"

    runner_code = f"""
import json, subprocess, sys, time
from pathlib import Path

jdir = Path({str(jdir)!r})
meta_file = jdir / "meta.json"
cmd = [
    {py_exe!r}, "-X", "utf8", {str(paths.VENDOR_TOOLS_DIR / "reviewer_client.py")!r},
    "--prompt-file", str(jdir / "prompt.txt"),
    "--timeout", {str(eff_timeout)!r},
]
if {system!r}:
    cmd += ["--system", {system!r}]
if {thread_file!r}:
    cmd += ["--thread-file", {thread_file!r}]
if {review_doc!r}:
    cmd += ["--review-doc", {review_doc!r}]

proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
(jdir / "response.txt").write_text(proc.stdout or "", encoding="utf-8")
(jdir / "error.txt").write_text(proc.stderr or "", encoding="utf-8")
meta = json.loads(meta_file.read_text(encoding="utf-8"))
meta["status"] = "completed" if proc.returncode == 0 else "failed"
meta["returncode"] = proc.returncode
meta["finished_at"] = time.time()
meta_file.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
"""
    runner_script = jdir / "_runner.py"
    runner_script.write_text(runner_code, encoding="utf-8")

    meta = {
        "job_id": job_id,
        "status": "running",
        "created_at": time.time(),
        "timeout_seconds": eff_timeout,
        "python": py_exe,
        "thread_file": thread_file,
        "review_doc": review_doc,
        "response_file": str(out_file),
        "error_file": str(err_file),
    }
    meta_file.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")

    env = config.build_tool_env(workspace=workspace)
    creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    subprocess.Popen(
        [py_exe, "-X", "utf8", str(runner_script)],
        cwd=workspace,
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        creationflags=creationflags,
    )
    return {
        "ok": True,
        "job_id": job_id,
        "status": "running",
        "timeout_seconds": eff_timeout,
        "poll_hint": f"mma review status {job_id}",
    }


def get_review_status(job_id: str) -> dict[str, Any]:
    jdir = _jobs_dir() / job_id
    meta_file = jdir / "meta.json"
    if not meta_file.is_file():
        return {"ok": False, "error": f"Review job '{job_id}' not found"}
    meta = json.loads(meta_file.read_text(encoding="utf-8"))
    status = meta.get("status", "unknown")
    res: dict[str, Any] = {
        "ok": status != "failed",
        "job_id": job_id,
        "status": status,
        "timeout_seconds": meta.get("timeout_seconds"),
        "elapsed_seconds": round(
            (meta.get("finished_at") or time.time()) - float(meta.get("created_at", time.time())),
            1,
        ),
    }
    if status in ("completed", "failed"):
        out_p = jdir / "response.txt"
        err_p = jdir / "error.txt"
        res["returncode"] = meta.get("returncode")
        res["response"] = out_p.read_text(encoding="utf-8", errors="replace").strip() if out_p.is_file() else ""
        res["stderr"] = err_p.read_text(encoding="utf-8", errors="replace").strip() if err_p.is_file() else ""
    return res

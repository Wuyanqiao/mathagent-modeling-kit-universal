"""Durable local TeX builds. No daemon, no stdout on the MCP transport."""
from __future__ import annotations

import json
import os
from pathlib import Path
import re
import signal
import subprocess
import sys
import tempfile
import threading
import time
from uuid import uuid4

from .local_lock import acquire


def _job_path(ws, job_id):
    from .execution_checks import local
    if not isinstance(job_id, str) or not re.fullmatch(r"[0-9a-f]{32}", job_id):
        raise ValueError("编译句柄无效。")
    return local(ws, f".mh/builds/{job_id}.json", internal=True)


def _record(ws, row):
    path = _job_path(ws, row["job_id"])
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=path.parent, delete=False) as f:
        tmp = Path(f.name)
        json.dump({**row, "updated": time.time()}, f, ensure_ascii=False, allow_nan=False)
    try:
        tmp.replace(path)
    finally:
        tmp.unlink(missing_ok=True)


def status(ws, job_id):
    path = _job_path(ws, job_id)
    if not path.is_file():
        raise ValueError("当前项目没有这个编译任务。")
    row = json.loads(path.read_text(encoding="utf8"))
    if row["job_id"] != job_id:
        raise ValueError("编译句柄与当前项目不符。")
    if row["status"] in ("running", "queued"):
        age = time.time() - row["started"]
        lost = age > row["timeout_seconds"] + 30
        if row["status"] == "running":
            import psutil
            try:
                worker = psutil.Process(row["pid"])
                if abs(worker.create_time() - row["created"]) > 0.1 or not worker.is_running():
                    lost = True
            except psutil.NoSuchProcess:
                lost = True
            except psutil.AccessDenied:
                pass
        if lost:
            # The worker may have finished after our first read.
            updated = json.loads(path.read_text(encoding="utf8"))
            if updated["status"] not in ("running", "queued"):
                return updated
            return dict(row, status="interrupted", ok=False, error="后台编译中断，请查看 TeX 日志后重新提交。")
    return row


def _expired(token, timed_out):
    """Terminate this invocation's tree, never every TeX process on the machine."""
    import psutil
    timed_out.set()
    # Only direct children of this interpreter with our per-command UUID qualify.
    for root in psutil.Process().children():
        try:
            if root.environ().get("MATHAGENT_BUILD_STEP") != token:
                continue
            if os.name != "nt":
                os.killpg(root.pid, signal.SIGKILL)
                continue
            root.suspend()
            children = root.children(recursive=True)
            for child in reversed(children):
                try:
                    child.kill()
                except psutil.NoSuchProcess:
                    pass
            root.kill()
            psutil.wait_procs(children, timeout=3)
        except (psutil.Error, ProcessLookupError):
            continue


def run_step(command, *, cwd, env, timeout, **options):
    """Keep the parent's pipes bounded even if an engine leaves a PDF writer alive."""
    import psutil  # require tree supervision before starting the compiler
    if timeout <= 0:
        raise subprocess.TimeoutExpired(command, timeout)
    token = uuid4().hex
    options.update({"creationflags": subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP}
                   if os.name == "nt" else {"start_new_session": True})
    timed_out = threading.Event()
    timer = threading.Timer(timeout, _expired, (token, timed_out))
    timer.daemon = True
    timer.start()
    try:
        proc = subprocess.run(command, cwd=cwd, env={**env, "MATHAGENT_BUILD_STEP": token},
                              stdin=subprocess.DEVNULL, timeout=timeout + 6, **options)
    finally:
        timer.cancel()
        timer.join()
    if timed_out.is_set():
        raise subprocess.TimeoutExpired(command, timeout)
    return proc


def start(ws, main, engine, timeout):
    from .execution_checks import local
    lock = local(ws, ".mh/builds/launch.lock", internal=True)
    lock.parent.mkdir(exist_ok=True, parents=True)
    with acquire(lock):
        latest = local(ws, ".mh/builds/latest", internal=True)
        if latest.is_file():
            current = status(ws, latest.read_text(encoding="ascii").strip())
            if current["status"] in ("queued", "running"):
                return {"ok": False, "status": "busy", "job_id": current["job_id"],
                        "error": "当前项目已有后台编译，请查询 build_status。"}
        job_id = uuid4().hex
        row = {"ok": True, "job_id": job_id, "started": time.time(), "status": "queued",
               "main": main, "engine": engine, "timeout_seconds": timeout}
        _record(ws, row)
        latest.write_text(job_id, encoding="ascii")
        # Isolate imports from workspace code, including a local 'code' or 'mathagent_kit'.
        code = ("import sys;sys.path.insert(0,sys.argv[1]);"
                "from mathagent_kit.tex_jobs import worker;worker(*sys.argv[2:])")
        options = ({"creationflags": subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP}
                   if os.name == "nt" else {"start_new_session": True})
        try:
            worker_proc = subprocess.Popen(
                [sys.executable, "-I", "-B", "-X", "utf8", "-c", code,
                 str(Path(__file__).resolve().parents[1]), str(ws), job_id],
                cwd=Path(__file__).resolve().parent, close_fds=True, stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **options)
            # Reap on long-lived hosts. A one-shot CLI must never wait for the worker.
            threading.Thread(target=worker_proc.wait, daemon=True).start()
        except OSError as exc:
            row.update(ok=False, status="failed", error=str(exc))
            _record(ws, row)
        return row


def worker(workspace, job_id):
    from .runtime import compile_latex_paper
    import psutil
    ws = Path(workspace).resolve(strict=True)
    row = status(ws, job_id)
    if row["status"] != "queued":
        return
    row.update(status="running", pid=os.getpid(), created=psutil.Process().create_time())

    def notify(step):
        row["step"] = step
        _record(ws, row)
    try:
        notify("preflight")
        result = compile_latex_paper(ws, main=row["main"], engine=row["engine"],
                                     timeout_seconds=row["timeout_seconds"], _notify=notify)
        row.update(result=result, ok=result["ok"],
                   status="succeeded" if result["ok"] else "timed_out" if result.get("returncode") == 124 else "failed")
        if not result["ok"]:
            row["error"] = result.get("error", "请检查编译日志。")
    except Exception as exc:
        row.update(ok=False, status="failed", error=f"{type(exc).__name__}: {exc}")
    row["elapsed_seconds"] = round(time.time() - row["started"], 3)
    _record(ws, row)

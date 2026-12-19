"""Sync & async external LLM reviewer wrapper (prevents MCP/Codex timeout on long paper reviews)."""

from __future__ import annotations

import hashlib
import os
import re
import json
import subprocess
import time
import uuid
from pathlib import Path
from typing import Any

from . import config, paths, runtime
from .local_lock import atomic_write
from urllib.parse import urlsplit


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


def _environment(workspace):
    if reason := config.service_restriction("reviewer", workspace):
        raise ValueError(reason)
    if os.getenv("MATHAGENT_OFFLINE", "").lower() in ("1", "true", "yes", "on"):
        raise ValueError("离线模式不发出审稿请求。")
    env = config.build_tool_env(workspace=workspace)
    if not env.get("OPENAI_API_KEY"):
        raise ValueError("未配置外部评审，请保留失败原因并使用全新独立会话。")
    address = env.get("OPENAI_BASE_URL") or "https://api.openai.com/v1"
    if "://" not in address:
        address = "https://" + address
    url = urlsplit(address)
    if (not url.hostname or url.username or url.password or url.query or url.fragment or
            not (url.scheme == "https" or (url.scheme == "http" and url.hostname in
                                          {"127.0.0.1", "::1", "localhost"}))):
        raise ValueError("仅支持配置的 HTTPS 审稿服务或明确的本机回环地址。")
    env["OPENAI_BASE_URL"] = address
    env["REVIEWER_MODEL_ID"] = env.get("REVIEWER_MODEL_ID") or "gpt-4o"
    keep = {"SYSTEMROOT","WINDIR","TEMP","TMP","HOME","APPDATA","LOCALAPPDATA","USERPROFILE",
            "PATH","OPENAI_API_KEY","OPENAI_BASE_URL","REVIEWER_MODEL_ID","MODEX_ACCOUNT_DIRECT"}
    return {k:v for k,v in env.items() if k.upper() in keep}


def _workspace_file(ws, value):
    if not value:
        return ""
    path = (ws/value).resolve()
    if not path.is_relative_to(ws) or path == ws or ".mh" in path.relative_to(ws).parts:
        raise ValueError("审稿输出须在当前工作区公开材料范围内。")
    return str(path)


def _unavailable(reason):
    return dict(ok=False, response="", stderr=str(reason), error=str(reason), external_started=False,
                fallback=dict(mode="independent_host", instructions="仅给独立会话匿名只读材料。无可用评审请记 unavailable。"))


def start_review_async(
    prompt: str,
    *,
    workspace: Path | None = None,
    system: str = "",
    thread_file: str = "",
    review_doc: str = "",
    timeout: int | None = None,
    isolated: dict | None = None,
) -> dict[str, Any]:
    """Run a fresh request. A sealed request never inherits a thread or author's text."""
    ws = (workspace or Path.cwd()).resolve()
    try:
        env = _environment(ws)
        sec = resolve_reviewer_timeout(timeout)
        if not 1 <= sec <= 86400:
            raise ValueError("请设置 1 至 86400 秒的超时。")
        if isolated is None:
            if not isinstance(prompt,str) or not prompt.strip():
                raise ValueError("请提供审稿内容。")
            request = dict(content=prompt,system=system,thread=_workspace_file(ws,thread_file),
                           report=_workspace_file(ws,review_doc))
        else:
            if (prompt or thread_file or system or review_doc or not isinstance(isolated.get("content"),list)
                    or env["REVIEWER_MODEL_ID"] != isolated["model"]):
                raise ValueError("盲审只接受已登记型号和原始阅读包，不能拼接其他对话。")
            request = dict(content=isolated["content"],system=isolated["system"],thread="",report="")
    except (TypeError, ValueError, OSError) as e:
        return _unavailable(e)
    py = runtime.select_python(prefer_runtime=True)
    job = f"rev-{int(time.time())}-{uuid.uuid4().hex[:8]}"
    folder = _jobs_dir()/job
    folder.mkdir(mode=0o700)
    data = json.dumps(request, ensure_ascii=False, allow_nan=False).encode("utf8")
    checksum = hashlib.sha256(data).hexdigest()
    info = dict(job_id=job, status="running", created_at=time.time(), timeout_seconds=sec,
                model=env["REVIEWER_MODEL_ID"], packet=isolated["digest"] if isolated else None)
    try:
        atomic_write(folder/"request.json", data)
        atomic_write(folder/"meta.json", json.dumps(info))
        subprocess.Popen([py, "-E", "-s", "-B", "-X", "utf8",
                          str(Path(__file__).with_name("review_worker.py")), checksum],
                         cwd=folder, env=env, stdin=subprocess.DEVNULL,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
    except OSError as exc:
        (folder/"request.json").unlink(missing_ok=True)
        atomic_write(folder/"meta.json",json.dumps(dict(info,status="failed",returncode=1,finished_at=time.time())))
        return _unavailable("启动失败 " + type(exc).__name__)
    return dict(ok=True, **info, poll_hint=f"mma review status {job}")


def get_review_status(job_id: str) -> dict[str, Any]:
    if not isinstance(job_id,str) or not re.fullmatch(r"rev-\d{9,12}-[0-9a-f]{8}",job_id):
        return _unavailable("评审批次编号错误。")
    folder = _jobs_dir()/job_id
    if folder.resolve()!=_jobs_dir().resolve()/job_id:
        return _unavailable("评审批次目录异常。")

    def get(name):
        f=folder/name
        if f.resolve()!=folder.resolve()/name or (f.is_file() and f.stat().st_nlink!=1):
            raise ValueError("评审文件不可引用外部路径。")
        return f.read_text(encoding="utf-8",errors="replace") if f.is_file() else ""

    try:
        meta = json.loads(get("meta.json"))
        if meta.get("job_id")!=job_id:
            raise ValueError("编号不符")
        status = meta.get("status")
        elapsed = round((meta.get("finished_at") or time.time())-float(meta["created_at"]),1)
        if status=="running" and elapsed>int(meta["timeout_seconds"])+30:
            return dict(_unavailable("评审进程中断，未获得有效意见。"),status="failed",job_id=job_id)
        result = {k:meta.get(k) for k in ("job_id","model","packet","status","timeout_seconds","returncode")}
        result.update(ok=status in ("completed","running"),elapsed_seconds=elapsed,response="",stderr="")
        if status in ("completed","failed"):
            response=get("response.txt").strip()
            if meta.get("response_sha256") and meta["response_sha256"]!=hashlib.sha256(response.encode()).hexdigest():
                return _unavailable("评审意见在生成后已改变。")
            result.update(response=response,stderr=get("error.txt").strip())
        return result
    except (KeyError,ValueError,TypeError,OSError,AttributeError):
        return _unavailable("评审编号不存在或状态不可读。")


def run_review_sync(prompt: str, **kwargs) -> dict[str,Any]:
    job = start_review_async(prompt, **kwargs)
    if not job["ok"]:
        return job
    while True:
        res=get_review_status(job["job_id"])
        if res.get("status")!="running":
            return res
        time.sleep(.25)

"""Watch a single request. No prompts or API keys in argv or diagnostic files."""
from __future__ import annotations
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from mathagent_kit.local_lock import atomic_write


def supervise(directory: Path, expected_hash: str) -> None:
    path = directory / "meta.json"
    meta = json.loads(path.read_text(encoding="utf-8"))
    body = directory / "request.json"
    status, code, result, err = "failed", 1, "", ""
    try:
        if hashlib.sha256(body.read_bytes()).hexdigest() != expected_hash:
            raise ValueError("Request changed")
        timeout = meta["timeout_seconds"]
        client = Path(__file__).resolve().parents[2] / "vendor/tools/reviewer_client.py"
        args = [sys.executable, "-E", "-s", "-B", "-X", "utf8", str(client),
                "--request-file", str(body), "--request-hash", expected_hash, "--timeout", str(timeout)]
        proc = subprocess.run(args, cwd=directory, stdin=subprocess.DEVNULL,
                              capture_output=True, text=True, encoding="utf-8", errors="replace",
                              timeout=timeout, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        code = proc.returncode
        if code == 0 and proc.stdout.strip():
            status, result = "completed", proc.stdout.strip()
        else:
            code = code or 1
            # Do not pass through a provider's raw body or its echo of the manuscript.
            err = "外部评审未返回有效意见。请检查授权、服务、模型看图能力及请求规模。"
    except subprocess.TimeoutExpired:
        code, err = 124, "外部评审超时。请保留失败记录，不得记为独立评审通过。"
    except (OSError, ValueError) as exc:
        err = type(exc).__name__ + " 评审请求不可用。"
    finally:
        body.unlink(missing_ok=True)
    atomic_write(directory/"response.txt", result)
    atomic_write(directory/"error.txt", err)
    meta.update(status=status, returncode=code, finished_at=time.time(),
                response_sha256=hashlib.sha256(result.encode("utf-8")).hexdigest())
    atomic_write(path, json.dumps(meta, ensure_ascii=False))


if __name__ == "__main__":
    supervise(Path.cwd(), sys.argv[1])

"""Scoped OS leases and atomic local publication."""
from __future__ import annotations

from contextlib import contextmanager
import errno
import os
from pathlib import Path
import stat
import tempfile
import time


def _safe(path):
    try:
        info = path.lstat()
    except FileNotFoundError:
        return
    if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or
            getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT):
        raise ValueError("不能锁定或替换链接、目录或非常规文件。")


@contextmanager
def acquire(path, timeout=6):
    """Use one stable file per lock. Do not unlink it after releasing the OS lock."""
    path = Path(path)
    _safe(path)
    with path.open("a+b") as stream:
        end = time.monotonic() + timeout
        delay = 0.01
        while True:
            try:
                if os.name == "nt":
                    import msvcrt
                    stream.seek(0)
                    # A byte range beyond EOF is lockable. Never write a sentinel
                    # before locking: a concurrent creator may already own byte zero.
                    msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
                else:
                    import fcntl
                    fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except OSError as exc:
                if exc.errno not in (errno.EACCES, errno.EAGAIN, errno.EDEADLK):
                    raise
                if time.monotonic() >= end:
                    raise BlockingIOError("另一进程正在更新 " + path.name) from exc
                time.sleep(delay)
                delay = min(0.2, delay * 2)
        yield


def atomic_write(path, data, *, durable=False):
    """Readers can see only a complete generation. Acquire the writer lease first for read/modify/write."""
    path = Path(path)
    _safe(path)
    if isinstance(data, str):
        data = data.encode("utf-8")
    tmp = None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as fp:
            tmp = Path(fp.name)
            fp.write(data)
            if durable:
                fp.flush()
                os.fsync(fp.fileno())
        # Short Windows reader handles can transiently deny replace.
        for attempt in range(6):
            try:
                _safe(path)
                tmp.replace(path)
                return
            except PermissionError:
                if attempt == 5:
                    raise
                time.sleep(.015 * 2**attempt)
    finally:
        if tmp:
            tmp.unlink(missing_ok=True)


def append_line(path, line):
    """Commit JSONL as one generation while the caller holds its lease."""
    path = Path(path)
    _safe(path)
    if "\n" in line or "\r" in line:
        raise ValueError("每条记录应在一行内。")
    body = path.read_bytes() if path.exists() else b""
    if body and not body.endswith(b"\n"):
        body += b"\n"
    atomic_write(path, body + line.encode("utf-8") + b"\n", durable=True)

"""One bounded advisory file lock per local writer. A crashed process releases the lock."""
from contextlib import contextmanager
import errno
import os
import time


@contextmanager
def acquire(path, timeout=6):
    with path.open("a+b") as stream:
        if os.name=="nt" and not stream.tell():
            stream.write(b"\0")
            stream.flush()
        end=time.monotonic()+timeout
        delay=0.01
        while True:
            try:
                if os.name=="nt":
                    import msvcrt
                    stream.seek(0)
                    msvcrt.locking(stream.fileno(),msvcrt.LK_NBLCK,1)
                else:
                    import fcntl
                    fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except OSError as exc:
                if exc.errno not in (errno.EACCES,errno.EAGAIN,errno.EDEADLK):
                    raise
                if time.monotonic()>=end:
                    raise BlockingIOError("另一进程正在更新 "+path.name) from exc
                time.sleep(delay)
                delay=min(0.2,delay*2)
        yield

"""Serialise read-modify-write operations by agents sharing this local hub."""
from contextlib import contextmanager
import os
from pathlib import Path


@contextmanager
def writer(hub):
    directory = Path(hub) / ".cache"
    directory.mkdir(parents=True, exist_ok=True)
    with (directory / "write.lock").open("a+b") as handle:
        if os.name == "nt":
            import msvcrt
            if not handle.tell():
                handle.write(b"0")
                handle.flush()
            handle.seek(0)
            msvcrt.locking(handle.fileno(), msvcrt.LK_LOCK, 1)
        else:
            import fcntl
            fcntl.flock(handle, fcntl.LOCK_EX)
        # Closing the handle also releases the lock on abnormal exit.
        yield

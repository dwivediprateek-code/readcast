"""Small helpers for the sign-in files: where they live, and how they are read and written."""

from __future__ import annotations

import fcntl
import json
import os
import secrets
import threading
from pathlib import Path


def auth_dir() -> Path:
    explicit = os.environ.get("READCAST_AUTH_DIR")
    if explicit:
        return Path(explicit)
    if os.environ.get("READCAST_TESTING") == "1":
        raise RuntimeError("Tests must set READCAST_AUTH_DIR; the real sign-in files are off limits.")
    base = os.environ.get("XDG_CONFIG_HOME")
    return (Path(base) if base else Path.home() / ".config") / "readcast"


def ensure_private_dir(directory: Path) -> None:
    directory = Path(directory)
    if not directory.exists():
        directory.mkdir(parents=True, mode=0o700, exist_ok=True)
        os.chmod(directory, 0o700)


def atomic_write(path: Path, data: str | bytes) -> None:
    """Write a file that only the owner can read, replacing any old one in one step."""
    path = Path(path)
    ensure_private_dir(path.parent)
    raw = data.encode() if isinstance(data, str) else data
    tmp = path.with_name(f".{path.name}.{secrets.token_hex(6)}.tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(raw)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def _stat_key(path: Path):
    try:
        st = path.stat()
    except OSError:
        return None
    return (st.st_mtime_ns, st.st_ino, st.st_size)


def _read_json(path: Path):
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return data


class DirLock:
    """One lock for every write in a sign-in folder. Threads wait on an in-process lock and
    processes on flock, and the same thread may take it again (a change that calls another change)."""

    def __init__(self, path: Path):
        self.path = Path(path)
        self._threads = threading.RLock()
        self._depth = 0
        self._fd: int | None = None

    def __enter__(self):
        self._threads.acquire()
        try:
            if self._depth == 0:
                ensure_private_dir(self.path.parent)
                fd = os.open(self.path, os.O_RDWR | os.O_CREAT, 0o600)
                try:
                    fcntl.flock(fd, fcntl.LOCK_EX)
                except BaseException:
                    os.close(fd)
                    raise
                self._fd = fd
            self._depth += 1
        except BaseException:
            self._threads.release()
            raise
        return self

    def __exit__(self, *exc) -> None:
        self._depth -= 1
        if self._depth == 0 and self._fd is not None:
            try:
                fcntl.flock(self._fd, fcntl.LOCK_UN)
            finally:
                os.close(self._fd)
                self._fd = None
        self._threads.release()


_LOCKS: dict[str, DirLock] = {}
_LOCKS_GUARD = threading.Lock()


def dir_lock(directory: Path) -> DirLock:
    """The one lock object for this folder in this process."""
    path = Path(directory) / ".lock"
    with _LOCKS_GUARD:
        return _LOCKS.setdefault(str(path.absolute()), DirLock(path))


def server_lock_path(directory: Path) -> Path:
    return Path(directory) / "server.lock"


def hold_server_lock(directory: Path, wait: bool = False) -> int | None:
    """Take server.lock and return its file descriptor (keep it open for as long as the lock should last).
    None when someone else holds it and `wait` is false."""
    ensure_private_dir(Path(directory))
    fd = os.open(server_lock_path(directory), os.O_RDWR | os.O_CREAT, 0o600)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX if wait else fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        os.close(fd)
        return None
    return fd


def server_running(directory: Path) -> bool:
    """True while a Readcast server holds server.lock."""
    fd = hold_server_lock(directory)
    if fd is None:
        return True
    os.close(fd)
    return False

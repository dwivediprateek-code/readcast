"""Small helpers for the sign-in files: where they live, and how they are read and written."""

from __future__ import annotations

import json
import os
import secrets
from pathlib import Path


def auth_dir() -> Path:
    explicit = os.environ.get("READCAST_AUTH_DIR")
    if explicit:
        return Path(explicit)
    if os.environ.get("READCAST_TESTING") == "1":
        raise RuntimeError("Tests must set READCAST_AUTH_DIR; the real sign-in files are off limits.")
    base = os.environ.get("XDG_CONFIG_HOME")
    return (Path(base) if base else Path.home() / ".config") / "readcast"


def atomic_write(path: Path, data: str | bytes) -> None:
    """Write a file that only the owner can read, replacing any old one in one step."""
    path = Path(path)
    if not path.parent.exists():
        path.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
        os.chmod(path.parent, 0o700)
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

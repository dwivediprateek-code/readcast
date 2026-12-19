"""Sign-in rules: password hashing and the pieces the server needs. Plain functions: no HTTP in here.

Files live outside the repository, in a 0700 directory, with 0600 files (see accounts.py):
  accounts.json  every account: username, role, password hash, feed secret, limits
  sessions.json  logins, as hashed tokens
  usage.json     a member's daily counts
password.json and feed.json are the 001 files; only the migration and `migrate --undo` touch them.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import secrets
import threading
from datetime import datetime, timezone
from pathlib import Path

# The pieces below moved to their own modules; they stay importable from here.
from pdf_podcast.authfiles import _read_json, _stat_key, atomic_write, auth_dir  # noqa: F401
from pdf_podcast.netrules import (  # noqa: F401
    GUESS_BLOCK,
    GUESS_LIMIT,
    GUESS_TABLE,
    GUESS_WINDOW,
    GuessLimiter,
    _bucket,
    _plain,
    _valid_ip,
    client_address,
    is_trusted_peer,
    minutes_text,
    request_is_https,
    safe_return_path,
    same_origin,
)
from pdf_podcast.sessions import REFRESH_AFTER, SESSION_DAYS, SessionStore, _iso, _utcnow  # noqa: F401

SCRYPT_N, SCRYPT_R, SCRYPT_P = 2**15, 8, 1
SCRYPT_MAXMEM = 64 * 1024 * 1024
MIN_LENGTH, MAX_LENGTH = 12, 1024
COOKIE = "readcast_session"


class PasswordError(ValueError):
    """The password was refused. The message is safe to show."""


# ---------- password ----------

_HASHING = threading.BoundedSemaphore(2)  # scrypt uses real memory; never run more than two at once


def _scrypt(password: str, salt: bytes, n: int, r: int, p: int) -> bytes:
    with _HASHING:
        return hashlib.scrypt(password.encode("utf-8"), salt=salt, n=n, r=r, p=p, maxmem=SCRYPT_MAXMEM, dklen=64)


def check_new_password(password: str) -> None:
    if not isinstance(password, str) or not (MIN_LENGTH <= len(password) <= MAX_LENGTH):
        raise PasswordError(f"The password must be {MIN_LENGTH} to {MAX_LENGTH:,} characters.")
    if not password.strip():
        raise PasswordError("The password can't be only spaces.")


def hash_password(password: str, n: int | None = None) -> dict:
    """The stored fields of a new password: salt, hash and the cost used. `n` is for tests only."""
    check_new_password(password)
    cost = n or SCRYPT_N
    salt = secrets.token_bytes(16)
    return {
        "salt": salt.hex(),
        "hash": _scrypt(password, salt, cost, SCRYPT_R, SCRYPT_P).hex(),
        "n": cost,
        "r": SCRYPT_R,
        "p": SCRYPT_P,
        "set_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }


def set_password(directory: Path, password: str, n: int | None = None) -> int:
    """Write the 001 password.json (only the migration tests and `migrate --undo` use this) and return its generation."""
    directory = Path(directory)
    fields = hash_password(password, n)
    previous = _read_json(directory / "password.json")
    generation = (int(previous.get("generation", 0)) if isinstance(previous, dict) else 0) + 1
    atomic_write(directory / "password.json", json.dumps({"v": 1, **fields, "generation": generation}))
    return generation


def verify_password(record: dict, password: str) -> bool:
    try:
        expected = bytes.fromhex(record["hash"])
        got = _scrypt(password, bytes.fromhex(record["salt"]), int(record["n"]), int(record["r"]), int(record["p"]))
    except (KeyError, ValueError, TypeError, MemoryError):
        return False
    return hmac.compare_digest(expected, got)

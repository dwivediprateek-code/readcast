"""Owner sign-in rules. Plain functions and small classes: no HTTP in here.

Files live outside the repository, in a 0700 directory, with 0600 files:
  password.json  written only by `readcast set-password`
  sessions.json  written only by the server (hashed tokens)
  feed.json      written only by the server (the private feed secret)
"""

from __future__ import annotations

import getpass
import hashlib
import hmac
import json
import secrets
import sys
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


def _scrypt(password: str, salt: bytes, n: int, r: int, p: int) -> bytes:
    return hashlib.scrypt(password.encode("utf-8"), salt=salt, n=n, r=r, p=p, maxmem=SCRYPT_MAXMEM, dklen=64)


def check_new_password(password: str) -> None:
    if not isinstance(password, str) or not (MIN_LENGTH <= len(password) <= MAX_LENGTH):
        raise PasswordError(f"The password must be {MIN_LENGTH} to {MAX_LENGTH:,} characters.")
    if not password.strip():
        raise PasswordError("The password can't be only spaces.")


def set_password(directory: Path, password: str, n: int | None = None) -> int:
    """Save a new password and return its generation. Older sessions stop working. `n` is for tests only."""
    check_new_password(password)
    directory = Path(directory)
    previous = _read_json(directory / "password.json")
    generation = (int(previous.get("generation", 0)) if isinstance(previous, dict) else 0) + 1
    cost = n or SCRYPT_N
    salt = secrets.token_bytes(16)
    record = {
        "v": 1,
        "salt": salt.hex(),
        "hash": _scrypt(password, salt, cost, SCRYPT_R, SCRYPT_P).hex(),
        "n": cost,
        "r": SCRYPT_R,
        "p": SCRYPT_P,
        "generation": generation,
        "set_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }
    atomic_write(directory / "password.json", json.dumps(record))
    return generation


def verify_password(record: dict, password: str) -> bool:
    try:
        expected = bytes.fromhex(record["hash"])
        got = _scrypt(password, bytes.fromhex(record["salt"]), int(record["n"]), int(record["r"]), int(record["p"]))
    except (KeyError, ValueError, TypeError, MemoryError):
        return False
    return hmac.compare_digest(expected, got)


class PasswordFile:
    """The password record, re-read whenever the file changes."""

    def __init__(self, directory: Path):
        self.path = Path(directory) / "password.json"
        self._key = None
        self._record = None
        self._lock = threading.Lock()

    def get(self) -> dict | None:
        with self._lock:
            key = _stat_key(self.path)
            if key != self._key or key is None:
                record = _read_json(self.path) if key else None
                valid = isinstance(record, dict) and "hash" in record and "salt" in record
                self._record = record if valid else None
                self._key = key
            return self._record

# ---------- feed secret ----------


class FeedSecret:
    def __init__(self, directory: Path, password: PasswordFile):
        self.path = Path(directory) / "feed.json"
        self.password = password
        self._lock = threading.Lock()
        self._key = None
        self._secret = None

    def _read(self) -> str | None:
        key = _stat_key(self.path)
        if key != self._key or key is None:
            data = _read_json(self.path) if key else None
            secret = data.get("secret") if isinstance(data, dict) else None
            self._secret = secret if isinstance(secret, str) and secret else None
            self._key = key
        return self._secret

    def _write(self) -> str:
        secret = secrets.token_urlsafe(32)
        atomic_write(self.path, json.dumps({"secret": secret}))
        self._secret, self._key = secret, _stat_key(self.path)
        return secret

    def get(self) -> str | None:
        if self.password.get() is None:
            return None
        with self._lock:
            return self._read() or self._write()

    def reset(self) -> str | None:
        if self.password.get() is None:
            return None
        with self._lock:
            return self._write()

    def matches(self, candidate) -> bool:
        secret = self.get()
        if not secret or not isinstance(candidate, str) or not candidate:
            return False
        return hmac.compare_digest(secret.encode(), candidate.encode())


# ---------- one object for the server ----------


class Auth:
    """Everything the request handler needs, created once per server."""

    def __init__(self, directory: Path | None = None, clock=_utcnow):
        self.dir = Path(directory) if directory else auth_dir()
        self.password = PasswordFile(self.dir)
        self.sessions = SessionStore(self.dir, clock=clock)
        self.limiter = GuessLimiter()
        self.feed = FeedSecret(self.dir, self.password)

    def is_set(self) -> bool:
        return self.password.get() is not None

    def generation(self) -> int:
        record = self.password.get()
        return int(record.get("generation", 0)) if record else 0

    def check_password(self, password: str) -> bool:
        record = self.password.get()
        return bool(record) and verify_password(record, password)


# ---------- command line ----------


def cli_set_password(directory: Path | None = None, n: int | None = None) -> int:
    """`readcast set-password`. Returns the exit code."""
    if not sys.stdin.isatty():
        print("set-password needs a terminal, so the password can be typed without showing.", file=sys.stderr)
        return 1
    try:
        first = getpass.getpass("New password: ")
        second = getpass.getpass("Type it again: ")
        if first != second:
            raise PasswordError("The two entries don't match. Nothing changed.")
        set_password(directory or auth_dir(), first, n=n)
    except PasswordError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    except (EOFError, KeyboardInterrupt):
        print("Cancelled. Nothing changed.", file=sys.stderr)
        return 1
    print("Password saved. Every device is signed out; sign in again with the new password.")
    return 0

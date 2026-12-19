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
import ipaddress
import json
import math
import os
import secrets
import sys
import threading
from collections import OrderedDict
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlparse

SCRYPT_N, SCRYPT_R, SCRYPT_P = 2**15, 8, 1
SCRYPT_MAXMEM = 64 * 1024 * 1024
MIN_LENGTH, MAX_LENGTH = 12, 1024
SESSION_DAYS = 30
REFRESH_AFTER = timedelta(days=1)
GUESS_LIMIT, GUESS_WINDOW, GUESS_BLOCK = 5, 15 * 60, 15 * 60
GUESS_TABLE = 10_000
COOKIE = "readcast_session"


class PasswordError(ValueError):
    """The password was refused. The message is safe to show."""


# ---------- files ----------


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


# ---------- sessions ----------


def _iso(moment: datetime) -> str:
    return moment.isoformat(timespec="seconds")


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class SessionStore:
    def __init__(self, directory: Path, clock=_utcnow):
        self.path = Path(directory) / "sessions.json"
        self.clock = clock
        self._key = None
        self._rows: dict = {}
        self._lock = threading.RLock()

    @staticmethod
    def _id(token: str) -> str:
        return hashlib.sha256(token.encode()).hexdigest()

    def _load(self) -> dict:
        key = _stat_key(self.path)
        if key != self._key or key is None:
            data = _read_json(self.path) if key else None
            self._rows = data if isinstance(data, dict) else {}
            self._key = key
        return self._rows

    def _save(self, rows: dict) -> None:
        now = self.clock()
        live = {}
        for sid, row in rows.items():
            try:
                if datetime.fromisoformat(row["expires"]) > now:
                    live[sid] = row
            except (KeyError, TypeError, ValueError):
                continue
        atomic_write(self.path, json.dumps(live))
        self._rows = live
        self._key = _stat_key(self.path)

    def create(self, generation: int) -> str:
        token = secrets.token_urlsafe(32)
        now = self.clock()
        with self._lock:
            rows = dict(self._load())
            rows[self._id(token)] = {
                "generation": generation,
                "expires": _iso(now + timedelta(days=SESSION_DAYS)),
                "refreshed": _iso(now),
            }
            self._save(rows)
        return token

    def check(self, token: str | None, generation: int) -> tuple[bool, bool]:
        """(valid, refresh_needed)."""
        if not token or not isinstance(token, str):
            return (False, False)
        with self._lock:
            row = self._load().get(self._id(token))
        if not row:
            return (False, False)
        now = self.clock()
        try:
            if row["generation"] != generation or datetime.fromisoformat(row["expires"]) <= now:
                return (False, False)
            return (True, now - datetime.fromisoformat(row["refreshed"]) >= REFRESH_AFTER)
        except (KeyError, TypeError, ValueError):
            return (False, False)

    def refresh(self, token: str) -> None:
        now = self.clock()
        with self._lock:
            rows = dict(self._load())
            row = rows.get(self._id(token))
            if row:
                rows[self._id(token)] = {**row, "expires": _iso(now + timedelta(days=SESSION_DAYS)), "refreshed": _iso(now)}
                self._save(rows)

    def end(self, token: str | None) -> None:
        if not token:
            return
        with self._lock:
            rows = dict(self._load())
            if rows.pop(self._id(token), None) is not None:
                self._save(rows)


# ---------- guessing ----------


def _bucket(address: str) -> str:
    try:
        ip = ipaddress.ip_address(address)
    except ValueError:
        return address
    if isinstance(ip, ipaddress.IPv6Address):
        if ip.ipv4_mapped:
            return str(ip.ipv4_mapped)
        return str(ipaddress.ip_network(f"{ip}/64", strict=False))
    return str(ip)


def minutes_text(seconds: float) -> str:
    n = max(1, math.ceil(seconds / 60))
    return "1 minute" if n == 1 else f"{n} minutes"


class GuessLimiter:
    """Counts wrong passwords per address, in memory."""

    def __init__(self, clock=None, max_entries: int = GUESS_TABLE):
        import time

        self.clock = clock or time.monotonic
        self.max_entries = max_entries
        self._rows: OrderedDict[str, dict] = OrderedDict()
        self._lock = threading.Lock()

    def __len__(self) -> int:
        return len(self._rows)

    def blocked_for(self, address: str) -> int:
        """Seconds left before this address may try again, 0 when it may."""
        key, now = _bucket(address), self.clock()
        with self._lock:
            row = self._rows.get(key)
            if not row or row["until"] <= now:
                return 0
            return math.ceil(row["until"] - now)

    def miss(self, address: str) -> None:
        key, now = _bucket(address), self.clock()
        with self._lock:
            row = self._rows.get(key) or {"misses": [], "until": 0.0}
            if row["until"] > now:
                return  # refused tries don't extend the wait
            row["misses"] = [t for t in row["misses"] if now - t < GUESS_WINDOW] + [now]
            if len(row["misses"]) >= GUESS_LIMIT:
                row["until"], row["misses"] = now + GUESS_BLOCK, []
            self._rows[key] = row
            self._rows.move_to_end(key)
            if len(self._rows) > self.max_entries:
                for stale in [k for k, r in self._rows.items() if r["until"] <= now and not r["misses"]]:
                    del self._rows[stale]
                while len(self._rows) > self.max_entries:
                    self._rows.popitem(last=False)

    def success(self, address: str) -> None:
        with self._lock:
            self._rows.pop(_bucket(address), None)


# ---------- who is asking ----------


def _plain(address: str) -> str:
    address = (address or "").strip()
    if address.lower().startswith("::ffff:") and "." in address:
        return address[7:]
    return address


def is_trusted_peer(peer: str, local: str) -> bool:
    """True for connections from the Readcast machine itself, the only ones whose forwarding headers count."""
    peer, local = _plain(peer), _plain(local)
    return peer in ("127.0.0.1", "::1") or (bool(local) and peer == local)


def _valid_ip(text: str | None) -> str | None:
    try:
        return str(ipaddress.ip_address(_plain(text or "")))
    except ValueError:
        return None


def client_address(peer: str, local: str, headers) -> str:
    peer = _plain(peer)
    if not is_trusted_peer(peer, local):
        return peer
    found = _valid_ip(headers.get("CF-Connecting-IP"))
    if found:
        return found
    lines = headers.get_all("X-Forwarded-For") if hasattr(headers, "get_all") else [headers.get("X-Forwarded-For")]
    forwarded = ",".join(line for line in (lines or []) if line).split(",")[-1]
    return _valid_ip(forwarded) or peer


def request_is_https(peer: str, local: str, headers) -> bool:
    if not is_trusted_peer(peer, local):
        return False
    return (headers.get("X-Forwarded-Proto") or "").split(",")[0].strip().lower() == "https"


def same_origin(method: str, headers, origin: str) -> bool:
    if method in ("GET", "HEAD"):
        return True
    fetch = headers.get("Sec-Fetch-Site")
    if fetch is not None:
        return fetch.strip().lower() == "same-origin"
    return (headers.get("Origin") or "") == origin


def safe_return_path(text) -> str:
    """Only ever a path on this site; anything else lands on the library."""
    if not isinstance(text, str) or not text.startswith("/") or text.startswith("//") or len(text) > 2048:
        return "/"
    if "\\" in text or any(ord(ch) < 32 or ord(ch) == 127 for ch in text):
        return "/"
    parsed = urlparse(text)
    if parsed.scheme or parsed.netloc:
        return "/"
    return text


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

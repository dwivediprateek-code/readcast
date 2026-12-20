"""The accounts file: who can sign in, with what password, which private feed link and which limits.

accounts.json lives in the sign-in folder (0700, files 0600). The `readcast` commands and the running
server both change it, so every change is a read-modify-write under the folder's one lock
(authfiles.dir_lock), and the server re-reads the file whenever it changes on disk.
"""

from __future__ import annotations

import hmac
import json
import re
import secrets
import shutil
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

from pdf_podcast import store
from pdf_podcast.auth import GuessLimiter, hash_password, verify_password
from pdf_podcast.authfiles import _read_json, _stat_key, atomic_write, auth_dir, dir_lock, server_running
from pdf_podcast.sessions import SessionStore, _utcnow, prune_account
from pdf_podcast.shares import Shares, prune_account as prune_shares

USERNAME_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{1,31}$")
OWNER_NAME = "owner"
DEFAULT_LIMITS = {"scripts": 5, "rewrites": 20, "storage_bytes": 2_000_000_000}
NO_OWNER = "No owner yet. Run readcast set-password first."


class AccountError(ValueError):
    """A change was refused. The message is one plain line and is safe to show."""


def normalize_username(raw) -> str:
    name = str(raw or "").strip().lower()
    if not USERNAME_RE.match(name):
        raise AccountError("Usernames are 2 to 32 characters: a-z, 0-9, - and _, starting with a letter or number.")
    return name


def _view(account_id: str, record: dict) -> dict:
    return {"id": account_id, **record}


class Accounts:
    def __init__(self, directory: Path | None = None, n: int | None = None):
        self.dir = Path(directory) if directory else auth_dir()
        self.path = self.dir / "accounts.json"
        self.n = n  # scrypt cost for new passwords; tests only
        self._key = None
        self._records: dict[str, dict] = {}
        self._guard = threading.Lock()
        self._dummy: dict | None = None

    # ----- reading -----

    def _read(self) -> dict[str, dict]:
        with self._guard:
            key = _stat_key(self.path)
            if key != self._key or key is None:
                data = _read_json(self.path) if key else None
                records = data.get("accounts") if isinstance(data, dict) and data.get("v") == 2 else None
                self._records = records if isinstance(records, dict) else {}
                self._key = key
            return self._records

    def all(self) -> list[dict]:
        """Every account, the owner first and then in the order they were made."""
        rows = [_view(i, r) for i, r in self._read().items() if isinstance(r, dict)]
        return sorted(rows, key=lambda a: (a["role"] != "owner", a.get("created") or ""))

    def has_accounts(self) -> bool:
        return bool(self._read())

    def owner(self) -> dict | None:
        return next((a for a in self.all() if a["role"] == "owner"), None)

    def by_id(self, account_id) -> dict | None:
        record = self._read().get(account_id) if isinstance(account_id, str) else None
        return _view(account_id, record) if isinstance(record, dict) else None

    def by_username(self, username) -> dict | None:
        try:
            name = normalize_username(username)
        except AccountError:
            return None
        return next((a for a in self.all() if a["username"] == name), None)

    def by_feed_secret(self, candidate, active_only: bool = True) -> dict | None:
        """The account whose feed link this is. Every secret is compared, so the answer takes the same time either way."""
        if not isinstance(candidate, str) or not candidate:
            return None
        found = None
        for account in self.all():
            if hmac.compare_digest(str(account.get("feed") or "").encode(), candidate.encode()):
                found = account
        return found if found and (found["active"] or not active_only) else None

    # ----- changing -----

    def update(self, fn):
        """Run `fn(records)` on a fresh copy of the file under the lock and save what it leaves. If it raises, nothing is saved."""
        with dir_lock(self.dir):
            data = _read_json(self.path)
            if self.path.exists() and not (isinstance(data, dict) and data.get("v") == 2 and isinstance(data.get("accounts"), dict)):
                raise AccountError("accounts.json is damaged. Nothing was changed.")
            records = data["accounts"] if data else {}
            result = fn(records)
            atomic_write(self.path, json.dumps({"v": 2, "accounts": records}))
            with self._guard:
                self._key = None  # the next read sees the new file
            return result

    def _new(self, records: dict, username: str, role: str, fields: dict) -> dict:
        if any(r.get("username") == username for r in records.values()):
            raise AccountError("That username is taken.")
        account_id = secrets.token_hex(8)
        while account_id in records:
            account_id = secrets.token_hex(8)
        records[account_id] = {
            "username": username,
            "role": role,
            "active": True,
            **fields,
            "generation": 1,
            "feed": secrets.token_urlsafe(32),
            "limits": None if role == "owner" else dict(DEFAULT_LIMITS),
            "created": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        }
        return _view(account_id, records[account_id])

    def add(self, username: str, password: str) -> dict:
        """A new member. The owner has to exist first."""
        name = normalize_username(username)
        fields = hash_password(password, self.n)

        def go(records):
            if not any(r.get("role") == "owner" for r in records.values()):
                raise AccountError(NO_OWNER)
            return self._new(records, name, "member", fields)

        return self.update(go)

    def _target(self, records: dict, username: str | None) -> str:
        """The id of the named account, or of the owner when no name is given."""
        owner = next((i for i, r in records.items() if r.get("role") == "owner"), None)
        if owner is None:
            raise AccountError(NO_OWNER)
        if username is None:
            return owner
        name = normalize_username(username)
        found = next((i for i, r in records.items() if r.get("username") == name), None)
        if found is None:
            raise AccountError(f"There is no account named {name}.")
        return found

    def set_password(self, username: str | None, password: str) -> tuple[dict, bool]:
        """Replace a password and sign that person out everywhere. With no username it means the owner, and on an
        install with no accounts it creates the owner. Returns (account, created)."""
        fields = hash_password(password, self.n)

        def go(records):
            if username is None and not records:
                return self._new(records, OWNER_NAME, "owner", fields), True
            account_id = self._target(records, username)
            records[account_id].update(fields)
            records[account_id]["generation"] = int(records[account_id].get("generation", 0)) + 1
            return _view(account_id, records[account_id]), False

        return self.update(go)

    def set_active(self, username: str, active: bool) -> dict:
        def go(records):
            account_id = self._target(records, username)
            if records[account_id]["role"] == "owner":
                raise AccountError("The owner can't be disabled.")
            records[account_id]["active"] = bool(active)
            if not active:
                records[account_id]["generation"] = int(records[account_id].get("generation", 0)) + 1  # old sign-ins stay dead
            return _view(account_id, records[account_id])

        return self.update(go)

    def set_limits(self, username: str, scripts: int | None = None, rewrites: int | None = None, storage_gb: float | None = None) -> dict:
        if scripts is not None and not 0 <= scripts <= 1000:
            raise AccountError("AI scripts per day must be a whole number from 0 to 1,000.")
        if rewrites is not None and not 0 <= rewrites <= 1000:
            raise AccountError("Section rewrites per day must be a whole number from 0 to 1,000.")
        if storage_gb is not None and not 0.1 <= storage_gb <= 1000:
            raise AccountError("Storage must be from 0.1 to 1,000 GB.")

        def go(records):
            account_id = self._target(records, username)
            if records[account_id]["role"] == "owner":
                raise AccountError("The owner has no limits to set.")
            limits = {**DEFAULT_LIMITS, **(records[account_id].get("limits") or {})}
            if scripts is not None:
                limits["scripts"] = scripts
            if rewrites is not None:
                limits["rewrites"] = rewrites
            if storage_gb is not None:
                limits["storage_bytes"] = int(round(storage_gb * 1_000_000_000))
            records[account_id]["limits"] = limits
            return _view(account_id, records[account_id])

        return self.update(go)

    def reset_feed(self, account_id: str) -> str:
        """A new private feed link for one account. The old one stops working."""

        def go(records):
            if account_id not in records:
                raise AccountError("That account is gone.")
            records[account_id]["feed"] = secrets.token_urlsafe(32)
            return records[account_id]["feed"]

        return self.update(go)

    def remove(self, username: str) -> dict:
        """Delete the account, its sessions, its usage and its feed link, then all its episodes."""

        def go(records):
            account_id = self._target(records, username)
            if records[account_id]["role"] == "owner":
                raise AccountError("The owner can't be removed.")
            gone = _view(account_id, records.pop(account_id))
            prune_account(self.dir, account_id)
            prune_shares(self.dir, account_id)
            usage = _read_json(self.dir / "usage.json")
            if isinstance(usage, dict) and usage.pop(account_id, None) is not None:
                atomic_write(self.dir / "usage.json", json.dumps(usage))
            return gone

        gone = self.update(go)
        folder = store.account_root(gone["id"])
        for attempt in range(5):  # a stopping job may still be closing a file in there
            try:
                if folder.exists():
                    shutil.rmtree(folder)
                break
            except OSError:
                if attempt == 4:
                    raise
                time.sleep(0.2)
        return gone

    # ----- signing in -----

    def _dummy_record(self) -> dict:
        if self._dummy is None:
            self._dummy = hash_password("never-a-real-password", self.n)
        return self._dummy

    def warm_up(self) -> None:
        """Make the stand-in password record now, so the first unknown username isn't slower than the rest."""
        self._dummy_record()

    def verify(self, username, password) -> dict | None:
        """The account when the username and password are right and the account is active, else None.
        One scrypt runs in every case, so the time doesn't say whether the username exists."""
        account = self.by_username(username)
        if account is None or not account["active"]:
            verify_password(self._dummy_record(), str(password or ""))
            return None
        return account if verify_password(account, str(password or "")) else None

    def server_running(self) -> bool:
        return server_running(self.dir)


_SHARED: dict[str, Accounts] = {}
_SHARED_GUARD = threading.Lock()


def shared(directory: Path | None = None) -> Accounts:
    """One Accounts reader per sign-in folder in this process, for code that only needs to ask whether an account exists."""
    folder = Path(directory) if directory else auth_dir()
    with _SHARED_GUARD:
        return _SHARED.setdefault(str(folder.absolute()), Accounts(folder))


class AccountsAuth:
    """Everything the request handler needs, created once per server."""

    def __init__(self, directory: Path | None = None, clock=_utcnow, n: int | None = None):
        self.dir = Path(directory) if directory else auth_dir()
        self.accounts = Accounts(self.dir, n=n)
        self.sessions = SessionStore(self.dir, clock=clock)
        self.shares = Shares(self.dir)
        self.limiter = GuessLimiter()
        self.accounts.warm_up()


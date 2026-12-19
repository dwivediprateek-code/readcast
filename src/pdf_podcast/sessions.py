"""Server-side login sessions: hashed tokens in sessions.json. Every session belongs to one account.

Every change is a read-modify-write under the sign-in folder's one lock, because the server and the
`readcast` commands (`remove-user`) both write this file."""

from __future__ import annotations

import hashlib
import json
import secrets
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path

from pdf_podcast.authfiles import _read_json, _stat_key, atomic_write, dir_lock

SESSION_DAYS = 30
REFRESH_AFTER = timedelta(days=1)


def _iso(moment: datetime) -> str:
    return moment.isoformat(timespec="seconds")


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def prune_account(directory: Path, account_id: str) -> None:
    """Drop every session of one account. The caller holds the folder lock."""
    path = Path(directory) / "sessions.json"
    rows = _read_json(path)
    if not isinstance(rows, dict):
        return
    kept = {sid: row for sid, row in rows.items() if not (isinstance(row, dict) and row.get("account") == account_id)}
    if len(kept) != len(rows):
        atomic_write(path, json.dumps(kept))


class SessionStore:
    def __init__(self, directory: Path, clock=_utcnow):
        self.dir = Path(directory)
        self.path = self.dir / "sessions.json"
        self.clock = clock
        self._key = None
        self._rows: dict = {}
        self._lock = threading.RLock()

    @staticmethod
    def _id(token: str) -> str:
        return hashlib.sha256(token.encode()).hexdigest()

    def _load(self) -> dict:
        """The rows as last seen; re-read when the file changes (it may have been written by another process)."""
        key = _stat_key(self.path)
        if key != self._key or key is None:
            data = _read_json(self.path) if key else None
            self._rows = data if isinstance(data, dict) else {}
            self._key = key
        return self._rows

    def _change(self, fn) -> None:
        """Read the file fresh under the folder lock, let `fn` edit the rows, and write them back."""
        with self._lock, dir_lock(self.dir):
            data = _read_json(self.path)
            rows = dict(data) if isinstance(data, dict) else {}
            if fn(rows) is False:
                return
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

    def create(self, account_id: str, generation: int) -> str:
        token = secrets.token_urlsafe(32)
        now = self.clock()

        def add(rows: dict) -> None:
            rows[self._id(token)] = {
                "account": account_id,
                "generation": generation,
                "expires": _iso(now + timedelta(days=SESSION_DAYS)),
                "refreshed": _iso(now),
            }

        self._change(add)
        return token

    def check(self, token: str | None, accounts) -> tuple[str | None, bool]:
        """(account id, refresh_needed). The account id is None unless the session's account exists, is active
        and has not signed this session out by changing its password."""
        if not token or not isinstance(token, str):
            return (None, False)
        with self._lock:
            row = self._load().get(self._id(token))
        if not isinstance(row, dict):
            return (None, False)
        account = accounts.by_id(row.get("account"))
        if account is None or not account["active"]:
            return (None, False)
        now = self.clock()
        try:
            if row["generation"] != account["generation"] or datetime.fromisoformat(row["expires"]) <= now:
                return (None, False)
            return (account["id"], now - datetime.fromisoformat(row["refreshed"]) >= REFRESH_AFTER)
        except (KeyError, TypeError, ValueError):
            return (None, False)

    def refresh(self, token: str) -> None:
        now = self.clock()
        sid = self._id(token)

        def push(rows: dict):
            row = rows.get(sid)
            if not isinstance(row, dict):
                return False
            rows[sid] = {**row, "expires": _iso(now + timedelta(days=SESSION_DAYS)), "refreshed": _iso(now)}

        self._change(push)

    def end(self, token: str | None) -> None:
        if not token:
            return
        sid = self._id(token)
        self._change(lambda rows: None if rows.pop(sid, None) is not None else False)

"""Server-side login sessions: hashed tokens in sessions.json."""

from __future__ import annotations

import hashlib
import json
import secrets
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path

from pdf_podcast.authfiles import _read_json, _stat_key, atomic_write

SESSION_DAYS = 30
REFRESH_AFTER = timedelta(days=1)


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

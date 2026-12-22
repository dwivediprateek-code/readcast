"""Share links: one random link per shared episode, kept in shares.json next to the accounts.

Rows are {token: {"account", "episode", "created"}}. Like the accounts file, every change is a read-modify-write under the
folder's one lock (authfiles.dir_lock), so the server and the `readcast` commands can both change it, and the server re-reads
the file whenever it changes. Tokens are kept as they are, not hashed, so the dialog can show a link again (decision D-043).
"""

from __future__ import annotations

import hmac
import json
import secrets
import threading
from datetime import datetime, timezone
from pathlib import Path

from pdf_podcast import listens
from pdf_podcast.authfiles import _read_json, _stat_key, atomic_write, auth_dir, dir_lock

TOKEN_CHARS = 32  # secrets.token_urlsafe(24): 192 bits


class ShareError(ValueError):
    """A change was refused. The message is one plain line."""


class Shares:
    def __init__(self, directory: Path | None = None):
        self.dir = Path(directory) if directory else auth_dir()
        self.path = self.dir / "shares.json"
        self._key = None
        self._links: dict[str, dict] = {}
        self._guard = threading.Lock()

    # ----- reading -----

    def _read(self) -> dict[str, dict]:
        with self._guard:
            key = _stat_key(self.path)
            if key != self._key or key is None:
                data = _read_json(self.path) if key else None
                links = data.get("links") if isinstance(data, dict) and data.get("v") == 1 else None
                self._links = links if isinstance(links, dict) else {}
                self._key = key
            return self._links

    def token_for(self, account: str, episode: str) -> str | None:
        return next((t for t, row in self._read().items() if row.get("account") == account and row.get("episode") == episode), None)

    def ids_for(self, account: str) -> set[str]:
        return {row["episode"] for row in self._read().values() if row.get("account") == account}

    def counts(self) -> dict[str, int]:
        out: dict[str, int] = {}
        for row in self._read().values():
            out[row.get("account")] = out.get(row.get("account"), 0) + 1
        return out

    def any(self) -> bool:
        return bool(self._read())

    def lookup(self, candidate, accounts) -> tuple[str, str] | None:
        """(account id, episode id) for a working link, else None. Every stored token is compared, and exactly one account
        is looked up, whatever the answer, so how long this takes does not say whether the token was close."""
        wanted = candidate.encode() if isinstance(candidate, str) else b""
        found = None
        for token, row in self._read().items():
            if hmac.compare_digest(token.encode(), wanted):
                found = row
        account = accounts.by_id(found["account"] if found else "0" * 16)
        if found and account and account.get("active"):
            return found["account"], found["episode"]
        return None

    # ----- changing -----

    def _update(self, fn):
        with dir_lock(self.dir):
            data = _read_json(self.path)
            if self.path.exists() and not (isinstance(data, dict) and data.get("v") == 1 and isinstance(data.get("links"), dict)):
                raise ShareError("shares.json is damaged. Nothing was changed.")
            links = data["links"] if data else {}
            before, tokens = json.dumps(links, sort_keys=True), set(links)
            result = fn(links)
            if json.dumps(links, sort_keys=True) != before:
                atomic_write(self.path, json.dumps({"v": 1, "links": links}))
                with self._guard:
                    self._key = None  # the next read sees the new file
                listens.delete(self.dir, tokens - set(links))  # a link's stats go with it, only once the link is really gone
            return result

    def create(self, account: str, episode: str) -> str:
        """The link of this episode: the one it has, or a new one. Two tabs get the same link."""

        def go(links):
            for token, row in links.items():
                if row.get("account") == account and row.get("episode") == episode:
                    return token
            token = secrets.token_urlsafe(24)
            while token in links:
                token = secrets.token_urlsafe(24)
            links[token] = {"account": account, "episode": episode, "created": datetime.now(timezone.utc).isoformat(timespec="seconds")}
            return token

        return self._update(go)

    def stop(self, account: str, episode: str) -> bool:
        def go(links):
            gone = [t for t, row in links.items() if row.get("account") == account and row.get("episode") == episode]
            for token in gone:
                del links[token]
            return bool(gone)

        return self._update(go)

    def stop_all(self, account: str) -> int:
        def go(links):
            gone = [t for t, row in links.items() if row.get("account") == account]
            for token in gone:
                del links[token]
            return len(gone)

        return self._update(go)


_SHARED: dict[str, Shares] = {}
_SHARED_GUARD = threading.Lock()


def shared(directory: Path | None = None) -> Shares:
    """One reader per sign-in folder in this process, for code that only asks which episodes are shared."""
    folder = Path(directory) if directory else auth_dir()
    with _SHARED_GUARD:
        return _SHARED.setdefault(str(folder.absolute()), Shares(folder))


def shared_ids(account_id: str | None) -> set[str]:
    """The shared episode ids of one account, for the Shared labels."""
    try:
        return shared().ids_for(account_id)
    except RuntimeError:  # a test with no sign-in folder: nothing is shared
        return set()


def prune_account(directory: Path, account_id: str) -> None:
    """Drop every link of one account. The caller holds the folder lock (this is part of removing the account)."""
    path = Path(directory) / "shares.json"
    data = _read_json(path)
    links = data.get("links") if isinstance(data, dict) and data.get("v") == 1 else None
    if not isinstance(links, dict):
        return
    kept = {t: row for t, row in links.items() if not (isinstance(row, dict) and row.get("account") == account_id)}
    if len(kept) != len(links):
        atomic_write(path, json.dumps({"v": 1, "links": kept}))
        listens.delete(directory, set(links) - set(kept))

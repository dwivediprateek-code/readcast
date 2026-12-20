"""`readcast migrate --undo`: put a one-person install back the way 001 had it, so the old version can run again.

It refuses unless Readcast is stopped, there is only the owner, and nothing is half-done. The episode folders
move first and the sign-in files after, so a failure part-way leaves the accounts layout whole."""

from __future__ import annotations

import json
import os
from pathlib import Path

from pdf_podcast import store
from pdf_podcast.authfiles import _read_json, atomic_write, auth_dir, dir_lock, hold_server_lock
from pdf_podcast.shares import Shares
from pdf_podcast.migrate import JOURNAL, MigrationError, _accounts, _the_owner, episodes_root

PASSWORD_FIELDS = ("salt", "hash", "n", "r", "p", "set_at", "generation")


def undo(directory: Path | None = None, hook=None) -> str:
    """Returns one plain line saying what happened. Raises MigrationError, having changed nothing, when it can't."""
    directory = Path(directory) if directory else auth_dir()
    say = hook or (lambda step: None)
    fd = hold_server_lock(directory)
    if fd is None:
        raise MigrationError("Stop Readcast first.")
    try:
        with dir_lock(directory):
            return _undo(directory, say)
    finally:
        os.close(fd)


def _undo(directory: Path, say) -> str:
    accounts = _accounts(directory)
    if not accounts:
        raise MigrationError("There is nothing to undo: this install has no accounts. Nothing was changed.")
    if (directory / JOURNAL).exists() or (directory / "password.json").exists():
        raise MigrationError("An upgrade is half-done. Start Readcast once to finish it, stop it, then undo. Nothing was changed.")
    owner = _the_owner(accounts)
    if len(accounts) > 1:
        raise MigrationError("Other people have accounts. Remove them first (readcast remove-user), because the old version has one password. Nothing was changed.")
    if Shares(directory).any():
        raise MigrationError("Run `readcast stop-sharing owner` first: share links would stop working. Nothing was changed.")
    root, mine = episodes_root(), store.account_root(owner)
    folders = sorted(p.name for p in mine.iterdir() if p.is_dir()) if mine.is_dir() else []
    clash = next((name for name in folders if os.path.lexists(root / name)), None)
    if clash:
        raise MigrationError(f"There is already an episode folder {clash} where it would go. Nothing was changed.")
    moved = []
    try:
        for name in folders:
            os.rename(mine / name, root / name)
            moved.append(name)
            say("move")
    except OSError as exc:
        for name in moved:
            os.rename(root / name, mine / name)
        raise MigrationError(f"Moving the episodes failed ({exc.strerror or exc}). Everything was put back as it was.") from exc
    record = accounts[owner]
    atomic_write(directory / "password.json", json.dumps({"v": 1, **{k: record[k] for k in PASSWORD_FIELDS if k in record}}))
    say("password")
    atomic_write(directory / "feed.json", json.dumps({"secret": record["feed"]}))
    say("feed")
    sessions = _read_json(directory / "sessions.json")
    if isinstance(sessions, dict):
        kept = {sid: {k: v for k, v in row.items() if k != "account"} for sid, row in sessions.items() if isinstance(row, dict) and row.get("account") == owner}
        atomic_write(directory / "sessions.json", json.dumps(kept))
    say("sessions")
    try:
        mine.rmdir()
    except OSError:
        pass
    (directory / "accounts.json").unlink()
    (directory / "usage.json").unlink(missing_ok=True)
    (directory / "shares.json").unlink(missing_ok=True)  # empty by now
    return f"Undone. {len(folders)} episode(s) are back in episodes/ and the old password file is back. Start the earlier version of Readcast."

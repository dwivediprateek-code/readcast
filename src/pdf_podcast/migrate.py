"""Moving a 001 install (one password, episodes straight in episodes/) to accounts. It runs as the first step of `serve`.

Every step can be repeated, and a journal (migration.json) records where it got to, so a crash or a power
cut is finished at the next start. A move that fails is rolled back and the server refuses to start with
one plain reason. Anything unexpected refuses and changes nothing. `migrate --undo` is in migrate_undo.py."""

from __future__ import annotations

import json
import os
import secrets
import shutil
from datetime import datetime, timezone
from pathlib import Path

from pdf_podcast import store
from pdf_podcast.authfiles import _read_json, atomic_write, auth_dir, dir_lock, ensure_private_dir

JOURNAL = "migration.json"
KINDS, PHASES = ("upgrade", "adopt"), ("config", "moving", "finishing")
OLD_FILES = ("password.json", "sessions.json", "feed.json")


class MigrationError(Exception):
    """Readcast can't start (or undo) safely. The message is one plain reason."""


def episodes_root() -> Path:
    return store.project_root() / "episodes"


def candidates(root: Path) -> list[str]:
    """Episode folders sitting directly in episodes/ (made before accounts). A link or a folder on another disk refuses."""
    if not root.is_dir():
        return []
    found = []
    for path in sorted(root.iterdir()):
        if not store.ID_RE.match(path.name) or not (path / "meta.json").is_file():
            continue
        if path.is_symlink():
            raise MigrationError(f"The episode folder {path.name} is a link, so Readcast won't move it. Nothing was changed.")
        if path.lstat().st_dev != root.lstat().st_dev:
            raise MigrationError(f"The episode folder {path.name} is on another disk, so Readcast won't move it. Nothing was changed.")
        found.append(path.name)
    return found


def _json(path: Path, what: str):
    """A file that exists must be readable JSON of the right shape; anything else stops the start."""
    data = _read_json(path)
    if data is None:
        raise MigrationError(f"{what} can't be read. Readcast stopped so nothing is lost. Nothing was changed.")
    return data


def _journal(directory: Path) -> dict | None:
    path = directory / JOURNAL
    if not path.exists():
        return None
    data = _read_json(path)
    ok = (
        isinstance(data, dict)
        and data.get("v") == 1
        and data.get("kind") in KINDS
        and data.get("phase") in PHASES
        and (data["kind"] == "upgrade" or data["phase"] != "config")
        and isinstance(data.get("owner"), str)
        and isinstance(data.get("moves"), list)
        and all(isinstance(m, str) and store.ID_RE.match(m) for m in data["moves"])
        and (data.get("backup") is None or (isinstance(data["backup"], str) and data["backup"].startswith("backup-001-") and "/" not in data["backup"]))
        and (data["kind"] == "adopt" or data.get("backup"))
    )
    if not ok:
        raise MigrationError("The upgrade notes (migration.json) aren't something this version understands. Readcast stopped. Nothing was changed.")
    return data


def _save(directory: Path, journal: dict) -> None:
    atomic_write(directory / JOURNAL, json.dumps(journal))


def _accounts(directory: Path) -> dict | None:
    """The accounts in accounts.json, None when there is no file."""
    path = directory / "accounts.json"
    if not path.exists():
        return None
    data = _json(path, "accounts.json")
    accounts = data.get("accounts") if isinstance(data, dict) and data.get("v") == 2 else None
    if not isinstance(accounts, dict):
        raise MigrationError("accounts.json isn't in a form this version understands. Readcast stopped. Nothing was changed.")
    return accounts


def _the_owner(accounts: dict) -> str:
    owners = [i for i, a in accounts.items() if isinstance(a, dict) and a.get("role") == "owner"]
    if len(owners) != 1:
        raise MigrationError("accounts.json should have exactly one owner. Readcast stopped. Nothing was changed.")
    return owners[0]


def run(directory: Path | None = None, hook=None) -> str:
    """Bring the install up to date. Returns what it did: "none", "upgrade", "adopt" or "resumed".
    `hook(step)` is called after each step; tests use it to stop part-way, as a power cut would."""
    directory = Path(directory) if directory else auth_dir()
    say = hook or (lambda step: None)
    with dir_lock(directory):
        journal = _journal(directory)
        accounts = _accounts(directory)
        old = directory / "password.json"
        if journal is not None:
            return _resume(directory, journal, accounts, say)
        if old.exists():
            if accounts is not None:
                raise MigrationError("Both the old password file and the accounts file are here. Readcast stopped so nothing is lost. Nothing was changed.")
            return _upgrade(directory, say)
        if not accounts:
            candidates(episodes_root())  # a link or a foreign disk is refused even before there is an owner
            return "none"  # a fresh install: episodes wait for the first set-password
        owner = _the_owner(accounts)
        waiting = candidates(episodes_root())
        if not waiting:
            return "none"
        journal = {"v": 1, "kind": "adopt", "owner": owner, "phase": "moving", "moves": waiting, "backup": None}
        _save(directory, journal)
        say("journal")
        _finish_moves(directory, journal, say)
        return "adopt"


def _upgrade(directory: Path, say) -> str:
    root = episodes_root()
    waiting = candidates(root)
    record = _json(directory / "password.json", "The old password file")
    if not isinstance(record, dict) or not all(k in record for k in ("salt", "hash", "n", "r", "p")):
        raise MigrationError("The old password file isn't in a form this version understands. Readcast stopped. Nothing was changed.")
    for name in ("sessions.json", "feed.json"):
        if (directory / name).exists():
            _json(directory / name, name)
    backup = "backup-001-" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    while (directory / backup).exists():
        backup += "x"
    ensure_private_dir(directory / backup)
    for name in OLD_FILES:
        if (directory / name).exists():
            atomic_write(directory / backup / name, (directory / name).read_bytes())
    say("backup")
    journal = {"v": 1, "kind": "upgrade", "owner": secrets.token_hex(8), "phase": "config", "moves": waiting, "backup": backup}
    _save(directory, journal)
    say("journal")
    _config(directory, journal, say)
    _finish_moves(directory, journal, say)
    return "upgrade"


def _config(directory: Path, journal: dict, say) -> None:
    """Make the owner's account from the old password and feed files, and tag the old sessions with it."""
    owner = journal["owner"]
    existing = _accounts(directory)
    if existing is None:
        old = _json(directory / "password.json", "The old password file")
        feed = _read_json(directory / "feed.json")
        secret = feed.get("secret") if isinstance(feed, dict) else None
        record = {
            "username": "owner",
            "role": "owner",
            "active": True,
            **{k: old[k] for k in ("salt", "hash", "n", "r", "p")},
            "set_at": old.get("set_at") or datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "generation": int(old.get("generation") or 1),
            "feed": secret if isinstance(secret, str) and secret else secrets.token_urlsafe(32),
            "limits": None,
            "created": old.get("set_at") or datetime.now(timezone.utc).isoformat(timespec="seconds"),
        }
        atomic_write(directory / "accounts.json", json.dumps({"v": 2, "accounts": {owner: record}}))
    elif list(existing) != [owner]:
        raise MigrationError("accounts.json isn't the one this upgrade started. Readcast stopped. Nothing was changed.")
    say("config")
    path = directory / "sessions.json"
    rows = _read_json(path) if path.exists() else None
    if isinstance(rows, dict):
        tagged = {sid: ({**row, "account": row.get("account", owner)} if isinstance(row, dict) else row) for sid, row in rows.items()}
        if tagged != rows:
            atomic_write(path, json.dumps(tagged))
    say("sessions")
    journal["phase"] = "moving"
    _save(directory, journal)
    say("phase-moving")


def _resume(directory: Path, journal: dict, accounts: dict | None, say) -> str:
    if journal["kind"] == "upgrade" and journal["phase"] == "config":
        _config(directory, journal, say)
    elif accounts is None or journal["owner"] not in accounts:
        raise MigrationError("The upgrade notes don't match the accounts file. Readcast stopped. Nothing was changed.")
    _finish_moves(directory, journal, say)
    return "resumed"


def _finish_moves(directory: Path, journal: dict, say) -> None:
    if journal["phase"] == "moving":
        try:
            _move_in(journal, say)
        except OSError as exc:
            _roll_back(directory, journal)
            raise MigrationError(f"Moving the episodes failed ({exc.strerror or exc}). Everything was put back as it was.") from exc
        journal["phase"] = "finishing"
        _save(directory, journal)
        say("phase-finishing")
    if journal["kind"] == "upgrade":
        for name in ("password.json", "feed.json"):
            if (directory / name).exists():
                os.replace(directory / name, directory / journal["backup"] / name)
                say("finish-" + name)
    (directory / JOURNAL).unlink()
    say("done")


def _move_in(journal: dict, say) -> None:
    root = episodes_root()
    target = store.ensure_account_root(journal["owner"])
    say("root")
    for episode in journal["moves"]:
        source, dest = root / episode, target / episode
        if source.exists() and dest.exists():
            raise MigrationError(f"The episode {episode} is in both places. Readcast stopped. Nothing more was moved.")
        if source.exists():
            os.rename(source, dest)
        say("move")


def _roll_back(directory: Path, journal: dict) -> None:
    """Put everything back as it was before this migration started."""
    root, target = episodes_root(), store.account_root(journal["owner"])
    for episode in journal["moves"]:
        if (target / episode).exists() and not (root / episode).exists():
            os.rename(target / episode, root / episode)
    if journal["kind"] == "upgrade":
        backup = directory / journal["backup"]
        for name in OLD_FILES:
            if (backup / name).exists():
                atomic_write(directory / name, (backup / name).read_bytes())
        (directory / "accounts.json").unlink(missing_ok=True)
        shutil.rmtree(backup, ignore_errors=True)
    try:
        target.rmdir()  # only when it is empty
    except OSError:
        pass
    (directory / JOURNAL).unlink(missing_ok=True)

"""What a member may start: AI scripts and rewrites per day, one heavy job at a time, and a storage cap.

The owner has no limits and every function here returns at once for the owner. A refusal is a
LimitError, which the server answers with 429 and a plain sentence. Counts live in usage.json next to
the accounts file and are only written here (and pruned by `remove-user`)."""

from __future__ import annotations

import contextlib
import json
import threading
import time
from datetime import datetime

from pdf_podcast.accounts import DEFAULT_LIMITS
from pdf_podcast.authfiles import _read_json, atomic_write, auth_dir, dir_lock

STORAGE_CACHE_SECONDS = 30
KINDS = {"scripts": "AI scripts", "rewrites": "section rewrites"}


class LimitError(ValueError):
    """A member asked for something over their limit. The message says which limit and when it frees up."""


def _now() -> datetime:
    return datetime.now()  # the machine's own clock and midnight


def _today() -> str:
    return _now().date().isoformat()


def is_member(account: dict | None) -> bool:
    return bool(account) and account.get("role") != "owner"


def caps(account: dict) -> dict:
    return {**DEFAULT_LIMITS, **(account.get("limits") or {})}


# ----- daily counts -----


def _row(data: dict, account_id: str) -> dict:
    row = data.get(account_id)
    if not isinstance(row, dict) or row.get("day") != _today():
        return {"day": _today(), "scripts": 0, "rewrites": 0}
    return {"day": row["day"], "scripts": int(row.get("scripts") or 0), "rewrites": int(row.get("rewrites") or 0)}


def _read_usage() -> dict:
    data = _read_json(auth_dir() / "usage.json")
    return data if isinstance(data, dict) else {}


def take(account: dict, kind: str) -> None:
    """Use up one AI script or rewrite for today, or refuse. The check and the count happen under one lock,
    so two requests can't both take the last one. A failed or stopped job doesn't give it back."""
    if not is_member(account):
        return
    cap = int(caps(account)[kind])
    with dir_lock(auth_dir()):
        data = _read_usage()
        row = _row(data, account["id"])
        if row[kind] >= cap:
            raise LimitError(f"You've used today's {cap} {KINDS[kind][:-1] if cap == 1 else KINDS[kind]}. More at midnight.")
        row[kind] += 1
        data[account["id"]] = row
        atomic_write(auth_dir() / "usage.json", json.dumps(data))


# ----- one heavy job at a time -----

_HEAVY: set[str] = set()
_HEAVY_LOCK = threading.Lock()


def acquire_heavy(account: dict) -> None:
    if not is_member(account):
        return
    with _HEAVY_LOCK:
        if account["id"] in _HEAVY:
            raise LimitError("One job at a time. Wait for the one running to finish.")
        _HEAVY.add(account["id"])


def release_heavy(account_id: str | None) -> None:
    with _HEAVY_LOCK:
        _HEAVY.discard(account_id)


@contextlib.contextmanager
def heavy_slot(account: dict):
    """For work done inside a request (local YouTube transcription)."""
    acquire_heavy(account)
    try:
        yield
    finally:
        if is_member(account):
            release_heavy(account["id"])


def heavy_hook(account: dict):
    """What `fetch_source` takes as `heavy`: a way to enter the slot, or None when nothing is limited."""
    return (lambda: heavy_slot(account)) if is_member(account) else None


# ----- storage -----

_SIZES: dict[str, tuple[float, int]] = {}
_SIZES_LOCK = threading.Lock()


def storage_used(account_id: str) -> int:
    """Every byte in the account's episode folders, cached for a short time. 0 when the folder isn't there."""
    from pdf_podcast import store
    from pdf_podcast.store_upkeep import folder_bytes

    with _SIZES_LOCK:
        cached = _SIZES.get(account_id)
        if cached and time.monotonic() - cached[0] < STORAGE_CACHE_SECONDS:
            return cached[1]
    used = folder_bytes(store.account_root(account_id))
    with _SIZES_LOCK:
        _SIZES[account_id] = (time.monotonic(), used)
    return used


def forget_storage(account_id: str | None = None) -> None:
    """Measure again next time: after something is created, added, deleted or finished."""
    with _SIZES_LOCK:
        if account_id is None:
            _SIZES.clear()
        else:
            _SIZES.pop(account_id, None)


def job_finished(account_id: str | None) -> None:
    release_heavy(account_id)
    forget_storage(account_id)


def check_storage(account: dict) -> None:
    """Refuse anything that adds files once the member's episodes use their whole allowance."""
    if not is_member(account):
        return
    cap = int(caps(account)["storage_bytes"])
    if storage_used(account["id"]) >= cap:
        raise LimitError(f"Your episodes use your {cap / 1_000_000_000:g} GB. Delete some to make room.")


# ----- what the Account menu shows -----


def usage(account: dict) -> dict | None:
    """Today's usage for a member; None for the owner."""
    if not is_member(account):
        return None
    cap = caps(account)
    row = _row(_read_usage(), account["id"])
    return {
        "scripts": {"used": row["scripts"], "limit": int(cap["scripts"])},
        "rewrites": {"used": row["rewrites"], "limit": int(cap["rewrites"])},
        "storage": {"used": storage_used(account["id"]), "limit": int(cap["storage_bytes"])},
    }

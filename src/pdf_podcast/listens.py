"""Listening stats for share links: what a link's listeners have played, kept anonymously (spec 006).

One small file per link, listens/<key>.json in the sign-in folder, where <key> is the first 32 hex characters of
sha256(token): the token itself never appears in a file name. Every write holds the folder's one lock (authfiles.dir_lock),
the same lock that creates and stops links, so a report can't bring stats back after their link is gone.

The figures are only counts. Nothing about who listened is stored. `record` holds every counting rule and takes `now` and
`today` as arguments, so the rules can be tested without clocks or a server."""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

from pdf_podcast.authfiles import _read_json, atomic_write, dir_lock

FOLDER = "listens"
THRESHOLD = 10  # seconds that must play before a visit counts as a play
FIRST_REPORT_CAP = 45  # most time one play can add with its first report
SLACK = 5  # seconds a report may add over the real time since the previous one
LENGTH_FACTOR = 3  # one play adds at most this many times the recording's length
SPEED_LIMIT = 2  # playback is at most 2x, so heard can't exceed twice the time listened (plus SLACK)
FINISHED_SHARE = 0.9
WINDOW = 6 * 3600  # a play's reports count for this long after it began
KEEP = 12 * 3600  # open plays older than this are forgotten (expired ones stay until then, so they can't restart)
DAILY_PLAYS = 200

PLAY_FIELDS = {"take", "start", "seen", "listened", "heard", "done"}
FILE_FIELDS = {"v", "plays", "listened", "finished", "last", "day", "day_plays", "open"}


class Damaged(Exception):
    """The stats file exists but can't be read as stats. It is never written over."""


def key(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()[:32]


def path_for(directory: Path, token: str) -> Path:
    return Path(directory) / FOLDER / f"{key(token)}.json"


def _num(value) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and value == value and abs(value) != float("inf")


def _int(value) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value >= 0


def _valid(data) -> bool:
    if not isinstance(data, dict) or set(data) != FILE_FIELDS or not (type(data["v"]) is int and data["v"] == 1):
        return False
    if not (_int(data["plays"]) and _int(data["finished"]) and _int(data["day_plays"]) and _num(data["listened"]) and data["listened"] >= 0):
        return False
    if not (data["last"] is None or isinstance(data["last"], str)) or not (data["day"] is None or isinstance(data["day"], str)):
        return False
    if not isinstance(data["open"], dict):
        return False
    for play, row in data["open"].items():
        if not isinstance(play, str) or not isinstance(row, dict) or set(row) != PLAY_FIELDS:
            return False
        if not (isinstance(row["take"], str) and isinstance(row["done"], bool) and all(_num(row[k]) for k in ("start", "seen", "listened", "heard")) and row["listened"] >= 0 and row["heard"] >= 0):
            return False
    return True


def load(directory: Path, token: str) -> dict | None:
    """The stored figures; None when this link has no file yet; Damaged when the file can't be read as stats."""
    path = path_for(directory, token)
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return None
    except (OSError, UnicodeDecodeError) as exc:
        raise Damaged(str(exc)) from exc
    try:
        data = json.loads(text)
    except (ValueError, RecursionError) as exc:
        raise Damaged("not JSON") from exc
    if not _valid(data):
        raise Damaged("wrong shape")
    return data


def figures(directory: Path, token: str) -> dict:
    """What the Share dialog shows. Zeros when there is no file; raises Damaged when the file is unreadable."""
    data = load(directory, token) or {"plays": 0, "listened": 0, "finished": 0, "last": None}
    return {"plays": data["plays"], "listened": data["listened"], "finished": data["finished"], "last": data["last"]}


def delete(directory: Path, tokens) -> None:
    """Remove these links' stats, damaged or not. The caller holds the folder lock, and has already written shares.json."""
    folder = Path(directory) / FOLDER
    for token in tokens:
        try:
            path_for(directory, token).unlink(missing_ok=True)
        except OSError:
            pass
    try:
        folder.rmdir()  # only when it is empty
    except OSError:
        pass


def _fresh(today: str) -> dict:
    return {"v": 1, "plays": 0, "listened": 0.0, "finished": 0, "last": None, "day": today, "day_plays": 0, "open": {}}


def _still_a_link(directory: Path, token: str) -> bool:
    data = _read_json(Path(directory) / "shares.json")
    links = data.get("links") if isinstance(data, dict) and data.get("v") == 1 else None
    return isinstance(links, dict) and token in links


def record(directory: Path, token: str, take_id: str, duration: float, play: str, listened: float, heard: float, now: float, today: str) -> bool:
    """Count one report. True when it counted something. Everything it does not count (an unknown link, a damaged file,
    a report that breaks a cap) is ignored without a word: the page is never told why."""
    if not duration > 0:
        return False
    with dir_lock(directory):
        if not _still_a_link(directory, token):
            return False
        try:
            data = load(directory, token)
        except Damaged:
            return False
        data = data or _fresh(today)
        opened = data["open"]
        row = opened.get(play)
        if row is not None and (now - row["start"] > WINDOW or row["take"] != take_id):
            return False
        grew = False
        if row is None:
            first = min(listened, FIRST_REPORT_CAP, LENGTH_FACTOR * duration)
            seen_heard = min(heard, duration, SPEED_LIMIT * first + SLACK)
            long_enough = first >= THRESHOLD or (duration < THRESHOLD and first >= duration / 2 - 0.5 and seen_heard >= duration - 0.5)
            if not long_enough:
                return False
            if data["day"] != today:
                data["day"], data["day_plays"] = today, 0
            if data["day_plays"] >= DAILY_PLAYS:
                return False
            data["plays"] += 1
            data["day_plays"] += 1
            data["listened"] += first
            row = opened[play] = {"take": take_id, "start": now, "seen": now, "listened": first, "heard": seen_heard, "done": False}
            grew = True
        else:
            capped = min(listened, row["listened"] + max(0.0, now - row["seen"]) + SLACK, LENGTH_FACTOR * duration)
            more = round(max(row["listened"], capped), 3)  # rounded first, so a sub-millisecond bump is not growth
            heard_now = round(max(row["heard"], min(heard, duration, SPEED_LIMIT * more + SLACK)), 3)
            if more > row["listened"] or heard_now > row["heard"]:
                data["listened"] += more - row["listened"]
                row["listened"], row["heard"], grew = more, heard_now, True
        if grew and not row["done"] and row["heard"] >= FINISHED_SHARE * duration:
            row["done"] = True
            data["finished"] += 1
        if not grew:
            return False
        row["seen"] = now
        data["last"] = datetime.fromtimestamp(now, timezone.utc).isoformat(timespec="seconds")
        data["listened"] = round(data["listened"], 3)
        row["listened"], row["heard"] = round(row["listened"], 3), round(row["heard"], 3)
        data["open"] = {p: r for p, r in opened.items() if now - r["start"] <= KEEP}
        atomic_write(path_for(directory, token), json.dumps(data, separators=(",", ":")))
        return True

"""A recording is published in one step.

A render writes everything under staged names (episode.next.mp3, words.next.json, ...), so nothing a listener
reads changes while it runs. `commit` then moves the staged files over the live ones with a small journal
(commit.json) under the episode's lock, and `settle` finishes the job after a crash. take.json describes the
finished recording; only a commit (or the one-off backfill for older episodes) writes it.
"""

from __future__ import annotations

import hashlib
import json
import os
import secrets
from pathlib import Path

from pdf_podcast import store
from pdf_podcast.store import AccountGone, DamagedFile, episode_dir, episode_lock, episodes_dir, load_meta, update_meta
from pdf_podcast.voices import DEFAULT_GUEST, DEFAULT_HOST

# (staged name, live name), in the order a commit moves them. The take comes last: it names the whole recording.
PAIRS = (
    ("episode.next.wav", "episode.wav"),
    ("episode.next.mp3", "episode.mp3"),
    ("words.next.json", "words.json"),
    ("recorded.next.json", "recorded.json"),
    ("take.next.json", "take.json"),
)
JOURNAL = "commit.json"
_after = None  # tests set this to a function(step) that may raise, to stop a commit part way


def staged(folder: Path) -> dict[str, Path]:
    """Where a render writes: wav, mp3, words, cover (for the ID3 tag only)."""
    return {
        "wav": folder / "episode.next.wav",
        "mp3": folder / "episode.next.mp3",
        "words": folder / "words.next.json",
        "cover": folder / "episode.next.cover.png",
    }


def account_is_gone() -> bool:
    from pdf_podcast.accounts import shared

    return shared().by_id(store.current_account.get()) is None


def _write_json(path: Path, data) -> None:
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(data, separators=(",", ":"), ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, path)


def _read_json(path: Path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _hit(step: str) -> None:
    if _after is not None:
        _after(step)


def _strays(folder: Path) -> None:
    for path in folder.glob("*.next.*"):
        path.unlink(missing_ok=True)


def take_from_meta(meta: dict) -> dict:
    return {
        "v": 1,
        "chapters": meta.get("chapters") or [],
        "cues": meta.get("cues") or [],
        "duration": meta.get("duration") or 0,
        "host_voice": meta.get("host_voice") or DEFAULT_HOST,
        "guest_voice": meta.get("guest_voice") or DEFAULT_GUEST,
        "speed": meta.get("speed") or 1.0,
        "music": bool(meta.get("music")),
    }


def _settle(episode_id: str, folder: Path) -> None:
    """Finish a commit that was cut short. Every step can be done again."""
    journal = folder / JOURNAL
    if not journal.exists():
        return
    data = _read_json(journal)
    moves = data.get("moves") if isinstance(data, dict) else None
    if not isinstance(moves, list) or any(list(pair) not in [list(p) for p in PAIRS] for pair in moves):
        _strays(folder)  # unreadable: keep the old recording
        journal.unlink(missing_ok=True)
        return
    for source, live in moves:
        if (folder / source).exists():
            os.replace(folder / source, folder / live)
    _sync_meta(episode_id, folder)
    journal.unlink(missing_ok=True)


def _sync_meta(episode_id: str, folder: Path) -> None:
    """Bring meta.json in step with take.json."""
    take = _read_json(folder / "take.json")
    if not isinstance(take, dict):
        return
    update_meta(
        episode_id,
        status="done",
        message="Episode is ready.",
        error="",
        progress={},
        chapters=take.get("chapters") or [],
        cues=take.get("cues") or [],
        duration=take.get("duration") or 0,
        host_voice=take.get("host_voice") or DEFAULT_HOST,
        guest_voice=take.get("guest_voice") or DEFAULT_GUEST,
        speed=take.get("speed") or 1.0,
        music=bool(take.get("music")),
    )


def settle(episode_id: str) -> None:
    with episode_lock(episode_id):
        _settle(episode_id, episode_dir(episode_id))


def discard(episode_id: str) -> None:
    """A render was stopped or failed: delete what it staged. The live recording is untouched, and a commit under way is left to settle."""
    with episode_lock(episode_id):
        folder = episode_dir(episode_id)
        if folder.is_dir() and not (folder / JOURNAL).exists():
            _strays(folder)


def commit(episode_id: str, script: dict, take: dict) -> bool:
    """Publish the staged recording. `take` holds chapters, cues, duration and the voices, pace and music it was made with.
    False when the account or the episode is gone: nothing is written, and no folder is made again."""
    with episode_lock(episode_id):
        folder = episode_dir(episode_id)
        if account_is_gone() or not (folder / "meta.json").is_file():
            if folder.is_dir():
                _strays(folder)
            return False
        _settle(episode_id, folder)
        if not (folder / "episode.next.mp3").exists():
            raise RuntimeError("The recording was not written.")
        try:
            _write_json(folder / "recorded.next.json", script)
            _write_json(folder / "take.next.json", {"v": 1, "id": secrets.token_hex(6), **take})
            moves = [[source, live] for source, live in PAIRS if (folder / source).exists()]
            _write_json(folder / JOURNAL, {"v": 1, "moves": moves})
        except FileNotFoundError:  # the folder was removed meanwhile
            return False
        _hit("journal")
        for source, live in moves:
            os.replace(folder / source, folder / live)
            _hit("moved " + live)
        _sync_meta(episode_id, folder)
        _hit("meta")
        (folder / JOURNAL).unlink(missing_ok=True)
        return True


def _stamp(folder: Path) -> str:
    stat = (folder / "episode.mp3").stat()
    return hashlib.sha1(f"{stat.st_mtime_ns}:{stat.st_size}".encode()).hexdigest()[:12]


def _current(episode_id: str, folder: Path) -> dict:
    """The take of the recording on disk. An episode without take.json gets one built from meta.json, with an id that stays the same."""
    take = _read_json(folder / "take.json")
    if isinstance(take, dict) and take.get("id"):
        return take
    return {**take_from_meta(load_meta(episode_id)), "id": _stamp(folder)}


def current_light(episode_id: str) -> tuple[str, float] | None:
    """(take id, duration in seconds) of the recording on disk, or None. Takes no lock: take.json is replaced in one step,
    so this sees the old take or the new one, never half of one. The id is the one `_current` gives (and /transcript shows)."""
    try:
        folder = episode_dir(episode_id)
        take = _read_json(folder / "take.json")
        if not (isinstance(take, dict) and isinstance(take.get("id"), str) and take["id"]):
            take = {**take_from_meta(load_meta(episode_id)), "id": _stamp(folder)}
        duration = take.get("duration")
        number = isinstance(duration, (int, float)) and not isinstance(duration, bool) and duration == duration
        return take["id"], float(duration) if number else 0.0
    except (OSError, ValueError, AccountGone):
        return None


def snapshot(episode_id: str) -> dict | None:
    """The last finished recording as a whole, or None. Opens no audio and measures nothing."""
    from pdf_podcast import timing

    with episode_lock(episode_id):
        folder = episode_dir(episode_id)
        _settle(episode_id, folder)
        if not (folder / "episode.mp3").exists():
            return None
        recorded = store.load_recorded(episode_id) or {"turns": []}
        return {"take": _current(episode_id, folder), "recorded": recorded, "words": timing._cached(folder)}


def open_audio(episode_id: str, take_id: str | None = None):
    """(handle, size) of the MP3 of this take, or None when it is not the current one. The caller closes the handle."""
    with episode_lock(episode_id):
        folder = episode_dir(episode_id)
        _settle(episode_id, folder)
        mp3 = folder / "episode.mp3"
        if not mp3.exists() or (take_id and take_id != _current(episode_id, folder)["id"]):
            return None
        handle = mp3.open("rb")
        return handle, os.fstat(handle.fileno()).st_size


def _folders():
    root = episodes_dir()
    if not root.is_dir():
        return
    for path in sorted(root.iterdir()):
        if path.is_dir() and store.ID_RE.match(path.name):
            yield path


def settle_all() -> int:
    """At start-up, for the current account: finish every commit that a crash cut short, and delete what a render left behind."""
    settled = 0
    for path in _folders():
        with episode_lock(path.name):
            if (path / JOURNAL).exists():
                try:
                    _settle(path.name, path)
                except DamagedFile:
                    continue  # its journal stays; the episode is shown as one that can't be read
                settled += 1
            _strays(path)
    return settled


def backfill() -> int:
    """Write take.json for an older recording that has none (nothing is recording at start-up, so meta.json is the truth)."""
    written = 0
    for path in _folders():
        with episode_lock(path.name):
            if (path / "episode.mp3").exists() and not (path / "take.json").exists() and (path / "meta.json").is_file():
                try:
                    _write_json(path / "take.json", {**take_from_meta(load_meta(path.name)), "id": secrets.token_hex(6)})
                except (FileNotFoundError, AccountGone, DamagedFile):
                    continue
                written += 1
    return written

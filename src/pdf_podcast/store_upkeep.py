"""Looking after episode files: script versions and the passes that run at start-up."""

from __future__ import annotations

import os
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path

from pdf_podcast.store import (
    ID_RE,
    DamagedFile,
    _is_script,
    _read,
    _write,
    episode_dir,
    episode_lock,
    episodes_dir,
    save_script,
    update_meta,
)


def _version_number(path: Path) -> int | None:
    tail = path.stem.partition(".v")[2]
    return int(tail) if tail.isdigit() else None


def archive_script(episode_id: str) -> int | None:
    """Keep the script that is about to be replaced as script.vN.json. Returns N."""
    folder = episode_dir(episode_id)
    current = folder / "script.json"
    if not current.exists():
        return None
    numbers = [n for path in folder.glob("script.v*.json") if (n := _version_number(path)) is not None]
    n = max(numbers, default=0) + 1
    shutil.copyfile(current, folder / f"script.v{n}.json")
    return n


def replace_script(episode_id: str, script: dict) -> None:
    """Put a new script in place of the working one, which is kept. One locked step, so no save lands in between."""
    with episode_lock(episode_id):
        archive_script(episode_id)
        save_script(episode_id, script)


def list_script_versions(episode_id: str) -> list[dict]:
    rows = []
    for path in episode_dir(episode_id).glob("script.v*.json"):
        n = _version_number(path)
        if n is None:
            continue
        try:
            data = _read(path, {})
        except (ValueError, OSError):
            continue
        if not isinstance(data, dict) or not data.get("turns"):
            continue
        words = data.get("words")
        if not isinstance(words, int):
            words = len(" ".join(str(turn.get("text") or "") for turn in data["turns"]).split())
        created = datetime.fromtimestamp(path.stat().st_mtime, timezone.utc).isoformat(timespec="seconds")
        rows.append({"n": n, "title": data.get("title") or "Untitled", "words": words, "created": created})
    rows.sort(key=lambda row: row["n"])
    return rows


def restore_script(episode_id: str, n: int) -> dict:
    path = episode_dir(episode_id) / f"script.v{int(n)}.json"
    try:
        data = _read(path, None) if path.exists() else None
    except (ValueError, OSError):
        data = None
    if not isinstance(data, dict) or not data.get("turns"):
        raise ValueError("That version is not here.")
    replace_script(episode_id, data)
    return data


def backfill_duration() -> list[str]:
    """Fill duration from the MP3 when an older episode never stored one. The file is not rewritten."""
    try:
        from mutagen.mp3 import MP3
    except ImportError:
        return []
    filled: list[str] = []
    root = episodes_dir()
    if not root.exists():
        return []
    for path in root.iterdir():
        if not path.is_dir() or not ID_RE.match(path.name):
            continue
        meta_path = path / "meta.json"
        mp3 = path / "episode.mp3"
        if not meta_path.exists() or not mp3.exists():
            continue
        try:
            meta = _read(meta_path, {})
        except DamagedFile:
            continue
        if meta.get("duration"):
            continue
        try:
            length = float(MP3(mp3).info.length)
        except Exception:
            continue
        if length <= 0:
            continue
        update_meta(path.name, duration=round(length, 2))
        filled.append(path.name)
    return filled


def backfill_is_script() -> None:
    """Check sources saved before scripts were recognised."""
    for path in episodes_dir().glob("*/sources.json"):
        try:
            sources = _read(path, [])
        except DamagedFile as exc:
            _skipped(path.parent, exc)
            continue
        if all("is_script" in source for source in sources):
            continue
        for source in sources:
            source.setdefault("is_script", _is_script(source.get("text") or "", source.get("kind") or ""))
        _write(path, sources)


def _skipped(folder: Path, exc: Exception) -> None:
    print(f"Skipped episode {folder.name}: {exc}", file=sys.stderr, flush=True)


def interrupt_stuck() -> list[str]:
    """Mark episodes that a restart left mid-flight as stopped, so the page is not stuck."""
    touched: list[str] = []
    root = episodes_dir()
    if not root.is_dir():
        return touched
    for path in root.iterdir():
        if not path.is_dir() or not ID_RE.match(path.name):
            continue
        meta_path = path / "meta.json"
        if not meta_path.exists():
            continue
        try:
            meta = _read(meta_path, {})
        except DamagedFile as exc:
            _skipped(path, exc)
            continue
        if meta.get("status") in ("scripting", "rendering"):
            update_meta(
                path.name,
                status="error",
                message="",
                error="The app was restarted while this was working. Press the button again.",
                error_public=True,
            )
            touched.append(path.name)
    return touched


def folder_bytes(folder: Path) -> int:
    """Every byte under a folder, caches included. Links are counted as links, never followed."""
    total = 0
    stack = [Path(folder)]
    while stack:
        try:
            with os.scandir(stack.pop()) as entries:
                for entry in entries:
                    try:
                        if entry.is_dir(follow_symlinks=False):
                            stack.append(Path(entry.path))
                        else:
                            total += entry.stat(follow_symlinks=False).st_size
                    except OSError:
                        continue
        except OSError:
            continue
    return total


def count_episodes(folder: Path) -> int:
    try:
        return sum(1 for path in Path(folder).iterdir() if ID_RE.match(path.name) and (path / "meta.json").is_file())
    except OSError:
        return 0

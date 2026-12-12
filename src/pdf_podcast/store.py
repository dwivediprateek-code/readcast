"""Episode files on disk."""

from __future__ import annotations

import json
import os
import re
import shutil
import uuid
from datetime import datetime, timezone
from pathlib import Path

from pdf_podcast.voices import DEFAULT_GUEST, DEFAULT_HOST

ID_RE = re.compile(r"^[a-f0-9]{32}$")


def project_root() -> Path:
    env = os.environ.get("PDF_PODCAST_HOME")
    if env:
        return Path(env)
    here = Path(__file__).resolve()
    for parent in here.parents:
        if (parent / "pyproject.toml").exists():
            return parent
    return Path.cwd()


def episodes_dir() -> Path:
    path = project_root() / "episodes"
    path.mkdir(parents=True, exist_ok=True)
    return path


def new_id() -> str:
    return uuid.uuid4().hex


def episode_dir(episode_id: str) -> Path:
    if not ID_RE.match(episode_id):
        raise ValueError("Unknown episode.")
    return episodes_dir() / episode_id


def _read(path: Path, default):
    if not path.exists():
        return default
    return json.loads(path.read_text(encoding="utf-8"))


def _write(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)


def save_meta(episode_id: str, meta: dict) -> None:
    _write(episode_dir(episode_id) / "meta.json", meta)


def load_meta(episode_id: str) -> dict:
    path = episode_dir(episode_id) / "meta.json"
    if not path.exists():
        raise ValueError("Unknown episode.")
    return _read(path, {})


def save_extract(episode_id: str, extract: dict) -> None:
    _write(episode_dir(episode_id) / "extract.json", extract)


def load_extract(episode_id: str) -> dict:
    return _read(episode_dir(episode_id) / "extract.json", {})


def save_sources(episode_id: str, sources: list) -> None:
    _write(episode_dir(episode_id) / "sources.json", sources)


def save_cards(episode_id: str, cards: list) -> None:
    _write(episode_dir(episode_id) / "cards.json", cards)


def load_cards(episode_id: str) -> list:
    data = _read(episode_dir(episode_id) / "cards.json", [])
    return data if isinstance(data, list) else []


def _is_script(text: str, kind: str) -> bool:
    """A finished podcast script, as opposed to something to write one from."""
    from pdf_podcast.import_script import read_script

    return kind != "transcript" and read_script(text) is not None


def source_from_extract(extract: dict, filename: str = "", source_id: str = "") -> dict:
    """One stored source. A PDF, a page, and a caption each keep their own text."""
    url = str(extract.get("source") or "")
    warnings = list(extract.get("warnings") or [])
    kind = str(extract.get("kind") or "")
    if kind not in ("pdf", "page", "transcript", "text"):
        if any("caption" in str(warning).lower() or "transcript" in str(warning).lower() for warning in warnings) or "youtu" in url:
            kind = "transcript"
        elif url:
            kind = "page"
        else:
            kind = "pdf"
    return {
        "id": source_id or uuid.uuid4().hex[:12],
        "kind": kind,
        "title": extract.get("title") or filename or "Untitled",
        "author": extract.get("author") or "",
        "filename": filename,
        "source": url or filename,
        "text": extract.get("text") or "",
        "word_count": extract.get("word_count") or 0,
        "labels": list(extract.get("labels") or []),
        "warnings": warnings,
        "included": True,
        "is_script": _is_script(extract.get("text") or "", kind),
        "pages": extract.get("pages") or "",
    }


def load_sources(episode_id: str) -> list[dict]:
    """Sources for this episode. An older episode has only extract.json."""
    path = episode_dir(episode_id) / "sources.json"
    if path.exists():
        data = _read(path, [])
        return data if isinstance(data, list) else []
    extract = load_extract(episode_id)
    if not (extract.get("text") or extract.get("title")):
        return []
    filename = ""
    meta_path = episode_dir(episode_id) / "meta.json"
    if meta_path.exists():
        filename = str(_read(meta_path, {}).get("filename") or "")
    return [source_from_extract(extract, filename, source_id=episode_id[:12])]


def ensure_sources(episode_id: str) -> list[dict]:
    path = episode_dir(episode_id) / "sources.json"
    if path.exists():
        data = _read(path, [])
        return data if isinstance(data, list) else []
    sources = load_sources(episode_id)
    if sources:
        save_sources(episode_id, sources)
    return sources


def save_script(episode_id: str, script: dict) -> None:
    """Save the working script. The words in an existing recording are kept beside it."""
    folder = episode_dir(episode_id)
    if (folder / "episode.mp3").exists() and not (folder / "recorded.json").exists():
        previous = load_script(episode_id)
        if previous:
            save_recorded(episode_id, previous)
    _write(folder / "script.json", script)


def save_recorded(episode_id: str, script: dict) -> None:
    """The script as it was spoken in episode.mp3."""
    _write(episode_dir(episode_id) / "recorded.json", script)


def load_recorded(episode_id: str) -> dict | None:
    """What the MP3 says. Without a snapshot, the script has not changed since it was recorded."""
    data = _read(episode_dir(episode_id) / "recorded.json", None)
    return data if isinstance(data, dict) else load_script(episode_id)


def _spoken(script: dict | None) -> list[tuple]:
    """Saving tidies a line, so compare lines as they would be spoken."""
    from pdf_podcast.script import clean_spoken

    return [(turn.get("speaker"), clean_spoken(str(turn.get("text") or ""))) for turn in (script or {}).get("turns") or []]


def episode_shape(script: dict | None) -> list[list]:
    """Speaker, length, and section number of each turn: enough to draw the episode."""
    shape: list[list] = []
    section = -1
    last = None
    for turn in (script or {}).get("turns") or []:
        if turn.get("section") != last:
            last = turn.get("section")
            section += 1
        shape.append(["g" if turn.get("speaker") == "guest" else "h", len(str(turn.get("text") or "")), section])
    return shape


def load_script(episode_id: str) -> dict | None:
    path = episode_dir(episode_id) / "script.json"
    if not path.exists():
        return None
    return _read(path, None)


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


def list_script_versions(episode_id: str) -> list[dict]:
    rows = []
    for path in episode_dir(episode_id).glob("script.v*.json"):
        n = _version_number(path)
        if n is None:
            continue
        try:
            data = _read(path, {})
        except (json.JSONDecodeError, OSError):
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
    except (json.JSONDecodeError, OSError):
        data = None
    if not isinstance(data, dict) or not data.get("turns"):
        raise ValueError("That version is not here.")
    archive_script(episode_id)
    save_script(episode_id, data)
    return data


def list_episodes() -> list[dict]:
    rows = []
    for path in episodes_dir().iterdir():
        if not path.is_dir() or not ID_RE.match(path.name):
            continue
        meta_path = path / "meta.json"
        if not meta_path.exists():
            continue
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        sources_path = path / "sources.json"
        source_count = 0
        if sources_path.exists():
            loaded = _read(sources_path, [])
            if isinstance(loaded, list):
                source_count = len(loaded)
        elif (path / "extract.json").exists():
            source_count = 1
        audio = path / "episode.mp3"
        spoken = load_recorded(path.name) if audio.exists() else load_script(path.name)
        rows.append(
            {
                "id": meta.get("id") or path.name,
                "filename": meta.get("filename") or "",
                "title": meta.get("title") or meta.get("filename") or "Untitled",
                "status": meta.get("status") or "",
                "created": meta.get("created") or "",
                "duration": meta.get("duration") or 0,
                "source_count": source_count,
                "audio": audio.exists(),
                "audio_version": int(audio.stat().st_mtime) if audio.exists() else 0,
                "progress": meta.get("progress") or None,
                "dek": (spoken or {}).get("dek") or "",
                "shape": episode_shape(spoken),
            }
        )
    rows.sort(key=lambda row: row["created"], reverse=True)
    return rows


def delete_episode(episode_id: str) -> None:
    folder = episode_dir(episode_id)
    if not folder.exists():
        raise ValueError("Unknown episode.")
    shutil.rmtree(folder)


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
        meta = _read(meta_path, {})
        if not isinstance(meta, dict) or meta.get("duration"):
            continue
        try:
            length = float(MP3(mp3).info.length)
        except Exception:
            continue
        if length <= 0:
            continue
        meta["duration"] = round(length, 2)
        save_meta(path.name, meta)
        filled.append(path.name)
    return filled


def backfill_is_script() -> None:
    """Check sources saved before scripts were recognised."""
    for path in episodes_dir().glob("*/sources.json"):
        sources = _read(path, [])
        if not isinstance(sources, list) or all("is_script" in source for source in sources):
            continue
        for source in sources:
            source.setdefault("is_script", _is_script(source.get("text") or "", source.get("kind") or ""))
        _write(path, sources)


def interrupt_stuck() -> list[str]:
    """Mark episodes that a restart left mid-flight as stopped, so the page is not stuck."""
    touched: list[str] = []
    root = episodes_dir()
    for path in root.iterdir():
        if not path.is_dir() or not ID_RE.match(path.name):
            continue
        meta_path = path / "meta.json"
        if not meta_path.exists():
            continue
        meta = _read(meta_path, {})
        if meta.get("status") in ("scripting", "rendering"):
            meta["status"] = "error"
            meta["message"] = ""
            meta["error"] = "The app was restarted while this was working. Press the button again."
            save_meta(path.name, meta)
            touched.append(path.name)
    return touched


def _public_source(source: dict) -> dict:
    return {
        "id": source.get("id") or "",
        "kind": source.get("kind") or "",
        "title": source.get("title") or "",
        "author": source.get("author") or "",
        "source": source.get("source") or "",
        "word_count": source.get("word_count") or 0,
        "labels": source.get("labels") or [],
        "warnings": source.get("warnings") or [],
        "included": bool(source.get("included", True)),
        "is_script": bool(source.get("is_script")),
        "pages": source.get("pages") or "",
        "preview": (source.get("text") or "")[:400],
    }


def public_view(episode_id: str) -> dict:
    meta = load_meta(episode_id)
    extract = load_extract(episode_id)
    sources = load_sources(episode_id)
    included = [source for source in sources if source.get("included", True)]
    script = load_script(episode_id)
    cards = load_cards(episode_id)
    first = included[0] if included else (sources[0] if sources else extract)
    warnings = []
    labels = []
    for source in included:
        warnings.extend(source.get("warnings") or [])
        labels.extend(source.get("labels") or [])
    mp3 = episode_dir(episode_id) / "episode.mp3"
    audio = mp3.exists()
    recorded = load_recorded(episode_id) if audio else None
    return {
        "id": episode_id,
        "filename": meta.get("filename") or "",
        "created": meta.get("created") or "",
        "title": (script or {}).get("title") or (first or {}).get("title") or meta.get("filename") or "",
        "author": (first or {}).get("author") or extract.get("author") or "",
        "pages": (first or {}).get("pages") or extract.get("pages") or "",
        "word_count": sum(int(source.get("word_count") or 0) for source in included),
        "labels": list(dict.fromkeys(labels)),
        "warnings": warnings,
        "preview": ((first or {}).get("text") or extract.get("text") or "")[:1200],
        "status": meta.get("status") or "ready",
        "message": meta.get("message") or "",
        "error": meta.get("error") or "",
        "model": meta.get("model") or "opencode-go/glm-5.3-flash",
        "mode": meta.get("mode") or "solo",
        "job": meta.get("job") or "deep",
        "focus": meta.get("focus") or "",
        "minutes": meta.get("minutes") or 14,
        "host_voice": meta.get("host_voice") or DEFAULT_HOST,
        "guest_voice": meta.get("guest_voice") or DEFAULT_GUEST,
        "speed": meta.get("speed") or 1.0,
        "music": bool(meta.get("music")),
        "duration": meta.get("duration") or 0,
        "progress": meta.get("progress") or None,
        "chapters": meta.get("chapters") or [],
        "cues": meta.get("cues") or [],
        "source": (first or {}).get("source") or extract.get("source") or "",
        "sources": [_public_source(source) for source in sources],
        "cards": cards,
        "debate_ready": any(str(card.get("disagreement") or "").strip() for card in cards),
        "script": script,
        "recorded": recorded,
        "stale": audio and _spoken(recorded) != _spoken(script),
        "audio": audio,
        "audio_version": int(mp3.stat().st_mtime) if audio else 0,
    }

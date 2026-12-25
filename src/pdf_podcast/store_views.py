"""What the app and the feed see of an episode: the library rows and the full public view."""

from __future__ import annotations

import sys
from datetime import datetime, timezone
from pathlib import Path

from pdf_podcast.store import (
    ID_RE,
    DamagedFile,
    current_account,
    _read,
    _spoken,
    cast_mode,
    episode_dir,
    episode_shape,
    episodes_dir,
    load_cards,
    load_extract,
    load_meta,
    load_recorded,
    load_script,
    load_script_version,
    load_sources,
)
from pdf_podcast import errors
from pdf_podcast.topics import source_key
from pdf_podcast.shares import shared_ids
from pdf_podcast.voices import DEFAULT_GUEST, DEFAULT_HOST


def list_episodes() -> list[dict]:
    rows = []
    root = episodes_dir()
    shared = shared_ids(current_account.get())
    for path in root.iterdir() if root.is_dir() else ():
        if not path.is_dir() or not ID_RE.match(path.name) or not (path / "meta.json").exists():
            continue
        try:
            rows.append(_row(path, path.name in shared))
        except DamagedFile as exc:  # the rest of the shelf still shows, and this one can be seen and deleted
            print(f"Episode {path.name}: {exc}", file=sys.stderr, flush=True)
            rows.append(_damaged_row(path))
        except (FileNotFoundError, ValueError):  # deleted while we were looking
            continue
    rows.sort(key=lambda row: row["created"], reverse=True)
    return rows


def _row(path: Path, shared: bool) -> dict:
    meta = load_meta(path.name)
    source_count = 0
    if (path / "sources.json").exists():
        source_count = len(_read(path / "sources.json", []))
    elif (path / "extract.json").exists():
        source_count = 1
    audio = path / "episode.mp3"
    spoken = load_recorded(path.name) if audio.exists() else load_script(path.name)
    return {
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
        "work": _work(meta),
        "dek": (spoken or {}).get("dek") or "",
        "shape": episode_shape(spoken),
        "shared": shared,
    }


def _damaged_row(path: Path) -> dict:
    made = datetime.fromtimestamp(path.stat().st_mtime, timezone.utc).isoformat(timespec="seconds")
    return {
        "id": path.name, "filename": "", "title": "An episode that can't be read", "status": "error", "created": made,
        "duration": 0, "source_count": 0, "audio": False, "audio_version": 0, "progress": None, "work": "", "dek": "",
        "shape": [], "shared": False,
    }


def _work(meta: dict) -> str:
    """What the current job is, when it is not a script or a recording ("topics"). Only while it runs."""
    return meta.get("work") or "" if meta.get("status") == "scripting" else ""


def _public_topics(meta: dict, sources: list[dict]) -> dict | None:
    """The suggested topics, only while they still describe the sources that are ticked."""
    found = meta.get("topics")
    if not isinstance(found, dict) or found.get("key") != source_key(sources):
        return None
    titles = {source.get("id"): source.get("title") or "Untitled" for source in sources}
    items = [{**item, "source_titles": [titles[i] for i in item.get("sources") or [] if i in titles]} for item in found.get("items") or []]
    return {"items": items, "angles": list(found.get("angles") or [])}


def _public_source(source: dict, member: bool = False) -> dict:
    warnings = source.get("warnings") or []
    return {
        "id": source.get("id") or "",
        "kind": source.get("kind") or "",
        "title": source.get("title") or "",
        "author": source.get("author") or "",
        "source": source.get("source") or "",
        "word_count": source.get("word_count") or 0,
        "labels": source.get("labels") or [],
        "warnings": errors.for_member(warnings) if member else warnings,
        "included": bool(source.get("included", True)),
        "is_script": bool(source.get("is_script")),
        "pages": source.get("pages") or "",
        "preview": (source.get("text") or "")[:400],
    }


def public_view(episode_id: str, member: bool | None = None) -> dict:
    """The whole episode for the app. A member (found from the account in scope unless said) sees no raw tool or provider text."""
    member = errors.is_member() if member is None else member
    meta = load_meta(episode_id)
    extract = load_extract(episode_id)
    sources = load_sources(episode_id)
    included = [source for source in sources if source.get("included", True)]
    script, version = load_script_version(episode_id)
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
        "warnings": errors.for_member(warnings) if member else warnings,
        "preview": ((first or {}).get("text") or extract.get("text") or "")[:1200],
        "status": meta.get("status") or "ready",
        "message": meta.get("message") or "",
        "error": errors.GENERIC if member and meta.get("error") and meta.get("error_public") is not True else meta.get("error") or "",
        "model": meta.get("model") or "opencode-go/glm-5.3-flash",
        "mode": cast_mode(script) if script else meta.get("mode") or "solo",
        "job": meta.get("job") or "deep",
        "focus": meta.get("focus") or "",
        "minutes": meta.get("minutes") or 14,
        "host_voice": meta.get("host_voice") or DEFAULT_HOST,
        "guest_voice": meta.get("guest_voice") or DEFAULT_GUEST,
        "speed": meta.get("speed") or 1.0,
        "music": bool(meta.get("music")),
        "duration": meta.get("duration") or 0,
        "progress": meta.get("progress") or None,
        "work": _work(meta),
        "topics": _public_topics(meta, sources),
        "chapters": meta.get("chapters") or [],
        "cues": meta.get("cues") or [],
        "source": (first or {}).get("source") or extract.get("source") or "",
        "sources": [_public_source(source, member) for source in sources],
        "cards": cards,
        "debate_ready": any(str(card.get("disagreement") or "").strip() for card in cards),
        "script": script,
        "script_version": version,  # beside the script, never inside it
        "recorded": recorded,
        "stale": audio and _spoken(recorded) != _spoken(script),
        "audio": audio,
        "audio_version": int(mp3.stat().st_mtime) if audio else 0,
        "shared": episode_id in shared_ids(current_account.get()),
    }

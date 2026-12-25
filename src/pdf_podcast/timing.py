"""When each word of a recording is spoken, for reading along.

A new recording stores its times as it is made. An older one is measured once, from the
same durations the voice model used, and kept only if it agrees with the audio on disk.
"""

from __future__ import annotations

import json
import re
import threading
from difflib import SequenceMatcher
from pathlib import Path

import soundfile as sf

from pdf_podcast.mix import gap_seconds
from pdf_podcast.speak import measure, spoken_tokens, word_times
from pdf_podcast.store import ID_RE, AccountGone, episode_dir, episode_lock, episodes_dir, load_meta, load_recorded

_LOCK = threading.Lock()
# How turns were spaced before the cues were stored: (between turns, between sections).
_LAYOUTS = ((0.45, 0.7), (0.45, 0.45), (0.45, 1.0))


def save_words(folder: Path, cues: list[dict], turns: list[list], name: str = "words.json", wav: Path | None = None) -> None:
    """cues place each turn in the episode; turns hold [start, end] per word, from the turn's own start.
    A render saves under a staged name and stamps the words with the staged WAV, which the commit then renames."""
    rows = []
    for cue, words in zip(cues, turns):
        start = float(cue["start"])
        rows.append({"start": round(start, 3), "end": round(float(cue["end"]), 3), "words": [[round(start + a, 3), round(start + b, 3)] for a, b in words]})
    path = folder / name
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps({"audio": _stamp(folder, wav), "turns": rows}, separators=(",", ":")), encoding="utf-8")
    tmp.replace(path)


def _stamp(folder: Path, wav: Path | None = None) -> int:
    """Changes with every recording. The WAV is used because tagging rewrites the MP3."""
    wav = wav or folder / "episode.wav"
    return (wav if wav.exists() else folder / "episode.mp3").stat().st_mtime_ns


def _place(turns: list[dict], lengths: list[float], cues: list[dict], total: float) -> list[dict] | None:
    """Where each turn starts and ends, or None when the measured lengths do not fit this recording."""
    if len(cues) == len(turns):
        fits = all(abs((float(cue["end"]) - float(cue["start"])) - length) < 0.02 for cue, length in zip(cues, lengths))
        return cues if fits else None
    for spacing in (*_LAYOUTS, None):
        at = 0.0
        placed = []
        previous = None
        for turn, length in zip(turns, lengths):
            section = turn.get("section") or "body"
            if previous is not None:
                at += gap_seconds(previous, section) if spacing is None else spacing[section != previous]
            placed.append({"start": at, "end": at + length})
            at += length
            previous = section
        if abs(at - total) < 0.25:
            return placed
    return None


def _listen(folder: Path, turns: list[dict]) -> tuple[list[dict], list[list]] | None:
    """Time a recording by hearing it, for one made before today's voice settings."""
    from faster_whisper import WhisperModel

    from pdf_podcast.youtube import whisper_model

    model = WhisperModel(whisper_model(), device="cpu", compute_type="int8")
    segments, info = model.transcribe(str(folder / "episode.mp3"), language="en", word_timestamps=True)
    heard = [[word.word.strip(), word.start, word.end] for segment in segments for word in segment.words or []]
    written = [spoken_tokens(turn["text"]) for turn in turns]
    everything = [word for words in written for word in words]
    plain = [[re.sub(r"\W", "", word).lower() for word in words] for words in (everything, [row[0] for row in heard])]
    if not everything or SequenceMatcher(None, *plain, autojunk=False).ratio() < 0.8:
        return None
    times = word_times(" ".join(everything), heard, info.duration)
    cues = []
    out = []
    at = 0
    for words in written:
        mine = times[at : at + len(words)]
        at += len(words)
        start = mine[0][0] if mine else (cues[-1]["end"] if cues else 0.0)
        cues.append({"start": start, "end": mine[-1][1] if mine else start})
        out.append([[a - start, b - start] for a, b in mine])
    return cues, out


def _cached(folder: Path) -> dict | None:
    path = folder / "words.json"
    if not path.exists():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except ValueError:  # cut short: measured again
        return None
    return {"turns": data["turns"]} if data.get("audio") == _stamp(folder) else None


def load_words(episode_id: str) -> dict:
    """{"turns": [...]} for the current recording. Empty when it cannot be timed truthfully."""
    folder = episode_dir(episode_id)
    if not (folder / "episode.mp3").exists():
        return {"turns": []}
    ready = _cached(folder)
    if ready is not None:
        return ready
    with _LOCK:
        ready = _cached(folder)
        meta = load_meta(episode_id)
        if ready is not None or meta.get("status") == "rendering":
            return ready or {"turns": []}
        stamp = _stamp(folder)
        try:
            take = json.loads((folder / "take.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            take = {}
        voices = {key: take.get(key) or meta.get(key) for key in ("host_voice", "guest_voice")}
        pace = float(take.get("speed") or meta.get("speed") or 1.0)
        turns = (load_recorded(episode_id) or {}).get("turns") or []
        measured = [measure(turn["text"], voices["guest_voice" if turn["speaker"] == "guest" else "host_voice"], pace) for turn in turns]
        wav = folder / "episode.wav"
        total = sf.info(str(wav)).duration if wav.exists() else float(take.get("duration") or meta.get("duration") or 0)
        cues = _place(turns, [length for length, _ in measured], take.get("cues") or meta.get("cues") or [], total)
        words = [row for _, row in measured]
        if cues is None:
            cues, words = _listen(folder, turns) or ([], [])
        with episode_lock(episode_id):
            if stamp != _stamp(folder):
                return {"turns": []}  # recorded again while this was measuring
            save_words(folder, cues, words)
    return _cached(folder) or {"turns": []}


def time_everything() -> None:
    """Measure older recordings in the background, so opening one is instant. Runs for the current account."""
    root = episodes_dir()
    if not root.is_dir():
        return
    for path in sorted(root.iterdir(), reverse=True):
        if not ID_RE.match(path.name):
            continue
        try:
            load_words(path.name)
        except AccountGone:
            return  # the account was removed meanwhile
        except Exception as exc:
            print(f"Could not time {path.name}: {exc}", flush=True)

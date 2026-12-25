"""Stitch turn audio into one MP3."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
from pathlib import Path

import numpy as np
import soundfile as sf

from pdf_podcast.music import arrange
from pdf_podcast.speak import SAMPLE_RATE, measure, silence, synthesize_timed
from pdf_podcast.store import ensure_dir, ensure_parent


def gap_seconds(previous: str | None, current: str) -> float:
    """Spoken pause that used to sit before a turn. The tune now marks a section change instead."""
    if not previous:
        return 0.0
    if current != previous and current in ("essay", "close"):
        return 1.6
    if current == "headline" or current != previous:
        return 1.0
    return 0.45


def _turn_key(text: str, voice: str, speed: float) -> str:
    raw = f"{SAMPLE_RATE}\x00{voice}\x00{float(speed):.3f}\x00{text}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:20]


def _keep(path: Path, write) -> None:
    """Write a cache file whole or not at all, so a crash never leaves half of one."""
    tmp = path.with_name(path.name + ".tmp")
    with tmp.open("wb") as out:
        write(out)
    os.replace(tmp, path)


def _cached(path: Path, load):
    """What an earlier recording kept, or None when there is nothing or it can't be read."""
    try:
        with path.open("rb") as kept:
            return load(kept)
    except (OSError, ValueError, EOFError):
        return None


def render_episode(
    script: dict,
    host_voice: str,
    guest_voice: str,
    speed: float,
    wav_path: Path,
    mp3_path: Path,
    on_turn=None,
    music: bool = False,
    on_words=None,
) -> list[dict]:
    """Speak each turn and join them dry. A turn already spoken with the same text,
    voice, and pace is reused from the episode's turns/ cache, so a small edit
    re-records in seconds. Returns chapter marks. on_words receives [start, end] for
    every word of every turn, counted from the start of its turn."""
    cache_dir = wav_path.parent / "turns"
    ensure_dir(cache_dir)
    segments: list[tuple[str, np.ndarray]] = []
    used: set[str] = set()
    words: list[list] = []
    turns = script["turns"]
    for index, turn in enumerate(turns):
        if on_turn is not None:
            on_turn(index + 1, len(turns))
        voice = host_voice if turn["speaker"] == "host" else guest_voice
        key = _turn_key(turn["text"], voice, speed)
        used.add(key)
        cached = cache_dir / (key + ".npy")
        timed = cache_dir / (key + ".json")
        audio, times = _cached(cached, np.load), _cached(timed, json.load)
        if audio is None:
            audio, times = synthesize_timed(turn["text"], voice, speed)
            _keep(cached, lambda out: np.save(out, audio))
            _keep(timed, lambda out: out.write(json.dumps(times).encode()))
        elif times is None:
            times = measure(turn["text"], voice, speed)[1]
            _keep(timed, lambda out: out.write(json.dumps(times).encode()))
        words.append(times)
        segments.append((turn.get("section") or "", audio))
    audio, chapters = arrange(segments, music=music) if segments else (silence(0.2), [])
    ensure_parent(wav_path)
    sf.write(str(wav_path), audio, SAMPLE_RATE)
    _to_mp3(wav_path, mp3_path, script.get("title") or "Podcast", script.get("author") or "")
    for path in cache_dir.iterdir():
        if path.stem not in used:
            path.unlink()
    if on_words is not None:
        on_words([cue for chapter in chapters for cue in chapter["turns"]], words)
    return chapters


def _tag(value: str) -> str:
    return " ".join(value.replace('"', "'").split())[:180]


def _to_mp3(wav_path: Path, mp3_path: Path, title: str, artist: str) -> None:
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise RuntimeError("ffmpeg is not installed, so the episode stayed a WAV.")
    cmd = [
        ffmpeg,
        "-y",
        "-i",
        str(wav_path),
        "-af",
        "loudnorm=I=-16:TP=-1.5:LRA=11",
        "-codec:a",
        "libmp3lame",
        "-b:a",
        "128k",
        "-metadata",
        f"title={_tag(title)}",
        "-metadata",
        f"artist={_tag(artist) or 'Readcast'}",
        "-metadata",
        "album=Readcast",
        str(mp3_path),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if proc.returncode != 0 or not mp3_path.exists():
        detail = (proc.stderr or "").strip().splitlines()
        tail = detail[-1] if detail else "ffmpeg failed"
        raise RuntimeError(tail)

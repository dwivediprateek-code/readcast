"""Kokoro speech. The weights download on first use and then stay on disk."""

from __future__ import annotations

import os
import re
from pathlib import Path

import numpy as np

from pdf_podcast.voices import get_voice

SAMPLE_RATE = 24_000
_PIPELINES: dict[str, object] = {}


def _ensure_espeak() -> None:
    local_bin = Path.home() / ".local" / "bin"
    binary = local_bin / "espeak-ng"
    if binary.exists():
        os.environ["PATH"] = str(local_bin) + os.pathsep + os.environ.get("PATH", "")


def _pipeline(lang: str):
    if lang not in _PIPELINES:
        _ensure_espeak()
        from kokoro import KPipeline

        try:
            _PIPELINES[lang] = KPipeline(lang_code=lang, repo_id="hexgrad/Kokoro-82M", device="cpu")
        except TypeError:
            _PIPELINES[lang] = KPipeline(lang_code=lang, repo_id="hexgrad/Kokoro-82M")
    return _PIPELINES[lang]


def speech_chunks(text: str, limit: int = 80) -> list[str]:
    """Bundle sentences toward Kokoro's comfortable length."""
    pieces = [part.strip() for part in re.split(r"(?<=[.!?])\s+", text.strip()) if part.strip()]
    if not pieces:
        return []
    groups: list[str] = []
    buf: list[str] = []
    words = 0
    for piece in pieces:
        count = len(piece.split())
        if buf and words + count > limit:
            groups.append(" ".join(buf))
            buf = [piece]
            words = count
        else:
            buf.append(piece)
            words += count
    if buf:
        groups.append(" ".join(buf))
    return groups


def _as_audio(chunk) -> np.ndarray:
    if hasattr(chunk, "detach"):
        chunk = chunk.detach().cpu().numpy()
    audio = np.asarray(chunk, dtype=np.float32).reshape(-1)
    return audio


_PRONOUNCE = (
    (re.compile(r"\bML[-\s]?KEM\b", re.I), "em ell kem"),
    (re.compile(r"\bML[-\s]?DSA\b", re.I), "em ell dee ess A"),
    (re.compile(r"\b(\d+)\.0\b"), r"\1 point oh"),
)


def pronounce(text: str) -> str:
    """Rewrite the few tokens Kokoro mangles. The script itself stays readable."""
    text = re.sub(r"\[[^\]]*\]", " ", text)
    for pattern, repl in _PRONOUNCE:
        text = pattern.sub(repl, text)
    return re.sub(r"\s+", " ", text).strip()


def synthesize(text: str, voice_id: str, speed: float = 1.0) -> np.ndarray:
    voice = get_voice(voice_id)
    speed = min(1.3, max(0.8, float(speed)))
    pipeline = _pipeline(voice["lang"])
    pieces = []
    gap = np.zeros(int(SAMPLE_RATE * 0.12), dtype=np.float32)
    for chunk in speech_chunks(pronounce(text)):
        produced = False
        for _graphemes, _phonemes, audio in pipeline(chunk, voice=voice_id, speed=speed):
            pieces.append(_as_audio(audio))
            produced = True
        if produced:
            pieces.append(gap)
    if not pieces:
        return np.zeros(int(SAMPLE_RATE * 0.2), dtype=np.float32)
    return np.concatenate(pieces)


def silence(seconds: float) -> np.ndarray:
    return np.zeros(int(SAMPLE_RATE * seconds), dtype=np.float32)

"""Show cues. The opt-in package is three recorded sounds. The generated tune remains for the old demos."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

import numpy as np
import soundfile as sf

SR = 24_000
BPM = 124
BEAT = 60.0 / BPM

# (bar, beat, duration in beats, MIDI note)
_MEL = [
    (0, 0, 0.5, 67), (0, 0.5, 0.5, 71), (0, 1, 0.5, 74), (0, 1.5, 0.5, 76),
    (0, 2, 1, 74), (0, 3, 0.5, 71), (0, 3.5, 0.5, 67),
    (1, 0, 0.5, 72), (1, 0.5, 0.5, 74), (1, 1, 1, 76), (1, 2, 0.5, 74), (1, 2.5, 0.5, 72), (1, 3, 1, 71),
    (2, 0, 0.5, 74), (2, 0.5, 0.5, 76), (2, 1, 0.5, 78), (2, 1.5, 0.5, 76), (2, 2, 1, 74), (2, 3, 1, 71),
    (3, 0, 0.5, 69), (3, 0.5, 0.5, 71), (3, 1, 1, 67), (3, 2, 2, 67),
]
_BASS = [
    (0, 0, 2, 43), (0, 2, 2, 38),
    (1, 0, 2, 36), (1, 2, 2, 43),
    (2, 0, 2, 38), (2, 2, 2, 45),
    (3, 0, 4, 43),
]
_LABELS = {"open": "Open", "headline": "Headlines", "essay": "Essay", "close": "Close"}


def _lowpass(x, coeff=0.08):
    y = np.empty(len(x), dtype=np.float32)
    acc = 0.0
    for i, sample in enumerate(x):
        acc += coeff * (float(sample) - acc)
        y[i] = acc
    return y


def _highpass(x, coeff=0.25):
    return np.asarray(x, dtype=np.float32) - _lowpass(np.asarray(x, dtype=np.float32), coeff)


def _norm(x, peak):
    x = np.asarray(x, dtype=np.float32)
    return x * (peak / (float(np.max(np.abs(x))) + 1e-6))


def _tone(note, dur, gain, bright=True):
    freq = 440.0 * (2.0 ** ((note - 69) / 12.0))
    n = max(1, int(dur * SR))
    t = np.arange(n) / SR
    sig = np.sin(2 * np.pi * freq * t)
    if bright:
        sig = sig + 0.22 * np.sin(2 * np.pi * freq * 2 * t) + 0.06 * np.sin(2 * np.pi * freq * 3 * t)
    else:
        sig = sig + 0.35 * np.sin(2 * np.pi * freq * 2 * t)
    decay = (2.6 if bright else 1.3) / max(dur, 0.18)
    env = np.exp(-decay * t).astype(np.float32)
    attack = min(len(env), max(1, int((0.006 if bright else 0.02) * SR)))
    env[:attack] *= np.linspace(0, 1, attack)
    return _norm(sig.astype(np.float32) * env, gain)


def _chord(root, dur, gain=0.055):
    n = max(1, int(dur * SR))
    y = np.zeros(n, np.float32)
    for step, amp in ((0, 1.0), (4, 0.7), (7, 0.55)):
        y += amp * _tone(root + step, dur, 1.0, bright=False)
    return _norm(_lowpass(y, 0.12), gain)


def _hat():
    n = int(0.028 * SR)
    noise = _highpass(np.random.default_rng(3).normal(0, 1, n).astype(np.float32), 0.55)
    noise *= np.exp(-np.linspace(0, 9, n)).astype(np.float32)
    return _norm(noise, 0.045)


def _kick():
    n = int(0.09 * SR)
    frac = np.linspace(0, 1, n, dtype=np.float32)
    f = 150 * (55 / 150) ** frac
    phase = np.cumsum(f) / SR * 2 * np.pi
    return _norm((np.sin(phase) * np.exp(-10 * frac)).astype(np.float32), 0.12)


def _place(buf, sound, at):
    i = int(max(0, at) * SR)
    end = min(len(buf), i + len(sound))
    if i < end:
        buf[i:end] += sound[: end - i]


def _play(buf, events, kind):
    for bar, when, dur, note in events:
        at = (bar * 4 + when) * BEAT
        if kind == "mel":
            _place(buf, _tone(note, dur * BEAT * 0.92, 0.5), at)
        else:
            _place(buf, _tone(note, dur * BEAT * 0.95, 0.26, bright=False), at)


def _drums(buf, bars):
    for bar in range(bars):
        for step in range(8):
            at = (bar * 4 + step * 0.5) * BEAT
            if step % 4 == 0:
                _place(buf, _kick(), at)
            elif step % 2 == 1:
                _place(buf, _hat(), at)


def _slice(events, start, end):
    return [(bar - start, when, dur, note) for bar, when, dur, note in events if start <= bar < end]


def phrase(start_bar: int, end_bar: int) -> np.ndarray:
    """A slice of the tune, with the beat. Bars are numbered from the start of the tune."""
    bars = max(1, end_bar - start_bar)
    buf = np.zeros(int(bars * 4 * BEAT * SR) + 8, np.float32)
    _play(buf, _slice(_MEL, start_bar, end_bar), "mel")
    _play(buf, _slice(_BASS, start_bar, end_bar), "bass")
    _drums(buf, bars)
    return buf


def bed(n: int) -> np.ndarray:
    """Chords and a quiet bass under speech. The melody stays out of the way."""
    y = np.zeros(n, np.float32)
    step = int(1.6 * SR)
    t = 0
    while t < n:
        chord = _chord(55, min(0.9, (n - t) / SR))
        end = min(n, t + len(chord))
        y[t:end] += chord[: end - t]
        t += step
    bass = _tone(43, 0.35, 0.1, bright=False)
    bar = int(4 * BEAT * SR)
    i = 0
    while i < n:
        end = min(n, i + len(bass))
        y[i:end] += bass[: end - i]
        i += bar
    return y


# Breaths measured on the reference episode: a short gap inside a section,
# and a slightly longer one when the section changes. No music in either.
_TURN_GAP = 0.45
_SECTION_GAP = 0.7


@lru_cache(maxsize=4)
def _cue(name: str) -> np.ndarray:
    """A recorded cue at 24 kHz, already trimmed and leveled. It is never mixed into the voice."""
    path = Path(__file__).resolve().parent / "cues" / f"{name}.flac"
    audio, rate = sf.read(path, always_2d=False)
    if rate != SR:
        raise ValueError(f"{name} is {rate} Hz, and the mix is {SR} Hz.")
    return np.asarray(audio, dtype=np.float32).reshape(-1)


def _mark(samples: int) -> float:
    """Seconds that seek onto this sample. int(seconds * SR) is the sample index."""
    seconds = samples / SR
    if int(seconds * SR) != samples:
        seconds = (samples + 0.5) / SR
    return seconds


def arrange(segments: list[tuple[str, np.ndarray]], music: bool = False) -> tuple[np.ndarray, list[dict]]:
    """Dry voice, in mono. music adds a marimba open, a whoosh between sections, and a marimba close."""
    groups: list[tuple[str, list[np.ndarray]]] = []
    for section, audio in segments:
        voice = np.asarray(audio, dtype=np.float32).reshape(-1)
        if groups and groups[-1][0] == section:
            groups[-1][1].append(voice)
        else:
            groups.append((section or "body", [voice]))
    chunks: list[np.ndarray] = []
    chapters: list[dict] = []
    position = 0
    previous = None
    turn_index = 0
    if music and groups:
        intro = _cue("open")
        breath = np.zeros(int(0.2 * SR), np.float32)
        chunks.extend((intro, breath))
        position += len(intro) + len(breath)
    for section, parts in groups:
        if previous is not None:
            if music:
                hit = _cue("tick")
                chunks.append(hit)
                position += len(hit)
            gap = np.zeros(int(_SECTION_GAP * SR), np.float32)
            chunks.append(gap)
            position += len(gap)
        label = _LABELS.get(section)
        if not label:
            label = section if " " in section else section.replace("-", " ").title()
        turns: list[dict] = []
        block_parts: list[np.ndarray] = []
        block_start = position
        for index, audio in enumerate(parts):
            if index:
                pause = np.zeros(int(_TURN_GAP * SR), np.float32)
                block_parts.append(pause)
                position += len(pause)
            start = position
            block_parts.append(audio)
            position += len(audio)
            turns.append({"index": turn_index, "start": _mark(start), "end": _mark(position)})
            turn_index += 1
        chapters.append({"title": label, "start": _mark(block_start), "turns": turns})
        chunks.append(np.concatenate(block_parts) if block_parts else np.zeros(int(0.2 * SR), np.float32))
        previous = section
    if music and groups:
        ending = _cue("close")
        chunks.append(ending)
    if not chunks:
        return np.zeros(int(0.2 * SR), np.float32), []
    return np.concatenate(chunks), chapters

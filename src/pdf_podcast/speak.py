"""Kokoro speech. The weights download on first use and then stay on disk."""

from __future__ import annotations

import os
import re
from contextvars import ContextVar
from pathlib import Path

import numpy as np

from pdf_podcast.voices import get_voice

SAMPLE_RATE = 24_000
# Set by a recording job: called before each chunk so Stop is heard inside one long line (a word-for-word
# paragraph can take minutes to speak), not only between lines. It raises to stop.
between_chunks: ContextVar = ContextVar("between_chunks", default=None)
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


class _DurationOnly:
    """Kokoro up to the point where it has decided how long each sound lasts.

    The decoder is most of the work and is not needed to know when a word is spoken.
    The steps mirror KModel.forward_with_tokens, so the lengths match its audio exactly.
    """

    def __init__(self, model):
        self.model = model
        self.device = model.device

    def __call__(self, phonemes, ref_s, speed=1, return_output=False):
        import torch
        from kokoro import KModel

        model = self.model
        ids = [model.vocab.get(symbol) for symbol in phonemes]
        with torch.no_grad():
            input_ids = torch.LongTensor([[0, *[i for i in ids if i is not None], 0]]).to(self.device)
            lengths = torch.LongTensor([input_ids.shape[-1]]).to(self.device)
            mask = torch.zeros(input_ids.shape, dtype=torch.bool, device=self.device)
            encoded = model.bert_encoder(model.bert(input_ids, attention_mask=(~mask).int())).transpose(-1, -2)
            hidden = model.predictor.text_encoder(encoded, ref_s.to(self.device)[:, 128:], lengths, mask)
            hidden, _ = model.predictor.lstm(hidden)
            duration = torch.sigmoid(model.predictor.duration_proj(hidden)).sum(axis=-1) / speed
            frames = torch.round(duration).clamp(min=1).long().squeeze().cpu()
        return KModel.Output(audio=None, pred_dur=frames)


_FRAME = 600  # samples per duration step
_GAP = int(SAMPLE_RATE * 0.12)


def _speak(text: str, voice_id: str, speed: float, sound: bool) -> tuple[np.ndarray | None, int, list[list]]:
    """Audio when asked for, its length in samples, and [word, start, end] for each spoken word."""
    voice = get_voice(voice_id)
    speed = min(1.3, max(0.8, float(speed)))
    pipeline = _pipeline(voice["lang"])
    model = None if sound else _DurationOnly(pipeline.model)
    pieces: list[np.ndarray] = []
    words: list[list] = []
    position = 0
    for chunk in speech_chunks(pronounce(text)):
        check = between_chunks.get()
        if check is not None:
            check()
        produced = False
        for result in pipeline(chunk, voice=voice_id, speed=speed, model=model):
            begin = position / SAMPLE_RATE
            if sound:
                audio = _as_audio(result.audio)
                pieces.append(audio)
                position += len(audio)
            else:
                position += int(result.pred_dur.sum()) * _FRAME
            produced = True
            joined = False
            for token in result.tokens or []:
                start = None if token.start_ts is None else begin + token.start_ts
                end = None if token.end_ts is None else begin + token.end_ts
                if joined:
                    word = words[-1]
                    word[0] += token.text
                    word[1] = start if word[1] is None else word[1]
                    word[2] = word[2] if end is None else end
                else:
                    words.append([token.text, start, end])
                joined = not token.whitespace
        if produced:
            if sound:
                pieces.append(np.zeros(_GAP, dtype=np.float32))
            position += _GAP
    if not position:
        position = int(SAMPLE_RATE * 0.2)
        pieces = [np.zeros(position, dtype=np.float32)]
    return (np.concatenate(pieces) if sound else None), position, words


def synthesize_timed(text: str, voice_id: str, speed: float = 1.0) -> tuple[np.ndarray, list[list[float]]]:
    """The audio, and [start, end] in seconds for each word of the text."""
    audio, samples, words = _speak(text, voice_id, speed, sound=True)
    return audio, word_times(text, words, samples / SAMPLE_RATE)


def measure(text: str, voice_id: str, speed: float = 1.0) -> tuple[float, list[list[float]]]:
    """How long synthesize would speak for, and when each word falls, without making the sound."""
    _, samples, words = _speak(text, voice_id, speed, sound=False)
    return samples / SAMPLE_RATE, word_times(text, words, samples / SAMPLE_RATE)


def synthesize(text: str, voice_id: str, speed: float = 1.0) -> np.ndarray:
    return synthesize_timed(text, voice_id, speed)[0]


def spoken_tokens(text: str) -> list[str]:
    """The words a reader sees, in the order the page numbers them."""
    return re.sub(r"\[[^\]]*\]", " ", text).split()


def word_times(text: str, spoken: list[list], total: float) -> list[list[float]]:
    """Put the spoken words' times on the written ones.

    They are the same words except where pronounce() respelled something, or where a
    dash or number was read as several sounds. Those share the time of what replaced them.
    """
    from difflib import SequenceMatcher

    written = spoken_tokens(text)
    times: list[list[float] | None] = [None] * len(written)
    plain = lambda word: re.sub(r"[\W_]+", "", word).lower() or word
    matcher = SequenceMatcher(None, [plain(word) for word in written], [plain(row[0]) for row in spoken], autojunk=False)
    for kind, a, b, c, d in matcher.get_opcodes():
        if kind == "equal":
            for offset in range(b - a):
                _, start, end = spoken[c + offset]
                if start is not None and end is not None:
                    times[a + offset] = [start, end]
        elif kind == "replace":
            known = [row for row in spoken[c:d] if row[1] is not None and row[2] is not None]
            if known:
                _share(times, written, a, b, known[0][1], known[-1][2])
    # Whatever is left, such as a lone dash, sits between its neighbours.
    index = 0
    while index < len(times):
        if times[index] is None:
            stop = index
            while stop < len(times) and times[stop] is None:
                stop += 1
            before = times[index - 1][1] if index else 0.0
            after = times[stop][0] if stop < len(times) else total
            _share(times, written, index, stop, before, max(before, after))
            index = stop
        index += 1
    out = []
    last = 0.0
    for start, end in times:
        start = max(last, start)
        out.append([round(start, 3), round(max(start, end), 3)])
        last = start
    return out


def _share(times: list, written: list[str], a: int, b: int, start: float, end: float) -> None:
    sizes = [len(word) for word in written[a:b]]
    total = sum(sizes) or 1
    at = start
    for offset, size in enumerate(sizes):
        step = (end - start) * size / total
        times[a + offset] = [at, at + step]
        at += step


def silence(seconds: float) -> np.ndarray:
    return np.zeros(int(SAMPLE_RATE * seconds), dtype=np.float32)

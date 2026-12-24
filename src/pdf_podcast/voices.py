"""Kokoro English voices. Grades are Kokoro's own training grades."""

from __future__ import annotations

import math

# lang 'a' is American English, 'b' is British English.
VOICES: list[dict[str, str]] = [
    {"id": "af_heart", "name": "Heart", "region": "American", "gender": "woman", "grade": "A", "lang": "a"},
    {"id": "af_bella", "name": "Bella", "region": "American", "gender": "woman", "grade": "A-", "lang": "a"},
    {"id": "af_nicole", "name": "Nicole", "region": "American", "gender": "woman", "grade": "B-", "lang": "a"},
    {"id": "bf_emma", "name": "Emma", "region": "British", "gender": "woman", "grade": "B-", "lang": "b"},
    {"id": "am_fenrir", "name": "Fenrir", "region": "American", "gender": "man", "grade": "C+", "lang": "a"},
    {"id": "am_michael", "name": "Michael", "region": "American", "gender": "man", "grade": "C+", "lang": "a"},
    {"id": "am_puck", "name": "Puck", "region": "American", "gender": "man", "grade": "C+", "lang": "a"},
    {"id": "af_aoede", "name": "Aoede", "region": "American", "gender": "woman", "grade": "C+", "lang": "a"},
    {"id": "af_kore", "name": "Kore", "region": "American", "gender": "woman", "grade": "C+", "lang": "a"},
    {"id": "af_sarah", "name": "Sarah", "region": "American", "gender": "woman", "grade": "C+", "lang": "a"},
    {"id": "bf_isabella", "name": "Isabella", "region": "British", "gender": "woman", "grade": "C", "lang": "b"},
    {"id": "bm_fable", "name": "Fable", "region": "British", "gender": "man", "grade": "C", "lang": "b"},
    {"id": "bm_george", "name": "George", "region": "British", "gender": "man", "grade": "C", "lang": "b"},
    {"id": "af_alloy", "name": "Alloy", "region": "American", "gender": "woman", "grade": "C", "lang": "a"},
    {"id": "af_nova", "name": "Nova", "region": "American", "gender": "woman", "grade": "C", "lang": "a"},
    {"id": "af_sky", "name": "Sky", "region": "American", "gender": "woman", "grade": "C-", "lang": "a"},
    {"id": "bm_lewis", "name": "Lewis", "region": "British", "gender": "man", "grade": "D+", "lang": "b"},
    {"id": "am_echo", "name": "Echo", "region": "American", "gender": "man", "grade": "D", "lang": "a"},
    {"id": "am_eric", "name": "Eric", "region": "American", "gender": "man", "grade": "D", "lang": "a"},
    {"id": "am_liam", "name": "Liam", "region": "American", "gender": "man", "grade": "D", "lang": "a"},
    {"id": "am_onyx", "name": "Onyx", "region": "American", "gender": "man", "grade": "D", "lang": "a"},
    {"id": "bf_alice", "name": "Alice", "region": "British", "gender": "woman", "grade": "D", "lang": "b"},
    {"id": "bf_lily", "name": "Lily", "region": "British", "gender": "woman", "grade": "D", "lang": "b"},
    {"id": "bm_daniel", "name": "Daniel", "region": "British", "gender": "man", "grade": "D", "lang": "b"},
    {"id": "af_jessica", "name": "Jessica", "region": "American", "gender": "woman", "grade": "D", "lang": "a"},
    {"id": "af_river", "name": "River", "region": "American", "gender": "woman", "grade": "D", "lang": "a"},
    {"id": "am_adam", "name": "Adam", "region": "American", "gender": "man", "grade": "F+", "lang": "a"},
    {"id": "am_santa", "name": "Santa", "region": "American", "gender": "man", "grade": "D-", "lang": "a"},
]

DEFAULT_HOST = "af_heart"
DEFAULT_GUEST = "am_fenrir"

_BY_ID = {voice["id"]: voice for voice in VOICES}


def get_voice(voice_id: str) -> dict[str, str]:
    try:
        return _BY_ID[voice_id]
    except KeyError as exc:
        known = ", ".join(voice["id"] for voice in VOICES)
        raise ValueError(f"Unknown voice {voice_id}. Choose one of: {known}") from exc


def voice_label(voice: dict[str, str]) -> str:
    return f"{voice['name']} · {voice['region']} {voice['gender']} · grade {voice['grade']}"


SLOWEST, FASTEST = 0.8, 1.3


def pace(value) -> float:
    """A speaking pace from a request: missing is 1×, a number is kept within what Kokoro is asked to speak
    (0.8× to 1.3×), anything else is refused. A NaN saved in meta.json would make the episode unreadable JSON."""
    if value is None or value == "":
        return 1.0
    if isinstance(value, bool) or not isinstance(value, (int, float, str)):
        raise ValueError("Choose a speaking pace between 0.8× and 1.3×.")
    try:
        number = float(value)
    except ValueError:
        raise ValueError("Choose a speaking pace between 0.8× and 1.3×.") from None
    if not math.isfinite(number):
        raise ValueError("Choose a speaking pace between 0.8× and 1.3×.")
    return min(FASTEST, max(SLOWEST, number))

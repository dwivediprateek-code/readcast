"""Turn extracted PDF text into a spoken script."""

from __future__ import annotations

import json
import re

from pdf_podcast.notes import (  # noqa: F401  (re-exported: other modules and tests import these from here)
    CARD_SCHEMA,
    CARD_SYSTEM,
    _card_prompt,
    align_cards,
    build_show_notes,
    clean_spoken,
    has_disagreement,
    merge_chunk_cards,
    parse_script,
    text_chunks,
    write_cards,
)
from pdf_podcast.providers import ProviderError, complete

SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["title", "dek", "show_notes_md", "turns"],
    "properties": {
        "title": {"type": "string"},
        "dek": {"type": "string"},
        "show_notes_md": {"type": "string"},
        "turns": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": ["speaker", "section", "text"],
                "properties": {
                    "speaker": {"type": "string", "enum": ["host", "guest"]},
                    "section": {"type": "string"},
                    "text": {"type": "string"},
                },
            },
        },
    },
}

SYSTEM = """You write a spoken podcast script from source notes. Reply with a single JSON object and nothing else.

The object has title, dek, show_notes_md, and turns. Each turn has speaker, section, and text.
speaker is "host" or "guest". section is a short theme name, the same name for turns that belong together. text is what that person says.

The notes are the only material. Do not add facts, numbers, names, quotes, or sources that the notes do not contain.

Rules:
- When a note marks a claim CONFIRMED, ANNOUNCED, CLAIM, FORECAST, or UNCONFIRMED, the listener must hear that status inside a sentence. Never make the whole sentence a label, and never turn a claim, forecast, or unconfirmed item into a fact.
- If a source is a web page or a transcript, attribute claims to that source and do not invent status labels the source does not use. Say "the newsletter says" or "the caption says" when the sources are not the same kind of document.
- Name the source in the sentence that uses it.
- Write for the ear. Short sentences. One idea each. No headings, bullets, stage directions, or words in square brackets.
- Write acronyms as words: NSA, AI, NIST, RSA, ML-KEM, ML-DSA, CNSA. Do not put spaces between the letters. When a note writes an exponent such as 2^1000, say the base and the exponent that are printed, in words. Do not change either number.
- show_notes_md may be an empty string. The app replaces it with the source list.
"""


SHORTEST, LONGEST = 2, 30  # minutes
LENGTH_ERROR = f"Length must be between {SHORTEST} and {LONGEST} minutes."
JOBS = ("brief", "deep", "discussion", "debate")
DISCUSSION = (
    "Job: discussion. Two voices, host and guest, talking the material through together. The host speaks first. "
    "They are two well-read friends who both know the notes: each explains parts of it, reacts to what the other just said, "
    "asks the question a listener would ask, and builds on the answer. They share the talking about equally. "
    "This is not a debate. Nobody takes a side, plays sceptic, or argues for the sake of it. "
    "If the notes record a disagreement, they look at it together. "
    "Vary the turns: some are a single short sentence, some run longer. Let each turn pick up from the one before. "
    "Reactions and questions are welcome, but any fact in them still has to come from the notes."
)


_CANON = {
    "open": "open",
    "intro": "open",
    "cold": "open",
    "cold-open": "open",
    "headline": "headline",
    "headlines": "headline",
    "brief": "headline",
    "essay": "essay",
    "deep": "essay",
    "deep-dive": "essay",
    "review": "essay",
    "close": "close",
    "closing": "close",
    "outro": "close",
}


def canonical_section(raw: str) -> str:
    key = re.sub(r"[\s_]+", "-", str(raw or "").strip().lower())
    if not key:
        return "body"
    mapped = _CANON.get(key)
    if mapped:
        return mapped
    for name in ("headline", "essay", "close", "open"):
        if key.startswith(name):
            return name
    return re.sub(r"\s+", " ", str(raw or "").strip())[:80]


def validate_script(data: dict, mode: str) -> dict:
    title = str(data.get("title") or "").strip()
    dek = str(data.get("dek") or "").strip()
    notes = str(data.get("show_notes_md") or "").strip()
    turns_in = data.get("turns")
    if not title:
        raise ProviderError("The script has no title.")
    if not isinstance(turns_in, list) or len(turns_in) < 2:
        raise ProviderError("The script needs at least two spoken turns.")
    turns = []
    for index, turn in enumerate(turns_in, start=1):
        if not isinstance(turn, dict):
            raise ProviderError(f"Turn {index} is not an object.")
        speaker = str(turn.get("speaker") or "").strip().lower()
        if mode == "solo":
            speaker = "host"
        elif speaker not in ("host", "guest"):
            raise ProviderError(f"Turn {index} has speaker {speaker!r}. Use host or guest.")
        text = clean_spoken(str(turn.get("text") or ""))
        if not text:
            raise ProviderError(f"Turn {index} is empty.")
        section = canonical_section(str(turn.get("section") or "body"))
        turns.append({"speaker": speaker, "section": section, "text": text})
    if mode == "duo" and not any(turn["speaker"] == "guest" for turn in turns):
        raise ProviderError("A two-person script needs at least one guest turn.")
    return {"title": title, "dek": dek, "show_notes_md": notes, "turns": turns}


def spoken_words(script: dict) -> int:
    return len(re.findall(r"\S+", " ".join(turn["text"] for turn in script["turns"])))


def require_shape(script: dict, job: str, minutes: int) -> None:
    """Reject a script that is too thin to speak. Not applied when a person edits."""
    words = spoken_words(script)
    if job == "brief":
        floor = max(60, int(minutes) * 30)
    else:
        floor = max(200, int(minutes) * 50)
    if words < floor:
        raise ProviderError(
            f"The script is {words} words. The target is about {int(minutes) * 150}. "
            "Lengthen the themes. Do not add facts."
        )
    sections = []
    for turn in script["turns"]:
        if not sections or sections[-1] != turn["section"]:
            sections.append(turn["section"])
    if job != "brief" and len(sections) < 3:
        raise ProviderError("A deep episode needs at least three themes.")
    if job in ("deep", "discussion", "debate"):
        guest = " ".join(turn["text"] for turn in script["turns"] if turn["speaker"] == "guest")
        guest_words = len(re.findall(r"\S+", guest))
        if guest_words and guest_words < 40:
            raise ProviderError(
                "The guest is only cueing the next section. Give the guest a source, a claim, or a recorded objection."
            )
        if job == "debate" and guest_words < 40:
            raise ProviderError("A debate needs the second voice to carry one of the recorded sides.")
        if job == "discussion" and guest_words < words * 0.25:
            raise ProviderError("In a discussion both people talk about equally. Give the guest more to explain.")


def cast_for(job: str, sources: list[dict]) -> str:
    if job == "brief":
        return "solo"
    if job in ("discussion", "debate"):
        return "duo"
    included = [source for source in sources if source.get("included", True)]
    return "duo" if len(included) > 1 else "solo"


SECTION_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["turns"],
    "properties": {
        "turns": {
            "type": "array",
            "items": SCHEMA["properties"]["turns"]["items"],
        },
    },
}

SECTION_SYSTEM = SYSTEM.replace(
    "You write a spoken podcast script from source notes.",
    "You rewrite one section of a spoken podcast script from source notes.",
).replace(
    "The object has title, dek, show_notes_md, and turns. Each turn has speaker, section, and text.",
    "The object has only turns. Each turn has speaker, section, and text. "
    "Write only the turns of the requested section, in order, and set every section to the requested name.",
)


def section_prompt(
    job: str,
    mode: str,
    minutes: int,
    focus: str,
    section: str,
    cards: list[dict],
    current_turns: list[dict],
    steer: list[str] | None = None,
) -> str:
    words = max(1, int(minutes)) * 150
    voices = "Two voices, host and guest." if mode == "duo" else "One voice. Every speaker is host."
    lines = [
        DISCUSSION if job == "discussion" else f"Job: {job}. {voices}",
        f'Rewrite the section named {section!r}. Reply with one JSON object: {{"turns": [...]}}. '
        "The turns array holds only this section's turns, in order.",
        "Rewrite means new sentences, and a fresh order where it helps. Keep every claim and its status. "
        "Do not return the current turns unchanged.",
        f"The whole episode targets about {words} spoken words; keep this section proportional to the others.",
        "The current turns of this section, to improve on:",
        json.dumps(current_turns, ensure_ascii=False),
    ]
    if focus.strip():
        lines.append("Focus: " + focus.strip())
    lines.extend(steer or [])
    lines.append("")
    lines.append("NOTES:")
    lines.append(json.dumps(cards, ensure_ascii=False))
    return "\n".join(lines)


def splice_section(script: dict, section: str, new_turns: list, mode: str) -> dict:
    """Replace the first run of turns in one section, keeping everything else byte-for-byte."""
    section = canonical_section(section)
    cleaned = []
    for index, turn in enumerate(new_turns or [], start=1):
        if not isinstance(turn, dict):
            raise ProviderError(f"Turn {index} is not an object.")
        speaker = str(turn.get("speaker") or "").strip().lower()
        if mode == "solo":
            speaker = "host"
        elif speaker not in ("host", "guest"):
            raise ProviderError(f"Turn {index} has speaker {speaker!r}. Use host or guest.")
        text = clean_spoken(str(turn.get("text") or ""))
        if not text:
            raise ProviderError(f"Turn {index} is empty.")
        cleaned.append({"speaker": speaker, "section": section, "text": text})
    if not cleaned:
        raise ProviderError("The rewrite came back without turns.")
    turns = script["turns"]
    start = next((i for i, turn in enumerate(turns) if canonical_section(turn["section"]) == section), None)
    if start is None:
        raise ProviderError(f"No turns belong to {section!r}.")
    end = start
    while end < len(turns) and canonical_section(turns[end]["section"]) == section:
        end += 1
    out = dict(script)
    out["turns"] = turns[:start] + cleaned + turns[end:]
    if mode == "duo" and not any(turn["speaker"] == "guest" for turn in out["turns"]):
        raise ProviderError("That rewrite would leave the second voice with nothing to say.")
    out["words"] = spoken_words(out)
    return out


def _script_prompt(job: str, mode: str, minutes: int, focus: str, cards: list[dict], steer: list[str] | None = None) -> str:
    words = max(1, int(minutes)) * 150
    if job == "brief":
        shape = (
            "Job: brief. One voice. Every speaker is host. "
            "A few short turns: the question, the answer, and the claims that carry it."
        )
    elif job == "discussion":
        shape = DISCUSSION + (
            " Open on what makes this worth talking about, move through the themes as a conversation would, "
            "and close on what they each take from it."
        )
    elif job == "debate":
        shape = (
            "Job: debate. Two voices. The host speaks first. "
            "Argue only the disagreements recorded in the notes. "
            "Do not invent a second side. Each side names its source."
        )
    elif mode == "duo":
        shape = (
            "Job: deep dive. Two voices. The host speaks first and states the question. "
            "Then themes that cut across the sources. Then a close that restates the answer. "
            "The guest brings in another source, restates a hard claim, or states a recorded objection. "
            "The guest does not ask the host to explain the next section."
        )
    else:
        shape = (
            "Job: deep dive. One voice. Every speaker is host. "
            "Open on the question these notes answer, then the themes, then a close that restates the answer. "
            "A single newsletter can stay in the first person when the notes are."
        )
    lines = [
        shape,
        f"Target length: about {words} spoken words.",
        "section is the theme name. Reuse it for turns in the same theme.",
    ]
    if focus.strip():
        lines.append("Focus: " + focus.strip())
    else:
        lines.append("No focus was given. Find the question these sources answer together.")
    lines.extend(steer or [])
    lines.append("")
    lines.append("NOTES:")
    lines.append(json.dumps(cards, ensure_ascii=False))
    return "\n".join(lines)


def write_script(
    sources: list[dict],
    model_id: str,
    job: str,
    minutes: int,
    focus: str,
    session_id: str,
    on_status=None,
    steer: tuple[list[str], list[str]] | None = None,
) -> tuple[dict, list[dict]]:
    """Notes first, then a script that may use only those notes.

    steer is (lines for the note-taking step, lines for the script step) from topics.steer_lines."""
    notes_steer, script_steer = steer or ([], [])
    if job not in JOBS:
        raise ProviderError("Choose brief, deep dive, discussion, or debate.")
    minutes = int(minutes)
    if not SHORTEST <= minutes <= LONGEST:
        raise ProviderError(LENGTH_ERROR)
    included = [source for source in sources if source.get("included", True) and (source.get("text") or "").strip()]
    if not included:
        raise ProviderError("Leave at least one source in this recording.")
    if on_status is not None:
        on_status("Reading each source.")
    cards = write_cards(included, model_id, focus, session_id, notes_steer)
    if job == "debate" and not has_disagreement(cards):
        error = ProviderError("These sources do not record a disagreement, so there is no debate to record.")
        error.cards = cards
        raise error
    mode = cast_for(job, included)
    if on_status is not None:
        on_status("Writing the script from the notes.")
    user = _script_prompt(job, mode, minutes, focus, cards, script_steer)
    last_error: Exception | None = None
    for attempt in range(2):
        prompt = user
        if last_error is not None:
            prompt += f"\n\nYour previous reply was rejected: {last_error}\nReturn only the JSON object."
        raw = complete(model_id, SYSTEM, prompt, SCHEMA, session_id)
        try:
            script = validate_script(parse_script(raw), mode)
            require_shape(script, job, minutes)
            script["words"] = spoken_words(script)
            script["model"] = model_id
            script["mode"] = mode
            script["job"] = job
            script["minutes"] = minutes
            script["show_notes_md"] = build_show_notes(included, cards)
            return script, cards
        except ProviderError as exc:
            last_error = exc
            exc.cards = cards
            if attempt == 1:
                raise
    raise ProviderError("The model did not return a usable script.")

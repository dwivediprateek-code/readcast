"""Notes: one card per source, taken before any script is written.

The script may use only what the notes say, so this is the step that decides what reaches it.
"""

from __future__ import annotations

import json
import re

from pdf_podcast.providers import ProviderError, complete

CARD_SYSTEM = """You take notes on sources for a later podcast. Reply with a single JSON object and nothing else.

The object has cards, one per source, in the same order. Each card has source_id, claims, does_not_say, and disagreement.
Each claim has text and status. status is CONFIRMED, ANNOUNCED, CLAIM, FORECAST, UNCONFIRMED, or an empty string.
Use a status only when that source already marks the claim with it. Do not invent status labels the source does not use.
does_not_say is one sentence on a limit the source states, or an empty string.
disagreement is a objection this source already records against another included source, naming both sides, or an empty string.
Do not add facts, numbers, names, or quotes that are not in the source.
"""


CARD_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["cards"],
    "properties": {
        "cards": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": ["source_id", "claims", "does_not_say", "disagreement"],
                "properties": {
                    "source_id": {"type": "string"},
                    "does_not_say": {"type": "string"},
                    "disagreement": {"type": "string"},
                    "claims": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "additionalProperties": False,
                            "required": ["text", "status"],
                            "properties": {
                                "text": {"type": "string"},
                                "status": {"type": "string"},
                            },
                        },
                    },
                },
            },
        },
    },
}


_STATUSES = {"CONFIRMED", "ANNOUNCED", "CLAIM", "FORECAST", "UNCONFIRMED"}


_SOURCE_CHARS = 12_000


_MAX_SOURCES = 8


_BRACKETS = re.compile(r"\[[^\]]*\]")


def clean_spoken(text: str) -> str:
    """Drop stage directions. Kokoro would read a [pause] token aloud."""
    return re.sub(r"\s+", " ", _BRACKETS.sub(" ", text)).strip()


def parse_script(raw: str) -> dict:
    text = raw.strip()
    fence = re.search(r"```(?:json)?\s*(\{.*\})\s*```", text, re.S)
    if fence:
        text = fence.group(1)
    else:
        start = text.find("{")
        end = text.rfind("}")
        if start >= 0 and end > start:
            text = text[start : end + 1]
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise ProviderError(f"The model did not return JSON ({exc}).") from exc
    if not isinstance(data, dict):
        raise ProviderError("The model returned JSON that was not an object.")
    return data


def has_disagreement(cards: list[dict]) -> bool:
    return any(str(card.get("disagreement") or "").strip() for card in cards)


def build_show_notes(sources: list[dict], cards: list[dict]) -> str:
    """One line per source: title, where it came from, and the claim the notes took."""
    by_id = {source["id"]: source for source in sources}
    kind_name = {"pdf": "PDF", "page": "page", "transcript": "caption", "text": "text"}
    lines = []
    for card in cards:
        source = by_id.get(card.get("source_id"))
        if not source:
            continue
        claim = ""
        for item in card.get("claims") or []:
            text = str(item.get("text") or "").strip()
            if text:
                claim = text
                break
        if not claim:
            claim = "No claim was taken."
        where = source.get("source") or source.get("title") or ""
        kind = kind_name.get(source.get("kind") or "", source.get("kind") or "source")
        lines.append(f"{source.get('title') or 'Untitled'} ({kind}) — {where} — {claim}")
    return "\n".join(lines)


def _clean_status(status: str, source: dict) -> str:
    cleaned = str(status or "").strip().upper()
    if cleaned not in _STATUSES:
        return ""
    labels = {str(label).upper() for label in source.get("labels") or []}
    if cleaned in labels or cleaned in (source.get("text") or "").upper():
        return cleaned
    return ""


def align_cards(sources: list[dict], raw_cards: list) -> list[dict]:
    by_id = {}
    for card in raw_cards or []:
        if isinstance(card, dict) and card.get("source_id"):
            by_id[str(card["source_id"])] = card
    aligned = []
    for source in sources:
        card = by_id.get(source["id"]) or {}
        claims = []
        for item in card.get("claims") or []:
            if not isinstance(item, dict):
                continue
            text = clean_spoken(str(item.get("text") or ""))
            if not text:
                continue
            claims.append({"text": text, "status": _clean_status(item.get("status"), source)})
            if len(claims) == 8:
                break
        aligned.append(
            {
                "source_id": source["id"],
                "title": source.get("title") or "",
                "kind": source.get("kind") or "",
                "claims": claims,
                "does_not_say": clean_spoken(str(card.get("does_not_say") or ""))[:400],
                "disagreement": clean_spoken(str(card.get("disagreement") or ""))[:400],
            }
        )
    return aligned


def text_chunks(text: str, size: int = _SOURCE_CHARS) -> list[str]:
    """Split a long source on paragraph breaks. Each piece stays within size."""
    text = (text or "").strip()
    if not text:
        return []
    if len(text) <= size:
        return [text]
    parts: list[str] = []
    rest = text
    while rest:
        if len(rest) <= size:
            parts.append(rest)
            break
        window = rest[:size]
        cut = window.rfind("\n\n")
        if cut < size // 2:
            cut = window.rfind("\n")
        if cut < size // 2:
            cut = window.rfind(" ")
        if cut < size // 2:
            cut = size
        piece = rest[:cut].strip()
        if piece:
            parts.append(piece)
        rest = rest[cut:].strip()
    return parts


def merge_chunk_cards(source: dict, parts: list[dict]) -> dict:
    """One card from the notes taken on each piece of a long source."""
    claims = []
    seen: set[str] = set()
    limits = []
    disagreements = []
    for card in parts:
        for claim in card.get("claims") or []:
            text = str(claim.get("text") or "").strip()
            key = text.lower()
            if not text or key in seen:
                continue
            seen.add(key)
            claims.append({"text": text, "status": claim.get("status") or ""})
            if len(claims) == 8:
                break
        if str(card.get("does_not_say") or "").strip():
            limits.append(str(card["does_not_say"]).strip())
        if str(card.get("disagreement") or "").strip():
            disagreements.append(str(card["disagreement"]).strip())
        if len(claims) == 8:
            break
    return {
        "source_id": source["id"],
        "title": source.get("title") or "",
        "kind": source.get("kind") or "",
        "claims": claims,
        "does_not_say": " ".join(limits)[:400],
        "disagreement": " ".join(disagreements)[:400],
    }


def _source_block(source: dict) -> str:
    text = source.get("text") or ""
    lines = [
        f"source_id: {source['id']}",
        f"kind: {source.get('kind') or 'pdf'}",
        f"title: {source.get('title') or 'untitled'}",
        f"where: {source.get('source') or source.get('filename') or ''}",
    ]
    labels = source.get("labels") or []
    if labels:
        lines.append("status labels in this source: " + ", ".join(labels))
    lines.append(text)
    return "\n".join(lines)


def _card_prompt(sources: list[dict], focus: str, steer: list[str] | None = None) -> str:
    lines = []
    if focus.strip():
        lines.append("Focus: " + focus.strip())
    else:
        lines.append("No focus was given. Note the question these sources answer together.")
    lines.extend(steer or [])
    lines.append("")
    for index, source in enumerate(sources, start=1):
        lines.append(f"SOURCE {index}")
        lines.append(_source_block(source))
        lines.append("")
    return "\n".join(lines)


def _complete_json(model_id: str, system: str, user: str, schema: dict, session_id: str) -> dict:
    last_error: Exception | None = None
    for attempt in range(2):
        prompt = user
        if last_error is not None:
            prompt += f"\n\nYour previous reply was rejected: {last_error}\nReturn only the JSON object."
        raw = complete(model_id, system, prompt, schema, session_id)
        try:
            return parse_script(raw)
        except ProviderError as exc:
            last_error = exc
            if attempt == 1:
                raise
    raise ProviderError("The model did not return usable notes.")


def _cards_call(sources: list[dict], model_id: str, focus: str, session_id: str, steer: list[str] | None = None) -> list[dict]:
    data = _complete_json(model_id, CARD_SYSTEM, _card_prompt(sources, focus, steer), CARD_SCHEMA, session_id)
    return align_cards(sources, data.get("cards") if isinstance(data, dict) else [])


def write_cards(sources: list[dict], model_id: str, focus: str, session_id: str, steer: list[str] | None = None) -> list[dict]:
    """One card per source. steer is extra lines for the note-taker (topics to leave out or take fuller notes on)."""
    if not sources:
        raise ProviderError("Leave at least one source in this recording.")
    if len(sources) > _MAX_SOURCES:
        raise ProviderError("Leave some sources out. Eight is the limit for one episode.")
    if not any((source.get("text") or "").strip() for source in sources):
        raise ProviderError("The selected sources have no text to read.")
    cards: list[dict] = []
    batch: list[dict] = []

    def flush() -> None:
        if not batch:
            return
        cards.extend(_cards_call(batch, model_id, focus, session_id + "_cards_" + batch[0]["id"], steer))
        batch.clear()

    for source in sources:
        chunks = text_chunks(source.get("text") or "")
        if len(chunks) <= 1:
            batch.append(source)
            if len(batch) == 4:
                flush()
            continue
        flush()
        parts = []
        titles = ", ".join(item.get("title") or "untitled" for item in sources if item.get("id") != source["id"])
        note = focus
        if titles:
            note = (note + " " if note else "") + "Other sources in this episode: " + titles + "."
        for index, chunk in enumerate(chunks[:8], start=1):
            piece = dict(source)
            piece["text"] = chunk
            piece["title"] = f"{source.get('title') or 'untitled'} part {index} of {min(len(chunks), 8)}"
            parts.extend(
                _cards_call([piece], model_id, note, f"{session_id}_cards_{source['id']}_{index}", steer)
            )
        cards.append(merge_chunk_cards(source, parts))
    flush()
    by_id = {card["source_id"]: card for card in cards}
    ordered = [by_id[source["id"]] for source in sources if source["id"] in by_id]
    if not any(card["claims"] for card in ordered):
        raise ProviderError("The notes came back without claims.")
    return ordered

"""Focus topics: a skim of the sources, a prompt, cleaning of the reply, and the lines that steer writing.

Pure functions only. Nothing here reads or writes a file or calls a model.
"""

from __future__ import annotations

import re

from pdf_podcast.providers import ProviderError

FAILED = "Couldn't find topics in these sources. Try again, or type a focus."
CHOICES = ("", "more", "out")
MIN_TOPICS = 3
MAX_TOPICS = 10
MAX_ANGLES = 3
LABEL_CHARS = 40
ABOUT_CHARS = 140
ANGLE_CHARS = 200
SOURCE_CAP = 6000
TOTAL_CAP = 24000
_SENTENCE_CHARS = 280
_HEADING_CHARS = 80

TOPIC_SYSTEM = """You skim sources for a person who is about to make a podcast episode from them. Reply with a single JSON object and nothing else.

The object has topics and angles.
Each topic has label, about, sources, and size.
label is a short name for something the sources cover, at most 40 characters.
about is one line, at most 140 characters, on what the topic covers.
sources lists the source_id of each source the topic comes from. Use only source_id values you were given.
size is "major" when the sources spend a lot of space on the topic, otherwise "minor".
Give between 3 and 10 topics. Do not repeat a topic. Do not add facts, numbers, names, or quotes that are not in the sources.
angles is up to 3 questions the episode could answer, each at most 200 characters.
"""

TOPIC_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["topics", "angles"],
    "properties": {
        "topics": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": ["label", "about", "sources", "size"],
                "properties": {
                    "label": {"type": "string"},
                    "about": {"type": "string"},
                    "sources": {"type": "array", "items": {"type": "string"}},
                    "size": {"type": "string", "enum": ["major", "minor"]},
                },
            },
        },
        "angles": {"type": "array", "items": {"type": "string"}},
    },
}

_SPACE = re.compile(r"\s+")
_SENTENCE_END = re.compile(r"(?<=[.!?])\s+")
_PARAGRAPHS = re.compile(r"\n\s*\n")


def _plain(value, limit: int) -> str:
    """One line of plain text, at most limit characters."""
    text = _SPACE.sub(" ", str(value or "")).strip()
    if len(text) > limit:
        text = text[:limit].rstrip()
    return text


def _heading_like(line: str) -> bool:
    return 0 < len(line) <= _HEADING_CHARS and "\n" not in line and line[-1] not in ".!?:;,"


def skim(source: dict, cap: int = SOURCE_CAP) -> str:
    """The title, then headings and the opening sentence of each paragraph, in order, up to cap characters."""
    text = (source.get("text") or "").strip()
    parts = [_plain(source.get("title"), 200) or "Untitled"]
    paragraphs = [p.strip() for p in _PARAGRAPHS.split(text) if p.strip()]
    if len(paragraphs) <= 1:
        parts.append(_SPACE.sub(" ", text))
    else:
        for paragraph in paragraphs:
            flat = _SPACE.sub(" ", paragraph)
            if _heading_like(paragraph):
                parts.append(flat)
            else:
                parts.append(_SENTENCE_END.split(flat, maxsplit=1)[0][:_SENTENCE_CHARS])
    out = "\n".join(part for part in parts if part)
    return out[:cap].rstrip()


def skim_all(sources: list[dict], total: int = TOTAL_CAP) -> list[dict]:
    """A skim per source. Each is at most 6,000 characters and all together at most 24,000."""
    if not sources:
        return []
    each = min(SOURCE_CAP, total // len(sources))
    return [
        {"id": source["id"], "title": source.get("title") or "Untitled", "kind": source.get("kind") or "", "skim": skim(source, each)}
        for source in sources
    ]


def topic_prompt(skims: list[dict]) -> str:
    lines = ["Find the topics these sources cover. Each source below is a skim, not the whole text.", ""]
    for index, item in enumerate(skims, start=1):
        lines.append(f"SOURCE {index}")
        lines.append(f"source_id: {item['id']}")
        lines.append(f"kind: {item.get('kind') or 'pdf'}")
        lines.append(f"title: {item['title']}")
        lines.append(item["skim"])
        lines.append("")
    return "\n".join(lines)


def clean_topics(raw, included_ids) -> dict:
    """Keep only topics that name an included source, trim them, and refuse a result with fewer than three."""
    known = {str(i) for i in included_ids}
    data = raw if isinstance(raw, dict) else {}
    items: list[dict] = []
    seen: set[str] = set()
    for entry in data.get("topics") if isinstance(data.get("topics"), list) else []:
        if not isinstance(entry, dict):
            continue
        label = _plain(entry.get("label"), LABEL_CHARS)
        if not label or label.casefold() in seen:
            continue
        named = entry.get("sources") if isinstance(entry.get("sources"), list) else []
        sources: list[str] = []
        for sid in named:
            sid = str(sid)
            if sid in known and sid not in sources:
                sources.append(sid)
        if not sources:
            continue
        seen.add(label.casefold())
        size = "major" if str(entry.get("size") or "").strip().lower() == "major" else "minor"
        items.append({"label": label, "about": _plain(entry.get("about"), ABOUT_CHARS), "sources": sources, "size": size})
        if len(items) == MAX_TOPICS:
            break
    if len(items) < MIN_TOPICS:
        raise ProviderError(FAILED)
    for number, item in enumerate(items, start=1):
        item["id"] = f"t{number}"
        item["choice"] = ""
    angles: list[str] = []
    for angle in data.get("angles") if isinstance(data.get("angles"), list) else []:
        text = _plain(angle, ANGLE_CHARS)
        if text and text not in angles:
            angles.append(text)
        if len(angles) == MAX_ANGLES:
            break
    return {"items": items, "angles": angles}


def source_key(sources: list[dict]) -> str:
    """Which sources the topics were found in: the ids of the included ones, sorted."""
    return ",".join(sorted(str(s["id"]) for s in sources if s.get("included", True)))


def _named(items: list[dict]) -> str:
    return "; ".join(f"{i['label']} ({i['about']})" if i.get("about") else i["label"] for i in items)


def _picked(topics) -> tuple[list[dict], list[dict]]:
    items = (topics or {}).get("items") or []
    more = [i for i in items if i.get("choice") == "more"]
    out = [i for i in items if i.get("choice") == "out"]
    return more, out


def steer_lines(topics) -> tuple[list[str], list[str]]:
    """(lines for the note-taking step, lines for the script step). Both empty when nothing is More or Leave out."""
    more, out = _picked(topics)
    notes: list[str] = []
    script: list[str] = []
    if out:
        notes.append("Leave out these topics. Take no notes on them and say nothing about them: " + _named(out) + ".")
    if more:
        notes.append("More on these topics. Take fuller notes on them: " + _named(more) + ".")
        script.append("Spend more of the length on these topics: " + _named(more) + ".")
    return notes, script


def section_steer(topics) -> list[str]:
    """Lines for rewriting one section: what to leave out, and what to give more room."""
    more, out = _picked(topics)
    lines: list[str] = []
    if out:
        lines.append("Leave out these topics. Say nothing about them: " + _named(out) + ".")
    if more:
        lines.append("Spend more of the length on these topics: " + _named(more) + ".")
    return lines


def active(meta: dict, sources: list[dict]):
    """The saved topics, or None when there are none or they were found for a different set of sources."""
    found = meta.get("topics")
    if not isinstance(found, dict) or found.get("key") != source_key(sources):
        return None
    return found

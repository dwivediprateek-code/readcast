"""Recognise a podcast script that was written somewhere else, and read it word for word.

Nothing here calls a model. The words are kept; only labels, markup, and stage directions go.
"""

from __future__ import annotations

import json
import re

from pdf_podcast.script import canonical_section, clean_spoken, spoken_words

# Labels that only ever mean a person at a microphone.
_ROLE = re.compile(
    r"^(?:co-?host|host|guest|speaker|person|presenter|narrator|announcer|interviewer|interviewee|moderator|voice)"
    r"(?:\s*(?:#?\d+|[a-d]|one|two|three))?$",
    re.I,
)
# "Word:" at the start of a line that is not somebody talking.
_NOT_SPEAKER = {
    "a", "q", "abstract", "action", "actions", "agenda", "aim", "answer", "attendees", "audience", "author", "background",
    "by", "cc", "conclusion", "context", "cons", "credits", "date", "definition", "description", "dek", "director", "duration",
    "email", "episode", "episode title", "example", "examples", "fact", "figure", "file", "focus", "format", "from", "fx",
    "goal", "hook", "hosts", "http", "https", "idea", "important", "intro", "introduction", "key point", "key points",
    "key takeaway", "key takeaways", "length", "link", "links", "location", "music", "music cue", "name", "next steps",
    "note", "notes", "objective", "outro", "overview", "participants", "pros", "published", "question", "reason", "reference",
    "references", "result", "results", "runtime", "segment", "sfx", "show", "solution", "sound", "sound effect", "source",
    "sources", "speakers", "stage direction", "step", "style", "subject", "subtitle", "summary", "tags", "target audience",
    "the problem", "problem", "time", "tip", "title", "to", "todo", "tone", "topic", "update", "updated", "url", "version",
    "voices", "warning", "website", "word count",
}
_SECTION = re.compile(
    r"^(?:cold open|teaser|hook|intro(?:duction)?|opening|open|outro|closing|close|conclusion|wrap[- ]?up|recap|sign[- ]?off|"
    r"(?:main )?(?:segment|section|part|chapter|act|topic)(?:\s+(?:\d+|[ivx]+|one|two|three|four|five|six|seven|eight|nine|ten))?|"
    r"main (?:discussion|content|topic|segment)|discussion)\b",
    re.I,
)
_CUE = re.compile(r"\b(?:music|sfx|sound|jingle|theme|fade|ad break|transition|applause|beat|pause|silence|laugh\w*|chuckl\w*)\b", re.I)
_TAIL = re.compile(
    r"^(?:show ?notes|episode notes|sources?|references|links|credits|word count|production notes|end of (?:script|episode)|notes)\b",
    re.I,
)
_TIME = r"(?:\d{1,2}:)?\d{1,2}:\d{2}(?:[.,]\d+)?"
_STAMP = re.compile(rf"[\[(]?\s*{_TIME}(?:\s*(?:-->|[-–—]|to)\s*{_TIME})?\s*[\])]?")
_INLINE_CUE = re.compile(
    r"\((?:\s*(?:\w+ly|softly|both|(?:light |soft |small |short |long |brief )?(?:laugh\w*|chuckl\w*|sigh\w*|paus\w*|beat|gasps?|smil\w*|"
    r"whisper\w*|excited|curious|thoughtful|music[^)]*|sfx[^)]*|sound[^)]*|fade[^)]*))\s*,?)+\)",
    re.I,
)
_NAME = r"[A-Za-zÀ-ÿ][\w.'’&-]*(?: [\w.'’&#-]+){0,3}"
_LABEL = re.compile(rf"^(?P<name>{_NAME})\s*(?:[\[(][^\])]{{0,60}}[\])])?\s*:\s*(?P<text>.*)$")
_BARE = re.compile(rf"^(?P<name>{_NAME})$")
_TAGGED = re.compile(r"<\s*/?\s*((?:person|speaker|host|guest)\s*[-_]?\s*\w*)\s*/?\s*>", re.I)


def _plain(line: str) -> str:
    """One line without Markdown, quote marks, bullets, or links."""
    line = re.sub(r"!?\[([^\]]+)\]\((?:https?:|/|#)[^)]*\)", r"\1", line.strip())
    line = re.sub(r"^(?:>\s*)+", "", line)
    line = re.sub(r"^[-*+•]\s+", "", line)
    line = re.sub(r"(\*\*|__|`)", "", line)
    line = re.sub(r"(?<![\w*])[*_]([^*_]+)[*_](?![\w*])", r"\1", line)
    return line.strip()


def _unstamped(line: str) -> str:
    """Drop a timestamp at the start, and one that sits between a name and its words."""
    line = re.sub(rf"^{_STAMP.pattern}\s*[-–—:]?\s*", "", line)
    return re.sub(rf"^({_NAME})\s*[\[(]?{_TIME}[\])]?\s*(:|$)", r"\1\2", line).strip()


def _heading(raw: str) -> str | None:
    """The section named by this line, '' for a cue to ignore, or None when it is ordinary text."""
    text = raw.strip()
    if re.fullmatch(r"[-=_*~\s]{3,}", text):
        return ""
    marked = re.match(r"^#{1,6}\s+(.+)$", text)
    bracket = re.fullmatch(r"[*_]*[\[(](.+)[\])][*_]*:?", text)
    bold = re.fullmatch(r"(\*\*|__)(.+?)\1:?", text)
    inner = _plain((marked or bracket or [None, ""])[1]) if marked or bracket else _plain(bold[2]) if bold else _plain(text)
    inner = _STAMP.sub("", inner.strip("[]() ")).strip(" -–—:*")
    named = bool(_SECTION.match(inner)) and len(inner) <= 80 and not re.search(r"[.!?]$", inner)
    if bracket:
        return inner if named and not _CUE.search(inner) else ""
    if marked:
        return "" if _CUE.search(inner) and not named else inner
    # An unmarked line is a section only when it is nothing but a section name.
    if named and (bold or re.fullmatch(r"(?:segment|section|part|chapter|act|topic)\s+\w+\s*(?:[:–—-].*)?", inner, re.I) or inner.isupper()):
        return inner
    return None


def _section_name(heading: str) -> str:
    """'Segment 2: The crack' is about the crack."""
    split = re.match(r"^(?:main )?(?:segment|section|part|chapter|act|topic)\s+\w+\s*[:.–—-]+\s*(.+)$", heading, re.I)
    return canonical_section((split[1] if split else heading).strip()[:80])


def _key(name: str) -> str:
    return re.sub(r"\s+", " ", name.replace("_", " ")).strip().lower()


def _speakers(lines: list[str]) -> dict[str, str]:
    """Names that label lines here, as they were first written."""
    inline: dict[str, int] = {}
    bare: dict[str, int] = {}
    shown: dict[str, str] = {}
    for index, raw in enumerate(lines):
        if _heading(raw) is not None:
            continue
        line = _unstamped(_plain(raw))
        match = _LABEL.match(line)
        count = inline
        if not match:
            match = _BARE.match(line)
            count = bare
            follows = index + 1 < len(lines) and any(item.strip() for item in lines[index + 1 : index + 3])
            if not match or not follows or len(line) > 30:
                continue
        name = match["name"].strip()
        key = _key(name)
        if key in _NOT_SPEAKER or _SECTION.match(name) and not _ROLE.match(name):
            continue
        count[key] = count.get(key, 0) + 1
        shown.setdefault(key, name)
    found = {}
    once: list[str] = []
    for key, name in shown.items():
        role = bool(_ROLE.match(name))
        # A name has to be capitalised and come back. A name alone on its line needs more proof.
        if role and inline.get(key, 0) + bare.get(key, 0) >= 1:
            found[key] = name
        elif name[:1].isupper() and (inline.get(key, 0) >= 2 or bare.get(key, 0) >= 3):
            found[key] = name
        elif name[:1].isupper() and inline.get(key) == 1:
            once.append(key)
    if len(found) > 1 and once:
        # Somebody who speaks once counts when every line here is labelled, or theirs is in bold like a label.
        rest = [raw for raw in lines if raw.strip() and _heading(raw) is None]
        labelled = [match for match in (_LABEL.match(_unstamped(_plain(raw))) for raw in rest) if match]
        bold = {_key(match[1]) for match in (re.match(r"\s*(?:\*\*|__)([^*_:]+?)\s*(?:\([^)]*\))?\s*:", raw) for raw in rest) if match}
        for key in once:
            if len(labelled) == len(rest) or key in bold:
                found[key] = shown[key]
    return found


def _from_json(text: str) -> tuple[list[dict], dict] | None:
    body = re.sub(r"^```\w*\s*|\s*```$", "", text.strip())
    if not body.startswith(("{", "[")):
        return None
    try:
        data = json.loads(body)
    except json.JSONDecodeError:
        return None
    top = data if isinstance(data, dict) else {}
    nested = top.get("script") or top.get("podcast") or top.get("episode")
    if isinstance(nested, dict):
        top = {**top, **nested}
    rows = data if isinstance(data, list) else next(
        (top[key] for key in ("turns", "script", "dialogue", "dialog", "lines", "segments", "conversation", "transcript") if isinstance(top.get(key), list)),
        None,
    )
    if not rows:
        return None
    turns: list[dict] = []

    def read(row, section: str) -> None:
        if not isinstance(row, dict):
            return
        inner = next((row[key] for key in ("turns", "dialogue", "dialog", "lines") if isinstance(row.get(key), list)), None)
        if inner is not None:
            for item in inner:
                read(item, str(row.get("title") or row.get("section") or row.get("name") or section))
            return
        words = next((row[key] for key in ("text", "line", "content", "dialogue", "utterance", "words") if isinstance(row.get(key), str)), "")
        who = next((row[key] for key in ("speaker", "name", "host", "role", "voice", "character") if row.get(key) not in (None, "")), "Host")
        if words.strip():
            turns.append({"name": str(who), "section": str(row.get("section") or section), "text": words})

    for row in rows:
        read(row, "")
    return (turns, top) if turns else None


def _collect(text: str) -> tuple[list[dict], dict]:
    """Labelled turns in order, plus the title, notes, and how much of the text had no speaker."""
    tagged = _TAGGED.search(text)
    if tagged:
        # <Person1>Hello.</Person1>
        text = re.sub(r"<\s*/[^>]+>", "\n", text)
        text = _TAGGED.sub(lambda match: f"\n{re.sub(r'[-_]', ' ', match[1]).strip()}: ", text)
    lines = text.splitlines()
    speakers = _speakers(lines)
    info = {"title": "", "notes": "", "loose": 0, "cues": 0}
    turns: list[dict] = []
    section = ""
    current: dict | None = None
    for index, raw in enumerate(lines):
        if not raw.strip():
            continue
        line = _unstamped(_plain(raw))
        bare_heading = re.sub(r"^#+\s*", "", line).strip(" *:")
        if turns and (raw.lstrip().startswith("#") or len(bare_heading) < 32) and _TAIL.match(bare_heading) and _key(bare_heading) not in speakers:
            rest = [_plain(item) for item in lines[index + 1 :] if item.strip()]
            info["notes"] = "\n".join(rest)[:4000]
            break
        if not info["title"] and not turns:
            titled = re.match(r"^(?:podcast |episode )?title\s*:\s*(.+)$", line, re.I)
            if titled or (raw.lstrip().startswith("# ") and not _SECTION.match(bare_heading)):
                info["title"] = (titled[1] if titled else bare_heading).strip(" \"“”*")
                continue
        label = _LABEL.match(line)
        if label and _key(label["name"]) in speakers:
            current = {"name": label["name"], "section": section, "text": label["text"]}
            turns.append(current)
            continue
        if _key(line) in speakers:
            current = {"name": line, "section": section, "text": ""}
            turns.append(current)
            continue
        heading = _heading(raw)
        if heading is not None:
            if heading:
                section = heading
                current = None if not speakers else current and {**current, "section": section, "text": ""}
                if current:
                    turns.append(current)
            else:
                info["cues"] += 1
            continue
        if label and _key(label["name"]) in _NOT_SPEAKER:
            if _CUE.search(label["name"]) or _key(label["name"]) == "fx":
                info["cues"] += 1
                continue
        if current is None:
            info["loose"] += len(line.split())
            if not speakers:
                turns.append({"name": "Host", "section": section, "text": line})
            continue
        current["text"] += " " + line
    info["speakers"] = len(speakers)
    return turns, info


def _finish(rows: list[dict], info: dict, fallback: str) -> dict | None:
    """Two voices at most. The two people who say the most get one each."""
    turns = []
    for row in rows:
        text = clean_spoken(_INLINE_CUE.sub(" ", _plain(row["text"])))
        text = re.sub(r"\s+([,.!?;:])", r"\1", text)
        if re.search(r"\w", text):
            turns.append({"key": _key(row["name"]), "name": row["name"].strip(), "section": row["section"], "text": text})
    if not turns:
        return None
    said: dict[str, int] = {}
    shown: dict[str, str] = {}
    for turn in turns:
        said[turn["key"]] = said.get(turn["key"], 0) + len(turn["text"].split())
        shown.setdefault(turn["key"], turn["name"])
    leads = sorted(said, key=lambda key: -said[key])[:2]
    leads.sort(key=lambda key: next(i for i, turn in enumerate(turns) if turn["key"] == key))
    # A label that says host or guest outranks who spoke first.
    if len(leads) == 2 and re.match(r"guest|interviewee|co-?host", leads[0]) and not re.match(r"guest|interviewee|co-?host", leads[1]):
        leads.reverse()
    host = leads[0]
    out = []
    section = ""
    for turn in turns:
        if turn["section"]:
            section = _section_name(turn["section"])
        out.append({"speaker": "host" if turn["key"] == host else "guest", "section": section or "open", "text": turn["text"]})
    if not any(turn["section"] for turn in turns):
        out = [{**turn, "section": "Conversation" if len(leads) == 2 else "Episode"} for turn in out]
    if len(out) == 1:
        # The rest of the app expects at least two turns.
        parts = re.split(r"(?<=[.!?])\s+", out[0]["text"])
        if len(parts) < 2:
            return None
        half = (len(parts) + 1) // 2
        out = [{**out[0], "text": " ".join(parts[:half])}, {**out[0], "text": " ".join(parts[half:])}]
    duo = len(leads) == 2
    pretty = {key: name.title() if name.isupper() or name.islower() else name for key, name in shown.items()}
    names = {"host": pretty[leads[0]]}
    if duo:
        names["guest"] = pretty[leads[1]]
    script = {
        "title": (info.get("title") or fallback or "Untitled script")[:160],
        "dek": str(info.get("dek") or "")[:600],
        "show_notes_md": info.get("notes") or "",
        "turns": out,
        "mode": "duo" if duo else "solo",
        "names": names,
        "imported": True,
        "extra_speakers": [pretty[key] for key in said if key not in leads],
    }
    script["words"] = spoken_words(script)
    return script


def read_script(text: str, fallback: str = "") -> dict | None:
    """The script in this text, or None when it does not look like one."""
    found = _from_json(text or "")
    if found:
        rows, top = found
        if len(rows) < 2 or not any(row["name"] != "Host" for row in rows):
            return None
        info = {"title": str(top.get("title") or ""), "dek": str(top.get("dek") or top.get("description") or ""), "notes": str(top.get("show_notes_md") or top.get("show_notes") or "")}
        return _finish(rows, info, fallback)
    rows, info = _collect(text or "")
    if info["speakers"]:
        rows = [row for row in rows if row["text"].strip()]
        spoken = sum(len(row["text"].split()) for row in rows)
        people = {_key(row["name"]) for row in rows}
        enough = len(rows) >= 2 if any(_ROLE.match(name) for name in people) else len(rows) >= 4 and len(people) >= 2
        # Meeting notes and articles have the odd "Name: text" line. A script is nearly all labelled.
        if not any(_ROLE.match(name) for name in people):
            # "Status: shipped" repeats too. People answer each other, in more than a word or two.
            sizes = sorted(len(row["text"].split()) for row in rows)
            switches = sum(1 for one, two in zip(rows, rows[1:]) if _key(one["name"]) != _key(two["name"]))
            enough = enough and sizes[len(sizes) // 2] >= 4 and switches * 2 >= len(rows) - 1
        if not enough or len(people) > 8 or spoken < 20 or info["loose"] > spoken * 0.35:
            return None
        return _finish(rows, info, fallback)
    # One voice and no labels: only a script when it carries cues or says so.
    says_so = re.search(r"\b(?:podcast|episode|audio) script\b|\bscript for (?:a |the )?(?:podcast|episode)\b", (text or "")[:400], re.I)
    if says_so and len(rows) >= 2 or info["cues"] >= 2 and re.search(r"[\[(](?:[^\])]*\b)?(?:music|sfx|intro|outro|jingle)\b", text or "", re.I):
        return _finish(rows, info, fallback)
    return None


def read_aloud(text: str, fallback: str = "") -> dict | None:
    """Any text as one voice, word for word. Paragraphs become turns and headings become sections."""
    rows: list[dict] = []
    info = {"title": ""}
    section = ""
    for block in re.split(r"\n\s*\n", text or ""):
        words: list[str] = []
        for raw in block.splitlines():
            marked = re.match(r"^\s*#{1,6}\s+(.+)$", raw)
            if marked:
                if words:
                    rows.append({"name": "Host", "section": section, "text": " ".join(words)})
                    words = []
                heading = _plain(marked[1])
                if not info["title"] and not rows:
                    info["title"] = heading
                else:
                    section = heading
            elif not re.fullmatch(r"[-=_*~\s]*", raw):
                words.append(_plain(raw))
        if words:
            rows.append({"name": "Host", "section": section, "text": " ".join(words)})
    return _finish(rows, info, fallback)

"""Golden prompts: with no steer, the writing prompts must stay byte for byte what they were.

Written for feature 005 before any prompt code changed. The strings in golden/prompts_005.json
were captured from the code as it stood then. Never edit them to make a test pass.

Regenerate-by-hand is deliberately not offered: if this test fails, fix the code.
"""

import json
import unittest
from pathlib import Path
from unittest import mock

from pdf_podcast import script

try:  # the notes code moved into notes.py in Task 1; patch its `complete` too once it exists
    from pdf_podcast import notes as _notes
except ImportError:  # pragma: no cover
    _notes = None

GOLDEN = Path(__file__).parent / "golden" / "prompts_005.json"
FOCUS = "How the deadlines moved."


def _sources() -> list[dict]:
    short = {
        "id": "s1",
        "kind": "pdf",
        "title": "Newsletter",
        "filename": "news.pdf",
        "source": "news.pdf",
        "text": "CONFIRMED The deadlines did not move.\n\nANNOUNCED A new rule starts in June.",
        "labels": ["CONFIRMED", "ANNOUNCED"],
        "included": True,
    }
    paragraphs = "\n\n".join(f"Paragraph {n} says something plain about the rule." for n in range(1, 400))
    long = {
        "id": "s2",
        "kind": "page",
        "title": "Long page",
        "filename": "",
        "source": "https://example.com/long",
        "text": paragraphs,
        "labels": [],
        "included": True,
    }
    return [short, long]


def _cards() -> list[dict]:
    return [
        {
            "source_id": "s1",
            "title": "Newsletter",
            "kind": "pdf",
            "claims": [{"text": "The deadlines did not move.", "status": "CONFIRMED"}],
            "does_not_say": "It says nothing on cost.",
            "disagreement": "Long page disagrees on the date.",
        },
        {
            "source_id": "s2",
            "title": "Long page",
            "kind": "page",
            "claims": [{"text": "The rule has a date.", "status": ""}],
            "does_not_say": "",
            "disagreement": "",
        },
    ]


def _fake(calls: list):
    def fake(model_id, system, prompt, schema, session_id):
        calls.append({"model": model_id, "system": system, "prompt": prompt, "session": session_id})
        ids = [line.split(": ", 1)[1] for line in prompt.splitlines() if line.startswith("source_id: ")]
        cards = [
            {
                "source_id": sid,
                "claims": [{"text": f"Claim from {sid}.", "status": ""}],
                "does_not_say": "",
                "disagreement": "",
            }
            for sid in ids
        ]
        return json.dumps({"cards": cards})

    return fake


def capture() -> dict:
    out: dict = {
        "SYSTEM": script.SYSTEM,
        "CARD_SYSTEM": script.CARD_SYSTEM,
        "SECTION_SYSTEM": script.SECTION_SYSTEM,
    }
    sources = _sources()
    cards = _cards()
    for tag, focus in (("focus", FOCUS), ("nofocus", "")):
        out[f"card_prompt_{tag}"] = script._card_prompt(sources, focus)
        for job, mode in (
            ("brief", "solo"),
            ("deep", "duo"),
            ("deep", "solo"),
            ("discussion", "duo"),
            ("debate", "duo"),
        ):
            out[f"script_prompt_{job}_{mode}_{tag}"] = script._script_prompt(job, mode, 6, focus, cards)
        turns = [{"speaker": "host", "section": "open", "text": "Hello."}]
        for job, mode in (("deep", "duo"), ("discussion", "duo"), ("brief", "solo")):
            out[f"section_prompt_{job}_{mode}_{tag}"] = script.section_prompt(job, mode, 6, focus, "open", cards, turns)
        calls: list = []
        patches = [mock.patch.object(script, "complete", _fake(calls))]
        if _notes is not None and hasattr(_notes, "complete"):
            patches.append(mock.patch.object(_notes, "complete", _fake(calls)))
        for patch in patches:
            patch.start()
        try:
            script.write_cards(sources, "fake-model", focus, "sess")
        finally:
            for patch in patches:
                patch.stop()
        out[f"write_cards_calls_{tag}"] = calls
    return out


class GoldenPromptTests(unittest.TestCase):
    def test_prompts_are_byte_for_byte_what_they_were(self):
        golden = json.loads(GOLDEN.read_text(encoding="utf-8"))
        now = capture()
        self.assertEqual(sorted(golden), sorted(now))
        for key in golden:
            with self.subTest(key=key):
                self.assertEqual(golden[key], now[key])

    def test_the_long_source_really_is_chunked(self):
        golden = json.loads(GOLDEN.read_text(encoding="utf-8"))
        self.assertGreaterEqual(len(golden["write_cards_calls_focus"]), 3)


if __name__ == "__main__":
    unittest.main()

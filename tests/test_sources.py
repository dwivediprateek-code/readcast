import unittest

from pdf_podcast.script import (
    align_cards,
    build_show_notes,
    cast_for,
    has_disagreement,
    require_shape,
    validate_script,
)
from pdf_podcast.store import source_from_extract


def _source(source_id, kind="pdf", title="Newsletter", text="CONFIRMED The deadlines did not move."):
    return {
        "id": source_id,
        "kind": kind,
        "title": title,
        "author": "",
        "filename": "",
        "source": title,
        "text": text,
        "word_count": 5,
        "labels": ["CONFIRMED"],
        "warnings": [],
        "included": True,
        "pages": "",
    }


class SourceTests(unittest.TestCase):
    def test_a_caption_is_its_own_kind(self):
        source = source_from_extract(
            {
                "title": "Daily brief",
                "text": "hello " * 50,
                "source": "https://youtu.be/abcdefghijk",
                "warnings": ["The text is a caption track. Treat it as a transcript, not as a checked article."],
                "word_count": 50,
            },
            source_id="caption00001",
        )
        self.assertEqual(source["kind"], "transcript")
        self.assertEqual(source["id"], "caption00001")

    def test_notes_name_the_source_and_the_claim(self):
        sources = [_source("s1", title="Weekly")]
        cards = [
            {
                "source_id": "s1",
                "claims": [{"text": "The deadlines did not move.", "status": "CONFIRMED"}],
                "does_not_say": "",
                "disagreement": "",
            }
        ]
        notes = build_show_notes(sources, cards)
        self.assertIn("Weekly (PDF)", notes)
        self.assertIn("The deadlines did not move.", notes)

    def test_invented_status_is_dropped(self):
        sources = [_source("s1", text="Amazon shipped a model.")]
        sources[0]["labels"] = []
        cards = align_cards(
            sources,
            [{"source_id": "s1", "claims": [{"text": "Amazon shipped a model.", "status": "CONFIRMED"}], "does_not_say": "", "disagreement": ""}],
        )
        self.assertEqual(cards[0]["claims"][0]["status"], "")

    def test_debate_needs_a_recorded_disagreement(self):
        self.assertFalse(has_disagreement([{"disagreement": ""}]))
        self.assertTrue(has_disagreement([{"disagreement": "The caption disputes the newsletter."}]))

    def test_one_source_stays_one_voice(self):
        self.assertEqual(cast_for("deep", [_source("s1")]), "solo")
        self.assertEqual(cast_for("deep", [_source("s1"), _source("s2")]), "duo")
        self.assertEqual(cast_for("brief", [_source("s1"), _source("s2")]), "solo")
        self.assertEqual(cast_for("debate", [_source("s1")]), "duo")

    def test_a_theme_name_is_kept(self):
        script = validate_script(
            {
                "title": "Issue",
                "dek": "",
                "show_notes_md": "",
                "turns": [
                    {"speaker": "host", "section": "The deadlines", "text": "The deadlines did not move."},
                    {"speaker": "host", "section": "The deadlines", "text": "Two to the power of one thousand is not enough."},
                ],
            },
            "solo",
        )
        self.assertEqual(script["turns"][0]["section"], "The deadlines")

    def test_deep_episode_needs_three_themes(self):
        script = {
            "title": "Issue",
            "turns": [
                {"speaker": "host", "section": "One", "text": "word " * 400},
                {"speaker": "host", "section": "Two", "text": "word " * 400},
            ],
        }
        with self.assertRaises(Exception):
            require_shape(script, "deep", 14)

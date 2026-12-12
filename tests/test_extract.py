import unittest
from pathlib import Path

from pdf_podcast.extract import clean_text, collapse_tracked, extract_pdf, section_labels
from pdf_podcast.mix import gap_seconds
from pdf_podcast.script import parse_script, require_shape, validate_script
from pdf_podcast.speak import pronounce, speech_chunks

PDF = Path(
    "/home/prateekdwivedi/.t3/userdata/attachments/"
    "0b655867-6f7e-404d-ba7a-8e46abb7615c-c0e9ff3f-1bda-440d-9a27-c5a980c2777b-pdf.pdf"
)


class CleanTests(unittest.TestCase):
    def test_single_letter_line_joins(self):
        self.assertEqual(collapse_tracked("P r a t e e k"), "Prateek")

    def test_mixed_tracking_is_left_alone(self):
        raw = "W H AT A C T U A L L Y"
        self.assertEqual(collapse_tracked(raw), raw)

    def test_repeated_header_and_page_line_drop(self):
        raw = "\f".join(
            [
                "WEEKLY\n\nThe deadlines did not move.\n\nPrateek Dwivedi Page 1 of 2",
                "WEEKLY\n\nCONFIRMED Amazon shipped a model.\n\nPrateek Dwivedi Page 2 of 2",
            ]
        )
        text = clean_text(raw)
        self.assertIn("deadlines did not move", text)
        self.assertIn("CONFIRMED", text)
        self.assertNotIn("Page 1 of 2", text)
        self.assertNotIn("Page 2 of 2", text)
        self.assertNotIn("WEEKLY", text)
        self.assertEqual(section_labels(text), ["CONFIRMED"])

    def test_real_newsletter_keeps_the_argument(self):
        if not PDF.exists():
            self.skipTest("sample PDF is not on this machine")
        result = extract_pdf(PDF)
        self.assertGreater(result["word_count"], 1500)
        self.assertIn("deadlines did not move", result["text"].lower())
        self.assertIn("2^1000", result["text"])
        self.assertNotIn("21000", result["text"])
        self.assertIn("CLAIM", result["labels"])
        self.assertIn("CONFIRMED", result["labels"])
        self.assertEqual(result["warnings"], [])


class ScriptTests(unittest.TestCase):
    def test_fenced_json_and_solo_forces_host(self):
        raw = """```json
        {"title":"Issue","dek":"A line.","show_notes_md":"Notes.","turns":[
          {"speaker":"guest","section":"open","text":"The deadlines did not move."},
          {"speaker":"host","section":"close","text":"Ask for the inventory."}
        ]}
        ```"""
        script = validate_script(parse_script(raw), "solo")
        self.assertTrue(all(turn["speaker"] == "host" for turn in script["turns"]))

    def test_duo_requires_a_guest(self):
        data = {
            "title": "Issue",
            "dek": "",
            "show_notes_md": "",
            "turns": [
                {"speaker": "host", "section": "a", "text": "One."},
                {"speaker": "host", "section": "b", "text": "Two."},
            ],
        }
        with self.assertRaises(Exception):
            validate_script(data, "duo")

    def test_pause_token_is_removed_and_deep_dive_becomes_essay(self):
        data = {
            "title": "Issue",
            "dek": "",
            "show_notes_md": "",
            "turns": [
                {"speaker": "host", "section": "intro", "text": "Both alarms overstated it. [pause]"},
                {"speaker": "host", "section": "deep dive", "text": "The deadlines did not move."},
            ],
        }
        script = validate_script(data, "solo")
        self.assertEqual(script["turns"][0]["section"], "open")
        self.assertNotIn("[pause]", script["turns"][0]["text"])
        self.assertEqual(script["turns"][1]["section"], "essay")

    def test_shape_rejects_a_short_memo(self):
        script = {
            "title": "Issue",
            "turns": [
                {"speaker": "host", "section": "open", "text": "word " * 30},
                {"speaker": "host", "section": "essay", "text": "word " * 30},
                {"speaker": "host", "section": "close", "text": "word " * 10},
            ],
        }
        with self.assertRaises(Exception):
            require_shape(script, "deep", 14)

    def test_gaps_open_the_essay_and_the_close(self):
        self.assertEqual(gap_seconds(None, "open"), 0.0)
        self.assertEqual(gap_seconds("headline", "headline"), 1.0)
        self.assertEqual(gap_seconds("headline", "essay"), 1.6)
        self.assertEqual(gap_seconds("essay", "essay"), 0.45)
        self.assertEqual(gap_seconds("essay", "close"), 1.6)

    def test_hard_acronyms_are_rewritten_for_speech(self):
        self.assertEqual(
            pronounce("ML-KEM and ML-DSA, CNSA 2.0. [pause]"),
            "em ell kem and em ell dee ess A, CNSA 2 point oh.",
        )

    def test_chunks_bundle_short_sentences(self):
        text = "One. Two. Three. " + ("word " * 90)
        chunks = speech_chunks(text, limit=40)
        self.assertGreaterEqual(len(chunks), 2)
        self.assertTrue(all(chunk.strip() for chunk in chunks))


if __name__ == "__main__":
    unittest.main()

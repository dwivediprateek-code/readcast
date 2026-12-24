"""Reading uploaded text files: encodings and byte-order marks (BUG-006, BUG-007)."""

import unittest

from pdf_podcast.import_script import read_script
from pdf_podcast.ingest import ingest_upload

SCRIPT = (
    "Alex: Welcome back to the show. Today we're talking about tidal energy.\n"
    "Sam: Right, and it's more interesting than most people think.\n"
    "Alex: So let's start with the basics. Twice a day, the ocean rises and falls.\n"
    "Sam: And engineers have been trying to catch that motion for a century.\n"
    "Alex: What's the biggest problem?\n"
    "Sam: Salt water. It eats everything.\n"
)


class TextUploadTests(unittest.TestCase):
    def test_byte_order_mark_is_not_part_of_the_text(self):
        bundle = ingest_upload("script.txt", b"\xef\xbb\xbf" + SCRIPT.encode())
        self.assertFalse(bundle["text"].startswith("\ufeff"))

    def test_script_with_byte_order_mark_keeps_its_first_line_and_hosts(self):
        bundle = ingest_upload("script.md", b"\xef\xbb\xbf" + SCRIPT.encode())
        script = read_script(bundle["text"])
        self.assertEqual(len(script["turns"]), 6)
        self.assertEqual(script["names"], {"host": "Alex", "guest": "Sam"})
        self.assertEqual(script["turns"][0]["text"], "Welcome back to the show. Today we're talking about tidal energy.")

    def test_windows_1252_text_is_read_without_replacement_marks(self):
        bundle = ingest_upload("notes.txt", "Café au lait – “nice”.".encode("cp1252"))
        self.assertIn("Café au lait – “nice”.", bundle["text"])
        self.assertNotIn("\ufffd", bundle["text"])

    def test_utf8_text_is_unchanged(self):
        bundle = ingest_upload("notes.txt", "日本語 and émigré 🎧".encode())
        self.assertIn("日本語 and émigré 🎧", bundle["text"])


if __name__ == "__main__":
    unittest.main()

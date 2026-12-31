"""A raised number is put back as a power without touching the same digits elsewhere (BUG-044)."""

import unittest
from unittest import mock

from pdf_podcast import extract


def bbox(*words):
    """What `pdftotext -bbox-layout` prints: each word with its box. A leading ^ is a raised, smaller word."""
    rows, x = [], 0.0
    for word in words:
        raised = word.startswith("^")
        word = word.lstrip("^")
        gap = 0 if raised else 9
        x += gap
        top, bottom = (8.0, 15.0) if raised else (10.0, 24.0)
        rows.append(f'<word xMin="{x:.2f}" yMin="{top}" xMax="{x + 6 * len(word):.2f}" yMax="{bottom}">{word}</word>')
        x += 6 * len(word)
    return "\n".join(rows)


class Powers(unittest.TestCase):
    def read(self, text, *words):
        def tool(args, **kwargs):
            return bbox(*words) if "-bbox-layout" in args else text

        with mock.patch("pdf_podcast.extract.subprocess.check_output", tool), mock.patch("pdf_podcast.extract.ocr_pdf", lambda path: ""):
            return extract.extract_pdf("x.pdf")["text"]

    def test_only_the_raised_one_changes(self):
        self.assertEqual(
            self.read("Up 51 percent in 2051, when 51 people and 151 dogs came.", "Up", "5", "^1", "percent", "in", "2051,", "when", "51", "people", "and", "151", "dogs", "came."),
            "Up 5^1 percent in 2051, when 51 people and 151 dogs came.",
        )

    def test_every_raised_one_changes(self):
        self.assertEqual(self.read("From 21000 to 21000 steps.", "From", "2", "^1000", "to", "2", "^1000", "steps."), "From 2^1000 to 2^1000 steps.")

    def test_when_the_two_readings_disagree_nothing_is_guessed(self):
        self.assertEqual(self.read("Then 51 and 51 and 51.", "Then", "51", "and", "5", "^1"), "Then 51 and 51 and 51.")


if __name__ == "__main__":
    unittest.main()

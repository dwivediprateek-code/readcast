"""A PDF that pdftotext can't open is the file's fault, said in words a member may see (BUG-003)."""

import shutil
import tempfile
import unittest
from pathlib import Path

from pdf_podcast.errors import is_public
from pdf_podcast.extract import extract_pdf
from pdf_podcast.ingest import ingest_upload


@unittest.skipUnless(shutil.which("pdftotext"), "pdftotext is not installed")
class DamagedPdfTests(unittest.TestCase):
    def test_damaged_pdf_is_a_plain_message(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "broken.pdf"
            path.write_bytes(b"%PDF-1.7\nthis is not really a pdf")
            with self.assertRaises(ValueError) as caught:
                extract_pdf(path)
        self.assertTrue(is_public(caught.exception))
        self.assertIn("could not be opened", str(caught.exception))
        self.assertNotIn("exit", str(caught.exception))

    def test_text_named_pdf_is_a_plain_message(self):
        with self.assertRaises(ValueError) as caught:
            ingest_upload("notes.pdf", b"hello")
        self.assertTrue(is_public(caught.exception))


if __name__ == "__main__":
    unittest.main()

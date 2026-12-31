"""A file that can't be read is the file's fault, said in words a member may see (BUG-003, BUG-041, BUG-043)."""

import io
import shutil
import subprocess
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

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


class SlowPdfTests(unittest.TestCase):
    """The PDF tools are given a time limit, and running out of it is not a crash."""

    def slow(self, *names):
        def out_of_time(args, kwargs):
            if any(str(args[0]) == name for name in names):
                raise subprocess.TimeoutExpired(args, kwargs["timeout"])

        def check_output(args, **kwargs):
            out_of_time(args, kwargs)
            return ""

        def run(args, **kwargs):
            out_of_time(args, kwargs)
            return mock.Mock(returncode=0, stdout="")

        return mock.patch.multiple("pdf_podcast.extract.subprocess", check_output=check_output, run=run)

    def test_reading_the_text_takes_too_long(self):
        with self.slow("pdftotext"), self.assertRaisesRegex(ValueError, "^This PDF took too long to read.$") as caught:
            extract_pdf(Path("x.pdf"))
        self.assertTrue(is_public(caught.exception))

    def test_reading_the_details_or_a_scan_takes_too_long(self):
        with self.slow("pdfinfo", "pdftoppm", "tesseract"), mock.patch("pdf_podcast.extract.shutil.which", lambda name: name):
            found = extract_pdf(Path("x.pdf"))
        self.assertEqual((found["text"], len(found["warnings"])), ("", 1))


class DamagedArchiveTests(unittest.TestCase):
    """EPUB and Word files are zip files. One can open and still be broken, or locked, inside."""

    def archive(self, name):
        out = io.BytesIO()
        with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as made:
            made.writestr(name, "<p>" + "hello world " * 400 + "</p>")
        return bytearray(out.getvalue())

    def test_plain_words(self):
        for filename, inside, said in (("a.epub", "a.xhtml", "That EPUB could not be opened."), ("a.docx", "word/document.xml", "That Word document could not be opened.")):
            broken = self.archive(inside)
            for at in range(len(inside) + 32, len(inside) + 44):
                broken[at] ^= 0xFF
            locked = self.archive(inside)
            locked[6] |= 1
            locked[locked.index(b"PK\x01\x02") + 8] |= 1
            for what, data in (("broken", broken), ("locked", locked)):
                with self.subTest(filename=filename, what=what):
                    with self.assertRaises(ValueError) as caught:
                        ingest_upload(filename, bytes(data))
                    self.assertEqual(str(caught.exception), said)
                    self.assertTrue(is_public(caught.exception))


if __name__ == "__main__":
    unittest.main()

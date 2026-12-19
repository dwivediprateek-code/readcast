"""Phase 3–5: cues, long sources, text and EPUB, feed, and the scan warning."""

import io
import json
import os
import tempfile
import unittest
import zipfile
from pathlib import Path

import numpy as np

from pdf_podcast import store
from pdf_podcast.extract import scan_warning
from pdf_podcast.ingest import english_caption, read_epub, text_document
from pdf_podcast.music import SR, arrange
from pdf_podcast.publish import chapters_document, rss_xml
from pdf_podcast.script import merge_chunk_cards, text_chunks
from pdf_podcast.store import backfill_duration, source_from_extract


class Phase35Tests(unittest.TestCase):
    def test_music_sits_beside_the_voice(self):
        tone = np.full(SR // 2, 0.2, np.float32)
        audio, chapters = arrange([("open", tone), ("essay", tone.copy())], music=True)
        self.assertEqual(audio.ndim, 1)
        self.assertGreater(chapters[0]["start"], 0.4)
        start = int(chapters[0]["turns"][0]["start"] * SR)
        self.assertTrue(np.allclose(audio[start : start + len(tone)], tone))
        self.assertGreater(start, int(1.5 * SR))
        end = int(chapters[-1]["turns"][-1]["end"] * SR)
        self.assertGreater(len(audio), end + int(0.8 * SR))
        self.assertGreater(float(np.max(np.abs(audio[: start - int(0.15 * SR)]))), 0.05)
        self.assertEqual(chapters[0]["turns"][0]["index"], 0)
        self.assertEqual(chapters[1]["turns"][0]["index"], 1)

    def test_chunks_cover_the_text(self):
        text = ("alpha " * 3000).strip()
        parts = text_chunks(text, size=4000)
        self.assertGreater(len(parts), 1)
        self.assertTrue(all(len(part) <= 4000 for part in parts))
        self.assertIn("alpha", "".join(parts))

    def test_chunk_notes_keep_one_card(self):
        source = {"id": "s1", "title": "Long", "kind": "text"}
        card = merge_chunk_cards(
            source,
            [
                {"claims": [{"text": "Same claim", "status": ""}], "does_not_say": "No dates.", "disagreement": ""},
                {"claims": [{"text": "Same claim", "status": ""}, {"text": "Second claim", "status": ""}], "does_not_say": "", "disagreement": "They differ."},
            ],
        )
        self.assertEqual(card["source_id"], "s1")
        self.assertEqual([item["text"] for item in card["claims"]], ["Same claim", "Second claim"])
        self.assertIn("No dates.", card["does_not_say"])
        self.assertIn("They differ.", card["disagreement"])

    def test_translated_caption_is_accepted(self):
        info = {
            "subtitles": {},
            "automatic_captions": {
                "fr": [{"ext": "vtt", "url": "https://www.youtube.com/api/timedtext?lang=fr&tlang=en&fmt=vtt"}],
            },
        }
        url, ext = english_caption(info)
        self.assertEqual(ext, "vtt")
        self.assertIn("tlang=en", url)
        self.assertEqual(english_caption({"automatic_captions": {"fr": [{"ext": "vtt", "url": "https://example.com/fr.vtt"}]}}), ("", ""))

    def test_epub_and_pasted_text(self):
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w") as archive:
            archive.writestr(
                "book.opf",
                """<?xml version="1.0"?><package>
                <metadata><dc:title>Tiny Book</dc:title></metadata>
                <manifest>
                  <item id="c1" href="c1.xhtml" media-type="application/xhtml+xml"/>
                </manifest>
                <spine><itemref idref="c1"/></spine></package>""",
            )
            archive.writestr("c1.xhtml", "<html><body><p>A claim from the book.</p></body></html>")
        title, text = read_epub(buffer.getvalue())
        self.assertEqual(title, "Tiny Book")
        self.assertIn("A claim from the book.", text)
        pasted = text_document("Notes", "word " * 50, "pasted.txt")
        source = source_from_extract(pasted, "pasted.txt")
        self.assertEqual(source["kind"], "text")
        self.assertGreater(source["word_count"], 40)

    def test_feed_points_at_the_episode(self):
        xml = rss_xml(
            "http://100.86.131.2:8020",
            "http://100.86.131.2:8020/feed/SECRET",
            [{"id": "a" * 32, "title": "A & B", "description": "Dek", "created": "2026-12-06T12:00:00+00:00", "bytes": 12}],
        )
        self.assertIn("http://100.86.131.2:8020/feed/SECRET/episodes/" + "a" * 32 + "/audio", xml)
        self.assertIn("<link>http://100.86.131.2:8020/</link>", xml)
        self.assertNotIn("/api/episodes/", xml)
        self.assertIn("A &amp; B", xml)
        self.assertIn("chapters.json", xml)
        self.assertEqual(chapters_document([{"title": "Open", "start": 0}])["chapters"][0]["startTime"], 0)

    def test_scan_warning_names_tesseract_when_it_is_missing(self):
        self.assertTrue("tesseract" in scan_warning().lower() or "Tesseract" in scan_warning())

    def test_backfill_keeps_a_duration_that_is_already_stored(self):
        episode_id = "a" * 32
        previous = os.environ.get("PDF_PODCAST_HOME")
        with tempfile.TemporaryDirectory() as tmp:
            os.environ["PDF_PODCAST_HOME"] = tmp
            try:
                with store.account_scope("0" * 16):
                    folder = store.new_episode_dir(episode_id)
                    (folder / "episode.mp3").write_bytes(b"not an mp3")
                    (folder / "meta.json").write_text(json.dumps({"id": episode_id, "duration": 12.5}), encoding="utf-8")
                    self.assertEqual(backfill_duration(), [])
                    kept = json.loads((folder / "meta.json").read_text(encoding="utf-8"))
                    self.assertEqual(kept["duration"], 12.5)
                    (folder / "meta.json").write_text(json.dumps({"id": episode_id}), encoding="utf-8")
                    self.assertEqual(backfill_duration(), [])
                    untouched = json.loads((folder / "meta.json").read_text(encoding="utf-8"))
                    self.assertNotIn("duration", untouched)
            finally:
                if previous is None:
                    os.environ.pop("PDF_PODCAST_HOME", None)
                else:
                    os.environ["PDF_PODCAST_HOME"] = previous

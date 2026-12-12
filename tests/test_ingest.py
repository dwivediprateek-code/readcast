import json
import unittest

from pdf_podcast.ingest import (
    check_public_url,
    english_caption,
    html_to_text,
    json3_to_text,
    vtt_to_text,
    youtube_id,
)
from pdf_podcast.script import SYSTEM


class IngestTests(unittest.TestCase):
    def test_youtube_ids(self):
        self.assertEqual(youtube_id("https://youtu.be/n9X9Lbudu9M"), "n9X9Lbudu9M")
        self.assertEqual(youtube_id("https://www.youtube.com/watch?v=n9X9Lbudu9M&t=3"), "n9X9Lbudu9M")
        self.assertEqual(youtube_id("https://m.youtube.com/shorts/abcdefghijk"), "abcdefghijk")
        self.assertEqual(youtube_id("https://www.youtube.com/embed/abcdefghijk"), "abcdefghijk")
        self.assertEqual(youtube_id("https://www.youtube.com/live/abcdefghijk"), "abcdefghijk")
        self.assertEqual(youtube_id("https://music.youtube.com/watch?v=abcdefghijk"), "abcdefghijk")
        self.assertEqual(youtube_id("https://example.com/watch?v=nope"), "")

    def test_private_links_are_refused(self):
        blocked = [
            "http://localhost/x",
            "http://127.0.0.1/a",
            "http://10.0.0.5/",
            "http://192.168.1.1/a",
            "http://169.254.1.1/",
            "http://[::1]/",
            "http://printer.local/a",
            "http://box.internal/a",
            "file:///tmp/x",
            "not a url",
        ]
        for url in blocked:
            with self.subTest(url=url):
                with self.assertRaises(ValueError):
                    check_public_url(url)
        self.assertEqual(check_public_url("https://example.com/a"), "https://example.com/a")

    def test_captions_drop_timestamps_and_repeats(self):
        vtt = """WEBVTT
Kind: captions
Language: en

1
00:00:00.000 --> 00:00:01.000
Hello there

2
00:00:01.000 --> 00:00:02.000
Hello there

00:00:02.000 --> 00:00:03.000
<c>Next line</c>
"""
        self.assertEqual(vtt_to_text(vtt), "Hello there Next line")

    def test_english_caption_prefers_native_vtt(self):
        info = {
            "subtitles": {},
            "automatic_captions": {
                "en": [
                    {"ext": "vtt", "url": "https://www.youtube.com/api/timedtext?lang=bn&tlang=en&fmt=vtt"},
                    {"ext": "json3", "url": "https://www.youtube.com/api/timedtext?lang=en&fmt=json3"},
                    {"ext": "vtt", "url": "https://www.youtube.com/api/timedtext?lang=en&fmt=vtt"},
                ]
            },
        }
        url, ext = english_caption(info)
        self.assertEqual(ext, "vtt")
        self.assertIn("lang=en", url)
        self.assertNotIn("tlang", url)

    def test_manual_english_beats_automatic(self):
        info = {
            "subtitles": {"en": [{"ext": "vtt", "url": "https://example.com/manual.vtt"}]},
            "automatic_captions": {"en": [{"ext": "vtt", "url": "https://example.com/auto.vtt?lang=en"}]},
        }
        url, ext = english_caption(info)
        self.assertEqual(url, "https://example.com/manual.vtt")
        self.assertEqual(ext, "vtt")
        self.assertEqual(english_caption({}), ("", ""))

    def test_json3_drops_repeated_cues(self):
        raw = json.dumps(
            {
                "events": [
                    {"segs": [{"utf8": "Hello"}]},
                    {"segs": [{"utf8": "Hello"}]},
                    {"segs": [{"utf8": " there"}]},
                ]
            }
        )
        self.assertEqual(json3_to_text(raw), "Hello there")
        self.assertEqual(json3_to_text("not json"), "")

    def test_html_skips_scripts(self):
        html = "<html><script>secret()</script><p>Visible claim.</p><style>.x{}</style></html>"
        self.assertEqual(html_to_text(html), "Visible claim.")

    def test_web_sources_do_not_invent_labels(self):
        self.assertIn("do not invent status labels", SYSTEM)

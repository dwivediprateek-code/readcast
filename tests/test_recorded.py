"""The recording keeps its own words when the script moves on, and the page files are served safely."""

import os
import shutil
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

from pdf_podcast import store
from pdf_podcast.publish import write_cover
from pdf_podcast.server import Handler


def _script(*lines):
    return {"title": "T", "dek": "", "turns": [{"speaker": s, "section": c, "text": t} for s, c, t in lines]}


class QuietHandler(Handler):
    def log_message(self, fmt, *args):
        pass


class RecordedTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="readout-test-"))
        os.environ["PDF_PODCAST_HOME"] = str(self.tmp)
        self.id = store.new_id()
        store.save_meta(self.id, {"id": self.id, "status": "done"})
        self.first = _script(("host", "Open", "One two."), ("guest", "Open", "Three."), ("host", "Close", "Four."))
        store.save_script(self.id, self.first)

    def tearDown(self):
        os.environ.pop("PDF_PODCAST_HOME", None)
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _record(self):
        (store.episode_dir(self.id) / "episode.mp3").write_bytes(b"x")

    def test_without_audio_nothing_is_stale(self):
        store.save_script(self.id, _script(("host", "Open", "New."), ("host", "Open", "Two.")))
        self.assertFalse(store.public_view(self.id)["stale"])
        self.assertIsNone(store.public_view(self.id)["recorded"])

    def test_an_edit_keeps_the_recorded_words(self):
        self._record()
        self.assertFalse(store.public_view(self.id)["stale"])
        edited = _script(("host", "Open", "Changed."), ("guest", "Open", "Three."), ("host", "Close", "Four."))
        store.save_script(self.id, edited)
        view = store.public_view(self.id)
        self.assertTrue(view["stale"])
        self.assertEqual(view["recorded"]["turns"], self.first["turns"])
        store.save_script(self.id, _script(("host", "Open", "Again."), ("guest", "Open", "Three.")))
        self.assertEqual(store.load_recorded(self.id)["turns"], self.first["turns"])

    def test_undoing_the_edit_is_not_stale(self):
        self._record()
        store.save_script(self.id, _script(("host", "Open", "Changed."), ("guest", "Open", "Three.")))
        store.save_script(self.id, self.first)
        self.assertFalse(store.public_view(self.id)["stale"])

    def test_shape_counts_sections(self):
        self.assertEqual(store.episode_shape(self.first), [["h", 8, 0], ["g", 6, 0], ["h", 5, 1]])
        self.assertEqual(store.episode_shape(None), [])

    def test_cover_is_drawn_for_any_title(self):
        from PIL import Image

        for title in ("", "Short", "A very long title " * 12):
            path = self.tmp / "cover.png"
            write_cover(path, title, None, store.episode_shape(self.first), self.id)
            with Image.open(path) as image:
                self.assertEqual(image.size, (1400, 1400))

    def test_static_stays_in_its_folder(self):
        httpd = ThreadingHTTPServer(("127.0.0.1", 0), QuietHandler)
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        base = f"http://127.0.0.1:{httpd.server_port}"
        try:
            with urllib.request.urlopen(base + "/static/app.js") as response:
                self.assertIn("javascript", response.headers["Content-Type"])
            for path in ("/static/../server.py", "/static/%2e%2e/server.py", "/static//etc/passwd", "/static/nope.js"):
                with self.assertRaises(urllib.error.HTTPError) as caught:
                    urllib.request.urlopen(base + path)
                self.assertEqual(caught.exception.code, 404)
                caught.exception.close()
        finally:
            httpd.shutdown()
            httpd.server_close()


if __name__ == "__main__":
    unittest.main()

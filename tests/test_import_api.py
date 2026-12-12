"""Scripts that arrive finished, over HTTP."""

import json
import os
import shutil
import tempfile
import threading
import unittest
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

from pdf_podcast import store
from pdf_podcast.server import Handler

SCRIPT = "# Prep Room\n\nHosts: NINA and SAM\n\n" + "\n\n".join(
    ["NINA: Welcome to the show, it is good to have you here.", "SAM: Good to be here, as it is every single week.", "NINA: Shall we get going with it?", "SAM: Yes, let us begin at the beginning."]
)


class QuietHandler(Handler):
    def log_message(self, fmt, *args):
        pass


class ImportApiTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="readout-test-"))
        os.environ["PDF_PODCAST_HOME"] = str(self.tmp)
        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), QuietHandler)
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    def tearDown(self):
        self.httpd.shutdown()
        self.httpd.server_close()
        os.environ.pop("PDF_PODCAST_HOME", None)
        shutil.rmtree(self.tmp, ignore_errors=True)

    def call(self, method, path, body):
        request = urllib.request.Request(
            f"http://127.0.0.1:{self.httpd.server_port}{path}", json.dumps(body).encode(), {"Content-Type": "application/json"}, method=method
        )
        with urllib.request.urlopen(request) as response:
            return json.load(response)

    def test_a_pasted_script_is_ready_to_record(self):
        view = self.call("POST", "/api/episodes", {"text": SCRIPT, "title": "Prep Room"})
        self.assertEqual((view["status"], view["mode"], view["title"]), ("script_ready", "duo", "Prep Room"))
        self.assertEqual(view["script"]["names"], {"host": "Nina", "guest": "Sam"})
        self.assertTrue(view["sources"][0]["is_script"])
        view["script"]["turns"][0]["text"] = "Edited."
        saved = self.call("PUT", f"/api/episodes/{view['id']}/script", view["script"])
        self.assertEqual(saved["script"]["names"]["guest"], "Sam")
        self.assertTrue(saved["script"]["imported"])

    def test_an_article_still_waits_to_be_written(self):
        view = self.call("POST", "/api/episodes", {"text": "One paragraph here.\n\nAnother paragraph there.", "title": "Essay"})
        self.assertEqual((view["status"], view["script"]), ("ready", None))
        read = self.call("POST", f"/api/episodes/{view['id']}/script/import", {"source_id": view["sources"][0]["id"]})
        self.assertEqual([turn["text"] for turn in read["script"]["turns"]], ["One paragraph here.", "Another paragraph there."])
        self.assertEqual(read["mode"], "solo")

    def test_importing_keeps_the_old_script(self):
        view = self.call("POST", "/api/episodes", {"text": SCRIPT, "title": "x"})
        self.call("POST", f"/api/episodes/{view['id']}/script/import", {"source_id": view["sources"][0]["id"]})
        self.assertEqual(len(store.list_script_versions(view["id"])), 1)


if __name__ == "__main__":
    unittest.main()

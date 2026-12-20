"""Tests for the restart recovery, delete, and range helpers added in the hygiene pass."""

import json
import os
import shutil
import tempfile
import unittest
import uuid
from pathlib import Path

from pdf_podcast import store
from tests.scope import enter_account
from pdf_podcast.server import parse_range


class ParseRangeTests(unittest.TestCase):
    def test_plain_span(self):
        self.assertEqual(parse_range("bytes=0-99", 1000), (0, 99))

    def test_open_end(self):
        self.assertEqual(parse_range("bytes=900-", 1000), (900, 999))

    def test_suffix(self):
        self.assertEqual(parse_range("bytes=-500", 1000), (500, 999))

    def test_end_clamps_to_size(self):
        self.assertEqual(parse_range("bytes=0-99999", 1000), (0, 999))

    def test_no_header_is_full_file(self):
        self.assertIsNone(parse_range(None, 1000))

    def test_garbage_is_full_file(self):
        for header in ("bytes=abc", "items=0-1", "bytes=200-100", "bytes=0-10,20-30", "bytes="):
            self.assertIsNone(parse_range(header, 1000), header)

    def test_start_past_size_is_full_file(self):
        self.assertIsNone(parse_range("bytes=5000-", 1000))


class StoreTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="readout-test-"))
        os.environ["PDF_PODCAST_HOME"] = str(self.tmp)
        enter_account(self)

    def tearDown(self):
        os.environ.pop("PDF_PODCAST_HOME", None)
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _make(self, episode_id, meta):
        folder = store.new_episode_dir(episode_id)
        (folder / "meta.json").write_text(json.dumps(meta), encoding="utf-8")
        return folder

    def test_delete_removes_the_folder(self):
        episode_id = uuid.uuid4().hex
        folder = self._make(episode_id, {"id": episode_id, "status": "done"})
        store.delete_episode(episode_id)
        self.assertFalse(folder.exists())

    def test_delete_refuses_a_stranger(self):
        with self.assertRaises(ValueError):
            store.delete_episode("nope")

    def test_delete_twice_is_unknown(self):
        episode_id = uuid.uuid4().hex
        self._make(episode_id, {"id": episode_id, "status": "done"})
        store.delete_episode(episode_id)
        with self.assertRaises(ValueError):
            store.delete_episode(episode_id)

    def test_stuck_jobs_are_recovered(self):
        stuck_a = uuid.uuid4().hex
        stuck_b = uuid.uuid4().hex
        done = uuid.uuid4().hex
        self._make(stuck_a, {"id": stuck_a, "status": "scripting"})
        self._make(stuck_b, {"id": stuck_b, "status": "rendering"})
        self._make(done, {"id": done, "status": "done"})
        touched = store.interrupt_stuck()
        self.assertEqual(sorted(touched), sorted([stuck_a, stuck_b]))
        for episode_id in (stuck_a, stuck_b):
            meta = json.loads((store.episode_dir(episode_id) / "meta.json").read_text())
            self.assertEqual(meta["status"], "error")
            self.assertIn("restarted", meta["error"])
        meta = json.loads((store.episode_dir(done) / "meta.json").read_text())
        self.assertEqual(meta["status"], "done")

    def test_recovery_is_quiet_when_nothing_is_stuck(self):
        self._make(uuid.uuid4().hex, {"status": "ready"})
        self.assertEqual(store.interrupt_stuck(), [])


class BurstOfConnectionsTests(unittest.TestCase):
    def test_fifteen_people_arriving_at_the_same_moment_are_all_let_in(self):
        """A burst must be answered, never reset: the listen queue holds a whole burst, not the stdlib's five."""
        import socket

        from pdf_podcast.server import Handler, ReadcastServer

        httpd = ReadcastServer(("127.0.0.1", 0), Handler)  # listening, but nobody is accepting yet: every arrival waits in the queue
        self.addCleanup(httpd.server_close)
        arrivals = []
        self.addCleanup(lambda: [s.close() for s in arrivals])
        for n in range(15):
            sock = socket.socket()
            arrivals.append(sock)
            sock.settimeout(1.0)
            try:
                sock.connect(("127.0.0.1", httpd.server_port))
            except OSError as exc:
                self.fail(f"arrival {n + 1} of 15 was not let in: {exc!r}")


if __name__ == "__main__":
    unittest.main()

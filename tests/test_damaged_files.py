"""One damaged file never takes the rest down: a damaged episode on the shelf (BUG-027), a cut-short recording cache (BUG-026)."""

import contextlib
import io
import unittest
from unittest import mock

from pdf_podcast import store
from pdf_podcast.accounts import Accounts
from pdf_podcast.server import _start_up_passes
from tests.test_script_saves import SaveCase

PLAIN = "This episode's files are damaged and can't be read."


class DamagedEpisode(SaveCase):
    def damage(self, text):
        self.bad = self.make_episode()
        (store.episode_dir(self.bad) / "meta.json").write_text(text)

    def shelf(self):
        with contextlib.redirect_stderr(io.StringIO()):
            return {row["id"]: row for row in self.client.call("GET", "/api/episodes")["episodes"]}

    def test_the_other_episodes_still_show(self):
        for text in ("", '{"title": "Cut sh', "null", "[]"):
            with self.subTest(text=text):
                self.damage(text)
                rows = self.shelf()
                self.assertEqual(rows[self.eid]["title"], "Ep")
                self.assertEqual((rows[self.bad]["title"], rows[self.bad]["status"], rows[self.bad]["audio"]), ("An episode that can't be read", "error", False))

    def test_opening_it_says_so_and_it_can_be_deleted(self):
        self.damage("")
        reply = self.client.request("GET", f"/api/episodes/{self.bad}")
        self.assertEqual((reply.status, reply.json()["error"]), (500, PLAIN))
        reply = self.client.request("POST", f"/api/episodes/{self.bad}/render", {})
        self.assertEqual((reply.status, reply.json()["error"]), (500, PLAIN))
        self.assertEqual(self.client.request("DELETE", f"/api/episodes/{self.bad}").status, 200)
        self.assertNotIn(self.bad, self.shelf())

    def test_a_start_still_frees_the_episodes_that_were_working(self):
        self.damage("")
        store.update_meta(self.eid, status="rendering")
        (store.episode_dir(self.make_episode()) / "sources.json").write_text('[{"id": "s1", "tit')
        with contextlib.redirect_stderr(io.StringIO()), contextlib.redirect_stdout(io.StringIO()), mock.patch("pdf_podcast.server.spawn"):
            _start_up_passes(Accounts(self.auth_dir))
        self.assertEqual(store.load_meta(self.eid)["status"], "error")


del SaveCase

if __name__ == "__main__":
    unittest.main()

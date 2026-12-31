"""What a request says is checked before any work starts, and refused in plain words (BUG-032, BUG-033)."""

import unittest
from unittest import mock

from pdf_podcast import jobs, store
from tests.test_script_saves import SaveCase

LENGTH = "Length must be between 2 and 30 minutes."


class LengthTests(SaveCase):
    def write(self, minutes):
        with mock.patch("pdf_podcast.episode_jobs.spawn") as spawned:
            reply = self.client.request("POST", f"/api/episodes/{self.eid}/script", {"minutes": minutes, "job": "deep"})
        jobs.release(self.eid)
        return reply, spawned

    def test_a_length_that_makes_no_sense_starts_nothing(self):
        for minutes in ([5], {"a": 1}, "abc", 0, True, 1, 31, 9999, -4, float("inf")):
            with self.subTest(minutes=minutes):
                reply, spawned = self.write(minutes)
                self.assertEqual((reply.status, reply.json()), (400, {"error": LENGTH}))
                spawned.assert_not_called()
                self.assertEqual(store.load_meta(self.eid)["status"], "script_ready")

    def test_a_length_that_does(self):
        for minutes, taken in ((None, 14), ("", 14), (2, 2), ("30", 30), (7.0, 7)):
            with self.subTest(minutes=minutes):
                reply, spawned = self.write(minutes)
                self.assertEqual(reply.status, 202)
                self.assertEqual(spawned.call_args.args[4], taken)


class BodyTests(SaveCase):
    def test_text_that_is_not_utf_8_is_not_json(self):
        reply = self.client.request("PUT", f"/api/episodes/{self.eid}", raw=b'{"title": "Caf\xe9"}', headers={"Content-Type": "application/json"})
        self.assertEqual((reply.status, reply.json()), (400, {"error": "The request was not JSON."}))

    def test_half_an_emoji_does_not_stop_a_save(self):
        reply = self.client.request("PUT", f"/api/episodes/{self.eid}", raw=b'{"title": "Tea \\ud83d time"}', headers={"Content-Type": "application/json"})
        self.assertEqual((reply.status, reply.json()["title"]), (200, "Tea ? time"))
        reply = self.client.request("PUT", f"/api/episodes/{self.eid}", raw=b'{"title": "Tea \\ud83c\\udfa7"}', headers={"Content-Type": "application/json"})
        self.assertEqual(reply.json()["title"], "Tea \U0001f3a7")


del SaveCase

if __name__ == "__main__":
    unittest.main()

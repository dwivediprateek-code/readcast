"""The server checks a recording's pace and voices itself (BUG-004)."""

import json
import unittest

from pdf_podcast import store
from pdf_podcast.voices import pace
from tests.test_limits import RouteCase


class PaceTests(unittest.TestCase):
    def test_pace_keeps_the_spoken_range(self):
        self.assertEqual(pace(None), 1.0)
        self.assertEqual(pace(""), 1.0)
        self.assertEqual(pace("1.15"), 1.15)
        self.assertEqual(pace(5), 1.3)
        self.assertEqual(pace(0.1), 0.8)

    def test_pace_refuses_what_is_not_a_number(self):
        for bad in ("nan", "NaN", "inf", "-inf", float("nan"), "fast", [1], {"a": 1}, True):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                pace(bad)


class RenderInputRouteTests(RouteCase):
    def test_a_pace_that_is_not_a_number_is_a_400_and_saves_nothing(self):
        with self.quick_render():
            reply = self.post("/render", {"speed": "nan"})
        self.assertEqual(reply.status, 400, reply.body[:200])
        with self.in_scope(self.sam):
            self.assertNotIn("speed", store.load_meta(self.theirs))
        view = self.member.request("GET", f"/api/episodes/{self.theirs}")
        json.loads(view.body, parse_constant=lambda name: self.fail(f"{name} in the episode's JSON"))

    def test_a_pace_out_of_range_is_saved_as_the_pace_used(self):
        with self.quick_render():
            self.assertEqual(self.post("/render", {"speed": 9}).status, 202)
            self.wait_idle()
        with self.in_scope(self.sam):
            self.assertEqual(store.load_meta(self.theirs)["speed"], 1.3)

    def test_an_unknown_voice_is_a_400_before_any_work_starts(self):
        with self.quick_render():
            reply = self.post("/render", {"host_voice": "../../etc/passwd"})
        self.assertEqual(reply.status, 400, reply.body[:200])
        with self.in_scope(self.sam):
            self.assertEqual(store.load_meta(self.theirs)["status"], "script_ready")

    def test_record_straight_away_checks_the_pace_too(self):
        reply = self.post("/script", {"job": "brief", "record": {"speed": "inf"}})
        self.assertEqual(reply.status, 400, reply.body[:200])
        self.assertEqual(self.used()["scripts"]["used"], 0)


if __name__ == "__main__":
    unittest.main()

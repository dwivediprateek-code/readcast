"""Word times line up with the words on the page."""

import json
import shutil
import tempfile
import unittest
from pathlib import Path

from pdf_podcast import timing
from pdf_podcast.speak import spoken_tokens, word_times


class WordTimeTests(unittest.TestCase):
    def test_one_time_for_every_word_shown(self):
        text = "Use ML-KEM now [pause] — it works."
        spoken = [["Use", 0.1, 0.3], ["em", 0.3, 0.5], ["ell", 0.5, 0.7], ["kem", 0.7, 1.0], ["now", 1.0, 1.4], ["—", None, None], ["it", 1.6, 1.7], ["works.", 1.7, 2.2]]
        times = word_times(text, spoken, 2.5)
        self.assertEqual(spoken_tokens(text), ["Use", "ML-KEM", "now", "—", "it", "works."])
        self.assertEqual(times, [[0.1, 0.3], [0.3, 1.0], [1.0, 1.4], [1.4, 1.6], [1.6, 1.7], [1.7, 2.2]])

    def test_times_never_run_backwards(self):
        times = word_times("a b c d", [["a", 0.5, 0.6], ["c", 0.4, 0.5]], 1.0)
        starts = [start for start, _ in times]
        self.assertEqual(starts, sorted(starts))
        self.assertTrue(all(end >= start for start, end in times))

    def test_nothing_spoken_still_counts_the_words(self):
        self.assertEqual(len(word_times("one two three", [], 3.0)), 3)
        self.assertEqual(word_times("", [], 1.0), [])

    def test_cues_that_do_not_fit_are_refused(self):
        turns = [{"section": "a"}, {"section": "a"}, {"section": "b"}]
        lengths = [2.0, 3.0, 1.0]
        good = [{"start": 0, "end": 2}, {"start": 2.45, "end": 5.45}, {"start": 6.15, "end": 7.15}]
        self.assertEqual(timing._place(turns, lengths, good, 7.15), good)
        self.assertIsNone(timing._place(turns, lengths, [{"start": 0, "end": 9}] * 3, 7.15))
        placed = timing._place(turns, lengths, [], 7.15)
        self.assertEqual([round(cue["start"], 2) for cue in placed], [0, 2.45, 6.15])
        self.assertIsNone(timing._place(turns, lengths, [], 30.0))

    def test_saved_times_expire_with_the_recording(self):
        import os

        folder = Path(tempfile.mkdtemp(prefix="readout-test-"))
        self.addCleanup(shutil.rmtree, folder)
        (folder / "episode.wav").write_bytes(b"x")
        timing.save_words(folder, [{"start": 10, "end": 11}], [[[0.25, 0.5]]])
        self.assertEqual(timing._cached(folder), {"turns": [{"start": 10.0, "end": 11.0, "words": [[10.25, 10.5]]}]})
        os.utime(folder / "episode.wav", ns=(1, 1))
        self.assertIsNone(timing._cached(folder))


if __name__ == "__main__":
    unittest.main()

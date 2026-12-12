import unittest

import numpy as np

from pdf_podcast.music import SR, arrange, bed


class ArrangeTests(unittest.TestCase):
    def test_voice_stays_dry_and_mono(self):
        tone = np.full(SR // 2, 0.2, np.float32)
        audio, chapters = arrange(
            [
                ("open", tone),
                ("headline", tone.copy()),
                ("headline", tone.copy()),
                ("essay", tone.copy()),
                ("close", tone.copy()),
            ]
        )
        self.assertEqual(audio.ndim, 1)
        self.assertEqual(
            [chapter["title"] for chapter in chapters],
            ["Open", "Headlines", "Essay", "Close"],
        )
        self.assertEqual(chapters[0]["start"], 0.0)
        self.assertTrue(np.allclose(audio[: len(tone)], tone))
        self.assertAlmostEqual(chapters[1]["start"], 0.5 + 0.7, delta=0.02)
        self.assertAlmostEqual(chapters[2]["start"], 0.5 + 0.7 + 0.5 + 0.45 + 0.5 + 0.7, delta=0.02)

    def test_bed_survives_a_short_tail(self):
        n = int(1.6 * SR) + 360
        self.assertEqual(len(bed(n)), n)

    def test_empty_episode_is_silent(self):
        audio, chapters = arrange([])
        self.assertEqual(audio.ndim, 1)
        self.assertEqual(chapters, [])
        self.assertTrue(np.all(audio == 0))

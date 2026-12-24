"""Stop is heard inside one long line, between its speech chunks, not only between lines (BUG-017)."""

import unittest
from types import SimpleNamespace
from unittest import mock

import numpy as np

from pdf_podcast import speak


class Stopped(Exception):
    pass


class StopInsideALineTests(unittest.TestCase):
    def test_a_stop_between_chunks_ends_the_line_early(self):
        spoken = []

        def pipeline(chunk, voice, speed, model):
            spoken.append(chunk)
            yield SimpleNamespace(audio=np.zeros(240, dtype=np.float32), tokens=[], pred_dur=None)

        checks = []

        def check():
            checks.append(1)
            if len(checks) == 2:
                raise Stopped()

        token = speak.between_chunks.set(check)
        try:
            with mock.patch.object(speak, "_pipeline", lambda lang: pipeline), mock.patch.object(speak, "speech_chunks", lambda text: ["one", "two", "three", "four"]):
                with self.assertRaises(Stopped):
                    speak.synthesize_timed("long text", "af_heart", 1.0)
        finally:
            speak.between_chunks.reset(token)
        self.assertEqual(spoken, ["one"])

    def test_without_a_job_nothing_is_checked(self):
        def pipeline(chunk, voice, speed, model):
            yield SimpleNamespace(audio=np.zeros(240, dtype=np.float32), tokens=[], pred_dur=None)

        with mock.patch.object(speak, "_pipeline", lambda lang: pipeline), mock.patch.object(speak, "speech_chunks", lambda text: ["one", "two"]):
            audio, words = speak.synthesize_timed("short", "af_heart", 1.0)
        self.assertGreater(len(audio), 0)


if __name__ == "__main__":
    unittest.main()

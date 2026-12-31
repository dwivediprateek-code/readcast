"""Phase 2: turn cache, script versions, and section splicing."""

import json
import os
import shutil
import tempfile
import unittest
import uuid
from pathlib import Path
from unittest import mock

import numpy as np

from pdf_podcast import mix, store
from tests.scope import enter_account
from pdf_podcast.script import SECTION_SCHEMA, section_prompt, splice_section


def _script():
    return {
        "title": "T",
        "dek": "",
        "show_notes_md": "",
        "mode": "duo",
        "turns": [
            {"speaker": "host", "section": "open", "text": "Hello there friend."},
            {"speaker": "guest", "section": "essay", "text": "The middle words."},
            {"speaker": "host", "section": "close", "text": "Goodbye now friend."},
        ],
    }


class RenderCacheTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="readout-cache-"))
        os.environ["PDF_PODCAST_HOME"] = str(self.tmp)
        enter_account(self)
        self.calls = []

        def fake_synth(text, voice, speed=1.0):
            self.calls.append((text, voice, speed))
            return np.arange(1 + len(text) % 5, dtype=np.float32) * 0.01

        def fake_mp3(wav_path, mp3_path, title, artist):
            mp3_path.write_bytes(b"mp3")

        self.patches = [
            mock.patch.object(mix, "synthesize_timed", lambda *args: (fake_synth(*args), [[0.0, 0.1]])),
            mock.patch.object(mix, "measure", lambda *args: (0.1, [[0.0, 0.1]])),
            mock.patch.object(mix, "_to_mp3", fake_mp3),
        ]
        for patch in self.patches:
            patch.start()

    def tearDown(self):
        for patch in self.patches:
            patch.stop()
        os.environ.pop("PDF_PODCAST_HOME", None)
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _render(self, script, host="af_heart", guest="am_fenrir", speed=1.0):
        return mix.render_episode(
            script, host, guest, speed,
            self.tmp / "episode.wav", self.tmp / "episode.mp3",
        )

    def test_first_render_synthesizes_every_turn(self):
        self._render(_script())
        self.assertEqual(len(self.calls), 3)
        self.assertEqual(len(list((self.tmp / "turns").glob("*.npy"))), 3)

    def test_second_render_reuses_the_cache(self):
        script = _script()
        self._render(script)
        first_wav = (self.tmp / "episode.wav").read_bytes()
        self._render(script)
        self.assertEqual(len(self.calls), 3)
        self.assertEqual((self.tmp / "episode.wav").read_bytes(), first_wav)

    def test_one_edited_turn_resynthesizes_alone(self):
        script = _script()
        self._render(script)
        script["turns"][1]["text"] = "A changed middle."
        self._render(script)
        self.assertEqual(len(self.calls), 4)
        self.assertEqual(self.calls[-1][0], "A changed middle.")
        self.assertEqual(len(list((self.tmp / "turns").glob("*.npy"))), 3)

    def test_a_new_voice_resynthesizes_its_turns(self):
        script = _script()
        self._render(script)
        self._render(script, host="af_bella")
        self.assertEqual(len(self.calls), 5)

    def test_a_cached_turn_cut_short_is_made_again(self):
        script = _script()
        self._render(script)
        first_wav = (self.tmp / "episode.wav").read_bytes()
        for pattern, text in (("*.npy", b""), ("*.npy", b"\x93NUMPY\x01\x00v"), ("*.json", b""), ("*.json", b"[[0.0, 0.")):
            with self.subTest(pattern=pattern, text=text):
                for path in (self.tmp / "turns").glob(pattern):
                    path.write_bytes(text)
                self._render(script)
                self.assertEqual((self.tmp / "episode.wav").read_bytes(), first_wav)

    def test_a_crash_while_saving_leaves_no_half_written_turn(self):
        with mock.patch.object(mix.os, "replace", side_effect=OSError("disk full")), self.assertRaises(OSError):
            self._render(_script())
        self.assertEqual(list((self.tmp / "turns").glob("*.npy")), [])
        self._render(_script())
        self.assertEqual(len(list((self.tmp / "turns").iterdir())), 6)  # nothing left over from the crash

    def test_speed_is_part_of_the_key(self):
        script = _script()
        self._render(script)
        self._render(script, speed=1.1)
        self.assertEqual(len(self.calls), 6)


class VersionTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="readout-versions-"))
        os.environ["PDF_PODCAST_HOME"] = str(self.tmp)
        enter_account(self)
        self.eid = uuid.uuid4().hex
        store.new_episode_dir(self.eid)

    def tearDown(self):
        os.environ.pop("PDF_PODCAST_HOME", None)
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_archive_numbers_and_lists(self):
        self.assertIsNone(store.archive_script(self.eid))
        store.save_script(self.eid, {**_script(), "words": 9})
        self.assertEqual(store.archive_script(self.eid), 1)
        store.save_script(self.eid, {**_script(), "title": "Second", "words": 9})
        self.assertEqual(store.archive_script(self.eid), 2)
        rows = store.list_script_versions(self.eid)
        self.assertEqual([row["n"] for row in rows], [1, 2])
        self.assertEqual(rows[0]["title"], "T")
        self.assertEqual(rows[1]["title"], "Second")
        self.assertEqual(rows[0]["words"], 9)

    def test_restore_keeps_the_current_as_a_version(self):
        store.save_script(self.eid, {**_script(), "title": "Old", "words": 9})
        store.archive_script(self.eid)
        store.save_script(self.eid, {**_script(), "title": "New", "words": 9})
        restored = store.restore_script(self.eid, 1)
        self.assertEqual(restored["title"], "Old")
        self.assertEqual(store.load_script(self.eid)["title"], "Old")
        self.assertEqual([row["n"] for row in store.list_script_versions(self.eid)], [1, 2])
        self.assertEqual(store.list_script_versions(self.eid)[1]["title"], "New")

    def test_restore_missing_version_raises(self):
        with self.assertRaises(ValueError):
            store.restore_script(self.eid, 7)

    def test_corrupt_version_is_skipped(self):
        store.save_script(self.eid, {**_script(), "words": 9})
        store.archive_script(self.eid)
        folder = store.episode_dir(self.eid)
        (folder / "script.v2.json").write_text("{not json", encoding="utf-8")
        self.assertEqual([row["n"] for row in store.list_script_versions(self.eid)], [1])


class SpliceTests(unittest.TestCase):
    def test_replaces_only_the_named_section(self):
        script = _script()
        out = splice_section(script, "essay", [{"speaker": "guest", "section": "essay", "text": "Fresh middle words."}], "duo")
        self.assertEqual([t["section"] for t in out["turns"]], ["open", "essay", "close"])
        self.assertEqual(out["turns"][0], script["turns"][0])
        self.assertEqual(out["turns"][2], script["turns"][2])
        self.assertEqual(out["turns"][1]["text"], "Fresh middle words.")
        self.assertEqual(script["turns"][1]["text"], "The middle words.")

    def test_solo_forces_host(self):
        out = splice_section(_script(), "essay", [{"speaker": "guest", "section": "essay", "text": "Words here now."}], "solo")
        self.assertEqual(out["turns"][1]["speaker"], "host")

    def test_unknown_section_raises(self):
        with self.assertRaises(Exception):
            splice_section(_script(), "nope", [{"speaker": "host", "section": "nope", "text": "Words."}], "duo")

    def test_empty_rewrite_raises(self):
        with self.assertRaises(Exception):
            splice_section(_script(), "essay", [], "duo")

    def test_duo_keeps_a_guest_somewhere(self):
        with self.assertRaises(Exception):
            splice_section(_script(), "essay", [{"speaker": "host", "section": "essay", "text": "Only host words."}], "duo")

    def test_prompt_names_the_section_and_notes(self):
        cards = [{"source_id": "s1", "claims": [{"text": "A claim.", "status": ""}]}]
        prompt = section_prompt("deep", "duo", 14, "for builders", "essay", cards, _script()["turns"][1:2])
        self.assertIn("'essay'", prompt)
        self.assertIn("for builders", prompt)
        self.assertIn("A claim.", prompt)
        self.assertIn("The middle words.", prompt)

    def test_section_schema_wants_only_turns(self):
        self.assertEqual(SECTION_SCHEMA["required"], ["turns"])
        self.assertNotIn("title", SECTION_SCHEMA["properties"])


if __name__ == "__main__":
    unittest.main()

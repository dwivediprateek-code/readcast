"""Listening stats: odd stored files and tiny bumps (spec 006, validation follow-ups)."""

import json
import unittest

from tests.test_listens import PLAY, T0, ListensCase
from pdf_podcast import listens


class StrictLoadTests(ListensCase):
    def _write(self, data):
        path = self.path()
        path.parent.mkdir(mode=0o700, exist_ok=True)
        raw = json.dumps(data).encode()
        path.write_bytes(raw)
        return path, raw

    def test_a_boolean_version_is_damaged(self):
        self.rec(30)
        data = self.data()
        data["v"] = True
        path, raw = self._write(data)
        with self.assertRaises(listens.Damaged):
            listens.load(self.dir, self.token)
        self.assertFalse(self.rec(60, now=T0 + 40))
        self.assertEqual(path.read_bytes(), raw)

    def test_a_negative_stored_play_is_damaged(self):
        self.rec(30)
        good = self.data()
        for key in ("listened", "heard"):
            data = json.loads(json.dumps(good))
            data["open"][PLAY][key] = -1
            self._write(data)
            with self.assertRaises(listens.Damaged, msg=key):
                listens.load(self.dir, self.token)

    def test_deeply_nested_json_is_damaged_not_a_crash(self):
        path = self.path()
        path.parent.mkdir(mode=0o700, exist_ok=True)
        path.write_bytes(b"[" * 100000 + b"]" * 100000)
        with self.assertRaises(listens.Damaged):
            listens.load(self.dir, self.token)
        self.assertFalse(self.rec(30))

    def test_a_sub_millisecond_bump_is_not_growth(self):
        self.rec(30, 30)
        before = self.data()
        self.assertFalse(self.rec(30.0004, 30.0004, now=T0 + 20))
        self.assertEqual(self.data(), before)


if __name__ == "__main__":
    unittest.main()

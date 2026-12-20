"""A recording is published in one step (003, AC-003.4 server half), and covers follow the title."""

import io
import os
import re
import shutil
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

os.environ["READCAST_TESTING"] = "1"

from pdf_podcast import jobs, media, store, takes  # noqa: E402
from pdf_podcast.accounts import shared  # noqa: E402
from tests.auth_helpers import seed_account  # noqa: E402


class Crash(Exception):
    pass


def _script(n):
    return {"title": f"Take {n}", "dek": "", "mode": "solo", "turns": [{"speaker": "host", "section": "Open", "text": f"Recording number {n}."}, {"speaker": "host", "section": "Close", "text": f"Goodbye from {n}."}]}


class FakeRender:
    """Stands in for mix.render_episode: writes recognisable WAV and MP3 bytes to the paths it is given."""

    def __init__(self):
        self.n = 1
        self.wait = None       # an Event to hold the render after it has written its files
        self.fail = None       # an exception to raise after writing
        self.entered = threading.Event()

    def __call__(self, script, host, guest, speed, wav, mp3, on_turn, music=False, on_words=None):
        n = self.n
        on_turn(1, 1)
        Path(wav).write_bytes(f"WAV-{n}".encode())
        Path(mp3).write_bytes(f"ID3-{n}".encode())
        cues = [{"start": 0.0, "end": float(n)}, {"start": float(n), "end": 2.0 * n}]
        if on_words:
            on_words(cues, [[[0.0, 0.5]] * 3, [[0.0, 0.5]] * 3])
        self.entered.set()
        if self.wait is not None:
            self.wait.wait(10)
        if self.fail:
            raise self.fail
        return [{"title": "Open", "start": 0.0, "turns": cues[:1]}, {"title": "Close", "start": float(n), "turns": cues[1:]}]


class TakeCase(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="readout-test-"))
        os.environ["PDF_PODCAST_HOME"] = str(self.tmp / "episodes-home")
        os.environ["READCAST_AUTH_DIR"] = str(self.tmp / "auth")
        self.addCleanup(os.environ.pop, "PDF_PODCAST_HOME", None)
        self.addCleanup(os.environ.pop, "READCAST_AUTH_DIR", None)
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.account = seed_account(self.tmp / "auth", role="owner")["id"]
        token = store.current_account.set(self.account)
        self.addCleanup(store.current_account.reset, token)
        store.ensure_account_root(self.account)
        self.id = store.new_id()
        store.create_meta(self.id, {"id": self.id, "status": "script_ready", "title": "Take 1", "created": "2026-01-01T00:00:00+00:00", "host_voice": "af_heart", "guest_voice": "am_michael", "speed": 1.0})
        store.new_episode_dir(self.id)
        store.save_script(self.id, _script(1))
        self.folder = store.episode_dir(self.id)
        self.render = FakeRender()
        patch = mock.patch("pdf_podcast.mix.render_episode", self.render)
        patch.start()
        self.addCleanup(patch.stop)
        fin = mock.patch("pdf_podcast.jobs._finish_audio", lambda eid, script, chapters: jobs._clean_chapters(chapters))
        fin.start()
        self.addCleanup(fin.stop)
        self.addCleanup(setattr, takes, "_after", None)

    def record(self, n, voices=("af_heart", "am_michael"), speed=1.0, music=False):
        """One whole recording, as the server does it."""
        self.render.n = n
        store.save_script(self.id, _script(n))
        jobs.claim(self.id)
        jobs._run_render(self.id, voices[0], voices[1], speed, music)

    def live(self):
        return {name: (self.folder / name).read_bytes() for name in ("episode.wav", "episode.mp3") if (self.folder / name).exists()}

    def staged(self):
        return sorted(p.name for p in self.folder.glob("*.next.*")) + ([JOURNAL] if (self.folder / JOURNAL).exists() else [])


JOURNAL = takes.JOURNAL


class CommitTests(TakeCase):
    def test_a_recording_is_published_whole_and_nothing_is_left_behind(self):
        self.record(1)
        self.assertEqual(self.live(), {"episode.wav": b"WAV-1", "episode.mp3": b"ID3-1"})
        self.assertEqual(self.staged(), [])
        meta = store.load_meta(self.id)
        self.assertEqual((meta["status"], meta["duration"], meta["music"], meta["host_voice"]), ("done", 2.0, False, "af_heart"))
        self.assertEqual([c["title"] for c in meta["chapters"]], ["Open", "Close"])
        snap = takes.snapshot(self.id)
        self.assertEqual(snap["take"]["duration"], meta["duration"])
        self.assertEqual(snap["recorded"]["turns"][0]["text"], "Recording number 1.")
        self.assertEqual(len(snap["words"]["turns"]), 2)

    def test_while_a_new_recording_runs_the_old_one_is_untouched(self):
        self.record(1)
        before = takes.snapshot(self.id)
        self.render.wait = threading.Event()
        self.render.entered.clear()
        self.render.n = 2
        store.save_script(self.id, _script(2))
        jobs.claim(self.id)
        worker = jobs.spawn(jobs._run_render, self.id, "bf_emma", "bm_george", 1.5, True)
        self.assertTrue(self.render.entered.wait(10))
        self.assertEqual(self.live(), {"episode.wav": b"WAV-1", "episode.mp3": b"ID3-1"})
        snap = takes.snapshot(self.id)
        self.assertEqual(snap["take"], before["take"])
        self.assertEqual(snap["recorded"], before["recorded"])
        self.assertEqual(snap["words"], before["words"])
        self.assertEqual(store.load_meta(self.id)["host_voice"], "af_heart")  # the voices change with the recording, not before
        self.render.wait.set()
        worker.join(10)
        self.assertEqual(self.live(), {"episode.wav": b"WAV-2", "episode.mp3": b"ID3-2"})
        after = takes.snapshot(self.id)
        self.assertNotEqual(after["take"]["id"], before["take"]["id"])
        self.assertEqual((after["take"]["host_voice"], after["take"]["speed"], after["take"]["music"]), ("bf_emma", 1.5, True))
        self.assertEqual(store.load_meta(self.id)["host_voice"], "bf_emma")

    def test_a_reader_only_ever_sees_one_recording(self):
        self.record(1)
        wrong = []
        stop = threading.Event()

        def read():
            token = store.current_account.set(self.account)
            try:
                while not stop.is_set():
                    snap = takes.snapshot(self.id)
                    n = int(re.search(r"number (\d+)", snap["recorded"]["turns"][0]["text"]).group(1))
                    if snap["take"]["duration"] != 2.0 * n or snap["take"]["cues"][0]["end"] != float(n):
                        wrong.append(("take", n, snap["take"]))
                    for row, cue in zip(snap["words"]["turns"] if snap["words"] else [], snap["take"]["cues"]):
                        if abs(row["end"] - cue["end"]) > 0.001:
                            wrong.append(("words", n, row))
                    opened = takes.open_audio(self.id, snap["take"]["id"])
                    if opened:
                        with opened[0] as handle:
                            if handle.read() != f"ID3-{n}".encode():
                                wrong.append(("audio", n))
            finally:
                store.current_account.reset(token)

        readers = [threading.Thread(target=read) for _ in range(3)]
        for thread in readers:
            thread.start()
        try:
            for n in range(2, 14):
                self.record(n)
        finally:
            stop.set()
            for thread in readers:
                thread.join(10)
        self.assertEqual(wrong, [])

    def test_the_audio_of_an_old_take_is_not_served(self):
        self.record(1)
        old = takes.snapshot(self.id)["take"]["id"]
        self.record(2)
        self.assertIsNone(takes.open_audio(self.id, old))
        handle, size = takes.open_audio(self.id)
        with handle:
            self.assertEqual((handle.read(), size), (b"ID3-2", 5))

    def test_a_crash_after_any_step_is_finished_by_the_next_settle(self):
        self.record(1)
        steps = ["journal", "moved episode.wav", "moved episode.mp3", "moved words.json", "moved recorded.json", "moved take.json", "meta"]
        for step in steps:
            with self.subTest(step=step):
                n = 10 + steps.index(step)
                self.render.n = n
                store.save_script(self.id, _script(n))
                store.update_meta(self.id, status="rendering")

                def boom(at, step=step):
                    if at == step:
                        raise Crash(at)

                takes._after = boom
                jobs.claim(self.id)
                with mock.patch("traceback.print_exc"):
                    jobs._run_render(self.id, "af_heart", "am_michael", 1.0)
                takes._after = None
                takes.settle_all()
                store.interrupt_stuck()
                self.assertEqual(self.live(), {"episode.wav": f"WAV-{n}".encode(), "episode.mp3": f"ID3-{n}".encode()})
                self.assertEqual(self.staged(), [])
                meta = store.load_meta(self.id)
                self.assertEqual((meta["status"], meta["error"], meta["duration"], meta["cues"][0]["end"]), ("done", "", 2.0 * n, float(n)))
                snap = takes.snapshot(self.id)
                self.assertEqual(snap["recorded"]["turns"][0]["text"], f"Recording number {n}.")

    def test_a_reader_finishes_a_commit_a_crash_left_behind(self):
        self.record(1)
        self.render.n = 2
        store.save_script(self.id, _script(2))
        takes._after = lambda at: (_ for _ in ()).throw(Crash(at)) if at == "moved episode.mp3" else None
        jobs.claim(self.id)
        with mock.patch("traceback.print_exc"):
            jobs._run_render(self.id, "af_heart", "am_michael", 1.0)
        takes._after = None
        self.assertTrue((self.folder / JOURNAL).exists())
        snap = takes.snapshot(self.id)  # settles first
        self.assertEqual(snap["recorded"]["turns"][0]["text"], "Recording number 2.")
        self.assertEqual(self.live()["episode.wav"], b"WAV-2")
        self.assertFalse((self.folder / JOURNAL).exists())

    def test_a_removed_account_gets_nothing_written_and_no_folder_back(self):
        self.render.wait = threading.Event()
        self.render.n = 3
        jobs.claim(self.id)
        worker = jobs.spawn(jobs._run_render, self.id, "af_heart", "am_michael", 1.0)
        self.assertTrue(self.render.entered.wait(10))
        # Remove the account the way `remove-user` does: its row, then its folder.
        accounts = shared()
        gone_row = [a for a in accounts.all() if a["id"] == self.account][0]
        accounts.update(lambda rows: rows.pop(self.account))
        shutil.rmtree(store.account_root(self.account))
        self.render.wait.set()
        worker.join(10)
        self.assertFalse(store.account_root(self.account).exists(), gone_row["username"])
        self.assertFalse(takes.commit(self.id, _script(3), {}))

    def test_stop_and_failure_leave_the_old_recording_byte_for_byte(self):
        self.record(1)
        old = (self.live(), (self.folder / "take.json").read_bytes(), (self.folder / "words.json").read_bytes(), (self.folder / "recorded.json").read_bytes())
        for failure in (RuntimeError("the voice model fell over"), jobs._Cancelled()):
            with self.subTest(failure=type(failure).__name__), mock.patch("traceback.print_exc"):
                self.render.fail = failure
                self.render.n = 7
                jobs.claim(self.id)
                jobs._run_render(self.id, "bf_emma", "bm_george", 2.0)
                self.assertEqual(self.staged(), [])
                self.assertEqual(old, (self.live(), (self.folder / "take.json").read_bytes(), (self.folder / "words.json").read_bytes(), (self.folder / "recorded.json").read_bytes()))
                self.assertEqual(store.load_meta(self.id)["host_voice"], "af_heart")
        self.assertEqual(store.load_meta(self.id)["status"], "done")

    def test_a_rename_landing_during_a_commit_loses_neither_the_title_nor_the_take(self):
        self.record(1)
        self.render.n = 2
        store.save_script(self.id, _script(2))
        landed = []

        def during(step):
            if step == "moved episode.mp3" and not landed:
                landed.append(jobs.spawn(lambda: store.update_meta(self.id, title="Renamed")))
                time.sleep(0.2)  # it has to wait for the lock

        takes._after = during
        jobs.claim(self.id)
        jobs._run_render(self.id, "af_heart", "am_michael", 1.0)
        landed[0].join(10)
        meta = store.load_meta(self.id)
        self.assertEqual((meta["title"], meta["status"], meta["cues"][0]["end"]), ("Renamed", "done", 2.0))
        self.assertEqual(takes.snapshot(self.id)["take"]["cues"], meta["cues"])


class OlderEpisodeTests(TakeCase):
    def test_backfill_writes_a_take_for_an_older_recording_and_leaves_others_alone(self):
        (self.folder / "episode.mp3").write_bytes(b"old")
        store.update_meta(self.id, chapters=[{"title": "A", "start": 0}], cues=[{"start": 0, "end": 3}], duration=3.0, status="done")
        self.assertEqual(takes.snapshot(self.id)["take"]["id"], takes.snapshot(self.id)["take"]["id"])  # no file yet, same id every time
        self.assertFalse((self.folder / "take.json").exists())
        self.assertEqual(takes.backfill(), 1)
        first = (self.folder / "take.json").read_bytes()
        self.assertEqual(takes.snapshot(self.id)["take"]["duration"], 3.0)
        self.assertEqual(takes.backfill(), 0)
        self.assertEqual((self.folder / "take.json").read_bytes(), first)

    def test_an_episode_without_audio_has_no_snapshot(self):
        self.assertIsNone(takes.snapshot(self.id))
        self.assertIsNone(takes.open_audio(self.id))


class NoUnguardedMetaWritesTest(unittest.TestCase):
    def test_only_the_store_saves_meta_json(self):
        source = Path(__file__).resolve().parents[1] / "src" / "pdf_podcast"
        offenders = [path.name for path in source.glob("*.py") if path.name != "store.py" and re.search(r"\bsave_meta\(", path.read_text(encoding="utf-8"))]
        self.assertEqual(offenders, [])


class CoverTests(TakeCase):
    def restore(self):
        store.save_script(self.id, {**_script(6), "title": "Before restore"})
        store.archive_script(self.id)
        store.save_script(self.id, {**_script(6), "title": "After"})
        store.restore_script(self.id, store.list_script_versions(self.id)[-1]["n"])

    def covers(self):
        return sorted(p.name for p in self.folder.glob("cover-*.png"))

    def test_the_cover_is_redrawn_when_the_title_changes_however_it_changed(self):
        from PIL import Image

        (self.folder / "cover-2.png").write_bytes(b"old design")
        first = media.ensure_cover(self.id)
        self.assertEqual(Image.open(io.BytesIO(first)).size, (1400, 1400))
        self.assertEqual(len(self.covers()), 1)
        self.assertTrue(self.covers()[0].startswith("cover-3-"))
        self.assertEqual(media.ensure_cover(self.id), first)  # nothing changed, nothing redrawn
        seen = {self.covers()[0]}
        changes = {
            "a rename": lambda: (store.update_meta(self.id, title="Renamed"), store.save_script(self.id, {**store.load_script(self.id), "title": "Renamed"})),
            "a script save": lambda: store.save_script(self.id, {**store.load_script(self.id), "title": "Saved"}),
            "an import": lambda: store.save_script(self.id, _script(5)),
            "a restored version": self.restore,
            "a new recording": lambda: self.record(9),
        }
        for what, change in changes.items():
            with self.subTest(what):
                change()
                media.ensure_cover(self.id)
                names = self.covers()
                self.assertEqual(len(names), 1, names)
                self.assertNotIn(names[0], seen, what)
                seen.add(names[0])
        self.assertFalse((self.folder / "cover-2.png").exists())

    def test_many_readers_at_once_all_get_a_whole_picture(self):
        from PIL import Image

        results = []

        def ask():
            token = store.current_account.set(self.account)
            try:
                results.append(media.ensure_cover(self.id))
            finally:
                store.current_account.reset(token)

        threads = [threading.Thread(target=ask) for _ in range(8)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(30)
        self.assertEqual(len(results), 8)
        for data in results:
            self.assertEqual(Image.open(io.BytesIO(data)).size, (1400, 1400))
        self.assertEqual(len(self.covers()), 1)


if __name__ == "__main__":
    unittest.main()

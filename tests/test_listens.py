"""Listening stats: every counting rule and its boundary, the file's life, and the four ways a link's stats go (spec 006)."""

import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import threading
import unittest
import unittest.mock
from pathlib import Path

os.environ["READCAST_TESTING"] = "1"

from pdf_podcast import listens, migrate_undo  # noqa: E402
from pdf_podcast.accounts import Accounts  # noqa: E402
from pdf_podcast.shares import Shares  # noqa: E402

FAST = 2**4
GOOD = "correct horse battery"
EP = "a" * 32
TAKE = "0123456789ab"
PLAY = "P" * 22
T0 = 1_800_000_000.0
TODAY = "2026-12-22"


class ListensCase(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp(prefix="readcast-listens-")) / "auth"
        self.addCleanup(shutil.rmtree, self.dir.parent, True)
        self.accounts = Accounts(self.dir, n=FAST)
        self.owner = self.accounts.set_password(None, GOOD)[0]
        self.sam = self.accounts.add("sam", GOOD)
        self.shares = Shares(self.dir)
        self.token = self.shares.create(self.sam["id"], EP)

    def rec(self, listened, heard=None, *, play=PLAY, now=T0, duration=600, take=TAKE, token=None, today=TODAY):
        return listens.record(self.dir, token or self.token, take, duration, play, listened, listened if heard is None else heard, now, today)

    def data(self, token=None):
        return json.loads(listens.path_for(self.dir, token or self.token).read_text())

    def path(self, token=None):
        return listens.path_for(self.dir, token or self.token)


class FirstReportTests(ListensCase):
    def test_nothing_below_ten_seconds_is_a_play(self):
        self.assertFalse(self.rec(9.99))
        self.assertFalse(self.path().exists())
        self.assertIsNone(listens.load(self.dir, self.token))

    def test_ten_seconds_is_a_play_and_its_figures_are_stored(self):
        self.assertTrue(self.rec(10, 10))
        d = self.data()
        self.assertEqual((d["plays"], d["listened"], d["finished"], d["day"], d["day_plays"]), (1, 10, 0, TODAY, 1))
        self.assertEqual(d["last"], "2027-01-15T08:00:00+00:00")
        self.assertEqual(d["open"][PLAY], {"take": TAKE, "start": T0, "seen": T0, "listened": 10, "heard": 10, "done": False})

    def test_a_first_report_counts_at_most_45_seconds(self):
        self.rec(500, 500)
        d = self.data()
        self.assertEqual(d["listened"], 45)
        self.assertEqual(d["open"][PLAY]["heard"], 45 * 2 + 5)

    def test_a_first_report_counts_at_most_three_times_a_short_recording(self):
        self.rec(500, 500, duration=12)
        self.assertEqual(self.data()["listened"], 36)

    def test_heard_is_capped_at_the_length_and_at_twice_the_time_plus_five(self):
        self.rec(10, 9999, duration=600)
        self.assertEqual(self.data()["open"][PLAY]["heard"], 25)
        self.rec(10, 9999, duration=15, play="Q" * 22)
        self.assertEqual(self.data()["open"]["Q" * 22]["heard"], 15)

    def test_a_forged_report_cannot_mark_a_long_episode_finished(self):
        self.rec(45, 600, duration=600)
        self.assertEqual(self.data()["finished"], 0)

    def test_a_short_recording_counts_when_it_has_all_played(self):
        self.assertTrue(self.rec(5, 5, duration=5))
        self.assertEqual((self.data()["plays"], self.data()["finished"]), (1, 1))

    def test_a_short_recording_at_double_speed_counts(self):
        self.assertTrue(self.rec(2.5, 6, duration=6))  # listened = duration / 2 - 0.5 is the edge
        self.assertEqual(self.data()["plays"], 1)

    def test_a_forged_short_report_with_nothing_listened_is_not_a_play(self):
        self.assertFalse(self.rec(0, 5, duration=5))
        self.assertFalse(self.rec(1.9, 5, duration=5))  # just under half (minus the 0.5 s allowance)
        self.assertFalse(self.rec(5, 4.4, duration=5))  # not all of it heard
        self.assertFalse(self.path().exists())

    def test_short_recording_heard_edge(self):
        self.assertTrue(self.rec(5, 4.5, duration=5))

    def test_a_recording_of_ten_seconds_needs_ten_seconds_listened(self):
        self.assertFalse(self.rec(9.9, 10, duration=10))
        self.assertTrue(self.rec(10, 10, duration=10, play="Q" * 22))

    def test_no_duration_means_nothing_is_counted(self):
        self.assertFalse(self.rec(20, duration=0))
        self.assertFalse(self.rec(20, duration=-1))


class LaterReportTests(ListensCase):
    def test_time_grows_by_real_time_since_the_last_counted_report_plus_five(self):
        self.rec(20, 20)
        self.assertTrue(self.rec(500, 500, now=T0 + 30))
        d = self.data()
        self.assertEqual(d["open"][PLAY]["listened"], 55)  # 20 + 30 + 5
        self.assertEqual(d["listened"], 55)
        self.assertTrue(self.rec(500, 500, now=T0 + 31))
        self.assertEqual(self.data()["open"][PLAY]["listened"], 61)  # + 1 s + 5

    def test_a_report_never_lowers_a_figure(self):
        self.rec(30, 30)
        self.rec(100, 100, now=T0 + 25)
        before = self.data()
        self.assertFalse(self.rec(12, 12, now=T0 + 40))
        self.assertEqual(self.data(), before)

    def test_a_repeated_report_changes_nothing_and_last_played_stays(self):
        self.rec(30, 30)
        self.assertTrue(self.rec(40, 40, now=T0 + 10))
        before = self.data()
        for later in (T0 + 11, T0 + 500):
            self.assertFalse(self.rec(40, 40, now=later))
        self.assertEqual(self.data(), before)

    def test_out_of_order_reports_keep_the_larger_figures(self):
        self.rec(30, 30)
        self.rec(60, 60, now=T0 + 40)
        self.assertFalse(self.rec(45, 45, now=T0 + 50))
        self.assertEqual(self.data()["open"][PLAY]["listened"], 60)

    def test_one_play_adds_at_most_three_times_the_length(self):
        self.rec(14, 14, duration=15)
        for n in range(1, 30):
            self.rec(9999, 9999, duration=15, now=T0 + n * 600)
            if n >= 10:
                break
        self.assertLessEqual(self.data()["open"][PLAY]["listened"], 45)
        self.assertEqual(self.data()["listened"], self.data()["open"][PLAY]["listened"])

    def test_last_played_moves_when_time_or_heard_grows(self):
        self.rec(30, 30)
        self.rec(40, 40, now=T0 + 10)
        self.assertEqual(self.data()["last"], "2027-01-15T08:00:10+00:00")
        self.assertFalse(self.rec(40, 40, now=T0 + 99))
        self.assertEqual(self.data()["last"], "2027-01-15T08:00:10+00:00")
        # only heard grows: listened is already capped by its length limit
        self.rec(14, 14, duration=15, play="Q" * 22, now=T0 + 100)

    def test_heard_alone_can_move_last_played(self):
        self.rec(30, 10)
        self.assertTrue(self.rec(30, 30, now=T0 + 7))
        self.assertEqual(self.data()["last"], "2027-01-15T08:00:07+00:00")

    def test_finished_counts_once_at_ninety_percent(self):
        self.rec(30, 30, duration=100)
        self.rec(100, 89.9, now=T0 + 80, duration=100)
        self.assertEqual(self.data()["finished"], 0)
        self.rec(100, 90, now=T0 + 81, duration=100)
        self.assertEqual(self.data()["finished"], 1)
        self.rec(100, 100, now=T0 + 90, duration=100)
        self.assertEqual(self.data()["finished"], 1)

    def test_a_play_stays_tied_to_its_take(self):
        self.rec(30, 30)
        before = self.data()
        self.assertFalse(self.rec(60, 60, now=T0 + 20, take="f" * 12))
        self.assertEqual(self.data(), before)

    def test_reports_count_for_six_hours_and_an_expired_play_cannot_restart(self):
        self.rec(30, 30)
        self.assertTrue(self.rec(40, 40, now=T0 + 6 * 3600))
        self.assertFalse(self.rec(60, 60, now=T0 + 6 * 3600 + 1))
        self.assertFalse(self.rec(60, 60, now=T0 + 8 * 3600))  # it is still remembered: not a new play
        self.assertEqual(self.data()["plays"], 1)

    def test_plays_older_than_twelve_hours_are_forgotten_on_the_next_write(self):
        self.rec(30, 30)
        self.rec(30, 30, play="Q" * 22, now=T0 + 12 * 3600 + 1)
        self.assertEqual(list(self.data()["open"]), ["Q" * 22])

    def test_plays_of_different_visits_add_up(self):
        self.rec(30, 30)
        self.rec(25, 25, play="Q" * 22, now=T0 + 5)
        d = self.data()
        self.assertEqual((d["plays"], d["listened"]), (2, 55))


class DailyCapTests(ListensCase):
    def test_two_hundred_new_plays_a_day_and_no_more(self):
        for n in range(200):
            self.assertTrue(self.rec(10, play=f"{n:022d}", now=T0 + n))
        self.assertFalse(self.rec(10, play="9" * 22, now=T0 + 300))
        self.assertEqual(self.data()["plays"], 200)

    def test_open_plays_still_count_after_the_cap_is_reached(self):
        for n in range(200):
            self.rec(10, play=f"{n:022d}", now=T0 + n)
        self.assertTrue(self.rec(30, play=f"{0:022d}", now=T0 + 40))

    def test_the_count_starts_again_on_a_new_day_and_only_today_is_kept(self):
        for n in range(200):
            self.rec(10, play=f"{n:022d}", now=T0 + n)
        self.assertTrue(self.rec(10, play="9" * 22, now=T0 + 90000, today="2026-12-23"))
        d = self.data()
        self.assertEqual((d["day"], d["day_plays"], d["plays"]), ("2026-12-23", 1, 201))


class StoreTests(ListensCase):
    def test_files_are_private_and_named_by_a_hash_never_the_token(self):
        self.rec(30)
        path = self.path()
        self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)
        self.assertEqual(stat.S_IMODE(path.parent.stat().st_mode), 0o700)
        self.assertRegex(path.name, r"^[0-9a-f]{32}\.json$")
        self.assertNotIn(self.token, str(path))
        self.assertNotIn(self.token, path.read_text())
        self.assertEqual([p.name for p in path.parent.iterdir()], [path.name])  # no temp files left

    def test_only_the_allowed_keys_are_stored(self):
        self.rec(30)
        d = self.data()
        self.assertEqual(set(d), {"v", "plays", "listened", "finished", "last", "day", "day_plays", "open"})
        self.assertEqual(set(d["open"][PLAY]), {"take", "start", "seen", "listened", "heard", "done"})

    def test_a_restart_reads_the_same_figures(self):
        self.rec(30, 30)
        code = "import sys\nfrom pathlib import Path\nfrom pdf_podcast import listens\nprint(listens.figures(Path(sys.argv[1]), sys.argv[2]))"
        env = {**os.environ, "PYTHONPATH": str(Path(listens.__file__).parent.parent)}
        out = subprocess.run([sys.executable, "-c", code, str(self.dir), self.token], capture_output=True, text=True, env=env, timeout=30)
        self.assertIn("'plays': 1", out.stdout, out.stderr)

    def test_a_link_with_no_file_has_zero_figures(self):
        self.assertEqual(listens.figures(self.dir, self.token), {"plays": 0, "listened": 0, "finished": 0, "last": None})

    def test_a_report_for_a_token_that_is_not_a_link_stores_nothing(self):
        self.assertFalse(self.rec(30, token="x" * 32))
        self.assertFalse((self.dir / listens.FOLDER).exists())

    def test_a_damaged_file_is_left_byte_for_byte_and_not_counted(self):
        for junk in (b"{not json", b"[]", b'{"v":2}', b'{"v":1,"plays":"x"}', b"\xff\xfe\x00", b""):
            path = self.path()
            path.parent.mkdir(mode=0o700, exist_ok=True)
            path.write_bytes(junk)
            self.assertFalse(self.rec(30), junk)
            self.assertEqual(path.read_bytes(), junk)
            with self.assertRaises(listens.Damaged):
                listens.load(self.dir, self.token)
            with self.assertRaises(listens.Damaged):
                listens.figures(self.dir, self.token)

    def test_a_stats_file_that_is_a_directory_counts_as_damaged(self):
        self.path().mkdir(parents=True)
        with self.assertRaises(listens.Damaged):
            listens.load(self.dir, self.token)
        self.assertFalse(self.rec(30))


class DeletionTests(ListensCase):
    def test_stop_deletes_the_stats_and_a_new_link_starts_at_zero(self):
        self.rec(30)
        self.assertTrue(self.path().exists())
        self.shares.stop(self.sam["id"], EP)
        self.assertFalse(self.path().exists())
        self.assertFalse((self.dir / listens.FOLDER).exists(), "the folder goes when it is empty")
        again = self.shares.create(self.sam["id"], EP)
        self.assertEqual(listens.figures(self.dir, again)["plays"], 0)

    def test_stop_all_removes_every_link_of_the_account_and_only_those(self):
        other = self.shares.create(self.sam["id"], "b" * 32)
        mine = self.shares.create(self.owner["id"], EP)
        for token in (self.token, other, mine):
            self.rec(30, token=token)
        self.shares.stop_all(self.sam["id"])
        self.assertFalse(self.path().exists() or self.path(other).exists())
        self.assertTrue(self.path(mine).exists())

    def test_removing_the_account_removes_its_stats(self):
        self.rec(30)
        self.accounts.remove("sam")
        self.assertFalse(self.path().exists())

    def test_a_damaged_file_is_deleted_with_its_link(self):
        self.path().parent.mkdir(mode=0o700)
        self.path().write_text("{not json")
        self.shares.stop(self.sam["id"], EP)
        self.assertFalse(self.path().exists())

    def test_a_missing_file_is_fine(self):
        listens.delete(self.dir, [self.token])
        self.shares.stop(self.sam["id"], EP)

    def test_a_failed_shares_write_keeps_the_stats(self):
        self.rec(30)
        with unittest.mock.patch("pdf_podcast.shares.atomic_write", side_effect=OSError("disk full")):
            with self.assertRaises(OSError):
                self.shares.stop(self.sam["id"], EP)
        self.assertTrue(self.path().exists())
        self.assertEqual(self.shares.token_for(self.sam["id"], EP), self.token)

    def test_disabling_keeps_the_stats(self):
        self.rec(30)
        self.accounts.set_active("sam", False)
        self.accounts.set_active("sam", True)
        self.assertEqual(listens.figures(self.dir, self.token)["plays"], 1)

    def test_reports_racing_with_stop_never_leave_a_file_behind(self):
        for round_ in range(12):
            token = self.shares.create(self.sam["id"], f"{round_:032x}")
            go, stop = threading.Event(), threading.Event()

            def flood():
                go.wait()
                n = 0
                while not stop.is_set():
                    n += 1
                    listens.record(self.dir, token, TAKE, 600, f"{n % 50:022d}", 30, 30, T0 + n, TODAY)

            threads = [threading.Thread(target=flood) for _ in range(3)]
            for t in threads:
                t.start()
            go.set()
            while not self.path(token).exists():
                pass
            self.shares.stop(self.sam["id"], f"{round_:032x}")
            stop.set()
            for t in threads:
                t.join(10)
            self.assertFalse(self.path(token).exists(), round_)
        self.assertFalse((self.dir / listens.FOLDER).exists())


class UndoTests(unittest.TestCase):
    def test_migrate_undo_is_not_blocked_by_a_stats_folder_once_links_are_stopped(self):
        tmp = Path(tempfile.mkdtemp(prefix="readcast-listens-undo-"))
        self.addCleanup(shutil.rmtree, tmp, True)
        home, auth_dir = tmp / "home", tmp / "auth"
        (home / "episodes").mkdir(parents=True)
        saved = {k: os.environ.get(k) for k in ("PDF_PODCAST_HOME", "READCAST_AUTH_DIR")}
        os.environ.update(PDF_PODCAST_HOME=str(home), READCAST_AUTH_DIR=str(auth_dir))
        self.addCleanup(lambda: [os.environ.pop(k, None) if v is None else os.environ.__setitem__(k, v) for k, v in saved.items()])
        accounts = Accounts(auth_dir, n=FAST)
        owner = accounts.set_password(None, GOOD)[0]
        shares = Shares(auth_dir)
        token = shares.create(owner["id"], EP)
        listens.record(auth_dir, token, TAKE, 600, PLAY, 30, 30, T0, TODAY)
        with self.assertRaises(migrate_undo.MigrationError):
            migrate_undo.undo(auth_dir)  # a link is still there: refused, and that is today's rule
        shares.stop_all(owner["id"])
        (auth_dir / listens.FOLDER).mkdir(mode=0o700, exist_ok=True)
        (auth_dir / listens.FOLDER / "leftover.json").write_text("{}")  # even a stray file does not block it
        self.assertIn("Undone", migrate_undo.undo(auth_dir))


if __name__ == "__main__":
    unittest.main()

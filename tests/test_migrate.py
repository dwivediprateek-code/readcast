"""Moving a 001 install to accounts and back: nothing is lost, a crash is finished at the next start, a failure puts it all back."""

import hashlib
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

os.environ["READCAST_TESTING"] = "1"

from pdf_podcast import auth, cli_accounts, store  # noqa: E402
from pdf_podcast.accounts import Accounts  # noqa: E402
from pdf_podcast.authfiles import hold_server_lock  # noqa: E402
from pdf_podcast.migrate import MigrationError, run  # noqa: E402
from pdf_podcast.migrate_undo import undo  # noqa: E402
from pdf_podcast.sessions import SessionStore  # noqa: E402

PASSWORD = "correct horse battery"
FAST = 2**4
SECRET = "feed-secret-" + "x" * 31
TOKEN = "an-old-session-token"
ROOT = Path(__file__).resolve().parent.parent


class Crash(BaseException):
    """A power cut: not an error the migration may catch."""


def manifest(folder: Path, skip=()) -> dict:
    found = {}
    for path in sorted(Path(folder).rglob("*")):
        rel = path.relative_to(folder)
        if any(part in skip or part in (".lock", "server.lock") for part in rel.parts):  # lock files carry no data
            continue
        found[str(rel)] = hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else "dir"
    return found


class Case(unittest.TestCase):
    """A temp machine: one folder for the sign-in files and one for episodes."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="readcast-migrate-"))
        self.auth = self.tmp / "auth"
        self.home = self.tmp / "home"
        self.episodes = self.home / "episodes"
        self.episodes.mkdir(parents=True)
        os.environ["PDF_PODCAST_HOME"] = str(self.home)
        os.environ["READCAST_AUTH_DIR"] = str(self.auth)
        self.addCleanup(self.cleanup)

    def cleanup(self):
        os.environ.pop("PDF_PODCAST_HOME", None)
        os.environ.pop("READCAST_AUTH_DIR", None)
        shutil.rmtree(self.tmp, ignore_errors=True)

    def make_episodes(self, count=3):
        ids = []
        for i in range(count):
            episode = f"{i + 1:032x}"
            folder = self.episodes / episode
            (folder / "sub").mkdir(parents=True)
            (folder / "meta.json").write_text(json.dumps({"id": episode, "title": f"Episode {i}"}))
            (folder / "episode.mp3").write_bytes(os.urandom(200_000))
            (folder / "sub" / "cache.bin").write_bytes(os.urandom(50_000))
            ids.append(episode)
        (self.episodes / "notes.txt").write_text("not an episode")
        (self.episodes / "scratch").mkdir()
        (self.episodes / "scratch" / "a.txt").write_text("not an episode either")
        return ids

    def make_001(self, sessions=True, feed=True, episodes=3):
        auth.set_password(self.auth, PASSWORD, n=FAST)
        if sessions:
            now = datetime.now(timezone.utc)
            sid = hashlib.sha256(TOKEN.encode()).hexdigest()
            rows = {sid: {"generation": 1, "expires": (now + timedelta(days=20)).isoformat(), "refreshed": now.isoformat()}}
            (self.auth / "sessions.json").write_text(json.dumps(rows))
        if feed:
            (self.auth / "feed.json").write_text(json.dumps({"secret": SECRET}))
        return self.make_episodes(episodes)

    def accounts(self):
        return Accounts(self.auth, n=FAST)

    def owner_folder(self):
        return store.account_root(self.accounts().owner()["id"])

    def assert_upgraded(self, ids, before):
        owner = self.accounts().owner()
        self.assertEqual((owner["username"], owner["role"], owner["limits"]), ("owner", "owner", None))
        self.assertIsNotNone(self.accounts().verify("owner", PASSWORD))
        self.assertEqual(manifest(self.owner_folder()), {k: v for k, v in before.items() if k.split("/")[0] in ids or k in ids})
        for name in ("notes.txt", "scratch", "scratch/a.txt"):
            self.assertTrue((self.episodes / name).exists(), name)
        self.assertFalse((self.auth / "migration.json").exists())
        self.assertFalse((self.auth / "password.json").exists())
        self.assertFalse((self.auth / "feed.json").exists())
        self.assertFalse([p for p in self.episodes.iterdir() if p.name in ids])


class UpgradeTests(Case):
    def test_everything_moves_nothing_changes_and_the_owner_signs_in_as_before(self):
        ids = self.make_001()
        before = manifest(self.episodes)
        before_password = json.loads((self.auth / "password.json").read_text())
        self.assertEqual(run(self.auth), "upgrade")
        self.assert_upgraded(ids, before)
        owner = self.accounts().owner()
        self.assertEqual(owner["feed"], SECRET, "the private feed link is the same")
        self.assertEqual((owner["salt"], owner["hash"], owner["generation"]), (before_password["salt"], before_password["hash"], before_password["generation"]))
        self.assertEqual(SessionStore(self.auth).check(TOKEN, self.accounts())[0], owner["id"], "an old session cookie still works")
        backups = list(self.auth.glob("backup-001-*"))
        self.assertEqual(len(backups), 1)
        self.assertEqual(sorted(p.name for p in backups[0].iterdir()), ["feed.json", "password.json", "sessions.json"])
        self.assertEqual(oct((self.auth / "accounts.json").stat().st_mode & 0o777), "0o600")
        self.assertEqual(oct(backups[0].stat().st_mode & 0o777), "0o700")
        self.assertEqual(run(self.auth), "none", "a second start does nothing")

    def test_a_missing_sessions_or_feed_file_is_fine(self):
        ids = self.make_001(sessions=False, feed=False)
        before = manifest(self.episodes)
        self.assertEqual(run(self.auth), "upgrade")
        self.assert_upgraded(ids, before)
        self.assertGreater(len(self.accounts().owner()["feed"]), 30)
        self.assertFalse((self.auth / "sessions.json").exists())

    def test_an_install_with_no_episodes_upgrades_too(self):
        self.make_001(episodes=0)
        self.assertEqual(run(self.auth), "upgrade")
        self.assertIsNotNone(self.accounts().verify("owner", PASSWORD))

    def test_nothing_else_in_episodes_is_touched(self):
        self.make_001()
        before = manifest(self.episodes, skip={"00000000000000000000000000000001", "00000000000000000000000000000002", "00000000000000000000000000000003"})
        run(self.auth)
        after = manifest(self.episodes, skip={f"acct-{self.accounts().owner()['id']}"})
        self.assertEqual(after, before)


class CrashTests(Case):
    def crash_at(self, n):
        calls = []

        def hook(step):
            calls.append(step)
            if len(calls) == n:
                raise Crash(step)

        return hook, calls

    def test_a_power_cut_after_any_step_is_finished_at_the_next_start(self):
        steps = None
        n = 1
        while True:
            with self.subTest(step=n):
                shutil.rmtree(self.auth, ignore_errors=True)
                shutil.rmtree(self.home, ignore_errors=True)
                self.episodes.mkdir(parents=True)
                ids = self.make_001()
                before = manifest(self.episodes)
                hook, calls = self.crash_at(n)
                try:
                    run(self.auth, hook=hook)
                    finished = True
                except Crash:
                    finished = False
                if finished:
                    steps = len(calls)
                    break
                self.assertIn(run(self.auth), ("resumed", "upgrade", "none"))
                self.assert_upgraded(ids, before)
                self.assertEqual(self.accounts().owner()["feed"], SECRET)
                self.assertEqual(SessionStore(self.auth).check(TOKEN, self.accounts())[0], self.accounts().owner()["id"])
                self.assertEqual(run(self.auth), "none")
            n += 1
        self.assertGreaterEqual(steps, 10, "every step has a place to stop")

    def test_a_power_cut_while_adopting_is_finished_too(self):
        n = 1
        while True:
            shutil.rmtree(self.auth, ignore_errors=True)
            shutil.rmtree(self.home, ignore_errors=True)
            self.episodes.mkdir(parents=True)
            ids = self.make_episodes()
            before = manifest(self.episodes)
            self.accounts().set_password(None, PASSWORD)
            hook, calls = self.crash_at(n)
            try:
                run(self.auth, hook=hook)
                break
            except Crash:
                self.assertIn(run(self.auth), ("resumed", "none"))
            self.assert_upgraded_adopt(ids, before)
            n += 1
        self.assertGreater(n, 3)

    def assert_upgraded_adopt(self, ids, before):
        self.assertEqual(manifest(self.owner_folder()), {k: v for k, v in before.items() if k.split("/")[0] in ids or k in ids})
        self.assertFalse((self.auth / "migration.json").exists())


class FailureTests(Case):
    def fail_third(self):
        real = os.rename
        count = []

        def flaky(src, dst, *args, **kwargs):
            count.append(1)
            if len(count) == 3:
                raise OSError(5, "Input/output error")
            return real(src, dst, *args, **kwargs)

        return mock.patch("pdf_podcast.migrate.os.rename", flaky)

    def test_a_failed_move_in_an_upgrade_puts_back_the_exact_001_layout(self):
        self.make_001(episodes=5)
        episodes_before, auth_before = manifest(self.episodes), manifest(self.auth)
        with self.fail_third(), self.assertRaises(MigrationError) as caught:
            run(self.auth)
        self.assertIn("put back", str(caught.exception))
        self.assertEqual(manifest(self.episodes), episodes_before)
        self.assertEqual(manifest(self.auth), auth_before)
        self.assertEqual(run(self.auth), "upgrade", "and the next try works")

    def test_a_failed_move_while_adopting_rolls_back_the_moves_and_keeps_the_account(self):
        self.make_episodes(5)
        self.accounts().set_password(None, PASSWORD)
        episodes_before = manifest(self.episodes)
        accounts_before = (self.auth / "accounts.json").read_bytes()
        with self.fail_third(), self.assertRaises(MigrationError):
            run(self.auth)
        self.assertEqual(manifest(self.episodes), episodes_before)
        self.assertEqual((self.auth / "accounts.json").read_bytes(), accounts_before)
        self.assertFalse((self.auth / "migration.json").exists())
        self.assertEqual(run(self.auth), "adopt")

    def test_an_episode_in_both_places_stops_the_start(self):
        ids = self.make_001()
        hook_calls = []

        def hook(step):
            hook_calls.append(step)
            if step == "root":
                raise Crash()

        with self.assertRaises(Crash):
            run(self.auth, hook=hook)
        (self.owner_folder() / ids[0]).mkdir()  # the same episode id now exists in both places
        with self.assertRaises(MigrationError) as caught:
            run(self.auth)
        self.assertIn("both places", str(caught.exception))
        self.assertTrue((self.episodes / ids[0] / "meta.json").exists())


class UnexpectedStateTests(Case):
    def refuses(self, text):
        auth_before, episodes_before = (manifest(self.auth) if self.auth.exists() else {}), manifest(self.episodes)
        with self.assertRaises(MigrationError) as caught:
            run(self.auth)
        self.assertIn(text, str(caught.exception))
        self.assertEqual(manifest(self.auth) if self.auth.exists() else {}, auth_before, "nothing in the sign-in folder changed")
        self.assertEqual(manifest(self.episodes), episodes_before, "no episode moved")

    def test_both_password_files_without_a_journal(self):
        self.make_001()
        self.accounts().set_password(None, PASSWORD)
        self.refuses("Both the old password file and the accounts file")

    def test_an_unreadable_file_of_any_kind(self):
        self.make_001()
        (self.auth / "password.json").write_text("{not json")
        self.refuses("can't be read")
        (self.auth / "password.json").unlink()
        auth.set_password(self.auth, PASSWORD, n=FAST)
        (self.auth / "feed.json").write_text("{not json")
        self.refuses("feed.json can't be read")

    def test_an_unreadable_accounts_file(self):
        self.auth.mkdir()
        (self.auth / "accounts.json").write_text("{not json")
        self.refuses("accounts.json")
        (self.auth / "accounts.json").write_text(json.dumps({"v": 3, "accounts": {}}))
        self.refuses("accounts.json")

    def test_no_owner_or_two_owners(self):
        self.make_episodes()
        record = {"username": "a", "role": "member", "active": True}
        (self.auth).mkdir(exist_ok=True)
        (self.auth / "accounts.json").write_text(json.dumps({"v": 2, "accounts": {"aa": record}}))
        self.refuses("exactly one owner")
        (self.auth / "accounts.json").write_text(json.dumps({"v": 2, "accounts": {"aa": {**record, "role": "owner"}, "bb": {**record, "username": "b", "role": "owner"}}}))
        self.refuses("exactly one owner")

    def test_a_journal_this_version_does_not_know(self):
        self.make_001()
        for change in ({"v": 9}, {"kind": "other"}, {"phase": "later"}, {"moves": ["../etc"]}, {"backup": "../elsewhere"}, {"owner": 5}):
            with self.subTest(change=change):
                journal = {"v": 1, "kind": "upgrade", "owner": "aa" * 8, "phase": "moving", "moves": [], "backup": "backup-001-x", **change}
                (self.auth / "migration.json").write_text(json.dumps(journal))
                self.refuses("upgrade notes")
        (self.auth / "migration.json").write_text("{nope")
        self.refuses("upgrade notes")

    def test_a_linked_episode_folder_refuses(self):
        self.make_001()
        elsewhere = self.tmp / "elsewhere"
        elsewhere.mkdir()
        (elsewhere / "meta.json").write_text("{}")
        link = f"{99:032x}"
        os.symlink(elsewhere, self.episodes / link)
        self.refuses(f"{link} is a link")

    def test_a_journal_that_does_not_match_the_accounts_file(self):
        self.make_001()
        self.accounts().set_password(None, PASSWORD)
        (self.auth / "password.json").unlink()
        journal = {"v": 1, "kind": "adopt", "owner": "ff" * 8, "phase": "moving", "moves": [], "backup": None}
        (self.auth / "migration.json").write_text(json.dumps(journal))
        self.refuses("don't match")


class FreshInstallTests(Case):
    def test_episodes_wait_until_the_owner_has_a_password_and_then_move(self):
        ids = self.make_episodes()
        before = manifest(self.episodes)
        self.assertEqual(run(self.auth), "none")
        self.assertEqual(manifest(self.episodes), before)
        self.assertEqual(manifest(self.auth) if self.auth.exists() else {}, {}, "no sign-in files are made for an install with no owner")
        self.accounts().set_password(None, PASSWORD)
        self.assertEqual(run(self.auth), "adopt")
        self.assertEqual(manifest(self.owner_folder()), {k: v for k, v in before.items() if k.split("/")[0] in ids or k in ids})
        self.assertTrue((self.episodes / "notes.txt").exists())
        self.assertFalse((self.auth / "migration.json").exists())
        self.assertEqual(run(self.auth), "none")

    def test_a_002_install_with_members_and_no_loose_episodes_is_left_alone(self):
        self.accounts().set_password(None, PASSWORD)
        self.accounts().add("sam", PASSWORD)
        before = manifest(self.auth)
        self.assertEqual(run(self.auth), "none")
        self.assertEqual(manifest(self.auth), before)


class UndoTests(Case):
    def upgraded(self):
        ids = self.make_001()
        before = manifest(self.episodes)
        run(self.auth)
        return ids, before

    def test_it_puts_back_the_old_files_and_every_episode_including_new_ones(self):
        ids, before = self.upgraded()
        owner = self.accounts().owner()
        with store.account_scope(owner["id"]):
            new = store.new_id()
            store.new_episode_dir(new)
            store.save_meta(new, {"id": new, "title": "Made after"})
        self.accounts().set_password(None, "a new long password")  # ends old sessions
        owner = self.accounts().owner()
        token = SessionStore(self.auth).create(owner["id"], owner["generation"])
        rows = json.loads((self.auth / "sessions.json").read_text())
        rows["strays"] = {"account": "gone-account", "generation": 1, "expires": rows[next(iter(rows))]["expires"], "refreshed": "x"}
        (self.auth / "sessions.json").write_text(json.dumps(rows))
        (self.auth / "usage.json").write_text("{}")
        message = undo(self.auth)
        self.assertIn(f"{len(ids) + 1} episode(s)", message)
        self.assertEqual({k: v for k, v in manifest(self.episodes).items() if k.split("/")[0] in ids}, {k: v for k, v in before.items() if k.split("/")[0] in ids})
        self.assertTrue((self.episodes / new / "meta.json").exists())
        self.assertFalse(store.account_root(owner["id"]).exists())
        record = json.loads((self.auth / "password.json").read_text())
        self.assertEqual(record["v"], 1)
        self.assertTrue(auth.verify_password(record, "a new long password"))
        self.assertFalse(auth.verify_password(record, PASSWORD))
        self.assertEqual(record["generation"], owner["generation"])
        self.assertEqual(json.loads((self.auth / "feed.json").read_text()), {"secret": owner["feed"]})
        sessions = json.loads((self.auth / "sessions.json").read_text())
        self.assertEqual(len(sessions), 2, "the owner's two rows come back (one is already ended by the password change)")
        self.assertNotIn("strays", sessions)
        self.assertTrue(all("account" not in row for row in sessions.values()))
        self.assertIn(hashlib.sha256(token.encode()).hexdigest(), sessions)
        self.assertFalse((self.auth / "accounts.json").exists())
        self.assertFalse((self.auth / "usage.json").exists())

    def test_going_forward_again_after_an_undo_works(self):
        ids, before = self.upgraded()
        undo(self.auth)
        self.assertEqual(run(self.auth), "upgrade")
        self.assert_upgraded(ids, before)

    def test_it_refuses_while_readcast_runs(self):
        self.upgraded()
        fd = hold_server_lock(self.auth)
        self.addCleanup(os.close, fd)
        before = manifest(self.auth)
        with self.assertRaises(MigrationError) as caught:
            undo(self.auth)
        self.assertEqual(str(caught.exception), "Stop Readcast first.")
        self.assertEqual(manifest(self.auth, skip={"server.lock"}), {k: v for k, v in before.items() if k != "server.lock"})

    def refuses_unchanged(self, text):
        auth_before, episodes_before = manifest(self.auth, skip={"server.lock", ".lock"}), manifest(self.episodes)
        with self.assertRaises(MigrationError) as caught:
            undo(self.auth)
        self.assertIn(text, str(caught.exception))
        self.assertEqual(manifest(self.auth, skip={"server.lock", ".lock"}), auth_before)
        self.assertEqual(manifest(self.episodes), episodes_before)

    def test_it_refuses_with_members_an_open_journal_or_a_name_clash(self):
        ids, _ = self.upgraded()
        self.accounts().add("sam", PASSWORD)
        self.refuses_unchanged("Other people have accounts")
        self.accounts().remove("sam")
        (self.auth / "migration.json").write_text("{}")
        self.refuses_unchanged("half-done")
        (self.auth / "migration.json").unlink()
        (self.episodes / ids[0]).mkdir()
        self.refuses_unchanged(f"already an episode folder {ids[0]}")

    def test_it_refuses_while_a_share_link_exists_and_works_after_stop_sharing(self):
        from pdf_podcast.shares import Shares

        self.upgraded()
        owner = self.accounts().owner()
        shares = Shares(self.auth)
        shares.create(owner["id"], "a" * 32)
        self.refuses_unchanged("Run `readcast stop-sharing owner` first")
        self.accounts().add("sam", PASSWORD)  # the member check comes first
        self.refuses_unchanged("Other people have accounts")
        self.accounts().remove("sam")
        self.assertEqual(shares.stop_all(owner["id"]), 1)
        self.assertTrue((self.auth / "shares.json").exists())  # empty, but there
        undo(self.auth)
        self.assertFalse((self.auth / "shares.json").exists())

    def test_it_refuses_on_a_install_with_no_accounts(self):
        self.auth.mkdir()
        self.refuses_unchanged("nothing to undo")

    def test_a_failure_part_way_leaves_the_accounts_layout_whole(self):
        ids, _ = self.upgraded()
        real, count = os.rename, []

        def flaky(src, dst, *args, **kwargs):
            count.append(1)
            if len(count) == 2:
                raise OSError(5, "Input/output error")
            return real(src, dst, *args, **kwargs)

        before_owner = manifest(self.owner_folder())
        with mock.patch("pdf_podcast.migrate_undo.os.rename", flaky), self.assertRaises(MigrationError):
            undo(self.auth)
        self.assertEqual(manifest(self.owner_folder()), before_owner)
        self.assertTrue((self.auth / "accounts.json").exists())
        self.assertFalse((self.auth / "password.json").exists())
        self.assertFalse([p for p in self.episodes.iterdir() if p.name in ids])
        self.assertIsNotNone(self.accounts().verify("owner", PASSWORD))

    def test_an_undone_install_with_no_sessions_file_is_fine(self):
        self.make_001(sessions=False)
        run(self.auth)
        undo(self.auth)
        self.assertFalse((self.auth / "sessions.json").exists())


class CommandTests(Case):
    def test_commands_wait_for_the_upgrade_to_finish(self):
        self.make_001()
        for argv in (["list-users"], ["set-limits", "sam"], ["disable-user", "sam"]):
            with mock.patch("sys.stderr"):
                self.assertEqual(cli_accounts.run_argv(argv, self.auth, FAST), 1)
        (self.auth / "password.json").unlink()
        self.accounts().set_password(None, PASSWORD)
        (self.auth / "migration.json").write_text("{}")
        errors = []
        with mock.patch("sys.stderr") as err:
            err.write = errors.append
            self.assertEqual(cli_accounts.run_argv(["list-users"], self.auth, FAST), 1)
        self.assertIn("Start Readcast once to finish the upgrade.", "".join(errors))

    def test_migrate_undo_runs_through_the_command_line(self):
        self.make_001()
        run(self.auth)
        with mock.patch("sys.stdout"):
            self.assertEqual(cli_accounts.run_argv(["migrate", "--undo"], self.auth, FAST), 0)
        self.assertTrue((self.auth / "password.json").exists())
        with mock.patch("sys.stderr"):
            self.assertEqual(cli_accounts.run_argv(["migrate", "--undo"], self.auth, FAST), 1)
            self.assertEqual(cli_accounts.run_argv(["migrate"], self.auth, FAST), 1)


class ServeTests(Case):
    """The real server: it upgrades on its first start, and only one of them can run on a sign-in folder."""

    def start(self, port):
        env = {**os.environ, "PYTHONPATH": str(ROOT / "src")}
        return subprocess.Popen([sys.executable, "-m", "pdf_podcast.server", "serve", "--port", str(port)], env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)

    def free_port(self):
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            return probe.getsockname()[1]

    def test_serve_upgrades_first_and_a_second_server_is_refused(self):
        ids = self.make_001()
        port = self.free_port()
        first = self.start(port)
        self.addCleanup(first.kill)
        deadline = time.time() + 30
        while time.time() < deadline:
            try:
                urllib.request.urlopen(f"http://127.0.0.1:{port}/static/icon.svg", timeout=1)
                break
            except OSError:
                time.sleep(0.2)
        else:
            self.fail("the server did not start")
        owner = self.accounts().owner()
        self.assertTrue(all((store.account_root(owner["id"]) / i / "meta.json").exists() for i in ids))
        second = self.start(self.free_port())
        self.addCleanup(second.kill)
        _, err = second.communicate(timeout=30)
        self.assertEqual(second.returncode, 1)
        self.assertIn("already running", err)
        self.assertEqual(self.accounts().owner()["id"], owner["id"])

    def test_serve_refuses_an_install_it_cannot_make_sense_of(self):
        self.make_001()
        self.accounts().set_password(None, PASSWORD)
        proc = self.start(self.free_port())
        self.addCleanup(proc.kill)
        _, err = proc.communicate(timeout=30)
        self.assertEqual(proc.returncode, 1)
        self.assertIn("Both the old password file and the accounts file", err)


if __name__ == "__main__":
    unittest.main()

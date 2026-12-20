"""The accounts file: usernames, passwords, roles, feed links, limits, the shared lock and the same-time sign-in check."""

import json
import multiprocessing
import os
import shutil
import stat
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

from pdf_podcast import auth, store
from pdf_podcast.accounts import DEFAULT_LIMITS, AccountError, Accounts, normalize_username

FAST = 2**4  # scrypt cost for tests only
GOOD = "correct horse battery"


def _add_many(directory: str, prefix: str, count: int) -> None:
    accounts = Accounts(Path(directory), n=FAST)
    for i in range(count):
        accounts.add(f"{prefix}{i}", GOOD)


def _bump_many(directory: str, account_id: str, count: int) -> None:
    accounts = Accounts(Path(directory), n=FAST)
    for _ in range(count):
        accounts.update(lambda records: records[account_id].update(generation=records[account_id]["generation"] + 1))


class TempAuth(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp(prefix="readcast-accounts-"))
        self.addCleanup(shutil.rmtree, self.root, True)
        self.dir = self.root / "readcast"
        env = mock.patch.dict(os.environ, {"PDF_PODCAST_HOME": str(self.root / "home")})
        env.start()
        self.addCleanup(env.stop)
        self.accounts = Accounts(self.dir, n=FAST)


class UsernameTests(unittest.TestCase):
    def test_trimmed_and_lower_cased(self):
        self.assertEqual(normalize_username("  Sam_1  "), "sam_1")

    def test_length_and_character_rules(self):
        for ok in ("ab", "a" * 32, "9a", "a-b_c", "01"):
            self.assertEqual(normalize_username(ok), ok)
        for bad in ("a", "a" * 33, "-ab", "_ab", "a b", "sam!", "é", "", None, "a/b", "../x"):
            with self.assertRaises(AccountError, msg=repr(bad)):
                normalize_username(bad)


class AccountRuleTests(TempAuth):
    def test_nothing_exists_until_the_first_change(self):
        self.assertFalse(self.accounts.has_accounts())
        self.assertIsNone(self.accounts.owner())
        self.assertFalse(self.dir.exists())

    def test_the_first_set_password_makes_the_owner_named_owner(self):
        account, created = self.accounts.set_password(None, GOOD)
        self.assertTrue(created)
        self.assertEqual((account["username"], account["role"], account["active"], account["limits"]), ("owner", "owner", True, None))
        self.assertRegex(account["id"], r"^[0-9a-f]{16}$")
        self.assertGreaterEqual(len(account["feed"]), 40)
        self.assertEqual(self.accounts.owner()["id"], account["id"])

    def test_members_need_an_owner_first(self):
        with self.assertRaisesRegex(AccountError, "No owner yet. Run readcast set-password first."):
            self.accounts.add("sam", GOOD)
        self.assertFalse((self.dir / "accounts.json").exists())

    def test_adding_a_member(self):
        owner = self.accounts.set_password(None, GOOD)[0]
        sam = self.accounts.add("  Sam ", GOOD)
        self.assertEqual((sam["username"], sam["role"], sam["active"], sam["limits"]), ("sam", "member", True, DEFAULT_LIMITS))
        self.assertEqual(sam["generation"], 1)
        self.assertNotEqual(sam["id"], owner["id"])
        self.assertNotEqual(sam["feed"], owner["feed"])
        self.assertEqual([a["username"] for a in self.accounts.all()], ["owner", "sam"])
        self.assertEqual(self.accounts.by_username("SAM")["id"], sam["id"])
        self.assertEqual(self.accounts.by_id(sam["id"])["username"], "sam")

    def test_usernames_are_unique_whatever_the_case(self):
        self.accounts.set_password(None, GOOD)
        self.accounts.add("sam", GOOD)
        for taken in ("sam", "SAM", " Sam ", "owner"):
            with self.assertRaisesRegex(AccountError, "taken"):
                self.accounts.add(taken, GOOD)
        self.assertEqual(len(self.accounts.all()), 2)

    def test_a_bad_password_or_name_changes_nothing(self):
        self.accounts.set_password(None, GOOD)
        before = (self.dir / "accounts.json").read_bytes()
        for name, password in (("sam", "a" * 7), ("sam", "x" * 1025), ("sam", " " * 12), ("sam", " " * 8), ("s", GOOD), ("a b", GOOD)):
            with self.assertRaises(ValueError):
                self.accounts.add(name, password)
        self.assertEqual((self.dir / "accounts.json").read_bytes(), before)

    def test_add_accepts_the_shortest_password(self):
        self.accounts.set_password(None, GOOD)
        self.accounts.add("sam", "a" * 8)
        self.assertIsNotNone(self.accounts.verify("sam", "a" * 8))

    def test_set_password_signs_out_only_that_person(self):
        owner = self.accounts.set_password(None, GOOD)[0]
        sam = self.accounts.add("sam", GOOD)
        changed, created = self.accounts.set_password("sam", GOOD + "!")
        self.assertFalse(created)
        self.assertEqual(changed["generation"], sam["generation"] + 1)
        self.assertEqual(self.accounts.by_id(owner["id"])["generation"], owner["generation"])
        self.assertIsNotNone(self.accounts.verify("sam", GOOD + "!"))
        self.assertIsNone(self.accounts.verify("sam", GOOD))

    def test_plain_set_password_means_the_owner(self):
        owner = self.accounts.set_password(None, GOOD)[0]
        self.accounts.add("sam", GOOD)
        again, created = self.accounts.set_password(None, GOOD + "!")
        self.assertFalse(created)
        self.assertEqual((again["id"], again["generation"], again["feed"]), (owner["id"], 2, owner["feed"]))

    def test_set_password_for_an_unknown_person_or_before_an_owner_changes_nothing(self):
        with self.assertRaisesRegex(AccountError, "No owner yet"):
            self.accounts.set_password("sam", GOOD)
        self.accounts.set_password(None, GOOD)
        with self.assertRaisesRegex(AccountError, "no account named nobody"):
            self.accounts.set_password("nobody", GOOD)

    def test_disable_and_enable(self):
        self.accounts.set_password(None, GOOD)
        sam = self.accounts.add("sam", GOOD)
        self.assertFalse(self.accounts.set_active("sam", False)["active"])
        self.assertIsNone(self.accounts.verify("sam", GOOD))
        self.assertIsNone(self.accounts.by_feed_secret(sam["feed"]))
        self.assertEqual(self.accounts.by_feed_secret(sam["feed"], active_only=False)["id"], sam["id"])
        back = self.accounts.set_active("sam", True)
        self.assertEqual(back["feed"], sam["feed"])
        self.assertIsNotNone(self.accounts.verify("sam", GOOD))
        self.assertEqual(self.accounts.by_feed_secret(sam["feed"])["id"], sam["id"])

    def test_the_owner_is_protected(self):
        self.accounts.set_password(None, GOOD)
        before = (self.dir / "accounts.json").read_bytes()
        for action in (lambda: self.accounts.set_active("owner", False), lambda: self.accounts.remove("owner"), lambda: self.accounts.set_limits("owner", scripts=3)):
            with self.assertRaises(AccountError):
                action()
        self.assertEqual((self.dir / "accounts.json").read_bytes(), before)

    def test_limits(self):
        self.accounts.set_password(None, GOOD)
        self.accounts.add("sam", GOOD)
        one = self.accounts.set_limits("sam", scripts=2)["limits"]
        self.assertEqual(one, {**DEFAULT_LIMITS, "scripts": 2})
        two = self.accounts.set_limits("sam", storage_gb=0.5, rewrites=0)["limits"]
        self.assertEqual(two, {"scripts": 2, "rewrites": 0, "storage_bytes": 500_000_000})
        for edge in ({"scripts": 1000}, {"scripts": 0}, {"storage_gb": 1000}, {"storage_gb": 0.1}):
            self.accounts.set_limits("sam", **edge)
        for bad in ({"scripts": -1}, {"scripts": 1001}, {"rewrites": 1001}, {"storage_gb": 0.09}, {"storage_gb": 1001}):
            with self.assertRaises(AccountError, msg=str(bad)):
                self.accounts.set_limits("sam", **bad)

    def test_a_feed_reset_changes_only_that_account(self):
        owner = self.accounts.set_password(None, GOOD)[0]
        sam = self.accounts.add("sam", GOOD)
        new = self.accounts.reset_feed(sam["id"])
        self.assertNotEqual(new, sam["feed"])
        self.assertIsNone(self.accounts.by_feed_secret(sam["feed"]))
        self.assertEqual(self.accounts.by_feed_secret(new)["id"], sam["id"])
        self.assertEqual(self.accounts.by_feed_secret(owner["feed"])["id"], owner["id"])
        for odd in ("", None, "x", owner["feed"] + "x"):
            self.assertIsNone(self.accounts.by_feed_secret(odd))

    def test_remove_deletes_the_account_its_sessions_usage_and_episodes(self):
        self.accounts.set_password(None, GOOD)
        sam = self.accounts.add("sam", GOOD)
        other = self.accounts.add("kim", GOOD)
        sessions = auth.SessionStore(self.dir)
        gone_token = sessions.create(sam["id"], 1)
        kept_token = sessions.create(other["id"], 1)
        (self.dir / "usage.json").write_text(json.dumps({sam["id"]: {"scripts": 2}, other["id"]: {"scripts": 1}}))
        for who in (sam, other):
            folder = store.account_root(who["id"]) / ("a" * 32)
            folder.mkdir(parents=True)
            (folder / "meta.json").write_text("{}")
        self.accounts.remove("SAM")
        self.assertIsNone(self.accounts.by_username("sam"))
        self.assertFalse(store.account_root(sam["id"]).exists())
        self.assertTrue(store.account_root(other["id"]).exists())
        rows = json.loads((self.dir / "sessions.json").read_text())
        self.assertEqual({row["account"] for row in rows.values()}, {other["id"]})
        self.assertEqual(json.loads((self.dir / "usage.json").read_text()), {other["id"]: {"scripts": 1}})
        self.assertIsNone(sessions.check(gone_token, self.accounts)[0])
        self.assertEqual(sessions.check(kept_token, self.accounts)[0], other["id"])
        self.accounts.add("sam", GOOD)  # the name is free again, and it is a different person
        self.assertNotEqual(self.accounts.by_username("sam")["id"], sam["id"])

    def test_the_folder_and_file_are_private(self):
        self.accounts.set_password(None, GOOD)
        self.assertEqual(stat.S_IMODE(self.dir.stat().st_mode), 0o700)
        for name in ("accounts.json", ".lock"):
            self.assertEqual(stat.S_IMODE((self.dir / name).stat().st_mode), 0o600, name)
        self.assertNotIn(GOOD, (self.dir / "accounts.json").read_text())

    def test_a_replacement_in_the_same_clock_tick_is_noticed(self):
        self.accounts.set_password(None, GOOD)
        server_view = Accounts(self.dir, n=FAST)
        self.assertEqual(server_view.owner()["generation"], 1)
        old = (self.dir / "accounts.json").stat()
        self.accounts.set_password(None, GOOD + "!")
        os.utime(self.dir / "accounts.json", ns=(old.st_atime_ns, old.st_mtime_ns))
        self.assertEqual(server_view.owner()["generation"], 2)

    def test_a_new_account_is_seen_by_a_running_server_view(self):
        self.accounts.set_password(None, GOOD)
        server_view = Accounts(self.dir, n=FAST)
        self.assertIsNone(server_view.verify("sam", GOOD))
        self.accounts.add("sam", GOOD)
        self.assertIsNotNone(server_view.verify("sam", GOOD))

    def test_a_damaged_file_means_no_accounts_and_refuses_changes(self):
        self.dir.mkdir(parents=True)
        (self.dir / "accounts.json").write_text("{nope")
        self.assertFalse(self.accounts.has_accounts())
        with self.assertRaisesRegex(AccountError, "damaged"):
            self.accounts.set_password(None, GOOD)
        self.assertEqual((self.dir / "accounts.json").read_text(), "{nope")


    def test_a_file_of_the_wrong_shape_is_refused_not_overwritten(self):
        self.dir.mkdir(parents=True)
        for text in ('{"v": 3, "accounts": {}}', '{"accounts": {}}', '[]', '{"v": 2, "accounts": []}'):
            (self.dir / "accounts.json").write_text(text)
            with self.assertRaisesRegex(AccountError, "damaged"):
                self.accounts.add("sam", GOOD)
            self.assertEqual((self.dir / "accounts.json").read_text(), text)


class SignInCheckTests(TempAuth):
    def setUp(self):
        super().setUp()
        self.accounts.set_password(None, GOOD)
        self.accounts.add("sam", GOOD)
        self.accounts.add("off", GOOD)
        self.accounts.set_active("off", False)
        self.accounts.warm_up()

    def count_scrypt_calls(self, username, password):
        calls = []
        real = auth._scrypt

        def counting(*args, **kwargs):
            calls.append(args[2])
            return real(*args, **kwargs)

        with mock.patch("pdf_podcast.auth._scrypt", counting):
            result = self.accounts.verify(username, password)
        return result, calls

    def test_right_and_wrong_answers(self):
        self.assertEqual(self.accounts.verify("Sam", GOOD)["username"], "sam")
        self.assertEqual(self.accounts.verify("  owner ", GOOD)["role"], "owner")
        self.assertIsNone(self.accounts.verify("sam", GOOD + "x"))
        self.assertIsNone(self.accounts.verify("sam", ""))
        self.assertIsNone(self.accounts.verify("sam", None))

    def test_unknown_disabled_and_wrong_all_run_exactly_one_scrypt(self):
        for username, password in (("sam", GOOD), ("sam", "wrong horse battery"), ("nobody", GOOD), ("off", GOOD), ("not a name!", GOOD), ("", GOOD)):
            result, calls = self.count_scrypt_calls(username, password)
            self.assertEqual(len(calls), 1, (username, calls))
            self.assertEqual(result is not None, (username, password) == ("sam", GOOD))

    def test_the_stand_in_record_has_the_same_cost_as_a_real_one(self):
        _, calls = self.count_scrypt_calls("nobody", GOOD)
        self.assertEqual(calls, [FAST])


class LockTests(TempAuth):
    def test_two_processes_changing_the_file_at_once_lose_nothing(self):
        owner = self.accounts.set_password(None, GOOD)[0]
        ctx = multiprocessing.get_context("spawn")
        jobs = [
            ctx.Process(target=_add_many, args=(str(self.dir), "a", 8)),
            ctx.Process(target=_add_many, args=(str(self.dir), "b", 8)),
            ctx.Process(target=_bump_many, args=(str(self.dir), owner["id"], 25)),
            ctx.Process(target=_bump_many, args=(str(self.dir), owner["id"], 25)),
        ]
        for job in jobs:
            job.start()
        for job in jobs:
            job.join(120)
            self.assertEqual(job.exitcode, 0)
        fresh = Accounts(self.dir, n=FAST)
        self.assertEqual(len(fresh.all()), 17)
        self.assertEqual(fresh.owner()["generation"], 1 + 50)

    def test_threads_in_one_process_lose_nothing_and_the_lock_can_be_taken_again(self):
        self.accounts.set_password(None, GOOD)
        errors = []

        def add(i):
            try:
                Accounts(self.dir, n=FAST).add(f"t{i}", GOOD)
            except Exception as exc:  # pragma: no cover
                errors.append(exc)

        threads = [threading.Thread(target=add, args=(i,)) for i in range(10)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual(errors, [])
        self.assertEqual(len(self.accounts.all()), 11)
        with auth_lock(self.dir):
            with auth_lock(self.dir):  # the same thread may take it again
                pass

    def test_server_lock_probe(self):
        from pdf_podcast.authfiles import hold_server_lock

        self.assertFalse(self.accounts.server_running())
        fd = hold_server_lock(self.dir)
        try:
            self.assertTrue(self.accounts.server_running())
            self.assertIsNone(hold_server_lock(self.dir))
        finally:
            os.close(fd)
        self.assertFalse(self.accounts.server_running())


def auth_lock(directory):
    from pdf_podcast.authfiles import dir_lock

    return dir_lock(directory)


if __name__ == "__main__":
    unittest.main()

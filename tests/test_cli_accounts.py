"""The `readcast` account commands: what each prints, when each refuses, and that a refusal changes nothing."""

import io
import json
import os
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from pdf_podcast import auth, cli_accounts, store
from pdf_podcast.accounts import Accounts
from pdf_podcast.shares import Shares

FAST = 2**4
GOOD = "correct horse battery"
TOO_LONG_OR_SHORT = "The password must be 8 to 1,024 characters."
ONLY_SPACES = "The password can't be only spaces."
BAD_PASSWORDS = (("a" * 7, TOO_LONG_OR_SHORT), ("x" * 1025, TOO_LONG_OR_SHORT), (" " * 8, ONLY_SPACES))


class CliCase(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp(prefix="readcast-cli-"))
        self.addCleanup(shutil.rmtree, self.root, True)
        self.dir = self.root / "readcast"
        env = mock.patch.dict(os.environ, {"PDF_PODCAST_HOME": str(self.root / "home")})
        env.start()
        self.addCleanup(env.stop)
        self.accounts = Accounts(self.dir, n=FAST)

    def cli(self, *argv, entries=(), tty=True, confirm=""):
        stdin = mock.Mock()
        stdin.isatty.return_value = tty
        out, err = io.StringIO(), io.StringIO()
        with mock.patch("sys.stdin", stdin), mock.patch("getpass.getpass", side_effect=list(entries)), mock.patch("builtins.input", return_value=confirm), mock.patch(
            "sys.stdout", out
        ), mock.patch("sys.stderr", err):
            code = cli_accounts.run_argv(list(argv), self.dir, n=FAST)
        return code, out.getvalue(), err.getvalue()

    def snapshot(self):
        return {p.name: p.read_bytes() for p in self.dir.iterdir() if p.is_file()} if self.dir.exists() else {}

    def refuses(self, *argv, says, said_first=False, **kw):
        before = self.snapshot()
        code, out, err = self.cli(*argv, **kw)
        self.assertEqual(code, 1, (argv, out, err))
        if not said_first:
            self.assertEqual(out, "", argv)
        self.assertIn(says, err, argv)
        self.assertEqual(len(err.strip().splitlines()), 1, "one plain line")
        self.assertEqual(self.snapshot(), before, f"{argv} changed something")

    def episode(self, account, title="One"):
        folder = store.account_root(account["id"]) / os.urandom(16).hex()
        folder.mkdir(parents=True)
        (folder / "meta.json").write_text(json.dumps({"title": title}))
        (folder / "episode.mp3").write_bytes(b"x" * 3000)


class OwnerSetPasswordTests(CliCase):
    def test_on_a_fresh_install_it_creates_the_owner_and_says_the_username(self):
        code, out, _ = self.cli("set-password", entries=[GOOD, GOOD])
        self.assertEqual(code, 0)
        self.assertIn("Username: owner", out)
        self.assertEqual(self.accounts.owner()["username"], "owner")
        self.assertIsNotNone(self.accounts.verify("owner", GOOD))

    def test_with_an_owner_it_replaces_the_password_and_signs_out_only_the_owner(self):
        owner = self.accounts.set_password(None, GOOD)[0]
        sam = self.accounts.add("sam", GOOD)
        code, out, _ = self.cli("set-password", entries=[GOOD + "!", GOOD + "!"])
        self.assertEqual(code, 0)
        self.assertNotIn("Username:", out)
        self.assertEqual(self.accounts.by_id(owner["id"])["generation"], 2)
        self.assertEqual(self.accounts.by_id(sam["id"])["generation"], 1)
        self.assertIsNotNone(self.accounts.verify("owner", GOOD + "!"))

    def test_with_a_username_it_changes_that_person_only(self):
        owner = self.accounts.set_password(None, GOOD)[0]
        sam = self.accounts.add("sam", GOOD)
        code, out, _ = self.cli("set-password", "Sam", entries=[GOOD + "!", GOOD + "!"])
        self.assertEqual(code, 0)
        self.assertIn("sam", out)
        self.assertEqual(self.accounts.by_id(sam["id"])["generation"], 2)
        self.assertEqual(self.accounts.by_id(owner["id"])["generation"], 1)
        self.assertIsNone(self.accounts.verify("sam", GOOD))

    def test_refusals(self):
        self.refuses("set-password", "sam", entries=[GOOD, GOOD], says="No owner yet. Run readcast set-password first.")
        self.refuses("set-password", entries=[GOOD, GOOD], tty=False, says="needs a terminal")
        self.cli("set-password", entries=[GOOD, GOOD])
        self.accounts.add("sam", GOOD)
        self.refuses("set-password", "nobody", entries=[GOOD, GOOD], says="no account named nobody")
        self.refuses("set-password", "bad name!", entries=[GOOD, GOOD], says="Usernames are")
        self.refuses("set-password", entries=[GOOD + "a", GOOD + "b"], says="don't match")
        for bad, says in BAD_PASSWORDS:
            self.refuses("set-password", "sam", entries=[bad, bad], says=says)

    def test_it_accepts_8_characters_and_never_trims(self):
        self.accounts.set_password(None, GOOD)
        sam = self.accounts.add("sam", GOOD)
        code, _, _ = self.cli("set-password", "sam", entries=["a" * 8, "a" * 8])
        self.assertEqual(code, 0)
        self.assertEqual(self.accounts.by_id(sam["id"])["generation"], 2)
        self.assertIsNotNone(self.accounts.verify("sam", "a" * 8))
        code, _, _ = self.cli("set-password", "sam", entries=["  abcdef", "  abcdef"])
        self.assertEqual(code, 0)
        self.assertIsNotNone(self.accounts.verify("sam", "  abcdef"))
        self.assertIsNone(self.accounts.verify("sam", "abcdef"))

    def test_ctrl_d_cancels_without_changing_anything(self):
        self.cli("set-password", entries=[GOOD, GOOD])
        before = self.snapshot()
        with mock.patch("sys.stdin", mock.Mock(isatty=lambda: True)), mock.patch("getpass.getpass", side_effect=EOFError), mock.patch("sys.stderr", io.StringIO()) as err:
            code = cli_accounts.run_argv(["set-password"], self.dir, n=FAST)
        self.assertEqual(code, 1)
        self.assertIn("Cancelled", err.getvalue())
        self.assertEqual(self.snapshot(), before)


class AddUserTests(CliCase):
    def setUp(self):
        super().setUp()
        self.cli("set-password", entries=[GOOD, GOOD])

    def test_adds_a_member_who_can_sign_in_at_once_and_has_their_own_feed(self):
        code, out, _ = self.cli("add-user", "  Sam ", entries=[GOOD, GOOD])
        self.assertEqual(code, 0)
        self.assertIn("sam", out)
        sam = self.accounts.by_username("sam")
        self.assertEqual((sam["role"], sam["active"]), ("member", True))
        self.assertIsNotNone(Accounts(self.dir, n=FAST).verify("sam", GOOD))
        self.assertNotEqual(sam["feed"], self.accounts.owner()["feed"])
        self.assertNotIn(sam["feed"], out)

    def test_refusals_change_nothing(self):
        self.cli("add-user", "sam", entries=[GOOD, GOOD])
        self.refuses("add-user", "sam", entries=[GOOD, GOOD], says="taken")
        self.refuses("add-user", "SAM", entries=[GOOD, GOOD], says="taken")
        self.refuses("add-user", "owner", entries=[GOOD, GOOD], says="taken")
        for bad in ("a", "a" * 33, "_x", "a b", "é!"):
            self.refuses("add-user", bad, entries=[GOOD, GOOD], says="Usernames are")
        self.refuses("add-user", "kim", entries=[GOOD + "a", GOOD + "b"], says="don't match")
        for bad, says in BAD_PASSWORDS:
            self.refuses("add-user", "kim", entries=[bad, bad], says=says)
        self.refuses("add-user", "kim", entries=[GOOD, GOOD], tty=False, says="needs a terminal")
        self.assertEqual([a["username"] for a in self.accounts.all()], ["owner", "sam"])

    def test_it_accepts_8_characters_and_never_trims(self):
        code, _, _ = self.cli("add-user", "kim", entries=["a" * 8, "a" * 8])
        self.assertEqual(code, 0)
        self.assertIsNotNone(self.accounts.verify("kim", "a" * 8))
        code, _, _ = self.cli("add-user", "lee", entries=["  abcdef", "  abcdef"])
        self.assertEqual(code, 0)
        self.assertIsNotNone(self.accounts.verify("lee", "  abcdef"))
        self.assertIsNone(self.accounts.verify("lee", "abcdef"))

    def test_before_an_owner_exists(self):
        shutil.rmtree(self.dir)
        self.refuses("add-user", "sam", entries=[GOOD, GOOD], says="No owner yet. Run readcast set-password first.")


class ListUsersTests(CliCase):
    def test_lists_role_state_episodes_and_disk_and_never_secrets(self):
        owner = self.accounts.set_password(None, GOOD)[0]
        sam = self.accounts.add("sam", GOOD)
        self.accounts.set_active("sam", False)
        self.episode(owner)
        self.episode(owner)
        self.episode(sam)
        auth.SessionStore(self.dir).create(owner["id"], 1)
        code, out, err = self.cli("list-users", tty=False)  # piped: no terminal at all
        self.assertEqual((code, err), (0, ""))
        rows = [line.split() for line in out.strip().splitlines()]
        self.assertEqual(rows[0], ["USERNAME", "ROLE", "ACTIVE", "EPISODES", "SHARED", "DISK"])
        self.assertEqual(rows[1][:5], ["owner", "owner", "yes", "2", "0"])
        self.assertEqual(rows[2][:5], ["sam", "member", "no", "1", "0"])
        for secret in (owner["feed"], sam["feed"], owner["hash"], GOOD):
            self.assertNotIn(secret, out)
        self.assertNotIn("\x1b", out)

    def test_an_account_with_no_folder_has_nothing(self):
        self.accounts.set_password(None, GOOD)
        _, out, _ = self.cli("list-users", tty=False)
        self.assertEqual(out.strip().splitlines()[1].split()[3:6], ["0", "0", "0"])
        self.assertFalse(store.account_root(self.accounts.owner()["id"]).exists(), "listing creates nothing")


class SharingTests(CliCase):
    def setUp(self):
        super().setUp()
        self.owner = self.accounts.set_password(None, GOOD)[0]
        self.sam = self.accounts.add("sam", GOOD)
        self.shares = Shares(self.dir)

    def test_list_users_counts_shared_episodes_including_a_disabled_accounts(self):
        self.shares.create(self.owner["id"], "a" * 32)
        self.shares.create(self.sam["id"], "b" * 32)
        self.shares.create(self.sam["id"], "c" * 32)
        self.accounts.set_active("sam", False)
        _, out, _ = self.cli("list-users", tty=False)
        rows = [line.split() for line in out.strip().splitlines()]
        self.assertEqual([r[4] for r in rows[1:]], ["1", "2"])
        for row in self.shares._read():
            self.assertNotIn(row, out)

    def test_stop_sharing_asks_for_the_name_then_stops_every_link_of_that_account_only(self):
        self.shares.create(self.owner["id"], "a" * 32)
        mine = [self.shares.create(self.sam["id"], "b" * 32), self.shares.create(self.sam["id"], "c" * 32)]
        code, out, err = self.cli("stop-sharing", "sam", confirm="sam")
        self.assertEqual((code, err), (0, ""))
        self.assertIn("Stopped 2 share link(s) of sam.", out)
        self.assertEqual(self.shares.ids_for(self.sam["id"]), set())
        self.assertEqual(self.shares.ids_for(self.owner["id"]), {"a" * 32})
        self.assertTrue(all(self.shares.lookup(t, self.accounts) is None for t in mine))

    def test_it_works_on_the_owners_own_links(self):
        self.shares.create(self.owner["id"], "a" * 32)
        self.assertEqual(self.cli("stop-sharing", "owner", confirm="owner")[0], 0)
        self.assertFalse(self.shares.any())

    def test_a_wrong_confirmation_changes_nothing(self):
        self.shares.create(self.sam["id"], "b" * 32)
        self.refuses("stop-sharing", "sam", confirm="nope", says="Nothing was changed", said_first=True)
        self.assertEqual(self.shares.ids_for(self.sam["id"]), {"b" * 32})

    def test_it_needs_a_terminal_when_there_is_something_to_stop(self):
        self.shares.create(self.sam["id"], "b" * 32)
        self.refuses("stop-sharing", "sam", tty=False, confirm="sam", says="needs a terminal")
        self.assertEqual(self.shares.ids_for(self.sam["id"]), {"b" * 32})

    def test_with_nothing_to_stop_it_asks_nothing_and_exits_zero(self):
        code, out, err = self.cli("stop-sharing", "sam", tty=False)
        self.assertEqual((code, out, err), (0, "sam has no shared episodes.\n", ""))

    def test_an_unknown_name_is_refused(self):
        self.refuses("stop-sharing", "nobody", says="no account named nobody")


class DisableEnableTests(CliCase):
    def setUp(self):
        super().setUp()
        self.owner = self.accounts.set_password(None, GOOD)[0]
        self.sam = self.accounts.add("sam", GOOD)

    def test_disable_then_enable_keeps_the_feed_and_the_episodes(self):
        self.episode(self.sam)
        code, out, _ = self.cli("disable-user", "sam")
        self.assertEqual(code, 0)
        self.assertIn("episodes stay on disk", out)
        self.assertFalse(self.accounts.by_username("sam")["active"])
        self.assertIsNone(self.accounts.verify("sam", GOOD))
        self.assertTrue(store.account_root(self.sam["id"]).exists())
        code, out, _ = self.cli("enable-user", "SAM")
        self.assertEqual(code, 0)
        self.assertIsNotNone(self.accounts.verify("sam", GOOD))
        self.assertEqual(self.accounts.by_username("sam")["feed"], self.sam["feed"])

    def test_refusals(self):
        self.refuses("disable-user", "owner", says="owner")
        self.refuses("enable-user", "owner", says="owner")
        self.refuses("disable-user", "nobody", says="no account named nobody")
        self.refuses("enable-user", "nobody", says="no account named nobody")
        self.refuses("disable-user", "bad name!", says="Usernames are")


class RemoveUserTests(CliCase):
    def setUp(self):
        super().setUp()
        self.owner = self.accounts.set_password(None, GOOD)[0]
        self.sam = self.accounts.add("sam", GOOD)
        self.episode(self.sam)
        self.episode(self.owner)

    def test_typing_the_name_again_removes_everything_of_theirs_only(self):
        sessions = auth.SessionStore(self.dir)
        token = sessions.create(self.sam["id"], 1)
        code, out, _ = self.cli("remove-user", "sam", confirm=" SAM ")
        self.assertEqual(code, 0)
        self.assertIn("all 1 of their episodes", out)
        self.assertIsNone(self.accounts.by_username("sam"))
        self.assertFalse(store.account_root(self.sam["id"]).exists())
        self.assertTrue(store.account_root(self.owner["id"]).exists())
        self.assertIsNone(sessions.check(token, self.accounts)[0])
        self.assertIsNone(self.accounts.by_feed_secret(self.sam["feed"], active_only=False))

    def test_a_wrong_confirmation_removes_nothing(self):
        self.refuses("remove-user", "sam", confirm="sa", says="Nothing was removed", said_first=True)
        self.refuses("remove-user", "sam", confirm="", says="Nothing was removed", said_first=True)
        self.assertTrue(store.account_root(self.sam["id"]).exists())

    def test_refusals(self):
        self.refuses("remove-user", "owner", confirm="owner", says="owner")
        self.refuses("remove-user", "nobody", confirm="nobody", says="no account named nobody")
        self.refuses("remove-user", "sam", confirm="sam", tty=False, says="needs a terminal")
        self.assertIsNotNone(self.accounts.by_username("sam"))


class SetLimitsTests(CliCase):
    def setUp(self):
        super().setUp()
        self.accounts.set_password(None, GOOD)
        self.accounts.add("sam", GOOD)

    def limits(self):
        return self.accounts.by_username("sam")["limits"]

    def test_any_mix_and_unnamed_limits_stay(self):
        self.assertEqual(self.cli("set-limits", "sam", "--scripts-per-day", "3")[0], 0)
        self.assertEqual(self.limits(), {"scripts": 3, "rewrites": 20, "storage_bytes": 2_000_000_000})
        code, out, _ = self.cli("set-limits", "sam", "--storage-gb", "0.5", "--rewrites-per-day", "0")
        self.assertEqual(code, 0)
        self.assertEqual(self.limits(), {"scripts": 3, "rewrites": 0, "storage_bytes": 500_000_000})
        self.assertIn("0.5 GB", out)

    def test_refusals(self):
        self.refuses("set-limits", "sam", says="Name a limit")
        for bad in ("-1", "1001", "1.5", "x", ""):
            self.refuses("set-limits", "sam", "--scripts-per-day", bad, says="whole number")
        for bad in ("0.09", "1001", "x", "nan", "inf"):
            self.refuses("set-limits", "sam", "--storage-gb", bad, says="0.1 to 1,000")
        self.refuses("set-limits", "owner", "--scripts-per-day", "3", says="owner")
        self.refuses("set-limits", "nobody", "--scripts-per-day", "3", says="no account named nobody")
        self.assertEqual(self.limits(), {"scripts": 5, "rewrites": 20, "storage_bytes": 2_000_000_000})


class UpgradeFirstTests(CliCase):
    def test_a_001_install_must_start_the_server_once_first(self):
        auth.set_password(self.dir, GOOD, n=FAST)
        for argv in (("set-password",), ("add-user", "sam"), ("list-users",), ("disable-user", "sam"), ("enable-user", "sam"), ("remove-user", "sam"), ("set-limits", "sam", "--scripts-per-day", "1"), ("stop-sharing", "sam")):
            self.refuses(*argv, entries=[GOOD, GOOD], says="Start Readcast once to finish the upgrade.")
        self.assertFalse((self.dir / "accounts.json").exists())

    def test_both_password_files_at_once_also_refuse(self):
        auth.set_password(self.dir, GOOD, n=FAST)
        (self.dir / "accounts.json").write_text('{"v": 2, "accounts": {}}')
        self.refuses("list-users", says="Start Readcast once to finish the upgrade.")
        self.assertEqual((self.dir / "accounts.json").read_text(), '{"v": 2, "accounts": {}}')


if __name__ == "__main__":
    unittest.main()

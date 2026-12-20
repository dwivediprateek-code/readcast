"""The share store: one link per episode, constant-time lookup, and the rules for accounts."""

import os
import shutil
import stat
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

os.environ["READCAST_TESTING"] = "1"

from pdf_podcast import shares as shares_module  # noqa: E402
from pdf_podcast.accounts import Accounts  # noqa: E402
from pdf_podcast.shares import Shares  # noqa: E402

FAST = 2**4
GOOD = "correct horse battery"
EP = "a" * 32
OTHER = "b" * 32


class SharesCase(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp(prefix="readcast-shares-")) / "auth"
        self.addCleanup(shutil.rmtree, self.dir.parent, True)
        self.accounts = Accounts(self.dir, n=FAST)
        self.owner = self.accounts.set_password(None, GOOD)[0]
        self.sam = self.accounts.add("sam", GOOD)
        self.shares = Shares(self.dir)


class StoreTests(SharesCase):
    def test_a_link_is_32_url_safe_characters_in_a_private_file(self):
        token = self.shares.create(self.owner["id"], EP)
        self.assertRegex(token, r"^[A-Za-z0-9_-]{32}$")
        self.assertEqual(stat.S_IMODE((self.dir / "shares.json").stat().st_mode), 0o600)

    def test_create_is_idempotent_and_a_new_token_follows_a_stop(self):
        first = self.shares.create(self.owner["id"], EP)
        self.assertEqual(self.shares.create(self.owner["id"], EP), first)
        self.assertEqual(self.shares.token_for(self.owner["id"], EP), first)
        self.assertNotEqual(self.shares.create(self.owner["id"], OTHER), first)
        self.assertTrue(self.shares.stop(self.owner["id"], EP))
        self.assertFalse(self.shares.stop(self.owner["id"], EP))
        self.assertIsNone(self.shares.lookup(first, self.accounts))
        again = self.shares.create(self.owner["id"], EP)
        self.assertNotEqual(again, first)
        self.assertIsNone(self.shares.lookup(first, self.accounts), "the old link never comes back")

    def test_two_threads_asking_at_once_get_the_same_link(self):
        found = []
        threads = [threading.Thread(target=lambda: found.append(Shares(self.dir).create(self.sam["id"], EP))) for _ in range(8)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(10)
        self.assertEqual(len(set(found)), 1)
        self.assertEqual(len(self.shares._read()), 1)

    def test_two_processes_asking_at_once_get_the_same_link(self):
        code = (
            "import sys\nfrom pathlib import Path\nfrom pdf_podcast.shares import Shares\n"
            "print(Shares(Path(sys.argv[1])).create(sys.argv[2], sys.argv[3]))"
        )
        env = {**os.environ, "PYTHONPATH": str(Path(shared_src := shares_module.__file__).parent.parent)}
        procs = [subprocess.Popen([sys.executable, "-c", code, str(self.dir), self.sam["id"], EP], stdout=subprocess.PIPE, text=True, env=env) for _ in range(4)]
        tokens = {p.communicate(timeout=30)[0].strip() for p in procs}
        self.assertEqual(len(tokens), 1, shared_src)
        self.assertEqual(self.shares.token_for(self.sam["id"], EP), tokens.pop())

    def test_a_server_side_instance_sees_a_command_line_write_at_once(self):
        server_side = Shares(self.dir)
        self.assertEqual(server_side.ids_for(self.sam["id"]), set())
        token = Shares(self.dir).create(self.sam["id"], EP)  # "the CLI"
        self.assertEqual(server_side.ids_for(self.sam["id"]), {EP})
        Shares(self.dir).stop_all(self.sam["id"])
        self.assertIsNone(server_side.lookup(token, self.accounts))
        self.assertEqual(server_side.counts(), {})

    def test_counts_and_ids_are_per_account(self):
        self.shares.create(self.owner["id"], EP)
        self.shares.create(self.sam["id"], EP)  # the same episode id in another account is another episode
        self.shares.create(self.sam["id"], OTHER)
        self.assertEqual(self.shares.counts(), {self.owner["id"]: 1, self.sam["id"]: 2})
        self.assertEqual(self.shares.ids_for(self.sam["id"]), {EP, OTHER})
        self.assertEqual(self.shares.stop_all(self.sam["id"]), 2)
        self.assertEqual(self.shares.ids_for(self.owner["id"]), {EP})


class LookupTests(SharesCase):
    def test_a_good_link_gives_the_account_and_episode(self):
        token = self.shares.create(self.sam["id"], EP)
        self.assertEqual(self.shares.lookup(token, self.accounts), (self.sam["id"], EP))

    def test_wrong_malformed_and_empty_tokens_give_nothing(self):
        token = self.shares.create(self.sam["id"], EP)
        for bad in ("", "x", token[:-1], token + "x", token.swapcase(), "a" * 32, None, 5, "../" + token, token + "\x00"):
            self.assertIsNone(self.shares.lookup(bad, self.accounts), bad)

    def test_a_disabled_account_has_no_working_links_and_enabling_brings_the_same_ones_back(self):
        token = self.shares.create(self.sam["id"], EP)
        self.accounts.set_active("sam", False)
        self.assertIsNone(self.shares.lookup(token, self.accounts))
        self.accounts.set_active("sam", True)
        self.assertEqual(self.shares.lookup(token, self.accounts), (self.sam["id"], EP))

    def test_every_stored_token_is_compared_whatever_the_input(self):
        for n in range(5):
            self.shares.create(self.sam["id"], f"{n:032x}")
        token = self.shares.token_for(self.sam["id"], f"{2:032x}")
        for candidate in (token, "nope", "", "x" * 32):
            with mock.patch("pdf_podcast.shares.hmac.compare_digest", wraps=shares_module.hmac.compare_digest) as compare:
                self.shares.lookup(candidate, self.accounts)
            self.assertEqual(compare.call_count, 5, candidate)

    def test_exactly_one_account_is_looked_up_whatever_the_input(self):
        token = self.shares.create(self.sam["id"], EP)
        for candidate in (token, "nope"):
            fake = mock.Mock(wraps=self.accounts)
            self.shares.lookup(candidate, fake)
            self.assertEqual(fake.by_id.call_count, 1, candidate)


class RemovalTests(SharesCase):
    def test_removing_an_account_deletes_its_links_and_only_its_links(self):
        mine = self.shares.create(self.sam["id"], EP)
        theirs = self.shares.create(self.owner["id"], EP)
        self.accounts.remove("sam")
        self.assertIsNone(self.shares.lookup(mine, self.accounts))
        self.assertEqual(self.shares.lookup(theirs, self.accounts), (self.owner["id"], EP))
        self.assertEqual(self.shares.counts(), {self.owner["id"]: 1})

    def test_a_damaged_file_is_never_overwritten(self):
        self.shares.create(self.sam["id"], EP)
        (self.dir / "shares.json").write_text("{not json")
        with self.assertRaises(shares_module.ShareError):
            self.shares.create(self.sam["id"], OTHER)
        self.assertEqual((self.dir / "shares.json").read_text(), "{not json")
        self.assertIsNone(Shares(self.dir).token_for(self.sam["id"], EP))


if __name__ == "__main__":
    unittest.main()

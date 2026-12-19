"""Sign-in rules: password hashing, sessions, guess limiting and network rules. No HTTP here."""

import hashlib
import json
import os
import shutil
import stat
import tempfile
import threading
import time
import unittest
from datetime import datetime, timedelta, timezone
from email.message import Message
from pathlib import Path
from unittest import mock

from pdf_podcast import auth
from pdf_podcast.accounts import Accounts
from pdf_podcast.sessions import SessionStore

FAST = 2**4  # scrypt cost for tests only
GOOD = "correct horse battery"


def headers(**items) -> Message:
    msg = Message()
    for key, value in items.items():
        msg[key.replace("_", "-")] = value
    return msg


class Clock:
    def __init__(self):
        self.value = datetime(2026, 1, 1, tzinfo=timezone.utc)

    def __call__(self):
        return self.value

    def advance(self, **kw):
        self.value += timedelta(**kw)


class TempDir(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp(prefix="readcast-auth-")) / "readcast"
        self.addCleanup(shutil.rmtree, self.dir.parent, True)


class PasswordTests(TempDir):
    """The stored fields of a password. (The 001 password.json is only written here to test that format; the migration reads it.)"""

    def test_round_trip_and_stored_parameters(self):
        auth.set_password(self.dir, GOOD, n=FAST)
        record = json.loads((self.dir / "password.json").read_text())
        self.assertEqual((record["v"], record["n"], record["r"], record["p"]), (1, FAST, 8, 1))
        self.assertNotIn(GOOD, (self.dir / "password.json").read_text())
        self.assertTrue(auth.verify_password(record, GOOD))
        self.assertFalse(auth.verify_password(record, GOOD + " "))
        self.assertFalse(auth.verify_password(record, "wrong horse battery"))

    def test_default_cost_is_the_planned_one(self):
        self.assertEqual((auth.SCRYPT_N, auth.SCRYPT_R, auth.SCRYPT_P), (2**15, 8, 1))

    def test_length_boundaries_and_no_trimming(self):
        for bad in ("a" * 11, "a" * 1025, " " * 12, ""):
            with self.assertRaises(auth.PasswordError):
                auth.hash_password(bad, n=FAST)
            with self.assertRaises(auth.PasswordError):
                auth.set_password(self.dir, bad, n=FAST)
        self.assertFalse((self.dir / "password.json").exists())
        for fine in ("a" * 12, "a" * 1024):
            auth.hash_password(fine, n=FAST)
        fields = auth.hash_password("  spaces kept  ", n=FAST)
        self.assertTrue(auth.verify_password(fields, "  spaces kept  "))
        self.assertFalse(auth.verify_password(fields, "spaces kept"))

    def test_every_hash_has_its_own_salt(self):
        first, second = auth.hash_password(GOOD, n=FAST), auth.hash_password(GOOD, n=FAST)
        self.assertNotEqual(first["salt"], second["salt"])
        self.assertNotEqual(first["hash"], second["hash"])

    def test_001_generation_goes_up_on_every_change(self):
        self.assertEqual(auth.set_password(self.dir, GOOD, n=FAST), 1)
        self.assertEqual(auth.set_password(self.dir, GOOD + "!", n=FAST), 2)

    def test_a_refused_change_leaves_the_file_alone(self):
        auth.set_password(self.dir, GOOD, n=FAST)
        before = (self.dir / "password.json").read_bytes()
        with self.assertRaises(auth.PasswordError):
            auth.set_password(self.dir, "short", n=FAST)
        self.assertEqual((self.dir / "password.json").read_bytes(), before)

    def test_permissions(self):
        auth.set_password(self.dir, GOOD, n=FAST)
        self.assertEqual(stat.S_IMODE(self.dir.stat().st_mode), 0o700)
        self.assertEqual(stat.S_IMODE((self.dir / "password.json").stat().st_mode), 0o600)

    def test_no_more_than_two_hashes_run_at_once(self):
        running, peak, guard = [0], [0], threading.Lock()
        real = hashlib.scrypt

        def slow(*args, **kwargs):
            with guard:
                running[0] += 1
                peak[0] = max(peak[0], running[0])
            time.sleep(0.05)
            with guard:
                running[0] -= 1
            return real(*args, **kwargs)

        with mock.patch("hashlib.scrypt", slow):
            threads = [threading.Thread(target=auth.hash_password, args=(GOOD, FAST)) for _ in range(6)]
            for t in threads:
                t.start()
            for t in threads:
                t.join()
        self.assertEqual(peak[0], 2)


class SessionTests(TempDir):
    def setUp(self):
        super().setUp()
        self.clock = Clock()
        self.accounts = Accounts(self.dir, n=FAST)
        self.owner = self.accounts.set_password(None, GOOD)[0]
        self.store = SessionStore(self.dir, clock=self.clock)

    def new(self, account=None):
        account = account or self.owner
        return self.store.create(account["id"], account["generation"])

    def test_token_is_stored_hashed_only_with_its_account(self):
        token = self.new()
        raw = (self.dir / "sessions.json").read_text()
        self.assertNotIn(token, raw)
        rows = json.loads(raw)
        row = rows[hashlib.sha256(token.encode()).hexdigest()]
        self.assertEqual((row["account"], row["generation"]), (self.owner["id"], 1))
        self.assertEqual(stat.S_IMODE((self.dir / "sessions.json").stat().st_mode), 0o600)

    def test_new_token_every_time(self):
        self.assertNotEqual(self.new(), self.new())

    def test_valid_then_ended(self):
        token = self.new()
        self.assertEqual(self.store.check(token, self.accounts), (self.owner["id"], False))
        self.store.end(token)
        self.assertEqual(self.store.check(token, self.accounts), (None, False))

    def test_unknown_and_empty_tokens(self):
        for token in ("nope", "", None):
            self.assertEqual(self.store.check(token, self.accounts), (None, False))

    def test_a_password_change_ends_only_that_persons_sessions(self):
        member = self.accounts.add("sam", GOOD)
        theirs, mine = self.new(member), self.new()
        self.accounts.set_password("sam", GOOD + "!")
        self.assertIsNone(self.store.check(theirs, self.accounts)[0])
        self.assertEqual(self.store.check(mine, self.accounts)[0], self.owner["id"])

    def test_disabling_ends_sessions_and_enabling_does_not_bring_them_back(self):
        member = self.accounts.add("sam", GOOD)
        token = self.new(member)
        self.accounts.set_active("sam", False)
        self.assertIsNone(self.store.check(token, self.accounts)[0])
        self.accounts.set_active("sam", True)
        self.assertIsNone(self.store.check(token, self.accounts)[0])

    def test_a_removed_account_has_no_sessions(self):
        member = self.accounts.add("sam", GOOD)
        token = self.new(member)
        self.accounts.remove("sam")
        self.assertIsNone(self.store.check(token, self.accounts)[0])
        self.assertNotIn(hashlib.sha256(token.encode()).hexdigest(), json.loads((self.dir / "sessions.json").read_text()))

    def test_a_row_with_no_account_is_not_a_session(self):
        token = self.new()
        rows = json.loads((self.dir / "sessions.json").read_text())
        for row in rows.values():
            del row["account"]
        (self.dir / "sessions.json").write_text(json.dumps(rows))
        self.assertIsNone(self.store.check(token, self.accounts)[0])

    def test_expires_after_thirty_days(self):
        token = self.new()
        self.clock.advance(days=29, hours=23)
        self.assertTrue(self.store.check(token, self.accounts)[0])
        self.clock.advance(hours=2)
        self.assertFalse(self.store.check(token, self.accounts)[0])

    def test_refresh_is_wanted_once_a_day_and_pushes_expiry_out(self):
        token = self.new()
        self.clock.advance(hours=23)
        self.assertEqual(self.store.check(token, self.accounts), (self.owner["id"], False))
        self.clock.advance(hours=2)
        self.assertEqual(self.store.check(token, self.accounts), (self.owner["id"], True))
        self.store.refresh(token)
        self.assertEqual(self.store.check(token, self.accounts), (self.owner["id"], False))
        self.clock.advance(days=29)
        self.assertTrue(self.store.check(token, self.accounts)[0])

    def test_expired_rows_are_pruned_on_write(self):
        old = self.new()
        self.clock.advance(days=31)
        self.new()
        rows = json.loads((self.dir / "sessions.json").read_text())
        self.assertNotIn(hashlib.sha256(old.encode()).hexdigest(), rows)
        self.assertEqual(len(rows), 1)

    def test_a_row_deleted_from_the_file_ends_the_session(self):
        token = self.new()
        (self.dir / "sessions.json").write_text("{}")
        self.assertFalse(self.store.check(token, self.accounts)[0])

    def test_a_second_store_sees_the_same_sessions_and_both_can_write(self):
        token = self.new()
        other = SessionStore(self.dir, clock=self.clock)
        self.assertTrue(other.check(token, self.accounts)[0])
        second = other.create(self.owner["id"], 1)
        self.assertTrue(self.store.check(second, self.accounts)[0])
        self.assertTrue(self.store.check(token, self.accounts)[0])


class LimiterTests(unittest.TestCase):
    def setUp(self):
        self.t = [1000.0]
        self.lim = auth.GuessLimiter(clock=lambda: self.t[0])

    def miss(self, addr="1.2.3.4", times=1):
        for _ in range(times):
            self.lim.miss(addr)

    def test_parallel_attempts_allow_exactly_five_even_with_a_slow_clock(self):
        import threading
        import time

        def slow_clock():
            time.sleep(0.002)  # widens any gap between checking the block and counting the try
            return 1000.0

        lim = auth.GuessLimiter(clock=slow_clock)
        allowed = []
        threads = [threading.Thread(target=lambda: allowed.append(lim.attempt("1.2.3.4") == 0)) for _ in range(40)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual(sum(allowed), 5)

    def test_fifth_miss_blocks_for_fifteen_minutes(self):
        self.miss(times=4)
        self.assertEqual(self.lim.blocked_for("1.2.3.4"), 0)
        self.miss()
        self.assertEqual(self.lim.blocked_for("1.2.3.4"), 900)

    def test_refused_tries_do_not_extend_the_wait(self):
        self.miss(times=5)
        self.t[0] += 600
        self.miss(times=3)  # refused tries still get reported by the caller
        self.assertEqual(self.lim.blocked_for("1.2.3.4"), 300)

    def test_block_ends_and_counts_start_again(self):
        self.miss(times=5)
        self.t[0] += 901
        self.assertEqual(self.lim.blocked_for("1.2.3.4"), 0)
        self.miss(times=4)
        self.assertEqual(self.lim.blocked_for("1.2.3.4"), 0)

    def test_misses_older_than_the_window_do_not_count(self):
        self.miss(times=4)
        self.t[0] += 901
        self.miss()
        self.assertEqual(self.lim.blocked_for("1.2.3.4"), 0)

    def test_other_addresses_are_unaffected_and_success_clears(self):
        self.miss(times=5)
        self.assertEqual(self.lim.blocked_for("5.6.7.8"), 0)
        self.miss("5.6.7.8", times=3)
        self.lim.success("5.6.7.8")
        self.miss("5.6.7.8", times=4)
        self.assertEqual(self.lim.blocked_for("5.6.7.8"), 0)

    def test_ipv6_is_grouped_by_slash_64(self):
        self.miss("2001:db8:1:2::1", times=3)
        self.miss("2001:db8:1:2:ffff::9", times=2)
        self.assertGreater(self.lim.blocked_for("2001:db8:1:2::77"), 0)
        self.assertEqual(self.lim.blocked_for("2001:db8:1:3::1"), 0)

    def test_table_is_bounded(self):
        lim = auth.GuessLimiter(clock=lambda: self.t[0], max_entries=50)
        for i in range(200):
            lim.miss(f"10.0.{i // 250}.{i % 250}")
        self.assertLessEqual(len(lim), 50)

    def test_minutes_wording(self):
        self.assertEqual(auth.minutes_text(1), "1 minute")
        self.assertEqual(auth.minutes_text(60), "1 minute")
        self.assertEqual(auth.minutes_text(61), "2 minutes")
        self.assertEqual(auth.minutes_text(900), "15 minutes")


class AddressTests(unittest.TestCase):
    LOCAL = "100.86.131.2"

    def test_trusted_peers(self):
        for peer in ("127.0.0.1", "::1", "::ffff:127.0.0.1", self.LOCAL, "::ffff:" + self.LOCAL):
            self.assertTrue(auth.is_trusted_peer(peer, self.LOCAL), peer)
        for peer in ("192.168.1.9", "100.86.131.3", "8.8.8.8"):
            self.assertFalse(auth.is_trusted_peer(peer, self.LOCAL), peer)

    def test_server_bound_to_all_addresses_still_trusts_the_address_it_was_reached_on(self):
        self.assertTrue(auth.is_trusted_peer("192.168.1.5", "192.168.1.5"))

    def test_untrusted_peer_headers_are_ignored(self):
        h = headers(CF_Connecting_IP="9.9.9.9", X_Forwarded_For="8.8.8.8", X_Forwarded_Proto="https")
        self.assertEqual(auth.client_address("192.168.1.9", self.LOCAL, h), "192.168.1.9")
        self.assertFalse(auth.request_is_https("192.168.1.9", self.LOCAL, h))

    def test_trusted_peer_uses_cf_ip_then_rightmost_forwarded_for(self):
        both = headers(CF_Connecting_IP="9.9.9.9", X_Forwarded_For="7.7.7.7, 8.8.8.8")
        self.assertEqual(auth.client_address(self.LOCAL, self.LOCAL, both), "9.9.9.9")
        only_xff = headers(X_Forwarded_For="7.7.7.7, 8.8.8.8")
        self.assertEqual(auth.client_address(self.LOCAL, self.LOCAL, only_xff), "8.8.8.8")
        self.assertEqual(auth.client_address("127.0.0.1", self.LOCAL, headers()), "127.0.0.1")

    def test_forwarded_for_split_over_several_headers_uses_the_last_entry(self):
        h = Message()
        h["X-Forwarded-For"] = "1.2.3.4"
        h["X-Forwarded-For"] = "9.8.7.6"
        self.assertEqual(auth.client_address(self.LOCAL, self.LOCAL, h), "9.8.7.6")

    def test_garbage_in_forwarding_headers_falls_back_to_the_peer(self):
        h = headers(CF_Connecting_IP="not-an-ip", X_Forwarded_For="also bad")
        self.assertEqual(auth.client_address("127.0.0.1", self.LOCAL, h), "127.0.0.1")

    def test_mapped_ipv4_is_stripped(self):
        self.assertEqual(auth.client_address("::ffff:192.168.1.9", self.LOCAL, headers()), "192.168.1.9")

    def test_https_only_from_a_trusted_peer(self):
        h = headers(X_Forwarded_Proto="https")
        self.assertTrue(auth.request_is_https("127.0.0.1", self.LOCAL, h))
        self.assertFalse(auth.request_is_https("127.0.0.1", self.LOCAL, headers(X_Forwarded_Proto="http")))
        self.assertFalse(auth.request_is_https("127.0.0.1", self.LOCAL, headers()))


class SameOriginTests(unittest.TestCase):
    ORIGIN = "https://readcast.example.com"

    def check(self, method="POST", **items):
        return auth.same_origin(method, headers(**items), self.ORIGIN)

    def test_matrix(self):
        self.assertTrue(self.check(Sec_Fetch_Site="same-origin"))
        self.assertTrue(self.check(Origin=self.ORIGIN))
        self.assertFalse(self.check(Sec_Fetch_Site="same-site"))
        self.assertFalse(self.check(Sec_Fetch_Site="cross-site"))
        self.assertFalse(self.check(Sec_Fetch_Site="none"))
        self.assertFalse(self.check(Origin="null"))
        self.assertFalse(self.check(Origin="https://evil.example"))
        self.assertFalse(self.check())

    def test_fetch_metadata_wins_over_origin(self):
        self.assertFalse(self.check(Sec_Fetch_Site="cross-site", Origin=self.ORIGIN))

    def test_reads_are_exempt(self):
        self.assertTrue(self.check("GET"))
        self.assertTrue(self.check("HEAD", Sec_Fetch_Site="cross-site"))
        for method in ("PUT", "DELETE", "PATCH"):
            self.assertFalse(self.check(method))


class ReturnPathTests(unittest.TestCase):
    def test_safe_paths_are_kept(self):
        for ok in ("/", "/?episode=abc&tab=listen", "/?episode=abc"):
            self.assertEqual(auth.safe_return_path(ok), ok)

    def test_everything_else_lands_on_the_library(self):
        for bad in ("//evil.com", "https://evil.com/", "/\\evil.com", "", None, "evil", "/\t/evil.com", "/a\nb", "javascript:alert(1)", "/" + "a" * 3000):
            self.assertEqual(auth.safe_return_path(bad), "/", repr(bad))


class DirectoryTests(unittest.TestCase):
    def test_env_override_and_xdg_and_home(self):
        with mock.patch.dict(os.environ, {"READCAST_AUTH_DIR": "/x/auth"}, clear=True):
            self.assertEqual(auth.auth_dir(), Path("/x/auth"))
        with mock.patch.dict(os.environ, {"XDG_CONFIG_HOME": "/x/cfg"}, clear=True):
            self.assertEqual(auth.auth_dir(), Path("/x/cfg/readcast"))
        with mock.patch.dict(os.environ, {"HOME": "/home/me"}, clear=True), mock.patch("pathlib.Path.home", return_value=Path("/home/me")):
            self.assertEqual(auth.auth_dir(), Path("/home/me/.config/readcast"))

    def test_the_real_directory_is_refused_while_testing(self):
        with mock.patch.dict(os.environ, {"READCAST_TESTING": "1", "HOME": "/home/me"}, clear=True):
            with self.assertRaises(RuntimeError):
                auth.auth_dir()
        with mock.patch.dict(os.environ, {"READCAST_TESTING": "1", "READCAST_AUTH_DIR": "/tmp/x"}, clear=True):
            self.assertEqual(auth.auth_dir(), Path("/tmp/x"))


if __name__ == "__main__":
    unittest.main()

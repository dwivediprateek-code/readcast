"""Sign-in rules: passwords, sessions, guess limiting, addresses and feed secret. No HTTP here."""

import hashlib
import io
import json
import os
import shutil
import stat
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from email.message import Message
from pathlib import Path
from unittest import mock

from pdf_podcast import auth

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
                auth.set_password(self.dir, bad, n=FAST)
        self.assertFalse((self.dir / "password.json").exists())
        auth.set_password(self.dir, "a" * 12, n=FAST)
        auth.set_password(self.dir, "a" * 1024, n=FAST)
        auth.set_password(self.dir, "  spaces kept  ", n=FAST)
        record = json.loads((self.dir / "password.json").read_text())
        self.assertTrue(auth.verify_password(record, "  spaces kept  "))
        self.assertFalse(auth.verify_password(record, "spaces kept"))

    def test_generation_goes_up_on_every_change(self):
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

    def test_password_file_notices_a_replacement_in_the_same_tick(self):
        auth.set_password(self.dir, GOOD, n=FAST)
        pf = auth.PasswordFile(self.dir)
        first = pf.get()
        self.assertEqual(first["generation"], 1)
        old = (self.dir / "password.json").stat()
        auth.set_password(self.dir, GOOD + "!", n=FAST)
        os.utime(self.dir / "password.json", ns=(old.st_atime_ns, old.st_mtime_ns))
        self.assertEqual(pf.get()["generation"], 2)

    def test_password_file_is_none_until_set(self):
        self.assertIsNone(auth.PasswordFile(self.dir).get())

    def test_a_damaged_file_counts_as_not_set(self):
        self.dir.mkdir(parents=True)
        (self.dir / "password.json").write_text("{nope")
        self.assertIsNone(auth.PasswordFile(self.dir).get())


class SessionTests(TempDir):
    def setUp(self):
        super().setUp()
        self.clock = Clock()
        self.store = auth.SessionStore(self.dir, clock=self.clock)

    def test_token_is_stored_hashed_only(self):
        token = self.store.create(1)
        raw = (self.dir / "sessions.json").read_text()
        self.assertNotIn(token, raw)
        self.assertIn(hashlib.sha256(token.encode()).hexdigest(), json.loads(raw))
        self.assertEqual(stat.S_IMODE((self.dir / "sessions.json").stat().st_mode), 0o600)

    def test_new_token_every_time(self):
        self.assertNotEqual(self.store.create(1), self.store.create(1))

    def test_valid_then_ended(self):
        token = self.store.create(1)
        self.assertEqual(self.store.check(token, 1), (True, False))
        self.store.end(token)
        self.assertEqual(self.store.check(token, 1), (False, False))

    def test_unknown_and_empty_tokens(self):
        self.assertEqual(self.store.check("nope", 1), (False, False))
        self.assertEqual(self.store.check("", 1), (False, False))
        self.assertEqual(self.store.check(None, 1), (False, False))

    def test_a_new_generation_invalidates_old_sessions(self):
        token = self.store.create(1)
        self.assertFalse(self.store.check(token, 2)[0])

    def test_expires_after_thirty_days(self):
        token = self.store.create(1)
        self.clock.advance(days=29, hours=23)
        self.assertTrue(self.store.check(token, 1)[0])
        self.clock.advance(hours=2)
        self.assertFalse(self.store.check(token, 1)[0])

    def test_refresh_is_wanted_once_a_day_and_pushes_expiry_out(self):
        token = self.store.create(1)
        self.clock.advance(hours=23)
        self.assertEqual(self.store.check(token, 1), (True, False))
        self.clock.advance(hours=2)
        self.assertEqual(self.store.check(token, 1), (True, True))
        self.store.refresh(token)
        self.assertEqual(self.store.check(token, 1), (True, False))
        self.clock.advance(days=29)
        self.assertTrue(self.store.check(token, 1)[0])

    def test_expired_rows_are_pruned_on_write(self):
        old = self.store.create(1)
        self.clock.advance(days=31)
        self.store.create(1)
        rows = json.loads((self.dir / "sessions.json").read_text())
        self.assertNotIn(hashlib.sha256(old.encode()).hexdigest(), rows)
        self.assertEqual(len(rows), 1)

    def test_a_row_deleted_from_the_file_ends_the_session(self):
        token = self.store.create(1)
        (self.dir / "sessions.json").write_text("{}")
        self.assertFalse(self.store.check(token, 1)[0])

    def test_a_second_store_sees_the_same_sessions(self):
        token = self.store.create(1)
        self.assertTrue(auth.SessionStore(self.dir, clock=self.clock).check(token, 1)[0])


class LimiterTests(unittest.TestCase):
    def setUp(self):
        self.t = [1000.0]
        self.lim = auth.GuessLimiter(clock=lambda: self.t[0])

    def miss(self, addr="1.2.3.4", times=1):
        for _ in range(times):
            self.lim.miss(addr)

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


class FeedSecretTests(TempDir):
    def make(self):
        return auth.FeedSecret(self.dir, auth.PasswordFile(self.dir))

    def test_not_created_without_a_password(self):
        feed = self.make()
        self.assertIsNone(feed.get())
        self.assertFalse(feed.matches("anything"))
        self.assertFalse((self.dir / "feed.json").exists())

    def test_created_once_a_password_exists_and_kept_across_password_changes(self):
        auth.set_password(self.dir, GOOD, n=FAST)
        feed = self.make()
        secret = feed.get()
        self.assertGreaterEqual(len(secret), 40)
        self.assertEqual(stat.S_IMODE((self.dir / "feed.json").stat().st_mode), 0o600)
        auth.set_password(self.dir, GOOD + "!", n=FAST)
        self.assertEqual(self.make().get(), secret)

    def test_matches_only_the_right_secret(self):
        auth.set_password(self.dir, GOOD, n=FAST)
        feed = self.make()
        self.assertTrue(feed.matches(feed.get()))
        self.assertFalse(feed.matches("wrong"))
        self.assertFalse(feed.matches(""))
        self.assertFalse(feed.matches(None))

    def test_reset_makes_a_new_secret(self):
        auth.set_password(self.dir, GOOD, n=FAST)
        feed = self.make()
        old = feed.get()
        new = feed.reset()
        self.assertNotEqual(old, new)
        self.assertFalse(feed.matches(old))
        self.assertTrue(feed.matches(new))
        self.assertEqual(self.make().get(), new)

    def test_reset_without_a_password_does_nothing(self):
        self.assertIsNone(self.make().reset())
        self.assertFalse((self.dir / "feed.json").exists())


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


class AuthBundleTests(TempDir):
    def test_one_object_holds_everything(self):
        bundle = auth.Auth(self.dir)
        self.assertFalse(bundle.is_set())
        auth.set_password(self.dir, GOOD, n=FAST)
        self.assertTrue(bundle.is_set())
        self.assertEqual(bundle.generation(), 1)
        self.assertTrue(bundle.check_password(GOOD))
        self.assertFalse(bundle.check_password("wrong horse battery"))


class CliTests(TempDir):
    def run_cli(self, entries, tty=True):
        stdin = mock.Mock()
        stdin.isatty.return_value = tty
        out, err = io.StringIO(), io.StringIO()
        with mock.patch("sys.stdin", stdin), mock.patch("getpass.getpass", side_effect=entries), mock.patch("sys.stdout", out), mock.patch("sys.stderr", err):
            code = auth.cli_set_password(self.dir, n=FAST)
        return code, out.getvalue(), err.getvalue()

    def test_sets_the_password_and_signs_everyone_out(self):
        code, out, _ = self.run_cli([GOOD, GOOD])
        self.assertEqual(code, 0)
        self.assertIn("Password saved", out)
        store = auth.SessionStore(self.dir)
        token = store.create(1)
        self.run_cli([GOOD + "!", GOOD + "!"])
        self.assertFalse(store.check(token, auth.PasswordFile(self.dir).get()["generation"])[0])

    def test_refuses_without_a_terminal(self):
        code, _, err = self.run_cli([GOOD, GOOD], tty=False)
        self.assertEqual(code, 1)
        self.assertIn("terminal", err)
        self.assertFalse((self.dir / "password.json").exists())

    def test_refuses_mismatch_and_bad_lengths_and_changes_nothing(self):
        self.run_cli([GOOD, GOOD])
        before = (self.dir / "password.json").read_bytes()
        for entries, word in (([GOOD + "a", GOOD + "b"], "match"), (["short", "short"], "12"), (["x" * 1025, "x" * 1025], "1,024")):
            code, _, err = self.run_cli(entries)
            self.assertEqual(code, 1)
            self.assertIn(word, err)
            self.assertEqual((self.dir / "password.json").read_bytes(), before)


if __name__ == "__main__":
    unittest.main()

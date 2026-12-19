"""What a member may start: daily AI scripts and rewrites, one heavy job at a time, and the storage cap. The owner has none."""

import json
import os
import shutil
import tempfile
import threading
import time
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest import mock

from pdf_podcast import jobs, limits, store
from pdf_podcast.accounts import Accounts
from tests.auth_helpers import FAST, ServerCase, seed_account

SCRIPT = {"title": "Done", "dek": "", "words": 3, "mode": "solo", "job": "brief", "turns": [{"speaker": "host", "section": "Open", "text": "One two three."}]}
MEMBER = {"id": "abc123", "role": "member", "limits": {"scripts": 5, "rewrites": 20, "storage_bytes": 2_000_000_000}}


class LimitsCase(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="readout-test-"))
        os.environ["PDF_PODCAST_HOME"] = str(self.tmp / "episodes")
        self._old = os.environ.get("READCAST_AUTH_DIR")
        os.environ["READCAST_AUTH_DIR"] = str(self.tmp / "auth")
        self.addCleanup(self.cleanup)
        self.clock = datetime(2026, 3, 1, 9, 30)
        patcher = mock.patch("pdf_podcast.limits._now", lambda: self.clock)
        patcher.start()
        self.addCleanup(patcher.stop)
        limits.forget_storage()
        limits._HEAVY.clear()

    def cleanup(self):
        os.environ.pop("PDF_PODCAST_HOME", None)
        if self._old is None:
            os.environ.pop("READCAST_AUTH_DIR", None)
        else:
            os.environ["READCAST_AUTH_DIR"] = self._old
        shutil.rmtree(self.tmp, ignore_errors=True)
        limits._HEAVY.clear()
        limits.forget_storage()

    def member(self, **caps):
        return {**MEMBER, "limits": {**MEMBER["limits"], **caps}}


class CountTests(LimitsCase):
    def test_the_sixth_script_of_the_day_is_refused_with_a_plain_sentence(self):
        for _ in range(5):
            limits.take(MEMBER, "scripts")
        with self.assertRaises(limits.LimitError) as caught:
            limits.take(MEMBER, "scripts")
        self.assertEqual(str(caught.exception), "You've used today's 5 AI scripts. More at midnight.")

    def test_the_twenty_first_rewrite_is_refused(self):
        for _ in range(20):
            limits.take(MEMBER, "rewrites")
        with self.assertRaises(limits.LimitError) as caught:
            limits.take(MEMBER, "rewrites")
        self.assertEqual(str(caught.exception), "You've used today's 20 section rewrites. More at midnight.")

    def test_scripts_and_rewrites_are_counted_apart_and_so_are_people(self):
        for _ in range(5):
            limits.take(MEMBER, "scripts")
        limits.take(MEMBER, "rewrites")
        limits.take({**MEMBER, "id": "someone-else"}, "scripts")

    def test_a_limit_of_one_reads_in_the_singular_and_zero_blocks_everything(self):
        one = self.member(scripts=1, rewrites=0)
        limits.take(one, "scripts")
        with self.assertRaises(limits.LimitError) as caught:
            limits.take(one, "scripts")
        self.assertEqual(str(caught.exception), "You've used today's 1 AI script. More at midnight.")
        with self.assertRaises(limits.LimitError):
            limits.take(one, "rewrites")

    def test_the_count_starts_again_at_local_midnight(self):
        self.clock = datetime(2026, 3, 1, 23, 59)
        for _ in range(5):
            limits.take(MEMBER, "scripts")
        with self.assertRaises(limits.LimitError):
            limits.take(MEMBER, "scripts")
        self.clock = datetime(2026, 3, 2, 0, 0)
        limits.take(MEMBER, "scripts")
        self.assertEqual(limits.usage(MEMBER)["scripts"], {"used": 1, "limit": 5})

    def test_counts_survive_a_restart(self):
        for _ in range(3):
            limits.take(MEMBER, "scripts")
        data = json.loads((self.tmp / "auth" / "usage.json").read_text())
        self.assertEqual(data["abc123"], {"day": "2026-03-01", "scripts": 3, "rewrites": 0})
        self.assertEqual(oct((self.tmp / "auth" / "usage.json").stat().st_mode & 0o777), "0o600")
        limits.forget_storage()  # nothing else is held in memory for the counts
        self.assertEqual(limits.usage(MEMBER)["scripts"]["used"], 3)

    def test_two_requests_cannot_both_take_the_last_one(self):
        member = self.member(scripts=3)
        results = []
        gate = threading.Barrier(10)

        def go():
            gate.wait()
            try:
                limits.take(member, "scripts")
                results.append("took")
            except limits.LimitError:
                results.append("refused")

        threads = [threading.Thread(target=go) for _ in range(10)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual(sorted(results), ["refused"] * 7 + ["took"] * 3)

    def test_the_owner_has_no_limits_and_no_usage(self):
        owner = {"id": "own", "role": "owner", "limits": None}
        for _ in range(50):
            limits.take(owner, "scripts")
            limits.take(owner, "rewrites")
            limits.acquire_heavy(owner)
        limits.check_storage(owner)
        self.assertIsNone(limits.usage(owner))
        self.assertFalse((self.tmp / "auth" / "usage.json").exists())

    def test_new_limits_apply_at_once_without_a_restart(self):
        accounts = Accounts(self.tmp / "auth", n=FAST)
        accounts.set_password(None, "correct horse battery")
        sam = accounts.add("sam", "correct horse battery")
        for _ in range(5):
            limits.take(accounts.by_id(sam["id"]), "scripts")
        with self.assertRaises(limits.LimitError):
            limits.take(accounts.by_id(sam["id"]), "scripts")
        accounts.set_limits("sam", scripts=6)
        limits.take(accounts.by_id(sam["id"]), "scripts")
        with self.assertRaises(limits.LimitError) as caught:
            limits.take(accounts.by_id(sam["id"]), "scripts")
        self.assertIn("6 AI scripts", str(caught.exception))


class HeavySlotTests(LimitsCase):
    def test_a_second_heavy_job_is_refused_until_the_first_lets_go(self):
        limits.acquire_heavy(MEMBER)
        with self.assertRaises(limits.LimitError) as caught:
            limits.acquire_heavy(MEMBER)
        self.assertEqual(str(caught.exception), "One job at a time. Wait for the one running to finish.")
        limits.acquire_heavy({**MEMBER, "id": "someone-else"})  # another person's slot is their own
        limits.release_heavy(MEMBER["id"])
        limits.acquire_heavy(MEMBER)

    def test_the_slot_wrapper_lets_go_even_when_the_work_fails(self):
        with self.assertRaises(RuntimeError):
            with limits.heavy_slot(MEMBER):
                with self.assertRaises(limits.LimitError):
                    limits.acquire_heavy(MEMBER)
                raise RuntimeError("boom")
        limits.acquire_heavy(MEMBER)

    def test_a_refused_wrapper_does_not_take_the_other_jobs_slot(self):
        limits.acquire_heavy(MEMBER)
        with self.assertRaises(limits.LimitError):
            with limits.heavy_slot(MEMBER):
                pass
        with self.assertRaises(limits.LimitError):
            limits.acquire_heavy(MEMBER)  # still held by the first

    def test_the_hook_is_only_there_for_members(self):
        self.assertIsNone(limits.heavy_hook({"id": "own", "role": "owner"}))
        with limits.heavy_hook(MEMBER)():
            with self.assertRaises(limits.LimitError):
                limits.acquire_heavy(MEMBER)

    def test_finishing_a_job_frees_the_slot_and_measures_again(self):
        limits.acquire_heavy(MEMBER)
        limits.job_finished(MEMBER["id"])
        limits.acquire_heavy(MEMBER)


class StorageTests(LimitsCase):
    def make_files(self, account_id, **sizes):
        root = store.account_root(account_id) / "0123456789abcdef0123456789abcdef"
        root.mkdir(parents=True, exist_ok=True)
        for name, size in sizes.items():
            (root / name).write_bytes(bytes(size))

    def test_every_file_counts_and_a_missing_folder_is_zero(self):
        self.assertEqual(limits.storage_used("abc123"), 0)
        limits.forget_storage()
        self.make_files("abc123", a=1000, b=234)
        self.assertEqual(limits.storage_used("abc123"), 1234)

    def test_one_gigabyte_is_a_billion_bytes_and_the_message_says_the_cap(self):
        full = self.member(storage_bytes=1_000_000_000)
        with mock.patch("pdf_podcast.limits.storage_used", return_value=999_999_999):
            limits.check_storage(full)
        with mock.patch("pdf_podcast.limits.storage_used", return_value=1_000_000_000):
            with self.assertRaises(limits.LimitError) as caught:
                limits.check_storage(full)
        self.assertEqual(str(caught.exception), "Your episodes use your 1 GB. Delete some to make room.")
        with mock.patch("pdf_podcast.limits.storage_used", return_value=3_000_000_000):
            with self.assertRaises(limits.LimitError) as caught:
                limits.check_storage(self.member(storage_bytes=1_500_000_000))
        self.assertIn("your 1.5 GB", str(caught.exception))

    def test_the_size_is_cached_until_something_changes(self):
        self.make_files("abc123", a=1000)
        self.assertEqual(limits.storage_used("abc123"), 1000)
        self.make_files("abc123", b=500)
        self.assertEqual(limits.storage_used("abc123"), 1000, "cached")
        limits.forget_storage("abc123")
        self.assertEqual(limits.storage_used("abc123"), 1500)
        self.make_files("abc123", c=500)
        with mock.patch("pdf_podcast.limits.time.monotonic", return_value=time.monotonic() + 31):
            self.assertEqual(limits.storage_used("abc123"), 2000, "measured again after 30 seconds")

    def test_deleting_an_episode_frees_the_space_at_once(self):
        with store.account_scope("abc123"):
            store.ensure_account_root()
            episode = store.new_id()
            store.new_episode_dir(episode)
            store.save_meta(episode, {"id": episode, "title": "x"})
            (store.episode_dir(episode) / "episode.mp3").write_bytes(bytes(5000))
            self.assertGreaterEqual(limits.storage_used("abc123"), 5000)
            store.delete_episode(episode)
        self.assertEqual(limits.storage_used("abc123"), 0)


class YouTubeTests(LimitsCase):
    def run_youtube(self, captions, heavy):
        from pdf_podcast import youtube

        info = {"title": "Talk"}
        proc = mock.Mock(returncode=0, stdout=json.dumps(info), stderr="")
        with mock.patch("pdf_podcast.youtube.shutil.which", return_value="/usr/bin/yt-dlp"), mock.patch(
            "pdf_podcast.youtube.subprocess.run", return_value=proc
        ), mock.patch("pdf_podcast.youtube.english_caption", return_value=("https://c/x?lang=en", "json3") if captions else ("", "")), mock.patch(
            "pdf_podcast.youtube._download_caption", return_value="{}"
        ), mock.patch("pdf_podcast.youtube._caption_text", return_value="Some caption text."), mock.patch(
            "pdf_podcast.youtube._transcribe_youtube", return_value={"transcribed": True}
        ):
            return youtube._youtube("https://youtu.be/x", "x", heavy)

    def test_captions_never_use_the_slot_and_transcription_does(self):
        entered = []

        class Slot:
            def __enter__(self):
                entered.append("in")

            def __exit__(self, *exc):
                entered.append("out")

        self.run_youtube(True, Slot)
        self.assertEqual(entered, [])
        self.assertEqual(self.run_youtube(False, Slot), {"transcribed": True})
        self.assertEqual(entered, ["in", "out"])

    def test_with_no_hook_transcription_just_runs(self):
        self.assertEqual(self.run_youtube(False, None), {"transcribed": True})

    def test_a_busy_slot_refuses_transcription_with_the_limit_message(self):
        limits.acquire_heavy(MEMBER)
        with self.assertRaises(limits.LimitError):
            self.run_youtube(False, limits.heavy_hook(MEMBER))


class RouteCase(ServerCase, unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="readout-test-"))
        os.environ["PDF_PODCAST_HOME"] = str(self.tmp)
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.addCleanup(os.environ.pop, "PDF_PODCAST_HOME", None)
        self.start_auth_server()
        self.addCleanup(self.stop_auth_server)
        limits.forget_storage()
        limits._HEAVY.clear()
        self.addCleanup(limits._HEAVY.clear)
        self.sam = seed_account(self.auth_dir, "sam")
        self.owner = self.client
        self.owner.sign_in()
        self.member = self.new_client()
        self.member.sign_in(username="sam")
        self.mine = self.make_episode(self.account)
        self.theirs = self.make_episode(self.sam)

    def make_episode(self, account, cards=True):
        with self.in_scope(account):
            episode = store.new_id()
            store.new_episode_dir(episode)
            store.save_meta(episode, {"id": episode, "status": "script_ready", "title": "Ep", "created": "2026-01-01T00:00:00+00:00"})
            store.save_script(episode, SCRIPT)
            store.save_sources(episode, [{"id": "s1", "title": "Source", "text": "Some words to read.", "included": True, "kind": "text"}])
            if cards:
                store.save_cards(episode, [{"title": "Open", "points": ["a"]}])
        return episode

    def used(self, client=None):
        return (client or self.member).call("GET", "/api/account")["usage"]

    def limit(self, **kw):
        Accounts(self.auth_dir, n=FAST).set_limits("sam", **kw)

    def post(self, suffix, body=None, client=None, episode=None):
        return (client or self.member).request("POST", f"/api/episodes/{episode or self.theirs}{suffix}", body or {})

    def wait_idle(self):
        deadline = time.time() + 10
        while time.time() < deadline and (jobs._BUSY or limits._HEAVY):
            time.sleep(0.02)
        self.assertEqual((set(jobs._BUSY), set(limits._HEAVY)), (set(), set()))

    def quick_script(self):
        return mock.patch("pdf_podcast.jobs.write_script", lambda *a, **k: (SCRIPT, [{"title": "Open", "points": ["a"]}]))

    def quick_section(self):
        def fake(episode_id, section):
            jobs._finish(episode_id)

        return mock.patch("pdf_podcast.episode_jobs._run_section", fake)

    def quick_render(self):
        def fake(episode_id, *args):
            jobs._finish(episode_id)

        return mock.patch("pdf_podcast.episode_jobs._run_render", fake)

    def assert_limit(self, reply, text):
        self.assertEqual(reply.status, 429, reply.body[:200])
        self.assertEqual(reply.json(), {"error": text})


class ScriptLimitTests(RouteCase):
    def test_the_sixth_script_is_a_429_with_its_sentence_and_work_so_far_is_untouched(self):
        with self.quick_script():
            for _ in range(5):
                self.assertEqual(self.post("/script", {"job": "brief"}).status, 202)
                self.wait_idle()
            self.assert_limit(self.post("/script", {"job": "brief"}), "You've used today's 5 AI scripts. More at midnight.")
        with self.in_scope(self.sam):
            self.assertEqual(store.load_script(self.theirs)["title"], "Done")
            self.assertEqual(store.load_meta(self.theirs)["status"], "script_ready")
        self.assertEqual(self.used()["scripts"], {"used": 5, "limit": 5})

    def test_a_failed_script_still_counts_for_the_day(self):
        self.limit(scripts=1)

        def boom(*args, **kwargs):
            raise RuntimeError("the model is down")

        with mock.patch("pdf_podcast.jobs.write_script", boom), mock.patch("traceback.print_exc"):
            self.assertEqual(self.post("/script", {"job": "brief"}).status, 202)
            self.wait_idle()
            self.assert_limit(self.post("/script", {"job": "brief"}), "You've used today's 1 AI script. More at midnight.")

    def test_the_owner_has_no_limit(self):
        with self.quick_script():
            for _ in range(7):
                self.assertEqual(self.post("/script", {"job": "brief"}, client=self.owner, episode=self.mine).status, 202)
                self.wait_idle()
        self.assertIsNone(self.used(self.owner))

    def test_a_busy_episode_is_a_409_and_a_blocked_slot_a_429_and_neither_uses_a_script(self):
        with self.in_scope(self.sam):
            self.assertTrue(jobs.claim(self.theirs))
        self.assertEqual(self.post("/script", {"job": "brief"}).status, 409)
        with self.in_scope(self.sam):
            jobs.release(self.theirs)
        limits.acquire_heavy(limits_view(self))
        self.assert_limit(self.post("/script", {"job": "brief"}), "One job at a time. Wait for the one running to finish.")
        with self.in_scope(self.sam):
            self.assertFalse(jobs.is_busy(self.theirs), "a refused start lets the episode go")
        self.assertEqual(self.used()["scripts"]["used"], 0)

    def test_a_bad_request_uses_nothing(self):
        self.assertEqual(self.post("/script", {"job": "nonsense"}).status, 400)
        self.assertEqual(self.used()["scripts"]["used"], 0)
        self.assertEqual(limits._HEAVY, set())

    def test_the_slot_is_free_again_when_the_job_ends(self):
        with self.quick_script():
            self.assertEqual(self.post("/script", {"job": "brief"}).status, 202)
            self.wait_idle()
            self.assertEqual(self.post("/script", {"job": "brief"}).status, 202)
            self.wait_idle()

    def test_the_slot_is_held_for_the_script_and_the_recording_together(self):
        release = threading.Event()
        ran = []

        def render(episode_id, *args):
            ran.append("render")
            release.wait(10)
            jobs._finish(episode_id)

        with self.quick_script(), mock.patch("pdf_podcast.jobs._run_render", render):
            reply = self.post("/script", {"job": "brief", "record": {"speed": 1.0}})
            self.assertEqual(reply.status, 202)
            deadline = time.time() + 10
            while time.time() < deadline and not ran:
                time.sleep(0.02)
            self.assertEqual(ran, ["render"])
            self.assert_limit(self.post("/script/section", {"section": "Open"}, episode=self.make_episode(self.sam)), "One job at a time. Wait for the one running to finish.")
            release.set()
            self.wait_idle()
        self.assertEqual(self.used()["scripts"]["used"], 1, "script plus recording is one script")


class RewriteLimitTests(RouteCase):
    def test_the_twenty_first_rewrite_is_refused_and_counts_apart_from_scripts(self):
        with self.quick_section():
            for _ in range(20):
                self.assertEqual(self.post("/script/section", {"section": "Open"}).status, 202)
                self.wait_idle()
            self.assert_limit(self.post("/script/section", {"section": "Open"}), "You've used today's 20 section rewrites. More at midnight.")
        self.assertEqual(self.used(), {"scripts": {"used": 0, "limit": 5}, "rewrites": {"used": 20, "limit": 20}, "storage": self.used()["storage"]})

    def test_a_rewrite_is_refused_while_another_job_runs_and_uses_nothing(self):
        limits.acquire_heavy(limits_view(self))
        self.assert_limit(self.post("/script/section", {"section": "Open"}), "One job at a time. Wait for the one running to finish.")
        self.assertEqual(self.used()["rewrites"]["used"], 0)


class StorageRouteTests(RouteCase):
    def full(self):
        return mock.patch("pdf_podcast.limits.storage_used", return_value=2_000_000_000)

    def test_over_the_cap_nothing_that_adds_files_starts_and_no_script_is_used(self):
        message = "Your episodes use your 2 GB. Delete some to make room."
        with self.full(), self.quick_script(), self.quick_render():
            self.assert_limit(self.member.request("POST", "/api/episodes", {"text": "One paragraph here.\n\nAnother."}), message)
            self.assert_limit(self.member.request("POST", "/api/episodes", raw=b"%PDF-1.4 x", headers={"Content-Type": "application/pdf"}), message)
            self.assert_limit(self.member.request("POST", "/api/episodes/link", {"url": "https://example.com/a"}), message)
            self.assert_limit(self.post("/sources", {"text": "More words."}), message)
            self.assert_limit(self.post("/render", {}), message)
            self.assert_limit(self.post("/script", {"job": "brief", "record": {"speed": 1.0}}), message)
        self.assertEqual(self.used()["scripts"]["used"], 0)
        with self.in_scope(self.sam):
            self.assertEqual(len(store.list_episodes()), 1)

    def test_over_the_cap_text_only_work_still_works(self):
        with self.full(), self.quick_script(), self.quick_section():
            self.assertEqual(self.member.request("PUT", f"/api/episodes/{self.theirs}", {"title": "Renamed"}).status, 200)
            self.assertEqual(self.post("/script", {"job": "brief"}).status, 202)
            self.wait_idle()
            self.assertEqual(self.post("/script/section", {"section": "Open"}).status, 202)
            self.wait_idle()
            self.assertEqual(self.member.request("GET", f"/api/episodes/{self.theirs}").status, 200)
            self.assertEqual(self.member.request("DELETE", f"/api/episodes/{self.theirs}").status, 200)

    def test_a_restore_and_an_import_are_not_stopped_by_the_cap(self):
        with self.in_scope(self.sam):
            store.archive_script(self.theirs)
        with self.full():
            self.assertEqual(self.post("/scripts/1/restore").status, 200)
            self.assertEqual(self.post("/script/import", {"source_id": "nope"}).status, 400)

    def test_the_owner_has_no_cap(self):
        with self.full():
            self.assertEqual(self.owner.request("POST", "/api/episodes", {"text": "One paragraph here.\n\nAnother."}).status, 201)

    def test_deleting_makes_room_at_once(self):
        with self.in_scope(self.sam):
            (store.episode_dir(self.theirs) / "episode.mp3").write_bytes(bytes(10_000))
        self.limit(storage_gb=0.1)
        usage = self.used()["storage"]
        self.assertGreaterEqual(usage["used"], 10_000)
        self.assertEqual(usage["limit"], 100_000_000)
        self.assertEqual(self.member.request("DELETE", f"/api/episodes/{self.theirs}").status, 200)
        self.assertEqual(self.used()["storage"]["used"], 0)

    def test_a_recording_that_finishes_over_the_cap_is_kept(self):
        with self.in_scope(self.sam):
            (store.episode_dir(self.theirs) / "episode.mp3").write_bytes(bytes(10))

        def render(episode_id, *args):
            (store.episode_dir(episode_id) / "episode.mp3").write_bytes(bytes(3000))
            jobs._finish(episode_id)

        self.limit(storage_gb=0.1)
        with mock.patch("pdf_podcast.episode_jobs._run_render", render), mock.patch("pdf_podcast.limits.storage_used", return_value=99_999_999):
            self.assertEqual(self.post("/render", {}).status, 202)
            self.wait_idle()
        with self.in_scope(self.sam):
            self.assertEqual((store.episode_dir(self.theirs) / "episode.mp3").stat().st_size, 3000)


class AccountUsageTests(RouteCase):
    def test_a_member_sees_their_usage_and_the_owner_sees_none(self):
        usage = self.used()
        self.assertEqual((usage["scripts"], usage["rewrites"]), ({"used": 0, "limit": 5}, {"used": 0, "limit": 20}))
        self.assertEqual(usage["storage"]["limit"], 2_000_000_000)
        self.assertGreater(usage["storage"]["used"], 0)
        self.assertIsNone(self.used(self.owner))

    def test_set_limits_shows_up_without_a_restart(self):
        self.limit(scripts=2, rewrites=3, storage_gb=1.5)
        usage = self.used()
        self.assertEqual((usage["scripts"]["limit"], usage["rewrites"]["limit"], usage["storage"]["limit"]), (2, 3, 1_500_000_000))


def limits_view(case):
    return Accounts(case.auth_dir, n=FAST).by_id(case.sam["id"])


if __name__ == "__main__":
    unittest.main()

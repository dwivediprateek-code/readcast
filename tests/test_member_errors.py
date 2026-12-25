"""What a person is shown when something fails: Readcast's own messages for everyone, raw tool and provider output only for the owner."""

import os
import shutil
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from pdf_podcast import errors, jobs, store
from pdf_podcast.ingest import ToolError
from pdf_podcast.providers import ProviderError, ProviderFailure
from tests.auth_helpers import QuietHandler, ServerCase, seed_account

GENERIC = "Something went wrong. Try again, or ask the owner."
SCRIPT = {"title": "T", "dek": "", "turns": [{"speaker": "host", "section": "Open", "text": "One two."}]}
RAW = "yt-dlp exited 1: /home/pat/.cache/secret-token-123"


class UnitTests(unittest.TestCase):
    def test_only_readcasts_own_plain_errors_are_for_people(self):
        self.assertTrue(errors.is_public(ValueError("This PDF has no readable text.")))
        self.assertTrue(errors.is_public(ProviderError("The script has no title.")))
        for exc in (ProviderFailure("OpenCode Go returned 500: body"), ToolError("yt-dlp is not installed."), RuntimeError("boom"), OSError("/etc/x"), KeyError("k"), UnicodeDecodeError("utf-8", b"", 0, 1, "bad")):
            self.assertFalse(errors.is_public(exc), type(exc).__name__)

    def test_a_failed_job_records_both_the_text_and_whether_it_is_for_people(self):
        self.assertEqual(errors.failed(ValueError("Plain.")), {"error": "Plain.", "error_public": True})
        self.assertEqual(errors.failed(ToolError("raw")), {"error": "raw", "error_public": False})

    def test_tool_hints_are_swapped_and_other_warnings_are_kept(self):
        warnings = ["Almost no text came out of this PDF. It may be a scan. Install tesseract to read it.", "The text is a caption track."]
        self.assertEqual(errors.for_member(warnings), ["This file needs a tool that isn't available here.", "The text is a caption track."])


class ErrorCase(ServerCase, unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="readout-test-"))
        os.environ["PDF_PODCAST_HOME"] = str(self.tmp)
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.addCleanup(os.environ.pop, "PDF_PODCAST_HOME", None)
        self.start_auth_server()
        self.addCleanup(self.stop_auth_server)
        self.sam = seed_account(self.auth_dir, "sam")
        self.owner = self.client
        self.owner.sign_in()
        self.member = self.new_client()
        self.member.sign_in(username="sam")
        self.logs = []
        patcher = mock.patch.object(QuietHandler, "log_message", lambda handler, fmt, *args: self.logs.append(fmt % args))
        patcher.start()
        self.addCleanup(patcher.stop)

    def make_episode(self, account, **meta):
        with self.in_scope(account):
            episode = store.new_id()
            store.new_episode_dir(episode)
            store.save_meta(episode, {"id": episode, "status": "script_ready", "title": "Ep", "created": "2026-01-01T00:00:00+00:00", **meta})
            store.save_script(episode, SCRIPT)
            store.save_sources(episode, [{"id": "s1", "title": "Source", "text": "Words to read.", "included": True, "kind": "text", "warnings": ["Almost no text came out of this PDF. It may be a scan. Install tesseract to read it.", "A plain note."]}])
        return episode

    def wait_idle(self):
        deadline = time.time() + 10
        while time.time() < deadline and jobs._BUSY:
            time.sleep(0.02)

    def view(self, client, episode):
        return client.call("GET", f"/api/episodes/{episode}")


class RequestErrorTests(ErrorCase):
    def link(self, client, exc):
        with mock.patch("pdf_podcast.ingest.fetch_source", side_effect=exc):
            return client.request("POST", "/api/episodes/link", {"url": "https://example.com/a"})

    def test_a_plain_message_reaches_everyone_unchanged(self):
        for client in (self.member, self.owner):
            reply = self.link(client, ValueError("That link stays on a private network."))
            self.assertEqual((reply.status, reply.json()), (400, {"error": "That link stays on a private network."}))

    def test_raw_tool_output_is_generic_for_a_member_and_whole_for_the_owner_and_goes_to_the_log(self):
        reply = self.link(self.member, ToolError(RAW))
        self.assertEqual((reply.status, reply.json()), (400, {"error": GENERIC}))
        self.assertTrue(any("secret-token-123" in line for line in self.logs), "the detail is in the log")
        self.assertEqual(self.link(self.owner, ToolError(RAW)).json(), {"error": RAW})

    def test_anything_unexpected_is_a_500_with_the_generic_text_for_a_member(self):
        reply = self.link(self.member, RuntimeError("Traceback /home/pat/readcast/src/x.py"))
        self.assertEqual((reply.status, reply.json()), (500, {"error": GENERIC}))
        reply = self.link(self.owner, RuntimeError("Traceback /home/pat/readcast/src/x.py"))
        self.assertEqual((reply.status, reply.json()), (500, {"error": "Traceback /home/pat/readcast/src/x.py"}))

    def test_a_provider_failure_on_a_put_is_generic_for_a_member_and_a_plain_provider_error_is_shown(self):
        episode = self.make_episode(self.sam)
        mine = self.make_episode(self.account)
        for exc, shown in ((ProviderFailure("OpenCode Go returned 500: sk-secret"), GENERIC), (ProviderError("The script has no title."), "The script has no title.")):
            with mock.patch("pdf_podcast.episode_jobs.validate_script", side_effect=exc):
                reply = self.member.request("PUT", f"/api/episodes/{episode}/script", {"script": SCRIPT})
            self.assertEqual((reply.status, reply.json()), (400, {"error": shown}))
        with mock.patch("pdf_podcast.episode_jobs.validate_script", side_effect=ProviderFailure("OpenCode Go returned 500: sk-secret")):
            self.assertEqual(self.owner.request("PUT", f"/api/episodes/{mine}/script", {"script": SCRIPT}).json(), {"error": "OpenCode Go returned 500: sk-secret"})


class JobErrorTests(ErrorCase):
    def run_failing_script(self, client, episode, exc):
        with mock.patch("pdf_podcast.jobs.write_script", side_effect=exc), mock.patch("traceback.print_exc"):
            self.assertEqual(client.request("POST", f"/api/episodes/{episode}/script", {"job": "brief"}).status, 202)
            self.wait_idle()
        return self.view(client, episode)

    def test_a_job_that_hits_raw_provider_output_shows_a_member_the_generic_sentence(self):
        episode = self.make_episode(self.sam)
        view = self.run_failing_script(self.member, episode, ProviderFailure("OpenCode Go returned 500: sk-secret"))
        self.assertEqual((view["status"], view["error"]), ("error", GENERIC))
        with self.in_scope(self.sam):
            meta = store.load_meta(episode)
        self.assertEqual((meta["error"], meta["error_public"]), ("OpenCode Go returned 500: sk-secret", False), "the detail is kept on disk for the owner's log")

    def test_the_owner_sees_the_detail(self):
        episode = self.make_episode(self.account)
        view = self.run_failing_script(self.owner, episode, ProviderFailure("OpenCode Go returned 500: sk-secret"))
        self.assertEqual(view["error"], "OpenCode Go returned 500: sk-secret")

    def test_readcasts_own_job_messages_reach_a_member(self):
        episode = self.make_episode(self.sam)
        view = self.run_failing_script(self.member, episode, ProviderError("The model did not return a usable script."))
        self.assertEqual(view["error"], "The model did not return a usable script.")

    def test_an_unexpected_failure_in_a_recording_is_generic_for_a_member(self):
        episode = self.make_episode(self.sam)
        with mock.patch("pdf_podcast.mix.render_episode", side_effect=RuntimeError("ffmpeg: /usr/bin/ffmpeg crashed")), mock.patch("traceback.print_exc"):
            self.assertEqual(self.member.request("POST", f"/api/episodes/{episode}/render", {}).status, 202)
            self.wait_idle()
        self.assertEqual(self.view(self.member, episode)["error"], GENERIC)

    def test_a_restart_message_is_for_people(self):
        episode = self.make_episode(self.sam, status="scripting")
        with self.in_scope(self.sam):
            store.interrupt_stuck()
        self.assertIn("The app was restarted", self.view(self.member, episode)["error"])

    def test_an_episode_with_no_error_shows_a_member_no_error(self):
        episode = self.make_episode(self.sam)
        self.assertEqual(self.view(self.member, episode)["error"], "")

    def test_old_errors_with_no_note_are_generic_for_a_member_and_whole_for_the_owner(self):
        mine, theirs = self.make_episode(self.account, status="error", error="raw old text"), self.make_episode(self.sam, status="error", error="raw old text")
        self.assertEqual(self.view(self.member, theirs)["error"], GENERIC)
        self.assertEqual(self.view(self.owner, mine)["error"], "raw old text")


class WarningTests(ErrorCase):
    def test_tool_hints_are_replaced_for_members_only(self):
        hint = "Install tesseract"
        theirs, mine = self.make_episode(self.sam), self.make_episode(self.account)
        member = self.view(self.member, theirs)
        self.assertEqual(member["warnings"], ["This file needs a tool that isn't available here.", "A plain note."])
        self.assertEqual(member["sources"][0]["warnings"], member["warnings"])
        owner = self.view(self.owner, mine)
        self.assertTrue(any(hint in w for w in owner["warnings"]))
        self.assertTrue(any(hint in w for w in owner["sources"][0]["warnings"]))


if __name__ == "__main__":
    unittest.main()

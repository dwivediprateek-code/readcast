"""Sharing one episode by link (003): the signed-in API, the public page, and what happens when things change."""

import io
import os
import re
import shutil
import tempfile
import time
import types
import unittest
from pathlib import Path
from unittest import mock

from pdf_podcast.accounts import Accounts
from pdf_podcast import jobs, listens, store, takes
from tests.auth_helpers import PASSWORD, ServerCase, seed_account
from tests.recorded_fixture import make_recorded
from tests.test_takes import FakeRender, _script

SHARE_HEADERS = {"cache-control": "no-store", "x-robots-tag": "noindex", "referrer-policy": "no-referrer"}
TRANSCRIPT_KEYS = {"take", "title", "dek", "duration", "chapters", "cues", "turns", "names", "words"}


class ShareCase(ServerCase, unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="readout-test-"))
        os.environ["PDF_PODCAST_HOME"] = str(self.tmp)
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.addCleanup(os.environ.pop, "PDF_PODCAST_HOME", None)
        os.environ.pop("READCAST_PUBLIC_URL", None)
        self.addCleanup(os.environ.pop, "READCAST_PUBLIC_URL", None)
        self.start_auth_server()
        self.addCleanup(self.stop_auth_server)
        self.sam = seed_account(self.auth_dir, "sam")
        self.owner = self.client
        self.owner.sign_in()
        self.member = self.new_client()
        self.member.sign_in(username="sam")
        self.stranger = self.new_client()
        self.mine = make_recorded(self.account["id"], title="Owner Tea", real=False)
        self.theirs = make_recorded(self.sam["id"], title="Sam Tea", real=False)

    def share(self, client=None, episode=None, method="POST"):
        return (client or self.owner).request(method, f"/api/episodes/{episode or self.mine}/share")

    def link(self, client=None, episode=None):
        """The /s/<token> path of an episode, made through the API."""
        reply = self.share(client, episode)
        self.assertEqual(reply.status, 200, reply.body)
        return "/s/" + reply.json()["url"].rsplit("/s/", 1)[1]


class ApiTests(ShareCase):
    def test_create_returns_the_same_link_twice_and_get_shows_it(self):
        first = self.share().json()
        self.assertEqual(self.share().json(), first)
        self.assertEqual(self.share(method="GET").json(), first)
        self.assertRegex(first["url"], rf"^http://127\.0\.0\.1:{self.port}/s/[A-Za-z0-9_-]{{32}}$")
        self.assertTrue(first["shared"])

    def test_it_says_when_nothing_is_shared_and_stopping_with_no_link_is_fine(self):
        self.assertEqual(self.share(method="GET").json(), {"shared": False})
        reply = self.share(method="DELETE")
        self.assertEqual((reply.status, reply.json()), (200, {"shared": False}))

    def test_an_episode_with_no_recording_is_refused_in_one_sentence(self):
        with self.in_scope():
            blank = store.new_id()
            store.new_episode_dir(blank)
            store.create_meta(blank, {"id": blank, "status": "script_ready", "title": "x"})
        reply = self.share(episode=blank)
        self.assertEqual((reply.status, reply.json()), (409, {"error": "Record this episode before sharing it."}))
        self.assertEqual(self.share(episode=blank, method="GET").json(), {"shared": False})

    def test_sharing_works_while_a_job_runs_and_over_every_limit(self):
        with self.in_scope():
            jobs.claim(self.mine)
        self.addCleanup(self.cleanup_claim)
        self.assertTrue(self.share().json()["shared"])
        self.assertTrue(self.share(method="GET").json()["shared"])
        self.assertFalse(self.share(method="DELETE").json()["shared"])
        from pdf_podcast.accounts import Accounts

        Accounts(self.auth_dir).set_limits("sam", 0, 0, 0.1)
        before = self.member.get("/api/account").json()
        self.assertTrue(self.share(self.member, self.theirs).json()["shared"])
        self.assertEqual(self.member.get("/api/account").json(), before)

    def cleanup_claim(self):
        with self.in_scope():
            jobs.release(self.mine)

    def test_after_a_stop_the_next_get_says_not_shared(self):
        self.share()
        self.share(method="DELETE")
        self.assertEqual(self.share(method="GET").json(), {"shared": False})

    def test_nobody_reaches_someone_elses_share_route(self):
        for client, episode in ((self.owner, self.theirs), (self.member, self.mine), (self.stranger, self.mine)):
            for method in ("GET", "POST", "DELETE"):
                reply = self.share(client, episode, method)
                self.assertIn(reply.status, (404, 401), (method, reply.status))
        self.assertEqual(self.share(self.member, self.theirs, "GET").json(), {"shared": False})

    def test_the_lists_say_shared_and_nothing_more(self):
        token_path = self.link()
        rows = self.owner.get("/api/episodes").json()["episodes"]
        self.assertEqual({row["id"]: row["shared"] for row in rows}, {self.mine: True})
        view = self.owner.get(f"/api/episodes/{self.mine}").json()
        self.assertTrue(view["shared"])
        token = token_path.rsplit("/", 1)[1]
        for text in (self.owner.get("/api/episodes").text(), self.owner.get(f"/api/episodes/{self.mine}").text(), self.member.get("/api/episodes").text()):
            self.assertNotIn(token, text)
            self.assertNotIn("/s/", text)
        self.assertEqual([row["shared"] for row in self.member.get("/api/episodes").json()["episodes"]], [False])

    def test_the_public_address_comes_from_the_environment_when_it_is_valid(self):
        with mock.patch.dict(os.environ, {"READCAST_PUBLIC_URL": "https://readcast.example.com/"}):
            reply = self.share().json()
            self.assertTrue(reply["url"].startswith("https://readcast.example.com/s/"))
            self.assertFalse(reply["private"])
        for bad in ("readcast.example.com", "ftp://x.example.com", "https://x.example.com/path", "https://u:p@x.example.com", "https://", "javascript:alert(1)"):
            with mock.patch.dict(os.environ, {"READCAST_PUBLIC_URL": bad}):
                self.assertTrue(self.share().json()["url"].startswith(f"http://127.0.0.1:{self.port}/s/"), bad)

    def test_private_addresses(self):
        from pdf_podcast.netrules import private_address

        private = ["http://readcast.example.com", "https://localhost:8020", "https://app.localhost", "https://127.0.0.1", "https://192.168.1.4:8020", "https://10.0.0.2", "https://169.254.1.1", "https://100.101.102.103", "https://[fd00::1]", "https://[::1]", "https://mac.local", "https://nas.lan", "https://x.internal", "https://x.home.arpa", "https://box.tailnet-name.ts.net", "https://mybox"]
        public = ["https://readcast.prateekdwivedi.com", "https://8.8.8.8", "https://example.com:8443", "https://100.128.0.1"]
        for url in private:
            self.assertTrue(private_address(url), url)
        for url in public:
            self.assertFalse(private_address(url), url)


class PublicTests(ShareCase):
    def setUp(self):
        super().setUp()
        self.path = self.link()

    def test_the_page_has_the_preview_tags_and_the_cover_answers_without_a_session(self):
        page = self.stranger.get(self.path)
        self.assertEqual(page.status, 200)
        text = page.text()
        self.assertIn('<meta property="og:title" content="Owner Tea">', text)
        self.assertIn('content="A short chat about tea."', text)
        self.assertIn('<meta property="og:type" content="website">', text)
        self.assertIn('<meta name="robots" content="noindex">', text)
        image = re.search(r'og:image" content="([^"]+)"', text).group(1)
        self.assertEqual(image, f"http://127.0.0.1:{self.port}{self.path}/cover")
        cover = self.new_client().get(image.replace(f"http://127.0.0.1:{self.port}", ""))
        self.assertEqual((cover.status, cover.headers["Content-Type"]), (200, "image/png"))
        self.assertEqual(cover.body[:4], b"\x89PNG")

    def test_nothing_in_the_page_the_data_or_the_headers_names_the_episode_the_person_or_the_feed(self):
        feed = self.owner.get("/api/feed").json()["path"]
        secret = feed.split("/")[2]
        for path in (self.path, self.path + "/transcript", self.path + "/cover", self.path + "/audio"):
            reply = self.stranger.get(path)
            blob = reply.body + str(reply.headers).encode()
            for leak in (self.mine, "owner", "/feed/", secret, str(self.account["id"])):
                self.assertNotIn(leak.encode(), blob.replace(b"og:", b""), (path, leak))

    def test_audio_streams_with_ranges_and_head(self):
        whole = self.stranger.get(self.path + "/audio")
        self.assertEqual((whole.status, whole.headers["Content-Type"], whole.headers["Accept-Ranges"]), (200, "audio/mpeg", "bytes"))
        self.assertIn("inline", whole.headers["Content-Disposition"])
        part = self.stranger.get(self.path + "/audio", headers={"Range": "bytes=10-19"})
        self.assertEqual((part.status, part.body, part.headers["Content-Range"]), (206, whole.body[10:20], f"bytes 10-19/{len(whole.body)}"))
        head = self.stranger.request("HEAD", self.path + "/audio")
        self.assertEqual((head.status, head.body, head.headers["Content-Length"]), (200, b"", str(len(whole.body))))

    def test_a_stale_take_gets_404_and_the_current_one_plays(self):
        take = self.stranger.get(self.path + "/transcript").json()["take"]
        self.assertEqual(self.stranger.get(f"{self.path}/audio?take={take}").status, 200)
        self.assertEqual(self.stranger.get(f"{self.path}/audio?take={'0' * 12}").status, 404)
        self.assertEqual(self.stranger.get(f"{self.path}/audio?take=nonsense").status, 404)

    def test_the_transcript_has_exactly_the_listed_keys(self):
        data = self.stranger.get(self.path + "/transcript").json()
        self.assertEqual(set(data), TRANSCRIPT_KEYS)
        self.assertEqual(data["names"], {"host": "Ada", "guest": "Ben"})
        self.assertEqual(set(data["turns"][0]), {"speaker", "section", "text"})
        self.assertEqual(len(data["turns"]), 4)
        self.assertEqual(len(data["words"]["turns"]), 4)
        self.assertEqual(data["title"], "Owner Tea")

    def test_without_word_times_there_are_none_and_nothing_is_started(self):
        with self.in_scope():
            (store.episode_dir(self.mine) / "words.json").unlink()
        with mock.patch("pdf_podcast.timing.load_words") as load:
            data = self.stranger.get(self.path + "/transcript").json()
            self.assertEqual(self.stranger.get(self.path).status, 200)
        load.assert_not_called()
        self.assertEqual(data["words"], {"turns": []})
        with self.in_scope():
            self.assertFalse((store.episode_dir(self.mine) / "words.json").exists())

    def test_every_answer_under_s_carries_the_three_headers_and_no_cookie(self):
        paths = [self.path, self.path + "/audio", self.path + "/cover", self.path + "/transcript", "/s", "/s/", "/s/short", self.path + "/nope", self.path + "/"]
        self.owner.cookie = self.owner.cookie  # signed in
        for client in (self.stranger, self.owner):
            for path in paths:
                for method in ("GET", "HEAD", "POST", "PUT", "DELETE", "PATCH"):
                    reply = client.request(method, path, same_origin=True)
                    headers = {k.lower(): v for k, v in reply.headers.items()}
                    for name, value in SHARE_HEADERS.items():
                        self.assertEqual(headers.get(name), value, (method, path, reply.status))
                    self.assertNotIn("set-cookie", headers, (method, path))

    def test_a_visit_signs_nobody_in_and_the_app_stays_closed(self):
        reply = self.stranger.get(self.path)
        self.assertNotIn("Set-Cookie", reply.headers)
        self.assertEqual(self.stranger.get("/api/episodes").status, 401)
        self.stranger.cookie = "readcast_session_is_not_a_thing"
        self.assertEqual(self.stranger.get(self.path).status, 200)
        self.assertEqual(self.stranger.get("/api/episodes").status, 401)

    def test_the_token_is_masked_in_the_log(self):
        from pdf_podcast.gate import GateMixin

        captured = io.StringIO()
        with mock.patch("sys.stderr", captured):
            handler = types.SimpleNamespace(address_string=lambda: "127.0.0.1")
            for line in (f'"GET {self.path}/audio?take=abc HTTP/1.1" 200 -', f'"GET {self.path} HTTP/1.1" 200 -'):
                GateMixin.log_message(handler, "%s", line)
        text = captured.getvalue()
        token = self.path.rsplit("/", 1)[1]
        self.assertNotIn(token, text)
        self.assertEqual(text.count("/s/***"), 2)
        self.assertIn("/static/s/x", self._masked('"GET /static/s/x HTTP/1.1" 200 -'))

    def _masked(self, line):
        from pdf_podcast.gate import GateMixin

        out = io.StringIO()
        with mock.patch("sys.stderr", out):
            handler = types.SimpleNamespace(address_string=lambda: "x")
            GateMixin.log_message(handler, "%s", line)
        return out.getvalue()

    def test_the_page_and_the_transcript_answer_quickly(self):
        for path in (self.path, self.path + "/transcript"):
            started = time.perf_counter()
            self.assertEqual(self.stranger.get(path).status, 200)
            self.assertLess(time.perf_counter() - started, 1.0, path)


class LifecycleTests(ShareCase):
    def setUp(self):
        super().setUp()
        self.path = self.link()
        self.render = FakeRender()
        patch = mock.patch("pdf_podcast.mix.render_episode", self.render)
        patch.start()
        self.addCleanup(patch.stop)
        fin = mock.patch("pdf_podcast.jobs._finish_audio", lambda eid, script, chapters: jobs._clean_chapters(chapters))
        fin.start()
        self.addCleanup(fin.stop)

    def gone(self, path=None, client=None):
        reply = (client or self.stranger).get(path or self.path)
        return reply.status == 404 and b"This link doesn" in reply.body

    def test_stopping_ends_the_link_at_once(self):
        self.assertEqual(self.stranger.get(self.path + "/audio").status, 200)
        self.share(method="DELETE")
        for suffix in ("", "/audio", "/cover", "/transcript"):
            self.assertTrue(self.gone(self.path + suffix), suffix)
        self.share()
        self.assertNotEqual(self.link(), self.path, "a new link, never the old one")

    def test_deleting_the_episode_or_removing_the_account_deletes_the_link(self):
        self.assertEqual(self.owner.request("DELETE", f"/api/episodes/{self.mine}").status, 200)
        self.assertTrue(self.gone())
        self.assertFalse(self.httpd.auth.shares.any())
        member_path = self.link(self.member, self.theirs)
        self.assertEqual(self.stranger.get(member_path).status, 200)
        self.httpd.auth.accounts.remove("sam")
        self.assertTrue(self.gone(member_path))
        self.assertFalse(self.httpd.auth.shares.any())

    def test_disabling_the_account_stops_its_links_and_enabling_brings_them_back(self):
        member_path = self.link(self.member, self.theirs)
        self.httpd.auth.accounts.set_active("sam", False)
        self.assertTrue(self.gone(member_path))
        self.httpd.auth.accounts.set_active("sam", True)
        self.assertEqual(self.stranger.get(member_path).status, 200)

    def test_a_script_edit_keeps_the_recording_and_the_title_and_cover_follow(self):
        before = self.stranger.get(self.path + "/transcript").json()
        cover = self.stranger.get(self.path + "/cover").body
        with self.in_scope():
            script = store.load_script(self.mine)
        edited = {**script, "title": "A New Name", "dek": "A new line.", "turns": [{**script["turns"][0], "text": "Totally different words now."}] + script["turns"][1:]}
        self.assertEqual(self.owner.request("PUT", f"/api/episodes/{self.mine}/script", body=edited).status, 200)
        after = self.stranger.get(self.path + "/transcript").json()
        self.assertEqual((after["turns"], after["chapters"], after["cues"], after["take"]), (before["turns"], before["chapters"], before["cues"], before["take"]))
        self.assertEqual((after["title"], after["dek"]), ("A New Name", "A new line."))
        self.assertIn('og:title" content="A New Name"', self.stranger.get(self.path).text())
        self.assertNotEqual(self.stranger.get(self.path + "/cover").body, cover)

    def test_an_import_with_new_speaker_names_changes_nothing_on_the_link(self):
        with self.in_scope():
            script = store.load_script(self.mine)
            store.save_script(self.mine, {**script, "names": {"host": "Zed", "guest": "Yara"}})
        self.assertEqual(self.stranger.get(self.path + "/transcript").json()["names"], {"host": "Ada", "guest": "Ben"})

    def test_a_stopped_or_failed_recording_keeps_the_old_take_and_a_finished_one_replaces_it(self):
        old = self.stranger.get(self.path + "/transcript").json()
        for failure in (RuntimeError("model fell over"), jobs._Cancelled()):
            self.render.fail = failure
            with self.in_scope(), mock.patch("traceback.print_exc"):
                store.save_script(self.mine, _script(5))
                jobs.claim(self.mine)
                jobs._run_render(self.mine, "af_heart", "am_michael", 1.0)
            again = self.stranger.get(self.path + "/transcript").json()
            self.assertEqual((again["take"], again["turns"], again["cues"]), (old["take"], old["turns"], old["cues"]))
            self.assertEqual(self.stranger.get(f"{self.path}/audio?take={old['take']}").status, 200)
        self.render.fail = None
        self.render.n = 5
        with self.in_scope():
            jobs.claim(self.mine)
            jobs._run_render(self.mine, "af_heart", "am_michael", 1.0)
        new = self.stranger.get(self.path + "/transcript").json()
        self.assertNotEqual(new["take"], old["take"])
        self.assertEqual(new["turns"][0]["text"], "Recording number 5.")
        self.assertEqual(self.stranger.get(f"{self.path}/audio?take={old['take']}").status, 404)
        self.assertEqual(self.stranger.get(f"{self.path}/audio?take={new['take']}").body, b"ID3-5")


class StatsTests(ShareCase):
    """GET /api/episodes/<id>/share/stats (006, AC-006.1 and AC-006.5)."""

    def setUp(self):
        super().setUp()
        self.token = self.link()[3:]

    def stats(self, client=None, episode=None):
        return (client or self.owner).get(f"/api/episodes/{episode or self.mine}/share/stats")

    def count(self, play="A" * 22, listened=30, now=1_800_000_000.0, token=None):
        return listens.record(self.auth_dir, token or self.token, "abc", 600, play, listened, listened, now, "2026-12-22")

    def test_the_figures_after_some_reports(self):
        self.count()
        self.count("B" * 22, 45)
        reply = self.stats()
        self.assertEqual(reply.status, 200)
        self.assertEqual(reply.json(), {"plays": 2, "listened": 75, "finished": 0, "last": "2027-01-15T08:00:00+00:00"})
        self.assertEqual(reply.headers["Cache-Control"], "private")

    def test_a_link_nobody_played_has_zeros_and_no_file_is_made(self):
        self.assertEqual(self.stats().json(), {"plays": 0, "listened": 0, "finished": 0, "last": None})
        self.assertFalse((self.auth_dir / listens.FOLDER).exists())

    def test_an_episode_that_is_not_shared_has_no_stats(self):
        self.share(method="DELETE")
        reply = self.stats()
        self.assertEqual((reply.status, reply.json()), (404, {"error": "Not found."}))
        self.assertEqual(self.stats(episode="f" * 32).status, 404)

    def test_nobody_reads_someone_elses_stats(self):
        self.link(self.member, self.theirs)
        self.assertEqual(self.stats(self.member, self.theirs).status, 200)
        for client, episode in ((self.owner, self.theirs), (self.member, self.mine)):
            self.assertEqual(self.stats(client, episode).status, 404)
        self.assertEqual(self.stats(self.stranger).status, 401)

    def test_a_damaged_file_gives_500_with_one_line_and_the_link_still_works(self):
        path = listens.path_for(self.auth_dir, self.token)
        path.parent.mkdir(mode=0o700)
        path.write_bytes(b"{broken")
        reply = self.stats()
        self.assertEqual((reply.status, reply.json()), (500, {"error": "Couldn't load listening stats."}))
        self.assertEqual(self.share(method="GET").json()["shared"], True)
        self.assertEqual(self.stranger.get("/s/" + self.token).status, 200)
        self.share(method="DELETE")  # Stop sharing clears it
        self.assertFalse(path.exists())
        self.share()
        self.assertEqual(self.stats().json()["plays"], 0)

    def test_it_works_while_a_job_runs_and_over_every_limit(self):
        self.count()
        with self.in_scope():
            jobs.claim(self.mine)
        self.addCleanup(self.cleanup_claim)
        Accounts(self.auth_dir).set_limits("sam", 0, 0, 0.1)
        self.assertEqual(self.stats().json()["plays"], 1)

    def cleanup_claim(self):
        with self.in_scope():
            jobs.release(self.mine)

    def test_stop_sharing_then_create_link_starts_at_zero(self):
        self.count()
        self.share(method="DELETE")
        self.share()
        self.assertEqual(self.stats().json(), {"plays": 0, "listened": 0, "finished": 0, "last": None})

    def test_disabling_and_enabling_keeps_the_figures(self):
        self.count()
        accounts = Accounts(self.auth_dir)
        accounts.set_active("sam", False)
        accounts.set_active("sam", True)
        self.assertEqual(self.stats().json()["plays"], 1)

    def test_re_recording_keeps_the_figures(self):
        self.count()
        render = FakeRender()
        with mock.patch("pdf_podcast.mix.render_episode", render), mock.patch("pdf_podcast.jobs._finish_audio", lambda eid, script, chapters: jobs._clean_chapters(chapters)):
            with self.in_scope():
                store.save_script(self.mine, _script(5))
                jobs.claim(self.mine)
                jobs._run_render(self.mine, "af_heart", "am_michael", 1.0)
        self.assertEqual(self.stats().json()["plays"], 1)

    def test_the_figures_are_text_numbers_only(self):
        self.count()
        self.assertEqual(set(self.stats().json()), {"plays", "listened", "finished", "last"})


if __name__ == "__main__":
    unittest.main()

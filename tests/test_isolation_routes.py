"""Each person sees only their own episodes: every episode route answers 404 for someone else's episode, exactly as for one that doesn't exist."""

import os
import shutil
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from pdf_podcast import jobs, store
from pdf_podcast.accounts import Accounts
from tests.auth_helpers import FAST, PASSWORD, ServerCase, seed_account

SRC = Path(__file__).resolve().parent.parent / "src" / "pdf_podcast"

# Every route that names an episode: (method, what follows /api/episodes/<id>). A new route has to be added here;
# test_auth_routes.test_every_route_in_the_source_is_in_the_table makes sure the source and its table agree.
EPISODE_ROUTES = [
    ("GET", ""),
    ("GET", "/audio"),
    ("GET", "/share"),
    ("GET", "/share/stats"),
    ("GET", "/words"),
    ("GET", "/cover"),
    ("GET", "/chapters.json"),
    ("GET", "/scripts"),
    ("HEAD", "/audio"),
    ("POST", "/script"),
    ("POST", "/script/import"),
    ("POST", "/script/section"),
    ("POST", "/topics"),
    ("POST", "/scripts/1/restore"),
    ("POST", "/sources"),
    ("POST", "/share"),
    ("POST", "/render"),
    ("POST", "/cancel"),
    ("PUT", ""),
    ("PUT", "/sources"),
    ("PUT", "/topics"),
    ("PUT", "/script"),
    ("DELETE", ""),
    ("DELETE", "/share"),
]
SCRIPT = {"title": "T", "dek": "", "turns": [{"speaker": "host", "section": "Open", "text": "One two."}]}


class IsolationCase(ServerCase, unittest.TestCase):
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
        self.mine = self.make_episode(self.account, "Owner episode")
        self.theirs = self.make_episode(self.sam, "Sam episode")

    def make_episode(self, account, title):
        with self.in_scope(account):
            episode = store.new_id()
            store.new_episode_dir(episode)
            store.save_meta(episode, {"id": episode, "status": "done", "title": title, "created": "2026-01-01T00:00:00+00:00"})
            store.save_script(episode, {**SCRIPT, "title": title})
            (store.episode_dir(episode) / "episode.mp3").write_bytes(bytes(range(256)) * 4)
        return episode

    def missing(self):
        return os.urandom(16).hex()

    def send(self, client, method, episode, suffix, body=None, **kw):
        return client.request(method, f"/api/episodes/{episode}{suffix}", body=body, **kw)


class EveryRouteTests(IsolationCase):
    def test_someone_elses_episode_answers_like_one_that_doesnt_exist_on_every_route_and_method(self):
        for client, foreign in ((self.member, self.mine), (self.owner, self.theirs)):
            for method, suffix in EPISODE_ROUTES:
                body = {} if method in ("POST", "PUT") else None
                absent = self.send(client, method, self.missing(), suffix, body)
                reply = self.send(client, method, foreign, suffix, body)
                self.assertEqual(absent.status, 404, (method, suffix))
                self.assertEqual((reply.status, reply.body), (absent.status, absent.body), (method, suffix))

    def test_a_request_for_someone_elses_episode_changes_nothing(self):
        with self.in_scope(self.account):
            before = {p.name: p.read_bytes() for p in store.episode_dir(self.mine).iterdir()}
        for method, suffix in EPISODE_ROUTES:
            body = {"title": "Hijacked", "text": "x"} if method in ("POST", "PUT") else None
            self.send(self.member, method, self.mine, suffix, body)
        with self.in_scope(self.account):
            after = {p.name: p.read_bytes() for p in store.episode_dir(self.mine).iterdir()}
        self.assertEqual(after, before)

    def test_the_check_comes_before_the_body_and_before_any_busy_check(self):
        for method, suffix in (("POST", "/script"), ("PUT", "/script"), ("PUT", ""), ("POST", "/sources"), ("DELETE", "")):
            absent = self.send(self.member, method, self.missing(), suffix, raw=b"{nope", headers={"Content-Type": "application/json"})
            reply = self.send(self.member, method, self.mine, suffix, raw=b"{nope", headers={"Content-Type": "application/json"})
            self.assertEqual((reply.status, reply.body), (404, absent.body), (method, suffix))
            wrong = self.send(self.member, method, self.mine, suffix, [1, 2, 3])
            self.assertEqual(wrong.status, 404, (method, suffix))
            huge = self.send(self.member, method, self.mine, suffix, raw=b"", headers={"Content-Length": "99999999999"})
            self.assertEqual(huge.status, 404, (method, suffix))
        with self.in_scope(self.account):
            self.assertTrue(jobs.claim(self.mine))  # busy: the owner would get 409
        try:
            for method, suffix in (("PUT", "/script"), ("DELETE", ""), ("POST", "/render"), ("POST", "/cancel")):
                self.assertEqual(self.send(self.member, method, self.mine, suffix, {}).status, 404, (method, suffix))
            self.assertEqual(self.send(self.owner, "DELETE", self.mine, "").status, 409, "the owner still gets the busy answer")
        finally:
            with self.in_scope(self.account):
                jobs.release(self.mine)

    def test_post_and_put_on_a_missing_episode_are_404_not_400(self):
        for method, suffix in (("POST", "/script"), ("POST", "/render"), ("POST", "/sources"), ("PUT", ""), ("PUT", "/script")):
            self.assertEqual(self.send(self.owner, method, self.missing(), suffix, {}).status, 404, (method, suffix))

    def test_an_id_that_is_not_an_id_is_404_and_the_fixed_routes_still_work(self):
        for bad in ("zz", "link2", "0123", "../x", "A" * 32, "a" * 31, "a" * 33):
            for method, suffix in (("GET", ""), ("POST", "/script"), ("DELETE", "")):
                self.assertEqual(self.send(self.owner, method, bad, suffix, {} if method == "POST" else None).status, 404, (bad, method))
        self.assertEqual(self.owner.get("/api/episodes/").status, 404)
        link = self.owner.request("POST", "/api/episodes/link", {"url": "not a link"})
        self.assertEqual((link.status, link.json()["error"]), (400, "Paste an http or https link."))
        self.assertEqual(self.owner.get("/api/episodes").status, 200)

    def test_the_library_shows_only_your_own(self):
        self.assertEqual([row["title"] for row in self.owner.call("GET", "/api/episodes")["episodes"]], ["Owner episode"])
        self.assertEqual([row["title"] for row in self.member.call("GET", "/api/episodes")["episodes"]], ["Sam episode"])

    def test_a_new_episode_belongs_to_whoever_made_it(self):
        view = self.member.call("POST", "/api/episodes", {"text": "One paragraph here.\n\nAnother one there.", "title": "Mine"})
        self.assertEqual(self.owner.get(f"/api/episodes/{view['id']}").status, 404)
        self.assertEqual(self.member.get(f"/api/episodes/{view['id']}").status, 200)
        self.assertTrue((store.account_root(self.sam["id"]) / view["id"] / "meta.json").is_file())
        self.assertFalse((store.account_root(self.account["id"]) / view["id"]).exists())
        self.assertEqual(len(self.owner.call("GET", "/api/episodes")["episodes"]), 1)

    def test_a_member_with_no_episodes_yet_has_an_empty_library_and_no_folder(self):
        newcomer = seed_account(self.auth_dir, "kim")
        client = self.new_client()
        client.sign_in(username="kim")
        self.assertEqual(client.call("GET", "/api/episodes"), {"episodes": []})
        self.assertFalse(store.account_root(newcomer["id"]).exists(), "reading creates nothing")
        self.assertEqual(self.send(client, "GET", self.mine, "").status, 404)
        self.assertFalse(store.account_root(newcomer["id"]).exists())

    def test_signing_in_needs_a_username_and_each_session_is_its_own_person(self):
        anon = self.new_client()
        for fields in ({"password": PASSWORD}, {"username": "", "password": PASSWORD}, {"username": "nobody", "password": PASSWORD}, {"username": "sam", "password": "wrong horse battery"}):
            reply = anon.form("/signin", fields)
            self.assertEqual(reply.status, 401, fields)
            self.assertIn('data-state="wrong"', reply.text())
        self.assertEqual(anon.get("/api/episodes").status, 401)
        self.assertEqual(self.member.call("GET", "/api/feed")["path"], self.sam_link_path())
        mixed = self.new_client()
        mixed.sign_in(username="  SAM ")
        self.assertEqual([row["title"] for row in mixed.call("GET", "/api/episodes")["episodes"]], ["Sam episode"])

    def sam_link_path(self):
        return f"/feed/{self.sam['feed']}/podcast.xml"


class JobTests(IsolationCase):
    def run_script_job(self, client, episode, release, fake):
        with mock.patch("pdf_podcast.jobs.write_script", fake):
            self.assertEqual(client.request("POST", f"/api/episodes/{episode}/script", {"job": "brief"}).status, 202)
            release.set()

    def wait_idle(self, account, episode, timeout=10):
        deadline = time.time() + timeout
        while time.time() < deadline and (account["id"], episode) in jobs._BUSY:
            time.sleep(0.02)
        self.assertNotIn((account["id"], episode), jobs._BUSY)

    def test_a_job_started_by_a_member_writes_into_their_own_folder(self):
        release = threading.Event()
        script = {"title": "Written", "dek": "", "words": 3, "mode": "solo", "job": "brief", "turns": [{"speaker": "host", "section": "Open", "text": "One two three."}]}

        def fake(*args, **kwargs):
            release.wait(10)
            return script, []

        self.run_script_job(self.member, self.theirs, release, fake)
        self.wait_idle(self.sam, self.theirs)
        written = store.account_root(self.sam["id"]) / self.theirs / "script.json"
        self.assertIn("Written", written.read_text())
        self.assertFalse((store.account_root(self.account["id"]) / self.theirs).exists())
        with self.in_scope(self.account):
            self.assertEqual(store.load_script(self.mine)["title"], "Owner episode")

    def test_the_same_episode_id_in_two_accounts_is_busy_separately(self):
        with self.in_scope(self.account):
            self.assertTrue(jobs.claim(self.mine))
            self.assertFalse(jobs.claim(self.mine))
        with self.in_scope(self.sam):
            self.assertTrue(jobs.claim(self.mine))
            self.assertTrue(jobs.is_busy(self.mine))
            jobs.release(self.mine)
        with self.in_scope(self.account):
            self.assertTrue(jobs.is_busy(self.mine))
            jobs.release(self.mine)
            self.assertFalse(jobs.is_busy(self.mine))

    def test_removing_an_account_mid_job_stops_the_job_and_nothing_comes_back(self):
        release = threading.Event()
        started = threading.Event()

        def slow(*args, **kwargs):
            started.set()
            release.wait(10)
            return {"title": "Late", "dek": "", "words": 3, "mode": "solo", "job": "brief", "turns": [{"speaker": "host", "section": "Open", "text": "One two three."}]}, []

        with mock.patch("pdf_podcast.jobs.write_script", slow):
            self.assertEqual(self.member.request("POST", f"/api/episodes/{self.theirs}/script", {"job": "brief"}).status, 202)
            self.assertTrue(started.wait(10))
            Accounts(self.auth_dir, n=FAST).remove("sam")
            self.assertFalse(store.account_root(self.sam["id"]).exists())
            release.set()
            self.wait_idle(self.sam, self.theirs)
        self.assertFalse(store.account_root(self.sam["id"]).exists(), "a stopped job doesn't re-create the folder")
        self.assertEqual(self.member.get("/api/episodes").status, 401)

    def test_a_removed_accounts_folder_is_never_made_again(self):
        folder = store.account_root(self.sam["id"]) / self.theirs / "deeper"
        Accounts(self.auth_dir, n=FAST).remove("sam")
        with store.account_scope(self.sam["id"]):
            with self.assertRaises(store.AccountGone):
                store.ensure_dir(folder)
            with self.assertRaises(store.AccountGone):
                store.ensure_parent(folder / "file.json")
        self.assertFalse(store.account_root(self.sam["id"]).exists())

    def test_no_work_runs_with_no_account(self):
        with self.assertRaises(store.NoAccount):
            store.episodes_dir()
        with self.assertRaises(store.NoAccount):
            store.episode_dir("a" * 32)
        with self.assertRaises(store.NoAccount):
            store.list_episodes()
        with self.assertRaises(store.NoAccount):
            jobs.is_busy("a" * 32)

    def test_spawned_work_keeps_the_account(self):
        seen = []
        with store.account_scope(self.sam["id"]):
            jobs.spawn(lambda: seen.append(store.current_account.get())).join()
        self.assertEqual(seen, [self.sam["id"]])
        self.assertIsNone(store.current_account.get())

    def test_a_removed_account_cannot_write_into_a_deleted_folder(self):
        with store.account_scope("f" * 16):
            with self.assertRaises(store.AccountGone):
                store.save_meta("a" * 32, {"id": "x"})
            self.assertFalse(store.account_root("f" * 16).exists())

    def test_start_up_passes_tidy_each_account_inside_its_own_folder(self):
        from pdf_podcast import server

        for account, episode in ((self.account, self.mine), (self.sam, self.theirs)):
            with self.in_scope(account):
                meta = store.load_meta(episode)
                store.save_meta(episode, {**meta, "status": "scripting"})
        seen = []
        with mock.patch("pdf_podcast.timing.time_everything", lambda: seen.append(store.current_account.get())):
            server._start_up_passes(Accounts(self.auth_dir, n=FAST))
            deadline = time.time() + 5
            while len(seen) < 2 and time.time() < deadline:
                time.sleep(0.02)
        self.assertEqual(sorted(seen), sorted([self.account["id"], self.sam["id"]]))
        for account, episode in ((self.account, self.mine), (self.sam, self.theirs)):
            with self.in_scope(account):
                self.assertEqual(store.load_meta(episode)["status"], "error")


class SourceRuleTests(unittest.TestCase):
    """The rules that keep the isolation from being bypassed, checked by reading the code."""

    def code(self):
        for path in sorted(SRC.glob("*.py")):
            yield path, path.read_text()

    def test_threads_only_start_in_jobs_spawn(self):
        for path, text in self.code():
            if path.name != "jobs.py":
                self.assertNotRegex(text, r"threading\.Thread\(", f"{path.name} starts its own thread; use jobs.spawn so the account carries over")

    def test_folders_are_only_made_by_the_store_helpers(self):
        allowed = {"store.py", "authfiles.py", "migrate.py"}
        for path, text in self.code():
            if path.name not in allowed:
                self.assertNotRegex(text, r"\.mkdir\(", f"{path.name} makes a folder itself; use store.new_episode_dir or store.ensure_dir")

    def test_nothing_outside_the_store_builds_an_episodes_path(self):
        allowed = {"store.py", "migrate.py"}
        for path, text in self.code():
            if path.name not in allowed:
                self.assertNotRegex(text, r"project_root\(", path.name)
                self.assertNotRegex(text, r'/ "episodes"|"episodes" /', path.name)

    def test_busy_state_is_only_touched_through_the_job_helpers(self):
        for path, text in self.code():
            if path.name not in ("jobs.py",):
                self.assertNotRegex(text, r"\b_BUSY\b|\b_CANCEL\b", f"{path.name} reaches into the busy table")


if __name__ == "__main__":
    unittest.main()

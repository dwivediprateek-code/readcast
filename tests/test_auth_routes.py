"""The gate: nothing is reachable without signing in, and signing in and out works. Real server on a free port."""

import io
import os
import re
import shutil
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from pdf_podcast import auth, store
from pdf_podcast.server import Handler
from tests.auth_helpers import PASSWORD, ServerCase

SRC = Path(__file__).resolve().parent.parent / "src" / "pdf_podcast"
OPEN_NOTE = "Sign in required."

# Every route the server answers once signed in: (method, a real-looking path, the route text as written in the source).
EP = "/api/episodes/0123456789abcdef0123456789abcdef"
ROUTES = [
    ("GET", "/api/options", "/api/options"),
    ("GET", "/api/episodes", "/api/episodes"),
    ("GET", EP, ""),
    ("GET", EP + "/audio", "/audio"),
    ("GET", EP + "/share", "/share"),
    ("GET", EP + "/share/stats", "/share/stats"),
    ("GET", EP + "/words", "/words"),
    ("GET", EP + "/cover", "/cover"),
    ("GET", EP + "/chapters.json", "/chapters.json"),
    ("GET", EP + "/scripts", "/scripts"),
    ("POST", "/api/episodes", "/api/episodes"),
    ("POST", "/api/episodes/link", "/api/episodes/link"),
    ("POST", "/api/preview-voice", "/api/preview-voice"),
    ("POST", EP + "/script", "/script"),
    ("POST", EP + "/script/import", "/script/import"),
    ("POST", EP + "/script/section", "/script/section"),
    ("POST", EP + "/topics", "/topics"),
    ("POST", EP + "/scripts/1/restore", "/scripts/"),
    ("POST", EP + "/sources", "/sources"),
    ("POST", EP + "/share", "/share"),
    ("POST", EP + "/render", "/render"),
    ("POST", EP + "/cancel", "/cancel"),
    ("POST", "/signout", "/signout"),
    ("PUT", EP, ""),
    ("PUT", EP + "/sources", "/sources"),
    ("PUT", EP + "/topics", "/topics"),
    ("PUT", EP + "/script", "/script"),
    ("DELETE", EP, ""),
    ("DELETE", EP + "/share", "/share"),
    ("GET", "/api/feed", "/api/feed"),
    ("POST", "/api/feed/reset", "/api/feed/reset"),
    ("GET", "/api/account", "/api/account"),
    ("POST", "/api/account/password", "/api/account/password"),
]
# Routes that answer without a session, on purpose (AC-001.1).
OPEN = [
    ("GET", "/static/app.css", "/static/"),
    ("GET", "/signin", "/signin"),
    ("POST", "/signin", "/signin"),
    # Share links answer without a session on purpose (AC-003.2): GET and HEAD, and POST at /s/<token>/listen only (AC-006.3), always with a working token.
    ("GET", "/s", "/s"),
    ("GET", "/s/x", "/s/"),
    ("POST", "/s/x/listen", "/s/"),
]
APP_ADDRESS = ["/", "/index.html", "/?episode=abc", "/index.html?x=1"]


class ServerTests(ServerCase, unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="readout-test-"))
        os.environ["PDF_PODCAST_HOME"] = str(self.tmp)
        self.addCleanup(self.cleanup)
        self.start_auth_server()

    def cleanup(self):
        self.stop_auth_server()
        os.environ.pop("PDF_PODCAST_HOME", None)
        shutil.rmtree(self.tmp, ignore_errors=True)

    # ----- default deny -----

    def test_every_route_refuses_an_anonymous_request(self):
        for method, path, _ in ROUTES:
            for body in (None, {}):
                reply = self.client.request(method, path, body=body if method != "GET" else None)
                self.assertEqual(reply.status, 401, (method, path))
                self.assertEqual(reply.headers["Cache-Control"], "no-store")
                self.assertEqual(reply.json(), {"error": OPEN_NOTE})

    def test_unknown_addresses_and_methods_look_the_same_as_real_ones(self):
        for method, path in (("GET", "/api/nope"), ("GET", "/nope"), ("POST", "/"), ("PUT", "/"), ("DELETE", "/"), ("PATCH", "/x"), ("OPTIONS", "/"), ("TRACE", "/"), ("GET", "/static"), ("GET", "/signin/"), ("POST", "/podcast.xml")):
            reply = self.client.request(method, path)
            self.assertEqual(reply.status, 401, (method, path))
            self.assertEqual(reply.json(), {"error": OPEN_NOTE})

    def test_head_follows_the_same_gate_and_sends_no_body(self):
        for path in ("/api/episodes", "/api/nope", EP + "/audio", EP + "/cover"):
            reply = self.client.request("HEAD", path)
            self.assertEqual((reply.status, reply.body), (401, b""), path)
        for path in APP_ADDRESS:
            reply = self.client.request("HEAD", path)
            self.assertEqual((reply.status, reply.body), (200, b""), path)
            self.assertEqual(reply.headers["Cache-Control"], "no-store")
            self.assertIn("text/html", reply.headers["Content-Type"])

    def test_the_app_address_shows_only_the_sign_in_page(self):
        for path in APP_ADDRESS:
            reply = self.client.get(path)
            page = reply.text()
            self.assertEqual(reply.status, 200, path)
            self.assertEqual(reply.headers["Cache-Control"], "no-store")
            self.assertIn('action="/signin"', page)
            self.assertIn('data-state="ready"', page)
            for leak in ("app.js", "Loading your episodes", 'id="view"', 'id="bar"'):
                self.assertNotIn(leak, page, path)

    def test_the_return_path_is_kept_and_escaped(self):
        page = self.client.get("/?episode=abc&tab=script").text()
        self.assertIn('value="/?episode=abc&amp;tab=script"', page)
        page = self.client.get('/?x="><script>alert(1)</script>').text()
        self.assertNotIn("<script>alert", page)

    def test_open_routes(self):
        self.assertEqual(self.client.get("/static/app.css").status, 200)
        self.assertEqual(self.client.request("HEAD", "/static/app.css").body, b"")
        self.assertEqual(self.client.get("/static/missing.css").status, 404)
        self.assertEqual(self.client.get("/static/signin.html").status, 404)  # the template itself is not served
        reply = self.client.get("/signin")
        self.assertEqual((reply.status, reply.headers["Location"]), (303, "/"))

    def test_every_route_in_the_source_is_in_the_table(self):
        known = {literal for _, _, literal in ROUTES + OPEN if literal} | {"/", "/index.html", "/podcast.xml", "/feed", "/feed/", "/static/", "/signin", "/restore"}
        seen = set()
        for name in ("server.py", "media.py", "gate.py", "episode_create.py", "episode_jobs.py", "account_api.py", "share_api.py", "share_page.py"):
            text = (SRC / name).read_text()
            for match in re.finditer(r'(?:path|rest)\s*(?:==|\.startswith\(|in \()\s*([^:\n]*)', text):
                seen.update(re.findall(r'"(/[^"]*)"', match.group(1)))
        self.assertEqual(sorted(seen - known), [], "A route exists that the every-route table doesn't list.")

    # ----- signing in -----

    def test_sign_in_sets_a_cookie_and_returns_to_the_asked_address(self):
        reply = self.client.form("/signin", {"username": "owner", "password": PASSWORD, "next": "/?episode=abc&tab=script"})
        self.assertEqual((reply.status, reply.headers["Location"]), (303, "/?episode=abc&tab=script"))
        cookie = reply.headers["Set-Cookie"]
        for part in ("HttpOnly", "SameSite=Lax", "Path=/", "Max-Age=2592000"):
            self.assertIn(part, cookie)
        self.assertNotIn("Secure", cookie)
        self.assertEqual(reply.headers["Cache-Control"], "no-store")
        self.assertEqual(self.client.get("/api/episodes").status, 200)
        self.assertIn("Loading your episodes", self.client.get("/").text())

    def test_cookie_is_secure_when_the_tunnel_says_https(self):
        reply = self.client.form("/signin", {"username": "owner", "password": PASSWORD}, headers={"X-Forwarded-Proto": "https", "Origin": f"https://127.0.0.1:{self.port}"})
        self.assertIn("Secure", reply.headers["Set-Cookie"])

    def test_an_ipv6_address_in_the_host_header_signs_in(self):
        host = f"[::1]:{self.port}"
        reply = self.client.form("/signin", {"username": "owner", "password": PASSWORD}, headers={"Host": host, "Origin": f"http://{host}"}, same_origin=False)
        self.assertEqual(reply.status, 303)

    def test_a_burst_of_parallel_guesses_is_still_limited_to_five(self):
        results = []

        def guess():
            results.append(self.new_client().form("/signin", {"username": "owner", "password": "wrong horse battery"}).status)

        threads = [threading.Thread(target=guess) for _ in range(14)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual(sorted(results), [401] * 5 + [429] * 9)

    def test_every_sign_in_gets_a_new_token(self):
        first, second = self.new_client(), self.new_client()
        first.sign_in()
        second.sign_in()
        self.assertNotEqual(first.cookie, second.cookie)

    def test_unsafe_return_paths_land_on_the_library(self):
        for bad in ("//evil.com", "https://evil.com", "/\\evil.com", ""):
            client = self.new_client()
            reply = client.form("/signin", {"username": "owner", "password": PASSWORD, "next": bad})
            self.assertEqual(reply.headers["Location"], "/", bad)

    def test_wrong_password_shows_the_page_and_no_session(self):
        reply = self.client.form("/signin", {"username": "owner", "password": "wrong horse battery", "next": "/?episode=abc"})
        self.assertEqual(reply.status, 401)
        self.assertIn('data-state="wrong"', reply.text())
        self.assertIn('value="/?episode=abc"', reply.text())
        self.assertEqual(reply.headers["Cache-Control"], "no-store")
        self.assertNotIn("Set-Cookie", reply.headers)
        self.assertEqual(self.client.get("/api/episodes").status, 401)

    def test_empty_and_spaces_only_are_wrong_without_counting(self):
        for _ in range(8):
            self.assertEqual(self.client.form("/signin", {"username": "owner", "password": "   "}).status, 401)
        self.assertEqual(self.client.form("/signin", {}).status, 401)
        self.client.sign_in()

    def test_five_wrong_tries_lock_that_address_only(self):
        for _ in range(5):
            self.assertEqual(self.client.form("/signin", {"username": "owner", "password": "wrong horse battery"}).status, 401)
        locked = self.client.form("/signin", {"username": "owner", "password": PASSWORD})
        self.assertEqual(locked.status, 429)
        self.assertEqual(locked.headers["Retry-After"], "900")
        self.assertIn('data-state="locked:15"', locked.text())
        self.assertNotIn("Set-Cookie", locked.headers)
        other = self.new_client()
        other.extra = {"CF-Connecting-IP": "203.0.113.9"}  # a different visitor, arriving through the tunnel
        other.sign_in()

    def test_sign_in_has_no_length_rule_8_and_12_plus_sign_in_and_odd_wrong_ones_count(self):
        from tests.auth_helpers import seed_account

        seed_account(self.auth_dir, "short", "a" * 8)
        for username, password in (("short", "a" * 8), ("owner", PASSWORD)):
            reply = self.client.form("/signin", {"username": username, "password": password})
            self.assertEqual(reply.status, 303, username)
        client = self.new_client()
        for wrong in ("a" * 7, "x" * 1025, "b" * 3, "c" * 1000, "d"):
            self.assertEqual(client.form("/signin", {"username": "owner", "password": wrong}).status, 401, wrong[:3])
        self.assertEqual(client.form("/signin", {"username": "owner", "password": PASSWORD}).status, 429)

    def test_nothing_is_signed_in_before_a_password_exists(self):
        self.stop_auth_server()
        self.set_password = False
        self.start_auth_server()
        self.assertIn('data-state="unset"', self.client.get("/").text())
        reply = self.client.form("/signin", {"username": "owner", "password": PASSWORD})
        self.assertEqual(reply.status, 503)
        self.assertIn('data-state="unset"', reply.text())
        self.assertEqual(self.client.get("/api/episodes").status, 401)
        self.assertFalse((self.auth_dir / "accounts.json").exists())

    def test_odd_sign_in_bodies_get_a_generic_refusal(self):
        big = self.client.form("/signin", {"username": "owner", "password": "x" * 5000})
        self.assertEqual(big.status, 413)
        for length in ("abc", "-5", "1e3"):
            reply = self.client.request("POST", "/signin", headers={"Content-Length": length}, raw=b"")
            self.assertEqual(reply.status, 400, length)
            self.assertEqual(reply.json(), {"error": "That request could not be read."})
            self.assertNotIn("invalid literal", reply.text())

    # ----- signing out -----

    def test_sign_out_ends_the_session_on_the_server(self):
        self.client.sign_in()
        old = self.client.cookie
        reply = self.client.request("POST", "/signout")
        self.assertEqual(reply.status, 204)
        self.assertIn("Max-Age=0", reply.headers["Set-Cookie"])
        self.assertIsNone(self.client.cookie)
        replay = self.new_client()
        replay.cookie = old
        self.assertEqual(replay.get("/api/episodes").status, 401)

    def test_a_password_change_signs_everyone_out_without_a_restart(self):
        self.client.sign_in()
        self.assertEqual(self.client.get("/api/episodes").status, 200)
        with self.assertRaises(auth.PasswordError):
            self.change_password("short")
        self.assertEqual(self.client.get("/api/episodes").status, 200)
        self.change_password("another long password")
        self.assertEqual(self.client.get("/api/episodes").status, 401)
        self.assertEqual(self.client.form("/signin", {"username": "owner", "password": PASSWORD}).status, 401)
        self.client.sign_in("another long password")
        self.assertEqual(self.client.get("/api/episodes").status, 200)

    def test_a_session_older_than_a_day_is_refreshed_in_the_cookie(self):
        self.client.sign_in()
        sessions = self.auth_dir / "sessions.json"
        text = sessions.read_text()
        import json
        from datetime import datetime, timedelta, timezone

        rows = json.loads(text)
        for row in rows.values():
            row["refreshed"] = (datetime.now(timezone.utc) - timedelta(days=2)).isoformat(timespec="seconds")
        sessions.write_text(json.dumps(rows))
        reply = self.client.get("/api/episodes")
        self.assertEqual(reply.status, 200)
        self.assertIn("Max-Age=2592000", reply.headers["Set-Cookie"])
        self.assertNotIn("Set-Cookie", self.client.get("/api/episodes").headers)

    # ----- cross-site requests -----

    def test_changes_need_to_come_from_this_site(self):
        self.client.sign_in()
        cases = [("POST", "/api/episodes", {"text": "x"}), ("PUT", EP, {"title": "x"}), ("DELETE", EP, None), ("POST", "/signout", None)]
        for method, path, body in cases:
            self.assertEqual(self.client.request(method, path, body=body, same_origin=False).status, 403, (method, path))
            self.assertEqual(self.client.request(method, path, body=body, headers={"Sec-Fetch-Site": "cross-site"}).status, 403)
            self.assertEqual(self.client.request(method, path, body=body, headers={"Sec-Fetch-Site": "same-site"}).status, 403)
            self.assertEqual(self.client.request(method, path, body=body, same_origin=False, headers={"Origin": "null"}).status, 403)
        # the check comes first, so even sign-in refuses and an anonymous caller sees the same answer
        self.assertEqual(self.new_client().request("POST", "/signin", same_origin=False).status, 403)
        self.assertEqual(self.client.get("/api/episodes", same_origin=False).status, 200)
        self.assertEqual(self.client.request("POST", "/api/episodes", body={"text": "x y z"}, same_origin=False, headers={"Origin": f"http://127.0.0.1:{self.port}"}).status, 201)
        self.assertEqual(self.client.get("/api/episodes").status, 200)  # still signed in: the refused sign-out did nothing

    # ----- cache headers -----

    def test_cache_headers(self):
        self.enter_scope()
        episode = store.new_id()
        store.save_meta(episode, {"id": episode, "status": "done", "title": "T"})
        store.save_script(episode, {"title": "T", "dek": "", "turns": [{"speaker": "host", "section": "Open", "text": "One two."}]})
        (store.episode_dir(episode) / "episode.mp3").write_bytes(b"x" * 100)
        self.client.sign_in()
        base = f"/api/episodes/{episode}"
        self.assertIn("private", self.client.get("/api/episodes").headers["Cache-Control"])
        self.assertIn("private", self.client.get(base).headers["Cache-Control"])
        self.assertIn("private", self.client.get(base + "/audio").headers["Cache-Control"])
        self.assertIn("private", self.client.get(base + "/cover").headers["Cache-Control"])
        self.assertIn("private", self.client.get(base + "/chapters.json").headers["Cache-Control"])
        self.assertIn("private", self.client.get("/").headers["Cache-Control"])
        self.assertEqual(self.client.get(base + "/nope").headers["Cache-Control"], "no-store")
        self.assertEqual(self.client.get("/static/fonts/schibsted-grotesk.woff2").headers["Cache-Control"], "max-age=31536000")
        self.assertEqual(self.client.get("/static/app.css").headers["Cache-Control"], "no-cache")
        for method in ("GET", "HEAD"):
            reply = self.client.request(method, base + "/audio", headers={"Range": "bytes=0-9"})
            self.assertEqual(reply.status, 206)
            self.assertEqual(len(reply.body), 10 if method == "GET" else 0)

    # ----- jobs keep running -----

    def test_a_running_job_finishes_after_sign_out_and_a_password_change(self):
        self.enter_scope()
        self.client.sign_in()
        view = self.client.call("POST", "/api/episodes", {"text": "One paragraph here.\n\nAnother paragraph there.", "title": "Essay"})
        release = threading.Event()
        script = {"title": "Essay", "dek": "", "words": 3, "mode": "solo", "job": "brief", "turns": [{"speaker": "host", "section": "Open", "text": "One two three."}]}

        def slow_write(*args, **kwargs):
            release.wait(10)
            return script, []

        with mock.patch("pdf_podcast.jobs.write_script", slow_write):
            self.client.call("POST", f"/api/episodes/{view['id']}/script", {"job": "brief"})
            self.client.request("POST", "/signout")
            self.change_password("another long password")
            release.set()
            deadline = time.time() + 10
            while time.time() < deadline and store.load_meta(view["id"]).get("status") != "script_ready":
                time.sleep(0.05)
        self.assertEqual(store.load_meta(view["id"]).get("status"), "script_ready")
        self.assertEqual(store.load_script(view["id"])["title"], "Essay")


class LogTests(ServerCase, unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="readout-test-"))
        os.environ["PDF_PODCAST_HOME"] = str(self.tmp)
        self.start_auth_server(handler=Handler)
        self.addCleanup(self.stop_auth_server)
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.addCleanup(os.environ.pop, "PDF_PODCAST_HOME", None)

    def test_logs_never_hold_the_feed_secret_cookie_or_password(self):
        captured = io.StringIO()
        with mock.patch("sys.stderr", captured):
            self.client.get("/feed//SECRETVALUE123/podcast.xml")
            self.client.get("/feed/SECRETVALUE123/podcast.xml")
            self.client.get("/feed/SECRETVALUE123/episodes/abc/audio?x=1")
            self.client.form("/signin", {"username": "owner", "password": PASSWORD})
            self.client.get("/api/episodes")
            self.client.get("/nope")
        log = captured.getvalue()
        self.assertIn("/feed/***", log)
        for secret in ("SECRETVALUE123", PASSWORD.replace(" ", "+"), PASSWORD, self.client.cookie):
            self.assertNotIn(secret, log)


if __name__ == "__main__":
    unittest.main()

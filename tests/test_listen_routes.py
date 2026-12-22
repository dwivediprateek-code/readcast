"""POST /s/<token>/listen: the one open write route (spec 006, AC-006.3 and AC-006.4's input checks)."""

import io
import json
import os
import shutil
import socket
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from pdf_podcast import listens, store, takes
from pdf_podcast.accounts import Accounts
from pdf_podcast.server import Handler
from tests.auth_helpers import FAST, ServerCase, seed_account
from tests.recorded_fixture import make_recorded

PLAY = "A" * 22
GOOD = {"take": "abcdef012345", "play": PLAY, "listened": 20, "heard": 20}


class LogHandler(Handler):
    lines: list[str] = []

    def log_message(self, fmt, *args):
        buf = io.StringIO()
        with mock.patch("sys.stderr", buf):
            super().log_message(fmt, *args)
        LogHandler.lines.append(buf.getvalue())


class ListenCase(ServerCase, unittest.TestCase):
    handler = None

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="readout-test-"))
        os.environ["PDF_PODCAST_HOME"] = str(self.tmp)
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.addCleanup(os.environ.pop, "PDF_PODCAST_HOME", None)
        self.start_auth_server(**({"handler": self.handler} if self.handler else {}))
        self.addCleanup(self.stop_auth_server)
        self.sam = seed_account(self.auth_dir, "sam")
        self.owner = self.client
        self.owner.sign_in()
        self.member = self.new_client()
        self.member.sign_in(username="sam")
        self.stranger = self.new_client()
        self.episode = make_recorded(self.sam["id"], title="Sam Tea", real=False)
        self.token = self.member.request("POST", f"/api/episodes/{self.episode}/share").json()["url"].rsplit("/s/", 1)[1]
        with store.account_scope(self.sam["id"]):  # a finished recording: its take.json names the take and its length
            (store.episode_dir(self.episode) / "take.json").write_text(json.dumps({**takes.take_from_meta(store.load_meta(self.episode)), "id": GOOD["take"], "duration": 600}))
        self.wrong = self.stranger.get("/s/" + "x" * 32)

    def send(self, body=None, token=None, client=None, **kw):
        return (client or self.stranger).request("POST", f"/s/{token or self.token}/listen", body=body if body is not None else GOOD, **kw)

    def figures(self):
        return listens.figures(self.auth_dir, self.token)

    def raw(self, head: bytes, body: bytes = b"") -> bytes:
        with socket.create_connection(("127.0.0.1", self.port), timeout=10) as sock:
            sock.sendall(f"POST /s/{self.token}/listen HTTP/1.1\r\nHost: 127.0.0.1:{self.port}\r\nSec-Fetch-Site: same-origin\r\nConnection: close\r\n".encode() + head + b"\r\n" + body)
            data = b""
            while chunk := sock.recv(4096):
                data += chunk
        return data


class StatusTests(ListenCase):
    def test_a_good_report_is_204_with_no_body_and_is_counted(self):
        reply = self.send()
        self.assertEqual((reply.status, reply.body), (204, b""))
        self.assertEqual(self.figures()["plays"], 1)

    def test_a_report_that_changes_nothing_is_still_204(self):
        self.send()
        self.assertEqual(self.send().status, 204)
        self.assertEqual(self.send({**GOOD, "take": "0" * 12}).status, 204)  # not the current take
        self.assertEqual(self.send({**GOOD, "play": "B" * 22, "listened": 1}).status, 204)  # under the threshold
        self.assertEqual(self.figures()["plays"], 1)

    def test_a_report_for_another_take_is_ignored(self):
        self.assertEqual(self.send({**GOOD, "take": "0" * 12}).status, 204)
        self.assertEqual(self.figures()["plays"], 0)

    def test_the_wrong_stopped_or_malformed_token_gets_the_gone_page(self):
        self.assertEqual(self.wrong.status, 404)
        for token in ("x" * 32, "bad", "x" * 33, self.token[:-1], self.token.upper()):
            reply = self.send(token=token)
            self.assertEqual(reply.status, 404, token)
            self.assertEqual(reply.body, self.wrong.body, token)
        self.member.request("DELETE", f"/api/episodes/{self.episode}/share")
        reply = self.send()
        self.assertEqual((reply.status, reply.body), (404, self.wrong.body))
        self.assertFalse((self.auth_dir / listens.FOLDER).exists())

    def test_a_disabled_account_gets_the_gone_page_and_enabling_brings_the_stats_back(self):
        self.send()
        Accounts(self.auth_dir, n=FAST).set_active("sam", False)
        reply = self.send({**GOOD, "play": "B" * 22})
        self.assertEqual((reply.status, reply.body), (404, self.wrong.body))
        Accounts(self.auth_dir, n=FAST).set_active("sam", True)
        self.assertEqual(self.figures()["plays"], 1)

    def test_an_episode_without_a_recording_is_gone(self):
        with store.account_scope(self.sam["id"]):
            (store.episode_dir(self.episode) / "episode.mp3").unlink()
        reply = self.send()
        self.assertEqual((reply.status, reply.body), (404, self.wrong.body))

    def test_bad_bodies_get_400_with_one_line_and_store_nothing(self):
        bad = [
            b"", b"not json", b"[]", b"null", b'"x"', b"{}", b"\xff\xfe",
            json.dumps({**GOOD, "extra": 1}).encode(),
            json.dumps({k: v for k, v in GOOD.items() if k != "heard"}).encode(),
            json.dumps({**GOOD, "take": "ABCDEF012345"}).encode(),
            json.dumps({**GOOD, "take": "abc"}).encode(),
            json.dumps({**GOOD, "take": 5}).encode(),
            json.dumps({**GOOD, "play": "A" * 21}).encode(),
            json.dumps({**GOOD, "play": "A" * 23}).encode(),
            json.dumps({**GOOD, "play": "A" * 21 + "!"}).encode(),
            json.dumps({**GOOD, "listened": -1}).encode(),
            json.dumps({**GOOD, "heard": -0.1}).encode(),
            json.dumps({**GOOD, "listened": "20"}).encode(),
            json.dumps({**GOOD, "listened": True}).encode(),
            json.dumps({**GOOD, "heard": None}).encode(),
            json.dumps({**GOOD, "listened": 1e7 + 1}).encode(),
            json.dumps({**GOOD, "listened": 10**400}).encode(),
            b'{"take":"abcdef012345","play":"' + PLAY.encode() + b'","listened":NaN,"heard":1}',
            b'{"take":"abcdef012345","play":"' + PLAY.encode() + b'","listened":Infinity,"heard":1}',
            b"[" * 900,
        ]
        for body in bad:
            reply = self.stranger.request("POST", f"/s/{self.token}/listen", raw=body)
            self.assertEqual(reply.status, 400, body[:60])
            self.assertRegex(reply.json()["error"], r"^[^\n]+\.$")
        self.assertEqual(self.figures()["plays"], 0)

    def test_the_edges_of_a_good_body_are_accepted(self):
        for listened, heard in ((0, 0), (20.5, 3), (1e7, 1e7)):
            self.assertEqual(self.send({**GOOD, "listened": listened, "heard": heard}).status, 204, (listened, heard))

    def test_a_body_over_one_kilobyte_is_413(self):
        reply = self.stranger.request("POST", f"/s/{self.token}/listen", raw=b"x" * 1025)
        self.assertEqual(reply.status, 413)
        self.assertEqual(self.stranger.request("POST", f"/s/{self.token}/listen", raw=json.dumps(GOOD).encode() + b" " * 900).status, 204)

    def test_a_missing_or_odd_length_is_400_and_the_connection_closes(self):
        for head in (b"", b"Content-Length: abc\r\n", b"Content-Length: -1\r\n", b"Content-Length: 1e2\r\n", b"Transfer-Encoding: chunked\r\nContent-Length: 5\r\n"):
            answer = self.raw(head, b"hello")
            self.assertTrue(answer.startswith(b"HTTP/1.0 400") or answer.startswith(b"HTTP/1.1 400"), (head, answer[:40]))
        self.assertTrue(self.raw(b"Content-Length: 99999\r\n").split(b" ", 2)[1] == b"413")

    def test_get_and_head_are_the_gone_page(self):
        for method in ("GET", "HEAD"):
            reply = self.stranger.request(method, f"/s/{self.token}/listen")
            self.assertEqual(reply.status, 404)
            self.assertEqual(reply.body, self.wrong.body if method == "GET" else b"")

    def test_other_methods_on_the_listen_path_are_405_allow_post(self):
        for method in ("PUT", "DELETE", "PATCH", "OPTIONS"):
            reply = self.stranger.request(method, f"/s/{self.token}/listen")
            self.assertEqual((reply.status, reply.headers["Allow"]), (405, "POST"), method)

    def test_post_anywhere_else_under_s_is_still_405_allow_get_head(self):
        for path in ("/s", "/s/", f"/s/{self.token}", f"/s/{self.token}/audio", f"/s/{self.token}/transcript", f"/s/{self.token}/listen/", f"/s/{self.token}/listen/x", f"/s/{self.token}/Listen", "/s/x/nope"):
            reply = self.stranger.request("POST", path, body=GOOD)
            self.assertEqual((reply.status, reply.headers["Allow"]), (405, "GET, HEAD"), path)

    def test_a_cross_site_request_is_403(self):
        reply = self.send(headers={"Sec-Fetch-Site": "cross-site"}, same_origin=False)
        self.assertEqual(reply.status, 403)
        self.assertEqual(self.send(headers={"Origin": "https://evil.example"}, same_origin=False).status, 403)
        self.assertEqual(self.figures()["plays"], 0)

    def test_a_matching_origin_is_enough(self):
        reply = self.send(headers={"Origin": f"http://127.0.0.1:{self.port}"}, same_origin=False)
        self.assertEqual(reply.status, 204)


class BehaviourTests(ListenCase):
    def test_no_set_cookie_and_the_cookie_is_ignored(self):
        for client in (self.stranger, self.member, self.owner):
            reply = self.send(client=client)
            self.assertEqual(reply.status, 204)
            self.assertIsNone(reply.headers.get("Set-Cookie"))
        self.assertEqual(self.send(headers={"Cookie": "readcast_session=garbage"}).status, 204)
        self.assertEqual(self.figures()["plays"], 1)

    def test_share_headers_are_on_every_answer(self):
        for reply in (self.send(), self.send(raw=b"x"), self.send(token="x" * 32), self.stranger.request("PUT", f"/s/{self.token}/listen")):
            self.assertEqual(reply.headers["Cache-Control"], "no-store", reply.status)
            self.assertEqual(reply.headers["X-Robots-Tag"], "noindex")
            self.assertEqual(reply.headers["Referrer-Policy"], "no-referrer")

    def test_an_episode_without_take_json_counts_against_its_stamp_id(self):
        with store.account_scope(self.sam["id"]):
            (store.episode_dir(self.episode) / "take.json").unlink()
        take = self.stranger.get(f"/s/{self.token}/transcript").json()["take"]
        self.assertEqual(self.send({**GOOD, "take": "0" * 12}).status, 204)
        self.assertEqual(self.figures()["plays"], 0)
        self.assertEqual(self.send({**GOOD, "take": take}).status, 204)
        self.assertEqual(self.figures()["plays"], 1)

    def test_a_re_recording_keeps_the_stats_and_measures_against_the_new_take(self):
        self.send()
        with store.account_scope(self.sam["id"]):
            (store.episode_dir(self.episode) / "take.json").write_text(json.dumps({**takes.take_from_meta(store.load_meta(self.episode)), "id": "111111111111", "duration": 600}))
        self.assertEqual(self.send().status, 204)  # the old take now: ignored
        self.assertEqual(self.send({**GOOD, "take": "111111111111", "play": "B" * 22}).status, 204)
        self.assertEqual(self.figures()["plays"], 2)

    def test_the_length_comes_from_take_json_not_from_the_page(self):
        self.send({**GOOD, "listened": 600, "heard": 600})
        self.assertEqual(self.figures()["finished"], 0)  # heard is capped by what was listened

    def test_writes_never_take_the_episode_lock(self):
        def boom(*args, **kw):
            raise AssertionError("the episode lock was taken")

        with mock.patch("pdf_podcast.takes.episode_lock", boom), mock.patch("pdf_podcast.store.episode_lock", boom):
            self.assertEqual(self.send().status, 204)
            self.assertEqual(self.send({**GOOD, "listened": 30, "heard": 30}).status, 204)
        self.assertEqual(self.figures()["plays"], 1)

    def test_a_damaged_stats_file_gets_204_and_stays_as_it_is(self):
        path = listens.path_for(self.auth_dir, self.token)
        path.parent.mkdir(mode=0o700)
        path.write_bytes(b"{broken")
        self.assertEqual(self.send().status, 204)
        self.assertEqual(path.read_bytes(), b"{broken")
        self.assertEqual(self.stranger.get(f"/s/{self.token}").status, 200)  # the link itself plays on

    def test_the_stats_survive_a_restart_of_the_stats_reader(self):
        self.send()
        self.assertEqual(listens.load(self.auth_dir, self.token)["plays"], 1)


class LogTests(ListenCase):
    handler = LogHandler

    def test_the_log_masks_the_token_and_never_shows_a_body(self):
        LogHandler.lines.clear()
        secret_play = "SecretPlayIdentifier12"
        self.send({**GOOD, "play": secret_play})
        self.send(raw=b'{"take": "bad-take-body-text"}')
        text = "".join(LogHandler.lines)
        self.assertIn("/s/***", text)
        for leaked in (self.token, secret_play, "bad-take-body-text", GOOD["take"]):
            self.assertNotIn(leaked, text)


if __name__ == "__main__":
    unittest.main()

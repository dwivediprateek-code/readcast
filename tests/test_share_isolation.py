"""A share link reaches exactly one episode. Every path trick, other episode and other account gets the same 404 page."""

import os
import shutil
import tempfile
import unittest
from pathlib import Path

from tests.auth_helpers import ServerCase, seed_account
from tests.recorded_fixture import make_recorded

ROUTES = ("", "/audio", "/cover", "/transcript")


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
        self.stranger = self.new_client()
        self.shared = make_recorded(self.account["id"], title="Shared one", real=False)
        self.private = make_recorded(self.account["id"], title="Private one", real=False)
        self.other_shared = make_recorded(self.account["id"], title="Another shared one", real=False)
        self.theirs = make_recorded(self.sam["id"], title="Sam's", real=False)
        self.token = self.make_link(self.owner, self.shared)
        self.other_token = self.make_link(self.owner, self.other_shared)
        self.their_token = self.make_link(self.member, self.theirs)
        self.wrong = self.stranger.get("/s/" + "x" * 32)
        self.assertEqual(self.wrong.status, 404)

    def make_link(self, client, episode):
        return client.request("POST", f"/api/episodes/{episode}/share").json()["url"].rsplit("/s/", 1)[1]

    def assert_gone(self, path, method="GET"):
        reply = self.stranger.request(method, path)
        self.assertEqual(reply.status, 404, path)
        if method != "HEAD":
            self.assertEqual(reply.body, self.wrong.body, path)
        self.assertEqual(reply.headers["Content-Type"], self.wrong.headers["Content-Type"], path)

    def test_the_404_page_is_the_same_for_every_kind_of_failure(self):
        self.assertIn(b"This link doesn&#x27;t work any more. Ask the person who sent it for a new one.", self.wrong.body)
        for what in ("x" * 32, "x" * 31, "x" * 33, "", "..", "%2e%2e", self.token[:-1], self.token.upper(), "a;b", "%41" * 11):
            for route in ROUTES:
                self.assert_gone(f"/s/{what}{route}")

    def test_the_share_routes_with_no_token_or_extra_segments(self):
        for path in ("/s", "/s/", f"/s//{self.token}", f"/s/{self.token}/", f"/s/{self.token}//", f"/s/{self.token}/audio/", f"/s/{self.token}/nope", f"/s/{self.token}/transcript/x", f"/s/{self.token}/../{self.other_token}", f"/s/{self.token}/%2e%2e/{self.other_token}", f"/s/{self.token}%2f", f"/s/{self.token};x=1", f"/s/{self.token}/audio;x=1", f"/s/%2e%2e/s/{self.token}", f"/s/./{self.token}", f"/s/{self.token}/./audio"):
            self.assert_gone(path)

    def test_an_episode_id_anywhere_is_refused(self):
        for episode in (self.shared, self.private, self.other_shared, self.theirs):
            for route in ROUTES:
                self.assert_gone(f"/s/{episode}{route}")  # in place of the token
                self.assert_gone(f"/s/{self.token}{route}/{episode}")  # as a segment
                self.assert_gone(f"/s/{self.token}/{episode}{route}")
                self.assert_gone(f"/s/{self.token}{route}?episode={episode}")  # in the query
                self.assert_gone(f"/s/{self.token}{route}?id={episode}&x=1")
            self.assert_gone(f"/s/{self.token}/audio?take={episode}")

    def test_a_token_reaches_only_its_own_episode(self):
        seen = {}
        for name, token, owner_of in (("a", self.token, self.shared), ("b", self.other_token, self.other_shared), ("c", self.their_token, self.theirs)):
            reply = self.stranger.get(f"/s/{token}/transcript").json()
            seen[name] = reply["title"]
        self.assertEqual(seen, {"a": "Shared one", "b": "Another shared one", "c": "Sam's"})
        for title in ("Private one",):
            for token in (self.token, self.other_token, self.their_token):
                self.assertNotIn(title.encode(), self.stranger.get(f"/s/{token}").body)
                self.assertNotIn(title.encode(), self.stranger.get(f"/s/{token}/transcript").body)

    def test_a_private_episode_of_the_same_person_has_no_address_at_all(self):
        self.assertEqual(self.owner.get(f"/api/episodes/{self.private}/share").json(), {"shared": False})
        for route in ROUTES:
            self.assert_gone(f"/s/{self.private}{route}")

    def test_other_methods_are_refused_before_anything_is_looked_up(self):
        for route in ROUTES + ("/nope",):
            for token in (self.token, "x" * 32):
                for method in ("POST", "PUT", "DELETE", "PATCH", "OPTIONS"):
                    same = self.stranger.request(method, f"/s/{token}{route}", same_origin=True)
                    self.assertEqual(same.status, 405, (method, route))
                    self.assertEqual(same.headers["Allow"], "GET, HEAD")
                    cross = self.stranger.request(method, f"/s/{token}{route}", headers={"Sec-Fetch-Site": "cross-site"}, same_origin=False)
                    self.assertEqual(cross.status, 403, (method, route))

    def test_a_listening_report_follows_the_same_gone_rules_as_a_read(self):
        body = {"take": "abcdef012345", "play": "A" * 22, "listened": 20, "heard": 20}
        for path in (f"/s/{self.shared}/listen", f"/s/{self.token}/listen?x={self.private}", f"/s/{self.token}/listen;x=1", f"/s/{self.token}/../{self.other_token}/listen", f"/s/{self.token}//listen", f"/s/{self.token.upper()}/listen"):
            reply = self.stranger.request("POST", path, body=body)
            self.assertIn(reply.status, (404, 405), path)
            if reply.status == 404:
                self.assertEqual(reply.body, self.wrong.body, path)
        for path in (f"/s/{self.shared}/listen", f"/s/{self.token}/listen?x={self.private}", f"/s/{self.token.upper()}/listen"):
            self.assertEqual(self.stranger.request("POST", path, body=body).status, 404, path)

    def test_a_signed_in_person_sees_the_same_404_for_what_is_not_theirs(self):
        for client in (self.owner, self.member):
            reply = client.get("/s/" + "y" * 32 + "/transcript")
            self.assertEqual(reply.status, 404)
            self.assertEqual(reply.body, self.wrong.body)

    def test_stopped_and_disabled_account_tokens_look_exactly_like_wrong_ones(self):
        self.owner.request("DELETE", f"/api/episodes/{self.shared}/share")
        self.httpd.auth.accounts.set_active("sam", False)
        for token in (self.token, self.their_token):
            for route in ROUTES:
                self.assert_gone(f"/s/{token}{route}")
        self.assertEqual(self.stranger.get(f"/s/{self.other_token}/transcript").status, 200)


if __name__ == "__main__":
    unittest.main()

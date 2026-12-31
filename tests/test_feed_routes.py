"""The private podcast feed: reachable only through the secret link, by podcast apps that can't sign in."""

import os
import re
import shutil
import tempfile
import unittest
from pathlib import Path

from pdf_podcast import auth, store
from pdf_podcast.accounts import Accounts
from tests.auth_helpers import FAST, ServerCase, seed_account


class FeedTests(ServerCase, unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="readout-test-"))
        os.environ["PDF_PODCAST_HOME"] = str(self.tmp)
        self.addCleanup(self.cleanup)
        self.start_auth_server()
        self.enter_scope()
        self.published = self.episode("Heard", audio=True)
        self.unfinished = self.episode("Not recorded", audio=False)
        self.client.sign_in()
        self.link = self.client.call("GET", "/api/feed")["path"]
        self.secret = self.link.split("/")[2]
        self.anon = self.new_client()

    def cleanup(self):
        self.stop_auth_server()
        os.environ.pop("PDF_PODCAST_HOME", None)
        shutil.rmtree(self.tmp, ignore_errors=True)

    def episode(self, title, audio):
        episode = store.new_id()
        store.save_meta(episode, {"id": episode, "status": "done" if audio else "script_ready", "title": title, "created": "2026-01-01T00:00:00+00:00"})
        store.save_script(episode, {"title": title, "dek": "A dek", "turns": [{"speaker": "host", "section": "Open", "text": "One two."}]})
        if audio:
            (store.episode_dir(episode) / "episode.mp3").write_bytes(bytes(range(256)) * 4)
        return episode

    def test_the_link_comes_from_the_signed_in_app(self):
        self.assertRegex(self.link, r"^/feed/[A-Za-z0-9_-]{40,}/podcast\.xml$")
        self.assertEqual(self.anon.get("/api/feed").status, 401)
        self.assertEqual(self.anon.request("POST", "/api/feed/reset").status, 401)

    def test_a_damaged_script_keeps_the_rest_of_the_feed(self):
        """BUG-027: a recorded episode whose script.json is damaged keeps its shelf title, and the feed still answers."""
        store.save_recorded(self.published, store.load_script(self.published))
        (store.episode_dir(self.published) / "script.json").write_text('{"title": "Cut sh')
        self.episode("Also heard", audio=True)
        reply = self.anon.get(self.link)
        self.assertEqual(reply.status, 200)
        xml = reply.text()
        self.assertEqual(xml.count("<item>"), 2)
        self.assertIn("<title>Heard</title>", xml)
        self.assertIn("Also heard", xml)

    def test_wrong_or_missing_secret_and_the_old_address_are_404(self):
        for path in ("/podcast.xml", "/feed", "/feed/", f"/feed/{self.secret}", f"/feed/{self.secret}/", "/feed/wrong/podcast.xml", "/feed//podcast.xml",
                     f"/feed/{self.secret}x/podcast.xml", f"/feed/{self.secret[:-1]}/podcast.xml", f"/feed/{self.secret}/nope", f"/feed/{self.secret}/episodes/{self.published}",
                     f"/feed/{self.secret}/episodes/{self.published}/words", f"/feed/{self.secret}/episodes/../x/audio", f"/feed/{self.secret}/episodes/zz/audio"):
            for client in (self.anon, self.client):
                for method in ("GET", "HEAD"):
                    reply = client.request(method, path)
                    self.assertEqual(reply.status, 404, (method, path))
                    self.assertEqual(reply.headers["Cache-Control"], "no-store")
                    self.assertNotIn(self.secret, reply.text())

    def test_the_feed_answers_without_signing_in(self):
        reply = self.anon.get(self.link)
        self.assertEqual(reply.status, 200)
        self.assertIn("application/rss+xml", reply.headers["Content-Type"])
        self.assertEqual(reply.headers["Cache-Control"], "private")
        xml = reply.text()
        origin = f"http://127.0.0.1:{self.port}"
        self.assertIn(f"<link>{origin}/</link>", xml)
        self.assertEqual(xml.count("<item>"), 1)
        self.assertIn("Heard", xml)
        self.assertNotIn("Not recorded", xml)
        links = re.findall(r'(?:url|href)="([^"]+)"', xml)
        self.assertEqual(len(links), 3)
        for link in links:
            self.assertTrue(link.startswith(f"{origin}/feed/{self.secret}/episodes/{self.published}/"), link)
            path = link[len(origin):]
            self.assertEqual(self.anon.get(path).status, 200, path)
            head = self.anon.request("HEAD", path)
            self.assertEqual((head.status, head.body), (200, b""), path)
            self.assertIn("private", head.headers["Cache-Control"])
        self.assertNotIn(self.secret, f"<link>{origin}/</link>")
        head = self.anon.request("HEAD", self.link)
        self.assertEqual((head.status, head.body), (200, b""))
        self.assertGreater(int(head.headers["Content-Length"]), 100)

    def test_audio_streams_with_ranges(self):
        path = f"/feed/{self.secret}/episodes/{self.published}/audio"
        whole = self.anon.get(path)
        self.assertEqual((whole.status, len(whole.body), whole.headers["Accept-Ranges"]), (200, 1024, "bytes"))
        part = self.anon.get(path, headers={"Range": "bytes=10-19"})
        self.assertEqual((part.status, part.body, part.headers["Content-Range"]), (206, bytes(range(10, 20)), "bytes 10-19/1024"))
        head = self.anon.request("HEAD", path, headers={"Range": "bytes=10-19"})
        self.assertEqual((head.status, head.body, head.headers["Content-Length"]), (206, b"", "10"))

    def test_an_episode_without_audio_is_not_reachable_through_the_feed(self):
        for kind in ("audio", "cover", "chapters.json"):
            self.assertEqual(self.anon.get(f"/feed/{self.secret}/episodes/{self.unfinished}/{kind}").status, 404)

    def test_links_follow_the_address_the_tunnel_used(self):
        xml = self.anon.get(self.link, headers={"X-Forwarded-Proto": "https", "Host": "readcast.example.com"}).text()
        self.assertIn(f'url="https://readcast.example.com/feed/{self.secret}/episodes/{self.published}/audio"', xml)

    def test_reset_kills_the_old_link_and_every_old_episode_link(self):
        old_audio = f"/feed/{self.secret}/episodes/{self.published}/audio"
        self.assertEqual(self.anon.get(old_audio).status, 200)
        new = self.client.call("POST", "/api/feed/reset")["path"]
        self.assertNotEqual(new, self.link)
        self.assertEqual(self.client.call("GET", "/api/feed")["path"], new)
        self.assertEqual(self.anon.get(self.link).status, 404)
        self.assertEqual(self.anon.get(old_audio).status, 404)
        self.assertEqual(self.anon.get(new).status, 200)
        self.assertNotIn(self.secret, self.anon.get(new).text())

    def test_reset_needs_to_come_from_this_site(self):
        self.assertEqual(self.client.request("POST", "/api/feed/reset", same_origin=False).status, 403)
        self.assertEqual(self.client.call("GET", "/api/feed")["path"], self.link)

    def test_a_password_change_keeps_the_feed_link(self):
        self.change_password("another long password")
        self.assertEqual(self.anon.get(self.link).status, 200)
        self.client.sign_in("another long password")
        self.assertEqual(self.client.call("GET", "/api/feed")["path"], self.link)


class PerAccountFeedTests(ServerCase, unittest.TestCase):
    """Every account has its own feed link, and a link reaches only that account's episodes."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="readout-test-"))
        os.environ["PDF_PODCAST_HOME"] = str(self.tmp)
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.addCleanup(os.environ.pop, "PDF_PODCAST_HOME", None)
        self.start_auth_server()
        self.addCleanup(self.stop_auth_server)
        self.sam = seed_account(self.auth_dir, "sam")
        self.owner_heard = self.episode(self.account, "Owner heard")
        self.sam_heard = self.episode(self.sam, "Sam heard")
        self.owner = self.client
        self.owner.sign_in()
        self.member = self.new_client()
        self.member.sign_in(username="sam")
        self.anon = self.new_client()
        self.owner_link = self.owner.call("GET", "/api/feed")["path"]
        self.sam_link = self.member.call("GET", "/api/feed")["path"]

    def episode(self, account, title):
        with self.in_scope(account):
            episode = store.new_id()
            store.new_episode_dir(episode)
            store.save_meta(episode, {"id": episode, "status": "done", "title": title, "created": "2026-01-01T00:00:00+00:00"})
            store.save_script(episode, {"title": title, "dek": "", "turns": [{"speaker": "host", "section": "Open", "text": "One two."}]})
            (store.episode_dir(episode) / "episode.mp3").write_bytes(bytes(range(256)) * 4)
        return episode

    def secret(self, link):
        return link.split("/")[2]

    def test_each_person_gets_a_different_link_listing_only_their_own(self):
        self.assertNotEqual(self.owner_link, self.sam_link)
        owner_xml, sam_xml = self.anon.get(self.owner_link).text(), self.anon.get(self.sam_link).text()
        self.assertIn("Owner heard", owner_xml)
        self.assertNotIn("Sam heard", owner_xml)
        self.assertIn("Sam heard", sam_xml)
        self.assertNotIn("Owner heard", sam_xml)

    def test_the_owners_link_is_the_one_the_account_was_created_with(self):
        self.assertEqual(self.secret(self.owner_link), self.account["feed"])

    def test_another_persons_episode_through_your_secret_is_404(self):
        mine, theirs = self.secret(self.owner_link), self.secret(self.sam_link)
        self.assertEqual(self.anon.get(f"/feed/{mine}/episodes/{self.owner_heard}/audio").status, 200)
        for kind in ("audio", "cover", "chapters.json"):
            for secret, foreign in ((mine, self.sam_heard), (theirs, self.owner_heard)):
                reply = self.anon.get(f"/feed/{secret}/episodes/{foreign}/{kind}")
                self.assertEqual(reply.status, 404, (kind, secret == mine))
                self.assertEqual(reply.headers["Cache-Control"], "no-store")

    def test_a_disabled_persons_feed_is_404_and_comes_back_unchanged_when_enabled(self):
        Accounts(self.auth_dir, n=FAST).set_active("sam", False)
        for path in (self.sam_link, f"/feed/{self.secret(self.sam_link)}/episodes/{self.sam_heard}/audio"):
            reply = self.anon.get(path)
            self.assertEqual(reply.status, 404, path)
            self.assertEqual(reply.headers["Cache-Control"], "no-store")
        self.assertEqual(self.anon.get(self.owner_link).status, 200)
        Accounts(self.auth_dir, n=FAST).set_active("sam", True)
        self.assertEqual(self.anon.get(self.sam_link).status, 200)

    def test_a_removed_persons_feed_is_404(self):
        Accounts(self.auth_dir, n=FAST).remove("sam")
        self.assertEqual(self.anon.get(self.sam_link).status, 404)
        self.assertEqual(self.anon.get(self.owner_link).status, 200)

    def test_resetting_changes_only_your_own_link(self):
        new = self.member.call("POST", "/api/feed/reset")["path"]
        self.assertNotEqual(new, self.sam_link)
        self.assertEqual(self.anon.get(self.sam_link).status, 404)
        self.assertEqual(self.anon.get(new).status, 200)
        self.assertEqual(self.anon.get(self.owner_link).status, 200)
        self.assertEqual(self.owner.call("GET", "/api/feed")["path"], self.owner_link)
        self.assertEqual(self.member.call("GET", "/api/feed")["path"], new)

    def test_the_feed_never_creates_a_folder(self):
        newcomer = seed_account(self.auth_dir, "kim")
        client = self.new_client()
        client.sign_in(username="kim")
        link = client.call("GET", "/api/feed")["path"]
        reply = self.anon.get(link)
        self.assertEqual(reply.status, 200)
        self.assertNotIn("<item>", reply.text())
        self.assertFalse(store.account_root(newcomer["id"]).exists())


class FeedBeforeAPasswordTests(ServerCase, unittest.TestCase):
    set_password = False

    def test_a_probe_creates_nothing_and_finds_nothing(self):
        self.start_auth_server()
        self.addCleanup(self.stop_auth_server)
        for path in ("/podcast.xml", "/feed/x/podcast.xml", "/feed/x/episodes/y/audio"):
            self.assertEqual(self.client.get(path).status, 404)
        self.assertFalse((self.auth_dir / "accounts.json").exists())


if __name__ == "__main__":
    unittest.main()

"""Sharing (003) hardening: odd titles in the public page and its audio, and an episode that vanishes mid-request."""

import unittest
from unittest import mock

from tests import test_share_routes as base
from tests.recorded_fixture import make_recorded


class HardeningTests(base.ShareCase):
    def test_audio_streams_for_a_title_in_another_alphabet(self):
        odd = make_recorded(self.account["id"], title="日本語 Tea Ωμέγα", real=False)
        path = self.link(episode=odd)
        reply = self.stranger.get(path + "/audio")
        self.assertEqual(reply.status, 200)
        self.assertIn("inline", reply.headers["Content-Disposition"])
        reply.headers["Content-Disposition"].encode("latin-1")  # a header has to be plain enough to send

    def test_a_title_that_looks_like_a_placeholder_stays_text(self):
        odd = make_recorded(self.account["id"], title="{{BASE}} {{IMAGE}} Tea", real=False)
        path = self.link(episode=odd)
        text = self.stranger.get(path).text()
        self.assertIn('<meta property="og:title" content="{{BASE}} {{IMAGE}} Tea">', text)
        self.assertIn("<title>{{BASE}} {{IMAGE}} Tea</title>", text)
        self.assertIn(f'<meta name="share-base" content="{path}">', text)

    def test_an_episode_that_vanishes_while_its_audio_opens_gets_the_gone_page(self):
        path = self.link()
        with mock.patch("pdf_podcast.takes.open_audio", return_value=None):
            reply = self.stranger.get(path + "/audio")
        self.assertEqual(reply.status, 404)
        self.assertIn("text/html", reply.headers["Content-Type"])
        self.assertIn("Link not working", reply.text())


if __name__ == "__main__":
    unittest.main()

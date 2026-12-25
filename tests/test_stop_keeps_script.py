"""Stop pressed while the model is answering keeps the old script (BUG-021)."""

import json
import os
import tempfile
import unittest
from unittest import mock

from tests.scope import enter_account

from pdf_podcast import jobs, jobs_more, store

OLD = {"title": "Old", "dek": "", "mode": "solo", "job": "deep", "minutes": 5, "words": 6, "turns": [
    {"speaker": "host", "section": "Open", "text": "One two three."}, {"speaker": "host", "section": "Close", "text": "Four five six."}]}


class StopKeepsScript(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        env = mock.patch.dict(os.environ, {"PDF_PODCAST_HOME": tmp.name})
        env.start()
        self.addCleanup(env.stop)
        enter_account(self)
        gone = mock.patch("pdf_podcast.jobs._account_is_gone", lambda: False)
        gone.start()
        self.addCleanup(gone.stop)
        self.id = store.new_id()
        store.new_episode_dir(self.id)
        store.save_meta(self.id, {"id": self.id, "title": "Old", "status": "scripting", "message": "Writing."})
        store.save_script(self.id, OLD)
        store.save_sources(self.id, [{"id": "s1", "title": "Memo", "text": "Words.", "included": True}])
        store.save_cards(self.id, [{"source_id": "s1", "claims": [{"text": "Tea."}]}])
        self.assertTrue(jobs.claim(self.id))
        self.addCleanup(jobs.release, self.id)
        self.addCleanup(jobs.clear_cancel, self.id)

    def stopped_while(self, answer):
        """What a model call looks like when the person presses Stop before it answers."""
        def call(*args, **kwargs):
            self.assertTrue(jobs.cancel(self.id))
            return answer
        return call

    def test_stop_while_the_script_is_being_written(self):
        new = {**OLD, "title": "New"}
        with mock.patch("pdf_podcast.jobs.write_script", self.stopped_while((new, [{"source_id": "s1", "claims": []}]))):
            jobs._run_script(self.id, "m", "deep", 5, "")
        self.assertEqual(store.load_script(self.id)["title"], "Old")
        self.assertEqual(store.list_script_versions(self.id), [])
        self.assertEqual(store.load_cards(self.id)[0]["claims"], [{"text": "Tea."}])
        meta = store.load_meta(self.id)
        self.assertEqual((meta["status"], meta["message"]), ("script_ready", "Stopped. The old script is untouched."))

    def test_stop_while_a_section_is_being_rewritten(self):
        raw = json.dumps({"turns": [{"speaker": "host", "section": "Open", "text": "Brand new."}]})
        with mock.patch("pdf_podcast.jobs_more.complete", self.stopped_while(raw)):
            jobs_more._run_section(self.id, "Open")
        self.assertEqual(store.load_script(self.id)["turns"], OLD["turns"])
        self.assertEqual(store.load_meta(self.id)["message"], "Stopped. The old script is untouched.")


if __name__ == "__main__":
    unittest.main()

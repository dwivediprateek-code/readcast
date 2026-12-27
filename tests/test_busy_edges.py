"""What the server does at the edges of a running job: restore (BUG-019)."""

import threading
import unittest

from pdf_podcast import jobs, store
from tests.test_script_saves import SaveCase, copy_of


class BusyEdges(SaveCase):
    def running(self, **meta):
        store.update_meta(self.eid, **meta)
        self.assertTrue(jobs.claim(self.eid))
        self.addCleanup(jobs.release, self.eid)
        self.addCleanup(jobs.clear_cancel, self.eid)

    def test_restore_waits_for_the_running_job(self):
        store.replace_script(self.eid, copy_of("Second"))
        before = store.load_script(self.eid)
        self.running(status="rendering", message="Speaking turn 1 of 9.")
        reply = self.client.request("POST", f"/api/episodes/{self.eid}/scripts/1/restore", {})
        self.assertEqual((reply.status, reply.json()), (409, {"error": "This episode is working. Restore the script when it finishes."}))
        self.assertEqual(store.load_script(self.eid), before)
        self.assertEqual(store.load_meta(self.eid)["status"], "rendering")

    def test_a_job_that_starts_while_a_restore_waits_still_wins(self):
        store.replace_script(self.eid, copy_of("Second"))
        before, account, replies = self.folder(), self.account["id"], []

        def restore():
            with store.account_scope(account):
                replies.append(self.client.request("POST", f"/api/episodes/{self.eid}/scripts/1/restore", {}))

        thread = threading.Thread(target=restore)
        with store.episode_lock(self.eid):
            thread.start()
            thread.join(0.4)  # the restore is now waiting for the lock
            self.assertTrue(thread.is_alive(), "it did not wait")
            self.assertTrue(jobs.claim(self.eid))
            self.addCleanup(jobs.release, self.eid)
        thread.join(10)
        self.assertEqual([reply.status for reply in replies], [409])
        self.assertEqual(self.folder(), before)


del SaveCase  # its own tests run in their own file

if __name__ == "__main__":
    unittest.main()

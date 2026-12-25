"""Safe script saves (007): a save made from an old copy is refused, and nothing is lost."""

import hashlib
import json
import os
import shutil
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from pdf_podcast import jobs, store
from tests.auth_helpers import ServerCase
from tests.recorded_fixture import make_recorded

SENTENCE = "This script was changed on another device."
CONFLICT = {"error": SENTENCE, "conflict": True}
SOURCE_TEXT = "Ana: Prices rose in June.\n\nBen: They may rise again.\n\nAna: So plan for it."


def turns(*lines):
    return [{"speaker": speaker, "section": "open", "text": text} for speaker, text in lines]


SOLO = turns(("host", "One two."), ("host", "Three four."))
DUO = turns(("host", "One two."), ("guest", "Three four."))


def copy_of(title="Ep", lines=None, **more):
    """A script as the page holds it."""
    return {"title": title, "dek": "", "show_notes_md": "", "turns": lines or SOLO, **more}


def version_of(script):
    return hashlib.sha256(json.dumps(script, indent=2, ensure_ascii=False).encode()).hexdigest()[:16]


class SaveCase(ServerCase, unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="readout-test-"))
        os.environ["PDF_PODCAST_HOME"] = str(self.tmp)
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.addCleanup(os.environ.pop, "PDF_PODCAST_HOME", None)
        self.start_auth_server()
        self.addCleanup(self.stop_auth_server)
        self.client.sign_in()
        self.enter_scope()
        self.eid = self.make_episode()

    def make_episode(self, mode="solo", lines=None):
        eid = store.new_id()
        store.new_episode_dir(eid)
        store.save_meta(eid, {"id": eid, "status": "script_ready", "title": "Ep", "created": "2026-01-01T00:00:00+00:00", "mode": mode})
        store.save_script(eid, copy_of(lines=lines or (DUO if mode == "duo" else SOLO), mode=mode))
        store.save_sources(eid, [{"id": "s1", "kind": "text", "title": "Talk", "text": SOURCE_TEXT, "word_count": 14, "included": True, "warnings": [], "labels": []},
                                 {"id": "s2", "kind": "text", "title": "Memo", "text": "More words.", "word_count": 2, "included": True, "warnings": [], "labels": []}])
        return eid

    def view(self):
        return self.client.call("GET", f"/api/episodes/{self.eid}")

    def version(self):
        return self.view()["script_version"]

    def save(self, body, client=None):
        return (client or self.client).request("PUT", f"/api/episodes/{self.eid}/script", body)

    def saved(self, body):
        reply = self.save(body)
        self.assertEqual(reply.status, 200, reply.body[:300])
        return reply.json()

    def folder(self):
        return {path.name: path.read_bytes() for path in sorted(store.episode_dir(self.eid).iterdir()) if path.is_file()}

    def versions(self):
        return self.client.call("GET", f"/api/episodes/{self.eid}/scripts")["versions"]

    def wait_idle(self):
        deadline = time.time() + 10
        while time.time() < deadline and jobs._BUSY:
            time.sleep(0.02)
        self.assertFalse(jobs._BUSY)

    def change_cast(self, mode):
        """What another device's import or rewrite leaves behind: one voice or two."""
        names = {"host": "Ana", "guest": "Ben"} if mode == "duo" else {"host": "Ana"}
        store.replace_script(self.eid, copy_of("Theirs", DUO if mode == "duo" else SOLO, mode=mode, names=names))
        store.update_meta(self.eid, mode=mode, title="Theirs")


class VersionTests(SaveCase):
    def test_every_episode_answer_names_the_version_of_the_script_in_it(self):
        view = self.view()
        self.assertEqual(view["script_version"], version_of(view["script"]))
        self.assertNotIn("script_version", view["script"])
        (store.episode_dir(self.eid) / "script.json").unlink()
        self.assertIsNone(self.view()["script_version"])

    def test_a_save_from_an_old_copy_is_refused_and_changes_nothing(self):
        folder = store.episode_dir(self.eid)
        (folder / "episode.mp3").write_bytes(b"ID3" + bytes(200))
        store.save_recorded(self.eid, copy_of("Recorded", mode="solo"))
        store.archive_script(self.eid)
        old = self.version()
        self.saved(copy_of("A's edit", base_version=old))
        before, listed = self.folder(), self.versions()
        reply = self.save(copy_of("B's edit", base_version=old))
        self.assertEqual((reply.status, reply.json()), (409, CONFLICT))
        self.assertEqual(self.folder(), before)
        self.assertIn("recorded.json", before)
        self.assertEqual(self.versions(), listed)

    def test_a_working_episode_is_not_a_conflict(self):
        self.assertTrue(jobs.claim(self.eid))
        self.addCleanup(jobs.release, self.eid)
        reply = self.save(copy_of("B's edit", base_version="0" * 16))
        self.assertEqual(reply.status, 409)
        self.assertNotIn("conflict", reply.json())

    def test_of_eight_saves_from_the_same_copy_exactly_one_wins(self):
        for round_ in range(20):
            base = self.version()
            replies = {}
            gate = threading.Barrier(8)

            def send(n):
                gate.wait()
                replies[n] = self.save(copy_of(f"Round {round_} writer {n}", base_version=base))

            threads = [threading.Thread(target=send, args=(n,)) for n in range(8)]
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join(20)
            winners = [n for n, reply in replies.items() if reply.status == 200]
            self.assertEqual(len(winners), 1, f"round {round_}")
            self.assertEqual(sorted(reply.status for reply in replies.values()), [200] + [409] * 7)
            self.assertEqual(self.view()["script"]["title"], f"Round {round_} writer {winners[0]}")

    def test_no_version_means_the_last_save_wins(self):
        old = self.version()
        self.saved(copy_of("A's edit", base_version=old))
        self.assertEqual(self.saved(copy_of("An old page"))["script"]["title"], "An old page")
        self.assertEqual(self.saved(copy_of("Another", base_version=None))["script"]["title"], "Another")

    def test_an_empty_or_odd_version_never_matches(self):
        for base in ("", 7, 0):
            reply = self.save(copy_of("Mine", base_version=base))
            self.assertEqual((reply.status, reply.json()), (409, CONFLICT), repr(base))
        self.assertEqual(self.view()["script"]["title"], "Ep")

    def test_a_resend_of_a_save_that_landed_is_not_a_conflict(self):
        body = copy_of("Once", base_version=self.version())
        first = self.saved(body)
        listed = self.versions()
        second = self.saved(body)
        self.assertEqual(second["script_version"], first["script_version"])
        self.assertEqual(self.versions(), listed)

    def test_an_old_copy_that_no_longer_fits_the_cast_is_a_conflict_not_an_error(self):
        old = self.version()
        self.change_cast("duo")
        reply = self.save(copy_of("Mine", base_version=old))  # one voice, and the episode now has two
        self.assertEqual((reply.status, reply.json()), (409, CONFLICT))
        self.assertEqual(self.save(copy_of("Mine", base_version=self.version())).status, 400)

    def test_a_music_change_and_a_source_tick_leave_the_version_alone(self):
        before = self.version()
        music = self.client.call("PUT", f"/api/episodes/{self.eid}", {"music": True})
        ticked = self.client.call("PUT", f"/api/episodes/{self.eid}/sources", {"source_id": "s1", "included": False})
        self.assertEqual((music["script_version"], ticked["script_version"], self.version()), (before, before, before))

    def test_no_share_or_feed_answer_names_the_version(self):
        recorded = make_recorded(self.account["id"], seconds=6, real=False)
        link = self.client.call("POST", f"/api/episodes/{recorded}/share")["url"]
        shared = "/s/" + link.rsplit("/s/", 1)[1]
        feed = self.client.call("GET", "/api/feed")["path"]
        anon = self.new_client()
        for path in (shared, shared + "/transcript", feed):
            reply = anon.get(path)
            self.assertEqual(reply.status, 200, path)
            self.assertNotIn(b"script_version", reply.body, path)


class WriterTests(SaveCase):
    """Whatever changes script.json answers with a version the next save can use, and writes under the episode's lock."""

    def setUp(self):
        super().setUp()
        self.locked = []
        real = store.save_script

        def watched(episode_id, script):
            self.locked.append(store.episode_lock(episode_id)._is_owned())
            real(episode_id, script)

        for name in ("pdf_podcast.episode_jobs.save_script", "pdf_podcast.store_upkeep.save_script"):
            patcher = mock.patch(name, watched)
            patcher.start()
            self.addCleanup(patcher.stop)

    def usable(self, view):
        self.assertEqual(view["script_version"], version_of(view["script"]))
        script = view["script"]
        lines = [dict(turn) for turn in script["turns"]]
        lines[0]["text"] = "Edited afterwards."
        self.saved({**script, "turns": lines, "base_version": view["script_version"]})
        self.assertTrue(self.locked and all(self.locked), self.locked)

    def test_a_save(self):
        self.usable(self.saved(copy_of("Saved", base_version=self.version())))

    def test_the_answer_is_built_under_the_lock(self):
        seen = []
        real = store.public_view

        def watched(episode_id, *args):
            seen.append(store.episode_lock(episode_id)._is_owned())
            return real(episode_id, *args)

        with mock.patch("pdf_podcast.episode_jobs.public_view", watched):
            self.saved(copy_of("Saved", base_version=self.version()))
        self.assertEqual(seen, [True])

    def test_a_rename(self):
        self.usable(self.client.call("PUT", f"/api/episodes/{self.eid}", {"title": "Renamed"}))

    def test_a_restore(self):
        store.archive_script(self.eid)
        self.saved(copy_of("Later", base_version=self.version()))
        self.usable(self.client.call("POST", f"/api/episodes/{self.eid}/scripts/1/restore"))

    def test_an_import(self):
        self.usable(self.client.call("POST", f"/api/episodes/{self.eid}/script/import", {"source_id": "s1"}))

    def test_a_section_rewrite(self):
        store.save_cards(self.eid, [{"source_id": "s1", "claims": [{"text": "Prices rose.", "status": ""}]}])
        answer = json.dumps({"turns": turns(("host", "A fresh opening."), ("host", "And a second line."))})
        with mock.patch("pdf_podcast.jobs_more.complete", return_value=answer):
            self.assertEqual(self.client.request("POST", f"/api/episodes/{self.eid}/script/section", {"section": "open"}).status, 202)
            self.wait_idle()
        view = self.view()
        self.assertEqual(view["script"]["turns"][0]["text"], "A fresh opening.")
        self.usable(view)

    def test_a_script_job(self):
        written = copy_of("Written", mode="solo", words=4, model="m", minutes=3, job="brief")
        with mock.patch("pdf_podcast.jobs.write_script", return_value=(written, [])):
            self.assertEqual(self.client.request("POST", f"/api/episodes/{self.eid}/script", {"job": "brief"}).status, 202)
            self.wait_idle()
        view = self.view()
        self.assertEqual(view["script"]["title"], "Written")
        self.usable(view)


class LockTests(SaveCase):
    def waits_for_the_lock(self, work):
        done = []
        account = self.account["id"]

        def run():
            with store.account_scope(account):
                done.append(work())

        thread = threading.Thread(target=run)
        with store.episode_lock(self.eid):
            thread.start()
            thread.join(0.4)
            self.assertTrue(thread.is_alive(), "it did not wait")
            self.assertEqual(done, [])
        thread.join(10)
        self.assertEqual(len(done), 1)
        return done[0]

    def test_a_save_waits(self):
        self.assertEqual(self.waits_for_the_lock(lambda: self.save(copy_of("Saved"))).status, 200)

    def test_a_rename_waits(self):
        self.assertEqual(self.waits_for_the_lock(lambda: self.client.request("PUT", f"/api/episodes/{self.eid}", {"title": "Renamed"})).status, 200)

    def test_a_restore_waits(self):
        store.archive_script(self.eid)
        self.assertEqual(self.waits_for_the_lock(lambda: self.client.request("POST", f"/api/episodes/{self.eid}/scripts/1/restore")).status, 200)

    def test_a_claim_waits(self):
        self.addCleanup(jobs.release, self.eid)
        self.assertTrue(self.waits_for_the_lock(lambda: jobs.claim(self.eid)))


class RestoreCastTests(SaveCase):
    """A restored script brings its own cast: one voice or two (BUG-018)."""

    def restore(self, n=1):
        return self.client.call("POST", f"/api/episodes/{self.eid}/scripts/{n}/restore")

    def two_voices_now_one_earlier(self):
        self.change_cast("duo")  # keeps the one-voice script
        return self.versions()[-1]["n"]

    def one_voice_now_two_earlier(self):
        self.change_cast("duo")
        self.change_cast("solo")  # keeps the two-voice script
        return self.versions()[-1]["n"]

    def edit_and_save(self, view):
        script = view["script"]
        lines = [dict(turn) for turn in script["turns"]]
        lines[0]["text"] = "Edited afterwards."
        return self.saved({**script, "turns": lines, "base_version": view["script_version"]})

    def cast_of(self, view):
        return view["mode"], store.load_meta(self.eid)["mode"], view["script"]["mode"], [turn["speaker"] for turn in view["script"]["turns"]]

    def test_two_voices_restored_onto_one_stay_two_after_an_edit(self):
        view = self.restore(self.one_voice_now_two_earlier())
        both = ("duo", "duo", "duo", ["host", "guest"])
        self.assertEqual(self.cast_of(view), both)
        self.assertEqual(self.cast_of(self.edit_and_save(view)), both)

    def test_one_voice_restored_onto_two_can_be_edited(self):
        view = self.restore(self.two_voices_now_one_earlier())
        one = ("solo", "solo", "solo", ["host", "host"])
        self.assertEqual(self.cast_of(view), one)
        self.assertEqual(self.cast_of(self.edit_and_save(view)), one)

    def test_an_earlier_script_that_names_no_mode_is_read_from_its_lines(self):
        store.replace_script(self.eid, copy_of("Old", DUO))
        store.replace_script(self.eid, copy_of("Now", mode="solo"))
        view = self.restore(self.versions()[-1]["n"])
        self.assertEqual((view["mode"], store.load_meta(self.eid)["mode"]), ("duo", "duo"))

    def test_a_section_rewrite_after_restoring_a_script_that_names_no_mode_keeps_two_voices(self):
        store.replace_script(self.eid, copy_of("Old", DUO))
        store.replace_script(self.eid, copy_of("Now", mode="solo"))
        self.restore(self.versions()[-1]["n"])
        store.save_cards(self.eid, [{"source_id": "s1", "claims": [{"text": "Prices rose.", "status": ""}]}])
        answer = json.dumps({"turns": turns(("host", "A fresh opening."), ("guest", "And a reply."))})
        with mock.patch("pdf_podcast.jobs_more.complete", return_value=answer):
            self.assertEqual(self.client.request("POST", f"/api/episodes/{self.eid}/script/section", {"section": "open"}).status, 202)
            self.wait_idle()
        script = self.view()["script"]
        self.assertEqual([(turn["speaker"], turn["text"]) for turn in script["turns"]], [("host", "A fresh opening."), ("guest", "And a reply.")])

    def test_an_episode_left_mismatched_by_an_old_restore_still_saves_its_own_cast(self):
        for lines, stale in ((DUO, "solo"), (SOLO, "duo")):
            store.save_script(self.eid, copy_of(lines=lines))  # no mode either: only the lines say
            store.update_meta(self.eid, mode=stale)
            speakers = [turn["speaker"] for turn in lines]
            cast = "duo" if "guest" in speakers else "solo"
            view = self.view()
            self.assertEqual(view["mode"], cast, stale)
            self.assertEqual(self.cast_of(self.edit_and_save(view)), (cast, cast, cast, speakers), stale)

    def test_no_save_lands_between_the_restored_script_and_its_cast(self):
        n = self.one_voice_now_two_earlier()
        old = self.view()
        real = store.restore_script
        replies, threads, waited = [], [], []

        def then_save(episode_id, number):
            script = real(episode_id, number)
            thread = threading.Thread(target=lambda: replies.append(self.save({**old["script"], "base_version": old["script_version"]})))
            threads.append(thread)
            thread.start()
            thread.join(0.4)
            waited.append(thread.is_alive())
            return script

        with mock.patch("pdf_podcast.episode_jobs.restore_script", then_save):
            view = self.restore(n)
        threads[0].join(10)
        self.assertEqual(waited, [True], "the save did not wait")
        self.assertEqual((replies[0].status, replies[0].json()), (409, CONFLICT))
        self.assertEqual(self.view()["script"], view["script"])

    def test_a_page_that_held_the_copy_from_before_the_restore_is_told_and_can_keep_it(self):
        for setup, mine in ((self.two_voices_now_one_earlier, "duo"), (self.one_voice_now_two_earlier, "solo")):
            n = setup()
            old = self.view()
            restored = self.restore(n)
            self.assertNotEqual(restored["mode"], mine)
            body = {**old["script"], "base_version": old["script_version"]}
            reply = self.save(body)
            self.assertEqual((reply.status, reply.json()), (409, CONFLICT), mine)
            kept = self.saved({**body, "keep_mine": True})
            self.assertEqual((kept["mode"], store.load_meta(self.eid)["mode"], kept["script"]["mode"]), (mine, mine, mine))


class KeepMineTests(SaveCase):
    def mine(self, **more):
        fields = {"dek": "My description", "show_notes_md": "- my note", "keep_mine": True, **more}
        return copy_of("Mine", turns(("host", "My first line."), ("host", "My second line.")), **fields)

    def test_the_other_copy_is_kept_exactly_and_mine_is_saved(self):
        old = self.version()
        self.saved(copy_of("Theirs", base_version=old))
        theirs = self.folder()["script.json"]
        answer = self.saved(self.mine(base_version=old))
        self.assertEqual(self.folder()["script.v1.json"], theirs)
        script = answer["script"]
        self.assertEqual((script["title"], script["dek"], script["show_notes_md"]), ("Mine", "My description", "- my note"))
        self.assertEqual([turn["text"] for turn in script["turns"]], ["My first line.", "My second line."])
        self.assertEqual(store.load_meta(self.eid)["title"], "Mine")
        self.assertEqual(answer["script_version"], version_of(script))
        reply = self.save(copy_of("Theirs again", base_version=version_of(json.loads(theirs))))
        self.assertEqual((reply.status, reply.json()), (409, CONFLICT))

    def test_sent_twice_it_keeps_one_copy(self):
        self.saved(copy_of("Theirs"))
        body = self.mine(base_version="0" * 16)
        self.saved(body)
        self.saved(body)
        self.assertEqual(len(self.versions()), 1)

    def test_only_true_counts(self):
        for value in ("true", 1, False, None):
            reply = self.save(self.mine(base_version="0" * 16, keep_mine=value))
            self.assertEqual(reply.status, 409, repr(value))

    def test_the_other_device_went_from_two_voices_to_one(self):
        self.change_cast("solo")
        names = {"host": "  " + "H" * 100 + "  ", "guest": "Guest", "extra": "no"}
        body = copy_of("Mine", DUO, names=names, imported=True, keep_mine=True, base_version="0" * 16)
        script = self.saved(body)["script"]
        self.assertEqual((script["mode"], store.load_meta(self.eid)["mode"]), ("duo", "duo"))
        self.assertEqual(script["names"], {"host": "H" * 80, "guest": "Guest"})
        self.assertIs(script["imported"], True)
        self.assertEqual([turn["speaker"] for turn in script["turns"]], ["host", "guest"])

    def test_the_other_device_went_from_one_voice_to_two(self):
        self.change_cast("duo")
        script = self.saved(self.mine(names={"host": "Cleo", "guest": "Dee"}, base_version="0" * 16))["script"]
        self.assertEqual((script["mode"], store.load_meta(self.eid)["mode"]), ("solo", "solo"))
        self.assertEqual(script["names"], {"host": "Cleo"})
        self.assertNotIn("imported", script)

    def test_a_malformed_copy_is_refused_and_writes_nothing(self):
        for bad in ("text", [None], [None, None], 5, {"a": 1}):
            before = self.folder()
            reply = self.save(self.mine(turns=bad))
            self.assertEqual(reply.status, 400, repr(bad))
            self.assertEqual(self.folder(), before, repr(bad))

    def test_odd_names_are_dropped(self):
        for bad in ([], "Ana", {"host": 5}, {"host": "   "}):
            script = self.saved(self.mine(names=bad))["script"]
            self.assertNotIn("names", script, repr(bad))


if __name__ == "__main__":
    unittest.main()

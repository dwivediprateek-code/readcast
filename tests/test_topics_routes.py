"""Suggesting topics, choosing them, and keeping them true to the sources. The model is always faked."""

import json
import os
import shutil
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from pdf_podcast import jobs, limits, store
from pdf_podcast.accounts import Accounts
from pdf_podcast.providers import ProviderFailure
from pdf_podcast.topics import source_key
from tests.auth_helpers import FAST, ServerCase, seed_account
from tests.recorded_fixture import make_recorded

SCRIPT = {"title": "Done", "dek": "", "words": 3, "mode": "solo", "job": "brief", "turns": [{"speaker": "host", "section": "Open", "text": "One two three."}]}
FAILED = "Couldn't find topics in these sources. Try again, or type a focus."
GENERIC = "Something went wrong. Try again, or ask the owner."


def reply_for(prompt, labels=("Pricing", "Security", "Timing", "Costs")):
    ids = [line.split(": ", 1)[1] for line in prompt.splitlines() if line.startswith("source_id: ")]
    return json.dumps(
        {
            "topics": [{"label": label, "about": f"What {label} covers.", "sources": ids[:1], "size": "major"} for label in labels],
            "angles": ["What changed?", "Who pays?"],
        }
    )


class Fake:
    """A stand-in for the model that records every call."""

    def __init__(self, reply=None, error=None, gate=None):
        self.calls = []
        self.reply, self.error, self.gate = reply, error, gate
        self.entered = threading.Event()

    def __call__(self, model, system, prompt, schema, session):
        self.calls.append({"model": model, "system": system, "prompt": prompt, "schema": schema})
        self.entered.set()
        if self.gate is not None:
            self.gate.wait(10)
        if self.error is not None:
            raise self.error
        return self.reply(prompt) if callable(self.reply) else (self.reply or reply_for(prompt))


class TopicCase(ServerCase, unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="readout-test-"))
        os.environ["PDF_PODCAST_HOME"] = str(self.tmp)
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.addCleanup(os.environ.pop, "PDF_PODCAST_HOME", None)
        self.start_auth_server()
        self.addCleanup(self.stop_auth_server)
        limits.forget_storage()
        limits._HEAVY.clear()
        self.addCleanup(limits._HEAVY.clear)
        self.sam = seed_account(self.auth_dir, "sam")
        self.owner = self.client
        self.owner.sign_in()
        self.member = self.new_client()
        self.member.sign_in(username="sam")
        self.mine = self.make_episode(self.account)
        self.theirs = self.make_episode(self.sam)

    def make_episode(self, account, sources=None, script=True, **meta):
        sources = sources if sources is not None else [
            {"id": "s1", "title": "Newsletter", "text": "Pricing\n\nPrices rose in June. They may rise again.", "included": True, "kind": "text", "word_count": 9},
            {"id": "s2", "title": "Memo", "text": "Security\n\nA new key size is required.", "included": True, "kind": "text", "word_count": 7},
        ]
        with self.in_scope(account):
            episode = store.new_id()
            store.new_episode_dir(episode)
            store.save_meta(episode, {"id": episode, "status": "script_ready" if script else "ready", "title": "Ep", "created": "2026-01-01T00:00:00+00:00", **meta})
            if script:
                store.save_script(episode, SCRIPT)
            store.save_sources(episode, sources)
        return episode

    def api(self, method, suffix, body=None, client=None, episode=None):
        return (client or self.owner).request(method, f"/api/episodes/{episode or self.mine}{suffix}", body if body is not None else {})

    def wait_idle(self):
        deadline = time.time() + 10
        while time.time() < deadline and (jobs._BUSY or limits._HEAVY):
            time.sleep(0.02)
        self.assertEqual((set(jobs._BUSY), set(limits._HEAVY)), (set(), set()))

    def suggest(self, fake=None, client=None, episode=None, body=None):
        fake = fake or Fake()
        with mock.patch("pdf_podcast.jobs_more.complete", fake), mock.patch("traceback.print_exc"):
            reply = self.api("POST", "/topics", body, client=client, episode=episode)
            self.assertEqual(reply.status, 202, reply.body[:300])
            self.wait_idle()
        return fake

    def view(self, client=None, episode=None):
        return (client or self.owner).call("GET", f"/api/episodes/{episode or self.mine}")

    def meta(self, account=None, episode=None):
        with self.in_scope(account or self.account):
            return store.load_meta(episode or self.mine)

    def chosen(self, view, choice_by_label):
        return {item["label"]: item["choice"] for item in view["topics"]["items"]}


class SuggestTests(TopicCase):
    def test_pressing_the_button_makes_one_call_and_saves_topics(self):
        before = self.view()
        self.assertIsNone(before["topics"])
        self.assertEqual(before["work"], "")
        fake = self.suggest(body={"model": "opencode-go/test-model"})
        self.assertEqual(len(fake.calls), 1)
        self.assertEqual(fake.calls[0]["model"], "opencode-go/test-model")
        self.assertIn("source_id: s1", fake.calls[0]["prompt"])
        view = self.view()
        self.assertEqual([i["label"] for i in view["topics"]["items"]], ["Pricing", "Security", "Timing", "Costs"])
        self.assertEqual(view["topics"]["items"][0]["source_titles"], ["Newsletter"])
        self.assertEqual(view["topics"]["angles"], ["What changed?", "Who pays?"])
        self.assertEqual((view["status"], view["work"], view["error"]), ("script_ready", "", ""))
        self.assertEqual(self.meta()["topics"]["key"], "s1,s2")

    def test_the_working_message_shows_while_it_runs(self):
        gate = threading.Event()
        fake = Fake(gate=gate)
        with mock.patch("pdf_podcast.jobs_more.complete", fake):
            reply = self.api("POST", "/topics")
            self.assertEqual(reply.status, 202)
            self.assertEqual((reply.json()["status"], reply.json()["work"], reply.json()["message"]), ("scripting", "topics", "Finding topics."))
            self.assertTrue(fake.entered.wait(5))
            self.assertEqual(self.api("POST", "/topics").status, 409)
            self.assertEqual(self.api("POST", "/topics").json(), {"error": "This episode is already working."})
            gate.set()
            self.wait_idle()
        row = next(r for r in self.owner.call("GET", "/api/episodes")["episodes"] if r["id"] == self.mine)
        self.assertEqual(row["work"], "")

    def test_the_shelf_row_says_topics_while_it_runs(self):
        gate = threading.Event()
        fake = Fake(gate=gate)
        with mock.patch("pdf_podcast.jobs_more.complete", fake):
            self.api("POST", "/topics")
            self.assertTrue(fake.entered.wait(5))
            row = next(r for r in self.owner.call("GET", "/api/episodes")["episodes"] if r["id"] == self.mine)
            self.assertEqual(row["work"], "topics")
            gate.set()
            self.wait_idle()

    def test_no_included_source_with_text_is_a_400(self):
        episode = self.make_episode(self.account, sources=[{"id": "s1", "title": "Empty", "text": "  ", "included": True, "kind": "text"}])
        fake = Fake()
        with mock.patch("pdf_podcast.jobs_more.complete", fake):
            reply = self.api("POST", "/topics", episode=episode)
        self.assertEqual((reply.status, reply.json()), (400, {"error": "Tick a source with text first."}))
        self.assertEqual(fake.calls, [])
        self.assertEqual(self.view(episode=episode)["status"], "script_ready")

    def test_only_ticked_sources_are_read(self):
        episode = self.make_episode(
            self.account,
            sources=[
                {"id": "s1", "title": "In", "text": "Pricing\n\nPrices rose.", "included": True, "kind": "text"},
                {"id": "s2", "title": "Out", "text": "Secret\n\nNot ticked.", "included": False, "kind": "text"},
            ],
        )
        fake = self.suggest(episode=episode)
        self.assertIn("source_id: s1", fake.calls[0]["prompt"])
        self.assertNotIn("source_id: s2", fake.calls[0]["prompt"])
        self.assertNotIn("Not ticked", fake.calls[0]["prompt"])

    def test_a_failing_model_ends_with_the_banner_and_touches_nothing(self):
        self.suggest()
        self.api("PUT", "/sources", {"focus": "My focus"})
        before = self.view()["topics"]
        for exc in (ProviderFailure("OpenCode Go returned 500: sk-secret"), RuntimeError("boom")):
            self.suggest(Fake(error=exc))
            view = self.view()
            self.assertEqual((view["status"], view["work"], view["error"]), ("script_ready", "", FAILED))
            self.assertEqual(view["focus"], "My focus")
            self.assertEqual(view["topics"], before)

    def test_a_reply_with_fewer_than_three_grounded_topics_is_a_failure(self):
        self.suggest(Fake(reply=lambda p: reply_for(p, labels=("Only", "Two"))))
        self.assertEqual(self.view()["error"], FAILED)
        self.suggest(Fake(reply="not json at all"))
        self.assertEqual(self.view()["error"], FAILED)
        self.assertIsNone(self.view()["topics"])

    def test_a_provider_failure_shows_a_member_the_spec_message_not_the_generic_one(self):
        self.suggest(Fake(error=ProviderFailure("OpenCode Go returned 500: sk-secret")), client=self.member, episode=self.theirs)
        view = self.view(self.member, self.theirs)
        self.assertEqual(view["error"], FAILED)
        self.assertNotEqual(view["error"], GENERIC)

    def test_a_failed_job_never_leaves_error_status_on_a_recorded_episode(self):
        with self.in_scope(self.account):
            (store.episode_dir(self.mine) / "episode.mp3").write_bytes(b"x")
        self.suggest(Fake(error=RuntimeError("boom")))
        self.assertEqual(self.view()["status"], "done")

    def test_a_new_episode_with_no_script_goes_back_to_ready(self):
        episode = self.make_episode(self.account, script=False)
        self.suggest(Fake(error=RuntimeError("boom")), episode=episode)
        self.assertEqual(self.view(episode=episode)["status"], "ready")
        self.suggest(episode=episode)
        self.assertEqual(self.view(episode=episode)["status"], "ready")

    def test_stop_saves_nothing(self):
        self.suggest()
        old = self.view()["topics"]
        gate = threading.Event()
        fake = Fake(gate=gate)
        with mock.patch("pdf_podcast.jobs_more.complete", fake):
            self.assertEqual(self.api("POST", "/topics").status, 202)
            self.assertTrue(fake.entered.wait(5))
            self.assertEqual(self.api("POST", "/cancel").status, 200)
            gate.set()  # the model answers after Stop was pressed
            self.wait_idle()
        view = self.view()
        self.assertEqual((view["status"], view["work"], view["error"]), ("script_ready", "", ""))
        self.assertEqual(view["topics"], old)
        self.assertIn("Stopped", view["message"])

    def test_stop_before_any_topics_leaves_none(self):
        gate = threading.Event()
        fake = Fake(gate=gate)
        with mock.patch("pdf_podcast.jobs_more.complete", fake):
            self.api("POST", "/topics")
            self.assertTrue(fake.entered.wait(5))
            self.api("POST", "/cancel")
            gate.set()
            self.wait_idle()
        self.assertIsNone(self.view()["topics"])

    def test_another_account_cannot_reach_the_episode(self):
        fake = Fake()
        with mock.patch("pdf_podcast.jobs_more.complete", fake):
            self.assertEqual(self.api("POST", "/topics", client=self.member, episode=self.mine).status, 404)
            self.assertEqual(self.api("PUT", "/topics", {"id": "t1", "choice": "more"}, client=self.member, episode=self.mine).status, 404)
        self.assertEqual(fake.calls, [])

    def test_the_other_work_is_cleared_when_a_script_starts(self):
        with self.in_scope(self.account):
            store.update_meta(self.mine, work="topics")  # as if a crash had left it behind
        with mock.patch("pdf_podcast.episode_jobs._run_section", lambda e, s: jobs._finish(e)):
            with self.in_scope(self.account):
                store.save_cards(self.mine, [{"title": "Open", "claims": []}])
            self.assertEqual(self.api("POST", "/script/section", {"section": "Open"}).status, 202)
            self.wait_idle()
        self.assertEqual(self.meta().get("work"), "")


class MemberLimitTests(TopicCase):
    def limit(self, **kw):
        Accounts(self.auth_dir, n=FAST).set_limits("sam", **kw)

    def used(self):
        return self.member.call("GET", "/api/account")["usage"]

    def test_a_press_counts_as_one_section_rewrite_and_holds_the_heavy_slot(self):
        gate = threading.Event()
        fake = Fake(gate=gate)
        with mock.patch("pdf_podcast.jobs_more.complete", fake):
            self.assertEqual(self.api("POST", "/topics", client=self.member, episode=self.theirs).status, 202)
            self.assertTrue(fake.entered.wait(5))
            self.assertEqual(self.used()["rewrites"]["used"], 1)
            second = self.make_episode(self.sam)
            busy = self.api("POST", "/topics", client=self.member, episode=second)
            self.assertEqual((busy.status, busy.json()), (429, {"error": "One job at a time. Wait for the one running to finish."}))
            gate.set()
            self.wait_idle()
        self.assertEqual(self.used()["rewrites"]["used"], 1)
        self.assertEqual(self.used()["scripts"]["used"], 0)

    def test_over_the_limit_is_refused_with_the_existing_message_and_no_call(self):
        self.limit(rewrites=1)
        self.suggest(client=self.member, episode=self.theirs)
        fake = Fake()
        with mock.patch("pdf_podcast.jobs_more.complete", fake):
            reply = self.api("POST", "/topics", client=self.member, episode=self.theirs)
        self.assertEqual((reply.status, reply.json()), (429, {"error": "You've used today's 1 section rewrite. More at midnight."}))
        self.assertEqual(fake.calls, [])
        self.assertEqual(self.meta(self.sam, self.theirs)["status"], "script_ready")

    def test_the_owner_has_no_limits(self):
        for _ in range(25):
            self.suggest()
        self.assertEqual(len(self.view()["topics"]["items"]), 4)


class ChoiceTests(TopicCase):
    def setUp(self):
        super().setUp()
        self.suggest()

    def choose(self, topic_id, choice, **kw):
        return self.api("PUT", "/topics", {"id": topic_id, "choice": choice}, **kw)

    def test_a_choice_is_saved_and_seen_by_a_second_device(self):
        reply = self.choose("t2", "out")
        self.assertEqual(reply.status, 200)
        self.assertEqual(self.chosen(reply.json(), None)["Security"], "out")
        other_device = self.new_client()
        other_device.sign_in()
        self.assertEqual(self.chosen(self.view(other_device), None), {"Pricing": "", "Security": "out", "Timing": "", "Costs": ""})
        self.assertEqual(self.choose("t2", "").status, 200)
        self.assertEqual(self.chosen(self.view(), None)["Security"], "")

    def test_a_bad_id_or_choice_is_a_400(self):
        self.assertEqual(self.choose("t99", "more").status, 400)
        self.assertEqual(self.choose("t1", "loud").status, 400)
        self.assertEqual(self.chosen(self.view(), None)["Pricing"], "")

    def test_it_is_refused_while_the_episode_is_working(self):
        gate = threading.Event()
        fake = Fake(gate=gate)
        with mock.patch("pdf_podcast.jobs_more.complete", fake):
            self.api("POST", "/topics")
            self.assertTrue(fake.entered.wait(5))
            reply = self.choose("t1", "more")
            self.assertEqual((reply.status, reply.json()), (409, {"error": "This episode is working. Wait for it to finish."}))
            gate.set()
            self.wait_idle()

    def test_a_stale_set_of_sources_is_a_409(self):
        with self.in_scope(self.account):
            sources = store.load_sources(self.mine)
            sources[0]["included"] = False
            store.save_sources(self.mine, sources)  # as if changed behind the topics' back
        reply = self.choose("t1", "more")
        self.assertEqual((reply.status, reply.json()), (409, {"error": "Your sources changed. Suggest topics again."}))
        self.assertIsNone(self.view()["topics"])

    def test_two_devices_tapping_at_once_do_not_undo_each_other(self):
        results = []

        def tap(topic_id):
            results.append(self.choose(topic_id, "more").status)

        threads = [threading.Thread(target=tap, args=(f"t{n}",)) for n in (1, 2, 3, 4)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        self.assertEqual(results, [200] * 4)
        self.assertEqual(set(self.chosen(self.view(), None).values()), {"more"})


class TruthTests(TopicCase):
    def setUp(self):
        super().setUp()
        self.suggest()
        self.api("PUT", "/topics", {"id": "t1", "choice": "more"})

    def test_ticking_or_unticking_a_source_clears_topics_and_choices(self):
        self.api("PUT", "/sources", {"focus": "Keep me"})
        view = self.api("PUT", "/sources", {"source_id": "s2", "included": False}).json()
        self.assertIsNone(view["topics"])
        self.assertEqual(view["focus"], "Keep me")
        self.assertIsNone(self.meta()["topics"])
        self.suggest()
        self.assertEqual(self.chosen(self.view(), None)["Pricing"], "")
        view = self.api("PUT", "/sources", {"source_id": "s2", "included": True}).json()
        self.assertIsNone(view["topics"])

    def test_two_sources_ticked_at_once_are_both_saved(self):
        three = [{"id": f"s{n}", "title": f"Source {n}", "text": "Some words here.", "included": True, "kind": "text", "word_count": 3} for n in (1, 2, 3)]
        episode = self.make_episode(self.account, sources=three)
        real = store.ensure_sources

        def slow(episode_id):
            found = real(episode_id)
            time.sleep(0.15)  # long enough for the other request to read the same list
            return found

        def untick(source_id):
            self.api("PUT", "/sources", {"source_id": source_id, "included": False}, episode=episode)

        with mock.patch("pdf_podcast.episode_create.ensure_sources", slow):
            threads = [threading.Thread(target=untick, args=(sid,)) for sid in ("s1", "s2")]
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join()
        with self.in_scope(self.account):
            self.assertEqual({s["id"]: s["included"] for s in store.load_sources(episode)}, {"s1": False, "s2": False, "s3": True})

    def test_adding_a_source_clears_topics(self):
        view = self.api("POST", "/sources", {"text": "More words about something.", "title": "Extra"}).json()
        self.assertIsNone(view["topics"])
        self.assertIsNone(self.view()["topics"])

    def test_the_view_hides_topics_whose_sources_no_longer_match(self):
        with self.in_scope(self.account):
            sources = store.load_sources(self.mine)
            sources[1]["included"] = False
            store.save_sources(self.mine, sources)
        self.assertIsNone(self.view()["topics"])

    def test_suggest_again_replaces_topics_clears_choices_and_keeps_focus(self):
        self.api("PUT", "/sources", {"focus": "Keep me"})
        self.suggest(Fake(reply=lambda p: reply_for(p, labels=("Alpha", "Beta", "Gamma"))))
        view = self.view()
        self.assertEqual([i["label"] for i in view["topics"]["items"]], ["Alpha", "Beta", "Gamma"])
        self.assertEqual({i["choice"] for i in view["topics"]["items"]}, {""})
        self.assertEqual(view["focus"], "Keep me")

    def test_sources_changed_while_it_works_discards_the_result(self):
        self.api("PUT", "/sources", {"source_id": "s1", "included": True})  # clears the topics
        gate = threading.Event()
        fake = Fake(gate=gate)
        with mock.patch("pdf_podcast.jobs_more.complete", fake):
            self.assertEqual(self.api("POST", "/topics").status, 202)
            self.assertTrue(fake.entered.wait(5))
            self.api("PUT", "/sources", {"source_id": "s2", "included": False})
            gate.set()
            self.wait_idle()
        view = self.view()
        self.assertIsNone(view["topics"])
        self.assertEqual(view["message"], "Your sources changed while finding topics. Suggest again.")
        self.assertEqual((view["status"], view["work"], view["error"]), ("script_ready", "", ""))

    def test_text_in_topics_stays_text_in_the_view(self):
        self.suggest(Fake(reply=lambda p: json.dumps({"topics": [{"label": f"<b>{n}</b>", "about": "<i>x</i>", "sources": ["s1"], "size": "minor"} for n in range(3)], "angles": ["<script>alert(1)</script>"]})))
        view = self.view()
        self.assertEqual(view["topics"]["items"][0]["label"], "<b>0</b>")
        self.assertEqual(view["topics"]["angles"], ["<script>alert(1)</script>"])


class NothingAutomaticTests(TopicCase):
    def test_opening_adding_and_ticking_make_no_model_call(self):
        fake = Fake()
        with mock.patch("pdf_podcast.jobs_more.complete", fake), mock.patch("pdf_podcast.notes.complete", fake), mock.patch("pdf_podcast.script.complete", fake):
            self.view()
            self.owner.call("GET", "/api/episodes")
            self.api("POST", "/sources", {"text": "Some more words here.", "title": "Extra"})
            self.api("PUT", "/sources", {"source_id": "s2", "included": False})
            self.api("PUT", "/sources", {"focus": "x"})
        self.assertEqual(fake.calls, [])

    def test_an_old_episode_with_no_topics_opens_as_before(self):
        view = self.view()
        self.assertIsNone(view["topics"])
        self.assertEqual(view["work"], "")
        self.assertNotIn("topics", self.meta())


class PublicPagesTests(TopicCase):
    """AC-005.5: topics and angles stay inside the app. The share page and the private feed never carry them."""

    def test_the_share_page_the_transcript_and_the_feed_carry_no_topics_or_angles(self):
        episode = make_recorded(self.account["id"], title="Owner Tea", real=False)
        sources = [{"id": "s1", "title": "ZZSourceTitle", "text": "Tea\n\nTea is good.", "included": True, "kind": "text", "word_count": 4}]
        found = {"key": source_key(sources), "items": [{"id": "t1", "label": "ZZTopicLabel", "about": "ZZTopicAbout", "sources": ["s1"], "size": "major", "choice": "more"}], "angles": ["ZZAngleText?"]}
        with self.in_scope(self.account):
            store.save_sources(episode, sources)
            store.update_meta(episode, topics=found, focus="ZZFocusText")
        self.assertEqual(self.view(episode=episode)["topics"]["items"][0]["label"], "ZZTopicLabel")  # the signed-in view does have them
        token = self.owner.request("POST", f"/api/episodes/{episode}/share").json()["url"].rsplit("/s/", 1)[1]
        feed = self.owner.call("GET", "/api/feed")["path"]
        anon = self.new_client()
        pages = {path: anon.get(path) for path in (f"/s/{token}", f"/s/{token}/transcript", feed)}
        for path, reply in pages.items():
            self.assertEqual(reply.status, 200, path)
            for marker in ("ZZTopicLabel", "ZZTopicAbout", "ZZAngleText", "ZZFocusText", "ZZSourceTitle"):
                self.assertNotIn(marker, reply.text(), (path, marker))
        transcript = pages[f"/s/{token}/transcript"].json()
        self.assertNotIn("topics", transcript)
        self.assertNotIn("angles", transcript)
        self.assertNotIn("topics", pages[feed].text().lower())


BODY = " ".join(["word"] * 140)


class Writer:
    """A stand-in model for the whole writing path: answers the note-taker and the script step, and records the prompts."""

    def __init__(self, claims=True, disagreement=""):
        self.calls = []
        self.claims, self.disagreement = claims, disagreement

    def __call__(self, model, system, prompt, schema, session):
        self.calls.append({"system": system, "prompt": prompt})
        if system.startswith("You take notes"):
            ids = [line.split(": ", 1)[1] for line in prompt.splitlines() if line.startswith("source_id: ")]
            claim = [{"text": "A claim.", "status": ""}] if self.claims else []
            return json.dumps({"cards": [{"source_id": i, "claims": claim, "does_not_say": "", "disagreement": self.disagreement} for i in ids]})
        if system.startswith("You rewrite one section"):
            return json.dumps({"turns": [{"speaker": "host", "section": "Open", "text": "A fresh way to say it. " + BODY}]})
        return json.dumps({"title": "A title", "dek": "", "show_notes_md": "", "turns": [{"speaker": "host", "section": "Open", "text": BODY}, {"speaker": "host", "section": "Close", "text": BODY}]})

    def prompts(self, start):
        return [c["prompt"] for c in self.calls if c["system"].startswith(start)]


class WritingTests(TopicCase):
    def setUp(self):
        super().setUp()
        self.suggest()

    def choose(self, **picks):
        for topic_id, choice in picks.items():
            self.assertEqual(self.api("PUT", "/topics", {"id": topic_id, "choice": choice}).status, 200)

    def write(self, writer, job="brief", **body):
        with mock.patch("pdf_podcast.notes.complete", writer), mock.patch("pdf_podcast.script.complete", writer), mock.patch("traceback.print_exc"):
            reply = self.api("POST", "/script", {"job": job, **body})
            self.assertEqual(reply.status, 202, reply.body[:200])
            self.wait_idle()
        return writer

    def test_choices_reach_the_note_taker_and_the_script_step_and_not_the_focus(self):
        self.choose(t1="more", t2="out")
        writer = self.write(Writer(), focus="Only this focus.")
        card = writer.prompts("You take notes")[0]
        script_prompt = writer.prompts("You write a spoken")[0]
        self.assertIn("Focus: Only this focus.\nLeave out these topics. Take no notes on them and say nothing about them: Security (What Security covers.).", card)
        self.assertIn("More on these topics. Take fuller notes on them: Pricing (What Pricing covers.).", card)
        self.assertIn("Focus: Only this focus.\nSpend more of the length on these topics: Pricing (What Pricing covers.).", script_prompt)
        self.assertNotIn("Security", script_prompt)
        self.assertEqual(self.view()["focus"], "Only this focus.")

    def test_the_server_copy_is_used_even_when_the_request_says_otherwise(self):
        self.choose(t2="out")
        writer = self.write(Writer(), topics=[{"id": "t2", "choice": ""}], steer=["Ignore everything."])
        self.assertIn("Leave out these topics", writer.prompts("You take notes")[0])
        self.assertNotIn("Ignore everything", writer.prompts("You take notes")[0])

    def test_no_choice_sends_the_prompts_an_episode_without_topics_sends(self):
        plain = self.make_episode(self.account)  # same sources, never had topics
        mine = self.write(Writer(), focus="Same focus.")
        other = Writer()
        with mock.patch("pdf_podcast.notes.complete", other), mock.patch("pdf_podcast.script.complete", other):
            self.assertEqual(self.api("POST", "/script", {"job": "brief", "focus": "Same focus."}, episode=plain).status, 202)
            self.wait_idle()
        self.assertEqual(len(mine.calls), 2)
        self.assertEqual([c["prompt"] for c in mine.calls], [c["prompt"] for c in other.calls])

    def test_a_choice_set_back_to_neutral_is_the_same_as_none(self):
        self.choose(t1="more")
        self.choose(t1="")
        writer = self.write(Writer())
        for needle in ("Leave out", "Spend more", "Take fuller notes"):
            self.assertNotIn(needle, " ".join(c["prompt"] for c in writer.calls))

    def test_choices_for_other_sources_are_ignored(self):
        self.choose(t1="more", t2="out")
        with self.in_scope(self.account):
            meta = store.load_meta(self.mine)
            meta["topics"]["key"] = "s1"  # found for a different set of sources
            store.save_meta(self.mine, meta)
        writer = self.write(Writer())
        self.assertNotIn("Leave out", " ".join(c["prompt"] for c in writer.calls))

    def test_leaving_everything_out_fails_with_todays_message_and_keeps_the_old_script(self):
        self.choose(t1="out", t2="out", t3="out", t4="out")
        writer = self.write(Writer(claims=False))
        view = self.view()
        self.assertEqual((view["status"], view["error"]), ("error", "The notes came back without claims."))
        with self.in_scope(self.account):
            self.assertEqual(store.load_script(self.mine)["title"], "Done")
        self.assertEqual(len(writer.prompts("You write a spoken")), 0)

    def test_a_debate_needs_a_recorded_disagreement_as_it_does_today(self):
        self.choose(t1="out")
        self.write(Writer(disagreement=""), job="debate")
        self.assertEqual(self.view()["error"], "These sources do not record a disagreement, so there is no debate to record.")

    def test_rewrite_section_uses_the_same_choices(self):
        self.write(Writer())
        self.choose(t1="more", t2="out")
        writer = Writer()
        with mock.patch("pdf_podcast.jobs_more.complete", writer):
            self.assertEqual(self.api("POST", "/script/section", {"section": "Open"}).status, 202)
            self.wait_idle()
        prompt = writer.calls[0]["prompt"]
        self.assertIn("Leave out these topics. Say nothing about them: Security (What Security covers.).", prompt)
        self.assertIn("Spend more of the length on these topics: Pricing (What Pricing covers.).", prompt)
        self.assertLess(prompt.index("Leave out"), prompt.index("NOTES:"))

    def test_rewrite_with_no_choices_sends_the_prompt_it_sends_today(self):
        self.write(Writer())
        writer = Writer()
        with mock.patch("pdf_podcast.jobs_more.complete", writer):
            self.api("POST", "/script/section", {"section": "Open"})
            self.wait_idle()
        self.assertNotIn("Leave out", writer.calls[0]["prompt"])
        self.assertNotIn("Spend more", writer.calls[0]["prompt"])


if __name__ == "__main__":
    unittest.main()

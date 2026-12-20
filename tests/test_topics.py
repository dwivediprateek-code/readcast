import json
import unittest

from pdf_podcast import providers, topics
from pdf_podcast.providers import ProviderError


def _source(sid="s1", title="Rules", text="", included=True):
    return {"id": sid, "kind": "pdf", "title": title, "text": text, "included": included}


def _raw(n=4, **extra):
    items = [{"label": f"Topic {i}", "about": f"About {i}.", "sources": ["s1"], "size": "major"} for i in range(1, n + 1)]
    return {"topics": items, "angles": ["Why now?"], **extra}


class SkimTests(unittest.TestCase):
    def test_title_headings_and_first_sentences_in_order(self):
        text = (
            "Pricing\n\n"
            "Prices rose in June. They may rise again. Nobody knows when.\n\n"
            "Security\n\n"
            "A new key size is required. Old keys expire."
        )
        out = topics.skim(_source(text=text)).split("\n")
        self.assertEqual(out, ["Rules", "Pricing", "Prices rose in June.", "Security", "A new key size is required."])

    def test_a_text_with_no_blank_lines_falls_back_to_its_start(self):
        out = topics.skim(_source(text="word " * 5000), cap=100)
        self.assertTrue(out.startswith("Rules\nword word"))
        self.assertLessEqual(len(out), 100)

    def test_one_source_is_capped(self):
        text = "\n\n".join(f"Paragraph {n} is here. More." for n in range(2000))
        self.assertLessEqual(len(topics.skim(_source(text=text))), topics.SOURCE_CAP)

    def test_all_sources_share_the_total(self):
        text = "\n\n".join(f"Paragraph {n} is here. More." for n in range(2000))
        sources = [_source(f"s{i}", text=text) for i in range(1, 9)]
        out = topics.skim_all(sources)
        self.assertEqual(len(out), 8)
        self.assertLessEqual(sum(len(i["skim"]) for i in out), topics.TOTAL_CAP)
        few = topics.skim_all(sources[:2])
        self.assertTrue(all(len(i["skim"]) <= topics.SOURCE_CAP for i in few))
        self.assertGreater(len(few[0]["skim"]), 5000)

    def test_prompt_names_each_source_id(self):
        prompt = topics.topic_prompt(topics.skim_all([_source("a1", text="Hi there."), _source("b2", text="Yo.")]))
        self.assertIn("source_id: a1", prompt)
        self.assertIn("source_id: b2", prompt)


class CleanTests(unittest.TestCase):
    def test_a_good_reply_gets_ids_and_neutral_choices(self):
        out = topics.clean_topics(_raw(4), ["s1"])
        self.assertEqual([i["id"] for i in out["items"]], ["t1", "t2", "t3", "t4"])
        self.assertTrue(all(i["choice"] == "" for i in out["items"]))
        self.assertEqual(out["angles"], ["Why now?"])

    def test_drops_unknown_sources_empty_and_duplicate_labels(self):
        raw = _raw(4)
        raw["topics"].append({"label": "Ghost", "about": "x", "sources": ["nope"], "size": "minor"})
        raw["topics"].append({"label": "  ", "about": "x", "sources": ["s1"], "size": "minor"})
        raw["topics"].append({"label": "topic 1", "about": "dup", "sources": ["s1"], "size": "minor"})
        raw["topics"].append("not a dict")
        out = topics.clean_topics(raw, ["s1"])
        self.assertEqual([i["label"] for i in out["items"]], ["Topic 1", "Topic 2", "Topic 3", "Topic 4"])

    def test_keeps_only_included_sources_in_a_topic(self):
        raw = _raw(3)
        raw["topics"][0]["sources"] = ["s1", "gone", "s1"]
        out = topics.clean_topics(raw, ["s1"])
        self.assertEqual(out["items"][0]["sources"], ["s1"])

    def test_caps_at_ten_topics_and_three_angles(self):
        raw = _raw(14)
        raw["angles"] = [f"Angle {i}?" for i in range(6)]
        out = topics.clean_topics(raw, ["s1"])
        self.assertEqual(len(out["items"]), 10)
        self.assertEqual(len(out["angles"]), 3)

    def test_trims_long_text(self):
        raw = _raw(3)
        raw["topics"][0]["label"] = "L" * 90
        raw["topics"][0]["about"] = "A" * 400
        raw["angles"] = ["Q" * 500]
        out = topics.clean_topics(raw, ["s1"])
        self.assertEqual(len(out["items"][0]["label"]), 40)
        self.assertEqual(len(out["items"][0]["about"]), 140)
        self.assertEqual(len(out["angles"][0]), 200)

    def test_text_stays_text(self):
        raw = _raw(3)
        raw["topics"][0]["label"] = "<b>x</b>"
        out = topics.clean_topics(raw, ["s1"])
        self.assertEqual(out["items"][0]["label"], "<b>x</b>")

    def test_fewer_than_three_is_a_failure_with_the_spec_message(self):
        for raw in (_raw(2), {}, None, {"topics": "x"}, {"topics": [{"label": "A", "sources": ["zz"]}] * 5}):
            with self.assertRaises(ProviderError) as ctx:
                topics.clean_topics(raw, ["s1"])
            self.assertEqual(str(ctx.exception), "Couldn't find topics in these sources. Try again, or type a focus.")


class KeyAndSteerTests(unittest.TestCase):
    def test_key_is_the_sorted_included_ids(self):
        sources = [_source("b"), _source("a"), _source("c", included=False)]
        self.assertEqual(topics.source_key(sources), "a,b")
        self.assertEqual(topics.source_key([]), "")

    def _topics(self, *choices):
        return {"items": [{"id": f"t{i}", "label": f"T{i}", "about": f"about {i}", "choice": c} for i, c in enumerate(choices, 1)]}

    def test_no_steer_when_nothing_is_picked(self):
        self.assertEqual(topics.steer_lines(None), ([], []))
        self.assertEqual(topics.steer_lines({}), ([], []))
        self.assertEqual(topics.steer_lines(self._topics("", "", "")), ([], []))
        self.assertEqual(topics.section_steer(self._topics("", "")), [])

    def test_leave_out_and_more_lines(self):
        notes, script = topics.steer_lines(self._topics("out", "more", "", "more"))
        self.assertEqual(len(notes), 2)
        self.assertIn("Take no notes on them", notes[0])
        self.assertIn("T1 (about 1)", notes[0])
        self.assertIn("T2 (about 2); T4 (about 4)", notes[1])
        self.assertNotIn("T3", " ".join(notes + script))
        self.assertEqual(len(script), 1)
        self.assertIn("more of the length", script[0])
        self.assertNotIn("T1", script[0])

    def test_only_leave_out_gives_no_script_line(self):
        notes, script = topics.steer_lines(self._topics("out", ""))
        self.assertEqual(len(notes), 1)
        self.assertEqual(script, [])

    def test_section_steer_has_both(self):
        lines = topics.section_steer(self._topics("out", "more"))
        self.assertEqual(len(lines), 2)
        self.assertIn("T1", lines[0])
        self.assertIn("T2", lines[1])


class GrokStructuredOutputTests(unittest.TestCase):
    def test_structured_output_without_turns_is_returned_as_json(self):
        payload = {"result": "", "structured_output": {"topics": [{"label": "A"}], "angles": []}}
        out = providers._grok_text(json.dumps(payload))
        self.assertEqual(json.loads(out)["topics"][0]["label"], "A")

    def test_camel_case_key_too(self):
        out = providers._grok_text(json.dumps({"structuredOutput": {"cards": []}}))
        self.assertEqual(json.loads(out), {"cards": []})

    def test_scripts_still_found(self):
        script = {"title": "T", "turns": []}
        out = providers._grok_text(json.dumps({"result": script}))
        self.assertEqual(json.loads(out), script)


if __name__ == "__main__":
    unittest.main()

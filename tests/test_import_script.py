"""Scripts written elsewhere are recognised, and ordinary writing is not."""

import io
import json
import unittest
import zipfile

from pdf_podcast.extract import clean_text
from pdf_podcast.import_script import read_aloud, read_script
from pdf_podcast.ingest import ingest_upload
from pdf_podcast.script import cast_for, require_shape, validate_script, _script_prompt
from pdf_podcast.providers import ProviderError

CHATGPT = """# The Starfish Effect

**[INTRO MUSIC FADES IN]**

## Cold Open (0:00 - 0:45)

**Maya:** Welcome back to the show. Today we are talking about starfish. (laughs)

**Alex:** Which sounds small, *until* you pull one out of a tide pool.

[SOUND EFFECT: waves]

## Segment 1: The experiment

**Maya:** So in 1963, Robert Paine did exactly that.

He removed every one, and kept going for years.

**Alex (excited):** And the mussels took over! See [the paper](https://example.com/paper).

## Outro

**Maya:** Thanks for listening.

---

## Show Notes
- Paine, 1966
"""


def pairs(script):
    return [(turn["speaker"], turn["section"], turn["text"]) for turn in script["turns"]]


class ReadScriptTests(unittest.TestCase):
    def test_markdown_script(self):
        script = read_script(CHATGPT)
        self.assertEqual(script["title"], "The Starfish Effect")
        self.assertEqual(script["names"], {"host": "Maya", "guest": "Alex"})
        self.assertEqual(
            pairs(script),
            [
                ("host", "open", "Welcome back to the show. Today we are talking about starfish."),
                ("guest", "open", "Which sounds small, until you pull one out of a tide pool."),
                ("host", "The experiment", "So in 1963, Robert Paine did exactly that. He removed every one, and kept going for years."),
                ("guest", "The experiment", "And the mussels took over! See the paper."),
                ("host", "close", "Thanks for listening."),
            ],
        )
        self.assertEqual(script["show_notes_md"], "Paine, 1966")
        validate_script(script, script["mode"])

    def test_plain_labels_stamps_and_tags(self):
        wanted = ["Hello and welcome to the programme today, everyone.", "Glad to be here with you again this week.", "Shall we start with the big one then?"]
        shapes = {
            "caps": "HOST: {}\nGUEST: {}\nHOST: {}",
            "numbered": "Speaker 1: {}\n\nSpeaker 2: {}\n\nSpeaker 1: {}",
            "stamped": "[00:01] Host: {}\n[00:09] Guest: {}\n[00:15] Host: {}",
            "stamp after name": "Speaker 1 [00:01]: {}\nSpeaker 2 [00:09]: {}\nSpeaker 1 [00:15]: {}",
            "name over words": "Speaker 1  00:01\n{}\n\nSpeaker 2  00:09\n{}\n\nSpeaker 1  00:15\n{}",
            "screenplay": "HOST\n{}\n\nGUEST\n{}\n\nHOST\n{}",
            "tags": "<Person1>{}</Person1><Person2>{}</Person2><Person1>{}</Person1>",
            "bold outside": "**Host**: {}\n**Guest**: {}\n**Host**: {}",
            "bullets": "- Host: {}\n- Guest: {}\n- Host: {}",
        }
        for label, shape in shapes.items():
            with self.subTest(label):
                script = read_script(shape.format(*wanted))
                self.assertIsNotNone(script)
                self.assertEqual([turn["text"] for turn in script["turns"]], wanted)
                self.assertEqual([turn["speaker"] for turn in script["turns"]], ["host", "guest", "host"])

    def test_json_script(self):
        rows = [{"speaker": "Ana", "text": "Hi there."}, {"speaker": "Ben", "text": "Hello."}]
        for data in (rows, {"title": "T", "turns": rows}, {"script": rows}, {"segments": [{"title": "Start", "dialogue": rows}]}):
            script = read_script(json.dumps(data))
            self.assertEqual([turn["speaker"] for turn in script["turns"]], ["host", "guest"])
        self.assertEqual(script["turns"][0]["section"], "Start")
        self.assertIsNone(read_script('{"name": "package", "version": "1"}'))

    def test_one_voice_with_cues(self):
        script = read_script("Podcast script: The Tide\n\n[INTRO MUSIC]\n\nGood morning. This is the tide.\n\nIt goes out, and it comes back.\n\n[OUTRO MUSIC]")
        self.assertEqual(script["mode"], "solo")
        self.assertFalse(any("MUSIC" in turn["text"] for turn in script["turns"]))

    def test_a_third_person_shares_the_second_voice(self):
        script = read_script("\n".join(["Ana: One two three four five six.", "Ben: Seven eight nine ten eleven.", "Cy: Twelve here.", "Ana: And that is the lot of it today.", "Ben: Goodbye to you all then."]))
        self.assertEqual([turn["speaker"] for turn in script["turns"]], ["host", "guest", "guest", "host", "guest"])
        self.assertEqual(script["extra_speakers"], ["Cy"])

    def test_the_host_label_is_the_host(self):
        script = read_script("Guest: I never thought it would work at all, honestly.\nHost: That was our guest, moments ago, on this very show.\nGuest: It was a long year for everybody.")
        self.assertEqual([turn["speaker"] for turn in script["turns"]], ["guest", "host", "guest"])

    def test_ordinary_writing_is_not_a_script(self):
        for text in (
            "A plain article.\n\nIt has paragraphs. Note: this matters.\n\nSource: the paper.\n\nSummary: it works.",
            "# Weekly\n\nTitle: News\nDate: today\nAuthor: me\n\n## Headlines\n\nStatus: shipped\nStatus: delayed\nImpact: high\nImpact: low\n\nLong prose follows here and carries on for quite some while, as newsletters do, with many more words than any label.",
            "Q: What is it?\nA: A thing.\nQ: Why?\nA: Because.",
            "Owner: Bob\nDue: Friday\nOwner: Ann\nDue: Monday\nOwner: Cy\nDue: Tuesday\nOwner: Di\nDue: the week after that one",
            "", "Hello",
        ):
            self.assertIsNone(read_script(text), text[:30])

    def test_an_article_quoting_two_people_is_not_a_script(self):
        prose = "The committee met for hours and considered every option on the table before it. " * 6
        self.assertIsNone(read_script(prose + "\nAnn: I agree.\nBob: I do not.\nAnn: Fine.\nBob: Fine.\n"))

    def test_read_aloud_keeps_the_words(self):
        script = read_aloud("# Title\n\nFirst paragraph here.\n\n## Middle\n\nSecond one.\nStill second.")
        self.assertEqual(script["title"], "Title")
        self.assertEqual(pairs(script), [("host", "open", "First paragraph here."), ("host", "Middle", "Second one. Still second.")])
        self.assertEqual(len(read_aloud("One sentence. Two sentences.")["turns"]), 2)

    def test_word_document(self):
        body = "".join(f"<w:p><w:r><w:t>{line}</w:t></w:r></w:p>" for line in ("Host: Hello &amp; welcome.", "Guest: Thanks."))
        data = io.BytesIO()
        with zipfile.ZipFile(data, "w") as archive:
            archive.writestr("word/document.xml", f'<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body>{body}</w:body></w:document>')
        extract = ingest_upload("show.docx", data.getvalue())
        self.assertEqual(extract["text"], "Host: Hello & welcome.\nGuest: Thanks.")

    def test_pdf_cleanup_keeps_speaker_names(self):
        raw = "Show\nHOST\nOne.\nGUEST\nTwo.\nHOST\nThree.\fShow\nHOST\nFour.\nGUEST\nFive.\nHOST\nSix."
        cleaned = clean_text(raw)
        self.assertEqual(cleaned.count("HOST"), 4)
        self.assertNotIn("Show", cleaned)


class DiscussionTests(unittest.TestCase):
    def test_always_two_people(self):
        self.assertEqual(cast_for("discussion", [{"included": True}]), "duo")

    def test_prompt_is_not_an_argument(self):
        prompt = _script_prompt("discussion", "duo", 10, "", [])
        self.assertIn("Job: discussion", prompt)
        self.assertIn("not a debate", prompt)

    def test_both_people_have_to_talk(self):
        turns = [{"speaker": "host", "section": name, "text": "word " * 250} for name in ("a", "b", "c")]
        turns.append({"speaker": "guest", "section": "c", "text": "word " * 60})
        with self.assertRaises(ProviderError):
            require_shape({"turns": turns}, "discussion", 5)
        turns.append({"speaker": "guest", "section": "c", "text": "word " * 250})
        require_shape({"turns": turns}, "discussion", 5)


if __name__ == "__main__":
    unittest.main()

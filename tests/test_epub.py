"""Books: every chapter is found (BUG-024) and read the way it looks on the page (BUG-035)."""

import io
import unittest
import zipfile

from pdf_podcast.ingest import html_to_text, read_epub


def book(chapters: dict, opf: str) -> bytes:
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as archive:
        archive.writestr("OEBPS/content.opf", opf)
        for name, body in chapters.items():
            archive.writestr("OEBPS/" + name, f"<html><head><title>Do not say this</title></head><body>{body}</body></html>")
    return out.getvalue()


class Chapters(unittest.TestCase):
    def test_names_with_spaces_or_nav_in_them_and_single_quotes(self):
        data = book(
            {"chapter 1.xhtml": "<p>First.</p>", "navy.xhtml": "<p>Second.</p>", "c+3.xhtml": "<p>Third.</p>", "nav.xhtml": "<p>Contents</p>", "guide.xhtml": "<p>Contents</p>"},
            """<package><metadata><dc:title id="t">Tom &amp; Jerry&#8217;s Navy</dc:title></metadata><manifest>
            <item id='a' href='chapter%201.xhtml' media-type='application/xhtml+xml'/>
            <opf:item href="navy.xhtml" id="b" media-type="application/xhtml+xml"/>
            <item id="c" href="c+3.xhtml" media-type="application/xhtml+xml"></item>
            <item id="n" href="nav.xhtml" media-type="application/xhtml+xml"/>
            <item id="g" href="guide.xhtml" properties="nav" media-type="application/xhtml+xml"/>
            </manifest><spine><itemref idref='n'/><itemref idref="g"/><itemref idref='a'/><opf:itemref idref="b"/><itemref idref="c"/></spine></package>""",
        )
        self.assertEqual(read_epub(data), ("Tom & Jerry\u2019s Navy", "First.\n\nSecond.\n\nThird."))


class PageText(unittest.TestCase):
    def test_lines_break_where_the_page_breaks(self):
        html = "<title>Tab name</title><h4>Heading</h4><blockquote>Quote.</blockquote>One<br>two<br/>three<table><tr><td>Tea</td><td>Milk</td></tr></table>"
        self.assertEqual(html_to_text(html).split("\n"), ["Heading", "Quote.", "One", "two", "threeTea Milk"])

    def test_an_empty_title_tag_does_not_swallow_the_page(self):
        self.assertEqual(html_to_text("<head><title/></head><body><p>Words.</p></body>"), "Words.")


if __name__ == "__main__":
    unittest.main()

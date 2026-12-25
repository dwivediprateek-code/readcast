"""Turn a public web page or a captioned YouTube video into the same text bundle as a PDF."""

from __future__ import annotations

import ipaddress
import posixpath
import re
import tempfile
import zipfile
import zlib
from html.parser import HTMLParser
from io import BytesIO
from pathlib import Path
from urllib.parse import unquote, urlparse

from pdf_podcast.extract import section_labels, word_count

_MAX_CHARS = 72_000
_BAD_ARCHIVE = (zipfile.BadZipFile, zlib.error, EOFError, RuntimeError, NotImplementedError)  # damaged, or locked with a password


class ToolError(ValueError):
    """A missing program, or a program's own output. The message is for the owner; members see a generic sentence."""


_SILENT = ("script", "style", "noscript", "title")  # the title is the tab's name, never part of the page
_BLOCKS = ("p", "div", "h1", "h2", "h3", "h4", "h5", "h6", "li", "tr", "blockquote", "pre", "dt", "dd", "figcaption", "caption")


class _Text(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts: list[str] = []
        self._skip = 0

    def handle_starttag(self, tag, attrs):
        if tag in _SILENT:
            self._skip += 1
        elif tag == "br":
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in _SILENT and self._skip:
            self._skip -= 1
        elif tag in _BLOCKS:
            self.parts.append("\n")
        elif tag in ("td", "th"):
            self.parts.append(" ")

    def handle_data(self, data):
        if not self._skip:
            self.parts.append(data)


def check_public_url(url: str) -> str:
    parsed = urlparse((url or "").strip())
    host = (parsed.hostname or "").lower()
    if parsed.scheme not in ("http", "https") or not host:
        raise ValueError("Paste an http or https link.")
    if host in ("localhost",) or host.endswith(".local") or host.endswith(".internal"):
        raise ValueError("That link stays on a private network.")
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        address = None
    if address is not None and (address.is_private or address.is_loopback or address.is_link_local or address.is_reserved):
        raise ValueError("That link stays on a private network.")
    return parsed.geturl()


def html_to_text(html: str) -> str:
    parser = _Text()
    parser.feed(html)
    text = re.sub(r"[ \t]+", " ", "".join(parser.parts))
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


LINK_SHORT = "Almost no article text came out of this link."


def _bundle(title: str, author: str, text: str, source: str, warnings: list[str], short: str | None = LINK_SHORT) -> dict:
    text = text.strip()
    if len(text) > _MAX_CHARS:
        text = text[:_MAX_CHARS]
        warnings.append(f"The page was shortened to the first {_MAX_CHARS:,} characters.")
    if short and word_count(text) < 40:
        warnings.append(short)
    return {
        "title": title,
        "author": author,
        "pages": "",
        "text": text,
        "word_count": word_count(text),
        "labels": section_labels(text),
        "warnings": warnings,
        "source": source,
    }


def _article(url: str) -> dict:
    try:
        import trafilatura
    except ImportError as exc:
        raise ToolError("Page reading is not installed.") from exc
    downloaded = trafilatura.fetch_url(url)
    if not downloaded:
        raise ValueError("The page did not return any text.")
    text = trafilatura.extract(downloaded, url=url, include_comments=False, favor_precision=True) or ""
    meta = trafilatura.extract_metadata(downloaded)
    title = (getattr(meta, "title", None) or urlparse(url).hostname or url) if meta else urlparse(url).hostname or url
    author = (getattr(meta, "author", None) or "") if meta else ""
    if not text.strip():
        text = html_to_text(downloaded)
    return _bundle(str(title), str(author or ""), text, url, [])


class _Package(HTMLParser):
    """The book's title, its files and their reading order, from the .opf file."""

    def __init__(self):
        super().__init__()
        self.title = ""
        self.files: dict[str, dict] = {}
        self.order: list[str] = []
        self._titles = 0

    def handle_starttag(self, tag, attrs):
        found = {name: value or "" for name, value in attrs}
        tag = tag.rpartition(":")[2]  # opf:item is item
        if tag == "item" and found.get("href"):
            self.files[found.get("id", "")] = found
        elif tag == "itemref":
            self.order.append(found.get("idref", ""))
        elif tag == "title":
            self._titles += 1

    def handle_startendtag(self, tag, attrs):
        if tag.rpartition(":")[2] != "title":
            self.handle_starttag(tag, attrs)

    def handle_endtag(self, tag):
        if tag.rpartition(":")[2] == "title":
            self._titles += 1

    def handle_data(self, data):
        if self._titles == 1:  # inside the first title
            self.title += data


def _is_contents(name: str, item: dict) -> bool:
    """The page that only lists the chapters."""
    return "nav" in item.get("properties", "").split() or posixpath.splitext(posixpath.basename(name))[0].lower() in ("nav", "toc") or name.lower().endswith("toc.xhtml")


def read_epub(data: bytes) -> tuple[str, str]:
    """Title and text from an EPUB, using the spine order when the package says so."""
    try:
        with zipfile.ZipFile(BytesIO(data)) as archive:
            return _read_book(archive)
    except _BAD_ARCHIVE as exc:
        raise ValueError("That EPUB could not be opened.") from exc


def _read_book(archive: zipfile.ZipFile) -> tuple[str, str]:
    names = archive.namelist()
    package = _Package()
    opf = next((name for name in names if name.lower().endswith(".opf")), "")
    ordered: list[tuple[str, dict]] = []
    if opf:
        package.feed(archive.read(opf).decode("utf-8", "replace"))
        package.close()
        for idref in package.order:
            item = package.files.get(idref, {})
            href = item.get("href", "").partition("#")[0]
            if not href or ("html" not in item.get("media-type", "") and not href.lower().endswith((".html", ".xhtml", ".htm"))):
                continue
            path = posixpath.normpath(posixpath.join(posixpath.dirname(opf), href))
            ordered.append((path if path in names else unquote(path), item))  # a space in a file name is %20 here
    if not ordered:
        ordered = [(name, {}) for name in names if name.lower().endswith((".xhtml", ".html", ".htm"))]
    parts = []
    for name, item in ordered:
        if _is_contents(name, item):
            continue
        try:
            raw = archive.read(name).decode("utf-8", "replace")
        except KeyError:
            continue
        text = html_to_text(raw)
        if text:
            parts.append(text)
    return " ".join(package.title.split()), "\n\n".join(parts)


def read_docx(data: bytes) -> str:
    """The paragraphs of a Word document, one per line, with headings marked."""
    from html import unescape

    try:
        with zipfile.ZipFile(BytesIO(data)) as archive:
            xml = archive.read("word/document.xml").decode("utf-8", "replace")
    except (*_BAD_ARCHIVE, KeyError) as exc:
        raise ValueError("That Word document could not be opened.") from exc
    lines = []
    for paragraph in re.findall(r"<w:p[ >].*?</w:p>", xml, re.S):
        parts = re.findall(r"<w:t(?: [^>]*)?>(.*?)</w:t>|(<w:(?:br|cr)\b[^>]*>)|(<w:tab/>)", paragraph, re.S)
        text = "".join(unescape(words) if words else "\n" if br else " " for words, br, _ in parts).strip()
        heading = re.search(r'<w:pStyle w:val="(?:Heading(\d)|(Title))"', paragraph)
        if text and heading:
            text = "#" * (1 if heading[2] else int(heading[1]) + 1) + " " + text
        lines.append(text)
    return "\n".join(lines)


def text_document(title: str, text: str, filename: str = "") -> dict:
    """A file's or a paste's words. Pasted text is what the person chose, so it gets no "short" warning."""
    pasted = filename == "pasted.txt"
    if not word_count(text):
        raise ValueError("Paste some text." if pasted else "There are no words in this file to read.")
    bundle = _bundle(title or filename or "Pasted text", "", text, "", [], None if pasted else "Almost no text came out of this file.")
    bundle["kind"] = "text"
    bundle["filename"] = filename
    return bundle


def read_text(data: bytes) -> str:
    """A text file's words. Editors on Windows start UTF-8 files with a byte-order mark; it is not text,
    and left in it hides the first `Name:` of a script. A file that is not UTF-8 is almost always Windows'
    own encoding (Notepad, older Word "Save as text"), so read it as that instead of losing every accent."""
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return data.decode("cp1252", "replace")


def ingest_upload(filename: str, data: bytes, pdf_path: Path | None = None) -> dict:
    """A PDF, a text file, Markdown, or an EPUB, as the same bundle a link returns."""
    name = filename or "upload"
    lower = name.lower()
    if data.startswith(b"%PDF") or lower.endswith(".pdf"):
        if pdf_path is None:
            with tempfile.TemporaryDirectory(prefix="readout-pdf-") as tmp:
                path = Path(tmp) / "source.pdf"
                path.write_bytes(data)
                return extract_pdf_file(path)
        pdf_path.write_bytes(data)
        return extract_pdf_file(pdf_path)
    if lower.endswith(".epub"):
        title, text = read_epub(data)
        return text_document(title or Path(name).stem, text, name)
    if lower.endswith(".docx"):
        return text_document(Path(name).stem, read_docx(data), name)
    if lower.endswith((".txt", ".md", ".markdown", ".json")):
        return text_document(Path(name).stem, read_text(data), name)
    raise ValueError("Upload a PDF, a Word document, a text or Markdown file, a JSON script, or an EPUB.")


def extract_pdf_file(path: Path) -> dict:
    from pdf_podcast.extract import extract_pdf

    return extract_pdf(path)


def fetch_source(url: str, heavy=None) -> dict:
    """Read a link. `heavy` is an optional way to enter a limited slot for local transcription (see limits.heavy_hook)."""
    from pdf_podcast.youtube import _youtube, youtube_id

    clean = check_public_url(url)
    host = (urlparse(clean).hostname or "").lower().removeprefix("www.")
    video_id = youtube_id(clean)
    if host in ("youtu.be", "youtube.com", "m.youtube.com", "music.youtube.com"):
        if not video_id:
            raise ValueError("That YouTube link has no video id.")
        return _youtube(clean, video_id, heavy)
    return _article(clean)


# The YouTube functions live in youtube.py, which imports this module. They are imported on first
# use so the two modules never wait on each other.
_MOVED = ("youtube_id", "english_caption", "json3_to_text", "vtt_to_text", "whisper_model", "transcribe_file")


def __getattr__(name: str):
    if name in _MOVED:
        from pdf_podcast import youtube

        return getattr(youtube, name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")

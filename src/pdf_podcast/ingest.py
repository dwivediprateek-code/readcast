"""Turn a public web page or a captioned YouTube video into the same text bundle as a PDF."""

from __future__ import annotations

import ipaddress
import json
import os
import posixpath
import re
import shutil
import subprocess
import tempfile
import urllib.error
import urllib.request
import zipfile
from html.parser import HTMLParser
from io import BytesIO
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from pdf_podcast.extract import section_labels, word_count

_VTT_TIME = re.compile(r"^\d{2}:\d{2}:\d{2}[.,]\d{3}\s+-->")
_TAG = re.compile(r"<[^>]+>")
_MAX_CHARS = 72_000
_CAPTION_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)


class _Text(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts: list[str] = []
        self._skip = 0

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style", "noscript"):
            self._skip += 1

    def handle_endtag(self, tag):
        if tag in ("script", "style", "noscript") and self._skip:
            self._skip -= 1
        if tag in ("p", "div", "br", "h1", "h2", "h3", "li", "tr"):
            self.parts.append("\n")

    def handle_data(self, data):
        if not self._skip:
            self.parts.append(data)


def youtube_id(url: str) -> str:
    parsed = urlparse(url)
    host = (parsed.hostname or "").lower().removeprefix("www.")
    if host == "youtu.be":
        return parsed.path.strip("/").split("/")[0]
    if host in ("youtube.com", "m.youtube.com", "music.youtube.com"):
        if parsed.path == "/watch":
            return (parse_qs(parsed.query).get("v") or [""])[0]
        for prefix in ("/shorts/", "/embed/", "/live/"):
            if parsed.path.startswith(prefix):
                return parsed.path[len(prefix) :].split("/")[0]
    return ""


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


def _caption_score(track: dict, manual: bool, fallback_lang: str) -> tuple[int, str, str]:
    url = str(track.get("url") or "")
    if not url:
        return -1, "", ""
    ext = str(track.get("ext") or "").lower()
    query = parse_qs(urlparse(url).query)
    lang = ((query.get("lang") or [fallback_lang])[0] or fallback_lang).lower()
    target = (query.get("tlang") or [""])[0].lower()
    if lang.startswith("en") and not target:
        rank = 40
    elif target == "en" or lang.startswith("en"):
        rank = 15
    else:
        return -1, "", ""
    score = (100 if manual else 0) + {"vtt": 30, "srt": 20, "json3": 10}.get(ext, 0) + rank
    return score, url, ext


def english_caption(info: dict) -> tuple[str, str]:
    """Pick an English timedtext URL. Manual tracks beat automatic ones, a native track beats a translation, and a translation still counts."""
    best = (-1, "", "")
    for manual, key in ((True, "subtitles"), (False, "automatic_captions")):
        table = info.get(key) or {}
        if not isinstance(table, dict):
            continue
        for lang_name, tracks in table.items():
            if not isinstance(tracks, list):
                continue
            for track in tracks:
                if not isinstance(track, dict):
                    continue
                score, url, ext = _caption_score(track, manual, str(lang_name))
                if score > best[0]:
                    best = (score, url, ext)
    return best[1], best[2]


def json3_to_text(raw: str) -> str:
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        return ""
    lines: list[str] = []
    previous = ""
    for event in data.get("events") or []:
        parts = event.get("segs") or []
        line = "".join(str(part.get("utf8") or "") for part in parts)
        line = re.sub(r"\s+", " ", line).strip()
        if not line or line == previous:
            continue
        lines.append(line)
        previous = line
    return " ".join(lines)


def vtt_to_text(vtt: str) -> str:
    lines = []
    previous = ""
    for raw in vtt.splitlines():
        line = _TAG.sub("", raw).strip()
        if not line or line.startswith(("WEBVTT", "NOTE", "Kind:", "Language:")):
            continue
        if _VTT_TIME.match(line) or re.fullmatch(r"\d+", line):
            continue
        if line == previous:
            continue
        lines.append(line)
        previous = line
    return " ".join(lines)


def _bundle(title: str, author: str, text: str, source: str, warnings: list[str]) -> dict:
    text = text.strip()
    if len(text) > _MAX_CHARS:
        text = text[:_MAX_CHARS]
        warnings.append(f"The page was shortened to the first {_MAX_CHARS:,} characters.")
    if word_count(text) < 40:
        warnings.append("Almost no article text came out of this link.")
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
        raise ValueError("Page reading is not installed.") from exc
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


def _download_caption(url: str) -> str:
    request = urllib.request.Request(
        url,
        headers={
            "User-Agent": _CAPTION_UA,
            "Accept": "text/vtt,application/json,*/*",
            "Referer": "https://www.youtube.com/",
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            body = response.read(2_000_000)
    except urllib.error.HTTPError as exc:
        raise ValueError(f"YouTube refused the caption download ({exc.code}).") from exc
    except (urllib.error.URLError, TimeoutError) as exc:
        raise ValueError("The video captions took too long to download.") from exc
    return body.decode("utf-8", errors="replace")


def _caption_text(raw: str, ext: str) -> str:
    stripped = raw.lstrip()
    if ext == "json3" or stripped.startswith("{"):
        return json3_to_text(raw)
    if "WEBVTT" in raw[:400] or ext in ("vtt", "srt"):
        return vtt_to_text(raw)
    raise ValueError("YouTube returned something that was not a caption track.")


def _attr(tag: str, name: str) -> str:
    match = re.search(rf'\b{name}="([^"]*)"', tag)
    return match.group(1) if match else ""


def read_epub(data: bytes) -> tuple[str, str]:
    """Title and text from an EPUB, using the spine order when the package says so."""
    try:
        archive = zipfile.ZipFile(BytesIO(data))
    except zipfile.BadZipFile as exc:
        raise ValueError("That EPUB could not be opened.") from exc
    names = archive.namelist()
    title = ""
    opf = next((name for name in names if name.lower().endswith(".opf")), "")
    ordered: list[str] = []
    if opf:
        xml = archive.read(opf).decode("utf-8", "replace")
        found = re.search(r"<dc:title[^>]*>(.*?)</dc:title>", xml, re.I | re.S)
        if found:
            title = re.sub(r"<[^>]+>", "", found.group(1)).strip()
        manifest: dict[str, tuple[str, str]] = {}
        for match in re.finditer(r"<item\b[^>]*>", xml):
            tag = match.group(0)
            item_id = _attr(tag, "id")
            href = _attr(tag, "href")
            media = _attr(tag, "media-type")
            if item_id and href:
                manifest[item_id] = (href, media)
        base = str(Path(opf).parent).replace("\\", "/")
        for match in re.finditer(r"<itemref\b[^>]*>", xml):
            idref = _attr(match.group(0), "idref")
            href, media = manifest.get(idref, ("", ""))
            if not href:
                continue
            if "html" not in media and not href.lower().endswith((".html", ".xhtml", ".htm")):
                continue
            path = href if base in ("", ".") else f"{base}/{href}"
            ordered.append(posixpath.normpath(path))
    if not ordered:
        ordered = [name for name in names if name.lower().endswith((".xhtml", ".html", ".htm"))]
    parts = []
    for name in ordered:
        if "nav" in name.lower() or name.lower().endswith("toc.xhtml"):
            continue
        try:
            raw = archive.read(name).decode("utf-8", "replace")
        except KeyError:
            continue
        text = html_to_text(raw)
        if text:
            parts.append(text)
    return title, "\n\n".join(parts)


def read_docx(data: bytes) -> str:
    """The paragraphs of a Word document, one per line, with headings marked."""
    from html import unescape

    try:
        with zipfile.ZipFile(BytesIO(data)) as archive:
            xml = archive.read("word/document.xml").decode("utf-8", "replace")
    except (zipfile.BadZipFile, KeyError) as exc:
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
    bundle = _bundle(title or filename or "Pasted text", "", text, "", [])
    bundle["kind"] = "text"
    bundle["filename"] = filename
    return bundle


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
        pdf_path.parent.mkdir(parents=True, exist_ok=True)
        pdf_path.write_bytes(data)
        return extract_pdf_file(pdf_path)
    if lower.endswith(".epub"):
        title, text = read_epub(data)
        return text_document(title or Path(name).stem, text, name)
    if lower.endswith(".docx"):
        return text_document(Path(name).stem, read_docx(data), name)
    if lower.endswith((".txt", ".md", ".markdown", ".json")):
        return text_document(Path(name).stem, data.decode("utf-8", "replace"), name)
    raise ValueError("Upload a PDF, a Word document, a text or Markdown file, a JSON script, or an EPUB.")


def extract_pdf_file(path: Path) -> dict:
    from pdf_podcast.extract import extract_pdf

    return extract_pdf(path)


def whisper_model() -> str:
    """A local faster-whisper snapshot when one is already on disk, otherwise the small model name."""
    chosen = os.environ.get("READCAST_WHISPER_MODEL") or os.environ.get("READOUT_WHISPER_MODEL", "")
    if chosen and Path(chosen).is_dir():
        return chosen
    root = Path.home() / "huddle/models/whisper/models--Systran--faster-whisper-small/snapshots"
    if root.is_dir():
        snaps = sorted(root.glob("*/model.bin"))
        if snaps:
            return str(snaps[-1].parent)
    return "small"


def transcribe_file(path: Path, task: str = "transcribe") -> str:
    try:
        from faster_whisper import WhisperModel
    except ImportError as exc:
        raise ValueError("Local transcription is not installed, so this video cannot be read without captions.") from exc
    model = WhisperModel(whisper_model(), device="cpu", compute_type="int8")
    segments, _info = model.transcribe(str(path), language="en", task=task)
    return " ".join(segment.text.strip() for segment in segments if segment.text and segment.text.strip())


def _transcribe_youtube(binary: str, url: str, video_id: str, info: dict) -> dict:
    duration = float(info.get("duration") or 0)
    if duration > 3600:
        raise ValueError("That video is longer than an hour, so it was not transcribed on this machine.")
    title = str(info.get("title") or video_id)
    author = str(info.get("uploader") or info.get("channel") or "")
    with tempfile.TemporaryDirectory(prefix="readout-yt-") as tmp:
        folder = Path(tmp)
        try:
            proc = subprocess.run(
                [
                    binary,
                    "-f", "ba/b",
                    "-x",
                    "--audio-format", "wav",
                    "--no-playlist",
                    "--no-write-subs",
                    "-o", str(folder / "audio.%(ext)s"),
                    url,
                ],
                capture_output=True,
                text=True,
                timeout=180,
                check=False,
            )
        except subprocess.TimeoutExpired as exc:
            raise ValueError("The video audio took too long to download.") from exc
        wavs = list(folder.glob("*.wav"))
        if proc.returncode != 0 or not wavs:
            detail = (proc.stderr or "").strip().splitlines()
            tail = detail[-1] if detail else "yt-dlp failed"
            raise ValueError(f"Could not download that video's audio. {tail}")
        language = str(info.get("language") or "en")[:2].lower()
        task = "transcribe" if language == "en" else "translate"
        text = transcribe_file(wavs[0], task)
    if not text.strip():
        raise ValueError("The local transcript came back empty.")
    warning = "The text is a local transcript of the audio. Treat it as a transcript, not as a checked article."
    return _bundle(title, author, text, url, [warning])


def _youtube(url: str, video_id: str) -> dict:
    binary = shutil.which("yt-dlp")
    if not binary:
        raise ValueError("yt-dlp is not installed, so a YouTube link cannot be read.")
    try:
        proc = subprocess.run(
            [binary, "--skip-download", "--no-playlist", "-J", url],
            capture_output=True,
            text=True,
            timeout=90,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise ValueError("The video captions took too long to download.") from exc
    if proc.returncode != 0:
        detail = (proc.stderr or proc.stdout or "").strip().splitlines()
        tail = detail[-1] if detail else "yt-dlp failed"
        raise ValueError(f"Could not read that video. {tail}")
    try:
        info = json.loads(proc.stdout)
    except json.JSONDecodeError as exc:
        raise ValueError("Could not read that video. The video info was not usable.") from exc
    caption, ext = english_caption(info)
    caption_error = ""
    if caption:
        try:
            text = _caption_text(_download_caption(caption), ext)
        except ValueError as exc:
            text = ""
            caption_error = str(exc)
        if text.strip():
            query = parse_qs(urlparse(caption).query)
            lang = (query.get("lang") or [""])[0].lower()
            target = (query.get("tlang") or [""])[0].lower()
            if target == "en" and lang not in ("", "en"):
                warning = "The text is a translated caption track. Treat it as a transcript, not as a checked article."
            else:
                warning = "The text is a caption track. Treat it as a transcript, not as a checked article."
            title = str(info.get("title") or video_id)
            author = str(info.get("uploader") or info.get("channel") or "")
            return _bundle(title, author, text, url, [warning])
    try:
        return _transcribe_youtube(binary, url, video_id, info)
    except ValueError as exc:
        if caption_error and "not installed" in str(exc):
            raise ValueError(caption_error) from exc
        if not caption and "not installed" in str(exc):
            raise ValueError("This video has no English captions, and local transcription is not installed.") from exc
        raise


def fetch_source(url: str) -> dict:
    clean = check_public_url(url)
    host = (urlparse(clean).hostname or "").lower().removeprefix("www.")
    video_id = youtube_id(clean)
    if host in ("youtu.be", "youtube.com", "m.youtube.com", "music.youtube.com"):
        if not video_id:
            raise ValueError("That YouTube link has no video id.")
        return _youtube(clean, video_id)
    return _article(clean)

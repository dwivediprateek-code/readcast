"""Covers, ID3 tags, and the local RSS feed."""

from __future__ import annotations

import xml.sax.saxutils as xml
from email.utils import format_datetime
from datetime import datetime
from pathlib import Path

from pdf_podcast.store import ensure_parent


# Each cover: the sheet, the host's ink, and the second host's ink.
COVER_INKS = [
    ("#0b5d4b", "#f3f0d8", "#f59ab9"),
    ("#f5a9c0", "#5a1230", "#c8452f"),
    ("#22307c", "#f6c84c", "#7fa0f0"),
    ("#f2c230", "#3d2a00", "#c2541b"),
    ("#bcd8f0", "#12376a", "#d9546a"),
    ("#b9341f", "#ffe0cf", "#f2a33c"),
    ("#5b1f4a", "#a9e0c4", "#e0709c"),
]


def _wrap_to(draw, text: str, font, width: int) -> list[str]:
    lines: list[str] = []
    for word in (text or "Readcast").split() or ["Readcast"]:
        trial = (lines[-1] + " " + word) if lines else word
        if lines and draw.textlength(trial, font=font) <= width:
            lines[-1] = trial
        else:
            lines.append(word)
    return lines


def write_cover(
    path: Path,
    title: str,
    kinds: list[str] | None = None,
    shape: list[list] | None = None,
    seed: str = "",
) -> None:
    """A square cover drawn from the episode: its title, then one bar per spoken turn.

    Host bars hang from the left edge and guest bars from the right, as long as the turn is.
    """
    import zlib

    from PIL import Image, ImageDraw, ImageFont

    sheet, ink, second = COVER_INKS[zlib.crc32((seed or title or "Readcast").encode()) % len(COVER_INKS)]
    image = Image.new("RGB", (1400, 1400), sheet)
    draw = ImageDraw.Draw(image)
    font_path = Path(__file__).resolve().parent / "static" / "fonts" / "cover-bold.ttf"
    for size in (136, 112, 92):
        try:
            font = ImageFont.truetype(str(font_path), size)
        except OSError:
            font = ImageFont.load_default(size)
        lines = _wrap_to(draw, title, font, 1220)
        if len(lines) <= 4:
            break
    y = 84
    for line in lines[:5]:
        draw.text((90, y), line, fill=ink, font=font)
        y += int(size * 1.08)
    top = max(y + 70, 620)
    turns = list(shape or []) or [["h", 5, 0], ["g", 3, 0], ["h", 4, 0]]
    # More than a dozen bars turn to mush at thumbnail size, so show how the episode opens.
    turns = turns[:12]
    longest = max(length for _, length, _ in turns) or 1
    pitch = (1400 - 90 - top) / len(turns)
    for index, (speaker, length, _) in enumerate(turns):
        width = 260 + 860 * (length / longest)
        bar_top = top + index * pitch
        bar = (bar_top, bar_top + max(8, pitch * 0.72))
        if speaker == "g":
            draw.rectangle((1400 - width, bar[0], 1400, bar[1]), fill=second)
        else:
            draw.rectangle((0, bar[0], width, bar[1]), fill=ink)
    ensure_parent(path)
    image.save(path, "PNG")


def tag_episode(path: Path, title: str, artist: str, chapters: list[dict], cover: Path | None, duration: float) -> None:
    """Write the title, cover, and chapter marks into the MP3."""
    from mutagen.id3 import APIC, CHAP, CTOC, CTOCFlags, Encoding, ID3, ID3NoHeaderError, TALB, TIT2, TPE1

    try:
        tags = ID3(path)
    except ID3NoHeaderError:
        tags = ID3()
    tags.delall("TIT2")
    tags.delall("TPE1")
    tags.delall("TALB")
    tags.delall("APIC")
    tags.delall("CHAP")
    tags.delall("CTOC")
    tags.add(TIT2(encoding=Encoding.UTF8, text=title or "Readcast"))
    tags.add(TPE1(encoding=Encoding.UTF8, text=artist or "Readcast"))
    tags.add(TALB(encoding=Encoding.UTF8, text="Readcast"))
    if cover is not None and cover.exists():
        tags.add(APIC(encoding=Encoding.UTF8, mime="image/png", type=3, desc="Cover", data=cover.read_bytes()))
    element_ids = []
    total_ms = max(0, int(float(duration or 0) * 1000))
    for index, chapter in enumerate(chapters or []):
        element = f"ch{index}"
        start = int(float(chapter.get("start") or 0) * 1000)
        if index + 1 < len(chapters):
            end = int(float(chapters[index + 1].get("start") or 0) * 1000)
        else:
            end = max(start + 1, total_ms)
        tags.add(
            CHAP(
                element_id=element,
                start_time=start,
                end_time=end,
                start_offset=0,
                end_offset=0,
                sub_frames=[TIT2(encoding=Encoding.UTF8, text=str(chapter.get("title") or "Section"))],
            )
        )
        element_ids.append(element)
    if element_ids:
        tags.add(CTOC(element_id="toc", flags=CTOCFlags.TOP_LEVEL | CTOCFlags.ORDERED, child_element_ids=element_ids, sub_frames=[]))
    tags.save(path)


def chapters_document(chapters: list[dict]) -> dict:
    return {
        "version": "1.2.0",
        "chapters": [
            {"startTime": float(chapter.get("start") or 0), "title": str(chapter.get("title") or "Section")}
            for chapter in chapters or []
        ],
    }


def _rfc822(value: str) -> str:
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return ""
    return format_datetime(parsed)


def rss_xml(origin: str, media_base: str, episodes: list[dict]) -> str:
    """A podcast feed. The channel link is the plain site address; every media link carries the private feed secret via media_base."""
    items = []
    for episode in episodes:
        episode_id = episode["id"]
        title = xml.escape(episode.get("title") or "Untitled")
        description = xml.escape(episode.get("description") or "")
        pub = _rfc822(episode.get("created") or "")
        length = int(episode.get("bytes") or 0)
        items.append(
            "\n".join(
                [
                    "<item>",
                    f"<title>{title}</title>",
                    f"<description>{description}</description>",
                    f'<guid isPermaLink="false">{xml.escape(episode_id)}</guid>',
                    f"<pubDate>{xml.escape(pub)}</pubDate>" if pub else "",
                    f'<enclosure url="{xml.escape(media_base)}/episodes/{episode_id}/audio" type="audio/mpeg" length="{length}"/>',
                    f'<itunes:image href="{xml.escape(media_base)}/episodes/{episode_id}/cover"/>',
                    f'<podcast:chapters url="{xml.escape(media_base)}/episodes/{episode_id}/chapters.json" type="application/json+chapters"/>',
                    "</item>",
                ]
            )
        )
    body = "\n".join(item for item in items if item)
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<rss version="2.0" xmlns:itunes="http://www.itunes.com/dtds/podcast-1.0.dtd" '
        'xmlns:podcast="https://podcastindex.org/namespace/1.0">\n'
        "<channel>\n"
        "<title>Readcast</title>\n"
        f"<link>{xml.escape(origin)}/</link>\n"
        "<description>Episodes recorded on this machine.</description>\n"
        "<language>en</language>\n"
        f"{body}\n"
        "</channel>\n</rss>\n"
    )

"""Serving files: the page, static assets, audio with ranges, covers, chapters and the feed."""

from __future__ import annotations

import hashlib
import json
import os
import re
import uuid
from pathlib import Path
from urllib.parse import unquote

from pdf_podcast.store import (
    DamagedFile,
    account_scope,
    ensure_parent,
    episode_dir,
    episode_lock,
    episode_shape,
    list_episodes,
    load_meta,
    load_recorded,
    load_script,
    load_sources,
)

PORT = 8020
STATIC = Path(__file__).resolve().parent / "static"
STATIC_TYPES = {
    ".css": "text/css; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".woff2": "font/woff2",
    ".svg": "image/svg+xml",
}
# The cover's file name says what it shows (see ensure_cover). Bump the prefix when the design changes.
COVER_PREFIX = "cover-3-"


def static_version() -> str:
    """A short fingerprint of the scripts and styles. Pages put it in their links, so when a file changes its address
    changes, and a cache that keeps files for hours (Cloudflare does) can't pair a new page with an old script."""
    digest = hashlib.sha1()
    for path in sorted(STATIC.iterdir()):
        if path.suffix in (".js", ".css"):
            stat = path.stat()
            digest.update(f"{path.name}:{stat.st_mtime_ns}:{stat.st_size};".encode())
    return digest.hexdigest()[:10]


def versioned(page: str) -> str:
    return page.replace("{{V}}", static_version())


class MediaMixin:
    """File and feed responders. Mixed into the request handler, which supplies _json, _error and the HTTP plumbing."""

    def _base(self) -> str:
        host = self.headers.get("Host") or f"127.0.0.1:{PORT}"
        if not re.fullmatch(r"[A-Za-z0-9.:_\[\]-]+", host):
            host = f"127.0.0.1:{PORT}"
        scheme = "https" if self._is_https() else "http"
        return f"{scheme}://{host}"

    def _feed_request(self, path: str) -> None:
        """/feed/<secret>/...: answers without a session, and with 404 for anything that is not exactly right.
        The secret says whose feed it is, so only that account's episodes can be reached through it."""
        parts = path.split("/")  # "", "feed", secret, ...
        try:
            account = None
            if path != "/podcast.xml" and len(parts) >= 4 and parts[1] == "feed":
                account = self._auth().accounts.by_feed_secret(parts[2])
            if account is None:
                raise LookupError
            with account_scope(account["id"]):
                self._feed_page(parts[2], parts[3:])
        except (LookupError, ValueError):
            self._error(404, "Not found.")

    def _feed_page(self, secret: str, tail: list[str]) -> None:
        if tail == ["podcast.xml"]:
            self._feed(secret)
            return
        if len(tail) == 3 and tail[0] == "episodes" and tail[2] in ("audio", "cover", "chapters.json"):
            episode_id, kind = tail[1], tail[2]
            if not (episode_dir(episode_id) / "episode.mp3").exists():
                raise LookupError
            {"audio": self._audio, "cover": self._cover, "chapters.json": self._chapters}[kind](episode_id)
            return
        raise LookupError

    def _feed(self, secret: str) -> None:
        from pdf_podcast.publish import rss_xml

        rows = []
        for row in list_episodes():
            if not row.get("audio"):
                continue
            try:
                script = load_script(row["id"]) or {}
            except DamagedFile:  # one damaged script never takes the feed down; the shelf title stands (BUG-027)
                script = {}
            audio = episode_dir(row["id"]) / "episode.mp3"
            rows.append(
                {
                    "id": row["id"],
                    "title": script.get("title") or row.get("title") or "Untitled",
                    "description": script.get("dek") or "",
                    "created": row.get("created") or "",
                    "bytes": audio.stat().st_size,
                }
            )
        origin = self._base()
        body = rss_xml(origin, f"{origin}/feed/{secret}", rows).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/rss+xml; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "private")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _cover(self, episode_id: str) -> None:
        data = ensure_cover(episode_id)
        self.send_response(200)
        self.send_header("Content-Type", "image/png")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "private, max-age=31536000")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(data)

    def _chapters(self, episode_id: str) -> None:
        from pdf_podcast.publish import chapters_document

        meta = load_meta(episode_id)
        self._json(200, chapters_document(meta.get("chapters") or []))

    def _static(self, name: str) -> None:
        path = (STATIC / unquote(name)).resolve()
        content_type = STATIC_TYPES.get(path.suffix)
        if content_type is None or not path.is_relative_to(STATIC):
            self._error(404, "Not found.")
            return
        self._file(path, content_type, public=True)

    def _file_cache(self, path: Path, public: bool) -> str:
        if public:  # /static/: the only thing that may be stored by anyone
            return "max-age=31536000" if path.suffix == ".woff2" else "no-cache"
        return "private, max-age=31536000" if path.suffix == ".png" else "private, no-cache"

    def _file(self, path: Path, content_type: str, public: bool = False) -> None:
        if not path.exists():
            self._error(404, "Missing page.")
            return
        data = path.read_bytes()
        if path.suffix == ".html":
            key, role = self._account_meta()
            page = versioned(data.decode("utf-8")).replace("{{ACCOUNT_KEY}}", key).replace("{{ACCOUNT_ROLE}}", role)
            data = page.encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", self._file_cache(path, public))
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(data)

    def _audio(self, episode_id: str) -> None:
        path = episode_dir(episode_id) / "episode.mp3"
        try:
            handle = path.open("rb")
        except FileNotFoundError:
            self._error(404, "No audio yet.")
            return
        self._send_audio(handle, os.fstat(handle.fileno()).st_size, (load_script(episode_id) or {}).get("title"))

    def _send_audio(self, handle, size: int, title: str | None) -> None:
        """Stream an open MP3 with ranges, then close it. The caller has already checked who may hear it."""
        with handle:
            span = parse_range(self.headers.get("Range"), size)
            filename = "".join(ch if ch.isascii() and ch.isalnum() or ch in " -_" else "-" for ch in title or "episode").strip() or "episode"
            start, end = span if span else (0, size - 1)
            length = max(0, end - start + 1)
            self.send_response(206 if span else 200)
            self.send_header("Content-Type", "audio/mpeg")
            self.send_header("Content-Length", str(length))
            self.send_header("Accept-Ranges", "bytes")
            self.send_header("Cache-Control", "private")
            self.send_header("Content-Disposition", f'inline; filename="{filename}.mp3"')
            if span:
                self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
            self.end_headers()
            if self.command == "HEAD":
                return
            handle.seek(start)
            remaining = length
            while remaining > 0:
                block = handle.read(min(65_536, remaining))
                if not block:
                    break
                self.wfile.write(block)
                remaining -= len(block)


def ensure_cover(episode_id: str) -> bytes:
    """The PNG cover for what the episode is now. Its file name holds a key of the title, the source kinds and the recorded
    shape, so a title changed any way at all gets a new cover, and the old one is deleted. Whole bytes are returned
    from under the episode's lock, so no reader sees a half-written or just-deleted file."""
    from pdf_podcast.publish import write_cover

    with episode_lock(episode_id):
        folder = episode_dir(episode_id)
        meta = load_meta(episode_id)
        script = load_script(episode_id) or {}
        kinds = []
        for source in load_sources(episode_id):
            kind = str(source.get("kind") or "")
            if kind and kind not in kinds:
                kinds.append(kind)
        title = script.get("title") or meta.get("title") or "Readcast"
        shape = episode_shape(load_recorded(episode_id))
        key = hashlib.sha1(json.dumps([title, kinds, shape], ensure_ascii=False).encode()).hexdigest()[:12]
        path = folder / f"{COVER_PREFIX}{key}.png"
        if not path.exists():
            ensure_parent(path)
            tmp = folder / f".tmp-cover-{uuid.uuid4().hex}.png"
            try:
                write_cover(tmp, title, kinds, shape, episode_id)
                os.replace(tmp, path)
            finally:
                tmp.unlink(missing_ok=True)
            for other in folder.glob("cover-*.png"):
                if other != path:
                    other.unlink(missing_ok=True)
        return path.read_bytes()


def _split_episode(path: str) -> tuple[str | None, str]:
    prefix = "/api/episodes/"
    if not path.startswith(prefix):
        return None, ""
    rest = path[len(prefix) :]
    episode_id, _, tail = rest.partition("/")
    return episode_id, ("/" + tail) if tail else ""


def parse_range(header: str | None, size: int) -> tuple[int, int] | None:
    """Inclusive (start, end) for one satisfiable bytes range. None means serve the whole file."""
    spec = (header or "").strip()
    if not spec.startswith("bytes="):
        return None
    body = spec[len("bytes=") :]
    start_text, sep, end_text = body.partition("-")
    if not sep or "," in body:
        return None
    try:
        if not start_text:
            if not end_text:
                return None
            suffix = int(end_text)
            if suffix <= 0:
                return None
            return (max(0, size - suffix), size - 1)
        start = int(start_text)
        end = int(end_text) if end_text else size - 1
    except ValueError:
        return None
    end = min(end, size - 1)
    if start > end:
        return None
    return (start, end)

"""The public side of sharing: /s/<token> and what is under it. Mixed into the request handler.

Nothing here reads the session. The token alone says which episode, and only that one is reachable: the page, its audio,
its cover and its transcript. Every other case (a wrong, stopped or malformed token, an extra path, an episode id anywhere)
gets the one gone page, so nobody can tell the cases apart."""

from __future__ import annotations

import hashlib
import html
import json
import math
import re
import time
from datetime import date
from urllib.parse import parse_qs, urlparse

from pdf_podcast import listens, media, takes
from pdf_podcast.store import account_scope, episode_dir, load_meta, load_script
from pdf_podcast.voices import get_voice

TOKEN = re.compile(r"[A-Za-z0-9_-]{32}")
DUMMY = "A" * 32  # a malformed token still goes through the same lookup, with the same length
KINDS = ("audio", "cover", "transcript")
HEX32 = re.compile(r"[a-f0-9]{32}")  # an episode id: never allowed anywhere in a share address
TAKE = re.compile(r"[a-f0-9]{12}")
PLAY = re.compile(r"[A-Za-z0-9_-]{22}")
REPORT_KEYS = {"take", "play", "listened", "heard"}
REPORT_LIMIT = 1024  # bytes: a report is four small fields
PLACEHOLDER = re.compile(r"\{\{(TITLE|DESCRIPTION|IMAGE|BASE|PLACE)\}\}")
GONE = "This link doesn't work any more. Ask the person who sent it for a new one."
HEADERS = (("Cache-Control", "no-store"), ("X-Robots-Tag", "noindex"), ("Referrer-Policy", "no-referrer"))


class _Gone(Exception):
    pass


def _name(voice_id: str | None) -> str:
    try:
        return get_voice(voice_id or "")["name"]
    except ValueError:
        return "Host"


def _listen_shaped(parts: list[str]) -> bool:
    return len(parts) == 4 and parts[:2] == ["", "s"] and parts[3] == "listen"


def _report(body: bytes):
    """The four fields of a listening report, or None when anything is off. Strict: exact keys, no booleans, finite numbers."""
    try:
        data = json.loads(body.decode("utf-8"))
    except (ValueError, RecursionError):
        return None
    if not isinstance(data, dict) or set(data) != REPORT_KEYS:
        return None
    take, play = data["take"], data["play"]
    if not (isinstance(take, str) and TAKE.fullmatch(take) and isinstance(play, str) and PLAY.fullmatch(play)):
        return None
    for name in ("listened", "heard"):
        value = data[name]
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not (0 <= value <= 1e7) or not math.isfinite(value):
            return None
    return take, play, float(data["listened"]), float(data["heard"])


class SharePageMixin:
    _sharing = False

    def _share_not_allowed(self, raw: str = "") -> None:
        parts = raw.split("/")
        body = b'{"error":"Not allowed."}'
        self.send_response(405)
        self.send_header("Allow", "POST" if _listen_shaped(parts) else "GET, HEAD")
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _share_listen(self, raw: str) -> None:
        """POST /s/<token>/listen: one listening report. 204 whether it was counted or ignored; the gone page for a bad link."""
        parts = raw.split("/")
        if not _listen_shaped(parts):
            self._share_not_allowed(raw)
            return
        length = self.headers.get("Content-Length") or ""
        if self.headers.get("Transfer-Encoding") or not length.isascii() or not length.isdigit():
            self.close_connection = True
            self._error(400, "That report could not be read.")
            return
        if int(length) > REPORT_LIMIT:
            self.close_connection = True
            self._error(413, "That report is too large.")
            return
        body = self.rfile.read(int(length))
        auth = self._auth()
        token = parts[2] if TOKEN.fullmatch(parts[2]) else None
        found = auth.shares.lookup(token or DUMMY, auth.accounts)  # the same work as a GET, whatever the answer
        if token is None or found is None or HEX32.search(urlparse(self.path).query) or HEX32.search(raw):
            self._gone()
            return
        account, episode = found
        with account_scope(account):
            if not (episode_dir(episode) / "episode.mp3").exists():
                self._gone()
                return
            report = _report(body)
            if report is None:
                self._error(400, "That report could not be read.")
                return
            take, play, listened, heard = report
            current = takes.current_light(episode)  # never the episode lock: a busy recording must not slow a share page
            if current is None:
                self._gone()
                return
            if take == current[0]:
                listens.record(auth.shares.dir, token, take, current[1], play, listened, heard, time.time(), date.today().isoformat())
        self.send_response(204)
        self.end_headers()

    def _gone(self) -> None:
        body = media.versioned((media.STATIC / "gone.html").read_text(encoding="utf-8")).replace("{{MESSAGE}}", html.escape(GONE)).encode()
        self.send_response(404)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _share_request(self, path: str) -> None:
        """path is the raw address up to the first ?, exactly as sent."""
        parts = path.split("/")  # "", "s", token[, kind]
        shaped = parts[:2] == ["", "s"] and len(parts) in (3, 4) and (len(parts) == 3 or parts[3] in KINDS)
        token = parts[2] if shaped and TOKEN.fullmatch(parts[2]) else None
        query = urlparse(self.path).query
        auth = self._auth()
        found = auth.shares.lookup(token or DUMMY, auth.accounts)  # always the same work, whatever the path
        if token is None or found is None or HEX32.search(query) or HEX32.search(path):
            self._gone()
            return
        account, episode = found
        try:
            with account_scope(account):
                if not (episode_dir(episode) / "episode.mp3").exists():
                    raise _Gone
                kind = parts[3] if len(parts) == 4 else ""
                {"": self._share_page, "audio": self._share_audio, "cover": self._share_cover, "transcript": self._share_transcript}[kind](episode, token, query)
        except (_Gone, ValueError, LookupError):
            self._gone()

    def _share_page(self, episode: str, token: str, query: str) -> None:
        meta = load_meta(episode)
        script = load_script(episode) or {}
        title = script.get("title") or meta.get("title") or "Episode"
        dek = script.get("dek") or ""
        base = self._public_base()
        page = media.versioned((media.STATIC / "share.html").read_text(encoding="utf-8"))
        values = {
            "TITLE": title,
            "DESCRIPTION": dek,
            "IMAGE": f"{base}/s/{token}/cover",
            "BASE": f"/s/{token}",
            "PLACE": hashlib.sha256(token.encode()).hexdigest()[:12],
        }
        page = PLACEHOLDER.sub(lambda m: html.escape(str(values[m.group(1)]), quote=True), page)  # one pass: a title can't expand another placeholder
        body = page.encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _share_transcript(self, episode: str, token: str, query: str) -> None:
        snap = takes.snapshot(episode)
        if snap is None:
            raise _Gone
        take, recorded = snap["take"], snap["recorded"]
        script = load_script(episode) or {}
        names = recorded.get("names") or {}
        data = {
            "take": take["id"],
            "title": script.get("title") or load_meta(episode).get("title") or "Episode",
            "dek": script.get("dek") or "",
            "duration": take.get("duration") or 0,
            "chapters": take.get("chapters") or [],
            "cues": take.get("cues") or [],
            "turns": [{"speaker": t.get("speaker"), "section": t.get("section"), "text": t.get("text")} for t in recorded.get("turns") or []],
            "names": {"host": names.get("host") or _name(take.get("host_voice")), "guest": names.get("guest") or _name(take.get("guest_voice"))},
            "words": snap["words"] or {"turns": []},
        }
        self._json(200, data)

    def _share_audio(self, episode: str, token: str, query: str) -> None:
        wanted = (parse_qs(query).get("take") or [None])[0]
        if wanted is not None and not TAKE.fullmatch(wanted):
            raise _Gone
        title = (load_script(episode) or {}).get("title")  # before the file is open, so a failure here can't leak the handle
        opened = takes.open_audio(episode, wanted)
        if opened is None and wanted is None:
            raise _Gone  # the episode went away while this request ran
        if opened is None:
            self._error(404, "That recording was replaced.")
            return
        handle, size = opened
        self._send_audio(handle, size, title)

    def _share_cover(self, episode: str, token: str, query: str) -> None:
        self._cover(episode)

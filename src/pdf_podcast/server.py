"""Local page for turning a PDF into a podcast."""

from __future__ import annotations

import argparse
import json
import os
import sys
import threading
import traceback
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

from pdf_podcast.extract import extract_pdf
from pdf_podcast.providers import DEFAULT_MODEL, ProviderError, complete, list_models
from pdf_podcast.script import (
    JOBS,
    SECTION_SCHEMA,
    SECTION_SYSTEM,
    canonical_section,
    cast_for,
    parse_script,
    section_prompt,
    splice_section,
    validate_script,
    write_script,
)
from pdf_podcast.store import (
    archive_script,
    delete_episode,
    ensure_sources,
    episode_dir,
    backfill_duration,
    backfill_is_script,
    interrupt_stuck,
    episode_shape,
    list_episodes,
    list_script_versions,
    load_cards,
    load_meta,
    load_recorded,
    load_script,
    load_sources,
    new_id,
    public_view,
    restore_script,
    save_cards,
    save_extract,
    save_meta,
    save_recorded,
    save_script,
    save_sources,
    source_from_extract,
)
from pdf_podcast.voices import DEFAULT_GUEST, DEFAULT_HOST, VOICES, get_voice, voice_label

HOST = "127.0.0.1"
PORT = 8020
MAX_PDF = 40_000_000
_BUSY: set[str] = set()
_CANCEL: set[str] = set()
_BUSY_LOCK = threading.Lock()
STATIC = Path(__file__).resolve().parent / "static"
STATIC_TYPES = {
    ".css": "text/css; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".woff2": "font/woff2",
    ".svg": "image/svg+xml",
}
# The name changes when the cover design does, so older artwork is redrawn.
COVER = "cover-2.png"


class _Cancelled(Exception):
    """Raised inside a worker when the episode was stopped on purpose."""


def _audio_exists(episode_id: str) -> bool:
    return (episode_dir(episode_id) / "episode.mp3").exists()


def _raise_if_cancelled(episode_id: str) -> None:
    with _BUSY_LOCK:
        if episode_id in _CANCEL:
            raise _Cancelled()


def _clear_cancel(episode_id: str) -> None:
    with _BUSY_LOCK:
        _CANCEL.discard(episode_id)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _update(episode_id: str, **fields) -> None:
    meta = load_meta(episode_id)
    meta.update(fields)
    save_meta(episode_id, meta)


def _claim(episode_id: str) -> bool:
    with _BUSY_LOCK:
        if episode_id in _BUSY:
            return False
        _BUSY.add(episode_id)
        return True


def _release(episode_id: str) -> None:
    with _BUSY_LOCK:
        _BUSY.discard(episode_id)


def _run_script(episode_id: str, model: str, job: str, minutes: int, focus: str, record: dict | None = None) -> None:
    """Write the script. With record, go straight on to the audio under the same claim."""
    recording = False
    try:
        sources = load_sources(episode_id)

        def on_status(message: str) -> None:
            _raise_if_cancelled(episode_id)
            _update(episode_id, status="scripting", message=message, error="")

        script, cards = write_script(
            sources,
            model,
            job,
            minutes,
            focus,
            f"ses_pdfpodcast_{episode_id}",
            on_status,
        )
        save_cards(episode_id, cards)
        archive_script(episode_id)
        save_script(episode_id, script)
        _update(
            episode_id,
            status="script_ready",
            message=f"Script ready, {script['words']} spoken words.",
            error="",
            title=script["title"],
            mode=script["mode"],
            job=job,
        )
        if record is not None:
            _raise_if_cancelled(episode_id)
            recording = True
    except _Cancelled:
        if load_script(episode_id) is None:
            status, note = "ready", "Stopped. Nothing was overwritten."
        elif _audio_exists(episode_id):
            status, note = "done", "Stopped. The old script and audio are untouched."
        else:
            status, note = "script_ready", "Stopped. The old script is untouched."
        _update(episode_id, status=status, message=note, error="")
    except Exception as exc:
        if getattr(exc, "cards", None):
            save_cards(episode_id, exc.cards)
        _update(episode_id, status="error", message="", error=str(exc))
        traceback.print_exc()
    finally:
        if not recording:
            _release(episode_id)
            _clear_cancel(episode_id)
    if recording:
        _run_render(episode_id, record["host_voice"], record["guest_voice"], record["speed"], record["music"])


def _finish_audio(episode_id: str, script: dict, chapters: list[dict]):
    """Cover art and ID3 tags. A failure here leaves the recording in place."""
    from pdf_podcast.publish import tag_episode, write_cover

    folder = episode_dir(episode_id)
    kinds = []
    for source in load_sources(episode_id):
        kind = str(source.get("kind") or "")
        if kind and kind not in kinds:
            kinds.append(kind)
    cover = folder / COVER
    title = script.get("title") or "Readcast"
    write_cover(cover, title, kinds, episode_shape(script), episode_id)
    cues = []
    clean = []
    for chapter in chapters:
        cues.extend(chapter.get("turns") or [])
        clean.append({"title": chapter.get("title") or "Section", "start": chapter.get("start") or 0})
    duration = float(cues[-1]["end"]) if cues else 0
    tag_episode(folder / "episode.mp3", title, script.get("author") or "", clean, cover, duration)
    return clean, cues, duration


def _run_render(episode_id: str, host_voice: str, guest_voice: str, speed: float, music: bool = False) -> None:
    try:
        _update(
            episode_id,
            status="rendering",
            message="Loading Kokoro.",
            error="",
            host_voice=host_voice,
            guest_voice=guest_voice,
            speed=speed,
            music=music,
            progress={},
        )
        script = load_script(episode_id)
        if not script:
            raise ProviderError("Write a script before rendering audio.")
        included = [source for source in load_sources(episode_id) if source.get("included", True)]
        script["author"] = next((source.get("author") or "" for source in included if source.get("author")), "")
        folder = episode_dir(episode_id)

        def on_turn(done: int, total: int) -> None:
            _raise_if_cancelled(episode_id)
            _update(
                episode_id,
                status="rendering",
                message=f"Speaking turn {done} of {total}.",
                error="",
                progress={"done": done, "total": total},
            )

        from pdf_podcast.mix import render_episode
        from pdf_podcast.timing import save_words

        chapters = render_episode(
            script,
            host_voice,
            guest_voice,
            speed,
            folder / "episode.wav",
            folder / "episode.mp3",
            on_turn,
            music=music,
            on_words=lambda cues, words: save_words(folder, cues, words),
        )
        save_recorded(episode_id, script)
        try:
            clean, cues, duration = _finish_audio(episode_id, script, chapters)
        except Exception:
            traceback.print_exc()
            cues = []
            clean = []
            for chapter in chapters:
                cues.extend(chapter.get("turns") or [])
                clean.append({"title": chapter.get("title") or "Section", "start": chapter.get("start") or 0})
            duration = float(cues[-1]["end"]) if cues else 0
        _update(
            episode_id,
            status="done",
            message="Episode is ready.",
            error="",
            chapters=clean,
            cues=cues,
            duration=duration,
            music=music,
            progress={},
        )
    except _Cancelled:
        had_audio = _audio_exists(episode_id)
        _update(
            episode_id,
            status="done" if had_audio else "script_ready",
            message="Stopped. " + ("The last recording is still here." if had_audio else "No audio was written."),
            error="",
            progress={},
        )
    except Exception as exc:
        _update(episode_id, status="error", message="", error=str(exc), progress={})
        traceback.print_exc()
    finally:
        _release(episode_id)
        _clear_cancel(episode_id)


def _run_section(episode_id: str, section: str) -> None:
    try:
        script = load_script(episode_id)
        cards = load_cards(episode_id)
        if not script or not cards:
            raise ProviderError("Write the script first, so the notes exist.")
        section = canonical_section(section)
        current = [turn for turn in script["turns"] if canonical_section(turn["section"]) == section]
        if not current:
            raise ProviderError(f"No turns belong to {section!r}.")

        def on_status(message: str) -> None:
            _raise_if_cancelled(episode_id)
            _update(episode_id, status="scripting", message=message, error="")

        on_status(f"Rewriting {section}.")
        meta = load_meta(episode_id)
        user = section_prompt(
            script.get("job") or "deep",
            script.get("mode") or "solo",
            script.get("minutes") or 14,
            meta.get("focus") or "",
            section,
            cards,
            current,
        )

        def _shape(data):
            if isinstance(data.get("turns"), list):
                return data["turns"]
            if data.get("text") and data.get("speaker"):
                return [data]
            raise ProviderError('Return one JSON object with a single key "turns", an array of turn objects.')

        new_turns = _complete_json_retry(
            script.get("model") or DEFAULT_MODEL,
            SECTION_SYSTEM,
            user,
            SECTION_SCHEMA,
            f"ses_pdfpodcast_{episode_id}_section",
            validate=_shape,
        )
        updated = splice_section(script, section, new_turns, script.get("mode") or "solo")
        archive_script(episode_id)
        save_script(episode_id, updated)
        has_audio = _audio_exists(episode_id)
        _update(
            episode_id,
            title=updated["title"],
            status="done" if has_audio else "script_ready",
            message=f"{section} rewritten. Record again to hear it." if has_audio else f"{section} rewritten.",
            error="",
        )
    except _Cancelled:
        if load_script(episode_id) is None:
            status, note = "ready", "Stopped. Nothing was overwritten."
        elif _audio_exists(episode_id):
            status, note = "done", "Stopped. The old script and audio are untouched."
        else:
            status, note = "script_ready", "Stopped. The old script is untouched."
        _update(episode_id, status=status, message=note, error="")
    except Exception as exc:
        _update(episode_id, status="error", message="", error=str(exc))
        traceback.print_exc()
    finally:
        _release(episode_id)
        _clear_cancel(episode_id)


def _import_script(episode_id: str, source: dict) -> None:
    """Make this source the script, word for word. The script it replaces is kept."""
    from pdf_podcast.import_script import read_aloud, read_script

    fallback = str(source.get("title") or "")
    if ":" in fallback[:30]:
        fallback = ""  # a pasted script is titled by its first line, which is somebody talking
    text = str(source.get("text") or "")
    labelled = read_script(text, fallback)
    script = labelled or read_aloud(text, fallback)
    if script is None:
        raise ValueError("There are no words to read in that source.")
    extra = script.pop("extra_speakers")
    script["minutes"] = max(1, round(script["words"] / 150))
    script["job"] = "discussion" if script["mode"] == "duo" else "deep"
    archive_script(episode_id)
    save_script(episode_id, script)
    names = " and ".join(script["names"][role] for role in ("host", "guest") if role in script["names"])
    message = f"Read as a finished script: {names}, {len(script['turns'])} lines."
    if labelled is None:
        message = f"Set to be read word for word, {len(script['turns'])} lines."
    if extra:
        message += f" Only two voices are available, so {', '.join(extra)} will share the second one."
    _update(
        episode_id,
        title=script["title"],
        mode=script["mode"],
        job=script["job"],
        status="done" if _audio_exists(episode_id) else "script_ready",
        message=message,
        error="",
    )


def _complete_json_retry(
    model_id: str,
    system: str,
    user: str,
    schema: dict,
    session_id: str,
    validate=None,
) -> dict:
    last_error: Exception | None = None
    for attempt in range(2):
        prompt = user
        if last_error is not None:
            prompt += f"\n\nYour previous reply was rejected: {last_error}\nReturn only the JSON object."
        raw = complete(model_id, system, prompt, schema, session_id)
        try:
            data = parse_script(raw)
            return validate(data) if validate is not None else data
        except ProviderError as exc:
            last_error = exc
            if attempt == 1:
                raise
    raise ProviderError("The model did not return usable JSON.")


class Handler(BaseHTTPRequestHandler):
    server_version = "Readcast/0.1"

    def log_message(self, fmt: str, *args) -> None:
        sys.stderr.write("%s %s\n" % (self.address_string(), fmt % args))

    def _json(self, code: int, payload) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _error(self, code: int, message: str) -> None:
        self._json(code, {"error": message})

    def _read_body(self, limit: int) -> bytes:
        length = int(self.headers.get("Content-Length") or 0)
        if length < 0 or length > limit:
            raise ValueError(f"Request is larger than {limit} bytes.")
        return self.rfile.read(length) if length else b""

    def _read_json(self) -> dict:
        raw = self._read_body(2_000_000)
        if not raw:
            return {}
        data = json.loads(raw.decode())
        if not isinstance(data, dict):
            raise ValueError("Expected a JSON object.")
        return data

    def do_GET(self) -> None:
        path = urlparse(self.path).path
        try:
            if path in ("/", "/index.html"):
                self._file(STATIC / "index.html", "text/html; charset=utf-8")
                return
            if path.startswith("/static/"):
                self._static(path[len("/static/") :])
                return
            if path == "/api/options":
                self._json(200, {"models": list_models(), "voices": [{**v, "label": voice_label(v)} for v in VOICES], "default_model": DEFAULT_MODEL, "default_host": DEFAULT_HOST, "default_guest": DEFAULT_GUEST})
                return
            if path == "/api/episodes":
                self._json(200, {"episodes": list_episodes()})
                return
            if path == "/podcast.xml":
                self._feed()
                return
            episode_id, rest = _split_episode(path)
            if episode_id and rest == "":
                self._json(200, public_view(episode_id))
                return
            if episode_id and rest == "/audio":
                self._audio(episode_id)
                return
            if episode_id and rest == "/words":
                from pdf_podcast.timing import load_words

                load_meta(episode_id)
                self._json(200, load_words(episode_id))
                return
            if episode_id and rest == "/cover":
                self._cover(episode_id)
                return
            if episode_id and rest == "/chapters.json":
                self._chapters(episode_id)
                return
            if episode_id and rest == "/scripts":
                self._json(200, {"versions": list_script_versions(episode_id)})
                return
            self._error(404, "Not found.")
        except ValueError as exc:
            self._error(404, str(exc))
        except Exception as exc:
            self._error(500, str(exc))

    def do_HEAD(self) -> None:
        path = urlparse(self.path).path
        try:
            if path in ("/", "/index.html"):
                self._file(STATIC / "index.html", "text/html; charset=utf-8")
                return
            episode_id, rest = _split_episode(path)
            if episode_id and rest == "/audio":
                self._audio(episode_id)
                return
            self.send_error(404)
        except Exception:
            self.send_error(500)

    def do_POST(self) -> None:
        path = urlparse(self.path).path
        try:
            if path == "/api/episodes":
                self._create()
                return
            if path == "/api/episodes/link":
                self._create_link()
                return
            if path == "/api/preview-voice":
                self._preview_voice()
                return
            episode_id, rest = _split_episode(path)
            if episode_id and rest == "/script":
                self._start_script(episode_id)
                return
            if episode_id and rest == "/script/import":
                self._start_import(episode_id)
                return
            if episode_id and rest == "/script/section":
                self._start_section(episode_id)
                return
            if episode_id and rest.startswith("/scripts/") and rest.endswith("/restore"):
                self._restore_version(episode_id, rest.split("/")[2])
                return
            if episode_id and rest == "/sources":
                self._add_source(episode_id)
                return
            if episode_id and rest == "/render":
                self._start_render(episode_id)
                return
            if episode_id and rest == "/cancel":
                self._cancel(episode_id)
                return
            self._error(404, "Not found.")
        except ValueError as exc:
            self._error(400, str(exc))
        except json.JSONDecodeError:
            self._error(400, "The request was not JSON.")
        except Exception as exc:
            self._error(500, str(exc))

    def do_PUT(self) -> None:
        path = urlparse(self.path).path
        try:
            episode_id, rest = _split_episode(path)
            if episode_id and rest == "":
                self._rename(episode_id)
                return
            if episode_id and rest == "/sources":
                self._update_sources(episode_id)
                return
            if not episode_id or rest != "/script":
                self._error(404, "Not found.")
                return
            body = self._read_json()
            meta = load_meta(episode_id)
            with _BUSY_LOCK:
                busy = episode_id in _BUSY
            if busy:
                self._error(409, "This episode is working. Edit the script when it finishes.")
                return
            script = validate_script(body, meta.get("mode") or "duo")
            previous = load_script(episode_id) or {}
            script["words"] = len(" ".join(turn["text"] for turn in script["turns"]).split())
            script["model"] = previous.get("model") or meta.get("model")
            script["mode"] = meta.get("mode") or previous.get("mode")
            script["minutes"] = meta.get("minutes") or previous.get("minutes")
            script["job"] = previous.get("job") or meta.get("job") or "deep"
            for key in ("names", "imported"):
                if previous.get(key):
                    script[key] = previous[key]
            save_script(episode_id, script)
            has_audio = _audio_exists(episode_id)
            _update(
                episode_id,
                title=script["title"],
                status="done" if has_audio else "script_ready",
                error="",
                message="Script saved. Record again to put the changes in the audio." if has_audio else "Script saved.",
            )
            self._json(200, public_view(episode_id))
        except ValueError as exc:
            self._error(400, str(exc))
        except ProviderError as exc:
            self._error(400, str(exc))
        except json.JSONDecodeError:
            self._error(400, "The request was not JSON.")
        except Exception as exc:
            self._error(500, str(exc))

    def do_DELETE(self) -> None:
        path = urlparse(self.path).path
        try:
            episode_id, rest = _split_episode(path)
            if not episode_id or rest != "":
                self._error(404, "Not found.")
                return
            with _BUSY_LOCK:
                if episode_id in _BUSY:
                    self._error(409, "Stop this episode before deleting it.")
                    return
            delete_episode(episode_id)
            self._json(200, {"deleted": episode_id})
        except ValueError as exc:
            self._error(404, str(exc))
        except Exception as exc:
            self._error(500, str(exc))

    def _new_episode(self, extract: dict, filename: str) -> None:
        episode_id = new_id()
        episode_dir(episode_id).mkdir(parents=True, exist_ok=True)
        save_extract(episode_id, extract)
        save_sources(episode_id, [source_from_extract(extract, filename)])
        save_meta(
            episode_id,
            {
                "id": episode_id,
                "filename": filename,
                "created": _now(),
                "title": extract.get("title") or filename or "Untitled",
                "status": "ready",
                "message": "Text extracted.",
                "error": "",
                "model": DEFAULT_MODEL,
                "mode": "solo",
                "minutes": 14,
                "host_voice": DEFAULT_HOST,
                "guest_voice": DEFAULT_GUEST,
                "speed": 1.0,
                "music": False,
            },
        )
        self._adopt(episode_id)
        self._json(201, public_view(episode_id))

    def _adopt(self, episode_id: str) -> None:
        """A new episode that arrives as a finished script skips the writing."""
        source = load_sources(episode_id)[0]
        if source.get("is_script"):
            _import_script(episode_id, source)

    def _create(self) -> None:
        from pdf_podcast.ingest import ingest_upload, text_document

        content_type = (self.headers.get("Content-Type") or "").split(";")[0].strip().lower()
        if content_type == "application/json":
            body = self._read_json()
            text = str(body.get("text") or "").strip()
            if not text:
                raise ValueError("Paste some text.")
            title = str(body.get("title") or "Pasted text").strip()[:160] or "Pasted text"
            self._new_episode(text_document(title, text, "pasted.txt"), "pasted.txt")
            return
        query = parse_qs(urlparse(self.path).query)
        filename = os.path.basename(unquote((query.get("name") or ["document.pdf"])[0])) or "document.pdf"
        data = self._read_body(MAX_PDF)
        episode_id = new_id()
        folder = episode_dir(episode_id)
        folder.mkdir(parents=True, exist_ok=True)
        pdf_path = folder / "source.pdf" if filename.lower().endswith(".pdf") or data.startswith(b"%PDF") else None
        try:
            extract = ingest_upload(filename, data, pdf_path)
        except Exception:
            if not (folder / "meta.json").exists():
                import shutil
                shutil.rmtree(folder, ignore_errors=True)
            raise
        save_extract(episode_id, extract)
        save_sources(episode_id, [source_from_extract(extract, filename)])
        save_meta(
            episode_id,
            {
                "id": episode_id,
                "filename": filename,
                "created": _now(),
                "title": extract.get("title") or filename,
                "status": "ready",
                "message": "Text extracted.",
                "error": "",
                "model": DEFAULT_MODEL,
                "mode": "solo",
                "minutes": 14,
                "host_voice": DEFAULT_HOST,
                "guest_voice": DEFAULT_GUEST,
                "speed": 1.0,
                "music": False,
            },
        )
        self._adopt(episode_id)
        self._json(201, public_view(episode_id))

    def _create_link(self) -> None:
        from pdf_podcast.ingest import fetch_source

        body = self._read_json()
        extract = fetch_source(str(body.get("url") or ""))
        episode_id = new_id()
        episode_dir(episode_id).mkdir(parents=True, exist_ok=True)
        save_extract(episode_id, extract)
        source = extract.get("source") or ""
        save_sources(episode_id, [source_from_extract(extract, source)])
        save_meta(
            episode_id,
            {
                "id": episode_id,
                "filename": source,
                "created": _now(),
                "title": extract.get("title") or source or "Link",
                "status": "ready",
                "message": "Text extracted.",
                "error": "",
                "model": DEFAULT_MODEL,
                "mode": "solo",
                "minutes": 14,
                "host_voice": DEFAULT_HOST,
                "guest_voice": DEFAULT_GUEST,
                "speed": 1.0,
            },
        )
        self._json(201, public_view(episode_id))

    def _add_source(self, episode_id: str) -> None:
        load_meta(episode_id)
        sources = ensure_sources(episode_id)
        if len(sources) >= 8:
            raise ValueError("Leave some sources out. Eight is the limit for one episode.")
        content_type = (self.headers.get("Content-Type") or "").split(";")[0].strip().lower()
        if content_type == "application/json":
            from pdf_podcast.ingest import fetch_source, text_document

            body = self._read_json()
            pasted = str(body.get("text") or "").strip()
            if pasted:
                title = str(body.get("title") or "Pasted text").strip()[:160] or "Pasted text"
                extract = text_document(title, pasted, "pasted.txt")
                source = source_from_extract(extract, "pasted.txt")
            else:
                extract = fetch_source(str(body.get("url") or ""))
                source = source_from_extract(extract, extract.get("source") or "")
        else:
            from pdf_podcast.ingest import ingest_upload

            query = parse_qs(urlparse(self.path).query)
            filename = os.path.basename(unquote((query.get("name") or ["upload"])[0])) or "upload"
            data = self._read_body(MAX_PDF)
            pdf_path = None
            if filename.lower().endswith(".pdf") or data.startswith(b"%PDF"):
                pdf_path = episode_dir(episode_id) / f"{new_id()[:12]}.pdf"
            extract = ingest_upload(filename, data, pdf_path)
            source = source_from_extract(extract, filename)
        sources.append(source)
        save_sources(episode_id, sources)
        _update(episode_id, message="Source added. Write the script again to include it.")
        self._json(200, public_view(episode_id))

    def _update_sources(self, episode_id: str) -> None:
        body = self._read_json()
        if "focus" in body:
            _update(episode_id, focus=str(body.get("focus") or "")[:500])
        source_id = str(body.get("source_id") or "")
        if source_id:
            sources = ensure_sources(episode_id)
            match = next((source for source in sources if source.get("id") == source_id), None)
            if match is None:
                raise ValueError("Unknown source.")
            match["included"] = bool(body.get("included"))
            if not any(source.get("included", True) for source in sources):
                raise ValueError("Leave at least one source in this recording.")
            save_sources(episode_id, sources)
        self._json(200, public_view(episode_id))

    def _start_script(self, episode_id: str) -> None:
        body = self._read_json()
        model = str(body.get("model") or DEFAULT_MODEL)
        job = str(body.get("job") or "deep")
        if job not in JOBS:
            raise ValueError("Choose brief, deep dive, discussion, or debate.")
        minutes = int(body.get("minutes") or (3 if job == "brief" else 14))
        focus = str(body.get("focus") or "")[:500]
        record = body.get("record")
        if isinstance(record, dict):
            record = {
                "host_voice": get_voice(str(record.get("host_voice") or DEFAULT_HOST))["id"],
                "guest_voice": get_voice(str(record.get("guest_voice") or DEFAULT_GUEST))["id"],
                "speed": float(record.get("speed") or 1.0),
                "music": bool(record.get("music")),
            }
        else:
            record = None
        load_meta(episode_id)
        mode = cast_for(job, load_sources(episode_id))
        if not _claim(episode_id):
            self._error(409, "This episode is already working.")
            return
        _clear_cancel(episode_id)
        try:
            _update(
                episode_id,
                status="scripting",
                message="Reading each source.",
                error="",
                model=model,
                mode=mode,
                job=job,
                focus=focus,
                minutes=minutes,
            )
            threading.Thread(
                target=_run_script,
                args=(episode_id, model, job, minutes, focus, record),
                daemon=True,
            ).start()
        except Exception:
            _release(episode_id)
            raise
        self._json(202, public_view(episode_id))

    def _start_render(self, episode_id: str) -> None:
        body = self._read_json()
        host_voice = str(body.get("host_voice") or DEFAULT_HOST)
        guest_voice = str(body.get("guest_voice") or DEFAULT_GUEST)
        speed = float(body.get("speed") or 1.0)
        music = bool(body.get("music"))
        if load_script(episode_id) is None:
            raise ValueError("Write a script before rendering audio.")
        if not _claim(episode_id):
            self._error(409, "This episode is already working.")
            return
        _clear_cancel(episode_id)
        try:
            _update(
                episode_id,
                status="rendering",
                message="Starting Kokoro.",
                error="",
                host_voice=host_voice,
                guest_voice=guest_voice,
                speed=speed,
                music=music,
                progress={},
            )
            threading.Thread(
                target=_run_render,
                args=(episode_id, host_voice, guest_voice, speed, music),
                daemon=True,
            ).start()
        except Exception:
            _release(episode_id)
            raise
        self._json(202, public_view(episode_id))

    def _start_import(self, episode_id: str) -> None:
        source_id = str(self._read_json().get("source_id") or "")
        load_meta(episode_id)
        source = next((item for item in ensure_sources(episode_id) if item.get("id") == source_id), None)
        if source is None:
            raise ValueError("Unknown source.")
        if not _claim(episode_id):
            self._error(409, "This episode is already working.")
            return
        try:
            _import_script(episode_id, source)
        finally:
            _release(episode_id)
        self._json(200, public_view(episode_id))

    def _start_section(self, episode_id: str) -> None:
        section = str(self._read_json().get("section") or "").strip()[:80]
        if not section:
            raise ValueError("Name the section to rewrite.")
        if load_script(episode_id) is None:
            raise ValueError("Write a script before rewriting a section.")
        if not load_cards(episode_id):
            raise ValueError("The notes are missing. Write the script again first.")
        if not _claim(episode_id):
            self._error(409, "This episode is already working.")
            return
        _clear_cancel(episode_id)
        try:
            _update(episode_id, status="scripting", message=f"Rewriting {section}.", error="")
            threading.Thread(
                target=_run_section,
                args=(episode_id, section),
                daemon=True,
            ).start()
        except Exception:
            _release(episode_id)
            raise
        self._json(202, public_view(episode_id))

    def _restore_version(self, episode_id: str, raw_n: str) -> None:
        try:
            n = int(raw_n)
        except ValueError:
            raise ValueError("That version is not here.") from None
        if n < 1:
            raise ValueError("That version is not here.")
        script = restore_script(episode_id, n)
        has_audio = _audio_exists(episode_id)
        _update(
            episode_id,
            title=script.get("title") or load_meta(episode_id).get("title") or "",
            status="done" if has_audio else "script_ready",
            error="",
            message=f"Version {n} restored. Record again to put it in the audio." if has_audio else f"Version {n} restored.",
        )
        self._json(200, public_view(episode_id))

    def _preview_voice(self) -> None:
        body = self._read_json()
        voice_id = str(body.get("voice") or DEFAULT_HOST)
        speed = float(body.get("speed") or 1.0)
        voice = get_voice(voice_id)
        from pdf_podcast.speak import SAMPLE_RATE, synthesize

        text = f"This is {voice['name']}. I can read your sources aloud, from a quick brief to a long conversation."
        audio = synthesize(text, voice_id, speed)
        import io

        import soundfile as sf

        buf = io.BytesIO()
        sf.write(buf, audio, SAMPLE_RATE, format="WAV", subtype="PCM_16")
        data = buf.getvalue()
        self.send_response(200)
        self.send_header("Content-Type", "audio/wav")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _cancel(self, episode_id: str) -> None:
        load_meta(episode_id)
        with _BUSY_LOCK:
            if episode_id not in _BUSY:
                self._error(409, "Nothing is running for this episode.")
                return
            _CANCEL.add(episode_id)
        _update(episode_id, message="Stopping after the current step.")
        self._json(200, public_view(episode_id))

    def _rename(self, episode_id: str) -> None:
        body = self._read_json()
        if "music" in body:
            _update(episode_id, music=bool(body.get("music")))
        title = str(body.get("title") or "").strip()[:160]
        if not title:
            if "music" in body:
                self._json(200, public_view(episode_id))
                return
            raise ValueError("A title is needed.")
        _update(episode_id, title=title)
        cover = episode_dir(episode_id) / COVER
        if cover.exists():
            cover.unlink()
        script = load_script(episode_id)
        if script:
            script["title"] = title
            save_script(episode_id, script)
        self._json(200, public_view(episode_id))

    def _base(self) -> str:
        import re

        host = self.headers.get("Host") or f"127.0.0.1:{PORT}"
        if not re.fullmatch(r"[A-Za-z0-9.:_-]+", host):
            host = f"127.0.0.1:{PORT}"
        proto = (self.headers.get("X-Forwarded-Proto") or "").split(",")[0].strip().lower()
        scheme = "https" if proto == "https" else "http"
        return f"{scheme}://{host}"

    def _feed(self) -> None:
        from pdf_podcast.publish import rss_xml

        rows = []
        for row in list_episodes():
            if not row.get("audio"):
                continue
            script = load_script(row["id"]) or {}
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
        body = rss_xml(self._base(), rows).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/rss+xml; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _cover(self, episode_id: str) -> None:
        from pdf_podcast.publish import write_cover

        meta = load_meta(episode_id)
        path = episode_dir(episode_id) / COVER
        if not path.exists():
            script = load_script(episode_id) or {}
            kinds = []
            for source in load_sources(episode_id):
                kind = str(source.get("kind") or "")
                if kind and kind not in kinds:
                    kinds.append(kind)
            title = script.get("title") or meta.get("title") or "Readcast"
            write_cover(path, title, kinds, episode_shape(load_recorded(episode_id)), episode_id)
        self._file(path, "image/png")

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
        self._file(path, content_type)

    def _file(self, path: Path, content_type: str) -> None:
        if not path.exists():
            self._error(404, "Missing page.")
            return
        data = path.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "max-age=31536000" if path.suffix in (".woff2", ".png") else "no-cache")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(data)

    def _audio(self, episode_id: str) -> None:
        path = episode_dir(episode_id) / "episode.mp3"
        if not path.exists():
            self._error(404, "No audio yet.")
            return
        size = path.stat().st_size
        span = parse_range(self.headers.get("Range"), size)
        title = (load_script(episode_id) or {}).get("title") or "episode"
        filename = "".join(ch if ch.isalnum() or ch in " -_" else "-" for ch in title).strip() or "episode"
        start, end = span if span else (0, size - 1)
        length = max(0, end - start + 1)
        self.send_response(206 if span else 200)
        self.send_header("Content-Type", "audio/mpeg")
        self.send_header("Content-Length", str(length))
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Disposition", f'inline; filename="{filename}.mp3"')
        if span:
            self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        self.end_headers()
        if self.command == "HEAD":
            return
        with path.open("rb") as handle:
            handle.seek(start)
            remaining = length
            while remaining > 0:
                block = handle.read(min(65_536, remaining))
                if not block:
                    break
                self.wfile.write(block)
                remaining -= len(block)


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


def _ensure_espeak_path() -> None:
    local_bin = Path.home() / ".local" / "bin"
    if (local_bin / "espeak-ng").exists():
        os.environ["PATH"] = str(local_bin) + os.pathsep + os.environ.get("PATH", "")


def serve(host: str, port: int) -> None:
    _ensure_espeak_path()
    stuck = interrupt_stuck()
    if stuck:
        print(f"Recovered {len(stuck)} episode(s) interrupted by an earlier restart.", flush=True)
    backfill_is_script()
    filled = backfill_duration()
    if filled:
        print(f"Filled duration for {len(filled)} episode(s).", flush=True)
    from pdf_podcast.timing import time_everything

    threading.Thread(target=time_everything, daemon=True).start()
    httpd = ThreadingHTTPServer((host, port), Handler)
    print(f"Readcast is at http://{host}:{port}", flush=True)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.", flush=True)


def main() -> None:
    parser = argparse.ArgumentParser(prog="pdf-podcast", description="Turn a PDF into a local podcast.")
    sub = parser.add_subparsers(dest="cmd")
    server = sub.add_parser("serve", help="Open the local page")
    server.add_argument("--host", default=HOST)
    server.add_argument("--port", type=int, default=PORT)
    extract = sub.add_parser("extract", help="Print cleaned text stats for a PDF")
    extract.add_argument("pdf")
    args = parser.parse_args()
    if args.cmd == "extract":
        result = extract_pdf(Path(args.pdf))
        print(f"{result['title']}  {result['word_count']} words  labels={','.join(result['labels'])}")
        if result["warnings"]:
            print("\n".join(result["warnings"]))
        print()
        print(result["text"])
        return
    host = getattr(args, "host", HOST)
    port = getattr(args, "port", PORT)
    serve(host, port)


if __name__ == "__main__":
    main()

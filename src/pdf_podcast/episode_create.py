"""Making an episode: from an upload, pasted text or a link, and adding or choosing its sources."""

from __future__ import annotations

import os
from urllib.parse import parse_qs, unquote, urlparse

from pdf_podcast import limits
from pdf_podcast.jobs import _import_script, _now, _update, is_busy
from pdf_podcast.providers import DEFAULT_MODEL
from pdf_podcast.store import (
    ensure_sources,
    episode_dir,
    episode_lock,
    load_meta,
    load_sources,
    new_episode_dir,
    new_id,
    public_view,
    save_extract,
    create_meta,
    save_sources,
    source_from_extract,
)
from pdf_podcast.topics import CHOICES, source_key
from pdf_podcast.voices import DEFAULT_GUEST, DEFAULT_HOST

MAX_PDF = 40_000_000


class EpisodeCreateMixin:
    """Handler methods that create episodes and change their sources."""

    def _new_episode(self, extract: dict, filename: str) -> None:
        episode_id = new_id()
        new_episode_dir(episode_id)
        save_extract(episode_id, extract)
        save_sources(episode_id, [source_from_extract(extract, filename)])
        create_meta(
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
        limits.forget_storage(self._account)
        self._json(201, public_view(episode_id))

    def _adopt(self, episode_id: str) -> None:
        """A new episode that arrives as a finished script skips the writing."""
        source = load_sources(episode_id)[0]
        if source.get("is_script"):
            _import_script(episode_id, source)

    def _create(self) -> None:
        from pdf_podcast.ingest import ingest_upload, text_document

        limits.check_storage(self._who())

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
        folder = new_episode_dir(episode_id)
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
        create_meta(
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
        limits.forget_storage(self._account)
        self._json(201, public_view(episode_id))

    def _create_link(self) -> None:
        from pdf_podcast.ingest import fetch_source

        who = self._who()
        limits.check_storage(who)
        body = self._read_json()
        extract = fetch_source(str(body.get("url") or ""), heavy=limits.heavy_hook(who))
        episode_id = new_id()
        new_episode_dir(episode_id)
        save_extract(episode_id, extract)
        source = extract.get("source") or ""
        save_sources(episode_id, [source_from_extract(extract, source)])
        create_meta(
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
        limits.forget_storage(self._account)
        self._json(201, public_view(episode_id))

    def _add_source(self, episode_id: str) -> None:
        load_meta(episode_id)
        who = self._who()
        limits.check_storage(who)
        if len(ensure_sources(episode_id)) >= 8:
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
                extract = fetch_source(str(body.get("url") or ""), heavy=limits.heavy_hook(who))
                source = source_from_extract(extract, extract.get("source") or "")
        else:
            from pdf_podcast.ingest import ingest_upload

            query = parse_qs(urlparse(self.path).query)
            filename = os.path.basename(unquote((query.get("name") or ["upload"])[0])) or "upload"
            data = self._read_body(MAX_PDF)
            pdf_path = None
            if filename.lower().endswith(".pdf") or data.startswith(b"%PDF"):
                pdf_path = episode_dir(episode_id) / f"{new_id()[:12]}.pdf"
            try:
                extract = ingest_upload(filename, data, pdf_path)
            except Exception:
                if pdf_path is not None:
                    pdf_path.unlink(missing_ok=True)  # a file that couldn't be read must not keep using the member's storage
                raise
            source = source_from_extract(extract, filename)
        with episode_lock(episode_id):  # read the list only now, after the slow part, so a source added or ticked meanwhile is not lost
            sources = ensure_sources(episode_id)
            if len(sources) >= 8:
                raise ValueError("Leave some sources out. Eight is the limit for one episode.")
            sources.append(source)
            save_sources(episode_id, sources)  # the topics belong to the old set of sources
            _update(episode_id, message="Source added. Write the script again to include it.", topics=None)
        limits.forget_storage(self._account)
        self._json(200, public_view(episode_id))

    def _update_sources(self, episode_id: str) -> None:
        body = self._read_json()
        if "focus" in body:
            _update(episode_id, focus=str(body.get("focus") or "")[:500])
        source_id = str(body.get("source_id") or "")
        if source_id:
            with episode_lock(episode_id):  # read, change and save in one go; the topics belong to the old set of sources
                sources = ensure_sources(episode_id)
                match = next((source for source in sources if source.get("id") == source_id), None)
                if match is None:
                    raise ValueError("Unknown source.")
                match["included"] = bool(body.get("included"))
                if not any(source.get("included", True) for source in sources):
                    raise ValueError("Leave at least one source in this recording.")
                save_sources(episode_id, sources)
                _update(episode_id, topics=None)
        self._json(200, public_view(episode_id))

    def _choose_topic(self, episode_id: str) -> None:
        """Save one chip's choice (neutral, More or Leave out). The server's copy is what writing reads."""
        body = self._read_json()
        topic_id = str(body.get("id") or "")
        choice = str(body.get("choice") or "")
        if choice not in CHOICES:
            raise ValueError("Choose more, out, or nothing.")
        with episode_lock(episode_id):
            meta = load_meta(episode_id)
            if is_busy(episode_id):
                self._error(409, "This episode is working. Wait for it to finish.")
                return
            found = meta.get("topics")
            if not isinstance(found, dict) or found.get("key") != source_key(load_sources(episode_id)):
                self._error(409, "Your sources changed. Suggest topics again.")
                return
            item = next((i for i in found.get("items") or [] if i.get("id") == topic_id), None)
            if item is None:
                raise ValueError("Unknown topic.")
            item["choice"] = choice
            _update(episode_id, topics=found)
        self._json(200, public_view(episode_id))

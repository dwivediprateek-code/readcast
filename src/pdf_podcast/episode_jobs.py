"""Starting, stopping and editing an episode's work: scripts, recordings, sections, versions, titles."""

from __future__ import annotations

from pdf_podcast import limits
from pdf_podcast.jobs import (
    _audio_exists,
    _import_script,
    _run_render,
    _run_script,
    _run_section,
    _run_topics,
    _update,
    cancel,
    claim,
    clear_cancel,
    is_busy,
    release,
    spawn,
)
from pdf_podcast.providers import DEFAULT_MODEL, ProviderError
from pdf_podcast.script import JOBS, LENGTH_ERROR, LONGEST, SHORTEST, cast_for, validate_script
from pdf_podcast.store import (
    archive_script,
    cast_mode,
    ensure_sources,
    episode_dir,
    episode_lock,
    load_cards,
    load_meta,
    load_script,
    load_script_version,
    load_sources,
    public_view,
    restore_script,
    save_script,
)
from pdf_podcast.topics import source_key
from pdf_podcast.voices import DEFAULT_GUEST, DEFAULT_HOST, get_voice, pace


def _length(value, usual: int) -> int:
    """The minutes asked for, checked before a job starts, so a wrong one costs nobody a script."""
    if value is None or value == "":
        return usual
    try:
        minutes = 0 if isinstance(value, bool) else int(value)
    except (TypeError, ValueError, OverflowError):
        minutes = 0
    if not SHORTEST <= minutes <= LONGEST:
        raise ValueError(LENGTH_ERROR)
    return minutes


class EpisodeJobsMixin:
    """Handler methods that start, stop and edit an episode's work."""

    def _start_script(self, episode_id: str) -> None:
        body = self._read_json()
        model = str(body.get("model") or DEFAULT_MODEL)
        job = str(body.get("job") or "deep")
        if job not in JOBS:
            raise ValueError("Choose brief, deep dive, discussion, or debate.")
        minutes = _length(body.get("minutes"), 3 if job == "brief" else 14)
        focus = str(body.get("focus") or "")[:500]
        record = body.get("record")
        if isinstance(record, dict):
            record = {
                "host_voice": get_voice(str(record.get("host_voice") or DEFAULT_HOST))["id"],
                "guest_voice": get_voice(str(record.get("guest_voice") or DEFAULT_GUEST))["id"],
                "speed": pace(record.get("speed")),
                "music": bool(record.get("music")),
            }
        else:
            record = None
        load_meta(episode_id)
        mode = cast_for(job, load_sources(episode_id))
        who = self._who()
        if record is not None:
            limits.check_storage(who)  # before anything starts, so no AI script is used up
        if not claim(episode_id):
            self._error(409, "This episode is already working.")
            return
        clear_cancel(episode_id)
        held = False
        try:
            limits.acquire_heavy(who)
            held = True
            limits.take(who, "scripts")
            _update(
                episode_id,
                status="scripting",
                message="Reading each source.",
                error="",
                work="",
                model=model,
                mode=mode,
                job=job,
                focus=focus,
                minutes=minutes,
            )
            spawn(_run_script, episode_id, model, job, minutes, focus, record)
        except Exception:
            if held:
                limits.release_heavy(who.get("id"))
            release(episode_id)
            raise
        self._json(202, public_view(episode_id))

    def _start_render(self, episode_id: str) -> None:
        body = self._read_json()
        host_voice = get_voice(str(body.get("host_voice") or DEFAULT_HOST))["id"]
        guest_voice = get_voice(str(body.get("guest_voice") or DEFAULT_GUEST))["id"]
        speed = pace(body.get("speed"))
        music = bool(body.get("music"))
        if load_script(episode_id) is None:
            raise ValueError("Write a script before rendering audio.")
        who = self._who()
        limits.check_storage(who)
        if not claim(episode_id):
            self._error(409, "This episode is already working.")
            return
        clear_cancel(episode_id)
        held = False
        try:
            limits.acquire_heavy(who)
            held = True
            _update(
                episode_id,
                status="rendering",
                message="Starting Kokoro.",
                error="",
                work="",
                host_voice=host_voice,
                guest_voice=guest_voice,
                speed=speed,
                music=music,
                progress={},
            )
            spawn(_run_render, episode_id, host_voice, guest_voice, speed, music)
        except Exception:
            if held:
                limits.release_heavy(who.get("id"))
            release(episode_id)
            raise
        self._json(202, public_view(episode_id))

    def _start_import(self, episode_id: str) -> None:
        source_id = str(self._read_json().get("source_id") or "")
        load_meta(episode_id)
        source = next((item for item in ensure_sources(episode_id) if item.get("id") == source_id), None)
        if source is None:
            raise ValueError("Unknown source.")
        if not claim(episode_id):
            self._error(409, "This episode is already working.")
            return
        try:
            _import_script(episode_id, source)
        finally:
            release(episode_id)
        self._json(200, public_view(episode_id))

    def _start_section(self, episode_id: str) -> None:
        section = str(self._read_json().get("section") or "").strip()[:80]
        if not section:
            raise ValueError("Name the section to rewrite.")
        if load_script(episode_id) is None:
            raise ValueError("Write a script before rewriting a section.")
        if not load_cards(episode_id):
            raise ValueError("The notes are missing. Write the script again first.")
        who = self._who()
        if not claim(episode_id):
            self._error(409, "This episode is already working.")
            return
        clear_cancel(episode_id)
        held = False
        try:
            limits.acquire_heavy(who)
            held = True
            limits.take(who, "rewrites")
            _update(episode_id, status="scripting", message=f"Rewriting {section}.", error="", work="")
            spawn(_run_section, episode_id, section)
        except Exception:
            if held:
                limits.release_heavy(who.get("id"))
            release(episode_id)
            raise
        self._json(202, public_view(episode_id))

    def _start_topics(self, episode_id: str) -> None:
        """Suggest topics: one model call in the background, only when asked."""
        body = self._read_json()
        meta = load_meta(episode_id)
        model = str(body.get("model") or meta.get("model") or DEFAULT_MODEL)
        sources = load_sources(episode_id)
        if not any(s.get("included", True) and (s.get("text") or "").strip() for s in sources):
            raise ValueError("Tick a source with text first.")
        who = self._who()
        if not claim(episode_id):
            self._error(409, "This episode is already working.")
            return
        clear_cancel(episode_id)
        held = False
        try:
            limits.acquire_heavy(who)
            held = True
            limits.take(who, "rewrites")  # a press counts as one section rewrite (D-056)
            _update(episode_id, status="scripting", message="Finding topics.", error="", work="topics")
            spawn(_run_topics, episode_id, model, source_key(sources))
        except Exception:
            if held:
                limits.release_heavy(who.get("id"))
            release(episode_id)
            raise
        self._json(202, public_view(episode_id))

    def _restore_version(self, episode_id: str, raw_n: str) -> None:
        try:
            n = int(raw_n)
        except ValueError:
            raise ValueError("That version is not here.") from None
        if n < 1:
            raise ValueError("That version is not here.")
        with episode_lock(episode_id):  # the script and its cast change together, so no save lands between them
            if is_busy(episode_id):  # a job takes this lock to start, so none can start before the restore is written
                code, answer = 409, {"error": "This episode is working. Restore the script when it finishes."}
            else:
                script = restore_script(episode_id, n)
                has_audio = _audio_exists(episode_id)
                _update(
                    episode_id,
                    title=script.get("title") or load_meta(episode_id).get("title") or "",
                    mode=cast_mode(script),
                    status="done" if has_audio else "script_ready",
                    error="",
                    message=f"Version {n} restored. Record again to put it in the audio." if has_audio else f"Version {n} restored.",
                )
                code, answer = 200, public_view(episode_id)
        self._json(code, answer)  # after the lock, so a slow connection never holds it

    def _save_script(self, episode_id: str) -> None:
        body = self._read_json()
        with episode_lock(episode_id):
            code, answer = _store_script(episode_id, body)
        self._json(code, answer)  # after the lock, so a slow connection never holds it

    def _preview_voice(self) -> None:
        body = self._read_json()
        voice_id = str(body.get("voice") or DEFAULT_HOST)
        speed = pace(body.get("speed"))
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
        self.send_header("Cache-Control", "private")
        self.end_headers()
        self.wfile.write(data)

    def _cancel(self, episode_id: str) -> None:
        load_meta(episode_id)
        if not cancel(episode_id):
            self._error(409, "Nothing is running for this episode.")
            return
        with episode_lock(episode_id):
            if load_meta(episode_id).get("status") in ("scripting", "rendering"):  # else it just ended, and its own message stands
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
        with episode_lock(episode_id):
            _update(episode_id, title=title)
            script = load_script(episode_id)
            if script:
                script["title"] = title
                save_script(episode_id, script)
        self._json(200, public_view(episode_id))


_CONFLICT = {"error": "This script was changed on another device.", "conflict": True}


def _sent_cast(body: dict) -> dict:
    """One voice or two, their names, and whether it was imported, as the sender has them. The other device may have changed these."""
    turns = body.get("turns") if isinstance(body.get("turns"), list) else []
    duo = any(isinstance(turn, dict) and str(turn.get("speaker") or "").strip().lower() == "guest" for turn in turns)
    sent = body.get("names") if isinstance(body.get("names"), dict) else {}
    names = {role: sent[role].strip()[:80] for role in (("host", "guest") if duo else ("host",)) if isinstance(sent.get(role), str) and sent[role].strip()}
    return {"mode": "duo" if duo else "solo", "names": names, "imported": body.get("imported") is True}


def _store_script(episode_id: str, body: dict) -> tuple[int, dict]:
    """Check and save one script from the page; returns the status and the answer. The caller holds the episode's lock."""
    meta = load_meta(episode_id)
    if is_busy(episode_id):
        return 409, {"error": "This episode is working. Edit the script when it finishes."}
    previous, version = load_script_version(episode_id)
    previous = previous or {}
    keep = body.get("keep_mine") is True
    base = body.get("base_version")  # a page from before versions names none: the last save wins
    moved = not keep and base is not None and base != version
    mode = cast_mode(previous) if previous else meta.get("mode")
    cast = _sent_cast(body) if keep else {"mode": mode, "names": previous.get("names"), "imported": previous.get("imported")}
    try:
        script = validate_script(body, cast["mode"] or "duo")
    except ProviderError:
        if moved:  # the other device may have changed the cast, which makes this copy invalid for the new one
            return 409, _CONFLICT
        raise
    script["words"] = len(" ".join(turn["text"] for turn in script["turns"]).split())
    script["model"] = previous.get("model") or meta.get("model")
    script["mode"] = cast["mode"] or previous.get("mode")
    script["minutes"] = meta.get("minutes") or previous.get("minutes")
    script["job"] = previous.get("job") or meta.get("job") or "deep"
    for key in ("names", "imported"):
        if cast[key]:
            script[key] = cast[key]
    changed = script != previous
    if moved and changed:  # unchanged means this is a resend of a save that already landed
        return 409, _CONFLICT
    if keep and changed:
        archive_script(episode_id)
    save_script(episode_id, script)
    has_audio = _audio_exists(episode_id)
    _update(
        episode_id,
        title=script["title"],
        status="done" if has_audio else "script_ready",
        error="",
        message="Script saved. Record again to put the changes in the audio." if has_audio else "Script saved.",
        **({"mode": cast["mode"]} if cast["mode"] else {}),
    )
    return 200, public_view(episode_id)  # built under the lock, so its version is this save's and nobody else's

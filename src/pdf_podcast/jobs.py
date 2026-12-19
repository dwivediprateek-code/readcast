"""Background work for one episode: writing the script, recording, rewriting a section."""

from __future__ import annotations

import threading
import traceback
from datetime import datetime, timezone

from pdf_podcast.media import COVER
from pdf_podcast.providers import DEFAULT_MODEL, ProviderError, complete
from pdf_podcast.script import (
    SECTION_SCHEMA,
    SECTION_SYSTEM,
    canonical_section,
    parse_script,
    section_prompt,
    splice_section,
    write_script,
)
from pdf_podcast.store import (
    archive_script,
    episode_dir,
    episode_shape,
    load_cards,
    load_meta,
    load_script,
    load_sources,
    save_cards,
    save_meta,
    save_recorded,
    save_script,
)

_BUSY: set[str] = set()
_CANCEL: set[str] = set()
_BUSY_LOCK = threading.Lock()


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

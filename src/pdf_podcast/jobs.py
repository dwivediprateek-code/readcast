"""Background work for one episode: writing the script, recording, rewriting a section."""

from __future__ import annotations

import contextvars
import threading
import traceback
from datetime import datetime, timezone

from pdf_podcast import limits, store, takes
from pdf_podcast.errors import failed
from pdf_podcast.providers import ProviderError
from pdf_podcast.script import write_script
from pdf_podcast.topics import active, steer_lines
from pdf_podcast.store import (
    AccountGone,
    episode_dir,
    episode_lock,
    load_meta,
    load_script,
    load_sources,
    replace_script,
    save_cards,
    update_meta,
)

# Busy and stop requests are kept per account, so two people can have episodes with the same id.
_BUSY: set[tuple[str | None, str]] = set()
_CANCEL: set[tuple[str | None, str]] = set()
_BUSY_LOCK = threading.Lock()


class _Cancelled(Exception):
    """Raised inside a worker when the episode was stopped on purpose."""


def _key(episode_id: str) -> tuple[str | None, str]:
    store.episodes_dir()  # fails with NoAccount when nobody is set
    return (store.current_account.get(), episode_id)


def spawn(fn, *args) -> threading.Thread:
    """Start background work as the same account as the caller. (A new thread doesn't inherit it by itself.)"""
    context = contextvars.copy_context()
    thread = threading.Thread(target=context.run, args=(fn, *args), daemon=True)
    thread.start()
    return thread


def is_busy(episode_id: str) -> bool:
    with _BUSY_LOCK:
        return _key(episode_id) in _BUSY


def claim(episode_id: str) -> bool:
    # The episode's lock first (never the other way round), so a job can't start between a save's busy check and its write.
    with episode_lock(episode_id), _BUSY_LOCK:
        key = _key(episode_id)
        if key in _BUSY:
            return False
        _BUSY.add(key)
        return True


def release(episode_id: str) -> None:
    with _BUSY_LOCK:
        _BUSY.discard(_key(episode_id))


def cancel(episode_id: str) -> bool:
    """Ask the running work to stop at its next step. False when nothing is running."""
    with _BUSY_LOCK:
        key = _key(episode_id)
        if key not in _BUSY:
            return False
        _CANCEL.add(key)
        return True


def clear_cancel(episode_id: str) -> None:
    with _BUSY_LOCK:
        _CANCEL.discard(_key(episode_id))


_account_is_gone = takes.account_is_gone


def _raise_if_cancelled(episode_id: str) -> None:
    with _BUSY_LOCK:
        stopped = _key(episode_id) in _CANCEL
    if stopped or _account_is_gone():  # a removed account stops its work at the next step
        raise _Cancelled()


def _audio_exists(episode_id: str) -> bool:
    return (episode_dir(episode_id) / "episode.mp3").exists()


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _update(episode_id: str, **fields) -> None:
    update_meta(episode_id, **fields)


def _say(episode_id: str, **fields) -> None:
    """Record how a job ended. Nothing is written once the account is gone."""
    if _account_is_gone() or not store.episodes_dir().is_dir():
        return
    try:
        _update(episode_id, **fields)
    except AccountGone:
        pass


def _finish(episode_id: str) -> None:
    release(episode_id)
    clear_cancel(episode_id)
    limits.job_finished(store.current_account.get())  # frees the member's one heavy slot and re-measures their folder


def _run_script(episode_id: str, model: str, job: str, minutes: int, focus: str, record: dict | None = None) -> None:
    """Write the script. With record, go straight on to the audio under the same claim."""
    recording = False
    try:
        sources = load_sources(episode_id)
        steer = steer_lines(active(load_meta(episode_id), sources))  # the choices saved on the server, never the request's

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
            steer,
        )
        _raise_if_cancelled(episode_id)  # Stop during the last answer still keeps the old script
        save_cards(episode_id, cards)
        replace_script(episode_id, script)
        _update(
            episode_id,
            status="script_ready" if record is None else "rendering",  # one job to the page: it never looks finished half way
            message=f"Script ready, {script['words']} spoken words.",
            error="",
            progress={},
            title=script["title"],
            mode=script["mode"],
            job=job,
        )
        recording = record is not None  # a Stop from here on is heard, and worded, by the recording
    except AccountGone:
        pass
    except _Cancelled:
        if load_script(episode_id) is None:
            status, note = "ready", "Stopped. Nothing was overwritten."
        elif _audio_exists(episode_id):
            status, note = "done", "Stopped. The old script and audio are untouched."
        else:
            status, note = "script_ready", "Stopped. The old script is untouched."
        _say(episode_id, status=status, message=note, error="")
    except Exception as exc:
        try:
            if getattr(exc, "cards", None):
                save_cards(episode_id, exc.cards)
        except AccountGone:
            pass
        _say(episode_id, status="error", message="", **failed(exc))
        traceback.print_exc()
    finally:
        if not recording:
            _finish(episode_id)
    if recording:
        _run_render(episode_id, record["host_voice"], record["guest_voice"], record["speed"], record["music"])


def _clean_chapters(chapters: list[dict]):
    cues = []
    clean = []
    for chapter in chapters:
        cues.extend(chapter.get("turns") or [])
        clean.append({"title": chapter.get("title") or "Section", "start": chapter.get("start") or 0})
    return clean, cues, float(cues[-1]["end"]) if cues else 0


def _finish_audio(episode_id: str, script: dict, chapters: list[dict]):
    """Chapters, cues and the ID3 tags (with a cover) of the staged MP3. A failure here leaves the recording as it is."""
    from pdf_podcast.publish import tag_episode, write_cover

    clean, cues, duration = _clean_chapters(chapters)
    stage = takes.staged(episode_dir(episode_id))
    kinds = []
    for source in load_sources(episode_id):
        kind = str(source.get("kind") or "")
        if kind and kind not in kinds:
            kinds.append(kind)
    title = script.get("title") or "Readcast"
    try:
        write_cover(stage["cover"], title, kinds, store.episode_shape(script), episode_id)
        tag_episode(stage["mp3"], title, script.get("author") or "", clean, stage["cover"], duration)
    finally:
        stage["cover"].unlink(missing_ok=True)
    return clean, cues, duration


def _run_render(episode_id: str, host_voice: str, guest_voice: str, speed: float, music: bool = False) -> None:
    try:
        _update(episode_id, status="rendering", message="Loading Kokoro.", error="", progress={})
        script = load_script(episode_id)
        if not script:
            raise ProviderError("Write a script before rendering audio.")
        included = [source for source in load_sources(episode_id) if source.get("included", True)]
        script["author"] = next((source.get("author") or "" for source in included if source.get("author")), "")
        folder = episode_dir(episode_id)
        stage = takes.staged(folder)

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
        from pdf_podcast.speak import between_chunks
        from pdf_podcast.timing import save_words

        # Everything is written under staged names. Nothing a listener reads changes until the commit.
        stop_check = between_chunks.set(lambda: _raise_if_cancelled(episode_id))  # Stop is heard inside a long line too
        try:
            chapters = render_episode(
                script,
                host_voice,
                guest_voice,
                speed,
                stage["wav"],
                stage["mp3"],
                on_turn,
                music=music,
                on_words=lambda cues, words: save_words(folder, cues, words, name=stage["words"].name, wav=stage["wav"]),
            )
        finally:
            between_chunks.reset(stop_check)
        try:
            clean, cues, duration = _finish_audio(episode_id, script, chapters)
        except Exception:
            traceback.print_exc()
            clean, cues, duration = _clean_chapters(chapters)
        takes.commit(
            episode_id,
            script,
            {
                "chapters": clean,
                "cues": cues,
                "duration": duration,
                "host_voice": host_voice,
                "guest_voice": guest_voice,
                "speed": speed,
                "music": music,
            },
        )
    except AccountGone:
        pass
    except _Cancelled:
        _discard_staged(episode_id)
        had_audio = _audio_exists(episode_id)
        _say(
            episode_id,
            status="done" if had_audio else "script_ready",
            message="Stopped. " + ("The last recording is still here." if had_audio else "No audio was written."),
            error="",
            progress={},
        )
    except Exception as exc:
        _discard_staged(episode_id)
        _say(episode_id, status="error", message="", progress={}, **failed(exc))
        traceback.print_exc()
    finally:
        _finish(episode_id)


def _discard_staged(episode_id: str) -> None:
    try:
        takes.discard(episode_id)
    except (AccountGone, ValueError, OSError):
        pass


# Section rewrites and script imports live in jobs_more.py, which imports this module. They are
# imported on first use so the two modules never wait on each other.
_MOVED = ("_run_section", "_run_topics", "_import_script", "_complete_json_retry")


def __getattr__(name: str):
    if name in _MOVED:
        from pdf_podcast import jobs_more

        return getattr(jobs_more, name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")

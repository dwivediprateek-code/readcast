"""Background work that is not a whole script or recording: one section rewrite, a script import."""

from __future__ import annotations

import traceback

from pdf_podcast.errors import failed
from pdf_podcast.jobs import _audio_exists, _Cancelled, _finish, _raise_if_cancelled, _say, _update
from pdf_podcast.providers import DEFAULT_MODEL, ProviderError, complete
from pdf_podcast.script import (
    SECTION_SCHEMA,
    SECTION_SYSTEM,
    canonical_section,
    parse_script,
    section_prompt,
    splice_section,
)
from pdf_podcast.store import (
    AccountGone,
    cast_mode,
    episode_lock,
    load_cards,
    load_meta,
    load_script,
    load_sources,
    replace_script,
    update_meta,
)
from pdf_podcast.topics import (
    FAILED as TOPICS_FAILED,
    TOPIC_SCHEMA,
    TOPIC_SYSTEM,
    active,
    clean_topics,
    section_steer,
    skim_all,
    source_key,
    topic_prompt,
)

TOPICS_CHANGED = "Your sources changed while finding topics. Suggest again."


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
            cast_mode(script),
            script.get("minutes") or 14,
            meta.get("focus") or "",
            section,
            cards,
            current,
            section_steer(active(meta, load_sources(episode_id))),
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
        updated = splice_section(script, section, new_turns, cast_mode(script))
        _raise_if_cancelled(episode_id)  # Stop during the last answer still keeps the old script
        replace_script(episode_id, updated)
        has_audio = _audio_exists(episode_id)
        _update(
            episode_id,
            title=updated["title"],
            status="done" if has_audio else "script_ready",
            message=f"{section} rewritten. Record again to hear it." if has_audio else f"{section} rewritten.",
            error="",
        )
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
        _say(episode_id, status="error", message="", **failed(exc))
        traceback.print_exc()
    finally:
        _finish(episode_id)


def _resting_status(episode_id: str) -> str:
    """The status an episode goes back to when a job that changes nothing ends or is stopped."""
    if load_script(episode_id) is None:
        return "ready"
    return "done" if _audio_exists(episode_id) else "script_ready"


def _run_topics(episode_id: str, model: str, key: str) -> None:
    """One model call that skims the ticked sources and saves topics to choose from. Failing or stopping saves nothing."""
    try:
        everything = load_sources(episode_id)
        sources = [s for s in everything if s.get("included", True) and (s.get("text") or "").strip()]
        if source_key(everything) != key or not sources:
            raise _SourcesChanged()
        _raise_if_cancelled(episode_id)
        session = f"ses_pdfpodcast_{episode_id}_topics"
        try:
            raw = complete(model, TOPIC_SYSTEM, topic_prompt(skim_all(sources)), TOPIC_SCHEMA, session)
        except AccountGone:
            raise
        except Exception as exc:
            traceback.print_exc()
            raise ProviderError(TOPICS_FAILED) from exc
        _raise_if_cancelled(episode_id)  # a Stop pressed while the model was working saves nothing
        try:
            found = clean_topics(parse_script(raw), [s["id"] for s in sources])
        except Exception as exc:
            traceback.print_exc()
            raise ProviderError(TOPICS_FAILED) from exc
        with episode_lock(episode_id):
            if source_key(load_sources(episode_id)) != key:
                raise _SourcesChanged()
            update_meta(
                episode_id,
                topics={"key": key, **found},
                status=_resting_status(episode_id),
                message=f"Found {len(found['items'])} topics.",
                error="",
                work="",
            )
    except AccountGone:
        pass
    except _Cancelled:
        _say(episode_id, status=_resting_status(episode_id), message="Stopped. No topics were saved.", error="", work="")
    except _SourcesChanged:
        _say(episode_id, status=_resting_status(episode_id), message=TOPICS_CHANGED, error="", work="")
    except Exception as exc:
        _say(episode_id, status=_resting_status(episode_id), message="", work="", **failed(exc))
        traceback.print_exc()
    finally:
        _finish(episode_id)


class _SourcesChanged(Exception):
    """The ticked sources are not the ones the topics were asked for."""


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
    replace_script(episode_id, script)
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

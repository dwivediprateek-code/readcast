"""Episode files on disk.

Every episode lives in its account's own folder, episodes/acct-<account id>/<episode id>/. Which account is
set by `account_scope()` (one per request, one per background job). With no account set, any path lookup
fails instead of falling back to a shared folder, so work can't reach another person's episodes."""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import threading
import uuid
from contextlib import contextmanager
from contextvars import ContextVar
from pathlib import Path

ID_RE = re.compile(r"^[a-f0-9]{32}$")


def project_root() -> Path:
    env = os.environ.get("PDF_PODCAST_HOME")
    if env:
        return Path(env)
    here = Path(__file__).resolve()
    for parent in here.parents:
        if (parent / "pyproject.toml").exists():
            return parent
    return Path.cwd()


class NoAccount(RuntimeError):
    """Episode files were asked for with no account set."""


class AccountGone(RuntimeError):
    """The account's folder is gone (the account was removed). Work for it stops quietly."""


current_account: ContextVar[str | None] = ContextVar("current_account", default=None)
current_member: ContextVar[bool] = ContextVar("current_member", default=False)  # a member sees no raw tool or provider text


@contextmanager
def account_scope(account_id: str, member: bool = False):
    """Run a block of work as one account. Always put back what was set before."""
    token, member_token = current_account.set(account_id), current_member.set(member)
    try:
        yield
    finally:
        current_member.reset(member_token)
        current_account.reset(token)


def account_root(account_id: str) -> Path:
    """Where one account's episodes live. Never created here."""
    return project_root() / "episodes" / f"acct-{account_id}"


def episodes_dir() -> Path:
    """The current account's folder. It is never created here, and it may not exist yet."""
    account_id = current_account.get()
    if account_id is None:
        raise NoAccount("No account is set for this work.")
    return account_root(account_id)


def ensure_account_root(account_id: str | None = None) -> Path:
    """The only place an account folder is made: a new episode, or the migration."""
    root = account_root(account_id) if account_id else episodes_dir()
    root.mkdir(parents=True, exist_ok=True)
    return root


def ensure_dir(folder: Path) -> None:
    """Make a folder inside an episode, but only while the account's folder still exists."""
    root = episodes_dir()
    folder = Path(folder)
    if root not in folder.parents and folder != root:  # not an account folder (a test's own temp path)
        if not root.is_dir():
            raise AccountGone("The account is gone.")
        folder.mkdir(parents=True, exist_ok=True)
        return
    current = root
    for part in folder.relative_to(root).parts:
        current = current / part
        try:
            current.mkdir(exist_ok=True)  # never parents=True: a removed account's folder must not be made again
        except FileNotFoundError:
            raise AccountGone("The account is gone.") from None
    if not root.is_dir():
        raise AccountGone("The account is gone.")


def ensure_parent(path: Path) -> None:
    """Make the folder a file is about to go in (see ensure_dir)."""
    ensure_dir(Path(path).parent)


def new_episode_dir(episode_id: str) -> Path:
    folder = episode_dir(episode_id)
    ensure_account_root()
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def new_id() -> str:
    return uuid.uuid4().hex


def episode_dir(episode_id: str) -> Path:
    if not ID_RE.match(episode_id):
        raise ValueError("Unknown episode.")
    return episodes_dir() / episode_id


class DamagedFile(ValueError):
    """A file of an episode is there but can't be read. The message is written for people."""

    public = True

    def __init__(self) -> None:
        super().__init__("This episode's files are damaged and can't be read.")


def _parse(raw: bytes, kind: type | tuple = (dict, list)):
    try:
        data = json.loads(raw.decode("utf-8"))
    except ValueError:  # cut short, or not text
        raise DamagedFile() from None
    if not isinstance(data, kind):
        raise DamagedFile()
    return data


def _read(path: Path, default):
    """The JSON in a file, or the default when there is no file. DamagedFile when it isn't the kind of data the default is."""
    if not path.exists():
        return default
    return _parse(path.read_bytes(), type(default) if default is not None else (dict, list))


def _write(path: Path, data) -> None:
    ensure_parent(path)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)


_LOCKS: dict[tuple[str | None, str], threading.RLock] = {}
_LOCKS_GUARD = threading.Lock()


def episode_lock(episode_id: str) -> threading.RLock:
    """One lock per (account, episode). Every change to meta.json and every publishing or reading of a recording
    takes it, so the pieces of a recording are never seen half way. Hold it only for file work, never across a render."""
    with _LOCKS_GUARD:
        return _LOCKS.setdefault((current_account.get(), episode_id), threading.RLock())


def save_meta(episode_id: str, meta: dict) -> None:
    """Write meta.json whole. Code outside this module goes through update_meta or create_meta."""
    _write(episode_dir(episode_id) / "meta.json", meta)


def create_meta(episode_id: str, meta: dict) -> None:
    with episode_lock(episode_id):
        save_meta(episode_id, meta)


def update_meta(episode_id: str, **fields) -> dict:
    """Load, change and save meta.json under the episode's lock, so two writers can't undo each other."""
    with episode_lock(episode_id):
        meta = load_meta(episode_id)
        meta.update(fields)
        save_meta(episode_id, meta)
        return meta


def load_meta(episode_id: str) -> dict:
    path = episode_dir(episode_id) / "meta.json"
    if not path.exists():
        raise ValueError("Unknown episode.")
    return _read(path, {})


def save_extract(episode_id: str, extract: dict) -> None:
    _write(episode_dir(episode_id) / "extract.json", extract)


def load_extract(episode_id: str) -> dict:
    return _read(episode_dir(episode_id) / "extract.json", {})


def save_sources(episode_id: str, sources: list) -> None:
    _write(episode_dir(episode_id) / "sources.json", sources)


def save_cards(episode_id: str, cards: list) -> None:
    _write(episode_dir(episode_id) / "cards.json", cards)


def load_cards(episode_id: str) -> list:
    data = _read(episode_dir(episode_id) / "cards.json", [])
    return data if isinstance(data, list) else []


def _is_script(text: str, kind: str) -> bool:
    """A finished podcast script, as opposed to something to write one from."""
    from pdf_podcast.import_script import read_script

    return kind != "transcript" and read_script(text) is not None


def source_from_extract(extract: dict, filename: str = "", source_id: str = "") -> dict:
    """One stored source. A PDF, a page, and a caption each keep their own text."""
    url = str(extract.get("source") or "")
    warnings = list(extract.get("warnings") or [])
    kind = str(extract.get("kind") or "")
    if kind not in ("pdf", "page", "transcript", "text"):
        if any("caption" in str(warning).lower() or "transcript" in str(warning).lower() for warning in warnings) or "youtu" in url:
            kind = "transcript"
        elif url:
            kind = "page"
        else:
            kind = "pdf"
    return {
        "id": source_id or uuid.uuid4().hex[:12],
        "kind": kind,
        "title": extract.get("title") or filename or "Untitled",
        "author": extract.get("author") or "",
        "filename": filename,
        "source": url or filename,
        "text": extract.get("text") or "",
        "word_count": extract.get("word_count") or 0,
        "labels": list(extract.get("labels") or []),
        "warnings": warnings,
        "included": True,
        "is_script": _is_script(extract.get("text") or "", kind),
        "pages": extract.get("pages") or "",
    }


def load_sources(episode_id: str) -> list[dict]:
    """Sources for this episode. An older episode has only extract.json."""
    path = episode_dir(episode_id) / "sources.json"
    if path.exists():
        data = _read(path, [])
        return data if isinstance(data, list) else []
    extract = load_extract(episode_id)
    if not (extract.get("text") or extract.get("title")):
        return []
    filename = ""
    meta_path = episode_dir(episode_id) / "meta.json"
    if meta_path.exists():
        filename = str(_read(meta_path, {}).get("filename") or "")
    return [source_from_extract(extract, filename, source_id=episode_id[:12])]


def ensure_sources(episode_id: str) -> list[dict]:
    path = episode_dir(episode_id) / "sources.json"
    if path.exists():
        data = _read(path, [])
        return data if isinstance(data, list) else []
    sources = load_sources(episode_id)
    if sources:
        save_sources(episode_id, sources)
    return sources


def save_script(episode_id: str, script: dict) -> None:
    """Save the working script. The words in an existing recording are kept beside it. The caller holds episode_lock."""
    folder = episode_dir(episode_id)
    if (folder / "episode.mp3").exists() and not (folder / "recorded.json").exists():
        previous = load_script(episode_id)
        if previous:
            save_recorded(episode_id, previous)
    _write(folder / "script.json", script)


def save_recorded(episode_id: str, script: dict) -> None:
    """The script as it was spoken in episode.mp3."""
    _write(episode_dir(episode_id) / "recorded.json", script)


def load_recorded(episode_id: str) -> dict | None:
    """What the MP3 says. Without a snapshot, the script has not changed since it was recorded."""
    data = _read(episode_dir(episode_id) / "recorded.json", None)
    return data if isinstance(data, dict) else load_script(episode_id)


def _spoken(script: dict | None) -> list[tuple]:
    """Saving tidies a line, so compare lines as they would be spoken."""
    from pdf_podcast.script import clean_spoken

    return [(turn.get("speaker"), clean_spoken(str(turn.get("text") or ""))) for turn in (script or {}).get("turns") or []]


def cast_mode(script: dict) -> str:
    """One voice or two, as the lines have it. The mode in meta.json is a copy of this and can be out of date."""
    return "duo" if any(turn.get("speaker") == "guest" for turn in script.get("turns") or []) else "solo"


def episode_shape(script: dict | None) -> list[list]:
    """Speaker, length, and section number of each turn: enough to draw the episode."""
    shape: list[list] = []
    section = -1
    last = None
    for turn in (script or {}).get("turns") or []:
        if turn.get("section") != last:
            last = turn.get("section")
            section += 1
        shape.append(["g" if turn.get("speaker") == "guest" else "h", len(str(turn.get("text") or "")), section])
    return shape


def load_script_version(episode_id: str) -> tuple[dict | None, str | None]:
    """The working script and its version, a hash of the file. One read, so the two always belong together."""
    try:
        raw = (episode_dir(episode_id) / "script.json").read_bytes()
    except FileNotFoundError:
        return None, None
    return _parse(raw, dict), hashlib.sha256(raw).hexdigest()[:16]


def load_script(episode_id: str) -> dict | None:
    return load_script_version(episode_id)[0]


def delete_episode(episode_id: str) -> None:
    folder = episode_dir(episode_id)
    with episode_lock(episode_id):
        if not folder.exists():
            raise ValueError("Unknown episode.")
        shutil.rmtree(folder)
    from pdf_podcast import limits

    limits.forget_storage(current_account.get())  # the space is free at once


# The script versions, start-up passes and read-only views live in their own modules. They are
# imported on first use, so those modules can import this one without a cycle.
_MOVED = {
    "store_upkeep": ("archive_script", "replace_script", "list_script_versions", "restore_script", "backfill_duration", "backfill_is_script", "interrupt_stuck"),
    "store_views": ("list_episodes", "public_view"),
}


def __getattr__(name: str):
    for module, names in _MOVED.items():
        if name in names:
            import importlib

            return getattr(importlib.import_module(f"pdf_podcast.{module}"), name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")

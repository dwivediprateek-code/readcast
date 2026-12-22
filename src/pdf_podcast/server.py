"""Local page for turning a PDF into a podcast."""

from __future__ import annotations

import argparse
import json
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from pdf_podcast import cli_accounts, takes
from pdf_podcast.account_api import AccountApiMixin
from pdf_podcast.accounts import AccountsAuth
from pdf_podcast.episode_create import MAX_PDF, EpisodeCreateMixin  # noqa: F401 (MAX_PDF re-exported)
from pdf_podcast.episode_jobs import EpisodeJobsMixin
from pdf_podcast.extract import extract_pdf
from pdf_podcast.gate import GateMixin
from pdf_podcast.limits import LimitError
from pdf_podcast.jobs import _audio_exists, _update, is_busy, spawn
from pdf_podcast.share_api import ShareApiMixin, warn_if_public_url_is_bad
from pdf_podcast.share_page import SharePageMixin
from pdf_podcast.media import PORT, STATIC, MediaMixin, _split_episode, parse_range  # noqa: F401 (re-exported)
from pdf_podcast.providers import DEFAULT_MODEL, ProviderError, list_models
from pdf_podcast.script import validate_script
from pdf_podcast.store import (
    account_scope,
    backfill_duration,
    backfill_is_script,
    delete_episode,
    episode_dir,
    episodes_dir,
    interrupt_stuck,
    list_episodes,
    list_script_versions,
    load_meta,
    load_script,
    public_view,
    save_script,
)
from pdf_podcast.voices import DEFAULT_GUEST, DEFAULT_HOST, VOICES, voice_label

HOST = "127.0.0.1"


class Handler(AccountApiMixin, ShareApiMixin, SharePageMixin, EpisodeCreateMixin, EpisodeJobsMixin, GateMixin, MediaMixin, BaseHTTPRequestHandler):
    server_version = "Readcast/0.1"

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

    def _get(self, path: str) -> None:
        try:
            if path in ("/", "/index.html"):
                self._file(STATIC / "index.html", "text/html; charset=utf-8")
                return
            if path == "/api/options":
                self._json(200, {"models": list_models(), "voices": [{**v, "label": voice_label(v)} for v in VOICES], "default_model": DEFAULT_MODEL, "default_host": DEFAULT_HOST, "default_guest": DEFAULT_GUEST})
                return
            if path == "/api/episodes":
                self._json(200, {"episodes": list_episodes()})
                return
            if path == "/api/account":
                self._account_info()
                return
            if path == "/api/feed":
                self._feed_link((self._auth().accounts.by_id(self._account) or {}).get("feed"))
                return
            episode_id, rest = _split_episode(path)
            if episode_id and rest == "":
                self._json(200, public_view(episode_id))
                return
            if episode_id and rest == "/audio":
                self._audio(episode_id)
                return
            if episode_id and rest in ("/share", "/share/stats"):
                self._share("GET", episode_id, rest)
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
            self._fail(404, exc)
        except Exception as exc:
            self._fail(500, exc)

    def _route(self, method: str, path: str) -> None:
        handler = {"GET": self._get, "HEAD": self._get, "POST": self._post, "PUT": self._put, "DELETE": self._delete}.get(method)
        if handler is None:
            self._error(405, "Not allowed.")
            return
        if not self._is_theirs(path):
            self._error(404, "Not found.")
            return
        handler(path)

    def _is_theirs(self, path: str) -> bool:
        """Any /api/episodes/<id>... request has to name an episode of the person asking. This runs before
        anything is read or checked, so an episode that isn't theirs looks exactly like one that doesn't exist."""
        episode_id, _rest = _split_episode(path)
        if episode_id is None or path == "/api/episodes/link":
            return True
        try:
            return (episode_dir(episode_id) / "meta.json").is_file()
        except ValueError:
            return False

    def _post(self, path: str) -> None:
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
            if path == "/api/account/password":
                self._change_password()
                return
            if path == "/api/feed/reset":
                self._feed_link(self._auth().accounts.reset_feed(self._account))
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
            if episode_id and rest == "/topics":
                self._start_topics(episode_id)
                return
            if episode_id and rest.startswith("/scripts/") and rest.endswith("/restore"):
                self._restore_version(episode_id, rest.split("/")[2])
                return
            if episode_id and rest == "/sources":
                self._add_source(episode_id)
                return
            if episode_id and rest == "/share":
                self._share("POST", episode_id)
                return
            if episode_id and rest == "/render":
                self._start_render(episode_id)
                return
            if episode_id and rest == "/cancel":
                self._cancel(episode_id)
                return
            self._error(404, "Not found.")
        except LimitError as exc:
            self._error(429, str(exc))
        except json.JSONDecodeError:  # a ValueError, so it has to come first
            self._error(400, "The request was not JSON.")
        except ValueError as exc:
            self._fail(400, exc)
        except Exception as exc:
            self._fail(500, exc)

    def _put(self, path: str) -> None:
        try:
            episode_id, rest = _split_episode(path)
            if episode_id and rest == "":
                self._rename(episode_id)
                return
            if episode_id and rest == "/sources":
                self._update_sources(episode_id)
                return
            if episode_id and rest == "/topics":
                self._choose_topic(episode_id)
                return
            if not episode_id or rest != "/script":
                self._error(404, "Not found.")
                return
            body = self._read_json()
            meta = load_meta(episode_id)
            if is_busy(episode_id):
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
        except json.JSONDecodeError:  # a ValueError, so it has to come first
            self._error(400, "The request was not JSON.")
        except ValueError as exc:
            self._fail(400, exc)
        except ProviderError as exc:
            self._fail(400, exc)
        except Exception as exc:
            self._fail(500, exc)

    def _delete(self, path: str) -> None:
        try:
            episode_id, rest = _split_episode(path)
            if episode_id and rest == "/share":
                self._share("DELETE", episode_id)
                return
            if not episode_id or rest != "":
                self._error(404, "Not found.")
                return
            if is_busy(episode_id):
                self._error(409, "Stop this episode before deleting it.")
                return
            self._auth().shares.stop(self._account, episode_id)  # the link goes first, then the folder
            delete_episode(episode_id)
            self._json(200, {"deleted": episode_id})
        except ValueError as exc:
            self._fail(404, exc)
        except Exception as exc:
            self._fail(500, exc)

    def _feed_link(self, secret: str | None) -> None:
        if not secret:
            self._error(409, "Set a password first.")
            return
        self._json(200, {"path": f"/feed/{secret}/podcast.xml"})


def _ensure_espeak_path() -> None:
    local_bin = Path.home() / ".local" / "bin"
    if (local_bin / "espeak-ng").exists():
        os.environ["PATH"] = str(local_bin) + os.pathsep + os.environ.get("PATH", "")


def _start_up_passes(accounts) -> None:
    """Tidy each account's episodes after a restart, one account at a time and only inside its own folder."""
    from pdf_podcast.timing import time_everything

    for account in accounts.all():
        with account_scope(account["id"]):
            if not episodes_dir().is_dir():
                continue
            name = account["username"]
            takes.settle_all()  # a commit that a crash cut short ends as done, not as an error
            takes.backfill()
            stuck = interrupt_stuck()
            if stuck:
                print(f"Recovered {len(stuck)} episode(s) of {name} interrupted by an earlier restart.", flush=True)
            backfill_is_script()
            filled = backfill_duration()
            if filled:
                print(f"Filled duration for {len(filled)} episode(s) of {name}.", flush=True)
            spawn(time_everything)


def serve(host: str, port: int) -> None:
    from pdf_podcast.authfiles import auth_dir, hold_server_lock
    from pdf_podcast.migrate import MigrationError, run as migrate

    lock = hold_server_lock(auth_dir())  # held for as long as this process lives; `migrate --undo` needs Readcast stopped
    if lock is None:
        raise SystemExit("Readcast is already running.")
    try:
        migrate()
    except MigrationError as exc:
        raise SystemExit(str(exc)) from exc
    _ensure_espeak_path()
    warn_if_public_url_is_bad()
    httpd = ReadcastServer((host, port), Handler)
    httpd.auth = AccountsAuth()
    _start_up_passes(httpd.auth.accounts)
    print(f"Readcast is at http://{host}:{port}", flush=True)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.", flush=True)


class ReadcastServer(ThreadingHTTPServer):
    """The server Readcast runs (and the tests run), so both listen the same way.

    The stdlib waits-in-line size is 5: a burst past that gets its connections reset instead of an answer. Raised so a burst
    of sign-in tries is answered (and refused by the guess limit) rather than dropped."""

    request_queue_size = 128


def main() -> None:
    parser = argparse.ArgumentParser(prog="pdf-podcast", description="Turn a PDF into a local podcast.")
    sub = parser.add_subparsers(dest="cmd")
    server = sub.add_parser("serve", help="Open the local page")
    server.add_argument("--host", default=HOST)
    server.add_argument("--port", type=int, default=PORT)
    extract = sub.add_parser("extract", help="Print cleaned text stats for a PDF")
    extract.add_argument("pdf")
    cli_accounts.register(sub)
    args = parser.parse_args()
    if args.cmd in cli_accounts.COMMANDS:
        raise SystemExit(cli_accounts.run(args))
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

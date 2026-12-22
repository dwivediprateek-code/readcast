"""The signed-in side of sharing: make, show and stop one episode's link. Mixed into the request handler.

These routes sit behind the ownership check, and have no busy check and no limit check: sharing works while a job
runs, and counts towards no AI limit and no storage."""

from __future__ import annotations

import os
import sys

from pdf_podcast import listens
from pdf_podcast.netrules import private_address, public_url
from pdf_podcast.store import episode_dir


def configured_public_url() -> str | None:
    """READCAST_PUBLIC_URL when it is a valid address, else None."""
    return public_url(os.environ.get("READCAST_PUBLIC_URL"))


def warn_if_public_url_is_bad() -> None:
    """Said once at start-up: a wrong address is ignored, not guessed at."""
    value = os.environ.get("READCAST_PUBLIC_URL")
    if value and configured_public_url() is None:
        print("READCAST_PUBLIC_URL is not an http(s)://host[:port] address, so it is ignored. Share links use the address in the browser.", file=sys.stderr, flush=True)


class ShareApiMixin:
    def _public_base(self) -> str:
        return configured_public_url() or self._base()

    def _share_answer(self, episode_id: str) -> None:
        token = self._auth().shares.token_for(self._account, episode_id)
        if token is None:
            self._json(200, {"shared": False})
            return
        base = self._public_base()
        self._json(200, {"shared": True, "url": f"{base}/s/{token}", "private": private_address(base)})

    def _share_stats(self, episode_id: str) -> None:
        """The listening figures of this episode's link. 404 when it has none (or isn't the caller's, which looks the same)."""
        shares = self._auth().shares
        token = shares.token_for(self._account, episode_id)
        if token is None:
            self._error(404, "Not found.")
            return
        try:
            self._json(200, listens.figures(shares.dir, token))
        except listens.Damaged:
            self._error(500, "Couldn't load listening stats.")

    def _share(self, method: str, episode_id: str, rest: str = "/share") -> None:
        if rest == "/share/stats":
            self._share_stats(episode_id)
            return
        shares = self._auth().shares
        if method == "POST":
            if not (episode_dir(episode_id) / "episode.mp3").exists():
                self._error(409, "Record this episode before sharing it.")
                return
            shares.create(self._account, episode_id)
        elif method == "DELETE":
            shares.stop(self._account, episode_id)
            self._json(200, {"shared": False})
            return
        self._share_answer(episode_id)

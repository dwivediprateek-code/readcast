"""Network rules for sign-in: guess limits, who is asking, same-origin and safe return paths."""

from __future__ import annotations

import ipaddress
import math
import threading
from collections import OrderedDict
from urllib.parse import urlparse

GUESS_LIMIT, GUESS_WINDOW, GUESS_BLOCK = 5, 15 * 60, 15 * 60
GUESS_TABLE = 10_000


def _bucket(address: str) -> str:
    try:
        ip = ipaddress.ip_address(address)
    except ValueError:
        return address
    if isinstance(ip, ipaddress.IPv6Address):
        if ip.ipv4_mapped:
            return str(ip.ipv4_mapped)
        return str(ipaddress.ip_network(f"{ip}/64", strict=False))
    return str(ip)


def minutes_text(seconds: float) -> str:
    n = max(1, math.ceil(seconds / 60))
    return "1 minute" if n == 1 else f"{n} minutes"


class GuessLimiter:
    """Counts wrong passwords per address, in memory."""

    def __init__(self, clock=None, max_entries: int = GUESS_TABLE):
        import time

        self.clock = clock or time.monotonic
        self.max_entries = max_entries
        self._rows: OrderedDict[str, dict] = OrderedDict()
        self._lock = threading.Lock()

    def __len__(self) -> int:
        return len(self._rows)

    def blocked_for(self, address: str) -> int:
        """Seconds left before this address may try again, 0 when it may."""
        key, now = _bucket(address), self.clock()
        with self._lock:
            row = self._rows.get(key)
            if not row or row["until"] <= now:
                return 0
            return math.ceil(row["until"] - now)

    def _count(self, key: str, now: float) -> None:
        """Record one miss. The caller holds the lock."""
        row = self._rows.get(key) or {"misses": [], "until": 0.0}
        if row["until"] > now:
            return  # refused tries don't extend the wait
        row["misses"] = [t for t in row["misses"] if now - t < GUESS_WINDOW] + [now]
        if len(row["misses"]) >= GUESS_LIMIT:
            row["until"], row["misses"] = now + GUESS_BLOCK, []
        self._rows[key] = row
        self._rows.move_to_end(key)
        if len(self._rows) > self.max_entries:
            for stale in [k for k, r in self._rows.items() if r["until"] <= now and not r["misses"]]:
                del self._rows[stale]
            while len(self._rows) > self.max_entries:
                self._rows.popitem(last=False)

    def miss(self, address: str) -> None:
        key, now = _bucket(address), self.clock()
        with self._lock:
            self._count(key, now)

    def attempt(self, address: str) -> int:
        """Check the block and count a try in one step under one lock, so a burst of parallel guesses can't all slip
        past the limit. Returns the seconds to wait, or 0 when the try is allowed (and counted as a miss until success() clears it)."""
        key, now = _bucket(address), self.clock()
        with self._lock:
            row = self._rows.get(key)
            if row and row["until"] > now:
                return math.ceil(row["until"] - now)
            self._count(key, now)
            return 0

    def success(self, address: str) -> None:
        with self._lock:
            self._rows.pop(_bucket(address), None)


# ---------- who is asking ----------


def _plain(address: str) -> str:
    address = (address or "").strip()
    if address.lower().startswith("::ffff:") and "." in address:
        return address[7:]
    return address


def is_trusted_peer(peer: str, local: str) -> bool:
    """True for connections from the Readcast machine itself, the only ones whose forwarding headers count."""
    peer, local = _plain(peer), _plain(local)
    return peer in ("127.0.0.1", "::1") or (bool(local) and peer == local)


def _valid_ip(text: str | None) -> str | None:
    try:
        return str(ipaddress.ip_address(_plain(text or "")))
    except ValueError:
        return None


def client_address(peer: str, local: str, headers) -> str:
    peer = _plain(peer)
    if not is_trusted_peer(peer, local):
        return peer
    found = _valid_ip(headers.get("CF-Connecting-IP"))
    if found:
        return found
    lines = headers.get_all("X-Forwarded-For") if hasattr(headers, "get_all") else [headers.get("X-Forwarded-For")]
    forwarded = ",".join(line for line in (lines or []) if line).split(",")[-1]
    return _valid_ip(forwarded) or peer


def request_is_https(peer: str, local: str, headers) -> bool:
    if not is_trusted_peer(peer, local):
        return False
    return (headers.get("X-Forwarded-Proto") or "").split(",")[0].strip().lower() == "https"


def same_origin(method: str, headers, origin: str) -> bool:
    if method in ("GET", "HEAD"):
        return True
    fetch = headers.get("Sec-Fetch-Site")
    if fetch is not None:
        return fetch.strip().lower() == "same-origin"
    return (headers.get("Origin") or "") == origin


def safe_return_path(text) -> str:
    """Only ever a path on this site; anything else lands on the library."""
    if not isinstance(text, str) or not text.startswith("/") or text.startswith("//") or len(text) > 2048:
        return "/"
    if "\\" in text or any(ord(ch) < 32 or ord(ch) == 127 for ch in text):
        return "/"
    parsed = urlparse(text)
    if parsed.scheme or parsed.netloc:
        return "/"
    return text


# ---------- where a share link points ----------

_CGNAT = ipaddress.ip_network("100.64.0.0/10")  # Tailscale lives here
_LOCAL_SUFFIXES = (".local", ".lan", ".internal", ".home.arpa", ".ts.net")


def public_url(value: str | None) -> str | None:
    """A valid public address (http or https, a host and maybe a port, nothing else) without its trailing slash, else None."""
    text = (value or "").strip()
    if text.endswith("/"):
        text = text[:-1]
    try:
        parsed = urlparse(text)
        host, _ = parsed.hostname, parsed.port
    except ValueError:
        return None
    if parsed.scheme not in ("http", "https") or not host or parsed.path or parsed.params or parsed.query or parsed.fragment or "@" in parsed.netloc:
        return None
    return text if all(ch.isalnum() or ch in ".-:[]_" for ch in parsed.netloc) else None


def private_address(url: str) -> bool:
    """True when a link to this address works only on the person's own network: plain http, localhost, a LAN or Tailscale address."""
    parsed = urlparse(url)
    host = (parsed.hostname or "").lower()
    if parsed.scheme != "https" or not host:
        return True
    if host == "localhost" or host.endswith(".localhost"):
        return True
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        return host.endswith(_LOCAL_SUFFIXES) or "." not in host
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped:
        ip = ip.ipv4_mapped
    return ip.is_loopback or ip.is_private or ip.is_link_local or ip in _CGNAT

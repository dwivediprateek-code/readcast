"""The one gate every request passes, and the sign-in and sign-out responders.

Order, for every method (spec 001, AC-001.1):
  1. A request that changes things must come from this site: otherwise 403.
  2. The private feed and share links (/s/...) answer without a session (404 unless the secret or token matches).
     A share link never reads the session, so it never signs anyone in.
  3. Static files, GET /signin and POST /signin answer without a session.
  4. No valid session: the app address shows the sign-in page, everything else is 401.
  5. A valid session reaches the normal routes.
"""

from __future__ import annotations

import html
import json
import re
import sys
import threading
from http import HTTPStatus
from urllib.parse import parse_qs, urlparse

from pdf_podcast import auth, limits
from pdf_podcast.accounts import AccountsAuth
from pdf_podcast.media import STATIC, versioned
from pdf_podcast.share_page import HEADERS as SHARE_HEADERS
from pdf_podcast.store import account_scope

SIGNIN_BODY_LIMIT = 4096
FEED_IN_LOG = re.compile(r"/feed/[^\s?]+")  # everything after /feed/, however many slashes
SHARE_IN_LOG = re.compile(r"(?<=\s)/s/\S*")  # a share link's token, and what follows it
_AUTH_LOCK = threading.Lock()


class GateMixin:
    """Mixed into the request handler, which supplies _route() and the media responders."""

    _cookie_header: str | None = None
    _account: str | None = None  # who this request is, set by the gate
    _sharing = False  # this request is under /s: the headers of a share answer are added for it

    # ----- plumbing -----

    def _auth(self) -> AccountsAuth:
        server = self.server
        with _AUTH_LOCK:
            if getattr(server, "auth", None) is None:
                server.auth = AccountsAuth()
            return server.auth

    def _peer(self) -> str:
        return self.client_address[0]

    def _local(self) -> str:
        return self.connection.getsockname()[0]

    def _is_https(self) -> bool:
        return auth.request_is_https(self._peer(), self._local(), self.headers)

    def log_message(self, fmt: str, *args) -> None:
        text = SHARE_IN_LOG.sub("/s/***", FEED_IN_LOG.sub("/feed/***", fmt % args))
        sys.stderr.write("%s %s\n" % (self.address_string(), text))

    def send_header(self, keyword: str, value: str) -> None:
        if self._sharing and keyword.lower() in ("cache-control", "set-cookie"):
            return  # under /s the gate decides these, so no responder can forget or override them
        super().send_header(keyword, value)

    def end_headers(self) -> None:
        if self._sharing:
            for name, value in SHARE_HEADERS:
                super().send_header(name, value)
        if self._cookie_header:
            self.send_header("Set-Cookie", self._cookie_header)
        super().end_headers()

    def send_error(self, code, message=None, explain=None) -> None:
        """Malformed requests get the same plain answer as everything else, never a stock error page."""
        try:
            phrase = HTTPStatus(code).phrase
        except ValueError:
            phrase = "Error"
        self.close_connection = True
        self._json(code, {"error": phrase + "."})

    def _json(self, code: int, payload) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store" if code >= 400 else "private")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _error(self, code: int, message: str) -> None:
        self._json(code, {"error": message})

    def _redirect(self, location: str) -> None:
        self.send_response(303)
        self.send_header("Location", location)
        self.send_header("Content-Length", "0")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()

    def __getattr__(self, name: str):
        # Every method the client can name goes through the gate, so none can slip past it.
        if name.startswith("do_"):
            return lambda: self._dispatch(name[3:])
        raise AttributeError(name)

    # ----- the gate -----

    def _dispatch(self, method: str) -> None:
        self._cookie_header = None
        self._account = None
        raw = self.path.split("?", 1)[0]  # as sent: urlparse would drop ;params, and the share routes accept nothing odd
        self._sharing = raw == "/s" or raw.startswith("/s/")
        path = urlparse(self.path).path
        reading = method in ("GET", "HEAD")
        try:
            if not auth.same_origin(method, self.headers, self._base()):
                self._error(403, "Blocked.")
            elif self._sharing and reading:
                self._share_request(raw)
            elif self._sharing:  # only a listening report may be sent here; share_page.py says which paths take what
                self._share_listen(raw) if method == "POST" else self._share_not_allowed(raw)
            elif reading and (path in ("/podcast.xml", "/feed") or path.startswith("/feed/")):
                self._feed_request(path)
            elif reading and path.startswith("/static/"):
                self._static(path[len("/static/") :])
            elif reading and path == "/signin":
                self._redirect("/")
            elif method == "POST" and path == "/signin":
                self._sign_in()
            elif not self._signed_in():
                if reading and path in ("/", "/index.html"):
                    state = "ready" if self._auth().accounts.has_accounts() else "unset"
                    self._signin_page(200, state, self._return_target())
                else:
                    self._error(401, "Sign in required.")
            elif method == "POST" and path == "/signout":
                self._sign_out()
            else:
                with account_scope(self._account, member=limits.is_member(self._auth().accounts.by_id(self._account))):
                    self._route(method, path)
        except (BrokenPipeError, ConnectionResetError):
            raise
        except Exception:
            self._error(500, "Something went wrong.")

    def _cookie_token(self) -> str | None:
        for part in (self.headers.get("Cookie") or "").split(";"):
            name, _, value = part.strip().partition("=")
            if name == auth.COOKIE and value:
                return value
        return None

    def _cookie(self, token: str, max_age: int) -> str:
        secure = "; Secure" if self._is_https() else ""
        return f"{auth.COOKIE}={token}; HttpOnly; SameSite=Lax; Path=/; Max-Age={max_age}{secure}"

    def _signed_in(self) -> bool:
        """True when the cookie belongs to an active account; `self._account` then says whose."""
        token = self._cookie_token()
        if not token:
            return False
        a = self._auth()
        account_id, refresh = a.sessions.check(token, a.accounts)
        if account_id and refresh:
            a.sessions.refresh(token)
            self._cookie_header = self._cookie(token, auth.SESSION_DAYS * 86400)
        self._account = account_id
        return account_id is not None

    # ----- sign-in page -----

    def _return_target(self) -> str:
        parsed = urlparse(self.path)
        target = "/" + ("?" + parsed.query if parsed.query else "")
        return auth.safe_return_path(target)

    def _signin_page(self, code: int, state: str, next_path: str, retry_after: int | None = None, username: str = "") -> None:
        page = (STATIC / "signin.html").read_text(encoding="utf-8")
        page = versioned(page).replace("{{STATE}}", html.escape(state, quote=True)).replace("{{NEXT}}", html.escape(next_path, quote=True)).replace("{{USERNAME}}", html.escape(username, quote=True))
        body = page.encode()
        self.send_response(code)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        if retry_after:
            self.send_header("Retry-After", str(retry_after))
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _sign_in(self) -> None:
        length_text = self.headers.get("Content-Length") or "0"
        if self.headers.get("Transfer-Encoding") or not length_text.isascii() or not length_text.isdigit():
            self._error(400, "That request could not be read.")
            return
        if int(length_text) > SIGNIN_BODY_LIMIT:
            self._error(413, "That request is too large.")
            return
        raw = self.rfile.read(int(length_text)) if int(length_text) else b""
        form = parse_qs(raw.decode("utf-8", errors="replace"), keep_blank_values=True)
        password = (form.get("password") or [""])[0]
        username = (form.get("username") or [""])[0]
        next_path = auth.safe_return_path((form.get("next") or ["/"])[0])
        a = self._auth()
        if not a.accounts.has_accounts():
            self._signin_page(503, "unset", next_path)
            return
        address = auth.client_address(self._peer(), self._local(), self.headers)
        wait = a.limiter.blocked_for(address)
        if wait:
            self._signin_page(429, f"locked:{-(-wait // 60)}", next_path, retry_after=wait, username=username)
            return
        if not password.strip() or not username.strip():
            self._signin_page(401, "wrong", next_path, username=username)
            return
        # The try is counted before it is checked, so a burst of parallel guesses can't all slip past the limit.
        wait = a.limiter.attempt(address)
        if wait:
            self._signin_page(429, f"locked:{-(-wait // 60)}", next_path, retry_after=wait, username=username)
            return
        account = a.accounts.verify(username, password)
        if account is None:
            self._signin_page(401, "wrong", next_path, username=username)
            return
        a.limiter.success(address)
        token = a.sessions.create(account["id"], account["generation"])
        self._cookie_header = self._cookie(token, auth.SESSION_DAYS * 86400)
        self._redirect(next_path)

    def _sign_out(self) -> None:
        self._auth().sessions.end(self._cookie_token())
        self._cookie_header = self._cookie("", 0)
        self.send_response(204)
        self.send_header("Cache-Control", "no-store")
        self.end_headers()

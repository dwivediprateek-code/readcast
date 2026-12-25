"""The signed-in person's own account: who they are, and changing their own password."""

from __future__ import annotations

import hashlib
import json

from pdf_podcast import auth, limits
from pdf_podcast import errors
from pdf_podcast.errors import GENERIC, is_public
from pdf_podcast.netrules import minutes_text
from pdf_podcast.store import DamagedFile

PASSWORD_BODY_LIMIT = 4096


class AccountApiMixin:
    """Handler methods for /api/account. The gate has already said who is asking (self._account)."""

    def _fail(self, code: int, exc: Exception) -> None:
        """Answer with the error's own message, unless it is raw tool or provider output and the asker is a member."""
        if isinstance(exc, DamagedFile):
            code = 500  # not "gone" and not the asker's mistake
        if errors.is_member() and not is_public(exc):  # the scope set at the start of the request, so a removed account is still a member
            self.log_error("request failed: %r", exc)  # the detail stays in the server log
            self._error(code, GENERIC)
        else:
            self._error(code, str(exc))

    def _account_meta(self) -> tuple[str, str]:
        """What the page needs to keep this person's browser storage apart from anyone else's on the same device."""
        account = self._who()
        if not account:
            return "", ""
        return hashlib.sha256(account["id"].encode()).hexdigest()[:12], account["role"]

    def _who(self) -> dict:
        """The signed-in account, with its role and limits."""
        return self._auth().accounts.by_id(self._account) or {}

    def _account_info(self) -> None:
        account = self._auth().accounts.by_id(self._account)
        if account is None:
            self._error(401, "Sign in required.")
            return
        self._json(200, {"username": account["username"], "role": account["role"], "usage": limits.usage(account)})

    def _too_many(self, wait: int) -> None:
        body = json.dumps({"error": f"Too many tries. Try again in {minutes_text(wait)}."}).encode()
        self.send_response(429)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Retry-After", str(wait))
        self.end_headers()
        self.wfile.write(body)

    def _change_password(self) -> None:
        length = self.headers.get("Content-Length") or "0"
        if self.headers.get("Transfer-Encoding") or not length.isascii() or not length.isdigit():
            self._error(400, "That request could not be read.")
            return
        if int(length) > PASSWORD_BODY_LIMIT:
            self._error(413, "That request is too large.")
            return
        raw = self.rfile.read(int(length)) if int(length) else b""
        a = self._auth()
        address = auth.client_address(self._peer(), self._local(), self.headers)
        wait = a.limiter.blocked_for(address)  # a blocked address is turned away before anything is hashed
        if wait:
            self._too_many(wait)
            return
        try:
            data = json.loads(raw.decode("utf-8")) if raw else {}
            current, new = data.get("current"), data.get("new")
            if not isinstance(current, str) or not isinstance(new, str):
                raise ValueError
        except (ValueError, AttributeError):
            self._error(400, "That request could not be read.")
            return
        try:
            auth.check_new_password(new)  # before the current password is looked at, so this can't be used to guess it
        except auth.PasswordError as exc:
            self._error(400, str(exc))
            return
        account = a.accounts.by_id(self._account)
        if account is None or not account["active"]:
            self._error(401, "Sign in required.")
            return
        wait = a.limiter.attempt(address)  # counted before it is checked; five parallel wrong tries still stop at five
        if wait:
            self._too_many(wait)
            return
        if not auth.verify_password(account, current):
            self._error(403, "Your current password isn't right.")  # never 401: that would sign the person out
            return
        a.limiter.success(address)
        changed, _ = a.accounts.set_password(account["username"], new)
        # Every device of this person is signed out by the new generation; this one gets a fresh session.
        token = a.sessions.create(changed["id"], changed["generation"])
        self._cookie_header = self._cookie(token, auth.SESSION_DAYS * 86400)
        self._json(200, {"ok": True})

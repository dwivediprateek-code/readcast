"""Shared test plumbing for anything that talks to the server: a private sign-in folder, a password, a client that keeps its cookie."""

import http.client
import json
import os
import shutil
import tempfile
import threading
from contextlib import contextmanager
from http.server import ThreadingHTTPServer
from pathlib import Path

os.environ["READCAST_TESTING"] = "1"  # the real ~/.config/readcast is off limits to tests

from pdf_podcast import auth, store  # noqa: E402
from pdf_podcast.accounts import Accounts  # noqa: E402
from pdf_podcast.server import Handler  # noqa: E402

PASSWORD = "correct horse battery"
FAST = 2**4  # scrypt cost for tests only


def seed_account(auth_dir, username="owner", password=PASSWORD, role="member"):
    """Make an account straight in the accounts file, the way `readcast` would. The owner is always named `owner`."""
    accounts = Accounts(auth_dir, n=FAST)
    if role == "owner":
        return accounts.set_password(None, password)[0]
    return accounts.add(username, password)


class QuietHandler(Handler):
    def log_message(self, fmt, *args):
        pass


class Response:
    def __init__(self, status, headers, body):
        self.status, self.headers, self.body = status, headers, body

    def json(self):
        return json.loads(self.body.decode())

    def text(self):
        return self.body.decode()


class Client:
    """One browser: it keeps the session cookie, and sends what a same-site page sends."""

    def __init__(self, port, same_origin=True):
        self.port = port
        self.cookie = None
        self.same_origin = same_origin
        self.extra = {}

    def request(self, method, path, body=None, headers=None, cookie=True, same_origin=None, raw=None):
        head = {"Host": f"127.0.0.1:{self.port}", **self.extra}
        if (self.same_origin if same_origin is None else same_origin) and method not in ("GET", "HEAD"):
            head["Sec-Fetch-Site"] = "same-origin"
        if cookie and self.cookie:
            head["Cookie"] = f"{auth.COOKIE}={self.cookie}"
        data = raw
        if body is not None:
            data = json.dumps(body).encode()
            head["Content-Type"] = "application/json"
        head.update(headers or {})
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=20)
        try:
            conn.request(method, path, body=data, headers=head)
            reply = conn.getresponse()
            payload = reply.read()
            response = Response(reply.status, reply.msg, payload)
            for value in reply.msg.get_all("Set-Cookie") or []:
                first = value.split(";")[0]
                name, _, token = first.partition("=")
                if name == auth.COOKIE:
                    self.cookie = token or None
            return response
        finally:
            conn.close()

    def get(self, path, **kw):
        return self.request("GET", path, **kw)

    def form(self, path, fields, headers=None, **kw):
        from urllib.parse import urlencode

        head = {"Content-Type": "application/x-www-form-urlencoded", **(headers or {})}
        return self.request("POST", path, raw=urlencode(fields).encode(), headers=head, **kw)

    def sign_in(self, password=PASSWORD, next_path="/", username="owner"):
        reply = self.form("/signin", {"username": username, "password": password, "next": next_path})
        assert reply.status == 303, reply.status
        return reply

    def call(self, method, path, body=None):
        """A signed-in JSON call; returns the parsed answer."""
        reply = self.request(method, path, body=body)
        assert reply.status < 400, (reply.status, reply.body[:200])
        return reply.json()


class ServerCase:
    """Mixin for unittest.TestCase: a running server with its own sign-in folder and a password set."""

    set_password = True

    def start_auth_server(self, handler=QuietHandler):
        self.auth_dir = Path(tempfile.mkdtemp(prefix="readcast-auth-test-")) / "readcast"
        self._old_env = os.environ.get("READCAST_AUTH_DIR")
        os.environ["READCAST_AUTH_DIR"] = str(self.auth_dir)
        self.account = seed_account(self.auth_dir, role="owner") if self.set_password else None
        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        self.port = self.httpd.server_port
        self.client = Client(self.port)

    def stop_auth_server(self):
        self.httpd.shutdown()
        self.httpd.server_close()
        if self._old_env is None:
            os.environ.pop("READCAST_AUTH_DIR", None)
        else:
            os.environ["READCAST_AUTH_DIR"] = self._old_env
        shutil.rmtree(self.auth_dir.parent, ignore_errors=True)

    def new_client(self, **kw):
        return Client(self.port, **kw)

    @contextmanager
    def in_scope(self, account=None):
        """Call the store as this account (the owner by default), the way a request would."""
        account = account or self.account
        with store.account_scope(account["id"]):
            store.ensure_account_root()
            yield account

    def enter_scope(self, account=None):
        """Act as this account (the owner by default) for the rest of the test."""
        account = account or self.account
        token = store.current_account.set(account["id"])
        self.addCleanup(store.current_account.reset, token)
        store.ensure_account_root(account["id"])
        return account

    def change_password(self, password, username=None):
        """What `readcast set-password [username]` does, from outside the running server."""
        return Accounts(self.auth_dir, n=FAST).set_password(username, password)

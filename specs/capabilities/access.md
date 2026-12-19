# Access

Covers: Owner sign-in, session cookies, guess limiting, same-origin protection, and password management
Last changed by: 001-user-login

How this part of the product behaves today. Read this, not old feature folders, to learn current behaviour. Feature folders keep the history; this file keeps the present.

## Rules

### Default-deny access gate

Every HTTP request on every method (`GET`, `HEAD`, `POST`, `PUT`, `DELETE`) passes one gate before route matching, regardless of whether it arrives via the public tunnel, Tailscale, LAN, or `127.0.0.1`. Without a valid session, `/` and `/index.html` return a standalone sign-in page (app name, password field, and **Sign in** button only — no header, episode titles, covers, or counts), and every other non-open route answers `401` with `Cache-Control: no-store`. Only the sign-in page, `POST /signin`, `GET /signin` (which redirects `303` to `/`), `/static/` assets, and the private feed (`/feed/<secret>/...`) are reachable without a session; if no password has been set yet, the sign-in page instructs the owner to run `readcast set-password` on the machine and blocks sign-in (`503`).

From: AC-001.1

### Sign-in on phone and desktop

When a password is set, the sign-in page renders a real HTML `<form method="post" action="/signin">` with password-manager autofill attributes, a `>= 16 px` password field that does not zoom on mobile, and a show/hide toggle reachable by touch and `Tab`. Submitting the right password sets an `HttpOnly`, `SameSite=Lax` session cookie (`Secure` only when the request arrived over HTTPS from a trusted peer), redirects (`303`) to the requested internal Readcast path (or `/` for any external or unsafe target), and keeps the device signed in until 30 days pass without a visit (refreshed at most once per day).

From: AC-001.2

### Wrong password, guess limiting, and same-origin protection

Submitting a wrong password returns `401` with `"That password isn't right."`, clears and focuses the field, and reveals nothing else; empty or whitespace-only input is blocked on the client, and a busy state prevents double-submit from sending duplicate requests. Five wrong tries from the same client address (grouping IPv6 by `/64`, reading `CF-Connecting-IP` or rightmost `X-Forwarded-For` only from trusted peers) within 15 minutes block that address for 15 minutes with `429`, `Retry-After`, and `"Too many tries. Try again in N minutes."` (`"1 minute"` when singular) without checking the password or extending the block; a right password clears the counter. Every non-`GET`/`HEAD` request (including `/signin` and `/signout`) must pass `Sec-Fetch-Site: same-origin` or a matching `Origin` header, otherwise it answers `403`.

From: AC-001.3

### Sign out and expired sessions

Phone and desktop share a single **Account** menu button in the header. Choosing **Sign out** ends the session on the server (`POST /signout`), stops audio playback, clears lock-screen media metadata and the tab title, and returns to the sign-in page at `/`; any other open tab on that session sees the sign-in page on its next request. When a session expires or is ended mid-task, mutating requests are rejected (`401`), the app preserves any unsaved script edit in `sessionStorage`, shows `"You were signed out. Sign in again to keep working."`, and restores and saves the edit after re-signing in; background script and recording jobs already running on the server finish normally.

From: AC-001.4

### Setting and changing the password

Running `readcast set-password` (or `pdf-podcast set-password`) in a terminal on the Readcast machine prompts twice with hidden input for a 12–1,024 character password (no spaces trimmed), stores it as a salted `hashlib.scrypt` hash in `~/.config/readcast/password.json` (`0600`), and bumps a generation number so every existing session on every device is invalidated on the next request without restarting the server. Non-terminal input, mismatched entries, or out-of-range lengths exit with status `1` and leave the password and active sessions untouched; forgotten passwords are recovered the same way.

From: AC-001.6

## Not in this area

- Private podcast feed links, RSS XML, and secret rotation: see [feed.md](feed.md).

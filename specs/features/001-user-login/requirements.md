# 001 Owner sign-in and private feed

Status: Implementing
Implements: R-007, R-005
Devices: both
Capabilities: access, feed

## Story

As the owner, I want Readcast to ask for my password before showing or changing anything, and my podcast feed to work only through a private link, so that I can reach it at `readcast.prateekdwivedi.com` without strangers listening to my episodes, spending my LLM quota or deleting my work.

## Acceptance criteria

### AC-001.1 Nothing is reachable without signing in

- **Given** a visitor with no valid session, on any address (public hostname, Tailscale, LAN or `127.0.0.1`)
- **When** they open the app (`/`, `/index.html`, with any query) or send any other request, with any method including `HEAD`
- **Then** the app address returns a standalone sign-in page that shows only the app name, the password field and the button: no header, episode titles, covers or counts
- **And** every other address answers `401` with no data, including addresses that don't exist, so a stranger can't tell which routes exist
- **And** only these are open without a session: the sign-in page, `POST /signin` (and `GET /signin`, which sends the visitor to `/`), `/static/` files, and the private feed (AC-001.5, which answers `404` rather than `401` when the secret is wrong)
- **And** a request that arrives through the tunnel is treated like any other: being on the machine or the local network never skips sign-in
- **And** if no password has been set yet, the sign-in page says "No password set. Run `readcast set-password` on the Readcast machine." and nobody can sign in

### AC-001.2 Sign in on phone and desktop

- **Given** the sign-in page, with a password set
- **When** the owner types the right password and taps **Sign in** on a phone, or presses `Enter` on a desktop
- **Then** they land on the address they first opened (same episode and view), or the library if they opened `/`, and stay signed in on that device until 30 days pass without a visit
- **And** the form is a real HTML form, so phone and browser password managers offer autofill and "save password"; the field doesn't zoom the page on a phone and has a show/hide toggle reachable by touch and by `Tab`
- **And** the return address is only ever a path on Readcast itself; anything else lands on the library

### AC-001.3 Wrong password and repeated guessing

- **Given** the sign-in page
- **When** the owner submits a wrong password
- **Then** they see "That password isn't right." under the field, the field is cleared and focused, and nothing else is revealed
- **And** after 5 wrong tries from the same address within 15 minutes, that address is refused for 15 minutes with "Too many tries. Try again in N minutes." (N rounded up, "1 minute" when singular); refused tries don't extend the wait or check the password, and the right password from another address still works
- **And** an empty or spaces-only field can't be submitted, and the button shows a busy state so a double tap or double `Enter` sends one attempt

### AC-001.4 Sign out and expired sessions

- **Given** the owner is signed in, on any screen
- **When** they choose **Sign out** from the account menu (the same single menu button on phone and desktop)
- **Then** the session ends on the server, playback stops, the lock-screen and tab title no longer show the episode, and the sign-in page appears at `/`
- **And** any other tab of that session, on its next request (including background progress checks and voice previews), shows the sign-in page instead of acting
- **And** when a session expires or is ended while the owner is mid-task, the request is not applied, the app says "You were signed out. Sign in again to keep working.", keeps any unsaved script edit in that tab, and after sign-in returns to the same episode and view and saves the edit
- **And** jobs already running on the server (script writing, recording) finish normally

### AC-001.5 Private podcast feed

- **Given** the owner is signed in
- **When** they choose **Podcast feed** from the account menu (it replaces today's header "RSS feed" link)
- **Then** they see the full private feed address (`<the address they are using>/feed/<secret>/podcast.xml`) with a **Copy** button that works by tap and by click, falls back to selecting the text when copying isn't allowed, and a note that anyone with the link can listen
- **And** the feed's audio, cover and chapter links carry the same secret, answer `GET` and `HEAD`, and stream audio with `Range` (`206`), so podcast apps play episodes without signing in
- **And** **Reset link** (with a confirmation) makes a new secret; the old feed address and every old episode link in it then answer `404`
- **And** the old `/podcast.xml` address answers `404`, and a wrong or missing secret answers `404` too, never revealing that the feed exists
- **And** the secret is created when the password is first set, and stays the same when the password changes

### AC-001.6 Setting and changing the password

- **Given** a terminal on the Readcast machine
- **When** the owner runs `readcast set-password` and types a new password twice (12 to 1,024 characters, hidden while typing, no spaces trimmed)
- **Then** the password is saved as a slow salted hash, never in plain text, and every existing session on every device is signed out at once, without restarting the server
- **And** a too-short, too-long or mismatched entry is refused with a clear message, the command exits with an error, and nothing changes
- **And** a forgotten password is recovered the same way, from the machine

## Non-functional requirements

Design recorded in [ADR 0001](../../../docs/adr/0001-owner-sign-in-model.md).


- **Default deny:** one central check runs before route matching for every method; a test walks every route the server knows, plus an unknown path, and proves each one outside the open list in AC-001.1 refuses an anonymous request.
- **Sessions:** random 256-bit token in an `HttpOnly`, `SameSite=Lax` cookie, stored hashed on the server, new token on every sign-in. The cookie is `Secure` when the request came over HTTPS; on plain HTTP (Tailscale, LAN, localhost) it isn't, or sign-in there would fail (D-013). The 30-day expiry is refreshed in the cookie and on disk at most once a day per session.
- **Trusted proxy headers:** `X-Forwarded-Proto`, `CF-Connecting-IP` and `X-Forwarded-For` count only when the connection comes from the Readcast machine itself: `127.0.0.1`, `::1`, or the address the server is listening on (the tunnel connects to the Tailscale address `100.86.131.2:8020`, so its connections come from that address). Connections from any other device ignore them. The client address is `CF-Connecting-IP`, else the rightmost `X-Forwarded-For` entry; IPv6 addresses are grouped by `/64`. This also changes today's feed base-address logic, which trusts `X-Forwarded-Proto` from anyone.
- **Cross-site requests:** every request other than `GET`/`HEAD`, sign-in and sign-out included, needs `Sec-Fetch-Site: same-origin`, or, when that header is absent, an `Origin` equal to Readcast's own origin (scheme from the trusted proxy rule above). Missing both, `Origin: null` or `same-site` answer `403`.
- **Guess limiting:** wrong tries are counted in memory per client address (bounded table, reset on restart), answer `429` with `Retry-After`, and clear after a right password. The sign-in body is capped at 4 KB.
- **Password hashing:** `hashlib.scrypt` with its parameters stored next to the salt and hash, so the cost can be raised later; compared with `hmac.compare_digest`.
- **Shared state between CLI and server:** the CLI writes the password file atomically; the running server notices the change on its next request. The server alone writes the session file. A password change bumps a generation number that makes all older sessions invalid.
- **Secrets on disk:** the password hash, session hashes and feed secret live outside the repository (default `~/.config/readcast/`, overridable by an environment variable for tests), with owner-only permissions (`0600`).
- **Caching:** signed-in responses and feed responses send `Cache-Control: private` so the tunnel's CDN never stores covers or audio; `401`, `404` and sign-in responses send `no-store`. Only `/static/` keeps long caching.
- **Logs and errors:** never record the password, cookies, session tokens or any path segment after `/feed/`. Open routes (sign-in, feed) answer errors with a generic message, never exception text.
- **No new dependencies:** Python standard library only; zero frontend build step stays.
- **Speed:** the session check adds under 5 ms to a request.
- The sign-in page and account menu follow `docs/sdd/ui-rules.md` and `docs/sdd/design-craft.md`, light and dark, at phone and desktop sizes. Theme, highlight mode and playback positions stay in the browser after sign-out (one owner, nothing private in them); unsaved drafts held for re-sign-in are cleared on explicit sign-out.

## Out of scope

- More than one account, invitations, sign-up, and per-user episode isolation (roadmap `002-multi-user`).
- Email, magic links, passkeys, social login and two-factor sign-in.
- Resetting a forgotten password from the browser (only from the machine, AC-001.6).
- A "signed-in devices" list or signing out other devices from the app (changing the password does this, AC-001.6).
- Per-episode sharing links.
- Rate or cost limits on script generation beyond requiring sign-in.
- Hiding exception text from the signed-in owner on non-open routes.

## Open questions

None.

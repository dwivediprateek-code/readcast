# 001 Owner sign-in and private feed: plan

Status: Agreed

Spec: [requirements.md](requirements.md). Decisions: `specs/interview/decision-log.md` D-002 to D-021. Read both before starting; this plan doesn't repeat the criteria.

## Approach

1. **One new server module, `src/pdf_podcast/auth.py`,** holds all sign-in rules as plain functions and small classes with no HTTP in them: password hashing (`hashlib.scrypt`), password file with a generation number, session store, guess limiter, client-address and trusted-proxy rules, same-origin check, return-path check, and the feed secret. Easy to unit test exhaustively.
2. **One gate in `Handler`, in this order, for every method:**
   1. Non-`GET`/`HEAD` request failing the same-origin check → `403` (sign-in and sign-out included).
   2. `GET`/`HEAD` `/feed/…` or `/podcast.xml` → feed handler (`404` on a wrong or missing secret, and always for `/podcast.xml`), no session needed.
   3. `GET`/`HEAD` `/static/…`, `GET /signin` (→ `303` to `/`), `POST /signin` → served without a session.
   4. No valid session: `GET`/`HEAD` of `/` or `/index.html` → sign-in page (`200`, `no-store`); anything else → `401` JSON (`no-store`).
   5. Valid session → today's routing.
   `do_HEAD` goes through the same gate and the same routing as `do_GET`, and no responder writes a body for `HEAD` (`_json`, `_error`, `_feed`, `_chapters`, sign-in page all check `self.command`).
3. **Sign-in page is static HTML** (`static/signin.html` + `static/signin.js`) with a real `<form method="post" action="/signin">`, a hidden `username` field (`autocomplete="username"`, value `owner`) and `autocomplete="current-password"`, and the same inline theme bootstrap as `index.html`. The server fills two placeholders with safe values only: the state (`ready`, `wrong`, `locked:N`, `unset`) and the HTML-escaped return path. A failed `POST /signin` answers with that page and status `401` (wrong), `429` + `Retry-After` (locked) or `503` (unset); success answers `303` to the return path with the new cookie.
4. **Auth state lives on the server object,** created lazily (`self.server.auth`), never as module globals, so each test server is isolated. Files live in `READCAST_AUTH_DIR` (default `$XDG_CONFIG_HOME/readcast`, else `~/.config/readcast`), directory `0700`, files `0600`, every write is `os.open(tmp, O_WRONLY|O_CREAT|O_EXCL, 0o600)` + `os.replace`. One writer per file: `password.json` by `readcast set-password` only; `sessions.json` and `feed.json` by the server only, under one lock. The server re-reads `password.json` when `(st_mtime_ns, st_ino, st_size)` changes, so a password change takes effect on the next request.
5. **Trusted peer** (D-020): the connection's peer address, with `::ffff:` stripped, is `127.0.0.1`, `::1`, or equal to `self.connection.getsockname()[0]` (the address this connection arrived on, which also works if the server is bound to `0.0.0.0`).
6. **Front end:** shared helpers move to `static/core.js`; new `static/account.js` holds the account menu (Podcast feed dialog, Sign out) and the "signed out mid-task" handling; new raw sizes and radii go in a new `static/tokens.css` (the token linter allows raw values only there). `app.js` gets only a few hook lines and ends below its 1312-line baseline.

## Alternatives rejected

- **Sign-in as an overlay inside the app (fetch-based):** phone password managers save fetch-only logins unreliably, and the app shell would load episode chrome for strangers.
- **Redirect to `/signin?next=…`:** a visible return parameter invites open-redirect mistakes; serving the page at the address asked for keeps the return path implicit.
- **Signed stateless cookies (no session file):** can't sign out on the server or sign everything out on password change without a revocation list, which is a session file anyway.
- **SQLite for sessions:** a JSON file with one writer is enough for one owner and a handful of devices; boring and inspectable.
- **A web framework or auth library:** the server is stdlib `http.server`; adding a framework for one gate is a large rewrite. Stdlib covers it (D-008).
- **Python Playwright for browser tests:** the owner's other projects use `@playwright/test` 1.65.1, whose browsers are already in `~/.cache/ms-playwright` (chromium-1255, webkit-2388), so no download and the same tooling everywhere.

## Data and API changes

**New files outside the repo (no episode data changes):**

| File | Writer | Contents |
|---|---|---|
| `password.json` | CLI only | `{"v":1,"salt":hex,"hash":hex,"n":32768,"r":8,"p":1,"generation":int,"set_at":iso}` |
| `sessions.json` | server only | `{sha256(token): {"generation":int,"expires":iso,"refreshed":iso}}`; expired rows pruned on write |
| `feed.json` | server only | `{"secret": token_urlsafe(32)}`; created only when `password.json` exists and `feed.json` doesn't (never on an anonymous feed probe before a password is set) |

scrypt: `n=2**15, r=8, p=1, maxmem=64 MiB`, 16-byte salt, 64-byte key. `set_password` takes an optional lower `n` for tests only.

**HTTP changes:**

| Route | Change |
|---|---|
| every route | gated as in Approach step 2. `Cache-Control: private` on every signed-in and feed response (including `_file`'s `.png` branch, `_audio`, `_json`, `_feed`); `no-store` on `401`/`403`/`404`, the sign-in page and `/signin` responses; long caching only for `/static/` fonts |
| `GET /signin` | `303` to `/` |
| `POST /signin` | form fields `password`, `next`, `username` (ignored); body ≤ 4 KB; a missing or malformed `Content-Length` gets a generic error |
| `POST /signout` | `204`, deletes the session row, clears the cookie |
| `GET /api/feed` | `{"path": "/feed/<secret>/podcast.xml"}`; the client prefixes `location.origin` |
| `POST /api/feed/reset` | new secret, returns the same shape |
| `GET/HEAD /feed/<secret>/podcast.xml` | the RSS feed |
| `GET/HEAD /feed/<secret>/episodes/<id>/{audio,cover,chapters.json}` | same responders as the signed-in routes, `Range` supported |
| `GET /podcast.xml` | now `404` |

`rss_xml` changes signature to `rss_xml(origin, media_base, rows)`: `<channel><link>` stays `<origin>/` (no secret), and enclosure, image and chapter links are `<media_base>/episodes/<id>/{audio,cover,chapters.json}` with `media_base = <origin>/feed/<secret>`, exactly matching the routes above. `tests/test_phase35.py` updates with it.

Cookie: `readcast_session`, `HttpOnly; SameSite=Lax; Path=/; Max-Age=2592000`, plus `Secure` when the request came over HTTPS (D-013, D-020). Re-sent with a fresh `Max-Age` when the session's `refreshed` is over a day old.

**CLI:** `readcast set-password` (also `pdf-podcast set-password`) uses `getpass` twice; refuses with exit code 1, leaving `password.json` and sessions untouched, when stdin isn't a terminal, the entries differ, or the length is outside 12–1,024 characters. Tests call `auth.set_password(dir, password)` directly.

**Migration:** none for episodes. After deploy, the owner runs `readcast set-password` once, then re-subscribes podcast apps to the private link (accepted in D-003).

**Rollback:**
1. **Stop the public tunnel first** (`systemctl --user stop cloudflared-readcast`), because the previous version has no sign-in and would be public again.
2. Check out the previous commit and restart Readcast; `/podcast.xml` comes back; nothing in `episodes/` was touched.
3. **Keep `~/.config/readcast/`** for a temporary rollback, so rolling forward keeps the same feed secret and podcast subscriptions. Delete it only when removing the feature for good.

## Tasks

Each task is one commit on `feat/001-user-login` that leaves `bash scripts/check.sh --feature <its tests>` green. Commits end with `Spec: 001`.

- [ ] 1. **Make room (behaviour-preserving, Boy Scout).** `server.py` is 1,154 lines. Move the background job runners (`_Cancelled` … `_complete_json_retry`, today lines ~76–403) to `src/pdf_podcast/jobs.py`, and the media/feed responders (`_base`, `_feed`, `_cover`, `_chapters`, `_static`, `_file`, `_audio`, `parse_range`, `_split_episode`) to a `MediaMixin` in `src/pdf_podcast/media.py`; `server.py` re-exports `parse_range` and anything else existing tests import. Move `h`, `$`, `store` and `api` from `app.js` to `static/core.js`, loaded before `app.js` in `index.html`. **Don't touch the file-size baseline** (it stays 1312 until task 5). No behaviour change. Tests: full existing suite. (no AC; enables all)
- [ ] 2. **Auth rules and the CLI.** `src/pdf_podcast/auth.py` and the `set-password` subcommand in `main()`. Contents: `set_password`, `verify_password`, `PasswordFile` (stat-key cached), `SessionStore` (`create`, `check` → valid + refresh-needed, `end`), `GuessLimiter` (per address, IPv6 `/64`, 5 misses in 15 min → 15-min block, bounded to 10,000 entries, cleared on success, blocked tries skip scrypt, injectable clock), `client_address(peer, local, headers)`, `is_trusted_peer(peer, local)`, `request_is_https(peer, local, headers)`, `same_origin(method, headers, origin)`, `safe_return_path(text)`, `FeedSecret` (`get`, `reset`, created only when a password exists), `atomic_write(path, data)`. Tests: `tests/test_auth.py`. (AC-001.3, AC-001.6; rules for AC-001.1, .2, .4, .5)
- [ ] 3. **The gate and the sign-in page.** In `server.py`: the gate (Approach step 2), `do_HEAD` routed like `do_GET` with no bodies, `POST /signin`, `GET /signin`, `POST /signout`, cookie and cache headers, `_base()` using `auth.request_is_https`, `log_message` masking `/feed/[^/\s?]+`, generic error text on open routes. Add `static/signin.html`, `static/signin.js` (show/hide toggle; `submitting` flag + `preventDefault` so double tap or double `Enter` sends once; blocks empty or spaces-only; renders the state, with "1 minute" singular; shows and then removes `sessionStorage` `readcast-expired`), `static/tokens.css`, and sign-in styles in `app.css` using only tokens (add `input[type=password]` to the existing field rule). **Update `tests/test_import_api.py` and `tests/test_recorded.py`** to use a temp `READCAST_AUTH_DIR`, sign in through a shared helper in `tests/auth_helpers.py`, and send `Sec-Fetch-Site: same-origin`; no test may read the real `~/.config/readcast` (the helper sets the env var in `setUp`, and `auth` refuses the default directory when `READCAST_TESTING=1`). Add Playwright tooling: `package.json` (pinned dev dependencies, Q1), `playwright.config.mjs` (`workers: 1`, `fullyParallel: false`, projects `desktop` = Desktop Chrome and `phone` = iPhone 13 on webkit), `e2e/fixtures.mjs` that starts **one `readcast serve` per test file on a free port with its own temp `PDF_PODCAST_HOME` and `READCAST_AUTH_DIR`** and seeds the password with `python -c` (so lockouts, resets and password changes never leak between tests); add `node_modules/` and `playwright-report/` to `.gitignore`; add a `browser tests` step to the full run in `scripts/project-checks.sh` (not `--fast`, not `--feature`). Tests: `tests/test_auth_routes.py`, `e2e/signin.spec.mjs`. (AC-001.1, AC-001.2, AC-001.3, AC-001.6 live change)
- [ ] 4. **Private feed.** `/feed/<secret>/…` routes for `GET` and `HEAD` with `Range`, `hmac.compare_digest` on the secret, `404` for wrong/missing secret and for `/podcast.xml`; the new `rss_xml(origin, media_base, rows)`; `GET /api/feed`, `POST /api/feed/reset`. Tests: `tests/test_feed_routes.py`, `tests/test_phase35.py`. (AC-001.5)
- [ ] 5. **Account menu and signed-out handling in the app.** `static/account.js`: one header menu button (same on phone and desktop) replacing the "RSS feed" link, with **Podcast feed** (dialog: full link; Copy uses `navigator.clipboard?.writeText` and falls back to selecting the text when it's missing or refused; "Anyone with this link can listen."; Reset link with confirm) and **Sign out** (clear `saveTimer` and the poll timer, set `dirty = false`, clear held drafts, pause and `removeAttribute("src")` + `load()` the audio, clear `navigator.mediaSession.metadata`, set `document.title = "Readcast"`, `POST /signout`, `location.replace("/")`). Signed-out handling: `core.js` `api()` and a `request()` used by `hear()` call `signedOut()` on any `401`; `save()` in `app.js` keeps `dirty = true` until the `PUT` succeeds (today it clears it first, which would lose the edit). `signedOut()`: if `draft` has unsaved changes, stash `{episode, draft}` in `sessionStorage`, set `readcast-expired`, set `dirty = false` so `beforeunload` doesn't block, then `location.reload()`. The audio element's `error` event checks the session (`GET /api/episodes` → `401` → `signedOut()`), so Play and Download on a signed-out Listen tab show sign-in instead of a "would not play" toast. In `adopt()`, call `restoreHeldDraft(data)` **before** `drawEpisode()`; it puts the stash into `draft`, marks it dirty and schedules a save. At the end, lower the `app.js` file-size baseline once with `--write-baseline`. Tests: `e2e/account.spec.mjs`. (AC-001.4, AC-001.5)
- [ ] 6. **Docs and full check.** README: "Signing in" (`readcast set-password`, 30 days, sign out, forgotten password) and "Podcast feed" (private link, reset, re-subscribe once); remove `/podcast.xml` mentions; add the rollback steps above. Fill the automated rows of `validation.md`. Run the full `bash scripts/check.sh`. (all)

## Test strategy

**Unit, `tests/test_auth.py` (fast, no network, no server):** hash round trip and stored parameters; wrong password; 12/1,024 boundaries, no trimming, spaces-only refused; generation bump invalidates older sessions; session expiry at 30 days and once-a-day refresh; token stored hashed (raw token never in the file); limiter: 5th miss blocks, 6th refused without calling scrypt (mock), window and block timing with an injected clock, `N` rounded up, other address unaffected, success clears, IPv6 `/64` grouping, table bound; `client_address` and `is_trusted_peer` with loopback, `::ffff:` forms, the local socket address, and another device's address (headers ignored), rightmost `X-Forwarded-For`, `CF-Connecting-IP` preferred; `request_is_https`; `same_origin` matrix (`same-origin` ok; `same-site`, `cross-site`, `Origin: null`, mismatched `Origin`, both missing → refuse; `GET`/`HEAD` exempt); `safe_return_path` (`/`, `/?episode=…` ok; `//evil`, `https://…`, `/\evil`, empty → `/`); files are `0600` and the directory `0700`; a password file replaced within the same mtime tick is still noticed; `FeedSecret` isn't created without a password; CLI refuses non-terminal stdin, mismatch and bad lengths with exit 1 and leaves the files unchanged.

**Server, `tests/test_auth_routes.py` and `tests/test_feed_routes.py` (real `ThreadingHTTPServer` on port 0 in a thread, temp dirs):**
- Every-route test: a table of every route `server.py` serves (every method) plus `/api/nope`, `/nope` and `POST /`; anonymous → `401` (app address `GET`/`HEAD` → sign-in page; open list → served). A guard test fails if a route string appears in `server.py` or `media.py` that the table doesn't list.
- `HEAD` follows the same gate and returns no body on `401`, sign-in page, feed, cover and chapters; `/static/missing.css` → `404`.
- `GET /signin` → `303` to `/`. Sign-in success sets the cookie (with `Secure` only when `X-Forwarded-Proto: https` from a trusted peer), `303` to a safe return path; wrong → `401` page; locked → `429` + `Retry-After`; unset → `503` page with the set-password text; a 5 KB body → refused with a generic message; a malformed `Content-Length` → generic message, no exception text.
- Sign-out ends the session; the old cookie then gets `401`.
- Password change via `auth.set_password` while the server runs → old cookie `401` on the next request; a refused change (bad length) leaves the old cookie working.
- Same-origin `403` on `POST/PUT/DELETE`, including `/signin` and `/signout`, checked before anything else.
- Cache headers: signed-in cover, audio and JSON `private`; feed XML, audio and cover `private`; `401`/`404`, sign-in page and `/signin` responses `no-store`.
- Logs: capture stderr; requests to `/feed/<secret>` and `/feed/<secret>/podcast.xml` show `/feed/***`; no cookie or password value appears.
- Feed: wrong/missing secret and `/podcast.xml` → `404`; right secret → feed whose `<link>` has no secret and whose media links all start with `<origin>/feed/<secret>/episodes/`, and each link resolves; `HEAD` on feed, audio, cover and chapters → `200` with headers and no body; audio `Range` → `206`; reset → old links `404`, new ones work; password change keeps the secret; no `feed.json` appears from an anonymous probe before a password is set.
- Running jobs: start a stubbed script job, sign out and change the password; the job still finishes and writes its result.

**Browser, Playwright (`desktop` Chrome with keyboard and mouse, `phone` iPhone 13 webkit with touch), one server per test file, about 10 tests run on both projects:**

| Criterion | Browser test |
|---|---|
| AC-001.1 | anonymous visit to `/?episode=x` shows only the sign-in form (no header, bar or titles); unset state text |
| AC-001.2 | sign in by tap (phone) / `Enter` (desktop) lands on the asked episode; show/hide toggle by tap and by `Tab`+`Enter`; field font size ≥ 16 px; `autocomplete` attributes present |
| AC-001.3 | wrong password message, field cleared and focused; empty and spaces-only can't submit; double submit sends one request; locked state text with "1 minute" and "N minutes" |
| AC-001.4 | Sign out from the menu with an unsaved edit: no leave-page prompt, playback stops, `mediaSession.metadata` is null, sign-in shows and no "signed out" notice; a second tab's next action (a save, a background progress check, a voice preview) shows sign-in; expiry mid-edit (session deleted server-side) keeps the edit, shows the notice, and saves after signing back in; Play on a signed-out Listen tab shows sign-in |
| AC-001.5 | Podcast feed dialog shows the full link; Copy works by tap and click; with `navigator.clipboard` removed (`addInitScript`), Copy selects the text instead; Reset with confirm changes the link |
| AC-001.6 | terminal-only parts are unit and server tests; the browser test changes the password while a page is open and checks the next action shows sign-in |
| a11y | axe on the sign-in page and the open account menu and feed dialog, light and dark |

## Risks and stop points

- **New dev dependencies need the owner's yes** (question Q1 in the plan summary, recorded in D-021). If declined, browser criteria are verified by hand in `sdd-validate` and recorded in `validation.md`.
- **Stop and ask** if the tunnel setup differs from `~/.cloudflared/config.yml` → `http://100.86.131.2:8020`.
- **Stop and ask** before touching anything in `episodes/`, the live `~/.config/readcast/`, the running service or `~/.cloudflared/`. Tests use temp dirs only.
- **Stop and ask** if `app.js` can't end task 5 below 1312 lines, if the token baseline (93) would rise, or if any extraction in task 1 needs a behaviour change.
- **Likely to go wrong:** a route added without passing the gate (the every-route guard test catches it); a `HEAD` responder writing a body (server tests check); `beforeunload` blocking a reload or sign-out (set `dirty = false` first); webkit dropping a non-`Secure` cookie on `http://127.0.0.1` (it shouldn't; if it does, stop and report); scrypt making tests slow (use a lower `n` in tests).
- **Deploy is the owner's step, not the builder's:** run `readcast set-password`, restart the service, re-subscribe podcast apps. The builder never restarts the live service.

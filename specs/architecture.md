# Architecture: Readcast

High-level module boundaries and responsibilities. Readcast is a single-process Python standard-library HTTP server (`ThreadingHTTPServer`) with zero-build static frontend assets.

## Backend (`src/pdf_podcast/`)

- **`server.py`**: HTTP server entrypoint, CLI (`serve`, `set-password`), and authenticated API routing. Delegates pre-routing access control to `gate.py`, media/feed responses to `media.py`, and background work to `jobs.py`.
- **`gate.py` (`GateMixin`)**: Central pre-routing access gate and `/signin` / `/signout` handlers. Enforces same-origin on non-`GET`/`HEAD` requests, routes `/feed/<secret>/...` without a session, serves `/static/`, `GET /signin`, and `POST /signin`, and returns the sign-in page or `401` when unauthenticated. Masks `/feed/...` secrets in request logs.
- **`auth.py`**: Pure-Python standard-library authentication rules with no HTTP coupling: `scrypt` password hashing, stat-cached `PasswordFile` with generation numbers, `SessionStore`, `GuessLimiter`, trusted-peer and client-address resolution, same-origin and return-path validation, `FeedSecret`, and atomic `0600` file writes in `READCAST_AUTH_DIR` (`~/.config/readcast/` by default).
- **`media.py` (`MediaMixin`)**: File and feed responders for static assets, episode audio (`Range` `206`), covers, `chapters.json`, and RSS XML (`_base`, `_feed`, `_cover`, `_chapters`, `_static`, `_file`, `_audio`).
- **`jobs.py`**: Background episode job runners (script generation, section rewriting, and TTS rendering) with cancellation and busy-state tracking, independent of client HTTP sessions.
- **`publish.py`**: Deterministic cover rendering, ID3 chapter embedding, and `rss_xml(origin, media_base, rows)` feed generation.
- **`store.py`, `ingest.py`, `extract.py`, `import_script.py`, `script.py`, `providers.py`, `speak.py`, `mix.py`, `music.py`, `timing.py`, `voices.py`**: Episode persistence, multi-source ingestion, LLM script generation, and Kokoro-82M speech synthesis pipeline.

## Frontend (`src/pdf_podcast/static/`)

- **`core.js`**: Shared DOM helpers (`h`, `$`), `store`, `api()`, and `request()` wrappers (including `401` → `signedOut()` handling).
- **`account.js`**: Header **Account** menu, **Podcast feed** dialog (copy with selection fallback, reset confirmation), **Sign out** cleanup, and mid-task expired-session draft preservation/restoration.
- **`signin.html` / `signin.js` / `signin.css`**: Standalone sign-in page with password-manager autofill, show/hide toggle, busy submit guard, and error/lockout/unset states.
- **`app.js` / `app.css` / `index.html` / `tokens.css`**: Main library, script editor, and synchronized read-along player, using design tokens in `tokens.css`.

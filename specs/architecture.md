# Architecture: Readcast

High-level module boundaries and responsibilities. Readcast is a single-process Python standard-library HTTP server (`ThreadingHTTPServer`) with zero-build static frontend assets.

## Backend (`src/pdf_podcast/`)

- **`server.py`**, **`episode_create.py`**, **`episode_jobs.py`**: HTTP server entrypoint, CLI wiring, and authenticated API routing with per-episode ownership checks before body or busy checks. Delegates pre-routing access control to `gate.py`, account endpoints to `account_api.py`, media/feed responses to `media.py`, and background work to `jobs.py`. Holds an exclusive `flock` on `READCAST_AUTH_DIR/server.lock` while serving.
- **`gate.py` (`GateMixin`)**, **`account_api.py`**: Central pre-routing access gate, `/signin` (with username + password) / `/signout` handlers, and in-app `/api/account` + `/api/account/password` endpoints. Enforces same-origin on non-`GET`/`HEAD` requests, routes `/feed/<secret>/...` under the secret's account scope without a session, serves `/static/` and `/signin`, and returns the sign-in page or `401` when unauthenticated. Masks `/feed/...` secrets in request logs.
- **`accounts.py`**, **`sessions.py`**, **`netrules.py`**, **`authfiles.py`**, **`auth.py`**: Pure-Python standard-library account and authentication rules in `READCAST_AUTH_DIR` (`~/.config/readcast/` by default, `0600` atomic writes serialized under `READCAST_AUTH_DIR/.lock`): `Accounts` (`accounts.json` with stat-key reload and dummy `scrypt` verification), `SessionStore` (per-account sessions in `sessions.json`), `GuessLimiter`, trusted-peer and client-address resolution, same-origin and return-path validation, and legacy 001 `password.json` helpers.
- **`cli_accounts.py`**: Host CLI subcommands (`add-user`, `list-users`, `set-password [username]`, `disable-user`, `enable-user`, `remove-user`, `set-limits`, `migrate --undo`).
- **`limits.py`**, **`errors.py`**: Server-enforced per-member daily script/rewrite counts (`usage.json`), per-account heavy-job slots, 2 GB storage cap checks, and exception-class classification for member-safe vs. owner-detailed error messages.
- **`migrate.py`**, **`migrate_undo.py`**: One-time start-up migration from 001 (`password.json`, `sessions.json`, `feed.json`, `episodes/<id>`) to per-account folders (`episodes/acct-<id>/<id>`) with `migration.json` journal and `backup-001-<UTC>/`, plus `readcast migrate --undo` rollback.
- **`media.py` (`MediaMixin`)**: File and feed responders for static assets, episode audio (`Range` `206`), covers, `chapters.json`, and RSS XML.
- **`jobs.py`**, **`jobs_more.py`**: Background episode job runners (script generation, section rewriting, script import, and TTS rendering) with `ContextVar` propagation (`spawn`), per-account busy tracking, and cancellation/cleanup on account removal.
- **`publish.py`**: Deterministic cover rendering, ID3 chapter embedding, and `rss_xml(origin, media_base, rows)` feed generation.
- **`store.py`**, **`store_upkeep.py`**, **`store_views.py`**: Per-account episode persistence isolated via `current_account` `ContextVar` (`account_scope`), `ensure_account_root()`, and `ensure_dir()` (which never re-creates a removed account folder), plus script versioning, start-up upkeep, and library views.
- **`ingest.py`**, **`youtube.py`**, **`extract.py`**, **`import_script.py`**, **`script.py`**, **`providers.py`**, **`speak.py`**, **`mix.py`**, **`music.py`**, **`timing.py`**, **`voices.py`**: Multi-source ingestion (including YouTube captions/transcription), LLM script generation, and Kokoro-82M speech synthesis pipeline.

## Frontend (`src/pdf_podcast/static/`)

- **`core.js`**: Shared DOM helpers (`h`, `$`), `store`, `api()`, and `request()` wrappers (including `401` → `signedOut()` handling).
- **`account.js`**, **`account.css`**, **`password.js`**: Header **Account** menu (username, member usage line and privacy note), **Podcast feed** dialog (copy with selection fallback, reset confirmation), **Change password** dialog (`password.js`), **Sign out** cleanup, and per-account playback position and expired-session draft storage.
- **`signin.html` / `signin.js` / `signin.css`**: Standalone sign-in page with username and password fields, password-manager autofill, show/hide toggle, busy submit guard, and error/lockout/unset states.
- **`app.js` / `app.css` / `index.html` / `tokens.css`**: Main library, script editor, and synchronized read-along player, using design tokens in `tokens.css`.

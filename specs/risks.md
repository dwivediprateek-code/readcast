# Risks and Technical Debt

Active risks, accepted trade-offs, and technical debt tracked across features.

## Open risks and accepted debt

| ID | Area | Description | Severity | Mitigation / Plan |
|---|---|---|---|---|
| RISK-001 | `auth.py` | Sessions (`sessions.json`) and the guess limiter (in-memory bounded table) are single-process state; guess-limit counters reset on server restart, and multiple worker processes would not share limiter state or coordinate session writes. | Low (for `personal-mvp`) | Acceptable while Readcast runs as a single `ThreadingHTTPServer` process; revisit with a shared store (e.g., SQLite) if moving to multi-process or `commercial-mvp`. |
| RISK-002 | `feed` | The private feed URL (`/feed/<secret>/podcast.xml`) is a bearer link: anyone who obtains the URL can fetch the feed and episode media without signing in. | Medium | Documented in the **Podcast feed** dialog ("Anyone with this link can listen.") and mitigated by **Reset link** rotation. |
| RISK-003 | `feed` | Because the feed secret sits in the URL path, it could leak via `Referer` headers or client/proxy logs if external links were followed from feed-hosted pages. | Low | `<channel><link>` points to `<origin>/` without the secret, server `log_message` masks everything after `/feed/`, and feed responses carry `Cache-Control: private`. |
| RISK-005 | `001-user-login` validation | Physical phone password-manager autofill, live Cloudflare tunnel traffic (`~/.cloudflared/config.yml`), and interactive terminal `readcast set-password` were not exercised end-to-end in automated validation (emulated devices and mocked stdin were used). | Low | Owner performs the 5-step smoke check on the preview/deploy and runs `readcast set-password` on the machine at deploy time. |
| RISK-006 | `migrate.py` / `server.py` | Live deploy to `readout.service` with real data has not run yet (rehearsal copy had no `feed.json`, so preserving an existing feed secret on real data was only tested in unit tests); the cross-disk migration refusal has no automated test; `serve()` does not explicitly close the `server.lock` file descriptor on exit. | Low | Rehearsal verified 482 files sha256-identical and `--undo` rollback; `server.lock` fd is reclaimed by the OS on process exit. Verify live service and feed after deploy. |
| RISK-007 | `server.py` / `store.py` | `PUT /api/episodes/link` is exempt from the per-episode ownership check; a brand-new episode started at the exact instant of `remove-user` could still leave an empty folder. | Low | `PUT /api/episodes/link` answers `400` and exposes no episode data; `ensure_dir` prevents jobs from re-creating deleted account folders. |
| RISK-008 | `002-multi-user` validation | Real LLM/TTS calls and local YouTube transcription were mocked in tests; Safari and Firefox were not run (Chromium phone and desktop only); two UI polish items remain (sign-in error card grows ~20 px on two-line errors; `!` badge differs between sign-in page and change-password dialog). | Low | Owner decides whether to address the two polish items; live LLM/TTS smoke check at deploy. |
| RISK-009 | `shares.py` | Raw 192-bit share tokens are stored unhashed in `READCAST_AUTH_DIR/shares.json` (`0600`) so the **Share** dialog can display the existing link again (D-043 item 9, same trade-off as feed secrets). | Low | Mitigated by `0600` file permissions, constant-time `hmac.compare_digest` full-table lookup, `Referrer-Policy: no-referrer`, `Cache-Control: no-store`, and `/s/***` log masking. |
| RISK-010 | `takes.py` / `server.py` | `episode_lock` is an in-process `threading.RLock`, assuming all episode readers and writers run inside the single `ThreadingHTTPServer` process. | Low (for `personal-mvp`) | Acceptable while Readcast runs as a single process; revisit with file or database locking if moving to multiple worker processes. |
| RISK-011 | `003-share-episode` deploy | Live `readout.service` deploy (`READCAST_PUBLIC_URL=https://readcast.prateekdwivedi.com`, start-up `backfill` on real episodes), real Kokoro TTS playback, physical mobile Safari share sheet, and external chat-app Open Graph preview scraping were not exercised in automated validation (silent fixture MP3s, mocked `render_episode`, stubbed `navigator.share`, and local/Tailscale preview were used). | Low | Perform post-merge deploy verification with the owner once `READCAST_PUBLIC_URL` is configured on `readout.service`. |

## Closed risks

| ID | Area | Description | Closed by |
|---|---|---|---|
| RISK-004 | `store.py` / `auth.py` | Single owner account only; no per-user episode isolation, invitations, or per-user feeds exist yet. | `002-multi-user` (per-account folders, `accounts.json`, and per-account feeds) |

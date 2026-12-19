# Risks and Technical Debt

Active risks, accepted trade-offs, and technical debt tracked across features.

## Open risks and accepted debt

| ID | Area | Description | Severity | Mitigation / Plan |
|---|---|---|---|---|
| RISK-001 | `auth.py` | Sessions (`sessions.json`) and the guess limiter (in-memory bounded table) are single-process state; guess-limit counters reset on server restart, and multiple worker processes would not share limiter state or coordinate session writes. | Low (for `personal-mvp`) | Acceptable while Readcast runs as a single `ThreadingHTTPServer` process; revisit with a shared store (e.g., SQLite) if moving to multi-process or `commercial-mvp`. |
| RISK-002 | `feed` | The private feed URL (`/feed/<secret>/podcast.xml`) is a bearer link: anyone who obtains the URL can fetch the feed and episode media without signing in. | Medium | Documented in the **Podcast feed** dialog ("Anyone with this link can listen.") and mitigated by **Reset link** rotation. |
| RISK-003 | `feed` | Because the feed secret sits in the URL path, it could leak via `Referer` headers or client/proxy logs if external links were followed from feed-hosted pages. | Low | `<channel><link>` points to `<origin>/` without the secret, server `log_message` masks everything after `/feed/`, and feed responses carry `Cache-Control: private`. |
| RISK-004 | `store.py` / `auth.py` | Single owner account only; no per-user episode isolation, invitations, or per-user feeds exist yet. | Medium | Planned in roadmap `002-multi-user`, which will migrate `password.json`, `sessions.json`, `feed.json`, and `episodes/` to per-user ownership. |
| RISK-005 | `001-user-login` validation | Physical phone password-manager autofill, live Cloudflare tunnel traffic (`~/.cloudflared/config.yml`), and interactive terminal `readcast set-password` were not exercised end-to-end in automated validation (emulated devices and mocked stdin were used). | Low | Owner performs the 5-step smoke check on the preview/deploy and runs `readcast set-password` on the machine at deploy time. |

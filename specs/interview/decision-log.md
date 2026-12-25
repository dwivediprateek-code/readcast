# Decision log

Newest last. Never rewrite an old entry: add a new one and mark the old one "Superseded by D-NNN".
After the spec is frozen, change notes go here too.

## D-001 · Change note · Cheap

- **Question:** How does feature `001-user-login` change the frozen product spec?
- **Answer:** Adds R-007 (owner sign-in, private feed). R-005's public `/podcast.xml` becomes a private `/feed/<secret>/podcast.xml`. "Privacy and data" and "Out of scope" now point multi-user accounts and per-user isolation to `002-multi-user` (D-002).
- **Decided by:** Agent default (follows D-002 and D-003)
- **Why:** Keep spec and code in sync before building.
- **Date:** 2026-12-19
- **Affects:** `specs/product/spec.md` R-005, R-007, Privacy and data, Out of scope; `specs/roadmap.md`

## D-002 · Scope · Costly to change

- **Question:** Should 001 be a single owner sign-in, or full multi-user accounts with per-user episode isolation?
- **Answer:** Owner-only sign-in now; invited users and per-user isolation become `002-multi-user`.
- **Decided by:** Owner accepted the recommendation (Q1, 2026-12-19)
- **Why:** The urgent risk is the public hostname: anyone can read, generate (spending LLM quota) and delete today. A password gate closes that in a small feature. Real isolation touches every route, the on-disk layout (`episodes/<id>`), the shared voice cache and the feed, and needs a migration of existing episodes — a separate, larger feature. The frozen spec's "Out of scope" line put isolation in 001, so this is a change the owner must accept.
- **Date:** 2026-12-19
- **Affects:** `001-user-login` scope, `specs/roadmap.md`, `specs/mission.md` principle 4

## D-003 · Podcast feed · Costly to change

- **Question:** Podcast apps can't sign in. What happens to `/podcast.xml`?
- **Answer:** A private feed link with a secret in the path, copyable in the app and resettable. The old `/podcast.xml` stops working, so podcast apps must re-subscribe once.
- **Decided by:** Owner accepted the recommendation (Q2, 2026-12-19)
- **Why:** Leaving the feed public would expose every episode's audio and defeat the sign-in. Requiring sign-in breaks every podcast app. Private feed links are the common industry pattern for paid and private podcasts.
- **Date:** 2026-12-19
- **Affects:** AC-001.5, R-005

## D-004 · Local access · One-way door (security)

- **Question:** Should `127.0.0.1`, LAN or Tailscale visitors skip sign-in?
- **Answer:** No. Sign-in is required on every address.
- **Decided by:** Agent default
- **Why:** The public hostname reaches Readcast through a tunnel, so public requests arrive from `127.0.0.1`. Any "local skips login" rule would open the public site. A 30-day session (D-006) keeps the owner's own devices low-friction.
- **Date:** 2026-12-19
- **Affects:** AC-001.1

## D-005 · Sign-in method · Cheap

> 12-character minimum superseded by D-049 (now 8). The rest stands.

- **Question:** Password, email magic link or passkey? How is the password created?
- **Answer:** Password only (min 12 characters), set or reset with `readcast set-password` on the machine. No first-visit setup page in the browser.
- **Decided by:** Agent default
- **Why:** Free, no email service, works with phone password managers. A browser setup page on a public host could be claimed by whoever opens it first. Passkeys can be added later without changing data.
- **Date:** 2026-12-19
- **Affects:** AC-001.1, AC-001.6

## D-006 · Session length · Cheap

- **Question:** How long does a sign-in last?
- **Answer:** 30 days from the last visit on that device; changing the password signs out everywhere.
- **Decided by:** Agent default
- **Why:** Daily listening on a phone should not ask for the password often; a lost device stops working within a month of no use, or immediately after a password change.
- **Date:** 2026-12-19
- **Affects:** AC-001.2, AC-001.6

## D-007 · Guess limiting · Cheap

- **Question:** How are password guesses limited without locking the owner out?
- **Answer:** 5 wrong tries per client address in 15 minutes, then that address waits 15 minutes. Other addresses are unaffected. Forwarded client-address headers are trusted only from the local tunnel.
- **Decided by:** Agent default
- **Why:** A global lockout would let a stranger lock the owner out; per-address limits stop guessing without that.
- **Date:** 2026-12-19
- **Affects:** AC-001.3

## D-008 · Dependencies · Cheap

- **Question:** Which libraries for hashing and sessions?
- **Answer:** Python standard library only (`hashlib.scrypt`, `secrets`, `hmac`).
- **Decided by:** Agent default
- **Why:** Free first, no new dependency to vet; scrypt is on the security checklist's approved list.
- **Date:** 2026-12-19
- **Affects:** `001-user-login` non-functional requirements

## D-009 · Feed secret placement · Cheap

- **Question:** Secret in the feed path or in a `?key=` query?
- **Answer:** In the path: `/feed/<secret>/podcast.xml` and `/feed/<secret>/…` for audio and covers.
- **Decided by:** Agent default
- **Why:** Some podcast apps and proxies drop or rewrite query strings (common industry pattern, from memory); a path survives.
- **Date:** 2026-12-19
- **Affects:** AC-001.5

## D-010 · Spec review round 1 · Cheap

- **Question:** What did the independent review (Gemini Neon, 17 findings) change?
- **Answer:** All 17 findings were valid; none needed the owner. Settled as D-011 to D-017 and written into `001-user-login`: sign-in page delivery and open routes, `401` vs `404` ordering, unsaved edits on expiry, live password change, cross-site checks, proxy-header trust, feed `HEAD`/`Range`/secret lifecycle, cookie and cache headers, guess-limiter details, password bounds, menu placement, running jobs, log masking. The product spec's R-005 summary also now says chapter links carry the secret.
- **Decided by:** Agent default
- **Why:** Two teams could otherwise build different products; each gap is now one reading.
- **Date:** 2026-12-19
- **Affects:** AC-001.1 to AC-001.6, non-functional requirements, `specs/product/spec.md` R-005

## D-011 · Sign-in page and open routes · Cheap

- **Question:** Is sign-in an overlay inside the app, or a separate server page?
- **Answer:** The server returns a standalone sign-in page at the app address when there is no session, with a real HTML form posting to `/signin`. Open without a session: that page, `POST /signin`, `/static/`, and `/feed/`. Everything else, including unknown paths and `HEAD`, answers `401`. The return address is a same-site path only.
- **Decided by:** Agent default
- **Why:** A real form is what makes phone password managers save and autofill reliably, and serving it server-side means no episode chrome ever reaches a stranger. Same-site-only return paths avoid an open redirect.
- **Date:** 2026-12-19
- **Affects:** AC-001.1, AC-001.2

## D-012 · Signed out mid-task · Cheap

- **Question:** What happens to unsaved script edits and playback when the session ends mid-task?
- **Answer:** Expiry keeps the unsaved edit in that tab and saves it after sign-in, returning to the same view. Explicit sign-out stops playback, clears the lock-screen and tab title, clears held drafts and goes to `/`. Background requests count as "next request". Running server jobs finish. Theme, highlight mode and playback positions stay in the browser.
- **Decided by:** Agent default
- **Why:** Losing a script edit to an expired cookie is the worst surprise; an explicit sign-out should leave nothing on screen. With one owner, browser preferences hold nothing private.
- **Date:** 2026-12-19
- **Affects:** AC-001.4

## D-013 · Cookies, proxy headers and cross-site checks · Costly

- **Question:** How do `Secure` cookies, forwarded headers and cross-site checks work with HTTPS via the tunnel and plain HTTP over Tailscale or LAN?
- **Answer:** `Secure` cookie only when the request came over HTTPS; forwarded headers trusted only from `127.0.0.1`/`::1`; client address from `CF-Connecting-IP` else rightmost `X-Forwarded-For`; every non-`GET`/`HEAD` request needs `Sec-Fetch-Site: same-origin` or a matching `Origin`, else `403`.
- **Decided by:** Agent default
- **Why:** Browsers drop `Secure` cookies on plain HTTP, so always-`Secure` would lock the owner out on Tailscale and LAN; Tailscale traffic is encrypted anyway. This is a documented exception to `docs/sdd/security-rules.md` §1. Trusting forwarded headers from anyone would let a stranger dodge guess limits or spoof HTTPS.
- **Date:** 2026-12-19
- **Affects:** Non-functional requirements; existing feed base-address logic

## D-014 · Live password change · Cheap

- **Question:** Does `readcast set-password` take effect on a running server?
- **Answer:** Yes. The CLI writes the password file atomically with a bumped generation number; the server notices on its next request and rejects all older sessions. Only the server writes the session file. Secrets live in `~/.config/readcast/` (env override for tests), mode `0600`.
- **Decided by:** Agent default
- **Why:** Changing the password after losing a phone must cut that phone off immediately; one writer per file avoids corruption.
- **Date:** 2026-12-19
- **Affects:** AC-001.6

## D-015 · Feed details · Cheap

- **Question:** How do feed links behave for podcast apps?
- **Answer:** Feed sub-links answer `GET` and `HEAD` with `Range`; the copied link is a full address based on the address in use; the secret is created with the first password and kept across password changes; covers and audio send `Cache-Control: private`; any `/feed/` path segment is masked in logs.
- **Decided by:** Agent default
- **Why:** Podcast apps probe audio with `HEAD`; rotating the secret on password change would silently break subscriptions; the CDN must not keep covers after a reset.
- **Date:** 2026-12-19
- **Affects:** AC-001.5

## D-016 · Guess limiter and password bounds · Cheap

> 12-character minimum superseded by D-049 (now 8). The rest stands.

- **Question:** Exact limiter and password rules?
- **Answer:** Per address (IPv6 by `/64`), fixed 15-minute wait, `429` with `Retry-After`, refused tries don't run the hash, bounded in-memory table reset on restart, cleared on success. Passwords 12–1,024 characters, never trimmed, spaces-only refused; sign-in body capped at 4 KB; scrypt parameters stored with the hash.
- **Decided by:** Agent default
- **Why:** Stops guessing and hash-based CPU or memory abuse without risking an owner lockout.
- **Date:** 2026-12-19
- **Affects:** AC-001.3, AC-001.6

## D-017 · Account menu · Cheap

- **Question:** Where do Sign out and Podcast feed live?
- **Answer:** One account menu button in the header, the same on phone and desktop, holding **Podcast feed** and **Sign out**. It replaces the header's "RSS feed" link; Theme stays where it is.
- **Decided by:** Agent default
- **Why:** The owner prefers removing to adding: one button replaces one link, and the same layout on both sizes is simpler. Reversible during the build if samples look wrong.
- **Date:** 2026-12-19
- **Affects:** AC-001.4, AC-001.5

## D-018 · Mission principle 4 · Cheap

- **Question:** Does owner-only sign-in satisfy "per-user data isolation and rate/resource bounds" in `specs/mission.md`?
- **Answer:** Yes for now: there is one account, so isolation holds trivially; guess limits bound the only open write (`/signin`). `002-multi-user` must meet the principle in full.
- **Decided by:** Agent default
- **Why:** Records why the principle isn't broken by splitting the work (D-002).
- **Date:** 2026-12-19
- **Affects:** `specs/mission.md` principle 4, `002-multi-user`

## D-019 · Approval · Cheap

- **Question:** Is the `001-user-login` feature spec approved?
- **Answer:** Yes, after review round 1 (D-010 to D-018).
- **Decided by:** Owner
- **Why:** Owner replied "approve".
- **Date:** 2026-12-19
- **Affects:** `specs/features/001-user-login/requirements.md`

## D-020 · Spec sync during planning · Costly

- **Question:** Where do tunnel connections come from?
- **Answer:** From the machine's own Tailscale address. `~/.cloudflared/config.yml` sends `readcast.prateekdwivedi.com` to `http://100.86.131.2:8020`, so public requests reach Readcast from `100.86.131.2`, not `127.0.0.1`. Forwarded headers are now trusted from `127.0.0.1`, `::1` or the server's own listening address; other devices' headers are ignored. Also `GET /signin` (reached by reloading after a failed sign-in) now sends the visitor to `/`.
- **Decided by:** Agent default
- **Why:** The approved rule would have ignored the tunnel's headers: no `Secure` cookie on HTTPS, `http://` feed links, and every public visitor sharing one guess-limit bucket. It also strengthens D-004: a "Tailscale skips sign-in" rule would have opened the public site.
- **Date:** 2026-12-19
- **Affects:** `001-user-login` non-functional requirements (Trusted proxy headers), AC-001.1, D-004, D-013

## D-021 · Browser test tooling · Cheap

- **Question:** May the build add Playwright and axe as development-only dependencies?
- **Answer:** Yes: `@playwright/test` 1.65.1 and `@axe-core/playwright` 4.14.1, pinned, in a dev-only `package.json`. Nothing ships to the browser; no build step.
- **Decided by:** Owner accepted the recommendation (plan Q1, 2026-12-19)
- **Why:** The `personal-mvp` gear needs browser tests on phone and desktop for every criterion. These are the versions the owner's other projects use; their browsers (chromium-1255, webkit-2388) are already cached, so nothing is downloaded. Playwright: Apache-2.0, maintained by Microsoft, monthly releases. axe-core/playwright: MPL-2.0, maintained by Deque, active. Alternatives: Python `playwright` (same engine, would fetch its own browsers) or hand checks only (slower, not repeatable).
- **Date:** 2026-12-19
- **Affects:** `001-user-login` plan tasks 3 and 5, `scripts/project-checks.sh`

## D-022 · Plan review round 1 · Cheap

- **Question:** What did the independent plan review (Gemini Neon) change?
- **Answer:** Fixed 8 build blockers: one server per browser test file and `workers: 1`; `rss_xml` media links now match the `/feed/<secret>/episodes/…` routes and the channel link carries no secret; `save()` keeps the edit dirty until the save succeeds and the held draft is restored before drawing; the same-origin check runs first and only `GET`/`HEAD` reach open pages; the `app.js` size baseline is lowered once, at the end of task 5; existing server tests move to temp auth dirs and sign in; `.gitignore` gains `node_modules/`; `HEAD` never writes a body. Also: auth state on the server object, stat-key password reload, atomic `0600` writes for all three files, trusted peer by the connection's local address, `Cache-Control: private` on covers, a `tokens.css` for new sizes, clipboard fallback for plain-HTTP addresses, Play on a signed-out tab shows sign-in, a safer rollback that stops the tunnel first, and missing tests added.
- **Decided by:** Agent default
- **Why:** Each finding was checked against the code and held.
- **Date:** 2026-12-19
- **Affects:** `specs/features/001-user-login/plan.md`

## D-023 · Plan agreed · Costly

- **Question:** Is the `001-user-login` plan agreed?
- **Answer:** Yes. The sign-in model is recorded as [ADR 0001](../../docs/adr/0001-owner-sign-in-model.md).
- **Decided by:** Owner
- **Why:** Owner replied "go".
- **Date:** 2026-12-19
- **Affects:** `specs/features/001-user-login/plan.md`, ADR 0001

## D-024 · Static files are versioned in the page · Cheap

- **Question:** The spec says only `/static/` keeps long caching. Cloudflare rewrote our `no-cache` on scripts and styles to a 4-hour browser cache, so after the sign-in release the owner's browser paired the new page with the old `app.js` and the app never started. What now?
- **Answer:** Both pages name every script and style with `?v=<fingerprint of the files>`, so a changed file has a new address. The server's own `no-cache` header stays.
- **Decided by:** Builder default (bug fix, no behaviour change a person chooses)
- **Why:** We can't control Cloudflare's cache settings from the app, and a new address needs no purge and no setting change.
- **Date:** 2026-12-19
- **Affects:** `src/pdf_podcast/media.py`, `static/index.html`, `static/signin.html`

## D-025 · Who uses Readcast · One-way door

- **Question:** Does the owner really want other people on Readcast, and if so, as listeners or as people who make their own episodes?
- **Answer:** A few people, each with their own account. The owner gives them credentials. They make their own episodes and must not see the owner's episodes or data. Full `002-multi-user` scope, without sign-up or invitations.
- **Decided by:** Owner
- **Why:** The owner's own words: "provide them with credentials, but they need to have their own account and shouldn't see my episodes or my data".
- **Date:** 2026-12-19
- **Affects:** `specs/features/002-multi-user/requirements.md`, R-008

## D-026 · Accounts are managed on the machine only · Costly

- **Question:** Where does the owner create, reset, disable and remove accounts?
- **Answer:** Only with `readcast` commands on the machine (`add-user`, `list-users`, `set-password <username>`, `disable-user`, `enable-user`, `remove-user`, `set-limits`). There is no admin screen in the app.
- **Decided by:** Owner accepted the recommendation
- **Why:** Accounts are created rarely, the CLI matches `set-password`, and a stolen browser session can't create accounts. An admin screen can be added later without changing stored data.
- **Date:** 2026-12-19
- **Affects:** AC-002.1, Out of scope

## D-027 · Member limits · Cheap

- **Question:** What caps does a member have?
- **Answer:** 5 AI scripts (generate or regenerate) per local day, 1 job running at a time, and 2 GB of episodes. Importing a script doesn't count, and failed or stopped AI scripts do. The owner has no caps. Caps can be changed per member with `readcast set-limits`, and the Account menu shows usage.
- **Decided by:** Owner accepted the recommendation
- **Why:** Members spend the owner's OpenCode/Grok quota, CPU and disk.
- **Date:** 2026-12-19
- **Affects:** AC-002.5

## D-028 · Sign in with a username · Costly

- **Question:** How does a person say who they are at sign-in?
- **Answer:** A username plus a password. Usernames are 2–32 characters of `a–z0–9-_`, case-insensitive, with a random internal id behind each so a rename later moves no data. The owner becomes username `owner` at migration. Wrong, unknown and disabled sign-ins get the same message and the same timing. The guess limit stays per address.
- **Decided by:** Agent default
- **Why:** Looking an account up by password alone is slow (scrypt for each account) and unsafe. Password managers expect a username field. Using the same message and timing hides which usernames exist.
- **Date:** 2026-12-19
- **Affects:** AC-002.2, changes AC-001.1, AC-001.2 and AC-001.3

## D-029 · Strict isolation, the owner included · Costly

- **Question:** Can the owner see members' episodes in the app?
- **Answer:** No. Everyone sees only their own episodes. Another person's episode answers `404`, the same as a missing one. Members are told that the machine's operator can read files on disk.
- **Decided by:** Agent default
- **Why:** The owner asked for privacy from members, and the same rule both ways is simpler to build and to test. Being honest about disk access avoids a false promise.
- **Date:** 2026-12-19
- **Affects:** AC-002.3, NFR "Honest privacy", product spec Privacy and data

## D-030 · People change their own password in the app · Cheap

- **Question:** Can a member replace the password the owner gave them?
- **Answer:** Yes. **Change password** in the Account menu asks for the current password. The device stays signed in and the person's other devices are signed out. Forgotten passwords are still reset by the owner on the machine.
- **Decided by:** Agent default
- **Why:** Otherwise the owner permanently knows every member's password.
- **Date:** 2026-12-19
- **Affects:** AC-002.6

## D-031 · Migration keeps the owner's links and devices · One-way door

- **Question:** What happens to the 001 install (11 episodes, 1.3 GB, the password, sessions and feed secret) when 002 ships?
- **Answer:** On first start the server makes them the owner's: the same password, the same feed link (no re-subscribe), and the same signed-in devices. Episode folders are moved on the same disk, never copied or rewritten. The migration runs once, resumes after an interruption, and refuses to start on an unexpected state. It is rehearsed on a copy first, and a tested `readcast migrate --undo` returns to the 001 layout. The live data is touched only at deploy, with the owner's go.
- **Decided by:** Agent default (an ADR follows in `sdd-plan`)
- **Why:** The owner's daily listening must not break, and a rename on one disk is instant and can be undone, while a 1.3 GB copy is neither.
- **Date:** 2026-12-19
- **Affects:** AC-002.7, `specs/risks.md` RISK-004

## D-032 · Change note · Costly

- **Question:** How does `002-multi-user` change the frozen product spec?
- **Answer:** R-007 becomes "Sign-in and private feeds" (username and password, a feed per account). New R-008 covers member accounts, isolation and limits. Privacy and data, and Out of scope, are updated. The roadmap line now says owner-created accounts.
- **Decided by:** Agent default
- **Why:** Keep spec and code in sync before building.
- **Date:** 2026-12-19
- **Affects:** `specs/product/spec.md`, `specs/roadmap.md`, `specs/traceability.md`, `specs/glossary.md`

## D-033 · Spec review round 1 (Gemini Neon) · Costly

- **Question:** What did the independent review of the `002-multi-user` spec change?
- **Answer:** All 15 findings were checked against the code and held. They were settled as defaults in the spec:
  - The CLI and the server both write account data under one cross-process lock, which supersedes ADR 0001's one-writer rule.
  - `remove-user` stops that person's jobs, which never re-create folders.
  - Section rewrites get their own daily cap of 20.
  - "Heavy job" is defined: script, section rewrite, recording (script plus recording counts as one) and local YouTube transcription.
  - Storage counts every file, caches included, with 1 GB = 10^9 bytes. It blocks only new episodes, sources, uploads and recordings; edits and deletes always work.
  - The ownership check comes first, so missing or foreign episodes answer `404` (some answered `400` before).
  - On a fresh install, `set-password` creates the owner. Account commands refuse on a 001 install that hasn't been upgraded.
  - The migration keeps a journal. `sessions.json` and `feed.json` are optional. `--undo` carries current secrets back and refuses while the server runs or members exist.
  - Change password answers `403` and `429`, never `401`, and gives this device a new session.
  - Daily counts are kept on disk.
  - Browser positions and held drafts are kept per account.
  - CLI edge cases: the owner can't be disabled or limited, `set-limits` changes only the limits it names, and only commands that prompt need a terminal.
  - Usernames are trimmed and lower-cased, and the field stays filled after a wrong try.
  - Members see generic error text; the owner keeps the detail.
- **Decided by:** Agent default
- **Why:** Each one was a real ambiguity with one safer reading. None changes what the owner chose.
- **Date:** 2026-12-19
- **Affects:** `specs/features/002-multi-user/requirements.md`, `specs/product/spec.md` R-008, `specs/glossary.md`

## D-034 · Spec review round 2 (Gemini Neon) · Costly

- **Question:** What did the second review round change?
- **Answer:** All 9 findings held and were settled as defaults:
  - **Fresh install:** it starts normally, and any episode folders there wait until the owner exists.
  - **Failed move:** a move that fails puts back the moves already made, so the 001 layout is usable again. Only a crash resumes from the journal.
  - **Storage cap and recording:** the cap is checked before **Write and record**, so no AI script is spent. Script-only work and imports still work over the cap.
  - **Undo:** `--undo` moves every owner episode back and needs no journal.
  - **CLI during an upgrade:** account commands refuse while an upgrade is interrupted.
  - **Errors for members:** they see Readcast's own product messages, but raw tool, provider or system text is replaced.
  - **Fresh-install owner:** the owner is always `owner`, and the CLI says so.
  - **Disable and enable:** the feed secret is kept, so re-enabling restores the subscription.
  - **Usage line:** it shows rewrites too.
- **Decided by:** Agent default
- **Why:** Each one was a real ambiguity with one safer reading, and none changes what the owner chose. No third round: what remains is plan-level.
- **Date:** 2026-12-19
- **Affects:** `specs/features/002-multi-user/requirements.md`

## D-035 · Feature approved · Costly

- **Question:** Is the `002-multi-user` spec approved?
- **Answer:** Yes. The one-way doors in it are owner-created accounts managed on the machine only (D-026), strict isolation that includes the owner (D-029), and migrating the 001 install to the owner (D-031).
- **Decided by:** Owner
- **Why:** The owner replied "Approve".
- **Date:** 2026-12-19
- **Affects:** `specs/features/002-multi-user/requirements.md`

## D-036 · Plan review round 1 (Gemini Neon) · Costly

- **Question:** What did the independent review of the `002-multi-user` plan change?
- **Answer:** All 12 findings were checked against the code and held:
  - **Removed members:** `remove-user` prunes their sessions and usage, and `--undo` keeps only the owner's sessions, so a removed member can't come back as the owner.
  - **Migration journal:** it records its kind and its backup folder. Finishing is idempotent. An "adopt" migration (a fresh install's episodes) never deletes accounts on rollback. The symlink and device checks are per episode.
  - **Undo order:** `--undo` holds `server.lock` throughout, pre-checks collisions, and moves folders before rewriting the config.
  - **Ownership check:** it skips `/api/episodes/link` and answers `404` for non-hex ids.
  - **Error classes:** member error text is decided by class. The new `ProviderFailure` and `ToolError` are hidden from members; plain `ProviderError` and `ValueError` stay visible, so the debate message shows and `script.py` stays untouched.
  - **Folder creation:** only `ensure_account_root`/`ensure_parent` create folders, and `episodes_dir()` stops creating anything. Jobs stop quietly on `AccountGone`.
  - **Browser storage:** the theme stays unkeyed, the owner's old positions move once, and a held draft is dropped on `404`.
  - **Threads:** `time_everything` is spawned in scope.
  - **Sessions and tests:** `SessionStore.check` keeps `refresh_needed`, and the test-update list and route guard are corrected.
  - **Limits:** split acquire and release for the heavy slot, a fixed check order so refusals never burn a count, `LimitError` caught before `ValueError`, and the YouTube slot passed as a hook.
  - **File size:** files are split finer so each ends under 350 lines, and `check-file-size.mjs` now checks Python too.
  - **Smaller items:** storage cache invalidation, limiter and semaphore on change password, the missing browser tests, and an ARIA-safe menu header.
- **Decided by:** Agent default
- **Why:** Each one was a real defect in the plan against today's code.
- **Date:** 2026-12-19
- **Affects:** `specs/features/002-multi-user/plan.md`

## D-037 · Plan agreed · One-way door

- **Question:** Is the `002-multi-user` plan agreed, with per-account folders (option A) as the storage layout?
- **Answer:** Yes. Recorded as [ADR 0002](../../docs/adr/0002-accounts-and-per-account-layout.md), which supersedes the single-account and one-writer-per-file parts of ADR 0001.
- **Decided by:** Owner
- **Why:** The owner replied "Go" to the plan with option A recommended.
- **Date:** 2026-12-19
- **Affects:** `specs/features/002-multi-user/plan.md`, ADR 0001, ADR 0002

## D-038 · Change note · Costly to change

- **Question:** How does feature `003-share-episode` change the frozen product spec?
- **Answer:** Adds R-009 (share one episode by link). "Out of scope" narrows from "sharing episodes between accounts" to sharing with another account inside Readcast. "Privacy and data" says a shared episode is open to anyone with its link. Version v1.1. The feature also changes AC-001.1 (a new open route) and AC-002.1 (`list-users` column, `stop-sharing`).
- **Decided by:** Owner (asked to "build 5 properly", sharing an episode by link, on 2026-12-20)
- **Why:** Keep spec and code in sync before building.
- **Date:** 2026-12-20
- **Affects:** `specs/product/spec.md` R-009, Privacy and data, Out of scope; `specs/roadmap.md`; `specs/traceability.md`

## D-039 · Share links do not expire · Cheap to change

- **Question:** You send a link in a group chat. Does it still work in three months?
- **Answer:** A. It works until its owner chooses Stop sharing. No expiry, no password, no play limit.
- **Decided by:** Owner accepted the recommendation
- **Why:** Links go to friends, and a dead link in an old chat feels broken. Stop sharing, deleting the episode and `readcast stop-sharing` cover mistakes. Revisit if links travel beyond people the sharer knows.
- **Date:** 2026-12-20
- **Affects:** `specs/features/003-share-episode/requirements.md` AC-003.3, Out of scope

## D-040 · Members can share · Cheap to change

- **Question:** Can a member share an episode publicly from the owner's domain?
- **Answer:** A. Yes, the same as the owner. `readcast list-users` shows the number of shared episodes per account, and `readcast stop-sharing <username>` stops all of one person's links.
- **Decided by:** Owner accepted the recommendation
- **Why:** Members are a few people the owner invited; a kill switch on the machine covers mistakes without an admin screen.
- **Date:** 2026-12-20
- **Affects:** AC-003.5, Changes AC-002.1

## D-041 · The listener reads along · Cheap to change

- **Question:** Does the friend get the read-along transcript, or audio only?
- **Answer:** A. Audio, the read-along transcript of the last recording, and chapters. Never sources, notes, the editor or versions.
- **Decided by:** Owner accepted the recommendation
- **Why:** The read-along is what sets Readcast apart, and the transcript only shows what the episode already says out loud.
- **Date:** 2026-12-20
- **Affects:** AC-003.2, AC-003.4

## D-042 · Agent defaults for 003 · Cheap to change

- **Question:** The smaller choices in the `003-share-episode` draft.
- **Answer:**
  - Only recorded episodes can be shared, and an episode has at most one link. Sharing again after stopping makes a new link.
  - The link plays the last good recording and its recorded transcript, never unrecorded edits.
  - Disabling an account stops its links; enabling it brings them back, the same as its feed.
  - The share page has no download button, no analytics and no sign-in link. It sets `noindex` and no referrer, and the token is masked in the log.
  - Phone uses the system share sheet where there is one, otherwise Copy.
  - The owner's own interface shows a **Shared** label on the shelf and on the episode, nothing for other people's links.
  - The owner, on the machine, said: "at any given time only the episode which is explicitly shared can be visible". Written into AC-003.2 as a rule with path-trick cases and tests.
- **Decided by:** Agent default, except the last line (Owner)
- **Why:** Smallest version that is safe to put on a public domain, consistent with how the private feed already behaves.
- **Date:** 2026-12-20
- **Affects:** `specs/features/003-share-episode/requirements.md`
- **Superseded in part by D-060:** the "no analytics" on the share page (anonymous listening stats are added by `006-listen-stats`).

## D-043 · Spec review round 1 (Gemini Neon) · Costly to change

- **Question:** Which gaps did the independent review of `003-share-episode` find, and how were they settled?
- **Answer:** 12 findings. All were checked against the code and all were real. Settled as agent defaults, written into the spec:
  1. Recording writes `episode.mp3` in place and changes voices and pace before it finishes. AC-003.4 now requires a new recording to replace the old one only once finished, in one step.
  2. Title and cover follow the current episode title (a rename is deliberate); transcript and chapters come from the recorded snapshot.
  3. Word timing can run Kokoro and Whisper on demand. The share page reads stored timings only and falls back to sentence highlight; it never starts timing work.
  4. The share page uses the Listen view's player (speed, 15 s skips, scrubber, highlight mode, speaker names, word jump). Show notes left off, pending Q4.
  5. Share routes carry the token only, never an episode id; `GET` and `HEAD` only; `/s` and `/s/` give the same `404`.
  6. `X-Robots-Tag: noindex`, `Referrer-Policy: no-referrer` and `Cache-Control: no-store` as HTTP headers on the page and everything under it.
  7. Share opens a dialog with **Create link**, so closing it shares nothing. Share sits by Delete on every tab and works while a job runs. The **Shared** label sits next to the Share button on the episode page.
  8. `stop-sharing` works on any account including the owner, needs a terminal and the username typed again, deletes a disabled account's links too, and says so when there are none. `list-users` counts disabled accounts' links.
  9. Links stored raw in `READCAST_AUTH_DIR` (`0600`) like feed links, so the dialog can show them again: a logged exception to the hashing rule. Episode list exposes only a shared flag. `migrate --undo` refuses while links exist.
  10. Links use `READCAST_PUBLIC_URL` when set, otherwise the browser's address with a warning when it is private. **Share…** only on touch devices with a share sheet, with **Copy** beside it.
  11. The share page keeps its own place per link in storage the app never reads, and follows the device's light or dark setting with no switch.
  12. Token lookup is constant time over every stored token, with no early return for malformed or disabled tokens.
- **Decided by:** Agent default
- **Why:** Each was a real ambiguity that would let two teams build different products, three of them unsafe on a public page.
- **Date:** 2026-12-20
- **Affects:** `specs/features/003-share-episode/requirements.md`, AC-002.7

## D-044 · Spec review round 2 (Gemini Neon) · Cheap to change

- **Question:** What was left after round 1 of the `003-share-episode` review?
- **Answer:** 5 findings, all real, settled as agent defaults in the spec:
  1. Methods other than `GET` and `HEAD` on `/s/...`: the gate's same-origin check still comes first (`403`), any other gets `405`. Keeps AC-001.1 and its tests true.
  2. Title and one-line summary follow the current saved values; the cover is redrawn whenever the title changes by any route (today only one route clears it).
  3. Making a link is idempotent (a second tab or a retry gets the same link). The server refuses a link for an episode with no finished recording (`409`).
  4. Speed and highlight mode on the share page live in its own storage, like its place, so the signed-in app's settings never change.
  5. `stop-sharing` with no links asks nothing, prints one line and exits `0`.
- **Decided by:** Agent default
- **Why:** Each left room for two different builds; none needed the owner's taste. Nothing material remained after this round.
- **Date:** 2026-12-20
- **Affects:** `specs/features/003-share-episode/requirements.md`

## D-045 · No show notes on the share page · Cheap to change

- **Question:** The episode's AI-written show notes often list source links. Does the friend with a share link see them?
- **Answer:** A. No. The share page shows the title, the one-line summary and the read-along transcript only.
- **Decided by:** Owner accepted the recommendation
- **Why:** Safer by default; the transcript already carries the content. Revisit if most shared episodes are articles the owner is happy to credit.
- **Date:** 2026-12-20
- **Affects:** AC-003.2

## D-046 · 003 approved · Costly to change

- **Question:** Is `003-share-episode` approved for planning?
- **Answer:** Yes, with Q4 answered A ("4A, approve").
- **Decided by:** Owner
- **Why:** Two independent review rounds (D-043, D-044) left nothing material.
- **Date:** 2026-12-20
- **Affects:** `specs/features/003-share-episode/requirements.md`

## D-047 · Planning defaults for 003 · Cheap to change

- **Question:** The technical choices the `003-share-episode` plan makes that the spec leaves open.
- **Answer:**
  1. A recording is written under staged names and published by a journaled set of renames under a per-episode lock, with a new `take.json` that only the commit writes. The episode folder layout doesn't change.
  2. The listener page asks for audio with `?take=<id>`. A stale take answers `404`, and the page reloads the transcript and carries on with the new recording at the same position.
  3. Covers are named by their title, source kinds and shape, so any title change redraws them.
  4. Tokens are 32 URL-safe characters (192 bits).
  5. `.ts.net` addresses count as private (Tailscale `serve` is tailnet-only), as do `.local`, `.lan`, `.internal`, `.home.arpa` and single-label hosts.
  6. Stop sharing is `DELETE /api/episodes/<id>/share`.
  7. Every `404` under `/s` gets the same HTML page.
  8. The ID3 `artist` tag in the MP3 keeps the source's author, as the feed's does.
- **Decided by:** Agent default
- **Why:** Each is the smallest change that meets AC-003.2 to AC-003.4 without moving live data. All can change later without breaking links already sent.
- **Date:** 2026-12-20
- **Affects:** `specs/features/003-share-episode/plan.md`

## D-048 · 003 plan agreed · One-way door

- **Question:** Is the `003-share-episode` plan agreed: a public `/s/<token>` route, links stored raw in `shares.json`, and a journaled one-step recording commit?
- **Answer:** Yes. Recorded as [ADR 0003](../../docs/adr/0003-share-links-and-one-step-recordings.md).
- **Decided by:** Owner
- **Why:** The owner replied "Agree" to the plan after the Gemini Neon plan review ("ready after fixes", all findings applied).
- **Date:** 2026-12-20
- **Affects:** `specs/features/003-share-episode/plan.md`, ADR 0003

## D-049 · 004 shorter passwords · Cheap

- **Question:** Should the shortest allowed password drop from 12 to 8 characters, and should a common-password blocklist come with it?
- **Answer:** Yes to 8–1,024 characters for every new password (CLI `set-password` and `add-user`, in-app Change password, hint and error copy). No blocklist, strength meter or character-class rule. Upper bound, no trimming, spaces-only refusal, the 4 KB sign-in body cap, sessions and the guess limiter are unchanged. Existing passwords and hashes are untouched; sign-in has no length rule. Change note: R-007 now states the 8–1,024 rule and links `specs/features/004-shorter-passwords/requirements.md`; AC-001.6, AC-002.1 and AC-002.6 change their minimum to 8.
- **Decided by:** Owner (8 minimum, no blocklist); agent default (the rest)
- **Why:** Typing a 12-character password on a phone is a chore for a few invited people. The owner accepts the weaker floor because `scrypt` makes each guess slow and the limiter allows 5 tries per address per 15 minutes.
- **Date:** 2026-12-20
- **Affects:** `specs/product/spec.md` (R-007), `specs/features/004-shorter-passwords/requirements.md`, supersedes the 12-character minimum in D-005 and D-016

## D-050 · 004 spec review defaults · Cheap

- **Question:** How do the Neon review's five findings on `004-shorter-passwords` resolve?
- **Answer:**
  1. The limits stay written as literals in `auth.py`, `password.js` and the `index.html` hint; a test compares the in-app check and hint with both `auth.MIN_LENGTH` and `auth.MAX_LENGTH`. No templating of the limits into the page.
  2. Sign-in's "no length rule" covers non-empty passwords within the 4 KB body cap. Empty or spaces-only (`401`, uncounted) and over-4 KB (`413`, uncounted) stay as they are.
  3. The Change password form shows `The password can't be only spaces.` for a spaces-only new password, matching the server and CLI, instead of the length message.
  4. The drift test covers code only; `specs/capabilities/access.md` changes at merge via `sdd-replan`. D-005 is marked superseded on its 12-character minimum too.
  5. AC-004.1 now says `set-password` signs out every session of that account and `add-user` signs out nobody, as today.
- **Decided by:** Agent default
- **Why:** Each is the smallest reading that keeps today's behaviour apart from the minimum, and fixes a wrong message where one was found.
- **Date:** 2026-12-20
- **Affects:** `specs/features/004-shorter-passwords/requirements.md`

## D-051 · 004 approved · Cheap

- **Question:** Is `004-shorter-passwords` approved for planning?
- **Answer:** Yes ("approve").
- **Decided by:** Owner
- **Why:** One Neon review round; all five findings applied as defaults (D-050), nothing material left.
- **Date:** 2026-12-20
- **Affects:** `specs/features/004-shorter-passwords/requirements.md`

## D-052 · 004 plan review defaults · Cheap

- **Question:** How do the Neon plan review's findings on `004-shorter-passwords` resolve?
- **Answer:** All seven applied.
  1. The Change password dialog checks length before spaces, in the same order as the server. An empty or shorter spaces-only entry gets the length message, and only 8+ spaces get `The password can't be only spaces.`. This refines D-050 item 3 and the AC-004.2 wording; the server is unchanged.
  2. The dialog's message is always built from `PASSWORD_MIN`/`PASSWORD_MAX`, and the drift test forbids numeric literals in `passwordProblem()` instead of searching for "12 to".
  3. More boundary tests: 1,025-character sign-in counted, 6+ uncounted bad new passwords, exact CLI messages, and more browser cases (empty, 7, 3 spaces, 1,025, 8 spaces).
  4. Browser tests run in the full check only; `--feature` takes Python paths.
  5. The e2e happy path uses a throwaway member, never `owner`.
- **Decided by:** Agent default
- **Why:** One order on client and server means one rule to test and no conflicting messages.
- **Date:** 2026-12-20
- **Affects:** `specs/features/004-shorter-passwords/plan.md`, `specs/features/004-shorter-passwords/requirements.md` (AC-004.2 wording)


## D-053 · 004 plan agreed · Cheap

- **Question:** Is the `004-shorter-passwords` plan agreed?
- **Answer:** Yes ("Agree next"). No one-way door, so no ADR.
- **Decided by:** Owner
- **Why:** Neon plan review findings all applied (D-052); no data change and rollback is safe.
- **Date:** 2026-12-20
- **Affects:** `specs/features/004-shorter-passwords/plan.md`

## D-054 · 005 topics only on demand · Cheap

- **Question:** Should topics appear automatically when sources load, or only when asked?
- **Answer:** Only when the person presses **Suggest topics**. With no press, writing makes exactly today's model calls and prompts.
- **Decided by:** Owner ("B, as I need the focus feature to be optimal like today")
- **Why:** Keeps Focus as fast and cheap as today for anyone who doesn't want hints.
- **Date:** 2026-12-20
- **Affects:** `specs/features/005-focus-topics/requirements.md` (AC-005.1, AC-005.3)

## D-055 · 005 Leave out is enforced at the notes step · Cheap

- **Question:** Where do topic choices act?
- **Answer:** In the note-taking prompt (no notes on Leave out, fuller notes on More) and in the script and section prompts (more time on More). Choices are sent next to the typed Focus and don't use its 500 characters.
- **Decided by:** Agent default
- **Why:** The script may only say what is in the notes, so leaving a topic out of the notes is the one place that reliably keeps it out of the episode.
- **Date:** 2026-12-20
- **Affects:** AC-005.3

## D-056 · 005 limits, staleness and skim size · Cheap

- **Question:** How do topic suggestions count for members, what happens when sources change, and how much text does the call read?
- **Answer:** For members, a press counts as one section rewrite and is a heavy job, so there's no new kind of limit. Adding, removing, ticking or unticking a source clears the topics, choices and angles. The call reads a skim: title, headings and paragraph openings, up to 6,000 characters per source and 24,000 in total. There are 3 to 10 topics, labels of at most 40 characters and up to 3 angles, and topics that name no included source are dropped.
- **Decided by:** Agent default
- **Why:** Reusing the rewrite limit avoids a new setting. Clearing is simpler and more honest than keeping choices made for different sources. A skim keeps the call quick on long PDFs.
- **Date:** 2026-12-20
- **Affects:** AC-005.1, AC-005.5, non-functional requirements

## D-057 · 005 approved · Cheap

- **Question:** Is `005-focus-topics` approved for planning?
- **Answer:** Yes ("Approve").
- **Decided by:** Owner
- **Why:** The draft settled every question with logged defaults (D-054 to D-056). It doesn't touch auth, payments, PII or migration, so there was no separate spec review.
- **Date:** 2026-12-20
- **Affects:** `specs/features/005-focus-topics/requirements.md`

## D-058 · 005 plan review findings · Cheap

- **Question:** How do Neon's eight plan-review findings on `005-focus-topics` resolve?
- **Answer:** All applied to `plan.md`:
  1. `work` is shown in shelf rows and the banner, and cleared when any job starts or the topics job ends.
  2. The topics job makes exactly one model call, with a cancel check after it.
  3. The episode lock is held around chip saves, source changes with clearing, and the finish-time key check.
  4. Grok CLI structured output is unwrapped for any dict.
  5. The missing tests were added (hint line, busy chips, Suggest again, member error, 44×44, zero extra calls).
  6. The section prompt also gets Leave out lines.
  7. The file-size baselines are lowered last.
  8. The client's text check matches the server's, and the escaping test covers about lines and angles.
- **Decided by:** Agent default
- **Why:** Each finding was checked against the code and held up. None changes the approved behaviour.
- **Date:** 2026-12-20
- **Affects:** `specs/features/005-focus-topics/plan.md`

## D-059 · 005 plan agreed · Cheap

- **Question:** Is the `005-focus-topics` plan agreed for building?
- **Answer:** Yes ("next"). No one-way door, so no ADR.
- **Decided by:** Owner
- **Why:** Neon's plan review findings were all applied (D-058); there's no data migration and rollback is a revert.
- **Date:** 2026-12-20
- **Affects:** `specs/features/005-focus-topics/plan.md`

## D-060 · 006 anonymous listening stats on share links · Cheap

- **Question:** Can the owner see how long someone listened to an episode?
- **Answer:** Yes, for share links only: anonymous per-link stats (plays, total time listened, finished plays, last played) in the Share dialog, seen only by the episode's own account. The listener's page looks unchanged and reports playback progress while audio plays. No names, IP addresses, cookies or device ids.
- **Decided by:** Owner accepted the recommended option (2026-12-21)
- **Why:** Today the server only logs requests, which can't tell listening time. Counting on the share page is the smallest change that answers the question without identifying anyone. This lifts 003's out-of-scope line "play counts or any analytics on shared links" and D-042's "no analytics" on the share page; ADR 0003 named view counts as a reason to revisit it.
- **Date:** 2026-12-21
- **Affects:** `specs/features/006-listen-stats/requirements.md`; partly supersedes D-042 (analytics only)

## D-061 · 006 change note · Cheap

- **Question:** How does `006-listen-stats` change the frozen product spec?
- **Answer:** R-009 gets a change note (listening stats in the Share dialog, `POST /s/<token>/listen`). "Privacy and data" says plays of a shared link are counted anonymously and deleted with the link. The feature changes AC-001.1 (a new open route), AC-003.1 (dialog), AC-003.2 (page reports progress; `POST` at one path under `/s`), AC-003.3 and AC-003.5 (stats deleted with the link).
- **Decided by:** Agent default (follows D-060)
- **Why:** Keep spec and code in sync before building.
- **Date:** 2026-12-21
- **Affects:** `specs/product/spec.md` R-009, Privacy and data; `specs/roadmap.md`; `specs/traceability.md`

## D-062 · 006 agent defaults · Cheap

- **Question:** The smaller choices in the `006-listen-stats` draft.
- **Answer:**
  - A play is a visit (one page load) with at least 10 seconds of audio playing. Plays count visits, not people; reloading makes a new play. No device id means repeat visits can't be merged, and the dialog says so in one line.
  - Time listened is real playing time (paused, buffering and seeking excluded), so `2×` counts half. Heard is the unique seconds of the recording played in one visit; a play is finished at 90% heard.
  - Last played is the time of the latest report, shown in the viewer's time zone.
  - Reports go every ~30 s while playing and on pause, end and hide/close, fire-and-forget, never retried. Up to 30 s of a visit can go uncounted.
  - The play id lives in page memory only; no cookie and no new `localStorage` key.
  - Server caps: heard ≤ recording length; time listened grows by at most real elapsed time + 5 s per report and 3× the recording length per play; a play counts for 6 hours; 200 new plays per link per day; body ≤ 1 KB; valid reports always answer `204`. Anyone with the link can still add plausible fake plays; the caps bound it, which is enough for a personal-mvp.
  - Stats belong to the link: Stop sharing, episode delete, account removal and `readcast stop-sharing` delete them; disabling keeps them; re-recording keeps them.
  - Figures load when the dialog opens; no live updates.
  - Only the episode's own account sees them; the owner can't see members' stats (as D-029); nothing on the machine CLI.
  - The existing request log stays as it is (it prints the connecting address and masks the token). Stats themselves store no address.
- **Decided by:** Agent default
- **Why:** Smallest honest version of what the owner accepted in D-060, consistent with how share links and isolation already behave.
- **Date:** 2026-12-21
- **Affects:** AC-006.1 to AC-006.5, non-functional requirements, Out of scope
- **Superseded in part by D-064:** the play threshold, the server caps, what is stored, and where stats are kept.

## D-063 · 006 conflicts with ADR 0003 · Costly

- **Question:** ADR 0003 says "Only `GET` and `HEAD` are allowed" under `/s`. Reports need a write. How?
- **Answer:** One exception: `POST /s/<token>/listen`, answered by the share dispatcher before the session check, with the same headers, same-origin rule, single `404` and log masking as the rest of `/s`. Every other path and method under `/s` is unchanged. `sdd-plan` records this as a new ADR that amends ADR 0003; the link shape itself (the one-way door) does not change.
- **Decided by:** Agent default (implied by the owner's choice in D-060)
- **Why:** A `GET` with side effects could be triggered by link previewers and prefetchers; a single narrow `POST` keeps the rest of ADR 0003 intact.
- **Date:** 2026-12-21
- **Affects:** AC-006.3; `docs/adr/0003-share-links-and-one-step-recordings.md` (amended at plan time)
- **Superseded in part by D-064:** other methods on `/s/<token>/listen` answer `405` with `Allow: POST`.

## D-064 · 006 spec review fixes (Gemini Neon) · Cheap

- **Question:** How do Neon's review findings on the `006-listen-stats` draft (and the catches it took from the discarded DeepSeek draft) resolve?
- **Answer:** All applied to `requirements.md`:
  1. **Forged reports:** a play's first report counts at most 45 s of time listened; heard is capped at twice the play's counted time listened plus 5 s (playback is at most `2×`), as well as at the recording's length. Faking a finished 60-minute play now takes about 30 minutes of real reporting.
  2. **Short recordings:** the play threshold is 10 s or the whole recording if shorter; finished stays at 90% heard.
  3. **Take switch:** only the episode's current take is counted (`takes.py` keeps no previous take). A play is tied to the take of its first report; on a take switch the page makes a new play id, so a visit spanning a re-recording can count as two plays. Figures never go down and heard stays within its own recording.
  4. **No per-day history:** stored are total plays plus today's date and new-play count for the 200/day cap; earlier days are discarded.
  5. **Failure and race cases:** a damaged stats file is left untouched (not overwritten, so nothing is lost silently), reports for that link aren't counted, playback and the link work, the dialog shows `Couldn't load listening stats.` with **Try again**, and Stop sharing still deletes it. Reports racing with Stop sharing, episode delete or account removal never bring stats back or leave orphan files. **Last played** moves only when a report counts something. **Create link** shows `No plays yet.` at once. Share with stats works while a job runs. Stats are kept next to the share links, outside episode folders, so they count towards no storage cap and can't block `migrate --undo`.
  6. **Nits:** `Implements: R-009, R-007`; back-pointer under D-042; on `/s/<token>/listen`, `GET`/`HEAD` get the `404` page and other methods `405` with `Allow: POST`; exact formats for Listened (`1 h`, `1 h 12 min`) and Last played (year shown only for earlier years, 24-hour time).
- **Decided by:** Agent default (owner asked for all six fixes, 2026-12-22)
- **Why:** Each finding pointed at a real hole or contradiction; none changes what the owner accepted in D-060.
- **Date:** 2026-12-22
- **Affects:** AC-006.1 to AC-006.5, non-functional requirements, Out of scope; `specs/product/spec.md` R-009; supersedes parts of D-062 and D-063

## D-065 · 006 approved, run unattended · Cheap

- **Question:** Is `006-listen-stats` approved, and how should it run?
- **Answer:** Approved as written, with the owner accepting the points listed at approval: plays can still be faked at real-time speed, listeners get no notice or opt-out, a visit spanning a re-recording counts twice, a damaged stats file stops counting until Stop sharing, and the plan needs an ADR amending ADR 0003. The owner asked to run plan, build and validate unattended. The agent treats the plan as agreed once Neon's review is applied, and stops before merge and deploy, which change the live site. Anything on the AGENTS.md stop-and-ask list (a new dependency, a data migration, a new one-way door, scope growth) still stops the run.
- **Decided by:** Owner (approval and unattended run); agent (where the run stops)
- **Why:** The owner wants it done without stepping through each "next"; merge and deploy stay with the owner.
- **Date:** 2026-12-22
- **Affects:** `specs/features/006-listen-stats/`

## D-066 · 006 plan review (Gemini Neon) and plan agreed · Cheap

- **Question:** How do Neon's findings on the `006-listen-stats` plan resolve, and is the plan agreed?
- **Answer:** All applied to `plan.md`:
  - **Blocker: 6-hour expiry.** Expired plays are kept as tombstones for up to 12 h, so a late report is ignored rather than counted again as a new play.
  - **Blocker: malformed tokens.** `POST /s/<bad>/listen` gets the gone `404`, not `405`, because the path shape is checked before the token.
  - **Blocker: script order.** `share-report.js` loads before `share.js`, and a take's final report is sent before `audio.src` changes, which would clear `audio.played`.
  - **Short-recording forgery.** A play only counts when listened is at least half the duration minus 0.5 s, and a duration of `0` is ignored.
  - **Damaged and missing files.** A damaged file is told apart from a missing one without `_read_json`.
  - **Older episodes.** `current_light` uses the same fallback as `_current`, so episodes with no `take.json` still count.
  - **Order of writes.** Stats are deleted only after `shares.json` is written, and `listens/` is removed when it becomes empty.
  - **Stale dialog answers.** A request counter in the dialog drops answers that arrive too late.
  - **Allow header.** `share_page.py` decides the `Allow` value.
  - **Dates.** Built from fixed month names instead of locale formatting.
  - **Realistic e2e timing.** A short fixture is used for the threshold-on-end test, and one real 10–12 s play for the 10 s threshold.
  - **Missing tests added.** Stop mid-play doesn't trigger the gone view; a pause with nothing new sends no report; reopening the dialog fetches again; `1 of 1 play`; Copy works while the error shows; the methods on `/listen`; the screen-reader label pairs.
- **Decided by:** Agent (applied the review); owner pre-agreed the plan under the unattended run in D-065.
- **Why:** Each finding pointed at a real defect or test gap, and none changes the approved spec. The only spec edit is that each open play stores the time of its latest counted report, which the time cap needs.
- **Date:** 2026-12-22
- **Affects:** `specs/features/006-listen-stats/plan.md`, `requirements.md` AC-006.5

## D-067 · Spec change · Cheap

- **Question:** Should script saves stop a stale copy from overwriting newer edits (BUG-013, overnight bug hunt)?
- **Answer:** Yes: new feature `007-safe-script-saves` (Draft), changing R-004. Feature-level choices are in `specs/features/007-safe-script-saves/decisions.md`.
- **Decided by:** Owner ("spec it", 2026-12-24)
- **Why:** The overnight hunt showed a phone edit silently replaced by an open desktop tab. The client-only mitigation on `fix/overnight-bugfix-2026-12-24` doesn't cover two windows open at once.
- **Date:** 2026-12-24
- **Affects:** R-004, `specs/roadmap.md` item 7, `specs/traceability.md`

- **Question:** When an earlier script with a different number of voices is restored, which voice count wins (BUG-018)?
- **Answer:** The restored script's own. The number of voices is read from the script's lines; `meta.json`'s `mode` is only a copy.
- **Decided by:** Agent default (bug fix; R-004 did not say)
- **Why:** Restore means getting that script back as it was. Reading the lines also repairs episodes that an earlier restore left mismatched.
- **Date:** 2026-12-25
- **Affects:** R-004, `specs/capabilities/writing.md`

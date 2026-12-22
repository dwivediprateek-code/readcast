# 006 Listening stats for share links: validation

Validated on: 2026-12-23
Commit: `c2474fc` (first validation by Neon on `66a8d01`)
Verdict: **Validated** (final verdict by Opus 5.5 after the review fixes in `c2474fc`; the full `bash scripts/check.sh` passed clean on it. The 12 new Share-dialog snapshot baselines await the owner's look.)

## Automated

| Criterion | Test | Result |
|---|---|---|
| AC-006.1 | `tests/test_share_routes.py` (`StatsTests`), `e2e/share-dialog.spec.mjs` (stats, formats, no plays, error + Try again, stale-answer guard, 360 px wrap, 12 snapshots) | Pass (unit + desktop, desktop-safari, phone) |
| AC-006.2 | `e2e/share-page.spec.mjs` (10 s play, pause/dedup, abort/404 ignored, <10 s ended, take switch, no cookie/storage) | Pass on automated suite; **Not yet** on review (see `share-report.js` findings below) |
| AC-006.3 | `tests/test_listen_routes.py`, `tests/test_auth_routes.py`, `tests/test_isolation_routes.py`, `tests/test_share_isolation.py` | Pass |
| AC-006.4 | `tests/test_listens.py` (all caps, 6 h/12 h tombstones, short-recording forgery, daily cap, Last played), `tests/test_listen_routes.py` (strict validation) | Pass |
| AC-006.5 | `tests/test_listens.py` (4 deletion paths, thread race, damaged file untouched, restart, `migrate --undo`), `tests/test_share_routes.py` (disable/enable, re-record, Stop→Create) | Pass |

Output of `bash scripts/check.sh` (full run on clean `66a8d01`):

```text
spec-gate: ok (006-listen-stats is Implementing)
specs: ok (32 criteria in 6 features)
  ok    python syntax
  ok    secrets
  ok    look tokens
  ok    file size
  ok    unit tests
  FAIL  browser tests (full log: test-results/check-logs/browser-tests.log)
  1 failed
    [desktop-safari] › e2e/listen.spec.mjs:67:1 › Space plays and pauses, the arrows move 15 seconds 
  17 skipped
  336 passed (5.7m)
```

Failure note: `[desktop-safari] e2e/listen.spec.mjs:67` failed with `Expected: <= -14, Received: 15` (pre-existing test flake where `before = await position(page)` read `0` before the click-to-30s seek settled; 006 does not touch `listen.js`, `app.js`, or `e2e/listen.spec.mjs`). Re-running `bash scripts/check.sh --feature e2e/listen.spec.mjs` passed cleanly (`ok targeted browser tests`, `check: ok`, 10 s). All 006 unit tests, `e2e/share-dialog.spec.mjs`, and `e2e/share-page.spec.mjs` passed across `desktop`, `desktop-safari`, and `phone`.

## Device checks

Walked on a live `ReadcastServer` using an isolated temp `PDF_PODCAST_HOME` and `READCAST_AUTH_DIR` (random localhost port; live `episodes/`, `~/.config/readcast`, and port `8020` untouched), plus Playwright `phone` (touch), `desktop`, and `desktop-safari` runs.

| Criterion | Device and input | Steps | Evidence | Result |
|---|---|---|---|---|
| AC-006.1 | Phone, touch (360×800 upright & 664×390 sideways) | Signed in, opened recorded episode, tapped **Share** → **Create link**, verified `No plays yet.` with 0 `/share/stats` requests; after a real play reopened **Share** upright and sideways; checked damaged/error + **Try again** + Copy/Stop sharing (`e2e/share-dialog.spec.mjs` on `phone`). | `No plays yet.` with 0 requests; after real play: `Plays 1`, `Listened under 1 min`, `Finished 1 of 1 play`, `Last played 22 Dec, 23:53` + exact quiet note; 2 rows upright (`360 px`, `scrollWidth <= clientWidth`), 1 row sideways (`664×390`, overflow `0`); **Try again** ≥44 px. | Pass |
| AC-006.1 | Desktop, keyboard and mouse (1280×800) | Opened **Share** via `Enter`, created link via `Enter`, closed via `Escape`; reopened by mouse click after real play; tested `Tab`/`Shift+Tab` + `Enter` on **Try again**, `Escape` focus return, and long figures (`1234`, `14 h 32 min`, `125 of 1234 plays`, `21 Dec 2025, 19:35`). | All 4 figures in 1 row (0 overflow even with long figures inside 480 px dialog); `dt`/`dd` roles verified (`term`/`definition` ×4); `aria-live="polite"`; axe 0 violations light & dark; `listenedText`/`lastPlayedText` verified in `Europe/London` and `Asia/Tokyo`. | Pass |
| AC-006.2 | Phone, touch (360×800 upright & 664×390 sideways) | Anonymous visitor tapped Play on a real 4 s shared episode (no mocked `/listen` route); also verified 10 s threshold, pause dedup, aborted/404 reports, take switch (`e2e/share-page.spec.mjs` on `phone`). | Real `POST /s/<token>/listen` answered `204`; 0 cookies; no new `localStorage` keys; sideways overflow `0`; page visually unchanged. **Gap found in review:** idle tab opened >6 h before pressing Play drops all reports (`share-report.js:52,93`), and tail crossing 10 s on pause/hide/end is missed (`share-report.js:63-66,76-83`). | Not yet |
| AC-006.2 | Desktop, keyboard and mouse (1280×800) | Anonymous visitor pressed `Space` to play a real 4 s shared episode to end; verified 10 s threshold, pause dedup, aborted/404 reports, take switch (`e2e/share-page.spec.mjs` on `desktop` & `desktop-safari`). | Real `POST /s/<token>/listen` answered `204`; playback/transcript unaffected on abort/404; same `share-report.js` `began`/tail-threshold bugs apply. | Not yet |
| AC-006.3 | Phone, touch | Server behaviour; verified by `tests/test_listen_routes.py`, `test_auth_routes.py`, `test_isolation_routes.py`, `test_share_isolation.py`. | 204/404 (byte-identical gone page)/405 (`Allow: POST` vs `Allow: GET, HEAD`)/413/400/403, share headers, no cookie, `/s/***` masked log, body never logged. | Pass |
| AC-006.3 | Desktop, keyboard and mouse | Server behaviour; verified by route tests above. | Same as above. | Pass |
| AC-006.4 | Phone, touch | Server behaviour; verified by `tests/test_listens.py` and `tests/test_listen_routes.py`. | 45 s first-report cap, elapsed+5 s cap, 3× duration cap, heard ≤ `min(duration, 2*listened+5)`, short-recording forgery rejected, 6 h expiry + 12 h tombstone, 200/day cap, Last played moves only on growth. | Pass |
| AC-006.4 | Desktop, keyboard and mouse | Server behaviour; verified by unit & route tests above. | Same as above. | Pass |
| AC-006.5 | Phone, touch | Tapped **Stop sharing** → confirm on phone after a real play; checked `READCAST_AUTH_DIR/listens/` on disk. | Stats file deleted and empty `listens/` directory removed immediately; recreating link started at `No plays yet.`. | Pass |
| AC-006.5 | Desktop, keyboard and mouse | Verified `readcast stop-sharing owner` CLI on temp `READCAST_AUTH_DIR`, plus unit/route tests for episode delete, `remove-user`, disable/enable, re-record, damaged file untouched, restart, `migrate --undo`, and thread race. | CLI `stop-sharing` printed `Stopped 1 share link(s) of owner.` and removed `listens/`; all automated lifecycle and race tests passed. | Pass |

## Still works

- Library shelf (`Shared` tag appears/clears cleanly), episode workspace tabs (`Sources`, `Script`, `Listen`), **Account** menu, and **Podcast feed** dialog all verified working on the live temp server and across all existing `e2e/` suites (`account`, `members`, `signin`, `topics`, `share-dialog`, `share-page`, and targeted `listen`).
- Public listener page (`/s/<token>`) visual layout, `share.css`, `gone.html`, and existing snapshots are completely untouched; `app.js` is untouched; `server.py` remains at 348 lines (≤350).

## Fixes after the review

On `c2474fc`, the full `bash scripts/check.sh` ended `ok unit tests`, `ok browser tests`, `check: ok`, with no flake this time.

- **Should-fix: play start time.** `share-report.js` now stamps `began` when the threshold is met, not when the take is shown. A tab opened more than 6 h before pressing Play now reports.
- **Should-fix: threshold crossed in the tail.** A threshold crossed in the tail added on pause, end, hide/close or a take switch now starts the play and sends its report. Both paths go through the new `reach()`.
- **Nits:**
  - `listens._valid` rejects a boolean `v` and negative stored `listened`/`heard`;
  - `load()` treats `RecursionError` as damaged;
  - growth is compared after rounding to 3 decimals;
  - `take()` stops the interval;
  - a failed retry keeps focus on **Try again**.
  - New tests are in `tests/test_listens_load.py`.
- **Not done:** `tabular-nums` on the figures (Polish, taste). It would shift the new snapshots for a cosmetic gain, so it's left for `sdd-polish`.

## Independent review

Conducted directly on Gemini 4 Neon (read-only on product code) across Lens A (correctness, concurrency, security, privacy) and Lens B (visual & UX craft), starting from `bash scripts/review-packet.sh`.

### Blockers

None. (Security, isolation, race safety, damaged-file preservation, counting caps, route status/headers, lock-free report path, and text-only rendering are all solid.)

### Should-fix

1. **`src/pdf_podcast/static/share-report.js:52, 93` — `began` is stamped at page load instead of when the play begins.** `take()` sets `began = Date.now()` when `/s/<token>` loads, and `send()` drops every report if `Date.now() - began > WINDOW` (6 h). If a listener opens a share link in a tab and presses Play more than 6 hours later without reloading (very common on mobile), their entire listen is silently dropped and never counted — conflicting with AC-006.2 and AC-006.4 ("6 hours after it began", matching `listens.py:150` where `start` is set on the first counted report). Fix: initialise `began = 0` in `take()` and set `if (!began) began = Date.now();` when `reached` first becomes true (or on first send), with a regression test.
2. **`src/pdf_podcast/static/share-report.js:63-66, 76-83` — `leave()` and `pause`/`ended` skip the 10-second threshold check after adding the tail delta.** `timeupdate` (line 74) and `every()` (line 62) promote `reached = true` when `listened >= THRESHOLD`, but `leave()` (`visibilitychange`/`pagehide`) and the `pause`/`ended` handler add the tail delta (`step()`/`settle()`) and immediately call `send()` without checking `listened >= THRESHOLD`. A listener whose last `timeupdate` was at `9.85 s` and who pauses, hides/closes the tab, or finishes a ≥10 s episode at `10.15 s` crosses 10 s in the tail delta yet sends nothing. Fix: check `if (!reached && listened >= THRESHOLD) reached = true;` right before the `!reached` guard in `send()` (or in `leave()` and `pause`/`ended`), with a regression test.

### Nits

1. **`src/pdf_podcast/static/account.css:44`** — Add `font-variant-numeric: tabular-nums;` to `#share-stats dd` to match `design-craft.md` (#3), `ui-rules.md` (line 24), and `#who-usage` (line 24 of `account.css`).
2. **`src/pdf_podcast/listens.py:55, 66, 82, 156-167`** — Four tiny hardening edges:
   - Line 55: `data["v"] != 1` allows `{"v": true, ...}` in Python because `True == 1`; guard `isinstance(data["v"], bool)`.
   - Line 66: `_valid` checks `data["listened"] >= 0` but not `row["listened"] >= 0` / `row["heard"] >= 0` on open rows.
   - Line 82: `json.loads(text)` catches `ValueError` but not `RecursionError` (unlike `share_page.py:54`).
   - Lines 156–167: `more > row["listened"] or heard_now > row["heard"]` is checked before `round(..., 3)`, so a crafted request sending `+0.0001` passes `grew = True` and bumps `data["last"]` even though the stored rounded values don't change; round before comparing.
3. **`src/pdf_podcast/static/sharing.js:69-70`** — If a keyboard user activates **Try again** (`retry === true`) and the retry fails again, `replaceChildren(...)` removes the focused button without refocusing the newly created **Try again** button.
4. **`src/pdf_podcast/static/share-report.js:88-98`** — `take()` does not call `halt()`, so if a take switch occurs after an audio `error` event (without `pause`/`ended`) and the new take stays paused, the 30 s timer keeps running harmlessly.

### Verified clean (focus areas)

- **Races & deletion paths:** `listens.record`, `Shares._update` (`stop`, `stop_all`), and `Accounts.remove` (`prune_shares`) all serialize on `authfiles.dir_lock` (in-process `RLock` + cross-process `flock`). `record` re-reads `shares.json` under the lock (`_still_a_link`); `listens.delete` runs inside the lock *after* `atomic_write(shares.json)`, deletes damaged files too, and `rmdir`s empty `listens/`. Stats cannot come back or be orphaned.
- **Damaged files:** `load()` treats only `FileNotFoundError` as missing and raises `Damaged` for unreadable/non-UTF-8/non-JSON/wrong-shape files; `record()` catches `Damaged` and returns `False` without writing.
- **Counting caps (AC-006.4):** 45 s first-report cap, `prev + max(0, now - seen) + 5`, `3 * duration`, `heard <= min(duration, 2 * listened + 5)`, short-recording `listened >= duration/2 - 0.5 and heard >= duration - 0.5`, 6 h window with 12 h tombstones, 200/day local-date cap with no per-day history, take tie, and `last` updated only on growth.
- **`POST /s/<token>/listen` (AC-006.3):** Dispatched before session check; cross-site `403`; framing checks (`400`/`413` with `close_connection`) before body read; constant-work `lookup` before `_report` (so wrong/stopped/malformed/disabled tokens always return byte-identical `404` gone page); `GET`/`HEAD` get `404` gone page; `PUT`/`DELETE`/`PATCH`/`OPTIONS` get `405 Allow: POST`; all other `/s` paths keep `405 Allow: GET, HEAD`; `Cache-Control: no-store`, `X-Robots-Tag: noindex`, `Referrer-Policy: no-referrer`, never `Set-Cookie`, `Cookie` ignored; token masked as `/s/***` and body never logged.
- **No episode lock:** `takes.current_light` reads `take.json` (or `meta.json` + `_stamp`) with zero locks; verified by patching `episode_lock` to fail.
- **Listener page & dialog guards:** `shareReport.take()` runs immediately before `audio.src = ...` (`share.js:190-191`); `fetch` uses `credentials: "omit"` and `keepalive: true`; zero cookies or new `localStorage` keys; `sharing.js` guards every stats fetch with `statsAsk` across close/reopen/Stop sharing/Create link and renders figures strictly via text nodes (`core.js` `h()`).

## Visual & UX critique (10-point Craft Scorecard)

Reviewed the 12 new snapshots in `e2e/share-dialog.spec.mjs-snapshots/` via two contact sheets (`sheet-360.png` for 360 px phone width and `sheet-wide.png` for 1100 px desktop width, light and dark across stats / no-plays / error states, each sheet inspected once), plus the live long-figure stress test.

| # | Criterion | Grade (Pass / Polish / Fail) | Notes |
|---|---|---|---|
| 1 | First-impression calm & clarity *(taste)* | Pass | Quiet 4-item definition list fits naturally inside the existing Share dialog; Copy remains the unmistakable primary CTA. |
| 2 | Token & colour discipline *(blocks)* | Pass | `check-tokens.mjs` passes; zero raw colours/radii/font sizes; uses `--soft`, `--text-small`, and existing `.btn` tokens cleanly. |
| 3 | Optical typography & alignment *(taste)* | Polish | Clean two-column (360 px) and four-column (wide) alignment, flush with the link input edges; add `font-variant-numeric: tabular-nums` on `#share-stats dd` (Nit #1). |
| 4 | Spacing rhythm & density *(taste)* | Pass | 12 px/16 px grid gaps, 10 px stack gap, and 12 px vertical margin sit cleanly between the private-network note and action row; even long figures fit one row at 480 px with 0 overflow. |
| 5 | Touch & ergonomic craft *(blocks)* | Pass | **Try again**, **Copy**, **Stop sharing**, and **Close** all meet ≥44 px height with generous separation; no horizontal scroll at 360 px upright or 664×390 sideways. |
| 6 | Tactile feel & zero layout shift *(blocks)* | Pass | Clear `:focus-visible` rings, disabled guard on **Try again** click, and focus restored on retry success. Note (non-blocking, per agreed `plan.md`): because stats fetch after `showModal()` and `#share-stats` starts empty, the dialog expands vertically once stats arrive. |
| 7 | Light & dark parity *(blocks)* | Pass | Deep pine `#12312a` dark sheet with `#e9f3ef` primary and `#a3bdb4` muted labels mirrors light mode intentionally; axe contrast passes in both modes. |
| 8 | Empty, loading & error states *(blocks)* | Pass | Plain `No plays yet.` line; clear `Couldn't load listening stats.` with outlined **Try again** button that keeps Copy and Stop sharing usable. |
| 9 | Cross-screen consistency *(taste)* | Pass | Matches the Podcast feed / Change password dialog frame and Readcast's quiet typography. |
| 10 | Anti-slop check *(blocks)* | Pass | Zero banned tells, no raw browser defaults, no decorative chrome or icons. |

**Snapshot baselines:** 12 new baselines in `e2e/share-dialog.spec.mjs-snapshots/` (`share-stats-{stats,no-plays,error}-{360,wide}-{light,dark}-desktop-linux.png`) look clean and need the owner's yes before merge. Zero existing snapshots were changed.

## For the owner to try

1. **Phone:** Open a recorded episode, tap **Share** → **Create link**; confirm `No plays yet.` appears straight away, then open the link in a private tab, play >10 s, and reopen **Share** to see the 4 figures wrap cleanly into two rows.
2. **Phone (sideways):** Rotate to landscape with the Share dialog open and confirm the 4 figures sit in one row with no sideways scroll.
3. **Desktop:** Open **Share** via keyboard (`Enter`), inspect the 4 figures in one row and the quiet note, press `Escape`, and confirm focus returns to **Share**.
4. **Desktop:** Stop sharing, confirm, then click **Create link** again and confirm stats restart at `No plays yet.` and the old link shows the gone page.
5. **Desktop / Phone:** Approve the 12 new Share dialog snapshots in `e2e/share-dialog.spec.mjs-snapshots/`.

## Not verified

- Real physical iOS Safari and Android Chrome `fetch(..., {keepalive: true})` delivery on tab close/app kill (verified in headless Playwright Chromium and WebKit; spec accepts up to 30 s uncounted when a mobile browser drops keepalive on close).
- Real Cloudflare tunnel / `READCAST_PUBLIC_URL` HTTPS end-to-end report delivery (verified locally over HTTP with `Origin` and `Sec-Fetch-Site: same-origin` headers).
- Waiting a full 30 seconds in a live browser for the periodic `EVERY = 30000` interval report (verified by code inspection per `plan.md` Task 4).
- Physical touch ergonomics on a handheld phone screen and owner acceptance of the 12 new snapshot baselines.

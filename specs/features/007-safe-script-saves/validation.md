# 007 Safe script saves across devices: validation

Validated on: 2026-12-25
Commit: `d14eae5`
Verdict: **Validated** (direct Lens A + Lens B review on Gemini 4 Neon, strictly read-only on product code; zero blockers, zero should-fix defects, zero Visual Craft Scorecard failures; `Gear: personal-mvp`. Owner accepted feature and 4 new snapshot baselines on 2026-12-25 via "Merge".)

## Automated

| Criterion | Test | Result |
|---|---|---|
| AC-007.1 | `tests/test_script_saves.py` (`VersionTests`, `LockTests`), `e2e/safe-saves.spec.mjs` ("the conflict: the sentence, the text kept, nothing more sent, and the page stays put", "a save queued behind a refused one sends nothing") | Pass (unit + desktop, desktop-safari, phone) |
| AC-007.2 | `e2e/safe-saves.spec.mjs` ("Load the latest takes the other copy, and the next edit saves") | Pass (desktop, desktop-safari, phone) |
| AC-007.3 | `tests/test_script_saves.py` (`KeepMineTests`), `e2e/safe-saves.spec.mjs` ("Keep mine saves this copy, keeps theirs, and the other page is told next", "Keep mine that cannot save says why and keeps the choices") | Pass (unit + desktop, desktop-safari, phone) |
| AC-007.4 | `tests/test_script_saves.py` (`VersionTests`, `WriterTests`), `e2e/safe-saves.spec.mjs` (slow saves, lost answer + busy 409, title/music/source tick/import/restore/rewrite/new script, typed as job starts, visibilitychange after autosave, source tick after other edit) | Pass (unit + desktop, desktop-safari, phone) |
| AC-007.5 | `e2e/safe-saves.spec.mjs` ("the notice is on screen at line 30, fits, and is read out once", held draft & legacy held draft across sign-out, axe + 4 snapshots) | Pass (desktop, desktop-safari, phone) |
| AC-007.6 | `tests/test_script_saves.py` (`test_no_version_means_the_last_save_wins`, `test_an_empty_or_odd_version_never_matches`) | Pass (unit) |

Result of `PW_ALL_BROWSERS=1 bash scripts/check.sh` on clean `d14eae5`:
`spec-gate: ok` · `specs: ok (38 criteria in 7 features)` · `ok python syntax` · `ok secrets` · `ok look tokens` · `ok file size` · `ok unit tests` · `ok browser tests` · `check: ok` (12m8s, all 3 Playwright projects: `desktop`, `desktop-safari`, `phone`).

Note on first run: an earlier run hit a pre-existing timing flake in `tests/test_isolation_routes.py:171` (`JobTests.run_script_job` exits `mock.patch("pdf_podcast.jobs.write_script", fake)` before the background thread reaches `write_script`; untouched by 007). Re-running `PW_ALL_BROWSERS=1 bash scripts/check.sh` passed cleanly with zero failures.

## Device checks

Walked on a live `ReadcastServer` using isolated temp `PDF_PODCAST_HOME` and `READCAST_AUTH_DIR` (live `episodes/`, `~/.config/readcast`, and port `8020` untouched), plus Playwright `phone` (WebKit iPhone 13 touch), `desktop` (Chromium), and `desktop-safari` (WebKit).

| Criterion | Device and input | Steps | Evidence | Result |
|---|---|---|---|---|
| AC-007.1 | Phone, touch (375×667 upright & 667×375 sideways) | Opened 30-line script, edited line 2 from another client, edited line 1 on phone; checked notice, text retention, autosave halt, Back/tab stay. | Exact sentence, B's text kept & selectable, 0 further PUTs, `beforeunload` prevented, Back stays on script with notice; `0 px` overflow upright & sideways. | Pass |
| AC-007.1 | Desktop, keyboard and mouse (1280×800) | Two open tabs on same episode: tab A saved line 2, tab B edited line 1; pressed browser Back and checked tabs/Home/autosave. | Exact sentence in sticky panel, B's text kept, server still holds A's edit, Back keeps B on `/?episode=<id>&tab=script` with toast and notice. | Pass |
| AC-007.2 | Phone, touch | Triggered conflict on phone, tapped **Load the latest (drops your unsaved edits here)**, then edited and saved. | Loaded desktop's text, `#saved` read `Loaded the latest.`, choices hid, next edit saved cleanly (`Saved.`). | Pass |
| AC-007.2 | Desktop, keyboard and mouse | Focused `#saved`, pressed `Tab` → `Enter` on **Load the latest (drops your unsaved edits here)**, then edited and saved. | Loaded A's line 2, focus moved to `#saved` (`Loaded the latest.`), next edit saved cleanly. | Pass |
| AC-007.3 | Phone, touch | Emptied line 30 and tapped **Keep mine** (checked error toast + notice stays), restored text, tapped **Keep mine**; checked toast and server. | Empty line showed toast `Not saved: one line is empty.` keeping notice; valid **Keep mine** showed `Saved yours. The other version is in Earlier scripts.`, archived A's copy, saved B's. | Pass |
| AC-007.3 | Desktop, keyboard and mouse | Pressed `Tab` ×2 → `Enter` on **Keep mine**; then edited on tab A. | Toast `Saved yours. The other version is in Earlier scripts.`, `#saved` updated to `Saved.`, tab A's next save got the conflict notice; unit + e2e also proved cast/names/show notes/title preserved. | Pass |
| AC-007.4 | Phone, touch | Single-device normal edit + automated `phone` suite (slow saves, lost answer + busy 409, title/music/source tick/import/restore/rewrite/new script, tab return). | Zero false conflicts; `saving` resets when idle so `visibilitychange` reloads after autosave. | Pass |
| AC-007.4 | Desktop, keyboard and mouse | Single-device normal edit + automated `desktop` & `desktop-safari` suites + `WriterTests` (every server writer returns usable `script_version`). | Saved immediately with no new prompts or added delay; all single-device flows conflict-free. | Pass |
| AC-007.5 | Phone, touch (375×667 upright & 667×375 sideways, light & dark) | Scrolled to line 30 and focused textarea; rotated sideways; tested light & dark; verified held draft & legacy held draft across sign-out in `e2e/safe-saves.spec.mjs`. | Fixed top notice visible at line 30 (`y: 8..202` upright, `y: 8..107` sideways with side-by-side buttons), buttons 66 px / 44 px upright and 44 px / 44 px sideways with 8 px gap, `0 px` overflow, announced once (`MutationObserver`). | Pass |
| AC-007.5 | Desktop, keyboard and mouse (1280×800, light & dark) | Scrolled to line 30 in light & dark; navigated buttons via `Tab` + `Enter`; verified axe scan and held drafts. | Sticky panel notice `292×168` stays in viewport (`y: 387..555`), buttons 66 px / 44 px with 8 px gap, `0 px` overflow, axe found 0 new violations in light and dark. | Pass |
| AC-007.6 | Phone & Desktop (API / server) | Verified in `tests/test_script_saves.py` (`test_no_version_means_the_last_save_wins`). | `PUT /script` without `base_version` or with `base_version: null` saves last-write-wins as before. | Pass |

## Still works

- Live walkthrough + full `e2e/` suite verified Shelf, Sources tab (tick source, Write button), Listen tab (recorded two-voice episode playback controls, `0 px` phone overflow), and Account menu (`Escape` closes cleanly) on both desktop and phone.
- Share page (`/s/<token>`) and RSS feed (`/feed/...`) verified never to include `script_version`.

## Independent review

Conducted directly on Gemini 4 Neon (read-only on product code) across Lens A (correctness, concurrency, security, architecture) and Lens B (visual & UX craft), starting from `bash scripts/review-packet.sh`.

- **Blockers:** None.
- **Should-fix:** None.
- **Builder's design question (phone fixed notice covering header/tabs at `scrollY === 0`):** Acceptable and preferable. While in conflict, header Home and Sources/Listen tabs are blocked by `flush()` anyway until a choice is made; placing the card at the top keeps it clear of the phone keyboard when editing down in the script, and `About 3 min` / `Record` / script lines remain visible below.
- **Builder's two additions beyond plan (`saving.js`):** Both verified sound — guarding `visibilitychange` with `revision !== seen` closes a real race where a slow `GET` could overwrite text typed and saved meanwhile, and switching to `tab = "script"` in `stopForConflict()` guarantees the choices appear if a conflict occurs after a render switches tabs.
- **Verified clean:** Atomic single-read hash (`load_script_version`); every `script.json` writer holds `episode_lock` (`_save_script`, `_rename`, `replace_script` across jobs/import/restore); lock order `episode_lock` → `_BUSY_LOCK` in `jobs.claim` with zero inversions; `public_view` built inside lock, HTTP response written outside; `keep_mine` strict boolean, cast/name sanitization, single-archive resend safety, malformed-body `400` with zero writes; single-flight client queue, `base` never read from `ep.script_version`, stale-episode guard, `unsure` resend through network loss and busy `409`, `popstate` URL restoration, legacy held-draft safety, central auth + per-account isolation + text-only DOM rendering.
- **Nits (non-blocking):**
  1. `tests/test_script_saves.py` and `e2e/safe-saves.spec.mjs` omit literal `AC-007.1`..`AC-007.6` labels, so `scripts/review-packet.sh` prints `none` even though all 6 criteria have tests (mapped in `specs/traceability.md` and above).
  2. `src/pdf_podcast/static/app.css`: `button[aria-disabled="true"]` has no dimmed/default-cursor visual state matching `button:disabled` (`app.css:40`) while a Load/Keep request is in flight.
  3. Pre-existing test flake outside 007: `tests/test_isolation_routes.py:171` (`run_script_job`) unpatches `write_script` before the background thread runs.

## Visual & UX critique (10-point Craft Scorecard)

Reviewed desktop (`sheet-desktop.png`: light/dark top + scrolled line 30), phone (`sheet-phone.png`: 375×667 upright top/line 30/empty-line error + 667×375 sideways, light & dark), and the 4 new committed snapshots (`sheet-snapshots.png`), inspecting each contact sheet once.

| # | Criterion | Grade (Pass / Polish / Fail) | Notes |
|---|---|---|---|
| 1 | First-impression calm & clarity *(taste)* | Pass | Red conflict sentence and two calm outlined choices sit right below Record on desktop and cleanly at the top on phone; unmistakable what happened and what each choice does. |
| 2 | Token & colour discipline *(blocks)* | Pass | `check-tokens.mjs` passes; zero raw colours, radii, or font sizes; uses `--sheet`, `--edge`, `--record`, `--soft`, `--radius-card`, `--text-small`. |
| 3 | Optical typography & alignment *(taste)* | Pass | Bold label + soft parenthetical inside **Load the latest** reads naturally; clean wrapping in desktop panel, phone upright, and single-row phone sideways. |
| 4 | Spacing rhythm & density *(taste)* | Pass | 8 px button/stack gaps and 12 px card padding align with gutters; landscape card is compact (99 px tall) leaving script lines readable. |
| 5 | Touch & ergonomic craft *(blocks)* | Pass | Buttons measure 66 px & 44 px upright (44 px & 44 px sideways) with 8 px gap; 0 px horizontal scroll at 375×667, 667×375, and 1280×800; top placement clears `env(safe-area-inset-top)` and phone keyboard. |
| 6 | Tactile feel & zero layout shift *(blocks)* | Pass | `.save-state` reserves `minHeight` before `.clash` floats `.save-in`; focus moves to `#saved` with `preventScroll`; double-press guard via `aria-disabled` (polish note: add dimmed style for `aria-disabled="true"`). |
| 7 | Light & dark parity *(blocks)* | Pass | Both light and deep-pine dark modes look intentionally designed with strong contrast; axe reports 0 new violations in both modes. |
| 8 | Empty, loading & error states *(blocks)* | Pass | Conflict notice, empty-line toast (`Not saved: one line is empty.`), and busy-episode toast all preserve edits and keep both choices usable. |
| 9 | Cross-screen consistency *(taste)* | Polish | Matches Readcast's calm `.panel`/`.btn` language; an optional subtle shadow on the fixed phone card would add separation over the white `.panel` at `scrollY === 0`. |
| 10 | Anti-slop check *(blocks)* | Pass | Zero banned tells, no raw browser defaults, no decorative chrome or icons. |

**Snapshot baselines:** 4 new baselines in `e2e/safe-saves.spec.mjs-snapshots/` (`clash-{375,wide}-{light,dark}-desktop-linux.png`) accepted by the owner on 2026-12-25 ("Merge"). Zero existing snapshots were changed.

## For the owner to try

1. **Phone (real iPhone with on-screen keyboard open):** Open the same script on desktop and iPhone. Save an edit on desktop, then scroll down on iPhone, tap a line so the on-screen keyboard opens, and type — confirm the red conflict notice stays visible at the top above the keyboard and neither button is cut off.
2. **Phone (touch):** Tap **Load the latest (drops your unsaved edits here)** and confirm desktop's edit appears and your next edit saves normally.
3. **Desktop (keyboard):** Trigger a conflict again with two browser tabs; press `Tab` from the status line to **Keep mine** and press `Enter`. Confirm the toast `Saved yours. The other version is in Earlier scripts.`, check **Earlier scripts** has the other copy, and type in the other tab to confirm it gets the conflict notice.
4. **Desktop:** While in conflict, press the browser **Back** button and confirm you stay on the script with your text and the conflict notice intact.
5. **Desktop / Phone:** Approve the 4 new conflict-notice snapshots in `e2e/safe-saves.spec.mjs-snapshots/`.

## Not verified

- A real physical iPhone with the iOS on-screen keyboard open (Playwright WebKit has no virtual keyboard; verified fixed top placement and `env(safe-area-inset-top)` at 375×667 upright and 667×375 sideways).
- Owner acceptance of the 4 new snapshot baselines in `e2e/safe-saves.spec.mjs-snapshots/`.
- BUG-018 (restoring an earlier script with a different voice count keeps old `meta.mode`) — out of scope, logged in `BUGS.md`.

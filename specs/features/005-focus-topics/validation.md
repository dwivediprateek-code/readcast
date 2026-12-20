# 005 Focus topics (suggested on demand): validation

Validated on: 2026-12-20 — **Validated** (0 Blockers, 0 Should fix, 0 Nits remaining; all 7 findings from initial pass `efaa4d1` resolved)
Commit: `a9c5292` (rebased onto `master` `3627844`, keeping `004-shorter-passwords`)

## Automated

| Criterion | Test | Result |
|---|---|---|
| AC-005.1 | `tests/test_topics.py` (`SkimTests`, `CleanTests`, `GrokStructuredOutputTests`), `tests/test_topics_routes.py` (`SuggestTests`, `MemberLimitTests`, `NothingAutomaticTests`), `tests/test_auth_routes.py`, `tests/test_isolation_routes.py`, `e2e/topics.spec.mjs` (suggest flow, `"Found N topics."` toast, scrolled-down 360×800 loading/Stop & error banners in viewport, Stop on Suggest again keeps old topics without `"Found"` toast) | Pass in full check (desktop, desktop-safari, phone) |
| AC-005.2 | `tests/test_topics_routes.py` (`ChoiceTests`), `e2e/topics.spec.mjs` (tap cycle, Tab+Enter/Space, desktop hover style & hint preview, reload persistence, 500 revert, chip save queue & `flush()` before Write, rapid double-tap 500 recovery, 44×44 hitboxes, 360 px no horizontal scroll, disabled while busy) | Pass in full check (desktop, desktop-safari, phone) |
| AC-005.3 | `tests/test_prompt_golden.py` (`GoldenPromptTests` against `tests/golden/prompts_005.json`), `tests/test_topics.py` (`KeyAndSteerTests`, `SteerPromptTests`), `tests/test_topics_routes.py` (`WritingTests`) | Pass in full check |
| AC-005.4 | `e2e/topics.spec.mjs` (angle into empty Focus, newline append, saved to server, 500-char limit toast, disabled while busy) | Pass in full check (desktop, desktop-safari, phone) |
| AC-005.5 | `tests/test_topics.py` (`CleanTests.test_text_stays_text`, `KeyAndSteerTests`), `tests/test_topics_routes.py` (`TruthTests` incl. concurrent `test_two_sources_ticked_at_once_are_both_saved`, `NothingAutomaticTests`, `PublicPagesTests.test_the_share_page_the_transcript_and_the_feed_carry_no_topics_or_angles`), `e2e/topics.spec.mjs` (markup as plain text, untick clears topics) | Pass in full check |

Output of `bash scripts/check.sh` on commit `a9c5292` (clean tree, 5m2s):

```text
spec-gate: ok (005-focus-topics is Implementing)
specs: ok (27 criteria in 5 features)
  ok    python syntax
  ok    secrets
  ok    look tokens
  ok    file size
  ok    unit tests
  ok    browser tests
check: ok
```

## Device checks

Initial full walk (commit `efaa4d1`): walked on Playwright Chromium against a temporary Readcast server (`PDF_PODCAST_HOME` and `READCAST_AUTH_DIR` in `/tmp`, free port, stopped after the run) with one test `owner` account and two short text sources ("Solar Battery Report" and "Utility Pricing Memo"). Phone used touch (`tap`) at 360×800 upright and 800×360 sideways; desktop used keyboard and mouse at 1280×800; both checked in light and dark modes. Real OpenCode Go (`opencode-go/glm-5.3-flash`) was called for Suggest topics (once on phone, once on desktop) and once for Write the script (Brief, 2 min). Contact sheets (`sheet-phone.png`, `sheet-desktop.png`) were generated with `node scripts/contact-sheet.mjs` and inspected once each.

Re-walk after fixes (commit `a9c5292`): walked findings 1, 2, 3, and 6 on Playwright Chromium against a fresh temporary Readcast server (temporary `PDF_PODCAST_HOME` and `READCAST_AUTH_DIR`, free port, stopped and deleted on exit) using faked slow/failed/stopped route responses (no live model calls). Generated and inspected `sheet-rewalk-phone.png` (360×800 touch, light & dark) and `sheet-rewalk-desktop.png` (1280×800, light & dark) once each.

| Criterion | Device and input | Steps | Evidence | Result |
|---|---|---|---|---|
| AC-005.1 | Phone, touch | Initial walk: real `opencode-go/glm-5.3-flash` call returned 5 grounded topics (max label 30 chars ≤40, max about 95 chars ≤140) and 3 angles, disabled tooltip checked on no-text source. Re-walk on `a9c5292`: opened episode at 360×800 (light & dark), scrolled down to Focus (`scrollY=691`), tapped **Suggest topics** — page scrolled immediately to `scrollY=0`, `#banner` and **Stop** sat inside viewport (`top=271..315`), then failure banner (`Couldn't find topics in these sources. Try again, or type a focus.`) appeared in viewport (`top=193..297`). | `sheet-phone.png`, `sheet-rewalk-phone.png` (`phone-light-01-loading`, `phone-light-02-error`, `phone-dark-01-loading`, `phone-dark-02-error`), `e2e/topics.spec.mjs` | **Pass** |
| AC-005.1 | Desktop, keyboard and mouse | Initial walk: real `opencode-go/glm-5.3-flash` call via keyboard `Enter` returned 5 grounded topics and 3 angles. Re-walk on `a9c5292`: scrolled down in dark mode, clicked **Suggest again** — error banner scrolled into viewport (`top=153..233`, `scrollY=0`). Clicked **Suggest again** → **Stop** — banner cleared, all 4 chips stayed untouched, `#toast` stayed hidden (no false `"Found"` toast). Re-ran **Suggest again** to completion (`message: "Found 4 topics."`) — `#toast` showed `"Found 4 topics."`. | `sheet-desktop.png`, `sheet-rewalk-desktop.png` (`desk-light-02-after-stop`, `desk-dark-02-error`), `e2e/topics.spec.mjs` | **Pass** |
| AC-005.2 | Phone, touch | Tapped chip `Battery chemistry cost shift`: cycled neutral → More (`+`, `aria-label="..., more"`) → Leave out (`−`, `line-through`, `aria-label="..., leave out"`) → neutral. Hint line showed about text + `From: Solar Battery Report.`. Measured all chips, angles and Suggest button at 360 px: min hitbox 117×44 px, 0 horizontal scroll upright (360×800) and sideways (800×360). Reloaded page and verified choices persisted. | `sheet-phone.png`, `e2e/topics.spec.mjs` | **Pass** |
| AC-005.2 | Desktop, keyboard and mouse | Initial walk: keyboard `Tab`/`Enter`/`Space`, 3 px pine focus ring, cross-context persistence. Re-walk on `a9c5292`: (1) hovered `Pricing` in light (`rgb(255,255,255)` → `rgb(217,235,228)`) and dark (`rgb(18,49,42)` → `rgb(27,68,58)`) — `.topic-hint` updated to `"What it covers. From: Newsletter, Memo."` while chip stayed `neutral`; (2) delayed `PUT /topics` by 500 ms, clicked `Security` then **Write the script** — verified strict order `put-start -> put-end:200 -> write-start` and server already held `Security=more` before `POST /script` fired; (3) rapid double-click on `Pricing` with 1st `PUT` returning 500 and 2nd hitting real server — 2 PUTs sent, server saved `out`, UI stayed `Pricing, leave out`. | `sheet-desktop.png`, `sheet-rewalk-desktop.png` (`desk-light-01-hover`, `desk-dark-01-hover`), `e2e/topics.spec.mjs` | **Pass** |
| AC-005.4 | Phone, touch | Tapped angle 1 into empty Focus (filled + saved), tapped angle 2 (appended on new line + saved to server). Filled Focus to 495 chars and tapped angle 1: Focus stayed 495 chars and toast showed `"Focus is full. Shorten it first."`. | `e2e/topics.spec.mjs` (phone) | **Pass** |
| AC-005.4 | Desktop, keyboard and mouse | Focused angle 1 with keyboard and pressed `Enter`: inserted into Focus and saved. Full-focus toast and busy-disabled state covered in `e2e/topics.spec.mjs` (desktop + desktop-safari). | `e2e/topics.spec.mjs` | **Pass** |
| AC-005.5 | Phone, touch | Unticked Source 2 via tap: all 5 chips and 3 angles disappeared immediately and button reverted to **Suggest topics**. | `e2e/topics.spec.mjs` (phone) | **Pass** |
| AC-005.5 | Desktop, keyboard and mouse | Unticked Source 2 via click: chips cleared immediately. Opened episode seeded with `<b>Bold</b>`, `<script>window.__xss=1</script>`, and `<img src=x> Angle?`: zero injected DOM nodes, `window.__xss` false, literal markup text displayed. | `e2e/topics.spec.mjs` | **Pass** |
| AC-005.3 | Phone, touch (write after choosing; check the notes) | Set `Battery chemistry cost shift` to **More** and `EU battery recycling mandates` to **Leave out**, cleared Focus, picked Brief (2 min), tapped **Write the script** (1 real `opencode-go/glm-5.3-flash` write). Completed cleanly (`script_ready`, 306 words, title `"Why Cheap Battery Chemistry Is Reshaping the Grid"`). Inspected saved notes (`cards`) and script: **zero** claims or mentions of EU recycling, cobalt/lithium recovery, 2027 mandates, or disassembly plants; **Battery chemistry** led the notes (2 claims) and opened the script. | Initial walk log | **Pass** |
| AC-005.3 | Desktop, keyboard and mouse (write after choosing; check the notes) | Opened the same episode on desktop Sources tab and Script tab: verified Notes display matches the steered cards (EU recycling absent, LFP/sodium-ion chemistry prominent) and script matches notes. Rewrite-section steer verified in `tests/test_topics_routes.py`. | `sheet-desktop.png`, `tests/test_topics_routes.py` | **Pass** |

## Still works

| Feature | Check | Result |
|---|---|---|
| Shelf & episode creation | Created episode from pasted text, added second source, opened shelf on phone & desktop; concurrent source unticks locked (`test_two_sources_ticked_at_once_are_both_saved`) | Pass |
| Script editor | Opened Script tab on generated and recorded episodes, verified turns and title edit | Pass |
| Listen view & Share link (003) | Opened Listen tab on seeded recorded episode with `topics` in `meta.json`; automated `PublicPagesTests` confirms `/s/<token>` HTML and `/s/<token>/transcript` contain zero topic/angle/focus/source tokens | Pass |
| Private RSS feed (001/002) | Automated `PublicPagesTests` confirms `/feed/<secret>/podcast.xml` contains zero topic/angle/focus/source tokens | Pass |
| Sign-in, accounts, limits, isolation & shorter passwords (001/002/004) | Rebased cleanly onto `master` (`3627844`, 004 8-character password changes intact in `auth.py`, `password.js`, `index.html`, `README.md`, `test_auth_routes.py`); full `bash scripts/check.sh` passed (`test_auth_routes.py`, `test_account_routes.py`, `test_password_limits.py`, `test_isolation_routes.py`, `e2e/signin.spec.mjs`, `e2e/account.spec.mjs`, `e2e/members.spec.mjs`, `e2e/listen.spec.mjs`, `e2e/share-*.spec.mjs`) | Pass |

## Independent review

Both lenses were run directly on Gemini Neon (read-only on product code; `Gear: personal-mvp`). Initial pass reviewed `efaa4d1` (6 commits, 29 files); re-check reviewed `git log master..HEAD` (9 commits, 30 files) and the two fix commits `3b506a3` and `a9c5292`.

### Findings — 0 remaining (all 7 from initial pass resolved)

1. **Resolved (was Blocker) — Phone loading banner, Stop button, and error banner off-screen on Suggest topics**
   - **Fix:** `src/pdf_podcast/static/topics.js:13-22` (`suggestTopics` now calls `scrollTo(0, 0)`, matching `started()`), regression test in `e2e/topics.spec.mjs:184-208`.
   - **Verified:** Passed in `check.sh` and re-walked at 360×800 touch (light & dark) and 1280×800 dark (`sheet-rewalk-phone.png`, `sheet-rewalk-desktop.png`).
2. **Resolved (was Should fix) — False `"Found N topics."` toast when Stop cancels Suggest again**
   - **Fix:** `src/pdf_podcast/static/app.js:321-322` gates the toast on `/^Found \d+ topics\.$/.test(data.message)`, regression tests in `e2e/topics.spec.mjs:47-50, 210-229`.
   - **Verified:** Passed in `check.sh` and re-walked on desktop (`Stop` keeps 4 chips with `#toast` hidden; real completion shows `"Found 4 topics."`).
3. **Resolved (was Should fix) — Client-side races on topic chip saves**
   - **Fix:** `src/pdf_podcast/static/topics.js:10, 43-59` serialises chip saves through shared `topicSaves` queue and only reverts on error when `item.choice === wanted`; `src/pdf_podcast/static/app.js:823-824` awaits `Promise.all([saving, topicSaves])` in `flush()` (called before Write, Rewrite section, Record, Suggest, and navigation). Regression tests in `e2e/topics.spec.mjs:231-270`.
   - **Verified:** Passed in `check.sh` and re-walked on desktop (500 ms delayed `PUT` finished before `POST /script`; rapid double-tap with 1st `PUT` returning 500 left both UI and server on `out`).
4. **Resolved (was Should fix) — Missing automated test for share page and RSS feed unchanged**
   - **Fix:** `tests/test_topics_routes.py:455-479` (`PublicPagesTests.test_the_share_page_the_transcript_and_the_feed_carry_no_topics_or_angles`).
   - **Verified:** Confirms signed-in view has topics while `/s/<token>`, `/s/<token>/transcript`, and `/feed/<secret>/podcast.xml` omit all topic/angle/focus/source markers.
5. **Resolved (was Nit) — Read-modify-write of `sources.json` outside `episode_lock`**
   - **Fix:** `src/pdf_podcast/episode_create.py:188-194, 204-213` reads, validates, mutates, and saves `sources.json` alongside `topics=None` inside `episode_lock`; concurrent regression test in `tests/test_topics_routes.py:373-393` (`test_two_sources_ticked_at_once_are_both_saved`).
   - **Verified:** Passed in `check.sh`.
6. **Resolved (was Nit) — Desktop chip `:hover` style and mouseover hint preview**
   - **Fix:** `src/pdf_podcast/static/topics.css:7` (`.topic:hover:not(:disabled) { background: var(--tint); }`) and `src/pdf_podcast/static/topics.js:61` (`onmouseenter: () => explain(item)`), regression test in `e2e/topics.spec.mjs:272-283`.
   - **Verified:** Passed in `check.sh` (`check-tokens.mjs` clean) and re-walked on desktop in light and dark modes (`sheet-rewalk-desktop.png`).
7. **Resolved (was Nit) — Branch base predated `004-shorter-passwords` on `master`**
   - **Fix:** Rebased `feat/005-focus-topics` cleanly onto `master` (`3627844`); verified `git merge-base master HEAD == 3627844` and `git diff master..HEAD` on `index.html`, `README.md`, and `test_auth_routes.py` preserves all 004 8-character password changes.

### Verified clean (Lens A checklist)

- **Locking & finish-time guard:** `PUT /topics` checks `is_busy`, validates `source_key`, mutates `choice`, and writes `meta.json` inside `episode_lock`; `_run_topics` checks `source_key` and saves `topics` inside `episode_lock`; `_add_source` and `_update_sources` read, validate, and write `sources.json` alongside `topics=None` inside `episode_lock`.
- **Cancel/Stop:** `_run_topics` makes exactly one `complete()` call (never `_complete_json_retry`), checks `_raise_if_cancelled` before and immediately after `complete()`, restores `_resting_status` (`ready`/`script_ready`/`done`) with `work=""` and nothing saved, and `advance()` does not fire a `"Found N topics."` toast on Stop.
- **Member error visibility & limits:** All model/parse/clean exceptions in `_run_topics` are logged with `traceback.print_exc()` and re-raised as exact `ProviderError(TOPICS_FAILED)`, so `errors.is_public` is `True` and members see the spec message while `status` restores `_resting_status`. `POST /topics` acquires the heavy slot, takes 1 `rewrites` count, and releases both on error or finish.
- **Prompt byte-identity:** `tests/golden/prompts_005.json` was captured before any prompt edits and never altered; `tests/test_prompt_golden.py` passes unchanged, confirming byte-identical card (including chunked long-source), script, and section prompts with empty/neutral steer.
- **Auth, tenant isolation & HTML escaping:** Both `POST /api/episodes/<id>/topics` and `PUT /api/episodes/<id>/topics` sit behind `GateMixin` and `_is_theirs` (404 on foreign episodes), are listed in `test_auth_routes.py` and `test_isolation_routes.py`, public share/feed routes never carry topics (`PublicPagesTests`), and all topic labels, `about` lines, source titles, and angles are rendered via `h()` text nodes / `textContent` (never `innerHTML`).

## Visual & UX critique (10-point Craft Scorecard)

Graded from `sheet-phone.png`, `sheet-desktop.png`, `sheet-rewalk-phone.png` (360×800 light & dark), and `sheet-rewalk-desktop.png` (1280×800 light & dark) against `docs/sdd/design-craft.md`, `docs/sdd/ui-rules.md`, and sibling Readcast screens (`docs/images/sources-desktop.png`).

Only the rows that block (2, 5, 6, 7, 8, 10) can be Fail. Taste rows (1, 3, 4, 9) are Pass or Polish unless the owner says otherwise.

| # | Criterion | Grade (Pass / Polish / Fail) | Notes |
|---|---|---|---|
| 1 | First-impression calm & clarity | Pass | Focus row with quiet **Suggest topics** button stays unobtrusive until asked; chips and angles sit cleanly inside the Sources panel without competing with **Write the script**. |
| 2 | Token & colour discipline | Pass | Zero raw colours, radii, or font sizes in `topics.css` (`check-tokens.mjs` clean). Pine `--host` + `--tint` for **More** and muted dashed `--soft` + strikethrough for **Leave out** carry meaning without relying on colour alone. |
| 3 | Optical typography & alignment | Pass | Clean hierarchy between Focus label, chips, hint line, and angles; `overflow-wrap: anywhere` handles long labels cleanly. Fixed `1ch` mark slot prevents chip-label jitter when toggling. |
| 4 | Spacing rhythm & density | Pass | Clean 8 px/12 px rhythm across chips, hint line, and angle buttons; clean outer padding inside `.panel` at both 360 px and 1280 px. |
| 5 | Touch & ergonomic craft | Pass | All chips, angles, and **Suggest topics** measure ≥44 px high (min 117×44 px on 360 px phone), wrap cleanly with 8 px gaps, and produce 0 px horizontal overflow at 360×800 and 800×360. |
| 6 | Tactile feel & zero layout shift | Pass | `min-height: 3em` on `.topic-hint` prevents layout shift when switching chips; crisp 3 px `:focus-visible` pine ring and `--tint` `:hover` + mouseover hint preview in light and dark. |
| 7 | Light & dark parity | Pass | Both light and dark modes look intentionally designed on phone and desktop with clear state separation (`+`, `−`, strikethrough, border style, fill tint) and strong contrast. |
| 8 | Empty, loading & error states | Pass | `suggestTopics()` scrolls to top (`scrollY=0`), bringing the loading banner (**Finding topics** + **Stop**) and error banner (`Couldn't find topics in these sources. Try again, or type a focus.`) cleanly into viewport on 360×800 phone and 1280×800 desktop in light and dark modes (`sheet-rewalk-phone.png`, `sheet-rewalk-desktop.png`). |
| 9 | Cross-screen consistency | Pass | Reuses `.panel`, `.quiet`, `.banner`, `.toast`, and Readcast tokens seamlessly; matches `docs/images/sources-desktop.png`. |
| 10 | Timeless / anti-slop check | Pass | Restrained neutral palette, zero banned tells, zero raw browser defaults. |

## For the owner to try

1. **Phone:** Open an episode with two sources, scroll to Focus, tap **Suggest topics** — confirm **Finding topics** and **Stop** scroll into view immediately, then wait for 3–10 chips and angles to appear.
2. **Phone:** Tap a chip once (**More** with `+`), twice (**Leave out** with `−` and strikethrough), and a third time (neutral); check the hint line below updates with the topic's description and source name, and flip sideways to confirm no sideways scroll.
3. **Phone:** Tap an angle to put it into Focus, tap a second angle to add it on a new line, then tap **Write the script** with one topic set to **Leave out** and confirm the Notes list omits that topic.
4. **Desktop:** Hover over chips to preview what each covers in the hint line without changing state; use `Tab`, `Enter`, and `Space` across chips and angles, verify clear focus rings in light and dark mode, and untick a source to confirm topics clear immediately.
5. **Desktop or phone:** Press **Suggest again**, then press **Stop** mid-flight — confirm earlier topics remain untouched and no `"Found N topics."` toast appears.

## Not verified / follow-ups

- **Grok CLI real structured output:** Not called (per instructions: do not use Grok models). Unwrapping of non-script `structured_output` / `structuredOutput` dicts is covered only by unit tests in `tests/test_topics.py` (`GrokStructuredOutputTests`).
- **Physical phone / mobile Safari & VoiceOver:** Device checks used Playwright Chromium touch emulation (360×800 and 800×360) plus Playwright WebKit in `check.sh` (`desktop-safari` and `phone` iPhone 13), not a physical iOS/Android handset or screen reader.
- **Real Kokoro audio render after a topic-steered write:** Only one real OpenCode Go script write (Brief, 2 min) was run; audio synthesis (`Record it straight away`) was not run with real Kokoro.
- **Real-model member limits & multi-chunk long sources:** Member rewrite-limit enforcement (`429`), heavy-slot blocking, member error sanitization, and chunked long-source note steering were verified by automated tests with faked `complete` (`tests/test_topics_routes.py`, `tests/test_topics.py`), not live model calls.
- **Follow-up (pre-existing flake, outside 005):** `tests/test_account_routes.py::SignInTests::test_a_burst_of_parallel_guesses_cannot_get_past_five_hashes` passed in this full `check.sh` run on `a9c5292`, but failed once in 1 of 3 standalone builder reruns. It tests auth sign-in rate limiting and is untouched by 005; track separately as a middle-lane flake fix if it recurs.

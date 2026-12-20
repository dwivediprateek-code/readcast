# 005 Focus topics (suggested on demand): validation

Validated on: 2026-12-20 — **Not yet** (1 Blocker, 3 Should fix, 3 Nits)
Commit: `efaa4d1`

## Automated

| Criterion | Test | Result |
|---|---|---|
| AC-005.1 | `tests/test_topics.py` (`SkimTests`, `CleanTests`, `GrokStructuredOutputTests`), `tests/test_topics_routes.py` (`SuggestTests`, `MemberLimitTests`, `NothingAutomaticTests`), `tests/test_auth_routes.py`, `tests/test_isolation_routes.py`, `e2e/topics.spec.mjs` | Pass in full check (desktop, desktop-safari, phone) |
| AC-005.2 | `tests/test_topics_routes.py` (`ChoiceTests`), `e2e/topics.spec.mjs` (tap cycle, Tab+Enter/Space, reload persistence, 500 revert, 44×44 hitboxes, 360 px no horizontal scroll, disabled while busy) | Pass in full check (desktop, desktop-safari, phone) |
| AC-005.3 | `tests/test_prompt_golden.py` (`GoldenPromptTests` against `tests/golden/prompts_005.json`), `tests/test_topics.py` (`KeyAndSteerTests`, `SteerPromptTests`), `tests/test_topics_routes.py` (`WritingTests`) | Pass in full check |
| AC-005.4 | `e2e/topics.spec.mjs` (angle into empty Focus, newline append, saved to server, 500-char limit toast, disabled while busy) | Pass in full check (desktop, desktop-safari, phone) |
| AC-005.5 | `tests/test_topics.py` (`CleanTests.test_text_stays_text`, `KeyAndSteerTests`), `tests/test_topics_routes.py` (`TruthTests`, `NothingAutomaticTests`), `e2e/topics.spec.mjs` (markup as plain text, untick clears topics). **Gap:** no automated route test checks share page or RSS feed responses (listed in `plan.md` Test strategy; verified manually below). | Pass in full check (test gap logged as Should fix #4) |

Output of `bash scripts/check.sh` on commit `efaa4d1` (clean tree, 4m34s):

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

Walked on Playwright Chromium against a real temporary Readcast server (`PDF_PODCAST_HOME` and `READCAST_AUTH_DIR` in `/tmp`, free port, stopped after the run) with one test `owner` account and two short text sources ("Solar Battery Report" and "Utility Pricing Memo"). Phone used touch (`tap`) at 360×800 upright and 800×360 sideways; desktop used keyboard and mouse at 1280×800; both checked in light and dark modes. Real OpenCode Go (`opencode-go/glm-5.3-flash`) was called for Suggest topics (once on phone, once on desktop) and once for Write the script (Brief, 2 min). Contact sheets (`sheet-phone.png`, `sheet-desktop.png`) were generated with `node scripts/contact-sheet.mjs` and inspected once each.

| Criterion | Device and input | Steps | Evidence | Result |
|---|---|---|---|---|
| AC-005.1 | Phone, touch | Opened new episode with 2 text sources at 360×800; verified Suggest topics enabled (and disabled with tooltip `Tick a source with text first.` on a no-text source). Tapped **Suggest topics** (real `opencode-go/glm-5.3-flash` call): banner rendered in DOM (`Finding topics / Skimming your sources. / Stop`), 5 grounded topics (max label 30 chars ≤40, max about 95 chars ≤140) and 3 angles returned, toast `"Found 5 topics."`, button became **Suggest again**. Tested **Suggest again** → **Stop** and simulated failure banner. | `walk.log`, `sheet-phone.png` (`phone-01`..`phone-03`, `phone-07`, `phone-08`) | **Fail** — Blocker #1: tapping Suggest keeps `scrollY` at Focus so `#banner` (loading + **Stop**) and error banner are completely off-screen on phone. Also Should fix #2: Stop on Suggest again shows false toast `"Found 5 topics."`. |
| AC-005.1 | Desktop, keyboard and mouse | Focused **Suggest topics** and pressed `Enter` (real `opencode-go/glm-5.3-flash` call): top banner (`Finding topics / Skimming your sources. / Stop`) visible at `scrollY=0`, 5 grounded topics and 3 angles returned, button changed to **Suggest again**. Tested error banner while scrolled down near Focus. | `walk.log`, `sheet-desktop.png` (`desk-01`..`desk-03`, `desk-06`, `desk-07`) | **Fail** (minor) — works at `scrollY=0`, but when scrolled down to Focus, loading and error banners sit off-screen (Blocker #1); Stop on Suggest again triggers false `"Found N topics."` toast (Should fix #2). |
| AC-005.2 | Phone, touch | Tapped chip `Battery chemistry cost shift`: cycled neutral → More (`+`, `aria-label="..., more"`) → Leave out (`−`, `line-through`, `aria-label="..., leave out"`) → neutral. Hint line showed about text + `From: Solar Battery Report.`. Measured all chips, angles and Suggest button at 360 px: min hitbox 117×44 px, 0 horizontal scroll upright (360×800) and sideways (800×360). Reloaded page and verified choices persisted. | `walk.log`, `sheet-phone.png` (`phone-04`, `phone-05`, `phone-06`) | Pass (client race on rapid tap / immediate Write logged as Should fix #3) |
| AC-005.2 | Desktop, keyboard and mouse | Focused first chip with keyboard: hint line updated on focus; `Enter` → More; `Tab` moved focus with visible 3 px pine ring to second chip; `Space` ×2 → Leave out. Opened a second browser context signed in as `owner`: identical choices synced from server. | `walk.log`, `sheet-desktop.png` (`desk-04`, `desk-05`) | Pass (client race logged as Should fix #3; hover feedback & mouseover hint logged as Nit #6) |
| AC-005.4 | Phone, touch | Tapped angle 1 into empty Focus (filled + saved), tapped angle 2 (appended on new line + saved to server). Filled Focus to 495 chars and tapped angle 1: Focus stayed 495 chars and toast showed `"Focus is full. Shorten it first."`. | `walk.log`, `e2e/topics.spec.mjs` (phone) | Pass |
| AC-005.4 | Desktop, keyboard and mouse | Focused angle 1 with keyboard and pressed `Enter`: inserted into Focus and saved. Full-focus toast and busy-disabled state covered in `e2e/topics.spec.mjs` (desktop + desktop-safari). | `walk.log`, `e2e/topics.spec.mjs` | Pass |
| AC-005.5 | Phone, touch | Unticked Source 2 via tap: all 5 chips and 3 angles disappeared immediately and button reverted to **Suggest topics**. | `walk.log`, `e2e/topics.spec.mjs` (phone) | Pass |
| AC-005.5 | Desktop, keyboard and mouse | Unticked Source 2 via click: chips cleared immediately. Opened episode seeded with `<b>Bold</b>`, `<script>window.__xss=1</script>`, and `<img src=x> Angle?`: zero injected DOM nodes, `window.__xss` false, literal markup text displayed. | `walk.log`, `e2e/topics.spec.mjs` | Pass |
| AC-005.3 | Phone, touch (write after choosing; check the notes) | Set `Battery chemistry cost shift` to **More** and `EU battery recycling mandates` to **Leave out**, cleared Focus, picked Brief (2 min), tapped **Write the script** (1 real `opencode-go/glm-5.3-flash` write). Completed cleanly (`script_ready`, 306 words, title `"Why Cheap Battery Chemistry Is Reshaping the Grid"`). Inspected saved notes (`cards`) and script: **zero** claims or mentions of EU recycling, cobalt/lithium recovery, 2027 mandates, or disassembly plants; **Battery chemistry** led the notes (2 claims) and opened the script. | `walk.log` lines 86–140 | Pass |
| AC-005.3 | Desktop, keyboard and mouse (write after choosing; check the notes) | Opened the same episode on desktop Sources tab (`desk-01`, `desk-04`) and Script tab: verified Notes display matches the steered cards (EU recycling absent, LFP/sodium-ion chemistry prominent) and script matches notes. Rewrite-section steer verified in `tests/test_topics_routes.py`. | `walk.log`, `sheet-desktop.png` (`desk-01`, `desk-04`), `tests/test_topics_routes.py` | Pass |

## Still works

| Feature | Check | Result |
|---|---|---|
| Shelf & episode creation | Created episode from pasted text, added second source, opened shelf on phone & desktop | Pass |
| Script editor | Opened Script tab on generated and recorded episodes, verified turns and title edit | Pass |
| Listen view & Share link (003) | Opened Listen tab on seeded recorded episode that also had `topics` saved in `meta.json`; created `/s/<token>` share link; confirmed `/s/<token>` HTML and `/s/<token>/transcript` contain zero topic/angle tokens | Pass |
| Private RSS feed (001/002) | Fetched `/feed/<secret>/podcast.xml` for account with topics saved in `meta.json`; confirmed XML contains zero topic/angle tokens | Pass |
| Sign-in, accounts, limits, isolation (001/002/004) | Full `bash scripts/check.sh` (`tests/test_auth_routes.py`, `tests/test_isolation_routes.py`, `e2e/signin.spec.mjs`, `e2e/account.spec.mjs`, `e2e/members.spec.mjs`, `e2e/listen.spec.mjs`, `e2e/share-*.spec.mjs`) | Pass |

## Independent review

Both lenses were run directly on Gemini Neon (read-only on product code; `Gear: personal-mvp`). Started from `bash scripts/review-packet.sh` (6 commits, 29 files changed against `master`).

### Findings

1. **Blocker — Phone loading banner, Stop button, and error banner are off-screen when pressing Suggest topics**
   - **File:** `src/pdf_podcast/static/topics.js:15-19` (`suggestTopics`) and `src/pdf_podcast/static/app.js:310-328` (`advance`)
   - **Detail:** `suggestTopics` saves `const y = scrollY` and restores `scrollTo(0, y)` after `drawEpisode()`, unlike `started()` (`app.js:670`) which scrolls to `(0, 0)`. On a 360 px phone, Focus and **Suggest topics** are ~650 px down the page while `#banner` is at the top (`y = 0`). Pressing **Suggest topics** dims controls in place with no visible loading message and no visible **Stop** button (`phone-03-light-loading.png`). When the job fails, `#banner .banner.bad` also renders above the viewport (`phone-07-light-error.png`, `phone-08-dark-error.png`, `desk-06-light-error.png`, `desk-07-dark-error.png`), leaving the person with no visible error.
   - **Repro:** Open an episode with 2 sources at 360×800, scroll to Focus, tap **Suggest topics**. `#banner` (and **Stop**) is above the viewport; if the job fails, the error banner is also above the viewport.

2. **Should fix — False `"Found N topics."` toast when Stop cancels **Suggest again****
   - **File:** `src/pdf_podcast/static/app.js:321-322`
   - **Detail:** `else if (before.work === "topics" && data.topics && !data.error)` fires whenever `data.topics` is truthy and `data.error` is empty. When an episode already has topics and the user presses **Suggest again** then **Stop**, `_run_topics` leaves the earlier topics untouched and sets `message: "Stopped. No topics were saved."`, `error: ""`, `work: ""`. On poll completion `advance()` shows `"Found 5 topics."` even though Stop cancelled the job and nothing was saved.
   - **Repro:** Suggest topics on an episode (e.g. 5 topics). Press **Suggest again**, then press **Stop** before it finishes. When polling finishes, `#toast` shows `"Found 5 topics."` (confirmed in `walk.log`: `STOP-ON-SUGGEST-AGAIN TOAST CHECK: hidden=false, text="Found 5 topics."`).

3. **Should fix — Client-side races on topic chip saves (`choose` vs immediate Write, and rapid double-tap error recovery)**
   - **File:** `src/pdf_podcast/static/topics.js:33, 44-59` and `src/pdf_podcast/static/app.js:648-655, 823-833`
   - **Detail:** (a) `sending` in `topicsField` is a local closure promise not awaited by `flush()`. Tapping a chip (e.g. **Leave out**) and immediately pressing **Write the script** can send `POST /script` before `PUT /topics` lands on the server, causing the write to use stale server choices and `PUT /topics` to fail with `409 This episode is working. Wait for it to finish.`. (b) On two rapid taps of one chip (`""` → `"more"` → `"out"`), if the 1st `PUT` fails and the 2nd `PUT` succeeds, the 1st `catch` resets `item.choice` to `""` and paints neutral, while the 2nd `PUT` updates `saved.set(item.id, "out")` without updating `item.choice` or repainting — leaving UI neutral while the server holds `"out"`.
   - **Repro:** (a) Delay `PUT /api/episodes/<id>/topics` by 300 ms, tap a chip, immediately click **Write the script** → `POST /script` wins and `PUT /topics` returns 409. (b) Tap a chip twice rapidly with the 1st `PUT` returning 500 and the 2nd returning 200 → UI shows neutral, `GET /api/episodes/<id>` shows `"out"`.

4. **Should fix — Missing automated test for share page and RSS feed unchanged (plan test-strategy gap)**
   - **File:** `tests/test_topics_routes.py`
   - **Detail:** `plan.md` Test strategy (AC-005.5) calls for a route test verifying share page and feed responses are unchanged when an episode has topics. `tests/test_topics_routes.py` does not test `/s/<token>` or `/feed/<secret>/podcast.xml`. (Verified manually in this walk; neither leaks topics or angles.)
   - **Repro:** Search `tests/test_topics_routes.py` for `share` or `feed` — 0 matches.

5. **Nit — Read-modify-write of `sources.json` outside `episode_lock` in `_add_source` and `_update_sources`**
   - **File:** `src/pdf_podcast/episode_create.py:157-193, 202-211`
   - **Detail:** `ensure_sources(episode_id)` runs before entering `with episode_lock(episode_id):`. This still keeps `save_sources` + `topics=None` atomic relative to `_run_topics`, so topics stay consistent, but concurrent source toggles/adds can overwrite each other's `sources.json`. Reading and mutating `sources` inside `episode_lock` (after slow ingest in `_add_source`) closes the window cleanly.

6. **Nit — Desktop chip affordances: no `:hover` style on `.topic` and no mouseover preview of the hint line**
   - **File:** `src/pdf_podcast/static/topics.css:6` and `src/pdf_podcast/static/topics.js:61`
   - **Detail:** `.angle` has `.angle:hover:not(:disabled) { background: var(--tint); }`, while `.topic` has no hover rule. Also `explain(item)` runs only on `focus` and `click`, so a desktop mouse user cannot preview what a topic covers before clicking it (which changes its state to **More**). Adding `.topic:hover:not(:disabled)` and `onmouseenter: () => explain(item)` improves desktop craft without affecting phone touch.

7. **Nit — Branch base predates `004-shorter-passwords` on `master`**
   - **File:** `src/pdf_podcast/static/index.html`, `README.md`, `tests/test_auth_routes.py` (merge-base `e7af161`, while `master` is `3627844`)
   - **Detail:** No conflict with 005 code itself, just note when rebasing/merging that `master` already updated the password minimum to 8 characters in those three files.

### Verified clean (Lens A checklist)

- **Locking & finish-time guard:** `PUT /topics` checks `is_busy`, validates `source_key`, mutates `choice`, and writes `meta.json` inside `episode_lock`; `_run_topics` checks `source_key` and saves `topics` inside `episode_lock`; source add/tick/untick write `sources.json` and `topics=None` inside `episode_lock`.
- **Cancel/Stop:** `_run_topics` makes exactly one `complete()` call (never `_complete_json_retry`), checks `_raise_if_cancelled` before and immediately after `complete()`, and restores `_resting_status` (`ready`/`script_ready`/`done`) with `work=""` and nothing saved.
- **Member error visibility & limits:** All model/parse/clean exceptions in `_run_topics` are logged with `traceback.print_exc()` and re-raised as exact `ProviderError(TOPICS_FAILED)`, so `errors.is_public` is `True` and members see the spec message instead of the generic fallback, while `status` restores `_resting_status` (never leaving `status: "error"` on a recorded episode). `POST /topics` acquires the heavy slot, takes 1 `rewrites` count, and releases both on error or finish.
- **Prompt byte-identity:** `tests/golden/prompts_005.json` was captured in commit `a8eb059` before any prompt edits and never altered; `tests/test_prompt_golden.py` passes unchanged, confirming byte-identical card (including chunked long-source), script, and section prompts with empty/neutral steer.
- **Auth, tenant isolation & HTML escaping:** Both `POST /api/episodes/<id>/topics` and `PUT /api/episodes/<id>/topics` sit behind `GateMixin` and `_is_theirs` (404 on foreign episodes), are listed in `test_auth_routes.py` and `test_isolation_routes.py`, and all topic labels, `about` lines, source titles, and angles are rendered via `h()` text nodes / `textContent` (never `innerHTML`).

## Visual & UX critique (10-point Craft Scorecard)

Graded from `sheet-phone.png` (360×800 upright + 800×360 landscape, light & dark) and `sheet-desktop.png` (1280×800, light & dark) against `docs/sdd/design-craft.md`, `docs/sdd/ui-rules.md`, and sibling Readcast screens (`docs/images/sources-desktop.png`; `specs/product/screens.md` is not in this repo).

Only the rows that block (2, 5, 6, 7, 8, 10) can be Fail. Taste rows (1, 3, 4, 9) are Pass or Polish unless the owner says otherwise.

| # | Criterion | Grade (Pass / Polish / Fail) | Notes |
|---|---|---|---|
| 1 | First-impression calm & clarity | Pass | Focus row with quiet **Suggest topics** button stays unobtrusive until asked; chips and angles sit cleanly inside the Sources panel without competing with **Write the script**. |
| 2 | Token & colour discipline | Pass | Zero raw colours, radii, or font sizes in `topics.css` (`check-tokens.mjs` clean). Pine `--host` + `--tint` for **More** and muted dashed `--soft` + strikethrough for **Leave out** carry meaning without relying on colour alone. |
| 3 | Optical typography & alignment | Pass | Clean hierarchy between Focus label, chips, hint line, and angles; `overflow-wrap: anywhere` handles long labels cleanly. Fixed `1ch` mark slot prevents chip-label jitter when toggling. |
| 4 | Spacing rhythm & density | Pass | Clean 8 px/12 px rhythm across chips, hint line, and angle buttons; clean outer padding inside `.panel` at both 360 px and 1280 px. |
| 5 | Touch & ergonomic craft | Pass | All chips, angles, and **Suggest topics** measure ≥44 px high (min 117×44 px on 360 px phone), wrap cleanly with 8 px gaps, and produce 0 px horizontal overflow at 360×800 and 800×360. |
| 6 | Tactile feel & zero layout shift | Pass | `min-height: 3em` on `.topic-hint` prevents layout shift when switching chips; crisp 3 px `:focus-visible` pine ring in light and dark. (Minor polish: `.topic` lacks a `:hover` style on desktop — Nit #6.) |
| 7 | Light & dark parity | Pass | Both light and dark modes look intentionally designed on phone and desktop with clear state separation (`+`, `−`, strikethrough, border style, fill tint) and strong contrast. |
| 8 | Empty, loading & error states | **Fail** | **Blocker #1:** Because `suggestTopics()` preserves `scrollY`, tapping **Suggest topics** on a phone leaves the loading banner, **Stop** button, and failure error banner scrolled completely off-screen (`phone-03-light-loading.png`, `phone-07-light-error.png`, `phone-08-dark-error.png`). Also `desk-06`/`desk-07` when scrolled down. |
| 9 | Cross-screen consistency | Pass | Reuses `.panel`, `.quiet`, `.banner`, `.toast`, and Readcast tokens seamlessly; matches `docs/images/sources-desktop.png`. |
| 10 | Timeless / anti-slop check | Pass | Restrained neutral palette, zero banned tells, zero raw browser defaults. |

## For the owner to try

Not ready for preview/merge yet — route Blocker #1 and Should-fix items #2–#4 to the builder first, then re-validate and start the preview link. Once re-validated, try:

1. **Phone:** Open an episode with two sources, scroll to Focus, tap **Suggest topics** — confirm **Finding topics** and **Stop** are immediately visible, then wait for 3–10 chips and angles to appear.
2. **Phone:** Tap a chip once (**More** with `+`), twice (**Leave out** with `−` and strikethrough), and a third time (neutral); check the hint line below updates with the topic's description and source name, and flip sideways to confirm no sideways scroll.
3. **Phone:** Tap an angle to put it into Focus, tap a second angle to add it on a new line, then tap **Write the script** with one topic set to **Leave out** and confirm the Notes list omits that topic.
4. **Desktop:** Use `Tab`, `Enter`, and `Space` to move across chips and angles, verify clear focus rings in light and dark mode, and untick a source to confirm topics clear immediately.
5. **Desktop or phone:** Press **Suggest again**, then press **Stop** mid-flight — confirm earlier topics remain untouched and no `"Found N topics."` toast appears.

## Not verified

- **Grok CLI real structured output:** Not called (per instructions: do not use Grok models). Unwrapping of non-script `structured_output` / `structuredOutput` dicts is covered only by unit tests in `tests/test_topics.py` (`GrokStructuredOutputTests`).
- **Physical phone / mobile Safari & VoiceOver:** Device checks used Playwright Chromium touch emulation (360×800 and 800×360) plus Playwright WebKit in `check.sh` (`desktop-safari` and `phone` iPhone 13), not a physical iOS/Android handset or screen reader.
- **Real Kokoro audio render after a topic-steered write:** Only one real OpenCode Go script write (Brief, 2 min) was run; audio synthesis (`Record it straight away`) was not run with real Kokoro.
- **Real-model member limits & multi-chunk long sources:** Member rewrite-limit enforcement (`429`), heavy-slot blocking, member error sanitization, and chunked long-source note steering were verified by automated tests with faked `complete` (`tests/test_topics_routes.py`, `tests/test_topics.py`), not live model calls.

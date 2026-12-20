# 003 Share one episode by link: validation

Validated on: 2026-12-20
Commit: 18b05df (and the validation/records commits on `feat/003-share-episode`)

## Automated

| Criterion | Test | Result |
|---|---|---|
| AC-003.1 | `tests/test_share_routes.py`, `tests/test_shares.py`, `tests/test_auth_routes.py`, `tests/test_isolation_routes.py`, `e2e/share-dialog.spec.mjs` | Pass in full check (desktop, desktop-safari, phone) |
| AC-003.2 | `tests/test_share_routes.py`, `tests/test_share_isolation.py`, `tests/test_share_hardening.py`, `e2e/share-page.spec.mjs` | Pass in full check (desktop, desktop-safari, phone) |
| AC-003.3 | `tests/test_share_routes.py`, `tests/test_shares.py`, `tests/test_share_isolation.py`, `e2e/share-dialog.spec.mjs`, `e2e/share-page.spec.mjs` | Pass in full check (desktop, desktop-safari, phone) |
| AC-003.4 | `tests/test_takes.py`, `tests/test_share_routes.py`, `e2e/share-page.spec.mjs`, plus real `serve` startup pass verification (`settle_all`, `backfill`, stray cleanup) | Pass in full check + real `serve` startup check |
| AC-003.5 | `tests/test_cli_accounts.py`, `tests/test_migrate.py`, `e2e/share-dialog.spec.mjs` | Pass in full check (desktop, desktop-safari, phone) |
| Listen view unchanged | `e2e/listen.spec.mjs`, `tests/test_recorded.py` | Pass in full check (desktop, desktop-safari, phone) |

Output of `bash scripts/check.sh` on commit `18b05df` (after validation fixes; desktop Chrome, desktop Safari, and phone iPhone 13):

```text
spec-gate: ok (003-share-episode is Implementing)
specs: ok (18 criteria in 3 features)
  ok    python syntax
  ok    secrets
  ok    look tokens
  ok    file size
  ok    unit tests
  ok    browser tests
check: ok
```

## Device checks

Walked on Playwright across desktop (1280×800), desktop Safari, and phone (390×844 upright, 844×390 sideways, and 320×640 narrow stress-test), in light and dark modes. Phone used touch (`tap`), desktop used keyboard and mouse. Contact sheets (`sheet-desktop.png`, `sheet-phone.png`, and after-fix `sheet-fixes.png`) reviewed once per device size.

| Criterion | Device and input | Steps | Evidence | Result |
|---|---|---|---|---|
| AC-003.1 | Phone, touch | Open unrecorded episode (no Share); open recorded episode on all tabs; tap Share → verify message & Create link → Close without creating (not shared) → reopen & Create link → verify private-network note, Share… + Copy on touch, same link on reopen; test closing mid-confirm and reopening; check 390px & 320px fit | `e2e/share-dialog.spec.mjs` (phone); `sheet-phone.png`, `sheet-fixes.png` | Pass (after fixes #1 & #3) |
| AC-003.1 | Desktop, keyboard and mouse | Tab/Enter to Share → Create link → Copy only (including desktop Safari) → Copy clipboard fallback → Escape returns focus to Share; Share works while episode status is rendering | `e2e/share-dialog.spec.mjs` (desktop, desktop-safari); `sheet-desktop.png` | Pass (after fix #1) |
| AC-003.2 | Phone, touch (upright and sideways) | Open `/s/<token>` with no session at 390×844, 844×390, and 320×640; verify cover, title, summary, length, player, chapters, speed, highlight picker, transcript with Ada/Ben names, "Made with Readcast" (no link), zero Readcast chrome/download/notes/episode id; tap words & chapters; scroll to sticky `#bar`; check 0 horizontal overflow, light & dark axe | `e2e/share-page.spec.mjs` (phone); `sheet-phone.png`, `sheet-fixes.png` | Pass (after fix #4) |
| AC-003.2 | Desktop, keyboard and mouse | Open `/s/<token>` anonymous and signed-in; verify word click, chapter jump, `Space`/`←`/`→`, isolated `readcast-listen-*` storage (owner storage untouched), sentence-only fallback without `words.json`, top breathing room, sticky `#bar` title hierarchy, light & dark axe | `e2e/share-page.spec.mjs` (desktop, desktop-safari); `sheet-desktop.png`, `sheet-fixes.png` | Pass (after fix #4) |
| AC-003.3 | Phone, touch | Stop sharing with confirm; verify `404` gone page on reload and mid-play stop hides `#bar` and matches `gone.html`; verify new link differs after re-creating | `e2e/share-dialog.spec.mjs`, `e2e/share-page.spec.mjs` (phone); `sheet-fixes.png` | Pass (after fix #2) |
| AC-003.3 | Desktop, keyboard and mouse | Same via keyboard/mouse; verify wrong/malformed/stopped/disabled tokens all return byte-identical `404` gone page | `e2e/share-dialog.spec.mjs`, `e2e/share-page.spec.mjs`, `tests/test_share_isolation.py`; `sheet-desktop.png` | Pass (after fix #2) |
| AC-003.4 | Phone, touch | Mid-play take switch updates title and continues without reload; audio error with same take shows one Try again button without looping | `e2e/share-page.spec.mjs` (phone); `tests/test_takes.py`, `tests/test_share_routes.py`; real `serve` startup pass check (`oldHasTake: true`, `crashedStatus: "done"`, `strayGone: true`, `journalGone: true`) | Pass |
| AC-003.4 | Desktop, keyboard and mouse | Same on desktop and desktop Safari; script edits keep recorded snapshot while title/dek/cover update | `e2e/share-page.spec.mjs` (desktop, desktop-safari); `tests/test_takes.py`, `tests/test_share_routes.py` | Pass |
| AC-003.5 | Phone, touch | Verify **Shared** label on shelf and next to Share button on episode page; Stop sharing clears both; second account sees no label | `e2e/share-dialog.spec.mjs` (phone); `sheet-phone.png`, `sheet-fixes.png` | Pass (after fix #3) |
| AC-003.5 | Desktop, keyboard and mouse | Same on desktop; CLI `list-users` **Shared** column (including disabled accounts), `stop-sharing`, and `migrate --undo` refusal verified in unit tests | `e2e/share-dialog.spec.mjs` (desktop); `tests/test_cli_accounts.py`, `tests/test_migrate.py`; `sheet-desktop.png` | Pass |

## Still works

| Feature | Check | Result |
|---|---|---|
| 001 sign-in | `e2e/signin.spec.mjs`, `tests/test_auth_routes.py` | Pass in full check |
| 002 accounts, feeds, limits | `e2e/account.spec.mjs`, `e2e/members.spec.mjs`, `tests/test_isolation_routes.py`, `tests/test_feed_routes.py` | Pass in full check |
| Listen view and recording | `e2e/listen.spec.mjs`, `tests/test_recorded.py` | Pass in full check |

## Independent review

Both lenses were run directly on Gemini Neon (read-only on product code; Gear is `personal-mvp`, so no second reviewer or separate final verdict). All 5 confirmed findings were bundled in one brief and delegated to the Builder (`claude-sonnet-5-5`, `effort: high`), who fixed all 5 with failing-first tests in commit `18b05df`.

**Lens A — Staff engineer (correctness & security):**

| # | Finding | Resolution (`18b05df`) |
|---|---|---|
| 1 | **Blocking (`sharing.js`):** Closing the Share dialog during the "Stop sharing?" confirmation left `#share-have > .row` permanently `hidden` on reopen, hiding Copy / Share… / Stop sharing until page reload. Also focus went to Copy instead of Share… on touch, and Create/Stop lacked in-flight double-submit guards. | `drawShare` always unhides `.row`; focus goes to Share… when visible; `#share-create` and `#share-sure` disable while in flight. Regression test added in `e2e/share-dialog.spec.mjs`. |
| 2 | **Blocking (`share.js`):** In-page `gone()` did not disconnect `heroWatch` (`IntersectionObserver`), so removing `grand` fired the observer and re-showed the sticky player `#bar` on the "Link not working" view; also omitted `body.gone` styling and `document.title` updates. | `gone()` disconnects `heroWatch`, adds `body.gone`, sets `document.title = "Link not working"`, and renders directly in `#view`; `show()` clears `body.gone` and updates `document.title`. Regression test added in `e2e/share-page.spec.mjs`. |
| 3 | **Hardening (`media.py`, `share_page.py`, `server.py`):** (a) `ch.isalnum()` in `_send_audio` allowed non-Latin-1 Unicode letters, crashing `Content-Disposition` with `UnicodeEncodeError`; (b) sequential `.replace()` in `_share_page` let a title containing `{{BASE}}` or `{{IMAGE}}` expand into the share token path; (c) `_share_audio` read `load_script` after opening the MP3 handle (potential handle leak) and returned JSON 404 instead of `_Gone` if an episode vanished when no `take` was requested; (d) 15 stray blank lines in `server.py`. | Fixed ASCII check (`ch.isascii() and ch.isalnum()`), single-pass `PLACEHOLDER.sub`, read title before `open_audio` + `_Gone` when `opened is None and wanted is None`, removed blank lines. Failing-first tests added in `tests/test_share_hardening.py`. |

Security checks verified: `/s` gate runs before session check and never sets cookies; every `/s` status (200, 206, 403, 404, 405) sends `Cache-Control: no-store`, `X-Robots-Tag: noindex`, and `Referrer-Policy: no-referrer`; constant-time full-table token lookup + single `by_id` lookup; every path trick, episode ID, stopped, and disabled token returns byte-identical 404; `/s/...` tokens masked in request logs; route-table and cross-account isolation tests pass.

**Lens B — Design director (visual & UX craft):**

Graded across desktop (1280×800) and phone (390×844 upright, 844×390 sideways, 320×640) in light and dark modes against `design-craft.md`, `ui-rules.md`, and sibling Readcast screens (`specs/product/screens.md` is not in this repo). Two blocking defects were found and fixed in `18b05df`:
- **Blocking (Row 5 — Touch & ergonomic craft):** Adding `Shared` + `Share` next to `Delete` in `.ep-top` overflowed phone screens by +39 px at 390 px (clipping `Delete` to `"De"`) and +108 px at 320 px (clipping `Share` to `"S"` and pushing `Delete` off-screen). Fixed in `account.css` at `@media (max-width: 600px)`: tabs keep their full-width underline and `.ep-tools` sits cleanly right-aligned on its own row below with 44 px tap targets (0 px overflow verified at 390 px and 320 px in `sheet-fixes.png` and `e2e/share-dialog.spec.mjs`).
- **Blocking (Row 8 — Error/gone states) & Craft (Rows 4/9):** In-page `gone()` kept `#bar` visible and lacked `gone.html` centering; `/s/<token>` had zero top padding (`heroTop: 0`); sticky `#bar` rendered the episode title in muted secondary ink. All fixed in `share.js` and `share.css`, verified in `sheet-fixes.png`.

## Visual & UX critique (10-point Craft Scorecard)

| # | Criterion | Grade (Pass / Polish / Fail) | Notes |
|---|---|---|---|
| 1 | First-impression calm & clarity | Pass | Listener page opens straight to cover, title, play button and read-along with zero clutter; Share dialog is one sentence and one button |
| 2 | Token & colour discipline | Pass | Zero raw colours, radii, or font sizes in `share.css` and `account.css` (`check-tokens.mjs` clean on new files); pine/rose voice inks match the app |
| 3 | Optical typography & alignment | Pass | Crisp hierarchy; sticky `#bar` title fixed to bold primary ink; tabular numerals on clocks and chapter times |
| 4 | Spacing rhythm & density | Pass | Top breathing room added to `/s/<token>` (`clamp(20px, 4vw, 40px)`); clean two-row split on narrow phones |
| 5 | Touch & ergonomic craft | Pass | Was Fail (phone `.ep-top` overflow); fixed in `18b05df` — 0 px overflow at 390 px and 320 px, Share/Delete ≥44 px on phone. (Pre-existing `.quiet.rate` speed button in the shared Listen bar is 34×40 px, unchanged from existing Listen view.) |
| 6 | Tactile feel & zero layout shift | Pass | Focus management on open/Escape/Stop-confirm, double-submit guards on Share/Stop, cover reserves 232×232 space |
| 7 | Light & dark parity | Pass | Both modes verified on shelf, episode, dialog, listener page, sticky bar, and gone page; axe passes in both |
| 8 | Empty, loading & error states | Pass | Was Fail (in-page `gone()` left `#bar` visible and unstyled); fixed in `18b05df` — matches `gone.html` identically; Try again banner does not loop |
| 9 | Cross-screen consistency | Pass | Share dialog reuses the feed dialog frame; listener page reuses `listen.js` and Readcast tokens seamlessly |
| 10 | Timeless / anti-slop check | Pass | Restrained neutral palette, single font pair, no generic SaaS chrome or raw defaults |

## For the owner to try

Preview (private, on your Tailscale only; throwaway copy with made-up episodes, not your real data): https://prateek-ubuntu.tailbfa444.ts.net:10445

Sign-ins for this preview only: owner `owner` and member `sam` (throwaway passwords sent in the hand-over message, not stored here). One episode is already shared so you can test the listener page straight away in a private/incognito tab.

1. **Phone (private/incognito tab):** Open the shared link from the hand-over message. Tap a word or chapter, flip sideways, and scroll down to see the sticky player bar. Confirm there is no Readcast header, sign-in link, download button, or sideways scroll.
2. **Phone (signed in as `owner`):** Open "Why Cities Feel Calm After Rain" — confirm **Shared**, **Share**, and **Delete** sit cleanly below the tabs with no clipping. Tap **Share** to see **Share…** (on a phone with a share sheet) and **Copy**, plus the private-network note.
3. **Phone or desktop:** Open "Notes on Deep Listening", tap **Share → Create link**, confirm the **Shared** label appears on the episode and on the shelf, then **Stop sharing** and confirm the old link shows "Link not working".
4. **Desktop:** Open "Draft Outline (unrecorded)" and confirm there is no **Share** button. On a shared link in an incognito window, try `Space` and `←`/`→`, change speed/highlight, reload, and confirm your signed-in app settings are untouched.
5. **Desktop:** Sign in as `sam` in another window and confirm `sam` sees no **Shared** labels from `owner`.

## Not verified

- **Real Kokoro render and audible playback:** Tests use silent fixture MP3s (`ffmpeg -f lavfi -i anullsrc`) and mocked `render_episode`. Real TTS synthesis, real audible seeking, and real MP3 decoding in mobile Safari were not exercised here.
- **Public internet link preview & `READCAST_PUBLIC_URL` deploy:** The preview runs on Tailscale (`https://prateek-ubuntu.tailbfa444.ts.net:10445`, which is private), so external chat-app Open Graph preview scraping and the live `readout.service` deploy (setting `Environment=READCAST_PUBLIC_URL=https://readcast.prateekdwivedi.com`, running start-up `backfill` on real episodes, and testing a share link over mobile data) are intentionally left until after merge with your OK.
- **Real mobile Safari / iOS share sheet:** Automated browser tests ran Chromium desktop, Playwright WebKit (`desktop-safari`), and Playwright Chromium iPhone 13 emulation (`phone`, with stubbed `navigator.share`), not a physical iPhone/Android device.
- **Minor pre-existing note (not a regression):** The shared Listen view's `1×` speed button (`.quiet.rate`) measures 34×40 px on both the app and the share page; left untouched to keep Listen view parity with `master`.

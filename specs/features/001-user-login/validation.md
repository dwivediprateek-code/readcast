# 001 Owner sign-in and private feed: validation

Validated on: 2026-12-19
Commit: fff9e04 (plus the validation records commit that follows)

## Automated

| Criterion | Test | Result |
|---|---|---|
| AC-001.1 | `tests/test_auth_routes.py` (every-route table and guard, HEAD, sign-in page, open routes); `e2e/signin.spec.mjs` (only the form, unset text) | Pass |
| AC-001.2 | `tests/test_auth_routes.py` (cookie, return path, unsafe paths); `e2e/signin.spec.mjs` (tap and Enter, show/hide by touch and Tab, 16 px field, autocomplete) | Pass |
| AC-001.3 | `tests/test_auth.py` (limiter, wording); `tests/test_auth_routes.py` (wrong, locked, odd bodies); `e2e/signin.spec.mjs` (message, cleared and focused, empty, double submit, 1 minute and N minutes) | Pass |
| AC-001.4 | `tests/test_auth_routes.py` (sign-out, same-origin 403, running jobs finish); `e2e/account.spec.mjs` (sign out with an unsaved edit, second tab, background check and voice preview, expiry mid-edit, Play and Download) | Pass |
| AC-001.5 | `tests/test_feed_routes.py` (secret, HEAD, Range, reset, `/podcast.xml` 404); `tests/test_phase35.py`; `e2e/account.spec.mjs` (dialog, Copy by tap and click, selection fallback, Reset with confirm) | Pass |
| AC-001.6 | `tests/test_auth.py` (hash, bounds, generation, CLI); `tests/test_auth_routes.py` (change while running); `e2e/signin.spec.mjs` and `e2e/account.spec.mjs` (open page signed out by the change) | Pass |

Output of `bash scripts/check.sh` on fff9e04:

```text
spec-gate: ok (001-user-login is Implementing)
specs: ok (6 criteria in 1 features)
  ok    python syntax
  ok    secrets
  ok    look tokens
  ok    file size
  ok    unit tests
  ok    browser tests
check: ok
```

## Device checks

Every criterion a person can see gets a row for each device on the Devices line.

| Criterion | Device and input | Steps | Evidence | Result |
|---|---|---|---|---|
| AC-001.1 | Phone, touch | iPhone 13 (WebKit, touch); Open `/?episode=x` with no session | `e2e/signin.spec.mjs` + `test-results/val/sheet-phone.png` (state 1) | Pass (emulated device, not a physical one) |
| AC-001.1 | Desktop, keyboard and mouse | Chrome 1280 wide, keyboard and mouse; Same | `e2e/signin.spec.mjs` + `sheet-desktop.png` (state 1) | Pass (emulated device, not a physical one) |
| AC-001.2 | Phone, touch | Tap Sign in; tap Show; Land on the asked episode | `e2e/signin.spec.mjs` tap path; real tailnet link also answered with the sign-in page over HTTPS | Pass (emulated device, not a physical one) |
| AC-001.2 | Desktop, keyboard and mouse | Enter; Tab to Show, Enter; Same | `e2e/signin.spec.mjs` keyboard path | Pass (emulated device, not a physical one) |
| AC-001.3 | Phone, touch | Wrong password, 5 tries, locked; Message, field cleared and focused, locked text | `sheet-phone.png` states 2 and 3; `e2e/signin.spec.mjs` | Pass (emulated device, not a physical one) |
| AC-001.3 | Desktop, keyboard and mouse | Same by keyboard; Same | `sheet-desktop.png` states 2 and 3 | Pass (emulated device, not a physical one) |
| AC-001.4 | Phone, touch | Sign out with unsaved edit; expire session; Play; Sign-in, no leave prompt, notice, edit kept | `e2e/account.spec.mjs` on WebKit; `sheet-phone.png` state 7 | Pass (emulated device, not a physical one) |
| AC-001.4 | Desktop, keyboard and mouse | Same; Same | `e2e/account.spec.mjs` on Chrome; `sheet-desktop.png` state 7 | Pass (emulated device, not a physical one) |
| AC-001.5 | Phone, touch | Account, Podcast feed, Copy, Reset link; Full link, Copied, confirm, old link 404 | `e2e/account.spec.mjs`; `sheet-phone.png` states 5 and 6 | Pass (emulated device, not a physical one) |
| AC-001.5 | Desktop, keyboard and mouse | Same by click and keyboard; Same | `e2e/account.spec.mjs`; `sheet-desktop.png` states 5 and 6 | Pass (emulated device, not a physical one) |
| AC-001.6 | Phone, touch | Change the password from a terminal with the page open; Next action shows sign-in | `e2e/account.spec.mjs`, `e2e/signin.spec.mjs` | Pass (emulated device, not a physical one) |
| AC-001.6 | Desktop, keyboard and mouse | Same; Same | Same | Pass (emulated device, not a physical one) |

## Still works

Earlier features checked again after this change.

The whole existing unit suite (ingestion, scripts, audio, timing, import API, recorded snapshots) passes through the new gate, and the browser suite opens the shelf, an episode and the script editor after signing in. The `server.py` split into `jobs.py` and `media.py` and the `app.js` split into `core.js` were behaviour-preserving (checked by the unchanged suite plus Neon's read-through). Real recording, script writing with a model and Kokoro were not run.

## Independent review

Model used: Neon (`gemini-4-neon`, Antigravity), both lenses, read-only. Builder and writer of the code: Claude Sonnet 5.5. The fixes below were made by the Claude validate thread (the Builder family), not Neon, and re-checked with the full suite.

| # | Finding | Verdict | What was done |
|---|---|---|---|
| 1 | Leave-page prompt could return on a late save failure while leaving to sign in or out (WebKit) | Confirmed, important | `beforeunload` ignores `dirty` while `leaving`; phone test with a dialog listener fails without the fix |
| 2 | Parallel sign-in burst passes the 5-try limit and allocates scrypt memory per request | Confirmed, important | Try counted before hashing; at most two hashes at once; burst test (14 parallel, exactly 5 `401`) |
| 3 | IPv6 `Host` rejected, `403` on sign-in and wrong feed links | Confirmed, important | Brackets allowed; test with `Host: [::1]:port` |
| 4 | New controls 40 px tall, 4 px gaps | Confirmed, blocks (Row 5) | 44 px and 8 px; browser tests assert it |
| 5 | `X-Forwarded-For` read from first header only | Confirmed, nit | Reads every header, rightmost entry; unit test. `X-Forwarded-Proto` left as is (Cloudflare overwrites it) |
| 6 | Directory creation race, chmod on existing directory | Confirmed, nit | `exist_ok=True`; the chmod on a directory that already exists is left alone on purpose (it may be the owner's own folder) |
| 7 | `PasswordFile` stat outside lock | Confirmed, nit | Moved inside the lock |
| 8 | Voice preview lacks `Cache-Control: private` | Confirmed, nit | Added; no test (needs Kokoro) |
| 9 | `/feed//<secret>` not masked in logs | Confirmed, nit | Mask everything after `/feed/`; log test extended |
| 10 | Playback keys work behind the feed dialog; no backdrop close | Confirmed, nit | Keys suppressed; backdrop closes; no test |

## Visual & UX critique (10-point Craft Scorecard)

Screenshots compared side-by-side against `specs/product/screens.md` and the approved design reference (phone and desktop, light and dark). See `docs/sdd/design-craft.md` and `docs/sdd/ui-rules.md`.

Only the rows that block (2, 5, 6, 7, 8, 10) can be Fail. Taste rows (1, 3, 4, 9) are Pass or Polish unless the owner says otherwise.

| # | Criterion | Grade (Pass / Polish / Fail) | Notes |
|---|---|---|---|
| 1 | First-impression calm & clarity | Pass | Quiet card, no app chrome. |
| 2 | Token & colour discipline | Pass | Token check green; red kept for recording only, errors use ink plus an icon. |
| 3 | Optical typography & alignment | Polish | Two-line locked message wraps under the `!` icon instead of hanging. For the owner. |
| 4 | Spacing rhythm & density | Polish | Podcast feed dialog has a tall empty band under the buttons when no status is showing. For the owner. |
| 5 | Touch & ergonomic craft | Pass | Was Fail (40 px); fixed to 44 px and 8 px gaps. |
| 6 | Tactile feel & zero layout shift | Pass | Note and status space reserved; focus rings in both modes. |
| 7 | Light & dark parity | Pass | Both themes checked on sign-in, menu, dialog. |
| 8 | Empty, loading & error states | Pass | Wrong, locked, expired notice, unset all have plain copy and a non-colour cue. |
| 9 | Cross-screen consistency | Pass | Feed link is no longer auto-selected on open (focus goes to Copy), which matches the calm chrome. |
| 10 | Timeless / anti-slop check | Pass | No banned tell. |

## For the owner to try

Preview (throwaway data and password, not your real ones): https://prateek-ubuntu.tailbfa444.ts.net:10445 . Password for the preview only: `preview password 2026`.

1. Phone: open the link. You should see only the Readcast name, a password field and Sign in. Sign in, then tap Account and choose Sign out.
2. Phone: sign in again, tap Account, Podcast feed, Copy. Paste it into a note and check it starts with the same address.
3. Desktop: open an episode, Script tab, type in a line, then open the same link in a private window: it must ask for the password.
4. Desktop: in Account, Podcast feed, Reset link (confirm). The link in the dialog changes.
5. Either: try a wrong password five times; you should be told to wait 15 minutes.

## Not verified

- No physical phone or live Cloudflare tunnel run: devices were emulated (iPhone 13 WebKit, desktop Chrome). The preview over Tailscale HTTPS did answer with the sign-in page and `401` for the API, which exercises the proxy headers once.
- Phone password-manager save and autofill prompts on a real device.
- Real `readcast set-password` in a terminal (tested with mocked input) and the deploy steps (set password, restart the service, re-subscribe podcast apps).
- Real script writing, recording and Kokoro under a signed-in session; a stubbed job was shown to finish after sign-out.
- The unset-password page and the Reset confirmation panel were checked by browser tests, but are not on the contact sheets.
- `~/.cloudflared/config.yml` pointing at `http://100.86.131.2:8020` was not read.

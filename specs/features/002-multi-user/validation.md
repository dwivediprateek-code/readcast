# 002 Accounts for a few people, each with private episodes: validation

Validated on: 2026-12-19
Commit: see the commit that sets `Status: Validated`

## Automated

| Criterion | Test | Result |
|---|---|---|
| AC-002.1 | `tests/test_accounts.py`, `tests/test_cli_accounts.py`, `tests/test_auth.py` | Pass in the full check |
| AC-002.2 | `tests/test_account_routes.py` (sign-in, same answer and one scrypt for wrong, unknown and disabled), `e2e/signin.spec.mjs` | Pass in the full check |
| AC-002.3 | `tests/test_isolation_routes.py` (every route, both directions), `tests/test_member_errors.py` | Pass in the full check |
| AC-002.4 | `tests/test_feed_routes.py` (`PerAccountFeedTests`), `e2e/account.spec.mjs` (feed dialog) | Pass in the full check |
| AC-002.5 | `tests/test_limits.py`, `e2e/members.spec.mjs` | Pass in the full check |
| AC-002.6 | `tests/test_account_routes.py` (`ChangePasswordTests`), `e2e/account.spec.mjs` | Pass in the full check |
| AC-002.7 | `tests/test_migrate.py` (happy path, optional files, a crash after every step, a failed move, unexpected states, fresh install, undo, the real `serve`) | Pass in the full check |
| Changes AC-001.4 | `e2e/account.spec.mjs` (sign out), `e2e/members.spec.mjs` (shared devices) | Pass in the full check |

Output of `bash scripts/check.sh` (builder's final run, before validation):

```text
spec-gate: ok (002-multi-user is Implementing)
specs: ok (13 criteria in 2 features)
  ok    python syntax
  ok    secrets
  ok    look tokens
  ok    file size
  ok    unit tests
  ok    browser tests
check: ok
```

The browser tests run on the `desktop` and `phone` projects. The device-check rows below, the migration rehearsal on a copy of real data, and the independent review belong to `sdd-validate`; the builder did not fill them.

## Device checks

The app was driven by Playwright on two devices (the `phone` and `desktop` projects, run by `bash scripts/check.sh`), and walked by hand-written scripts that saved screenshots at phone 390x844 upright, phone 844x390 sideways, 320x640, and desktop 1280x800, each in light and dark. Phone means touch only (`tap`); desktop means keyboard and mouse. Evidence is the named spec and the screenshot sheets reviewed once per device size.

| Criterion | Device and input | Steps | Evidence | Result |
|---|---|---|---|---|
| AC-002.2 | Phone, touch | Open as a stranger, fill the username and password, tap Sign in. Try a wrong password, an unknown name, empty fields | `e2e/signin.spec.mjs` (phone); sheet `phone-*-1signin/2wrong` | Pass |
| AC-002.2 | Desktop, keyboard and mouse | Same, with Tab and Enter | `e2e/signin.spec.mjs` (desktop); sheet `desktop-*-1signin/2wrong` | Pass |
| AC-002.3 | Phone, touch | A member signs in and sees only their own shelf. Error banners show only Readcast's own sentences | `e2e/members.spec.mjs`, `e2e/account.spec.mjs`; sheet `phone-*-3shelf/5episode` | Pass (after one bug fix, see Review) |
| AC-002.3 | Desktop, keyboard and mouse | Same | same specs; sheet `desktop-*-3shelf/5episode` | Pass |
| AC-002.4 | Phone, touch | Account, Podcast feed, Copy, Reset link and confirm | `e2e/account.spec.mjs` (phone); screenshot `fix-feed.png` | Pass |
| AC-002.4 | Desktop, keyboard and mouse | Same | `e2e/account.spec.mjs` (desktop) | Pass |
| AC-002.5 | Phone, touch | A member at their limit taps Write a new script and reads one sentence. The menu shows what is left | `e2e/members.spec.mjs` (phone); sheet `phone-*-4menu` | Pass |
| AC-002.5 | Desktop, keyboard and mouse | Same | `e2e/members.spec.mjs` (desktop) | Pass |
| AC-002.6 | Phone, touch | Account, Change password, mismatch caught, wrong current says so, success signs out the other device | `e2e/account.spec.mjs` (phone); `sheet-phone.png` | Pass |
| AC-002.6 | Desktop, keyboard and mouse | The same by keyboard only, Escape returns focus to Account | `e2e/account.spec.mjs` (desktop) | Pass |
| Changes AC-001.4 | Phone, touch | Sign out clears that person's places and draft; the next person sees none of them | `e2e/account.spec.mjs`, `e2e/members.spec.mjs` (phone) | Pass |
| Changes AC-001.4 | Desktop, keyboard and mouse | Same | same specs (desktop) | Pass |

## Migration rehearsal (copy of real data)

Done on 2026-12-19 on a copy (`cp -a`, never links) of the live `episodes/` (11 episodes, 482 files, 1.3 GB) and `~/.config/readcast/` (a `password.json` and a `sessions.json`; there was no `feed.json`, so the upgrade made a new feed secret). Nothing live was written. The copy, which held a password hash, was deleted afterwards. A throwaway preview server uses made-up data and made-up passwords.

| Check | Result |
|---|---|
| sha256 manifest unchanged after migrate | Pass: all 482 files identical, now under `acct-<owner>/`; owner is `owner`; the old files are in `backup-001-<time>/` |
| Feed lists 11 episodes after migrate | Pass: the branch's `serve` on the copy, feed `GET` answered `200` with 11 items; an unauthenticated `/api/episodes` answered `401` |
| `migrate --undo`, then the pre-002 build lists 11 episodes | Pass: 11 episodes back in `episodes/`, manifest identical to the original, `password.json` has the same fields, `sessions.json` is byte-identical; the pre-002 build (`git archive master`) served the same feed with 11 items |

## Still works

Earlier features are covered by the same full run of `bash scripts/check.sh`: the 001 sign-in and sign-out e2e specs (updated for the username field), the private feed and its reset, the import-script path, script and render jobs (mocked), versions, rename and delete. No regression found.

## Independent review

Both lenses ran on Gemini Neon (a different model family from the spec writer and the builder), read-only, because this thread is on a Claude fallback and sign-in and deleting behaviour changed. Gear is `personal-mvp`, so no second reviewer.

**Lens A, correctness and security.** One finding blocked merge and eight were fixes or nits. All were checked against the code, all were real, and all were fixed here with a test (the sign-in race test was checked to fail on the old code).

| # | Finding | What was done |
|---|---|---|
| 1 | Blocks merge: the five-tries limit could be passed by a burst of parallel sign-ins, because the block check and the miss were not one step | `GuessLimiter.attempt` is one atomic step under one lock and sign-in uses it. Tests: a 40-thread unit test with a slow clock, and a 15-request burst that must hash exactly five |
| 2 | A running job could re-create a just-removed account's folder (the check and `mkdir(parents=True)` were two steps) | `ensure_dir` creates one level at a time without `parents`, so the kernel refuses; test added |
| 3 | `except ValueError` came before `except JSONDecodeError`, so bad JSON got the generic text | Order fixed in `_post` and `_put`; test added |
| 4 | `Accounts.update` overwrote an `accounts.json` of the wrong shape | Refuses with "damaged"; test added. `_key` is now reset under the guard |
| 5 | The CLI let account commands run with both `password.json` and `accounts.json` present | Any `password.json` refuses; test added |
| 6 | The hidden username for password managers was emptied by `form.reset()` | `defaultValue` set too; e2e added |
| 7 | `_fail` could show raw text if the account was removed mid-request; Change password did not check `active` | `_fail` uses the request's own scope; `active` checked |
| 8 | A PDF that failed to read stayed in the episode folder and used the member's storage | Removed on failure; test added |
| 9 | Nits: lock fd not closed on exit; `PUT /api/episodes/link` exempt from the ownership check; `remove-user` terminal text; route-table test did not scan `account_api.py` | Text and route-table fixed; the first two left as is (the process exits; `PUT` there answers `400`, not episode data) |

**Found by me while using the app (before the review).** Members saw a red "That did not finish. Something went wrong." banner on every healthy episode, because the generic text replaced an empty error. Fixed in `store_views.py` with a unit test and an e2e check.

**Lens B, visual and UX craft.** Row 5 (touch) was a Fail with three blocking layout bugs, all confirmed and fixed: the Account menu rows were shrink-wrapped (the whole row was not a tap target); `.feed .body > div { display: grid }` overrode the feed dialog's `.row` flex, stacking Copy and Reset link; and the menu could clip past the left edge at 320 px. Fixed in `account.css` (menu rows are a grid, `:not(.row)` scope, menu anchored to the button group, scrolls in short windows); an e2e check now asserts the full-width rows and that the menu stays on screen. Polish items done: tabular numbers and spacing on the usage line, and the Change password status linked from the fields. Polish items left for the owner: the sign-in error card grows about 20 px on a two-line message, and the `!` badge differs between the sign-in page and the dialog.

## Visual & UX critique (10-point Craft Scorecard)

Screenshots compared on phone upright, phone sideways, 320 px and desktop, light and dark. `specs/product/screens.md` is not in this worktree, so the comparison was against `design-craft.md`, `ui-rules.md` and the existing screens.

| # | Criterion | Grade (Pass / Polish / Fail) | Notes |
|---|---|---|---|
| 1 | First-impression calm & clarity | Pass | Sign-in, menu and dialog are uncluttered |
| 2 | Token & colour discipline | Pass | No raw colours, radii or font sizes in the new CSS |
| 3 | Optical typography & alignment | Polish | `!` badge differs between the sign-in page and the dialog |
| 4 | Spacing rhythm & density | Polish | The usage line and the privacy note sit close; spacing added, still dense |
| 5 | Touch & ergonomic craft | Pass | Was Fail; fixed (full-width rows, flex rows restored, menu on screen at 320 px) |
| 6 | Tactile feel & zero layout shift | Polish | The sign-in card grows about 20 px on a two-line error |
| 7 | Light & dark parity | Pass | Both themes checked |
| 8 | Empty, loading & error states | Pass | Plain sentences, username kept, focus moved to the failing field |
| 9 | Cross-screen consistency | Polish | Error badge differs between two new forms |
| 10 | Timeless / anti-slop check | Pass | Nothing generic added |

## For the owner to try

Preview (private, on your Tailscale only; a throwaway copy with made-up data, not your real episodes): https://prateek-ubuntu.tailbfa444.ts.net:10445

Sign-ins for this preview only: owner `owner`, and member `sam`. Their passwords are in the hand-over message, not in this file.

1. Phone: sign in as `sam`. Open Account. You should see your name, what is left today, the privacy note, Podcast feed, Change password and Sign out.
2. Phone: Account, Change password, enter two different new passwords. It should say so before sending.
3. Desktop: sign in as `owner` in one window and `sam` in another. Each should see only their own one episode.
4. Desktop: as `sam`, open the episode and choose Write a new script until the daily limit would stop you. (The limit is 5, so this only shows if you try it six times; skip if short of time.)
5. Desktop: Account, Sign out, then sign in as the other person. No playback place or draft from the first person should appear.

## Not verified

- The deploy to the live service, and what it does with your real data beyond the rehearsal copy. The rehearsal had no `feed.json`, so it did not exercise keeping an existing feed secret on real data (the tests do).
- Real model and speech calls (script writing, recording) were mocked in tests; no live AI script was written in this validation.
- Local YouTube transcription was only tested with mocks, and the "another disk" refusal in the migration has no test.
- Safari and Firefox were not run; the browser tests use Chromium on the phone and desktop projects.
- A small race is left: a job's first write right after `remove-user` can no longer re-create the folder (fixed), but a brand new episode started at the same instant could still leave an empty folder.
- Two polish items (error card height, `!` badge) are for you to decide.

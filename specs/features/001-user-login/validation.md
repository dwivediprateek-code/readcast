# 001 Owner sign-in and private feed: validation

Validated on:
Commit:

## Automated

| Criterion | Test | Result |
|---|---|---|
| AC-001.1 | `tests/test_auth_routes.py` (every-route table and guard, HEAD, sign-in page, open routes); `e2e/signin.spec.mjs` (only the form, unset text) | Pass |
| AC-001.2 | `tests/test_auth_routes.py` (cookie, return path, unsafe paths); `e2e/signin.spec.mjs` (tap and Enter, show/hide by touch and Tab, 16 px field, autocomplete) | Pass |
| AC-001.3 | `tests/test_auth.py` (limiter, wording); `tests/test_auth_routes.py` (wrong, locked, odd bodies); `e2e/signin.spec.mjs` (message, cleared and focused, empty, double submit, 1 minute and N minutes) | Pass |
| AC-001.4 | `tests/test_auth_routes.py` (sign-out, same-origin 403, running jobs finish); `e2e/account.spec.mjs` (sign out with an unsaved edit, second tab, background check and voice preview, expiry mid-edit, Play and Download) | Pass |
| AC-001.5 | `tests/test_feed_routes.py` (secret, HEAD, Range, reset, `/podcast.xml` 404); `tests/test_phase35.py`; `e2e/account.spec.mjs` (dialog, Copy by tap and click, selection fallback, Reset with confirm) | Pass |
| AC-001.6 | `tests/test_auth.py` (hash, bounds, generation, CLI); `tests/test_auth_routes.py` (change while running); `e2e/signin.spec.mjs` and `e2e/account.spec.mjs` (open page signed out by the change) | Pass |

Output of `bash scripts/check.sh` (after task 6, on the build branch; `sdd-validate` re-runs it on the final commit):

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
| AC-001.1 | Phone, touch | | | |
| AC-001.1 | Desktop, keyboard and mouse | | | |
| AC-001.2 | Phone, touch | | | |
| AC-001.2 | Desktop, keyboard and mouse | | | |
| AC-001.3 | Phone, touch | | | |
| AC-001.3 | Desktop, keyboard and mouse | | | |
| AC-001.4 | Phone, touch | | | |
| AC-001.4 | Desktop, keyboard and mouse | | | |
| AC-001.5 | Phone, touch | | | |
| AC-001.5 | Desktop, keyboard and mouse | | | |
| AC-001.6 | Phone, touch | | | |
| AC-001.6 | Desktop, keyboard and mouse | | | |

## Still works

Earlier features checked again after this change.

## Independent review

Model used, findings, and what was done about each.

## Visual & UX critique (10-point Craft Scorecard)

Screenshots compared side-by-side against `specs/product/screens.md` and the approved design reference (phone and desktop, light and dark). See `docs/sdd/design-craft.md` and `docs/sdd/ui-rules.md`.

Only the rows that block (2, 5, 6, 7, 8, 10) can be Fail. Taste rows (1, 3, 4, 9) are Pass or Polish unless the owner says otherwise.

| # | Criterion | Grade (Pass / Polish / Fail) | Notes |
|---|---|---|---|
| 1 | First-impression calm & clarity | | |
| 2 | Token & colour discipline | | |
| 3 | Optical typography & alignment | | |
| 4 | Spacing rhythm & density | | |
| 5 | Touch & ergonomic craft | | |
| 6 | Tactile feel & zero layout shift | | |
| 7 | Light & dark parity | | |
| 8 | Empty, loading & error states | | |
| 9 | Cross-screen consistency | | |
| 10 | Timeless / anti-slop check | | |

## For the owner to try

The preview link, then at most five steps. Say which are for the phone and which for the desktop, and what they should see.

## Not verified

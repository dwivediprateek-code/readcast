# 003 Share one episode by link: validation

Validated on:
Commit:

## Automated

| Criterion | Test | Result |
|---|---|---|
| AC-003.1 | `tests/test_share_routes.py` (API), `tests/test_shares.py`, `e2e/share-dialog.spec.mjs` | Pass (build) |
| AC-003.2 | `tests/test_share_routes.py` (public answers, headers, cookie, log), `tests/test_share_isolation.py`, `e2e/share-page.spec.mjs` | Pass (build) |
| AC-003.3 | `tests/test_share_routes.py` (lifecycle), `tests/test_shares.py` (lookup), `e2e/share-page.spec.mjs` (gone page) | Pass (build) |
| AC-003.4 | `tests/test_takes.py`, `tests/test_share_routes.py` (old take while recording, new take after), `e2e/share-page.spec.mjs` (take switch) | Pass (build) |
| AC-003.5 | `tests/test_cli_accounts.py`, `tests/test_migrate.py` (undo refusal), `e2e/share-dialog.spec.mjs` (labels) | Pass (build) |
| Listen view unchanged | `e2e/listen.spec.mjs` | Pass (build) |

Output of `bash scripts/check.sh` at the end of the build (full, with browser tests on desktop, desktop Safari and phone):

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

The build's own results only; `sdd-validate` repeats them on the validated commit.

## Device checks

| Criterion | Device and input | Steps | Evidence | Result |
|---|---|---|---|---|
| AC-003.1 | Phone, touch | | | |
| AC-003.1 | Desktop, keyboard and mouse | | | |
| AC-003.2 | Phone, touch (upright and sideways) | | | |
| AC-003.2 | Desktop, keyboard and mouse | | | |
| AC-003.3 | Phone, touch | | | |
| AC-003.3 | Desktop, keyboard and mouse | | | |
| AC-003.4 | Phone, touch | | | |
| AC-003.4 | Desktop, keyboard and mouse | | | |
| AC-003.5 | Phone, touch | | | |
| AC-003.5 | Desktop, keyboard and mouse | | | |

## Still works

| Feature | Check | Result |
|---|---|---|
| 001 sign-in | `e2e/signin.spec.mjs`, `tests/test_auth_routes.py` | |
| 002 accounts, feeds, limits | `e2e/account.spec.mjs`, `e2e/members.spec.mjs`, `tests/test_isolation_routes.py`, `tests/test_feed_routes.py` | |
| Listen view and recording | `e2e/listen.spec.mjs`, `tests/test_recorded.py` | |

## Independent review

## Visual & UX critique (10-point Craft Scorecard)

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

## Not verified

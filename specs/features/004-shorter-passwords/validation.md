# 004 Shorter passwords (8 characters minimum): validation

Validated on:
Commit:

## Automated

| Criterion | Test | Result |
|---|---|---|
| AC-004.1 | `tests/test_auth.py`, `tests/test_accounts.py`, `tests/test_cli_accounts.py` | |
| AC-004.2 | `tests/test_account_routes.py`, `e2e/account.spec.mjs` | |
| AC-004.3 | `tests/test_auth_routes.py`, `e2e/account.spec.mjs` | |
| AC-004.4 | `tests/test_password_limits.py` | |

Output of `bash scripts/check.sh`:

## Device checks

| Criterion | Device and input | Steps | Evidence | Result |
|---|---|---|---|---|
| AC-004.1 | Desktop, terminal on the machine | | | |
| AC-004.2 | Phone, touch | | | |
| AC-004.2 | Desktop, keyboard and mouse | | | |
| AC-004.3 | Phone, touch | | | |
| AC-004.3 | Desktop, keyboard and mouse | | | |
| AC-004.4 | none (code check) | | | |

## Still works

## Independent review

## Visual & UX critique (10-point Craft Scorecard)

Copy-only change to one dialog; grade rows 2, 5, 6, 7, 8 for the Change password dialog only.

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

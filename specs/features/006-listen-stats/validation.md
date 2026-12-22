# 006 Listening stats for share links: validation

Validated on:
Commit:

## Automated

| Criterion | Test | Result |
|---|---|---|
| AC-006.1 | `tests/test_share_routes.py` (stats API), `e2e/share-dialog.spec.mjs` (stats) | |
| AC-006.2 | `e2e/share-page.spec.mjs` (reports) | |
| AC-006.3 | `tests/test_listen_routes.py`, route tables | |
| AC-006.4 | `tests/test_listens.py`, `tests/test_listen_routes.py` | |
| AC-006.5 | `tests/test_listens.py`, `tests/test_share_routes.py` | |

Output of `bash scripts/check.sh`:

## Device checks

| Criterion | Device and input | Steps | Evidence | Result |
|---|---|---|---|---|
| AC-006.1 | Phone, touch | | | |
| AC-006.1 | Desktop, keyboard and mouse | | | |
| AC-006.2 | Phone, touch | | | |
| AC-006.2 | Desktop, keyboard and mouse | | | |
| AC-006.3 | Phone, touch | (server behaviour; covered by route tests) | | |
| AC-006.3 | Desktop, keyboard and mouse | (server behaviour; covered by route tests) | | |
| AC-006.4 | Phone, touch | (server behaviour; covered by unit tests) | | |
| AC-006.4 | Desktop, keyboard and mouse | (server behaviour; covered by unit tests) | | |
| AC-006.5 | Phone, touch | | | |
| AC-006.5 | Desktop, keyboard and mouse | | | |

## Still works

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

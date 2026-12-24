# 007 Safe script saves across devices: validation

<!-- Keep this file short, ideally under 8 KB: a row per criterion, one line per review finding and what was done, and what waits for the owner. Long output, logs and screenshots belong in test-results/, not here. -->

Validated on:
Commit:

## Automated

| Criterion | Test | Result |
|---|---|---|
| AC-007.1 | `tests/test_script_saves.py`, `e2e/safe-saves.spec.mjs` | |
| AC-007.2 | `e2e/safe-saves.spec.mjs` | |
| AC-007.3 | `tests/test_script_saves.py`, `e2e/safe-saves.spec.mjs` | |
| AC-007.4 | `tests/test_script_saves.py`, `e2e/safe-saves.spec.mjs` | |
| AC-007.5 | `e2e/safe-saves.spec.mjs` | |
| AC-007.6 | `tests/test_script_saves.py` | |

Result line of the check (`check: ok`, test counts and time), not the whole output:

## Device checks

| Criterion | Device and input | Steps | Evidence | Result |
|---|---|---|---|---|
| AC-007.1 | Phone, touch | | | |
| AC-007.1 | Desktop, keyboard and mouse | | | |
| AC-007.2 | Phone, touch | | | |
| AC-007.2 | Desktop, keyboard and mouse | | | |
| AC-007.3 | Phone, touch | | | |
| AC-007.3 | Desktop, keyboard and mouse | | | |
| AC-007.4 | Phone, touch | | | |
| AC-007.4 | Desktop, keyboard and mouse | | | |
| AC-007.5 | Phone, touch | | | |
| AC-007.5 | Desktop, keyboard and mouse | | | |
| AC-007.6 | Phone, touch | | | |
| AC-007.6 | Desktop, keyboard and mouse | | | |

## Still works

Earlier features checked again after this change.

## Independent review

Model used, findings, and what was done about each.

## Visual & UX critique (10-point Craft Scorecard)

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

The preview link, then at most five steps. Include one on a real iPhone: the notice stays visible while the keyboard is open.

## Not verified

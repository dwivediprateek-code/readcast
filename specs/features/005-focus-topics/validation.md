# 005 Focus topics (suggested on demand): validation

Validated on:
Commit:

## Automated

| Criterion | Test | Result |
|---|---|---|
| AC-005.1 | | |
| AC-005.2 | | |
| AC-005.3 | | |
| AC-005.4 | | |
| AC-005.5 | | |

Output of `bash scripts/check.sh`:

## Device checks

Every criterion a person can see gets a row for each device on the Devices line.

| Criterion | Device and input | Steps | Evidence | Result |
|---|---|---|---|---|
| AC-005.1 | Phone, touch | | | |
| AC-005.1 | Desktop, keyboard and mouse | | | |
| AC-005.2 | Phone, touch | | | |
| AC-005.2 | Desktop, keyboard and mouse | | | |
| AC-005.4 | Phone, touch | | | |
| AC-005.4 | Desktop, keyboard and mouse | | | |
| AC-005.5 | Phone, touch | | | |
| AC-005.5 | Desktop, keyboard and mouse | | | |
| AC-005.3 | Phone, touch (write after choosing; check the notes) | | | |
| AC-005.3 | Desktop, keyboard and mouse (write after choosing; check the notes) | | | |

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

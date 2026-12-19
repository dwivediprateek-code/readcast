# 002 Accounts for a few people, each with private episodes: validation

Validated on:
Commit:

## Automated

| Criterion | Test | Result |
|---|---|---|
| AC-002.1 | | |
| AC-002.2 | | |
| AC-002.3 | | |
| AC-002.4 | | |
| AC-002.5 | | |
| AC-002.6 | | |
| AC-002.7 | | |
| Changes AC-001.4 | | |

Output of `bash scripts/check.sh`:

## Device checks

Every criterion a person can see gets a row for each device on the Devices line.

| Criterion | Device and input | Steps | Evidence | Result |
|---|---|---|---|---|
| AC-002.2 | Phone, touch | | | |
| AC-002.2 | Desktop, keyboard and mouse | | | |
| AC-002.3 | Phone, touch | | | |
| AC-002.3 | Desktop, keyboard and mouse | | | |
| AC-002.4 | Phone, touch | | | |
| AC-002.4 | Desktop, keyboard and mouse | | | |
| AC-002.5 | Phone, touch | | | |
| AC-002.5 | Desktop, keyboard and mouse | | | |
| AC-002.6 | Phone, touch | | | |
| AC-002.6 | Desktop, keyboard and mouse | | | |
| Changes AC-001.4 | Phone, touch | | | |
| Changes AC-001.4 | Desktop, keyboard and mouse | | | |

## Migration rehearsal (copy of real data)

| Check | Result |
|---|---|
| sha256 manifest unchanged after migrate | |
| Feed lists 11 episodes after migrate | |
| `migrate --undo`, then the pre-002 build lists 11 episodes | |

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

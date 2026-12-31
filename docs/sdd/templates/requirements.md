# NNN Feature name

Status: Draft
Implements: R-NNN, R-NNN
Devices: phone, desktop
Capabilities: area, area
Look: none

`Status:` is Draft, Approved, Implementing, Validated or Done. `Devices:` is phone, desktop, both, or none for work nobody sees. scripts/spec-gate.sh reads both lines. `Capabilities:` names the files in `specs/capabilities/` this feature adds to or changes (without `.md`), or `none`; a new area is fine, `sdd-replan` creates its file. `Look:` names the look the owner picked in `spec-feature`'s look check (its phone and desktop pictures in this folder), or `none`.

## Story

As a (persona), I want (action), so that (outcome).

## Acceptance criteria

Include the unhappy paths. Cover each device on the Devices line: touch on a phone, keyboard and mouse on a desktop.

### AC-NNN.1 Title

- **Given**
- **When**
- **Then**

## Changes to existing behaviour

Leave out if nothing built before changes. One line per criterion of an earlier feature that this one changes or retires, so `sdd-replan` can update the capability files. `scripts/check-specs.mjs` checks the ids exist.

- Changes AC-NNN.N: what is different now (see AC-NNN.N above)
- Removes AC-NNN.N: why it no longer applies

## Non-functional requirements

## Out of scope

## Open questions

Must be empty before approval.

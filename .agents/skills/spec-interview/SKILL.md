---
name: spec-interview
description: Turn a product idea into a complete, frozen product spec, using a one-page brief and a few taste questions. Use when starting a new product, documenting an existing codebase before changing it, or resuming an unfinished interview ("spec this", "I want to build...", "continue the interview").
---

# Spec interview

You do the thinking and the owner corrects it. Aim for two rounds and about 10 minutes of their time.
Write no product code. Save after every round so any new thread can resume.

## 0. Resume or start

If `specs/interview/coverage-map.md` exists, read it with `decision-log.md`, `open-questions.md` and `specs/product/brief.md`, show the progress line, and continue. Otherwise start at step 1.

## 1. Homework (no questions yet)

- **Repo:** stack, conventions, tests and CI. For an existing codebase, draft what the product already does.
- **Landscape:** 3–6 reference products, both direct competitors and the best in adjacent categories. Search the web. Write `specs/research/landscape.md`: who each serves, core loop, patterns to borrow, what to avoid, where we differ.

If the owner's message doesn't say what the product does or who it's for, ask that first and only that.

## 2. Round one: the brief

Create `specs/interview/` from `docs/sdd/templates/` (`coverage-map.md`, `decision-log.md`) plus `open-questions.md`.
Fill in all 17 areas of the coverage map with your best choice, and log each one. Then write `specs/product/brief.md` from its template.

Send the owner:

1. The brief itself, not a link to it.
2. **3–5 questions**, in the format in `docs/sdd/recommendation-format.md`. Pick the ones where their taste or knowledge of the users matters most, or a wrong guess costs most.
3. **Visual direction mockups:** read `docs/sdd/design-craft.md` first, then show **three** distinct, timeless styled HTML alternatives (typography, light & dark palette, spacing density — zero banned AI tells, no bare wireframes), each on phone and desktop. Show them in the chat with `html_preview` and `html_render` if available.

A "go" accepts your picks. If they accept everything without comment, don't ask more to fill time. Carry on, and use step 5 to make the big choices visible.

## 3. Round two: walk it through

Walk the main journeys through concrete scenarios on your own first: first run, empty, error, offline, interrupted, double tap, wrong person, moving from phone to desktop. Tailor `docs/sdd/nuance-radar.md` into `specs/nuance-radar.md` and run its pre-mortem.

Settle what you can and log it. Ask at most five questions about what is left. Skip this round if nothing is left.
If an answer contradicts an earlier one, quote both and ask which wins.

## 4. Write the spec

In `specs/product/`:

- `spec.md` from `docs/sdd/templates/product-spec.md`, with `Status: In review`
- `journeys.md` (one Mermaid flow per journey), `screens.md` (purpose, contents, actions and states, on phone and on desktop), `data-model.md` (Mermaid ER diagram, fields, states, IDs), `permissions.md` (role × action)
- `specs/product/design/`: visual direction samples (3 distinct timeless HTML alternatives at phone and desktop widths, light and dark) plus `specs/product/design-system.md` from `docs/sdd/templates/design-system.md` recording the chosen tokens, typography, iconography, motion and primitive rules

The spec needs one success measure with a number and a date, and a way to collect it that fits the privacy rules.

Then run `spec-review` without asking. Fix what you can, and keep only real decisions for the owner.

## 5. Freeze

Send one message that fits on a phone:

- what version 1 does, in five lines
- the key screens
- **"You're locking in":** the one-way doors, at most five, each with what it costs to change later. Mark the ones they accepted without comment
- the guess that would hurt most if wrong
- what the reviewer found, in one line

Ask them to reply "freeze". Only then set `Status: Frozen` and the date in `spec.md`, commit on the main branch, and log it. Later changes go through `spec-feature`.

End with: reply **next** to set up the project.

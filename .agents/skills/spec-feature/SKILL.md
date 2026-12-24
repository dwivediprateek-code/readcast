---
name: spec-feature
description: Run a short interview for a new feature or change request and write its feature spec. Use when the owner asks to add or change behaviour ("add X", "make it do Y") and the request is not Fast Lane.
---

# Feature spec

1. **Classify.** If every Fast Lane condition in `AGENTS.md` holds, switch to `sdd-quickfix`. Otherwise say "Needs Spec" and why, in one line.
2. **Load context.** Read `specs/product/spec.md`, `specs/roadmap.md`, `specs/glossary.md`, the `specs/capabilities/` files for the areas the request touches, and any ADR it touches. Capability files describe current behaviour; open an old feature folder only for history the capability file doesn't hold. If the product spec isn't Frozen, stop and point to `spec-interview`. For a roadmap item that already has a Draft, continue that file.
3. **Check for conflicts.** If the request contradicts the frozen spec, a non-goal or an ADR, quote it and ask the owner to choose.
4. **Draft first, then ask.** Fill in the whole spec with your best choices and log them in the feature's `decisions.md` (`D-NNN-1`, `D-NNN-2`; see `docs/sdd/templates/decision-log.md`). Ask at most 3 questions, in the format in `docs/sdd/recommendation-format.md`, and none if the draft settles everything. Always consider permissions, data changes, empty and error states, phone and desktop, and what is out of scope.
5. **Write** `specs/features/NNN-slug/requirements.md` from `docs/sdd/templates/requirements.md`, using the next free number. Set the `Devices:` and `Capabilities:` lines, and include the unhappy paths on each device as acceptance criteria. If the feature alters behaviour an earlier criterion set, list it under "Changes to existing behaviour" (`- Changes AC-NNN.N: …` or `- Removes AC-NNN.N: …`).
   - **Right-size the feature:** target **4–6 focused acceptance criteria**. If a feature needs more than ~8 criteria, split it into two shippable features instead of one giant marathon.
   - **Match rigor to the feature:** only add heavy stress criteria (large-list speed benchmarks, multi-timezone midnight travel, multi-tab sync races) when this feature actually changes scale, dates or sync.
6. **Sync.** Update the product spec, `specs/traceability.md` and the roadmap, and add a change note to `specs/interview/decision-log.md`.
7. **Review.** If it touches auth, payments, PII or data migration, run `spec-review`.
8. **Approve.** Say in plain words what a person will be able to do, on phone and on desktop, and what is left out. Link to the criteria. Only after a yes, set `Status: Approved` and commit on the main branch. If you end your turn waiting for an answer, commit the Draft first: never leave spec changes uncommitted on main, where another thread can overwrite them.

After a yes, continue with `sdd-plan` in this thread.

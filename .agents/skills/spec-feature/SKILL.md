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
8. **Look check**, for a new screen or a visibly new layout. Skip it for copy, small changes inside existing patterns, and `Devices: none`, and set `Look: none`.
   - Start the `Build, simple` model (`node scripts/model-for.mjs "Build, simple"`) with `delegate_task`, in its own worktree on `proto/NNN-slug`. Brief: build 3 clearly different versions on the real page with real content, switched by `?variant=a`, `b`, `c`, following `docs/sdd/design-craft.md` and `docs/sdd/ui-rules.md`. Clearly different means a different layout and a different main thing to look at or press, not different colours. Throwaway: no tests, nothing saved. Adapted from mattpocock/skills `prototype` (MIT).
   - Start the preview as `docs/PREVIEW.md` says, on that worktree. Take a phone and a desktop screenshot of each version and put them into one contact sheet per size (`node scripts/contact-sheet.mjs`).
   - Send the sheets and the preview link with the approval in step 9, so the owner picks one (or mixes, "B with A's header") on their own phone and desktop.
   - After the pick, save that version's phone and desktop screenshots in the feature folder (under 500 KB each), set `Look: look-phone.png, look-desktop.png (version B, YYYY-MM-DD)` in `requirements.md`, then delete the `proto/` worktree and branch. Never merge it: the builder rebuilds the picked look properly.
9. **Approve.** Say in plain words what a person will be able to do, on phone and on desktop, and what is left out. Link to the criteria. Only after a yes, set `Status: Approved` and commit on the main branch. If you end your turn waiting for an answer, commit the Draft first: never leave spec changes uncommitted on main, where another thread can overwrite them.

After a yes, continue with `sdd-plan` in this thread.

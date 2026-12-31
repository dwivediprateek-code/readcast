---
name: sdd-plan
description: Turn an approved feature spec into an implementation plan with small tasks, a test strategy and ADRs. Use after a feature's requirements.md is Approved and before any code is written.
---

# Plan a feature

The builder may be a smaller model that never saw this chat, so the plan must stand on its own.

1. Read `specs/features/NNN-slug/requirements.md`. If it isn't Approved, or Open questions isn't empty, stop.
2. Read `specs/architecture.md`, `specs/conventions.md`, `specs/tech-stack.md`, `docs/sdd/react-rules.md`, the `specs/capabilities/` files named on the `Capabilities:` line, related ADRs, and the code the feature will touch.
3. Write `plan.md` from `docs/sdd/templates/plan.md`:
   - the approach, and the alternatives you rejected with reasons
   - data and API changes, with migration and rollback steps
   - **Boy Scout rule:** if this feature touches any `src/` file already over 350 lines (or >10 React hooks), make Task 1 a pure, behaviour-preserving extraction commit before adding new behaviour. Files listed in `scripts/baselines/file-size.json` may shrink but never grow. Likewise, if the change would be easy with the code shaped differently, make that reshaping Task 1: make the change easy, then make the easy change
   - **big renames** that touch many files: add the new form beside the old, move callers over in batches, then remove the old form, each its own task, so every task stays green
   - **no layers for later:** add an interface between parts only when two real versions sit behind it (the real one and a test fake)
   - **tasks:** target **4–6 vertical tasks** (at most ~8), each a meaningful commit that leaves `--feature` checks green, naming its acceptance criteria, the files it touches and its targeted test file(s). Avoid over-slicing into 15–24 micro-tasks
   - **testing pyramid:** put combinatorial logic, edge cases, permissions, retries and time-zone rules in fast unit/server tests; reserve browser tests for core user journeys, touch/keyboard ergonomics, visual snapshots and browser-only behaviour (~5–10 browser tests per feature). Name the seam each test file tests at, following `docs/sdd/test-rules.md`
   - the test for every acceptance criterion, on every device on the `Devices:` line
   - where the implementer must stop and ask
4. Create `validation.md` from its template, with empty results for every criterion and device.
5. If planning shows the spec is wrong or incomplete, stop and fix the spec first.
6. **Plan review, risky features only** (risky as defined in `docs/sdd/models.md`; never at the `prototype` gear). For a simple feature, skip to step 7. Start the independent reviewer from `docs/sdd/models.md` with `delegate_task`, `role: "review"`. Give it `requirements.md`, `plan.md` and `specs/architecture.md` only. Ask, with section and line: does every criterion have a task and a test on every device, are data changes reversible, does anything contradict the architecture, and what is likely to go wrong. Ask it not to edit. Fix what holds up; in step 7, say in one line what the review changed.
7. Send the owner the approach in five lines, the risks, and any one-way door as a question in the format in `docs/sdd/recommendation-format.md`. Don't paste the task list. Link to it.
8. When they agree, set `Status: Agreed` in `plan.md`, record one-way doors with `sdd-adr`, and commit the feature folder on the main branch. If you end your turn waiting for an answer, commit the Draft plan first: never leave changes uncommitted on main.

End with: reply **next** to build it. If they approved the plan and said "next" together, start it.

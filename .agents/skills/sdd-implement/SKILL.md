---
name: sdd-implement
description: Build an approved, planned feature task by task with small green commits. Use when asked to implement or continue feature NNN.
---

# Implement a feature

## Before the first change

1. Be in the feature's own worktree, on `feat/NNN-slug`, in a fresh build thread (never reuse a previous feature's build thread). Rename a generated branch: `git branch -m feat/NNN-slug`.
2. Run `bash scripts/spec-gate.sh` (not the full `check.sh` — save the full suite for the end). If the spec gate fails, stop. Never edit a status to get past it.
3. Read the feature's `requirements.md` and `plan.md`, plus `specs/conventions.md`, `specs/glossary.md`, `docs/sdd/test-rules.md`, and `docs/sdd/react-rules.md` + `docs/sdd/design-craft.md` (when touching UI).
4. Set `Status: Implementing` in `requirements.md`.

## For each task in plan.md

1. For domain logic, write the failing test first, at the seam `plan.md` names, and see it fail for the right reason.
2. Write the smallest clean change that passes. Use glossary names, compose locked `src/web/ui/` primitives first, and use shared design tokens only (never raw colours, radii or font sizes outside `tokens.css`).
3. If a person can see it, make it work on every device on the `Devices:` line now, not at the end. Hints and labels must match the device: never tell a phone user to press a key.
4. Run `bash scripts/check.sh --feature <test-files-for-this-task>` (or `bash scripts/check.sh --fast` if the task adds no tests yet). Never run the full browser suite on every task.
5. Tick the task and commit it: a Conventional Commit with a `Spec: NNN` trailer.

## Stop and ask when

- a stop condition in `AGENTS.md` applies
- the spec or plan turns out to be wrong. Say what you found, propose the spec change, and wait
- a check fails for a reason you can't see. Follow `docs/sdd/debugging.md` instead of retrying: a red check, then 3–5 causes, then one probe at a time. If three probes don't explain it, start the "Stuck" model from `docs/sdd/models.md` with `delegate_task`, `role: "review"`: give it the red command, its output, your list of causes and the files involved, and ask what is wrong, without editing. Make the fix yourself. If the check still fails, stop and ask
- you want to build something the spec doesn't mention
- a check would pass only by raising a baseline in `scripts/baselines/`

Never weaken, skip or delete a test to get a green check.

## Finish

If `requirements.md` lists `Removes AC-x.y`, delete or rewrite every test that names that criterion as part of the build; the check fails once the feature lands if any remain.

Run full `bash scripts/check.sh` once after every task is ticked, with the usual two browser engines. Don't run every engine (`PW_ALL_BROWSERS=1`) here: `sdd-validate` does that once. If a check says a file is better than its baseline, run the command it prints to lock the gain in, and commit the baseline. Commit everything, with every task ticked. Report what now works, the final check output, and anything you didn't do.
End with: reply **next** to have it tested and reviewed.

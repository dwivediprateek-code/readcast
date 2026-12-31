---
name: sdd-bugfix
description: Middle lane for real bug fixes and small behaviour corrections without full feature ceremony. Enforces a red check before any theory, a confirmed cause, a failing regression test, targeted checks, independent review on risky changes, and spec sync if the spec had a gap.
---

# Bug fix (Middle Lane)

Use for real bugs, regressions, flaky tests and small behaviour corrections that don't justify a full `spec-feature` + `sdd-plan` cycle. If the request adds new user-facing capability, changes a data model/migration, or changes permissions, switch to `spec-feature`.

## 1. Branch & reproduce

1. Work on a `fix/short-slug` branch (never directly on `main`).
2. Read the relevant feature `requirements.md`, `docs/sdd/debugging.md`, `docs/sdd/test-rules.md`, and `docs/sdd/react-rules.md` / `docs/sdd/security-rules.md` as applicable.
3. **Build a red check and shrink it** (`docs/sdd/debugging.md` steps 1–3): one fast command that fails on this exact symptom. For a flaky test, raise and record the failure rate first.

## 2. Fix cleanly

1. List 3–5 causes and probe them one at a time (steps 4–5). State the confirmed cause in one sentence, turn the shrunk case into a failing regression test at a real seam, then fix the cause, not the symptom.
2. Keep the diff tight — do not bundle unrelated refactors.
3. Run `bash scripts/check.sh --feature <affected-test-files>` (or `--fast` if only docs/static).
4. If the fix changes anything a person can see, check it at phone and desktop widths (light and dark if supported).

## 3. Independent review (when risky)

If the bug touches saving, retrying, syncing, offline use, two devices, sign-in, personal data, deleting data, multi-step state machines or cross-feature shared state:
- Start the independent reviewer from `docs/sdd/models.md` (`delegate_task`, `role: "review"`, no edits) with the diff, root cause and `docs/sdd/security-rules.md` (if auth/data).
- Fix any confirmed findings with a test before merging.

## 4. Spec sync & finish

1. **Spec sync:** If the bug revealed a missing or ambiguous rule in `specs/`, update the spec and log a short note in `specs/interview/decision-log.md`. Never silently diverge from the spec.
2. Remove every `[DEBUG-` line and throwaway file, then commit with a Conventional Commit (`fix: ...` or `test: ...`) whose message names the confirmed cause.
3. Report: root cause (one line), what changed, test output, reviewer result (if risky), and whether it is ready to merge.

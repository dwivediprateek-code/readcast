---
name: sdd-replan
description: Close out a validated feature by updating the records, merging it and recommending what comes next. Use when the owner accepts a feature or says "merge", or asks what to build next.
---

# Wrap up a feature

Routine bookkeeping isn't a question for the owner. Do it, and report it in one line.

## 1. Records, on the feature branch

Compare what was built (`git diff` against the main branch) with `requirements.md` and `plan.md`. Then update:

- `specs/capabilities/<area>.md` for each area on the `Capabilities:` line (new area: start from `docs/sdd/templates/capability.md`): add a rule for each new criterion or add its id to the rule it extends; rewrite rules named under "Changes to existing behaviour" to describe the new behaviour and add the new id; delete ids under "Removes", and a rule left with none. Describe behaviour as built, in plain sentences. Set `Last changed by:`. `bash scripts/check.sh --fast` fails until every criterion of a Done feature is named
- `specs/traceability.md`: test paths and status, taken from the criteria table of `bash scripts/review-packet.sh`. Fix orphans in both directions
- `specs/risks.md`: new debt, closed risks
- `specs/glossary.md`: new terms, and any concept that now has two names
- `specs/architecture.md`: only if a boundary moved
- `CHANGELOG.md`: one entry in user language
- `specs/roadmap.md`: mark it built

**Ask only if the built behaviour differs from the spec.** Say what differs and recommend fixing the code or changing the spec. Never quietly edit the spec to match the code.

Commit the records together with a `Spec: NNN` trailer.

## 2. Merge, when the owner says so

1. Set `Status: Done` in `requirements.md` and commit. If part of it can only be proved by the owner or a real account (their phone, a live address), keep its status and add a line under it instead: `Waiting for owner: <what, and where it is listed>`. The check fails on main if a merged feature has neither.
2. Check if the main branch moved since validation:
   - If main moved with code changes, merge main into the feature branch and run full `bash scripts/check.sh`.
   - If main did not move (or only added unrelated docs), skip the redundant full rerun — `bash scripts/check.sh --fast` is enough.
3. Merge into the main branch with `--no-ff`, then run `bash scripts/check.sh --fast` on main (full matrix runs in CI on push; only run full `check.sh` on main if step 2 had conflicts). If it fails, undo your merge and say what broke.
4. Push only if they said "merge and push". Then watch CI and report the result.
5. Restart the preview from the main branch, so the link shows the merged version.

If the owner stops you, finish or undo the edit you're on, so no half-done change is left behind. Say which you did.

## 3. What next

Recommend the next feature in three lines or fewer, and say if this one taught us to reorder the roadmap.
End with: reply **next** to start it.

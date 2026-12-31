---
name: sdd-validate
description: Prove a built feature meets its acceptance criteria on phone and desktop, using the check command, the running app and an independent code review. Use after sdd-implement finishes or when asked to validate feature NNN.
---

# Validate a feature

When running on the **Check** model (Neon), you are **strictly read-only on product code** — you check, walk the app, review code and visuals, write `validation.md` / records, and delegate any product-code fixes back to the feature's Builder (`Build, risky` or `Build, simple`). That keeps *"Claude and DeepSeek write, Google checks"* airtight.

0. **Packet.** Run `bash scripts/review-packet.sh` and work from it: changed files, status, and which tests name each criterion. Give it, not the whole branch, to every reviewer you start.
1. **Check.** Run `PW_ALL_BROWSERS=1 bash scripts/check.sh` once on a clean tree. It is this feature's one run in every browser engine; `sdd-implement` ran only the usual two. In a project with a single engine, plain `check.sh` is enough, and you may skip it if `sdd-implement` ran it on the same HEAD with a clean tree and printed the output. Re-checks after a fix use plain `check.sh`. Paste the result line into `validation.md`.
2. **Trace.** Every acceptance criterion needs a test or a device check. The packet lists criteria no test names; each needs a device check or is a gap.
3. **Use it.** Run the app and go through each Given/When/Then a person can see, on every device on the `Devices:` line:
   - phone size with touch only, upright and sideways
   - desktop size with keyboard and mouse

   Start as a first-time user with no instructions: is it obvious what to do? Include empty and error states, in light and dark mode if supported. Save a screenshot of each, then put them into one sheet per device size with `node scripts/contact-sheet.mjs` and review the sheets once. If you have no browser tool, say so and leave those rows for the owner. Never leave a real screen reader check for the owner on a feature: it happens once per product (`docs/sdd/stages.md`).
4. **Still works.** Run through the main journey and the features next to this one, to catch anything that went missing.
5. **Independent review (two distinct lenses).**
   - **Who runs it:** If this thread is on Neon (and Neon edited zero product code), perform both lenses directly — do **not** delegate Neon to Neon. If this thread fell back to a Claude backup, delegate both lenses to Neon (`delegate_task`, `role: "review"`, no edits). If `docs/sdd/models.md` calls for a second reviewer (changed sign-in, payment, personal-data or deleting behaviour, at the `commercial-mvp` gear), run the second reviewer that `docs/sdd/models.md` names in parallel with the same packet and brief, without sharing findings.
   - **Lens A — Staff engineer (correctness & security):** inspect the branch diff against main, `requirements.md`, `plan.md`, `specs/architecture.md` and `docs/sdd/security-rules.md` for bugs, unmet criteria, security/privacy problems, cross-feature regressions and architecture drift, with file and line. Then check the tests against `docs/sdd/test-rules.md`, and report code quality and spec findings as separate lists using `docs/sdd/code-quality.md`.
   - **Lens B — Design director (visual & UX craft):** for any feature a person can see, read `docs/sdd/design-craft.md` and `docs/sdd/ui-rules.md`, then grade the phone and desktop screenshots (light and dark) side-by-side against `specs/product/screens.md`, the approved design reference and the look picked for this feature (the `Look:` line in `requirements.md`) using the **10-point Visual Craft Scorecard**. A **Fail** on a row that blocks goes into the Builder fix batch. Taste rows are at most **Polish**: list them in `validation.md` for the owner and don't send them to the Builder unless the owner asks. If the project has a side-by-side picture script (such as `scripts/look-compare.ts`), run it and put the pictures in the hand-over. A new or changed screenshot baseline is accepted only with the owner's yes, recorded in `validation.md`.
6. **Handle findings in ONE batch.** Confirm each finding yourself; drop wrong ones with reasons. If a finding shows the spec is wrong, stop and ask. Otherwise:
   - Bundle **all** confirmed code/CSS/test defects into a single clear brief and delegate the fixes to the feature's Builder (`Build, risky` if the feature is risky, else `Build, simple`) with `delegate_task`, requiring a failing test first for every behaviour defect and `--feature` checks before returning.
   - When the Builder returns, review its fix diff yourself and re-run full `bash scripts/check.sh` **once** (for a docs/comment-only fix, `bash scripts/check.sh --fast` is enough — never re-run the full browser suite for a comment edit).
7. **Fill in** the rest of `validation.md`, including Visual & UX critique and "Not verified".
   **Final verdict, risky features at the `commercial-mvp` gear only** (risky as defined in `docs/sdd/models.md`). Otherwise the review in step 5 is the verdict, so skip this. For a risky one: if this thread isn't on the "Think and judge" model in `docs/sdd/models.md`, start that model with `delegate_task`, `role: "review"`. Give it the review packet, `requirements.md` and `validation.md`, and ask whether every criterion has real evidence and whether anything in "Not verified" should block the merge. Settle what it raises before handing over.
8. **Wrap up the records.** Start the Chores model from `docs/sdd/models.md` with `delegate_task` to do step 1 of `sdd-replan` on this branch, giving it the review packet. Check its diff yourself, since Chores reports are drafts. Do it now, so a "merge" finishes everything.

Set `Status: Validated` only when every criterion has passing evidence on every listed device. Commit it.

## Hand over

Make sure the preview link in `docs/PREVIEW.md` serves this branch, and open it yourself first. Then send:

- what works now, in one or two lines, with a phone and a desktop screenshot
- the preview link, and at most five things to try, each marked phone or desktop
- what you couldn't verify
- merge risk: can it be undone simply by reverting (two-way door) or not (one-way: data, migrations, public links), and what it could affect
- reply **merge** to finish, or tell me what's wrong

On "merge", continue with `sdd-replan` in this thread.

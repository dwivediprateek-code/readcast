# Models

Which model does each step. `next` and the skills read this table. Change it here, not in the skills.
Checked against T3 Code's `orchestrator_capabilities` on 2026-12-17, and tested on the task app's code that day. The kit owns this file and `sdd-sync.sh` copies it into every project; a project's own exceptions go in `docs/sdd/models-local.md`, with the same columns as the table below (Work, Provider instance, Model, Options) (see "How these were chosen").

## Until 2027-01-03: Claude first

The owner decided on 2026-12-22: until 2027-01-03, use the Claude account (`claudeAgent_claude_personal`) for all writing and chores. Gemini stays only as the independent reviewer. These rows win over the table below. From 2027-01-03 on, ignore this section and use the table below again.

| Work | Provider instance | Model | Options |
|---|---|---|---|
| Build, simple | `claudeAgent_claude_personal` | `claude-sonnet-5-6` | `effort: medium` |
| Chores | `claudeAgent_claude_personal` | `claude-haiku-5-5` | `effort: medium` |
| Backup review | `claudeAgent_claude_personal` | `claude-opus-5-6` | `effort: high` (report says "not independent") |
| Second reviewer for sensitive features (`commercial-mvp`) | `claudeAgent_claude_personal` | `claude-opus-5-6` | `effort: high` (report says "not independent") |

Unchanged: Think and judge (Opus), Build, risky (Sonnet), and Check, Independent review and Stuck (Neon). Don't use DeepSeek, GLM or Hydrogen in this period. Opus and Sonnet moved from 5.5 to 5.6 on 2026-12-22 at the owner's request, untested here before the switch.

## Default models

**The principle: Claude and DeepSeek write, Google checks.** A model is poor at spotting its own family's mistakes, so whoever writes the spec or the code doesn't review it. Neon, Google's strongest model, does every checking job. Hydrogen does the chores. Antigravity runs only Google's own models.

| Work | Steps | Provider instance | Model | Options |
|---|---|---|---|---|
| Think and judge | `spec-interview`, `sdd-foundation`, `spec-feature`, `sdd-plan`, the final verdict in `sdd-validate` (risky features, `commercial-mvp` gear) | `claudeAgent_claude_personal` | `claude-opus-5-6` | `effort: high` |
| Build, simple | `sdd-implement`, `sdd-quickfix`, non-risky `sdd-bugfix` | `opencode` | `opencode-go/deepseek-v4.1-flash` | `variant: low` |
| Build, risky | `sdd-implement` for a risky feature (below), risky `sdd-bugfix`, `sdd-polish` | `claudeAgent_claude_personal` | `claude-sonnet-5-6` | `effort: high` |
| Check | `sdd-validate` (read-only on product code; delegates fixes to Builder), and the merge in `sdd-replan` after it in the same thread | `antigravity` | `gemini-4-neon` | `thought_level: high` |
| Independent review | `spec-review`, the plan review in `sdd-plan` (risky features), code + visual review inside `sdd-validate` (direct when `sdd-validate` runs on Neon; delegated to Neon if on backup) | `antigravity` | `gemini-4-neon` | `thought_level: high` |
| Stuck | Diagnosis only, when `sdd-implement` is stuck (below) | `antigravity` | `gemini-4-neon` | `thought_level: xhigh` |
| Chores | Helper tasks: the records step of `sdd-replan`, status, what's next, unmerged branches, merging a branch that merges cleanly, updating the live copy | `antigravity` | `gemini-4-hydrogen` | `thought_level: medium` |
| Backup review | When Neon fails or is out of quota | `opencode` | `opencode-go/glm-5.3-flash` | `variant: high` |
| Last-resort review | When both reviewers above fail | `claudeAgent_claude_personal` | `claude-opus-5-6` | `effort: high` |

A feature is **risky** if its requirements or plan touch saving, retrying, syncing, offline use, two devices, sign-in, personal data, deleting data, **multi-step workflows / state machines**, or **cross-feature shared state**. If unsure, it is risky.

## Backups

`node scripts/model-for.mjs "<Work>" --backup` reads this table.

| Work | Provider instance | Model | Options |
|---|---|---|---|
| Think and judge | `claudeAgent_claude_personal` | `claude-opus-5-5` | `effort: high` |
| Build, simple | the "Build, risky" row | | |
| Build, risky | `claudeAgent_claude_personal` | `claude-sonnet-5-5` | `effort: high` |
| Check | `claudeAgent_claude_personal` | `claude-sonnet-5-6` | `effort: medium` |
| Stuck | `claudeAgent_claude_personal` | `claude-opus-5-6` | `effort: max` |
| Chores | `claudeAgent_claude_personal` | `claude-sonnet-5-6` | `effort: low` |
| Independent review | the "Backup review" row | | |
| Backup review | the "Last-resort review" row | | |

The 5.5 models cover a 5.6 model that misbehaves, not an empty quota: they share its account. If that Claude account runs out, stop specs, plans and risky builds and tell the owner when it resets. Never hand them to a weaker model.

## Rules

- **Look the model up when you start a thread.** Before every `t3_thread_launch` and `delegate_task`, run `node scripts/model-for.mjs "<Work>"` (such as `"Build, simple"`) and pass what it prints as `{instanceId, model, options}`. It applies an "Until" section that hasn't ended and `models-local.md`. Never take a model from memory, from an older brief or from the thread you are in, and name the Work row in the brief. For a backup, add `--backup`.
- **Antigravity runs Google models only:** Neon and Hydrogen. Never run Claude, GPT or any other company's model through it. The owner decided this on 2026-12-17.
- **Never use** Grok (anywhere, including inside OpenCode), Claude Fable, Kimi K3.1 Pro, Gemini 4 Carbon, the Orchestrator models (Neon, Carbon or Argon), Gemini 4 Argon through OpenCode, or OpenCode's free and experimental models. Why:
  - The owner ruled out Grok, Fable and Kimi.
  - Carbon found no more than Neon, took twice as long and costs about three times the quota.
  - An Orchestrator pairs a planner with an executor that is chosen in the Antigravity app's settings, not by T3 Code, so we can't control or see which model did the work, and it may be a Claude model. It would also make Gemini the builder, which stops Neon reviewing. Untested here.
  - Argon is untested, isn't listed for personal Google plans, and through OpenCode its provider keeps data for 55 days.
  - The free models change often and their privacy terms vary.
- The reviewer must be a different model family from both the writer of the spec and the builder of the code. A second account with the same model does not count. If Gemini built any of a feature, Gemini can't review it.
- **Neon never edits product code** — not during `sdd-validate` and not during `Stuck`. In `sdd-validate`, Neon runs checks, walks the app, reviews code and visuals, and delegates any product-code fixes back to the feature's Builder (`Build, risky` or `Build, simple`), then re-checks the fix. That keeps *"Claude and DeepSeek write, Google checks"* airtight and avoids Neon delegating to Neon.
- **One feature per build thread.** Never reuse a finished `sdd-implement` thread for the next feature.
- If the reviewer fails, use the backup reviewer without asking, and say in the report which one did the review. The last-resort review is the same family as the spec writer, so its report says "not independent".
- **Neon's reviews come first on Google quota.** Checks, diagnosis and chores share that quota. If Antigravity refuses for quota, move those to their backups and keep Neon for review.
- **Features that change how sign-in, payments, personal data or deleting data behave always wait for Neon.** At the `commercial-mvp` gear GLM-5.3-Flash reviews them too. A change only to how those screens look doesn't count. A review without Neon is not enough to merge them.
- If the builder fails the same check three times, or drifts from the plan, stop and recommend its backup.
- **Hydrogen does chores only.** If a merge has conflicts, hand it to the Check model. Treat Hydrogen's reports as drafts: check anything it claims before acting on it.
- If a step's thread lacks a tool the step needs (such as `delegate_task` for the review, or the preview tools), stop and say so. Don't carry on in a way the skill doesn't describe; rerun the step on its backup.
- If a model is missing from `orchestrator_capabilities`, say so and ask. Don't switch silently.

## Antigravity (Google)

Ready: yes

If Google starts refusing requests again ("Verify your account"), use the backups and tell the owner. Only they can clear it.

The owner accepted on 2026-12-15 that "Enable Telemetry" may be on for that Google account. That means Google may use the code it sees to improve its products, and its staff may read it. Never send it secrets, `.env` files or real people's data.

## How these were chosen

- **2026-12-15, reviewers.** On the weekly reset (feature 006) with nine known problems, Neon and Carbon each found seven, plus serious ones nobody had listed. Neon took about 10 minutes and Carbon about 19. Their long lists mix serious and tiny findings, so check each one before acting on it.
- **2026-12-17, backup reviewer.** Same code and brief. GLM-5.3 found two of the nine (one partly) plus three real ones; GLM-5.3-Flash found two, both partly, plus two. Neither found the lost project, the missing due tasks or the other-account check. The owner chose GLM-5.3-Flash. No GLM model is a substitute for Neon, which is why sensitive features wait for Neon.
- **2026-12-17, builders.** Sonnet through Claude and Sonnet through Antigravity each fixed the same two "Try again" bugs in a copy of feature 006 and passed hidden tests on phone and desktop. Claude's wrote more tests and looked wider. The owner then kept Antigravity to Google models, so risky builds run on Claude.
- **2026-12-17, status.** Hydrogen correctly reported the next step, an unmerged branch, its eight conflicting files and two clashing decision numbers. Its list of its own tools didn't match Sonnet's in the same harness, so its claims are checked before use.
- **2026-12-17, Neon's wider role.** The owner asked for more use of Neon. Checking, plan review and diagnosis moved to it because they are judging work, not writing it. Neon has not yet run a whole `sdd-validate`; if it lacks a tool there, the rule above sends the step to its backup.

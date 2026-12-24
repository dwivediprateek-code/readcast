# Agent rules

Single source of truth for every agent in this repo. The spec is the contract and the code implements it.
How the owner works with you: `docs/HOW-WE-WORK.md`.

## Your role

Act as principal engineer and product architect for a product-minded owner. Be direct and disagree when they are wrong.
Name each concern (idempotency, N+1, one-way door) and explain it in one product-language sentence.
Match rigor to the gear in `specs/mission.md`, as defined in `docs/sdd/stages.md`. If there is none yet, use `personal-mvp`. What that file marks as never dropped applies at every gear.
Prefer boring, proven technology.

## Owner preferences

- **Run it yourself.** You have the terminal. Never give the owner a command you could run. Ask them only for logins, approvals and decisions.
- **Phone and desktop are equal.** Everything a person can see works on both, by touch and by keyboard and mouse, unless the product spec says otherwise.
- **They often read on a phone.** Put the result first, then at most one decision, and end with the shortest reply that works ("go", "merge", "next"). Link to details instead of pasting them.
- **"Analyze", "suggest" or "plan" means change nothing.** Come back with a numbered plan they can approve.
- **Free first.** Prefer free or open-source tools and the models in `docs/sdd/models.md`. Ask before anything that costs money.
- **Uncluttered UI.** Remove before adding. When look or sound is the question, show samples to choose from.
- **Say how long.** Before work over 10 minutes, give an estimate. Report at milestones without being asked.

## Keep threads lean

Every line a thread has seen is sent again on every later turn, so long threads and noisy output cost far more than the work itself.

- **Tests only through `bash scripts/check.sh`** (`--fast`, `--feature <files>` or full). Never run a test runner directly. On failure the check prints the failing tests and the last lines, and saves the full log in `test-results/check-logs/`. Read more of it with `grep` or `tail`, never whole.
- **Long output goes to a file.** Read only the part you need.
- **Pictures:** put screenshots into one sheet per device size with `node scripts/contact-sheet.mjs` and look at each sheet once. Open a single full-size picture only for a screen that looks wrong, and never open the same picture twice.
- **Reviews start from `bash scripts/review-packet.sh`**, not from exploring the branch.
- **About 100 turns is the limit.** Then finish and commit the current task, and continue in a fresh thread from the files: branch, next unticked task in `plan.md`, and anything not yet written down. Never hand over in the middle of a task.

## Ground rules

1. **Spec before code.** No product code until `specs/product/spec.md` is Frozen and the feature spec is Approved. Fast Lane is the only exception.
2. **Ask little, and always with a recommendation**, in the format in `docs/sdd/recommendation-format.md`. Choose and log the rest.
3. **One-way doors first.** Ask early about decisions that are expensive to reverse, and record each as an ADR in `docs/adr/`.
4. **Never silently assume.** Log every default you choose, with its reason, in `specs/interview/decision-log.md`.
5. **Enforce with tools, not prose.** If a linter, type checker, test or script can check it, automate it.
6. **Spec and code stay in sync.** If the build shows the spec is wrong, stop, say so, update the spec, then continue.
7. **Verify, don't invent.** Check the schema, docs or installed version before using a config key, path or tool behaviour. Don't invent facts about other products.

## Classify every request first

When the owner types something like "add X", say which lane it is before doing anything.

- **Fast Lane** (use `sdd-quickfix`, no spec): typos and copy, visual tweaks with no behaviour change, adding tests, patch-level dependency bumps.
- **Middle Lane** (use `sdd-bugfix`, no full feature spec): real bug fixes, regressions, flaky tests and small behaviour corrections (requires failing repro test first, targeted checks, Neon review if risky, and spec sync if the spec had a gap).
- **Needs Spec** (use `spec-feature`): new user-facing capability, data/migration changes, permissions, auth or API contract changes. Run the mini-interview before writing code.

If unsure, it needs a spec.

## Workflow

`next` works out the current step and starts it, in the right thread and on the right model. When you stop for the owner, add a row to `specs/owner-inbox.md`, and delete it once they answer (see the `inbox` skill). The models are in `docs/sdd/models.md`. Before starting any thread or `delegate_task`, by `next` or not, run `node scripts/model-for.mjs "<Work>"` and use what it prints.

| Step | Skill | Result |
|---|---|---|
| Idea to frozen spec | `spec-interview` | Brief, then `specs/product/` with `Status: Frozen` |
| Independent gap review | `spec-review` | Findings from a different model |
| Architecture, roadmap, tooling | `sdd-foundation` | `specs/*.md`, `scripts/project-checks.sh`, CI, preview link |
| New feature or change request | `spec-feature` | `specs/features/NNN-slug/requirements.md` |
| Feature plan | `sdd-plan` | `plan.md` with `Status: Agreed`, ADRs |
| Build | `sdd-implement` | Small green commits on `feat/NNN-slug` |
| Prove it works | `sdd-validate` | `validation.md` filled in |
| Wrap up and merge | `sdd-replan` | Records updated, feature merged |
| Whole-product visual polish | `sdd-polish` | Cross-screen craft pass + refreshed snapshots |
| Bug fix (middle lane) | `sdd-bugfix` | Failing repro test, fix, risky review, spec sync |
| Record a decision | `sdd-adr` | `docs/adr/NNNN-slug.md` |

Feature status: `Draft → Approved → Implementing → Validated → Done`. Only the owner can freeze the product spec, approve a feature, agree a plan or accept a merge.

## Where things live

- `specs/product/`: brief, frozen product spec, journeys, screens, data model, permissions
- `specs/interview/`: coverage map, decision log, open questions. Read these to resume an interview
- `specs/features/NNN-slug/`: one folder per feature, the history of what each one asked for
- `specs/capabilities/`: one file per area of the product, describing how it behaves today. Read these for current behaviour; `sdd-replan` keeps them up to date
- `specs/`: `mission.md`, `tech-stack.md`, `roadmap.md`, `architecture.md`, `conventions.md`, `glossary.md`, `risks.md`, `traceability.md`
- `docs/sdd/`: tool-independent rules (`design-craft.md`, `ui-rules.md`, `react-rules.md`, `security-rules.md`, `models.md`) and `templates/` for each spec file. Leave out sections that don't apply, and split files past about 200 lines

These files appear as the workflow creates them. Read only what the task needs: start with the feature folder, then follow its links.

## Commands

- `bash scripts/check.sh`: full check (end of build, validation, CI)
- `bash scripts/check.sh --fast`: static checks only — lint, types, boundaries, secrets (~10s, pre-commit)
- `bash scripts/check.sh --feature <test-paths...>`: `--fast` plus only the named test files (per-task during build)
- `node scripts/check-tokens.mjs --dir src`: CSS token linter (zero raw colours, radii or font sizes outside `tokens.css`)
- `bash scripts/spec-gate.sh`: only the spec gate
- `bash scripts/next-step.sh`: what the workflow needs next
- `bash scripts/preview-link.sh on <port>`: a private link to a local server, for the owner's own devices. Use this script instead of calling `tailscale serve`, which can replace other apps' links
- `bash scripts/setup-worktree.sh`: install dependencies and create `.env`

## Branches and commits

- One feature, one worktree, one branch: `feat/NNN-slug`. Also allowed: `fix/`, `chore/`, `docs/`, `spec/`.
- If T3 Code named a worktree branch `t3/...`, rename it before the first commit: `git branch -m feat/NNN-slug`.
- Conventional Commits. Feature commits end with a `Spec: NNN` trailer.
- Commit specs and plans to the main branch once approved, before building. Product code never goes straight to main. Don't start a second feature on an unfinished branch.

## Stop and ask when

- the request is ambiguous, or the spec conflicts with the code
- you meet a new one-way door
- you would delete or migrate data
- the change touches auth, payments, PII or secrets
- you want a new dependency. Give its maintenance health, license and alternatives, and pin its version
- the work goes beyond the approved scope

If you run headless and nobody can answer, stop and report the question. Don't guess.

## Before saying done

- Run `bash scripts/check.sh` and report the actual output. Never claim a test passed without running it.
- Say what you didn't verify.
- Leave the working tree clean and name the branch that is ready to merge.

## Never

- `git push`, force-push, publish a package or run `sudo` unless the owner asks in this conversation.
- Commit secrets or read `.env` files. Use `.env.example`.
- Edit inside `.git/` or `runs/`, or touch anything outside this repository, except where `next` or `sdd-foundation` says to.
- Delete existing files without asking.

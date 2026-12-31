# How we work

The owner's guide to building products with agents in T3 Code. The agents' rules are in [AGENTS.md](../AGENTS.md).

## Start a product

Open a thread in the **Sandbox** project (the master kit) and type `$next` with one line about your idea:

> $next An app that helps parents plan school lunches from what's in the fridge

The agent creates the project, adds this kit, and opens an interview thread there. Use a thread in Full access, because T3 Code only lets those create projects.

## From idea to working product

You can type `$next` at any point. It reads where the project is and opens the right thread on the right model.

| Step | What you get | What you reply |
|---|---|---|
| 1. Brief | One page about the product, with 3–5 questions | `go`, or what to change |
| 2. Spec | What version 1 does, and the choices that are hard to undo | `freeze` |
| 3. Foundation | The tech, the build order, then a private preview link | `go` |
| 4. Feature | What a person will be able to do (for a new screen, three looks to try on your phone), then how it will be built | `go`, or the look you pick (`B`) |
| 5. Build | Nothing to do. A cheaper model builds it | `next` |
| 6. Try it | A link that works on your phone and desktop, and up to five things to try | `merge`, or what's wrong |
| 7. Repeat | The recommended next feature | `next` |

Nobody else can make four of those decisions: freezing the spec, approving a feature, agreeing its plan, and merging.

**Two things worth your time:** read the "You're locking in" list before you freeze, and try each feature yourself before you merge. Elsewhere, replying `go` is fine.

## Other things you can type

| Type | When |
|---|---|
| `$spec-feature add reminders` | You want something new or different |
| `$sdd-bugfix` | A real bug, regression or flaky test (middle lane: a check that fails on the bug first, then the cause, then the fix) |
| `$sdd-quickfix` | Typos, copy and tiny changes that don't alter behaviour |
| `$sdd-polish` | Pre-launch whole-product visual and micro-interaction cohesion pass |
| `$spec-review` | You want another model to look for gaps in a spec |
| `$sdd-adr` | You want a decision recorded |
| "What's on me?" | You want one list of what waits for you, in every project |
| "Checked my iPhone on the site, all good" | You did the waiting device checks: one reply clears them all |
| `$next unattended: build the next 3 features, stop by 7:00` | You will be away or asleep (below) |

## Unattended mode

Work goes on without you, one step at a time, up to the limit you set. Approve the feature specs before you leave, or say the run may approve them. Where it would have asked you, it takes the recommended option and logs it. It merges only into the main branch on this computer. It never pushes, goes live, creates accounts or spends money, and it stops when the same step keeps failing. You come back to a short report: what is done, decisions worth your look, what only you can do, and what went wrong.

## Phone and desktop

Every feature says which devices it covers, normally both. It isn't finished until it has been used by touch at phone size and by keyboard and mouse at desktop size. The first feature must already work on both.

The preview link uses Tailscale, so it opens only on your own signed-in devices. It works while this computer and the app are running. Tests use a simulated phone, so your own phone is still the real check.

## Models

[docs/sdd/models.md](sdd/models.md) sets which model plans, builds and reviews. Change it there and every skill follows. The reviewer always comes from a different model family from the planner and the builder.

## Permissions

New threads open with the same permissions as the thread you're in. Full access suits this workflow, because it keeps moving without asking you. These protect you when it does:

- each feature is built in its own worktree and branch, away from the main version
- a `feat/` branch fails its checks until the spec is frozen, the feature approved and the plan agreed
- nothing is pushed online unless you ask
- the agent stops for deletions, money, logins, personal data and anything outside the approved scope

The last two are instructions, not locks. Use Supervised when a thread can reach live accounts or data you can't replace.

## Threads

Each phase gets a fresh thread, because long chats lose details. Every phase reads the written specs instead, so anything that matters belongs in a file.

## Agents and where they read from

| Agent | Rules | Skills |
|---|---|---|
| Claude Code | `CLAUDE.md` → `AGENTS.md` + `docs/sdd/*.md` | `.claude/skills/`, linked to `.agents/skills/` |
| OpenCode | `AGENTS.md` + `docs/sdd/*.md` | `.agents/skills/` |
| Antigravity | `AGENTS.md` + `docs/sdd/*.md` (explicit paths in skills) | `.agents/skills/` |

Edit skills in `.agents/skills/` and rules in `docs/sdd/` only. To sync kit updates into an existing product repo, run `bash scripts/sdd-sync.sh ~/Code/<product>` from `~/Code/sandbox`. If a new skill doesn't show up under `$`, use **Restart agent session** in the command palette.

## What the checks do and don't cover

`bash scripts/check.sh` is the one command that the agents, the hooks and CI run, in three speeds:

- `--fast` (~10s, pre-commit): spec gate, spec format, formatting, lint, types, boundaries, secrets, token and file size checks.
- `--feature <tests>` (~30–60s, per task while building): `--fast` plus only the test files for the current task.
- Full (end of build, validation and CI): everything, with 2 primary browsers locally and all 4 in parallel CI shards.
- Formatting, design-system checks (tokens, contrast, visual snapshots), types, tests and security checks arrive with the foundation, because they depend on the tech. Until then `feat/` branches fail.
- **Spec format.** Every check starts with `scripts/check-specs.mjs`: each criterion needs Given, When and Then, ids must be unique and real, and once `specs/capabilities/` exists every criterion of a finished feature must appear in a capability file. Those files say how each area of the product behaves today, so agents read one file instead of every old feature.
- **Records agree with git.** On the main branch, a feature merged into main must say `Status: Done`, or carry a `Waiting for owner:` line naming what is left (such as a check on your own phone). Otherwise the check fails.
- **Features stay apart.** A feature branch takes in only the main branch. Merging another feature's branch into it fails the spec gate, because then neither can be checked or dropped alone. Decisions made on a feature branch are numbered `D-014-1`, `D-014-2`, so two branches never clash.
- **Your inbox.** Say "what's on me?" in any thread: the `inbox` skill lists what waits for you across every project and thread, most urgent first, and settles finished threads. Each project keeps `specs/owner-inbox.md`, where a thread adds a row when it stops for you and deletes it when you answer. A digest runs at 9:00 and 21:00.
- **One full check at a time.** A full `check.sh` waits for any other full check on the same computer and names it, because browser suites fill every core and two at once time out. `--fast` and `--feature` never wait. Every browser engine runs once per feature, in `sdd-validate`; builds use the usual two.
- **Pick the look first.** A new screen starts as three clearly different throwaway versions on the real page. You pick one on your phone before the feature is approved, and the design review grades the build against your pick.
- **Tests wait for states.** `docs/sdd/test-rules.md` says where tests go and what makes one worth keeping. `check.sh` fails on new fixed sleeps in tests; old ones sit in `scripts/baselines/test-waits.json` and may only go away. Bugs and flaky tests follow `docs/sdd/debugging.md`: a check that goes red on the bug comes before any theory.
- **Tests follow the spec.** When a feature removes a criterion (`Removes AC-x.y`), its tests go too: the check fails once that feature lands if a test still names it.
- **Light records.** The main decision log holds product-level decisions; each feature keeps its own in `decisions.md`. `validation.md` stays short. Pictures in a feature folder stay under 500 KB, and screenshots go in `test-results/`.
- **Own test ports.** `check.sh` gives each checkout its own pair of test ports (`TEST_PORT`, `TEST_PORT_2`), so a build and planning can both run the full check at once.
- **Kit releases.** The kit lives in `~/Code/sandbox` and its private GitHub copy. Each project records its kit version in `.sdd-kit.json`. Say "release the kit" in a Sandbox thread: one command checks the kit, updates every project on its own branch, runs each quick check, merges and pushes. The inbox tells you when a release is waiting. Changing the kit: `docs/KIT.md` in the kit.
- **One model table.** The kit owns `docs/sdd/models.md` and copies it to every project. Agents look a model up with `node scripts/model-for.mjs "<Work>"` each time they start a thread. `--backup` gives the one to use when it fails. A project's exceptions go in `docs/sdd/models-local.md`.
- **Baselines.** An existing product adopts the token and file size checks with a baseline in `scripts/baselines/`. Old problems pass, new ones fail, and the numbers only go down. Raising one needs your yes.
- The gate reads status lines in files. It stops accidents, not an agent that edits the status, so glance at spec changes when you review.

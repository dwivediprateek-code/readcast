---
name: sdd-foundation
description: Turn a frozen product spec into architecture, roadmap, feature specs, working project tooling and a private preview link. Use once after the spec is frozen and before the first feature is built, or when scripts/project-checks.sh is missing.
---

# Foundation

Requires `Status: Frozen` in `specs/product/spec.md`. If it isn't, stop and point to `spec-interview`.
Do part A, stop for one approval, then do all of part B yourself. Work on a `chore/foundation` branch.

## A. Buildable plan

Write these from the frozen spec. Leave out anything that doesn't apply.

- `specs/mission.md`: purpose, audience, the gear (`Gear: prototype`, `personal-mvp` or `commercial-mvp`, from `docs/sdd/stages.md`, chosen with the data model and logged in the decision log), definition of done for v1
- `specs/tech-stack.md`: each choice with why, what was rejected, and a pinned version you have checked exists
- `specs/architecture.md`: system context, modules, dependency direction, where state lives, third-party boundaries, one Mermaid diagram
- `specs/conventions.md`: naming, folder layout, and error, logging and testing patterns, each with a good and a bad example
- `specs/glossary.md`: one name per concept, used the same in specs, code, database, API and UI
- `specs/risks.md`: risks and tech debt
- `specs/roadmap.md`: phases, naming every feature by its `NNN-slug` folder in build order. The launch item includes the one real screen reader check, if the gear has it
- `docs/adr/`: one ADR per one-way door in the decision log (`sdd-adr`)
- `specs/features/NNN-slug/requirements.md` for each roadmap item, `Status: Draft`
- `specs/traceability.md`: every R-NNN maps to a feature, or is marked Deferred
- `CHANGELOG.md`

**Feature 001 must be usable.** It is the smallest thing the owner can open and use on every device the product spec names, normally both phone and desktop. If it only works with a keyboard, or only by touch, it is cut wrong. Never leave a device for a later feature.

Send the owner the stack, the roadmap, the one-way doors and everything you need a yes for, in one message: installs outside the repo, accounts, anything paid, and whether to create a private GitHub repo. They can reply "go".

## B. Tooling, done by you

Verify each tool's current setup in its own docs. Set up only what `docs/sdd/stages.md` turns on for the chosen gear, plus everything it marks as never dropped.

1. Formatter, strict linter (including Biome `noExcessiveCognitiveComplexity` at 15 for new projects), a file size check (`node scripts/check-file-size.mjs --dir src --max 350`, tests excluded), strict type checking, test runner, architecture boundary check, secret scan and dependency audit.
2. **Design System starter, live `/design` gallery & visual guardrails (before Feature 001):**
   - Read `docs/sdd/design-craft.md`, `docs/sdd/react-rules.md` and `specs/product/design-system.md`.
   - Full three-layer `tokens.css` (primitive → semantic → component, light and dark, type scale, 4/8px spacing, radii, elevation, focus ring, reduced-motion).
   - Shared app shell and locked core UI primitives in `src/web/ui/` (prefer battle-tested headless accessible libraries like Radix UI / Base UI / React Aria for dialogs, menus, switches and popovers) plus a dev-only **`/design` Component Gallery** route showing every primitive in every state (default, hover, focus, active, disabled, loading, empty, error) on phone and desktop, light and dark.
   - Automated **CSS token check** (`node scripts/check-tokens.mjs --dir src` wired into `--fast`, like the file size check) and **WCAG AA contrast check** (≥4.5:1 in light and dark). When adding these to an existing product, write a baseline with `--baseline scripts/baselines/<check>.json --write-baseline` and commit it: old problems pass, new ones fail, and the numbers only go down.
   - **Playwright screenshot tests** for `/design` and the shell (phone and desktop, light and dark). Run them on one engine (Chromium, with phone emulation for the phone) in their own two projects, which every other browser project ignores. Run and update them only inside the official Playwright Docker image pinned to the installed Playwright version, both locally and in their own CI job outside the shards, so the pixels match everywhere. A baseline is updated only with the owner's approval recorded in `validation.md`.
   - **Live Design Approval gate:** open the preview link on phone and desktop, verify the live shell and `/design` gallery, and get the owner's `go` on the real running look before starting Feature 001 (`Status: Approved` in `specs/product/design-system.md`).
3. **Tiered browser & unit tests:**
   - Pin `TZ=UTC` inside the test runner scripts so local machine time zones never flake date tests.
   - Playwright runs **2 primary engines locally** (phone with touch + desktop with keyboard and mouse) with `retries: 1` (and logs flaky tests so they get fixed instead of throwing away a full run). Run the full 4-browser compatibility matrix when `PW_ALL_BROWSERS=1` or `CI=true`.
4. `scripts/project-checks.sh` supports three tiers and exits non-zero on any failure (`scripts/check.sh` passes flags straight to it). Each step prints one line when it passes. When it fails, it prints the failing test names and the last 40 lines, and saves the full log in `test-results/check-logs/`, so agents never read a whole log. Use a quiet test reporter locally (Playwright `dot`):
   - `--fast` (~10s, pre-commit): format, lint, types, boundaries, secrets, token/word checks — no DB, browser or network.
   - `--feature <test-paths...>` (~30–60s, per-task in `sdd-implement`): `--fast` plus only the unit, server and browser test files listed.
   - default (full): everything, full Vitest + Playwright suite (2 engines locally, all 4 in CI) and dependency audit.
5. Git hooks: `--fast` before commit, and a commit-message check for Conventional Commits with a `Spec: NNN` trailer on `feat/` branches. Block direct commits of product code to the main branch, because the spec gate only covers `feat/` branches.
6. CI that runs `bash scripts/check.sh --fast`, unit/server tests, and **parallel sharded Playwright jobs** (4+ shards across all 4 browser engines) so CI finishes in ~10–15 minutes instead of an hour.
7. `.env.example` with every variable and no real values.
8. `t3.json`: add Dev (with `previewUrl` and `stopOnSettle`) and Test. Keep exactly one `runOnWorktreeCreate` script, because T3 Code runs only the first. Never put secrets in it.
9. **Preview link:** start the app, run `bash scripts/preview-link.sh on <port>`, and load the link it prints. Dev servers often reject unknown host names, so allow that host if needed. The link works on the owner's devices signed in to Tailscale, and is never public. Record the port and link in `docs/PREVIEW.md`.
10. If headless OpenCode runs need a command that `opencode.jsonc` denies, ask before loosening it.

Prove the checks work: make one deliberate failure per tool, see it fail, then revert it.

## C. Finish without handing back chores

Once part A is approved, do these yourself:

- merge `chore/foundation` into the main branch when the check is green
- import the actions into T3 Code with `t3_project_update`
- if they said yes to GitHub, create the private repo, push, and watch the first CI run
- for a password or login only they can give, use `request_secret` or give them the one link to approve

Then report the preview link, what the check covers and anything that isn't proven. End with: reply **next** to start the first feature.

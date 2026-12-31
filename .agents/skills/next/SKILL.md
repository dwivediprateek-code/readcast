---
name: next
description: Work out the next step of the product workflow and start it in the right thread with the right model. Use when the owner says "next", "continue the project", "what now" or "start a new product", or gives a new product idea in the master kit. Also when they will be away and want work to go on unattended. In the master kit also "release the kit".
---

# Next

## 1. Find the step

Run `bash scripts/next-step.sh`. It prints `step`, `feature`, `branch` and `reason` from the status lines in `specs/`.
If `reason` lists features waiting for the owner, say so before suggesting something new: those checks may matter more. If the step doesn't match what you know, such as a reordered roadmap or a blocked feature, say why and recommend the right step instead.

If this checkout has uncommitted changes the next step needs, settle those first. A new worktree contains only committed files.

## 2. Start it

The owner asking for "next" is their OK to open a thread. Tell them in one line what you're starting and why.

- **Same thread**, if the step is `sdd-plan` straight after `spec-feature`, or `sdd-replan` straight after `sdd-validate`. Just follow that skill.
- **New thread**, for everything else, with `t3_thread_launch` (strictly one feature per `sdd-implement` build thread — never reuse a previous feature's build thread):

| Step | `workspaceStrategy` |
|---|---|
| `spec-interview`, `sdd-foundation`, `spec-feature`, `sdd-plan` | `{type: "root"}` |
| `sdd-implement`, new branch | `{type: "worktree", branch: <branch>, baseRef: <local main branch>, startFromOrigin: false}` |
| `sdd-implement` on an existing branch, `sdd-validate`, `sdd-replan` | `{type: "existing_worktree", worktreePath: <from git worktree list>}` |

  - `modelSelection`: what `node scripts/model-for.mjs "<Work row for this step>"` prints now, as `{instanceId, model, options}`. Never a model from memory. If that model fails or is out of quota, add `--backup`
  - `title`: feature number, name and step, such as "003 Sharing: build"
  - `message`: `Use the <step> skill for feature <feature>.` Add anything the owner just said that isn't in a file yet
  - `clientRequestId`: one per launch, reused on a retry

Give the owner the thread's `link`, and say what will come back to them and when. Don't do the step in this thread as well.

If `t3_thread_launch` is missing or refused, say so and tell them what to type in a fresh thread instead.

## Unattended mode

If the owner says "unattended", or that they will be away or asleep and want the work run without them, copy `docs/sdd/templates/unattended-run.md` to `specs/unattended-run.md`, fill it in (their exact words, the order, the limit), commit it, and become its coordinator. Ask before they go for anything the template says they approve first: the specs, and the limit. Then follow the file.

## 3. New product (step is `new-product`)

Only in the master kit. You need a one-line idea. If there isn't one, ask for it and nothing else.

1. Pick a short folder name and create `~/Code/<name>` with `git init -b main`. If the folder exists, stop and ask.
2. Run `bash scripts/sdd-init.sh ~/Code/<name>` and commit the kit there.
3. Register it with `t3_project_create`, passing the `scripts` from its `t3.json` with an `id` for each.
4. Launch a thread in that project with `t3_thread_launch`, using the "Think and judge" model. Message: `Use the spec-interview skill. The idea, in the owner's words: "..."`

If T3 Code refuses step 3, that needs a Full access thread. Say so.

## Release the kit (master kit only)

When the owner says "release the kit": run `bash scripts/sdd-release.sh --dry-run`, then `bash scripts/sdd-release.sh --push`, and reply with its lines. A project that stops (a kit file edited in the project, or a failing check) keeps its branch: say what it needs. Changing the kit itself follows `docs/KIT.md`.

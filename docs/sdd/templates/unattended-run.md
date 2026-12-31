# Unattended run

Started YYYY-MM-DD (D-NNN). Ends at the first of: the order below is finished, **LIMIT** hours have passed, or a stop rule below fires. Then write the morning report and delete this file.

**The owner's words:** "…" (copy them exactly, typing slips corrected)

**Limit:** at most N features, or until HH:MM. **Coordinator thread:** `<thread id>`. **Watchdog:** `<scheduled task id>`.

## Before the owner leaves

- **The owner approves the specs.** Every feature in the order has `Status: Approved`, or the owner wrote above that the run may approve specs. If they did, each spec the run approves is listed first in the morning report.
- Each feature has a Work row and model, looked up with `node scripts/model-for.mjs`.

## What changes

- **Nobody is there to answer.** Where a skill says to ask, wait for a yes, or end with "reply next" or "reply merge", take the recommended option, log it in the feature's `decisions.md` as `Agent default, unattended run (D-NNN)`, and carry on. This covers agreeing plans and merging into the local main branch.
- **The rest of the process stays.** Spec before code, failing test first, the independent review, `scripts/check.sh`, honest records. Never weaken, skip or delete a check to keep moving.
- **One thread does one step, then reports and ends.** Only the coordinator launches threads.

## Every thread

- Do only the step you were given. `delegate_task` is fine where a skill calls for it. Take every model from `node scripts/model-for.mjs`, and its backup with `--backup`.
- **Your very last action:** send a short report with `t3_thread_send`, mode `auto`, to the coordinator thread above: status, head commit, final check output, decisions logged, anything not done or for the owner. Send it once, also when you are stuck.
- **Planning threads** work on the main branch and change only `specs/`, `docs/` and `CHANGELOG.md`. Commit before ending.
- **Build threads** follow `sdd-implement` to the end in their own worktree. A feature branch takes in only main, never another feature's branch.
- **Validation threads** follow `sdd-validate` with the records on the branch.
- Decision numbers on a feature branch are `D-<feature>-<n>`.
- Test ports come from `check.sh` per checkout; don't hard-code them. Full checks queue on this computer, so a full check may wait for another; that is normal.
- Every browser engine (`PW_ALL_BROWSERS=1`) runs once per feature, in validation.

## The coordinator

- Keeps the state here, in "Progress", after every report: step, thread link, head commit, result.
- **Starts afresh every 4 features:** launch a new coordinator thread (Think and judge) with "Use specs/unattended-run.md, continue from Progress", move the coordinator id above, and end. A long thread costs more and forgets.
- **Watchdog:** at the start, schedule a check every 30 minutes (`schedule_task`) with the message "Read specs/unattended-run.md. If Progress hasn't changed in 45 minutes, read the running step's thread: restart it on its backup if it failed, or send it a nudge if it is waiting. Never start a second copy of a step." Delete the schedule when the run ends.

## Stop rules

Stop the run, write the morning report and wait for the owner when:

- the same step fails twice on its backup,
- a fix would need a check weakened, a spec changed in a way the owner hasn't seen, or a file this project doesn't own touched,
- quota refuses on both the model and its backup.

A feature whose look check (`spec-feature` step 8) has no pick yet doesn't stop the run: build the three versions, add an inbox row with the preview link, and go on to the next feature.

## What the owner has not approved

Prepare these as far as possible, then list them in the morning report. Don't do them.

- Going public, attaching a domain, uploading, or changing DNS or any live setting. Only the owner says "launch".
- Pushing to GitHub.
- Signing in to or creating any account, adding keys, sending real email, or anything that costs money.
- Ticking a launch item for the owner, or saying their devices passed.
- New words about the owner, their employer or real people.
- Deleting files or data this project doesn't own.

## Evidence that has to wait

Criteria that need the owner or a live account: write "waiting for the owner" in `validation.md`, never "pass". Such a feature may be merged; it keeps its status with a `Waiting for owner:` line (see `sdd-replan`).

## Order

001, 002, …

## Progress

| When | Step | Thread | Head | Result |
|---|---|---|---|---|

## Morning report

Write it last, in this order, in plain words, short:

1. **What is done**, and the preview link.
2. **Decisions worth your look:** the 3 to 5 agent defaults that change what a person sees, says or risks (specs approved by the run first). Link each `D-` entry. The rest are listed by number only.
3. **What only you can do**, one line each, with how long it takes.
4. **What went wrong** and what was done about it.

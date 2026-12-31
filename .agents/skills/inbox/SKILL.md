---
name: inbox
description: List everything waiting for the owner across all projects and threads, most urgent first, and record the device or account checks they report done. Use when the owner asks "what's on me", "what's pending", "my actions", "inbox", says something like "checked my iPhone on the site, all good", or in the scheduled digest.
---

# Owner inbox

Change nothing, except settling threads as in step 3 and recording checks the owner says they did (below).

1. **Files and git.** Run `node ~/Code/sandbox/scripts/owner-inbox.mjs --json` (add `--health` on Sundays, or when asked for a health check: it also runs each dependency audit and finds old worktrees). It reads every project in `~/.config/sdd-kit/projects.txt`: each `specs/owner-inbox.md`, open questions, `Waiting for owner:` lines, branches never merged, uncommitted work on main, commits not pushed, and whether the project is behind the kit.
2. **Threads.** Call `t3_thread_list` with `allProjects: true`, `settled: false` and `limit: 25` (larger pages are too big to read), and page with `cursor` until threads are older than 14 days. Skip subagents (`relationshipToParent` set); they belong to their parent. A thread needs the owner if any of these holds:
   - it has a pending request (`pendingRequestCount` > 0) or its status is `waiting`;
   - it is `completed` or `interrupted` and its last message (`t3_thread_read`, `limit: 1`) asks the owner something, or ends with "reply …";
   - it is `failed`.
   Read only the last message of each candidate: `t3_thread_read` with `limit: 1`, `runLimit: 1`, `maxCharsPerItem: 600`. Don't read whole threads. A thread for a feature step ("NNN Name: build") whose feature is merged or Done asks for nothing; skip the read.
3. **Tidy as you go.** A `completed` thread whose last message asks for nothing, and whose work is merged or recorded, is finished: settle it with `t3_thread_organize` (`settle`). Never settle a running, waiting or failed thread, or one that asks the owner something. Count what you settled.
4. **Join and rank.** Merge items about the same thing (an inbox row and the thread that wrote it are one item). Drop records that are plainly out of date, for example a question the decision log has answered, and say which records need fixing. Rank:
   1. something blocked until the owner answers (a thread waiting, a merge, a yes);
   2. a live problem (a failed thread, a live site check, a failing dependency audit);
   3. checks on the owner's devices or accounts, joined into one item per project and device ("on your iPhone: 014, 015, 016"), so one reply can clear them;
   4. upkeep: a kit release waiting, commits not pushed, old branches and worktrees, uncommitted work, old questions.
5. **Reply** with the list, at most 12 items, grouped by those four headings. One line each: project, what to do, about how long, and the thread's `link` (or the file's absolute path). Say what you settled, and which records are out of date. If nothing waits, say "Nothing is waiting for you."

## When the owner reports checks done

One reply can clear many features. For the project and the device or account they name:

1. Find every feature with a `Waiting for owner:` line that covers it, and read what waits in its `validation.md` ("Waiting for the owner", or the rows under "Device checks" and "Not verified").
2. Record only what they said: mark those rows passed with the date and how, such as "owner, on their iPhone", and take them out of the waiting lists. An iPhone check says nothing about a screen reader, a real account or another device. If it isn't clear which project or check they mean, ask.
3. Nothing left for a feature: delete its `Waiting for owner:` line and set `Status: Done`. Something left: shorten the line to that. Update `specs/owner-inbox.md` the same way.
4. Run `bash scripts/check.sh --fast`, and make one commit per project on its main branch. Say in one line what is cleared and what still waits.

If they report a problem, leave that feature waiting and start `sdd-bugfix`.

## Keeping the inbox true (every thread, every project)

- **When you stop for the owner** (a question, a yes, a merge, something on their devices or accounts), add one row to `specs/owner-inbox.md` (from `docs/sdd/templates/owner-inbox.md` if it doesn't exist): date, what they need to do, about how long, and your thread's title. Commit it with your other changes.
- **When they answer**, delete the row in the same commit as the work their answer unblocks.

# Debugging

For a bug, a flaky test, a slow page, or a check that fails for a reason you can't see. Adapted from mattpocock/skills (MIT): `diagnosing-bugs`.

1. **Build a red check first.** One command that goes red on this exact symptom, runs in seconds, gives the same answer every run, and needs nobody. In order of preference: a failing test at the closest seam, a `curl` against the running app, a browser script, a replay of a saved request, a tiny harness. Run it and keep its output. Reading code to form a theory comes after this command exists.
2. **Flaky?** Raise the failure rate until it is debuggable: run it 20–100 times, in parallel, under load (`stress`, a second check), with timing windows narrowed. Write down the rate.
3. **Shrink it.** Cut inputs, steps and setup one at a time, rerunning after each cut, until every remaining part is needed for red.
4. **List 3–5 causes**, ranked, each with a prediction: "if X, then changing Y makes it pass". Put the list in the thread before testing any of them.
5. **Probe one prediction at a time.** Tag every temporary log line `[DEBUG-xxxx]` with one random tag per bug. For slowness, measure a baseline first, then compare.
6. **Fix at the cause.** The shrunk case becomes the regression test, written failing first, at a seam where the real bug happens. If no such seam exists, say so in the report: that is an architecture finding.
7. **Clean up.** Rerun step 1's command on the original case, then `grep` the tag until nothing is left, delete throwaway files, and put the confirmed cause in the commit message.

If you can't build a red check, stop and say what you tried and what would make it possible (access, a log, a recording).

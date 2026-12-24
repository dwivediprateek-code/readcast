# Morning report: overnight bug hunt, 2026-12-24

**Verdict: safe to merge once you've had a look.** 17 bugs found: 14 fixed, 1 mitigated (BUG-013), 2 small ones logged for you (BUG-011, BUG-014). The full check is green (see Results). Production was never touched: work ran in its own worktree, with its own dev server (port 18765) and dummy data.
**Biggest risk:** BUG-013. Two devices editing the same script can still overwrite each other's edits if both windows are open on screen at once. The overnight change covers the usual case (you come back to a tab that was in the background). The real fix needs your decision (below).

Branch `fix/overnight-bugfix-2026-12-24`. The repo's spec gate rejects `overnight/...`, so it uses `fix/`. Worktree: `~/.t3/worktrees/pdf-podcast/overnight-bugfix-2026-12-24`. Not pushed, not merged.

## Counts

| Severity | Found | Fixed | Left |
|---|---|---|---|
| P0 | 0 | 0 | 0 |
| P1 | 2 | 1 | 1 mitigated (BUG-013) |
| P2 | 6 | 6 | 0 |
| P3 | 9 | 7 | 2 logged (BUG-011, BUG-014) |

Full list with repro steps and causes: [BUGS.md](BUGS.md).

## Top fixes in plain English

1. **Scripts saved by Windows apps lost their first line** (BUG-006, P1). Notepad and Word put an invisible marker at the start of a file. Readcast didn't see the first `Alex:`, so it dropped that line and swapped the hosts. Files are now read without the marker, and non-UTF-8 files no longer show "Caf�" (BUG-007).
2. **Phone and desktop editing the same script** (BUG-013, P1, mitigated). An open desktop tab silently saved its old copy over edits made on the phone. Now a tab you come back to reloads the script first.
3. **Stop took over two minutes** on a long word-for-word recording (BUG-017). It now stops within about a second.
4. **Double-tapping Record** showed "This episode is already working." for your own tap (BUG-010). The second tap is now ignored.
5. **A damaged PDF** answered with a server error, and members were told to "ask the owner" (BUG-003). It now says the file couldn't be opened.
6. **A crafted pace of "nan"** broke the episode page for good (BUG-004). The server now checks pace (0.8× to 1.3×) and voices itself, and the page reports an unreadable answer instead of crashing (BUG-005).
7. Smaller ones:
   - empty files are refused like empty pasted text (BUG-008);
   - "came out of this link" no longer appears for files or pasted text (BUG-009);
   - Space no longer plays audio behind the Change password dialog (BUG-015);
   - a missing episode explains itself (BUG-016);
   - the app's buttons are named with the words they show, as the share page already does (BUG-002).

## Before and after

| | Before | After |
|---|---|---|
| BUG-001: phone player row, −15/+15 split across rows | ![](docs/overnight-2026-12-24/bug-001-before.png) | ![](docs/overnight-2026-12-24/bug-001-after.png) |
| BUG-012: phone source row, title squeezed to 132 px | ![](docs/overnight-2026-12-24/bug-012-before.png) | ![](docs/overnight-2026-12-24/bug-012-after.png) |
| BUG-016: missing episode | ![](docs/overnight-2026-12-24/bug-016-before.png) | ![](docs/overnight-2026-12-24/bug-016-after.png) |

## Results: baseline vs final

| Check | Baseline (master `b0cfe8e`) | Final (`8c3f74c` + records) |
|---|---|---|
| `bash scripts/check.sh` (spec gate, syntax, secrets, tokens, file size, unit tests, browser tests on desktop Chrome, desktop Safari and phone) | ok, 7 m 57 s | ok: spec gate, syntax, secrets, tokens, file size, unit tests, browser tests all pass |
| Visual tour: 375/768/1024/1440/2560, light and dark, every screen | no overflow; only expected 404s | same, no new console errors |

There is no separate linter or type checker in this repo; `check.sh` is the whole gate. New tests:
- `tests/test_ingest_text.py`, `tests/test_extract_errors.py`, `tests/test_render_inputs.py`, `tests/test_stop_in_line.py`
- `e2e/api-answers.spec.mjs` (5 browser tests × 3 devices)

Each test was seen failing before its fix and passing after.

## Judgement calls

- **Branch name** is `fix/…` rather than `overnight/…`, because the repo's gate refuses anything else.
- **Pace:** a pace outside 0.8×–1.3× is clamped (speech already did that), and a non-number is refused with 400. Refusing out-of-range values could break a phone that remembered an old value.
- **PDFs:** pdftotext exit 1 (damaged, password-protected, not a PDF) and exit 3 (copying forbidden) now count as the file's fault. Other exits stay owner-only errors.
- **Text files:** a file that isn't UTF-8 is read as Windows-1252.
- **Commits:** BUG-006/007 and BUG-008/009 share a commit each, because each pair has the same function and cause.
- **BUG-013** got a client-only mitigation, with no API change.
- **Pasted text:** short pasted text no longer gets a "short" warning (you chose to paste it). Short files say "Almost no text came out of this file."
- **Not bugs:** the beforeunload "Leave site?" prompt when reloading with unsaved typing was left as is (correct behaviour). The "Untitled script" title for pasted scripts is deliberate.

## Needs Prateek

1. **BUG-013: version check on script saves.** I recommend that `PUT /script` carry the version the draft came from. The server answers 409 if the script moved, and the page says "This script changed on another device" while keeping your text on screen to copy. This is an API change, so it needs a small feature spec. Reply "spec it" or "skip".
2. **BUG-011: Delete uses the browser's own confirm box,** while every other confirmation is an in-app dialog. I recommend leaving it: it's reliable on every phone. Reply "leave" or "match".
3. **BUG-014: typed `[laughs]` vanishes after a reload** (stage directions are stripped on save). I recommend a one-line hint under the editor, "Words in [brackets] are not spoken." Reply "hint" or "leave".
4. **Records:** run `sdd-replan` (or tell me to) so `specs/capabilities/writing.md` notes the new behaviours: empty files refused, pace checked, Stop within a line.

## Not tested, and why

- **LLM script writing, rewrites and Suggest topics** were not run live, because they spend your OpenCode/Grok quota. They're covered only by the existing mocked tests.
- **YouTube and web-page import:** network fetches; only the URL checks were probed.
- **Real phones and Firefox:** not run. Chromium and WebKit emulation only (the suite's three projects plus my tour).
- **Production, the Cloudflare tunnel, and real episodes:** deliberately untouched.
- **Slow or failed network** beyond the existing tests: not simulated.
- **No independent (Neon) code review** of the riskier changes (BUG-013, BUG-017), which `sdd-bugfix` asks for on risky fixes. Worth one before merging.
- **Stop rule not fully met:** the last pass still found a P2 (BUG-017, fixed). I stopped there because the thread reached its length limit, not because a clean pass came back empty.

## Commands

```bash
cd ~/.t3/worktrees/pdf-podcast/overnight-bugfix-2026-12-24
git log --oneline master..HEAD           # the 15 commits
git diff master...HEAD -- src            # product code only
bash scripts/check.sh                    # the full gate (~8 min)
# merge (or just reply "merge"):
git -C ~/Code/pdf-podcast merge --no-ff fix/overnight-bugfix-2026-12-24
# roll back one fix after merging:
git revert <commit from BUGS.md>
# throw the whole branch away:
git worktree remove ~/.t3/worktrees/pdf-podcast/overnight-bugfix-2026-12-24 && git -C ~/Code/pdf-podcast branch -D fix/overnight-bugfix-2026-12-24
```

Production keeps running the old code until you restart it after a merge.

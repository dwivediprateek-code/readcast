# Overnight bug hunt, 2026-12-25

Branch `overnight/bugfix-2026-12-25`, worktree `/home/prateekdwivedi/.t3/worktrees/pdf-podcast/overnight-bugfix-2026-12-25`.
Production (port 8020, main checkout) is never touched. Dev server: port 18765, throwaway data in the session scratchpad, no real model calls.
The spec gate rejects the name `overnight/...`, so `scripts/check.sh` stops at its first step here. The same checks are run without that one naming rule.
"To confirm" means seen in the code, not yet reproduced. No code changes on those until they are.

| ID | Sev | Area | Repro | Expected / actual | Root cause | Status | Commit |
|---|---|---|---|---|---|---|---|
| BUG-019 | P2 | Script restore | Restore an earlier script while the episode is writing or recording | Refused as busy / accepted, and marked ready while the job runs | `_restore_version` never checks `is_busy` | fixed on master (`fix/bug-019-restore-while-busy`), kept over this run's version at the merge | 849ac2c, 182407e |
| BUG-020 | P3 | Script saves | See last night's table | Conflict notice / "Saved." | | logged | |
| BUG-021 | P2 | Stop | Press Stop while the model is on its last answer | The old script stays / it is overwritten | `_run_script` and `_run_section` don't check Stop after the last model call | fixed | 8505adb |
| BUG-022 | P2 | App navigation | Slow network: press Write, Stop, Restore or tick a source, then go to the shelf or another episode | The screen you went to / the first episode is drawn over it, or a raw "Cannot read properties of null" | Handlers draw after an `await` without checking the person is still there | fixed | 1ba1a60 |
| BUG-023 | P2 | Double click | Suggest topics, Read word for word or Restore, twice | One start / "This episode is already working.", or an extra version | No `once()` guard on these three | fixed | f10ec75 |
| BUG-024 | P2 | EPUB | A book whose chapters are named `chapter%201.xhtml` or `navy.xhtml`, or whose attributes use single quotes | All chapters / "There are no words in this file to read." | Hand-made pattern matching in `read_epub` | fixed | 2699bbd |
| BUG-025 | P2 | Keyboard | Focus an episode or Stop while something is being written | Focus stays / it falls to the top of the page every 1.2 s | The poll rebuilds every node | fixed | 3f71f22 |
| BUG-026 | P2 | Recording cache | A turn's cached audio is cut short (crash, full disk), then record | Re-made / every later recording fails | The cache is not written in one step, and a bad file isn't treated as missing | fixed | 6c340cf |
| BUG-027 | P1 | Shelf, start-up | One episode has a damaged `meta.json` or `sources.json` | The other episodes show and the app starts / the whole shelf is an error, and Readcast won't start | One failure stops the loop over all episodes | fixed | 1b2dee7 |
| BUG-028 | P2 | Record straight away | Write with "Record it straight away", a poll lands between the two steps | Progress continues / it looks finished | `script_ready` is saved before `rendering` | fixed | 8e837c0 |
| BUG-029 | P3 | Topic chips | Any suggested topic | Chip as tall as its text, sign centred / too tall, sign too high | `.topic .mark` inherits the logo's `.mark` | confirmed | |
| BUG-030 | P3 | Voice samples | Press Hear on two voices quickly | One voice / both at once | `hear()` doesn't cancel the earlier request | fixed | 5b670ce |
| BUG-031 | P3 | Cover art | Long word, long title, emoji | Fits, or ends in … / clipped, cut, empty boxes | `_wrap_to` only breaks at spaces | confirmed | |
| BUG-032 | P3 | API | `minutes` as a list, "abc" or 9999 | One plain sentence (400) / 500, or a job that fails and uses up a daily script | Checked too late | fixed | 3534e66 |
| BUG-033 | P3 | Upload | A file over 40 MB | Plain sentence / "Request is larger than 40000000 bytes." | No check in the app, developer wording | confirmed | |
| BUG-034 | P3 | Titles | An episode without a script | Same title on the shelf and its page / they differ | `public_view` ignores `meta.title` | confirmed | |
| BUG-035 | P3 | EPUB/web text | Headings h4-h6, quotes, `<br>`, `&amp;` in a title | Read as separate lines / run together, `<title>` is spoken | Same reader as BUG-024 | fixed | c4e5e5f |
| BUG-036 | P3 | Server log | Close the tab during a download | Quiet / a traceback each time | BrokenPipe not caught | confirmed | |
| BUG-037 | P3 | Models | The model list can't be fetched once | Tried again later / the fallback stays until restart | A failure is cached | to confirm | |
| BUG-038 | P3 | Stop | Press Stop just as the job ends | Nothing / "Stopping after the current step." stays | `_cancel` writes after the job ended | fixed | efcf88b |
| BUG-039 | P3 | Podcast feed | A title with a control character | Valid feed / broken XML | `rss_xml` doesn't strip them | to confirm | |
| BUG-040 | P3 | Upload | Add several files, one is bad | The error names it / it doesn't | | to confirm | |
| BUG-041 | P3 | PDF | A PDF that takes too long to read | Plain sentence / 500 | `TimeoutExpired` not caught | fixed | 79f1024 |
| BUG-042 | P3 | Accessibility | Script tab | One main heading / none | The title is a text field | confirmed (axe) | |
| BUG-043 | P3 | EPUB, Word | Add a book or Word file that is damaged inside, or password-protected | Plain sentence / a raw "Error -3 while decompressing data" (500) | Only one of the archive errors was caught | fixed | e62ff17 |
| BUG-044 | P2 | PDF text | A PDF with "5¹ percent" and also "2051" or "51 people" | Only the raised one is a power / every 51 in the document changes, so 2051 is read as "205^1" | A blind search and replace over the whole text | fixed | 38c9c16 |
| BUG-045 | P1 | Shelf, adding text | Record an episode whose title has an emoji at the 40th letter, or paste text with one at the 80th letter of its first line | Works / the shelf and the episode don't open at all, and the text can't be added | The title was cut in the middle of the emoji, which then can't be put in an address or saved | fixed | 205fa9d |

## Progress
- Baseline on master `5410dae`: spec check, syntax, secrets, look tokens, file size, unit tests and browser tests all green (749 s). The repo has no build step, linter or type checker.
- The owner's `fix/bug-018-restore-voice-count` was merged to master during the session, so this branch starts from `d260044`.
- The run stopped on 2026-12-25 at 22:25, before its final check and morning report, with BUG-033 half done. On 2026-12-31 the 19 finished commits were merged onto master after a full check and an independent review; the unfinished BUG-033 work stays uncommitted in `~/.t3/worktrees/pdf-podcast/overnight-bugfix-2026-12-25`.
- Independent review on 2026-12-31 (Gemini 4 Neon) found two more, fixed on this branch: a Stop answered with the finished episode left the page locked (BUG-038, `working.js` now passes the answer to `advance`, and a Stop is sent once), and a recorded episode whose `script.json` is damaged made the whole podcast feed answer 404 (BUG-027, `media.py`). Its other notes are left for later.

## What was walked through
- Screens: sign-in, shelf, new episode, sources, brief and topics, script, busy, error, listen, share page, account dialogs (menu, podcast feed, change password), voice picker, dead share link.
- Flows: add link/file/text/script, choose topics, write, rewrite a section, edit, restore, record, listen, share, feed, delete, sign in and out.
- Background jobs: write script, rewrite section, suggest topics, record, clean-up of stuck jobs at start, upgrade from the one-person install.

---

# Overnight bug hunt, 2026-12-24

Branch `fix/overnight-bugfix-2026-12-24` (the repo's spec gate rejects `overnight/...`, so `fix/` it is).
Worktree `/home/prateekdwivedi/.t3/worktrees/pdf-podcast/overnight-bugfix-2026-12-24`. Production (port 8020, main checkout) was never touched.
Dev server: port 18765, data in the session scratchpad, accounts `owner` and `guest` (member), password `correct horse battery`.

Severity: P0 data loss or security hole · P1 a main flow broken or content lost · P2 wrong behaviour or clear visual defect · P3 polish.

| ID | Sev | Area | Summary | Status | Commit |
|---|---|---|---|---|---|
| BUG-006 | P1 | ingest | A text/Markdown script saved with a UTF-8 BOM loses its first line and swaps the hosts | fixed | 21f585f |
| BUG-003 | P2 | ingest | A damaged or non-PDF `.pdf` answers 500 "Could not read the PDF (exit 1)"; a member is told "Something went wrong… ask the owner" | fixed | 2df4eb0 |
| BUG-004 | P2 | render API | `speed` is never checked: `"nan"` is saved to meta.json, the episode then answers invalid JSON and its page crashes | fixed | da35aaa |
| BUG-007 | P2 | ingest | A Windows-1252 text file (e.g. "Café") is read as "Caf�" | fixed | 21f585f |
| BUG-001 | P2 | Listen (phone) | The transport row wraps between "−15 sec" and "+15 sec" at phone width (app and share page) | fixed | 979815b |
| BUG-005 | P3 | core.js | `api()` turns an unreadable success body into `{}`, so the real error surfaces later as "Cannot read properties of undefined" | fixed | f7bbcce |
| BUG-008 | P3 | ingest | A text/Markdown/Word file with no words makes an empty episode, while empty pasted text is refused | fixed | 9f805a4 |
| BUG-009 | P3 | ingest copy | Short pasted text and short files are warned "Almost no article text came out of this link." | fixed | 9f805a4 |
| BUG-010 | P2 | app | A double click on Record again (or Write, Rewrite) sends two starts; the person sees "This episode is already working." | fixed | 4c0a882 |
| BUG-011 | P3 | app | Deleting an episode uses the browser's own confirm(); every other confirmation is an in-app dialog | logged, Needs Prateek | |
| BUG-012 | P3 | Sources (phone) | A source's "Read word for word" button keeps its width, so a long title wraps over ten lines in 132px | fixed | 5d73f2a |
| BUG-013 | P1 | Script editor | Edit on the phone, then edit in a desktop tab that was already open: the desktop's old copy silently replaces the phone's edit | fixed (`007-safe-script-saves`) | e3745dc |
| BUG-014 | P3 | Script editor | A typed "[laughs]" shows "Saved." but is stripped on the server (stage directions); the field keeps it until reload | logged | |
| BUG-015 | P3 | Listen keys | With Change password open, Space started the episode behind the dialog | fixed | 0416750 |
| BUG-016 | P3 | app copy | A link to a missing episode showed the bare "Not found." flush against "Back to your episodes" | fixed | 9762a77 |
| BUG-017 | P2 | render | Stop during a long word-for-word line took 136 s ("Stopping after this step.") | fixed | 8c3f74c |
| BUG-018 | P2 | Script editor | Restoring an earlier script with a different number of voices leaves the episode's mode as it was, so the next edit goes wrong | fixed (`fix/bug-018-restore-voice-count`) | ee0339e, 0194c90 |
| BUG-019 | P2 | Script restore | Restore is accepted while the episode is recording or writing, and marks it ready while the job still runs | fixed, with a test in `tests/test_busy_edges.py` | |
| BUG-020 | P3 | Script saves | An old copy that differs only in who speaks each line, sent after the script became one voice, is answered "Saved." instead of the conflict notice | logged (from 007, found in the BUG-018 review) | |
| BUG-046 | P3 | Delete | A job started while a delete is under way can lose its folder mid-run: delete checks for a job without the episode lock | logged (from the BUG-019 review; not reproduced) | |
| BUG-047 | P3 | Rename, music | Accepted while the episode is working; a section rewrite that finishes can put the old title back | logged (from the BUG-019 review; not reproduced) | |
| BUG-048 | P3 | Sources | A page opened before a job started can still add or tick sources while it runs | logged (from the BUG-019 review; not reproduced) | |
| BUG-002 | P3 | Listen a11y | App's ±15 buttons are named "Back 15 seconds" while showing "−15 sec" (label-in-name); the share page already does it right | fixed | 852f21d |

## Progress
- Full check after 6 fixes (BUG-001..007): green.
- Full check after BUG-008..013: green.
- Pass 2 (fresh eyes, changed areas first): tour at every width and theme again (no overflow, only expected 404s); found BUG-015, 016 (P3) and 017 (P2), all fixed.
- Stopped here: the thread hit its length limit. The last pass still found a P2, so the "clean pass" stop rule was not met; see MORNING_REPORT.md.

## Details

### BUG-006 (P1) BOM drops a script line
- Repro: upload a `.txt` script whose bytes start with `EF BB BF`, first line `Alex: Welcome back…`.
- Expected: 6 lines, Alex host. Actual: "Read as a finished script: Sam and Alex, 5 lines", Alex's first line gone, Sam is host.
- Root cause: `ingest_upload` decodes with `utf-8`, which keeps U+FEFF, so the first line is not seen as `Name: text`.

### BUG-003 (P2) damaged PDF
- Repro: `POST /api/episodes?name=x.pdf` with body `hello`. Actual 500 + "exit 1" (member: generic). DOCX/EPUB give a clear 400.
- Root cause: `extract.pdftotext` raises `RuntimeError` for pdftotext's "cannot open" exit codes, which are the file's fault.

### BUG-004 (P2) NaN speed
- Repro: `POST /api/episodes/<id>/render {"speed":"nan"}` → meta `"speed": NaN` → `GET /api/episodes/<id>` body contains `NaN` → page shows "Cannot read properties of undefined (reading 'length')".
- Root cause: `float(body.get("speed"))` with no finite/range check (render and voice preview). Spec R-005: pace 0.8×–1.3×.

### BUG-007 (P2) Windows-1252 text
- Repro: upload `Caf\xe9 au lait…` as `.txt`. Actual preview `Caf� au lait`.
- Root cause: `data.decode("utf-8", "replace")` with no fallback.

### BUG-001 (P2) transport wrap
- Repro: Listen tab at 375 px. Row 1: play, clock, −15 sec. Row 2: +15 sec, 1×, Read along. Row 3: Download.

### BUG-005 (P3) swallowed parse error
- `core.js api()`: `response.json().catch(() => ({}))` also on 2xx.

### BUG-008 (P3) empty file accepted
- Repro: upload `x.md` with no words → 201, word_count 0, "Ready to write".

### BUG-002 (P3) label in name
- `app.js` transport buttons: visible "−15 sec", accessible name "Back 15 seconds". WCAG 2.5.3.

### BUG-010 (P2) double start
- Repro: Script tab, double-click "Record again". Network: POST /render 409 and 202; toast "This episode is already working."
- Fix: `once()` guard for write/record/rewrite (Add already had `adding`). e2e: `e2e/api-answers.spec.mjs`.

### BUG-011 (P3) native delete confirm (not fixed)
- `app.js` `confirm("Delete …?")`. Works and is accessible on every device; replacing it is a visible design change, so it waits for Prateek.

### BUG-013 (P1) lost update between devices
- Repro: open the same script on two devices. Edit line 1 on A (Saved). Without reloading B, edit line 3 on B (Saved). Server: line 3 changed, line 1 back to the old text.
- Cause: `PUT /script` replaces the whole script; nothing tells an open page it changed.
- Mitigation shipped: a page that becomes visible again with nothing unsaved reloads the episode first (e2e `api-answers.spec.mjs`).
- Still open: two windows side by side, both visible. Needs a version on `PUT /script` (send the version the draft came from; 409 when it moved) and a conflict message. API contract change, so Needs Prateek.

### BUG-014 (P3) brackets vanish after save (not fixed)
- `script.validate_script` → `clean_spoken` strips `[...]` (spec R-003, stage directions). The editor keeps showing them with "Saved." until reload. Options: strip in the field too, or say "Bracketed words are not spoken". Product call.

### BUG-017 (P2) slow Stop
- Repro: word-for-word a 3,600-word paste with no paragraphs (2 lines of 1,800 words), Record, Stop after 6 s → still rendering 136 s later. After the fix: stopped 1 s after Stop.

### BUG-018 (P2) restore keeps the old voice count (fixed)
- Repro: an episode with one voice whose Earlier scripts hold a two-voice one (or the reverse). Restore it, then edit a line.
- Was: two voices restored onto a one-voice episode were all saved as the host; one voice restored onto a two-voice episode was refused with "A two-person script needs at least one guest turn.", and the voice picker still showed two.
- Cause: the voice count is kept in `script.json` and copied to `meta.json`; restore rewrote only the script, and the save and the screen trusted the copy.
- Fix: restore changes both under one episode lock; save, screen and section rewrite read the count from the script's lines, which also repairs episodes already left mismatched. Tests: `RestoreCastTests` in `tests/test_script_saves.py`, and one in `e2e/safe-saves.spec.mjs`.

### BUG-019 (P2) restore while the episode is working (fixed)
- Repro: start Record, then restore an earlier script from a page opened before it started (the button is disabled only on pages that know the episode is working).
- Was (server probe): `200`, and the status changed from `rendering` to `script_ready` while the job ran.
- Expected (R-004): `409`, as for editing. Cause: `_restore_version` never asked `is_busy`.
- Fix: restore asks under the episode lock, which a job also needs to start, so neither can slip past the other. Test: `tests/test_busy_edges.py`.

### BUG-020 (P3) a difference in speakers only is not a conflict (not fixed)
- Repro (from code review, not run): a page holds a two-voice script; the server's script becomes one voice with the same title, notes, sections and words; the page saves without changing any of them.
- Actual: `200`, and the page keeps showing two voices until it reloads. Expected: `409`.
- Cause: `_store_script` turns every speaker into the host before it compares the save with the server's copy.

## Not bugs (checked)
- Unticking the only source is refused: "Leave at least one source in this recording."
- Tablet (768) shelf, script, listen, sources: nothing new.
- Dialogs (Account menu, Podcast feed, Change password, Share, voice picker) at 375 and 1280: focus goes in, Escape closes, focus returns to the opener.
- RSS: valid XML, titles with `& < > "` and emoji escaped; audio answers `Range` with 206 and HEAD with 200.
- Sign-in: username is case- and space-insensitive; `next=//evil.com` and `/\evil.com` go to `/`.
- App Listen chapters are marked only once the episode is in the player (share page marks at 0:00): "what is playing", deliberate.
- Typing then reloading or leaving the page: the browser's "Leave site?" prompt appears (beforeunload). In-app Back flushes the draft first (popstate → flush).
- Double-click Add on the shelf: already guarded (`adding`).
- Delete line → Undo restores it, and the server keeps 6 turns.
- Rename via the title field survives reload; the tab title follows.
- Member can't see the owner's episode (404).
- No horizontal overflow at 375/768/1024/1440/2560 on any screen, light or dark (tour).
- Pasted scripts are titled "Untitled script": deliberate (`jobs_more._import_script`, the first line is somebody talking).

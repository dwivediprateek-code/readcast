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
| BUG-002 | P3 | Listen a11y | App's ±15 buttons are named "Back 15 seconds" while showing "−15 sec" (label-in-name); the share page already does it right | fixed | 852f21d |

## Progress
- Full check after 6 fixes (BUG-001..007): green.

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

## Not bugs (checked)
- Typing then reloading or leaving the page: the browser's "Leave site?" prompt appears (beforeunload). In-app Back flushes the draft first (popstate → flush).
- Double-click Add on the shelf: already guarded (`adding`).
- Delete line → Undo restores it, and the server keeps 6 turns.
- Rename via the title field survives reload; the tab title follows.
- Member can't see the owner's episode (404).
- No horizontal overflow at 375/768/1024/1440/2560 on any screen, light or dark (tour).
- Pasted scripts are titled "Untitled script": deliberate (`jobs_more._import_script`, the first line is somebody talking).

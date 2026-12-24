# Decisions: 007 Safe script saves across devices

Newest last. Format: `docs/sdd/templates/decision-log.md`.

## D-007-1 · Conflict check · Cheap

- **Question:** How does the server know a save came from an old copy?
- **Answer:** Each answer that carries the script also carries its version, derived from the saved script (a hash). A save sends the version its draft started from; if the stored script has moved on, the server answers `409` and saves nothing.
- **Decided by:** Owner accepted the recommendation ("spec it", from MORNING_REPORT.md)
- **Why:** Stopping the overwrite is the whole point. A derived version needs no stored counter, no migration and no new files.
- **Date:** 2026-12-24
- **Affects:** AC-007.1, non-functional requirements

## D-007-2 · Conflict choices · Cheap

- **Question:** What can the person do after a conflict?
- **Answer:** Two choices. **Load the latest** drops this page's unsaved edits. **Keep mine** saves this page's copy, after first putting the server's copy in **Earlier scripts**. The text stays on screen to copy either way.
- **Decided by:** Agent default
- **Why:** "Load the latest" alone would force copy-and-paste to keep your own work. "Keep mine" alone would hide the other edit. Putting the other copy in Earlier scripts (the existing version list) means neither choice loses words, without a merge screen.
- **Date:** 2026-12-24
- **Affects:** AC-007.2, AC-007.3

## D-007-3 · Compatibility · Cheap

- **Question:** What about a save that names no version?
- **Answer:** It behaves as today (last save wins).
- **Decided by:** Agent default
- **Why:** Pages open at deploy time run the old script code until reloaded; refusing their saves would break every open editor at once. Tests and the CLI also call the route without a version.
- **Date:** 2026-12-24
- **Affects:** AC-007.6

## D-007-4 · Scope · Cheap

- **Question:** Do renames, sources, topics and other settings get the same check?
- **Answer:** No. Only the script body.
- **Decided by:** Agent default
- **Why:** The script is the only thing edited for minutes on end and saved whole. The others are single values where the last change winning is what people expect.
- **Date:** 2026-12-24
- **Affects:** Out of scope

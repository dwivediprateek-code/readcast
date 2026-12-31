# Writing

Covers: Turning included sources into notes and a script: format, length, focus, section rewrites, saving a script across devices
Last changed by: BUG-018 (restore brings its own voice count)

How this part of the product behaves today. Read this, not old feature folders, to learn current behaviour. Feature folders keep the history; this file keeps the present.

`sdd-replan` updates it when a feature is merged: new rules are added, changed rules rewritten, removed rules deleted. Each rule names every criterion that still shapes it, oldest first. `scripts/check-specs.mjs` fails if a Done feature's criterion appears in no capability file, or if a named criterion doesn't exist.

## Rules

Rules from before the workflow (formats, length, the notes-first rule, section rewrites, versions) are still described only by R-002 and R-004 in `specs/product/spec.md`.

### A restored script brings its own cast

Restoring an earlier script brings back its number of voices with its lines and names. The voice picker, the **Switch** buttons and the next save all follow the restored script: one voice stays one, two stay two. The number of voices is always what the script's lines say. The restore is one step, so no save from another device lands half way through it.

While the episode is writing or recording, a restore is refused with `This episode is working. Restore the script when it finishes.` and changes nothing.

From: R-004 (BUG-018, BUG-019)

### Suggest topics, only when asked

On the Sources screen, **Suggest topics** next to the Focus label makes exactly one model call, using the chosen writing model and a skim of the included sources (title, headings and paragraph openings, up to 6,000 characters a source and 24,000 in all). It runs as a background job: the banner says `Finding topics` with **Stop**, the page scrolls so the banner is in view, and when it finishes a toast says `Found N topics.` and 3 to 10 chips appear, with up to 3 angles under them. Nothing else ever calls the model for topics. The button is disabled, with the tooltip `Tick a source with text first.`, when no included source has text. On a failure, the episode keeps its status, Focus and earlier topics, and the banner reads `Couldn't find topics in these sources. Try again, or type a focus.` (members see the same words). **Stop** saves nothing, even if it is pressed while the model is answering. For members, each press counts as one section rewrite and takes the one heavy-job slot. The owner has no limits.

From: AC-005.1

### Choose topics

A chip cycles neutral → **More** (plus mark) → **Leave out** (minus mark, struck text) → neutral, by tap, or by Tab then Enter or Space. Its accessible name says the label and the choice. A hint line under the chips shows what the last tapped, focused or hovered topic covers and which source(s) it comes from. Chips are at least 44×44 px on a phone and wrap without sideways scrolling. Each choice is saved on the server at once, in tap order, so a reload or another device shows the same choices. A failed save reverts the chip only if no newer tap followed. Chips are disabled while the episode is working.

From: AC-005.2

### Writing follows the choices

**Write the script** waits for any chip still saving, then reads the choices from the server. The note-taker is told to take no notes on Leave out topics and fuller notes on More topics, and the script is told to spend more time on More topics. Because the script may only use the notes, left-out topics stay out. **Rewrite section** gets both kinds of line too, on top of the notes the last script used. Choices are sent next to the typed Focus (still up to 500 characters) and don't use it up. With no topics, or only neutral ones, every prompt is byte for byte what it was before topics existed (a golden test guards this).

**Stop** during **Write the script** or **Rewrite section** keeps the earlier script, its notes and its versions, even if it is pressed while the model is writing its last answer.

From: AC-005.3

### Use an angle

Tapping or pressing Enter on an angle puts it in an empty Focus box, or adds it on a new line, and saves it like typing. If that would pass 500 characters, nothing changes and a toast says `Focus is full. Shorten it first.` Angles are disabled while the episode is working.

From: AC-005.4

### Topics stay true to the sources

The server keeps only topics that name an included source, with at most 40-character labels, 140-character descriptions and 200-character angles. If fewer than 3 survive, the suggestion fails. Adding, ticking or unticking a source clears the topics, choices and angles in the same locked save, and a suggestion that finishes after its sources changed saves nothing. **Suggest again** replaces the topics, clears their choices and keeps Focus. Labels, descriptions and angles are always shown as plain text. Episodes without topics behave as before, and the share page and the feed never show topics, angles or Focus.

From: AC-005.5

### Refuse a save from an old copy

A script save is refused when another device has saved since the page loaded its copy. The server keeps the saved script exactly as it was, answers `409`, and changes nothing else: no recording, no earlier script version, no title. The page keeps its text on screen, selectable and copyable, stops autosaving, still asks "Leave site?" when the person leaves, and the browser's Back button inside Readcast keeps the person on the script with the notice. The status line reads `Not saved: this script was changed on another device.` with **Load the latest** and **Keep mine**.

From: AC-007.1

### Load the latest

**Load the latest** puts the server's script in the editor, including the other device's edit. The button's label says it drops the unsaved edits on this page (`Load the latest (drops your unsaved edits here)`), and the next edit saves normally.

From: AC-007.2

### Keep mine

**Keep mine** first moves the server's script into **Earlier scripts**, then saves this page's whole copy: its lines, title, notes, and whether it has one voice or two, with their names. A toast says `Saved yours. The other version is in Earlier scripts.` The other device gets the conflict notice on its next save, because the script has changed again.

From: AC-007.3

### One device never conflicts with itself

Every answer from the server that replaces the script on screen gives the page the version it now holds, so a page's own saves never conflict with each other. This holds when typing is fast enough for an autosave to overlap the last one, and when the title or music setting changes, a source is ticked, an earlier script is restored, a source is used word for word, or a section rewrite or new script finishes while the page is open. A save that reached the server but whose answer was lost on the way back is sent again without a conflict.

From: AC-007.4

### The conflict notice on phone and desktop

The notice fits a 375 px phone without sideways scrolling, and screen readers announce it once. Both buttons are at least 44 px tall, reachable by Tab, and act on Enter or a tap. A page signed out mid-edit that restores its held draft after signing in gets the same conflict if the script has moved meanwhile. A draft held by a page from before this update, which names no version, also gets the notice.

From: AC-007.5

### Pages from before the update

A save that does not say which version of the script it started from, such as one from a page opened before this update or any other caller of the script save, behaves as before: the last save wins. The next reload of that page uses the safe save.

From: AC-007.6

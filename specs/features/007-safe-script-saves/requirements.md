# 007 Safe script saves across devices

Status: Implementing
Implements: R-004
Devices: both
Capabilities: writing

## Story

As someone who edits a script on the phone and on the desktop, I want a save made from an old copy to be stopped and explained, so that an edit made on one device is never silently replaced by the other.

Found as BUG-013 in the overnight bug hunt (`BUGS.md` on `fix/overnight-bugfix-2026-12-24`). Today `PUT /api/episodes/<id>/script` replaces the whole script with whatever the page sends. A page that loaded the script earlier saves its old copy of every line over newer edits. The overnight mitigation (a tab you come back to reloads the script) covers a tab that was in the background, but not two windows open side by side.

## Acceptance criteria

### AC-007.1 A save from an old copy is refused, and nothing is lost

- **Given** the same script open on two devices, A and B, and A has saved an edit
- **When** B saves an edit made on its older copy
- **Then** the server keeps A's script exactly as it was and answers `409`
- **And** B's status line reads `Not saved: this script was changed on another device.`, with **Load the latest** and **Keep mine**
- **And** B's text stays on screen and can be selected and copied, autosave stops trying, and leaving the page still asks "Leave site?"
- **And** the browser's Back button inside Readcast keeps B on the script, with the notice, instead of dropping the text
- **And** nothing else changes on either device: no recording, no earlier script versions, no title

### AC-007.2 Load the latest

- **Given** B is showing the conflict
- **When** B chooses **Load the latest**
- **Then** the editor shows the server's script (A's edit included), B's unsaved edits on that page are gone (the notice says so before the choice: `Load the latest (drops your unsaved edits here)`), and the next edit saves normally

### AC-007.3 Keep mine, with the other copy kept

- **Given** B is showing the conflict
- **When** B chooses **Keep mine**
- **Then** the script on the server first goes to **Earlier scripts**, then B's whole copy is saved (its lines, title, notes, and whether it has one voice or two, with their names), and a toast says `Saved yours. The other version is in Earlier scripts.`
- **And** A, on its next save, gets the same conflict notice (AC-007.1), because the script moved again

### AC-007.4 One device never conflicts with itself

- **Given** one page editing a script
- **When** the person types fast enough that one autosave starts while the last is still on its way, changes the title or the music setting, ticks a source, restores an earlier script, uses a source word for word, or a section rewrite or new script finishes while the page is open
- **Then** the next edit saves without a conflict, because every answer from the server that replaces the script on screen gives the page the version it is now based on
- **And** when a save reaches the server but its answer is lost on the way back (a phone dropping its connection), the next save goes through without a conflict

### AC-007.5 Phone and desktop

- **Given** a 375 px phone (touch) or a desktop (keyboard and mouse)
- **When** the conflict notice appears
- **Then** it fits without sideways scrolling, screen readers announce it once, both buttons are at least 44 px tall and reachable by Tab, and Enter or a tap acts on them
- **And** a page signed out mid-edit that restores its held draft after signing in (today's behaviour) gets the same conflict if the script moved meanwhile, never a silent overwrite. A draft held by a page from before this update, which names no version, also gets the notice

### AC-007.6 Pages from before the update keep working

- **Given** a page opened before this feature was deployed, or any other caller of `PUT /script`
- **When** it saves without saying which version it started from
- **Then** the save behaves as today (last save wins), so nobody's open page breaks at deploy time. The page's next reload uses the safe save.

## Changes to existing behaviour

R-004 predates the criteria ids, so there are none to list. In R-004 terms: script auto-save no longer always wins. A save from an old copy is refused and the person chooses (AC-007.1 to AC-007.3).

## Non-functional requirements

- The version is derived from the saved script itself, for example a hash of `script.json`. No new files, no migration, nothing to back up.
- Check and save happen under the episode's lock, so two saves arriving together can't both pass the check.
- No extra request per keystroke. The version rides on answers the page already gets.
- The single-device editor feels exactly as it does today: no new prompts, no added delay.
- Planning assumes `fix/overnight-bugfix-2026-12-24` is merged first. Its "reload when you come back to a tab" mitigation stays, and makes conflicts rarer.

## Out of scope

- Merging two people's edits line by line, or live co-editing.
- Version checks on rename (`PUT /api/episodes/<id>`), sources, topics or other episode settings. Those are single values, and the last change winning is fine.
- Showing who or which device made the other edit.
- Members editing each other's scripts (nobody can, by R-008).

## Open questions

None.

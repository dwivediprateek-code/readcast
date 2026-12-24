# 007 Safe script saves across devices: plan

Status: Agreed

Spec: [requirements.md](requirements.md). Decisions: [decisions.md](decisions.md) (D-007-1 to D-007-6). No ADR: nothing here is hard to undo. Build with the **Build, risky** model (saving, two devices).

## Approach

1. **The version is a hash of `script.json`**: the first 16 hex characters of the SHA-256 of its bytes. Every full episode answer (`public_view`) carries it as `script_version`. The script and its version come from one read of the file, so they always belong together.
2. **`PUT /script` checks and saves under the episode's lock.** The body may name `base_version`. If the stored script has moved on, the answer is `409` with `"conflict": true` and nothing is written. Every other writer of `script.json` takes the same lock.
3. **In the page, the draft and its version always move together.** `base` is set only when the draft is replaced by a server copy, or by the answer to the page's own save. It is **never** read from `ep.script_version` at save time. `ep` is also refreshed by polling, Stop and ticking a source, so it can already carry another device's version while the draft on screen is old. Using it would bring the silent overwrite back.
4. **Saves go out one at a time.** A save asked for while another is on its way waits for that answer and starts from its version.
5. **On a conflict**, autosave stops and the status line shows the two choices. **Load the latest** adopts the server's copy. **Keep mine** sends `keep_mine: true`, and the server puts its copy in Earlier scripts and saves this one in a single locked step.

## Alternatives rejected

- **A counter in `meta.json`.** Every writer would have to remember to raise it, and older episodes would need a default. A hash can't be forgotten.
- **File modification time.** It is too coarse for two saves close together, and it changes when nothing did.
- **`If-Match` and `412`.** See D-007-6.
- **Keep mine as two requests** (archive, then save). Another save could land between them and be lost.
- **Treating a lost answer as a conflict.** On a phone with a weak signal, people would be told "another device" changed a script only they touched.
- **`claim()` for a script save.** Two quick saves would answer "This episode is already working."

## Data and API changes

| Where | Change |
|---|---|
| Full episode answers (`public_view`) | New `script_version`: 16 hex characters, or `null` with no script. It sits beside `script`, never inside it. |
| `PUT /api/episodes/<id>/script` body | Optional `base_version` (string) and `keep_mine` (only `true` counts). Without `base_version`, the last save wins, as today. |
| `PUT /api/episodes/<id>/script` answers | New `409 {"error": "This script was changed on another device.", "conflict": true}`. The existing `409` for a working episode has no `conflict` field. |
| Browser `sessionStorage`, held draft | Gains `base`. |

- **Migration:** none. No new files, and no stored data changes shape.
- **Rollback:** revert the merge and restart. The old server ignores the two new body fields. Copies that Keep mine put in Earlier scripts are ordinary versions and stay usable.

## Tasks

Each task is one commit that leaves `bash scripts/check.sh --feature <its tests>` green. End with the full `bash scripts/check.sh`.

- [x] 1. **Move the saving code, changing nothing** (prepares every criterion). `app.js` is at its 954-line cap and `server.py` is 2 lines under 350.
  - New `static/saving.js`, moved word for word from `app.js`: the state `saveTimer`, `saving`, `dirty`, `revision`; the functions `say`, `touched`, `save`, `flush`, `listVersions`; the `beforeunload` and `visibilitychange` listeners. Delete them from `app.js`: a second top-level `let` with the same name stops the page from loading.
  - Load it in `index.html` just before `app.js`, with `?v={{V}}`. It may use `app.js` state only inside functions, like `topics.js`.
  - Move the `/script` part of `Handler._put` into `EpisodeJobsMixin._save_script(episode_id)` in `episode_jobs.py`. `_put` calls it and keeps its `except` lines.
  - `tests/test_member_errors.py` patches `pdf_podcast.server.validate_script` in two places. Point both at `pdf_podcast.episode_jobs.validate_script`. Change nothing else in that file.
  - Lower the `app.js` number in `scripts/baselines/file-size.json` to its new length.
  - Tests: `tests/test_member_errors.py tests/test_import_api.py tests/test_static_versions.py e2e/api-answers.spec.mjs e2e/members.spec.mjs`

- [x] 2. **The server checks the version under the lock** (AC-007.1, AC-007.3, AC-007.4, AC-007.6).
  - `store.py`: add `load_script_version(episode_id) -> (script or None, version or None)`. It reads the bytes once, parses those bytes and hashes those bytes. `load_script` returns its first item. `public_view` uses it for both fields.
  - `store_upkeep.py`: add `replace_script(episode_id, script)`, which takes `episode_lock`, then runs `archive_script` and `save_script`. Add it to `store._MOVED`. Use it in `jobs._run_script`, `jobs_more._run_section`, `jobs_more._import_script` and `restore_script`.
  - `episode_jobs._rename`: hold `episode_lock` around both the `meta.json` and the `script.json` change. Today a rename can undo a save that lands between the two.
  - `jobs.claim`: take `episode_lock(episode_id)` around the existing `_BUSY_LOCK` block. A job then can't start between a save's busy check and its write. Always take the episode lock first, never the other way round. Checked while planning: every `_BUSY_LOCK` block in `jobs.py` only touches the two in-memory sets, `is_busy` reads the same set `claim` writes, and `public_view` takes no other lock.
  - `_save_script`: read the body, then do everything below inside one `with episode_lock(episode_id)`. Send the answer **after** leaving the lock, so a slow connection never holds it.
    1. Load `meta`. If busy, answer today's `409`, without `conflict`.
    2. Read `previous, version = load_script_version(...)`. Set `moved = not keep and base is not None and base != version`.
    3. Validate. If validation raises `ProviderError` and `moved` is true, answer the conflict instead. The other device may have changed the cast, which makes this copy invalid for the new one.
    4. Fill in the fields taken from `previous` and `meta`, as today.
    5. If `moved` and the finished script differs from `previous`, answer the conflict. If they are equal, carry on and answer `200`: this is a resend of a save that already landed.
    6. For `keep_mine`, call `archive_script` first, but only when the finished script differs from `previous`, so a resend doesn't add a second copy.
    7. Save, update `meta` as today, and build `public_view` **still inside the lock**. Built later, it could carry another device's version, and the page would then overwrite that device's edit.
  - `keep_mine` keeps the sender's cast. The mode is `duo` if any sent turn has speaker `guest`, otherwise `solo`. Validate with that mode, and write it to the script and to `meta`. Look at `turns` only when it is a list, and only at the items that are objects, so a malformed body still gets `validate_script`'s `400` and not a `500`. Take `names` from the body when it is an object: only `host` and `guest` (`host` alone for `solo`), only strings, trimmed and then cut to 80 characters, empty ones dropped. No names left means no `names` field. Take `imported` as a boolean. Take `model`, `job` and `minutes` from `previous`, as today.
  - Tests, new `tests/test_script_saves.py`, against a real server (`ServerCase`):
    - an old `base_version` gets `409` with `conflict`; `script.json`, `meta.json`, `recorded.json` and the version list are byte for byte unchanged;
    - the busy `409` has no `conflict`;
    - 8 threads saving different text from the same base, 20 rounds: exactly one `200` each round, and the stored script is the winner's;
    - with the test holding `episode_lock`, a save, a rename, a restore and a `claim` all wait, and all finish once it is released;
    - the version in the answer is the hash of the script in that same answer, also when another save follows at once (patch `public_view` to check the lock is held);
    - each of save, rename, restore, import, section rewrite and script job answers or ends with a `script_version` that the next save can use (stub the model calls as `tests/test_phase2.py` does);
    - a music-only `PUT` and a source tick leave the version alone;
    - the same body sent twice with the same base: `200` both times, no extra version;
    - `keep_mine` archives the server's copy exactly, saves the sender's lines, title (also in `meta.json`), description and show notes, and gives the other device a `409` next; sent twice, it archives once;
    - `keep_mine` after the other device changed two voices to one, and the reverse: saved, with the sender's mode and names;
    - `keep_mine` with `turns` as text, `turns: [null]` or `names: []`: never a `500`, and nothing written when refused;
    - an old copy that no longer validates for the new cast gets the conflict, not `400`;
    - no `base_version`, and `base_version: null`: the last save wins; `base_version: ""` or a number: conflict;
    - `script_version` appears in no share or feed answer.
  - Run also: `tests/test_phase2.py tests/test_phase35.py tests/test_recorded.py tests/test_import_api.py tests/test_isolation_routes.py tests/test_member_errors.py`

- [x] 3. **The page saves one at a time and knows its version** (AC-007.4, AC-007.5 held draft). In `saving.js`:
  - New state: `base`, `conflict` (false) and `unsure` (null). Add `follow(data)`: draft = a clone of `data.script` or null, `base = data.script_version`, `dirty` and `conflict` false, `unsure` null.
  - Call `follow` in `adopt` (before `restoreHeldDraft`), in `advance` where the status changed and the draft isn't dirty, and after a restore, replacing the lines that clone the draft there. Also call `follow(ep)` at the top of `drawEpisode` when `!dirty && !saving`; that covers ticking a source, topics and `started`. Never call it without a redraw after it: the line editors hold on to the old draft's turns, so typing would go nowhere.
  - In `advance`, when a job ends while the draft is dirty (typed just as the job started), keep the draft and its `base`, redraw, and call `save()`. If the job changed the script, that shows the conflict. Today the typed text is dropped.
  - `save()` chains on the save before it and clears `saving` when the last one ends. Today `saving` stays set after the first autosave, so the "reload when you come back" mitigation stops working from then on. This fixes it.
  - The sending step starts with `if (conflict) return false; if (!dirty) return true;`, checked when its turn comes and not when it was queued. Otherwise a save queued behind a refused one would send again. It sends `{...draft, base_version: base}` as it is at that moment. On success it sets `base` from the answer, and `dirty` to false only if `revision` hasn't moved since sending.
  - Every request in `saving.js` remembers `ep.id` before it goes. If the page is on another episode when the answer comes, change nothing: not `base`, `dirty`, `conflict` or `unsure`, and no notice.
  - **Lost answer:** when the request fails with no status, or with 500 or above, remember that exact body and its `revision` in `unsure`. The next save sends that body again first, unchanged. Then:
    - `200`: set `base`, clear `unsure`. If `revision` is still the remembered one, the draft is clean. Otherwise send the current draft at once, from the new `base`.
    - no answer again, 500 or above, or the busy `409` (no `conflict`): keep `unsure` as it was. Never replace it with a newer body.
    - a conflict or any other answer: clear `unsure`.
  - An answer with `conflict` sets `conflict` and says the sentence from AC-007.1. The buttons come in Task 4, so don't release Task 3 alone.
  - `visibilitychange` compares `data.script_version` with `base` instead of the two scripts.
  - `core.js`, `api()`: the thrown error already has `status`. It also carries `conflict: true` when the answer has it.
  - `account.js`: the held draft stores `base`, and restoring sets it. Anything but a non-empty string becomes `""` (never `null`, which would mean "last save wins"), and `""` never matches, so the person is asked. Set `draft` and `base` before the `touched()` that is already there; it marks the draft dirty, so `drawEpisode` leaves it alone.
  - Tests, new `e2e/safe-saves.spec.mjs`, on all three projects (`phone`, `desktop`, `desktop-safari`):
    - with each `PUT` slowed to 1.5 s and typing through it, never two at once, each `base_version` is the version from the answer before, and all the text is stored;
    - an answer lost after the server saved (`await route.fetch()`, then `route.abort()`), then more typing: saved, with no conflict. The same with a busy `409` between the two;
    - no conflict on the next edit after a title change, the music setting, a source tick, a restore, a word-for-word import, and a section rewrite and a new script that finish with the page open (fake their poll answers with `page.route`);
    - a save queued behind one that gets a conflict sends nothing;
    - text typed as a job starts survives the job's end;
    - after one autosave, coming back to the tab still picks up the other device's edit;
    - ticking a source after another device's edit, then editing: both edits are kept.
  - Run also: `e2e/api-answers.spec.mjs e2e/members.spec.mjs e2e/account.spec.mjs e2e/topics.spec.mjs`

- [ ] 4. **The conflict notice** (AC-007.1, AC-007.2, AC-007.3, AC-007.5).
  - In `drawScript`, wrap the status line: `div.save-state > div.save-in > [p#saved[role=status][tabindex=-1], div#clash[hidden]]`. The buttons sit in `#clash`, outside `role=status`, so only the sentence is announced. If `drawScript` runs while `conflict` is set, it draws the sentence, the buttons and the conflict class again, so the choices can't vanish.
  - When the answer has `conflict`: set `conflict`, clear the timer and `unsure`, say `Not saved: this script was changed on another device.`, and show `#clash`. While `conflict` is set, `touched()` still marks the draft dirty but doesn't clear the sentence or start a timer, and `flush()` returns false with the usual toast and sends nothing.
  - Buttons: **Load the latest**, with `(drops your unsaved edits here)` as small text inside the button, and **Keep mine**. Both are `type="button"`, at least 44 px tall and 8 px apart, stacked when they don't fit side by side. Put a real space before the small text, for screen readers. `.btn` doesn't wrap, so allow wrapping here. One guard variable stops double presses across both buttons, shown with `aria-disabled`. Don't use `disabled`, which would drop keyboard focus.
  - **Load the latest:** get the episode, then `dirty = false`, `adopt(data, "script")`, keep the scroll position, say `Loaded the latest.` and focus `#saved` without scrolling. If the request fails, show a toast and leave everything as it was.
  - **Keep mine:** run the empty-title and empty-line checks first, remember `ep.id` and `revision`, and send the draft with `keep_mine: true`. On success, in this order:
    1. `ep` = the answer, `base` = its version, `conflict = false`, hide the notice;
    2. if `revision` hasn't moved, `dirty = false` and say the usual `Saved.` line; if it has, call `touched()`, so autosave sends the rest;
    3. if Earlier scripts is open, load its list again;
    4. show the toast from the spec and focus `#saved` with `preventScroll`.

    On any failure, including a working episode, show the reason in a toast and keep the notice.
  - **Back button:** in the `popstate` listener, when `await flush()` gives false and `conflict` is set, call `history.pushState({}, "", urlOf(ep.id, tab))` and don't call `route()`. The browser has already changed `location`, so don't build the address from it. Other failed saves keep today's behaviour.
  - `removeEpisode` also clears `conflict` and `unsure`.
  - **Phone:** at 820 px and below, the panel is above the script, so someone editing line 20 would never see it. While in conflict, `.save-in` there is `position: fixed` at the top, inside the side gutters, below `env(safe-area-inset-top)`. The top, not the bottom, because the keyboard covers the bottom. Place it with `left` and `right`, not `width: 100%`. Give it a solid `var(--sheet)` background, a `var(--edge)` border and `z-index: 6` (above the player bar, below the toast), so script text never shows through. Before adding the conflict class, set `.save-state`'s `min-height` to its measured height, and clear that when the conflict ends, so the page doesn't jump. On wider screens it stays in the sticky panel. Put the styles in `app.css`, colours from tokens only (`node scripts/check-tokens.mjs --dir src/pdf_podcast/static --baseline scripts/baselines/tokens.json`).
  - Tests, in `e2e/safe-saves.spec.mjs`, two pages open on one episode, by tap at 375 px on `phone` and by Tab and Enter on both desktop projects:
    - the conflict: exact sentence, B's text still there and selectable, A's script stored, no more `PUT`s while B types on, `beforeunload` is prevented, and tabs and Back stay on the script;
    - Load the latest: the button reads `Load the latest (drops your unsaved edits here)`, A's text shown, the next edit saves;
    - Keep mine: B's lines, title and show notes stored, A's copy under Earlier scripts, the toast, no `Not saved` left on the status line, text typed while it was on its way also saved, and A gets the notice on its next save;
    - Keep mine with an empty line, and while the episode is working: a toast, and the notice stays;
    - signed out mid-edit while the other device saves, then signed in again: the notice, with the held text. The same for a held draft with no `base`;
    - the notice is inside the viewport while the last of 30 lines has focus, both buttons measure at least 44 px, there is no sideways scroll, and `#saved` changes to the sentence exactly once (`MutationObserver`);
    - axe finds nothing new, and 4 new snapshots of the notice on `desktop`: 375 px and wide, light and dark.

- [ ] 5. **Records.** Add `saving.js`, `script_version` and the rule "every writer of `script.json` holds the episode lock" to `specs/architecture.md`. Check the tests named in `specs/traceability.md`. Run the full `bash scripts/check.sh`. Leave `specs/capabilities/writing.md`, RISK-017 and the changelog to `sdd-replan`.

## Test strategy

Rules and races are tested on the server, where they are fast and exact. The browser tests cover what only a browser shows. `phone` is WebKit with touch, set to 375 px here. `desktop` and `desktop-safari` use keyboard and mouse.

| Criterion | Server: `tests/test_script_saves.py` | Browser: `e2e/safe-saves.spec.mjs`, phone and desktop |
|---|---|---|
| AC-007.1 | `409`, nothing written, race of 8 | Notice, text kept, autosave stopped, "Leave site?", Back |
| AC-007.2 | (none: page behaviour) | Load the latest, then a normal save |
| AC-007.3 | Archive then save, resend, changed cast | Keep mine, toast, the other page's notice |
| AC-007.4 | Every writer's version is usable, resend | Slow saves, lost answer, each action then an edit |
| AC-007.5 | (none: page behaviour) | Size, position, Tab and Enter or tap, announced once, held draft |
| AC-007.6 | No version, `null` | (none: the old page is any caller that names no version) |

## Plan review

Gemini Neon, 2026-12-25, 13 findings. Added: the conflict check inside the save queue, answers for another episode ignored, the exact Keep mine order, keeping `unsure` through a busy answer, text typed as a job starts, malformed Keep mine bodies, the phone notice's styling, and the missing tests. Checked in the code and already fine: lock order, `meta` title and voices, `err.status`, the old server ignoring the new fields. Not applicable: a rename from the page, because there is none.

## Risks and stop points

**Stop and ask** if:
- a new dependency, a new file beside `script.json`, or a change to its format looks necessary;
- `app.js` would grow past its Task 1 length, or `server.py`, `store.py` or `episode_jobs.py` past 350 lines;
- an existing test has to change, apart from the two patch targets in Task 1;
- `claim` taking the episode lock makes any test hang. That means some code takes the two locks in the other order, so report it and don't work around it;
- a criterion can't be met as written.

Known limits:
- **Two losses at once.** If a save's answer is lost and the page is then signed out before the next save, the restored draft can show a conflict with your own save. Nothing is lost, and Keep mine resolves it.
- **iPhone keyboard.** WebKit in Playwright has no on-screen keyboard. The owner needs to check once on a real iPhone that the notice is visible while typing.
- **Seen, not part of this feature:** restoring an earlier script with a different number of voices doesn't update the episode's mode, so the next edit can turn two voices into one. Log it as a separate bug.

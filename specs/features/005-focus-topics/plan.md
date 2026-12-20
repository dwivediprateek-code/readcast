# 005 Focus topics (suggested on demand): plan

Status: Agreed

Spec: [requirements.md](requirements.md). Neon reviewed this plan on 2026-12-20; all eight findings applied (D-058). Risky (saved state shared by two devices, a new background job, state that the writing step depends on), so the builder is `Build, risky` and Neon reviews this plan.

## Approach

1. **One new background job, shaped like Rewrite section.** `POST /api/episodes/<id>/topics` claims the episode, takes a member's heavy slot and one `rewrites` count, sets `status: "scripting"` with `work: "topics"` and `message: "Finding topics."`, and spawns `_run_topics`. The job makes exactly one `complete()` call (never `_complete_json_retry`) with a skim of the included sources and saves the result in `meta.json` under `topics`. **Stop** uses the existing `/cancel`; `_raise_if_cancelled` runs before the call and again right after it returns, so a Stop pressed mid-call saves nothing. `work` is set to `""` when the topics job ends and when a script, section or recording job starts, so it never leaks into later jobs.
2. **Pure logic lives in a new `topics.py`:** `skim()`, the prompt and JSON schema, `clean_topics()` (drop, cap, trim, dedupe) and `steer_lines()` (topic choices as prompt lines). No I/O, so it is easy to unit-test.
3. **Choices are server state.** `PUT /api/episodes/<id>/topics` with `{id, choice}` (choice `""`, `"more"` or `"out"`) saves one chip. Writing reads choices from `meta.json`, not from the request, so a second device always agrees with what gets written.
4. **The steer reaches the model next to Focus, never inside it.** `write_cards`, `write_script` and `section_prompt` get a `steer` argument (a list of lines). The card prompt gets the Leave out and More lines, the script prompt gets the More line, and the section prompt gets both (so a Leave out chosen after writing still steers a rewrite, on top of the notes). With an empty steer, every prompt is byte for byte as today; a golden test written *before* any change locks this in.
5. **The UI is a new `topics.js` and `topics.css`.** The Sources form calls one function, `topicsField(ep, form)`. Under the chips, a single hint line shows the description and source(s) of the last chip tapped or focused, so the "what it covers" line works on a phone without hover.

## Alternatives rejected

- **Topics generated automatically when sources load:** the owner chose on demand (D-054).
- **Filtering the notes after they are taken (dropping claims that match a left-out topic):** this needs fuzzy matching and fails silently. Telling the note-taker up front is simpler, and the script can only use the notes anyway.
- **Writing the steer into the Focus text:** it would use up the person's 500 characters and mix the app's words with theirs.
- **Sending the choices with the Write request:** a second device or a stale tab could write with old choices. Server state is the single truth.
- **Reusing the card (notes) call as the topic call:** today the notes depend on Focus, and making them before Focus is set would change today's writing flow and cost.
- **A new daily limit kind for topics:** it would add a setting, so a press counts as a section rewrite instead (D-056).

## Data and API changes

**`meta.json`** (per episode) gains one optional key. It is absent on every existing episode, and absent means "no topics". There is no migration.

```json
"topics": {
  "key": "<included source ids, sorted, joined by ','>",
  "items": [{"id": "t1", "label": "≤40 chars", "about": "≤140 chars", "sources": ["<source id>"], "size": "major|minor", "choice": ""}],
  "angles": ["≤200 chars", "..."]
}
```

- `public_view` and `list_episodes()` rows add `work` (`"topics"` or `""`); the banner and the shelf say `Finding topics` for it.
- `public_view` adds `topics: {items, angles}` only when `topics.key` equals the current included-source key; otherwise it sends `null`. Each item adds `source_titles` so the hint line needs no second lookup. The share page and the feed don't use `public_view`'s topics, so they see nothing new.
- **`POST /api/episodes/<id>/topics`** `{model?}` returns `202` with the view. It refuses with:
  - `400` `Tick a source with text first.` when no included source has text
  - `409` when the episode is working
  - the existing `429` limit errors
- **`PUT /api/episodes/<id>/topics`** `{id, choice}` returns `200` with the view. It refuses with:
  - `400` for an unknown topic id or a bad choice
  - `409` `This episode is working. Wait for it to finish.` when busy
  - `409` `Your sources changed. Suggest topics again.` when the key is stale
- **Locking:** `PUT /topics` does its busy check, read, change and write of `meta["topics"]` inside `episode_lock(episode_id)`, so two devices tapping at once can't undo each other's choice. Source changes do `save_sources` and `topics = None` inside the same lock, and `_run_topics` does its finish-time key check and save inside it too.
- **Clearing:** `_add_source` and the `included` branch of `_update_sources` set `meta["topics"] = None` (`update_meta` merges and can't delete; `None` means no topics) in the same request that changes sources.
- **Finish-time guard:** `_run_topics` captures the key when it starts. When the model returns, it saves only if the key still matches. Otherwise it ends with the message `Your sources changed while finding topics. Suggest again.` and saves nothing.
- **Failure:** the job restores the status it had before (`ready`, `script_ready` or `done`, using the same rule as the Stop branches in `jobs.py`) and sets `error` from `failed(exc)`. It never leaves `status: "error"` on a recorded episode. Any exception from the model call or `clean_topics` is logged with its traceback and re-raised as a plain `ProviderError` with the spec's message (`errors.is_public` is true only for exactly `ValueError` and `ProviderError`, so a raw `ProviderFailure` would show members the generic text).
- **Rollback:** revert the branch. A leftover `topics` key in `meta.json` is ignored by the old code (`load_meta` returns the dict and nothing reads the key). No data to undo.

## Tasks

Each task is one commit that leaves `bash scripts/check.sh --feature <its tests>` green.

- [ ] 1. **Make room, no behaviour change (Boy Scout).** First, add `tests/test_prompt_golden.py`, which saves today's exact card, script and section prompts for a fixed fixture (two sources, one long enough to chunk, with Focus and without) as golden strings. Then:
  - Move the notes code from `script.py` into a new `src/pdf_podcast/notes.py`: `CARD_SYSTEM`, `CARD_SCHEMA`, `align_cards`, `_clean_status`, `text_chunks`, `merge_chunk_cards`, `_source_block`, `_card_prompt`, `_cards_call`, `write_cards`, `has_disagreement`, `build_show_notes`. `script.py` re-imports what it and the tests use.
  - Move `drawSources` and `useScript` from `app.js` into a new `static/sources.js`, loaded before `app.js` in `index.html` with `?v={{V}}`.
  - Don't touch `scripts/baselines/file-size.json` yet; Task 6 lowers it to the final sizes.
  - Files: `script.py`, `notes.py`, `app.js`, `sources.js`, `index.html`, the baseline file, `tests/test_prompt_golden.py`. (AC-005.3 baseline)
- [ ] 2. **Topic logic, pure.** Add `src/pdf_podcast/topics.py` with:
  - `skim(source, cap=6000)`: title, then heading-like lines (short lines with no closing punctuation), then the first sentence of each paragraph, in order, until the cap; text with no blank lines falls back to its start
  - `skim_all(sources, total=24000)`
  - `TOPIC_SYSTEM`, `TOPIC_SCHEMA` and `topic_prompt(skims)`
  - `clean_topics(raw, included_ids)`: drop unknown or empty sources, empty labels and case-insensitive duplicate labels; trim label to 40, about to 140 and angles to 200; keep at most 10 topics and 3 angles; give ids `t1…`; raise `ProviderError("Couldn't find topics in these sources. Try again, or type a focus.")` if fewer than 3 remain
  - `source_key(sources)`
  - `steer_lines(topics)`, which returns `([] , [])` when no topic is More or Leave out, and otherwise the lines for the notes and the script

  - In `providers.py`, make `_find_script` return the JSON of any dict found under `structured_output`/`structuredOutput`, not only one with `turns` and `title`, so Grok CLI's structured output works for topics (with a unit test).

  Tests go in `tests/test_topics.py`. (AC-005.1, AC-005.5)
- [ ] 3. **Server: suggest, choose, clear.**
  - `_start_topics` in `episode_jobs.py`, `_run_topics` in `jobs_more.py`, and the `PUT` handler in `episode_create.py`; two route lines each in `server.py` (keep it ≤350 lines).
  - `public_view` exposes topics as above and `work` while busy.
  - Clear topics on source add, tick and untick; apply the finish-time guard and restore the status on failure or Stop.
  - Members: `limits.take(who, "rewrites")` and the heavy slot.

  Tests go in `tests/test_topics_routes.py`, with `complete` faked as in the existing script tests. (AC-005.1, AC-005.2, AC-005.5)
- [ ] 4. **Writing follows the choices.**
  - Add a `steer` argument to `write_cards` (including the chunk `note` path for long sources), `_card_prompt`, `_script_prompt`, `write_script` and `section_prompt`. Each adds its lines only when the steer is non-empty: after the `Focus:` line or the "No focus was given" line in the card and script prompts, and just before the blank line that precedes `NOTES:` in `section_prompt`.
  - `_run_script` and `_run_section` read `meta["topics"]`, ignoring it when its key is stale, and pass `steer_lines`.
  - `tests/test_prompt_golden.py` must pass unchanged. Add steer cases to `tests/test_topics.py`, and a route test that a Write after choices sends the lines (fake `complete` records the prompts). (AC-005.3)
- [ ] 5. **The UI.** Add `static/topics.js` and `static/topics.css` (tokens only), linked from `index.html`, with:
  - a **Suggest topics** / **Suggest again** quiet button beside the Focus label, disabled with the title `Tick a source with text first.` when no included source has text (same rule as the server: `word_count > 0`; the server checks the stripped text, and a source with words always has some)
  - chips as `<button type="button">` with `aria-label="<label>, <choice word>"`, cycling on click (Enter and Space come free); `+` and `−` glyphs and strike-through text, not colour alone; `min-height` and `min-width` 44 px on phone; wrapping flex
  - the hint line (`aria-live="polite"`)
  - angles as buttons that append to Focus (new line if it isn't empty), save through the existing focus `PUT`, or toast `Focus is full. Shorten it first.`
  - everything disabled while `busy(ep)`; a failed save reverts the chip and shows the usual toast; the shelf shows `Finding topics` when `work === "topics"`

  Add an `e2e/fixtures.mjs` helper `seedTopics` and `e2e/topics.spec.mjs`. (AC-005.1, AC-005.2, AC-005.4, AC-005.5)
- [ ] 6. **Docs and the whole check.** Lower `scripts/baselines/file-size.json` for `script.py` and `app.js` to their final sizes (they must end no bigger than today: 639 and 1026). Update `specs/architecture.md` (`notes.py`, `topics.py`, `sources.js`, `topics.js`) and the README's feature list; refresh visual snapshots if the Sources screen has one. Then run `bash scripts/check.sh` in full.

## Test strategy

| Criterion | Unit / server (fast, no network) | Browser (`desktop`, `desktop-safari`, `phone`) |
|---|---|---|
| AC-005.1 | `test_topics.py`: skim caps and order, `clean_topics` drop/cap/trim/dedupe and under-3 failure. `test_topics_routes.py`: 202 and saved result, 400 with no text, 409 busy, member counts one rewrite and holds the heavy slot, 429 over limit, owner unlimited, failure keeps status and Focus and old topics, Stop saves nothing, other account's episode 404. Golden test proves the prompts are unchanged; a route test with a counting fake `complete` proves that opening an episode, adding a source and writing with no topics make no extra call. `ProviderFailure` from the model shows members the spec's message, not the generic one. Stop fired during `complete()` saves nothing. | `topics.spec.mjs`: press Suggest with `page.route` faking the POST and the following GETs; working banner, then chips and angles. Disabled button and title when no source has text. Hint line shows about and source title for the tapped or focused chip. Button reads **Suggest again** once topics exist. |
| AC-005.2 | Routes: PUT saves, bad id or choice 400, busy 409, stale 409; the view on a "second device" (a fresh GET) shows the choice. | Seeded topics: tap cycles the states on phone; Tab plus Enter and Space cycle on desktop; aria-label changes; chip box ≥44×44 px on phone; chips disabled while busy; no horizontal scroll at 360 px; reload keeps the choice; failed PUT (`page.route` 500) reverts. |
| AC-005.3 | Golden prompts unchanged with no or neutral choices; steer lines in card, chunk-note, script and section prompts; route test that Write and Rewrite section send them; Leave out of everything ends with `The notes came back without claims.` and keeps the old script; Debate with no disagreement behaves as today. | none (server behaviour) |
| AC-005.4 | none (client only) | Tap an angle into an empty and a non-empty Focus; full Focus shows the toast and nothing changes; disabled while busy. |
| AC-005.5 | Routes: add, tick or untick clears topics; finish-time guard discards; Suggest again replaces and clears choices and keeps Focus; the view sends `null` for a stale key; old episodes without `topics` view and write as today; share page and feed responses unchanged. | `<b>x</b>` in a label, an about line and an angle shows as text; after unticking a source the chips disappear and Suggest is back. |

About 10 browser tests. Visual snapshot of the Sources panel with chips, phone and desktop, light and dark, goes to `sdd-validate`.

## Risks and stop points

- **Prompt drift:** the golden test in Task 1 must be written and green before any prompt code changes. If it fails after Task 4, fix the code, never the golden strings.
- **Status after failure:** if restoring the previous status turns out to conflict with how the banner or shelf reads `error`, stop and ask rather than leaving `status: "error"` on a recorded episode.
- **Member error text:** don't change `errors.py`; wrap as described under Failure.
- **`server.py` at 333 lines:** if the routes push it past 350, move the topic routes into the episode mixins rather than raising the limit.
- **Model quality:** a weak model may return fewer than 3 grounded topics on a short source. That correctly ends as the failure message; don't loosen the rules without asking.
- **New dependency, data migration, or any change to the share page or feed:** none are planned. Stop if one seems needed.

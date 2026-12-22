# 006 Listening stats for share links: plan

Status: Agreed

Spec: [requirements.md](requirements.md). Decisions: D-060 to D-065. ADR: [0004](../../../docs/adr/0004-listen-reports-under-share-links.md) (amends 0003).

## Approach

1. **One stats file per link**, `READCAST_AUTH_DIR/listens/<key>.json`, where `<key>` is the first 32 hex characters of `sha256(token)`. The raw token never appears in a file name. A damaged file then stops counting only for its own link, and deleting a link deletes exactly one file. The folder is `0700` and the files are `0600`, written with `authfiles.atomic_write`.
2. **Every write holds the auth folder's one lock** (`authfiles.dir_lock`), the same lock `Shares._update`, `Accounts.remove` and the CLI hold. A report re-reads `shares.json` under that lock and writes only if the token is still a link. Stop sharing, delete episode, remove account and `stop-sharing` delete the stats file inside their own lock. So a report can never bring stats back or leave a file without its link (AC-006.5), and the episode lock is never taken.
3. **A new pure module, `listens.py`**, holds every counting rule (caps, threshold, 6-hour window, daily cap, Last played). It takes `now` and `today` as arguments, so unit tests cover every edge without clocks or a server.
4. **`POST /s/<token>/listen`** is served by `share_page.py` through the existing share dispatcher. It reads the current take id and duration from `take.json` without the episode lock, using a new `takes.current_light(episode_id)` (`take.json` is replaced atomically, so a lock-free read sees the old or the new take and never half of one). The gate change is one branch: under `/s`, a `POST` goes to the listen handler and other non-`GET`/`HEAD` methods keep today's `405`.
5. **`GET /api/episodes/<id>/share/stats`** sits behind the ownership check, like `/share`. It is a separate request from `/share`, so a failed stats load never stops the dialog from opening. The listener page gets a new file, `static/share-report.js`. It measures listening, sends the reports and knows nothing about the page's look. `share.js` only calls it when a take is shown.

## Alternatives rejected

- **One `listens.json` for every link.** One damaged file would stop counting for every link, against the spec's per-link rule, and every report would rewrite every link's stats.
- **Stats inside `shares.json`.** A busy share page would rewrite the link table every 30 seconds, and damaged stats would put the links themselves at risk.
- **Stats in the episode folder.** This was ruled out by the spec. Stats would count towards the member's storage cap, would block `migrate --undo`, and would put writes under the episode lock.
- **`navigator.sendBeacon` for reports.** Its `text/plain` body and missing `Content-Type` control make it harder to validate. `fetch(..., {keepalive: true})` has the same delivery on tab close in current browsers and sends `Origin`, so the same-origin rule holds as it is.
- **Adding stats to the `/share` answer.** A damaged stats file or slow read would then block the link itself, against AC-006.1's "the link, Copy, Share… and Stop sharing still work".
- **Measuring Heard from `timeupdate` jumps.** `audio.played` (a `TimeRanges`) already gives "seconds that actually played at least once, ignoring repeats and skips". It resets when `src` changes, which matches "a new take is a new play".

## Data and API changes

- **New folder `READCAST_AUTH_DIR/listens/`**, with one file per link that has counted something. The file body is `{"v": 1, "plays": int, "listened": float seconds, "finished": int, "last": ISO-8601 UTC or null, "day": "YYYY-MM-DD" (server local date), "day_plays": int, "open": {play_id: {"take", "start", "seen", "listened", "heard", "done": bool}}}`. Here `start` and `seen` are epoch seconds, where `seen` is the time of the play's latest counted report, and `done` records that this play was already counted as finished. Nothing else is stored.
- **Damaged file:** exists, but doesn't parse to `v == 1` with the right types. It is never rewritten: a report gets `204` and is not counted, and `/share/stats` answers `500` with `Couldn't load listening stats.`. A delete removes it anyway.
- **New route `POST /s/<token>/listen`.** The body is JSON with exactly these keys: `{"take": "<12 hex>", "play": "<22 URL-safe chars>", "listened": number, "heard": number}`. The answers are:
  - `204`, counted or ignored;
  - `404`, the gone page;
  - `400`, one line;
  - `413`, a body over 1 KB.
  `GET`/`HEAD` on `/s/<token>/listen` already answer the gone page, because `listen` isn't in `KINDS`. Other methods on that path answer `405` with `Allow: POST`.
- **New route `GET /api/episodes/<id>/share/stats`.** It answers:
  - `200 {"plays", "listened", "finished", "last"}` (`last` is ISO UTC or null);
  - `404` when the episode isn't shared or isn't the caller's;
  - `500 {"error": "Couldn't load listening stats."}` when the file is damaged.
  There is no busy check and no limit check.
- **Migration:** none. A missing file means zero.
- **Rollback:** revert the merge and restart. The `listens/` folder is then just ignored. Deleting the folder is safe and loses only stats. `migrate --undo` is unaffected, because it already needs `stop-sharing` first and that deletes the stats.

## Tasks

Each task is one commit that leaves `bash scripts/check.sh --feature <its tests>` green. The builder ends with the full `bash scripts/check.sh`.

- [x] 1. **Counting rules and the stats store** (AC-006.4, AC-006.5). This task adds the new `src/pdf_podcast/listens.py`, with these functions:
  - `key(token)`;
  - `path_for(dir, token)`;
  - `load(dir, token)`, which returns the figures, `None` for no file, or raises `Damaged`. Don't use `authfiles._read_json`, because it returns `None` both for a missing file and for an unreadable one. `FileNotFoundError` means no file. Any other `OSError`, `UnicodeDecodeError` or `ValueError`, or the wrong shape, means `Damaged`, and a damaged file is never written over;
  - `record(dir, token, take_id, duration, play, listened, heard, now, today)`, which returns True when it counted something;
  - `delete(dir, tokens)`, which the caller runs while holding the lock.

  Inside `record`, under `dir_lock`, the steps run in this order:
  1. Check the token is still in `shares.json`, or do nothing.
  2. Load the file. If it is damaged, return False.
  3. If `duration <= 0`, ignore the report.
  4. If the play is open and its `start` is more than 6 h ago, ignore the report. Expired plays stay in `open` as tombstones, so they can't come back as new plays. Prune only plays whose `start` is more than 12 h ago. The page also stops reporting a play 6 h after it began.
  5. If the play is open but tied to another take, ignore it.
  6. If the play is new:
     - require `listened >= 10`, or `duration < 10` and both `listened >= duration / 2 - 0.5` (playback is at most `2×`) and `heard >= duration - 0.5`. Check heard after step 8's cap;
     - reset `day`/`day_plays` when `today` changed;
     - ignore it when `day_plays >= 200`;
     - count the play, with listened capped at `min(reported, 45, 3 * duration)`.
  7. If the play is already open, cap listened at `min(reported, prev + (now - seen) + 5, 3 * duration)` and never lower it.
  8. Cap heard at `min(reported, duration, 2 * listened + 5)` and never lower it.
  9. Count finished once, when heard reaches `0.9 * duration`.
  10. Set `seen` and `last` only when something grew.

  The task also wires `delete` into `Shares.stop`, `Shares.stop_all` and `shares.prune_account`, inside the lock they already hold, and *after* `shares.json` has been written, so a failed write doesn't drop stats. `listens/` is removed when it becomes empty. Check that `readcast migrate --undo` is not blocked by a `listens/` folder, empty or not, once every link is stopped. A delete removes the file even when it is damaged, and ignores a file that is missing.

  Tests go in `tests/test_listens.py`. They cover every cap and its boundary, the daily-cap reset, the 6 h expiry (a report for an expired play is ignored, and doesn't become a new play), a forged short-recording play with `listened = 0` not being counted, the take tie, never lowering a figure, repeated and out-of-order reports, Last played moving only when something grew, the threshold for short recordings, and file modes. They also cover a damaged file left byte-for-byte untouched, a restart (a new process reads the same file), and deletion by each of the four paths. A thread race fires reports during `stop()` and asserts that no file is left and nothing came back. A test also checks that the stored keys are exactly the allowed set.
- [x] 2. **The report route** (AC-006.3, AC-006.4, AC-006.5).
  - Add `takes.current_light(episode_id)`, which returns `(take_id, duration)` or None and takes no lock. It uses the same fallback as `takes._current`: with no `take.json`, the id comes from `_stamp(folder)` and the duration from `meta.json`. So older episodes report against the same take id that `/transcript` gives the page. It returns None on `OSError` or `AccountGone`.
  - In `gate.py`, under `self._sharing`, send `POST` to `self._share_listen(raw)`, and every other non-read method to `self._share_not_allowed(raw)`. `share_page.py` decides `Allow: POST` or `Allow: GET, HEAD` from the path shape; `gate.py` doesn't.
  - In `share_page.py`, add `_share_listen`:
    1. Check only the path *shape*, `["", "s", <anything>, "listen"]`. Answer any other shape with `405`, `Allow: GET, HEAD`, exactly as today. Don't check the token here: a malformed token on the listen path (`POST /s/bad/listen`) must get the gone `404`, not `405`.
    2. Read `Content-Length`. If it is missing, not digits, or comes with `Transfer-Encoding`, answer `400`. If it is over 1024, answer `413` and set `close_connection`.
    3. Read the body.
    4. Run the same constant-work `lookup` as GET (`TOKEN.fullmatch`, otherwise `DUMMY`, plus the `HEX32` checks on the path and query, as in `_share_request`). If any of these fails, answer the gone `404`.
    5. If the episode has no `episode.mp3`, answer `404`.
    6. Validate strictly. That means exact keys, `take` matching `[a-f0-9]{12}`, `play` matching `[A-Za-z0-9_-]{22}`, no booleans, and finite numbers from 0 to 1e7. If anything fails, answer `400` with one line.
    7. If `take` isn't the current take, answer `204`.
    8. Otherwise call `listens.record(..., now=time.time(), today=date.today().isoformat())` and answer `204`.
  - `_share_not_allowed(raw)` answers `/s/<token>/listen` with `PUT`/`DELETE`/`PATCH` with `405 Allow: POST`.
  - The headers stay those of `/s` (`noindex`, `no-referrer`, `no-store`), with no `Set-Cookie`.
  - Tests go in a new `tests/test_listen_routes.py`, run against a real `ReadcastServer` on a temp home:
    - every status above, including `GET` and `HEAD` on `/s/<token>/listen` (the gone `404`), `PUT`/`DELETE`/`PATCH` there (`405 Allow: POST`), and `POST /s/<malformed>/listen` (the gone `404`);
    - an episode with no `take.json` counts reports against its stamp id;
    - cross-site `403`;
    - a stopped, disabled or wrong token returns a body byte-identical to the GET gone page;
    - other `/s` paths still `405 Allow: GET, HEAD` for `POST`;
    - the log line shows `/s/***` and never the body (capture `log_message`);
    - no `Set-Cookie`, and the `Cookie` header is ignored;
    - writes don't take `episode_lock` (patch it to fail if entered).
  - Add the new route to the route tables in `tests/test_auth_routes.py`, `tests/test_isolation_routes.py` and `tests/test_share_hardening.py`, wherever they list `/s` methods.
- [ ] 3. **The stats API** (AC-006.1, AC-006.5).
  - In `share_api.py`, add `_share_stats(episode_id)`. Route it from `server.py` by extending the existing `rest == "/share"` GET line to also match `"/share/stats"`. `server.py` is at 348 lines and must stay at or below 350, so add no new lines there, and put the logic in `share_api.py`.
  - The answers are those in Data and API changes.
  - Tests go in `tests/test_share_routes.py`:
    - 200 figures after some recorded reports;
    - 200 zeros when there's no file;
    - 404 when the episode isn't shared;
    - 404 for another member's episode, and for the owner asking about a member's episode;
    - 500 with the line when the file is damaged;
    - works while a job is marked running;
    - Stop sharing, then Create link, shows zeros;
    - disable then enable keeps the figures;
    - re-recording keeps the figures.
- [ ] 4. **The listener page reports** (AC-006.2). This task adds `static/share-report.js`, about 80 lines, loaded by `share.html` *before* `share.js`.
  - It exposes `shareReport.watch(audio, base)` and `shareReport.take(takeId, duration)`. `share.js` calls `take()` from `show()` whenever a take is shown, including a take switch, and it must do so *before* setting `audio.src`. Changing `src` clears `audio.played`, so the old play's final report has to be sent first.
  - On a new take, it sends the old play's final report if anything grew, then starts a fresh play id. The id is 16 random bytes from `crypto.getRandomValues`, base64url, 22 characters, and is kept only in a variable.
  - Listened is wall-clock time while the audio is playing: add `performance.now()` deltas between `timeupdate`s when `!audio.paused && !audio.seeking && audio.readyState >= 3`, with each delta capped at 1.5 s. Reset the tick time on `pause`, `waiting`, `seeking` and `ended`, and add the tail delta before sending on `pause`, `ended`, `visibilitychange` and `pagehide`. A throttled background tab may undercount, which the spec allows.
  - Heard is the sum of `audio.played` ranges, capped at `duration`.
  - The threshold is reached at listened ≥ 10, or at `ended` when `duration < 10`. From then on it sends a report:
    - at once;
    - every 30 s while playing;
    - on `pause`, `ended`, `visibilitychange` to hidden, and `pagehide`.
  - It skips a report when nothing changed since the last one sent. Each report is `fetch(base + "/listen", {method: "POST", keepalive: true, headers: {"Content-Type": "application/json"}, body})`, with errors swallowed and no retry.
  - It adds no cookie, no `localStorage` and no DOM.
  - Tests go in `e2e/share-page.spec.mjs`, using the fixture episode:
    - reports are captured with `page.route`, and their bodies have exactly the four keys;
    - `document.cookie` is unchanged and the `localStorage` keys are unchanged;
    - aborted reports (`route.abort()`) leave playback, seeking and the transcript working;
    - a take switch makes a new play id;
    - no report is sent below the threshold;
    - a `404` on `/listen` (the link stopped mid-play) is dropped quietly and does *not* show the gone view;
    - a recording shorter than 10 s reaches the threshold on `ended`;
    - `pause` sends a report, and a second `pause` with nothing new sends none.
  - **Timing:** native `<audio>` plays in real time. `page.clock` doesn't speed it up, and `playbackRate` doesn't shorten wall-clock listening. So:
    - use a recording shorter than 10 s for the threshold-on-`ended` test (generate one in the test fixture, as the existing fixtures do);
    - use one real 10–12 s play at `1×` for the 10-second threshold test;
    - don't test the 30 s interval in the browser; keep it a named constant checked by reading the code path.
  - Start playback by a real click/tap (and `Space` on desktop), not only `audio.play()`. Keep the new tests under about 45 s of wall time per project.
  - The page's existing visual snapshots must not change. Do not update them.
- [ ] 5. **The Share dialog shows stats** (AC-006.1).
  - In `index.html`, add `<div id="share-stats" aria-live="polite">` inside `#share-have`, below the link.
  - In `sharing.js`, clear `#share-stats` as soon as the dialog opens. Then, *after* `showModal()` and without blocking it, fetch `/share/stats` once. Guard the fetch with a request counter, so an answer that arrives after the dialog closed, moved to another episode, or after Create link or Stop sharing is dropped:
    - on success, render a `<dl>` with four `div`s (`dt` label, `dd` figure) and the quiet note line (exact text in AC-006.1). Finished reads `N of 1 play` or `N of M plays`;
    - with zero plays, show one line, `No plays yet.`;
    - on any failure (including a network error), show `Couldn't load listening stats.` and a **Try again** button (`button`, 44 px, reachable by `Tab`) that fetches once more.
  - **Create link** draws `No plays yet.` with no request.
  - Add the pure helpers `listenedText(seconds)` and `lastPlayedText(iso, now)`. `lastPlayedText` uses the `Date` local getters (`getDate`, `getMonth`, `getFullYear`, `getHours`, `getMinutes`), so it follows the device's time zone. Months come from a fixed `["Jan", …, "Dec"]` list and hours and minutes are zero-padded, so no locale quirk (`Sept`, `24:05`) leaks in. Show the year only when `getFullYear()` differs from `now`'s. The output must be exactly `21 Dec, 14:05` or `21 Dec 2025, 14:05`.
  - Figures are set with `textContent` only.
  - In the stylesheet that already styles `#share` (find it with `grep -l share src/pdf_podcast/static/*.css`), lay out two columns on narrow screens and four on wide ones. Use tokens only (`node scripts/check-tokens.mjs`).
  - Tests go in `e2e/share-dialog.spec.mjs`:
    - figures and the note show for a shared episode with seeded stats;
    - `No plays yet.` after Create link, with no stats request (counted with `page.on("request")`);
    - the load error and **Try again** working, by touch and by `Tab`/`Enter`;
    - an unshared episode shows no stats;
    - close and reopen fetches again, and the figures don't change while the dialog stays open;
    - `1 of 1 play` and `2 of 3 plays`;
    - Copy and Stop sharing still work while the load error shows;
    - a slow stats answer that arrives after Stop sharing doesn't draw;
    - the `dt`/`dd` pairs (each label is read with its figure);
    - at 360 px, two rows with no sideways scroll;
    - the formats checked via `page.evaluate` under `timezoneId` and a fixed clock;
    - new snapshots: stats, no plays and error, at 360 px and desktop, light and dark (12 pictures).

  Existing dialog snapshots that change because of the new block need the owner's look in validation. Name them in the commit.
- [ ] 6. **Records and docs** (all). Update `specs/architecture.md`, which needs `listens.py`, `share-report.js` and the new routes, and add the tests to `specs/traceability.md`. Run the full `bash scripts/check.sh`. Leave the capability files to `sdd-replan`.

## Test strategy

| Criterion | Unit / server | Browser (phone 360 px touch, desktop keyboard and mouse) |
|---|---|---|
| AC-006.1 | `test_share_routes.py` (stats API answers, isolation, job running) | `share-dialog.spec.mjs`: figures, formats, no plays, error + Try again (touch and `Tab`), unshared, 360 px wrap, screen-reader labels via `dt`/`dd` roles, snapshots |
| AC-006.2 | (none: browser-only behaviour) | `share-page.spec.mjs`: report shape, threshold, failures ignored, take switch, no cookie or `localStorage`, unchanged snapshots |
| AC-006.3 | `test_listen_routes.py` and the route tables | (none) |
| AC-006.4 | `test_listens.py` (every cap and boundary) and `test_listen_routes.py` (validation) | (none) |
| AC-006.5 | `test_listens.py` (deletes, damaged, restart, race) and `test_share_routes.py` (disable/enable, re-record, Create link after Stop) | (none) |

Browser specs run on the existing `phone` (iPhone 13, touch), `desktop` (Chrome) and `desktop-safari` projects in `playwright.config`. Note that the iPhone 13 project is 390 px wide; the 360 px checks set the viewport explicitly.

## Risks and stop points

- **Stop and ask** if any of these comes up:
  - a new dependency;
  - a change to `shares.json`'s format;
  - `server.py` going over 350 lines;
  - `app.js` growing;
  - any listener-page snapshot changing;
  - needing the episode lock in the report path;
  - a spec rule that can't be met as written.
- **Lock contention:** reports take the auth folder lock that sign-in also uses. Each write is one small file, and reports come about once every 30 s per play, so the extra wait is microseconds. If tests show sign-in slowing down, stop and report rather than add a second lock.
- **Clock jumps:** `now - seen` uses `time.time()`. A clock set backwards only makes the cap stricter, because a negative interval is treated as 0.
- **Browsers that drop `keepalive` on close** (some older iOS versions): the spec already accepts that up to 30 s goes uncounted.
- **RISK-013 style quality risk:** none, because no model calls are involved.

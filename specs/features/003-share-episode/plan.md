# 003 Share one episode by link: plan

Status: Agreed

Spec: [requirements.md](requirements.md). Decisions: `specs/interview/decision-log.md` D-042 to D-048. Design: [ADR 0003](../../../docs/adr/0003-share-links-and-one-step-recordings.md). Current behaviour: `specs/capabilities/access.md`, `specs/capabilities/feed.md`, `specs/capabilities/sharing.md`. Read the spec first; this plan doesn't repeat the criteria.

**The live service runs from this repository's `master` working tree** (`readout.service`, `WorkingDirectory=%h/Code/pdf-podcast`) and reads `static/` from disk on every request. Build only in the `feat/003-share-episode` worktree. Never restart the service, and never read or write the live `episodes/` or `~/.config/readcast/`. Every test uses temp `PDF_PODCAST_HOME` and `READCAST_AUTH_DIR`.

## Approach

1. **A recording is published in one step (AC-003.4).** Today `_run_render` writes `episode.wav`, `episode.mp3`, `words.json` and `recorded.json` in place while it runs, and changes the voices and pace in `meta.json` before it starts. A listener could hear half a new file with the old transcript. The new module `src/pdf_podcast/takes.py` fixes this at the source, for the app and the link alike:
   - The render writes every output under a staged name: `episode.next.wav`, `episode.next.mp3`, `words.next.json`, `recorded.next.json` and `take.next.json`. Nothing the listener reads is touched while it runs.
   - **`take.json`** is new. It describes one finished recording: `{"v":1, "id": <12 random hex>, "chapters", "cues", "duration", "host_voice", "guest_voice", "speed", "music"}`. Only a commit writes it, so a race on `meta.json` (a rename landing during a commit) can never pair a new recording with old cues.
   - **One lock per episode.** `takes.episode_lock(episode_id)` is a per-(account, episode) `threading.RLock`. Renders are threads of the server, so every reader and writer of a recording is in one process. **Every read-modify-write of `meta.json` takes it:** `store.update_meta(episode_id, **fields)` does load, change and save under the lock. `jobs._update` and every other `load_meta` … `save_meta` pair in `src/` (including `interrupt_stuck` and the handlers in `episode_jobs.py` and `server.py`) go through it. A grep test finds no `save_meta(` outside `store.py`.
   - **Commit**, holding the lock:
     1. If the account is gone (`jobs._account_is_gone()` or `store.ensure_parent` raises `AccountGone`), discard and stop. A commit never re-creates a removed folder.
     2. Write the journal `commit.json` = `{"v":1, "moves": [[staged, live], …]}` (atomic tmp + replace).
     3. `os.replace` each staged file over its live name, in the order wav, mp3, words, recorded, take. A move whose source is gone is already done.
     4. Update `meta.json` from `take.json`: `status: done`, `message`, `error: ""`, `progress: {}`, `chapters`, `cues`, `duration` and `music`.
     5. Delete `commit.json`.
   - **Settle:** whoever takes the lock first rolls forward a `commit.json` left behind: steps 3 to 5 again, all idempotent, so `meta.json` always ends in step with `take.json`. The start-up passes do the same for every episode **before** `interrupt_stuck`, so a commit that a crash cut short ends as `done`, not as an error. They also delete stray `*.next.*` files that have no journal (a render the restart cut off).
   - **Stop or failure:** the render's `_Cancelled` and `Exception` branches call `takes.discard(folder)`, which takes the lock and deletes the staged files (never while a journal exists). The live recording is untouched, so the link keeps playing it with its own transcript, voices and pace.
   - **Readers on the link** call `takes.snapshot(episode_id)`, which, under the lock, settles, then reads `take.json`, `recorded.json` and the stored `words.json` through `timing._cached(folder)` (so an older episode without a WAV still matches its MP3, and nothing is ever measured). It opens no file. Only the audio route calls `takes.open_audio(episode_id, take_id)`, which, under the lock, checks the take and opens `episode.mp3`, returning `(handle, size)`. The caller closes the handle in `finally`. The open handle keeps the old bytes readable even if a commit replaces the file a moment later.
   - **Older recordings** have no `take.json`. A start-up pass, `takes.backfill()`, writes one from `meta.json` for every episode with audio and no take (nothing is recording at start-up, so the voices in `meta.json` are the recorded ones). If one is still missing, `snapshot` builds the same dict from `meta.json` without writing it.
   - The app's own readers (`public_view`, `media._audio`, the feed, `load_words`) keep their paths. They now also stop seeing half-written files during a recording, which is a quiet fix for the owner.
2. **A listener mid-play when a new recording lands.** The listener page asks for `/s/<token>/audio?take=<id>`. If `<id>` isn't the current take, the audio route answers `404`. On any audio error the page fetches the transcript once:
   - If it answers `404`, it shows the "doesn't work any more" message.
   - If its `take` differs, it loads the new take at the same position (clamped to the new length) and keeps playing or paused as it was.
   - If the take is the same, it shows "The recording would not play. Try again." with a **Try again** button, and never reloads on its own, so it can't loop. Without `?take=` the current take is served (a chat app's preview, a plain `HEAD`).
3. **Covers follow the title, however it changed (AC-003.4).** Today the cover file `cover-2.png` is deleted only by the rename handler. Replace that with a cover named by what it shows: `cover-3-<first 12 hex of sha1(json [title, kinds, shape])>.png`, where title is the episode's current title, kinds come from the sources and shape is `episode_shape` of the recorded script. `media.ensure_cover(episode_id)`, under `episode_lock`, works out the key (the shape from the committed `recorded.json`), draws the cover into a unique temp file and `os.replace`s it into place when it's missing, deletes any other `cover-*.png` in the folder, and returns the PNG bytes it read while still holding the lock. So no reader sees a half-written or just-deleted cover. The app, the feed and the link all use it. The render draws its ID3 cover into a temp file and deletes it after tagging.
4. **Share links live next to the accounts.** The new module `src/pdf_podcast/shares.py` holds `shares.json` in `READCAST_AUTH_DIR` (`0600`, atomic writes, every write under the existing `.lock` through `authfiles.dir_lock`, stat-key reload exactly like `Accounts`). Rows: `{"v":1, "links": {token: {"account": id, "episode": id, "created": iso}}}`. The token is `secrets.token_urlsafe(24)` (32 characters, 192 bits). Kept raw, as D-043 item 9 decided.
   - `create(account, episode)`: under the lock, returns the existing token for that episode or makes one. Two tabs get the same link.
   - `stop(account, episode)`, `stop_all(account)` (returns the count), `counts()` (per account), `ids_for(account)` (the shared episode ids, for the **Shared** labels), `token_for(account, episode)`.
   - `lookup(candidate)`: compares the candidate with **every** stored token with `hmac.compare_digest`, never stopping early, then always does exactly one `accounts.by_id` (a dummy id when nothing matched). A match counts only if the account exists and is active. Returns `(account_id, episode_id)` or `None`.
   - `Accounts.remove` deletes that account's rows in the same locked write that prunes its sessions and usage.
   - The server's `AccountsAuth` gains `shares`. `store_views` reads the shared ids through a module-level `shares.shared_ids(account)` helper, keyed by `auth_dir()` as `accounts.shared()` is today (so tests with their own `READCAST_AUTH_DIR` stay apart), so every `public_view` and `list_episodes` row carries `"shared": bool` and nothing else about the link.
5. **The public routes sit in the gate, before the session check**, in the new `SharePageMixin` (`src/pdf_podcast/share_page.py`). Order in `GateMixin._dispatch`:
   1. Reset `self._sharing = False` at the top of `_dispatch`, with `_cookie_header` and `_account`. If the **raw** path (`self.path` up to the first `?`, never `urlparse`, which drops `;params`) is `/s` or starts with `/s/`, set `self._sharing = True` before anything else.
   2. The same-origin check stays first: a cross-site `POST` gets `403`, as everywhere.
   3. `/s` or `/s/…` with a method other than `GET`/`HEAD` → `405` with `Allow: GET, HEAD`, before any lookup.
   4. Otherwise `self._share_request(path)`. The session is never read, so no `Set-Cookie` is ever sent and nobody is signed in.

   `_share_request` accepts exactly `["", "s", token]` and `["", "s", token, kind]` with `kind` in `audio`, `cover`, `transcript`. The token must match `^[A-Za-z0-9_-]{32}$`, but a malformed one still runs the same `lookup` loop, with a fixed 32-character dummy in its place, so every comparison has equal lengths and the timing is the same. A `;`, `%` or any character outside the token alphabet makes the path malformed. Then `with account_scope(account):` and the episode folder must hold `episode.mp3`. Anything else (`/s`, `/s/`, a trailing slash, `..`, percent-encoding, an extra segment, an episode id anywhere, a wrong, stopped or disabled token) → the one **gone page** (`404`, HTML): "This link doesn't work any more. Ask the person who sent it for a new one."

   While `_sharing` is set, `send_header` drops any `Cache-Control` and `Set-Cookie` a responder sends, and `end_headers` adds `Cache-Control: no-store`, `X-Robots-Tag: noindex` and `Referrer-Policy: no-referrer`. So every answer under `/s`, errors included, carries all three without each responder remembering. `log_message` masks `/s/<anything>` as `/s/***`, as it does for `/feed/`.
6. **What the link serves:**
   - `/s/<token>`: `static/share.html` through `versioned()` (so a cache can't pair it with old scripts) and filled server-side (all values HTML-escaped): `<title>` and `og:title` (current title), `og:description` (current one-line summary, `script.dek`), `og:image` (`<base>/s/<token>/cover`, absolute, where `<base>` is the same public address the dialog uses: `READCAST_PUBLIC_URL`, else `self._base()`), `og:type website`, `<meta name="robots" content="noindex">`, the base path `/s/<token>` for its fetches, and a place key (first 12 hex of `sha256(token)`) for its storage. No episode id, username, sources, notes or feed link.
   - `/s/<token>/transcript`: JSON from `takes.snapshot`: `{"take", "title", "dek", "duration", "chapters", "cues", "turns": [{"speaker", "section", "text"}], "names": {"host", "guest"}, "words": {"turns": [...]} }`. Names are resolved on the server from the **recorded** script (`recorded.json`'s `names`), else the take's voice names. Never from the current `script.json`, which may hold a newer import. Only the title and `dek` come from the current script. Nothing else from either.
   - `/s/<token>/audio`: the take's MP3 with `Range` (`206`), `Accept-Ranges: bytes`, `Content-Disposition: inline`. Refactor `media._audio` into a `_send_audio(handle, size, filename)` that both use.
   - `/s/<token>/cover`: the bytes from `ensure_cover`.
7. **The signed-in API** is the new `ShareApiMixin` (`src/pdf_podcast/share_api.py`), wired in `server.py` by one branch for `rest == "/share"` in `_get`, `_post` and `_delete`. It sits behind the existing ownership pre-check (`_is_theirs`) and has **no** busy check and no limit check.
   - `GET /api/episodes/<id>/share` → `{"shared": false}` or `{"shared": true, "url", "private"}`.
   - `POST` → `409 "Record this episode before sharing it."` when there's no `episode.mp3`; otherwise create-or-return, `200` with the same shape.
   - `DELETE` → stops sharing, `200 {"shared": false}`, also when there was no link.
   - `DELETE /api/episodes/<id>` stops the link before deleting the folder.
   - **The public address:** `READCAST_PUBLIC_URL` from the environment when it is a valid `http(s)://host[:port]` (a trailing `/` is dropped; anything else is ignored with one warning at start-up), else `self._base()`. `netrules.private_address(url)` is true for `http`, `localhost`/`*.localhost`, loopback, private, link-local and CGNAT (`100.64.0.0/10`, Tailscale) IPs, IPv6 ULA, hosts ending `.local`, `.lan`, `.internal`, `.home.arpa` or `.ts.net`, and single-label hosts.
8. **The listener page is the Listen view, without the app around it.** Task 1 moves the player and read-along code out of `app.js` (1,277 lines, baselined) into `static/listen.js`, which both `app.js` and the new `static/share.js` use. Nothing is copied. `share.js` keeps its own storage: `readcast-listen-<place key>` for the position, `readcast-listen-rate` and `readcast-listen-mark` for speed and highlight mode. It never calls `core.js`'s `store` or `api`. `share.html` has no theme script, so `tokens.css` follows the device.
9. **In the app**, the new `static/sharing.js` holds the **Share** button, the dialog and the **Shared** label. `app.js` only calls it from the episode tools (next to Delete) and the shelf row. Unlike Delete, **Share** is never disabled while a job runs. The dialog reuses the feed dialog's look (`dialog.feed`) and copy-with-selection fallback. **Share…** shows when `navigator.share` exists and `matchMedia("(pointer: coarse)")` matches; **Copy** always.
10. **On the machine:** `readcast list-users` gains a **Shared** column; new `readcast stop-sharing <username>` (needs a terminal, asks for the username again, unless there's nothing to stop); `readcast migrate --undo` refuses while `shares.json` has any row.

## Alternatives rejected

- **One folder per recording (`takes/<id>/…`) with a pointer file.** That's one rename to commit and crash-safe by nature, but every reader of `episode.mp3` changes, older episodes need a layout migration on live data, and `migrate --undo` back to 001 would break for re-recorded episodes. Staged names with a journal keep the layout and give the same guarantee to every reader that takes the lock.
- **Keep a separate copy of each recording for the link.** It doubles storage for members on a 2 GB cap and still needs the same care while copying.
- **Only lock, no journal.** A power cut mid-commit would leave a new MP3 with the old transcript. The journal costs one small file and makes start-up finish the job.
- **Keep the take in `meta.json`.** `meta.json` has many writers without a lock (rename, music toggle, status), so a lost update could undo a commit's cues. `take.json` has exactly one writer.
- **Serve whichever MP3 is current, with no `?take=`.** A listener mid-play during a commit would get bytes of the new file at the old offsets, out of step with the transcript.
- **Hash tokens like passwords.** Already decided against (D-043 item 9): the dialog must show the link again.
- **Look up the token with a dictionary.** It's faster, but the spec asks that timing reveal nothing; a handful of links makes a full loop free.
- **Render the listener page with the app shell and hide parts.** One missed element would leak the owner's library. A separate page that never loads `app.js` can't.

## Data and API changes

**Episode folder** (no layout change; nothing is moved):

| File | Writer | Notes |
|---|---|---|
| `take.json` | commit; start-up backfill | new, described above |
| `*.next.*` | the render, while it runs | deleted on stop, failure or start-up |
| `commit.json` | commit | exists only between the first and last rename |
| `cover-3-<key>.png` | `ensure_cover` | replaces `cover-2.png`, which the first `ensure_cover` deletes |

**`READCAST_AUTH_DIR/shares.json`**: new, as in Approach 4.

**HTTP:**

| Route | Who | Change |
|---|---|---|
| `GET`/`POST`/`DELETE /api/episodes/<id>/share` | signed in, own episode | new (Approach 7) |
| `DELETE /api/episodes/<id>` | signed in | also stops the link |
| `GET /api/episodes`, `GET /api/episodes/<id>` and every `public_view` | signed in | rows gain `"shared": bool` |
| `GET`/`HEAD /s/<token>`, `/s/<token>/audio[?take=]`, `/s/<token>/cover`, `/s/<token>/transcript` | anyone | new (Approaches 5 and 6) |
| any other method on `/s…` | anyone | `403` cross-site, else `405` |

**CLI:** `list-users` (**Shared** column, disabled accounts included), `stop-sharing <username>`, `migrate --undo` refusal: "Run `readcast stop-sharing owner` first: share links would stop working."

**Environment:** `READCAST_PUBLIC_URL` (optional). Document it in the README and in a new `.env.example`.

**Undo:** stop the service, check out the commit before the merge, start it.
- Older code ignores `take.json`, `shares.json` and `cover-3-*.png`, and redraws `cover-2.png` when it's missing. Links stop working, which is the safe direction.
- `migrate --undo` works once `stop-sharing owner` has run.
- Before checking out older code after a crash, start the new code once, so that any `commit.json` is settled.
- No data has to be converted back.

## Tasks

Each task is one commit on `feat/003-share-episode` that leaves `bash scripts/check.sh --feature <its Python tests>` green. Browser tests run in the full check, which ends Tasks 1, 5 and 6. Commits end with `Spec: 003`.

- [x] 1. **Make room and a safety net (Boy Scout rule, no behaviour change).**
  - First write `e2e/listen.spec.mjs` against today's code and see it pass on all three projects. It seeds one recorded two-voice episode (below) and checks: the transcript shows both speaker names; clicking or tapping a word moves the position (read `aria-valuenow` on the big scrubber, so it doesn't depend on the browser decoding MP3); `Space` toggles the play button's label and `←`/`→` move 15 s; the speed button cycles `1×` to `2×`; the highlight picker switches mode; a chapter button jumps.
  - The seed helper is `tests/recorded_fixture.py`: `make_recorded(account_id, seconds=12, duo=True, title=…)` writes, inside `account_scope`, `meta.json` (`status: done`, chapters, cues, duration, voices), `script.json` and `recorded.json`, an `episode.wav` and `episode.mp3` of silence (`ffmpeg -f lavfi -i anullsrc`), and a matching `words.json` through `timing.save_words`. `e2e/fixtures.mjs` gains `seedRecorded(username, opts)`, which calls it with `python -c` and returns the id.
  - Before relying on playback, check in each project whether the fixture MP3 plays (`audio.paused` turns false). Where it doesn't (headless WebKit may not decode MP3), assert `Space` through a spy on `HTMLMediaElement.prototype.play`/`pause` instead of the button's label. Also assert that the highlight moves (`.s.now` and `.mark-word` position) after a word jump.
  - Then move, from `app.js` to the new `static/listen.js` (at most 350 lines; a classic script, loaded after `core.js`):
    - the helpers `time`, `named`, `words` and the play and pause icons;
    - the timeline and strip: `timeline`, `chaptersOf`, `lanes`, `strip`, `blocksOf`, `shapeBlocks` and `scrubber`;
    - the read-along engine: `wordAt`, `voiceTime`, `MARKS`, `markChoice`, `setMarks`, `markPicker`, `readAlong`, `keepUp`, `bringUp`, `floorOf` and `tick`;
    - the transcript builder from `drawListen` and the word-time fitting from `timeWords`.

    Anything that read app state (`now`, `ep`, `tab`, `heroSeen`, `follow`, `touchedAt`, `view.backTo`, `$("bar")`, `store`) takes it as a parameter or callback instead. The highlight-mode store is passed in as `{get, set}`. `listen.js` never touches `store`, `api` or the page outside the element it's given. **Show notes stay in `app.js`:** the transcript builder returns the article, and `drawListen` appends the notes itself, so the share page can't render them.
  - In `server.py`, delete the five `do_GET`…`do_DELETE` methods: `GateMixin.__getattr__` already sends every `do_*` through `_dispatch`. That frees room for Task 4.
  - Lower `app.js` in `scripts/baselines/file-size.json` to its new size.
  - Tests: `e2e/listen.spec.mjs` still green unchanged, plus the full existing suite. (no AC; enables AC-003.2)
- [x] 2. **One-step recordings and covers that follow the title.**
  - `takes.py`: `episode_lock`, the staged names, `commit(episode_id, take)`, `settle(folder)`, `discard(folder)`, `snapshot(episode_id)`, `open_audio(episode_id, take_id)`, `backfill()`, `settle_all()`.
  - `jobs._run_render`: render to the staged names; write `recorded.next.json` and `take.next.json` (the voices, pace and music passed to it); tag the staged MP3; then `takes.commit`, which also brings `meta.json` up to date. `_Cancelled` and `Exception` call `takes.discard`. `jobs.py` must stay under 350 lines; move `_finish_audio` into `takes.py` if needed.
  - `timing.save_words(folder, cues, words, name="words.json", wav=None)`. `load_words` measures with the voices from `take.json` when there is one, and does its final stamp check and save under `episode_lock`.
  - `media.ensure_cover` (Approach 3). Use it in `media._cover` and the feed. Delete the cover `unlink` in `_rename`, the `COVER` constant and its imports and re-exports (`server.py`, `jobs.py`, `episode_jobs.py`).
  - `store.update_meta` under the lock, and every `meta.json` read-modify-write moved onto it (Approach 1).
  - In `server._start_up_passes`, per account, before `interrupt_stuck`: `takes.settle_all()`, then `takes.backfill()`.
  - Tests in `tests/test_takes.py`, with a fake `render_episode` that writes recognisable WAV and MP3 bytes:
    - A reader thread calling `snapshot` in a loop during many commits only ever sees a take whose MP3 bytes, `recorded.json` turns, words and cues belong together.
    - A crash after each step of the commit (a test hook raises): the next `settle` gives exactly the new recording with `meta.json` at `done` and the new cues. A start-up pass (`settle_all`, then `interrupt_stuck`) ends at `done`, not `error`.
    - Removing the account mid-render: the commit writes nothing and re-creates no folder.
    - The grep test: no `save_meta(` outside `store.py`.
    - Stop mid-render and a failing render: the old files are byte-identical and no `*.next.*` file remains.
    - A `PUT` rename landing during a commit loses neither the title nor the take.
    - `backfill` writes `take.json` for an older episode, and leaves one that has it alone.
    - The cover is redrawn after a title change by rename, script save, import, restoring a version and a new script, and after a new recording; old `cover-*.png` files are deleted. Many threads asking for the cover at once all get a whole PNG.
    - Update `tests/test_recorded.py` and any test that expects `cover-2.png`.
  - (AC-003.4 server half)
- [ ] 3. **Share store and the machine's commands.**
  - `shares.py` (Approach 4). `Accounts.remove` prunes rows. `AccountsAuth.shares`. `cli_accounts.py`: the **Shared** column, `stop-sharing` (the `remove-user` confirmation pattern; "<username> has no shared episodes." with exit `0` when there's nothing), and the `migrate --undo` refusal in `migrate_undo.py`.
  - Tests:
    - `tests/test_shares.py`: create is idempotent, also from two threads and from two processes; a new token after a stop; 32 URL-safe characters; `0600`; a server-side instance sees a CLI-side write at once, including within the same mtime tick; `lookup` gives `None` for wrong, malformed, empty and disabled-account tokens and the same answer again after enabling; `lookup` calls `compare_digest` once per stored token whatever the input (mocked count); `remove` prunes.
    - `tests/test_cli_accounts.py`: the column (with a disabled account), `stop-sharing` with confirm, a wrong confirm (no change, exit `1`), no terminal (exit `1`), nothing to stop (exit `0`, no prompt), and the owner's own links.
    - `tests/test_migrate.py`: undo refuses while a link exists, checked after the member-account check, and works after `stop-sharing`, removing an empty `shares.json`.
  - (AC-003.5 machine half, AC-003.3 account rules)
- [ ] 4. **The share API and the public routes.**
  - `share_api.py`, `share_page.py`, the gate branch, the header and log rules, `netrules.private_address`, the `READCAST_PUBLIC_URL` check at start-up, `"shared"` in `public_view` and `list_episodes`, and the stop in `DELETE /api/episodes/<id>`.
  - `static/share.html` and a plain gone page. The page can still be the bare template here; Task 5 brings it to life.
  - Extend the route-table guard (`tests/test_auth_routes.py`) and the isolation table (`tests/test_isolation_routes.py`) with every new route.
  - Tests:
    - `tests/test_share_routes.py`:
      - The API:
        - create returns the same link twice, and `409` without a recording;
        - create, `GET` and stop all work while a script or recording job runs;
        - a member over every limit can still share, and no count or storage changes;
        - `GET` after a stop;
        - the owner gets `404` on a member's `/share`, and the other way round;
        - `GET /api/episodes` and `public_view` carry `shared` and no token or URL;
        - `READCAST_PUBLIC_URL` is used when set and ignored when malformed;
        - `private` for each kind of address.
      - The public side:
        - the `200` page has the og tags, with `og:image` an absolute address that answers `200 image/png` with no session;
        - no episode id, username or `/feed/` anywhere in the page, transcript or headers;
        - `206` with `Content-Range` for a `Range` request, `200` without, and `HEAD`;
        - a stale `?take=` gives `404`;
        - the transcript has exactly the listed keys;
        - without `words.json`, the page and transcript answer with no word times, create no `words.json`, and never call `timing.load_words` (mocked);
        - all three headers on every answer, `404`s and `405`s included;
        - no `Set-Cookie`, with or without a session cookie;
        - with a session cookie, `/api/episodes` still answers `401` for a stranger;
        - the token is masked in the log (capture `log_message`);
        - on the test server, the page and transcript each answer in under 1 second (the NFR, measured without the browser).
      - The lifecycle:
        - a stop gives `404` on the next audio request;
        - deleting the episode or removing the account deletes the link;
        - disabling gives `404`, and enabling brings the same link back;
        - a script edit (`PUT /script`) without recording keeps the transcript's turns and chapters, while its title, `dek` and cover follow the edit at once;
        - an import with new speaker names doesn't change the names on the link;
        - a stopped or failed recording leaves the link serving the old take, and a finished one serves the new take.
    - `tests/test_share_isolation.py`, every share route (page, audio, cover, transcript) against:
      - another episode's id in place of the token, and appended as a segment or query;
      - `..`, `%2e%2e`, `//`, a trailing `/`, `/s`, `/s/`;
      - the same person's other episodes, shared and not;
      - another account's episodes;
      - `POST`/`PUT`/`DELETE` same-site (`405`) and cross-site (`403`).

      Each `404` body is byte-identical to the wrong-token one, as are those for stopped and disabled-account tokens.
  - (AC-003.1 server, AC-003.2 server, AC-003.3, AC-003.4 serving)
- [ ] 5. **The listener page.**
  - `share.html`, `share.css`, `share.js` on top of `listen.js`. Hero (cover, title, one-line summary, length), transport (play/pause, ±15, speed, scrubber, chapters), highlight picker, transcript, "Made with Readcast". No header, menu, theme switch or download.
  - `Space`/`←`/`→`; its own storage keys (Approach 8); the take switch and gone message (Approach 2). New sizes go in `tokens.css` only.
  - Tests in `e2e/share-page.spec.mjs`, on desktop, desktop Safari and phone:
    - It opens with no session and shows the title, summary, cover, length and transcript with names.
    - It shows none of these: the Readcast header, the Account menu, the shelf, the theme switch, a download link, show notes, sources, or a link in "Made with Readcast".
    - Word tap or click and chapter jumps move the position; `Space`/`←`/`→` on desktop.
    - The position, speed and highlight mode survive a reload and leave the app's `readcast-rate` and `readcast-mark` unchanged.
    - In a context signed in as the owner, every `localStorage` key outside `readcast-listen-*` is unchanged after a visit, and the app shows no change.
    - Phone upright and sideways (`setViewportSize`) has no sideways scroll and keeps the controls reachable.
    - Without `words.json`, only sentences are highlighted.
    - After stop-sharing, a reload shows the gone page, and a playing page shows the message at its next audio request.
    - A new take reached mid-play switches without a reload. An audio error with the same take shows **Try again** and makes no further requests on its own.
    - axe passes on the page and the gone page with `colorScheme` light and dark.
  - (AC-003.2 browser, AC-003.3 browser, AC-003.4 browser)
- [ ] 6. **Share dialog and Shared labels in the app; docs and the full check.**
  - `sharing.js`, the `<dialog id="share">` in `index.html` and the two hooks in `app.js` (which may not grow). The dialog follows AC-003.1 word for word, with **Stop sharing** behind a confirm. `Escape` closes it and returns focus to **Share**. The global key handler ignores keys while it's open, as it does for `#feed`.
  - README: "Sharing an episode" (what a friend sees, `READCAST_PUBLIC_URL`, `stop-sharing`); a new `.env.example` naming `READCAST_PUBLIC_URL`.
  - Fill the automated rows of `validation.md`; run the full `bash scripts/check.sh`.
  - Tests in `e2e/share-dialog.spec.mjs`, on all three projects:
    - Share is absent without a recording and present on every tab of a recorded one. It stays enabled, and works, while a job runs (a busy episode is seeded through `meta.json` status).
    - Create link shows `/s/<32 chars>`; reopening shows the same link and Stop sharing; closing without creating shares nothing.
    - The private-address note shows on `127.0.0.1`.
    - On the phone, **Share…** appears only when a stubbed `navigator.share` exists; on desktop Safari, **Copy** only. Copy falls back to selecting the text when the clipboard is refused.
    - Stop sharing with confirm clears the label on the episode and the shelf.
    - A second account sees no label for the first one's shared episode.
    - Keyboard: `Tab` to every control, `Escape` returns focus.
    - axe on the open dialog, light and dark.
  - (AC-003.1 browser, AC-003.5 app half)

## Test strategy

**Unit and server (fast, temp dirs, real `ThreadingHTTPServer` on port 0):**
- `test_takes.py`: the commit, crash points, stop and failure, the race with `meta.json` writers, backfill and covers.
- `test_shares.py`: the store rules, the two-process race, constant-time lookup and pruning.
- `test_share_routes.py`: the API, the public answers, the headers, the cookie, the log and the lifecycle.
- `test_share_isolation.py`: the path-trick and cross-account table.
- `test_cli_accounts.py` and `test_migrate.py`: the CLI.
- The extended route guard and isolation tables.

**Browser (Playwright, `desktop` Chrome, `desktop-safari`, `phone` iPhone 13; one server per file), about 10 tests on each project:**

| Criterion | Browser test (phone: touch; desktop: keyboard and mouse) |
|---|---|
| AC-003.1 | `share-dialog`: button placement, create, same link, private note, share sheet vs Copy, copy fallback, keyboard |
| AC-003.2 | `share-page`: no session, contents, word and chapter jumps, keys, own storage, upright and sideways, sentence-only fallback, axe light and dark |
| AC-003.3 | `share-page`: gone page after a stop, mid-play failure; `share-dialog`: stop with confirm |
| AC-003.4 | `share-page`: take switch mid-play. The rest is server-side (`test_takes`, `test_share_routes`) |
| AC-003.5 | `share-dialog`: labels on shelf and episode, other account sees none. CLI in unit tests |
| Listen view unchanged | `listen.spec`: the Task 1 characterisation test, run again at the end |

Browser tests never depend on the browser decoding MP3 (headless WebKit may not). They read the scrubber's `aria-valuenow`, the play button's label and the `data-` state the page sets.

## Risks and stop points

- **Stop and ask before anything touches the live `episodes/`, `~/.config/readcast/` or `readout.service`.** The deploy is a separate step with the owner's go:
  1. stop the service;
  2. merge;
  3. add `Environment=READCAST_PUBLIC_URL=https://readcast.prateekdwivedi.com` to the unit (outside this repository, so ask first);
  4. start it, which runs `settle_all` and `backfill`;
  5. check that every episode with audio has a `take.json` and still plays;
  6. share one episode and open it on the phone over mobile data.
- **Stop and ask** if any file would end over 350 lines, if `app.js` must grow, if `listen.js` can't stay under 350, or if the token baseline would rise.
- **Stop and ask** if a reader of a recording on the link needs a path that doesn't go through `takes.snapshot`, or if anything outside `takes.py` writes `take.json` or renames a staged file.
- **No new dependencies.** `hmac`, `secrets`, `ipaddress` and `fcntl` are in the standard library.
- **Likely to go wrong:**
  - **Task 1's extraction quietly changing the Listen view.** The characterisation test comes first and must pass before and after, untouched.
  - **The meta race.** `take.json` has one writer, every `meta.json` write takes the episode lock, and a test lands a rename mid-commit.
  - **Deadlock.** The lock is an `RLock` and is held only for file work, never across a network write or a render. `ensure_cover` returns bytes, and the audio stream runs after the lock is released.
  - **A share answer missing a header.** The `_sharing` flag adds them centrally, and a test checks every status.
  - **A share route reaching the session or the app shell.** The gate branch comes before `_signed_in`, and the cookie and storage tests catch it.
  - **WebKit and MP3 in headless tests.** Assert on page state, not on sound.
  - **The ID3 `artist` tag holds the source's author**, as the feed's does. It isn't shown on the page; leave it unless the review says otherwise.

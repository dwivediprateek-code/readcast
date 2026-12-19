# 002 Accounts for a few people, each with private episodes: plan

Status: Agreed

Spec: [requirements.md](requirements.md). Decisions: `specs/interview/decision-log.md` D-025 to D-037. Design: [ADR 0002](../../../docs/adr/0002-accounts-and-per-account-layout.md). Read both before starting; this plan doesn't repeat the criteria. Current behaviour: `specs/capabilities/access.md`, `specs/capabilities/feed.md`. Earlier design: [ADR 0001](../../../docs/adr/0001-owner-sign-in-model.md).

**The live service runs from this repository's `master` working tree** (`readout.service`: `WorkingDirectory=%h/Code/pdf-podcast`, `ExecStart=.venv/bin/pdf-podcast serve --host 100.86.131.2 --port 8020`). Build only in the `feat/002-multi-user` worktree. Never restart the service, and never read or write the live `episodes/` or `~/.config/readcast/` during the build. Every test uses temp `PDF_PODCAST_HOME` and `READCAST_AUTH_DIR`.

## Approach

1. **One accounts file replaces `password.json` and `feed.json`.** The new module `src/pdf_podcast/accounts.py` holds `accounts.json` in `READCAST_AUTH_DIR`. Each record has:
   - a random internal id;
   - username, role (`owner` or `member`) and an active flag;
   - the scrypt password fields and a per-account session generation;
   - the feed secret;
   - limits.

   The CLI and the server both write it. **Every write to any file in `READCAST_AUTH_DIR`** (`accounts.json`, `sessions.json`, `usage.json`, the journal) is a read-modify-write under one cross-process `fcntl.flock` on `READCAST_AUTH_DIR/.lock`. The server re-reads `accounts.json` when its stat key changes, as `PasswordFile` does today.
2. **Isolation by construction, with one context variable.** `store.py` gets `current_account: ContextVar[str | None]` and an `account_scope(account_id)` context manager, which resets the variable in `finally`.
   - `episodes_dir()` returns `<home>/episodes/acct-<account_id>/` and **never creates it**. It raises `NoAccount` (a `RuntimeError`) when no scope is set: it never falls back to the shared folder.
   - Only `store.ensure_account_root()` creates an account folder. Only new-episode creation and the migration call it.
   - Every other folder creation goes through `store.ensure_parent(path)`, which creates the folder only when the account root exists and otherwise raises `AccountGone`. That covers `store._write`, `mix.py:50` and `:74`, `publish.py:79`, `ingest.py:317`, and the episode-folder `mkdir` at `server.py:260`, `:308` and `:347`, which becomes `store.new_episode_dir(id)`.
   - Every existing path in `store`, `jobs`, `media`, `timing`, `mix` and `publish` already goes through `episodes_dir()`/`episode_dir()`, so those keep their signatures.
   - `_dispatch` wraps routing in `with account_scope(account_id):` for each signed-in request (`_signed_in()` now returns the account id or `None`). The feed route does the same with the secret's account.
   - Every background thread starts through `jobs.spawn(fn, *args)`, which runs `fn` in `contextvars.copy_context()` (Python 3.11 threads don't inherit context). That includes `time_everything`, which becomes one spawned pass per account.
   - The start-up passes (`interrupt_stuck`, `backfill_*`, `time_everything`) loop over the accounts, each in its own scope.
3. **Ownership is checked once, before routing.** In `_route`, after the fixed collection routes (`/api/episodes`, `/api/episodes/link`), any `/api/episodes/<x>…` path checks `<x>`:
   - not a 32-hex id → `404 "Not found."`;
   - `episode_dir(x)/meta.json` doesn't exist in the current scope → `404 "Not found."`.

   Both happen before the body is read or the busy state is consulted. `_route` catches `ValueError` from the check as `404`.
4. **Sessions belong to an account.** `sessions.json` rows gain `"account": <id>`. `SessionStore.check(token, accounts)` returns `(account_id | None, refresh_needed)`. A row is valid only if its account exists, is active, and the row's generation equals the account's generation.
   - Sign-in looks the username up and runs scrypt. An unknown or disabled username runs scrypt against a dummy record with the same parameters, made once at start-up.
   - The guess limiter stays per address, and the miss is counted before verifying, as `/signin` does today.
   - The `_HASHING` semaphore guards every scrypt call.
5. **Limits live in one module**, `src/pdf_podcast/limits.py`:
   - daily counts in a server-written `usage.json`;
   - a per-account heavy-job slot with `acquire_heavy(account)` and `release_heavy(account)`, plus a `heavy_slot` context-manager wrapper for synchronous use;
   - storage measured by walking the account folder. The result is cached for 30 seconds, dropped on create, link, add source, delete and job finish, and is `0` when the folder doesn't exist.

   The owner skips every check. Members get `LimitError(ValueError)`. Every handler catches it before `ValueError` and answers `429` with the plain sentence.
6. **Migration runs at `serve` start-up**, as its first step, in the new module `src/pdf_podcast/migrate.py`.
   - It keeps a journal that records its kind, its phase, its moves and the backup folder.
   - On a move error it rolls back; after a crash it rolls forward.
   - `readcast migrate --undo` reverses it.
   - `serve` holds an exclusive `flock` on `READCAST_AUTH_DIR/server.lock` for its lifetime. `migrate --undo` takes the same lock non-blocking and holds it throughout, so the server can't start mid-undo.
7. **Member error text** is decided by exception class, not by the message:
   - **Shown to members:** a plain `ValueError` and a plain `ProviderError`. These are Readcast's own checks, including the debate message at `script.py:611` and `validate_script`'s messages, so `script.py` stays untouched.
   - **Generic for members:** the new `ProviderFailure(ProviderError)`, raised in `providers.py` wherever an upstream body or exit detail is embedded (`:160`, `:165`, `:218` and any like them); the new `ToolError(ValueError)`, for missing programs and subprocess output in `ingest.py` and `youtube.py`; and anything else, including `500`.
8. **The front end changes in four places.**
   - **Sign-in:** the form gets a visible username field.
   - **Account menu:** it gets a non-menu header block above the `role="menu"` list, holding the username, the usage line (members only) and the privacy note, so axe's required-children rule still passes.
   - **Change password:** a new `static/password.js` holds the dialog.
   - **Browser storage:** playback positions and held drafts are keyed per account. The theme stays unkeyed, because `index.html` and `signin.html` read `readcast-theme` directly.

   `app.js` must not grow.

## Alternatives rejected

- **Pass the account explicitly through every store and job function:** that changes about 40 signatures across 8 modules. It's a huge diff for a builder to get right, and a missed call still reaches the shared folder. The context variable that fails closed gives the same guarantee in one place.
- **Keep the flat `episodes/<id>` layout and add an `owner` field to `meta.json`:** isolation would then depend on every listing and lookup remembering to filter, and one forgotten check leaks an episode. Per-account folders make the leak impossible, and moving a folder within the same parent is an instant `rename`.
- **A separate top-level folder (`accounts/<id>/episodes/`):** it might sit on a different disk from `episodes/`, so the move could turn into a 1.3 GB copy. Keeping account folders inside `episodes/` guarantees the same filesystem. The `acct-` prefix can't match the 32-hex `ID_RE`, so older code skips those folders.
- **SQLite for accounts, sessions and usage:** it's more robust under concurrency, but JSON files under one lock are enough for a handful of people. They stay readable and boring, and RISK-001 already names SQLite as the step up for `commercial-mvp`.
- **Separate CLI-owned and server-owned files to keep ADR 0001's one-writer rule:** an in-app password change and a feed reset must write the same record the CLI writes, and `remove-user` must prune sessions. Splitting the files only moves the race elsewhere, and one lock is simpler and testable.
- **Decide member error text by matching message strings:** that's brittle and silently wrong when a message changes. Exception classes are checked by tests.
- **Migrate with a separate CLI step before restart:** that's one more manual step that's easy to forget. Running at start-up, with a journal and refusal on any unexpected state, is safer and matches the spec.
- **An in-memory daily counter:** a restart would reset it (the spec forbids that).

## Data and API changes

**Files in `READCAST_AUTH_DIR` (`0700` directories, `0600` files, atomic writes, every write under `.lock`):**

| File | Writers | Contents |
|---|---|---|
| `accounts.json` | CLI and server | `{"v":2, "accounts": {id: {"username", "role", "active", "salt", "hash", "n", "r", "p", "generation", "set_at", "feed", "limits": {"scripts", "rewrites", "storage_bytes"}, "created"}}}`. The id is `secrets.token_hex(8)`. The owner's `limits` is `null`. |
| `sessions.json` | server; CLI `remove-user` (prune) | 001 rows plus `"account": id` |
| `usage.json` | server; CLI `remove-user` (prune) | `{id: {"day": "YYYY-MM-DD" (machine-local), "scripts": n, "rewrites": n}}`. It resets when `day` changes. |
| `migration.json` | server (migration) | journal: `{"v":1, "kind": "upgrade" \| "adopt", "owner": id, "phase": "config" \| "moving" \| "finishing", "moves": [episode ids], "backup": "<folder name>" \| null}`. It exists only while a migration is running. |
| `backup-001-<UTC stamp>/` | server (migration) | untouched copies of `password.json`, `sessions.json` and `feed.json` (whichever exist) |
| `server.lock` | server; `migrate --undo` | held with `flock` |
| `password.json`, `feed.json` | — | moved into the backup folder by the migration, and written again only by `--undo` |

Defaults (D-027, D-033): `scripts` 5, `rewrites` 20, `storage_bytes` 2,000,000,000.

**Episode layout:** `<PDF_PODCAST_HOME or repo>/episodes/acct-<account id>/<episode id>/…`. The files inside each episode folder are unchanged.

**Migration (`migrate.run()`, the first step of `serve`, holding `.lock`):**

1. **Detect the state.** Allowed states:
   - **fresh:** no `accounts.json`, no `password.json`, no journal;
   - **001:** `password.json`, no `accounts.json`, no journal;
   - **002:** `accounts.json` with exactly one owner, no `password.json`, no journal;
   - **resume:** a journal is present.

   Anything else makes the server refuse to start: it prints one plain reason and exits `1`, changing nothing. Examples: both password files without a journal, an unreadable JSON file, an unknown journal version or kind.
2. **Candidate episodes** are folders directly in `episodes/` whose name matches `ID_RE`, that contain `meta.json`, aren't symlinks (`is_symlink()` is false), and whose `lstat().st_dev` equals the `st_dev` of `episodes/`. A candidate that fails the symlink or device test makes the server refuse to start, naming it. Anything else in `episodes/` is left alone.
3. **Fresh:** nothing to do. Candidates, if any, wait. The sign-in page shows the "run `readcast set-password`" state.
4. **001 → kind `upgrade`:**
   1. Make the backup folder (`0700`) and copy in whichever of `password.json`, `sessions.json` and `feed.json` exist (`0600`).
   2. Write the journal with `phase: "config"`, the candidate list and the backup name.
   3. Build `accounts.json`. The owner gets username `owner`, the password fields and generation from `password.json`, the secret from `feed.json` (a new one if that file is missing), and `limits: null`.
   4. Add `"account": owner` to every row in `sessions.json`, if the file exists.
   5. Set the journal to `phase: "moving"`.
5. **002 with candidates → kind `adopt`.** This happens after a fresh install's first `set-password`. Write the journal with `phase: "moving"`, the candidates and `backup: null`. There is no config step.
6. **Moving:**
   1. `ensure_account_root(owner)`.
   2. For each id in `moves`: if the source exists and the destination doesn't, `os.rename`; if the destination exists and the source doesn't, it's already done; if both exist, the server refuses to start.
   3. Then set `phase: "finishing"`.
7. **Finishing (upgrade only):** move `password.json` and `feed.json` into the backup folder if they're still in place, which makes the step idempotent. Then delete the journal. For an adopt, just delete the journal.
8. **Error during a move** (`OSError`):
   1. Rename back every moved folder in the journal.
   2. **Upgrade:** restore `password.json`, `sessions.json` and `feed.json` from the journal's backup folder, then delete `accounts.json`. **Adopt:** leave `accounts.json` alone.
   3. Delete the journal.
   4. Exit `1` with the reason. The layout before the migration is usable again.
9. **Resume:** after a crash or power loss, the next start finds the journal and rolls forward from its phase. Each step is idempotent: the config step is skipped if `accounts.json` already holds the journal's owner id.

**Undo (`readcast migrate --undo`):**

1. **Take the locks.** Take `server.lock` with `LOCK_EX|LOCK_NB` (refuse "Stop Readcast first." if it's held) and `.lock`, and hold both throughout.
2. **Check the state.** Refuse with exit `1`, changing nothing, unless the state is 002, there's no journal, there are no member accounts, and no destination `episodes/<id>` already exists for any folder in `acct-<owner>/`.
3. **Move folders first.** Rename every folder in `acct-<owner>/` back to `episodes/<id>`, including episodes made after the upgrade. On any `OSError`, rename the moved ones back and exit `1`.
4. **Then rewrite the config:**
   1. Write `password.json` in the 001 format (`v:1`, with the owner's current hash, parameters and generation).
   2. Write `feed.json` with the owner's current secret.
   3. Write `sessions.json` with only the owner's rows (`row.get("account") == owner`), minus the `account` field. If the file is missing, skip it.
   4. Remove the empty `acct-<owner>/` folder.
   5. Delete `accounts.json` and `usage.json`.

**HTTP changes:**

| Route | Change |
|---|---|
| every `/api/episodes/<x>…` route (any method) | `404` for a non-hex `<x>` or an episode outside the caller's account, before body or busy checks (Approach 3) |
| `POST /signin` | form fields `username` (trimmed, lower-cased) and `password`. Wrong, unknown or disabled → `401` page with the username kept (a new `{{USERNAME}}` placeholder, HTML-escaped). `signin.js` shows `"That username or password isn't right."` |
| `GET /api/account` | new: `{"username", "role", "usage"}`. `usage` is `{"scripts": {"used", "limit"}, "rewrites": {"used", "limit"}, "storage": {"used", "limit"}}` (storage in bytes) for members and `null` for the owner |
| `POST /api/account/password` | new: JSON `{"current", "new"}`, body ≤ 4 KB. A blocked address → `429` with `Retry-After`, before any hashing. The miss is counted first and cleared on success. Wrong current → `403 "Your current password isn't right."`. A bad new password → `400`. Success → new hash, generation bumped, new session cookie for this device, `200 {"ok": true}` |
| `GET /api/feed`, `POST /api/feed/reset` | the caller's own secret, read from or written to their account record |
| `/feed/<secret>/…` | the secret maps to an active account (`hmac.compare_digest` against each account's secret), and that account's scope is set. A disabled account, an unknown secret or another account's episode → `404 no-store` |
| starting work (`POST /api/episodes`, `/api/episodes/link`, `/sources`, `/script`, `/script/section`, `/render`) | members: limit checks in the order in Task 5, then `429` with a `LimitError` message |
| `/` and `/index.html` | served with `{{ACCOUNT_KEY}}` (the first 12 hex characters of `sha256(id)`) and `{{ACCOUNT_ROLE}}` filled into `<meta name="readcast-account" content="…" data-role="…">` |

**CLI (`readcast`, also `pdf-podcast`), in the new module `src/pdf_podcast/cli_accounts.py`. `server.py` only wires up the sub-parsers:**

- `set-password [username]`
- `add-user <username>`
- `list-users` (disk use from walking `episodes/acct-<id>`)
- `disable-user <username>`, `enable-user <username>`
- `remove-user <username>`: under `.lock`, delete the record and prune that account's rows from `sessions.json` and `usage.json`; then `rmtree` its folder
- `set-limits <username> [--scripts-per-day N] [--rewrites-per-day N] [--storage-gb N]`
- `migrate --undo`

Exit codes and messages are as in AC-002.1. Every command except `migrate --undo` first checks the state: a 001 install (`password.json` without `accounts.json`) or, from Task 6, an open journal → `"Start Readcast once to finish the upgrade."`, exit `1`.

## Tasks

Each task is one commit on `feat/002-multi-user` that leaves `bash scripts/check.sh --feature <its tests>` green. Commits end with `Spec: 002`.

- [x] 1. **Make room (Boy Scout rule, no behaviour change), and enforce the 350-line limit on Python.**
  - Extend `scripts/check-file-size.mjs` so its `CODE` pattern includes `.py`. Write a baseline (`--write-baseline`) that lists only `script.py` (639), which this feature doesn't touch; `app.js` is already listed.
  - Then move code so that every file this feature grows starts at or under about 260 lines. Each old module re-exports what existing tests import.

  | File (lines today) | Move out | To |
  |---|---|---|
  | `server.py` (666) | the creation handlers `_new_episode`, `_adopt`, `_create`, `_create_link`, `_add_source`, `_update_sources` | `EpisodeCreateMixin` in `src/pdf_podcast/episode_create.py` |
  | `server.py` | the job and edit handlers `_start_script`, `_start_render`, `_start_import`, `_start_section`, `_restore_version`, `_preview_voice`, `_cancel`, `_rename` | `EpisodeJobsMixin` in `src/pdf_podcast/episode_jobs.py` |
  | `auth.py` (466) | network rules: `_bucket`, `minutes_text`, `GuessLimiter`, `_plain`, `is_trusted_peer`, `_valid_ip`, `client_address`, `request_is_https`, `same_origin`, `safe_return_path` | `src/pdf_podcast/netrules.py` |
  | `auth.py` | `SessionStore` | `src/pdf_podcast/sessions.py` |
  | `store.py` (430) | script versions (`_version_number`, `archive_script`, `list_script_versions`, `restore_script`) and the start-up passes (`backfill_duration`, `backfill_is_script`, `interrupt_stuck`) | `src/pdf_podcast/store_upkeep.py` |
  | `store.py` | `list_episodes`, `public_view` | `src/pdf_podcast/store_views.py` |
  | `ingest.py` (459) | the YouTube functions (captions, `yt-dlp` and `faster-whisper` transcription) | `src/pdf_podcast/youtube.py` |
  | `jobs.py` (366) | `_run_section`, `_import_script`, `_complete_json_retry` | `src/pdf_podcast/jobs_more.py` |

  Run the full existing suite. (no AC; enables all)
- [x] 2. **Accounts store, sessions per account, and the account CLI.**
  - `accounts.py`:
    - `Accounts(directory)` with stat-key reload;
    - `locked()` (`fcntl.flock` on `.lock`) and `update(fn)` for read-modify-write;
    - `normalize_username` (trim, lower-case, `^[a-z0-9][a-z0-9_-]{1,31}$`) and `add`;
    - `set_password(username or owner)`, which bumps the generation;
    - `set_active`, `remove` (record, session rows and usage row under the lock, then `rmtree`), `set_limits`;
    - `by_username`, `by_id`, `by_feed_secret`, `reset_feed`;
    - `verify(username, password)`, which returns the account or `None` and always runs one scrypt;
    - `owner()`;
    - `server_running()`, a non-blocking `flock` probe on `server.lock`.

    Keep `auth.set_password`/`verify_password` and the 001 `password.json` format readers, because the migration and `--undo` use them. `PasswordFile`, `FeedSecret` and `Auth` are replaced. `gate.py` uses an `AccountsAuth` object on `self.server` that bundles `Accounts`, `SessionStore`, `GuessLimiter` and the dummy record.
  - `sessions.py`: rows gain `account`. `create(account_id, generation)`. `check(token, accounts)` returns `(account_id | None, refresh_needed)`. Writes go under `.lock`.
  - `cli_accounts.py` with the commands above, wired into `server.py` `main()`. The prompting commands use `getpass` and need a TTY.
  - Tests: `tests/test_accounts.py` (store rules, lock race between two processes via `multiprocessing`, `0600`/`0700`, reload within the same mtime tick, dummy-hash path, `remove` pruning sessions and usage). Rewrite `tests/test_auth.py` for the new session and accounts API, keeping its limiter, network-rule and hashing cases. `tests/test_cli_accounts.py` covers every command, every exit-`1` path, no change on failure, piped `list-users`, refusing on a 001 state, and owner protections.
  - (AC-002.1; rules for AC-002.2, AC-002.6)
- [x] 3. **Per-account requests, isolation and feeds (server side).**
  - In `store.py`: `current_account`, `account_scope`, `NoAccount`, `AccountGone`, `ensure_account_root`, `new_episode_dir`, `ensure_parent`. Replace every `mkdir` site listed in Approach 2, and `episodes_dir()` no longer creates anything.
  - `timing.py`: the pass over episodes filters by `ID_RE` and stops quietly on `AccountGone`.
  - `jobs.py`:
    - `spawn` replaces every `threading.Thread(` in `src/`, including `time_everything` in `serve`;
    - `_raise_if_cancelled` also raises `_Cancelled` when the account is gone (`accounts.by_id`);
    - each job function catches `AccountGone` first and returns quietly, and its `_Cancelled` and `Exception` branches also swallow `AccountGone`;
    - `_BUSY` and `_CANCEL` key on `(account, episode)`, used only through `jobs.is_busy(id)`, `jobs.claim(id)`, `jobs.release(id)` and `jobs.cancel(id)`, which read the current scope. The direct uses in `server.py` and `episode_jobs.py` go.
  - The gate (`gate.py`):
    - `_signed_in()` returns the account id or `None`;
    - `_dispatch` wraps `_route` in `account_scope`;
    - `_sign_in` takes `username`, keeps it on failure and uses the new message (with `signin.js` and its text in the same commit);
    - the start-up passes loop over accounts.
  - The ownership `404` pre-check in `_route` (Approach 3).
  - Per-account `/api/feed`, `/api/feed/reset` and `/feed/<secret>/…` in `media.py` and `server.py`.
  - Test updates:
    - `tests/auth_helpers.py` gets `seed_account(username, password, role)`; `ServerCase` signs in with a username and gives `self.account` and an `in_scope()` helper;
    - update `test_import_api`, `test_recorded`, `test_server`, `test_phase2`, `test_phase35`, `test_static_versions`, `test_auth_routes` and `test_feed_routes`;
    - any `self.tmp / "episodes" / id` becomes `store.episode_dir(id)` inside a scope;
    - the 001 route guard (`test_auth_routes.py:125`) scans `server.py`, `media.py`, `gate.py`, `episode_create.py`, `episode_jobs.py` and `account_api.py`.
  - Tests:
    - `tests/test_isolation_routes.py`: two accounts with episodes. A table of every episode route and method, with the same guard. Each route returns `404` with a foreign id in both directions, with the same body as a missing id. A non-hex id → `404`, and `POST /api/episodes/link` still works. Library and job lists show only one's own. A foreign id with malformed JSON, a wrong-schema body, an oversized `Content-Length` header, or a busy foreign episode still gets `404`. `NoAccount` is raised with no scope. A job started in scope writes into the right folder. Removing an account mid-job stops the job, and no folder is re-created. A grep test finds no `threading.Thread(` outside `jobs.py` and no `mkdir(` on episode paths outside `store.py`.
    - `tests/test_feed_routes.py`: own feed lists only own episodes; another person's episode through your secret → `404`; a disabled account's feed → `404`; re-enabling brings back the same link; a reset changes only that account.
  - (AC-002.3 isolation, AC-002.4; server half of AC-002.2)
- [x] 4. **Sign-in page, Account menu and Change password (browser).**
  - `signin.html`: a visible username field, labelled `Username`, with `autocomplete="username"`, `autocapitalize="none"`, `autocorrect="off"`, `spellcheck="false"` and a `>= 16 px` font size, filled from `{{USERNAME}}`. The hidden `owner` field goes.
  - `signin.js`: blocks an empty or spaces-only username and an empty password, and on a `wrong` state focuses the password field.
  - `GET /api/account` and `POST /api/account/password` in `AccountApiMixin` (`src/pdf_podcast/account_api.py`).
  - `index.html`: the menu becomes a `div.menu-list` holding a `div.menu-who` with the username, the usage line and the privacy note, and the `role="menu"` element with **Podcast feed**, **Change password** and **Sign out**.
  - `account.js` fills in the username and the privacy text: `"Your episodes are private from other Readcast users. The person who runs this machine can read its files."`
  - `password.js` holds the **Change password** dialog:
    - current, new and repeat fields with `current-password`/`new-password`, and a show/hide toggle reachable by touch and `Tab`;
    - `Enter` submits, `Escape` closes and returns focus to the Account button, and the same busy guard as sign-in applies;
    - client checks for match and 12–1,024 length, plus the `403`, `429` and `400` messages shown in the dialog. Its fetch treats only `401` as signed out;
    - after success it says `"Password changed. Your other devices are signed out."`.
  - New sizes go in `tokens.css` only. Update `e2e/account.spec.mjs`'s menu assertions for the new item.
  - Tests:
    - `tests/test_account_routes.py`: change password succeeds with a new cookie, the same person's other cookie is dead, and another person's cookie still works. Wrong current → `403` and a limiter miss. Five parallel wrong tries can't exceed the limit. `429` while blocked, still signed in. Bad lengths → `400`. `/api/account` has the right shape for owner and member. Sign-in: wrong, unknown and disabled give the same body, with scrypt called once each (mocked). Mixed case and padding sign in. Five misses across different usernames lock the address.
    - `e2e/signin.spec.mjs`, updated: an account added with `python -c` while the server runs signs in without a restart.
    - `e2e/account.spec.mjs`, updated.
    - Update `e2e/fixtures.mjs` to seed accounts with `python -c` through `accounts.py`.
  - (AC-002.2, AC-002.6, the browser half of AC-002.1)
- [x] 5. **Member limits.**
  - `limits.py`:
    - `take(account, kind)` for `scripts` and `rewrites`: atomic check-and-increment under `.lock`, using the machine-local day, with no refund on failure or stop;
    - `acquire_heavy`, `release_heavy` and `heavy_slot`;
    - `storage_used(account)`: a cached walk, invalidated as in Approach 5;
    - `check_storage(account)`;
    - the messages (below).
  - Order in each start handler (`episode_jobs.py`, `episode_create.py`), so that a refusal never burns a count:
    1. read and validate the input;
    2. check the storage limit (create, link, add source, render, script with `record`);
    3. `jobs.claim` the episode (`409` if busy);
    4. `acquire_heavy` (`429`);
    5. `take` the count (script → `scripts`, section → `rewrites`);
    6. spawn.

    On any failure after step 3, undo the steps taken so far, in reverse. The job thread's `finally` calls `release_heavy`. For script plus recording, release only after the recording finishes, following `jobs.py:129-133`.
  - Local YouTube transcription: `fetch_source(..., heavy=None)` takes an optional context-manager factory. `episode_create.py` passes `limits.heavy_slot` for members. `youtube.py` enters it only once captions turn out to be missing. `tests/test_ingest.py` keeps calling with no hook.
  - The owner skips everything.
  - The usage line in `account.js` (members only), refreshed when the menu opens.
  - Messages:
    - `"You've used today's N AI scripts. More at midnight."`
    - `"You've used today's N section rewrites. More at midnight."`
    - `"One job at a time. Wait for the one running to finish."`
    - `"Your episodes use your N GB. Delete some to make room."`

    Check that a `429` reaches the app's existing error toast.
  - Tests:
    - `tests/test_limits.py`: the counts and the day rollover with an injected clock; persistence across a new `Limits` instance; two threads racing for the last slot; storage counting caches; 1 GB = 10^9 bytes; cache invalidation after an upload; edits, renames, imports, restores, script-only work and deletes still allowed over the cap; a recording finishing over the cap; owner exempt; `set-limits` changes respected without a restart.
    - Server cases in `tests/test_account_routes.py`: the `429` messages and status (not `400`); no AI-script count taken when storage, busy or the heavy slot blocks.
    - `e2e/members.spec.mjs`: a member at the limit sees the message on phone (tap) and desktop (click), and the usage line; the owner sees none.
  - (AC-002.5)
- [x] 6. **Migration and undo.**
  - `migrate.py` as in Data and API changes, as the first step of `serve`. Then `serve` takes `server.lock`.
  - `migrate --undo` in `cli_accounts.py`.
  - The CLI's journal check.
  - Tests: `tests/test_migrate.py`, all on temp dirs built to look like a 001 install, with fake 32-hex episode folders holding a few MB of random files, a non-episode file and a non-episode folder in `episodes/`, a 001 `password.json`, `sessions.json` and `feed.json`:
    - **Happy path:** sha256 manifest identical before and after; the same password signs in as `owner`; an old session cookie is still valid; the feed secret is unchanged; non-episode entries are untouched; a second start is a no-op.
    - **Optional files:** `sessions.json` and `feed.json` missing.
    - **Crash:** simulate a kill after each step, including between finishing's file moves and the journal delete, via a test hook. Then restart and resume to the same end state.
    - **Move error:** a forced `OSError` on the 3rd move. For an upgrade, it rolls back to an exact 001 layout and config, and the server exits `1`. For an adopt, it rolls back the moves and keeps `accounts.json`.
    - **Unexpected states:** each one refuses and changes nothing. A symlinked candidate refuses.
    - **Fresh install:** candidates wait, then move after `set-password` and a restart (kind adopt).
    - **Undo:**
      - It moves folders before touching the config, and a forced `OSError` mid-undo leaves the 002 state intact.
      - The resulting `password.json` (`v:1`) verifies the current password with `auth.verify_password`.
      - `feed.json` holds the current secret, and `sessions.json` holds only the owner's rows.
      - It moves episodes made after the upgrade back.
      - It refuses while `server.lock` is held, while a member exists, with a journal open, or on a destination collision.
      - A pruned removed member can't come back as an owner session.
  - (AC-002.7)
- [ ] 7. **Member error text, shared devices, docs and full check.**
  - **Member error text:**
    - add `ProviderFailure(ProviderError)` in `providers.py` and `ToolError(ValueError)` in `ingest.py`, re-used by `youtube.py`;
    - use `ToolError` for the missing-program messages (`ingest.py:185`, `:353`, `:403`, `:447`) and the `yt-dlp` tails (old `ingest.py:390`, `:417`);
    - the handlers' exception branches call `self._fail(code, exc)`, which shows members the generic text for `ProviderFailure`, `ToolError`, `500` and anything else, and logs the detail;
    - jobs store `error` plus `error_public`, which is false for those same classes. `interrupt_stuck` writes `error_public: true`;
    - `store_views.public_view(id, member=…)` swaps in the generic text when `error_public` is false, and maps warnings that `extract.py` marks as tool hints (a `TOOL_HINTS` tuple of prefixes, such as "Install tesseract") to `"This file needs a tool that isn't available here."`;
    - the owner's responses are unchanged.
  - **Shared devices:**
    - in `core.js`, `positions` and the held draft are stored as `readcast-<ACCOUNT_KEY>-positions` and `readcast-<ACCOUNT_KEY>-held`, read from the `<meta name="readcast-account">`, and the theme stays `readcast-theme`;
    - for the owner only (`data-role="owner"`), the old flat `readcast-positions` and `readout-positions` move into the keyed name once, and the flat keys are then deleted;
    - `account.js` drops a held draft for another account on load, and `core.js` `request()` drops the held draft when its episode answers `404`;
    - `signOut()` removes only that account's keys.
  - README: "Accounts" (the commands, what members can and can't do, limits, the privacy note, forgotten passwords), with the deploy and rollback steps below.
  - Fill the automated rows of `validation.md` and run the full `bash scripts/check.sh`.
  - Tests:
    - `tests/test_account_routes.py`: member versus owner error text for each class, `error_public`, tool-hint warnings.
    - `e2e/members.spec.mjs`: a shared device: A signs out, B signs in, and B sees none of A's positions or draft. The owner's old flat positions survive the first load and don't return after sign-out. The theme survives sign-out.
  - (AC-002.3 error text, Changes AC-001.4, all)

## Test strategy

**Unit (fast, no network, temp dirs):** `test_accounts.py`, `test_auth.py` (rewritten), `test_cli_accounts.py`, `test_limits.py`, `test_migrate.py`. They cover every rule, boundary, exit code, race (two processes for the file lock, two threads for limits), clock-driven day rollover, and every migration state, crash point and rollback. Scrypt runs with a low `n` in tests.

**Server (real `ThreadingHTTPServer` on port 0):**
- `test_isolation_routes.py`: the every-route `404` walk in both directions, plus the guard and grep tests;
- `test_feed_routes.py`: per-account feeds;
- `test_account_routes.py`: sign-in with a username, change password, usage, limit `429`s, member error text;
- `test_auth_routes.py`: updated for usernames, with the guard extended.

**Browser (Playwright: `desktop` Chrome with keyboard and mouse, `phone` iPhone 13 webkit with touch; one server per test file), about 10 tests run on both projects:**

| Criterion | Browser test |
|---|---|
| AC-002.1 | An account added while the server runs signs in at once. The rest is CLI, covered by unit tests. |
| AC-002.2 | Username plus password sign-in by tap and by `Enter`. Username field attributes and font size `>= 16 px`. A wrong password and an unknown username both keep the username, clear and focus the password, and show the new message. An empty username or password is blocked. The username shows in the Account menu. |
| AC-002.3 | Two accounts seeded: each library shows only its own titles, and opening `/?episode=<foreign>` shows the app's normal not-found state. |
| AC-002.4 | Each account's Podcast feed dialog shows a different link, and a reset changes only its own. |
| AC-002.5 | A member at the AI-script limit sees the message (tap / click), and the usage line shows. The owner has no usage line. |
| AC-002.6 | Change password by tap and by keyboard (`Tab` to show/hide, `Enter` to submit, `Escape` returns focus). Mismatch and length are caught before sending. Success shows its message, and a second browser context of the same person is then signed out. A wrong current password shows its message and stays signed in. A blocked address shows the `429` text in the dialog and stays signed in. |
| AC-002.7 | Server and unit tests only (nothing in the browser changes). |
| Changes AC-001.4 | Shared device: A's positions and draft are gone for B; the owner's old positions survive; the theme survives. |
| a11y | axe on the sign-in page, the open Account menu and the Change password dialog, in light and dark. |

**Rehearsal on real data (done in `sdd-validate`, not by the builder):**
1. Copy `episodes/` and `~/.config/readcast/` with `cp -a` into the scratchpad. Never hard links: a bug that wrote a file would then change the originals. There are 822 GB free.
2. Write a sha256 manifest of the copy.
3. Run the branch's `pdf-podcast serve` on `127.0.0.1:<free port>` with `PDF_PODCAST_HOME` and `READCAST_AUTH_DIR` pointing at the copies.
4. Check that the manifest is unchanged under `acct-<owner>/`, and that the feed (secret read by a script, never printed) lists 11 episodes.
5. Stop the server, run `migrate --undo`, and serve the copy with the pre-002 commit from a temporary worktree. Its feed must list the same 11 episodes.

## Risks and stop points

- **Stop and ask before any step touches the live `episodes/`, `~/.config/readcast/` or `readout.service`.** The deploy is a separate step with the owner's go:
  1. stop `readout.service`;
  2. merge to `master`;
  3. start it, which migrates;
  4. check the episode count, total size and feed;
  5. tell the owner their username is `owner`.
- **Rollback:**
  1. stop `readout.service`;
  2. run `readcast migrate --undo`, which refuses if any member exists. Removing members deletes their episodes, so ask the owner first;
  3. check out the pre-002 commit;
  4. start the service.

  The tunnel can stay up, because 001 has sign-in.
- **Stop and ask** if any file ends over 350 lines (now checked by `check.sh --fast` for Python too), if `app.js` must grow, or if the token baseline would rise.
- **Stop and ask** if a needed path bypasses `episodes_dir()`. A grep for `"episodes"` and `project_root()` outside `store.py` and `migrate.py` must stay empty.
- **No new dependencies.** `fcntl` is in the standard library; Readcast runs on Linux only.
- **Likely to go wrong:**
  - **A thread or folder creation outside the helpers:** the grep tests and `NoAccount` catch it loudly.
  - **A new route without the ownership pre-check:** the route-table guard catches it.
  - **The CLI and server racing on auth files:** everything is under `.lock`, and the two-process test covers it.
  - **The browser treating the change-password `403` as signed out:** `password.js` has its own fetch.
  - **The owner losing saved playback positions:** the one-time move covers it, and a test checks.
  - **Limit order burning counts:** the server tests check each refusal path.
  - **A large body against a `404` raising `BrokenPipeError` in the test client:** isolation tests use malformed or small bodies plus a large `Content-Length` header, not megabytes.

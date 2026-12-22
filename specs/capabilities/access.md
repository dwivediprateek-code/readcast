# Access

Covers: Accounts, sign-in, session cookies, guess limiting, same-origin protection, episode isolation, usage limits, migration, and password management
Last changed by: 006-listen-stats

How this part of the product behaves today. Read this, not old feature folders, to learn current behaviour. Feature folders keep the history; this file keeps the present.

## Rules

### Default-deny access gate

Every HTTP request on every method (`GET`, `HEAD`, `POST`, `PUT`, `DELETE`) passes one gate before route matching, regardless of whether it arrives via the public tunnel, Tailscale, LAN, or `127.0.0.1`. Without a valid session, `/` and `/index.html` return a standalone sign-in page (app name, username field, password field, and **Sign in** button only — no header, episode titles, covers, or counts), and every other non-open route answers `401` with `Cache-Control: no-store`. Only the sign-in page, `POST /signin`, `GET /signin` (which redirects `303` to `/`), `/static/` assets, per-account private feeds (`/feed/<secret>/...`), and public episode share links (`/s/<token>`, `/s/<token>/{audio,cover,transcript}` and the listening-report route `POST /s/<token>/listen`) are reachable without a session; if no accounts exist yet, the sign-in page instructs the owner to run `readcast set-password` on the machine and blocks sign-in (`503`).

From: AC-001.1, AC-002.2, AC-003.2, AC-006.3

### Sign-in on phone and desktop

When at least one account exists, the sign-in page renders a real HTML `<form method="post" action="/signin">` with a `>= 16 px` username field (`autocomplete="username"`, no autocorrect or auto-capitalise) above a `>= 16 px` password field with password-manager autofill attributes and a show/hide toggle reachable by touch and `Tab`. The server trims the username and ignores its case; submitting an active account's right password sets an `HttpOnly`, `SameSite=Lax` session cookie (`Secure` only when the request arrived over HTTPS from a trusted peer), redirects (`303`) to the requested internal Readcast path (or `/` for any external or unsafe target), and keeps the device signed in until 30 days pass without a visit (refreshed at most once per day). The **Account** menu shows who is signed in (their username) on phone and desktop.

From: AC-001.2, AC-002.2

### Wrong sign-in, guess limiting, and same-origin protection

Submitting a wrong password, an unknown username, or a disabled account returns `401` with `"That username or password isn't right."` in the same time (running one `scrypt` check against a dummy hash for unknown or disabled accounts), keeps the username filled in, clears and focuses the password field, and reveals nothing else; empty or whitespace-only input is blocked on the client, and a busy state prevents double-submit from sending duplicate requests. Sign-in itself has no password-length rule (both 8–11 and 12+ character passwords sign in without forced resets, and wrong passwords of 1–7 or over 1,024 characters within the 4 KB body cap are checked and counted like any other wrong password, while empty/spaces-only answers `401` uncounted and over-4 KB answers `413` uncounted). Five wrong tries from the same client address (grouping IPv6 by `/64`, reading `CF-Connecting-IP` or rightmost `X-Forwarded-For` only from trusted peers) within 15 minutes block that address for 15 minutes with `429`, `Retry-After`, and `"Too many tries. Try again in N minutes."` (`"1 minute"` when singular) without checking the password or extending the block, whichever usernames were tried; a right password clears the counter. Every non-`GET`/`HEAD` request (including `/signin` and `/signout`) must pass `Sec-Fetch-Site: same-origin` or a matching `Origin` header, otherwise it answers `403`.

From: AC-001.3, AC-002.2, AC-004.3

### Sign out and expired sessions

Phone and desktop share a single **Account** menu button in the header. Choosing **Sign out** ends the session on the server (`POST /signout`), stops audio playback, clears lock-screen media metadata, the tab title, and the signing-out person's saved playback positions and held draft on that device, and returns to the sign-in page at `/`; any other open tab on that session sees the sign-in page on its next request. Held drafts for a different account or an episode that answers `404` are discarded on sign-in. When a session expires or is ended mid-task (including when a member is disabled or removed), mutating requests are rejected (`401`), the app preserves any unsaved script edit in `sessionStorage`, shows `"You were signed out. Sign in again to keep working."`, and restores and saves the edit after re-signing in; a disabled member's running jobs finish normally, while a removed member's jobs stop at their next step.

From: AC-001.4, AC-002.3

### Owner-managed accounts on the machine

The owner creates and manages accounts from a terminal on the Readcast machine: `readcast add-user <username>` creates a member account with a unique 2–32 character username (`a–z`, `0–9`, `-`, `_`, starting with a letter or digit, trimmed and lower-cased), a hidden twice-entered 8–1,024 character password, and a new private feed link that works immediately without restarting the server. `readcast list-users` prints each username, role (`owner` or `member`), active status, episode count, shared episode count (`Shared`), and disk use (never passwords, sessions, or feed links, and works when piped); `readcast disable-user` and `enable-user` toggle sign-in, feed access, and share-link access (`404` while disabled) while keeping episodes on disk; `readcast remove-user` asks for username confirmation then deletes the account, its sessions, its feed link, its share links, and its episodes; `readcast stop-sharing <username>` deletes all share links for an account (including `owner`) after username confirmation; `readcast set-limits` updates `--scripts-per-day`, `--rewrites-per-day`, and `--storage-gb` for a member. Invalid/taken/unknown usernames, mismatched or out-of-range passwords, non-terminal prompts, `disable-user`/`remove-user`/`set-limits` on `owner`, missing owner, or an un-upgraded 001/interrupted migration state exit `1` with one plain line and change nothing.

From: AC-002.1, AC-003.5, AC-004.1

### Setting and changing passwords

Running `readcast set-password [username]` (or `pdf-podcast set-password [username]`) in a terminal on the Readcast machine prompts twice with hidden input for an 8–1,024 character password (counted in Unicode code points, no spaces trimmed, spaces-only refused), stores a salted `hashlib.scrypt` hash in `~/.config/readcast/accounts.json` (`0600`), and bumps that account's session generation so only that person's existing sessions are invalidated on the next request without restarting the server. With no username, it targets `owner` (and on an install with no accounts, creates the `owner` account and prints `Username: owner`). Signed-in users (owner or member) can also change their own password in **Account → Change password** (hint: `"8 to 1,024 characters. Your other devices will be signed out."`) by entering their current password and a new one twice: this device receives a new session and stays signed in, every other device of theirs is signed out, a wrong current password answers `403` (`"Your current password isn't right."`) and counts toward the per-address guess limit (`429` when blocked, staying signed in), and mismatches, spaces-only passwords, or out-of-range lengths are caught on both client and server in the same order (length first, then spaces-only; client focuses the new-password field without sending a request, and bad new passwords never count as guesses on the server). An automated check (`tests/test_password_limits.py`) verifies that the client validation (`password.js`) and hint (`index.html`) stay aligned with `auth.py`'s `MIN_LENGTH` / `MAX_LENGTH` without hardcoded bounds in `passwordProblem()`.

From: AC-001.6, AC-002.1, AC-002.6, AC-004.1, AC-004.2, AC-004.4

### Per-account episode isolation and member-safe errors

Every signed-in person (owner and members) sees and changes only their own episodes, running jobs, and counts, and every `/api/episodes/<id>…` request naming a missing or another person's episode answers `404` before reading the request body or checking busy state (`POST` and `PUT` on a missing episode also answer `404`, except `PUT /api/episodes/link` which is a collection route). Members see only Readcast's own user-facing error messages (raw tool, provider, or system errors become `"Something went wrong. Try again, or ask the owner."` with details logged only on the server), while the owner still sees detailed errors. The **Account** menu also informs members that their files sit on the owner's machine.

From: AC-002.3

### Member usage limits

Members have server-enforced usage limits while the owner has none: by default 5 AI scripts per local day, 20 section rewrites per local day (both persisted on disk across restarts and counting failed/stopped runs), 1 heavy job at a time (script generation, section rewrite, recording, or local YouTube transcription), and a 2 GB storage cap (all files in their episode folders, checked before creating episodes, adding sources, uploading, or recording). Over-limit requests are rejected (`429`) with one plain sentence before starting work; editing, renaming, restoring versions, importing scripts, script-only generation, section rewrites, playing, and deleting always work even over the storage cap, a recording that pushes past 2 GB finishes, and deleting episodes frees storage immediately. The **Account** menu shows remaining daily counts and storage used for members and nothing for the owner.

From: AC-002.5

### Upgrade migration and rollback

On first start of 002 over a 001 single-owner install, Readcast automatically migrates `password.json`, `sessions.json`, and `feed.json` into `accounts.json` under an `owner` account (preserving the password, feed secret, and active sessions), backs up the 001 config files, and moves existing same-disk episode folders into `episodes/acct-<id>/` byte-for-byte with a crash-resumable journal (`migration.json`); non-episode entries in `episodes/` are left untouched. Fresh installs wait until `readcast set-password` creates `owner`, then adopt waiting episode folders on the next start; unexpected states refuse to start without modifying data, and move errors roll back to the 001 layout. `readcast migrate --undo` reverses the migration back to the 001 layout (carrying over the owner's current password, feed secret, sessions, and all owner episodes) when the server is stopped, no member accounts exist, and no share links remain (otherwise refusing and instructing to run `readcast stop-sharing owner` first).

From: AC-002.7, AC-003.5

## Not in this area

- Private podcast feed links, RSS XML, and secret rotation: see [feed.md](feed.md).
- Episode share links and the public listener page: see [sharing.md](sharing.md).

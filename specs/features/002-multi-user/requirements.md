# 002 Accounts for a few people, each with private episodes

Status: Implementing
Implements: R-008, R-007
Devices: both
Capabilities: access, feed

## Story

As the owner, I want to create Readcast accounts for a few people I choose and give them their sign-in details, so that each of them can make and listen to their own episodes without seeing mine or each other's, and without using up my LLM quota or my machine.

As an invited person (a **member**), I want to sign in with the username and password the owner gave me and use Readcast as if it were mine alone, so that my reading and my podcast feed stay private.

## Acceptance criteria

### AC-002.1 The owner creates and manages accounts on the machine

- **Given** a terminal on the Readcast machine
- **When** the owner runs `readcast add-user <username>`
- **Then** it asks twice, with hidden input, for a password and creates a member account. Password rules are those of AC-001.6: 12–1,024 characters, no trimming.
  - Usernames are 2–32 characters of `a–z`, `0–9`, `-` and `_`, and start with a letter or digit. Input is trimmed and lower-cased, and usernames are unique.
  - The account gets its own new private feed link. Its username and password work at once on every device, without a server restart.
- **And** `readcast list-users` lists each username with:
  - its role (owner or member),
  - whether it is active,
  - its number of episodes,
  - its disk use.
  It never shows passwords, sessions or feed links, and it works when piped.
- **And** `readcast set-password <username>` replaces that person's password and signs out only that person's devices. Plain `readcast set-password` still means the owner (AC-001.6). On an install with no accounts, it creates the owner account, always named `owner`, and prints `Username: owner`.
- **And** `readcast disable-user <username>` signs that person out everywhere, blocks sign-in and makes their feed answer `404`, all on the next request. `readcast enable-user <username>` undoes it, and their feed link works again unchanged. Their episodes stay on disk.
- **And** `readcast remove-user <username>` asks the owner to type the username again, then deletes the account, its sessions, its feed link and all its episodes. Jobs still running for that person stop at their next step and never re-create deleted folders.
- **And** `readcast set-limits <username>` accepts `--scripts-per-day N` (whole number 0–1,000), `--rewrites-per-day N` (0–1,000), `--storage-gb N` (0.1–1,000, decimals allowed), or any mix of these. Limits it doesn't name stay as they are.
- **Unhappy paths:** each of these exits with status `1` and a one-line reason, changing nothing:
  - a taken or invalid username, or an unknown one;
  - mismatched or out-of-range passwords;
  - non-terminal input to a command that prompts (`add-user`, `set-password`, `remove-user`);
  - `disable-user`, `remove-user` or `set-limits` on the owner;
  - `add-user`, or `set-password <username>`, before an owner exists. These say `"No owner yet. Run readcast set-password first."`;
  - any account command on a 001 install that hasn't been upgraded yet, or one whose upgrade was interrupted. That one says `"Start Readcast once to finish the upgrade."`

### AC-002.2 Signing in with a username, on phone and desktop

- **Given** a person with an active account on the sign-in page
- **When** they enter their username and password and choose **Sign in**, by touch or keyboard
- **Then** they land in Readcast signed in as themselves.
  - The form has a username field above the password field: `autocomplete="username"`, no autocorrect or auto-capitalise, and `>= 16 px` so phones don't zoom.
  - The server trims the username and ignores its case. Password managers save the pair.
  - Everything else in AC-001.2 still holds.
- **And** the **Account** menu shows who is signed in (their username), on phone and desktop.
- **Unhappy paths:**
  - A wrong password, an unknown username and a disabled account all get the same `401` answer, `"That username or password isn't right."`, in the same time, so nobody can learn which usernames exist.
  - The username stays filled in; the password is cleared and focused.
  - Five wrong tries from one address within 15 minutes still block that address (AC-001.3), whichever usernames were tried.
  - An empty username or password is blocked in the browser.

### AC-002.3 Each person sees only their own episodes and jobs

- **Given** the owner and a member, each with episodes
- **When** either of them works with an episode in any way: the library, opening or playing it, editing its script, versions, sources, starting, stopping or deleting a job, or a media or chapters link
- **Then** they see and change only their own episodes. The library, the running-jobs list and every count show only theirs, and a new episode belongs to whoever created it.
- **And** any request naming another person's episode answers `404`, on any method and route, exactly as an episode that doesn't exist does.
  - The check comes before the request body is read and before any busy check, so a `400`, `409` or timing difference can't reveal the episode either.
  - As a result, `POST` and `PUT` on a missing episode now answer `404` where some answered `400` before.
  - This holds for the owner too: the owner can't open a member's episodes in the app.
- **And** members see only messages Readcast writes for people. Examples: `"This PDF has no readable text."`, or the `debate` format's `"sources do not record a disagreement"`.
  - Anything that would show raw tool, provider or system output (`yt-dlp` or LLM error text, file paths, missing programs, unexpected failures) shows a member `"Something went wrong. Try again, or ask the owner."` instead.
  - The owner still sees the detailed error. Details go only to the server log.
- **Unhappy paths:** a member disabled or removed mid-task is signed out on the next request (AC-001.4 handles the unsaved draft). A disabled member's running jobs finish; a removed member's stop.

### AC-002.4 Each person has their own private feed

- **Given** a signed-in person
- **When** they open **Podcast feed** from the **Account** menu
- **Then** they see their own feed link, which lists only their episodes. **Copy** and **Reset link** work as in AC-001.5, and resetting changes only their link.
- **And** the owner's current feed link keeps working unchanged after this release, so the owner's podcast app needs no new subscription.
- **Unhappy paths:** each of these answers `404` with `Cache-Control: no-store`:
  - a disabled or removed member's feed link;
  - a link from before a reset;
  - an episode link that pairs one person's feed secret with another person's episode.

### AC-002.5 Members have usage limits; the owner has none

- **Given** a signed-in member with the default limits
- **When** they try to start something over a limit:
  - a 6th **AI script** (generate or regenerate a whole script) since local midnight on the machine;
  - a 21st **section rewrite** since local midnight;
  - a second **heavy job** while one is running. Heavy jobs are a script, a section rewrite, a recording (script plus recording together counts as one), and local YouTube transcription. Plain web, PDF and caption fetches don't count.
  - a new episode, an added source, an upload, or anything that will record (including **Write and record**) once their episodes use 2 GB or more. This is checked before anything starts, so no AI script is used up. Every file in their episode folders counts, caches included, with 1 GB = 1,000,000,000 bytes.
- **Then** nothing starts. They see one plain sentence naming the limit and when it frees up, for example `"You've used today's 5 AI scripts. More at midnight."`. Their work so far is untouched.
  - Editing, renaming, restoring a version, importing a script, script-only generation, section rewrites, playing and deleting always work, even over the storage limit. These write only small text files.
  - A recording that pushes them past 2 GB finishes.
  - Importing a finished script (R-003) never counts as an AI script.
- **And** the **Account** menu shows their usage on phone and desktop, for example `2 of 5 AI scripts · 18 of 20 rewrites left today · 0.4 of 2 GB used`.
- **And** the owner sees no limits and no usage line.
- **Unhappy paths:**
  - Two requests at the same moment can't both take the last slot.
  - A failed or stopped AI script or rewrite still counts for the day.
  - Deleting episodes frees storage at once.
  - Daily counts survive a server restart.

### AC-002.6 Change your own password in the app

- **Given** a signed-in person, owner or member
- **When** they choose **Change password** in the **Account** menu and enter their current password and a new one twice
- **Then** the new password works at once. This device gets a new session and stays signed in; every other device of theirs is signed out, and nobody else is affected.
  - The rules of AC-001.6 apply: 12–1,024 characters, no trimming.
  - The form works by touch and keyboard, with password-manager attributes (`current-password`, `new-password`).
- **Unhappy paths:**
  - A wrong current password answers `403` and `"Your current password isn't right."`. It never answers `401`, so the person isn't signed out.
  - A wrong current password counts towards the address's guess limit. Once blocked, the form answers `429` with `"Too many tries. Try again in N minutes."`, and the person stays signed in.
  - Mismatched new passwords or a length outside 12–1,024 are caught before sending, and the server checks again.

### AC-002.7 Existing data moves to the owner, with nothing lost

- **Given** the current single-owner install (a 001 install):
  - about 11 episodes (1.3 GB) in `episodes/`;
  - `password.json` in `~/.config/readcast/`;
  - `sessions.json` and `feed.json` there too, if they exist.
- **When** the new version starts for the first time
- **Then** it creates the owner account (username `owner`) with the current password, keeps the current feed secret, and keeps every signed-in device signed in as the owner. Every existing episode becomes the owner's.
  - Episode folders are moved on the same disk, never copied, re-encoded or rewritten. Each episode's files are byte-for-byte unchanged afterwards.
  - Entries in `episodes/` that aren't episodes are left alone.
- **And** the owner's library, playback, read-along and feed look exactly as before.
- **And** the migration runs only once and records each step in a journal. Later starts change nothing. A migration cut off by power loss or a crash resumes from its journal on the next start.
- **And** a fresh install (no accounts, no `password.json`) starts normally and shows the sign-in page's "run `readcast set-password`" message, as in AC-001.1. Episode folders found there wait, untouched, until the owner exists; the next start then moves them to the owner the same way.
- **Unhappy paths:**
  - If a move fails with an error, the migration puts back every move it already made and clears its journal and new account files. The 001 layout is then usable again, and the server doesn't start, logging one plain reason.
  - If the install is none of the states above (fresh, 001, finished 002, or a journal to resume), the server doesn't start and changes nothing.
  - Copies of the config files are kept before anything changes.
  - A tested `readcast migrate --undo` returns to the 001 layout for rollback. It moves every owner episode back, including ones made after the upgrade, and works without a journal. It carries the owner's current password, feed secret and sessions back, so nothing reverts. It refuses while the server is running or while any member account exists.

## Changes to existing behaviour

- Changes AC-001.1: the sign-in page asks for a username and a password. With no accounts at all, it tells the owner to run `readcast set-password` on the machine, as before.
- Changes AC-001.2: the sign-in form gains a username field (AC-002.2), and the session belongs to that person.
- Changes AC-001.3: the wrong-sign-in message becomes `"That username or password isn't right."`, also covers unknown and disabled usernames, and keeps the username filled in. The per-address guess limit is unchanged.
- Changes AC-001.4: sign-out also clears the signing-out person's saved playback positions and any draft held for them on that device (see "Shared devices" below).
- Changes AC-001.5: every account has its own feed link, and **Reset link** changes only your own (AC-002.4).
- Changes AC-001.6: `readcast set-password` takes an optional username and signs out only that person. With no username it means the owner.

## Non-functional requirements

Design recorded in [ADR 0002](../../../docs/adr/0002-accounts-and-per-account-layout.md) (accounts store, on-disk layout, locking, migration and rollback). It supersedes the single-account and one-writer-per-file parts of [ADR 0001](../../../docs/adr/0001-owner-sign-in-model.md).

- **Isolation by construction:** every episode lookup takes the signed-in person's account, and can't reach another person's episode even if a route forgets to check. A test walks every episode route the server knows with another person's episode id, and proves each answers `404`, the same way the 001 gate test walks every route.
- **Accounts store:** Python standard library only, kept in `~/.config/readcast/` (`0600`, atomic writes).
  - Each account has a random internal id, so a username can be renamed later without moving data. Ids and folder names can't be mistaken for episode ids by older code.
  - Each account has its own session generation, so a password change, disable or removal ends only that person's sessions.
- **No lost updates:** the CLI and the server both change account data (for example, a CLI `set-password` racing an in-app **Change password** or **Reset link**). Every such change is a read-modify-write under one cross-process lock, and a test races the two.
- **Same-time sign-in answers:** an unknown or disabled username still runs one scrypt check against a dummy hash, so the timing doesn't reveal it.
- **Limits are enforced on the server**, under a lock per account, before anything starts. The browser only shows them. Daily counts live on disk, written by the server only.
- **Migration safety:** before running for real, the migration is rehearsed on a copy of the real `episodes/` folder and config files, comparing episode counts, file sizes and checksums before and after. The live `episodes/`, `~/.config/readcast` and `readout.service` are touched only at deploy, with the owner's go: stop the service, migrate on start, then check.
- **Shared devices:** saved playback positions and drafts held for re-sign-in are kept per account in the browser.
  - Signing out clears that person's positions and held draft only.
  - A held draft for a different account is discarded on sign-in.
  - A held draft for an episode that answers `404` is discarded.
- **No new dependencies.** Zero frontend build step stays.
- **Speed:** the library and feed stay as fast as today for about 50 episodes per person. Measuring storage doesn't slow down page loads.
- The username field, usage line and change-password dialog follow `docs/sdd/ui-rules.md` and `docs/sdd/design-craft.md`, in light and dark, at phone and desktop sizes.
- **Honest privacy:** members are told, in the app's **Account** menu and here, that their files sit on the owner's machine and that the person running the machine can read them on disk. "Private" means private from other people using the app.

## Out of scope

- Creating, disabling or removing accounts from the app (machine only, AC-002.1). There is no admin screen.
- Self sign-up, email invitations, magic links, passkeys, two-factor sign-in.
- Resetting a forgotten password from the browser: the person asks the owner, who runs `readcast set-password <username>`.
- Sharing an episode between people, shared libraries or teams.
- Moving an episode from one person to another.
- Usage limits for the owner.
- A global job queue across people.
- A per-person choice of LLM provider or keys: members use the owner's OpenCode/Grok setup within their limits.
- Renaming usernames (the data model allows it later).
- Encrypting episodes at rest.
- Limiting CPU-heavy synchronous work other than YouTube transcription (PDF OCR, voice previews).

## Open questions

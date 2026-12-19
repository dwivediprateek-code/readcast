# 0002 Accounts and per-account episode layout

- **Status:** Accepted
- **Date:** 2026-12-19
- **Decided by:** Owner (wanted a few owner-created accounts with private data, D-025; accepted layout A and agreed the `002-multi-user` plan)
- **Reversibility:** One-way door

## Context

The owner wants to give a few people their own Readcast accounts. Those people must not see the owner's episodes or each other's. ADR 0001 assumed one owner: a single `password.json`, a single `feed.json`, one writer per file, and every episode flat in `episodes/<id>`. The live install has about 11 episodes (1.3 GB) and podcast apps subscribed to the owner's feed link. Detail: `specs/features/002-multi-user/`, decision log D-025 to D-036.

## Decision

- **One accounts file.** `~/.config/readcast/accounts.json` holds every account: a random internal id, username, role (`owner` or `member`), active flag, scrypt fields, a per-account session generation, the feed secret and limits. It replaces `password.json` and `feed.json`.
- **One lock for every write.** The CLI and the server both write the auth files, always as a read-modify-write under one `fcntl.flock` on `~/.config/readcast/.lock`. This replaces ADR 0001's one-writer-per-file rule.
- **Per-account folders.** Episodes live in `episodes/acct-<account id>/<episode id>/`, and the files inside each episode are unchanged.
- **Isolation by construction.** A per-request context variable selects the account folder, and every episode path resolves inside it. With no account set, lookups fail instead of falling back. Someone else's episode answers `404`.
- **Accounts are managed on the machine only** (`readcast add-user` and related commands, D-026). There's no admin screen.
- **Migration at first start-up.** It is journaled and moves folders by same-disk `rename`. It keeps the owner's password, sessions and feed link, rolls back on error, and resumes after a crash. `readcast migrate --undo` returns to the 001 layout while no members exist.

## Alternatives rejected

- **Flat folders with an `owner` field on each episode:** no move is needed, but one forgotten filter anywhere leaks an episode to another person.
- **Passing the account through every store and job function:** about 40 signature changes, and a missed call still reaches the shared folder.
- **A separate top-level `accounts/` folder:** it could sit on another disk, which would turn the move into a 1.3 GB copy.
- **SQLite:** more than a handful of accounts needs. JSON under one lock stays readable. RISK-001 names SQLite as the step up for `commercial-mvp`.
- **Keeping one writer per file:** in-app password changes, feed resets and `remove-user` must all touch the same records the CLI writes.
- **An in-app admin screen:** it adds an admin role that a stolen session could abuse, for accounts created rarely.

## Consequences

- **Easier:** adding a member is one command. Isolation is enforced in one place and tested by walking every route. A username can be renamed later without moving data.
- **Harder:** every new background thread must start through `jobs.spawn`, and every folder creation must go through the store helpers (grep tests enforce both). Rollback after members exist means removing them first, which deletes their episodes. The owner of the machine can still read members' files on disk.
- **Revisit when:** there are more than about ten accounts, there is more than one server process, self sign-up is wanted, or the gear moves to `commercial-mvp`. At that point, consider SQLite and a real admin surface.

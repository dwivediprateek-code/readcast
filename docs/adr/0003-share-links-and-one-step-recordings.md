# 0003 Share links and one-step recordings

- **Status:** Accepted
- **Date:** 2026-12-20
- **Decided by:** Owner (approved the `003-share-episode` spec with its `/s/<token>` link shape and raw link storage, D-043 and D-046; agreed the plan, D-048)
- **Reversibility:** One-way door (the link shape: links already sent must keep working). Costly (link storage, recording commit).

## Context

Feature 003 lets a signed-in person send one recorded episode to a friend with no account. This is the first route that is open to anyone. ADR 0001 and ADR 0002 put everything except the private feed behind sign-in. A link that has been sent lives on in chat apps and inboxes, so its address can't change later. The listener can also be mid-play while the owner re-records the episode. Today the render writes `episode.mp3` in place and changes the voices and pace in `meta.json` before it finishes. A listener could hear half a new file against the old transcript. Detail: `specs/features/003-share-episode/`, D-042 to D-048.

## Decision

- **The link shape is `<public address>/s/<token>`**, with `/audio`, `/cover` and `/transcript` under it. The token is the only key: no episode id, username or other data ever appears under `/s`. Only `GET` and `HEAD` are allowed. Every wrong, malformed, stopped or disabled-account link gets the same `404` page. The gate answers `/s` before the session check, never reads or sets a cookie, and adds `noindex`, `no-referrer` and `no-store` to every answer.
- **Links are stored raw** in `READCAST_AUTH_DIR/shares.json` (`0600`, written under the existing auth lock), next to the feed links, so the dialog can show the same link again. That is a logged exception to the hashing rule (D-043 item 9). Each token is 32 URL-safe characters (192 bits). The lookup compares the candidate with every stored token in constant time. There is at most one link per episode, and making one is idempotent.
- **A finished recording replaces the old one in one step.** The render writes staged `*.next.*` files. A commit, holding a per-episode lock, writes a `commit.json` journal, renames the staged files into place, writes the new `take.json`, updates `meta.json` and deletes the journal. After a crash, start-up finishes any commit that has a journal and deletes staged files that have none. Every `meta.json` read-modify-write takes the same lock. The folder layout does not change.

## Alternatives rejected

- **Links that carry the episode id** (`/e/<id>?k=<secret>`): a guessable part in the address, and the spec bans any episode id on the public side.
- **Hashed tokens:** the dialog could no longer show the link again, and the owner would have to make a new one to resend it. The risk is the same as for the raw feed links already kept in the same folder.
- **One folder per recording with a pointer file:** crash-safe by nature, but every reader changes, live data needs migrating, and `migrate --undo` to the 001 layout breaks.
- **A separate copy of each recording for the link:** it doubles storage on a 2 GB member cap.
- **A lock with no journal:** a power cut mid-commit could pair a new MP3 with the old transcript.

## Consequences

- **Easier:** the owner's own player also stops hearing half-written files during a re-record. Stopping a link is one row deleted. The CLI can count and stop links per account.
- **Harder:** every new writer of `meta.json` must use `store.update_meta`, which a grep test enforces. Every new route under `/s` must go through the share dispatcher so the headers and the single `404` apply. `migrate --undo` needs `stop-sharing` first. The link only works off the tailnet once `READCAST_PUBLIC_URL` points at a public address.
- **Revisit when:** links need expiry, several links per episode or view counts; there is more than one server process (the in-process lock stops being enough); or the gear moves to `commercial-mvp` (consider hashed tokens with a separate display copy, and a database).

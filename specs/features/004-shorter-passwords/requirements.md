# 004 Shorter passwords (8 characters minimum)

Status: Implementing
Implements: R-007, R-008
Devices: both
Capabilities: access

## Story

As the owner or a member, I want to choose a password as short as 8 characters, so that signing in on a phone is less of a chore, while the guess limit and the slow hash still protect the account.

## Acceptance criteria

The only rule that changes is the shortest allowed new password: 8 characters instead of 12. Everything else about passwords, sessions and the guess limit stays as AC-001.6, AC-002.1 and AC-002.6 describe it.

### AC-004.1 Setting a password on the machine

- **Given** a terminal on the Readcast machine
- **When** the owner runs `readcast set-password [username]` or `readcast add-user <username>` and types the same 8-character password twice
- **Then** it is accepted and saved exactly as a 12-character one would be: a salted `scrypt` hash, every session of that account signed out by `set-password` (as AC-001.6 and AC-002.1 say), nobody signed out by `add-user`
- **Unhappy paths:**
  - 7 characters, or more than 1,024, is refused with `The password must be 8 to 1,024 characters.`, exits `1`, and nothing changes.
  - Only spaces is refused as today (`The password can't be only spaces.`). Spaces are never trimmed, so `"  abcdef"` counts as 8.

### AC-004.2 Changing your password in the app

- **Given** a signed-in person on a phone (touch) or a desktop (keyboard and mouse)
- **When** they open **Account → Change password**
- **Then** the hint reads `8 to 1,024 characters. Your other devices will be signed out.`
- **And** an 8-character new password, typed twice with the right current password, is accepted, and the rest of AC-002.6 happens as before
- **Unhappy paths:**
  - A new password under 8 or over 1,024 characters is caught before sending with `The new password must be 8 to 1,024 characters.`, focus on the first new-password field, and nothing is sent.
  - A new password of 8 or more characters that is only spaces is caught before sending with `The password can't be only spaces.`, with the same focus. The dialog checks in the server's order (length first, then spaces), so an empty or shorter entry, spaces or not, gets the length message on both client and server.
  - If the server gets one anyway, it refuses it with the same rule and the person stays signed in.
  - Wrong current password, mismatch and the guess limit (`403`, `429`) behave exactly as in AC-002.6.

### AC-004.3 Signing in and existing passwords

- **Given** accounts whose passwords were set before this change (12+ characters) and accounts with a new 8–11 character password
- **When** each person signs in on any address
- **Then** both kinds sign in normally. No existing password, hash, session or feed link is changed, and nobody is asked to reset.
- **And** sign-in itself has no length rule: a wrong password of 1–7 characters, or over 1,024 characters within the 4 KB body cap, is checked and counted like any other wrong password (5 tries per address in 15 minutes).
- **And** sign-in's existing guards are unchanged: an empty or spaces-only password answers `401` without being counted (AC-001.3), and a body over 4 KB answers `413` without being counted (D-016).

### AC-004.4 The limits can't drift apart

- **Given** the limits in `auth.py`, the in-app check in `password.js` and the hint in `index.html`
- **When** `bash scripts/check.sh` runs
- **Then** a test fails if the in-app check or the hint differs from the server's minimum **or** maximum. The CLI and the app's server route already share `auth.py`.
- **And** the product spec and the decision log say 8–1,024 when this spec is approved; `specs/capabilities/access.md` is updated by `sdd-replan` at merge, as for every feature. The test checks code only, not the docs.

## Changes to existing behaviour

- Changes AC-001.6: new passwords set with `readcast set-password` may be 8 to 1,024 characters (was 12).
- Changes AC-002.1: `readcast add-user` accepts 8 to 1,024 characters (was 12).
- Changes AC-002.6: the in-app Change password form and its hint use 8 to 1,024 characters (was 12).

## Non-functional requirements

- No new dependencies and no data migration. Stored hashes keep their format and `scrypt` cost.
- Supersedes the 12-character minimum in D-005 and D-016 only. The upper bound (1,024), no trimming, spaces-only refusal, the 4 KB sign-in body cap and the guess limiter stay.
- Length is counted in characters (Unicode code points) on both client and server, as today.
- If the minimum is ever raised again, passwords already set stay valid until their owner changes them; nobody is locked out.

## Out of scope

- A common-password or breached-password blocklist (the owner declined it, accepting the risk given `scrypt` and the 5-tries-per-15-minutes limit).
- Strength meters, character-class rules or forced resets.
- Any change to sessions, the guess limiter, feed links or share links.

## Open questions

None.

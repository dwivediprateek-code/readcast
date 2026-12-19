# 0001 Owner sign-in model

- **Status:** Accepted; the single account and one-writer-per-file parts are superseded by 0002
- **Date:** 2026-12-19
- **Decided by:** Owner (accepted the recommendations in the `001-user-login` spec and plan)
- **Reversibility:** Costly

## Context

Readcast is public at `readcast.prateekdwivedi.com` through a Cloudflare tunnel that connects to the machine's Tailscale address (`100.86.131.2:8020`). Until now anyone who could reach it could read episodes, spend LLM quota and delete work. Only the owner uses it. Podcast apps fetch the RSS feed and audio and can't sign in. Detail: `specs/interview/decision-log.md` D-002 to D-022.

## Decision

- **One owner account, password only.** The password is set or reset with `readcast set-password` on the machine and stored as a salted `hashlib.scrypt` hash with its parameters. Python standard library only.
- **Server-side sessions.** A random 256-bit token sits in an `HttpOnly`, `SameSite=Lax` cookie and is stored only as a hash. Sessions last until 30 days pass without a visit. A password change bumps a generation number that ends every session.
- **Files outside the repository**, in `~/.config/readcast/` (mode `0600`), with one writer per file: the CLI writes `password.json`, the server writes `sessions.json` and `feed.json`.
- **No address skips sign-in.** That covers localhost, LAN and Tailscale. Public traffic arrives from a Tailscale address, so any such bypass would open the public site.
- **Forwarded headers are trusted only from the machine itself:** loopback, or the address the connection arrived on.
- **One gate before all routing.** It denies by default and checks same-origin on every request that changes data.
- **Private feed.** The feed lives at `/feed/<secret>/…`, with the secret in the path, resettable from the app and kept across password changes. `/podcast.xml` is retired.

## Alternatives rejected

- **Multi-user accounts with per-user isolation now:** they touch every route and the on-disk layout and need a migration. They move to `002-multi-user` (D-002).
- **Local or Tailscale requests skip sign-in:** the tunnel's traffic would count as local and open the public site (D-004, D-020).
- **Email magic links or passkeys:** magic links need an email service. Passkeys can be added later without changing stored data (D-005).
- **Signed stateless cookies:** they can't be revoked on sign-out or on a password change without a revocation list.
- **A web framework or auth library:** that would mean rewriting a working stdlib server for one gate (D-008).
- **A public feed, or a feed behind sign-in:** a public feed leaks every episode, and podcast apps can't sign in (D-003).

## Consequences

- **Easier:** reaching Readcast safely from anywhere; one place (the gate) to audit; the password can be recovered from the machine.
- **Harder:** podcast apps must re-subscribe once. A second user needs `002-multi-user`, which will replace the single password file with accounts and must migrate sessions and the feed secret. Rolling back means stopping the tunnel first.
- **Revisit when:** someone other than the owner needs access, the tunnel's target address changes, or the gear moves to `commercial-mvp`.

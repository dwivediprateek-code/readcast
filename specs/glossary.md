# Glossary

Shared terms used across Readcast specs, code, and UI.

- **Account menu**: The single header menu button on both phone and desktop that holds **Podcast feed** and **Sign out**.
- **Feed secret**: The random URL-safe token stored in `feed.json` and embedded in `/feed/<secret>/...` URLs so podcast apps can fetch episodes without a session cookie.
- **Gate**: The central pre-routing check in `gate.py` (`GateMixin`) that enforces same-origin on mutating requests, exempts open routes, and denies unauthenticated requests by default.
- **Generation number**: An integer stored in `password.json` and copied into each session in `sessions.json`; bumped on every `readcast set-password` run so older sessions become invalid immediately.
- **Owner session**: A server-side login session stored as a SHA-256 hash of a 256-bit random token in `sessions.json` and carried by the `readcast_session` `HttpOnly`, `SameSite=Lax` cookie for 30 days from last visit.
- **Private feed**: The unauthenticated RSS feed and media endpoints at `/feed/<secret>/podcast.xml` and `/feed/<secret>/episodes/<id>/...`, replacing the retired `/podcast.xml`.
- **Trusted peer**: A TCP connection from loopback (`127.0.0.1`, `::1`) or the socket's own local address (`getsockname()[0]`), whose `X-Forwarded-Proto`, `CF-Connecting-IP`, and `X-Forwarded-For` headers are trusted (used for the Cloudflare tunnel over Tailscale).
- **Account**: One person's sign-in (username, password hash, random internal id, role, active flag, limits) with its own sessions, feed secret and episodes. Added by `002-multi-user`.
- **Owner**: The one account created from the 001 install and exempt from limits. Only the owner's machine access can create, reset, disable or remove accounts.
- **Member**: An account the owner created for someone else. Sees only their own episodes and has usage limits.
- **AI script**: One whole-script generate or regenerate run that calls the LLM. It counts towards a member's daily limit; importing a finished script doesn't.
- **Section rewrite**: One LLM rewrite of part of a script (`/script/section`). It has its own daily limit for members.
- **Heavy job**: A script, a section rewrite, a recording, or a local YouTube transcription. Members can run one at a time.

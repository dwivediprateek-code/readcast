# Glossary

Shared terms used across Readcast specs, code, and UI.

- **Account menu**: The single header menu button on both phone and desktop that shows the signed-in username (plus usage and privacy note for members) and holds **Podcast feed**, **Change password**, and **Sign out**.
- **Feed secret**: The random URL-safe token stored per account in `accounts.json` (previously `feed.json`) and embedded in `/feed/<secret>/...` URLs so podcast apps can fetch that person's episodes without a session cookie.
- **Gate**: The central pre-routing check in `gate.py` (`GateMixin`) that enforces same-origin on mutating requests, exempts open routes, and denies unauthenticated requests by default.
- **Generation number**: An integer stored per account in `accounts.json` (previously `password.json`) and copied into each session in `sessions.json`; bumped on every `readcast set-password` or in-app **Change password** so that account's older sessions become invalid immediately.
- **Session** (formerly **Owner session**): A server-side login session stored as a SHA-256 hash of a 256-bit random token in `sessions.json` (with `"account": <id>`) and carried by the `readcast_session` `HttpOnly`, `SameSite=Lax` cookie for 30 days from last visit.
- **Private feed**: The unauthenticated RSS feed and media endpoints at `/feed/<secret>/podcast.xml` and `/feed/<secret>/episodes/<id>/...`, replacing the retired `/podcast.xml`.
- **Trusted peer**: A TCP connection from loopback (`127.0.0.1`, `::1`) or the socket's own local address (`getsockname()[0]`), whose `X-Forwarded-Proto`, `CF-Connecting-IP`, and `X-Forwarded-For` headers are trusted (used for the Cloudflare tunnel over Tailscale).
- **Account**: One person's sign-in (username, password hash, random internal id, role, active flag, limits) with its own sessions, feed secret and episodes. Added by `002-multi-user`.
- **Owner**: The one account created from the 001 install (always named `owner`) and exempt from limits. Only the owner's machine access can create, reset, disable or remove accounts.
- **Member**: An account the owner created for someone else. Sees only their own episodes and has usage limits.
- **Username**: A unique 2–32 character identifier (`a–z`, `0–9`, `-`, `_`, starting with a letter or digit; trimmed and lower-cased on input).
- **AI script**: One whole-script generate or regenerate run that calls the LLM. It counts towards a member's daily limit; importing a finished script doesn't.
- **Section rewrite**: One LLM rewrite of part of a script (`/script/section`). It has its own daily limit for members.
- **Daily limit**: A per-member midnight-resetting cap on **AI scripts** (default 5/day) and **section rewrites** (default 20/day), persisted in `usage.json`.
- **Storage cap**: A per-member disk quota (default 2 GB = 2,000,000,000 bytes) across all files in their episode folders, checked before starting new episodes, sources, uploads, or recordings.
- **Heavy job**: A script, a section rewrite, a recording, or a local YouTube transcription. Members can run one at a time.
- **Migration / undo**: Automatic one-time upgrade on `serve` start-up that moves a `001` install into `accounts.json` and `episodes/acct-<id>/` using a `migration.json` journal and `backup-001-<UTC>/`; reversible with `readcast migrate --undo` when stopped and no members exist.
- **Share link**: A per-episode public bearer URL (`/s/<token>`) backed by a 192-bit URL-safe token stored in `shares.json`, allowing anyone with the link to open the standalone listener page for that single recorded episode without signing in.
- **Take**: One finished recording of an episode, identified by a random id in `take.json` alongside its committed `recorded.json`, `words.json`, `episode.wav`, and `episode.mp3`.
- **Staged recording**: Temporary `*.next.*` output files written during a TTS render and swapped into place atomically under `episode_lock` via a `commit.json` journal only once the recording finishes.
- **Gone page**: The plain `404` HTML page (`gone.html`) returned for any stopped, disabled, missing, or malformed share link, or any invalid path under `/s`.
- **Topic**: A short label (at most 40 characters) for something the included sources cover, suggested on demand by **Suggest topics** and saved in the episode's `meta.json` under `topics`, tied to the set of included sources it was made from. Added by `005-focus-topics`.
- **Topic choice**: A topic's setting: neutral, **More** (fuller notes and more script time) or **Leave out** (no notes, so the script can't say it). Sent to the model as lines next to Focus, never inside it.
- **Play**: One visit to a share link that listened to one recording for 10 seconds of real playing time, or to the end of a recording shorter than that. Plays count visits, not people. Added by `006-listen-stats`.
- **Time listened**: Real time the audio was playing on a share page, added up over all plays (10 minutes at `2×` is 5 minutes).
- **Heard**: How much of the recording one play covered, ignoring repeats and skips; a play that heard 90% is **Finished**.
- **Angle**: A suggested question the episode could answer, returned with the topics. Tapping it adds it to the Focus text.
- **Skim**: What the topic call reads instead of full text: each included source's title, headings and paragraph openings, capped at 6,000 characters per source and 24,000 in all.
- **Script version**: A 16-character hash of the saved `script.json`, returned with every full episode answer as `script_version`. A script save sends the version its copy started from; the server refuses it with `409` if the script has changed since. Added by `007-safe-script-saves`.
- **Conflict** (script): A script save refused because the script changed on another device since this page loaded it. The page shows the conflict notice with **Load the latest** (take the server copy) or **Keep mine** (move the server copy to **Earlier scripts**, then save this copy). Added by `007-safe-script-saves`.

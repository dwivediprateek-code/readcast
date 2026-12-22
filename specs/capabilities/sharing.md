# Sharing

Covers: Sharing one recorded episode by a private link, and the public listener page it opens
Last changed by: 006-listen-stats

How this part of the product behaves today. Read this, not old feature folders, to learn current behaviour. Feature folders keep the history; this file keeps the present.

`sdd-replan` updates it when a feature is merged: new rules are added, changed rules rewritten, removed rules deleted. Each rule names every criterion that still shapes it, oldest first. `scripts/check-specs.mjs` fails if a Done feature's criterion appears in no capability file, or if a named criterion doesn't exist.

## Rules

### Sharing a recorded episode by link

Signed-in users (owner or member) see a **Share** button next to **Delete** on every tab of any of their own episodes that has a finished recording. Episodes without a finished recording have no **Share** button, and `POST /api/episodes/<id>/share` refuses with `409` (`"Record this episode before sharing it."`). Opening **Share** shows a dialog stating that anyone with the link can listen and read along without seeing other episodes, with one **Create link** button (closing without creating shares nothing). Choosing **Create link** returns the episode's single 192-bit URL-safe token (`32` characters) as `<public address>/s/<token>`, using `READCAST_PUBLIC_URL` when set and valid or the browser's origin otherwise; when that address is private (plain `http`, `localhost`, loopback, private/CGNAT IP, `.ts.net`/`.local`/`.lan`/`.internal`/`.home.arpa`, or a single-label host), the dialog notes that the link only works on the user's own network. On coarse-pointer touch devices with `navigator.share`, the primary button is **Share…** with **Copy** beside it; elsewhere (including desktop Safari), only **Copy** is shown, falling back to selecting the text when clipboard access is unavailable. Reopening **Share** shows the same link, its listening stats (see Listening stats) and **Stop sharing**; Share and Stop sharing continue working while a script or recording job runs and count toward no AI limit or storage cap.

From: AC-003.1, AC-006.1

### Public listener page

Anyone, signed in or not, can open `/s/<token>` (`GET` or `HEAD` only, except `POST /s/<token>/listen` (see Listening reports); cross-site non-`GET`/`HEAD` requests answer `403`, and any other method answers `405` with `Allow: GET, HEAD`) to view a standalone page with no Readcast header, Account menu, shelf, theme switch, download button, sources, source notes, show notes, script editor, versions, username, feed link, or episode id. The page displays the episode's cover, title, one-line summary, length, the shared player (play/pause, ±15 s, scrubber, chapters, `1×`–`2×` speed, highlight mode), the read-along transcript with speaker names and word/sentence highlighting (falling back to sentence-only when no `words.json` exists, without triggering timing work), and a plain `"Made with Readcast"` line with no sign-in link. Light and dark mode follow the device setting, `Space` and `←`/`→` work on desktop, audio streams with `Range` (`206`), and Open Graph metadata (`og:title`, `og:description`, `og:image` pointing to `/s/<token>/cover`) supports link previews. `/s/<token>` never reads or sets a session cookie (leaving `/api/...` unauthenticated for strangers), stores playback position and settings in its own `readcast-listen-*` `localStorage` keys without touching the signed-in app's storage (the listening reports add no cookie and no key), sends `Cache-Control: no-store`, `X-Robots-Tag: noindex`, and `Referrer-Policy: no-referrer` on every response under `/s`, and masks `/s/...` tokens as `/s/***` in server logs.

From: AC-003.2, AC-006.2

### Stopping sharing and gone state

Choosing **Stop sharing** and confirming deletes the episode's link (`DELETE /api/episodes/<id>/share`); subsequent requests to `/s/<token>` and its `/audio`, `/cover`, and `/transcript` subpaths answer `404` with a plain gone page (`"This link doesn't work any more. Ask the person who sent it for a new one."`), and a playing listener stops at its next audio request. Creating a link again generates a new, different token. Stopping a link also deletes its listening stats, even when the stats file is damaged, and Create link afterwards starts at zero. Deleting an episode or removing its account deletes its share links and their stats; disabling an account makes its links answer `404` while disabled and restores them, with their stats, when re-enabled. Wrong, malformed, missing, stopped, or disabled tokens, as well as path tricks (`..`, percent-encoding, extra segments, `/s`, `/s/`, or episode ids), all return the byte-identical `404` gone page, using constant-time full-table `hmac.compare_digest` comparison and a single `accounts.by_id` lookup.

From: AC-003.3, AC-006.5

### Recorded snapshots and one-step publishing

Recordings are rendered to staged `*.next.*` files and published atomically under a per-episode lock (`episode_lock`) with a crash-resumable `commit.json` journal and `take.json` metadata (`takes.py`), while start-up settles interrupted commits and backfills `take.json` for older episodes; stopping or failing a render discards staged files and leaves the live recording untouched. A share link serves the last finished recording's audio, transcript, speaker names (`recorded.json` or take voices), and chapters, unaffected by unrecorded script edits or running/failed recordings. The episode's current title and one-line summary update immediately, and covers (`cover-3-<key>.png`) are redrawn atomically under `episode_lock` whenever the title, source kinds, or recorded shape change. The listener page requests `/s/<token>/audio?take=<id>`: if a new recording finishes mid-play, the old take answers `404` and the page fetches `/transcript` once, switching to the gone view if `404`, loading the new take at the clamped position without reloading if the take changed, or showing `"The recording would not play. Try again."` with a **Try again** button (without looping) if the take is unchanged.

From: AC-003.4

### Shared labels and machine controls

Signed-in users see a **Shared** label next to the episode title on their shelf and next to the **Share** button on the episode page for their own shared episodes only; users never see other accounts' labels or links, and the owner cannot see or stop members' links in the app. On the machine, `readcast list-users` includes a **Shared** column counting each account's shared episodes (including disabled accounts), and `readcast stop-sharing <username>` deletes every share link of that account (including `owner`) and those links' listening stats after terminal confirmation (or exits `0` with `"<username> has no shared episodes."` when none exist), taking effect immediately while the server is running.

From: AC-003.5, AC-006.5

### Listening stats

On their own shared episode, a signed-in owner or member who opens **Share** (phone or desktop, also while a job runs) sees below the link four figures for that link, fetched by `GET /api/episodes/<id>/share/stats` each time the dialog opens and not updated while it stays open: **Plays**, **Listened** (`under 1 min`, `4 min`, `1 h`, `1 h 12 min`), **Finished** (`N of 1 play`, `N of M plays`) and **Last played** (`21 Dec, 14:05` in the device's time zone, with the year only for earlier years), then the note `A play is a visit that listened for 10 seconds or more (or to all of a shorter episode). No names or devices are recorded.` With no plays (and straight after **Create link**, with no request) one line reads `No plays yet.`. If the stats can't load (network, server, or a damaged stats file), the line reads `Couldn't load listening stats.` with a **Try again** button, and the link, Copy, Share… and Stop sharing keep working; an answer that arrives after the dialog moved on is dropped. The figures are rendered as text; at 360 px they sit in two rows. Another person's episode answers `404`, and the owner can't see members' stats in the app. A **play** is one visit listening to one recording for 10 s of real playing time (or to the end of a recording shorter than that); **Finished** is a play that heard 90% of its recording.

Stats are kept per link in `READCAST_AUTH_DIR/listens/<sha256(token)[:32]>.json` (`0600`, folder `0700`, removed when empty), outside episode folders and storage caps. Each file holds only total plays, total time listened, finished plays, the time of the latest counted report, today's local date with its count of new plays, and for open plays their id, take, start, latest counted report, time listened and heard. They survive restarts and re-recordings (later plays count against the new recording). A damaged or unreadable file is never overwritten: reports for that link aren't counted until **Stop sharing** deletes it.

From: AC-006.1, AC-006.4, AC-006.5

### Listening reports

The listener page (`static/share-report.js`) makes a random 22-character play id per recording shown, kept only in memory, and once the threshold is met sends `POST /s/<token>/listen` with only `{take, play, listened, heard}` at once, about every 30 s while playing, and on pause, end, hide or close (`fetch` with `keepalive`, no credentials, no retry; failures are invisible). A take switch ends the old play and starts a new one. The route is answered through the share dispatcher before the session check: `204` whether counted or ignored; the gone `404` for a wrong, malformed, stopped or disabled-account token (and for `GET`/`HEAD` on `/listen`); `405 Allow: POST` for other methods there; `413` over 1 KB; `400` for anything but exactly those four keys with the right shapes and finite non-negative numbers; `403` cross-site; the `/s` headers, no cookie, the token masked and the body never logged. The server never takes the episode lock for it and writes under the auth folder lock after re-checking the link, so a report can't bring stats back after the link stops. It caps what a report adds: a first report counts at most 45 s; later time listened grows by at most the real time since the play's last counted report plus 5 s, and at most 3 times the recording's length; heard stays within the recording and within twice time listened plus 5 s; figures never go down; a play stays tied to its first take, counts for 6 hours (later reports are ignored, not new plays), and at most 200 new plays per link per local day count. **Last played** moves only when a report counts something.

From: AC-006.2, AC-006.3, AC-006.4

## Not in this area

- The private podcast feed for one's own podcast app: see [feed.md](feed.md).
- Sign-in, access gate, and account management: see [access.md](access.md).

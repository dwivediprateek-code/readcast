# Sharing

Covers: Sharing one recorded episode by a private link, and the public listener page it opens
Last changed by: 003-share-episode

How this part of the product behaves today. Read this, not old feature folders, to learn current behaviour. Feature folders keep the history; this file keeps the present.

`sdd-replan` updates it when a feature is merged: new rules are added, changed rules rewritten, removed rules deleted. Each rule names every criterion that still shapes it, oldest first. `scripts/check-specs.mjs` fails if a Done feature's criterion appears in no capability file, or if a named criterion doesn't exist.

## Rules

### Sharing a recorded episode by link

Signed-in users (owner or member) see a **Share** button next to **Delete** on every tab of any of their own episodes that has a finished recording. Episodes without a finished recording have no **Share** button, and `POST /api/episodes/<id>/share` refuses with `409` (`"Record this episode before sharing it."`). Opening **Share** shows a dialog stating that anyone with the link can listen and read along without seeing other episodes, with one **Create link** button (closing without creating shares nothing). Choosing **Create link** returns the episode's single 192-bit URL-safe token (`32` characters) as `<public address>/s/<token>`, using `READCAST_PUBLIC_URL` when set and valid or the browser's origin otherwise; when that address is private (plain `http`, `localhost`, loopback, private/CGNAT IP, `.ts.net`/`.local`/`.lan`/`.internal`/`.home.arpa`, or a single-label host), the dialog notes that the link only works on the user's own network. On coarse-pointer touch devices with `navigator.share`, the primary button is **Share…** with **Copy** beside it; elsewhere (including desktop Safari), only **Copy** is shown, falling back to selecting the text when clipboard access is unavailable. Reopening **Share** shows the same link and **Stop sharing**; Share and Stop sharing continue working while a script or recording job runs and count toward no AI limit or storage cap.

From: AC-003.1

### Public listener page

Anyone, signed in or not, can open `/s/<token>` (`GET` or `HEAD` only; cross-site non-`GET`/`HEAD` requests answer `403`, and any other method answers `405` with `Allow: GET, HEAD`) to view a standalone page with no Readcast header, Account menu, shelf, theme switch, download button, sources, source notes, show notes, script editor, versions, username, feed link, or episode id. The page displays the episode's cover, title, one-line summary, length, the shared player (play/pause, ±15 s, scrubber, chapters, `1×`–`2×` speed, highlight mode), the read-along transcript with speaker names and word/sentence highlighting (falling back to sentence-only when no `words.json` exists, without triggering timing work), and a plain `"Made with Readcast"` line with no sign-in link. Light and dark mode follow the device setting, `Space` and `←`/`→` work on desktop, audio streams with `Range` (`206`), and Open Graph metadata (`og:title`, `og:description`, `og:image` pointing to `/s/<token>/cover`) supports link previews. `/s/<token>` never reads or sets a session cookie (leaving `/api/...` unauthenticated for strangers), stores playback position and settings in its own `readcast-listen-*` `localStorage` keys without touching the signed-in app's storage, sends `Cache-Control: no-store`, `X-Robots-Tag: noindex`, and `Referrer-Policy: no-referrer` on every response under `/s`, and masks `/s/...` tokens as `/s/***` in server logs.

From: AC-003.2

### Stopping sharing and gone state

Choosing **Stop sharing** and confirming deletes the episode's link (`DELETE /api/episodes/<id>/share`); subsequent requests to `/s/<token>` and its `/audio`, `/cover`, and `/transcript` subpaths answer `404` with a plain gone page (`"This link doesn't work any more. Ask the person who sent it for a new one."`), and a playing listener stops at its next audio request. Creating a link again generates a new, different token. Deleting an episode or removing its account deletes its share links; disabling an account makes its links answer `404` while disabled and restores them when re-enabled. Wrong, malformed, missing, stopped, or disabled tokens, as well as path tricks (`..`, percent-encoding, extra segments, `/s`, `/s/`, or episode ids), all return the byte-identical `404` gone page, using constant-time full-table `hmac.compare_digest` comparison and a single `accounts.by_id` lookup.

From: AC-003.3

### Recorded snapshots and one-step publishing

Recordings are rendered to staged `*.next.*` files and published atomically under a per-episode lock (`episode_lock`) with a crash-resumable `commit.json` journal and `take.json` metadata (`takes.py`), while start-up settles interrupted commits and backfills `take.json` for older episodes; stopping or failing a render discards staged files and leaves the live recording untouched. A share link serves the last finished recording's audio, transcript, speaker names (`recorded.json` or take voices), and chapters, unaffected by unrecorded script edits or running/failed recordings. The episode's current title and one-line summary update immediately, and covers (`cover-3-<key>.png`) are redrawn atomically under `episode_lock` whenever the title, source kinds, or recorded shape change. The listener page requests `/s/<token>/audio?take=<id>`: if a new recording finishes mid-play, the old take answers `404` and the page fetches `/transcript` once, switching to the gone view if `404`, loading the new take at the clamped position without reloading if the take changed, or showing `"The recording would not play. Try again."` with a **Try again** button (without looping) if the take is unchanged.

From: AC-003.4

### Shared labels and machine controls

Signed-in users see a **Shared** label next to the episode title on their shelf and next to the **Share** button on the episode page for their own shared episodes only; users never see other accounts' labels or links, and the owner cannot see or stop members' links in the app. On the machine, `readcast list-users` includes a **Shared** column counting each account's shared episodes (including disabled accounts), and `readcast stop-sharing <username>` deletes every share link of that account (including `owner`) after terminal confirmation (or exits `0` with `"<username> has no shared episodes."` when none exist), taking effect immediately while the server is running.

From: AC-003.5

## Not in this area

- The private podcast feed for one's own podcast app: see [feed.md](feed.md).
- Sign-in, access gate, and account management: see [access.md](access.md).

# 006 Listening stats for share links

Status: Implementing
Implements: R-009, R-007
Devices: both
Capabilities: sharing, access

## Story

As a signed-in person (owner or member) who sent an episode's share link to friends, I want to see whether it was played, for how long and how far people got, so that I know if the episode landed, without learning who listened.

As the friend with the link, I want the page to look and play exactly as before, and to stay anonymous.

## Acceptance criteria

Words used below:

- A **visit** is one opening of the share page in a browser tab. It ends when the tab is closed or reloaded. Nothing ties two visits together.
- A **play** is one visit listening to one recording, once at least 10 seconds of audio have actually played, or the whole recording if it is shorter than 10 seconds. Plays count visits, not people: one friend who listens twice, or reloads, makes two plays.
- **Time listened** is real time the audio was playing (not paused, buffering or seeking), added up over all plays. Ten minutes of audio at `2×` adds 5 minutes.
- **Heard** is how much of the recording one play covered: the seconds of it that actually played at least once, ignoring repeats and the parts skipped over.
- A play is **finished** when it heard at least 90% of the recording it is playing.

### AC-006.1 See a link's listening stats

- **Given** a signed-in person whose episode has a share link
- **When** they open **Share** on that episode, on a phone (touch) or a desktop (keyboard and mouse), including while a script or recording job runs on it
- **Then** below the link the dialog shows four figures for that link: **Plays**, **Listened** (total time listened), **Finished** (as `N of M plays`, or `N of 1 play`) and **Last played**.
- **And** one quiet line under them reads: `A play is a visit that listened for 10 seconds or more (or to all of a shorter episode). No names or devices are recorded.`
- **And** formats are exact:
  - **Listened:** `under 1 min` below 60 seconds; whole minutes rounded down below an hour (`4 min`); hours and minutes above that (`1 h 12 min`), with the minutes left out when they are zero (`1 h`, `2 h`).
  - **Last played:** day, short month and 24-hour time in the device's own time zone, with the year only when it isn't the current year (`21 Dec, 14:05`; `21 Dec 2025, 14:05`).
- **And** the figures are fetched each time the dialog opens; they don't change while it stays open.
- **And** at 360 pixels wide the figures wrap into two rows with no sideways scrolling; a screen reader reads each label with its figure; the existing Copy, Share… and Stop sharing buttons are unchanged.
- **Unhappy paths:**
  - No plays yet: the figures are replaced by one line, `No plays yet.` Choosing **Create link** shows this line straight away, with no second request.
  - The episode isn't shared: no stats appear, only today's **Create link** dialog.
  - The stats can't be loaded (network error, server error, or a damaged stats file on the machine): the line reads `Couldn't load listening stats.` with a **Try again** button (reachable by touch and `Tab`) that fetches them once more. The link, Copy, Share… and Stop sharing still work, and the listener's playback is unaffected.
  - Another person's episode: the request answers `404` like any other route for it, so nobody sees stats for an episode that isn't theirs. The owner can't see members' stats in the app.

### AC-006.2 The listener's page reports progress, invisibly

- **Given** anyone on a working share link, on a phone or a desktop
- **When** audio plays
- **Then** the page looks, plays and responds exactly as today: no banner, no notice, no new control.
- **And** once a play's threshold is reached (10 seconds of playing, or the end of a recording shorter than that), the page tells the server a play began, then sends that play's time listened and heard about every 30 seconds while playing, and once more when the listener pauses, the recording ends, or the tab is hidden or closed.
- **And** each report carries only the link's token, the recording (`take`) being played, a play id and the two numbers. The play id is made for that play, lives only in the page's memory and is never stored on the device or in a cookie.
- **And** the page adds no cookie and no new `localStorage` key; its saved place, speed and highlight mode stay as today.
- **Unhappy paths:**
  - A report fails (offline, the server is down, `429`, any error): playback, seeking and the transcript carry on unaffected, nothing is shown to the listener, and the report isn't retried. At most the last 30 seconds of a play go uncounted.
  - The link is stopped mid-play: reports get `404` and are dropped quietly; the page switches to the gone view only through today's rule (its next audio request).
  - A visit that never reaches the threshold sends nothing and counts nothing.
  - A new recording replaces the old one mid-play (today's take switch): the old play ends where it was last counted, and the page makes a new play id for the new recording, which counts as a new play once it reaches the threshold. So a visit that spans a re-recording can make two plays.

### AC-006.3 One open route for reports, and nothing more

- **Given** the server
- **When** a request arrives at `POST /s/<token>/listen`
- **Then** it is answered before the session check, like the rest of `/s`, and never reads or sets a cookie, with today's `noindex`, `no-referrer` and `no-store` headers and the token masked as `/s/***` in the log.
- **And** a valid report on a working link answers `204` with no body, whether it was counted or ignored.
- **And** `POST` is accepted at this one path only. Every other path under `/s` answers exactly as today (`GET`/`HEAD` served, `403` cross-site, `405` with `Allow: GET, HEAD` otherwise). On `/s/<token>/listen` itself, `GET` and `HEAD` get the same `404` page as a wrong link, and any other method gets `405` with `Allow: POST`.
- **Unhappy paths:**
  - Cross-site request (no `Sec-Fetch-Site: same-origin` and no matching `Origin`): `403`, as for every non-`GET` request in Readcast.
  - Wrong, malformed, stopped or disabled-account token: the same `404` as any wrong link, and nothing is stored.
  - Body over 1 KB: `413`. Not JSON, missing fields, unknown fields, negative or non-numeric figures, or a play id that isn't the expected shape: `400` with one plain line, and nothing is stored.
  - A take that isn't the episode's current recording: `204` and ignored. A report for a play id already tied to a different take: `204` and ignored.

### AC-006.4 Stats stay honest under bad input

- **Given** anyone with the link can send reports
- **When** reports arrive that overstate, repeat or flood
- **Then** the server limits what they can add:
  - a play's first report counts at most 45 seconds of time listened,
  - after that, a play's time listened grows by no more than the real time since its previous counted report plus 5 seconds, and one play adds at most 3 times the recording's length,
  - a play's heard never exceeds the recording's length, nor twice its counted time listened plus 5 seconds (playback is at most `2×`), so one forged report can't mark a long episode finished,
  - a report never lowers a play's figures; a repeated or out-of-order report changes nothing it shouldn't,
  - a play stays tied to the take of its first report,
  - a play's reports count for 6 hours after it began; later ones are ignored,
  - at most 200 new plays per link per local day are counted; more are answered `204` and ignored.
- **And** **Last played** moves only when a report counts a new play or adds time listened or heard. A closing report that adds nothing, or an ignored report, leaves it as it was.
- **And** nothing from a report is ever shown as HTML: figures are numbers, and the dialog renders them as text.

### AC-006.5 Stats live and die with the link

- **Given** a share link with stats
- **When** its owner chooses **Stop sharing** and confirms, deletes the episode, or the account is removed, or `readcast stop-sharing <username>` runs
- **Then** that link's stats are deleted with it, even if the stats file is damaged. **Create link** afterwards starts a new link at zero.
- **And** a report that arrives while or after any of these happens never brings the stats back and never leaves a stats file without its link.
- **And** disabling the account keeps the stats (reports answer `404` while disabled); enabling it brings the link and its stats back.
- **And** re-recording the episode keeps the link's stats; later plays are measured against the new recording.
- **And** stats survive a server restart. A damaged or unreadable stats file is left untouched rather than overwritten: reports for that link are answered `204` and not counted, the link keeps playing, and the dialog shows the load error (AC-006.1) until **Stop sharing** clears it.
- **And** stats are kept on the machine next to the share links, outside the episode folders, so they count towards no member's storage cap. Since they go when the links go, they leave nothing behind for `readcast migrate --undo` to refuse over.
- **And** what is stored per link is only: total plays, total time listened, the number of finished plays, the time of the latest counted report, today's date with today's count of new plays (for the daily cap; earlier days are discarded, so no per-day history is kept), and, for plays still open, the play id, its take, start time, the time of its latest counted report, time listened and heard. No name, IP address, user agent, referrer, cookie or device id is stored.

## Changes to existing behaviour

- Changes AC-001.1: `POST /s/<token>/listen` joins the routes open without a session (see AC-006.3).
- Changes AC-003.1: once an episode is shared, the Share dialog also shows that link's listening stats (see AC-006.1).
- Changes AC-003.2: the listener's page now sends anonymous playback reports, and `POST` is accepted at `/s/<token>/listen` (before, only `GET` and `HEAD` were served under `/s`). The page looks the same (see AC-006.2, AC-006.3).
- Changes AC-003.3: Stop sharing, deleting the episode and removing the account also delete the link's stats; disabling keeps them (see AC-006.5).
- Changes AC-003.5: `readcast stop-sharing <username>` also deletes those links' stats (see AC-006.5).

## Non-functional requirements

- **Privacy:** no names, IP addresses, user agents, referrers, cookies or device ids are stored for stats. The server's existing request log is unchanged (it masks the token). A log test proves report bodies are never logged.
- **No effect on playback:** reports are fire-and-forget and never delay or block audio, seeking or the transcript. On a phone, a closed tab sends its last report where the browser allows; otherwise up to 30 seconds go uncounted.
- **Bounded load:** at most one report per play every ~30 seconds, plus one on pause, end or hide. Bodies are at most 1 KB. Writing stats never holds the episode lock that recordings use, so a busy share page can't slow a recording.
- **No new dependencies.** Tests make no network calls.
- **Visual check:** the Share dialog with stats, with `No plays yet.`, and with the load error and **Try again**, on phone (360 px) and desktop, light and dark. The listener page's existing snapshots stay unchanged.

## Out of scope

- Who listened: names, places, devices, browsers, or telling one listener from another.
- Unique listeners, charts, per-day history, or a list of individual plays.
- Live updating while the Share dialog is open.
- Stats for the signed-in Listen view, the private podcast feed or podcast apps.
- Stats on the machine (`readcast list-users`) or the owner seeing members' stats.
- A notice to listeners on the share page, or a way for them to opt out (the page stays visually unchanged, and nothing personal is kept).
- Telling the owner's own test plays apart from a friend's: opening your own link counts too.
- Exporting or resetting stats without stopping the link, or repairing a damaged stats file.

## Open questions

None.

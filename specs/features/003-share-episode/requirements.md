# 003 Share one episode by link

Status: Draft
Implements: R-009, R-007
Devices: both
Capabilities: sharing, access

## Story

As a signed-in person (owner or member), I want to send a friend a link to one recorded episode, so that they can listen to it, and follow along with the text, without an account and without seeing anything else of mine.

As the friend who gets the link, I want it to open straight into a calm player that works on my phone or laptop, with nothing to sign up for.

## Acceptance criteria

### AC-003.1 Share a recorded episode

- **Given** a signed-in person on the page of one of their own episodes that has a recording
- **When** they choose **Share**, which sits with the episode's other tools (next to Delete) on every tab
- **Then** a **Share** dialog opens. If the episode isn't shared yet, it says: "Anyone with this link can listen and read along. They can't see your other episodes." Below that is one button, **Create link**. Closing the dialog without it shares nothing.
- **When** they choose **Create link**
- **Then** the dialog shows a link of the form `<public address>/s/<token>`.
  - The token is random and URL-safe, with at least 128 bits.
  - The public address is the one set on the machine for public use (`READCAST_PUBLIC_URL`, for example `https://readcast.prateekdwivedi.com`). If none is set, the address in the browser is used. If that address is private (localhost, a LAN or Tailscale address, or plain `http`), the dialog adds: "This link only works on your own network."
- **And** on a touch device whose browser has a share sheet, the main button is **Share…**, which opens it, and **Copy** sits beside it. Elsewhere, including desktop Safari, the only button is **Copy**. Copy falls back to selecting the text, as the feed dialog does.
- **And** opening the dialog again shows the same link and **Stop sharing**. An episode has at most one link: asking for a link when one exists (a second tab, a retry) returns the same link, never a new one.
- **And** an episode with no finished recording has no Share button, and the server refuses to make a link for it with one plain sentence (`409`).
- **And** Share and Stop sharing keep working while a script or recording job runs on the episode.
- **And** making a link counts towards no AI limit and no storage.

### AC-003.2 The listener's page

- **Given** anyone, signed in or not, on any device
- **When** they open a working share link
- **Then** they get a standalone page with no Readcast header, no Account menu and no shelf. It shows:
  - the episode's cover, title, one-line summary and length,
  - the same player as the Listen view: play and pause, back and forward 15 seconds, the scrubber, chapters, speed (`1×`–`2×`) and highlight mode,
  - the read-along transcript with the sentence-and-word highlight and speaker names (tap or click a word to jump there, as in the Listen view),
  - a small "Made with Readcast" line with no link to sign in.
- **And** light and dark follow the device's setting. There is no theme switch on this page.
- **And** if the recording has no word timings yet, the transcript highlights by sentence only. The page never starts timing work on the machine.
- **And** a link pasted into a chat app shows the episode's title and cover as its preview.
- **And** it works by touch on a phone, upright and sideways, and by keyboard and mouse on desktop (`Space` plays and pauses, `←`/`→` skip). Audio streams with `Range` (`206`), so it can seek.
- **And** the page never shows the sources, the source notes, the show notes, the script editor, versions, other episodes, the owner's username, or the private feed link. It has no download button.
- **And** a link reaches exactly one episode: the one that was shared, and only while it is shared. Nothing else is shared by it:
  - no other episode of the same person, whether shared or not, and no episode of anyone else,
  - no list, search, count or title of other episodes, and no episode id at all: not in its addresses, its page or its data. Its own files are reached through the token only (`/s/<token>`, `/s/<token>/audio`, `/s/<token>/cover`, `/s/<token>/transcript`),
  - no way round by changing the path, adding `..` or adding an episode id. Every such attempt gets the same `404` page as a wrong token, and so does `/s` or `/s/` with no token.
  - Only `GET` and `HEAD` are served. Any other method never reaches the episode: a cross-site request gets `403`, as everywhere in Readcast, and any other gets `405`.
- **And** it does not sign the visitor in: every other page and API still answers as for a stranger (the sign-in page or `401`).
- **And** the page and everything under the link are sent with `noindex` (`X-Robots-Tag`), `Referrer-Policy: no-referrer` and `Cache-Control: no-store`. The token never appears in the server log.
- **And** the page keeps the listener's place for that link, and their speed and highlight mode, in storage of its own that the signed-in app never reads or writes. Opening a share link in a browser where someone is signed in changes nothing in their account, their saved places or their settings.

### AC-003.3 Stop sharing

- **Given** an episode that has a share link
- **When** its owner opens **Share** and chooses **Stop sharing**, then confirms
- **Then** the link and everything under it answer `404` from the next request, with a plain page: "This link doesn't work any more. Ask the person who sent it for a new one."
  - A player that is already playing fails at its next request for audio.
- **And** choosing **Create link** again makes a new, different link. The old one never comes back.
- **And** deleting the episode, or removing its account, deletes its link. Disabling the account stops its links (`404`) and enabling it brings them back, the same as its feed.
- **And** a token that is wrong, malformed, missing, or belongs to a disabled account gets the same `404` page. The lookup compares every stored token in constant time, so how long it takes doesn't reveal which case it was.

### AC-003.4 What the listener hears and sees

- **Given** a shared episode
- **When** its owner edits the script without recording again
- **Then** the listener still hears and reads the last recording, with its matching transcript and chapters (the recorded snapshot), not the edits.
  - The title and one-line summary follow the episode's current saved ones, so a rename shows at once, and the cover is drawn again whenever the title changes, however it was changed.
- **When** the owner records again and the recording finishes
- **Then** the same link plays the new recording and its transcript.
- **When** a recording is running, has been stopped, or has failed
- **Then** the link keeps playing the last finished recording, whole and with its own transcript, voices and pace. A new recording replaces the old one only once it has finished, all in one step.

### AC-003.5 Seeing and stopping what is shared

- **Given** a signed-in person with some shared episodes
- **When** they look at their shelf, or open a shared episode
- **Then** the episode shows a small **Shared** label: on the shelf next to its title, and on the episode page next to the Share button. This works on phone and desktop.
- **And** they never see anyone else's links or labels. The owner can't see or stop members' links in the app. The episode list says only whether an episode is shared. The link itself comes only from that episode's own Share request.
- **And** on the machine, `readcast list-users` gains a **Shared** column with each account's number of shared episodes, including those of a disabled account.
- **And** `readcast stop-sharing <username>` deletes every link of that account, the owner included, after the username is typed again. It needs a terminal, as `remove-user` does. With no links it asks nothing, prints "<username> has no shared episodes." and exits `0`. It works with the server running, and the links stop at once.

## Changes to existing behaviour

- Changes AC-001.1: `/s/<token>` and its audio, cover and transcript are open without a session, like the private feed (see AC-003.2). Everything else stays behind sign-in.
- Changes AC-002.1: `readcast list-users` also shows the number of shared episodes, and there is a new `readcast stop-sharing <username>` (see AC-003.5).
- Changes AC-002.7: `readcast migrate --undo` refuses while any account has share links, saying to run `readcast stop-sharing owner` first.

## Non-functional requirements

- A share link opens to a playable page in under 1 second on the local network, the same as an episode page for a signed-in person.
- No new dependencies. The page is plain HTML, CSS and JS, sharing the read-along code with the main app rather than copying it.
- Share links are stored on the machine in `READCAST_AUTH_DIR` (`0600`), next to the accounts. They are kept as they are, not hashed, so that the dialog can show the link again; feed links are kept the same way. The decision log records this exception to the hashing rule in `security-rules.md`.
- A public page is a new way into the machine:
  - every share route is in the route-table test,
  - the isolation tests try every share route with another episode's id, the person's other episodes, other accounts' episodes and path tricks, and prove each gets `404`.
- The share page passes the same automated accessibility check as the other pages, in light and dark mode.

## Out of scope

- Links that expire on their own, passwords on links, or a limit on how many times a link is played.
- Sharing a script, sources or a not-yet-recorded episode, or sharing with a named account inside Readcast.
- Download buttons on the share page. (The audio is streamable, so a determined listener can still save it; the dialog does not claim otherwise.)
- Comments, likes, play counts or any analytics on shared links.
- A list of every shared link in the app, or the owner managing members' links in the app.
- Embeds on other websites, and link previews beyond the title and cover.

## Open questions

Must be empty before approval.

- Show notes on the share page (Q4 in the chat on 2026-12-20). The draft leaves them off.

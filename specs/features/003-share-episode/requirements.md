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
- **When** they choose **Share**
- **Then** a **Share** dialog makes a link of the form `<origin>/s/<token>` and shows it. The token is random, at least 128 bits, and URL-safe.
  - On a phone, the main button is **Share…**, which opens the phone's own share sheet. Where there is no share sheet, and on desktop, the main button is **Copy**. Copy falls back to selecting the text, as the feed dialog does.
  - The dialog says: "Anyone with this link can listen and read along. They can't see your other episodes."
  - Opening the dialog again shows the same link. An episode has at most one link.
- **And** an episode with no recording yet has no Share button. The page says nothing about sharing until there is something to share.
- **And** making the link counts towards nothing: no AI limit and no storage.

### AC-003.2 The listener's page

- **Given** anyone, signed in or not, on any device
- **When** they open a working share link
- **Then** they get a standalone page with no Readcast header, no Account menu and no shelf. It shows:
  - the episode's cover, title and length, and a play button,
  - the read-along transcript with the sentence-and-word highlight, tap or click a sentence to jump there, and chapters,
  - a small "Made with Readcast" line with no link to sign in.
- **And** a link pasted into a chat app shows the episode's title and cover as its preview.
- **And** it works by touch on a phone, upright and sideways, and by keyboard and mouse on desktop (`Space` plays and pauses, `←`/`→` skip). Audio streams with `Range` (`206`), so it can seek.
- **And** the page never shows the sources, the notes, the script editor, versions, other episodes, the owner's username, or the private feed link.
- **And** a link reaches exactly one episode: the one that was shared, and only while it is shared. Nothing else is shared by it:
  - no other episode of the same person, whether shared or not, and no episode of anyone else,
  - no list, search, count or title of other episodes, and no episode ids other than its own,
  - no way round by changing the path, adding `..`, putting another episode's id after the token, or using a token with another route.
  - Every such attempt gets the same `404` page as a wrong token.
- **And** it does not sign the visitor in: every other page and API still answers as for a stranger (the sign-in page or `401`).
- **And** the page tells search engines not to index it, sends no referrer, and does not keep the token in the server log.

### AC-003.3 Stop sharing

- **Given** an episode that has a share link
- **When** its owner opens **Share** and chooses **Stop sharing** (with one confirmation)
- **Then** the link and everything under it answer `404` from the next request, with a plain page: "This link doesn't work any more. Ask the person who sent it for a new one."
  - A player that is already playing fails at its next request for audio.
- **And** choosing **Share** again makes a new, different link. The old one never comes back.
- **And** deleting the episode, or disabling or removing its account, also stops its link at once (`404`). Enabling a disabled account brings its links back, the same as its feed.
- **And** a token that is wrong, malformed or missing gets the same `404` page, in about the same time as a real one.

### AC-003.4 What the listener hears

- **Given** a shared episode
- **When** its owner edits the script without recording again
- **Then** the listener still hears and reads the last recording, with its matching transcript (the recorded snapshot), not the unsaved or unrecorded edits.
- **When** the owner records again
- **Then** the same link plays the new recording and its transcript.
- **When** a recording is running, or the last one failed
- **Then** the link keeps playing the last good recording.

### AC-003.5 Seeing what is shared

- **Given** a signed-in person with some shared episodes
- **When** they look at their shelf, or at a shared episode's page
- **Then** a shared episode shows a small **Shared** label next to its title, on phone and desktop, and on its own page **Share** opens the dialog with the current link and **Stop sharing**.
- **And** they never see anyone else's links or labels. The owner can't see or stop members' links in the app.
- **And** on the machine, `readcast list-users` gains a column with the number of shared episodes per account. `readcast stop-sharing <username>` stops every link that person has, with one confirmation. It works with the server running.

## Changes to existing behaviour

- Changes AC-001.1: `/s/<token>` and its audio, cover and transcript are open without a session, like the private feed (see AC-003.2). Everything else stays behind sign-in.
- Changes AC-002.1: `readcast list-users` also shows the number of shared episodes, and there is a new `readcast stop-sharing <username>` (see AC-003.5).

## Non-functional requirements

- A share link opens to a playable page in under 1 second on the local network, the same as an episode page for a signed-in person.
- No new dependencies. The page is plain HTML, CSS and JS, sharing the read-along code with the main app rather than copying it.
- A public page is a new way into the machine: every share route is in the route-table test, and the isolation tests try every share route with another episode's id, the person's other episodes, other accounts' episodes and path tricks, and prove each gets `404`.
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

- Q1, Q2 and Q3 in the chat on 2026-12-20 (link expiry, whether members can share, and whether the listener reads along).

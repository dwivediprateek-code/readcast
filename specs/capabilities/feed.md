# Feed

Covers: Per-account private podcast RSS feeds, secret-scoped media delivery, and feed link rotation
Last changed by: 002-multi-user

How this part of the product behaves today. Read this, not old feature folders, to learn current behaviour. Feature folders keep the history; this file keeps the present.

## Rules

### Private podcast feed and link rotation

Each signed-in person (owner or member) opens **Podcast feed** from the **Account** menu to view their own private feed URL (`<origin>/feed/<secret>/podcast.xml`), which lists only their own episodes, with a **Copy** button (tap and click, falling back to selecting the text when clipboard access is unavailable) and a note that anyone with the link can listen. The feed XML and its secret-scoped episode links (`/feed/<secret>/episodes/<id>/{audio,cover,chapters.json}`) answer `GET` and `HEAD` without a session cookie (including `Range` `206` audio streaming) with `Cache-Control: private`, while `<channel><link>` remains `<origin>/` without the secret. **Reset link** (with confirmation) rotates only the caller's secret so all previous feed and episode links for that account immediately answer `404`; the owner's 001 feed secret is preserved across the 002 upgrade. A disabled or removed member's feed link, `/podcast.xml`, any wrong or missing secret, or an episode link pairing one person's feed secret with another person's episode all answer `404` (`Cache-Control: no-store`). The secret stays unchanged when a password is changed.

From: AC-001.5, AC-002.4

## Not in this area

- Sign-in, session management, and password changes: see [access.md](access.md).
- Episode share links and the public listener page: see [sharing.md](sharing.md).

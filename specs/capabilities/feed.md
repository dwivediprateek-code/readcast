# Feed

Covers: Private podcast RSS feed, secret-scoped media delivery, and feed link rotation
Last changed by: 001-user-login

How this part of the product behaves today. Read this, not old feature folders, to learn current behaviour. Feature folders keep the history; this file keeps the present.

## Rules

### Private podcast feed and link rotation

Signed-in owners open **Podcast feed** from the **Account** menu to view the full private feed URL (`<origin>/feed/<secret>/podcast.xml`) with a **Copy** button (tap and click, falling back to selecting the text when clipboard access is unavailable) and a note that anyone with the link can listen. The feed XML and its secret-scoped episode links (`/feed/<secret>/episodes/<id>/{audio,cover,chapters.json}`) answer `GET` and `HEAD` without a session cookie (including `Range` `206` audio streaming) with `Cache-Control: private`, while `<channel><link>` remains `<origin>/` without the secret. **Reset link** (with confirmation) generates a new secret so all previous feed and episode links immediately answer `404`; `/podcast.xml` and any wrong or missing secret also answer `404` (`Cache-Control: no-store`). The secret is created when the password is first set and stays unchanged when the password is changed.

From: AC-001.5

## Not in this area

- Sign-in, session management, and password changes: see [access.md](access.md).

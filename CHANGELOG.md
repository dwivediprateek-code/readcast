# Changelog

## Unreleased

### 001 Owner sign-in and private feed

- **Owner sign-in**: Readcast now asks for your password before showing episodes, scripts, or settings on any address (public hostname, Tailscale, LAN, or localhost). Sessions stay signed in for 30 days from your last visit, and repeated wrong guesses are temporarily rate-limited.
- **Account menu and sign-out**: Added an **Account** menu in the header on phone and desktop to sign out cleanly (stopping playback and clearing media metadata) or manage your feed link. Unsaved script edits are preserved if your session expires mid-edit and saved once you sign back in.
- **Private podcast feed**: Moved the RSS feed from `/podcast.xml` to a private, resettable link (`/feed/<secret>/podcast.xml`) available under **Account → Podcast feed**, with a **Copy** button and **Reset link** action.
- **Password management**: Added `readcast set-password` on the host machine to set or change the owner password and sign out all active devices at once.

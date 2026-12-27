# Changelog

## Unreleased

### Restoring while the episode is working (BUG-019)

- **Restore waits**: while an episode is being written or recorded, restoring an earlier script now says so and changes nothing. Restore it when the job finishes.

### Restoring an earlier script (BUG-018)

- **The voices come back with the script**: restoring a one-voice or two-voice script now shows that number of voices, and your next edit keeps it. Episodes this already went wrong on fix themselves when you edit them.

### 007 Safe script saves

- **No silent overwrites**: If you edit a script on your phone and the same script is open in another tab or on your desktop, a save from the older copy is stopped. Your text stays on screen and you choose: **Load the latest** takes the other version, or **Keep mine** saves yours and moves the other one to **Earlier scripts**.
- **Nothing else changes**: A refused save leaves the saved script, recordings and earlier scripts exactly as they were.
- **Your own saves never clash**: Fast typing, title and music changes, and source ticks on one page don't trigger the notice.

### Overnight fixes (2026-12-24)

- **Scripts from Windows keep every line**: a script saved by Notepad or Word no longer loses its first line or swaps the hosts, and accented letters in older text files read correctly.
- **Stop means stop**: stopping a long word-for-word recording now takes about a second, not minutes.
- **One tap, one job**: a double tap on Record, Write the script or Rewrite no longer shows "already working".
- **Clearer errors**: a damaged PDF and an empty file say what is wrong; a missing episode says it may have been deleted.
- **Two devices**: a tab you come back to picks up edits made on your other device before you type (a full fix is feature 007).
- **Phone layout**: the −15 and +15 buttons stay together, and long source titles keep the full width.

### 006 Listening stats

- **See if your link landed**: **Share** on a shared episode now shows how many times it was played, the total time listened, how many plays reached the end, and when it was last played. A new link says "No plays yet."
- **Nothing changes for listeners**: The listener's page looks and plays the same. Stats are anonymous (no names, devices or IP addresses), and they're deleted when you stop sharing.

### 005 Focus topics

- **Suggest topics**: On the Sources screen, **Suggest topics** reads a skim of your sources and shows the topics they cover, plus a few angles the episode could take. Nothing runs until you press it, so writing without it is exactly as before.
- **More or Leave out with a tap**: Tap a topic chip (or use Tab and Enter) to ask for more of it or leave it out. Left-out topics are kept out of the notes, so the script can't mention them. Choices are saved and show on your other devices.
- **Angles into Focus**: Tap a suggested angle to add it to your Focus text, then edit it as you like.

### 004 Shorter passwords

- **8-character minimum password**: New passwords set with `readcast set-password`, `readcast add-user`, or **Account → Change password** can now be 8 to 1,024 characters (down from 12). Existing 12+ character passwords and sign-in rate limiting are unchanged.

### Polish v1.1

- **Steadier sign-in**: An error no longer moves the card, and sign-in and Change password show failures with the same `!` badge.
- **Easier to tap on a phone**: The speed button (`1×`), skip buttons, chapter rows, voice **Change** buttons and the "more" rows are all 44 px.
- **Calmer labels and numbers**: **Shared** is quiet text instead of a button-looking pill, and clocks, chapter times and counts use tabular figures.

### 003 Share one episode by link

- **Share links for recorded episodes**: Signed-in users can create a private link (`/s/<token>`) from any recorded episode's **Share** button, copy or share it from their phone's share sheet, see **Shared** labels on their shelf and episode pages, and revoke access anytime with **Stop sharing**.
- **Standalone listener page**: Anyone with the link opens a calm, read-only player with the episode's cover, summary, chapters, and synchronized read-along transcript — no sign-in, account chrome, or access to other episodes.
- **Seamless re-recording**: New recordings are staged and published in one step, so active share links keep playing the last finished recording while a new one renders and switch cleanly once it finishes.
- **Machine controls**: Added a **Shared** column to `readcast list-users` and `readcast stop-sharing <username>` to revoke an account's share links from the terminal.

### 002 Accounts for a few people

- **Member accounts and private libraries**: The owner can create, disable, remove, and set usage limits for member accounts from the machine (`readcast add-user`, `list-users`, `disable-user`, `enable-user`, `remove-user`, `set-limits`). Each person signs in with a username and password, sees only their own episodes, jobs, and private podcast feed, and gets clean error messages without raw tool or system details.
- **Usage limits for members**: Members have configurable daily limits on AI scripts (default 5) and section rewrites (default 20), one heavy job at a time, and a 2 GB storage cap, shown in the **Account** menu. The owner has no limits.
- **In-app password changes and shared-device cleanup**: Anyone signed in can change their own password from **Account → Change password** (signing out their other devices), and signing out clears only that person's saved playback positions and held drafts on shared browsers.
- **Automatic upgrade**: Existing single-owner episodes, password, sessions, and feed link move to the `owner` account automatically on first start, with `readcast migrate --undo` available to roll back.

### 001 Owner sign-in and private feed

- **Owner sign-in**: Readcast now asks for your password before showing episodes, scripts, or settings on any address (public hostname, Tailscale, LAN, or localhost). Sessions stay signed in for 30 days from your last visit, and repeated wrong guesses are temporarily rate-limited.
- **Account menu and sign-out**: Added an **Account** menu in the header on phone and desktop to sign out cleanly (stopping playback and clearing media metadata) or manage your feed link. Unsaved script edits are preserved if your session expires mid-edit and saved once you sign back in.
- **Private podcast feed**: Moved the RSS feed from `/podcast.xml` to a private, resettable link (`/feed/<secret>/podcast.xml`) available under **Account → Podcast feed**, with a **Copy** button and **Reset link** action.
- **Password management**: Added `readcast set-password` on the host machine to set or change the owner password and sign out all active devices at once.

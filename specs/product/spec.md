# Product spec: Readcast

Status: Frozen
Version: v1.1
Frozen on: 2026-12-19 (R-009 added 2026-12-20; R-007 password minimum changed by 004 on 2026-12-20; R-002 focus topics added by 005 on 2026-12-20; R-009 listening stats added by 006 on 2026-12-21)

## One-page summary

Readcast is a locally hosted web application (`https://readcast.prateekdwivedi.com` / `http://127.0.0.1:8020`) that turns documents, web pages, YouTube videos, and finished scripts into solo or two-host spoken podcast episodes. Scripts are drafted via OpenCode Go or Grok CLI (or imported verbatim with no LLM call), synthesized locally with Kokoro-82M, published with deterministic cover art, ID3 chapters, and a private RSS feed link, and played with synchronized sentence-and-word read-along highlighting on desktop and mobile.

## Requirements

### R-001 Multi-source ingestion
- **Requirement:** Users can create an episode or add sources from PDF (with Tesseract OCR fallback), `.docx`, `.epub`, `.md`, `.txt`, pasted text, public HTTP/HTTPS web pages, and YouTube links (captions or local `faster-whisper` transcription up to 1 hour).
- **Why:** Users read across many formats and want one dropbox for all of them.
- **Rules and limits:** Max 40 MB upload; max 72,000 characters stored per source; private/loopback/local URLs blocked; YouTube local transcription refuses videos over 1 hour.
- **Edge cases:** Unreadable/scanned PDFs without Tesseract return a clear error; sources can be unticked without deleting.

### R-002 Grounded script generation and formats
- **Requirement:** Users can generate a script in four formats (`brief`, `deep`, `discussion`, `debate`) with configurable target length and optional focus instructions, strictly grounded in extracted source note cards.
- **Why:** Prevents hallucinated facts and preserves source confidence labels (`CONFIRMED`, `ANNOUNCED`, `CLAIM`, `FORECAST`, `UNCONFIRMED`).
- **Rules and limits:** Uses OpenCode Go (`opencode-go/*`) or Grok CLI (`grok-4.7`, `grok-4.6`, `grok-4.5`); Ollama is not used.
- **Edge cases:** `debate` requires sources recording a disagreement; jobs can be stopped cleanly without overwriting existing scripts or audio.
- **Change (005-focus-topics):** On request (**Suggest topics**), one model call lists the topics the included sources cover and a few angles. Each topic can be set to More or Leave out; left-out topics are kept out of the notes, so the script can't say them. Without a request, writing is unchanged. Detail in `specs/features/005-focus-topics/requirements.md`.

### R-003 Verbatim script import
- **Requirement:** Pasted or dropped podcast scripts (`Name: text`, timestamps, `<Person1>` tags, JSON) are auto-detected, kept word for word without calling an LLM, and opened directly in the Script view.
- **Why:** Allows recording externally written scripts immediately with Kokoro voices.
- **Rules and limits:** First two speakers map to host and guest voices; additional speakers share the second voice; stage directions in brackets are stripped before speech.
- **Edge cases:** Any non-script source can also be read word for word on demand.

### R-004 Live script editing and version history
- **Requirement:** Users can edit turns in place with auto-save, switch speakers, split/reorder/add/delete turns (with undo), rewrite a single section from notes, and restore any archived script version.
- **Why:** Enables fast iteration without regenerating an entire episode.
- **Rules and limits:** Recording keeps a snapshot (`recorded.json`) so Listen stays in sync with audio even if the script is later edited.
- **Edge cases:** Editing is blocked with `409 Conflict` while a generation or render job is running.
- **Change (007-safe-script-saves, Approved):** A save made from an old copy of the script (another device saved since) is refused with `409`; the page says so and offers **Load the latest** or **Keep mine** (the other copy goes to Earlier scripts). Saves that name no version behave as before. Detail in `specs/features/007-safe-script-saves/requirements.md`.

### R-005 Local speech synthesis, caching, and publishing
- **Requirement:** Users can preview and choose from 28 graded Kokoro-82M English voices, adjust speaking pace (`0.8×–1.3×`), toggle optional music cues, and render an MP3 with deterministic `1400×1400` cover art, ID3 chapter marks, `/chapters.json`, and an RSS feed (private link since R-007).
- **Why:** Zero per-episode speech cost and compatibility with standard podcast players.
- **Rules and limits:** Spoken turns are cached by text, voice, and pace; RSS feed respects `X-Forwarded-Proto: https` when served behind a reverse proxy/tunnel.
- **Edge cases:** Interrupted jobs recover cleanly as stopped on server restart.
- **Change (001-user-login):** The feed moves to a private link, `/feed/<secret>/podcast.xml`, whose audio, cover and chapter links carry the same secret; `/podcast.xml` is retired (see R-007).

### R-006 Synchronized read-along playback
- **Requirement:** The Listen view highlights the active sentence, slides an underline beneath the active word using exact Kokoro durations (`words.json`, with Whisper fallback for legacy recordings), supports three highlight modes (`Sentence and word`, `Sentence only`, `Word only`) remembered per device, supports tap-to-seek, smart auto-scroll, persistent bottom playback bar, `1×–2×` playback speed, and keyboard shortcuts (`Space`, `←`/`→`).
- **Why:** Makes long spoken episodes effortless to follow on both phone and desktop.
- **Rules and limits:** Works by touch at phone size and by keyboard/mouse at desktop size.
- **Edge cases:** Scrolling away pauses auto-scroll until the user returns or presses "Back to what is playing".

### R-007 Sign-in and private feeds
- **Requirement:** Every page and API needs a signed-in account, on every address (public hostname, Tailscale, LAN, localhost). Each account's podcast feed works only through its own private, resettable link.
- **Why:** The app is reachable at `readcast.prateekdwivedi.com`; without sign-in anyone could read episodes, spend LLM quota or delete work.
- **Rules and limits:** Username and password; passwords of 8–1,024 characters, set on the machine with `readcast set-password [username]` or changed in the app; sessions last 30 days from last visit; 5 wrong tries per address in 15 minutes.
- **Edge cases:** No accounts means nobody can sign in; a password change signs out that person's other devices. Detail in `specs/features/001-user-login/requirements.md` and `specs/features/002-multi-user/requirements.md`; design in `docs/adr/0001-owner-sign-in-model.md` and `docs/adr/0002-accounts-and-per-account-layout.md`.
- **Change (004-shorter-passwords):** The shortest new password is 8 characters instead of 12; existing passwords keep working. No common-password blocklist. Detail in `specs/features/004-shorter-passwords/requirements.md`.

### R-008 Accounts for a few invited people
- **Requirement:** The owner creates, resets, disables and removes member accounts on the machine. Each person sees and changes only their own episodes, jobs and feed; the owner can't see members' episodes in the app either. Existing episodes belong to the owner.
- **Why:** The owner wants to let a few people use Readcast without exposing their own episodes or data.
- **Rules and limits:** No sign-up and no admin screen. Members get 5 AI scripts and 20 section rewrites a day, 1 heavy job at a time and 2 GB of episodes (changeable per member on the machine); the owner has no limits. Another person's episode answers `404`.
- **Edge cases:** Disabling or removing a member signs them out and kills their feed at once; the owner account can't be removed. Detail in `specs/features/002-multi-user/requirements.md`; design in `docs/adr/0002-accounts-and-per-account-layout.md`.

### R-009 Share one episode by link
- **Requirement:** Anyone signed in can share one of their own recorded episodes by a private link. Whoever has the link can listen and read along without an account, and sees nothing else.
- **Why:** The owner and members want to send a single episode to a friend without giving them an account.
- **Rules and limits:** One link per episode, at least 128 random bits, working until its owner chooses Stop sharing. A link reaches only its own episode and only its last recording. Owner and members can both share; on the machine the owner sees counts per account and can stop all of one person's links.
- **Edge cases:** Deleting the episode or disabling or removing the account stops its link at once. Detail in `specs/features/003-share-episode/requirements.md`.
- **Change (006-listen-stats):** The Share dialog shows anonymous stats for the episode's link: plays (visits that listened 10 seconds or more, or to all of a shorter episode), total time listened, finished plays and when it was last played. The listener's page looks the same and reports playback progress to `POST /s/<token>/listen`. Stats are kept next to the share links (outside episode folders and storage caps) and deleted with the link. Detail in `specs/features/006-listen-stats/requirements.md`.

## Privacy and data

- Episode data (sources, notes, scripts, audio, covers, word timings) is stored locally under `episodes/` (excluded from git), separated by account.
- Playback positions, theme, and highlight mode are stored in browser `localStorage`.
- Deleting an episode removes its entire folder from disk.
- Accounts behind username and password (R-007, R-008). Password hashes, session hashes and feed secrets stay on the machine, outside git. Members' episodes are private from other people in the app, but whoever runs the machine can read them on disk; members are told so. An episode someone chooses to share (R-009) can be heard and read by anyone with its link, until they stop sharing it. Plays of a shared link are counted anonymously (plays, time listened, how much was heard, when); no names, IP addresses, cookies or device ids are stored for this, and the counts are deleted when the link stops.

## Non-functional requirements

- `bash scripts/check.sh --fast` completes in under 10 seconds.
- All unit tests pass (`bash scripts/check.sh`) with zero network calls.
- Audio streaming supports HTTP `Range` requests (`206 Partial Content`).
- Zero frontend build step (plain HTML, CSS, JS in `src/pdf_podcast/static/`).

## Success metrics

- Reliable daily personal listening on phone and desktop with zero-friction drop-to-audio workflow.
- Safe, tested feature iteration via SDD branches (`feat/NNN-slug`) without regressions to existing episodes or live service.

## Out of scope for v1

- Self sign-up, email invitations, an in-app admin screen, and sharing episodes with another account inside Readcast (sharing one episode by a public link is R-009).
- Cloud storage or distributed workers.
- Non-English Kokoro voice pipelines.

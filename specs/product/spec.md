# Product spec: Readcast

Status: Frozen
Version: v1
Frozen on: 2026-12-19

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

### R-007 Owner sign-in and private feed
- **Requirement:** Every page and API needs the owner's password, on every address (public hostname, Tailscale, LAN, localhost). The podcast feed works only through a private, resettable link.
- **Why:** The app is reachable at `readcast.prateekdwivedi.com`; without sign-in anyone could read episodes, spend LLM quota or delete work.
- **Rules and limits:** One owner account; password set with `readcast set-password` on the machine; sessions last 30 days from last visit; 5 wrong tries per address in 15 minutes.
- **Edge cases:** No password set means nobody can sign in; changing the password signs out every device. Detail in `specs/features/001-user-login/requirements.md`; design in `docs/adr/0001-owner-sign-in-model.md`.

## Privacy and data

- Episode data (sources, notes, scripts, audio, covers, word timings) is stored locally under `episodes/` (excluded from git).
- Playback positions, theme, and highlight mode are stored in browser `localStorage`.
- Deleting an episode removes its entire folder from disk.
- Single owner account behind a password (R-007). The password hash, session hashes and feed secret stay on the machine, outside git. Multi-user accounts and per-user data isolation are planned in `002-multi-user`.

## Non-functional requirements

- `bash scripts/check.sh --fast` completes in under 10 seconds.
- All unit tests pass (`bash scripts/check.sh`) with zero network calls.
- Audio streaming supports HTTP `Range` requests (`206 Partial Content`).
- Zero frontend build step (plain HTML, CSS, JS in `src/pdf_podcast/static/`).

## Success metrics

- Reliable daily personal listening on phone and desktop with zero-friction drop-to-audio workflow.
- Safe, tested feature iteration via SDD branches (`feat/NNN-slug`) without regressions to existing episodes or live service.

## Out of scope for v1

- More than one account, invitations and per-user episode isolation (planned in `002-multi-user`; owner sign-in arrives in `001-user-login`).
- Cloud storage or distributed workers.
- Non-English Kokoro voice pipelines.

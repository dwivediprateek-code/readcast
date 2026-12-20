<div align="center">

# Readcast

**Turn PDFs, articles, YouTube videos, books, and scripts into local solo or two-host podcasts — with synchronized read-along transcripts.**

![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-0b5d4b?style=flat-square)
![TTS Kokoro-82M](https://img.shields.io/badge/TTS-Kokoro--82M%20(Local)-0b5d4b?style=flat-square)
![Frontend Zero-Build](https://img.shields.io/badge/frontend-HTML%20%2F%20CSS%20%2F%20JS-4a5568?style=flat-square)
![Podcast RSS](https://img.shields.io/badge/output-MP3%20%2B%20ID3%20Chapters%20%2B%20RSS-4a5568?style=flat-square)

<br />

<img src="docs/images/listen-desktop.png" alt="Readcast Listen view showing auto-generated cover art, two-lane turn scrubber, chapters, and live sentence and word read-along highlighting" width="100%" />

</div>

---

Readcast is a local-first web application that turns your reading list into spoken episodes. Scripts are drafted by a model you already have (**OpenCode Go** or **Grok CLI**) — or imported word for word from your own script with no LLM call at all — and spoken entirely on your machine with **Kokoro-82M**. There is no per-episode speech fee, no cloud audio upload, and no frontend build step.

## Contents

- [Highlights](#highlights)
- [Product Tour](#product-tour)
- [Quick Start](#quick-start)
- [Signing in](#signing-in)
- [Accounts](#accounts)
- [Podcast feed](#podcast-feed)
- [How It Works](#how-it-works)
- [CLI & API Reference](#cli--api-reference)
- [Project Structure](#project-structure)
- [Development & Tests](#development--tests)
- [Credits](#credits)

---

## Highlights

| Area | What Readcast Does |
| :--- | :--- |
| **Multi-Source Ingestion** | Accepts **PDF** (with automatic Tesseract OCR for scanned pages), **Word (`.docx`)**, **EPUB**, **Markdown**, **plain text**, **pasted text**, **public web pages** (`trafilatura`), and **YouTube links** (English/translated captions via `yt-dlp`, or local `faster-whisper` transcription up to 1 hour). Drag and drop multiple files anywhere. |
| **Four Episode Formats** | **Brief** (one voice, essentials only), **Deep dive** (connects sources, two voices for multi-source), **Discussion** (two hosts talking through the material together without taking sides), and **Debate** (two hosts arguing a disagreement recorded in the sources). |
| **Bring Your Own Script** | Paste or drop a finished script (`Name: text`, standalone names, timestamps, `<Person1>` tags, or JSON) in text, Markdown, Word, or PDF — Readcast recognizes it automatically, skips the LLM, and opens straight at **Script**, ready to record. Any source also offers **Read word for word**. |
| **Grounded Generation** | Two-stage pipeline: extracts structured **note cards** (`claims`, `does_not_say`, `disagreement`) first, preserving source status labels (`CONFIRMED`, `ANNOUNCED`, `CLAIM`, `FORECAST`, `UNCONFIRMED`). Scripts may only draw from those notes. |
| **In-Place Script Studio** | Edit lines live with auto-save, switch speakers, split at the cursor, reorder, start new sections, delete with undo, rewrite a single section from notes, and restore any **Earlier script** version. Turn-level audio caching makes re-recording after edits take seconds. |
| **Synchronized Read-Along** | Highlights the spoken sentence while dimming surrounding text, with a subtle sliding underline beneath the active word. Switch between **Sentence and word**, **Sentence only**, and **Word only** (remembered per device). Tap any word to seek; auto-scroll pauses when you scroll away. |
| **Local Voices & Publishing** | **28 Kokoro-82M English voices** (American & British) with instant voice preview, adjustable speaking pace (`0.8×–1.3×`), optional music cues, deterministic `1400×1400` cover art, embedded ID3 chapter marks, and a private RSS feed behind a secret link. |

---

## Product Tour

### 1. The Shelf — Drop Anything, Listen Anywhere

One unified input box accepts links, pasted text, and multi-file drag-and-drop. Each episode shows its auto-generated cover art and a proportional **turn strip** — the host in green on the upper lane and the second host in pink below — serving as listening progress, scrubber, and visual signature.

<img src="docs/images/shelf-desktop.png" alt="Readcast Shelf view with unified input box and episode list" width="100%" />

### 2. Sources — Combine Inputs & Choose a Format

Add or untick sources without deleting them, pick a format (`Brief`, `Deep dive`, `Discussion`, `Debate`), set target length and optional focus instructions, press **Suggest topics** to see what your sources cover and tap the ones to dig into (**More**) or leave out, or click **Record it straight away** to go from sources to finished MP3 in one press.

<img src="docs/images/sources-desktop.png" alt="Readcast Sources view with multiple sources, format selector, length slider, and focus notes" width="100%" />

### 3. Script — Edit Live, Preview Voices, Re-Record Fast

Every spoken turn is editable in place with auto-save. Preview any of the 28 Kokoro voices before recording, rewrite a single section without touching the rest, or roll back to an earlier draft. Because each spoken turn is cached by its text, voice, and pace, small edits re-render in seconds.

<img src="docs/images/script-desktop.png" alt="Readcast Script editor with section navigation, live editable turns, voice previews, and version history" width="100%" />

### 4. Listen on Desktop & Mobile — Read Along at Your Pace

Exact word timings come directly from Kokoro's internal phoneme durations (`words.json`), with a local Whisper fallback for older recordings. Playback continues in the persistent bottom bar as you browse, supports `1×–2×` playback speed, remembers your last position per browser, and includes keyboard shortcuts (`Space` to play/pause, `←` / `→` to skip 15 seconds).

<p align="center">
  <img src="docs/images/listen-mobile.png" alt="Readcast mobile Listen view with live sentence highlight, sliding word underline, and persistent bottom player" width="320" />
</p>

---

## Quick Start

### Prerequisites

- **Python 3.11+** and [**`uv`**](https://docs.astral.sh/uv/)
- **`ffmpeg`** — encodes the final MP3
- **`pdftotext`** (`poppler-utils`) — extracts text from PDFs
- **`espeak-ng`** — fallback phonemizer for words outside Kokoro's lexicon (Readcast also checks `~/.local/bin/espeak-ng` if not installed system-wide)

**Optional (for extra source types & LLM drafting):**

- **`tesseract`** + **`pdftoppm`** — OCR fallback for scanned PDFs with little or no text layer
- **OpenCode CLI** (`opencode auth login`) or **Grok CLI** (`grok`) — used to draft scripts from sources *(not required if you only import finished scripts)*

On Debian/Ubuntu:

```bash
sudo apt install ffmpeg poppler-utils espeak-ng tesseract-ocr
```

### Install & Run

```bash
git clone https://github.com/dwivediprateek-code/readcast.git
cd readcast
uv sync
uv run readcast
```

Set a password once (see [Signing in](#signing-in)), then open **http://127.0.0.1:8020**.

> **First recording note:** On your first audio render, Kokoro automatically downloads its model weights (~300 MB) into your local Hugging Face cache. Subsequent recordings run completely offline.

### Serving on Tailscale / LAN

To listen from your phone or another device on your tailnet, bind to your Tailscale IP:

```bash
uv run readcast serve --host <your-tailscale-ip> --port 8020
```

### Running as a `systemd` User Service (Linux)

To keep Readcast running in the background across reboots, create `~/.config/systemd/user/readcast.service`:

```ini
[Unit]
Description=Readcast, the local podcast maker
StartLimitIntervalSec=0

[Service]
WorkingDirectory=%h/Code/readcast
Environment=PATH=%h/Code/readcast/.venv/bin:%h/.local/bin:%h/.grok/bin:%h/.opencode/bin:/usr/local/bin:/usr/bin:/bin
Environment=PYTHONUNBUFFERED=1
ExecStart=%h/Code/readcast/.venv/bin/readcast serve --host <your-tailscale-ip> --port 8020
Restart=always
RestartSec=5

[Install]
WantedBy=default.target
```

Then enable and manage it with:

```bash
systemctl --user daemon-reload
systemctl --user enable --now readcast
systemctl --user restart readcast   # after updating code
journalctl --user -u readcast -f    # stream logs
```

---

## Signing in

Readcast asks for a username and password before it shows or changes anything, on every address: the public hostname, Tailscale, your LAN and `127.0.0.1` alike. The first person is the **owner**, whose username is `owner`. See [Accounts](#accounts) for adding other people.

**Set or change the owner's password** on the Readcast machine, in a terminal:

```bash
uv run readcast set-password
```

Type it twice (8 to 1,024 characters, hidden while typing). The command refuses a too-short, too-long or mismatched entry and changes nothing. Changing a password signs out every device of that person at once, without restarting the server. Until the owner has a password, the sign-in page says so and nobody can sign in.

- **Changing your own password in the app:** **Account → Change password** asks for the current one and the new one twice. This device stays signed in and your other devices are signed out.
- **Staying signed in:** a device stays signed in until 30 days pass without a visit.
- **Signing out:** use **Account → Sign out** in the header. It ends the session on the server, stops playback and clears that person's saved playback places from the browser.
- **Forgotten password:** run `readcast set-password` (or `readcast set-password <username>` for someone else) on the machine. There is no reset from the browser.
- **Guessing:** 5 wrong tries from one address in 15 minutes locks that address for 15 minutes. A wrong current password in Change password counts too.
- **Where it is kept:** `~/.config/readcast/` (or `$XDG_CONFIG_HOME/readcast`, or the folder in `READCAST_AUTH_DIR`), outside the repository, owner-only. It holds the accounts (password hashes, feed secrets, limits), the signed-in sessions and the daily usage. Keep this folder when you roll back or reinstall, so your podcast apps keep working.

If Readcast sits behind a tunnel (for example Cloudflare), the tunnel must connect from the Readcast machine itself or from the address Readcast listens on. Only those connections may tell Readcast the visitor's real address and whether they used HTTPS.

## Accounts

Readcast can hold a few accounts. Each person has their own episodes, their own private podcast feed and their own sign-in, and can't see anyone else's. You create them on the Readcast machine; there is no sign-up page.

| Command | What it does |
| :--- | :--- |
| `readcast add-user <username>` | Make an account (asks for a password twice). Usernames are 2 to 32 characters: a to z, 0 to 9, `-` and `_`. |
| `readcast list-users` | Each account, its role, whether it is active, its episodes and disk use. |
| `readcast set-password [username]` | Set a password (the owner's with no name). Signs that person out everywhere. |
| `readcast disable-user <username>` / `enable-user <username>` | Block a person's sign-in and end their sessions, or let them back in. Their episodes stay. |
| `readcast remove-user <username>` | Delete the account and **all its episodes**, after you type the name to confirm. It can't be undone. |
| `readcast set-limits <username> [--scripts-per-day N] [--rewrites-per-day N] [--storage-gb N]` | Change a member's limits. Anything not named stays. |

The commands work while Readcast runs, and a new account can sign in at once.

**What members can and can't do.** A member makes and listens to episodes like the owner, and changes their own password. They can't see or open anyone else's episodes (the owner's included), and they don't see raw error text from tools or the model: they see a short sentence, and the detail goes to the server log. Their **Account** menu says that their episodes are private from other Readcast users and that the person who runs the machine can read its files, because that is true.

**Limits.** The owner has none. A member gets, by default, 5 AI scripts and 20 section rewrites a day (a topic suggestion counts as one rewrite; counted from the machine's local midnight), one heavy job at a time (a script, a rewrite or a topic suggestion, a recording, or a local YouTube transcription), and 2 GB of episodes (1 GB is 1,000,000,000 bytes, every file counted). At a limit, nothing starts and a plain sentence says which limit and when it frees up. Editing, renaming, restoring versions, importing a script, playing and deleting always work, even over the storage limit. The Account menu shows what is left today.

**Upgrading from one password.** The first start of this version moves your existing episodes into the owner's folder (`episodes/acct-<id>/`) and your password into the owner account (username `owner`). Your password, sessions and feed link stay the same, and a copy of the old files is kept in `backup-001-<time>/` next to them. If the machine loses power mid-way, the next start finishes the move; if a move fails, everything is put back and Readcast says why. The first start on a fresh install does nothing until you run `readcast set-password`.

**Going back to one password.** Stop Readcast, then run `readcast migrate --undo`. It puts the episodes back in `episodes/` and the old password and feed files back. It refuses while Readcast runs or while anyone but the owner has an account, so remove or ask them first: removing an account deletes its episodes. Then start the earlier version.

## Podcast feed

Podcast apps can't sign in, so each account's feed lives at a private link instead of a fixed address. Open **Account → Podcast feed** to see it:

```text
https://<your address>/feed/<secret>/podcast.xml
```

Copy it into your podcast app. Anyone with the link can listen, so treat it like a password. **Reset link** (with a confirmation) makes a new secret: the old link and every old episode link in it stop working, and you add the new link to your podcast apps once. The secret is created when you first set a password and stays the same when you change the password. The old `/podcast.xml` address no longer exists.

## Sharing an episode

On any episode with a recording, **Share** (next to Delete) opens a dialog. **Create link** makes a link of the form `https://<your address>/s/<token>`. Anyone who opens it gets a calm standalone player: the cover, title and summary, play and pause, ±15 seconds, speed, chapters and the read-along transcript, in the device's light or dark setting. They need no account and see nothing else of yours: no other episodes, sources, show notes, username or feed. There is no download button, though the audio streams, so a determined listener can still save it.

- **One link per episode.** Asking again shows the same link. **Stop sharing** (with a confirm) ends it at once; **Create link** afterwards makes a different one.
- **What they hear.** The last finished recording, with its own transcript, voices and pace. Editing the script doesn't change it; the title and one-line summary follow your saved ones. A new recording replaces the old one only when it has finished, all in one step, and a listener who is mid-play switches to it without reloading.
- **The address in the link** comes from `READCAST_PUBLIC_URL` when it is set (for example `https://readcast.example.com`), else from the address in your browser. If that is `localhost`, a LAN or Tailscale address or plain `http`, the dialog adds "This link only works on your own network." Set it in the service's environment (see `.env.example`); an invalid value is ignored with a warning at start-up.
- **On the machine.** `readcast list-users` shows how many episodes each account has shared. `readcast stop-sharing <username>` ends every link of that account (it asks you to type the name again), and works while Readcast runs. `readcast migrate --undo` refuses while any link exists.
- Link tokens are kept as they are in `shares.json` next to the accounts (`0600`), like feed links, so the dialog can show them again. Disabling an account stops its links and enabling it brings them back; removing an account or deleting an episode deletes the link.

## Rolling back

To go back to the version with one password and no accounts (the sign-in version before accounts):

1. Stop Readcast (for example `systemctl --user stop readcast`). The tunnel can stay up, because that version has sign-in.
2. Run `readcast migrate --undo`. It refuses if anyone but the owner has an account (see [Accounts](#accounts)).
3. Check out the earlier commit and start Readcast.

To go back further, to the version with **no sign-in at all**, stop the public tunnel first (for example `systemctl --user stop cloudflared-readcast`), then check out that commit. Keep `~/.config/readcast/` for a temporary rollback, so rolling forward keeps the same password and feed link.

---

## How It Works

```mermaid
flowchart LR
    A["Sources<br/>PDF / DOCX / EPUB / Web / YouTube / Text"] --> B["Ingest & Extract<br/>pdftotext · OCR · trafilatura · yt-dlp · Whisper"]
    B --> C{"Finished<br/>Script?"}
    C -- Yes --> E["Editable Script<br/>script.json + version history"]
    C -- No --> D["Grounded Note Cards<br/>cards.json (claims & status)"]
    D --> E
    E --> F["Kokoro-82M TTS<br/>Per-turn cache + exact word timings"]
    F --> G["Mix & Publish<br/>MP3 · ID3 Chapters · Cover Art · private feed"]
```

### Script Models

Readcast uses models you already have access to (Ollama is not used):

- **OpenCode Go** (`https://opencode.ai/inference/go`) — uses your existing `opencode auth login` credentials and discovers available `opencode-go/*` models automatically. Defaults to `opencode-go/glm-5.3-flash`, which drafts a full episode in well under a minute.
- **Grok CLI** (`grok -p`) — supports `grok-4.7`, `grok-4.6`, and `grok-4.5` in headless JSON-schema mode with tools, memory, and web search disabled.

### Audio, Pacing & Timing

- **Voices:** 28 Kokoro-82M English presets (American & British, graded `A`–`F+`). Defaults to **Heart** (`af_heart`) for the host and **Fenrir** (`am_fenrir`) for the second host. Specific technical tokens (`ML-KEM`, `ML-DSA`, and `X.0` decimals) are normalized at speech time without altering the readable script; square-bracket stage directions are stripped before synthesis.
- **Mix:** Dry mono voice at 24 kHz with a `0.45 s` breath between turns and `0.70 s` between sections. Optional **Music cues** (off by default) add a marimba opening flourish, soft whoosh between sections, and descending marimba close — nothing plays under spoken words.
- **Word Timings:** New recordings save exact per-word timestamps from Kokoro's duration predictor in `words.json`. Recordings made before timing support are measured once in the background, falling back to local `faster-whisper` alignment if voice settings have changed.
- **Resilience:** Clicking **Stop** cancels a running job cleanly at the current step without overwriting existing scripts or audio. Jobs interrupted by a server restart recover cleanly as stopped on next boot.
- **Source Limits & Safety:** Individual sources are stored up to 72,000 characters (long sources are noted in chunks rather than silently truncated); YouTube local transcription refuses videos longer than 1 hour; public URL fetching blocks loopback, private, and `.local`/`.internal` addresses.

---

## CLI & API Reference

### CLI Commands

| Command | Description |
| :--- | :--- |
| `uv run readcast` | Start the web server on `127.0.0.1:8020`. |
| `uv run readcast serve --host <HOST> --port <PORT>` | Start the web server on a custom host and port. |
| `uv run readcast set-password [username]` | Set or change a sign-in password (asks twice; signs that person out everywhere). |
| `uv run readcast add-user` / `list-users` / `disable-user` / `enable-user` / `remove-user` / `set-limits` | Manage accounts. See [Accounts](#accounts). |
| `uv run readcast stop-sharing <username>` | Stop every share link of an account (asks for the name again). |
| `uv run readcast migrate --undo` | Put a one-person install back as it was before accounts. |
| `uv run readcast extract <file.pdf>` | Print cleaned text stats, warnings, and extracted text for a PDF. |

### Key HTTP Endpoints

| Method & Path | Purpose |
| :--- | :--- |
| `GET /` | Sign-in page, or the web UI once signed in (Shelf & Episode views with deep links `?episode=<id>&tab=sources\|script\|listen`). |
| `POST /signin` / `POST /signout` | Sign in with the username and password form; end the session. Every other route below needs a session. |
| `GET /api/account` / `POST /api/account/password` | Who is signed in and their usage (members); change your own password. |
| `GET /feed/<secret>/podcast.xml` | Private Podcast RSS 2.0 feed with cover art and chapter links. Needs no session; `404` for a wrong secret. |
| `GET /feed/<secret>/episodes/<id>/{audio,cover,chapters.json}` | The feed's media links (`GET` and `HEAD`, audio supports `Range`). |
| `GET` / `POST` / `DELETE /api/episodes/<id>/share` | Show, make or stop the episode's share link. |
| `GET /s/<token>` and `/s/<token>/{audio,cover,transcript}` | A share link: the listener page and its media. Needs no session; `404` page for anything else. |
| `GET /api/feed` / `POST /api/feed/reset` | The private feed path; make a new secret. |
| `GET /api/options` | Available LLM models, 28 Kokoro voices, and defaults. |
| `GET /api/episodes` | List the signed-in person's episodes. Anyone else's episode answers `404`, on every route. |
| `POST /api/episodes` / `POST /api/episodes/link` | Create an episode from uploaded files, pasted text, or a URL. |
| `GET /api/episodes/<id>` | Full episode state (meta, sources, cards, script, recorded snapshot). |
| `POST /api/episodes/<id>/script` | Generate a script from included sources (optionally render audio immediately). |
| `POST /api/episodes/<id>/script/import` | Import a source verbatim as a finished script. |
| `PUT /api/episodes/<id>/script` | Save inline script edits. |
| `POST /api/episodes/<id>/script/section` | Rewrite a single section from notes. |
| `POST /api/episodes/<id>/topics` | Suggest focus topics from the ticked sources (one background model call; counts as a section rewrite for a member). |
| `PUT /api/episodes/<id>/topics` | Save one topic's choice (`more`, `out` or neutral). |
| `GET /api/episodes/<id>/scripts` | List archived script versions (`script.v1.json`, ...). |
| `POST /api/episodes/<id>/render` | Synthesize audio, tag MP3, generate cover art, and write `words.json`. |
| `GET /api/episodes/<id>/audio` | Stream `episode.mp3` (supports HTTP `Range` requests). |
| `GET /api/episodes/<id>/words` | Per-turn, per-word timestamps for synchronized read-along. |
| `GET /api/episodes/<id>/cover` | Auto-generated `1400×1400` PNG episode cover. |
| `GET /api/episodes/<id>/chapters.json` | JSON chapter markers for podcast players. |
| `POST /api/preview-voice` | Synthesize a short WAV sample for a given voice and pace. |

---

## Project Structure

```text
readcast/
├── pyproject.toml                 # Package metadata, dependencies, PyTorch CPU index
├── docs/images/                   # Product screenshots used in documentation
├── episodes/                      # Generated episodes, audio, covers, caches (gitignored)
├── src/pdf_podcast/
│   ├── server.py                  # ThreadingHTTPServer, REST API, CLI entrypoint
│   ├── gate.py                    # The one sign-in check every request passes; sign-in and sign-out
│   ├── auth.py                    # Password hashing, sessions, guess limit, feed secret, set-password
│   ├── jobs.py                    # Background script writing, recording and section rewrites
│   ├── media.py                   # Static files, audio ranges, covers, chapters, the private feed
│   ├── ingest.py                  # Web articles, YouTube captions, Whisper, DOCX/EPUB/text
│   ├── extract.py                 # PDF extraction via pdftotext + Tesseract OCR fallback
│   ├── import_script.py           # Auto-detection & parsing for pre-written podcast scripts
│   ├── providers.py               # OpenCode Go HTTP client & Grok CLI wrapper
│   ├── script.py                  # Grounded scriptwriting, section rewrites, validation
│   ├── notes.py                   # Note-card extraction from the sources
│   ├── topics.py                  # Suggested focus topics: skim, prompt, cleaning, steer lines
│   ├── voices.py                  # 28 Kokoro English voice definitions & grades
│   ├── speak.py                   # Kokoro-82M synthesis, pronunciation fixes, duration predictor
│   ├── mix.py                     # Turn caching, pacing gaps, music cues, ffmpeg MP3 export
│   ├── timing.py                  # Exact word-level timing (Kokoro + Whisper fallback)
│   ├── publish.py                 # Deterministic cover art, ID3/chapter tagging, RSS XML
│   ├── store.py                   # Atomic JSON persistence & script version archiving
│   ├── cues/                      # Optional marimba/whoosh audio cues + CREDITS.txt
│   └── static/                    # Zero-build HTML, CSS, JS, SVG icon, and OFL fonts
├── e2e/                           # Browser tests (Playwright): phone and desktop
└── tests/                         # Unit tests covering ingestion, scripts, audio, timing, API, sign-in
```

---

## Development & Tests

Run every check (lint-style checks, unit tests and the phone and desktop browser tests) with:

```bash
bash scripts/check.sh
```

The browser tests use Playwright (a development-only dependency, installed with `npm install`) and the browsers it already has in `~/.cache/ms-playwright`; each test file starts its own Readcast server with temporary folders, so they never touch your real episodes or password.

Frontend assets live in `src/pdf_podcast/static/` (`index.html`, `app.css`, `app.js`, `core.js`, `account.js`, `signin.html`) and are served directly with `Cache-Control: no-cache` — refresh the browser to see UI changes immediately.

Episode data is stored under `episodes/` (excluded from git via `.gitignore`).

---

## Credits

- **Voice synthesis:** [Kokoro-82M](https://huggingface.co/hexgrad/Kokoro-82M) (Apache 2.0)
- **Typography:** Schibsted Grotesk & Literata (SIL Open Font License, served locally from `src/pdf_podcast/static/fonts/`)
- **Optional music cues:** Three short edits from the Sonniss GDC 2019 Game Audio Bundle (see `src/pdf_podcast/cues/CREDITS.txt` — royalty-free for this app, not for redistribution as a sound library)

---

## License

MIT, see [LICENSE](LICENSE).

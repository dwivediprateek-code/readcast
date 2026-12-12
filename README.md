# Readout

A local page that turns a PDF into a spoken episode. One host, or two people talking.

The script is written by a model you already have: an OpenCode Go model, or a Grok model through the Grok CLI. Kokoro speaks it on this machine. There is no per-episode speech charge.

## Run

```bash
cd ~/Code/pdf-podcast
uv run pdf-podcast
```

Open http://127.0.0.1:8020. The page stays on this computer. From another machine on the tailnet, serve it on the Tailscale address:

```bash
uv run pdf-podcast serve --host 100.86.131.2 --port 8020
```

On this machine it runs as a user service, `~/.config/systemd/user/readout.service`, which starts at boot on the Tailscale address:

```bash
systemctl --user restart readout     # after changing the Python code
journalctl --user -u readout -f      # logs
```

The page has two places: the shelf, with one box for links, text, and files above every episode; and the episode itself, which moves through **Sources**, **Script**, and **Listen**. An episode opens at the furthest stage it has reached, and each stage has its own URL. Playback carries on in the bar at the bottom wherever you go.

The strip is the episode drawn to scale: one block for each spoken turn, the host in green on the upper lane and the second host in pink below. It is the scrubber, the recording progress, the listening progress on the shelf, and the bars on the cover.

**Sources.** Add a PDF, a Word, text or Markdown file, an EPUB, pasted text, a public page, or a YouTube link; dropping files anywhere works too, several at once. Files dropped on the shelf start a new episode, and files dropped on an episode are added to it. Untick a source to leave it out without deleting it. Brief is one short voice. Deep dive connects the sources, and uses two voices when more than one source is included. Discussion is always two people talking the material through together, from one source or several, without taking sides. Debate needs sources that record a disagreement. "Record it straight away" goes from sources to audio in one press. The app writes notes first, as claims, and the script may only use those notes.

**Bringing your own script.** Paste or drop a podcast script written anywhere else and it is recognised, kept word for word, and opened at Script, ready to record. No model is called. It reads `Name: words` in plain text, Markdown, Word, or PDF, names on their own line, timestamps, `<Person1>` tags, and JSON with speaker and text. Headings become chapters; music cues and stage directions are dropped. The first two people get the two voices and keep their names; anyone else shares the second voice. Any other source has **Read word for word** beside it.

**Script.** Edit the words in place; changes save as you type. The tools on each line switch the speaker, move, split at the cursor, start a section, add, or delete (with undo). Rewrite section regenerates one section from the notes. Earlier scripts keeps every replaced version. The recording keeps its own copy of the words, so Listen always matches the audio and says when the script has moved on. Each spoken turn is cached by its text, voice, and pace, so recording again after a small edit takes seconds. The first recording downloads the Kokoro weights (about 300 MB) into the Hugging Face cache.

**Listen.** Read along: the sentence being spoken is highlighted while the rest steps back, a thin line glides beneath the word being said, and the page scrolls itself. Scroll away and it leaves you alone; scroll back, or press "Back to what is playing", and it picks up again. Highlight, above the transcript, chooses sentence and word, sentence only, or word only. Tap any word to hear from there. Word times are Kokoro's own durations, saved with each recording in `words.json`. A recording made before that is measured once in the background, and one made with older voice settings is timed by listening to it with the local Whisper model. Space plays and pauses, the arrow keys skip 15 seconds, and the place you stopped is remembered in that browser. Playback speed (1× to 2×) only changes playback. Speaking pace, from 0.8 to 1.3, is Kokoro's rate and needs a new recording, as do Music cues: a marimba flourish before the first word, a soft whoosh between sections, and a descending marimba at the close.

Stop ends a job at the current step without overwriting what is there. An episode left mid-flight by an app restart shows as stopped on the next boot. Finished episodes are also at `/podcast.xml`, with cover art and chapter marks.

The page is plain HTML, CSS, and JavaScript in `src/pdf_podcast/static/`, with no build step. Its two typefaces, Schibsted Grotesk and Literata (both OFL), are served from the same folder.

Episodes are saved in `episodes/`. That folder is not part of the git history.

## What it uses

- Poppler `pdftotext` to read a PDF. A PDF with almost no text layer is read with Tesseract when `tesseract` and `pdftoppm` are installed; otherwise the page says to install Tesseract. A public page is read with trafilatura. A text file, Markdown file, EPUB, or pasted text is a source as well. A YouTube link is read from its English captions, including a translated English track, with yt-dlp. If there is no caption track, the audio is transcribed on this machine with the faster-whisper small model already under `~/huddle/models` when that snapshot is present. Videos longer than an hour are refused. A stored source is kept up to 72,000 characters, and a long source is noted in pieces rather than cut off in silence.
- The episode is a dry mono voice. A section change gets a 0.7 second breath. Turns inside a section get 0.45 seconds. Music cues, off by default, uses three short recordings from the Sonniss GDC 2019 bundle: a marimba flourish, a cloth whoosh, and a descending marimba. Nothing plays under the words.
- OpenCode Go at `https://opencode.ai/inference/go`, using the OpenCode login already on this machine. The client sends its own user agent, `pdf-podcast/0.1`, and a session id. The default model is `glm-5.3-flash`, which writes a full script in well under a minute. `grok-4.7` is in the list and can take several minutes.
- Or `grok -p` with `grok-4.7`, `grok-4.6`, or `grok-4.5`. Tools and web search are off.
- Kokoro-82M (Apache 2.0) for the voice. English presets only. The default host is Heart (`af_heart`). A two-person episode uses Fenrir (`am_fenrir`) as the second voice. ML-KEM and ML-DSA are rewritten at speech time, because the voice model mashes those names.
- A script is written from the notes, not from the raw documents. Status words that a source already uses are spoken inside a sentence. Square-bracket stage directions are removed before speech.
- `espeak-ng` for the occasional English word Kokoro cannot pronounce from its own dictionary. A copy lives in `~/.local/bin` when the system package is absent.
- ffmpeg to make the MP3.

Ollama is not used.

## Checks

```bash
uv run python -m unittest discover -s tests
```

"""A recorded episode for tests and browser tests: real files on disk, silent audio, matching words and cues."""

from __future__ import annotations

import subprocess

from pdf_podcast import store, timing

LINES = [
    ("host", "Open", "Welcome to the show, today we talk about tea."),
    ("guest", "Open", "Thanks for having me, it is a good topic."),
    ("host", "Close", "Let us wrap up with one last thought."),
    ("guest", "Close", "Drink more tea and read more books."),
]


def make_recorded(account_id: str, seconds: int = 12, duo: bool = True, title: str = "Tea Time", episode_id: str | None = None, real: bool = True) -> str:
    """Write a finished two-voice (or one-voice) recording of `seconds` seconds into `account_id`'s folder and return its id."""
    with store.account_scope(account_id):
        store.ensure_account_root(account_id)
        i = episode_id or store.new_id()
        lines = [(("host" if not duo else who), section, text) for who, section, text in LINES]
        turns = [{"speaker": who, "section": section, "text": text} for who, section, text in lines]
        step = seconds / len(turns)
        cues = [{"start": round(n * step, 3), "end": round((n + 1) * step, 3)} for n in range(len(turns))]
        chapters = [{"title": "Open", "start": 0}, {"title": "Close", "start": cues[2]["start"]}]
        script = {"title": title, "dek": "A short chat about tea.", "mode": "duo" if duo else "solo", "turns": turns, "names": {"host": "Ada", "guest": "Ben"} if duo else {"host": "Ada"}}
        store.save_meta(i, {
            "id": i, "status": "done", "title": title, "created": "2026-01-01T00:00:00+00:00", "duration": float(seconds),
            "mode": script["mode"], "host_voice": "af_heart", "guest_voice": "am_michael", "speed": 1.0,
            "chapters": chapters, "cues": cues,
        })
        store.save_script(i, script)
        store.save_recorded(i, script)
        folder = store.episode_dir(i)
        for name in ("episode.wav", "episode.mp3"):
            if not real:  # server tests that only need bytes to serve
                (folder / name).write_bytes(b"ID3" + bytes(range(256)) * 16)
                continue
            subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "lavfi", "-i", "anullsrc=r=24000:cl=mono", "-t", str(seconds), str(folder / name)], check=True)
        words = []
        for turn, cue in zip(turns, cues):
            count = len(turn["text"].split())
            length = cue["end"] - cue["start"]
            words.append([[round(length * k / count, 3), round(length * (k + 1) / count, 3)] for k in range(count)])
        timing.save_words(folder, cues, words)
        return i

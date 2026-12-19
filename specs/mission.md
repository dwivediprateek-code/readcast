# Mission: Readcast

Gear: personal-mvp

## Purpose

Readcast turns reading material — PDFs, Word documents, EPUBs, Markdown/text, web articles, YouTube videos, and pre-written podcast scripts — into spoken solo or two-host podcast episodes with synchronized read-along transcripts, hosted locally on the owner's machine with local Kokoro-82M speech synthesis.

## Who it is for

- **Primary user:** The owner listening on phone and desktop (via local network, Tailscale, or `https://readcast.prateekdwivedi.com`).
- **Next stage:** Invited or registered users once authentication and per-user isolation are added (at which point consider stepping up to `Gear: commercial-mvp`).

## Core principles

1. **Grounded scripts:** Generated scripts draw strictly from extracted note cards and preserve source status labels (`CONFIRMED`, `ANNOUNCED`, `CLAIM`, `FORECAST`, `UNCONFIRMED`).
2. **Local-first audio:** Speech synthesis runs locally with Kokoro-82M (no per-episode TTS cost), with turn-level caching for fast re-renders.
3. **Calm, readable listening:** Synchronized sentence + word-underline read-along on both phone and desktop, with zero-build static web assets.
4. **Safe public operation:** Any multi-user or public write feature must enforce strict authentication, per-user data isolation, and rate/resource bounds.

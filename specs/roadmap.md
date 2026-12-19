# Roadmap: Readcast

Planned features in priority order. Each feature goes through `$spec-feature` → plan → build → validate → merge on its own `feat/NNN-slug` branch.

1. `001-user-login` — Owner sign-in and private podcast feed for public hosting at `readcast.prateekdwivedi.com` (protecting episodes, LLM script generation, and deletion). Built (validated on `feat/001-user-login`; awaiting merge).
2. `002-multi-user` — Owner-created member accounts with per-user episode isolation, feeds and limits; migrates existing episodes to the owner. Spec approved: `specs/features/002-multi-user/requirements.md`.

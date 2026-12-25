# Roadmap: Readcast

Planned features in priority order. Each feature goes through `$spec-feature` → plan → build → validate → merge on its own `feat/NNN-slug` branch.

1. `001-user-login` — Owner sign-in and private podcast feed for public hosting at `readcast.prateekdwivedi.com` (protecting episodes, LLM script generation, and deletion). Done (merged).
2. `002-multi-user` — Owner-created member accounts with per-user episode isolation, feeds and limits; migrates existing episodes to the owner. Done (merged 2026-12-19).
3. `003-share-episode` — Share one recorded episode by a private link that opens a standalone read-along player, with Stop sharing. Done (merged 2026-12-20).
4. `004-shorter-passwords` — Lower the shortest allowed password from 12 to 8 characters everywhere (CLI, Change password, docs); no blocklist. Done (merged 2026-12-20).
5. `005-focus-topics` — On-demand **Suggest topics**: topics and angles from the included sources, each topic set to More or Leave out to steer the notes and script. Done (merged 2026-12-20).
6. `006-listen-stats` — Anonymous listening stats for each share link (plays, time listened, finished, last played) in the Share dialog; the listener's page looks the same. Done (merged 2026-12-23).
7. `007-safe-script-saves` — A script save from an old copy (another device saved since) is refused and explained, with **Load the latest** or **Keep mine**; found as BUG-013 in the overnight bug hunt. Validated (ready to merge).

# Stages (gears)

How much checking a product gets. Set it once in `specs/mission.md` as `Gear: prototype`, `Gear: personal-mvp` or `Gear: commercial-mvp`, during `sdd-foundation`, together with the data model. If none is set, use `personal-mvp`.

Moving up a gear later means adding the missing checks to the whole product, not just new features. Choose with the next six months in mind, and record the choice in the decision log.

## What each gear turns on

| Check | prototype | personal-mvp | commercial-mvp |
|---|---|---|---|
| Who it is for | Trying an idea, owner only, throwaway data | Real daily use by a few known people | Strangers, money or a sale |
| Browser tests | Phone and desktop, main journeys only | Phone and desktop, every criterion | Phone and desktop, every criterion; all 4 engines in CI |
| Screenshot tests | Off | Off unless the owner asks | On, for the shell and main screens |
| Token and file size checks | On | On | On |
| Plan review (Neon) | Off | Risky features | Risky features |
| Code and visual review (Neon) in `sdd-validate` | Risky features | Every feature | Every feature |
| Second reviewer for sensitive features (model in `models.md`) | Off | Off | On |
| Opus final verdict | Off | Off | Risky features |
| Accessibility check (axe) | Main screens | Every screen | Every screen, light and dark |
| Real screen reader, by the owner | Off | Once, before launch | Once, before launch |
| CI | None, local checks only | Fast checks and unit tests | Everything, browser tests in parallel shards |
| Dependency audit | Off | On | On |

**The screen reader check** is one item on the launch feature or launch list, covering the main journeys. No other feature waits for it or lists it: axe, keyboard use and the names of controls are checked on every feature.

## Never dropped, at any gear

- Spec before code (Fast Lane excepted).
- A test for every path that can lose or corrupt data.
- The secret scan, and no secrets in the repository.
- With more than one account: one account never sees another's data, proved by a test.
- Works on phone and desktop, by touch and by keyboard.
- Basic accessibility: everything reachable by keyboard, every control labelled, text contrast at least 4.5 to 1.
- Neon reviews every risky feature before merge.

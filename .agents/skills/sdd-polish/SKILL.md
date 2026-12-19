---
name: sdd-polish
description: Whole-product visual and UX cohesion pass before launch or at the end of a roadmap phase. Audits all screens together against design-craft.md and ui-rules.md, applies distill/quieter/harden/polish moves, and refreshes approved visual snapshots.
---

# Whole-product polish

Building feature by feature leaves small seams across screens. Run this pass before launch or between roadmap phases so the whole product feels designed in one breath.

Work on a `chore/polish-<phase>` branch. Never change business rules, data models or permissions here — if you spot a behaviour bug, log it for `sdd-bugfix`.

## 1. Read the craft bar

Read:
- `docs/sdd/design-craft.md`
- `docs/sdd/ui-rules.md`
- `specs/product/design-system.md` (or `specs/product/screens.md`)

## 2. Audit every screen together

Open every user-facing screen on phone (393px, upright and sideways) and desktop (1280px), in both light and dark modes, with realistic data plus empty and error states. Check across screens for:
- **Distill:** extra borders, labels, pills or helper text that don't earn their space.
- **Quieter / Bolder:** inconsistent heading sizes, card padding, ink hierarchy or visual noise.
- **Harden:** 320px width, 200% zoom, 40-char names, 500-char text, loading layout shifts (`CLS`), and phone safe areas / virtual keyboard overlap.
- **Polish & Delight:** baseline alignment, `tabular-nums` on every count/date, crisp focus rings, restrained tactile feedback on the core action, and consistent plain sentence-case copy.

List the concrete changes (at most ~10 tight improvements) and get a quick `go` from the owner if any change noticeably alters the look.

## 3. Apply & verify

1. Apply the fixes cleanly using shared `src/web/ui/` primitives and tokens (never raw colours, radii or font sizes).
2. Run `bash scripts/check.sh` (including `check-tokens.mjs`, contrast checks, accessibility checks and visual snapshots).
3. Have Neon score the updated phone + desktop screenshots (light and dark), as one contact sheet per device size from `node scripts/contact-sheet.mjs`, against the **10-point Visual Craft Scorecard** in `docs/sdd/design-craft.md`.

## 4. Hand over

Send before/after phone and desktop screenshots (light and dark), the 10-point scorecard, and the preview link. Visual snapshot updates only commit after the owner replies **merge**.

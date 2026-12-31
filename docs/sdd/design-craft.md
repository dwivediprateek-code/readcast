# Design craft constitution

Model-agnostic design standard read by every agent (Claude, OpenCode, Antigravity) whenever a product is designed, built, reviewed or polished. Adapted from Anthropic's `frontend-design` (Apache-2.0) and `impeccable` craft principles.

Section 1 is the default. Where `specs/product/design-system.md` records an approved direction, that direction wins. The bans in section 2 always apply.

## 1. Timeless principles (what ages well for 5+ years)

- **Subject-grounded identity:** Visual choices come from the product's world and daily use, never a generic SaaS template.
- **Quiet chrome, colour carries meaning:** ~90% calm neutral canvas, clear 3-level ink hierarchy (primary, secondary, muted), and one intentional accent (or meaningful semantic colours). Never decorate with colour for its own sake.
- **Optical typography:** One strong font family (or two clearly distinct ones), self-hosted with zero layout shift. Tight tracking on large headings, `text-wrap: balance` on headings, `font-variant-numeric: tabular-nums` on every number/count/date/price, and 60–68ch max line length for prose.
- **Strict 4px/8px spatial rhythm:** Consistent spacing scale, generous breathing room around primary actions, subtle 1px translucent hairlines instead of heavy boxes, and alignment lines you could lay a ruler against.
- **Tactile micro-craft:** Instant optimistic feedback (<100ms perceived), crisp hover/press/focus states (120–180ms ease-out), zero layout shift on load (reserve space or geometry-matched skeletons), and `prefers-reduced-motion` respected everywhere.
- **Compact visuals, generous hitboxes:** Keep visible icons and checkboxes optically balanced (~18–22px) inside invisible ≥44×44px touch targets. Never turn "44px touch target" into a giant 44px visible box.
- **One crisp SVG icon family:** Single stroke weight and style (e.g. Lucide or Phosphor). Never mix icon sets or use emojis as UI icons.
- **Designed unhappy states:** Empty states are warm and offer one clear action; errors sit beside the field; offline/loading banners belong to the same visual language.

## 2. Banned AI-default tells (reject on sight)

- Generic 2024 SaaS palettes: Tailwind `#2563EB` blue + orange CTA, `#6366F1` indigo + purple-tinted backgrounds, or gratuitous neon/aurora/glassmorphism gradients.
- Current AI clichés: warm cream (`#F4F1EA`) + terracotta (`#D97757`) serif defaults, acid-green on near-black, or heavy glowing shadows.
- Typographic tells: ALL CAPS eyebrow labels above headings, numbered `01 / 02 / 03` markers on non-sequential content, or accenting a single italic/coloured word inside every headline.
- Motion tells: staggered fade-and-slide-up entrances on every section or bouncy hover transforms on every card. Motion should respond to a user action and explain what changed.
- Raw browser defaults: default blue underlined links, unstyled `<select>`/`<dialog>`, missing focus rings, or layout-jumping `"Loading…"` text.

## 3. Refinement moves (for `sdd-polish` and design feedback)

Use these explicit lenses when a working screen feels "90% there":

- **Distill:** Remove every border, label, pill, icon or helper line that doesn't earn its space.
- **Quieter:** Lower visual noise — soften contrast of secondary chrome, reduce colour saturation, let content breathe.
- **Bolder:** Strengthen hierarchy when everything feels flat — clearer size/weight contrast between primary title, body and metadata.
- **Harden:** Stress-test with 320px width, 200% zoom, 40-char names, 500-char text, 0 items and 200 items; fix every wrap, overlap or clip.
- **Polish:** Align baselines, unify spacing rhythm, tighten micro-copy, verify dark mode surfaces and focus rings.
- **Delight:** Add one restrained tactile moment on the core user action (e.g. crisp completion tick or smooth mode switch) — never scattered animations.

## 4. 10-point Visual Craft Scorecard (for `sdd-validate`)

Grade real phone and desktop screenshots (light and dark) side-by-side against `specs/product/screens.md`, the approved design reference and the feature's picked look (its `Look:` line). Mark each row **Pass**, **Polish** (minor, doesn't block) or **Fail**. Only rows marked *(blocks)* can fail, because a screenshot or a check can show them. A *(taste)* row is at most **Polish**: list it for the owner and for `sdd-polish`, and it blocks only if the owner says so. This stops review loops over taste.

1. **First-impression calm & clarity** *(taste)* — primary action and hierarchy obvious in <2 seconds, zero clutter.
2. **Token & colour discipline** *(blocks)* — zero raw colours, quiet chrome, colour signals meaning.
3. **Optical typography & alignment** *(taste)* — crisp scale, clean baselines, `tabular-nums`, no awkward wrapping.
4. **Spacing rhythm & density** *(taste)* — consistent 4/8px cadence, clean outer margins, no cramped edges.
5. **Touch & ergonomic craft** *(blocks)* — ≥44×44px hitboxes without bloated visuals, thumb-zone primary CTA on phone, iOS safe area clear.
6. **Tactile feel & zero layout shift** *(blocks)* — clear hover/press/focus rings, optimistic transitions, no jump while loading.
7. **Light & dark parity** *(blocks)* — both modes look intentionally designed (not inverted), ≥4.5:1 text contrast.
8. **Empty, loading & error states** *(blocks)* — designed states with plain copy and one obvious button to move forward.
9. **Cross-screen consistency** *(taste)* — matches the Foundation `/design` gallery and sibling screens.
10. **Anti-slop check** *(blocks)* — no banned tell from section 2 and no raw browser default. Whether it will still look sharp in 5 years is a taste note, not a block.

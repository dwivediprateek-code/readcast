# Design system: PRODUCT NAME

Status: Draft
Direction chosen: (Name of visual direction, Decision D-NNN)
Reference mockups: `specs/product/design/`

`Status:` is Draft or Approved. Only the owner approves the live `/design` gallery and shell before Feature 001 begins.

## 1. Visual direction & taste

- **Vibe in three words:** e.g. Calm, crisp, tactile
- **Reference products we learn from (structure/feel, never branding):**
- **What we explicitly avoid:** (see `docs/sdd/design-craft.md`)

## 2. Three-layer tokens

### Primitives (raw palette, type, spacing, radii, shadows)
- Palette (light + dark base ramps)
- Typography: self-hosted font family, weights, optical sizes, `tabular-nums`
- Spacing scale (4px / 8px rhythm): `--space-1` through `--space-12`
- Radii: `--radius-sm`, `--radius-md`, `--radius-lg`, `--radius-pill`
- Motion: `--dur-fast` (120ms), `--dur-base` (180ms), `--ease-out`

### Semantics (purpose aliases — components use ONLY these)
- Surfaces: `--bg-canvas`, `--bg-surface`, `--bg-elevated`, `--bg-subtle`
- Ink: `--ink-primary`, `--ink-secondary`, `--ink-muted`
- Borders: `--border-hairline`, `--border-strong`
- Accent & states: `--accent`, `--accent-ink`, `--danger`, `--success`, `--warning`, `--focus-ring`

### Contrast proof (WCAG AA ≥ 4.5:1)
| Pair | Light ratio | Dark ratio |
|---|---|---|
| `--ink-primary` on `--bg-canvas` | | |
| `--ink-secondary` on `--bg-surface` | | |

## 3. Iconography & motion

- **Icon set:** (one SVG library, stroke width, optical sizes)
- **Motion rules:** what animates, what never animates, `prefers-reduced-motion` behaviour

## 4. App shell & responsive layout

- **Phone (<720px):** navigation pattern, thumb-zone primary action, safe-area and keyboard rules
- **Desktop (≥720px):** navigation rail/header, max reading measure, keyboard shortcut hints

## 5. Locked Foundation primitives (`src/web/ui/`)

Every primitive built in `sdd-foundation` and showcased in the dev `/design` gallery:
- `AppShell`, `Button` (primary / quiet / destructive), `Field`, `Card`, `ListRow`, `Dialog`, `EmptyState`, `Skeleton`, `Toast` / inline status, `Badge`
- Headless library used (if any): e.g. Radix UI / Base UI / React Aria

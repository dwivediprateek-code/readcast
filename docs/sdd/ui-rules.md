# UI & UX rules

High-signal web UI details that linters and axe-core cannot fully catch. Read during `sdd-validate` and `sdd-polish`. Keep focused — do not duplicate Biome or TypeScript rules.

## Accessibility & keyboard

- **Real semantic controls:** Use `<button>`, `<a href>`, `<input>`, `<dialog>` — never clickable `<div>`/`<span>`. Links navigate; buttons perform actions.
- **Focus management:** Opening a dialog/drawer moves focus inside and traps it; closing returns focus to the trigger. Navigating to a new step or list item moves focus predictably.
- **Never hide focus rings:** Use `:focus-visible` with a clear high-contrast ring in both light and dark modes.
- **Announce live changes:** Status updates, counts and save failures use `role="status"` or `aria-live="polite"` without stealing focus.
- **Icon-only controls:** Every icon-only button has an `aria-label` (or visually hidden text) and decorative SVGs have `aria-hidden="true"`.
- **Not colour alone:** Selected, active, error and complete states always pair colour with shape, icon, weight or text.

## Touch, phone & desktop parity

- **Hit targets:** Every interactive control has at least a 44×44px tap area (via padding or pseudo-element) with ≥8px spacing between adjacent targets.
- **No hover-only actions:** Every control reachable on hover must also be visible or reachable by touch and keyboard.
- **Device-accurate hints:** Never tell a phone user to press a keyboard shortcut; never hide primary mobile actions behind desktop-only menus.
- **Safe areas & virtual keyboard:** Bottom bars respect `env(safe-area-inset-bottom)` and never cover the active input or submit button when the phone keyboard opens.
- **No horizontal scroll:** `scrollWidth <= clientWidth` at 320px, 393px and 1280px (except explicit horizontal scroll regions that also work by keyboard).

## Typography, layout & copy

- **Tabular numbers:** Set `font-variant-numeric: tabular-nums` on counts, badges, timers, dates and tables so numbers don't jitter as they update.
- **Long text resilience:** Every user-entered title, tag or name handles 40–500 characters cleanly (`overflow-wrap: anywhere` or intentional single-line ellipsis with full text accessible).
- **Reserve loading space:** Avoid layout shift (`CLS < 0.05`) — reserve exact height/width for async counts, avatars and lists instead of inserting/removing `"Loading…"` lines.
- **Plain sentence case:** Short, clear, human labels. Confirm destructive actions with specific verbs (`Delete task`, not `OK`).

## Forms, feedback & states

- **Visible labels:** Never rely on placeholder text as the only label.
- **Preserve user input:** A failed save or offline moment never clears typed text; show what happened inline beside the action with a retry.
- **Submit safety:** Disable or guard in-flight submit buttons to prevent double submits, while keeping focus and visual feedback clear.
- **Inline validation:** Show errors beside the offending field after blur or submit — never hijack typing on the first keystroke.
- **Deep links & back button:** Browser Back behaves predictably; major views have clean URLs and survive reload.

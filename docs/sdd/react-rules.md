# React & frontend architecture rules

Concise rules for Vite + React single-page apps. Read during `sdd-plan` and `sdd-implement` to prevent god-components, hook sprawl and subtle state bugs.

## Component & hook discipline

- **Compose Foundation primitives first:** Build screens from `src/web/ui/` primitives (built on headless accessible libraries like Radix / Base UI / React Aria where appropriate). Avoid hand-rolling dialogs, menus, focus traps or custom selects per feature.
- **Keep components focused:** Target <300 lines per component file and ≤8–10 hooks per component. When a screen grows beyond that, split out subcomponents or extract a custom hook / pure state module.
- **Derive, don't sync in `useEffect`:** Never copy props or derived values into `useState` via `useEffect`. Compute derived values during render (or `useMemo` only if genuinely expensive).
- **Effects are for external systems only:** Use `useEffect` only for subscriptions, timers, DOM focus, network sync or browser APIs — never for chaining business logic after a button click (put that in the event handler).
- **Always clean up effects:** Cancel fetches (`AbortController`), clear timers, unsubscribe listeners, and ignore stale async responses after unmount or key change.
- **Stable listener state:** Event listeners registered once (e.g. global keyboard shortcuts) should read mutable sequence/mode state via refs rather than re-subscribing on every render.

## State, data & performance

- **Pure domain rules outside React:** Put ordering, date math, validation, filtering and state-machine transitions in pure TypeScript modules (`src/shared/` or `src/web/data/`) tested with Vitest — never buried inside JSX event handlers.
- **Avoid request waterfalls:** Start independent fetches in parallel (`Promise.all`) instead of awaiting sequentially inside nested components.
- **Optimistic & idempotent mutations:** Update UI immediately on fast user actions (like ticking an item) with a clean rollback on server error; attach client change IDs to retried writes so retries never duplicate or corrupt state.
- **Single source of truth per concern:** Never duplicate server state across multiple disconnected `useState` copies; lift shared state cleanly or keep one data module per resource.
- **No silent `catch {}`:** Every failed async call either surfaces a typed state to the user or logs/reports an unexpected error.

## Styling & assets

- **Tokens only:** Reference `var(--...)` tokens from the Foundation token file; zero hardcoded colours, font sizes or corner radii in feature stylesheets.
- **Self-hosted assets:** Serve fonts and icons locally from the app bundle (no third-party CDN requests at runtime).
- **Lazy-load heavy secondary views:** Code-split rarely visited or heavy screens/charts with `React.lazy` only when bundle size warrants it; never delay the primary interactive screen.

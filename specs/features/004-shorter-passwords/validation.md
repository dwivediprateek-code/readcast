# 004 Shorter passwords (8 characters minimum): validation

Validated on: 2026-12-20
Commit: cbf7861 (plus validation and records commits on `feat/004-shorter-passwords`)

## Automated

| Criterion | Test | Result |
|---|---|---|
| AC-004.1 | `tests/test_auth.py`, `tests/test_accounts.py`, `tests/test_cli_accounts.py` | Pass in full check |
| AC-004.2 | `tests/test_account_routes.py`, `e2e/account.spec.mjs` | Pass in full check (desktop, desktop-safari, phone) |
| AC-004.3 | `tests/test_auth_routes.py`, `e2e/account.spec.mjs` | Pass in full check (desktop, desktop-safari, phone) |
| AC-004.4 | `tests/test_password_limits.py` | Pass in full check |

Output of `bash scripts/check.sh` on commit `cbf7861` (clean working tree; unit suite + Playwright across desktop Chrome, desktop Safari, and phone iPhone 13):

```text
spec-gate: ok (004-shorter-passwords is Implementing)
specs: ok (22 criteria in 4 features)
  ok    python syntax
  ok    secrets
  ok    look tokens
  ok    file size
  ok    unit tests
  ok    browser tests
check: ok
```

## Device checks

Walked on a throwaway server from this worktree (`READCAST_AUTH_DIR` / `PDF_PODCAST_HOME` in temp folders; live data untouched) across real PTY terminal (`readcast` CLI), desktop (1280×800, keyboard & mouse, light and dark), and phone (390×844 upright light and dark, 844×390 sideways light, touch `tap`). Contact sheets (`sheet-desktop.png`, `sheet-phone.png`) reviewed once per device size.

| Criterion | Device and input | Steps | Evidence | Result |
|---|---|---|---|---|
| AC-004.1 | Desktop, terminal on the machine (real PTY) | Ran `.venv/bin/readcast set-password` and `add-user sam` in an isolated PTY: verified 7 chars and 1,025 chars refused (`rc=1`, `The password must be 8 to 1,024 characters.`, nothing written), 8 spaces refused (`rc=1`, `The password can't be only spaces.`), 8 chars (`abcd1234`) accepted, `"  abcdef"` accepted verbatim without trimming (`"abcdef"` rejected), `add-user` left `owner` generation at 1, and `set-password sam` bumped only `sam` generation to 2 | Real PTY run (`cli_check.py`, all 7 scenarios + hash verification passed); `tests/test_cli_accounts.py` | Pass |
| AC-004.2 | Phone, touch (upright 390×844 light/dark & sideways 844×390) | Signed in by tap, opened **Account → Change password**; verified hint `8 to 1,024 characters. Your other devices will be signed out.`; tested 7 chars (`The new password must be 8 to 1,024 characters.`) and 8 spaces (`The password can't be only spaces.`), verified focus moved to New password, 0 horizontal overflow, all buttons/inputs ≥44 px | `e2e/account.spec.mjs` (phone); `sheet-phone.png` | Pass |
| AC-004.2 | Desktop, keyboard and mouse (1280×800 light/dark) | Opened **Account → Change password**; verified hint; submitted empty, 7 chars, 3 spaces, 1,025 chars (length error), and 8 spaces (spaces error) — verified focus on New password and zero `/api/account/password` requests sent; changed to 8-char password (`wxyz9876`), confirmed success message, cleared fields, and focus on Close | `e2e/account.spec.mjs` (desktop, desktop-safari); `sheet-desktop.png` | Pass |
| AC-004.3 | Phone, touch | Signed in with newly set 8-char password (`wxyz9876`) by tapping **Sign in**; confirmed library loads normally | `e2e/account.spec.mjs` (phone); `sheet-phone.png` | Pass |
| AC-004.3 | Desktop, keyboard and mouse | Signed in with existing 18-char password (`owner`), signed out, signed in with 8-char untrimmed password (`"  abcdef"` for `sam`) via Enter; verified wrong 1–7 char and 1,025-char passwords are counted (`401` × 5 → `429`) while empty/spaces-only (`401`) and >4 KB (`413`) stay uncounted | `tests/test_auth_routes.py`; `e2e/account.spec.mjs`; `sheet-desktop.png` | Pass |
| AC-004.4 | none (code check) | Verified `tests/test_password_limits.py` checks `PASSWORD_MIN`/`PASSWORD_MAX` in `password.js` and `#password-hint` in `index.html` against `auth.MIN_LENGTH`/`auth.MAX_LENGTH`, and forbids literal numbers inside `passwordProblem()` | `tests/test_password_limits.py` in `bash scripts/check.sh` | Pass |

## Still works

| Feature | Check | Result |
|---|---|---|
| 001 sign-in & guess limiter | `e2e/signin.spec.mjs`, `tests/test_auth_routes.py` | Pass in full check |
| 002 accounts, feeds, limits, password change | `e2e/account.spec.mjs`, `e2e/members.spec.mjs`, `tests/test_account_routes.py`, `tests/test_isolation_routes.py` | Pass in full check |
| 003 episode sharing & Listen view | `e2e/share-dialog.spec.mjs`, `e2e/share-page.spec.mjs`, `e2e/listen.spec.mjs` | Pass in full check |

## Independent review

Both lenses were run directly on Gemini Neon (read-only on product code; Gear is `personal-mvp`, so no second reviewer or separate final verdict).

**Lens A — Staff engineer (correctness & security):** No blocking defects, security regressions, or architecture drift found.
- `src/pdf_podcast/auth.py:42` lowers `MIN_LENGTH` to `8` (`MAX_LENGTH` stays `1024`, `scrypt` cost `2**15 / 8 / 1` unchanged). Every server password setter (`Accounts.add`, `Accounts.set_password`, `auth.set_password`, `POST /api/account/password`) goes through `check_new_password()` (length first, then spaces-only).
- `src/pdf_podcast/static/password.js:34-43` uses `PASSWORD_MIN`/`PASSWORD_MAX`, counts Unicode code points via `[...text].length`, checks length before spaces-only (matching the server order from D-052), builds the length error dynamically from the constants, and focuses `passwordFields[1]` without sending any network request.
- `src/pdf_podcast/gate.py` and `src/pdf_podcast/account_api.py` are untouched: sign-in has no length rule (wrong short/long passwords inside 4 KB return `401` and count toward the 5-tries/15-min limit; empty/spaces-only `401` and >4 KB `413` stay uncounted), and `/api/account/password` validates the new password before checking the current password or incrementing guesses (`test_bad_new_passwords_never_count_as_guesses` sends 7 bad new passwords with a wrong current password and confirms `400` each time followed by `200`, never `429`).
- `tests/test_password_limits.py` prevents drift across `auth.py`, `password.js` (including forbidding numeric literals inside `passwordProblem()`), and `index.html`. Zero stray `"12 to 1,024"` / `"12–1,024"` references remain in `src/`, `README.md`, `docs/`, or `specs/product/spec.md`.

**Lens B — Design director (visual & UX craft):** Pass on all graded rows. Copy-only change to the **Change password** dialog; verified across desktop (1280×800) and phone (390×844 upright, 844×390 sideways) in light and dark modes via `sheet-desktop.png` and `sheet-phone.png`.

## Visual & UX critique (10-point Craft Scorecard)

Copy-only change to one dialog; rows 2, 5, 6, 7, 8 graded for the Change password dialog (remaining rows verified unchanged).

| # | Criterion | Grade (Pass / Polish / Fail) | Notes |
|---|---|---|---|
| 1 | First-impression calm & clarity | Pass | Dialog opens cleanly focused on Current password with one concise hint line |
| 2 | Token & colour discipline | Pass | Zero raw colours, radii, or font sizes (`look tokens` check ok); muted hint and semantic error styling match sibling dialogs |
| 3 | Optical typography & alignment | Pass | Hint and error messages wrap cleanly at 390 px and 1280 px |
| 4 | Spacing rhythm & density | Pass | Unchanged cadence; comfortable vertical breathing room on both viewports |
| 5 | Touch & ergonomic craft | Pass | Every control ≥44 px tall (`Close` 61×44, `Show passwords` 140×44, `Change password` 177×44, all three inputs 46 px tall); 0 px horizontal overflow at 390 px, 844×390, and 1280 px |
| 6 | Tactile feel & zero layout shift | Pass | Crisp focus rings move to `New password` on length/spaces errors and to `Close` on success; in-flight `aria-busy` guard intact |
| 7 | Light & dark parity | Pass | Both light and dark modes verified on phone and desktop; axe reports zero violations in both schemes |
| 8 | Empty, loading & error states | Pass | Both new client error messages (`8 to 1,024 characters` and `only spaces`) render with `!` badge inline above the button without clearing inputs or sending requests |
| 9 | Cross-screen consistency | Pass | Matches existing Readcast dialog chrome and sign-in page styling |
| 10 | Timeless / anti-slop check | Pass | Restrained neutral palette, native `<dialog>`, zero banned tells |

## For the owner to try

Preview (private, on your Tailscale only; throwaway accounts and empty library, not your real data): https://prateek-ubuntu.tailbfa444.ts.net:10445

Throwaway accounts on this preview only: `owner` (18-character password) and `sam` (8-character password; credentials sent in the hand-over message, not stored here).

1. **Phone:** Sign in as `sam` with the 8-character password to confirm shorter passwords sign in normally.
2. **Phone:** Open **Account → Change password** — confirm the hint reads `8 to 1,024 characters. Your other devices will be signed out.`
3. **Phone:** Try a 7-character new password (expect `The new password must be 8 to 1,024 characters.`) and 8 spaces (expect `The password can't be only spaces.`).
4. **Desktop:** Change `sam`'s password to a different 8-character password (even with leading spaces), sign out, and sign back in with it.
5. **Desktop:** Sign in as `owner` with the 18-character password to confirm existing 12+ passwords keep working untouched.

## Not verified

- **Physical phone / real mobile Safari & password-manager autofill:** Browser tests ran Chromium desktop, Playwright WebKit (`desktop-safari`), and Playwright Chromium iPhone 13 emulation (`phone`), not a physical handset.
- **Live `readout.service` deploy:** Deliberately untouched during validation (per instructions, `/home/prateekdwivedi/Code/pdf-podcast` and live `~/.config/readcast` were not modified). Running `readcast set-password` or `add-user` on live accounts happens after merge.

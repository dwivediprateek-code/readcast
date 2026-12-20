# 004 Shorter passwords (8 characters minimum): plan

Status: Agreed

Spec: [requirements.md](requirements.md). Risky (touches sign-in), so the builder is `Build, risky` and the plan is reviewed by Neon.

## Approach

One constant changes on the server: `MIN_LENGTH, MAX_LENGTH = 12, 1024` in `src/pdf_podcast/auth.py:42` becomes `8, 1024`. Every server path that sets a password already goes through `auth.check_new_password()` (via `hash_password()`): `Accounts.add` (`add-user`), `Accounts.set_password` (`set-password`), the legacy `auth.set_password`, and `POST /api/account/password` (`account_api.py`). So the CLI, the API and the error message (`The password must be 8 to 1,024 characters.`) follow with no other server edit.

Sign-in (`gate.py` `POST /signin`) and `verify_password()` have no length rule today and stay untouched. Existing hashes keep working.

The browser side has the limits written twice by hand:
- `src/pdf_podcast/static/password.js:36`: the length check and its message
- `src/pdf_podcast/static/index.html:85`: the hint

Both move to 8. `password.js` gets two named constants (`PASSWORD_MIN = 8`, `PASSWORD_MAX = 1024`) used by the check and the message, and a separate spaces-only branch with the server's words (`The password can't be only spaces.`, D-050), checked after length, in the same order as `auth.check_new_password()` (D-052). A Python test reads both files and fails if either differs from `auth.MIN_LENGTH` / `auth.MAX_LENGTH` (AC-004.4).

`README.md:165` says "12 to 1,024" and is updated too.

## Alternatives rejected

- **Templating the limits into `index.html` from `auth.py`** (as `media.py` does for `{{ACCOUNT_KEY}}`). This is the only way to keep a single copy, but it changes the page-rendering contract for two numbers. A drift test gives the same safety with less change (D-050).
- **Fetching the limits from an API.** Adds a request and a failure mode to a dialog for two constants.
- **Dropping the client check and relying on the server.** AC-002.6 requires the check before sending, and it saves a round trip on a phone.

## Data and API changes

- No data migration, no new files and no change to the hash format or `scrypt` cost. The API shape is unchanged; only the `400` boundary moves from 12 to 8.
- **Rollback:** revert the feature commits. Passwords of 8–11 characters set in the meantime still sign in, because sign-in has no length rule. Their owners only have to meet 12 again the next time they change their password. Nobody is locked out.

## Tasks

The feature is small, so it has three tasks rather than the usual 4–6. Each task is one commit with a `Spec: 004` trailer, on `feat/004-shorter-passwords`.

- [x] 1. **Server and CLI accept 8 to 1,024 characters** (AC-004.1, AC-004.3). `auth.py` check order (length, then spaces) is unchanged.
  - `src/pdf_podcast/auth.py`: `MIN_LENGTH = 8`.
  - Move the boundary tests from 11/12 to 7/8. Keep 1,024/1,025, spaces-only, empty and no-trimming:
    - `tests/test_auth.py`, `test_length_boundaries_and_no_trimming`: `"a" * 7` refused, `"a" * 8` accepted.
    - `tests/test_accounts.py`: `add` refuses 7 and accepts 8. The existing `" " * 12` case stays.
    - `tests/test_cli_accounts.py`:
      - `set-password <user>` and `add-user` accept an 8-character password typed twice.
      - Both refuse 7 and 1,025 characters with the exact `The password must be 8 to 1,024 characters.`, and 8 spaces with the exact `The password can't be only spaces.`; each exits 1 and leaves `accounts.json` unchanged. Tighten the existing `says="The password"` loops to these exact messages.
      - `"  abcdef"` (8 with leading spaces) is accepted and is the password at sign-in (no trimming).
    - `tests/test_account_routes.py`:
      - `POST /api/account/password` refuses 7 characters with `400`.
      - Bad new passwords don't count as guesses: send at least 6 requests with a wrong current password and a bad new one (`"a" * 7`, `" " * 8`, `"x" * 1025`, …), each `400`, then the right current password with a good new one answers `200`, not `429`. (The existing loop sends only 4, below the limit, so it can't fail.)
      - It accepts 8 characters (`200`, the session stays).
      - The new 8-character password then signs in.
    - `tests/test_auth_routes.py`:
      - An account whose password is 8 characters signs in (`303`), and an existing 12+ password still signs in.
      - A wrong 7-character password and a wrong 1,025-character password (inside the 4 KB body cap) at sign-in each answer `401` and count toward the limit: after 5 wrong ones the next try is `429`.
      - Empty or spaces-only (`401`, not counted) and over-4 KB (`413`) keep passing unchanged.
  - Check: `bash scripts/check.sh --feature tests/test_auth.py tests/test_accounts.py tests/test_cli_accounts.py tests/test_account_routes.py tests/test_auth_routes.py`

- [x] 2. **Change password dialog uses 8 to 1,024 and can't drift** (AC-004.2, AC-004.4)
  - `src/pdf_podcast/static/password.js`:
    - Add `const PASSWORD_MIN = 8, PASSWORD_MAX = 1024;`.
    - `passwordProblem()` checks length with them only, and builds the message from them: `` `The new password must be ${PASSWORD_MIN} to ${PASSWORD_MAX.toLocaleString("en-US")} characters.` `` → `The new password must be 8 to 1,024 characters.`. No literal bounds anywhere in `passwordProblem()`.
    - Then a separate `!next.trim()` branch gives `The password can't be only spaces.`. Both focus `passwordFields[1]`.
    - Order: current missing, then length, then spaces-only, then mismatch: the same order as the server, so empty and short-spaces entries get the length message on both sides (D-052).
  - `src/pdf_podcast/static/index.html:85`: the hint becomes `8 to 1,024 characters. Your other devices will be signed out.`.
  - New `tests/test_password_limits.py` reads `password.js` and `index.html` as text and fails if:
    - `PASSWORD_MIN` or `PASSWORD_MAX` differs from `auth.MIN_LENGTH` or `auth.MAX_LENGTH`,
    - the hint's `N to M characters` differs,
    - the body of `passwordProblem()` contains a numeric literal (so the check and message can only use the constants).
    - It does not search for the text "12 to", so the minimum can be raised again later without editing the test.
  - `e2e/account.spec.mjs` (runs on the `desktop` and `phone` projects):
    - Update the `"short"` case to the new message, and in the same test try `""`, 7 characters, 3 spaces and 1,025 characters (length message each), and 8 spaces (spaces message). Each keeps focus on New password, and nothing is sent.
    - Add the hint text.
    - Add a happy path on a throwaway account from `newMember(page)`, never `owner`: change to an 8-character password, sign out, sign in with it.
  - Check: `bash scripts/check.sh --feature tests/test_password_limits.py tests/test_static_versions.py` (`--feature` runs Python tests only), then full `bash scripts/check.sh` before committing, because browser tests run only in the full check.

- [ ] 3. **Docs and full check** (AC-004.4)
  - `README.md:165`: "8 to 1,024 characters".
  - `grep -rn "12 to 1,024\|12–1,024" src README.md docs` finds nothing outside the feature folders' history.
    - `specs/capabilities/access.md` is left to `sdd-replan` at merge.
    - Earlier feature folders (001, 002) are history and are not edited.
  - Run `bash scripts/check.sh` (full) and record the output.

## Test strategy

| Criterion | Server / unit | Browser (desktop + phone projects) |
|---|---|---|
| AC-004.1 | `test_auth.py`, `test_accounts.py`, `test_cli_accounts.py` (7 refused, 8 accepted, spaces kept, 1,025 refused) | none (CLI only) |
| AC-004.2 | `test_account_routes.py` (API 400 at 7, 200 at 8, 6+ bad ones not counted as guesses) | `account.spec.mjs`: hint, the 8-character happy path on a throwaway member, empty / 7 / 3 spaces / 1,025 / 8 spaces messages, focus, nothing sent |
| AC-004.3 | `test_auth_routes.py` (8-character and 12+ sign-in, 7- and 1,025-character wrong ones counted, empty and 4 KB guards unchanged) | `account.spec.mjs`: sign in with the new 8-character password |
| AC-004.4 | `test_password_limits.py` (drift on both bounds, hint, no literal bounds in `passwordProblem()`) | none |

About 4 browser test changes, all in the existing `account.spec.mjs`. Touch and keyboard ergonomics are unchanged and already covered there.

## Risks and stop points

- **Stop and ask** if any task seems to need a change to the following. The spec says they are unchanged.
  - `gate.py` sign-in handling, `verify_password()`, `GuessLimiter`, sessions or the 4 KB cap
  - the order in which `POST /api/account/password` checks the new password before the current one
- **Stop and ask** if a test outside this list fails because it assumed 12. It may encode a rule the spec missed.
- Risk: changing `password.js` changes its cache version (`test_static_versions.py`). That is expected and handled automatically. Don't hand-edit version strings.
- Risk: a wording or order mismatch between the client and the server. The drift test doesn't cover it, so the e2e test asserts the exact texts, and the client follows the server's order (length, then spaces).
- Live service: `readcast.service` runs from the `master` working tree. Build only in a worktree on `feat/004-shorter-passwords`, never on `master`.

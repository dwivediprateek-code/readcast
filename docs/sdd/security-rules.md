# Security review checklist

Model-agnostic security checklist for `sdd-validate` (Neon and backup reviewers) and `sdd-bugfix`. Free, enforced on every auth, data or multi-user change without relying on any paid editor plugin.

## 1. Authentication & sessions

- **Default-deny routes:** Every non-public route enforces authentication centrally (verified by an automated every-route test).
- **Session cookies:** `HttpOnly`, `Secure`, `SameSite=Lax` (or `Strict`), rotated on sign-in/password change, invalidated server-side on sign-out and password reset.
- **Password handling:** Strong slow hash (Argon2id or scrypt/bcrypt with modern cost), constant-time comparison, no password echo or length leaks.
- **Reset & invite tokens:** Cryptographically random (≥128 bits), stored hashed in DB, single-use, short expiry, invalidated on use, and never leaked in logs or Referer headers.

## 2. Authorization & tenant isolation (highest priority)

- **Enforce at the database layer:** Multi-user apps enforce account/tenant isolation in the database (e.g. Postgres RLS / scoped `withAccount` wrapper) — never rely solely on remembering `WHERE account_id = $1`.
- **Cross-account test:** Every new table and route has a test proving Account B cannot read, mutate, delete or detect the existence of Account A's records (missing and foreign records return the same 404).
- **Cross-tab & offline isolation:** Signing out or switching accounts clears device caches, IndexedDB copies and queued writes belonging to the previous account, and prevents stale tabs from writing back old data.

## 3. Input, output & transport safety

- **Validate at every boundary:** Parse and constrain request bodies, params and query strings with explicit schemas and length/range limits; reject unexpected fields.
- **SQL & injection:** Parameterized queries only — zero string interpolation into SQL, shell commands or HTML (`dangerouslySetInnerHTML` forbidden).
- **Origin / CSRF protection:** Mutating endpoints reject cross-origin requests or require CSRF protection matching the app's own origin.
- **No open redirects or SSRF:** Never redirect to or fetch unvalidated user-supplied URLs.

## 4. Privacy, logs & supply chain

- **Zero PII or secrets in logs:** Logs record route, status, timing and opaque IDs — never user text, notes, names, emails, passwords, cookies, tokens or raw request bodies (proven by a log test).
- **Error responses:** Never leak stack traces, SQL errors, internal IDs or whether an email/record exists on another account.
- **Secrets & dependencies:** No secrets in repo or client bundle (enforced by secret scan); `npm audit` clean of high/critical issues; new dependencies vetted and pinned.

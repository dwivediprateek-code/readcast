# Nuance radar: master list

`spec-interview` uses this in Pass 3 to write `specs/nuance-radar.md` for the product's stack and domain.
Never show the owner the whole list. Raise only what applies, as a question or a logged default.

- **Data:** ID strategy, migrations, enum evolution, soft delete and audit fields, money as integer minor units or decimal, UTC storage and time zones, Unicode
- **Access:** authorization model, tenancy, account deletion
- **Contracts:** API versioning, error shape, pagination, idempotency
- **Reliability:** retries, timeouts, race conditions, background jobs, third-party outages
- **Privacy and security:** PII, retention, consent, secrets, OWASP Top 10, supply chain
- **Observability:** structured logs, correlation IDs, error tracking, "how would we know it's broken?"
- **Performance and cost:** N+1 queries, caching, rate limits, cost per request
- **Operability:** configuration, feature flags, rollback, backups
- **UX states:** empty, loading, error, offline, accessibility
- **Maintainability:** test seams, naming, module boundaries
- **AI:** evals, non-determinism, prompt injection, cost guardrails

## Pre-mortem

"It's 6 months after launch and this product had a serious incident or needed a painful rewrite. What are the three most likely causes?"
Turn each cause into a question or a logged default.

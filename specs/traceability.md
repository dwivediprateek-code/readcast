# Traceability

Every requirement reaches a test, and every test traces back to a requirement. No orphans either way.
Tests are filled in by `sdd-plan` and `sdd-implement`. R-001 to R-006 predate the workflow and have no criteria yet.

| Requirement | Feature | Acceptance criterion | Test | Status |
|---|---|---|---|---|
| R-007 | 001-user-login | AC-001.1 | `tests/test_auth_routes.py`, `e2e/signin.spec.mjs` | Validated |
| R-007 | 001-user-login | AC-001.2 | `tests/test_auth_routes.py`, `e2e/signin.spec.mjs` | Validated |
| R-007 | 001-user-login | AC-001.3 | `tests/test_auth.py`, `tests/test_auth_routes.py`, `e2e/signin.spec.mjs` | Validated |
| R-007 | 001-user-login | AC-001.4 | `tests/test_auth_routes.py`, `e2e/account.spec.mjs` | Validated |
| R-005, R-007 | 001-user-login | AC-001.5 | `tests/test_feed_routes.py`, `tests/test_phase35.py`, `e2e/account.spec.mjs` | Validated |
| R-007 | 001-user-login | AC-001.6 | `tests/test_auth.py`, `tests/test_auth_routes.py`, `e2e/signin.spec.mjs`, `e2e/account.spec.mjs` | Validated |
| R-008 | 002-multi-user | AC-002.1 | (planned) | Approved |
| R-007, R-008 | 002-multi-user | AC-002.2 | (planned) | Approved |
| R-008 | 002-multi-user | AC-002.3 | (planned) | Approved |
| R-007, R-008 | 002-multi-user | AC-002.4 | (planned) | Approved |
| R-008 | 002-multi-user | AC-002.5 | (planned) | Approved |
| R-007 | 002-multi-user | AC-002.6 | (planned) | Approved |
| R-008 | 002-multi-user | AC-002.7 | (planned) | Approved |

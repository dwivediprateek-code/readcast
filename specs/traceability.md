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
| R-008 | 002-multi-user | AC-002.1 | `tests/test_accounts.py`, `tests/test_cli_accounts.py`, `tests/test_auth.py` | Validated |
| R-007, R-008 | 002-multi-user | AC-002.2 | `tests/test_account_routes.py`, `e2e/signin.spec.mjs` | Validated |
| R-008 | 002-multi-user | AC-002.3 | `tests/test_isolation_routes.py`, `tests/test_member_errors.py` | Validated |
| R-007, R-008 | 002-multi-user | AC-002.4 | `tests/test_feed_routes.py`, `e2e/account.spec.mjs` | Validated |
| R-008 | 002-multi-user | AC-002.5 | `tests/test_limits.py`, `e2e/members.spec.mjs` | Validated |
| R-007 | 002-multi-user | AC-002.6 | `tests/test_account_routes.py`, `e2e/account.spec.mjs` | Validated |
| R-008 | 002-multi-user | AC-002.7 | `tests/test_migrate.py` | Validated |
| R-009 | 003-share-episode | AC-003.1 | `tests/test_share_routes.py`, `tests/test_shares.py`, `tests/test_auth_routes.py`, `tests/test_isolation_routes.py`, `e2e/share-dialog.spec.mjs` | Done |
| R-009, R-007 | 003-share-episode | AC-003.2 | `tests/test_share_routes.py`, `tests/test_share_isolation.py`, `tests/test_share_hardening.py`, `e2e/share-page.spec.mjs`, `e2e/listen.spec.mjs` | Done |
| R-009, R-007 | 003-share-episode | AC-003.3 | `tests/test_share_routes.py`, `tests/test_shares.py`, `tests/test_share_isolation.py`, `e2e/share-dialog.spec.mjs`, `e2e/share-page.spec.mjs` | Done |
| R-009 | 003-share-episode | AC-003.4 | `tests/test_takes.py`, `tests/test_share_routes.py`, `e2e/share-page.spec.mjs` | Done |
| R-009 | 003-share-episode | AC-003.5 | `tests/test_cli_accounts.py`, `tests/test_migrate.py`, `e2e/share-dialog.spec.mjs` | Done |
| R-007, R-008 | 004-shorter-passwords | AC-004.1 | `tests/test_auth.py`, `tests/test_accounts.py`, `tests/test_cli_accounts.py` | Done |
| R-007, R-008 | 004-shorter-passwords | AC-004.2 | `tests/test_account_routes.py`, `e2e/account.spec.mjs` | Done |
| R-007 | 004-shorter-passwords | AC-004.3 | `tests/test_auth_routes.py`, `e2e/account.spec.mjs` | Done |
| R-007, R-008 | 004-shorter-passwords | AC-004.4 | `tests/test_password_limits.py` | Done |
| R-002 | 005-focus-topics | AC-005.1 | `tests/test_topics.py`, `tests/test_topics_routes.py`, `e2e/topics.spec.mjs` | Done |
| R-002 | 005-focus-topics | AC-005.2 | `tests/test_topics_routes.py`, `e2e/topics.spec.mjs` | Done |
| R-002 | 005-focus-topics | AC-005.3 | `tests/test_prompt_golden.py`, `tests/test_topics.py`, `tests/test_topics_routes.py` | Done |
| R-002 | 005-focus-topics | AC-005.4 | `e2e/topics.spec.mjs` | Done |
| R-002 | 005-focus-topics | AC-005.5 | `tests/test_topics.py`, `tests/test_topics_routes.py`, `e2e/topics.spec.mjs` | Done |
| R-009 | 006-listen-stats | AC-006.1 | `tests/test_share_routes.py` (`StatsTests`), `e2e/share-dialog.spec.mjs` | Done |
| R-009 | 006-listen-stats | AC-006.2 | `e2e/share-page.spec.mjs` | Done |
| R-009, R-007 | 006-listen-stats | AC-006.3 | `tests/test_listen_routes.py`, `tests/test_auth_routes.py`, `tests/test_isolation_routes.py`, `tests/test_share_isolation.py` | Done |
| R-009 | 006-listen-stats | AC-006.4 | `tests/test_listens.py`, `tests/test_listens_load.py`, `tests/test_listen_routes.py` | Done |
| R-009 | 006-listen-stats | AC-006.5 | `tests/test_listens.py`, `tests/test_listen_routes.py`, `tests/test_share_routes.py` | Done |
| R-004 | 007-safe-script-saves | AC-007.1 | `tests/test_script_saves.py`, `e2e/safe-saves.spec.mjs` | Validated |
| R-004 | 007-safe-script-saves | AC-007.2 | `e2e/safe-saves.spec.mjs` | Validated |
| R-004 | 007-safe-script-saves | AC-007.3 | `tests/test_script_saves.py`, `e2e/safe-saves.spec.mjs` | Validated |
| R-004 | 007-safe-script-saves | AC-007.4 | `tests/test_script_saves.py`, `e2e/safe-saves.spec.mjs` | Validated |
| R-004 | 007-safe-script-saves | AC-007.5 | `e2e/safe-saves.spec.mjs` | Validated |
| R-004 | 007-safe-script-saves | AC-007.6 | `tests/test_script_saves.py` | Validated |

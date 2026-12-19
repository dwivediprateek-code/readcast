"""Run a test as one account, for tests that call the store directly. Episode files live in per-account folders now."""

import os

from pdf_podcast import store

ACCOUNT = "0" * 16


def enter_account(testcase, account_id=ACCOUNT):
    """For the rest of this test, act as this account, and make its folder. PDF_PODCAST_HOME must already point at a temp folder."""
    if not os.environ.get("PDF_PODCAST_HOME"):
        raise RuntimeError("Set PDF_PODCAST_HOME to a temp folder first; tests must not write into the repository.")
    token = store.current_account.set(account_id)
    testcase.addCleanup(store.current_account.reset, token)
    store.ensure_account_root(account_id)
    return account_id

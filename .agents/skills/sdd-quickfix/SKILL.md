---
name: sdd-quickfix
description: Make a small Fast Lane change without a spec. Use only for typos and copy, visual tweaks with no behaviour change, adding tests, or patch-level dependency bumps.
---

# Fast Lane

## 1. Check eligibility

It must be one of:

- a typo or copy change
- a visual tweak with no behaviour change
- added tests with no change to product code
- a patch-level dependency bump

It must also touch none of: data or migrations, permissions, auth, payments, PII, secrets, an API contract, a business rule, or a new dependency.

Say the result in one line. If anything fails or you are unsure, switch to `spec-feature`.

## 2. Do it

1. Work on a `fix/`, `chore/` or `docs/` branch.
2. Make only the change that was asked for. Mention other problems instead of fixing them.
3. Run `bash scripts/check.sh`. If the change is visible, look at it at phone and desktop size.
4. Commit with a Conventional Commit. No `Spec:` trailer is needed.

If the change grows beyond the list above, stop and switch to `spec-feature`.

## 3. Report

What changed, the check output, and how to see it.

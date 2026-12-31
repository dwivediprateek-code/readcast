# Test rules

Read before writing or reviewing a test. Ideas adapted from mattpocock/skills (MIT): `tdd`, `codebase-design`.

## Where tests go

- **Test at the seam the plan names.** A seam is the public surface a caller uses: a function's inputs and result, an API route, a screen. `plan.md` names each task's test file; test behaviour through that surface, never private helpers or internal state.
- **One behaviour per test, named like a rule:** "a guest can't see another family's lunches", not "calls filterByOwner".
- **Verify through the interface.** After `createLunch`, read it back with `getLunch`, not with a raw database query.

## What makes a test worth keeping

- **Independent expected values.** Assert a known literal, a worked example or the spec's number (`toBe(15)`), never a value recomputed the way the code computes it. A test that recomputes passes by construction.
- **Fake only what sits outside the app:** other services, email, payment, the clock, randomness. Use the real database or its local stand-in. Your own modules stay real.
- **Fakes behave like the real thing.** Take a fake's replies from the service's docs, types or a recorded response, so the test can't pass against behaviour that doesn't exist.
- **Wait for a state, never for time.** Wait for an element, a response or an event. A fixed sleep (`waitForTimeout`, `time.sleep`) is flaky under load and slow when idle; `check.sh` counts them and fails on new ones. Two exceptions, each marked on its line with `wait-ok:` and the reason: a fake's delay that imitates a slow network, and a short window that proves something does *not* happen (no second request, no late redraw).
- **Survives a refactor.** If a test breaks when behaviour hasn't changed, it is testing the inside: rewrite it at the seam.

## The loop

- **Red, then green.** Write one failing test, watch it fail for the right reason, write the least code that passes. Then the next test. Writing all tests first tests imagined behaviour.
- **Replace, don't layer.** When code is reorganised behind a new seam, move its tests to that seam and delete the old ones in the same commit.

## Never removed without the owner's yes

Screenshot comparisons, phone and desktop checks, accessibility checks, and any test for a path that can lose or leak data.

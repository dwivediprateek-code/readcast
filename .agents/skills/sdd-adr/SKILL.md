---
name: sdd-adr
description: Record an architecture or product decision that is expensive to reverse. Use when a one-way door is decided, a decision is reversed, or the owner says "record this decision".
---

# Record a decision

1. Write an ADR only if reversing it later would be expensive, such as data model, tenancy, auth, vendor, language or public API. Put smaller choices in `specs/interview/decision-log.md`.
2. Check `docs/adr/` for an existing ADR on the topic. If this replaces one, mark the old one `Superseded by NNNN` and leave the rest of it as it is.
3. Copy `docs/sdd/templates/adr.md` to `docs/adr/NNNN-slug.md` with the next number, starting at 0001.
4. Fill it in from what was actually discussed. Name the rejected alternatives and the real reasons. If you don't know why, ask.
5. Status is `Accepted` only if the owner decided. Otherwise use `Proposed` and ask.
6. Link it from the decision log and from the spec section it affects.

Keep it under one page.

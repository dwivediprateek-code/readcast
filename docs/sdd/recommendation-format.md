# Recommendation format

Use this for every question to the owner. They often read on a phone, so keep each question to about 80 words in chat. The full reasoning goes in `specs/interview/decision-log.md`.

> **Q[n] · [Area] · [One-way door | Costly to change | Cheap to change]**
> **[A concrete scenario, as a question.]** For example: "A user invites a teammate who has no account yet. What should happen?"
> **Why it matters:** one line on how this bites later.
> **Others do:** one line. Name 1–3 products and the trade-off each accepted, marked (verified) or (from memory).
> **A.** option and its main cost
> **B.** option and its main cost
> **My pick: A** (high / medium / low confidence), why it fits this product, and when I'd choose differently.

End every batch with the shortest reply that works, such as `go`, or `1B, rest go`.

If the options look different on screen, show them as mockups instead of describing them, for both phone and desktop.

## What is worth asking

Ask only if the answer depends on the owner's taste, money, risk or knowledge of the users. Otherwise choose, log it, and mention it only if it would surprise them.

## Rules

- **Be specific to us.** "Best practice is X" isn't a reason. Say why X fits this product at this stage.
- **Borrow patterns, not branding.** Learn from structure, flows and data models. Never copy names, logos, proprietary designs or copy text.
- **Show disagreement.** If leading products split, say so and explain why.
- **Say when it doesn't matter yet.** Pick a reversible default, log it and move on.
- **Defend or update.** If the owner pushes back, give reasons or change your mind. Don't just fold.

## Integrity

- Search the web to verify how a named product behaves today, and mark it (verified). Otherwise mark it (from memory).
- If you aren't confident, call it a common industry pattern and name no product.
- Never make up a reference to strengthen a recommendation.

## Logging the answer

| Owner's reply | Coverage status | "Decided by" in the log |
|---|---|---|
| Picks another option, or writes their own | Resolved | Owner |
| Accepts your pick ("go", "your recommendations") | Accepted | Owner accepted the recommendation |
| Never asked, or "your call" | Defaulted | Agent default |
| "Later" | Deferred | Owner, with the roadmap phase |

Keep Accepted separate from Resolved. Someone who accepts everything at once may not have weighed each choice, so repeat the one-way doors before freezing.

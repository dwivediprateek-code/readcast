---
name: spec-review
description: Independent ambiguity and gap review of a product or feature spec by a different AI model. Use before freezing the product spec or approving a risky feature spec, or when asked to "review the spec" or "find gaps".
---

# Spec review

The reviewer must be a different model family from the one that wrote the spec. A second account with the same model does not count.

## Steps

1. Take the reviewer from `docs/sdd/models.md`, and confirm with `orchestrator_capabilities` that it is available. If it fails, follow the backup rule there. If no other family is available, offer a same-model review and label it as not independent.
2. Call `delegate_task` with `role: "review"`, that `target`, and the brief below. Give file paths, not a summary of the spec, and leave out your own opinion of it.
3. When the result arrives, check each finding against the spec yourself. Drop the wrong ones and say why.
4. Turn each remaining finding into a question in the format in `docs/sdd/recommendation-format.md`, or into a logged default. Update the spec and `specs/interview/decision-log.md`.
5. For another round, start a new `delegate_task` with the updated files and how earlier findings were handled. Stop when nothing material is left.

## Brief

> You are a skeptical staff engineer. Read these files: (paths). Do not edit anything.
> Could two good engineering teams build meaningfully different products from this spec?
> List every ambiguity, gap, contradiction and unstated assumption. For each, give the file and section, two plausible readings, what goes wrong if the team picks the wrong one, and a severity (blocks build / costly later / minor).
> Don't suggest new features. If something is fine, leave it out.

## Report

Reviewer model, number of findings, what changed, and what still needs the owner.

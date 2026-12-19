# Area name

Covers: one line on which part of the product this is
Last changed by: NNN-slug

How this part of the product behaves today. Read this, not old feature folders, to learn current behaviour. Feature folders keep the history; this file keeps the present.

`sdd-replan` updates it when a feature is merged: new rules are added, changed rules rewritten, removed rules deleted. Each rule names every criterion that still shapes it, oldest first. `scripts/check-specs.mjs` fails if a Done feature's criterion appears in no capability file, or if a named criterion doesn't exist.

## Rules

### Rule name

One to three plain sentences: what a person can do and what the product guarantees, on phone and desktop.

From: AC-NNN.1, AC-NNN.4

## Not in this area

Optional. Behaviour people might expect here, and the file that holds it.

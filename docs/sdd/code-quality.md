# Code quality review

Part of Lens A in `sdd-validate`. Adapted from mattpocock/skills (MIT): `code-review`.

Report these as their own list, apart from bugs, security and spec findings. Each is a judgement call to quote and explain ("possible duplicated logic"), never an automatic fail. `specs/conventions.md` wins where it says otherwise, and skip whatever lint already enforces.

- **Unclear name:** a name that doesn't say what it does or holds, or isn't the `specs/glossary.md` word. Rename it.
- **Duplicated logic:** the same shape in two places in the change. Share it.
- **Reaches into another module:** a function using another object's data more than its own. Move it to that data.
- **Values that travel together:** the same few fields passed around as a group. Make them one type.
- **A string standing in for a concept:** a raw string or number for something with rules. Give it a small type.
- **The same switch twice:** the same `if`/`switch` on the same kind in several places. One map or one function.
- **One change, many files:** a small change needed edits scattered across files. Gather what changes together.
- **One file, many reasons:** a file edited for unrelated reasons. Split it.
- **Built for later:** options, layers or hooks the spec doesn't need. Remove them. A layer between parts earns its place only when two real versions sit behind it (the real one and a test one).
- **Long chains:** `a.b().c().d()` the caller shouldn't know about. Hide the walk.
- **Pass-through:** a function or module that only hands work on. Call the real one.

## Spec findings, a separate list

- criteria missing or only partly built
- behaviour nobody asked for
- criteria that look built but wrong

Quote the criterion for each.

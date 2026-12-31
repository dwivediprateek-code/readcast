#!/usr/bin/env bash
# Prints the next step of the workflow, worked out from the status lines in specs/.
# The "next" skill acts on it. It only reads files and git history, and changes nothing.
# Output: step, feature, branch, reason, one "key: value" per line.
set -euo pipefail
cd "$(git rev-parse --show-toplevel)"

say() { printf 'step: %s\nfeature: %s\nbranch: %s\nreason: %s\n' "$1" "${2:--}" "${3:--}" "$4"; exit 0; }
status_of() { sed -nE 's/^Status:[[:space:]]*([A-Za-z]+).*$/\1/p' | head -n 1; }

# sdd-init.sh exists only in the master kit, never in a product.
[ -f scripts/sdd-init.sh ] && say new-product - - "this is the master kit, so next means starting a new product"

main=main
git show-ref -q --verify refs/heads/main || main=master

# Finished work can sit on a branch that is not merged yet, so read that version when it is ahead.
# Uncommitted edits in the current checkout win for whatever branch is checked out here.
here="$(git symbolic-ref --quiet --short HEAD || true)"
read_file() { # ref path
  if [ "$1" = "$here" ]; then cat "$2" 2>/dev/null || true; else git show "$1:$2" 2>/dev/null || true; fi
}
ahead() { # true when the branch exists and has commits main lacks
  git show-ref -q --verify "refs/heads/$1" && ! git merge-base --is-ancestor "$1" "$main" 2>/dev/null
}

product=""
for ref in "$main" "$here"; do
  [ -n "$ref" ] || continue
  product="$(read_file "$ref" specs/product/spec.md | status_of)"
  [ "$product" = Frozen ] && break
done
[ "$product" = Frozen ] || say spec-interview - - "the product spec is ${product:-not started}"

if ahead chore/foundation; then say sdd-foundation - chore/foundation "the foundation is started but not merged"; fi
[ -n "$(read_file "$main" scripts/project-checks.sh)" ] || say sdd-foundation - chore/foundation "the project checks do not exist yet"

# Roadmap order first, then any feature folder the roadmap does not mention.
features="$( { read_file "$main" specs/roadmap.md | grep -oE '\b[0-9]{3}-[a-z0-9]+(-[a-z0-9]+)*' || true
               git ls-tree -d --name-only "$main" specs/features/ | sed 's|.*/||' | sort
               if [ "$here" = "$main" ] && [ -d specs/features ]; then ls specs/features | sort; fi
             } | awk '/^[0-9][0-9][0-9]-/ && !seen[$0]++')"

waiting=""
for f in $features; do
  ref="$main"; ahead "feat/$f" && ref="feat/$f"
  requirements="$(read_file "$ref" "specs/features/$f/requirements.md")"
  [ -n "$requirements" ] || say spec-feature "$f" - "it is on the roadmap but has no spec"
  status="$(status_of <<<"$requirements")"
  # Merged, with only the owner's devices or accounts left to prove it: nothing here for an agent to do.
  # Work on its branch that main lacks still counts, so this looks only at main's version.
  if [ "$ref" = "$main" ] && grep -qE '^Waiting for owner:[[:space:]]*[^[:space:]]' <<<"$requirements"; then
    waiting="$waiting${waiting:+, }$f"; continue
  fi
  plan="$(read_file "$ref" "specs/features/$f/plan.md" | status_of)"
  case "$status" in
    Done) [ "$ref" = "$main" ] && continue
          say sdd-replan "$f" "feat/$f" "it is finished but not merged" ;;
    Validated)    say sdd-replan    "$f" "feat/$f" "it is validated and waiting for the owner to accept and merge" ;;
    Implementing)
      if [ -n "$(read_file "$ref" "specs/features/$f/plan.md" | grep -E '^- \[ \]' || true)" ]; then
        say sdd-implement "$f" "feat/$f" "some plan tasks are not ticked"
      fi
      say sdd-validate "$f" "feat/$f" "every plan task is ticked" ;;
    Approved)
      [ "$plan" = Agreed ] && say sdd-implement "$f" "feat/$f" "the spec is approved and the plan is agreed"
      say sdd-plan "$f" - "the spec is approved but the plan is ${plan:-not written}" ;;
    *) say spec-feature "$f" - "its spec is ${status:-missing a status} and needs approval" ;;
  esac
done
[ -z "$waiting" ] || say spec-feature - - "every feature on the roadmap is merged; waiting for the owner: $waiting"
say spec-feature - - "every feature on the roadmap is done"

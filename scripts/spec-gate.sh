#!/usr/bin/env bash
# Spec gate: a feature branch may only carry code once its spec is approved.
#   feat/NNN-slug      needs a frozen product spec, an approved feature spec and an agreed plan
#   main, master, fix/ chore/ docs/ spec/ proto/   pass (Fast Lane, tooling, spec work, look checks)
#   anything else      fails, because the gate cannot tell what the branch is for
#   a feat/ branch that merged another feat/ branch or a proto/ branch fails
set -euo pipefail
cd "$(git rev-parse --show-toplevel)"

branch="${GITHUB_HEAD_REF:-$(git symbolic-ref --quiet --short HEAD || true)}"
branch="${branch:-${GITHUB_REF_NAME:-}}"

fail() { echo "spec-gate: FAIL: $*" >&2; exit 1; }

# Reads the first "Status: Word" line of a spec file.
status_of() { sed -nE 's/^Status:[[:space:]]*([A-Za-z]+).*$/\1/p' "$1" | head -n 1; }

case "$branch" in
  main|master|fix/*|chore/*|docs/*|spec/*|proto/*)
    echo "spec-gate: ok ($branch needs no feature spec)"; exit 0 ;;
  feat/*) ;;
  "") fail "detached HEAD, so the branch is unknown" ;;
  *) fail "unrecognised branch '$branch'. Rename it: git branch -m feat/NNN-slug (or fix/, chore/, docs/, spec/, proto/)" ;;
esac

slug="${branch#feat/}"

# A feature branch takes in only the main branch, never another feature's branch: that ties two
# features together, so neither can be checked, merged or dropped alone. Nor a look check's throwaway code.
base=main; git rev-parse -q --verify main >/dev/null || base=master
other="$(git log "$base..HEAD" --merges --format=%s 2>/dev/null | grep -E "^Merge branch '(feat|proto)/" | grep -vF "'$branch'" | head -n 1 || true)"
[ -z "$other" ] || fail "this branch merged a branch it shouldn't ($other). Merge only $base into it: wait for another feature to reach $base, and rebuild a picked look instead of merging it"
[[ "$slug" =~ ^[0-9]{3}-[a-z0-9]+(-[a-z0-9]+)*$ ]] || fail "branch must look like feat/007-short-slug, got '$branch'"

product=specs/product/spec.md
[ -f "$product" ] || fail "$product is missing. Run the spec-interview skill first"
[ "$(status_of "$product")" = Frozen ] || fail "$product is not 'Status: Frozen'"

dir="specs/features/$slug"
for f in requirements.md plan.md validation.md; do
  [ -f "$dir/$f" ] || fail "$dir/$f is missing"
done

status="$(status_of "$dir/requirements.md")"
grep -qE '^Devices:[[:space:]]*[A-Za-z]' "$dir/requirements.md" \
  || fail "$dir/requirements.md has no 'Devices:' line (phone, desktop / phone / desktop / none)"
[ "$(status_of "$dir/plan.md")" = Agreed ] || fail "$dir/plan.md is not 'Status: Agreed'"
case "$status" in
  Approved|Implementing|Validated|Done) echo "spec-gate: ok ($slug is $status)" ;;
  *) fail "$dir/requirements.md has status '${status:-none}', needs Approved" ;;
esac

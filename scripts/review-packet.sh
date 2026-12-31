#!/usr/bin/env bash
# One short summary of a feature branch for reviewers and record keeping, so they start from facts
# instead of exploring: commits, changed files, and which test files name each acceptance criterion.
# Usage: bash scripts/review-packet.sh [NNN]     (defaults to the NNN in a feat/NNN-slug branch)
set -euo pipefail
cd "$(git rev-parse --show-toplevel)"

branch="$(git symbolic-ref --quiet --short HEAD || git rev-parse --short HEAD)"
nnn="${1:-$(sed -nE 's#^feat/([0-9]{3})-.*#\1#p' <<<"$branch")}"
base=main; git rev-parse --verify -q main >/dev/null || base=master

echo "# Review packet: $branch against $base"
echo
echo "Commits: $(git rev-list --count --no-merges "$base"..HEAD) ($(git log --no-merges --format=%s "$base"..HEAD | grep -c '^fix' || true) fixes)"
echo
echo "## Changed files"
echo '```'
git diff --stat=100 "$base"...HEAD | tail -40
echo '```'

[ -n "$nnn" ] || { echo; echo "(No feature number: pass NNN for the criteria table.)"; exit 0; }
dir="$(ls -d specs/features/"$nnn"-*/ 2>/dev/null | head -1)"
[ -n "$dir" ] || { echo "review-packet: no specs/features/$nnn-*" >&2; exit 2; }

echo
echo "## Status"
for f in requirements.md plan.md validation.md; do
  s="$( [ -f "$dir$f" ] && sed -nE 's/^Status: *//p' "$dir$f" | head -1 || true)"
  if [ -n "$s" ]; then echo "- $f: $s"; fi
done

echo
echo "## Acceptance criteria and the tests that name them"
echo
echo "| Criterion | Test files |"
echo "|---|---|"
mapfile -t tests < <(git ls-files | grep -E '\.(test|spec)\.[cm]?[jt]sx?$|(^|/)test_[^/]*\.py$|_test\.py$' || true)
missing=0
while IFS= read -r line; do
  id="$(grep -oE 'AC-[0-9]{3}\.[0-9]+' <<<"$line")"
  title="$(sed -E 's/^### AC-[0-9]{3}\.[0-9]+ *//' <<<"$line")"
  # AC-011.1 must not match AC-011.10
  files="$( [ "${#tests[@]}" = 0 ] || grep -lE "${id//./\\.}([^0-9]|$)" -- "${tests[@]}" 2>/dev/null | tr '\n' ' ' || true)"
  if [ -z "$files" ]; then files="**none**"; missing=$((missing + 1)); fi
  echo "| $id $title | $files |"
done < <(grep -E '^### AC-[0-9]{3}\.[0-9]+' "$dir/requirements.md")
echo
echo "Criteria with no test naming them: $missing (each needs a test or a device check in validation.md)."

if [ -f "$dir/validation.md" ]; then
  echo
  echo "## Not verified (from validation.md)"
  sed -n '/^## Not verified/,/^## /p' "$dir/validation.md" | sed '1d;/^## /d' | head -20
fi

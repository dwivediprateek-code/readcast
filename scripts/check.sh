#!/usr/bin/env bash
# The single check command. People, agents, hooks and CI all run this.
# Usage:
#   bash scripts/check.sh                       full check (validation, merge with conflicts, CI)
#   bash scripts/check.sh --fast                static checks only: spec format, fixed waits in tests, lint, types, boundaries, secrets (~10s)
#   bash scripts/check.sh --feature <paths...>  --fast plus only the test files named (per-task during build)
# Stack checks belong in scripts/project-checks.sh, which sdd-foundation writes for the chosen stack.
set -euo pipefail
cd "$(git rev-parse --show-toplevel)"

# Each checkout gets its own pair of test ports, so two full checks at once (a build in a worktree
# and planning in the main checkout) never start servers on the same port. Test configs read
# TEST_PORT and TEST_PORT_2; set them yourself to override.
if [ -z "${TEST_PORT:-}" ]; then
  sum="$(pwd -P | cksum | cut -d' ' -f1)"
  export TEST_PORT=$((20000 + (sum % 4000) * 2))
fi
export TEST_PORT_2="${TEST_PORT_2:-$((TEST_PORT + 1))}"

# Only one full check at a time on this computer. Browser suites fill every core, and two at once
# make tests time out for no reason of their own. --fast and --feature never wait.
case "${1:-}" in
  --fast|--feature) ;;
  *)
    if command -v flock >/dev/null && [ -z "${CI:-}" ]; then
      lock="${XDG_RUNTIME_DIR:-/tmp}/sdd-full-check.lock"
      me="$(pwd -P) (process $$, since $(date +%H:%M))"
      exec 9>>"$lock"   # append: opening it must not wipe the name of the check that holds it
      if ! flock -n 9; then
        # It writes its name just after taking the lock, so give it a moment.
        for _ in 1 2 3 4 5 6 7 8 9 10; do holder="$(cat "$lock")"; [ -z "$holder" ] || break; sleep 0.05; done
        echo "check: another full check is running, waiting for it to finish: ${holder:-just started}"
        flock 9
      fi
      echo "$me" >"$lock"
      trap ': >"$lock"' EXIT
    fi ;;
esac

bash scripts/spec-gate.sh
if command -v node >/dev/null; then
  node scripts/check-specs.mjs 9>&-
  node scripts/check-test-waits.mjs 9>&-
fi

if [ -f scripts/project-checks.sh ]; then
  bash scripts/project-checks.sh "$@" 9>&-   # children never hold the queue
  echo "check: ok"
  exit 0
fi

branch="${GITHUB_HEAD_REF:-$(git symbolic-ref --quiet --short HEAD || true)}"
if [[ "$branch" == feat/* ]]; then
  echo "check: FAIL: scripts/project-checks.sh is missing. Run the sdd-foundation skill before building features" >&2
  exit 1
fi
echo "check: spec gate only. No lint, type or test checks exist yet (sdd-foundation adds them)"

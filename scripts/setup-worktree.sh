#!/usr/bin/env bash
# Runs when T3 Code creates a worktree (see t3.json). Safe to run again.
set -euo pipefail
cd "${T3CODE_WORKTREE_PATH:-$(git rev-parse --show-toplevel)}"

if [ -f .env.example ] && [ ! -e .env ]; then
  if git check-ignore -q .env; then
    cp .env.example .env
    echo "setup: created .env from .env.example. Fill in any real values yourself"
  else
    echo "setup: did not create .env because git does not ignore it. Add .env to .gitignore first" >&2
  fi
fi

found=0
if   [ -f pnpm-lock.yaml ];              then found=1; pnpm install --frozen-lockfile
elif [ -f bun.lock ] || [ -f bun.lockb ]; then found=1; bun install --frozen-lockfile
elif [ -f yarn.lock ];                   then found=1; yarn install --immutable
elif [ -f package-lock.json ];           then found=1; npm ci
fi
if [ -f uv.lock ]; then found=1; uv sync --locked; fi

[ "$found" = 1 ] || echo "setup: no lockfile found, nothing to install"
echo "setup: done"

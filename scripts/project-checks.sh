#!/usr/bin/env bash
# Project checks for Readcast (Python + vanilla HTML/CSS/JS).
# Run via scripts/check.sh, which runs spec-gate.sh and check-specs.mjs first.
#   project-checks.sh                       full check (fast checks + full unittest suite + browser tests)
#   project-checks.sh --fast                static checks only: syntax, secrets, tokens, file size
#   project-checks.sh --feature <paths...>  --fast plus only the named unittest files
set -euo pipefail
cd "$(git rev-parse --show-toplevel)"
# The .venv is an editable install of the main checkout's src/. A worktree that shares it would
# otherwise test the main checkout's code, not its own; this folder's src/ comes first.
export PYTHONPATH="$PWD/src${PYTHONPATH:+:$PYTHONPATH}"

PYTHON="${PYTHON:-.venv/bin/python}"
if [ ! -x "$PYTHON" ]; then
  if command -v uv >/dev/null; then
    PYTHON="uv run python"
  else
    PYTHON="python3"
  fi
fi

step() { # name command...
  local name="$1" log status=0; shift
  log="$(mktemp)"
  "$@" >"$log" 2>&1 || status=$?
  if [ "$status" = 0 ]; then
    echo "  ok    $name"
    rm -f "$log"
  else
    local saved="test-results/check-logs/$(tr -c 'a-z0-9\n' '-' <<<"$name" | tr -s '-').log"
    mkdir -p test-results/check-logs; mv "$log" "$saved"
    echo "  FAIL  $name (full log: $saved)"
    tail -40 "$saved"
  fi
  return "$status"
}

ratchet_step() { # name command...
  local name="$1" out status=0; shift
  out="$("$@" 2>&1)" || status=$?
  if [ "$status" = 0 ]; then
    echo "  ok    $name"
    case "$out" in *"better than the baseline"*) echo "        ${out#*; }" ;; esac
  else
    echo "  FAIL  $name"; echo "$out"
  fi
  return "$status"
}

check_python_syntax() {
  $PYTHON -c '
import pathlib, py_compile, sys
files = sorted(list(pathlib.Path("src").rglob("*.py")) + list(pathlib.Path("tests").rglob("*.py")))
for f in files:
    py_compile.compile(str(f), doraise=True)
print(f"Compiled {len(files)} Python files cleanly.")
'
}

check_secrets() {
  $PYTHON -c '
import pathlib, re, subprocess, sys
patterns = [
    ("Private key", re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH |DSA )?PRIVATE KEY-----")),
    ("GitHub token", re.compile(r"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{20,}\b")),
    ("OpenAI/Anthropic key", re.compile(r"\bsk-(?:proj-|ant-)?[A-Za-z0-9_-]{24,}\b")),
    ("AWS access key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("OpenCode token", re.compile(r"\boc_sk_[A-Za-z0-9_-]{16,}\b")),
]
out = subprocess.check_output(["git", "ls-files", "-z", "-co", "--exclude-standard"])
hits = []
for raw in out.split(b"\0"):
    if not raw:
        continue
    p = pathlib.Path(raw.decode())
    if not p.is_file() or p.suffix in {".png", ".jpg", ".woff2", ".ttf", ".flac", ".mp3", ".wav", ".lock"}:
        continue
    try:
        text = p.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        continue
    for label, rx in patterns:
        if rx.search(text):
            hits.append(f"{p}: possible {label}")
if hits:
    print("\n".join(hits))
    sys.exit(1)
print("No secrets found.")
'
}

step "python syntax" check_python_syntax
step "secrets" check_secrets

if command -v node >/dev/null; then
  ratchet_step "look tokens" node scripts/check-tokens.mjs --dir src/pdf_podcast/static --baseline scripts/baselines/tokens.json
  ratchet_step "file size" node scripts/check-file-size.mjs --dir src --max 350 --baseline scripts/baselines/file-size.json
fi

[ "${1:-}" = --fast ] && exit 0

if [ "${1:-}" = --feature ]; then
  shift
  if [ "$#" = 0 ]; then
    echo "checks: --feature requires one or more test file paths" >&2
    exit 2
  fi
  # Python test files run as unit tests; e2e/*.spec.mjs files run as browser tests (phone and both desktops).
  py_tests=() ui_tests=()
  for path in "$@"; do
    case "$path" in *.spec.mjs) ui_tests+=("$path") ;; *) py_tests+=("$path") ;; esac
  done
  [ "${#py_tests[@]}" = 0 ] || step "targeted unit tests" $PYTHON -m unittest "${py_tests[@]}"
  [ "${#ui_tests[@]}" = 0 ] || step "targeted browser tests" npx playwright test "${ui_tests[@]}"
  exit 0
fi

step "unit tests" $PYTHON -m unittest discover -s tests

# Browser tests (phone and desktop). Full run only: not --fast, not --feature.
if [ -f playwright.config.mjs ] && command -v node >/dev/null; then
  [ -d node_modules ] || npm install --no-audit --no-fund --ignore-scripts >/dev/null 2>&1
  step "browser tests" npx playwright test
fi

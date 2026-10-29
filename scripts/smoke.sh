#!/usr/bin/env bash
#
# Keyless smoke test: run every example's CLI entry point with NO API keys and
# assert it exits 0.
#
# This is the executable form of the repo's central invariant: every example
# runs end-to-end offline, because each LLM touchpoint falls back to
# deterministic output when no key is present. If an example only works with a
# key, it fails here.
#
# The API-key variables are actively unset (not merely "assumed absent"), so a
# developer with a populated shell or a sourced .env gets the same result as CI.
#
# stdin is closed for every entry point (< /dev/null), so an example that reads
# from the terminal when stdin is interactive (or from an open pipe) sees EOF
# at once and takes its default path, instead of waiting until the timeout. The script
# therefore gives the same result from a terminal, a pipe or CI.
#
# Usage:
#   ./scripts/smoke.sh            # all examples
#   ./scripts/smoke.sh ch11 ch12  # only examples whose path matches a filter
#
# Exit status: 0 if every entry point exited 0, 1 otherwise.

set -uo pipefail

cd "$(dirname "$0")/.." || exit 1

# Per-example timeout. The slowest entry points spawn an MCP server subprocess.
TIMEOUT="${SMOKE_TIMEOUT:-120}"

# Cleared for every run so the offline path is what actually gets exercised.
KEY_VARS=(
  ANTHROPIC_API_KEY OPENAI_API_KEY OPENROUTER_API_KEY
  GOOGLE_API_KEY GEMINI_API_KEY GOOGLE_GENERATIVE_AI_API_KEY
  TAVILY_API_KEY FIRECRAWL_API_KEY TELEGRAM_BOT_TOKEN
  VITE_OPENAI_API_KEY UPSTREAM_API_KEY
)

pass=0
fail=0
failed_examples=()

for entry in examples/*/*/src/main.py; do
  example="$(dirname "$(dirname "$entry")")"
  label="${example#examples/}"

  # Optional filters: run only examples whose path contains one of the args.
  if [ "$#" -gt 0 ]; then
    matched=0
    for filter in "$@"; do
      case "$label" in *"$filter"*) matched=1 ;; esac
    done
    [ "$matched" -eq 1 ] || continue
  fi

  printf '%-58s ' "$label"

  output=$(env "${KEY_VARS[@]/#/--unset=}" \
    timeout "$TIMEOUT" uv run python "$entry" 2>&1 < /dev/null)
  status=$?

  if [ "$status" -eq 0 ]; then
    printf 'ok\n'
    pass=$((pass + 1))
  else
    if [ "$status" -eq 124 ]; then
      printf 'FAILED (timed out after %ss)\n' "$TIMEOUT"
    else
      printf 'FAILED (exit %s)\n' "$status"
    fi
    # Last few lines are almost always the traceback that matters.
    printf '%s\n' "$output" | tail -15 | sed 's/^/    | /'
    fail=$((fail + 1))
    failed_examples+=("$label")
  fi
done

echo
if [ "$fail" -eq 0 ]; then
  echo "smoke: ${pass} entry point(s) exited 0 with no API keys set."
  exit 0
fi

echo "smoke: ${pass} passed, ${fail} FAILED:"
for label in "${failed_examples[@]}"; do
  echo "  - ${label}"
done
exit 1

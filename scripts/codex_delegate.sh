#!/bin/bash
# Hand an execution task to Codex (via the Claude Code codex plugin) and wait in chunks
# that fit inside one Bash call (< 10 min).
#   codex_delegate.sh run  <brief.md> [--resume]   start a write-capable Codex job, then wait
#   codex_delegate.sh wait <job-id>                keep waiting for a job started earlier
# Prints JOB=<id> and STATUS=<status>; once finished, prints Codex's final message.
# Run from the library root: Codex's writable workspace is the current directory.
set -u
COMPANION="${CODEX_COMPANION:-$(ls -d "${CLAUDE_CONFIG_DIR:-$HOME/.claude}"/plugins/cache/openai-codex/codex/*/scripts/codex-companion.mjs 2>/dev/null | sort -V | tail -1)}"
[ -n "$COMPANION" ] || { echo "codex-companion.mjs not found" >&2; exit 3; }
WAIT_MS=${CODEX_WAIT_MS:-540000}
# Optional per-library defaults (claude_prompts/codex.env, git-ignored): CODEX_MODEL=..., CODEX_EFFORT=...
DEFAULTS="$(dirname "$0")/../claude_prompts/codex.env"
if [ -f "$DEFAULTS" ]; then
  [ -z "${CODEX_MODEL:-}" ] && CODEX_MODEL="$(sed -n 's/^CODEX_MODEL=//p' "$DEFAULTS")"
  [ -z "${CODEX_EFFORT:-}" ] && CODEX_EFFORT="$(sed -n 's/^CODEX_EFFORT=//p' "$DEFAULTS")"
fi

wait_job() {
  local id="$1" status
  node "$COMPANION" status "$id" --wait --timeout-ms "$WAIT_MS" --json > /dev/null 2>&1
  status=$(node "$COMPANION" status "$id" --json 2>/dev/null | python3 -c 'import json,sys; print(json.load(sys.stdin)["job"]["status"])' 2>/dev/null)
  echo "JOB=$id"; echo "STATUS=${status:-unknown}"
  case "$status" in
    completed|failed|cancelled) node "$COMPANION" result "$id" 2>&1 | tail -c 6000 ;;
    *) echo "Still running. Call: scripts/codex_delegate.sh wait $id" ;;
  esac
}

case "${1:-}" in
  run)
    brief="$2"; extra=()
    [ "${3:-}" = "--resume" ] && extra=(--resume-last)
    [ -n "${CODEX_MODEL:-}" ] && extra+=(--model "$CODEX_MODEL")
    [ -n "${CODEX_EFFORT:-}" ] && extra+=(--effort "$CODEX_EFFORT")
    id=$(node "$COMPANION" task --background --write "${extra[@]}" --json "$(cat "$brief")" \
         | python3 -c 'import json,sys; print(json.load(sys.stdin)["jobId"])') || exit 4
    wait_job "$id" ;;
  wait) wait_job "$2" ;;
  *) sed -n 2,7p "$0"; exit 2 ;;
esac

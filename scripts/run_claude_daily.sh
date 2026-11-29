#!/bin/bash
# Three-stage unattended Paper Daily run: Claude thinks, Codex executes, Claude reviews.
#
#   run_claude_daily.sh <library-root> <run-id> [run-brief.md]
#
#   Stage 0 (script, no model) scripts/stage0_patrol.sh          prepare.py + workbench -> codex-reports/00-patrol.md
#                                                                (SKIP_STAGE0=1 skips it, e.g. for a redo of an old paper)
#   Stage A (Claude, fresh)    claude_prompts/stage_a.md         rules, reading, notes, scripts, specs,
#                                                                writes qa/<run>/codex-queue/1x-*.md + handoff.md
#   Stage B (Codex, no Claude) queued briefs 10-79, in order     media, deck, HTML/archive;
#                                                                then make_review_pack.py (script) from review_times.json
#   Stage C (Claude, fresh)    claude_prompts/stage_c.md         review pack -> fix briefs -> verification
#
# Claude is never online while Codex runs a stage-B task, and stage C starts with a small
# context (handoff + reports + review images) instead of everything stage A read.
# The optional run brief (trial constraints, fixed paper, ...) is copied to qa/<run>/run_brief.md.
# Meant to be started by systemd (timer or systemd-run), not from inside a Claude session.
set -u
[ "$#" -ge 2 ] || { echo "Usage: $0 <library-root> <run-id> [brief]" >&2; exit 2; }
CLAUDE_BIN="${CLAUDE_BIN:-claude}"
ROOT="$(realpath "$1")"; RUN="$2"; BRIEF="${3:-}"
RUN_DIR="$ROOT/qa/$RUN"; LOG_DIR="$RUN_DIR/logs"; QUEUE="$RUN_DIR/codex-queue"
mkdir -p "$LOG_DIR" "$QUEUE"
[ -n "$BRIEF" ] && cp "$BRIEF" "$RUN_DIR/run_brief.md"

NODE_BIN="$(ls -d "$HOME"/.nvm/versions/node/*/bin 2>/dev/null | sort -V | tail -1)"
export PATH="$ROOT/.runtime/bin:$NODE_BIN:$HOME/.local/bin:/usr/local/bin:/usr/bin:/bin:$PATH"
export TZ=Asia/Shanghai PYTHONDONTWRITEBYTECODE=1
# Never inherit a parent Claude session's identity.
unset CLAUDECODE CLAUDE_CODE_SESSION_ID CLAUDE_CODE_CHILD_SESSION
cd "$ROOT" || exit 2

event() { echo "{\"stage\":\"$1\",\"event\":\"$2\",\"at\":\"$(date -Iseconds)\"${3:+,$3}}" >> "$LOG_DIR/runner.jsonl"; }

claude_stage() {  # <name> <prompt-template>
  local name="$1" prompt code
  prompt="$(sed -e "s|{{ROOT}}|$ROOT|g" -e "s|{{RUN}}|$RUN|g" -e "s|{{RUN_DIR}}|$RUN_DIR|g" "$2")"
  event "$name" start
  local extra=()
  [ -z "${CLAUDE_SUBCOMMAND:-}" ] || extra+=("$CLAUDE_SUBCOMMAND")
  timeout 3h "$CLAUDE_BIN" "${extra[@]}" -p "$prompt" \
    --permission-mode auto --effort xhigh \
    --output-format stream-json --verbose \
    --add-dir "$(dirname "$ROOT")" \
    --add-dir "$HOME/.codex/plugins/cache" \
    --add-dir "$HOME/.codex/skills" \
    --add-dir "$HOME/.cache/codex-runtimes" \
    --add-dir "$HOME/.config/Codex/artifact-sessions" \
    > "$LOG_DIR/claude-$name.jsonl" 2>&1 < /dev/null
  code=$?; event "$name" end "\"exit\":$code"; return $code
}

codex_queue() {  # <stage-name> <glob>: run queued briefs one at a time, never in parallel
  local stage="$1" brief out id status
  for brief in $QUEUE/$2; do
    [ -f "$brief" ] || continue
    if [ -f "$brief.done" ] && [ "$(cat "$brief.done")" = completed ]; then continue; fi
    event "$stage" codex-start "\"brief\":\"$(basename "$brief")\""
    out=$(scripts/codex_delegate.sh run "$brief") || return 1; id=$(echo "$out" | sed -n 's/^JOB=//p')
    [ -n "$id" ] || return 1
    while echo "$out" | grep -q '^STATUS=\(queued\|running\|unknown\)$'; do
      out=$(scripts/codex_delegate.sh wait "$id") || return 1
    done
    status=$(echo "$out" | sed -n 's/^STATUS=//p')
    echo "$out" > "$brief.result.txt"
    [ "$status" = completed ] || return 1
    echo "$status" > "$brief.done"
    event "$stage" codex-end "\"brief\":\"$(basename "$brief")\",\"job\":\"$id\",\"status\":\"$status\""
  done
}

event run start "\"root\":\"$ROOT\",\"run\":\"$RUN\""
if [ -n "${SKIP_STAGE0:-}" ]; then
  event stage0 skipped
else
  event stage0 start
  scripts/stage0_patrol.sh "$RUN_DIR" >> "$LOG_DIR/stage0.log" 2>&1
  event stage0 end "\"exit\":$?"
fi
claude_stage a claude_prompts/stage_a.md || { event run abort "\"reason\":\"stage a failed\""; exit 3; }
[ -f "$RUN_DIR/handoff.md" ] || { event run abort "\"reason\":\"stage a wrote no handoff.md\""; exit 4; }
codex_queue stageB '[1-7][0-9]-*.md' || exit 6
event review-pack start
if [ -f "$RUN_DIR/review_times.json" ]; then
  PYTHONPATH="$ROOT/.runtime" python3 scripts/make_review_pack.py "$RUN_DIR" >> "$LOG_DIR/review-pack.log" 2>&1
  event review-pack end "\"exit\":$?"
else
  event review-pack skipped "\"reason\":\"no review_times.json\""
fi
claude_stage c claude_prompts/stage_c.md
CODE=$?
event run end "\"exit\":$CODE"
exit $CODE

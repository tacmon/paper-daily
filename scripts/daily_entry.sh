#!/bin/bash
# systemd entry for the formal daily run: picks the run brief
# then hands over to the three-stage runner. Run id = daily-YYYY-MM-DD (Beijing date).
set -u
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
RUN="daily-$(TZ=Asia/Shanghai date +%F)"
RUN_DIR="$ROOT/qa/$RUN"
mkdir -p "$RUN_DIR/codex-queue"
BRIEF="$ROOT/claude_prompts/daily_run_brief.md"
[ -f "$BRIEF" ] || BRIEF="$ROOT/claude_prompts/daily_run_brief.example.md"
exec "$ROOT/scripts/run_claude_daily.sh" "$ROOT" "$RUN" "$BRIEF"

#!/usr/bin/env bash
set -euo pipefail

APP_DIR="/home/maoyd/finsight/finall_all_front_0516/front"
SESSION="finsight_trial_1349"
PORT="${TRIAL_PORT:-1349}"
HOST="${TRIAL_HOST:-0.0.0.0}"

cd "$APP_DIR"
npm run build

if tmux has-session -t "$SESSION" 2>/dev/null; then
  tmux kill-session -t "$SESSION"
fi

tmux new-session -d -s "$SESSION" \
  "cd '$APP_DIR' && TRIAL_HOST='$HOST' TRIAL_PORT='$PORT' node scripts/trial-server.mjs"

echo "Trial environment is running in tmux session: $SESSION"
echo "Local URL: http://127.0.0.1:$PORT"
echo "Health:    http://127.0.0.1:$PORT/__trial_health"

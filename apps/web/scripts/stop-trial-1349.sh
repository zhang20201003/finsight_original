#!/usr/bin/env bash
set -euo pipefail

SESSION="finsight_trial_1349"

if tmux has-session -t "$SESSION" 2>/dev/null; then
  tmux kill-session -t "$SESSION"
  echo "Stopped tmux session: $SESSION"
else
  echo "Trial session is not running: $SESSION"
fi

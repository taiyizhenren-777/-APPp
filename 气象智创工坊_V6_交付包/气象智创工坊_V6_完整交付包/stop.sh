#!/usr/bin/env bash
# Stop the background instance started by: bash start.sh -d
set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PID_FILE="$SCRIPT_DIR/.run/server.pid"

if [ ! -f "$PID_FILE" ]; then
  echo "[INFO] no pid file, nothing to stop"
  exit 0
fi

PID="$(cat "$PID_FILE")"
if kill -0 "$PID" 2>/dev/null; then
  kill "$PID"
  for _ in 1 2 3 4 5; do
    kill -0 "$PID" 2>/dev/null || break
    sleep 1
  done
  kill -0 "$PID" 2>/dev/null && kill -9 "$PID" || true
  echo "[OK] stopped pid=$PID"
else
  echo "[INFO] process $PID not running"
fi
rm -f "$PID_FILE"

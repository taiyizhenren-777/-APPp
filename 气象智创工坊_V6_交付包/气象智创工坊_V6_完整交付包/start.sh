#!/usr/bin/env bash
# Meteorological AI Studio V6 - Linux/macOS launcher
# Usage: bash start.sh [-d] [--host H] [--port P] [--data-dir D]
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
RUN_DIR="$SCRIPT_DIR/.run"
mkdir -p "$RUN_DIR"

HOST="${LEICE_HOST:-127.0.0.1}"
PORT="${LEICE_PORT:-8080}"
DATA_DIR="${LEICE_DATA_DIR:-}"
DAEMON=0
ARGS=()

while [ $# -gt 0 ]; do
  case "$1" in
    -d|--daemon) DAEMON=1; shift ;;
    --host) HOST="$2"; shift 2 ;;
    --port) PORT="$2"; shift 2 ;;
    --data-dir) DATA_DIR="$2"; shift 2 ;;
    *) ARGS+=("$1"); shift ;;
  esac
done

PY="${PYTHON:-python3}"
command -v "$PY" >/dev/null 2>&1 || PY=python
command -v "$PY" >/dev/null 2>&1 || { echo "[ERROR] python3/python not found"; exit 1; }

CMD=("$PY" "$SCRIPT_DIR/04_Project_Source/backend/radar_server.py" --host "$HOST" --port "$PORT")
if [ -n "$DATA_DIR" ]; then CMD+=(--data-dir "$DATA_DIR"); fi
if [ ${#ARGS[@]} -gt 0 ]; then CMD+=("${ARGS[@]}"); fi

echo "Meteorological AI Studio V6"
echo "  Web app : http://$HOST:$PORT/"
echo "  Health  : http://$HOST:$PORT/health"
echo "  Contract: http://$HOST:$PORT/radar/series/"
echo

if [ "$DAEMON" = "1" ]; then
  nohup "${CMD[@]}" > "$RUN_DIR/server.log" 2>&1 &
  echo $! > "$RUN_DIR/server.pid"
  sleep 1
  echo "[OK] started in background, pid=$(cat "$RUN_DIR/server.pid"), log=$RUN_DIR/server.log"
else
  echo "[INFO] Ctrl+C to stop"
  exec "${CMD[@]}"
fi

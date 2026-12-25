#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
RUN_DIR="$SCRIPT_DIR/run"

stop_pid_file() {
  local label="$1"
  local pid_file="$2"

  if [[ ! -f "$pid_file" ]]; then
    echo "[$label] Not running (no PID file)."
    return 0
  fi

  local pid
  pid="$(cat "$pid_file" 2>/dev/null || true)"
  if [[ -z "$pid" ]]; then
    rm -f "$pid_file"
    echo "[$label] Cleaned empty PID file."
    return 0
  fi

  if ! kill -0 "$pid" 2>/dev/null; then
    rm -f "$pid_file"
    echo "[$label] Process $pid already stopped (cleaned stale PID file)."
    return 0
  fi

  echo "[$label] Stopping PID $pid..."
  kill -TERM "$pid" 2>/dev/null || true

  for _ in 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15 16 17 18 19 20; do
    if ! kill -0 "$pid" 2>/dev/null; then
      rm -f "$pid_file"
      echo "[$label] Stopped cleanly."
      return 0
    fi
    sleep 0.25
  done

  echo "[$label] Force killing PID $pid..."
  kill -KILL "$pid" 2>/dev/null || true
  rm -f "$pid_file"
  echo "[$label] Killed."
}

stop_pid_file "SIP" "$RUN_DIR/sip_server.pid"
stop_pid_file "TURN" "$RUN_DIR/turnserver.pid"

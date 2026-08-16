#!/usr/bin/env bash
set -euo pipefail
# shellcheck source=scripts/_common.sh
source "$(cd "$(dirname "$0")" && pwd)/_common.sh"
ensure_env

stop_pid_file() {
  local name="$1"
  local pid_file="$2"
  if ! pid_alive "$pid_file"; then
    rm -f "$pid_file"
    log "$name is not running."
    return
  fi

  local pid
  pid="$(cat "$pid_file")"
  log "Stopping $name (PID $pid)"
  kill "$pid" 2>/dev/null || true
  for _ in {1..30}; do
    if ! kill -0 "$pid" 2>/dev/null; then
      rm -f "$pid_file"
      return
    fi
    sleep 1
  done
  warn "$name did not stop gracefully; sending SIGKILL."
  kill -9 "$pid" 2>/dev/null || true
  rm -f "$pid_file"
}

stop_pid_file "Workbench" "$ROOT/.run/workbench.pid"
stop_pid_file "ACE-Step API" "$ROOT/.run/acestep-api.pid"

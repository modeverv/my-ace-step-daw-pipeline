#!/usr/bin/env bash
set -euo pipefail
# shellcheck source=scripts/_common.sh
source "$(cd "$(dirname "$0")" && pwd)/_common.sh"
ensure_env
ensure_runtime_dirs

ACE_PID_FILE="$ROOT/.run/acestep-api.pid"
APP_PID_FILE="$ROOT/.run/workbench.pid"

if pid_alive "$ACE_PID_FILE"; then
  log "ACE-Step API already running (PID $(cat "$ACE_PID_FILE"))."
else
  rm -f "$ACE_PID_FILE"
  log "Launching ACE-Step API"
  nohup "$ROOT/scripts/start_acestep_api.sh" \
    >>"$ROOT/logs/acestep-api.log" 2>&1 &
  echo "$!" > "$ACE_PID_FILE"
fi

cleanup_on_error() {
  warn "Startup failed. See logs/acestep-api.log and logs/workbench.log."
  "$ROOT/scripts/stop_all.sh" >/dev/null 2>&1 || true
}
trap cleanup_on_error ERR

ACE_HEALTH="${ACESTEP_API_BASE%/}/health"
log "Waiting for ACE-Step: $ACE_HEALTH"
wait_http "$ACE_HEALTH" 900 ||
  die "ACE-Step did not become healthy within 900 seconds."

if pid_alive "$APP_PID_FILE"; then
  log "Workbench already running (PID $(cat "$APP_PID_FILE"))."
else
  rm -f "$APP_PID_FILE"
  log "Launching Workbench"
  nohup "$ROOT/scripts/start_workbench.sh" \
    >>"$ROOT/logs/workbench.log" 2>&1 &
  echo "$!" > "$APP_PID_FILE"
fi

WORKBENCH_URL="http://${WORKBENCH_BIND}:${WORKBENCH_PORT}"
log "Waiting for Workbench: $WORKBENCH_URL/api/health"
wait_http "$WORKBENCH_URL/api/health" 120 ||
  die "Workbench did not become healthy within 120 seconds."

trap - ERR
log "Ready: $WORKBENCH_URL"
if [[ "${NO_OPEN:-false}" != "true" ]]; then
  open "$WORKBENCH_URL" >/dev/null 2>&1 || true
fi

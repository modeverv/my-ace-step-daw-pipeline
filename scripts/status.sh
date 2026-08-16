#!/usr/bin/env bash
set -euo pipefail
# shellcheck source=scripts/_common.sh
source "$(cd "$(dirname "$0")" && pwd)/_common.sh"
ensure_env

show_process() {
  local label="$1"
  local pid_file="$2"
  if pid_alive "$pid_file"; then
    printf '%-18s RUNNING pid=%s\n' "$label" "$(cat "$pid_file")"
  else
    printf '%-18s STOPPED\n' "$label"
  fi
}

show_http() {
  local label="$1"
  local url="$2"
  if curl -fsS --max-time 4 "$url" >/dev/null 2>&1; then
    printf '%-18s OK %s\n' "$label" "$url"
  else
    printf '%-18s UNAVAILABLE %s\n' "$label" "$url"
  fi
}

show_process "ACE-Step process" "$ROOT/.run/acestep-api.pid"
show_process "Workbench process" "$ROOT/.run/workbench.pid"
show_http "ACE-Step HTTP" "${ACESTEP_API_BASE%/}/health"
show_http "Workbench HTTP" "http://${WORKBENCH_BIND}:${WORKBENCH_PORT}/api/health"

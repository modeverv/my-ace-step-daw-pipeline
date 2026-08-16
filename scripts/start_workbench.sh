#!/usr/bin/env bash
set -euo pipefail
# shellcheck source=scripts/_common.sh
source "$(cd "$(dirname "$0")" && pwd)/_common.sh"
ensure_env
ensure_runtime_dirs

[[ -x "$ROOT/.venv-app/bin/uvicorn" ]] || die "Workbench environment missing. Run make bootstrap."
export PYMSS_USER_MODELS="$(abs_path_bootstrap "$PYMSS_USER_MODELS")"
cd "$ROOT"
exec "$ROOT/.venv-app/bin/uvicorn" workbench.main:app \
  --host "$WORKBENCH_BIND" \
  --port "$WORKBENCH_PORT" \
  --log-level "$WORKBENCH_LOG_LEVEL"

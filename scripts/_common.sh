#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
ENV_FILE="$ROOT/.env"

log() {
  printf '[%s] %s\n' "$(date '+%Y-%m-%d %H:%M:%S')" "$*"
}

warn() {
  printf '[WARN] %s\n' "$*" >&2
}

die() {
  printf '[ERROR] %s\n' "$*" >&2
  exit 1
}

ensure_env() {
  if [[ ! -f "$ENV_FILE" ]]; then
    cp "$ROOT/.env.example" "$ENV_FILE"
    log "Created $ENV_FILE from .env.example"
  fi
  set -a
  # shellcheck disable=SC1090
  source "$ENV_FILE"
  set +a
}

abs_path() {
  "$ROOT/.venv-app/bin/python" - "$ROOT" "$1" <<'PY'
from pathlib import Path
import sys
root = Path(sys.argv[1])
value = Path(sys.argv[2]).expanduser()
print((value if value.is_absolute() else root / value).resolve())
PY
}

abs_path_bootstrap() {
  local value="$1"
  if [[ "$value" == /* ]]; then
    printf '%s\n' "$value"
  else
    printf '%s\n' "$ROOT/$value"
  fi
}

require_command() {
  command -v "$1" >/dev/null 2>&1 || die "Required command not found: $1"
}

pid_alive() {
  local pid_file="$1"
  [[ -f "$pid_file" ]] || return 1
  local pid
  pid="$(cat "$pid_file" 2>/dev/null || true)"
  [[ "$pid" =~ ^[0-9]+$ ]] || return 1
  kill -0 "$pid" 2>/dev/null
}

wait_http() {
  local url="$1"
  local timeout="${2:-120}"
  local started now
  started="$(date +%s)"
  while true; do
    if curl -fsS --max-time 3 "$url" >/dev/null 2>&1; then
      return 0
    fi
    now="$(date +%s)"
    if (( now - started >= timeout )); then
      return 1
    fi
    sleep 2
  done
}

ensure_runtime_dirs() {
  mkdir -p \
    "$ROOT/logs" \
    "$ROOT/.run" \
    "$ROOT/data/logs/jobs" \
    "$ROOT/data/cache/acestep/tmp" \
    "$ROOT/output" \
    "$ROOT/models"
}

# ACE-Step's eager startup model init (ACESTEP_NO_INIT=false) computes its
# checkpoint directory as `<ACESTEP_PROJECT_ROOT>/checkpoints`, bypassing the
# ACESTEP_CHECKPOINTS_DIR override that the download CLI and lazy-load path
# both honor (upstream acestep/api/startup_model_init.py). Without this
# symlink, eager init silently re-downloads the full model set into
# vendor/ACE-Step-1.5/checkpoints instead of reusing the shared
# models/acestep/ directory documented in docs/ARCHITECTURE.md.
ensure_acestep_checkpoints_symlink() {
  local ace_dir="$ROOT/vendor/ACE-Step-1.5"
  local target
  target="$(abs_path_bootstrap "$ACESTEP_CHECKPOINTS_DIR")"
  local link="$ace_dir/checkpoints"
  [[ -d "$ace_dir" ]] || return 0
  mkdir -p "$target"
  if [[ -L "$link" ]]; then
    [[ "$(readlink "$link")" == "$target" ]] || { rm -f "$link"; ln -s "$target" "$link"; }
  elif [[ -e "$link" ]]; then
    die "$link exists as a real directory/file. Move its contents into $target and remove it, or the eager-init path will download a second copy of every model."
  else
    ln -s "$target" "$link"
  fi
}

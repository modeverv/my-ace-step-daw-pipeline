#!/usr/bin/env bash
set -euo pipefail
# shellcheck source=scripts/_common.sh
source "$(cd "$(dirname "$0")" && pwd)/_common.sh"

YES=false
SKIP_MODELS=false
for argument in "$@"; do
  case "$argument" in
    --yes) YES=true ;;
    --skip-models) SKIP_MODELS=true ;;
    *) die "Unknown argument: $argument" ;;
  esac
done

[[ "$(uname -s)" == "Darwin" ]] || die "This setup targets macOS."
[[ "$(uname -m)" == "arm64" ]] || die "Apple Silicon arm64 is required."

if ! xcode-select -p >/dev/null 2>&1; then
  xcode-select --install || true
  die "Finish the Xcode Command Line Tools installation, then rerun this script."
fi

if ! command -v brew >/dev/null 2>&1; then
  if [[ "$YES" != true ]]; then
    die "Homebrew is not installed. Rerun with --yes to install it."
  fi
  log "Installing Homebrew"
  NONINTERACTIVE=1 /bin/bash -c \
    "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"
  if [[ -x /opt/homebrew/bin/brew ]]; then
    eval "$(/opt/homebrew/bin/brew shellenv)"
  fi
fi
require_command brew

packages=(git ffmpeg libsndfile uv)
for package in "${packages[@]}"; do
  if ! brew list --versions "$package" >/dev/null 2>&1; then
    log "Installing Homebrew package: $package"
    brew install "$package"
  fi
done

ensure_env
ensure_runtime_dirs

require_command git
require_command ffmpeg
require_command ffprobe
require_command uv

log "Installing managed Python 3.12 with uv if needed"
uv python install 3.12

ACE_DIR="$ROOT/vendor/ACE-Step-1.5"
mkdir -p "$ROOT/vendor"
if [[ ! -d "$ACE_DIR/.git" ]]; then
  log "Cloning ACE-Step into $ACE_DIR"
  git clone "$ACESTEP_REPO" "$ACE_DIR"
else
  current_remote="$(git -C "$ACE_DIR" remote get-url origin 2>/dev/null || true)"
  [[ -n "$current_remote" ]] || die "Existing ACE-Step checkout has no origin remote."
  if [[ -n "$(git -C "$ACE_DIR" status --porcelain)" ]]; then
    die "ACE-Step checkout has local changes. Preserve or revert them before setup."
  fi
fi

log "Pinning ACE-Step to $ACESTEP_REF"
git -C "$ACE_DIR" fetch --tags --force origin
git -C "$ACE_DIR" checkout --detach "$ACESTEP_REF"
actual_ace_commit="$(git -C "$ACE_DIR" rev-parse HEAD)"
if [[ -n "${ACESTEP_EXPECTED_COMMIT:-}" &&
      "$actual_ace_commit" != "$ACESTEP_EXPECTED_COMMIT" ]]; then
  die "ACE-Step commit mismatch for $ACESTEP_REF: expected $ACESTEP_EXPECTED_COMMIT, got $actual_ace_commit"
fi
log "ACE-Step commit: $actual_ace_commit"

ensure_acestep_checkpoints_symlink

log "Creating ACE-Step upstream environment from the pinned uv.lock"
(
  cd "$ACE_DIR"
  uv sync --frozen --python 3.12
)

log "Creating Workbench environment"
uv venv --python 3.12 --clear "$ROOT/.venv-app"
uv pip install --python "$ROOT/.venv-app/bin/python" -e "${ROOT}[dev]"

log "Creating isolated pymss environment"
uv venv --python 3.12 --clear "$ROOT/.venv-pymss"
uv pip install --python "$ROOT/.venv-pymss/bin/python" \
  --upgrade "pymss==${PYMSS_VERSION:-2.1.3}" "huggingface_hub>=0.34,<2"

log "Checking Python imports"
"$ROOT/.venv-app/bin/python" - <<'PY'
import fastapi
import httpx
import pydantic
import uvicorn
print("workbench imports: OK")
PY
"$ROOT/.venv-pymss/bin/python" - <<'PY'
import mlx.core
import pymss
print("pymss + mlx imports: OK")
PY
"$ROOT/.venv-pymss/bin/pymss" register --help >/dev/null
"$ROOT/.venv-pymss/bin/pymss" list --help | grep -Fq -- '--user-only'

mkdir -p "$ROOT/data/environment"
git -C "$ACE_DIR" rev-parse HEAD > "$ROOT/data/environment/acestep-commit.txt"
uv pip freeze --python "$ROOT/.venv-app/bin/python" > "$ROOT/data/environment/workbench-freeze.txt"
uv pip freeze --python "$ROOT/.venv-pymss/bin/python" > "$ROOT/data/environment/pymss-freeze.txt"

log "Running static checks and unit tests"
bash -n "$ROOT"/scripts/*.sh
"$ROOT/.venv-app/bin/python" -m compileall -q "$ROOT/workbench" "$ROOT/tools" "$ROOT/scripts"
"$ROOT/.venv-app/bin/python" -m pytest -q "$ROOT/tests"

if [[ "$SKIP_MODELS" == false ]]; then
  "$ROOT/scripts/download_models.sh"
else
  log "Skipping model download as requested."
fi

log "Bootstrap complete."
log "Next: make models (if skipped), then make doctor, then make start"

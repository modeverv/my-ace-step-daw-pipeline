#!/usr/bin/env bash
set -euo pipefail
# shellcheck source=scripts/_common.sh
source "$(cd "$(dirname "$0")" && pwd)/_common.sh"
ensure_env
ensure_runtime_dirs

ACE_DIR="$ROOT/vendor/ACE-Step-1.5"
[[ -x "$ACE_DIR/.venv/bin/python" ]] || die "ACE-Step environment missing. Run make bootstrap."

ensure_acestep_checkpoints_symlink

# ACE-Step reads ACESTEP_API_KEY with `os.getenv("ACESTEP_API_KEY", None)`, so an
# exported-but-empty value (which `ensure_env`'s `set -a; source .env` produces
# for ACESTEP_API_KEY=) is treated as a real, empty API key rather than "auth
# disabled" -- every request then fails with 401 Missing Authorization header.
# Only pass the variable through when a real key was configured.
if [[ -z "${ACESTEP_API_KEY:-}" ]]; then
  unset ACESTEP_API_KEY
fi

export ACESTEP_PROJECT_ROOT="$ACE_DIR"
export ACESTEP_CHECKPOINTS_DIR="$(abs_path_bootstrap "$ACESTEP_CHECKPOINTS_DIR")"
export HF_HOME="$(abs_path_bootstrap "$HF_HOME")"
export ACESTEP_TMPDIR="$(abs_path_bootstrap "$ACESTEP_TMPDIR")"
export TMPDIR="$ACESTEP_TMPDIR"
export ACESTEP_CONFIG_PATH
export ACESTEP_CONFIG_PATH2
export ACESTEP_CONFIG_PATH3
export ACESTEP_LM_MODEL_PATH
export ACESTEP_LM_BACKEND
export ACESTEP_INIT_LLM
export ACESTEP_NO_INIT
export ACESTEP_DEVICE
export ACESTEP_OFFLOAD_TO_CPU
export ACESTEP_OFFLOAD_DIT_TO_CPU
export ACESTEP_LM_OFFLOAD_TO_CPU
export ACESTEP_USE_FLASH_ATTENTION
export ACESTEP_API_WORKERS
export ACESTEP_QUEUE_WORKERS
export ACESTEP_QUEUE_MAXSIZE
export TOKENIZERS_PARALLELISM
export PYTORCH_ENABLE_MPS_FALLBACK

mkdir -p "$ACESTEP_CHECKPOINTS_DIR" "$HF_HOME" "$TMPDIR"

args=(
  acestep-api
  --host "$ACESTEP_API_HOST"
  --port "$ACESTEP_API_PORT"
  --lm-model-path "$ACESTEP_LM_MODEL_PATH"
)
if [[ -n "${ACESTEP_API_KEY:-}" ]]; then
  args+=(--api-key "$ACESTEP_API_KEY")
fi

log "Starting ACE-Step API with MLX on $ACESTEP_API_HOST:$ACESTEP_API_PORT"
log "DiT: $ACESTEP_CONFIG_PATH + $ACESTEP_CONFIG_PATH2; LM: $ACESTEP_LM_MODEL_PATH"
cd "$ACE_DIR"
exec uv run --frozen "${args[@]}"

#!/usr/bin/env bash
set -euo pipefail
# shellcheck source=scripts/_common.sh
source "$(cd "$(dirname "$0")" && pwd)/_common.sh"
ensure_env
ensure_runtime_dirs

ACE_DIR="$ROOT/vendor/ACE-Step-1.5"
[[ -x "$ACE_DIR/.venv/bin/python" ]] || die "ACE-Step environment missing. Run make bootstrap."
[[ -x "$ROOT/.venv-pymss/bin/python" ]] || die "pymss environment missing. Run make bootstrap."

export ACESTEP_PROJECT_ROOT="$ACE_DIR"
export ACESTEP_CHECKPOINTS_DIR="$(abs_path_bootstrap "$ACESTEP_CHECKPOINTS_DIR")"
export HF_HOME="$(abs_path_bootstrap "$HF_HOME")"
mkdir -p "$ACESTEP_CHECKPOINTS_DIR" "$HF_HOME"
ensure_acestep_checkpoints_symlink

log "Downloading ACE-Step core components"
(
  cd "$ACE_DIR"
  uv run --frozen acestep-download --dir "$ACESTEP_CHECKPOINTS_DIR"
)

for model in \
  acestep-v15-xl-turbo \
  acestep-v15-xl-sft \
  acestep-5Hz-lm-4B
do
  log "Downloading ACE-Step model: $model"
  (
    cd "$ACE_DIR"
    uv run --frozen acestep-download --dir "$ACESTEP_CHECKPOINTS_DIR" --model "$model"
  )
done

if [[ "${DOWNLOAD_XL_BASE:-false}" == "true" ]]; then
  log "Downloading optional ACE-Step XL Base"
  (
    cd "$ACE_DIR"
    uv run --frozen acestep-download --dir "$ACESTEP_CHECKPOINTS_DIR" --model acestep-v15-xl-base
  )
fi

PYMSS_DIR="$(abs_path_bootstrap "$PYMSS_MODEL_DIR")"
log "Downloading exact pymss model revision into $PYMSS_DIR"
"$ROOT/.venv-pymss/bin/python" "$ROOT/tools/download_pymss_model.py" \
  --repo "$PYMSS_MODEL_REPO" \
  --revision "$PYMSS_MODEL_REVISION" \
  --destination "$PYMSS_DIR" \
  --weight "$PYMSS_MODEL_FILENAME" \
  --config "$PYMSS_CONFIG_FILENAME"

"$ROOT/scripts/setup_pymss_model.sh"

log "Model download and registration complete."

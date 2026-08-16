#!/usr/bin/env bash
set -euo pipefail
# shellcheck source=scripts/_common.sh
source "$(cd "$(dirname "$0")" && pwd)/_common.sh"
ensure_env
ensure_runtime_dirs

[[ -x "$ROOT/.venv-pymss/bin/pymss" ]] || die "pymss environment missing. Run make bootstrap."

MODEL_DIR="$(abs_path_bootstrap "$PYMSS_MODEL_DIR")"
WEIGHT_INPUT="${1:-$MODEL_DIR/$PYMSS_MODEL_FILENAME}"
CONFIG_INPUT="${2:-$MODEL_DIR/$PYMSS_CONFIG_FILENAME}"

if [[ $# -eq 1 && ! -s "$CONFIG_INPUT" ]]; then
  mkdir -p "$MODEL_DIR"
  log "Downloading pinned config.yaml only (reusing the supplied checkpoint)"
  "$ROOT/.venv-pymss/bin/python" - \
    "$PYMSS_MODEL_REPO" "$PYMSS_MODEL_REVISION" "$MODEL_DIR" "$PYMSS_CONFIG_FILENAME" <<'PY'
from pathlib import Path
import sys
from huggingface_hub import hf_hub_download

repo, revision, destination, filename = sys.argv[1:]
path = hf_hub_download(
    repo_id=repo,
    revision=revision,
    filename=filename,
    local_dir=destination,
)
print(Path(path).resolve())
PY
  CONFIG_INPUT="$MODEL_DIR/$PYMSS_CONFIG_FILENAME"
fi

[[ -e "$WEIGHT_INPUT" ]] || die "Checkpoint not found: $WEIGHT_INPUT"
[[ -e "$CONFIG_INPUT" ]] || die "Config not found: $CONFIG_INPUT"
WEIGHT_INPUT="$(cd "$(dirname "$WEIGHT_INPUT")" && pwd)/$(basename "$WEIGHT_INPUT")"
CONFIG_INPUT="$(cd "$(dirname "$CONFIG_INPUT")" && pwd)/$(basename "$CONFIG_INPUT")"

mkdir -p "$MODEL_DIR"
LOCAL_WEIGHT="$MODEL_DIR/$PYMSS_MODEL_FILENAME"
LOCAL_CONFIG="$MODEL_DIR/$PYMSS_CONFIG_FILENAME"

link_external_asset() {
  local source="$1"
  local destination="$2"
  local label="$3"

  if [[ "$source" == "$destination" ]]; then
    return
  fi
  if [[ -e "$destination" && ! -L "$destination" ]]; then
    die "$label already exists as a regular file at $destination. Remove it explicitly before selecting a different external asset."
  fi
  ln -sfn "$source" "$destination"
  log "Linked external $label: $destination -> $source"
}

link_external_asset "$WEIGHT_INPUT" "$LOCAL_WEIGHT" "checkpoint"
link_external_asset "$CONFIG_INPUT" "$LOCAL_CONFIG" "config"
WEIGHT="$LOCAL_WEIGHT"
CONFIG="$LOCAL_CONFIG"

"$ROOT/.venv-pymss/bin/python" "$ROOT/tools/pymss_contract.py" \
  --weight "$WEIGHT" \
  --config "$CONFIG"

REGISTRY="$(abs_path_bootstrap "$PYMSS_USER_MODELS")"
mkdir -p "$(dirname "$REGISTRY")"
export PYMSS_USER_MODELS="$REGISTRY"

"$ROOT/.venv-pymss/bin/pymss" unregister "$PYMSS_MODEL_ALIAS" >/dev/null 2>&1 || true
"$ROOT/.venv-pymss/bin/pymss" register "$PYMSS_MODEL_ALIAS" \
  --type "$PYMSS_MODEL_TYPE" \
  --model "$WEIGHT" \
  --config "$CONFIG"

"$ROOT/.venv-pymss/bin/python" - \
  "$ROOT/data/pymss/registration-manifest.json" \
  "$PYMSS_MODEL_ALIAS" "$PYMSS_MODEL_TYPE" "$WEIGHT" "$CONFIG" \
  "$PYMSS_MODEL_REPO" "$PYMSS_MODEL_REVISION" <<'PY'
from datetime import UTC, datetime
import json
from pathlib import Path
import sys

manifest_path, alias, model_type, weight, config, repo, revision = sys.argv[1:]
payload = {
    "schema_version": 1,
    "registered_at": datetime.now(UTC).isoformat(timespec="seconds"),
    "alias": alias,
    "model_type": model_type,
    "weight": str(Path(weight).resolve()),
    "config": str(Path(config).resolve()),
    "source_repo": repo,
    "source_revision": revision,
}
path = Path(manifest_path)
path.parent.mkdir(parents=True, exist_ok=True)
path.write_text(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n")
PY

log "Registered exact model as: $PYMSS_MODEL_ALIAS"
"$ROOT/.venv-pymss/bin/pymss" list --user-only

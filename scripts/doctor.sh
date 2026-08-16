#!/usr/bin/env bash
set -u
# Deliberately not `set -e`: report every failed check.
# shellcheck source=scripts/_common.sh
source "$(cd "$(dirname "$0")" && pwd)/_common.sh"
ensure_env
ensure_runtime_dirs
# _common.sh enables errexit for operational scripts. Doctor intentionally
# disables it after bootstrap so every independent check can be reported.
set +e
set -u
set -o pipefail

failures=0
passes=0
warnings=0

pass() {
  printf '[PASS] %s\n' "$*"
  passes=$((passes + 1))
}

fail() {
  printf '[FAIL] %s\n' "$*" >&2
  failures=$((failures + 1))
}

notice() {
  printf '[WARN] %s\n' "$*" >&2
  warnings=$((warnings + 1))
}

check_command() {
  if command -v "$1" >/dev/null 2>&1; then
    pass "command: $1 -> $(command -v "$1")"
  else
    fail "command missing: $1"
  fi
}

[[ "$(uname -s)" == "Darwin" ]] && pass "OS is macOS" || fail "OS is not macOS"
[[ "$(uname -m)" == "arm64" ]] && pass "architecture is arm64" || fail "architecture is not arm64"

if command -v sysctl >/dev/null 2>&1; then
  memory_bytes="$(sysctl -n hw.memsize 2>/dev/null || echo 0)"
  if [[ "$memory_bytes" =~ ^[0-9]+$ ]] && (( memory_bytes >= 24 * 1024 * 1024 * 1024 )); then
    pass "unified memory >= 24GB ($((memory_bytes / 1024 / 1024 / 1024))GB)"
  else
    notice "unified memory below 24GB or could not be detected"
  fi
fi

for command in git uv ffmpeg ffprobe curl open; do
  check_command "$command"
done

if [[ -x "$ROOT/.venv-app/bin/python" ]]; then
  pass "Workbench Python exists"
  "$ROOT/.venv-app/bin/python" -c \
    'import fastapi,httpx,pydantic,uvicorn; print("[PASS] Workbench imports")' ||
    fail "Workbench Python imports failed"
else
  fail "Workbench Python missing"
fi

if [[ -x "$ROOT/.venv-pymss/bin/pymss" ]]; then
  pass "pymss executable exists"
  "$ROOT/.venv-pymss/bin/python" -c \
    'import pymss, mlx.core; print("[PASS] pymss and MLX imports")' ||
    fail "pymss or MLX import failed"
  expected_pymss_version="${PYMSS_VERSION:-2.1.3}"
  actual_pymss_version="$("$ROOT/.venv-pymss/bin/python" -c \
    'from importlib.metadata import version; print(version("pymss"))' 2>/dev/null || true)"
  if [[ "$actual_pymss_version" == "$expected_pymss_version" ]]; then
    pass "pymss version is pinned at $expected_pymss_version"
  else
    fail "pymss version mismatch: expected $expected_pymss_version, got ${actual_pymss_version:-unknown}"
  fi
  if "$ROOT/.venv-pymss/bin/pymss" register --help >/dev/null 2>&1; then
    pass "pymss custom-model register command exists"
  else
    fail "pymss register command missing; 2.1.x registry adapter cannot work"
  fi
  if "$ROOT/.venv-pymss/bin/pymss" list --help 2>/dev/null |
    grep -Fq -- '--user-only'; then
    pass "pymss user-only registry listing exists"
  else
    fail "pymss list --user-only is unavailable"
  fi
else
  fail "pymss environment missing"
fi

ACE_DIR="$ROOT/vendor/ACE-Step-1.5"
if [[ -d "$ACE_DIR/.git" ]]; then
  pass "ACE-Step checkout exists"
  actual_ref="$(git -C "$ACE_DIR" describe --tags --exact-match 2>/dev/null || git -C "$ACE_DIR" rev-parse --short HEAD)"
  if [[ "$actual_ref" == "$ACESTEP_REF" ]]; then
    pass "ACE-Step pin is $ACESTEP_REF"
  else
    fail "ACE-Step pin mismatch: expected $ACESTEP_REF, got $actual_ref"
  fi
  actual_commit="$(git -C "$ACE_DIR" rev-parse HEAD 2>/dev/null || true)"
  expected_commit="${ACESTEP_EXPECTED_COMMIT:-}"
  if [[ -n "$expected_commit" && "$actual_commit" == "$expected_commit" ]]; then
    pass "ACE-Step commit matches $expected_commit"
  elif [[ -n "$expected_commit" ]]; then
    fail "ACE-Step commit mismatch: expected $expected_commit, got ${actual_commit:-unknown}"
  else
    notice "ACESTEP_EXPECTED_COMMIT is not set; tag pin cannot detect a moved tag"
  fi
else
  fail "ACE-Step checkout missing"
fi

expected_checkpoints_target="$(abs_path_bootstrap "$ACESTEP_CHECKPOINTS_DIR")"
if [[ -L "$ACE_DIR/checkpoints" && "$(readlink "$ACE_DIR/checkpoints")" == "$expected_checkpoints_target" ]]; then
  pass "vendor checkpoints/ symlinked to shared $ACESTEP_CHECKPOINTS_DIR"
else
  fail "vendor/ACE-Step-1.5/checkpoints is not a symlink to $expected_checkpoints_target; ACESTEP_NO_INIT=false eager loading will re-download models into vendor/ instead of reusing $ACESTEP_CHECKPOINTS_DIR"
fi

ACE_MODELS="$(abs_path_bootstrap "$ACESTEP_CHECKPOINTS_DIR")"
for model in \
  vae \
  Qwen3-Embedding-0.6B \
  acestep-v15-xl-turbo \
  acestep-v15-xl-sft \
  acestep-5Hz-lm-4B
do
  [[ -d "$ACE_MODELS/$model" ]] && pass "ACE model directory: $model" ||
    fail "ACE model directory missing: $ACE_MODELS/$model"
done

MODEL_DIR="$(abs_path_bootstrap "$PYMSS_MODEL_DIR")"
WEIGHT="$MODEL_DIR/$PYMSS_MODEL_FILENAME"
CONFIG="$MODEL_DIR/$PYMSS_CONFIG_FILENAME"
if [[ -s "$WEIGHT" ]]; then
  pass "pymss checkpoint exists: $PYMSS_MODEL_FILENAME"
else
  fail "pymss checkpoint missing: $WEIGHT"
fi
if [[ "$(basename "$WEIGHT")" == "MelBandRoformer4StemFTLarge.ckpt" ]] &&
   [[ "$(basename "$WEIGHT")" != *ver2* ]]; then
  pass "exact original MelBandRoformer4StemFTLarge checkpoint selected"
else
  fail "wrong pymss checkpoint selected"
fi
if [[ -x "$ROOT/.venv-pymss/bin/python" ]] &&
   "$ROOT/.venv-pymss/bin/python" "$ROOT/tools/pymss_contract.py" \
     --weight "$WEIGHT" --config "$CONFIG" >/dev/null 2>&1; then
  pass "pymss config declares drums/bass/other/vocals as four stems"
else
  fail "pymss checkpoint/config contract failed"
fi

REGISTRY="$(abs_path_bootstrap "$PYMSS_USER_MODELS")"
if [[ -x "$ROOT/.venv-pymss/bin/pymss" ]]; then
  if PYMSS_USER_MODELS="$REGISTRY" "$ROOT/.venv-pymss/bin/pymss" list --user-only 2>/dev/null |
    grep -Fq "$PYMSS_MODEL_ALIAS"; then
    pass "pymss alias registered: $PYMSS_MODEL_ALIAS"
  else
    fail "pymss alias not registered: $PYMSS_MODEL_ALIAS"
  fi
fi

if bash -n "$ROOT"/scripts/*.sh; then
  pass "shell syntax"
else
  fail "shell syntax"
fi

if [[ -x "$ROOT/.venv-app/bin/python" ]]; then
  if "$ROOT/.venv-app/bin/python" -m compileall -q \
    "$ROOT/workbench" "$ROOT/tools" "$ROOT/scripts"; then
    pass "Python compileall"
  else
    fail "Python compileall"
  fi
fi

if curl -fsS --max-time 3 "${ACESTEP_API_BASE%/}/health" >/dev/null 2>&1; then
  pass "ACE-Step API reachable"
else
  notice "ACE-Step API is not running (expected before make start)"
fi
if curl -fsS --max-time 3 "http://${WORKBENCH_BIND}:${WORKBENCH_PORT}/api/health" >/dev/null 2>&1; then
  pass "Workbench reachable"
else
  notice "Workbench is not running (expected before make start)"
fi

printf '\nDoctor summary: %d passed, %d warning(s), %d failure(s)\n' \
  "$passes" "$warnings" "$failures"
(( failures == 0 ))

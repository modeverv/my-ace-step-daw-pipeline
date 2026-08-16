#!/usr/bin/env bash
set -euo pipefail
# shellcheck source=scripts/_common.sh
source "$(cd "$(dirname "$0")" && pwd)/_common.sh"
ensure_env

filename="${PYMSS_MODEL_FILENAME:-MelBandRoformer4StemFTLarge.ckpt}"
temporary="$(mktemp "${TMPDIR:-/tmp}/ace-workbench-pymss.XXXXXX")"
trap 'rm -f "$temporary"' EXIT INT TERM

if (( $# > 0 )); then
  roots=("$@")
else
  roots=(
    "$ROOT/models"
    "$HOME/.cache/pymss"
    "$HOME/.cache/huggingface"
    "$HOME/.pymss"
    "$HOME/Library/Caches/pymss"
    "$HOME/Library/Caches/huggingface"
    "$HOME/pymss"
  )
fi

# Spotlight is fast on a normal macOS installation and may find a model outside
# the conservative fallback roots below. Ignore indexing errors and stale hits.
if command -v mdfind >/dev/null 2>&1; then
  mdfind "kMDItemFSName == '$filename'c" 2>/dev/null >> "$temporary" || true
fi

for root in "${roots[@]}"; do
  expanded="${root/#\~/$HOME}"
  [[ -e "$expanded" ]] || continue
  find "$expanded" \( -type f -o -type l \) -name "$filename" -print \
    2>/dev/null >> "$temporary" || true
done

found=0
printf 'Exact checkpoint candidates (%s):\n' "$filename"
while IFS= read -r candidate; do
  [[ -n "$candidate" ]] || continue
  [[ -e "$candidate" ]] || continue
  found=1
  printf '  %s\n' "$candidate"
  sibling="$(dirname "$candidate")/${PYMSS_CONFIG_FILENAME:-config.yaml}"
  if [[ -s "$sibling" ]]; then
    printf '    sibling config: %s\n' "$sibling"
  else
    printf '    sibling config: not found (setup can download the pinned config only)\n'
  fi
done < <(LC_ALL=C sort -u "$temporary")

if (( found == 0 )); then
  printf 'No exact checkpoint was found in Spotlight or the conservative roots.\n' >&2
  printf 'Pass additional roots explicitly, for example:\n' >&2
  printf '  %s /Volumes/AudioModels "$HOME/Downloads"\n' "$0" >&2
  exit 1
fi

#!/usr/bin/env bash
# DYNAMISM — build a versioned offline distribution package OUTSIDE the Git repository.
set -euo pipefail
root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$root"

out_dir=""
models_dir=""
ref="HEAD"
with_wheelhouse=0
dry_run=0

while [ $# -gt 0 ]; do
  case "$1" in
    --out) out_dir="$2"; shift ;;
    --models-dir) models_dir="$2"; shift ;;
    --ref) ref="$2"; shift ;;
    --with-wheelhouse) with_wheelhouse=1 ;;
    --dry-run) dry_run=1 ;;
    *) echo "Unknown option: $1" >&2; exit 2 ;;
  esac
  shift
done

[ -n "$out_dir" ] || { echo "Usage: $0 --out <dir-outside-repo> [--models-dir <dir>] [--ref HEAD] [--with-wheelhouse] [--dry-run]" >&2; exit 2; }
out_abs="$(cd "$(dirname "$out_dir")" 2>/dev/null && pwd)/$(basename "$out_dir")"
case "$out_abs" in
  "$root"*) echo "Refusing to write offline bundle inside the Git repository: $out_abs" >&2; exit 1 ;;
esac

if [ -x .venv/Scripts/python.exe ]; then py=".venv/Scripts/python.exe"; elif [ -x .venv/bin/python ]; then py=".venv/bin/python"; else py="$(command -v python3 || command -v python)"; fi
rev="$(git rev-parse --short "$ref")"

if [ "$dry_run" = 0 ]; then
  mkdir -p "$out_abs"
  git archive --format=zip --output="$out_abs/dynamism-source-$rev.zip" "$ref"
  echo "Source archive: $out_abs/dynamism-source-$rev.zip"
else
  echo "[PLAN] Would write $out_abs/dynamism-source-$rev.zip via git archive $ref"
fi

art_args=(scripts/artifacts.py export-bundle --out "$out_abs")
[ -n "$models_dir" ] && art_args+=(--models-dir "$models_dir")
[ "$dry_run" = 1 ] && art_args+=(--dry-run)
"$py" "${art_args[@]}"

if [ "$with_wheelhouse" = 1 ]; then
  if [ "$dry_run" = 1 ]; then
    echo "[PLAN] Would download Python wheels into $out_abs/wheelhouse"
  else
    mkdir -p "$out_abs/wheelhouse"
    "$py" -m pip download -r apps/api/requirements-dev.txt -c apps/api/constraints-py312.txt -d "$out_abs/wheelhouse"
  fi
fi

echo "Done: $out_abs"

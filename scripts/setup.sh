#!/usr/bin/env bash
# DYNAMISM — idempotent setup for Linux, macOS and Git Bash. Safe to re-run.
#
# Examples:
#   ./scripts/setup.sh                                   # Base API + Web + DB
#   ./scripts/setup.sh --with-media --with-ocr --with-models
#   ./scripts/setup.sh --models-dir /srv/dynamism-models
#   ./scripts/setup.sh --offline --offline-bundle ../dynamism-offline-v1
set -euo pipefail
root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$root"

with_media=0
with_ocr=0
with_models=0
cpu_only=0
skip_ollama=0
offline=0
offline_bundle=""
models_dir=""
force=0

while [ $# -gt 0 ]; do
  case "$1" in
    --with-media) with_media=1 ;;
    --with-ocr) with_ocr=1 ;;
    --with-models) with_models=1 ;;
    --cpu-only) cpu_only=1 ;;
    --skip-ollama) skip_ollama=1 ;;
    --offline) offline=1 ;;
    --offline-bundle) offline_bundle="$2"; shift ;;
    --models-dir) models_dir="$2"; shift ;;
    --force) force=1 ;;
    *) echo "Unknown option: $1" >&2; exit 2 ;;
  esac
  shift
done

[ -n "$models_dir" ] && export DYNAMISM_MODELS_DIR="$models_dir"
[ "$offline" = 1 ] && export DYNAMISM_OFFLINE_MODE="true"

py_sys="$(command -v python3 || command -v python || true)"
[ -n "$py_sys" ] || { echo "Python 3.12 is required." >&2; exit 1; }
command -v node >/dev/null || { echo "Node.js 20+ is required." >&2; exit 1; }

py_ver="$("$py_sys" -c 'import sys; print(f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}")')"
case "$py_ver" in
  3.12.*) ;;
  *) echo "Python 3.12.x is required (found $py_ver)." >&2; exit 1 ;;
esac
node_major="$(node -p 'process.versions.node.split(".")[0]')"
[ "$node_major" -ge 20 ] || { echo "Node.js 20+ is required (found v$node_major)." >&2; exit 1; }
echo "Python: $py_ver | Node: v$(node -p 'process.versions.node')"

mkdir -p .run
stamp_file=".run/deps.stamp"
[ "$force" = 1 ] && rm -f "$stamp_file"

group_hash() {
  "$py_sys" - "$@" <<'PY'
import hashlib, pathlib, sys
h = hashlib.sha256()
for rel in sys.argv[1:]:
    p = pathlib.Path(rel)
    if p.is_file():
        h.update(f"{rel}={hashlib.sha256(p.read_bytes()).hexdigest()}\n".encode())
    else:
        h.update(f"{rel}=MISSING\n".encode())
print(h.hexdigest())
PY
}

get_stamp() {
  [ -f "$stamp_file" ] || return 0
  "$py_sys" - "$stamp_file" "$1" <<'PY'
import json, pathlib, sys
try:
    data = json.loads(pathlib.Path(sys.argv[1]).read_text(encoding="utf-8"))
    print(data.get(sys.argv[2], ""))
except Exception:
    pass
PY
}

set_stamp() {
  "$py_sys" - "$stamp_file" "$1" "$2" <<'PY'
import json, pathlib, sys
p = pathlib.Path(sys.argv[1])
data = {}
if p.is_file():
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        data = {}
data[sys.argv[2]] = sys.argv[3]
p.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
PY
}

if [ ! -d .venv ]; then
  echo "== Creating main virtual environment (.venv) =="
  "$py_sys" -m venv .venv
fi
if [ -x .venv/Scripts/python.exe ]; then py=".venv/Scripts/python.exe"; else py=".venv/bin/python"; fi

core_hash="$(group_hash apps/api/requirements.txt apps/api/requirements-dev.txt apps/api/constraints-py312.txt)"
if [ "$(get_stamp core)" != "$core_hash" ]; then
  if [ "$offline" = 1 ]; then
    echo "WARN: Offline mode — reusing existing .venv for core dependencies."
  else
    echo "== Installing core & dev Python dependencies =="
    "$py" -m pip install -r apps/api/requirements-dev.txt -c apps/api/constraints-py312.txt
    set_stamp core "$core_hash"
  fi
else
  echo "[SKIP] Core Python dependencies unchanged."
fi

if [ "$with_media" = 1 ]; then
  mode="cu128"; [ "$cpu_only" = 1 ] && mode="cpu"
  media_hash="$(group_hash apps/api/requirements-media.txt apps/api/constraints-py312.txt):$mode"
  if [ "$(get_stamp media)" != "$media_hash" ]; then
    if [ "$offline" = 1 ]; then
      echo "WARN: Offline mode — skipping online media pip install."
    else
      echo "== Installing media dependencies ($mode) =="
      idx="https://download.pytorch.org/whl/$mode"
      "$py" -m pip install --index-url "$idx" torch==2.11.0
      "$py" -m pip install -r apps/api/requirements-media.txt -c apps/api/constraints-py312.txt
      set_stamp media "$media_hash"
    fi
  else
    echo "[SKIP] Media Python dependencies unchanged."
  fi
fi

if [ "$with_ocr" = 1 ]; then
  ocr_hash="$(group_hash apps/api/requirements-ocr.txt apps/api/constraints-paddle-py312.txt)"
  [ -d .venv-paddle ] || "$py_sys" -m venv .venv-paddle
  if [ -x .venv-paddle/Scripts/python.exe ]; then py_p=".venv-paddle/Scripts/python.exe"; else py_p=".venv-paddle/bin/python"; fi
  if [ "$(get_stamp ocr)" != "$ocr_hash" ]; then
    if [ "$offline" = 1 ]; then
      echo "WARN: Offline mode — skipping online PaddleOCR pip install."
    else
      echo "== Installing isolated PaddleOCR dependencies =="
      "$py_p" -m pip install -r apps/api/requirements-ocr.txt -c apps/api/constraints-paddle-py312.txt
      set_stamp ocr "$ocr_hash"
    fi
  else
    echo "[SKIP] PaddleOCR dependencies unchanged."
  fi
fi

web_hash="$(group_hash apps/web/package.json apps/web/package-lock.json)"
if [ "$(get_stamp web)" != "$web_hash" ] || [ ! -d apps/web/node_modules ]; then
  if [ "$offline" = 1 ] && [ -d apps/web/node_modules ]; then
    echo "[SKIP] Offline mode — reusing existing apps/web/node_modules."
  else
    echo "== Installing frontend dependencies =="
    if [ -f apps/web/package-lock.json ]; then
      if [ "$offline" = 1 ]; then (cd apps/web && npm ci --offline --no-audit --no-fund); else (cd apps/web && npm ci --no-audit --no-fund); fi
    else
      (cd apps/web && npm install --no-audit --no-fund)
    fi
    set_stamp web "$web_hash"
  fi
else
  echo "[SKIP] Frontend dependencies unchanged."
fi

if [ ! -f .env ]; then
  cp .env.example .env
  echo "Created .env from .env.example (edit locally; never commit)."
else
  echo "[SKIP] Existing .env preserved."
fi

if [ -n "$offline_bundle" ]; then
  echo "== Importing AI models from offline bundle =="
  args=(scripts/artifacts.py import-bundle --from "$offline_bundle")
  [ -n "$models_dir" ] && args+=(--models-dir "$models_dir")
  "$py" "${args[@]}"
elif [ "$with_models" = 1 ]; then
  echo "== Provisioning missing AI models =="
  args=(scripts/artifacts.py fetch)
  [ "$skip_ollama" = 1 ] && args+=(--skip-ollama)
  [ "$offline" = 1 ] && args+=(--offline)
  [ -n "$models_dir" ] && args+=(--models-dir "$models_dir")
  "$py" "${args[@]}" || echo "WARN: Some optional artifacts need follow-up."
  set_stamp models_manifest "$(group_hash models/artifacts.yaml)"
fi

echo "== Applying database migrations =="
PYTHONPATH=apps/api "$py" -m alembic -c database/alembic.ini upgrade head

echo "Setup complete. Launch: ./scripts/start-prod.sh (or ./scripts/dev.sh)"

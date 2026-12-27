#!/usr/bin/env bash
# DYNAMISM — development stack with hot reload & persistent Model Gateway.
# Keeps Gateway (:8100) separate so API/web reloads do not restart loaded AI models.
set -euo pipefail
root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$root"

no_gateway=0
no_reload=0
for arg in "$@"; do
  case "$arg" in
    --no-gateway) no_gateway=1 ;;
    --no-reload) no_reload=1 ;;
    *) echo "Unknown option: $arg (use --no-gateway or --no-reload)" >&2; exit 2 ;;
  esac
done

if [ -x .venv/Scripts/python.exe ]; then py=".venv/Scripts/python.exe"; else py=".venv/bin/python"; fi
[ -x "$py" ] || { echo "Run ./scripts/setup.sh first."; exit 1; }

export PYTHONPATH="$root/apps/api:$root"
export DYNAMISM_REPO_ROOT="$root"

pids=()
if [ "$no_gateway" = 0 ]; then
  if "$py" -c "import socket; s=socket.socket(); s.settimeout(0.3); exit(0 if s.connect_ex(('127.0.0.1',8100))==0 else 1)" 2>/dev/null; then
    echo "Model Gateway already running on http://127.0.0.1:8100 (kept alive across reloads)."
  else
    "$py" -m services.model_gateway.app &
    pids+=($!)
    sleep 2
  fi
fi

uvicorn_args=(-m uvicorn dynamism.main:app --host 127.0.0.1 --port 8000 --app-dir apps/api)
[ "$no_reload" = 0 ] && uvicorn_args+=(--reload --reload-dir apps/api)
"$py" "${uvicorn_args[@]}" &
pids+=($!)

"$py" -m dynamism.worker &
pids+=($!)

(cd apps/web && npm run dev) &
pids+=($!)

trap 'kill "${pids[@]}" 2>/dev/null || true' INT TERM
echo "Web http://127.0.0.1:3000 (HMR) | API http://127.0.0.1:8000/api/docs | Gateway http://127.0.0.1:8100/health"
echo "GitSync: ./scripts/update.sh --status (or --start --auto-integrate)"
wait

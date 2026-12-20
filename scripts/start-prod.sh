#!/usr/bin/env bash
# DYNAMISM — reproducible local production start (loopback only).
# Starts gateway (8100), API (8000), worker and web (3000) in the background.
# Logs and PID files are written under the data directory and .run/.
set -euo pipefail
root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$root"

if [ -x .venv/Scripts/python.exe ]; then py="$root/.venv/Scripts/python.exe"; elif [ -x .venv/bin/python ]; then py="$root/.venv/bin/python"; else
  echo "The virtual environment is missing. Run ./scripts/setup.sh first." >&2
  exit 1
fi

build=0
skip_build=0
for arg in "$@"; do
  case "$arg" in
    --build) build=1 ;;
    --skip-build) skip_build=1 ;;
    *) echo "Unknown option: $arg (use --build or --skip-build)" >&2; exit 2 ;;
  esac
done
if [ "$build" = 1 ] && [ "$skip_build" = 1 ]; then
  echo "Use either --build or --skip-build, not both." >&2
  exit 2
fi

if [ -n "${DYNAMISM_DATA_DIR:-}" ]; then
  data_dir="$DYNAMISM_DATA_DIR"
else
  case "$(uname -s)" in
    MINGW*|MSYS*|CYGWIN*) data_dir="${LOCALAPPDATA:-$HOME/AppData/Local}/Dynamism" ;;
    Darwin*) data_dir="$HOME/Library/Application Support/Dynamism" ;;
    *) data_dir="$HOME/.local/share/dynamism" ;;
  esac
fi
logs_dir="$data_dir/logs"
run_dir="$root/.run"
mkdir -p "$logs_dir" "$run_dir"

for name in gateway api worker web; do
  pid_file="$run_dir/$name.pid"
  if [ -f "$pid_file" ]; then
    old_pid="$(head -n 1 "$pid_file" 2>/dev/null || true)"
    if [ -n "$old_pid" ] && kill -0 "$old_pid" 2>/dev/null; then
      echo "DYNAMISM already appears to run ($name PID $old_pid). Run ./scripts/stop-prod.sh first." >&2
      exit 1
    fi
    rm -f "$pid_file"
  fi
done

if [ "$skip_build" = 0 ] && { [ "$build" = 1 ] || [ ! -f "apps/web/.next/BUILD_ID" ]; }; then
  echo "Building the production web application ..."
  (cd apps/web && npm run build)
fi

export PYTHONPATH="$root/apps/api:$root"
export DYNAMISM_REPO_ROOT="$root"
export DYNAMISM_REQUIRE_AUTH="${DYNAMISM_REQUIRE_AUTH:-true}"

start_process() {
  local name="$1"; shift
  "$@" >"$logs_dir/$name.out.log" 2>"$logs_dir/$name.err.log" &
  echo $! >"$run_dir/$name.pid"
  echo "Started $name PID $(cat "$run_dir/$name.pid")"
}

start_process gateway "$py" -m services.model_gateway.app
start_process api "$py" -m uvicorn dynamism.main:app --host 127.0.0.1 --port 8000 --app-dir apps/api

# Wait for the API to finish migrations before the worker opens the same SQLite file.
# Starting both together on a fresh data directory caused a table-creation race.
ready=0
for _ in $(seq 1 60); do
  if curl -fsS --max-time 2 http://127.0.0.1:8000/api/v1/health/ready >/dev/null 2>&1; then
    ready=1
    break
  fi
  sleep 0.5
done
if [ "$ready" != 1 ]; then
  echo "API readiness failed. See logs: $logs_dir" >&2
  "$root/scripts/stop-prod.sh" --quiet || true
  exit 1
fi

start_process worker "$py" -m dynamism.worker --poll-interval 1
(cd apps/web && exec node node_modules/next/dist/bin/next start --hostname 127.0.0.1 --port 3000) \
  >"$logs_dir/web.out.log" 2>"$logs_dir/web.err.log" &
echo $! >"$run_dir/web.pid"
echo "Started web PID $(cat "$run_dir/web.pid")"

web_ready=0
for _ in $(seq 1 40); do
  if curl -fsS --max-time 2 -o /dev/null http://127.0.0.1:3000 2>/dev/null; then
    web_ready=1
    break
  fi
  sleep 0.5
done
if [ "$web_ready" != 1 ]; then
  echo "Web start check failed. See logs: $logs_dir" >&2
  "$root/scripts/stop-prod.sh" --quiet || true
  exit 1
fi

echo ""
echo "Readiness: $(curl -fsS --max-time 5 http://127.0.0.1:8000/api/v1/health/ready)"
echo "Web:  http://127.0.0.1:3000"
echo "API:  http://127.0.0.1:8000/api/docs"
echo "Logs: $logs_dir"
echo "Stop with ./scripts/stop-prod.sh"

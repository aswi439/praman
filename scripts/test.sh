#!/usr/bin/env bash
# DYNAMISM — run every automated check. Stops at the first failure.
set -euo pipefail
root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$root"
if [ -x .venv/Scripts/python.exe ]; then py=".venv/Scripts/python.exe"; ruff=".venv/Scripts/ruff.exe"; else py=".venv/bin/python"; ruff=".venv/bin/ruff"; fi
export PYTHONPATH=apps/api

echo "== Python lint =="
"$ruff" check apps services tests benchmarks scripts
echo "== Python tests =="
"$py" -m pytest --cov=dynamism --cov-report=term-missing --cov-fail-under=60 -q
echo "== Frontend typecheck =="
(cd apps/web && npm run typecheck)
echo "== Frontend tests =="
(cd apps/web && npm test)
echo "== Frontend build =="
(cd apps/web && npm run build)
echo "All checks passed."

#!/usr/bin/env bash
# DYNAMISM — safe incremental developer update (Linux, macOS, Git Bash).
# Never discards uncommitted changes, resets history, or force-pushes.
set -euo pipefail
root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$root"

check_only=0
skip_pull=0
with_media=0
with_ocr=0
with_models=0
cpu_only=0
skip_ollama=0
offline=0
models_dir=""

while [ $# -gt 0 ]; do
  case "$1" in
    --check-only) check_only=1 ;;
    --skip-pull) skip_pull=1 ;;
    --with-media) with_media=1 ;;
    --with-ocr) with_ocr=1 ;;
    --with-models) with_models=1 ;;
    --cpu-only) cpu_only=1 ;;
    --skip-ollama) skip_ollama=1 ;;
    --offline) offline=1 ;;
    --models-dir) models_dir="$2"; shift ;;
    *) echo "Unknown option: $1" >&2; exit 2 ;;
  esac
  shift
done

[ -n "$models_dir" ] && export DYNAMISM_MODELS_DIR="$models_dir"
[ "$offline" = 1 ] && export DYNAMISM_OFFLINE_MODE="true"

echo "== [1/4] Git branch and working-tree safety check =="
branch="$(git rev-parse --abbrev-ref HEAD)"
upstream="$(git rev-parse --abbrev-ref --symbolic-full-name '@{u}' 2>/dev/null || true)"
dirty="$(git status --porcelain | wc -l | tr -d ' ')"
echo "Branch: $branch | Upstream: ${upstream:-'(none)'} | Uncommitted files: $dirty"

if [ "$skip_pull" = 0 ] && [ "$check_only" = 0 ] && [ "$offline" = 0 ]; then
  if [ "$dirty" != "0" ]; then
    echo "[SAFE-STOP] Working tree is dirty; skipping Git pull to protect your changes."
  elif [ -n "$upstream" ]; then
    git fetch --prune
    read -r ahead behind <<<"$(git rev-list --left-right --count "HEAD...$upstream")"
    if [ "$ahead" -gt 0 ] && [ "$behind" -gt 0 ]; then
      echo "ERROR: Branch diverged (ahead $ahead, behind $behind). Merge or rebase manually." >&2
      exit 1
    elif [ "$behind" -gt 0 ]; then
      git merge --ff-only "$upstream"
    else
      echo "Already up to date (ahead $ahead)."
    fi
  fi
fi

echo "== [2/4] Comparing dependency & model manifests =="
py_sys="$(command -v python3 || command -v python)"
changed_core_or_web=0
"$py_sys" - <<'PY' || changed_core_or_web=1
import hashlib, json, pathlib, sys
root = pathlib.Path(".")
stamp_file = root / ".run" / "deps.stamp"
stamps = {}
if stamp_file.is_file():
    try: stamps = json.loads(stamp_file.read_text(encoding="utf-8"))
    except Exception: stamps = {}

def ghash(paths):
    h = hashlib.sha256()
    for rel in paths:
        p = root / rel
        h.update(f"{rel}={hashlib.sha256(p.read_bytes()).hexdigest() if p.is_file() else 'MISSING'}\n".encode())
    return h.hexdigest()

groups = {
    "core": ghash(["apps/api/requirements.txt", "apps/api/requirements-dev.txt", "apps/api/constraints-py312.txt"]),
    "media": ghash(["apps/api/requirements-media.txt", "apps/api/constraints-py312.txt"]),
    "ocr": ghash(["apps/api/requirements-ocr.txt", "apps/api/constraints-paddle-py312.txt"]),
    "web": ghash(["apps/web/package.json", "apps/web/package-lock.json"]),
    "models_manifest": ghash(["models/artifacts.yaml"]),
}
dirty = False
for k, v in groups.items():
    st = "UNSTAMPED" if k not in stamps else ("CHANGED" if stamps[k] != v else "UNCHANGED")
    print(f"  {k:<16} {st}")
    if st != "UNCHANGED" and k in {"core", "web"}:
        dirty = True
sys.exit(1 if dirty else 0)
PY

if [ "$check_only" = 0 ]; then
  if [ "$changed_core_or_web" = 1 ] || [ "$with_media" = 1 ] || [ "$with_ocr" = 1 ] || [ "$with_models" = 1 ]; then
    echo "== [3/4] Running incremental setup =="
    args=()
    [ "$with_media" = 1 ] && args+=(--with-media)
    [ "$with_ocr" = 1 ] && args+=(--with-ocr)
    [ "$with_models" = 1 ] && args+=(--with-models)
    [ "$cpu_only" = 1 ] && args+=(--cpu-only)
    [ "$skip_ollama" = 1 ] && args+=(--skip-ollama)
    [ "$offline" = 1 ] && args+=(--offline)
    [ -n "$models_dir" ] && args+=(--models-dir "$models_dir")
    ./scripts/setup.sh "${args[@]}"
  else
    echo "== [3/4] No core/web changes — running DB migrations only =="
    if [ -x .venv/Scripts/python.exe ]; then py=".venv/Scripts/python.exe"; else py=".venv/bin/python"; fi
    PYTHONPATH=apps/api "$py" -m alembic -c database/alembic.ini upgrade head
  fi
fi

echo "== [4/4] Validating model readiness =="
if [ -x .venv/Scripts/python.exe ]; then py=".venv/Scripts/python.exe"; else py=".venv/bin/python"; fi
art_args=(scripts/artifacts.py verify --quick)
[ "$skip_ollama" = 1 ] && art_args+=(--skip-ollama)
[ -n "$models_dir" ] && art_args+=(--models-dir "$models_dir")
"$py" "${art_args[@]}" || echo "WARN: Some optional model artifacts are missing or outdated."

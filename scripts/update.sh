#!/usr/bin/env bash
# DYNAMISM — safe incremental developer update & workspace-independent Git sync (Linux/macOS/Git Bash).
# Operates independently of VS Code, Antigravity chat, frontend, and backend.
# Never discards uncommitted changes, switches branches, resets history, auto-pushes, or force-pushes.
set -euo pipefail
root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$root"

check_only=0; skip_pull=0; integrate_main=0
cmd_start=0; cmd_stop=0; cmd_pause=0; cmd_resume=0; cmd_status=0
watch=0; auto_integrate=0; interval=60; max_iter=0; base_ref=""
with_media=0; with_ocr=0; with_models=0; cpu_only=0; skip_ollama=0; offline=0; models_dir=""

while [ $# -gt 0 ]; do
  case "$1" in
    --check-only) check_only=1 ;;
    --skip-pull) skip_pull=1 ;;
    --integrate-main) integrate_main=1 ;;
    --start) cmd_start=1 ;;
    --stop) cmd_stop=1 ;;
    --pause) cmd_pause=1 ;;
    --resume) cmd_resume=1 ;;
    --status) cmd_status=1 ;;
    --watch) watch=1 ;;
    --auto-integrate) auto_integrate=1 ;;
    --interval) interval="$2"; shift ;;
    --max-iterations) max_iter="$2"; shift ;;
    --base-ref) base_ref="$2"; shift ;;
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

[ "$interval" -ge 5 ] || { echo "--interval must be at least 5." >&2; exit 2; }
[ -n "$models_dir" ] && export DYNAMISM_MODELS_DIR="$models_dir"
[ "$offline" = 1 ] && export DYNAMISM_OFFLINE_MODE="true"

run_dir="$root/.run"
mkdir -p "$run_dir"
pid_file="$run_dir/git-sync.pid"
lock_dir="$run_dir/git-sync.lock.d"
pause_file="$run_dir/git-sync.pause"
status_file="$run_dir/git-sync.status.json"
log_file="$run_dir/git-sync.log"

log_msg() {
  local level="$1" msg="$2"
  local ts; ts="$(date '+%Y-%m-%d %H:%M:%S')"
  local line="[$ts] [$level] $msg"
  printf '%s\n' "$line" >>"$log_file"
  printf '%s\n' "$line"
}

save_status() {
  local state="$1" msg="$2" branch="$3"
  printf '{"state":"%s","pid":%d,"branch":"%s","message":"%s","updated_at":"%s"}\n' \
    "$state" "$$" "$branch" "${msg//\"/\'}" "$(date -u '+%Y-%m-%dT%H:%M:%SZ')" >"$status_file.tmp"
  mv -f "$status_file.tmp" "$status_file"
}

watcher_pid() {
  [ -f "$pid_file" ] || { echo 0; return; }
  local p; p="$(head -n 1 "$pid_file" 2>/dev/null | tr -d '[:space:]' || true)"
  if [ -n "$p" ] && kill -0 "$p" 2>/dev/null; then echo "$p"; else rm -f "$pid_file"; echo 0; fi
}

acquire_lock() {
  if mkdir "$lock_dir" 2>/dev/null; then
    echo "$$" >"$lock_dir/pid"
    return 0
  fi
  local holder; holder="$(cat "$lock_dir/pid" 2>/dev/null | tr -d '[:space:]' || true)"
  if [ -n "$holder" ] && kill -0 "$holder" 2>/dev/null; then return 1; fi
  rm -rf "$lock_dir"
  mkdir "$lock_dir" 2>/dev/null && echo "$$" >"$lock_dir/pid"
}

release_lock() {
  local holder; holder="$(cat "$lock_dir/pid" 2>/dev/null | tr -d '[:space:]' || true)"
  [ "$holder" = "$$" ] && rm -rf "$lock_dir" || true
}

resolve_base_ref() {
  if [ -n "$base_ref" ]; then echo "$base_ref"; return; fi
  for c in praman/main origin/main origin/master; do
    if git rev-parse --verify "refs/remotes/$c" >/dev/null 2>&1; then echo "$c"; return; fi
  done
}

in_progress_ops() {
  local gd ops=""
  gd="$(git rev-parse --git-dir)"
  for m in MERGE_HEAD REBASE_HEAD rebase-merge rebase-apply CHERRY_PICK_HEAD BISECT_LOG; do
    [ -e "$gd/$m" ] && ops="$ops $m"
  done
  echo "${ops# }"
}

reload_guidance() {
  local before="$1" after="$2"
  [ -n "$before" ] && [ -n "$after" ] && [ "$before" != "$after" ] || return 0
  local files; files="$(git diff --name-only "$before..$after" 2>/dev/null || true)"
  [ -n "$files" ] || return 0
  echo "$files" | grep -q '^apps/web/' && ! echo "$files" | grep -qE '^apps/web/package(-lock)?\.json$' && \
    log_msg "ACTION" "HMR: apps/web changed -> Next.js Fast Refresh applies automatically." || true
  echo "$files" | grep -q '^apps/api/dynamism/' && \
    log_msg "ACTION" "RELOAD: API code changed -> uvicorn --reload in dev.sh reloads automatically (Gateway stays up)." || true
  echo "$files" | grep -qE '^apps/api/dynamism/(worker\.py|services/(deliverables|orchestration|understanding|speech|video)/)|^catalog/' && \
    log_msg "ACTION" "RESTART_WORKER: Worker/pipeline/catalog changed -> restart worker only." || true
  echo "$files" | grep -qE '^services/model_gateway/|^models/(registry|routing)\.yaml$' && \
    log_msg "ACTION" "RESTART_GATEWAY: Model Gateway or registry changed -> controlled restart of Gateway (:8100)." || true
  echo "$files" | grep -qE '^apps/api/(requirements|constraints).*\.txt$|^apps/web/package(-lock)?\.json$' && \
    log_msg "ACTION" "DEPS_CHANGED: Manifests changed -> run ./scripts/update.sh --skip-pull." || true
  echo "$files" | grep -qE '^database/migrations/' && \
    log_msg "ACTION" "DB_MIGRATION: Migrations changed -> run alembic upgrade head." || true
  echo "$files" | grep -q '^models/artifacts\.yaml$' && \
    log_msg "ACTION" "MODELS_CHANGED: models/artifacts.yaml changed -> run scripts/artifacts.py status." || true
  echo "$files" | grep -q '^\.env\.example$' && \
    log_msg "ACTION" "CONFIG_CHANGED: .env.example changed -> compare against your local .env manually." || true
}

if [ "$cmd_pause" = 1 ]; then
  date -u '+%Y-%m-%dT%H:%M:%SZ' >"$pause_file"
  log_msg "PAUSED" "Automatic synchronization paused (.run/git-sync.pause created)."
  exit 0
fi
if [ "$cmd_resume" = 1 ]; then
  rm -f "$pause_file"
  log_msg "RESUMED" "Automatic synchronization resumed."
  exit 0
fi
if [ "$cmd_stop" = 1 ]; then
  wp="$(watcher_pid)"
  if [ "$wp" = "0" ]; then echo "Background Git sync watcher is not running."; exit 0; fi
  kill "$wp" 2>/dev/null || true
  rm -f "$pid_file"
  save_status "stopped" "Stopped by user." "$(git rev-parse --abbrev-ref HEAD)"
  log_msg "STOPPED" "Stopped background Git sync watcher (PID $wp)."
  exit 0
fi
if [ "$cmd_status" = 1 ]; then
  wp="$(watcher_pid)"
  branch="$(git rev-parse --abbrev-ref HEAD)"
  upstream="$(git rev-parse --abbrev-ref --symbolic-full-name '@{u}' 2>/dev/null || true)"
  base="$(resolve_base_ref)"
  dirty="$(git status --porcelain | wc -l | tr -d ' ')"
  ops="$(in_progress_ops)"
  echo "== DYNAMISM Git Sync Status =="
  echo "  Watcher:     $([ "$wp" != "0" ] && echo "RUNNING (PID $wp)" || echo "STOPPED")"
  echo "  Paused:      $([ -f "$pause_file" ] && echo "YES" || echo "NO")"
  echo "  Branch:      $branch | Upstream: ${upstream:-'(none)'} | Base main: ${base:-'(none)'}"
  echo "  WorkingTree: $([ "$dirty" = "0" ] && echo "CLEAN" || echo "$dirty uncommitted file(s)")${ops:+ | active ops: $ops}"
  [ -f "$status_file" ] && echo "  LastStatus:  $(cat "$status_file")"
  [ -f "$log_file" ] && { echo ""; tail -n 10 "$log_file"; }
  exit 0
fi
if [ "$cmd_start" = 1 ]; then
  wp="$(watcher_pid)"
  if [ "$wp" != "0" ]; then echo "Background Git sync watcher already running (PID $wp)."; exit 0; fi
  args=(--watch --interval "$interval")
  [ "$auto_integrate" = 1 ] && args+=(--auto-integrate)
  [ -n "$base_ref" ] && args+=(--base-ref "$base_ref")
  [ "$offline" = 1 ] && args+=(--offline)
  [ -n "$models_dir" ] && args+=(--models-dir "$models_dir")
  [ "$skip_ollama" = 1 ] && args+=(--skip-ollama)
  nohup "$0" "${args[@]}" >>"$log_file" 2>&1 &
  echo $! >"$pid_file"
  log_msg "STARTED" "Background Git sync watcher started (PID $(cat "$pid_file"), interval=${interval}s, auto_integrate=$auto_integrate)."
  exit 0
fi

resolved_base="$(resolve_base_ref)"

run_sync_cycle() {
  local allow_auto="$1"
  local branch upstream dirty ops remotes failed up_ahead up_behind base_behind before after
  branch="$(git rev-parse --abbrev-ref HEAD)"
  upstream="$(git rev-parse --abbrev-ref --symbolic-full-name '@{u}' 2>/dev/null || true)"
  dirty="$(git status --porcelain | wc -l | tr -d ' ')"
  ops="$(in_progress_ops)"
  if [ -f "$pause_file" ]; then
    log_msg "PAUSED" "Sync paused on '$branch'."
    save_status "paused" "Paused by user/agent." "$branch"; return 0
  fi
  if [ "$offline" = 1 ]; then
    log_msg "OFFLINE" "Offline mode enabled — fetch paused."
    save_status "offline" "Offline mode enabled." "$branch"; return 0
  fi
  remotes=""
  [ -n "$upstream" ] && remotes="$remotes ${upstream%%/*}"
  [ -n "$resolved_base" ] && remotes="$remotes ${resolved_base%%/*}"
  failed=0
  for r in $(echo "$remotes" | tr ' ' '\n' | sort -u | grep . || true); do
    if ! git fetch --prune "$r" >/dev/null 2>&1; then
      log_msg "OFFLINE" "Cannot reach remote '$r' — pausing sync."
      save_status "offline" "Remote $r unreachable." "$branch"
      failed=1; break
    fi
  done
  [ "$failed" = 0 ] || return 0

  up_ahead=0; up_behind=0; base_behind=0
  [ -n "$upstream" ] && read -r up_ahead up_behind <<<"$(git rev-list --left-right --count "HEAD...$upstream")"
  [ -n "$resolved_base" ] && read -r _ base_behind <<<"$(git rev-list --left-right --count "HEAD...$resolved_base")"
  if [ "$up_behind" -eq 0 ] && { [ -z "$resolved_base" ] || [ "$resolved_base" = "$upstream" ] || [ "$base_behind" -eq 0 ]; }; then
    log_msg "OK" "Up to date on '$branch' (dirty: $dirty)."
    save_status "up_to_date" "Up to date." "$branch"; return 0
  fi
  if [ "$allow_auto" != "1" ]; then
    log_msg "UPDATE" "Incoming commits (upstream behind=$up_behind, base($resolved_base) behind=$base_behind)."
    save_status "update_available" "upstream behind=$up_behind base behind=$base_behind" "$branch"; return 0
  fi
  if [ -n "$ops" ]; then
    log_msg "BLOCKED" "Active Git operation ($ops); paused."
    save_status "blocked_in_progress" "Active op: $ops" "$branch"; return 0
  fi
  if [ "$dirty" != "0" ]; then
    log_msg "BLOCKED" "Working tree dirty ($dirty file(s)); auto-integration paused."
    save_status "blocked_dirty" "Dirty tree: $dirty file(s)" "$branch"; return 0
  fi

  before="$(git rev-parse HEAD)"
  if [ "$up_behind" -gt 0 ]; then
    if [ "$up_ahead" -gt 0 ]; then
      log_msg "BLOCKED" "Diverged from $upstream (ahead=$up_ahead behind=$up_behind)."
      save_status "diverged" "Diverged from $upstream." "$branch"; return 0
    fi
    git merge --ff-only "$upstream" >/dev/null
  fi
  [ -n "$resolved_base" ] && read -r _ base_behind <<<"$(git rev-list --left-right --count "HEAD...$resolved_base")"
  if [ -n "$resolved_base" ] && [ "$resolved_base" != "$upstream" ] && [ "$base_behind" -gt 0 ]; then
    if ! out="$(git merge-tree --write-tree --name-only HEAD "$resolved_base" 2>&1)"; then
      log_msg "CONFLICT" "Auto-integration paused: merge with $resolved_base would conflict."
      save_status "conflict" "Conflict preflight failed vs $resolved_base." "$branch"; return 0
    fi
    git merge --no-edit "$resolved_base" >/dev/null
  fi
  after="$(git rev-parse HEAD)"
  log_msg "SYNCED" "Synced '$branch' ($before -> $after)."
  reload_guidance "$before" "$after"
  save_status "synced" "Synced $before -> $after" "$branch"
}

if [ "$watch" = 1 ]; then
  wp="$(watcher_pid)"
  if [ "$wp" != "0" ] && [ "$wp" != "$$" ]; then
    log_msg "LOCKED" "Another watcher is already running (PID $wp)."
    exit 1
  fi
  echo "$$" >"$pid_file"
  trap 'release_lock; [ "$(cat "$pid_file" 2>/dev/null || true)" = "$$" ] && rm -f "$pid_file" || true' EXIT INT TERM
  iter=0
  while true; do
    iter=$((iter + 1))
    if acquire_lock; then
      run_sync_cycle "$auto_integrate" || true
      release_lock
    else
      log_msg "LOCKED" "Workspace lock held — skipping cycle."
    fi
    [ "$max_iter" -gt 0 ] && [ "$iter" -ge "$max_iter" ] && break
    sleep "$interval"
  done
  exit 0
fi

if ! acquire_lock; then
  echo "Another update/sync process holds $lock_dir. Retry in a moment." >&2
  exit 1
fi
trap 'release_lock' EXIT INT TERM

before_head="$(git rev-parse HEAD)"
echo "== [1/4] Git branch, remote & working-tree safety check =="
branch="$(git rev-parse --abbrev-ref HEAD)"
upstream="$(git rev-parse --abbrev-ref --symbolic-full-name '@{u}' 2>/dev/null || true)"
dirty="$(git status --porcelain | wc -l | tr -d ' ')"
ops="$(in_progress_ops)"
echo "Branch: $branch | Upstream: ${upstream:-'(none)'} | Base main: ${resolved_base:-'(none)'} | Uncommitted: $dirty"

if [ "$skip_pull" = 0 ] && [ "$offline" = 0 ]; then
  failed=0
  remotes=""
  [ -n "$upstream" ] && remotes="$remotes ${upstream%%/*}"
  [ -n "$resolved_base" ] && remotes="$remotes ${resolved_base%%/*}"
  for r in $(echo "$remotes" | tr ' ' '\n' | sort -u | grep . || true); do
    if ! git fetch --prune "$r" >/dev/null 2>&1; then
      echo "WARN: Offline or unreachable remote '$r'. Skipping network sync."
      failed=1
    fi
  done
  if [ "$failed" = 0 ]; then
    up_ahead=0; up_behind=0; base_behind=0
    [ -n "$upstream" ] && read -r up_ahead up_behind <<<"$(git rev-list --left-right --count "HEAD...$upstream")"
    [ -n "$resolved_base" ] && read -r _ base_behind <<<"$(git rev-list --left-right --count "HEAD...$resolved_base")"
    if [ "$check_only" = 1 ]; then
      echo "[CHECK] upstream ahead=$up_ahead behind=$up_behind | base($resolved_base) behind=$base_behind"
    elif [ -n "$ops" ]; then
      echo "[SAFE-STOP] Active Git operation in progress ($ops)."
    elif [ "$dirty" != "0" ]; then
      echo "[SAFE-STOP] Working tree is dirty; skipping Git pull/merge."
    elif [ "$integrate_main" = 1 ]; then
      [ -n "$resolved_base" ] || { echo "ERROR: No base main ref found. Pass --base-ref <remote/branch>." >&2; exit 1; }
      if [ "$base_behind" -eq 0 ]; then
        echo "Branch '$branch' already contains the latest $resolved_base."
      else
        if ! out="$(git merge-tree --write-tree --name-only HEAD "$resolved_base" 2>&1)"; then
          echo "SAFE-STOP: Merging $resolved_base into '$branch' would conflict:" >&2
          echo "$out" | tail -n +2 >&2
          exit 2
        fi
        git merge --no-edit "$resolved_base"
      fi
    elif [ -n "$upstream" ]; then
      if [ "$up_ahead" -gt 0 ] && [ "$up_behind" -gt 0 ]; then
        echo "ERROR: Branch diverged (ahead $up_ahead, behind $up_behind). Merge or rebase manually." >&2
        exit 1
      elif [ "$up_behind" -gt 0 ]; then
        git merge --ff-only "$upstream"
      else
        echo "Already up to date with $upstream (ahead $up_ahead)."
      fi
    fi
  fi
fi

after_head="$(git rev-parse HEAD)"
reload_guidance "$before_head" "$after_head"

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
    if st != "UNCHANGED" and k in {"core", "web"}: dirty = True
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

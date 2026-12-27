# DYNAMISM — GitHub Team Collaboration & Continuous Local Workspace Sync

Every developer clones the lightweight repository (~13 MB working tree) **once**, keeps that single permanent folder open in **Antigravity Agent/Chat**, works on their assigned feature branch, and receives eligible conflict-free updates from the repository's `main` branch automatically — without downloading ZIP files, extracting copies, or switching workspaces.

## Architecture: Workspace-Independent Sync (No VS Code Dependency)

- **Primary mechanism:** OS-level background polling loop built right into [update.ps1](../scripts/update.ps1) / [update.sh](../scripts/update.sh). It runs independently of VS Code, Antigravity's active chat session, the frontend, and the backend.
- **Why not Antigravity Scheduled Automations or `.vscode/settings.json`?**
  - Antigravity Scheduled Automations launch a fresh LLM conversation per cron tick — unnecessary token cost and tied to the app running.
  - `.vscode/settings.json` is retained only for **optional** compatibility if someone also opens the repo in a VS Code-based editor; it is **not** the primary sync mechanism.
- **Single-instance & race safety (`.run/`, gitignored):**
  - `.run/git-sync.pid` — prevents duplicate background watchers for the same folder.
  - `.run/git-sync.lock` (`.lock.d/` on Bash) — prevents concurrent sync/update runs on the same working tree (auto-recovers stale locks from dead PIDs).
  - `.run/git-sync.pause` — instant pause/resume flag during intensive manual or AI-agent edits.
  - `.run/git-sync.status.json` — live machine-readable status, conflicts, and reload guidance.
  - `.run/git-sync.log` — timestamped activity & error log (auto-trimmed above 512 KB).

## Repository Remotes (Verify Before Syncing)

On the owner's local clone, two remotes currently exist:

| Remote | URL | Default branch | Purpose |
|---|---|---|---|
| `praman` | `https://github.com/aswi439/praman.git` | `praman/main` | **Primary team repository** (owner: `@aswi439`) |
| `origin` | `https://github.com/Balaji210907/dynamism.git` | `origin/master` | Earlier historical remote (local `master` currently tracks `origin/master`) |

`update.ps1` / `update.sh` auto-detect the base `main` ref in order: `praman/main` → `origin/main` → `origin/master` (override any time with `-BaseRef <remote/branch>`). We never rename branches or change upstream tracking automatically; if you want local `master` to track `praman/main` directly, run:

```powershell
git branch --set-upstream-to=praman/main master
```

## Synchronization Controls

| Action | Windows PowerShell | Linux / macOS / Git Bash |
|---|---|---|
| Start background fetch-only watcher (60s) | `.\scripts\update.ps1 -Start` | `./scripts/update.sh --start` |
| Start **safe automatic integration** (60s) | `.\scripts\update.ps1 -Start -AutoIntegrate` | `./scripts/update.sh --start --auto-integrate` |
| Custom interval / base ref | `.\scripts\update.ps1 -Start -AutoIntegrate -IntervalSeconds 60 -BaseRef praman/main` | `./scripts/update.sh --start --auto-integrate --interval 60 --base-ref praman/main` |
| Pause during intensive edits / AI-agent tasks | `.\scripts\update.ps1 -Pause` | `./scripts/update.sh --pause` |
| Resume paused sync | `.\scripts\update.ps1 -Resume` | `./scripts/update.sh --resume` |
| Inspect live status & recent log | `.\scripts\update.ps1 -Status` | `./scripts/update.sh --status` |
| Stop background watcher | `.\scripts\update.ps1 -Stop` | `./scripts/update.sh --stop` |
| Manual sync immediately (own upstream + deps + DB) | `.\scripts\update.ps1` | `./scripts/update.sh` |
| Manual merge of `main` into current feature branch | `.\scripts\update.ps1 -IntegrateMain` | `./scripts/update.sh --integrate-main` |
| Read-only check | `.\scripts\update.ps1 -CheckOnly` | `./scripts/update.sh --check-only` |

### Safe Automatic Integration Guarantees

Before `-AutoIntegrate` (or `-IntegrateMain`) modifies any file, it checks ALL of the following:
1. Not paused (`.run/git-sync.pause` absent) and not in `-Offline` / `DYNAMISM_OFFLINE_MODE=true`.
2. Working tree is **100% clean** (`git status --porcelain` empty) — protects developer and Antigravity agent edits automatically.
3. No Git operation is in progress (`MERGE_HEAD`, `REBASE_HEAD`, `rebase-merge`, `rebase-apply`, `CHERRY_PICK_HEAD`, `BISECT_LOG`).
4. Mutual-exclusion lock acquired (`.run/git-sync.lock`).
5. **Own upstream update** uses `--ff-only` only (never auto-merges diverged upstream history).
6. **Main-to-feature-branch integration** runs a read-only `git merge-tree --write-tree --name-only HEAD <baseRef>` preflight first; if ANY conflict would occur, it logs the exact filenames, pauses, and leaves the working tree untouched.
7. Never switches branches, stashes, discards edits, resets history, auto-pushes, or silently runs `pip`/`npm`/model downloads inside the background loop.

## Hot Reload vs. Controlled Restart (Keeping AI Models Alive)

Run the development stack with:

```powershell
.\scripts\dev.ps1        # Starts/reuses persistent Gateway (:8100), API (--reload), Worker, Web (HMR)
```

| Updated paths detected after sync | Behavior |
|---|---|
| `apps/web/**` (non-package files) | **Next.js Fast Refresh / HMR** updates automatically. |
| `apps/api/dynamism/**` (API routes/logic) | **`uvicorn --reload`** reloads API automatically; **Model Gateway `:8100` stays up**. |
| `worker.py`, `services/{deliverables,orchestration,understanding,speech,video}/`, `catalog/` | **Restart worker only** (keep Gateway `:8100` running). |
| `services/model_gateway/`, `models/{registry,routing}.yaml` | **Controlled restart of Model Gateway (`:8100`)** required. |
| `apps/api/{requirements,constraints}*.txt`, `apps/web/package-lock.json` | Run `.\scripts\update.ps1 -SkipPull` (plus `-WithMedia` / `-WithOcr` if those changed). |
| `database/migrations/` | Run `.\scripts\migrate.ps1` (preserves existing data). |
| `models/artifacts.yaml` | Run `.\.venv\Scripts\python.exe scripts\artifacts.py status` (unchanged models reused). |
| `.env.example` | Compare new keys with your local `.env` manually (never overwritten). |

## Repository Owner Workflow (`@aswi439`)

1. **Add collaborators:** On GitHub (`Settings → Collaborators`), invite each developer by GitHub username.
2. **Protect `main`:** Under `Settings → Branches` (or Rulesets), enable:
   - Require a pull request before merging (at least 1 review; Code Owners review using [.github/CODEOWNERS](../.github/CODEOWNERS) where supported).
   - Block force-pushes and branch deletion on `main`.
3. **Review & merge PRs:** Every PR automatically loads [.github/pull_request_template.md](../.github/pull_request_template.md). Verify tests, single Alembic head, lockfiles/manifests, and offline safety before merging.
4. **Publish updates:** Merging to `main` (or pushing directly as maintainer) automatically makes the commits visible to every developer's `-Start -AutoIntegrate` watcher within ~60 seconds.
5. **Communicate non-code changes:** Mention in the PR/team chat if a merge changes `requirements*.txt`, `database/migrations/`, `models/artifacts.yaml`, `.env.example`, or `services/model_gateway/`.
6. **Resolve integration conflicts:** Ask the branch author to run `git fetch && git merge <baseRef>`, resolve locally, re-run `.\scripts\test.ps1`, and push back to their PR branch.

## Developer Workflow (One Permanent Folder)

1. Clone once (`git clone https://github.com/aswi439/praman.git && cd praman`) and open that folder in Antigravity.
2. Create/check out your branch: `git checkout -b feat/your-task`.
3. Run one-time setup: `.\scripts\setup.ps1 -WithMedia -WithOcr -WithModels` (see [DEVELOPER_ONBOARDING.md](DEVELOPER_ONBOARDING.md)).
4. Start continuous safe sync: `.\scripts\update.ps1 -Start -AutoIntegrate`.
5. Launch the local app: `.\scripts\dev.ps1`.
6. Pause before large multi-step AI-agent edits if desired (`.\scripts\update.ps1 -Pause`), then resume after committing (`.\scripts\update.ps1 -Resume`).
7. Commit and push only your feature branch (`git push -u origin feat/your-task` — note fresh clones name the primary remote `origin`), then open a PR into `main`.
8. When offline, the watcher logs `[OFFLINE]` and retries automatically — local app execution, AI inference, document processing, and local `git commit` keep working normally.

## Sharing AI Models Across Branches (Zero Redownloads)

Keep weights outside the repo with `DYNAMISM_MODELS_DIR` (e.g., `D:\DynamismModels`). Every runtime module (`paths.models_dir()`, Model Gateway, Transformers, PaddleOCR, Whisper, Diarization, Kokoro/Indic Tiny TTS) reads `DYNAMISM_MODELS_DIR`, and Ollama models are shared machine-wide.

If two active branches require conflicting Python/Node packages, use `git worktree add ..\dynamism-branch-b feat/branch-b` so each worktree gets its own `.venv` / `node_modules` while sharing the exact same `DYNAMISM_MODELS_DIR`.

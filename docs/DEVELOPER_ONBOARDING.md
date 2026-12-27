# DYNAMISM — Developer Onboarding

Clone a lightweight (~13 MB source tree) Git repository, provision dependencies and local AI models independently, and run completely offline.

## Prerequisites

- **Git** (2.40+)
- **Python 3.12.x** (`pyproject.toml` pins `>=3.12,<3.13`)
- **Node.js 20+** and `npm`
- **Ollama** (for `qwen3:4b-instruct-2507-q4_K_M` and `nomic-embed-text:latest`)
- **FFmpeg** (optional, required for MP3 encoding and video outputs)
- **Disk space**: ~1.5 GB for base API + Web, ~16+ GB for full CUDA + OCR + local model stack (plus ~2.8 GB in Ollama)

## 1. Fresh Clone & Branch Selection

```powershell
git clone https://github.com/Balaji210907/dynamism.git
cd dynamism
git checkout -b feat/my-feature
```

## 2. One-Command Setup (Provisioning Mode)

### Fast core setup (API + Web + DB only)
```powershell
# Windows PowerShell
.\scripts\setup.ps1

# Linux / macOS / Git Bash
./scripts/setup.sh
```

### Full offline AI setup (media + isolated PaddleOCR + all models)
```powershell
# Windows PowerShell (GPU / CUDA 12.8)
.\scripts\setup.ps1 -WithMedia -WithOcr -WithModels

# Windows PowerShell (CPU only)
.\scripts\setup.ps1 -WithMedia -WithOcr -WithModels -CpuOnly

# Linux / macOS / Git Bash
./scripts/setup.sh --with-media --with-ocr --with-models
```

### Shared model cache across multiple clones or branches
Point `DYNAMISM_MODELS_DIR` at one folder outside the repository so you never duplicate ~8.7 GB of weights:
```powershell
.\scripts\setup.ps1 -WithMedia -WithOcr -WithModels -ModelsDir D:\DynamismModels
```
Then add `DYNAMISM_MODELS_DIR=D:\DynamismModels` to your local `.env` (gitignored).

### Air-gapped / offline installation from a pre-built bundle
```powershell
.\scripts\setup.ps1 -Offline -OfflineBundle D:\dynamism-offline-v1
```

## 3. Check Model & Runtime Readiness

```powershell
.\.venv\Scripts\python.exe scripts\artifacts.py status
.\.venv\Scripts\python.exe scripts\artifacts.py verify --quick
.\.venv\Scripts\python.exe scripts\artifacts.py verify           # Full SHA-256 verification
```

## 4. Enable Continuous Workspace Sync (Optional, Recommended for Teams)

Keep this same local folder in Antigravity and receive safe, conflict-free commits from `main` automatically every 60 seconds (runs as an independent OS background process — no VS Code dependency):

```powershell
.\scripts\update.ps1 -Start -AutoIntegrate   # Start safe auto-sync (clean tree + conflict-free only)
.\scripts\update.ps1 -Status                 # Check status, divergence, and reload/restart guidance
.\scripts\update.ps1 -Pause                  # Pause during intensive editing / AI-agent tasks
.\scripts\update.ps1 -Resume                 # Resume sync
.\scripts\update.ps1 -Stop                   # Stop background watcher
```

## 5. Launch Offline Runtime

```powershell
# Development stack with hot reload + persistent Model Gateway (:8100 kept alive across reloads)
.\scripts\dev.ps1

# Full production-mode local stack: Model Gateway (:8100), API (:8000), Worker, Web (:3000)
.\scripts\start-prod.ps1

# Health check
.\scripts\check-health.ps1
```

Set `DYNAMISM_OFFLINE_MODE=true` in `.env` after provisioning to guarantee strict offline behavior (refuses any fallback download attempt if a model cache is missing).

## 6. Daily Incremental Updates

```powershell
.\scripts\update.ps1 -CheckOnly      # Read-only status report
.\scripts\update.ps1                 # Safe ff-only pull + changed deps + DB migration + check
.\scripts\update.ps1 -IntegrateMain  # Conflict-preflighted merge of main into your feature branch
.\scripts\update.ps1 -SkipPull       # Re-check deps/DB/models without touching Git
```

`update.ps1` / `update.sh` refuse to pull/merge over uncommitted changes or active rebases/merges, never stash or discard your work, never reset history, pause gracefully offline, and skip `pip`/`npm` completely when dependency manifests are unchanged.

## 6. Local Data & Secrets

- SQLite DB and blobs live outside the repo:
  - Windows: `%LOCALAPPDATA%\Dynamism\dynamism.db`
  - Linux: `~/.local/share/dynamism/dynamism.db`
  - macOS: `~/Library/Application Support/Dynamism/dynamism.db`
- Backup/restore: `python scripts/backup_restore.py backup` / `verify` / `restore`
- Never commit `.env`, `.db`, `blobs/`, API tokens, or `HF_TOKEN`.

## 7. Troubleshooting

- **Python version mismatch**: `setup.ps1` enforces Python 3.12.x (`py -3.12 -m venv .venv` if multiple Pythons are installed).
- **Interrupted model download**: Re-run `.\.venv\Scripts\python.exe scripts\artifacts.py fetch`. HTTP downloads resume automatically from `.part` files and atomically swap only after SHA-256 verification passes.
- **Corrupt model file**: `artifacts.py verify` reports the failing file and `artifacts.py fetch` re-downloads only that artifact (moving corrupt `.part` files to `.corrupt`).
- **Missing PaddleOCR cache**: Warm once online using `.\.venv-paddle\Scripts\python.exe scripts\paddle_ocr_worker.py --health`, or import from an offline bundle.

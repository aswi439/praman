# Rebuild the local environment after clone

This repository tracks only lightweight source code, tests, configs, docs, static assets,
catalogue definitions, migrations, benchmark results, lockfiles, and model manifests
(~13 MB working tree). Heavyweight virtual environments, build outputs, local user data,
and AI model weights stay outside Git and are provisioned independently.

For the full audit, Docker evaluation, and cleanup commands, see
[`REPOSITORY_OPTIMIZATION.md`](REPOSITORY_OPTIMIZATION.md). For branching with a shared
model cache, see [`BRANCH_COLLABORATION.md`](BRANCH_COLLABORATION.md).

| Not in Git | Observed Size | Why | How to restore |
|---|---:|---|---|
| `.venv/` | ~5.1 GB | Local Python 3.12 env with CUDA PyTorch | `scripts/setup.ps1` / `scripts/setup.sh` |
| `.venv-paddle/` | ~1.1 GB | Isolated PaddleOCR env (conflicting pins) | `setup.ps1 -WithOcr` (see step 3) |
| `models/` weights (`whisper`, `diarization`, `tts`, `vision`, `rerank`, `paddleocr`) | ~8.7 GB | Downloaded AI model weights | `scripts/artifacts.py fetch` (step 4) |
| `apps/web/node_modules/` | ~456 MB | Frontend packages | `npm ci` (run automatically by `setup`) |
| `apps/web/.next/` | ~507 MB | Frontend production build output | `cd apps/web && npm run build` |
| `data/` (override) | ~6 MB | Optional local override dir; default DB lives outside repo | Created by Alembic migration |
| `.pytest_cache/`, `.ruff_cache/`, `__pycache__/`, `.run/` | small | Tool caches and PID/stamp files | Created automatically |
| Ollama models | ~2.8 GB required | Stored by Ollama outside the repo | `ollama pull` (step 5) |

## Quick all-in-one setup (Windows 11 / Linux / macOS)

```powershell
# Windows PowerShell — GPU (CUDA 12.8)
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\setup.ps1 -WithMedia -WithOcr -WithModels

# Windows PowerShell — CPU only
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\setup.ps1 -WithMedia -WithOcr -WithModels -CpuOnly

# Reuse one shared model cache across multiple clones/branches
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\setup.ps1 -WithMedia -WithOcr -WithModels -ModelsDir D:\DynamismModels

# Air-gapped install from a pre-built offline bundle
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\setup.ps1 -Offline -OfflineBundle D:\dynamism-offline-v1
```

`.\scripts\rebuild_full.ps1` forwards directly to `setup.ps1 -WithMedia -WithOcr -WithModels`.

Linux, macOS, or Git Bash:

```bash
./scripts/setup.sh --with-media --with-ocr --with-models
```

## 1. Base setup (Python + frontend + database)

Requires **Python 3.12.x** (`>=3.12,<3.13`), **Node.js 20+**, and **Git**.

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\setup.ps1
```

This creates `.venv`, installs `apps/api/requirements-dev.txt` with
`apps/api/constraints-py312.txt`, runs `npm ci` in `apps/web` when `package-lock.json`
is present, copies `.env.example` to `.env` (never overwriting an existing `.env`), and
runs Alembic migrations. Re-running is idempotent via `.run/deps.stamp`.

Default database locations (override with `DYNAMISM_DATA_DIR` or `DYNAMISM_DATABASE_URL`):
- Windows: `%LOCALAPPDATA%\Dynamism\dynamism.db`
- Linux: `~/.local/share/dynamism/dynamism.db`
- macOS: `~/Library/Application Support/Dynamism/dynamism.db`

## 2. Media, vision, audio and video packages

```powershell
# GPU build of PyTorch (CUDA 12.8):
.\.venv\Scripts\python.exe -m pip install --index-url https://download.pytorch.org/whl/cu128 torch==2.11.0
# Or CPU-only PyTorch:
.\.venv\Scripts\python.exe -m pip install --index-url https://download.pytorch.org/whl/cpu torch==2.11.0
# Constrained media/document/ASR/TTS/transformers dependencies:
.\.venv\Scripts\python.exe -m pip install -r apps/api/requirements-media.txt -c apps/api/constraints-py312.txt
```

## 3. Isolated PaddleOCR environment (`.venv-paddle`)

```powershell
python -m venv .venv-paddle
.\.venv-paddle\Scripts\python.exe -m pip install -r apps/api/requirements-ocr.txt -c apps/api/constraints-paddle-py312.txt
```

OCR and layout weights (~1.9 GB) are cached under `<DYNAMISM_MODELS_DIR>/paddleocr`
(default `models/paddleocr`) on first health check while online.

## 4. Model weights (centralized manifest)

All local models (Whisper, Diarization, Kokoro English TTS, Indic Tiny Hindi/Tamil TTS,
Moondream 2 VLM, BGE Reranker v2 M3, PaddleOCR cache, and Ollama tag checks) are listed
in `models/artifacts.yaml` and managed by `scripts/artifacts.py`:

```powershell
.\.venv\Scripts\python.exe scripts\artifacts.py status
.\.venv\Scripts\python.exe scripts\artifacts.py fetch            # Provisions missing/invalid only
.\.venv\Scripts\python.exe scripts\artifacts.py verify           # Full SHA-256 verification
.\.venv\Scripts\python.exe scripts\artifacts.py fetch --offline  # Fails clearly instead of downloading
```

Individual fetch helpers (`scripts/fetch_asr_model.py`, `scripts/fetch_diarization_models.py`,
`scripts/fetch_tts_model.py`, `scripts/fetch_vision_model.py`) also honor `DYNAMISM_MODELS_DIR`.

## 5. Local chat and embedding models (Ollama)

Install Ollama from https://ollama.com, then:

```powershell
ollama pull qwen3:4b-instruct-2507-q4_K_M
ollama pull nomic-embed-text
```

Full registry details live in `models/registry.yaml` and `models/artifacts.yaml`.

## 6. Offline distribution bundle (outside Git)

```powershell
.\scripts\build_offline_bundle.ps1 -OutDir ..\dynamism-offline-v1 -WithWheelhouse
# Add -DryRun to preview contents and total size first.
```

Import on an air-gapped machine:

```powershell
.\.venv\Scripts\python.exe scripts\artifacts.py import-bundle --from D:\dynamism-offline-v1
```

## 7. Incremental updates, start, and check

```powershell
.\scripts\update.ps1 -CheckOnly            # Read-only branch, manifest & model report
.\scripts\update.ps1 -Start -AutoIntegrate # Background 60s safe sync (independent of VS Code/chat)
.\scripts\start-prod.ps1                   # Gateway (:8100), API (:8000), worker, web (:3000), DYNAMISM_REQUIRE_AUTH=true
.\scripts\dev.ps1                          # Persistent Gateway (:8100) + API (--reload) + worker + web (HMR)
.\scripts\test.ps1                         # Python lint & tests (>=60% coverage), frontend typecheck, tests & build
```

Linux / macOS / Git Bash equivalents: `./scripts/update.sh`, `./scripts/start-prod.sh`,
`./scripts/dev.sh`, and `./scripts/test.sh`.

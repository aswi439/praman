# Rebuild the local environment after clone

This repository holds every project file: source code, tests, configs, docs, images,
catalogue data, migrations, benchmark results and the model registry. It does not hold
the local runtime files, because they are too big for GitHub.

GitHub blocks any file over 100 MB, and the free large-file storage is only 1 GB.
The local folder is about 15 GB and has 21 files over 100 MB. So these files stay on
your machine only:

| Not in GitHub | Size | Why | How to get it back |
|---|---|---|---|
| `.venv/` | 5.1 GB | Local Python environment with CUDA libraries | Run `scripts/setup.ps1` or `scripts/setup.sh` |
| `.venv-paddle/` | 1.2 GB | Separate Python environment for PaddleOCR | See step 3 below |
| `models/` weights | 7.7 GB | Downloaded AI model weights | Run the fetch scripts in step 4 |
| `apps/web/node_modules/` | 430 MB | Frontend packages | `cd apps/web && npm install` |
| `apps/web/.next/` | 192 MB | Frontend build output | `cd apps/web && npm run build` |
| `data/` (override) | 6 MB | Optional local override dir; default runtime DB is outside the repo (see step 1) | Created by the database migration |
| `.pytest_cache/`, `.ruff_cache/`, `__pycache__/` | small | Tool caches | Created when you run tests |
| `.run/` | empty | Local process files | Created when the app starts |
| Ollama models | about 2.8 GB | Stored in the Ollama app, not in this folder | `ollama pull` in step 5 |

## Quick all-in-one rebuild (Windows 11)

To restore all Python environments, Node packages, media/PDF/DOCX libraries, local Hugging Face weights, and Ollama models in one command:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\rebuild_full.ps1
```

(Pass `-CpuOnly` on machines without an NVIDIA GPU.)

## 1. Base setup (Python + frontend + database)

Needs Python 3.12+, Node.js 20+ and git.

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\setup.ps1
```

Git Bash, Linux or macOS:

```bash
./scripts/setup.sh
```

This creates `.venv`, installs `apps/api/requirements-dev.txt`, runs `npm install` in
`apps/web`, copies `.env.example` to `.env` and runs the database migrations. By default,
migrations create the database at `%LOCALAPPDATA%\Dynamism\dynamism.db` on Windows,
`~/.local/share/dynamism/dynamism.db` on Linux, and
`~/Library/Application Support/Dynamism/dynamism.db` on macOS (override with
`DYNAMISM_DATA_DIR` or `DYNAMISM_DATABASE_URL`).

## 2. Media, vision and speech packages

```bash
.venv/Scripts/python.exe -m pip install -r apps/api/requirements-media.txt
# GPU build of PyTorch (NVIDIA card, 8 GB or more):
.venv/Scripts/python.exe -m pip install --index-url https://download.pytorch.org/whl/cu128 torch
# No CUDA card:
.venv/Scripts/python.exe -m pip install --index-url https://download.pytorch.org/whl/cpu torch
```

## 3. PaddleOCR environment (`.venv-paddle`)

```bash
python -m venv .venv-paddle
.venv-paddle/Scripts/python.exe -m pip install paddleocr==3.8.0 paddlepaddle==3.3.1 "paddlex[ocr]==3.8.0" tokenizers==0.21.4
```

The OCR and layout weights (about 1.9 GB) go to `models/paddleocr` on the first run.
The gateway sets `PADDLE_PDX_CACHE_HOME=<repo>/models/paddleocr` for the worker.

## 4. Model weights

```bash
.venv/Scripts/python.exe scripts/fetch_asr_model.py            # Whisper tiny.en, 75 MB
.venv/Scripts/python.exe scripts/fetch_diarization_models.py   # speaker models, 36 MB
.venv/Scripts/python.exe scripts/fetch_vision_model.py         # Moondream 2, 3.6 GB
```

Reranker (`BAAI/bge-reranker-v2-m3`, about 2.2 GB) goes to
`models/rerank/bge-reranker-v2-m3`. It is loaded from local files only:

```bash
.venv/Scripts/python.exe -m pip install huggingface_hub
.venv/Scripts/python.exe -c "from huggingface_hub import snapshot_download; snapshot_download('BAAI/bge-reranker-v2-m3', local_dir='models/rerank/bge-reranker-v2-m3')"
```

## 5. Local chat and embedding models (Ollama)

Install Ollama from https://ollama.com, then:

```bash
ollama pull qwen3:4b-instruct-2507-q4_K_M
ollama pull nomic-embed-text
```

The full model list and sources are in `models/registry.yaml` and
`DYNAMISM_MODEL_INSTALLATION_REPORT.md`.

## 6. Start and check

```powershell
.\scripts\start-prod.ps1 # Gateway (:8100), API (:8000), worker, web (:3000), DYNAMISM_REQUIRE_AUTH=true
.\scripts\dev.ps1        # API (:8000), worker, web (:3000) only — does NOT start gateway (:8100)
.\scripts\test.ps1       # Python lint and tests (>=60% coverage), frontend typecheck, tests and build
```

Git Bash: `./scripts/dev.sh` and `./scripts/test.sh`.

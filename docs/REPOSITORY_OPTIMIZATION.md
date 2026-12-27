# DYNAMISM — Repository Optimization & Artifact Architecture

This document records the repository audit, optimization architecture, Docker evaluation, `.git/lfs` hygiene findings, and safe cleanup steps for keeping DYNAMISM lightweight in Git while preserving 100% offline AI functionality.

## 1. Original Storage & Architecture Audit (Observed 2026-12-27)

The working directory (`c:\My Stuff Copy 11\dynamism`) exceeded **20.5 GB**, even though the Git-tracked source tree is only **12.87 MB (1,038 files)**.

| Component | Observed Size | Category | Why it bloated clones/ZIPs |
|---|---:|---|---|
| `models/` (`vision`, `rerank`, `paddleocr`, `tts`, `whisper`, `diarization`) | **8,694.15 MB** | Provisionable AI artifacts | Heavyweight local weights; `models/tts/` (845.55 MB) was missing from `.gitignore`, including 266.46 MB of leftover `.tar.bz2` archives. |
| `.venv/` (Python 3.12 + CUDA `torch==2.11.0+cu128`) | **5,061.07 MB** | Local runtime env | Machine-specific virtual env with CUDA PyTorch wheels. |
| `.git/` | **4,059.12 MB** | Git metadata | **`.git/lfs/objects/` holds 17 orphaned files = 3.95 GiB**, while `git lfs ls-files --all` is empty and `.git/objects` is only **15.30 MB**! |
| `.venv-paddle/` (PaddlePaddle 3.3.1 + PaddleOCR 3.8.0) | **1,059.23 MB** | Isolated OCR env | Required separate venv due to incompatible `numpy`/`pillow`/`pydantic` pins. |
| `apps/web/.next/` | **507.16 MB** | Build cache | Generated Next.js production output. |
| `apps/web/node_modules/` | **455.80 MB** | Frontend deps | Reproducible via `npm ci` from `apps/web/package-lock.json`. |
| `data/` (legacy repo-local SQLite DB) | **6.04 MB** | Local user data | Active user DB actually lives at `%LOCALAPPDATA%\Dynamism\dynamism.db` (52.39 MB + 25.12 MB blobs). |
| Git tracked working tree | **12.87 MB** | Version-controlled source | Source, tests, schemas, catalog, docs, lockfiles, static UI assets. |
| Ollama store (outside repo) | ~2.77 GB required (+14.6 GB extra local tags) | Machine-wide inference store | `qwen3:4b-instruct-2507-q4_K_M` (2.5 GB) + `nomic-embed-text:latest` (274 MB). |

### Key Architecture Gaps Found
1. `models/tts/` and `*.tar.bz2` were NOT in `.gitignore`; `fetch_tts_model.py` kept downloaded `.tar.bz2` archives (`v1_0` = 126.22 MB, `v1_1` = 140.24 MB).
2. `fetch_diarization_models.py` checked `pyannote-segmentation-3-0` instead of `sherpa-onnx-pyannote-segmentation-3-0`, causing false redownloads.
3. No `.gitattributes` file existed (Windows CRLF vs Linux LF churn risk).
4. `apps/api/requirements-ocr.txt` and pinned Python 3.12 constraint lockfiles were missing.
5. `setup.ps1` / `setup.sh` used `npm install` instead of `npm ci`, lacked Python 3.12 / Node 20 checks, lacked hash-based idempotency, and did not manage models or `.venv-paddle`.
6. No safe incremental `update.ps1` / `update.sh` script existed.
7. `paths.models_dir()`, `PaddleOCRAdapter`, `asr.py`, `vision.py`, `diarization.py`, and `fetch_*.py` did not all honor a single shared `DYNAMISM_MODELS_DIR`.
8. `PaddleOCRAdapter` did not block missing-cache fallback fetches when offline.
9. `tests/security/test_router_security.py` scanned `.venv-paddle`, causing false positives.

## 2. Target Architecture

```text
Git Repository (~13 MB)          Independent Artifact Layer         Local Offline Runtime
--------------------------       ----------------------------       -------------------------
apps/, services/, catalog/   +   models/artifacts.yaml          +   .venv/ (API/Worker/GW)
schemas/, database/, tests/      scripts/artifacts.py               .venv-paddle/ (CPU OCR)
scripts/, docs/, *.lock          DYNAMISM_MODELS_DIR (~8.7 GB)      apps/web/.next + node_modules
.gitignore, .gitattributes       Ollama daemon (~2.8 GB)            %LOCALAPPDATA%\Dynamism\
```

- **Provisioning mode** (internet or offline bundle): `scripts/setup.{ps1,sh}`, `scripts/update.{ps1,sh}`, `scripts/artifacts.py fetch|import-bundle`.
- **Offline runtime mode** (`DYNAMISM_OFFLINE_MODE=true`): local loopback only (Ollama `:11434`, Model Gateway `:8100`, API `:8000`, Web `:3000`); `TransformersAdapter` enforces `local_files_only=True` and `PaddleOCRAdapter` refuses missing-cache network fallback.

## 3. Classification of Project Assets

| Asset Class | Managed By | Examples |
|---|---|---|
| **Version-controlled in Git** | GitHub / branches / PRs | `apps/api/`, `apps/web/{app,components,lib,public,tests}/`, `services/`, `catalog/`, `schemas/`, `agents/`, `skills/`, `database/`, `benchmarks/`, `docs/`, `scripts/`, `tests/`, `models/{registry,routing,artifacts}.yaml`, `apps/api/requirements*.txt`, `apps/api/constraints*.txt`, `apps/web/package-lock.json`, `.env.example`, `.gitignore`, `.gitattributes`. |
| **Local runtime / reproducible** | `setup.{ps1,sh}` & `update.{ps1,sh}` | `.venv/`, `.venv-paddle/`, `apps/web/node_modules/`, `apps/web/.next/`, `.run/`, caches, logs. |
| **Local private user data & secrets** | OS user data dir + `backup_restore.py` | `%LOCALAPPDATA%\Dynamism\{dynamism.db,blobs,logs,backups}`, repo `data/`, `.env`. |
| **Heavyweight AI models & artifacts** | `scripts/artifacts.py` / Ollama / offline bundle | `models/{whisper,diarization,tts,vision,rerank,paddleocr}/`, Ollama tags. |

## 4. Artifact Distribution Options Evaluated

| Option | Fit for DYNAMISM | Decision |
|---|---|---|
| **Upstream HF / GitHub Releases / Ollama + `artifacts.py` manifest** | Zero hosting cost, pinned revisions & SHA-256 verification, works with GitHub 2 GB limits. | **Adopted (primary)** |
| **Shared local cache (`DYNAMISM_MODELS_DIR`)** | Reuses 8.7 GB across branches/worktrees with zero duplication. | **Adopted (primary)** |
| **Offline distribution bundle (`build_offline_bundle.{ps1,sh}`)** | Air-gapped laptops & hackathon demos; SHA-256 `bundle-manifest.json` outside Git. | **Adopted (offline transfer)** |
| Git LFS | Free GitHub LFS quota is only 1 GB storage / 1 GB bandwidth — insufficient for 8.7 GB models (and 3.95 GiB of orphaned local LFS blobs already exist). | Rejected |
| DVC / Private S3 / R2 / Shared SMB | Good future option if the team hosts proprietary fine-tuned weights; overkill for public Apache/MIT/CC-BY-4.0 weights today. | Optional future upgrade |

## 5. Docker & Containerization Evaluation

**Decision: Retain the native Windows/Linux runtime (do NOT introduce Docker as default).**

| Criterion | Native Runtime (Retained) | Docker Compose |
|---|---|---|
| GPU access (Windows 11, 6 GB RTX 3050 laptop GPU) | Direct CUDA 12.8 & native Ollama with zero overhead. | Requires WSL2 + NVIDIA Container Toolkit; extra VRAM/RAM overhead. |
| `.venv-paddle` CPU isolation | Already solved cleanly with a subprocess worker. | Adds another multi-GB image layer (~1.1 GB+ per rebuild). |
| Offline inference & desktop integration | Direct loopback (`127.0.0.1`), native Edge/Chrome PDF export, zero daemon needed. | Requires Docker Desktop (~2–4 GB RAM idle) and image tar export (~10+ GB). |
| Developer consistency | Solved cheaply via `constraints-*.txt`, `package-lock.json`, `setup.{ps1,sh}`, and `.run/deps.stamp`. | Stronger OS-level isolation for Linux CI/servers only. |

Docker can still be added later as an optional Linux server deployment recipe (mounting `DYNAMISM_MODELS_DIR` and `DYNAMISM_DATA_DIR` as external read-only/persistent volumes).

## 6. Safe Cleanup of Historical / Orphaned Storage (Manual Approval Required)

**No destructive history rewrite or deletion was run automatically.** Review and run these only after confirming you no longer need the orphaned files:

1. **Orphaned local `.git/lfs/objects/` (reclaims 3.95 GiB locally):**
   ```powershell
   git lfs ls-files --all      # confirm empty
   git lfs prune --dry-run     # verify exact files eligible
   # After approval:
   git lfs prune
   ```
2. **Duplicate downloaded TTS archives (reclaims 266.46 MB locally):**
   ```powershell
   Remove-Item models\tts\kokoro-int8-multi-lang-v1_0.tar.bz2
   Remove-Item models\tts\kokoro-int8-multi-lang-v1_1.tar.bz2
   ```
   *(Extracted folders remain intact; `models/tts/kokoro-int8-multi-lang-v1_1` can also be removed if only `v1_0` is needed — saves 205 MB.)*
3. **Historical `git-history/praman.bundle` (7.31 MB inside `.git/objects` pack, already removed from `HEAD` in `3c11f4a`):**
   - Current `.git/objects` pack is only **7.34 MiB** (total Git history is ~15.3 MB!), well within GitHub's limits — **rewriting history is NOT worth breaking teammate branches**.
   - If you ever explicitly want it purged across a coordinated freeze: use `git filter-repo --invert-paths --path git-history/praman.bundle` and coordinate fresh clones after force-pushing.
4. **Unused extra Ollama models (outside repo, reclaims ~14.6 GB):**
   - Only `qwen3:4b-instruct-2507-q4_K_M` (2.5 GB) and `nomic-embed-text:latest` (274 MB) are in `models/registry.yaml`. Remove `qwen3.5:4b`, `qwen2.5:7b`, or `qwen3.5:9b` with `ollama rm <tag>` only if unused by other projects.

## 7. Remaining Limitations & Manual Requirements

1. **Ollama model store** is managed by the Ollama daemon outside `models/`; offline bundles record tags and digest prefixes in `bundle-manifest.json`, but air-gapped Ollama transfer requires copying `~/.ollama/models` manually (or using an internal registry).
2. **PaddleOCR cache warming**: PaddleX downloads PP-OCRv6/PP-StructureV3 models automatically on first run inside `.venv-paddle`; for offline setups, transfer `models/paddleocr/` via `scripts/artifacts.py export-bundle` / `import-bundle`.
3. **PyTorch CUDA vs CPU wheel**: `torch==2.11.0+cu128` is intentionally excluded from `constraints-py312.txt` so both GPU (`-WithMedia`) and CPU (`-WithMedia -CpuOnly`) setups share one lockfile.
4. **Pre-existing `uv` / Docker**: Neither is installed on this host; `pip` + `npm` were kept intentionally to avoid redundant tooling.
5. **Existing untracked files in working tree**: `transform_resp.json` and `transform_resp2.json` are now ignored by `.gitignore`; review/delete them locally when convenient.
6. **External `c:\My Stuff Copy 11\.git` & `praman-with-git.zip`**: The parent directory above `dynamism/` has its own separate `.git` and archive — keep all team Git operations inside `dynamism/`.
7. **CC-BY-4.0 attribution**: Indic Tiny TTS (`hi`/`ta`) weights require retaining `LICENSE.md` and `MANIFEST.json` attribution on redistribution.

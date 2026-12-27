# DYNAMISM — Branch-Based Team Collaboration Guide

Multiple developers can work concurrently on independent branches while pushing/pulling only ~13 MB of source code and sharing one local cache of AI models.

## Branching Workflow

1. Start from an up-to-date base branch:
   ```powershell
   git checkout master
   .\scripts\update.ps1
   git checkout -b feat/short-description
   ```
2. Develop and run checks locally:
   ```powershell
   .\scripts\test.ps1
   ```
3. Commit only source, manifests, docs, and tests (never `.venv`, `models/`, `.env`, `*.db`, `dist-offline/`):
   ```powershell
   git status
   git add <specific files>
   git commit -m "feat: describe your change"
   git push -u origin feat/short-description
   ```
4. Open a Pull Request into `master`, review, merge, and tag stable releases (`git tag vX.Y.Z`).

## Sharing Models Across Branches (Zero Redownloads)

Keep AI weights outside every Git checkout or worktree by setting `DYNAMISM_MODELS_DIR`:

```text
D:\DynamismModels\
  whisper\tiny.en\
  diarization\
  tts\kokoro-int8-multi-lang-v1_0\
  tts\indic-tiny-hi\
  tts\indic-tiny-ta\
  vision\moondream2\
  rerank\bge-reranker-v2-m3\
  paddleocr\
```

Every runtime module (`paths.models_dir()`, Model Gateway, Transformers, PaddleOCR, Whisper, Diarization, Kokoro/Indic Tiny TTS) reads `DYNAMISM_MODELS_DIR`. Switching branches or using `git worktree add` reuses the exact same 8.7 GB cache instantaneously.

Ollama models (`qwen3:4b-instruct-2507-q4_K_M`, `nomic-embed-text:latest`) are already shared machine-wide by the Ollama daemon.

## Handling Branch-Specific Dependencies or Model Versions

| Change on a branch | Recommended handling |
|---|---|
| Source-only edits | `update.ps1` skips `pip` and `npm` completely via `.run/deps.stamp`. |
| Updated `requirements*.txt` / `constraints*.txt` | `update.ps1` detects the SHA-256 change and installs only that dependency group. |
| Conflicting dependency versions across two active branches | Use `git worktree add ..\dynamism-branch-b feat/branch-b` so each branch has its own `.venv` / `node_modules` while still sharing `DYNAMISM_MODELS_DIR`. |
| New or bumped model revision in `models/artifacts.yaml` | Version directories cleanly (e.g. `vision/moondream2-2026-01`) so older branches still find their pinned folder while newer branches fetch only the delta. |
| Database schema migration | Always chain Alembic migrations cleanly off the current single head (`alembic heads`). Back up `%LOCALAPPDATA%\Dynamism\dynamism.db` before switching across major schema branches. |

## Safe Update Guarantees

`scripts/update.ps1` and `scripts/update.sh`:
- Refuse to pull if `git status --porcelain` is non-empty.
- Use `git merge --ff-only` only (never auto-rebase, reset, force-push, or stash).
- Report diverged branches and merge conflicts explicitly for manual resolution.
- Preserve `.env`, user databases, blobs, logs, and generated deliverables.

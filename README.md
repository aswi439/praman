# DYNAMISM (PRAMAN) — Local-First Evidence-Controlled AI Transformation Workspace

> **Core principle:** DYNAMISM does not merely generate content from prompts — it transforms user sources into evidence-grounded, audience-specific, security-checked deliverables using local AI models, role-based access control, and mandatory human approval.

---

## Architecture

```mermaid
flowchart LR
    UI["Next.js 15 Frontend (EN / HI / TE, Alerts, 5-Step Tour)"]
    API["FastAPI API (Sliding-Window Rate Limiter 429 + RBAC 401/403)"]
    DB["SQLite + Alembic (head: g1b2c3d4e5f7, Audit Logs, Style Guides, Claim Overrides)"]
    CES["CES Builder + Deterministic Verifier (policy 10.0.0)"]
    WRK["Background Worker (Ingestion, Understanding, Renderers, Export)"]
    GW["Model Gateway (127.0.0.1:8100)"]
    MOD["Local Models (Ollama qwen3/nomic-embed, Whisper, Moondream2, BGE Reranker, PaddleOCR)"]

    UI -->|"HTTP + Cookie / X-Session-Token"| API
    API --> DB
    API --> CES
    API --> WRK
    API --> GW
    WRK --> DB
    WRK --> CES
    WRK --> GW
    GW --> MOD
```

---

## Overview

**DYNAMISM** is a privacy-first, local-first AI transformation platform built with **FastAPI**, **SQLite + Alembic**, a dedicated **local Model Gateway**, a **background worker**, and a **Next.js 15 + TypeScript + Tailwind CSS** web application.

Users upload documents (**PDFs up to 50 pages**, DOCX, XLSX, PPTX, TXT, images, **audio**, **video**), website URLs, or pasted text to build a **Canonical Evidence State (CES)**, select target deliverables and an **organization style guide**, generate verified multi-output deliverables locally, inspect citations and false-flag overrides with audit trails, and approve versions for local export.

- **Implementation & Verification Evidence:** See [`EVIDENCE.md`](EVIDENCE.md)
- **10-Document Faithfulness Evaluation Report:** See [`docs/FAITHFULNESS_EVALUATION_REPORT.md`](docs/FAITHFULNESS_EVALUATION_REPORT.md)
- **5-Output Performance Benchmark (deterministic mock router):** See [`benchmarks/results/phase2_perf.json`](benchmarks/results/phase2_perf.json)
- **Environment Variables Reference:** See [`docs/ENVIRONMENT_VARIABLES.md`](docs/ENVIRONMENT_VARIABLES.md)
- **Full Environment & Model Rebuild Guide:** See [`docs/REBUILD_LOCAL_ENV.md`](docs/REBUILD_LOCAL_ENV.md)
- **Repository Optimization & Artifact Architecture:** See [`docs/REPOSITORY_OPTIMIZATION.md`](docs/REPOSITORY_OPTIMIZATION.md)
- **Developer Onboarding (Clone → Setup → Update → Offline Run):** See [`docs/DEVELOPER_ONBOARDING.md`](docs/DEVELOPER_ONBOARDING.md)
- **Branch-Based Team Collaboration & Shared Model Cache:** See [`docs/BRANCH_COLLABORATION.md`](docs/BRANCH_COLLABORATION.md)

---

## R1–R5 & NFR Rubric-to-Evidence Summary

| Criterion | Implementation Highlights | Evidence / Artifact |
|---|---|---|
| **R1 — 5 Outputs & 50-Page PDF** | Summary, FAQ, Slides (`python-pptx`), Email letter, Social post from 50-page PDF + `.wav`/`.mp4` uploads; edit/regenerate isolation; `max_ocr_pdf_pages: 50`, figure `max_pages: 50`, section caps `60`, context `64` items / `16,000` chars | [`tests/integration/test_phase2_step1.py`](tests/integration/test_phase2_step1.py), [`benchmarks/results/phase2_perf.json`](benchmarks/results/phase2_perf.json) (`4.013s` deterministic mock router; live Ollama measured separately with `--mode local`) |
| **R2 — Grounding, Faithfulness & False Flag** | Deterministic CES `verify_content` + 10 synthetic documents (`30/30` grounded supported, `20/20` negative controls caught) + DB-persisted `claim_flag_override` preserving original automated verdict | [`docs/FAITHFULNESS_EVALUATION_REPORT.md`](docs/FAITHFULNESS_EVALUATION_REPORT.md), [`benchmarks/results/faithfulness_10doc.json`](benchmarks/results/faithfulness_10doc.json), `POST /api/v1/reviews/{version_id}/claims/false-flag` |
| **R3 — Org Style Guides** | `org_style_guide` table seeded with `Formal Executive` and `Concise Public Comms` + admin-only CRUD (`403` for non-admin), wired into creation, generation metadata, and review screen | [`apps/api/dynamism/api/v1/style_guides.py`](apps/api/dynamism/api/v1/style_guides.py), [`tests/integration/test_phase2_rubric.py`](tests/integration/test_phase2_rubric.py) |
| **R4 — RBAC, Auth Gate, `429` & Audit** | `admin`, `author`, `reviewer`, `supervisor` portals with PBKDF2 (`120,000` iters), strict `403` isolation, `DYNAMISM_REQUIRE_AUTH=true` (`401` anonymous), sliding-window HTTP rate limiter (`429 RATE_LIMITED`, `Retry-After`), `/audit` displaying `user`/`role`/`action`/`timestamp` | [`apps/api/dynamism/services/security/rate_limit.py`](apps/api/dynamism/services/security/rate_limit.py), [`apps/api/dynamism/services/auth/service.py`](apps/api/dynamism/services/auth/service.py), [`tests/integration/test_phase2_rubric.py`](tests/integration/test_phase2_rubric.py) |
| **R5 — Accessibility, i18n & Onboarding** | Trilingual UI (`EN \| हिं \| తె`, corrected Telugu `shortLabel` `"తె"`), accessible toasts (`role="alert"` / `role="status"`) with toggleable Web Audio chime/buzzer & `speechSynthesis` (`en-US`/`hi-IN`/`te-IN`), 5-step replayable `<OnboardingTour />`, responsive topbar | [`apps/web/components/toast.tsx`](apps/web/components/toast.tsx), [`apps/web/components/onboarding/onboarding-tour.tsx`](apps/web/components/onboarding/onboarding-tour.tsx), [`apps/web/tests/toast-accessibility.test.tsx`](apps/web/tests/toast-accessibility.test.tsx), [`apps/web/tests/onboarding-tour.test.tsx`](apps/web/tests/onboarding-tour.test.tsx) |
| **NFR — Coverage, Latency & Build** | Backend coverage gate `>= 60%` in `scripts/test.ps1` / `test.sh` (measured **`83%`** across `tests/unit`, `tests/security`, `tests/integration`); deterministic 5-output batch **`4.013s < 30s`**; Next.js **`44/44`** routes; Alembic single head **`g1b2c3d4e5f7`** | [`EVIDENCE.md`](EVIDENCE.md), [`scripts/test.ps1`](scripts/test.ps1), [`scripts/test.sh`](scripts/test.sh) |

---

## Key Capabilities & Current Status

| Area | Capabilities | Status |
|---|---|---|
| **Local Inference & Model Router** | Single local Model Gateway (`127.0.0.1:8100`) routing Ollama (`qwen3:4b-instruct-2507-q4_K_M`, `nomic-embed-text`), Transformers (`moondream2`, `BAAI/bge-reranker-v2-m3`), Faster-Whisper (`tiny.en`), Sherpa-ONNX diarization, and isolated `.venv-paddle` PaddleOCR (`PP-OCRv6` / `PP-StructureV3`) | **Working** |
| **Multimodal Source Studio (Step 1)** | Cloud-animated NotebookLM-style dropzone, Website URL, and Copied Text ingestion with Retry recovery (`NotebookSourceStudio`). **50-page PDF caps** + **audio (`.wav`)** and **video (`.mp4`)** uploads | **Working** |
| **Outputs Studio (Step 2) & Style Guides** | Interactive presets + 160-definition catalogue drawer + **2 built-in per-organization style guides** (`Formal Executive`, `Concise Public Comms`, admin CRUD via `/api/v1/style-guides`):<br>• **Summary** (`kpi_pillars`, `executive_grid`, `editorial_cards`, `modern_accent`, `datasheet_spread`) with **English, Hindi (`hi`), and Telugu (`te`)** output + native vector PDF rendering *(optional Microsoft Edge or Google Chrome used for Indic/summary vector PDF export)*<br>• **Infographic** (`tree_workflow`, `ribbon_timeline`, `winding_timeline`, `radial_ring`, `zigzag_loops`, `gear_cycle`, `comparison_chart`) in `.png` and `.svg`<br>• **Reports** (Technical, Status, HTML reports — English)<br>• **Email** (`writ.management_memo` — Orange-bordered Plain-Paper Business Letter `.pdf`/`.docx`, English-only)<br>• **Post → Insta** (`vis.social_card` — Instagram Pill-Guide poster `.png`/`.svg`, English-only) | **Working** |
| **Upcoming Studio Tiles & Channels** | `Post → Facebook`, `Post → X`, `Quiz`, `Sites`, `Comics`; blocked multimedia/specialist catalogue formats (`aud.*`, `vid.*`, etc.) | **Soon / Blocked by design** |
| **Review, False-Flag Workflow & Security Gate** | Simultaneous multi-output viewer, schema/evidence validation, fail-closed release gate with security alert acknowledgment & batch ZIP/file download. **Reviewers/Admins can mark flagged claims as `false_flag`** with mandatory rationale persisted in `claim_flag_override` **without erasing the original automated status** | **Working** |
| **RBAC, Rate Limiting & Audit Logs** | Dedicated `admin`, `author`, `reviewer`, and `supervisor` login cards, strict `403` isolation, `DYNAMISM_REQUIRE_AUTH=true` (`401` anonymous), sliding-window HTTP rate limiter (`429`, `Retry-After`), and `/audit` showing `user`, `role`, `action`, and `timestamp` | **Working** |
| **Trilingual UI, Voice/Chime Alerts & Tour** | `EN \| हिं \| తె` switcher (`shortLabel`: `"తె"`), tracked `apps/web/components/i18n/data/dict_1..4.json` dictionaries, Google Noto Indic fonts, accessible toasts with Web Audio chime/buzzer & `speechSynthesis` (`en-US`/`hi-IN`/`te-IN`), **5-step replayable `<OnboardingTour />`**, and responsive topbar wrapping | **Working** |
| **Ask DYNAMISM Assistant** | White/Black/Red design system, Sterling Gate kinetic sidebar navigation, Glass Folder project cards, mouse-tracking `<MeshGradientSVG />` avatar and bottom-25% `<GradientASCII />` smudge shader | **Working** |

---

## Local Demo Roles & Accounts

> Seeded automatically on auth startup with PBKDF2 hashing (`120,000` iterations) and configurable via `DYNAMISM_ADMIN_DEFAULT_PASSWORD`, `DYNAMISM_AUTHOR_DEFAULT_PASSWORD`, and `DYNAMISM_REVIEWER_DEFAULT_PASSWORD`. Password hashes and raw tokens are never returned in API responses or logs.

| Portal / Role | Demo User ID | Default Local Password | Backend Policy Role | Allowed Scope |
|---|---|---|---|---|
| **Admin Portal** (`admin`) | `admin` | `admin123` | `ADMINISTRATOR` | Full governance, supervisor CRUD, audit logs, style-guide CRUD, security policy, review & export |
| **Author Portal** (`author`) | `author` | `author123` | `SUPERVISOR` | Create projects, upload sources, generate & edit deliverables; **`403`** on approve, false-flag, audit read, and style-guide writes |
| **Reviewer Portal** (`reviewer`) | `reviewer` | `reviewer123` | `REVIEWER` | Inspect deliverables & evidence, mark `false_flag` with note, comment, regenerate, approve/reject; **`403`** on supervisor CRUD, settings, audit, and style-guide writes |
| **Supervisor Portal** (`supervisor`) | Admin-provisioned | Set by Admin | `SUPERVISOR` | Backwards-compatible alias of `author` inside `/supervisor-portal/**` with Admin approval unlock before export |

---

## Repository Structure

```text
dynamism/
├── apps/
│   ├── api/                 # FastAPI backend, renderers, CES, security, rate limiter, style guides, RBAC & worker
│   └── web/                 # Next.js 15 App Router frontend (TypeScript, Tailwind, i18n data/, onboarding, Vitest)
├── agents/                  # Specialist agent manifests (64 evidence items / 16k char context)
├── skills/                  # Reusable skill manifests and instructions
├── catalog/                 # 170 YAML deliverable definitions (160 active/selectable, 10 blocked) & templates
├── database/                # Alembic config & migrations (single head: g1b2c3d4e5f7)
├── services/                # Model gateway adapters (Ollama, runtime routing, hardware snapshot) & subsystems
├── models/                  # Model registry, routing & artifacts.yaml manifest (weights excluded from Git)
├── scripts/                 # Idempotent setup, incremental update, artifacts.py, offline bundle, dev/start-prod & test scripts
├── tests/                   # Unit, integration (incl. Phase-2 Step 1 & rubric), security & e2e suites
├── benchmarks/              # 10-doc faithfulness workload/runner, 5-output perf runner & saved JSON results
└── docs/                    # Faithfulness report, env vars, architecture specs, phase reports & rebuild guide
```

> **Optional PDF dependency:** Microsoft Edge or Google Chrome is optional and used automatically for high-fidelity vector PDF rendering of Executive Summaries (including Hindi and Telugu glyphs) and business letters; other PDF formats render via the built-in Python renderer.

> **Default SQLite DB location:** `%LOCALAPPDATA%\Dynamism\dynamism.db` on Windows, `~/.local/share/dynamism/dynamism.db` on Linux, and `~/Library/Application Support/Dynamism/dynamism.db` on macOS (override with `DYNAMISM_DATA_DIR` or `DYNAMISM_DATABASE_URL`).

---

## Quick Start (Windows 11 / Linux / macOS)

Requires **Python 3.12.x** (`>=3.12,<3.13`), **Node.js 20+**, **Git**, and **Ollama** (for local chat/embedding models). Full onboarding details live in [`docs/DEVELOPER_ONBOARDING.md`](docs/DEVELOPER_ONBOARDING.md).

### Option A — Full Local Setup (Environments + Models + Ollama)

```powershell
git clone https://github.com/aswi439/praman.git
cd praman
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\setup.ps1 -WithMedia -WithOcr -WithModels
# (Add -CpuOnly without an NVIDIA GPU, or -ModelsDir D:\DynamismModels to share one cache across branches)
```

*(Alias: `.\scripts\rebuild_full.ps1` forwards to the same `setup.ps1` command.)*

### Option B — Fast Core Setup & Daily Incremental Updates

1. **Base setup** (creates `.venv`, installs pinned `requirements-dev.txt` via `constraints-py312.txt`, runs `npm ci`, creates `.env` without overwriting an existing one, runs Alembic migrations to `g1b2c3d4e5f7`):
   ```powershell
   # Windows PowerShell
   powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\setup.ps1

   # Linux / macOS / Git Bash
   ./scripts/setup.sh
   ```
   Re-running `setup` is idempotent — `.run/deps.stamp` skips `pip` and `npm` when manifests are unchanged.
2. **Provision or verify models independently** (weights stay outside Git; set `DYNAMISM_MODELS_DIR` to share one cache across branches/worktrees):
   ```powershell
   .\.venv\Scripts\python.exe scripts\artifacts.py status
   .\.venv\Scripts\python.exe scripts\artifacts.py fetch          # Downloads missing/invalid artifacts only
   .\.venv\Scripts\python.exe scripts\artifacts.py verify         # Full SHA-256 verification
   ```
   Air-gapped machines can build and import an offline bundle outside Git with `.\scripts\build_offline_bundle.ps1 -OutDir ..\dynamism-offline-v1` and `.\scripts\setup.ps1 -Offline -OfflineBundle ..\dynamism-offline-v1`.
3. **Daily team updates & continuous workspace sync** (workspace-independent OS watcher; no VS Code dependency; refuses to merge over uncommitted changes or conflicts):
   ```powershell
   .\scripts\update.ps1 -Start -AutoIntegrate   # Background 60s safe sync (clean tree + conflict-free only)
   .\scripts\update.ps1 -Status                 # Check live sync status, divergence & reload guidance
   .\scripts\update.ps1 -IntegrateMain          # Manual conflict-preflighted merge of main into feature branch
   .\scripts\update.ps1 -CheckOnly              # Read-only check
   ```
4. **Start offline runtime services** (set `DYNAMISM_OFFLINE_MODE=true` in `.env` after provisioning to block any fallback download):
   - **Development hot-reload (`dev.ps1`)** — starts/reuses persistent **Model Gateway (`:8100`)** independently (kept alive across reloads), **API (`:8000`, `uvicorn --reload`)**, Worker, and **Web (`:3000`, Next.js HMR)**:
     ```powershell
     .\scripts\dev.ps1
     ```
   - **Full local production stack (`start-prod.ps1`)** — starts **Model Gateway (`:8100`)**, API (`:8000`), Worker, and Web (`:3000`), defaulting `DYNAMISM_REQUIRE_AUTH=true`:
     ```powershell
     .\scripts\start-prod.ps1
     ```

See [`docs/REBUILD_LOCAL_ENV.md`](docs/REBUILD_LOCAL_ENV.md), [`docs/BRANCH_COLLABORATION.md`](docs/BRANCH_COLLABORATION.md), and [`docs/REPOSITORY_OPTIMIZATION.md`](docs/REPOSITORY_OPTIMIZATION.md) for manual steps, shared-cache branching, and cleanup commands.

---

## Verification & Benchmarks

```powershell
# Full automated verification script (ruff lint, pytest --cov=dynamism --cov-fail-under=60, frontend typecheck/test/build)
.\scripts\test.ps1

# Backend pytest with coverage gate directly
$env:PYTHONPATH = "apps/api;."
.\.venv\Scripts\python.exe -m pytest tests/unit tests/security tests/integration --cov=dynamism --cov-report=term-missing --cov-fail-under=60 -q --ignore=tests/e2e

# Targeted Phase-2 rubric & 50-page PDF checks
$env:PYTHONPATH = "apps/api;.;tests"
.\.venv\Scripts\python.exe -m pytest `
  tests/integration/test_phase2_step1.py `
  tests/integration/test_phase2_rubric.py -vv

# Benchmarks
.\.venv\Scripts\python.exe benchmarks/run_phase2_perf.py --mode deterministic
.\.venv\Scripts\python.exe benchmarks/run_faithfulness.py

# Validate docs links/anchors/Mermaid & Alembic single head
.\.venv\Scripts\python.exe docs/tools/validate_docs.py
.\.venv\Scripts\python.exe -m alembic -c database/alembic.ini heads
.\.venv\Scripts\python.exe -m alembic -c database/alembic.ini upgrade head
```

---

## Latest Measured Highlights (See [`EVIDENCE.md`](EVIDENCE.md))

- **Backend Coverage (`tests/unit`, `tests/security`, `tests/integration`):** **`83%`** (`22,751` statements, `3,967` missed; exceeds `60%` gate).
- **Frontend Suite:** `tsc --noEmit` **`0` errors**, Vitest **`12/12` files (`44` tests) passed**, `next build` **`44/44` routes**.
- **5-Output Batch Latency (`--mode deterministic`, mock router):** **`4.013s`** total wall time for a 50-page PDF (`103` evidence records) → 5 outputs / 7 artifacts (targets `< 30s` NFR, `< 60s` R1).
- **10-Document Faithfulness Benchmark (deterministic CES `verify_content`):** **`1.0000`** (`30/30` grounded claims supported), **`20/20 (100.0%)`** injected hallucination / altered-number controls caught.
- **Database Migration:** Single Alembic head **`g1b2c3d4e5f7`** verified on an empty SQLite database.

---

## Documentation Index

- **Submission Proof & Test Evidence:** [`EVIDENCE.md`](EVIDENCE.md)
- **10-Document Faithfulness Report:** [`docs/FAITHFULNESS_EVALUATION_REPORT.md`](docs/FAITHFULNESS_EVALUATION_REPORT.md)
- **Environment Variables Reference:** [`docs/ENVIRONMENT_VARIABLES.md`](docs/ENVIRONMENT_VARIABLES.md)
- **Full Environment & Weight Restoration:** [`docs/REBUILD_LOCAL_ENV.md`](docs/REBUILD_LOCAL_ENV.md)
- **Repository Optimization & Artifact Architecture:** [`docs/REPOSITORY_OPTIMIZATION.md`](docs/REPOSITORY_OPTIMIZATION.md)
- **Developer Onboarding:** [`docs/DEVELOPER_ONBOARDING.md`](docs/DEVELOPER_ONBOARDING.md)
- **Branch-Based Collaboration:** [`docs/BRANCH_COLLABORATION.md`](docs/BRANCH_COLLABORATION.md)
- **Documentation Hub:** [`docs/README.md`](docs/README.md)
- **Architecture & Security:** [`docs/SYSTEM_ARCHITECTURE.md`](docs/SYSTEM_ARCHITECTURE.md), [`docs/SECURITY_AND_PRIVACY_ARCHITECTURE.md`](docs/SECURITY_AND_PRIVACY_ARCHITECTURE.md)
- **Phase 12 Deployment & Final Acceptance:** [`docs/PHASE_12_DEPLOYMENT_GUIDE.md`](docs/PHASE_12_DEPLOYMENT_GUIDE.md), [`docs/PHASE_12_FINAL_ACCEPTANCE_REPORT.md`](docs/PHASE_12_FINAL_ACCEPTANCE_REPORT.md)

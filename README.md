# DYNAMISM (PRAMAN) — Local-First Evidence-Controlled AI Transformation Workspace

> **Core principle:** DYNAMISM does not merely generate content from prompts — it transforms user sources into evidence-grounded, audience-specific, security-checked deliverables using local AI models, role-based access control, and mandatory human approval.

---

## Overview

**DYNAMISM** is a privacy-first, local-first AI transformation platform built with **FastAPI**, **SQLite + Alembic**, a dedicated **local Model Gateway**, a **background worker**, and a **Next.js 15 + TypeScript + Tailwind CSS** web application.

Users upload documents (**PDFs up to 50 pages**, DOCX, XLSX, PPTX, TXT, images, **audio**, **video**), website URLs, or pasted text to build a **Canonical Evidence State (CES)**, select target deliverables and an **organization style guide**, generate verified multi-output deliverables locally, inspect citations and false-flag overrides with audit trails, and approve versions for local export.

- **Implementation & Verification Evidence:** See [`EVIDENCE.md`](EVIDENCE.md)
- **10-Document Faithfulness Evaluation Report:** See [`docs/FAITHFULNESS_EVALUATION_REPORT.md`](docs/FAITHFULNESS_EVALUATION_REPORT.md)
- **5-Output Performance Benchmark (deterministic mode):** See [`benchmarks/results/phase2_perf.json`](benchmarks/results/phase2_perf.json)
- **Full Environment & Model Rebuild Guide:** See [`docs/REBUILD_LOCAL_ENV.md`](docs/REBUILD_LOCAL_ENV.md)

---

## Key Capabilities & Current Status

| Area | Capabilities | Status |
|---|---|---|
| **Local Inference & Model Router** | Single local Model Gateway (`127.0.0.1:8100`) routing Ollama (`qwen3:4b-instruct-2507-q4_K_M`, `nomic-embed-text`), Transformers (`moondream2`, `BAAI/bge-reranker-v2-m3`), Faster-Whisper (`tiny.en`), Sherpa-ONNX diarization, and isolated `.venv-paddle` PaddleOCR (`PP-OCRv6` / `PP-StructureV3`) | **Working** |
| **Multimodal Source Studio (Step 1)** | Cloud-animated NotebookLM-style dropzone, Website URL, and Copied Text ingestion with Retry recovery (`NotebookSourceStudio`). **50-page PDF caps** raised across OCR (`max_ocr_pdf_pages: 50`), figure extraction (`max_pages: 50`, `max_images: 40`), section caps (`60`), and agent evidence window (`64` items / `16,000` chars); accepts **audio (`.wav`)** and **video (`.mp4`)** uploads | **Working** |
| **Outputs Studio (Step 2) & Style Guides** | Interactive presets + 160-definition catalogue drawer + **persisted per-organization style guides** (`Formal Executive`, `Concise Public Comms`, plus admin CRUD via `/api/v1/style-guides`):<br>• **Summary** (`kpi_pillars`, `executive_grid`, `editorial_cards`, `modern_accent`, `datasheet_spread`) with **English, Hindi (`hi`), and Telugu (`te`)** output + native vector PDF rendering<br>• **Infographic** (`tree_workflow`, `ribbon_timeline`, `winding_timeline`, `radial_ring`, `zigzag_loops`, `gear_cycle`, `comparison_chart`) in `.png` and `.svg`<br>• **Reports** (Technical, Status, HTML reports — English)<br>• **Email** (`writ.management_memo` — Orange-bordered Plain-Paper Business Letter `.pdf`/`.docx`, English-only)<br>• **Post → Insta** (`vis.social_card` — Instagram Pill-Guide poster `.png`/`.svg`, English-only) | **Working** |
| **Upcoming Studio Tiles & Channels** | `Post → Facebook`, `Post → X`, `Quiz`, `Sites`, `Comics`; blocked multimedia/specialist catalogue formats (`aud.*`, `vid.*`, etc.) | **Soon / Blocked by design** |
| **Multi-Output Review, False-Flag Workflow & Security Gate** | Simultaneous multi-output viewer, schema/evidence validation, fail-closed release gate with security alert acknowledgment & batch ZIP/file download. **Reviewers/Admins can mark flagged claims as `false_flag`** with mandatory rationale persisted in `claim_flag_override` **without erasing the original automated status**; raw vs adjusted counts and audit history remain visible | **Working** |
| **Role-Based Access Control (`admin`, `author`, `reviewer`, `supervisor`) & Auth Gate** | Dedicated portal login cards with `"Local demo account"` notes (`admin`, `author`, `reviewer`, plus Admin-provisioned `supervisor` accounts), strict HTTP `403` isolation (`author`/`supervisor` blocked from approve, false-flag, audit read, and style-guide writes; `reviewer` blocked from supervisor CRUD, settings, audit, and style-guide writes), `DYNAMISM_REQUIRE_AUTH=true` in production scripts / `.env.example` returning `401` on anonymous requests | **Working** |
| **Sliding-Window HTTP Rate Limiting & Audit Logs** | Dependency-free in-memory `SlidingWindowRateLimiter` (`120`/60s general `/api/*`, `20`/60s `POST /api/v1/auth/login`, exempts `/api/v1/health*` and `OPTIONS`) returning RFC 9457 HTTP `429` (`RATE_LIMITED`, `Retry-After`, `X-RateLimit-*`). `/audit` and `GET /api/v1/security/events` surface `user`, `role`, `action`, and `timestamp` | **Working** |
| **Trilingual UI (`EN \| हिं \| తె`), Voice/Chime Alerts & Onboarding Tour** | Full UI switcher with corrected Telugu `shortLabel` (`తె`), Google Noto Indic fonts (`Noto Sans Devanagari`, `Noto Sans Telugu`), tracked `apps/web/components/i18n/data/dict_1..4.json` dictionaries, accessible toasts (`role="alert"`/`assertive` vs `role="status"`/`polite`) with toggleable Web Audio chime/buzzer and `speechSynthesis` (`en-US`/`hi-IN`/`te-IN`), **5-step replayable `<OnboardingTour />`** (`localStorage` + `Escape` + Help controls), and responsive topbar wrapping | **Working** |
| **UI Theme & Ask DYNAMISM Assistant** | White/Black/Red design system, Sterling Gate kinetic sidebar navigation, Glass Folder project cards, `Ask DYNAMISM` panel with mouse-tracking `<MeshGradientSVG />` avatar and bottom-25% `<GradientASCII />` smudge shader | **Working** |

---

## Local Demo Roles & Accounts

> Local development/demo accounts are seeded automatically on auth startup via PBKDF2 hashing (`120,000` iterations) and configurable via environment variables (`DYNAMISM_ADMIN_DEFAULT_PASSWORD`, `DYNAMISM_AUTHOR_DEFAULT_PASSWORD`, `DYNAMISM_REVIEWER_DEFAULT_PASSWORD`). Password hashes and raw tokens are never returned in API responses or logs.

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
├── services/                # Model gateway adapters (Ollama, runtime routing) & subsystems
├── core/                    # Evidence schemas, policies & provenance contracts
├── models/                  # Model registry & routing configs (weights excluded from Git)
├── scripts/                 # Setup, migration, model fetch scripts, prod start/stop, test.ps1/.sh & rebuild_full.ps1
├── tests/                   # Unit, integration (incl. Phase-2 Step 1 & rubric), security & e2e suites
├── benchmarks/              # 10-doc faithfulness workload/runner, 5-output perf runner & saved JSON results
└── docs/                    # Faithfulness report, architecture specs, phase reports, user & rebuild guides
```

> **Note on `.gitignore` & repo size:**  
> Runtime directories (`/data/`, `apps/api/data/`), virtual environments (`.venv/`, `.venv-paddle/`), Node caches (`node_modules/`, `.next/`), `.env`, `.db`, and model weights (`models/vision/`, `models/rerank/`, `models/paddleocr/`, `models/whisper/`, `models/diarization/`) are excluded so GitHub stays far below the 2 GB repo limit. Anchoring `/data/` ensures the UI translation dictionaries in `apps/web/components/i18n/data/` stay tracked in Git so fresh clones build cleanly.

---

## Quick Start (Windows 11)

### Option A — Automated Full Rebuild (Environment + Models + Ollama)

```powershell
# 1. Clone repository
git clone https://github.com/aswi439/praman.git
cd praman

# 2. Rebuild .venv, Node deps, media/PDF/DOCX deps, .venv-paddle, HF weights & Ollama models
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\rebuild_full.ps1
# (Add -CpuOnly if no NVIDIA GPU is present)
```

### Option B — Step-by-Step Setup

1. **Base setup** (creates `.venv`, installs `requirements-dev.txt`, runs `npm install`, creates `.env`, runs Alembic migrations to `g1b2c3d4e5f7`):
   ```powershell
   powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\setup.ps1
   ```
2. **Document, image, and media libraries** + `.venv-paddle` OCR + model downloads (`qwen3:4b-instruct-2507-q4_K_M`, `nomic-embed-text`, Whisper, diarization, vision, reranker) — follow [`docs/REBUILD_LOCAL_ENV.md`](docs/REBUILD_LOCAL_ENV.md).
3. **Start all services** (Gateway `:8100`, API `:8000`, Worker, Web `:3000`; `start-prod.ps1` / `start-prod.sh` default `DYNAMISM_REQUIRE_AUTH=true`):
   ```powershell
   .\scripts\start-prod.ps1
   ```
   Or for local dev hot-reload:
   ```powershell
   .\scripts\dev.ps1
   ```

---

## Verification & Benchmarks

```powershell
# Full automated verification script (ruff lint, pytest --cov=dynamism --cov-fail-under=60, frontend typecheck/test/build)
.\scripts\test.ps1

# Targeted Phase-2 rubric & 50-page PDF checks
$env:PYTHONPATH = "apps/api;.;tests"
.\.venv\Scripts\python.exe -m pytest `
  tests/integration/test_phase2_step1.py `
  tests/integration/test_phase2_rubric.py -vv

# Re-run benchmarks
.\.venv\Scripts\python.exe benchmarks/run_phase2_perf.py --mode deterministic
.\.venv\Scripts\python.exe benchmarks/run_faithfulness.py

# Verify single Alembic head on a brand-new empty SQLite database
.\.venv\Scripts\python.exe -m alembic -c database/alembic.ini heads
.\.venv\Scripts\python.exe -m alembic -c database/alembic.ini upgrade head
```

---

## Latest Measured Highlights (See [`EVIDENCE.md`](EVIDENCE.md) for Full Output)

- **Backend Test Coverage:** **`83%`** (`22,751` statements, `3,967` missed; exceeds `60%` gate) across `tests/unit`, `tests/security`, `tests/integration` (`--ignore=tests/e2e`).
- **Frontend Suite:** `tsc --noEmit` **`0` errors**, Vitest **`12/12` files (`44` tests) passed**, `next build` **`44/44` routes**.
- **5-Output Batch Latency (`--mode deterministic`, mock router):** **`4.013s`** total wall time for a 50-page PDF (`103` evidence records) → 5 outputs / 7 artifacts (targets `< 30s` NFR, `< 60s` R1).
- **10-Document Faithfulness Benchmark (deterministic CES `verify_content`):** **`1.0000`** (`30/30` grounded claims supported), **`20/20 (100.0%)`** injected hallucination / altered-number controls caught.
- **Database Migration:** Single Alembic head **`g1b2c3d4e5f7`** verified on an empty SQLite database.

---

## Documentation Index

- **Submission Proof & Test Evidence:** [`EVIDENCE.md`](EVIDENCE.md)
- **10-Document Faithfulness Report:** [`docs/FAITHFULNESS_EVALUATION_REPORT.md`](docs/FAITHFULNESS_EVALUATION_REPORT.md)
- **Full Environment & Weight Restoration:** [`docs/REBUILD_LOCAL_ENV.md`](docs/REBUILD_LOCAL_ENV.md)
- **Documentation Hub:** [`docs/README.md`](docs/README.md)
- **Architecture & Security:** [`docs/SYSTEM_ARCHITECTURE.md`](docs/SYSTEM_ARCHITECTURE.md), [`docs/SECURITY_AND_PRIVACY_ARCHITECTURE.md`](docs/SECURITY_AND_PRIVACY_ARCHITECTURE.md)
- **Phase 12 Deployment & Final Acceptance:** [`docs/PHASE_12_DEPLOYMENT_GUIDE.md`](docs/PHASE_12_DEPLOYMENT_GUIDE.md), [`docs/PHASE_12_FINAL_ACCEPTANCE_REPORT.md`](docs/PHASE_12_FINAL_ACCEPTANCE_REPORT.md)

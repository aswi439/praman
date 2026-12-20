# DYNAMISM (PRAMAN) — Local-First Evidence-Controlled AI Transformation Workspace

> **Core principle:** DYNAMISM does not merely generate content from prompts — it transforms user sources into evidence-grounded, audience-specific, security-checked deliverables using local AI models and mandatory human approval.

---

## Overview

**DYNAMISM** is a privacy-first, local-first AI transformation platform built with **FastAPI**, **SQLite + Alembic**, a dedicated **local Model Gateway**, a **background worker**, and a **Next.js 15 + TypeScript + Tailwind CSS** web application.

Users combine uploaded documents, website URLs, and pasted text inside a task workspace to build a **Canonical Evidence State (CES)**, select target deliverables in an interactive studio, generate verified outputs through coordinated local agents and structured visual/document renderers, inspect security & evidence checks, and approve versions for local export.

- **Evidence & Verification Summary:** See [`EVIDENCE.md`](EVIDENCE.md)
- **Full Environment & Model Rebuild Guide:** See [`docs/REBUILD_LOCAL_ENV.md`](docs/REBUILD_LOCAL_ENV.md)

---

## Key Capabilities & Current Status

| Area | Capabilities | Status |
|---|---|---|
| **Local Inference & Model Router** | Single local Model Gateway (`127.0.0.1:8100`) routing Ollama (`qwen3:4b-instruct-2507-q4_K_M`, `nomic-embed-text`), Transformers (`moondream2`, `BAAI/bge-reranker-v2-m3`), Faster-Whisper (`tiny.en`), Sherpa-ONNX diarization, and isolated `.venv-paddle` PaddleOCR (`PP-OCRv6` / `PP-StructureV3`) | **Working** |
| **Multimodal Source Studio (Step 1)** | Cloud-animated NotebookLM-style dropzone, Website URL, and Copied Text ingestion with Retry recovery (`NotebookSourceStudio`) | **Working** |
| **Outputs Studio (Step 2)** | Interactive presets + 160-definition catalogue drawer:<br>• **Summary** (`kpi_pillars`, `executive_grid`, `editorial_cards`, `modern_accent`, `datasheet_spread`) with **English, Hindi (`hi`), and Telugu (`te`)** output + native vector PDF rendering<br>• **Infographic** (`tree_workflow`, `ribbon_timeline`, `winding_timeline`, `radial_ring`, `zigzag_loops`, `gear_cycle`, `comparison_chart`) in `.png` and `.svg`<br>• **Reports** (Technical, Status, HTML reports — English)<br>• **Email** (`writ.management_memo` — Orange-bordered Plain-Paper Business Letter `.pdf`/`.docx`, English-only)<br>• **Post → Insta** (`vis.social_card` — Instagram Pill-Guide poster `.png`/`.svg`, English-only) | **Working** |
| **Upcoming Studio Tiles & Channels** | `Post → Facebook`, `Post → X`, `Quiz`, `Sites`, `Comics`; blocked multimedia/specialist catalogue formats (`aud.*`, `vid.*`, etc.) | **Soon / Blocked by design** |
| **Workspace Multi-Output Review & Security Gate** | Simultaneous multi-output viewer, schema/evidence validation, fail-closed release gate with security alert acknowledgment & batch ZIP/file download | **Working** |
| **Role-Based Access (Admin & Supervisor)** | Dedicated login (`admin` & `supervisor` roles), Supervisor creation & management, Admin `Awaiting Review` approval queue (`f1a2b3c4d5e6`), supervisor transformation & review portals (`/supervisor`, `/supervisor-portal`) | **Working** |
| **Trilingual Website UI** | Full interactive UI language switcher (`EN | हिं | తె`) with Google Noto Indic typography (`Noto Sans Devanagari`, `Noto Sans Telugu`) persisted across reloads (`LanguageProvider`) | **Working** |
| **UI Theme & Ask DYNAMISM Assistant** | White/Black/Red design system, Sterling Gate kinetic sidebar navigation, Glass Folder project cards, `Ask DYNAMISM` panel with mouse-tracking `<MeshGradientSVG />` avatar and bottom-25% `<GradientASCII />` smudge shader | **Working** |

---

## Repository Structure

```text
dynamism/
├── apps/
│   ├── api/                 # FastAPI backend, deliverable renderers, CES, security, RBAC & worker
│   └── web/                 # Next.js 15 App Router frontend (TypeScript, Tailwind, Vitest)
├── agents/                  # Specialist agent manifests and instructions
├── skills/                  # Reusable skill manifests and instructions
├── catalog/                 # 170 YAML deliverable definitions (160 active/selectable, 10 blocked) & templates
├── database/                # Alembic config & migrations (through f1a2b3c4d5e6 RBAC & supervisors)
├── services/                # Model gateway adapters (Ollama, runtime routing) & subsystems
├── core/                    # Evidence schemas, policies & provenance contracts
├── models/                  # Model registry & routing configs (weights excluded from Git)
├── scripts/                 # Setup, migration, model fetch scripts, prod start/stop & rebuild_full.ps1
├── tests/                   # Unit, integration, security, renderer, style & RBAC pytest suites
├── benchmarks/              # Saved benchmark runs and latest markdown summaries
└── docs/                    # Architecture specs, phase reports, user guides & rebuild guide
```

> **Why Git Size Is ~7–20 MB Despite a ~18 GB Working Directory:**  
> Local virtual environments (`.venv/`, `.venv-paddle/`), frontend build caches (`apps/web/node_modules/`, `apps/web/.next/`), local SQLite/blob storage (`data/`), and heavyweight model weights (`models/vision/`, `models/rerank/`, `models/paddleocr/`, `models/whisper/`, `models/diarization/`) are excluded in [`.gitignore`](.gitignore) so the repository stays well within GitHub's limits while keeping every local model and script intact on disk.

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

1. **Base setup** (creates `.venv`, installs `requirements-dev.txt`, runs `npm install`, creates `.env`, runs Alembic migrations):
   ```powershell
   powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\setup.ps1
   ```
2. **Document, image, and media libraries** (`pypdf`, `python-docx`, `openpyxl`, `Pillow`, `transformers`, `torch`, etc.) and `.venv-paddle` OCR + model fetch scripts (`fetch_asr_model.py`, `fetch_diarization_models.py`, `fetch_vision_model.py`, `bge-reranker-v2-m3`, and Ollama `qwen3:4b-instruct-2507-q4_K_M` + `nomic-embed-text`) — follow [`docs/REBUILD_LOCAL_ENV.md`](docs/REBUILD_LOCAL_ENV.md).
3. **Start all services** (Gateway `:8100`, API `:8000`, Worker, Web `:3000`):
   ```powershell
   .\scripts\start-prod.ps1
   ```
   Or for local dev hot-reload (`API :8000`, `Worker`, `Web :3000`):
   ```powershell
   .\scripts\dev.ps1
   ```

---

## Running Verification Checks

```powershell
# Backend pytest verification (deliverables, registry, renderers, transformations, infographics, summaries)
$env:PYTHONPATH = "apps/api;."
.\.venv\Scripts\python.exe -m pytest `
  tests/integration/test_summary_styles.py `
  tests/unit/test_deliverables_registry.py `
  tests/integration/test_deliverable_renderers.py `
  tests/integration/test_transformations.py `
  tests/integration/test_infographic_styles.py -q

# Frontend checks
cd apps/web
npm run typecheck
npm run test
npm run build
```

---

## Documentation Index

- **Submission Proof & Test Evidence:** [`EVIDENCE.md`](EVIDENCE.md)
- **Full Environment & Weight Restoration:** [`docs/REBUILD_LOCAL_ENV.md`](docs/REBUILD_LOCAL_ENV.md)
- **Documentation Hub:** [`docs/README.md`](docs/README.md)
- **Architecture & Security:** [`docs/SYSTEM_ARCHITECTURE.md`](docs/SYSTEM_ARCHITECTURE.md), [`docs/SECURITY_AND_PRIVACY_ARCHITECTURE.md`](docs/SECURITY_AND_PRIVACY_ARCHITECTURE.md)
- **Phase 12 Deployment & Final Acceptance:** [`docs/PHASE_12_DEPLOYMENT_GUIDE.md`](docs/PHASE_12_DEPLOYMENT_GUIDE.md), [`docs/PHASE_12_FINAL_ACCEPTANCE_REPORT.md`](docs/PHASE_12_FINAL_ACCEPTANCE_REPORT.md)

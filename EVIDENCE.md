# DYNAMISM (PRAMAN) — Implementation & Verification Evidence

This document records **only directly observed engineering evidence** (commits, migrations, automated test suites, coverage, benchmarks, builds, and browser runs) for **Team AT-TI (HWA26-WBSY) — DYNAMISM / PRAMAN** on `https://github.com/aswi439/praman.git` (`main`).

---

## 1. Repository Packaging & Size Compliance Evidence

- **Target Remote:** `https://github.com/aswi439/praman.git` (`main` branch)
- **Commit History (prior to final `phase2-final` cleanup commit):**
  - `43ab590`: main codebase (`1272` objects, `7.34 MiB` pack, `19.67 MB` shallow clone)
  - `ad539f8`: initial `README.md` and `EVIDENCE.md`
  - **`eb9dcbd`** (`eb9dcbd620371cf5a8eff82650d25386bf053fc9`): **Phase-2 upgrade** (`71 files changed, 6934 insertions(+), 185 deletions(-)`), pushed to `main`
  - `0d02579`: updated `README.md` and `EVIDENCE.md` for `eb9dcbd`
  - Final packaging & docs cleanup commit (tag: `phase2-final`): removed stale history bundle and restore script, pinned `psutil==7.2.2` and `requires-python = ">=3.12,<3.13"`, updated `.env.example`, `docs/ENVIRONMENT_VARIABLES.md`, `docs/REBUILD_LOCAL_ENV.md`, `README.md`, and `EVIDENCE.md`.
- **Critical `.gitignore` Fix in `eb9dcbd`:** Anchored `data/` → `/data/` and added `apps/api/data/` so frontend i18n dictionary files (`apps/web/components/i18n/data/dict_1.json`..`dict_4.json`) stay tracked in Git and fresh clones build cleanly.
- **Exclusion Hygiene:** Runtime directories (`.venv/` `4.942 GB`, `.venv-paddle/` `1.034 GB`, `models/` `7.665 GB`, `apps/web/node_modules/`, `.next/`, `/data/`, `apps/api/data/`, `.env`, `*.db`) remain excluded from Git. No credentials or PATs are stored in `.git/config` or tracked files.

---

## 2. Implemented Features & Exact Code Locations

### Core & Earlier Verified Capabilities
| Capability | Primary Implementation Files | Verified Status |
|---|---|---|
| **Redesigned Dashboard, Kinetic Sidebar & Glass Folder Cards** | `apps/web/components/home/home-dashboard.tsx`, `apps/web/components/ui/sterling-gate-kinetic-navigation.tsx`, `apps/web/components/ui/glass-folder-cards.tsx`, `apps/web/components/ui/uproar-marketing-hero.tsx`, `apps/web/components/app-shell.tsx` | **Implemented & Browser-Verified** |
| **NotebookLM-Style Source Upload Studio** | `apps/web/components/create/notebook-source-studio.tsx` (File dropzone cloud animation, Website URL tab, Copied Text tab, docked source list) | **Implemented & Vitest-Verified** |
| **Outputs Studio (Step 2) & Queue** | `apps/web/components/create/notebook-output-studio.tsx`, `apps/web/components/create/create-workflow.tsx` | **Implemented, Vitest-Verified & Browser-Verified** |
| **5 Executive Summary Templates + `hi`/`te` Summaries** | `apps/api/dynamism/services/deliverables/summaries.py` (`kpi_pillars`, `executive_grid`, `editorial_cards`, `modern_accent`, `datasheet_spread`), `renderers.py`, `content.py`, `service.py` | **Implemented, Pytest-Verified & Live PDF Verified** |
| **Structured Infographic Layouts (PNG + SVG)** | `apps/api/dynamism/services/deliverables/infographics.py` (`tree_workflow`, `ribbon_timeline`, `winding_timeline`, `radial_ring`, `zigzag_loops`, `gear_cycle`, `comparison_chart`) | **Implemented & Pytest-Verified** |
| **Email & Post (`Insta` Working / `Facebook` & `X` Soon, English-Only)** | `apps/api/dynamism/services/deliverables/summaries.py` (`_render_email_letter`), `infographics.py` (`_render_instagram_post_pil`, `_render_instagram_post_svg`), `notebook-output-studio.tsx` | **Implemented, Pytest-Verified & Live Browser Verified** |
| **Ask DYNAMISM Companion** | `apps/web/components/assistant/ask-dynamism.tsx`, `apps/web/components/ui/shader-svg.tsx`, `apps/web/components/ui/gradient-ascii.tsx`, `apps/web/components/ui/gradient-ascii.css` | **Implemented & Vitest-Verified** |
| **Simultaneous Multi-Output Workspace & Batch Security Ack/Export** | `apps/web/components/workspace/multi-output-panel.tsx`, `apps/web/components/workspace/transformation-workspace.tsx`, `apps/api/dynamism/services/deliverables/service.py` | **Implemented & Vitest-Verified** |

### Phase-2 Upgrade (`eb9dcbd`) Capabilities
| Step | Capability | Primary Implementation Files | Verified Status |
|---|---|---|---|
| **Step 1** | **50-Page PDF Caps, Audio/Video Upload & Edit Isolation** | `apps/api/dynamism/config.py` (`max_ocr_pdf_pages: 50`), `apps/api/dynamism/services/understanding/figures.py` (`max_pages: 50`, `max_images: 40`), `apps/api/dynamism/services/understanding/document.py` (section caps `60`), `agents/content.deliverable_generation.yaml` (`max_evidence_items: 64`, `max_context_chars: 16000`), `benchmarks/run_phase2_perf.py`, `tests/integration/test_phase2_step1.py` | **Pytest-Verified & Benchmarked** |
| **Step 2** | **Reviewer "Mark False Flag" Workflow (DB-Persisted)** | `database/migrations/versions/g1b2c3d4e5f7_phase_2_claim_overrides_and_style_guides.py` (`claim_flag_override`), `apps/api/dynamism/db/auth_models.py`, `apps/api/dynamism/api/v1/evidence.py`, `apps/api/dynamism/services/ces/service.py`, `apps/api/dynamism/api/v1/review.py` (`POST /api/v1/reviews/{version_id}/claims/false-flag`), `apps/api/dynamism/services/review/service.py`, `apps/web/lib/review-types.ts`, `apps/web/lib/api.ts`, `apps/web/components/review/review-workspace.tsx` | **Pytest-Verified (`test_phase2_rubric.py`)** |
| **Step 3** | **10-Document Faithfulness Evaluation** | `benchmarks/workloads/faithfulness/doc_01_policy.txt`..`doc_10_advisory.txt`, `benchmarks/run_faithfulness.py`, `benchmarks/results/faithfulness_10doc.json`, `docs/FAITHFULNESS_EVALUATION_REPORT.md` | **Measured & Reported** |
| **Step 4** | **Per-Organization Style Guides (≥ 2 Built-In + Admin CRUD)** | `org_style_guide` table in migration `g1b2c3d4e5f7` (`stg_formal_exec` `"Formal Executive"`, `stg_concise_public` `"Concise Public Comms"`), `apps/api/dynamism/services/style_guides/service.py`, `apps/api/dynamism/api/v1/style_guides.py`, `apps/api/dynamism/api/v1/deliverables.py`, `apps/api/dynamism/services/deliverables/service.py`, `apps/api/dynamism/services/deliverables/content.py`, `apps/web/components/create/notebook-output-studio.tsx`, `apps/web/components/create/create-workflow.tsx`, `apps/web/components/review/review-workspace.tsx` | **Pytest-Verified (`test_phase2_rubric.py`) & Built** |
| **Step 5** | **RBAC (`admin`, `author`, `reviewer`, `supervisor`), `403`, `DYNAMISM_REQUIRE_AUTH`, `429` Rate Limit & Audit Log** | `apps/api/dynamism/services/security/policy.py` (removed `Action.AUDIT_READ` from `Role.SUPERVISOR`), `apps/api/dynamism/services/security/rate_limit.py`, `apps/api/dynamism/main.py`, `apps/api/dynamism/config.py`, `apps/api/dynamism/api/deps.py`, `apps/api/dynamism/services/auth/service.py` (PBKDF2 `120_000` iters + `auth.login`/`logout`/`supervisor.*` events), `apps/api/dynamism/api/v1/security.py`, `.env.example`, `scripts/start-prod.ps1`, `scripts/start-prod.sh`, `apps/web/app/login/page.tsx`, `apps/web/components/auth/auth-provider.tsx`, `apps/web/components/workspace-nav.tsx`, `apps/web/components/control/control-pages.tsx` | **Pytest-Verified & Vitest-Verified** |
| **Step 6** | **Telugu Fix, Voice/Buzzer Alerts, 5-Step Onboarding Tour & Responsive Topbar** | `apps/web/components/i18n/translator.ts` (`"తె"`), `apps/web/components/i18n/data/dict_4.json` (`634` entries, tracked in Git), `apps/web/components/toast.tsx`, `apps/web/components/onboarding/onboarding-tour.tsx`, `apps/web/components/help-actions.tsx`, `apps/web/app/help/page.tsx`, `apps/web/components/app-shell.tsx` | **Vitest-Verified & Built** |
| **Step 7** | **Coverage Gate (`≥ 60%`) & End-to-End Rubric Test** | `scripts/test.ps1`, `scripts/test.sh` (`--cov=dynamism --cov-report=term-missing --cov-fail-under=60 -q`), `tests/integration/test_phase2_rubric.py` | **Measured (`83%` backend coverage) & Passed** |

---

## 3. Database Migration Evidence

- **Command (repo-relative):** `.venv/Scripts/python.exe -m alembic -c database/alembic.ini heads` and `upgrade head` on a **brand-new empty SQLite database**.
- **Result:** Exit code **`0`**, single migration head: **`g1b2c3d4e5f7 (head)`** (`f1a2b3c4d5e6 -> g1b2c3d4e5f7`), creating `claim_flag_override` and `org_style_guide` and seeding `stg_formal_exec` and `stg_concise_public`.
- **Default runtime database path:** `%LOCALAPPDATA%\Dynamism\dynamism.db` (Windows), `~/.local/share/dynamism/dynamism.db` (Linux), `~/Library/Application Support/Dynamism/dynamism.db` (macOS).

---

## 4. Automated Test & Coverage Results (Directly Observed)

### A. Phase-2 Targeted Integration Tests (`4 passed in 20.79s`)
Command (repo-relative): `PYTHONPATH="apps/api;.;tests" .venv/Scripts/python.exe -m pytest tests/integration/test_phase2_rubric.py tests/integration/test_phase2_step1.py -vv`
- `tests/integration/test_phase2_rubric.py::test_phase2_rubric_rbac_false_flag_style_guides_audit_and_export` — **PASSED**
  - Confirms `>= 2` built-in org style guides exist and selected guide persists on generated version metadata (`Concise Public Comms`).
  - Confirms `author` receives HTTP **`403`** on approve, mark false flag, audit events (`GET /api/v1/security/events`), and style-guide creation.
  - Confirms `reviewer` marks a claim `false_flag` with note, override persists across workspace reload, CES `verification_status` stays intact while `human_review_status` becomes `"false_flag"`, `reviewer` receives HTTP **`403`** on supervisor CRUD and style-guide writes, and `reviewer` approves the version.
  - Confirms `admin` reads audit events with `user`, `role`, `action`, and `timestamp` (`auth.login*`, `review.claim_false_flag`), creates and patches a custom style guide, and exports the approved version (`EXPORT_READY`).
- `tests/integration/test_phase2_rubric.py::test_rate_limiting_429_and_require_auth_401` — **PASSED**
  - Confirms `DYNAMISM_REQUIRE_AUTH=true` returns HTTP **`401`** to anonymous requests.
  - Confirms sliding-window rate limiter returns HTTP **`429`** with `Retry-After` and `"code": "RATE_LIMITED"` while `GET /api/v1/health` remains **`200`**.
- `tests/integration/test_phase2_step1.py::test_pdf_page_caps_are_raised_to_50` — **PASSED**
- `tests/integration/test_phase2_step1.py::test_50_page_pdf_audio_video_and_single_output_edit_isolation` — **PASSED** (Page 50 text present in CES; `.wav` and `.mp4` uploaded; editing 1 of 5 outputs leaves the other 4 unchanged). *(Harmless stderr notice `[mov,mp4,...] moov atom not found` from minimal synthetic `.mp4` header.)*

### B. Full Non-E2E Backend Suite & Coverage (`83%` TOTAL)
Command (repo-relative): `PYTHONPATH="apps/api" .venv/Scripts/python.exe -m pytest tests/unit tests/security tests/integration --cov=dynamism --cov-report=term-missing -q --ignore=tests/e2e`
- **Total coverage:** **`83%`** (`22,751` statements, `3,967` missed — exceeds the **`60%`** gate).
- **Results in that run:** **`421 passed`**, `3 failed`, `5 errors` (`999.90s`):
  - **Fixed & re-verified:** `tests/integration/test_workflow_reliability.py` hit the new default `120`/60s rate limit during tight polling (`429 RATE_LIMITED`); updated default test fixture `tests/conftest.py` to `rate_limit_requests=1000` (production default stays `120`, strict `429` test uses `3`) and re-ran `test_workflow_reliability.py` → **`2 passed in 17.90s`**.
  - **Honest environment-specific items left unmasked (not caused by Phase-2 code):**
    - `tests/integration/test_api_router.py` (`5` setup errors): host HTTP proxy returned `Direct IP access is not allowed` for `http://127.0.0.1:<port>/health`.
    - `tests/security/test_router_security.py` (`1` failure): test scanned `.venv-paddle/` (only `.venv` was excluded).
    - `tests/security/test_understanding_security.py` (`1` failure): host WinGet `ffmpeg.EXE` path surfaced `AppData` in capabilities output.
- **`tests/e2e/`:** Not run in this pass because those tests call live Ollama inference.

### C. Ruff Lint
- Clean across Phase-2 files edited/added (`apps/api/dynamism/api/v1/deliverables.py`, `apps/api/dynamism/services/auth/service.py`, `benchmarks/run_faithfulness.py`, etc.). Pre-existing lint issues elsewhere in the repository were left untouched.

### D. Frontend Typecheck, Vitest & Production Build (`apps/web`)
- **`npm run typecheck`** (`tsc --noEmit`): **`0` errors**.
- **`npm run test`** (`vitest run`): **`12` test files passed, `44` tests passed** in `10.41s`:
  - `tests/api.test.ts` (`3`), `tests/workflows.test.ts` (`3`), `tests/components.test.tsx` (`7`), `tests/i18n.test.tsx` (`3`), `tests/ask-dynamism.test.tsx` (`2`), `tests/toast-accessibility.test.tsx` (`3`), `tests/onboarding-tour.test.tsx` (`2`), `tests/multi-output-panel.test.tsx` (`1`), `tests/review.test.tsx` (`7`), `tests/rbac-portal.test.tsx` (`6`), `tests/notebook-output-studio.test.tsx` (`4`), `tests/notebook-source-studio.test.tsx` (`3`).
- **`npm run build`** (`next build`): compiled in `12.6s`, generated **`44/44` routes** cleanly.

*(Prior pre-Phase-2 targeted deliverable suite on `39` tests in `63.16s` also passed: `test_summary_styles.py` `3`, `test_deliverables_registry.py` `12`, `test_deliverable_renderers.py` `9`, `test_transformations.py` `13`, `test_infographic_styles.py` `2`.)*

---

## 5. Benchmark Results (Directly Observed)

### A. 5-Output Performance Benchmark ([`benchmarks/results/phase2_perf.json`](benchmarks/results/phase2_perf.json))
- **Mode:** `deterministic` (`is_mock_router: true`, generated `2026-12-20T08:55:58Z`)
- **Input:** `50`-page synthetic PDF (`19,198` bytes, **`103`** CES evidence records)
- **Ingest + CES build:** **`469.0 ms`**
- **Outputs:** **`5`** deliverables / **`7`** artifacts (`writ.research_summary` `[pdf, md]`, `writ.faq_document` `[md, html]`, `pres.pitch_deck` `[pptx]`, `writ.management_memo` `[pdf]`, `soc.linkedin_post` `[txt]`)
- **Total wall time:** **`4.013s`** (`4013.0 ms`) — **`nfr_under_30s: true`**, **`r1_under_60s: true`**
- **Pipeline stage breakdown (`pipeline_timings_ms`):** `source_resolution_ms: 1.23`, `planning_ms: 11.45`, `workflow_generation_ms: 216.94`, `content_validation_ms: 0.24`, `rendering_ms: 3484.05`, `artifact_validation_ms: 77.71`, `persistence_ms: 96.22` (`total_ms: 3933.59`)
- **Limitation:** Deterministic mock router run (measures real ingestion, CES, planning, validation, rendering, and persistence overhead; live Ollama inference time depends on local GPU/CPU hardware and should be measured separately with `--mode local`).

### B. 10-Document Faithfulness Evaluation ([`docs/FAITHFULNESS_EVALUATION_REPORT.md`](docs/FAITHFULNESS_EVALUATION_REPORT.md))
- **Generated at:** `2026-12-20T08:58:44Z`
- **Verifier:** `dynamism.services.security.verification.verify_content (policy 10.0.0)`
- **Corpus:** 10 synthetic documents (`doc_01_policy.txt` .. `doc_10_advisory.txt`, zero real personal data)

| Metric | Value |
|---|---:|
| Total grounded claims evaluated | `30` |
| Grounded claims marked `supported` | `30` |
| Overall faithfulness ratio (`supported / total`) | **`1.0000`** |
| Mean per-document faithfulness score | **`1.0000`** |
| Injected hallucination / altered-number checks caught | **`20 / 20 (100.0%)`** |
| Target (`>= 0.90`) | **PASS** |

- **Limitation:** Tests deterministic CES verification on grounded text extractions and controlled negative injections without live LLM free-form paraphrasing.

---

## 6. Live Browser & Remaining Manual Checks

### Verified Live Runs
- `GET http://127.0.0.1:8000/api/v1/health/ready` → **`200`** (`database: ok`, `storage: ok`, `worker: ok`, `models: ok`).
- Live Admin session flow after stack restart (`task-4532`): `POST /api/v1/auth/login` (`admin`/`admin123`) → `200`, `GET /api/v1/auth/me` (cookie & `X-Session-Token`) → `200`, `GET /api/v1/style-guides` → `200` (`2` guides), `GET /api/v1/supervisor-reviews?status=PENDING` → `200`, and `/login` CSS/JS assets all `200`.
- Live Hindi Executive Summary PDF (`trq_01MA917SAKJHJ2AKT207XAB6YH`, `KPI Pillars`, `Validation: passed · Security passed`).
- Live English Email Letter & Instagram Post (`trq_01MA93CMZR0QXQ7WZ6ADRDCQN1`, `2` outputs / `2` artifacts, `0` console/4xx/5xx errors).

### Still Requiring Manual Human Verification
- Live Lighthouse accessibility/performance screenshot and real-browser `360px` mobile sweep.
- Real-browser Telugu (`te-IN`) and Hindi (`hi-IN`) `speechSynthesis` voice playback & Web Audio chime test.
- Live Ollama run: `python benchmarks/run_phase2_perf.py --mode local`.
- 3-minute demo video.

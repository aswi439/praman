# DYNAMISM — Environment Variables

All variables use the `DYNAMISM_` prefix. The frontend uses `NEXT_PUBLIC_*`. Values are
validated at startup; an invalid value stops the process instead of being ignored.

A secret is never logged and never committed. `.env` is gitignored.

---

## Backend (`apps/api`)

| Variable | Default | Secret | Meaning |
|---|---|---|---|
| `DYNAMISM_ENVIRONMENT` | `development` | no | Free-form label. `test` is used by the suite. |
| `DYNAMISM_LOG_LEVEL` | `INFO` | no | `DEBUG`, `INFO`, `WARNING`, `ERROR`, `CRITICAL`. An invalid value refuses to boot. |
| `DYNAMISM_DATA_DIR` | OS-specific (see below) | no | Root for database, blobs, tmp, logs, backups. |
| `DYNAMISM_DATABASE_URL` | `sqlite:///<data>/dynamism.db` | no | Override the database URL (tests use a temp file). |
| `DYNAMISM_API_HOST` | `127.0.0.1` | no | Non-loopback values are refused unless exposure is allowed. |
| `DYNAMISM_API_PORT` | `8000` | no | API port. |
| `DYNAMISM_WEB_ORIGIN` | `http://127.0.0.1:3000` | no | Browser origin allowed to mutate state (`localhost:3000` and `localhost:3005` also permitted). |
| `DYNAMISM_ALLOW_NETWORK_EXPOSURE` | `false` | no | Must be `true` to bind a non-loopback host. |
| `DYNAMISM_LOCAL_TOKEN` | unset | **yes** | When set, every API call except health needs `X-Dynamism-Token`. |
| `DYNAMISM_MAX_UPLOAD_MB` | `200` | no | Per-file limit. |
| `DYNAMISM_TASK_TOTAL_MB` | `1000` | no | Per-task total upload limit. |
| `DYNAMISM_WORKSPACE_SOFT_LIMIT_GB` | `20` | no | Warning level. |
| `DYNAMISM_WORKSPACE_HARD_LIMIT_GB` | `50` | no | New uploads are refused above this. |
| `DYNAMISM_GATEWAY_URL` | `http://127.0.0.1:8100` | no | Model gateway base URL. |
| `DYNAMISM_GATEWAY_TOKEN` | unset | **yes** | Bearer token sent to the gateway. |
| `DYNAMISM_GATEWAY_TIMEOUT_SECONDS` | `5.0` | no | Health and request timeout to the gateway. |
| `DYNAMISM_ASSISTANT_PROVIDER` | `router` | no | `router` uses the local Model Gateway; `mock` is the labelled deterministic test provider. |
| `DYNAMISM_INFERENCE_TIMEOUT_SECONDS` | `420.0` | no | Timeout for local model inference calls. |
| `DYNAMISM_REPO_ROOT` | auto-detected | no | Where `catalog/`, `agents/`, `skills/`, and `models/` live. Set by launch scripts. |

### Understanding limits (Phase 04 / Phase-2)

| Variable | Default | Secret | Meaning |
|---|---|---|---|
| `DYNAMISM_MAX_UNDERSTANDING_OBSERVATIONS` | `300` | no | Cap on observations per source. |
| `DYNAMISM_MAX_UNDERSTANDING_ROWS` | `5000` | no | Rows profiled per table. |
| `DYNAMISM_MAX_UNDERSTANDING_SHEETS` | `10` | no | Sheets profiled per workbook. |
| `DYNAMISM_OCR_MAX_PIXELS` | `25000000` | no | Larger images are downscaled before OCR; boxes are mapped back. |
| `DYNAMISM_MAX_OCR_BLOCKS` | `200` | no | OCR block cap per image or page. |
| `DYNAMISM_MAX_OCR_PDF_PAGES` | `50` | no | Pages OCR-read in a scanned PDF (raised from `20` in Phase-2). |
| `DYNAMISM_MAX_VIDEO_SAMPLE_FRAMES` | `12` | no | Frames sampled per video. |
| `DYNAMISM_MAX_VIDEO_ANALYSIS_SECONDS` | `1800` | no | Video seconds analysed. |
| `DYNAMISM_MAX_AUDIO_ANALYSIS_SECONDS` | `7200` | no | Audio seconds analysed for silence. |

### Local speech, diarization, vision, and OCR models

Weights are never downloaded by the application. Each fetch script is run once, on
purpose, and the files are gitignored.

| Variable | Default | Secret | Meaning |
|---|---|---|---|
| `DYNAMISM_MODELS_DIR` | `<repo>/models` | no | Base directory for all local model weights (Transformers, Whisper, Diarization, TTS, Vision, Reranker, and PaddleOCR). Point to a shared folder to reuse models across Git branches/worktrees. |
| `DYNAMISM_OFFLINE_MODE` | `false` | no | When `true`, `scripts/artifacts.py fetch` and runtime adapters (e.g., PaddleOCR) refuse any network download attempt and fail clearly if local models are missing. |
| `DYNAMISM_TRANSFORMERS_DEVICE` | `auto` | no | `auto`, `cuda`, or `cpu` for local Hugging Face Transformers adapters. |
| `DYNAMISM_ASR_MODEL_DIR` | `models/whisper/tiny.en` | no | Local Whisper directory. Fetch with `scripts/fetch_asr_model.py`. |
| `DYNAMISM_ASR_DEVICE` | `cpu` | no | `cpu` or `cuda` for CTranslate2. |
| `DYNAMISM_ASR_COMPUTE_TYPE` | `int8` | no | CTranslate2 compute type. |
| `DYNAMISM_ASR_BEAM_SIZE` | `1` | no | Whisper beam size. |
| `DYNAMISM_ASR_VAD` | `true` | no | Whisper voice activity filter. |
| `DYNAMISM_ASR_MAX_SECONDS` | `1800` | no | Speech seconds transcribed. |
| `DYNAMISM_DIARIZATION_ENABLED` | `true` | no | Turns local diarization on or off. |
| `DYNAMISM_DIARIZATION_DIR` | `models/diarization` | no | Segmentation and embedding models. Fetch with `scripts/fetch_diarization_models.py`. |
| `DYNAMISM_DIARIZATION_NUM_SPEAKERS` | `-1` | no | `-1` clusters automatically. |
| `DYNAMISM_DIARIZATION_CLUSTER_THRESHOLD` | `0.5` | no | Lower gives more speakers. |
| `DYNAMISM_DIARIZATION_MAX_SECONDS` | `1800` | no | Seconds diarized. |
| `DYNAMISM_VISION_ENABLED` | `true` | no | Turns local vision-language description on or off. |
| `DYNAMISM_VLM_MODEL_DIR` | `models/vision/moondream2` | no | Local vision-language model. Fetch with `scripts/fetch_vision_model.py`. |
| `DYNAMISM_VLM_DEVICE` | `auto` | no | `auto` uses CUDA when PyTorch sees it, else CPU. |
| `DYNAMISM_VLM_MAX_IMAGE_PIXELS` | `2000000` | no | Larger images are downscaled before the model sees them. |
| `DYNAMISM_VLM_MAX_TOKENS` | `128` | no | Output token cap per answer. |
| `DYNAMISM_VLM_TIME_BUDGET_SECONDS` | `60` | no | Wall-clock budget per image. |
| `DYNAMISM_VLM_MAX_VIDEO_FRAMES` | `3` | no | Sampled frames described per video. |
| `DYNAMISM_PADDLE_PYTHON` | auto (`.venv-paddle`) | no | Path to the isolated PaddleOCR Python interpreter. |
| `DYNAMISM_PADDLE_MODEL_SOURCE` | `huggingface` | no | Passed as `PADDLE_PDX_MODEL_SOURCE` to the PaddleOCR worker. |

Default data root and SQLite database path:

| OS | Data root | Default SQLite DB |
|---|---|---|
| Windows | `%LOCALAPPDATA%\Dynamism` | `%LOCALAPPDATA%\Dynamism\dynamism.db` |
| Linux | `~/.local/share/dynamism` | `~/.local/share/dynamism/dynamism.db` |
| macOS | `~/Library/Application Support/Dynamism` | `~/Library/Application Support/Dynamism/dynamism.db` |

### Orchestrator limits (Phase 08)

| Variable | Default | Secret | Meaning |
|---|---|---|---|
| `DYNAMISM_ORCHESTRATOR_PLANNER` | `auto` | no | `auto` allows a validated model plan proposal with deterministic fallback; `deterministic` uses keyword rules only. |
| `DYNAMISM_ORCHESTRATOR_MAX_PARALLEL_TASKS` | `2` | no | Maximum independent tasks that run at the same time per workflow (1–900). |
| `DYNAMISM_ORCHESTRATOR_MAX_TASKS` | `8` | no | Maximum tasks in one workflow plan. |
| `DYNAMISM_ORCHESTRATOR_TASK_TIMEOUT_SECONDS` | `600` | no | Per-task wall-clock timeout. |
| `DYNAMISM_ORCHESTRATOR_MAX_TASK_ATTEMPTS` | `2` | no | Maximum attempts for a retryable task failure. |
| `DYNAMISM_ORCHESTRATOR_APPROVAL_MODEL_TASKS` | `3` | no | Number of model-using tasks that triggers required plan approval. |

All limits are enforced server-side; a workflow request cannot raise them. Invalid values refuse to boot.

### Security, RBAC demo accounts & HTTP rate limiting (Phase 10 / Phase-2)

| Variable | Default | Secret | Meaning |
|---|---|---|---|
| `DYNAMISM_SECURITY_BLOCK_ON_INCOMPLETE` | `false` | no | Refuse download when output inspection could not cover the whole file. |
| `DYNAMISM_REQUIRE_AUTH` | `false` (code) / `true` (`.env.example`, `start-prod.*`) | no | When `true`, missing/invalid session returns HTTP `401` instead of falling back to `local_principal()`. |
| `DYNAMISM_ADMIN_DEFAULT_PASSWORD` | `admin123` (local demo only) | **yes** | Initial password for seeded `admin` account (`usr_admin_local`, PBKDF2 `120,000` iters). |
| `DYNAMISM_AUTHOR_DEFAULT_PASSWORD` | `author123` (local demo only) | **yes** | Initial password for seeded `author` account (`usr_author_local`, PBKDF2 `120,000` iters). |
| `DYNAMISM_REVIEWER_DEFAULT_PASSWORD` | `reviewer123` (local demo only) | **yes** | Initial password for seeded `reviewer` account (`usr_reviewer_local`, PBKDF2 `120,000` iters). |
| `DYNAMISM_RATE_LIMIT_ENABLED` | `true` | no | Enables the in-memory sliding-window HTTP rate limiter (`429 RATE_LIMITED` with `Retry-After`). |
| `DYNAMISM_RATE_LIMIT_REQUESTS` | `120` | no | Max requests per client IP per window on general `/api/*` routes (`/api/v1/health*` and `OPTIONS` exempt). |
| `DYNAMISM_RATE_LIMIT_AUTH_REQUESTS` | `20` | no | Stricter max requests per client IP per window on `POST /api/v1/auth/login`. |
| `DYNAMISM_RATE_LIMIT_WINDOW_SECONDS` | `60` | no | Sliding window duration in seconds. |
| `DYNAMISM_SECURITY_PRINCIPALS_JSON` | unset | **yes** | Static principal registry: JSON list of `{id, name, role, tenant, projects, clearance, token_sha256}`. When set, every API request needs a bearer token. |

`tenant` limits the principal to projects with that `tenant_id`. `clearance` is the highest classification it may read (`PUBLIC`, `INTERNAL`, `CONFIDENTIAL`, `RESTRICTED`; default from the role).

The registry holds only token digests (SHA-256 hex). Generate one with:

```bash
python -c "import hashlib,sys; print(hashlib.sha256(sys.argv[1].encode()).hexdigest())" "<your-token>"
```

Never put a raw token in the variable or in a commit.

## Worker

The worker reads the same variables. It also writes a heartbeat row
(`app_config.worker.heartbeat`) that health checks read.

## Model gateway (`services/model_gateway`)

| Variable | Default | Secret | Meaning |
|---|---|---|---|
| `DYNAMISM_GATEWAY_HOST` | `127.0.0.1` | no | Bind address. |
| `DYNAMISM_GATEWAY_PORT` | `8100` | no | Port. |
| `DYNAMISM_GATEWAY_TOKEN` | unset | **yes** | Require `Authorization: Bearer <token>`. |
| `DYNAMISM_MODELS_DIR` | `<repo>/models` | no | Local directory containing downloaded model weights. |
| `DYNAMISM_TRANSFORMERS_DEVICE` | `auto` | no | Device override for Transformers adapters (`auto`, `cuda`, `cpu`). |
| `DYNAMISM_ROUTER_DEV_MODE` | `0` | no | When `1`, allows loading models whose licence review is still pending (debug only). |
| `DYNAMISM_ALLOW_MOCK_ADAPTER` | `0` | no | Test-only switch enabling the labelled mock runtime adapter. Never enable in production. |
| `DYNAMISM_PADDLE_PYTHON` | auto (`.venv-paddle`) | no | Python interpreter path for the isolated PaddleOCR subprocess. |
| `DYNAMISM_PADDLE_MODEL_SOURCE` | `huggingface` | no | Model source passed to `PADDLE_PDX_MODEL_SOURCE`. |
| `DYNAMISM_REPO_ROOT` | auto | no | Locate `models/registry.yaml`. |

## Frontend (`apps/web`)

| Variable | Default | Secret | Meaning |
|---|---|---|---|
| `NEXT_PUBLIC_API_BASE_URL` | `http://127.0.0.1:8000/api/v1` | no | API base URL baked into the client bundle. |

`NEXT_PUBLIC_*` values are public. Never put a secret in one.

## Rules

1. A secret belongs in `.env` (local) or the OS keychain, never in source.
2. The API refuses a non-loopback bind unless `DYNAMISM_ALLOW_NETWORK_EXPOSURE=true`.
3. Logs redact Bearer tokens, API-key patterns and JWTs. A canary test asserts that
   document content never appears in logs.
4. Changing a limit takes effect on restart.

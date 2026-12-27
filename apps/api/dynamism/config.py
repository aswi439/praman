"""Typed application configuration.

All settings come from environment variables with the ``DYNAMISM_`` prefix or from a
local ``.env`` file. An invalid configuration refuses to boot: see :func:`load_settings`.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

LOOPBACK_HOSTS = {"127.0.0.1", "localhost", "::1"}


def default_data_dir() -> Path:
    """Return the per-OS data root, overridable with DYNAMISM_DATA_DIR."""
    override = os.environ.get("DYNAMISM_DATA_DIR")
    if override:
        return Path(override).expanduser().resolve()
    if sys.platform == "win32":
        base = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
        return Path(base) / "Dynamism"
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "Dynamism"
    return Path.home() / ".local" / "share" / "dynamism"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="DYNAMISM_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_name: str = "DYNAMISM"
    app_version: str = "0.9.0"
    environment: str = "development"
    api_host: str = "127.0.0.1"
    api_port: int = 8000
    web_origin: str = "http://127.0.0.1:3000"

    data_dir: Path = Field(default_factory=default_data_dir)
    database_url: str | None = None
    log_level: str = "INFO"

    allow_network_exposure: bool = False
    local_token: str | None = None

    max_upload_mb: int = 200
    task_total_mb: int = 1000
    max_files_per_task: int = 30
    max_urls_per_task: int = 20
    max_text_chars: int = 200_000
    workspace_soft_limit_gb: int = 20
    workspace_hard_limit_gb: int = 50

    # Ingestion limits. Every limit lives here, not inside parsers.
    max_archive_uncompressed_mb: int = 500
    max_archive_entries: int = 200
    max_archive_depth: int = 2
    extraction_timeout_seconds: int = 120
    max_extracted_chars: int = 1_000_000
    max_extracted_segments: int = 10_000
    max_sheet_rows: int = 2_000
    max_sheet_columns: int = 100

    # Phase 04 understanding limits. These bound local CPU, memory and OCR work.
    max_understanding_observations: int = 300
    max_understanding_rows: int = 5_000
    max_understanding_columns: int = 100
    max_understanding_sheets: int = 10
    ocr_max_pixels: int = 25_000_000
    max_ocr_blocks: int = 200
    max_ocr_pdf_pages: int = 50
    max_video_sample_frames: int = 12
    max_video_analysis_seconds: int = 1_800
    max_audio_analysis_seconds: int = 7_200
    # Local speech-to-text. The model is never downloaded by the application.
    asr_model_dir: str = "models/whisper/tiny.en"
    asr_device: str = "cpu"
    asr_compute_type: str = "int8"
    asr_beam_size: int = 1
    asr_vad: bool = True
    asr_max_seconds: int = 1_800

    # Local speaker diarization. Models are opt-in: scripts/fetch_diarization_models.py
    diarization_enabled: bool = True
    diarization_dir: str = "models/diarization"
    diarization_num_speakers: int = -1
    diarization_cluster_threshold: float = 0.5
    diarization_max_seconds: int = 1_800

    # Local vision-language understanding. Model is opt-in: scripts/fetch_vision_model.py
    vision_enabled: bool = True
    vlm_model_dir: str = "models/vision/moondream2"
    vlm_device: str = "auto"
    vlm_max_image_pixels: int = 2_000_000
    vlm_max_tokens: int = 128
    vlm_time_budget_seconds: float = 60.0
    vlm_max_video_frames: int = 3

    # URL retrieval. Network use is explicit and separately limited.
    max_url_mb: int = 25
    url_timeout_seconds: float = 15.0
    url_max_redirects: int = 5
    # Test-only escape hatch. Never enable for a normal local install.
    url_allow_private_addresses: bool = False

    gateway_url: str = "http://127.0.0.1:8100"
    gateway_token: str | None = None
    gateway_timeout_seconds: float = 15.0

    # Phase 06: the assistant and every other module ask the Model Router for inference.
    # 'router' is the local-only path; 'mock' is the labelled test provider.
    assistant_provider: str = "router"
    assistant_reply_prefix: str = "[UNAVAILABLE] No local model is configured."
    assistant_max_output_tokens: int = 512
    inference_timeout_seconds: float = 420.0

    # Phase 08 orchestration limits. Every workflow is bounded by these server values.
    orchestrator_planner: str = "auto"
    orchestrator_max_parallel_tasks: int = 2
    orchestrator_max_tasks: int = 50
    orchestrator_task_timeout_seconds: int = 600
    orchestrator_max_task_attempts: int = 2
    orchestrator_approval_model_tasks: int = 900

    # Phase 10 security. Inspection that cannot cover a whole file is reported as
    # INCOMPLETE. Set this only when the local policy requires a complete inspection
    # before any download.
    security_block_on_incomplete: bool = False
    # Phase 10 remedial work: a static principal registry with SHA-256 token digests.
    # Empty means the single local principal. When set, every API request needs a
    # bearer token and receives only its role's actions and project scope. User
    # account management and organisation tenants stay Phase 12 work.
    # Phase-2 RBAC session enforcement & HTTP rate limiting.
    # require_auth defaults to False only so legacy single-principal test fixtures keep working;
    # set DYNAMISM_REQUIRE_AUTH=true in .env / production scripts to reject anonymous requests with 401.
    require_auth: bool = False
    rate_limit_enabled: bool = True
    rate_limit_requests: int = 120
    rate_limit_auth_requests: int = 20
    rate_limit_window_seconds: int = 60
    security_principals_json: str | None = None

    @field_validator("orchestrator_planner")
    @classmethod
    def _check_planner(cls, value: str) -> str:
        if value not in {"auto", "deterministic"}:
            raise ValueError("DYNAMISM_ORCHESTRATOR_PLANNER must be 'auto' or 'deterministic'")
        return value

    @field_validator(
        "orchestrator_max_parallel_tasks",
        "orchestrator_max_tasks",
        "orchestrator_task_timeout_seconds",
        "orchestrator_max_task_attempts",
        "orchestrator_approval_model_tasks",
    )
    @classmethod
    def _check_orchestration_limit(cls, value: int) -> int:
        if value < 1 or value > 900:
            raise ValueError("orchestration limits must be between 1 and 900")
        return value

    @field_validator("api_host")
    @classmethod
    def _check_host(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("DYNAMISM_API_HOST must not be empty")
        return value

    @field_validator("log_level")
    @classmethod
    def _check_level(cls, value: str) -> str:
        allowed = {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}
        upper = value.upper()
        if upper not in allowed:
            raise ValueError(f"DYNAMISM_LOG_LEVEL must be one of {sorted(allowed)}")
        return upper

    @model_validator(mode="after")
    def _refuse_public_bind(self) -> Settings:
        if self.api_host not in LOOPBACK_HOSTS and not self.allow_network_exposure:
            raise ValueError(
                "DYNAMISM_API_HOST is not a loopback address. "
                "Set DYNAMISM_ALLOW_NETWORK_EXPOSURE=true only if you accept the risk."
            )
        return self

    @property
    def database_path(self) -> Path:
        return self.data_dir / "dynamism.db"

    @property
    def effective_database_url(self) -> str:
        if self.database_url:
            return self.database_url
        return f"sqlite:///{(self.data_dir / 'dynamism.db').as_posix()}"

    @property
    def max_file_bytes(self) -> int:
        return self.max_upload_mb * 1024 * 1024

    @property
    def task_total_bytes(self) -> int:
        return self.task_total_mb * 1024 * 1024

    @property
    def max_archive_uncompressed_bytes(self) -> int:
        return self.max_archive_uncompressed_mb * 1024 * 1024

    @property
    def max_url_bytes(self) -> int:
        return self.max_url_mb * 1024 * 1024

    @property
    def blob_dir(self) -> Path:
        return self.data_dir / "blobs"

    @property
    def staging_dir(self) -> Path:
        return self.data_dir / "tmp"

    @property
    def logs_dir(self) -> Path:
        return self.data_dir / "logs"

    @property
    def backups_dir(self) -> Path:
        return self.data_dir / "backups"

    def ensure_directories(self) -> None:
        for path in (
            self.data_dir,
            self.blob_dir,
            self.staging_dir,
            self.logs_dir,
            self.backups_dir,
        ):
            path.mkdir(parents=True, exist_ok=True)


def load_settings() -> Settings:
    """Load and validate settings. Raises ``ValueError`` on an invalid environment."""
    settings = Settings()
    settings.ensure_directories()
    return settings

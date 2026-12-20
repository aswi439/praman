"""Phase 02 data model.

Only the structures required by this phase exist. Business logic for later phases
(ingestion, evidence, deliverables) gets tables when those phases start; the entities
below are the foundation they build on.

Identifiers are prefixed ULIDs stored as TEXT. Timestamps are UTC. Large binary data
is never stored here: blobs live in the content-addressed filesystem store and are
referenced by SHA-256.
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..db.base import Base, utcnow


class AppProfile(Base):
    """The single local profile. Multi-user accounts arrive in Phase 12 (Q-001)."""

    __tablename__ = "app_profile"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    display_name: Mapped[str] = mapped_column(String(120), nullable=False, default="Local user")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Project(Base):
    __tablename__ = "project"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    # Tenant boundary (Phase 10 remediation). A single local install uses one tenant.
    tenant_id: Mapped[str] = mapped_column(String(40), nullable=False, default="tnt_local", index=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="active")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    tasks: Mapped[list[Task]] = relationship(back_populates="project")

    __table_args__ = (Index("ix_project_status", "status"),)


class Task(Base):
    __tablename__ = "task"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    project_id: Mapped[str] = mapped_column(ForeignKey("project.id", ondelete="RESTRICT"), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    objective: Mapped[str] = mapped_column(Text, nullable=False, default="")
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="DRAFT")
    audience: Mapped[str] = mapped_column(String(120), nullable=False, default="")
    tone: Mapped[str] = mapped_column(String(60), nullable=False, default="professional")
    language: Mapped[str] = mapped_column(String(40), nullable=False, default="en")
    detail_level: Mapped[str] = mapped_column(String(40), nullable=False, default="standard")
    style: Mapped[str] = mapped_column(String(60), nullable=False, default="neutral")
    output_format: Mapped[str] = mapped_column(String(60), nullable=False, default="markdown")
    plan_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    project: Mapped[Project] = relationship(back_populates="tasks")
    inputs: Mapped[list[TaskInput]] = relationship(
        back_populates="task", cascade="all, delete-orphan", order_by="TaskInput.ordinal"
    )

    __table_args__ = (
        Index("ix_task_project", "project_id"),
        Index("ix_task_status", "status"),
        Index("ix_task_created", "created_at"),
    )


class TaskInput(Base):
    __tablename__ = "task_input"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    task_id: Mapped[str] = mapped_column(ForeignKey("task.id", ondelete="CASCADE"), nullable=False)
    kind: Mapped[str] = mapped_column(String(20), nullable=False)  # prompt | url | file
    text_role: Mapped[str] = mapped_column(String(20), nullable=False, default="instruction")
    ordinal: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    label: Mapped[str] = mapped_column(String(300), nullable=False, default="")
    text_content: Mapped[str | None] = mapped_column(Text, nullable=True)
    url: Mapped[str | None] = mapped_column(String(2048), nullable=True)
    filename: Mapped[str | None] = mapped_column(String(255), nullable=True)
    mime_type: Mapped[str | None] = mapped_column(String(160), nullable=True)
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    sha256: Mapped[str | None] = mapped_column(String(64), nullable=True)
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="REGISTERED")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    task: Mapped[Task] = relationship(back_populates="inputs")

    __table_args__ = (Index("ix_task_input_task", "task_id"),)


class IngestionSource(Base):
    """One traceable source inside a task.

    Files, URLs and manual text all use this record. The original bytes stay in the
    content-addressed blob store; this row keeps identity, provenance and status.
    Sources are processed independently, so one failure never erases another success.
    """

    __tablename__ = "ingestion_source"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    project_id: Mapped[str] = mapped_column(ForeignKey("project.id", ondelete="RESTRICT"), nullable=False)
    task_id: Mapped[str] = mapped_column(ForeignKey("task.id", ondelete="CASCADE"), nullable=False)
    task_input_id: Mapped[str | None] = mapped_column(
        ForeignKey("task_input.id", ondelete="CASCADE"), nullable=True, unique=True
    )
    parent_source_id: Mapped[str | None] = mapped_column(
        ForeignKey("ingestion_source.id", ondelete="SET NULL"), nullable=True
    )
    source_type: Mapped[str] = mapped_column(String(20), nullable=False)  # file | url | text
    source_name: Mapped[str] = mapped_column(String(300), nullable=False, default="")
    text_role: Mapped[str | None] = mapped_column(String(20), nullable=True)  # instruction | source
    original_filename: Mapped[str | None] = mapped_column(String(255), nullable=True)
    normalized_filename: Mapped[str | None] = mapped_column(String(255), nullable=True)
    submitted_url: Mapped[str | None] = mapped_column(String(2048), nullable=True)
    resolved_url: Mapped[str | None] = mapped_column(String(2048), nullable=True)
    canonical_url: Mapped[str | None] = mapped_column(String(2048), nullable=True)
    media_type: Mapped[str | None] = mapped_column(String(160), nullable=True)
    detected_format: Mapped[str | None] = mapped_column(String(40), nullable=True)
    content_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    file_size: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    storage_reference: Mapped[str | None] = mapped_column(String(300), nullable=True)
    submitted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    retrieved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    ingestion_status: Mapped[str] = mapped_column(String(30), nullable=False, default="PENDING")
    extraction_status: Mapped[str] = mapped_column(String(30), nullable=False, default="PENDING")
    security_status: Mapped[str] = mapped_column(String(30), nullable=False, default="PENDING")
    error_code: Mapped[str | None] = mapped_column(String(60), nullable=True)
    error_detail: Mapped[str | None] = mapped_column(Text, nullable=True)
    http_status: Mapped[int | None] = mapped_column(Integer, nullable=True)
    redirect_chain_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    metadata_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    schema_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    extracted: Mapped[list[ExtractedContent]] = relationship(
        back_populates="source", cascade="all, delete-orphan"
    )
    observations: Mapped[list[MultimodalObservation]] = relationship(
        back_populates="source", cascade="all, delete-orphan"
    )

    __table_args__ = (
        Index("ix_source_task", "task_id"),
        Index("ix_source_project", "project_id"),
        Index("ix_source_status", "ingestion_status"),
        Index("ix_source_hash", "content_hash"),
        Index("ix_source_parent", "parent_source_id"),
    )


class ExtractedContent(Base):
    """Normalised extraction output for one source. One row per source version."""

    __tablename__ = "extracted_content"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    source_id: Mapped[str] = mapped_column(
        ForeignKey("ingestion_source.id", ondelete="CASCADE"), nullable=False, unique=True
    )
    content_type: Mapped[str] = mapped_column(String(40), nullable=False, default="text")
    text_content: Mapped[str] = mapped_column(Text, nullable=False, default="")
    structural_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    extraction_method: Mapped[str] = mapped_column(String(80), nullable=False, default="")
    extraction_version: Mapped[str] = mapped_column(String(20), nullable=False, default="1.0")
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    char_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    word_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    warnings_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    source: Mapped[IngestionSource] = relationship(back_populates="extracted")
    segments: Mapped[list[ExtractedSegment]] = relationship(
        back_populates="content", cascade="all, delete-orphan", order_by="ExtractedSegment.ordinal"
    )


class ExtractedSegment(Base):
    """A traceable block of extracted text and its location in the original source."""

    __tablename__ = "extracted_segment"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    content_id: Mapped[str] = mapped_column(
        ForeignKey("extracted_content.id", ondelete="CASCADE"), nullable=False
    )
    ordinal: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    location_type: Mapped[str] = mapped_column(String(30), nullable=False, default="block")
    page_number: Mapped[int | None] = mapped_column(Integer, nullable=True)
    slide_number: Mapped[int | None] = mapped_column(Integer, nullable=True)
    sheet_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    row_number: Mapped[int | None] = mapped_column(Integer, nullable=True)
    cell_reference: Mapped[str | None] = mapped_column(String(80), nullable=True)
    section_path: Mapped[str | None] = mapped_column(String(500), nullable=True)
    timestamp_start_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    timestamp_end_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    text: Mapped[str] = mapped_column(Text, nullable=False, default="")
    meta_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")

    content: Mapped[ExtractedContent] = relationship(back_populates="segments")

    __table_args__ = (Index("ix_segment_content_ordinal", "content_id", "ordinal"),)


class MultimodalObservation(Base):
    """A traceable Phase 04 understanding output.

    This is not the Phase 05 Canonical Evidence State. It is an observation or an
    interpretation candidate. `evidence_class` always states how the value was
    obtained; confidence is kept only when a real source for it exists.
    """

    __tablename__ = "multimodal_observation"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    project_id: Mapped[str] = mapped_column(
        ForeignKey("project.id", ondelete="RESTRICT"), nullable=False
    )
    task_id: Mapped[str] = mapped_column(ForeignKey("task.id", ondelete="CASCADE"), nullable=False)
    source_id: Mapped[str] = mapped_column(
        ForeignKey("ingestion_source.id", ondelete="CASCADE"), nullable=False
    )
    job_id: Mapped[str | None] = mapped_column(String(40), nullable=True)
    schema_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    modality: Mapped[str] = mapped_column(String(20), nullable=False)
    observation_type: Mapped[str] = mapped_column(String(60), nullable=False)
    label: Mapped[str] = mapped_column(String(300), nullable=False, default="")
    text: Mapped[str] = mapped_column(Text, nullable=False, default="")
    structured_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    locator_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    related_sources_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    confidence_basis: Mapped[str] = mapped_column(String(40), nullable=False, default="not_applicable")
    uncertainty: Mapped[str | None] = mapped_column(Text, nullable=True)
    evidence_class: Mapped[str] = mapped_column(String(20), nullable=False, default="extracted")
    extraction_method: Mapped[str] = mapped_column(String(80), nullable=False, default="")
    adapter_id: Mapped[str] = mapped_column(String(60), nullable=False)
    adapter_version: Mapped[str] = mapped_column(String(20), nullable=False, default="1.0")
    model_id: Mapped[str | None] = mapped_column(String(120), nullable=True)
    model_version: Mapped[str | None] = mapped_column(String(60), nullable=True)
    validation_status: Mapped[str] = mapped_column(String(30), nullable=False, default="unvalidated")
    warnings_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    source: Mapped[IngestionSource] = relationship(back_populates="observations")

    __table_args__ = (
        Index("ix_observation_source", "source_id"),
        Index("ix_observation_task", "task_id"),
        Index("ix_observation_type", "observation_type"),
        Index("ix_observation_modality", "modality"),
    )


class Deliverable(Base):
    __tablename__ = "deliverable"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    task_id: Mapped[str] = mapped_column(ForeignKey("task.id", ondelete="CASCADE"), nullable=False)
    project_id: Mapped[str] = mapped_column(ForeignKey("project.id", ondelete="RESTRICT"), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    deliverable_type: Mapped[str] = mapped_column(String(80), nullable=False)
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="PLANNED")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    versions: Mapped[list[DeliverableVersion]] = relationship(
        back_populates="deliverable", cascade="all, delete-orphan", order_by="DeliverableVersion.version_number"
    )

    __table_args__ = (Index("ix_deliverable_task", "task_id"),)


class DeliverableVersion(Base):
    __tablename__ = "deliverable_version"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    deliverable_id: Mapped[str] = mapped_column(
        ForeignKey("deliverable.id", ondelete="CASCADE"), nullable=False
    )
    version_number: Mapped[int] = mapped_column(Integer, nullable=False)
    content_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="DRAFT")
    created_by: Mapped[str] = mapped_column(String(40), nullable=False, default="prf_local")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    parent_version_id: Mapped[str | None] = mapped_column(String(40), nullable=True)
    change_summary: Mapped[str] = mapped_column(Text, nullable=False, default="")
    superseded_by: Mapped[str | None] = mapped_column(String(40), nullable=True)

    deliverable: Mapped[Deliverable] = relationship(back_populates="versions")

    __table_args__ = (
        UniqueConstraint("deliverable_id", "version_number", name="uq_deliverable_version"),
    )


class AgentExecution(Base):
    """One Phase 07 agent invocation and its validated result.

    Version fields tie a result to the exact manifests and skills that produced it.
    Prompts and source text are never stored in event or audit rows. The execution
    record keeps the user instruction and the validated output for inspection.
    """

    __tablename__ = "agent_execution"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    agent_id: Mapped[str] = mapped_column(String(120), nullable=False)
    agent_version: Mapped[str] = mapped_column(String(20), nullable=False)
    family: Mapped[str] = mapped_column(String(30), nullable=False)
    project_id: Mapped[str] = mapped_column(ForeignKey("project.id", ondelete="RESTRICT"), nullable=False)
    task_id: Mapped[str] = mapped_column(ForeignKey("task.id", ondelete="CASCADE"), nullable=False)
    request_id: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    idempotency_key: Mapped[str | None] = mapped_column(String(80), nullable=True, unique=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="VALIDATING")
    input_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    output_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    output_sha256: Mapped[str | None] = mapped_column(String(64), nullable=True)
    skills_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    tool_calls_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    model_calls_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    validation_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    warnings_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    context_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    error_code: Mapped[str | None] = mapped_column(String(60), nullable=True)
    error_detail: Mapped[str | None] = mapped_column(Text, nullable=True)
    duration_ms: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    context_ms: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    tool_ms: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    skill_ms: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    model_ms: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    __table_args__ = (
        Index("ix_agent_execution_project_created", "project_id", "created_at"),
        Index("ix_agent_execution_task_created", "task_id", "created_at"),
        Index("ix_agent_execution_agent_created", "agent_id", "created_at"),
        Index("ix_agent_execution_status", "status"),
    )


class Skill(Base):
    __tablename__ = "skill"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False, unique=True)
    version: Mapped[str] = mapped_column(String(20), nullable=False, default="0.1.0")
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="declared")
    manifest_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Agent(Base):
    __tablename__ = "agent"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False, unique=True)
    version: Mapped[str] = mapped_column(String(20), nullable=False, default="0.1.0")
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="declared")
    manifest_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class ModelRegistryEntry(Base):
    __tablename__ = "model_registry_entry"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False, unique=True)
    provider: Mapped[str] = mapped_column(String(60), nullable=False, default="ollama")
    runtime: Mapped[str] = mapped_column(String(60), nullable=False, default="ollama")
    capabilities_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    context_window: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    vram_mb_estimate: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="unavailable")
    last_probe_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class AppConfig(Base):
    __tablename__ = "app_config"

    key: Mapped[str] = mapped_column(String(120), primary_key=True)
    value_json: Mapped[str] = mapped_column(Text, nullable=False, default="null")
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class AuditEvent(Base):
    __tablename__ = "audit_event"

    # seq is the physical primary key so SQLite can autoincrement it; the public
    # identifier is the prefixed ULID in `id`, which is unique.
    seq: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    id: Mapped[str] = mapped_column(String(40), nullable=False, unique=True)
    actor: Mapped[str] = mapped_column(String(60), nullable=False, default="prf_local")
    action: Mapped[str] = mapped_column(String(80), nullable=False)
    resource_type: Mapped[str] = mapped_column(String(60), nullable=False)
    resource_id: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    payload_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    prev_hash: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    hash: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    __table_args__ = (Index("ix_audit_created", "created_at"),)


class Job(Base):
    __tablename__ = "job"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    type: Mapped[str] = mapped_column(String(80), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="QUEUED")
    task_id: Mapped[str | None] = mapped_column(
        ForeignKey("task.id", ondelete="CASCADE"), nullable=True
    )
    source_id: Mapped[str | None] = mapped_column(
        ForeignKey("ingestion_source.id", ondelete="SET NULL"), nullable=True
    )
    priority: Mapped[int] = mapped_column(Integer, nullable=False, default=100)
    payload_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    result_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    progress: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    max_attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=2)
    available_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    lease_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    worker_id: Mapped[str | None] = mapped_column(String(80), nullable=True)
    error_code: Mapped[str | None] = mapped_column(String(60), nullable=True)
    error_detail: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    __table_args__ = (
        Index("ix_job_status_available", "status", "available_at"),
        Index("ix_job_task", "task_id"),
        Index("ix_job_source", "source_id"),
    )


class EventRecord(Base):
    """Durable event log. SSE replays from here, so a page refresh loses nothing."""

    __tablename__ = "event_record"

    seq: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    event_id: Mapped[str] = mapped_column(String(60), nullable=False, unique=True)
    type: Mapped[str] = mapped_column(String(80), nullable=False)
    task_id: Mapped[str | None] = mapped_column(String(40), nullable=True)
    conversation_id: Mapped[str | None] = mapped_column(String(40), nullable=True)
    payload_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    __table_args__ = (
        Index("ix_event_task_seq", "task_id", "seq"),
        Index("ix_event_conversation_seq", "conversation_id", "seq"),
    )


class ReviewSession(Base):
    __tablename__ = "review_session"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    deliverable_version_id: Mapped[str] = mapped_column(
        ForeignKey("deliverable_version.id", ondelete="CASCADE"), nullable=False
    )
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="OPEN")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class ApprovalRecord(Base):
    __tablename__ = "approval_record"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    review_session_id: Mapped[str] = mapped_column(
        ForeignKey("review_session.id", ondelete="CASCADE"), nullable=False
    )
    decision: Mapped[str] = mapped_column(String(20), nullable=False)  # approved | rejected
    actor: Mapped[str] = mapped_column(String(60), nullable=False, default="prf_local")
    version_hash: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    note: Mapped[str] = mapped_column(Text, nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    content_hash_at_approval: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    approver_role: Mapped[str] = mapped_column(String(40), nullable=False, default="")
    approver_clearance: Mapped[str] = mapped_column(String(40), nullable=False, default="")
    reason: Mapped[str] = mapped_column(Text, nullable=False, default="")
    gates_snapshot_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    policy_version: Mapped[str] = mapped_column(String(40), nullable=False, default="")
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    revoked_reason: Mapped[str] = mapped_column(Text, nullable=False, default="")


class ExportJob(Base):
    __tablename__ = "export_job"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="QUEUED")
    formats_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    project_id: Mapped[str | None] = mapped_column(
        ForeignKey("project.id", ondelete="RESTRICT"), nullable=True
    )
    requested_by: Mapped[str] = mapped_column(String(60), nullable=False, default="prf_local")
    version_ids_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    artifact_ids_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    manifest_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    error_code: Mapped[str | None] = mapped_column(String(60), nullable=True)
    error_detail: Mapped[str | None] = mapped_column(Text, nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class Conversation(Base):
    __tablename__ = "conversation"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False, default="New conversation")
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="active")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    messages: Mapped[list[Message]] = relationship(
        back_populates="conversation", cascade="all, delete-orphan", order_by="Message.seq"
    )


class Message(Base):
    __tablename__ = "message"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    conversation_id: Mapped[str] = mapped_column(
        ForeignKey("conversation.id", ondelete="CASCADE"), nullable=False
    )
    seq: Mapped[int] = mapped_column(Integer, nullable=False)
    role: Mapped[str] = mapped_column(String(20), nullable=False)  # user | assistant | system
    content: Mapped[str] = mapped_column(Text, nullable=False, default="")
    provider: Mapped[str] = mapped_column(String(40), nullable=False, default="mock")
    is_mock: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    conversation: Mapped[Conversation] = relationship(back_populates="messages")

    __table_args__ = (
        UniqueConstraint("conversation_id", "seq", name="uq_message_seq"),
        Index("ix_message_conversation", "conversation_id"),
    )


class StageMetric(Base):
    __tablename__ = "stage_metric"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    stage: Mapped[str] = mapped_column(String(80), nullable=False)
    task_id: Mapped[str | None] = mapped_column(String(40), nullable=True)
    job_id: Mapped[str | None] = mapped_column(String(40), nullable=True)
    duration_ms: Mapped[float] = mapped_column(Float, nullable=False)
    success: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    meta_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    __table_args__ = (Index("ix_stage_metric_stage_created", "stage", "created_at"),)


class RequestMetric(Base):
    __tablename__ = "request_metric"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    method: Mapped[str] = mapped_column(String(10), nullable=False)
    path: Mapped[str] = mapped_column(String(300), nullable=False)
    status_code: Mapped[int] = mapped_column(Integer, nullable=False)
    duration_ms: Mapped[float] = mapped_column(Float, nullable=False)
    request_id: Mapped[str] = mapped_column(String(60), nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    __table_args__ = (Index("ix_request_metric_created", "created_at"),)


class IdempotencyKey(Base):
    __tablename__ = "idempotency_key"

    key: Mapped[str] = mapped_column(String(80), primary_key=True)
    scope: Mapped[str] = mapped_column(String(80), nullable=False)
    resource_id: Mapped[str] = mapped_column(String(40), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


# Phase 05 tables are declared in a separate module to keep this file readable. The
# import registers them with ``Base.metadata`` for ``create_all`` and Alembic tests.
from .ces_models import (  # noqa: E402,F401
    CesContradiction,
    CesEntity,
    CesEntityAttribute,
    CesEvent,
    CesQuantity,
    CesRelationship,
    CesRevision,
    CesSnapshot,
    CesTemporal,
    Claim,
    ClaimEvidence,
    EvidenceRecord,
)

# Phase 08 orchestration tables are also separate. Importing registers them on Base.
from .workflow_models import (  # noqa: E402,F401
    Workflow,
    WorkflowCheckpoint,
    WorkflowPlan,
    WorkflowTask,
)

# Phase 09 transformation and artefact tables. Importing registers them on Base.
from .deliverable_models import (  # noqa: E402,F401
    Artifact,
    TransformationOutput,
    TransformationRequest,
)

# Phase 11 review comment and download event tables.
from .review_models import (  # noqa: E402,F401
    DownloadEvent,
    ReviewComment,
)

# Phase 12 RBAC accounts, sessions, and supervisor review requests.
from .auth_models import (  # noqa: E402,F401
    AuthSession,
    SupervisorReviewRequest,
    UserAccount,
)

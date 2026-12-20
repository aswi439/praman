export type TaskStatus =
  | "DRAFT"
  | "QUEUED"
  | "RUNNING"
  | "PLANNED"
  | "PARTIAL"
  | "FAILED"
  | "CANCELLED";

export interface Project {
  id: string;
  name: string;
  description: string;
  status: string;
  created_at: string | null;
  updated_at: string | null;
}

export interface TaskInput {
  id: string;
  kind: "prompt" | "url" | "file";
  ordinal: number;
  label: string;
  text: string | null;
  text_role?: "instruction" | "source";
  url: string | null;
  filename: string | null;
  mime_type: string | null;
  size_bytes: number;
  sha256: string | null;
  status: string;
}

export interface PlanStage {
  stage: string;
  label: string;
  phase: string;
  status: "planned";
  available: boolean;
}

export interface JobSummary {
  id: string;
  type: string;
  status: string;
  progress: number;
  attempts: number;
  max_attempts: number;
  error_code: string | null;
  error_detail: string | null;
  created_at: string | null;
  started_at: string | null;
  finished_at: string | null;
}

export interface Task {
  id: string;
  project_id: string;
  title: string;
  objective: string;
  status: TaskStatus;
  audience: string;
  tone: string;
  language: string;
  detail_level: string;
  style: string;
  output_format: string;
  plan: PlanStage[];
  version: number;
  inputs: TaskInput[];
  latest_job: JobSummary | null;
  created_at: string | null;
  updated_at: string | null;
  started_at: string | null;
  completed_at: string | null;
}

export interface StoredFile {
  sha256: string;
  size_bytes: number;
  mime_type: string;
  filename: string;
  relative_path: string;
  format_id?: string;
  format_label?: string;
  category?: string;
  support?: string;
  warnings?: string[];
  status: string;
  note: string;
}

export type SourceStatus =
  | "PENDING"
  | "VALIDATING"
  | "SECURITY_CHECKING"
  | "QUEUED"
  | "EXTRACTING"
  | "NORMALIZING"
  | "COMPLETED"
  | "COMPLETED_WITH_WARNINGS"
  | "FAILED"
  | "CANCELLED"
  | "SKIPPED";

export interface SourceExtraction {
  content_id: string;
  content_type: string;
  char_count: number;
  word_count: number;
  extraction_method: string;
  extraction_version: string;
  content_hash: string;
  warnings: string[];
}

export interface IngestionSource {
  id: string;
  project_id: string;
  task_id: string;
  task_input_id: string | null;
  parent_source_id: string | null;
  source_type: "file" | "url" | "text";
  source_name: string;
  text_role: "instruction" | "source" | null;
  original_filename: string | null;
  normalized_filename: string | null;
  submitted_url: string | null;
  resolved_url: string | null;
  canonical_url: string | null;
  media_type: string | null;
  detected_format: string | null;
  content_hash: string | null;
  file_size: number;
  storage_reference: string | null;
  submitted_at: string | null;
  retrieved_at: string | null;
  ingestion_status: SourceStatus;
  extraction_status: string;
  security_status: string;
  error_code: string | null;
  error_detail: string | null;
  http_status: number | null;
  redirects: { url: string; status: number; location: string }[];
  schema_version: number;
  metadata: Record<string, unknown>;
  extraction: SourceExtraction | null;
  latest_job: JobSummary | null;
}

export interface IngestionSummary {
  task_id: string;
  task_status: string;
  sources: { total: number; completed: number; failed: number; cancelled: number; pending: number };
  content_chars: number;
  formats: string[];
  ready_for_phase_04: boolean;
}

export interface SourceSegment {
  id: string;
  ordinal: number;
  location_type: string;
  page_number: number | null;
  slide_number: number | null;
  sheet_name: string | null;
  row_number: number | null;
  cell_reference: string | null;
  section_path: string | null;
  timestamp_start_ms: number | null;
  timestamp_end_ms: number | null;
  text: string;
  meta: Record<string, unknown>;
}

export interface SourceContent {
  id: string;
  source_id: string;
  content_type: string;
  text: string | null;
  char_count: number;
  word_count: number;
  content_hash: string;
  extraction_method: string;
  extraction_version: string;
  structural: Record<string, unknown>;
  warnings: string[];
  created_at: string | null;
  segments: SourceSegment[];
  segment_total: number;
}

export type EvidenceClass = "extracted" | "deterministic" | "heuristic" | "estimated" | "model" | "unavailable";

export interface UnderstandingObservation {
  id: string;
  schema_version: number;
  project_id: string;
  task_id: string;
  source_id: string;
  job_id: string | null;
  modality: string;
  observation_type: string;
  label: string;
  text: string;
  structured: Record<string, unknown>;
  locator: Record<string, unknown>;
  related_sources: string[];
  confidence: number | null;
  confidence_basis: string;
  uncertainty: string | null;
  evidence_class: EvidenceClass;
  extraction_method: string;
  adapter_id: string;
  adapter_version: string;
  model_id: string | null;
  model_version: string | null;
  validation_status: string;
  warnings: string[];
  created_at: string | null;
}

export interface CapabilityState {
  available: boolean;
  engine?: string | null;
  version?: string | null;
  runtime?: string | null;
  model?: string | null;
  device?: string | null;
  reason: string | null;
}

export interface AdapterReport {
  items: {
    id: string;
    version: string;
    modalities: string[];
    formats: string[];
    capabilities: string[];
    requires: string[];
    models: string[];
    limits: string;
    available: boolean;
    unavailable_reason: string | null;
    transcription_available?: boolean;
    transcription_reason?: string;
  }[];
  capabilities: {
    ocr: CapabilityState;
    video: CapabilityState;
    speech: CapabilityState;
    diarization: CapabilityState;
    visual_semantics: CapabilityState;
    tools: Record<string, string | boolean | null>;
    limits_note: string;
  };
  schema_version: number;
  note: string;
}

export interface SourceObservations {
  source_id: string;
  ingestion_status: string;
  items: UnderstandingObservation[];
  count: number;
  counts: { total: number; by_type: Record<string, number> };
  adapter_id: string;
  latest_job: JobSummary | null;
  adapters: AdapterReport;
}

export interface TaskUnderstanding {
  task_id: string;
  observation_count: number;
  sources_total: number;
  sources_with_observations: number;
  by_modality: Record<string, number>;
  by_evidence_class: Record<string, number>;
  by_type: Record<string, number>;
  unavailable_count: number;
  candidate_count: number;
  jobs: {
    total: number;
    queued: number;
    running: number;
    succeeded: number;
    failed: number;
    latest: { id: string; status: string; progress: number; error_code: string | null; error_detail: string | null } | null;
  };
  adapters: AdapterReport;
  note: string;
}

export interface UploadLimits {
  max_file_mb: number;
  task_total_mb: number;
  max_files_per_task: number;
  max_urls_per_task: number;
  max_text_chars: number;
  max_url_mb: number;
  allowed_extensions: string[];
}

export interface UrlCheck {
  ok: boolean;
  code?: string;
  detail?: string;
  submitted_url: string;
  normalized_url?: string;
  host?: string;
  resolved_ips?: string[];
  note?: string;
}

export interface ComponentHealth {
  status: "ok" | "degraded" | "unavailable";
  detail: string;
  [key: string]: unknown;
}

export interface Health {
  status: "ok" | "degraded" | "unavailable";
  application: "available" | "unavailable";
  version: string;
  phase: string;
  components: {
    database: ComponentHealth;
    storage: ComponentHealth;
    worker: ComponentHealth;
    models: ComponentHealth;
  };
  note: string;
}

export interface Feature {
  id: string;
  label: string;
  phase: string;
  status: string;
  description: string;
}

export interface Capabilities {
  build: { phase: string; version: string };
  runtime: {
    database: string;
    worker: string;
    model_gateway: string;
    inference: string;
  };
  features: Feature[];
}

export interface RouteEntry {
  id: string;
  path: string;
  label: string;
  phase: string;
  status: string;
  description: string;
}

export interface ActionEntry {
  id: string;
  label: string;
  effect_class: string;
  requires_confirmation: boolean;
  phase: string;
  status: string;
  description: string;
}

export interface Registries {
  routes: RouteEntry[];
  actions: ActionEntry[];
  features: Feature[];
}

export interface Message {
  id: string;
  conversation_id?: string;
  seq: number;
  role: "user" | "assistant" | "system";
  content: string;
  provider: string;
  is_mock: boolean;
  created_at: string | null;
}

export interface Conversation {
  id: string;
  title: string;
  status: string;
  message_count: number;
  created_at: string | null;
  updated_at: string | null;
  messages?: Message[];
}

export interface SendMessageResult {
  user: Message;
  assistant: Message;
  provider: string;
  is_mock: boolean;
  notice: string;
}

export type ModelState =
  | "DISCOVERED"
  | "REGISTERED"
  | "AVAILABLE"
  | "LOADING"
  | "READY"
  | "BUSY"
  | "DEGRADED"
  | "UNAVAILABLE"
  | "DISABLED"
  | "FAILED";

export interface ModelEntry {
  id: string;
  name: string;
  runtime: string;
  runtime_ref: string;
  family: string | null;
  capabilities: string[];
  modalities: { in?: string[]; out?: string[] };
  context_window: number;
  max_output_default: number;
  quantization: string | null;
  licence: string;
  licence_review: "done" | "pending" | "rejected";
  resources: { vram_gb_est?: number; ram_gb_est?: number; disk_gb?: number; cpu_ok?: boolean };
  enabled: boolean;
  state: ModelState;
  active_requests: number;
  runtime_health: string;
  notes: string;
  source: string | null;
}

export interface RouterQueue {
  max_concurrent: number;
  active: number;
  waiting: number;
  queue_depth: number;
  peak_queue: number;
  completed: number;
}

export interface RouterResources {
  cpu_count: number;
  cpu_physical: number;
  cpu_percent: number;
  ram_total_mb: number;
  ram_available_mb: number;
  gpu: { name: string; total_mb: number; used_mb: number; free_mb: number; driver: string | null } | null;
  disk_free_gb: number | null;
}

export interface ModelsResponse {
  registered_count?: number;
  gateway: {
    status: string;
    detail: string;
    runtimes?: Record<string, { status: string; detail: string; installed?: string[] }>;
    registered_models?: number;
    uptime_seconds?: number;
  };
  models: ModelEntry[];
  resources: RouterResources | null;
  queue: RouterQueue | null;
  available: boolean;
  note: string;
}

export interface RouterMetrics {
  sample_size: number;
  models: {
    model_id: string;
    requests: number;
    failures: number;
    success_rate: number;
    p50_ms: number | null;
    p95_ms: number | null;
    completion_tokens: number;
  }[];
  scheduler: RouterQueue;
  resources?: RouterResources;
  note: string;
}

export interface RouterRequestEntry {
  request_id: string;
  capability: string;
  model_id: string | null;
  runtime: string | null;
  status: string;
  error_code: string | null;
  prompt_sha256: string;
  prompt_chars: number;
  completion_tokens: number | null;
  total_ms: number;
  fallback_used: boolean;
  is_mock: boolean;
  priority: string;
  created_at: number;
}

export interface MetricsSummary {
  requests: {
    window_hours: number;
    request_count: number;
    p50_ms: number | null;
    p95_ms: number | null;
    max_ms: number | null;
    server_error_rate: number;
    client_error_rate: number;
  };
  stages: Record<
    string,
    { count: number; p50_ms: number | null; p95_ms: number | null; max_ms: number; error_rate: number }
  >;
  window_hours: number;
  note: string;
}

export interface HardwareProfile {
  profile: {
    os_name: string;
    os_version: string;
    architecture: string;
    python_version: string;
    cpu_model: string;
    cpu_cores_physical: number | null;
    cpu_cores_logical: number | null;
    ram_total_gb: number | null;
    gpu_models: string[];
    gpu_vram_gb: (number | null)[];
    disk_free_gb: number | null;
    disk_total_gb: number | null;
  };
  note: string;
}

export interface ConversionRecord {
  id: string;
  conversion_id: string;
  project_id: string;
  task_id: string | null;
  source_id: string | null;
  source_name: string;
  source_format: string;
  target_format: string;
  title: string;
  status: string;
  filename: string;
  mime_type: string;
  size_bytes: number;
  sha256: string | null;
  renderer_id: string;
  validation: { valid?: boolean; method?: string; [key: string]: unknown };
  warnings: string[];
  metadata: { source_chars?: number; sections?: number; uses_model?: boolean };
  created_at: string | null;
  download_url: string | null;
  note: string;
}

export type AccountRole = "admin" | "author" | "reviewer" | "supervisor";

export interface OrgStyleGuide {
  id: string;
  name: string;
  description: string;
  tone: string;
  detail_level: string;
  style: string;
  summary_layout: string;
  citation_style: string;
  instructions: string;
  is_builtin: boolean;
  is_default: boolean;
  created_by: string;
  created_at: string | null;
  updated_at: string | null;
}

export interface AuthUser {
  id: string;
  role: AccountRole;
  name: string;
  emp_id: string;
  user_id: string;
  status: string;
  created_by: string;
  created_at: string | null;
  updated_at: string | null;
  last_login_at: string | null;
  review_counts?: {
    total: number;
    pending: number;
    approved: number;
    rejected: number;
  };
}

export interface SupervisorReviewRequest {
  id: string;
  project_id: string;
  project_name: string;
  task_id: string;
  transformation_id: string;
  transformation_status: string | null;
  version_id: string | null;
  artifact_id: string | null;
  deliverable_name: string;
  output_format: string;
  supervisor_account_id: string;
  supervisor_name: string;
  supervisor_emp_id: string;
  supervisor_user_id: string;
  status: "PENDING" | "APPROVED" | "REJECTED";
  security_outcome: string;
  security_reasons: string[];
  request_note: string;
  decision_note: string;
  decided_by: string | null;
  decided_at: string | null;
  created_at: string | null;
  updated_at: string | null;
}

export interface SupervisorReviewDetail {
  request: SupervisorReviewRequest;
  project: { id: string; name: string; description: string } | null;
  task: {
    id: string;
    title: string;
    objective: string;
    status: string;
    audience: string;
    tone: string;
    style: string;
    created_at: string | null;
  } | null;
  transformation: Record<string, unknown> | null;
  sources: {
    id: string;
    source_type: string;
    source_name: string;
    original_filename: string | null;
    submitted_url: string | null;
    status: string;
    word_count: number;
    char_count: number;
    created_at: string | null;
  }[];
  artifacts: Record<string, unknown>[];
  versions: {
    version_id: string;
    version_number: number;
    deliverable_id: string;
    deliverable_title: string;
    status: string;
    content_hash: string;
    content: Record<string, unknown>;
  }[];
}

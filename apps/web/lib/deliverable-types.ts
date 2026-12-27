export interface DeliverableSection {
  id: string;
  title: string;
  required?: boolean;
  visual?: boolean;
  tabular?: boolean;
}

export interface DeliverableEntry {
  id: string;
  name: string;
  family: string;
  family_label: string;
  category: string;
  version: string;
  status: string;
  purpose: string;
  description: string;
  audiences: string[];
  default_classification: string;
  sections: DeliverableSection[];
  required_sections: string[];
  supported_formats: string[];
  default_format: string;
  renderers: Record<string, string>;
  renderer_status: Record<string, string>;
  workflow: Record<string, unknown>;
  content_schema: Record<string, unknown>;
  capability_state: string;
  selectable: boolean;
  operational: boolean;
  blocked_reason: string;
  warnings: string[];
  content_schema_document?: Record<string, unknown>;
}

export interface DeliverableListResponse {
  items: DeliverableEntry[];
  count: number;
  total: number;
  counts: {
    total: number;
    active: number;
    production_ready: number;
    defined: number;
    blocked: number;
    by_family: Record<string, number>;
    by_capability_state: Record<string, number>;
  };
  families: { id: string; label: string }[];
  load_errors: string[];
  note: string;
}

export interface DeliverableTemplate {
  id: string;
  version: string;
  description: string;
  preferred_format: string;
  include_citations: boolean;
  include_notes: boolean;
}

export interface DeliverableMeta {
  options: {
    audiences: string[];
    tones: string[];
    languages: { code: string; label: string }[];
    summary_languages?: { code: string; label: string }[];
    detail_levels: string[];
    objectives: string[];
    styles: string[];
    formats: string[];
    audio_styles?: { value: string; label: string }[];
    audio_lengths?: { value: string; label: string }[];
    audio_voices?: { value: string; label: string }[];
    audio_languages?: { value: string; label: string }[];
    video_formats?: { value: string; label: string; description?: string }[];
    video_styles?: { value: string; label: string }[];
    video_animations?: { value: string; label: string }[];
    video_lengths?: { value: string; label: string }[];
    video_focus_options?: { value: string; label: string }[];
    video_voices?: { value: string; label: string }[];
    video_languages?: { value: string; label: string }[];
    video_availability?: Record<string, string>;
  };
  templates: DeliverableTemplate[];
  renderers: { id: string; format: string; status: string; version?: string; note?: string }[];
  counts: DeliverableListResponse["counts"];
}

export interface ArtifactEntry {
  id: string;
  artifact_id: string;
  project_id: string;
  task_id: string;
  transformation_id: string;
  output_id: string;
  deliverable_id: string;
  deliverable_version: string;
  format: string;
  filename: string;
  mime_type: string;
  content_sha256: string;
  size_bytes: number;
  renderer_id: string;
  renderer_version: string;
  template_id: string;
  version: number;
  content_version_id?: string | null;
  status: string;
  is_mock: boolean;
  security_status: string;
  security: {
    outcome?: string;
    release_blocked?: boolean;
    classification?: string;
    audience?: string;
    blocking_reasons?: string[];
    review_reasons?: string[];
    [key: string]: unknown;
  };
  validation: { valid?: boolean; errors?: unknown[]; [key: string]: unknown };
  supervisor_assessment?: {
    needs_admin_review: boolean;
    admin_approved: boolean;
    supervisor_can_download: boolean;
    security_outcome: string;
    reasons: string[];
  };
  created_at: string;
  download_url?: string;
  preview_url?: string;
}

export interface TransformationOutput {
  id: string;
  ordinal: number;
  deliverable_id: string;
  deliverable_name: string;
  deliverable_version: string;
  requested_formats: string[];
  status: string;
  execution_id: string | null;
  content_version_id: string | null;
  content_sha256: string | null;
  validation: { valid?: boolean; checks?: Record<string, string>; renderer_failures?: { format: string; code: string; detail: string }[]; [key: string]: unknown };
  warnings: string[];
  error_code: string | null;
  error_detail: string | null;
  artifacts: ArtifactEntry[];
  created_at: string;
  finished_at: string | null;
}

export interface TransformationRequest {
  id: string;
  project_id: string;
  task_id: string;
  conversation_id: string | null;
  workflow_id: string | null;
  workflow_status: string | null;
  request_text: string;
  config: Record<string, string>;
  deliverable_ids: string[];
  formats: Record<string, string[]>;
  status: string;
  timeline: { status: string; at: string; detail?: string }[];
  timings: Record<string, number | null>;
  warnings: string[];
  source_refs: { source_ids?: string[]; source_count?: number; observation_count?: number; evidence_count?: number };
  error_code: string | null;
  error_detail: string | null;
  output_count: number;
  artifact_count: number;
  created_by?: {
    id: string;
    name: string;
    role: string;
    emp_id?: string | null;
    user_id?: string | null;
  } | null;
  supervisor_review?: {
    id: string;
    status: "PENDING" | "APPROVED" | "REJECTED";
    decision_note: string;
    decided_by: string | null;
    decided_at: string | null;
    security_reasons: string[];
  } | null;
  created_at: string;
  started_at: string | null;
  finished_at: string | null;
  outputs?: TransformationOutput[];
  note?: string;
}

export interface ArtifactPreview {
  artifact_id: string;
  format: string;
  preview_available: boolean;
  preview_text: string;
  note?: string;
  error?: string;
}

export const TERMINAL_TRANSFORMATION_STATUS = [
  "GENERATED",
  "GENERATED_WITH_WARNINGS",
  "PARTIALLY_GENERATED",
  "FAILED",
  "BLOCKED",
  "CANCELLED",
];

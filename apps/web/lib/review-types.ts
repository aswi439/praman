import type { ArtifactEntry } from "./deliverable-types";

export interface ReviewQueueItem {
  version_id: string;
  deliverable_record_id: string;
  deliverable_id: string;
  title: string;
  project_id: string;
  task_id: string;
  version_number: number;
  status: string;
  raw_status: string;
  created_at: string;
  created_by: string;
  change_summary: string;
  content_hash: string;
  approved: boolean;
  approval_id: string | null;
}

export interface ReviewQueueResponse {
  items: ReviewQueueItem[];
  count: number;
  note?: string;
}

export interface ReviewVersionSummary {
  id: string;
  version_id: string;
  version_number: number;
  status: string;
  raw_status: string;
  created_by: string;
  created_at: string;
  parent_version_id: string | null;
  superseded_by: string | null;
  change_summary: string;
  content_hash: string;
  sha256: string;
  is_latest: boolean;
  approval_id: string | null;
  approved: boolean;
}

export interface SecurityCheck {
  name: string;
  status: string;
  mandatory: boolean;
  detail?: string;
}

export interface SecurityArtifactGate {
  artifact_id: string;
  format: string;
  filename: string;
  security_status: string;
  outcome: string;
  release_blocked: boolean;
  release_reason: string | null;
  classification: string;
  audience: string | null;
  inspection_status: string;
  verification_status: string;
  disclosure_action: string | null;
  blocking_reasons: string[];
  review_reasons: string[];
  checks: SecurityCheck[];
  gate_id: string | null;
  policy_version: string | null;
  content_sha256: string;
}

export interface SecurityFindingRow {
  id: string;
  resource_id: string;
  category: string;
  severity: string;
  location: string;
  classification: string;
  action: string;
  status: string;
  masked_value: string;
}

export interface ReviewSecurity {
  classification: string;
  audience: string;
  gate_outcome: string;
  release_blocked: boolean;
  blocking_reasons: string[];
  review_reasons: string[];
  disclosure_action: string;
  policy_version: string;
  gate_ids: string[];
  checks: SecurityCheck[];
  artifacts: SecurityArtifactGate[];
  findings: SecurityFindingRow[];
  verification: Record<string, unknown>;
  finding_ids: string[];
  note?: string;
}

export interface ReviewEvidenceItem {
  id: string;
  withheld: boolean;
  missing?: boolean;
  reason?: string;
  source_id?: string;
  modality?: string;
  evidence_kind?: string;
  evidence_class?: string;
  text?: string;
  classification?: string;
  lifecycle_status?: string;
  uncertainty?: string | null;
  location?: Record<string, string | number | null>;
}

export interface ReviewClaim {
  id: string;
  text: string;
  claim_kind: string;
  origin: string;
  verification_status: string;
  human_review_status: string;
  classification: string;
}

export interface ReviewContradiction {
  id: string;
  status: string;
  resolution: string;
  resolution_rationale: string;
  left_claim_id: string | null;
  right_claim_id: string | null;
  left_value: string;
  right_value: string;
}

export interface ReviewEvidence {
  cited_evidence_ids: string[];
  items: ReviewEvidenceItem[];
  claims: ReviewClaim[];
  contradictions: ReviewContradiction[];
}

export interface ReviewComment {
  id: string;
  version_id: string;
  section_id: string;
  body: string;
  author: string;
  author_role: string;
  resolved: boolean;
  resolved_at: string | null;
  created_at: string;
}

export interface ReviewApproval {
  id: string;
  decision: string;
  actor: string;
  approver_role: string;
  approver_clearance: string;
  version_hash: string;
  content_hash_at_approval: string;
  reason: string;
  policy_version: string;
  gates_snapshot: Record<string, unknown>[];
  revoked_at: string | null;
  revoked_reason: string;
  created_at: string;
}

export interface ClaimFlagOverride {
  id: string;
  version_id: string;
  claim_key: string;
  original_status: string;
  resolution: "false_flag" | "confirmed_issue";
  note: string;
  reviewer_account_id: string;
  reviewer_name: string;
  reviewer_role: string;
  created_at: string | null;
  updated_at: string | null;
}

export interface ReviewEligibility {
  can_approve: boolean;
  blocking_reasons: string[];
  review_reasons: string[];
  classification: string;
  is_latest: boolean;
}

export interface ReviewExportEligibility {
  can_export: boolean;
  blocking_reasons: string[];
}

export interface ReviewArtifact extends ArtifactEntry {
  content_version_id?: string | null;
  gate?: SecurityArtifactGate | null;
}

export interface ReviewWorkspaceResponse {
  version: {
    id: string;
    version_id: string;
    version_number: number;
    status: string;
    raw_status: string;
    deliverable_record_id: string;
    deliverable_id: string;
    title: string;
    project_id: string;
    task_id: string;
    content: Record<string, unknown> & {
      title?: string;
      subtitle?: string;
      sections?: ReviewContentSection[];
      citations?: Record<string, unknown>[];
      gaps?: Record<string, unknown>[];
      metadata?: Record<string, unknown>;
    };
    metadata: Record<string, unknown>;
    citations: Record<string, unknown>[];
    gaps: Record<string, unknown>[];
    sha256: string;
    content_hash: string;
    created_by: string;
    created_at: string;
    parent_version_id: string | null;
    change_summary: string;
    is_latest: boolean;
    is_approved_for_this_hash: boolean;
  };
  deliverable: {
    id: string;
    title: string;
    deliverable_type: string;
    status: string;
    project_id: string;
    task_id: string;
  };
  project: { id: string; name: string } | null;
  task: { id: string; title: string; status: string } | null;
  transformation: {
    id: string;
    status: string;
    config: Record<string, string>;
    request_text: string;
    timeline: { status: string; at: string; detail?: string }[];
  } | null;
  output: {
    id: string;
    deliverable_id: string;
    deliverable_name: string;
    requested_formats: string[];
    status: string;
    content_version_id: string | null;
    validation: Record<string, unknown>;
    warnings: string[];
  } | null;
  artifacts: ReviewArtifact[];
  versions: ReviewVersionSummary[];
  evidence: ReviewEvidence;
  verification: Record<string, unknown>;
  claim_flag_overrides?: ClaimFlagOverride[];
  security: ReviewSecurity;
  comments: ReviewComment[];
  approvals: ReviewApproval[];
  current_approval: {
    id: string;
    actor: string;
    approver_role: string;
    approver_clearance: string;
    content_hash_at_approval: string;
    created_at: string;
    reason: string;
  } | null;
  eligibility: ReviewEligibility;
  export_eligibility: ReviewExportEligibility;
  permissions: {
    approve: boolean;
    reject: boolean;
    edit: boolean;
    comment: boolean;
    review_claims?: boolean;
    regenerate: boolean;
    revalidate: boolean;
    export: boolean;
  };
  lifecycle: string[];
  note?: string;
}

export interface ReviewContentBlock {
  type?: string;
  text?: string;
  kind?: string;
  evidence_ids?: string[];
  columns?: string[];
  rows?: unknown[][];
  items?: (string | { text?: string; value?: string; checked?: boolean; evidence_ids?: string[] })[];
  nodes?: { id?: string; label?: string }[];
  edges?: { from?: string; to?: string; label?: string }[];
  events?: { when?: string; label?: string; detail?: string }[];
  labels?: string[];
  values?: number[];
  [key: string]: unknown;
}

export interface ReviewContentSection {
  id: string;
  title?: string;
  blocks?: ReviewContentBlock[];
  speaker_notes?: string;
  [key: string]: unknown;
}

export interface CompareResult {
  left: { id: string; version_number: number; status: string; content_hash: string; created_at: string };
  right: { id: string; version_number: number; status: string; content_hash: string; created_at: string };
  changed: boolean;
  section_changes: { section_id: string; state: string; title: string }[];
  diff: string[];
  note?: string;
}

export interface ExportEntry {
  artifact_id: string;
  filename: string;
  format: string;
  mime_type: string;
  bytes: number;
  sha256: string;
  deliverable_id: string;
  deliverable_title: string;
  version_id: string;
  version_number: number;
  content_hash: string;
  approval_id: string;
  approval_actor: string;
  approval_role: string;
  approved_at: string;
  gate_outcome: string;
  classification: string;
  audience: string;
  folder: string;
  project_id: string;
  download_url: string;
}

export interface ExportJob {
  id: string;
  export_id: string;
  project_id: string | null;
  requested_by: string;
  status: string;
  formats: string[];
  version_ids: string[];
  artifact_ids: string[];
  entries: ExportEntry[];
  zip_url: string | null;
  created_at: string;
  finished_at: string | null;
  error_code: string | null;
  error_detail: string | null;
  downloads: {
    id: string;
    artifact_id: string;
    actor: string;
    filename: string;
    bytes: number;
    sha256: string;
    occurred_at: string;
  }[];
  note?: string;
}

export interface ActivityEntry {
  event_id: string;
  type: string;
  task_id: string | null;
  payload: Record<string, unknown>;
  created_at: string;
}

export const REVIEW_STATUS_LABELS: Record<string, string> = {
  CREATED: "Created",
  GENERATING: "Generating",
  AUTOMATED_VERIFICATION: "Automated verification",
  AWAITING_HUMAN_REVIEW: "Awaiting human review",
  EDITED: "Edited",
  REGENERATION_REQUESTED: "Regeneration requested",
  APPROVED: "Approved",
  REJECTED: "Rejected",
  EXPORT_READY: "Export ready",
  DOWNLOADED: "Downloaded",
  APPROVAL_REVOKED: "Approval revoked",
  SECURITY_QUARANTINED: "Security quarantined",
};

export function reviewStatusLabel(status: string): string {
  return REVIEW_STATUS_LABELS[status] ?? status;
}

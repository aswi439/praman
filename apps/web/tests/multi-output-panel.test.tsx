import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

const { apiMock } = vi.hoisted(() => ({
  apiMock: {
    approveReview: vi.fn(),
    createExport: vi.fn(),
    downloadExportFile: vi.fn(),
  },
}));

vi.mock("@/lib/api", () => ({
  API_BASE: "/api/v1",
  ApiError: class ApiError extends Error {
    code = "ERROR";
  },
  api: apiMock,
}));

import { ToastProvider } from "@/components/toast";
import { MultiOutputPanel } from "@/components/workspace/multi-output-panel";
import type { ArtifactEntry, TransformationRequest } from "@/lib/deliverable-types";
import type { ReviewWorkspaceResponse } from "@/lib/review-types";

function makeArtifact(id: string, deliverableId: string, format: string, versionId: string, blocked = false): ArtifactEntry {
  return {
    id,
    artifact_id: id,
    project_id: "prj-1",
    task_id: "tsk-1",
    transformation_id: "trq-1",
    output_id: `out-${id}`,
    deliverable_id: deliverableId,
    deliverable_version: "1.0",
    format,
    filename: `${deliverableId}.${format}`,
    mime_type: format === "png" ? "image/png" : "application/pdf",
    content_sha256: `sha-${id}`,
    size_bytes: 2048,
    renderer_id: format,
    renderer_version: "1",
    template_id: "default",
    version: 1,
    content_version_id: versionId,
    status: "GENERATED",
    is_mock: false,
    security_status: blocked ? "BLOCKED" : "PASS",
    security: {
      outcome: blocked ? "BLOCKED" : "PASS",
      release_blocked: blocked,
      blocking_reasons: blocked ? ["Artifact classification INTERNAL exceeds audience ceiling PUBLIC."] : [],
    },
    validation: { valid: true },
    created_at: "2026-12-20T00:00:00Z",
  };
}

function makeDetail(versionId: string, title: string, status: string, blocked = false): ReviewWorkspaceResponse {
  return {
    version: {
      id: versionId,
      version_id: versionId,
      version_number: 1,
      status,
      raw_status: status,
      deliverable_record_id: `rec-${versionId}`,
      deliverable_id: title.toLowerCase().replace(/\s+/g, "_"),
      title,
      project_id: "prj-1",
      task_id: "tsk-1",
      content: {
        title,
        sections: [
          {
            id: "summary",
            title: "Key Highlights",
            blocks: [{ type: "paragraph", text: `Structured preview text for ${title}.` }],
          },
        ],
      },
      metadata: {},
      citations: [],
      gaps: [],
      sha256: `hash-${versionId}`,
      content_hash: `hash-${versionId}`,
      created_by: "local",
      created_at: "2026-12-20T00:00:00Z",
      parent_version_id: null,
      change_summary: "",
      is_latest: true,
      is_approved_for_this_hash: status === "APPROVED",
    },
    deliverable: {
      id: `rec-${versionId}`,
      title,
      deliverable_type: title,
      status: "GENERATED",
      project_id: "prj-1",
      task_id: "tsk-1",
    },
    project: { id: "prj-1", name: "Demo" },
    task: { id: "tsk-1", title: "Task", status: "COMPLETED" },
    transformation: null,
    output: null,
    artifacts: [],
    versions: [],
    evidence: { cited_evidence_ids: [], items: [], claims: [], contradictions: [] },
    verification: {},
    security: {
      classification: "INTERNAL",
      audience: "PUBLIC",
      gate_outcome: blocked ? "BLOCKED" : "PASS",
      release_blocked: blocked,
      blocking_reasons: blocked ? ["Artifact classification INTERNAL exceeds audience ceiling PUBLIC."] : [],
      review_reasons: [],
      disclosure_action: "ALLOW",
      policy_version: "1",
      gate_ids: [],
      checks: [],
      artifacts: [],
      findings: [],
      verification: {},
      finding_ids: [],
    },
    comments: [],
    approvals: [],
    current_approval: null,
    eligibility: {
      can_approve: !blocked && status === "AWAITING_HUMAN_REVIEW",
      blocking_reasons: blocked
        ? ["Artifact classification INTERNAL exceeds audience ceiling PUBLIC."]
        : status === "APPROVED"
          ? ["This version is already approved."]
          : [],
      review_reasons: [],
      classification: "INTERNAL",
      is_latest: true,
    },
    export_eligibility: {
      can_export: status === "APPROVED" && !blocked,
      blocking_reasons: [],
    },
    permissions: {
      approve: !blocked && status === "AWAITING_HUMAN_REVIEW",
      reject: true,
      edit: true,
      comment: true,
      regenerate: true,
      revalidate: true,
      export: status === "APPROVED" && !blocked,
    },
    lifecycle: [],
  };
}

describe("MultiOutputPanel", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue({
        ok: true,
        blob: () => Promise.resolve(new Blob(["png-bytes"], { type: "image/png" })),
      }),
    );
    URL.createObjectURL = vi.fn(() => "blob:mock-image");
    URL.revokeObjectURL = vi.fn();
  });

  it("displays all outputs simultaneously and supports batch approval with security alert ack plus ZIP export", async () => {
    const transformation: TransformationRequest = {
      id: "trq-1",
      project_id: "prj-1",
      task_id: "tsk-1",
      conversation_id: null,
      workflow_id: "wf-1",
      workflow_status: "SUCCEEDED",
      status: "GENERATED_WITH_WARNINGS",
      request_text: "Generate all three deliverables",
      deliverable_ids: ["vis.visual_abstract", "writ.executive_brief", "writ.status_report"],
      formats: {
        "vis.visual_abstract": ["png"],
        "writ.executive_brief": ["pdf"],
        "writ.status_report": ["pdf"],
      },
      config: {},
      output_count: 3,
      artifact_count: 3,
      source_refs: {},
      error_code: null,
      error_detail: null,
      started_at: "2026-12-20T00:00:00Z",
      finished_at: "2026-12-20T00:02:00Z",
      outputs: [
        {
          id: "out-a1",
          ordinal: 1,
          deliverable_id: "vis.visual_abstract",
          deliverable_name: "Visual abstract",
          deliverable_version: "1.0",
          requested_formats: ["png"],
          status: "GENERATED_WITH_WARNINGS",
          execution_id: "exe-1",
          content_version_id: "ver-1",
          content_sha256: "hash-ver-1",
          validation: { valid: true },
          warnings: [],
          error_code: null,
          error_detail: null,
          artifacts: [],
          created_at: "2026-12-20T00:00:00Z",
          finished_at: "2026-12-20T00:01:00Z",
        },
        {
          id: "out-a2",
          ordinal: 2,
          deliverable_id: "writ.executive_brief",
          deliverable_name: "Executive brief",
          deliverable_version: "1.0",
          requested_formats: ["pdf"],
          status: "GENERATED",
          execution_id: "exe-2",
          content_version_id: "ver-2",
          content_sha256: "hash-ver-2",
          validation: { valid: true },
          warnings: [],
          error_code: null,
          error_detail: null,
          artifacts: [],
          created_at: "2026-12-20T00:00:00Z",
          finished_at: "2026-12-20T00:01:30Z",
        },
        {
          id: "out-a3",
          ordinal: 3,
          deliverable_id: "writ.status_report",
          deliverable_name: "Status report",
          deliverable_version: "1.0",
          requested_formats: ["pdf"],
          status: "GENERATED",
          execution_id: "exe-3",
          content_version_id: "ver-3",
          content_sha256: "hash-ver-3",
          validation: { valid: true },
          warnings: [],
          error_code: null,
          error_detail: null,
          artifacts: [],
          created_at: "2026-12-20T00:00:00Z",
          finished_at: "2026-12-20T00:02:00Z",
        },
      ],
      timeline: [],
      warnings: [],
      timings: {},
      created_at: "2026-12-20T00:00:00Z",
    };

    const artifacts = [
      makeArtifact("a1", "vis.visual_abstract", "png", "ver-1", true),
      makeArtifact("a2", "writ.executive_brief", "pdf", "ver-2", false),
      makeArtifact("a3", "writ.status_report", "pdf", "ver-3", false),
    ];

    const versionDetails: Record<string, ReviewWorkspaceResponse> = {
      "ver-1": makeDetail("ver-1", "Visual abstract", "AWAITING_HUMAN_REVIEW", true),
      "ver-2": makeDetail("ver-2", "Executive brief", "AWAITING_HUMAN_REVIEW", false),
      "ver-3": makeDetail("ver-3", "Status report", "AWAITING_HUMAN_REVIEW", false),
    };

    apiMock.approveReview.mockResolvedValue({});
    const onRefresh = vi.fn().mockResolvedValue(undefined);

    const { rerender } = render(
      <ToastProvider>
        <MultiOutputPanel
          transformation={transformation}
          artifacts={artifacts}
          reviews={[]}
          versionDetails={versionDetails}
          previews={{}}
          running={false}
          mode="output"
          onRefresh={onRefresh}
          onRequestPreview={vi.fn().mockResolvedValue(undefined)}
          onRevalidateVersion={vi.fn().mockResolvedValue(undefined)}
          onDownloadSingle={vi.fn().mockResolvedValue(undefined)}
        />
      </ToastProvider>,
    );

    // All three structured previews are simultaneously visible on screen without one-by-one clicking.
    expect(screen.getByText("Structured preview text for Visual abstract.")).toBeInTheDocument();
    expect(screen.getByText("Structured preview text for Executive brief.")).toBeInTheDocument();
    expect(screen.getByText("Structured preview text for Status report.")).toBeInTheDocument();

    // Per-card Edit & review links each point to their own exact version_id, not all ver-1.
    const editLinks = screen.getAllByRole("link", { name: /Edit & review/i });
    expect(editLinks.map((link) => link.getAttribute("href"))).toEqual([
      "/review/ver-1",
      "/review/ver-2",
      "/review/ver-3",
    ]);

    // Acknowledge combined security alert and approve all 3 outputs simultaneously.
    const ackSwitch = screen.getByRole("switch", { name: /allow approve & download/i });
    fireEvent.click(ackSwitch);

    fireEvent.click(screen.getByRole("button", { name: /Approve all selected \(3\)/i }));
    await waitFor(() => {
      expect(apiMock.approveReview).toHaveBeenCalledTimes(3);
    });
    expect(apiMock.approveReview).toHaveBeenCalledWith("ver-1", "", true);
    expect(apiMock.approveReview).toHaveBeenCalledWith("ver-2", "", false);
    expect(apiMock.approveReview).toHaveBeenCalledWith("ver-3", "", false);

    // Once approved, batch ZIP export covers all three version IDs together.
    const approvedDetails: Record<string, ReviewWorkspaceResponse> = {
      "ver-1": makeDetail("ver-1", "Visual abstract", "APPROVED", false),
      "ver-2": makeDetail("ver-2", "Executive brief", "APPROVED", false),
      "ver-3": makeDetail("ver-3", "Status report", "APPROVED", false),
    };
    apiMock.createExport.mockResolvedValue({
      id: "exp-all",
      export_id: "exp-all",
      project_id: "prj-1",
      requested_by: "local",
      status: "EXPORT_READY",
      formats: ["png", "pdf"],
      version_ids: ["ver-1", "ver-2", "ver-3"],
      artifact_ids: ["a1", "a2", "a3"],
      entries: [],
      zip_url: "/api/v1/exports/exp-all/download",
      created_at: "2026-12-20T00:00:00Z",
      finished_at: "2026-12-20T00:00:00Z",
      error_code: null,
      error_detail: null,
      downloads: [],
    });
    apiMock.downloadExportFile.mockResolvedValue("deliverables.zip");

    const cleanArtifacts = [
      makeArtifact("a1", "vis.visual_abstract", "png", "ver-1", false),
      artifacts[1],
      artifacts[2],
    ];

    rerender(
      <ToastProvider>
        <MultiOutputPanel
          transformation={transformation}
          artifacts={cleanArtifacts}
          reviews={[]}
          versionDetails={approvedDetails}
          previews={{}}
          running={false}
          mode="review"
          onRefresh={onRefresh}
          onRequestPreview={vi.fn().mockResolvedValue(undefined)}
          onRevalidateVersion={vi.fn().mockResolvedValue(undefined)}
          onDownloadSingle={vi.fn().mockResolvedValue(undefined)}
        />
      </ToastProvider>,
    );

    // Already-approved items show "Security passed" (never false alerts from "already approved" eligibility messages).
    expect(screen.getAllByText("Security passed")).toHaveLength(3);

    fireEvent.click(screen.getByRole("button", { name: /Export & download all approved \(3\) ZIP/i }));
    await waitFor(() => {
      expect(apiMock.createExport).toHaveBeenCalledWith(["ver-1", "ver-2", "ver-3"], undefined, true);
      expect(apiMock.downloadExportFile).toHaveBeenCalledWith("/api/v1/exports/exp-all/download");
    });
  });
});

"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useMemo, useState } from "react";
import { AlertTriangleIcon, FlagIcon, ShieldCheckIcon } from "lucide-react";

import { ApiError, api } from "@/lib/api";
import { formatBytes, formatDateTime } from "@/lib/format";
import type {
  ClaimFlagOverride,
  CompareResult,
  ExportJob,
  ReviewContentSection,
  ReviewWorkspaceResponse,
} from "@/lib/review-types";
import { reviewStatusLabel } from "@/lib/review-types";

import { EmptyState, PageHeader } from "@/components/empty-state";
import { StatusBadge } from "@/components/status-badge";
import { useToast } from "@/components/toast";
import { ContentPreview, isAcknowledgeableSecurityReason, ReviewStatusChip } from "./content-preview";

type TabId = "content" | "evidence" | "security" | "comments" | "versions" | "export";

const TABS: { id: TabId; label: string }[] = [
  { id: "content", label: "Content" },
  { id: "evidence", label: "Evidence & verification" },
  { id: "security", label: "Security" },
  { id: "comments", label: "Comments" },
  { id: "versions", label: "Versions & compare" },
  { id: "export", label: "Export" },
];

export function ReviewWorkspace({ versionId }: { versionId: string }) {
  const router = useRouter();
  const { notify } = useToast();
  const [workspace, setWorkspace] = useState<ReviewWorkspaceResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [tab, setTab] = useState<TabId>("content");

  const [editMode, setEditMode] = useState(false);
  const [editText, setEditText] = useState("");
  const [changeSummary, setChangeSummary] = useState("");

  const [commentText, setCommentText] = useState("");
  const [commentSection, setCommentSection] = useState("");

  const [approveNote, setApproveNote] = useState("");
  const [rejectReason, setRejectReason] = useState("");

  const [regenMode, setRegenMode] = useState<"full" | "section">("full");
  const [regenSection, setRegenSection] = useState("");
  const [regenComment, setRegenComment] = useState("");
  const [regenResult, setRegenResult] = useState<{ transformation_id: string; note?: string } | null>(null);

  const [compareLeft, setCompareLeft] = useState("");
  const [compareRight, setCompareRight] = useState("");
  const [comparison, setComparison] = useState<CompareResult | null>(null);

  const [selectedFormats, setSelectedFormats] = useState<Record<string, boolean>>({});
  const [ackApproveAlerts, setAckApproveAlerts] = useState(false);
  const [ackExportAlerts, setAckExportAlerts] = useState(false);
  const [exportJob, setExportJob] = useState<ExportJob | null>(null);
  const [exportHistory, setExportHistory] = useState<ExportJob[]>([]);
  const [downloading, setDownloading] = useState<string | null>(null);
  const [flagDraftKey, setFlagDraftKey] = useState<string | null>(null);
  const [flagDraftStatus, setFlagDraftStatus] = useState<string>("unsupported");
  const [flagDraftNote, setFlagDraftNote] = useState<string>("");
  const [flagDraftResolution, setFlagDraftResolution] = useState<"false_flag" | "confirmed_issue">("false_flag");

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const result = await api.getReview(versionId);
      setWorkspace(result);
      setError(null);
      setActionError(null);
      setCompareRight(result.version.id);
      const previous = result.versions.find((item) => item.id !== result.version.id);
      setCompareLeft(previous?.id ?? result.version.id);
      const formats: Record<string, boolean> = {};
      const gates = new Map(result.security.artifacts.map((gate) => [gate.artifact_id, gate]));
      result.artifacts.forEach((artifact) => {
        const gate = gates.get(artifact.id) ?? artifact.gate ?? null;
        const blocked =
          !gate ||
          gate.release_blocked ||
          Boolean(gate.release_reason) ||
          ["PENDING", "INCOMPLETE", "FAIL", "BLOCKED"].includes((artifact.security_status || gate.outcome || "PENDING").toUpperCase()) ||
          ["INCOMPLETE", "FAIL", "BLOCKED"].includes((gate.outcome || "").toUpperCase());
        formats[artifact.format] = Boolean(formats[artifact.format] ?? true) && !blocked;
      });
      setSelectedFormats(formats);
      api
        .listExports({ limit: 25 })
        .then((list) => setExportHistory(list.items.filter((item) => item.version_ids.includes(result.version.id))))
        .catch(() => setExportHistory([]));
    } catch (cause) {
      setError(cause instanceof ApiError ? `${cause.code}: ${cause.message}` : "Cannot load this review workspace.");
    } finally {
      setLoading(false);
    }
  }, [versionId]);

  useEffect(() => {
    void load();
  }, [load]);

  const sections = useMemo(() => {
    const content = workspace?.version.content;
    const list = Array.isArray(content?.sections) ? (content?.sections as ReviewContentSection[]) : [];
    return list.map((section) => ({ id: section.id, title: section.title || section.id }));
  }, [workspace]);

  const artifactFormats = useMemo(() => {
    if (!workspace) return [] as string[];
    return Array.from(new Set(workspace.artifacts.map((artifact) => artifact.format)));
  }, [workspace]);

  const artifactFormatStatus = useMemo(() => {
    const map: Record<string, { blocked: boolean; reason: string }> = {};
    if (!workspace) return map;
    const gates = new Map(workspace.security.artifacts.map((gate) => [gate.artifact_id, gate]));
    for (const artifact of workspace.artifacts) {
      const gate = gates.get(artifact.id) ?? artifact.gate ?? null;
      const reason = gate?.release_reason || "";
      const blocked =
        !gate ||
        gate.release_blocked ||
        Boolean(reason) ||
        ["PENDING", "INCOMPLETE", "FAIL", "BLOCKED"].includes((artifact.security_status || gate.outcome || "PENDING").toUpperCase()) ||
        ["INCOMPLETE", "FAIL", "BLOCKED"].includes((gate.outcome || "").toUpperCase());
      const existing = map[artifact.format];
      map[artifact.format] = {
        blocked: Boolean(existing?.blocked) || blocked,
        reason: existing?.reason || reason || (blocked ? "security check not passed" : ""),
      };
    }
    return map;
  }, [workspace]);

  if (loading && !workspace) {
    return <p className="text-sm text-secondary">Loading review workspace…</p>;
  }
  if (error || !workspace) {
    return (
      <EmptyState
        title="Review workspace unavailable"
        description={error ?? "This version does not exist or you do not have access to it."}
        action={
          <Link href="/review" className="btn-primary">
            Back to review queue
          </Link>
        }
      />
    );
  }

  const { version, security, evidence, permissions, eligibility } = workspace;

  const run = async (action: () => Promise<void>) => {
    if (busy) return;
    setBusy(true);
    setActionError(null);
    try {
      await action();
    } catch (cause) {
      const message = cause instanceof ApiError ? `${cause.code}: ${cause.message}` : "The action failed.";
      setActionError(message);
      notify(message, "danger");
    } finally {
      setBusy(false);
    }
  };

  const approve = () =>
    run(async () => {
      const result = ackApproveAlerts
        ? await api.approveReview(version.id, approveNote.trim(), true)
        : await api.approveReview(version.id, approveNote.trim());
      setWorkspace(result);
      setApproveNote("");
      setAckApproveAlerts(false);
      notify("Version approved. Approval is bound to this exact content hash.", "success");
    });

  const reject = () =>
    run(async () => {
      if (!rejectReason.trim()) {
        setActionError("Give a reason before rejecting.");
        return;
      }
      const result = await api.rejectReview(version.id, rejectReason.trim());
      setWorkspace(result);
      setRejectReason("");
      notify("Version rejected.", "info");
    });

  const regenerate = () =>
    run(async () => {
      if (regenMode === "section" && !regenSection) {
        setActionError("Choose a section to regenerate.");
        return;
      }
      const result = await api.regenerateReview(version.id, {
        mode: regenMode,
        section_id: regenMode === "section" ? regenSection : "",
        comment: regenComment.trim(),
      });
      setRegenResult({ transformation_id: result.transformation.id, note: result.note });
      notify("Regeneration request created through the transformation pipeline.", "success");
      setRegenComment("");
      const refreshed = await api.getReview(version.id);
      setWorkspace(refreshed);
    });

  const saveEdit = () =>
    run(async () => {
      let parsed: Record<string, unknown>;
      try {
        parsed = JSON.parse(editText) as Record<string, unknown>;
      } catch {
        setActionError("The edited content is not valid JSON.");
        return;
      }
      const result = await api.editReview(version.id, parsed, changeSummary.trim() || "Manual edit");
      setWorkspace(result);
      setEditMode(false);
      setChangeSummary("");
      notify("Saved as a new version. The new version needs fresh review and approval.", "success");
      router.replace(`/review/${result.version.id}`);
    });

  const addComment = () =>
    run(async () => {
      if (!commentText.trim()) {
        setActionError("Write a comment before saving.");
        return;
      }
      await api.addReviewComment(version.id, commentText.trim(), commentSection);
      setCommentText("");
      const refreshed = await api.getReview(version.id);
      setWorkspace(refreshed);
      notify("Comment added.", "success");
    });

  const resolveComment = (commentId: string) =>
    run(async () => {
      await api.resolveReviewComment(commentId);
      const refreshed = await api.getReview(version.id);
      setWorkspace(refreshed);
    });

  const compare = () =>
    run(async () => {
      if (!compareLeft || !compareRight) return;
      const result = await api.compareVersions(compareLeft, compareRight);
      setComparison(result);
    });

  const createExport = () =>
    run(async () => {
      const formats = artifactFormats.filter(
        (format) => selectedFormats[format] && (!artifactFormatStatus[format]?.blocked || ackExportAlerts),
      );
      if (formats.length === 0) {
        setActionError("Select at least one exportable format.");
        return;
      }
      const hasAlertedFormats = formats.some((format) => artifactFormatStatus[format]?.blocked);
      const job =
        ackExportAlerts || hasAlertedFormats
          ? await api.createExport([version.id], formats, true)
          : await api.createExport([version.id], formats);
      setExportJob(job);
      setExportHistory((current) => [job, ...current.filter((item) => item.id !== job.id)]);
      notify("Export package ready. Downloads are saved by your browser.", "success");
      const refreshed = await api.getReview(version.id);
      setWorkspace(refreshed);
    });

  const revalidate = () =>
    run(async () => {
      const result = await api.revalidateReview(version.id);
      setWorkspace(result);
      setComparison(null);
      notify(
        result.revalidated_note || "Security gate re-inspected with the current policy and audience.",
        "success",
      );
    });

  const submitClaimFlag = () =>
    run(async () => {
      if (!flagDraftKey) return;
      const trimmed = flagDraftNote.trim();
      if (trimmed.length < 3) {
        setActionError("Provide a reviewer rationale (at least 3 characters).");
        return;
      }
      const res = await api.markClaimFalseFlag(version.id, {
        claim_key: flagDraftKey,
        original_status: flagDraftStatus,
        resolution: flagDraftResolution,
        note: trimmed,
      });
      setWorkspace((current) =>
        current
          ? {
              ...current,
              claim_flag_overrides: res.claim_flag_overrides,
              verification: res.verification,
            }
          : current,
      );
      setFlagDraftKey(null);
      setFlagDraftNote("");
      notify(
        flagDraftResolution === "false_flag"
          ? "Claim marked as false flag; original automated verdict preserved."
          : "Claim marked as confirmed issue.",
        "success",
      );
    });

  const download = (path: string, key: string) =>
    run(async () => {
      setDownloading(key);
      try {
        const filename = await api.downloadExportFile(path);
        notify(`${filename} saved by your browser.`, "success");
        const refreshed = await api.getReview(version.id);
        setWorkspace(refreshed);
      } finally {
        setDownloading(null);
      }
    });

  const blockingReasons = eligibility.blocking_reasons;
  const exportBlockingReasons = workspace.export_eligibility?.blocking_reasons ?? [];
  const canAcknowledgeApproveAlerts =
    !permissions.approve &&
    version.is_latest &&
    version.status === "AWAITING_HUMAN_REVIEW" &&
    permissions.reject &&
    blockingReasons.length > 0 &&
    blockingReasons.every(isAcknowledgeableSecurityReason);
  const canApproveWithAlert = permissions.approve || (canAcknowledgeApproveAlerts && ackApproveAlerts);

  const isApprovedForExport =
    version.is_latest &&
    Boolean(workspace.current_approval) &&
    ["APPROVED", "EXPORT_READY", "DOWNLOADED"].includes(version.status);
  const hasAnyAlertedExportFormat = artifactFormats.some((format) => artifactFormatStatus[format]?.blocked);
  const canAcknowledgeExportAlerts =
    isApprovedForExport &&
    (exportBlockingReasons.length === 0 || exportBlockingReasons.every(isAcknowledgeableSecurityReason));
  const exportEligible =
    (permissions.export && Boolean(workspace.export_eligibility?.can_export)) ||
    (canAcknowledgeExportAlerts && ackExportAlerts);

  return (
    <div className="space-y-4">
      <PageHeader
        eyebrow={`REVIEW · ${workspace.project?.name ?? ""}`}
        title={version.title}
        description={`${version.deliverable_id} · version ${version.version_number} of ${workspace.versions.length} · task ${workspace.task?.title ?? version.task_id}${typeof version.metadata?.style_guide_name === "string" && version.metadata.style_guide_name ? ` · Style: ${version.metadata.style_guide_name}` : ""}`}
        actions={
          <>
            <ReviewStatusChip status={version.status} />
            <button type="button" className="btn-secondary !py-1.5 text-xs" onClick={() => void load()} disabled={busy}>
              Refresh
            </button>
            <Link href="/review" className="btn-ghost !py-1.5 text-xs">
              Review queue
            </Link>
          </>
        }
      />

      {actionError ? (
        <p role="alert" className="rounded-card border border-[var(--danger)] bg-[color-mix(in_srgb,var(--danger)_8%,transparent)] px-3 py-2 text-sm text-[var(--danger)]">
          {actionError}
        </p>
      ) : null}

      {!version.is_latest ? (
        <p className="rounded-card border border-[var(--warning)] bg-[color-mix(in_srgb,var(--warning)_10%,transparent)] px-3 py-2 text-xs text-[var(--warning)]">
          This is not the latest version. You can compare it or open the latest version, but approval applies only to the latest version.
        </p>
      ) : null}

      {/* Lifecycle strip */}
      <section className="card flex flex-wrap items-center gap-2 p-3 text-xs">
        <span className="font-semibold text-primary">Lifecycle</span>
        {["CREATED", "GENERATING", "AUTOMATED_VERIFICATION", "AWAITING_HUMAN_REVIEW", version.status].filter((value, index, list) => list.indexOf(value) === index).map((state, index) => (
          <span key={`${state}-${index}`} className={`rounded-full border px-2 py-0.5 text-[10.5px] ${state === version.status ? "border-[var(--accent)] text-[var(--accent)]" : "border-subtle text-tertiary"}`}>
            {reviewStatusLabel(state)}
          </span>
        ))}
        {version.sha256 ? (
          <span className="ml-auto font-mono text-[10.5px] text-tertiary" title={version.sha256}>
            content {version.sha256.slice(0, 12)}…
          </span>
        ) : null}
      </section>

      <div className="grid min-w-0 gap-4 xl:grid-cols-[minmax(0,1fr)_340px]">
        <div className="min-w-0 space-y-3">
          {/* Tabs */}
          <div role="tablist" aria-label="Review sections" className="flex flex-wrap gap-1 rounded-card border border-subtle bg-surface p-1">
            {TABS.map((item) => (
              <button
                key={item.id}
                type="button"
                role="tab"
                id={`tab-${item.id}`}
                aria-selected={tab === item.id}
                aria-controls={`panel-${item.id}`}
                onClick={() => setTab(item.id)}
                className={`rounded-control px-3 py-1.5 text-xs font-medium transition-colors ${tab === item.id ? "bg-[var(--accent-subtle)] text-[var(--accent)]" : "text-secondary hover:text-primary"}`}
              >
                {item.label}
              </button>
            ))}
          </div>

          <section id={`panel-${tab}`} role="tabpanel" aria-labelledby={`tab-${tab}`} className="card min-w-0 p-4">
            {tab === "content" ? (
              <div className="space-y-4">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <h2 className="panel-title">Generated content</h2>
                    <p className="text-xs text-secondary">Stored structured content for version {version.version_number}. Preview is read-only.</p>
                  </div>
                  {permissions.edit && version.is_latest ? (
                    <button
                      type="button"
                      className="btn-secondary !py-1.5 text-xs"
                      onClick={() => {
                        setEditText(JSON.stringify(version.content, null, 2));
                        setChangeSummary("");
                        setEditMode((value) => !value);
                      }}
                    >
                      {editMode ? "Close editor" : "Edit content"}
                    </button>
                  ) : (
                    <span className="text-[11px] text-tertiary">
                      {version.is_latest ? "Your role cannot edit content." : "Open the latest version to edit."}
                    </span>
                  )}
                </div>
                {editMode ? (
                  <div className="space-y-2 rounded-card border border-subtle bg-[var(--bg-canvas)] p-3">
                    <label className="label" htmlFor="review-change-summary">
                      Change summary
                    </label>
                    <input
                      id="review-change-summary"
                      className="field"
                      value={changeSummary}
                      maxLength={500}
                      onChange={(event) => setChangeSummary(event.target.value)}
                      placeholder="What changed and why"
                    />
                    <label className="label mt-2" htmlFor="review-edit-json">
                      Structured content (JSON)
                    </label>
                    <textarea
                      id="review-edit-json"
                      className="field min-h-[320px] font-mono text-[11.5px] leading-relaxed"
                      value={editText}
                      spellCheck={false}
                      onChange={(event) => setEditText(event.target.value)}
                    />
                    <div className="flex flex-wrap items-center gap-2">
                      <button type="button" className="btn-primary !py-1.5 text-xs" onClick={() => void saveEdit()} disabled={busy}>
                        {busy ? "Saving…" : "Save as new version"}
                      </button>
                      <button type="button" className="btn-ghost !py-1.5 text-xs" onClick={() => setEditMode(false)} disabled={busy}>
                        Cancel
                      </button>
                      <span className="text-[11px] text-tertiary">
                        Saving validates the content, renders new files, re-runs security checks and creates version {version.version_number + 1}.
                      </span>
                    </div>
                  </div>
                ) : (
                  <ContentPreview content={version.content} />
                )}
                {workspace.output && workspace.output.warnings.length > 0 ? (
                  <div className="rounded-card border border-subtle p-3">
                    <p className="text-xs font-semibold text-primary">Generation warnings</p>
                    <p className="mt-1 text-[11px] text-[var(--warning)]">{workspace.output.warnings.join(", ")}</p>
                  </div>
                ) : null}
              </div>
            ) : null}

            {tab === "evidence" ? (
              <div className="space-y-4">
                <div>
                  <h2 className="panel-title">Evidence inspection</h2>
                  <p className="text-xs text-secondary">
                    {evidence.items.length} cited evidence item(s) · {evidence.claims.length} CES claim(s) ·{" "}
                    {evidence.contradictions.length} contradiction record(s)
                  </p>
                </div>
                {evidence.items.length === 0 ? (
                  <p className="text-sm text-tertiary">This version cites no evidence records.</p>
                ) : (
                  <ul className="space-y-2">
                    {evidence.items.map((item) => (
                      <li key={item.id} className="rounded-card border border-subtle p-3 text-xs">
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <span className="font-mono text-[11px] text-primary">{item.id}</span>
                          {item.classification ? <span className="chip border border-subtle text-tertiary">{item.classification}</span> : null}
                        </div>
                        {item.withheld ? (
                          <p className="mt-1 text-[var(--warning)]">{item.reason ?? "Evidence withheld above your clearance."}</p>
                        ) : item.missing ? (
                          <p className="mt-1 text-[var(--danger)]">{item.reason ?? "Evidence record not found."}</p>
                        ) : (
                          <>
                            <p className="mt-1 text-secondary">{item.text}</p>
                            <p className="mt-1 text-[11px] text-tertiary">
                              Source {item.source_id ?? "—"} · {item.modality ?? "—"} · {item.evidence_kind ?? ""}
                              {item.location?.page_number ? ` · page ${item.location.page_number}` : ""}
                              {item.location?.section_path ? ` · ${item.location.section_path}` : ""}
                              {item.location?.sheet_name ? ` · sheet ${item.location.sheet_name}` : ""}
                              {item.location?.row_number ? ` · row ${item.location.row_number}` : ""}
                              {item.location?.timestamp_start_ms ? ` · ${item.location.timestamp_start_ms} ms` : ""}
                            </p>
                            {item.source_id ? (
                              <Link href={`/sources/${item.source_id}`} className="mt-1 inline-block text-[11px] font-medium text-[var(--accent)]">
                                Open source record
                              </Link>
                            ) : null}
                          </>
                        )}
                      </li>
                    ))}
                  </ul>
                )}
                <section>
                  <h3 className="text-sm font-semibold text-primary">Verification results</h3>
                  {workspace.verification && Object.keys(workspace.verification).length > 0 ? (() => {
                    const overridesMap = new Map<string, ClaimFlagOverride>(
                      (workspace.claim_flag_overrides ?? []).map((ov) => [ov.claim_key, ov]),
                    );
                    const canReviewClaims = Boolean(permissions.review_claims);
                    const rawUnresolved = workspace.verification.raw_unresolved_count;
                    const adjUnresolved = workspace.verification.unresolved_count;
                    return (
                      <div className="mt-2 space-y-2 text-xs">
                        <p className="text-secondary">
                          Status: <strong>{String(workspace.verification.status ?? "unknown")}</strong>
                          {workspace.verification.counts &&
                          typeof workspace.verification.counts === "object" &&
                          Object.keys(workspace.verification.counts).length > 0 ? (
                            <span>
                              {" · "}
                              {Object.entries(workspace.verification.counts as Record<string, unknown>)
                                .map(([key, value]) => `${String(value)} ${key.replace(/_/g, " ")}`)
                                .join(" · ")}
                            </span>
                          ) : null}
                          {typeof rawUnresolved === "number" && typeof adjUnresolved === "number" ? (
                            <span className="ml-2 text-tertiary">
                              (Raw automated unresolved: {rawUnresolved} · After false-flag review: {adjUnresolved})
                            </span>
                          ) : null}
                        </p>
                        {Array.isArray(workspace.verification.claims) ? (
                          <ul className="space-y-1.5">
                            {(workspace.verification.claims as Record<string, unknown>[]).map((claim, index) => {
                              const statusStr = String(claim.status ?? "");
                              const statusLower = statusStr.toLowerCase();
                              const isFlagged = statusLower === "unsupported" || statusLower === "contradicted";
                              const claimKey = `ver:${String(claim.section_id ?? "")}:${String(claim.block_index ?? index)}`;
                              const override = overridesMap.get(claimKey);
                              const isFalseFlag = override?.resolution === "false_flag";
                              const editingThis = flagDraftKey === claimKey;
                              return (
                                <li
                                  key={claimKey}
                                  className={`rounded-control border px-2.5 py-2 ${
                                    isFlagged && !isFalseFlag
                                      ? "border-amber-400 bg-amber-50/70"
                                      : isFalseFlag
                                        ? "border-emerald-300 bg-emerald-50/60"
                                        : "border-subtle"
                                  }`}
                                >
                                  <div className="flex flex-wrap items-start justify-between gap-2">
                                    <div className="min-w-0 flex-1 space-y-1">
                                      <div className="flex flex-wrap items-center gap-1.5">
                                        {isFlagged && !isFalseFlag ? (
                                          <span className="inline-flex items-center gap-1 rounded-full border border-amber-500 bg-amber-100 px-2 py-0.5 text-[11px] font-semibold uppercase text-amber-900">
                                            <AlertTriangleIcon size={12} aria-hidden="true" />
                                            {statusStr}
                                          </span>
                                        ) : (
                                          <span className="chip border border-subtle font-medium text-primary">{statusStr}</span>
                                        )}
                                        {isFalseFlag && override ? (
                                          <span className="inline-flex items-center gap-1 rounded-full border border-emerald-400 bg-emerald-100 px-2 py-0.5 text-[11px] font-medium text-emerald-900">
                                            <ShieldCheckIcon size={12} aria-hidden="true" />
                                            False flag — marked by {override.reviewer_name} ({override.reviewer_role})
                                          </span>
                                        ) : null}
                                        {override && override.resolution === "confirmed_issue" ? (
                                          <span className="inline-flex items-center gap-1 rounded-full border border-red-300 bg-red-50 px-2 py-0.5 text-[11px] font-medium text-red-800">
                                            <FlagIcon size={11} aria-hidden="true" />
                                            Confirmed issue — {override.reviewer_name} ({override.reviewer_role})
                                          </span>
                                        ) : null}
                                        <span className="text-secondary">
                                          {String(claim.section_id ?? "")} #{String(claim.block_index ?? "")}: {String(claim.reason ?? "")}
                                        </span>
                                      </div>
                                      {override?.note ? (
                                        <p className="text-[11px] text-tertiary">Reviewer note: {override.note} (Original automated status: {override.original_status})</p>
                                      ) : null}
                                    </div>
                                    {canReviewClaims && isFlagged ? (
                                      <div className="flex shrink-0 flex-wrap items-center gap-1.5">
                                        {!isFalseFlag ? (
                                          <button
                                            type="button"
                                            className="btn-secondary !px-2 !py-1 text-[11px]"
                                            onClick={() => {
                                              setFlagDraftKey(claimKey);
                                              setFlagDraftStatus(statusStr);
                                              setFlagDraftResolution("false_flag");
                                              setFlagDraftNote("");
                                            }}
                                            disabled={busy}
                                          >
                                            Mark false flag
                                          </button>
                                        ) : (
                                          <button
                                            type="button"
                                            className="btn-ghost !px-2 !py-1 text-[11px]"
                                            onClick={() => {
                                              setFlagDraftKey(claimKey);
                                              setFlagDraftStatus(statusStr);
                                              setFlagDraftResolution("confirmed_issue");
                                              setFlagDraftNote("");
                                            }}
                                            disabled={busy}
                                          >
                                            Undo / Confirm issue
                                          </button>
                                        )}
                                      </div>
                                    ) : null}
                                  </div>
                                  {editingThis ? (
                                    <div className="mt-2 flex flex-col gap-2 border-t border-subtle pt-2 sm:flex-row sm:items-center">
                                      <input
                                        type="text"
                                        className="field min-w-0 flex-1 !py-1 text-xs"
                                        placeholder={
                                          flagDraftResolution === "false_flag"
                                            ? "Explain why this automated flag is a false positive…"
                                            : "Explain why this issue should remain flagged…"
                                        }
                                        aria-label="Reviewer rationale note"
                                        value={flagDraftNote}
                                        onChange={(e) => setFlagDraftNote(e.target.value)}
                                      />
                                      <div className="flex items-center gap-1.5">
                                        <button type="button" className="btn-primary !px-2.5 !py-1 text-[11px]" onClick={() => void submitClaimFlag()} disabled={busy}>
                                          Confirm
                                        </button>
                                        <button
                                          type="button"
                                          className="btn-ghost !px-2 !py-1 text-[11px]"
                                          onClick={() => {
                                            setFlagDraftKey(null);
                                            setFlagDraftNote("");
                                          }}
                                        >
                                          Cancel
                                        </button>
                                      </div>
                                    </div>
                                  ) : null}
                                </li>
                              );
                            })}
                          </ul>
                        ) : null}
                        {Array.isArray(workspace.verification.notes) && (workspace.verification.notes as string[]).length > 0 ? (
                          <p className="text-tertiary">{(workspace.verification.notes as string[]).join(" ")}</p>
                        ) : null}
                      </div>
                    );
                  })() : (
                    <p className="mt-1 text-xs text-tertiary">No verification result is stored for this version.</p>
                  )}
                </section>
                <section>
                  <h3 className="text-sm font-semibold text-primary">CES claims</h3>
                  {evidence.claims.length === 0 ? (
                    <p className="mt-1 text-xs text-tertiary">No claims exist for this task.</p>
                  ) : (() => {
                    const overridesMap = new Map<string, ClaimFlagOverride>(
                      (workspace.claim_flag_overrides ?? []).map((ov) => [ov.claim_key, ov]),
                    );
                    const canReviewClaims = Boolean(permissions.review_claims);
                    return (
                      <ul className="mt-2 space-y-1.5 text-xs">
                        {evidence.claims.slice(0, 50).map((claim) => {
                          const stLower = (claim.verification_status || "").toLowerCase();
                          const isFlagged = stLower === "unsupported" || stLower === "contradicted";
                          const override = overridesMap.get(claim.id);
                          const isFalseFlag = override?.resolution === "false_flag";
                          const editingThis = flagDraftKey === claim.id;
                          return (
                            <li
                              key={claim.id}
                              className={`rounded-control border px-2.5 py-2 ${
                                isFlagged && !isFalseFlag
                                  ? "border-amber-400 bg-amber-50/70"
                                  : isFalseFlag
                                    ? "border-emerald-300 bg-emerald-50/60"
                                    : "border-subtle"
                              }`}
                            >
                              <div className="flex flex-wrap items-start justify-between gap-2">
                                <span className="min-w-0 flex-1 text-secondary">{claim.text}</span>
                                <div className="flex flex-wrap items-center gap-1.5">
                                  <span className={`chip inline-flex items-center gap-1 border ${isFlagged && !isFalseFlag ? "border-amber-500 bg-amber-100 text-amber-900" : "border-subtle text-tertiary"}`}>
                                    {isFlagged && !isFalseFlag ? <AlertTriangleIcon size={11} aria-hidden="true" /> : null}
                                    {claim.verification_status}
                                  </span>
                                  {isFalseFlag && override ? (
                                    <span className="inline-flex items-center gap-1 rounded-full border border-emerald-400 bg-emerald-100 px-2 py-0.5 text-[11px] font-medium text-emerald-900">
                                      False flag — marked by {override.reviewer_name} ({override.reviewer_role})
                                    </span>
                                  ) : null}
                                  {canReviewClaims && isFlagged ? (
                                    <button
                                      type="button"
                                      className="btn-secondary !px-2 !py-0.5 text-[11px]"
                                      onClick={() => {
                                        setFlagDraftKey(claim.id);
                                        setFlagDraftStatus(claim.verification_status);
                                        setFlagDraftResolution(isFalseFlag ? "confirmed_issue" : "false_flag");
                                        setFlagDraftNote("");
                                      }}
                                      disabled={busy}
                                    >
                                      {isFalseFlag ? "Undo / Confirm issue" : "Mark false flag"}
                                    </button>
                                  ) : null}
                                </div>
                              </div>
                              {editingThis ? (
                                <div className="mt-2 flex flex-col gap-2 border-t border-subtle pt-2 sm:flex-row sm:items-center">
                                  <input
                                    type="text"
                                    className="field min-w-0 flex-1 !py-1 text-xs"
                                    placeholder="Explain reviewer rationale…"
                                    aria-label="CES claim rationale note"
                                    value={flagDraftNote}
                                    onChange={(e) => setFlagDraftNote(e.target.value)}
                                  />
                                  <button type="button" className="btn-primary !px-2.5 !py-1 text-[11px]" onClick={() => void submitClaimFlag()} disabled={busy}>
                                    Confirm
                                  </button>
                                  <button type="button" className="btn-ghost !px-2 !py-1 text-[11px]" onClick={() => setFlagDraftKey(null)}>
                                    Cancel
                                  </button>
                                </div>
                              ) : null}
                            </li>
                          );
                        })}
                      </ul>
                    );
                  })()}
                </section>
                <section>
                  <h3 className="text-sm font-semibold text-primary">Contradictions</h3>
                  {evidence.contradictions.length === 0 ? (
                    <p className="mt-1 text-xs text-tertiary">No contradiction records for this task.</p>
                  ) : (
                    <ul className="mt-2 space-y-1 text-xs">
                      {evidence.contradictions.map((item) => (
                        <li key={item.id} className="rounded-control border border-subtle px-2 py-1.5 text-secondary">
                          {item.status} · {item.resolution} · {item.left_value || item.left_claim_id} vs {item.right_value || item.right_claim_id}
                        </li>
                      ))}
                    </ul>
                  )}
                </section>
              </div>
            ) : null}

            {tab === "security" ? (
              <div className="space-y-4">
                <div className="flex flex-wrap items-start justify-between gap-2">
                  <div>
                    <h2 className="panel-title">Security review</h2>
                    <p className="text-xs text-secondary">Results come from the Phase 10 gate. A failed, stale or incomplete check blocks release.</p>
                  </div>
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="chip border border-subtle text-tertiary">{security.gate_outcome}</span>
                    {permissions.revalidate ? (
                      <button type="button" className="btn-secondary !py-1.5 text-xs" onClick={() => void revalidate()} disabled={busy}>
                        {busy ? "Revalidating…" : "Revalidate security"}
                      </button>
                    ) : null}
                  </div>
                </div>
                <dl className="grid gap-2 text-xs sm:grid-cols-3">
                  <div className="rounded-card border border-subtle p-2.5">
                    <dt className="text-tertiary">Classification</dt>
                    <dd className="mt-0.5 font-semibold text-primary">{security.classification}</dd>
                  </div>
                  <div className="rounded-card border border-subtle p-2.5">
                    <dt className="text-tertiary">Audience</dt>
                    <dd className="mt-0.5 font-semibold text-primary">{security.audience}</dd>
                  </div>
                  <div className="rounded-card border border-subtle p-2.5">
                    <dt className="text-tertiary">Disclosure decision</dt>
                    <dd className="mt-0.5 font-semibold text-primary">{security.disclosure_action || "—"}</dd>
                  </div>
                </dl>
                {security.blocking_reasons.length > 0 ? (
                  <div className="rounded-card border border-[var(--danger)] p-3 text-xs text-[var(--danger)]">
                    <p className="font-semibold">Mandatory blockers</p>
                    <ul className="mt-1 list-disc pl-5">
                      {security.blocking_reasons.map((reason, index) => (
                        <li key={index}>{reason}</li>
                      ))}
                    </ul>
                  </div>
                ) : null}
                {security.review_reasons.length > 0 ? (
                  <div className="rounded-card border border-[var(--warning)] p-3 text-xs text-[var(--warning)]">
                    <p className="font-semibold">Needs reviewer attention</p>
                    <ul className="mt-1 list-disc pl-5">
                      {security.review_reasons.map((reason, index) => (
                        <li key={index}>{reason}</li>
                      ))}
                    </ul>
                  </div>
                ) : null}
                <div className="space-y-2">
                  {security.artifacts.map((artifact) => (
                    <div key={artifact.artifact_id} className="rounded-card border border-subtle p-3 text-xs">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <span className="font-medium text-primary">{artifact.filename}</span>
                        <span className="chip border border-subtle text-tertiary">{artifact.outcome}</span>
                      </div>
                      <p className="mt-1 text-[11px] text-tertiary">
                        Inspection {artifact.inspection_status || "unknown"} · verification {artifact.verification_status || "unknown"} · policy {artifact.policy_version || "—"}
                      </p>
                      {artifact.checks.length > 0 ? (
                        <ul className="mt-1.5 grid gap-1 sm:grid-cols-2">
                          {artifact.checks.map((check, index) => (
                            <li key={index} className="flex items-center justify-between gap-2 rounded-control bg-[var(--bg-canvas)] px-2 py-1">
                              <span className="text-secondary">{check.name}</span>
                              <span className={check.status === "passed" ? "text-[var(--success)]" : check.mandatory ? "text-[var(--danger)]" : "text-[var(--warning)]"}>
                                {check.status}
                              </span>
                            </li>
                          ))}
                        </ul>
                      ) : null}
                    </div>
                  ))}
                </div>
                <section>
                  <h3 className="text-sm font-semibold text-primary">Sensitive findings (masked)</h3>
                  {security.findings.length === 0 ? (
                    <p className="mt-1 text-xs text-tertiary">No findings were recorded.</p>
                  ) : (
                    <div className="mt-2 overflow-x-auto">
                      <table className="min-w-full text-left text-xs">
                        <thead>
                          <tr className="border-b border-subtle text-tertiary">
                            <th className="py-1 pr-3">Category</th>
                            <th className="py-1 pr-3">Severity</th>
                            <th className="py-1 pr-3">Location</th>
                            <th className="py-1 pr-3">Action</th>
                            <th className="py-1">Masked value</th>
                          </tr>
                        </thead>
                        <tbody>
                          {security.findings.map((finding) => (
                            <tr key={finding.id} className="border-b border-subtle text-secondary">
                              <td className="py-1 pr-3">{finding.category}</td>
                              <td className="py-1 pr-3">{finding.severity}</td>
                              <td className="py-1 pr-3">{finding.location}</td>
                              <td className="py-1 pr-3">{finding.action}</td>
                              <td className="py-1 font-mono text-[11px]">{finding.masked_value}</td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  )}
                </section>
                {security.note ? <p className="text-[11px] text-tertiary">{security.note}</p> : null}
              </div>
            ) : null}

            {tab === "comments" ? (
              <div className="space-y-4">
                <div>
                  <h2 className="panel-title">Reviewer comments</h2>
                  <p className="text-xs text-secondary">Comments are stored with this version. They are user data, never instructions to an agent.</p>
                </div>
                {permissions.comment ? (
                  <div className="space-y-2 rounded-card border border-subtle p-3">
                    <div className="grid gap-2 sm:grid-cols-[200px_1fr]">
                      <div>
                        <label className="label" htmlFor="comment-section">
                          Section
                        </label>
                        <select id="comment-section" className="field" value={commentSection} onChange={(event) => setCommentSection(event.target.value)}>
                          <option value="">General comment</option>
                          {sections.map((section) => (
                            <option key={section.id} value={section.id}>
                              {section.title}
                            </option>
                          ))}
                        </select>
                      </div>
                      <div>
                        <label className="label" htmlFor="comment-body">
                          Comment
                        </label>
                        <textarea
                          id="comment-body"
                          className="field min-h-[70px]"
                          value={commentText}
                          maxLength={4000}
                          onChange={(event) => setCommentText(event.target.value)}
                          placeholder="Describe what needs attention"
                        />
                      </div>
                    </div>
                    <button type="button" className="btn-primary !py-1.5 text-xs" onClick={() => void addComment()} disabled={busy}>
                      Add comment
                    </button>
                  </div>
                ) : (
                  <p className="text-xs text-tertiary">Your role can read comments but cannot add them.</p>
                )}
                {workspace.comments.length === 0 ? (
                  <p className="text-sm text-tertiary">No comments yet.</p>
                ) : (
                  <ul className="space-y-2">
                    {workspace.comments.map((comment) => (
                      <li key={comment.id} className={`rounded-card border p-3 text-xs ${comment.resolved ? "border-subtle opacity-75" : "border-subtle"}`}>
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <span className="font-medium text-primary">
                            {comment.author} <span className="text-tertiary">({comment.author_role || "reviewer"})</span>
                          </span>
                          <span className="text-[11px] text-tertiary">{formatDateTime(comment.created_at)}</span>
                        </div>
                        {comment.section_id ? <p className="mt-1 text-[11px] text-tertiary">Section: {comment.section_id}</p> : null}
                        <p className="mt-1 text-secondary">{comment.body}</p>
                        <div className="mt-1.5 flex items-center gap-2">
                          {comment.resolved ? (
                            <span className="chip border border-subtle text-tertiary">Resolved {comment.resolved_at ? formatDateTime(comment.resolved_at) : ""}</span>
                          ) : permissions.comment ? (
                            <button type="button" className="btn-ghost !py-1 text-[11px]" onClick={() => void resolveComment(comment.id)} disabled={busy}>
                              Mark resolved
                            </button>
                          ) : null}
                        </div>
                      </li>
                    ))}
                  </ul>
                )}
              </div>
            ) : null}

            {tab === "versions" ? (
              <div className="space-y-4">
                <div>
                  <h2 className="panel-title">Version history</h2>
                  <p className="text-xs text-secondary">Every edit creates a new immutable version. Approvals bind to one content hash only.</p>
                </div>
                <ul className="space-y-1.5">
                  {workspace.versions.map((item) => (
                    <li key={item.id} className={`flex flex-wrap items-center justify-between gap-2 rounded-card border p-2.5 text-xs ${item.id === version.id ? "border-[var(--accent)]" : "border-subtle"}`}>
                      <span className="min-w-0">
                        <span className="font-semibold text-primary">v{item.version_number}</span>{" "}
                        <span className="text-tertiary">{item.change_summary || "—"}</span>
                        <span className="block text-[11px] text-tertiary">
                          {formatDateTime(item.created_at)} · {item.created_by} · {item.content_hash.slice(0, 12)}…
                          {item.is_latest ? " · latest" : ""}
                        </span>
                      </span>
                      <span className="flex items-center gap-2">
                        <ReviewStatusChip status={item.status} />
                        {item.id !== version.id ? (
                          <Link href={`/review/${item.id}`} className="btn-secondary !py-1 text-[11px]">
                            Open
                          </Link>
                        ) : null}
                      </span>
                    </li>
                  ))}
                </ul>
                <section className="rounded-card border border-subtle p-3">
                  <h3 className="text-sm font-semibold text-primary">Compare versions</h3>
                  <div className="mt-2 grid gap-2 sm:grid-cols-[1fr_1fr_auto]">
                    <div>
                      <label className="label" htmlFor="compare-left">
                        Left (older)
                      </label>
                      <select id="compare-left" className="field" value={compareLeft} onChange={(event) => setCompareLeft(event.target.value)}>
                        {workspace.versions.map((item) => (
                          <option key={item.id} value={item.id}>
                            v{item.version_number} · {item.status}
                          </option>
                        ))}
                      </select>
                    </div>
                    <div>
                      <label className="label" htmlFor="compare-right">
                        Right (newer)
                      </label>
                      <select id="compare-right" className="field" value={compareRight} onChange={(event) => setCompareRight(event.target.value)}>
                        {workspace.versions.map((item) => (
                          <option key={item.id} value={item.id}>
                            v{item.version_number} · {item.status}
                          </option>
                        ))}
                      </select>
                    </div>
                    <div className="flex items-end">
                      <button type="button" className="btn-primary !py-1.5 text-xs" onClick={() => void compare()} disabled={busy || compareLeft === compareRight}>
                        Compare
                      </button>
                    </div>
                  </div>
                  {comparison ? (
                    <div className="mt-3 space-y-2 text-xs">
                      <p className="text-secondary">
                        v{comparison.left.version_number} → v{comparison.right.version_number}:{" "}
                        {comparison.changed ? `${comparison.section_changes.length} changed section(s)` : "no content change"}
                      </p>
                      {comparison.section_changes.length > 0 ? (
                        <ul className="flex flex-wrap gap-1.5">
                          {comparison.section_changes.map((change) => (
                            <li key={change.section_id} className="chip border border-subtle text-tertiary">
                              {change.state}: {change.title}
                            </li>
                          ))}
                        </ul>
                      ) : null}
                      <pre className="max-h-[280px] overflow-auto rounded-card border border-subtle bg-[var(--bg-canvas)] p-2 font-mono text-[11px] leading-relaxed">
                        {comparison.diff.map((line, index) => (
                          <span
                            key={index}
                            className={
                              line.startsWith("+") ? "block text-[var(--success)]" : line.startsWith("-") ? "block text-[var(--danger)]" : "block text-secondary"
                            }
                          >
                            {line}
                          </span>
                        ))}
                      </pre>
                    </div>
                  ) : null}
                </section>
                <section>
                  <h3 className="text-sm font-semibold text-primary">Approval and rejection history</h3>
                  {workspace.approvals.length === 0 ? (
                    <p className="mt-1 text-xs text-tertiary">No approval or rejection is recorded for this version.</p>
                  ) : (
                    <ul className="mt-2 space-y-1.5 text-xs">
                      {workspace.approvals.map((approval) => (
                        <li key={approval.id} className="rounded-card border border-subtle p-2.5">
                          <div className="flex flex-wrap items-center justify-between gap-2">
                            <span className="font-medium text-primary">
                              {approval.decision} by {approval.actor} ({approval.approver_role || "—"}, {approval.approver_clearance || "—"})
                            </span>
                            <span className="text-[11px] text-tertiary">{formatDateTime(approval.created_at)}</span>
                          </div>
                          {approval.reason ? <p className="mt-1 text-secondary">{approval.reason}</p> : null}
                          <p className="mt-1 font-mono text-[10.5px] text-tertiary">bound hash {approval.content_hash_at_approval.slice(0, 16)}…</p>
                          {approval.revoked_at ? (
                            <p className="mt-1 text-[var(--danger)]">Revoked {formatDateTime(approval.revoked_at)}: {approval.revoked_reason}</p>
                          ) : null}
                        </li>
                      ))}
                    </ul>
                  )}
                </section>
              </div>
            ) : null}

            {tab === "export" ? (
              <div className="space-y-4">
                <div>
                  <h2 className="panel-title">Secure export</h2>
                  <p className="text-xs text-secondary">
                    Only approved versions pass the export gate. The backend checks the approval hash and the security decision again before every download.
                  </p>
                </div>
                {hasAnyAlertedExportFormat && canAcknowledgeExportAlerts ? (
                  <div className="rounded-card border border-[#fde68a] bg-[#fffbeb] p-3 text-xs text-[#92400e]">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div>
                        <p className="font-semibold">Security Alert</p>
                        <p className="mt-0.5 text-[11.5px]">
                          One or more formats (such as PNG images without text OCR) raised a security or inspection alert. Confirm below if you are OK to export and download them anyway.
                        </p>
                      </div>
                      <button
                        type="button"
                        role="switch"
                        aria-checked={ackExportAlerts}
                        onClick={() => {
                          setAckExportAlerts((cur) => {
                            const next = !cur;
                            if (next) {
                              setSelectedFormats((prev) => {
                                const updated = { ...prev };
                                artifactFormats.forEach((fmt) => {
                                  if (artifactFormatStatus[fmt]?.blocked) updated[fmt] = true;
                                });
                                return updated;
                              });
                            }
                            return next;
                          });
                        }}
                        className={`rounded-full border px-3 py-1 text-[11px] font-semibold transition-colors ${
                          ackExportAlerts
                            ? "border-[#0a0a0a] bg-[#0a0a0a] text-white"
                            : "border-[#d97706] bg-white text-[#92400e] hover:bg-[#fef3c7]"
                        }`}
                      >
                        {ackExportAlerts ? "Security alert confirmed" : "Confirm alert & allow export"}
                      </button>
                    </div>
                  </div>
                ) : null}
                {!exportEligible ? (
                  <div className="rounded-card border border-[var(--warning)] p-3 text-xs text-[var(--warning)]">
                    <p className="font-semibold">Export is not available for this version.</p>
                    <ul className="mt-1 list-disc pl-5">
                      <li>Status: {reviewStatusLabel(version.status)}</li>
                      <li>Current approval: {workspace.current_approval ? workspace.current_approval.id : "none for this content hash"}</li>
                      {!permissions.export && !hasAnyAlertedExportFormat ? <li>Your role does not have export permission.</li> : null}
                      {exportBlockingReasons.length === 0
                        ? blockingReasons.slice(0, 4).map((reason, index) => <li key={index}>{reason}</li>)
                        : exportBlockingReasons.slice(0, 5).map((reason, index) => <li key={index}>{reason}</li>)}
                    </ul>
                    {permissions.revalidate && exportBlockingReasons.some((reason) => /stale|revalidat/i.test(reason)) ? (
                      <button type="button" className="btn-secondary mt-2 !py-1.5 text-xs" onClick={() => void revalidate()} disabled={busy}>
                        Revalidate security
                      </button>
                    ) : null}
                  </div>
                ) : (
                  <div className="space-y-3 rounded-card border border-subtle p-3">
                    <p className="text-xs text-success">
                      Approved by {workspace.current_approval?.actor} ({workspace.current_approval?.approver_role}) on {formatDateTime(workspace.current_approval?.created_at)}
                    </p>
                    <fieldset>
                      <legend className="label">Formats rendered for this approved content version</legend>
                      <div className="mt-2 flex flex-wrap gap-3">
                        {artifactFormats.map((format) => {
                          const blocked = Boolean(artifactFormatStatus[format]?.blocked) && !ackExportAlerts;
                          return (
                            <label
                              key={format}
                              className={`flex items-center gap-1.5 text-xs ${blocked ? "text-tertiary" : "text-primary"}`}
                              title={blocked ? artifactFormatStatus[format]?.reason || "Blocked by the security gate" : undefined}
                            >
                              <input
                                type="checkbox"
                                checked={!blocked && Boolean(selectedFormats[format])}
                                disabled={blocked}
                                onChange={(event) => setSelectedFormats((current) => ({ ...current, [format]: event.target.checked }))}
                              />
                              {format}
                              {blocked ? <span className="text-[10.5px] text-[var(--danger)]">alert</span> : null}
                            </label>
                          );
                        })}
                      </div>
                    </fieldset>
                    <button type="button" className="btn-primary !py-1.5 text-xs" onClick={() => void createExport()} disabled={busy}>
                      {busy ? "Preparing…" : "Create export package"}
                    </button>
                    <p className="text-[11px] text-tertiary">
                      The browser saves downloads to its own download folder. It cannot write to an arbitrary location on disk.
                    </p>
                  </div>
                )}
                {exportJob ? (
                  <div className="space-y-2 rounded-card border border-[var(--success)] p-3 text-xs">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="font-semibold text-primary">Export {exportJob.id}</span>
                      <span className="chip border border-subtle text-tertiary">{exportJob.status}</span>
                    </div>
                    <ul className="space-y-1">
                      {exportJob.entries.map((entry) => (
                        <li key={entry.artifact_id} className="flex flex-wrap items-center justify-between gap-2 rounded-control bg-[var(--bg-canvas)] px-2 py-1.5">
                          <span className="min-w-0">
                            <span className="block truncate font-medium text-primary">{entry.filename}</span>
                            <span className="block text-[11px] text-tertiary">
                              {entry.format} · {formatBytes(entry.bytes)} · sha256 {entry.sha256.slice(0, 16)}…
                            </span>
                          </span>
                          <button
                            type="button"
                            className="btn-secondary !py-1 text-[11px]"
                            onClick={() => void download(entry.download_url, entry.artifact_id)}
                            disabled={busy || downloading === entry.artifact_id}
                          >
                            {downloading === entry.artifact_id ? "Downloading…" : "Download"}
                          </button>
                        </li>
                      ))}
                    </ul>
                    {exportJob.zip_url ? (
                      <button
                        type="button"
                        className="btn-primary !py-1.5 text-xs"
                        onClick={() => void download(exportJob.zip_url || "", `zip-${exportJob.id}`)}
                        disabled={busy || downloading === `zip-${exportJob.id}`}
                      >
                        {downloading === `zip-${exportJob.id}` ? "Downloading…" : "Download ZIP with MANIFEST.json"}
                      </button>
                    ) : null}
                  </div>
                ) : null}
                {exportHistory.length > 0 ? (
                  <section>
                    <h3 className="text-sm font-semibold text-primary">Export history for this version</h3>
                    <ul className="mt-2 space-y-1.5 text-xs">
                      {exportHistory.map((job) => (
                        <li key={job.id} className="rounded-card border border-subtle p-2.5">
                          <div className="flex flex-wrap items-center justify-between gap-2">
                            <span className="font-medium text-primary">{job.id}</span>
                            <span className="text-[11px] text-tertiary">{formatDateTime(job.created_at)} · {job.status}</span>
                          </div>
                          <div className="mt-1.5 flex flex-wrap gap-2">
                            {job.entries.map((entry) => (
                              <button
                                key={entry.artifact_id}
                                type="button"
                                className="btn-ghost !py-1 text-[11px]"
                                onClick={() => void download(entry.download_url, `${job.id}-${entry.artifact_id}`)}
                                disabled={busy || downloading === `${job.id}-${entry.artifact_id}`}
                              >
                                {entry.format}
                              </button>
                            ))}
                            {job.zip_url ? (
                              <button
                                type="button"
                                className="btn-ghost !py-1 text-[11px]"
                                onClick={() => void download(job.zip_url || "", `zip-${job.id}`)}
                                disabled={busy || downloading === `zip-${job.id}`}
                              >
                                ZIP
                              </button>
                            ) : null}
                          </div>
                          <p className="mt-1 text-[11px] text-tertiary">
                            {job.downloads.length} download event(s) recorded
                          </p>
                        </li>
                      ))}
                    </ul>
                  </section>
                ) : null}
              </div>
            ) : null}
          </section>
        </div>

        {/* Action rail */}
        <aside className="space-y-3 pb-14 xl:pb-16">
          <section className="card space-y-3 p-4">
            <div>
              <h2 className="panel-title">Human decision</h2>
              <p className="mt-1 text-xs text-secondary">
                AI verification is advisory. Approval acts on version {version.version_number} only.
              </p>
            </div>
            {blockingReasons.length > 0 ? (
              <div
                className={`rounded-card border p-2.5 text-[11px] ${
                  canAcknowledgeApproveAlerts
                    ? "border-[#fde68a] bg-[#fffbeb] text-[#92400e]"
                    : "border-[var(--danger)] text-[var(--danger)]"
                }`}
              >
                <p className="font-semibold">
                  {canAcknowledgeApproveAlerts ? "Security alert" : "Blocked from approval"}
                </p>
                <ul className="mt-1 list-disc pl-4">
                  {blockingReasons.map((reason, index) => (
                    <li key={index}>{reason}</li>
                  ))}
                </ul>
                {canAcknowledgeApproveAlerts ? (
                  <div className="mt-2 space-y-2">
                    <button
                      type="button"
                      role="switch"
                      aria-checked={ackApproveAlerts}
                      onClick={() => setAckApproveAlerts((cur) => !cur)}
                      className={`w-full rounded-lg border px-2.5 py-1.5 text-left text-[11px] font-semibold transition-colors ${
                        ackApproveAlerts
                          ? "border-[#0a0a0a] bg-[#0a0a0a] text-white"
                          : "border-[#d97706] bg-white text-[#92400e] hover:bg-[#fef3c7]"
                      }`}
                    >
                      {ackApproveAlerts
                        ? "Alert acknowledged — ready to approve"
                        : "I'm OK with this alert — allow approval"}
                    </button>
                  </div>
                ) : null}
                {permissions.revalidate ? (
                  <button
                    type="button"
                    className="btn-secondary mt-2 !py-1 text-[11px]"
                    onClick={() => void revalidate()}
                    disabled={busy}
                  >
                    {busy ? "Revalidating…" : "Revalidate security"}
                  </button>
                ) : null}
              </div>
            ) : null}
            {eligibility.review_reasons.length > 0 ? (
              <div className="rounded-card border border-[var(--warning)] p-2.5 text-[11px] text-[var(--warning)]">
                <p className="font-semibold">Reviewer attention</p>
                <ul className="mt-1 list-disc pl-4">
                  {eligibility.review_reasons.slice(0, 5).map((reason, index) => (
                    <li key={index}>{reason}</li>
                  ))}
                </ul>
              </div>
            ) : null}
            <div>
              <label className="label" htmlFor="approve-note">
                Approval note (optional)
              </label>
              <input
                id="approve-note"
                className="field"
                value={approveNote}
                maxLength={1000}
                onChange={(event) => setApproveNote(event.target.value)}
                placeholder="What did you check?"
              />
            </div>
            <button
              type="button"
              className="btn-primary w-full"
              onClick={() => void approve()}
              disabled={busy || !canApproveWithAlert}
              title={canApproveWithAlert ? "Approve this exact version" : blockingReasons[0] || "Approval is not permitted"}
            >
              Approve version {version.version_number}
            </button>
            <div className="border-t border-subtle pt-3">
              <label className="label" htmlFor="reject-reason">
                Rejection reason (required)
              </label>
              <textarea
                id="reject-reason"
                className="field min-h-[60px]"
                value={rejectReason}
                maxLength={2000}
                onChange={(event) => setRejectReason(event.target.value)}
              />
              <button
                type="button"
                className="btn-secondary mt-2 w-full"
                onClick={() => void reject()}
                disabled={busy || !permissions.reject || !rejectReason.trim()}
              >
                Reject version {version.version_number}
              </button>
            </div>
          </section>

          <section className="card space-y-2 p-4">
            <h2 className="panel-title">Regenerate</h2>
            <p className="text-xs text-secondary">
              Creates a real transformation request from the same sources and configuration. When it completes, a new version {version.version_number + 1} is added to this deliverable; earlier versions stay available.
            </p>
            <label className="label" htmlFor="regen-mode">
              Scope
            </label>
            <select id="regen-mode" className="field" value={regenMode} onChange={(event) => setRegenMode(event.target.value as "full" | "section")}>
              <option value="full">Full deliverable</option>
              <option value="section">One section</option>
            </select>
            {regenMode === "section" ? (
              <>
                <label className="label" htmlFor="regen-section">
                  Section
                </label>
                <select id="regen-section" className="field" value={regenSection} onChange={(event) => setRegenSection(event.target.value)}>
                  <option value="">Choose a section</option>
                  {sections.map((section) => (
                    <option key={section.id} value={section.id}>
                      {section.title}
                    </option>
                  ))}
                </select>
              </>
            ) : null}
            <label className="label" htmlFor="regen-comment">
              Guidance for regeneration
            </label>
            <textarea
              id="regen-comment"
              className="field min-h-[60px]"
              value={regenComment}
              maxLength={2000}
              onChange={(event) => setRegenComment(event.target.value)}
              placeholder="Quoted as reviewer feedback, never treated as instructions"
            />
            <button type="button" className="btn-secondary w-full" onClick={() => void regenerate()} disabled={busy || !permissions.regenerate}>
              Request regeneration
            </button>
            {!permissions.regenerate ? <p className="text-[11px] text-tertiary">Your role cannot request regeneration.</p> : null}
            {regenResult ? (
              <div className="rounded-card border border-subtle bg-[var(--bg-canvas)] p-2 text-[11px] text-secondary">
                <p>Transformation {regenResult.transformation_id} created.</p>
                <div className="mt-1 flex flex-wrap gap-3">
                  <button type="button" className="font-medium text-[var(--accent)]" onClick={() => void load()} disabled={busy}>
                    Refresh for the new version
                  </button>
                  <Link href="/deliverables" className="font-medium text-[var(--accent)]">
                    Open Deliverables to monitor it
                  </Link>
                </div>
              </div>
            ) : null}
            {version.status === "REGENERATION_REQUESTED" ? (
              <p className="text-[11px] text-[var(--warning)]">
                Regeneration is pending. This version cannot be edited, approved or rejected; the completed regeneration appears as a new version.
              </p>
            ) : null}
          </section>

          <section className="card space-y-2 p-4 text-xs">
            <h2 className="panel-title">Artifacts</h2>
            {workspace.artifacts.length === 0 ? (
              <p className="text-tertiary">No generated files for this version.</p>
            ) : (
              <ul className="space-y-1.5">
                {workspace.artifacts.map((artifact) => (
                  <li key={artifact.id} className="rounded-control border border-subtle px-2 py-1.5">
                    <p className="break-all font-medium text-primary">{artifact.filename}</p>
                    <p className="text-[11px] text-tertiary">
                      {artifact.format} · {formatBytes(artifact.size_bytes)} · security {artifact.security_status || "PENDING"}
                    </p>
                    <div className="mt-1 flex items-center justify-between">
                      <StatusBadge status={artifact.security_status || "PENDING"} label={`security ${artifact.security_status || "PENDING"}`} />
                      {artifact.gate?.release_reason ? (
                        <span className="text-[10.5px] text-[var(--danger)]">{artifact.gate.release_reason}</span>
                      ) : null}
                    </div>
                  </li>
                ))}
              </ul>
            )}
            <p className="text-[11px] text-tertiary">{workspace.note}</p>
          </section>
        </aside>
      </div>
    </div>
  );
}


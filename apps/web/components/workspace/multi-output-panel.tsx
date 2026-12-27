"use client";

import Link from "next/link";
import { useEffect, useMemo, useRef, useState } from "react";

import { API_BASE, ApiError, api } from "@/lib/api";
import type {
  ArtifactEntry,
  ArtifactPreview,
  TransformationOutput,
  TransformationRequest,
} from "@/lib/deliverable-types";
import { formatBytes, formatDateTime } from "@/lib/format";
import type { ExportJob, ReviewQueueItem, ReviewWorkspaceResponse } from "@/lib/review-types";

import { EmptyState } from "../empty-state";
import { CheckCircleIcon, DownloadIcon, FileIcon, FileTextIcon, ShieldIcon, SparklesIcon } from "../icons";
import { ContentPreview, isAcknowledgeableSecurityReason, ReviewStatusChip } from "../review/content-preview";
import { useToast } from "../toast";
import { MindMapArtifactPreview } from "./mindmap-viewer";
import { FlashcardsArtifactPreview } from "./flashcards-viewer";

const IMAGE_FORMATS = new Set(["png", "jpg", "jpeg", "webp", "svg"]);
const AUDIO_FORMATS = new Set(["wav", "mp3"]);
const VIDEO_FORMATS = new Set(["mp4"]);

interface VersionApprovalInfo {
  versionId: string;
  title: string;
  deliverableId: string;
  status: string;
  versionNumber: number;
  canApproveCleanly: boolean;
  canAcknowledgeAlert: boolean;
  isHardBlocked: boolean;
  blockingReasons: string[];
  reviewReasons: string[];
  isApproved: boolean;
  isAwaitingReview: boolean;
}

export interface MultiOutputPanelProps {
  transformation: TransformationRequest;
  artifacts: ArtifactEntry[];
  reviews: ReviewQueueItem[];
  versionDetails: Record<string, ReviewWorkspaceResponse>;
  previews: Record<string, ArtifactPreview>;
  running: boolean;
  mode: "output" | "review";
  onRefresh: () => Promise<void>;
  onRequestPreview: (artifact: ArtifactEntry) => Promise<void>;
  onRevalidateVersion: (versionId: string) => Promise<void>;
  onDownloadSingle: (artifact: ArtifactEntry, confirmSecurity?: boolean) => Promise<void>;
}

function classifyVersion(
  versionId: string,
  detail: ReviewWorkspaceResponse | undefined,
  reviewItem: ReviewQueueItem | undefined,
  fallbackOutput: TransformationOutput | undefined,
  fallbackArtifact: ArtifactEntry | undefined,
): VersionApprovalInfo {
  const status = detail?.version.status ?? reviewItem?.status ?? "AWAITING_HUMAN_REVIEW";
  const versionNumber = detail?.version.version_number ?? reviewItem?.version_number ?? fallbackArtifact?.version ?? 1;
  const title =
    detail?.version.title ??
    reviewItem?.title ??
    fallbackOutput?.deliverable_name ??
    fallbackArtifact?.filename ??
    versionId;
  const deliverableId =
    detail?.version.deliverable_id ??
    reviewItem?.deliverable_id ??
    fallbackOutput?.deliverable_id ??
    fallbackArtifact?.deliverable_id ??
    "";
  const isApproved = ["APPROVED", "EXPORT_READY", "DOWNLOADED"].includes(status);
  const isAwaitingReview = status === "AWAITING_HUMAN_REVIEW";
  const rawBlocking = detail?.eligibility.blocking_reasons ?? [];
  const blockingReasons = isApproved
    ? (detail?.export_eligibility?.blocking_reasons ?? []).filter(isAcknowledgeableSecurityReason)
    : isAwaitingReview
      ? rawBlocking
      : rawBlocking.filter(isAcknowledgeableSecurityReason);
  const reviewReasons = detail?.eligibility.review_reasons ?? [];
  const permissions = detail?.permissions;
  const isLatest = detail?.version.is_latest ?? true;
  const canApproveCleanly = Boolean(permissions?.approve ?? (!detail && isAwaitingReview));
  const canAcknowledgeAlert = Boolean(
    !canApproveCleanly &&
      isLatest &&
      isAwaitingReview &&
      (permissions?.reject ?? true) &&
      blockingReasons.length > 0 &&
      blockingReasons.every(isAcknowledgeableSecurityReason),
  );
  const isHardBlocked = isAwaitingReview && !canApproveCleanly && !canAcknowledgeAlert && blockingReasons.length > 0;

  return {
    versionId,
    title,
    deliverableId,
    status,
    versionNumber,
    canApproveCleanly,
    canAcknowledgeAlert,
    isHardBlocked,
    blockingReasons,
    reviewReasons,
    isApproved,
    isAwaitingReview,
  };
}

function BinaryArtifactPreview({
  artifact,
  allowSecurityConfirm,
}: {
  artifact: ArtifactEntry;
  allowSecurityConfirm: boolean;
}) {
  const isImage = IMAGE_FORMATS.has(artifact.format.toLowerCase());
  const isAudio = AUDIO_FORMATS.has(artifact.format.toLowerCase());
  const isVideo = VIDEO_FORMATS.has(artifact.format.toLowerCase());
  const isPdf = artifact.format.toLowerCase() === "pdf";
  const isBlocked = Boolean(artifact.security?.release_blocked);
  const [blobUrl, setBlobUrl] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [openPdf, setOpenPdf] = useState(false);
  const [zoomed, setZoomed] = useState(false);

  const shouldAutoLoad = (isImage || isAudio || isVideo) && (!isBlocked || allowSecurityConfirm);

  const fetchBlob = async (confirmSecurity: boolean) => {
    setLoading(true);
    setError(null);
    try {
      const qs = confirmSecurity ? "?confirm_security=1" : "";
      const response = await fetch(`${API_BASE}/artifacts/${encodeURIComponent(artifact.id)}/download${qs}`, {
        credentials: "include",
        cache: "no-store",
      });
      if (!response.ok) {
        let message = `Preview blocked (HTTP ${response.status}).`;
        try {
          const body = await response.json();
          if (body?.detail) message = String(body.detail);
        } catch {
          // ignore non-json error body
        }
        setError(message);
        return;
      }
      const blob = await response.blob();
      const nextUrl = URL.createObjectURL(blob);
      setBlobUrl((prev) => {
        if (prev) URL.revokeObjectURL(prev);
        return nextUrl;
      });
    } catch {
      setError("Could not load file preview.");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (shouldAutoLoad && !blobUrl && !loading) {
      void fetchBlob(allowSecurityConfirm && isBlocked);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [artifact.id, shouldAutoLoad, allowSecurityConfirm]);

  useEffect(() => {
    return () => {
      if (blobUrl) URL.revokeObjectURL(blobUrl);
    };
  }, [blobUrl]);

  if (!isImage && !isPdf && !isAudio && !isVideo) return null;

  return (
    <div className="mt-3 space-y-2">
      {isAudio ? (
        blobUrl ? (
          <div className="rounded-xl border border-subtle bg-white p-2">
            <audio controls preload="metadata" src={blobUrl} className="w-full">
              Your browser cannot play this {artifact.format} file. Use Download.
            </audio>
          </div>
        ) : loading ? (
          <div className="skeleton h-12 w-full rounded-xl" />
        ) : (
          <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-[#fde68a] bg-[#fffbeb] px-3 py-2 text-[12px] text-[#92400e]">
            <span>{error ?? "Audio preview is paused because this file has a security alert."}</span>
            <button
              type="button"
              className="btn-secondary !py-1 text-xs"
              onClick={() => void fetchBlob(true)}
            >
              <FileIcon size={13} /> Load audio preview
            </button>
          </div>
        )
      ) : null}

      {isVideo ? (
        blobUrl ? (
          <div className="rounded-xl border border-subtle bg-white p-2">
            <video controls preload="metadata" src={blobUrl} className="w-full rounded-lg" />
          </div>
        ) : loading ? (
          <div className="skeleton h-48 w-full rounded-xl" />
        ) : (
          <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-[#fde68a] bg-[#fffbeb] px-3 py-2 text-[12px] text-[#92400e]">
            <span>{error ?? "Video preview is paused because this file has a security alert."}</span>
            <button
              type="button"
              className="btn-secondary !py-1 text-xs"
              onClick={() => void fetchBlob(true)}
            >
              <FileIcon size={13} /> Load video preview
            </button>
          </div>
        )
      ) : null}

      {isImage ? (
        blobUrl ? (
          <div className="rounded-xl border border-subtle bg-white p-2">
            <button
              type="button"
              onClick={() => setZoomed((cur) => !cur)}
              className="block w-full text-left"
              title="Click to toggle full-width preview"
            >
              {/* eslint-disable-next-line @next/next/no-img-element */}
              <img
                src={blobUrl}
                alt={artifact.filename}
                className={`mx-auto w-full rounded-lg object-contain transition-all ${zoomed ? "max-h-[760px]" : "max-h-[340px]"}`}
              />
            </button>
          </div>
        ) : loading ? (
          <div className="skeleton h-48 w-full rounded-xl" />
        ) : (
          <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-[#fde68a] bg-[#fffbeb] px-3 py-2 text-[12px] text-[#92400e]">
            <span>{error ?? "Visual preview paused because this file has a security alert."}</span>
            <button
              type="button"
              className="btn-secondary !py-1 text-xs"
              onClick={() => void fetchBlob(true)}
            >
              <FileIcon size={13} /> Load image preview
            </button>
          </div>
        )
      ) : null}

      {isPdf ? (
        <div className="space-y-2">
          <button
            type="button"
            className="btn-secondary !py-1 text-xs"
            onClick={() => {
              const next = !openPdf;
              setOpenPdf(next);
              if (next && !blobUrl && !loading) {
                void fetchBlob(allowSecurityConfirm || isBlocked);
              }
            }}
          >
            <FileIcon size={13} /> {openPdf ? "Hide rendered PDF" : "View rendered PDF"}
          </button>
          {openPdf ? (
            blobUrl ? (
              <iframe
                src={blobUrl}
                title={artifact.filename}
                className="h-[420px] w-full rounded-xl border border-subtle bg-white"
              />
            ) : loading ? (
              <div className="skeleton h-48 w-full rounded-xl" />
            ) : error ? (
              <p className="text-[12px] text-[#92400e]">{error}</p>
            ) : null
          ) : null}
        </div>
      ) : null}
    </div>
  );
}

export function MultiOutputPanel({
  transformation,
  artifacts,
  reviews,
  versionDetails,
  previews,
  running,
  mode,
  onRefresh,
  onRequestPreview,
  onRevalidateVersion,
  onDownloadSingle,
}: MultiOutputPanelProps) {
  const { notify } = useToast();
  const outputs = transformation.outputs ?? [];
  const [selectedIds, setSelectedIds] = useState<string[]>(() => artifacts.map((a) => a.id));
  const [viewMode, setViewMode] = useState<"all" | "single">("all");
  const [focusedId, setFocusedId] = useState<string | null>(() => artifacts[0]?.id ?? null);
  const [ackSecurityAlerts, setAckSecurityAlerts] = useState(false);
  const [approvalNote, setApprovalNote] = useState("");
  const [batchBusy, setBatchBusy] = useState(false);
  const [exportJob, setExportJob] = useState<ExportJob | null>(null);
  const seenArtifactIdsRef = useRef<Set<string>>(new Set());

  // Automatically include newly rendered artifacts in the selection on load/polling.
  useEffect(() => {
    const incoming = artifacts.map((item) => item.id);
    if (incoming.length === 0) return;
    setSelectedIds((current) => {
      const next = new Set(current.filter((id) => incoming.includes(id)));
      for (const id of incoming) {
        if (!seenArtifactIdsRef.current.has(id)) {
          next.add(id);
          seenArtifactIdsRef.current.add(id);
        }
      }
      return Array.from(next);
    });
    setFocusedId((current) => (current && incoming.includes(current) ? current : incoming[0]));
  }, [artifacts]);

  // Trigger text preview fetch for all artifacts visible in "all" mode.
  useEffect(() => {
    if (viewMode === "all") {
      for (const artifact of artifacts) {
        if (!previews[artifact.id]) {
          void onRequestPreview(artifact);
        }
      }
    } else if (focusedId) {
      const target = artifacts.find((item) => item.id === focusedId);
      if (target && !previews[target.id]) {
        void onRequestPreview(target);
      }
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [viewMode, focusedId, artifacts.length]);

  const versionMap = useMemo(() => {
    const reviewByVersion = new Map(reviews.map((item) => [item.version_id, item]));
    const outputByVersion = new Map(
      outputs.filter((o) => o.content_version_id).map((o) => [o.content_version_id as string, o]),
    );
    const map = new Map<string, VersionApprovalInfo>();
    for (const artifact of artifacts) {
      const vid = artifact.content_version_id;
      if (!vid || map.has(vid)) continue;
      map.set(
        vid,
        classifyVersion(vid, versionDetails[vid], reviewByVersion.get(vid), outputByVersion.get(vid), artifact),
      );
    }
    for (const output of outputs) {
      const vid = output.content_version_id;
      if (!vid || map.has(vid)) continue;
      map.set(vid, classifyVersion(vid, versionDetails[vid], reviewByVersion.get(vid), output, undefined));
    }
    return map;
  }, [artifacts, outputs, reviews, versionDetails]);

  const selectedArtifacts = useMemo(
    () => artifacts.filter((item) => selectedIds.includes(item.id)),
    [artifacts, selectedIds],
  );

  const selectedVersions = useMemo(() => {
    const seen = new Set<string>();
    const list: VersionApprovalInfo[] = [];
    for (const artifact of selectedArtifacts) {
      const vid = artifact.content_version_id;
      if (!vid || seen.has(vid)) continue;
      seen.add(vid);
      const info = versionMap.get(vid);
      if (info) list.push(info);
    }
    return list;
  }, [selectedArtifacts, versionMap]);

  const awaitingSelected = useMemo(() => selectedVersions.filter((item) => item.isAwaitingReview), [selectedVersions]);
  const approvedSelected = useMemo(() => selectedVersions.filter((item) => item.isApproved), [selectedVersions]);
  const alertedVersions = useMemo(
    () => selectedVersions.filter((item) => item.canAcknowledgeAlert || item.blockingReasons.length > 0),
    [selectedVersions],
  );
  const blockedArtifacts = useMemo(
    () => selectedArtifacts.filter((item) => Boolean(item.security?.release_blocked)),
    [selectedArtifacts],
  );

  const hasAnySecurityAlert = alertedVersions.length > 0 || blockedArtifacts.length > 0;
  const hardBlockedVersions = useMemo(() => awaitingSelected.filter((item) => item.isHardBlocked), [awaitingSelected]);
  const canApproveAny = awaitingSelected.some(
    (item) => item.canApproveCleanly || (item.canAcknowledgeAlert && ackSecurityAlerts),
  );

  const toggleSelected = (artifactId: string) => {
    setSelectedIds((current) =>
      current.includes(artifactId) ? current.filter((id) => id !== artifactId) : [...current, artifactId],
    );
  };

  const selectAll = () => setSelectedIds(artifacts.map((item) => item.id));
  const clearSelection = () => setSelectedIds([]);

  const approveSingle = async (info: VersionApprovalInfo) => {
    setBatchBusy(true);
    try {
      const useAck = info.canAcknowledgeAlert && ackSecurityAlerts;
      await api.approveReview(info.versionId, approvalNote.trim(), useAck);
      notify(`Approved ${info.title}.`, "success");
      await onRefresh();
    } catch (cause) {
      notify(cause instanceof ApiError ? cause.message : `Could not approve ${info.title}.`, "danger");
    } finally {
      setBatchBusy(false);
    }
  };

  const approveSelected = async () => {
    const targets = awaitingSelected.filter(
      (item) => item.canApproveCleanly || (item.canAcknowledgeAlert && ackSecurityAlerts),
    );
    if (targets.length === 0) {
      if (alertedVersions.length > 0 && !ackSecurityAlerts) {
        notify("Confirm the Security Alert box below to approve outputs with security warnings.", "info");
      }
      return;
    }
    setBatchBusy(true);
    try {
      const results = await Promise.allSettled(
        targets.map((item) =>
          api.approveReview(item.versionId, approvalNote.trim(), item.canAcknowledgeAlert && ackSecurityAlerts),
        ),
      );
      const okCount = results.filter((res) => res.status === "fulfilled").length;
      const failCount = results.length - okCount;
      if (okCount > 0) {
        setApprovalNote("");
        notify(
          failCount === 0
            ? `Approved ${okCount} output(s) simultaneously.`
            : `Approved ${okCount} output(s); ${failCount} failed.`,
          failCount === 0 ? "success" : "danger",
        );
      } else {
        const firstErr = results.find((res): res is PromiseRejectedResult => res.status === "rejected");
        const msg =
          firstErr?.reason instanceof ApiError ? firstErr.reason.message : "Could not approve selected outputs.";
        notify(msg, "danger");
      }
      await onRefresh();
    } finally {
      setBatchBusy(false);
    }
  };

  const exportAllSelected = async () => {
    if (approvedSelected.length === 0) {
      notify("Approve at least one selected output first, or use Download selected files.", "info");
      return;
    }
    setBatchBusy(true);
    try {
      const versionIds = approvedSelected.map((item) => item.versionId);
      const job = await api.createExport(versionIds, undefined, ackSecurityAlerts);
      setExportJob(job);
      if (job.zip_url) {
        const filename = await api.downloadExportFile(job.zip_url);
        notify(`Exported ${approvedSelected.length} output(s) into ${filename}.`, "success");
      } else {
        notify(`Export ready with ${job.entries.length} file(s).`, "success");
      }
      await onRefresh();
    } catch (cause) {
      notify(cause instanceof ApiError ? cause.message : "Batch export failed.", "danger");
    } finally {
      setBatchBusy(false);
    }
  };

  const downloadAllSelectedCopies = async () => {
    if (selectedArtifacts.length === 0) return;
    if (blockedArtifacts.length > 0 && !ackSecurityAlerts) {
      notify("One or more selected files have a security alert. Toggle acknowledgement above to download.", "info");
      return;
    }
    setBatchBusy(true);
    try {
      let count = 0;
      for (const artifact of selectedArtifacts) {
        const needsConfirm = Boolean(artifact.security?.release_blocked) && ackSecurityAlerts;
        await onDownloadSingle(artifact, needsConfirm);
        count += 1;
        if (selectedArtifacts.length > 1) {
          await new Promise((resolve) => window.setTimeout(resolve, 250));
        }
      }
      if (count > 1) {
        notify(`Triggered downloads for ${count} file(s).`, "success");
      }
    } finally {
      setBatchBusy(false);
    }
  };

  const displayedArtifacts =
    viewMode === "all"
      ? artifacts
      : artifacts.filter((item) => item.id === focusedId).slice(0, 1);

  if (artifacts.length === 0) {
    return (
      <section className="panel">
        <EmptyState
          title={running ? "Outputs are still generating" : "No generated artifacts"}
          description={
            running
              ? "Generated deliverables will appear here automatically as each output finishes."
              : "No downloadable files were produced for this transformation."
          }
        />
      </section>
    );
  }

  return (
    <div className="space-y-4">
      {/* Simultaneous multi-output batch control bar */}
      <section className="panel space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="panel-title">
              {mode === "review" ? "Simultaneous review, approval and export" : "All generated outputs"} ({artifacts.length})
            </h2>
            <p className="mt-0.5 text-[12px] text-secondary">
              {selectedArtifacts.length} selected · {awaitingSelected.length} awaiting approval ·{" "}
              {approvedSelected.length} approved
              {hasAnySecurityAlert ? ` · ${Math.max(alertedVersions.length, blockedArtifacts.length)} security alert(s)` : " · security clear"}
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <div className="inline-flex rounded-lg border border-subtle bg-[#fafafa] p-0.5 text-xs">
              <button
                type="button"
                onClick={() => setViewMode("all")}
                className={`rounded-md px-2.5 py-1 font-medium transition-colors ${
                  viewMode === "all" ? "bg-[#0a0a0a] text-white" : "text-secondary hover:text-primary"
                }`}
              >
                All outputs ({artifacts.length})
              </button>
              <button
                type="button"
                onClick={() => setViewMode("single")}
                className={`rounded-md px-2.5 py-1 font-medium transition-colors ${
                  viewMode === "single" ? "bg-[#0a0a0a] text-white" : "text-secondary hover:text-primary"
                }`}
              >
                Single focus
              </button>
            </div>
            <button type="button" className="btn-secondary !py-1.5 text-xs" onClick={selectAll}>
              Select all
            </button>
            {selectedIds.length > 0 ? (
              <button type="button" className="btn-ghost !py-1.5 text-xs" onClick={clearSelection}>
                Clear
              </button>
            ) : null}
          </div>
        </div>

        {hasAnySecurityAlert ? (
          <div
            role="alert"
            className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-[#fde68a] bg-[#fffbeb] px-4 py-3 text-[12.5px] text-[#92400e]"
          >
            <div className="min-w-0 flex-1 space-y-1">
              <p className="flex items-center gap-1.5 font-semibold">
                <ShieldIcon size={14} /> Security Alert on selected outputs
              </p>
              <ul className="list-disc space-y-0.5 pl-4 text-[11.5px]">
                {alertedVersions.map((item) => (
                  <li key={item.versionId}>
                    <span className="font-medium">{item.title}:</span>{" "}
                    {item.blockingReasons.join("; ") || "Requires security acknowledgement before approval."}
                  </li>
                ))}
                {blockedArtifacts
                  .filter((a) => !alertedVersions.some((v) => v.versionId === a.content_version_id))
                  .map((a) => (
                    <li key={a.id}>
                      <span className="font-medium">{a.filename}:</span>{" "}
                      {(a.security?.blocking_reasons as string[] | undefined)?.join("; ") ||
                        "Release blocked until you acknowledge this alert."}
                    </li>
                  ))}
              </ul>
            </div>
            <button
              type="button"
              role="switch"
              aria-checked={ackSecurityAlerts}
              onClick={() => setAckSecurityAlerts((cur) => !cur)}
              className={`shrink-0 rounded-lg border px-3 py-1.5 text-xs font-semibold transition-colors ${
                ackSecurityAlerts
                  ? "border-[#0a0a0a] bg-[#0a0a0a] text-white"
                  : "border-[#d97706] bg-white text-[#92400e] hover:bg-[#fef3c7]"
              }`}
            >
              {ackSecurityAlerts
                ? "Security alerts acknowledged — ready"
                : "I'm OK with these alerts — allow approve & download"}
            </button>
          </div>
        ) : null}

        {hardBlockedVersions.length > 0 ? (
          <p className="text-[12px] text-[#a8434e]">
            {hardBlockedVersions.length} version(s) cannot be approved without resolving permission/policy requirements in their individual review workspace.
          </p>
        ) : null}

        <div className="flex flex-wrap items-end justify-between gap-3 border-t border-subtle pt-3">
          <div className="min-w-[220px] flex-1">
            <label htmlFor="batch-approval-note" className="label">
              Approval note for selected outputs (optional)
            </label>
            <input
              id="batch-approval-note"
              className="field !py-1.5 text-xs"
              maxLength={1000}
              value={approvalNote}
              onChange={(event) => setApprovalNote(event.target.value)}
              placeholder="Checked all selected deliverables and citations…"
            />
          </div>
          <div className="flex flex-wrap items-center gap-2">
            {awaitingSelected.length > 0 ? (
              <button
                type="button"
                className="btn-primary !py-2 text-xs"
                disabled={batchBusy || !canApproveAny}
                onClick={() => void approveSelected()}
                title={
                  canApproveAny
                    ? "Approve all selected outputs in one click"
                    : "Acknowledge the security alert above to enable approval"
                }
              >
                <CheckCircleIcon size={14} />
                {batchBusy ? "Working…" : `Approve all selected (${awaitingSelected.length})`}
              </button>
            ) : null}
            {approvedSelected.length > 0 ? (
              <button
                type="button"
                className="btn-primary !py-2 text-xs"
                disabled={batchBusy}
                onClick={() => void exportAllSelected()}
              >
                <DownloadIcon size={14} />
                Export &amp; download all approved ({approvedSelected.length}) ZIP
              </button>
            ) : null}
            <button
              type="button"
              className="btn-secondary !py-2 text-xs"
              disabled={batchBusy || selectedArtifacts.length === 0}
              onClick={() => void downloadAllSelectedCopies()}
            >
              <DownloadIcon size={14} />
              Download selected files ({selectedArtifacts.length})
            </button>
          </div>
        </div>

        {exportJob ? (
          <div className="rounded-xl border border-[#ccebd9] bg-[#f4fbf7] px-3.5 py-2.5 text-[12px] text-[#175941]">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span className="font-semibold">
                Export bundle ready · {exportJob.entries.length} file(s) · {formatDateTime(exportJob.created_at)}
              </span>
              {exportJob.zip_url ? (
                <button
                  type="button"
                  className="btn-primary !py-1 text-xs"
                  onClick={() => void api.downloadExportFile(exportJob.zip_url as string)}
                >
                  <DownloadIcon size={13} /> Download ZIP again
                </button>
              ) : null}
            </div>
            {exportJob.entries.length > 0 ? (
              <div className="mt-2 flex flex-wrap gap-1.5">
                {exportJob.entries.map((entry) => (
                  <button
                    key={entry.artifact_id}
                    type="button"
                    className="btn-secondary !py-1 text-[11px]"
                    onClick={() => void api.downloadExportFile(entry.download_url)}
                  >
                    <DownloadIcon size={12} /> {entry.filename} ({formatBytes(entry.bytes)})
                  </button>
                ))}
              </div>
            ) : null}
          </div>
        ) : null}
      </section>

      {/* Sidebar checklist + simultaneous / focused output cards */}
      <div className="grid gap-5 xl:grid-cols-[290px_minmax(0,1fr)]">
        <aside className="panel h-fit !p-3">
          <div className="flex items-center justify-between px-2 pt-1">
            <h3 className="panel-title">Generated files ({artifacts.length})</h3>
            <span className="text-[11px] text-tertiary">{selectedIds.length} checked</span>
          </div>
          <ul className="mt-2 space-y-1.5">
            {artifacts.map((artifact) => {
              const checked = selectedIds.includes(artifact.id);
              const vInfo = artifact.content_version_id ? versionMap.get(artifact.content_version_id) : undefined;
              const isFocused = viewMode === "single" && focusedId === artifact.id;
              return (
                <li
                  key={artifact.id}
                  className={`rounded-xl border px-3 py-2.5 transition-colors ${
                    isFocused
                      ? "border-[#0a0a0a] bg-[#fff5f5]"
                      : checked
                        ? "border-[#d4d4d8] bg-[#fafafa]"
                        : "border-transparent bg-white hover:bg-[#fafafa]"
                  }`}
                >
                  <div className="flex items-start gap-2.5">
                    <input
                      type="checkbox"
                      aria-label={`Select ${artifact.filename}`}
                      checked={checked}
                      onChange={() => toggleSelected(artifact.id)}
                      className="mt-1 h-4 w-4 shrink-0 cursor-pointer accent-[#0a0a0a]"
                    />
                    <button
                      type="button"
                      onClick={() => {
                        setFocusedId(artifact.id);
                        if (viewMode === "single") {
                          void onRequestPreview(artifact);
                        } else {
                          document.getElementById(`artifact-card-${artifact.id}`)?.scrollIntoView({
                            behavior: "smooth",
                            block: "nearest",
                          });
                        }
                      }}
                      className="min-w-0 flex-1 text-left"
                    >
                      <span className="flex items-center justify-between gap-2">
                        <span className="truncate text-[12.5px] font-semibold text-primary">
                          {vInfo?.title || artifact.filename}
                        </span>
                        <span className="rounded bg-white px-1.5 py-0.5 text-[10px] font-semibold uppercase text-secondary border border-subtle">
                          {artifact.format}
                        </span>
                      </span>
                      <span className="mt-1 block truncate text-[11px] text-tertiary">
                        {formatBytes(artifact.size_bytes)} · {vInfo ? vInfo.status.replaceAll("_", " ").toLowerCase() : "ready"}
                      </span>
                      {artifact.security?.release_blocked || (vInfo && vInfo.blockingReasons.length > 0) ? (
                        <span className="mt-1 inline-block rounded bg-[#fffbeb] px-1.5 py-0.5 text-[10px] font-medium text-[#92400e]">
                          Security alert
                        </span>
                      ) : vInfo?.isApproved ? (
                        <span className="mt-1 inline-block rounded bg-[#eaf7f1] px-1.5 py-0.5 text-[10px] font-medium text-[#2c9972]">
                          Approved
                        </span>
                      ) : null}
                    </button>
                  </div>
                </li>
              );
            })}
          </ul>
        </aside>

        <div className="space-y-4">
          {displayedArtifacts.map((artifact) => {
            const vId = artifact.content_version_id ?? null;
            const detail = vId ? versionDetails[vId] : undefined;
            const vInfo = vId ? versionMap.get(vId) : undefined;
            const preview = previews[artifact.id];
            const checked = selectedIds.includes(artifact.id);
            const hasAlert = Boolean(artifact.security?.release_blocked) || Boolean(vInfo && vInfo.blockingReasons.length > 0);
            const canApproveThis = Boolean(
              vInfo?.isAwaitingReview && (vInfo.canApproveCleanly || (vInfo.canAcknowledgeAlert && ackSecurityAlerts)),
            );

            return (
              <article
                id={`artifact-card-${artifact.id}`}
                key={artifact.id}
                className={`panel transition-colors ${checked ? "border-[#d4d4d8]" : "opacity-80"}`}
              >
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div className="flex min-w-0 flex-1 items-start gap-3">
                    <input
                      type="checkbox"
                      aria-label={`Include ${artifact.filename} in batch`}
                      checked={checked}
                      onChange={() => toggleSelected(artifact.id)}
                      className="mt-1 h-4 w-4 shrink-0 cursor-pointer accent-[#0a0a0a]"
                    />
                    <div className="min-w-0">
                      <div className="flex flex-wrap items-center gap-2">
                        <h3 className="text-[15px] font-semibold text-primary">
                          {vInfo?.title ?? artifact.filename}
                        </h3>
                        <span className="rounded bg-[#f4f4f5] px-1.5 py-0.5 text-[10px] font-semibold uppercase text-secondary">
                          {artifact.format}
                        </span>
                        {vInfo ? <ReviewStatusChip status={vInfo.status} /> : null}
                        <span
                          className={`chip text-[11px] ${
                            hasAlert ? "bg-[#fffbeb] text-[#92400e]" : "bg-[#eaf7f1] text-[#2c9972]"
                          }`}
                        >
                          {hasAlert
                            ? ackSecurityAlerts
                              ? "Security alert acknowledged"
                              : "Security alert"
                            : "Security passed"}
                        </span>
                      </div>
                      <p className="mt-1 text-[11.5px] text-tertiary">
                        {artifact.filename} · {formatBytes(artifact.size_bytes)} · hash {artifact.content_sha256?.slice(0, 12)}…
                      </p>
                    </div>
                  </div>

                  <div className="flex flex-wrap items-center gap-2">
                    {vInfo?.isAwaitingReview ? (
                      <button
                        type="button"
                        className="btn-primary !py-1.5 text-xs"
                        disabled={batchBusy || !canApproveThis}
                        onClick={() => void approveSingle(vInfo)}
                        title={
                          canApproveThis
                            ? "Approve this output"
                            : "Acknowledge security alerts above to approve"
                        }
                      >
                        <CheckCircleIcon size={14} /> Approve
                      </button>
                    ) : null}
                    <button
                      type="button"
                      className="btn-secondary !py-1.5 text-xs"
                      onClick={() => void onDownloadSingle(artifact, hasAlert && ackSecurityAlerts)}
                    >
                      <DownloadIcon size={14} /> Download
                    </button>
                    {vId ? (
                      <Link href={`/review/${vId}`} className="btn-soft !py-1.5 text-xs">
                        <FileTextIcon size={14} /> Edit &amp; review
                      </Link>
                    ) : null}
                    {vId && (vInfo?.blockingReasons.length ?? 0) > 0 ? (
                      <button
                        type="button"
                        className="btn-ghost !py-1.5 text-xs"
                        onClick={() => void onRevalidateVersion(vId)}
                        disabled={batchBusy}
                      >
                        <SparklesIcon size={13} /> Revalidate
                      </button>
                    ) : null}
                  </div>
                </div>

                {vInfo && vInfo.blockingReasons.length > 0 ? (
                  <p className="mt-2.5 rounded-lg border border-[#fde68a] bg-[#fffbeb] px-3 py-2 text-[11.5px] text-[#92400e]">
                    {vInfo.blockingReasons.join("; ")}
                  </p>
                ) : null}

                {/* Visual preview (PNG/PDF) or interactive mind map + full structured sections preview */}
                {artifact.deliverable_id === "vis.mind_map" ? (
                  <MindMapArtifactPreview artifact={artifact} allowSecurityConfirm={ackSecurityAlerts} />
                ) : artifact.deliverable_id === "vis.flashcards" ? (
                  <FlashcardsArtifactPreview artifact={artifact} allowSecurityConfirm={ackSecurityAlerts} />
                ) : (
                  <>
                    <BinaryArtifactPreview artifact={artifact} allowSecurityConfirm={ackSecurityAlerts} />

                    <div className="mt-3 rounded-xl border border-subtle bg-[#fafafa] p-4">
                      <div className="flex items-center justify-between gap-2">
                        <p className="section-label">Output content preview</p>
                        <Link href={`/outputs/${artifact.id}`} className="link text-[11.5px]">
                          Output details
                        </Link>
                      </div>
                      {detail?.version?.content ? (
                        <div className="mt-3 max-h-[380px] overflow-auto pr-1">
                          <ContentPreview content={detail.version.content} />
                        </div>
                      ) : preview ? (
                        preview.preview_available ? (
                          <pre className="mt-2 max-h-[360px] overflow-auto whitespace-pre-wrap break-words font-sans text-[12.5px] leading-relaxed text-primary">
                            {preview.preview_text}
                          </pre>
                        ) : (
                          <p className="mt-2 text-[12px] text-secondary">
                            Structured sections are loading or unavailable; use Download or View rendered PDF above.
                          </p>
                        )
                      ) : (
                        <div className="skeleton mt-2 h-28 w-full" />
                      )}
                    </div>
                  </>
                )}
              </article>
            );
          })}
        </div>
      </div>
    </div>
  );
}

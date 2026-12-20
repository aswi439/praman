"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useCallback, useEffect, useState } from "react";

import { EmptyState, ErrorState, LoadingState } from "@/components/empty-state";
import { CheckCircleIcon, DownloadIcon, PlusIcon, ShieldIcon } from "@/components/icons";
import { StatusBadge } from "@/components/status-badge";
import { ArtifactBlobPreview } from "@/components/supervisors/portal-widgets";
import { useToast } from "@/components/toast";
import { ApiError, api } from "@/lib/api";
import {
  TERMINAL_TRANSFORMATION_STATUS,
  type ArtifactEntry,
  type TransformationRequest,
} from "@/lib/deliverable-types";
import { formatBytes, formatDateTime } from "@/lib/format";

export default function SupervisorTransformationResultPage() {
  const { id } = useParams<{ id: string }>();
  const { notify } = useToast();

  const [tr, setTr] = useState<TransformationRequest | null>(null);
  const [artifacts, setArtifacts] = useState<ArtifactEntry[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [reviewNote, setReviewNote] = useState("");
  const [submittingReview, setSubmittingReview] = useState(false);

  const load = useCallback(
    async (soft = false) => {
      if (!soft) setLoading(true);
      try {
        const [trRes, artRes] = await Promise.all([
          api.getTransformation(id),
          api.transformationArtifacts(id).catch(() => ({ items: [] as ArtifactEntry[] })),
        ]);
        setTr(trRes);
        setArtifacts(artRes.items);
        setError(null);
      } catch (cause) {
        if (!soft) setError(cause instanceof ApiError ? cause.message : "Could not load transformation.");
      } finally {
        if (!soft) setLoading(false);
      }
    },
    [id],
  );

  useEffect(() => {
    void load();
  }, [load]);

  const running = Boolean(tr && !TERMINAL_TRANSFORMATION_STATUS.includes(tr.status));
  const waitingAdmin = tr?.supervisor_review?.status === "PENDING";

  useEffect(() => {
    if (!running && !waitingAdmin) return;
    const timer = window.setInterval(() => void load(true), running ? 1800 : 5000);
    return () => window.clearInterval(timer);
  }, [running, waitingAdmin, load]);

  const requestAdminReview = async (artifactId?: string, versionId?: string | null) => {
    if (!tr || submittingReview) return;
    setSubmittingReview(true);
    try {
      const res = await api.createSupervisorReview({
        transformation_id: tr.id,
        artifact_id: artifactId ?? artifacts[0]?.id ?? null,
        version_id: versionId ?? artifacts[0]?.content_version_id ?? null,
        request_note: reviewNote.trim(),
      });
      setTr((prev) =>
        prev
          ? {
              ...prev,
              supervisor_review: {
                id: res.request.id,
                status: res.request.status,
                decision_note: res.request.decision_note,
                decided_by: res.request.decided_by,
                decided_at: res.request.decided_at,
                security_reasons: res.request.security_reasons,
              },
            }
          : prev,
      );
      notify("Sent to Admin for security review.", "success");
      await load(true);
    } catch (cause) {
      notify(cause instanceof ApiError ? cause.message : "Could not submit review request.", "danger");
    } finally {
      setSubmittingReview(false);
    }
  };

  const downloadOutput = async (artifact: ArtifactEntry) => {
    try {
      await api.downloadExportFile(`/api/v1/artifacts/${artifact.id}/download`);
      notify(`Downloaded ${artifact.filename}.`, "success");
    } catch (cause) {
      notify(cause instanceof ApiError ? cause.message : "Download blocked until Admin approves.", "danger");
    }
  };

  if (loading && !tr) {
    return (
      <div className="page-shell">
        <LoadingState label="Loading supervisor generation view…" />
      </div>
    );
  }

  if (error || !tr) {
    return (
      <div className="page-shell">
        <ErrorState message={error ?? "Transformation not found."} onRetry={() => void load()} />
        <Link href="/supervisor-portal" className="btn-secondary w-fit">
          Back to Supervisor Dashboard
        </Link>
      </div>
    );
  }

  const review = tr.supervisor_review;

  return (
    <div className="mx-auto flex w-full max-w-[1200px] flex-col gap-5">
      {/* Focused 3-Step Supervisor Strip: Inputs -> Goals -> Generate */}
      <header className="rounded-2xl border-[1.5px] border-[#0a0a0a] bg-white px-5 py-4 shadow-[4px_4px_0_#0a0a0a]">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <p className="font-mono text-[10.5px] uppercase tracking-[0.16em] text-[#fb0000]">
              SUPERVISOR WORKFLOW · INPUTS → GOALS → GENERATE
            </p>
            <h1
              className="mt-1 text-[22px] font-black uppercase leading-tight tracking-[-0.02em] text-[#0a0a0a]"
              style={{ fontFamily: "'Archivo', sans-serif", fontStretch: "72%" }}
            >
              {tr.outputs?.map((o) => o.deliverable_name).filter(Boolean).join(", ") || tr.request_text || tr.id}
            </h1>
            <div className="mt-2 flex flex-wrap items-center gap-2 text-xs text-secondary">
              <StatusBadge status={tr.status} />
              <span>· {tr.source_refs?.source_count ?? 0} input(s)</span>
              <span>· {artifacts.length} generated output(s)</span>
              <span>· Created {formatDateTime(tr.created_at)}</span>
            </div>
          </div>

          <div className="flex flex-wrap gap-2">
            <Link href="/supervisor-portal" className="btn-secondary !py-1.5 text-xs">
              Dashboard
            </Link>
            <Link href="/supervisor-portal/create" className="btn-primary !py-1.5 text-xs">
              <PlusIcon size={14} />
              New Inputs &amp; Goals
            </Link>
          </div>
        </div>

        <ol className="mt-4 grid gap-2 sm:grid-cols-3">
          <li className="flex items-center gap-2.5 rounded-xl border border-[#e4e4e7] bg-[#fafafa] px-3 py-2 text-xs">
            <CheckCircleIcon size={15} className="text-[#15803d]" />
            <span className="font-semibold text-[#0a0a0a]">01 Inputs</span>
            <span className="ml-auto font-mono text-[10.5px] text-tertiary">{tr.source_refs?.source_count ?? 0} ready</span>
          </li>
          <li className="flex items-center gap-2.5 rounded-xl border border-[#e4e4e7] bg-[#fafafa] px-3 py-2 text-xs">
            <CheckCircleIcon size={15} className="text-[#15803d]" />
            <span className="font-semibold text-[#0a0a0a]">02 Goals</span>
            <span className="ml-auto font-mono text-[10.5px] text-tertiary">{tr.config?.audience ?? "MANAGEMENT"}</span>
          </li>
          <li className="flex items-center gap-2.5 rounded-xl border border-[#0a0a0a] bg-[#fff5f5] px-3 py-2 text-xs">
            <ShieldIcon size={15} className="text-[#fb0000]" />
            <span className="font-semibold text-[#0a0a0a]">03 Generate &amp; Export</span>
            <span className="ml-auto font-mono text-[10.5px] text-[#fb0000]">{running ? "RUNNING" : "READY"}</span>
          </li>
        </ol>
      </header>

      {running ? (
        <section className="panel">
          <p className="text-[13px] font-semibold text-[#0a0a0a]">
            Generating deliverable locally ({tr.status.toLowerCase()})…
          </p>
          <div className="mt-2 h-1.5 overflow-hidden rounded-full bg-[#e4e4e7]">
            <div className="h-full w-2/5 animate-pulse rounded-full bg-[#fb0000]" />
          </div>
        </section>
      ) : null}

      {/* Admin Approval Status Banner when a security review was requested */}
      {review ? (
        <section
          className={`rounded-2xl border p-4 ${
            review.status === "APPROVED"
              ? "border-[#bbf7d0] bg-[#f0fdf4] text-[#15803d]"
              : review.status === "REJECTED"
                ? "border-[#fecaca] bg-[#fff1f2] text-[#b91c1c]"
                : "border-[#fed7aa] bg-[#fff7ed] text-[#9a3412]"
          }`}
        >
          <div className="flex flex-wrap items-center justify-between gap-2">
            <p className="text-[13.5px] font-semibold">
              {review.status === "APPROVED"
                ? `Approved by Admin${review.decided_by ? ` (${review.decided_by})` : ""} — direct PDF/output download unlocked.`
                : review.status === "REJECTED"
                  ? `Rejected by Admin${review.decided_by ? ` (${review.decided_by})` : ""}`
                  : "Submitted for Admin Security Review — waiting for Admin approval."}
            </p>
            <span className="font-mono text-[11px] font-semibold uppercase">{review.status}</span>
          </div>
          {review.decision_note ? <p className="mt-1 text-xs">Admin note: {review.decision_note}</p> : null}
        </section>
      ) : null}

      {/* Generated Outputs: Direct Download ONLY if security passed or Admin approved */}
      <section className="space-y-4">
        {artifacts.length === 0 && !running ? (
          <EmptyState
            title="No generated file available"
            description="Start a new Inputs -> Goals -> Generate run if generation failed or produced no artifact."
          />
        ) : (
          artifacts.map((artifact) => {
            const assessment = artifact.supervisor_assessment;
            const needsReview = Boolean(assessment?.needs_admin_review ?? artifact.security?.release_blocked);
            const canDownload = Boolean(
              assessment?.supervisor_can_download ?? (!needsReview || review?.status === "APPROVED"),
            );
            const securityReasons = assessment?.reasons?.length
              ? assessment.reasons
              : [
                  ...(artifact.security?.blocking_reasons ?? []),
                  ...(artifact.security?.review_reasons ?? []),
                ].map(String);

            return (
              <div
                key={artifact.id}
                className="rounded-2xl border border-[#d4d4d8] bg-white p-5 shadow-panel space-y-4"
              >
                <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[#e4e4e7] pb-3">
                  <div>
                    <div className="flex flex-wrap items-center gap-2">
                      <h2 className="text-[15px] font-bold text-[#0a0a0a]">{artifact.filename}</h2>
                      <span className="rounded bg-[#f4f4f5] px-2 py-0.5 font-mono text-[10px] font-semibold uppercase text-[#0a0a0a]">
                        {artifact.format}
                      </span>
                    </div>
                    <p className="mt-1 font-mono text-[11px] text-tertiary">
                      {formatBytes(artifact.size_bytes)} · Security: {assessment?.security_outcome ?? artifact.security_status}
                    </p>
                  </div>

                  {canDownload ? (
                    <button
                      type="button"
                      onClick={() => void downloadOutput(artifact)}
                      className="btn-primary !py-2 text-xs"
                    >
                      <DownloadIcon size={15} />
                      Download {artifact.format.toUpperCase()} Output
                    </button>
                  ) : (
                    <span className="rounded-full border border-[#fecaca] bg-[#fff5f5] px-3 py-1.5 font-mono text-[10.5px] font-semibold uppercase text-[#b91c1c]">
                      Locked · Admin Approval Required
                    </span>
                  )}
                </div>

                {!canDownload ? (
                  <div className="rounded-xl border border-[#fecaca] bg-[#fff5f5] p-4 space-y-3">
                    <div className="flex items-center gap-2 text-[#991b1b]">
                      <ShieldIcon size={16} />
                      <p className="text-[13px] font-semibold">
                        Security reason detected — Admin approval required before PDF/output export
                      </p>
                    </div>
                    {securityReasons.length > 0 ? (
                      <ul className="list-disc space-y-1 pl-5 text-xs text-[#7f1d1d]">
                        {securityReasons.map((reason, idx) => (
                          <li key={idx}>{reason}</li>
                        ))}
                      </ul>
                    ) : null}

                    {review?.status !== "PENDING" ? (
                      <div className="flex flex-col gap-2 pt-1 sm:flex-row sm:items-end">
                        <div className="flex-1">
                          <label className="label text-[#991b1b]" htmlFor={`req-note-${artifact.id}`}>
                            Note for Admin (optional)
                          </label>
                          <input
                            id={`req-note-${artifact.id}`}
                            type="text"
                            className="field mt-1 bg-white"
                            value={reviewNote}
                            onChange={(e) => setReviewNote(e.target.value)}
                            placeholder="Explain business need or confirm intended recipient…"
                          />
                        </div>
                        <button
                          type="button"
                          onClick={() => void requestAdminReview(artifact.id, artifact.content_version_id)}
                          disabled={submittingReview}
                          className="btn h-[40px] shrink-0 border border-[#fb0000] bg-[#fb0000] px-4 text-xs font-semibold text-white hover:bg-[#0a0a0a] hover:border-[#0a0a0a] disabled:opacity-60"
                        >
                          <ShieldIcon size={14} />
                          {submittingReview ? "Sending…" : "Send to Admin for Review"}
                        </button>
                      </div>
                    ) : (
                      <p className="font-mono text-[11px] font-semibold text-[#9a3412]">
                        Request {review.id} is queued in the Admin Supervisor Hub. Download unlocks here automatically once approved.
                      </p>
                    )}
                  </div>
                ) : null}

                <ArtifactBlobPreview
                  artifact={artifact}
                  lockedMessage={
                    canDownload
                      ? null
                      : "Preview & download are locked because a security check flagged this output. Request Admin review above."
                  }
                />
              </div>
            );
          })
        )}
      </section>
    </div>
  );
}

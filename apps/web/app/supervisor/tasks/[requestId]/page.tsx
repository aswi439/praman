"use client";

import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";

import { EmptyState, ErrorState, LoadingState } from "@/components/empty-state";
import { ArrowRightIcon, CheckCircleIcon, ShieldIcon } from "@/components/icons";
import { ContentPreview } from "@/components/review/content-preview";
import { ArtifactBlobPreview } from "@/components/supervisors/portal-widgets";
import { useToast } from "@/components/toast";
import { ApiError, api } from "@/lib/api";
import type { ArtifactEntry } from "@/lib/deliverable-types";
import { formatBytes, formatDateTime } from "@/lib/format";
import type { SupervisorReviewDetail } from "@/lib/types";

export default function AdminSupervisorTaskReviewPage() {
  const { requestId } = useParams<{ requestId: string }>();
  const router = useRouter();
  const { notify } = useToast();

  const [detail, setDetail] = useState<SupervisorReviewDetail | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [note, setNote] = useState("");
  const [rejectReason, setRejectReason] = useState("");
  const [rejectOpen, setRejectOpen] = useState(false);
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const res = await api.getSupervisorReview(requestId);
      setDetail(res);
      setError(null);
    } catch (cause) {
      setError(cause instanceof ApiError ? cause.message : "Could not load supervisor review request.");
    } finally {
      setLoading(false);
    }
  }, [requestId]);

  useEffect(() => {
    void load();
  }, [load]);

  const handleApprove = async () => {
    if (!detail || busy) return;
    setBusy(true);
    try {
      const res = await api.approveSupervisorReview(detail.request.id, note.trim());
      setDetail((prev) => (prev ? { ...prev, request: res.request } : prev));
      notify("Approved! Supervisor can now generate/download the PDF or output.", "success");
    } catch (cause) {
      notify(cause instanceof ApiError ? cause.message : "Approval failed.", "danger");
    } finally {
      setBusy(false);
    }
  };

  const handleReject = async () => {
    if (!detail || busy || !rejectReason.trim()) return;
    setBusy(true);
    try {
      const res = await api.rejectSupervisorReview(detail.request.id, rejectReason.trim());
      setDetail((prev) => (prev ? { ...prev, request: res.request } : prev));
      setRejectOpen(false);
      notify("Supervisor request rejected.", "info");
    } catch (cause) {
      notify(cause instanceof ApiError ? cause.message : "Rejection failed.", "danger");
    } finally {
      setBusy(false);
    }
  };

  if (loading && !detail) {
    return (
      <div className="page-shell">
        <LoadingState label="Loading supervisor task and transformation review…" />
      </div>
    );
  }

  if (error || !detail) {
    return (
      <div className="page-shell">
        <ErrorState message={error ?? "Review request not found."} onRetry={() => void load()} />
        <Link href="/supervisor" className="btn-secondary w-fit">
          Back to Supervisor Hub
        </Link>
      </div>
    );
  }

  const req = detail.request;
  const tr = detail.transformation as Record<string, unknown> | null;
  const artifacts = (detail.artifacts ?? []) as unknown as ArtifactEntry[];
  const statusBadge =
    req.status === "APPROVED"
      ? "border-[#bbf7d0] bg-[#f0fdf4] text-[#15803d]"
      : req.status === "REJECTED"
        ? "border-[#fecaca] bg-[#fff1f2] text-[#b91c1c]"
        : "border-[#fed7aa] bg-[#fff7ed] text-[#c2410c]";

  return (
    <div className="mx-auto flex w-full max-w-[1440px] flex-col gap-5">
      {/* Header Banner */}
      <header className="rounded-2xl border-[1.5px] border-[#0a0a0a] bg-white px-5 py-4 shadow-[4px_4px_0_#0a0a0a]">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <p className="font-mono text-[10.5px] uppercase tracking-[0.14em] text-[#fb0000]">
              SUPERVISOR TASK &amp; TRANSFORMATION REVIEW · {req.id}
            </p>
            <h1
              className="mt-1 text-[24px] font-black uppercase leading-tight tracking-[-0.025em] text-[#0a0a0a]"
              style={{ fontFamily: "'Archivo', sans-serif", fontStretch: "72%" }}
            >
              {req.deliverable_name}
            </h1>
            <p className="mt-1 font-mono text-xs text-secondary">
              Requested by <strong className="text-[#0a0a0a]">{req.supervisor_name}</strong> ({req.supervisor_emp_id} · @
              {req.supervisor_user_id}) · Project: <strong className="text-[#0a0a0a]">{req.project_name}</strong> ·{" "}
              {formatDateTime(req.created_at)}
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <span className={`rounded-full border px-3 py-1 font-mono text-[11px] font-semibold uppercase ${statusBadge}`}>
              {req.status}
            </span>
            <Link href="/supervisor" className="btn-secondary !py-1.5 text-xs">
              Back to Supervisor Hub
            </Link>
          </div>
        </div>
      </header>

      <div className="grid gap-5 lg:grid-cols-[minmax(0,1fr)_360px]">
        {/* Main Depth Column: Security Reasons, Goal/Inputs, Artifacts & Previews */}
        <div className="flex min-w-0 flex-col gap-5">
          {/* Security Findings & Reasons */}
          <section className="rounded-2xl border border-[#fecaca] bg-[#fff5f5] p-5">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                <ShieldIcon size={18} className="text-[#fb0000]" />
                <h2 className="panel-title !text-[16px] text-[#991b1b]">Security Reason &amp; Gate Checks</h2>
              </div>
              <span className="rounded-full bg-[#fb0000] px-2.5 py-0.5 font-mono text-[10px] font-semibold uppercase text-white">
                Outcome: {req.security_outcome}
              </span>
            </div>

            {req.security_reasons.length > 0 ? (
              <ul className="mt-3 list-disc space-y-1.5 pl-5 text-[13px] font-medium text-[#7f1d1d]">
                {req.security_reasons.map((reason, idx) => (
                  <li key={idx}>{reason}</li>
                ))}
              </ul>
            ) : (
              <p className="mt-2 text-xs text-[#7f1d1d]">No blocking reason string was attached.</p>
            )}

            {req.request_note ? (
              <div className="mt-3 rounded-xl border border-[#fecaca] bg-white px-3.5 py-2.5 text-xs text-[#0a0a0a]">
                <span className="font-mono text-[10px] font-semibold uppercase tracking-wider text-tertiary">
                  Supervisor Note:
                </span>{" "}
                {req.request_note}
              </div>
            ) : null}
          </section>

          {/* Task Objective, Inputs & Configuration */}
          <section className="panel">
            <h2 className="panel-title !text-[16px]">Transformation Inputs &amp; Goals</h2>
            <div className="mt-3 grid gap-3 sm:grid-cols-2">
              <div className="rounded-xl border border-[#e4e4e7] bg-[#fafafa] p-3">
                <p className="font-mono text-[10px] uppercase tracking-wider text-tertiary">Goal / Prompt</p>
                <p className="mt-1 text-[13px] text-[#0a0a0a]">
                  {String(tr?.request_text || detail.task?.objective || detail.task?.title || "—")}
                </p>
              </div>
              <div className="rounded-xl border border-[#e4e4e7] bg-[#fafafa] p-3">
                <p className="font-mono text-[10px] uppercase tracking-wider text-tertiary">Configuration</p>
                <p className="mt-1 font-mono text-xs text-secondary">
                  Audience: {detail.task?.audience || "MANAGEMENT"} · Tone: {detail.task?.tone || "professional"} · Style:{" "}
                  {detail.task?.style || "neutral"}
                </p>
              </div>
            </div>

            <div className="mt-4">
              <p className="font-mono text-[10.5px] font-semibold uppercase tracking-wider text-secondary">
                Submitted Sources ({detail.sources.length})
              </p>
              {detail.sources.length === 0 ? (
                <p className="mt-1 text-xs text-tertiary">No file/URL inputs attached (prompt-driven run).</p>
              ) : (
                <ul className="mt-2 grid gap-2 sm:grid-cols-2">
                  {detail.sources.map((src) => (
                    <li key={src.id} className="rounded-xl border border-[#e4e4e7] bg-[#fafafa] px-3 py-2 text-xs">
                      <p className="font-semibold text-[#0a0a0a]">{src.original_filename || src.source_name}</p>
                      <p className="mt-0.5 font-mono text-[10.5px] text-tertiary">
                        {src.source_type.toUpperCase()} · {src.word_count} words · {src.status}
                      </p>
                    </li>
                  ))}
                </ul>
              )}
            </div>
          </section>

          {/* Artifacts & Full Previews */}
          <section className="panel space-y-4">
            <h2 className="panel-title !text-[16px]">Generated Outputs &amp; Artifact Previews ({artifacts.length})</h2>
            {artifacts.length === 0 ? (
              <EmptyState title="No artifacts generated" description="No rendered output files exist for this request." />
            ) : (
              artifacts.map((art) => {
                const checks = Array.isArray(art.security?.checks)
                  ? (art.security.checks as { name?: string; status?: string; detail?: string }[])
                  : [];
                return (
                  <div key={art.id} className="rounded-xl border border-[#e4e4e7] bg-[#fafafa] p-4 space-y-3">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div>
                        <p className="text-[13.5px] font-semibold text-[#0a0a0a]">{art.filename}</p>
                        <p className="font-mono text-[11px] text-tertiary">
                          {art.format.toUpperCase()} · {formatBytes(art.size_bytes)} · Security:{" "}
                          {art.security?.outcome ?? art.security_status}
                        </p>
                      </div>
                      <button
                        type="button"
                        onClick={() => void api.downloadExportFile(`/api/v1/artifacts/${art.id}/download?confirm_security=1`)}
                        className="btn-secondary !py-1.5 text-xs"
                      >
                        Inspect Download Copy
                      </button>
                    </div>

                    {checks.length > 0 ? (
                      <div className="grid gap-1.5 sm:grid-cols-2">
                        {checks.map((chk, idx) => (
                          <div
                            key={idx}
                            className={`rounded-lg border px-2.5 py-1.5 text-[11px] ${
                              chk.status === "passed"
                                ? "border-[#e4e4e7] bg-white text-secondary"
                                : "border-[#fecaca] bg-[#fff5f5] text-[#991b1b]"
                            }`}
                          >
                            <span className="font-mono font-semibold uppercase">{chk.name}:</span> {chk.status}
                            {chk.detail ? ` — ${chk.detail}` : ""}
                          </div>
                        ))}
                      </div>
                    ) : null}

                    <ArtifactBlobPreview artifact={art} confirmSecurity />
                  </div>
                );
              })
            )}
          </section>

          {/* Structured Content Versions */}
          {detail.versions.length > 0 ? (
            <section className="panel space-y-3">
              <h2 className="panel-title !text-[16px]">Generated Structured Content</h2>
              {detail.versions.map((ver) => (
                <div key={ver.version_id} className="rounded-xl border border-[#e4e4e7] bg-[#fafafa] p-4">
                  <p className="mb-2 font-mono text-[11px] font-semibold uppercase text-secondary">
                    {ver.deliverable_title} · v{ver.version_number} · Status: {ver.status}
                  </p>
                  <ContentPreview content={ver.content} />
                </div>
              ))}
            </section>
          ) : null}
        </div>

        {/* Right Decision Sticky Box */}
        <aside className="flex flex-col gap-4">
          <div className="sticky top-20 rounded-2xl border-[1.5px] border-[#0a0a0a] bg-white p-5 shadow-[4px_4px_0_#0a0a0a]">
            <p className="font-mono text-[10.5px] font-semibold uppercase tracking-[0.16em] text-[#fb0000]">
              ADMIN SECURITY DECISION
            </p>
            <h2 className="panel-title mt-1 !text-[18px]">Review &amp; Approve</h2>
            <p className="mt-2 text-[12.5px] leading-relaxed text-secondary">
              Once you approve this request, <strong>{req.supervisor_name}</strong> ({req.supervisor_emp_id}) can
              immediately download/generate the PDF or output in the Supervisor Portal.
            </p>

            {req.status === "APPROVED" ? (
              <div className="mt-4 space-y-3 rounded-xl border border-[#bbf7d0] bg-[#f0fdf4] p-3.5 text-xs text-[#15803d]">
                <div className="flex items-center gap-2 font-semibold">
                  <CheckCircleIcon size={16} />
                  Approved for Supervisor Release
                </div>
                {req.decided_by ? <p>Approved by: {req.decided_by}</p> : null}
                {req.decision_note ? <p>Note: {req.decision_note}</p> : null}
                <button
                  type="button"
                  onClick={() => router.push("/supervisor")}
                  className="btn-primary mt-2 w-full text-xs"
                >
                  Done · Return to Supervisor Hub
                  <ArrowRightIcon size={14} />
                </button>
              </div>
            ) : req.status === "REJECTED" ? (
              <div className="mt-4 space-y-2 rounded-xl border border-[#fecaca] bg-[#fff1f2] p-3.5 text-xs text-[#b91c1c]">
                <p className="font-semibold">Request Rejected</p>
                {req.decision_note ? <p>Reason: {req.decision_note}</p> : null}
                <Link href="/supervisor" className="btn-secondary mt-2 w-full text-xs">
                  Return to Supervisor Hub
                </Link>
              </div>
            ) : (
              <div className="mt-4 space-y-3">
                <div>
                  <label className="label" htmlFor="admin-approve-note">
                    Approval Note (optional)
                  </label>
                  <textarea
                    id="admin-approve-note"
                    className="field min-h-[76px]"
                    value={note}
                    onChange={(e) => setNote(e.target.value)}
                    placeholder="Record reason for granting exception or approval…"
                  />
                </div>

                <button
                  type="button"
                  onClick={() => void handleApprove()}
                  disabled={busy}
                  className="btn-primary w-full !py-2.5"
                >
                  <CheckCircleIcon size={16} />
                  {busy ? "Approving…" : "Approve & Unlock Supervisor Export"}
                </button>

                {!rejectOpen ? (
                  <button
                    type="button"
                    onClick={() => setRejectOpen(true)}
                    className="btn-soft w-full text-xs"
                  >
                    Reject Request
                  </button>
                ) : (
                  <div className="space-y-2 rounded-xl border border-[#fecaca] bg-[#fff5f5] p-3">
                    <label className="label text-[#991b1b]" htmlFor="admin-reject-reason">
                      Rejection Reason
                    </label>
                    <textarea
                      id="admin-reject-reason"
                      className="field min-h-[60px]"
                      value={rejectReason}
                      onChange={(e) => setRejectReason(e.target.value)}
                      placeholder="Explain why export stays blocked…"
                    />
                    <div className="flex gap-2">
                      <button
                        type="button"
                        onClick={() => void handleReject()}
                        disabled={busy || !rejectReason.trim()}
                        className="btn flex-1 bg-[#fb0000] text-xs font-semibold text-white hover:bg-[#dc2626] disabled:opacity-50"
                      >
                        Confirm Reject
                      </button>
                      <button
                        type="button"
                        onClick={() => setRejectOpen(false)}
                        className="btn-secondary text-xs"
                      >
                        Cancel
                      </button>
                    </div>
                  </div>
                )}
              </div>
            )}
          </div>
        </aside>
      </div>
    </div>
  );
}

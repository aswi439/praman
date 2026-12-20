"use client";

import Link from "next/link";
import { useCallback, useEffect, useMemo, useState } from "react";

import { ApiError, api } from "@/lib/api";
import type { CesClaim, CesContradiction, CesEvidence, CesSummary } from "@/lib/ces-types";
import type {
  ArtifactEntry,
  ArtifactPreview,
  TransformationOutput,
  TransformationRequest,
} from "@/lib/deliverable-types";
import { TERMINAL_TRANSFORMATION_STATUS } from "@/lib/deliverable-types";
import { formatBytes, formatDateTime } from "@/lib/format";
import type { ReviewQueueItem, ReviewWorkspaceResponse } from "@/lib/review-types";
import type { IngestionSource, Task, TaskUnderstanding } from "@/lib/types";

import { useAskDynamism } from "../assistant/ask-dynamism";
import { EmptyState, ErrorState, LoadingState } from "../empty-state";
import {
  ArrowRightIcon,
  CheckCircleIcon,
  ChevronIcon,
  ClockIcon,
  SparklesIcon,
} from "../icons";
import { StatusBadge } from "../status-badge";
import { useToast } from "../toast";
import { MultiOutputPanel } from "./multi-output-panel";

type TabId = "overview" | "sources" | "output" | "evidence" | "validation" | "review";

const TABS: { id: TabId; label: string }[] = [
  { id: "overview", label: "Overview" },
  { id: "sources", label: "Sources" },
  { id: "output", label: "Output" },
  { id: "evidence", label: "Evidence" },
  { id: "validation", label: "Validation" },
  { id: "review", label: "Review and export" },
];

function stageLabel(raw: string): string {
  return raw
    .toLowerCase()
    .split("_")
    .map((part) => part.charAt(0).toUpperCase() + part.slice(1))
    .join(" ");
}

export function TransformationWorkspace({ id, initialTab = "overview" }: { id: string; initialTab?: TabId }) {
  const { notify } = useToast();
  const { setOpen } = useAskDynamism();
  const [tab, setTab] = useState<TabId>(initialTab);
  const [transformation, setTransformation] = useState<TransformationRequest | null>(null);
  const [task, setTask] = useState<Task | null>(null);
  const [sources, setSources] = useState<IngestionSource[]>([]);
  const [understanding, setUnderstanding] = useState<TaskUnderstanding | null>(null);
  const [ces, setCes] = useState<CesSummary | null>(null);
  const [claims, setClaims] = useState<CesClaim[]>([]);
  const [evidence, setEvidence] = useState<CesEvidence[]>([]);
  const [contradictions, setContradictions] = useState<CesContradiction[]>([]);
  const [artifacts, setArtifacts] = useState<ArtifactEntry[]>([]);
  const [reviews, setReviews] = useState<ReviewQueueItem[]>([]);
  const [versionDetails, setVersionDetails] = useState<Record<string, ReviewWorkspaceResponse>>({});
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [actionBusy, setActionBusy] = useState(false);
  const [previews, setPreviews] = useState<Record<string, ArtifactPreview>>({});
  const [savedAt, setSavedAt] = useState<Date | null>(null);
  const [downloadAlert, setDownloadAlert] = useState<{ artifact: ArtifactEntry; message: string } | null>(null);

  const load = useCallback(
    async (soft = false) => {
      if (!soft) setLoading(true);
      try {
        const tr = await api.getTransformation(id);
        setTransformation(tr);
        setError(null);
        setSavedAt(new Date());
        const [taskResult, artifactsResult, reviewsResult] = await Promise.allSettled([
          api.getTask(tr.task_id),
          api.transformationArtifacts(id).catch(() => api.listArtifacts({ transformation_id: id, limit: 100 })),
          tr.project_id ? api.reviewQueue({ project_id: tr.project_id, limit: 100 }) : Promise.resolve({ items: [], count: 0 }),
        ]);
        if (taskResult.status === "fulfilled") setTask(taskResult.value);
        const loadedArtifacts = artifactsResult.status === "fulfilled" ? artifactsResult.value.items : [];
        if (artifactsResult.status === "fulfilled") {
          setArtifacts(loadedArtifacts);
        }
        const ownedVersionIds = Array.from(
          new Set(
            [
              ...(tr.outputs ?? []).map((item) => item.content_version_id),
              ...loadedArtifacts.map((item) => item.content_version_id),
            ].filter((vid): vid is string => Boolean(vid)),
          ),
        );
        if (reviewsResult.status === "fulfilled") {
          const byTask = reviewsResult.value.items.filter((item) => item.task_id === tr.task_id);
          setReviews(
            ownedVersionIds.length > 0
              ? byTask.filter((item) => ownedVersionIds.includes(item.version_id))
              : byTask,
          );
        }
        if (ownedVersionIds.length > 0) {
          const detailResults = await Promise.allSettled(ownedVersionIds.map((vid) => api.getReview(vid)));
          const nextDetails: Record<string, ReviewWorkspaceResponse> = {};
          detailResults.forEach((res, idx) => {
            if (res.status === "fulfilled") {
              nextDetails[ownedVersionIds[idx]] = res.value;
            }
          });
          setVersionDetails((prev) => ({ ...prev, ...nextDetails }));
        }
        const [sourcesResult, understandingResult, cesResult, claimsResult, evidenceResult, contradictionResult] =
          await Promise.allSettled([
            api.listSources(tr.task_id),
            api.getTaskUnderstanding(tr.task_id),
            api.getCesSummary(tr.task_id),
            api.listClaims(tr.task_id, { limit: 40 }),
            api.listEvidence(tr.task_id, 30),
            api.listContradictions(tr.task_id),
          ]);
        if (sourcesResult.status === "fulfilled") setSources(sourcesResult.value.items);
        if (understandingResult.status === "fulfilled") setUnderstanding(understandingResult.value);
        if (cesResult.status === "fulfilled") setCes(cesResult.value);
        if (claimsResult.status === "fulfilled") setClaims(claimsResult.value.items);
        if (evidenceResult.status === "fulfilled") setEvidence(evidenceResult.value.items);
        if (contradictionResult.status === "fulfilled") setContradictions(contradictionResult.value.items);
      } catch (cause) {
        if (!soft) setError(cause instanceof ApiError ? cause.message : "Could not load this transformation.");
      } finally {
        if (!soft) setLoading(false);
      }
    },
    [id],
  );

  useEffect(() => {
    void load();
  }, [load]);

  const running = Boolean(transformation && !TERMINAL_TRANSFORMATION_STATUS.includes(transformation.status));
  useEffect(() => {
    if (!running) return;
    const timer = window.setInterval(() => void load(true), 1600);
    return () => window.clearInterval(timer);
  }, [running, load]);

  const outputs: TransformationOutput[] = transformation?.outputs ?? [];
  const uniqueVersionCount = useMemo(() => {
    const ids = new Set<string>();
    outputs.forEach((item) => {
      if (item.content_version_id) ids.add(item.content_version_id);
    });
    artifacts.forEach((item) => {
      if (item.content_version_id) ids.add(item.content_version_id);
    });
    reviews.forEach((item) => {
      if (item.version_id) ids.add(item.version_id);
    });
    return ids.size;
  }, [outputs, artifacts, reviews]);
  const primaryVersion = useMemo(() => {
    if (reviews.length > 0) return reviews[0];
    const withVersion = artifacts.find((item) => item.content_version_id);
    if (!withVersion?.content_version_id) return null;
    return { version_id: withVersion.content_version_id } as ReviewQueueItem;
  }, [reviews, artifacts]);

  const requestPreview = async (artifact: ArtifactEntry) => {
    if (previews[artifact.id]) return;
    try {
      const result = await api.previewArtifact(artifact.id);
      setPreviews((current) => ({ ...current, [artifact.id]: result }));
    } catch {
      // Preview unavailable is shown inside the panel.
    }
  };

  const cancel = async () => {
    if (!transformation) return;
    setActionBusy(true);
    try {
      await api.cancelTransformation(transformation.id);
      notify("Transformation cancelled.", "info");
      await load(true);
    } catch (cause) {
      notify(cause instanceof ApiError ? cause.message : "Could not cancel.", "danger");
    } finally {
      setActionBusy(false);
    }
  };

  const download = async (artifact: ArtifactEntry, confirmSecurity = false) => {
    try {
      const qs = confirmSecurity ? "?confirm_security=1" : "";
      await api.downloadExportFile(`/api/v1/artifacts/${artifact.id}/download${qs}`);
      setDownloadAlert(null);
      notify("Downloaded a review copy.", "success");
    } catch (cause) {
      if (
        !confirmSecurity &&
        cause instanceof ApiError &&
        (cause.code === "SECURITY_GATE_INCOMPLETE" || cause.code === "SECURITY_GATE_BLOCKED" || cause.status === 409)
      ) {
        setDownloadAlert({ artifact, message: cause.message });
        return;
      }
      notify(cause instanceof ApiError ? cause.message : "Download failed.", "danger");
    }
  };

  const revalidate = async (versionId: string) => {
    setActionBusy(true);
    try {
      await api.revalidateReview(versionId);
      notify("Revalidation completed. Checks are updated.", "success");
      await load(true);
    } catch (cause) {
      notify(cause instanceof ApiError ? cause.message : "Revalidation failed.", "danger");
    } finally {
      setActionBusy(false);
    }
  };

  if (loading && !transformation) {
    return (
      <div className="page-shell">
        <LoadingState label="Loading transformation workspace…" />
      </div>
    );
  }

  if (error || !transformation) {
    return (
      <div className="page-shell">
        <ErrorState message={error ?? "This transformation does not exist."} onRetry={() => void load()} />
        <Link href="/tasks" className="btn-secondary w-fit">
          Back to workspace
        </Link>
      </div>
    );
  }

  const title =
    outputs.map((item) => item.deliverable_name).filter(Boolean).join(", ") ||
    transformation.request_text ||
    transformation.id;
  const isDone = TERMINAL_TRANSFORMATION_STATUS.includes(transformation.status);

  return (
    <div className="page-shell">
      <header className="rounded-[16px] border border-subtle bg-white px-5 py-4 shadow-panel">
        <div className="flex flex-col gap-3 lg:flex-row lg:items-center lg:justify-between">
          <div className="min-w-0">
            <div className="flex flex-wrap items-center gap-2 text-[11px] text-tertiary">
              <Link href="/tasks" className="hover:text-primary">Workspace</Link>
              <ChevronIcon size={11} />
              <Link href={`/projects/${transformation.project_id}`} className="hover:text-primary">Project</Link>
              <ChevronIcon size={11} />
              <span className="font-mono">{transformation.id}</span>
            </div>
            <h1 className="mt-1 truncate text-[20px] font-semibold tracking-[-0.01em] text-primary">{title}</h1>
            <div className="mt-1.5 flex flex-wrap items-center gap-2 text-[11.5px] text-secondary">
              <StatusBadge status={transformation.status} />
              <span>·</span>
              <span>{transformation.output_count} output(s)</span>
              <span>·</span>
              <span>{transformation.artifact_count} artifact(s)</span>
              <span>·</span>
              <span className="inline-flex items-center gap-1">
                <CheckCircleIcon size={12} className="text-[#2c9972]" />
                Saved to local database{savedAt ? ` · ${savedAt.toLocaleTimeString()}` : ""}
              </span>
            </div>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <button type="button" className="btn-secondary text-xs" onClick={() => setOpen(true)}>
              <SparklesIcon size={14} /> Ask DYNAMISM
            </button>
            {running ? (
              <button type="button" className="btn-secondary text-xs" onClick={() => void cancel()} disabled={actionBusy}>
                Cancel
              </button>
            ) : null}
            {uniqueVersionCount > 1 ? (
              <button type="button" className="btn-primary text-xs" onClick={() => setTab("review")}>
                Review &amp; approve all ({uniqueVersionCount})
                <ArrowRightIcon size={14} />
              </button>
            ) : primaryVersion ? (
              <Link href={`/review/${primaryVersion.version_id}`} className="btn-primary text-xs">
                {isDone ? "Open editor and review" : "Open review"}
                <ArrowRightIcon size={14} />
              </Link>
            ) : (
              <Link href={`/transformations/${transformation.id}/result`} className="btn-primary text-xs">
                Open result
                <ArrowRightIcon size={14} />
              </Link>
            )}
          </div>
        </div>
        <nav className="mt-4 flex gap-1 overflow-x-auto border-t border-subtle pt-3" aria-label="Transformation sections">
          {TABS.map((item) => (
            <button
              key={item.id}
              type="button"
              onClick={() => setTab(item.id)}
              className={`shrink-0 rounded-lg px-3 py-1.5 text-[12.5px] font-medium transition-colors ${
                tab === item.id ? "bg-[#f4f4f5] text-[#0a0a0a]" : "text-secondary hover:bg-[#fafafa] hover:text-primary"
              }`}
              aria-current={tab === item.id ? "page" : undefined}
            >
              {item.label}
            </button>
          ))}
        </nav>
      </header>

      {downloadAlert ? (
        <div role="alert" className="flex flex-wrap items-center justify-between gap-3 rounded-card border border-[#fde68a] bg-[#fffbeb] px-4 py-3 text-[13px] text-[#92400e]">
          <div>
            <p className="font-semibold">Security Alert · {downloadAlert.artifact.filename}</p>
            <p className="mt-0.5 text-[12px]">{downloadAlert.message}</p>
          </div>
          <div className="flex items-center gap-2">
            <button
              type="button"
              className="btn-primary !py-1.5 text-xs"
              onClick={() => void download(downloadAlert.artifact, true)}
            >
              Confirm &amp; Download
            </button>
            <button
              type="button"
              className="btn-secondary !py-1.5 text-xs"
              onClick={() => setDownloadAlert(null)}
            >
              Cancel
            </button>
          </div>
        </div>
      ) : null}

      {transformation.error_detail ? (
        <div role="alert" className="rounded-card border border-[#f3c9ce] bg-[#fff7f8] px-4 py-3 text-[13px] text-[#a8434e]">
          <span className="font-semibold">{transformation.error_code}: </span>
          {transformation.error_detail}
        </div>
      ) : null}

      {tab === "overview" ? (
        <div className="grid gap-5 xl:grid-cols-[minmax(0,1.5fr)_minmax(0,1fr)]">
          <section className="panel">
            <div className="flex items-center justify-between gap-2">
              <h2 className="panel-title">Execution timeline</h2>
              {running ? (
                <span className="flex items-center gap-1.5 text-[11.5px] font-medium text-[#fb0000]">
                  <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-[#fb0000]" /> Live
                </span>
              ) : null}
            </div>
            {transformation.timeline.length === 0 ? (
              <p className="mt-3 text-[13px] text-secondary">No execution events have been recorded yet.</p>
            ) : (
              <ol className="mt-3.5 space-y-0">
                {transformation.timeline.map((event, index) => (
                  <li key={`${event.status}-${index}`} className="flex gap-3">
                    <div className="flex flex-col items-center">
                      <span className={`mt-1 h-2.5 w-2.5 rounded-full ${index === transformation.timeline.length - 1 ? "bg-[#fb0000]" : "bg-[#d4d4d8]"}`} />
                      {index < transformation.timeline.length - 1 ? <span className="w-px flex-1 bg-[#e4e4e7]" /> : null}
                    </div>
                    <div className="pb-4">
                      <p className="text-[12.5px] font-medium text-primary">{stageLabel(event.status)}</p>
                      <p className="text-[11px] text-tertiary">
                        {formatDateTime(event.at)}
                        {event.detail ? ` · ${event.detail}` : ""}
                      </p>
                    </div>
                  </li>
                ))}
              </ol>
            )}
            {transformation.warnings.length > 0 ? (
              <div className="mt-2 rounded-xl border border-[#f0dcb8] bg-[#fffaf1] p-3">
                <p className="text-[12px] font-semibold text-[#8a6424]">Warnings</p>
                <ul className="mt-1 list-disc space-y-1 pl-4 text-[11.5px] text-[#7b653f]">
                  {transformation.warnings.map((warning) => (
                    <li key={warning}>{warning}</li>
                  ))}
                </ul>
              </div>
            ) : null}
          </section>

          <div className="flex flex-col gap-5">
            <section className="panel">
              <h2 className="panel-title">Planned outputs</h2>
              {outputs.length === 0 ? (
                <p className="mt-2 text-[13px] text-secondary">
                  {running ? "The pipeline is preparing outputs." : "No outputs were created for this transformation."}
                </p>
              ) : (
                <ul className="mt-3 space-y-2.5">
                  {outputs.map((output) => (
                    <li key={output.id} className="rounded-xl border border-subtle bg-[#fafafa] p-3">
                      <div className="flex items-center justify-between gap-2">
                        <p className="text-[13px] font-semibold text-primary">{output.deliverable_name}</p>
                        <StatusBadge status={output.status} />
                      </div>
                      <p className="mt-1 text-[11px] text-tertiary">
                        {output.deliverable_id} · formats {output.requested_formats?.join(", ") || "—"}
                      </p>
                      {output.validation?.valid !== undefined ? (
                        <p className="mt-1 text-[11.5px] text-secondary">
                          Validation: {output.validation.valid ? "passed" : "has issues"}
                        </p>
                      ) : null}
                    </li>
                  ))}
                </ul>
              )}
            </section>
            <section className="rounded-card border border-[#e4e4e7] bg-[#fafafa] p-4">
              <p className="text-[12.5px] font-semibold text-[#0a0a0a]">Next step</p>
              <p className="mt-1 text-[12px] leading-relaxed text-secondary">
                {running
                  ? "Generation is running. You can keep this page open: the timeline updates from real task events."
                  : primaryVersion
                    ? "Inspect the content, evidence and validation. Edit or regenerate if needed, then approve and export."
                    : "Inspect the outputs below. Review actions become available when a version exists."}
              </p>
              <div className="mt-3 flex flex-wrap gap-2">
                <button type="button" className="btn-primary !py-1.5 text-xs" onClick={() => setTab("output")}>
                  Inspect output{outputs.length > 1 ? `s (${outputs.length})` : ""}
                </button>
                {uniqueVersionCount > 1 ? (
                  <button type="button" className="btn-secondary !py-1.5 text-xs" onClick={() => setTab("review")}>
                    Review and approve all
                  </button>
                ) : primaryVersion ? (
                  <Link href={`/review/${primaryVersion.version_id}`} className="btn-secondary !py-1.5 text-xs">
                    Review and approve
                  </Link>
                ) : null}
              </div>
            </section>
            <section className="panel">
              <h2 className="panel-title">Configuration</h2>
              <dl className="mt-2 grid gap-1.5 text-[12px]">
                {Object.entries(transformation.config ?? {}).map(([key, value]) => (
                  <div key={key} className="flex justify-between gap-2">
                    <dt className="text-secondary">{key}</dt>
                    <dd className="text-primary">{String(value)}</dd>
                  </div>
                ))}
              </dl>
            </section>
          </div>
        </div>
      ) : null}

      {tab === "sources" ? (
        <div className="grid gap-5 xl:grid-cols-[minmax(0,1.4fr)_minmax(0,1fr)]">
          <section className="panel">
            <h2 className="panel-title">Sources</h2>
            <p className="mt-1 text-[12.5px] text-secondary">
              Every source is ingested, extracted and traceable to a location.
            </p>
            {sources.length === 0 ? (
              <div className="mt-3">
                <EmptyState title="No sources registered yet" description="Sources appear after the task starts its preparation step." />
              </div>
            ) : (
              <ul className="mt-3 space-y-2">
                {sources.map((source) => (
                  <li key={source.id} className="rounded-xl border border-subtle bg-[#fafafa] p-3">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <Link href={`/documents/${source.id}`} className="min-w-0 text-[13px] font-semibold text-primary hover:underline">
                        <span className="block truncate">{source.source_name}</span>
                      </Link>
                      <StatusBadge status={source.ingestion_status} />
                    </div>
                    <p className="mt-1 text-[11px] text-tertiary">
                      {source.source_type} · {source.detected_format ?? "unknown format"} ·{" "}
                      {source.file_size ? formatBytes(source.file_size) : "no size"} ·{" "}
                      {source.extraction ? `${source.extraction.word_count} words` : "not extracted"}
                    </p>
                    {source.error_detail ? <p className="mt-1 text-[11.5px] text-[#a8434e]">{source.error_detail}</p> : null}
                  </li>
                ))}
              </ul>
            )}
          </section>
          <aside className="flex flex-col gap-5">
            <section className="panel">
              <h2 className="panel-title">Understanding</h2>
              {understanding ? (
                <dl className="mt-3 grid grid-cols-2 gap-2 text-[12.5px]">
                  <div className="rounded-lg bg-[#fafafa] p-2.5">
                    <dt className="text-[11px] text-secondary">Observations</dt>
                    <dd className="mt-0.5 text-[18px] font-semibold text-primary">{understanding.observation_count}</dd>
                  </div>
                  <div className="rounded-lg bg-[#fafafa] p-2.5">
                    <dt className="text-[11px] text-secondary">Sources covered</dt>
                    <dd className="mt-0.5 text-[18px] font-semibold text-primary">
                      {understanding.sources_with_observations}/{understanding.sources_total}
                    </dd>
                  </div>
                </dl>
              ) : (
                <p className="mt-2 text-[12.5px] text-secondary">No understanding summary is available yet.</p>
              )}
              <Link href={`/tasks/${transformation.task_id}`} className="link mt-3 inline-block text-xs font-medium">
                Open full task details
              </Link>
            </section>
            <section className="panel">
              <h2 className="panel-title">Evidence summary</h2>
              {ces ? (
                <ul className="mt-2 space-y-1.5 text-[12.5px] text-secondary">
                  <li className="flex justify-between"><span>Evidence</span><span className="font-medium text-primary">{ces.evidence.total}</span></li>
                  <li className="flex justify-between"><span>Claims</span><span className="font-medium text-primary">{ces.claims.total}</span></li>
                  <li className="flex justify-between"><span>Contradictions</span><span className="font-medium text-primary">{ces.contradictions.total}</span></li>
                  <li className="flex justify-between"><span>Entities</span><span className="font-medium text-primary">{ces.entities.total}</span></li>
                </ul>
              ) : (
                <p className="mt-2 text-[12.5px] text-secondary">No Canonical Evidence State has been built for this task.</p>
              )}
              <button type="button" className="btn-secondary mt-3 !py-1.5 text-xs" onClick={() => setTab("evidence")}>
                Open evidence inspector
              </button>
            </section>
          </aside>
        </div>
      ) : null}

      {tab === "output" ? (
        <MultiOutputPanel
          transformation={transformation}
          artifacts={artifacts}
          reviews={reviews}
          versionDetails={versionDetails}
          previews={previews}
          running={running}
          mode="output"
          onRefresh={() => load(true)}
          onRequestPreview={requestPreview}
          onRevalidateVersion={revalidate}
          onDownloadSingle={download}
        />
      ) : null}

      {tab === "evidence" ? (
        <div className="grid gap-5 xl:grid-cols-[minmax(0,1.3fr)_minmax(0,1fr)]">
          <section className="panel">
            <div className="flex items-center justify-between">
              <h2 className="panel-title">Claims</h2>
              <Link href="/evidence" className="link text-xs font-medium">Open evidence center</Link>
            </div>
            {claims.length === 0 ? (
              <p className="mt-2 text-[13px] text-secondary">No claims exist for this task yet.</p>
            ) : (
              <ul className="mt-3 space-y-2">
                {claims.slice(0, 12).map((claim) => (
                  <li key={claim.id} className="rounded-xl border border-subtle bg-[#fafafa] p-3">
                    <p className="text-[12.5px] leading-relaxed text-primary">{claim.text}</p>
                    <p className="mt-1.5 text-[11px] text-tertiary">
                      {claim.claim_kind} · origin {claim.origin} · classification {claim.classification}
                    </p>
                    <div className="mt-1.5">
                      <StatusBadge status={claim.verification_status} />
                    </div>
                  </li>
                ))}
              </ul>
            )}
          </section>
          <div className="flex flex-col gap-5">
            <section className="panel">
              <h2 className="panel-title">Evidence records</h2>
              {evidence.length === 0 ? (
                <p className="mt-2 text-[13px] text-secondary">No evidence records exist yet.</p>
              ) : (
                <ul className="mt-3 space-y-2">
                  {evidence.slice(0, 10).map((item) => (
                    <li key={item.id} className="rounded-xl border border-subtle p-3">
                      <Link href={`/evidence/${item.id}`} className="text-[12.5px] font-medium text-primary hover:underline">
                        {item.evidence_kind} · {item.modality}
                      </Link>
                      <p className="mt-1 line-clamp-2 text-[11.5px] text-secondary">{item.text}</p>
                    </li>
                  ))}
                </ul>
              )}
            </section>
            <section className="panel">
              <h2 className="panel-title">Contradictions</h2>
              {contradictions.length === 0 ? (
                <p className="mt-2 text-[13px] text-secondary">No contradictions were detected.</p>
              ) : (
                <ul className="mt-2 space-y-2">
                  {contradictions.map((item) => (
                    <li key={item.id} className="rounded-xl border border-[#f0dcb8] bg-[#fffaf1] p-3 text-[12px] text-[#7b653f]">
                      <StatusBadge status={item.status} />
                      <p className="mt-1.5">{item.resolution_rationale || `${item.subject}: ${item.left_value} vs ${item.right_value}`}</p>
                    </li>
                  ))}
                </ul>
              )}
            </section>
          </div>
        </div>
      ) : null}

      {tab === "validation" ? (
        <section className="panel">
          <h2 className="panel-title">Artifact validation and security</h2>
          <p className="mt-1 text-[12.5px] text-secondary">
            Validation checks the generated structure and rendered file. Security checks decide whether release is allowed.
          </p>
          {artifacts.length === 0 ? (
            <div className="mt-3">
              <EmptyState title="No artifacts to validate" description="Validation results appear after artifacts are rendered." />
            </div>
          ) : (
            <ul className="mt-4 space-y-3">
              {artifacts.map((artifact) => {
                const failures = (artifact.validation?.errors ?? []) as unknown[];
                const valid = artifact.validation?.valid;
                const blocked = artifact.security?.release_blocked;
                return (
                  <li key={artifact.id} className="rounded-xl border border-subtle bg-[#fafafa] p-4">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div>
                        <p className="text-[13px] font-semibold text-primary">{artifact.filename}</p>
                        <p className="mt-0.5 text-[11px] text-tertiary">
                          {artifact.deliverable_id} · {artifact.format} · v{artifact.version}
                        </p>
                      </div>
                      <div className="flex flex-wrap items-center gap-2">
                        <span className={`chip ${valid === false ? "bg-[#fff1f2] text-[#a8434e]" : "bg-[#eaf7f1] text-[#2c9972]"}`}>
                          {valid === false ? "Validation failed" : "Validation passed"}
                        </span>
                        <span className={`chip ${blocked ? "bg-[#fff1f2] text-[#a8434e]" : "bg-[#f4f4f5] text-[#0a0a0a]"}`}>
                          Security: {artifact.security?.outcome ?? artifact.security_status ?? "pending"}
                        </span>
                      </div>
                    </div>
                    {failures.length > 0 ? (
                      <ul className="mt-2 list-disc space-y-1 pl-4 text-[11.5px] text-[#a8434e]">
                        {failures.map((failure, index) => (
                          <li key={index}>{typeof failure === "string" ? failure : JSON.stringify(failure)}</li>
                        ))}
                      </ul>
                    ) : null}
                    {Array.isArray(artifact.security?.blocking_reasons) && artifact.security.blocking_reasons.length > 0 ? (
                      <p className="mt-2 text-[11.5px] text-[#a8434e]">
                        Blocking: {(artifact.security.blocking_reasons as string[]).join("; ")}
                      </p>
                    ) : null}
                    <div className="mt-3 flex flex-wrap gap-2">
                      {artifact.content_version_id ? (
                        <>
                          <button
                            type="button"
                            className="btn-secondary !py-1.5 text-xs"
                            onClick={() => void revalidate(artifact.content_version_id as string)}
                            disabled={actionBusy}
                          >
                            Revalidate version
                          </button>
                          <Link href={`/review/${artifact.content_version_id}`} className="btn-soft !py-1.5 text-xs">
                            Open review workspace
                          </Link>
                        </>
                      ) : null}
                      <Link href={`/outputs/${artifact.id}`} className="btn-ghost !py-1.5 text-xs">
                        Output details
                      </Link>
                    </div>
                  </li>
                );
              })}
            </ul>
          )}
        </section>
      ) : null}

      {tab === "review" ? (
        <div className="space-y-5">
          <MultiOutputPanel
            transformation={transformation}
            artifacts={artifacts}
            reviews={reviews}
            versionDetails={versionDetails}
            previews={previews}
            running={running}
            mode="review"
            onRefresh={() => load(true)}
            onRequestPreview={requestPreview}
            onRevalidateVersion={revalidate}
            onDownloadSingle={download}
          />
          <section className="panel flex flex-wrap items-center justify-between gap-3">
            <div>
              <h2 className="panel-title">Approval history</h2>
              <p className="mt-1 text-[12.5px] text-secondary">
                Approved and exported versions are recorded in Control Center. Need section-level rewriting? Use Edit &amp; review on any card above.
              </p>
            </div>
            <div className="flex flex-wrap gap-2">
              <Link href="/approvals" className="btn-secondary !py-1.5 text-xs">Open approvals</Link>
              <Link href="/review" className="btn-ghost !py-1.5 text-xs">Review queue</Link>
            </div>
          </section>
        </div>
      ) : null}
    </div>
  );
}

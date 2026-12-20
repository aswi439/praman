"use client";

import Link from "next/link";
import { useCallback, useEffect, useMemo, useState } from "react";

import { ApiError, api } from "@/lib/api";
import type { ExportJob, ReviewQueueItem } from "@/lib/review-types";
import { reviewStatusLabel } from "@/lib/review-types";
import { formatBytes, formatDateTime } from "@/lib/format";
import type {
  Capabilities,
  Health,
  HardwareProfile,
  MetricsSummary,
  ModelsResponse,
  Registries,
} from "@/lib/types";

import { EmptyState, ErrorState, GapNotice, LoadingState, PageHeader } from "../empty-state";
import { ArrowRightIcon, DownloadIcon } from "../icons";
import { ReviewQueue } from "../review/review-queue";
import { StatusBadge } from "../status-badge";

function asItems(value: unknown): Record<string, unknown>[] {
  if (Array.isArray(value)) return value as Record<string, unknown>[];
  return [];
}

export function ReviewQueuePage() {
  return (
    <div className="page-shell">
      <PageHeader
        eyebrow="CONTROL CENTER"
        title="Review queue"
        description="Generated versions waiting for human review. Inspect content, evidence, verification and security before approval."
      />
      <ReviewQueue />
    </div>
  );
}

export function ApprovalsPage() {
  const [items, setItems] = useState<ReviewQueueItem[]>([]);
  const [exports, setExports] = useState<ExportJob[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [busyId, setBusyId] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const [queue, exportResult] = await Promise.all([
        api.reviewQueue({ limit: 200 }),
        api.listExports({ limit: 50 }).catch(() => ({ items: [], count: 0 })),
      ]);
      setItems(queue.items);
      setExports(exportResult.items);
      setError(null);
    } catch (cause) {
      setError(cause instanceof ApiError ? cause.message : "Could not load approvals.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => { void load(); }, [load]);

  const download = async (exportId: string) => {
    setBusyId(exportId);
    try {
      await api.downloadExportFile(`/api/v1/exports/${exportId}/download`);
    } catch (cause) {
      setError(cause instanceof ApiError ? cause.message : "Download failed.");
    } finally {
      setBusyId(null);
    }
  };

  const approved = items.filter((item) => ["APPROVED", "EXPORT_READY", "DOWNLOADED"].includes(item.status));

  return (
    <div className="page-shell">
      <PageHeader
        eyebrow="CONTROL CENTER"
        title="Approvals"
        description="Approved versions and secure export history. Approval is bound to the exact content hash; edits create a new version."
        actions={<Link href="/review" className="btn-secondary text-xs">Review queue</Link>}
      />
      {error ? <ErrorState message={error} /> : null}
      {loading ? <LoadingState label="Loading approvals…" /> : null}
      {!loading && approved.length === 0 && exports.length === 0 ? (
        <EmptyState title="No approvals yet" description="Approve a reviewed version in the review workspace. Approved versions and exports appear here." />
      ) : null}
      {!loading ? (
        <div className="grid gap-5 xl:grid-cols-[minmax(0,1.3fr)_minmax(0,1fr)]">
          <section className="panel">
            <h2 className="panel-title">Approved versions ({approved.length})</h2>
            {approved.length === 0 ? <p className="mt-2 text-[12.5px] text-secondary">No approved versions in the current queue.</p> : (
              <ul className="mt-3 space-y-2">
                {approved.map((item) => (
                  <li key={item.version_id} className="rounded-xl border border-subtle bg-[#fafafa] p-3">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="min-w-0">
                        <p className="truncate text-[13px] font-semibold text-primary">{item.title}</p>
                        <p className="mt-0.5 text-[11px] text-tertiary">{item.deliverable_id} · v{item.version_number} · {formatDateTime(item.created_at)}</p>
                      </div>
                      <span className="rounded-full bg-[#eaf7f1] px-2.5 py-0.5 text-[11px] font-medium text-[#2c9972]">{reviewStatusLabel(item.status)}</span>
                    </div>
                    <div className="mt-2 flex flex-wrap gap-2">
                      <Link href={`/review/${item.version_id}`} className="btn-soft !py-1.5 text-xs">Open version</Link>
                      {item.approved ? <span className="chip bg-[#fafafa] font-mono text-[10px] text-tertiary">hash {item.content_hash.slice(0, 12)}…</span> : null}
                    </div>
                  </li>
                ))}
              </ul>
            )}
          </section>
          <section className="panel">
            <h2 className="panel-title">Exports ({exports.length})</h2>
            {exports.length === 0 ? <p className="mt-2 text-[12.5px] text-secondary">No export jobs have been created.</p> : (
              <ul className="mt-3 space-y-2">
                {exports.map((job) => (
                  <li key={job.id} className="rounded-xl border border-subtle bg-[#fafafa] p-3">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="text-[12.5px] font-semibold text-primary">{job.id}</span>
                      <StatusBadge status={job.status} />
                    </div>
                    <p className="mt-1 text-[11px] text-tertiary">
                      {job.formats.join(", ")} · {job.entries.length} file(s) · {job.downloads.length} download(s) · {formatDateTime(job.created_at)}
                    </p>
                    <div className="mt-2 flex flex-wrap gap-2">
                      {job.zip_url ? (
                        <button type="button" className="btn-primary !py-1.5 text-xs" onClick={() => void download(job.id)} disabled={busyId === job.id}>
                          <DownloadIcon size={13} /> {busyId === job.id ? "Preparing…" : "Download ZIP"}
                        </button>
                      ) : null}
                      {job.version_ids[0] ? <Link href={`/review/${job.version_ids[0]}`} className="btn-ghost !py-1.5 text-xs">Source version</Link> : null}
                    </div>
                  </li>
                ))}
              </ul>
            )}
          </section>
        </div>
      ) : null}
    </div>
  );
}

function summariseRun(summary: Record<string, unknown>): string {
  const parts: string[] = [];
  const push = (label: string, value: unknown) => {
    if (value === null || value === undefined) return;
    parts.push(`${label}: ${typeof value === "object" ? JSON.stringify(value) : String(value)}`);
  };
  push("scenarios", summary.scenarios_passed !== undefined ? `${String(summary.scenarios_passed)}/${String(summary.scenarios_total)}` : undefined);
  push("dataset checks", summary.dataset_checks_total !== undefined ? `${String(summary.dataset_checks_passed)}/${String(summary.dataset_checks_total)}` : undefined);
  push("samples", summary.samples);
  push("failures", summary.failures);
  push("peak RSS MB", summary.peak_rss_mb);
  push("single runs", summary.single_runs);
  push("multi runs", summary.multi_runs);
  const live = summary.live as Record<string, unknown> | undefined;
  if (live) push("live runs", `${String(live.completed ?? 0)}/${String(live.runs ?? 0)} (p50 ${String(live.p50_ms ?? "—")} ms)`);
  const sequential = summary.sequential as Record<string, unknown> | undefined;
  if (sequential) push("sequential", `${String(sequential.successes ?? 0)}/${String(sequential.runs ?? 0)} ok`);
  const parallel = summary.parallel as Record<string, unknown> | undefined;
  if (parallel) push("parallel", `${String(parallel.successes ?? 0)}/${String(parallel.runs ?? 0)} ok`);
  return parts.join(" · ") || Object.keys(summary).join(", ");
}

export function EvaluationsPage() {
  const [metrics, setMetrics] = useState<MetricsSummary | null>(null);
  const [counts, setCounts] = useState<{ tasks: number; outputs: number; pending: number } | null>(null);
  const [runs, setRuns] = useState<Awaited<ReturnType<typeof api.evaluations>> | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    Promise.all([
      api.metrics(168),
      api.listTasks().catch(() => ({ items: [] })),
      api.listArtifacts({ limit: 1 }).catch(() => ({ count: 0, items: [] })),
      api.reviewQueue({ status: "AWAITING_HUMAN_REVIEW", limit: 1 }).catch(() => ({ count: 0, items: [] })),
      api.evaluations().catch(() => null),
    ])
      .then(([metricsResult, tasksResult, outputsResult, queueResult, runsResult]) => {
        if (!active) return;
        setMetrics(metricsResult);
        setCounts({ tasks: tasksResult.items.length, outputs: outputsResult.count, pending: queueResult.count });
        setRuns(runsResult);
      })
      .catch((cause) => { if (active) setError(cause instanceof ApiError ? cause.message : "Could not load evaluation data."); });
    return () => { active = false; };
  }, []);

  const stages = metrics ? Object.entries(metrics.stages) : [];

  return (
    <div className="page-shell">
      <PageHeader
        eyebrow="CONTROL CENTER"
        title="Evaluations"
        description="Quality and performance signals for the local workspace."
        actions={<Link href="/analytics" className="btn-secondary text-xs">Open analytics</Link>}
      />
      <p className="text-[12px] text-secondary">
        Live runtime metrics, stored benchmark results and workspace counts. Retrieval quality is measured on the
        <Link href="/knowledge/evaluation" className="link mx-1">Retrieval evaluation</Link> page.
      </p>
      {error ? <ErrorState message={error} /> : null}
      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        {[
          ["Requests (7d)", metrics?.requests.request_count ?? "—", metrics ? `p50 ${metrics.requests.p50_ms ?? "—"} ms · p95 ${metrics.requests.p95_ms ?? "—"} ms` : "Loading"],
          ["Server error rate", metrics ? `${(metrics.requests.server_error_rate * 100).toFixed(1)}%` : "—", "Measured over the window"],
          ["Tasks", counts?.tasks ?? "—", "Workspace tasks"],
          ["Pending reviews", counts?.pending ?? "—", `${counts?.outputs ?? 0} generated outputs`],
        ].map(([label, value, hint]) => (
          <div key={String(label)} className="panel !p-4">
            <p className="text-[11px] text-secondary">{label}</p>
            <p className="mt-0.5 text-[21px] font-semibold text-primary">{String(value)}</p>
            <p className="mt-0.5 text-[10.5px] text-tertiary">{String(hint)}</p>
          </div>
        ))}
      </div>
      <section className="panel">
        <h2 className="panel-title">Stage performance</h2>
        {stages.length === 0 ? <p className="mt-2 text-[12.5px] text-secondary">{metrics ? "No stage samples in the selected window." : "Loading…"}</p> : (
          <div className="mt-3 overflow-x-auto">
            <table className="min-w-full text-left text-[12.5px]">
              <thead><tr className="border-b border-subtle text-[11px] uppercase tracking-wide text-tertiary">
                <th className="px-2 py-2 font-medium">Stage</th><th className="px-2 py-2 font-medium">Count</th><th className="px-2 py-2 font-medium">p50</th><th className="px-2 py-2 font-medium">p95</th><th className="px-2 py-2 font-medium">Max</th><th className="px-2 py-2 font-medium">Error rate</th><th className="px-2 py-2" />
              </tr></thead>
              <tbody>
                {stages.map(([stage, value]) => (
                  <tr key={stage} className="border-b border-subtle/70">
                    <td className="px-2 py-2 font-medium text-primary">{stage}</td>
                    <td className="px-2 py-2 text-secondary">{value.count}</td>
                    <td className="px-2 py-2 text-secondary">{value.p50_ms ?? "—"} ms</td>
                    <td className="px-2 py-2 text-secondary">{value.p95_ms ?? "—"} ms</td>
                    <td className="px-2 py-2 text-secondary">{value.max_ms} ms</td>
                    <td className="px-2 py-2 text-secondary">{(value.error_rate * 100).toFixed(1)}%</td>
                    <td className="px-2 py-2 text-right"><Link href={`/evaluations/${encodeURIComponent(stage)}`} className="link text-xs">Details</Link></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
      <section className="panel">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="panel-title">Stored benchmark runs ({runs?.count ?? 0})</h2>
          <span className="text-[11px] text-tertiary">Read from benchmarks/results/*.json</span>
        </div>
        {!runs ? <LoadingState label="Loading stored evaluations…" /> : runs.runs.length === 0 ? (
          <EmptyState title="No stored runs" description="Run a local benchmark script to produce result files." />
        ) : (
          <>
            <div className="mt-3 overflow-x-auto">
              <table className="min-w-full text-left text-[12px]">
                <thead>
                  <tr className="border-b border-subtle text-[11px] uppercase tracking-wide text-tertiary">
                    <th className="px-2 py-2 font-medium">Kind</th>
                    <th className="px-2 py-2 font-medium">Measured</th>
                    <th className="px-2 py-2 font-medium">Recorded at</th>
                    <th className="px-2 py-2 font-medium">File</th>
                  </tr>
                </thead>
                <tbody>
                  {runs.runs.map((run) => (
                    <tr key={run.file} className="border-b border-subtle/70">
                      <td className="px-2 py-2 font-medium text-primary">{run.kind}</td>
                      <td className="px-2 py-2 text-secondary">{summariseRun(run.summary)}</td>
                      <td className="px-2 py-2 text-tertiary">{formatDateTime(run.modified_at)}</td>
                      <td className="px-2 py-2 font-mono text-[10.5px] text-tertiary">{run.file}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <p className="mt-2 text-[11.5px] text-tertiary">{runs.note}</p>
          </>
        )}
      </section>
    </div>
  );
}

export function EvaluationDetail({ id }: { id: string }) {
  const [metrics, setMetrics] = useState<MetricsSummary | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    api.metrics(168).then((m) => { if (active) setMetrics(m); }).catch((cause) => { if (active) setError(cause instanceof ApiError ? cause.message : "Could not load metrics."); });
    return () => { active = false; };
  }, []);

  const stage = metrics?.stages[id];
  return (
    <div className="page-shell">
      <PageHeader eyebrow="CONTROL CENTER — EVALUATION DETAIL" title={id} description="Measured runtime metrics for this processing stage." actions={<Link href="/evaluations" className="btn-secondary text-xs">All evaluations</Link>} />
      <GapNotice title="Evaluation detail availability">
        This is a live metric view, not a stored evaluation run. The backend does not expose evaluation run records or quality scores.
      </GapNotice>
      {error ? <ErrorState message={error} /> : null}
      {!metrics && !error ? <LoadingState label="Loading metrics…" /> : null}
      {metrics && stage ? (
        <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
          {[
            ["Samples", stage.count], ["p50 latency", `${stage.p50_ms ?? "—"} ms`], ["p95 latency", `${stage.p95_ms ?? "—"} ms`], ["Error rate", `${(stage.error_rate * 100).toFixed(1)}%`],
          ].map(([label, value]) => (
            <div key={String(label)} className="panel !p-4">
              <p className="text-[11px] text-secondary">{label}</p>
              <p className="mt-0.5 text-[22px] font-semibold text-primary">{String(value)}</p>
            </div>
          ))}
        </div>
      ) : null}
      {metrics && !stage ? <EmptyState title="No metrics for this ID" description="No stage with this ID exists in the current metrics window. Open Evaluations to see available stages." /> : null}
    </div>
  );
}

export function SecurityCenter() {
  const [meta, setMeta] = useState<Record<string, unknown> | null>(null);
  const [findings, setFindings] = useState<Record<string, unknown>[]>([]);
  const [gates, setGates] = useState<Record<string, unknown>[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    Promise.all([
      api.securityMeta(),
      api.securityFindings({ limit: 50 }).catch(() => ({ items: [] })),
      api.securityGates({ limit: 50 }).catch(() => ({ items: [] })),
    ])
      .then(([metaResult, findingsResult, gatesResult]) => {
        if (!active) return;
        setMeta(metaResult);
        setFindings(asItems(findingsResult.items));
        setGates(asItems(gatesResult.items));
      })
      .catch((cause) => { if (active) setError(cause instanceof ApiError ? cause.message : "Could not load security data."); })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, []);

  return (
    <div className="page-shell">
      <PageHeader
        eyebrow="CONTROL CENTER"
        title="Security center"
        description="Privacy classification, disclosure decisions and release gates. Required checks fail closed."
        actions={
          <>
            <Link href="/security/policies" className="btn-secondary text-xs">Policies</Link>
            <Link href="/security/access" className="btn-secondary text-xs">Access</Link>
            <Link href="/audit" className="btn-secondary text-xs">Audit logs</Link>
          </>
        }
      />
      {error ? <ErrorState message={error} /> : null}
      {loading ? <LoadingState label="Loading security state…" /> : null}
      {meta ? (
        <>
          <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
            {[
              ["Policy version", meta.policy_version],
              ["Findings shown", findings.length],
              ["Gate results shown", gates.length],
              ["Release blocked", gates.filter((gate) => gate.release_blocked).length],
            ].map(([label, value]) => (
              <div key={String(label)} className="panel !p-4">
                <p className="text-[11px] text-secondary">{String(label)}</p>
                <p className="mt-0.5 text-[21px] font-semibold text-primary">{String(value)}</p>
              </div>
            ))}
          </div>
          <div className="grid gap-5 xl:grid-cols-[minmax(0,1.2fr)_minmax(0,1fr)]">
            <section className="panel">
              <h2 className="panel-title">Security findings ({findings.length})</h2>
              {findings.length === 0 ? <p className="mt-2 text-[12.5px] text-secondary">No findings recorded. Values are always masked.</p> : (
                <ul className="mt-3 space-y-2">
                  {findings.map((finding) => (
                    <li key={String(finding.id)} className="rounded-xl border border-subtle bg-[#fafafa] p-3">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <span className="text-[12.5px] font-semibold text-primary">{String(finding.category)} · {String(finding.severity)}</span>
                        <StatusBadge status={String(finding.status ?? "recorded")} />
                      </div>
                      <p className="mt-1 text-[11px] text-tertiary">
                        {String(finding.resource_type)} {String(finding.resource_id)} · {String(finding.location ?? "")} · classified {String(finding.classification ?? "—")} · action {String(finding.action ?? "—")}
                      </p>
                      <p className="mt-1 font-mono text-[11px] text-secondary">{String(finding.masked_value ?? "")}</p>
                    </li>
                  ))}
                </ul>
              )}
            </section>
            <section className="panel">
              <h2 className="panel-title">Release gates ({gates.length})</h2>
              {gates.length === 0 ? <p className="mt-2 text-[12.5px] text-secondary">No gate results recorded.</p> : (
                <ul className="mt-3 space-y-2">
                  {gates.map((gate) => (
                    <li key={String(gate.id)} className="rounded-xl border border-subtle bg-[#fafafa] p-3">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <span className="text-[12.5px] font-semibold text-primary">{String(gate.resource_type)} · {String(gate.resource_id)}</span>
                        <StatusBadge status={String(gate.outcome)} />
                      </div>
                      <p className="mt-1 text-[11px] text-tertiary">
                        Audience {String(gate.audience ?? "—")} · classification {String(gate.classification ?? "—")} · release blocked {gate.release_blocked ? "yes" : "no"} · {formatDateTime(String(gate.created_at ?? ""))}
                      </p>
                      {Array.isArray(gate.blocking_reasons) && gate.blocking_reasons.length > 0 ? (
                        <p className="mt-1 text-[11px] text-[#a8434e]">Blocking: {(gate.blocking_reasons as string[]).join("; ")}</p>
                      ) : null}
                    </li>
                  ))}
                </ul>
              )}
            </section>
          </div>
        </>
      ) : null}
    </div>
  );
}

type PrincipalsResponse = Awaited<ReturnType<typeof api.securityPrincipals>>;

export function SecurityAccessPage() {
  const [registries, setRegistries] = useState<Registries | null>(null);
  const [meta, setMeta] = useState<Record<string, unknown> | null>(null);
  const [principals, setPrincipals] = useState<PrincipalsResponse | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    Promise.all([api.registries(), api.securityMeta(), api.securityPrincipals()])
      .then(([registryResult, metaResult, principalResult]) => {
        if (!active) return;
        setRegistries(registryResult);
        setMeta(metaResult);
        setPrincipals(principalResult);
      })
      .catch((cause) => { if (active) setError(cause instanceof ApiError ? cause.message : "Could not load access data."); });
    return () => { active = false; };
  }, []);

  return (
    <div className="page-shell">
      <PageHeader eyebrow="CONTROL CENTER — SECURITY" title="Access management" description="Roles, project scope, clearance and permitted actions enforced by the backend." actions={<Link href="/security" className="btn-secondary text-xs">Security center</Link>} />
      {error ? <ErrorState message={error} /> : null}
      <section className="panel">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="panel-title">Principals</h2>
          {principals ? (
            <span className="chip bg-[#f4f4f5] text-[#0a0a0a]">
              {principals.mode === "registry" ? "Token registry" : "Single local principal"} · {principals.count}
            </span>
          ) : null}
        </div>
        {!principals ? <LoadingState label="Loading principals…" /> : principals.error ? (
          <p className="mt-2 rounded-lg bg-[#fff1f1] px-3 py-2 text-[12px] text-[#a8434e]">{principals.error}</p>
        ) : (
          <>
            <div className="mt-3 overflow-x-auto">
              <table className="min-w-full text-left text-[12.5px]">
                <thead>
                  <tr className="border-b border-subtle text-[11px] uppercase tracking-wide text-tertiary">
                    <th className="px-2 py-2 font-medium">Principal</th>
                    <th className="px-2 py-2 font-medium">Role</th>
                    <th className="px-2 py-2 font-medium">Clearance</th>
                    <th className="px-2 py-2 font-medium">Project scope</th>
                    <th className="px-2 py-2 font-medium">Token</th>
                    <th className="px-2 py-2 font-medium">Actions</th>
                  </tr>
                </thead>
                <tbody>
                  {principals.principals.map((principal) => (
                    <tr key={principal.id} className="border-b border-subtle/70">
                      <td className="px-2 py-2">
                        <span className="block font-medium text-primary">{principal.display_name}</span>
                        <span className="block font-mono text-[10.5px] text-tertiary">{principal.id}</span>
                      </td>
                      <td className="px-2 py-2 text-secondary">{principal.role}</td>
                      <td className="px-2 py-2 text-secondary">{principal.clearance}</td>
                      <td className="px-2 py-2 text-secondary">
                        {principal.all_projects ? "All local projects" : (principal.project_scope ?? []).join(", ") || "None"}
                      </td>
                      <td className="px-2 py-2 text-secondary">
                        {principals.mode === "registry" ? (principal.token_configured ? "Configured" : "Missing") : "Not required"}
                      </td>
                      <td className="px-2 py-2 text-tertiary">{principal.actions.length} permitted</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <p className="mt-2 text-[11.5px] text-tertiary">{principals.note}</p>
          </>
        )}
      </section>
      <div className="grid gap-5 xl:grid-cols-2">
        <section className="panel">
          <h2 className="panel-title">Policy actions</h2>
          {!registries ? <LoadingState label="Loading actions…" /> : (
            <ul className="mt-3 space-y-1.5">
              {registries.actions.map((action) => (
                <li key={action.id} className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-subtle px-3 py-2 text-[12px]">
                  <span>
                    <span className="block font-medium text-primary">{action.label}</span>
                    <span className="block text-[10.5px] text-tertiary">{action.id} · {action.description}</span>
                  </span>
                  <span className="rounded-full bg-[#f4f4f5] px-2 py-0.5 text-[10.5px] font-medium text-[#0a0a0a]">{action.effect_class}{action.requires_confirmation ? " · confirmation" : ""}</span>
                </li>
              ))}
            </ul>
          )}
        </section>
        <section className="panel">
          <h2 className="panel-title">Classification clearance</h2>
          {meta ? (
            <>
              <p className="mt-1 text-[11.5px] text-tertiary">Policy version {String(meta.policy_version)}</p>
              <ul className="mt-3 space-y-1.5">
                {asItems(meta.classifications).map((item) => (
                  <li key={String(item.id)} className="flex items-center justify-between rounded-lg border border-subtle px-3 py-2 text-[12px]">
                    <span className="font-medium text-primary">{String(item.id)}</span>
                    <span className="text-tertiary">rank {String(item.rank)}</span>
                  </li>
                ))}
              </ul>
            </>
          ) : <LoadingState label="Loading classifications…" />}
        </section>
      </div>
    </div>
  );
}

export function SecurityPoliciesPage() {
  const [meta, setMeta] = useState<Record<string, unknown> | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    api.securityMeta().then((result) => { if (active) setMeta(result); }).catch((cause) => { if (active) setError(cause instanceof ApiError ? cause.message : "Could not load policies."); });
    return () => { active = false; };
  }, []);

  return (
    <div className="page-shell">
      <PageHeader eyebrow="CONTROL CENTER — SECURITY" title="Privacy and policies" description="Deterministic classification, disclosure rules and release gate outcomes." actions={<Link href="/security" className="btn-secondary text-xs">Security center</Link>} />
      {error ? <ErrorState message={error} /> : null}
      {!meta && !error ? <LoadingState label="Loading policies…" /> : null}
      {meta ? (
        <>
          <section className="panel">
            <h2 className="panel-title">Classifications</h2>
            <div className="mt-3 flex flex-wrap gap-2">
              {asItems(meta.classifications).map((item) => (
                <span key={String(item.id)} className="rounded-full border border-[#e4e4e7] bg-[#f4f4f5] px-3 py-1 text-[12px] font-medium text-[#0a0a0a]">{String(item.id)} <span className="text-tertiary">rank {String(item.rank)}</span></span>
              ))}
            </div>
          </section>
          <div className="grid gap-5 xl:grid-cols-2">
            <section className="panel">
              <h2 className="panel-title">Detectors ({asItems(meta.detectors).length})</h2>
              <ul className="mt-3 grid gap-1.5 sm:grid-cols-2">
                {asItems(meta.detectors).map((item) => (
                  <li key={String(item.category)} className="flex items-center justify-between gap-2 rounded-lg border border-subtle px-2.5 py-1.5 text-[11.5px]">
                    <span className="text-primary">{String(item.category)}</span>
                    <span className="text-tertiary">{String(item.classification)}</span>
                  </li>
                ))}
              </ul>
            </section>
            <div className="flex flex-col gap-5">
              <section className="panel">
                <h2 className="panel-title">Audiences</h2>
                <ul className="mt-3 space-y-1.5">
                  {asItems(meta.audiences).map((item) => (
                    <li key={String(item.id)} className="flex justify-between text-[12px]"><span className="text-primary">{String(item.id)}</span><span className="text-tertiary">ceiling rank {String(item.ceiling_rank)}</span></li>
                  ))}
                </ul>
              </section>
              <section className="panel">
                <h2 className="panel-title">Disclosure actions and gate outcomes</h2>
                <div className="mt-2 flex flex-wrap gap-1.5">
                  {asItems(meta.disclosure_actions).map((item) => (
                    <span key={String(item.id)} className="rounded-full border border-subtle bg-[#fafafa] px-2.5 py-1 text-[11px] text-secondary">{String(item.id)} · {String(item.severity)}</span>
                  ))}
                </div>
                <div className="mt-3 flex flex-wrap gap-1.5">
                  {asItems(meta.gate_outcomes).map((item) => (
                    <span key={String(item)} className="rounded-full border border-[#e4e4e7] bg-[#f4f4f5] px-2.5 py-1 text-[11px] font-medium text-[#0a0a0a]">{String(item)}</span>
                  ))}
                </div>
                <p className="mt-3 text-[11.5px] leading-relaxed text-tertiary">{String(meta.note ?? "")}</p>
              </section>
            </div>
          </div>
        </>
      ) : null}
    </div>
  );
}

export function AuditLogsPage() {
  const [events, setEvents] = useState<Record<string, unknown>[]>([]);
  const [decisions, setDecisions] = useState<{ classifications: Record<string, unknown>[]; disclosures: Record<string, unknown>[] } | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let active = true;
    Promise.all([api.securityEvents({ limit: 80 }), api.securityDecisions({ limit: 80 })])
      .then(([eventResult, decisionResult]) => {
        if (!active) return;
        setEvents(asItems(eventResult.events ?? eventResult.items));
        setDecisions({
          classifications: asItems(decisionResult.classifications),
          disclosures: asItems(decisionResult.disclosures),
        });
      })
      .catch((cause) => { if (active) setError(cause instanceof ApiError ? cause.message : "Could not load audit data."); })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, []);

  return (
    <div className="page-shell">
      <PageHeader eyebrow="CONTROL CENTER" title="Audit logs" description="Privacy-safe security events, classification decisions and disclosure records." actions={<Link href="/security" className="btn-secondary text-xs">Security center</Link>} />
      {error ? <ErrorState message={error} /> : null}
      {loading ? <LoadingState label="Loading audit logs…" /> : null}
      {!loading && events.length === 0 && decisions?.classifications.length === 0 && decisions?.disclosures.length === 0 ? (
        <EmptyState title="No audit records yet" description="Security events and policy decisions appear here as work is processed." />
      ) : null}
      {!loading ? (
        <div className="grid gap-5 xl:grid-cols-[minmax(0,1.2fr)_minmax(0,1fr)]">
          <section className="panel">
            <h2 className="panel-title">Security events ({events.length})</h2>
            {events.length === 0 ? <p className="mt-2 text-[12.5px] text-secondary">No security events recorded.</p> : (
              <ul className="mt-3 space-y-1.5">
                {events.map((event, index) => {
                  const payload = (event.payload && typeof event.payload === "object" ? event.payload : {}) as Record<string, unknown>;
                  const actor = String(event.user ?? payload.user_id ?? payload.actor ?? "system");
                  const actorRole = String(event.role ?? payload.role ?? "—");
                  const action = String(event.action ?? event.type ?? "event");
                  const ts = String(event.timestamp ?? event.created_at ?? "");
                  return (
                    <li key={String(event.seq ?? event.id ?? index)} className="rounded-lg border border-subtle bg-[#fafafa] px-3 py-2 text-[12px]">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <span className="font-medium text-primary">{action}</span>
                        <span className="text-[10.5px] text-tertiary">{formatDateTime(ts)}</span>
                      </div>
                      <div className="mt-1 flex flex-wrap items-center gap-x-3 gap-y-0.5 text-[11px] text-secondary">
                        <span>User: <strong className="font-mono text-primary">{actor}</strong></span>
                        <span>Role: <strong className="font-mono uppercase text-primary">{actorRole}</strong></span>
                      </div>
                      <p className="mt-0.5 break-all font-mono text-[10.5px] text-secondary">{JSON.stringify(payload).slice(0, 220)}</p>
                    </li>
                  );
                })}
              </ul>
            )}
          </section>
          <div className="flex flex-col gap-5">
            <section className="panel">
              <h2 className="panel-title">Classification decisions ({decisions?.classifications.length ?? 0})</h2>
              {(decisions?.classifications ?? []).length === 0 ? <p className="mt-2 text-[12.5px] text-secondary">No classification decisions recorded.</p> : (
                <ul className="mt-3 space-y-1.5">
                  {decisions!.classifications.map((item, index) => (
                    <li key={String(item.id ?? index)} className="rounded-lg border border-subtle px-3 py-2 text-[11.5px]">
                      <span className="font-medium text-primary">{String(item.resource_type)} {String(item.resource_id)}</span>
                      <span className="block text-tertiary">{String(item.classification ?? "")} · {String(item.reason ?? "")} · {formatDateTime(String(item.created_at ?? ""))}</span>
                    </li>
                  ))}
                </ul>
              )}
            </section>
            <section className="panel">
              <h2 className="panel-title">Disclosure decisions ({decisions?.disclosures.length ?? 0})</h2>
              {(decisions?.disclosures ?? []).length === 0 ? <p className="mt-2 text-[12.5px] text-secondary">No disclosure decisions recorded.</p> : (
                <ul className="mt-3 space-y-1.5">
                  {decisions!.disclosures.map((item, index) => (
                    <li key={String(item.id ?? index)} className="rounded-lg border border-subtle px-3 py-2 text-[11.5px]">
                      <span className="font-medium text-primary">{String(item.action)} · audience {String(item.audience)}</span>
                      <span className="block text-tertiary">{String(item.classification ?? "")} · {String(item.reason ?? "")} · {formatDateTime(String(item.created_at ?? ""))}</span>
                    </li>
                  ))}
                </ul>
              )}
            </section>
          </div>
        </div>
      ) : null}
    </div>
  );
}

export function AnalyticsPage() {
  const [metrics, setMetrics] = useState<MetricsSummary | null>(null);
  const [models, setModels] = useState<ModelsResponse | null>(null);
  const [counts, setCounts] = useState<Record<string, number>>({});
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    Promise.allSettled([
      api.metrics(168),
      api.listModels(),
      api.listProjects(),
      api.listTasks(),
      api.listArtifacts({ limit: 1 }),
      api.reviewQueue({ status: "AWAITING_HUMAN_REVIEW", limit: 1 }),
      api.listTransformations({ limit: 1 }),
    ]).then((results) => {
      if (!active) return;
      if (results[0].status === "fulfilled") setMetrics(results[0].value);
      if (results[1].status === "fulfilled") setModels(results[1].value);
      const next: Record<string, number> = {};
      if (results[2].status === "fulfilled") next.projects = results[2].value.items.length;
      if (results[3].status === "fulfilled") next.tasks = results[3].value.items.length;
      if (results[4].status === "fulfilled") next.outputs = results[4].value.count;
      if (results[5].status === "fulfilled") next.pending = results[5].value.count;
      if (results[6].status === "fulfilled") next.transformations = results[6].value.count;
      setCounts(next);
      if (results.every((item) => item.status === "rejected")) setError("Cannot reach the local API.");
    });
    return () => { active = false; };
  }, []);

  const stages = metrics ? Object.entries(metrics.stages) : [];

  return (
    <div className="page-shell">
      <PageHeader eyebrow="CONTROL CENTER" title="Analytics" description="Local operational metrics and workspace totals for the last seven days." />
      {error ? <ErrorState message={error} /> : null}
      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-5">
        {[
          ["Requests", metrics?.requests.request_count ?? "—"],
          ["Tasks", counts.tasks ?? "—"],
          ["Transformations", counts.transformations ?? "—"],
          ["Outputs", counts.outputs ?? "—"],
          ["Pending review", counts.pending ?? "—"],
        ].map(([label, value]) => (
          <div key={String(label)} className="panel !p-4">
            <p className="text-[11px] text-secondary">{label}</p>
            <p className="mt-0.5 text-[22px] font-semibold text-primary">{String(value)}</p>
          </div>
        ))}
      </div>
      <div className="grid gap-5 xl:grid-cols-[minmax(0,1.3fr)_minmax(0,1fr)]">
        <section className="panel">
          <h2 className="panel-title">Latency and errors</h2>
          {metrics ? (
            <dl className="mt-3 grid grid-cols-2 gap-2.5 sm:grid-cols-4">
              {[
                ["p50", `${metrics.requests.p50_ms ?? "—"} ms`], ["p95", `${metrics.requests.p95_ms ?? "—"} ms`], ["Server errors", `${(metrics.requests.server_error_rate * 100).toFixed(1)}%`], ["Client errors", `${(metrics.requests.client_error_rate * 100).toFixed(1)}%`],
              ].map(([label, value]) => (
                <div key={String(label)} className="rounded-xl border border-subtle bg-[#fafafa] p-3">
                  <dt className="text-[11px] text-secondary">{label}</dt>
                  <dd className="mt-0.5 text-[18px] font-semibold text-primary">{value}</dd>
                </div>
              ))}
            </dl>
          ) : <p className="mt-2 text-[12.5px] text-secondary">Metrics unavailable.</p>}
          <p className="mt-3 text-[11.5px] text-tertiary">{metrics?.note ?? ""}</p>
          <h3 className="mt-4 text-[13px] font-semibold text-primary">Stages</h3>
          {stages.length === 0 ? <p className="mt-1.5 text-[12.5px] text-secondary">No stage samples.</p> : (
            <ul className="mt-2 space-y-1.5">
              {stages.map(([stage, value]) => (
                <li key={stage} className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-subtle px-3 py-2 text-[12px]">
                  <span className="font-medium text-primary">{stage}</span>
                  <span className="text-tertiary">{value.count} runs · p50 {value.p50_ms ?? "—"} ms · p95 {value.p95_ms ?? "—"} ms · errors {(value.error_rate * 100).toFixed(1)}%</span>
                </li>
              ))}
            </ul>
          )}
        </section>
        <aside className="flex flex-col gap-5">
          <section className="panel">
            <h2 className="panel-title">Model router</h2>
            {models ? (
              <dl className="mt-3 grid gap-2 text-[12.5px]">
                <div className="flex justify-between gap-2"><dt className="text-secondary">Gateway</dt><dd className="text-primary">{models.gateway.status}</dd></div>
                <div className="flex justify-between gap-2"><dt className="text-secondary">Enabled models</dt><dd className="text-primary">{models.models.filter((m) => m.enabled).length} / {models.models.length}</dd></div>
                <div className="flex justify-between gap-2"><dt className="text-secondary">Available</dt><dd className="text-primary">{models.available ? "Yes" : "No"}</dd></div>
              </dl>
            ) : <p className="mt-2 text-[12.5px] text-secondary">Model data unavailable.</p>}
            <Link href="/models/router" className="link mt-3 inline-block text-xs font-medium">Open router metrics <ArrowRightIcon size={12} className="inline" /></Link>
          </section>
          <section className="panel">
            <h2 className="panel-title">Projects</h2>
            <p className="mt-2 text-[12.5px] text-secondary">{counts.projects ?? 0} project(s) in this local workspace.</p>
            <Link href="/projects" className="link mt-2 inline-block text-xs font-medium">Open projects</Link>
          </section>
        </aside>
      </div>
    </div>
  );
}

export function SettingsPage() {
  const [health, setHealth] = useState<Health | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api.health().then(setHealth).catch(() => setError("Cannot reach the local API."));
  }, []);

  return (
    <div className="page-shell">
      <PageHeader
        eyebrow="CONTROL CENTER"
        title="Settings"
        description="Local workspace configuration. DYNAMISM has no cloud account and no server-side user preferences."
        actions={<Link href="/settings/system" className="btn-secondary text-xs">System configuration</Link>}
      />
      {error ? <ErrorState message={error} /> : null}
      <div className="grid gap-5 xl:grid-cols-2">
        <section className="panel">
          <h2 className="panel-title">Runtime health</h2>
          {health ? (
            <>
              <p className="mt-2 text-[12.5px] text-secondary">Application {health.application} · version {health.version}</p>
              <ul className="mt-3 space-y-2 text-[12.5px]">
                {Object.entries(health.components).map(([name, component]) => (
                  <li key={name} className="flex items-center justify-between gap-2">
                    <span className="capitalize text-secondary">{name}</span>
                    <StatusBadge status={component.status} />
                  </li>
                ))}
              </ul>
              <p className="mt-3 rounded-lg bg-[#fafafa] px-3 py-2 text-[11.5px] leading-relaxed text-secondary">{health.note}</p>
            </>
          ) : <p className="mt-2 text-[12.5px] text-secondary">{error ? "Unavailable." : "Checking…"}</p>}
        </section>
        <section className="panel">
          <h2 className="panel-title">Browser preferences</h2>
          <p className="mt-2 text-[12.5px] leading-relaxed text-secondary">
            DYNAMISM uses one light theme: premium white and light blue. Draft inputs in Create and the active assistant
            conversation are stored in this browser. No preference is sent to a server.
          </p>
          <button
            type="button"
            className="btn-secondary mt-3 text-xs"
            onClick={() => {
              try {
                window.localStorage.removeItem("dynamism.create.draft.v1");
              } catch {
                // ignore
              }
            }}
          >
            Clear saved Create draft
          </button>
          <div className="mt-4 border-t border-subtle pt-3">
            <p className="text-[11.5px] text-tertiary">Local and private by design. AI inference stays on this machine.</p>
            <Link href="/about" className="link mt-2 inline-block text-xs font-medium">About DYNAMISM</Link>
          </div>
        </section>
      </div>
    </div>
  );
}

export function SystemSettingsPage() {
  const [health, setHealth] = useState<Health | null>(null);
  const [capabilities, setCapabilities] = useState<Capabilities | null>(null);
  const [hardware, setHardware] = useState<HardwareProfile | null>(null);
  const [registries, setRegistries] = useState<Registries | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    Promise.allSettled([api.health(), api.capabilities(), api.hardware(), api.registries()]).then((results) => {
      if (!active) return;
      const [h, c, hw, r] = results;
      if (h.status === "fulfilled") setHealth(h.value);
      if (c.status === "fulfilled") setCapabilities(c.value);
      if (hw.status === "fulfilled") setHardware(hw.value);
      if (r.status === "fulfilled") setRegistries(r.value);
      if (results.every((item) => item.status === "rejected")) setError("Cannot reach the local API.");
    });
    return () => { active = false; };
  }, []);

  const features = useMemo(() => capabilities?.features ?? [], [capabilities]);

  return (
    <div className="page-shell">
      <PageHeader
        eyebrow="CONTROL CENTER"
        title="System configuration"
        description="Effective local configuration, hardware profile and registered capabilities. Configuration files live on the backend."
        actions={<Link href="/settings" className="btn-secondary text-xs">General settings</Link>}
      />
      {error ? <ErrorState message={error} /> : null}
      <div className="grid gap-5 xl:grid-cols-2">
        <section className="panel">
          <h2 className="panel-title">Health</h2>
          {health ? (
            <ul className="mt-3 space-y-2 text-[12.5px]">
              {Object.entries(health.components).map(([name, component]) => (
                <li key={name}>
                  <div className="flex items-center justify-between gap-2"><span className="capitalize text-secondary">{name}</span><StatusBadge status={component.status} /></div>
                  <p className="mt-0.5 text-[11px] text-tertiary">{component.detail}</p>
                </li>
              ))}
            </ul>
          ) : <p className="mt-2 text-[12.5px] text-secondary">Health unavailable.</p>}
        </section>
        <section className="panel">
          <h2 className="panel-title">Build and runtime</h2>
          {capabilities ? (
            <dl className="mt-3 grid gap-2 text-[12.5px]">
              {[
                ["Version", capabilities.build.version], ["Phase", capabilities.build.phase], ["Database", capabilities.runtime.database],
                ["Worker", capabilities.runtime.worker], ["Model gateway", capabilities.runtime.model_gateway], ["Inference", capabilities.runtime.inference],
              ].map(([label, value]) => (
                <div key={String(label)} className="flex justify-between gap-2"><dt className="text-secondary">{label}</dt><dd className="text-primary">{String(value)}</dd></div>
              ))}
            </dl>
          ) : <p className="mt-2 text-[12.5px] text-secondary">Runtime unavailable.</p>}
        </section>
      </div>
      <section className="panel">
        <h2 className="panel-title">Hardware profile</h2>
        {hardware ? (
          <dl className="mt-3 grid gap-2 text-[12.5px] sm:grid-cols-2 xl:grid-cols-3">
            {[
              ["OS", `${hardware.profile.os_name} ${hardware.profile.os_version}`], ["Architecture", hardware.profile.architecture],
              ["CPU", hardware.profile.cpu_model], ["Cores", `${hardware.profile.cpu_cores_physical ?? "—"} / ${hardware.profile.cpu_cores_logical ?? "—"}`],
              ["RAM", hardware.profile.ram_total_gb != null ? `${hardware.profile.ram_total_gb} GB` : "—"], ["GPU", hardware.profile.gpu_models.join(", ") || "None"],
              ["Disk free", hardware.profile.disk_free_gb != null ? `${hardware.profile.disk_free_gb} GB` : "—"], ["Python", hardware.profile.python_version],
            ].map(([label, value]) => (
              <div key={String(label)} className="flex justify-between gap-3 border-b border-subtle pb-1.5"><dt className="text-secondary">{label}</dt><dd className="max-w-[60%] text-right text-primary">{String(value)}</dd></div>
            ))}
          </dl>
        ) : <p className="mt-2 text-[12.5px] text-secondary">Hardware profile unavailable.</p>}
      </section>
      <section className="panel">
        <h2 className="panel-title">Registered features ({features.length})</h2>
        {features.length === 0 ? <p className="mt-2 text-[12.5px] text-secondary">Feature registry unavailable.</p> : (
          <ul className="mt-3 grid gap-1.5 sm:grid-cols-2 xl:grid-cols-3">
            {features.map((feature) => (
              <li key={feature.id} className="rounded-xl border border-subtle bg-[#fafafa] px-3 py-2">
                <div className="flex items-center justify-between gap-2"><span className="text-[12px] font-semibold text-primary">{feature.label}</span><StatusBadge status={feature.status} /></div>
                <p className="mt-0.5 text-[10.5px] text-tertiary">{feature.description}</p>
              </li>
            ))}
          </ul>
        )}
      </section>
      {registries ? (
        <section className="panel">
          <h2 className="panel-title">Environment and configuration files</h2>
          <p className="mt-2 text-[12.5px] leading-relaxed text-secondary">
            All settings use the <code className="rounded bg-[#fafafa] px-1 text-[11px]">DYNAMISM_</code> prefix and are documented in
            <code className="ml-1 rounded bg-[#fafafa] px-1 text-[11px]">docs/ENVIRONMENT_VARIABLES.md</code>. Secrets are never shown in the browser.
          </p>
          <div className="mt-3 flex flex-wrap gap-2">
            <Link href="/models/runtime" className="btn-soft !py-1.5 text-xs">Runtime monitor</Link>
            <Link href="/security/policies" className="btn-secondary !py-1.5 text-xs">Policies</Link>
            <Link href="/audit" className="btn-secondary !py-1.5 text-xs">Audit logs</Link>
          </div>
        </section>
      ) : null}
    </div>
  );
}

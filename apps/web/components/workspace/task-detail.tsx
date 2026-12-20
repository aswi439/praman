"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";

import { ApiError, api } from "@/lib/api";
import type { TransformationRequest } from "@/lib/deliverable-types";
import { formatDateTime } from "@/lib/format";
import type { Task, TaskUnderstanding, UnderstandingObservation } from "@/lib/types";

import { EmptyState, ErrorState, LoadingState } from "../empty-state";
import { EvidencePanel } from "../evidence/evidence-panel";
import { SourcesPanel } from "../ingestion/sources-panel";
import { StatusBadge } from "../status-badge";
import { useToast } from "../toast";

type Tab = "sources" | "understanding" | "evidence" | "transformations";

export function TaskDetail({ id }: { id: string }) {
  const { notify } = useToast();
  const [task, setTask] = useState<Task | null>(null);
  const [transformations, setTransformations] = useState<TransformationRequest[]>([]);
  const [understanding, setUnderstanding] = useState<TaskUnderstanding | null>(null);
  const [observations, setObservations] = useState<UnderstandingObservation[]>([]);
  const [tab, setTab] = useState<Tab>("sources");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const result = await api.getTask(id);
      setTask(result);
      setError(null);
      const [list, summary, obs] = await Promise.all([
        api.listTransformations({ task_id: id, limit: 20 }).catch(() => null),
        api.getTaskUnderstanding(id).catch(() => null),
        api.getTaskObservations(id).catch(() => null),
      ]);
      if (list) setTransformations(list.items);
      if (summary) setUnderstanding(summary);
      if (obs) setObservations(obs.items);
    } catch (cause) {
      setError(cause instanceof ApiError ? cause.message : "Could not load this task.");
    } finally {
      setLoading(false);
    }
  }, [id]);

  useEffect(() => {
    void load();
  }, [load]);

  const start = async () => {
    if (!task) return;
    setBusy(true);
    try {
      const result = await api.startTask(task.id);
      notify(result.queued > 0 ? `${result.queued} source job(s) queued.` : "Sources are already prepared.", "info");
      await load();
    } catch (cause) {
      notify(cause instanceof ApiError ? cause.message : "Could not start the task.", "danger");
    } finally {
      setBusy(false);
    }
  };

  if (loading && !task) return <div className="page-shell"><LoadingState label="Loading task…" /></div>;
  if (error || !task) {
    return (
      <div className="page-shell">
        <ErrorState message={error ?? "This task does not exist."} onRetry={() => void load()} />
        <Link href="/tasks" className="btn-secondary w-fit">Back to workspace</Link>
      </div>
    );
  }

  return (
    <div className="page-shell">
      <header className="rounded-[16px] border border-subtle bg-white px-5 py-4 shadow-panel">
        <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
          <div className="min-w-0">
            <p className="eyebrow">TASK DETAIL</p>
            <h1 className="mt-0.5 truncate text-[20px] font-semibold text-primary">{task.title}</h1>
            <p className="mt-1 text-[12.5px] text-secondary">{task.objective || "No objective set."}</p>
            <div className="mt-2 flex flex-wrap items-center gap-2 text-[11.5px] text-tertiary">
              <StatusBadge status={task.status} />
              <span>·</span>
              <span className="font-mono">{task.id}</span>
              <span>·</span>
              <span>{task.inputs.length} input(s)</span>
              <span>·</span>
              <span>created {formatDateTime(task.created_at)}</span>
            </div>
          </div>
          <div className="flex shrink-0 flex-wrap gap-2">
            {["DRAFT", "PLANNED", "PARTIAL", "FAILED", "CANCELLED"].includes(task.status) ? (
              <button type="button" className="btn-primary text-xs" onClick={() => void start()} disabled={busy}>
                Start preparation
              </button>
            ) : null}
            <Link href={`/transformations/new`} className="btn-secondary text-xs">New transformation</Link>
          </div>
        </div>
        <div className="mt-4 flex gap-1 overflow-x-auto border-t border-subtle pt-3">
          {([
            ["sources", "Sources"],
            ["understanding", "Understanding"],
            ["evidence", "Evidence"],
            ["transformations", `Transformations (${transformations.length})`],
          ] as [Tab, string][]).map(([value, label]) => (
            <button
              key={value}
              type="button"
              onClick={() => setTab(value)}
              className={`shrink-0 rounded-lg px-3 py-1.5 text-[12.5px] font-medium ${
                tab === value ? "bg-[#f4f4f5] text-[#0a0a0a]" : "text-secondary hover:bg-[#fafafa]"
              }`}
            >
              {label}
            </button>
          ))}
        </div>
      </header>

      {tab === "sources" ? (
        <section className="panel">
          <h2 className="panel-title">Sources</h2>
          <div className="mt-3"><SourcesPanel taskId={task.id} /></div>
        </section>
      ) : null}
      {tab === "understanding" ? (
        <section className="panel">
          <h2 className="panel-title">Multimodal understanding</h2>
          {understanding ? (
            <div className="mt-3 grid gap-3 sm:grid-cols-4">
              {[
                ["Observations", understanding.observation_count],
                ["Sources covered", `${understanding.sources_with_observations}/${understanding.sources_total}`],
                ["Unavailable", understanding.unavailable_count],
                ["Candidates", understanding.candidate_count],
              ].map(([label, value]) => (
                <div key={String(label)} className="rounded-xl border border-subtle bg-[#fafafa] px-3 py-2.5">
                  <p className="text-[11px] text-secondary">{label}</p>
                  <p className="mt-0.5 text-[18px] font-semibold text-primary">{value}</p>
                </div>
              ))}
            </div>
          ) : (
            <p className="mt-2 text-[13px] text-secondary">No understanding summary is available for this task.</p>
          )}
          <h3 className="mt-5 text-[13px] font-semibold text-primary">Observations</h3>
          {observations.length === 0 ? (
            <p className="mt-2 text-[12.5px] text-secondary">No observations exist yet. Open a source to start understanding.</p>
          ) : (
            <ul className="mt-2 space-y-2">
              {observations.slice(0, 30).map((item) => (
                <li key={item.id} className="rounded-xl border border-subtle bg-[#fafafa] p-3">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <p className="text-[12.5px] font-semibold text-primary">{item.label || item.observation_type}</p>
                    <span className="text-[10.5px] text-tertiary">{item.modality} · {item.evidence_class}</span>
                  </div>
                  <p className="mt-1 line-clamp-3 text-[12px] leading-relaxed text-secondary">{item.text}</p>
                </li>
              ))}
            </ul>
          )}
        </section>
      ) : null}
      {tab === "evidence" ? (
        <section className="panel">
          <h2 className="panel-title">Canonical Evidence State</h2>
          <div className="mt-3"><EvidencePanel taskId={task.id} /></div>
        </section>
      ) : null}
      {tab === "transformations" ? (
        <section className="panel">
          <h2 className="panel-title">Transformations from this task</h2>
          {transformations.length === 0 ? (
            <div className="mt-3">
              <EmptyState
                title="No transformation yet"
                description="Create a transformation from this task using the Create workspace."
                action={<Link href="/transformations/new" className="btn-primary mt-1">Create a transformation</Link>}
              />
            </div>
          ) : (
            <ul className="mt-3 space-y-2">
              {transformations.map((item) => (
                <li key={item.id} className="rounded-xl border border-subtle bg-[#fafafa] p-3">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="min-w-0">
                      <span className="block truncate text-[13px] font-semibold text-primary">
                        {item.request_text || item.deliverable_ids.join(", ") || item.id}
                      </span>
                      <span className="mt-0.5 block text-[11px] text-tertiary">
                        {item.output_count} output(s) · {item.artifact_count} artifact(s) · {formatDateTime(item.created_at)}
                      </span>
                    </span>
                    <div className="flex gap-2">
                      <StatusBadge status={item.status} />
                      <Link href={`/transformations/${item.id}/workspace`} className="btn-soft !py-1.5 text-xs">Workspace</Link>
                    </div>
                  </div>
                </li>
              ))}
            </ul>
          )}
        </section>
      ) : null}
    </div>
  );
}

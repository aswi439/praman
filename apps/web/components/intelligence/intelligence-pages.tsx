"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useCallback, useEffect, useMemo, useState } from "react";

import { ApiError, api } from "@/lib/api";
import type { CesClaim, CesContradiction, CesEntity, CesEvidence, CesSummary } from "@/lib/ces-types";
import { formatDateTime } from "@/lib/format";
import type { IngestionSource, Project, Task } from "@/lib/types";

import { EmptyState, ErrorState, LoadingState, PageHeader } from "../empty-state";
import { ArrowRightIcon, CheckCircleIcon, SparklesIcon } from "../icons";
import { StatusBadge } from "../status-badge";
import { useToast } from "../toast";

function useProjects() {
  const [projects, setProjects] = useState<Project[]>([]);
  const [loading, setLoading] = useState(true);
  useEffect(() => {
    let active = true;
    api
      .listProjects()
      .then((result) => { if (active) setProjects(result.items); })
      .catch(() => undefined)
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, []);
  return { projects, loading };
}

function StatusGrid({ status }: { status: Record<string, unknown> | null }) {
  if (!status) return <p className="mt-2 text-[12.5px] text-secondary">No index status available.</p>;
  const entries: [string, unknown][] = [
    ["Indexed chunks", status.chunks],
    ["Embedded chunks", status.embedded_chunks],
    ["Sources indexed", status.sources],
    ["Product documents", status.product_documents],
  ];
  return (
    <div className="mt-3 grid grid-cols-2 gap-2.5 sm:grid-cols-4">
      {entries.map(([label, value]) => (
        <div key={label} className="rounded-xl border border-subtle bg-[#fafafa] p-3">
          <p className="text-[11px] text-secondary">{label}</p>
          <p className="mt-0.5 text-[20px] font-semibold text-primary">{String(value ?? 0)}</p>
        </div>
      ))}
    </div>
  );
}

export function KnowledgeOverview() {
  const { projects } = useProjects();
  const [projectId, setProjectId] = useState("");
  const [status, setStatus] = useState<Record<string, unknown> | null>(null);
  const [tasks, setTasks] = useState<Task[]>([]);
  const [cesSummary, setCesSummary] = useState<CesSummary | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const { notify } = useToast();

  useEffect(() => {
    if (!projectId && projects.length > 0) setProjectId(projects[0].id);
  }, [projects, projectId]);

  const load = useCallback(async () => {
    if (!projectId) return;
    try {
      const [statusResult, taskResult] = await Promise.all([
        api.ragStatus(projectId),
        api.listTasks(projectId),
      ]);
      setStatus(statusResult);
      setTasks(taskResult.items);
      setError(null);
      if (taskResult.items[0]) {
        const ces = await api.getCesSummary(taskResult.items[0].id).catch(() => null);
        setCesSummary(ces);
      }
    } catch (cause) {
      setError(cause instanceof ApiError ? cause.message : "Could not load knowledge status.");
    }
  }, [projectId]);

  useEffect(() => { void load(); }, [load]);

  const index = async () => {
    if (!projectId) return;
    setBusy(true);
    try {
      const result = await api.ragIndex({ project_id: projectId, embed: true });
      notify(`Indexed ${String(result.chunks_indexed ?? 0)} chunk(s).`, "success");
      await load();
    } catch (cause) {
      notify(cause instanceof ApiError ? cause.message : "Indexing failed.", "danger");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="page-shell">
      <PageHeader
        eyebrow="INTELLIGENCE"
        title="Knowledge"
        description="Local retrieval over your sources and product knowledge. Indexing and search never leave this machine."
        actions={
          <>
            <select className="field mt-0 w-[200px]" value={projectId} onChange={(event) => setProjectId(event.target.value)} aria-label="Project">
              {projects.length === 0 ? <option value="">No projects</option> : null}
              {projects.map((project) => <option key={project.id} value={project.id}>{project.name}</option>)}
            </select>
            <button type="button" className="btn-primary" onClick={() => void index()} disabled={busy || !projectId}>
              {busy ? "Indexing…" : "Index project sources"}
            </button>
          </>
        }
      />
      {error ? <ErrorState message={error} /> : null}
      <section className="panel">
        <h2 className="panel-title">Index status</h2>
        <StatusGrid status={status} />
      </section>
      <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-4">
        {[
          { label: "Sources and indexing", href: "/knowledge/sources", body: "Index individual tasks and inspect source readiness." },
          { label: "Retrieval playground", href: `/knowledge/playground${projectId ? `?project=${projectId}` : ""}`, body: "Test questions and inspect citations with locators." },
          { label: "Retrieval evaluation", href: "/knowledge/evaluation", body: "Check evaluation coverage and backend gaps." },
          { label: "Evidence center", href: "/evidence", body: "Inspect CES claims, evidence and contradictions." },
        ].map((item) => (
          <Link key={item.href} href={item.href} className="panel block !p-4 transition-colors hover:border-[#d4d4d8] hover:bg-[#fafafa]">
            <p className="flex items-center justify-between text-[13px] font-semibold text-primary">
              {item.label} <ArrowRightIcon size={14} className="text-tertiary" />
            </p>
            <p className="mt-1 text-[12px] leading-relaxed text-secondary">{item.body}</p>
          </Link>
        ))}
      </div>
      <div className="grid gap-5 xl:grid-cols-2">
        <section className="panel">
          <h2 className="panel-title">Project tasks</h2>
          {tasks.length === 0 ? (
            <EmptyState title="No tasks" description="Tasks with completed sources can be indexed." />
          ) : (
            <ul className="mt-3 space-y-1.5">
              {tasks.slice(0, 8).map((task) => (
                <li key={task.id}>
                  <Link href={`/tasks/${task.id}`} className="flex items-center justify-between gap-2 rounded-lg px-2 py-2 hover:bg-[#fafafa]">
                    <span className="truncate text-[12.5px] font-medium text-primary">{task.title}</span>
                    <StatusBadge status={task.status} />
                  </Link>
                </li>
              ))}
            </ul>
          )}
        </section>
        <section className="panel">
          <h2 className="panel-title">Evidence snapshot</h2>
          {cesSummary ? (
            <dl className="mt-3 grid grid-cols-2 gap-2.5">
              {[
                ["Evidence", cesSummary.evidence.total],
                ["Claims", cesSummary.claims.total],
                ["Contradictions", cesSummary.contradictions.total],
                ["Entities", cesSummary.entities.total],
              ].map(([label, value]) => (
                <div key={String(label)} className="rounded-xl border border-subtle bg-[#fafafa] p-3">
                  <dt className="text-[11px] text-secondary">{label}</dt>
                  <dd className="mt-0.5 text-[20px] font-semibold text-primary">{value}</dd>
                </div>
              ))}
            </dl>
          ) : (
            <p className="mt-2 text-[12.5px] text-secondary">No CES summary for the first task yet.</p>
          )}
          <p className="mt-2 text-[11px] text-tertiary">Showing the first task in the selected project.</p>
        </section>
      </div>
    </div>
  );
}

export function KnowledgeSources() {
  const { projects } = useProjects();
  const [projectId, setProjectId] = useState("");
  const [tasks, setTasks] = useState<Task[]>([]);
  const [taskId, setTaskId] = useState("");
  const [sources, setSources] = useState<IngestionSource[]>([]);
  const [status, setStatus] = useState<Record<string, unknown> | null>(null);
  const [busy, setBusy] = useState(false);
  const { notify } = useToast();

  useEffect(() => { if (!projectId && projects.length > 0) setProjectId(projects[0].id); }, [projects, projectId]);

  useEffect(() => {
    if (!projectId) return;
    let active = true;
    api.listTasks(projectId).then((result) => {
      if (!active) return;
      setTasks(result.items);
      setTaskId(result.items[0]?.id ?? "");
    }).catch(() => undefined);
    api.ragStatus(projectId).then((result) => { if (active) setStatus(result); }).catch(() => undefined);
    return () => { active = false; };
  }, [projectId]);

  useEffect(() => {
    if (!taskId) { setSources([]); return; }
    let active = true;
    api.listSources(taskId).then((result) => { if (active) setSources(result.items); }).catch(() => undefined);
    return () => { active = false; };
  }, [taskId]);

  const index = async () => {
    if (!projectId) return;
    setBusy(true);
    try {
      const result = await api.ragIndex({ project_id: projectId, task_id: taskId || undefined, embed: true });
      notify(`Indexed ${String(result.chunks_indexed ?? 0)} chunk(s) from ${String(result.sources_indexed ?? 0)} source(s).${result.embedding_error ? " Embedding fallback used." : ""}`, "success");
      const updated = await api.ragStatus(projectId).catch(() => null);
      if (updated) setStatus(updated);
    } catch (cause) {
      notify(cause instanceof ApiError ? cause.message : "Indexing failed.", "danger");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="page-shell">
      <PageHeader
        eyebrow="INTELLIGENCE — KNOWLEDGE"
        title="Sources and indexing"
        description="Choose a project and task, then index its completed sources into the local retrieval store."
        actions={
          <button type="button" className="btn-primary" onClick={() => void index()} disabled={busy || !projectId}>
            {busy ? "Indexing…" : taskId ? "Index selected task" : "Index project"}
          </button>
        }
      />
      <div className="flex flex-col gap-2 rounded-card border border-subtle bg-white p-3 sm:flex-row">
        <select className="field mt-0 flex-1" value={projectId} onChange={(event) => setProjectId(event.target.value)} aria-label="Project">
          {projects.map((project) => <option key={project.id} value={project.id}>{project.name}</option>)}
        </select>
        <select className="field mt-0 flex-1" value={taskId} onChange={(event) => setTaskId(event.target.value)} aria-label="Task">
          <option value="">All tasks in project</option>
          {tasks.map((task) => <option key={task.id} value={task.id}>{task.title}</option>)}
        </select>
      </div>
      <section className="panel">
        <h2 className="panel-title">Index status</h2>
        <StatusGrid status={status} />
      </section>
      <section className="panel">
        <h2 className="panel-title">Sources in the selected task</h2>
        {sources.length === 0 ? (
          <EmptyState title="No sources" description="Choose a task with uploaded, URL or text sources." />
        ) : (
          <ul className="mt-3 space-y-2">
            {sources.map((source) => (
              <li key={source.id} className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-subtle bg-[#fafafa] px-3 py-2.5">
                <Link href={`/documents/${source.id}`} className="min-w-0 text-[12.5px] font-semibold text-primary hover:underline">
                  <span className="block truncate">{source.source_name}</span>
                  <span className="mt-0.5 block text-[11px] font-normal text-tertiary">{source.source_type} · {source.detected_format ?? "unknown"}</span>
                </Link>
                <StatusBadge status={source.ingestion_status} />
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  );
}

interface RagResultItem {
  chunk_id?: string;
  text?: string;
  score?: number;
  scope?: string;
  source_id?: string;
  source_name?: string;
  locator?: Record<string, unknown>;
  citation?: Record<string, unknown>;
}

export function RetrievalPlayground() {
  const params = useSearchParams();
  const { projects } = useProjects();
  const [projectId, setProjectId] = useState(params.get("project") ?? "");
  const [tasks, setTasks] = useState<Task[]>([]);
  const [taskId, setTaskId] = useState("");
  const [query, setQuery] = useState("");
  const [topK, setTopK] = useState(8);
  const [scopes, setScopes] = useState<string[]>(["source", "project"]);
  const [rerank, setRerank] = useState(true);
  const [result, setResult] = useState<Record<string, unknown> | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (params.get("project")) setProjectId(params.get("project") as string);
    else if (!projectId && projects.length > 0) setProjectId(projects[0].id);
  }, [projects, projectId, params]);

  useEffect(() => {
    if (!projectId) return;
    let active = true;
    api.listTasks(projectId).then((r) => { if (active) setTasks(r.items); }).catch(() => undefined);
    return () => { active = false; };
  }, [projectId]);

  const search = async () => {
    if (!query.trim() || busy) return;
    setBusy(true);
    setError(null);
    try {
      const response = await api.ragSearch({
        query: query.trim(),
        project_id: projectId || undefined,
        task_id: taskId || undefined,
        scopes,
        top_k: topK,
        rerank,
      });
      setResult(response);
    } catch (cause) {
      setError(cause instanceof ApiError ? cause.message : "Search failed.");
    } finally {
      setBusy(false);
    }
  };

  const items = (result?.items as RagResultItem[] | undefined) ?? [];
  const mode = String(result?.retrieval_mode ?? "");

  return (
    <div className="page-shell">
      <PageHeader
        eyebrow="INTELLIGENCE — KNOWLEDGE"
        title="Retrieval playground"
        description="Ask a question against indexed chunks. Citations show the source and its stored page, slide, sheet or section locator."
        actions={<Link href="/knowledge/sources" className="btn-secondary text-xs">Manage indexing</Link>}
      />
      <section className="panel">
        <div className="grid gap-3 sm:grid-cols-3">
          <div>
            <label className="label" htmlFor="rag-project">Project</label>
            <select id="rag-project" className="field" value={projectId} onChange={(event) => { setProjectId(event.target.value); setTaskId(""); }}>
              {projects.map((project) => <option key={project.id} value={project.id}>{project.name}</option>)}
            </select>
          </div>
          <div>
            <label className="label" htmlFor="rag-task">Task scope</label>
            <select id="rag-task" className="field" value={taskId} onChange={(event) => setTaskId(event.target.value)}>
              <option value="">Whole project</option>
              {tasks.map((task) => <option key={task.id} value={task.id}>{task.title}</option>)}
            </select>
          </div>
          <div>
            <label className="label" htmlFor="rag-topk">Results: {topK}</label>
            <input id="rag-topk" type="range" min={1} max={20} value={topK} onChange={(event) => setTopK(Number(event.target.value))} className="mt-3 w-full accent-[#fb0000]" />
          </div>
        </div>
        <div className="mt-3 flex flex-wrap items-center gap-3">
          <span className="label !mb-0">Scopes:</span>
          {["source", "project", "product"].map((scope) => (
            <label key={scope} className="flex cursor-pointer items-center gap-1.5 text-[12.5px] text-secondary">
              <input
                type="checkbox"
                checked={scopes.includes(scope)}
                onChange={(event) =>
                  setScopes((current) => (event.target.checked ? [...current, scope] : current.filter((item) => item !== scope)))
                }
              />
              {scope === "product" ? "Product documentation" : scope === "project" ? "Project chunks" : "Task source chunks"}
            </label>
          ))}
          <label className="flex cursor-pointer items-center gap-1.5 text-[12.5px] text-secondary">
            <input type="checkbox" checked={rerank} onChange={(event) => setRerank(event.target.checked)} />
            Rerank with bge-reranker-v2-m3
          </label>
        </div>
        <label className="label mt-4" htmlFor="rag-query">Question</label>
        <div className="mt-1 flex flex-col gap-2 sm:flex-row">
          <textarea
            id="rag-query"
            className="field mt-0 min-h-[60px] flex-1"
            placeholder="What are the main risks described in the sources?"
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            maxLength={2000}
          />
          <button type="button" className="btn-primary sm:self-end" onClick={() => void search()} disabled={busy || !query.trim()}>
            {busy ? "Searching…" : "Search"}
          </button>
        </div>
        {error ? <p className="mt-2 text-[12.5px] text-[#a8434e]">{error}</p> : null}
      </section>

      {result ? (
        <section className="panel">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="panel-title">Results ({items.length})</h2>
            <span className="chip bg-[#f4f4f5] text-[#0a0a0a]">
              {mode === "hybrid" ? "Hybrid retrieval" : mode === "keyword" ? "Keyword retrieval" : "No retrieval mode"}
            </span>
          </div>
          <p className="mt-1 text-[11.5px] text-tertiary">{String(result.note ?? "")}</p>
          <p className="mt-1 text-[11.5px] text-tertiary">
            Rerank: {String(result.rerank ?? "not reported")}
            {result.rerank_error ? ` · fallback: ${String(result.rerank_error)}` : ""}
          </p>
          {items.length === 0 ? (
            <EmptyState title="No matches" description="Index the project sources first, or try a different question." />
          ) : (
            <ol className="mt-3 space-y-2.5">
              {items.map((item, index) => (
                <li key={item.chunk_id ?? index} className="rounded-xl border border-subtle bg-[#fafafa] p-3.5">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <p className="text-[12px] font-semibold text-primary">
                      {index + 1}. {item.source_name ?? "Unknown source"}
                    </p>
                    <span className="text-[11px] text-tertiary">
                      score {item.score ?? "—"}
                      {typeof (item as unknown as Record<string, unknown>).rerank_score === "number"
                        ? ` · rerank ${String((item as unknown as Record<string, unknown>).rerank_score)}`
                        : ""} · {item.scope ?? "source"}
                    </span>
                  </div>
                  <p className="mt-1.5 whitespace-pre-wrap text-[12.5px] leading-relaxed text-secondary">{item.text}</p>
                  <div className="mt-2 flex flex-wrap items-center gap-2 text-[11px] text-tertiary">
                    <span className="rounded-full bg-white px-2 py-0.5 font-mono">
                      {item.locator && Object.keys(item.locator).length > 0
                        ? Object.entries(item.locator)
                            .filter(([key]) => key !== "source_name")
                            .map(([key, value]) => `${key.replace(/_/g, " ")}: ${String(value)}`)
                            .join(" · ")
                        : "no locator"}
                    </span>
                    {item.source_id ? <Link href={`/documents/${item.source_id}`} className="link">Open source</Link> : null}
                  </div>
                </li>
              ))}
            </ol>
          )}
        </section>
      ) : null}
    </div>
  );
}

interface EvalCaseDraft {
  query: string;
  keywords: string;
}

interface EvalCaseResult {
  query: string;
  expected_keywords: string[];
  top_k: number;
  retrieved: number;
  hit: boolean;
  precision: number;
  recall: number;
  reciprocal_rank: number;
  ndcg: number;
  citation_accuracy: number;
  latency_ms: number;
  top_item?: { source_name?: string | null; locator?: Record<string, unknown> | null; score?: number | null };
}

export function KnowledgeEvaluation() {
  const { projects } = useProjects();
  const { notify } = useToast();
  const [projectId, setProjectId] = useState("");
  const [status, setStatus] = useState<Record<string, unknown> | null>(null);
  const [cases, setCases] = useState<EvalCaseDraft[]>([
    { query: "local model router capabilities", keywords: "model, capability, router" },
  ]);
  const [scopes, setScopes] = useState<string[]>(["source", "project", "product"]);
  const [topK, setTopK] = useState(5);
  const [rerank, setRerank] = useState(true);
  const [result, setResult] = useState<Record<string, unknown> | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => { if (!projectId && projects.length > 0) setProjectId(projects[0].id); }, [projects, projectId]);
  useEffect(() => {
    if (!projectId) return;
    api.ragStatus(projectId).then(setStatus).catch(() => setStatus(null));
  }, [projectId]);

  const updateCase = (index: number, patch: Partial<EvalCaseDraft>) => {
    setCases((current) => current.map((item, i) => (i === index ? { ...item, ...patch } : item)));
  };

  const run = async () => {
    if (!projectId) return;
    const payload = cases
      .map((item) => ({
        query: item.query.trim(),
        expected_keywords: item.keywords.split(",").map((word) => word.trim()).filter(Boolean),
      }))
      .filter((item) => item.query && item.expected_keywords.length > 0);
    if (payload.length === 0) {
      notify("Add at least one query with expected keywords.", "danger");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const response = await api.ragEvaluate({
        project_id: projectId,
        scopes,
        cases: payload,
        top_k: topK,
        rerank,
      });
      setResult(response);
    } catch (cause) {
      setError(cause instanceof ApiError ? cause.message : "Evaluation failed.");
    } finally {
      setBusy(false);
    }
  };

  const summary = (result?.summary as Record<string, number> | undefined) ?? null;
  const rows = (result?.results as EvalCaseResult[] | undefined) ?? [];

  return (
    <div className="page-shell">
      <PageHeader
        eyebrow="INTELLIGENCE — KNOWLEDGE"
        title="Retrieval evaluation"
        description="Measure recall, precision, MRR, nDCG, citation accuracy and latency on labelled queries against the real local index."
        actions={<Link href={`/knowledge/playground${projectId ? `?project=${projectId}` : ""}`} className="btn-secondary text-xs">Open playground</Link>}
      />
      {error ? <ErrorState message={error} /> : null}
      <section className="panel">
        <h2 className="panel-title">Dataset and settings</h2>
        <div className="mt-3 grid gap-3 sm:grid-cols-3">
          <div>
            <label className="label" htmlFor="eval-project">Project</label>
            <select id="eval-project" className="field" value={projectId} onChange={(event) => setProjectId(event.target.value)}>
              {projects.map((project) => <option key={project.id} value={project.id}>{project.name}</option>)}
            </select>
          </div>
          <div>
            <label className="label" htmlFor="eval-topk">Top K: {topK}</label>
            <input id="eval-topk" type="range" min={1} max={10} value={topK} onChange={(event) => setTopK(Number(event.target.value))} className="mt-3 w-full accent-[#fb0000]" />
          </div>
          <div className="flex flex-wrap items-end gap-3 pb-1">
            <label className="flex cursor-pointer items-center gap-1.5 text-[12.5px] text-secondary">
              <input type="checkbox" checked={rerank} onChange={(event) => setRerank(event.target.checked)} />
              Cross-encoder rerank
            </label>
            {["source", "project", "product"].map((scope) => (
              <label key={scope} className="flex cursor-pointer items-center gap-1.5 text-[12.5px] text-secondary">
                <input
                  type="checkbox"
                  checked={scopes.includes(scope)}
                  onChange={(event) => setScopes((current) => (event.target.checked ? [...current, scope] : current.filter((item) => item !== scope)))}
                />
                {scope}
              </label>
            ))}
          </div>
        </div>
        <div className="mt-4 space-y-2">
          {cases.map((item, index) => (
            <div key={index} className="grid gap-2 rounded-xl border border-subtle bg-[#fafafa] p-3 sm:grid-cols-[minmax(0,1fr)_minmax(0,1fr)_auto]">
              <div>
                <label className="label" htmlFor={`eval-query-${index}`}>Query {index + 1}</label>
                <input id={`eval-query-${index}`} className="field" value={item.query} onChange={(event) => updateCase(index, { query: event.target.value })} placeholder="What does the document say about…" />
              </div>
              <div>
                <label className="label" htmlFor={`eval-keywords-${index}`}>Expected keywords (comma separated)</label>
                <input id={`eval-keywords-${index}`} className="field" value={item.keywords} onChange={(event) => updateCase(index, { keywords: event.target.value })} placeholder="risk, mitigation, schedule" />
              </div>
              <button type="button" className="btn-ghost self-end text-xs" onClick={() => setCases((current) => current.filter((_, i) => i !== index))} disabled={cases.length <= 1}>Remove</button>
            </div>
          ))}
        </div>
        <div className="mt-3 flex flex-wrap items-center gap-2">
          <button type="button" className="btn-secondary text-xs" onClick={() => setCases((current) => [...current, { query: "", keywords: "" }])}>Add case</button>
          <button type="button" className="btn-primary text-xs" onClick={() => void run()} disabled={busy || !projectId}>{busy ? "Evaluating…" : "Run evaluation"}</button>
          <Link href="/evaluations" className="text-xs text-secondary underline-offset-2 hover:underline">Workspace evaluations</Link>
        </div>
        <div className="mt-4">
          <p className="text-[11.5px] text-secondary">Index status for the selected project</p>
          <StatusGrid status={status} />
        </div>
      </section>

      {summary && result ? (
        <>
          <section className="panel">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h2 className="panel-title">Measured results</h2>
              <span className="chip bg-[#f4f4f5] text-[#0a0a0a]">
                {summary.cases} case(s) · {Array.isArray(result.retrieval_modes) ? (result.retrieval_modes as string[]).join(", ") : "none"} · rerank {result.rerank_applied ? "applied" : "not applied"}
              </span>
            </div>
            <div className="mt-3 grid grid-cols-2 gap-2.5 sm:grid-cols-3 xl:grid-cols-6">
              {[
                ["Recall@K", summary.recall_at_k],
                ["Precision@K", summary.precision_at_k],
                ["MRR", summary.mrr],
                ["nDCG@K", summary.ndcg_at_k],
                ["Citation accuracy", summary.citation_accuracy],
                ["Latency mean / p95", `${summary.latency_ms_mean} / ${summary.latency_ms_p95} ms`],
              ].map(([label, value]) => (
                <div key={String(label)} className="rounded-xl border border-subtle bg-[#fafafa] p-3">
                  <p className="text-[11px] text-secondary">{label}</p>
                  <p className="mt-0.5 text-[18px] font-semibold text-primary">{String(value)}</p>
                </div>
              ))}
            </div>
            <p className="mt-2 text-[11.5px] text-tertiary">{String(result.ground_truth_basis ?? "")}. {String(result.note ?? "")}</p>
          </section>
          <section className="panel">
            <h2 className="panel-title">Per-case results</h2>
            <div className="mt-3 overflow-x-auto">
              <table className="min-w-full text-left text-[12px]">
                <thead>
                  <tr className="border-b border-subtle text-[11px] uppercase tracking-wide text-tertiary">
                    <th className="px-2 py-2 font-medium">Query</th>
                    <th className="px-2 py-2 font-medium">Hit</th>
                    <th className="px-2 py-2 font-medium">Retrieved</th>
                    <th className="px-2 py-2 font-medium">Precision</th>
                    <th className="px-2 py-2 font-medium">Recall</th>
                    <th className="px-2 py-2 font-medium">RR</th>
                    <th className="px-2 py-2 font-medium">nDCG</th>
                    <th className="px-2 py-2 font-medium">Citations</th>
                    <th className="px-2 py-2 font-medium">Latency</th>
                  </tr>
                </thead>
                <tbody>
                  {rows.map((row, index) => (
                    <tr key={index} className="border-b border-subtle/70">
                      <td className="max-w-[260px] px-2 py-2 text-primary">
                        <span className="block truncate font-medium">{row.query}</span>
                        <span className="block truncate text-[10.5px] text-tertiary">keywords: {row.expected_keywords.join(", ")}</span>
                      </td>
                      <td className="px-2 py-2 text-secondary">{row.hit ? "Yes" : "No"}</td>
                      <td className="px-2 py-2 text-secondary">{row.retrieved}</td>
                      <td className="px-2 py-2 text-secondary">{row.precision}</td>
                      <td className="px-2 py-2 text-secondary">{row.recall}</td>
                      <td className="px-2 py-2 text-secondary">{row.reciprocal_rank}</td>
                      <td className="px-2 py-2 text-secondary">{row.ndcg}</td>
                      <td className="px-2 py-2 text-secondary">{row.citation_accuracy}</td>
                      <td className="px-2 py-2 text-secondary">{row.latency_ms} ms</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>
        </>
      ) : null}
    </div>
  );
}

export function EvidenceCenter() {
  const { projects } = useProjects();
  const [projectId, setProjectId] = useState("");
  const [tasks, setTasks] = useState<Task[]>([]);
  const [taskId, setTaskId] = useState("");
  const [summary, setSummary] = useState<CesSummary | null>(null);
  const [claims, setClaims] = useState<CesClaim[]>([]);
  const [evidence, setEvidence] = useState<CesEvidence[]>([]);
  const [contradictions, setContradictions] = useState<CesContradiction[]>([]);
  const [entities, setEntities] = useState<CesEntity[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [loading, setLoading] = useState(false);
  const { notify } = useToast();

  useEffect(() => { if (!projectId && projects.length > 0) setProjectId(projects[0].id); }, [projects, projectId]);

  useEffect(() => {
    if (!projectId) return;
    let active = true;
    api.listTasks(projectId).then((result) => {
      if (!active) return;
      setTasks(result.items);
      setTaskId(result.items[0]?.id ?? "");
    }).catch(() => undefined);
    return () => { active = false; };
  }, [projectId]);

  const load = useCallback(async () => {
    if (!taskId) {
      setSummary(null); setClaims([]); setEvidence([]); setContradictions([]); setEntities([]);
      return;
    }
    setLoading(true);
    try {
      const results = await Promise.allSettled([
        api.getCesSummary(taskId),
        api.listClaims(taskId, { limit: 50 }),
        api.listEvidence(taskId, 50),
        api.listContradictions(taskId),
        api.listEntities(taskId),
      ]);
      if (results[0].status === "fulfilled") setSummary(results[0].value);
      if (results[1].status === "fulfilled") setClaims(results[1].value.items);
      if (results[2].status === "fulfilled") setEvidence(results[2].value.items);
      if (results[3].status === "fulfilled") setContradictions(results[3].value.items);
      if (results[4].status === "fulfilled") setEntities(results[4].value.items);
      setError(null);
    } catch (cause) {
      setError(cause instanceof ApiError ? cause.message : "Could not load evidence.");
    } finally {
      setLoading(false);
    }
  }, [taskId]);

  useEffect(() => { void load(); }, [load]);

  const build = async () => {
    if (!taskId) return;
    setBusy(true);
    try {
      const result = await api.buildCes(taskId);
      notify(`CES built: snapshot v${result.version}, ${result.evidence_created} evidence, ${result.claims_created} claims.`, "success");
      await load();
    } catch (cause) {
      notify(cause instanceof ApiError ? cause.message : "CES build failed.", "danger");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="page-shell">
      <PageHeader
        eyebrow="INTELLIGENCE"
        title="Evidence center"
        description="Inspect the Canonical Evidence State for any task: evidence records, claims, contradictions and entities."
        actions={<button type="button" className="btn-primary" onClick={() => void build()} disabled={busy || !taskId}>{busy ? "Building…" : "Build evidence"}</button>}
      />
      <div className="flex flex-col gap-2 rounded-card border border-subtle bg-white p-3 sm:flex-row">
        <select className="field mt-0 flex-1" value={projectId} onChange={(event) => setProjectId(event.target.value)} aria-label="Project">
          {projects.map((project) => <option key={project.id} value={project.id}>{project.name}</option>)}
        </select>
        <select className="field mt-0 flex-1" value={taskId} onChange={(event) => setTaskId(event.target.value)} aria-label="Task">
          {tasks.length === 0 ? <option value="">No tasks in project</option> : null}
          {tasks.map((task) => <option key={task.id} value={task.id}>{task.title}</option>)}
        </select>
      </div>
      {error ? <ErrorState message={error} /> : null}
      {loading ? <LoadingState label="Loading evidence…" /> : null}
      {!taskId && !loading ? <EmptyState title="No task selected" description="Create a task with sources to build and inspect evidence." /> : null}
      {summary ? (
        <>
          <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-5">
            {[
              ["Evidence", summary.evidence.total, "active " + summary.evidence.active],
              ["Claims", summary.claims.total, Object.entries(summary.claims.by_status).map(([k, v]) => `${k}: ${v}`).join(", ") || "none"],
              ["Contradictions", summary.contradictions.total, Object.entries(summary.contradictions.by_status).map(([k, v]) => `${k}: ${v}`).join(", ") || "none"],
              ["Entities", summary.entities.total, `${summary.relationships.total} relationships`],
              ["Timeline events", summary.timeline_events, "CES " + (summary.latest_snapshot ? `v${summary.latest_snapshot.version}` : "not built")],
            ].map(([label, value, hint]) => (
              <div key={String(label)} className="panel !p-4">
                <p className="text-[11px] text-secondary">{label}</p>
                <p className="mt-0.5 text-[22px] font-semibold text-primary">{value}</p>
                <p className="mt-0.5 truncate text-[10.5px] text-tertiary">{hint}</p>
              </div>
            ))}
          </div>
          <div className="grid gap-5 xl:grid-cols-[minmax(0,1fr)_minmax(0,1fr)]">
            <section className="panel">
              <h2 className="panel-title">Claims ({claims.length})</h2>
              {claims.length === 0 ? <p className="mt-2 text-[12.5px] text-secondary">No claims exist. Build evidence after understanding sources.</p> : (
                <ul className="mt-3 space-y-2">
                  {claims.slice(0, 20).map((claim) => (
                    <li key={claim.id} className="rounded-xl border border-subtle bg-[#fafafa] p-3">
                      <p className="text-[12.5px] leading-relaxed text-primary">{claim.text}</p>
                      <div className="mt-1.5 flex flex-wrap items-center gap-2">
                        <StatusBadge status={claim.verification_status} />
                        <span className="text-[10.5px] text-tertiary">{claim.claim_kind} · {claim.origin} · {claim.classification}</span>
                      </div>
                    </li>
                  ))}
                </ul>
              )}
            </section>
            <div className="flex flex-col gap-5">
              <section className="panel">
                <h2 className="panel-title">Evidence records ({evidence.length})</h2>
                {evidence.length === 0 ? <p className="mt-2 text-[12.5px] text-secondary">No evidence records.</p> : (
                  <ul className="mt-3 space-y-2">
                    {evidence.slice(0, 12).map((item) => (
                      <li key={item.id} className="rounded-xl border border-subtle p-3">
                        <Link href={`/evidence/${item.id}`} className="text-[12.5px] font-semibold text-primary hover:underline">
                          {item.evidence_kind} · {item.modality}
                        </Link>
                        <p className="mt-1 line-clamp-2 text-[11.5px] text-secondary">{item.text}</p>
                        <p className="mt-1 text-[10.5px] text-tertiary">{item.source_id} · classification {item.classification}</p>
                      </li>
                    ))}
                  </ul>
                )}
              </section>
              <section className="panel">
                <h2 className="panel-title">Contradictions ({contradictions.length}) and entities ({entities.length})</h2>
                {contradictions.length === 0 && entities.length === 0 ? <p className="mt-2 text-[12.5px] text-secondary">None detected.</p> : (
                  <div className="mt-3 space-y-3">
                    {contradictions.map((item) => (
                      <div key={item.id} className="rounded-xl border border-[#f0dcb8] bg-[#fffaf1] p-3 text-[12px] text-[#7b653f]">
                        <StatusBadge status={item.status} />
                        <p className="mt-1.5">{item.resolution_rationale || `${item.subject}: ${item.left_value} vs ${item.right_value}`}</p>
                      </div>
                    ))}
                    {entities.length > 0 ? (
                      <div className="flex flex-wrap gap-1.5">
                        {entities.slice(0, 30).map((entity) => (
                          <span key={entity.id} className="rounded-full border border-subtle bg-[#fafafa] px-2.5 py-1 text-[11px] text-secondary">
                            {entity.canonical_name} <span className="text-tertiary">· {entity.entity_type}</span>
                          </span>
                        ))}
                      </div>
                    ) : null}
                  </div>
                )}
              </section>
            </div>
          </div>
        </>
      ) : null}
    </div>
  );
}

export function EvidenceDetail({ id }: { id: string }) {
  const [data, setData] = useState<{ evidence: Record<string, unknown>; claims: Record<string, unknown>[]; history: Record<string, unknown>[] } | null>(null);
  const [context, setContext] = useState<Record<string, unknown> | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    api
      .getEvidence(id)
      .then(async (result) => {
        if (!active) return;
        setData(result);
        const ctx = await api.evidenceSourceContext(id).catch(() => null);
        if (active) setContext(ctx);
      })
      .catch((cause) => { if (active) setError(cause instanceof ApiError ? cause.message : "Could not load this evidence record."); })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, [id]);

  if (loading) return <div className="page-shell"><LoadingState label="Loading evidence…" /></div>;
  if (error || !data) return <div className="page-shell"><ErrorState message={error ?? "Evidence record not found."} /><Link href="/evidence" className="btn-secondary w-fit">Back to evidence center</Link></div>;
  const ev = data.evidence as {
    id?: string; task_id?: string; source_id?: string; modality?: string; evidence_kind?: string; text?: string; classification?: string; lifecycle_status?: string; created_at?: string; location?: Record<string, unknown>; provenance?: Record<string, unknown>;
  };

  return (
    <div className="page-shell">
      <PageHeader
        eyebrow="EVIDENCE RECORD"
        title={`${ev.evidence_kind ?? "Evidence"} · ${ev.modality ?? ""}`}
        description={`Record ${ev.id ?? id} · source ${ev.source_id ?? "—"}`}
        actions={<Link href="/evidence" className="btn-secondary text-xs">Evidence center</Link>}
      />
      <div className="grid gap-5 xl:grid-cols-[minmax(0,1.4fr)_minmax(0,1fr)]">
        <div className="flex flex-col gap-5">
          <section className="panel">
            <h2 className="panel-title">Evidence text</h2>
            <p className="mt-3 whitespace-pre-wrap rounded-xl border border-subtle bg-[#fafafa] p-4 text-[13px] leading-relaxed text-primary">{ev.text}</p>
          </section>
          <section className="panel">
            <h2 className="panel-title">Linked claims ({data.claims.length})</h2>
            {data.claims.length === 0 ? <p className="mt-2 text-[12.5px] text-secondary">No claims link to this evidence.</p> : (
              <ul className="mt-3 space-y-2">
                {data.claims.map((claim, index) => (
                  <li key={String(claim.id ?? index)} className="rounded-xl border border-subtle bg-[#fafafa] p-3">
                    <p className="text-[12.5px] text-primary">{String(claim.text ?? "")}</p>
                    <div className="mt-1.5 flex flex-wrap gap-2">
                      <StatusBadge status={String(claim.verification_status ?? "unknown")} />
                      <span className="text-[10.5px] text-tertiary">{String(claim.origin ?? "")} · {String(claim.classification ?? "")}</span>
                    </div>
                  </li>
                ))}
              </ul>
            )}
          </section>
        </div>
        <aside className="flex flex-col gap-5">
          <section className="panel">
            <h2 className="panel-title">Location and provenance</h2>
            <p className="mt-1 text-[11px] font-semibold text-secondary">Location</p>
            <pre className="mt-1 whitespace-pre-wrap rounded-lg bg-[#fafafa] p-2.5 font-mono text-[11px] text-secondary">{JSON.stringify(ev.location ?? {}, null, 2)}</pre>
            <p className="mt-3 text-[11px] font-semibold text-secondary">Provenance</p>
            <pre className="mt-1 whitespace-pre-wrap rounded-lg bg-[#fafafa] p-2.5 font-mono text-[11px] text-secondary">{JSON.stringify(ev.provenance ?? {}, null, 2)}</pre>
          </section>
          <section className="panel">
            <h2 className="panel-title">Record details</h2>
            <dl className="mt-3 grid gap-2 text-[12.5px]">
              {[
                ["Classification", ev.classification ?? "—"],
                ["Lifecycle", ev.lifecycle_status ?? "—"],
                ["Task", ev.task_id ?? "—"],
                ["Created", formatDateTime(ev.created_at)],
                ["History revisions", data.history.length],
              ].map(([label, value]) => (
                <div key={String(label)} className="flex justify-between gap-2"><dt className="text-secondary">{label}</dt><dd className="text-right text-primary">{String(value)}</dd></div>
              ))}
            </dl>
            {ev.task_id ? <Link href={`/tasks/${ev.task_id}`} className="link mt-3 inline-block text-xs font-medium">Open task</Link> : null}
            {ev.source_id ? <Link href={`/documents/${ev.source_id}`} className="link mt-2 block text-xs font-medium">Open source document</Link> : null}
          </section>
          {context ? (
            <section className="panel">
              <h2 className="panel-title">Source context</h2>
              <pre className="mt-2 max-h-[240px] overflow-auto whitespace-pre-wrap rounded-lg bg-[#fafafa] p-2.5 font-mono text-[10.5px] text-secondary">{JSON.stringify(context, null, 2)}</pre>
            </section>
          ) : null}
        </aside>
      </div>
    </div>
  );
}

"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";

import { ApiError, api } from "@/lib/api";
import { formatDateTime } from "@/lib/format";
import type {
  HardwareProfile,
  Health,
  ModelEntry,
  ModelsResponse,
  RouterMetrics,
  RouterRequestEntry,
} from "@/lib/types";

import { EmptyState, ErrorState, LoadingState, PageHeader } from "../empty-state";
import { StatusBadge } from "../status-badge";
import { useToast } from "../toast";

export function ModelsPage() {
  return (
    <div className="page-shell">
      <PageHeader
        eyebrow="AI INFRASTRUCTURE"
        title="Model hub"
        description="Local model registry, runtime state and enable controls. All inference uses the local Model Router."
        actions={
          <>
            <Link href="/models/runtime" className="btn-secondary text-xs">Runtime monitor</Link>
            <Link href="/models/router" className="btn-secondary text-xs">Model router</Link>
          </>
        }
      />
      <ModelAdminLazy />
    </div>
  );
}

import { ModelAdmin } from "../models/model-admin";
function ModelAdminLazy() {
  return <ModelAdmin />;
}

export function ModelDetail({ id }: { id: string }) {
  const { notify } = useToast();
  const [data, setData] = useState<ModelsResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      setData(await api.listModels());
      setError(null);
    } catch (cause) {
      setError(cause instanceof ApiError ? cause.message : "Could not load models.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => { void load(); }, [load]);

  const model: ModelEntry | undefined = data?.models.find((item) => item.id === id || item.name === id);

  const toggle = async () => {
    if (!model) return;
    setBusy(true);
    try {
      await api.setModelEnabled(model.id, !model.enabled);
      notify(model.enabled ? "Model disabled." : "Model enabled.", "success");
      await load();
    } catch (cause) {
      notify(cause instanceof ApiError ? cause.message : "Could not update the model.", "danger");
    } finally {
      setBusy(false);
    }
  };

  const unload = async () => {
    if (!model) return;
    setBusy(true);
    try {
      const result = await api.unloadModel(model.id);
      notify(result.unloaded ? "Model unloaded." : "Model was not loaded.", "info");
      await load();
    } catch (cause) {
      notify(cause instanceof ApiError ? cause.message : "Could not unload the model.", "danger");
    } finally {
      setBusy(false);
    }
  };

  if (loading && !data) return <div className="page-shell"><LoadingState label="Loading model…" /></div>;
  if (error) return <div className="page-shell"><ErrorState message={error} onRetry={() => void load()} /><Link href="/models" className="btn-secondary w-fit">Back to model hub</Link></div>;
  if (!model) return <div className="page-shell"><EmptyState title="Model not found" description="This model ID is not in the local registry." /><Link href="/models" className="btn-secondary w-fit">Back to model hub</Link></div>;

  return (
    <div className="page-shell">
      <PageHeader
        eyebrow="AI INFRASTRUCTURE — MODEL"
        title={model.name}
        description={model.notes || model.id}
        actions={
          <>
            <Link href="/models" className="btn-secondary text-xs">All models</Link>
            <button type="button" className="btn-secondary text-xs" onClick={() => void unload()} disabled={busy}>Unload</button>
            <button type="button" className="btn-primary text-xs" onClick={() => void toggle()} disabled={busy}>
              {model.enabled ? "Disable model" : "Enable model"}
            </button>
          </>
        }
      />
      <div className="grid gap-5 xl:grid-cols-[minmax(0,1.4fr)_minmax(0,1fr)]">
        <div className="flex flex-col gap-5">
          <section className="panel">
            <h2 className="panel-title">Model contract</h2>
            <dl className="mt-3 grid gap-2 text-[12.5px] sm:grid-cols-2">
              {[
                ["State", model.state], ["Enabled", model.enabled ? "Yes" : "No"], ["Runtime", model.runtime],
                ["Runtime reference", model.runtime_ref], ["Family", model.family ?? "—"], ["Context window", `${model.context_window} tokens`],
                ["Max output", `${model.max_output_default} tokens`], ["Quantization", model.quantization ?? "—"],
                ["Licence", model.licence], ["Licence review", model.licence_review],
              ].map(([label, value]) => (
                <div key={String(label)} className="flex justify-between gap-3 border-b border-subtle pb-1.5">
                  <dt className="text-secondary">{label}</dt><dd className="text-right text-primary">{String(value)}</dd>
                </div>
              ))}
            </dl>
            <h3 className="mt-4 text-[13px] font-semibold text-primary">Capabilities</h3>
            <div className="mt-1.5 flex flex-wrap gap-1.5">
              {model.capabilities.map((capability) => (
                <span key={capability} className="rounded-full border border-[#e4e4e7] bg-[#f4f4f5] px-2.5 py-0.5 text-[11px] font-medium text-[#0a0a0a]">{capability}</span>
              ))}
            </div>
            <h3 className="mt-4 text-[13px] font-semibold text-primary">Modalities</h3>
            <p className="mt-1 text-[12.5px] text-secondary">Input: {(model.modalities?.in ?? []).join(", ") || "—"} · Output: {(model.modalities?.out ?? []).join(", ") || "—"}</p>
          </section>
          <section className="panel">
            <h2 className="panel-title">Resource estimate</h2>
            <div className="mt-3 grid gap-2.5 sm:grid-cols-3">
              {[
                ["VRAM", model.resources.vram_gb_est], ["RAM", model.resources.ram_gb_est], ["Disk", model.resources.disk_gb],
              ].map(([label, value]) => (
                <div key={String(label)} className="rounded-xl border border-subtle bg-[#fafafa] p-3">
                  <p className="text-[11px] text-secondary">{label} (GB)</p>
                  <p className="mt-0.5 text-[18px] font-semibold text-primary">{value != null ? String(value) : "—"}</p>
                </div>
              ))}
            </div>
          </section>
        </div>
        <aside className="flex flex-col gap-5">
          <section className="panel">
            <h2 className="panel-title">Runtime health</h2>
            <dl className="mt-3 grid gap-2 text-[12.5px]">
              <div className="flex justify-between gap-2"><dt className="text-secondary">Gateway</dt><dd className="text-right text-primary">{data?.gateway.status ?? "—"}</dd></div>
              <div className="flex justify-between gap-2"><dt className="text-secondary">Runtime health</dt><dd className="text-right text-primary">{model.runtime_health}</dd></div>
              <div className="flex justify-between gap-2"><dt className="text-secondary">Active requests</dt><dd className="text-primary">{model.active_requests}</dd></div>
              <div className="flex justify-between gap-2"><dt className="text-secondary">Source</dt><dd className="truncate text-right text-primary">{model.source ?? "—"}</dd></div>
            </dl>
            <p className="mt-3 text-[11.5px] leading-relaxed text-tertiary">
              A model is routable only when it is enabled, licence-reviewed and installed in its runtime. This page never starts a download.
            </p>
            <div className="mt-3 flex flex-wrap gap-2">
              <Link href="/models/runtime" className="btn-soft !py-1.5 text-xs">Runtime monitor</Link>
              <Link href="/models/router" className="btn-secondary !py-1.5 text-xs">Router metrics</Link>
            </div>
          </section>
        </aside>
      </div>
    </div>
  );
}

export function RuntimeMonitor() {
  const [models, setModels] = useState<ModelsResponse | null>(null);
  const [hardware, setHardware] = useState<HardwareProfile | null>(null);
  const [health, setHealth] = useState<Health | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const { notify } = useToast();

  const load = useCallback(async () => {
    const results = await Promise.allSettled([api.listModels(), api.hardware(), api.health()]);
    if (results[0].status === "fulfilled") setModels(results[0].value);
    if (results[1].status === "fulfilled") setHardware(results[1].value);
    if (results[2].status === "fulfilled") setHealth(results[2].value);
    if (results.every((item) => item.status === "rejected")) setError("Cannot reach the local API.");
    else setError(null);
  }, []);

  useEffect(() => {
    void load();
    const timer = window.setInterval(load, 5000);
    return () => window.clearInterval(timer);
  }, [load]);

  const refresh = async () => {
    setBusy(true);
    try {
      await api.refreshModels();
      notify("Model registry refreshed.", "success");
      await load();
    } catch (cause) {
      notify(cause instanceof ApiError ? cause.message : "Refresh failed.", "danger");
    } finally {
      setBusy(false);
    }
  };

  const profile = hardware?.profile;

  return (
    <div className="page-shell">
      <PageHeader
        eyebrow="AI INFRASTRUCTURE"
        title="Runtime monitor"
        description="Live local runtime state, hardware profile and model queue. Values update every five seconds."
        actions={
          <>
            <button type="button" className="btn-primary text-xs" onClick={() => void refresh()} disabled={busy}>{busy ? "Refreshing…" : "Refresh registry"}</button>
            <Link href="/models" className="btn-secondary text-xs">Model hub</Link>
          </>
        }
      />
      {error ? <ErrorState message={error} /> : null}
      {!models && !error ? <LoadingState label="Reading runtime state…" /> : null}
      {models ? (
        <>
          <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
            {[
              ["Gateway", models.gateway.status, models.gateway.detail],
              ["Registered models", models.registered_count ?? models.models.length, `${models.models.filter((m) => m.enabled).length} enabled`],
              ["Available", models.available ? "Yes" : "No", "At least one model can answer"],
              ["Queue", models.queue ? `${models.queue.queue_depth} waiting · ${models.queue.active} active` : "—", models.queue ? `${models.queue.completed} completed` : "No queue data"],
            ].map(([label, value, hint]) => (
              <div key={String(label)} className="panel !p-4">
                <p className="text-[11px] text-secondary">{label}</p>
                <p className="mt-0.5 truncate text-[18px] font-semibold text-primary">{String(value)}</p>
                <p className="mt-0.5 truncate text-[10.5px] text-tertiary">{String(hint ?? "")}</p>
              </div>
            ))}
          </div>
          <div className="grid gap-5 xl:grid-cols-[minmax(0,1.4fr)_minmax(0,1fr)]">
            <section className="panel">
              <h2 className="panel-title">Model states</h2>
              <div className="mt-3 overflow-x-auto">
                <table className="min-w-full text-left text-[12.5px]">
                  <thead>
                    <tr className="border-b border-subtle text-[11px] uppercase tracking-wide text-tertiary">
                      <th className="px-2 py-2 font-medium">Model</th><th className="px-2 py-2 font-medium">Runtime</th><th className="px-2 py-2 font-medium">State</th><th className="px-2 py-2 font-medium">Health</th><th className="px-2 py-2 font-medium">Active</th><th className="px-2 py-2" />
                    </tr>
                  </thead>
                  <tbody>
                    {models.models.map((model) => (
                      <tr key={model.id} className="border-b border-subtle/70">
                        <td className="px-2 py-2"><Link href={`/models/${encodeURIComponent(model.id)}`} className="font-medium text-primary hover:underline">{model.name}</Link><span className="block text-[10.5px] text-tertiary">{model.id}</span></td>
                        <td className="px-2 py-2 text-secondary">{model.runtime}</td>
                        <td className="px-2 py-2"><StatusBadge status={model.state} /></td>
                        <td className="px-2 py-2 text-secondary">{model.runtime_health}</td>
                        <td className="px-2 py-2 text-secondary">{model.active_requests}</td>
                        <td className="px-2 py-2 text-right"><Link href={`/models/${encodeURIComponent(model.id)}`} className="link text-xs">Details</Link></td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              {models.models.length === 0 ? <EmptyState title="No models registered" description="The registry has no models yet." /> : null}
            </section>
            <aside className="flex flex-col gap-5">
              <section className="panel">
                <h2 className="panel-title">System health</h2>
                {health ? (
                  <ul className="mt-3 space-y-2 text-[12.5px]">
                    {Object.entries(health.components).map(([name, component]) => (
                      <li key={name} className="flex items-center justify-between gap-2"><span className="capitalize text-secondary">{name}</span><StatusBadge status={component.status} /></li>
                    ))}
                  </ul>
                ) : <p className="mt-2 text-[12.5px] text-secondary">Health unavailable.</p>}
              </section>
              <section className="panel">
                <h2 className="panel-title">Hardware profile</h2>
                {profile ? (
                  <dl className="mt-3 grid gap-2 text-[12.5px]">
                    {[
                      ["OS", `${profile.os_name} ${profile.os_version}`], ["Architecture", profile.architecture],
                      ["CPU", profile.cpu_model], ["Cores", `${profile.cpu_cores_physical ?? "—"} physical / ${profile.cpu_cores_logical ?? "—"} logical`],
                      ["RAM", profile.ram_total_gb != null ? `${profile.ram_total_gb} GB` : "—"],
                      ["GPU", profile.gpu_models.join(", ") || "None detected"],
                      ["VRAM", profile.gpu_vram_gb.filter((v) => v != null).map((v) => `${v} GB`).join(", ") || "—"],
                      ["Disk", profile.disk_free_gb != null ? `${profile.disk_free_gb} GB free of ${profile.disk_total_gb ?? "—"} GB` : "—"],
                    ].map(([label, value]) => (
                      <div key={String(label)} className="flex justify-between gap-3"><dt className="text-secondary">{label}</dt><dd className="max-w-[60%] text-right text-primary">{String(value)}</dd></div>
                    ))}
                  </dl>
                ) : <p className="mt-2 text-[12.5px] text-secondary">Hardware profile unavailable.</p>}
              </section>
            </aside>
          </div>
        </>
      ) : null}
    </div>
  );
}

export function ModelRouterPage() {
  const [metrics, setMetrics] = useState<RouterMetrics | null>(null);
  const [requests, setRequests] = useState<RouterRequestEntry[]>([]);
  const [models, setModels] = useState<ModelsResponse | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    const results = await Promise.allSettled([api.modelMetrics(), api.modelRequests(30), api.listModels()]);
    if (results[0].status === "fulfilled") setMetrics(results[0].value);
    if (results[1].status === "fulfilled") setRequests(results[1].value.items);
    if (results[2].status === "fulfilled") setModels(results[2].value);
    if (results.every((item) => item.status === "rejected")) setError("Cannot reach the local API.");
    else setError(null);
  }, []);

  useEffect(() => {
    void load();
    const timer = window.setInterval(load, 8000);
    return () => window.clearInterval(timer);
  }, [load]);

  return (
    <div className="page-shell">
      <PageHeader
        eyebrow="AI INFRASTRUCTURE"
        title="Model Router"
        description="Central local routing for every AI call: capability match, scheduling, fallback and request history."
        actions={<Link href="/models" className="btn-secondary text-xs">Model hub</Link>}
      />
      {error ? <ErrorState message={error} /> : null}
      {!metrics && !error ? <LoadingState label="Loading router metrics…" /> : null}
      {metrics ? (
        <>
          <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
            {[
              ["Requests sampled", metrics.sample_size, metrics.note],
              ["Active", metrics.scheduler.active, `Max concurrent ${metrics.scheduler.max_concurrent}`],
              ["Waiting", metrics.scheduler.waiting, `Queue depth ${metrics.scheduler.queue_depth}`],
              ["Completed", metrics.scheduler.completed, `Peak queue ${metrics.scheduler.peak_queue}`],
            ].map(([label, value, hint]) => (
              <div key={String(label)} className="panel !p-4">
                <p className="text-[11px] text-secondary">{label}</p>
                <p className="mt-0.5 text-[22px] font-semibold text-primary">{value}</p>
                <p className="mt-0.5 line-clamp-2 text-[10.5px] text-tertiary">{String(hint ?? "")}</p>
              </div>
            ))}
          </div>
          <section className="panel">
            <h2 className="panel-title">Per-model metrics</h2>
            {metrics.models.length === 0 ? <p className="mt-2 text-[12.5px] text-secondary">No model requests have been recorded in this window.</p> : (
              <div className="mt-3 overflow-x-auto">
                <table className="min-w-full text-left text-[12.5px]">
                  <thead><tr className="border-b border-subtle text-[11px] uppercase tracking-wide text-tertiary">
                    <th className="px-2 py-2 font-medium">Model</th><th className="px-2 py-2 font-medium">Requests</th><th className="px-2 py-2 font-medium">Failures</th><th className="px-2 py-2 font-medium">Success</th><th className="px-2 py-2 font-medium">p50</th><th className="px-2 py-2 font-medium">p95</th><th className="px-2 py-2 font-medium">Tokens</th>
                  </tr></thead>
                  <tbody>
                    {metrics.models.map((item) => (
                      <tr key={item.model_id} className="border-b border-subtle/70">
                        <td className="px-2 py-2 font-medium text-primary">{item.model_id}</td>
                        <td className="px-2 py-2 text-secondary">{item.requests}</td>
                        <td className="px-2 py-2 text-secondary">{item.failures}</td>
                        <td className="px-2 py-2 text-secondary">{Math.round((item.success_rate ?? 0) * 100)}%</td>
                        <td className="px-2 py-2 text-secondary">{item.p50_ms ?? "—"}</td>
                        <td className="px-2 py-2 text-secondary">{item.p95_ms ?? "—"}</td>
                        <td className="px-2 py-2 text-secondary">{item.completion_tokens}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>
          <div className="grid gap-5 xl:grid-cols-[minmax(0,1.5fr)_minmax(0,1fr)]">
            <section className="panel">
              <h2 className="panel-title">Recent routed requests</h2>
              {requests.length === 0 ? <p className="mt-2 text-[12.5px] text-secondary">No requests recorded.</p> : (
                <ul className="mt-3 space-y-2">
                  {requests.map((item) => (
                    <li key={item.request_id} className="rounded-xl border border-subtle bg-[#fafafa] px-3 py-2.5">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <span className="text-[12px] font-semibold text-primary">{item.capability} → {item.model_id ?? "no model"}</span>
                        <StatusBadge status={item.status} />
                      </div>
                      <p className="mt-1 text-[10.5px] text-tertiary">
                        {item.runtime ?? "runtime —"} · {item.total_ms} ms · {item.prompt_chars} prompt chars · completion {item.completion_tokens ?? "—"} tokens
                        {item.fallback_used ? " · fallback" : ""}{item.error_code ? ` · ${item.error_code}` : ""} · {formatDateTime(new Date(item.created_at * 1000).toISOString())}
                      </p>
                    </li>
                  ))}
                </ul>
              )}
            </section>
            <aside className="flex flex-col gap-5">
              <section className="panel">
                <h2 className="panel-title">Routing policy</h2>
                <p className="mt-2 text-[12.5px] leading-relaxed text-secondary">{metrics.note}</p>
                {models ? <p className="mt-2 text-[12px] text-secondary">{models.note}</p> : null}
                <p className="mt-2 text-[11.5px] leading-relaxed text-tertiary">
                  The router is configured in <code className="rounded bg-[#fafafa] px-1 text-[11px]">models/routing.yaml</code> and
                  the registry in <code className="rounded bg-[#fafafa] px-1 text-[11px]">models/registry.yaml</code>. Changes to routing
                  configuration are made on the backend, not from this page.
                </p>
              </section>
              <section className="panel">
                <h2 className="panel-title">Capabilities available now</h2>
                {models ? (
                  <div className="mt-2 flex flex-wrap gap-1.5">
                    {Array.from(new Set(models.models.filter((m) => m.enabled && ["AVAILABLE", "READY", "BUSY"].includes(m.state)).flatMap((m) => m.capabilities))).map((cap) => (
                      <span key={cap} className="rounded-full border border-[#e4e4e7] bg-[#f4f4f5] px-2.5 py-0.5 text-[11px] font-medium text-[#0a0a0a]">{cap}</span>
                    ))}
                  </div>
                ) : <p className="mt-2 text-[12.5px] text-secondary">No model data.</p>}
              </section>
            </aside>
          </div>
        </>
      ) : null}
    </div>
  );
}

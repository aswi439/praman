"use client";

import Link from "next/link";
import { ArrowUpRightIcon } from "lucide-react";
import { useReducedMotion } from "motion/react";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import type { CSSProperties } from "react";

import { api } from "@/lib/api";
import type { ArtifactEntry, TransformationRequest } from "@/lib/deliverable-types";
import { formatDateTime } from "@/lib/format";
import type { ReviewQueueItem } from "@/lib/review-types";
import type { Health, ModelsResponse, Project, Task } from "@/lib/types";

import { useAskDynamism } from "../assistant/ask-dynamism";
import { EmptyState } from "../empty-state";
import { useOptionalLanguage } from "../i18n/language-provider";
import {
  ArrowRightIcon,
  BoltIcon,
  CheckSealIcon,
  CpuIcon,
  FileTextIcon,
  FolderIcon,
  PlusIcon,
  ShieldIcon,
  SparklesIcon,
  UploadIcon,
} from "../icons";
import { StatusBadge } from "../status-badge";
import { UPROAR_SPIN_BURST, UproarBurstMark, UproarIntro } from "../ui/uproar-marketing-hero";

const DASHBOARD_UPROAR_CSS = `
[data-dynamism-uproar] {
  --uproar-accent: #fb0000;
  --uproar-on-accent: #ffffff;
  --uproar-accent-ink: #0a0a0a;
  --uproar-font-display: 'Archivo', 'Noto Sans Devanagari', 'Noto Sans Telugu', var(--font-sans), ui-sans-serif, system-ui, sans-serif;
  --uproar-font-body: 'Archivo', 'Noto Sans Devanagari', 'Noto Sans Telugu', var(--font-sans), ui-sans-serif, system-ui, sans-serif;
  --uproar-font-mono: 'JetBrains Mono', 'Noto Sans Devanagari', 'Noto Sans Telugu', var(--font-mono), ui-monospace, SFMono-Regular, monospace;
  --uproar-font-marker: 'Permanent Marker', 'Comic Sans MS', cursive;
  font-family: var(--uproar-font-body);
  color: #0a0a0a;
}
[data-dynamism-uproar] .uproar-display { font-family: var(--uproar-font-display); }
[data-dynamism-uproar] .uproar-mono { font-family: var(--uproar-font-mono); }
[data-dynamism-uproar] .uproar-marker { font-family: var(--uproar-font-marker); }
[data-dynamism-uproar] .uproar-condensed { font-stretch: 62%; }
[data-dynamism-uproar] .uproar-semi-condensed { font-stretch: 75%; }
[data-dynamism-uproar] .uproar-columns {
  position: absolute; inset: 0; pointer-events: none;
  background-image:
    linear-gradient(to right, currentColor 1px, transparent 1px),
    linear-gradient(to left, currentColor 1px, transparent 1px);
  background-size: calc(100% / 5) 100%, 100% 100%;
  background-repeat: repeat-x, no-repeat;
}
[data-dynamism-uproar] .uproar-grain {
  position: absolute; inset: 0; pointer-events: none; opacity: 0.22; mix-blend-mode: multiply;
  background-image: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='160' height='160'%3E%3Cfilter id='n'%3E%3CfeTurbulence type='fractalNoise' baseFrequency='0.85' numOctaves='2' stitchTiles='stitch'/%3E%3CfeColorMatrix values='0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0.09 0'/%3E%3C/filter%3E%3Crect width='100%25' height='100%25' filter='url(%23n)'/%3E%3C/svg%3E");
}
[data-dynamism-uproar] .uproar-spin { animation: uproar-dash-spin 8s linear infinite; }
@keyframes uproar-dash-spin { to { transform: rotate(360deg); } }

[data-dynamism-uproar] .uproar-btn { transition: color 300ms ease, transform 150ms ease; }
[data-dynamism-uproar] .uproar-btn-fill {
  position: absolute; right: 1.6rem; top: 50%; z-index: -1; width: 1rem; height: 1rem; border-radius: 999px;
  background-color: var(--uproar-accent);
  transform: translate(50%, -50%) scale(0);
  transition: transform 520ms cubic-bezier(0.22, 1, 0.36, 1);
}
[data-dynamism-uproar] .uproar-btn-label { display: inline-flex; overflow: hidden; line-height: 1.4; }
[data-dynamism-uproar] .uproar-btn-char {
  display: inline-block; text-shadow: 0 1.4em currentColor;
  transition: transform 420ms cubic-bezier(0.22, 1, 0.36, 1), color 300ms ease;
  transition-delay: calc(var(--i) * 16ms);
}
[data-dynamism-uproar] .uproar-btn-arrow { position: relative; width: 1.1em; height: 1.1em; overflow: hidden; }
[data-dynamism-uproar] .uproar-btn-arrow svg {
  position: absolute; inset: 0; width: 100%; height: 100%;
  transition: transform 380ms cubic-bezier(0.22, 1, 0.36, 1), color 300ms ease;
}
[data-dynamism-uproar] .uproar-btn-arrow svg:last-child { transform: translate(-110%, 110%); }
[data-dynamism-uproar] .uproar-btn:hover,
[data-dynamism-uproar] .uproar-btn:focus-visible { color: var(--uproar-accent-ink); }
[data-dynamism-uproar] .uproar-btn:hover .uproar-btn-fill,
[data-dynamism-uproar] .uproar-btn:focus-visible .uproar-btn-fill { transform: translate(50%, -50%) scale(36); }
[data-dynamism-uproar] .uproar-btn:hover .uproar-btn-char,
[data-dynamism-uproar] .uproar-btn:focus-visible .uproar-btn-char { transform: translateY(-1.4em); }
[data-dynamism-uproar] .uproar-btn:hover .uproar-btn-arrow svg:first-child,
[data-dynamism-uproar] .uproar-btn:focus-visible .uproar-btn-arrow svg:first-child { transform: translate(110%, -110%); }
[data-dynamism-uproar] .uproar-btn:hover .uproar-btn-arrow svg:last-child,
[data-dynamism-uproar] .uproar-btn:focus-visible .uproar-btn-arrow svg:last-child { transform: translate(0, 0); transition-delay: 90ms; }
[data-dynamism-uproar] .uproar-btn:active { transform: scale(0.98); }

[data-dynamism-uproar] .uproar-redraw::after {
  content: ''; position: absolute; left: 0; right: 0; bottom: 0.45em; height: 2.5px;
  background-color: var(--uproar-accent); transform-origin: right center;
}
[data-dynamism-uproar] .uproar-redraw:hover::after,
[data-dynamism-uproar] .uproar-redraw:focus-visible::after {
  animation: uproar-dash-redraw 620ms cubic-bezier(0.65, 0, 0.35, 1);
}
@keyframes uproar-dash-redraw {
  0% { transform: scaleX(1); transform-origin: right center; }
  50% { transform: scaleX(0); transform-origin: right center; }
  51% { transform-origin: left center; }
  100% { transform: scaleX(1); transform-origin: left center; }
}

[data-dynamism-uproar][data-intro="on"] [data-intro-target] { visibility: hidden; }
@media (prefers-reduced-motion: reduce) {
  [data-dynamism-uproar] .uproar-spin,
  [data-dynamism-uproar] .uproar-redraw:hover::after { animation: none; }
}
`;

function transformationHref(item: TransformationRequest): string {
  return `/transformations/${item.id}/workspace`;
}

function SectionHeader({
  title,
  subtitle,
  actionLabel,
  actionHref,
}: {
  title: string;
  subtitle?: string;
  actionLabel?: string;
  actionHref?: string;
}) {
  return (
    <div className="flex items-start justify-between gap-3 border-b border-[#e4e4e7] pb-3">
      <div className="min-w-0">
        <h2 className="uproar-display uproar-semi-condensed text-[19px] font-black uppercase tracking-[-0.02em] text-[#0a0a0a]">
          {title}
        </h2>
        {subtitle ? <p className="uproar-mono mt-0.5 text-[11px] tracking-[0.02em] text-[#52525b]">{subtitle}</p> : null}
      </div>
      {actionLabel && actionHref ? (
        <Link
          href={actionHref}
          className="uproar-mono inline-flex shrink-0 items-center gap-1 text-[11px] font-medium uppercase tracking-[0.1em] text-[#0a0a0a] transition-colors hover:text-[#fb0000]"
        >
          {actionLabel}
          <ArrowRightIcon size={12} />
        </Link>
      ) : null}
    </div>
  );
}

export function HomeDashboard() {
  const { setOpen } = useAskDynamism();
  const { locale, t } = useOptionalLanguage();
  const rootRef = useRef<HTMLDivElement>(null);
  const reduce = Boolean(useReducedMotion());
  const [introDone, setIntroDone] = useState(false);
  const [projects, setProjects] = useState<Project[]>([]);
  const [tasks, setTasks] = useState<Task[]>([]);
  const [transformations, setTransformations] = useState<TransformationRequest[]>([]);
  const [outputs, setOutputs] = useState<ArtifactEntry[]>([]);
  const [outputCount, setOutputCount] = useState<number | null>(null);
  const [reviews, setReviews] = useState<ReviewQueueItem[]>([]);
  const [reviewCount, setReviewCount] = useState<number | null>(null);
  const [health, setHealth] = useState<Health | null>(null);
  const [models, setModels] = useState<ModelsResponse | null>(null);
  const [offline, setOffline] = useState(false);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    if (reduce) setIntroDone(true);
  }, [reduce]);

  const handleIntroFinish = useCallback(() => {
    setIntroDone(true);
  }, []);

  useEffect(() => {
    let active = true;
    const load = async (background = false) => {
      if (background && typeof document !== "undefined" && document.hidden) return;
      const results = await Promise.allSettled([
        api.listProjects(),
        api.listTasks(undefined, { compact: true, limit: 50 }),
        api.listTransformations({ limit: 8, compact: true }),
        api.listArtifacts({ limit: 6 }),
        api.reviewQueue({ status: "AWAITING_HUMAN_REVIEW", limit: 5 }),
        api.health(),
        api.listModels(),
      ]);
      if (!active) return;
      const [p, t, tr, a, r, h, m] = results;
      if (p.status === "fulfilled") setProjects(p.value.items);
      if (t.status === "fulfilled") setTasks(t.value.items);
      if (tr.status === "fulfilled") setTransformations(tr.value.items);
      if (a.status === "fulfilled") {
        setOutputs(a.value.items);
        setOutputCount(a.value.count);
      }
      if (r.status === "fulfilled") {
        setReviews(r.value.items);
        setReviewCount(r.value.count);
      }
      if (h.status === "fulfilled") setHealth(h.value);
      if (m.status === "fulfilled") setModels(m.value);
      setOffline(results.slice(0, 3).every((item) => item.status === "rejected"));
      setLoading(false);
    };
    void load(false);
    const timer = window.setInterval(() => void load(true), 20000);
    return () => {
      active = false;
      window.clearInterval(timer);
    };
  }, []);

  const readyModels = useMemo(
    () => (models?.models ?? []).filter((model) => model.enabled && ["AVAILABLE", "READY", "BUSY"].includes(model.state)),
    [models],
  );
  const activeTransformations = transformations.filter(
    (item) => !["COMPLETED", "PARTIAL", "FAILED", "CANCELLED"].includes(item.status),
  );
  const pendingTasksCount = tasks.filter((task) => ["DRAFT", "QUEUED", "RUNNING"].includes(task.status)).length;
  const emptyWorkspace = !loading && projects.length === 0 && tasks.length === 0;

  const summaryStats = [
    {
      label: "Projects",
      value: projects.length,
      icon: FolderIcon,
      href: "/projects",
      iconWrap: "bg-[#0a0a0a] text-white",
    },
    {
      label: "Awaiting review",
      value: reviewCount ?? 0,
      icon: CheckSealIcon,
      href: "/review",
      iconWrap: "bg-[#fb0000] text-white",
    },
    {
      label: "Generated outputs",
      value: outputCount ?? 0,
      icon: FileTextIcon,
      href: "/outputs",
      iconWrap: "bg-[#0a0a0a] text-white",
    },
    {
      label: "Local models ready",
      value: readyModels.length,
      icon: CpuIcon,
      href: "/models",
      iconWrap: "bg-[#f4f4f5] text-[#0a0a0a] border border-[#d4d4d8]",
    },
  ];

  const queueCounts = [
    { label: "Pending tasks", value: pendingTasksCount, href: "/tasks", dot: "bg-[#0a0a0a]" },
    { label: "Active transformations", value: activeTransformations.length, href: "/tasks?view=active", dot: "bg-[#fb0000]" },
    { label: "Review queue", value: reviewCount ?? 0, href: "/review", dot: "bg-[#fb0000]" },
  ];

  const quickActions = [
    { label: "Upload a source document", href: "/transformations/new", icon: UploadIcon, hint: "Start a transformation" },
    {
      label: "Convert a file format",
      href: "/transformations/new?mode=convert",
      icon: BoltIcon,
      hint: "DOCX to PDF, XLSX to CSV and more",
    },
    { label: "Browse the deliverable catalogue", href: "/deliverables", icon: CheckSealIcon, hint: "165+ output types" },
    {
      label: "Test knowledge retrieval",
      href: "/knowledge/playground",
      icon: ShieldIcon,
      hint: "Ask ground questions in your sources",
    },
  ];

  const primaryLabel = "Create a transformation";

  return (
    <div
      ref={rootRef}
      data-dynamism-uproar=""
      data-intro={introDone ? undefined : "on"}
      className="page-shell relative"
    >
      <style>{DASHBOARD_UPROAR_CSS}</style>

      {/* Welcome & primary actions */}
      <section className="relative overflow-hidden rounded-2xl border-[1.5px] border-[#0a0a0a] bg-white px-6 py-7 shadow-[4px_4px_0_#0a0a0a] sm:px-8 sm:py-8">
        <div aria-hidden="true" className="uproar-columns text-[#e4e4e7]/80" />
        <div aria-hidden="true" className="uproar-grain" />

        <div className="relative flex flex-col gap-6 lg:flex-row lg:items-center lg:justify-between">
          <div className="max-w-2xl">
            <div className="flex flex-wrap items-center gap-3">
              <p className="uproar-mono flex items-center gap-2 text-[11.5px] font-medium uppercase tracking-[0.22em] text-[#0a0a0a]">
                <svg viewBox="0 0 32 32" aria-hidden="true" className="uproar-spin size-4 text-[#fb0000]">
                  <polygon points={UPROAR_SPIN_BURST} fill="currentColor" />
                </svg>
                YOUR WORKSPACE
              </p>
              <span className="h-3.5 w-px bg-[#d4d4d8]" aria-hidden="true" />
              <span data-intro-target="" className="inline-flex items-center gap-1.5 text-[#0a0a0a]">
                <span data-intro-mark="" className="block size-5 text-[#fb0000]">
                  <UproarBurstMark className="size-full" />
                </span>
                <span
                  data-intro-word=""
                  className="uproar-display uproar-semi-condensed text-[16px] font-black uppercase leading-none tracking-[-0.03em]"
                >
                  DYNAMISM<sup className="ml-0.5 text-[8px] font-semibold">®</sup>
                </span>
              </span>
            </div>

            <h1 className="uproar-display uproar-condensed mt-3 text-[34px] font-black uppercase leading-[0.88] tracking-[-0.03em] text-[#0a0a0a] sm:text-[44px]">
              Turn source material into{" "}
              <span className="mt-1 inline-block bg-[#fb0000] px-2.5 pb-1 pt-1.5 text-white">
                trusted deliverables.
              </span>
            </h1>

            <p className="mt-3.5 max-w-xl text-[14.5px] leading-relaxed text-[#0a0a0a]/75">
              Upload documents, add URLs or describe the goal. DYNAMISM prepares the sources, builds evidence
              and creates reviewable outputs with local AI only.
            </p>
          </div>

          <div className="flex shrink-0 flex-wrap items-center gap-6">
            <Link
              href="/transformations/new"
              aria-label={t(primaryLabel)}
              className="uproar-btn relative isolate flex h-12 items-center gap-2 overflow-hidden rounded-full bg-[#0a0a0a] px-6 text-[15px] font-medium text-white focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#0a0a0a] focus-visible:ring-offset-2"
            >
              <span aria-hidden="true" className="uproar-btn-fill" />
              <span className="sr-only">{t(primaryLabel)}</span>
              <span aria-hidden="true" data-no-translate="true" className="uproar-btn-label">
                {locale === "en" ? (
                  Array.from(primaryLabel).map((char, index) => (
                    <span key={index} style={{ "--i": index } as CSSProperties} className="uproar-btn-char">
                      {char === " " ? "\u00a0" : char}
                    </span>
                  ))
                ) : (
                  <span style={{ "--i": 0 } as CSSProperties} className="uproar-btn-char">
                    {t(primaryLabel)}
                  </span>
                )}
              </span>
              <span aria-hidden="true" className="uproar-btn-arrow">
                <ArrowUpRightIcon strokeWidth={2.2} />
                <ArrowUpRightIcon strokeWidth={2.2} />
              </span>
            </Link>

            <button
              type="button"
              onClick={() => setOpen(true)}
              className="uproar-redraw relative flex h-12 items-center gap-1.5 text-[15px] font-semibold text-[#0a0a0a] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#0a0a0a] focus-visible:ring-offset-2"
            >
              <SparklesIcon size={15} className="text-[#fb0000]" />
              Ask DYNAMISM
            </button>
          </div>
        </div>
      </section>

      {/* Workspace summary metrics */}
      <section aria-label="Workspace overview" className="grid grid-cols-2 gap-3.5 lg:grid-cols-4">
        {summaryStats.map((stat) => {
          const Icon = stat.icon;
          return (
            <Link
              key={stat.label}
              href={stat.href}
              className="group flex flex-col justify-between gap-3 rounded-2xl border border-[#d4d4d8] bg-white p-4 transition-all hover:border-[#0a0a0a] hover:shadow-[3px_3px_0_#0a0a0a]"
            >
              <div className="flex items-center justify-between gap-2">
                <span className={`flex h-9 w-9 items-center justify-center rounded-lg ${stat.iconWrap}`}>
                  <Icon size={17} />
                </span>
                <ArrowRightIcon
                  size={14}
                  className="text-[#71717a] transition-transform group-hover:translate-x-0.5 group-hover:text-[#fb0000]"
                />
              </div>
              <div>
                <p className="uproar-display uproar-condensed text-[34px] font-black leading-none tabular-nums tracking-[-0.02em] text-[#0a0a0a]">
                  {loading ? "—" : stat.value}
                </p>
                <p className="uproar-mono mt-2 text-[11px] font-medium uppercase tracking-[0.12em] text-[#52525b]">
                  {stat.label}
                </p>
              </div>
            </Link>
          );
        })}
      </section>

      {/* Live queue counters */}
      <section
        aria-label="Live workload summary"
        className="grid divide-y divide-[#e4e4e7] overflow-hidden rounded-2xl border border-[#d4d4d8] bg-white sm:grid-cols-3 sm:divide-x sm:divide-y-0"
      >
        {queueCounts.map((item) => (
          <Link
            key={item.label}
            href={item.href}
            className="flex items-center justify-between gap-3 px-4 py-3 transition-colors hover:bg-[#fafafa]"
          >
            <span className="uproar-mono flex items-center gap-2 text-[11.5px] font-medium uppercase tracking-[0.1em] text-[#52525b]">
              <span aria-hidden className={`h-2 w-2 rounded-full ${item.dot}`} />
              {item.label}
            </span>
            <span className="uproar-display uproar-condensed text-[22px] font-black tabular-nums leading-none text-[#0a0a0a]">
              {loading ? "—" : item.value}
            </span>
          </Link>
        ))}
      </section>

      {offline ? (
        <div
          role="alert"
          className="rounded-2xl border-[1.5px] border-[#fb0000] bg-[#fff5f5] px-4 py-3 text-sm font-medium text-[#990000]"
        >
          The DYNAMISM API is not reachable. Start the local stack (API, worker, model gateway, web) to load real data.
        </div>
      ) : null}

      {emptyWorkspace ? (
        <section className="rounded-2xl border-[1.5px] border-[#0a0a0a] bg-white p-5 shadow-[3px_3px_0_#0a0a0a]">
          <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
            <div>
              <p className="uproar-mono text-[11px] font-medium uppercase tracking-[0.18em] text-[#fb0000]">
                GET STARTED
              </p>
              <h2 className="uproar-display uproar-semi-condensed mt-1 text-[22px] font-black uppercase text-[#0a0a0a]">
                Your workspace is ready
              </h2>
              <p className="mt-1 max-w-2xl text-[13.5px] leading-relaxed text-[#52525b]">
                Step 1: create a project or use the default one. Step 2: add a source document. Step 3: choose a
                deliverable such as a technical report or a presentation. Step 4: review and approve the output.
              </p>
            </div>
            <div className="flex shrink-0 flex-wrap gap-2.5">
              <Link
                href="/transformations/new"
                className="inline-flex items-center gap-1.5 rounded-full bg-[#0a0a0a] px-4 py-2 text-sm font-medium text-white transition-colors hover:bg-[#fb0000]"
              >
                <PlusIcon size={15} /> Start now
              </Link>
              <Link
                href="/about"
                className="inline-flex items-center rounded-full border border-[#0a0a0a] bg-white px-4 py-2 text-sm font-medium text-[#0a0a0a] transition-colors hover:bg-[#fafafa]"
              >
                How it works
              </Link>
            </div>
          </div>
        </section>
      ) : null}

      {/* Main content */}
      <div className="grid min-w-0 items-start gap-5 xl:grid-cols-[minmax(0,1.6fr)_minmax(0,1fr)]">
        {/* Primary work column */}
        <div className="flex min-w-0 flex-col gap-5">
          <section className="min-w-0 overflow-hidden rounded-2xl border border-[#d4d4d8] bg-white p-5">
            <SectionHeader
              title="Recent transformations"
              subtitle="Live execution and generated outputs."
              actionLabel="View all"
              actionHref="/tasks"
            />
            <div className="mt-3.5">
              {loading ? (
                <div className="space-y-2.5">
                  <div className="skeleton h-14 w-full" />
                  <div className="skeleton h-14 w-full" />
                </div>
              ) : transformations.length === 0 ? (
                <EmptyState
                  title="No transformations yet"
                  description="Create a transformation to turn your documents into reports, briefings, presentations and more."
                  action={
                    <Link
                      href="/transformations/new"
                      className="mt-1 inline-flex items-center gap-1.5 rounded-full bg-[#0a0a0a] px-4 py-2 text-sm font-medium text-white transition-colors hover:bg-[#fb0000]"
                    >
                      <PlusIcon size={15} /> Create a transformation
                    </Link>
                  }
                />
              ) : (
                <ul className="divide-y divide-[#e4e4e7]">
                  {transformations.slice(0, 6).map((item) => (
                    <li key={item.id}>
                      <Link
                        href={transformationHref(item)}
                        className="group flex min-w-0 items-center justify-between gap-3 rounded-xl px-2 py-3 transition-colors hover:bg-[#fafafa]"
                      >
                        <span className="min-w-0 flex-1">
                          <span className="block truncate text-[14px] font-semibold text-[#0a0a0a] group-hover:text-[#fb0000]">
                            {item.request_text || item.deliverable_ids.join(", ") || item.id}
                          </span>
                          <span className="uproar-mono mt-0.5 block truncate text-[11px] text-[#52525b]">
                            {`${item.deliverable_ids.length} ${item.deliverable_ids.length === 1 ? "deliverable" : "deliverables"}`} ·{" "}
                            {`${item.artifact_count} ${item.artifact_count === 1 ? "artifact" : "artifacts"}`} ·{" "}
                            {formatDateTime(item.created_at)}
                          </span>
                        </span>
                        <StatusBadge status={item.status} />
                      </Link>
                    </li>
                  ))}
                </ul>
              )}
            </div>
          </section>

          <div className="grid min-w-0 gap-5 md:grid-cols-2">
            <section className="min-w-0 overflow-hidden rounded-2xl border border-[#d4d4d8] bg-white p-5">
              <SectionHeader title="Pending reviews" actionLabel="Open queue" actionHref="/review" />
              <div className="mt-3.5">
                {loading ? (
                  <div className="skeleton h-20 w-full" />
                ) : reviews.length === 0 ? (
                  <p className="rounded-xl bg-[#fafafa] px-3 py-4 text-[13px] text-[#52525b]">
                    Nothing is waiting for human review.
                  </p>
                ) : (
                  <ul className="divide-y divide-[#e4e4e7]">
                    {reviews.slice(0, 5).map((item) => (
                      <li key={item.version_id}>
                        <Link
                          href={`/review/${item.version_id}`}
                          className="group flex min-w-0 items-center justify-between gap-2.5 rounded-lg px-2 py-2.5 transition-colors hover:bg-[#fafafa]"
                        >
                          <span className="min-w-0 flex-1">
                            <span className="block truncate text-[13.5px] font-semibold text-[#0a0a0a]">
                              {item.title}
                            </span>
                            <span className="uproar-mono mt-0.5 block truncate text-[11px] text-[#52525b]">
                              {item.deliverable_id} · v{item.version_number}
                            </span>
                          </span>
                          <span className="uproar-mono shrink-0 whitespace-nowrap rounded-full border border-[#0a0a0a] bg-white px-2.5 py-0.5 text-[10.5px] font-medium uppercase tracking-[0.06em] text-[#0a0a0a] transition-colors group-hover:border-[#fb0000] group-hover:bg-[#fb0000] group-hover:text-white">
                            Review
                          </span>
                        </Link>
                      </li>
                    ))}
                  </ul>
                )}
              </div>
            </section>

            <section className="min-w-0 overflow-hidden rounded-2xl border border-[#d4d4d8] bg-white p-5">
              <SectionHeader title="Recent outputs" actionLabel="Open outputs" actionHref="/outputs" />
              <div className="mt-3.5">
                {loading ? (
                  <div className="skeleton h-20 w-full" />
                ) : outputs.length === 0 ? (
                  <p className="rounded-xl bg-[#fafafa] px-3 py-4 text-[13px] text-[#52525b]">
                    Generated files will appear here.
                  </p>
                ) : (
                  <ul className="divide-y divide-[#e4e4e7]">
                    {outputs.slice(0, 5).map((artifact) => (
                      <li key={artifact.id}>
                        <Link
                          href={`/outputs/${artifact.id}`}
                          className="group flex min-w-0 items-center justify-between gap-2.5 rounded-lg px-2 py-2.5 transition-colors hover:bg-[#fafafa]"
                        >
                          <span className="min-w-0 flex-1">
                            <span className="block truncate text-[13.5px] font-semibold text-[#0a0a0a] group-hover:text-[#fb0000]">
                              {artifact.filename}
                            </span>
                            <span className="uproar-mono mt-0.5 block truncate text-[11px] text-[#52525b]">
                              {artifact.format.toUpperCase()} · v{artifact.version} · {formatDateTime(artifact.created_at)}
                            </span>
                          </span>
                          <StatusBadge status={artifact.security_status || artifact.status} />
                        </Link>
                      </li>
                    ))}
                  </ul>
                )}
              </div>
            </section>
          </div>
        </div>

        {/* Shortcuts, projects & system column */}
        <div className="flex min-w-0 flex-col gap-5">
          <section className="min-w-0 overflow-hidden rounded-2xl border border-[#d4d4d8] bg-white p-5">
            <SectionHeader title="Quick actions" />
            <div className="mt-3.5 grid gap-2">
              {quickActions.map((action) => {
                const Icon = action.icon;
                return (
                  <Link
                    key={action.label}
                    href={action.href}
                    className="group flex items-center gap-3 rounded-xl border border-[#e4e4e7] px-3 py-2.5 transition-all hover:border-[#0a0a0a] hover:bg-[#fafafa]"
                  >
                    <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-[#0a0a0a] text-white transition-colors group-hover:bg-[#fb0000]">
                      <Icon size={15} />
                    </span>
                    <span className="min-w-0 flex-1">
                      <span className="block text-[13.5px] font-semibold text-[#0a0a0a]">{action.label}</span>
                      <span className="uproar-mono block truncate text-[10.5px] text-[#52525b]">{action.hint}</span>
                    </span>
                    <ArrowRightIcon
                      size={14}
                      className="shrink-0 text-[#71717a] transition-transform group-hover:translate-x-0.5 group-hover:text-[#fb0000]"
                    />
                  </Link>
                );
              })}
            </div>
          </section>

          <section className="min-w-0 overflow-hidden rounded-2xl border border-[#d4d4d8] bg-white p-5">
            <SectionHeader title="Recent projects" actionLabel="View all" actionHref="/projects" />
            <div className="mt-3.5">
              {loading ? (
                <div className="skeleton h-20 w-full" />
              ) : projects.length === 0 ? (
                <p className="rounded-xl bg-[#fafafa] px-3 py-4 text-[13px] text-[#52525b]">
                  No projects yet. Create one in Create or Projects.
                </p>
              ) : (
                <ul className="divide-y divide-[#e4e4e7]">
                  {projects.slice(0, 5).map((project) => (
                    <li key={project.id}>
                      <Link
                        href={`/projects/${project.id}`}
                        className="group flex items-center gap-2.5 rounded-lg px-2 py-2.5 transition-colors hover:bg-[#fafafa]"
                      >
                        <span className="flex h-7 w-7 shrink-0 items-center justify-center rounded-lg border border-[#d4d4d8] bg-[#fafafa] text-[#0a0a0a] transition-colors group-hover:border-[#0a0a0a] group-hover:bg-[#0a0a0a] group-hover:text-white">
                          <FolderIcon size={14} />
                        </span>
                        <span className="min-w-0 flex-1">
                          <span className="block truncate text-[13.5px] font-semibold text-[#0a0a0a]">
                            {project.name}
                          </span>
                          <span className="uproar-mono block truncate text-[11px] text-[#52525b]">
                            {project.description || "No description"}
                          </span>
                        </span>
                        <ArrowRightIcon
                          size={14}
                          className="shrink-0 text-[#71717a] transition-colors group-hover:text-[#fb0000]"
                        />
                      </Link>
                    </li>
                  ))}
                </ul>
              )}
            </div>
          </section>

          <section className="min-w-0 overflow-hidden rounded-2xl border border-[#d4d4d8] bg-white p-5">
            <SectionHeader title="System readiness" actionLabel="Details" actionHref="/settings/system" />
            {health ? (
              <div className="mt-3.5 space-y-2.5">
                <div className="divide-y divide-[#e4e4e7] rounded-xl border border-[#e4e4e7] bg-[#fafafa] px-3">
                  {Object.entries(health.components).map(([name, component]) => (
                    <div key={name} className="flex items-center justify-between gap-2 py-2 text-[13px]">
                      <span className="uproar-mono text-[12px] capitalize text-[#0a0a0a]">{name}</span>
                      <StatusBadge status={component.status} />
                    </div>
                  ))}
                </div>
                <div className="uproar-mono rounded-xl border border-[#e4e4e7] bg-white px-3 py-2.5 text-[11px] leading-relaxed text-[#52525b]">
                  {health.note}
                </div>
              </div>
            ) : (
              <p className="mt-3.5 text-[13px] text-[#52525b]">
                {loading ? "Checking system health…" : "System health is unavailable."}
              </p>
            )}
          </section>
        </div>
      </div>

      {!introDone && (
        <UproarIntro
          name="DYNAMISM"
          pace={1.2}
          rootRef={rootRef}
          onFinish={handleIntroFinish}
          className="!fixed !inset-0 !z-[100]"
        />
      )}
    </div>
  );
}

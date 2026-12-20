"use client";

import Link from "next/link";
import { ArrowUpRightIcon } from "lucide-react";
import { useEffect, useState, type CSSProperties, type ReactNode } from "react";

import { API_BASE, api, getSessionHeaders } from "@/lib/api";
import type { ArtifactEntry, ArtifactPreview } from "@/lib/deliverable-types";
import { formatBytes, formatDateTime } from "@/lib/format";
import type { Project, SupervisorReviewRequest, Task } from "@/lib/types";

import { useAskDynamism } from "../assistant/ask-dynamism";
import { EmptyState } from "../empty-state";
import { useOptionalLanguage } from "../i18n/language-provider";
import { ArrowRightIcon, ClockIcon, FolderIcon, ShieldIcon, SparklesIcon } from "../icons";
import { ContentPreview } from "../review/content-preview";
import GlassFolder, {
  hashString,
  type ArtPreset,
  type FolderArt,
  type FolderFile,
} from "../ui/glass-folder-cards";
import { UPROAR_SPIN_BURST, UproarBurstMark } from "../ui/uproar-marketing-hero";

const HERO_UPROAR_CSS = `
[data-dynamism-uproar] {
  --uproar-accent: #fb0000;
  --uproar-on-accent: #ffffff;
  --uproar-accent-ink: #0a0a0a;
  --uproar-font-display: 'Archivo', 'Noto Sans Devanagari', 'Noto Sans Telugu', var(--font-sans), ui-sans-serif, system-ui, sans-serif;
  --uproar-font-body: 'Archivo', 'Noto Sans Devanagari', 'Noto Sans Telugu', var(--font-sans), ui-sans-serif, system-ui, sans-serif;
  --uproar-font-mono: 'JetBrains Mono', 'Noto Sans Devanagari', 'Noto Sans Telugu', var(--font-mono), ui-monospace, SFMono-Regular, monospace;
  font-family: var(--uproar-font-body);
  color: #0a0a0a;
}
[data-dynamism-uproar] .uproar-display { font-family: var(--uproar-font-display); }
[data-dynamism-uproar] .uproar-mono { font-family: var(--uproar-font-mono); }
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
`;

export function WorkspaceHeroBox({
  eyebrow = "YOUR WORKSPACE",
  description = "Upload documents, add URLs or describe the goal. DYNAMISM prepares the sources, builds evidence and creates reviewable outputs with local AI only.",
  ctaLabel = "Create a transformation",
  ctaHref = "/supervisor-portal/create",
  extraAction,
}: {
  eyebrow?: string;
  description?: string;
  ctaLabel?: string;
  ctaHref?: string;
  extraAction?: ReactNode;
}) {
  const { setOpen } = useAskDynamism();
  const { locale, t } = useOptionalLanguage();
  return (
    <div data-dynamism-uproar="">
      <style>{HERO_UPROAR_CSS}</style>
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
                {eyebrow}
              </p>
              <span className="h-3.5 w-px bg-[#d4d4d8]" aria-hidden="true" />
              <span className="inline-flex items-center gap-1.5 text-[#0a0a0a]">
                <span className="block size-5 text-[#fb0000]">
                  <UproarBurstMark className="size-full" />
                </span>
                <span className="uproar-display uproar-semi-condensed text-[16px] font-black uppercase leading-none tracking-[-0.03em]">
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

            <p className="mt-3.5 max-w-xl text-[14.5px] leading-relaxed text-[#0a0a0a]/75">{description}</p>
          </div>

          <div className="flex shrink-0 flex-wrap items-center gap-4">
            {extraAction}
            <Link
              href={ctaHref}
              className="uproar-btn relative isolate flex h-12 items-center gap-2 overflow-hidden rounded-full bg-[#0a0a0a] px-6 text-[15px] font-medium text-white focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#0a0a0a] focus-visible:ring-offset-2"
            >
              <span aria-hidden="true" className="uproar-btn-fill" />
              <span className="sr-only">{t(ctaLabel)}</span>
              <span aria-hidden="true" data-no-translate="true" className="uproar-btn-label">
                {locale === "en" ? (
                  Array.from(ctaLabel).map((char, index) => (
                    <span key={index} style={{ "--i": index } as CSSProperties} className="uproar-btn-char">
                      {char === " " ? "\u00a0" : char}
                    </span>
                  ))
                ) : (
                  <span style={{ "--i": 0 } as CSSProperties} className="uproar-btn-char">
                    {t(ctaLabel)}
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
    </div>
  );
}

const UPROAR_FOLDER_ART: FolderArt = {
  style: "marble",
  colors: ["#fafafa", "#e4e4e7", "#0a0a0a", "#fb0000", "#ffffff"],
  scale: 0.7,
  warp: 3.1,
  angle: -0.5,
  gloss: 0.45,
  veins: 0.45,
};

const FOLDER_THEMES: { art: FolderArt; tone: "light" | "dark"; placement: "bottom-left" | "top-left" }[] = [
  { art: UPROAR_FOLDER_ART, tone: "dark", placement: "bottom-left" },
  { art: "ember", tone: "dark", placement: "bottom-left" },
  { art: "glacier", tone: "dark", placement: "top-left" },
  { art: "aurora", tone: "dark", placement: "bottom-left" },
  { art: "dusk", tone: "dark", placement: "bottom-left" },
  { art: "verdant", tone: "dark", placement: "bottom-left" },
];

const SHEET_PRESETS: ArtPreset[] = ["ember", "aurora", "dusk", "glacier", "verdant"];
const VISUAL_FORMATS = new Set(["png", "jpg", "jpeg", "svg", "webp", "gif", "html"]);

function buildFolderFiles(tasks: Task[], artifacts: ArtifactEntry[], mode: "admin" | "supervisor"): FolderFile[] {
  const seen = new Set<string>();
  const items: FolderFile[] = [];

  for (const task of tasks.slice(0, 4)) {
    for (const input of task.inputs ?? []) {
      const name = input.filename || input.label || input.url || "Source";
      const key = `in:${name}`;
      if (seen.has(key)) continue;
      seen.add(key);
      items.push({
        name,
        meta: input.size_bytes ? formatBytes(input.size_bytes) : input.kind.toUpperCase(),
        href: mode === "supervisor" ? undefined : `/tasks/${task.id}`,
      });
    }
  }

  for (const artifact of artifacts.slice(0, 6)) {
    const key = `out:${artifact.id}`;
    if (seen.has(key)) continue;
    seen.add(key);
    const isVisual = VISUAL_FORMATS.has(artifact.format.toLowerCase());
    items.push({
      name: artifact.filename,
      meta: `${artifact.format.toUpperCase()} · ${formatBytes(artifact.size_bytes)}`,
      href:
        mode === "supervisor"
          ? `/supervisor-portal/transformations/${artifact.transformation_id}`
          : `/outputs/${artifact.id}`,
      art: isVisual ? SHEET_PRESETS[hashString(artifact.filename) % SHEET_PRESETS.length] : undefined,
    });
  }

  return items;
}

export function ProjectFoldersAndAwaitingReviewsRow({
  mode,
  projects,
  tasks,
  artifacts,
  reviewRequests,
  onSelectProjectHref,
}: {
  mode: "admin" | "supervisor";
  projects: Project[];
  tasks: Task[];
  artifacts: ArtifactEntry[];
  reviewRequests: SupervisorReviewRequest[];
  onSelectProjectHref?: (project: Project) => string;
}) {
  const [filter, setFilter] = useState<"PENDING" | "ALL">("PENDING");

  const visibleReviews =
    filter === "PENDING"
      ? reviewRequests.filter((item) => item.status === "PENDING")
      : reviewRequests;

  const pendingCount = reviewRequests.filter((item) => item.status === "PENDING").length;

  return (
    <section
      aria-label="Project folders and awaiting supervisor reviews"
      className="grid grid-cols-1 gap-4 lg:grid-cols-2"
    >
      {/* 1st Half: Multiple Project Folder designs in a single horizontal row */}
      <div className="flex min-w-0 flex-col rounded-2xl border border-[#d4d4d8] bg-white p-5 shadow-panel">
        <div className="flex items-center justify-between gap-2 border-b border-[#e4e4e7] pb-3">
          <div className="flex items-center gap-2.5">
            <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-[#0a0a0a] text-white">
              <FolderIcon size={16} />
            </span>
            <div>
              <h2 className="panel-title !text-[16px]">Project Folders</h2>
              <p className="text-[11.5px] text-secondary">
                All workspace projects arranged in a single row. Click to open or fan files.
              </p>
            </div>
          </div>
          <Link href="/projects" className="font-mono text-[11px] font-semibold uppercase tracking-wider text-[#0a0a0a] hover:text-[#fb0000]">
            All projects →
          </Link>
        </div>

        {projects.length === 0 ? (
          <div className="mt-4">
            <EmptyState title="No projects yet" description="Create a project to see folders here." />
          </div>
        ) : (
          <div
            data-testid="project-folders-single-row"
            className="mt-4 flex flex-nowrap items-stretch gap-5 overflow-x-auto pb-3 pt-1"
          >
            {projects.map((project, index) => {
              const theme = FOLDER_THEMES[index % FOLDER_THEMES.length];
              const projTasks = tasks.filter((t) => t.project_id === project.id);
              const projArtifacts = artifacts.filter((a) => a.project_id === project.id);
              const files = buildFolderFiles(projTasks, projArtifacts, mode);
              const projectHref = onSelectProjectHref
                ? onSelectProjectHref(project)
                : `/projects/${project.id}`;
              return (
                <div
                  key={project.id}
                  className="flex shrink-0 flex-col items-center rounded-xl border border-[#e4e4e7] bg-[#fafafa] px-4 pb-3 pt-4 transition-colors hover:border-[#0a0a0a]"
                >
                  <GlassFolder
                    label={project.name}
                    meta={`${files.length} file${files.length === 1 ? "" : "s"}`}
                    tone={theme.tone}
                    art={theme.art}
                    seed={index * 17 + 5}
                    files={files}
                    action="none"
                    labelPlacement={theme.placement}
                    width={165}
                  />
                  <div className="mt-3 flex w-full items-center justify-between gap-2 border-t border-[#e4e4e7] pt-2 text-[11px]">
                    <span className="truncate font-medium text-secondary">
                      {`${projTasks.length} ${projTasks.length === 1 ? "task" : "tasks"}`}
                    </span>
                    <Link
                      href={projectHref}
                      className="font-mono text-[10.5px] font-semibold uppercase tracking-wider text-[#fb0000] hover:underline"
                    >
                      Open
                    </Link>
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </div>

      {/* 2nd Half (aside): Awaiting Reviews requested by multiple supervisors */}
      <div
        id="awaiting-reviews"
        className="flex min-w-0 flex-col rounded-2xl border border-[#d4d4d8] bg-white p-5 shadow-panel"
      >
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#e4e4e7] pb-3">
          <div className="flex items-center gap-2.5">
            <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-[#fb0000] text-white">
              <ShieldIcon size={16} />
            </span>
            <div>
              <h2 className="panel-title !text-[16px]">Awaiting Reviews</h2>
              <p className="text-[11.5px] text-secondary">
                {mode === "admin"
                  ? "Requests submitted by supervisors. Click any item to inspect & approve."
                  : "Security review requests raised by supervisors to Admin."}
              </p>
            </div>
          </div>

          <div className="flex items-center gap-1 rounded-full border border-[#e4e4e7] bg-[#fafafa] p-0.5 font-mono text-[10.5px]">
            <button
              type="button"
              onClick={() => setFilter("PENDING")}
              className={`rounded-full px-2.5 py-1 font-semibold uppercase transition-colors ${
                filter === "PENDING" ? "bg-[#0a0a0a] text-white" : "text-secondary hover:text-primary"
              }`}
            >
              Awaiting ({pendingCount})
            </button>
            <button
              type="button"
              onClick={() => setFilter("ALL")}
              className={`rounded-full px-2.5 py-1 font-semibold uppercase transition-colors ${
                filter === "ALL" ? "bg-[#0a0a0a] text-white" : "text-secondary hover:text-primary"
              }`}
            >
              All ({reviewRequests.length})
            </button>
          </div>
        </div>

        {visibleReviews.length === 0 ? (
          <div className="mt-4 flex flex-1 items-center justify-center">
            <EmptyState
              title={filter === "PENDING" ? "No awaiting supervisor reviews" : "No supervisor review requests yet"}
              description={
                mode === "admin"
                  ? "When a supervisor flags a security-restricted output for review, it appears here."
                  : "When a generated output triggers a security reason, submit it for Admin approval to see it listed here."
              }
            />
          </div>
        ) : (
          <ul className="mt-3 max-h-[340px] space-y-2.5 overflow-y-auto pr-1">
            {visibleReviews.map((item) => {
              const targetHref =
                mode === "admin"
                  ? `/supervisor/tasks/${item.id}`
                  : `/supervisor-portal/transformations/${item.transformation_id}`;
              const statusTone =
                item.status === "APPROVED"
                  ? "border-[#bbf7d0] bg-[#f0fdf4] text-[#15803d]"
                  : item.status === "REJECTED"
                    ? "border-[#fecaca] bg-[#fff1f2] text-[#b91c1c]"
                    : "border-[#fed7aa] bg-[#fff7ed] text-[#c2410c]";
              return (
                <li key={item.id}>
                  <Link
                    href={targetHref}
                    className="group block rounded-xl border border-[#e4e4e7] bg-[#fafafa] p-3.5 transition-all hover:border-[#0a0a0a] hover:bg-white hover:shadow-[2px_2px_0_#0a0a0a]"
                  >
                    <div className="flex flex-wrap items-start justify-between gap-2">
                      <div className="min-w-0 flex-1">
                        <div className="flex flex-wrap items-center gap-2">
                          <span className="truncate text-[13px] font-semibold text-[#0a0a0a]">
                            {item.deliverable_name}
                          </span>
                          {item.output_format ? (
                            <span className="rounded bg-[#e4e4e7] px-1.5 py-0.5 font-mono text-[9.5px] font-semibold text-[#0a0a0a]">
                              {item.output_format}
                            </span>
                          ) : null}
                        </div>
                        <p className="mt-1 font-mono text-[10.5px] text-secondary">
                          Supervisor: <strong className="text-[#0a0a0a]">{item.supervisor_name}</strong> ·{" "}
                          {item.supervisor_emp_id} (@{item.supervisor_user_id}) · Project: {item.project_name}
                        </p>
                      </div>
                      <span className={`shrink-0 rounded-full border px-2 py-0.5 font-mono text-[10px] font-semibold uppercase ${statusTone}`}>
                        {item.status === "PENDING" ? "Awaiting Review" : item.status}
                      </span>
                    </div>

                    {item.security_reasons.length > 0 ? (
                      <p className="mt-2 line-clamp-2 rounded-lg border border-[#fecaca] bg-[#fff5f5] px-2.5 py-1.5 text-[11px] text-[#991b1b]">
                        Security reason ({item.security_outcome}): {item.security_reasons[0]}
                      </p>
                    ) : null}

                    <div className="mt-2 flex items-center justify-between text-[10.5px] text-tertiary">
                      <span className="inline-flex items-center gap-1">
                        <ClockIcon size={12} />
                        {formatDateTime(item.created_at)}
                      </span>
                      <span className="inline-flex items-center gap-1 font-mono font-semibold text-[#0a0a0a] group-hover:text-[#fb0000]">
                        {mode === "admin" ? "Inspect & approve" : "Open output"}
                        <ArrowRightIcon size={12} />
                      </span>
                    </div>
                  </Link>
                </li>
              );
            })}
          </ul>
        )}
      </div>
    </section>
  );
}

const PREVIEWABLE_IMAGE = new Set(["png", "jpg", "jpeg", "webp", "svg"]);

export function ArtifactBlobPreview({
  artifact,
  confirmSecurity = false,
  lockedMessage,
}: {
  artifact: ArtifactEntry;
  confirmSecurity?: boolean;
  lockedMessage?: string | null;
}) {
  const fmt = artifact.format.toLowerCase();
  const isImage = PREVIEWABLE_IMAGE.has(fmt);
  const isPdf = fmt === "pdf";
  const [blobUrl, setBlobUrl] = useState<string | null>(null);
  const [textPreview, setTextPreview] = useState<ArtifactPreview | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (lockedMessage) {
      setBlobUrl(null);
      setTextPreview(null);
      return;
    }
    let active = true;
    let createdUrl: string | null = null;

    if (isImage || isPdf) {
      const qs = confirmSecurity ? "?confirm_security=1" : "";
      fetch(`${API_BASE}/artifacts/${encodeURIComponent(artifact.id)}/download${qs}`, {
        headers: getSessionHeaders(),
        credentials: "include",
        cache: "no-store",
      })
        .then(async (res) => {
          if (!res.ok) {
            throw new Error(`Preview unavailable (HTTP ${res.status})`);
          }
          const blob = await res.blob();
          if (!active) return;
          createdUrl = URL.createObjectURL(blob);
          setBlobUrl(createdUrl);
        })
        .catch((err: unknown) => {
          if (active) setError(err instanceof Error ? err.message : "Preview unavailable.");
        });
    } else {
      api
        .previewArtifact(artifact.id)
        .then((res) => {
          if (active) setTextPreview(res);
        })
        .catch(() => {
          if (active) setError("Text preview unavailable for this artifact.");
        });
    }

    return () => {
      active = false;
      if (createdUrl) URL.revokeObjectURL(createdUrl);
    };
  }, [artifact.id, confirmSecurity, isImage, isPdf, lockedMessage]);

  if (lockedMessage) {
    return (
      <div className="rounded-xl border border-[#fecaca] bg-[#fff5f5] px-4 py-3 text-xs text-[#991b1b]">
        {lockedMessage}
      </div>
    );
  }
  if (error) {
    return <p className="text-xs text-secondary">{error}</p>;
  }
  if (isImage) {
    if (!blobUrl) return <p className="text-xs text-tertiary">Loading preview image…</p>;
    return (
      <div className="overflow-hidden rounded-xl border border-[#e4e4e7] bg-[#fafafa] p-2">
        {/* eslint-disable-next-line @next/next/no-img-element */}
        <img src={blobUrl} alt={artifact.filename} className="max-h-[420px] w-full object-contain" />
      </div>
    );
  }
  if (isPdf) {
    if (!blobUrl) return <p className="text-xs text-tertiary">Loading PDF preview…</p>;
    return (
      <div className="overflow-hidden rounded-xl border border-[#e4e4e7] bg-[#fafafa]">
        <iframe title={artifact.filename} src={blobUrl} className="h-[460px] w-full border-0" />
      </div>
    );
  }
  if (textPreview?.preview_available && textPreview.preview_text) {
    let parsed: Record<string, unknown> | null = null;
    try {
      const val = JSON.parse(textPreview.preview_text);
      if (val && typeof val === "object") parsed = val as Record<string, unknown>;
    } catch {
      parsed = null;
    }
    return parsed ? (
      <ContentPreview content={parsed} />
    ) : (
      <pre
        data-no-translate="true"
        className="max-h-[360px] overflow-auto whitespace-pre-wrap rounded-xl border border-[#e4e4e7] bg-[#fafafa] p-3 text-xs text-primary"
      >
        {textPreview.preview_text}
      </pre>
    );
  }
  return <p className="text-xs text-tertiary">Download the file once cleared to inspect full binary contents.</p>;
}

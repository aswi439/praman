"use client";

import { useCallback, useEffect, useId, useMemo, useRef, useState } from "react";
import { AnimatePresence, motion, useReducedMotion } from "motion/react";
import {
  AlertCircleIcon,
  ArrowRightIcon,
  ArrowUpIcon,
  CheckIcon,
  ClipboardTypeIcon,
  FolderIcon,
  GlobeIcon,
  Link2Icon,
  PlayIcon,
  PlusIcon,
  RefreshCwIcon,
  ShieldCheckIcon,
  SparklesIcon,
  UploadCloudIcon,
  XIcon,
} from "lucide-react";

import { ApiError, api } from "@/lib/api";
import { formatBytes } from "@/lib/format";
import type { Project, StoredFile, UrlCheck } from "@/lib/types";

export type SourceTab = "files" | "url" | "text";

export interface UploadQueueItem {
  id: string;
  file: File;
  name: string;
  sizeBytes: number;
  ext: string;
  previewUrl?: string;
  status: "queued" | "uploading" | "done" | "error";
  progress: number;
  error?: string;
  stored?: StoredFile;
}

type StageActorPhase = "staging" | "entering" | "rejected" | "emerging";

interface StageActor {
  id: string;
  key: string;
  ext: string;
  label: string;
  previewUrl?: string;
  phase: StageActorPhase;
  slotIndex: number;
  totalCount: number;
}

interface DockingFlight {
  id: string;
  landKey: string;
  ext: string;
  previewUrl?: string;
  startX: number;
  startY: number;
  midX: number;
  midY: number;
  endX: number;
  endY: number;
  rotateStart: number;
}

export interface NotebookSourceStudioProps {
  projects: Project[];
  projectId: string;
  onProjectChange: (projectId: string) => void;
  newProjectName: string;
  onNewProjectNameChange: (value: string) => void;
  onCreateProject: () => Promise<void> | void;
  files: StoredFile[];
  onAddStoredFile: (stored: StoredFile) => void;
  onRemoveFile: (sha256: string) => void;
  urls: string[];
  urlInput: string;
  onUrlInputChange: (value: string) => void;
  urlChecks: Record<string, UrlCheck | "checking">;
  onAddUrl: () => Promise<{ url: string; ok: boolean } | null> | void;
  onRetryUrl: (url: string) => Promise<boolean> | void;
  onRemoveUrl: (url: string) => void;
  sourceText: string;
  onSourceTextChange: (value: string) => void;
  title: string;
  onTitleChange: (value: string) => void;
  prompt: string;
  onPromptChange: (value: string) => void;
  objective: string;
  onObjectiveChange: (value: string) => void;
  canContinue: boolean;
  onContinue: () => void;
  onUploadingChange?: (uploading: boolean) => void;
  onError: (message: string | null) => void;
  onNotify: (message: string, tone?: "info" | "success" | "danger") => void;
}

const EASE = [0.22, 1, 0.36, 1] as const;

const sleep = (ms: number) => new Promise<void>((resolve) => window.setTimeout(resolve, ms));

function fileExt(name: string): string {
  const parts = name.split(".");
  if (parts.length < 2) return "FILE";
  return (parts.pop() ?? "FILE").toUpperCase().slice(0, 5);
}

function extBadgeColor(ext: string): string {
  switch (ext) {
    case "PDF":
      return "#ef4444";
    case "PNG":
    case "JPG":
    case "JPEG":
    case "WEBP":
      return "#2563eb";
    case "MP4":
    case "MOV":
      return "#18181b";
    case "XLSX":
    case "CSV":
      return "#16a34a";
    case "DOCX":
    case "MD":
      return "#4f46e5";
    case "URL":
      return "#0284c7";
    case "TXT":
      return "#0a0a0a";
    default:
      return "#3f3f46";
  }
}

function hostnameLabel(raw: string): string {
  try {
    return new URL(raw).hostname.replace(/^www\./, "");
  } catch {
    return raw;
  }
}

/**
 * Tactile mini document/media card matching the video's paper cards and thumbnails.
 */
function FormatMiniCard({
  ext,
  previewUrl,
  error,
  compact = false,
}: {
  ext: string;
  previewUrl?: string;
  error?: boolean;
  compact?: boolean;
}) {
  const badgeColor = extBadgeColor(ext);
  const isVideo = ext === "MP4" || ext === "MOV";
  const sizeClass = compact ? "h-9 w-9 rounded-lg" : "h-[64px] w-[54px] rounded-[11px]";

  return (
    <div
      className={`relative flex shrink-0 select-none flex-col items-center justify-center overflow-hidden border border-black/[0.08] bg-white shadow-[0_10px_22px_-8px_rgba(15,23,42,0.26)] ${sizeClass}`}
    >
      {previewUrl ? (
        <>
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img src={previewUrl} alt="" className="h-full w-full object-cover" />
          {!compact ? (
            <span className="absolute bottom-1 left-1/2 -translate-x-1/2 rounded bg-black/75 px-1.5 py-[1px] font-mono text-[7.5px] font-bold tracking-wider text-white backdrop-blur-sm">
              {ext}
            </span>
          ) : null}
        </>
      ) : isVideo ? (
        <div className="relative flex h-full w-full flex-col items-center justify-center bg-gradient-to-br from-[#334155] via-[#1e293b] to-[#0f172a] text-white">
          <span className={`flex items-center justify-center rounded-full bg-white/25 backdrop-blur-sm ${compact ? "h-4 w-4" : "h-6 w-6"}`}>
            <PlayIcon size={compact ? 9 : 11} className="translate-x-[1px] fill-white text-white" />
          </span>
          {!compact ? (
            <span className="mt-1 rounded bg-black/65 px-1.5 py-[1px] font-mono text-[7px] font-bold tracking-wider text-white">
              {ext}
            </span>
          ) : null}
        </div>
      ) : ext === "URL" ? (
        <div className="flex h-full w-full flex-col items-center justify-between bg-gradient-to-b from-[#f0f9ff] to-[#e0f2fe] p-1.5">
          {!compact ? (
            <div className="mt-0.5 flex w-full flex-col gap-0.5 px-0.5">
              <span className="h-1 w-3/4 rounded-full bg-[#bae6fd]" />
              <span className="h-1 w-full rounded-full bg-[#bae6fd]" />
            </div>
          ) : null}
          <GlobeIcon size={compact ? 14 : 16} className="text-[#0284c7]" />
          {!compact ? (
            <span
              className="rounded px-1.5 py-[1px] font-mono text-[7px] font-bold tracking-wider text-white shadow-sm"
              style={{ backgroundColor: badgeColor }}
            >
              URL
            </span>
          ) : null}
        </div>
      ) : (
        <div className="flex h-full w-full flex-col justify-between bg-white p-1.5">
          {compact ? (
            <div className="flex h-full w-full flex-col items-center justify-center gap-0.5">
              <div className="flex items-end gap-[2px]">
                <span className="h-2 w-[2px] rounded-full bg-[#cbd5e1]" />
                <span className="h-2.5 w-[2px] rounded-full" style={{ backgroundColor: badgeColor }} />
                <span className="h-1.5 w-[2px] rounded-full bg-[#94a3b8]" />
              </div>
              <span className="font-mono text-[6px] font-extrabold tracking-tight" style={{ color: badgeColor }}>
                {ext.slice(0, 4)}
              </span>
            </div>
          ) : (
            <>
              <div className="space-y-1 px-0.5 pt-0.5">
                <span className="block h-[2.5px] w-6 rounded-full bg-[#cbd5e1]" />
                <span className="block h-[2px] w-8 rounded-full bg-[#e2e8f0]" />
              </div>
              <div className="flex items-end justify-center gap-[2.5px] py-0.5">
                <span className="h-2 w-[3.5px] rounded-sm bg-[#e2e8f0]" />
                <span className="h-3.5 w-[3.5px] rounded-sm bg-[#334155]" />
                <span className="h-1.5 w-[3.5px] rounded-sm bg-[#94a3b8]" />
                <span className="h-4 w-[3.5px] rounded-sm" style={{ backgroundColor: badgeColor }} />
              </div>
              <span
                className="mx-auto inline-block rounded px-1.5 py-[1px] font-mono text-[7px] font-extrabold tracking-wider text-white"
                style={{ backgroundColor: badgeColor }}
              >
                {ext}
              </span>
            </>
          )}
        </div>
      )}

      {error ? (
        <span className="absolute -right-1.5 -top-1.5 flex h-5 w-5 items-center justify-center rounded-full border-2 border-white bg-[#ef4444] text-[10px] font-black text-white shadow">
          !
        </span>
      ) : null}
    </div>
  );
}

const CLOUD_PATH =
  "M37 86h67c14.9 0 26-10.9 26-24.6 0-12.5-9.4-22.8-21.6-24.3C104.2 21.8 90.3 11 73.8 11c-18.8 0-34.2 13.8-36.4 31.8C24.7 44.3 15 54.8 15 67.5 15 78.2 24.4 86 37 86Z";

/**
 * 3D-shaded glossy upload cloud sized cleanly for the wide compact hero stage.
 */
function AnimatedCloud({
  stage,
  progress,
  dragOver,
  rippleKey,
  reducedMotion,
}: {
  stage: "idle" | "uploading" | "done" | "error";
  progress: number;
  dragOver: boolean;
  rippleKey: number;
  reducedMotion: boolean;
}) {
  const uid = useId().replace(/[^a-zA-Z0-9]/g, "");
  const pct = Math.max(0, Math.min(100, progress));
  const fillTopY = 89 - (pct / 100) * 76;
  const isGreen = stage === "done";
  const isUploading = stage === "uploading";

  return (
    <motion.div
      animate={
        reducedMotion
          ? undefined
          : dragOver
            ? { scale: 1.07, y: -3 }
            : isUploading
              ? { scale: [1, 1.022, 1], y: [0, -1.5, 0] }
              : isGreen
                ? { scale: [0.95, 1.05, 1], y: 0 }
                : { scale: 1, y: 0 }
      }
      transition={
        isUploading && !reducedMotion
          ? { duration: 1.6, repeat: Infinity, ease: "easeInOut" }
          : { type: "spring", stiffness: 320, damping: 22 }
      }
      className="relative z-20 flex h-[88px] w-[124px] items-center justify-center select-none"
    >
      <AnimatePresence>
        {rippleKey > 0 && !reducedMotion ? (
          <motion.div
            key={`floor-ripple-${rippleKey}`}
            aria-hidden="true"
            initial={{ scale: 0.35, opacity: 0.65 }}
            animate={{ scale: 1.7, opacity: 0 }}
            exit={{ opacity: 0 }}
            transition={{ duration: 0.85, ease: EASE }}
            className="pointer-events-none absolute -bottom-8 h-12 w-32 rounded-full border-2 border-[#3b82f6]/45"
            style={{ transform: "rotateX(65deg)" }}
          />
        ) : null}
      </AnimatePresence>

      <AnimatePresence>
        {isGreen && !reducedMotion ? (
          <>
            <motion.svg
              key="green-wave-1"
              viewBox="0 0 140 100"
              initial={{ scale: 1, opacity: 0.85 }}
              animate={{ scale: 1.24, opacity: 0 }}
              transition={{ duration: 0.72, ease: "easeOut" }}
              className="pointer-events-none absolute inset-0 h-full w-full overflow-visible"
              aria-hidden="true"
            >
              <path d={CLOUD_PATH} fill="none" stroke="#22c55e" strokeWidth="2.4" />
            </motion.svg>
            <motion.svg
              key="green-wave-2"
              viewBox="0 0 140 100"
              initial={{ scale: 1, opacity: 0.65 }}
              animate={{ scale: 1.38, opacity: 0 }}
              transition={{ duration: 0.95, delay: 0.14, ease: "easeOut" }}
              className="pointer-events-none absolute inset-0 h-full w-full overflow-visible"
              aria-hidden="true"
            >
              <path d={CLOUD_PATH} fill="none" stroke="#4ade80" strokeWidth="1.6" />
            </motion.svg>
          </>
        ) : null}
      </AnimatePresence>

      <div
        aria-hidden="true"
        className={`pointer-events-none absolute -bottom-1 h-4 w-24 rounded-full blur-md transition-colors duration-500 ${
          isGreen
            ? "bg-[#22c55e]/45"
            : isUploading || dragOver
              ? "bg-[#2563eb]/35"
              : "bg-[#94a3b8]/30"
        }`}
      />

      <svg
        viewBox="0 0 140 100"
        className="relative h-full w-full overflow-visible drop-shadow-[0_12px_20px_rgba(15,23,42,0.16)]"
        aria-hidden="true"
      >
        <defs>
          <clipPath id={`${uid}-cloud`}>
            <path d={CLOUD_PATH} />
          </clipPath>
          <linearGradient id={`${uid}-matte`} x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor="#ffffff" />
            <stop offset="56%" stopColor="#edf3ff" />
            <stop offset="100%" stopColor="#ccdcf8" />
          </linearGradient>
          <linearGradient id={`${uid}-liquid`} x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor="#60a5fa" />
            <stop offset="40%" stopColor="#2563eb" />
            <stop offset="100%" stopColor="#1d4ed8" />
          </linearGradient>
          <linearGradient id={`${uid}-green`} x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor="#4ade80" />
            <stop offset="50%" stopColor="#22c55e" />
            <stop offset="100%" stopColor="#16a34a" />
          </linearGradient>
          <radialGradient id={`${uid}-gloss`} cx="44%" cy="24%" r="54%">
            <stop offset="0%" stopColor="#ffffff" stopOpacity="0.88" />
            <stop offset="55%" stopColor="#ffffff" stopOpacity="0.2" />
            <stop offset="100%" stopColor="#ffffff" stopOpacity="0" />
          </radialGradient>
        </defs>

        <g clipPath={`url(#${uid}-cloud)`}>
          <rect x="0" y="0" width="140" height="100" fill={`url(#${uid}-matte)`} />

          {!isGreen && (isUploading || pct > 0) ? (
            <motion.g
              initial={false}
              animate={{ y: fillTopY }}
              transition={{ type: "spring", stiffness: 130, damping: 20 }}
            >
              <path
                d="M-20 4 Q 0 -3, 20 4 T 60 4 T 100 4 T 140 4 T 180 4 L 180 120 L -20 120 Z"
                fill={`url(#${uid}-liquid)`}
              />
              <path
                d="M-20 4 Q 0 -3, 20 4 T 60 4 T 100 4 T 140 4 T 180 4"
                fill="none"
                stroke="rgba(255,255,255,0.5)"
                strokeWidth="2.2"
              />
            </motion.g>
          ) : null}

          {!isGreen && isUploading && !reducedMotion && pct > 22 ? (
            <g opacity="0.55">
              {[
                { x: 46, d: 0 },
                { x: 60, d: 0.25 },
                { x: 88, d: 0.12 },
                { x: 102, d: 0.38 },
              ].map((s, idx) => (
                <motion.line
                  key={idx}
                  x1={s.x}
                  x2={s.x}
                  y1={84}
                  y2={74}
                  stroke="#ffffff"
                  strokeWidth="1.8"
                  strokeLinecap="round"
                  animate={{ y: [0, -34], opacity: [0, 0.9, 0] }}
                  transition={{ duration: 0.75, delay: s.d, repeat: Infinity, ease: "easeOut" }}
                />
              ))}
            </g>
          ) : null}

          {isGreen ? (
            <motion.rect
              x="0"
              y="0"
              width="140"
              height="100"
              fill={`url(#${uid}-green)`}
              initial={{ opacity: 0.4 }}
              animate={{ opacity: 1 }}
              transition={{ duration: 0.32, ease: EASE }}
            />
          ) : null}

          {isGreen && !reducedMotion ? (
            <g>
              {[
                { cx: 44, cy: 52, delay: 0.05 },
                { cx: 104, cy: 48, delay: 0.15 },
                { cx: 56, cy: 32, delay: 0.22 },
                { cx: 92, cy: 70, delay: 0.1 },
              ].map((sp, i) => (
                <motion.circle
                  key={i}
                  cx={sp.cx}
                  cy={sp.cy}
                  r="1.9"
                  fill="#ffffff"
                  initial={{ scale: 0, opacity: 0 }}
                  animate={{ scale: [0, 1.3, 0], opacity: [0, 1, 0] }}
                  transition={{ duration: 0.7, delay: sp.delay }}
                />
              ))}
            </g>
          ) : null}

          <ellipse cx="68" cy="28" rx="46" ry="22" fill={`url(#${uid}-gloss)`} />
          <path d={CLOUD_PATH} fill="none" stroke="rgba(255,255,255,0.8)" strokeWidth="2.2" />
        </g>
      </svg>

      <div className="pointer-events-none absolute inset-0 flex items-center justify-center pt-1.5">
        <AnimatePresence mode="wait">
          {isGreen ? (
            <motion.div
              key="done-check"
              initial={{ scale: 0.35, opacity: 0, rotate: -14 }}
              animate={{ scale: 1, opacity: 1, rotate: 0 }}
              exit={{ scale: 0.5, opacity: 0 }}
              transition={{ type: "spring", stiffness: 400, damping: 18 }}
              className="flex h-9 w-9 items-center justify-center text-white"
            >
              <CheckIcon size={25} strokeWidth={3.3} />
            </motion.div>
          ) : (
            <motion.div
              key="upload-arrow"
              initial={{ scale: 0.85, opacity: 0 }}
              animate={
                isUploading && !reducedMotion
                  ? { y: [0, -3.5, 0], scale: 1, opacity: 1 }
                  : { y: 0, scale: 1, opacity: 1 }
              }
              exit={{ scale: 0.6, opacity: 0 }}
              transition={
                isUploading && !reducedMotion
                  ? { y: { duration: 1.0, repeat: Infinity, ease: "easeInOut" } }
                  : { duration: 0.2 }
              }
              className={`flex h-9 w-9 items-center justify-center transition-colors duration-300 ${
                pct > 44 ? "text-white" : "text-[#2563eb]"
              }`}
            >
              <ArrowUpIcon size={22} strokeWidth={3.1} />
            </motion.div>
          )}
        </AnimatePresence>
      </div>
    </motion.div>
  );
}

export function NotebookSourceStudio({
  projects,
  projectId,
  onProjectChange,
  newProjectName,
  onNewProjectNameChange,
  onCreateProject,
  files,
  onAddStoredFile,
  onRemoveFile,
  urls,
  urlInput,
  onUrlInputChange,
  urlChecks,
  onAddUrl,
  onRetryUrl,
  onRemoveUrl,
  sourceText,
  onSourceTextChange,
  title,
  onTitleChange,
  prompt,
  onPromptChange,
  objective,
  onObjectiveChange,
  canContinue,
  onContinue,
  onUploadingChange,
  onError,
  onNotify,
}: NotebookSourceStudioProps) {
  const reducedMotion = Boolean(useReducedMotion());
  const fileInputRef = useRef<HTMLInputElement>(null);
  const stageRootRef = useRef<HTMLDivElement>(null);
  const cloudAnchorRef = useRef<HTMLDivElement>(null);
  const stripGridRef = useRef<HTMLDivElement>(null);
  const controllersRef = useRef<Record<string, AbortController>>({});
  const unmountedRef = useRef(false);
  const syntheticOpIdRef = useRef(0);

  const [activeTab, setActiveTab] = useState<SourceTab>("files");
  const [dragOver, setDragOver] = useState(false);
  const [showNewProject, setShowNewProject] = useState(false);
  const [showGoalExtras, setShowGoalExtras] = useState(Boolean(title.trim() || objective.trim()));
  const [queue, setQueue] = useState<UploadQueueItem[]>([]);
  const [previewByKey, setPreviewByKey] = useState<Record<string, string>>({});
  const [stageActors, setStageActors] = useState<StageActor[]>([]);
  const [dockingFlights, setDockingFlights] = useState<DockingFlight[]>([]);
  const [rippleKey, setRippleKey] = useState(0);
  const [cloudDoneFlash, setCloudDoneFlash] = useState(false);
  const [syntheticProgress, setSyntheticProgress] = useState<number | null>(null);
  const [newBadgeKeys, setNewBadgeKeys] = useState<Set<string>>(() => new Set());
  const [pendingLandKeys, setPendingLandKeys] = useState<Set<string>>(() => new Set());

  const activeProject = useMemo(
    () => projects.find((project) => project.id === projectId),
    [projects, projectId],
  );

  const uploadingItems = queue.filter((item) => item.status === "queued" || item.status === "uploading");
  const failedItems = queue.filter((item) => item.status === "error");
  const isUploading = uploadingItems.length > 0 || syntheticProgress !== null;

  useEffect(() => {
    onUploadingChange?.(isUploading);
  }, [isUploading, onUploadingChange]);

  useEffect(() => {
    unmountedRef.current = false;
    const controllers = controllersRef.current;
    return () => {
      unmountedRef.current = true;
      Object.values(controllers).forEach((ctrl) => ctrl.abort());
    };
  }, []);

  const totalQueueCount = queue.length;
  const completedQueueCount = queue.filter((item) => item.status === "done").length;
  const overallProgress = useMemo(() => {
    if (syntheticProgress !== null) return syntheticProgress;
    if (queue.length === 0) return 0;
    const sum = queue.reduce((acc, item) => acc + (item.status === "done" ? 100 : item.progress), 0);
    return Math.round(sum / queue.length);
  }, [queue, syntheticProgress]);

  /**
   * Computes pixel coordinates relative to stageRootRef from the green cloud top apex
   * to Slot #0 in the "Sources in <Project>" grid directly below.
   */
  const computeEjectionFlight = useCallback(
    (
      id: string,
      landKey: string,
      ext: string,
      previewUrl: string | undefined,
      slotIndex: number,
      totalCount: number,
    ): DockingFlight | null => {
      const root = stageRootRef.current;
      const cloud = cloudAnchorRef.current;
      const strip = stripGridRef.current;
      if (!root || !cloud || !strip) return null;

      const rootRect = root.getBoundingClientRect();
      const cloudRect = cloud.getBoundingClientRect();
      const stripRect = strip.getBoundingClientRect();

      const fanOffset = totalCount <= 1 ? 0 : (slotIndex - (totalCount - 1) / 2) * 34;

      const cardW = 54;
      const cardH = 64;
      const cx = cloudRect.left - rootRect.left + cloudRect.width / 2;
      const cy = cloudRect.top - rootRect.top + cloudRect.height / 2;
      const startX = cx + fanOffset - cardW / 2;
      const startY = cy - 58 - cardH / 2;

      // Matches Tailwind grid-cols-2 sm:grid-cols-3 md:grid-cols-4 lg:grid-cols-6
      const vw = typeof window === "undefined" ? 1024 : window.innerWidth;
      const cols = vw >= 1024 ? 6 : vw >= 768 ? 4 : vw >= 640 ? 3 : 2;
      const colW = (stripRect.width - 12 * (cols - 1)) / cols;
      const endX = stripRect.left - rootRect.left + colW / 2 - cardW / 2;
      const endY = stripRect.top - rootRect.top + 46 - cardH / 2;

      const midX = Math.max(24, startX + (endX - startX) * 0.58 - 22);
      const midY = startY + (endY - startY) * 0.48;

      return {
        id,
        landKey,
        ext,
        previewUrl,
        startX,
        startY,
        midX,
        midY,
        endX,
        endY,
        rotateStart: slotIndex === 0 ? -8 : slotIndex === 1 ? 4 : 9,
      };
    },
    [],
  );

  const playCloudEjectionSequence = useCallback(
    async (
      completed: Array<{ id: string; landKey: string; ext: string; label: string; previewUrl?: string }>,
    ) => {
      if (completed.length === 0 || unmountedRef.current) return;

      setCloudDoneFlash(true);
      await sleep(reducedMotion ? 80 : 400);
      if (unmountedRef.current) return;

      for (let idx = 0; idx < completed.length; idx++) {
        if (unmountedRef.current) break;
        const item = completed[idx];

        if (reducedMotion) {
          setPendingLandKeys((prev) => {
            const next = new Set(prev);
            next.delete(item.landKey);
            return next;
          });
          setNewBadgeKeys((prev) => new Set(prev).add(item.landKey));
          continue;
        }

        const actorId = `eject-${item.id}`;
        setStageActors((prev) => [
          ...prev,
          {
            id: actorId,
            key: item.landKey,
            ext: item.ext,
            label: item.label,
            previewUrl: item.previewUrl,
            phase: "emerging",
            slotIndex: idx,
            totalCount: completed.length,
          },
        ]);

        await sleep(270);
        if (unmountedRef.current) break;

        setStageActors((prev) => prev.filter((a) => a.id !== actorId));
        const flight = computeEjectionFlight(
          actorId,
          item.landKey,
          item.ext,
          item.previewUrl,
          idx,
          completed.length,
        );

        if (flight) {
          setDockingFlights((prev) => [...prev, flight]);
          window.setTimeout(() => {
            if (unmountedRef.current) return;
            setDockingFlights((prev) => prev.filter((f) => f.id !== flight.id));
            setPendingLandKeys((prev) => {
              const next = new Set(prev);
              next.delete(item.landKey);
              return next;
            });
            setNewBadgeKeys((prev) => new Set(prev).add(item.landKey));
          }, 420);
        } else {
          setPendingLandKeys((prev) => {
            const next = new Set(prev);
            next.delete(item.landKey);
            return next;
          });
          setNewBadgeKeys((prev) => new Set(prev).add(item.landKey));
        }

        await sleep(165);
      }

      await sleep(1800);
      if (!unmountedRef.current) {
        setCloudDoneFlash(false);
      }
    },
    [computeEjectionFlight, reducedMotion],
  );

  const uploadSingleWithChoreography = async (
    item: UploadQueueItem,
    index: number,
    total: number,
  ): Promise<StoredFile | null> => {
    const controller = new AbortController();
    controllersRef.current[item.id] = controller;
    const minDuration = reducedMotion ? 80 : total <= 2 ? 760 : 600;
    const startedAt = performance.now();

    setStageActors((prev) => prev.map((a) => (a.id === item.id ? { ...a, phase: "entering" } : a)));
    setQueue((current) =>
      current.map((entry) =>
        entry.id === item.id ? { ...entry, status: "uploading", progress: 10, error: undefined } : entry,
      ),
    );

    let realStored: StoredFile | null = null;
    let realErr: unknown = null;

    const uploadPromise = api
      .uploadFile(
        item.file,
        projectId || undefined,
        (realPct) => {
          setQueue((current) =>
            current.map((entry) =>
              entry.id === item.id && entry.status === "uploading"
                ? { ...entry, progress: Math.max(entry.progress, Math.min(96, realPct)) }
                : entry,
            ),
          );
        },
        controller.signal,
      )
      .then((stored) => {
        realStored = stored;
      })
      .catch((cause) => {
        realErr = cause;
      });

    const steps = 10;
    const stepMs = minDuration / steps;
    for (let s = 1; s <= steps; s++) {
      if (controller.signal.aborted || unmountedRef.current) break;
      const pct = Math.min(96, Math.round((s / steps) * 96));
      setQueue((current) =>
        current.map((entry) =>
          entry.id === item.id && entry.status === "uploading"
            ? { ...entry, progress: Math.max(entry.progress, pct) }
            : entry,
        ),
      );
      await sleep(stepMs);
    }

    await uploadPromise;
    delete controllersRef.current[item.id];

    if (controller.signal.aborted || unmountedRef.current) {
      setStageActors((prev) => prev.filter((a) => a.id !== item.id));
      setQueue((current) => current.filter((entry) => entry.id !== item.id));
      return null;
    }

    if (realErr || !realStored) {
      const message = realErr instanceof ApiError ? realErr.message : "Upload failed · tap Retry";
      setStageActors((prev) => prev.map((a) => (a.id === item.id ? { ...a, phase: "rejected" } : a)));
      setQueue((current) =>
        current.map((entry) =>
          entry.id === item.id ? { ...entry, status: "error", error: message } : entry,
        ),
      );
      onError(message);
      return null;
    }

    const elapsed = performance.now() - startedAt;
    if (elapsed < minDuration) {
      await sleep(minDuration - elapsed);
    }

    const storedFile = realStored as StoredFile;
    const landKey = `file-${storedFile.sha256}`;

    if (item.previewUrl) {
      setPreviewByKey((prev) => ({ ...prev, [landKey]: item.previewUrl! }));
    }

    setPendingLandKeys((prev) => new Set(prev).add(landKey));
    onAddStoredFile(storedFile);

    setStageActors((prev) => prev.filter((a) => a.id !== item.id));
    if (index === total - 1) setCloudDoneFlash(true);
    setQueue((current) =>
      current.map((entry) =>
        entry.id === item.id ? { ...entry, status: "done", progress: 100, stored: storedFile } : entry,
      ),
    );

    window.setTimeout(() => {
      if (unmountedRef.current) return;
      setPendingLandKeys((prev) => {
        if (!prev.has(landKey)) return prev;
        const next = new Set(prev);
        next.delete(landKey);
        return next;
      });
    }, 3500 + index * 250);

    return storedFile;
  };

  const enqueueFiles = async (fileList: FileList | null) => {
    if (!fileList || fileList.length === 0) return;
    onError(null);
    setActiveTab("files");
    setCloudDoneFlash(false);
    setRippleKey((k) => k + 1);

    const newItems: UploadQueueItem[] = Array.from(fileList).map((file, idx) => {
      const ext = fileExt(file.name);
      const isImg = ["PNG", "JPG", "JPEG", "WEBP", "GIF"].includes(ext);
      return {
        id: `${Date.now()}-${idx}-${file.name}`,
        file,
        name: file.name,
        sizeBytes: file.size,
        ext,
        previewUrl: isImg && typeof URL.createObjectURL === "function" ? URL.createObjectURL(file) : undefined,
        status: "queued",
        progress: 0,
      };
    });

    setQueue((current) => [...current.filter((entry) => entry.status !== "done"), ...newItems]);

    const stagedActors: StageActor[] = newItems.map((item, idx) => ({
      id: item.id,
      key: item.id,
      ext: item.ext,
      label: item.name,
      previewUrl: item.previewUrl,
      phase: "staging",
      slotIndex: idx,
      totalCount: newItems.length,
    }));
    setStageActors(stagedActors);
    await sleep(reducedMotion ? 30 : 260);

    const completed: Array<{ id: string; landKey: string; ext: string; label: string; previewUrl?: string }> = [];
    for (let i = 0; i < newItems.length; i++) {
      const item = newItems[i];
      const stored = await uploadSingleWithChoreography(item, i, newItems.length);
      if (stored) {
        completed.push({
          id: item.id,
          landKey: `file-${stored.sha256}`,
          ext: item.ext,
          label: stored.filename,
          previewUrl: item.previewUrl,
        });
      }
    }

    if (completed.length > 0 && completed.length === newItems.length) {
      onNotify(
        `${completed.length} file${completed.length === 1 ? "" : "s"} uploaded into cloud.`,
        "success",
      );
      await playCloudEjectionSequence(completed);
    } else if (completed.length > 0) {
      await playCloudEjectionSequence(completed);
    }
  };

  const handleAddUrlWithAnimation = async () => {
    const raw = urlInput.trim();
    if (!raw) return;
    if (/^https?:\/\//i.test(raw)) {
      const opId = ++syntheticOpIdRef.current;
      const landKey = `url-${raw}`;
      setPendingLandKeys((prev) => new Set(prev).add(landKey));
      setActiveTab("files");
      setCloudDoneFlash(false);
      setRippleKey((k) => k + 1);
      setSyntheticProgress(18);
      const actorId = `url-act-${Date.now()}`;
      setStageActors([
        { id: actorId, key: landKey, ext: "URL", label: hostnameLabel(raw), phase: "staging", slotIndex: 0, totalCount: 1 },
      ]);
      await sleep(reducedMotion ? 30 : 220);
      if (unmountedRef.current || syntheticOpIdRef.current !== opId) return;
      setStageActors([
        { id: actorId, key: landKey, ext: "URL", label: hostnameLabel(raw), phase: "entering", slotIndex: 0, totalCount: 1 },
      ]);
      setSyntheticProgress(64);
      const resPromise = Promise.resolve(onAddUrl());
      await sleep(reducedMotion ? 40 : 520);
      const res = await resPromise;
      if (unmountedRef.current || syntheticOpIdRef.current !== opId) return;
      setSyntheticProgress(100);
      await sleep(120);
      if (unmountedRef.current || syntheticOpIdRef.current !== opId) return;
      setStageActors((prev) => prev.filter((a) => a.id !== actorId));
      const failed = Boolean(res && typeof res === "object" && !res.ok);
      if (!failed) setCloudDoneFlash(true);
      setSyntheticProgress(null);

      if (failed) {
        setStageActors([
          { id: actorId, key: landKey, ext: "URL", label: hostnameLabel(raw), phase: "rejected", slotIndex: 0, totalCount: 1 },
        ]);
        setPendingLandKeys((prev) => {
          const next = new Set(prev);
          next.delete(landKey);
          return next;
        });
        return;
      }

      await playCloudEjectionSequence([{ id: actorId, landKey, ext: "URL", label: hostnameLabel(raw) }]);
      return;
    }

    await onAddUrl();
  };

  const handleCommitCopiedTextWithAnimation = async () => {
    if (!sourceText.trim()) return;
    const opId = ++syntheticOpIdRef.current;
    const landKey = "text-source";
    setPendingLandKeys((prev) => new Set(prev).add(landKey));
    setActiveTab("files");
    setCloudDoneFlash(false);
    setRippleKey((k) => k + 1);
    const actorId = `txt-act-${Date.now()}`;
    setStageActors([
      { id: actorId, key: landKey, ext: "TXT", label: "Copied text", phase: "staging", slotIndex: 0, totalCount: 1 },
    ]);
    setSyntheticProgress(20);
    await sleep(reducedMotion ? 30 : 220);
    if (unmountedRef.current || syntheticOpIdRef.current !== opId) return;
    setStageActors([
      { id: actorId, key: landKey, ext: "TXT", label: "Copied text", phase: "entering", slotIndex: 0, totalCount: 1 },
    ]);
    setSyntheticProgress(72);
    await sleep(reducedMotion ? 50 : 500);
    if (unmountedRef.current || syntheticOpIdRef.current !== opId) return;
    setSyntheticProgress(100);
    await sleep(120);
    if (unmountedRef.current || syntheticOpIdRef.current !== opId) return;
    setStageActors((prev) => prev.filter((a) => a.id !== actorId));
    setCloudDoneFlash(true);
    setSyntheticProgress(null);
    onNotify("Copied text added to sources.", "success");
    await playCloudEjectionSequence([{ id: actorId, landKey, ext: "TXT", label: "Copied text" }]);
  };

  const retryItem = async (id: string) => {
    const target = queue.find((item) => item.id === id);
    if (!target) return;
    onError(null);
    setStageActors((prev) => [
      ...prev.filter((a) => a.id !== id),
      {
        id: target.id,
        key: target.id,
        ext: target.ext,
        label: target.name,
        previewUrl: target.previewUrl,
        phase: "staging",
        slotIndex: 0,
        totalCount: 1,
      },
    ]);
    await sleep(160);
    const stored = await uploadSingleWithChoreography(target, 0, 1);
    if (stored) {
      onNotify(`${target.name} uploaded.`, "success");
      await playCloudEjectionSequence([
        {
          id: target.id,
          landKey: `file-${stored.sha256}`,
          ext: target.ext,
          label: stored.filename,
          previewUrl: target.previewUrl,
        },
      ]);
    }
  };

  const cancelOrDismissQueueItem = (id: string) => {
    const ctrl = controllersRef.current[id];
    if (ctrl) ctrl.abort();
    const entry = queue.find((item) => item.id === id);
    setStageActors((prev) => prev.filter((a) => a.id !== id));
    setQueue((current) => current.filter((item) => item.id !== id));
    if (entry?.stored) {
      onRemoveFile(entry.stored.sha256);
    }
  };

  const cloudStage: "idle" | "uploading" | "done" | "error" = isUploading
    ? "uploading"
    : cloudDoneFlash
      ? "done"
      : failedItems.length > 0
        ? "error"
        : "idle";

  // Unified card list inside "Sources in <Project>"
  const sourceCards = useMemo(() => {
    const list: Array<{
      key: string;
      kind: "file" | "url" | "text";
      ext: string;
      previewUrl?: string;
      title: string;
      meta: string;
      rawUrl?: string;
      isNew: boolean;
      statusOk?: boolean;
      onRemove: () => void;
    }> = [];

    for (const file of files) {
      const key = `file-${file.sha256}`;
      if (pendingLandKeys.has(key)) continue;
      list.push({
        key,
        kind: "file",
        ext: fileExt(file.filename),
        previewUrl: previewByKey[key],
        title: file.filename,
        meta: `${formatBytes(file.size_bytes)}${newBadgeKeys.has(key) ? " · Just now" : ""}`,
        isNew: newBadgeKeys.has(key),
        statusOk: true,
        onRemove: () => onRemoveFile(file.sha256),
      });
    }

    for (const url of urls) {
      const key = `url-${url}`;
      if (pendingLandKeys.has(key)) continue;
      const check = urlChecks[url];
      const checking = !check || check === "checking";
      const ok = !checking && typeof check === "object" && check.ok;
      list.push({
        key,
        kind: "url",
        ext: "URL",
        title: hostnameLabel(url),
        rawUrl: url,
        meta: checking ? "Checking…" : ok ? "Accepted" : check?.detail ?? "Policy error",
        isNew: newBadgeKeys.has(key),
        statusOk: checking ? undefined : Boolean(ok),
        onRemove: () => onRemoveUrl(url),
      });
    }

    if (sourceText.trim() && !pendingLandKeys.has("text-source")) {
      list.push({
        key: "text-source",
        kind: "text",
        ext: "TXT",
        title: sourceText.trim().slice(0, 32) + (sourceText.trim().length > 32 ? "…" : ""),
        meta: `${sourceText.length.toLocaleString()} chars`,
        isNew: newBadgeKeys.has("text-source"),
        statusOk: true,
        onRemove: () => onSourceTextChange(""),
      });
    }

    return list;
  }, [
    files,
    urls,
    urlChecks,
    sourceText,
    pendingLandKeys,
    previewByKey,
    newBadgeKeys,
    onRemoveFile,
    onRemoveUrl,
    onSourceTextChange,
  ]);

  const activeQueueRows = queue.filter((item) => item.status !== "done");

  const handleProjectCreate = async () => {
    await onCreateProject();
    setShowNewProject(false);
  };

  return (
    <div ref={stageRootRef} className="relative flex flex-col gap-4">
      {/* 1. FULL-WIDTH, COMPACT-HEIGHT CLOUD DROP & NOTEBOOKLM SOURCE STAGE */}
      <section
        onDragOver={(event) => {
          event.preventDefault();
          if (!dragOver) setDragOver(true);
        }}
        onDragLeave={(event) => {
          if (!event.currentTarget.contains(event.relatedTarget as Node | null)) {
            setDragOver(false);
          }
        }}
        onDrop={(event) => {
          event.preventDefault();
          setDragOver(false);
          void enqueueFiles(event.dataTransfer.files);
        }}
        className={`relative w-full rounded-2xl border transition-all duration-300 ${
          dragOver
            ? "border-[#2563eb] shadow-[0_0_0_4px_rgba(37,99,235,0.12)]"
            : cloudStage === "done"
              ? "border-[#22c55e]/65 shadow-[0_20px_44px_-18px_rgba(34,197,94,0.38)]"
              : cloudStage === "error"
                ? "border-[#fb0000]/45"
                : "border-dashed border-[#cbd5e1]"
        }`}
      >
        {/* Clipped background wash */}
        <div
          aria-hidden="true"
          className={`pointer-events-none absolute inset-0 overflow-hidden rounded-2xl transition-colors duration-500 ${
            dragOver
              ? "bg-[#eff6ff]"
              : cloudStage === "done"
                ? "bg-gradient-to-b from-[#f0fdf4] via-white to-[#ecfdf5]/85"
                : cloudStage === "error"
                  ? "bg-gradient-to-b from-[#fff5f5] via-white to-[#fff1f2]"
                  : "bg-gradient-to-b from-[#f8fafc] via-[#f8fbff] to-[#eef4ff]/85"
          }`}
        >
          <div
            className="absolute inset-0 opacity-85"
            style={{
              background:
                cloudStage === "done"
                  ? "radial-gradient(50% 60% at 50% 48%, rgba(34,197,94,0.16), transparent 72%)"
                  : "radial-gradient(50% 60% at 50% 48%, rgba(59,130,246,0.12), transparent 72%)",
            }}
          />
        </div>

        <input
          ref={fileInputRef}
          type="file"
          accept=".pdf,.docx,.xlsx,.pptx,.txt,.md,.csv,.json,.png,.jpg,.jpeg,.wav,.mp3,.m4a,.flac,.ogg,.mp4"
          className="sr-only"
          multiple
          onChange={(event) => {
            void enqueueFiles(event.target.files);
            event.target.value = "";
          }}
        />

        {/* Top Bar inside Stage */}
        <div className="relative z-30 flex flex-wrap items-center justify-between gap-2 px-4 pt-3">
          <div className="flex flex-wrap items-center gap-2">
            <div className="inline-flex items-center gap-1.5 rounded-full border border-[#e4e4e7] bg-white/95 px-3 py-1 text-xs shadow-sm backdrop-blur">
              <FolderIcon size={13} className="shrink-0 text-[#2563eb]" />
              <span className="font-mono text-[10px] uppercase tracking-wider text-[#71717a]">Adding to</span>
              <select
                id="create-project"
                aria-label="Project"
                className="max-w-[160px] cursor-pointer bg-transparent font-semibold text-[#0a0a0a] focus:outline-none"
                value={projectId}
                onChange={(event) => onProjectChange(event.target.value)}
              >
                <option value="">Select a project…</option>
                {projects.map((project) => (
                  <option key={project.id} value={project.id}>
                    {project.name}
                  </option>
                ))}
              </select>
            </div>
            <button
              type="button"
              onClick={() => setShowNewProject((open) => !open)}
              className="inline-flex items-center gap-1 rounded-full border border-[#e4e4e7] bg-white/90 px-2.5 py-1 text-[11px] font-medium text-[#0a0a0a] shadow-sm transition-colors hover:border-[#0a0a0a] hover:bg-white"
            >
              <PlusIcon size={12} /> New project
            </button>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            {/* NotebookLM Input Switcher */}
            <div
              role="tablist"
              aria-label="Source input methods"
              className="inline-flex items-center gap-1 rounded-full border border-[#e4e4e7] bg-white/95 p-1 shadow-sm backdrop-blur"
            >
              {(
                [
                  { id: "files", label: "Files", icon: UploadCloudIcon },
                  { id: "url", label: "Website URL", icon: GlobeIcon },
                  { id: "text", label: "Copied text", icon: ClipboardTypeIcon },
                ] as const
              ).map(({ id, label, icon: Icon }) => {
                const active = activeTab === id;
                const badgeCount =
                  id === "files" ? files.length : id === "url" ? urls.length : sourceText.trim() ? 1 : 0;
                return (
                  <button
                    key={id}
                    type="button"
                    role="tab"
                    aria-selected={active}
                    onClick={() => setActiveTab(id)}
                    className={`inline-flex items-center gap-1.5 rounded-full px-3 py-1 text-[11.5px] font-semibold transition-all ${
                      active
                        ? "bg-[#0a0a0a] text-white shadow-sm"
                        : "text-[#52525b] hover:bg-[#f4f4f5] hover:text-[#0a0a0a]"
                    }`}
                  >
                    <Icon size={13} />
                    <span>{label}</span>
                    {badgeCount > 0 ? (
                      <span
                        className={`rounded-full px-1.5 font-mono text-[9.5px] ${
                          active ? "bg-[#fb0000] text-white" : "bg-[#e4e4e7] text-[#0a0a0a]"
                        }`}
                      >
                        {badgeCount}
                      </span>
                    ) : null}
                  </button>
                );
              })}
            </div>

            <span className="hidden items-center gap-1 rounded-full border border-[#e4e4e7] bg-white/95 px-2.5 py-1 font-mono text-[10px] font-semibold text-[#0a0a0a] shadow-sm sm:inline-flex">
              <ShieldCheckIcon size={12} className="text-[#15803d]" />
              Local & private
            </span>
          </div>
        </div>

        {/* Inline New Project Input */}
        <AnimatePresence>
          {showNewProject ? (
            <motion.div
              initial={{ opacity: 0, height: 0 }}
              animate={{ opacity: 1, height: "auto" }}
              exit={{ opacity: 0, height: 0 }}
              className="relative z-30 overflow-hidden px-4 pt-2"
            >
              <div className="mx-auto flex max-w-xl items-center gap-2 rounded-xl border border-[#e4e4e7] bg-white p-1.5 shadow-sm">
                <input
                  className="field mt-0 flex-1 border-0 bg-transparent px-2 py-1 text-xs focus:outline-none"
                  placeholder="New project name"
                  value={newProjectName}
                  onChange={(event) => onNewProjectNameChange(event.target.value)}
                  onKeyDown={(event) => {
                    if (event.key === "Enter") {
                      event.preventDefault();
                      void handleProjectCreate();
                    }
                  }}
                  aria-label="New project name"
                />
                <button type="button" className="btn-primary !px-3 !py-1 text-xs" onClick={() => void handleProjectCreate()}>
                  <PlusIcon size={13} /> Create
                </button>
                <button
                  type="button"
                  className="btn-ghost !p-1 text-[#71717a]"
                  aria-label="Close new project input"
                  onClick={() => setShowNewProject(false)}
                >
                  <XIcon size={14} />
                </button>
              </div>
            </motion.div>
          ) : null}
        </AnimatePresence>

        {/* COMPACT STAGE BODY */}
        <div className="relative flex min-h-[188px] flex-col items-center justify-center px-5 py-4">
          {activeTab === "files" ? (
            <div className="flex w-full flex-col items-center justify-center text-center">
              <div ref={cloudAnchorRef} className="relative flex items-center justify-center">
                {/* BEHIND-CLOUD LAYER (z-10) */}
                <div className="pointer-events-none absolute inset-0 z-10 flex items-center justify-center">
                  <AnimatePresence>
                    {dragOver && stageActors.length === 0 ? (
                      <motion.div
                        key="drag-stack-preview"
                        initial={{ opacity: 0, y: 58, scale: 0.9 }}
                        animate={{ opacity: 1, y: 44, scale: 1 }}
                        exit={{ opacity: 0, scale: 0.85 }}
                        className="flex items-center -space-x-2"
                      >
                        <div className="-rotate-12">
                          <FormatMiniCard ext="PDF" />
                        </div>
                        <div>
                          <FormatMiniCard ext="PNG" />
                        </div>
                        <div className="rotate-12">
                          <FormatMiniCard ext="DOCX" />
                        </div>
                      </motion.div>
                    ) : null}

                    {stageActors.map((actor) => {
                      const spreadX =
                        actor.totalCount <= 1 ? 0 : (actor.slotIndex - (actor.totalCount - 1) / 2) * 34;
                      const tilt =
                        actor.totalCount <= 1 ? 0 : (actor.slotIndex - (actor.totalCount - 1) / 2) * 8;

                      const animateTarget =
                        actor.phase === "staging"
                          ? { x: spreadX, y: 48, scale: 1, rotate: tilt, opacity: 1 }
                          : actor.phase === "entering"
                            ? { x: 0, y: -8, scale: 0.56, rotate: 0, opacity: [1, 1, 0.2] }
                            : actor.phase === "rejected"
                              ? { x: spreadX, y: 46, scale: 1, rotate: tilt, opacity: 1 }
                              : {
                                  x: spreadX,
                                  y: -58,
                                  scale: 0.96,
                                  rotate: tilt * 0.6,
                                  opacity: 1,
                                };

                      const initialPos =
                        actor.phase === "emerging"
                          ? { x: 0, y: 4, scale: 0.54, rotate: 0, opacity: 0.3 }
                          : { x: spreadX, y: 74, scale: 0.82, rotate: tilt, opacity: 0 };

                      return (
                        <motion.div
                          key={actor.id}
                          initial={initialPos}
                          animate={animateTarget}
                          exit={{ opacity: 0, scale: 0.7 }}
                          transition={
                            actor.phase === "entering"
                              ? { duration: reducedMotion ? 0.08 : 0.6, ease: EASE }
                              : actor.phase === "emerging"
                                ? { duration: reducedMotion ? 0.08 : 0.27, ease: EASE }
                                : { type: "spring", stiffness: 280, damping: 21 }
                          }
                          className="absolute"
                        >
                          <FormatMiniCard
                            ext={actor.ext}
                            previewUrl={actor.previewUrl}
                            error={actor.phase === "rejected"}
                          />
                        </motion.div>
                      );
                    })}
                  </AnimatePresence>
                </div>

                {/* SCULPTED LIQUID CLOUD (z-20) */}
                <AnimatedCloud
                  stage={cloudStage}
                  progress={overallProgress}
                  dragOver={dragOver}
                  rippleKey={rippleKey}
                  reducedMotion={reducedMotion}
                />
              </div>

              <div className="relative z-30 mt-3 min-h-[38px]">
                <AnimatePresence mode="wait">
                  {dragOver ? (
                    <motion.div
                      key="copy-drag"
                      initial={{ opacity: 0, y: 5 }}
                      animate={{ opacity: 1, y: 0 }}
                      exit={{ opacity: 0, y: -5 }}
                    >
                      <p className="text-[15px] font-bold tracking-tight text-[#2563eb]">Release to add files</p>
                      <p className="text-[12px] text-[#52525b]">Files flow directly into this project</p>
                    </motion.div>
                  ) : isUploading || stageActors.some((a) => a.phase === "entering") ? (
                    <motion.div
                      key="copy-uploading"
                      initial={{ opacity: 0, y: 5 }}
                      animate={{ opacity: 1, y: 0 }}
                      exit={{ opacity: 0, y: -5 }}
                    >
                      <p className="text-[14.5px] font-bold tracking-tight text-[#0a0a0a]">
                        {totalQueueCount > 0
                          ? `Uploading ${Math.min(totalQueueCount, completedQueueCount + 1)} of ${totalQueueCount}…`
                          : "Adding source to studio…"}
                      </p>
                      <p className="font-mono text-[11px] text-[#2563eb]">{overallProgress}%</p>
                    </motion.div>
                  ) : cloudStage === "done" ? (
                    <motion.div
                      key="copy-done"
                      initial={{ opacity: 0, y: 5 }}
                      animate={{ opacity: 1, y: 0 }}
                      exit={{ opacity: 0, y: -5 }}
                    >
                      <p className="text-[15px] font-bold tracking-tight text-[#15803d]">Added to project sources</p>
                      <p className="text-[12px] text-[#52525b]">Listed below and ready for your prompt</p>
                    </motion.div>
                  ) : (
                    <motion.div
                      key="copy-idle"
                      initial={{ opacity: 0, y: 5 }}
                      animate={{ opacity: 1, y: 0 }}
                      exit={{ opacity: 0, y: -5 }}
                    >
                      <p className="text-[15px] font-bold tracking-tight text-[#0a0a0a]">
                        Drag & drop files here, or{" "}
                        <button
                          type="button"
                          onClick={() => fileInputRef.current?.click()}
                          className="text-[#2563eb] underline decoration-[#2563eb]/45 underline-offset-4 transition-colors hover:text-[#fb0000] hover:decoration-[#fb0000]"
                        >
                          browse
                        </button>{" "}
                        from your device
                      </p>
                    </motion.div>
                  )}
                </AnimatePresence>
              </div>
            </div>
          ) : activeTab === "url" ? (
            <motion.div
              key="tab-url"
              initial={{ opacity: 0, y: 6 }}
              animate={{ opacity: 1, y: 0 }}
              className="relative z-30 w-full max-w-2xl rounded-2xl border border-[#e4e4e7] bg-white p-4 shadow-sm"
            >
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-[#f0f9ff] text-[#0284c7]">
                    <GlobeIcon size={16} />
                  </span>
                  <div>
                    <label className="text-[13px] font-bold text-[#0a0a0a]" htmlFor="create-url">
                      Add website or article URL
                    </label>
                    <p className="text-[11px] text-[#52525b]">Checked against local network policy before retrieval.</p>
                  </div>
                </div>
              </div>
              <div className="mt-3 flex gap-2">
                <input
                  id="create-url"
                  className="field mt-0 flex-1"
                  placeholder="https://example.com/report"
                  value={urlInput}
                  onChange={(event) => onUrlInputChange(event.target.value)}
                  onKeyDown={(event) => {
                    if (event.key === "Enter") {
                      event.preventDefault();
                      void handleAddUrlWithAnimation();
                    }
                  }}
                />
                <button type="button" className="btn-primary shrink-0" onClick={() => void handleAddUrlWithAnimation()}>
                  <Link2Icon size={15} /> Add URL
                </button>
              </div>
            </motion.div>
          ) : (
            <motion.div
              key="tab-text"
              initial={{ opacity: 0, y: 6 }}
              animate={{ opacity: 1, y: 0 }}
              className="relative z-30 w-full max-w-3xl rounded-2xl border border-[#e4e4e7] bg-white p-4 shadow-sm"
            >
              <div className="flex items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-[#fff5f5] text-[#fb0000]">
                    <ClipboardTypeIcon size={16} />
                  </span>
                  <label className="text-[13px] font-bold text-[#0a0a0a]" htmlFor="create-source-text">
                    Paste copied source text
                  </label>
                </div>
                <span className="font-mono text-[10.5px] text-[#71717a]">{sourceText.length.toLocaleString()} chars</span>
              </div>
              <textarea
                id="create-source-text"
                className="field mt-2.5 min-h-[78px] resize-y"
                placeholder="Paste notes, transcripts, or raw material to include as a source…"
                value={sourceText}
                onChange={(event) => onSourceTextChange(event.target.value)}
                maxLength={200000}
              />
              <div className="mt-2.5 flex justify-end">
                <button
                  type="button"
                  disabled={!sourceText.trim()}
                  onClick={() => void handleCommitCopiedTextWithAnimation()}
                  className="btn-primary !py-1.5 text-xs"
                >
                  <UploadCloudIcon size={14} /> Add text to sources
                </button>
              </div>
            </motion.div>
          )}
        </div>

        {/* Bottom Metadata Footer inside Stage */}
        <div className="relative z-30 flex items-center justify-between border-t border-[#e2e8f0]/70 px-4 py-2 font-mono text-[10px] uppercase tracking-wider text-[#64748b]">
          <span>PDF · DOCX · PPTX · XLSX · MD · TXT · CSV · IMG</span>
          <span>Local & private</span>
        </div>
      </section>

      {/* 2. SOURCES BOX ("Sources in <Project>") */}
      <section className="rounded-2xl border border-[#d4d4d8] bg-white p-4 shadow-panel">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <h2 className="text-[13.5px] font-bold text-[#0a0a0a]">
              Sources in {activeProject?.name ?? "project"}
            </h2>
            <span className="rounded-full bg-[#f4f4f5] px-2.5 py-0.5 font-mono text-[10.5px] font-semibold text-[#52525b]">
              {sourceCards.length} {sourceCards.length === 1 ? "source" : "sources"}
            </span>
          </div>
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={() => fileInputRef.current?.click()}
              className="text-[11.5px] font-semibold text-[#2563eb] hover:underline"
            >
              + Add file
            </button>
            <span className="text-[#d4d4d8]">·</span>
            <button
              type="button"
              onClick={() => setActiveTab("url")}
              className="text-[11.5px] font-semibold text-[#0a0a0a] hover:text-[#fb0000]"
            >
              + URL
            </button>
            <span className="text-[#d4d4d8]">·</span>
            <button
              type="button"
              onClick={() => setActiveTab("text")}
              className="text-[11.5px] font-semibold text-[#0a0a0a] hover:text-[#fb0000]"
            >
              + Paste text
            </button>
          </div>
        </div>

        {/* Live upload queue / retry pills when active or failed */}
        <AnimatePresence>
          {activeQueueRows.length > 0 ? (
            <motion.ul
              initial={{ opacity: 0, height: 0 }}
              animate={{ opacity: 1, height: "auto" }}
              exit={{ opacity: 0, height: 0 }}
              className="mt-3 grid gap-2 sm:grid-cols-2 lg:grid-cols-3"
            >
              {activeQueueRows.map((item) => {
                const isErr = item.status === "error";
                return (
                  <li
                    key={item.id}
                    className={`relative overflow-hidden rounded-xl border px-3 py-2 ${
                      isErr ? "border-[#fb0000]/45 bg-[#fff5f5]" : "border-[#e4e4e7] bg-[#fafafa]"
                    }`}
                  >
                    {!isErr ? (
                      <motion.div
                        aria-hidden="true"
                        className="pointer-events-none absolute inset-y-0 left-0 bg-[#2563eb]/12"
                        initial={{ width: "0%" }}
                        animate={{ width: `${item.progress}%` }}
                        transition={{ duration: 0.16, ease: "easeOut" }}
                      />
                    ) : null}
                    <div className="relative z-10 flex items-center justify-between gap-2">
                      <div className="flex min-w-0 items-center gap-2">
                        <FormatMiniCard ext={item.ext} previewUrl={item.previewUrl} compact />
                        <div className="min-w-0">
                          <p className="truncate text-[12px] font-semibold text-[#0a0a0a]">{item.name}</p>
                          <p className={`truncate text-[10.5px] ${isErr ? "text-[#fb0000]" : "text-[#71717a]"}`}>
                            {isErr
                              ? item.error ?? "Upload failed"
                              : item.status === "queued"
                                ? "Up next"
                                : `${item.progress}%`}
                          </p>
                        </div>
                      </div>
                      <div className="flex shrink-0 items-center gap-1">
                        {isErr ? (
                          <button
                            type="button"
                            onClick={() => void retryItem(item.id)}
                            className="inline-flex items-center gap-1 rounded-full bg-[#fb0000] px-2.5 py-0.5 text-[10.5px] font-semibold text-white"
                          >
                            <RefreshCwIcon size={10} /> Retry
                          </button>
                        ) : null}
                        <button
                          type="button"
                          onClick={() => cancelOrDismissQueueItem(item.id)}
                          aria-label={`Cancel ${item.name}`}
                          className="rounded-full p-1 text-[#71717a] hover:bg-[#e4e4e7] hover:text-[#0a0a0a]"
                        >
                          <XIcon size={12} />
                        </button>
                      </div>
                    </div>
                  </li>
                );
              })}
            </motion.ul>
          ) : null}
        </AnimatePresence>

        {/* Listed Uploaded / Added Sources */}
        <div ref={stripGridRef} className="mt-3">
          {sourceCards.length === 0 ? (
            <div className="flex items-center justify-between rounded-xl border border-dashed border-[#e4e4e7] bg-[#fafafa] px-4 py-3.5 text-[12px] text-[#71717a]">
              <span>Uploaded files, URLs and copied text will fly out of the cloud and list right here.</span>
              <SparklesIcon size={15} className="shrink-0 text-[#fb0000]" />
            </div>
          ) : (
            <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 md:grid-cols-4 lg:grid-cols-6">
              <AnimatePresence initial={false}>
                {sourceCards.map((card) => (
                  <motion.div
                    key={card.key}
                    layout
                    initial={{ opacity: 0, scale: 0.85, y: -8 }}
                    animate={{ opacity: 1, scale: 1, y: 0 }}
                    exit={{ opacity: 0, scale: 0.82 }}
                    transition={{ type: "spring", stiffness: 320, damping: 24 }}
                    className={`group relative flex flex-col rounded-xl border p-2 transition-shadow hover:bg-white hover:shadow-sm ${
                      card.statusOk === false
                        ? "border-[#fb0000]/55 bg-[#fff5f5]"
                        : card.isNew
                          ? "border-[#93c5fd]/80 bg-[#f8fbff]"
                          : "border-[#e4e4e7] bg-[#fafafa] hover:border-[#cbd5e1]"
                    }`}
                  >
                    <div className="relative flex h-[74px] w-full items-center justify-center rounded-lg bg-[#eef4ff]/65">
                      <FormatMiniCard ext={card.ext} previewUrl={card.previewUrl} error={card.statusOk === false} />
                      {card.isNew ? (
                        <motion.span
                          initial={{ scale: 0.5, opacity: 0 }}
                          animate={{ scale: 1, opacity: 1 }}
                          transition={{ type: "spring", stiffness: 420, damping: 18 }}
                          className="absolute left-1.5 top-1.5 rounded-full bg-[#2563eb] px-2 py-0.5 font-mono text-[8.5px] font-bold text-white shadow-sm"
                        >
                          New
                        </motion.span>
                      ) : null}
                      <button
                        type="button"
                        onClick={card.onRemove}
                        aria-label={`Remove ${card.title}`}
                        className="absolute right-1.5 top-1.5 flex h-5 w-5 items-center justify-center rounded-full bg-white/95 text-[#71717a] opacity-0 shadow-sm transition-all hover:bg-[#fb0000] hover:text-white group-hover:opacity-100 focus:opacity-100"
                      >
                        <XIcon size={11} />
                      </button>
                    </div>
                    <p className="mt-1.5 truncate text-[11.5px] font-semibold text-[#0a0a0a]" title={card.title}>
                      {card.title}
                    </p>
                    <div className="mt-0.5 flex items-center justify-between gap-1">
                      <p
                        className={`truncate font-mono text-[9.5px] ${
                          card.statusOk === false ? "text-[#fb0000]" : "text-[#71717a]"
                        }`}
                      >
                        {card.meta}
                      </p>
                      {card.kind === "url" && card.statusOk === false && card.rawUrl ? (
                        <button
                          type="button"
                          onClick={() => void onRetryUrl(card.rawUrl!)}
                          className="shrink-0 font-mono text-[9.5px] font-bold text-[#fb0000] hover:underline"
                        >
                          Retry
                        </button>
                      ) : null}
                    </div>
                  </motion.div>
                ))}
              </AnimatePresence>
            </div>
          )}
        </div>
      </section>

      {/* 3. COMPACT ANTIGRAVITY-STYLE GOAL & PROMPT COMPOSER BOX BELOW SOURCES */}
      <section className="rounded-2xl border border-[#d4d4d8] bg-white px-4 py-3 shadow-panel transition-colors focus-within:border-[#0a0a0a]">
        <AnimatePresence>
          {showGoalExtras ? (
            <motion.div
              initial={{ opacity: 0, height: 0 }}
              animate={{ opacity: 1, height: "auto" }}
              exit={{ opacity: 0, height: 0 }}
              className="mb-2.5 grid gap-2.5 overflow-hidden border-b border-[#e4e4e7] pb-2.5 sm:grid-cols-2"
            >
              <div>
                <label className="label" htmlFor="create-title">
                  Title (optional)
                </label>
                <input
                  id="create-title"
                  className="field mt-1 bg-[#fafafa] !py-1.5 text-xs"
                  placeholder="Quarterly board briefing"
                  value={title}
                  onChange={(event) => onTitleChange(event.target.value)}
                  maxLength={200}
                />
              </div>
              <div>
                <label className="label" htmlFor="create-objective">
                  Objective (optional)
                </label>
                <input
                  id="create-objective"
                  className="field mt-1 bg-[#fafafa] !py-1.5 text-xs"
                  placeholder="Explain the main findings and next steps"
                  value={objective}
                  onChange={(event) => onObjectiveChange(event.target.value)}
                  maxLength={500}
                />
              </div>
            </motion.div>
          ) : null}
        </AnimatePresence>

        <label className="sr-only" htmlFor="create-goal">
          Goal or prompt
        </label>
        <textarea
          id="create-goal"
          rows={2}
          className="w-full resize-none border-0 bg-transparent p-0 text-[13.5px] leading-relaxed text-[#0a0a0a] placeholder:text-[#71717a] focus:outline-none focus:ring-0"
          placeholder="Describe your goal or prompt… (e.g. Create a technical report for engineers from these sources)"
          value={prompt}
          onChange={(event) => onPromptChange(event.target.value)}
          maxLength={4000}
        />

        {/* Composer Bottom Controls Strip matching Antigravity input bar */}
        <div className="mt-2.5 flex flex-wrap items-center justify-between gap-2 border-t border-[#f4f4f5] pt-2.5">
          <div className="flex flex-wrap items-center gap-1.5">
            <button
              type="button"
              onClick={() => fileInputRef.current?.click()}
              className="inline-flex h-7 items-center gap-1 rounded-full border border-[#e4e4e7] bg-[#fafafa] px-2.5 text-[11px] font-medium text-[#0a0a0a] transition-colors hover:border-[#0a0a0a] hover:bg-white"
              title="Attach files"
            >
              <PlusIcon size={12} /> Attach
            </button>
            <button
              type="button"
              onClick={() => setShowGoalExtras((open) => !open)}
              className={`inline-flex h-7 items-center gap-1 rounded-full border px-2.5 text-[11px] font-medium transition-colors ${
                showGoalExtras
                  ? "border-[#0a0a0a] bg-[#0a0a0a] text-white"
                  : "border-[#e4e4e7] bg-[#fafafa] text-[#52525b] hover:border-[#0a0a0a] hover:text-[#0a0a0a]"
              }`}
            >
              {showGoalExtras ? "Hide title & objective" : "+ Title & objective"}
            </button>
            <span className="hidden font-mono text-[10.5px] text-[#71717a] sm:inline">
              {sourceCards.length > 0
                ? `· ${sourceCards.length} source${sourceCards.length === 1 ? "" : "s"} attached`
                : "· Add sources above or write a prompt"}
            </span>
          </div>

          <div className="flex items-center gap-2">
            {failedItems.length > 0 ? (
              <span className="inline-flex items-center gap-1 text-[11px] font-medium text-[#fb0000]">
                <AlertCircleIcon size={12} /> Retry failed uploads above
              </span>
            ) : null}

            {isUploading ? (
              <div
                aria-live="polite"
                className="relative flex h-8 min-w-[180px] items-center justify-between overflow-hidden rounded-full border border-[#e4e4e7] bg-[#f4f4f5] px-3.5 text-[11px] font-semibold text-[#0a0a0a]"
              >
                <motion.div
                  aria-hidden="true"
                  className="absolute inset-y-0 left-0 bg-[#2563eb]"
                  initial={{ width: "0%" }}
                  animate={{ width: `${overallProgress}%` }}
                  transition={{ duration: 0.2, ease: "easeOut" }}
                />
                <span className={`relative z-10 ${overallProgress > 42 ? "text-white" : "text-[#0a0a0a]"}`}>
                  {overallProgress >= 85
                    ? "Finishing up…"
                    : totalQueueCount > 0
                      ? `Uploading ${Math.min(totalQueueCount, completedQueueCount + 1)}/${totalQueueCount}`
                      : "Adding…"}
                </span>
                <span className={`relative z-10 ml-2 font-mono ${overallProgress > 88 ? "text-white" : "text-[#0a0a0a]"}`}>
                  {overallProgress}%
                </span>
              </div>
            ) : canContinue ? (
              <motion.button
                type="button"
                whileTap={reducedMotion ? undefined : { scale: 0.98 }}
                onClick={onContinue}
                className="btn-primary flex h-8 items-center gap-1.5 rounded-full !px-4 !py-0 text-xs font-semibold shadow-sm"
              >
                <span>Continue to Goal & Output</span>
                <ArrowRightIcon size={13} />
              </motion.button>
            ) : (
              <button
                type="button"
                onClick={() => fileInputRef.current?.click()}
                className="btn-primary flex h-8 items-center gap-1.5 rounded-full !px-4 !py-0 text-xs font-semibold"
              >
                <UploadCloudIcon size={13} />
                <span>Browse files</span>
              </button>
            )}
          </div>
        </div>
      </section>

      {/* UNCLIPPED EJECTION FLIGHT OVERLAY (z-40 — arcs cards down from cloud across border into Slot #0!) */}
      <div className="pointer-events-none absolute inset-0 z-40">
        <AnimatePresence>
          {dockingFlights.map((flight) => (
            <motion.div
              key={flight.id}
              initial={{
                x: flight.startX,
                y: flight.startY,
                scale: 1,
                rotate: flight.rotateStart,
                opacity: 1,
              }}
              animate={{
                x: [flight.startX, flight.midX, flight.endX],
                y: [flight.startY, flight.midY, flight.endY],
                scale: [1, 1.06, 0.94],
                rotate: [flight.rotateStart, -8, 0],
                opacity: [1, 1, 0.92],
              }}
              exit={{ opacity: 0 }}
              transition={{ duration: 0.42, times: [0, 0.48, 1], ease: EASE }}
              className="absolute left-0 top-0"
            >
              <FormatMiniCard ext={flight.ext} previewUrl={flight.previewUrl} />
            </motion.div>
          ))}
        </AnimatePresence>
      </div>
    </div>
  );
}

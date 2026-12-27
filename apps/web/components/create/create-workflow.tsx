"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useEffect, useMemo, useState } from "react";

import { ApiError, api } from "@/lib/api";
import type { DeliverableEntry, DeliverableMeta } from "@/lib/deliverable-types";
import type { Health, ModelsResponse, OrgStyleGuide, Project, StoredFile, UrlCheck } from "@/lib/types";

import { LoadingState } from "../empty-state";
import { CheckCircleIcon } from "../icons";
import { useToast } from "../toast";
import { NotebookOutputStudio } from "./notebook-output-studio";
import { NotebookSourceStudio } from "./notebook-source-studio";

const DRAFT_KEY = "dynamism.create.draft.v1";

type Step = 1 | 2 | 3;

interface DraftState {
  projectId: string;
  title: string;
  objective: string;
  prompt: string;
  sourceText: string;
  urls: string[];
  files: StoredFile[];
  selected: Record<string, string[]>;
  audience: string;
  tone: string;
  language: string;
  detailLevel: string;
  style: string;
  instructions: string;
  exclusions: string;
  infographicLayout: string;
  summaryLayout: string;
  summaryLanguage: string;
  styleGuideId: string;
  audioStyle: string;
  audioLength: string;
  audioVoice: string;
  audioLanguage: string;
  videoStyle: string;
  videoAnimation: string;
  videoLength: string;
  videoFormat: string;
  videoFocus: string;
  videoFocusNote: string;
  videoVoice: string;
  videoLanguage: string;
  flashcardCount: string;
  flashcardDifficulty: string;
}

const EMPTY_DRAFT: DraftState = {
  projectId: "",
  title: "",
  objective: "",
  prompt: "",
  sourceText: "",
  urls: [],
  files: [],
  selected: {},
  audience: "MANAGEMENT",
  tone: "professional",
  language: "en",
  detailLevel: "standard",
  style: "neutral",
  instructions: "",
  exclusions: "",
  infographicLayout: "auto",
  summaryLayout: "auto",
  summaryLanguage: "en",
  styleGuideId: "",
  audioStyle: "summary",
  audioLength: "short",
  audioVoice: "female",
  audioLanguage: "en",
  videoStyle: "auto",
  videoAnimation: "calm",
  videoLength: "short",
  videoFormat: "explainer",
  videoFocus: "auto",
  videoFocusNote: "",
  videoVoice: "female",
  videoLanguage: "en",
  flashcardCount: "10",
  flashcardDifficulty: "medium",
};

// Older drafts may hold display labels; the API accepts the enum values only.
const AUDIENCE_ALIASES: Record<string, string> = {
  General: "GENERAL_PUBLIC",
  Executive: "EXECUTIVES",
  Board: "EXECUTIVES",
  Technical: "TECHNICAL",
  Academic: "RESEARCHERS",
  Customers: "GENERAL_PUBLIC",
};
const AUDIENCE_ENUM = ["GENERAL_PUBLIC", "STUDENTS", "TECHNICAL", "MANAGEMENT", "EXECUTIVES", "RESEARCHERS", "DOMAIN_EXPERTS"];

function normalizeAudience(value: string): string {
  if (AUDIENCE_ENUM.includes(value)) return value;
  return AUDIENCE_ALIASES[value] ?? "MANAGEMENT";
}

const OBJECTIVE_ENUM = ["inform", "explain", "analyse", "recommend", "educate", "communicate", "present", "compare"] as const;
const VISUAL_SAFE_OBJECTIVES = new Set(["inform", "compare", "analyse", "present", "communicate"]);
const VISUAL_SAFE_STYLES = new Set(["neutral", "professional", "technical", "educational"]);

function normalizeObjective(value: string, selectedIds: string[] = []): string {
  const trimmed = value.trim().toLowerCase();
  const hasVisual = selectedIds.some((id) => id.startsWith("vis."));
  let resolved: string = "inform";
  if ((OBJECTIVE_ENUM as readonly string[]).includes(trimmed)) resolved = trimmed;
  else if (/\b(compar|versus|vs)\b/.test(trimmed)) resolved = "compare";
  else if (/\b(analy|evaluat|audit|assess)/.test(trimmed)) resolved = "analyse";
  else if (/\b(explain|walkthrough|how)\b/.test(trimmed)) resolved = "explain";
  else if (/\b(recommend|propos|advise)\b/.test(trimmed)) resolved = "recommend";
  else if (/\b(educat|teach|learn|guide|tutorial)\b/.test(trimmed)) resolved = "educate";
  else if (/\b(present|deck|slide|pitch)\b/.test(trimmed)) resolved = "present";
  else if (/\b(communicat|announce|share)\b/.test(trimmed)) resolved = "communicate";
  if (hasVisual && !VISUAL_SAFE_OBJECTIVES.has(resolved)) {
    return "inform";
  }
  return resolved;
}

const FALLBACK_OPTIONS = {
  audiences: AUDIENCE_ENUM,
  tones: ["professional", "formal", "neutral", "conversational", "persuasive"],
  languages: ["en", "hi", "ta", "es", "fr", "de"],
  detail_levels: ["brief", "standard", "detailed"],
  objectives: ["inform", "persuade", "explain", "summarise", "compare"],
  styles: ["neutral", "analytical", "executive", "narrative", "instructional"],
};

const ADMIN_STEPS: { id: Step; label: string; hint: string }[] = [
  { id: 1, label: "Sources", hint: "Files, URLs or text" },
  { id: 2, label: "Goal and output", hint: "Deliverable and style" },
  { id: 3, label: "Review and start", hint: "Plan and readiness" },
];

const SUPERVISOR_STEPS: { id: Step; label: string; hint: string }[] = [
  { id: 1, label: "Inputs", hint: "Upload sources or text" },
  { id: 2, label: "Goals", hint: "Choose deliverable and style" },
  { id: 3, label: "Generate", hint: "Create PDF or output" },
];

export function CreateWorkflow({ portalMode = "admin" }: { portalMode?: "admin" | "supervisor" } = {}) {
  const isSupervisor = portalMode === "supervisor";
  const stepsList = isSupervisor ? SUPERVISOR_STEPS : ADMIN_STEPS;
  const router = useRouter();
  const params = useSearchParams();
  const { notify } = useToast();
  const mode = params.get("mode") === "convert" ? "convert" : "transform";
  const presetDeliverable = params.get("deliverable");

  const [step, setStep] = useState<Step>(1);
  const [draft, setDraft] = useState<DraftState>(EMPTY_DRAFT);
  const [hydrated, setHydrated] = useState(false);
  const [projects, setProjects] = useState<Project[]>([]);
  const [newProjectName, setNewProjectName] = useState("");
  const [meta, setMeta] = useState<DeliverableMeta | null>(null);
  const [deliverables, setDeliverables] = useState<DeliverableEntry[]>([]);
  const [styleGuides, setStyleGuides] = useState<OrgStyleGuide[]>([]);
  const [files, setFiles] = useState<StoredFile[]>([]);
  const [urlInput, setUrlInput] = useState("");
  const [urlChecks, setUrlChecks] = useState<Record<string, UrlCheck | "checking">>({});
  const [uploading, setUploading] = useState(false);
  const [busy, setBusy] = useState(false);
  const [phase, setPhase] = useState<string>("");
  const [error, setError] = useState<string | null>(null);
  const [health, setHealth] = useState<Health | null>(null);
  const [models, setModels] = useState<ModelsResponse | null>(null);
  const [loadingData, setLoadingData] = useState(true);

  useEffect(() => {
    let active = true;
    try {
      const raw = window.localStorage.getItem(DRAFT_KEY);
      if (raw) {
        const parsed = JSON.parse(raw) as Partial<DraftState>;
        setFiles(Array.isArray(parsed.files) ? parsed.files : []);
        setDraft({
          ...EMPTY_DRAFT,
          ...parsed,
          urls: parsed.urls ?? [],
          selected: parsed.selected ?? {},
          audience: normalizeAudience(parsed.audience ?? EMPTY_DRAFT.audience),
        });
        setHydrated(true);
      } else {
        setHydrated(true);
      }
    } catch {
      setHydrated(true);
    }
    void Promise.allSettled([
      api.listProjects(),
      api.deliverableMeta(),
      api.listDeliverables({ selectable: true }),
      api.health(),
      api.listModels(),
      api.listStyleGuides(),
    ]).then((results) => {
      if (!active) return;
      if (results[0].status === "fulfilled") {
        const items = results[0].value.items;
        setProjects(items);
        setDraft((current) => ({ ...current, projectId: current.projectId || items[0]?.id || "" }));
      }
      if (results[1].status === "fulfilled") setMeta(results[1].value);
      if (results[2].status === "fulfilled") setDeliverables(results[2].value.items);
      if (results[3].status === "fulfilled") setHealth(results[3].value);
      if (results[4].status === "fulfilled") setModels(results[4].value);
      if (results[5].status === "fulfilled") {
        const guides = results[5].value.items;
        setStyleGuides(guides);
        const defaultGuide = guides.find((g) => g.is_default) ?? guides[0];
        if (defaultGuide) {
          setDraft((current) => ({
            ...current,
            styleGuideId: current.styleGuideId || defaultGuide.id,
          }));
        }
      }
      setLoadingData(false);
    });
    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    if (!presetDeliverable || deliverables.length === 0) return;
    const entry = deliverables.find((item) => item.id === presetDeliverable);
    if (!entry) return;
    setDraft((current) =>
      current.selected[presetDeliverable]
        ? current
        : { ...current, selected: { ...current.selected, [presetDeliverable]: [entry.default_format] } },
    );
  }, [presetDeliverable, deliverables]);

  useEffect(() => {
    if (!hydrated) return;
    try {
      window.localStorage.setItem(DRAFT_KEY, JSON.stringify({ ...draft, files }));
    } catch {
      // Draft persistence is best-effort.
    }
  }, [draft, files, hydrated]);

  const update = <K extends keyof DraftState>(key: K, value: DraftState[K]) => {
    setDraft((current) => ({ ...current, [key]: value }));
  };

  const sourceCount = (draft.sourceText.trim() ? 1 : 0) + (draft.prompt.trim() ? 1 : 0) + draft.urls.length + files.length;
  const selectedIds = Object.keys(draft.selected);
  const selectedEntries = useMemo(
    () => deliverables.filter((item) => draft.selected[item.id]),
    [deliverables, draft.selected],
  );

  const options = useMemo(
    () => ({
      audiences: meta?.options.audiences?.length ? meta.options.audiences : FALLBACK_OPTIONS.audiences,
      tones: meta?.options.tones?.length ? meta.options.tones : FALLBACK_OPTIONS.tones,
      languages: meta?.options.languages?.length
        ? meta.options.languages
        : FALLBACK_OPTIONS.languages.map((code) => ({ code, label: code.toUpperCase() })),
      summary_languages: meta?.options.summary_languages?.length
        ? meta.options.summary_languages
        : [
            { code: "en", label: "English" },
            { code: "hi", label: "Hindi (हिन्दी)" },
            { code: "te", label: "Telugu (తెలుగు)" },
          ],
      detail_levels: meta?.options.detail_levels?.length ? meta.options.detail_levels : FALLBACK_OPTIONS.detail_levels,
      styles: meta?.options.styles?.length ? meta.options.styles : FALLBACK_OPTIONS.styles,
      audio_styles: meta?.options.audio_styles,
      audio_lengths: meta?.options.audio_lengths,
      audio_voices: meta?.options.audio_voices,
      audio_languages: meta?.options.audio_languages,
      video_formats: meta?.options.video_formats,
      video_styles: meta?.options.video_styles,
      video_animations: meta?.options.video_animations,
      video_lengths: meta?.options.video_lengths,
      video_focus_options: meta?.options.video_focus_options,
      video_voices: meta?.options.video_voices,
      video_languages: meta?.options.video_languages,
    }),
    [meta],
  );

  const createProject = async () => {
    if (!newProjectName.trim()) return;
    try {
      const project = await api.createProject(newProjectName.trim());
      setProjects((current) => [project, ...current]);
      update("projectId", project.id);
      setNewProjectName("");
      notify("Project created.", "success");
    } catch (cause) {
      setError(cause instanceof ApiError ? cause.message : "Could not create the project.");
    }
  };

  const addStoredFile = (stored: StoredFile) => {
    setFiles((current) =>
      current.some((item) => item.sha256 === stored.sha256) ? current : [stored, ...current],
    );
  };

  const checkSingleUrl = async (value: string): Promise<boolean> => {
    setUrlChecks((current) => ({ ...current, [value]: "checking" }));
    try {
      const result = await api.checkUrl(value);
      setUrlChecks((current) => ({ ...current, [value]: result }));
      return Boolean(result.ok);
    } catch (cause) {
      setUrlChecks((current) => ({
        ...current,
        [value]: { ok: false, submitted_url: value, detail: cause instanceof ApiError ? cause.message : "URL check failed." },
      }));
      return false;
    }
  };

  const addUrl = async (): Promise<{ url: string; ok: boolean } | null> => {
    const value = urlInput.trim();
    if (!value) return null;
    if (!/^https?:\/\//i.test(value)) {
      setError("Only http:// and https:// URLs are accepted.");
      return null;
    }
    if (draft.urls.includes(value)) return null;
    setError(null);
    update("urls", [value, ...draft.urls]);
    setUrlInput("");
    const ok = await checkSingleUrl(value);
    return { url: value, ok };
  };

  const toggleDeliverable = (entry: DeliverableEntry) => {
    setDraft((current) => {
      const next = { ...current.selected };
      if (next[entry.id]) {
        delete next[entry.id];
      } else {
        next[entry.id] = [entry.default_format || entry.supported_formats[0] || "markdown"];
      }
      return { ...current, selected: next };
    });
  };

  const toggleFormat = (deliverableId: string, format: string) => {
    setDraft((current) => {
      const formats = current.selected[deliverableId] ?? [];
      const next = formats.includes(format) ? formats.filter((item) => item !== format) : [...formats, format];
      return { ...current, selected: { ...current.selected, [deliverableId]: next.length ? next : formats } };
    });
  };

  const setDeliverableFormats = (deliverableId: string, formats: string[] | null, replaceIds: string[] = []) => {
    setDraft((current) => {
      const next = { ...current.selected };
      for (const removeId of replaceIds) delete next[removeId];
      if (!formats || formats.length === 0) {
        delete next[deliverableId];
      } else {
        next[deliverableId] = formats;
      }
      return { ...current, selected: next };
    });
  };

  const canContinueStep1 = Boolean(draft.projectId) && sourceCount > 0;
  const canContinueStep2 = selectedIds.length > 0;
  const modelReady = Boolean(
    models?.models?.some((model) => model.enabled && ["AVAILABLE", "READY", "BUSY"].includes(model.state)),
  );

  const startTransformation = async () => {
    if (busy) return;
    if (!draft.projectId || sourceCount === 0 || selectedIds.length === 0) return;
    setBusy(true);
    setError(null);
    try {
      setPhase("Creating the task and registering sources…");
      const title = draft.title.trim() || draft.prompt.trim().slice(0, 80) || draft.objective.trim().slice(0, 80) || "New transformation";
      const inputs: Parameters<typeof api.createTask>[0]["inputs"] = [];
      if (draft.sourceText.trim()) inputs.push({ kind: "prompt", text: draft.sourceText.trim(), text_role: "source" });
      if (draft.prompt.trim()) inputs.push({ kind: "prompt", text: draft.prompt.trim(), text_role: "instruction" });
      for (const url of draft.urls) inputs.push({ kind: "url", url });
      for (const file of files) {
        inputs.push({
          kind: "file",
          sha256: file.sha256,
          filename: file.filename,
          mime_type: file.mime_type,
          size_bytes: file.size_bytes,
        });
      }
      const task = await api.createTask({
        project_id: draft.projectId,
        title,
        objective: draft.objective.trim() || draft.prompt.trim().slice(0, 500),
        audience: normalizeAudience(draft.audience),
        tone: draft.tone,
        language: draft.language,
        detail_level: draft.detailLevel,
        style: draft.style,
        output_format: selectedEntries[0]?.default_format ?? "markdown",
        inputs,
      });
      setPhase("Preparing sources. Extraction and understanding run locally…");
      try {
        await api.startTask(task.id);
      } catch (cause) {
        // A task can still be used when preparation is already complete.
        if (!(cause instanceof ApiError) || cause.status !== 409) throw cause;
      }
      // Wait for ingestion to finish so the transformation has real source content.
      const deadline = Date.now() + 45000;
      for (;;) {
        const sources = await api.listSources(task.id).catch(() => null);
        if (!sources) break;
        const pending = sources.summary.sources.pending;
        if (pending === 0 || Date.now() > deadline) break;
        await new Promise((resolve) => window.setTimeout(resolve, 1200));
      }
      setPhase("Starting the transformation pipeline…");
      const formats: Record<string, string[]> = {};
      for (const id of selectedIds) {
        if (draft.selected[id]?.length) formats[id] = draft.selected[id];
      }
      const normalizedObjective = normalizeObjective(draft.objective || draft.prompt, selectedIds);
      const effectiveStyle =
        selectedIds.some((id) => id.startsWith("vis.")) && !VISUAL_SAFE_STYLES.has(draft.style)
          ? "neutral"
          : draft.style;
      const rawObjective = draft.objective.trim();
      const combinedInstructions = [
        draft.instructions.trim(),
        rawObjective && !(OBJECTIVE_ENUM as readonly string[]).includes(rawObjective.toLowerCase())
          ? `Objective: ${rawObjective}`
          : "",
      ]
        .filter(Boolean)
        .join("\n\n")
        .slice(0, 4000);
      const summaryIds = new Set(["writ.executive_brief", "writ.research_summary", "writ.executive_summary_series"]);
      const hasSummary = selectedIds.some((id) => summaryIds.has(id));
      const allSummary = selectedIds.length > 0 && selectedIds.every((id) => summaryIds.has(id));
      const effectiveSummaryLang = draft.summaryLanguage || "en";
      const constraints: Record<string, string> = {};
      if (draft.infographicLayout && draft.infographicLayout !== "auto") {
        constraints.infographic_layout = draft.infographicLayout;
      }
      if (draft.summaryLayout && draft.summaryLayout !== "auto") {
        constraints.summary_layout = draft.summaryLayout;
      }
      if (selectedIds.includes("writ.management_memo")) {
        constraints.communication_template = "email_letter";
      }
      if (selectedIds.includes("vis.social_card")) {
        constraints.post_layout = "instagram_post";
      }
      if (hasSummary && effectiveSummaryLang !== "en") {
        constraints.summary_language = effectiveSummaryLang;
      }
      if (draft.styleGuideId) {
        constraints.style_guide_id = draft.styleGuideId;
      }
      const audioIds = new Set(["aud.tts_narration", "aud.short_clip", "aud.audiobook_chapter"]);
      const hasAudio = selectedIds.some((id) => audioIds.has(id));
      const videoIds = new Set(["vid.explainer_video"]);
      const hasVideo = selectedIds.some((id) => videoIds.has(id));
      if (selectedIds.includes("vis.flashcards")) {
        constraints.flashcard_count = draft.flashcardCount || "10";
        constraints.flashcard_difficulty = draft.flashcardDifficulty || "medium";
      }
      const created = await api.createTransformation({
        project_id: draft.projectId,
        task_id: task.id,
        request_text: draft.prompt.trim() || rawObjective || title,
        deliverable_ids: selectedIds,
        deliverable_formats: formats,
        audience: normalizeAudience(draft.audience),
        tone: draft.tone,
        language: allSummary ? effectiveSummaryLang : draft.language,
        detail_level: draft.detailLevel,
        style: effectiveStyle,
        ...(hasAudio
          ? {
              audio_style: draft.audioStyle || "summary",
              audio_length: draft.audioLength || "short",
              audio_voice: draft.audioVoice || "female",
              audio_language: draft.audioLanguage || "en",
            }
          : {}),
        ...(hasVideo
          ? {
              video_style: draft.videoStyle || "auto",
              video_animation: draft.videoAnimation || "calm",
              video_length: draft.videoLength || "short",
              video_format: draft.videoFormat || "explainer",
              video_focus: draft.videoFocus || "auto",
              video_focus_note: draft.videoFocus === "custom" ? draft.videoFocusNote.trim() : "",
              video_voice: draft.videoVoice || "female",
              video_language: draft.videoLanguage || "en",
            }
          : {}),
        objective: normalizedObjective,
        instructions: combinedInstructions,
        exclusions: draft.exclusions.trim(),
        style_guide_id: draft.styleGuideId || undefined,
        output_constraints: Object.keys(constraints).length ? constraints : undefined,
      });
      try {
        window.localStorage.removeItem(DRAFT_KEY);
      } catch {
        // ignore
      }
      notify(
        isSupervisor ? "Generation started. Opening supervisor output." : "Transformation started. Opening the workspace.",
        "success",
      );
      router.push(
        isSupervisor
          ? `/supervisor-portal/transformations/${created.id}`
          : `/transformations/${created.id}/workspace`,
      );
    } catch (cause) {
      setError(cause instanceof ApiError ? cause.message : "Could not start the transformation.");
      setBusy(false);
      setPhase("");
    }
  };

  if (mode === "convert") return null;

  if (loadingData && !hydrated) {
    return (
      <div className="page-shell">
        <LoadingState label="Preparing the creation workspace…" />
      </div>
    );
  }

  return (
    <div className="page-shell">
      <div className="flex flex-col gap-3 border-b border-subtle pb-4 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <p className="eyebrow">{isSupervisor ? "SUPERVISOR WORKFLOW" : "CREATE"}</p>
          <h1 className="mt-0.5 text-[22px] font-semibold tracking-[-0.01em] text-primary">
            {isSupervisor ? "Inputs, goals and generate" : "New transformation"}
          </h1>
          <p className="mt-1 max-w-2xl text-[13px] text-secondary">
            {isSupervisor
              ? "Provide your inputs, set the deliverable goal, and generate. Any security-flagged output requires Admin approval before download."
              : "Add source material, choose the deliverable you need, then review the plan before it starts."}
          </p>
        </div>
        {!isSupervisor ? (
          <Link href="/transformations/new?mode=convert" className="btn-secondary text-xs">
            Convert a file format instead
          </Link>
        ) : null}
      </div>

      <ol className="grid gap-2 sm:grid-cols-3" aria-label="Transformation steps">
        {stepsList.map((item) => {
          const active = step === item.id;
          const done = step > item.id;
          return (
            <li key={item.id}>
              <button
                type="button"
                onClick={() => {
                  if (item.id < step) setStep(item.id);
                }}
                disabled={item.id > step}
                className={`flex w-full items-center gap-3 rounded-xl border px-3.5 py-3 text-left transition-colors ${
                  active
                    ? "border-[#0a0a0a] bg-[#fff5f5]"
                    : done
                      ? "border-[#e4e4e7] bg-white hover:bg-[#fafafa]"
                      : "border-subtle bg-white opacity-70"
                }`}
                aria-current={active ? "step" : undefined}
              >
                <span
                  className={`flex h-7 w-7 shrink-0 items-center justify-center rounded-full text-[12px] font-semibold ${
                    active || done ? "bg-[#0a0a0a] text-white" : "bg-[#f4f4f5] text-secondary"
                  }`}
                >
                  {done ? <CheckCircleIcon size={15} /> : item.id}
                </span>
                <span>
                  <span className="block text-[13px] font-semibold text-primary">{item.label}</span>
                  <span className="block text-[11px] text-tertiary">{item.hint}</span>
                </span>
              </button>
            </li>
          );
        })}
      </ol>

      {error ? (
        <div role="alert" className="rounded-card border border-[#f3c9ce] bg-[#fff7f8] px-4 py-3 text-sm text-[#a8434e]">
          {error}
        </div>
      ) : null}

      {step === 1 ? (
        <NotebookSourceStudio
          projects={projects}
          projectId={draft.projectId}
          onProjectChange={(value) => update("projectId", value)}
          newProjectName={newProjectName}
          onNewProjectNameChange={setNewProjectName}
          onCreateProject={createProject}
          files={files}
          onAddStoredFile={addStoredFile}
          onRemoveFile={(sha256) => setFiles((current) => current.filter((item) => item.sha256 !== sha256))}
          urls={draft.urls}
          urlInput={urlInput}
          onUrlInputChange={setUrlInput}
          urlChecks={urlChecks}
          onAddUrl={addUrl}
          onRetryUrl={checkSingleUrl}
          onRemoveUrl={(url) => update("urls", draft.urls.filter((item) => item !== url))}
          sourceText={draft.sourceText}
          onSourceTextChange={(value) => update("sourceText", value)}
          title={draft.title}
          onTitleChange={(value) => update("title", value)}
          prompt={draft.prompt}
          onPromptChange={(value) => update("prompt", value)}
          objective={draft.objective}
          onObjectiveChange={(value) => update("objective", value)}
          canContinue={canContinueStep1}
          onContinue={() => setStep(2)}
          onUploadingChange={setUploading}
          onError={setError}
          onNotify={notify}
        />
      ) : null}

      {step === 2 ? (
        <NotebookOutputStudio
          deliverables={deliverables}
          selected={draft.selected}
          onSetDeliverableFormats={setDeliverableFormats}
          onToggleDeliverable={toggleDeliverable}
          onToggleFormat={toggleFormat}
          audience={draft.audience}
          tone={draft.tone}
          language={draft.language}
          detailLevel={draft.detailLevel}
          style={draft.style}
          instructions={draft.instructions}
          exclusions={draft.exclusions}
          infographicLayout={draft.infographicLayout}
          summaryLayout={draft.summaryLayout}
          summaryLanguage={draft.summaryLanguage}
          audioStyle={draft.audioStyle}
          audioLength={draft.audioLength}
          audioVoice={draft.audioVoice}
          audioLanguage={draft.audioLanguage}
          videoStyle={draft.videoStyle}
          videoAnimation={draft.videoAnimation}
          videoLength={draft.videoLength}
          videoFormat={draft.videoFormat}
          videoFocus={draft.videoFocus}
          videoFocusNote={draft.videoFocusNote}
          videoVoice={draft.videoVoice}
                     videoLanguage={draft.videoLanguage}
           flashcardCount={draft.flashcardCount}
           flashcardDifficulty={draft.flashcardDifficulty}
           styleGuideId={draft.styleGuideId}
          styleGuides={styleGuides}
          sourceCount={sourceCount}
          promptGoal={draft.prompt}
          options={options}
          onUpdateField={(field, value) => update(field, value)}
          onChangeInfographicLayout={(value) => update("infographicLayout", value)}
          onChangeSummaryLayout={(value) => update("summaryLayout", value)}
          onChangeSummaryLanguage={(value) => update("summaryLanguage", value)}
          onChangeAudioStyle={(value) => update("audioStyle", value)}
          onChangeAudioLength={(value) => update("audioLength", value)}
          onChangeAudioVoice={(value) => update("audioVoice", value)}
          onChangeAudioLanguage={(value) => update("audioLanguage", value)}
          onChangeVideoStyle={(value) => update("videoStyle", value)}
          onChangeVideoAnimation={(value) => update("videoAnimation", value)}
          onChangeVideoLength={(value) => update("videoLength", value)}
          onChangeVideoFormat={(value) => update("videoFormat", value)}
          onChangeVideoFocus={(value) => update("videoFocus", value)}
          onChangeVideoFocusNote={(value) => update("videoFocusNote", value)}
          onChangeVideoVoice={(value) => update("videoVoice", value)}
          onChangeVideoLanguage={(value) => update("videoLanguage", value)}
                     onChangeStyleGuideId={(value) => update("styleGuideId", value)}
           onChangeFlashcardCount={(value) => update("flashcardCount", value)}
           onChangeFlashcardDifficulty={(value) => update("flashcardDifficulty", value)}
          onContinueToReview={() => setStep(3)}
          onNotify={notify}
        />
      ) : null}

      {step === 3 ? (
        <div className="grid gap-5 xl:grid-cols-[minmax(0,1.5fr)_minmax(0,1fr)]">
          <section className="panel">
            <h2 className="panel-title">{isSupervisor ? "3. Generate output" : "3. Review the plan"}</h2>
            <p className="mt-1 text-[12.5px] text-secondary">
              {isSupervisor
                ? "Confirm your inputs and goals to generate your PDF or deliverable locally."
                : "Check what DYNAMISM will process and create before it starts."}
            </p>
            <div className="mt-4 grid gap-4 md:grid-cols-2">
              <div className="rounded-xl border border-subtle bg-[#fafafa] p-4">
                <p className="section-label">Sources</p>
                <p className="mt-1.5 text-[13px] font-semibold text-primary">
                  {files.length + draft.urls.length + (draft.sourceText.trim() ? 1 : 0)} source item(s)
                </p>
                <ul className="mt-2 space-y-1 text-[12px] text-secondary">
                  {files.map((file) => <li key={file.sha256}>File · {file.filename}</li>)}
                  {draft.urls.map((url) => <li key={url} className="truncate">URL · {url}</li>)}
                  {draft.sourceText.trim() ? <li>Pasted text · {draft.sourceText.length} characters</li> : null}
                  {draft.prompt.trim() ? <li>Goal · {draft.prompt.slice(0, 120)}</li> : null}
                </ul>
                <p className="mt-2 text-[11px] text-tertiary">Project: {projects.find((item) => item.id === draft.projectId)?.name ?? "—"}</p>
              </div>
              <div className="rounded-xl border border-subtle bg-[#fafafa] p-4">
                <p className="section-label">Outputs</p>
                <ul className="mt-2 space-y-2 text-[12.5px]">
                  {selectedEntries.map((entry) => (
                    <li key={entry.id}>
                      <span className="font-semibold text-primary">{entry.name}</span>
                      <span className="mt-0.5 block text-[11.5px] text-secondary">
                        Formats: {(draft.selected[entry.id] ?? [entry.default_format]).join(", ")}
                      </span>
                    </li>
                  ))}
                </ul>
                <p className="mt-3 text-[11.5px] text-secondary">
                  {(() => {
                    const sumIds = new Set(["writ.executive_brief", "writ.research_summary", "writ.executive_summary_series"]);
                    const allSum = selectedIds.length > 0 && selectedIds.every((id) => sumIds.has(id));
                    const shownLang = allSum ? draft.summaryLanguage || "en" : draft.language;
                    return `Audience: ${draft.audience} · Tone: ${draft.tone} · Language: ${shownLang} · Detail: ${draft.detailLevel}`;
                  })()}
                </p>
              </div>
            </div>
            <div className="mt-4">
              <p className="section-label">Processing stages</p>
              <ol className="mt-2 grid gap-2 sm:grid-cols-3">
                {["Ingest and extract sources", "Understand and build evidence", "Generate deliverables and validate files"].map((stage, index) => (
                  <li key={stage} className="rounded-xl border border-subtle px-3 py-2.5 text-[12px] text-secondary">
                    <span className="mr-1.5 font-semibold text-[#fb0000]">{index + 1}</span>
                    {stage}
                  </li>
                ))}
              </ol>
              <p className="mt-2 text-[11.5px] text-tertiary">
                Generated content is not approved. It goes to human review, then approval and export.
              </p>
            </div>
            {busy ? (
              <div className="mt-4 rounded-xl border border-[#e4e4e7] bg-[#fafafa] px-4 py-3">
                <p className="text-[12.5px] font-semibold text-[#0a0a0a]">{phase || "Working…"}</p>
                <div className="mt-2 h-1.5 overflow-hidden rounded-full bg-[#e4e4e7]">
                  <div className="h-full w-1/3 animate-pulse rounded-full bg-[#fb0000]" />
                </div>
              </div>
            ) : null}
          </section>

          <aside className="flex flex-col gap-4">
            <section className="panel">
              <h2 className="panel-title">Execution readiness</h2>
              <ul className="mt-3 space-y-2 text-[12.5px]">
                <li className="flex items-center justify-between gap-2">
                  <span className="text-secondary">API</span>
                  <span className={health ? "font-medium text-[#2c9972]" : "font-medium text-[#c18a3d]"}>
                    {health ? `Available · ${health.status}` : "Not reachable"}
                  </span>
                </li>
                <li className="flex items-center justify-between gap-2">
                  <span className="text-secondary">Local model gateway</span>
                  <span className={modelReady ? "font-medium text-[#2c9972]" : "font-medium text-[#c18a3d]"}>
                    {modelReady ? "Model ready" : models?.gateway?.status === "ok" ? "No ready model" : "Unavailable"}
                  </span>
                </li>
                <li className="flex items-center justify-between gap-2">
                  <span className="text-secondary">Worker</span>
                  <span className={health?.components.worker.status === "ok" ? "font-medium text-[#2c9972]" : "font-medium text-[#c18a3d]"}>
                    {health?.components.worker.status ?? "unknown"}
                  </span>
                </li>
                <li className="flex items-center justify-between gap-2">
                  <span className="text-secondary">Project selected</span>
                  <span className={draft.projectId ? "font-medium text-[#2c9972]" : "font-medium text-[#d35c67]"}>
                    {draft.projectId ? "Yes" : "No"}
                  </span>
                </li>
                <li className="flex items-center justify-between gap-2">
                  <span className="text-secondary">Deliverable selected</span>
                  <span className={selectedIds.length > 0 ? "font-medium text-[#2c9972]" : "font-medium text-[#d35c67]"}>
                    {selectedIds.length}
                  </span>
                </li>
              </ul>
              {!modelReady ? (
                <p className="mt-3 rounded-lg bg-[#fffaf1] px-3 py-2 text-[11.5px] leading-relaxed text-[#8a6424]">
                  No ready local model was found. Ingestion still runs, but generation may fail until a model is enabled in AI Infrastructure.
                </p>
              ) : null}
              <button
                type="button"
                className="btn-primary mt-4 w-full !py-2.5"
                onClick={() => void startTransformation()}
                disabled={busy || !draft.projectId || sourceCount === 0 || selectedIds.length === 0}
              >
                {busy ? "Generating…" : isSupervisor ? "Generate output" : "Start transformation"}
              </button>
              <p className="mt-2 text-center text-[11px] text-tertiary">
                {isSupervisor
                  ? "If a security reason is detected, you can request Admin review before downloading."
                  : "You can edit, review and export in the transformation workspace."}
              </p>
            </section>
          </aside>
        </div>
      ) : null}

      <div className="flex items-center justify-between border-t border-subtle pt-4">
        <button
          type="button"
          className="btn-secondary"
          onClick={() => setStep((current) => (current > 1 ? ((current - 1) as Step) : current))}
          disabled={step === 1 || busy}
        >
          Back
        </button>
        <div className="flex items-center gap-2">
          {step < 3 ? (
            <button
              type="button"
              className="btn-primary"
              onClick={() => setStep((current) => ((current + 1) as Step))}
              disabled={step === 1 ? !canContinueStep1 || uploading : !canContinueStep2}
            >
              Continue
            </button>
          ) : null}
          {step === 1 && !canContinueStep1 ? (
            <span className="hidden text-[11.5px] text-tertiary sm:inline">Add a project and at least one source to continue.</span>
          ) : null}
          {step === 2 && !canContinueStep2 ? (
            <span className="hidden text-[11.5px] text-tertiary sm:inline">Select at least one deliverable.</span>
          ) : null}
        </div>
      </div>
    </div>
  );
}

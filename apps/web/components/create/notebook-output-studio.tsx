"use client";

import { useEffect, useMemo, useState } from "react";
import { AnimatePresence, motion, useReducedMotion } from "motion/react";
import {
  AudioLinesIcon,
  BarChart3Icon,
  BookOpenTextIcon,
  CheckIcon,
  FileTextIcon,
  GlobeIcon,
  HelpCircleIcon,
  LayersIcon,
  ListChecksIcon,
  MailIcon,
  NetworkIcon,
  PencilIcon,
  PresentationIcon,
  Share2Icon,
  SlidersHorizontalIcon,
  SparklesIcon,
  Trash2Icon,
  VideoIcon,
  XIcon,
} from "lucide-react";

import type { DeliverableEntry } from "@/lib/deliverable-types";
import { EmptyState } from "../empty-state";

export type StudioCategoryKey = "summary" | "infographic" | "reports" | "email" | "post";

interface PresetDefinition {
  deliverableId: string;
  title: string;
  description: string;
  defaultFormats: string[];
  badge?: string;
  disabled?: boolean;
}

interface StudioTileDefinition {
  key: string;
  label: string;
  category?: StudioCategoryKey;
  available: boolean;
  subtitle: string;
  badge?: string;
  accentClass: string;
  iconBgClass: string;
  renderIcon: () => React.ReactNode;
}

const STUDIO_PRESETS: Record<
  StudioCategoryKey,
  {
    modalTitle: string;
    focusLabel: string;
    focusPlaceholder: string;
    quickChips: { label: string; addition: string }[];
    presets: PresetDefinition[];
  }
> = {
  summary: {
    modalTitle: "Customise Summary",
    focusLabel: "What should the AI focus on in this summary?",
    focusPlaceholder: "Highlight the key arguments, critical metrics and recommended decisions.",
    quickChips: [
      { label: "+ Core Insights", addition: "Focus on core insights and main takeaways." },
      { label: "+ Beginner Guide", addition: "Explain concepts clearly for a first-time reader." },
      { label: "+ Practical Application", addition: "Emphasise concrete actions and real-world next steps." },
    ],
    presets: [
      {
        deliverableId: "writ.executive_brief",
        title: "Executive Brief",
        description: "A concise decision-ready brief synthesising findings and next actions.",
        defaultFormats: ["pdf"],
        badge: "Recommended",
      },
      {
        deliverableId: "writ.research_summary",
        title: "Research Summary",
        description: "Structured synthesis of source evidence, themes and grounded conclusions.",
        defaultFormats: ["pdf"],
      },
      {
        deliverableId: "writ.executive_summary_series",
        title: "Summary Series",
        description: "Multi-part formatted executive summary packet exported cleanly as PDF.",
        defaultFormats: ["pdf"],
      },
    ],
  },
  infographic: {
    modalTitle: "Customise Infographic",
    focusLabel: "What should the infographic highlight visually?",
    focusPlaceholder: "Visualise key comparisons, headline stats and a step-by-step flow.",
    quickChips: [
      { label: "+ Key Statistics", addition: "Spotlight headline metrics and quantitative figures." },
      { label: "+ Visual Timeline", addition: "Arrange key events, milestones and phases chronologically." },
      { label: "+ Comparison Cards", addition: "Compare key options, trade-offs and pros/cons clearly." },
    ],
    presets: [
      {
        deliverableId: "vis.one_page_infographic",
        title: "One-Page Poster",
        description: "High-impact visual summary structured into clear bento cards.",
        defaultFormats: ["png"],
        badge: "Recommended",
      },
      {
        deliverableId: "vis.timeline_infographic",
        title: "Timeline Visual",
        description: "Chronological visual overview mapping dates, milestones and progression.",
        defaultFormats: ["svg"],
      },
      {
        deliverableId: "vis.visual_abstract",
        title: "Visual Abstract",
        description: "Diagrammatic poster distilling core relationships and findings at a glance.",
        defaultFormats: ["png"],
      },
    ],
  },
  reports: {
    modalTitle: "Customise Reports",
    focusLabel: "What should this report examine in detail?",
    focusPlaceholder: "Provide thorough technical analysis, evidence citations, risks and recommendations.",
    quickChips: [
      { label: "+ Technical Deep Dive", addition: "Include detailed methodology, architecture and evidence." },
      { label: "+ Risks & Mitigations", addition: "Highlight risks, gaps and mitigation strategies." },
      { label: "+ Formal Sign-off", addition: "Structure sections cleanly for stakeholder review and sign-off." },
    ],
    presets: [
      {
        deliverableId: "writ.technical_report",
        title: "Technical Report",
        description: "Comprehensive structured report with evidence, analysis and citations.",
        defaultFormats: ["pdf"],
        badge: "Recommended",
      },
      {
        deliverableId: "writ.status_report",
        title: "Status Report",
        description: "Clear progress, blockers, risks and milestone tracker for teams.",
        defaultFormats: ["md"],
      },
      {
        deliverableId: "int.interactive_report",
        title: "Interactive Report",
        description: "Self-contained HTML report with interactive section navigation.",
        defaultFormats: ["html"],
      },
    ],
  },
  email: {
    modalTitle: "Customise Email",
    focusLabel: "What should this formal email or business letter communicate?",
    focusPlaceholder: "State the purpose, key evidence details, and the clear request or next step.",
    quickChips: [
      { label: "+ Direct Request", addition: "Open directly with the primary request and action needed." },
      { label: "+ Executive Update", addition: "Summarise factual progress cleanly in structured paragraphs." },
      { label: "+ Formal Closing", addition: "Close politely by reiterating purpose and thanking the recipient." },
    ],
    presets: [
      {
        deliverableId: "writ.management_memo",
        title: "Email & Business Letter",
        description: "Plain-paper orange-bordered business letter & email template (English only).",
        defaultFormats: ["pdf"],
        badge: "Working",
      },
    ],
  },
  post: {
    modalTitle: "Customise Post",
    focusLabel: "What should this social post highlight?",
    focusPlaceholder: "Spotlight 4 high-impact takeaways in crisp bulleted pill cards for Instagram.",
    quickChips: [
      { label: "+ Strong Hook", addition: "Lead with an attention-grabbing hook in Card 1." },
      { label: "+ 4 Key Tips", addition: "Structure into 4 themed Instagram pill sections with bullet points." },
      { label: "+ Clear CTA", addition: "End the final card with an engaging takeaway or call to action." },
    ],
    presets: [
      {
        deliverableId: "vis.social_card",
        title: "Insta",
        description: "Instagram pill-guide visual post template with dashed curved flow (English only).",
        defaultFormats: ["png"],
        badge: "Working",
      },
      {
        deliverableId: "__soon_facebook",
        title: "Facebook",
        description: "Facebook structured post layout — coming soon.",
        defaultFormats: ["png"],
        badge: "Soon",
        disabled: true,
      },
      {
        deliverableId: "__soon_x",
        title: "X",
        description: "X short-form post & thread visual — coming soon.",
        defaultFormats: ["png"],
        badge: "Soon",
        disabled: true,
      },
    ],
  },
};

const STUDIO_TILES: StudioTileDefinition[] = [
  {
    key: "summary",
    label: "Summary",
    category: "summary",
    available: true,
    subtitle: "Brief, research notes & synthesis",
    accentClass: "border-[#e4e4e7] bg-white hover:border-[#0a0a0a]",
    iconBgClass: "bg-[#fff1f2] text-[#fb0000]",
    renderIcon: () => <BookOpenTextIcon size={17} />,
  },
  {
    key: "infographic",
    label: "Infographic",
    category: "infographic",
    available: true,
    subtitle: "Poster, timeline & visual abstract",
    accentClass: "border-[#e4e4e7] bg-white hover:border-[#0a0a0a]",
    iconBgClass: "bg-[#fffbeb] text-[#d97706]",
    renderIcon: () => <BarChart3Icon size={17} />,
  },
  {
    key: "reports",
    label: "Reports",
    category: "reports",
    available: true,
    subtitle: "Technical, status & HTML report",
    accentClass: "border-[#e4e4e7] bg-white hover:border-[#0a0a0a]",
    iconBgClass: "bg-[#fef2f2] text-[#e11d48]",
    renderIcon: () => <FileTextIcon size={17} />,
  },
  {
    key: "email",
    label: "Email",
    category: "email",
    available: true,
    subtitle: "Formal business email & letter",
    accentClass: "border-[#e4e4e7] bg-white hover:border-[#0a0a0a]",
    iconBgClass: "bg-[#fff7ed] text-[#ea580c]",
    renderIcon: () => <MailIcon size={17} />,
  },
  {
    key: "post",
    label: "Post",
    category: "post",
    available: true,
    subtitle: "Insta (working), Facebook & X",
    accentClass: "border-[#e4e4e7] bg-white hover:border-[#0a0a0a]",
    iconBgClass: "bg-[#fdf2f8] text-[#db2777]",
    renderIcon: () => <Share2Icon size={17} />,
  },
  {
    key: "audio",
    label: "Audio Overview",
    available: false,
    badge: "Soon",
    subtitle: "Spoken host walkthrough",
    accentClass: "border-subtle bg-[#fafafa]",
    iconBgClass: "bg-[#eef2ff] text-[#4f46e5]",
    renderIcon: () => <AudioLinesIcon size={17} />,
  },
  {
    key: "slide_deck",
    label: "Slide deck",
    available: false,
    badge: "Soon",
    subtitle: "Presentation slides",
    accentClass: "border-subtle bg-[#fafafa]",
    iconBgClass: "bg-[#fdf2f8] text-[#db2777]",
    renderIcon: () => <PresentationIcon size={17} />,
  },
  {
    key: "video",
    label: "Video Overview",
    available: false,
    badge: "Soon",
    subtitle: "Narrated visual explainer",
    accentClass: "border-subtle bg-[#fafafa]",
    iconBgClass: "bg-[#ecfdf5] text-[#059669]",
    renderIcon: () => <VideoIcon size={17} />,
  },
  {
    key: "mind_map",
    label: "Mind Map",
    available: false,
    badge: "Soon",
    subtitle: "Interactive concept tree",
    accentClass: "border-subtle bg-[#fafafa]",
    iconBgClass: "bg-[#f3e8ff] text-[#7c3aed]",
    renderIcon: () => <NetworkIcon size={17} />,
  },
  {
    key: "flashcards",
    label: "Flashcards",
    available: false,
    badge: "Soon",
    subtitle: "Study & recall cards",
    accentClass: "border-subtle bg-[#fafafa]",
    iconBgClass: "bg-[#fefce8] text-[#ca8a04]",
    renderIcon: () => <LayersIcon size={17} />,
  },
  {
    key: "quiz",
    label: "Quiz",
    available: false,
    badge: "Soon",
    subtitle: "Knowledge check questions",
    accentClass: "border-subtle bg-[#fafafa]",
    iconBgClass: "bg-[#f0fdfa] text-[#0d9488]",
    renderIcon: () => <HelpCircleIcon size={17} />,
  },
  {
    key: "sites",
    label: "Sites",
    available: false,
    badge: "Soon",
    subtitle: "Published mini site",
    accentClass: "border-subtle bg-[#fafafa]",
    iconBgClass: "bg-[#eff6ff] text-[#2563eb]",
    renderIcon: () => <GlobeIcon size={17} />,
  },
  {
    key: "comics",
    label: "Comics",
    available: false,
    badge: "Soon",
    subtitle: "Visual story panels",
    accentClass: "border-subtle bg-[#fafafa]",
    iconBgClass: "bg-[#fff1f2] text-[#e11d48]",
    renderIcon: () => <SparklesIcon size={17} />,
  },
];

const AUDIENCE_LABELS: Record<string, string> = {
  GENERAL_PUBLIC: "General audience",
  STUDENTS: "Students",
  TECHNICAL: "Technical team",
  MANAGEMENT: "Management",
  EXECUTIVES: "Executives",
  RESEARCHERS: "Researchers",
  DOMAIN_EXPERTS: "Domain experts",
};

const SUMMARY_LAYOUT_OPTIONS: {
  id: string;
  label: string;
  caption: string;
  swatch: string;
}[] = [
  { id: "auto", label: "Auto match", caption: "Adapts to prompt & sections", swatch: "#0a0a0a" },
  { id: "kpi_pillars", label: "KPI Pillars", caption: "Share ring, 4 color pillars & chevrons", swatch: "#DE5332" },
  { id: "executive_grid", label: "Executive Grid", caption: "Slate metadata & milestone matrix", swatch: "#2E3B4E" },
  { id: "editorial_cards", label: "Editorial Cards", caption: "Navy title, cream pills & split columns", swatch: "#355C8A" },
  { id: "modern_accent", label: "Modern Accent", caption: "Gradient bar, cobalt header & ring arcs", swatch: "#4B6EB3" },
  { id: "datasheet_spread", label: "Datasheet Spread", caption: "Blue panels, tables & timeline flow", swatch: "#1A82C4" },
];

const INFOGRAPHIC_LAYOUT_OPTIONS: {
  id: string;
  label: string;
  caption: string;
  swatch: string;
}[] = [
  { id: "auto", label: "Auto match", caption: "Adapts to prompt & data", swatch: "#0a0a0a" },
  { id: "tree_workflow", label: "Layered Tree", caption: "Connected tier-by-tier graph", swatch: "#2563EB" },
  { id: "ribbon_timeline", label: "Ribbon Flow", caption: "Gradient vertical milestones", swatch: "#EA580C" },
  { id: "winding_timeline", label: "S-Curve Path", caption: "Winding left/right timeline", swatch: "#2E83A6" },
  { id: "radial_ring", label: "Radial Hub", caption: "Center core + outer pills", swatch: "#40939F" },
  { id: "zigzag_loops", label: "Pill Loops", caption: "Alternating crescent cards", swatch: "#EF233C" },
  { id: "gear_cycle", label: "Orbit Cycle", caption: "Interlocking circular petals", swatch: "#70B731" },
];

function findCategoryForDeliverable(deliverableId: string): StudioCategoryKey | null {
  for (const cat of Object.keys(STUDIO_PRESETS) as StudioCategoryKey[]) {
    if (STUDIO_PRESETS[cat].presets.some((p) => p.deliverableId === deliverableId)) {
      return cat;
    }
  }
  return null;
}

export interface NotebookOutputStudioProps {
  deliverables: DeliverableEntry[];
  selected: Record<string, string[]>;
  onSetDeliverableFormats: (deliverableId: string, formats: string[] | null, replaceIds?: string[]) => void;
  onToggleDeliverable: (entry: DeliverableEntry) => void;
  onToggleFormat: (deliverableId: string, format: string) => void;
  audience: string;
  tone: string;
  language: string;
  detailLevel: string;
  style: string;
  instructions: string;
  exclusions: string;
  infographicLayout?: string;
  summaryLayout?: string;
  summaryLanguage?: string;
  styleGuideId?: string;
  styleGuides?: { id: string; name: string; description?: string; tone?: string; detail_level?: string; style?: string; summary_layout?: string; citation_style?: string; is_default?: boolean }[];
  sourceCount: number;
  promptGoal: string;
  options: {
    audiences: string[];
    tones: string[];
    languages: { code: string; label: string }[];
    summary_languages?: { code: string; label: string }[];
    detail_levels: string[];
    styles: string[];
  };
  onUpdateField: (
    field: "audience" | "tone" | "language" | "detailLevel" | "style" | "instructions" | "exclusions",
    value: string,
  ) => void;
  onChangeInfographicLayout?: (layout: string) => void;
  onChangeSummaryLayout?: (layout: string) => void;
  onChangeSummaryLanguage?: (lang: string) => void;
  onChangeStyleGuideId?: (id: string) => void;
  onContinueToReview: () => void;
  onNotify?: (message: string, tone?: "info" | "success" | "danger") => void;
}

export function NotebookOutputStudio({
  deliverables,
  selected,
  onSetDeliverableFormats,
  onToggleDeliverable,
  onToggleFormat,
  audience,
  tone,
  language,
  detailLevel,
  style,
  instructions,
  exclusions,
  infographicLayout = "auto",
  summaryLayout = "auto",
  summaryLanguage = "en",
  styleGuideId = "",
  styleGuides = [],
  sourceCount,
  promptGoal,
  options,
  onUpdateField,
  onChangeInfographicLayout,
  onChangeSummaryLayout,
  onChangeSummaryLanguage,
  onChangeStyleGuideId,
  onContinueToReview,
  onNotify,
}: NotebookOutputStudioProps) {
  const prefersReducedMotion = useReducedMotion();
  const [activeModalCategory, setActiveModalCategory] = useState<StudioCategoryKey | null>(null);
  const [showCatalogDrawer, setShowCatalogDrawer] = useState(false);
  const [showStyleEditor, setShowStyleEditor] = useState(false);
  const [search, setSearch] = useState("");
  const [family, setFamily] = useState("");

  // Modal draft state (only committed on Save or Save & Review)
  const [modalPresetId, setModalPresetId] = useState<string>("");
  const [modalFormats, setModalFormats] = useState<string[]>([]);
  const [modalLanguage, setModalLanguage] = useState(language);
  const [modalDetail, setModalDetail] = useState(detailLevel);
  const [modalAudience, setModalAudience] = useState(audience);
  const [modalTone, setModalTone] = useState(tone);
  const [modalFocus, setModalFocus] = useState(instructions);
  const [modalLayout, setModalLayout] = useState(infographicLayout);
  const [modalSummaryLayout, setModalSummaryLayout] = useState(summaryLayout);

  const summaryLanguageOptions = useMemo(
    () =>
      options.summary_languages?.length
        ? options.summary_languages
        : [
            { code: "en", label: "English" },
            { code: "hi", label: "Hindi (हिन्दी)" },
            { code: "te", label: "Telugu (తెలుగు)" },
          ],
    [options.summary_languages],
  );

  const selectedEntries = useMemo(
    () => deliverables.filter((item) => Boolean(selected[item.id])),
    [deliverables, selected],
  );
  const selectedIds = Object.keys(selected);

  const deliverableById = useMemo(() => {
    const map = new Map<string, DeliverableEntry>();
    for (const item of deliverables) map.set(item.id, item);
    return map;
  }, [deliverables]);

  const filteredCatalog = useMemo(() => {
    const term = search.trim().toLowerCase();
    return deliverables.filter((item) => {
      if (family && item.family !== family) return false;
      if (!term) return true;
      return `${item.id} ${item.name} ${item.purpose ?? ""} ${item.description ?? ""}`.toLowerCase().includes(term);
    });
  }, [deliverables, family, search]);

  const openCategoryModal = (category: StudioCategoryKey) => {
    const config = STUDIO_PRESETS[category];
    const existingPreset = config.presets.find((preset) => !preset.disabled && Boolean(selected[preset.deliverableId]));
    const initialPreset = existingPreset ?? config.presets.find((preset) => !preset.disabled) ?? config.presets[0];
    const entry = deliverableById.get(initialPreset.deliverableId);
    const existingFormats = selected[initialPreset.deliverableId];
    const preferredDefault = initialPreset.defaultFormats.filter(
      (fmt) => !entry?.supported_formats?.length || entry.supported_formats.includes(fmt),
    );
    const defaultFormats =
      existingFormats && existingFormats.length > 0
        ? existingFormats
        : preferredDefault.length > 0
          ? preferredDefault
          : entry?.default_format
            ? [entry.default_format]
            : initialPreset.defaultFormats;

    setModalPresetId(initialPreset.deliverableId);
    setModalFormats(defaultFormats);
    setModalLanguage(
      category === "summary" ? summaryLanguage || "en" : category === "email" || category === "post" ? "en" : language,
    );
    setModalDetail(detailLevel);
    setModalAudience(audience);
    setModalTone(tone);
    setModalFocus(instructions || promptGoal);
    setModalLayout(infographicLayout || "auto");
    setModalSummaryLayout(summaryLayout || "auto");
    setActiveModalCategory(category);
  };

  useEffect(() => {
    if (!activeModalCategory) return;
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        setActiveModalCategory(null);
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [activeModalCategory]);

  const activeModalConfig = activeModalCategory ? STUDIO_PRESETS[activeModalCategory] : null;
  const activeModalEntry = modalPresetId ? deliverableById.get(modalPresetId) : undefined;
  const activePresetMeta = activeModalConfig?.presets.find((p) => p.deliverableId === modalPresetId);
  const availableFormatsForModal = useMemo(() => {
    if (activeModalEntry?.supported_formats?.length) return activeModalEntry.supported_formats;
    return activePresetMeta?.defaultFormats ?? ["md"];
  }, [activeModalEntry, activePresetMeta]);

  const handleSelectModalPreset = (preset: PresetDefinition) => {
    if (preset.disabled) return;
    setModalPresetId(preset.deliverableId);
    const existingFormats = selected[preset.deliverableId];
    if (existingFormats?.length) {
      setModalFormats(existingFormats);
    } else {
      const entry = deliverableById.get(preset.deliverableId);
      const preferred = preset.defaultFormats.filter(
        (fmt) => !entry?.supported_formats?.length || entry.supported_formats.includes(fmt),
      );
      setModalFormats(
        preferred.length > 0 ? preferred : entry?.default_format ? [entry.default_format] : preset.defaultFormats,
      );
    }
  };

  const handleToggleModalFormat = (format: string) => {
    setModalFormats((current) => {
      if (current.includes(format)) {
        return current.length > 1 ? current.filter((item) => item !== format) : current;
      }
      return [...current, format];
    });
  };

  const handleQuickChip = (addition: string) => {
    setModalFocus((current) => {
      const trimmed = current.trim();
      if (trimmed.includes(addition)) return current;
      return trimmed ? `${trimmed}\n${addition}` : addition;
    });
  };

  const commitModalSelection = (advanceToReview: boolean) => {
    if (!activeModalCategory || !activeModalConfig || !modalPresetId) return;
    const siblingIds = activeModalConfig.presets
      .map((preset) => preset.deliverableId)
      .filter((id) => id !== modalPresetId && Boolean(selected[id]));

    onUpdateField("detailLevel", modalDetail);
    onUpdateField("audience", modalAudience);
    onUpdateField("tone", modalTone);
    onUpdateField("instructions", modalFocus.trim());
    if (activeModalCategory === "summary") {
      onChangeSummaryLayout?.(modalSummaryLayout);
      onChangeSummaryLanguage?.(modalLanguage);
    } else {
      onUpdateField("language", modalLanguage);
    }
    if (activeModalCategory === "infographic") {
      onChangeInfographicLayout?.(modalLayout);
    }

    const finalFormats = modalFormats.length ? modalFormats : [availableFormatsForModal[0] ?? "md"];
    onSetDeliverableFormats(modalPresetId, finalFormats, siblingIds);

    const presetName = activePresetMeta?.title ?? activeModalEntry?.name ?? modalPresetId;
    setActiveModalCategory(null);
    onNotify?.(`${presetName} (${finalFormats.join(", ")}) configured in Studio.`, "success");

    if (advanceToReview) {
      onContinueToReview();
    }
  };

  const handleRemoveModalCategory = () => {
    if (!activeModalConfig) return;
    const idsToRemove = activeModalConfig.presets.map((p) => p.deliverableId).filter((id) => Boolean(selected[id]));
    if (idsToRemove.length) {
      onSetDeliverableFormats(idsToRemove[0], null, idsToRemove.slice(1));
    }
    setActiveModalCategory(null);
  };

  const activeLanguageLabel = useMemo(() => {
    if (selectedIds.length > 0 && selectedIds.every((id) => STUDIO_PRESETS.summary.presets.some((p) => p.deliverableId === id))) {
      return summaryLanguageOptions.find((item) => item.code === summaryLanguage)?.label ?? summaryLanguage.toUpperCase();
    }
    return options.languages.find((item) => item.code === language)?.label ?? language.toUpperCase();
  }, [language, options.languages, selectedIds, summaryLanguage, summaryLanguageOptions]);

  return (
    <div className="grid gap-5 lg:grid-cols-[minmax(0,1.55fr)_minmax(0,1fr)]">
      {/* Left: NotebookLM-style Studio Grid */}
      <section className="panel">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <div className="flex items-center gap-2">
              <h2 className="panel-title">Studio</h2>
              <span className="rounded-full border border-[#e4e4e7] bg-[#fafafa] px-2.5 py-0.5 text-[11px] font-medium text-[#0a0a0a]">
                3 active outputs
              </span>
            </div>
            <p className="mt-1 text-[12.5px] text-secondary">
              Click <strong className="font-semibold text-[#0a0a0a]">Summary</strong>,{" "}
              <strong className="font-semibold text-[#0a0a0a]">Infographic</strong> or{" "}
              <strong className="font-semibold text-[#0a0a0a]">Reports</strong> to customise format, audience and focus before running.
            </p>
          </div>
          <span className="chip border border-[#e4e4e7] bg-[#f4f4f5] text-[#0a0a0a]">
            {selectedIds.length} selected
          </span>
        </div>

        {/* Language & Readiness strip (inspired by NotebookLM top Studio notice) */}
        <div className="mt-4 flex flex-wrap items-center justify-between gap-2 rounded-xl border border-[#e4e4e7] bg-[#fafafa] px-3.5 py-2.5 text-[12px]">
          <div className="flex items-center gap-2 text-secondary">
            <span className="inline-block h-2 w-2 rounded-full bg-[#fb0000]" />
            <span>
              Generating in <strong className="font-semibold text-[#0a0a0a]">{activeLanguageLabel}</strong> ·{" "}
              <span className="capitalize">{detailLevel}</span> detail · {AUDIENCE_LABELS[audience] ?? audience}
            </span>
          </div>
          <button
            type="button"
            onClick={() => setShowStyleEditor((v) => !v)}
            className="text-[11.5px] font-medium text-[#fb0000] hover:underline"
          >
            {showStyleEditor ? "Hide defaults" : "Edit defaults"}
          </button>
        </div>

        {/* Studio 2-column Grid */}
        <div className="mt-4 grid gap-2.5 sm:grid-cols-2">
          {STUDIO_TILES.map((tile) => {
            const cat = tile.category;
            const selectedPreset = cat
              ? STUDIO_PRESETS[cat].presets.find((preset) => Boolean(selected[preset.deliverableId]))
              : undefined;
            const isSelected = Boolean(selectedPreset);
            const selectedFormats = selectedPreset ? selected[selectedPreset.deliverableId] ?? [] : [];

            if (!tile.available || !cat) {
              return (
                <div
                  key={tile.key}
                  aria-disabled="true"
                  className={`flex items-center justify-between gap-3 rounded-2xl border px-3.5 py-3 opacity-60 ${tile.accentClass}`}
                >
                  <div className="flex min-w-0 items-center gap-3">
                    <span className={`flex h-9 w-9 shrink-0 items-center justify-center rounded-xl ${tile.iconBgClass}`}>
                      {tile.renderIcon()}
                    </span>
                    <div className="min-w-0">
                      <p className="truncate text-[13px] font-medium text-primary">{tile.label}</p>
                      <p className="truncate text-[11px] text-tertiary">{tile.subtitle}</p>
                    </div>
                  </div>
                  <span className="shrink-0 rounded-full border border-[#e4e4e7] bg-white px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wide text-tertiary">
                    {tile.badge ?? "Soon"}
                  </span>
                </div>
              );
            }

            return (
              <button
                key={tile.key}
                type="button"
                data-testid={`studio-tile-${tile.key}`}
                onClick={() => openCategoryModal(cat)}
                className={`group flex items-center justify-between gap-3 rounded-2xl border px-3.5 py-3 text-left transition-all ${
                  isSelected
                    ? "border-[#0a0a0a] bg-[#fff8f8] shadow-[0_1px_0_rgba(10,10,10,0.06)]"
                    : `${tile.accentClass} hover:shadow-sm`
                }`}
              >
                <div className="flex min-w-0 items-center gap-3">
                  <span className={`flex h-9 w-9 shrink-0 items-center justify-center rounded-xl ${tile.iconBgClass}`}>
                    {tile.renderIcon()}
                  </span>
                  <div className="min-w-0">
                    <div className="flex items-center gap-1.5">
                      <p className="truncate text-[13.5px] font-semibold text-[#0a0a0a]">{tile.label}</p>
                      {isSelected ? (
                        <span className="inline-flex h-4 w-4 shrink-0 items-center justify-center rounded-full bg-[#fb0000] text-white">
                          <CheckIcon size={10} strokeWidth={3} />
                        </span>
                      ) : null}
                    </div>
                    <p className="truncate text-[11.5px] text-secondary">
                      {isSelected && selectedPreset
                        ? `${selectedPreset.title} · ${selectedFormats.join(", ").toUpperCase()}`
                        : tile.subtitle}
                    </p>
                  </div>
                </div>
                <span
                  className={`flex h-7 w-7 shrink-0 items-center justify-center rounded-full border transition-colors ${
                    isSelected
                      ? "border-[#0a0a0a] bg-[#0a0a0a] text-white"
                      : "border-[#e4e4e7] bg-[#fafafa] text-secondary group-hover:border-[#0a0a0a] group-hover:text-[#0a0a0a]"
                  }`}
                  aria-hidden="true"
                >
                  <PencilIcon size={12} />
                </span>
              </button>
            );
          })}
        </div>

        {/* Optional expandable full catalog drawer so none of the 160 deliverables are removed */}
        <div className="mt-5 border-t border-subtle pt-4">
          <button
            type="button"
            onClick={() => setShowCatalogDrawer((value) => !value)}
            className="flex w-full items-center justify-between rounded-xl border border-subtle bg-[#fafafa] px-3.5 py-2.5 text-left text-[12.5px] font-medium text-primary hover:bg-[#f4f4f5]"
          >
            <span className="flex items-center gap-2">
              <ListChecksIcon size={15} className="text-secondary" />
              <span>
                {showCatalogDrawer
                  ? "Hide all deliverable definitions"
                  : `Browse all ${deliverables.length} deliverable definitions`}
              </span>
            </span>
            <span className="text-[11px] text-tertiary">{showCatalogDrawer ? "Close" : "Expand"}</span>
          </button>

          {showCatalogDrawer ? (
            <div className="mt-3">
              <div className="flex flex-col gap-2 sm:flex-row">
                <input
                  className="field mt-0 flex-1"
                  placeholder="Search deliverables by name or purpose…"
                  value={search}
                  onChange={(event) => setSearch(event.target.value)}
                  aria-label="Search deliverables"
                />
                <select
                  className="field mt-0 sm:w-[210px]"
                  value={family}
                  onChange={(event) => setFamily(event.target.value)}
                >
                  <option value="">All families</option>
                  {Array.from(
                    new Map(deliverables.map((item) => [item.family, item.family_label || item.family])).entries(),
                  ).map(([id, label]) => (
                    <option key={id} value={id}>
                      {label}
                    </option>
                  ))}
                </select>
              </div>
              <div className="mt-3 max-h-[300px] overflow-y-auto pr-1">
                {filteredCatalog.length === 0 ? (
                  <EmptyState title="No deliverables match" description="Try another search term or family." />
                ) : (
                  <ul className="grid gap-2 sm:grid-cols-2">
                    {filteredCatalog.slice(0, 60).map((entry) => {
                      const active = Boolean(selected[entry.id]);
                      return (
                        <li key={entry.id}>
                          <button
                            type="button"
                            onClick={() => onToggleDeliverable(entry)}
                            className={`w-full rounded-xl border p-3 text-left transition-colors ${
                              active
                                ? "border-[#0a0a0a] bg-[#fff5f5]"
                                : "border-subtle bg-white hover:border-[#d4d4d8] hover:bg-[#fafafa]"
                            }`}
                          >
                            <span className="flex items-start justify-between gap-2">
                              <span className="text-[12.5px] font-semibold text-primary">{entry.name}</span>
                              {active ? <CheckIcon size={14} className="shrink-0 text-[#fb0000]" /> : null}
                            </span>
                            <span className="mt-0.5 block text-[11px] text-tertiary">
                              {entry.family_label} · {entry.supported_formats.slice(0, 4).join(", ")}
                            </span>
                            <span className="mt-1 block line-clamp-2 text-[11.5px] leading-snug text-secondary">
                              {entry.purpose}
                            </span>
                          </button>
                        </li>
                      );
                    })}
                  </ul>
                )}
              </div>
            </div>
          ) : null}
        </div>
      </section>

      {/* Right column: Selected Studio Outputs + Global Style */}
      <aside className="flex flex-col gap-4">
        <section className="panel">
          <div className="flex items-center justify-between gap-2">
            <h2 className="panel-title">Studio queue</h2>
            <span className="text-[11.5px] text-tertiary">
              {sourceCount} {sourceCount === 1 ? "source" : "sources"} ready
            </span>
          </div>

          {selectedEntries.length === 0 ? (
            <div className="mt-3 rounded-xl border border-dashed border-[#d4d4d8] bg-[#fafafa] p-4 text-center">
              <p className="text-[12.5px] font-medium text-primary">No output selected yet</p>
              <p className="mt-1 text-[11.5px] text-secondary">
                Choose Summary, Infographic or Reports from the Studio grid on the left to configure your output.
              </p>
            </div>
          ) : (
            <ul className="mt-3 space-y-2.5">
              {selectedEntries.map((entry) => {
                const cat = findCategoryForDeliverable(entry.id);
                return (
                  <li key={entry.id} className="rounded-xl border border-[#e4e4e7] bg-[#fafafa] p-3">
                    <div className="flex items-start justify-between gap-2">
                      <div>
                        <p className="text-[13px] font-semibold text-primary">{entry.name}</p>
                        <p className="text-[11px] text-tertiary">{entry.family_label}</p>
                        {cat === "summary" && summaryLayout && summaryLayout !== "auto" ? (
                          <span className="mt-1 mr-1 inline-flex items-center gap-1 rounded-full bg-[#fff1f2] px-2 py-0.5 text-[10.5px] font-medium text-[#be123c]">
                            Style: {SUMMARY_LAYOUT_OPTIONS.find((item) => item.id === summaryLayout)?.label ?? summaryLayout}
                          </span>
                        ) : null}
                        {cat === "summary" && summaryLanguage && summaryLanguage !== "en" ? (
                          <span className="mt-1 mr-1 inline-flex items-center gap-1 rounded-full bg-[#0a0a0a] px-2 py-0.5 text-[10.5px] font-medium text-white">
                            {summaryLanguageOptions.find((item) => item.code === summaryLanguage)?.label ?? summaryLanguage.toUpperCase()}
                          </span>
                        ) : null}
                        {cat === "email" ? (
                          <span className="mt-1 mr-1 inline-flex items-center gap-1 rounded-full bg-[#fff7ed] px-2 py-0.5 text-[10.5px] font-medium text-[#c2410c]">
                            Plain-Paper Letter · English
                          </span>
                        ) : null}
                        {cat === "post" ? (
                          <span className="mt-1 mr-1 inline-flex items-center gap-1 rounded-full bg-[#fdf2f8] px-2 py-0.5 text-[10.5px] font-medium text-[#be185d]">
                            Insta · Pill Guide · English
                          </span>
                        ) : null}
                        {cat === "infographic" && infographicLayout && infographicLayout !== "auto" ? (
                          <span className="mt-1 inline-flex items-center gap-1 rounded-full bg-[#fff1f2] px-2 py-0.5 text-[10.5px] font-medium text-[#be123c]">
                            Style: {INFOGRAPHIC_LAYOUT_OPTIONS.find((item) => item.id === infographicLayout)?.label ?? infographicLayout}
                          </span>
                        ) : null}
                      </div>
                      <div className="flex items-center gap-2">
                        {cat ? (
                          <button
                            type="button"
                            onClick={() => openCategoryModal(cat)}
                            className="inline-flex items-center gap-1 rounded-full border border-[#e4e4e7] bg-white px-2 py-0.5 text-[11px] font-medium text-[#0a0a0a] hover:border-[#0a0a0a]"
                          >
                            <SlidersHorizontalIcon size={10} />
                            Edit
                          </button>
                        ) : null}
                        <button
                          type="button"
                          className="text-[11px] text-tertiary hover:text-[var(--danger)]"
                          onClick={() => onToggleDeliverable(entry)}
                          aria-label={`Remove ${entry.name}`}
                        >
                          Remove
                        </button>
                      </div>
                    </div>
                    <div className="mt-2 flex flex-wrap gap-1.5">
                      {entry.supported_formats.map((format) => {
                        const on = (selected[entry.id] ?? []).includes(format);
                        return (
                          <button
                            key={format}
                            type="button"
                            onClick={() => onToggleFormat(entry.id, format)}
                            className={`rounded-full border px-2.5 py-0.5 text-[11px] font-medium transition-colors ${
                              on
                                ? "border-[#0a0a0a] bg-[#0a0a0a] text-white"
                                : "border-subtle bg-white text-secondary hover:bg-[#f4f4f5]"
                            }`}
                          >
                            {format}
                          </button>
                        );
                      })}
                    </div>
                  </li>
                );
              })}
            </ul>
          )}
        </section>

        <section className="panel">
          <div className="flex items-center justify-between gap-2">
            <h2 className="panel-title">Audience and style</h2>
            <button
              type="button"
              className="text-[11.5px] font-medium text-[#fb0000] hover:underline"
              onClick={() => setShowStyleEditor((value) => !value)}
            >
              {showStyleEditor ? "Done" : "Customise"}
            </button>
          </div>

          <dl className="mt-3 grid grid-cols-2 gap-2.5 text-[12px]">
            <div className="rounded-lg border border-subtle bg-[#fafafa] px-3 py-2">
              <dt className="text-[10.5px] uppercase tracking-wide text-tertiary">Language</dt>
              <dd className="mt-0.5 font-medium text-primary">{activeLanguageLabel}</dd>
            </div>
            <div className="rounded-lg border border-subtle bg-[#fafafa] px-3 py-2">
              <dt className="text-[10.5px] uppercase tracking-wide text-tertiary">Detail level</dt>
              <dd className="mt-0.5 font-medium capitalize text-primary">{detailLevel}</dd>
            </div>
            <div className="rounded-lg border border-subtle bg-[#fafafa] px-3 py-2">
              <dt className="text-[10.5px] uppercase tracking-wide text-tertiary">Audience</dt>
              <dd className="mt-0.5 truncate font-medium text-primary">{AUDIENCE_LABELS[audience] ?? audience}</dd>
            </div>
            <div className="rounded-lg border border-subtle bg-[#fafafa] px-3 py-2">
              <dt className="text-[10.5px] uppercase tracking-wide text-tertiary">Tone</dt>
              <dd className="mt-0.5 font-medium capitalize text-primary">{tone}</dd>
            </div>
            {styleGuides.length > 0 ? (
              <div className="col-span-2 rounded-lg border border-subtle bg-[#fafafa] px-3 py-2">
                <dt className="text-[10.5px] uppercase tracking-wide text-tertiary">Organization style guide</dt>
                <dd className="mt-0.5 truncate font-medium text-primary">
                  {styleGuides.find((g) => g.id === styleGuideId)?.name ??
                    styleGuides.find((g) => g.is_default)?.name ??
                    styleGuides[0]?.name ??
                    "Default"}
                </dd>
              </div>
            ) : null}
          </dl>

          {instructions ? (
            <div className="mt-2.5 rounded-lg border border-subtle bg-[#fafafa] px-3 py-2 text-[11.5px] text-secondary">
              <span className="font-semibold text-primary">Focus: </span>
              {instructions}
            </div>
          ) : null}

          {showStyleEditor ? (
            <div className="mt-3 grid gap-3 border-t border-subtle pt-3 sm:grid-cols-2">
              <div>
                <label className="label" htmlFor="create-audience">
                  Audience
                </label>
                <select
                  id="create-audience"
                  className="field"
                  value={audience}
                  onChange={(event) => onUpdateField("audience", event.target.value)}
                >
                  {options.audiences.map((value) => (
                    <option key={value} value={value}>
                      {AUDIENCE_LABELS[value] ?? value}
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label className="label" htmlFor="create-tone">
                  Tone
                </label>
                <select
                  id="create-tone"
                  className="field"
                  value={tone}
                  onChange={(event) => onUpdateField("tone", event.target.value)}
                >
                  {options.tones.map((value) => (
                    <option key={value} value={value}>
                      {value}
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label className="label" htmlFor="create-language">
                  Language
                </label>
                <select
                  id="create-language"
                  className="field"
                  value={language}
                  onChange={(event) => onUpdateField("language", event.target.value)}
                >
                  {options.languages.map((item) => (
                    <option key={item.code} value={item.code}>
                      {item.label}
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label className="label" htmlFor="create-detail">
                  Detail level
                </label>
                <select
                  id="create-detail"
                  className="field"
                  value={detailLevel}
                  onChange={(event) => onUpdateField("detailLevel", event.target.value)}
                >
                  {options.detail_levels.map((value) => (
                    <option key={value} value={value}>
                      {value}
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label className="label" htmlFor="create-style">
                  Style
                </label>
                <select
                  id="create-style"
                  className="field"
                  value={style}
                  onChange={(event) => onUpdateField("style", event.target.value)}
                >
                  {options.styles.map((value) => (
                    <option key={value} value={value}>
                      {value}
                    </option>
                  ))}
                </select>
              </div>
              {styleGuides.length > 0 ? (
                <div className="sm:col-span-2">
                  <label className="label" htmlFor="create-style-guide">
                    Organization style guide
                  </label>
                  <select
                    id="create-style-guide"
                    className="field"
                    value={styleGuideId}
                    onChange={(event) => {
                      const nextId = event.target.value;
                      onChangeStyleGuideId?.(nextId);
                      const picked = styleGuides.find((g) => g.id === nextId);
                      if (picked?.tone) onUpdateField("tone", picked.tone);
                      if (picked?.detail_level) onUpdateField("detailLevel", picked.detail_level);
                      if (picked?.summary_layout) onChangeSummaryLayout?.(picked.summary_layout);
                    }}
                  >
                    {styleGuides.map((guide) => (
                      <option key={guide.id} value={guide.id}>
                        {guide.name}
                        {guide.is_default ? " (default)" : ""}
                      </option>
                    ))}
                  </select>
                </div>
              ) : null}
              <div>
                <label className="label" htmlFor="create-exclusions">
                  Exclude
                </label>
                <input
                  id="create-exclusions"
                  className="field"
                  value={exclusions}
                  onChange={(event) => onUpdateField("exclusions", event.target.value)}
                  maxLength={1000}
                  placeholder="Topics to leave out"
                />
              </div>
              <div className="sm:col-span-2">
                <label className="label" htmlFor="create-instructions">
                  Extra instructions
                </label>
                <textarea
                  id="create-instructions"
                  className="field min-h-[64px]"
                  value={instructions}
                  onChange={(event) => onUpdateField("instructions", event.target.value)}
                  maxLength={4000}
                  placeholder="Add specific requirements or emphasis."
                />
              </div>
            </div>
          ) : null}
        </section>
      </aside>

      {/* Customise Modal (NotebookLM style in-depth options popup) */}
      <AnimatePresence>
        {activeModalCategory && activeModalConfig ? (
          <motion.div
            key="studio-modal-backdrop"
            initial={prefersReducedMotion ? undefined : { opacity: 0 }}
            animate={prefersReducedMotion ? undefined : { opacity: 1 }}
            exit={prefersReducedMotion ? undefined : { opacity: 0 }}
            transition={{ duration: prefersReducedMotion ? 0 : 0.16 }}
            className="fixed inset-0 z-[70] flex items-center justify-center bg-black/50 p-4 backdrop-blur-[2px]"
            onClick={(event) => {
              if (event.target === event.currentTarget) setActiveModalCategory(null);
            }}
          >
            <motion.div
              key="studio-modal-dialog"
              role="dialog"
              aria-modal="true"
              aria-labelledby="studio-customise-title"
              initial={prefersReducedMotion ? undefined : { opacity: 0, scale: 0.97, y: 8 }}
              animate={prefersReducedMotion ? undefined : { opacity: 1, scale: 1, y: 0 }}
              exit={prefersReducedMotion ? undefined : { opacity: 0, scale: 0.97, y: 8 }}
              transition={{ duration: prefersReducedMotion ? 0 : 0.18, ease: [0.22, 1, 0.36, 1] }}
              className="w-full max-w-[660px] overflow-hidden rounded-3xl border border-[#e4e4e7] bg-white shadow-[0_24px_64px_rgba(10,10,10,0.22)]"
            >
              {/* Modal Header */}
              <div className="flex items-center justify-between border-b border-[#e4e4e7] px-6 py-3.5">
                <div className="flex items-center gap-2.5">
                  <span className="flex h-8 w-8 items-center justify-center rounded-xl bg-[#fff1f2] text-[#fb0000]">
                    {STUDIO_TILES.find((t) => t.category === activeModalCategory)?.renderIcon()}
                  </span>
                  <h3 id="studio-customise-title" className="text-[17px] font-semibold text-[#0a0a0a]">
                    {activeModalConfig.modalTitle}
                  </h3>
                </div>
                <button
                  type="button"
                  onClick={() => setActiveModalCategory(null)}
                  className="flex h-8 w-8 items-center justify-center rounded-full text-secondary hover:bg-[#f4f4f5] hover:text-[#0a0a0a]"
                  aria-label="Close modal"
                >
                  <XIcon size={17} />
                </button>
              </div>

              {/* Modal Body */}
              <div className="max-h-[78vh] space-y-4 overflow-y-auto px-6 py-4">
                {/* Format cards row (presets / social platforms) */}
                <div>
                  <p className="text-[12.5px] font-medium text-secondary">
                    {activeModalCategory === "post" ? "Platform" : "Format"}
                  </p>
                  <div className="mt-2 grid gap-2.5 sm:grid-cols-3">
                    {activeModalConfig.presets.map((preset) => {
                      const isDisabled = Boolean(preset.disabled);
                      const active = !isDisabled && modalPresetId === preset.deliverableId;
                      return (
                        <button
                          key={preset.deliverableId}
                          type="button"
                          disabled={isDisabled}
                          onClick={() => handleSelectModalPreset(preset)}
                          className={`flex flex-col rounded-2xl border p-3.5 text-left transition-all ${
                            isDisabled
                              ? "cursor-not-allowed border-[#e4e4e7] bg-[#f4f4f5]/75 opacity-65"
                              : active
                                ? "border-[#fb0000] bg-[#fff5f5] ring-1 ring-[#fb0000]"
                                : "border-[#e4e4e7] bg-[#fafafa] hover:border-[#0a0a0a]/40 hover:bg-white"
                          }`}
                        >
                          <span className="flex w-full items-center justify-between gap-2">
                            <span className="flex items-center gap-1.5">
                              <span className="text-[13.5px] font-semibold text-[#0a0a0a]">{preset.title}</span>
                              {preset.badge === "Soon" ? (
                                <span className="rounded-full bg-[#e4e4e7] px-1.5 py-0.5 text-[9.5px] font-semibold uppercase tracking-wide text-[#52525b]">
                                  Soon
                                </span>
                              ) : preset.badge === "Working" ? (
                                <span className="rounded-full bg-[#dcfce7] px-1.5 py-0.5 text-[9.5px] font-semibold uppercase tracking-wide text-[#15803d]">
                                  Working
                                </span>
                              ) : null}
                            </span>
                            <span
                              className={`flex h-4 w-4 shrink-0 items-center justify-center rounded-full border ${
                                active ? "border-[#fb0000] bg-[#fb0000] text-white" : "border-[#d4d4d8] bg-white"
                              }`}
                            >
                              {active ? <CheckIcon size={10} strokeWidth={3} /> : null}
                            </span>
                          </span>
                          <span className="mt-1.5 text-[11.5px] leading-snug text-secondary">{preset.description}</span>
                        </button>
                      );
                    })}
                  </div>
                  {activeModalCategory === "email" ? (
                    <div className="mt-2.5 flex items-center justify-between rounded-xl border border-[#fed7aa] bg-[#fff7ed] px-3.5 py-2 text-[11.5px] text-[#9a3412]">
                      <span>
                        <strong>Template:</strong> Plain-Paper Business Letter (orange-bordered formal format)
                      </span>
                      <span className="rounded-full bg-white px-2 py-0.5 text-[10px] font-semibold text-[#c2410c]">
                        English only
                      </span>
                    </div>
                  ) : null}
                  {activeModalCategory === "post" ? (
                    <div className="mt-2.5 flex items-center justify-between rounded-xl border border-[#fbcfe8] bg-[#fdf2f8] px-3.5 py-2 text-[11.5px] text-[#9d174d]">
                      <span>
                        <strong>Template:</strong> Instagram Pill-Guide Infographic (dashed curved flow)
                      </span>
                      <span className="rounded-full bg-white px-2 py-0.5 text-[10px] font-semibold text-[#be185d]">
                        English only
                      </span>
                    </div>
                  ) : null}
                  {modalFormats.some((fmt) => ["png", "jpg", "jpeg"].includes(fmt)) ? (
                    <p className="mt-2 rounded-lg border border-[#fde68a] bg-[#fffbeb] px-3 py-1.5 text-[11.5px] text-[#92400e]">
                      PNG raster images show an inspection alert in Review (no image OCR) that you can confirm to approve, export, or download.
                    </p>
                  ) : null}
                </div>

                {/* Summary template design picker */}
                {activeModalCategory === "summary" ? (
                  <div>
                    <p className="text-[12.5px] font-medium text-secondary">Summary template design</p>
                    <div className="mt-2 grid gap-2 sm:grid-cols-3">
                      {SUMMARY_LAYOUT_OPTIONS.map((styleOpt) => {
                        const selectedLayout = modalSummaryLayout === styleOpt.id;
                        return (
                          <button
                            key={styleOpt.id}
                            type="button"
                            onClick={() => setModalSummaryLayout(styleOpt.id)}
                            className={`flex items-start gap-2 rounded-xl border px-3 py-2 text-left transition-colors ${
                              selectedLayout
                                ? "border-[#fb0000] bg-[#fff5f5] ring-1 ring-[#fb0000]"
                                : "border-[#e4e4e7] bg-[#fafafa] hover:border-[#0a0a0a]/40 hover:bg-white"
                            }`}
                          >
                            <span
                              className="mt-1 h-2.5 w-2.5 shrink-0 rounded-full"
                              style={{ backgroundColor: styleOpt.swatch }}
                            />
                            <span className="min-w-0">
                              <span className="block text-[12px] font-semibold text-[#0a0a0a]">
                                {styleOpt.label}
                              </span>
                              <span className="block text-[10.5px] leading-tight text-secondary">
                                {styleOpt.caption}
                              </span>
                            </span>
                          </button>
                        );
                      })}
                    </div>
                  </div>
                ) : null}

                {/* Infographic visual graph style picker */}
                {activeModalCategory === "infographic" ? (
                  <div>
                    <p className="text-[12.5px] font-medium text-secondary">Visual graph style</p>
                    <div className="mt-2 grid gap-2 sm:grid-cols-3">
                      {INFOGRAPHIC_LAYOUT_OPTIONS.map((styleOpt) => {
                        const selectedLayout = modalLayout === styleOpt.id;
                        return (
                          <button
                            key={styleOpt.id}
                            type="button"
                            onClick={() => setModalLayout(styleOpt.id)}
                            className={`flex items-start gap-2 rounded-xl border px-3 py-2 text-left transition-colors ${
                              selectedLayout
                                ? "border-[#fb0000] bg-[#fff5f5] ring-1 ring-[#fb0000]"
                                : "border-[#e4e4e7] bg-[#fafafa] hover:border-[#0a0a0a]/40 hover:bg-white"
                            }`}
                          >
                            <span
                              className="mt-1 h-2.5 w-2.5 shrink-0 rounded-full"
                              style={{ backgroundColor: styleOpt.swatch }}
                            />
                            <span className="min-w-0">
                              <span className="block text-[12px] font-semibold text-[#0a0a0a]">
                                {styleOpt.label}
                              </span>
                              <span className="block text-[10.5px] leading-tight text-secondary">
                                {styleOpt.caption}
                              </span>
                            </span>
                          </button>
                        );
                      })}
                    </div>
                  </div>
                ) : null}

                {/* Output File Formats */}
                <div>
                  <p className="text-[12.5px] font-medium text-secondary">Output file format</p>
                  <div className="mt-2 flex flex-wrap gap-2">
                    {availableFormatsForModal.map((fmt) => {
                      const on = modalFormats.includes(fmt);
                      return (
                        <button
                          key={fmt}
                          type="button"
                          onClick={() => handleToggleModalFormat(fmt)}
                          className={`rounded-full border px-3.5 py-1 text-[12px] font-medium transition-colors ${
                            on
                              ? "border-[#0a0a0a] bg-[#0a0a0a] text-white"
                              : "border-[#e4e4e7] bg-[#fafafa] text-secondary hover:border-[#0a0a0a]/40"
                          }`}
                        >
                          .{fmt}
                        </button>
                      );
                    })}
                  </div>
                  {modalFormats.some((fmt) => ["png", "jpg", "jpeg"].includes(fmt)) ? (
                    <p className="mt-2 rounded-lg border border-[#fde68a] bg-[#fffbeb] px-3 py-1.5 text-[11.5px] text-[#92400e]">
                      PNG raster images show an inspection alert in Review (no image OCR) that you can confirm to approve, export, or download.
                    </p>
                  ) : null}
                </div>

                {/* Choose Language, Length, Audience */}
                <div className="grid gap-3 sm:grid-cols-3">
                  <div>
                    <label className="block text-[12px] font-medium text-secondary" htmlFor="modal-language">
                      Choose language
                    </label>
                    <select
                      id="modal-language"
                      className="field mt-1.5"
                      value={modalLanguage}
                      disabled={activeModalCategory === "email" || activeModalCategory === "post"}
                      onChange={(event) => setModalLanguage(event.target.value)}
                    >
                      {(activeModalCategory === "summary"
                        ? summaryLanguageOptions
                        : activeModalCategory === "email" || activeModalCategory === "post"
                          ? [{ code: "en", label: "English" }]
                          : options.languages
                      ).map((item) => (
                        <option key={item.code} value={item.code}>
                          {item.label}
                        </option>
                      ))}
                    </select>
                    {activeModalCategory === "summary" ? (
                      <p className="mt-1 text-[10.5px] text-tertiary">
                        Hindi &amp; Telugu output is supported for Summary deliverables only.
                      </p>
                    ) : activeModalCategory === "email" || activeModalCategory === "post" ? (
                      <p className="mt-1 text-[10.5px] text-tertiary">
                        {activeModalCategory === "email"
                          ? "Email output is generated in English only."
                          : "Instagram Post output is generated in English only. Facebook & X coming soon."}
                      </p>
                    ) : null}
                  </div>
                  <div>
                    <label className="block text-[12px] font-medium text-secondary" htmlFor="modal-detail">
                      Length
                    </label>
                    <select
                      id="modal-detail"
                      className="field mt-1.5 capitalize"
                      value={modalDetail}
                      onChange={(event) => setModalDetail(event.target.value)}
                    >
                      {options.detail_levels.map((item) => (
                        <option key={item} value={item}>
                          {item}
                        </option>
                      ))}
                    </select>
                  </div>
                  <div>
                    <label className="block text-[12px] font-medium text-secondary" htmlFor="modal-audience">
                      Audience
                    </label>
                    <select
                      id="modal-audience"
                      className="field mt-1.5"
                      value={modalAudience}
                      onChange={(event) => setModalAudience(event.target.value)}
                    >
                      {options.audiences.map((item) => (
                        <option key={item} value={item}>
                          {AUDIENCE_LABELS[item] ?? item}
                        </option>
                      ))}
                    </select>
                  </div>
                </div>

                {/* Tone selector */}
                <div>
                  <label className="block text-[12px] font-medium text-secondary" htmlFor="modal-tone">
                    Tone
                  </label>
                  <select
                    id="modal-tone"
                    className="field mt-1.5 capitalize sm:max-w-[220px]"
                    value={modalTone}
                    onChange={(event) => setModalTone(event.target.value)}
                  >
                    {options.tones.map((item) => (
                      <option key={item} value={item}>
                        {item}
                      </option>
                    ))}
                  </select>
                </div>

                {/* Focus prompt + quick chips */}
                <div>
                  <label className="block text-[12.5px] font-medium text-secondary" htmlFor="modal-focus-prompt">
                    {activeModalConfig.focusLabel}
                  </label>
                  <textarea
                    id="modal-focus-prompt"
                    className="field mt-1.5 min-h-[72px] resize-y"
                    value={modalFocus}
                    onChange={(event) => setModalFocus(event.target.value)}
                    placeholder={activeModalConfig.focusPlaceholder}
                    maxLength={4000}
                  />
                  <div className="mt-2.5 flex flex-wrap gap-2">
                    {activeModalConfig.quickChips.map((chip) => {
                      const used = modalFocus.includes(chip.addition);
                      return (
                        <button
                          key={chip.label}
                          type="button"
                          onClick={() => handleQuickChip(chip.addition)}
                          className={`rounded-full border px-3 py-1 text-[11.5px] font-medium transition-colors ${
                            used
                              ? "border-[#fb0000] bg-[#fff5f5] text-[#fb0000]"
                              : "border-[#e4e4e7] bg-[#fafafa] text-[#0a0a0a] hover:border-[#0a0a0a]"
                          }`}
                        >
                          {chip.label}
                        </button>
                      );
                    })}
                  </div>
                  {modalFormats.some((fmt) => ["png", "jpg", "jpeg"].includes(fmt)) ? (
                    <p className="mt-2 rounded-lg border border-[#fde68a] bg-[#fffbeb] px-3 py-1.5 text-[11.5px] text-[#92400e]">
                      PNG raster images show an inspection alert in Review (no image OCR) that you can confirm to approve, export, or download.
                    </p>
                  ) : null}
                </div>
              </div>

              {/* Modal Footer */}
              <div className="flex flex-wrap items-center justify-between gap-3 border-t border-[#e4e4e7] bg-[#fafafa] px-6 py-3.5">
                <div className="flex items-center gap-3 text-[12px] text-secondary">
                  <span>
                    <strong className="font-semibold text-[#0a0a0a]">{sourceCount}</strong>{" "}
                    {sourceCount === 1 ? "source" : "sources"} included
                  </span>
                  {activeModalConfig.presets.some((p) => Boolean(selected[p.deliverableId])) ? (
                    <button
                      type="button"
                      onClick={handleRemoveModalCategory}
                      className="inline-flex items-center gap-1 text-[11.5px] font-medium text-[#d35c67] hover:underline"
                    >
                      <Trash2Icon size={12} />
                      Remove
                    </button>
                  ) : null}
                </div>
                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    onClick={() => commitModalSelection(false)}
                    className="btn-secondary"
                  >
                    Save option
                  </button>
                  <button
                    type="button"
                    onClick={() => commitModalSelection(true)}
                    className="btn-primary"
                  >
                    Save &amp; continue
                  </button>
                </div>
              </div>
            </motion.div>
          </motion.div>
        ) : null}
      </AnimatePresence>
    </div>
  );
}

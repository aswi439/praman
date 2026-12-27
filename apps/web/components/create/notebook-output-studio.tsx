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

export type StudioCategoryKey = "summary" | "infographic" | "reports" | "email" | "post" | "audio" | "video" | "mind_map" | "flashcards";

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
  audio: {
    modalTitle: "Customise Audio",
    focusLabel: "What should the spoken audio focus on?",
    focusPlaceholder: "Highlight the key findings and the decisions that matter.",
    quickChips: [
      { label: "+ Key Takeaways", addition: "Focus on the main takeaways and findings." },
      { label: "+ Calm Pace", addition: "Use short, clear sentences that are easy to follow by ear." },
      { label: "+ Next Steps", addition: "End with the recommended next steps." },
    ],
    presets: [
      {
        deliverableId: "aud.tts_narration",
        title: "Audio narration",
        description: "Spoken audio (WAV or MP3) with a calm female or male voice.",
        defaultFormats: ["wav", "mp3"],
        badge: "Working",
      },
      {
        deliverableId: "__soon_audio_deep_dive",
        title: "Deep dive",
        description: "Longer two-host conversation — coming soon.",
        defaultFormats: ["mp3"],
        badge: "Soon",
        disabled: true,
      },
      {
        deliverableId: "__soon_audio_brief",
        title: "Brief",
        description: "Very short spoken highlight — coming soon.",
        defaultFormats: ["mp3"],
        badge: "Soon",
        disabled: true,
      },
    ],
  },
  video: {
    modalTitle: "Customise Video",
    focusLabel: "What should the video focus on?",
    focusPlaceholder: "Highlight the key findings, visuals and decisions that matter.",
    quickChips: [
      { label: "+ Key Takeaways", addition: "Focus on the main takeaways and findings." },
      { label: "+ Visual Charts", addition: "Emphasise charts, metrics and comparisons." },
      { label: "+ Clear Story", addition: "Keep a calm, step-by-step narrative." },
    ],
    presets: [
      {
        deliverableId: "vid.explainer_video",
        title: "Explainer video",
        description: "Narrated explainer MP4 with animated slides (text, diagrams, charts).",
        defaultFormats: ["mp4"],
        badge: "Working",
      },
    ],
  },
  mind_map: {
    modalTitle: "Customise Mind Map",
    focusLabel: "What should the mind map focus on?",
    focusPlaceholder: "Pinpoint the key themes, causes, people, places or decisions you want mapped.",
    quickChips: [
      { label: "+ Key Themes", addition: "Focus on the main themes and key concepts." },
      { label: "+ Causes & Effects", addition: "Show causes, effects and how they connect." },
      { label: "+ People & Places", addition: "Include the key people, organisations and places." },
      { label: "+ Decisions", addition: "Highlight decisions, risks and next steps." },
    ],
    presets: [
      {
        deliverableId: "vis.mind_map",
        title: "Interactive Mind Map",
        description: "Dark click-to-expand concept tree with smooth branches, pan and zoom.",
        defaultFormats: ["html"],
        badge: "Working",
      },
    ],
  },
  flashcards: {
    modalTitle: "Customise Flashcards",
    focusLabel: "What should the flashcards focus on?",
    focusPlaceholder: "Pinpoint the concepts, facts or terms you want turned into study cards.",
    quickChips: [
      { label: "+ Key Terms", addition: "Focus on key terms and definitions." },
      { label: "+ Core Facts", addition: "Focus on core facts and numbers." },
      { label: "+ Causes & Effects", addition: "Show causes, effects and relationships." },
      { label: "+ Decisions", addition: "Highlight decisions, risks and next steps." },
    ],
    presets: [
      {
        deliverableId: "vis.flashcards",
        title: "Interactive Flashcards",
        description: "Colourful study cards with question, answer and progress tracking.",
        defaultFormats: ["html"],
        badge: "Working",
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
    category: "audio",
    available: true,
    badge: "Working",
    subtitle: "Story or summary · Female or male voice · EN / HI / TA",
    accentClass: "border-[#e4e4e7] bg-white hover:border-[#0a0a0a]",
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
    category: "video",
    available: true,
    badge: "Working",
    subtitle: "Narrated visual explainer · Style · Animation · EN / HI / TA",
    accentClass: "border-[#e4e4e7] bg-white hover:border-[#0a0a0a]",
    iconBgClass: "bg-[#ecfdf5] text-[#059669]",
    renderIcon: () => <VideoIcon size={17} />,
  },
  {
    key: "mind_map",
    label: "Mind Map",
    category: "mind_map",
    available: true,
    badge: "Working",
    subtitle: "Interactive concept tree · Smooth pan & zoom",
    accentClass: "border-[#e4e4e7] bg-white hover:border-[#0a0a0a]",
    iconBgClass: "bg-[#f3e8ff] text-[#7c3aed]",
    renderIcon: () => <NetworkIcon size={17} />,
  },
  {
    key: "flashcards",
    label: "Flashcards",
    category: "flashcards",
    available: true,
    badge: "Working",
    subtitle: "Interactive study cards · Colourful card art",
    accentClass: "border-[#e4e4e7] bg-white hover:border-[#0a0a0a]",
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

const MIND_MAP_DEPTH_OPTIONS: { id: string; label: string; caption: string }[] = [
  { id: "concise", label: "Quick", caption: "Main branches and key ideas" },
  { id: "standard", label: "Balanced", caption: "Branches with 3-5 details" },
  { id: "detailed", label: "Detailed", caption: "Richer branches and examples" },
  { id: "comprehensive", label: "Deep dive", caption: "Full tree with many subtopics" },
];

const LEGACY_VIDEO_STYLE_IDS = new Set(["editorial", "midnight", "paper"]);

const VIDEO_STYLE_FALLBACKS: { value: string; label: string }[] = [
  { value: "auto", label: "Auto-select" },
  { value: "classic", label: "Classic" },
  { value: "whiteboard", label: "Whiteboard" },
  { value: "kawaii", label: "Kawaii" },
  { value: "anime", label: "Anime" },
  { value: "watercolour", label: "Watercolour" },
  { value: "retro", label: "Retro print" },
  { value: "heritage", label: "Heritage" },
  { value: "papercraft", label: "Paper-craft" },
];

const VIDEO_FORMAT_FALLBACKS: { value: string; label: string; description: string }[] = [
  { value: "explainer", label: "Explainer", description: "A structured, comprehensive overview that connects the key ideas." },
  { value: "cinematic", label: "Cinematic", description: "A rich, immersive story with slow visuals and strong narration." },
  { value: "short", label: "Short", description: "A bite-sized, punchy highlight of the core points." },
];

const VIDEO_FOCUS_FALLBACKS: { value: string; label: string }[] = [
  { value: "auto", label: "Auto" },
  { value: "business", label: "Business Impact" },
  { value: "technical", label: "Technical Overview" },
  { value: "future", label: "Future Outlook" },
  { value: "custom", label: "Customised topic" },
];

const VIDEO_ANIMATION_DESCRIPTIONS: Record<string, string> = {
  calm: "Smooth fades and gentle slides",
  buildup: "Draws items one step at a time",
  kinetic: "Fast slides and bold energy",
  cinematic: "Slow push-ins and dramatic pacing",
  playful: "Bouncy, cute and lively motion",
};

function VideoStylePreview({ id }: { id: string }) {
  const cls = "h-full w-full";
  if (id === "auto") {
    return (
      <svg viewBox="0 0 120 68" className={cls} aria-hidden="true">
        <rect width="120" height="68" fill="#f4f4f5" />
        <circle cx="60" cy="34" r="17" fill="none" stroke="#1d4ed8" strokeWidth="3" />
        <path d="M60 17 A17 17 0 0 1 77 34" fill="none" stroke="#1d4ed8" strokeWidth="3" />
        <path d="M60 51 A17 17 0 0 1 43 34" fill="none" stroke="#1d4ed8" strokeWidth="3" />
        <polygon points="77,34 71,29 71,39" fill="#1d4ed8" />
        <polygon points="43,34 49,29 49,39" fill="#1d4ed8" />
        <circle cx="60" cy="34" r="4" fill="#1d4ed8" />
      </svg>
    );
  }
  if (id === "whiteboard") {
    return (
      <svg viewBox="0 0 120 68" className={cls} aria-hidden="true">
        <rect width="120" height="68" fill="#ffffff" />
        <path d="M18 54 L48 22 L70 46 L88 30 L104 54 Z" fill="#dbeafe" stroke="#1f2937" strokeWidth="2.5" strokeLinejoin="round" />
        <path d="M30 20 C40 12 54 16 62 12" fill="none" stroke="#2563eb" strokeWidth="3" strokeLinecap="round" />
        <path d="M40 34 L66 18" fill="none" stroke="#dc2626" strokeWidth="2.5" strokeLinecap="round" />
        <polygon points="66,18 58,19 63,24" fill="#dc2626" />
        <circle cx="96" cy="18" r="5" fill="#fbbf24" />
      </svg>
    );
  }
  if (id === "kawaii") {
    return (
      <svg viewBox="0 0 120 68" className={cls} aria-hidden="true">
        <rect width="120" height="68" fill="#ffe4ef" />
        <circle cx="92" cy="16" r="10" fill="#fde68a" />
        <ellipse cx="60" cy="42" rx="24" ry="19" fill="#f9a8d4" />
        <circle cx="52" cy="40" r="2.5" fill="#4a2545" />
        <circle cx="68" cy="40" r="2.5" fill="#4a2545" />
        <path d="M54 47 Q60 53 66 47" fill="none" stroke="#4a2545" strokeWidth="2.5" strokeLinecap="round" />
        <circle cx="45" cy="46" r="3.5" fill="#fb7185" opacity="0.6" />
        <circle cx="75" cy="46" r="3.5" fill="#fb7185" opacity="0.6" />
        <path d="M24 20 l3 6 6 1 -4 4 1 6 -6 -3 -6 3 1 -6 -4 -4 6 -1 z" fill="#fbbf24" />
        <path d="M92 48 c0 -4 6 -4 6 0 c0 -4 6 -4 6 0 c0 4 -6 8 -6 8 c0 0 -6 -4 -6 -8 z" fill="#38bdf8" />
      </svg>
    );
  }
  if (id === "anime") {
    return (
      <svg viewBox="0 0 120 68" className={cls} aria-hidden="true">
        <defs>
          <linearGradient id="anime-sky" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor="#2b2f77" />
            <stop offset="100%" stopColor="#ff7a9c" />
          </linearGradient>
        </defs>
        <rect width="120" height="68" fill="url(#anime-sky)" />
        <circle cx="86" cy="22" r="12" fill="#ffd166" />
        <path d="M0 58 L30 24 L52 48 L74 18 L100 50 L120 32 L120 68 L0 68 Z" fill="#141a3a" />
        <path d="M30 24 L38 33 L30 31 L24 36 Z" fill="#48d6ff" />
        <path d="M74 18 L82 28 L74 25 L68 30 Z" fill="#ff5d8f" />
        <circle cx="18" cy="14" r="1.6" fill="#fff" />
        <circle cx="46" cy="10" r="1.4" fill="#fff" />
        <circle cx="104" cy="14" r="1.6" fill="#fff" />
      </svg>
    );
  }
  if (id === "watercolour") {
    return (
      <svg viewBox="0 0 120 68" className={cls} aria-hidden="true">
        <rect width="120" height="68" fill="#f5f8f4" />
        <ellipse cx="34" cy="26" rx="30" ry="20" fill="#a9c7e2" opacity="0.65" />
        <ellipse cx="84" cy="20" rx="28" ry="18" fill="#f2c4be" opacity="0.6" />
        <path d="M0 52 Q30 34 60 50 T120 46 L120 68 L0 68 Z" fill="#9fc2a8" opacity="0.75" />
        <path d="M0 60 Q40 46 78 58 T120 56 L120 68 L0 68 Z" fill="#6f9c7c" opacity="0.55" />
        <circle cx="96" cy="16" r="7" fill="#f6d58a" opacity="0.7" />
      </svg>
    );
  }
  if (id === "retro") {
    return (
      <svg viewBox="0 0 120 68" className={cls} aria-hidden="true">
        <rect width="120" height="68" fill="#f6e7ce" />
        <circle cx="60" cy="34" r="22" fill="#e3a72f" />
        <rect x="0" y="34" width="120" height="4" fill="#1f7a7a" />
        <path d="M0 56 L26 34 L44 50 L64 28 L86 52 L104 38 L120 50 L120 68 L0 68 Z" fill="#d9542b" />
        <path d="M16 20 H44 M16 26 H34" stroke="#2f2a24" strokeWidth="2.5" strokeLinecap="round" />
        <circle cx="100" cy="14" r="6" fill="none" stroke="#1f7a7a" strokeWidth="3" />
      </svg>
    );
  }
  if (id === "heritage") {
    return (
      <svg viewBox="0 0 120 68" className={cls} aria-hidden="true">
        <rect width="120" height="68" fill="#f5ebdd" />
        <path d="M30 68 V32 A30 30 0 0 1 90 32 V68 Z" fill="#9e2b25" />
        <path d="M42 68 V36 A18 18 0 0 1 78 36 V68 Z" fill="#f5ebdd" />
        <path d="M50 68 V40 A10 10 0 0 1 70 40 V68 Z" fill="#c78b2c" />
        <rect x="8" y="8" width="104" height="52" fill="none" stroke="#c78b2c" strokeWidth="2" />
        <circle cx="16" cy="16" r="2.2" fill="#9e2b25" />
        <circle cx="104" cy="16" r="2.2" fill="#9e2b25" />
        <path d="M10 60 H110" stroke="#2f6b63" strokeWidth="2" strokeDasharray="4 4" />
      </svg>
    );
  }
  if (id === "papercraft") {
    return (
      <svg viewBox="0 0 120 68" className={cls} aria-hidden="true">
        <rect width="120" height="68" fill="#efe5d2" />
        <path d="M0 48 L28 28 L50 44 L72 24 L98 46 L120 34 L120 68 L0 68 Z" fill="#c96a3b" />
        <path d="M0 56 L34 40 L58 54 L84 38 L120 54 L120 68 L0 68 Z" fill="#557a5e" />
        <path d="M0 63 Q40 54 78 62 T120 60 L120 68 L0 68 Z" fill="#e0a23c" />
        <polygon points="86,12 108,8 96,20" fill="#fff9ee" stroke="#6d7263" strokeWidth="1.5" />
        <circle cx="28" cy="16" r="9" fill="#f7efe0" />
      </svg>
    );
  }
  return (
    <svg viewBox="0 0 120 68" className={cls} aria-hidden="true">
      <rect width="120" height="68" fill="#fbfbf9" />
      <circle cx="88" cy="18" r="10" fill="#f59e0b" />
      <path d="M0 54 L30 26 L52 46 L76 20 L100 48 L120 34 L120 68 L0 68 Z" fill="#1d4ed8" />
      <path d="M0 62 Q40 50 80 60 T120 58 L120 68 L0 68 Z" fill="#0f766e" opacity="0.8" />
      <rect x="14" y="14" width="36" height="6" rx="3" fill="#14161a" />
    </svg>
  );
}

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
  audioStyle?: string;
  audioLength?: string;
  audioVoice?: string;
  audioLanguage?: string;
  videoStyle?: string;
  videoAnimation?: string;
  videoLength?: string;
  videoFormat?: string;
  videoFocus?: string;
  videoFocusNote?: string;
  videoVoice?: string;
  videoLanguage?: string;
  flashcardCount?: string;
  flashcardDifficulty?: string;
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
    audio_styles?: { value: string; label: string }[];
    audio_lengths?: { value: string; label: string }[];
    audio_voices?: { value: string; label: string }[];
    audio_languages?: { value: string; label: string }[];
    video_formats?: { value: string; label: string; description?: string }[];
    video_styles?: { value: string; label: string }[];
    video_animations?: { value: string; label: string }[];
    video_lengths?: { value: string; label: string }[];
    video_focus_options?: { value: string; label: string }[];
    video_voices?: { value: string; label: string }[];
    video_languages?: { value: string; label: string }[];
  };
  onUpdateField: (
    field: "audience" | "tone" | "language" | "detailLevel" | "style" | "instructions" | "exclusions",
    value: string,
  ) => void;
  onChangeInfographicLayout?: (layout: string) => void;
  onChangeSummaryLayout?: (layout: string) => void;
  onChangeSummaryLanguage?: (lang: string) => void;
  onChangeAudioStyle?: (style: string) => void;
  onChangeAudioLength?: (length: string) => void;
  onChangeAudioVoice?: (voice: string) => void;
  onChangeAudioLanguage?: (language: string) => void;
  onChangeVideoStyle?: (style: string) => void;
  onChangeVideoAnimation?: (animation: string) => void;
  onChangeVideoLength?: (length: string) => void;
  onChangeVideoFormat?: (format: string) => void;
  onChangeVideoFocus?: (focus: string) => void;
  onChangeVideoFocusNote?: (note: string) => void;
  onChangeVideoVoice?: (voice: string) => void;
  onChangeVideoLanguage?: (language: string) => void;
  onChangeFlashcardCount?: (count: string) => void;
  onChangeFlashcardDifficulty?: (difficulty: string) => void;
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
  audioStyle = "summary",
  audioLength = "short",
  audioVoice = "female",
  audioLanguage = "en",
  videoStyle = "auto",
  videoAnimation = "calm",
  videoLength = "short",
  videoFormat = "explainer",
  videoFocus = "auto",
  videoFocusNote = "",
  videoVoice = "female",
  videoLanguage = "en",
  flashcardCount = "10",
  flashcardDifficulty = "medium",
  styleGuideId = "",
  styleGuides = [],
  sourceCount,
  promptGoal,
  options,
  onUpdateField,
  onChangeInfographicLayout,
  onChangeSummaryLayout,
  onChangeSummaryLanguage,
  onChangeAudioStyle,
  onChangeAudioLength,
  onChangeAudioVoice,
  onChangeAudioLanguage,
  onChangeVideoStyle,
  onChangeVideoAnimation,
  onChangeVideoLength,
  onChangeVideoFormat,
  onChangeVideoFocus,
  onChangeVideoFocusNote,
  onChangeVideoVoice,
  onChangeVideoLanguage,
  onChangeFlashcardCount,
  onChangeFlashcardDifficulty,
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
  const [modalAudioStyle, setModalAudioStyle] = useState(audioStyle);
  const [modalAudioLength, setModalAudioLength] = useState(audioLength);
  const [modalAudioVoice, setModalAudioVoice] = useState(audioVoice);
  const [modalAudioLanguage, setModalAudioLanguage] = useState(audioLanguage);
  const [modalVideoStyle, setModalVideoStyle] = useState(videoStyle || "auto");
  const [modalVideoAnimation, setModalVideoAnimation] = useState(videoAnimation || "calm");
  const [modalVideoLength, setModalVideoLength] = useState(videoLength || "short");
  const [modalVideoFormat, setModalVideoFormat] = useState(videoFormat || "explainer");
  const [modalVideoFocus, setModalVideoFocus] = useState(videoFocus || "auto");
  const [modalVideoFocusNote, setModalVideoFocusNote] = useState(videoFocusNote || "");
  const [modalVideoVoice, setModalVideoVoice] = useState(videoVoice || "female");
  const [modalVideoLanguage, setModalVideoLanguage] = useState(videoLanguage || "en");
  const [modalFlashcardCount, setModalFlashcardCount] = useState(flashcardCount || "10");
  const [modalFlashcardDifficulty, setModalFlashcardDifficulty] = useState(flashcardDifficulty || "medium");

  const audioStyleOptions = options.audio_styles?.length
    ? options.audio_styles
    : [
        { value: "summary", label: "Summary (short spoken summary)" },
        { value: "story", label: "Story (full narration of the source)" },
      ];
  const audioLengthOptions = options.audio_lengths?.length
    ? options.audio_lengths
    : [
        { value: "short", label: "Short (up to 1 min)" },
        { value: "middle", label: "Middle (2 to 3 min)" },
        { value: "indepth", label: "In-depth (3 to 4 min)" },
      ];
  const audioVoiceOptions = options.audio_voices?.length
    ? options.audio_voices
    : [
        { value: "female", label: "Female (calm)" },
        { value: "male", label: "Male" },
      ];
  const audioLanguageOptions = options.audio_languages?.length
    ? options.audio_languages
    : [
        { value: "en", label: "English" },
        { value: "hi", label: "Hindi (हिन्दी)" },
        { value: "ta", label: "Tamil (தமிழ்)" },
      ];

  const videoStyleOptions = useMemo(() => {
    const remote = options.video_styles?.length ? options.video_styles : [];
    const modern = remote.filter((opt) => !LEGACY_VIDEO_STYLE_IDS.has(opt.value));
    if (modern.length) return modern;
    return VIDEO_STYLE_FALLBACKS;
  }, [options.video_styles]);
  const videoFormatOptions = useMemo(() => {
    const remote = (options.video_formats?.length ? options.video_formats : []).filter((opt) => opt.value !== "auto");
    return remote.length ? remote : VIDEO_FORMAT_FALLBACKS;
  }, [options.video_formats]);
  const videoFocusOptions = options.video_focus_options?.length ? options.video_focus_options : VIDEO_FOCUS_FALLBACKS;
  const videoAnimationOptions = options.video_animations?.length
    ? options.video_animations
    : [
        { value: "calm", label: "Calm" },
        { value: "buildup", label: "Buildup" },
        { value: "kinetic", label: "Kinetic" },
        { value: "cinematic", label: "Cinematic" },
        { value: "playful", label: "Playful" },
      ];
  const videoLengthOptions = options.video_lengths?.length
    ? options.video_lengths
    : [
        { value: "short", label: "Short (up to 1 min)" },
        { value: "middle", label: "Middle (2 to 3 min)" },
        { value: "indepth", label: "In-depth (3 to 4 min)" },
      ];
  const videoVoiceOptions = options.video_voices?.length
    ? options.video_voices
    : [
        { value: "female", label: "Female (calm)" },
        { value: "male", label: "Male" },
      ];
  const videoLanguageOptions = options.video_languages?.length
    ? options.video_languages
    : [
        { value: "en", label: "English" },
        { value: "hi", label: "Hindi (हिन्दी)" },
        { value: "ta", label: "Tamil (தமிழ்)" },
      ];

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
    setModalAudioStyle(audioStyle || "summary");
    setModalAudioLength(audioLength || "short");
    setModalAudioVoice(audioVoice || "female");
    setModalAudioLanguage(audioLanguage || "en");
    setModalVideoStyle(videoStyle || "auto");
    setModalVideoAnimation(videoAnimation || "calm");
    setModalVideoLength(videoLength || "short");
    setModalVideoFormat(videoFormat || "explainer");
    setModalVideoFocus(videoFocus || "auto");
    setModalVideoFocusNote(videoFocusNote || "");
    setModalVideoVoice(videoVoice || "female");
    setModalVideoLanguage(videoLanguage || "en");
    setModalFlashcardCount(flashcardCount || "10");
    setModalFlashcardDifficulty(flashcardDifficulty || "medium");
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
    } else if (activeModalCategory === "audio") {
      onChangeAudioLanguage?.(modalAudioLanguage);
    } else if (activeModalCategory === "video") {
      // video keeps its own language field
    } else {
      onUpdateField("language", modalLanguage);
    }
    if (activeModalCategory === "infographic") {
      onChangeInfographicLayout?.(modalLayout);
    }
    if (activeModalCategory === "audio") {
      onChangeAudioStyle?.(modalAudioStyle);
      onChangeAudioLength?.(modalAudioLength);
      onChangeAudioVoice?.(modalAudioVoice);
      onChangeAudioLanguage?.(modalAudioLanguage);
    }
    if (activeModalCategory === "video") {
      onChangeVideoStyle?.(modalVideoStyle);
      onChangeVideoAnimation?.(modalVideoAnimation);
      onChangeVideoLength?.(modalVideoLength);
      onChangeVideoFormat?.(modalVideoFormat);
      onChangeVideoFocus?.(modalVideoFocus);
      onChangeVideoFocusNote?.(modalVideoFocusNote.trim());
      onChangeVideoVoice?.(modalVideoVoice);
      onChangeVideoLanguage?.(modalVideoLanguage);
    }
    if (activeModalCategory === "flashcards") {
      onChangeFlashcardCount?.(modalFlashcardCount);
      onChangeFlashcardDifficulty?.(modalFlashcardDifficulty);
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
                8 active outputs
              </span>
            </div>
            <p className="mt-1 text-[12.5px] text-secondary">
              Click <strong className="font-semibold text-[#0a0a0a]">Summary</strong>,{" "}
              <strong className="font-semibold text-[#0a0a0a]">Infographic</strong>,{" "}
              <strong className="font-semibold text-[#0a0a0a]">Reports</strong>,{" "}
              <strong className="font-semibold text-[#0a0a0a]">Email</strong>,{" "}
              <strong className="font-semibold text-[#0a0a0a]">Post</strong>,{" "}
              <strong className="font-semibold text-[#0a0a0a]">Audio</strong>,{" "}
              <strong className="font-semibold text-[#0a0a0a]">Video</strong> or{" "}
              <strong className="font-semibold text-[#0a0a0a]">Mind Map</strong> to customise format, audience and focus before running.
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
                        {cat === "audio" ? (
                          <span className="mt-1 mr-1 inline-flex flex-wrap items-center gap-1">
                            <span className="rounded-full bg-[#eef2ff] px-2 py-0.5 text-[10.5px] font-medium text-[#4338ca]">
                              {audioStyle === "story" ? "Story" : "Summary"} ·{" "}
                              {audioStyle === "story"
                                ? "full narration"
                                : audioLengthOptions.find((item) => item.value === audioLength)?.label ?? audioLength}
                            </span>
                            <span className="rounded-full bg-[#f4f4f5] px-2 py-0.5 text-[10.5px] font-medium text-[#0a0a0a]">
                              {audioVoiceOptions.find((item) => item.value === audioVoice)?.label ?? audioVoice}
                            </span>
                            <span className="rounded-full bg-[#0a0a0a] px-2 py-0.5 text-[10.5px] font-medium text-white">
                              {audioLanguageOptions.find((item) => item.value === audioLanguage)?.label ?? audioLanguage}
                            </span>
                          </span>
                        ) : null}
                        {cat === "video" ? (
                          <span className="mt-1 mr-1 inline-flex flex-wrap items-center gap-1">
                            <span className="rounded-full bg-[#ecfdf5] px-2 py-0.5 text-[10.5px] font-medium text-[#065f46]">
                              {videoFormatOptions.find((item) => item.value === videoFormat)?.label ?? videoFormat}
                              {" · "}
                              {videoStyleOptions.find((item) => item.value === videoStyle)?.label ?? videoStyle}
                            </span>
                            <span className="rounded-full bg-[#0a0a0a] px-2 py-0.5 text-[10.5px] font-medium text-white">
                              {videoLanguageOptions.find((item) => item.value === videoLanguage)?.label ?? videoLanguage}
                            </span>
                          </span>
                        ) : null}
                        {cat === "mind_map" ? (
                          <span className="mt-1 mr-1 inline-flex flex-wrap items-center gap-1">
                            <span className="rounded-full bg-[#f3e8ff] px-2 py-0.5 text-[10.5px] font-medium text-[#6d28d9]">
                              Interactive · {MIND_MAP_DEPTH_OPTIONS.find((item) => item.id === detailLevel)?.label ?? detailLevel}
                            </span>
                            <span className="rounded-full bg-[#0a0a0a] px-2 py-0.5 text-[10.5px] font-medium text-white">
                              HTML
                            </span>
                          </span>
                        ) : null}
                        {cat === "flashcards" ? (
                          <span className="mt-1 mr-1 inline-flex flex-wrap items-center gap-1">
                            <span className="rounded-full bg-[#fefce8] px-2 py-0.5 text-[10.5px] font-medium text-[#a16207]">
                              {flashcardCount} cards · {flashcardDifficulty}
                            </span>
                            <span className="rounded-full bg-[#0a0a0a] px-2 py-0.5 text-[10.5px] font-medium text-white">
                              HTML
                            </span>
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
                {activeModalCategory !== "video" && activeModalCategory !== "mind_map" && activeModalCategory !== "flashcards" ? (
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
                ) : null}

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

                {/* Audio options: style, length, voice and language */}
                {activeModalCategory === "audio" ? (
                  <div className="space-y-3">
                    <div>
                      <p className="text-[12.5px] font-medium text-secondary">Audio style</p>
                      <div className="mt-2 grid gap-2 sm:grid-cols-2">
                        {audioStyleOptions.map((opt) => {
                          const active = modalAudioStyle === opt.value;
                          return (
                            <button
                              key={opt.value}
                              type="button"
                              onClick={() => setModalAudioStyle(opt.value)}
                              className={`rounded-xl border px-3 py-2 text-left text-[12px] transition-colors ${
                                active
                                  ? "border-[#fb0000] bg-[#fff5f5] ring-1 ring-[#fb0000]"
                                  : "border-[#e4e4e7] bg-[#fafafa] hover:border-[#0a0a0a]/40 hover:bg-white"
                              }`}
                            >
                              <span className="block font-semibold text-[#0a0a0a]">{opt.label}</span>
                              <span className="block text-[10.5px] leading-tight text-secondary">
                                {opt.value === "story"
                                  ? "Reads the full source from start to finish"
                                  : "Keeps the key points at the length you choose"}
                              </span>
                            </button>
                          );
                        })}
                      </div>
                    </div>
                    <div className="grid gap-3 sm:grid-cols-3">
                      {modalAudioStyle !== "story" ? (
                        <div>
                          <label className="block text-[12px] font-medium text-secondary" htmlFor="modal-audio-length">
                            Audio length
                          </label>
                          <select
                            id="modal-audio-length"
                            className="field mt-1.5"
                            value={modalAudioLength}
                            onChange={(event) => setModalAudioLength(event.target.value)}
                          >
                            {audioLengthOptions.map((item) => (
                              <option key={item.value} value={item.value}>
                                {item.label}
                              </option>
                            ))}
                          </select>
                        </div>
                      ) : null}
                      <div>
                        <label className="block text-[12px] font-medium text-secondary" htmlFor="modal-audio-voice">
                          Voice
                        </label>
                        <select
                          id="modal-audio-voice"
                          className="field mt-1.5"
                          value={modalAudioVoice}
                          onChange={(event) => setModalAudioVoice(event.target.value)}
                        >
                          {audioVoiceOptions.map((item) => (
                            <option key={item.value} value={item.value}>
                              {item.label}
                            </option>
                          ))}
                        </select>
                      </div>
                      <div>
                        <label className="block text-[12px] font-medium text-secondary" htmlFor="modal-audio-language">
                          Audio language
                        </label>
                        <select
                          id="modal-audio-language"
                          className="field mt-1.5"
                          value={modalAudioLanguage}
                          onChange={(event) => setModalAudioLanguage(event.target.value)}
                        >
                          {audioLanguageOptions.map((item) => (
                            <option key={item.value} value={item.value}>
                              {item.label}
                            </option>
                          ))}
                        </select>
                      </div>
                    </div>
                    <p className="rounded-lg border border-[#e0e7ff] bg-[#eef2ff] px-3 py-1.5 text-[11.5px] text-[#3730a3]">
                      Spoken locally on this machine. Summary: Short up to 1 min, Middle 2–3 min, In-depth 3–4 min.
                      Story reads the full content and ignores the length choice.
                    </p>
                  </div>
                ) : null}

                {/* Video options: format, style, animation, focus, length, voice and language */}
                {activeModalCategory === "video" ? (
                  <div className="space-y-4">
                    <div>
                      <p className="text-[12.5px] font-medium text-secondary">Format</p>
                      <div className="mt-2 grid gap-2.5 sm:grid-cols-3">
                        {videoFormatOptions.map((opt) => {
                          const active = modalVideoFormat === opt.value;
                          return (
                            <button
                              key={opt.value}
                              type="button"
                              onClick={() => setModalVideoFormat(opt.value)}
                              aria-pressed={active}
                              className={`flex flex-col rounded-2xl border p-3 text-left transition-all ${
                                active
                                  ? "border-[#1d4ed8] bg-[#eff6ff] ring-1 ring-[#1d4ed8]"
                                  : "border-[#e4e4e7] bg-[#fafafa] hover:border-[#0a0a0a]/40 hover:bg-white"
                              }`}
                            >
                              <span className="flex w-full items-center justify-between gap-2">
                                <span className="text-[13px] font-semibold text-[#0a0a0a]">{opt.label}</span>
                                <span
                                  className={`flex h-4 w-4 shrink-0 items-center justify-center rounded-full border ${
                                    active ? "border-[#1d4ed8] bg-[#1d4ed8] text-white" : "border-[#d4d4d8] bg-white"
                                  }`}
                                >
                                  {active ? <CheckIcon size={10} strokeWidth={3} /> : null}
                                </span>
                              </span>
                              <span className="mt-1.5 text-[11px] leading-snug text-secondary">
                                {opt.description ||
                                  VIDEO_FORMAT_FALLBACKS.find((item) => item.value === opt.value)?.description ||
                                  ""}
                              </span>
                            </button>
                          );
                        })}
                      </div>
                    </div>

                    <div className="grid gap-3 sm:grid-cols-2">
                      <div>
                        <label className="block text-[12px] font-medium text-secondary" htmlFor="modal-video-language">
                          Choose language
                        </label>
                        <select
                          id="modal-video-language"
                          className="field mt-1.5"
                          value={modalVideoLanguage}
                          onChange={(event) => setModalVideoLanguage(event.target.value)}
                        >
                          {videoLanguageOptions.map((item) => (
                            <option key={item.value} value={item.value}>
                              {item.label}
                            </option>
                          ))}
                        </select>
                      </div>
                      <div className="rounded-xl border border-[#e4e4e7] bg-[#fafafa] px-3.5 py-2">
                        <p className="text-[11px] font-medium uppercase tracking-wide text-tertiary">Sources</p>
                        <p className="mt-0.5 text-[12.5px] font-semibold text-[#0a0a0a]">
                          {sourceCount} {sourceCount === 1 ? "source" : "sources"}
                        </p>
                      </div>
                    </div>

                    <div>
                      <p className="text-[12.5px] font-medium text-secondary">Choose visual style</p>
                      <div className="mt-2 flex gap-2.5 overflow-x-auto pb-1">
                        {videoStyleOptions.map((opt) => {
                          const active = modalVideoStyle === opt.value;
                          return (
                            <button
                              key={opt.value}
                              type="button"
                              onClick={() => setModalVideoStyle(opt.value)}
                              aria-pressed={active}
                              aria-label={`Visual style ${opt.label}`}
                              className="group w-[124px] shrink-0 text-left"
                            >
                              <span
                                className={`relative block h-[72px] overflow-hidden rounded-xl border bg-white transition-all ${
                                  active
                                    ? "border-[#1d4ed8] ring-2 ring-[#1d4ed8]"
                                    : "border-[#e4e4e7] group-hover:border-[#0a0a0a]/40"
                                }`}
                              >
                                <VideoStylePreview id={opt.value} />
                                {active ? (
                                  <span className="absolute right-1.5 top-1.5 flex h-5 w-5 items-center justify-center rounded-full bg-[#1d4ed8] text-white shadow">
                                    <CheckIcon size={12} strokeWidth={3} />
                                  </span>
                                ) : null}
                              </span>
                              <span className={`mt-1 block truncate text-[11.5px] ${active ? "font-semibold text-[#0a0a0a]" : "text-secondary"}`}>
                                {opt.label}
                              </span>
                            </button>
                          );
                        })}
                      </div>
                    </div>

                    <div>
                      <p className="text-[12.5px] font-medium text-secondary">Animation</p>
                      <div className="mt-2 grid gap-2 sm:grid-cols-5">
                        {videoAnimationOptions.map((opt) => {
                          const active = modalVideoAnimation === opt.value;
                          return (
                            <button
                              key={opt.value}
                              type="button"
                              onClick={() => setModalVideoAnimation(opt.value)}
                              aria-pressed={active}
                              className={`rounded-xl border px-2.5 py-2 text-left text-[11.5px] transition-colors ${
                                active
                                  ? "border-[#fb0000] bg-[#fff5f5] ring-1 ring-[#fb0000]"
                                  : "border-[#e4e4e7] bg-[#fafafa] hover:border-[#0a0a0a]/40 hover:bg-white"
                              }`}
                            >
                              <span className="block font-semibold text-[#0a0a0a]">{opt.label}</span>
                              <span className="mt-0.5 block text-[10px] leading-tight text-secondary">
                                {VIDEO_ANIMATION_DESCRIPTIONS[opt.value] ?? ""}
                              </span>
                            </button>
                          );
                        })}
                      </div>
                    </div>

                    <div>
                      <p className="text-[12.5px] font-medium text-secondary">What should the video focus on?</p>
                      <div className="mt-2 flex flex-wrap gap-2">
                        {videoFocusOptions.map((opt) => {
                          const active = modalVideoFocus === opt.value;
                          return (
                            <button
                              key={opt.value}
                              type="button"
                              onClick={() => setModalVideoFocus(opt.value)}
                              aria-pressed={active}
                              className={`inline-flex items-center gap-1.5 rounded-xl border px-3 py-1.5 text-[12px] font-medium transition-colors ${
                                active
                                  ? "border-[#0a0a0a] bg-[#0a0a0a] text-white"
                                  : "border-[#e4e4e7] bg-[#fafafa] text-[#0a0a0a] hover:border-[#0a0a0a]/40"
                              }`}
                            >
                              {active ? <CheckIcon size={11} strokeWidth={3} /> : null}
                              {opt.label}
                            </button>
                          );
                        })}
                      </div>
                      {modalVideoFocus === "custom" ? (
                        <textarea
                          aria-label="Customised topic"
                          className="field mt-2 min-h-[72px] resize-y"
                          value={modalVideoFocusNote}
                          onChange={(event) => setModalVideoFocusNote(event.target.value)}
                          placeholder="Describe the topic or part you want the video to focus on..."
                          maxLength={400}
                        />
                      ) : null}
                    </div>

                    <div className="grid gap-3 sm:grid-cols-3">
                      <div>
                        <label className="block text-[12px] font-medium text-secondary" htmlFor="modal-video-length">
                          Video length
                        </label>
                        <select
                          id="modal-video-length"
                          className="field mt-1.5"
                          value={modalVideoLength}
                          onChange={(event) => setModalVideoLength(event.target.value)}
                        >
                          {videoLengthOptions.map((item) => (
                            <option key={item.value} value={item.value}>
                              {item.label}
                            </option>
                          ))}
                        </select>
                      </div>
                      <div>
                        <label className="block text-[12px] font-medium text-secondary" htmlFor="modal-video-voice">
                          Voice
                        </label>
                        <select
                          id="modal-video-voice"
                          className="field mt-1.5"
                          value={modalVideoVoice}
                          onChange={(event) => setModalVideoVoice(event.target.value)}
                        >
                          {videoVoiceOptions.map((item) => (
                            <option key={item.value} value={item.value}>
                              {item.label}
                            </option>
                          ))}
                        </select>
                      </div>
                      <div className="rounded-xl border border-[#e4e4e7] bg-[#fafafa] px-3 py-2">
                        <p className="text-[11px] font-medium uppercase tracking-wide text-tertiary">Output</p>
                        <p className="mt-0.5 text-[12px] font-semibold text-[#0a0a0a]">MP4 · 1280×720 · 24 fps</p>
                      </div>
                    </div>
                    <p className="rounded-lg border border-[#d1fae5] bg-[#ecfdf5] px-3 py-1.5 text-[11.5px] text-[#065f46]">
                      Rendered locally with narration, live captions, motion and theme art. Short up to 1 min, Middle 2–3 min, In-depth 3–4 min.
                    </p>
                  </div>
                ) : null}

                {/* Mind map options: depth, focus, audience and tone */}
                {activeModalCategory === "mind_map" ? (
                  <div className="space-y-4">
                    <div className="flex items-start gap-3 rounded-2xl border border-[#ddd9fb] bg-[#f7f6ff] p-3.5">
                      <div className="h-[74px] w-[124px] shrink-0 overflow-hidden rounded-xl border border-[#32343a] bg-[#1f2022]">
                        <svg viewBox="0 0 124 74" className="h-full w-full" aria-hidden="true">
                          <path d="M38 37 C 50 37, 48 16, 64 16" fill="none" stroke="#93a6d6" strokeWidth="1.5" />
                          <path d="M38 37 C 50 37, 48 37, 64 37" fill="none" stroke="#93a6d6" strokeWidth="1.5" />
                          <path d="M38 37 C 50 37, 48 58, 64 58" fill="none" stroke="#93a6d6" strokeWidth="1.5" />
                          <path d="M94 16 C 102 16, 100 9, 108 9" fill="none" stroke="#93a6d6" strokeWidth="1.2" opacity="0" />
                          <rect x="6" y="27" width="32" height="20" rx="5" fill="#8c86c9" />
                          <rect x="64" y="8" width="30" height="15" rx="4" fill="#3f4a56" />
                          <rect x="64" y="29.5" width="36" height="15" rx="4" fill="#3f4a56" />
                          <rect x="64" y="51" width="30" height="15" rx="4" fill="#3f4a56" />
                          <circle cx="98" cy="15.5" r="3.2" fill="#22252b" stroke="#e5e7eb" strokeWidth="0.8" />
                          <circle cx="104" cy="37" r="3.2" fill="#22252b" stroke="#e5e7eb" strokeWidth="0.8" />
                          <circle cx="98" cy="58.5" r="3.2" fill="#22252b" stroke="#e5e7eb" strokeWidth="0.8" />
                        </svg>
                      </div>
                      <div className="min-w-0">
                        <p className="text-[13px] font-semibold text-[#0a0a0a]">Interactive concept tree</p>
                        <p className="mt-1 text-[11.5px] leading-snug text-secondary">
                          A dark, click-to-expand mind map with smooth curved branches, pan, zoom and PNG export. It opens on the central topic with its main branches.
                        </p>
                      </div>
                    </div>

                    <div>
                      <p className="text-[12.5px] font-medium text-secondary">Map depth</p>
                      <div className="mt-2 grid gap-2 sm:grid-cols-4">
                        {MIND_MAP_DEPTH_OPTIONS.map((opt) => {
                          const active = modalDetail === opt.id;
                          return (
                            <button
                              key={opt.id}
                              type="button"
                              onClick={() => setModalDetail(opt.id)}
                              aria-pressed={active}
                              className={`rounded-xl border px-2.5 py-2 text-left transition-colors ${
                                active
                                  ? "border-[#7c3aed] bg-[#f5f3ff] ring-1 ring-[#7c3aed]"
                                  : "border-[#e4e4e7] bg-[#fafafa] hover:border-[#0a0a0a]/40 hover:bg-white"
                              }`}
                            >
                              <span className="block text-[12px] font-semibold text-[#0a0a0a]">{opt.label}</span>
                              <span className="mt-0.5 block text-[10px] leading-tight text-secondary">{opt.caption}</span>
                            </button>
                          );
                        })}
                      </div>
                    </div>

                    <div>
                      <label className="block text-[12.5px] font-medium text-secondary" htmlFor="modal-mindmap-focus">
                        {activeModalConfig.focusLabel}
                      </label>
                      <textarea
                        id="modal-mindmap-focus"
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
                                  ? "border-[#7c3aed] bg-[#f5f3ff] text-[#6d28d9]"
                                  : "border-[#e4e4e7] bg-[#fafafa] text-[#0a0a0a] hover:border-[#0a0a0a]"
                              }`}
                            >
                              {chip.label}
                            </button>
                          );
                        })}
                      </div>
                    </div>

                    <div className="grid gap-3 sm:grid-cols-3">
                      <div>
                        <label className="block text-[12px] font-medium text-secondary" htmlFor="modal-mindmap-audience">
                          Audience
                        </label>
                        <select
                          id="modal-mindmap-audience"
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
                      <div>
                        <label className="block text-[12px] font-medium text-secondary" htmlFor="modal-mindmap-tone">
                          Tone
                        </label>
                        <select
                          id="modal-mindmap-tone"
                          className="field mt-1.5"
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
                      <div className="rounded-xl border border-[#e4e4e7] bg-[#fafafa] px-3.5 py-2">
                        <p className="text-[11px] font-medium uppercase tracking-wide text-tertiary">Output</p>
                        <p className="mt-0.5 text-[12.5px] font-semibold text-[#0a0a0a]">Interactive HTML</p>
                        <p className="text-[10.5px] text-secondary">
                          {sourceCount} {sourceCount === 1 ? "source" : "sources"} · local
                        </p>
                      </div>
                    </div>

                    <p className="rounded-lg border border-[#e0e7ff] bg-[#eef2ff] px-3 py-1.5 text-[11.5px] text-[#3730a3]">
                      Generated locally from your sources. Open the result for the full dark mind map view with smooth expand, pan and zoom.
                    </p>
                  </div>
                ) : null}

                {/* Flashcards options: count, difficulty, focus */}
                {activeModalCategory === "flashcards" ? (
                  <div className="space-y-4">
                    <div className="flex items-start gap-3 rounded-2xl border border-[#fde68a] bg-[#fffbeb] p-3.5">
                      <div className="h-[74px] w-[124px] shrink-0 overflow-hidden rounded-xl border border-[#3a3628] bg-[#1f2022] flex items-center justify-center text-[#fde68a] text-xs font-semibold">
                        Q / A
                      </div>
                      <div className="min-w-0">
                        <p className="text-[13px] font-semibold text-[#0a0a0a]">Interactive study cards</p>
                        <p className="mt-1 text-[11.5px] leading-snug text-secondary">
                          Colourful cards with a question, answer, short explanation and progress tracking. Cards flip with Space and navigate with arrows.
                        </p>
                      </div>
                    </div>

                    <div>
                      <p className="text-[12.5px] font-medium text-secondary">Card count</p>
                      <div className="mt-2 grid gap-2 sm:grid-cols-4">
                        {["10", "15", "20", "30"].map((opt) => {
                          const active = modalFlashcardCount === opt;
                          return (
                            <button
                              key={opt}
                              type="button"
                              onClick={() => setModalFlashcardCount(opt)}
                              aria-pressed={active}
                              className={`rounded-xl border px-2.5 py-2 text-left transition-colors ${
                                active
                                  ? "border-[#ca8a04] bg-[#fefce8] ring-1 ring-[#ca8a04]"
                                  : "border-[#e4e4e7] bg-[#fafafa] hover:border-[#0a0a0a]/40 hover:bg-white"
                              }`}
                            >
                              <span className="block text-[12px] font-semibold text-[#0a0a0a]">{opt} cards</span>
                            </button>
                          );
                        })}
                      </div>
                    </div>

                    <div>
                      <p className="text-[12.5px] font-medium text-secondary">Difficulty</p>
                      <div className="mt-2 grid gap-2 sm:grid-cols-3">
                        {[
                          { id: "easy", label: "Easy", caption: "Direct recall" },
                          { id: "medium", label: "Medium", caption: "Understanding" },
                          { id: "hard", label: "Hard", caption: "Application" },
                        ].map((opt) => {
                          const active = modalFlashcardDifficulty === opt.id;
                          return (
                            <button
                              key={opt.id}
                              type="button"
                              onClick={() => setModalFlashcardDifficulty(opt.id)}
                              aria-pressed={active}
                              className={`rounded-xl border px-2.5 py-2 text-left transition-colors ${
                                active
                                  ? "border-[#ca8a04] bg-[#fefce8] ring-1 ring-[#ca8a04]"
                                  : "border-[#e4e4e7] bg-[#fafafa] hover:border-[#0a0a0a]/40 hover:bg-white"
                              }`}
                            >
                              <span className="block text-[12px] font-semibold text-[#0a0a0a]">{opt.label}</span>
                              <span className="mt-0.5 block text-[10px] leading-tight text-secondary">{opt.caption}</span>
                            </button>
                          );
                        })}
                      </div>
                    </div>

                    <div>
                      <label className="block text-[12.5px] font-medium text-secondary" htmlFor="modal-flashcards-focus">
                        {activeModalConfig.focusLabel}
                      </label>
                      <textarea
                        id="modal-flashcards-focus"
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
                                  ? "border-[#ca8a04] bg-[#fefce8] text-[#a16207]"
                                  : "border-[#e4e4e7] bg-[#fafafa] text-[#0a0a0a] hover:border-[#0a0a0a]"
                              }`}
                            >
                              {chip.label}
                            </button>
                          );
                        })}
                      </div>
                    </div>

                    <div className="grid gap-3 sm:grid-cols-2">
                      <div>
                        <label className="block text-[12px] font-medium text-secondary" htmlFor="modal-flashcards-audience">
                          Audience
                        </label>
                        <select
                          id="modal-flashcards-audience"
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
                      <div>
                        <label className="block text-[12px] font-medium text-secondary" htmlFor="modal-flashcards-tone">
                          Tone
                        </label>
                        <select
                          id="modal-flashcards-tone"
                          className="field mt-1.5"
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
                    </div>

                    <p className="rounded-lg border border-[#e0e7ff] bg-[#eef2ff] px-3 py-1.5 text-[11.5px] text-[#3730a3]">
                      Generated locally from your sources. Open the result for the full dark flashcard viewer with flip, navigation and progress tracking.
                    </p>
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
                {activeModalCategory !== "video" && activeModalCategory !== "mind_map" && activeModalCategory !== "flashcards" ? (
                <>
                <div className="grid gap-3 sm:grid-cols-3">
                  <div>
                    <label className="block text-[12px] font-medium text-secondary" htmlFor="modal-language">
                      Choose language
                    </label>
                    <select
                      id="modal-language"
                      className="field mt-1.5"
                      value={modalLanguage}
                      disabled={activeModalCategory === "email" || activeModalCategory === "post" || activeModalCategory === "audio"}
                      onChange={(event) => setModalLanguage(event.target.value)}
                    >
                      {(activeModalCategory === "summary"
                        ? summaryLanguageOptions
                        : activeModalCategory === "email" || activeModalCategory === "post" || activeModalCategory === "audio"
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
                    ) : activeModalCategory === "audio" ? (
                      <p className="mt-1 text-[10.5px] text-tertiary">
                        Audio language is chosen under Audio language below.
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
                </>
                ) : null}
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

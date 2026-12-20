"use client";

import { HelpCircle, X } from "lucide-react";
import { useCallback, useEffect, useState } from "react";

import { useOptionalLanguage } from "../i18n/language-provider";

export const ONBOARDING_STORAGE_KEY = "dynamism.onboarding.v1.done";
export const ONBOARDING_REPLAY_EVENT = "dynamism:replay-tour";

export interface OnboardingStep {
  title: string;
  body: string;
}

export const ONBOARDING_STEPS: OnboardingStep[] = [
  {
    title: "Upload up to 50-page PDF, audio, or video",
    body: "Bring source documents, recordings, and videos into one local project. All 50 PDF pages, audio transcripts, and video inputs stay on your machine.",
  },
  {
    title: "Generate 5 outputs in one run",
    body: "Create Summary, FAQ, Slides, Email Letter, and Social Post together from the same verified source set—and regenerate any single output without touching the others.",
  },
  {
    title: "Inspect citations, faithfulness & false flags",
    body: "Every factual claim links to Canonical Evidence State (CES) citations. Reviewers can mark false flags with audit notes without erasing the original automated status.",
  },
  {
    title: "Role-based access, approval & audit",
    body: "Author, Reviewer, and Admin roles enforce strict HTTP 403 boundaries, approval gates, sliding-window rate limits (429), and tamper-evident audit logs.",
  },
  {
    title: "Language, voice cues & secure export",
    body: "Switch between English, Hindi, and Telugu anytime, toggle chime/voice alert cues in the top bar, and export only approved deliverables.",
  },
];

export function openOnboardingTour(): void {
  if (typeof window === "undefined") return;
  window.dispatchEvent(new Event(ONBOARDING_REPLAY_EVENT));
}

export function OnboardingTour({ autoOpen = true }: { autoOpen?: boolean }) {
  const { t } = useOptionalLanguage();
  const [open, setOpen] = useState(false);
  const [stepIndex, setStepIndex] = useState(0);

  const dismiss = useCallback(() => {
    setOpen(false);
    try {
      window.localStorage.setItem(ONBOARDING_STORAGE_KEY, "1");
    } catch {
      // ignore storage errors
    }
  }, []);

  useEffect(() => {
    if (!autoOpen || typeof window === "undefined") return;
    try {
      if (!window.localStorage.getItem(ONBOARDING_STORAGE_KEY)) {
        setStepIndex(0);
        setOpen(true);
      }
    } catch {
      // ignore storage errors
    }
  }, [autoOpen]);

  useEffect(() => {
    if (typeof window === "undefined") return;
    const onReplay = () => {
      setStepIndex(0);
      setOpen(true);
    };
    window.addEventListener(ONBOARDING_REPLAY_EVENT, onReplay);
    return () => window.removeEventListener(ONBOARDING_REPLAY_EVENT, onReplay);
  }, []);

  useEffect(() => {
    if (!open || typeof window === "undefined") return;
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        dismiss();
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open, dismiss]);

  if (!open) return null;

  const step = ONBOARDING_STEPS[stepIndex] ?? ONBOARDING_STEPS[0];
  const isFirst = stepIndex === 0;
  const isLast = stepIndex === ONBOARDING_STEPS.length - 1;

  return (
    <div
      className="fixed inset-0 z-[70] flex items-center justify-center bg-black/50 p-3 sm:p-4"
      onClick={(event) => {
        if (event.target === event.currentTarget) dismiss();
      }}
    >
      <div
        role="dialog"
        aria-modal="true"
        aria-labelledby="onboarding-tour-title"
        data-testid="onboarding-tour-dialog"
        className="w-full max-w-md rounded-2xl border-[1.5px] border-[#0a0a0a] bg-white p-5 shadow-[6px_6px_0_#0a0a0a]"
      >
        <div className="flex items-start justify-between gap-3">
          <div className="min-w-0">
            <p className="font-mono text-[10.5px] font-semibold uppercase tracking-[0.16em] text-[#fb0000]">
              {stepIndex + 1} / {ONBOARDING_STEPS.length}
            </p>
            <h2
              id="onboarding-tour-title"
              className="mt-1 text-lg font-bold leading-snug text-[#0a0a0a]"
            >
              {t(step.title)}
            </h2>
          </div>
          <button
            type="button"
            onClick={dismiss}
            aria-label={t("Skip")}
            className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full border border-[#e4e4e7] text-secondary hover:border-[#0a0a0a] hover:text-primary focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#fb0000]"
          >
            <X size={15} aria-hidden="true" />
          </button>
        </div>

        <p className="mt-3 text-[13px] leading-relaxed text-[#52525b]">{t(step.body)}</p>

        <div className="mt-4 flex gap-1.5" aria-hidden="true">
          {ONBOARDING_STEPS.map((_, idx) => (
            <span
              key={idx}
              className={`h-1.5 flex-1 rounded-full ${
                idx <= stepIndex ? "bg-[#fb0000]" : "bg-[#e4e4e7]"
              }`}
            />
          ))}
        </div>

        <div className="mt-5 flex flex-wrap items-center justify-between gap-2">
          <button
            type="button"
            onClick={dismiss}
            className="btn-secondary !px-3 !py-1.5 text-xs"
          >
            {t("Skip")}
          </button>
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={() => setStepIndex((i) => Math.max(0, i - 1))}
              disabled={isFirst}
              className="btn-secondary !px-3 !py-1.5 text-xs disabled:opacity-40"
            >
              {t("Back")}
            </button>
            {isLast ? (
              <button
                type="button"
                onClick={dismiss}
                className="btn-primary !px-3.5 !py-1.5 text-xs"
              >
                {t("Finish")}
              </button>
            ) : (
              <button
                type="button"
                onClick={() => setStepIndex((i) => Math.min(ONBOARDING_STEPS.length - 1, i + 1))}
                className="btn-primary !px-3.5 !py-1.5 text-xs"
              >
                {t("Next")}
              </button>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}

export function ReplayTourButton({ compact = false }: { compact?: boolean }) {
  const { t } = useOptionalLanguage();
  return (
    <button
      type="button"
      onClick={openOnboardingTour}
      aria-label={t("Replay tour")}
      title={t("Replay tour")}
      data-testid="replay-tour-button"
      className={
        compact
          ? "flex h-9 w-9 shrink-0 items-center justify-center rounded-full border border-[#d4d4d8] bg-white text-secondary transition-colors hover:border-[#0a0a0a] hover:bg-[#fafafa] hover:text-primary focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#fb0000]"
          : "btn-secondary !py-1.5 text-xs"
      }
    >
      <HelpCircle size={compact ? 16 : 14} aria-hidden="true" />
      {compact ? null : <span>{t("Replay tour")}</span>}
    </button>
  );
}

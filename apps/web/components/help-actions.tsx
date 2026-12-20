"use client";

import { Volume2 } from "lucide-react";

import { useOptionalLanguage } from "./i18n/language-provider";
import { ReplayTourButton } from "./onboarding/onboarding-tour";
import { useToast } from "./toast";

export function HelpActions() {
  const { testAlertCue } = useToast();
  const { t } = useOptionalLanguage();

  return (
    <div className="mt-3 flex flex-wrap gap-2">
      <ReplayTourButton />
      <button
        type="button"
        onClick={() => testAlertCue()}
        className="btn-secondary !py-1.5 text-xs"
        data-testid="test-voice-chime-button"
      >
        <Volume2 size={14} aria-hidden="true" />
        <span>{t("Test voice & chime")}</span>
      </button>
    </div>
  );
}

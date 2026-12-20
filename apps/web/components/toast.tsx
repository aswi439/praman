"use client";

import { AlertTriangle, CheckCircle2, Info, Volume2, VolumeX } from "lucide-react";
import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";

import { useOptionalLanguage } from "./i18n/language-provider";
import type { Locale } from "./i18n/translator";

export type ToastTone = "info" | "success" | "danger";

export const ALERT_CUES_STORAGE_KEY = "dynamism.alert_cues";

const SPEECH_LANG_MAP: Record<Locale, string> = {
  en: "en-US",
  hi: "hi-IN",
  te: "te-IN",
};

export function speechLangForLocale(locale: Locale): string {
  return SPEECH_LANG_MAP[locale] ?? "en-US";
}

export function getAlertCuesEnabled(): boolean {
  if (typeof window === "undefined") return false;
  try {
    return window.localStorage.getItem(ALERT_CUES_STORAGE_KEY) === "on";
  } catch {
    return false;
  }
}

export function setAlertCuesEnabled(enabled: boolean): void {
  if (typeof window === "undefined") return;
  try {
    window.localStorage.setItem(ALERT_CUES_STORAGE_KEY, enabled ? "on" : "off");
  } catch {
    // Ignore storage access errors in restricted browsers.
  }
}

export function playAlertChime(tone: ToastTone): boolean {
  if (typeof window === "undefined") return false;
  try {
    const AudioCtx =
      window.AudioContext || (window as unknown as { webkitAudioContext?: typeof AudioContext }).webkitAudioContext;
    if (!AudioCtx) return false;
    const ctx = new AudioCtx();
    const now = ctx.currentTime;
    const playBeep = (freq: number, startOffset: number, duration: number, type: OscillatorType) => {
      const osc = ctx.createOscillator();
      const gain = ctx.createGain();
      osc.type = type;
      osc.frequency.setValueAtTime(freq, now + startOffset);
      gain.gain.setValueAtTime(0.06, now + startOffset);
      gain.gain.exponentialRampToValueAtTime(0.001, now + startOffset + duration);
      osc.connect(gain);
      gain.connect(ctx.destination);
      osc.start(now + startOffset);
      osc.stop(now + startOffset + duration);
    };
    if (tone === "danger") {
      // Double buzzer cue for warnings/errors
      playBeep(240, 0, 0.14, "sawtooth");
      playBeep(190, 0.18, 0.16, "sawtooth");
    } else if (tone === "success") {
      // Pleasant ascending chime for success
      playBeep(523.25, 0, 0.12, "sine");
      playBeep(659.25, 0.12, 0.18, "sine");
    } else {
      playBeep(440, 0, 0.12, "sine");
    }
    window.setTimeout(() => {
      try {
        void ctx.close?.();
      } catch {
        // ignore
      }
    }, 500);
    return true;
  } catch {
    return false;
  }
}

export function speakAlertMessage(message: string, locale: Locale): boolean {
  if (typeof window === "undefined" || !message.trim()) return false;
  try {
    const synth = window.speechSynthesis;
    if (!synth || typeof synth.speak !== "function") return false;
    const Utterance = window.SpeechSynthesisUtterance;
    if (typeof Utterance !== "function") return false;
    const utterance = new Utterance(message);
    utterance.lang = speechLangForLocale(locale);
    utterance.rate = 1.0;
    try {
      synth.cancel?.();
    } catch {
      // ignore
    }
    synth.speak(utterance);
    return true;
  } catch {
    return false;
  }
}

interface Toast {
  id: number;
  message: string;
  tone: ToastTone;
}

interface ToastContextValue {
  notify: (message: string, tone?: ToastTone) => void;
  alertCuesOn: boolean;
  setAlertCuesOn: (enabled: boolean) => void;
  testAlertCue: (localeOverride?: Locale) => void;
}

const ToastContext = createContext<ToastContextValue | null>(null);

export function ToastProvider({ children }: { children: React.ReactNode }) {
  const lang = useOptionalLanguage();
  const [toasts, setToasts] = useState<Toast[]>([]);
  const [alertCuesOn, setAlertCuesState] = useState(false);

  useEffect(() => {
    setAlertCuesState(getAlertCuesEnabled());
  }, []);

  const setAlertCuesOn = useCallback((enabled: boolean) => {
    setAlertCuesState(enabled);
    setAlertCuesEnabled(enabled);
  }, []);

  const notify = useCallback(
    (message: string, tone: ToastTone = "info") => {
      const id = Date.now() + Math.random();
      setToasts((current) => [...current, { id, message, tone }]);
      if (getAlertCuesEnabled()) {
        playAlertChime(tone);
        speakAlertMessage(lang.t(message), lang.locale);
      }
      if (typeof window !== "undefined") {
        window.setTimeout(() => {
          setToasts((current) => current.filter((item) => item.id !== id));
        }, 6000);
      }
    },
    [lang],
  );

  const testAlertCue = useCallback(
    (localeOverride?: Locale) => {
      const loc = localeOverride ?? lang.locale;
      const sample =
        loc === "te"
          ? "డైనమిజం అలర్ట్ పరీక్ష విజయవంతమైంది."
          : loc === "hi"
            ? "डायनामिज़्म अलर्ट परीक्षण सफल रहा।"
            : "DYNAMISM voice and chime alert test.";
      playAlertChime("success");
      speakAlertMessage(sample, loc);
      const id = Date.now() + Math.random();
      setToasts((current) => [...current, { id, message: sample, tone: "success" }]);
      if (typeof window !== "undefined") {
        window.setTimeout(() => {
          setToasts((current) => current.filter((item) => item.id !== id));
        }, 5000);
      }
    },
    [lang.locale],
  );

  const value = useMemo(
    () => ({ notify, alertCuesOn, setAlertCuesOn, testAlertCue }),
    [notify, alertCuesOn, setAlertCuesOn, testAlertCue],
  );

  return (
    <ToastContext.Provider value={value}>
      {children}
      <div className="pointer-events-none fixed bottom-4 right-4 z-50 flex w-[calc(100vw-2rem)] max-w-sm flex-col gap-2">
        {toasts.map((toast) => {
          const isDanger = toast.tone === "danger";
          const isSuccess = toast.tone === "success";
          const Icon = isDanger ? AlertTriangle : isSuccess ? CheckCircle2 : Info;
          return (
            <div
              key={toast.id}
              role={isDanger ? "alert" : "status"}
              aria-live={isDanger ? "assertive" : "polite"}
              className={`pointer-events-auto flex items-start gap-2.5 rounded-card border-2 px-3.5 py-3 text-sm shadow-popover ${
                isDanger
                  ? "border-[var(--danger)] bg-[#fff5f5] text-[#991b1b]"
                  : isSuccess
                    ? "border-[var(--success)] bg-[#f0fdf4] text-[#14532d]"
                    : "border-[#0a0a0a] bg-[var(--bg-raised)] text-primary"
              }`}
            >
              <Icon className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
              <span className="min-w-0 flex-1 break-words leading-snug">{toast.message}</span>
            </div>
          );
        })}
      </div>
    </ToastContext.Provider>
  );
}

export function AlertCueToggle() {
  const { alertCuesOn, setAlertCuesOn, testAlertCue } = useToast();
  const label = alertCuesOn ? "Alert cues on" : "Alert cues off";
  return (
    <button
      type="button"
      onClick={() => {
        const next = !alertCuesOn;
        setAlertCuesOn(next);
        if (next) testAlertCue();
      }}
      aria-pressed={alertCuesOn}
      aria-label={label}
      title={label}
      data-testid="alert-cue-toggle"
      className={`flex h-9 w-9 shrink-0 items-center justify-center rounded-full border transition-colors focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#fb0000] ${
        alertCuesOn
          ? "border-[#fb0000] bg-[#fb0000] text-white"
          : "border-[#d4d4d8] bg-white text-secondary hover:border-[#0a0a0a] hover:bg-[#fafafa] hover:text-primary"
      }`}
    >
      {alertCuesOn ? <Volume2 size={16} aria-hidden="true" /> : <VolumeX size={16} aria-hidden="true" />}
    </button>
  );
}

export function useToast(): ToastContextValue {
  const context = useContext(ToastContext);
  if (!context) throw new Error("useToast must be used inside ToastProvider");
  return context;
}

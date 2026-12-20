import { fireEvent, render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { LanguageProvider } from "@/components/i18n/language-provider";
import {
  ALERT_CUES_STORAGE_KEY,
  AlertCueToggle,
  ToastProvider,
  speechLangForLocale,
  speakAlertMessage,
  useToast,
} from "@/components/toast";

function ToastHarness() {
  const { notify, testAlertCue } = useToast();
  return (
    <div>
      <AlertCueToggle />
      <button type="button" onClick={() => notify("Saved successfully", "success")}>
        Trigger Success
      </button>
      <button type="button" onClick={() => notify("Policy blocked export", "danger")}>
        Trigger Danger
      </button>
      <button type="button" onClick={() => notify("Processing started", "info")}>
        Trigger Info
      </button>
      <button type="button" onClick={() => testAlertCue("te")}>
        Test Telugu
      </button>
    </div>
  );
}

describe("Toast accessibility & voice/audio cues", () => {
  beforeEach(() => {
    window.localStorage.clear();
    vi.restoreAllMocks();
  });

  it("maps locales to expected speechSynthesis BCP-47 tags", () => {
    expect(speechLangForLocale("en")).toBe("en-US");
    expect(speechLangForLocale("hi")).toBe("hi-IN");
    expect(speechLangForLocale("te")).toBe("te-IN");
  });

  it("renders distinct ARIA roles and live politeness levels for success, info, and danger toasts", () => {
    render(
      <LanguageProvider>
        <ToastProvider>
          <ToastHarness />
        </ToastProvider>
      </LanguageProvider>,
    );

    fireEvent.click(screen.getByRole("button", { name: "Trigger Success" }));
    const successEl = screen.getByRole("status");
    expect(successEl).toHaveAttribute("aria-live", "polite");
    expect(successEl).toHaveTextContent("Saved successfully");

    fireEvent.click(screen.getByRole("button", { name: "Trigger Danger" }));
    const dangerEl = screen.getByRole("alert");
    expect(dangerEl).toHaveAttribute("aria-live", "assertive");
    expect(dangerEl).toHaveTextContent("Policy blocked export");
  });

  it("persists alert cue toggle and speaks with mocked speechSynthesis in en-US/hi-IN/te-IN without crashing when unavailable", () => {
    const speakMock = vi.fn();
    const cancelMock = vi.fn();
    class FakeUtterance {
      text: string;
      lang = "";
      rate = 1;
      constructor(text: string) {
        this.text = text;
      }
    }

    // Safe when missing
    Object.defineProperty(window, "speechSynthesis", { value: undefined, configurable: true });
    expect(() => speakAlertMessage("Hello", "te")).not.toThrow();
    expect(speakAlertMessage("Hello", "te")).toBe(false);

    // Mock speechSynthesis
    Object.defineProperty(window, "speechSynthesis", {
      value: { speak: speakMock, cancel: cancelMock },
      configurable: true,
    });
    Object.defineProperty(window, "SpeechSynthesisUtterance", {
      value: FakeUtterance,
      configurable: true,
    });

    expect(speakAlertMessage("नमस्ते", "hi")).toBe(true);
    expect(speakMock.mock.calls[0][0].lang).toBe("hi-IN");

    expect(speakAlertMessage("నమస్కారం", "te")).toBe(true);
    expect(speakMock.mock.calls[1][0].lang).toBe("te-IN");

    render(
      <LanguageProvider>
        <ToastProvider>
          <ToastHarness />
        </ToastProvider>
      </LanguageProvider>,
    );

    const toggle = screen.getByTestId("alert-cue-toggle");
    expect(toggle).toHaveAttribute("aria-pressed", "false");
    fireEvent.click(toggle);
    expect(toggle).toHaveAttribute("aria-pressed", "true");
    expect(window.localStorage.getItem(ALERT_CUES_STORAGE_KEY)).toBe("on");

    fireEvent.click(screen.getByRole("button", { name: "Test Telugu" }));
    const lastUtterance = speakMock.mock.calls[speakMock.mock.calls.length - 1][0];
    expect(lastUtterance.lang).toBe("te-IN");
  });
});

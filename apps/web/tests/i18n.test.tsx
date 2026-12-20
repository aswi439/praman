import React, { useState } from "react";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it } from "vitest";

import { LanguageProvider, LanguageSwitcher } from "@/components/i18n/language-provider";
import { SUPPORTED_LOCALES, translateUiText } from "@/components/i18n/translator";

function SampleHarness() {
  const [count, setCount] = useState(2);
  return (
    <div>
      <header>
        <LanguageSwitcher />
      </header>
      <h1>Workspace overview</h1>
      <button type="button" onClick={() => setCount((c) => c + 1)}>
        Awaiting ({count})
      </button>
      <input type="text" placeholder="Search pages, projects, tasks…" aria-label="Search workspace" />
      <p data-testid="dynamic-meta">SUPERVISOR · Priya Nair (EMP-104)</p>
      <p data-testid="no-translate" data-no-translate="true">
        Technical Report verbatim LLM prose
      </p>
      <code data-testid="code-block">Dashboard</code>
      <p data-testid="tech-id">trq_01MA8RCR6D6GJDM08H9WQB23TJ</p>
    </div>
  );
}

describe("trilingual i18n translator & provider", () => {
  beforeEach(() => {
    window.localStorage.clear();
    document.documentElement.lang = "en";
  });

  it("translates exact dictionary entries and dynamic UI patterns into Hindi and Telugu", () => {
    expect(translateUiText("Dashboard", "en")).toBe("Dashboard");
    expect(translateUiText("Dashboard", "hi")).toBe("डैशबोर्ड");
    expect(translateUiText("Dashboard", "te")).toBe("డ్యాష్‌బోర్డ్");

    expect(translateUiText("Awaiting (2)", "hi")).toBe("प्रतीक्षारत (2)");
    expect(translateUiText("Awaiting (2)", "te")).toBe("వేచి ఉన్నవి (2)");

    expect(translateUiText("Download PDF Output", "hi")).toBe("PDF आउटपुट डाउनलोड करें");
    expect(translateUiText("Download PDF Output", "te")).toBe("PDF అవుట్‌పుట్ డౌన్‌లోడ్ చేయండి");

    expect(translateUiText("SUPERVISOR · Priya Nair (EMP-104)", "hi")).toBe("पर्यवेक्षक · Priya Nair (EMP-104)");
    expect(translateUiText("SUPERVISOR · Priya Nair (EMP-104)", "te")).toBe("సూపర్‌వైజర్ · Priya Nair (EMP-104)");

    expect(translateUiText("Approved by Admin (admin) — direct PDF/output download unlocked.", "hi")).toContain(
      "प्रशासक (admin) द्वारा स्वीकृत",
    );
    expect(translateUiText("Approved by Admin (admin) — direct PDF/output download unlocked.", "te")).toContain(
      "అడ్మిన్ (admin) ద్వారా ఆమోదించబడింది",
    );

    // Preserves technical IDs and URLs untouched
    expect(translateUiText("trq_01MA8RCR6D6GJDM08H9WQB23TJ", "hi")).toBe("trq_01MA8RCR6D6GJDM08H9WQB23TJ");
    expect(translateUiText("http://127.0.0.1:8000", "te")).toBe("http://127.0.0.1:8000");

    // Telugu script shortLabel fix (never Devanagari "ते")
    const teMeta = SUPPORTED_LOCALES.find((loc) => loc.code === "te");
    expect(teMeta?.shortLabel).toBe("తె");

    // New Phase-2 tour, false-flag, and login labels
    expect(translateUiText("Replay tour", "hi")).toBe("टूर फिर से चलाएँ");
    expect(translateUiText("Replay tour", "te")).toBe("టూర్‌ను మళ్లీ చూడండి");
    expect(translateUiText("Mark false flag", "hi")).toBe("फ़ॉल्स फ़्लैग चिह्नित करें");
    expect(translateUiText("Mark false flag", "te")).toBe("ఫాల్స్ ఫ్లాగ్‌గా గుర్తించండి");
    expect(translateUiText("Author Portal", "te")).toBe("ఆథర్ పోర్టల్");
    expect(translateUiText("Reviewer Portal", "hi")).toBe("रिव्यूअर पोर्टल");
  });

  it("switches EN -> HI -> TE -> EN losslessly, updates attributes, and skips data-no-translate", async () => {
    render(
      <LanguageProvider>
        <SampleHarness />
      </LanguageProvider>,
    );

    expect(screen.getByRole("heading", { level: 1 }).textContent).toBe("Workspace overview");

    // Switch to Hindi
    fireEvent.click(screen.getByTestId("lang-hi"));

    await waitFor(() => {
      expect(document.documentElement.lang).toBe("hi");
      expect(window.localStorage.getItem("dynamism.locale")).toBe("hi");
      expect(screen.getByRole("heading", { level: 1 }).textContent).toBe("कार्यक्षेत्र अवलोकन");
    });

    const input = screen.getByRole("textbox");
    expect(input.getAttribute("placeholder")).toBe("पृष्ठ, प्रोजेक्ट, कार्य खोजें…");
    expect(input.getAttribute("aria-label")).toBe("कार्यक्षेत्र खोजें");
    expect(screen.getByTestId("dynamic-meta").textContent).toBe("पर्यवेक्षक · Priya Nair (EMP-104)");
    expect(screen.getByTestId("no-translate").textContent).toBe("Technical Report verbatim LLM prose");
    expect(screen.getByTestId("code-block").textContent).toBe("Dashboard");
    expect(screen.getByTestId("tech-id").textContent).toBe("trq_01MA8RCR6D6GJDM08H9WQB23TJ");

    // Verify dynamic state mutation updates inside active Hindi locale
    const awaitingBtn = screen.getByRole("button", { name: /प्रतीक्षारत/i });
    expect(awaitingBtn.textContent).toBe("प्रतीक्षारत (2)");
    fireEvent.click(awaitingBtn);
    await waitFor(() => {
      expect(awaitingBtn.textContent).toBe("प्रतीक्षारत (3)");
    });

    // Switch directly from Hindi -> Telugu without losing source English strings
    fireEvent.click(screen.getByTestId("lang-te"));
    await waitFor(() => {
      expect(document.documentElement.lang).toBe("te");
      expect(window.localStorage.getItem("dynamism.locale")).toBe("te");
      expect(screen.getByRole("heading", { level: 1 }).textContent).toBe("వర్క్‌స్పేస్ అవలోకనం");
      expect(awaitingBtn.textContent).toBe("వేచి ఉన్నవి (3)");
    });
    expect(input.getAttribute("placeholder")).toBe("పేజీలు, ప్రాజెక్ట్‌లు, పనులను శోధించండి…");

    // Switch back to English and confirm full restoration
    fireEvent.click(screen.getByTestId("lang-en"));
    await waitFor(() => {
      expect(document.documentElement.lang).toBe("en");
      expect(screen.getByRole("heading", { level: 1 }).textContent).toBe("Workspace overview");
      expect(awaitingBtn.textContent).toBe("Awaiting (3)");
      expect(input.getAttribute("placeholder")).toBe("Search pages, projects, tasks…");
    });
  });

  it("hydrates saved locale from localStorage on mount", async () => {
    window.localStorage.setItem("dynamism.locale", "te");

    render(
      <LanguageProvider>
        <SampleHarness />
      </LanguageProvider>,
    );

    await waitFor(() => {
      expect(document.documentElement.lang).toBe("te");
      expect(screen.getByRole("heading", { level: 1 }).textContent).toBe("వర్క్‌స్పేస్ అవలోకనం");
    });
  });
});

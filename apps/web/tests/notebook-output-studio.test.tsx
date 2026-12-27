import { useState } from "react";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { NotebookOutputStudio } from "@/components/create/notebook-output-studio";
import type { DeliverableEntry } from "@/lib/deliverable-types";

function makeEntry(
  id: string,
  name: string,
  familyLabel: string,
  supportedFormats: string[],
  defaultFormat: string,
): DeliverableEntry {
  return {
    id,
    name,
    family: "written",
    family_label: familyLabel,
    category: "general",
    version: "1.0.0",
    status: "active",
    purpose: `${name} purpose`,
    description: `${name} description`,
    audiences: ["MANAGEMENT", "TECHNICAL"],
    default_classification: "internal",
    sections: [],
    required_sections: [],
    supported_formats: supportedFormats,
    default_format: defaultFormat,
    renderers: {},
    renderer_status: {},
    workflow: {},
    content_schema: {},
    capability_state: "production_ready",
    selectable: true,
    operational: true,
    blocked_reason: "",
    warnings: [],
  };
}

const DELIVERABLES: DeliverableEntry[] = [
  makeEntry("writ.executive_brief", "Executive Brief", "Written deliverables", ["md", "pdf", "docx"], "md"),
  makeEntry("writ.research_summary", "Research Summary", "Written deliverables", ["md", "pdf", "docx"], "md"),
  makeEntry("writ.executive_summary_series", "Executive Summary Series", "Written deliverables", ["pdf"], "pdf"),
  makeEntry("vis.one_page_infographic", "One Page Infographic", "Visual diagrams", ["png", "pdf"], "png"),
  makeEntry("vis.timeline_infographic", "Timeline Infographic", "Visual diagrams", ["svg", "png", "pdf"], "svg"),
  makeEntry("vis.visual_abstract", "Visual Abstract", "Visual diagrams", ["png", "pdf"], "png"),
  makeEntry("writ.technical_report", "Technical Report", "Written deliverables", ["pdf", "docx"], "pdf"),
  makeEntry("writ.status_report", "Status Report", "Written deliverables", ["md", "pdf"], "md"),
  makeEntry("int.interactive_report", "Interactive Report", "Interactive web", ["html", "zip"], "html"),
  makeEntry("writ.management_memo", "Management memo", "Written deliverables", ["pdf", "docx"], "pdf"),
  makeEntry("vis.social_card", "Social card", "Visual communication", ["png", "svg"], "png"),
  makeEntry("aud.tts_narration", "Synthesised narration", "Audio", ["wav", "mp3"], "wav"),
  makeEntry("vid.explainer_video", "Explainer video", "Video", ["mp4"], "mp4"),
  makeEntry("vis.mind_map", "Mind Map", "Visual communication", ["html"], "html"),
];

function OutputStudioHarness({ onContinue = vi.fn() }: { onContinue?: () => void }) {
  const [selected, setSelected] = useState<Record<string, string[]>>({});
  const [audience, setAudience] = useState("MANAGEMENT");
  const [tone, setTone] = useState("professional");
  const [language, setLanguage] = useState("en");
  const [detailLevel, setDetailLevel] = useState("standard");
  const [style, setStyle] = useState("neutral");
  const [instructions, setInstructions] = useState("");
  const [exclusions, setExclusions] = useState("");
  const [infographicLayout, setInfographicLayout] = useState("auto");
  const [summaryLayout, setSummaryLayout] = useState("auto");
  const [summaryLanguage, setSummaryLanguage] = useState("en");
  const [audioStyle, setAudioStyle] = useState("summary");
  const [audioLength, setAudioLength] = useState("short");
  const [audioVoice, setAudioVoice] = useState("female");
  const [audioLanguage, setAudioLanguage] = useState("en");
  const [videoFormat, setVideoFormat] = useState("explainer");
  const [videoStyle, setVideoStyle] = useState("auto");
  const [videoAnimation, setVideoAnimation] = useState("calm");
  const [videoFocus, setVideoFocus] = useState("auto");
  const [videoFocusNote, setVideoFocusNote] = useState("");

  const toggleDeliverable = (entry: DeliverableEntry) => {
    setSelected((cur) => {
      const next = { ...cur };
      if (next[entry.id]) delete next[entry.id];
      else next[entry.id] = [entry.default_format];
      return next;
    });
  };

  const toggleFormat = (id: string, format: string) => {
    setSelected((cur) => {
      const existing = cur[id] ?? [];
      const next = existing.includes(format) ? existing.filter((f) => f !== format) : [...existing, format];
      return { ...cur, [id]: next.length ? next : existing };
    });
  };

  const setDeliverableFormats = (id: string, formats: string[] | null, replaceIds: string[] = []) => {
    setSelected((cur) => {
      const next = { ...cur };
      for (const removeId of replaceIds) delete next[removeId];
      if (!formats || formats.length === 0) delete next[id];
      else next[id] = formats;
      return next;
    });
  };

  return (
    <NotebookOutputStudio
      deliverables={DELIVERABLES}
      selected={selected}
      onSetDeliverableFormats={setDeliverableFormats}
      onToggleDeliverable={toggleDeliverable}
      onToggleFormat={toggleFormat}
      audience={audience}
      tone={tone}
      language={language}
      detailLevel={detailLevel}
      style={style}
      instructions={instructions}
      exclusions={exclusions}
      infographicLayout={infographicLayout}
      summaryLayout={summaryLayout}
      summaryLanguage={summaryLanguage}
      audioStyle={audioStyle}
      audioLength={audioLength}
      audioVoice={audioVoice}
      audioLanguage={audioLanguage}
      sourceCount={2}
      promptGoal="Summarise the key insights"
      options={{
        audiences: ["GENERAL_PUBLIC", "MANAGEMENT", "TECHNICAL", "EXECUTIVES"],
        tones: ["professional", "neutral", "formal"],
        languages: [
          { code: "en", label: "English" },
          { code: "ta", label: "Tamil" },
        ],
        summary_languages: [
          { code: "en", label: "English" },
          { code: "hi", label: "Hindi (हिन्दी)" },
          { code: "te", label: "Telugu (తెలుగు)" },
        ],
        detail_levels: ["brief", "standard", "detailed"],
        styles: ["neutral", "executive"],
      }}
      onUpdateField={(field, value) => {
        if (field === "audience") setAudience(value);
        if (field === "tone") setTone(value);
        if (field === "language") setLanguage(value);
        if (field === "detailLevel") setDetailLevel(value);
        if (field === "style") setStyle(value);
        if (field === "instructions") setInstructions(value);
        if (field === "exclusions") setExclusions(value);
      }}
      onChangeInfographicLayout={setInfographicLayout}
      onChangeSummaryLayout={setSummaryLayout}
      onChangeSummaryLanguage={setSummaryLanguage}
      onChangeAudioStyle={setAudioStyle}
      onChangeAudioLength={setAudioLength}
      onChangeAudioVoice={setAudioVoice}
      onChangeAudioLanguage={setAudioLanguage}
      videoFormat={videoFormat}
      videoStyle={videoStyle}
      videoAnimation={videoAnimation}
      videoFocus={videoFocus}
      videoFocusNote={videoFocusNote}
      onChangeVideoFormat={setVideoFormat}
      onChangeVideoStyle={setVideoStyle}
      onChangeVideoAnimation={setVideoAnimation}
      onChangeVideoFocus={setVideoFocus}
      onChangeVideoFocusNote={setVideoFocusNote}
      onContinueToReview={onContinue}
    />
  );
}

describe("NotebookOutputStudio", () => {
  it("renders active Summary, Infographic, Reports tiles and Soon tiles", () => {
    render(<OutputStudioHarness />);

    expect(screen.getByTestId("studio-tile-summary")).toBeTruthy();
    expect(screen.getByTestId("studio-tile-infographic")).toBeTruthy();
    expect(screen.getByTestId("studio-tile-reports")).toBeTruthy();
    expect(screen.getByText("Audio Overview")).toBeTruthy();
    expect(screen.getAllByText("Soon").length).toBeGreaterThanOrEqual(4);
  });

  it("opens Customise Infographic modal, updates format and quick chips, and saves selection", async () => {
    render(<OutputStudioHarness />);

    fireEvent.click(screen.getByTestId("studio-tile-infographic"));
    expect(screen.getByRole("dialog", { name: "Customise Infographic" })).toBeTruthy();

    fireEvent.click(screen.getByText("Timeline Visual"));
    fireEvent.click(screen.getByText("Ribbon Flow"));
    fireEvent.click(screen.getByText("+ Key Statistics"));
    fireEvent.change(screen.getByLabelText("Choose language"), { target: { value: "ta" } });
    fireEvent.click(screen.getByRole("button", { name: "Save option" }));

    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    expect(screen.getByText("Timeline Infographic")).toBeTruthy();
    expect(screen.getByText("Style: Ribbon Flow")).toBeTruthy();
    expect(screen.getAllByText("Tamil").length).toBeGreaterThanOrEqual(1);
  });

  it("configures Summary and Reports modals and advances to review on Save & continue", async () => {
    const onContinue = vi.fn();
    render(<OutputStudioHarness onContinue={onContinue} />);

    fireEvent.click(screen.getByTestId("studio-tile-summary"));
    expect(screen.getByRole("dialog", { name: "Customise Summary" })).toBeTruthy();
    fireEvent.click(screen.getByText("Research Summary"));
    fireEvent.click(screen.getByText("Executive Grid"));
    fireEvent.change(screen.getByLabelText("Choose language"), { target: { value: "hi" } });
    fireEvent.click(screen.getByRole("button", { name: "Save option" }));
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    expect(screen.getByText("Research Summary")).toBeTruthy();
    expect(screen.getByText("Style: Executive Grid")).toBeTruthy();
    expect(screen.getAllByText("Hindi (हिन्दी)").length).toBeGreaterThanOrEqual(1);

    fireEvent.click(screen.getByTestId("studio-tile-reports"));
    expect(screen.getByRole("dialog", { name: "Customise Reports" })).toBeTruthy();
    // Reports dialog stays strictly non-multilingual (no Hindi/Telugu options)
    const reportLangSelect = screen.getByLabelText("Choose language") as HTMLSelectElement;
    expect(Array.from(reportLangSelect.options).map((o) => o.value)).not.toContain("hi");
    expect(Array.from(reportLangSelect.options).map((o) => o.value)).not.toContain("te");
    fireEvent.click(screen.getByText("Technical Report"));
    fireEvent.click(screen.getByRole("button", { name: /Save & continue/i }));

    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    expect(screen.getByText("Technical Report")).toBeTruthy();
    expect(onContinue).toHaveBeenCalledTimes(1);
  });

  it("renders Email and Post studio options with Insta working and Facebook/X Soon, English-only", async () => {
    render(<OutputStudioHarness />);

    expect(screen.getByTestId("studio-tile-email")).toBeTruthy();
    expect(screen.getByTestId("studio-tile-post")).toBeTruthy();

    // Test Email option (Plain-Paper Letter, English-only)
    fireEvent.click(screen.getByTestId("studio-tile-email"));
    expect(screen.getByRole("dialog", { name: "Customise Email" })).toBeTruthy();
    expect(screen.getByText("Email & Business Letter")).toBeTruthy();
    const emailLang = screen.getByLabelText("Choose language") as HTMLSelectElement;
    expect(Array.from(emailLang.options).map((o) => o.value)).toEqual(["en"]);
    expect(emailLang.disabled).toBe(true);
    fireEvent.click(screen.getByRole("button", { name: "Save option" }));
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    expect(screen.getByText("Plain-Paper Letter · English")).toBeTruthy();

    // Test Post option (Insta working, Facebook/X disabled Soon, English-only)
    fireEvent.click(screen.getByTestId("studio-tile-post"));
    const postDialog = screen.getByRole("dialog", { name: "Customise Post" });
    expect(postDialog).toBeTruthy();
    const fbBtn = within(postDialog).getByRole("button", { name: /Facebook/i }) as HTMLButtonElement;
    const xBtn = within(postDialog).getByRole("button", { name: /^X\b/i }) as HTMLButtonElement;
    expect(fbBtn.disabled).toBe(true);
    expect(xBtn.disabled).toBe(true);
    const postLang = within(postDialog).getByLabelText("Choose language") as HTMLSelectElement;
    expect(Array.from(postLang.options).map((o) => o.value)).toEqual(["en"]);
    expect(postLang.disabled).toBe(true);
    fireEvent.click(within(postDialog).getByRole("button", { name: "Save option" }));
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    expect(screen.getByText("Insta · Pill Guide · English")).toBeTruthy();
  });

  it("configures the video overview format, visual style, focus and length", async () => {
    render(<OutputStudioHarness />);

    fireEvent.click(screen.getByTestId("studio-tile-video"));
    const dialog = screen.getByRole("dialog", { name: "Customise Video" });
    expect(within(dialog).getByRole("button", { name: "Visual style Auto-select" })).toBeTruthy();
    expect(within(dialog).getByRole("button", { name: /Explainer/ })).toBeTruthy();
    fireEvent.click(within(dialog).getByRole("button", { name: /^Cinematic A rich/ }));
    fireEvent.click(within(dialog).getByRole("button", { name: "Visual style Kawaii" }));
    fireEvent.click(within(dialog).getByRole("button", { name: /Customised topic/ }));
    fireEvent.change(within(dialog).getByLabelText("Customised topic"), {
      target: { value: "Explain the aerosol chemistry in detail" },
    });
    fireEvent.change(within(dialog).getByLabelText("Video length"), { target: { value: "middle" } });
    fireEvent.click(within(dialog).getByRole("button", { name: "Save option" }));
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    expect(screen.getByText(/Cinematic · Kawaii/)).toBeTruthy();
  });

  it("configures the interactive mind map depth and focus", async () => {
    render(<OutputStudioHarness />);

    fireEvent.click(screen.getByTestId("studio-tile-mind_map"));
    const dialog = screen.getByRole("dialog", { name: "Customise Mind Map" });
    expect(within(dialog).getByText("Interactive concept tree")).toBeTruthy();
    fireEvent.click(within(dialog).getByRole("button", { name: /Detailed/ }));
    fireEvent.click(within(dialog).getByRole("button", { name: "+ Key Themes" }));
    fireEvent.click(within(dialog).getByRole("button", { name: "Save option" }));
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());

    expect(screen.getByText(/Interactive · Detailed/)).toBeTruthy();
  });

  it("configures audio narration with style, length, voice and language", async () => {
    render(<OutputStudioHarness />);

    fireEvent.click(screen.getByTestId("studio-tile-audio"));
    const dialog = screen.getByRole("dialog", { name: "Customise Audio" });
    expect(dialog).toBeTruthy();
    expect(within(dialog).getByText("Audio narration")).toBeTruthy();

    // Length is shown for Summary and hidden for Story.
    expect(within(dialog).getByLabelText("Audio length")).toBeTruthy();
    fireEvent.change(within(dialog).getByLabelText("Audio length"), { target: { value: "middle" } });
    fireEvent.change(within(dialog).getByLabelText("Voice"), { target: { value: "male" } });
    fireEvent.change(within(dialog).getByLabelText("Audio language"), { target: { value: "hi" } });
    fireEvent.click(within(dialog).getByRole("button", { name: /^Story \(full narration/ }));
    expect(within(dialog).queryByLabelText("Audio length")).toBeNull();
    fireEvent.click(within(dialog).getByRole("button", { name: "Save option" }));
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());

    expect(screen.getByText(/Story · full narration/)).toBeTruthy();
    expect(screen.getByText("Male")).toBeTruthy();
    expect(screen.getByText("Hindi (हिन्दी)")).toBeTruthy();
  });
});

import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { useState } from "react";

const { uploadFileMock } = vi.hoisted(() => ({
  uploadFileMock: vi.fn(),
}));

vi.mock("@/lib/api", () => ({
  API_BASE: "/api/v1",
  ApiError: class ApiError extends Error {
    code = "UPLOAD_FAILED";
    status = 500;
  },
  api: {
    uploadFile: uploadFileMock,
  },
}));

import { NotebookSourceStudio } from "@/components/create/notebook-source-studio";
import type { StoredFile, UrlCheck } from "@/lib/types";

function StudioHarness({
  onContinue = vi.fn(),
  onAddUrlResult = { ok: true, submitted_url: "https://example.com/brief", host: "example.com" } as UrlCheck,
}: {
  onContinue?: () => void;
  onAddUrlResult?: UrlCheck;
}) {
  const [projectId, setProjectId] = useState("proj-1");
  const [newProjectName, setNewProjectName] = useState("");
  const [files, setFiles] = useState<StoredFile[]>([]);
  const [urls, setUrls] = useState<string[]>([]);
  const [urlInput, setUrlInput] = useState("");
  const [urlChecks, setUrlChecks] = useState<Record<string, UrlCheck | "checking">>({});
  const [sourceText, setSourceText] = useState("");
  const [title, setTitle] = useState("");
  const [prompt, setPrompt] = useState("");
  const [objective, setObjective] = useState("");

  return (
    <NotebookSourceStudio
      projects={[{ id: "proj-1", name: "praman", description: "", status: "ACTIVE", created_at: "2026-12-19T00:00:00Z", updated_at: "2026-12-19T00:00:00Z" }]}
      projectId={projectId}
      onProjectChange={setProjectId}
      newProjectName={newProjectName}
      onNewProjectNameChange={setNewProjectName}
      onCreateProject={vi.fn()}
      files={files}
      onAddStoredFile={(stored) => setFiles((cur) => [stored, ...cur])}
      onRemoveFile={(sha) => setFiles((cur) => cur.filter((f) => f.sha256 !== sha))}
      urls={urls}
      urlInput={urlInput}
      onUrlInputChange={setUrlInput}
      urlChecks={urlChecks}
      onAddUrl={async () => {
        const value = urlInput.trim();
        setUrls((cur) => [value, ...cur]);
        setUrlInput("");
        setUrlChecks((cur) => ({ ...cur, [value]: onAddUrlResult }));
        return { url: value, ok: onAddUrlResult.ok };
      }}
      onRetryUrl={vi.fn()}
      onRemoveUrl={(u) => setUrls((cur) => cur.filter((item) => item !== u))}
      sourceText={sourceText}
      onSourceTextChange={setSourceText}
      title={title}
      onTitleChange={setTitle}
      prompt={prompt}
      onPromptChange={setPrompt}
      objective={objective}
      onObjectiveChange={setObjective}
      canContinue={files.length > 0 || urls.length > 0 || sourceText.trim().length > 0}
      onContinue={onContinue}
      onError={vi.fn()}
      onNotify={vi.fn()}
    />
  );
}

describe("NotebookSourceStudio", () => {
  beforeEach(() => {
    uploadFileMock.mockReset();
    Object.defineProperty(window, "matchMedia", {
      writable: true,
      value: vi.fn().mockImplementation((query: string) => ({
        matches: query.includes("prefers-reduced-motion"),
        media: query,
        onchange: null,
        addListener: vi.fn(),
        removeListener: vi.fn(),
        addEventListener: vi.fn(),
        removeEventListener: vi.fn(),
        dispatchEvent: vi.fn(),
      })),
    });
  });

  it("uploads a file through the cloud pipeline and lists it under project sources", async () => {
    uploadFileMock.mockImplementation(async (file: File) => ({
      sha256: "abc123",
      filename: file.name,
      mime_type: file.type || "application/pdf",
      size_bytes: file.size || 2048,
    }));

    const { container } = render(<StudioHarness />);
    const input = container.querySelector('input[type="file"]') as HTMLInputElement;
    const testFile = new File(["hello"], "architecture-brief.pdf", { type: "application/pdf" });

    fireEvent.change(input, { target: { files: [testFile] } });

    await waitFor(() => {
      expect(uploadFileMock).toHaveBeenCalledTimes(1);
    });

    await waitFor(
      () => {
        expect(screen.getByText("architecture-brief.pdf")).toBeInTheDocument();
        expect(screen.getByText("1 source")).toBeInTheDocument();
      },
      { timeout: 4000 },
    );
    const sourcesHeading = screen.getByRole("heading", { name: /Sources in praman/i });
    const goalPrompt = screen.getByLabelText(/Goal or prompt/i);
    expect(sourcesHeading.compareDocumentPosition(goalPrompt) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
  });

  it("supports NotebookLM tabs for Website URL and Copied text and docks them below", async () => {
    const onContinue = vi.fn();
    render(<StudioHarness onContinue={onContinue} />);

    fireEvent.click(screen.getByRole("tab", { name: /Website URL/i }));
    const urlField = screen.getByLabelText(/Add website or article URL/i);
    fireEvent.change(urlField, { target: { value: "https://example.com/brief" } });
    fireEvent.click(screen.getByRole("button", { name: /Add URL/i }));

    await waitFor(() => {
      expect(screen.getByText("example.com")).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole("tab", { name: /Copied text/i }));
    const textField = screen.getByLabelText(/Paste copied source text/i);
    fireEvent.change(textField, { target: { value: "Architecture notes for DYNAMISM local execution." } });
    fireEvent.click(screen.getByRole("button", { name: /Add text to sources/i }));

    const continueBtn = await waitFor(() => {
      expect(screen.getByText("2 sources")).toBeInTheDocument();
      return screen.getByRole("button", { name: /Continue to Goal & Output/i });
    });
    fireEvent.click(continueBtn);
    expect(onContinue).toHaveBeenCalledTimes(1);
  });

  it("surfaces a Retry action when an upload fails", async () => {
    uploadFileMock.mockRejectedValueOnce(new Error("Network dropped"));
    uploadFileMock.mockResolvedValueOnce({
      sha256: "retry-sha",
      filename: "brief.pdf",
      mime_type: "application/pdf",
      size_bytes: 1024,
    });

    const { container } = render(<StudioHarness />);
    const input = container.querySelector('input[type="file"]') as HTMLInputElement;
    const testFile = new File(["pdf"], "brief.pdf", { type: "application/pdf" });

    fireEvent.change(input, { target: { files: [testFile] } });

    const retryButton = await screen.findByRole("button", { name: /Retry/i }, { timeout: 4000 });
    fireEvent.click(retryButton);

    await waitFor(() => {
      expect(uploadFileMock).toHaveBeenCalledTimes(2);
    });
    await waitFor(
      () => {
        expect(screen.getByText("brief.pdf")).toBeInTheDocument();
        expect(screen.getByText("1 source")).toBeInTheDocument();
      },
      { timeout: 4000 },
    );
  });
});

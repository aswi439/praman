import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { AskDynamismProvider } from "@/components/assistant/ask-dynamism";
import { GradientASCII } from "@/components/ui/gradient-ascii";
import { api } from "@/lib/api";

vi.mock("next/navigation", () => ({
  usePathname: () => "/dashboard",
  useRouter: () => ({ push: vi.fn(), replace: vi.fn() }),
}));

vi.mock("@/components/ui/shader-svg", () => ({
  MeshGradientSVG: () => <div data-testid="mascot-svg" />,
}));

vi.mock("@/lib/api", () => ({
  ApiError: class extends Error {
    status: number;
    constructor(message: string, status = 500) {
      super(message);
      this.status = status;
    }
  },
  api: {
    listConversations: vi.fn(),
    getConversation: vi.fn(),
    createConversation: vi.fn(),
  },
  streamAssistantMessage: vi.fn(),
}));

describe("GradientASCII", () => {
  it("renders cleanly without WebGL2 in headless test environments", () => {
    const { container } = render(
      <GradientASCII colors={["#1f0505", "#fb0000"]} shape="rise" className="custom-ascii" />,
    );
    const root = container.querySelector(".gradient-ascii-container");
    const canvas = container.querySelector("canvas.gradient-ascii-canvas");
    expect(root).not.toBeNull();
    expect(root).toHaveClass("custom-ascii");
    expect(canvas).not.toBeNull();
  });
});

describe("AskDynamism chat redesign", () => {
  beforeEach(() => {
    window.localStorage.clear();
    Element.prototype.scrollTo = vi.fn();
    vi.mocked(api.listConversations).mockResolvedValue({
      items: [
        {
          id: "conv_1",
          title: "Test conversation",
          status: "active",
          message_count: 2,
          updated_at: "2026-12-20T00:00:00Z",
          created_at: "2026-12-20T00:00:00Z",
        },
      ],
    });
    vi.mocked(api.getConversation).mockResolvedValue({
      id: "conv_1",
      title: "Test conversation",
      status: "active",
      message_count: 2,
      updated_at: "2026-12-20T00:00:00Z",
      created_at: "2026-12-20T00:00:00Z",
      messages: [
        {
          id: "msg_user",
          seq: 1,
          role: "user",
          content: "[Context: Home workspace, page /dashboard]\nSummarize my latest transformation.",
          provider: "user",
          is_mock: false,
          created_at: "2026-12-20T00:00:01Z",
        },
        {
          id: "msg_assistant",
          seq: 2,
          role: "assistant",
          content: "DYNAMISM generates evidence-controlled deliverables locally.",
          provider: "local",
          is_mock: false,
          created_at: "2026-12-20T00:00:02Z",
        },
      ],
    });
  });

  it("styles user messages red, assistant replies white, and confines black/ASCII smudge animation to the bottom 25%", async () => {
    const { container } = render(
      <AskDynamismProvider>
        <div>workspace</div>
      </AskDynamismProvider>,
    );

    const launcher = screen.getByRole("button", { name: "Ask DYNAMISM" });
    fireEvent.click(launcher);

    await waitFor(() => {
      expect(screen.getByText("Summarize my latest transformation.")).toBeInTheDocument();
      expect(screen.getByText("DYNAMISM generates evidence-controlled deliverables locally.")).toBeInTheDocument();
    });

    const userBubble = container.querySelector('[data-role="user"]');
    const assistantBubble = container.querySelector('[data-role="assistant"]');
    const backdrop = screen.getByTestId("chat-lower-backdrop");
    const asciiCanvas = backdrop.querySelector("canvas.gradient-ascii-canvas");

    expect(userBubble).toHaveClass("bg-[#fb0000]", "text-white");
    expect(assistantBubble).toHaveClass("bg-white", "text-[#0a0a0a]");
    expect(backdrop).toHaveClass("bottom-0", "h-[25%]", "pointer-events-none");
    expect(asciiCanvas).not.toBeNull();
  });
});

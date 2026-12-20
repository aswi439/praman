import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import AdminSupervisorHubPage from "@/app/supervisor/page";
import LoginPage from "@/app/login/page";
import SupervisorPortalDashboardPage from "@/app/supervisor-portal/page";
import SupervisorTransformationResultPage from "@/app/supervisor-portal/transformations/[id]/page";
import { AppShell } from "@/components/app-shell";
import { AuthProvider } from "@/components/auth/auth-provider";
import { ToastProvider } from "@/components/toast";
import { workspacesForRole } from "@/components/workspace-nav";
import { api } from "@/lib/api";
import type { ArtifactEntry } from "@/lib/deliverable-types";

const mockReplace = vi.fn();

vi.mock("next/navigation", () => ({
  usePathname: () => "/supervisor-portal",
  useParams: () => ({ id: "trq_sup_1" }),
  useRouter: () => ({ push: vi.fn(), replace: mockReplace }),
}));

vi.mock("@/components/assistant/ask-dynamism", () => ({
  useAskDynamism: () => ({ open: false, setOpen: vi.fn() }),
}));

vi.mock("@/components/ui/glass-folder-cards", () => ({
  default: ({ label, meta }: { label?: string; meta?: string }) => (
    <div data-testid="glass-folder-card">
      <span>{label}</span>
      <span>{meta}</span>
    </div>
  ),
  hashString: (s: string) => s.length,
}));

vi.mock("@/lib/api", () => ({
  API_BASE: "http://127.0.0.1:8000/api/v1",
  getSessionHeaders: () => ({}),
  getSessionToken: () => null,
  setSessionToken: vi.fn(),
  ApiError: class extends Error {
    status: number;
    constructor(message: string, status = 500) {
      super(message);
      this.status = status;
    }
  },
  api: {
    health: vi.fn(),
    authMe: vi.fn(),
    authLogin: vi.fn(),
    authLogout: vi.fn(),
    reviewQueue: vi.fn(),
    metrics: vi.fn(),
    listSupervisors: vi.fn(),
    createSupervisor: vi.fn(),
    updateSupervisor: vi.fn(),
    listProjects: vi.fn(),
    listTasks: vi.fn(),
    listArtifacts: vi.fn(),
    listSupervisorReviews: vi.fn(),
    createSupervisorReview: vi.fn(),
    getTransformation: vi.fn(),
    transformationArtifacts: vi.fn(),
    previewArtifact: vi.fn(),
    downloadExportFile: vi.fn(),
  },
}));

function makeArtifact(overrides: Partial<ArtifactEntry> = {}): ArtifactEntry {
  return {
    id: "art_1",
    artifact_id: "art_1",
    project_id: "prj_1",
    task_id: "tsk_1",
    transformation_id: "trq_sup_1",
    output_id: "out_1",
    deliverable_id: "executive_summary",
    deliverable_version: "1.0",
    format: "pdf",
    filename: "executive-summary.pdf",
    mime_type: "application/pdf",
    content_sha256: "abc123",
    size_bytes: 24576,
    renderer_id: "reportlab_pdf",
    renderer_version: "1.0",
    template_id: "executive_summary",
    version: 1,
    content_version_id: "ver_1",
    status: "GENERATED",
    is_mock: false,
    security_status: "REQUIRE_HUMAN_REVIEW",
    security: {
      outcome: "REQUIRE_HUMAN_REVIEW",
      release_blocked: true,
      review_reasons: ["Confidential customer identifiers detected."],
    },
    validation: { valid: true },
    supervisor_assessment: {
      needs_admin_review: true,
      admin_approved: false,
      supervisor_can_download: false,
      security_outcome: "REQUIRE_HUMAN_REVIEW",
      reasons: ["Confidential customer identifiers detected."],
    },
    created_at: "2026-12-20T01:00:05Z",
    ...overrides,
  };
}

describe("RBAC Navigation & Login", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    const okComponent = { available: true, status: "ok" as const, latency_ms: 1, detail: "ok" };
    vi.mocked(api.health).mockResolvedValue({
      status: "ok",
      application: "available",
      version: "0.2.0",
      phase: "12",
      components: {
        database: okComponent,
        storage: okComponent,
        worker: okComponent,
        models: okComponent,
      },
      note: "healthy",
    });
  });

  it("includes 09 Supervisor and 10 Control Center for admins, but omits both for supervisors", () => {
    const adminNav = workspacesForRole("admin");
    expect(adminNav.some((w) => w.id === "supervisor" && w.href === "/supervisor" && w.number === "09")).toBe(true);
    expect(adminNav.some((w) => w.id === "control" && w.number === "10")).toBe(true);

    const supNav = workspacesForRole("supervisor");
    expect(supNav.some((w) => w.id === "supervisor")).toBe(false);
    expect(supNav.some((w) => w.id === "control")).toBe(false);
    expect(supNav.find((w) => w.id === "home")?.href).toBe("/supervisor-portal");
    expect(supNav.find((w) => w.id === "create")?.href).toBe("/supervisor-portal/create");

    const authorNav = workspacesForRole("author");
    expect(authorNav.some((w) => w.id === "supervisor")).toBe(false);
    expect(authorNav.some((w) => w.id === "control")).toBe(false);
    expect(authorNav.find((w) => w.id === "home")?.href).toBe("/supervisor-portal");

    const reviewerNav = workspacesForRole("reviewer");
    expect(reviewerNav.some((w) => w.id === "supervisor")).toBe(false);
    expect(reviewerNav.find((w) => w.id === "home")?.href).toBe("/review");
    const reviewGroup = reviewerNav.find((w) => w.id === "control");
    expect(reviewGroup?.children.some((c) => c.href === "/review")).toBe(true);
    expect(reviewGroup?.children.some((c) => c.href === "/audit")).toBe(false);
    expect(reviewGroup?.children.some((c) => c.href === "/settings")).toBe(false);
  });

  it("renders separate Admin Portal, Supervisor Portal, Author Portal, and Reviewer Portal login cards", async () => {
    render(
      <ToastProvider>
        <LoginPage />
      </ToastProvider>,
    );

    expect(screen.getByRole("heading", { name: /Admin Portal/i })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: /Supervisor Portal/i })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: /Author Portal/i })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: /Reviewer Portal/i })).toBeInTheDocument();

    await waitFor(() => {
      expect(screen.getByText(/LOCAL API ONLINE/i)).toBeInTheDocument();
    });

    vi.mocked(api.authLogin).mockResolvedValueOnce({
      authenticated: true,
      token: "tok_admin",
      user: {
        id: "acc_admin",
        role: "admin",
        name: "System Administrator",
        emp_id: "ADMIN-001",
        user_id: "admin",
        status: "active",
        created_by: "system",
        created_at: null,
        updated_at: null,
        last_login_at: null,
      },
    });

    fireEvent.change(screen.getByLabelText("Admin User ID"), { target: { value: "admin" } });
    fireEvent.change(screen.getByPlaceholderText("Enter admin password"), { target: { value: "admin123" } });
    fireEvent.click(screen.getByRole("button", { name: /Sign in to Admin Portal/i }));

    await waitFor(() => {
      expect(api.authLogin).toHaveBeenCalledWith({
        user_id: "admin",
        password: "admin123",
        expected_role: "admin",
      });
      expect(mockReplace).toHaveBeenCalledWith("/dashboard");
    });

    vi.mocked(api.authLogin).mockResolvedValueOnce({
      authenticated: true,
      token: "tok_reviewer",
      user: {
        id: "acc_rev",
        role: "reviewer",
        name: "Quality Reviewer",
        emp_id: "REV-001",
        user_id: "reviewer",
        status: "active",
        created_by: "system",
        created_at: null,
        updated_at: null,
        last_login_at: null,
      },
    });
    fireEvent.change(screen.getByPlaceholderText("Enter reviewer password"), { target: { value: "reviewer123" } });
    fireEvent.click(screen.getByRole("button", { name: /Sign in to Reviewer Portal/i }));

    await waitFor(() => {
      expect(api.authLogin).toHaveBeenCalledWith({
        user_id: "reviewer",
        password: "reviewer123",
        expected_role: "reviewer",
      });
      expect(mockReplace).toHaveBeenCalledWith("/review");
    });
  });
});

describe("Admin Supervisor Hub & Supervisor Portal Dashboard", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.mocked(api.listProjects).mockResolvedValue({
      items: [
        { id: "prj_1", name: "Audit Alpha", description: "Q4 compliance", status: "active", created_at: "2026-12-20T00:00:00Z", updated_at: "2026-12-20T00:00:00Z" },
        { id: "prj_2", name: "Launch Briefs", description: "Product", status: "active", created_at: "2026-12-20T00:00:00Z", updated_at: "2026-12-20T00:00:00Z" },
      ],
      next_cursor: null,
    });
    vi.mocked(api.listTasks).mockResolvedValue({ items: [] });
    vi.mocked(api.listArtifacts).mockResolvedValue({ items: [], count: 0, note: "" });
    vi.mocked(api.listSupervisorReviews).mockResolvedValue({
      items: [
        {
          id: "srr_1",
          project_id: "prj_1",
          project_name: "Audit Alpha",
          task_id: "tsk_1",
          transformation_id: "trq_sup_1",
          transformation_status: "SUCCEEDED",
          version_id: "ver_1",
          artifact_id: "art_1",
          deliverable_name: "Executive Summary",
          output_format: "pdf",
          supervisor_account_id: "acc_sup_1",
          supervisor_name: "Priya Nair",
          supervisor_emp_id: "EMP-104",
          supervisor_user_id: "priya_sup",
          status: "PENDING",
          security_outcome: "REQUIRE_HUMAN_REVIEW",
          security_reasons: ["Confidential customer identifiers detected."],
          request_note: "Need PDF for quarterly audit review.",
          decision_note: "",
          decided_by: null,
          decided_at: null,
          created_at: "2026-12-20T01:00:00Z",
          updated_at: "2026-12-20T01:00:00Z",
        },
      ],
      count: 1,
    });
    vi.mocked(api.listSupervisors).mockResolvedValue({
      items: [
        {
          id: "acc_sup_1",
          role: "supervisor",
          name: "Priya Nair",
          emp_id: "EMP-104",
          user_id: "priya_sup",
          status: "active",
          created_by: "admin",
          created_at: "2026-12-20T00:00:00Z",
          updated_at: "2026-12-20T00:00:00Z",
          last_login_at: null,
          review_counts: { total: 1, pending: 1, approved: 0, rejected: 0 },
        },
      ],
      count: 1,
    });
  });

  it("renders Admin /supervisor hub with single-row project folders, awaiting reviews link, and add supervisor form", async () => {
    render(
      <ToastProvider>
        <AdminSupervisorHubPage />
      </ToastProvider>,
    );

    await waitFor(() => {
      expect(screen.getByTestId("project-folders-single-row")).toBeInTheDocument();
    });
    expect(screen.getByTestId("project-folders-single-row")).toHaveClass("flex-nowrap");
    expect(screen.getAllByTestId("glass-folder-card")).toHaveLength(2);

    const reviewLink = screen.getByRole("link", { name: /Executive Summary/i });
    expect(reviewLink).toHaveAttribute("href", "/supervisor/tasks/srr_1");
    expect(screen.getByText(/EMP-104 \(@priya_sup\)/i)).toBeInTheDocument();

    vi.mocked(api.createSupervisor).mockResolvedValueOnce({
      supervisor: {
        id: "acc_sup_2",
        role: "supervisor",
        name: "Rohan Das",
        emp_id: "EMP-209",
        user_id: "rohan_sup",
        status: "active",
        created_by: "admin",
        created_at: "2026-12-20T02:00:00Z",
        updated_at: "2026-12-20T02:00:00Z",
        last_login_at: null,
        review_counts: { total: 0, pending: 0, approved: 0, rejected: 0 },
      },
    });

    fireEvent.change(screen.getByLabelText("Supervisor Name"), { target: { value: "Rohan Das" } });
    fireEvent.change(screen.getByLabelText("Employee ID (Emp ID)"), { target: { value: "EMP-209" } });
    fireEvent.change(screen.getByLabelText("Login User ID"), { target: { value: "rohan_sup" } });
    fireEvent.change(screen.getByLabelText("Password"), { target: { value: "pass1234" } });
    fireEvent.click(screen.getByRole("button", { name: /Create Supervisor Account/i }));

    await waitFor(() => {
      expect(api.createSupervisor).toHaveBeenCalledWith({
        name: "Rohan Das",
        emp_id: "EMP-209",
        user_id: "rohan_sup",
        password: "pass1234",
      });
    });
  });

  it("renders Supervisor /supervisor-portal dashboard with Hero box, single-row project folders, and awaiting reviews", async () => {
    render(
      <ToastProvider>
        <SupervisorPortalDashboardPage />
      </ToastProvider>,
    );

    await waitFor(() => {
      expect(screen.getByTestId("project-folders-single-row")).toBeInTheDocument();
    });
    expect(screen.getByText(/Turn source material into/i)).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: /Project Folders/i })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: /Awaiting Reviews/i })).toBeInTheDocument();
  });
});

describe("Supervisor Security Gate & Admin Review Unlock", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    global.fetch = vi.fn().mockResolvedValue(new Response(new Blob(["%PDF-1.4"]), { status: 200 }));
    if (!URL.createObjectURL) URL.createObjectURL = vi.fn(() => "blob:mock-pdf");
    if (!URL.revokeObjectURL) URL.revokeObjectURL = vi.fn();
  });

  it("locks PDF export when flagged and exposes Send to Admin for Review, then unlocks download after Admin approval", async () => {
    vi.mocked(api.getTransformation).mockResolvedValueOnce({
      id: "trq_sup_1",
      project_id: "prj_1",
      task_id: "tsk_1",
      conversation_id: null,
      workflow_id: "wf_1",
      workflow_status: "SUCCEEDED",
      request_text: "Summarize board packet",
      config: { audience: "MANAGEMENT" },
      deliverable_ids: ["executive_summary"],
      formats: { executive_summary: ["pdf"] },
      status: "SUCCEEDED",
      timeline: [],
      timings: {},
      warnings: [],
      source_refs: { source_count: 1 },
      error_code: null,
      error_detail: null,
      output_count: 1,
      artifact_count: 1,
      supervisor_review: null,
      created_at: "2026-12-20T01:00:00Z",
      started_at: "2026-12-20T01:00:01Z",
      finished_at: "2026-12-20T01:00:05Z",
    });
    vi.mocked(api.transformationArtifacts).mockResolvedValueOnce({
      items: [makeArtifact()],
      count: 1,
      note: "",
    });

    const { rerender } = render(
      <ToastProvider>
        <SupervisorTransformationResultPage />
      </ToastProvider>,
    );

    await waitFor(() => {
      expect(screen.getByText(/Locked · Admin Approval Required/i)).toBeInTheDocument();
    });
    expect(screen.queryByRole("button", { name: /Download PDF Output/i })).toBeNull();
    expect(screen.getByRole("button", { name: /Send to Admin for Review/i })).toBeInTheDocument();

    vi.mocked(api.createSupervisorReview).mockResolvedValueOnce({
      request: {
        id: "srr_1",
        project_id: "prj_1",
        project_name: "Audit Alpha",
        task_id: "tsk_1",
        transformation_id: "trq_sup_1",
        transformation_status: "SUCCEEDED",
        version_id: "ver_1",
        artifact_id: "art_1",
        deliverable_name: "Executive Summary",
        output_format: "pdf",
        supervisor_account_id: "acc_sup_1",
        supervisor_name: "Priya Nair",
        supervisor_emp_id: "EMP-104",
        supervisor_user_id: "priya_sup",
        status: "PENDING",
        security_outcome: "REQUIRE_HUMAN_REVIEW",
        security_reasons: ["Confidential customer identifiers detected."],
        request_note: "",
        decision_note: "",
        decided_by: null,
        decided_at: null,
        created_at: "2026-12-20T01:01:00Z",
        updated_at: "2026-12-20T01:01:00Z",
      },
    });
    vi.mocked(api.getTransformation).mockResolvedValue({
      id: "trq_sup_1",
      project_id: "prj_1",
      task_id: "tsk_1",
      conversation_id: null,
      workflow_id: "wf_1",
      workflow_status: "SUCCEEDED",
      request_text: "Summarize board packet",
      config: { audience: "MANAGEMENT" },
      deliverable_ids: ["executive_summary"],
      formats: { executive_summary: ["pdf"] },
      status: "SUCCEEDED",
      timeline: [],
      timings: {},
      warnings: [],
      source_refs: { source_count: 1 },
      error_code: null,
      error_detail: null,
      output_count: 1,
      artifact_count: 1,
      supervisor_review: {
        id: "srr_1",
        status: "APPROVED",
        decision_note: "Cleared for internal distribution.",
        decided_by: "admin",
        decided_at: "2026-12-20T01:02:00Z",
        security_reasons: ["Confidential customer identifiers detected."],
      },
      created_at: "2026-12-20T01:00:00Z",
      started_at: "2026-12-20T01:00:01Z",
      finished_at: "2026-12-20T01:00:05Z",
    });
    vi.mocked(api.transformationArtifacts).mockResolvedValue({
      items: [
        makeArtifact({
          supervisor_assessment: {
            needs_admin_review: true,
            admin_approved: true,
            supervisor_can_download: true,
            security_outcome: "REQUIRE_HUMAN_REVIEW",
            reasons: ["Confidential customer identifiers detected."],
          },
        }),
      ],
      count: 1,
      note: "",
    });

    fireEvent.click(screen.getByRole("button", { name: /Send to Admin for Review/i }));

    await waitFor(() => {
      expect(api.createSupervisorReview).toHaveBeenCalledTimes(1);
    });

    rerender(
      <ToastProvider>
        <SupervisorTransformationResultPage />
      </ToastProvider>,
    );

    await waitFor(() => {
      expect(screen.getByRole("button", { name: /Download PDF Output/i })).toBeInTheDocument();
    });
  });

  it("always shows Log out in the header and sidebar when authenticated and routes to /login immediately on click", async () => {
    window.matchMedia = vi.fn().mockImplementation((query: string) => ({
      matches: query.includes("1024"),
      media: query,
      onchange: null,
      addListener: vi.fn(),
      removeListener: vi.fn(),
      addEventListener: vi.fn(),
      removeEventListener: vi.fn(),
      dispatchEvent: vi.fn(),
    }));
    vi.mocked(api.authMe).mockResolvedValue({
      authenticated: true,
      user: {
        id: "acc_sup_1",
        role: "supervisor",
        name: "Priya Nair",
        emp_id: "EMP-104",
        user_id: "priya_sup",
        status: "active",
        created_by: "admin",
        created_at: null,
        updated_at: null,
        last_login_at: null,
      },
    });
    vi.mocked(api.authLogout).mockResolvedValue(undefined);
    vi.mocked(api.listSupervisorReviews).mockResolvedValue({ items: [], count: 0 });
    vi.mocked(api.metrics).mockResolvedValue({
      requests: { window_hours: 24, request_count: 0, p50_ms: null, p95_ms: null, max_ms: null, server_error_rate: 0, client_error_rate: 0 },
      stages: {},
      window_hours: 24,
      note: "",
    });

    render(
      <ToastProvider>
        <AuthProvider>
          <AppShell>
            <div>Portal Content</div>
          </AppShell>
        </AuthProvider>
      </ToastProvider>,
    );

    await waitFor(() => {
      expect(screen.getAllByRole("button", { name: /Log out|Sign out/i }).length).toBeGreaterThanOrEqual(2);
    });
    expect(screen.getByText(/SUPERVISOR · @priya_sup/i)).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Sign out" }));
    expect(mockReplace).toHaveBeenCalledWith("/login");
  });
});

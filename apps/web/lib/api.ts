import type {
  CesBuildResult,
  CesClaim,
  CesClaimDetail,
  CesClaimStatus,
  CesContradiction,
  CesEntity,
  CesEvidence,
  CesRevision,
  CesSummary,
} from "./ces-types";
import type {
  AgentEntry,
  AgentExecution,
  AgentSkillSuggestion,
  SkillEntry,
  ToolEntry,
} from "./agent-types";
import type { Workflow, WorkflowCheckpoint, WorkflowResult, WorkflowTask } from "./workflow-types";
import type {
  ArtifactEntry,
  ArtifactPreview,
  DeliverableEntry,
  DeliverableListResponse,
  DeliverableMeta,
  TransformationRequest,
} from "./deliverable-types";
import type {
  ActivityEntry,
  CompareResult,
  ExportJob,
  ReviewComment,
  ReviewQueueResponse,
  ReviewWorkspaceResponse,
} from "./review-types";
import type { ConversionRecord, OrgStyleGuide } from "./types";
import type {
  AuthUser,
  Capabilities,
  Conversation,
  Health,
  HardwareProfile,
  IngestionSource,
  IngestionSummary,
  Message,
  MetricsSummary,
  ModelsResponse,
  ModelEntry,
  RouterMetrics,
  RouterRequestEntry,
  Project,
  Registries,
  SendMessageResult,
  SourceContent,
  SourceObservations,
  StoredFile,
  SupervisorReviewDetail,
  SupervisorReviewRequest,
  Task,
  TaskUnderstanding,
  UnderstandingObservation,
  UploadLimits,
  UrlCheck,
} from "./types";

export const API_BASE =
  process.env.NEXT_PUBLIC_API_BASE_URL?.replace(/\/$/, "") ?? "http://127.0.0.1:8000/api/v1";

const SESSION_TOKEN_KEY = "dynamism.session.token";

export function getSessionToken(): string | null {
  if (typeof window === "undefined") return null;
  try {
    return window.localStorage.getItem(SESSION_TOKEN_KEY);
  } catch {
    return null;
  }
}

export function setSessionToken(token: string | null): void {
  if (typeof window === "undefined") return;
  try {
    if (token) window.localStorage.setItem(SESSION_TOKEN_KEY, token);
    else window.localStorage.removeItem(SESSION_TOKEN_KEY);
  } catch {
    // Ignore storage quota / blocked storage in private windows.
  }
}

export function getSessionHeaders(): Record<string, string> {
  const token = getSessionToken();
  return token ? { "X-Session-Token": token } : {};
}

export class ApiError extends Error {
  status: number;
  code: string;
  fields: { field: string; reason: string }[];

  constructor(status: number, code: string, detail: string, fields: { field: string; reason: string }[] = []) {
    super(detail);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
    this.fields = fields;
  }
}

type ApiRequestInit = RequestInit & { timeoutMs?: number };

const _inflightGet = new Map<string, Promise<unknown>>();
const _shortGetCache = new Map<string, { at: number; data: unknown }>();
const SHORT_CACHE_TTL_MS: Record<string, number> = {
  "/health": 8000,
  "/models": 8000,
  "/projects": 6000,
  "/deliverables": 30000,
  "/deliverables/meta": 30000,
  "/style-guides": 15000,
  "/system/capabilities": 15000,
  "/reviews/queue?status=AWAITING_HUMAN_REVIEW&limit=50": 6000,
  "/supervisor-reviews?status=PENDING&limit=50": 6000,
};

function _isTestRuntime(): boolean {
  return typeof process !== "undefined" && Boolean(process.env?.VITEST);
}

async function request<T>(path: string, init: ApiRequestInit = {}): Promise<T> {
  const { timeoutMs = 20000, signal: callerSignal, ...fetchInit } = init;
  const method = (fetchInit.method ?? "GET").toUpperCase();
  if (method !== "GET") {
    _shortGetCache.clear();
  }
  const canShareGet = method === "GET" && !callerSignal && !_isTestRuntime();
  const cacheTtl = canShareGet ? (SHORT_CACHE_TTL_MS[path] ?? 0) : 0;
  const sessionScope = getSessionToken() ?? "";
  const cacheKey = `${sessionScope}:${path}`;
  if (cacheTtl > 0) {
    const cached = _shortGetCache.get(cacheKey);
    if (cached && Date.now() - cached.at < cacheTtl) {
      return cached.data as T;
    }
  }
  if (canShareGet) {
    const existing = _inflightGet.get(cacheKey);
    if (existing) return existing as Promise<T>;
  }

  const run = async (): Promise<T> => {
    const controller =
      !callerSignal && timeoutMs > 0 && typeof AbortController !== "undefined" ? new AbortController() : null;
    const timer = controller ? setTimeout(() => controller.abort(), timeoutMs) : null;
    let response: Response;
    try {
      response = await fetch(`${API_BASE}${path}`, {
        ...fetchInit,
        signal: callerSignal ?? controller?.signal,
        headers: {
          ...(fetchInit.body instanceof FormData ? {} : { "Content-Type": "application/json" }),
          ...getSessionHeaders(),
          ...fetchInit.headers,
        },
        credentials: "include",
        cache: "no-store",
      });
    } catch {
      throw new ApiError(
        0,
        "API_UNREACHABLE",
        `Cannot reach the DYNAMISM API at ${API_BASE}. Start the API with scripts\\dev.ps1 or uvicorn.`,
      );
    } finally {
      if (timer !== null) clearTimeout(timer);
    }
    if (!response.ok) {
      let code = "INTERNAL_ERROR";
      let detail = `Request failed with HTTP ${response.status}.`;
      let fields: { field: string; reason: string }[] = [];
      try {
        const body = await response.json();
        code = body.code ?? code;
        detail = body.detail ?? detail;
        fields = body.errors ?? [];
      } catch {
        // Non-JSON error body: keep the generic message.
      }
      throw new ApiError(response.status, code, detail, fields);
    }
    if (response.status === 204) {
      return undefined as T;
    }
    const parsed = (await response.json()) as T;
    if (cacheTtl > 0) {
      _shortGetCache.set(cacheKey, { at: Date.now(), data: parsed });
    }
    return parsed;
  };

  if (!canShareGet) {
    return run();
  }
  const promise = run().finally(() => {
    _inflightGet.delete(cacheKey);
  });
  _inflightGet.set(cacheKey, promise);
  return promise;
}

/** Fetch an export file with credentials and save it through a user-mediated browser download. */
async function downloadExportFile(path: string): Promise<string> {
  const suffix = path.replace(/^\/api\/v1/, "");
  let response: Response;
  try {
    response = await fetch(`${API_BASE}${suffix}`, {
      headers: getSessionHeaders(),
      credentials: "include",
      cache: "no-store",
    });
  } catch {
    throw new ApiError(
      0,
      "API_UNREACHABLE",
      `Cannot reach the DYNAMISM API at ${API_BASE}. Start the API with scripts\\dev.ps1 or uvicorn.`,
    );
  }
  if (!response.ok) {
    let code = "INTERNAL_ERROR";
    let detail = `Download failed with HTTP ${response.status}.`;
    try {
      const body = await response.json();
      code = body.code ?? code;
      detail = body.detail ?? detail;
    } catch {
      // Non-JSON error body: keep the generic message.
    }
    throw new ApiError(response.status, code, detail);
  }
  const blob = await response.blob();
  const disposition = response.headers.get("content-disposition") ?? "";
  const headerMatch = /filename\*?=(?:UTF-8''|")?([^";\r\n]+)/i.exec(disposition);
  let filename = "download";
  if (headerMatch?.[1]) {
    try {
      filename = decodeURIComponent(headerMatch[1].replace(/"/g, "").trim());
    } catch {
      filename = headerMatch[1].replace(/"/g, "").trim();
    }
  }
  const objectUrl = URL.createObjectURL(blob);
  try {
    const link = document.createElement("a");
    link.href = objectUrl;
    link.download = filename;
    link.rel = "noopener";
    document.body.appendChild(link);
    link.click();
    link.remove();
  } finally {
    window.setTimeout(() => URL.revokeObjectURL(objectUrl), 1000);
  }
  return filename;
}

export const api = {
  health: () => request<Health>("/health", { timeoutMs: 15000 }),
  capabilities: () => request<Capabilities>("/system/capabilities"),
  registries: () => request<Registries>("/system/registries"),
  hardware: () => request<HardwareProfile>("/system/hardware"),
  metrics: (hours = 24) => request<MetricsSummary>(`/metrics/summary?hours=${hours}`),
  evaluations: () => request<{
    runs: {
      file: string;
      kind: string;
      modified_at: string;
      summary: Record<string, unknown>;
    }[];
    count: number;
    note: string;
  }>("/evaluations"),

  listProjects: () => request<{ items: Project[]; next_cursor: string | null }>("/projects"),
  createProject: (name: string, description = "") =>
    request<Project>("/projects", { method: "POST", body: JSON.stringify({ name, description }) }),

  listTasks: (projectId?: string, opts?: { compact?: boolean; limit?: number }) => {
    const query = new URLSearchParams();
    if (projectId) query.set("project_id", projectId);
    if (opts?.compact) query.set("compact", "true");
    if (opts?.limit) query.set("limit", String(opts.limit));
    const suffix = query.toString();
    return request<{ items: Task[] }>(`/tasks${suffix ? `?${suffix}` : ""}`);
  },
  getTask: (taskId: string) => request<Task>(`/tasks/${taskId}`),
  createTask: (body: {
    project_id: string;
    title: string;
    objective?: string;
    audience?: string;
    tone?: string;
    language?: string;
    detail_level?: string;
    style?: string;
    output_format?: string;
    inputs: {
      kind: "prompt" | "url" | "file";
      text?: string;
      text_role?: "instruction" | "source";
      url?: string;
      sha256?: string;
      filename?: string;
      mime_type?: string;
      size_bytes?: number;
    }[];
  }) => request<Task>("/tasks", { method: "POST", body: JSON.stringify(body) }),
  startTask: (taskId: string) =>
    request<{ task_id: string; status: string; queued: number; sources: number }>(`/tasks/${taskId}/start`, {
      method: "POST",
    }),
  cancelTask: (taskId: string) =>
    request<{ task_id: string; status: string }>(`/tasks/${taskId}/cancel`, { method: "POST" }),

  upload: async (file: File, projectId?: string) =>
    api.uploadFile(file, projectId, undefined, undefined),
  uploadFile: (
    file: File,
    projectId: string | undefined,
    onProgress: ((percent: number) => void) | undefined,
    signal: AbortSignal | undefined,
  ) =>
    new Promise<StoredFile>((resolve, reject) => {
      const xhr = new XMLHttpRequest();
      xhr.open("POST", `${API_BASE}/uploads`);
      xhr.withCredentials = true;
      xhr.upload.onprogress = (event) => {
        if (event.lengthComputable && onProgress) {
          onProgress(Math.round((event.loaded / event.total) * 100));
        }
      };
      xhr.onload = () => {
        let parsed: unknown;
        try {
          parsed = JSON.parse(xhr.responseText);
        } catch {
          parsed = null;
        }
        if (xhr.status >= 200 && xhr.status < 300) {
          resolve(parsed as StoredFile);
          return;
        }
        const body = parsed as { code?: string; detail?: string; errors?: { field: string; reason: string }[] } | null;
        reject(
          new ApiError(
            xhr.status,
            body?.code ?? "UPLOAD_FAILED",
            body?.detail ?? `Upload failed with HTTP ${xhr.status}.`,
            body?.errors ?? [],
          ),
        );
      };
      xhr.onerror = () => reject(new ApiError(0, "API_UNREACHABLE", `Cannot reach the DYNAMISM API at ${API_BASE}.`));
      xhr.onabort = () => reject(new DOMException("Upload cancelled", "AbortError"));
      signal?.addEventListener("abort", () => xhr.abort(), { once: true });
      const form = new FormData();
      form.append("file", file);
      if (projectId) form.append("project_id", projectId);
      xhr.send(form);
    }),
  uploadLimits: () => request<UploadLimits>("/uploads/limits"),

  checkUrl: (url: string) =>
    request<UrlCheck>("/urls/check", { method: "POST", body: JSON.stringify({ url }) }),
  ingestionFormats: () =>
    request<{
      items: {
        id: string;
        label: string;
        category: string;
        extensions: string[];
        support: "full" | "metadata" | "unsupported";
        limitations: string[];
      }[];
      supported_count: number;
      metadata_count: number;
      unsupported_count: number;
      note: string;
    }>("/ingestion/formats"),
  listSources: (taskId: string) =>
    request<{ items: IngestionSource[]; summary: IngestionSummary }>(`/tasks/${taskId}/sources`),
  getSource: (sourceId: string) => request<IngestionSource>(`/sources/${sourceId}`),
  getSourceContent: (sourceId: string) => request<SourceContent>(`/sources/${sourceId}/content`),
  retrySource: (sourceId: string) =>
    request<{ source_id: string; status: string; job_id: string }>(`/sources/${sourceId}/retry`, {
      method: "POST",
    }),
  cancelSource: (sourceId: string) =>
    request<{ source_id: string; status: string }>(`/sources/${sourceId}/cancel`, { method: "POST" }),
  deleteSource: (sourceId: string) =>
    request<{ task_id: string; deleted: string[]; blobs_removed: number }>(`/sources/${sourceId}`, {
      method: "DELETE",
    }),

  understandSource: (sourceId: string, force = false) =>
    request<{ source_id: string; queued: number; status: string }>(`/sources/${sourceId}/understand`, {
      method: "POST",
      body: JSON.stringify({ force }),
    }),
  understandTask: (taskId: string, force = false) =>
    request<{ task_id: string; queued: number; status: string; not_ready: number; skipped_existing: number }>(
      `/tasks/${taskId}/understand`,
      { method: "POST", body: JSON.stringify({ force }) },
    ),
  getSourceObservations: (sourceId: string) =>
    request<SourceObservations>(`/sources/${sourceId}/observations`),
  getTaskUnderstanding: (taskId: string) => request<TaskUnderstanding>(`/tasks/${taskId}/understanding`),
  getTaskObservations: (taskId: string) =>
    request<{ items: UnderstandingObservation[]; count: number }>(`/tasks/${taskId}/observations`),

  buildCes: (taskId: string) =>
    request<CesBuildResult>(`/tasks/${taskId}/ces/build`, { method: "POST" }),
  getCesSummary: (taskId: string) => request<CesSummary>(`/tasks/${taskId}/ces`),
  listClaims: (taskId: string, params: { status?: string; origin?: string; limit?: number } = {}) => {
    const query = new URLSearchParams();
    if (params.status) query.set("status", params.status);
    if (params.origin) query.set("origin", params.origin);
    query.set("limit", String(params.limit ?? 50));
    return request<{ items: CesClaim[]; next_cursor: string | null }>(
      `/tasks/${taskId}/claims?${query.toString()}`,
    );
  },
  getClaim: (claimId: string) => request<CesClaimDetail>(`/claims/${claimId}`),
  verifyClaim: (claimId: string, status: CesClaimStatus, reason: string) =>
    request<{ claim: CesClaim; history: CesRevision[] }>(`/claims/${claimId}/verify`, {
      method: "POST",
      body: JSON.stringify({ status, reason }),
    }),
  unlinkEvidence: (claimId: string, linkId: string, reason: string) =>
    request<{ claim: CesClaim }>(`/claims/${claimId}/links/${linkId}?reason=${encodeURIComponent(reason)}`, {
      method: "DELETE",
    }),
  listEvidence: (taskId: string, limit = 100) =>
    request<{ items: CesEvidence[]; next_cursor: string | null }>(`/tasks/${taskId}/evidence?limit=${limit}`),
  listContradictions: (taskId: string) =>
    request<{ items: CesContradiction[] }>(`/tasks/${taskId}/contradictions`),
  resolveContradiction: (
    contradictionId: string,
    status: "confirmed" | "resolved" | "unresolved" | "insufficient_evidence",
    rationale: string,
  ) =>
    request<{ contradiction: CesContradiction }>(`/contradictions/${contradictionId}/resolve`, {
      method: "POST",
      body: JSON.stringify({ status, resolution: "unresolved", rationale }),
    }),
  listEntities: (taskId: string) => request<{ items: CesEntity[] }>(`/tasks/${taskId}/entities`),

  listModels: () => request<ModelsResponse>("/models"),
  modelMetrics: () => request<RouterMetrics>("/models/metrics"),
  modelRequests: (limit = 25) =>
    request<{ items: RouterRequestEntry[]; note: string }>(`/models/requests?limit=${limit}`),
  setModelEnabled: (modelId: string, enabled: boolean) =>
    request<{ model: ModelEntry }>(`/models/${modelId}/enabled`, {
      method: "POST",
      body: JSON.stringify({ enabled }),
    }),
  unloadModel: (modelId: string) =>
    request<{ model_id: string; unloaded: boolean }>(`/models/${modelId}/unload`, { method: "POST" }),
  refreshModels: () => request<{ refreshed: boolean; models: number }>("/models/refresh", { method: "POST" }),

  listConversations: () => request<{ items: Conversation[] }>("/assistant/conversations"),
  createConversation: (title?: string) =>
    request<Conversation>("/assistant/conversations", {
      method: "POST",
      body: JSON.stringify({ title: title ?? null }),
    }),
  getConversation: (id: string) => request<Conversation>(`/assistant/conversations/${id}`),
  sendMessage: (conversationId: string, content: string) =>
    request<SendMessageResult>(`/assistant/conversations/${conversationId}/messages`, {
      method: "POST",
      body: JSON.stringify({ content }),
    }),
  runChatAgent: (
    conversationId: string,
    agentId: string,
    body: {
      project_id: string;
      task_id: string;
      instruction: string;
      focus?: string;
      skills?: string[];
      auto_add_skills?: boolean;
    },
  ) =>
    request<{
      user: Message;
      assistant: Message;
      execution: AgentExecution;
      agent: { id: string; name: string; version: string };
    }>(`/assistant/conversations/${conversationId}/agents/${encodeURIComponent(agentId)}/executions`, {
      method: "POST",
      body: JSON.stringify(body),
      headers: { "Idempotency-Key": crypto.randomUUID() },
    }),

  listAgents: (family?: string) =>
    request<{ items: AgentEntry[]; count: number; note: string }>(
      `/agents${family ? `?family=${encodeURIComponent(family)}` : ""}`,
    ),
  getAgent: (agentId: string) => request<AgentEntry>(`/agents/${encodeURIComponent(agentId)}`),
  suggestAgentSkills: (
    agentId: string,
    body: { instruction: string; selected_skills?: string[]; exclude_skills?: string[] },
  ) =>
    request<{ items: AgentSkillSuggestion[]; note: string }>(
      `/agents/${encodeURIComponent(agentId)}/skill-suggestions`,
      { method: "POST", body: JSON.stringify(body) },
    ),
  executeAgent: (
    agentId: string,
    body: {
      project_id: string;
      task_id: string;
      instruction: string;
      focus?: string;
      skills?: string[];
      auto_add_skills?: boolean;
      exclude_skills?: string[];
    },
  ) =>
    request<AgentExecution>(`/agents/${encodeURIComponent(agentId)}/executions`, {
      method: "POST",
      body: JSON.stringify(body),
      headers: { "Idempotency-Key": crypto.randomUUID() },
    }),
  listAgentExecutions: (params: { project_id?: string; task_id?: string; agent_id?: string; limit?: number } = {}) => {
    const query = new URLSearchParams();
    if (params.project_id) query.set("project_id", params.project_id);
    if (params.task_id) query.set("task_id", params.task_id);
    if (params.agent_id) query.set("agent_id", params.agent_id);
    query.set("limit", String(params.limit ?? 25));
    return request<{ items: AgentExecution[]; count: number; note: string }>(`/agent-executions?${query.toString()}`);
  },
  getAgentExecution: (executionId: string) =>
    request<AgentExecution>(`/agent-executions/${encodeURIComponent(executionId)}`),
  cancelAgentExecution: (executionId: string) =>
    request<AgentExecution>(`/agent-executions/${encodeURIComponent(executionId)}/cancel`, { method: "POST" }),
  listTools: () => request<{ items: ToolEntry[]; count: number }>("/tools"),

  listWorkflows: (params: { project_id?: string; task_id?: string; status?: string; limit?: number } = {}) => {
    const query = new URLSearchParams();
    if (params.project_id) query.set("project_id", params.project_id);
    if (params.task_id) query.set("task_id", params.task_id);
    if (params.status) query.set("status", params.status);
    if (params.limit) query.set("limit", String(params.limit));
    const suffix = query.toString();
    return request<{ items: Workflow[]; count: number; note: string }>(`/workflows${suffix ? `?${suffix}` : ""}`);
  },
  createWorkflow: (body: {
    project_id: string;
    task_id: string;
    objective: string;
    focus?: string;
    require_approval?: boolean;
    max_parallelism?: number;
  }) =>
    request<Workflow>("/workflows", {
      method: "POST",
      body: JSON.stringify(body),
      headers: { "Idempotency-Key": crypto.randomUUID() },
    }),
  getWorkflow: (workflowId: string) => request<Workflow>(`/workflows/${encodeURIComponent(workflowId)}`),
  getWorkflowTask: (workflowId: string, taskKey: string) =>
    request<WorkflowTask>(`/workflows/${encodeURIComponent(workflowId)}/tasks/${encodeURIComponent(taskKey)}`),
  getWorkflowResult: (workflowId: string) =>
    request<WorkflowResult>(`/workflows/${encodeURIComponent(workflowId)}/result`),
  getWorkflowCheckpoints: (workflowId: string) =>
    request<{ items: WorkflowCheckpoint[]; count: number; note: string }>(
      `/workflows/${encodeURIComponent(workflowId)}/checkpoints`,
    ),
  approveWorkflow: (workflowId: string) =>
    request<Workflow>(`/workflows/${encodeURIComponent(workflowId)}/approve`, { method: "POST" }),
  rejectWorkflow: (workflowId: string) =>
    request<Workflow>(`/workflows/${encodeURIComponent(workflowId)}/reject`, { method: "POST" }),
  executeWorkflow: (workflowId: string) =>
    request<Workflow>(`/workflows/${encodeURIComponent(workflowId)}/execute`, { method: "POST" }),
  pauseWorkflow: (workflowId: string) =>
    request<Workflow>(`/workflows/${encodeURIComponent(workflowId)}/pause`, { method: "POST" }),
  resumeWorkflow: (workflowId: string) =>
    request<Workflow>(`/workflows/${encodeURIComponent(workflowId)}/resume`, { method: "POST" }),
  cancelWorkflow: (workflowId: string) =>
    request<Workflow>(`/workflows/${encodeURIComponent(workflowId)}/cancel`, { method: "POST" }),
  runChatWorkflow: (
    conversationId: string,
    body: {
      project_id: string;
      task_id: string;
      objective: string;
      focus?: string;
      require_approval?: boolean;
      max_parallelism?: number;
      auto_start?: boolean;
    },
  ) =>
    request<{ user: Message; assistant: Message; workflow: Workflow; started: boolean }>(
      `/assistant/conversations/${conversationId}/workflows`,
      {
        method: "POST",
        body: JSON.stringify(body),
        headers: { "Idempotency-Key": crypto.randomUUID() },
      },
    ),

  listDeliverables: (params: { family?: string; selectable?: boolean; search?: string; capability_state?: string } = {}) => {
    const query = new URLSearchParams();
    if (params.family) query.set("family", params.family);
    if (params.selectable !== undefined) query.set("selectable", String(params.selectable));
    if (params.search) query.set("search", params.search);
    if (params.capability_state) query.set("capability_state", params.capability_state);
    const suffix = query.toString();
    return request<DeliverableListResponse>(`/deliverables${suffix ? `?${suffix}` : ""}`);
  },
  getDeliverable: (deliverableId: string) =>
    request<DeliverableEntry>(`/deliverables/${encodeURIComponent(deliverableId)}`),
  deliverableMeta: () => request<DeliverableMeta>("/deliverables/meta"),
  conversionCapabilities: () =>
    request<{
      sources: { format: string; label: string; category: string; targets: string[] }[];
      targets: string[];
      pairs: number;
      uses_model: boolean;
      limitations: string[];
      note: string;
    }>("/conversions/capabilities"),
  listConversions: (projectId?: string) =>
    request<{ items: ConversionRecord[]; count: number }>(
      `/conversions${projectId ? `?project_id=${encodeURIComponent(projectId)}` : ""}`,
    ),
  createConversion: (body: {
    project_id: string;
    sha256?: string;
    filename?: string;
    text?: string;
    title?: string;
    targets: string[];
  }) => request<{ items: ConversionRecord[]; count: number; status: string }>("/conversions", { method: "POST", body: JSON.stringify(body) }),
  downloadConversion: (conversionId: string) =>
    downloadExportFile(`/api/v1/conversions/${conversionId}/download`),
  listRenderers: () =>
    request<{
      items: { id: string; format: string; status: string; version?: string; note?: string }[];
      count: number;
      operational: number;
      deferred: number;
    }>("/renderers"),
  createTransformation: (body: {
    project_id: string;
    task_id: string;
    request_text?: string;
    deliverable_ids?: string[];
    formats?: string[];
    deliverable_formats?: Record<string, string[]>;
    audience?: string;
    tone?: string;
    language?: string;
    detail_level?: string;
    objective?: string;
    style?: string;
    audio_style?: string;
    audio_length?: string;
    audio_voice?: string;
    audio_language?: string;
    video_style?: string;
    video_animation?: string;
    video_length?: string;
    video_format?: string;
    video_focus?: string;
    video_focus_note?: string;
    video_voice?: string;
    video_language?: string;
    instructions?: string;
    exclusions?: string;
    style_guide_id?: string;
    output_constraints?: Record<string, unknown>;
  }) =>
    request<TransformationRequest>("/transformations", {
      method: "POST",
      body: JSON.stringify(body),
      headers: { "Idempotency-Key": crypto.randomUUID() },
    }),
  listTransformations: (
    params: { project_id?: string; task_id?: string; status?: string; limit?: number; compact?: boolean } = {},
  ) => {
    const query = new URLSearchParams();
    if (params.project_id) query.set("project_id", params.project_id);
    if (params.task_id) query.set("task_id", params.task_id);
    if (params.status) query.set("status", params.status);
    if (params.limit) query.set("limit", String(params.limit));
    if (params.compact) query.set("compact", "true");
    const suffix = query.toString();
    return request<{ items: TransformationRequest[]; count: number; note: string }>(
      `/transformations${suffix ? `?${suffix}` : ""}`,
    );
  },
  getTransformation: (transformationId: string) =>
    request<TransformationRequest>(`/transformations/${encodeURIComponent(transformationId)}`),
  approveTransformation: (transformationId: string) =>
    request<TransformationRequest>(`/transformations/${encodeURIComponent(transformationId)}/approve`, {
      method: "POST",
    }),
  cancelTransformation: (transformationId: string) =>
    request<TransformationRequest>(`/transformations/${encodeURIComponent(transformationId)}/cancel`, {
      method: "POST",
    }),
  transformationArtifacts: (transformationId: string) =>
    request<{ items: ArtifactEntry[]; count: number; note: string }>(
      `/transformations/${encodeURIComponent(transformationId)}/artifacts`,
    ),
  listArtifacts: (params: { project_id?: string; task_id?: string; transformation_id?: string; deliverable_id?: string; limit?: number } = {}) => {
    const query = new URLSearchParams();
    if (params.project_id) query.set("project_id", params.project_id);
    if (params.task_id) query.set("task_id", params.task_id);
    if (params.transformation_id) query.set("transformation_id", params.transformation_id);
    if (params.deliverable_id) query.set("deliverable_id", params.deliverable_id);
    if (params.limit) query.set("limit", String(params.limit));
    const suffix = query.toString();
    return request<{ items: ArtifactEntry[]; count: number; note: string }>(`/artifacts${suffix ? `?${suffix}` : ""}`);
  },
  getArtifact: (artifactId: string) =>
    request<ArtifactEntry & { preview?: ArtifactPreview }>(`/artifacts/${encodeURIComponent(artifactId)}`),
  previewArtifact: (artifactId: string) =>
    request<ArtifactPreview>(`/artifacts/${encodeURIComponent(artifactId)}/preview`),
  runChatTransformation: (
    conversationId: string,
    body: {
      project_id: string;
      task_id: string;
      request: string;
      deliverable_ids?: string[];
      formats?: string[];
      audience?: string;
      tone?: string;
      language?: string;
      detail_level?: string;
      objective?: string;
      style?: string;
    },
  ) =>
    request<{
      user: Message;
      assistant: Message;
      transformation: TransformationRequest | null;
      accepted: boolean;
      error?: { code: string; detail: string };
    }>(`/assistant/conversations/${conversationId}/transformations`, {
      method: "POST",
      body: JSON.stringify(body),
      headers: { "Idempotency-Key": crypto.randomUUID() },
    }),

  reviewQueue: (params: { project_id?: string; status?: string; search?: string; limit?: number } = {}) => {
    const query = new URLSearchParams();
    if (params.project_id) query.set("project_id", params.project_id);
    if (params.status) query.set("status", params.status);
    if (params.search) query.set("search", params.search);
    if (params.limit) query.set("limit", String(params.limit));
    const suffix = query.toString();
    return request<ReviewQueueResponse>(`/reviews/queue${suffix ? `?${suffix}` : ""}`);
  },
  getReview: (versionId: string) =>
    request<ReviewWorkspaceResponse>(`/reviews/${encodeURIComponent(versionId)}`),
  editReview: (versionId: string, content: Record<string, unknown>, changeSummary: string) =>
    request<ReviewWorkspaceResponse>(`/reviews/${encodeURIComponent(versionId)}/edit`, {
      method: "POST",
      body: JSON.stringify({ content, change_summary: changeSummary }),
    }),
  addReviewComment: (versionId: string, body: string, sectionId = "") =>
    request<ReviewComment>(`/reviews/${encodeURIComponent(versionId)}/comments`, {
      method: "POST",
      body: JSON.stringify({ body, section_id: sectionId }),
    }),
  resolveReviewComment: (commentId: string) =>
    request<ReviewComment>(`/reviews/comments/${encodeURIComponent(commentId)}/resolve`, { method: "POST" }),
  approveReview: (versionId: string, note = "", acknowledgeSecurityAlerts = false) =>
    request<ReviewWorkspaceResponse>(`/reviews/${encodeURIComponent(versionId)}/approve`, {
      method: "POST",
      body: JSON.stringify(
        acknowledgeSecurityAlerts ? { note, acknowledge_security_alerts: true } : { note },
      ),
    }),
  rejectReview: (versionId: string, reason: string) =>
    request<ReviewWorkspaceResponse>(`/reviews/${encodeURIComponent(versionId)}/reject`, {
      method: "POST",
      body: JSON.stringify({ reason }),
    }),
  regenerateReview: (versionId: string, body: { mode: "full" | "section"; section_id?: string; comment?: string }) =>
    request<{
      version_id: string;
      mode: string;
      section_id: string;
      created: boolean;
      transformation: TransformationRequest;
      note?: string;
    }>(`/reviews/${encodeURIComponent(versionId)}/regenerate`, {
      method: "POST",
      body: JSON.stringify(body),
    }),
  revalidateReview: (versionId: string) =>
    request<ReviewWorkspaceResponse & { revalidated?: string[]; revalidated_note?: string }>(
      `/reviews/${encodeURIComponent(versionId)}/revalidate`,
      { method: "POST" },
    ),
  markClaimFalseFlag: (
    versionId: string,
    body: {
      claim_key: string;
      original_status: string;
      resolution: "false_flag" | "confirmed_issue";
      note: string;
    },
  ) =>
    request<{
      override: import("./review-types").ClaimFlagOverride;
      claim_flag_overrides: import("./review-types").ClaimFlagOverride[];
      verification: Record<string, unknown>;
    }>(`/reviews/${encodeURIComponent(versionId)}/claims/false-flag`, {
      method: "POST",
      body: JSON.stringify(body),
    }),
  compareVersions: (left: string, right: string) =>
    request<CompareResult>(`/reviews/compare?left=${encodeURIComponent(left)}&right=${encodeURIComponent(right)}`),
  reviewExportFormats: (versionId: string) =>
    request<{
      version_id: string;
      deliverable_id: string;
      status: string;
      approved: boolean;
      formats: { format: string; artifact_id: string; filename: string; mime_type: string; size_bytes: number; security_status: string }[];
      note?: string;
    }>(`/reviews/${encodeURIComponent(versionId)}/export-formats`),
  reviewActivity: (limit = 50) =>
    request<{ items: ActivityEntry[]; count: number; note?: string }>(`/reviews/activity?limit=${limit}`),
  createExport: (versionIds: string[], formats?: string[], acknowledgeSecurityAlerts = false) =>
    request<ExportJob>("/exports", {
      method: "POST",
      body: JSON.stringify({
        version_ids: versionIds,
        formats: formats && formats.length > 0 ? formats : undefined,
        ...(acknowledgeSecurityAlerts ? { acknowledge_security_alerts: true } : {}),
      }),
    }),
  listExports: (params: { project_id?: string; limit?: number } = {}) => {
    const query = new URLSearchParams();
    if (params.project_id) query.set("project_id", params.project_id);
    if (params.limit) query.set("limit", String(params.limit));
    const suffix = query.toString();
    return request<{ items: ExportJob[]; count: number; note?: string }>(`/exports${suffix ? `?${suffix}` : ""}`);
  },
  getExport: (exportId: string) => request<ExportJob>(`/exports/${encodeURIComponent(exportId)}`),

  downloadExportFile,


  listSkills: (params: { q?: string; category?: string; state?: string } = {}) => {
    const query = new URLSearchParams();
    if (params.q) query.set("q", params.q);
    if (params.category) query.set("category", params.category);
    if (params.state) query.set("state", params.state);
    const suffix = query.toString();
    return request<{ items: SkillEntry[]; count: number; note: string }>(`/skills${suffix ? `?${suffix}` : ""}`);
  },
  getSkill: (skillId: string) => request<SkillEntry>(`/skills/${encodeURIComponent(skillId)}`),
  setSkillEnabled: (skillId: string, enabled: boolean) =>
    request<{ skill: SkillEntry }>(`/skills/${encodeURIComponent(skillId)}/enabled`, {
      method: "POST",
      body: JSON.stringify({ enabled }),
    }),

  getProject: (projectId: string) => request<Project>(`/projects/${encodeURIComponent(projectId)}`),

  getEvidence: (evidenceId: string) =>
    request<{
      evidence: Record<string, unknown>;
      claims: Record<string, unknown>[];
      history: Record<string, unknown>[];
    }>(`/evidence/${encodeURIComponent(evidenceId)}`),
  evidenceSourceContext: (evidenceId: string) =>
    request<Record<string, unknown>>(`/evidence/${encodeURIComponent(evidenceId)}/source-context`),

  ragStatus: (projectId: string) =>
    request<Record<string, unknown>>(`/rag/status?project_id=${encodeURIComponent(projectId)}`),
  ragIndex: (body: { project_id: string; task_id?: string; embed?: boolean }) =>
    request<Record<string, unknown>>("/rag/index", { method: "POST", body: JSON.stringify(body) }),
  ragSearch: (body: {
    query: string;
    project_id?: string;
    task_id?: string;
    scopes?: string[];
    top_k?: number;
    rerank?: boolean;
  }) => request<Record<string, unknown>>("/rag/search", { method: "POST", body: JSON.stringify(body) }),
  ragEvaluate: (body: {
    project_id: string;
    task_id?: string;
    scopes?: string[];
    cases: { query: string; expected_keywords: string[] }[];
    top_k?: number;
    rerank?: boolean;
  }) => request<Record<string, unknown>>("/rag/evaluate", { method: "POST", body: JSON.stringify(body) }),

  securityPrincipals: () => request<{
    mode: string;
    valid: boolean;
    principals: {
      id: string;
      display_name: string;
      role: string;
      tenant_id: string | null;
      clearance: string;
      project_scope: string[] | null;
      all_projects: boolean;
      actions: string[];
      token_configured: boolean;
    }[];
    count: number;
    note: string;
    error?: string;
  }>("/security/principals"),
  securityMeta: () => request<Record<string, unknown>>("/security/meta"),
  securityFindings: (params: { project_id?: string; limit?: number } = {}) => {
    const query = new URLSearchParams();
    if (params.project_id) query.set("project_id", params.project_id);
    if (params.limit) query.set("limit", String(params.limit));
    const suffix = query.toString();
    return request<Record<string, unknown>>(`/security/findings${suffix ? `?${suffix}` : ""}`);
  },
  securityGates: (params: { project_id?: string; limit?: number } = {}) => {
    const query = new URLSearchParams();
    if (params.project_id) query.set("project_id", params.project_id);
    if (params.limit) query.set("limit", String(params.limit));
    const suffix = query.toString();
    return request<Record<string, unknown>>(`/security/gates${suffix ? `?${suffix}` : ""}`);
  },
  securityDecisions: (params: { project_id?: string; limit?: number } = {}) => {
    const query = new URLSearchParams();
    if (params.project_id) query.set("project_id", params.project_id);
    if (params.limit) query.set("limit", String(params.limit));
    const suffix = query.toString();
    return request<Record<string, unknown>>(`/security/decisions${suffix ? `?${suffix}` : ""}`);
  },
  securityEvents: (params: { limit?: number } = {}) =>
    request<Record<string, unknown>>(`/security/events?limit=${params.limit ?? 50}`),

  authMe: () => request<{ authenticated: boolean; user: AuthUser | null }>("/auth/me", { timeoutMs: 4000 }),
  authLogin: async (body: { user_id: string; password: string; expected_role?: "admin" | "author" | "reviewer" | "supervisor" }) => {
    const res = await request<{ authenticated: boolean; token: string; user: AuthUser }>("/auth/login", {
      method: "POST",
      body: JSON.stringify(body),
    });
    if (res.token) setSessionToken(res.token);
    return res;
  },
  listStyleGuides: () => request<{ items: OrgStyleGuide[]; count: number }>("/style-guides"),
  createStyleGuide: (body: {
    name: string;
    description?: string;
    tone?: string;
    detail_level?: string;
    style?: string;
    summary_layout?: string;
    citation_style?: string;
    instructions?: string;
    is_default?: boolean;
  }) =>
    request<{ style_guide: OrgStyleGuide }>("/style-guides", {
      method: "POST",
      body: JSON.stringify(body),
    }),
  updateStyleGuide: (
    styleGuideId: string,
    body: {
      name?: string;
      description?: string;
      tone?: string;
      detail_level?: string;
      style?: string;
      summary_layout?: string;
      citation_style?: string;
      instructions?: string;
      is_default?: boolean;
    },
  ) =>
    request<{ style_guide: OrgStyleGuide }>(`/style-guides/${encodeURIComponent(styleGuideId)}`, {
      method: "PATCH",
      body: JSON.stringify(body),
    }),
  authLogout: async () => {
    try {
      await request<{ authenticated: boolean; user: null }>("/auth/logout", { method: "POST", timeoutMs: 2500 });
    } finally {
      setSessionToken(null);
    }
  },
  listSupervisors: () => request<{ items: AuthUser[]; count: number }>("/supervisors"),
  createSupervisor: (body: { name: string; emp_id: string; user_id: string; password: string }) =>
    request<{ supervisor: AuthUser }>("/supervisors", {
      method: "POST",
      body: JSON.stringify(body),
    }),
  updateSupervisor: (
    supervisorId: string,
    body: { name?: string; emp_id?: string; status?: "active" | "disabled"; password?: string },
  ) =>
    request<{ supervisor: AuthUser }>(`/supervisors/${encodeURIComponent(supervisorId)}`, {
      method: "PATCH",
      body: JSON.stringify(body),
    }),
  listSupervisorReviews: (params: {
    status?: string;
    supervisor_id?: string;
    project_id?: string;
    transformation_id?: string;
    limit?: number;
  } = {}) => {
    const query = new URLSearchParams();
    if (params.status) query.set("status", params.status);
    if (params.supervisor_id) query.set("supervisor_id", params.supervisor_id);
    if (params.project_id) query.set("project_id", params.project_id);
    if (params.transformation_id) query.set("transformation_id", params.transformation_id);
    if (params.limit) query.set("limit", String(params.limit));
    const suffix = query.toString();
    return request<{ items: SupervisorReviewRequest[]; count: number }>(
      `/supervisor-reviews${suffix ? `?${suffix}` : ""}`,
    );
  },
  createSupervisorReview: (body: {
    transformation_id: string;
    version_id?: string | null;
    artifact_id?: string | null;
    request_note?: string;
  }) =>
    request<{ request: SupervisorReviewRequest }>("/supervisor-reviews", {
      method: "POST",
      body: JSON.stringify(body),
    }),
  getSupervisorReview: (requestId: string) =>
    request<SupervisorReviewDetail>(`/supervisor-reviews/${encodeURIComponent(requestId)}`),
  approveSupervisorReview: (requestId: string, note = "") =>
    request<{ request: SupervisorReviewRequest }>(`/supervisor-reviews/${encodeURIComponent(requestId)}/approve`, {
      method: "POST",
      body: JSON.stringify({ note }),
    }),
  rejectSupervisorReview: (requestId: string, reason: string) =>
    request<{ request: SupervisorReviewRequest }>(`/supervisor-reviews/${encodeURIComponent(requestId)}/reject`, {
      method: "POST",
      body: JSON.stringify({ reason }),
    }),
};

export type JsonObject = Record<string, unknown>;

/** Read an SSE response body and call `onEvent` for each frame. */
export async function readSse(
  response: Response,
  onEvent: (event: string, data: unknown) => void,
): Promise<void> {
  if (!response.body) throw new ApiError(0, "NO_STREAM", "The server returned no stream body.");
  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  for (;;) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    let separator = buffer.indexOf("\n\n");
    while (separator !== -1) {
      const raw = buffer.slice(0, separator);
      buffer = buffer.slice(separator + 2);
      let eventName = "message";
      const dataLines: string[] = [];
      for (const line of raw.split("\n")) {
        if (line.startsWith("event:")) eventName = line.slice(6).trim();
        else if (line.startsWith("data:")) dataLines.push(line.slice(5).trim());
      }
      if (dataLines.length > 0) {
        try {
          onEvent(eventName, JSON.parse(dataLines.join("\n")));
        } catch {
          onEvent(eventName, dataLines.join("\n"));
        }
      }
      separator = buffer.indexOf("\n\n");
    }
  }
}

/** Stream one assistant turn. Returns the final message text. */
export async function streamAssistantMessage(
  conversationId: string,
  content: string,
  onDelta: (text: string) => void,
  onStart?: (info: { message_id: string; is_mock: boolean }) => void,
): Promise<{ messageId: string; isMock: boolean }> {
  const response = await fetch(`${API_BASE}/assistant/conversations/${conversationId}/messages/stream`, {
    method: "POST",
    headers: { "Content-Type": "application/json", ...getSessionHeaders() },
    body: JSON.stringify({ content }),
    credentials: "include",
  });
  if (!response.ok) {
    throw new ApiError(response.status, "STREAM_FAILED", `The assistant stream failed (HTTP ${response.status}).`);
  }
  let messageId = "";
  let isMock = false;
  let streamError: ApiError | null = null;
  await readSse(response, (event, data) => {
    const payload = data as { message_id?: string; delta?: string; is_mock?: boolean; code?: string; detail?: string };
    if (event === "message.start" && payload.message_id) {
      messageId = payload.message_id;
      isMock = Boolean(payload.is_mock);
      onStart?.({ message_id: messageId, is_mock: isMock });
    }
    if (event === "message.delta" && payload.delta) onDelta(payload.delta);
    if (event === "message.error") {
      streamError = new ApiError(
        500,
        String(payload.code || "MODEL_UNAVAILABLE"),
        String(payload.detail || "The assistant stream failed."),
      );
    }
  });
  if (streamError) throw streamError;
  return { messageId, isMock };
}

export function subscribeTaskEvents(
  taskId: string,
  onEvent: (event: string, data: Record<string, unknown>, lastId: string | null) => void,
  lastEventId: string | null = null,
): EventSource {
  const url = new URL(`${API_BASE}/tasks/${taskId}/events`);
  if (lastEventId) url.searchParams.set("after", lastEventId);
  const source = new EventSource(url.toString(), { withCredentials: true });
  const types = [
    "task.created",
    "task.queued",
    "task.started",
    "task.progress",
    "task.planned",
    "task.partial",
    "task.failed",
    "task.cancelled",
    "source.registered",
    "source.validating",
    "source.security_checking",
    "source.queued",
    "source.extracting",
    "source.normalizing",
    "source.completed",
    "source.completed_with_warnings",
    "source.failed",
    "source.cancelled",
    "ingestion.completed",
    "stream.end",
  ];
  for (const type of types) {
    source.addEventListener(type, (event) => {
      const message = event as MessageEvent;
      try {
        onEvent(type, JSON.parse(message.data), message.lastEventId || null);
      } catch {
        onEvent(type, {}, message.lastEventId || null);
      }
    });
  }
  return source;
}

export type { Message };

import type {
  AISettings, AISettingsUpdate, AITestResult, AIKeyProvider, AppConfig, GitBrowse, GitPreview, GitRepoInfo, ReviewInputs, Decision, Explanation, FileDetail, FileInput, FindingList, Finding, Graph, Language, ReviewDetail,
  ReviewList, Rule, SampleDetail, SampleSummary, Stats, Triage,
} from "./types";

export class ApiError extends Error {
  status: number;
  /** Machine-readable reason, when the server gives one (e.g. Git import errors). */
  code?: string;
  params?: Record<string, string | number>;
  constructor(status: number, message: string, code?: string, params?: Record<string, string | number>) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
    this.params = params;
  }
}

const BASE = (import.meta.env.VITE_API_BASE as string | undefined) ?? "/api";

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  let res: Response;
  try {
    res = await fetch(`${BASE}${path}`, {
      ...init,
      headers: { Accept: "application/json", ...(init.body ? { "Content-Type": "application/json" } : {}), ...init.headers },
    });
  } catch {
    throw new ApiError(0, "network");
  }
  if (res.status === 204) return undefined as T;
  const text = await res.text();
  let data: unknown = null;
  if (text) {
    try {
      data = JSON.parse(text);
    } catch {
      data = null;
    }
  }
  if (!res.ok) {
    const body = data as { detail?: unknown; code?: unknown; params?: unknown } | null;
    const msg = typeof body?.detail === "string" ? body.detail : res.statusText || "error";
    const code = typeof body?.code === "string" ? body.code : undefined;
    const params = body?.params && typeof body.params === "object" ? (body.params as Record<string, string | number>) : undefined;
    throw new ApiError(res.status, msg, code, params);
  }
  return data as T;
}

const qs = (params: Record<string, string | number | undefined | null | string[]>) => {
  const sp = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) {
    if (v === undefined || v === null || v === "") continue;
    sp.set(k, Array.isArray(v) ? v.join(",") : String(v));
  }
  const s = sp.toString();
  return s ? `?${s}` : "";
};

export interface ReviewListParams {
  q?: string;
  risk?: string[];
  decision?: string[];
  sort?: "newest" | "oldest" | "risk" | "risk_asc";
  limit?: number;
  offset?: number;
}

export interface FindingParams {
  severity?: string[];
  lifecycle?: string[];
  category?: string[];
  triage?: string[];
  rule?: string[];
  file?: string;
  q?: string;
}

export const api = {
  config: () => request<AppConfig>("/config"),
  aiSettings: () => request<AISettings>("/settings/ai"),
  saveAiSettings: (body: AISettingsUpdate) => request<AISettings>("/settings/ai", { method: "PUT", body: JSON.stringify(body) }),
  testAi: (body: { provider: AIKeyProvider; api_key?: string; model?: string }) =>
    request<AITestResult>("/settings/ai/test", { method: "POST", body: JSON.stringify(body) }),
  stats: () => request<Stats>("/stats"),
  rules: () => request<Rule[]>("/rules"),
  samples: () => request<SampleSummary[]>("/samples"),
  sample: (id: string) => request<SampleDetail>(`/samples/${id}`),

  listReviews: (p: ReviewListParams = {}) => request<ReviewList>(`/reviews${qs({ ...p })}`),
  getReview: (id: string) => request<ReviewDetail>(`/reviews/${id}`),
  createReview: (body: { title?: string; description?: string; files: FileInput[]; previous_id?: string }) =>
    request<ReviewDetail>("/reviews", { method: "POST", body: JSON.stringify(body) }),
  patchReview: (id: string, body: { title?: string; description?: string | null; decision?: Decision; decision_note?: string | null }) =>
    request<ReviewDetail>(`/reviews/${id}`, { method: "PATCH", body: JSON.stringify(body) }),
  deleteReview: (id: string) => request<void>(`/reviews/${id}`, { method: "DELETE" }),

  getFile: (reviewId: string, fileId: string) => request<FileDetail>(`/reviews/${reviewId}/files/${fileId}`),
  listFindings: (reviewId: string, p: FindingParams = {}) => request<FindingList>(`/reviews/${reviewId}/findings${qs({ ...p })}`),
  patchFinding: (reviewId: string, findingId: string, body: { triage?: Triage; triage_note?: string | null }) =>
    request<Finding>(`/reviews/${reviewId}/findings/${findingId}`, { method: "PATCH", body: JSON.stringify(body) }),
  getGraph: (reviewId: string) => request<Graph>(`/reviews/${reviewId}/graph`),

  /** Returns ``null`` when nothing has been generated yet (HTTP 404). */
  getExplanation: async (reviewId: string, language: Language): Promise<Explanation | null> => {
    try {
      return await request<Explanation>(`/reviews/${reviewId}/explanation${qs({ language })}`);
    } catch (e) {
      if (e instanceof ApiError && e.status === 404) return null;
      throw e;
    }
  },
  createExplanation: (reviewId: string, language: Language, regenerate = false) =>
    request<Explanation>(`/reviews/${reviewId}/explanation`, { method: "POST", body: JSON.stringify({ language, regenerate }) }),

  gitInspect: (path: string) => request<GitRepoInfo>("/git/inspect", { method: "POST", body: JSON.stringify({ path }) }),
  gitPreview: (path: string, base: string, head: string) =>
    request<GitPreview>("/git/preview", { method: "POST", body: JSON.stringify({ path, base, head }) }),
  gitReview: (body: { path: string; base: string; head: string; title?: string; description?: string; previous_id?: string }) =>
    request<ReviewDetail>("/git/review", { method: "POST", body: JSON.stringify(body) }),
  gitBrowse: (path?: string) => request<GitBrowse>("/git/browse", { method: "POST", body: JSON.stringify({ path: path ?? null }) }),
  gitRerun: (reviewId: string) => request<ReviewDetail>(`/git/rerun/${reviewId}`, { method: "POST" }),
  reviewInputs: (reviewId: string) => request<ReviewInputs>(`/reviews/${reviewId}/inputs`),

  exportUrl: (reviewId: string, format: "markdown" | "json", language: Language) =>
    `${BASE}/reviews/${reviewId}/export${qs({ format, language })}`,
};

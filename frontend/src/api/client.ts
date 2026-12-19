// Typed client for FOMO API v1.2. The bearer token lives only in memory (never localStorage/cookies).
import type {
  AgentPassport, AgentSummary, ApiErrorBody, Benchmark, CaseCreated, CaseSummary, Evaluation, EventsPayload,
  EvidenceReleased, FindingsPayload, GraphPayload, Health, RecordsPayload, ReportSnapshot, Review, RunDetail,
  RunPassports, RunSummary, Scenario, Token, User, VerifyResult,
} from "./types";

export class ApiError extends Error {
  constructor(
    public status: number,
    public code: string,
    message: string,
    public details: Record<string, unknown> = {},
    public requestId: string | null = null,
    public retryAfter: number | null = null,
  ) {
    super(message);
  }
}

let token: string | null = null;
let onUnauthorized: (() => void) | null = null;

export const session = {
  get token() { return token; },
  set(t: string | null) { token = t; },
  onUnauthorized(fn: () => void) { onUnauthorized = fn; },
};

export const newKey = (): string => crypto.randomUUID();
const requestId = (): string => `web-${crypto.randomUUID()}`;

type Body = Record<string, unknown> | undefined;
interface Opts { method?: string; body?: Body; key?: string; query?: Record<string, string | number | string[] | undefined>; signal?: AbortSignal }

function url(path: string, query?: Opts["query"]): string {
  const qs = new URLSearchParams();
  for (const [k, v] of Object.entries(query ?? {})) {
    if (v === undefined) continue;
    if (Array.isArray(v)) v.forEach((x) => qs.append(k, x));
    else qs.append(k, String(v));
  }
  const s = qs.toString();
  return s ? `${path}?${s}` : path;
}

async function raw(path: string, opts: Opts = {}): Promise<Response> {
  const headers: Record<string, string> = { "X-Request-ID": requestId(), Accept: "application/json" };
  if (opts.body !== undefined) headers["Content-Type"] = "application/json";
  if (token) headers.Authorization = `Bearer ${token}`;
  if (opts.key) headers["Idempotency-Key"] = opts.key;
  let res: Response;
  try {
    res = await fetch(url(path, opts.query), {
      method: opts.method ?? "GET", headers, signal: opts.signal,
      body: opts.body === undefined ? undefined : JSON.stringify(opts.body),
    });
  } catch (e) {
    if ((e as Error).name === "AbortError") throw e;
    throw new ApiError(0, "OFFLINE", "The FOMO server is not reachable. Check that it is running on this machine.");
  }
  if (res.ok) return res;
  let body: ApiErrorBody | null = null;
  try { body = (await res.json()) as ApiErrorBody; } catch { /* non-JSON error */ }
  const err = new ApiError(
    res.status, body?.error.code ?? `HTTP_${res.status}`, body?.error.message ?? res.statusText,
    body?.error.details ?? {}, body?.request_id ?? res.headers.get("X-Request-ID"),
    res.headers.get("Retry-After") ? Number(res.headers.get("Retry-After")) : null,
  );
  if (res.status === 401 && token) { token = null; onUnauthorized?.(); }
  throw err;
}

async function json<T>(path: string, opts: Opts = {}): Promise<T> {
  const res = await raw(path, opts);
  if (res.status === 204) return undefined as T; // never parse an empty body
  return (await res.json()) as T;
}

export const api = {
  // auth
  register: (username: string, password: string, invite_code: string) =>
    json<User>("/api/auth/register", { method: "POST", body: { username, password, invite_code } }),
  login: (username: string, password: string) =>
    json<Token>("/api/auth/login", { method: "POST", body: { username, password } }),
  me: () => json<User>("/api/auth/me"),
  logout: () => json<void>("/api/auth/logout", { method: "POST" }),
  health: async (): Promise<Health> => {
    const res = await fetch("/health", { headers: { "X-Request-ID": requestId() } }).catch(() => null);
    if (!res) throw new ApiError(0, "OFFLINE", "Server unreachable");
    return (await res.json()) as Health; // 503 still carries the per-check body
  },
  // cases
  cases: (signal?: AbortSignal) => json<CaseSummary[]>("/api/cases", { signal }),
  createCase: (scenario: Scenario, seed: number, key: string) =>
    json<CaseCreated>("/api/cases", { method: "POST", body: { scenario, seed }, key }),
  graph: (caseId: number, version: number, signal?: AbortSignal) =>
    json<GraphPayload>(`/api/cases/${caseId}/graph`, { query: { version }, signal }),
  records: (caseId: number, version: number, ids?: string[], signal?: AbortSignal) =>
    json<RecordsPayload>(`/api/cases/${caseId}/records`, { query: { version, ids }, signal }),
  investigate: (caseId: number, body: { wallet: string; start_utc: string; end_utc: string; expected_version: number }, key: string) =>
    json<RunSummary>(`/api/cases/${caseId}/investigate`, { method: "POST", body, key }),
  runs: (caseId: number, signal?: AbortSignal) => json<RunSummary[]>(`/api/cases/${caseId}/runs`, { signal }),
  run: (caseId: number, runId: string, signal?: AbortSignal) =>
    json<RunDetail>(`/api/cases/${caseId}/runs/${runId}`, { signal }),
  findings: (caseId: number, runId: string, signal?: AbortSignal) =>
    json<FindingsPayload>(`/api/cases/${caseId}/findings`, { query: { run_id: runId }, signal }),
  events: (caseId: number, runId: string, afterSeq: number, signal?: AbortSignal) =>
    json<EventsPayload>(`/api/cases/${caseId}/events`, { query: { run_id: runId, after_seq: afterSeq }, signal }),
  releaseEvidence: (caseId: number, fixture_id: string, expected_version: number, key: string) =>
    json<EvidenceReleased>(`/api/cases/${caseId}/evidence`, { method: "POST", body: { fixture_id, expected_version }, key }),
  review: (caseId: number, run_id: string, decision: "accept" | "return", note: string, key: string) =>
    json<Review & { run_id: string }>(`/api/cases/${caseId}/review`, { method: "POST", body: { run_id, decision, note }, key }),
  reportJson: async (caseId: number, runId: string) => {
    const res = await raw(`/api/cases/${caseId}/report`, { query: { run_id: runId, format: "json" } });
    const text = await res.text();
    return { text, snapshot: JSON.parse(text) as ReportSnapshot, sha256: res.headers.get("X-Report-SHA256") };
  },
  // HTML is handled as text, never parsed as JSON and never injected into the app's DOM.
  reportHtml: async (caseId: number, runId: string) => {
    const res = await raw(`/api/cases/${caseId}/report`, { query: { run_id: runId, format: "html" } });
    return await res.text();
  },
  runPassports: (caseId: number, runId: string, signal?: AbortSignal) =>
    json<RunPassports>(`/api/cases/${caseId}/runs/${runId}/passports`, { signal }),
  // evaluation / benchmark
  runEvaluation: (seed: number, key: string) =>
    json<Evaluation>("/api/evaluations/standard", { method: "POST", body: { suite: "cyber01_v2", seed }, key }),
  evaluation: (id: string) => json<Evaluation>(`/api/evaluations/${encodeURIComponent(id)}`),
  runBenchmark: (seeds: number[], repetitions: number, key: string) =>
    json<Benchmark>("/api/benchmarks", { method: "POST", body: { suite: "cyber01_v2", seeds, repetitions }, key }),
  benchmark: (id: string) => json<Benchmark>(`/api/benchmarks/${encodeURIComponent(id)}`),
  // agents
  agents: () => json<AgentSummary[]>("/api/agents"),
  agentPassport: (agentId: string) => json<AgentPassport>(`/api/agents/${encodeURIComponent(agentId)}/passport`),
  verifyPassport: (signed_jws: string) =>
    json<VerifyResult>("/api/agents/passports/verify", { method: "POST", body: { signed_jws } }),
};

export function describeError(e: unknown): string {
  if (e instanceof ApiError) {
    const hint: Record<number, string> = {
      0: "Offline", 401: "Session ended", 403: "Denied", 404: "Not found", 409: "Conflict", 413: "Too large",
      422: "Invalid input", 429: "Slow down", 503: "Service unavailable",
    };
    return `${hint[e.status] ?? "Error"}: ${e.message} (${e.code}${e.requestId ? ` · ${e.requestId}` : ""})`;
  }
  return e instanceof Error ? e.message : String(e);
}

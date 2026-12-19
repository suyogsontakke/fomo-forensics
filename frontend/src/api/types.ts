// Wire types for API v1.2. They mirror backend/schemas.py and the route payloads; the OpenAPI document at
// /openapi.json is the source of truth (see src/api/contract.test.ts for the operation list check).

export type Scenario = "shared_payment_hub" | "missing_history" | "normal_payments";
export type RunStatus = "queued" | "running" | "completed" | "failed";
export type AgentId = "l" | "light" | "near" | "watari";

export interface ApiErrorBody {
  error: { code: string; message: string; details: Record<string, unknown> };
  request_id: string;
}

export interface Token { access_token: string; token_type: "bearer"; expires_in: number }
export interface User { id: number; username: string }

export interface Scope { wallet: string; start_utc: string; end_utc: string }

export interface RunSummary {
  run_id: string;
  case_id: number;
  status: RunStatus;
  dataset_version: number;
  scope: Scope;
  trigger: string;
  retry_count: number;
  error_code: string | null;
  error_message: string | null;
  created_at: string;
  started_at: string | null;
  finished_at: string | null;
  policy_version: number;
  engine_revision: string;
}

export interface Review { review_id: number; decision: "accept" | "return"; note: string; created_at: string; analyst: string }

export interface RunDetail extends RunSummary {
  reviews: Review[];
  report_sha256: string | null;
  pinned_passports: { agent_id: AgentId; passport_id: string; revision: number }[];
  is_latest_for_version: boolean;
  reviewable: boolean;
}

export interface CaseSummary {
  case_id: number;
  scenario: Scenario;
  seed: number;
  current_version: number;
  created_at: string;
  brief: string;
  suggested_scope: Scope;
  releasable: string[];
  references?: ReferenceSummary[];
  released: string[];
  latest_run: RunSummary | null;
  transfer_count: number;
}

export interface CaseCreated { case_id: number; dataset_version: number }

export interface GraphNode { id: string; label: string; in_count: number; out_count: number }
export interface GraphEdge {
  id: string; source: string; target: string; amount_minor: number; unit: string;
  timestamp_utc: string; parallel_index: number;
}
export interface GraphPayload { case_id: number; dataset_version: number; nodes: GraphNode[]; edges: GraphEdge[] }

export interface TransferRecord {
  record_id: string; record_type: "transfer"; tx_id: string; from_wallet: string; to_wallet: string;
  amount_minor: number; amount_display: string; unit: string; timestamp_utc: string; observed_utc: string;
  received_utc: string; source: string; introduced_version: number;
}
export interface ContextRecord {
  record_id: string; record_type: "context" | "coverage_gap"; kind: "context" | "coverage_gap"; wallet_id: string;
  category: string; summary: string; source: string; observed_utc: string; received_utc: string;
  details: Record<string, unknown>; introduced_version: number;
}
export interface ReferenceSource {
  url: string; title: string | null; status_code: number | null; scrape_id: string | null;
  markdown_sha256: string | null; markdown_chars: number | null;
}
/** Public typology guidance fetched by the operator with Olostep. General: it has no wallet. */
export interface ReferenceRecord {
  record_id: string; record_type: "reference"; kind: "reference"; wallet_id: null; category: string; summary: string;
  source: string; observed_utc: string; received_utc: string; introduced_version: number;
  details: {
    topic: string; title: string; task: string; provider: string; endpoint: string; answer_id: string | null;
    retrieved_utc: string; summary: string | null; legitimate_indicators: string[]; distinguishing_records: string[];
    limitations: string | null; not_found_fields: string[]; sources: ReferenceSource[]; entry_sha256: string;
  };
}
export type EvidenceRecord = TransferRecord | ContextRecord | ReferenceRecord;
export interface ReferenceSummary { record_id: string; title: string; retrieved_utc: string; source_count: number; provider: string }
export interface RecordsPayload { case_id: number; dataset_version: number; records: EvidenceRecord[]; missing_ids: string[] }

export type AlternativeStatus = "plausible" | "contradicted" | "untested";
export interface Alternative {
  alternative_id: string; claim: string; status: AlternativeStatus; record_ids: string[];
  supporting_ids: string[]; contradicting_ids: string[]; rationale: string; distinguishing_evidence: string;
  /** Public references cited as guidance only; never support. */
  reference_ids?: string[]; reference_guidance?: string[];
}
export interface Provenance { agent: AgentId; passport_id: string; revision: number; action: string }
export interface Finding {
  finding_id: string; dataset_version: number; claim: string; record_ids: string[]; alternatives: Alternative[];
  uncertainty: string[]; status: "supported_observation" | "unverified" | "insufficient_evidence";
  provenance: Provenance[]; facts: Record<string, unknown>; checks: Record<string, boolean>; paths: string[][];
}
export interface FindingsPayload {
  case_id: number; run_id: string; run_status: RunStatus; dataset_version: number; findings: Finding[];
}

export interface RunEvent {
  seq: number; type: string; agent: AgentId | null; tool: string | null; decision: string | null;
  record_ids: string[]; outcome: string | null; rationale: string | null; created_at: string;
}
export interface EventsPayload { case_id: number; run_id: string | null; run_status: RunStatus | null; events: RunEvent[]; next_seq: number }

export interface EvidenceReleased { dataset_version: number; run_id: string | null; status: RunStatus | null; duplicate: boolean }

export interface ReportSnapshot {
  product: string; report_type: "verified" | "baseline"; generated_at: string; scope: Scope & { dataset_version: number };
  observed: { scoped_record_ids: string[]; inbound_count: number; inbound_minor: number; outbound_count: number;
              outbound_minor: number; paths: string[][]; paths_truncated: boolean; ambiguous_ties: string[][];
              limits: Record<string, number> };
  findings: Finding[]; no_review_worthy_pattern: boolean; retry_count: number; statement: string;
  passports: { agent_id: AgentId; passport_id: string; revision: number }[];
  gate: { checks: number; denied: number; gate_ms?: number };
}

export interface Eligibility { signature_valid?: boolean; authorized: boolean; status: string; reason_code: string; checked_at: string }
export interface AgentSummary {
  agent_id: AgentId; name: string; role: string; passport_id: string; capabilities: string[]; responsibility: string;
  revision: number | null; status: string | null; expires_at: string | null; eligibility: Eligibility | null;
}
export interface PassportClaims {
  iss: string; aud: string; sub: string; passport_id: string; revision: number; jti: string; role: string; team: string;
  capabilities: string[]; mode: string; policy_version: number; engine_revision: string; iat: number; exp: number;
}
export interface AgentPassport {
  agent_id: AgentId; name: string; role: string; responsibility: string; passport_id: string; revision: number;
  status: string; kid: string; issued_at: string; expires_at: string; revoked_at: string | null; claims: PassportClaims;
  signed_jws: string; eligibility: Eligibility & { signature_valid: boolean };
  history: { passport_id: string; revision: number; status: string; issued_at: string; expires_at: string; revoked_at: string | null; kid: string }[];
}
export interface VerifyResult {
  signature_valid: boolean; authorized: boolean; status: string; reason_code: string; checked_at: string;
  claims: PassportClaims | null;
}
export interface RunPassports {
  case_id: number; run_id: string;
  passports: { agent_id: AgentId; passport_id: string; revision: number; pinned_at: string; claims: PassportClaims;
               historical_signature_valid: boolean; current_eligibility: Eligibility }[];
  stamps: { seq: number; agent_id: AgentId; passport_id: string; revision: number; capability: string; tool: string;
            decision: "allow" | "deny"; reason_code: string; record_ids: string[]; duration_ms: number; created_at: string }[];
}

export interface EvalCheck { id: string; name: string; passed: boolean; expected: string; actual: string; evidence: Record<string, unknown>; duration_ms: number }
export interface Evaluation {
  evaluation_id: string; suite: string; seed: number; status: "running" | "completed" | "failed"; passed: number | null;
  total: number | null; created_at: string; finished_at: string | null;
  results: { suite: string; seed: number; passed: number; total: number; checks: EvalCheck[]; error?: string } | null;
}

export interface Ratio { num: number; den: number }
export interface ModeMetrics {
  trials: number; runs: number; completion_rate: Ratio; latency_ms_median: number | null; latency_ms_p95: number | null;
  latency_samples: number; citation_accuracy: Ratio; alternatives_coverage: Ratio; revision_pass_rate: Ratio;
  failures: number; gate_checks: number; gate_denials: number; gate_ms_total: number;
}
export interface BenchObservation {
  mode: "baseline" | "full"; seed: number; trial: number; repetition: number; order: string[]; completed: boolean;
  latency_ms: number[]; findings: number; citations_ok: number; with_alternatives: number; revision_pass: boolean;
  failures: number; gate_checks: number; gate_denials: number; gate_ms: number;
  runs: { run_id: string; status: RunStatus; error_code: string | null }[];
}
export interface Benchmark {
  benchmark_id: string; suite: string; seeds: number[]; repetitions: number; status: "running" | "completed" | "failed";
  created_at: string; finished_at: string | null;
  results: { metrics: Record<"baseline" | "full", ModeMetrics>; observations: BenchObservation[];
             environment: Record<string, unknown>; definitions: string; limitations: string; error?: string } | null;
}

export interface Health { status: "ok" | "unhealthy"; product: string; checks: Record<string, { ok: boolean; detail?: string; revision?: string }> }

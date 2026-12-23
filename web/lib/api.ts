// Typed client for the read-only MedGraph FastAPI backend (built-in fetch only).
// Every function mirrors one backend route; a non-2xx response or a network
// failure throws ApiError.

/**
 * Where data comes from, fixed at build time:
 * - "live" (default): the FastAPI backend at API_BASE_URL.
 * - "static": the JSON snapshot in public/snapshot, for a hosted demo with no
 *   backend. The agent is not available in this mode.
 */
export const DATA_MODE: "live" | "static" = process.env.NEXT_PUBLIC_DATA_MODE === "static" ? "static" : "live";

// Loaded only in static mode, so the live build never fetches snapshot code.
const snapshot = () => import("./snapshot");
export type { RecordedAgentExamples, RecordedAgentRun } from "./snapshot";

export const API_BASE_URL = (
  process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000"
).replace(/\/+$/, "");

/** The 9 ontology classes the backend maps to tables. */
export const CLASS_NAMES = [
  "Department",
  "HospitalSite",
  "FieldServiceEngineer",
  "ProductSystem",
  "Part",
  "ServiceProcedure",
  "KnowledgeArticle",
  "Incident",
  "WorkOrder",
] as const;
export type ClassName = (typeof CLASS_NAMES)[number];

export function isClassName(value: string): value is ClassName {
  return (CLASS_NAMES as readonly string[]).includes(value);
}

/** Same rule the backend enforces on entity IDs (e.g. SYS-005, PART-0023). */
export const ENTITY_ID_PATTERN = /^[A-Z]+-[0-9]+$/;

// --- Response types (match backend/src/medgraph/api) -----------------------------

/** GET /health: liveness only. Says nothing about the data. */
export type Health = { status: string };

/** Identity of a dataset, as GET /ready and the static snapshot report it. */
export type DatasetIdentity = {
  id: string;
  version: string;
  seed: number;
  fingerprint: string;
  graph_fingerprint: string;
  ontology_fingerprint: string;
  reasoner_profile: string;
};

/**
 * GET /ready: whether the knowledge routes serve (HTTP 200 when "ready", 503 otherwise).
 * "mismatch": the source holds other data than expected. "unavailable": it could not be
 * read. "unverified": there was nothing to check it against.
 */
export type Readiness = {
  status: "ready" | "mismatch" | "unavailable" | "unverified";
  mode: string;
  checked_at: string;
  source_available: boolean;
  dataset: DatasetIdentity | null;
  found: { fingerprint: string; known_as: string | null } | null;
  graph: { ready: boolean; asserted?: number; inferred?: number; fingerprint?: string };
  validation: { status: string; scope: string } | null;
  agent_runtime: { provider: string; model: string; status: string };
  reasons: string[];
};

/** Row from GET /entities/{class} and GET /search. */
export type EntitySummary = { id: string; class: ClassName; label: string };

export type Relationship = {
  direction: "outgoing" | "incoming";
  predicate: string; // e.g. "med:partOf"
  class: ClassName;
  id: string;
};

/** GET /entities/{class}/{id}: stored fields plus directly related entities. */
export type EntityDetail = {
  entity: { id: string; class: ClassName } & Record<string, unknown>;
  relationships: Relationship[];
};

/** A triple as compact CURIE strings, e.g. { s: "id:Part/PART-0004", p: "med:dependsOn", o: "id:Part/PART-0005" }. */
export type Triple = { s: string; p: string; o: string };

export type InferredFact = {
  triple: Triple;
  rule: string; // "R1" transitive, "R2" inverse, "R3" subclass
  from: Triple[];
  axioms: Triple[];
};

/** GET /reason/{class}/{id}: asserted facts and inferred facts with proofs. */
export type Reasoning = { entity: string; asserted: Triple[]; inferred: InferredFact[] };

/** One agent tool call: the validated args and either its result or an error. */
export type AgentTraceEntry = {
  tool: string;
  args: Record<string, unknown> | string;
  result?: Record<string, unknown>;
  error?: string;
  /** "route": a deterministic route made the call; "model": the model asked for it. */
  origin?: "route" | "model";
  /** The same call already ran in this request; its result was reused. */
  cached?: boolean;
};

/** Claim types the verifier checks (backend medgraph.verification.contracts). */
export type ClaimStatus =
  | "supported"
  | "contradicted"
  | "insufficient_evidence"
  | "invalid_reference"
  | "ambiguous"
  | "stale_evidence"
  | "unsupported_claim_type"
  | "verification_error";

export type ResponseStatus =
  | "answered"
  | "partially_answered"
  | "not_found"
  | "insufficient_evidence"
  | "clarification_needed"
  | "out_of_scope"
  | "verification_failed";

/** One atomic statement the model proposed. Not trusted until its result says "supported". */
export type AgentClaim = {
  claim_id: string;
  claim_type: string;
  subject: string;
  predicate: string | null;
  object: unknown;
  basis: "stated" | "inferred" | "any";
  direction: "outgoing" | "incoming";
  scope: "subset" | "complete" | "exact" | "at_least" | null;
  evidence_refs: string[];
  dataset_identity: string | null;
};

export type ClaimResult = {
  claim: AgentClaim;
  status: ClaimStatus;
  reason: string;
  evidence_used: string[];
  evidence_provenance: "cited" | "resolved_by_verifier" | "none";
  world: "closed" | "open" | null;
  proof: { rule: string; premises: string[][]; axioms: string[][] } | null;
  /** Template text; set only for supported claims. */
  rendered: string | null;
};

export type Citation = {
  evidence_id: string;
  evidence_type: string;
  source_entity: string;
  summary: string;
  tool: string;
  tool_call_id: string;
  location: string;
};

export type VerificationSummary = {
  proposed: number;
  supported: number;
  withheld: number;
  by_status: Record<string, number>;
  verifier: string;
};

/**
 * POST /agent: an answer rendered from verified claims only, the claims with
 * their statuses, the evidence behind them and the tool calls. `grounded` is
 * the older ID-only check, kept for compatibility: it does not mean correct.
 */
export type AgentAnswer = {
  response_status: ResponseStatus;
  answer: string;
  claims: ClaimResult[];
  citations: Citation[];
  verification_summary: VerificationSummary;
  limitations: string[];
  dataset_identity: Record<string, unknown> | null;
  trace: AgentTraceEntry[];
  steps: number;
  grounded: boolean;
  /** agent-response/3: how the answer was produced. "deterministic" made no model call. */
  route: { kind: "deterministic" | "model"; name: string; reason: string };
  question: ({ references: AgentReference[] } & Record<string, unknown>) | null;
  relevance: { status: "relevant" | "partially_relevant" | "not_relevant" | "not_checked"; off_question: string[] };
  completeness: {
    status: "complete" | "partial" | "not_started" | "none";
    asked?: string[];
    answered?: string[];
    missing?: string[];
    unavailable?: string[];
  } | null;
  execution: { total_ms: number; model_calls: number; tool_calls: number; source_queries: number } & Record<string, unknown>;
};

/** One thing the question named, as the resolver read it. */
export type AgentReference = {
  text: string;
  kind: string;
  status: "resolved" | "ambiguous" | "unresolved" | "not_found";
  entity_id: string | null;
  candidates: string[];
};

// agent-response/3. An older backend lacks route, relevance and completeness and is refused with a message.
const AGENT_FIELDS = [
  "response_status",
  "answer",
  "claims",
  "citations",
  "verification_summary",
  "limitations",
  "route",
  "relevance",
  "completeness",
  "execution",
] as const;

/** Reject a response in another shape (an older backend, say) instead of showing it as verified. */
export function parseAgentAnswer(data: unknown): AgentAnswer {
  const value = data as Record<string, unknown> | null;
  const missing = AGENT_FIELDS.filter((key) => value === null || typeof value !== "object" || !(key in value));
  if (missing.length) {
    throw new Error(`The agent response is missing ${missing.join(", ")}: the backend may be older than this page.`);
  }
  return value as unknown as AgentAnswer;
}

// --- Errors ------------------------------------------------------------------------

export class ApiError extends Error {
  constructor(
    /** HTTP status, or 0 when the backend could not be reached at all. */
    readonly status: number,
    /** FastAPI's `detail` (or the network error message). */
    readonly detail: string,
    readonly url: string,
  ) {
    super(status ? `HTTP ${status}: ${detail}` : `Network error: ${detail}`);
    this.name = "ApiError";
  }
}

function describeDetail(body: unknown, fallback: string): string {
  if (body && typeof body === "object" && "detail" in body) {
    const detail = (body as { detail: unknown }).detail;
    return typeof detail === "string" ? detail : JSON.stringify(detail); // 422 gives a list
  }
  return fallback;
}

async function request<T>(
  path: string,
  query?: Record<string, string | number>,
  options: { method?: "GET" | "POST"; json?: unknown } = {},
): Promise<T> {
  const url = new URL(API_BASE_URL + path);
  for (const [key, value] of Object.entries(query ?? {})) url.searchParams.set(key, String(value));

  const headers: Record<string, string> = { Accept: "application/json" };
  if (options.json !== undefined) headers["Content-Type"] = "application/json";

  let response: Response;
  try {
    response = await fetch(url, {
      method: options.method ?? "GET",
      headers,
      body: options.json === undefined ? undefined : JSON.stringify(options.json),
      cache: "no-store",
    });
  } catch (error) {
    throw new ApiError(0, error instanceof Error ? error.message : String(error), url.toString());
  }
  const body: unknown = await response.json().catch(() => null);
  if (!response.ok) {
    throw new ApiError(response.status, describeDetail(body, response.statusText), url.toString());
  }
  return body as T;
}

const segment = encodeURIComponent;

// --- Endpoints -----------------------------------------------------------------------

export function health(): Promise<Health> {
  if (DATA_MODE === "static") return Promise.resolve({ status: "static" });
  return request<Health>("/health");
}

/** GET /ready. A 503 still carries a readiness report, so it resolves rather than throws. */
export async function readiness(): Promise<Readiness> {
  const url = API_BASE_URL + "/ready";
  let response: Response;
  try {
    response = await fetch(url, { headers: { Accept: "application/json" }, cache: "no-store" });
  } catch (error) {
    throw new ApiError(0, error instanceof Error ? error.message : String(error), url);
  }
  const body: unknown = await response.json().catch(() => null);
  if ((response.ok || response.status === 503) && body && typeof body === "object" && "status" in body) {
    return body as Readiness;
  }
  throw new ApiError(response.status, describeDetail(body, response.statusText), url);
}

export function listEntities(className: ClassName, limit = 50): Promise<EntitySummary[]> {
  if (DATA_MODE === "static") return snapshot().then((s) => s.listEntities(className, limit));
  return request<EntitySummary[]>(`/entities/${segment(className)}`, { limit });
}

export function getEntity(className: ClassName, id: string): Promise<EntityDetail> {
  if (DATA_MODE === "static") return snapshot().then((s) => s.getEntity(className, id));
  return request<EntityDetail>(`/entities/${segment(className)}/${segment(id)}`);
}

export function search(q: string, limit = 25): Promise<EntitySummary[]> {
  if (DATA_MODE === "static") return snapshot().then((s) => s.search(q, limit));
  return request<EntitySummary[]>("/search", { q, limit });
}

export function reason(className: ClassName, id: string): Promise<Reasoning> {
  if (DATA_MODE === "static") return snapshot().then((s) => s.reason(className, id));
  return request<Reasoning>(`/reason/${segment(className)}/${segment(id)}`);
}

/**
 * Ask the agent (POST /agent). Needs the backend's local LLM (Ollama):
 * throws ApiError 503 if it is unreachable, 504 if it times out, 422 for an
 * invalid question (empty or over 500 characters). In static mode there is no
 * agent: this rejects with 503 and never calls anything.
 */
export function ask(question: string): Promise<AgentAnswer> {
  if (DATA_MODE === "static") {
    return Promise.reject(
      new ApiError(503, "The live agent runs locally against a local model and is not part of this hosted demo.", "/agent"),
    );
  }
  return request<unknown>("/agent", undefined, { method: "POST", json: { question } }).then(parseAgentAnswer);
}

/** Static mode only: real agent runs recorded from the local stack, shown as recordings. */
export function recordedAgentExamples(): Promise<import("./snapshot").RecordedAgentExamples> {
  return snapshot().then((s) => s.recordedAgentExamples());
}

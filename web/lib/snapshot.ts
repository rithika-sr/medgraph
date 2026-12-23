// Static data source for the standalone demo (NEXT_PUBLIC_DATA_MODE=static).
// Reads the JSON under public/snapshot, written by `uv run python -m
// medgraph.snapshot` from the same API routes the live backend serves, and
// mirrors the backend's validation and error messages.

import {
  ApiError,
  CLASS_NAMES,
  ENTITY_ID_PATTERN,
  isClassName,
  parseAgentAnswer,
  type AgentAnswer,
  type ClassName,
  type DatasetIdentity,
  type EntityDetail,
  type EntitySummary,
  type Reasoning,
} from "./api";

const BASE = "/snapshot";
const MAX_LIMIT = 500; // backend repository.MAX_LIMIT

/** One recorded run of the local agent, stored by `medgraph.snapshot --agent-examples`. */
export type RecordedAgentRun = { question: string; result: AgentAnswer };
export type RecordedAgentExamples = {
  /** Response contract of the recorded runs; older recordings are not shown as verified. */
  contract: string;
  recorded_on: string;
  model: string;
  /** Source the recording API read: "offline" or "snowflake". */
  source: string;
  /** Identity of the dataset the recording API had verified. */
  dataset: DatasetIdentity;
  tools: string[];
  note: string;
  runs: RecordedAgentRun[];
};

async function load<T>(rel: string, notFound?: string): Promise<T> {
  const url = `${BASE}/${rel}`;
  let response: Response;
  try {
    response = await fetch(url, { cache: "force-cache" });
  } catch (error) {
    throw new ApiError(0, error instanceof Error ? error.message : String(error), url);
  }
  if (response.status === 404) throw new ApiError(404, notFound ?? "Not Found", url);
  if (!response.ok) throw new ApiError(response.status, response.statusText, url);
  return (await response.json()) as T;
}

function requireClass(className: string): void {
  if (!isClassName(className)) {
    throw new ApiError(400, `Unknown class '${className}'. Expected one of: ${CLASS_NAMES.join(", ")}`, className);
  }
}

function requireId(id: string): void {
  if (!ENTITY_ID_PATTERN.test(id)) throw new ApiError(422, `entity id must match ${ENTITY_ID_PATTERN.source}`, id);
}

function requireLimit(limit: number): void {
  if (!Number.isInteger(limit) || limit < 1 || limit > MAX_LIMIT) {
    throw new ApiError(422, `limit must be between 1 and ${MAX_LIMIT}`, String(limit));
  }
}

const segment = encodeURIComponent;

export async function listEntities(className: ClassName, limit: number): Promise<EntitySummary[]> {
  requireClass(className);
  requireLimit(limit);
  // Files hold every row ordered by id, so a slice equals ORDER BY id LIMIT n.
  return (await load<EntitySummary[]>(`entities/${segment(className)}.json`)).slice(0, limit);
}

export function getEntity(className: ClassName, id: string): Promise<EntityDetail> {
  requireClass(className);
  requireId(id);
  return load<EntityDetail>(`entity/${segment(className)}/${segment(id)}.json`, `${className} ${id} not found`);
}

export function reason(className: ClassName, id: string): Promise<Reasoning> {
  requireClass(className);
  requireId(id);
  return load<Reasoning>(`reason/${segment(className)}/${segment(id)}.json`, `${className} ${id} not found`);
}

/** Same rule as the backend SQL: case-insensitive substring on the label, ordered by class then id. */
export async function search(q: string, limit: number): Promise<EntitySummary[]> {
  if (q.length < 1 || q.length > 100) throw new ApiError(422, "q must be 1 to 100 characters", q);
  requireLimit(limit);
  const needle = q.toLowerCase();
  const index = await load<EntitySummary[]>("search-index.json"); // already ordered by class, id
  return index.filter((row) => row.label.toLowerCase().includes(needle)).slice(0, limit);
}

export function recordedAgentExamples(): Promise<RecordedAgentExamples> {
  return load<RecordedAgentExamples>("agent-examples.json").then((record) => ({
    ...record,
    runs: record.runs.map((run) => ({ ...run, result: parseAgentAnswer(run.result) })),
  }));
}

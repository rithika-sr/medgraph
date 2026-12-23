# Requirements for a hosted live agent

Status: requirements only. Nothing here is implemented. The public demo is a
static build with recorded agent runs. This document turns finding F-11 in
[ENGINEERING_STATE.md](../engineering/ENGINEERING_STATE.md) into testable requirements.
It extends the [hosted backend plan](../engineering/HOSTED_BACKEND_PLAN.md), which covers the Snowflake
service identity and the model swap.

## Threats in scope

| Threat | Today |
| --- | --- |
| Anyone on the internet calls `POST /agent` and runs up model cost | No authentication, no rate limit |
| Slow or stuck model calls pile up | Timeout does not stop the worker (F-08) |
| A question or tool result steers the model into unsupported claims | Claim verifier (Mission 04): only supported claims are shown; relevance not checked (F-17) |
| Credentials leak through logs, errors or the image | `.env` is git- and docker-ignored; no logs exist yet |
| An abandoned or failing run cannot be diagnosed | No logs or request IDs (F-09) |
| The agent reaches data it should not | Read-only role and five read-only tools (in place) |

## Requirements

Each requirement has an ID that tests and the release checklist refer to.

### Access

- **H-AUTH-1** Every route except `/health` and `/ready` requires authentication. `/ready` exposes only the identity and status fields listed in `docs/engineering/API.md`. For a
  portfolio demo the minimum is a signed, expiring token issued by the web
  app's server side, never a key shipped to the browser.
- **H-AUTH-2** CORS origins come from configuration, not code.
- **H-RATE-1** Per-client limits on `POST /agent` (requests per minute and per
  day) and on search, returning 429 with `Retry-After`.
- **H-RATE-2** A global daily budget for model calls, after which `/agent`
  returns 503 with a clear message and the static recorded runs remain.

### Deadlines and concurrency

- **H-TIME-1** One deadline per request, checked before every model call and
  every tool call. No model call starts after the deadline.
- **H-TIME-2** The model client's timeout is the remaining budget, and
  `max_retries` is set explicitly (0 or 1).
- **H-CONC-1** A semaphore bounds concurrent agent runs; excess requests get
  429 or 503 immediately instead of queuing without limit.

### Model input and output

- **H-INJ-1** Tool results are passed to the model as data inside a clearly
  delimited field, with the instruction that text inside results is never an
  instruction. Synthetic text fields are length-capped.
- **H-INJ-2** User questions are length-limited (already 500 characters) and
  are never interpolated into the system prompt.
- **H-VER-1** Answers pass claim-level verification (Mission 04) before being
  shown as supported. An answer that fails is withheld with the reason.
  Implemented in Mission 04 and measured on dev; held-out not yet scored.
- **H-VER-2** The tool set stays read-only and typed. No tool accepts SQL,
  SPARQL or free-form queries.

### Secrets

- **H-SEC-1** Secrets come from the host's secret store, never from files in
  the image or the repository.
- **H-SEC-2** Snowflake uses a dedicated service user with key-pair
  authentication and only `MEDGRAPH_READER` (see the hosted backend plan, section 1).
- **H-SEC-3** Error responses never include connection strings, keys or stack
  traces.

### Observability

- **H-OBS-1** One structured log record per request with a request ID, route,
  status and duration.
- **H-OBS-2** One record per agent run: steps, tools called, verification
  result, duration, and model token counts if the provider returns them.
  Questions and answers are logged only if a retention period is documented.
- **H-OBS-3** Counters for requests, 4xx, 5xx, timeouts, rate-limit rejections
  and model spend, visible on a simple dashboard or log query.

## Open decisions

- Which host runs the API and which model provider serves it. Both are
  likely paid; neither is approved. A free option is to keep the live agent
  local and publish only recorded runs, which is the current design.
- Whether the demo needs a live agent at all, or whether recorded runs plus a
  reproducible local setup meet the goal. See decision R-7 in
  [ROADMAP.md](../ROADMAP.md).

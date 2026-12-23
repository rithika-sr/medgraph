# ADR 0003: Host the demo as a static snapshot, chosen at build time

- Status: Accepted
- Recorded: 2026-12-23, after the fact.

## Context

The full stack needs a Snowflake account, credentials and a local LLM. A public
demo should not hold credentials, should not spend warehouse credits per
visitor, and should not expose an unauthenticated agent endpoint. It should
still show real data, real reasoning output and real agent behaviour.

## Decision

- `backend/src/medgraph/snapshot.py` writes the responses of the real GET
  routes, run against an in-memory SQLite copy of the schema loaded with the
  seed-42 data, to `web/public/snapshot/` (519 JSON files). The output is
  committed. `backend/tests/test_snapshot.py` fails when it is stale.
- `web/next.config.ts` sets `NEXT_PUBLIC_DATA_MODE` at build time: the
  environment variable if set, otherwise `static` on Vercel (`VERCEL=1`) and
  `live` everywhere else. `web/lib/api.ts` loads `web/lib/snapshot.ts` only in
  static mode.
- In static mode the agent page does not call any model. It shows three runs
  recorded from the local agent (`--agent-examples`), each labelled
  "Recorded example run · not a live call".

## Consequences

- The hosted demo has no backend, no database connection and no secrets.
- Entity pages, search and proofs in the demo are the same data the API would
  return, because they were produced by the same routes.
- The demo agent cannot answer new questions. The page says so.
- The mode cannot change at runtime: a live build whose API is down shows an
  error state rather than falling back to the snapshot. This keeps it obvious
  which data source is in use.
- The snapshot has to be regenerated and committed after changes to the
  generator or the API response shapes.

## Alternatives considered

- **Hosting the API and agent.** Needs authentication, rate limiting, a hosted
  model and a service identity for Snowflake. Planned in the hosted backend plan, not
  built.
- **Runtime fallback to the snapshot.** Rejected because a reviewer could not
  tell whether they were seeing live or recorded data.

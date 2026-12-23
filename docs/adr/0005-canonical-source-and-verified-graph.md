# ADR 0005: One selected source per process, verified against an expected manifest

- Status: Accepted
- Recorded: 2026-12-23, Mission 02, before implementation.
- Supersedes: [ADR 0004](0004-two-read-paths-from-one-seed.md)

## Context

ADR 0004 let the API read entity rows from Snowflake while building the
knowledge graph from `generate_dataset(seed=42)`. The two agreed only because
both came from the same generator. Mission 01 changed the generator and
Snowflake was not reloaded. One API process then served v0 rows next to v1
facts and proofs, and nothing detected it (F-14).

The data is small: 254 entities and 74 relationship rows, about 330 rows in 10
tables. Reading all of them takes one connection and ten SELECTs.

## Options

| Option | What it guarantees | Cost |
| --- | --- | --- |
| A. Keep the generated graph; refuse to serve unless Snowflake's fingerprint matches the generator's | Rows and graph describe the same content at startup | Smallest. The graph still never reads the source, so a correct source edit can only ever be rejected |
| B. Build the graph from rows read through one repository interface (Snowflake live, SQLite offline) | Graph facts are derived from the very rows the entity routes serve | Ten SELECTs at startup; needs a typed row contract because the backends return different types |
| C. Materialize a versioned graph artifact at build time; check its identity at startup | Fast startup, reproducible artifact | Artifact storage and refresh coordination for a graph that builds in well under a second |

## Decision

B for the graph, with A's check against a committed expected manifest, and
C's identity record without C's stored artifact.

1. **One source per process.** `MEDGRAPH_SOURCE=snowflake` (default) or
   `offline`. Snowflake is read with the read-only role. Offline is the
   in-memory SQLite copy that the snapshot builder already uses, filled from
   the generator. Both are read with the same SQL through `repository._select`.
   There is no automatic fallback from one to the other.
2. **Typed row contract.** Every row read from either source is
   canonicalized against a declared schema (columns and types). Missing or
   unexpected columns are errors.
3. **Expected manifest.** `data/manifests/medgraph-v1-seed42.json` is
   committed. It records the dataset identity, per-table and per-row digests,
   the ontology fingerprint, the reasoner profile and the graph fingerprint.
   A test fails if the generator, ontology or reasoner no longer reproduces it.
4. **Startup verification.**
   - The API reads all tables from the selected source and compares them with
     the expected manifest.
   - Only on an exact match does it build the asserted graph from those rows,
     run the reasoner and compare the graph fingerprint.
   - Any difference leaves the knowledge routes closed with HTTP 503 and a
     status of `mismatch`, `unavailable` or `unverified`. `/health` (liveness)
     and `/ready` (readiness detail) stay up.
5. **No repair on startup.** Verification never writes. Reloading Snowflake
   remains a separate, explicitly run command.

## Consequences

- Entity rows, search, facts, proofs and agent tools in one process come
  from one source with one verified identity, or the process does not serve
  them.
- The live API needs Snowflake at startup to become ready. Offline
  development uses `MEDGRAPH_SOURCE=offline` and says so in `/ready`.
- **Not guaranteed:** entity and search routes still query the source on
  each request. A change made in Snowflake after a successful verification
  is not detected until the next verification, which runs at startup and
  again (rate-limited) while the process is not ready. The reload procedure
  therefore ends with an API restart.
- The expected manifest pins one dataset. Accepting a deliberately edited
  Snowflake table means updating the manifest in a reviewed commit. That is
  intended at this stage: there is no workflow for independent source edits.
- Mission 05 (retrieval) and Mission 06 (coverage) can rely on `/ready`
  reporting which dataset their measurements ran against.

## Migration

- No Snowflake schema change.
- Before the reload, the live API reports `mismatch` and refuses knowledge
  routes. That is correct: it holds v0.
- After the reload and a restart it reports `ready`.
- The static demo does not run the API. It is checked at build time against
  the same expected manifest.

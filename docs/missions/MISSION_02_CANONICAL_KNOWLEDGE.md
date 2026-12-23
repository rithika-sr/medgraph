# Mission 02: Canonical knowledge architecture and dataset reconciliation

- **Status:** Two separate completion states.
  - **Local engineering: complete (2026-12-23).** Committed locally, not pushed.
  - **Live verification: complete for Snowflake (2026-12-23).** The owner authorized the reload as scoped in [SNOWFLAKE_RELOAD_PLAN.md section 4](../engineering/SNOWFLAKE_RELOAD_PLAN.md#4-authorization-scope-requested). Snowflake now reconciles as v1 and the live Snowflake suite passes (section 19).
  - **Not re-run after the reload:** the live LLM suite with `MEDGRAPH_SOURCE=snowflake`. It passed on the offline v1 source, which reconciles to the same content fingerprint.
- **Addresses:** F-07 and F-14 in [ENGINEERING_STATE.md](../engineering/ENGINEERING_STATE.md), and the F-06 remainder (the synthetic notice on record pages).
- **Decision record:** [ADR 0005](../adr/0005-canonical-source-and-verified-graph.md)

## 1. Verified before-state (2026-12-23, commit `cd7fa11`)

Each value was reproduced with the command shown, from `backend/`, on Python
3.14.10, uv 0.13.13 and Node 26.14.0.

| Item | Value | Command |
| --- | --- | --- |
| Entities | 254 | `medgraph.manifest` row counts |
| Relationship rows | 74 (APPLIES_TO 12, DEPENDS_ON 30, DOCUMENTS 25, SUPERSEDES 7) | same |
| Stated / inferred facts | 854 / 800 (R1 11, R2 281, R3 508) | `uv run pytest` summary |
| Validation | 0 violations; 14 consistency rules, 21 in all; 20 invalid fixtures | `python -m medgraph.validation --seed 42` |
| Seed questions | 24 | `data/ground_truth/v1/questions.json` |
| Offline tests | 250 passed, 23 skipped, 1 warning | `uv run pytest -q` |
| Web | lint passes; `npm audit` 0 vulnerabilities | `npm run lint`, `npm audit` |
| Generator fingerprint (v1) | `44b905ca8735498e…` | `python -m medgraph.manifest` |
| Snowflake fingerprint | `f44400d208c399cc…` = v0; 5 tables match, 5 differ | `python -m medgraph.manifest --compare-snowflake` (read-only, exit 1) |
| Snowflake session | role `MEDGRAPH_READER`, warehouse `MEDGRAPH_WH`, database `MEDGRAPH_DB` | `SELECT CURRENT_ROLE() ...` |
| Ollama | not answering on port 11434 | `curl localhost:11434/api/tags` |
| Git | `main` 5 commits ahead of `origin/main`, clean | `git status` |

### Type behaviour of the three row sources

Columns are identical across Snowflake, the offline SQLite copy and the
generator. Types are not:

| Column | Generator | Snowflake | SQLite (offline) |
| --- | --- | --- | --- |
| `KNOWLEDGE_ARTICLES.published_on` | `date` | `date` | `str` `2025-01-14` |
| `INCIDENTS.created_at`, `WORK_ORDERS.created_at` | `datetime` | `datetime` (naive, TIMESTAMP_NTZ) | `str` `2025-12-01T03:14:15` |

The Mission 01 fingerprint used `str(value)`. That gives `2025-12-01 03:14:15`
for a datetime and `2025-12-01T03:14:15` for the SQLite string. **Identical
data read from SQLite would therefore fingerprint differently.** Snowflake
was unaffected only because its connector returns the same Python types as
the generator.

## 2. Where each kind of data comes from today

| # | Component | Data consumed | Authoritative source today | Dataset identity | Possible failure | Resolution |
|---|---|---|---|---|---|---|
| 1 | `/entities`, `/entities/{c}/{id}` | attributes, FK and edge-table relationships | Snowflake, per request (`repository.py`) | none checked | serves v0 rows today | gate on verified source |
| 2 | `/search` | labels | Snowflake, per request | none | same | same |
| 3 | `/reason` | stated facts, inferred facts, proofs | `generate_dataset(42)` in the API process, cached | none | v1 facts beside v0 rows (F-14) | build the graph from the verified source's rows |
| 4 | Agent `search_entities`, `get_entity`, `list_entities` | rows | Snowflake | none | same as 1 | gated with the API |
| 5 | Agent `reason_about`, `get_relationship` | facts, proofs | generator (via `/reason` code) | none | same as 3 | same as 3 |
| 6 | Static snapshot JSON | every GET response | generator → SQLite → real routes, at build time | v1 fingerprint in `manifest.json` (Mission 01) | stale if the generator changes; caught by `test_snapshot.py` | add graph and ontology identity; check against the expected manifest |
| 7 | Recorded agent runs | tool results, answer | recorded live, then committed | none recorded | stale after data changes | replay test (Mission 01) plus dataset identity on new recordings |
| 8 | Validator, consistency scripts | rows | generator | seed only | none at runtime | unchanged |
| 9 | Loader | rows | generator | fingerprint printed by `--dry-run` | loads whatever the code generates | unchanged; post-load check |

Rows 1 to 5 show the unintended divergence: one API process serves two
datasets. Rows 6 to 9 are legitimate offline or build-time uses of the
generator.

## 3. Alternatives and decision

Compared in [ADR 0005](../adr/0005-canonical-source-and-verified-graph.md):

- **A:** keep two paths, plus a startup manifest check.
- **B:** build the graph from the source's rows.
- **C:** an identity record per source.

**Chosen:** B for where the graph comes from, A's committed expected manifest
as the thing to check against, and C's identity record without a stored
artifact. One process reads one source (`MEDGRAPH_SOURCE=snowflake` or
`offline`), checks it, and builds the graph from the rows it checked.

The offline source is generated from the seed, not stored in the repository:
it is an in-memory SQLite copy filled by `generate_dataset(42)`. It is not
described as repository-backed data anywhere. What the repository holds is
the expected manifest it must match.

Rejected for now: storing a metadata table in Snowflake. A declared label is
weaker than the content fingerprint, which is computed from the rows
themselves, and the table would need DDL and grant changes. ADR 0004 is
marked superseded.

## 4. Dataset identity contract

`backend/src/medgraph/manifest.py`, written to
`data/manifests/medgraph-v1-seed42.json` (manifest format 2). No field
depends on when it was computed.

| Field | Value (v1, seed 42) |
| --- | --- |
| `dataset.id`, `version`, `seed` | `medgraph-synthetic-field-service`, `v1`, `42` |
| `dataset.schema_version`, `catalog_version`, `generator` | `1`, `v1`, `medgraph.synthetic_data.generate_dataset` |
| `content.canonicalization` | `medgraph-canon/1` |
| `content.fingerprint` | `44b905ca8735498e82c74f5d047923f5e985c030bf9fc93caf4a6fb6277be5ff` |
| `content.tables.<T>` | rows, table fingerprint, and a 16-hex digest per row keyed by primary key |
| `counts` | 254 entities, rows per table, relationships per code |
| `ontology.fingerprint` | `fad3bfec…` over `medgraph.ttl` and `shapes.ttl` as canonical N-Triples |
| `reasoning` | profile `medgraph-reasoner/1: …`, 854 asserted, 800 inferred, by rule, graph fingerprint `0809864c…` over asserted triples and every proof |
| `validation` | `passed`, 0 violations; schema, consistency, inference and ground-truth v1 rules |
| `derived_substitutions` | empty for seed 42 |

The snapshot's `manifest.json` and `GET /ready` both carry the identity
summary: id, version, seed, the three fingerprints and the reasoner profile.

### Canonicalization rules (`medgraph-canon/1`)

| Aspect | Rule |
| --- | --- |
| Columns | Exactly the declared columns per table (`manifest.SCHEMA`); a missing or extra column is a `SchemaError` |
| Strings | Must be `str`; compared byte for byte as UTF-8 |
| Nulls | JSON `null`, distinct from the empty string |
| Dates | `date` or ISO text, written `YYYY-MM-DD` |
| Timestamps | Naive `datetime` or ISO text with a space or `T` separator, written `YYYY-MM-DD HH:MM:SS`; a time zone is rejected |
| Numerics | None in the schema. A numeric column would need a new rule and a new canonicalization version |
| Row text | JSON list of `[column, value]` pairs sorted by column name |
| Row order | Irrelevant: digests are keyed by primary key and the table fingerprint is over sorted digests |
| IDs | The primary key; for relationships the full edge `CODE:SourceClass/SOURCE->TargetClass/TARGET`, so a moved endpoint is a different row |
| Duplicates | A repeated key is a `SchemaError` |
| Dataset | SHA-256 over the sorted (table, fingerprint) pairs |

Coverage: every column of every one of the 10 tables. Row counts are
recorded but never used alone; the comparison is per row.

## 5. Reconciliation

`python -m medgraph.reconcile [--source snowflake|offline] [--json]` and
`reconcile.verify()`:

- Reads every table with explicit columns through `repository._select`, which refuses anything but SELECT.
- Compares every row with the expected manifest and lists missing, unexpected and changed rows per table, marking "(same row count)" where a count check would have passed.
- Names a known dataset by fingerprint (v0).
- Only on an exact match does it check the ontology fingerprint and the reasoner profile ("stale graph"), build the graph from those same rows and compare its fingerprint.

Exit codes are 0 ready, 1 mismatch, 2 unavailable and 3 unverified.
Verification never writes; reloading is `medgraph.load_snowflake`, run
separately.

## 6. Health and readiness

- `GET /health` is unchanged: `{"status": "ok"}`, touching nothing.
- `GET /ready` is new. It answers 200 when ready and 503 otherwise, with the same body either way: status, mode, check time, source availability, expected and found identity, graph readiness and counts, validation status, agent runtime (model and reachability, not its address) and reasons.
- `/entities`, `/search`, `/reason` and `/agent` answer 503 unless the source is ready. The agent never runs then.
- A ready result is kept until restart. Other results are retried at most every 30 seconds.
- In the web app, `readiness()` and the `Readiness` and `DatasetIdentity` types were added to `web/lib/api.ts`. `health()` is kept. The footer indicator reads `/ready`.

## 7. Controlled failures (2026-12-23)

| Case | How | Result |
| --- | --- | --- |
| A consistent | `MEDGRAPH_SOURCE=offline`, real API | `/ready` 200 `ready`; entities 200; `/health` ok |
| B mismatch | `MEDGRAPH_SOURCE=snowflake` (holds v0), real read-only connection | `/ready` 503 `mismatch`, reasons name v0 and the five tables; entities 503; `/health` ok |
| C source unavailable | `SNOWFLAKE_ACCOUNT` pointed at a nonexistent host for one process | `/ready` 503 `unavailable`, `source could not be read (DatabaseError)`, no host or account text; entities 503; no fallback to offline |
| D metadata missing | verification pointed at a nonexistent manifest path | `/ready` 503 `unverified`, `expected manifest is missing`; entities 503 |
| E static mode | static production build, served locally on port 3100 | Article, procedure, part and agent pages work; no request to port 8000 |

## 8. Tests

`cd backend && uv run pytest -q`: **298 passed, 23 skipped, 1 warning** (F-13),
up from 250.

**New, `tests/test_reconcile.py`:**

- match; version mismatch named and unnamed; one changed attribute; equal counts with different contents; changed relationship endpoint;
- row and column reordering; missing and unexpected records; mixed versions; row contract violation;
- missing and malformed manifest; invalid source setting;
- stale ontology, reasoner and graph; stale snapshot identity; a snapshot build that refuses a graph differing from the manifest;
- unavailable source without its error text; Snowflake mode on the same path; offline mode; verification issues SELECT only;
- proof soundness with the PART-0004 to PART-0005 to PART-0001 chain;
- retry timing; recovery without restart;
- 503 on every knowledge route for each failing status; `/ready` identity; startup verification; no secrets in `/ready`; no automatic fallback.

**Rewritten, `tests/test_manifest.py`:** same intent as before, with the
pinned `44b905ca8735498e` kept. Added: the manifest has no timestamps,
the committed manifest is current, the date, timestamp, null and type
rules, column checks, duplicate keys, relationship identity, SQLite
equivalence, and fingerprints for seeds 1, 7, 42 and 123.

**Added, `tests/test_snapshot.py`:** recorded runs carry the expected
dataset identity, model, tool set and grounded answers.

No existing assertion was weakened or removed.

**Live LLM suite** (`MEDGRAPH_LLM_IT=1`, offline v1 source): **8 passed**.

**Live Snowflake suite:** 313 passed, 8 skipped after the reload (section 19).

**Web:** `npm run lint`, `npm run build` and the static build pass;
`npm audit` reports 0 vulnerabilities.

## 9. Static snapshot

Regenerated through the verified offline path. Of 519 files, only
`manifest.json` changed: it now carries the identity summary (id, version,
seed, content, graph and ontology fingerprints, reasoner profile) beside the
same counts. Every entity, reasoning and search file is byte-identical. The
web app reads only `entities` and `graph` from it, which kept their shape.

## 10. Snowflake identity before the reload

Read-only, 2026-12-23:

- Content fingerprint `f44400d208c399cc…` = v0 (generator at `d7634b9`).
- Five tables are identical to v1. Five differ: 12, 25, 25 and 73 changed rows with equal counts, and the relationships go 85 to 74.

The full preflight is in
[SNOWFLAKE_RELOAD_PLAN.md section 2](../engineering/SNOWFLAKE_RELOAD_PLAN.md#2-preflight-report-read-only-2026-12-23).

## 11. Agent and recorded runs

- **Run setup.** Ollama was not running at the start of the mission. It is installed with `qwen2.5:7b` already on disk, so it was started bound to `127.0.0.1` only. No model was downloaded and no provider changed. It was stopped afterwards.
- **Configuration.** Model `qwen2.5:7b` through the OpenAI-compatible endpoint, at most 6 steps. The 5 tools were `get_entity`, `get_relationship`, `list_entities`, `reason_about` and `search_entities`. The data was dataset v1 through the offline source, verified `ready`.
- **Live suite.** The 8 live cases cover:
  - system parts not shown as dependencies;
  - composition;
  - transitive direction;
  - incoming dependencies;
  - inferred Person;
  - a missing entity, through both the agent and the API.

  All 8 passed, in one run each.
- **Recorded runs.** The three example runs were recorded by real execution through a separate API on port 8010 with the offline source. The recorder now refuses to record unless `/ready` reports the expected identity, and stores the source, dataset identity, model and tools.
  - **FSE-001:** restored. The answer is grounded and correct, citing an inferred `med:Person` from `reason_about`.
  - **PART-0004:** the answer is identical to before.
  - **SYS-999:** the wording changed from "in the system" to "in the dataset".

  The replay test passes. The agent page labels each run "synthetic dataset v1".
- **Not claimed.** This is one run per case on one local model. The grounding check remains ID-only (F-03, Mission 04); no claim of comprehensive grounding is made.

## 12. Synthetic-data notice

Knowledge article and service procedure pages show one muted line under the
breadcrumbs: "Synthetic knowledge article (or service procedure) written for
a fictional demo dataset. It is not real service guidance and does not
describe any real device."

- It renders from the URL before data loads, so it shows on direct visits.
- Other record types do not show it.
- Verified on the static build for KA-001, PROC-001 and PART-0004.

## 13. Documentation

- **ADRs:** ADR 0005 added; ADR 0004 marked superseded.
- **Architecture:** `docs/architecture/SYSTEM_DESIGN.md` updated, with diagrams 02 (containers) and 03 (lifecycle) regenerated from `diagrams/source/diagrams.py` to show the implemented path.
- **References:** `docs/engineering/API.md` (`/ready`, 503 semantics) and the reload plan (preflight, exact scope).
- **Guides:** `docs/DEVELOPER_GUIDE.md` (`MEDGRAPH_SOURCE`, reconcile, manifest workflow, troubleshooting) and `docs/security/HOSTED_LIVE_AGENT.md` (`/ready` exposure).
- **State:** `PROJECT_STATE.md`, `ENGINEERING_STATE.md` and `ROADMAP.md`.

## 14. Limitations

- **Change after a successful start:** not detected until restart. The reload procedure restarts the API.
- **Pinned dataset:** the expected manifest pins one dataset and seed. Accepting a deliberate edit to Snowflake means a reviewed manifest commit.
- **Offline source:** generated at runtime from the seed, so it proves only that the generator still produces the manifest's rows.
- **Live LLM on the Snowflake source:** not re-run after the reload; it passed on the offline v1 source, whose content fingerprint is identical.
- **Untyped `/ready` body:** the TypeScript types for `/ready` are hand-written. Nothing checks them against the OpenAPI schema (Mission 10).
- **Probe cost:** the agent runtime probe in `/ready` adds up to 1 second when the model endpoint does not answer.

## 15. Outstanding risks and assignments

| Risk | Mission |
| --- | --- |
| Claim-level grounding (F-03) | 04 |
| Agent timeout does not cancel work; no concurrency bound (F-08) | 10 |
| Python dependency vulnerability scan | 10 |
| Docker image not built | 10 |
| Frontend unit, browser and accessibility tests (F-10) | 10 |
| API contract drift between FastAPI and `web/lib/api.ts` | 10 |
| Logging, request IDs, metrics (F-09) | 10 |
| Source change after verification not detected until restart | 10 |
| Authentication and rate limiting for any hosted API | 11 |
| Loader runs as `ACCOUNTADMIN` with secondary roles `ALL` | 11 |

## 16. Authorizations

| Action | Status |
| --- | --- |
| Reconciliation, diagnostics, tests, docs, reload preparation | Authorized by the mission brief; done |
| Starting local Ollama on 127.0.0.1 with an already-present model | Within the brief (no download, no new provider, not exposed); done and stopped |
| Snowflake reload of the 10 MedGraph tables | **Granted 2026-12-23** and executed once, within scope |
| Restart of the local API on port 8000 | Within the reload authorization; done |
| Push to GitHub, Vercel redeploy | Not requested in this mission |

## 17. Next mission

Per the roadmap, Mission 03 is the question corpus and frozen evaluation sets,
starting from `data/ground_truth/v1/questions.json`. It can record the dataset
identity from `/ready` or the expected manifest with every evaluation run. It
is not started.

## 18. Commits

Local on `main`, not pushed. Each was checked out alone in a worktree and
passed its gates:

| Commit | Subject | Backend tests | Web |
| --- | --- | --- | --- |
| `6296239` | feat(manifest): typed dataset identity, expected manifest and read-only reconciliation | 264 passed | unchanged |
| `230fe26` | feat(api): verify the source at startup and serve knowledge routes only when ready | 264 passed | lint, build pass |
| `b56aafd` | test(reconcile): inject faults into the offline source and check readiness | 297 passed | unchanged |
| `86d6704` | feat(snapshot): record agent runs only from a verified API, with dataset identity | 298 passed | lint, build pass |
| next | docs: record Mission 02, synthetic notice on article and procedure pages | 298 passed | lint, build, static build pass |

The suggested split put tests in a commit of their own. Here each code commit
carries the test updates it needs to pass, and the new fault-injection
module is its own commit. Reconciliation sits with the identity commit
because `manifest --compare-snowflake` calls it.

## 19. Live verification after the reload (2026-12-23)

Run as authorized, from `backend/`, with nothing outside the scope in the
reload plan:

| Step | Command | Result |
| --- | --- | --- |
| Pre-check | `python -m medgraph.reconcile --source snowflake` | `mismatch`, found v0 `f44400d2…`, the same five tables as the preflight (exit 1) |
| Recovery point | `SELECT CURRENT_TIMESTAMP()` | T0 `2026-12-23 09:08:50.255 -08:00` |
| Load | `python -m medgraph.load_snowflake` (once) | 10 tables, 328 rows (6, 10, 18, 8, 45, 12, 25, 50, 80, 74), exit 0 |
| Post-check | `python -m medgraph.reconcile --source snowflake` | `ready`, found `44b905ca8735498e…`, every table matches row for row, graph fingerprint `0809864c…` (exit 0) |
| API restart | local API on port 8000 | `GET /ready` 200 `ready`, mode `snowflake`, v1, 854 asserted, 800 inferred |
| Live suite | `MEDGRAPH_SNOWFLAKE_IT=1 uv run pytest -q -rs` | **313 passed, 8 skipped** (the 8 live LLM tests, which need Ollama) |
| Web, live mode | dev server on port 3000 | Footer "API connected", "Dataset v1 verified (snowflake)"; KA-001 shows its v1 title and the synthetic notice |

The reader role's grants survived the load (the post-check reads through
`MEDGRAPH_READER`). No rollback was needed. The Mission 00 live results were
not reused.

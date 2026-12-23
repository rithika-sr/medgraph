# Snowflake reload plan: dataset v0 to v1

- **Status:** **Executed 2026-12-23** after the owner's authorization, scoped as in section 4. Snowflake now holds v1 (`44b905ca…`); results are in the [Mission 02 record, section 19](../missions/MISSION_02_CANONICAL_KNOWLEDGE.md#19-live-verification-after-the-reload-2026-12-23). The rest of this document is the plan as verified beforehand.
- **Missions:** prepared in [Mission 01](../missions/MISSION_01_DATA_INTEGRITY.md), preflight in [Mission 02](../missions/MISSION_02_CANONICAL_KNOWLEDGE.md).

## 1. Why a reload is needed

Mission 01 changed the generator (dataset v1). Snowflake still holds v0. Since
Mission 02 the API verifies its source against the committed expected manifest
(`data/manifests/medgraph-v1-seed42.json`) before serving. With
`MEDGRAPH_SOURCE=snowflake` (the default) it therefore reports `mismatch` and
answers 503 on every knowledge route until Snowflake holds v1. Before Mission
02 the same situation silently mixed v1 graph facts with v0 rows; that can no
longer happen.

## 2. Preflight report (read-only, 2026-12-23)

Every check below ran SELECT or SHOW statements only. Commands are run from `backend/`.

### 2.1 Target objects

| Object | Value |
| --- | --- |
| Database | `MEDGRAPH_DB` |
| Schemas | `CORE`, `ONTOLOGY` |
| Tables (10) | `CORE.DEPARTMENTS`, `CORE.HOSPITAL_SITES`, `CORE.FIELD_SERVICE_ENGINEERS`, `CORE.PRODUCT_SYSTEMS`, `CORE.PARTS`, `CORE.SERVICE_PROCEDURES`, `CORE.KNOWLEDGE_ARTICLES`, `CORE.INCIDENTS`, `CORE.WORK_ORDERS`, `ONTOLOGY.ENTITY_RELATIONSHIPS` |
| Table kind | Permanent (`TABLE`), owner `ACCOUNTADMIN`, change tracking off |
| Time Travel retention | 1 day (database parameter and every table) |
| Dependent objects | None: no user views, materialized views, streams, tasks or dynamic tables in `MEDGRAPH_DB` |

### 2.2 Warehouse and roles

| Connection | Role | Secondary roles | Warehouse |
| --- | --- | --- | --- |
| Loader (`snowflake_client.connect()`, `SNOWFLAKE_ROLE` from `backend/.env`) | `ACCOUNTADMIN` | `ALL` | `MEDGRAPH_WH` |
| API and reconciliation (`repository.open_api_connection()`) | `MEDGRAPH_READER` | `NONE` (set per connection) | `MEDGRAPH_WH` |

`MEDGRAPH_READER` holds `SELECT` on each of the 10 tables and `USAGE` on the
database, both schemas and the warehouse. The loader running as
`ACCOUNTADMIN` is broader than a load needs. That is a pre-existing setup
choice, recorded as a risk for a later mission (section 6), and not changed here.

### 2.3 Unchanged and changed tables

From `uv run python -m medgraph.reconcile --source snowflake` (exit 1, `mismatch`):

| Table | Rows now (v0) | Rows after (v1) | Difference |
| --- | --- | --- | --- |
| CORE.DEPARTMENTS | 6 | 6 | none |
| CORE.HOSPITAL_SITES | 10 | 10 | none |
| CORE.FIELD_SERVICE_ENGINEERS | 18 | 18 | none |
| CORE.PRODUCT_SYSTEMS | 8 | 8 | none |
| CORE.PARTS | 45 | 45 | none |
| CORE.SERVICE_PROCEDURES | 12 | 12 | 12 rows changed (titles and bodies), same row count |
| CORE.KNOWLEDGE_ARTICLES | 25 | 25 | 25 rows changed (titles and bodies), same row count |
| CORE.INCIDENTS | 50 | 50 | 25 rows changed (part incident titles), same row count |
| CORE.WORK_ORDERS | 80 | 80 | 73 rows changed (`assigned_to_engineer_id`), same row count |
| ONTOLOGY.ENTITY_RELATIONSHIPS | 85 | 74 | 44 rows removed, 55 unexpected in v0 terms (SUPERSEDES 15 to 7, DOCUMENTS 40 to 25, APPLIES_TO 0 to 12, DEPENDS_ON unchanged) |

Four of the five changed tables keep their row count, so a count check would
have passed them. The row-digest comparison is what finds them.

### 2.4 Fingerprints

| | Content fingerprint | Graph fingerprint |
| --- | --- | --- |
| Snowflake now | `f44400d208c399cc…` (the v0 generator at `d7634b9`, a known dataset) | not built (content mismatch) |
| Expected after reload (v1, seed 42) | `44b905ca8735498e82c74f5d047923f5e985c030bf9fc93caf4a6fb6277be5ff` | `0809864c8a229873f857cab4b2e1f3028c41dd477166da6900d131a9b47997a7` |

### 2.5 Counts

254 entities before and after. Relationship rows 85 before, 74 after. The
graph built from v1 has 854 asserted and 800 inferred triples (R1 11, R2 281,
R3 508).

### 2.6 Referential integrity

Snowflake declares 14 primary and foreign key constraints in
`002_core_schema.sql` but does not enforce them. Integrity rests on two checks
of our own:

- Before the load, `python -m medgraph.validation --seed 42` reports 0 violations across the schema, consistency, inference and ground-truth rules.
- After the load, reconciliation compares every row with the manifest, which was written from validated data.

### 2.7 Loader behaviour

`python -m medgraph.load_snowflake`:

1. Runs `002_core_schema.sql`. Every statement is `CREATE … IF NOT EXISTS`, so with the tables already present nothing is dropped or replaced, and existing grants stay.
2. Then, for each of the 10 tables in parent-before-child order, runs `TRUNCATE TABLE` followed by one bound `INSERT` (`executemany`).

No DDL change is needed for v1: `relationship_code` is a plain `VARCHAR`, so `APPLIES_TO` loads as is.

### 2.8 Dry run

`uv run python -m medgraph.load_snowflake --dry-run` (no connection):

```
DRY RUN: nothing is written. dataset v1 seed 42
fingerprint 44b905ca8735498e82c74f5d047923f5e985c030bf9fc93caf4a6fb6277be5ff
graph fingerprint 0809864c8a229873f857cab4b2e1f3028c41dd477166da6900d131a9b47997a7
table                                      rows to load  table sha256
MEDGRAPH_DB.CORE.DEPARTMENTS                          6  f19b3ca27c254040
MEDGRAPH_DB.CORE.HOSPITAL_SITES                      10  e52e0697af0534ec
MEDGRAPH_DB.CORE.FIELD_SERVICE_ENGINEERS             18  c34a7cb3d8144236
MEDGRAPH_DB.CORE.PRODUCT_SYSTEMS                      8  dfcc396f6518aa6f
MEDGRAPH_DB.CORE.PARTS                               45  32a03c1c701f7844
MEDGRAPH_DB.CORE.SERVICE_PROCEDURES                  12  e5d72a388e4cbaed
MEDGRAPH_DB.CORE.KNOWLEDGE_ARTICLES                  25  c80687f60b16850a
MEDGRAPH_DB.CORE.INCIDENTS                           50  81563743c194b1fb
MEDGRAPH_DB.CORE.WORK_ORDERS                         80  d86f3be4ed9a4c45
MEDGRAPH_DB.ONTOLOGY.ENTITY_RELATIONSHIPS            74  ab0425765e228839
```

### 2.9 Replace in place, or load a new version beside it

Replace in place. The API identifies the dataset by its content, not by a
table or schema name, so a versioned copy (for example a `CORE_V1` schema and
a switch) would add DDL, grants and repository changes without making the
check any stronger. The five unchanged tables are rewritten with identical
rows, because the loader handles every table the same way. Their
fingerprints prove they are unchanged afterwards.

### 2.10 Transaction limits and recovery

- **Not atomic.** The load is not atomic across tables. Each `TRUNCATE` and `INSERT` commits on its own, so an interrupted load leaves some tables at v1 and others at v0 or empty.
- **Partial loads fail closed.** Reconciliation then reports `mismatch` (mixed versions are rejected by test). An API restarted in that state serves nothing.
- **During the load,** a running API that verified before the load keeps serving what it verified until it restarts. So the API is restarted after the load (step 5).
- **If the load fails part way,** rerun the loader. It rewrites all ten tables.
- **Preferred return to v0:** run the v0 loader from a worktree of `d7634b9`, which also uses `TRUNCATE` and `INSERT` and keeps grants. Then expect `reconcile` to name the v0 fingerprint `f44400d2…`.
- **Alternative return to v0, within the 1-day retention:** `CREATE OR REPLACE TABLE … CLONE … AT(TIMESTAMP => <T0>)` per table. Replacing a table drops its direct grants, so rerun `003_api_reader_role.sql` (idempotent) afterwards and check reads with `reconcile`.

## 3. Procedure (only after authorization)

1. **Pre-check.** `uv run python -m medgraph.reconcile --source snowflake` must report `mismatch` with the found fingerprint named `v0` (`f44400d2…`). Anything else means the data changed since this preflight: stop.
2. **Recovery point.** Record `T0` with `SELECT CURRENT_TIMESTAMP()`.
3. **Load.** `uv run python -m medgraph.load_snowflake`, with the owner's credentials from `backend/.env`. Never paste them into a command.
4. **Post-check.** `uv run python -m medgraph.reconcile --source snowflake` must exit 0 (`ready`), with all 10 tables matching and the graph fingerprint `0809864c…`.
5. **Restart the local API** so it verifies v1, then `GET /ready` must report `ready` with `mode` `snowflake`.
6. **Live verification.** `MEDGRAPH_SNOWFLAKE_IT=1 uv run pytest -q -rs` (read-only). The live LLM suite and the recorded-run replay test are re-run if Ollama is running.
7. **Record.** Add the outputs to the Mission 02 record and update `PROJECT_STATE.md`.

## 4. Authorization scope requested

One authorization covering only the following:

- **Objects:** the 10 tables in 2.1, in `MEDGRAPH_DB`, holding only the MedGraph synthetic dataset.
- **Operations:** the loader's `CREATE … IF NOT EXISTS` statements (no-ops on existing objects), then `TRUNCATE TABLE` and `INSERT` on those 10 tables, run once as `python -m medgraph.load_snowflake` with the existing `backend/.env` connection. If it fails part way, it is rerun once.
- **Steps:** the read-only checks of section 3 before and after, and a restart of the local API process on port 8000.

Not included:

- Clones, backups or other new objects.
- Grant or role changes.
- Rollback (it would need its own authorization).
- Any other database, schema or table.
- Pushing to GitHub or redeploying the hosted demo.

## 5. Out of scope

- No Snowflake schema change, no new role and no new warehouse.
- No change to the hosted demo. Redeploying Vercel is a separate decision.

## 6. Risks carried forward

| Risk | Assigned to |
| --- | --- |
| The loader connects as `ACCOUNTADMIN` with secondary roles `ALL`; a dedicated loader role with only `TRUNCATE`, `INSERT` and `SELECT` on these tables would narrow it | Mission 11 (secure deployment) |
| A change to Snowflake after the API verified it is not detected until restart | Mission 10 (engineering hardening) |

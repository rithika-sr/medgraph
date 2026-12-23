# Snowflake reload plan: dataset v0 to v1

- **Status:** Prepared 2026-12-23. **Not executed.** A reload needs the owner's separate, explicit authorization.
- **Mission:** [Mission 01](../missions/MISSION_01_DATA_INTEGRITY.md)

## 1. Current state

Mission 01 changed the generator (dataset v1). Snowflake still holds the v0 rows. A read-only check on 2026-12-23 matched every Snowflake table to the v0 generator, so Snowflake holds exactly v0:

| | Fingerprint (SHA-256, first 16) |
|---|---|
| v0 generator, seed 42 (commit `d7634b9`) | `f44400d208c399cc` |
| Snowflake today | `f44400d208c399cc` |
| v1 generator, seed 42 | `44b905ca8735498e` |

| Table | Rows (v0 → v1) | Changes on reload |
|---|---|---|
| CORE.DEPARTMENTS | 6 → 6 | no |
| CORE.HOSPITAL_SITES | 10 → 10 | no |
| CORE.FIELD_SERVICE_ENGINEERS | 18 → 18 | no |
| CORE.PRODUCT_SYSTEMS | 8 → 8 | no |
| CORE.PARTS | 45 → 45 | no |
| CORE.SERVICE_PROCEDURES | 12 → 12 | yes: titles and bodies |
| CORE.KNOWLEDGE_ARTICLES | 25 → 25 | yes: titles and bodies (ids and dates unchanged) |
| CORE.INCIDENTS | 50 → 50 | yes: titles of part incidents (symptom) |
| CORE.WORK_ORDERS | 80 → 80 | yes: `assigned_to_engineer_id` |
| ONTOLOGY.ENTITY_RELATIONSHIPS | 85 → 74 | yes: SUPERSEDES 15 → 7, DOCUMENTS 40 → 25, new APPLIES_TO 12, DEPENDS_ON unchanged |

No DDL change is needed. `relationship_code` is a plain `VARCHAR` with no check constraint, so `APPLIES_TO` loads as is.

### Inconsistency until the reload

The local API builds its knowledge graph in-process from `generate_dataset(42)` (v1). The entity endpoints read rows from Snowflake (v0). **Until the reload, a local live run mixes v1 graph facts with v0 titles and assignments.** So in this window:

- Live-mode screenshots, live API tests and recorded agent runs are not valid evidence for v1.
- The static demo is unaffected: it is built entirely from v1 (`web/public/snapshot`).
- The public hosted demo has not been redeployed and still serves the v0 snapshot.

## 2. Commands

All are run from `backend/`.

| Step | Command | Writes? |
|---|---|---|
| Dry run | `uv run python -m medgraph.load_snowflake --dry-run` | no; does not connect |
| Drift check | `uv run python -m medgraph.manifest --compare-snowflake` | no; SELECT only, read-only API role. Exit 0 only when Snowflake equals the generator |
| Reload | `uv run python -m medgraph.load_snowflake` | yes; loader role. TRUNCATE + INSERT per table |

## 3. Procedure (when authorized)

1. **Pre-check.** Run the drift check. It should report the v0 fingerprint (`f44400d2…`). Anything else means someone changed the data: stop and investigate.
2. **Recovery point.** The loader truncates each table and inserts into it. It is not atomic across tables. Before loading, choose one recovery option:
   - (a) Note the current time and rely on Time Travel (Snowflake's default retention is 1 day; confirm the account setting first).
   - (b) Make zero-copy clones of the five changed tables, for example `CREATE TABLE MEDGRAPH_DB.CORE.KNOWLEDGE_ARTICLES_V0 CLONE MEDGRAPH_DB.CORE.KNOWLEDGE_ARTICLES`.
   Option (b) needs CREATE TABLE on the schema. Drop the clones once v1 is verified.
3. **Dry run.** Confirm the fingerprint `44b905ca8735498e…` and 74 relationship rows.
4. **Reload.** Run the loader with the owner's credentials from `backend/.env` (never pasted into a command).
5. **Post-check.** Run the drift check and expect exit 0, with every table matching.
6. **Live verification.** Restart the local API. Run the live suite (`MEDGRAPH_SNOWFLAKE_IT=1 uv run pytest`). Re-record the agent examples only if Ollama is running (`uv run python -m medgraph.snapshot --agent-examples`). The recorded-run replay test must pass afterwards.
7. **Record.** Add the post-check output to the Mission 01 record and update `PROJECT_STATE.md`.

## 4. Rollback

- **If step 4 fails part way:** rerun the loader. It is idempotent: every run truncates and rewrites all ten tables.
- **To return to v0:**
  - Either restore from the clones or Time Travel (`CREATE OR REPLACE TABLE … CLONE … AT(TIMESTAMP => …)`);
  - or run the v0 loader from a checkout of `d7634b9` (`git worktree add`, then run `medgraph.load_snowflake` there).
  - Then confirm the drift check reports `f44400d2…`.

## 5. Out of scope

- No Snowflake schema change, no new role and no new warehouse.
- No change to the hosted demo. Redeploying Vercel is a separate decision.

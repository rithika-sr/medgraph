# Project state

What MedGraph is today, what has been verified, and how. Updated at the end
of every mission. Last update: Mission 03, 2026-12-23. The Mission 00 to 03
commits are local on `main` and not pushed; `origin/main` and the hosted demo
are still at `d7634b9`. Mission 03 added a synthetic question corpus and
frozen evaluation sets; it did not touch Snowflake, the API or the web app. Mission 02 is complete for local
engineering and for live Snowflake verification; Snowflake was reloaded to v1
on 2026-12-23 with the owner's authorization.

- Findings with evidence: [ENGINEERING_STATE.md](ENGINEERING_STATE.md)
- Planned work: [ROADMAP.md](ROADMAP.md)
- Definition of done: [ACCEPTANCE_CRITERIA.md](ACCEPTANCE_CRITERIA.md)
- Mission records: [docs/missions/](docs/missions/)

This file describes the **current implementation only**. The target
architecture for MedGraph 2.0 is in the roadmap and is not implemented.

## Status vocabulary

| Status | Meaning |
| --- | --- |
| Implemented | The code exists and its offline tests pass |
| Locally verified | Run end to end on a developer machine with local services |
| Live verified | Run against the real external service (Snowflake, the LLM) in this mission |
| Recorded demonstration | Shown from a recording, not a live call |
| Planned | In the roadmap, not built |
| Blocked | Cannot be verified now; the reason is stated |

## Capabilities

| Capability | Status | Evidence |
| --- | --- | --- |
| Seeded synthetic data generator, dataset v1 (254 entities, 74 relationships) | Implemented | Scenario catalog `scenarios.py`; stability, determinism and 50-seed tests |
| Independent dataset validator (21 rules) | Implemented | `python -m medgraph.validation`; 0 violations on seed 42; 20 invalid fixtures caught |
| Ground truth v1 (answer key, 24 seed questions) | Implemented | `data/ground_truth/v1/`, hand-authored; checked by rules G-01 to G-04 |
| Question corpus qc-v1 and frozen benchmark bench-v1 (1,193 records: dev 506, heldout 152, challenge 55, demand 480) | Implemented | `data/questions/v1/`; `python -m medgraph.corpus check`: 0 violations, byte-identical rebuild; benchmark fingerprint `58d30afa…` |
| Corpus validator (24 QC rules) and invalid fixtures | Implemented | `tests/test_corpus.py`; 27 named fixtures plus a missing-field case, each caught |
| Human review of corpus labels | Planned | 80-question packet in `data/questions/v1/review/`; no review done (F-16) |
| Dataset identity contract and committed expected manifest | Implemented | `data/manifests/medgraph-v1-seed42.json`; `python -m medgraph.manifest --check`; typed canonicalization `medgraph-canon/1` |
| Source reconciliation (`ready`, `mismatch`, `unavailable`, `unverified`) | Implemented; live verified for `mismatch` and `unavailable` | `python -m medgraph.reconcile`; `tests/test_reconcile.py`; read-only run against Snowflake (v0) on 2026-12-23 |
| API readiness: `/ready`, 503 on knowledge routes unless verified, graph built from the verified rows | Implemented, locally verified | Controlled-failure cases A to E in the Mission 02 record |
| OWL ontology (16 object properties) and SHACL shapes (6) | Implemented | `test_ontology.py`, `test_synthetic_data.py` (pySHACL) |
| Snowflake setup, loader, read-only role | Live verified (Mission 02 reload) | Loader run once on 2026-12-23; reader grants intact |
| Snowflake contents match the generator | Live verified: Snowflake holds v1 | Reloaded 2026-12-23; `reconcile --source snowflake` reports `ready`, every row matching |
| RDF graph and rule reasoner (854 asserted, 800 inferred; v0 had 865 and 813) | Implemented | `test_reasoner.py`, validator rule I-01; profile in `docs/evaluation/REASONER_PROFILE.md` |
| Entity, search and reasoning API routes | Live verified on v1 (Mission 02) | Live Snowflake suite: 313 passed, 8 skipped (LLM) |
| Agent loop, tools and grounding check | Implemented | 20 offline agent tests with a scripted model; ID-only limits in F-03 |
| Agent against the local model | Live verified (Mission 02) | 8 of 8 live LLM tests passed on 2026-12-23 with `qwen2.5:7b`, offline v1 source, one run each |
| Agent on the hosted demo | Recorded demonstration | Hosted (v0) shows 3 runs. The local v1 snapshot has 3 runs recorded on 2026-12-23 from a verified v1 API, with dataset identity; a test replays recorded tool calls |
| Static snapshot generator | Implemented | Regenerated for v1; `test_snapshot.py` checks freshness |
| Web app, live mode | Locally verified (Mission 02) | Footer "API connected", dataset v1 verified (snowflake); KA-001 shows v1 text and the synthetic notice |
| Web app, static mode on Vercel | Live verified (v0) | Serves the v0 snapshot; not redeployed in Mission 01 |
| Web app, static mode with v1 | Locally verified | Static production build on 2026-12-23 (Mission 02): article and procedure notices, 3 recorded runs, no calls to port 8000 |
| Synthetic notice on article and procedure pages | Implemented, locally verified | Mission 02; static build |
| Docker image and compose file | Implemented, not verified | `DEPLOYMENT.md` states it has not been built; not built in this mission |
| Frontend automated tests | Planned | None exist (F-10) |
| Hosted live agent | Planned | Requirements in `docs/security/HOSTED_LIVE_AGENT.md` |
| MedGraph 2.0 capabilities (retrieval, coverage, claim verification) | Planned | `ROADMAP.md` |

## Verification results, Mission 03 (2026-12-23)

| Check | Result |
| --- | --- |
| `cd backend && uv run pytest -q` | 340 passed, 23 skipped, 1 warning (F-13) |
| `uv run python -m medgraph.corpus check` | 0 violations; reproduction identical |
| `uv run python -m medgraph.validation --seed 42` | 0 violations |
| `uv run python -m medgraph.manifest --check` | up to date (dataset v1 unchanged) |
| `cd web && npm run lint && npm run build` | Pass (web not changed) |
| Live suites | Not run: Mission 03 does not touch Snowflake or the agent |

Details are in the [Mission 03 record](docs/missions/MISSION_03_QUESTION_CORPUS.md).

## Verification results, Mission 02 (2026-12-23)

| Check | Result |
| --- | --- |
| `cd backend && uv run pytest -q` | 298 passed, 23 skipped, 1 warning (F-13) |
| `MEDGRAPH_LLM_IT=1 uv run pytest -k live tests/test_agent.py tests/test_agent_api.py` | 8 passed (local Ollama, offline v1 source) |
| `uv run python -m medgraph.validation --seed 42` | 0 violations |
| `uv run python -m medgraph.manifest --check` | up to date |
| `uv run python -m medgraph.reconcile --source offline` | `ready`, exit 0 |
| `uv run python -m medgraph.reconcile --source snowflake` before the reload (read-only) | `mismatch`, exit 1: v0 found |
| `cd web && npm run lint && npm run build`, static build | Pass |
| `npm audit` | 0 vulnerabilities |
| `uv run python -m medgraph.load_snowflake` (authorized, once) | 328 rows into 10 tables |
| `uv run python -m medgraph.reconcile --source snowflake` after the reload | `ready`, exit 0 |
| `MEDGRAPH_SNOWFLAKE_IT=1 uv run pytest -q -rs` | 313 passed, 8 skipped (live LLM tests) |

Details are in the [Mission 02 record](docs/missions/MISSION_02_CANONICAL_KNOWLEDGE.md).

## Verification results, Mission 01 (2026-12-23)

| Check | Result |
| --- | --- |
| `cd backend && uv run pytest -q` | 250 passed, 23 skipped, 1 warning (F-13) |
| `uv run python -m medgraph.validation --seed 42` | 0 violations |
| `cd web && npm run lint && npm run build` | Pass |
| `npm audit` | 0 vulnerabilities |
| `uv run python -m medgraph.manifest --compare-snowflake` (logic; read-only) | Snowflake equals v0, not v1 (F-14) |
| Live Snowflake and live LLM suites | Not run: wrong dataset in Snowflake; Ollama not running |

Details are in [Mission 01, section 12](docs/missions/MISSION_01_DATA_INTEGRITY.md#12-implementation-record).

## Verification results, Mission 00 (2026-12-23)

All commands were run on the baseline commit with no local changes.

| Check | Command | Result |
| --- | --- | --- |
| Backend, offline | `cd backend && uv run pytest -q` | 156 passed, 23 skipped, 1 warning (F-13), 2.4 s |
| Backend, live Snowflake | `MEDGRAPH_SNOWFLAKE_IT=1 uv run pytest -q -rs` | 171 passed, 8 skipped (all 8 are live LLM tests), 29.7 s |
| Backend, live LLM | `MEDGRAPH_LLM_IT=1 ...` | Not run: Ollama was not answering on port 11434 |
| Web lint | `cd web && npm run lint` | Passed, no findings |
| Web build | `npm run build` | Passed; 7 routes |
| npm dependency audit | `npm audit` | 0 vulnerabilities |
| Python dependency audit | none | Not run: no audit tool is installed, and installing one was out of scope |
| Snowflake and graph agreement | `docs/evaluation/baseline/drift.py` | Identical fingerprints for relationships and articles |
| Data consistency | `docs/evaluation/baseline/consistency.py` | See F-01, F-02, F-04, F-05 |
| Grounding probes | `docs/evaluation/baseline/grounding.py` | 6 of 8 unsupported answers accepted (F-03) |
| Reasoner profile | `docs/evaluation/baseline/reasoner_profile.py` | See F-12 |
| Hosted demo | `curl https://medgraph-sand.vercel.app/` | 200, static mode |

## Not verified

- v1 against live Snowflake (not reloaded) and the hosted demo (not redeployed).
- Live LLM behaviour (Ollama not running in Missions 00 and 01).
- The Docker image (`backend/Dockerfile`) and `docker compose up`.
- Python dependency vulnerabilities.
- Accessibility beyond the ESLint rules shipped with `eslint-config-next`.
- Behaviour under concurrent load.

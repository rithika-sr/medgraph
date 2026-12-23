# Project state

What MedGraph is today, what has been verified, and how. Updated at the end
of every mission. Last update: Mission 01, 2026-12-23. The Mission 00 and
Mission 01 commits are local on `main` and not pushed; `origin/main` and the
hosted demo are still at `d7634b9`.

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
| Dataset manifest and fingerprint | Implemented | `python -m medgraph.manifest`; in the snapshot manifest |
| OWL ontology (16 object properties) and SHACL shapes (6) | Implemented | `test_ontology.py`, `test_synthetic_data.py` (pySHACL) |
| Snowflake setup, loader, read-only role | Live verified on v0 (Mission 00) | Not re-run in Mission 01; the loader gained an offline `--dry-run` |
| Snowflake contents match the generator | **No: Snowflake holds v0** (F-14) | Read-only fingerprint check on 2026-12-23. Reload plan prepared, not executed |
| RDF graph and rule reasoner (854 asserted, 800 inferred; v0 had 865 and 813) | Implemented | `test_reasoner.py`, validator rule I-01; profile in `docs/evaluation/REASONER_PROFILE.md` |
| Entity, search and reasoning API routes | Implemented; live verified on v0 only | Offline route tests pass; live tests wait for the reload |
| Agent loop, tools and grounding check | Implemented | 20 offline agent tests with a scripted model; ID-only limits in F-03 |
| Agent against the local model | Blocked in Mission 00 | Ollama was not running; the 8 live LLM tests were skipped. A live run was last observed on 2026-12-23 while capturing `agent-part-0004.jpg` and `agent-sys-999.jpg` (one run per question, before this mission) |
| Agent on the hosted demo | Recorded demonstration | Hosted (v0) shows 3 runs. The local v1 snapshot keeps 2: the FSE-001 run was stale and was removed. A test replays recorded tool calls |
| Static snapshot generator | Implemented | Regenerated for v1; `test_snapshot.py` checks freshness |
| Web app, live mode | Locally verified | Dev server and API running; footer "API connected" |
| Web app, static mode on Vercel | Live verified (v0) | Serves the v0 snapshot; not redeployed in Mission 01 |
| Web app, static mode with v1 | Locally verified | Static production build on 2026-12-23; screenshots recaptured |
| Docker image and compose file | Implemented, not verified | `DEPLOYMENT.md` states it has not been built; not built in this mission |
| Frontend automated tests | Planned | None exist (F-10) |
| Hosted live agent | Planned | Requirements in `docs/security/HOSTED_LIVE_AGENT.md` |
| MedGraph 2.0 capabilities (question corpus, retrieval, coverage, claim verification) | Planned | `ROADMAP.md` |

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

# Project state

What MedGraph is today, what has been verified, and how. Updated at the end
of every mission. Last update: MVP release checkpoint, 2026-12-23. The
release checkpoint added the Questions page (demand, coverage, recurring
needs, predefined intents and embedding clusters, from the demand split
only), the measured results on How it works, recorded gap and
withheld-claim agent runs, current screenshots and a video script; no new
engineering mission. The Mission 00 to 05 and release commits are local on
`main` and not pushed; `origin/main` and the hosted demo are still at
`d7634b9` until the release push. The owner approved publishing the full
history (2026-12-23), so bench-v1, including the heldout and challenge
annotations, becomes a public evaluation and regression set, not a blind one
([protocol 1a](docs/evaluation/EVALUATION_PROTOCOL.md#1a-publication-status-of-bench-v1-2026-12-23)).
Mission 05 compared lexical, dense, hybrid and
graph-enhanced retrieval on dev, made `search_knowledge` rank with
graph-enhanced BM25, and added typed composed graph queries for two-hop and
comparison questions; it read Snowflake (read-only) and did not change it.
Mission 05A added question understanding, entity
resolution, deterministic routing for clear questions and BM25 retrieval over
article and procedure sections; it read Snowflake (read-only) for live runs and
did not change it. Mission 04 added claim-level verification of agent
answers; it read Snowflake (read-only) for one live run and did not change
it. Mission 03 added a synthetic question corpus and
frozen evaluation sets. Mission 02 is complete for local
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
| Human review of corpus labels | Planned; tooling implemented | 80-question packet in `data/questions/v1/review/`; export and import tool `medgraph.evaluation.review` (Mission 04); no review done (F-16) |
| Dataset identity contract and committed expected manifest | Implemented | `data/manifests/medgraph-v1-seed42.json`; `python -m medgraph.manifest --check`; typed canonicalization `medgraph-canon/1` |
| Source reconciliation (`ready`, `mismatch`, `unavailable`, `unverified`) | Implemented; live verified for `mismatch` and `unavailable` | `python -m medgraph.reconcile`; `tests/test_reconcile.py`; read-only run against Snowflake (v0) on 2026-12-23 |
| API readiness: `/ready`, 503 on knowledge routes unless verified, graph built from the verified rows | Implemented, locally verified | Controlled-failure cases A to E in the Mission 02 record |
| OWL ontology (16 object properties) and SHACL shapes (6) | Implemented | `test_ontology.py`, `test_synthetic_data.py` (pySHACL) |
| Snowflake setup, loader, read-only role | Live verified (Mission 02 reload) | Loader run once on 2026-12-23; reader grants intact |
| Snowflake contents match the generator | Live verified: Snowflake holds v1 | Reloaded 2026-12-23; `reconcile --source snowflake` reports `ready`, every row matching |
| RDF graph and rule reasoner (854 asserted, 800 inferred; v0 had 865 and 813) | Implemented | `test_reasoner.py`, validator rule I-01; profile in `docs/evaluation/REASONER_PROFILE.md` |
| Entity, search and reasoning API routes | Live verified on v1 (Mission 02) | Live Snowflake suite: 313 passed, 8 skipped (LLM) |
| Agent loop and tools | Implemented | Offline agent tests with a scripted model (mocked model) |
| Question understanding, entity resolution (no fuzzy matching) and deterministic routing | Implemented (Mission 05A) | `tests/test_understanding.py`, `tests/test_router.py`; 506 dev questions: 228 routed, 226 match; missing entities resolved elsewhere 1 of 44 |
| Knowledge retrieval (BM25 over sections) and `search_knowledge` | Implemented (Mission 05A); graph-enhanced ranking (Mission 05) | `tests/test_retrieval.py`, `tests/test_retrieval_methods.py`; 150 dev questions, runtime protocol: BM25 MRR 0.746, served BM25 + graph 0.956 (dev only; two mechanisms designed on dev) |
| Dense and hybrid retrieval (`nomic-embed-text:v1.5` through local Ollama, RRF) | Implemented and evaluated, not served (Mission 05, ADR 0009) | Dense MRR 0.818, hybrid 0.793; with graph signals 0.970 and 0.960, within the interval of BM25 + graph; `python -m medgraph.retrieval.dense check` |
| Composed graph queries (traverse, compare relations, compare attribute) | Implemented (Mission 05) | `tests/test_router.py`; regression RG-17, RG-18, RG-20 to RG-25 routed and matched |
| Structural relevance and completeness of answers | Implemented (Mission 05A), structural only | `understanding/relevance.py`; cannot judge meaning (F-17) |
| Claim-level verification of agent answers (9 claim types, evidence ledger, template rendering) | Implemented | `tests/test_verification.py`, `tests/test_agent_verification.py`; benchmark 61 of 61 claim statuses; dev 502 items, 0 false accepts (deterministic). Relevance not checked (F-17) |
| Agent with claim verification against the local model | Live verified on dev questions (Missions 04, 05A and 05) | Mission 05, 3 runs offline and Snowflake: 26 of 26, all routed, 0 model calls, 0 unsupported claims shown; regression suite 25 of 25. Model path alone: 17 of 26 in two runs (05A: 14) (F-18) |
| Agent against the local model | Live verified (Missions 02, 04, 05A) | Mission 02: 8 of 8 live LLM tests. Mission 04: 5 of 8. Mission 05A: 8 of 8 in 4 runs, all routed, so the suite no longer exercises the model (F-19) |
| Agent on the hosted demo | Recorded demonstration | Hosted (v0) shows 3 runs in the old contract. The local v1 snapshot has 7 runs re-recorded on 2026-12-23 in `agent-response/3` (6 direct queries, 1 model-assisted); a test replays recorded tool calls and re-verifies the recorded claims |
| Static snapshot generator | Implemented | Regenerated for v1; `test_snapshot.py` checks freshness |
| Web app, live mode | Locally verified (Mission 02) | Footer "API connected", dataset v1 verified (snowflake); KA-001 shows v1 text and the synthetic notice |
| Web app, static mode on Vercel | Live verified (v0) | Serves the v0 snapshot; not redeployed in Mission 01 |
| Web app, static mode with v1 | Locally verified | Static production build on 2026-12-23 (Mission 02): article and procedure notices, 3 recorded runs, no calls to port 8000 |
| Synthetic notice on article and procedure pages | Implemented, locally verified | Mission 02; static build |
| Docker image and compose file | Implemented, not verified | `DEPLOYMENT.md` states it has not been built; not built in this mission |
| Frontend automated tests | Planned | None exist (F-10) |
| Hosted live agent | Planned | Requirements in `docs/security/HOSTED_LIVE_AGENT.md` |
| MedGraph 2.0 capabilities (retrieval, coverage) | Planned | `ROADMAP.md` |

## Verification results, Mission 05 (2026-12-23)

| Check | Result | Label |
| --- | --- | --- |
| `cd backend && uv run --offline pytest -q` | 583 passed, 23 skipped | deterministic, fake embedder, mocked model |
| `uv run python -m medgraph.corpus check` | 0 violations; reproduction identical | deterministic |
| `uv run python -m medgraph.validation --seed 42` | 0 violations | deterministic |
| `uv run python -m medgraph.manifest --check` | up to date (dataset v1 unchanged) | deterministic |
| `python -m medgraph.evaluation.verification_benchmark` | 61 of 61 claim statuses | deterministic |
| `python -m medgraph.evaluation.dev_eval` | 502 items, 0 false accepts | deterministic, oracle retrieval |
| `python -m medgraph.retrieval.dense check` | both committed indexes match dataset, passages, model and digest | local embedding model |
| `python -m medgraph.evaluation.retrieval_experiment` (run `20261223T205758Z-8ac39d9`) | 150 dev questions, 31 methods; see the retrieval report | local embedding model |
| `live_run`, 26 dev questions, offline twice and Snowflake once | 26 of 26, identical answers, 0 model calls | offline/snowflake+live model (routed) |
| `live_run --suite regression`, 25 questions, offline twice and Snowflake once | 25 of 25, identical answers, 0 model calls | offline/snowflake+live model (routed) |
| `live_run --no-route`, offline, two runs | 17 of 26 each; 53 and 56 model calls; 2 and 1 model timeouts | offline+live model |
| `MEDGRAPH_LLM_IT=1 uv run pytest -k live ...`, offline | 8 passed (all routed) | live model |
| `cd web && npm run lint && npm run build` | Pass | deterministic |

Details: [Mission 05 record](docs/missions/MISSION_05_RETRIEVAL_AND_COMPOSITION.md),
[retrieval report](docs/evaluation/retrieval/REPORT.md),
[end-to-end runs](docs/evaluation/end_to_end/README.md). All on dev; not a
blind benchmark.

## Verification results, Mission 05A (2026-12-23)

| Check | Result | Label |
| --- | --- | --- |
| `cd backend && uv run --offline pytest -q` | 542 passed, 23 skipped | deterministic and mocked model |
| `uv run python -m medgraph.corpus check` | 0 violations; reproduction identical | deterministic |
| `uv run python -m medgraph.validation --seed 42` | 0 violations | deterministic |
| `uv run python -m medgraph.manifest --check` | up to date (dataset v1 unchanged) | deterministic |
| `python -m medgraph.evaluation.verification_benchmark` | 61 of 61 claim statuses | deterministic |
| `python -m medgraph.evaluation.dev_eval` | 502 items, 0 false accepts | deterministic, oracle retrieval |
| `python -m medgraph.evaluation.reliability` | 506 dev questions: 228 routed, 226 match; retrieval recall@1 0.747 | deterministic |
| `live_run`, 26 dev questions, offline and Snowflake, two runs each | 26 of 26, 0 model calls, 0 unsupported claims | offline/snowflake+live model (routed) |
| `live_run --no-route`, offline, two runs | 14 of 26, 62 model calls | offline+live model |
| `live_run`, 20 regression questions, offline and Snowflake, two runs each | 17 of 20 (RG-17, RG-18, RG-20 fail, all model path) | offline/snowflake+live model |
| `MEDGRAPH_LLM_IT=1 uv run pytest -k live ...`, offline and Snowflake | 8 passed, two runs each | live model (all routed) |
| `cd web && npm run lint && npm run build` | Pass; static-mode build also passes | deterministic |
| Static build in a browser | 7 recorded runs show route, claims and coverage; no calls to port 8000 | recorded demonstration |

Details are in the [Mission 05A record](docs/missions/MISSION_05A_RELIABILITY_RECOVERY.md)
and the [reliability report](docs/evaluation/reliability/REPORT.md). All
scores are on dev, against rule-derived keys that no human has reviewed.

## Verification results, Mission 04 (2026-12-23)

| Check | Result | Label |
| --- | --- | --- |
| `cd backend && uv run pytest -q` | 443 passed, 23 skipped, 1 warning (F-13) | deterministic and mocked model |
| `uv run python -m medgraph.corpus check` | 0 violations; reproduction identical | deterministic |
| `uv run python -m medgraph.validation --seed 42` | 0 violations | deterministic |
| `uv run python -m medgraph.manifest --check` | up to date (dataset v1 unchanged) | deterministic |
| `python -m medgraph.evaluation.verification_benchmark` | 61 of 61 claim statuses; answer FAR 0.0 (legacy 0.92) | deterministic |
| `python -m medgraph.evaluation.dev_eval` | 502 items: TP 224, FP 0, TN 278, FN 0 (legacy FAR 0.71) | deterministic, oracle retrieval |
| `python -m medgraph.evaluation.live_run`, offline source | 26 dev questions, 0 errors, 9 behaviour matches, 0 unsupported claims shown | offline+live model |
| `python -m medgraph.evaluation.live_run`, Snowflake source (read-only) | same outcomes for 25 of 26; same summary | snowflake+live model |
| `MEDGRAPH_LLM_IT=1 uv run pytest -k live ...` | 5 passed, 3 failed, twice (F-19) | offline+live model |
| `cd web && npm run lint && npm run build` | Pass; static-mode build also passes | deterministic |
| Static build in a browser (port 3100) | Recorded runs render with status, verified claims and withheld claims; no console warnings | recorded demonstration |
| Live web page against the running API on port 8000 | The API process predates Mission 04; the page rejects its old response with a clear contract error | live (contract check) |

Details are in the [Mission 04 record](docs/missions/MISSION_04_CLAIM_VERIFICATION.md)
and the [verification report](docs/evaluation/verification/VERIFICATION_REPORT.md).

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

- The hosted demo with v1 and the Mission 05A agent page (not redeployed).
- Retrieval and answer quality on held-out or challenge questions: not run.
  Mission 05 results are dev only, and two graph mechanisms were designed on
  dev.
- How much of the retrieval gain reaches the model-assisted path, where the
  model writes the search query.
- The graph-reason disclosure on the Ask page was built and type-checked but
  not seen with a live response that carries graph reasons.
- Live LLM behaviour beyond the 26 dev and 20 regression questions;
  held-out and challenge were not run against the agent.
- The Docker image (`backend/Dockerfile`) and `docker compose up`.
- Python dependency vulnerabilities.
- Accessibility beyond the ESLint rules shipped with `eslint-config-next`.
- Behaviour under concurrent load.

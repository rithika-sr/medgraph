# Project state

What MedGraph is today, what has been verified, and how. Last update:
2026-12-23, after the MVP release.

**Current state.** `main` is public on GitHub, and the static demo at
<https://medgraph-sand.vercel.app> serves dataset v1 (fingerprint
`44b905ca…`) from the committed snapshot, with no backend. The live stack
(API, Snowflake source or offline copy, local model) runs on a developer
machine. Snowflake holds dataset v1 and is read through the SELECT-only
role. bench-v1, including its heldout and challenge annotations, is public in
the repository history, so it is an evaluation and regression set, not a
blind one ([protocol 1a](evaluation/EVALUATION_PROTOCOL.md#1a-publication-status-of-bench-v1-2026-12-23)).

The capability table below is current. The verification sections after it
are dated records from each mission, kept as evidence; numbers in them
describe the code at that point.

- Findings with evidence: [ENGINEERING_STATE.md](engineering/ENGINEERING_STATE.md)
- Planned work: [ROADMAP.md](ROADMAP.md)
- Definition of done: [ACCEPTANCE_CRITERIA.md](engineering/ACCEPTANCE_CRITERIA.md)
- Mission records: [docs/missions/](missions)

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
| Structural relevance and completeness of answers | Implemented (Mission 05A), structural only | `understanding/relevance.py`: each supported claim is core, supporting or off-question by entity, predicate, direction, class and section; off-question claims are not rendered. Semantic relevance is not judged (F-17) |
| Claim-level verification of agent answers (12 claim types checked by deterministic rules, 5 more recognized and refused; evidence ledger; template rendering) | Implemented | `verification/contracts.py`; `tests/test_verification.py`, `tests/test_agent_verification.py`; benchmark 61 of 61 claim statuses (55 cases, refreshed 2026-12-23); dev 502 items, 0 false accepts (deterministic) |
| Agent with claim verification against the local model | Live verified on dev questions (Missions 04, 05A and 05) | Mission 05, 3 runs offline and Snowflake: 26 of 26, all routed, 0 model calls, 0 unsupported claims shown; regression suite 25 of 25. Model path alone: 17 of 26 in two runs (05A: 14) (F-18) |
| Agent against the local model | Live verified (Missions 02, 04, 05A) | Mission 02: 8 of 8 live LLM tests. Mission 04: 5 of 8. Mission 05A: 8 of 8 in 4 runs, all routed, so the suite no longer exercises the model (F-19) |
| Agent on the hosted demo | Recorded demonstration | 10 runs recorded on 2026-12-23 in `agent-response/3`: 8 fixed graph routes with 0 model calls, 2 model-assisted (`qwen2.5:7b`, 2 and 3 calls; one withholds an invalid claim). Each is labelled recorded and by execution path; a test replays the recorded tool calls and re-verifies the claims |
| Static snapshot generator | Implemented | `medgraph.snapshot`; `test_snapshot.py` checks freshness and the allowed extra files (`insights.json`, `evaluation.json`) |
| Web app, live mode | Locally verified (Mission 02) | Footer "API connected", dataset v1 verified (snowflake); KA-001 shows v1 text and the synthetic notice |
| Web app, static mode on Vercel | Live verified (2026-12-23) | Deployed from `main`; every route returns 200, no reference to localhost, dataset v1; 207 heldout and challenge questions, corpus IDs and answer keys absent from pages, scripts and snapshot files |
| Synthetic notice on article and procedure pages | Implemented, locally verified | Mission 02; static build |
| Question intelligence page (`/questions`): demand, coverage, recurring needs, predefined intents, embedding clusters | Implemented, live verified on the static demo | `medgraph.insights` builds `insights.json` from the demand split only; 480 records, 141 needs, 57 clusters (`data/indexes/clusters/`); `tests/test_insights.py` checks counts, freshness and that no protected IDs or answer-key fields are published |
| Retrieval and end-to-end results on How it works | Implemented | `evaluation.json` from run `20261223T205758Z-8ac39d9` and end-to-end run `20261223T211127Z-8e57f0c`; dev split only |
| Docker image and compose file | Implemented, not verified | the hosted backend plan states it has not been built; not built in this mission |
| Frontend automated tests | Planned | None exist (F-10) |
| Hosted live agent | Planned | Requirements in `docs/security/HOSTED_LIVE_AGENT.md` |
| Remaining roadmap missions (06 onward) | Planned | [ROADMAP.md](ROADMAP.md) |

## Historical verification records

Each section below was written at the end of its mission and is kept as
evidence. Counts in it reflect the code at that point.

### MVP release (2026-12-23)

| Check | Result | Label |
| --- | --- | --- |
| `cd backend && uv run --offline pytest -q` | 591 passed, 23 skipped | deterministic, mocked model |
| `npm run lint`, static `npm run build` | pass | deterministic |
| corpus check, manifest check, validation seed 42, insights check | 0 violations, identical rebuild, up to date | deterministic |
| Verification benchmark, refreshed with `--write` | 61 of 61 claim statuses, 55 cases | deterministic |
| Deployed demo (Vercel, from `main`) | every route 200; dataset v1; no localhost; no protected questions, corpus IDs or answer keys in pages, scripts or snapshot files | live |
| Demo scenarios: question intelligence, IP-3 gap, PART-0004 proof, fixed-route answer, withheld claim, retrieval results, phone layout | inspected on the deployed site | manual, scenarios only |

### Verification results, Mission 05 (2026-12-23)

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

Details: [Mission 05 record](missions/MISSION_05_RETRIEVAL_AND_COMPOSITION.md),
[retrieval report](evaluation/retrieval/REPORT.md),
[end-to-end runs](evaluation/end_to_end/README.md). All on dev; not a
blind benchmark.

### Verification results, Mission 05A (2026-12-23)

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

Details are in the [Mission 05A record](missions/MISSION_05A_RELIABILITY_RECOVERY.md)
and the [reliability report](evaluation/reliability/REPORT.md). All
scores are on dev, against rule-derived keys that no human has reviewed.

### Verification results, Mission 04 (2026-12-23)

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

Details are in the [Mission 04 record](missions/MISSION_04_CLAIM_VERIFICATION.md)
and the [verification report](evaluation/verification/VERIFICATION_REPORT.md).

### Verification results, Mission 03 (2026-12-23)

| Check | Result |
| --- | --- |
| `cd backend && uv run pytest -q` | 340 passed, 23 skipped, 1 warning (F-13) |
| `uv run python -m medgraph.corpus check` | 0 violations; reproduction identical |
| `uv run python -m medgraph.validation --seed 42` | 0 violations |
| `uv run python -m medgraph.manifest --check` | up to date (dataset v1 unchanged) |
| `cd web && npm run lint && npm run build` | Pass (web not changed) |
| Live suites | Not run: Mission 03 does not touch Snowflake or the agent |

Details are in the [Mission 03 record](missions/MISSION_03_QUESTION_CORPUS.md).

### Verification results, Mission 02 (2026-12-23)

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

Details are in the [Mission 02 record](missions/MISSION_02_CANONICAL_KNOWLEDGE.md).

### Verification results, Mission 01 (2026-12-23)

| Check | Result |
| --- | --- |
| `cd backend && uv run pytest -q` | 250 passed, 23 skipped, 1 warning (F-13) |
| `uv run python -m medgraph.validation --seed 42` | 0 violations |
| `cd web && npm run lint && npm run build` | Pass |
| `npm audit` | 0 vulnerabilities |
| `uv run python -m medgraph.manifest --compare-snowflake` (logic; read-only) | Snowflake equals v0, not v1 (F-14) |
| Live Snowflake and live LLM suites | Not run: wrong dataset in Snowflake; Ollama not running |

Details are in [Mission 01, section 12](missions/MISSION_01_DATA_INTEGRITY.md#12-implementation-record).

### Verification results, Mission 00 (2026-12-23)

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

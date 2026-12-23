# MedGraph 2.0 roadmap

This is the target, not the current state. What exists today is in
[PROJECT_STATE.md](PROJECT_STATE.md); the defects that shape this plan are in
[ENGINEERING_STATE.md](ENGINEERING_STATE.md).

## Goal

An independent knowledge intelligence platform over synthetic field-service
data. It should answer four questions with evidence:

1. What do people ask? (question intelligence)
2. Does the knowledge base answer it? (coverage and gaps)
3. What is the supported answer, and why? (retrieval, reasoning, verified
   agent)
4. How do we know the system is right? (frozen evaluation, integrity checks)

## Principles

- **Fix the data before measuring anything built on it.** Retrieval scores
  and coverage numbers over incoherent relationships (F-01, F-02) would
  measure noise.
- **Evaluation before optimisation.** Every retrieval or agent change is
  judged on a frozen dataset with fixed relevance judgments.
- **The simplest thing that meets the measured need.** A new dependency or
  service is added only when the simpler option has been tried and its
  shortfall measured. The corpus is small (hundreds of records), which rules
  out most infrastructure.
- **No unapproved paid services.** Everything below runs locally and free
  unless a decision says otherwise.
- **One mission at a time**, each with a reviewed specification, acceptance
  tests and a record in [docs/missions/](docs/missions/).

## Phases and missions

| Phase | Mission | Outcome | Depends on | Addresses |
| --- | --- | --- | --- | --- |
| Foundation | 00 Baseline | Verified state, findings, this roadmap | none | done |
| Foundation | 01 Scenario-driven data integrity | Coherent synthetic world with ground truth | 00 | done (local commits); F-01, F-02, F-04, F-05 resolved, F-06 and F-07 partly |
| Foundation | 02 Canonical source-to-graph | Startup reconciliation, `/ready`, graph from verified rows; F-06 UI notice | 01 | done (local commits); Snowflake reloaded to v1 and live verified |
| Evaluation | 03 Question corpus and frozen evaluation sets | Synthetic questions with judged answers | 01 | done (local commits); qc-v1 / bench-v1, labels not yet human-reviewed (F-16) |
| Trust | 04 Claim-level verification and unanswerable handling | Answers checked claim by claim | 03 | done (local commits); F-03 resolved for the nine implemented claim types; relevance not checked |
| Trust | 05A Agent reliability recovery (prerequisite of 05) | QuestionSpec, entity resolution, deterministic-first routing, BM25 section retrieval baseline, structural relevance | 04 | done (local commits); F-17 partly, F-18 and F-19 addressed for routed questions |
| Retrieval | 05 Lexical, dense, hybrid and graph-enhanced retrieval | Measured retrieval over articles and procedures; typed composed graph queries | 03, 05A | done (local commits); measured on dev only, graph-enhanced BM25 served (ADR 0009) |
| Intelligence | 06 Question clustering, canonical questions, coverage and gaps | Which questions the knowledge base answers | 03, 05 | new |
| Semantics | 07 Ontology extensions with provenance | Symptoms, failure modes, provenance on every fact | 01 | F-12 follow-up |
| Product | 08 Evidence-backed field-service investigation | Incident to cause to fix, with a proof trail | 04, 05, 07 | new |
| Product | 09 Knowledge integrity and evaluation workspace | UI for coverage, gaps, evaluation runs | 06, 08 | new |
| Hardening | 10 Frontend and backend engineering hardening | Tests, contract checks, deadlines, logging | can start after 01 | F-08, F-09, F-10, F-13 |
| Release | 11 Secure deployment and release acceptance | A hosted release that meets the acceptance criteria | 04, 10, decision R-7 | F-11 |

Mission 10 is listed late but is not last in time: its pieces (browser tests,
contract test, deadline handling) should land alongside the missions that
need them. Mission 03 can start once Mission 01's ground truth exists.

## Mission notes, alternatives and trade-offs

### 01 Scenario-driven synthetic data integrity

Specified in full in
[docs/missions/MISSION_01_DATA_INTEGRITY.md](docs/missions/MISSION_01_DATA_INTEGRITY.md).
Done on 2026-12-23. The dataset manifest and fingerprint from option A below
were built in Mission 01 (`medgraph.manifest`).

### 02 Canonical source-to-graph architecture

Today the graph is built from the generator while entity routes read
Snowflake; they agree only because both use seed 42 (F-07, ADR 0004).

| Option | Pros | Cons |
| --- | --- | --- |
| A. Keep two paths; add a dataset manifest (generator version, seed, per-table SHA-256) written by the loader and snapshot, checked at API startup, shown on `/health` | Small; keeps `/reason` working offline; makes drift visible | Two paths remain |
| B. Build the graph from Snowflake at startup through a `DatasetSource` interface | One source of truth | Startup needs Snowflake and spends credits; offline tests need a fake source |
| C. `DatasetSource` interface with three implementations (generator, Snowflake, snapshot) plus the manifest from A | Clean seam; each source testable; manifests compared directly | More code than A |
| D. Store triples in a triple store | Standard tooling | A new service for under 2,000 triples; no measured need |

Recommendation at Mission 00: A first, then C if the graph must reflect
Snowflake edits. D is rejected for now.

**Decided in Mission 02 ([ADR 0005](docs/adr/0005-canonical-source-and-verified-graph.md)):**
B for the graph source (built from the rows of the one selected source), with
A's committed expected manifest as the check and C's identity record. Record:
[MISSION_02_CANONICAL_KNOWLEDGE.md](docs/missions/MISSION_02_CANONICAL_KNOWLEDGE.md).

### 03 Question corpus and frozen evaluation sets

- Starts from the 24 authored questions in `data/ground_truth/v1/questions.json`
  (stable ids, paraphrase families, answerability and evidence-case labels).
  Splits must keep each `family_id` in one split.
- Questions are generated from Mission 01's ground truth by templates (one
  per question intent: symptom lookup, part dependency, procedure lookup,
  supersession, unanswerable), then paraphrased.
- Paraphrasing alternatives: hand-written variants (free, small, slow to
  scale); the local model through Ollama (free, needs a review pass);
  a hosted model (paid, not approved). Recommendation: templates plus local
  paraphrases, every paraphrase reviewed once and then frozen.
- Relevance judgments come from ground truth, not from a model.
- The frozen set is versioned (`eval/v1/`), never edited in place, and split
  into development and held-out parts.
- Includes deliberately unanswerable questions (absent entities, absent
  topics, false premises).
- **Done in Mission 03.** Outcome differs from the recommendation above: no
  local-model paraphrases. Wording comes from hand-written frames and a
  lexicon, labels from rules over the records, so the corpus rebuilds byte
  for byte without a model (ADR 0006). Files are in `data/questions/v1/`, not
  `eval/v1/`. Partitions: demand, dev, heldout, challenge; families sit
  inside leakage groups. Record:
  [MISSION_03_QUESTION_CORPUS.md](docs/missions/MISSION_03_QUESTION_CORPUS.md).

### 04 Claim-level verification and unanswerable handling

| Option | Pros | Cons |
| --- | --- | --- |
| A. Structured output: the model returns claims as (subject, predicate, object) or (subject, attribute, value) with cited fact IDs; code checks each against tool results | Deterministic, explainable, testable | Needs a model that follows a schema; free text must be rendered from verified claims |
| B. An NLI model checks each sentence against evidence | Handles free text | New model, non-deterministic, hard to explain |
| C. A second LLM as judge | Easy to add | Same failure modes as the model being checked; cost |

Recommendation: A. Not-found results do not count as evidence. Unanswerable
questions get a typed refusal (not found, out of scope, insufficient
evidence) measured on the Mission 03 set.

- **Done in Mission 04.** A, as recommended, with a request-scoped evidence
  ledger and template rendering (ADR 0007). Nine claim types are checked;
  paraphrase, causal, document-change, temporal and recommendation claims are
  typed and withheld. Measured on dev only; held-out is not scored yet.
  Record: [MISSION_04_CLAIM_VERIFICATION.md](docs/missions/MISSION_04_CLAIM_VERIFICATION.md).

### 05A Agent reliability recovery

Inserted before Mission 05 because Mission 04's live results (5 of 8 live
tests, 9 of 26 dev questions) showed the agent could not use the verifier
well: no entity resolution, label-only search, and the model writing claims
the graph could answer directly. Decision: [ADR 0008](docs/adr/0008-deterministic-first-routing.md).
Record: [MISSION_05A_RELIABILITY_RECOVERY.md](docs/missions/MISSION_05A_RELIABILITY_RECOVERY.md).
It adds the lexical retrieval baseline Mission 05 compares against (BM25
over sections, in memory, no new dependency); it does not choose between
the options below.

### 05 Retrieval

Outcome (Mission 05, [ADR 0009](docs/adr/0009-graph-enhanced-lexical-retrieval.md),
[report](docs/evaluation/retrieval/REPORT.md)): on 150 dev questions, BM25
MRR 0.746, dense 0.818, hybrid 0.793. Graph signals (version policy,
document lineage, document class) raise each to 0.956, 0.970 and 0.960; the
differences between bases are then within the confidence interval. The
served ranking is BM25 plus graph signals. Dense retrieval is implemented
and evaluated but not served. Measured on dev only, and two graph
mechanisms were designed on dev. Held-out confirmation is still open.

The plan as written before the mission:

All options are measured on the frozen set (recall@k, MRR, nDCG) before one
is adopted. Mission 05A's BM25 section index is the lexical baseline (dev
recall@1 0.747, MRR 0.815 on 150 eligible document questions, against
rule-derived labels).

| Option | Necessity check |
| --- | --- |
| Lexical: SQLite FTS5 (BM25) from the standard library | Baseline; no new dependency |
| Dense: a local embedding model through Ollama, brute-force cosine in NumPy | Adopt only if it beats lexical on paraphrased questions |
| Vector database | Not needed for a few hundred documents; reconsider only above roughly 100,000 vectors |
| Hybrid: reciprocal rank fusion of lexical and dense | Adopt if it beats both |
| Graph-enhanced: expand hits along `documents`, `dependsOn`, `partOf` | Adopt if it improves investigation questions |

### 06 Question intelligence and coverage

- Clustering alternatives: k-means or agglomerative clustering on local
  embeddings (NumPy or scikit-learn); HDBSCAN (extra dependency). Start with
  agglomerative clustering with a distance threshold, judged against the
  intent labels the corpus already has.
- Canonical question per cluster: the member closest to the centroid first;
  generated rewording only if that reads poorly.
- Coverage: a canonical question is covered when retrieval returns an
  article that ground truth says answers it. Gaps are clusters with no
  answering article. Ground truth makes this measurable.

### 07 Ontology extensions with provenance

- New classes for `Symptom` and `FailureMode`, linking incidents, parts,
  articles and procedures.
- Provenance with a small subset of PROV-O (`prov:wasDerivedFrom`,
  `prov:wasGeneratedBy`) for generated and inferred facts, instead of a custom
  vocabulary.
- A property-chain rule (R4) only if Mission 08 needs it, with a fixpoint test.

### 08 Evidence-backed investigation

Given an incident: candidate failure modes, affected parts and their
dependencies, matching procedures and articles, each step citing graph facts
or retrieved text. Verified with Mission 04's checker.

### 09 Knowledge integrity and evaluation workspace

Pages for coverage, gaps, integrity checks (validator results) and evaluation
runs over time. Built on the existing design system; not a redesign.

### 10 Engineering hardening

Browser acceptance tests over the static build, automated accessibility
checks on every route, an OpenAPI-to-TypeScript contract test, dependency
audit in CI, ruff, deadline and concurrency control in the agent, structured
logging. Each tool is chosen for a specific failure it catches.

### 11 Secure deployment and release acceptance

The requirements in
[docs/security/HOSTED_LIVE_AGENT.md](docs/security/HOSTED_LIVE_AGENT.md) and
the release criteria in [ACCEPTANCE_CRITERIA.md](ACCEPTANCE_CRITERIA.md).

## Decisions requiring review

| ID | Decision | Recommendation | Needed by |
| --- | --- | --- | --- |
| R-1 | May Mission 01 change incident, article and procedure titles and text while keeping every entity ID? | **Approved 2026-12-23** and done: IDs, dates and DEPENDS_ON kept; text and relationships regenerated | done |
| R-2 | How procedures connect to equipment: widen `med:documents` to `KnowledgeResource`, or add a new property | **Approved conditionally 2026-12-23.** Outcome: new `med:appliesTo`, because `documents` does not mean applicability (rationale in the Mission 01 spec) | done |
| R-3 | Where ground truth lives: inside `generate_dataset()` output, or a separate function | **Approved with independence 2026-12-23.** Outcome: hand-authored answer key in `data/ground_truth/v1/`, checked by an independent validator; not produced by the generator | done |
| R-4 | Source-to-graph option (A, B or C above) | **Decided in Mission 02:** B with A's manifest and C's identity record (ADR 0005) | done |
| R-5 | Local embedding model and whether dense retrieval is adopted | **Decided in Mission 05:** `nomic-embed-text:v1.5` through local Ollama (owner authorized); dense is evaluated, not served, because graph-enhanced BM25 is within its confidence interval without a model (ADR 0009) | done |
| R-6 | Reword the agent's "grounded" label before Mission 04 lands | **Done in Mission 04:** the badge is removed from the agent page; the page shows the response status and the verified claims. The API field keeps its ID-only meaning | done |
| R-7 | Does the public demo need a hosted live agent, given its cost and risk? | Not until Missions 04 and 10 are done; recorded runs meanwhile | Mission 11 |
| R-8 | Who reviews the 80-question corpus packet (F-16), and is one reviewer enough? | One independent reviewer for the packet; a second only for disagreements. Mission 05 reported dev results without it and exported an 18-row first batch (`data/questions/v1/review/batches/`) | Before any held-out result is reported |
| R-9 | Publish bench-v1 with the repository history, including the heldout and challenge annotations? | **Approved 2026-12-23 (Option A) at the MVP release.** bench-v1 becomes a public evaluation and regression set; results on it are not blind. A blind evaluation needs a new benchmark kept outside this repository ([protocol 1a](docs/evaluation/EVALUATION_PROTOCOL.md#1a-publication-status-of-bench-v1-2026-12-23)) | done; new blind benchmark not scheduled |

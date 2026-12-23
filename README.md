# MedGraph

MedGraph is a knowledge graph for a medical-device field-service domain. It
shows what technicians ask, what the knowledge base can and cannot answer,
how records and documents connect, and why each answer is true: derived facts
carry proofs, and the agent shows only claims that code has checked against
its tool results.

It is an independent engineering project built end to end: a synthetic data
generator and validator, an OWL ontology with SHACL shapes, a rule reasoner
with proofs, a FastAPI service over Snowflake, graph-enhanced retrieval, a
deterministic-first agent with a claim verifier, a question corpus with
frozen evaluation splits, and a Next.js front end.

**Live demo: [medgraph-sand.vercel.app](https://medgraph-sand.vercel.app/)**

> **All data is synthetic.** Every hospital site, engineer, system, part,
> incident, work order, question and document was generated for this project.
> None of it describes a real organization, person or device.

![MedGraph home page: three part records, two stated dependencies, and the dependency the reasoner derived](docs/screenshots/landing.jpg)

## What it does

- **Shows what people ask.** A simulated log of 480 service questions from
  277 sessions groups into 141 recurring information needs. Each need is
  marked documented, partly documented, a documentation gap, or about
  equipment the dataset does not have, with the equipment and documents behind
  it. Twelve predefined intent categories describe the demand; separately, a
  local embedding model clusters the 290 distinct wordings into 57 groups
  without using those labels.
- **Models the domain as an ontology.** Sites, systems, parts, procedures,
  articles, incidents, work orders and engineers are 15 OWL classes with 16
  object properties, and SHACL shapes the data is validated against.
- **Derives facts it can explain.** A bounded reasoner applies three rules
  (transitivity, inverses, subclass typing) to 854 asserted triples and adds
  800 inferred ones, each with the stated facts and ontology axiom it came
  from.
- **Serves one verified source.** The API reads either Snowflake (through a
  SELECT-only role) or an offline copy, checks the rows against a committed
  manifest of dataset v1, and builds the graph from those same rows. If the
  source does not match, the knowledge endpoints return 503 and `GET /ready`
  says why.
- **Finds the right document.** Search ranks article and procedure sections
  with BM25 plus three graph signals: drop superseded revisions, follow a
  named article to its current revision, and prefer the kind of document
  asked for.
- **Answers only what it can check.** Clear questions take a fixed graph route
  with no model call. Others go to a local model that can call six typed,
  read-only tools. Either way the answer is a list of typed claims. A
  deterministic verifier checks twelve claim types against the tool results
  and the dataset, refuses five more it cannot check (paraphrase, cause,
  recommendation, dates, document changes), and a structural relevance check
  keeps claims that are true but off the question out of the answer text.
  Withheld claims are shown with the reason.

## Architecture

![Containers and components](docs/architecture/diagrams/02-containers.svg)

A seeded generator produces every record. Snowflake stores them; the API
reads them, verifies them against the expected manifest, and builds the RDF
graph, the reasoner's proofs and the search index from them. The Next.js app
calls the API in live mode, or reads a committed JSON snapshot of the same
routes in static mode, which is what the hosted demo serves. The agent and
the local model run only in live mode.

The [system design](docs/architecture/SYSTEM_DESIGN.md) covers each part with
diagrams, and nine [architecture decision records](docs/README.md#architecture-decision-records)
explain the main choices.

## Walkthrough

**What people ask.** Demand by coverage: 43% of demand records are about a
documented need, 28% ask about equipment the dataset has but no document
covers, and 17% name equipment or records it does not have.

![Questions page: corpus and demand counts, and demand by coverage](docs/screenshots/questions.jpg)

**A documentation gap.** Asked 8 times in 7 sessions: a procedure for the
peristaltic mechanism on the IP-3 infusion pump. The part is in the graph; no
article or procedure is about it.

![A documentation gap: the IP-3 peristaltic mechanism, with no linked documents](docs/screenshots/questions-gap.jpg)

**Records and their connections.** Each entity page shows its attributes and
a graph of its direct relationships, stated and inferred.

![Product system SYS-005 with its relationship graph](docs/screenshots/entity-graph.jpg)

**Reasoning with proofs.** PART-0004 depends on PART-0001 because it depends
on PART-0005, which depends on PART-0001, and `dependsOn` is transitive.

![Reasoning view for PART-0004 with one proof expanded](docs/screenshots/reasoning-proof.jpg)

**An answer with evidence.** A fixed graph route, no model call. The second
fact is inferred, with its rule and sources.

![Agent answering what PART-0004 depends on, with its evidence](docs/screenshots/agent-part-0004.jpg)

**A withheld claim.** A model-assisted run (`qwen2.5:7b`). The model proposed
two claims; one is backed by a tool result, the other used a class that is
not in the ontology, so it is withheld and the answer is marked partly
answered.

![Model-assisted run with one verified claim and one withheld](docs/screenshots/agent-withheld.jpg)

The hosted demo cannot run the agent, so its Ask page shows ten recorded runs
from 2026-12-23, labelled as recorded: eight took fixed graph routes with no
model call, and two were model-assisted.

## Measured results

All figures below are on the development split, scored against rule-derived
labels that no person has reviewed yet.

![Retrieval results on the development split](docs/screenshots/retrieval-results.jpg)

Retrieval on 150 development questions (run `20261223T205758Z-8ac39d9`):

| Method | Right document first | In the top 5 | MRR |
| --- | --- | --- | --- |
| BM25 | 63% | 88% | .746 |
| Dense (`nomic-embed-text` v1.5) | 73% | 93% | .818 |
| Hybrid (rank fusion) | 68% | 91% | .793 |
| **BM25 + graph (served)** | 92% | 100% | .956 |
| Dense + graph | 94% | 100% | .970 |
| Hybrid + graph | 93% | 100% | .960 |

With the graph signals in place, embeddings add .014 MRR, with a 95%
interval of -0.009 to 0.038, so the site serves BM25 plus the graph and needs
no model to search ([ADR 0009](docs/adr/0009-graph-enhanced-lexical-retrieval.md),
[report](docs/evaluation/retrieval/REPORT.md)). Two of the graph signals were
designed after studying failures on these questions, so the gain on new
questions is not established. An earlier BM25 figure (.815) used the answer
key to drop superseded documents; these runs use no annotation at query time.

End to end, 26 of 26 development questions and 25 of 25 regression questions
were answered as expected, all through fixed graph routes with no model call.
With routing turned off, the local model alone answered 17 of 26. The claim
verifier matches the expected status on 61 of 61 claims in its benchmark.
That benchmark was written alongside the verifier, so it shows the rules do
what they were written to do, not accuracy on unseen claims
([verification report](docs/evaluation/verification/VERIFICATION_REPORT.md)).

## Tech stack

| Responsibility | Tools |
| --- | --- |
| Data generation and storage | Python generator with a fixed seed; Snowflake with the Python connector |
| Knowledge representation | RDF and OWL in Turtle, SHACL, rdflib, pySHACL |
| Reasoning | Custom rule reasoner in Python (3 rules, per-triple proofs) |
| Retrieval | BM25 over sections plus graph signals; `nomic-embed-text:v1.5` through Ollama for the dense comparison and question clustering |
| API | FastAPI, pydantic, uvicorn; Python 3.14 managed with uv |
| Agent | OpenAI Python SDK against any OpenAI-compatible endpoint; Ollama with `qwen2.5:7b` by default |
| Frontend | Next.js 16 (App Router), React 19, TypeScript, Tailwind CSS 4 |
| Hosting | Vercel, static build only |
| Quality | pytest, ESLint, `next build`, GitHub Actions |

## Quick start

The web app without a backend, from `web/`:

```bash
npm install
```

```bash
NEXT_PUBLIC_DATA_MODE=static npm run build && npm start
```

The backend tests need no credentials, from `backend/`:

```bash
uv sync && uv run pytest
```

The live stack needs Ollama, and Snowflake unless you run the API with
`MEDGRAPH_SOURCE=offline`, which serves the same dataset from an in-memory
copy:

1. `./scripts/setup-hooks.sh`
2. `cp .env.example backend/.env` and fill in the values you need.
3. For Snowflake: run `snowflake/setup/001` to `003` as `ACCOUNTADMIN`, then
   `uv run python -m medgraph.load_snowflake` from `backend/`.
4. `ollama pull qwen2.5:7b`, then `OLLAMA_CONTEXT_LENGTH=8192 ollama serve`.
5. `uv run uvicorn medgraph.api.app:app --port 8000` from `backend/`.
6. `cp .env.example .env.local && npm install && npm run dev` from `web/`,
   then open <http://localhost:3000>.

The [developer guide](docs/DEVELOPER_GUIDE.md) explains each step, the
configuration, and what to do when something fails.

## Engineering verification

- **Tests:** 591 offline backend tests cover the generator, SHACL validation,
  ontology, reasoner, source verification, question corpus, retrieval,
  routing, claim verification, API, agent loop and snapshot freshness, with
  Snowflake mocked and the model scripted. 23 more run against live
  Snowflake and Ollama when enabled.
- **Frontend:** `npm run lint` and a type-checked `npm run build`.
- **CI:** GitHub Actions runs the offline suite, lint and build on every push
  to `main` and on pull requests.
- **Reproducibility:** the generator, reasoner, corpus and snapshot are
  deterministic; checks fail if the dataset, corpus fingerprint or committed
  snapshot drift from the code.
- **Published data:** tests fail if any question ID, answer key, or held-out
  or challenge question appears in the static snapshot.
- **Least privilege:** the API connects as `MEDGRAPH_READER` (USAGE and
  SELECT only), so Snowflake itself refuses writes. The warehouse is X-Small
  with a 60 second auto-suspend behind a 10 credit resource monitor.

## Documentation

| Document | Contents |
| --- | --- |
| [Developer guide](docs/DEVELOPER_GUIDE.md) | Setup, configuration, workflows, testing, troubleshooting |
| [System design](docs/architecture/SYSTEM_DESIGN.md) | Architecture and diagrams |
| [Project state](docs/PROJECT_STATE.md) | What works today and how it was verified |
| [Findings register](docs/engineering/ENGINEERING_STATE.md) | Defects found, their evidence and remediation |
| [Evaluation](docs/evaluation/README.md) | Question corpus, protocol and every experiment |
| [API reference](docs/engineering/API.md) | Routes with real responses |
| [Security](docs/security/SECURITY.md) | Trust boundaries, controls, known gaps |
| [Roadmap](docs/ROADMAP.md) | Planned work and open decisions |

The full index is in [docs/README.md](docs/README.md).

## Limitations

- **Synthetic, rule-labelled data.** The demand log, intents, coverage and
  evaluation labels were generated and assigned by rule; no person has
  reviewed them yet. A link between a need and a document means the document
  is about the same part, not that it answers the question.
- **The benchmark is public.** The held-out and challenge questions and their
  annotations are in this repository's history, so bench-v1 is a public
  evaluation and regression set, not a blind one. The held-out split has not
  been evaluated; a blind evaluation would need a new benchmark kept outside
  the repository
  ([protocol](docs/evaluation/EVALUATION_PROTOCOL.md#1a-publication-status-of-bench-v1-2026-12-23)).
- **Small reasoner.** Transitivity, inverses and subclass typing only; no
  domains and ranges, property chains, cardinality or disjointness
  ([reasoner profile](docs/evaluation/REASONER_PROFILE.md)).
- **Verification has limits.** Document content is checked as exact
  quotation only. Relevance is checked structurally (entities, predicates,
  directions, classes, sections), not as general language understanding, so a
  verified answer can still miss the point of a question.
- **Small local model.** Questions outside the fixed routes depend on
  `qwen2.5:7b`, which fails more often (17 of 26 without routing) and can be
  slow on a laptop. The agent is single-turn, with a 55 second request
  deadline.
- **Local backend only.** The API has no authentication and allows one
  origin. Only the static demo is hosted; the
  [hosted backend plan](docs/engineering/HOSTED_BACKEND_PLAN.md) lists what a
  hosted backend would need.

## License

[MIT](LICENSE)

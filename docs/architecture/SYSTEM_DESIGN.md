# System design

This document describes how MedGraph is built, using the diagrams in
[`diagrams/`](diagrams). Each diagram is an SVG generated from
[`diagrams/source/diagrams.py`](diagrams/source/diagrams.py) (standard library
Python, no dependencies). To change a diagram, edit that file and run:

```bash
python3 docs/architecture/diagrams/source/diagrams.py
```

Every number and name in the diagrams was checked against the code on the
date of the last regeneration. The counts come from the seed-42 dataset and
are also recorded in `web/public/snapshot/manifest.json`.

Contents:

1. [System context](#1-system-context)
2. [Containers and components](#2-containers-and-components)
3. [Data and knowledge lifecycle](#3-data-and-knowledge-lifecycle)
4. [Ontology and domain model](#4-ontology-and-domain-model)
5. [Reasoning and proof flow](#5-reasoning-and-proof-flow)
6. [Agent execution sequence](#6-agent-execution-sequence)
7. [Deployment: live and static](#7-deployment-live-and-static)
8. [Known constraints](#8-known-constraints)

Trust boundaries are covered in
[`../security/SECURITY.md`](../security/SECURITY.md).

## 1. System context

![System context](diagrams/01-system-context.svg)

MedGraph has two kinds of user. A reviewer explores the data, the reasoning
and the agent in a browser. A developer runs the stack, loads Snowflake and
regenerates the static snapshot. MedGraph depends on three external systems:

| System | Used for | Needed by |
| --- | --- | --- |
| Snowflake | Entity records and the relationship table | Live entity and search routes, 3 agent tools |
| LLM endpoint | Tool-calling chat completions | `POST /agent` only |
| Vercel | Hosting the static build | The public demo only |

Everything else, including the reasoner and the knowledge graph, runs inside
the API process.

## 2. Containers and components

![Containers and components](diagrams/02-containers.svg)

| Part | Location | Responsibility |
| --- | --- | --- |
| Web app | `web/` | Next.js App Router pages. Data is fetched in client components through `web/lib/api.ts`. |
| FastAPI service | `backend/src/medgraph/api/app.py` | Seven routes, request validation, CORS, the agent timeout. Knowledge routes answer 503 unless the source is verified. |
| Readiness and reconciliation | `backend/src/medgraph/api/readiness.py`, `backend/src/medgraph/reconcile.py` | Reads every table of the selected source at startup, compares it row by row with the committed expected manifest, and builds the graph from those rows. Read-only; never repairs. |
| Repository | `backend/src/medgraph/api/repository.py` | The only code that runs SQL at request time, against the one source `MEDGRAPH_SOURCE` selects (`snowflake` or `offline`). Bound parameters, `MAX_LIMIT = 500`, `USE SECONDARY ROLES NONE` on each Snowflake connection. |
| Knowledge graph and reasoner | `backend/src/medgraph/graph/` | Builds the asserted RDF graph and derives inferred triples with proofs. Built once per process from the verified source rows (`knowledge_graph()` returns the graph held by the readiness state). |
| Agent | `backend/src/medgraph/agent/` | Tool-calling loop (`agent.py`) and the typed tool registry (`tools.py`). |
| Snapshot generator | `backend/src/medgraph/snapshot.py` | Writes the static JSON the hosted demo reads. |
| Static snapshot | `web/public/snapshot/` | 519 committed JSON files: entity lists, entity records, reasoning results, a search index, a manifest and 3 recorded agent runs. |

In live mode the browser calls the API directly, so the API allows CORS from
`http://localhost:3000` only. In static mode, `web/lib/api.ts` loads
`web/lib/snapshot.ts` instead and no network call leaves the site.

## 3. Data and knowledge lifecycle

![Data and knowledge lifecycle](diagrams/03-data-lifecycle.svg)

`generate_dataset(seed=42)` in `synthetic_data.py` is the single source of
data. It produces 254 entities across 9 tables (6 departments, 10 hospital
sites, 18 field service engineers, 8 product systems, 45 parts, 12 service
procedures, 25 knowledge articles, 50 incidents, 80 work orders) plus 74
relationship rows (30 `DEPENDS_ON`, 7 `SUPERSEDES`, 25 `DOCUMENTS`, 12
`APPLIES_TO`).

Text, article series and documentation links come from the authored scenario
catalog in `scenarios.py` (dataset v1, Mission 01): each article series
covers one component and one fictional failure mode, revisions supersede only
their predecessor, and procedures apply to the part named in their title.
`medgraph.validation` checks emitted data against that catalog and against
the hand-authored answer key in `data/ground_truth/v1/` without calling the
generator's own logic. `medgraph.manifest` writes the dataset's identity to
`data/manifests/medgraph-v1-seed42.json`: a per-row digest and fingerprint for
every table, counts, the ontology fingerprint, the reasoner profile, a graph
fingerprint and the validation result. Its canonicalization rules are in
[ADR 0005](../adr/0005-canonical-source-and-verified-graph.md). The rows reach
the running system in three ways:

- **Warehouse path.** `python -m medgraph.load_snowflake` runs
  `snowflake/setup/002_core_schema.sql`, then truncates and reloads every
  table, so each run leaves the same contents. It is never run by the API.
- **API startup.** The API reads every table of one source, chosen by
  `MEDGRAPH_SOURCE`: `snowflake` (default, the read-only role) or `offline`
  (an in-memory SQLite copy of the seed-42 rows, same SQL).
  `medgraph.reconcile.verify` compares each row with the expected manifest.
  Only if every table matches does it build the graph from those same rows:
  `build_asserted_graph()` turns them into 854 RDF triples. The reasoner adds 800 inferred triples, each with a proof, using
  axioms from `ontology/medgraph.ttl`. `ontology/shapes.ttl` (6 SHACL node
  shapes) validates the generated data in the test suite; it is not run at
  request time. The graph's fingerprint must equal the manifest's. The result
  is one of `ready`, `mismatch`, `unavailable` or `unverified`; entity,
  search, reasoning and agent routes serve only when it is `ready`, and
  `GET /ready` explains any other state. There is no automatic fallback from
  Snowflake to the offline copy.
- **Snapshot path.** `python -m medgraph.snapshot` selects the offline source
  (the 002 schema in SQLite, with `ILIKE` rewritten to `LIKE`), requires the
  same verification to pass, calls the real GET routes through FastAPI's
  `TestClient`, and writes the responses as JSON. `manifest.json` names the
  dataset and graph fingerprints it was built from. The output is deterministic, and
  `backend/tests/test_snapshot.py` fails if the committed files are stale.

Entity reads and reasoning therefore always describe the same rows. A row
edited by hand in Snowflake makes the API report `mismatch` and close the
knowledge routes at its next start. A change made after a successful start is
not detected until the API restarts. [ADR 0005](../adr/0005-canonical-source-and-verified-graph.md)
records the decision; it supersedes [ADR 0004](../adr/0004-two-read-paths-from-one-seed.md).

## 4. Ontology and domain model

![Ontology and domain model](diagrams/04-ontology-model.svg)

The ontology (`ontology/medgraph.ttl`) has 15 classes under
`med:BusinessEntity`, 16 object properties and 6 datatype properties. The
reasoner uses three kinds of axiom from it:

- `owl:TransitiveProperty` on `dependsOn` (Part to Part) and `supersedes`
  (KnowledgeArticle to KnowledgeArticle), for rule R1.
- Six `owl:inverseOf` pairs, for rule R2.
- `rdfs:subClassOf`, for rule R3.

Domains and ranges are documentation and test inputs. The reasoner does not
infer types from them.

The SHACL shapes constrain six classes:

| Shape | Constraints |
| --- | --- |
| WorkOrder | exactly one `status` in {open, in_progress, closed}; exactly one `assignedTo` a FieldServiceEngineer |
| Part | exactly one `partOf` a ProductSystem; at most one `criticality` in {low, medium, high, critical} |
| ProductSystem | exactly one `serialNumber` matching `^SN-[0-9]{6}$`; at least one `installedAt` a HospitalSite |
| Incident | exactly one `severity` in {minor, major, critical} |
| KnowledgeArticle | exactly one `documents`, a Part |
| ServiceProcedure | exactly one `appliesTo`, a Part |

`documents` (an article describes a component) and `appliesTo` (a procedure
is performed on a component) are separate properties so that "what is
written about X" and "what can be done to X" stay distinct questions.

## 5. Reasoning and proof flow

![Reasoning and proof flow](diagrams/05-reasoning-proof.svg)

`reason(asserted, ontology)` in `graph/reasoner.py` applies three rules in a
fixed order and returns a new graph plus one proof per inferred triple:

| Rule | Input | Output | Count (seed 42) |
| --- | --- | --- | --- |
| R1 transitivity | asserted edges of a transitive property | the start and end of each shortest asserted chain of length 2 or more | 11 |
| R2 inverse | asserted `a P b` where `P owl:inverseOf Q` | `b Q a` | 281 |
| R3 subclass type | asserted `x rdf:type C` | `x rdf:type` each superclass of `C` | 508 |

A proof is `{"inferred", "rule", "from", "axioms"}`. `from` lists only
asserted triples. A candidate that is already asserted, or already has a
proof, is skipped, so the first rule to reach a triple owns its proof.
Iteration is sorted, so the output is the same on every run, and the asserted
graph is never modified.

The worked example in the diagram is real output of
`GET /reason/Part/PART-0004`. PART-0004 (Collimator assembly) depends on
PART-0005 (Gantry bearing), which depends on PART-0001 (Detector array). R1
infers that PART-0004 depends on PART-0001 and cites both asserted edges and
the transitivity axiom. The web app shows this as a sentence with the proof
underneath.

Rules read asserted triples only, so every proof is one step deep. For the
current ontology this loses nothing: a second pass over asserted plus inferred
triples adds no new triple. It would matter if, for example, a transitive
property gained an inverse. [ADR 0001](../adr/0001-bounded-rule-reasoner.md)
explains the choice, and
[REASONER_PROFILE.md](../evaluation/REASONER_PROFILE.md) has the measurements.

## 6. Agent execution sequence

![Agent execution sequence](diagrams/06-agent-sequence.svg)

`POST /agent` takes `{"question": "..."}` (1 to 500 characters, no other
fields) and runs `agent.answer()` in a worker thread with a 60 second limit.
The loop:

1. Sends the system prompt, the question and the tool schemas to the model
   with `temperature=0`.
2. If the reply has tool calls, each call's arguments are parsed by the
   tool's pydantic model (`extra="forbid"`). Valid calls run and their results
   are recorded in the trace and in a request-scoped evidence ledger, which
   gives each item an ID (E1, E2, ...) that the model sees. List results are
   capped at 40 items. Invalid
   arguments are returned to the model as an error without running anything;
   a second invalid request in the same run ends it with "I don't know."
3. If the reply has no tool calls, it should be a JSON answer plan: typed
   claims citing evidence IDs. A deterministic verifier checks each claim
   against the ledger and the dataset; only supported claims are rendered, by
   template, and the rest are withheld with their status and reason
   ([CLAIM_VERIFICATION.md](CLAIM_VERIFICATION.md), diagram 09). A reply that
   is not a plan gets one repair request inside the 6 steps.
4. After 6 steps without a plan, the run ends with "I don't know."

The response is the `AgentResponse` contract: `response_status`, `answer`,
`claims`, `citations`, `verification_summary`, `limitations`,
`dataset_identity`, `trace`, `steps` and `grounded` (every ID in the answer
came from a tool; kept from Mission 00). The model's draft is kept internally
but not returned. The API maps a timeout to 504 and an unreachable or failing
model to 503.

The six tools are:

| Tool | Reads from | Arguments |
| --- | --- | --- |
| `search_entities` | repository (Snowflake) | `query`, `limit` up to 10 |
| `get_entity` | repository (Snowflake) | `class_name`, `entity_id` |
| `list_entities` | repository (Snowflake) | `class_name`, `limit` up to 20 |
| `reason_about` | knowledge graph | `class_name`, `entity_id` |
| `get_relationship` | knowledge graph | `class_name`, `entity_id`, `predicate` (enum of the 16 object properties), `direction` (outgoing, incoming or both) |
| `search_knowledge` | section index over articles and procedures, ranked by BM25 plus graph signals (ADR 0009) | `query`, optional `entity_id`, `document_types`, `include_superseded`, `limit` up to 10 |

[ADR 0002](../adr/0002-grounding-check-in-code.md) records the tool design;
[ADR 0007](../adr/0007-claim-level-verification.md) records claim-level
verification, which replaced the ID-only grounding check as the safeguard.

## 7. Deployment: live and static

![Deployment](diagrams/07-deployment.svg)

`web/next.config.ts` fixes the data mode at build time:

```ts
NEXT_PUBLIC_DATA_MODE: process.env.NEXT_PUBLIC_DATA_MODE ?? (process.env.VERCEL ? "static" : "live")
```

| | Live | Static |
| --- | --- | --- |
| Where | A developer machine | Vercel (or `NEXT_PUBLIC_DATA_MODE=static` locally) |
| Data source | FastAPI on port 8000 | `web/public/snapshot/` |
| Snowflake, LLM | Required for entity routes and the agent | Not used |
| Agent page | Live calls | Three recorded runs, labelled as recorded |
| Footer status | "API connected" when `/health` answers | "Static snapshot" |

A live build does not fall back to the snapshot if the API is down: it shows
an error state. The static build makes no API calls.
[ADR 0003](../adr/0003-static-snapshot-for-hosting.md) explains the split.
Deployment steps are in
[`../engineering/DEPLOY_VERCEL.md`](../engineering/DEPLOY_VERCEL.md). A plan for
a hosted live backend, not implemented, is in
the [hosted backend plan](../engineering/HOSTED_BACKEND_PLAN.md).

## 8. Known constraints

- The reasoner covers transitivity, inverses and subclass typing only, in one
  pass. There are no property chains, cardinality or disjointness inferences,
  and no inference from domains or ranges.
- Claim verification checks twelve claim types; paraphrase, causal, temporal,
  recommendation and document-change claims are refused and withheld, not
  checked. Relevance to the question is checked structurally (entity,
  predicate, direction, class, section), not semantically (F-17).
- The agent is single-turn, with no conversation memory.
- The live API has no authentication and allows one origin. It is meant for
  local use.
- The knowledge graph is rebuilt from the generator in each API process; it is
  not persisted.

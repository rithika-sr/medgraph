# MedGraph documentation

Start with the [project README](../README.md) for what MedGraph is and how to
run it. The documents below go deeper.

Project status: [PROJECT_STATE.md](PROJECT_STATE.md) (what works today and
how it was verified), [engineering/ENGINEERING_STATE.md](engineering/ENGINEERING_STATE.md)
(findings register, open and resolved, with evidence), [ROADMAP.md](ROADMAP.md)
(planned work and decisions) and
[engineering/ACCEPTANCE_CRITERIA.md](engineering/ACCEPTANCE_CRITERIA.md)
(definition of done).

| Document | Read it for |
| --- | --- |
| [Developer guide](DEVELOPER_GUIDE.md) | Setup, configuration, every workflow, testing, troubleshooting |
| [System design](architecture/SYSTEM_DESIGN.md) | Architecture, data lifecycle, ontology, reasoning, agent, deployment, with diagrams |
| [Claim verification](architecture/CLAIM_VERIFICATION.md) | How agent answers are checked claim by claim |
| [API reference](engineering/API.md) | Routes, parameters, real example responses, errors |
| [Security and data governance](security/SECURITY.md) | Trust boundaries, secrets, Snowflake access, known gaps |
| [Agent threat model](security/AGENT_THREAT_MODEL.md) | Failure modes of agent answers and what covers each |
| [Hosted live agent requirements](security/HOSTED_LIVE_AGENT.md) | What a public live agent would need |
| [Evaluation](evaluation/README.md) | Question corpus, protocol, and every experiment with its runs |
| [Evaluation protocol](evaluation/EVALUATION_PROTOCOL.md) | Partitions, leakage rules, and the public status of bench-v1 |
| [Retrieval report](evaluation/retrieval/REPORT.md) | Lexical, dense, hybrid and graph-enhanced retrieval on dev |
| [Verification report](evaluation/verification/VERIFICATION_REPORT.md) | Claim verifier benchmark, dev and live-model results |
| [Missions](missions/README.md) | Dated engineering records for Missions 00 to 05 |
| [Deploying to Vercel](engineering/DEPLOY_VERCEL.md) | The static demo deployment |
| [Hosted backend plan](engineering/HOSTED_BACKEND_PLAN.md) | What a hosted API and model would need; not built |
| [Snowflake reload plan](engineering/SNOWFLAKE_RELOAD_PLAN.md) | The v0 to v1 reload, executed 2026-12-23 |
| [Ground truth v1](../data/ground_truth/v1/README.md) | Authored answer key and seed questions |
| [Screenshots](engineering/SCREENSHOTS.md) | How the README images are captured |
| [Showcase video script](showcase/VIDEO_SCRIPT.md) | Shot list and narration for the demo video |
| [Architecture decisions](#architecture-decision-records) | Why the main design choices were made |

## Architecture decision records

| ADR | Decision |
| --- | --- |
| [0001](adr/0001-bounded-rule-reasoner.md) | A bounded rule reasoner instead of a general OWL engine |
| [0002](adr/0002-grounding-check-in-code.md) | Enforce agent grounding in code, through typed read-only tools |
| [0003](adr/0003-static-snapshot-for-hosting.md) | Host the demo as a static snapshot, chosen at build time |
| [0004](adr/0004-two-read-paths-from-one-seed.md) | Two read paths from one seeded generator |
| [0005](adr/0005-canonical-source-and-verified-graph.md) | One selected source per process, verified against an expected manifest |
| [0006](adr/0006-rule-derived-question-corpus.md) | A rule-derived question corpus with separate answer keys and frozen splits |
| [0007](adr/0007-claim-level-verification.md) | Claim-level verification with a deterministic verifier |
| [0008](adr/0008-deterministic-first-routing.md) | Deterministic-first routing, with the model as a fallback |
| [0009](adr/0009-graph-enhanced-lexical-retrieval.md) | Serve word matching plus graph signals, not embeddings |

## Diagrams

All diagrams are SVG files in [architecture/diagrams/](architecture/diagrams),
generated from [architecture/diagrams/source/diagrams.py](architecture/diagrams/source/diagrams.py):

| File | Shows |
| --- | --- |
| `01-system-context.svg` | Users and external systems (C4 level 1) |
| `02-containers.svg` | Deployable parts and API components (C4 level 2) |
| `03-data-lifecycle.svg` | Generator to Snowflake, graph and snapshot |
| `04-ontology-model.svg` | Class hierarchy and object properties |
| `05-reasoning-proof.svg` | Rules R1 to R3 with the PART-0004 example |
| `06-agent-sequence.svg` | One `POST /agent` request |
| `07-deployment.svg` | Live and static modes |
| `08-trust-boundaries.svg` | Validation, secrets and permissions |
| `09-claim-verification.svg` | Evidence ledger, verifier and rendering for agent answers |
| `10-routing.svg` | Deterministic-first routing: QuestionSpec, routes, model-assisted loop, relevance |

## Repository root

[`CLAUDE.md`](../CLAUDE.md) holds the working rules for changes to this
repository, for people and coding agents alike.

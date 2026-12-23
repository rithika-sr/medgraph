# MedGraph documentation

Start with the [project README](../README.md) for what MedGraph is and how to
run it. The documents below go deeper.

Project state lives at the repository root:
[PROJECT_STATE.md](../PROJECT_STATE.md) (what works and how it was verified),
[ENGINEERING_STATE.md](../ENGINEERING_STATE.md) (findings with evidence),
[ROADMAP.md](../ROADMAP.md) (MedGraph 2.0, not yet built) and
[ACCEPTANCE_CRITERIA.md](../ACCEPTANCE_CRITERIA.md).

| Document | Read it for |
| --- | --- |
| [Developer guide](DEVELOPER_GUIDE.md) | Setup, configuration, every workflow, testing, troubleshooting |
| [System design](architecture/SYSTEM_DESIGN.md) | Architecture, data lifecycle, ontology, reasoning, agent, deployment, with diagrams |
| [API reference](engineering/API.md) | Routes, parameters, real example responses, errors |
| [Security and data governance](security/SECURITY.md) | Trust boundaries, secrets, Snowflake access, known gaps |
| [Claim verification](architecture/CLAIM_VERIFICATION.md) | How agent answers are checked claim by claim |
| [Agent threat model](security/AGENT_THREAT_MODEL.md) | Failure modes of agent answers and what covers each |
| [Verification report](evaluation/verification/VERIFICATION_REPORT.md) | Mission 04 benchmark, dev and live-model results |
| [Hosted live agent requirements](security/HOSTED_LIVE_AGENT.md) | What a public live agent would need |
| [Evaluation](evaluation/README.md) | Evidence scripts, reasoner profile, planned evaluation sets |
| [Missions](missions/README.md) | Mission process, the baseline record, the Mission 01 specification and record |
| [Deploying to Vercel](engineering/DEPLOY_VERCEL.md) | The static demo deployment |
| [Snowflake reload plan](engineering/SNOWFLAKE_RELOAD_PLAN.md) | Moving Snowflake from dataset v0 to v1 (not executed) |
| [Ground truth v1](../data/ground_truth/v1/README.md) | Authored answer key and seed questions |
| [Screenshots](engineering/SCREENSHOTS.md) | How the README images are captured |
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

All diagrams are SVG files in [architecture/diagrams/](architecture/diagrams/),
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
| `10-routing.svg` | Deterministic-first routing: QuestionSpec, routes, model-assisted loop, relevance (Mission 05A) |

## Other files at the repository root

- [`DEPLOYMENT.md`](../DEPLOYMENT.md): a plan for hosting the live backend.
  Nothing in it is built.
- [`ARCHITECTURE.md`](../ARCHITECTURE.md): the original design note, kept for
  history.
- [`CLAUDE.md`](../CLAUDE.md): working rules for changes to this repository.

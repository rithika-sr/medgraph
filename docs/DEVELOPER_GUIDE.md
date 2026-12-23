# Developer guide

How to set up, run, change and verify MedGraph. For how the parts fit
together, read [architecture/SYSTEM_DESIGN.md](architecture/SYSTEM_DESIGN.md)
first.

1. [Overview](#1-overview)
2. [Repository structure](#2-repository-structure)
3. [Prerequisites](#3-prerequisites)
4. [Environment configuration](#4-environment-configuration)
5. [Installation](#5-installation)
6. [Running in live mode](#6-running-in-live-mode)
7. [Running in static mode](#7-running-in-static-mode)
8. [Data workflow](#8-data-workflow)
9. [Ontology workflow](#9-ontology-workflow)
10. [Graph and reasoning workflow](#10-graph-and-reasoning-workflow)
11. [Agent workflow](#11-agent-workflow)
12. [Backend and API](#12-backend-and-api)
13. [Frontend](#13-frontend)
14. [Testing](#14-testing)
15. [Troubleshooting](#15-troubleshooting)
16. [Deployment](#16-deployment)
17. [Contribution standards](#17-contribution-standards)

## 1. Overview

MedGraph has a Python backend (`backend/`) and a Next.js frontend (`web/`).
The backend generates synthetic data, loads it into Snowflake, builds an RDF
graph, derives inferred facts with proofs, serves a read-only API, and runs
a tool-using agent. The frontend shows all of it, either against the live API
or from a committed static snapshot.

What you need depends on what you are working on:

| Task | Needs |
| --- | --- |
| Backend tests, reasoner, ontology, snapshot | uv only |
| Frontend in static mode | Node.js only |
| Entity and search routes | Snowflake |
| Agent | Ollama (or another OpenAI-compatible endpoint), plus Snowflake for 3 of its 5 tools |

## 2. Repository structure

```text
backend/
  src/medgraph/
    synthetic_data.py     seeded generator for all records
    scenarios.py          authored scenario catalog (failure modes, article series)
    validation.py         independent dataset validator (rules S, C, G, I)
    manifest.py           dataset version, seed and fingerprint
    snowflake_client.py   connection helper and connection check CLI
    load_snowflake.py     runs the DDL and reloads every table
    snapshot.py           writes web/public/snapshot
    insights.py           demand insights, coverage and clusters for /questions
    reconcile.py          source reconciliation against the expected manifest
    offline_db.py         in-memory source built from the generator (offline mode)
    graph/build_graph.py  rows to asserted RDF triples
    graph/reasoner.py     rules R1, R2, R3 with proofs
    api/app.py            FastAPI routes
    api/repository.py     read-only Snowflake queries
    agent/agent.py        pipeline: understand, route or model loop, verify, render
    agent/router.py       deterministic routes (Mission 05A)
    understanding/        QuestionSpec, entity resolution, composed queries, relevance
    retrieval/            BM25, dense, fusion and graph signals (Mission 05)
    corpus/               question corpus build and checks
    verification/         evidence ledger, claim verifier, rendering
    evaluation/           verification benchmark, dev and live runs, review tool
    agent/tools.py        six typed read-only tools
  tests/                  pytest suite (offline plus opt-in live tests)
  Dockerfile              API image (local use)
ontology/
  medgraph.ttl            OWL ontology
  shapes.ttl              SHACL shapes
snowflake/setup/          001 to 003 setup SQL, idempotent
web/
  app/                    App Router pages
  components/             shared UI
  lib/                    API client, snapshot reader, RDF helpers
  public/snapshot/        static snapshot (generated, committed)
data/                     ground truth, question corpus, manifests, indexes
docs/                     this guide, architecture, ADRs, evaluation, engineering notes
scripts/                  git hook setup, screenshot capture
.githooks/                commit-msg hook
.github/workflows/ci.yml  CI
docker-compose.yml        runs the API container locally
```

Project documentation lives in `docs/`; [docs/README.md](README.md) indexes
it. [engineering/HOSTED_BACKEND_PLAN.md](engineering/HOSTED_BACKEND_PLAN.md)
is a plan for a hosted live backend; none of it is built.

## 3. Prerequisites

| Tool | Version | Used for |
| --- | --- | --- |
| [uv](https://docs.astral.sh/uv/) | recent | Python 3.14 and backend dependencies (`uv` installs Python itself) |
| Node.js | 20.9 or later (CI uses 24) | The web app |
| Snowflake account | any edition | Entity and search routes, the loader |
| [Ollama](https://ollama.com/) | recent | The agent, with `qwen2.5:7b` |
| Docker | optional | `docker compose up` for the API |
| Google Chrome | optional | `scripts/capture-screenshots.mjs` |

## 4. Environment configuration

### Backend: `backend/.env`

Copy the template from the repository root and fill it in. The file is
git-ignored. Never commit it, and never put real values in `.env.example`.

```bash
cp .env.example backend/.env
```

| Variable | Read by | Notes |
| --- | --- | --- |
| `SNOWFLAKE_ACCOUNT`, `SNOWFLAKE_USER`, `SNOWFLAKE_PASSWORD` | `snowflake_client.py` | Required for anything that touches Snowflake |
| `SNOWFLAKE_ROLE` | setup and loader | An admin role, for example the one that ran the setup SQL |
| `SNOWFLAKE_WAREHOUSE`, `SNOWFLAKE_DATABASE`, `SNOWFLAKE_SCHEMA` | `snowflake_client.py` | `MEDGRAPH_WH`, `MEDGRAPH_DB`, `CORE` after setup |
| `SNOWFLAKE_API_ROLE` | `repository.py` | Role the API uses; defaults to `MEDGRAPH_READER` |
| `MEDGRAPH_SOURCE` | `reconcile.py`, `repository.py` | `snowflake` (default) or `offline`, the seed-42 rows in in-memory SQLite. No automatic fallback between them |
| `LLM_BASE_URL` | agent | Default `http://localhost:11434/v1` (Ollama) |
| `LLM_MODEL` | agent | Default `qwen2.5:7b` |
| `LLM_API_KEY` | agent | Ollama ignores it, but the client needs a non-empty value |
| `EMBED_BASE_URL` | `retrieval/embeddings.py` | Default `http://127.0.0.1:11434`; a host other than loopback is refused. Used only by the dense index and the retrieval experiment |
| `EMBED_MODEL` | `retrieval/embeddings.py` | Default `nomic-embed-text:v1.5`; an untagged model name is refused |
| `APP_ENV`, `API_PORT` | nothing yet | Present in the template, not read by the code |

Real environment variables take precedence over `backend/.env`.

### Frontend: `web/.env.local`

```bash
cp web/.env.example web/.env.local
```

| Variable | Default | Notes |
| --- | --- | --- |
| `NEXT_PUBLIC_API_BASE_URL` | `http://localhost:8000` | Inlined into the browser bundle |
| `NEXT_PUBLIC_DATA_MODE` | `live` locally, `static` on Vercel | Fixed at build time |

### Test switches

| Variable | Effect |
| --- | --- |
| `MEDGRAPH_SNOWFLAKE_IT=1` | Run the live Snowflake tests (the suite then reads Snowflake; otherwise `tests/conftest.py` selects the offline source) |
| `MEDGRAPH_LLM_IT=1` | Run the live agent tests |

## 5. Installation

```bash
git clone https://github.com/rithika-sr/medgraph.git
```

```bash
cd medgraph && ./scripts/setup-hooks.sh
```

The hook script sets `core.hooksPath` to `.githooks`, which enables the
commit-message check.

```bash
cd backend && uv sync
```

```bash
cd web && npm install
```

## 6. Running in live mode

Live mode needs the API, and the API needs a verified data source and Ollama
(section 11) for the agent. At startup the API reads every table of its source
and compares it with `data/manifests/medgraph-v1-seed42.json`. Entity, search,
reasoning and agent routes answer 503 until that check passes. With the
default `MEDGRAPH_SOURCE=snowflake` that means Snowflake must hold dataset v1
(section 8). To run without Snowflake, start the API with
`MEDGRAPH_SOURCE=offline`.

Terminal 1, the model:

```bash
OLLAMA_CONTEXT_LENGTH=8192 ollama serve
```

Terminal 2, the API, from `backend/`:

```bash
uv run uvicorn medgraph.api.app:app --port 8000
```

Or in a container, from the repository root (binds to `127.0.0.1:8000` and
reaches Ollama on the host):

```bash
docker compose up --build
```

Terminal 3, the web app, from `web/`:

```bash
npm run dev
```

Open <http://localhost:3000>. The footer shows "API connected" when
`GET /ready` reports `ready`, and "Data mismatch", "Data source unavailable"
or "Data unverified" otherwise; hover it for the reason. The API only accepts browser requests from
`http://localhost:3000`, so use that port.

## 7. Running in static mode

Static mode needs no backend. From `web/`:

```bash
NEXT_PUBLIC_DATA_MODE=static npm run build && npm start
```

The footer shows "Static snapshot". The agent page shows ten recorded runs.
The mode is compiled in: run a plain `npm run build` or `npm run dev`
afterwards to return to live mode.

## 8. Data workflow

The data is generated, never hand-edited. Its content comes from the
authored catalog in `backend/src/medgraph/scenarios.py`. The generation
mechanics are in `synthetic_data.py`. The answer key in
`data/ground_truth/v1/` is written by hand and must not be generated.

**One-time Snowflake setup.** Run these in order as `ACCOUNTADMIN`, for
example in a Snowsight worksheet. Each is idempotent.

1. `snowflake/setup/001_account_setup.sql`: resource monitor (10 credits),
   X-Small warehouse with 60 second auto-suspend, database, `CORE` schema.
2. `snowflake/setup/002_core_schema.sql`: the `ONTOLOGY` schema and all
   tables. The loader also runs this.
3. `snowflake/setup/003_api_reader_role.sql`: the read-only `MEDGRAPH_READER`
   role, granted to the user running the script.

**Check the connection**, from `backend/`:

```bash
uv run python -m medgraph.snowflake_client
```

**Load or reload the data.** This runs the 002 DDL, then truncates and
inserts every table:

```bash
uv run python -m medgraph.load_snowflake
```

**Validate, fingerprint and dry-run**, from `backend/`:

```bash
uv run python -m medgraph.validation --seed 42
```

```bash
uv run python -m medgraph.manifest
```

```bash
uv run python -m medgraph.load_snowflake --dry-run
```

```bash
uv run python -m medgraph.reconcile --source snowflake
```

The last one is read-only (SELECT through `MEDGRAPH_READER`). It prints each
table's missing, unexpected and changed rows and exits 0 ready, 1 mismatch,
2 unavailable or 3 unverified. `--source offline` checks the SQLite copy;
`--json` prints the full report. `medgraph.manifest --compare-snowflake` runs
the same check.

**The expected manifest.** `data/manifests/medgraph-v1-seed42.json` is the
identity the API checks against. It is generated, committed and reviewed:
`uv run python -m medgraph.manifest --write` rewrites it and
`--check` fails if it is out of date. Rewrite it only on purpose, after a
deliberate change to the generator, schema, ontology or reasoner.

**After changing the generator or the catalog:**

1. Run `uv run pytest` (counts, SHACL, the validator and its invalid
   fixtures, stability and determinism are tested). Update the pinned
   fingerprint in `test_manifest.py` deliberately, and rewrite the expected
   manifest (`uv run python -m medgraph.manifest --write`).
2. Reload Snowflake (see
   [SNOWFLAKE_RELOAD_PLAN.md](engineering/SNOWFLAKE_RELOAD_PLAN.md) for the
   checks around it).
3. Regenerate the snapshot (section 13), because `test_snapshot.py` compares
   it with the generator output.
4. Update any counts quoted in the docs. `uv run pytest` prints the current
   asserted and inferred totals at the end of every run.
5. The question corpus is bound to the dataset identity. A new dataset
   version needs a new corpus version (`data/questions/v2/`); see below.

**Question corpus** (Mission 03), from `backend/`:

```bash
uv run python -m medgraph.corpus check
```

`check` runs the 24 QC rules and rebuilds the corpus in memory to confirm the
files reproduce byte for byte. `build` rewrites `data/questions/v1/` and
`report` prints the measurements behind
[CORPUS_QUALITY_REPORT.md](evaluation/CORPUS_QUALITY_REPORT.md). Do not run
`build` on v1 after a result on it has been reported; follow
[EVALUATION_PROTOCOL.md](evaluation/EVALUATION_PROTOCOL.md) section 5.

**Claim verification** (Mission 04), from `backend/`. The benchmark and the
dev evaluation need no model:

```bash
MEDGRAPH_SOURCE=offline uv run python -m medgraph.evaluation.verification_benchmark
```

```bash
MEDGRAPH_SOURCE=offline uv run python -m medgraph.evaluation.dev_eval
```

The Mission 05A reliability evaluation (entity resolution, understanding,
retrieval, routed answers on all dev questions) needs no model:

```bash
MEDGRAPH_SOURCE=offline uv run python -m medgraph.evaluation.reliability --write
```

The live runs need Ollama with `qwen2.5:7b`; they read dev questions and the
Mission 05A regression suite only. `--suite regression` picks the suite,
`--tag NAME` names a repeat run, `--no-route` sends every question to the
model-assisted path:

```bash
MEDGRAPH_SOURCE=offline uv run python -m medgraph.evaluation.live_run --suite dev --write --tag run1
```

Each report records the commit it started from, whether the source tree had
uncommitted changes, the model, the step limit, the deadline and the dataset
fingerprint. Do not edit `backend/src` while a run is going. The before and
after table is built from the saved runs:

```bash
uv run python -m medgraph.evaluation.reliability --compare --write
```

Add `--write` to the benchmark and dev runs to update
`docs/evaluation/verification/`; Mission 05A outputs go to
`docs/evaluation/reliability/`. The
human review tool is described in
[HUMAN_REVIEW_WORKFLOW.md](evaluation/verification/HUMAN_REVIEW_WORKFLOW.md).

## 9. Ontology workflow

`ontology/medgraph.ttl` is the ontology and `ontology/shapes.ttl` the SHACL
shapes. Things that depend on them:

- `graph/build_graph.py` maps table columns to classes and properties.
- The reasoner reads `owl:TransitiveProperty`, `owl:inverseOf` and
  `rdfs:subClassOf` from the ontology at run time.
- `agent/tools.py` lists the predicates `get_relationship` accepts. A test
  fails if that list and the ontology's object properties differ.
- `web/lib/rdf.ts` has the plain-English phrase for each predicate.

After an ontology change, run `uv run pytest`, regenerate the snapshot, and
update the predicate phrases in the web app if a property was added or
renamed.

## 10. Graph and reasoning workflow

The graph is built in memory; there is nothing to load. To inspect it:

```bash
uv run python -c "from medgraph.api.app import entity_reasoning as r; import json; print(json.dumps(r('Part', 'PART-0004'), indent=2))"
```

Or call `GET /reason/Part/PART-0004` on the running API.

When changing the reasoner:

- Keep the inputs read-only: rules read the asserted graph and the ontology
  only.
- Every inferred triple needs exactly one proof, and `from` must list asserted
  triples only. `tests/test_reasoner.py` checks both.
- Keep iteration sorted, so output and proofs stay deterministic.
- Regenerate the snapshot afterwards, because the reasoning JSON will change.

## 11. Agent workflow

Pull the model once and start Ollama with a larger context window. Ollama's
OpenAI-compatible endpoint ignores per-request context options, so it must
be set on the server:

```bash
ollama pull qwen2.5:7b
```

```bash
OLLAMA_CONTEXT_LENGTH=8192 ollama serve
```

Ask a question from the command line, from `backend/`:

```bash
uv run python -m medgraph.agent.agent "What does PART-0004 depend on?"
```

It prints the answer, whether it is grounded, and each tool call. A question
a fixed route reads (Mission 05A, ADR 0008) is answered without a model
call; the response's `route.kind` says which path answered.

To use another OpenAI-compatible model, set `LLM_BASE_URL`, `LLM_MODEL` and
`LLM_API_KEY`, then run the live agent tests against it before relying on it:

```bash
MEDGRAPH_LLM_IT=1 uv run pytest -q tests/test_agent.py tests/test_agent_api.py
```

To add a route: a pattern in `understanding/spec.py`, a route in
`agent/router.py` that cites the evidence its claims need, and tests in
`tests/test_router.py` that a routed question makes no model call. A
question the patterns do not read must fall back to the model path, never
get a nearby answer. New synonyms go in `understanding/resolve.py` with a
reason.

### Retrieval experiments (Mission 05, ADR 0009)

`search_knowledge` ranks with BM25 plus graph signals and needs no model.
Dense retrieval exists for evaluation only. Its index is a committed file
under `data/indexes/dense/`, bound to the dataset fingerprint, the passages
and the embedding model's digest. To use it, start Ollama on loopback with
`nomic-embed-text:v1.5` installed, then from `backend/`:

```bash
MEDGRAPH_SOURCE=offline uv run --offline python -m medgraph.retrieval.dense check
```

```bash
MEDGRAPH_SOURCE=offline uv run --offline python -m medgraph.retrieval.dense build
```

`check` refuses an index whose dataset, passages, dimensions, model or digest
differ; `build` rewrites it (the rebuild is byte-identical for the same
inputs). The comparison runs with:

```bash
MEDGRAPH_SOURCE=offline uv run --offline python -m medgraph.evaluation.retrieval_experiment
```

It writes a new folder under `docs/evaluation/retrieval/runs/` each time and
never reuses one; `--no-dense` skips Ollama. Tests use a fake embedder and
never need Ollama. Results are in
[docs/evaluation/retrieval/REPORT.md](evaluation/retrieval/REPORT.md).

When changing tools, keep them read-only and typed: each tool has a pydantic
argument model with `extra="forbid"`, and list results stay capped
(`MAX_ITEMS = 40`). Do not weaken the claim verifier to make an answer pass;
a new tool result kind needs a ledger handler (`verification/ledger.py`).

## 12. Backend and API

The routes are documented in [engineering/API.md](engineering/API.md). Notes
for changing them:

- Request-time SQL belongs in `api/repository.py`, with bound parameters only.
  Table and column names come from the fixed class mapping.
- The API must keep working with the `MEDGRAPH_READER` role. Writes belong in
  the loader, never in the API.
- If you change a response shape, update `web/lib/api.ts`, regenerate the
  snapshot, and update the API reference.

## 13. Frontend

Pages live in `web/app/`:

| Route | File | Content |
| --- | --- | --- |
| `/` | `app/page.tsx` | Landing page with the PART-0004 reasoning demo |
| `/explore` | `app/explore/page.tsx` | Classes and counts |
| `/entities/[class]` | `app/entities/[class]/` | Entities of one class |
| `/entity/[class]/[id]` | `app/entity/[class]/[id]/` | Record, relationship graph, reasoning with proofs |
| `/search` | `app/search/` | Search results |
| `/agent` | `app/agent/` | Agent question, answer and trace |
| `/about` | `app/about/page.tsx` | How it works |

All data access goes through `web/lib/api.ts`. In static mode it loads
`web/lib/snapshot.ts`, which reads `web/public/snapshot/`. Design tokens
(colours, radii) are in `web/app/globals.css`; teal is reserved for inferred
facts.

**Regenerate the snapshot** after any change to the generator, ontology,
reasoner or API responses, from `backend/`:

```bash
uv run python -m medgraph.snapshot
```

It needs no credentials. To re-record the three agent examples (needs the
live API and Ollama):

```bash
uv run python -m medgraph.snapshot --agent-examples
```

**Screenshots** in `docs/screenshots/` are produced by a script; see
[engineering/SCREENSHOTS.md](engineering/SCREENSHOTS.md).

## 14. Testing

| Command | Where | Covers |
| --- | --- | --- |
| `uv run pytest` | `backend/` | Generator, SHACL validation, ontology, graph, reasoner, API (Snowflake mocked), agent (scripted model), loader, snapshot freshness |
| `npm run lint` | `web/` | ESLint |
| `npm run build` | `web/` | TypeScript and the production build |

The offline backend suite needs no credentials or network: 298 tests pass and
23 live tests are skipped by default. `tests/test_reconcile.py` injects faults
(changed values, equal counts with other contents, missing and unexpected
rows, mixed versions, a stale ontology or graph, an unreadable source) into
the offline copy and checks the verdict and the HTTP behaviour. Live tests run with
`MEDGRAPH_SNOWFLAKE_IT=1` (needs section 8) and `MEDGRAPH_LLM_IT=1` (needs
section 11). Live agent tests depend on the model's behaviour, so when one
fails, read the trace it prints before changing code.

CI (`.github/workflows/ci.yml`) runs the offline backend suite, `npm run
lint` and `npm run build` on every push to `main` and on pull requests.

Run all three locally before committing. Do not delete or weaken a test to
make it pass.

## 15. Troubleshooting

| Symptom | Likely cause | Fix |
| --- | --- | --- |
| Footer says the API is not connected | API not running, or the page is not on port 3000 | Start the API; use `http://localhost:3000` |
| Browser console shows a CORS error | Web app on another port or host | Use `http://localhost:3000`, which is the only allowed origin |
| Footer says "Data mismatch" and pages show a 503 | The source holds other data than the expected manifest (for example Snowflake still holds v0) | `uv run python -m medgraph.reconcile` names the tables; reload as in SNOWFLAKE_RELOAD_PLAN.md, or run with `MEDGRAPH_SOURCE=offline` |
| Footer says "Data source unavailable" | Snowflake not configured or unreachable at startup | Check `backend/.env`, then `uv run python -m medgraph.snowflake_client`; the API retries every 30 seconds |
| `POST /agent` returns 503 | Ollama not running, or the model is not pulled | `ollama pull qwen2.5:7b`, then `OLLAMA_CONTEXT_LENGTH=8192 ollama serve` |
| `POST /agent` returns 504 | The model took longer than 60 seconds | Retry; close other heavy processes; check the context length |
| Agent answers "I don't know." | No proposed claim was verified, the model gave no plan, or a tool found nothing | Read the withheld claims and the trace on the agent page; this is the intended behaviour |
| `test_snapshot.py` fails | Snapshot is stale | `uv run python -m medgraph.snapshot`, review the diff, commit it |
| Static build calls `localhost:8000` | Built in live mode | Rebuild with `NEXT_PUBLIC_DATA_MODE=static` |
| Commit is rejected by the hook | The message contains an AI attribution line | Remove the line and commit again |

## 16. Deployment

Only the static web demo is deployed. Steps are in
[engineering/DEPLOY_VERCEL.md](engineering/DEPLOY_VERCEL.md): import the
repository in Vercel with Root Directory `web`; nothing else needs setting.
The live backend is not deployed anywhere. [The hosted backend plan](engineering/HOSTED_BACKEND_PLAN.md)
lists what a hosted backend would need first (service identity, auth, rate
limits, a hosted model).

## 17. Contribution standards

The full rules are in [CLAUDE.md](../CLAUDE.md). In short:

- **Synthetic data only.** No real organization's data, schema, table names,
  product names, prompts or architecture.
- **One testable change per commit**, in
  [Conventional Commits](https://www.conventionalcommits.org/) style, for
  example `feat(reasoner): ...`, `fix(api): ...`, `docs: ...`.
- **Keep the gates green**: `uv run pytest`, `npm run lint`, `npm run build`.
- **Check the staged diff** (`git diff --cached`) for secrets, `.env` files,
  unrelated files and attribution text before every commit.
- **Use your own Git identity**, and no AI attribution in commits or files.
  The commit-msg hook enforces part of this.
- **Docs move with code.** If a change alters a count, route, command or
  behaviour described in `docs/` or the README, update it in the same commit.
  Regenerate diagrams with `python3 docs/architecture/diagrams/source/diagrams.py`.
- **No em dashes and no marketing language** in docs.
- **Agent tool argument models carry no docstrings.** pydantic copies a class
  docstring into the JSON schema the model sees, so a docstring there changes
  agent behaviour. Explain these models with comments instead
  (`agent/tools.py`).
- **Push only `main`.** Never push tags or use `--all` or `--mirror`; a push to
  `main` redeploys the static demo.

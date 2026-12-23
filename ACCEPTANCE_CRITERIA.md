# Acceptance criteria

How a mission, and later a release, is accepted. Mission-specific acceptance
tests live in each mission specification under
[docs/missions/](docs/missions/); this file holds the criteria every mission
shares.

## 1. Every mission

A mission is done only when all of these hold.

**Scope**

- A written specification existed and was reviewed before implementation
  started (Mission 00 is the exception: it only investigates and documents).
- Findings it set out to address have evidence of the fix, linked from
  [ENGINEERING_STATE.md](ENGINEERING_STATE.md).
- Anything not done is listed as such, with the reason.

**Correctness**

- `uv run pytest` passes in `backend/`. The number of passing tests does not
  go down, and no test is deleted or weakened to make it pass.
- `npm run lint` and `npm run build` pass in `web/`.
- Live suites (`MEDGRAPH_SNOWFLAKE_IT=1`, `MEDGRAPH_LLM_IT=1`) are run when the
  mission touches Snowflake or the agent. If a live suite cannot run, the
  mission record says so and the capability stays at its previous status in
  [PROJECT_STATE.md](PROJECT_STATE.md).
- New behaviour has tests that fail without the change.

**Data**

- All data is synthetic and independently designed. No real organization's
  data, schema, table or product names, prompts or architecture.
- Generated output is deterministic for a seed, and the static snapshot is
  regenerated and committed when its inputs change (`test_snapshot.py`).

**Evaluation (from Mission 03)**

- `uv run python -m medgraph.corpus check` passes: 0 violations and a
  byte-identical rebuild. A mission that changes the dataset or the corpus
  inputs bumps the corpus version instead of editing v1 after results exist.
- Every reported result names the benchmark fingerprint and the commit, and
  reports heldout and challenge separately. Nothing is tuned on heldout or
  challenge (docs/evaluation/EVALUATION_PROTOCOL.md).
- Until F-16 is closed, results are described as measured against
  rule-derived keys that no human has reviewed.

**Agent answers (from Mission 04)**

- The agent's answer text is rendered from claims the deterministic verifier
  marked `supported`; no model prose is shown as verified. Changing a claim
  type or a rule keeps `verification_benchmark` at an exact status match and
  `tests/test_verification*.py` passing.
- The Mission 00 regression cases stay rejected (except the correct control),
  and the `grounded` field keeps its ID-only meaning.
- A new tool result kind is registered in the evidence ledger, and tool
  errors never become evidence.
- Live-model results are labelled (offline+live model, snowflake+live model,
  mocked model, deterministic) and report every outcome, including failures.

**Agent routing and understanding (from Mission 05A)**

- A user's reference is never replaced by a nearby entity: an unknown name
  gives `not_found`, an ambiguous one `clarification_needed`. No fuzzy
  matching in entity resolution.
- Routed answers use only the verified rows through the evidence ledger and
  pass the same verifier as model answers.
- The 8 live LLM tests stay unchanged and pass; results report routed and
  model-assisted outcomes separately, including a model-only run when the
  model path changes.
- Citation repair stays off by default unless a measured comparison shows it
  improves answers.
- Relevance results say they are structural.

**Retrieval and composed queries (from Mission 05)**

- Every retriever implements the common contract and reports, for each
  result, why it is there (score, fusion, or graph path), and lists what it
  excluded.
- Retrieval methods are compared on the same questions with a configuration
  written before the run, into a new run folder that is never overwritten;
  earlier runs are kept even when superseded.
- No annotation is read at query time. Results tuned on dev say so, and a
  dev result is not reported as a general improvement.
- Graph signals used for ranking never create asserted or inferred facts and
  are never evidence for a claim.
- An embedding index is bound to the dataset, passages, model and digest,
  and refuses a mismatch. Offline tests and the static build need no
  embedding server.
- A composed query is a typed, validated plan over resolved entities with a
  bound on intermediate entities. A comparison of values the ontology does
  not order returns both values and states that no order is defined.
- Answer metrics report deterministic and model-assisted outcomes
  separately, with the number of model calls.

**Documentation**

- `PROJECT_STATE.md` shows the new status of every capability touched, with
  the date and the command that verified it.
- Numbers quoted in docs (entity counts, triple counts, test counts) match the
  current output.
- No em dashes and no marketing language in new user-facing text. No claim of
  compliance or production readiness.

**Repository hygiene**

- Conventional Commits, one testable change per commit, no AI attribution.
- The staged diff is checked for secrets, `.env` files and unrelated files.
- Nothing is pushed or deployed without explicit approval for that step.

## 2. Release of the static demo

- The static build makes no network call to an API (checked in the browser
  network panel or an automated browser test).
- The footer reads "Static snapshot"; the agent page labels every run as
  recorded.
- Every route returns 200 on the deployed URL.
- Screenshots in the README match the deployed UI.

## 3. Release of a hosted live agent (not yet planned for a date)

Before any live agent is reachable from the internet, every requirement in
[docs/security/HOSTED_LIVE_AGENT.md](docs/security/HOSTED_LIVE_AGENT.md) is
implemented and tested, including:

- authentication on every route that reaches Snowflake or a model;
- per-client rate limits and a global spend cap;
- one deadline enforced inside the agent loop, with a bounded number of
  concurrent runs;
- claim-level verification of answers (implemented in Mission 04) with a
  measured unsupported-claim rate on the held-out set, not only dev;
- structured logs with request IDs and no secrets;
- a service identity for Snowflake with key-pair authentication;
- written approval for any paid service it uses.

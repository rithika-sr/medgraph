# Mission 05A: Agent reliability recovery, question understanding, deterministic routing and knowledge retrieval

Record of what was built and verified. Mission 05A is a prerequisite of the
roadmap's Mission 05 (retrieval); it was added after Mission 04 left the live
agent below its Mission 02 baseline (F-19).

- Root causes, written before any change: [ROOT_CAUSES.md](../evaluation/reliability/ROOT_CAUSES.md)
- Decision: [ADR 0008](../adr/0008-deterministic-first-routing.md)
- Results: [REPORT.md](../evaluation/reliability/REPORT.md)
- Contract: [API.md](../engineering/API.md) (`agent-response/3`)
- Diagram: [10-routing.svg](../architecture/diagrams/10-routing.svg)

**Outcome: implemented; performance recovered on the measured suites by
deterministic routing; recovery of the model-assisted path is incomplete.**
The 26 dev questions and the 8 live tests are now answered without the
model. The model-assisted path alone scores 14 of 26 and fails 3 of the 20
regression questions (section 6).

## 1. Verified before-state (2026-12-23, commit `edb9aec`)

- `uv run pytest -q`: 443 passed, 23 skipped. 24 commits ahead of
  `origin/main` (`d7634b9`), nothing pushed.
- Mission 04 live results, from its saved runs: 9 of 26 expected behaviours
  (a second run 7 of 26), 2 of 16 answer-key claims delivered, 4 incorrect
  abstentions, 88 model steps. Live LLM tests 5 of 8 (F-19; Mission 02 had
  8 of 8).
- The earliest failing stage for every failure is in ROOT_CAUSES.md. The
  main causes: `search_entities` matched labels only and could not reach
  article bodies; nothing resolved names or detected ambiguity, so the
  model's guessed ID replaced the user's reference; the model chose
  relationship directions (the `hasPart` direction defect); nothing compared
  the answer with the question (F-17). The verifier's rejections were
  correct.

## 2. What was built

| Part | Where |
|---|---|
| QuestionSpec: intent, references, constraints, read without a model | `understanding/spec.py` |
| Entity resolution against the verified rows: exact IDs, exact names, head-of-phrase match, ambiguity, unknown names; no fuzzy matching | `understanding/resolve.py` |
| Deterministic router for clear intents (parts, systems, documents, versions, incidents, classification, unknown names, clarification) | `agent/router.py` |
| BM25 section index over canonical article and procedure sections; `search_knowledge` tool returning passages with version state | `understanding/retrieval.py`, `understanding/knowledge.py`, `agent/tools.py` |
| Three claim types: `name_not_found`, `non_membership`, `no_section` | `verification/contracts.py`, `verification/verifier.py` |
| Structural relevance (core, supporting, off_question) and completeness against the QuestionSpec | `understanding/relevance.py` |
| Opt-in citation repair policy; strict stays the default | `verification/verifier.py`, `agent/agent.py` |
| ToolRunner with memo, request budget (6 steps, 55 s deadline, no model call with under 3 s left) | `agent/runner.py`, `agent/agent.py` |
| `agent-response/3`: route, question, relevance, completeness, execution | `api/app.py` |
| Dev reliability evaluation, live runs with config and fingerprint, model-only runs, before/after, citation replay | `evaluation/reliability.py`, `evaluation/live_run.py` |
| Review batch export and completeness status | `evaluation/review.py` |
| Ask page: route line, coverage notes, passages, contract check | `web/app/agent/page.tsx`, `web/components/trace-view.tsx`, `web/lib/api.ts` |
| Re-recorded demos (6 routed, 1 model-assisted) and agent screenshots | `snapshot.py`, `web/public/snapshot/`, `docs/screenshots/` |

No new dependency (BM25 is implemented in the repository). No change to the
dataset, the ontology, the corpus, the frozen benchmark, Snowflake or the
reasoner.

## 3. Alternatives

From ADR 0008: prompt changes only (rejected: Mission 04's prompt change
made the suite worse); a deterministic router before the agent (chosen); a
model-written constrained query executed by code (not now; the QuestionSpec
is the contract it would fill); a handler per intent only (partly: routes
are handlers, with the model as fallback); dense retrieval or a reranker
(deferred to Mission 05 with measurements).

## 4. Behaviour changes

- Clear questions are answered by a route from the verified rows; the model
  is not called. Other questions go to the model loop with the resolved
  references and `search_knowledge`.
- A name that resolves to nothing gives `not_found` with a `name_not_found`
  claim. A nearby name is never substituted (CX-80 never becomes CX-64).
- An ambiguous name gives `clarification_needed` with the candidates.
- `hasPart` questions are answered from the graph in the asked direction.
- Supported claims that are off the question are withheld from the answer
  and reported; a partial answer says what is missing.
- The page states whether an answer is a direct query or model-assisted and
  rejects any response that is not `agent-response/3`.

## 5. Changed test expectations

| Test | Change | Why |
|---|---|---|
| Scripted-model agent tests (`test_agent.py`, `test_agent_verification.py`) | Call `answer(..., route=False)` | They test the model loop; with routing on, the router would answer first. Assertions unchanged |
| Tool list tests | Expect six tools (adds `search_knowledge`) | New tool |
| `test_agent.py` request-shape test | The model request may carry `timeout`, at most `DEADLINE_S` | The SDK's per-request limit enforces the deadline; still no vendor-only fields |
| `test_agent_api.py` | The shape test expects 15 public fields (adds route, question, relevance, completeness, execution) | Contract `agent-response/3` |
| `test_benchmark_integrity.py` | The runtime module list includes `understanding` | New package; it must not import evaluation answers either |
| `test_snapshot.py` | Recorded routed steps are marked cached | Memo in ToolRunner |

The 8 live LLM tests are unchanged. No test was deleted or weakened.

## 6. Results

All on dev only, against rule-derived keys that no human has reviewed (F-16).
Details in REPORT.md.

| Metric | Mission 04 | Mission 05A, routing on (4 runs) | Routing off (2 runs) |
|---|---|---|---|
| Live LLM tests (8) | 5/8 | 8/8 every run | not run |
| Expected behaviour, 26 dev | 9/26 | 26/26 | 14/26 |
| Answer-key claims delivered | 2/16 | 8/16 | 3/16 |
| Unsupported claims shown | 0 | 0 | 0 |
| Incorrect abstentions | 4 | 0 | 1 |
| Model calls | 88 steps | 0 | 62 |
| Timeouts or errors | 0 | 0 | 0 |
| Median / max s, Snowflake | 8.95 / 21.6 | 1.4 to 1.5 / 5.9 to 8.3 | not run |

- Regression suite (20 questions written for this mission, also used for
  tuning): 17/20 in all four runs. RG-17, RG-18 and RG-20 fail; all three
  take the model path.
- Components on 506 dev questions: missing entities flagged 34 of 44 (first
  pass 16), resolved to another entity 1 of 44 (first pass 22); 228 routed,
  226 match.
- Retrieval, 150 questions: recall@1 0.747, recall@5 0.893, MRR 0.815.
- Citation repair rescued 6 distinct claims, 5 of them off the question;
  strict stays the default.
- Offline and Snowflake gave the same outcomes in every paired run.

## 7. Verification (2026-12-23)

| Check | Result |
|---|---|
| `uv run --offline pytest -q` | 542 passed, 23 skipped |
| `verification_benchmark` | 61 of 61 claim statuses |
| `dev_eval` | 502 items, 0 false accepts |
| `corpus check`, `validation --seed 42`, `manifest --check` | 0 violations, 0 violations, up to date |
| Live LLM tests, offline and Snowflake (read-only) | 8/8, two runs each |
| `npm run lint && npm run build` | Pass (live and static modes) |
| Static build in a browser | 7 recorded runs render with route, claims and coverage; no calls to port 8000 |

Dataset v1 fingerprint and the bench-v1 fingerprint are unchanged
(manifest check and corpus tests).

## 8. Correctness gates and recovery targets

| Gate | Status |
|---|---|
| Deterministic verifier regressions protected | Met: benchmark exact, dev 0 false accepts |
| Unsupported claims not shown as verified | Met: 0 in every run |
| Relationship-direction defect addressed | Met for routed `hasPart` questions; the model path can still mis-pick (RG-17) |
| Fabricated IDs cannot replace user references | Met: resolver binds references before any model call; tests |
| Deterministic responses use trusted evidence | Met: routes read the verified rows through the ledger |
| Citation repair cannot launder unsupported claims | Met: repair only re-points to existing evidence that verifies; off by default |
| Relevance represented and checked | Met, structurally; it cannot judge meaning (CLAIM_VERIFICATION.md) |
| Retrieval returns canonical content | Met: passages are canonical sections with version state |
| Dataset v1 and bench-v1 identity unchanged | Met |
| Read-only execution | Met |
| Offline and Snowflake modes | Met |
| Static deployment builds | Met locally; not redeployed |

| Target | Status |
|---|---|
| Live tests toward 8/8 | 8/8, by routing |
| Behaviour above 9/26 | 26/26 routed; 14/26 model only |
| Claims above 2/16 | 8/16 |
| Fewer incorrect abstentions | 4 to 0 |
| Fewer wrong-entity or wrong-direction answers | Missing entities resolved elsewhere 22 to 1 of 44; wrong resolved entity 9 to 8 of 396 |
| Fewer model calls | 88 to 0 on dev |
| Fewer repeated Snowflake reads | Memo per request; verification reads memory |
| Fewer timeouts | 0 before and after; the max time fell |

## 9. Limitations

- The gains come from the router. The model path keeps its weaknesses.
- Some resolver rules and three synonyms were tuned on dev failures, and the
  regression suite was used for tuning; dev numbers overstate generalisation.
- Relevance is structural: it checks which entities and relations a claim is
  about, not whether it answers the question in meaning.
- BM25 is lexical.
- No human review of labels (F-16). Held-out and challenge were not read.
- The worker thread is not cancelled on an API timeout (F-08).
- The hosted demo is not redeployed; the user's running API on port 8000
  still runs pre-Mission-04 code until restarted.

## 10. Risks carried forward

- Router coverage looks better on the questions it was tuned on than it
  will on new wording.
- A future route that reads the wrong relation would be verified as true
  but off the question; relevance and tests are the guard.
- Comparison and two-hop questions depend on the 7B model.

## 11. Commits

`433231a`, `8de4c19`, `8419073`, `11e01f7`, `c5be386`, `a8fe7ea`,
`4efa410`, `fefaaaa`, `468896c`, `59b4a26`, `f5027c0`, `b6443f8`,
`94162fc`, `c88f264`, `f565e1b`, `89d7c2e`, `a4812bc`, `a99237c`,
`968f401`, and the commit adding this record. All local on `main`; nothing
pushed or deployed.

## 12. Recommended next mission

Mission 05 (retrieval) as planned, narrowed by these results: measure dense
or hybrid retrieval against the BM25 baseline here; add verified comparison
and two-hop routes (RG-17, RG-18, RG-20) instead of relying on the model;
and complete the first human review batch so results stop depending on
unreviewed keys.

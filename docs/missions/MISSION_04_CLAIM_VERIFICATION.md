# Mission 04: Claim-level verification, evidence integrity and reliable agent responses

Record of what was built and verified. Design:
[CLAIM_VERIFICATION.md](../architecture/CLAIM_VERIFICATION.md). Decision:
[ADR 0007](../adr/0007-claim-level-verification.md). Threat model:
[AGENT_THREAT_MODEL.md](../security/AGENT_THREAT_MODEL.md). Results:
[VERIFICATION_REPORT.md](../evaluation/verification/VERIFICATION_REPORT.md).

## 1. Verified before-state (2026-12-23, commit `06c5f8e`)

- `uv run pytest -q`: 340 passed, 23 skipped. Git clean; 17 commits ahead of
  `origin/main` (`d7634b9`), nothing pushed.
- The Mission 00 grounding defect (F-03) reproduced: the legacy ID check
  accepts six unsupported answers and the correct one, and rejects only the
  answer with an ID no tool returned
  ([MISSION00_REGRESSION.md](../evaluation/verification/MISSION00_REGRESSION.md)).
- Ollama was installed with `qwen2.5:7b` already pulled; it was started bound
  to `127.0.0.1` for this mission. No model was downloaded.

## 2. What was built

| Part | Where |
|---|---|
| Contracts: Claim, Evidence, ClaimResult, Citation, VerificationSummary, AgentResponse; 9 implemented and 5 known unsupported claim types; 8 statuses | `verification/contracts.py` |
| Trusted view of dataset v1 (asserted and inferred facts, proofs, ontology, records), built from the verified readiness state | `verification/trusted.py` |
| Request-scoped evidence ledger with IDs bound to the dataset fingerprint | `verification/ledger.py` |
| Deterministic verifier, one rule per claim type, proof re-derivation, citation check | `verification/verifier.py` |
| Answer-plan parser | `verification/plan.py` |
| Response policies and template rendering | `verification/render.py` |
| Agent integration: evidence IDs in tool messages, JSON plan, one repair within 6 steps | `agent/agent.py` |
| `POST /agent` returns `AgentResponse` (`agent-response/2`) | `api/app.py` |
| Benchmark, dev evaluation, live run, review tool | `evaluation/` |
| Recorded runs use the new contract; a test re-verifies them | `snapshot.py`, `tests/test_snapshot.py` |
| Agent page: response status, verified claims with evidence, withheld claims with reasons; no badge | `web/app/agent/page.tsx`, `web/lib/api.ts`, `web/lib/snapshot.ts` |

No new dependency. No change to the dataset, the ontology, the corpus,
Snowflake, the reasoner or the static deployment.

## 3. Alternatives

From the roadmap, evaluated in ADR 0007:

- **A. Structured claims, deterministic verifier.** Chosen.
- **B. An NLI model per sentence.** Rejected: a new model, not
  deterministic, hard to explain.
- **C. A second LLM as judge.** Rejected: the same failure modes as the model
  being checked, and the cost of a second call.

The document path is bounded: exact quotation only, paraphrase withheld.

## 4. Behaviour changes

- The answer is rendered from supported claims, never from model prose.
- `response_status` is one of answered, partially_answered, not_found,
  insufficient_evidence, clarification_needed, out_of_scope,
  verification_failed.
- `grounded` keeps its Mission 00 meaning (every ID in the answer came from a
  tool). The agent page no longer shows it (decision R-6).
- A final message that is not a JSON plan gets one repair request inside the
  six steps; no budget is added. A plan whose claims are rejected is not
  repaired.
- Model drafts are kept internal; the API strips them.

## 5. Changed test expectations

| Test | Change | Why |
|---|---|---|
| `test_agent.py::test_agent_recovers_after_one_bad_tool_call` | The scripted model now ends with a JSON plan; the test asserts the rendered answer, status, claim statuses, `grounded` and the same trace pattern | Prose is no longer accepted as an answer. Assertions are the same or stronger |
| `test_agent_api.py` | Fakes return the full response shape; the shape test expects the ten public fields and asserts drafts and run counters do not leak | Contract change |
| `test_snapshot.py` | Two tests added: recorded runs use `agent-response/2`; recorded claims re-verify to the same statuses and text today | New contract; the existing replay and grounded assertions are kept |

No test was deleted or weakened.

## 6. Results

Summary; full tables in
[VERIFICATION_REPORT.md](../evaluation/verification/VERIFICATION_REPORT.md).

| Measure | Result | Label |
|---|---|---|
| Benchmark claim status match | 52 of 52 | deterministic |
| Benchmark answers: FAR new / legacy | 0.0 / 0.91 (n=46) | deterministic |
| Mission 00 unsupported answers accepted | 0 of 7 (was 6 of 7) | deterministic |
| Dev verifier, n=502 | TP 224, FP 0, TN 278, FN 0 | deterministic, oracle retrieval |
| Dev legacy ID check FAR | 0.71 | deterministic |
| Live dev run, 26 questions, offline and Snowflake | 9 behaviour matches; 9 of 16 claims supported; 0 unsupported claims shown; 2 of 16 answer-key claims covered | offline+live model, snowflake+live model |
| Live LLM suite | 5 of 8 (Mission 02: 8 of 8), F-19 | offline+live model |

Fixes made because of evaluation results, all recorded in the report:

- Dev run 1: a harness mapping error (8 items) and an R1 proof check limited
  to two premises (1 item).
- Live run 1: literal-valued facts broke the ledger; untyped claims in a
  `not_found` plan were malformed. Live run 2 (partial): the prompt's
  out-of-scope rule declined in-domain questions; narrowed.
- Recorded FSE-001 run: a citation to another listing from the same tool call
  was accepted; the citation check now requires the listing to hold the fact.

## 7. Verification (2026-12-23)

| Check | Result | Label |
| --- | --- | --- |
| `cd backend && uv run pytest -q` | 443 passed, 23 skipped, 1 warning (F-13) | deterministic and mocked model |
| `uv run python -m medgraph.corpus check` | 0 violations; reproduction identical | deterministic |
| `uv run python -m medgraph.validation --seed 42` | 0 violations | deterministic |
| `uv run python -m medgraph.manifest --check` | up to date (dataset v1 unchanged) | deterministic |
| `python -m medgraph.evaluation.verification_benchmark` | 52 of 52 claim statuses; answer FAR 0.0 (legacy 0.91) | deterministic |
| `python -m medgraph.evaluation.dev_eval` | 502 items: TP 224, FP 0, TN 278, FN 0 (legacy FAR 0.71) | deterministic, oracle retrieval |
| `python -m medgraph.evaluation.live_run`, offline source | 26 dev questions, 0 errors, 9 behaviour matches, 0 unsupported claims shown | offline+live model |
| `python -m medgraph.evaluation.live_run`, Snowflake source (read-only) | same outcomes for 25 of 26; same summary | snowflake+live model |
| `MEDGRAPH_LLM_IT=1 uv run pytest -k live ...` | 5 passed, 3 failed, twice (F-19) | offline+live model |
| `cd web && npm run lint && npm run build` | Pass; static-mode build also passes | deterministic |
| Static build in a browser (port 3100) | Recorded runs render with status, verified claims and withheld claims; no console warnings | recorded demonstration |
| Live web page against the running API on port 8000 | The API process predates Mission 04; the page rejects its old response with a clear contract error | live (contract check) |

## 8. Acceptance criteria (brief section 36)

| Criterion | Status | Evidence |
|---|---|---|
| Original grounding defect reproduced | Met | MISSION00_REGRESSION.md |
| Old and new approaches documented | Met | ADR 0007, CLAIM_VERIFICATION.md, ADR 0002 status |
| Claim types have explicit semantics | Met | `contracts.py`, CLAIM_VERIFICATION.md rules table |
| Evidence references resolve through trusted interfaces | Met | ledger IDs only; `test_fabricated_evidence_reference_is_invalid` |
| Claims verified against compatible dataset identities | Met | `test_claim_bound_to_another_dataset_is_stale`, `test_evidence_from_another_dataset_is_stale` |
| Incorrect attributes rejected | Met | S-03; attribute tests |
| Incorrect relationship direction rejected | Met | M00-1; direction tests |
| Fabricated relationships rejected | Met | M00-2, M00-8, S-15 |
| Unsupported inference interpretations rejected | Met | S-01, S-21; basis and causal tests |
| Invalid proofs and citations rejected | Met | proof tests; citation tests |
| Tool errors cannot establish support | Met | S-06; `test_tool_errors_never_become_evidence` |
| Missing information distinguished from contradiction | Met | `world` on each result; truncation and open-world tests |
| Unsupported free text cannot be presented as verified | Met | template rendering; `test_internal_drafts_are_separate_from_the_answer` |
| Partial answers and abstention handled explicitly | Met | response policies; agent verification tests |
| Verification failures do not bypass safeguards | Met | `test_verification_fails_closed_when_the_source_is_not_verified`, `test_exception_inside_a_rule_is_reported_not_supported` |
| Read-only execution intact | Met | tool registry unchanged; `test_verification_code_has_no_write_query_or_process_access` |
| Prompt-injection regression cases tested | Met | I-01 to I-06; injected tool result test |
| Mission 00 examples re-evaluated | Met | benchmark group `mission00` |
| Before and after recorded | Met | report section 2 |
| Dev-only evaluation where applicable | Met | report sections 3 to 5 |
| Held-out and challenge unchanged | Met | `corpus check` identical; `git status data/` clean |
| Runtime cannot consume answer keys | Met | `test_benchmark_integrity.py` |
| Backend tests pass | Met | section 7 |
| Frontend lint and build pass | Met | section 7 |
| Static mode functional | Met | static build checked in a browser on port 3100 |
| Recorded runs represent their verification status | Met | `test_recorded_claims_still_verify_the_same_way_today` |
| Dataset v1 unchanged | Met | `manifest --check` up to date |
| Docs describe guarantees and limitations | Met | CLAIM_VERIFICATION.md, report section 7 |

Not claimed: comprehensive verification of agent answers. Relevance,
paraphrase and the other unsupported claim types are outside the verified
scope.

## 9. Limitations

- Relevance is not checked (F-17).
- The live model rarely reaches a verified answer for symptom and how-to
  questions (F-18); most of those runs abstain.
- The live LLM suite fell from 8 of 8 to 5 of 8 (F-19): one wrong-direction
  answer made of true claims, one question where every claim was withheld,
  one timeout.
- The benchmark is author-written; dev keys are rule-derived and unreviewed
  (F-16); dev was used for tuning; held-out was not scored.
- Strict citation checking withholds true claims that the model cites
  wrongly (seen in the recorded FSE-001 run). This is a deliberate
  trade-off: a wrong citation is a false statement about the evidence.
- The README's two agent screenshots predate this mission and are labelled
  so; they were not re-captured because the capture needs the live stack.
- The hosted demo still serves the v0 snapshot.

## 10. Risks carried forward

| Risk | State after Mission 04 | Remediation |
|---|---|---|
| F-15 revision-note contradictions | Data unchanged. Mitigated in answers: revision-note quotes carry a caveat; `document_change` claims are withheld | Planned: dataset v2 (Mission 07 or a data mission) |
| F-16 unreviewed annotations | Review export and import tool implemented; no review done | Planned: independent review before Mission 05 reports results |
| F-17 relevance not checked (new) | Open | Planned: Mission 05 entity resolution |
| F-18 weak live answers for symptom questions (new) | Open | Planned: Mission 05 retrieval |
| F-19 live LLM suite 5 of 8 (new) | Open; one prompt change tried and reverted | Planned: Mission 05 |
| Synthetic template similarity | Unchanged | Planned: Mission 05 measures retrieval on it |
| Sparse evaluation categories | Unchanged; per-class counts reported (smallest: 7 items) | Planned: corpus v2 |
| No false-premise questions on the test side | Unchanged | Planned: corpus v2 |
| Source drift after API startup | Unchanged | Planned: Mission 10 |
| Non-atomic Snowflake reloads | Unchanged | Planned: Mission 10 or 11 |
| Highly privileged loader role | Unchanged | Planned: Mission 11 |
| Agent timeout and cancellation (F-08) | Unchanged. Verification adds no tool or model calls, but its record reads cost about 1.5 s per checked document on Snowflake and count against the 60 s limit | Planned: Mission 10 |
| Concurrent load | Not tested | Planned: Mission 10 |
| Python dependency scanning | Not run | Planned: Mission 10 |
| Docker | Not built | Planned: Mission 10 |
| Frontend automated tests | None; the page parses the contract at runtime and fails with a clear message on a mismatch | Planned: Mission 10 |
| Browser acceptance tests | Manual browser check only | Planned: Mission 10 |
| Accessibility checks | ESLint rules only | Planned: Mission 10 |
| API contract drift | Partly implemented: `parseAgentAnswer` rejects responses missing contract fields (seen against an older API on port 8000). Types are still hand-written | Planned: OpenAPI-to-TypeScript check, Mission 10 |
| Operational logging (F-09) | Run counters recorded internally, not logged | Planned: Mission 10 |
| Public live-agent security (F-11) | H-VER-1 implemented; other requirements open | Planned: Mission 11 |

## 11. Commits

Local on `main`, not pushed:

| Commit | Message |
| --- | --- |
| `83d7c1e` | feat(verification): claim, evidence and response contracts; ADR 0007 |
| `e01fa2b` | feat(verification): deterministic claim verifier with a request-scoped evidence ledger |
| `e7a72c5` | feat(agent): verified answer plans and template-rendered responses |
| `07c037c` | test(verification): controlled benchmark, dev evaluation harness and review workflow |
| `83b815c` | feat(web): show verified claims, withheld claims and response status |
| `09e40fd` | docs: Mission 04 claim verification design, threat model, report and state |
| (this commit) | docs: record Mission 04 commits |

Each of the first six was checked by applying its staged diff to a clean
worktree at the previous commit and running the backend suite there. The web
build of `83b815c` was checked in the main working tree, whose web files were
identical to the commit.

## 12. Recommended Mission 05 scope

Retrieval and entity resolution, measured on dev and then once on held-out:

1. Resolve the entities a question names (labels, model names) and the asked
   direction before the agent runs; use them for a relevance check on the
   verified answer (F-17, F-19). Decide whether the verifier should assign
   citations from the ledger instead of rejecting the model's wrong ones.
2. Lexical retrieval over article and procedure sections (SQLite FTS5) as a
   new read-only tool, so symptom questions reach the evidence (F-18).
3. Measure recall@k and MRR on the frozen dev set; adopt dense or hybrid
   retrieval only if it beats lexical.
4. Re-run the live dev evaluation with the same selection and compare.
5. Complete the F-16 review before reporting held-out results.

Mission 05 has not been started.

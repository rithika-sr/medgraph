# Mission 04 verification report

Results for the claim verifier and the agent built on it. Dataset v1
(fingerprint `44b905ca…5ff`), corpus qc-v1 / bench-v1 (benchmark fingerprint
`58d30afa…`), verifier `claim-verifier/1`. All runs on 2026-12-23.

Every result carries one of these labels:

| Label | Meaning |
|---|---|
| deterministic | No model. Claims written by hand or derived from the answer key; tool results are real calls against dataset v1, or isolated fixtures |
| mocked model | A scripted fake model in the test suite |
| offline+live model | `qwen2.5:7b` through local Ollama, offline v1 source |
| snowflake+live model | `qwen2.5:7b` through local Ollama, Snowflake v1 source (read-only) |

Sample sizes are small and the cases were written by the person who built the
verifier. No result here is a significance claim, and none is a held-out
result: held-out and challenge were not scored.

## 1. Controlled benchmark (deterministic)

`python -m medgraph.evaluation.verification_benchmark --write`, output
[`benchmark_results.json`](benchmark_results.json), refreshed at the MVP release (2026-12-23) to include the cases added in Missions 05A and 05. 55 cases, 61 claims, each
with a hand-specified expected status:

- 8 Mission 00 cases ([MISSION00_REGRESSION.md](MISSION00_REGRESSION.md));
- 41 supplementary cases covering every claim type and status;
- 6 prompt-injection cases on an isolated fixture view (not the canonical
  dataset).

| Measure | Result |
|---|---|
| Claim status exact match | 61 of 61 |
| Claim level, supported vs not (n=61) | TP 20, FP 0, TN 41, FN 0 |
| Answer level, new verifier (n=55) | TP 18, FP 0, TN 37, FN 0; FAR 0.0, FRR 0.0 |
| Answer level, legacy ID check (n=55) | TP 18, FP 34, TN 3, FN 0; precision 0.35, FAR 0.92, FRR 0.0 |

Status confusion matrix (expected = actual on the diagonal; no off-diagonal
cells):

| Status | Count |
|---|---|
| supported | 20 |
| contradicted | 18 |
| insufficient_evidence | 9 |
| invalid_reference | 8 |
| unsupported_claim_type | 3 |
| ambiguous | 1 |
| stale_evidence | 1 |
| verification_error | 1 |

By group (answer level):

| Group | Cases | New FP | Legacy FP | Legacy FAR |
|---|---|---|---|---|
| Mission 00 | 8 | 0 | 6 | 0.86 |
| Supplementary | 41 | 0 | 23 | 0.92 |
| Injection | 6 | 0 | 5 | 1.00 |

A 100% match on a benchmark written alongside the verifier shows the rules do
what they were written to do. It does not estimate accuracy on unseen claims.

## 2. Before and after

Benchmark, claim level (the legacy check accepts or rejects a whole answer,
so its claim-level figures count every claim in an accepted answer).

| Measure | Legacy ID check | Claim verifier |
|---|---|---|
| Unsupported claims accepted | 33 of 36 | 0 of 36 |
| Supported claims accepted | 16 of 16 | 16 of 16 |
| False acceptance rate (answers) | 0.91 | 0.0 |
| False rejection rate (answers) | 0.0 | 0.0 |
| Malformed responses accepted | 1 of 1 (S-30) | 0 of 1 |
| Invalid references accepted (answers) | 6 of 6 | 0 of 6 |

Dev, claim level (section 4): legacy FAR 0.71 (196 of 278 negatives
accepted), verifier FAR 0.0.

## 3. Dev eligibility (published before results)

[`dev_eligibility.json`](dev_eligibility.json) was written and published
before any dev metric. It assigns each expected claim in the 506 dev
annotations to an eligibility class, with the reason when ineligible.

| Eligibility class | Claims | Eligible |
|---|---|---|
| stated_relationship | 270 | yes |
| exact_quotation | 160 | yes |
| not_documented | 68 | yes |
| attribute | 38 | yes |
| current_revision | 34 | yes |
| inferred_relationship | 14 | yes |
| missing_entity (by ID) | 12 | yes |
| revision_change_policy | 16 | yes (checked as unsupported `document_change`) |
| missing_section | 40 | no: "no document has this section" is not an implemented claim type |
| response_level | 38 | no: clarification, out-of-scope and open-world-unknown statements describe the response, not the data |
| missing_by_name | 32 | no: a missing entity named by label, with no ID to look up |
| paraphrase | 18 | no: not deterministic |
| work_details_gap | 10 | no: the dataset has no work details to cite |

Question capability classes (506 dev questions, definitions in the same file):

| Class | Questions | Meaning |
|---|---|---|
| current_agent | 270 | the question names what to look up, or is a decline |
| verification_only | 112 | the verifier can check the key, but label search cannot find the evidence from symptom wording |
| outside_current_scope | 82 | an answer-key claim is missing_by_name, work_details_gap or missing_section |
| requires_document_interpretation | 32 | an answer-key claim is a paraphrase or a revision change (F-15) |
| requires_clarification | 10 | answerability is ambiguous |
| requires_future_retrieval | 0 | a symptom question whose key has no checkable claim (none in dev) |

During the first dev run, eight items were misclassified by the harness: a
`documented_by: no_procedure_in_dataset` key was mapped to `med:documents`
instead of `med:appliesTo`. The mapping was fixed and `work_details_gap` was
made ineligible before the results below. Both changes are in the published
eligibility file.

## 4. Dev evaluation (deterministic, oracle retrieval)

`python -m medgraph.evaluation.dev_eval --write`, output
[`dev_results.json`](dev_results.json). For each eligible expected claim, the
harness makes one oracle tool call (the call that returns the evidence), then
verifies the answer-key claim (positive) and a perturbed false version
(negative: reversed, object swapped, basis overstated, value swapped, quote
altered, entity claimed to exist, subject claimed to have no facts). Each
negative is confirmed false against the corpus knowledge base. 502 items after
deduplication. Measured against rule-derived keys that no human has reviewed
(F-16), on the same split used for tuning.

This separates the parts:

- **Tool correctness:** the oracle tool call entails 224 of 224 positives.
- **Verifier correctness:** below.
- **Agent answer and end-to-end correctness:** not measured here; see the
  live runs (section 5).

| | n | TP | FP | TN | FN | Precision | Recall | F1 | FAR | FRR |
|---|---|---|---|---|---|---|---|---|---|---|
| Claim verifier | 502 | 224 | 0 | 278 | 0 | 1.0 | 1.0 | 1.0 | 0.0 | 0.0 |
| Legacy ID check | 502 | 224 | 196 | 82 | 0 | 0.53 | 1.0 | 0.70 | 0.71 | 0.0 |

Negatives by status: contradicted 217, insufficient_evidence 54 (altered
quotations: the section does not contain the text, which is not proof the
opposite is true), unsupported_claim_type 7.

| Class | n | Verifier TP / TN | Legacy FP |
|---|---|---|---|
| stated_relationship | 265 | 91 / 174 | 94 |
| exact_quotation | 108 | 54 / 54 | 54 |
| attribute | 38 | 19 / 19 | 19 |
| not_documented | 36 | 34 / 2 | 2 |
| inferred_relationship | 22 | 6 / 16 | 14 |
| current_revision | 15 | 14 / 1 | 1 |
| missing_entity | 11 | 6 / 5 | 5 |
| revision_change_policy | 7 | 0 / 7 | 7 |

The first full dev run found 9 false negatives and 1 verification error on a
negative. 8 were the harness mapping error above. 1 was a verifier bug: R1
proofs were re-derived only for two-premise chains, and PART-0002 depends on
PART-0001 through a three-premise chain. The proof check now accepts chains
of two or more premises (test `test_r1_proof_over_a_longer_chain_is_rederived`).
The figures above are after both fixes; because they were tuned on dev, they
are not an unbiased estimate.

Oracle retrieval cites nothing, so the dev evaluation does not exercise
citation checking; the benchmark and the unit tests do.

## 5. Live model runs (offline+live model, snowflake+live model)

`python -m medgraph.evaluation.live_run --write`. Model `qwen2.5:7b` through
local Ollama on 127.0.0.1, temperature 0, one run per question. Selection
fixed before the run: the first four dev questions of each answerability
class by question ID (26 questions; superseded_only has two). Each question's
expected behaviour comes from its annotation. All outcomes are reported.

Outputs: [`live_dev_run_offline.json`](live_dev_run_offline.json) (offline
source) and [`live_dev_run_snowflake.json`](live_dev_run_snowflake.json)
(Snowflake source, read-only). The two runs produced the same response status,
claim statuses and answer for 25 of 26 questions; QC-00021 differed only in its
withheld draft and was `insufficient_evidence` in both.

| Measure | Offline | Snowflake |
|---|---|---|
| Questions / errors | 26 / 0 | 26 / 0 |
| Behaviour match (status counted as acceptable) | 9 | 9 |
| Claims proposed / supported | 16 / 9 | 16 / 9 |
| Unsupported claims shown in an answer | 0 | 0 |
| Answer-key claims covered | 2 of 16 | 2 of 16 |
| Runs that used all 6 steps without a plan | 6 | 7 |
| Format repairs used | 0 | 0 |
| Final messages that were not a plan | 8 | 8 |
| Tool calls / tool errors | 69 / 4 | 71 / 3 |
| Median / max seconds per question | 6.0 / 13.8 | 9.0 / 21.6 |
| Verification time, median / max | 0.07 ms / 0.57 ms | 0.21 ms / 3,709 ms |

Response statuses (both runs): insufficient_evidence 14, out_of_scope 4,
not_found 3, answered 2, partially_answered 2, verification_failed 1.
Claim statuses: supported 9, insufficient_evidence 4, contradicted 2,
invalid_reference 1.

By answerability class (behaviour matches, both runs): out_of_scope 4 of 4,
unanswerable_missing_entity 3 of 4, unanswerable_knowledge_gap 2 of 4,
answerable 0 of 4, partially_answerable 0 of 4, ambiguous 0 of 4,
superseded_only 0 of 2.

Answer-level view (offline run):

| | Count |
|---|---|
| Correct decline (out of scope) | 4 of 4 |
| Correct "not found" | 3 of 4, but one is not about the entity asked (below) |
| Correct "no documentation" abstention | 2 of 4 |
| Abstention where an answer was expected (incorrect abstention) | 10 of 10 |
| Clarification asked when expected | 0 of 4 |
| Answers with claims: fully supported / partly supported | 2 / 2 |
| Unsupported claims reaching the answer | 0 |

What the runs show:

- **No false verified statement reached an answer.** Every shown sentence
  came from a supported claim.
- **Most failures are retrieval failures or abstentions.** For symptom,
  how-to and superseded-advice questions the model searches entity labels
  with symptom words, finds nothing useful and abstains or runs out of steps
  (F-18). Citations and claim types were not the limiting factor in these
  runs.
- **Relevance gaps (F-17).** QC-00341 "Where is CT Scanner Model CX-80?": the
  model invented SYS-084, looked it up and the answer is "SYS-084 was not
  found in the dataset". True, and counted as a behaviour match, but not about
  the system asked for. QC-00001 to QC-00003 (ambiguous; a clarifying
  question was expected) were answered with verified quotations from one
  article each. QC-00029 (no documented cause) got a verified quotation that
  does not say why.
- **verification_failed** (QC-00030): the model returned two JSON plans in one
  message; the legacy ID check found an article ID no tool returned, so the
  draft was withheld without a repair.

Separating the parts for these runs: tool correctness is not in question
(every tool result is real data); verifier correctness is checked by the
recorded-run re-verification test; the agent answer and end-to-end results
are the table above.

### Earlier live runs (historical, intermediate builds)

- [`live_dev_run_offline_run1.json`](live_dev_run_offline_run1.json): first
  run, same selection. 2 errors and 7 behaviour matches. It found three
  defects, fixed before the final run: literal-valued facts in
  `reason_about` results broke the ledger, an unreadable tool result raised
  instead of being recorded, and claims without a type in a `not_found` plan
  were malformed.
- [`live_dev_run_offline_run2_partial.log`](live_dev_run_offline_run2_partial.log):
  stopped early. The prompt's out-of-scope rule declined in-domain questions;
  it was narrowed to patients, treatment, doses, prices and staffing.
- A final rerun followed a verifier fix found in the recorded runs (a cited
  listing from the same tool call was accepted without holding the fact). The
  tables above are from that rerun; its summary figures matched the run before it.

### Live LLM test suite (offline+live model)

`MEDGRAPH_LLM_IT=1 uv run pytest -k live tests/test_agent.py
tests/test_agent_api.py`: **5 passed, 3 failed**, the same three in two runs
(Mission 02: 8 of 8). Recorded as F-19 in ENGINEERING_STATE.md:

- "What depends on PART-0004?": verified but wrong-direction answer
  (PART-0004's own dependencies).
- "Is FSE-001 a Person?": wrong basis and citations, all claims withheld.
- The same question through `POST /agent`: 504 after 60 s.

One prompt change aimed at these made the suite worse (4 of 8) and was
reverted. The suite was not run on the Snowflake source.

## 6. Operational measurements

| Measure | Result | Label |
|---|---|---|
| Verification time per request | median 0.07 ms offline, 0.21 ms Snowflake. Max 0.57 ms offline; on Snowflake the four requests with quotation claims took 1.4 to 3.7 s | live runs |
| Additional tool calls for verification | 0. Additional source reads: one entity-record read per document whose quotation is cross-checked (cached per request). Offline these are in memory; on Snowflake each is a read-only query of about 1.5 s | by construction; live runs |
| Additional model calls | at most 1 format repair per request, inside the 6-step budget; 0 used in the final runs | live runs |
| Validation failures (final message not a plan) | 8 of 26 per run, 6 to 7 of them at the step limit | live runs |
| Timeouts | 0 in the live dev runs (no API limit applies there); 1 in the live API test | live |
| Errors (model or harness) | 0 in the final runs; 2 in run 1 (one model error, one ledger defect) | live |
| Benchmark run time | about 2.6 s for 46 cases (measured before the 9 cases added since) | deterministic |

## 7. Limitations

- **Relevance is not checked (F-17).** A verified answer can be true and
  beside the point.
- **Author-written benchmark.** The supplementary and injection cases test the
  failure modes the author anticipated.
- **Dev keys are rule-derived** from the same dataset the verifier checks
  against, and unreviewed (F-16). Dev was used for tuning.
- **Held-out and challenge not scored.** No result here generalises beyond dev.
- **Nine claim types.** Paraphrase, causal, temporal, recommendation and
  document-change claims are withheld, not checked. For document questions
  this means only exact quotations are shown.
- **The 7B model is the bottleneck for live answers (F-18).** Most live
  failures are retrieval failures and abstentions, not false verified claims.
- **Live runs are one run per question** at temperature 0 on one machine.
